#!/usr/bin/env python3
"""UAK-357: plan --check reads Estimate from one line, even before an unfamiliar field."""
import argparse
import tempfile
from pathlib import Path

from test_coordination import config
from test_hack import Runner, expect, resolve_binary
from test_plan_check import check_with_json, plan_file, section


def task(tid, estimate, following="", depends="None"):
    text = section(tid, paths="src/%s.txt" % tid, depends=depends)
    lines = "- **Estimate:** %s\n" % estimate
    if following:
        lines += "- **%s:** yes\n" % following
    return text.replace("- **Depends on:**", lines + "- **Depends on:**")


def checked(f, *tasks):
    out, data = check_with_json(f, plan_file(f, *tasks))
    expect(out.returncode == 0, "plan --check rejected the fixture: " + out.stdout + out.stderr)
    return out.stdout, data


def estimate_followed_by_another_field_is_read(r):
    f = r.fixture("estimate-fields", count=1)
    config(f, Plan_Channel="claims")

    def plan(first="", second="", third="", fourth=""):
        return checked(f, task("HACK-010", "4 h", first), task("HACK-011", "3 h", second, depends="HACK-010"),
                       task("HACK-012", "120 min", third), task("HACK-013", "1 h", fourth))

    text, control = plan()
    sentence = "10 h of work, 7 h at best with any number of agents; the chain is HACK-010, HACK-011"
    expect(sentence in text, "control with Depends on after Estimate: " + text)
    text, actual = plan("Test-First", "Freeze-Allowed", "Recipe", "Custom field")
    expect(actual["hours"] == control["hours"] and actual["chain"] == control["chain"] and sentence in text,
           "assertion failed: fields after Estimate changed the hours or chain: " + text)


def estimate_that_is_not_hours_is_still_named(r):
    f = r.fixture("estimate-units", count=1)
    config(f, Plan_Channel="claims")
    text, data = checked(f, task("HACK-010", "4 h"), task("HACK-011", "a week", "Recipe"))
    expect(data["hours"]["unknown"] == [{"task": "HACK-011", "estimate": "a week"}] and
           "HACK-011 has 'a week', which is not hours" in text and " h of work" not in text,
           "assertion failed: report only the invalid estimate and its task: " + text)


TESTS = [estimate_followed_by_another_field_is_read, estimate_that_is_not_hours_is_still_named]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append", choices=[t.__name__ for t in TESTS])
    args = parser.parse_args()
    failed = 0
    with tempfile.TemporaryDirectory(prefix="uak-estimate-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY",
                    "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_QUARANTINE_PATH", "UAK_TASK", "UAK_SESSION", "UAK_MULTI_CLAIM"):
            runner.env.pop(key, None)
        runner.env["UAK_BASE"] = "main"
        for test in TESTS:
            if args.case and test.__name__ not in args.case:
                continue
            try:
                test(runner)
                print("PASS " + test.__name__)
            except Exception as exc:  # noqa: BLE001
                failed += 1
                print("FAIL %s (%s)" % (test.__name__, exc))
    print("PLAN_ESTIMATE_LINE_RESULT %s failed=%d" % ("FAIL" if failed else "PASS", failed))
    return int(bool(failed))


if __name__ == "__main__":
    raise SystemExit(main())
