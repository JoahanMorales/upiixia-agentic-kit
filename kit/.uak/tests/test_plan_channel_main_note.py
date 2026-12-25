#!/usr/bin/env python3
"""UAK-465: explain a task still on a plan branch without treating it as published."""
import argparse
import tempfile
from pathlib import Path

from test_hack import Runner, expect, resolve_binary


def missing(f):
    out = f.claim(0, "HACK-099", allowed=None)
    expect(out.returncode != 0 and "HACK-099 is not in TASKS.md" in out.stderr,
           "the unpublished task must still be refused: " + out.stdout + out.stderr)
    return out.stderr


def plan_channel_main_is_always_said(r):
    f = r.fixture("published", paths={"HACK-001": "src/one.txt"}, count=1)
    note = missing(f)
    expect("Plan-Channel is main: a task reaches agents only once a human merges the pull request "
           "that adds it to .uak/TASKS.md on main" in note, "missing guidance with a nonempty plan: " + note)
    return "one task already published on main"


def the_branch_that_holds_it_is_named(r):
    f = r.fixture("branches", paths={"HACK-001": "src/one.txt"}, count=1)
    tasks = f.seed / ".uak/TASKS.md"
    plan = tasks.read_text(encoding="utf-8")
    for branch, line in (("plan/other", "## HACK-0990 · See HACK-099"),
                         ("plan/x", "## HACK-099 · Waiting for a human")):
        tasks.write_text(plan + "\n" + line + "\n", encoding="utf-8")
        r.g(f.seed, "commit", "-qam", "Plan " + branch)
        r.g(f.seed, "push", "-q", "origin", "HEAD:refs/heads/" + branch)
    expect("plan/x" not in missing(f), "did not fetch yet")
    r.g(f.clones[0], "fetch", "-q", "origin")
    note = missing(f)
    expect("plan/x" in note and "plan/other" not in note, "expected only the exact heading: " + note)
    r.g(f.clones[0], "remote", "add", "team/origin", f.remote)
    r.g(f.clones[0], "fetch", "-q", "team/origin")
    other = r.run([r.bash, ".uak/bin/uak", "claim", "HACK-099", "--branch", f.branches[0],
                   "--worktree", str(f.worktrees[0])], cwd=f.worktrees[0], allowed=None,
                  env={"UAK_AGENT": "agent-1", "UAK_REMOTE": "team/origin", "UAK_NOW": "1000000"})
    expect(other.returncode != 0 and "plan/x" in other.stderr and "plan/other" not in other.stderr,
           "a slash in the remote name must not hide plan/x: " + other.stderr)
    # A locally cached old tip must not be reported after the remote branch moves on.
    tasks.write_text(plan, encoding="utf-8")
    r.g(f.seed, "commit", "-qam", "Withdraw the draft")
    r.g(f.seed, "push", "-q", "origin", "HEAD:refs/heads/plan/x")
    expect("plan/x" not in missing(f), "a stale tracking branch was reported")
    return "only a current fetched remote tip with the exact task ID"


TESTS = [plan_channel_main_is_always_said, the_branch_that_holds_it_is_named]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", choices=[test.__name__ for test in TESTS])
    args = parser.parse_args()
    failed = 0
    with tempfile.TemporaryDirectory(prefix="uak-plan-main-note-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        for test in TESTS:
            if args.case and args.case != test.__name__:
                continue
            try:
                print("PASS %s (%s)" % (test.__name__, test(runner)))
            except Exception as exc:  # noqa: BLE001
                failed += 1
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:2500]))
    print("PLAN_CHANNEL_MAIN_NOTE_RESULT %s failed=%d" % ("FAIL" if failed else "PASS", failed))
    return int(bool(failed))


if __name__ == "__main__":
    raise SystemExit(main())
