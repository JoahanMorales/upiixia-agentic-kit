#!/usr/bin/env python3
"""UAK-389: distinguish a zero offset read from zone data from a name date silently ignored."""
import argparse
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import time

from test_clock_zone import START, END, FREEZE_BEFORE, run_clock, utc
from test_hack import resolve_binary


DATA = "zone %s read through this computer's zone data"
PYTHON = "zone %s read through Python's zoneinfo: this computer's date has no zone data"
REFUSED = ("clock: the time zone '%s' cannot be resolved on this computer (no zoneinfo here, or no such zone): "
           "every time would be read as UTC and every epoch would be wrong by the zone's offset.")
EXCLUDED = ("posixrules", "localtime", "Factory", "posix/Africa/Abidjan", "right/Asia/Tokyo")

# Git Bash has no zone files and some dates ignore TZDIR. Supply the same observations on every OS:
# GMT all year, a nonzero offset, or a date that ignores a real file. The real date does the arithmetic.
PROBE = r'''
export TZDIR="$PWD/zones"
date() {
  local actual=${TZ:-}
  case "$actual" in
    Africa/Abidjan|Iceland|Absent/Zero) actual=GMT0;;
    Japan|posixrules|localtime|Factory|posix/*|right/*) actual=JST-9;;
    Test/Ignored) actual=UTC0;;
    Ignored) actual=Ignored0;;
  esac
  TZ=$actual command date "$@"
}
if [ "$1" = no-python ]; then
  python3() { return 1; }
  python() { return 1; }
fi
clock=$2; shift 2
. "$clock"
'''


def zone(tmp, name, offset, abbreviation):
    """Minimal TZif v1: one fixed offset and its abbreviation, no transitions."""
    path = tmp / "zones" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    label = abbreviation.encode("ascii") + b"\0"
    path.write_bytes(struct.pack(">4s16x6I", b"TZif", 0, 0, 0, 0, 1, len(label)) + struct.pack(">iBB", offset, 0, 0) + label)


def clock(root, tmp, name, schedule=False, python=False):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("UAK_", "GIT_", "TZ", "PYTHONTZPATH"))}
    env["PYTHONTZPATH"] = str(tmp / "zones")
    args = [START, END, name] if schedule else ["--check", name]
    return subprocess.run([resolve_binary("bash"), "-c", PROBE, "probe", "python" if python else "no-python",
                           (root / ".uak/bin/clock").as_posix(), *args], cwd=tmp, env=env, capture_output=True,
                          text=True, timeout=60)


def accepted(root, tmp, name, line, offset, python=False):
    check = clock(root, tmp, name, python=python)
    assert (check.returncode, check.stdout, check.stderr) == (0, line + "\n", ""), \
        "%s: expected %r, got %d %r %r" % (name, line, check.returncode, check.stdout, check.stderr)
    result = clock(root, tmp, name, schedule=True, python=python)
    assert result.returncode == 0 and result.stdout.startswith(line + "\n"), (name, result.stdout, result.stderr)
    assert "Freeze-Epoch: %d " % (utc(END) - offset - FREEZE_BEFORE) in result.stdout, (name, result.stdout)


def refused(result, name):
    assert result.returncode == 2 and not result.stdout, "%s: expected refusal, got %d %r" % (name, result.returncode, result.stdout)
    assert result.stderr.startswith(REFUSED % name + "\n") and result.stderr.endswith("Nothing was computed or written.\n"), result.stderr


def a_zone_at_utc_is_read_from_the_data(root, tmp):
    name = "Africa/Abidjan"
    zone(tmp, name, 0, "GMT")
    accepted(root, tmp, name, DATA % name, 0)
    # Check the actual host too when it has the zone and date displays its abbreviation.
    if os.name != "nt" and (Path("/usr/share/zoneinfo") / name).is_file():
        env = dict(os.environ, TZ=name, LC_ALL="C")
        env.pop("TZDIR", None)
        if subprocess.check_output(["date", "+%Z"], text=True, env=env, timeout=10).strip() == "GMT":
            result = run_clock(root, tmp, ["--check", name])
            assert result.returncode == 0 and result.stdout == DATA % name + "\n", (result.stdout, result.stderr)


def a_single_word_zone_in_the_data_resolves(root, tmp):
    for name, offset, label in (("Iceland", 0, "GMT"), ("Japan", 32400, "JST")):
        zone(tmp, name, offset, label)
        accepted(root, tmp, name, DATA % name, offset)


def posixrules_and_localtime_are_refused(root, tmp):
    for name in EXCLUDED:
        zone(tmp, name, 32400, "JST")
        for schedule in (False, True):
            refused(clock(root, tmp, name, schedule=schedule, python=True), name)


def the_line_says_where_it_was_read(root, tmp):
    # An abbreviation from a missing file, the name itself, or UTC in place of a nonzero zone is not evidence.
    refused(clock(root, tmp, "Absent/Zero"), "Absent/Zero")
    zone(tmp, "Ignored", 32400, "JST")
    refused(clock(root, tmp, "Ignored"), "Ignored")
    name = "Test/Ignored"
    zone(tmp, name, 7200, "TST")
    refused(clock(root, tmp, name), name)
    if sys.version_info >= (3, 9):  # zoneinfo joined Python in 3.9
        accepted(root, tmp, name, PYTHON % name, 7200, python=True)


TESTS = [a_zone_at_utc_is_read_from_the_data, a_single_word_zone_in_the_data_resolves,
         posixrules_and_localtime_are_refused, the_line_says_where_it_was_read]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append", choices=[test.__name__ for test in TESTS])
    args = parser.parse_args()
    failed = 0
    for test in TESTS:
        if args.case and test.__name__ not in args.case:
            continue
        with tempfile.TemporaryDirectory(prefix="uak-clock-zero-") as tmp:
            started = time.monotonic()
            try:
                test(args.package.resolve(), Path(tmp))
                print("PASS %s (%.2fs)" % (test.__name__, time.monotonic() - started))
            except Exception as exc:
                failed += 1
                print("FAIL %s (%s: %s)" % (test.__name__, type(exc).__name__, exc))
    print("CLOCK_ZERO_OFFSET_RESULT %s failed=%d" % ("FAIL" if failed else "PASS", failed))
    return int(bool(failed))


if __name__ == "__main__":
    raise SystemExit(main())
