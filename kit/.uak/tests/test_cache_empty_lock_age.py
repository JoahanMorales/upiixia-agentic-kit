#!/usr/bin/env python3
"""UAK-429: the read cache waits for a young empty lock and takes a stale one.

The race tests cover ages 0 and 31. A zero-second limit can pass both.
Freeze the clock so that even the last look at a 29-second lock sees it at 29.
"""
import argparse
import os
import subprocess
import tempfile
from pathlib import Path

from test_hack import expect, resolve_binary

NOW = 1700000000

# Use the real cache.sh and lock.sh, including mkdir, stat and rmdir. Only time
# stands still: sleep records that the caller waited, and date sees a fixed epoch.
PROBE = r'''set -u
UAK_BIN=$1 RC_DIR=$PWD UAK_RC_SPINS=4
. "$UAK_BIN/lib/cache.sh" || exit 2
clock=$2 waited=no
date() { [ "$1" = +%s ] && printf '%s\n' "$clock" || command date "$@"; }
sleep() { waited=yes; }
if rc_lock; then
  rc_held || exit 3
  rc_unlock
  echo taken
else
  [ "$?" = 1 ] && [ "$waited" = yes ] || exit 4
  echo waited
fi
'''


def probe(package, age):
    with tempfile.TemporaryDirectory(prefix="uak-cache-age-") as tmp:
        lock = Path(tmp) / "lock"
        lock.mkdir()
        stamp = NOW - age
        os.utime(lock, (stamp, stamp))
        result = subprocess.run([resolve_binary("bash"), "-c", PROBE, "probe", (package / ".uak/bin").as_posix(), str(NOW)],
                                cwd=tmp, capture_output=True, text=True, timeout=30)
        expect(result.returncode == 0, "age %d s: probe exited %d: %s" % (age, result.returncode, result.stderr))
        answer = result.stdout.strip()
        if answer == "waited":
            expect(lock.is_dir() and not list(lock.iterdir()) and lock.stat().st_mtime == stamp,
                   "age %d s: waiting changed the empty lock" % age)
        elif answer == "taken":
            expect(not lock.exists(), "age %d s: the holder left its lock behind" % age)
        return answer


def an_empty_lock_under_30_s_is_waited_for(package):
    answers = {age: probe(package, age) for age in (15, 29)}
    expect(answers == {15: "waited", 29: "waited"}, "expected to wait at 15 and 29 s, got %r" % answers)
    return "waited at 15 and 29 s"


def an_empty_lock_over_30_s_is_taken(package):
    answer = probe(package, 31)
    expect(answer == "taken", "expected to take the lock at 31 s, got %s" % answer)
    return "taken and released at 31 s"


TESTS = [an_empty_lock_under_30_s_is_waited_for, an_empty_lock_over_30_s_is_taken]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append", choices=[test.__name__ for test in TESTS])
    args = parser.parse_args()
    failed = 0
    for test in TESTS:
        if args.case and test.__name__ not in args.case:
            continue
        try:
            print("PASS %s (%s)" % (test.__name__, test(args.package.resolve())))
        except Exception as exc:
            failed += 1
            print("FAIL %s (%s)" % (test.__name__, exc))
    print("CACHE_EMPTY_LOCK_AGE_RESULT %s failed=%d" % ("FAIL" if failed else "PASS", failed))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
