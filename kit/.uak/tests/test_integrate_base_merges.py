#!/usr/bin/env python3
"""UAK-358: `integrate` of work that reached main outside the gate, when the approved SHA is followed by merges of main.
Those merges need no new review (AGENTS.md section 4.7), so the record has no `Unreviewed: yes`, nobody is asked for a review
after the merge, and the commits main already had are not named as unreviewed. The mark is dropped only on proof: in every
other shape the answer is the one from before UAK-358, no weaker and no stricter.
  - the cases with fixtures run the command (real Git, a local bare remote; the fixtures of test_integrate_outside);
  - every_shape_is_never_weaker_and_never_stricter builds each history in a small repository, asks the kit's own function,
    and compares it with the answer from before, computed here (main_names). The shapes are those of the task's two rejects."""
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
UNPROVEN = "every commit after the approved SHA came from main, but nothing proves that the merges hold nothing else"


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


def land(r, f):
    """The pull request is merged on the forge with a merge commit."""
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
        back_to_claimed(r, f)
        main_gets(r, f, "docs/c.txt", "c\n", "HACK-009: before the landing")
        land(r, f)
        landed = r.g(f.seed, "rev-parse", "HEAD").stdout.strip()
        main_gets(r, f, "docs/d.txt", "d\n", "HACK-009: after the landing")
        reviewed(f, agent=0, why=mode)
        expect("Merge-Commit: " + landed in record(f, "HACK-001"), "the merge that brought it: " + record(f, "HACK-001"))
    return "sprint and marathon"


def the_bases_commits_are_not_named(r):
    f = approved(r, "ibm-names")
    main_gets(r, f, "docs/a.txt", "a\n", "HACK-009: other work")
    take_main(r, f)
    commit_file(r, f.worktrees[0], "src/one.txt", "polished\n", "HACK-001: after the approval")
    push(r, f)
    back_to_claimed(r, f)
    land(r, f)
    unreviewed(f, ["HACK-001: after the approval"], agent=0, why="one of the task, one of main")
    return "only the task's"


def a_task_commit_after_the_approval_still_is(r):
    f = approved(r, "ibm-task-commit")
    commit_file(r, f.worktrees[0], "src/one.txt", "polished\n", "HACK-001: after the approval")
    commit_file(r, f.worktrees[0], "src/two.txt", "more\n", "HACK-001: one more")
    push(r, f)
    back_to_claimed(r, f)
    land(r, f)
    unreviewed(f, ["HACK-001: one more", "HACK-001: after the approval"], agent=0, why="two commits")
    expect(offers(f), "agent-2 is asked for a review after the merge: " + f.show("inbox/log.md"))
    return "named"


def a_squash_after_a_base_merge_stays_unreviewed(r):
    f = approved(r, "ibm-squash")
    main_gets(r, f, "docs/a.txt", "a\n", "HACK-009: other work")
    take_main(r, f)
    push(r, f)
    squash_into_main(r, f, f.branches[0], msg="HACK-001: the work (#1)", also=("docs/later.txt", "after the squash\n"))
    unreviewed(f, ["HACK-009: other work"], agent=0, why="a squash proves nothing")
    return "as before"


def a_change_inside_the_merge_is_unreviewed(r):
    f = approved(r, "ibm-evil")
    marathon(r, f)
    take_main(r, f, "--no-commit")
    w = f.worktrees[0]
    (w / "src" / "evil.txt").write_text("never reviewed\n", encoding="utf-8")
    r.g(w, "add", "src/evil.txt")
    r.g(w, "commit", "-q", "-m", "Merge main, and a change")
    push(r, f)
    back_to_claimed(r, f)
    land(r, f)
    out = integrate(f, agent=0)
    text = out.stdout + out.stderr
    expect(out.returncode == 3 and "marathon mode" in text and UNPROVEN in text, "an agent does not record it: %d %s" % (out.returncode, text))
    expect("State: INTEGRATED" not in record(f, "HACK-001"), "not recorded: " + record(f, "HACK-001"))
    return "marathon asks for a human"


def a_leftover_after_the_landing_is_no_stricter(r):
    """The approved SHA landed by a merge, the branch was fast-forwarded to main and has a commit that is not there."""
    f = fx(r, "ibm-leftover")
    marathon(r, f)
    w = f.worktrees[0]
    f.claim(0, "HACK-001")
    (w / ".uak-env").write_bytes(b"UAK_TASK=HACK-001\nUAK_AGENT=agent-1\n")
    r.g(w, "fetch", "-q", "origin")
    r.g(w, "merge", "-q", "--ff-only", "origin/main")
    commit_file(r, w, "src/one.txt", "the work\n", "HACK-001: the work")
    push(r, f)
    f.hack(0, "done", "HACK-001", "--pr", "https://example.invalid/pull/1", "--evidence", "x", "--no-red", "fixture", now=1000010)
    f.sha = r.g(w, "rev-parse", "HEAD").stdout.strip()
    approve(r, f, "HACK-001", f.sha)
    land(r, f)
    r.g(w, "fetch", "-q", "origin")
    r.g(w, "merge", "-q", "--ff-only", "origin/main")
    commit_file(r, w, "src/extra.txt", "not on main\n", "HACK-001: a leftover")
    push(r, f)
    rec, text, names = recorded(f, agent=0)
    expect("Reviewer: agent-2" in rec and "Unreviewed" not in rec and not names, "marathon, an agent records it: " + rec + text)
    expect("not on main" in text and "HACK-001: a leftover" in text, "the leftover is still named: " + text)
    return "Reviewer kept"


class Shape:
    """One small repository: main, and the task's branch feat/hack-001 whose first commit is the approved one."""

    def __init__(self, r, name):
        self.r, self.name, self.dir, self.env = r, name, r.scratch / "shapes" / name, {}
        self.dir.mkdir(parents=True)
        self.git("init", "-q")
        self.git("config", "user.name", "t")
        self.git("config", "user.email", "t@example.invalid")
        self.git("symbolic-ref", "HEAD", "refs/heads/main")
        self.commit("docs/readme.txt", "start")
        self.git("checkout", "-q", "-b", "feat/hack-001")
        self.sha = self.commit("src/one.txt", "HACK-001: the work")

    def git(self, *args, allowed=(0,)):
        return self.r.g(self.dir, *args, allowed=allowed).stdout.strip()

    def commit(self, rel, msg, text=None):
        commit_file(self.r, self.dir, rel, text or rel + "\n", msg)
        return self.git("rev-parse", "HEAD")

    def task(self):
        self.git("checkout", "-q", "feat/hack-001")

    def main(self, rel, msg="HACK-009: other work", text=None):
        self.git("checkout", "-q", "main")
        self.commit(rel, msg, text)
        self.task()

    def merge(self, ref, *args, msg="Merge", allowed=(0,)):
        self.git("merge", "-q", "--no-ff", "-m", msg, *args, ref, allowed=allowed)

    def take(self, *args, ref="main"):
        """The branch merges main."""
        self.merge(ref, *args, msg="Merge branch 'main' into feat/hack-001")

    def land(self, *args, ref="feat/hack-001", msg="Merge pull request #1"):
        self.git("checkout", "-q", "main")
        self.merge(ref, *args, msg=msg)

    def branch(self, name, rel, msg, at="main"):
        self.git("checkout", "-q", "-b", name, at)
        self.commit(rel, msg)
        self.task()

    def squash(self, msg, extra=None):
        self.git("checkout", "-q", "main")
        self.git("merge", "-q", "--squash", "feat/hack-001")
        if extra:
            commit_file(self.r, self.dir, extra, "extra\n", msg)
        else:
            self.git("commit", "-q", "-m", msg)

    def amend(self, rel):
        """A change nobody sees, inside the last commit."""
        (self.dir / rel).parent.mkdir(exist_ok=True)
        (self.dir / rel).write_text("by hand\n", encoding="utf-8")
        self.git("add", rel)
        self.git("commit", "-q", "--amend", "--no-edit")


def taken(s):
    s.main("docs/a.txt")
    s.take()


def shape_clean(s):
    taken(s)
    s.main("docs/b.txt")
    s.take()
    s.main("docs/c.txt")
    s.land()
    s.commit("docs/d.txt", "HACK-009: after")


def shape_clean_with_another_task_merged_on_main(s):
    s.branch("feat/other", "src/other.txt", "OTHER: its own task")
    s.land(ref="feat/other", msg="Merge pull request #7")
    s.task()
    s.take()
    s.land()


def shape_small_commit(s):
    taken(s)
    s.commit("src/s.txt", "HACK-001: small")
    s.land()


def shape_commit_and_revert(s):
    taken(s)
    s.commit("src/k.txt", "HACK-001: k")
    s.git("revert", "--no-edit", "HEAD")
    s.land()


def shape_change_in_the_merge(s):
    taken(s)
    s.amend("src/evil.txt")
    s.land()


def shape_rename_in_the_merge(s):
    taken(s)
    s.git("mv", "docs/a.txt", "docs/z.txt")
    s.git("commit", "-q", "--amend", "--no-edit")
    s.land()


def shape_submodule_in_the_merge(s):
    taken(s)
    s.git("update-index", "--add", "--cacheinfo", "160000,%s,sub" % s.sha)
    s.git("commit", "-q", "--amend", "--no-edit")
    s.land()


def shape_conflict_by_hand(s):
    s.main("src/one.txt", text="main's words\n")
    s.merge("main", allowed=(1,))
    (s.dir / "src/one.txt").write_text("by hand\n", encoding="utf-8")
    s.git("add", "src/one.txt")
    s.git("commit", "-q", "-m", "Merge main")
    s.land()


def shape_conflict_by_option(s):
    s.main("src/one.txt", text="main's words\n")
    s.take("-X", "ours")
    s.land()


def shape_mains_side_dropped(s):
    s.main("docs/a.txt")
    s.take("-s", "ours")
    s.land()


def shape_landing_with_more(s):
    taken(s)
    s.land()
    s.amend("src/evil.txt")


def shape_landing_with_less(s):
    taken(s)
    s.main("docs/b.txt")
    s.land("-s", "ours")


def shape_missing_object(s):
    """The files of the commit the branch merged are not here (a partial clone, a damaged one): the merge cannot be made again."""
    taken(s)
    s.land()
    tree = s.git("rev-parse", "feat/hack-001^2^{tree}")
    (s.dir / ".git" / "objects" / tree[:2] / tree[2:]).unlink()


def shape_squash(s):
    taken(s)
    s.squash("HACK-001: the work (#1)")
    s.commit("docs/b.txt", "HACK-009: after")


def shape_squash_with_more(s):
    taken(s)
    s.squash("HACK-001: the work", extra="src/evil.txt")


def shape_squash_unnamed(s):
    taken(s)
    s.squash("Squashed commit of the following:")
    s.commit("docs/b.txt", "HACK-009: after")


def shape_squash_named_in_the_body(s):
    taken(s)
    s.squash("The work\n\nHACK-001")
    s.commit("docs/b.txt", "HACK-009: after")


def shape_squash_of_two_tasks(s):
    taken(s)
    s.squash("HACK-001 and HACK-009 together", extra="src/h9.txt")


def shape_squash_quoted_later(s):
    taken(s)
    s.squash("The work")
    s.commit("docs/b.txt", "HACK-009: follows HACK-001")


def shape_squash_with_more_then_an_empty_commit(s):
    taken(s)
    s.squash("Squashed commit of the following:", extra="src/evil.txt")
    s.git("commit", "-q", "--allow-empty", "-m", "HACK-001: run CI again")


def shape_squash_without_mains_side(s):
    s.main("docs/a.txt")
    s.take("-s", "ours")
    s.squash("HACK-001: the work")


def shape_rebase(s):
    taken(s)
    s.main("docs/b.txt")
    s.git("checkout", "-q", "main")
    s.git("cherry-pick", s.sha)


def shape_pushed_as_main(s):
    taken(s)
    s.git("checkout", "-q", "main")
    s.git("merge", "-q", "--ff-only", "feat/hack-001")


def with_another_branch(s):
    s.main("docs/a.txt")
    s.branch("feat/other", "src/other.txt", "OTHER: not reviewed")
    s.merge("feat/other", msg="Merge feat/other")


def shape_another_branch(s):
    with_another_branch(s)
    s.land()


def shape_another_branch_landed_first(s):
    with_another_branch(s)
    s.land(ref="feat/other", msg="Merge other")
    s.land()


def shape_another_branch_landed_first_and_main_taken(s):
    with_another_branch(s)
    s.land(ref="feat/other", msg="Merge other")
    s.task()
    s.take()
    s.land()


def shape_another_branch_with_the_content_of_main(s):
    s.main("src/other.txt", text="same\n")
    s.git("checkout", "-q", "-b", "feat/other", "main~1")
    s.commit("src/other.txt", "OTHER: same", "same\n")
    s.task()
    s.merge("feat/other", msg="Merge feat/other")
    s.land()


def shape_another_branch_squash(s):
    with_another_branch(s)
    s.squash("HACK-001: the work")


def shape_another_branch_after_the_squash(s):
    with_another_branch(s)
    s.squash("HACK-001: the work")
    s.land(ref="feat/other", msg="Merge other")


def shape_another_branch_after_an_unnamed_squash(s):
    with_another_branch(s)
    s.squash("Squashed commit of the following:")
    s.land(ref="feat/other", msg="Merge other")


def shape_another_branch_after_an_unnamed_squash_named_later(s):
    shape_another_branch_after_an_unnamed_squash(s)
    s.commit("docs/y.txt", "HACK-001: changelog")


def shape_octopus(s):
    s.main("docs/a.txt")
    s.branch("feat/other", "src/other.txt", "OTHER: o", at="main~1")
    s.git("merge", "-q", "--no-ff", "-m", "Octopus", "main", "feat/other")
    s.land()


def shape_landed_by_an_octopus(s):
    taken(s)
    s.branch("feat/other", "src/other.txt", "OTHER: o")
    s.main("docs/b.txt")
    s.git("checkout", "-q", "main")
    s.git("merge", "-q", "--no-ff", "-m", "Octopus", "feat/hack-001", "feat/other")


def side(s, msg, take=True):
    """A later commit of the task lands on main by a branch of its own; the task's branch takes it with main, or by itself."""
    s.branch("feat/side", "src/x.txt", msg, at="feat/hack-001")
    s.main("docs/a.txt")
    s.land(ref="feat/side", msg="Merge side")
    s.task()
    s.take(ref="main" if take else "feat/side")
    s.land()


def shape_side_with_the_id(s):
    side(s, "HACK-001: x, not reviewed")


def shape_side_taken_by_itself(s):
    side(s, "HACK-001: x, not reviewed", take=False)


def shape_side_with_a_scope(s):
    side(s, "fix(HACK-001): x, not reviewed")


def shape_side_without_the_id(s):
    side(s, "polish the work")


def shape_side_whose_only_commit_is_a_merge(s):
    s.main("docs/a.txt")
    s.git("checkout", "-q", "-b", "feat/side")
    s.merge("main", msg="Merge main here")
    s.amend("src/evil.txt")
    s.land(ref="feat/side", msg="Merge side")
    s.task()
    s.take()
    s.land()


def shape_side_cut_from_its_parent(s):
    """The clone does not know that the side commit follows the approved one (a shallow clone)."""
    side(s, "polish the work")
    (s.dir / ".git" / "shallow").write_text(s.git("rev-parse", "feat/side") + "\n", encoding="utf-8")


def hidden_side(s):
    """The side commit is on main; the text of a graft that takes it out of the history of the merge that brought it."""
    side(s, "polish the work")
    return "%s %s\n" % tuple(s.git("rev-parse", "main^1", "main^1^1").split())


def shape_side_hidden_by_a_graft_variable(s):
    graft = hidden_side(s)
    s.env = {"GIT_GRAFT_FILE": str(s.dir.parent / (s.name + "-grafts"))}
    Path(s.env["GIT_GRAFT_FILE"]).write_text(graft, encoding="utf-8")


def shape_side_hidden_by_a_graft_file(s):
    (s.dir / ".git" / "info").mkdir(exist_ok=True)
    (s.dir / ".git" / "info" / "grafts").write_text(hidden_side(s), encoding="utf-8")


def shape_side_hidden_by_a_replaced_object(s):
    s.git("replace", "--graft", *hidden_side(s).split())


def shape_side_cut_by_a_shallow_variable(s):
    side(s, "polish the work")
    s.env = {"GIT_SHALLOW_FILE": str(s.dir.parent / (s.name + "-shallow"))}
    Path(s.env["GIT_SHALLOW_FILE"]).write_text(s.git("rev-parse", "feat/side") + "\n", encoding="utf-8")


def shape_clean_under_a_graft_variable(s):
    """The graft shows the branch's merge of main as a plain commit; the history as it is proves the same as without it."""
    taken(s)
    s.land()
    s.env = {"GIT_GRAFT_FILE": str(s.dir.parent / (s.name + "-grafts"))}
    Path(s.env["GIT_GRAFT_FILE"]).write_text("%s %s\n" % tuple(s.git("rev-parse", "feat/hack-001", "feat/hack-001^1").split()), encoding="utf-8")


def copied(s, msg):
    s.branch("tmp", "src/k.txt", msg, at="feat/hack-001")
    s.main("docs/a.txt")
    s.git("checkout", "-q", "main")
    s.git("cherry-pick", "tmp")
    s.task()
    s.take()
    s.land()


def shape_copied_to_main_first(s):
    copied(s, "HACK-001: k")


def shape_copied_to_main_first_with_a_scope(s):
    copied(s, "fix(HACK-001): k")


def shape_copied_to_main_first_named_in_the_body(s):
    copied(s, "polish the work\n\nTask: hack-001")


def shape_reverted_on_main(s):
    s.land()
    s.git("revert", "--no-edit", "-m", "1", "HEAD")
    s.task()
    s.take()
    s.land(msg="Merge again")


def shape_landed_in_parts(s):
    taken(s)
    s.land()
    s.commit("docs/b.txt", "HACK-009: between")
    s.task()
    s.take()
    s.land()


def shape_landed_in_a_train(s):
    taken(s)
    s.git("checkout", "-q", "-b", "train", "main")
    s.merge("feat/hack-001")
    s.main("docs/b.txt")
    s.land(ref="train", msg="Merge train")


def shape_landed_twice(s):
    """The merge that brought the tip is another branch's; a later one, of the task by name, brings nothing."""
    shape_landed_in_a_train(s)
    tree = s.git("rev-parse", "HEAD^{tree}")
    s.git("reset", "-q", "--hard", s.git("commit-tree", tree, "-p", "HEAD", "-p", "feat/hack-001", "-m", "HACK-001: merge"))


def shape_merged_on_mains_side(s):
    """The merge was made from main and pushed as the branch: the approved commit is its second parent."""
    s.main("docs/a.txt")
    s.git("checkout", "-q", "--detach", "main")
    s.merge("feat/hack-001")
    s.git("branch", "-qf", "feat/hack-001")
    s.task()
    s.main("docs/b.txt")
    s.land()


def shape_leftover(s):
    s.land()
    s.task()
    s.git("merge", "-q", "--ff-only", "main")
    s.commit("src/extra.txt", "HACK-001: a leftover")


def shape_leftover_after_other_work(s):
    s.land()
    s.commit("docs/a.txt", "HACK-009: other work")
    s.task()
    s.take()
    s.commit("src/extra.txt", "HACK-001: a leftover")


# What a shape must give: CLEAN (no mark, nothing named), or a list (the mark stays, and only these are named: what main brought
# is left out). A shape that is not here gives the answer from before UAK-358, to the letter.
CLEAN = "clean"
WANT = {"clean": CLEAN, "clean_under_a_graft_variable": CLEAN, "clean_with_another_task_merged_on_main": CLEAN, "small_commit": ["HACK-001: small"],
        "commit_and_revert": ['Revert "HACK-001: k"', "HACK-001: k"], "change_in_the_merge": [], "rename_in_the_merge": [],
        "submodule_in_the_merge": [], "conflict_by_hand": [], "conflict_by_option": [], "mains_side_dropped": [],
        "landing_with_more": [], "landing_with_less": [], "missing_object": []}
SHAPES = {k[len("shape_"):]: v for k, v in list(globals().items()) if k.startswith("shape_")}
ASK = r"""set -u; set -o pipefail
UAK_BIN=$1 TX=$2 TXROOT=$3 ID=HACK-001 BASE=main PR_URL=https://example.invalid/pull/1
. "$UAK_BIN/lib/core.sh"; . "$UAK_BIN/lib/review-merge.sh"; . "$UAK_BIN/lib/done.sh"
say() { printf 'SAY %s\n' "$*"; }
integrate_name_unreviewed "$4" "$5"
printf 'CARRIED=%s\nNAMED=%s\n' "${INT_CARRIED:-}" "$INT_UNREVIEWED"
"""


def main_names(s, tip):
    """The commits named before UAK-358: every one after the approved SHA that is not a merge and is on main, in the history as
    the caller's environment shows it."""
    git = lambda *args: s.r.run([s.r.git, *args], cwd=s.dir, env=s.env).stdout.strip()  # noqa: E731
    off = set(git("rev-list", "%s..%s" % (s.sha, tip), "--not", "main").split())
    rows = [row.split(" ", 2) for row in git("log", "--no-merges", "--format=%H %h %s", "%s..%s" % (s.sha, tip)).splitlines()]
    return ["%s %s" % (short, subject) for full, short, subject in rows if full not in off]


def every_shape_is_never_weaker_and_never_stricter(r):
    wrong = []
    for name, build in SHAPES.items():
        s = Shape(r, name)
        build(s)
        tip, root = s.git("rev-parse", "feat/hack-001"), r.scratch / "shapes" / (name + "-tx")
        s.git("update-ref", "refs/uak/base", "main")
        root.mkdir()
        out = r.run([r.bash, "-c", ASK, "ask", str(r.package / ".uak" / "bin"), str(s.dir), str(root), s.sha, tip], cwd=s.dir, env=s.env, allowed=None)
        before = main_names(s, tip)
        found = re.search(r"^CARRIED=(.*)\nNAMED=(.*)$", out.stdout, re.M)
        if out.returncode or not found:
            wrong.append("%s: rc %d %s" % (name, out.returncode, (out.stdout + out.stderr)[-300:]))
            continue
        names = found.group(2).split(" without a review: ", 1)[1].split("; ") if found.group(2) else []
        want = WANT.get(name)
        got = (found.group(1), [n.split(" ", 1)[1] for n in names], UNPROVEN in out.stdout)
        if want == CLEAN:
            need = ("yes", [], False)
        elif want is not None:
            need = ("", want, not want)
        else:
            need = ("", [n.split(" ", 1)[1] for n in before], False)
        if got != need or not set(names) <= set(before):
            wrong.append("%s: (carried, named, note) is %r, wanted %r; before: %r" % (name, got, need, before))
    expect(not wrong, "%d of %d shapes: %s" % (len(wrong), len(SHAPES), " | ".join(wrong)))
    return "%d shapes, %d of them proved clean" % (len(SHAPES), sum(1 for v in WANT.values() if v == CLEAN))


TESTS = [a_base_merge_after_the_approval_is_not_unreviewed, the_bases_commits_are_not_named,
         a_task_commit_after_the_approval_still_is, a_squash_after_a_base_merge_stays_unreviewed,
         a_change_inside_the_merge_is_unreviewed, a_leftover_after_the_landing_is_no_stricter,
         every_shape_is_never_weaker_and_never_stricter]


# Windows runs the three cases of the acceptance: the others ask Git the same questions there, and a file of all these
# fixtures takes over ten minutes on it (test_ci_shards keeps every Windows shard under its limit).
WINDOWS = TESTS[:3]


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
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:6000]), flush=True)
    print("INTEGRATE_BASE_MERGES_RESULT %s failed=%d" % ("FAIL" if failed else "PASS", failed))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
