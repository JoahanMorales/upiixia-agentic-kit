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
OS picked and is stopped by the pid it wrote, in a `finally`.

Round 3: that "gate's own call" is a line of this file, good for the table (same verdict, same command) and blind to
what `uak` exports before it (a check that LC_ALL=C changes passed the comparison twice). The environment case gets its
gate side from a real `uak merge` (class RealGate).

Round 4: what `uak` takes AWAY counts as much as what it sets. The names come from the engine's own `unset` and `export`
lines (engine_names), and one caller starts both commands through a Git alias, as a hook or an alias of a team does."""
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

import test_review_merge as rm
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
        """The line rm_run_smoke runs, written again here: no flag, the gate's unsets, both streams in one log. NOT the
        gate: nothing `uak` exports before that line is here. Enough for a verdict or a command; the adapter's
        environment is compared against a real `uak merge` (RealGate)."""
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
    if os.name == "nt":   # round 2: what follows reads text with grep, sed and the kit's cleaner, the same on every system
        return "PRODUCT_FAIL, the exit status, the first failing line (Windows: " + WINDOWS_WHY + ": the 9 runs on how the line is chosen, cleaned and cut run on Linux and macOS)"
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
    if os.name != "nt":   # round 3: four runs that read `git status` and one file, the same on every system (WINDOWS_WHY)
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
    if p.stamp().exists():
        p.stamp().unlink()
    # A stamp that cannot be written is said; the pass stays a pass.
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
        if os.name == "nt" and name not in WINDOWS_ROWS:
            continue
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
    if os.name == "nt":
        left = [row[0] for row in rows if row[0] not in WINDOWS_ROWS]
        return "%d of %d projects on Windows (%s); not run there, %s: %s and the three verdicts written from the exit status" % (
            len(rows) - len(left), len(rows), ", ".join(WINDOWS_ROWS), WINDOWS_WHY, ", ".join(left))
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
    places = ((p.d / "venv", "bin"), (wt / "venv", "bin"), (p.d / ".venv", "bin"), (wt / ".venv", "bin"), (wt / ".venv", "Scripts"))
    if os.name == "nt":   # round 3: the main checkout's, then the worktree's Scripts (Windows' own folder); the order of the
        places = (places[0], places[4])   # three between is a loop of the block, the same on every system (WINDOWS_WHY)
    for where, sub in places:
        (where / sub).mkdir(parents=True)
        rec = run_in_wt()
        inside = [e for e in rec["path"] if Path(e).name in ("bin", "Scripts") and Path(e).parent.name in (".venv", "venv")]
        expect(len(inside) == 1 and os.path.isdir(inside[0]) and os.path.samefile(inside[0], str(where / sub)),
               "%s/%s of %s, and only it, is put on PATH: %r" % (where.name, sub, where.parent.name, inside))
        expect(place(rec, where / sub) < place(rec, shim), "before the caller's PATH: %r" % (rec["path"][:6],))
    return "main checkout, virtualenv first, no caller identity"


TESTS = [affected_runs_the_adapter, a_failing_adapter_fails_affected, a_pass_writes_the_stamp, no_adapter_is_said_as_before,
         affected_and_the_gate_agree, a_hanging_boot_is_bounded_and_stopped, the_adapter_gets_the_gates_environment]


# Round 2 (review of kit-r2, 2026-12-22). On Windows this file took 156 to 241 s (the limit of a second run is 300 s and
# the longest Windows shard was at 79.7 % of its 80 %), so there it keeps what Windows can read differently: the paths
# (worktree, virtualenv Scripts), the process tree of a boot, the console's code page. What only compares text or Git's
# answers runs on Linux and macOS, each skip said with this reason.
WINDOWS_WHY = "the same on every system, and the file must stay under 170 s there"
# Round 3: the environment case costs one real merge more there, so three more groups of runs stay on Linux and macOS,
# each said where it is left out: four of a_pass_writes_the_stamp, three virtualenv places, all callers but the first.
WINDOWS_ROWS = ("pass", "fail", "mode-lost")   # the basic two, and the one a file mode decides (Windows has none)
WINDOWS_SKIPS = {"an_adapter_that_changes_tracked_files_gets_no_stamp": "git status and one printf, " + WINDOWS_WHY}

# An adapter's check that writes down the whole environment it was given, then (SAP_TICK) prints a character no cp1252
# or ASCII console can encode, as a linter's "✓ ok" does.
ENVDUMP = r"""import json, os, sys
with open(os.environ["SAP_RECORD"], "a", encoding="utf-8") as fh:
    fh.write(json.dumps({"env": dict(os.environ), "stdout": sys.stdout.encoding}) + "\n")
if os.environ.get("SAP_TICK"):
    print(chr(0x2713) + " lint ok")
"""

# An adapter with autofix: SAP_FIX=N rewrites N tracked files (src/f1.txt ...), SAP_FIX_NEW writes one that is not tracked,
# SAP_FIX_COMMIT commits what it rewrote (round 3).
FIXER = r"""import os, subprocess
from pathlib import Path
root = Path(__file__).resolve().parents[1]
for i in range(int(os.environ.get("SAP_FIX") or 0)):
    with open(str(root / "src" / ("f%d.txt" % (i + 1))), "a", encoding="utf-8") as fh:
        fh.write("fixed by the check\n")
if os.environ.get("SAP_FIX_COMMIT"):
    subprocess.run(["git", "-C", str(root), "commit", "-q", "-a", "-m", "fixed by the check"], check=True)
if os.environ.get("SAP_FIX_NEW"):
    (root / "report.tmp").write_text("left by the check\n", encoding="utf-8")
print("format: ok")
"""


def tool_project(r, name, tool, source, tests=False, files=0):
    """A project whose adapter runs `python3 tools/TOOL` (init-smoke, as a team makes it)."""
    p = Project(r, name, tests=tests)
    (p.d / "tools" / tool).write_text(source, encoding="utf-8")
    for i in range(files):
        (p.d / "src" / ("f%d.txt" % (i + 1))).write_text("line\n", encoding="utf-8")
    out = p.sh(r.bash, ".uak/bin/uak", "init-smoke", "--command", "python3 tools/" + tool)
    expect(out.returncode == 0 and "SMOKE_ADAPTER_CREATED" in out.stdout, "init-smoke: rc=%s %s %s" % (out.returncode, out.stdout[-300:], out.stderr[-600:]))
    p.reset()
    p.commit("the adapter")
    return p


# Round 3 (the second reject of kit-r2, 2026-12-22): the gate side of the environment case was a COPY of the gate's call
# written in this file, so it missed everything `uak` itself exports before it runs the project's smoke (LC_ALL=C, the
# Git Bash argument rule, net_guard's three GIT_* names) and pinned the copy's wrong values. From here on the gate side
# is a REAL `uak merge` (test_review_merge's project: a registered reviewer, an approval, `uak merge ID`), with the real
# `smoke` of this package and an adapter that writes down what it was given.

# The adapter's check: it writes its environment, NUL-separated, to $SAP_DUMP and a few facts next to it, then runs the
# one check the caller chose (SAP_CHECK). Without SAP_DUMP (init-smoke's own trial run) it does nothing.
GATE_CHECK = r"""#!/usr/bin/env bash
[ -n "${SAP_DUMP:-}" ] || exit 0
python3 tools/envdump.py || exit 9
case "${SAP_CHECK:-}" in
  sort) printf 'ana\nBeto\ncarlos\n' | sort -c ;;
  tick) python3 -c 'print(chr(0x2713) + " lint ok")' ;;
  enc) python3 -c 'import locale,sys; print(locale.getpreferredencoding(False), sys.stdout.encoding)' ;;
  files) cd web || exit 9
    for f in $(git ls-files notes); do ! grep -q FINDING "$f" || { echo "web/$f: error: finding"; exit 1; }; done ;;
esac
"""

# sort: what `sort -c` answers for three names a locale orders and C does not. tick: can this stdout print U+2713.
# enc: Python's own view of the locale and of its stdout, as text. files: a linter of the folder web/ that asks Git for
# its files from there (`cd web; lint $(git ls-files notes)`); with the GIT_DIR of whoever started it, Git takes web/ for
# the root and names none. All four are written down in every run, so the two runs are compared on each whatever check
# decides the verdict.
GATE_DUMP = r"""import json, locale, os, stat, subprocess, sys
from pathlib import Path
root = Path(__file__).resolve().parents[1]
dump = os.environ["SAP_DUMP"]
with open(dump, "wb") as fh:
    for k, v in os.environ.items():
        fh.write(("%s=%s" % (k, v)).encode("utf-8", "surrogateescape") + b"\0")
mask = os.umask(0)
os.umask(mask)
sig = "not read on this system"
try:   # of the adapter's shell (this interpreter changes its own): the signals it was started with ignored or blocked
    with open("/proc/%d/status" % os.getppid(), encoding="ascii") as fh:
        sig = " ".join(ln.strip() for ln in fh if ln.startswith(("SigIgn", "SigBlk")))
except OSError:
    pass
try:
    tick = "prints"
    chr(0x2713).encode(sys.stdout.encoding or "ascii")
except UnicodeError:
    tick = "cannot print"
names = "not run on Windows (this interpreter would start Windows' own sort)"
if os.name != "nt":
    names = subprocess.run(["sort", "-c"], input=b"ana\nBeto\ncarlos\n", stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode
files = subprocess.run(["git", "ls-files", "notes"], cwd=str(root / "web"), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL).stdout.decode("utf-8", "replace").split()
with open(dump + ".facts", "w", encoding="utf-8") as fh:
    json.dump({"cwd": os.path.relpath(os.getcwd(), str(root)), "tty": [os.isatty(n) for n in (0, 1, 2)],
               "kind": [stat.S_IFMT(os.fstat(n).st_mode) for n in (0, 1, 2)], "umask": mask, "signals": sig,
               "enc": "%s %s" % (locale.getpreferredencoding(False), sys.stdout.encoding), "tick": tick, "sort": names, "files": files}, fh)
"""

# What may differ between the environment `smoke --affected` gives the adapter and the one a real `uak merge` gives it,
# each with its reason. Every other name must be there in both with the same value.
ENV_DIFFERS = {
    # rm_gate_env: 9100 + (pid % 80) * 10, the next free pair, and the block does the same with its own process id.
    # The case checks that both are set, both in the gate's range, and neither is the caller's.
    "UAK_PORT": "a gate port each run picks from its own process id",
    # Both write it as `pwd -P` does. The case checks they name the same folder (not the same text: a Windows
    # interpreter is handed a path Git Bash rewrote).
    "UAK_MAIN_CHECKOUT": "the main checkout: the same folder, checked with samefile",
    # The gate runs the smoke in its candidate clone, --affected in the author's checkout. The case checks that the
    # adapter's working directory is the root of the repository in both.
    "PWD": "the gate's candidate clone against the author's checkout; the adapter starts at the root in both",
    "OLDPWD": "where each run was before it went to that root",
    # bash writes the path of the command it last started; the two runs start different ones before the adapter.
    "_": "bash's own note of the last command it ran",
    # `uak merge` is a shell that starts the smoke; --affected IS the smoke: the gate's adapter is deeper. No line of
    # the block tries to match it, and no check may depend on the shell's depth. Checked: a number in both.
    "SHLVL": "the gate is `uak` starting smoke, --affected is smoke itself; no check may depend on the shell's depth",
}
# test_gate_environment's caller of `uak merge`, and a port of its own as a task's worktree has (the gate gives another).
GATE_CALLER = {"UAK_NOW": "1000030", "UAK_REMOTE": "origin", "UAK_HUMAN": "", "UAK_PORT": "8190"}
GATE_SMOKE_RED = "Smoke red or product unverified"

# The one name an `export` of the engine takes from a variable: the .uak-env loop's (the worktree's identity). What it can
# be is in the loop's case pattern; the gate takes all of them away before the smoke (rm_run_smoke).
ENGINE_DYNAMIC = {"$hack_key": ("UAK_AGENT", "UAK_SESSION", "UAK_TASK")}


def engine_names(r):
    """The names in the `unset` and `export` lines of this package's bin/uak: (unset, exported at its head, exported from
    .uak-env). Read from the file, so a name added there is asked of the block without anybody editing this test; a
    line this cannot read, or none, is a failure and never an empty list."""
    unset, exported, identity, first = [], [], [], None
    for n, line in enumerate((r.package / ".uak" / "bin" / "uak").read_text(encoding="utf-8").splitlines(), 1):
        if line.lstrip().startswith("#"):
            continue
        for word, args in re.findall(r"(?:^|[\s;&|({])(unset|export)[ \t]+([^;&|)}]*)", re.sub(r"\s#.*", "", line)):
            names = []
            for token in args.split():
                name = token.strip("\"'").split("=", 1)[0]
                names += ENGINE_DYNAMIC.get(name, (name,))
            expect(names and all(re.match(r"[A-Za-z_][A-Za-z0-9_]*$", x) for x in names),
                   "bin/uak:%d: the names of this %s line can be read: %r" % (n, word, line.strip()))
            head = not line[:1].isspace()
            if word == "unset":
                first = first or (names if head else None)
                unset += names
            else:
                (exported if head else identity).extend(names)
    expect(first and all(x.startswith("GIT_") for x in first), "bin/uak has the unset line of Git's names at its head: found %r" % (first,))
    expect(exported, "bin/uak has export lines at its head: found none")
    return unset, exported, identity


class RealGate:
    """test_review_merge's project (a bare remote, one clone and one worktree per task, UAK_HUMAN only to register the
    reviewer of this throwaway project) with this package's real `smoke`, one test file and the adapter above. Each task
    is handed in and approved; row() runs `smoke --affected` in the task's worktree, then `uak merge` for real, with
    the same caller's environment, and returns what the adapter wrote down in each."""

    def __init__(self, r, name, count):
        self.r, self.used = r, 0
        f = self.f = rm.fixture(r, "sap-" + name, count=count)
        seed = f.seed
        shutil.copy2(str(r.package / ".uak" / "bin" / "smoke"), str(seed / ".uak" / "bin" / "smoke"))   # the fixture's was a stub
        for stale in (seed / ".uak" / "bin" / "smoke-project", seed / ".uak" / "bin" / ".smoke-project.provenance"):
            if stale.exists():
                stale.unlink()
        # One test file (package mode, as in the kit's own repository, without the suite's minutes at each run).
        shutil.rmtree(str(seed / ".uak" / "tests"))
        (seed / ".uak" / "tests").mkdir()
        (seed / ".uak" / "tests" / "test_gamma.py").write_text("print('RAN gamma')\n", encoding="utf-8")
        (seed / "tools").mkdir()
        (seed / "tools" / "check.sh").write_text(GATE_CHECK, encoding="utf-8")
        (seed / "tools" / "envdump.py").write_text(GATE_DUMP, encoding="utf-8")
        (seed / "web" / "notes").mkdir(parents=True)
        (seed / "web" / "notes" / "page.txt").write_text("FINDING\n", encoding="utf-8")   # what the check `files` refuses
        self.path = py_shim(r) + os.pathsep + r.env.get("PATH", "")
        out = r.run([r.bash, ".uak/bin/uak", "init-smoke", "--command", "bash tools/check.sh"], cwd=str(seed), env={"PATH": self.path}, allowed=None)
        expect(out.returncode == 0 and "SMOKE_ADAPTER_CREATED" in out.stdout, "init-smoke: rc=%s %s %s" % (out.returncode, out.stdout[-300:], out.stderr[-600:]))
        r.g(seed, "add", "-A")
        r.g(seed, "commit", "-q", "-m", "fixture: the real smoke and an adapter that writes down its environment")
        r.g(seed, "push", "-q", "origin", "main")
        f.main_head = r.g(f.remote, "rev-parse", "main").stdout.strip()
        for clone, worktree in zip(f.clones, f.worktrees):
            r.g(clone, "fetch", "-q", "origin", "main")
            r.g(worktree, "reset", "-q", "--hard", "origin/main")
        rm.judge(f)
        self.side = Path(tempfile.mkdtemp(prefix="sap-%s-side-" % name, dir=str(r.scratch)))
        self.dump = self.side / "adapter.env"

    def seen(self):
        """What the adapter wrote in the run that just ended (None: it did not run), and the files are taken away."""
        facts = Path(str(self.dump) + ".facts")
        if not (self.dump.is_file() and facts.is_file()):
            return None
        env = {}
        for item in self.dump.read_bytes().split(b"\0"):
            if item:
                k, _, v = item.decode("utf-8", "surrogateescape").partition("=")
                env[k] = v
        got = dict(json.loads(facts.read_text(encoding="utf-8")), env=env)
        self.dump.unlink()
        facts.unlink()
        return got

    def caller_names(self, names):
        """A caller that has every one of these names. Git's are the true places of the next task's worktree, so that the
        smoke itself still works; any other is a text no script sets."""
        clone, wt = self.f.clones[self.used], self.f.worktrees[self.used]
        ask = lambda what: self.r.g(wt, "rev-parse", what).stdout.strip()
        git_dir, common = ask("--absolute-git-dir"), (clone / ".git").as_posix()
        known = {"GIT_DIR": git_dir, "GIT_WORK_TREE": wt.as_posix(), "GIT_INDEX_FILE": git_dir + "/index", "GIT_PREFIX": "web/",
                 "GIT_COMMON_DIR": common, "GIT_OBJECT_DIRECTORY": common + "/objects",
                 "GIT_ALTERNATE_OBJECT_DIRECTORIES": (self.f.remote / "objects").as_posix()}
        return {k: known.get(k, "the caller's " + k) for k in names}

    def row(self, check, env, unset=(), alias=False):
        """alias: both commands are started by Git, as `git sap-run COMMAND` in the task's worktree and in its clone."""
        f, r, i = self.f, self.r, self.used
        self.used += 1
        task, agent = "HACK-%03d" % (i + 1), "agent-%d" % (i + 1)
        f.claim(i, task)
        tip = rm.publish(f, i, task)
        f.hack(i, "done", task, "--pr", "https://example.test/pull/%d" % (i + 1), "--evidence", "x", "--no-red", "fixture", now=1000010)
        rm.approve(f, task, tip)
        e = dict(GATE_CALLER, UAK_AGENT=agent, PATH=self.path, SAP_DUMP=str(self.dump), SAP_CHECK=check)
        e.update(env)
        # The suite's runner sets GIT_TERMINAL_PROMPT for its own Git calls: taken away, so that what `uak` gives the
        # project's check (net_guard) is seen in the gate's run and asked of --affected.
        pre = ["env"] + [x for k in ("UAK_SMOKE_TESTS", "UAK_SMOKE_GATE_NONE", "GIT_TERMINAL_PROMPT") + tuple(unset) for x in ("-u", k)]
        if alias:
            r.g(f.clones[i], "config", "alias.sap-run", '!f() { "$@"; }; f')   # the worktree reads the same config
            pre += [r.git, "sap-run"]
            given = r.run(pre + ["env"], cwd=str(f.worktrees[i]), env=e).stdout
            expect(re.search(r"(?m)^GIT_DIR=.", given) and re.search(r"(?m)^GIT_PREFIX=", given), "Git gives what its alias starts GIT_DIR and GIT_PREFIX in a linked worktree")
        stamp = f.clones[i] / ".git" / "uak-out" / "smoke-affected"
        mine = r.run(pre + [r.bash, "-c", "bash .uak/bin/smoke --affected 2>&1"], cwd=str(f.worktrees[i]), env=e, allowed=None)
        a = self.seen()
        stamped = stamp.is_file() and stamp.read_text(encoding="utf-8") == tip + "\n"
        expect(stamped or not stamp.exists(), "%s: a stamp is this tip's or none: %r" % (task, stamp.read_text(encoding="utf-8") if stamp.is_file() else None))
        gate = r.run(pre + [r.bash, ".uak/bin/uak", "merge", task], cwd=str(f.clones[i]), env=e, allowed=None)
        g = self.seen()
        said = gate.stdout + gate.stderr
        merged = gate.returncode == 0 and "INTEGRATED" in gate.stdout
        expect(merged or GATE_SMOKE_RED in said, "%s: the real gate merged or refused on its smoke, nothing else: rc=%s %s" % (task, gate.returncode, said[-900:]))
        expect(a is not None and g is not None, "%s: the adapter ran under --affected and under `uak merge`: %s | %s" % (task, tail(mine), said[-600:]))
        return {"mine": mine, "a": a, "stamped": stamped, "gate": gate, "g": g, "merged": merged, "tip": tip}


ALIAS_CALLER = "a Git alias in a linked worktree, PYTHONUTF8=0"
NAMES_CALLER = "LC_ALL=C and every name bin/uak unsets or exports"


def have_locale(name):
    """Whether this machine has the locale (CI runners have C.UTF-8 and little else; Windows has no `locale`)."""
    try:
        out = subprocess.run(["locale", "-a"], capture_output=True, text=True, timeout=30).stdout
    except (OSError, subprocess.SubprocessError):
        return False
    norm = lambda x: x.strip().lower().replace("-", "")
    return norm(name) in [norm(x) for x in out.splitlines()]


def the_adapters_environment_equals_the_gates(r):
    """The two rejects were one class: something in the adapter's environment differed from the gate's, so a check
    passed here, got the stamp and was refused at the gate (round 1: the two Python variables `smoke` exports for its
    own tests; round 2: LC_ALL=C, which `uak` exports before anything else). Each row: one task of a throwaway
    project, `smoke --affected` in its worktree, then a real `uak merge` of it, under the same caller. The adapter's
    environment is compared name by name (ENV_DIFFERS lists what may differ, and why), and so are its streams, its
    working directory, its umask and its ignored signals; the four checks answer the same in both; the verdict is
    the same and the stamp is there exactly when the gate merges. Round 4 (third reject): what `uak` UNSETS. The first
    caller is Git (an alias in the task's linked worktree); another has every name of the engine's own lines."""
    unset_names, exported, identity = engine_names(r)
    coll = "es_MX.UTF-8" if have_locale("es_MX.UTF-8") else "en_US.UTF-8" if have_locale("en_US.UTF-8") else "C.UTF-8"
    lang = ("LC_ALL", "LC_COLLATE", "LC_CTYPE", "LANGUAGE")
    py = ("PYTHONUTF8", "PYTHONIOENCODING")
    rows = [
        # what the caller has, the check that decides the verdict, the caller's variables, the names it does not have
        (ALIAS_CALLER, "files", {"PYTHONUTF8": "0"}, lang + py[1:]),
        ("PYTHONUTF8=0", "tick", {"PYTHONUTF8": "0"}, lang + py[1:]),
        ("LANG=%s, no LC_ALL" % coll, "sort", {"LANG": coll}, lang + py),
        ("LC_ALL=en_US.UTF-8", "enc", {"LC_ALL": "en_US.UTF-8"}, lang[1:] + py),
        (NAMES_CALLER, "tick", {"LC_ALL": "C"}, lang[1:] + py),
        ("PYTHONIOENCODING=latin-1", "tick", {"PYTHONIOENCODING": "latin-1"}, lang + py[:1]),
    ]
    # Windows runs ONE real `uak merge`: the Git alias, with UTF-8 mode off, so that its stdout is the code page (cp1252)
    # and "can it print the tick" is compared too, with every name, the streams and the working directory. The other
    # callers differ in LC_ALL, LANG, Python's own variables and more names to unset, which bash and `uak` treat the
    # same there; a merge takes 30 to 45 s on a Windows runner and the file must stay under 180 s.
    if os.name == "nt":
        rows = rows[:1]
    gate = RealGate(r, "gate", len(rows))
    verdicts = []
    for what, check, env, unset in rows:
        if what == NAMES_CALLER:
            env = dict(gate.caller_names([k for k in unset_names + exported if k not in unset]), **env)
        got = gate.row(check, env, unset, alias=what == ALIAS_CALLER)
        mine, a, g = got["mine"], got["a"], got["g"]
        expect("RAN gamma" in mine.stdout and "PACKAGE_PASS" in mine.stdout, "%s: --affected ran the test file first (package mode): %s" % (what, tail(mine)))
        ae, ge = a["env"], g["env"]
        diff = sorted(k for k in set(ae) | set(ge) if ae.get(k) != ge.get(k) and k not in ENV_DIFFERS)
        expect(diff == [], "%s: the adapter's environment under --affected equals the real gate's but for %s; they differ in %s" % (
            what, sorted(ENV_DIFFERS), ["%s: affected %r, gate %r" % (k, ae.get(k), ge.get(k)) for k in diff][:8]))
        # The engine's own lines, name by name (a name in ENV_DIFFERS would escape the comparison above).
        for k in unset_names + identity:
            expect(k not in ae and k not in ge, "%s: %s, which bin/uak unsets or the gate takes away, reaches neither adapter: affected %r, gate %r" % (what, k, ae.get(k), ge.get(k)))
        for k in exported:
            expect(k in ge and ae.get(k) == ge[k], "%s: %s, which bin/uak exports, is the same in both: affected %r, gate %r" % (what, k, ae.get(k), ge.get(k)))
        for k in ("UAK_PORT", "UAK_MAIN_CHECKOUT", "SHLVL"):
            expect(k in ae and k in ge, "%s: %s is set in both: affected %r, gate %r" % (what, k, ae.get(k), ge.get(k)))
        for who, e in (("affected", ae), ("gate", ge)):
            port = e["UAK_PORT"]
            expect(port.isdigit() and 9100 <= int(port) < 9900 and int(port) % 10 == 0, "%s: %s: UAK_PORT is a gate port (9100 to 9890, a ten), not the caller's %s: %r" % (what, who, GATE_CALLER["UAK_PORT"], port))
            expect(e["SHLVL"].isdigit(), "%s: %s: SHLVL is a number: %r" % (what, who, e["SHLVL"]))
        expect(os.path.isdir(ae["UAK_MAIN_CHECKOUT"]) and os.path.samefile(ae["UAK_MAIN_CHECKOUT"], ge["UAK_MAIN_CHECKOUT"])
               and os.path.samefile(ae["UAK_MAIN_CHECKOUT"], str(gate.f.clones[gate.used - 1])),
               "%s: UAK_MAIN_CHECKOUT is the main checkout in both: %r vs %r" % (what, ae.get("UAK_MAIN_CHECKOUT"), ge.get("UAK_MAIN_CHECKOUT")))
        for k, why in (("cwd", "the working directory, from the repository's root"), ("tty", "which of stdin, stdout and stderr is a terminal"),
                       ("kind", "what stdin, stdout and stderr are"), ("umask", "the umask"), ("signals", "the ignored and blocked signals"),
                       ("enc", "Python's own view of the locale and of its stdout"), ("tick", "whether its stdout can print the tick"),
                       ("sort", "sort -c on the three names"), ("files", "git ls-files notes, asked from web/")):
            expect(a[k] == g[k], "%s: %s: affected %r, gate %r" % (what, why, a[k], g[k]))
        expect(a["cwd"] == ".", "%s: the adapter starts at the repository's root: %r" % (what, a["cwd"]))
        # The verdict and the stamp, both ways: a pass here with its stamp is a merge there, and a refusal there is a
        # fail here with no stamp.
        passed = mine.returncode == 0 and last(mine) == PASS
        expect(passed or (mine.returncode != 0 and last(mine).startswith("PRODUCT_FAIL: ")), "%s: --affected ends with a verdict: rc=%s %s" % (what, mine.returncode, tail(mine)))
        expect(passed == got["merged"], "%s (check %s): --affected %s and the real gate %s: %s | %s" % (
            what, check, "passes" if passed else "fails", "merges" if got["merged"] else "refuses", tail(mine), (got["gate"].stdout + got["gate"].stderr)[-500:]))
        expect(got["stamped"] == got["merged"], "%s (check %s): the stamp is written (%s) exactly when the gate merges (%s)" % (what, check, got["stamped"], got["merged"]))
        verdicts.append("%s/%s %s" % (what, check, "pass" if passed else "fail"))
        expect(a["files"] == ["notes/page.txt"], "%s: Git, asked from web/, names web's file: %r" % (what, a["files"]))
        if check == "files":
            expect(not passed and not got["stamped"] and "web/notes/page.txt: error: finding" in mine.stdout, "%s: the finding in web/ is seen, at the gate and so here: %s" % (what, tail(mine)))
            expect(a["tick"] == "cannot print", "%s: with UTF-8 mode off the tick cannot be printed in either: %r" % (what, a["enc"]))
        if os.name == "nt":
            return "Windows, one real `uak merge` (%s); the other 5 callers and the port's base run on Linux and macOS, where a merge takes seconds" % verdicts[0]
        if what == NAMES_CALLER:
            expect(passed and got["merged"], "%s: the names of the caller do not fail the check: %s" % (what, tail(mine)))
        if check == "tick" and "PYTHONUTF8" in env:
            # The reviewer's reproduction: under LC_ALL=C (the gate's) and no UTF-8 mode Python's stdout is ASCII.
            expect(not passed and "UnicodeEncodeError" in mine.stdout, "%s: the tick cannot be printed at the gate, so not here: %s" % (what, tail(mine)))
        if check == "sort":
            expect(not passed and a["sort"] != 0, "%s: C puts Beto before ana, at the gate and so here: %s" % (what, tail(mine)))
    # UAK_PORT_BASE moves the gate's range (rm_gate_env: base + 1000), here too; and the caller's UAK_PORT is not it.
    p = tool_project(r, "envs", "envdump.py", ENVDUMP, tests=True)
    with open(str(p.d / ".uak" / "tests" / "test_gamma.py"), "a", encoding="utf-8") as fh:
        fh.write("# edited\n")
    out = p.affected("HEAD", env={"UAK_PORT_BASE": "20000"})
    recs = p.records()
    port = recs[0]["env"].get("UAK_PORT", "") if recs else ""
    expect(out.returncode == 0 and port.isdigit() and 21000 <= int(port) < 21800 and port != p.env["UAK_PORT"],
           "with UAK_PORT_BASE=20000 the port is in 21000 to 21790, not the caller's %s: %r %s" % (p.env["UAK_PORT"], port, tail(out)))
    return "%d real merges (%s): equal but for %s" % (len(rows), "; ".join(verdicts), ", ".join(sorted(ENV_DIFFERS)))


GATE_REFUSAL = "Smoke/Verify modified tracked files of the candidate"


def an_adapter_that_changes_tracked_files_gets_no_stamp(r):
    """A formatter with autofix, a lock file: the gate refuses a smoke that changed tracked files of the candidate, so a
    pass here is no pass there. No stamp, one line with the files; the exit status stays the gate's."""
    src = (r.package / ".uak" / "bin" / "lib" / "review-merge.sh").read_text(encoding="utf-8")
    expect("RM_REASON='%s; needs a new review'" % GATE_REFUSAL in src, "the gate's refusal still has the words the line quotes")
    p = tool_project(r, "fixer", "fix.py", FIXER, files=7)
    tip = p.tip()
    line = ('Stamp not written: the product smoke changed %s; the merge gate refuses that ("' + GATE_REFUSAL +
            '"): make the check leave tracked files as they are, or commit what it writes, then run it again.')
    out = p.affected()
    expect(out.returncode == 0 and last(out) == PASS and p.stamp_text() == tip + "\n", "a check that changes nothing: pass and stamp: rc=%s %s" % (out.returncode, tail(out)))
    expect("Stamp not written" not in out.stdout, "and nothing is said about a stamp: " + tail(out))
    # One tracked file changed during the run: pass (the gate's status), the line, and this commit's stamp goes.
    out = p.affected(env={"SAP_FIX": "1"})
    lines = [ln for ln in out.stdout.splitlines() if ln.strip()]
    expect(out.returncode == 0 and lines[-1] == PASS, "the exit status and the verdict stay the gate's: rc=%s %r" % (out.returncode, lines[-1:]))
    expect(lines[-2] == line % "1 tracked file (src/f1.txt)", "one line says which file and what the gate does: %r" % (lines[-2],))
    expect(not p.stamp().exists(), "no stamp: the one this commit had is taken away")
    # The file is still changed: a second run finds the tree dirty before it starts (the line of round 1), no stamp.
    out = p.affected()
    expect(out.returncode == 0 and not p.stamp().exists() and "1 file changed or not added" in out.stdout and "the product smoke changed" not in out.stdout,
           "a tree already dirty is not blamed on the check: " + tail(out))
    # ... and a check that changes MORE tracked files on a dirty tree is named for the new ones only.
    out = p.affected(env={"SAP_FIX": "2"})
    lines = [ln for ln in out.stdout.splitlines() if ln.strip()]
    expect(lines[-2] == line % "1 tracked file (src/f2.txt)" and not p.stamp().exists(), "only the file the run changed: %r" % (lines[-2],))
    r.g(p.d, "checkout", "-q", "--", "src")
    # Seven files: the first five, and how many more.
    out = p.affected(env={"SAP_FIX": "7"})
    lines = [ln for ln in out.stdout.splitlines() if ln.strip()]
    expect(out.returncode == 0 and lines[-1] == PASS and not p.stamp().exists()
           and lines[-2] == line % "7 tracked files (src/f1.txt, src/f2.txt, src/f3.txt, src/f4.txt, src/f5.txt and 2 more)",
           "the first five of seven: %r" % (lines[-2],))
    r.g(p.d, "checkout", "-q", "--", "src")
    # A file that is not tracked (a report, a build's output) is not what the gate refuses: pass and stamp, as before.
    out = p.affected(env={"SAP_FIX_NEW": "1"})
    expect(out.returncode == 0 and last(out) == PASS and (p.d / "report.tmp").is_file() and p.stamp_text() == tip + "\n" and "Stamp not written" not in out.stdout,
           "a new untracked file does not stop the stamp: rc=%s %s" % (out.returncode, tail(out)))
    # Round 3: a check that COMMITS what it fixed leaves a clean tree on another commit. The pass is of neither the tip
    # it started on (the files changed) nor one anybody reviewed: no stamp for either, the old tip's goes, one line.
    (p.d / "report.tmp").unlink()
    expect(p.stamp_text() == tip + "\n" and r.g(p.d, "status", "--porcelain").stdout.strip() == "", "before the committing run: the tip is stamped and the tree is clean")
    out = p.affected(env={"SAP_FIX": "1", "SAP_FIX_COMMIT": "1"})
    moved = p.tip()
    lines = [ln for ln in out.stdout.splitlines() if ln.strip()]
    expect(moved != tip and r.g(p.d, "status", "--porcelain", "--untracked-files=no").stdout.strip() == "", "the check committed: the tip moved, the tree is clean")
    expect(out.returncode == 0 and lines[-1] == PASS, "the exit status and the verdict stay the gate's: rc=%s %r" % (out.returncode, lines[-1:]))
    expect(lines[-2] == ('Stamp not written: the product smoke moved this checkout from commit %s to %s (a check that commits, or changes the branch), '
                         'so the commit here now is not the one that was checked: make the check leave the commit as it is, then run it again.') % (tip[:12], moved[:12]),
           "one line says the tip moved, from which commit to which, and nothing of the gate: %r" % (lines[-2],))
    expect(not p.stamp().exists(), "no stamp: not for the commit the check made, and the old tip's is taken away: %r" % (p.stamp_text(),))
    return "no stamp, the files named (5 at most), the gate's exit status; a check that commits: no stamp"


TESTS += [the_adapters_environment_equals_the_gates, an_adapter_that_changes_tracked_files_gets_no_stamp]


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
            if os.name == "nt" and test.__name__ in WINDOWS_SKIPS:
                print("SKIP %s (Windows: %s)" % (test.__name__, WINDOWS_SKIPS[test.__name__]), flush=True)
                continue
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
