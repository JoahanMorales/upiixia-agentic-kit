#!/usr/bin/env python3
"""UAK-293: the last two `mkdir` claims of the kit go to lib/lock.sh, and kit_lint keeps new ones out. Ubuntu 26.04 ships
the Rust coreutils (uutils up to 0.10), whose `mkdir` exits 0 when the folder is there by the time it ends (UAK-291's
header), so two processes can both "make" one folder. Before: `refresh_spawn` of `tokens` started its background scan
behind `mkdir LOCK` (a lock older than 120 s broken, a live scan's too), and `bb_flush_job` of `hook` took its clone
folder with `mkdir`. Now the scan's lock is `uak_lock_take`, taken by the process that scans (a `bash -c` that execs the
scan keeps its PID), and the folder is `uak_dir_new`. The race is forced on every system by UAK-291's stand-in `mkdir`
first on PATH (absent check, a barrier until a second caller passed it, then make, exit 0 when it is a folder by then).
  one_background_scan_under_a_non_exclusive_mkdir  ten `tokens --budget-check ID --local` at once, 5 rounds, each
                                   round two of them both "make" the scan's lock: one scan starts, never two, and the
                                   scan writes the total; it holds the lock until it ends (a stand-in `mv` holds the scan
                                   at its last step until every other caller gave up); no process is left
  a_killed_scan_is_replaced_at_once  a scan killed while it holds the lock: the next call starts a scan at once (before:
                                   none for 120 s, the age of `at`), which writes the total and leaves no lock
  one_flush_folder_under_a_non_exclusive_mkdir  ten `bb_flush_job` of one hook (one folder name) at once, 5 rounds,
                                   under the stand-in: exactly one flushes in the folder and records itself as its
                                   owner, the others flush in TMPDIR; the folder is gone afterwards
  the_lint_refuses_a_new_mkdir_claim  `check_mkdir_lock` of scripts/kit_lint.py names file and line of every `mkdir`
                                   without -p in a shell file of kit/.uak/bin (if, ||, until, while !, $( ), env
                                   prefix, `command`, a split line, CRLF), never `mkdir -p` in its forms, a comment, a
                                   quoted text, a name like CACHE_WHY=mkdir; lib/lock.sh is exempt; a new
                                   `mkdir "$x/lock"` in a copy of a library fails; an entry of MKDIR_ALLOWED that
                                   matches no line fails; each entry has a reason; `kit-lint: ok` does not excuse one
  the_lint_passes_on_the_tree      the check finds nothing in the package's kit/.uak/bin, and `main` runs it
Run: python3 kit/.uak/tests/test_mkdir_claims.py [--case NAME] [--package KIT]."""
import argparse
import importlib.util
import os
import re
import shutil
import stat
import subprocess
import tempfile
import time
from pathlib import Path

from test_hack import Runner, expect, resolve_binary

REPO = Path(__file__).resolve().parents[3]

# UAK-291's stand-in mkdir (test_lock_shared.py) with test_cache_lock_mkdir's name filter, and a log: every one-path
# call whose last part matches UAK_TEST_MKDIR_RACE writes "PPID PATH" (the caller) to UAK_TEST_MKDIR_LOG first.
STANDIN = """#!/bin/sh
case "$#:$1" in 1:-*|1:) exec "@REAL@" "$@";; 1:*) ;; *) exec "@REAL@" "$@";; esac
b=${1##*/}
if case "$b" in ${UAK_TEST_MKDIR_RACE:-*}) true;; *) false;; esac; then
  [ -z "${UAK_TEST_MKDIR_LOG:-}" ] || printf '%s %s\\n' "$PPID" "$1" >> "$UAK_TEST_MKDIR_LOG"
else
  exec "@REAL@" "$@"
fi
if [ -e "$1" ]; then printf "mkdir: cannot create directory '%s': File exists\\n" "$1" >&2; exit 1; fi
if [ -n "${UAK_TEST_MKDIR_BARRIER:-}" ]; then
  printf '%s %s\\n' "$$" "$1" >> "$UAK_TEST_MKDIR_BARRIER"; j=0
  while :; do
    n=0; while IFS= read -r x; do n=$((n + 1)); done < "$UAK_TEST_MKDIR_BARRIER"
    [ "$n" -lt 2 ] && [ "$j" -lt 400 ] || break
    j=$((j + 1)); sleep 0.05 2>/dev/null || sleep 1
  done
fi
"@REAL@" "$1" 2>/dev/null || [ -d "$1" ]
"""

# A stand-in mv: the scan's last step (its total renamed over uak-budget/ID) writes "SCAN-PID SHIM-PID" to
# UAK_TEST_SCANS and waits for UAK_TEST_GO (60 s at most), so the scan holds its lock until the test lets it end.
MV = """#!/bin/sh
last=; for a in "$@"; do last=$a; done
case "$last" in */uak-budget/HACK-001)
  printf '%s %s\\n' "$PPID" "$$" >> "$UAK_TEST_SCANS"; j=0
  while [ ! -e "$UAK_TEST_GO" ] && [ "$j" -lt 1200 ]; do j=$((j + 1)); sleep 0.05 2>/dev/null || sleep 1; done;;
esac
exec "@REAL@" "$@"
"""

CALLER = r'''u() { cygpath -u "$1" 2>/dev/null || printf '%s' "$1"; }
PATH="$(u "$SHIM"):$PATH"
exec bash "$(u "$1")" --budget-check HACK-001 --local
'''

# N bb_flush_job of one hook process at once (a subshell keeps $$: one folder name), the hook's text of the function
# sourced, its helpers stubbed. The stand-in bb writes "PPID TMPDIR" to used, waits until all N wrote, then, when
# TMPDIR is the folder, writes the number of mine.* files there (its own included) to seen.PID.
FLUSH = r'''set -u
u() { cygpath -u "$1" 2>/dev/null || printf '%s' "$1"; }
PATH="$(u "$SHIM"):$PATH"
d=$(u "$1") n=$2 NOW=$3
TMPDIR=$d/fallback; export TMPDIR
cd "$d/top" || exit 9
. "$d/bb_flush_job.sh" || exit 9
common_dir() { COMMON=$d/common; }
bb_leftover() { :; }
bb_sweep() { :; }
k=0
while [ "$k" -lt "$n" ]; do ( bb_flush_job ) & k=$((k + 1)); done
wait
'''

BB = r'''#!/usr/bin/env bash
d=$UAK_TEST_D
printf '%s %s\n' "$PPID" "$TMPDIR" >> "$d/used"
j=0
while [ "$j" -lt 1200 ]; do
  c=0; while IFS= read -r x; do c=$((c + 1)); done < "$d/used"
  [ "$c" -lt "$UAK_TEST_N" ] || break
  j=$((j + 1)); sleep 0.05 2>/dev/null || sleep 1
done
case "$TMPDIR" in */uak-bb-tmp.*)
  : > "$TMPDIR/mine.$$"
  c=0; for f in "$TMPDIR"/mine.*; do [ -e "$f" ] && c=$((c + 1)); done
  o=; { IFS= read -r o < "$TMPDIR/owner"; } 2>/dev/null
  printf '%s %s %s\n' "$PPID" "$c" "$o" > "$d/seen.$$";;
esac
'''


def env_of(r, extra=None):
    e = {k: v for k, v in r.env.items() if not k.startswith("UAK_TEST_") and k not in (
        "GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "UAK_LOCK_MINE", "UAK_TOKENS_SYNC", "UAK_LG_OWED", "SHIM")}
    e.update({k: str(v) for k, v in (extra or {}).items()})
    return e


def lines(f):
    try:
        return [x for x in Path(f).read_text(encoding="utf-8", errors="replace").splitlines() if x.strip()]
    except OSError:
        return []


def executable(p, text):
    p.write_bytes(text.encode("utf-8"))
    p.chmod(p.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def shims(r, where, with_mv):
    """The stand-in mkdir (and mv), checked: bash runs them first on PATH, mkdir refuses a path that exists."""
    d = where / "standin"
    d.mkdir(parents=True)
    out = subprocess.run([r.bash, "-c", "command -v mkdir; command -v mv"], env=env_of(r), capture_output=True,
                         text=True, timeout=60).stdout.split()
    expect(len(out) == 2 and all(x.startswith("/") for x in out), "the real mkdir and mv are found: %r" % out)
    executable(d / "mkdir", STANDIN.replace("@REAL@", out[0]))
    if with_mv:
        executable(d / "mv", MV.replace("@REAL@", out[1]))
    probe = where / "probe"
    got = subprocess.run([r.bash, "-c", 'PATH="$(cygpath -u "$SHIM" 2>/dev/null || printf "%s" "$SHIM"):$PATH"; '
                                        'command -v mkdir; mkdir "$1" && echo made; mkdir "$1" || echo refused; '
                                        'mkdir -p "$1/a/b" && echo deep', "x", probe.as_posix()],
                         env=env_of(r, {"SHIM": d.as_posix()}), capture_output=True, text=True, timeout=60).stdout.split("\n")
    expect(got[:1] and got[0].endswith("standin/mkdir"), "bash runs the stand-in first on PATH: %r" % got)
    expect(got[1:4] == ["made", "refused", "deep"], "the stand-in makes, refuses, passes -p on: %r" % got)
    return d


def alive(r, pids):
    """The PIDs of pids still alive, asked of bash (Git Bash's PIDs are not Windows'): kill -0."""
    pids = sorted(set(p for p in pids if p.isdigit()))
    if not pids:
        return set()
    out = subprocess.run([r.bash, "-c", 'for p; do kill -0 "$p" 2>/dev/null && echo "$p"; done', "x"] + pids,
                         capture_output=True, text=True, timeout=60).stdout.split()
    return set(out)


def until(what, seconds, step=0.2):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if what():
            return True
        time.sleep(step)
    return bool(what())


def kill9(r, pids):
    subprocess.run([r.bash, "-c", 'for p; do kill -9 "$p" 2>/dev/null; done; :', "x"] + list(pids), timeout=60)


class Budget:
    """A Git repo with Token-Budget 1k, no transcripts; the package's tokens run in it."""

    def __init__(self, r, name):
        self.r = r
        self.base = r.scratch / name
        self.repo = self.base / "repo"
        (self.repo / ".uak").mkdir(parents=True)
        subprocess.run([r.git, "init", "-q", str(self.repo)], env=env_of(r), check=True, timeout=60)
        (self.repo / ".uak/PROJECT.md").write_bytes(b"# P\n\nToken-Budget: 1k\n")
        (self.base / "claude").mkdir()
        self.shim = shims(r, self.base, True)
        self.caller = self.base / "caller.sh"
        self.caller.write_bytes(CALLER.encode("utf-8"))
        self.budget = self.repo / ".git" / "uak-budget"
        self.cache, self.lock = self.budget / "HACK-001", self.budget / "HACK-001.lock"
        self.pids = set()

    def env(self, rnd, barrier=True):
        x = {"SHIM": self.shim.as_posix(), "CLAUDE_CONFIG_DIR": (self.base / "claude").as_posix(),
             "CODEX_HOME": (self.base / "nocodex").as_posix(), "UAK_TEST_MKDIR_RACE": "HACK-001.lock",
             "UAK_TEST_MKDIR_LOG": (self.base / ("mk.%s" % rnd)).as_posix(),
             "UAK_TEST_SCANS": (self.base / ("scans.%s" % rnd)).as_posix(),
             "UAK_TEST_GO": (self.base / ("go.%s" % rnd)).as_posix()}
        if barrier:
            x["UAK_TEST_MKDIR_BARRIER"] = (self.base / ("bar.%s" % rnd)).as_posix()
        return env_of(self.r, x)

    def start(self, rnd, barrier=True):
        tokens = (self.r.package / ".uak/bin/tokens").as_posix()
        return subprocess.Popen([self.r.bash, str(self.caller), tokens], cwd=str(self.repo), env=self.env(rnd, barrier),
                                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    def takers(self, rnd):
        return set(x.split(" ", 1)[0] for x in lines(self.base / ("mk.%s" % rnd)))

    def scans(self, rnd):
        rows = [x.split() for x in lines(self.base / ("scans.%s" % rnd))]
        return [x[0] for x in rows if len(x) == 2], [x[1] for x in rows if len(x) == 2]

    def known(self, rnd):
        s, m = self.scans(rnd)
        self.pids |= self.takers(rnd) | set(s) | set(m)
        return self.pids

    def go(self, rnd):
        (self.base / ("go.%s" % rnd)).write_bytes(b"")

    def settle(self, rnd, seconds=60):
        """No process of this case left: every caller's background taker, scan and stand-in mv has ended."""
        self.go(rnd)
        ok = until(lambda: not alive(self.r, self.known(rnd)), seconds)
        expect(ok, "processes still alive after %d s: %s" % (seconds, sorted(alive(self.r, self.known(rnd)))))


def wait_callers(procs):
    out = []
    for p in procs:
        try:
            o, e = p.communicate(timeout=120)
        except subprocess.TimeoutExpired:
            p.kill()
            o, e = p.communicate()
        out.append((p.returncode, o.decode("utf-8", "replace"), e.decode("utf-8", "replace")))
    return out


def one_background_scan_under_a_non_exclusive_mkdir(r):
    b = Budget(r, "scan-race")
    n, rounds, notes = 10, 5, []
    try:
        for rnd in range(rounds):
            if b.cache.exists():
                b.cache.unlink()
            res = wait_callers([b.start(rnd) for _ in range(n)])
            for code, out, err in res:
                # A caller prints nothing and exits 0, whatever happens to the scan (as before).
                expect(code == 0 and not out.strip() and not err.strip(), "round %d: a caller said %r %r %r" % (rnd, code, out, err))
            # Every caller's taker has looked at the lock, and every one still alive waits as a scan in the stand-in mv.
            def ready():
                t = b.takers(rnd)
                s, _ = b.scans(rnd)
                return len(t) >= n and s and alive(r, t | set(s)) <= set(s)
            # Twice, a second apart, with the same scans: a scan that is not its taker's process (the code before
            # UAK-293) is not in the takers' list and may reach its last step later.
            ok = until(ready, 90)
            first = b.scans(rnd)[0]
            time.sleep(1)
            ok = ok and until(ready, 30) and b.scans(rnd)[0] == first
            s, _ = b.scans(rnd)
            expect(ok, "round %d: the callers never settled: takers %d, alive %s, scans %s" % (
                rnd, len(b.takers(rnd)), sorted(alive(r, b.takers(rnd) | set(s))), s))
            forced = len(lines(b.base / ("bar.%d" % rnd)))
            expect(forced >= 2, "round %d: the stand-in let two callers past its check of the lock: %d" % (rnd, forced))
            expect(len(set(s)) == 1, "round %d: %d scans started (%s), expected exactly one" % (rnd, len(set(s)), s))
            b.go(rnd)
            expect(until(lambda: b.cache.is_file() and not b.lock.exists(), 60),
                   "round %d: the scan wrote no total or left its lock: cache %s, lock %s" % (
                       rnd, b.cache.exists(), sorted(x.name for x in b.lock.iterdir()) if b.lock.is_dir() else None))
            s, _ = b.scans(rnd)
            expect(len(set(s)) == 1, "round %d: %d scans in all (%s), expected exactly one" % (rnd, len(set(s)), s))
            got = b.cache.read_bytes().decode("utf-8").split()
            expect(len(got) == 3 and got[1] == "1000" and got[2] == "0", "round %d: the total: %r" % (rnd, got))
            b.settle(rnd)
            notes.append(str(forced))
        return "%d rounds of %d callers, one scan each (callers past the check: %s)" % (rounds, n, ",".join(notes))
    finally:
        for rnd in range(rounds):
            b.go(rnd)
        until(lambda: not alive(r, b.pids), 60)


def a_killed_scan_is_replaced_at_once(r):
    b = Budget(r, "scan-killed")
    try:
        wait_callers([b.start("a", barrier=False)])
        expect(until(lambda: b.scans("a")[0], 60), "the first scan never reached its last step")
        s, m = b.scans("a")
        b.known("a")
        kill9(r, s + m)   # the scan and its stand-in mv: killed mid-work, no trap runs
        expect(until(lambda: not alive(r, set(s + m)), 30), "the killed scan is still alive: %s" % s)
        expect(b.lock.is_dir(), "the killed scan left its lock (what is tested): %s" % b.lock.exists())
        wait_callers([b.start("b", barrier=False)])
        started = until(lambda: b.scans("b")[0], 30)
        expect(started, "after a scan was killed holding the lock, the next call started no scan within 30 s "
                        "(lock: %s)" % (sorted(x.name for x in b.lock.iterdir()) if b.lock.is_dir() else None))
        b.go("b")
        expect(until(lambda: b.cache.is_file() and not b.lock.exists(), 60),
               "the new scan wrote no total or left a lock: cache %s, lock %s" % (b.cache.exists(), b.lock.exists()))
        b.settle("b")
        return "the next call scanned at once"
    finally:
        b.go("a")
        b.go("b")
        until(lambda: not alive(r, b.pids), 60)


def hook_function(r, name):
    text = (r.package / ".uak/bin/hook").read_text(encoding="utf-8")
    m = re.search(r"^%s\(\) \{.*?^\}$" % name, text, re.S | re.M)
    expect(m, "the hook defines %s" % name)
    return m.group(0)


def one_flush_folder_under_a_non_exclusive_mkdir(r):
    base = r.scratch / "flush-race"
    base.mkdir()
    shim = shims(r, base, False)
    n, rounds, notes = 10, 5, []
    for rnd in range(rounds):
        d = base / ("r%d" % rnd)
        (d / "top/.uak/bin/lib").mkdir(parents=True)
        (d / "common").mkdir()
        (d / "fallback").mkdir()
        shutil.copyfile(str(r.package / ".uak/bin/lib/lock.sh"), str(d / "top/.uak/bin/lib/lock.sh"))
        executable(d / "top/.uak/bin/bb", BB)
        (d / "bb_flush_job.sh").write_bytes((hook_function(r, "bb_flush_job") + "\n").encode("utf-8"))
        (d / "flush.sh").write_bytes(FLUSH.encode("utf-8"))
        (d / "used").write_bytes(b"")
        now = 1000000 + rnd
        env = env_of(r, {"SHIM": shim.as_posix(), "UAK_TEST_MKDIR_RACE": "uak-bb-tmp.*", "UAK_TEST_D": d.as_posix(),
                         "UAK_TEST_N": n, "UAK_TEST_MKDIR_BARRIER": (d / "bar").as_posix()})
        p = subprocess.run([r.bash, str(d / "flush.sh"), d.as_posix(), str(n), str(now)], env=env, capture_output=True,
                           timeout=180)
        expect(p.returncode == 0, "round %d: the harness: %r %r" % (rnd, p.returncode, p.stderr[-500:]))
        used = [x.split(" ", 1) for x in lines(d / "used")]
        expect(len(used) == n, "round %d: %d of %d flushes ran: %r" % (rnd, len(used), n, used))
        forced = len(lines(d / "bar"))
        expect(forced >= 2, "round %d: the stand-in let two jobs past its check of the folder: %d" % (rnd, forced))
        inside = [x for x in used if "/uak-bb-tmp." in x[1]]
        expect(len(inside) == 1, "round %d: %d jobs flushed in the folder (expected exactly one): %r" % (rnd, len(inside), used))
        expect(inside[0][1].endswith("/common/uak-bb-tmp.%d.%s" % (now, inside[0][1].rsplit(".", 1)[1])),
               "round %d: the folder is uak-bb-tmp.NOW.PID: %s" % (rnd, inside[0][1]))
        others = [x for x in used if x not in inside]
        expect(all(x[1].endswith("/fallback") for x in others), "round %d: the others flush in TMPDIR: %r" % (rnd, others))
        seen = [lines(f)[0].split() for f in d.glob("seen.*") if lines(f)]
        expect(len(seen) == 1 and seen[0][1] == "1", "round %d: the folder held one job's files: %r" % (rnd, seen))
        expect(seen[0][2] == seen[0][0] == inside[0][0], "round %d: the folder's owner is the job that flushes in it: %r %r"
               % (rnd, seen, inside))
        left = list((d / "common").glob("uak-bb-tmp.*"))
        expect(not left, "round %d: the folder is left: %r" % (rnd, left))
        notes.append(str(forced))
    return "%d rounds of %d jobs, one folder owner each (jobs past the check: %s)" % (rounds, n, ",".join(notes))


def load_lint():
    p = REPO / "scripts" / "kit_lint.py"
    if not p.is_file():
        return None
    spec = importlib.util.spec_from_file_location("kit_lint_under_test", str(p))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def mkdir_findings(lint, bin_dir):
    expect(hasattr(lint, "check_mkdir_lock") and hasattr(lint, "MKDIR_ALLOWED"),
           "scripts/kit_lint.py has check_mkdir_lock and MKDIR_ALLOWED")
    found = []
    lint.check_mkdir_lock(found, bin_dir)
    return found


def copy_bin(r, name):
    dst = r.scratch / name / "kit/.uak/bin"
    shutil.copytree(str(r.package / ".uak/bin"), str(dst), ignore=shutil.ignore_patterns("__pycache__"))
    return dst


# Planted lines: (text, flagged?). Each is one line of lib/planted.sh, numbered from 2 (line 1 is the comment).
PLANTED = [
    ('if mkdir "$x/lock" 2>/dev/null; then :; fi', True),
    ('mkdir "$x/lock" || exit 0', True),
    ('until mkdir "$l" 2>/dev/null; do sleep 1; done', True),
    ('while ! mkdir "$l"; do sleep 1; done', True),
    ('ok=$(mkdir "$d" && echo yes)', True),
    ('{ mkdir "$d"; } 2>/dev/null', True),
    ('command mkdir "$d"', True),
    ('LC_ALL=C mkdir "$d"', True),
    ('mkdir -m 700 "$d"', True),
    ('mkdir \\', True),
    ('  "$d"', False),
    ('[ -d "$d" ] || mkdir "$d"', True),
    ('mkdir "$a" && mkdir -p "$b"', True),
    ('mkdir "$x/lock"  # kit-lint: ok (a marker excuses nothing here)', True),
    ('mkdir -p "$d"', False),
    ('mkdir -pm 700 "$d"', False),
    ('mkdir -m 700 -p "$d"', False),
    ('mkdir --parents "$d"', False),
    ('mkdir -p "$a" "$b" 2>/dev/null || return 0', False),
    ('# mkdir "$x/lock" in a comment', False),
    ('printf \'%s\\n\' "mkdir: not a command"', False),
    ("echo 'then mkdir x'", False),
    ('{ CACHE_WHY=mkdir; return 1; }', False),
    ('mkdir_lock() { :; }', False),
    ('x=$(uak_dir_new "$d") || mkdirs=0', False),
    ('rm -rf "$d"  # then mkdir again', False),
]


def the_lint_refuses_a_new_mkdir_claim(r):
    lint = load_lint()
    if lint is None:
        return "skipped (no kit source repository: scripts/ is not shipped)"
    expect(hasattr(lint, "MKDIR_ALLOWED"), "scripts/kit_lint.py has MKDIR_ALLOWED")
    for entry in lint.MKDIR_ALLOWED:
        expect(len(entry) == 3 and entry[0].startswith("kit/.uak/bin/") and entry[1].strip() and len(entry[2].strip()) >= 20,
               "an entry of MKDIR_ALLOWED is (path, line text, a reason): %r" % (entry,))
        expect("lock.sh" not in entry[0], "lib/lock.sh is exempt as a whole, not listed: %r" % (entry,))
    # A new mkdir "$x/lock" in a copy of a library: one finding, file and line.
    b = copy_bin(r, "lint-cache")
    expect(not mkdir_findings(lint, b), "the copy of the package's bin is clean: %r" % mkdir_findings(lint, b))
    cache = b / "lib/cache.sh"
    text = cache.read_bytes().decode("utf-8").split("\n")
    at = next(i for i, x in enumerate(text) if x.startswith("rc_lock() {"))
    text.insert(at + 1, '  mkdir "$x/lock" 2>/dev/null || return 1')
    cache.write_bytes("\n".join(text).encode("utf-8"))
    found = mkdir_findings(lint, b)
    expect(len(found) == 1 and found[0].startswith("kit/.uak/bin/lib/cache.sh:%d " % (at + 2)) and "mkdir" in found[0],
           "a new mkdir lock in lib/cache.sh is one finding at line %d: %r" % (at + 2, found))
    # The same line in lib/lock.sh: the library is the one place a mkdir claim belongs.
    lock = b / "lib/lock.sh"
    lock.write_bytes(lock.read_bytes() + b'x() { mkdir "$x/lock" || return 1; }\n')
    expect(mkdir_findings(lint, b) == found, "lib/lock.sh is exempt: %r" % mkdir_findings(lint, b))
    # Planted lines (CRLF in a second file): exactly the flagged ones, with their numbers.
    want = [i + 2 for i, (_, bad) in enumerate(PLANTED) if bad]
    body = "# planted\n" + "\n".join(t for t, _ in PLANTED) + "\n"
    (b / "lib/planted.sh").write_bytes(body.encode("utf-8"))
    (b / "lib/crlf.sh").write_bytes(body.replace("\n", "\r\n").encode("utf-8"))
    (b / "planted-cmd").write_bytes(("#!/usr/bin/env bash\n" + "\n".join(t for t, _ in PLANTED) + "\n").encode("utf-8"))
    (b / "planted.py").write_bytes(b'import os\nos.system("mkdir x")\n')   # not a shell file: the plan names shell files
    found = mkdir_findings(lint, b)
    for name, shift in (("lib/planted.sh", 0), ("lib/crlf.sh", 0), ("planted-cmd", 0)):
        got = sorted(int(m.group(1)) for m in (re.match(r"kit/\.uak/bin/%s:(\d+) " % re.escape(name), f) for f in found) if m)
        expect(got == [w + shift for w in want], "%s: flagged lines %r, expected %r (%r)" % (
            name, got, want, [PLANTED[g - 2][0] for g in sorted(set(got) ^ set(want)) if 0 <= g - 2 < len(PLANTED)]))
    expect(not [f for f in found if "planted.py" in f], "a Python file is not read: %r" % found)
    # An entry that matches no line any more fails (the allow-list cannot keep a stale excuse).
    b2 = copy_bin(r, "lint-stale")
    path, line, _ = lint.MKDIR_ALLOWED[0]
    f = b2 / path[len("kit/.uak/bin/"):]
    f.write_bytes(b"\n".join(x for x in f.read_bytes().split(b"\n") if x.strip() != line.encode("utf-8")))
    found = mkdir_findings(lint, b2)
    expect(len(found) == 1 and path in found[0] and "MKDIR_ALLOWED" in found[0],
           "an entry of MKDIR_ALLOWED that matches nothing is one finding: %r" % found)
    # An allowed line moved to another file is not allowed there.
    other = b2 / "lib/cache.sh"
    other.write_bytes(other.read_bytes() + ("x() {\n  %s\n}\n" % line).encode("utf-8"))
    found = mkdir_findings(lint, b2)
    expect(any(x.startswith("kit/.uak/bin/lib/cache.sh:") for x in found), "an allowed line is allowed in its file only: %r" % found)
    return "%d planted claims flagged in 3 files, %d plain lines not; lock.sh exempt; stale entry flagged" % (
        len(want), len(PLANTED) - len(want))


def the_lint_passes_on_the_tree(r):
    lint = load_lint()
    if lint is None:
        return "skipped (no kit source repository: scripts/ is not shipped)"
    found = mkdir_findings(lint, r.package / ".uak/bin")
    expect(not found, "kit_lint's mkdir check on %s: %r" % (r.package / ".uak/bin", found))
    src = (REPO / "scripts/kit_lint.py").read_text(encoding="utf-8")
    m = re.search(r"^def main\(\):.*?(?=^\S)", src + "\nEND", re.S | re.M)
    expect(m and "check_mkdir_lock(findings)" in m.group(0), "main runs check_mkdir_lock")
    expect(m and "mkdir-claim" in m.group(0), "--list names the rule")
    return "no finding in %d entries' files; %d allowed lines" % (len(set(e[0] for e in lint.MKDIR_ALLOWED)), len(lint.MKDIR_ALLOWED))


TESTS = [one_background_scan_under_a_non_exclusive_mkdir, a_killed_scan_is_replaced_at_once,
         one_flush_folder_under_a_non_exclusive_mkdir, the_lint_refuses_a_new_mkdir_claim, the_lint_passes_on_the_tree]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    results = []
    with tempfile.TemporaryDirectory(prefix="uak-mkc-") as tmp:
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
    print("MKDIR_CLAIMS_RESULT %s passed=%d failed=%d" % ("PASS" if passed == len(results) else "FAIL", passed, len(results) - passed))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
