#!/usr/bin/env python3
"""UAK-292: the read cache's lock and temp folders hold under a `mkdir` that is not exclusive. Ubuntu 26.04 ships the
Rust coreutils (uutils up to 0.10), whose `mkdir` exits 0 when the folder is there by the time it ends (UAK-291's
header): two writers both "made" `uak-read-cache/lock`, a reaper could remove a live holder's lock, and two processes
could both "make" one temp folder. Now the lock is lib/lock.sh's `uak_lock_take` and each temp folder `uak_dir_new`.
The race is forced on every system by a stand-in `mkdir` first on PATH (UAK-291's, plus a name filter): it checks that
the path is absent, waits at a barrier file until a second caller has passed the same check, makes the folder and exits
0 when it is a folder by then. A harness sources the engine's libraries and calls rc_put, rc_get, cache_put and the lock
functions on real Git clones.
  two_cache_writers_never_both_publish   two writers of one clone, 10 rounds, each round both "make" the lock: never both
                                   under it, every write's generation published once (no lost update)
  twelve_cache_writers_and_four_readers  twelve writers race for one cache while four readers read it: never two holders,
                                   every generation once, every hit a whole clone at the tip, no lock left
  a_live_cache_lock_is_never_reaped     a live holder whose lock is an hour old (the old rule broke it after a minute),
                                   and an older kit's live holder (`pid` holding PID.TOKEN), are waited for and outlast
                                   a waiter that gives up (its put publishes nothing); two waiters that judged one dead
                                   holder: the second never removes the lock the first took since
  a_killed_cache_holder_is_reaped_by_the_librarys_rule  a holder killed while holding: its lock taken at once; an empty
                                   lock (a taker killed before its name, or after taking it out): waited for while young,
                                   taken once 30 s old
  a_temp_folder_that_exists_is_not_reused  two and twelve uak_dir_new of one path: exactly one gets it; the temp folders
                                   of cache_put, rc_put and rc_get, "made" by mkdir while another process made and filled
                                   them: never written in, nothing published, the call fails (the command fetches)
  a_read_answers_when_the_cache_lock_cannot_be_taken  `uak status` with a live holder in the lock, and with lib/lock.sh
                                   missing: it answers (exit 0, the table) and keeps nothing
  the_hot_path_starts_no_more_processes  a put and a hit start what they started before UAK-292 (2141bf28, these shims):
                                   put 12 (cp, git x3, mkdir x4, mv x3, rm), now cp, git x3, mkdir x3, mv x3, rm, rmdir
                                   (and ps on macOS, the lock's process start); a hit 6 (cp, git x3, mkdir x2), the same
Run: python3 kit/.uak/tests/test_cache_lock_mkdir.py [--case NAME] [--package KIT]."""
import argparse
import os
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from test_hack import Runner, expect, resolve_binary

T0 = 1000000

# UAK-291's stand-in mkdir (test_lock_shared.py), with a filter: only a path whose last part matches the case pattern
# UAK_TEST_MKDIR_RACE waits at the barrier (a put makes other folders first). The barrier line is "PID PATH".
STANDIN = """#!/bin/sh
case "$#:$1" in 1:-*|1:) exec "@REAL@" "$@";; 1:*) ;; *) exec "@REAL@" "$@";; esac
if [ -e "$1" ]; then printf "mkdir: cannot create directory '%s': File exists\\n" "$1" >&2; exit 1; fi
b=${1##*/}
if [ -n "${UAK_TEST_MKDIR_BARRIER:-}" ] && case "$b" in ${UAK_TEST_MKDIR_RACE:-*}) true;; *) false;; esac; then
  printf '%s %s\\n' "$$" "$1" >> "$UAK_TEST_MKDIR_BARRIER"; j=0
  while :; do
    n=0; while IFS= read -r x; do n=$((n + 1)); done < "$UAK_TEST_MKDIR_BARRIER"
    [ "$n" -lt 2 ] && [ "$j" -lt 400 ] || break
    j=$((j + 1)); sleep 0.05 2>/dev/null || sleep 1
  done
fi
"@REAL@" "$1" 2>/dev/null || [ -d "$1" ]
"""

# The head of every harness: $1 the engine's .uak/bin, $2 ROOT (the cache is in its git dir), $3 the clone a put keeps,
# $4 TXROOT (coord-source says Read-Cache: 20), $5 the case's folder; the stand-in first on PATH when SHIM is set.
HEAD = r'''set -u
u() { cygpath -u "$1" 2>/dev/null || printf '%s' "$1"; }
[ -z "${SHIM:-}" ] || PATH="$(u "$SHIM"):$PATH"
UAK_BIN=$(u "$1") ROOT=$(u "$2") tx=$(u "$3") TXROOT=$(u "$4") d=$(u "$5"); shift 5
for l in lib/core.sh lib/config.sh lib/cache.sh; do . "$UAK_BIN/$l" || exit 9; done
NOW=1000000 REMOTE_URL=remote-x BASE=main CMD=status REG_MUTATE=-
rc_dir; mkdir -p "$RC_DIR"
w() { local n=0; while [ ! -e "$1" ] && [ "$n" -lt 600 ]; do n=$((n + 1)); sleep 0.05 2>/dev/null || sleep 1; done; }
'''

# A writer: ROUNDS rounds of `rc_put TX write`, each started when all N writers are ready, with its own barrier. Under
# the lock (rc_bump) it marks itself, checks no other writer is marked, holds HOLD s, checks again, and records the
# generation it wrote. A line in bad per fault; put.ME / miss.ME per round.
WRITER = HEAD + r'''me=$1 n=$2 rounds=$3 hold=$4
# Its own copy of the clone, as each command has its own TX: with ONE clone shared, rc_put's cp -R of it failed now and
# then while the other writer's git ran in it (about 1 run in 5 locally: a put missed before the lock, so its round
# had one taker at the barrier).
cp -R "$tx" "$d/tx.$me" && tx=$d/tx.$me || exit 9
f=$(declare -f rc_bump); eval "rc_bump_real${f#rc_bump}"
others() { local h c=0; for h in "$d"/hold.*; do [ -e "$h" ] && c=$((c + 1)); done; [ "$c" -le 1 ] || printf 'round %s: %s under the lock with %s other(s)\n' "$r" "$me" $((c - 1)) >> "$d/bad"; }
rc_bump() { : > "$d/hold.$me"; others; sleep "$hold"; others; rm -f "$d/hold.$me"; rc_bump_real; rc_gen; printf '%s\n' "$RC_GEN" >> "$d/gens"; }
r=0
while [ "$r" -lt "$rounds" ]; do
  UAK_TEST_MKDIR_BARRIER=$d/bar.$r; export UAK_TEST_MKDIR_BARRIER
  : > "$d/ready.$r.$me"; j=0
  while :; do c=0; for x in "$d"/ready.$r.*; do [ -e "$x" ] && c=$((c + 1)); done; [ "$c" -lt "$n" ] && [ "$j" -lt 1200 ] || break; j=$((j + 1)); sleep 0.02 2>/dev/null || sleep 1; done
  if rc_put "$tx" write; then printf '%s\n' "$r" >> "$d/put.$me"; else printf '%s\n' "$r" >> "$d/miss.$me"; fi
  r=$((r + 1))
done
'''

# A reader: rc_get until $d/stop exists; each hit must be a whole clone at TIP holding tasks/T.md. hits.ME, bad.
READER = HEAD + r'''me=$1 tip=$2 i=0
while [ ! -e "$d/stop" ] && [ "$i" -lt 2000 ]; do
  i=$((i + 1)); TX=$TXROOT/read-$me-$i
  if rc_get; then
    h=$(git -C "$TX" rev-parse -q --verify HEAD 2>/dev/null)
    [ "$h" = "$tip" ] && [ -f "$TX/tasks/T.md" ] || printf 'reader %s: a hit that is not the whole clone (%s)\n' "$me" "$h" >> "$d/bad"
    printf '%s\n' "$i" >> "$d/hits.$me"
  fi
  rm -rf "$TX"
done
'''

# A holder of the cache's lock: rc_lock, then a mark, then held until $d/go.NAME, then whether it still held it.
HOLDER = HEAD + r'''n=$1
rc_lock; printf '%s %s\n' "$?" "$$" > "$d/took.$n.tmp"; mv "$d/took.$n.tmp" "$d/took.$n"
w "$d/go.$n"
if rc_held; then echo held > "$d/end.$n"; else echo lost > "$d/end.$n"; fi
rc_unlock
'''

# A waiter: `rc_put TX write` (UAK_RC_SPINS from the environment) or rc_lock alone; its answer and the seconds it took.
WAITER = HEAD + r'''what=$1 n=$2
s=$(date +%s)
if [ "$what" = put ]; then rc_put "$tx" write; c=$?; else rc_lock; c=$?; [ "$c" != 0 ] || rc_unlock; fi
printf '%s %s\n' "$c" $(($(date +%s) - s)) > "$d/answer.$n"
'''

# A waiter stopped at its first look at DEAD's pid (kill -0), until $d/go.NAME exists; then rc_lock and a hold. Its name
# is pn, not n or me: the override runs inside uak_lock_take and would read that function's locals.
PAUSED = HEAD + r'''pn=$1 dead=$2
kill() { if [ "${2:-}" = "$dead" ] && [ ! -e "$d/at.$pn" ]; then : > "$d/at.$pn"; w "$d/go.$pn"; fi; builtin kill "$@"; }
rc_lock; printf '%s\n' "$?" > "$d/took.$pn"
w "$d/out.$pn"
if rc_held; then echo held > "$d/end.$pn"; else echo lost > "$d/end.$pn"; fi
rc_unlock
'''

# One uak_dir_new of $1, after all N callers are ready, under the stand-in: its answer in dir.ME.
DIRNEW = HEAD + r'''p=$(u "$1") me=$2 n=$3
. "$UAK_BIN/lib/lock.sh"
: > "$d/ready.$me"; j=0
while :; do c=0; for x in "$d"/ready.*; do [ -e "$x" ] && c=$((c + 1)); done; [ "$c" -lt "$n" ] && [ "$j" -lt 1200 ] || break; j=$((j + 1)); sleep 0.02 2>/dev/null || sleep 1; done
uak_dir_new "$p"; printf '%s\n' "$?" > "$d/dir.$me"
'''

# The three temp folders, each "made" while the test makes and fills it (the barrier's other caller).
TEMPS = HEAD + r'''what=$1
case "$what" in
  cache_put) TX=$tx UAK_S_TX=$tx UAK_S_VARS=UAK_S_tasks UAK_S_tasks=T-001
             if cache_put; then echo "answer 0"; else echo "answer 1 ${CACHE_WHY:-}"; fi;;
  rc_put) if rc_put "$tx" write; then echo "answer 0"; else echo "answer 1"; fi;;
  rc_get) TX=$TXROOT/try-read; if rc_get; then echo "answer 0"; else echo "answer 1"; fi;;
esac
'''

COUNT = HEAD + r'''PROGS=$d/progs.put; export PROGS; PATH="$(u "$SHIMS"):$PATH"
rc_put "$tx" write; echo "put $?"
PROGS=$d/progs.get; TX=$TXROOT/try-read; rc_get; echo "get $?"
'''


def env_of(r, extra=None):
    e = {k: v for k, v in r.env.items() if k not in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "UAK_LOCK_MINE",
                                                      "UAK_LOCK_NAME", "UAK_TEST_MKDIR_BARRIER", "UAK_TEST_MKDIR_RACE",
                                                      "UAK_RC_SPINS", "UAK_CACHE", "UAK_NOW", "SHIM")}
    e.update({k: str(v) for k, v in (extra or {}).items()})
    return e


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


def git(r, cwd, *args):
    return subprocess.run([r.git, "-C", str(cwd)] + list(args), env=env_of(r), check=True, capture_output=True, text=True,
                          timeout=120).stdout.strip()


class Cache:
    """ROOT, a clone with one commit (tasks/T.md) and refs/uak/config, TXROOT with Read-Cache: 20, and the case folder."""

    def __init__(self, r, name):
        self.r, self.base = r, r.scratch / name
        self.root, self.tx, self.txroot, self.d = (self.base / x for x in ("root", "tx", "txroot", "d"))
        for p in (self.root, self.tx, self.txroot, self.d):
            p.mkdir(parents=True)
        for repo in (self.root, self.tx):
            git(r, repo, "init", "-q")
            git(r, repo, "config", "user.email", "t@example.invalid")
            git(r, repo, "config", "user.name", "t")
        (self.tx / "tasks").mkdir()
        (self.tx / "tasks/T.md").write_text("x\n", encoding="utf-8", newline="\n")
        git(r, self.tx, "add", "-A")
        git(r, self.tx, "commit", "-qm", "t")
        git(r, self.root, "commit", "-q", "--allow-empty", "-m", "r")
        git(r, self.tx, "update-ref", "refs/uak/config", "HEAD")
        self.tip = git(r, self.tx, "rev-parse", "HEAD")
        (self.txroot / "coord-source").write_text("Read-Cache: 20\n", encoding="utf-8", newline="\n")
        self.rc = self.root / ".git/uak-read-cache"
        self.lock = self.rc / "lock"
        self.procs = []

    def script(self, name, text):
        p = self.base / (name + ".sh")
        p.write_text(text, encoding="utf-8", newline="\n")
        return p

    def args(self, script, *extra):
        return [self.r.bash, script.as_posix(), (self.r.package / ".uak/bin").as_posix(), self.root.as_posix(),
                self.tx.as_posix(), self.txroot.as_posix(), self.d.as_posix()] + [str(x) for x in extra]

    def start(self, script, *extra, env=None):
        p = subprocess.Popen(self.args(script, *extra), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, env=env_of(self.r, env))
        self.procs.append(p)
        return p

    def run(self, script, *extra, env=None, timeout=180):
        p = subprocess.run(self.args(script, *extra), stdin=subprocess.DEVNULL, capture_output=True, text=True,
                           errors="replace", env=env_of(self.r, env), timeout=timeout)
        return p.returncode, p.stdout, p.stderr

    def names(self):
        try:
            return sorted(x for x in os.listdir(self.lock) if x.startswith("o.") or x == "pid")
        except OSError:
            return None

    def age(self, path, seconds):
        t = time.time() - seconds
        os.utime(path, (t, t))

    def gen(self):
        g = lines(self.rc / "gen")
        return int(g[0]) if g else 0

    def current(self):
        c = lines(self.rc / "current")
        return c[0] if c else None

    def close(self):
        (self.d / "stop-sleepers").write_text("", encoding="utf-8")
        for p in self.procs:
            if p.poll() is None:
                p.kill()
            p.communicate()


def writable(func, path, _exc):
    """rmtree's onerror: Git's object files are read-only, and Windows refuses to delete them until they are writable."""
    os.chmod(path, stat.S_IWRITE)
    func(path)


def standin(r, where):
    """The folder of the stand-in mkdir; checked: bash runs it first on PATH, it refuses a path that exists, passes -p on."""
    d = where / "standin"
    d.mkdir(parents=True)
    real = subprocess.run([r.bash, "-c", "command -v mkdir"], env=env_of(r), capture_output=True, text=True, timeout=60).stdout.strip()
    expect(real.startswith("/"), "the real mkdir is found: %r" % real)
    p = d / "mkdir"
    p.write_text(STANDIN.replace("@REAL@", real), encoding="utf-8", newline="\n")
    p.chmod(p.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    probe = where / "probe"
    out = subprocess.run([r.bash, "-c", 'PATH="$(cygpath -u "$SHIM" 2>/dev/null || printf "%s" "$SHIM"):$PATH"; command -v mkdir; '
                                        'mkdir "$1" && echo made; mkdir "$1" || echo refused; mkdir -p "$1/a/b" && echo deep',
                          "x", probe.as_posix()], env=env_of(r, {"SHIM": d.as_posix()}), capture_output=True, text=True,
                         timeout=60).stdout.splitlines()
    expect(out[:1] and out[0].endswith("standin/mkdir"), "bash runs the stand-in first on PATH: %r" % out)
    expect(out[1:] == ["made", "refused", "deep"], "the stand-in makes, refuses, passes -p on: %r" % out)
    return d


def wait_all(procs, seconds):
    errs = []
    for p in procs:
        try:
            _, err = p.communicate(timeout=seconds)
        except subprocess.TimeoutExpired:
            p.kill()
            _, err = p.communicate()
            errs.append("a process did not end")
        e = err.decode("utf-8", "replace").strip()
        if e:
            errs.append(e[-300:])
    return errs


def writers_race(r, name, n, rounds, hold, readers=0):
    c = Cache(r, name)
    try:
        shim = standin(r, c.base)
        w = c.script("writer", WRITER)
        env = {"SHIM": shim.as_posix(), "UAK_TEST_MKDIR_RACE": "lock", "UAK_RC_SPINS": "600"}
        rd = [c.start(c.script("reader", READER), "R%d" % k, c.tip) for k in range(readers)]
        ws = [c.start(w, "W%d" % k, n, rounds, hold, env=env) for k in range(n)]
        errs = wait_all(ws, 120 + rounds * n * 10)
        (c.d / "stop").write_text("", encoding="utf-8")
        errs += wait_all(rd, 120)
        forced = sum(1 for k in range(rounds) if len(lines(c.d / ("bar.%d" % k))) >= 2)
        puts = sum(len(lines(c.d / ("put.W%d" % k))) for k in range(n))
        misses = sum(len(lines(c.d / ("miss.W%d" % k))) for k in range(n))
        hits = sum(len(lines(c.d / ("hits.R%d" % k))) for k in range(readers))
        return c, forced, puts, misses, hits, lines(c.d / "bad"), sorted(int(g) for g in lines(c.d / "gens")), errs
    finally:
        c.close()


def check_race(c, n, rounds, forced, puts, misses, gens, bad, errs):
    expect(forced == rounds, "the stand-in let two writers past its check of the lock in every round: %d of %d (%s)" % (forced, rounds, errs[:2]))
    expect(not bad, "under a mkdir that is not exclusive: %s %s" % (bad[:6], errs[:2]))
    expect(puts == n * rounds and misses == 0, "every write got the lock and published (a bound of 60 s): %d puts, %d misses of %d %s"
           % (puts, misses, n * rounds, errs[:2]))
    expect(gens == list(range(1, n * rounds + 1)), "each generation written once, none lost: %r" % gens)
    expect(c.gen() == n * rounds, "the cache's generation is the number of writes: %d" % c.gen())
    cur = c.current()
    expect(cur and (c.rc / cur / "stamp").is_file() and (c.rc / cur / "tx/tasks/T.md").is_file(), "current names a whole entry: %r" % cur)
    expect(not c.lock.exists() and not list(c.d.glob("hold.*")), "no lock and no holder left: %r" % c.names())


def two_cache_writers_never_both_publish(r):
    rounds = 10
    c, forced, puts, misses, _, bad, gens, errs = writers_race(r, "two", 2, rounds, "0.2")
    check_race(c, 2, rounds, forced, puts, misses, gens, bad, errs)
    return "%d rounds, both made the lock in each; never both under it; generations 1..%d once each" % (rounds, 2 * rounds)


def twelve_cache_writers_and_four_readers(r):
    n, rounds = 12, 2
    c, forced, puts, misses, hits, bad, gens, errs = writers_race(r, "twelve", n, rounds, "0.05", readers=4)
    check_race(c, n, rounds, forced, puts, misses, gens, bad, errs)
    return "%d writers x %d rounds, %d hits read whole" % (n, rounds, hits)


def sleeper(r, c, name):
    """A live process of the shell's own pid namespace (Git Bash: MSYS pids): its pid."""
    pid = c.base / (name + ".pid")
    # No exec and no pipes: Git Bash runs an exec'd program as a child that outlives a kill of bash and held the pipes
    # open, so the cleanup waited 120 s (windows (1), run 47386637707). It ends itself when the case folder's stop is there.
    p = subprocess.Popen([r.bash, "-c", 'printf "%s\\n" "$$" > "$1.tmp" && mv "$1.tmp" "$1"; i=0; '
                                        'while [ ! -e "$2" ] && [ "$i" -lt 600 ]; do sleep 0.2; i=$((i + 1)); done',
                          "x", pid.as_posix(), (c.d / "stop-sleepers").as_posix()],
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env_of(r))
    c.procs.append(p)
    expect(until(lambda: lines(pid)), "the sleeper never started")
    return lines(pid)[0]


def dead_pid(r):
    return subprocess.run([r.bash, "-c", "echo $$"], capture_output=True, text=True, env=env_of(r), timeout=60).stdout.strip()


def a_live_cache_lock_is_never_reaped(r):
    notes = []
    c = Cache(r, "live")
    try:
        # One put first: an entry and a generation the waiter's put must leave as they are.
        code, out, err = c.run(c.script("waiter", WAITER), "put", "first")
        expect(lines(c.d / "answer.first")[:1] and lines(c.d / "answer.first")[0].startswith("0 "), "the first put: %r %s" % (lines(c.d / "answer.first"), err[-300:]))
        gen, cur = c.gen(), c.current()
        # H holds the lock; its lock is made an hour old (the rule before UAK-292 broke a lock older than a minute).
        c.start(c.script("holder", HOLDER), "H")
        expect(until(lambda: lines(c.d / "took.H")), "H never took the lock")
        expect(lines(c.d / "took.H")[0].split()[0] == "0", "H took the lock: %r" % lines(c.d / "took.H"))
        held = c.names()
        c.age(c.lock, 3600)
        code, out, err = c.run(c.script("waiter", WAITER), "put", "W", env={"UAK_RC_SPINS": "5"})
        a = lines(c.d / "answer.W")
        expect(a and a[0].split()[0] == "1", "the waiter's put gave up (no cache, the command goes on): %r %s" % (a, err[-300:]))
        expect(c.names() == held, "H's lock is as H made it: %r, was %r" % (c.names(), held))
        expect((c.gen(), c.current()) == (gen, cur), "the waiter published nothing: gen %d current %r (was %d %r)" % (c.gen(), c.current(), gen, cur))
        expect(not list(c.rc.glob(".tmp-*")), "the waiter left no temp folder: %r" % sorted(os.listdir(c.rc)))
        (c.d / "go.H").write_text("", encoding="utf-8")
        expect(until(lambda: lines(c.d / "end.H")), "H never ended")
        expect(lines(c.d / "end.H") == ["held"], "H still held its hour-old lock when it ended: %r" % lines(c.d / "end.H"))
        expect(until(lambda: not c.lock.exists()), "H's unlock removed its lock: %r" % c.names())
        notes.append("an hour-old live lock outlasted a waiter")
        # An older kit's live holder: `lock/pid` holding PID.TOKEN (UAK-142's format). Its PID is the one judged.
        live = sleeper(r, c, "old-kit")
        c.lock.mkdir()
        (c.lock / "pid").write_text(live + ".4242\n", encoding="utf-8", newline="\n")
        code, out, err = c.run(c.script("waiter", WAITER), "lock", "O", env={"UAK_RC_SPINS": "5"})
        a = lines(c.d / "answer.O")
        expect(a and a[0].split()[0] == "1" and c.names() == ["pid"], "an older kit's live holder is waited for, never broken: %r, lock %r %s"
               % (a, c.names(), err[-300:]))
        (c.lock / "pid").unlink()
        c.lock.rmdir()
        notes.append("an older kit's live holder waited for")
        # Two waiters judged one dead holder (both stopped at its kill -0); A goes on and takes the lock; then B goes on:
        # B must leave A's lock where it is.
        dead = dead_pid(r)
        expect(dead.isdigit(), "a dead pid: %r" % dead)
        c.lock.mkdir()
        (c.lock / ("o.%s.77" % dead)).write_text("", encoding="utf-8")
        p = c.script("paused", PAUSED)
        c.start(p, "A", dead)
        c.start(p, "B", dead)
        expect(until(lambda: (c.d / "at.A").exists() and (c.d / "at.B").exists()), "both waiters judged the dead holder")
        (c.d / "go.A").write_text("", encoding="utf-8")
        expect(until(lambda: lines(c.d / "took.A")), "A never took the lock")
        a_names = c.names()
        expect(lines(c.d / "took.A") == ["0"] and a_names and len(a_names) == 1, "A took the lock: %r %r" % (lines(c.d / "took.A"), a_names))
        (c.d / "go.B").write_text("", encoding="utf-8")
        looks = []
        for _ in range(15):
            looks.append(c.names() == a_names)
            time.sleep(0.05)
        expect(all(looks), "A's lock stayed every instant after B went on: %d of %d looks" % (sum(looks), len(looks)))
        (c.d / "out.A").write_text("", encoding="utf-8")
        expect(until(lambda: lines(c.d / "end.A")) and lines(c.d / "end.A") == ["held"], "A held its lock to the end: %r" % lines(c.d / "end.A"))
        expect(until(lambda: lines(c.d / "took.B")) and lines(c.d / "took.B") == ["0"], "B took the lock after A: %r" % lines(c.d / "took.B"))
        (c.d / "out.B").write_text("", encoding="utf-8")
        expect(until(lambda: lines(c.d / "end.B")) and lines(c.d / "end.B") == ["held"], "B held it: %r" % lines(c.d / "end.B"))
        expect(until(lambda: not c.lock.exists()), "no lock left: %r" % c.names())
        notes.append("the second judge of a dead holder left the first's lock")
        return "; ".join(notes)
    finally:
        c.close()


def a_killed_cache_holder_is_reaped_by_the_librarys_rule(r):
    c = Cache(r, "killed")
    try:
        h = c.start(c.script("holder", HOLDER), "K")
        expect(until(lambda: lines(c.d / "took.K")), "K never took the lock")
        pid = lines(c.d / "took.K")[0].split()[1]
        subprocess.run([r.bash, "-c", 'kill -9 "$1"', "x", pid], env=env_of(r), timeout=60)
        h.communicate(timeout=60)
        expect(c.names() and len(c.names()) == 1, "K, killed holding the lock, left its name: %r" % c.names())
        started = time.monotonic()
        c.run(c.script("waiter", WAITER), "lock", "N")
        took = time.monotonic() - started
        expect(lines(c.d / "answer.N")[:1] and lines(c.d / "answer.N")[0].split()[0] == "0", "the next taker took a dead holder's lock: %r" % lines(c.d / "answer.N"))
        expect(not c.lock.exists(), "and dropped it: %r" % c.names())
        # An empty lock: what a taker killed between its mkdir and its name leaves (and one killed between taking its
        # name out and its rmdir). Young: waited for; 30 s old: taken.
        c.lock.mkdir()
        c.run(c.script("waiter", WAITER), "lock", "Y", env={"UAK_RC_SPINS": "6"})
        expect(lines(c.d / "answer.Y")[:1] and lines(c.d / "answer.Y")[0].split()[0] == "1" and c.names() == [],
               "a young empty lock is waited for, not broken: %r %r" % (lines(c.d / "answer.Y"), c.names()))
        c.age(c.lock, 31)
        c.run(c.script("waiter", WAITER), "lock", "Z", env={"UAK_RC_SPINS": "6"})
        expect(lines(c.d / "answer.Z")[:1] and lines(c.d / "answer.Z")[0].split()[0] == "0" and not c.lock.exists(),
               "an empty lock 31 s old is taken: %r %r" % (lines(c.d / "answer.Z"), c.names()))
        return "dead holder's lock taken (%.1f s); empty lock waited for young, taken at 31 s" % took
    finally:
        c.close()


def a_temp_folder_that_exists_is_not_reused(r):
    notes = []
    base = r.scratch / "temps"
    base.mkdir()
    shim = standin(r, base)
    # The temp folders of the cache: the test is the barrier's other caller; it makes the folder and fills it, then
    # lets the function's mkdir go on (it fails, finds a folder, and exits 0, as uutils does).
    for what, race in (("cache_put", ".tmp-*"), ("rc_put", ".tmp-*"), ("rc_get", "try-read")):
        c = Cache(r, "temp-" + what)
        try:
            if what == "rc_get":  # an entry to read
                code, out, err = c.run(c.script("waiter", WAITER), "put", "first")
                expect(lines(c.d / "answer.first")[:1] and lines(c.d / "answer.first")[0].startswith("0 "), "the first put: %s" % err[-300:])
            gen, cur = c.gen(), c.current()
            bar = c.d / "bar"
            env = {"SHIM": shim.as_posix(), "UAK_TEST_MKDIR_BARRIER": bar.as_posix(), "UAK_TEST_MKDIR_RACE": race}
            out_f = c.d / "out"
            with open(out_f, "w") as fh:  # the child has its own handle: this one is closed at once (Windows)
                p = subprocess.Popen(c.args(c.script("temps", TEMPS), what), stdin=subprocess.DEVNULL, stdout=fh,
                                     stderr=subprocess.PIPE, env=env_of(r, env))
            c.procs.append(p)
            expect(until(lambda: lines(bar)), "%s never reached its mkdir of a temp folder" % what)
            path = lines(bar)[0].split(" ", 1)[1]
            code = subprocess.run([r.bash, "-c", 'mkdir "$1" && printf "theirs\\n" > "$1/theirs" && printf "test %s\\n" "$1" >> "$2"',
                                   "x", path, bar.as_posix()], env=env_of(r), timeout=60).returncode
            expect(code == 0, "the test made %s" % path)
            p.communicate(timeout=120)
            answer = lines(out_f)
            real = subprocess.run([r.bash, "-c", 'cygpath -w "$1" 2>/dev/null || printf "%s" "$1"', "x", path], capture_output=True,
                                  text=True, env=env_of(r), timeout=60).stdout.strip()
            inside = sorted(os.listdir(real)) if os.path.isdir(real) else None
            expect(answer[:1] and answer[0].startswith("answer 1"), "%s, whose temp folder another process made, fails: %r" % (what, answer))
            expect(inside == ["theirs"] and Path(real, "theirs").read_text(encoding="utf-8") == "theirs\n",
                   "%s never wrote in the other's folder: %r" % (what, inside))
            if what == "rc_put":
                expect((c.gen(), c.current()) == (gen, cur), "rc_put published nothing: %d %r (was %d %r)" % (c.gen(), c.current(), gen, cur))
            if what == "cache_put":
                entries = [x for x in os.listdir(c.root / ".git/uak-cache") if not x.startswith(".tmp-")] if (c.root / ".git/uak-cache").exists() else []
                expect(entries == [], "cache_put made no entry: %r" % entries)
            notes.append("%s refused (%s)" % (what, answer[0]))
        finally:
            c.close()
    # Two and twelve uak_dir_new of one path under the stand-in: exactly one gets it.
    for n in (2, 12):
        c = Cache(r, "dirnew-%d" % n)
        try:
            target = c.base / "the-dir"
            s = c.script("dirnew", DIRNEW)
            env = {"SHIM": shim.as_posix(), "UAK_TEST_MKDIR_BARRIER": (c.d / "bar").as_posix(), "UAK_TEST_MKDIR_RACE": "the-dir"}
            ps = [c.start(s, target.as_posix(), "P%d" % k, n, env=env) for k in range(n)]
            errs = wait_all(ps, 120)
            got = [lines(c.d / ("dir.P%d" % k)) for k in range(n)]
            expect(len(lines(c.d / "bar")) >= 2, "two callers passed the stand-in's check: %r" % lines(c.d / "bar"))
            expect(sorted(g[0] if g else "?" for g in got).count("0") == 1, "exactly one of %d uak_dir_new got the folder: %r %s" % (n, got, errs[:2]))
            expect(sorted(os.listdir(target)) == [".uak-new"], "the folder holds its owner's name file only: %r" % sorted(os.listdir(target)))
            notes.append("%d callers: one owner" % n)
        finally:
            c.close()
    return "; ".join(notes)


def a_read_answers_when_the_cache_lock_cannot_be_taken(r):
    f = r.fixture("answers", paths={"HACK-%03d" % i: "src/t%d/" % i for i in range(1, 3)}, count=2, shared_repo=True)
    env = {"UAK_AGENT": "agent-1", "UAK_REMOTE": "origin", "UAK_HUMAN": "", "UAK_DEDUPE": "off", "UAK_READ_CACHE": "on",
           "UAK_RC_SPINS": "5"}
    rc = f.clones[0] / ".git/uak-read-cache"
    c = Cache(r, "answers-live")
    notes = []
    try:
        def status(now, bin_=None):
            cmd = [r.bash, (bin_ or (f.worktrees[0] / ".uak/bin")).as_posix() + "/uak", "status"]
            p = subprocess.run(cmd, cwd=str(f.worktrees[0]), capture_output=True, text=True, errors="replace",
                               env=env_of(r, dict(env, UAK_NOW=str(now))), timeout=240)
            return p.returncode, p.stdout, p.stderr
        code, out, err = status(T0 + 1)
        expect(code == 0 and "AVAILABLE=2" in out, "a first status: %d %s %s" % (code, out[-300:], err[-300:]))
        # A live holder in the lock and no entry kept: status answers, and keeps nothing while the lock is held.
        live = sleeper(r, c, "holder")
        if (rc / "current").exists():
            (rc / "current").unlink()
        lock = rc / "lock"
        lock.mkdir()
        (lock / ("o.%s.5" % live)).write_text("", encoding="utf-8")
        code, out, err = status(T0 + 2)
        expect(code == 0 and "AVAILABLE=2" in out and "claims as of" not in out, "status with the cache's lock held answers "
               "from a fetch: %d %s %s" % (code, out[-300:], err[-300:]))
        expect(sorted(os.listdir(lock)) == ["o.%s.5" % live], "the live holder's lock is untouched: %r" % sorted(os.listdir(lock)))
        expect(not (rc / "current").exists(), "nothing was kept while the lock was held: %r" % sorted(os.listdir(rc)))
        expect(not list(rc.glob(".tmp-*")), "and no temp folder of the put was left: %r" % sorted(os.listdir(rc)))
        (lock / ("o.%s.5" % live)).unlink()
        lock.rmdir()
        code, out, err = status(T0 + 3)
        code, out, err = status(T0 + 4)
        expect(code == 0 and "claims as of 1 s ago" in out, "once the holder is gone the cache serves again: %s" % out[-200:])
        notes.append("a held lock: answered, nothing kept; free: cached again")
        # lib/lock.sh missing (a copy of the kit without it): status answers, nothing kept.
        kit = r.scratch / "answers-kit/.uak/bin"
        import shutil
        shutil.copytree(f.worktrees[0] / ".uak/bin", kit)
        (kit / "lib/lock.sh").unlink()
        shutil.rmtree(rc, onerror=writable)
        for now in (T0 + 5, T0 + 6):
            code, out, err = status(now, kit)
            expect(code == 0 and "AVAILABLE=2" in out and "claims as of" not in out and "lock.sh" not in out + err,
                   "status without lock.sh answers from a fetch, silently: %d %s %s" % (code, out[-300:], err[-300:]))
        expect(not (rc / "current").exists(), "and keeps nothing: %r" % (sorted(os.listdir(rc)) if rc.exists() else None))
        notes.append("no lock.sh: answered, nothing kept")
        return "; ".join(notes)
    finally:
        c.close()


def the_hot_path_starts_no_more_processes(r):
    c = Cache(r, "count")
    shims = c.base / "shims"
    shims.mkdir()
    progs = "mkdir rm rmdir cp mv git find ps stat date sleep cat ls kill sed awk grep tr cut head tail"
    out = subprocess.run([r.bash, "-c", 'for p in ' + progs + '; do real=$(type -P "$p") && printf "%s %s\\n" "$p" "$real"; done'],
                         capture_output=True, text=True, env=env_of(r), timeout=60).stdout
    for row in out.splitlines():
        name, real = row.split(" ", 1)
        f = shims / name
        f.write_text('#!/bin/sh\nprintf "%%s\\n" %s >> "$PROGS"\nexec "%s" "$@"\n' % (name, real), encoding="utf-8", newline="\n")
        f.chmod(f.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    try:
        code, out, err = c.run(c.script("count", COUNT), env={"SHIMS": shims.as_posix()})
        expect(out.split() == ["put", "0", "get", "0"], "a put then a hit: %r %s" % (out, err[-300:]))
        put, get = sorted(lines(c.d / "progs.put")), sorted(lines(c.d / "progs.get"))
        want_put = sorted(["cp", "git", "git", "git", "mkdir", "mkdir", "mkdir", "mv", "mv", "mv", "rm", "rmdir"] + (["ps"] if sys.platform == "darwin" else []))
        want_get = sorted(["cp", "git", "git", "git", "mkdir", "mkdir"])
        expect(put == want_put, "a put starts %d processes (%r); expected %r" % (len(put), put, want_put))
        expect(get == want_get, "a hit starts %d processes (%r); expected %r" % (len(get), get, want_get))
        return "put %d processes (before UAK-292: 12), hit %d (before: 6)" % (len(put), len(get))
    finally:
        c.close()


TESTS = [two_cache_writers_never_both_publish, twelve_cache_writers_and_four_readers, a_live_cache_lock_is_never_reaped,
         a_killed_cache_holder_is_reaped_by_the_librarys_rule, a_temp_folder_that_exists_is_not_reused,
         a_read_answers_when_the_cache_lock_cannot_be_taken, the_hot_path_starts_no_more_processes]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    results = []
    with tempfile.TemporaryDirectory(prefix="uak-clm-") as tmp:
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
    print("CACHE_LOCK_MKDIR_RESULT %s passed=%d failed=%d" % ("PASS" if passed == len(results) else "FAIL", passed, len(results) - passed))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
