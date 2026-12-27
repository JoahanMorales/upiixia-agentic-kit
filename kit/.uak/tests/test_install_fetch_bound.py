#!/usr/bin/env python3
"""UAK-476: the installer's fetch of an external skill has a bound (UAK_EXTERNAL_SKILLS_SECONDS, 60 s by default). Why
(2026-12-21, runs 50387706075 and 50399290967): `git fetch` waits for ever on a connection that never answers, and the
install with it. Real installs, with a stand-in for git (UAK_EXTERNAL_SKILLS_GIT) whose fetch never ends, and with the real
git against a server of this test on 127.0.0.1 that takes the connection and says nothing. Never the network."""
import argparse
import os
import select
import shlex
import signal
import socket
import subprocess
import tempfile
import threading
import time
from pathlib import Path

from test_external_skills import NAME, remote, row
from test_hack import Runner, expect, resolve_binary
from test_skills_windows_clone import repo

WINDOWS = os.name == "nt"
SAID = ("  ! external skill " + NAME + " not installed: the fetch did not end within %d s (the network, or the remote, did not "
        "answer); landings use landing-story alone")
BASES = (".claude/skills", ".agents/skills")


def stand_in(r, name, on_fetch):
    """A git that runs ON_FETCH when it is asked to fetch and is the real one for the rest; it writes down its PIDs."""
    path, pids = r.scratch / (name + ".sh"), r.scratch / (name + ".pids")
    real = shlex.quote(Path(r.git).as_posix())
    path.write_bytes(("#!/usr/bin/env bash\ncase \" $* \" in *' fetch -q '*)\n  pids=%s\n  echo $$ >> \"$pids\"\n  %s;;\nesac\nexec %s \"$@\"\n"
                      % (shlex.quote(pids.as_posix()), on_fetch, real)).encode("utf-8"))
    path.chmod(0o755)
    return path, pids


SLEEPS = "sleep 300 & echo $! >> \"$pids\"; wait; wait"
# One that notes its TERM and goes on, with a child: only a KILL ends it, whatever became of the child.
DEAF = "trap 'echo x > \"$pids.term\"' TERM; sleep 300 & echo $! >> \"$pids\"; while :; do sleep 0.2; done"


def environ(r, tsv_row, name, seconds, git=None):
    tsv, tmpd = r.scratch / (name + ".tsv"), r.scratch / (name + "-tmp")
    tsv.write_bytes((tsv_row + "\n").encode("utf-8"))
    tmpd.mkdir()
    env = {k: v for k, v in r.env.items() if k.lower() not in ("http_proxy", "https_proxy", "all_proxy")}
    env.update({"UAK_EXTERNAL_SKILLS": "on", "UAK_EXTERNAL_SKILLS_TSV": str(tsv), "TMPDIR": str(tmpd), "NO_PROXY": "*"})
    env.pop("UAK_EXTERNAL_SKILLS_SECONDS", None)
    if seconds is not None:
        env["UAK_EXTERNAL_SKILLS_SECONDS"] = seconds
    if git:
        env["UAK_EXTERNAL_SKILLS_GIT"] = git.as_posix()
    return env, tmpd


def argv(r, d, *more):
    return [r.bash, str(r.package.parent / "install.sh"), "--mode", "sprint", *more, str(d)]


def alive(r, pids):
    """Those of the PIDs that run, asked of Bash: on Windows they are Git Bash's own."""
    if not pids:
        return []
    out = subprocess.run([r.bash, "-c", 'for p in "$@"; do ! kill -0 "$p" 2>/dev/null || echo "$p"; done', "-", *pids],
                         stdout=subprocess.PIPE, universal_newlines=True, timeout=60)
    return out.stdout.split()


def read_pids(path):
    return path.read_text(encoding="utf-8").split() if path.exists() else []


def end(r, pids):
    """What a failed case left of its own stand-in."""
    left = alive(r, pids)
    if left:
        subprocess.run([r.bash, "-c", 'kill -KILL "$@" 2>/dev/null', "-", *left], timeout=60)


def install(r, d, env, *more):
    """(exit code, output), the output in a file: a process left behind that holds a pipe would keep this test waiting."""
    log = r.scratch / (d.name + ".log")
    with open(str(log), "wb") as out:
        proc = subprocess.Popen(argv(r, d, *more), stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT, env=env)
        try:
            code = proc.wait(100)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
            code = "still running after 100 s"
    return code, log.read_bytes().decode("utf-8", "replace").replace("\r\n", "\n")


# TERM to the installer alone: bash 3.2 (macOS) ends only when the command it waits for has, so there the bound ends it.
LIMIT_OF_A_STOP = "8"
CUT = {}


def cut(r):
    """One install whose fetch never ends (and takes no TERM), in a folder with an accent and a space: three cases read it."""
    if not CUT:
        git, pids = stand_in(r, "never", DEAF)
        d = repo(r, "niñó con espacio")
        env, tmpd = environ(r, row("file:///never", "a" * 40, "b" * 40), "never", "2", git)
        code, text = install(r, d, env)
        ended = time.time()
        seen = read_pids(pids)
        left = alive(r, seen)
        end(r, left)
        CUT.update(d=d, code=code, text=text, pids=seen, left=left, term=Path(str(pids) + ".term").exists(), tmp=sorted(p.name for p in tmpd.iterdir()),
                   took=ended - pids.stat().st_mtime if pids.exists() else None)
    return CUT


def silent_server():
    """A server that takes a connection and never answers. `closed` is set when the other side has gone."""
    server = socket.socket()
    server.bind(("127.0.0.1", 0))
    server.listen(5)
    took, closed = threading.Event(), threading.Event()

    def serve():
        try:
            conn = server.accept()[0]
            took.set()
            conn.settimeout(150)
            while conn.recv(4096):
                pass
        except socket.timeout:
            return
        except OSError:   # a reset: the other side was killed
            pass
        if took.is_set():
            closed.set()

    threading.Thread(target=serve, daemon=True).start()
    return server, took, closed


def a_fetch_that_never_answers_is_cut_and_said(r):
    c = cut(r)
    expect(c["pids"], "the stand-in's fetch ran: " + c["text"][-600:])
    expect(c["code"] == 0, "exit 0, not %s: %s" % (c["code"], c["text"][-600:]))
    expect(SAID % 2 in c["text"].splitlines(), "the sentence, whole, on one line: " + c["text"][-900:])
    expect(1 < c["took"] < 30, "from the fetch to the end of the install: %.1f s" % c["took"])
    # The real git and a remote that takes the connection and says nothing: what hung in CI.
    server, took, closed = silent_server()
    try:
        d = repo(r, "silent")
        env, _ = environ(r, row("http://127.0.0.1:%d/x.git" % server.getsockname()[1], "a" * 40, "b" * 40), "silent", "2")
        code, text = install(r, d, env)
        expect(took.is_set(), "git reached the server: " + text[-600:])
        expect(code == 0 and SAID % 2 in text.splitlines(), "the real git is cut too (%s): %s" % (code, text[-900:]))
        expect(closed.wait(15), "the process that held the connection (git's own child) has gone")
    finally:
        server.close()
    return "%.1f s from the fetch to the end" % c["took"]


def the_install_goes_on_without_the_skill(r):
    c = cut(r)
    d = c["d"]
    expect(c["pids"], "the stand-in's fetch ran: " + c["text"][-600:])
    expect(c["code"] == 0, "exit 0, not %s: %s" % (c["code"], c["text"][-600:]))
    for base in BASES:
        expect(not (d / base / NAME).exists(), "no half-written folder in " + base)
    expect((d / ".claude/skills/landing-story/SKILL.md").is_file() and (d / ".uak/bin/uak").is_file(), "the rest is installed")
    expect((d / ".uak/githooks/pre-commit").is_file() and not (d / ".uak/INSTALLING").exists(), "the install came to its end")
    expect(not c["tmp"] and not list((d / ".uak").glob(".ext-tmp*")), "no temporary folder is left: %s" % c["tmp"])
    return "whole but for the skill"


def no_process_is_left_behind(r):
    c = cut(r)
    expect(len(c["pids"]) == 2, "the stand-in and its child were seen: %s: %s" % (c["pids"], c["text"][-600:]))
    expect(not c["left"], "alive after the install: %s of %s" % (c["left"], c["pids"]))
    expect(c["term"], "it got a TERM before the KILL")
    if WINDOWS:
        return "none after the bound (a stop of the installer is tried on Linux and macOS: Windows has no process group and no pty)"
    # The installer is stopped while the real git waits for a server that says nothing, at a real terminal: a Ctrl-C, two
    # 50 ms apart (the review of the first version: the second one left git alive), the terminal closed, and TERM to the
    # installer alone.
    for name in ("one ctrl-c", "two ctrl-c", "closed", "term alone"):
        stopped(r, name)
    # The review of the second version: a TERM in the fetch's first 0.3 s took the folder, with git's PID in it, away before
    # the watchdog had read it. When the server sees the connection (one run of four left git), and when git has just begun.
    for n in range(1, 5):
        stopped(r, "term alone at the connection %d" % n, 0)
    for n in range(1, 3):
        stopped(r, "term alone at the start %d" % n, 0, "exec sleep 300")
    return "none, after the bound and after ten stops"


def stopped(r, name, delay=0.5, on_fetch=None):
    import pty
    label = "stop-" + name.replace(" ", "-")
    git, pids = stand_in(r, label, on_fetch or "exec %s \"$@\"" % shlex.quote(r.git))
    server, took, closed = silent_server()
    d = repo(r, label)
    env, _ = environ(r, row("http://127.0.0.1:%d/x.git" % server.getsockname()[1], "a" * 40, "b" * 40), label, LIMIT_OF_A_STOP, git)
    if name.startswith("term alone"):   # with no terminal: there the kernel would send HUP to git when the installer has ended
        with open(str(r.scratch / (label + ".log")), "wb") as out:
            pid, master = subprocess.Popen(argv(r, d, "--terminal"), stdin=subprocess.DEVNULL, stdout=out, stderr=out, env=env, start_new_session=True).pid, None
    else:
        pid, master = pty.fork()
    if pid == 0:
        try:
            os.execvpe(r.bash, argv(r, d, "--terminal"), env)
        finally:
            os._exit(127)
    ended, open_ = False, master is not None
    try:
        until = time.time() + 60
        while not (read_pids(pids) if on_fetch else took.is_set()) and time.time() < until:
            if open_ and select.select([master], [], [], 0.1)[0]:
                os.read(master, 65536)
        expect(on_fetch or took.is_set(), name + ": git reached the server")
        time.sleep(delay)
        if name == "closed":
            os.close(master)
            open_ = False
        elif name.startswith("term alone"):
            os.kill(pid, signal.SIGTERM)
        else:
            os.write(master, b"\x03")
            if name == "two ctrl-c":
                time.sleep(0.05)
                os.write(master, b"\x03")
        expect(on_fetch or closed.wait(15), name + ": the process that holds the connection has gone")
        until = time.time() + 15
        while time.time() < until and not (ended and not alive(r, read_pids(pids))):
            if open_ and select.select([master], [], [], 0)[0]:
                try:
                    os.read(master, 65536)
                except OSError:   # Linux says EIO when nobody has the other end
                    pass
            if not ended:
                got, status = os.waitpid(pid, os.WNOHANG)
                ended = got == pid
                expect(not ended or status != 0, name + ": the installer did not go on to its end")
            time.sleep(0.05)
        expect(ended, name + " ends the installer")
        expect(read_pids(pids) and not alive(r, read_pids(pids)), name + ": git has gone")
    finally:
        if not ended:
            os.kill(pid, signal.SIGKILL)
            os.waitpid(pid, 0)
        if open_:
            os.close(master)
        server.close()
        end(r, read_pids(pids))


def a_fetch_in_time_installs_as_before(r):
    url, commit, tree = remote(r, "bound")
    d = repo(r, "in-time")
    # A fetch of 3 s: a value that is not a number is the default, not 0 and not an error.
    slow, _ = stand_in(r, "slow", "sleep 3")
    env, _ = environ(r, row(url, commit, tree), "in-time", "soon", slow)
    code, text = install(r, d, env)
    expect(code == 0 and "  + external skill %s (pinned %s)" % (NAME, commit[:7]) in text.splitlines(), "installed (%s): %s" % (code, text[-900:]))
    for base in BASES:
        expect((d / base / NAME / "SKILL.md").is_file() and (d / base / NAME / "references/a.md").is_file(), base + " has the skill")
    if not WINDOWS:
        # One that ends in the last moment before the limit gets no signal (Windows starts a process too slowly for this).
        note = r.scratch / "signalled"
        last, _ = stand_in(r, "last", "trap 'echo x > %s' TERM; sleep 3" % shlex.quote(note.as_posix()))
        env, _ = environ(r, row(url, commit, tree), "last", "4", last)
        code, text = install(r, repo(r, "last"), env)
        expect(code == 0 and "  + external skill " + NAME in text and not note.exists(), "in the last moment (%s, %s): %s" % (code, note.exists(), text[-600:]))
    # An update whose fetch is cut keeps the copy that was there. 08 is eight in no base but ten.
    never, pids = stand_in(r, "never-update", SLEEPS)
    env, _ = environ(r, row(url, commit, tree), "never-update", "08", never)
    code, text = install(r, d, env, "--update", "--no-check")
    end(r, read_pids(pids))
    expect(code == 0 and SAID % 8 in text.splitlines(), "the update says it (%s): %s" % (code, text[-900:]))
    for base in BASES:
        expect((d / base / NAME / "SKILL.md").is_file() and (d / base / NAME / "references/a.md").is_file(), base + " still has the skill")
    # A fetch that ends in time and fails keeps its own sentence.
    refuses, _ = stand_in(r, "refuses", "exit 1")
    env, _ = environ(r, row(url, commit, tree), "refuses", None, refuses)
    code, text = install(r, repo(r, "refuses"), env)
    expect(code == 0 and "not installed: could not fetch %s at %s (offline or refused); landings" % (url, commit[:7]) in text, "refused (%s): %s" % (code, text[-600:]))
    return "installed, and kept by an update that is cut"


TESTS = [a_fetch_that_never_answers_is_cut_and_said, the_install_goes_on_without_the_skill, no_process_is_left_behind,
         a_fetch_in_time_installs_as_before]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    if not (args.package.resolve().parent / "install.sh").is_file():
        print("INSTALL_FETCH_BOUND_RESULT SKIP (installer tests run from the kit source checkout)")
        return 0
    fails = 0
    with tempfile.TemporaryDirectory(prefix="uak-fetch-bound-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        for test in TESTS:
            if args.case and test.__name__ not in args.case:
                continue
            started = time.monotonic()
            try:
                note = test(runner)
                print("PASS %s (%s, %.2fs)" % (test.__name__, note, time.monotonic() - started))
            except Exception as exc:  # noqa: BLE001
                fails += 1
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:2500]))
    print("INSTALL_FETCH_BOUND_RESULT %s failed=%d" % ("PASS" if not fails else "FAIL", fails))
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
