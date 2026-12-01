import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


LAUNCHER = Path(__file__).resolve().parents[1] / "skills/model-audit/scripts/run-reviewer.sh"

FAKE_CODEX = """#!/usr/bin/python3
from pathlib import Path
import os
import signal
import sys

args = sys.argv[1:]
if args == ["login", "status"]:
    sys.exit(0)
if args == ["--version"]:
    print("fixture codex")
    sys.exit(0)

reply = Path(args[args.index("-o") + 1])
if args[0] == "exec":
    assert not list(Path.cwd().iterdir()), "preflight must start from an empty directory"
    assert sys.stdin.read().strip() == "Reply with OK."
    state = Path(os.environ["CODEX_HOME"])
    first = state / "first-probe"
    seen = first.exists()
    first.touch()
    scenario = (state / "scenario").read_text()
    if scenario == "double-timeout" or (scenario == "retry" and not seen):
        print("probe stalled", flush=True)
        reply.write_text("partial reply")
        signal.alarm(1)
        signal.pause()
    if scenario == "auth":
        sys.exit("unexpected status 401 Unauthorized")
    if scenario == "transport":
        sys.exit("HTTP 503 Service Unavailable")
    print("probe succeeded")
    reply.write_text("OK")
else:
    assert args[:2] == ["--search", "exec"]
    assert sys.stdin.read().strip() == "review prompt"
    reply.write_text("VERDICT: READY\\n## Required changes\\nNone\\n## Checks performed\\nFixture\\n")
"""


@unittest.skipUnless(sys.platform == "darwin" and shutil.which("sandbox-exec"), "requires macOS sandbox-exec")
class CodexPreflightTests(unittest.TestCase):
    def run_fixture(self, scenario):
        scratch = tempfile.TemporaryDirectory(prefix="agent-playbook-preflight-", dir="/private/tmp")
        self.addCleanup(scratch.cleanup)
        root = Path(scratch.name)
        audit = root / "audit"
        reviewer = audit / "round-1" / "codex"
        (reviewer / "pack").mkdir(parents=True)
        (reviewer / "pack" / "PROMPT.md").write_text("review prompt\n")
        (audit / ".audit-folder").touch()
        state = root / "codex-home"
        state.mkdir()
        (state / "scenario").write_text(scenario)
        cli = root / "codex"
        cli.write_text(FAKE_CODEX)
        cli.chmod(0o700)
        result = subprocess.run(
            [LAUNCHER, "codex", "test-model", "xhigh", reviewer],
            env=dict(os.environ, AUDIT_ROOT=str(audit), AUDIT_CODEX_HOME=str(state), CODEX_BIN=str(cli)),
            text=True, capture_output=True, timeout=35,
        )
        self.assertEqual([], list(audit.glob(".signin.*")))
        return result, reviewer, reviewer / "attempt-1"

    def test_first_probe_passes(self):
        result, reviewer, attempt = self.run_fixture("success")
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertTrue((reviewer / "report.md").is_file())
        self.assertFalse((attempt / "codex-signin-first.log").exists())

    def test_timeout_retries_and_starts_review(self):
        result, reviewer, attempt = self.run_fixture("retry")
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertIn("retrying once", result.stderr)
        self.assertIn("probe stalled", (attempt / "codex-signin-first.log").read_text())
        self.assertIn("probe succeeded", (attempt / "codex-signin.log").read_text())
        self.assertTrue((reviewer / "report.md").is_file())

    def test_two_timeouts_block_review(self):
        result, reviewer, attempt = self.run_fixture("double-timeout")
        self.assertEqual(2, result.returncode, result.stderr)
        self.assertIn("rejected=Codex preflight timed out after two 120-second attempts", (attempt / "meta.txt").read_text())
        self.assertNotIn("codex login", result.stderr)
        self.assertIn("probe stalled", (attempt / "codex-signin.log").read_text())
        self.assertFalse((attempt / "run.log").exists())
        self.assertFalse((reviewer / "report.md").exists())

    def test_auth_failure_requests_sign_in_without_retry(self):
        result, _, attempt = self.run_fixture("auth")
        self.assertEqual(2, result.returncode, result.stderr)
        self.assertIn("Codex preflight authentication failed", result.stderr)
        self.assertIn("codex login", result.stderr)
        self.assertFalse((attempt / "codex-signin-first.log").exists())

    def test_transport_failure_does_not_request_sign_in_or_retry(self):
        result, _, attempt = self.run_fixture("transport")
        self.assertEqual(2, result.returncode, result.stderr)
        self.assertIn("Codex preflight produced no usable reply", result.stderr)
        self.assertNotIn("codex login", result.stderr)
        self.assertFalse((attempt / "codex-signin-first.log").exists())
