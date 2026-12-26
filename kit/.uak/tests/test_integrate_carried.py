#!/usr/bin/env python3
"""What reached main with an approved task and was not in its approved commit is named as unreviewed on the gated path too (a
task in REVIEW, landed with a merge commit): another branch merged into the task's after the approval, commits of a branch
deleted since, a change by hand inside the merge commit on main. Before, `integrate` read the approval against main as it is
after the merge, where all of that is main's history, and recorded `Reviewer: NAME` with no `Unreviewed`. An approved task
followed by merges of main only is recorded as before. Real Git, a local bare remote; the fixtures of
test_integrate_base_merges."""
import argparse
import os
import re
import tempfile
import time
from pathlib import Path

from test_hack import Runner, expect, resolve_binary
from test_integrate_base_merges import NAMED, Shape, approved, land, main_gets, push, recorded, take_main
from test_integrate_outside import approve, commit_file, integrate, integrate_human, record, seed, seed_pull
from test_integrate_unreviewed import marathon

OTHER = ["OTHER: not reviewed"]  # commits only: a merge commit is named when a person changed it
HAND = re.compile(r"NOTE integrate HACK-001: (?:in the history of main and not what Git makes of its parents by itself|"
                  r"on main in one commit with files that the approved commit does not have)[^:]*: (.*)")


def main_head(r, f):
    return r.g(f.seed, "rev-parse", "HEAD").stdout.strip()


def another_branch(r, f):
    """Somebody's branch, on no base, merged into the task's branch after the approval."""
    w = f.worktrees[0]
    r.g(w, "fetch", "-q", "origin")
    r.g(w, "checkout", "-q", "-b", "feat/other", "origin/main")
    commit_file(r, w, "src/other.txt", "other\n", "OTHER: not reviewed")
    r.g(w, "checkout", "-q", f.branches[0])
    r.g(w, "merge", "-q", "--no-ff", "-m", "Merge feat/other", "feat/other")
    push(r, f)


def older(f, want, hand=(), agent=1, why=""):
    """The row "an approval of an older SHA": the approval kept, nobody credited as the reviewer, the rest named: the commits,
    and the merges on main that a person changed (hand)."""
    rec, text, names = recorded(f, agent)
    found = HAND.search(text)
    merges = [n.split(" ", 1)[1] for n in found.group(1).split("; ")] if found else []
    expect(names == want and merges == list(hand), "%s: named %r and %r, wanted %r and %r: %s" % (why, names, merges, want, hand, text))
    expect("Unreviewed: yes" in rec, why + ": work nobody reviewed: " + rec + text)
    expect("Integrated-Outside: yes" in rec and "Approval: agent-2@" + f.sha[:7] in rec and "Reviewer:" not in rec, why + ": " + rec)


def credited(f, why):
    rec, text, names = recorded(f)
    expect("Reviewer: agent-2" in rec and "Integration-Proof: ancestry" in rec, why + ": the reviewer is credited: " + rec + text)
    for word in ("Unreviewed", "Integrated-Outside", "Approval", "Recorded-By"):
        expect(word + ":" not in rec, "%s: no %s: %s" % (why, word, rec))
    expect(not names and "NOTE integrate" not in text and "without a review" not in text, why + ": nothing named: " + text)


def by_hand(r, f, rel, text, conflict=False):
    """main takes the branch with a merge commit that a person changed, or resolved, before the commit."""
    seed_pull(r, f)
    seed_merge = ("merge", "-q", "--no-ff", "--no-commit", "origin/" + f.branches[0])
    if conflict:
        r.g(f.seed, *seed_merge, allowed=(1,))
    else:
        seed(r, f, *seed_merge)
    commit_file(r, f.seed, rel, text, "Merge pull request #1")
    seed(r, f, "push", "-q", "origin", "main")


def another_branch_merged_after_the_approval_is_named(r):
    f = approved(r, "ic-other")
    another_branch(r, f)
    land(r, f)
    main_gets(r, f, "docs/later.txt", "later\n", "HACK-009: after the merge")
    older(f, OTHER, why="sprint")
    f = approved(r, "ic-other-marathon")
    marathon(r, f)
    another_branch(r, f)
    land(r, f)
    out = integrate(f)
    expect(out.returncode == 3 and "marathon mode" in out.stderr, "marathon: an agent is refused: %d %s" % (out.returncode, out.stdout + out.stderr))
    expect("State: REVIEW" in record(f, "HACK-001"), "nothing recorded: " + record(f, "HACK-001"))
    out = integrate_human(r, f)
    rec = record(f, "HACK-001")
    expect(out.returncode == 0 and "Unreviewed: yes" in rec and "Recorded-By: boss" in rec and "Reviewer:" not in rec, "a human with a reason: " + out.stderr + rec)
    expect("recorded INTEGRATED without a review by boss" in f.show("DECISIONS.md"), "the reason is kept")
    return "sprint and marathon"


def naming_the_commit_credits_nobody(r):
    f = approved(r, "ic-named")
    another_branch(r, f)
    land(r, f)
    merged = main_head(r, f)
    out = f.hack(0, "done", "HACK-001", "--integrated", merged, "--pr", "https://example.invalid/pull/1", "--evidence", "x", now=1000090, allowed=None)
    expect(out.returncode == 3 and "nobody reviewed the rest" in out.stderr, "done --integrated: %d %s" % (out.returncode, out.stdout + out.stderr))
    expect("State: REVIEW" in record(f, "HACK-001"), "done recorded nothing: " + record(f, "HACK-001"))
    # What `uak land` runs once the forge has merged: a human, the commit, a reason.
    out = r.run([r.bash, ".uak/bin/uak", "integrate", "HACK-001", "--integrated", merged, "--reason", "landed"], cwd=f.clones[0], env={
        "UAK_AGENT": "", "UAK_HUMAN": "boss", "UAK_NOW": "1000100", "UAK_REMOTE": "origin"}, allowed=None)
    rec = record(f, "HACK-001")
    expect(out.returncode == 0 and "Unreviewed: yes" in rec and "Reviewer:" not in rec, "integrate --integrated: " + out.stdout + out.stderr + rec)
    expect("OTHER: not reviewed" in out.stdout, "named: " + out.stdout)
    return "done refuses, integrate names it"


def a_merge_waits_for_a_review_of_the_new_tip(r):
    f = approved(r, "ic-gate")
    another_branch(r, f)
    out = f.hack(0, "merge", "HACK-001", now=1000100, allowed=None)
    expect(out.returncode == 3 and "MERGE_WAIT" in out.stdout + out.stderr, "uak merge: %d %s" % (out.returncode, out.stdout + out.stderr))
    return "MERGE_WAIT"


def commits_of_a_deleted_branch_are_named(r):
    f = approved(r, "ic-deleted")
    commit_file(r, f.worktrees[0], "src/late.txt", "late\n", "HACK-001: after the approval")
    push(r, f)
    land(r, f)
    r.g(f.seed, "push", "-q", "origin", "--delete", f.branches[0])
    w = f.worktrees[0]
    w.rename(w.with_name(w.name + "-gone"))  # the owner's worktree is on another machine: only the record's Task-Tip is left
    older(f, ["HACK-001: after the approval"], why="the branch is deleted")
    return "named"


def a_change_inside_the_merge_on_main_is_named(r):
    f = approved(r, "ic-hand")
    by_hand(r, f, "src/evil.txt", "never reviewed\n")
    older(f, [], ["Merge pull request #1"], why="a file added in the merge")
    f = approved(r, "ic-hand-conflict")
    main_gets(r, f, "src/one.txt", "main's words\n", "HACK-009: the same file")
    by_hand(r, f, "src/one.txt", "by hand\n", conflict=True)
    older(f, [], ["Merge pull request #1"], why="a conflict resolved by hand")
    return "added and resolved"


def each_landing_is_read(r):
    # The approved commit landed with a change by hand, and the branch then took another branch and landed again.
    f = approved(r, "ic-twice")
    by_hand(r, f, "src/evil.txt", "never reviewed\n")
    another_branch(r, f)
    land(r, f)
    older(f, OTHER, ["Merge pull request #1"], why="two landings")
    return "both"


def an_approved_task_is_recorded_as_before(r):
    # Merges of main after the approval, and a file that both sides changed, which Git merges by itself.
    f = approved(r, "ic-plain")
    text = "".join("line %d\n" % n for n in range(1, 30))
    main_gets(r, f, "docs/both.txt", text, "HACK-009: a file")
    take_main(r, f)
    push(r, f)
    land(r, f)
    credited(f, "a merge of main after the approval")
    f = approved(r, "ic-both")
    main_gets(r, f, "src/both.txt", text, "HACK-009: a file")
    take_main(r, f)
    commit_file(r, f.worktrees[0], "src/both.txt", text.replace("line 2\n", "the task's line\n"), "HACK-001: a line of it")
    push(r, f)
    f.sha = r.g(f.worktrees[0], "rev-parse", "HEAD").stdout.strip()
    approve(r, f, "HACK-001", f.sha)
    main_gets(r, f, "src/both.txt", text.replace("line 25\n", "main's line\n"), "HACK-009: the same file")
    land(r, f)
    merged = (f.seed / "src/both.txt").read_text(encoding="utf-8")
    expect("the task's line" in merged and "main's line" in merged, "Git merged both: " + merged)
    credited(f, "both sides changed one file")
    return "credited"


def a_branch_moved_to_main_after_its_merge_is_credited(r):
    # "Merge on GitHub, then pull main": the tip is a commit of main itself, the merge of the task or a later one.
    f = approved(r, "ic-pulled")
    main_gets(r, f, "docs/a.txt", "a\n", "HACK-009: other work")
    land(r, f)
    seed(r, f, "checkout", "-q", "-b", "feat/later")
    commit_file(r, f.seed, "docs/b.txt", "b\n", "HACK-009: more")
    seed(r, f, "checkout", "-q", "main")
    seed(r, f, "merge", "-q", "--no-ff", "-m", "Merge pull request #9", "feat/later")
    seed(r, f, "push", "-q", "origin", "main")
    w = f.worktrees[0]
    r.g(w, "fetch", "-q", "origin")
    r.g(w, "merge", "-q", "--ff-only", "origin/main")
    push(r, f)
    credited(f, "the branch is main now")
    return "credited"


ASK = r"""set -u; set -o pipefail
UAK_BIN=$1 TX=$2 TXROOT=$3 ID=HACK-001 BASE=main PR_URL=https://example.invalid/pull/1 BACKLOG=$3/TASKS.md
. "$UAK_BIN/lib/core.sh"; . "$UAK_BIN/lib/review-merge.sh"; . "$UAK_BIN/lib/done.sh"
printf '## HACK-00%s A task\n' 1 9 > "$BACKLOG"
mkdir "$TX/tasks"; : > "$TX/tasks/HACK-002.md"
say() { printf 'SAY %s\n' "$*"; }
declare -F integrate_name_landed > /dev/null || { echo "done.sh does not tell what landed"; exit 0; }
# A Git from 2.38 on where the two sides conflict: it prints the tree, with the marks in it, and fails.
[ -z "${NEW_GIT:-}" ] || git() { case " $* " in *' merge-tree -h '*) echo --write-tree;; *' merge-tree --write-tree '*) echo "$NEW_GIT"; return 1;; *) command git "$@";; esac; }
integrate_name_landed "$4" "$5"
printf 'CARRIED=%s\n' "$INT_CARRIED"
"""
CREDITED = "credited"
PR = "Merge pull request #1"
TASK_IN_TRAIN = "Merge PR #1 (HACK-001) into the train 1"


# One history a function: what was approved is s.sha; it returns the tip asked about (the branch's, or the approved commit when the
# branch was deleted) and what the record must say: CREDITED, or (the commits named, the merges and squashes named).
def late(s, rel="src/late.txt", msg="HACK-001: after the approval"):
    s.task()
    return s.commit(rel, msg)


def train(s, *refs, msg="Merge pull request #9 from someone/train/1", own=True):
    """The refs (branch, subject) enter a train branch one by one, and main takes the train with a merge commit."""
    s.git("checkout", "-q", "-b", "train", "main")
    for ref, subject in refs:
        s.merge(ref, msg=subject)
    if own:
        s.commit("docs/known.txt", "chore: known files and the measured time of HACK-001 for the train 1")
    s.main("docs/b.txt")
    s.land(ref="train", msg=msg)


def octopus(s, *refs, msg="Merge branches"):
    s.main("docs/b.txt")
    s.git("checkout", "-q", "main")
    s.git("merge", "-q", "--no-ff", "-m", msg, *refs)


def second_task(s, at="main"):
    s.branch("feat/hack-002", "src/two.txt", "HACK-002: the work", at=at)


def row_plain_merge(s):
    s.main("docs/a.txt")
    s.land()
    return s.sha, CREDITED


def row_fast_forward(s):
    s.git("checkout", "-q", "main")
    s.git("merge", "-q", "--ff-only", "feat/hack-001")
    s.commit("docs/a.txt", "HACK-009: other work")
    s.branch("feat/more", "docs/m.txt", "polish the docs", at=s.sha)
    s.land(ref="feat/more", msg="Merge pull request #8")
    return s.sha, CREDITED


def row_fast_forward_of_a_late_commit(s):
    late(s)
    s.git("checkout", "-q", "main")
    s.git("merge", "-q", "--ff-only", "feat/hack-001")
    return s.sha, (["HACK-001: after the approval"], [])


def row_squash(s):
    s.main("docs/a.txt")
    s.squash("The work (#1)")
    s.commit("docs/b.txt", "HACK-009: follows HACK-001")
    return s.sha, CREDITED


def row_squash_after_another_task_with_the_same_file(s):
    late(s, "src/__init__.py", "HACK-001: a package")
    s.sha = s.git("rev-parse", "HEAD")
    s.git("checkout", "-q", "main")
    (s.dir / "src").mkdir(exist_ok=True)
    (s.dir / "src/__init__.py").write_text("src/__init__.py\n", encoding="utf-8")
    s.git("add", "src/__init__.py")
    s.commit("src/nine.txt", "HACK-009: its work")
    s.squash("HACK-001: the work")
    return s.sha, CREDITED


def row_squash_with_more(s):
    s.squash("HACK-001: the work (#1)", extra="src/evil.txt")
    s.commit("docs/b.txt", "HACK-009: after")
    return s.sha, ([], ["HACK-001: the work (#1)"])


def row_squash_of_a_late_commit(s):
    late(s)
    s.squash("HACK-001: the work (#1)")
    return s.sha, ([], ["HACK-001: the work (#1)"])


def row_squash_in_a_train_with_a_change_in_its_merge(s):
    s.git("checkout", "-q", "-b", "train", "main")
    s.git("merge", "-q", "--squash", "feat/hack-001")
    s.git("commit", "-q", "-m", "HACK-001: the work (#1)")
    s.main("docs/b.txt")
    s.land(ref="train", msg="Merge train 1")
    s.amend("src/evil.txt")
    return s.sha, ([], ["Merge train 1"])


def picked(s, *refs):
    s.main("docs/a.txt")
    s.git("checkout", "-q", "main")
    s.git("cherry-pick", *refs)


def row_rebase_and_merge(s):
    late(s, "src/tmp.txt", "HACK-001: a file that does not stay")
    s.git("rm", "-q", "src/tmp.txt")
    (s.dir / "src/one.txt").write_text("final\n", encoding="utf-8")
    s.git("commit", "-qam", "polish")
    s.sha = s.git("rev-parse", "HEAD")
    picked(s, "main..feat/hack-001")
    return s.sha, CREDITED


def row_rebase_and_merge_of_a_late_commit(s):
    late(s)
    picked(s, "main..feat/hack-001")
    return s.sha, (["HACK-001: after the approval"], [])


def row_cherry_pick_with_more(s):
    picked(s, s.sha)
    s.amend("src/evil.txt")
    return s.sha, ([], ["HACK-001: the work"])


def row_late_pick_of_the_same_file(s):
    s.commit("src/one.txt", "HACK-001: after the approval", "never read\n")
    s.main("docs/a.txt")
    s.git("checkout", "-q", "main")
    s.git("cherry-pick", s.sha, "feat/hack-001")
    return s.sha, (["HACK-001: after the approval"], [])


def row_train_of_one(s):
    train(s, ("feat/hack-001", TASK_IN_TRAIN))
    return s.sha, CREDITED


def row_train_of_several(s):
    second_task(s)
    train(s, ("feat/hack-001", TASK_IN_TRAIN), ("feat/hack-002", "Merge PR #2 (HACK-002) into the train 1"))
    return s.sha, CREDITED


def row_train_named_by_its_tasks(s):  # finding 2
    second_task(s)
    train(s, ("feat/hack-002", "Merge feat/hack-002"), ("feat/hack-001", "Merge feat/hack-001"), msg="Merge train 1 (HACK-001, HACK-002)")
    return s.sha, CREDITED


def row_train_of_trains(s):
    train(s, ("feat/hack-001", TASK_IN_TRAIN))
    s.git("reset", "-q", "--hard", "HEAD^1")
    s.git("checkout", "-q", "-b", "train2", "main")
    s.merge("train", msg="Merge the train 1 into the train 2")
    s.main("docs/c.txt")
    s.land(ref="train2", msg="Merge pull request #10")
    return s.sha, CREDITED


def row_train_started_on_the_task(s):
    second_task(s)
    s.git("checkout", "-q", "-b", "train", s.sha)
    s.merge("feat/hack-002", msg="Merge PR #2 (HACK-002) into the train 1")
    s.main("docs/b.txt")
    s.land(ref="train", msg="Merge train 1")
    return s.sha, CREDITED


def row_main_taken_before_the_approval(s):
    s.main("docs/a.txt")
    s.take()
    s.sha = s.git("rev-parse", "HEAD")
    s.land()
    return s.sha, CREDITED


def row_main_taken_after_the_approval(s):
    s.main("docs/a.txt")
    s.take()
    s.main("docs/b.txt")
    s.land()
    return s.git("rev-parse", "feat/hack-001"), CREDITED


def row_main_taken_and_the_branch_deleted(s):
    s.main("docs/a.txt")
    s.take()
    s.land()
    return s.sha, CREDITED


def row_main_taken_then_a_train(s):  # finding 1
    s.main("docs/a.txt")
    s.take()
    train(s, ("feat/hack-001", TASK_IN_TRAIN))
    return s.git("rev-parse", "feat/hack-001"), CREDITED


def row_main_taken_by_hand_then_a_train(s):
    s.main("docs/a.txt")
    s.take()
    s.amend("src/evil.txt")
    train(s, ("feat/hack-001", TASK_IN_TRAIN))
    return s.git("rev-parse", "feat/hack-001"), ([], ["Merge branch 'main' into feat/hack-001"])


def row_main_taken_and_pushed_as_main(s):  # the contract: unreviewed, all its commits named
    s.main("docs/a.txt")
    s.take()
    s.git("checkout", "-q", "main")
    s.git("merge", "-q", "--ff-only", "feat/hack-001")
    return s.git("rev-parse", "feat/hack-001"), (["HACK-009: other work"], [])


def row_moved_to_main_after_its_merge(s):  # "merge on GitHub, then pull main"
    s.main("docs/a.txt")
    s.land()
    s.task()
    s.git("merge", "-q", "--ff-only", "main")
    return s.git("rev-parse", "feat/hack-001"), CREDITED


def row_landed_in_parts(s):  # the contract too
    s.land()
    s.main("docs/b.txt")
    s.take()
    s.land(msg="Merge again")
    return s.git("rev-parse", "feat/hack-001"), (["HACK-009: other work"], [])


def row_octopus(s):
    second_task(s)
    octopus(s, "feat/hack-001", "feat/hack-002")
    return s.sha, CREDITED


def row_octopus_of_a_late_commit(s):  # finding 3c
    late(s)
    second_task(s)
    octopus(s, "feat/hack-002", "feat/hack-001", msg="Merge both")
    return s.sha, (["HACK-001: after the approval"], [])


def row_octopus_by_hand(s):
    second_task(s)
    octopus(s, "feat/hack-001", "feat/hack-002", msg="Merge both")
    s.amend("src/evil.txt")
    return s.sha, ([], ["Merge both"])


def row_second_merge_of_a_late_commit(s):  # finding 3d
    s.land()
    late(s)
    s.main("docs/b.txt")
    s.land(msg="Merge again")
    return s.sha, (["HACK-001: after the approval"], [])


def row_deleted_branch(s):
    late(s)
    s.land()
    return s.sha, (["HACK-001: after the approval"], [])


def row_deleted_branch_in_a_train(s):  # finding 3a, a subject that names no task
    late(s, msg="polish")
    train(s, ("feat/hack-001", "Merge a branch"))
    return s.sha, (["polish"], [])


def row_deleted_branch_with_another_task_in_it(s):
    second_task(s)
    s.merge("feat/hack-002", msg="Merge feat/hack-002")
    train(s, ("feat/hack-001", TASK_IN_TRAIN))
    return s.sha, (["HACK-002: the work"], [])


def row_another_branch_then_a_train(s):
    s.branch("feat/other", "src/other.txt", "OTHER: not reviewed")
    s.merge("feat/other", msg="Merge feat/other")
    train(s, ("feat/hack-001", TASK_IN_TRAIN))
    return s.git("rev-parse", "feat/hack-001"), (OTHER, [])


def row_another_branch_that_main_had(s):
    s.branch("feat/other", "src/other.txt", "OTHER: not reviewed")
    s.merge("feat/other", msg="Merge feat/other")
    s.land(ref="feat/other", msg="Merge other")
    s.land()
    return s.git("rev-parse", "feat/hack-001"), CREDITED


def row_a_task_built_on_this_one(s):
    second_task(s, at=s.sha)
    s.land(ref="feat/hack-002", msg="Merge pull request #2 (HACK-002)")
    return s.sha, CREDITED


def row_a_task_built_on_this_one_with_a_late_commit(s):
    late(s)
    second_task(s, at="feat/hack-001")
    s.land(ref="feat/hack-002", msg="Merge pull request #2 (HACK-002)")
    return s.sha, (["HACK-001: after the approval"], [])


def row_words_that_look_like_a_task(s):
    late(s, msg="read UTF-8 names")
    s.land(msg="Merge a branch")
    return s.sha, (["read UTF-8 names"], [])


def row_amended_tip(s):
    s.amend("src/evil.txt")
    s.land()
    return s.sha, ([], ["HACK-001: the work"])


def row_merge_by_hand(s):
    s.land()
    s.amend("src/evil.txt")
    return s.sha, ([], [PR])


def row_merge_by_hand_in_a_train(s):  # finding 3b
    s.git("checkout", "-q", "-b", "train", "main")
    s.merge("feat/hack-001", msg=TASK_IN_TRAIN)
    s.amend("src/evil.txt")
    s.main("docs/b.txt")
    s.land(ref="train", msg="Merge train 1")
    return s.sha, ([], [TASK_IN_TRAIN])


def row_train_landed_by_hand(s):
    train(s, ("feat/hack-001", TASK_IN_TRAIN), msg="Merge train 1")
    s.amend("src/evil.txt")
    return s.sha, ([], ["Merge train 1"])


def row_revert_and_more(s):
    s.git("revert", "--no-edit", "HEAD")
    late(s)
    s.land()
    return s.sha, (["HACK-001: after the approval", 'Revert "HACK-001: the work"'], [])


def row_reverted_on_main_later(s):
    s.land()
    s.git("revert", "--no-edit", "-m", "1", "HEAD")
    return s.sha, CREDITED


def row_a_follow_up_with_its_own_merge(s):
    s.land()
    s.branch("feat/again", "docs/more.txt", "HACK-001: more")
    s.land(ref="feat/again", msg="HACK-001: a follow-up")
    return s.sha, CREDITED


def row_another_merge_by_hand(s):  # the merge of another branch is not this task's to tell
    s.land()
    s.branch("feat/other", "src/other.txt", "OTHER: its own")
    s.land(ref="feat/other", msg="Merge pull request #7")
    s.amend("src/evil.txt")
    return s.sha, CREDITED


def one_side(s, side):
    """A conflict taken whole from one side: with the task's, main's words are gone and nobody is told."""
    s.main("src/one.txt", text="main's words\n")
    s.git("checkout", "-q", "main")
    s.merge("feat/hack-001", msg=PR, allowed=(1,))
    s.git("checkout", "-q", side, "src/one.txt")
    s.git("add", "src/one.txt")
    s.git("commit", "-q", "-m", PR)
    return s.sha, ([], [PR])


def row_conflict_taken_from_main(s):
    return one_side(s, "--ours")


def row_conflict_taken_from_the_task(s):
    return one_side(s, "--theirs")


def row_conflict_committed_with_its_marks(s):
    s.main("src/one.txt", text="main's words\n")
    s.git("checkout", "-q", "main")
    s.merge("feat/hack-001", msg=PR, allowed=(1,))
    s.git("commit", "-q", "-a", "-m", PR)
    s.env = {"NEW_GIT": s.git("rev-parse", "HEAD^{tree}")}
    return s.sha, ([], [PR])


def row_mains_file_put_back(s):
    s.main("docs/readme.txt", text="main's new text\n")
    s.land()
    (s.dir / "docs/readme.txt").write_text("docs/readme.txt\n", encoding="utf-8")
    s.git("commit", "-qa", "--amend", "--no-edit")
    return s.sha, ([], [PR])


def row_both_sides_changed_one_file(s):
    """What Git merges by itself, a rename included, in one merge of two parents and in one of three."""
    text = ["line %d" % n for n in range(1, 40)]
    s.git("checkout", "-q", "main")
    s.commit("docs/both.txt", "HACK-009: a file", "\n".join(text) + "\n")
    s.task()
    s.take()
    s.sha = s.commit("docs/both.txt", "HACK-001: a line", "\n".join(["mine"] + text[1:]) + "\n")
    s.git("checkout", "-q", "main")
    s.git("mv", "docs/both.txt", "docs/moved.txt")
    s.commit("docs/moved.txt", "HACK-009: the same file, moved", "\n".join(text[:-1] + ["main's"]) + "\n")
    s.branch("feat/hack-002", "docs/moved.txt", "HACK-002: a line", at="main")
    s.git("checkout", "-q", "feat/hack-002")
    s.commit("docs/moved.txt", "HACK-002: a line", "\n".join(text[:19] + ["two"] + text[20:-1] + ["main's"]) + "\n")
    s.git("checkout", "-q", "main")
    s.merge("feat/hack-001", msg=PR)
    got = (s.dir / "docs/moved.txt").read_text(encoding="utf-8")
    expect("mine" in got and "main's" in got, "Git merged both: " + got)
    s.merge("feat/hack-002", msg="Merge PR #2")
    return s.sha, CREDITED


def row_octopus_with_one_file(s):
    text = ["line %d" % n for n in range(1, 40)]
    s.git("checkout", "-q", "main")
    s.commit("docs/both.txt", "HACK-009: a file", "\n".join(text) + "\n")
    s.task()
    s.take()
    s.sha = s.commit("docs/both.txt", "HACK-001: a line", "\n".join(["mine"] + text[1:]) + "\n")
    s.git("checkout", "-q", "-b", "feat/hack-002", "main")
    s.commit("docs/both.txt", "HACK-002: a line", "\n".join(text[:-1] + ["two"]) + "\n")
    octopus(s, "feat/hack-001", "feat/hack-002")
    s.env = {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "merge.verifySignatures", "GIT_CONFIG_VALUE_0": "true"}
    return s.sha, CREDITED


def cut(s, commit, *gone):
    """The clone was cut at the commit: what is under it is not here."""
    (s.dir / ".git" / "shallow").write_text(commit + "\n", encoding="utf-8")
    for one in gone:
        (s.dir / ".git" / "objects" / one[:2] / one[2:]).unlink()


def row_a_clone_cut_under_the_task(s):
    root = s.git("rev-parse", "main")
    text = ["line %d" % n for n in range(1, 40)]
    s.git("checkout", "-q", "main")
    base = s.commit("docs/both.txt", "HACK-009: a file", "\n".join(text) + "\n")
    s.git("checkout", "-q", "-B", "feat/hack-001", "main")
    s.sha = s.commit("docs/both.txt", "HACK-001: a line", "\n".join(["mine"] + text[1:]) + "\n")
    s.main("docs/both.txt", text="\n".join(text[:-1] + ["main's"]) + "\n")
    s.land()
    s.git("reflog", "expire", "--expire=now", "--all")
    cut(s, base, root)
    return s.sha, CREDITED


def row_a_clone_cut_over_the_task(s):
    """The clone does not know that the commit of the second merge follows the approved one: nothing is proven."""
    s.land()
    x = late(s, msg="polish")
    s.main("docs/b.txt")
    s.land(msg="Merge again")
    cut(s, x)
    return s.sha, ([], [])


def row_union_of_the_project(s):
    """A file the project merges with both sides' lines (merge=union): no conflict, and nobody changed anything."""
    s.git("checkout", "-q", "main")
    s.commit(".gitattributes", "HACK-009: how", "docs/log.txt merge=union\n")
    s.commit("docs/log.txt", "HACK-009: a log", "start\n")
    s.task()
    s.take()
    s.sha = s.commit("docs/log.txt", "HACK-001: a line", "start\nmine\n")
    s.main("docs/log.txt", text="start\nmain's\n")
    s.land()
    home = s.dir.parent / (s.name + "-home")
    home.mkdir()
    (home / ".gitconfig").write_text("[merge]\n\tverifySignatures = true\n", encoding="utf-8")
    s.env = {"HOME": str(home), "GIT_CONFIG_GLOBAL": str(home / ".gitconfig")}
    return s.sha, CREDITED


def hidden(how):
    def build(s):
        """A change by hand in the merge, and a history shown another way: a replaced commit, a graft, a cut."""
        s.land()
        clean, base = s.git("rev-parse", "HEAD"), s.git("rev-parse", "HEAD^1")
        s.amend("src/evil.txt")
        evil, path = s.git("rev-parse", "HEAD"), s.dir / ".git" / how
        if how == "replace":
            s.git("replace", evil, clean)
        else:
            path.write_text("%s %s\n" % (evil, base) if how == "GIT_GRAFT_FILE" else evil + "\n", encoding="utf-8")
            s.env = {how: str(path)}
        return s.sha, ([], [PR])
    return build


ROWS = {k[len("row_"):]: v for k, v in list(globals().items()) if k.startswith("row_")}
ROWS.update(("hidden_by_" + how.lower(), hidden(how)) for how in ("replace", "GIT_GRAFT_FILE", "GIT_SHALLOW_FILE"))


def what_landed_is_told_apart(r):
    """The function itself on every shape of a landing: the record is credited, or it names the commits and the merges."""
    wrong = []
    for name, build in ROWS.items():
        s = Shape(r, "ic-" + name)
        tip, want = build(s)
        root = r.scratch / "shapes" / ("ic-" + name + "-tx")
        root.mkdir()
        s.git("update-ref", "refs/uak/base", "main")
        out = r.run([r.bash, "-c", ASK, "ask", str(r.package / ".uak/bin"), str(s.dir), str(root), s.sha, tip], cwd=s.dir, env=s.env, allowed=None)
        named, hand = NAMED.search(out.stdout), HAND.search(out.stdout)
        got = tuple([n.split(" ", 1)[1] for n in found.group(k).split("; ")] if found else [] for found, k in ((named, 2), (hand, 1)))
        carried = re.search(r"^CARRIED=(.*)$", out.stdout, re.M)
        if want == ([], []) and "nothing is credited" not in out.stdout:
            carried = None
        if want == CREDITED and carried and carried.group(1) == "yes" and got == ([], []) and "NOTE" not in out.stdout:
            continue
        if want != CREDITED and carried and carried.group(1) == "" and got == want:
            continue
        wrong.append("%s: carried %r, named %r, wanted %r %s" % (name, carried and carried.group(1), got, want, out.stderr[-200:]))
    expect(not wrong, "%d of %d shapes:\n%s" % (len(wrong), len(ROWS), "\n".join(wrong)))
    return "%d shapes" % len(ROWS)


def a_task_landed_by_a_train_is_credited(r):
    """How this kit lands its own tasks: a merge of main after the approval, a train, and main takes the train with a merge."""
    for mode in ("sprint", "marathon"):
        f = approved(r, "ic-train-" + mode)
        if mode == "marathon":
            marathon(r, f)
        main_gets(r, f, "docs/a.txt", "a\n", "HACK-009: other work")
        take_main(r, f)
        push(r, f)
        by_train(r, f)
        credited(f, mode)
    return "sprint and marathon"


def by_train(r, f):
    seed_pull(r, f)
    seed(r, f, "checkout", "-q", "-b", "train/1")
    seed(r, f, "merge", "-q", "--no-ff", "-m", TASK_IN_TRAIN, "origin/" + f.branches[0])
    commit_file(r, f.seed, "docs/known.txt", "x\n", "chore: known files and the measured time of HACK-001 for the train 1")
    seed(r, f, "checkout", "-q", "main")
    commit_file(r, f.seed, "docs/b.txt", "b\n", "HACK-009: more")
    seed(r, f, "merge", "-q", "--no-ff", "-m", "Merge pull request #9 from someone/train/1", "train/1")
    seed(r, f, "push", "-q", "origin", "main")


def a_late_commit_in_a_train_is_named(r):
    f = approved(r, "ic-train-late")
    commit_file(r, f.worktrees[0], "src/late.txt", "late\n", "HACK-001: after the approval")
    push(r, f)
    by_train(r, f)
    delete_branch(r, f)
    older(f, ["HACK-001: after the approval"], why="a train, the branch deleted")
    return "named"


def delete_branch(r, f):
    r.g(f.seed, "push", "-q", "origin", "--delete", f.branches[0])
    w = f.worktrees[0]
    w.rename(w.with_name(w.name + "-gone"))


def a_squash_with_more_is_named(r):
    """PROTOCOL.md: `Approval` with neither `Reviewer` nor `Unreviewed` is for a squash of what was approved and nothing else."""
    f = approved(r, "ic-squash-more")
    seed_pull(r, f)
    seed(r, f, "merge", "-q", "--squash", "origin/" + f.branches[0])
    commit_file(r, f.seed, "src/evil.txt", "never reviewed\n", "HACK-001: the work (#1)")
    seed(r, f, "push", "-q", "origin", "main")
    older(f, [], ["HACK-001: the work (#1)"], why="a file nobody read in the squash")
    f = approved(r, "ic-squash-late")
    marathon(r, f)
    commit_file(r, f.worktrees[0], "src/late.txt", "late\n", "HACK-001: after the approval")
    push(r, f)
    seed_pull(r, f)
    seed(r, f, "merge", "-q", "--squash", "origin/" + f.branches[0])
    seed(r, f, "commit", "-q", "-m", "HACK-001: the work (#1)")
    first = main_head(r, f)
    commit_file(r, f.seed, "docs/after.txt", "x\n", "HACK-009: after")
    seed(r, f, "push", "-q", "origin", "main")
    delete_branch(r, f)
    out = integrate(f)
    expect(out.returncode == 3 and "marathon mode" in out.stderr, "marathon: an agent is refused: %d %s" % (out.returncode, out.stdout + out.stderr))
    out = f.hack(1, "integrate", "HACK-001", "--integrated", first, now=1000100, allowed=None)
    expect(out.returncode == 3 and "State: REVIEW" in record(f, "HACK-001"), "nor by naming the commit: " + out.stdout + out.stderr)
    f = approved(r, "ic-squash-pick")  # the squash is exact, and a later commit of the task came after it by itself
    seed_pull(r, f)
    seed(r, f, "merge", "-q", "--squash", "origin/" + f.branches[0])
    seed(r, f, "commit", "-q", "-m", "HACK-001: the work (#1)")
    first = main_head(r, f)
    commit_file(r, f.seed, "src/late.txt", "late\n", "HACK-001: after the approval")
    seed(r, f, "push", "-q", "origin", "main")
    out = f.hack(1, "integrate", "HACK-001", "--integrated", first, now=1000100, allowed=None)
    rec = record(f, "HACK-001")
    expect(out.returncode == 0 and "Unreviewed: yes" in rec and "Reviewer:" not in rec and "HACK-001: after the approval" in out.stdout,
           "the commit named is exact, the later one is not hidden by it: " + out.stdout + out.stderr + rec)
    return "with a file, late, and after an exact one"


TESTS = [another_branch_merged_after_the_approval_is_named, naming_the_commit_credits_nobody, a_merge_waits_for_a_review_of_the_new_tip,
         commits_of_a_deleted_branch_are_named, a_change_inside_the_merge_on_main_is_named, each_landing_is_read,
         an_approved_task_is_recorded_as_before, a_branch_moved_to_main_after_its_merge_is_credited, what_landed_is_told_apart, a_task_landed_by_a_train_is_credited,
         a_late_commit_in_a_train_is_named, a_squash_with_more_is_named]
# Windows runs the hole itself and the ordinary task: the others ask Git the same questions there (test_ci_shards: time).
WINDOWS = [another_branch_merged_after_the_approval_is_named, an_approved_task_is_recorded_as_before]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append", choices=[t.__name__ for t in TESTS])
    args = parser.parse_args()
    failed = 0
    with tempfile.TemporaryDirectory(prefix="uak-integrate-carried-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        for test in TESTS:
            if args.case and test.__name__ not in args.case:
                continue
            if os.name == "nt" and test not in WINDOWS and not args.case:
                print("SKIP %s (Windows: only the hole and the ordinary task, for time)" % test.__name__)
                continue
            started = time.monotonic()
            try:
                print("PASS %s (%s, %.1fs)" % (test.__name__, test(runner), time.monotonic() - started), flush=True)
            except Exception as exc:  # noqa: BLE001
                failed += 1
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:9000]), flush=True)
    print("INTEGRATE_CARRIED_RESULT %s failed=%d" % ("FAIL" if failed else "PASS", failed))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
