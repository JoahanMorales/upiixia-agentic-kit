#!/usr/bin/env python3
"""UAK-359: the claim explains the red policy even when the task names no test."""
import argparse
import tempfile
from pathlib import Path

from test_hack import Runner, resolve_binary
from test_v510 import PROJECT, on_main


def expect(condition, detail):
    if not condition:
        raise AssertionError(detail)


def claim(r, name, policy, tests, kind="vertical", task_policy=None):
    f = r.fixture(name, count=1)
    tasks = (f.seed / ".uak/TASKS.md").read_text(encoding="utf-8")
    fields = ["- **Type:** " + kind]
    if tests is not None:
        fields.append("- **Tests:** " + tests)
    if task_policy:
        fields.append("- **Test-First:** " + task_policy)
    tasks = tasks.replace("- **Type:** vertical", "\n".join(fields), 1)
    on_main(f, {".uak/TASKS.md": tasks, ".uak/PROJECT.md": PROJECT + "Test-First: " + policy + "\n"})
    out = f.claim(0, "HACK-001").stdout
    return f, [line for line in out.splitlines() if line.startswith("TEST FIRST:")]


def no_tests_and_a_required_red_is_said_at_claim(r):
    for policy, tests, kind in (("warn", None, "bug"), ("yes", "-", "vertical"), ("required", "none", "vertical")):
        f, lines = claim(r, "required-" + policy, policy, tests, kind)
        expect(len(lines) == 1, (policy, lines))
        line = lines[0]
        for part in ("no tests", "done requires a red", "one test", "assertion", "uak red HACK-001",
                     'done HACK-001 ... --no-red "why"'):
            expect(part in line, "missing %r in %r" % (part, line))
        if policy == "yes":
            summary = f.hack(0, "next").stdout.splitlines()
            expect(summary.count(line) == 1 and len(summary) <= 15, summary)


def a_warning_policy_says_it_warns(r):
    _, lines = claim(r, "warning", "warn", "None")
    expect(len(lines) == 1 and "done warns" in lines[0] and "requires" not in lines[0], lines)
    _, lines = claim(r, "opt-out", "required", "-", "bug", "no")
    expect(not lines, lines)


def tasks_with_tests_keep_the_line(r):
    _, lines = claim(r, "named", "yes", "one, two")
    expect(lines == ["TEST FIRST: write the tests one, two (their names are the spec), "
                     "the stub (signature, wrong value), then bash .uak/bin/uak red HACK-001: "
                     "it must fail on its assertion; then implement until Verify is green. "
                     "Never change an existing test to pass: done refuses it (skill test-first)."], lines)


CASES = (no_tests_and_a_required_red_is_said_at_claim,
         a_warning_policy_says_it_warns,
         tasks_with_tests_keep_the_line)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", choices=[case.__name__ for case in CASES])
    args = parser.parse_args()
    failed = 0
    with tempfile.TemporaryDirectory(prefix="uak-claim-brief-no-tests-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        for case in CASES:
            if args.case and case.__name__ != args.case:
                continue
            try:
                case(runner)
                print("PASS", case.__name__)
            except Exception as exc:
                failed += 1
                print("FAIL %s (%s: %s)" % (case.__name__, type(exc).__name__, str(exc)[:1600]))
    print("CLAIM_BRIEF_NO_TESTS_RESULT %s failed=%d" % ("FAIL" if failed else "PASS", failed))
    return int(bool(failed))


if __name__ == "__main__":
    raise SystemExit(main())
