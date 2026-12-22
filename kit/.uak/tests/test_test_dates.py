#!/usr/bin/env python3
"""UAK-428: fixed dates in test_setup_zone_posix expired and broke main (6cc35b8c3).

Check strings in Python code without importing the tests. A future fixture must use a
controlled clock or have a documented reason why the wall clock cannot affect it.
"""
import argparse
import ast
import re
import warnings
from datetime import date, timedelta
from pathlib import Path


# Exact (file, year, month, day) keys keep this table out of the string literals it audits.
# At 0349420e1 the 29 grep hits included one inline comment and one invalid month.
AUDITED = {
    ("test_autopsy.py", 2027, 1, 15):
        "2027 Jan 15: 18 dates in black box events, filenames and report bounds, plus the comment on T0. "
        "run() pins UAK_NOW and UAK_METRICS_NOW to T0 (1800000000) + 3 days.",
    ("test_autopsy.py", 2027, 1, 17):
        "The late --since bound excludes the Jan 15 tasks. run() uses the same fixed T0 + 3 days.",
    ("test_metrics.py", 2027, 1, 15):
        "Three ledger paths and the old black box name and event. run() sets UAK_METRICS_NOW to 1800000000 + 3 days.",
    ("test_metrics.py", 2027, 1, 16):
        "The new black box name and event in manual_notes_print_zero use run() and its fixed UAK_METRICS_NOW.",
    ("test_task_timeline.py", 2027, 1, 1):
        "Only the ledger filename. Its rows use T0 + 1 and 3 hours, and UAK_NOW is T0 + 7 hours.",
    ("test_setup_intake.py", 2026, 13, 5):
        "Month 13 is deliberately invalid. The schedule reader must reject it before any time comparison.",
    # Additional cases found by parsing the files, including changes after the original audit.
    ("test_tokens_window.py", 2026, 99, 99):
        "Malformed timestamp fixture. ts_ok rejects month 99 before checking the window.",
    ("test_box_branch_readers.py", 2026, 12, 30):
        "Two token headers outside the checkout. The readers must reject the links to secret.md and lonely.md.",
    ("test_ci_shards.py", 2026, 12, 17):
        "Historical date only in the failure message for WINDOWS_BOUND_S == 45 * 60.",
}

ISO_DAY = re.compile(r"([0-9]{4})-([0-9]{2})-([0-9]{2})")


def unlisted_dates(name, source, today):
    """Yield (line, literal) for every unreviewed future date, including dates inside timestamps."""
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", message="invalid escape sequence", category=SyntaxWarning)
        tree = ast.parse(source, filename=name)
    docs = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            if ast.get_docstring(node, clean=False) is not None:
                docs.add(node.body[0].value)
        if not isinstance(node, ast.Constant) or node in docs:
            continue
        value = node.value.decode("latin-1") if isinstance(node.value, bytes) else node.value
        if not isinstance(value, str):
            continue
        for match in ISO_DAY.finditer(value):
            parts = tuple(map(int, match.groups()))
            if AUDITED.get((name, *parts)):
                continue
            try:
                day = date(*parts)
            except ValueError:
                continue  # A malformed calendar date cannot expire.
            if day > today:
                yield node.lineno, match.group()


def check_detector():
    """Use a fixed day so the detector's own boundary checks never expire."""
    today = date(2027, 1, 14)
    tomorrow = (today + timedelta(days=1)).isoformat()
    later = (today + timedelta(days=2)).isoformat()
    source = '''"""{tomorrow}"""
# {later}
class Example:
    """{later}"""
    async def work(self):
        """{tomorrow}"""
        return "{today}"  # {tomorrow}
def fixture():
    """{later}"""
    return f"prefix{tomorrow}T12:00Z/{{1}}" "{later}-file"
data = b"{tomorrow}"
'''.format(today=today, tomorrow=tomorrow, later=later)
    for name, expected in (("test_other.py", [(10, tomorrow), (10, later), (11, tomorrow)]),
                           ("test_autopsy.py", [(10, later)])):
        actual = sorted(unlisted_dates(name, source, today))
        if actual != expected:
            raise AssertionError("date detector for %s: expected %r, got %r" % (name, expected, actual))


def no_future_date_is_compared_with_the_real_clock(package):
    check_detector()
    today = date.today()
    files = sorted((package / ".uak" / "tests").glob("test_*.py"))
    if not files:
        raise AssertionError("no test files found under %s" % package)
    errors = []
    for path in files:
        for line, literal in sorted(unlisted_dates(path.name, path.read_bytes(), today)):
            errors.append("%s:%d: %s" % (path.name, line, literal))
    if errors:
        raise AssertionError("unreviewed dates after %s. Use a relative date or document a fixed clock in AUDITED:\n%s"
                             % (today, "\n".join(errors)))
    return "%d files, checked through %s" % (len(files), today)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    test = no_future_date_is_compared_with_the_real_clock
    parser.add_argument("--case", action="append", choices=[test.__name__])
    args = parser.parse_args()
    try:
        note = test(args.package)
    except (AssertionError, OSError, SyntaxError) as exc:
        print("FAIL %s (%s)" % (test.__name__, exc))
        print("TEST_DATES_RESULT FAIL failed=1")
        return 1
    print("PASS %s (%s)" % (test.__name__, note))
    print("TEST_DATES_RESULT PASS failed=0")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
