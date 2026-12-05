#!/usr/bin/env python3
"""UAK-270: `wt review ID` makes the reviewer's throw-away checkout and `wt review ID --rm` removes it.

The harvest of 2026-12-03: `git worktree add` by hand in 10 notes of 7 repositories, `worktree remove --force` blocked
12 times in 5, and the kit's own reviewer agent said `git worktree add -q ../review-ID origin/<branch>`. Now the checkout
is made by the kit, of the task's handed-in commit (its Task-Tip), next to the task worktrees, and removed only when it
carries the proof that this command made it for this project: a marker in git's own metadata of that worktree, inside
the project's git directory. A folder a person made, another clone's checkout, a symbolic link, a checkout holding the
reviewer's own files or the current directory are refused, by name, with the next step.

Real Git, a local bare remote; every project lives under this test's own temporary folder, whose path has a space and
accented letters. One shared fixture (worktree fixtures are slow on Windows); each case leaves it as it found it."""
import argparse
import concurrent.futures
import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from test_hack import Failure, Runner, expect, resolve_binary

SHARED = {}
TASK = "HACK-001"


def wt(r, f, *args, clone=1, cwd=None, allowed=None, **env):
    e = {"UAK_AGENT": "agent-%d" % (clone + 1), "UAK_REMOTE": "origin", "UAK_HUMAN": "", "UAK_NOW": "1000020"}
    e.update(env)
    return r.run([r.bash, ".uak/bin/wt" if cwd is None else str(f.clones[clone] / ".uak/bin/wt"), *map(str, args)],
                 cwd=cwd or f.clones[clone], env=e, allowed=allowed)


def text(res):
    return res.stdout + res.stderr


def review_path(f, clone=1, task=TASK):
    return f.base / ("agent-%d-wt" % (clone + 1)) / ("review-" + task.lower())


def listed(r, f, path, clone=1):
    """True when PATH is a worktree of that clone's repository (compared physically: macOS /var is a link)."""
    out = r.g(f.clones[clone], "worktree", "list", "--porcelain").stdout
    want = os.path.normcase(os.path.realpath(str(path)))
    for line in out.splitlines():
        if line.startswith("worktree "):
            if os.path.normcase(os.path.realpath(line[len("worktree "):])) == want:
                return True
    return False


def cleanup(r, f, clone=1, task=TASK):
    """The test's own cleanup (git directly, never the code under test): no review checkout is left for the next case."""
    path = review_path(f, clone, task)
    if path.is_symlink():
        path.unlink()
    if listed(r, f, path, clone):
        r.g(f.clones[clone], "worktree", "remove", "--force", path, allowed=None)
    r.g(f.clones[clone], "worktree", "prune")
    if path.is_symlink() or path.is_file():
        path.unlink()
    elif path.exists():
        shutil.rmtree(path)


def shared(r):
    if "f" in SHARED:
        return SHARED["f"]
    f = r.fixture("wr", paths={"HACK-001": "src/one.txt", "HACK-002": "src/two.txt"}, count=2)
    (f.seed / ".gitignore").write_bytes(b".env\ndist/\n")
    r.g(f.seed, "add", ".gitignore")
    r.g(f.seed, "commit", "-qm", "ignore .env and dist")
    r.g(f.seed, "push", "-q", "origin", "main")
    for clone, worktree in zip(f.clones, f.worktrees):
        r.g(clone, "pull", "-q", "--ff-only", "origin", "main")
        r.g(worktree, "merge", "-q", "--ff-only", "origin/main")
    # The reviewer's main checkout has a git-ignored .env: wt new links it into a task worktree, and so does wt review.
    (f.clones[1] / ".env").write_bytes(b"FIXTURE_KEY=fixture-value\n")
    f.claim(0, TASK)
    target = f.worktrees[0] / "src/one.txt"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(b"ready\n")
    r.g(f.worktrees[0], "add", "src/one.txt")
    r.g(f.worktrees[0], "commit", "-qm", "Implement HACK-001")
    r.g(f.worktrees[0], "push", "-q", "origin", f.branches[0])
    f.tip = r.g(f.worktrees[0], "rev-parse", "HEAD").stdout.strip()
    f.hack(0, "done", TASK, "--pr", "https://example.test/pull/1", "--evidence", "fixture criterion met", now=1000010)
    f.claim(1, "HACK-002", now=1000011)  # a task with no hand-in: no Task-Tip
    SHARED["f"] = f
    return f


def head_of(r, path):
    return r.g(path, "rev-parse", "HEAD").stdout.strip()


def wt_review_makes_a_checkout_of_the_handed_in_sha(r):
    f = shared(r)
    cleanup(r, f)
    path = review_path(f)
    res = wt(r, f, "review", TASK)
    out = text(res)
    expect(res.returncode == 0 and "WT_REVIEW: " + TASK in res.stdout, "made: rc %d %s" % (res.returncode, out[-1500:]))
    expect(path.is_dir() and listed(r, f, path), "a worktree next to the task worktrees: %s\n%s" % (path, out))
    expect(head_of(r, path) == f.tip, "the checkout is the handed-in commit %s, not %s" % (f.tip, head_of(r, path)))
    expect(r.g(path, "symbolic-ref", "-q", "HEAD", allowed=None).returncode != 0, "detached: no branch")
    expect(f.tip in res.stdout and "review-hack-001" in res.stdout, "prints the commit and the path: " + res.stdout)
    expect("bash .uak/bin/wt review HACK-001 --rm" in res.stdout, "prints the command that removes it: " + res.stdout)
    env = path / ".env"
    expect(env.exists() and env.read_bytes() == b"FIXTURE_KEY=fixture-value\n", "the .env reaches it, as wt new does")
    if os.name != "nt":
        expect(env.is_symlink(), "a link (a copy on Windows), as wt new makes")
    expect(not (path / ".uak-env").exists(), "a review checkout has no identity file")
    # Run again: the same checkout is reused, said so; nothing else is made.
    again = wt(r, f, "review", TASK)
    expect(again.returncode == 0 and "reusing" in text(again) and head_of(r, path) == f.tip, "reused: " + text(again))
    # Something else checked out in it: not reused as if it were the handed-in commit.
    r.g(path, "checkout", "-q", "--detach", "HEAD~1")
    other = wt(r, f, "review", TASK)
    expect(other.returncode != 0 and "no longer at the handed-in commit" in text(other), "not reused: " + text(other))
    r.g(path, "checkout", "-q", "--detach", f.tip)
    # The owner pushes after the hand-in: the checkout stays the handed-in commit, and the command says so.
    (f.worktrees[0] / "src/one.txt").write_bytes(b"ready, and more\n")
    r.g(f.worktrees[0], "commit", "-qam", "after the hand-in")
    r.g(f.worktrees[0], "push", "-q", "origin", f.branches[0])
    cleanup(r, f)
    moved = wt(r, f, "review", TASK)
    mt = text(moved)
    expect(moved.returncode == 0 and head_of(r, path) == f.tip, "still the Task-Tip after the branch moved: " + mt)
    expect("1 commit(s) past the handed-in commit" in mt and "not in this checkout" in mt, "says the branch moved: " + mt)
    # A task with no hand-in (no Task-Tip): refused with the next step, nothing made.
    none = wt(r, f, "review", "HACK-002")
    nt = text(none)
    expect(none.returncode != 0 and "no handed-in commit" in nt and "uak status --task HACK-002" in nt, "no tip: " + nt)
    expect(not review_path(f, task="HACK-002").exists(), "nothing made for a task with no hand-in")
    cleanup(r, f)
    return "Task-Tip %s, reused, branch move named" % f.tip[:7]


def wt_review_rm_removes_it(r):
    f = shared(r)
    cleanup(r, f)
    path = review_path(f)
    made = wt(r, f, "review", TASK)
    expect(made.returncode == 0, "made: " + text(made))
    # Ignored build output is dropped; the .env link goes, never the file it points to.
    (path / "dist").mkdir()
    (path / "dist" / "bundle.js").write_bytes(b"built\n")
    gone = wt(r, f, "review", TASK, "--rm")
    expect(gone.returncode == 0 and "WT_REMOVED" in gone.stdout and not path.exists(), "removed: " + text(gone))
    expect(not listed(r, f, path), "git no longer lists it")
    expect((f.clones[1] / ".env").read_bytes() == b"FIXTURE_KEY=fixture-value\n", "the linked .env is untouched")
    # Nothing there: said, and nothing done.
    nothing = wt(r, f, "review", TASK, "--rm")
    expect(nothing.returncode == 0 and "nothing to remove" in text(nothing), "nothing there: " + text(nothing))
    # The reviewer's own notes (untracked, not ignored): refused and named, kept; removed only with the flag.
    wt(r, f, "review", TASK, allowed=(0,))
    (path / "review-notes.txt").write_bytes(b"line 12 looks wrong\r\n")
    kept = wt(r, f, "review", TASK, "--rm")
    kt = text(kept)
    expect(kept.returncode != 0 and "review-notes.txt" in kt and "--drop-untracked" in kt and path.exists(), "notes kept: " + kt)
    # The same through wt rm --review PATH: a checkout wt review made gets the same care.
    kept2 = wt(r, f, "rm", "--review", path)
    expect(kept2.returncode != 0 and "review-notes.txt" in text(kept2) and path.exists(), "rm --review keeps notes: " + text(kept2))
    # A tracked file edited: refused.
    (path / "review-notes.txt").unlink()
    (path / "src/one.txt").write_bytes(b"edited by the reviewer\n")
    edited = wt(r, f, "review", TASK, "--rm", "--drop-untracked")
    expect(edited.returncode != 0 and "edits to tracked files" in text(edited) and path.exists(), "edits kept: " + text(edited))
    r.g(path, "checkout", "-q", "--", "src/one.txt")
    # The current directory inside it: refused.
    inside = wt(r, f, "review", TASK, "--rm", cwd=path / "src")
    it = text(inside)
    expect(inside.returncode != 0 and "current directory" in it and path.exists(), "cwd inside: " + it)
    # The flag: the notes go with it.
    (path / "review-notes.txt").write_bytes(b"done\n")
    dropped = wt(r, f, "review", TASK, "--rm", "--drop-untracked")
    expect(dropped.returncode == 0 and not path.exists() and "review-notes.txt" in text(dropped), "dropped: " + text(dropped))
    cleanup(r, f)
    return "build output dropped, notes and edits kept, cwd refused"


def only_its_own_checkout_is_ever_removed(r):
    """A folder a person made at that path, another clone's review checkout put there, a symbolic link."""
    f = shared(r)
    cleanup(r, f)
    cleanup(r, f, clone=0)
    path = review_path(f)
    # 1. A person's folder with the same name.
    path.mkdir(parents=True)
    (path / "mine.txt").write_bytes(b"a person's file\n")
    for args in (("review", TASK), ("review", TASK, "--rm", "--drop-untracked")):
        res = wt(r, f, *args)
        t = text(res)
        expect(res.returncode != 0 and "review-hack-001" in t and "not a review checkout this command made" in t,
               "%s refused: %s" % (args, t))
        expect((path / "mine.txt").read_bytes() == b"a person's file\n", "the person's file is kept")
    shutil.rmtree(path)
    # 2. Another clone of the same project made its own review checkout, and it sits at this clone's path.
    other = wt(r, f, "review", TASK, clone=0)
    expect(other.returncode == 0, "the other clone's checkout: " + text(other))
    theirs = review_path(f, clone=0)
    path.parent.mkdir(parents=True, exist_ok=True)
    r.g(f.clones[0], "worktree", "move", theirs, path)
    marker = Path(r.g(path, "rev-parse", "--absolute-git-dir").stdout.strip()) / "uak-review"
    expect(marker.is_file(), "wt review wrote its marker in git's metadata of the worktree: %s" % marker)
    # Its marker now names this path, as if that clone had made it here: still the other project's.
    body = marker.read_bytes().decode("utf-8")
    phys = r.run([r.bash, "-c", 'cd "$1" && pwd -P', "x", str(path)]).stdout.strip()
    body = re.sub(r"(?m)^Path: .*$", lambda m: "Path: " + phys, body)
    marker.write_bytes(body.encode("utf-8"))
    for args in (("review", TASK), ("review", TASK, "--rm", "--drop-untracked")):
        res = wt(r, f, *args)
        t = text(res)
        expect(res.returncode != 0 and "not a review checkout this command made for this project" in t,
               "another clone's checkout refused (%s): %s" % (args, t))
        expect(path.is_dir() and listed(r, f, path, clone=0), "the other clone's checkout is still there")
    r.g(f.clones[0], "worktree", "remove", "--force", path)
    # 3. A symbolic link: refused by name; neither the link nor what it points to is removed.
    if os.name == "nt":
        return "person's folder and another clone's checkout refused (links: not on Windows)"
    made = wt(r, f, "review", TASK)
    expect(made.returncode == 0, "made: " + text(made))
    link = f.base / "review-link"
    os.symlink(str(path), str(link))
    res = wt(r, f, "rm", "--review", link)
    t = text(res)
    expect(res.returncode != 0 and "symbolic link" in t and "review-link" in t, "a link refused: " + t)
    expect(link.is_symlink() and path.is_dir() and listed(r, f, path), "the link and its target are kept")
    link.unlink()
    cleanup(r, f)
    # The review path itself a link to a folder: refused, never followed.
    elsewhere = f.base / "elsewhere"
    elsewhere.mkdir()
    (elsewhere / "keep.txt").write_bytes(b"keep\n")
    os.symlink(str(elsewhere), str(path))
    for args in (("review", TASK), ("review", TASK, "--rm")):
        res = wt(r, f, *args)
        expect(res.returncode != 0 and "symbolic link" in text(res), "%s: the link refused: %s" % (args, text(res)))
        expect(path.is_symlink() and (elsewhere / "keep.txt").exists(), "link and target kept")
    path.unlink()
    shutil.rmtree(elsewhere)
    return "person's folder, another clone's checkout and links refused, nothing removed"


def leftovers_and_concurrent_runs(r):
    f = shared(r)
    cleanup(r, f)
    path = review_path(f)
    # Two at once: one checkout; the other reuses it or is told another run is making it.
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        both = list(pool.map(lambda _: wt(r, f, "review", TASK), range(2)))
    made = [b for b in both if b.returncode == 0 and "made a detached checkout" in text(b)]
    other = [b for b in both if b not in made]
    expect(len(made) == 1, "exactly one made it: %s" % [text(b)[-400:] for b in both])
    ot = text(other[0])
    expect((other[0].returncode == 0 and "reusing" in ot) or (other[0].returncode == 3 and "WT_REVIEW_BUSY" in ot),
           "the other is told: rc %d %s" % (other[0].returncode, ot))
    entries = [l for l in r.g(f.clones[1], "worktree", "list", "--porcelain").stdout.splitlines() if "review-hack-001" in l]
    expect(len(entries) == 1 and head_of(r, path) == f.tip, "one checkout: %s" % entries)
    # The folder deleted by hand (git still lists it, "prunable"): wt review makes it again, and --rm clears the record.
    shutil.rmtree(path)
    again = wt(r, f, "review", TASK)
    expect(again.returncode == 0 and path.is_dir() and head_of(r, path) == f.tip, "made again: " + text(again))
    expect(len(records(r, f)) == 1, "one record after it was made again: %s" % records(r, f))
    shutil.rmtree(path)
    rm = wt(r, f, "review", TASK, "--rm")
    expect(rm.returncode == 0 and not listed(r, f, path), "the record cleared: " + text(rm))
    # A run killed halfway: its lock (lib/lock.sh's name of a dead process), what it was making (written beside the lock
    # until its marker) and a checkout with no files yet. The next run finds all three.
    common = Path(r.g(f.clones[1], "rev-parse", "--path-format=absolute", "--git-common-dir").stdout.strip())
    dead = r.run([r.bash, "-c", "( : ) & p=$!; wait $p; echo $p"]).stdout.strip()
    lock = common / "uak-review-hack-001.lock"
    lock.mkdir()
    (lock / ("o.%s.1" % dead)).write_bytes(b"")
    phys = r.run([r.bash, "-c", 'mkdir -p "$1" && cd "$1" && pwd -P', "x", str(path.parent)]).stdout.strip() + "/" + path.name
    making = common / "uak-review-hack-001.making"
    making.write_bytes(("Path: %s\nTip: %s\n" % (phys, f.tip)).encode("utf-8"))
    r.g(f.clones[1], "worktree", "add", "-q", "--detach", "--no-checkout", path, f.tip)
    healed = wt(r, f, "review", TASK)
    ht = text(healed)
    expect(healed.returncode == 0 and "killed" in ht and (path / "src/one.txt").is_file(), "the half-made one is remade: " + ht)
    expect(not lock.exists() and not making.exists(), "the lock is released, and what it was making is gone")
    # A lock just made by another run (its name not written yet: an empty lock): refused with the next step, nothing touched.
    lock.mkdir()
    busy = wt(r, f, "review", TASK, "--rm")
    bt = text(busy)
    expect(busy.returncode == 3 and "WT_REVIEW_BUSY" in bt and "again" in bt and path.is_dir(), "busy: " + bt)
    for p in lock.iterdir():
        p.unlink()
    lock.rmdir()
    cleanup(r, f)
    return "one of two made it, deleted folder remade, killed run healed, busy lock respected"


# Stand-ins first on PATH for one_lock_holds_look_decide_make_and_mark. mkdir: the Rust coreutils' (uutils up to 0.10,
# Ubuntu 26.04, the CI runners: lib/lock.sh's header): it checks that the path is absent, then exits 0 when the folder is
# there by the time it ends, so two callers can both "make" it. With UAK_TEST_MKDIR_BARRIER set, a folder whose last part
# matches UAK_TEST_MKDIR_RACE waits after the check until a second caller passed it too (forced, not by luck).
MKDIR_STANDIN = """#!/bin/sh
case "$#:$1" in 1:-*|1:) exec "@REAL@" "$@";; 1:*) ;; *) exec "@REAL@" "$@";; esac
if [ -e "$1" ]; then printf "mkdir: cannot create directory '%s': File exists\\n" "$1" >&2; exit 1; fi
b=${1##*/}
if [ -n "${UAK_TEST_MKDIR_BARRIER:-}" ] && case "$b" in ${UAK_TEST_MKDIR_RACE:-*}) true;; *) false;; esac; then
  printf '%s\\n' "$$" >> "$UAK_TEST_MKDIR_BARRIER"; j=0
  while :; do
    n=0; while IFS= read -r x; do n=$((n + 1)); done < "$UAK_TEST_MKDIR_BARRIER"
    [ "$n" -lt 2 ] && [ "$j" -lt 400 ] || break
    j=$((j + 1)); sleep 0.05 2>/dev/null || sleep 1
  done
fi
"@REAL@" "$1" 2>/dev/null || [ -d "$1" ]
"""
# git: the real one (an absolute path: no recursion). A run with UAK_TEST_GIT_HOLD (a folder) stops at UAK_TEST_GIT_AT,
# writes its pid in HOLD/entered, and goes on when HOLD/release exists (60 s at most): before-add, before git worktree add;
# after-add, after it (the folder there, no marker yet); before-ready, after the files are checked out (marker "making").
GIT_STANDIN = """#!/bin/sh
h=${UAK_TEST_GIT_HOLD:-}
hold() { printf '%s\\n' "$$" >> "$h/entered"; j=0
  while [ ! -e "$h/release" ] && [ "$j" -lt 1200 ]; do j=$((j + 1)); sleep 0.05 2>/dev/null || sleep 1; done; }
if [ -n "$h" ]; then
  case "${UAK_TEST_GIT_AT:-}: $* " in
    "before-add:"*" worktree add "*) hold; exec "@REAL@" "$@";;
    "after-add:"*" worktree add "*) "@REAL@" "$@"; rc=$?; hold; exit $rc;;
    "before-ready:"*" reset -q --hard "*) "@REAL@" "$@"; rc=$?; hold; exit $rc;;
  esac
fi
exec "@REAL@" "$@"
"""
# Each run of wt with the stand-ins first on PATH (cygpath -u: a Windows path in PATH is not read by Git Bash).
LAUNCH = 'PATH="$(cygpath -u "$SHIM" 2>/dev/null || printf "%s" "$SHIM"):$PATH"; exec bash .uak/bin/wt "$@"'


def standins(r, f):
    if getattr(f, "standins", None):
        return f.standins
    d = f.base / "standins"
    d.mkdir(parents=True, exist_ok=True)
    real_mkdir = r.run([r.bash, "-c", "command -v mkdir"]).stdout.strip()
    # The git the shell itself finds (as test_hook_session_start_locks does), not a Windows path converted: always runnable.
    real_git = r.run([r.bash, "-c", "type -P git"]).stdout.strip()
    expect(real_mkdir.startswith("/") and real_git.startswith("/"), "the real tools: %r %r" % (real_mkdir, real_git))
    for name, body, real in (("mkdir", MKDIR_STANDIN, real_mkdir), ("git", GIT_STANDIN, real_git)):
        p = d / name
        p.write_text(body.replace("@REAL@", real), encoding="utf-8", newline="\n")
        p.chmod(p.stat().st_mode | 0o111)
    # The stress rounds take the mkdir alone: the git wrapper doubles every git process (Windows: about 30 ms each).
    (d / "mkdir-only").mkdir(exist_ok=True)
    shutil.copyfile(str(d / "mkdir"), str(d / "mkdir-only" / "mkdir"))
    (d / "mkdir-only" / "mkdir").chmod((d / "mkdir").stat().st_mode)
    probe = f.base / "standin-probe"
    probe_run = r.run([r.bash, "-c", 'PATH="$(cygpath -u "$SHIM" 2>/dev/null || printf "%s" "$SHIM"):$PATH"; command -v mkdir; '
                 'command -v git; mkdir "$1" && echo made; mkdir "$1" || echo refused; rmdir "$1"; git --version',
                 "x", probe.as_posix()], env={"SHIM": d.as_posix()}, allowed=None)
    out = [x.rstrip("\r") for x in probe_run.stdout.splitlines()]
    expect(len(out) == 5 and out[0].endswith("standins/mkdir") and out[1].endswith("standins/git")
           and out[2:4] == ["made", "refused"] and out[4].startswith("git version"),
           "the stand-ins run first on PATH: %r (real git %r, stderr %r, exit %d)" % (out, real_git, probe_run.stderr[-400:], probe_run.returncode))
    f.standins = d
    return d


class Runs:
    """wt runs started at once (Popen), the stand-ins first on PATH; every one ended (its process group killed) on exit."""

    def __init__(self, r, f):
        self.r, self.f, self.procs = r, f, []

    def start(self, *args, shim=None, **extra):
        env = self.r.env.copy()
        env.update({"UAK_AGENT": "agent-2", "UAK_REMOTE": "origin", "UAK_HUMAN": "", "UAK_NOW": "1000020",
                    "SHIM": (shim or standins(self.r, self.f)).as_posix()})
        env.update(extra)
        out, err = tempfile.TemporaryFile(), tempfile.TemporaryFile()
        kw = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {"start_new_session": True}
        p = subprocess.Popen([self.r.bash, "-c", LAUNCH, "x", *map(str, args)], cwd=self.f.clones[1], env=env,
                             stdout=out, stderr=err, **kw)
        p.files = (out, err)
        self.procs.append(p)
        return p

    def finish(self, p, seconds=120):
        try:
            rc = p.wait(timeout=seconds)
        except subprocess.TimeoutExpired:
            self.kill(p)
            raise Failure("a wt review run did not end in %d s" % seconds)
        out, err = p.files
        out.seek(0)
        err.seek(0)
        p.result = (rc, out.read().decode("utf-8", "replace"), err.read().decode("utf-8", "replace"))
        return p.result

    def kill(self, p):
        if p.poll() is None:
            if os.name == "nt":
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True)
            else:
                try:
                    os.killpg(p.pid, 9)
                except OSError:
                    p.kill()
            p.wait()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        for p in self.procs:
            self.kill(p)
            for fh in p.files:
                fh.close()


def until(cond, seconds=60):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.05)
    return cond()


def lines_of(path):
    return path.read_text(encoding="utf-8").split() if path.exists() else []


def whole(r, f, path):
    """One record in git worktree list --porcelain, the handed-in commit checked out with its files, the marker ready."""
    expect(len(records(r, f)) == 1, "exactly one record: %s" % records(r, f))
    expect(head_of(r, path) == f.tip and (path / "src/one.txt").is_file(), "the checkout is whole: %s" % path)
    expect(not r.g(path, "status", "--porcelain", "--untracked-files=no").stdout.strip(), "no tracked file differs")
    marker = Path(r.g(path, "rev-parse", "--absolute-git-dir").stdout.strip()) / "uak-review"
    expect("State: ready" in marker.read_text(encoding="utf-8"), "its marker is final: %s" % marker)


def one_lock_holds_look_decide_make_and_mark(r):
    """Two wt review of one task at once (CI run 47487370264, Ubuntu 26.04: the second run's git worktree add failed with
    "fatal: ... already exists"): mkdir is not exclusive there, so the private lock was "made" by both. Forced on every
    system: the stand-in mkdir lets both runs pass the lock's check, and the first run to reach git worktree add stops
    there; only one may ever reach it. Then a second run started while the first is stopped before the add, after the
    add (folder, no marker) and after the checkout (marker "making"): told WT_REVIEW_BUSY (exit 3), the half-made
    checkout untouched. Then 6 runs at once, 10 rounds: one checkout, every exit 0 or 3, never a git fatal."""
    f = shared(r)
    cleanup(r, f)
    path = review_path(f)
    standins(r, f)
    work = f.base / "lock-race"
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir()
    # 1. Both runs "make" the lock at once; the first to reach git worktree add waits there until the other has ended
    # or reached it too.
    hold, barrier = work / "both", work / "both.barrier"
    hold.mkdir()
    with Runs(r, f) as runs:
        env = {"UAK_TEST_MKDIR_BARRIER": barrier.as_posix(), "UAK_TEST_MKDIR_RACE": "uak-review-*.lock",
               "UAK_TEST_GIT_HOLD": hold.as_posix(), "UAK_TEST_GIT_AT": "before-add"}
        pair = [runs.start("review", TASK, **env), runs.start("review", TASK, **env)]
        reached = until(lambda: lines_of(hold / "entered") and
                        (any(p.poll() is not None for p in pair) or len(lines_of(hold / "entered")) >= 2))
        (hold / "release").write_bytes(b"")
        both = [runs.finish(p) for p in pair]
    shown = ["rc %d %s %s" % (rc, o[-300:], e[-500:]) for rc, o, e in both]
    expect(reached, "a run reached git worktree add: %s" % shown)
    expect(len(lines_of(barrier)) == 2, "both runs passed the lock's mkdir check together: %s" % lines_of(barrier))
    expect(not any("fatal:" in o + e for _, o, e in both), "never a git fatal: %s" % shown)
    expect(len(lines_of(hold / "entered")) == 1, "only one run reached git worktree add: %s" % shown)
    made = [b for b in both if b[0] == 0 and "made a detached checkout" in b[2]]
    other = [b for b in both if b not in made]
    expect(len(made) == 1 and ((other[0][0] == 3 and "WT_REVIEW_BUSY" in other[0][2]) or
                               (other[0][0] == 0 and "reusing" in other[0][2])), "one made it, the other told: %s" % shown)
    whole(r, f, path)
    cleanup(r, f)
    # 2. A second run while the first is stopped in its critical section.
    for at in ("before-add", "after-add", "before-ready"):
        hold = work / at
        hold.mkdir()
        with Runs(r, f) as runs:
            first = runs.start("review", TASK, UAK_TEST_GIT_HOLD=hold.as_posix(), UAK_TEST_GIT_AT=at)
            expect(until(lambda: lines_of(hold / "entered") or first.poll() is not None) and first.poll() is None,
                   "%s: the first run stops there: %s" % (at, first.poll() is not None and runs.finish(first)))
            folder = path.exists()
            rc, o, e = runs.finish(runs.start("review", TASK))
            expect(rc == 3 and "WT_REVIEW_BUSY" in e and "fatal:" not in o + e, "%s: the second run is told: rc %d %s %s" % (at, rc, o, e))
            expect(path.exists() == folder and first.poll() is None, "%s: the first run's checkout untouched" % at)
            if at != "before-add":
                expect(len(records(r, f)) == 1, "%s: git's record of it kept: %s" % (at, records(r, f)))
            (hold / "release").write_bytes(b"")
            rc1, o1, e1 = runs.finish(first)
        expect(rc1 == 0 and "made a detached checkout" in e1 and "fatal:" not in o1 + e1, "%s: the first made it: %s %s" % (at, o1, e1))
        whole(r, f, path)
        again = wt(r, f, "review", TASK)
        expect(again.returncode == 0 and "reusing" in text(again), "%s: then reused: %s" % (at, text(again)))
        cleanup(r, f)
    # 3. Six at once, ten rounds (three on Windows, where every round costs several times as much: the file's time bound).
    rounds = 3 if os.name == "nt" else 10
    for n in range(rounds):
        with Runs(r, f) as runs:
            res = [runs.finish(p) for p in [runs.start("review", TASK, shim=standins(r, f) / "mkdir-only") for _ in range(6)]]
        shown = ["rc %d %s" % (rc, (o + e)[-300:]) for rc, o, e in res]
        expect(all(rc in (0, 3) for rc, _, _ in res) and not any("fatal:" in o + e for _, o, e in res),
               "round %d: every exit 0 or 3, no git fatal: %s" % (n + 1, shown))
        expect(sum(1 for rc, _, e in res if rc == 0 and "made a detached checkout" in e) == 1, "round %d: one made it: %s" % (n + 1, shown))
        expect(all("reusing" in e or "made a detached" in e for rc, _, e in res if rc == 0), "round %d: the others reused: %s" % (n + 1, shown))
        whole(r, f, path)
        cleanup(r, f)
    lock = Path(r.g(f.clones[1], "rev-parse", "--path-format=absolute", "--git-common-dir").stdout.strip()) / "uak-review-hack-001.lock"
    expect(not lock.exists(), "no lock left: %s" % (list(lock.iterdir()) if lock.exists() else ""))
    shutil.rmtree(work, ignore_errors=True)
    return "both made the lock, one reached git worktree add; busy before, during and after the add; 6 x %d rounds" % rounds


def records(r, f, clone=1):
    """git's own records of the review checkout (git worktree list --porcelain), by name: no path form is compared."""
    out = r.g(f.clones[clone], "worktree", "list", "--porcelain").stdout
    return [l for l in out.splitlines() if l.startswith("worktree ") and l.rstrip("/\\").endswith("review-hack-001")]


def a_deleted_folder_is_cleared_whatever_form_git_prints(r):
    """The folder deleted by hand: git's record is cleared (checked in git worktree list) and the checkout made again,
    also when git's record holds another spelling of the same folder than the shell's. On Windows git prints
    D:/ci-tmp/x where the shell says /tmp/x (CI, Dec 2026: "missing but already registered worktree"); here a link
    to the same folder stands in for that other spelling (links: not on Windows, where the first part runs as is)."""
    f = shared(r)
    cleanup(r, f)
    path = review_path(f)
    made = wt(r, f, "review", TASK)
    expect(made.returncode == 0 and len(records(r, f)) == 1, "made: " + text(made))
    # 1. --rm with the folder gone: the record is gone from git's list before the checkout is made again.
    shutil.rmtree(path)
    expect(len(records(r, f)) == 1, "git still lists the deleted folder: %s" % records(r, f))
    rm = wt(r, f, "review", TASK, "--rm")
    expect(rm.returncode == 0 and "already gone" in text(rm) and not records(r, f),
           "the record cleared: %s %s" % (text(rm), records(r, f)))
    again = wt(r, f, "review", TASK)
    expect(again.returncode == 0 and head_of(r, path) == f.tip and len(records(r, f)) == 1, "made again: " + text(again))
    if os.name == "nt":
        cleanup(r, f)
        return "record cleared by --rm and made again (other spellings: the real one on Windows)"
    # 2. Git's record spells the folder through a link to its parent, the shell physically.
    alias = f.base / "alias-of-the-wt-folder"
    os.symlink(str(path.parent), str(alias))
    spelled = str(alias / path.name)

    def respell():
        admin = Path(r.g(path, "rev-parse", "--absolute-git-dir").stdout.strip())
        (admin / "gitdir").write_bytes((spelled + "/.git\n").encode("utf-8"))
        expect(records(r, f) == ["worktree " + spelled], "git prints the other spelling: %s" % records(r, f))
        shutil.rmtree(path)

    respell()
    remade = wt(r, f, "review", TASK)
    rt = text(remade)
    expect(remade.returncode == 0 and "deleted by hand" in rt and head_of(r, path) == f.tip, "remade: " + rt)
    expect(len(records(r, f)) == 1 and records(r, f) != ["worktree " + spelled], "the old record went: %s" % records(r, f))
    respell()
    rm = wt(r, f, "review", TASK, "--rm")
    expect(rm.returncode == 0 and "already gone" in text(rm) and not records(r, f),
           "the other spelling cleared by --rm: %s %s" % (text(rm), records(r, f)))
    alias.unlink()
    cleanup(r, f)
    return "record cleared by --rm and made again; git's other spelling of the folder cleared and remade"


def bad_ids_are_refused(r):
    f = shared(r)
    for bad in ("../HACK-001", "/tmp/HACK-001", "-rf", "hack-001", "HACK-001/..", ""):
        res = wt(r, f, "review", bad, "--rm")
        t = text(res)
        expect(res.returncode != 0 and "not a task ID" in t, "refused %r: %s" % (bad, t))
    # A line break typed in the ID (built inside bash: no argument with a newline crosses from Python on Windows).
    res = r.run([r.bash, "-c", 'bash .uak/bin/wt review "$(printf "HACK-001\\nX")" --rm'], cwd=f.clones[1],
                env={"UAK_AGENT": "agent-2"}, allowed=None)
    t = text(res)
    expect(res.returncode != 0 and '"HACK-001?X"' in t, "a newline in the ID is refused, shown as ?: " + t)
    res = r.run([r.bash, "-c", 'bash .uak/bin/wt new "$(printf "HACK-002\\nX")" --agent ana'], cwd=f.clones[1], allowed=None)
    expect(res.returncode != 0 and "WT_READY" not in text(res), "wt new refuses it too: " + text(res))
    return "path forms, a dash and a newline refused"


def guard(r, f, cmd):
    return r.run([r.bash, ".uak/bin/guard", "check", cmd], cwd=f.clones[1], allowed=None)


def the_force_refusal_names_the_path(r):
    f = shared(r)
    cases = {
        "git worktree remove --force ../review-HACK-001": "bash .uak/bin/wt rm --review ../review-HACK-001",
        "git worktree remove -f ../review-HACK-001": "bash .uak/bin/wt rm --review ../review-HACK-001",
        "git -C /srv/app worktree remove ../review-HACK-001 --forc": "bash .uak/bin/wt rm --review ../review-HACK-001",
        "git worktree remove --force \"/tmp/a b/review-x\"": "bash .uak/bin/wt rm --review '/tmp/a b/review-x'",
        "cd .. && git worktree remove -ff review-1; ls": "bash .uak/bin/wt rm --review review-1",
        "g''it worktree remove --force ../r1": "bash .uak/bin/wt rm --review ../r1",
        "g\\it worktree remove --force ../r2": "bash .uak/bin/wt rm --review ../r2",
        "git worktree rem\\ove --fo\\rce ../r3": "bash .uak/bin/wt rm --review ../r3",
        "\"git\" worktree remove --force ../r4": "bash .uak/bin/wt rm --review ../r4",
        "git worktree remove --force $DIR": "bash .uak/bin/wt rm --review PATH",
    }
    for cmd, want in cases.items():
        res = guard(r, f, cmd)
        t = text(res)
        expect(res.returncode != 0 and "worktree remove --force" in t and want in t, "%r: %s" % (cmd, t))
        expect("wt rm --review PATH" in t and "wt review ID --rm" in t, "the general forms stay named: " + t)
    for ok in ("git worktree remove ../review-HACK-001", "bash .uak/bin/wt review HACK-001 --rm",
               "bash .uak/bin/wt rm --review ../review-HACK-001", "git worktree list"):
        res = guard(r, f, ok)
        expect(res.returncode == 0 and "allowed" in res.stdout, "%r passes: %s" % (ok, text(res)))
    # A control character in the path is never printed.
    res = r.run([r.bash, "-c", 'bash .uak/bin/guard check "git worktree remove --force ../r$(printf "\\033")[2J"'],
                cwd=f.clones[1], allowed=None)
    t = text(res)
    expect(res.returncode != 0 and "\x1b" not in t and "../r?[2J" in t, "the escape is shown as ?: %r" % t)
    return "%d forms blocked with their path" % len(cases)


def wt_shows_a_refused_agent_value(r):
    f = shared(r)
    res = wt(r, f, "new", "HACK-002", "--agent", "bad name!")
    t = text(res)
    expect(res.returncode != 0 and "--agent: letters, digits, dot, dash or underscore only." in t and '"bad name?"' in t, t)
    res = wt(r, f, "new", "HACK-002", "--agent", "ana-9", "--human", "José")
    t = text(res)
    expect(res.returncode != 0 and "--human: letters, digits, dot, dash or underscore only." in t and '"Jos??"' in t, t)
    # A line break in the name used to pass (grep reads lines) and would have written a second line into .uak-env.
    res = r.run([r.bash, "-c", 'bash .uak/bin/wt new HACK-002 --agent "$(printf "ana\\nUAK_HUMAN=boss")"'],
                cwd=f.clones[1], allowed=None)
    t = text(res)
    expect(res.returncode != 0 and '"ana?UAK_HUMAN?boss"' in t, "a newline in --agent is refused, shown as ?: " + t)
    expect(not (f.base / "agent-2-wt" / "hack-002").exists(), "nothing made")
    return "values shown cleaned"


def the_four_reviewer_agents_say_wt_review(r):
    kit = r.package
    files = [kit / ".claude/agents/uak-reviewer.md", kit / ".codex/agents/uak-reviewer.toml",
             kit / ".cursor/agents/uak-reviewer.md", kit / ".gemini/agents/uak-reviewer.md"]
    steps = []
    for p in files:
        lines = [l for l in p.read_bytes().decode("utf-8").splitlines() if l.startswith("4. ")]
        expect(len(lines) == 1, "%s has one step 4: %s" % (p.name, lines))
        steps.append(lines[0])
    expect(len(set(steps)) == 1, "the four harnesses say the same step 4: %s" % steps)
    s = steps[0]
    expect("bash .uak/bin/wt review ID" in s and "bash .uak/bin/wt review ID --rm" in s, "names wt review: " + s)
    expect("git worktree add" not in s, "no hand-made checkout: " + s)
    return "four files agree"


TESTS = [wt_review_makes_a_checkout_of_the_handed_in_sha, wt_review_rm_removes_it, only_its_own_checkout_is_ever_removed,
         leftovers_and_concurrent_runs, one_lock_holds_look_decide_make_and_mark, a_deleted_folder_is_cleared_whatever_form_git_prints, bad_ids_are_refused,
         the_force_refusal_names_the_path,
         wt_shows_a_refused_agent_value, the_four_reviewer_agents_say_wt_review]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    fails = 0
    with tempfile.TemporaryDirectory(prefix="uak-wt-review-") as tmp:
        scratch = Path(tmp) / "José Pérez"
        scratch.mkdir()
        runner = Runner(args.package.resolve(), scratch, resolve_binary("bash"), resolve_binary("git"))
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
    print("WT_REVIEW_RESULT %s failed=%d" % ("PASS" if not fails else "FAIL", fails))
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
