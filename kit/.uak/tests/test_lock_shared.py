#!/usr/bin/env python3
"""UAK-291: one lock for the kit that does not trust `mkdir` (kit/.uak/bin/lib/lock.sh), and the subagent lock uses it.
Ubuntu 26.04 ships the Rust coreutils (uutils up to 0.10), whose `mkdir` exits 0 when the folder exists by the time it
ends: two processes both "make" a `mkdir` lock (diagnosis of 2026-12-04; CI rounds of 6 and 8 launches with a cap of 4).
UAK-284 fixed the subagent lock inside the guard's `agents_lock`; that mechanism is now a library the read cache's and
the tokens scan's locks can take too (UAK-292, UAK-293).
  two_takers_never_both_hold_under_a_non_exclusive_mkdir  a stand-in `mkdir` (first on PATH, set from inside bash, Git
                                   Bash included) does what uutils does: it checks that the path is absent, waits at a
                                   barrier until a second caller has passed the same check, makes the folder and exits 0
                                   when it is a folder by then. Two takers, 50 rounds, each round both "make" the lock:
                                   never both hold
  a_plain_mkdir_lock_fails_the_same_race  the same race with a plain `mkdir` lock in place of the library (the kit's old
                                   shape, as `rc_lock` of the read cache still is): both hold in the first round
  a_dead_takers_lock_is_taken_again  a taker killed between its mkdir and its name leaves an empty lock: waited for while
                                   young, taken within the bound once older than SECONDS; the empty lock of a taker killed
                                   after taking its name out, the same; a holder whose process is gone is broken at once;
                                   one whose number now belongs to a process started at another time is dead (Linux,
                                   macOS), a live holder is waited for (the cases of UAK-284, run through the library)
  the_subagent_lock_runs_through_the_library  `guard agent` and `guard agent-stop` call `uak_lock_take` of lib/lock.sh
                                   (the path, 80 looks, 30 s, the seam UAK_TEST_LOCK_PAUSE); its refusals and bound are
                                   the library's answers; a plain `guard bash` never reads lock.sh
  two_locks_in_one_process         nested and one after the other: held and dropped each on its own; a name cleared as a
                                   dead holder's never removes the lock another taker made since; a lock is not taken
                                   twice; the exit function drops every lock still held
  a_callers_exit_trap_still_runs   the library sets no trap: a caller's EXIT trap is the same after sourcing it, taking and
                                   dropping, and it runs
  a_taker_refused_at_the_bound_leaves_no_name  a taker whose name is in the lock and that gives up at its bound takes
                                   its name out before it returns (the guard's EXIT trap did it before UAK-291): no name
                                   of it and no empty lock left; a waiter that never got its name in leaves the lock as is
  an_uncontended_take_starts_no_more_processes  a take and a drop with no one else start the processes `agents_lock` of
                                   UAK-284 started: mkdir, rm, rmdir (and ps on macOS), and no subshell (bash 4+)
Run: python3 kit/.uak/tests/test_lock_shared.py [--case NAME] [--package KIT]."""
import argparse
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from test_hack import Runner, expect, resolve_binary

STAMPED = sys.platform.startswith("linux") or sys.platform == "darwin"  # where the library reads a process's start
OLD = 3600
ROUNDS = 50

# The Rust coreutils' mkdir made to race: it checks that the path is absent, then (with UAK_TEST_MKDIR_BARRIER=FILE)
# writes a line in FILE and waits until FILE has two lines (a second caller passed the same check; 20 s at most), then
# makes the folder and exits 0 when it is a folder by then. Any other use goes to the real mkdir.
STANDIN = """#!/bin/sh
case "$#:$1" in 1:-*|1:) exec "@REAL@" "$@";; 1:*) ;; *) exec "@REAL@" "$@";; esac
if [ -e "$1" ]; then printf "mkdir: cannot create directory '%s': File exists\\n" "$1" >&2; exit 1; fi
if [ -n "${UAK_TEST_MKDIR_BARRIER:-}" ]; then
  printf '%s\\n' "$$" >> "$UAK_TEST_MKDIR_BARRIER"; j=0
  while :; do
    n=0; while IFS= read -r x; do n=$((n + 1)); done < "$UAK_TEST_MKDIR_BARRIER"
    [ "$n" -lt 2 ] && [ "$j" -lt 400 ] || break
    j=$((j + 1)); sleep 0.05 2>/dev/null || sleep 1
  done
fi
"@REAL@" "$1" 2>/dev/null || [ -d "$1" ]
"""

# A plain mkdir lock: the shape of every lock of the kit before UAK-284 (rc_lock of the read cache still is one).
PLAIN = """uak_lock_take() { local i=0; until mkdir "$1" 2>/dev/null; do i=$((i + 1)); [ "$i" -lt "$2" ] || return 1; sleep 0.1 2>/dev/null || sleep 1; done; }
uak_lock_drop() { rmdir "$1" 2>/dev/null; }
"""

# One taker of the race: ROUNDS rounds; each starts when both takers are ready, takes the lock, checks that the other
# does not hold it (before and after a hold of HOLD seconds), and drops it. A line in bad per fault.
TAKER = r'''set -u
PATH="$(cygpath -u "$SHIM" 2>/dev/null || printf '%s' "$SHIM"):$PATH"
. "$1"
d=$2 me=$3 other=$4 rounds=$5 r=0
[ "$(command -v mkdir)" = "$(cygpath -u "$SHIM" 2>/dev/null || printf '%s' "$SHIM")/mkdir" ] || { printf 'no stand-in: %s\n' "$(command -v mkdir)" >> "$d/bad"; exit 1; }
while [ "$r" -lt "$rounds" ]; do
  UAK_TEST_MKDIR_BARRIER=$d/bar.$r; export UAK_TEST_MKDIR_BARRIER
  : > "$d/ready.$r.$me"; j=0
  while [ ! -e "$d/ready.$r.$other" ] && [ "$j" -lt 600 ]; do j=$((j + 1)); sleep 0.02 2>/dev/null || sleep 1; done
  if uak_lock_take "$d/lock" 300 30; then
    [ ! -e "$d/hold.$other" ] || printf 'round %s: both held (%s found %s holding)\n' "$r" "$me" "$other" >> "$d/bad"
    : > "$d/hold.$me"
    sleep "$HOLD" 2>/dev/null || sleep 1
    [ ! -e "$d/hold.$other" ] || printf 'round %s: both held (%s found %s holding)\n' "$r" "$me" "$other" >> "$d/bad"
    rm -f "$d/hold.$me"
    printf '%s\n' "$r" >> "$d/held.$me"
    uak_lock_drop "$d/lock"
  else
    printf 'round %s: %s gave up\n' "$r" "$me" >> "$d/bad"
  fi
  r=$((r + 1))
done
'''

# One taker of the library cases: takes LOCK with LOOKS, SECONDS and PAUSE from the environment, writes its exit and
# pid to took.NAME (refused: the names left in the lock to left.NAME), holds until out.NAME exists; its EXIT trap is
# the caller's, calling the library's exit function.
HOLDER = r'''set -u
. "$1"
l=$2 d=$3 n=$4
trap 'uak_lock_exit' EXIT
uak_lock_take "$l" "${LOOKS:-80}" "${SECS:-30}" "${PAUSE:-}"; c=$?
printf '%s %s\n' "$c" "$$" > "$d/took.$n.tmp" && mv "$d/took.$n.tmp" "$d/took.$n"
# Refused: the names in the lock as the take left them, before this script's EXIT trap runs.
[ "$c" = 0 ] || { for f in "$l"/o.*; do [ -f "$f" ] && printf '%s\n' "${f##*/}"; done > "$d/left.$n"; exit "$c"; }
i=0; while [ ! -e "$d/out.$n" ] && [ "$i" -lt 600 ]; do i=$((i + 1)); sleep 0.05 2>/dev/null || sleep 1; done
'''


def env_of(r, extra=None):
    e = {k: v for k, v in r.env.items() if k not in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "UAK_TEST_LOCK_PAUSE",
                                                      "UAK_LOCK_MINE", "UAK_LOCK_NAME")}
    e.update(extra or {})
    return e


def lib(r):
    return (r.package / ".uak/bin/lib/lock.sh").as_posix()


def sh(r, script, *args, env=None, timeout=120):
    """A script run from a file, not with -c: Git Bash globs and brace-expands the arguments a native program passes."""
    fd, name = tempfile.mkstemp(prefix="sh-", suffix=".sh", dir=str(r.scratch))
    os.close(fd)
    Path(name).write_text(script, encoding="utf-8", newline="\n")
    p = subprocess.run([r.bash, Path(name).as_posix()] + [str(a) for a in args], env=env_of(r, env), capture_output=True,
                       text=True, errors="replace", timeout=timeout)
    return p.returncode, p.stdout, p.stderr


def lines(f):
    f = Path(f)
    return f.read_text(encoding="utf-8").splitlines() if f.exists() else []


def until(what, seconds=30):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if what():
            return True
        time.sleep(0.02)
    return what()


def standin(r, where):
    """The folder that holds the stand-in mkdir; checked: bash runs it first on PATH, it refuses a path that exists and
    passes -p on."""
    d = where / "standin"
    d.mkdir(parents=True)
    real = subprocess.run([r.bash, "-c", "command -v mkdir"], env=env_of(r), capture_output=True, text=True, timeout=60).stdout.strip()
    expect(real.startswith("/"), "the real mkdir is found: %r" % real)
    p = d / "mkdir"
    p.write_text(STANDIN.replace("@REAL@", real), encoding="utf-8", newline="\n")
    p.chmod(p.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    probe = where / "probe"
    code, out, err = sh(r, 'PATH="$(cygpath -u "$SHIM" 2>/dev/null || printf "%s" "$SHIM"):$PATH"; command -v mkdir; '
                           'mkdir "$1" && echo made; mkdir "$1" || echo refused; mkdir -p "$1/a/b" && echo deep',
                        probe.as_posix(), env={"SHIM": d.as_posix()})
    out = out.splitlines()
    expect(out[:1] and out[0].endswith("standin/mkdir"), "bash runs the stand-in first on PATH: %r %s" % (out, err[-300:]))
    expect(out[1:] == ["made", "refused", "deep"] and (probe / "a/b").is_dir(), "the stand-in makes, refuses, passes -p on: %r" % out)
    return d


def race(r, name, library, rounds, hold):
    """Two takers, ROUNDS rounds, the stand-in mkdir; (faults, rounds in which both passed the check, held counts)."""
    d = r.scratch / name
    d.mkdir()
    shim = standin(r, r.scratch / (name + "-shim"))
    script = d / "taker.sh"
    script.write_text(TAKER, encoding="utf-8", newline="\n")
    ps = [subprocess.Popen([r.bash, script.as_posix(), library, d.as_posix(), me, other, str(rounds)], stdin=subprocess.DEVNULL,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env_of(r, {"SHIM": shim.as_posix(), "HOLD": hold}))
          for me, other in (("A", "B"), ("B", "A"))]
    errs = []
    for p in ps:
        try:
            _, err = p.communicate(timeout=60 + rounds * 6)
        except subprocess.TimeoutExpired:
            p.kill()
            _, err = p.communicate()
            errs.append("a taker did not end")
        errs.append(err.decode("utf-8", "replace").strip()[-300:])
    forced = sum(1 for k in range(rounds) if len(lines(d / ("bar.%d" % k))) >= 2)
    return lines(d / "bad"), forced, [len(lines(d / ("held." + n))) for n in ("A", "B")], [e for e in errs if e], d


def two_takers_never_both_hold_under_a_non_exclusive_mkdir(r):
    bad, forced, held, errs, d = race(r, "race", lib(r), ROUNDS, "0.1")
    expect(forced == ROUNDS, "the stand-in let both takers past its check in every round: %d of %d (%s)" % (forced, ROUNDS, errs))
    expect(not bad, "two takers held the lock at once under a mkdir that is not exclusive: %s %s" % (bad[:6], errs))
    expect(held == [ROUNDS, ROUNDS], "each taker held the lock once a round: %r %s" % (held, errs))
    expect(not (d / "lock").exists(), "no lock is left: %r" % sorted(os.listdir(d / "lock")) if (d / "lock").exists() else "")
    return "%d rounds, both made the lock in each, never both held" % ROUNDS


def a_plain_mkdir_lock_fails_the_same_race(r):
    plain = r.scratch / "plain-lock.sh"
    plain.write_text(PLAIN, encoding="utf-8", newline="\n")
    # A hold of a second: under load the second taker may return from mkdir well after the first (seen: >0.05 s).
    bad, forced, held, errs, _ = race(r, "race-plain", plain.as_posix(), 3, "1")
    expect(forced >= 1, "the stand-in let both takers past its check: %d rounds (%s)" % (forced, errs))
    both = [b for b in bad if "both held" in b]
    expect(both, "a plain mkdir lock lets both takers hold at once, so the race case can fail: %r %s" % (bad[:4], errs))
    return "%s; %d of 3 rounds" % (both[0], len({b.split(":")[0] for b in both}))


class Scene:
    def __init__(self, r, name):
        self.r, self.d = r, r.scratch / name
        self.d.mkdir()
        self.l = self.d / "lock"
        self.script = self.d / "holder.sh"
        self.script.write_text(HOLDER, encoding="utf-8", newline="\n")
        self.procs = []

    def holder(self, n, **env):
        p = subprocess.Popen([self.r.bash, self.script.as_posix(), lib(self.r), self.l.as_posix(), self.d.as_posix(), n],
                             stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             env=env_of(self.r, {k: str(v) for k, v in env.items()}))
        self.procs.append(p)
        return p

    def took(self, n):
        t = lines(self.d / ("took." + n))
        return t[0].split() if t else None

    def run(self, n, seconds=60, **env):
        """A taker run to its end: (its exit, the lines of its looks at a lock someone else holds)."""
        go = self.d / ("go." + n)
        go.write_text("", encoding="utf-8")
        self.let_go("out." + n)
        p = self.holder(n, PAUSE=go.as_posix(), **env)
        try:
            p.communicate(timeout=seconds)
        except subprocess.TimeoutExpired:
            p.kill()
            p.communicate()
            raise AssertionError("taker %s did not end in %d s" % (n, seconds))
        return p.returncode, lines(self.d / ("go.%s.at" % n))

    def let_go(self, n):
        (self.d / n).write_text("", encoding="utf-8")

    def names(self):
        try:
            return sorted(x for x in os.listdir(self.l) if x.startswith("o.") or x == "pid")
        except OSError:
            return None

    def age(self, seconds):
        t = time.time() - seconds
        os.utime(self.l, (t, t))

    def close(self):
        for p in self.procs:
            if p.poll() is None:
                p.kill()
                p.communicate()


def a_dead_takers_lock_is_taken_again(r):
    s = Scene(r, "dead")
    notes = []
    try:
        # K stops between its mkdir and its name (the seam's FILE.mk stop), and is killed there.
        k = s.holder("K", PAUSE=(s.d / "sign.K").as_posix())
        expect(until(lambda: len(lines(s.d / "sign.K.mk")) == 1), "K never stopped between making the lock and its name")
        expect(s.names() == [], "K made the lock and has not written its name: %r" % s.names())
        sh(r, 'kill -9 "$1"', lines(s.d / "sign.K.mk")[0])
        k.communicate(timeout=30)
        expect(k.returncode != 0 and s.names() == [], "K, killed there, left an empty lock: %d %r" % (k.returncode, s.names()))
        code, looks = s.run("Y", LOOKS=6)
        expect(code == 1 and s.names() == [], "a young empty lock (one being signed) is waited for, never removed: the taker "
                                              "gave up at its 6 looks (exit %d, %d looks) and the lock is there: %r" % (code, len(looks), s.names()))
        s.age(OLD)
        code, looks = s.run("T")
        expect(code == 0 and len(looks) < 10, "the next taker took the empty lock older than the bound, at once: exit %d, %d looks"
               % (code, len(looks)))
        expect(s.names() is None, "it dropped the lock: %r" % s.names())
        notes.append("K's empty lock taken in %d looks" % len(looks))
        # The empty lock of a taker killed after taking its name out (between its rm and its rmdir): SECONDS bounds it.
        s.l.mkdir()
        s.age(5)
        code, looks = s.run("U", LOOKS=6, SECS=30)
        expect(code == 1 and s.names() == [], "an empty lock 5 s old is waited for with SECONDS 30: exit %d %r" % (code, s.names()))
        code, looks = s.run("V", SECS=2)
        expect(code == 0 and len(looks) < 10 and s.names() is None, "with SECONDS 2 the next taker takes it at once: exit %d, %d looks, %r"
               % (code, len(looks), s.names()))
        notes.append("an emptied lock: waited at 30 s, taken at 2 s")
        # A holder whose process is gone (K's number): broken at once.
        s.l.mkdir()
        (s.l / ("o.%s.4141" % lines(s.d / "sign.K.mk")[0])).write_text("", encoding="utf-8")
        code, looks = s.run("W")
        expect(code == 0 and looks == [lines(s.d / "sign.K.mk")[0]] and s.names() is None,
               "a dead holder's lock is broken at the first look: exit %d, looks %r, lock %r" % (code, looks, s.names()))
        # Q, alive, holds a lock of its own; its name says when it started (Linux, macOS).
        q = Scene(r, "dead-q")
        try:
            q.let_go("go.Q")
            qp = q.holder("Q")
            expect(until(lambda: q.took("Q") is not None), "Q never took its lock")
            fq = q.names()[0].split(".")
            expect(fq[1] == q.took("Q")[1] and len(fq) == (4 if STAMPED else 3), "Q's name %s its start: %r"
                   % ("carries" if STAMPED else "does not carry (the system cannot tell)", fq))
            s.l.mkdir()
            (s.l / ("o.%s.4242%s" % (fq[1], ".1" if STAMPED else ""))).write_text("", encoding="utf-8")
            code, looks = s.run("X", LOOKS=6)
            if STAMPED:
                expect(code == 0 and len(looks) == 1 and s.names() is None, "a holder whose number now belongs to a process "
                       "started at another time is dead: broken at once: exit %d, looks %r, lock %r" % (code, looks, s.names()))
                s.l.mkdir()
                (s.l / ("o.%s.4343.%s" % (fq[1], fq[3]))).write_text("", encoding="utf-8")
                code, looks = s.run("Z", LOOKS=6)
            expect(code == 1 and len(s.names() or []) == 1, "a live holder (its number, %s) is waited for, never broken: exit %d, "
                   "%d looks, lock %r" % ("its own start" if STAMPED else "no start read here", code, len(looks), s.names()))
            q.let_go("out.Q")
            qp.communicate(timeout=30)
            code, looks = s.run("Z2")
            expect(code == 0 and s.names() is None, "once Q is gone its name is broken: exit %d %r" % (code, s.names()))
            notes.append("start read: %s" % ("yes" if STAMPED else "no (%s): number only" % sys.platform))
        finally:
            q.close()
        return ", ".join(notes)
    finally:
        s.close()


def kit_copy(r, name):
    d = r.scratch / name / ".uak"
    shutil.copytree(r.package / ".uak/bin", d / "bin", ignore=shutil.ignore_patterns("__pycache__"))
    return d / "bin"


def repo(r, name):
    t = r.scratch / name
    t.mkdir()
    subprocess.run([r.git, "-C", str(t), "init", "-q", "-b", "main"], env=env_of(r), check=True, capture_output=True, timeout=60)
    (t / ".uak").mkdir()
    (t / ".uak/PROJECT.md").write_text("Mode: sprint\nMax-Parallel-Subagents: 4\nSubagent-Burst-Per-Minute: 99\n"
                                       "Subagents-Per-Machine: 99\nSubagents-Per-Session: 99\n", encoding="utf-8")
    return t


def guard(r, bin_, t, verb, payload, env=None):
    p = subprocess.run([r.bash, (bin_ / "guard").as_posix(), verb], input=payload, capture_output=True, text=True,
                       errors="replace", cwd=str(t), env=env_of(r, env), timeout=120)
    return p.returncode, p.stdout + p.stderr


AGENT = json.dumps({"tool_name": "Agent", "session_id": "s1", "tool_input": {"subagent_type": "uak-scout"}})
SHELL = json.dumps({"tool_name": "Bash", "tool_input": {"command": "ls"}})


def the_subagent_lock_runs_through_the_library(r):
    text = (r.package / ".uak/bin/guard").read_text(encoding="utf-8").splitlines()
    start = text.index("agents_lock() {")
    body = text[start:next(i for i in range(start + 1, len(text)) if text[i] == "}") + 1]
    code_lines = [x for x in body if not x.lstrip().startswith("#")]
    expect(not any("mkdir" in x for x in code_lines) and any("uak_lock_take" in x for x in code_lines),
           "agents_lock calls the library and has no mkdir of its own: %r" % code_lines)
    t = repo(r, "via")
    bin_ = kit_copy(r, "via-kit")
    lock_sh = bin_ / "lib/lock.sh"
    real = lock_sh.read_text(encoding="utf-8")
    calls = r.scratch / "via-calls"
    lock_sh.write_text(real.replace("uak_lock_take() {", "uak_lock_take_real() {", 1) +
                       'uak_lock_take() { printf \'%s|%s|%s|%s\\n\' "$@" >> "$UAK_T_CALLS"; uak_lock_take_real "$@"; }\n',
                       encoding="utf-8", newline="\n")
    env = {"UAK_T_CALLS": calls.as_posix()}
    code, out = guard(r, bin_, t, "agent", AGENT, env)
    act = t / ".git/uak-agents.active"
    expect(code == 0 and len(lines(act)) == 1, "guard agent counted the launch: %d %s" % (code, out[-300:]))
    got = lines(calls)
    expect(len(got) == 1 and got[0].endswith("uak-agents.lock|80|30|"), "guard agent took the lock through uak_lock_take "
                                                                          "(its path, 80 looks, 30 s, no seam): %r" % got)
    expect(not (t / ".git/uak-agents.lock").exists(), "the guard's EXIT trap dropped the lock")
    pause = r.scratch / "via-go"
    pause.write_text("", encoding="utf-8")
    code, out = guard(r, bin_, t, "agent-stop", "{}", dict(env, UAK_TEST_LOCK_PAUSE=pause.as_posix()))
    got = lines(calls)
    expect(code == 0 and lines(act) == [] and len(got) == 2 and got[1].endswith("uak-agents.lock|80|30|" + pause.as_posix()),
           "guard agent-stop took it too, with the seam UAK_TEST_LOCK_PAUSE: %d %r %s" % (code, got, out[-300:]))
    expect(len(lines(str(pause) + ".mk")) == 1 and len(lines(str(pause) + ".in")) == 1, "the seam keeps its files (.mk, .in)")
    expect(not (t / ".git/uak-agents.lock").exists(), "and dropped it")
    answers = []
    for status, words in (("1", "another subagent launch is being counted"), ("2", "the subagent lock cannot be written in")):
        lock_sh.write_text("uak_lock_take() { return %s; }\nuak_lock_exit() { :; }\n" % status, encoding="utf-8", newline="\n")
        code, out = guard(r, bin_, t, "agent", AGENT)
        expect(code == 2 and words in out, "the library's answer %s is the guard's refusal (%s): %d %s" % (status, words, code, out[-300:]))
        answers.append(status)
    lock_sh.write_text("printf 'LOCK_SH_READ\\n' >&2; exit 7\n", encoding="utf-8", newline="\n")
    code, out = guard(r, bin_, t, "bash", SHELL)
    expect(code == 0 and "LOCK_SH_READ" not in out, "a plain guard bash call never reads lock.sh: %d %s" % (code, out[-300:]))
    code, out = guard(r, bin_, t, "agent", AGENT)
    expect("LOCK_SH_READ" in out, "guard agent reads it: %d %s" % (code, out[-300:]))
    lock_sh.unlink()
    code, out = guard(r, bin_, t, "agent", AGENT)
    expect(code == 2 and "lock library is missing" in out, "without lock.sh a launch is refused, saying why: %d %s" % (code, out[-300:]))
    return "guard agent and agent-stop call uak_lock_take; answers 1 and 2 are its refusals; guard bash reads no lock.sh"


TWO = r'''set -u
. "$1"; d=$2
say() { printf '%s\n' "$*"; }
uak_lock_take "$d/a" 5 && say "take a"
uak_lock_take "$d/b" 5 && say "take b"
uak_lock_held "$d/a" && uak_lock_held "$d/b" && say "held a b"
uak_lock_take "$d/a" 5; say "again a $?"
uak_lock_drop "$d/b" && say "drop b"
[ -d "$d/b" ] || say "b gone"
uak_lock_held "$d/b" || say "b not held"
uak_lock_held "$d/a" && say "a still held"
uak_lock_drop "$d/a" && say "drop a"
[ -d "$d/a" ] || say "a gone"
uak_lock_drop "$d/a"; say "drop a again $?"
uak_lock_take "$d/b" 5 && say "take b"
uak_lock_drop "$d/b" && say "drop b"
uak_lock_take "$d/a" 5 && say "take a"
rm "$d"/a/o.* 2>/dev/null; mkdir "$d/a"; uak_lock_held "$d/a" || say "a cleared"
uak_lock_drop "$d/a"; say "drop cleared $?"
[ -d "$d/a" ] && say "the next taker's lock stays"
rmdir "$d/a"
uak_lock_take "$d/a" 5 && uak_lock_take "$d/b" 5 && say "take a b"
uak_lock_exit
[ -d "$d/a" ] || [ -d "$d/b" ] || say "exit dropped a b"
say "mine [${UAK_LOCK_MINE:-}]"
'''


def two_locks_in_one_process(r):
    d = r.scratch / "two"
    d.mkdir()
    code, out, err = sh(r, TWO, lib(r), d.as_posix())
    want = ["take a", "take b", "held a b", "again a 3", "drop b", "b gone", "b not held", "a still held", "drop a", "a gone",
            "drop a again 1", "take b", "drop b", "take a", "a cleared", "drop cleared 1", "the next taker's lock stays",
            "take a b", "exit dropped a b", "mine []"]
    expect(out.splitlines() == want, "two locks in one process, nested and one after the other: %r %s" % (out.splitlines(), err[-300:]))
    return "nested, sequential, cleared, exit"


TRAP = r'''set -u
d=$2
trap 'printf "mine\n"; uak_lock_exit' EXIT
same() { local a= b=; trap -p EXIT > "$d/now"; { IFS= read -r a < "$d/was"; IFS= read -r b < "$d/now"; } 2>/dev/null; [ -n "$a" ] && [ "$a" = "$b" ] || printf '%s changed the trap: [%s] [%s]\n' "$1" "$a" "$b"; }
trap -p EXIT > "$d/was"
. "$1"
same sourcing
uak_lock_take "$d/a" 5 && uak_lock_take "$d/b" 5 || printf 'no lock\n'
same taking
uak_lock_drop "$d/b"
same dropping
printf 'end\n'
'''


def a_callers_exit_trap_still_runs(r):
    d = r.scratch / "trap"
    d.mkdir()
    code, out, err = sh(r, TRAP, lib(r), d.as_posix())
    expect(out.splitlines() == ["end", "mine"], "the caller's EXIT trap stays and runs: %r %s" % (out, err[-300:]))
    expect(not (d / "a").exists() and not (d / "b").exists(), "the caller's trap dropped the lock still held: %r" % sorted(os.listdir(d)))
    return "the trap stayed and ran"


COUNT = r'''PATH="$(cygpath -u "$SHIMS" 2>/dev/null || printf '%s' "$SHIMS"):$PATH"
. "$1"; d=$2
exec 9>>"$d/trace"; BASH_XTRACEFD=9; PS4='+${BASHPID:-} '
set -x
uak_lock_take "$d/l" 80 30
uak_lock_drop "$d/l"
set +x
'''
PROGRAMS = "mkdir rm rmdir ps stat date sleep cat mv touch ls kill"


def an_uncontended_take_starts_no_more_processes(r):
    """Before (UAK-284's agents_lock, measured on 5312ec1 with these shims): mkdir to take, rm and rmdir in its EXIT
    trap, and on macOS one ps for the start: 3 processes on Linux and Windows, 4 on macOS, and no subshell."""
    d = r.scratch / "count"
    shims = d / "shims"
    shims.mkdir(parents=True)
    code, out, err = sh(r, 'for p in ' + PROGRAMS + '; do real=$(type -P "$p") && printf "%s %s\\n" "$p" "$real"; done')
    for row in out.splitlines():
        name, real = row.split(" ", 1)
        f = shims / name
        f.write_text('#!/bin/sh\nprintf "%%s\\n" %s >> "$UAK_T_PROGS"\nexec "%s" "$@"\n' % (name, real), encoding="utf-8", newline="\n")
        f.chmod(f.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    expect((shims / "mkdir").exists() and (shims / "rmdir").exists(), "the shims are made: %r %s" % (out, err[-300:]))
    progs = d / "progs"
    code, out, err = sh(r, COUNT, lib(r), d.as_posix(), env={"SHIMS": shims.as_posix(), "UAK_T_PROGS": progs.as_posix()})
    want = sorted(["mkdir", "rm", "rmdir"] + (["ps"] if sys.platform == "darwin" else []))
    got = sorted(lines(progs))
    expect(got == want, "an uncontended take and drop start %r, as agents_lock did: %r %s" % (want, got, err[-300:]))
    pids = {x[1:].split(" ", 1)[0] for x in lines(d / "trace") if x.startswith("+")}
    pids.discard("")
    major = sh(r, "echo ${BASH_VERSINFO[0]}")[1].strip()
    if major.isdigit() and int(major) >= 4:
        allowed = 2 if sys.platform == "darwin" else 1
        expect(1 <= len(pids) <= allowed, "no subshell besides %s: %d shells in the trace %r" % ("ps's" if allowed == 2 else "none", len(pids), sorted(pids)))
    expect(not (d / "l").exists(), "the lock was dropped")
    return "%d processes (%s), %s" % (len(got), " ".join(got), "%d shell(s)" % len(pids) if pids else "bash 3.2: shells not told apart")


SLEEPER = r'''printf '%s\n' "$$" > "$1.tmp" && mv "$1.tmp" "$1"; exec sleep 60
'''


def a_taker_refused_at_the_bound_leaves_no_name(r):
    """T makes the lock and writes its name (held there by the seam); a live process S, started after T (a later
    number), gets a name beside T's. T comes first: it stays and waits for S, and gives up at its 5 looks. Before
    UAK-291 the guard's EXIT trap took T's name out; now the library does before it returns: no name of T is left, so
    when S leaves (its name, then rmdir) no lock is left either (the next taker gets in at once)."""
    s = Scene(r, "bound")
    sl = None
    try:
        go = s.d / "go.T"
        go.write_text("", encoding="utf-8")
        s.let_go("go.T.in.hold")
        s.let_go("out.T")
        t = s.holder("T", PAUSE=go.as_posix(), LOOKS=5)
        expect(until(lambda: len(lines(s.d / "go.T.in")) == 1), "T never wrote its name")
        tn = lines(s.d / "go.T.in")[0]
        (s.d / "sleeper.sh").write_text(SLEEPER, encoding="utf-8", newline="\n")
        sl = subprocess.Popen([r.bash, (s.d / "sleeper.sh").as_posix(), (s.d / "spid").as_posix()], stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env_of(r))
        expect(until(lambda: lines(s.d / "spid")), "the sleeper never started")
        sp = lines(s.d / "spid")[0]
        sn = "o.%s.7" % sp
        (s.l / sn).write_text("", encoding="utf-8")
        (s.d / "go.T.in.hold").unlink()
        t.communicate(timeout=60)
        stays = int(sp) > int(tn.split(".")[1])
        expect(t.returncode == 1, "T gave up at the bound: exit %d" % t.returncode)
        expect(not stays or lines(s.d / "go.T.saw")[:1] == ["stay"], "T, the earlier name, stayed beside S's: %r" % lines(s.d / "go.T.saw"))
        expect(lines(s.d / "left.T") == [sn], "the take took T's name out before it returned (not T's EXIT trap): %r (T %s)"
               % (lines(s.d / "left.T"), tn))
        expect(s.names() == [sn], "T's name left with T, S's stays: %r (T %s)" % (s.names(), tn))
        (s.l / sn).unlink()  # S leaves as a holder does: its name, then the lock, which nothing of T keeps
        os.rmdir(s.l)
        code, looks = s.run("N", LOOKS=5)
        expect(code == 0 and len(looks) == 0 and s.names() is None, "the next taker got in at once: exit %d, %d looks, %r"
               % (code, len(looks), s.names()))
        # A taker that never got its name in (the lock someone else's): it gives up and leaves the lock as it was.
        s.l.mkdir()
        (s.l / sn).write_text("", encoding="utf-8")
        code, looks = s.run("M", LOOKS=3)
        expect(code == 1 and len(looks) == 3 and s.names() == [sn], "a waiter refused at the bound leaves the lock as it found "
                                                                   "it: exit %d, %d looks, %r" % (code, len(looks), s.names()))
        return "T %s (%s), its name gone; next taker in at once" % ("stayed and gave up" if stays else "backed off (S's number came first)", tn)
    finally:
        if sl is not None and sl.poll() is None:
            sl.kill()
            sl.communicate()
        s.close()


TESTS = [two_takers_never_both_hold_under_a_non_exclusive_mkdir, a_plain_mkdir_lock_fails_the_same_race,
         a_dead_takers_lock_is_taken_again, the_subagent_lock_runs_through_the_library, two_locks_in_one_process,
         a_callers_exit_trap_still_runs, an_uncontended_take_starts_no_more_processes,
         a_taker_refused_at_the_bound_leaves_no_name]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    results = []
    with tempfile.TemporaryDirectory(prefix="uak-lks-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        for test in TESTS:
            if args.case and test.__name__ not in args.case:
                continue
            started = time.monotonic()
            try:
                note = test(runner)
                results.append((test.__name__, True, "%s, %.2fs" % (note, time.monotonic() - started)))
            except Exception as exc:  # noqa: BLE001
                # Named as an assertion: uak red tells a wrong result from a missing file by that word.
                results.append((test.__name__, False, "AssertionError: " + str(exc)[:2500]))
    for name, ok, info in results:
        print(("PASS " if ok else "FAIL ") + name + " (" + info + ")")
    passed = sum(1 for _, ok, _ in results if ok)
    print("LOCK_SHARED_RESULT %s passed=%d failed=%d" % ("PASS" if passed == len(results) else "FAIL", passed, len(results) - passed))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
