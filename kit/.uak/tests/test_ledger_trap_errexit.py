#!/usr/bin/env python3
"""UAK-406: a failed command must not skip the cleanup chained after ledger_exit."""
import argparse
import subprocess
import tempfile
from pathlib import Path

from test_hack import expect, resolve_binary

MODES = ("set -e", "set -eu", "set -o pipefail", "set -eu -o pipefail")
PROBE = r"""
. "$1" || exit 91
UAK_LG_OWED=$PWD UAK_LG_CMD=probe UAK_LG_TASK=HACK-001
ledger_owed
trap 'saved=$?
      printf "entry %s\n" "$saved"
      if [ -s uak-ledger.pending ]; then echo recorded; fi
      echo cleanup
      if [ "$2" = exit ]; then exit "$saved"; fi' EXIT
"""


def check(package, mode, status, end, exits=False):
    lib = (package / ".uak/bin/lib/ledger.sh").as_posix()
    script = mode + "\n" + PROBE + end + "\n"
    with tempfile.TemporaryDirectory(prefix="uak-exit-") as tmp:
        proc = subprocess.run([resolve_binary("bash"), "-c", script, "probe", lib, "exit" if exits else "return"],
                              cwd=tmp, text=True, capture_output=True, timeout=15)
        label = "%s, %s, exit in trap=%s: " % (mode, end, exits)
        expect(proc.returncode == status, label + "exit %d, expected %d: %s" % (proc.returncode, status, proc.stderr))
        expect(proc.stdout.splitlines() == ["entry %d" % status, "recorded", "cleanup"],
               label + "wrong status, order or incomplete cleanup: %r %r" % (proc.stdout, proc.stderr))
        lines = (Path(tmp) / "uak-ledger.pending").read_text(encoding="utf-8").splitlines()
        expect(len(lines) == 1 and lines[0].split("\t")[1:4] == ["probe", "HACK-001", str(status)],
               label + "expected one row with the original status: %r" % lines)


def own_cleanup_runs_under_errexit(package):
    for mode in MODES:
        check(package, mode, 1, "false")
        if "pipefail" in mode:
            check(package, mode, 1, "false | true")


def the_exit_code_is_the_scripts(package):
    for mode in MODES:
        for status in (0, 1, 7):
            check(package, mode, status, "exit %d" % status)


def a_trap_that_exits_keeps_the_ledger_line(package):
    for mode in MODES:
        for status in (0, 1, 7):
            check(package, mode, status, "exit %d" % status, exits=True)


TESTS = [own_cleanup_runs_under_errexit,
         the_exit_code_is_the_scripts,
         a_trap_that_exits_keeps_the_ledger_line]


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
    print("LEDGER_TRAP_ERREXIT_RESULT %s failed=%d" % ("FAIL" if failed else "PASS", failed))
    return int(bool(failed))


if __name__ == "__main__":
    raise SystemExit(main())
