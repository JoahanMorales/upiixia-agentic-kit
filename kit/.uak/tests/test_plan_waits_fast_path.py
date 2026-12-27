#!/usr/bin/env python3
"""UAK-398: the awk program plan_waits_readback cuts out of overlaps() (backlog.sh) held region_overlap alone, without
ent, ename and ekey, which it calls: mawk stops with "function ent never defined", so one `overlaps` per pair of regions
answered every time (a program per pair, and tens of milliseconds each on Git Bash). The speed fix must change no answer:
every case compares the one-awk path with the per-pair path, byte for byte. The bound is a count of programs started
(PATH shims that tick a file), never seconds. Real Git, a local bare remote."""
import argparse
import os
import sys
import tempfile
from pathlib import Path

from test_hack import Runner, expect, resolve_binary
from test_coordination import config, hack
from test_lint_large_backlog import shims
from test_plan_check import OV_TABLE, RULE_UNREADABLE, TWO_FUNCS, add_base, patch_overlaps, plan_file, timed

# The function alone, on rt.ov in $2; `overlaps` (the per-pair way) is counted. $3 = "slow": UAK_BIN holds no
# backlog.sh, so the rule cannot be read and the per-pair way answers, with the real `overlaps`.
READBACK = r'''kit=$1 d=$2 way=$3
. "$kit/.uak/bin/lib/backlog.sh"; . "$kit/.uak/bin/lib/plan.sh"
eval "real_$(declare -f overlaps)"
overlaps() { printf . >> "$d/per-pair"; real_overlaps "$@"; }
UAK_BIN=$kit/.uak/bin
[ "$way" != slow ] || UAK_BIN=$d
plan_waits_readback "$d"
'''

# Git Bash starts a program in tens of milliseconds: with every row this file took 363-473 s there. The rows that only
# repeat plans stay on Linux and macOS (every assertion still runs there): the plan's answers are the same Python and the
# same awk rule on every system. What can differ on Windows stays: Git Bash's awk must find, cut and parse the rule (the
# table of pairs), one small plan read both ways, and the count of programs on a smaller plan.
WINDOWS = os.name == "nt" or sys.platform in ("msys", "cygwin")

PAIRS = [(x, y) for x, y, _, _ in OV_TABLE] + [(y, x) for x, y, _, _ in OV_TABLE] + [
    # keys of a list (ent, ename, ekey): the three functions the program lacked
    (("l.py", "ITEMS:item:a"), ("l.py", "ITEMS:item:a")), (("l.py", "ITEMS:item:a"), ("l.py", "ITEMS:item:b")),
    (("l.py", "ITEMS:new:item:a"), ("l.py", "ITEMS:item:a")), (("l.py", "ITEMS:item:a"), ("l.py", "OTHER:item:a")),
    (("l.py", "ITEMS:item:a"), ("l.py", "ITEMS")), (("l.py", "ITEMS"), ("l.py", "ITEMS:item:a")),
    (("l.py", "ITEMS:item:a"), ("l.py", "")), (("l.py", "new:item:a"), ("l.py", "new:item:b")),
    (("a\\t.py", "q"), ("a\\t.py", "q")), (("my dir/a b.py", "f g"), ("my dir/a b.py", "f g")),
]


def readback(r, name, way):
    """(rt.ova as bytes, how many times `overlaps` was called, stderr) for the table of pairs."""
    d = r.scratch / name
    d.mkdir()
    rows = ["%d\t%s\t%s\t%s\t%s" % (i, x[0], x[1], y[0], y[1]) for i, (x, y) in enumerate(PAIRS, 1)]
    (d / "rt.ov").write_text("".join(x + "\n" for x in rows), encoding="utf-8", newline="\n")
    out = r.run([r.bash, "-c", READBACK, "bash", r.package.as_posix(), d.as_posix(), way], allowed=None)
    expect(out.returncode == 0, "the read-back ran: rc %d %s" % (out.returncode, out.stderr[-800:]))
    calls = (d / "per-pair").stat().st_size if (d / "per-pair").exists() else 0
    return (d / "rt.ova").read_bytes(), calls, out.stderr


def the_fast_path_parses_with_this_awk(r):
    got, calls, err = readback(r, "parses", "fast")
    expect(calls == 0, "assertion failed: the one-awk program did not answer, `overlaps` was called %d times for %d pairs "
           "(does the program hold every function region_overlap calls?) %s" % (calls, len(PAIRS), err[-600:]))
    lines = got.decode("utf-8").split()
    expect(len(lines) == 2 * len(PAIRS) and set(lines[1::2]) == {"0", "1"}, "one answer, 0 or 1, per pair: %r" % got[:300])
    return "%d pairs, no call of overlaps" % len(PAIRS)


def the_fast_path_answers_as_the_fallback(r):
    fast, fast_calls, _ = readback(r, "fast", "fast")
    slow, slow_calls, _ = readback(r, "slow", "slow")
    expect(slow_calls == len(PAIRS), "the other side is the per-pair way: %d calls" % slow_calls)
    expect(fast_calls == 0, "assertion failed: the fast side asked pair by pair (%d calls): nothing is compared" % fast_calls)
    expect(fast == slow, "assertion failed: the answers differ: %s" % [
        (PAIRS[i], a, b) for i, (a, b) in enumerate(zip(fast.splitlines(), slow.splitlines())) if a != b][:5])
    return "%d pairs, the same bytes" % len(PAIRS)


def check(r, f, path, json_too=False, count=True):
    """(exit code, stdout, stderr, programs started) of `uak plan FILE --check`; count=False puts no shims on PATH (they
    start a second program for each one, minutes of them for the 300 tasks on Git Bash)."""
    mark = r.scratch / "programs-started"
    mark.write_bytes(b"")
    env = {"UAK_AGENT": "agent-1", "UAK_NOW": "1000000", "UAK_REMOTE": "origin", "UAK_HUMAN": "",
           "UAK_PLAN_JSON": "1" if json_too else "", "UAK_PLAN_AGENTS": "3", "UAK_COUNT": mark.as_posix()}
    on_path = 'd=$(cygpath -u "$1" 2>/dev/null) || d=$1; PATH="$d:$PATH"; export PATH; ' if count else ""
    out = r.run([r.bash, "-c", on_path + 'shift; exec bash .uak/bin/uak "$@"', "_", shims(r).as_posix() if count else "-",
                 "plan", path.as_posix(), "--check"], cwd=f.worktrees[0], env=env, allowed=None)
    return out.returncode, out.stdout, out.stderr, mark.stat().st_size


def funcs(n):
    return "".join("def f%02d():\n    return %d\n\n\n" % (i, i) for i in range(n))


def board(r, name):
    f = r.fixture(name, count=1)
    config(f, Plan_Channel="claims")
    add_base(r, f, {"w.py": funcs(30), "g0.py": funcs(5), "g1.py": funcs(5), "g2.py": funcs(5), "two.py": TWO_FUNCS})
    f.claim(0, "HACK-001")
    hack(f, 0, "release", "HACK-001", "--cancel", "not wanted")
    return f


def task(i, path, name, depends="None"):
    return timed("HACK-%03d" % i, path, hours="1 h", depends=depends, acceptance="`%s` changes" % name)


def plans():
    big = [task(1000 + i, "g%d.py" % (i // 5), "f%02d" % (i % 5)) if i < 15 else
           task(1000 + i, "src/m%03d.py" % i, "x", "HACK-%03d" % (999 + i) if i % 7 == 0 else "None") for i in range(300)]
    return [
        ("met", [task(10, "two.py", "q"), task(11, "two.py", "r", "HACK-010")]),
        ("unmet", [task(10, "w.py", "f00"), task(11, "w.py", "f01"), task(12, "w.py", "f00"), task(13, "w.py", "nothing"),
                   task(14, "w.py", "f02")]),
        ("cycle", [task(10, "w.py", "f00", "HACK-011"), task(11, "w.py", "f01", "HACK-010"), task(12, "w.py", "f02"),
                   task(13, "w.py", "f03")]),
        ("cancelled", [task(10, "two.py", "q", "HACK-001"), task(11, "two.py", "r")]),
        ("unknown", [task(10, "two.py", "q", "HACK-999"), task(11, "two.py", "r")]),
        ("300 tasks", big),
    ]


def the_plans_read_the_same_both_ways(r):
    f = board(r, "waits-both")
    backlog = f.worktrees[0] / ".uak" / "bin" / "lib" / "backlog.sh"
    original = backlog.read_bytes()
    paths = [(name, plan_file(f, *sections)) for name, sections in plans() if not WINDOWS or name == "unmet"]
    fast = {name: check(r, f, path, json_too=True, count=name != "300 tasks") for name, path in paths}
    patch_overlaps(backlog, RULE_UNREADABLE)  # the rule cannot be read out of backlog.sh: one `overlaps` per pair
    slow = {name: check(r, f, path, json_too=True, count=name != "300 tasks") for name, path in paths}
    backlog.write_bytes(original)
    for name, _ in paths:
        a, b = fast[name], slow[name]
        expect("PLAN_JSON " in a[1] or "HACK-999" in a[1] + a[2], "the waits were computed for %s: rc %d %s" % (name, a[0], (a[1] + a[2])[-800:]))
        expect(a[:3] == b[:3], "assertion failed: the plan %r reads otherwise: rc %d/%d\n%s\n---\n%s" % (
            name, a[0], b[0], (a[1] + a[2])[-900:], (b[1] + b[2])[-900:]))
        # two tasks already ordered leave nothing to ask the rule, so both sides start the same programs
        expect(name == "300 tasks" or (a[3] == b[3] if name == "met" else a[3] < b[3]),
               "assertion failed: the plan %r: the fast side started %d programs, the per-pair side %d" % (name, a[3], b[3]))
    expect("FIX HACK-011: in its Paths write `w.py#f01`" in fast["unmet"][1], "an entry is offered: %s" % fast["unmet"][1][-800:])
    expect(WINDOWS or "make a cycle" in fast["cycle"][1], "the cycle is said: %s" % fast.get("cycle", ("", ""))[1][-500:])
    return "%d plans, the same bytes; programs %s" % (len(paths), ", ".join("%s %d/%d" % (n, fast[n][3], slow[n][3]) for n, _ in paths if fast[n][3]))


def plan_check_starts_no_program_per_pair(r):
    f = board(r, "waits-count")
    n = 12 if WINDOWS else 30  # 12 tasks on one file are 78 questions, still well over the bound below
    apart = check(r, f, plan_file(f, *[task(100 + i, "src/m%02d.py" % i, "x") for i in range(n)]))
    shared = check(r, f, plan_file(f, *[task(100 + i, "w.py", "f%02d" % i) for i in range(n)]))
    expect(apart[0] == 0 and shared[0] == 0, "both plans pass: %s %s" % ((apart[1] + apart[2])[-500:], (shared[1] + shared[2])[-500:]))
    offered = sum(1 for l in shared[1].splitlines() if l.strip().startswith("FIX HACK-") and "in its Paths write `w.py#f" in l)
    expect(offered == n, "every task is offered its region, so every pair was asked: %d %s" % (offered, shared[1][-500:]))
    # 30 tasks on one file are 465 questions to the overlap rule; the same tasks apart ask none
    expect(shared[3] - apart[3] <= 40, "assertion failed: sharing one file starts %d programs more than not (%d against %d): "
           "a program per pair" % (shared[3] - apart[3], shared[3], apart[3]))
    return "programs %d shared, %d apart" % (shared[3], apart[3])


TESTS = [the_fast_path_parses_with_this_awk, the_fast_path_answers_as_the_fallback, the_plans_read_the_same_both_ways,
         plan_check_starts_no_program_per_pair]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    fails = 0
    with tempfile.TemporaryDirectory(prefix="uak-waits-fast-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        for test in TESTS:
            if args.case and test.__name__ not in args.case:
                continue
            try:
                print("PASS %s (%s)" % (test.__name__, test(runner)), flush=True)
            except Exception as exc:  # noqa: BLE001
                fails += 1
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:2500]), flush=True)
    print("PLAN_WAITS_FAST_RESULT %s failed=%d" % ("PASS" if not fails else "FAIL", fails))
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
