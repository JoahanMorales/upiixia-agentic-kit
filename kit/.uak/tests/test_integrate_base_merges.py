#!/usr/bin/env python3
"""UAK-358: `integrate` of work that reached main outside the gate, when the approved SHA is followed by merges of main.
Those merges need no new review (AGENTS.md section 4.7), so the record has no `Unreviewed: yes`, nobody is asked for a review
after the merge, and the commits main already had are never named as unreviewed. What nobody reviewed still is: a commit of
the task after the approval, a change made inside the merge commit, a conflict resolved by hand, a merge of another branch.
Real Git, a local bare remote; the fixtures of test_integrate_outside."""
import argparse
import os
import re
import tempfile
import time
from pathlib import Path

from test_hack import Runner, expect, resolve_binary
from test_integrate_outside import approve, commit_file, fx, integrate, record, seed, seed_pull, squash_into_main, task_in_review
from test_integrate_unreviewed import marathon

NAMED = re.compile(r"NOTE integrate HACK-001: (\d+) commits? after the approved SHA (?:is|are) on main without a review: (.*)")


def approved(r, name):
    """HACK-001 in REVIEW, its first commit approved by agent-2."""
    f = fx(r, name)
    f.sha = task_in_review(r, f)
    approve(r, f, "HACK-001", f.sha)
    return f


def main_gets(r, f, rel, text, msg):
    """Another task's commit lands on main."""
    seed_pull(r, f)
    commit_file(r, f.seed, rel, text, msg)
    seed(r, f, "push", "-q", "origin", "main")


def take_main(r, f, *args):
    w = f.worktrees[0]
    r.g(w, "fetch", "-q", "origin")
    r.g(w, "merge", "-q", "--no-ff", "--no-edit", *args, "origin/main")


def push(r, f):
    r.g(f.worktrees[0], "push", "-q", "origin", f.branches[0])


def land(r, f, how):
    """The pull request is merged on the forge: a squash main then moves past, or a merge commit."""
    if how == "squash":
        squash_into_main(r, f, f.branches[0], msg="HACK-001: the work (#1)", also=("docs/later.txt", "after the squash\n"))
    else:
        seed_pull(r, f)
        seed(r, f, "merge", "-q", "--no-ff", "-m", "Merge pull request #1", "origin/" + f.branches[0])
        seed(r, f, "push", "-q", "origin", "main")


def back_to_claimed(r, f):
    """The record says CLAIMED again, its approval kept: a merge commit is then read on the outside path too."""
    work = r.scratch / ("ibm-claims-" + f.base.name)
    r.g(r.scratch, "clone", "-q", "-b", "claims", str(f.remote), str(work))
    path = work / "tasks" / "HACK-001.md"
    text = path.read_text(encoding="utf-8")
    expect("State: REVIEW\n" in text, "the record: " + text)
    path.write_text(text.replace("State: REVIEW\n", "State: CLAIMED\n"), encoding="utf-8")
    r.g(work, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-qam", "claimed again")
    r.g(work, "push", "-q", "origin", "claims")


def recorded(f, agent=1):
    out = integrate(f, agent=agent)
    text = out.stdout + out.stderr
    expect(out.returncode == 0, "recorded: rc %d %s" % (out.returncode, text[-700:]))
    rec = record(f, "HACK-001")
    expect("State: INTEGRATED" in rec, "record: " + rec)
    found = NAMED.search(text)
    names = found.group(2).split("; ") if found else []
    expect(not found or int(found.group(1)) == len(names), "the count is the list's: " + text)
    return rec, text, [n.split(" ", 1)[1] for n in names]


def offers(f):
    """Messages that ask for a review after the merge (agent-1 records it, so agent-2 can be asked)."""
    return [line for line in f.show("inbox/log.md").splitlines() if "The work of HACK-001 was merged without a review" in line]


def reviewed(f, agent=1, why=""):
    rec, text, names = recorded(f, agent)
    expect("Integrated-Outside: yes" in rec and "Approval: agent-2@" + f.sha[:7] in rec, why + ": the outside path, its approval kept: " + rec)
    expect("Unreviewed" not in rec and "without a review" not in text, why + ": only merges of main after the approval: " + rec + text)
    expect(not names and not offers(f), "%s: nothing named, no review asked: %r %r" % (why, names, offers(f)))


def unreviewed(f, want, agent=1, why=""):
    rec, text, names = recorded(f, agent)
    expect("Unreviewed: yes" in rec, why + ": work nobody reviewed: " + rec + text)
    expect(names == want, "%s: named %r, wanted %r" % (why, names, want))
    return rec


def a_base_merge_after_the_approval_is_not_unreviewed(r):
    for mode in ("sprint", "marathon"):
        f = approved(r, "ibm-" + mode)
        if mode == "marathon":
            marathon(r, f)
        for n in ("a", "b"):  # two merges of main, each with another task's commit
            main_gets(r, f, "docs/%s.txt" % n, n + "\n", "HACK-009: other work " + n)
            take_main(r, f)
        push(r, f)
        land(r, f, "squash")
        reviewed(f, agent=0, why=mode)
    return "sprint and marathon"


def a_merge_commit_on_main_counts_the_same(r):
    f = approved(r, "ibm-ancestry")
    main_gets(r, f, "docs/a.txt", "a\n", "HACK-009: other work")
    take_main(r, f)
    push(r, f)
    back_to_claimed(r, f)
    land(r, f, "merge")
    landed = r.g(f.seed, "rev-parse", "HEAD").stdout.strip()
    main_gets(r, f, "docs/b.txt", "b\n", "HACK-009: after the merge")
    reviewed(f, agent=0, why="a merge commit")
    expect("Merge-Commit: " + landed in record(f, "HACK-001"), "main is read as it is again afterwards: " + record(f, "HACK-001"))
    return "ancestry"


def the_bases_commits_are_not_named(r):
    for how in ("merge", "squash"):
        f = approved(r, "ibm-names-" + how)
        main_gets(r, f, "docs/a.txt", "a\n", "HACK-009: other work")
        take_main(r, f)
        commit_file(r, f.worktrees[0], "src/one.txt", "polished\n", "HACK-001: after the approval")
        main_gets(r, f, "docs/b.txt", "b\n", "HACK-009: more other work")
        take_main(r, f)
        push(r, f)
        land(r, f, how)
        unreviewed(f, ["HACK-001: after the approval"], why=how)
    return "merge commit and squash"


def a_task_commit_after_the_approval_still_is(r):
    f = approved(r, "ibm-task-commit")
    commit_file(r, f.worktrees[0], "src/one.txt", "polished\n", "HACK-001: after the approval")
    commit_file(r, f.worktrees[0], "src/two.txt", "more\n", "HACK-001: one more")
    push(r, f)
    land(r, f, "squash")
    unreviewed(f, ["HACK-001: one more", "HACK-001: after the approval"], agent=0, why="squash")
    expect(offers(f), "agent-2 is asked for a review after the merge: " + f.show("inbox/log.md"))
    return "named"


def each_of_two_landings_is_named(r):
    f = approved(r, "ibm-two-landings")
    commit_file(r, f.worktrees[0], "src/one.txt", "polished\n", "HACK-001: first landing")
    push(r, f)
    land(r, f, "merge")
    main_gets(r, f, "docs/a.txt", "a\n", "HACK-009: between the two")
    take_main(r, f)
    commit_file(r, f.worktrees[0], "src/two.txt", "more\n", "HACK-001: second landing")
    push(r, f)
    land(r, f, "merge")
    unreviewed(f, ["HACK-001: second landing", "HACK-001: first landing"], why="two landings")
    return "both"


def a_change_inside_the_merge_is_unreviewed(r):
    f = approved(r, "ibm-evil")
    main_gets(r, f, "docs/a.txt", "a\n", "HACK-009: other work")
    take_main(r, f, "--no-commit")
    w = f.worktrees[0]
    (w / "src" / "evil.txt").write_text("never reviewed\n", encoding="utf-8")
    r.g(w, "add", "src/evil.txt")
    r.g(w, "commit", "-q", "-m", "Merge main, and a change")
    push(r, f)
    land(r, f, "squash")
    unreviewed(f, ["Merge main, and a change"], why="a change inside the merge")
    return "the merge is named"


def a_conflict_resolved_by_hand_is_unreviewed(r):
    f = approved(r, "ibm-conflict")
    main_gets(r, f, "src/one.txt", "main's words\n", "HACK-009: the same file")
    w = f.worktrees[0]
    r.g(w, "fetch", "-q", "origin")
    r.g(w, "merge", "-q", "--no-edit", "origin/main", allowed=(1,))
    (w / "src" / "one.txt").write_text("by hand\n", encoding="utf-8")
    r.g(w, "add", "src/one.txt")
    r.g(w, "commit", "-q", "-m", "Merge main, resolved by hand")
    push(r, f)
    land(r, f, "squash")
    unreviewed(f, ["Merge main, resolved by hand"], why="a conflict resolved by hand")
    return "the merge is named"


def another_branch(r, f):
    """The owner merges a branch that is not on main into the task's branch after the approval."""
    w = f.worktrees[0]
    r.g(w, "checkout", "-q", "-b", "feat/other", "origin/main")
    commit_file(r, w, "src/other.txt", "nobody reviewed this\n", "OTHER: not reviewed")
    r.g(w, "push", "-q", "origin", "feat/other")
    r.g(w, "checkout", "-q", f.branches[0])
    r.g(w, "merge", "-q", "--no-ff", "-m", "Merge feat/other", "feat/other")
    push(r, f)


def a_merge_of_another_branch_is_unreviewed(r):
    want = ["Merge feat/other", "OTHER: not reviewed"]
    # Merged with the task, that branch is in main's history too: main as it was before the merge is what tells.
    f = approved(r, "ibm-other-merge")
    another_branch(r, f)
    back_to_claimed(r, f)
    land(r, f, "merge")
    unreviewed(f, want, agent=0, why="landed by the merge of the task")
    # A squash of the task, and the other branch merged on its own afterwards.
    f = approved(r, "ibm-other-squash")
    another_branch(r, f)
    land(r, f, "squash")
    seed(r, f, "merge", "-q", "--no-ff", "-m", "Merge feat/other", "origin/feat/other")
    seed(r, f, "push", "-q", "origin", "main")
    unreviewed(f, want, why="landed on its own after the squash")
    return "both ways"


def an_approved_ancestor_with_a_base_merge_is_reviewed(r):
    # The approved SHA is on main, and the branch then took main and has a commit that is not there (UAK-092).
    f = approved(r, "ibm-ancestor")
    land(r, f, "merge")
    main_gets(r, f, "docs/a.txt", "a\n", "HACK-009: other work")
    take_main(r, f)
    commit_file(r, f.worktrees[0], "src/extra.txt", "not on main\n", "HACK-001: a leftover")
    push(r, f)
    rec, text, names = recorded(f)
    expect("Reviewer: agent-2" in rec and "Unreviewed" not in rec and not names, "main's own commits are no unreviewed work: %r %s %s" % (names, rec, text))
    expect("not on main" in text and "HACK-001: a leftover" in text, "the leftover is still named: " + text)
    return "Reviewer kept"


def merged(r, f, ref, msg="Merge x"):
    seed_pull(r, f)
    seed(r, f, "merge", "-q", "--no-ff", "-m", msg, ref)
    seed(r, f, "push", "-q", "origin", "main")


def squashed(r, f, msg, extra=None):
    """The squash of the task's branch, with its subject; extra: a file it holds and the branch does not."""
    seed_pull(r, f)
    seed(r, f, "merge", "--squash", "-q", "origin/" + f.branches[0])
    if extra:
        (Path(f.seed) / extra).write_text("extra\n", encoding="utf-8")
        seed(r, f, "add", extra)
    seed(r, f, "commit", "-q", "-m", msg)
    seed(r, f, "push", "-q", "origin", "main")


def side(r, f):
    """A later commit of the task on a branch of its own, merged into main first."""
    w = f.worktrees[0]
    r.g(w, "checkout", "-q", "-b", "feat/side")
    commit_file(r, w, "src/x.txt", "x\n", "HACK-001: x, not reviewed")
    r.g(w, "push", "-q", "origin", "feat/side")
    r.g(w, "checkout", "-q", f.branches[0])
    merged(r, f, "origin/feat/side", "Merge side")


UNPROVEN = "nothing proves that what landed on main is the approved work"


def a_squash_that_does_not_name_the_task_proves_nothing(r):
    want = ["Merge feat/other", "OTHER: not reviewed"]
    for later in ("", "HACK-001: changelog"):
        # The other branch lands later: main as it is now is not main as it was.
        f = approved(r, "ibm-unnamed-%d" % bool(later))
        another_branch(r, f)
        main_gets(r, f, "docs/a.txt", "a\n", "HACK-009: other work")
        squashed(r, f, "Squashed commit of the following:")
        merged(r, f, "origin/feat/other")
        if later:
            main_gets(r, f, "docs/b.txt", "b\n", later)
        unreviewed(f, want, agent=0, why="later: " + later)
    # Only merges of main, but no commit says which one was the landing.
    f = approved(r, "ibm-unnamed-clean")
    main_gets(r, f, "docs/a.txt", "a\n", "HACK-009: other work")
    take_main(r, f)
    push(r, f)
    squashed(r, f, "Squashed commit of the following:")
    main_gets(r, f, "docs/b.txt", "b\n", "HACK-009: main moves on")  # else main is the tip's tree: the gated path
    unreviewed(f, [], agent=0, why="no name")
    return "three shapes"


def two_commits_that_name_the_task_prove_nothing(r):
    f = approved(r, "ibm-two-names")
    main_gets(r, f, "docs/a.txt", "a\n", "HACK-009: other work")
    take_main(r, f)
    push(r, f)
    squashed(r, f, "HACK-001: the work")
    main_gets(r, f, "docs/b.txt", "b\n", "HACK-001: changelog")
    unreviewed(f, [], agent=0, why="two candidates")
    return "which one is not guessed"


def a_commit_of_the_task_that_landed_apart_is_unreviewed(r):
    w = lambda f: f.worktrees[0]  # noqa: E731
    f = approved(r, "ibm-apart")
    side(r, f)
    r.g(w(f), "merge", "-q", "--no-ff", "-m", "Merge side here", "feat/side")
    push(r, f)
    back_to_claimed(r, f)
    land(r, f, "merge")
    unreviewed(f, ["Merge side here", "HACK-001: x, not reviewed"], agent=0, why="its branch merged")
    # The branch took main, with that commit in it: a clean merge of the base, and still the task's own work.
    f = approved(r, "ibm-apart-main")
    side(r, f)
    take_main(r, f)
    push(r, f)
    back_to_claimed(r, f)
    land(r, f, "merge")
    unreviewed(f, ["HACK-001: x, not reviewed"], agent=0, why="with main")
    return "both ways"


def another_branch_that_reached_main_first_is_unreviewed(r):
    for take in (False, True):
        f = approved(r, "ibm-first-%d" % take)
        another_branch(r, f)
        merged(r, f, "origin/feat/other")
        if take:
            take_main(r, f)
            push(r, f)
        back_to_claimed(r, f)
        land(r, f, "merge")
        # Its commit was on main before this task's merge: it is that branch's work, and the merge is this task's.
        unreviewed(f, ["Merge feat/other"], agent=0, why="main taken: %s" % take)
    return "with and without main taken after"


def a_landing_with_more_is_unreviewed(r):
    # leftover: a last commit that is not on main, so the task is recorded at its approved SHA.
    for how in ("squash", "merge", "leftover"):
        f = approved(r, "ibm-more-" + how)
        main_gets(r, f, "docs/a.txt", "a\n", "HACK-009: other work")
        take_main(r, f)
        push(r, f)
        if how == "squash":
            squashed(r, f, "HACK-001: the work", extra="src/evil.txt")
        else:
            if how == "merge":
                back_to_claimed(r, f)
            seed_pull(r, f)
            seed(r, f, "merge", "-q", "--no-ff", "--no-commit", "origin/" + f.branches[0])
            (Path(f.seed) / "src" / "evil.txt").write_text("extra\n", encoding="utf-8")
            seed(r, f, "add", "src/evil.txt")
            seed(r, f, "commit", "-q", "-m", "Merge pull request #1")
            seed(r, f, "push", "-q", "origin", "main")
        if how == "leftover":
            commit_file(r, f.worktrees[0], "src/extra.txt", "not on main\n", "HACK-001: a leftover")
            push(r, f)
        out = integrate(f, agent=0)
        text, rec = out.stdout + out.stderr, record(f, "HACK-001")
        expect(out.returncode == 0 and "Unreviewed: yes" in rec and UNPROVEN in text and not NAMED.search(text), how + ": " + rec + text)
    return "squash, merge commit, leftover"


def a_branch_pushed_as_main_is_unreviewed(r):
    f = approved(r, "ibm-ff")
    commit_file(r, f.worktrees[0], "src/one.txt", "polished\n", "polish the work")
    push(r, f)
    back_to_claimed(r, f)
    seed_pull(r, f)
    seed(r, f, "merge", "-q", "--ff-only", "origin/" + f.branches[0])
    seed(r, f, "push", "-q", "origin", "main")
    unreviewed(f, ["polish the work"], agent=0, why="no merge commit")
    return "named"


def clean_parts_between_other_tasks_are_reviewed(r):
    f = approved(r, "ibm-parts")
    main_gets(r, f, "docs/a.txt", "a\n", "HACK-009: before")
    take_main(r, f)
    push(r, f)
    back_to_claimed(r, f)
    main_gets(r, f, "docs/b.txt", "b\n", "docs: plan HACK-001 and others")
    land(r, f, "merge")
    main_gets(r, f, "docs/c.txt", "c\n", "HACK-009: between")
    take_main(r, f)
    push(r, f)
    main_gets(r, f, "docs/d.txt", "d\n", "HACK-009: before the second")
    land(r, f, "merge")
    main_gets(r, f, "docs/e.txt", "e\n", "HACK-009: after")
    reviewed(f, agent=0, why="two clean parts")
    return "two parts"


TESTS = [a_base_merge_after_the_approval_is_not_unreviewed, a_merge_commit_on_main_counts_the_same,
         the_bases_commits_are_not_named, a_task_commit_after_the_approval_still_is, each_of_two_landings_is_named,
         a_change_inside_the_merge_is_unreviewed, a_conflict_resolved_by_hand_is_unreviewed,
         a_merge_of_another_branch_is_unreviewed, an_approved_ancestor_with_a_base_merge_is_reviewed,
         a_squash_that_does_not_name_the_task_proves_nothing, two_commits_that_name_the_task_prove_nothing,
         a_commit_of_the_task_that_landed_apart_is_unreviewed, another_branch_that_reached_main_first_is_unreviewed,
         a_landing_with_more_is_unreviewed, a_branch_pushed_as_main_is_unreviewed,
         clean_parts_between_other_tasks_are_reviewed]


# Windows runs the three cases of the acceptance: the others ask Git the same questions there, and a file of all these
# fixtures takes over ten minutes on it (test_ci_shards keeps every Windows shard under its limit).
WINDOWS = TESTS[:1] + TESTS[2:4]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append", choices=[t.__name__ for t in TESTS])
    args = parser.parse_args()
    failed = 0
    with tempfile.TemporaryDirectory(prefix="uak-integrate-base-merges-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        for test in TESTS:
            if args.case and test.__name__ not in args.case:
                continue
            if os.name == "nt" and test not in WINDOWS and not args.case:
                print("SKIP %s (Windows: only the cases of the acceptance, for time)" % test.__name__)
                continue
            started = time.monotonic()
            try:
                print("PASS %s (%s, %.1fs)" % (test.__name__, test(runner), time.monotonic() - started), flush=True)
            except Exception as exc:  # noqa: BLE001
                failed += 1
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:1800]), flush=True)
    print("INTEGRATE_BASE_MERGES_RESULT %s failed=%d" % ("FAIL" if failed else "PASS", failed))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
