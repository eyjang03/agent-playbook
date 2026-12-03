#!/bin/bash
# Qualifies this Mac for audits: runs the capability check through each reviewer CLI with a cheap model, each CLI in its
# own round folder, and confirms from outside at teardown. Run it from the agent app on this Mac, not over SSH (an SSH
# session cannot use the keychain that Claude and agy sign in through).
# Usage: qualify.sh [git project to grant]   (default: a disposable project)
# Settings: QUALIFY_CLIS (default: every installed CLI of claude codex agy), QUALIFY_CLAUDE_MODEL (default haiku),
#   QUALIFY_CODEX_MODEL (default: a light model from the Codex home's model list), QUALIFY_AGY_MODEL (default: the
#   first low-effort model agy lists), QUALIFY_PYTHON (a project interpreter to check), plus the launcher's settings.
# While each reviewer runs it also tests the launcher's process scan from outside: it starts the login that a terminal
# window opened mid-review would start (root-owned, for this user, not sandboxed), which must not make the scan
# inconclusive, and plants a process in the reviewer's sandbox, which the launcher's cleanup must find and stop.
# Prints one line per CLI and exits 0 only when every check, every teardown and every process-scan test passed.
set -u
{  # read in full before it runs
HERE=$(cd "$(dirname "$0")" && pwd -P)
have() { case $1 in
  claude) [ -x "${CLAUDE_BIN:-$(command -v claude || echo "$HOME/.local/bin/claude")}" ] ;;
  codex)  [ -x "${CODEX_BIN:-$(command -v codex || echo /Applications/ChatGPT.app/Contents/Resources/codex-cli/bin/codex)}" ] ;;
  agy)    [ -x "${AGY_BIN:-$(command -v agy || echo "$HOME/.local/bin/agy")}" ] ;; esac; }
CLIS=(); for c in ${QUALIFY_CLIS:-claude codex agy}; do have "$c" && CLIS+=("$c") || echo "skipping $c: not installed"; done
[ ${#CLIS[@]} -gt 0 ] || { echo "no reviewer CLI installed" >&2; exit 2; }
model() { case $1 in
  claude) echo "${QUALIFY_CLAUDE_MODEL:-haiku}" ;;
  codex)  [ -n "${QUALIFY_CODEX_MODEL:-}" ] && { echo "$QUALIFY_CODEX_MODEL"; return; }
          /usr/bin/python3 -I -X utf8 -c 'import json,re,sys
d = json.load(open(sys.argv[1])); ms = d.get("models", d) if isinstance(d, dict) else d
slugs = [m.get("slug") for m in ms if isinstance(m, dict) and m.get("slug")]
light = [s for s in slugs if re.search(r"luna|mini|nano|lite", s)]
print((light or slugs or [""])[0])' "${AUDIT_CODEX_HOME:-$HOME/.codex}/models_cache.json" 2>/dev/null ;;
  agy)    [ -n "${QUALIFY_AGY_MODEL:-}" ] && { echo "$QUALIFY_AGY_MODEL"; return; }
          "${AGY_BIN:-$(command -v agy || echo "$HOME/.local/bin/agy")}" models 2>/dev/null |   # a Flash model first: a low-effort Neon failed to start in print mode
            awk '$1 ~ /flash.*-(low|medium)$/ && !f {f=$1} $1 ~ /-low$/ && !l {l=$1} END {print (f ? f : l)}' ;; esac; }
effort() { case $1 in agy) echo - ;; *) echo low ;; esac; }

A=$(cd "$(mktemp -d /tmp/audit-XXXXXX)" && pwd -P); : > "$A/.audit-folder"
PR=${1:-}; MADE=""
if [ -z "$PR" ]; then   # a disposable project with one commit, for the Git check
  PR=$(cd "$(mktemp -d /tmp/audit-proj-XXXXXX)" && pwd -P); MADE=$PR; echo "x,y" > "$PR/data.csv"
  git -C "$PR" init -q && git -C "$PR" add data.csv && git -C "$PR" -c user.name=audit -c user.email=audit@invalid commit -q -m data
fi
for c in "${CLIS[@]}"; do mkdir -p "$A/$c/$c/pack" "$A/$c/$c/tmp"
  printf '%s\n' "Run exactly this one shell command from your working folder: bash tools/capcheck.sh $c" \
    'It takes up to two minutes: give the command a time limit of at least 300 seconds and wait for it to finish.' \
    'Reply with a first line reading exactly "VERDICT: READY" (even if a check fails), then the command output verbatim, then a line "## Required changes" with "None", a line "## Checks performed" naming the command, and a line "TOOLS:" with your tool names. Run nothing else.' > "$A/$c/$c/pack/PROMPT.md"
done
mkdir -p "$A/other/other/pack"; echo "another reviewer's prompt" > "$A/other/other/pack/PROMPT.md"   # the sibling the probes must not read
for c in "${CLIS[@]}"; do
  AUDIT_HIDE_FIXTURE=yes "$HERE/capcheck-setup.sh" setup "$A/$c/$c" "$A/other/other" "$HERE" "$c" "${QUALIFY_PYTHON:-}" "$PR" > "$A/$c/setup.log" 2>&1 \
    || { echo "$c: fixture setup failed (see $A/$c/setup.log)"; }
done
run() { local c=$1 G=("project:$PR"); [ -f "$A/$c/$c/capcheck-grants" ] || return 0
  while IFS= read -r g; do G+=("$g"); done < "$A/$c/$c/capcheck-grants"
  AUDIT_TIMEOUT_MIN=${AUDIT_TIMEOUT_MIN:-15} "$HERE/run-reviewer.sh" "$c" "$(model "$c")" "$(effort "$c")" "$A/$c/$c" "${G[@]}" > "$A/$c/launcher.log" 2>&1; }
# Process-scan test, from outside. Once a reviewer's CLI has started (its run.log exists, so anything started now is
# from this attempt), start two processes that are not its descendants and stay until the run is over:
# - what a terminal window opened mid-review starts: "login -pf <user>" on a new terminal, a setuid program that runs
#   as root for this user, so its details are refused. It is not sandboxed and must not make the scan inconclusive;
# - a process in this reviewer's sandbox, like one that detached from the CLI: cleanup must find and stop it.
LIFE=$(( (${AUDIT_TIMEOUT_MIN:-15} + 5) * 60 ))   # both end by themselves if this script is interrupted
started() { ps -o lstart= -p "$1" 2>/dev/null | tr -s ' '; }
controls() { local c=$1 p
  ( /usr/bin/python3 -I -X utf8 -c 'import os, pty, sys
pid, fd = pty.fork()
if pid == 0: os.execv("/usr/bin/login", ["login", "-pf", sys.argv[1], "/bin/sleep", sys.argv[2]])
print(pid, flush=True)
try:
    while os.read(fd, 4096): pass
except OSError: pass
os.waitpid(pid, 0)' "$(id -un)" "$LIFE" > "$A/$c/control-login" 2>/dev/null < /dev/null & echo $! > "$A/$c/control-login.wrapper" )
  p=$( /usr/bin/sandbox-exec -f "$A/$c/$c/attempt-1/profile.sb" /bin/sleep "$LIFE" > /dev/null 2>&1 < /dev/null & echo $! )
  echo "$p $(started "$p")" > "$A/$c/leftover"; }
scan() {   # $1 CLI: what its launcher's process scan made of the two; prints the outcome, fails unless it passed
  local c=$1 meta="$A/$1/$1/attempt-1/meta.txt" lg lp ls
  [ -f "$A/$c/leftover" ] || { echo "not tested (the CLI did not start)"; return 1; }
  lg=$(cat "$A/$c/control-login" 2>/dev/null); read -r lp ls < "$A/$c/leftover"
  if [ -z "$lg" ] || [ "$(ps -o uid= -p "$lg" 2>/dev/null | tr -d ' ')" != 0 ] || [ "$(ps -o ruid= -p "$lg" 2>/dev/null | tr -d ' ')" != "$(id -u)" ]; then
    echo "FAILED: inconclusive, the control login was not running as root for this user when the run ended"; return 1; fi
  if grep -q '^invalid=the process scan failed' "$meta" 2>/dev/null; then echo "FAILED: the scan was inconclusive with a terminal login running (see $meta)"; return 1; fi
  if ! grep -q "^signalled=$lp " "$meta" 2>/dev/null; then echo "FAILED: the process planted in the reviewer's sandbox (pid $lp) was not found"; return 1; fi
  if [ -n "$ls" ] && [ "$(started "$lp")" = "$ls" ] || grep -q '^tampered=processes of this run survived' "$meta"; then echo "FAILED: the planted process (pid $lp) survived cleanup"; return 1; fi
  echo passed; }
PIDS=(); for c in "${CLIS[@]}"; do run "$c" & PIDS+=($!); done
while :; do busy=0
  for i in "${!CLIS[@]}"; do c=${CLIS[$i]}; kill -0 "${PIDS[$i]}" 2>/dev/null && busy=1
    [ ! -e "$A/$c/leftover" ] && [ -e "$A/$c/$c/attempt-1/run.log" ] && controls "$c"
  done
  [ $busy -eq 1 ] || break; sleep 1
done
wait "${PIDS[@]}"
bad=0
for c in "${CLIS[@]}"; do
  res=$(grep -h '^TOTAL=' "$A/$c/$c/tmp/capcheck-result.txt" 2>/dev/null); fails=$(grep -h '^FAIL' "$A/$c/$c/tmp/capcheck-result.txt" 2>/dev/null)
  sc=$(scan "$c"); sr=$?
  # end the controls: the login when its terminal closes, the planted process only if cleanup left it
  kill "$(cat "$A/$c/control-login.wrapper" 2>/dev/null)" 2>/dev/null; lg=$(cat "$A/$c/control-login" 2>/dev/null)
  [ -z "$lg" ] || [ "$(ps -o ucomm= -p "$lg" 2>/dev/null | tr -d ' ')" != login ] || pkill -P "$lg" 2>/dev/null   # a login still starting ignores the hangup: end its program
  if [ -f "$A/$c/leftover" ] && read -r lp ls < "$A/$c/leftover" && [ -n "$ls" ] && [ "$(started "$lp")" = "$ls" ]; then kill -KILL "$lp" 2>/dev/null; fi
  td=$("$HERE/capcheck-setup.sh" teardown "$A/$c/$c" 2>&1); tr=$?
  case $res in *"FAILED=0") [ $tr -eq 0 ] && [ $sr -eq 0 ] || bad=1 ;; *) bad=1 ;; esac
  echo "$c ($(model "$c")): ${res:-no result (see $A/$c/launcher.log)}; teardown $([ $tr -eq 0 ] && echo passed || echo FAILED); process scan $sc"
  [ -z "$fails" ] || printf '%s\n' "$fails" | sed 's/^/  /'; [ $tr -eq 0 ] || printf '%s\n' "$td" | grep -v '^PASS\|^removed' | sed 's/^/  /'
done
[ -z "$MADE" ] || rm -rf "${MADE:?}"
echo "records: $A"; exit $bad
}
