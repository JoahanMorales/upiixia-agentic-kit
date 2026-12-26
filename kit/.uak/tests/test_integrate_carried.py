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
from test_integrate_base_merges import Shape, approved, land, main_gets, push, recorded, take_main
from test_integrate_outside import approve, commit_file, integrate, integrate_human, record, seed, seed_pull
from test_integrate_unreviewed import marathon

OTHER = ["OTHER: not reviewed"]  # commits only: a merge commit is named when a person changed it
HAND = re.compile(r"NOTE integrate HACK-001: merged on main and not what Git makes of its two sides by itself [^:]*: (.*)")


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
UAK_BIN=$1 TX=$2 TXROOT=$3 ID=HACK-001 BASE=main PR_URL=https://example.invalid/pull/1
. "$UAK_BIN/lib/core.sh"; . "$UAK_BIN/lib/review-merge.sh"; . "$UAK_BIN/lib/done.sh"
say() { :; }
declare -F integrate_name_landed > /dev/null || { echo "done.sh does not tell what landed"; exit 0; }
[ "$6" != conflict ] || git() { case " $* " in *' merge-tree -h '*) echo --write-tree;; *' merge-tree --write-tree '*) echo a-tree; return 1;; *) command git "$@";; esac; }
integrate_name_landed "$4" "$5"
printf 'CARRIED=%s\nLANDED=%s\n' "$INT_CARRIED" "$(integrate_landing "$4" "$5")"
"""


def what_landed_is_told_apart(r):
    """The function itself on histories made here: (what is asked about, carried, the tip that landed, merges named)."""
    def ask(name, build, git=""):
        s = Shape(r, name)
        tip, want, landed, named = build(s)
        root = r.scratch / "shapes" / (name + "-tx")
        root.mkdir()
        s.git("update-ref", "refs/uak/base", "main")
        out = r.run([r.bash, "-c", ASK, "ask", str(r.package / ".uak/bin"), str(s.dir), str(root), s.sha, tip, git], cwd=s.dir, env=s.env)
        got = out.stdout.splitlines()
        expect(got[:2] == ["CARRIED=" + want, "LANDED=" + landed] and [g.split(" ", 1)[1] for g in got[2:]] == named, "%s: %s" % (name, out.stdout + out.stderr))

    def deleted_with_main_only(s):  # the tip on record is the approved commit; "Update branch" came after it
        s.main("docs/a.txt")
        s.take()
        later = s.git("rev-parse", "HEAD")
        s.land()
        return s.sha, "yes", later, []

    def another_task_carried_it(s):  # and more work of this task has its own merge later: neither is this landing
        s.git("checkout", "-q", "-b", "feat/train", "feat/hack-001")
        s.commit("src/train.txt", "OTHER: its own")
        s.land(ref="feat/train", msg="OTHER: a train")
        s.git("checkout", "-q", "-b", "feat/again", "main")
        s.commit("docs/more.txt", "HACK-001: more")
        s.land(ref="feat/again", msg="HACK-001: a follow-up")
        return s.sha, "yes", s.sha, []

    def another_merge_by_hand(s):  # the merge of another branch is not this task's to tell
        s.land()
        s.branch("feat/other", "src/other.txt", "OTHER: its own")
        s.land(ref="feat/other", msg="Merge pull request #7")
        s.amend("src/evil.txt")
        return s.sha, "yes", s.sha, []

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
            return s.sha, "", s.sha, ["Merge pull request #1"]
        return build

    def one_side_of_a_conflict(s):
        s.main("src/one.txt", text="main's words\n")
        s.git("checkout", "-q", "main")
        s.merge("feat/hack-001", allowed=(1,))
        s.git("checkout", "-q", "--ours", "src/one.txt")
        s.git("add", "src/one.txt")
        s.git("commit", "-q", "-m", "Merge pull request #1")
        return s.sha, "", s.sha, ["Merge pull request #1"]

    ask("ic-main-only", deleted_with_main_only)
    ask("ic-train", another_task_carried_it)
    ask("ic-other-hand", another_merge_by_hand)
    for how in ("replace", "GIT_GRAFT_FILE", "GIT_SHALLOW_FILE"):
        ask("ic-hidden-" + how.lower(), hidden(how))
    # A Git from 2.38 says that the two sides conflict; an older one shows no line that neither side has, and nothing is named.
    ask("ic-one-side", one_side_of_a_conflict, "conflict")
    return "seven histories"


TESTS = [another_branch_merged_after_the_approval_is_named, naming_the_commit_credits_nobody, a_merge_waits_for_a_review_of_the_new_tip,
         commits_of_a_deleted_branch_are_named, a_change_inside_the_merge_on_main_is_named, each_landing_is_read,
         an_approved_task_is_recorded_as_before, a_branch_moved_to_main_after_its_merge_is_credited, what_landed_is_told_apart]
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
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:1800]), flush=True)
    print("INTEGRATE_CARRIED_RESULT %s failed=%d" % ("FAIL" if failed else "PASS", failed))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
