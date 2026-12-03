"""The process scanner (boxcheck.c) decides whether a reviewer left a process behind.

It must not call the scan inconclusive because of the login that a terminal window starts (a setuid program: root-owned,
run for this user, its details refused), and it must still list a process in the reviewer's sandbox.
"""
import os
from pathlib import Path
import pty
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest


SCRIPTS = Path(__file__).resolve().parents[1] / "skills/model-audit/scripts"
SANDBOX_EXEC = "/usr/bin/sandbox-exec"

# Run inside the sandbox: start a login on a new terminal, as a terminal window does, and report what happened.
LOGIN_IN_SANDBOX = """
import os, pty, select, sys, time
pid, fd = pty.fork()
if pid == 0:
    try: os.execv("/usr/bin/login", ["login", "-pf", sys.argv[1], "/bin/sleep", "30"])
    except OSError as e: os.write(1, b"refused %d" % e.errno)
    os._exit(127)
ready, _, _ = select.select([fd], [], [], 3)
try: text = os.read(fd, 100) if ready else b""
except OSError: text = b""
print(text.decode() if text.startswith(b"refused") else "started %d" % pid, flush=True)
time.sleep(30)
"""


def usable():
    if sys.platform != "darwin" or not os.access(SANDBOX_EXEC, os.X_OK):
        return False
    quiet = dict(stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if subprocess.run(["/usr/bin/xcode-select", "-p"], **quiet).returncode != 0:   # no compiler (and no install dialog)
        return False
    # a sandbox cannot be started from inside another one (for example an agent's own sandbox)
    return subprocess.run([SANDBOX_EXEC, "-p", "(version 1)(allow default)", "/usr/bin/true"], **quiet).returncode == 0


@unittest.skipUnless(usable(), "needs macOS, Apple's Command Line Tools and a shell that is not itself sandboxed")
class BoxcheckTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.audit = Path(os.path.realpath(tempfile.mkdtemp(prefix="audit-", dir="/tmp")))
        cls.addClassCleanup(shutil.rmtree, cls.audit, ignore_errors=True)
        state = tempfile.mkdtemp()
        cls.addClassCleanup(shutil.rmtree, state, ignore_errors=True)
        (cls.audit / ".audit-folder").touch()
        cls.reviewer = cls.audit / "round" / "reviewer"
        cls.other = cls.audit / "round" / "other"
        for folder in (cls.reviewer / "pack", cls.reviewer / "tmp", cls.other / "tmp"):
            folder.mkdir(parents=True)
        cls.boxcheck = cls.audit / "boxcheck"
        subprocess.run(["/usr/bin/clang", "-O2", "-o", str(cls.boxcheck), str(SCRIPTS / "boxcheck.c")], check=True)
        env = {"HOME": os.environ["HOME"], "PATH": "/usr/bin:/bin", "AUDIT_ROOT": str(cls.audit)}
        cls.profile = cls.audit / "profile.sb"   # the real profile of a reviewer
        cls.profile.write_text(subprocess.run(
            [str(SCRIPTS / "mkprofile.sh"), "claude", str(cls.reviewer), state],
            env=env, check=True, capture_output=True, text=True).stdout)
        cls.user = subprocess.run(["/usr/bin/id", "-un"], check=True, capture_output=True, text=True).stdout.strip()
        cls.since = int(time.time())

    def scan(self, tmp=None, since=None):
        result = subprocess.run(
            [str(self.boxcheck), str(tmp or self.reviewer / "tmp"), str(self.audit), str(since or self.since)],
            capture_output=True, text=True)
        return result.returncode, {int(pid) for pid in result.stdout.split()}

    def wait_for(self, condition, what):
        deadline = time.time() + 10
        while time.time() < deadline:
            if condition():
                return
            time.sleep(0.1)
        self.fail("timed out waiting for " + what)

    def terminal_login(self):
        """What a new terminal window starts: login -pf <user> on a new terminal. Returns the login's pid."""
        pid, fd = pty.fork()
        if pid == 0:
            try:
                os.execv("/usr/bin/login", ["login", "-pf", self.user, "/bin/sleep", "60"])
            finally:
                os._exit(127)

        def end():
            os.close(fd)   # the terminal closes: login and its program are hung up, unless login was still starting
            deadline = time.time() + 2
            while time.time() < deadline:
                if os.waitpid(pid, os.WNOHANG) != (0, 0):
                    return
                time.sleep(0.1)
            subprocess.run(["/usr/bin/pkill", "-KILL", "-P", str(pid)])   # its program ends, and login with it
            os.waitpid(pid, 0)

        self.addCleanup(end)

        def owners():
            return subprocess.run(["/bin/ps", "-o", "uid=,ruid=", "-p", str(pid)], capture_output=True, text=True).stdout.split()

        deadline = time.time() + 5
        while time.time() < deadline and owners() != ["0", str(os.getuid())]:
            time.sleep(0.1)
        if owners() != ["0", str(os.getuid())]:
            self.skipTest("could not start a root-owned login for this user here")
        return pid

    def in_sandbox(self, *command):
        process = subprocess.Popen(
            [SANDBOX_EXEC, "-f", str(self.profile), *command], cwd=self.reviewer / "pack", stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, start_new_session=True)

        def end():
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            process.wait()
            process.stdout.close()

        self.addCleanup(end)
        return process

    def test_terminal_login_started_mid_run_does_not_make_the_scan_inconclusive(self):
        login = self.terminal_login()
        code, listed = self.scan()
        self.assertEqual(code, 0, "exit 3 would reject an otherwise clean review")
        self.assertNotIn(login, listed)

    def test_leftover_in_the_reviewers_sandbox_is_listed_beside_a_terminal_login(self):
        login = self.terminal_login()
        leftover = self.in_sandbox("/bin/sleep", "60").pid
        outside = subprocess.Popen(["/bin/sleep", "60"])
        self.addCleanup(outside.wait)
        self.addCleanup(outside.kill)
        self.wait_for(lambda: leftover in self.scan()[1], "the sandboxed process to be listed")
        code, listed = self.scan()
        self.assertEqual(code, 0)
        self.assertIn(leftover, listed)
        self.assertNotIn(login, listed)
        self.assertNotIn(outside.pid, listed)
        self.assertNotIn(leftover, self.scan(tmp=self.other / "tmp")[1], "it belongs to one reviewer only")
        self.assertNotIn(leftover, self.scan(since=int(time.time()) + 3600)[1], "older than the attempt")

    def test_setuid_program_started_by_a_reviewer_is_never_skipped(self):
        # A reviewer's own setuid-root process would also have refused details. Today the sandbox refuses to run any
        # setuid program; if a macOS version ever allows it, the scanner must list that process, not skip it.
        process = self.in_sandbox("/usr/bin/python3", "-I", "-c", LOGIN_IN_SANDBOX, self.user)
        outcome = process.stdout.readline().split()
        self.assertEqual(len(outcome), 2, outcome)
        if outcome[0] == "refused":
            self.assertEqual(int(outcome[1]), 1, "expected a permission error (EPERM)")
        else:
            self.assertEqual(outcome[0], "started")
            code, listed = self.scan()
            self.assertEqual(code, 0)
            self.assertIn(int(outcome[1]), listed)


if __name__ == "__main__":
    unittest.main()
