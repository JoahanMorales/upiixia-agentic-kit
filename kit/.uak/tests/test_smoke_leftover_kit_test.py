#!/usr/bin/env python3
"""UAK-267: in a project that installed the kit, `.uak/tests` may hold a kit test the project edited (the light install keeps
an edited file, prune_known) but not test_hack.py, the helper it imports. `smoke --package-only` and `--affected` used to run
it and die with ModuleNotFoundError. Now a test file that imports test_hack while .uak/tests/test_hack.py is absent is left
out with one line naming it and why, and the result line counts it; a project's own test that fails to import for another
reason still fails the smoke; with test_hack.py present (the kit's repository, install.sh --with-tests) every file runs.
Real bash and Git; the fixture is a tiny package whose test files print a marker when they run."""
import argparse
import shutil
import tempfile
import time
from pathlib import Path

from test_hack import Runner, expect, resolve_binary

KIT_TEST = "import test_hack\nprint('RAN kitlike')\n"


def project(r, name, files, helper=False):
    """A git repo whose top is the package: the real engine's bin and the given test files; test_hack.py only if helper."""
    base = Path(tempfile.mkdtemp(prefix="sl-%s-" % name, dir=str(r.scratch)))
    shutil.copytree(r.package / ".uak" / "bin", base / ".uak" / "bin")
    (base / ".uak" / "tests").mkdir(parents=True)
    if helper:
        files = dict(files, **{"test_hack.py": "print('RAN hack')\n"})
    for n, text in files.items():
        (base / ".uak" / "tests" / n).write_text(text, encoding="utf-8")
    (base / ".gitignore").write_text("__pycache__/\n", encoding="utf-8")
    r.g(base, "init", "-q")
    r.g(base, "config", "user.name", "t")
    r.g(base, "config", "user.email", "t@example.test")
    r.g(base, "add", "-A")
    r.g(base, "commit", "-q", "-m", "base")
    return base


def smoke(r, base, *args):
    cmd = ["env", "-u", "UAK_SMOKE_TESTS", "-u", "UAK_SMOKE_GATE_NONE", r.bash, ".uak/bin/smoke"] + list(args)
    return r.run(cmd, cwd=base, allowed=None, timeout=600)


def ran(out):
    return sorted(set(l.split()[1] for l in out.stdout.splitlines() if l.startswith("RAN ")))


def a_kept_kit_test_without_its_helper_is_left_out(r):
    files = {"test_kitlike.py": KIT_TEST, "test_mine.py": "print('RAN mine')\n",
             "test_multi.py": "import os, test_hack\nprint('RAN multi')\n",
             "test_from.py": "from test_hack import Runner\nprint('RAN from')\n",
             "test_other.py": "# the word test_hack in a comment, import test_hacker_not\nprint('RAN other')\n"}
    base = project(r, "left", files)
    for args in (("--package-only",), ("--package-only", "--affected", "HEAD")):
        if "--affected" in args:
            (base / ".uak" / "tests" / "test_kitlike.py").write_text(KIT_TEST + "# edited\n", encoding="utf-8")
            (base / ".uak" / "tests" / "test_mine.py").write_text("print('RAN mine')\n# edited\n", encoding="utf-8")
        out = smoke(r, base, *args)
        both = out.stdout + out.stderr
        expect(out.returncode == 0, "%s: rc %d: %s" % (args, out.returncode, both[-800:]))
        expect("ModuleNotFoundError" not in both, "no import crash: " + both[-500:])
        expect("RAN mine" in out.stdout, "the project's own test runs: %s" % ran(out))
        expect("--affected" in args or "RAN other" in out.stdout, "a comment naming test_hack is no import: %s" % ran(out))
        for t in ("test_kitlike.py", "test_multi.py", "test_from.py"):
            line = [l for l in out.stdout.splitlines() if t in l and "test_hack" in l and "left out" in l.lower()]
            expect(len(line) == 1, "one line names %s and the missing helper: %s" % (t, out.stdout[-900:]))
            expect("light install" in line[0], "the line says why: " + line[0])
        expect("RAN kitlike" not in out.stdout and "RAN multi" not in out.stdout and "RAN from" not in out.stdout, "left out ran: %s" % ran(out))
        expect("PACKAGE_PASS" in out.stdout and "3 test files left out" in out.stdout, "the result line counts them: " + out.stdout[-400:])
    # Only kit tests left: nothing ran, so it is UNVERIFIED (exit 2), and it is said.
    base = project(r, "alone", {"test_kitlike.py": KIT_TEST})
    out = smoke(r, base, "--package-only")
    expect(out.returncode == 2 and "1 test file left out" in out.stderr, "all left out is unverified and says so: %d %s" % (out.returncode, (out.stdout + out.stderr)[-500:]))
    return "kit tests without their helper are left out, named, counted"


def a_projects_broken_import_still_fails(r):
    base = project(r, "broken", {"test_kitlike.py": KIT_TEST, "test_mine.py": "import module_that_is_not_there\nprint('RAN mine')\n"})
    for args in (("--package-only",), ("--package-only", "--affected", "HEAD")):
        if "--affected" in args:
            (base / ".uak" / "tests" / "test_mine.py").write_text("import module_that_is_not_there\nprint('RAN mine')\n# edited\n", encoding="utf-8")
        out = smoke(r, base, *args)
        expect(out.returncode != 0 and "module_that_is_not_there" in out.stdout + out.stderr, "%s: a broken import fails: rc %d %s" % (args, out.returncode, (out.stdout + out.stderr)[-500:]))
    return "another import error still fails"


def with_the_helper_every_file_runs(r):
    base = project(r, "kit", {"test_kitlike.py": KIT_TEST, "test_mine.py": "print('RAN mine')\n"}, helper=True)
    out = smoke(r, base, "--package-only")
    expect(out.returncode == 0, "rc %d: %s" % (out.returncode, (out.stdout + out.stderr)[-500:]))
    expect(ran(out) == ["hack", "kitlike", "mine"], "every file runs: %s" % ran(out))
    expect("left out" not in out.stdout.lower(), "nothing is left out: " + out.stdout[-500:])
    return "same files as before when test_hack.py is there"


# (file name, source, left out?) : the import is decided by parsing, so each form is a row. Rows that are "run" print RAN name.
ROWS = [
    ("test_r01_plain.py", "import test_hack\nprint('RAN r01')\n", True),
    ("test_r02_as.py", "import test_hack as th\nprint('RAN r02')\n", True),
    ("test_r03_list.py", "import os, test_hack\nprint('RAN r03')\n", True),
    ("test_r04_from.py", "from test_hack import Runner\nprint('RAN r04')\n", True),
    ("test_r05_semicolon.py", "x = 1; import test_hack\nprint('RAN r05')\n", True),
    ("test_r06_paren.py", "from test_hack import (Runner,\n    expect)\nprint('RAN r06')\n", True),
    ("test_r07_if.py", "import sys\nif sys.argv:\n    import test_hack\nprint('RAN r07')\n", True),
    ("test_r08_comment.py", "import os  # test_hack\nprint('RAN r08')\n", False),
    ("test_r09_dotted.py", "import pkg.test_hack\nprint('RAN r09')\n", False),
    ("test_r10_dotted_from.py", "from pkg.test_hack import z\nprint('RAN r10')\n", False),
    ("test_r11_docstring.py", "\"\"\"\nimport test_hack\n\"\"\"\nprint('RAN r11')\n", False),
    ("test_r12_try.py", "try:\n    import test_hack\nexcept ImportError:\n    test_hack = None\nprint('RAN r12')\n", False),
    ("test_r13_try_exception.py", "try:\n    from test_hack import Runner\nexcept (OSError, Exception):\n    Runner = None\nprint('RAN r13')\n", False),
    ("test_r14_try_bare.py", "try:\n    import test_hack\nexcept:\n    pass\nprint('RAN r14')\n", False),
    ("test_r15_try_other.py", "try:\n    import test_hack\nexcept KeyError:\n    pass\nprint('RAN r15')\n", True),
    ("test_r16_function.py", "def f():\n    import test_hack\nprint('RAN r16')\n", False),
    ("test_r17_other_module.py", "import test_hacker\nprint('RAN r17')\n", False),
    ("test_r18_other_from.py", "from test_hackathon import x\nprint('RAN r18')\n", False),
    ("test_r19_relative.py", "from . import test_hack\nprint('RAN r19')\n", False),
    ("test_r20_syntax.py", "def (:\n", False),
]


def every_form_of_the_import_is_decided_by_parsing(r):
    # The syntax-error file is not left out: it runs and fails loudly, so it gets its own project below.
    rows = [x for x in ROWS if x[0] != "test_r19_relative.py" and x[0] != "test_r20_syntax.py"]
    base = project(r, "rows", {n: src for n, src, _ in rows})
    (base / ".uak" / "tests" / "pkg").mkdir()
    (base / ".uak" / "tests" / "pkg" / "__init__.py").write_text("", encoding="utf-8")
    (base / ".uak" / "tests" / "pkg" / "test_hack.py").write_text("z = 1\n", encoding="utf-8")
    (base / ".uak" / "tests" / "test_hacker.py").write_text("x = 1\n", encoding="utf-8")
    (base / ".uak" / "tests" / "test_hackathon.py").write_text("x = 1\n", encoding="utf-8")
    expected_left = [n for n, _, left in rows if left]
    expected_run = ["r" + n[6:8] for n, _, left in rows if not left]
    # The "left out" rows that look like imports of the helper: left; every other row must run.
    out = smoke(r, base, "--package-only")
    both = out.stdout + out.stderr
    expect(out.returncode == 0, "rc %d: %s" % (out.returncode, both[-900:]))
    for n in expected_left:
        expect(("Left out: .uak/tests/%s " % n) in out.stdout, "%s is left out: %s" % (n, out.stdout[-1500:]))
        expect("RAN %s" % ("r" + n[6:8]) not in out.stdout, "%s did not run" % n)
    for tag in expected_run:
        expect("RAN %s" % tag in out.stdout, "%s runs: %s" % (tag, out.stdout[-1500:]))
        expect(("Left out: .uak/tests/test_%s_" % tag) not in out.stdout, "%s is not left out" % tag)
    expect("%d test files left out" % len(expected_left) in out.stdout, "the result line counts them: " + out.stdout[-300:])
    # A relative import and a file that does not parse run (and fail loudly): never hidden.
    for n, src, _ in ROWS:
        if n in ("test_r19_relative.py", "test_r20_syntax.py"):
            b = project(r, "loud" + n[6:8], {n: src, "test_ok.py": "print('RAN ok')\n"})
            o = smoke(r, b, "--package-only")
            expect(o.returncode != 0 and "Left out" not in o.stdout, "%s runs and fails loudly: rc %d %s" % (n, o.returncode, (o.stdout + o.stderr)[-400:]))
    return "%d forms by parsing" % len(rows)


def a_failing_test_with_the_comment_form_still_fails(r):
    base = project(r, "hidden", {"test_fail.py": "import os  # test_hack\nimport sys\nsys.exit(1)\n"})
    for args in (("--package-only",), ("--package-only", "--affected", "HEAD")):
        if "--affected" in args:
            (base / ".uak" / "tests" / "test_fail.py").write_text("import os  # test_hack\nimport sys\nsys.exit(1)\n# edited\n", encoding="utf-8")
        out = smoke(r, base, *args)
        expect(out.returncode != 0 and "PACKAGE_PASS" not in out.stdout, "%s: a failing test is not hidden: rc %d %s" % (args, out.returncode, out.stdout[-400:]))
    return "a failing test naming test_hack in a comment fails"


def all_left_out_is_unverified(r):
    base = project(r, "allout", {"test_kitlike.py": KIT_TEST, "test_kit2.py": "from test_hack import Runner\n"})
    for args in (("--package-only",), ("--package-only", "--jobs", "2"), ("--package-only", "--affected", "HEAD")):
        out = smoke(r, base, *args)
        expect(out.returncode == 2, "%s: UNVERIFIED exits 2 like no tests found: rc %d %s" % (args, out.returncode, (out.stdout + out.stderr)[-500:]))
        expect("PACKAGE_UNVERIFIED" in out.stderr and "2 test files left out" in out.stderr and "test_hack" in out.stderr, "it says so: " + out.stderr[-400:])
        expect("PACKAGE_PASS" not in out.stdout, "no pass line: " + out.stdout[-300:])
    # --affected: the only change is a left-out test file and another test exists that it does not select.
    base = project(r, "changedout", {"test_kitlike.py": KIT_TEST, "test_mine.py": "print('RAN mine')  # exercises .uak/bin/guard\n"})
    (base / ".uak" / "tests" / "test_kitlike.py").write_text(KIT_TEST + "# edited\n", encoding="utf-8")
    out = smoke(r, base, "--package-only", "--affected", "HEAD")
    expect(out.returncode == 2 and "PACKAGE_UNVERIFIED" in out.stderr, "a changed left-out test with nothing selected is unverified: rc %d %s" % (out.returncode, (out.stdout + out.stderr)[-500:]))
    return "nothing ran is UNVERIFIED, exit 2, in the three modes"


TESTS = [a_kept_kit_test_without_its_helper_is_left_out, a_projects_broken_import_still_fails, with_the_helper_every_file_runs,
         every_form_of_the_import_is_decided_by_parsing, a_failing_test_with_the_comment_form_still_fails, all_left_out_is_unverified]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    failed = 0
    with tempfile.TemporaryDirectory(prefix="uak-smoke-leftover-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        for test in [t for t in TESTS if not args.case or t.__name__ in args.case]:
            started = time.monotonic()
            try:
                note = test(runner)
                print("PASS %s (%s, %.2fs)" % (test.__name__, note, time.monotonic() - started), flush=True)
            except Exception as exc:  # noqa: BLE001
                failed += 1
                print("FAIL %s (AssertionError: %s)" % (test.__name__, str(exc)[:2500]), flush=True)
    print("SMOKE_LEFTOVER_RESULT %s failed=%d" % ("PASS" if not failed else "FAIL", failed))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
