#!/usr/bin/env python3
"""awk_tests: the tests of a branch's shell and awk files, run with the one-true-awk as `awk` (UAK-487).

    python3 scripts/awk_tests.py --base origin/main               # what HEAD changed since it left origin/main
    python3 scripts/awk_tests.py --base origin/main --limit 300   # the bound of the whole run, in seconds (900)

Why: macOS's awk is the one-true-awk, and a pull request has no macOS job. The awk function of UAK-376 changed its own argument
while `split` read it; mawk and gawk allow that and the one-true-awk does not, so an approved branch was red on macOS twice.

What runs: the test files the branch adds or edits, and the ones ci_select.py chooses for Windows from the shell and awk files the
branch changed under kit/.uak/bin and kit/.githooks (its own function, so its budget too: what it leaves to the whole matrix is
named, not run). Not its fixed portability set, which is about Windows. A file shared by every command (uak, tx.sh, state.awk),
for which ci_select.py answers "the whole suite, on main", runs the tests that name it, and is named as left to the matrix too.
Of all these, the ones whose measured seconds fit in three quarters of --limit run, the branch's own first, then the short ones;
the others are named and counted as not run, with one ::warning:: line on GitHub Actions: a pull request is not red for its size.
A test file the branch itself adds or edits that does not fit is a FAIL. When a shell or awk file changed and no test ran, the last
line says NOTHING RAN. Each runs with a folder first on PATH whose `awk` is `original-awk` (Debian and Ubuntu: apt-get install
original-awk). A file that fails runs again with this machine's awk, to say whose failure it is. Only commits are read: commit
first.

One line a file, PASS or FAIL (under a FAIL, the end of what the test printed). Exit 0: none failed (the last line says what did
not run); 1: a failure, an edited test that does not fit, or a file that was to run and --limit ended before it (NOT REACHED names
them); 2: no original-awk on PATH. It is not macOS: Debian's original-awk is another version of the same program, and the whole
matrix stays the proof. Standard library only."""
import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ci_select  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
TEST = re.compile(r"kit/\.uak/tests/(test_[^/]+)\.py")


def is_shell_or_awk(path):
    """A file of the kit's commands or git hooks, on disk, that is shell or awk by its suffix or its first line."""
    if not path.startswith(("kit/.uak/bin/", "kit/.githooks/")) or not (ROOT / path).is_file():
        return False
    if path.endswith((".sh", ".awk")):
        return True
    with open(str(ROOT / path), "rb") as fh:
        return re.match(rb"#![^\n]*\b(ba|da)?(sh|awk)\b", fh.readline(200)) is not None


def naming(path):
    """The tests that name a file: a command as `bin/NAME`, a library or a hook by its own name."""
    word = path.rsplit("/", 1)[-1]
    if path.count("/") == 3 and path.startswith("kit/.uak/bin/"):
        word = "bin/" + word
    return [t for t in ci_select.tests_on_disk() if word in (ROOT / "kit/.uak/tests" / (t + ".py")).read_text(encoding="utf-8")]


def choose(base, limit):
    """(tests, sources, left, out, big): the test names in the order they run (the branch's own first, then the short ones), the shell
    and awk files that changed, one line for each thing left to the whole matrix, the tests among those, and the branch's own tests that do not fit."""
    changed = ci_select.changed_files(ROOT, base, "HEAD")
    sources = [p for _, p in changed if is_shell_or_awk(p)]
    own = [m.group(1) for s, p in changed for m in [TEST.fullmatch(p)] if m and s != "D"]
    sel = ci_select.select([(s, p) for s, p in changed if p in sources or (TEST.fullmatch(p) and s != "D")])
    named = [t for t, why in sel["windows"].items() if t not in own and not all(w.startswith("portability: ") for w in why)]
    named += sorted({t for path, _ in sel["withheld"] if path in sources for t in naming(path)} - set(own) - set(named))
    left = ["%s: %s" % (path, why) for path, why in sel["withheld"]]
    over = sorted(set(sel["budget"].get("windows", [])) - set(own) - set(named))
    if over:
        left.append("over the budget of ci_select.py: " + " ".join(over))
    seconds = ci_select.lint.ci_seconds
    # The seconds are the slowest measured on Linux and macOS; the quarter that is kept is for a slow runner and for second runs.
    tests, out, big, room = [], [], [], limit * 3 / 4
    for t in sorted(own, key=lambda t: (seconds(t), t)) + sorted(named, key=lambda t: (seconds(t), t)):
        if seconds(t) <= room:
            tests.append(t)
            room -= seconds(t)
        else:
            (big if t in own else out).append(t)
    if out:
        left.append("predicted not to fit in three quarters of the %d s of --limit: %s" % (limit, " ".join(out)))
    return tests, sources, left, over + out, big


class Runner(ci_select._RealRunner):
    """ci_select.py's runner (a session of its own, the whole tree killed at the timeout) with the PATH of the run and the file's
    output kept. Its stdin is held open, as in a terminal: an awk that waits for it hangs here too."""
    def __init__(self, path, log):
        super().__init__("windows")
        self.path, self.log = path, log

    def _popen(self, name):
        return ci_select._start([sys.executable, ".uak/tests/%s.py" % name, "--package", str(ROOT / "kit")], cwd=str(ROOT / "kit"),
                                env=dict(os.environ, PATH=self.path), stdin=subprocess.PIPE, stdout=self.log, stderr=subprocess.STDOUT)


def run_one(name, path, left):
    """(verdict, output): True, False, or None when the time that was left ended it."""
    with tempfile.TemporaryFile() as log:
        runner = Runner(path, log)
        runner.timeout = max(left, 0.1)
        ok = runner(name)
        log.seek(0)
        return None if runner.timed_out else ok, log.read().decode("utf-8", "replace")


def run_all(tests, original, limit, start):
    """Run each test; True when every one passed with original-awk."""
    good, machine = True, os.environ.get("PATH", "")

    def left():
        return limit - (time.monotonic() - start)
    with tempfile.TemporaryDirectory(prefix="uak-awk-") as folder:
        os.symlink(original, os.path.join(folder, "awk"))
        for i, name in enumerate(tests):
            if left() <= 0:
                print("NOT REACHED in the %d s of --limit: %s" % (limit, " ".join(tests[i:])), flush=True)
                return False
            began = time.monotonic()
            ok, text = run_one(name, folder + os.pathsep + machine, left())
            took = time.monotonic() - began
            if ok:
                print("PASS %s (%.0f s)" % (name, took), flush=True)
                continue
            good = False
            if ok is None:
                why = "was cut after %.0f s: the %d s of --limit ended" % (took, limit)
            else:
                again = run_one(name, machine, left())[0] if left() > 0 else None
                why = "fails with original-awk and " + {True: "passes with this machine's awk", False: "with this machine's awk too",
                                                        None: "no time was left to try this machine's awk"}[again]
            print("FAIL %s %s" % (name, why))
            for line in text.splitlines()[-15:]:
                print("    " + line[:600])
            sys.stdout.flush()
    return good


def positive(text):
    n = int(text)
    if n < 1:
        raise ValueError(text)
    return n


def main():
    start = time.monotonic()
    ap = argparse.ArgumentParser(description="run the tests of a branch's shell and awk files with original-awk as awk")
    ap.add_argument("--base", required=True, metavar="REF", help="what HEAD is compared with (their merge base)")
    ap.add_argument("--limit", type=positive, default=900, metavar="SECONDS", help="the bound of the whole run (default 900)")
    a = ap.parse_args()
    original = shutil.which("original-awk")
    if not original:
        print("awk_tests: original-awk is not on PATH, so nothing ran (Debian and Ubuntu: apt-get install original-awk)", file=sys.stderr)
        return 2
    ci_select._end_on_sigterm()
    tests, sources, left, out, big = choose(a.base, a.limit)
    print("awk_tests: shell and awk files changed since %s: %s" % (a.base, " ".join(sources) or "none"))
    for line in left:
        print("awk_tests: left to the whole matrix: " + line)
    for name in big:
        print("FAIL %s was not run: this branch adds or edits it, and its %d s do not fit in three quarters of the %d s of --limit"
              % (name, ci_select.lint.ci_seconds(name), a.limit))
    nothing = bool(sources) and not tests and not big
    if os.environ.get("GITHUB_ACTIONS") == "true" and (out or nothing):
        print("::warning::awk_tests: %d test files that name what this pull request changed were not run with original-awk%s: that part is not checked for macOS's awk until the whole matrix runs"
              % (len(out), ", and no test ran" if nothing else ""))
    sys.stdout.flush()
    good = run_all(tests, os.path.abspath(original), a.limit, start)
    if big or not good:
        return 1
    if nothing:
        print("awk_tests: NOTHING RAN for %s, so nothing is known of it on original-awk (%d tests not run)" % (" ".join(sources), len(out)))
    elif not tests:
        print("awk_tests: nothing to run: no shell or awk file and no test file was added or edited")
    else:
        print("awk_tests: %d passed with original-awk, %d not run%s" % (len(tests), len(out), "; what is left to the whole matrix above was not tried here" if left else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
