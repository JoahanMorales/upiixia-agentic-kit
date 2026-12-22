#!/usr/bin/env python3
"""UAK-449: `smoke --affected` runs the project's product smoke as the merge gate does.
Why (autopsy of the largest project, 2026-12-16): `smoke --affected` ended with `PRODUCT_UNVERIFIED: --package-only does
not run the app` and never ran `.uak/bin/smoke-project`; the gate ran it on the candidate. The adapter there ran ruff and
`tsc -b`: 8 of 9 failed CI runs and 4 gate refusals were lint or type errors found after an approval.

What an author runs equals what the gate will run, so the cases compare the two on the same project: `smoke --affected`
and the gate's own call (lib/review-merge.sh rm_run_smoke: `bash .uak/bin/smoke`, no flag, both streams in one log) give
the same exit status and the same last line, and the adapter records the same command in both. The projects: a stand-in
linter that passes, one that fails on a marker, one whose smoke boots the app, an adopted project whose smoke is its own
test command (lib/adopt_checks.sh), a smoke that prints 10,000 lines, a boot that hangs, an adapter edited after
init-smoke. Real Git, the real engine's bin, no network. The one server (the booted app) binds 127.0.0.1 on a port the
OS picked and is stopped by the pid it wrote, in a `finally`."""
import argparse
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from test_hack import Runner, expect, resolve_binary

TODAY = "PRODUCT_UNVERIFIED: --package-only does not run the app nor enable product auto-merge."
PASS = "PRODUCT_PASS: current adapter exited 0."
FAIL1 = "PRODUCT_FAIL: adapter exit=1"
LINT_CMD = "python3 tools/lint.py --strict"
BOOT_CMD = "bash .uak/bin/lib/smoke-init.sh boot --path /health -- 'python3 tools/app.py'"

# The stand-in linter: N filler lines (tools/lines), its findings in the middle, exit 1 when it found one. A finding is a
# line of src/app.txt with the marker, or the text of SAP_FAIL (a failure that changes no file). It records how it was
# called (SAP_RECORD, a file outside the project) so two runs can be compared.
LINT = r'''import json, os, sys
from pathlib import Path
root = Path(__file__).resolve().parents[1]
rec = os.environ.get("SAP_RECORD")
if rec:
    with open(rec, "a", encoding="utf-8") as fh:
        fh.write(json.dumps({"argv": sys.argv, "cwd": os.path.relpath(os.getcwd(), str(root)),
                             "path": os.environ.get("PATH", "").split(os.pathsep),
                             "main": os.environ.get("UAK_MAIN_CHECKOUT", ""),
                             "ids": [os.environ.get(k, "") for k in ("UAK_AGENT", "UAK_TASK", "UAK_SESSION", "UAK_AGENT_HUMAN")]}) + "\n")
if os.environ.get("SAP_LEAVE"):
    (root / "build-output.tmp").write_text("left by the smoke\n", encoding="utf-8")
n = int((root / "tools" / "lines").read_text(encoding="utf-8").strip() or 0)
found = ["src/app.txt:%d: error: marker found" % (i + 1)
         for i, line in enumerate((root / "src" / "app.txt").read_text(encoding="utf-8").splitlines()) if "LINT_MARKER" in line]
if os.environ.get("SAP_FAIL"):
    found.append(os.environ["SAP_FAIL"])
out = sys.stdout
for i in range(n // 2):
    out.write("checked unit %d: clean\n" % i)
for line in found:
    out.write(line + "\n")
if os.environ.get("SAP_FAIL_ERR"):
    out.flush()
    sys.stderr.write(os.environ["SAP_FAIL_ERR"] + "\n")
    sys.stderr.flush()
    found.append("on stderr")
for i in range(n // 2, n):
    out.write("checked unit %d: clean\n" % i)
out.flush()
sys.exit(1 if found else 0)
'''

# The app the boot smoke starts on $PORT: it writes its pid, answers /health, or (tools/hang present) never listens.
APP = r'''import http.server, json, os, socketserver, sys, time
from pathlib import Path
root = Path(__file__).resolve().parents[1]
Path(os.environ["SAP_PID"]).write_text(str(os.getpid()), encoding="utf-8")
rec = os.environ.get("SAP_RECORD")
if rec:
    with open(rec, "a", encoding="utf-8") as fh:
        fh.write(json.dumps({"argv": sys.argv, "cwd": os.path.relpath(os.getcwd(), str(root))}) + "\n")
if (root / "tools" / "hang").exists():
    time.sleep(600)
    sys.exit(3)
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200); self.send_header("Content-Length", "2"); self.end_headers(); self.wfile.write(b"ok")
    def log_message(self, *args):
        pass
class S(http.server.HTTPServer):
    def server_bind(self):  # no reverse DNS lookup of the name (slow on macOS runners; the name is never used)
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = "localhost", self.server_address[1]
S(("127.0.0.1", int(os.environ["PORT"])), H).serve_forever()
'''


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def alive(pid):
    if os.name == "nt":
        out = subprocess.run(["tasklist", "/FI", "PID eq %d" % pid, "/NH"], capture_output=True, text=True).stdout
        return re.search(r"\b%d\b" % pid, out) is not None
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def stop_pid(pidfile):
    """The fixture's own app, by the pid it wrote, if a run left it (never by name)."""
    if not pidfile.is_file():
        return
    text = pidfile.read_text(encoding="utf-8").strip()
    if not text.isdigit() or not alive(int(text)):
        return
    if os.name == "nt":
        subprocess.run(["taskkill", "/F", "/T", "/PID", text], capture_output=True)
    else:
        try:
            os.kill(int(text), 9)
        except OSError:
            pass


def py_shim(r):
    """A python3 on PATH that is this interpreter (Windows runners may have only `python`)."""
    d = r.scratch / "py-shim"
    if not d.exists():
        d.mkdir()
        (d / "python3").write_text('#!/usr/bin/env bash\nexec "%s" "$@"\n' % Path(sys.executable).as_posix(), encoding="utf-8")
        os.chmod(str(d / "python3"), 0o755)
    return d.as_posix()


class Project:
    """A Git repository with the real engine's bin and no .uak/tests (a light install, as a team's project has)."""

    def __init__(self, r, name, command=None, adopt=None, tests=False):
        self.r = r
        self.d = Path(tempfile.mkdtemp(prefix="sap-%s-" % name, dir=str(r.scratch)))
        self.side = Path(tempfile.mkdtemp(prefix="sap-%s-side-" % name, dir=str(r.scratch)))   # outside the project
        self.record, self.pid = self.side / "record.jsonl", self.side / "app.pid"
        self.tmp = self.side / "tmp"   # the run's TMPDIR: what a run leaves there is seen
        self.tmp.mkdir()
        self.env = {"PATH": py_shim(r) + os.pathsep + r.env.get("PATH", ""), "SAP_RECORD": str(self.record), "SAP_PID": str(self.pid),
                    "UAK_PORT": str(free_port()), "UAK_SMOKE_BOOT_TIMEOUT": "40", "TMPDIR": self.tmp.as_posix()}
        d = self.d
        shutil.copytree(str(r.package / ".uak" / "bin"), str(d / ".uak" / "bin"))
        for stale in (d / ".uak" / "bin" / "smoke-project", d / ".uak" / "bin" / ".smoke-project.provenance"):
            if stale.exists():
                stale.unlink()
        (d / "tools").mkdir()
        (d / "src").mkdir()
        (d / "tools" / "lint.py").write_text(LINT, encoding="utf-8")
        (d / "tools" / "app.py").write_text(APP, encoding="utf-8")
        (d / "tools" / "lines").write_text("4\n", encoding="utf-8")
        (d / "src" / "app.txt").write_text("one\ntwo\n", encoding="utf-8")
        (d / ".gitignore").write_text("__pycache__/\n.venv/\nvenv/\n", encoding="utf-8")
        if tests:
            (d / ".uak" / "tests").mkdir()
            (d / ".uak" / "tests" / "test_gamma.py").write_text("print('RAN gamma')\n", encoding="utf-8")
        r.g(d, "init", "-q", "-b", "main")
        r.g(d, "config", "user.name", "t")
        r.g(d, "config", "user.email", "t@example.test")
        if adopt:
            reader = self.side / "reader.json"
            reader.write_text(json.dumps({"version": 1, "tests": [{"command": adopt, "where": "", "source": "ci"}], "modules": [], "tools_missing": []}), encoding="utf-8")
            out = self.sh(r.bash, ".uak/bin/lib/adopt_checks.sh", str(d), str(reader))
            lines = [ln for ln in out.stdout.splitlines() if ln.strip()]
            expect(out.returncode == 0 and len(lines) == 1 and json.loads(lines[0]) == {"command": adopt, "result": "pass"},
                   "adoption makes the project's test command the smoke: rc=%s %s %s" % (out.returncode, out.stdout[-300:], out.stderr[-600:]))
        elif command:
            out = self.sh(r.bash, ".uak/bin/uak", "init-smoke", "--command", command)
            expect(out.returncode == 0 and "SMOKE_ADAPTER_CREATED" in out.stdout, "init-smoke: rc=%s %s %s" % (out.returncode, out.stdout[-300:], out.stderr[-600:]))
        self.reset()
        self.commit("base")

    def sh(self, *cmd, cwd=None, env=None, timeout=240):
        e = dict(self.env)
        e.update(env or {})
        return self.r.run(list(cmd), cwd=str(cwd or self.d), env=e, allowed=None, timeout=timeout)

    def commit(self, message):
        self.r.g(self.d, "add", "-A")
        self.r.g(self.d, "commit", "-q", "-m", message)
        return self.tip()

    def tip(self, cwd=None):
        return self.r.g(cwd or self.d, "rev-parse", "HEAD").stdout.strip()

    def reset(self):
        for p in (self.record, self.pid):
            if p.exists():
                p.unlink()

    def records(self):
        if not self.record.is_file():
            return []
        return [json.loads(ln) for ln in self.record.read_text(encoding="utf-8").splitlines() if ln.strip()]

    def stamp(self):
        return self.d / ".git" / "uak-out" / "smoke-affected"

    def stamp_text(self):
        return self.stamp().read_text(encoding="utf-8") if self.stamp().is_file() else None

    def affected(self, *args, cwd=None, env=None, merged=True):
        """What an author runs. merged: both streams in one, in order, as the gate's log has them."""
        line = "bash .uak/bin/smoke --affected" + "".join(" " + a for a in args) + (" 2>&1" if merged else "")
        return self.sh("env", "-u", "UAK_SMOKE_TESTS", "-u", "UAK_SMOKE_GATE_NONE", self.r.bash, "-c", line, cwd=cwd, env=env)

    def gate(self, env=None):
        """The merge gate's own check, as rm_run_smoke writes it: no flag, the gate's unsets, both streams in one log."""
        return self.sh("env", "-u", "UAK_SMOKE_TESTS", "-u", "UAK_SMOKE_GATE_NONE", "-u", "UAK_TASK", "-u", "UAK_SESSION", "-u", "UAK_AGENT",
                       "-u", "UAK_AGENT_HUMAN", "UAK_MAIN_CHECKOUT=%s" % self.d.as_posix(), self.r.bash, "-c", "bash .uak/bin/smoke 2>&1", env=env)


def last(out):
    lines = [ln for ln in out.stdout.splitlines() if ln.strip()]
    return lines[-1] if lines else ""


def tail(out):
    return (out.stdout + out.stderr)[-900:]


def lint_project(r, name, **kw):
    return Project(r, name, command=LINT_CMD, **kw)


def affected_runs_the_adapter(r):
    p = lint_project(r, "runs")
    out = p.affected()
    expect(out.returncode == 0 and last(out) == PASS, "exit 0 and the gate's verdict line last: rc=%s %s" % (out.returncode, tail(out)))
    recs = p.records()
    expect(len(recs) == 1 and recs[0]["argv"] == ["tools/lint.py", "--strict"] and recs[0]["cwd"] == ".",
           "the adapter ran once, from the project's root: %r" % (recs,))
    expect(TODAY not in out.stdout, "it no longer says the product was not run: " + tail(out))
    expect("bash .uak/bin/lib/smoke-init.sh gate" in out.stdout and ".uak/bin/smoke-project" in out.stdout,
           "it names what it ran: " + tail(out))
    expect("checked unit 3: clean" in out.stdout, "the adapter's output is shown: " + tail(out))
    expect(list(p.tmp.iterdir()) == [], "nothing is left in the temporary folder: %r" % (list(p.tmp.iterdir()),))
    # The verdict is the last line of stdout alone too (what a script reads), and it is there once.
    p.reset()
    out = p.affected(merged=False)
    expect(out.returncode == 0 and last(out) == PASS and out.stdout.count("PRODUCT_PASS") == 1, "stdout ends with the verdict, once: %r | %r" % (out.stdout[-400:], out.stderr[-300:]))
    # With the kit's suite installed (.uak/tests): after the affected tests, once.
    q = lint_project(r, "suite", tests=True)
    with open(str(q.d / ".uak" / "tests" / "test_gamma.py"), "a", encoding="utf-8") as fh:
        fh.write("# edited\n")
    out = q.affected("HEAD")
    text = out.stdout
    expect(out.returncode == 0 and last(out) == PASS, "the suite fixture passes: rc=%s %s" % (out.returncode, tail(out)))
    expect("RAN gamma" in text and "PACKAGE_PASS" in text and text.index("RAN gamma") < text.index("PACKAGE_PASS") < text.index("smoke-init.sh gate") < text.index(PASS),
           "the affected test, then the product smoke, then its verdict: " + text[-900:])
    expect(len(q.records()) == 1, "the adapter ran once: %r" % (q.records(),))
    expect(list(q.tmp.iterdir()) == [], "with the suite too, nothing is left in the temporary folder: %r" % (list(q.tmp.iterdir()),))
    # A failing affected test stops before the product smoke, as before.
    q.reset()
    (q.d / ".uak" / "tests" / "test_gamma.py").write_text("raise SystemExit(1)\n", encoding="utf-8")
    out = q.affected("HEAD")
    expect(out.returncode != 0 and q.records() == [], "a red test file ends the run before the adapter: rc=%s %r" % (out.returncode, q.records()))
    return "once, after the affected tests, verdict last"


def a_failing_adapter_fails_affected(r):
    p = lint_project(r, "fails")
    (p.d / "src" / "app.txt").write_text("one\ntwo LINT_MARKER\n", encoding="utf-8")
    out = p.affected()
    expect(out.returncode == 1 and last(out) == FAIL1, "PRODUCT_FAIL and the adapter's exit status: rc=%s %s" % (out.returncode, tail(out)))
    lines = [ln for ln in out.stdout.splitlines() if ln.strip()]
    expect(len(lines) >= 2 and lines[-2] == "First failing line (line 3 of the product smoke's output): src/app.txt:2: error: marker found",
           "the first failing line, just before the verdict: %r" % (lines[-3:],))
    expect(len(p.records()) == 1, "the adapter ran once: %r" % (p.records(),))
    expect(list(p.tmp.iterdir()) == [], "nothing is left in the temporary folder: %r" % (list(p.tmp.iterdir()),))
    # stdout alone ends with the verdict; without the marker it passes again.
    out = p.affected(merged=False)
    expect(out.returncode == 1 and last(out) == FAIL1, "stdout ends with the verdict: %r | %r" % (out.stdout[-300:], out.stderr[-300:]))
    (p.d / "src" / "app.txt").write_text("one\ntwo\n", encoding="utf-8")
    out = p.affected()
    expect(out.returncode == 0 and last(out) == PASS, "without the marker it passes: rc=%s %s" % (out.returncode, tail(out)))
    # Two findings: the first one is named. A failure whose output has no error word: said so, its first line shown.
    out = p.affected(env={"SAP_FAIL": "second: error: forced by the test"})
    (p.d / "src" / "app.txt").write_text("LINT_MARKER\ntwo\n", encoding="utf-8")
    out = p.affected(env={"SAP_FAIL": "second: error: forced by the test"})
    expect("First failing line (line 3 of the product smoke's output): src/app.txt:1: error: marker found" in out.stdout and out.stdout.count("First failing line") == 1,
           "the first of two: " + tail(out))
    (p.d / "src" / "app.txt").write_text("one\ntwo\n", encoding="utf-8")
    out = p.affected(env={"SAP_FAIL": "something is odd here"})
    lines = [ln for ln in out.stdout.splitlines() if ln.strip()]
    expect(out.returncode == 1 and lines[-1] == FAIL1 and "First failing line" not in out.stdout
           and lines[-2] == "No line of the product smoke's output says error or fail; its first line: checked unit 0: clean",
           "no error word: it does not call a line the failing one: %r" % (lines[-3:],))
    # The line is the project's text: an escape sequence is not repeated to the terminal, a long line is cut and says so.
    out = p.affected(env={"SAP_FAIL": "error: \x1b[31mred\x07 alert"})
    lines = [ln for ln in out.stdout.splitlines() if ln.strip()]
    expect(lines[-2] == "First failing line (line 3 of the product smoke's output): error: ?[31mred? alert", "control bytes are shown as ?: %r" % (lines[-2],))
    out = p.affected(env={"SAP_FAIL": "error: " + "x" * 500})
    lines = [ln for ln in out.stdout.splitlines() if ln.strip()]
    expect(lines[-2].startswith("First failing line (line 3 of the product smoke's output): error: xxx") and lines[-2].endswith("(cut: 207 characters)") and len(lines[-2]) < 420,
           "a long line is cut at 300 characters and says how many are left out: %r" % (lines[-2][-80:],))
    expect("x" * 500 in out.stdout, "the output above it is whole")
    # What the adapter writes to stderr is in the one log, as at the gate: shown on stdout, in its place, and read for the cause.
    out = p.affected(env={"SAP_FAIL_ERR": "lint: error: said on stderr"}, merged=False)
    expect(out.returncode == 1 and last(out) == FAIL1 and "said on stderr" not in out.stderr
           and "checked unit 1: clean\nlint: error: said on stderr\nchecked unit 2: clean\n" in out.stdout
           and "First failing line (line 3 of the product smoke's output): lint: error: said on stderr" in out.stdout,
           "both streams in one, in order: %r | %r" % (out.stdout[-500:], out.stderr[-300:]))
    # A kit result line with the word in it (`X_RESULT PASS failed=0`) is not a cause; a kit line that says FAIL is.
    out = p.affected(env={"SAP_FAIL": "UNIT_RESULT PASS failed=0"})
    expect("First failing line" not in out.stdout and last(out) == FAIL1, "a result line is not the failing line: " + tail(out))
    out = p.affected(env={"SAP_FAIL": "BOOT_FAIL: the app exited"})
    expect("First failing line (line 3 of the product smoke's output): BOOT_FAIL: the app exited" in out.stdout, "a FAIL line of the kit's is one: " + tail(out))
    # Without the kit's cleaner the line is not repeated raw: it says where to look.
    (p.d / ".uak" / "bin" / "lib" / "untrusted.sh").unlink()
    out = p.affected(env={"SAP_FAIL": "error: \x1b[31mred"})
    lines = [ln for ln in out.stdout.splitlines() if ln.strip()]
    expect(out.returncode == 1 and lines[-1] == FAIL1 and lines[-2].startswith("Line 3 of the product smoke's output above is where to look")
           and out.stdout.count("\x1b[31mred") == 1, "no cleaner: the line is shown once, in the output, not repeated: %r" % (lines[-2:],))
    return "PRODUCT_FAIL, the exit status, the first failing line"


def a_pass_writes_the_stamp(r):
    p = lint_project(r, "stamp")
    expect(p.stamp_text() is None, "no stamp before any run")
    out = p.affected()
    expect(out.returncode == 0 and p.stamp().is_file(), "a pass writes .git/uak-out/smoke-affected: rc=%s %s" % (out.returncode, tail(out)))
    first = p.tip()
    expect(p.stamp_text() == first + "\n", "the stamp is the tip's SHA and a newline: %r vs %s" % (p.stamp_text(), first))
    # A new commit: the stamp follows it.
    (p.d / "src" / "app.txt").write_text("one\ntwo\nthree\n", encoding="utf-8")
    second = p.commit("more")
    expect(second != first, "a new commit")
    out = p.affected()
    expect(out.returncode == 0 and p.stamp().is_file() and p.stamp_text() == second + "\n", "the stamp is the new tip: %r" % (p.stamp_text(),))
    # The gate's own call and --list write none.
    p.stamp().unlink()
    out = p.gate()
    expect(out.returncode == 0 and last(out) == PASS and not p.stamp().exists(), "the gate's call writes no stamp: rc=%s %s" % (out.returncode, tail(out)))
    out = p.affected("--list")
    expect(not p.stamp().exists(), "--list writes no stamp")
    # A pass on files that are not in the commit is not a pass of the commit: no stamp, and it says why (exit 0 still).
    (p.d / "src" / "app.txt").write_text("one\ntwo\nthree\nfour\n", encoding="utf-8")
    out = p.affected()
    lines = [ln for ln in out.stdout.splitlines() if ln.strip()]
    expect(out.returncode == 0 and lines[-1] == PASS and not p.stamp().exists(), "an edited file: pass, no stamp: rc=%s %s" % (out.returncode, tail(out)))
    expect(lines[-2].startswith("Stamp not written: ") and second[:12] in lines[-2] and "1 file " in lines[-2], "it says why: %r" % (lines[-2],))
    r.g(p.d, "checkout", "-q", "--", "src/app.txt")
    (p.d / "src" / "new.txt").write_text("not added\n", encoding="utf-8")
    out = p.affected()
    expect(out.returncode == 0 and last(out) == PASS and not p.stamp().exists() and "Stamp not written: " in out.stdout, "a file not added: pass, no stamp: " + tail(out))
    (p.d / "src" / "new.txt").unlink()
    # What the smoke itself leaves behind does not count: the tree is read before it runs.
    out = p.affected(env={"SAP_LEAVE": "1"})
    expect(out.returncode == 0 and (p.d / "build-output.tmp").is_file() and p.stamp().is_file() and p.stamp_text() == second + "\n",
           "a file the smoke wrote does not stop the stamp: rc=%s %s" % (out.returncode, tail(out)))
    (p.d / "build-output.tmp").unlink()
    # A fail on the stamped commit takes the stamp away; a stamp of another commit (another worktree's) is left alone.
    out = p.affected(env={"SAP_FAIL": "lint: error: forced by the test"})
    expect(out.returncode == 1 and last(out) == FAIL1 and not p.stamp().exists(), "a fail leaves no stamp for this commit: rc=%s" % out.returncode)
    p.stamp().write_text(first + "\n", encoding="utf-8")
    out = p.affected(env={"SAP_FAIL": "lint: error: forced by the test"})
    expect(out.returncode == 1 and p.stamp().is_file() and p.stamp_text() == first + "\n", "another commit's stamp stays: %r" % (p.stamp_text(),))
    # A stamp that cannot be written is said; the pass stays a pass.
    p.stamp().unlink()
    p.stamp().parent.rmdir()
    p.stamp().parent.write_text("a file where the folder goes\n", encoding="utf-8")
    out = p.affected()
    lines = [ln for ln in out.stdout.splitlines() if ln.strip()]
    expect(out.returncode == 0 and lines[-1] == PASS and lines[-2].startswith("Stamp not written: ") and lines[-2].endswith("uak-out/smoke-affected cannot be written."),
           "an unwritable stamp is said: rc=%s %r" % (out.returncode, lines[-2:]))
    p.stamp().parent.unlink()
    # Outside Git there is no commit to stamp: said, and the verdict is the gate's.
    bare = p.side / "no-git"
    shutil.copytree(str(p.d), str(bare), ignore=shutil.ignore_patterns(".git"))
    out = p.affected(cwd=bare)
    lines = [ln for ln in out.stdout.splitlines() if ln.strip()]
    expect(out.returncode == 0 and lines[-1] == PASS and lines[-2] == "Stamp not written: this is not a Git checkout with a commit, so the pass is of these files only.",
           "outside Git: rc=%s %r" % (out.returncode, lines[-2:]))
    # From a task's worktree: the stamp is in the main checkout's git dir, and it is the worktree's tip.
    wt = p.side / "wt"
    r.g(p.d, "worktree", "add", "-q", "-b", "feat/x", str(wt))
    (wt / "src" / "app.txt").write_text("one\ntwo\nthree\nwt\n", encoding="utf-8")
    r.g(wt, "add", "-A")
    r.g(wt, "commit", "-q", "-m", "in the worktree")
    third = p.tip(wt)
    expect(not p.stamp().exists(), "no stamp before the worktree's run")
    out = p.affected(cwd=wt)
    expect(out.returncode == 0 and last(out) == PASS, "the worktree passes: rc=%s %s" % (out.returncode, tail(out)))
    expect(p.stamp().is_file() and p.stamp_text() == third + "\n" and third != second, "main checkout's git dir, the worktree's tip: %r" % (p.stamp_text(),))
    expect(not list((p.d / ".git" / "worktrees").glob("*/uak-out")) and not (wt / "uak-out").exists(), "nowhere else")
    return "tip's SHA in the main checkout's git dir; none when dirty, failed, listed or the gate's call"


def no_adapter_is_said_as_before(r):
    p = Project(r, "none")
    out = p.affected(merged=False)
    expect(out.returncode == 0 and last(out) == TODAY, "today's line and exit 0: rc=%s %r | %r" % (out.returncode, out.stdout[-300:], out.stderr[-300:]))
    expect("PRODUCT_PASS" not in out.stdout + out.stderr and "smoke-init.sh gate" not in out.stdout + out.stderr and "Stamp" not in out.stdout,
           "nothing of the product smoke is said: " + tail(out))
    expect(not p.stamp().exists() and not (p.d / ".git" / "uak-out").exists(), "no stamp, no folder for it")
    # --package-only --affected: the same line.
    out = p.sh(r.bash, ".uak/bin/smoke", "--package-only", "--affected")
    expect(out.returncode == 0 and last(out) == TODAY, "with --package-only too: rc=%s %s" % (out.returncode, tail(out)))
    # --list with an adapter: the adapter is not run, the line is today's.
    q = lint_project(r, "list")
    out = q.affected("--list", merged=False)
    expect(out.returncode == 0 and last(out) == TODAY and q.records() == [] and not q.stamp().exists(),
           "--list never runs the adapter: rc=%s %r %s" % (out.returncode, q.records(), tail(out)))
    return "today's PRODUCT_UNVERIFIED line, exit 0; --list unchanged"


def affected_and_the_gate_agree(r):
    """The table. Each row: a project, what is done to it, the verdict line and exit status both must give."""
    def marker(p):
        (p.d / "src" / "app.txt").write_text("one\ntwo LINT_MARKER\n", encoding="utf-8")

    def big(p):
        (p.d / "tools" / "lines").write_text("10000\n", encoding="utf-8")

    def big_marker(p):
        big(p); marker(p)

    def tamper(p):
        with open(str(p.d / ".uak" / "bin" / "smoke-project"), "a", encoding="utf-8") as fh:
            fh.write("# edited after init-smoke\n")

    def unverified(p):
        prov = p.d / ".uak" / "bin" / ".smoke-project.provenance"
        prov.write_text(prov.read_text(encoding="utf-8").replace("Product-Result: PASS", "Product-Result: UNVERIFIED"), encoding="utf-8")

    def not_executable(p):
        os.chmod(str(p.d / ".uak" / "bin" / "smoke-project"), 0o644)

    rows = [
        ("pass", dict(command=LINT_CMD), None, PASS, 0, ["tools/lint.py", "--strict"]),
        ("fail", dict(command=LINT_CMD), marker, FAIL1, 1, ["tools/lint.py", "--strict"]),
        ("boot", dict(command=BOOT_CMD), None, PASS, 0, ["tools/app.py"]),
        ("adopted-pass", dict(adopt="python3 tools/lint.py --from-ci"), None, PASS, 0, ["tools/lint.py", "--from-ci"]),
        ("adopted-fail", dict(adopt="python3 tools/lint.py --from-ci"), marker, FAIL1, 1, ["tools/lint.py", "--from-ci"]),
        ("big-pass", dict(command=LINT_CMD), big, PASS, 0, ["tools/lint.py", "--strict"]),
        ("big-fail", dict(command=LINT_CMD), big_marker, FAIL1, 1, ["tools/lint.py", "--strict"]),
        ("edited", dict(command=LINT_CMD), tamper, "PRODUCT_UNVERIFIED: adapter modified or initial command unvalidated; exit 2.", 2, None),
        ("unvalidated", dict(command=LINT_CMD), unverified, "PRODUCT_UNVERIFIED: adapter modified or initial command unvalidated; exit 2.", 2, None),
        ("mode-lost", dict(command=LINT_CMD), not_executable, PASS, 0, ["tools/lint.py", "--strict"]),
    ]
    for name, kw, change, verdict, rc, argv in rows:
        p = Project(r, "t-" + name, **kw)
        try:
            if change:
                change(p)
            p.reset()
            mine = p.affected()
            mine_recs = p.records()
            stop_pid(p.pid)
            p.reset()
            gate = p.gate()
            gate_recs = p.records()
            expect(mine.returncode == rc and gate.returncode == rc, "%s: both exit %d: affected %s, gate %s | %s" % (name, rc, mine.returncode, gate.returncode, tail(mine)))
            expect(last(mine) == verdict and last(gate) == verdict, "%s: both end with the same verdict line: %r vs %r" % (name, last(mine), last(gate)))
            if argv is None:
                expect(mine_recs == [] and gate_recs == [], "%s: neither ran the command: %r %r" % (name, mine_recs, gate_recs))
            else:
                key = lambda recs: [(x["argv"], x["cwd"]) for x in recs]
                expect(key(mine_recs) == [(argv, ".")] and key(gate_recs) == [(argv, ".")],
                       "%s: both ran the same command once, from the root: %r vs %r" % (name, mine_recs, gate_recs))
            if name.startswith("big"):
                units = [ln for ln in mine.stdout.splitlines() if ln.startswith("checked unit ")]
                expect(len(units) == 10000 and units[0] == "checked unit 0: clean" and units[-1] == "checked unit 9999: clean",
                       "%s: every one of the 10,000 lines is shown, in order: %d" % (name, len(units)))
            if name == "big-fail":
                expect("First failing line (line 5001 of the product smoke's output): src/app.txt:2: error: marker found" in mine.stdout,
                       "the failing line in the middle of 10,000 is named: " + mine.stdout[-400:])
            if name == "boot":
                expect("BOOT_PASS: /health answered 200" in mine.stdout and "BOOT_PASS: /health answered 200" in gate.stdout, "both booted the app: " + tail(mine))
                expect(p.pid.is_file(), "the app wrote its pid")
                expect(not alive(int(p.pid.read_text(encoding="utf-8"))), "the app is stopped after the gate's run")
        finally:
            stop_pid(p.pid)
    # A smoke-init.sh that ends with no verdict line (the script died): the verdict is written from its exit status.
    p = lint_project(r, "t-no-verdict")
    lib = p.d / ".uak" / "bin" / "lib" / "smoke-init.sh"
    lib.write_text("echo 'it died'\nexit 7\n", encoding="utf-8")
    out = p.affected()
    expect(out.returncode == 7 and last(out) == "PRODUCT_FAIL: adapter exit=7" and "it died" in out.stdout, "no verdict line and exit 7: rc=%s %s" % (out.returncode, tail(out)))
    lib.write_text("echo 'PRODUCT_FAIL: said, then it passed'\nexit 0\n", encoding="utf-8")
    out = p.affected()
    expect(out.returncode == 0 and last(out) == PASS and "said, then it passed" in out.stdout, "a line the status contradicts is not the verdict: rc=%s %s" % (out.returncode, tail(out)))
    lib.write_text("echo 'PRODUCT_PASS: current adapter exited 0.'\nexit 3\n", encoding="utf-8")
    out = p.affected()
    expect(out.returncode == 3 and last(out) == "PRODUCT_FAIL: adapter exit=3", "a pass line with a failing status is not the verdict: rc=%s %s" % (out.returncode, tail(out)))
    # The gate's call is the one compared above: no flag, both streams in one file.
    src = (r.package / ".uak" / "bin" / "lib" / "review-merge.sh").read_text(encoding="utf-8")
    body = src[src.index("\nrm_run_smoke() {"):]
    body = body[:body.index("\n}\n")]
    expect('bash .uak/bin/smoke) > "$TXROOT/gate-smoke.log" 2>&1' in body and "--affected" not in body, "rm_run_smoke runs the smoke with no flag: " + body[-200:])
    return "%d projects: same exit status, same verdict line, same command" % len(rows)


def a_hanging_boot_is_bounded_and_stopped(r):
    """The gate puts no clock on the adapter; the boot smoke has its own (UAK_SMOKE_BOOT_TIMEOUT) and stops the process
    tree it started. `smoke --affected` is bounded by the same clock and leaves the same nothing."""
    p = Project(r, "hang", command=BOOT_CMD)
    try:
        stop_pid(p.pid)
        (p.d / "tools" / "hang").write_text("", encoding="utf-8")
        p.commit("it hangs")
        for who in ("affected", "gate"):
            p.reset()
            started = time.monotonic()
            out = (p.affected if who == "affected" else p.gate)(env={"UAK_SMOKE_BOOT_TIMEOUT": "4"})
            took = time.monotonic() - started
            expect(out.returncode == 1 and last(out) == FAIL1, "%s: PRODUCT_FAIL and exit 1: rc=%s %s" % (who, out.returncode, tail(out)))
            expect("BOOT_FAIL: no answer from /health" in out.stdout and "within 4s" in out.stdout, "%s: the boot's own bound ended it: %s" % (who, tail(out)))
            expect(took < 120, "%s: bounded (%.0f s)" % (who, took))
            expect(p.pid.is_file(), "%s: the app started and wrote its pid" % who)
            pid = int(p.pid.read_text(encoding="utf-8"))
            end = time.monotonic() + 10
            while alive(pid) and time.monotonic() < end:
                time.sleep(0.2)
            expect(not alive(pid), "%s: the hanging app (pid %d) is stopped" % (who, pid))
            if who == "affected":
                expect("First failing line (line 1 of the product smoke's output): BOOT_FAIL: no answer from /health" in out.stdout, "the cause is named: " + tail(out))
                expect(not p.stamp().exists(), "no stamp")
    finally:
        stop_pid(p.pid)
    return "bounded by the boot's clock in both, the app's pid gone"


def the_adapter_gets_the_gates_environment(r):
    """rm_gate_env and rm_run_smoke: the virtualenv of the checkout, else of the main checkout, first on PATH (Scripts
    before bin), UAK_MAIN_CHECKOUT, and no identity of the caller."""
    p = lint_project(r, "env")
    wt = p.side / "wt"
    r.g(p.d, "worktree", "add", "-q", "-b", "feat/env", str(wt))
    ids = {"UAK_AGENT": "kit-x", "UAK_TASK": "T-1", "UAK_SESSION": "s1", "UAK_AGENT_HUMAN": "h"}

    def run_in_wt():
        p.reset()
        out = p.affected(cwd=wt, env=ids)
        expect(out.returncode == 0 and last(out) == PASS, "passes in the worktree: rc=%s %s" % (out.returncode, tail(out)))
        recs = p.records()
        expect(len(recs) == 1, "one run: %r" % (recs,))
        return recs[0]

    rec = run_in_wt()
    expect(os.path.isdir(rec["main"]) and os.path.samefile(rec["main"], str(p.d)), "UAK_MAIN_CHECKOUT is the main checkout: %r" % (rec["main"],))
    expect(rec["ids"] == ["", "", "", ""], "the caller's identity does not reach the project's check: %r" % (rec["ids"],))
    # Git Bash puts its own folders first on PATH in every bash it starts, so the place is read against the caller's
    # first folder (the python shim), not as "the first entry".
    def place(rec, folder):
        hits = [i for i, e in enumerate(rec["path"]) if e and os.path.isdir(e) and os.path.samefile(e, str(folder))]
        return hits[0] if hits else None

    shim = Path(py_shim(r))
    expect(place(rec, shim) is not None, "the caller's PATH reaches the adapter: %r" % (rec["path"][:6],))
    inside = [e for e in rec["path"] if Path(e).name in ("bin", "Scripts") and Path(e).parent.name in (".venv", "venv")]
    expect(inside == [], "no virtualenv: none is put on PATH: %r" % (inside,))
    for where, sub in ((p.d / "venv", "bin"), (wt / "venv", "bin"), (p.d / ".venv", "bin"), (wt / ".venv", "bin"), (wt / ".venv", "Scripts")):
        (where / sub).mkdir(parents=True)
        rec = run_in_wt()
        inside = [e for e in rec["path"] if Path(e).name in ("bin", "Scripts") and Path(e).parent.name in (".venv", "venv")]
        expect(len(inside) == 1 and os.path.isdir(inside[0]) and os.path.samefile(inside[0], str(where / sub)),
               "%s/%s of %s, and only it, is put on PATH: %r" % (where.name, sub, where.parent.name, inside))
        expect(place(rec, where / sub) < place(rec, shim), "before the caller's PATH: %r" % (rec["path"][:6],))
    return "main checkout, virtualenv first, no caller identity"


TESTS = [affected_runs_the_adapter, a_failing_adapter_fails_affected, a_pass_writes_the_stamp, no_adapter_is_said_as_before,
         affected_and_the_gate_agree, a_hanging_boot_is_bounded_and_stopped, the_adapter_gets_the_gates_environment]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    for k in [k for k in os.environ if k.startswith("UAK_") or k.startswith("SAP_")]:   # nothing of the caller reaches the fixtures
        os.environ.pop(k, None)
    failed = passed = 0
    with tempfile.TemporaryDirectory(prefix="uak-smoke-affected-product-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        for test in [t for t in TESTS if not args.case or t.__name__ in args.case]:
            started = time.monotonic()
            try:
                note = test(runner)
                passed += 1
                print("PASS %s (%s, %.2fs)" % (test.__name__, note, time.monotonic() - started), flush=True)
            except Exception as exc:  # noqa: BLE001
                failed += 1
                print("FAIL %s (%s: %s)" % (test.__name__, type(exc).__name__, str(exc)[:2500]), flush=True)
    print("SMOKE_AFFECTED_PRODUCT_RESULT %s passed=%d failed=%d" % ("PASS" if not failed else "FAIL", passed, failed))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
