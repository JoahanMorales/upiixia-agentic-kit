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
    # Only kit tests left: nothing to run is not a failure, and it is said.
    base = project(r, "alone", {"test_kitlike.py": KIT_TEST})
    out = smoke(r, base, "--package-only")
    expect(out.returncode == 0 and "1 test file left out" in out.stdout, "all left out passes and says so: %d %s" % (out.returncode, (out.stdout + out.stderr)[-500:]))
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


TESTS = [a_kept_kit_test_without_its_helper_is_left_out, a_projects_broken_import_still_fails, with_the_helper_every_file_runs]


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
