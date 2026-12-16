#!/usr/bin/env python3
"""UAK-448: in the largest project six tasks named Tests with Paths of documents only: 7 amends that only added a test
file, 2 rejects ("test file outside Paths") and a refused `done`. `uak lint` (and `plan FILE --check`, which prints the
same line for the plan's tasks) now warns when a task names tests and nothing in its Paths or in Additive-Paths can hold
a test file. A warning, never an error. Real Git, a local bare remote."""
import argparse
import tempfile
import time
from pathlib import Path

from test_hack import Runner, expect, resolve_binary
from test_coordination import config, hack

LINE = "LINT WARNING: %s names tests but no entry of its Paths can hold a test file: add the test file (or its folder) to Paths"


def task(tid, paths, tests="does_the_thing", first=None, kind="chore"):
    lines = ["## %s — task" % tid, "", "- **Type:** " + kind, "- **Priority:** P1", "- **Paths:** " + paths,
             "- **Depends on:** None", "- **Acceptance:** works"]
    if first:
        lines.append("- **Test-First:** " + first)
    if tests is not None:
        lines.append("- **Tests:** " + tests)
    lines += ["- **Verify:** `true`", "", ""]
    return "\n".join(lines)


def lint_with(r, name, tasks, additive=None):
    f = r.fixture(name, count=1)
    (f.seed / ".uak/TASKS.md").write_text("# TASKS\n\n" + "".join(tasks), encoding="utf-8")
    if additive is not None:
        with (f.seed / ".uak/PROJECT.md").open("a", encoding="utf-8") as fh:
            fh.write("Additive-Paths: %s\n" % additive)
    out = r.run([r.bash, ".uak/bin/uak", "lint"], cwd=f.seed, allowed=None)
    text = out.stdout + out.stderr
    expect("LINT_FAILED" not in out.stdout, "a warning never fails lint: " + text[-600:])
    return text


def tests_without_a_place_warn(r):
    text = lint_with(r, "tp-warn", [task("HACK-001", "docs/README.md"), task("HACK-002", "docs/a.md, src/x.py#run", kind="feature"),
                                    task("HACK-003", "docs/README.md", tests=None, kind="chore"),
                                    task("HACK-004", "docs/README.md", tests="-")])
    expect(LINE % "HACK-001" in text, "documents only: " + text[-800:])
    expect(LINE % "HACK-002" in text, "a region of a source file is not a test file: " + text[-800:])
    expect(LINE % "HACK-003" not in text and LINE % "HACK-004" not in text, "no Tests, or Tests '-': nothing to hold: " + text[-800:])
    return "warned"


def a_test_file_in_paths_is_enough(r):
    ok = ["tests/test_readme.py", "docs/README.md, tests/test_readme.py", "docs/a.md, tests/", "app/widget.test.ts",
          "a/b.spec.js", "pkg/thing_test.go", "src/**/*.test.ts", "e2e/", "docs/a.md, web/__tests__/a.js",
          "src/Thing.test.js#new:block:x", "src/", "src/*"]
    tasks = [task("HACK-%03d" % (i + 1), p) for i, p in enumerate(ok)]
    text = lint_with(r, "tp-ok", tasks)
    bad = [l for l in text.splitlines() if "can hold a test file" in l]
    expect(not bad, "a test file, a test folder, a glob or a folder that could hold one: silent: " + str(bad))
    return "silent"


def additive_paths_count(r):
    docs = [task("HACK-001", "docs/README.md")]
    expect(LINE % "HACK-001" in lint_with(r, "tp-add0", docs, additive="-"), "Additive-Paths: - holds nothing")
    expect(LINE % "HACK-001" in lint_with(r, "tp-add1", docs, additive="docs/README.md"), "a file that is no test file does not count")
    text = lint_with(r, "tp-add2", docs, additive="e2e/, tests/")
    expect(LINE % "HACK-001" not in text, "Additive-Paths: tests/ holds a test file: " + text[-600:])
    return "counted"


def test_first_no_is_silent(r):
    text = lint_with(r, "tp-no", [task("HACK-001", "docs/README.md", first="no (a copy change)"),
                                  task("HACK-002", "docs/README.md", first="yes")])
    expect(LINE % "HACK-001" not in text, "Test-First: no: " + text[-600:])
    expect(LINE % "HACK-002" in text, "Test-First: yes still warns: " + text[-600:])
    return "silent"


def plan_check_says_it(r):
    f = r.fixture("tp-plan", count=1)
    config(f, Plan_Channel="claims")
    path = f.worktrees[0] / "plan-tests-place.md"
    path.write_text("# Plan\n\n" + task("HACK-010", "docs/README.md") + task("HACK-011", "docs/README.md, tests/test_readme.py")
                    + task("HACK-012", "docs/README.md", first="no (copy)"), encoding="utf-8")
    out = hack(f, 0, "plan", path, "--check", UAK_HUMAN="", allowed=None)
    text = out.stdout + out.stderr
    expect(out.returncode == 0 and "OK plan --check | 3 tasks would be published" in out.stdout, "a warning does not fail the check: rc %d %s" % (out.returncode, text[-600:]))
    expect(LINE % "HACK-010" in text, "the plan's task is named: " + text[-800:])
    expect(LINE % "HACK-011" not in text and LINE % "HACK-012" not in text, "the others are silent: " + text[-800:])
    return "said"


TESTS = [tests_without_a_place_warn, a_test_file_in_paths_is_enough, additive_paths_count, test_first_no_is_silent, plan_check_says_it]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    fails = 0
    with tempfile.TemporaryDirectory(prefix="uak-lint-place-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        for test in TESTS:
            if args.case and test.__name__ not in args.case:
                continue
            started = time.monotonic()
            try:
                note = test(runner)
                print("PASS %s (%s, %.2fs)" % (test.__name__, note, time.monotonic() - started))
            except Exception as exc:  # noqa: BLE001
                fails += 1
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:2500]))
    print("LINT_TESTS_HAVE_A_PLACE_RESULT %s failed=%d" % ("PASS" if not fails else "FAIL", fails))
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
