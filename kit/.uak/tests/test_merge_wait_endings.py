#!/usr/bin/env python3
"""UAK-399: the real merge wait loop with a fixed clock and scripted gate answers."""
import argparse
import subprocess
import tempfile
from pathlib import Path

from test_hack import expect, resolve_binary

# Only the read of the base policy and the individual merge rounds are simulated.
# The clock moves only by STEP seconds per round, so the count of rounds is observable without a real 3 h wait.
WAIT = r"""
. "$1/config.sh" && . "$1/review-merge.sh" || exit 91
ID=HACK-001 BASE=main REMOTE_URL=fixture UAK_MERGE_WAIT_EVERY=5400
TMP_BASE=$PWD UAK_BIN=$PWD
TXROOT=$(mktemp -d "$TMP_BASE/hack.XXXXXX") || exit 92
say() { printf '%s\n' "$*"; }
date() { echo $((1000000 + $(wc -l < rounds) * STEP)); }
sleep() { echo "$1" >> sleeps; }
git() {
  case " $* " in
    *" show FETCH_HEAD:.uak/PROJECT.md "*) cat policy;;
    *" init "*|*" fetch "*) return 0;;
    *) return 93;;
  esac
}
STEP=$2
merge_wait_run
"""
ROUND = r"""
[ "$*" = "merge HACK-001" ] || exit 94
echo round >> rounds
n=$(wc -l < rounds)
answer=$(sed -n "$((n))p" answers)
[ -n "$answer" ] || exit 95
echo "$answer"
case "$answer" in "OK merge "*) exit 0;; *) exit 3;; esac
"""
BUSY = "MERGE_BUSY HACK-001 | another merge holds the lock"
OK = "OK merge HACK-001 | INTEGRATED"
TRAIN = "MERGE_WAIT HACK-001 | TRAIN: the forge tests the candidate"


def wait(package, answers, code, rounds, policy=True, engine="ci", step=0):
    with tempfile.TemporaryDirectory(prefix="uak-wait-end-") as tmp:
        root = Path(tmp)
        if policy:
            (root / "policy").write_text("Merge-Engine: " + engine + "\nMerge-Train-Wait-Seconds: 5400\n", encoding="utf-8")
        for name, data in (("uak", ROUND), ("answers", "\n".join(answers) + "\n"), ("sleeps", ""), ("rounds", "")):
            (root / name).write_bytes(data.encode("utf-8"))
        proc = subprocess.run([resolve_binary("bash"), "-c", WAIT, "wait", (package / ".uak/bin/lib").as_posix(), str(step)],
                              cwd=tmp, text=True, capture_output=True, timeout=30)
        expect(proc.returncode == code, "expected exit %d, got %d: %s%s" %
               (code, proc.returncode, proc.stdout, proc.stderr))
        expect((root / "rounds").read_text().splitlines() == ["round"] * rounds, "wrong round count: " + proc.stdout)
        expect((root / "sleeps").read_text().splitlines() == ["5400"] * (rounds - 1), "wrong waits: " + proc.stdout)
        return proc.stdout.splitlines()


def a_busy_lock_is_waited_through(package):
    for line in (BUSY, "MERGE_BUSY HACK-001 | HACK-002 is merging"):
        expect(wait(package, [line, OK], 0, 2) == [line, OK], "the lock and final answer must both be shown")
    lines = wait(package, [BUSY] * 3, 3, 3)
    expect("5400 s" in lines[-1] and "at most 3 rounds" in lines[-1], "configured bound: %r" % lines)


def merge_human_ends_the_wait(package):
    line = "MERGE_HUMAN HACK-001 | decision needed"
    expect(wait(package, [line, OK], 3, 1) == [line], "a human decision must end the wait")


def merge_returned_ends_the_wait(package):
    line = "MERGE_RETURNED HACK-001 | sent back to its owner"
    expect(wait(package, [line, OK], 3, 1) == [line], "a return must end the wait")


def an_unreadable_policy_uses_the_default_bound(package):
    lines = wait(package, [BUSY] * 4, 3, 4, policy=False)
    expect("10800 s" in lines[-1] and "at most 4 rounds" in lines[-1], "default bound: %r" % lines)


def the_human_note_is_only_for_a_wait_of_one_round(package):
    lines = wait(package, [OK], 0, 1, engine="human")
    expect(lines[0] == OK and len(lines) == 2 and "nothing to wait for" in lines[1], "one round: %r" % lines)
    lines = wait(package, [BUSY, OK], 0, 2, engine="human")
    expect(lines == [BUSY, OK], "a landing in round 2 had something to wait for: %r" % lines)


def a_wait_names_what_it_waits_for(package):
    for answer, engine, name, other in ((BUSY, "human", "merge lock", "forge"), (BUSY, "ci", "merge lock", "forge"),
                                        (TRAIN, "ci", "the forge", "lock")):
        lines = wait(package, [answer] * 3, 3, 3, engine=engine, step=400)
        said = [line for line in lines if line != answer]
        expect(len(said) == 2 and "still waiting for " in said[0] and "--wait stopped after 3 round(s)" in said[1],
               "one progress line and the end: %r" % lines)
        expect(all(name in line and other not in line for line in said), "the wait was on %s: %r" % (name, said))


TESTS = [a_busy_lock_is_waited_through,
         the_human_note_is_only_for_a_wait_of_one_round,
         a_wait_names_what_it_waits_for,
         merge_human_ends_the_wait,
         merge_returned_ends_the_wait,
         an_unreadable_policy_uses_the_default_bound]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", choices=[test.__name__ for test in TESTS])
    args = parser.parse_args()
    failed = 0
    for test in TESTS:
        if args.case and args.case != test.__name__:
            continue
        try:
            test(args.package.resolve())
            print("PASS " + test.__name__)
        except Exception as exc:  # noqa: BLE001
            print("FAIL %s (%s: %s)" % (test.__name__, type(exc).__name__, str(exc)[:1500]))
            failed += 1
    print("MERGE_WAIT_ENDINGS_RESULT %s failed=%d" % ("FAIL" if failed else "PASS", failed))
    return int(bool(failed))


if __name__ == "__main__":
    raise SystemExit(main())
