#!/usr/bin/env python3
"""UAK-227: a task starts on the work it depends on while that work waits for its review.

  a_task_starts_on_a_dependency_in_review     `wt new` of a task whose dependency is handed in (REVIEW) makes its branch
                                              from the dependency's handed-in commit; the claim records which task and
                                              which commit it stands on (Ahead-On, Ahead-Commit, Task-Base); `status
                                              --task` says it before and after; two starts at once on one dependency both
                                              stand on it; a dependency whose handed-in commit is not on the remote is
                                              refused with nothing left behind
  a_dependency_only_claimed_is_still_refused  a dependency that is only CLAIMED is refused as before (also a task that
                                              stands ahead itself), and `wt new` leaves no branch and no worktree
  done_waits_for_the_dependency               `done` is refused while the dependency is not INTEGRATED, with the one
                                              command that waits; an approval given meanwhile merges nothing; once the
                                              dependency is merged `done` asks for the base to be merged in, then passes:
                                              the base becomes the real base, the PR diff holds only the task's own file,
                                              and the hand-in and `review --start` name the dependency's commits as not
                                              under review; the merge gate refuses a task whose Depends on (changed after
                                              its hand-in) is not INTEGRATED, approved or not
  a_new_commit_of_the_dependency_reaches_the_owner  a new commit of the dependency after a reject: the owner of the task
                                              standing on it gets one message with the commit (a second hand-in of the
                                              same commit sends none), `uak next` says it until it is merged in, the
                                              heartbeat records the take-in
  a_cancelled_dependency_blocks_the_task      a cancelled and a released dependency move the tasks standing on them to
                                              BLOCKED with the reason and one message each; their `done` is refused
  the_depth_is_bounded                        a task cannot stand on a handed-in task that stands on unmerged work itself
                                              (Ahead-Depth 1 when PROJECT.md is silent); `Ahead-Depth: 2` lets it

Real Git, real `uak` and `wt` (claims review mode) on local bare remotes. Standard library only.
Run: python3 kit/.uak/tests/test_claim_ahead.py [--case NAME]."""
import argparse
import concurrent.futures
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_hack import Failure, Runner, expect, resolve_binary  # noqa: E402
from test_review_merge import approve, judge  # noqa: E402
from test_region_claims import PR, PROJECT, both, field, rmtree, uak, write  # noqa: E402

_results = {}
NO_DEDUPE = {"UAK_DEDUPE": "off"}
VERIFY = "test -f .uak/PROJECT.md"


def board(r, name, paths, count, deps, project=PROJECT):
    f = r.fixture("ca-" + name, paths=paths, count=count, dependencies=deps)
    tasks = (f.seed / ".uak/TASKS.md").read_text(encoding="utf-8")
    (f.seed / ".uak/TASKS.md").write_text(tasks.replace(".uak/bin/smoke --package-only", VERIFY), encoding="utf-8")
    (f.seed / ".uak/PROJECT.md").write_text(project, encoding="utf-8")
    (f.seed / ".uak/bin/smoke").write_text("#!/usr/bin/env bash\nset -eu\necho FIXTURE_PRODUCT_PASS\n", encoding="utf-8")
    for n in range(1, 8):
        write(f.seed, "src/f%d.txt" % n, "file %d\n" % n)
    r.g(f.seed, "add", "-A")
    r.g(f.seed, "commit", "-q", "-m", "Configure the fixture")
    r.g(f.seed, "push", "-q", "origin", "main")
    for wt in f.worktrees:
        r.g(wt, "fetch", "-q", "origin", "main")
        r.g(wt, "merge", "-q", "--ff-only", "origin/main")
    return f


def seed_main(r, f, rel, change):
    """A commit straight to main (a human's PR merged): `change` maps the file's text to its new text."""
    r.g(f.seed, "pull", "-q", "--ff-only", "origin", "main")
    p = f.seed / rel
    p.write_text(change(p.read_text(encoding="utf-8")), encoding="utf-8")
    r.g(f.seed, "commit", "-q", "-am", "Change " + rel)
    r.g(f.seed, "push", "-q", "origin", "main")


def claim(r, f, index, task, now):
    return uak(r, f, index, "claim", task, "--branch", f.branches[index], "--worktree", f.worktrees[index].as_posix(),
               "--next", "Implement it", now=now)


def commit(r, wt, files, message, branch=None, push=True):
    for rel, text in files.items():
        write(wt, rel, text)
    r.g(wt, "add", "--", *files)  # only these: a wt worktree also holds .uak-env and .claude/ of its own
    r.g(wt, "commit", "-q", "-m", message)
    if push:
        r.g(wt, "push", "-q", "origin", branch or r.g(wt, "rev-parse", "--abbrev-ref", "HEAD").stdout.strip())
    return r.g(wt, "rev-parse", "HEAD").stdout.strip()


def hand_in(r, f, index, task, files, now, push=True):
    """The fixture's own worktree `index` implements `task` and hands it in."""
    tip = commit(r, f.worktrees[index], files, "Implement " + task, f.branches[index], push=push)
    return tip, uak(r, f, index, "done", task, "--pr", PR, "--evidence", "Fixture acceptance", now=now)


def wt_dir(f, index, task):
    clone = f.clones[index]
    return clone.parent / (clone.name + "-wt") / task.lower()


def wt_new(r, f, index, task, now):
    env = {"UAK_AGENT": "", "UAK_HUMAN": "", "UAK_REMOTE": "origin", "UAK_NOW": str(now)}
    return r.run([r.bash, ".uak/bin/wt", "new", task, "--agent", "agent-%d" % (index + 1)], cwd=f.clones[index], env=env,
                 allowed=None, timeout=400)


def at(r, path, index, *args, now, env=None):
    e = {"UAK_AGENT": "agent-%d" % (index + 1), "UAK_NOW": str(now), "UAK_REMOTE": "origin", "UAK_HUMAN": ""}
    e.update(env or {})
    return r.run([r.bash, ".uak/bin/uak", *map(str, args)], cwd=path, env=e, allowed=None, timeout=400)


def done_at(r, path, index, task, now):
    return at(r, path, index, "done", task, "--pr", PR, "--evidence", "Fixture acceptance", now=now)


def show(r, f, rel):
    return r.g(f.remote, "show", "claims:" + rel, allowed=None).stdout


def messages(r, f, to=None, task=None):
    rows = []
    for line in show(r, f, "inbox/log.md").splitlines():
        cols = line.split(" | ")
        if len(cols) >= 7 and line.startswith("- ") and (to is None or cols[3] == to) and (task is None or cols[5] == task):
            rows.append(line)
    return rows


def left_nothing(r, f, index, task):
    return (not wt_dir(f, index, task).exists() and
            r.g(f.clones[index], "branch", "--list", "feat/" + task.lower()).stdout.strip() == "")


def scene(name):
    res = _results.get(name)
    if res is None:
        raise Failure("the %s scene was not built" % name)
    if isinstance(res, Exception):
        raise Failure("the %s scene failed: %s" % (name, str(res)[:3000]))
    return res


# ---------------------------------------------------------------- scenes

def scene_ahead(r):
    """HACK-002 depends on HACK-001; HACK-004 on HACK-002. Refused while HACK-001 is only claimed; started on its handed-in
    commit; done waits; an approval given early merges nothing; HACK-001 merges while HACK-002 is in progress."""
    paths = {"HACK-001": "src/f1.txt", "HACK-002": "src/f2.txt", "HACK-004": "src/f4.txt"}
    f = board(r, "ahead", paths, 3, {"HACK-002": "HACK-001", "HACK-004": "HACK-002"})
    judge(f)
    res = {"f": f}
    claim(r, f, 0, "HACK-001", now=1000000)
    res["w_claimed"] = wt_new(r, f, 1, "HACK-002", now=1000010)
    res["left_claimed"] = left_nothing(r, f, 1, "HACK-002")
    res["t1"], res["done1"] = hand_in(r, f, 0, "HACK-001", {"src/f1.txt": "ONE\n"}, now=1000020)
    res["status_before"] = uak(r, f, 1, "status", "--task", "HACK-002", now=1000021, env=NO_DEDUPE)
    res["plain"] = claim(r, f, 1, "HACK-002", now=1000022)
    res["w2"] = wt_new(r, f, 1, "HACK-002", now=1000030)
    w2 = wt_dir(f, 1, "HACK-002")
    res["w2_dir"] = w2
    res["w2_head"] = r.g(w2, "rev-parse", "HEAD", allowed=None).stdout.strip() if w2.exists() else ""
    res["claim2"] = show(r, f, "claims/HACK-002.md")
    res["task2"] = show(r, f, "tasks/HACK-002.md")
    res["status2"] = uak(r, f, 2, "status", "--task", "HACK-002", now=1000031, env=NO_DEDUPE)
    res["w4"] = wt_new(r, f, 2, "HACK-004", now=1000040)
    res["left4"] = left_nothing(r, f, 2, "HACK-004")
    if not w2.exists():
        return res
    res["tip2"] = commit(r, w2, {"src/f2.txt": "TWO\n"}, "Implement HACK-002")
    res["done2_early"] = done_at(r, w2, 1, "HACK-002", now=1000050)
    res["state2_early"] = field(show(r, f, "tasks/HACK-002.md"), "State")
    res["approve2_early"] = approve(f, "HACK-002", res["tip2"], now=1000051, allowed=None)
    res["merge2_early"] = at(r, w2, 1, "merge", "HACK-002", now=1000052)
    res["main_after_early"] = r.g(f.remote, "show", "main:src/f2.txt").stdout
    approve(f, "HACK-001", res["t1"], now=1000060)
    res["merge1"] = uak(r, f, 0, "merge", "HACK-001", now=1000070)
    res["rec1"] = show(r, f, "tasks/HACK-001.md")
    res["next2"] = at(r, w2, 1, "next", now=1000080, env=NO_DEDUPE)
    res["done2_unmerged"] = done_at(r, w2, 1, "HACK-002", now=1000090)
    r.g(w2, "fetch", "-q", "origin")
    r.g(w2, "merge", "-q", "--no-edit", "origin/main")
    r.g(w2, "push", "-q", "origin", "feat/hack-002")
    res["tip2b"] = r.g(w2, "rev-parse", "HEAD").stdout.strip()
    res["done2"] = done_at(r, w2, 1, "HACK-002", now=1000100)
    res["rec2"] = show(r, f, "tasks/HACK-002.md")
    res["status2_review"] = uak(r, f, 2, "status", "--task", "HACK-002", now=1000101, env=NO_DEDUPE)
    r.g(w2, "fetch", "-q", "origin")
    res["pr_files"] = r.g(w2, "diff", "--name-only", "origin/main..." + res["tip2b"]).stdout.split()
    res["review_msgs"] = messages(r, f, task="HACK-002")
    res["start2"] = r.run([r.bash, ".uak/bin/uak", "review", "HACK-002", "--start"], cwd=f.clones[0], env={
        "UAK_AGENT": "judge", "UAK_HUMAN": "", "UAK_NOW": "1000110", "UAK_REVIEW_MODE": "claims"}, allowed=None)
    return res


def scene_unread(r):
    """HACK-001 is handed in with its branch not pushed: HACK-002 cannot start on a commit the remote does not have."""
    f = board(r, "unread", {"HACK-001": "src/f1.txt", "HACK-002": "src/f2.txt"}, 2, {"HACK-002": "HACK-001"})
    res = {"f": f}
    claim(r, f, 0, "HACK-001", now=1000000)
    res["t1"], res["done1"] = hand_in(r, f, 0, "HACK-001", {"src/f1.txt": "ONE\n"}, now=1000010, push=False)
    res["w2"] = wt_new(r, f, 1, "HACK-002", now=1000020)
    res["left2"] = left_nothing(r, f, 1, "HACK-002")
    res["claim2"] = show(r, f, "claims/HACK-002.md")
    return res


def scene_redo(r):
    """HACK-001 is rejected and gets a new commit (no rewrite): HACK-002, which stands on its first hand-in, is told."""
    f = board(r, "redo", {"HACK-001": "src/f1.txt", "HACK-002": "src/f2.txt"}, 2, {"HACK-002": "HACK-001"})
    judge(f)
    res = {"f": f}
    claim(r, f, 0, "HACK-001", now=1000000)
    res["t1"], _ = hand_in(r, f, 0, "HACK-001", {"src/f1.txt": "ONE\n"}, now=1000010)
    res["w2"] = wt_new(r, f, 1, "HACK-002", now=1000020)
    w2 = wt_dir(f, 1, "HACK-002")
    if not w2.exists():
        return res
    commit(r, w2, {"src/f2.txt": "TWO\n"}, "Implement HACK-002")
    approve(f, "HACK-001", res["t1"], verdict="reject", now=1000030)
    res["msgs_reject"] = messages(r, f, task="HACK-002")
    res["t2"], res["redone1"] = hand_in(r, f, 0, "HACK-001", {"src/f1.txt": "ONE, fixed\n"}, now=1000040)
    res["claim2"] = show(r, f, "claims/HACK-002.md")
    res["msgs"] = messages(r, f, task="HACK-002")
    res["again1"] = uak(r, f, 0, "done", "HACK-001", "--pr", PR, "--evidence", "Fixture acceptance", now=1000050)
    res["msgs_again"] = messages(r, f, task="HACK-002")
    res["next_before"] = at(r, w2, 1, "next", now=1000060, env=NO_DEDUPE)
    r.g(w2, "fetch", "-q", "origin", f.branches[0])
    r.g(w2, "merge", "-q", "--no-edit", res["t2"])
    r.g(w2, "push", "-q", "origin", "feat/hack-002")
    res["next_merged"] = at(r, w2, 1, "next", now=1000070, env=NO_DEDUPE)
    res["hb"] = at(r, w2, 1, "heartbeat", "HACK-002", now=1000080)
    res["claim2_after"] = show(r, f, "claims/HACK-002.md")
    res["task2_after"] = show(r, f, "tasks/HACK-002.md")
    res["worklog2"] = show(r, f, field(res["task2_after"], "Worklog"))
    res["next_after"] = at(r, w2, 1, "next", now=1000090, env=NO_DEDUPE)
    return res


def scene_cancel(r):
    """HACK-002 and HACK-003 start on HACK-001 at the same instant; HACK-001 is cancelled. HACK-006 stands on HACK-005,
    which is released."""
    paths = {"HACK-001": "src/f1.txt", "HACK-002": "src/f2.txt", "HACK-003": "src/f3.txt", "HACK-005": "src/f5.txt",
             "HACK-006": "src/f6.txt"}
    f = board(r, "cancel", paths, 5, {"HACK-002": "HACK-001", "HACK-003": "HACK-001", "HACK-006": "HACK-005"})
    res = {"f": f}
    claim(r, f, 0, "HACK-001", now=1000000)
    res["t1"], _ = hand_in(r, f, 0, "HACK-001", {"src/f1.txt": "ONE\n"}, now=1000010)
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        a = pool.submit(wt_new, r, f, 1, "HACK-002", 1000020)
        b = pool.submit(wt_new, r, f, 2, "HACK-003", 1000020)
        res["w2"], res["w3"] = a.result(), b.result()
    res["c2"], res["c3"] = show(r, f, "claims/HACK-002.md"), show(r, f, "claims/HACK-003.md")
    claim(r, f, 3, "HACK-005", now=1000030)
    res["t5"], _ = hand_in(r, f, 3, "HACK-005", {"src/f5.txt": "FIVE\n"}, now=1000040)
    res["w6"] = wt_new(r, f, 4, "HACK-006", now=1000050)
    res["cancel1"] = uak(r, f, 0, "release", "HACK-001", "--cancel", "not needed", now=1000060)
    res["release5"] = uak(r, f, 3, "release", "HACK-005", now=1000070)
    for t in ("HACK-002", "HACK-003", "HACK-006"):
        res["claim-" + t] = show(r, f, "claims/%s.md" % t)
        res["task-" + t] = show(r, f, "tasks/%s.md" % t)
        res["msgs-" + t] = messages(r, f, task=t)
    w2 = wt_dir(f, 1, "HACK-002")
    if w2.exists():
        commit(r, w2, {"src/f2.txt": "TWO\n"}, "Implement HACK-002")
        res["done2"] = done_at(r, w2, 1, "HACK-002", now=1000080)
        res["next2"] = at(r, w2, 1, "next", now=1000090, env=NO_DEDUPE)
    w6 = wt_dir(f, 4, "HACK-006")
    if w6.exists():
        commit(r, w6, {"src/f6.txt": "SIX\n"}, "Implement HACK-006")
        res["done6"] = done_at(r, w6, 4, "HACK-006", now=1000100)
    res["state2_end"] = field(show(r, f, "tasks/HACK-002.md"), "State")
    return res


def scene_depth(r):
    """HACK-001 and HACK-002 are handed in; then a change to main's TASKS.md makes HACK-002 depend on HACK-001.
    HACK-003, which depends on HACK-002, would stand on two levels of unmerged work."""
    paths = {"HACK-001": "src/f1.txt", "HACK-002": "src/f2.txt", "HACK-003": "src/f3.txt"}
    f = board(r, "depth", paths, 3, {"HACK-003": "HACK-002"})
    judge(f)
    res = {"f": f}
    claim(r, f, 0, "HACK-001", now=1000000)
    hand_in(r, f, 0, "HACK-001", {"src/f1.txt": "ONE\n"}, now=1000010)
    claim(r, f, 1, "HACK-002", now=1000020)
    t2, _ = hand_in(r, f, 1, "HACK-002", {"src/f2.txt": "TWO\n"}, now=1000030)
    seed_main(r, f, ".uak/TASKS.md", lambda t: t.replace("- **Paths:** src/f2.txt\n- **Depends on:** ninguna",
                                                         "- **Paths:** src/f2.txt\n- **Depends on:** HACK-001", 1))
    approve(f, "HACK-002", t2, now=1000031)
    res["merge2"] = uak(r, f, 1, "merge", "HACK-002", now=1000032)
    res["main2"] = r.g(f.remote, "show", "main:src/f2.txt").stdout
    res["state2"] = field(show(r, f, "tasks/HACK-002.md"), "State")
    res["deps2"] = r.g(f.remote, "show", "main:.uak/TASKS.md").stdout
    res["w3_one"] = wt_new(r, f, 2, "HACK-003", now=1000040)
    res["left3"] = left_nothing(r, f, 2, "HACK-003")
    res["redone2"] = uak(r, f, 1, "done", "HACK-002", "--pr", PR, "--evidence", "Fixture acceptance", now=1000045)
    seed_main(r, f, ".uak/PROJECT.md", lambda t: t + "Ahead-Depth: 2\n")
    res["w3_two"] = wt_new(r, f, 2, "HACK-003", now=1000050)
    res["claim3"] = show(r, f, "claims/HACK-003.md")
    return res


SCENES = {"ahead": scene_ahead, "unread": scene_unread, "redo": scene_redo, "cancel": scene_cancel, "depth": scene_depth}


# ---------------------------------------------------------------- tests

def a_task_starts_on_a_dependency_in_review(r):
    res = scene("ahead")
    expect(res["done1"].returncode == 0, "HACK-001 is handed in: %s" % both(res["done1"])[-1500:])
    st = both(res["status_before"])
    expect("Starts on: HACK-001 at %s (branch task/agent-1;" % res["t1"] in st, "status says where it would start: %s" % st[-2000:])
    w2 = both(res["w2"])
    expect(res["w2"].returncode == 0 and "WT_READY: HACK-002" in w2, "wt new HACK-002 passes: %s" % w2[-3000:])
    expect(res["w2_head"] == res["t1"], "the branch is made from the handed-in commit %s: %s" % (res["t1"], res["w2_head"]))
    for rec in (res["claim2"], res["task2"]):
        expect(field(rec, "Ahead-On") == "HACK-001" and field(rec, "Ahead-Commit") == res["t1"],
               "the claim and the record say which task and which commit: %s" % rec)
    expect(field(res["task2"], "Task-Base") == res["t1"], "its base is the commit it stands on: %s" % res["task2"])
    expect("AHEAD: HACK-002 starts on HACK-001's handed-in commit %s" % res["t1"][:7] in w2, "the claim says so: %s" % w2[-3000:])
    p = both(res["plain"])
    expect(res["plain"].returncode == 3 and "task/agent-2 does not contain it" in p and "bash .uak/bin/wt new HACK-002" in p,
           "a claim on a branch made from main is refused with the command that starts it right: %s" % p[-2000:])
    st = both(res["status2"])
    expect("Stands on: HACK-001's handed-in commit %s (HACK-001 is REVIEW, not merged)" % res["t1"][:7] in st, "status: %s" % st[-2000:])
    un = scene("unread")
    w = both(un["w2"])
    expect(un["done1"].returncode == 0, "the unpushed hand-in: %s" % both(un["done1"])[-1500:])
    expect(un["w2"].returncode == 3 and "is not on origin" in w and "uak wait HACK-001 --for integrated" in w,
           "a commit the remote lacks is refused with the wait: %s" % w[-2000:])
    expect(un["left2"] and un["claim2"] == "", "nothing is left: no branch, no worktree, no claim: %s" % un["claim2"])
    ca = scene("cancel")
    for k, t in (("w2", "HACK-002"), ("w3", "HACK-003")):
        expect(ca[k].returncode == 0, "%s starts at the same instant as the other: %s" % (t, both(ca[k])[-2000:]))
    for k in ("c2", "c3"):
        expect(field(ca[k], "Ahead-On") == "HACK-001" and field(ca[k], "Ahead-Commit") == ca["t1"], "both stand on it: %s" % ca[k])
    return "branch from %s, recorded, status; unpushed refused; two at once" % res["t1"][:7]


def a_dependency_only_claimed_is_still_refused(r):
    res = scene("ahead")
    w = both(res["w_claimed"])
    expect(res["w_claimed"].returncode == 3 and "CONFLICT: HACK-002 depends on HACK-001; claim it after INTEGRATED" in w,
           "refused as before: %s" % w[-2000:])
    expect(res["left_claimed"], "nothing left by the refused wt new")
    w4 = both(res["w4"])
    expect(res["w4"].returncode == 3 and "CONFLICT: HACK-004 depends on HACK-002; claim it after INTEGRATED" in w4,
           "a task standing ahead (CLAIMED) is not a base either: %s" % w4[-2000:])
    expect(res["left4"], "nothing left by the second refusal")
    return "CLAIMED refused twice, nothing left"


def done_waits_for_the_dependency(r):
    res = scene("ahead")
    early = both(res["done2_early"])
    expect(res["done2_early"].returncode == 3 and "HACK-001 is REVIEW, not INTEGRATED" in early and
           "uak wait HACK-001 --for integrated" in early, "done waits for the dependency: %s" % early[-2000:])
    expect(res["state2_early"] == "CLAIMED", "still CLAIMED: %s" % res["state2_early"])
    expect(res["merge2_early"].returncode != 0 and res["main_after_early"] == "file 2\n",
           "an approval before the dependency merges nothing: %s / %s" % (both(res["merge2_early"])[-1500:], res["main_after_early"]))
    expect(res["merge1"].returncode == 0 and field(res["rec1"], "State") == "INTEGRATED", "HACK-001 merges: %s" % both(res["merge1"])[-2000:])
    m = field(res["rec1"], "Merge-Commit")
    nx = both(res["next2"])
    expect("AHEAD: HACK-001 is integrated (%s)" % m[:7] in nx and "git merge --no-edit origin/main" in nx, "next says take the base in: %s" % nx[-2000:])
    um = both(res["done2_unmerged"])
    expect(res["done2_unmerged"].returncode == 3 and "does not contain %s" % m[:7] in um and "git merge --no-edit origin/main" in um,
           "done asks for the base, merged in: %s" % um[-2000:])
    d = both(res["done2"])
    expect(res["done2"].returncode == 0 and field(res["rec2"], "State") == "REVIEW", "then it is handed in: %s" % d[-3000:])
    expect(field(res["rec2"], "Task-Base") == m, "the base is the real base now: %s" % res["rec2"])
    expect(field(res["rec2"], "Ahead-Result").startswith("paid: HACK-001 integrated in %s" % m[:7]), "the outcome is recorded: %s" % res["rec2"])
    expect(res["pr_files"] == ["src/f2.txt"], "the PR shows only its own change: %s" % res["pr_files"])
    expect("are HACK-001's, reviewed as HACK-001 and not under this review" in d and res["t1"][:7] in d, "the hand-in names them: %s" % d[-3000:])
    rv = [l for l in res["review_msgs"] if " | review | " in l]
    expect(rv and "stood on HACK-001's %s" % res["t1"][:7] in rv[-1], "the reviewer's message says it: %s" % rv)
    s2 = both(res["start2"])
    expect(res["start2"].returncode == 0 and "AHEAD: HACK-002 started on HACK-001's handed-in commit %s" % res["t1"][:7] in s2
           and "not under this review" in s2, "review --start names the dependency's commits: %s" % s2[-2000:])
    dp = scene("depth")
    m2 = both(dp["merge2"])
    expect(dp["merge2"].returncode != 0 and "HACK-002 depends on HACK-001, which is REVIEW, not INTEGRATED: the gate merges nothing" in m2
           and dp["main2"] == "file 2\n" and dp["state2"] == "REVIEW",
           "the gate refuses a task whose Depends on gained a dependency in REVIEW, approved or not: %s / %s" % (m2[-2000:], dp["main2"]))
    st = both(res["status2_review"])
    expect("Stood on: HACK-001's handed-in commit %s" % res["t1"][:7] in st, "status for the reviewer: %s" % st[-2000:])
    return "refused, merge refused, base asked, handed in with only its file"


def a_new_commit_of_the_dependency_reaches_the_owner(r):
    res = scene("redo")
    expect(res["w2"].returncode == 0, "HACK-002 starts: %s" % both(res["w2"])[-2000:])
    expect(not [l for l in res["msgs_reject"] if "agent-2" in l.split(" | ")[3]], "the reject alone sends nothing: %s" % res["msgs_reject"])
    expect(res["redone1"].returncode == 0, "HACK-001 handed in again: %s" % both(res["redone1"])[-1500:])
    told = [l for l in res["msgs"] if l.split(" | ")[3] == "agent:agent-2"]
    expect(len(told) == 1 and res["t2"] in told[0] and "git merge --no-edit %s" % res["t2"] in told[0], "one message with the commit: %s" % told)
    expect(field(res["claim2"], "Ahead-Take") == res["t2"] and field(res["claim2"], "Ahead-Commit") == res["t1"], "recorded: %s" % res["claim2"])
    expect(len([l for l in res["msgs_again"] if l.split(" | ")[3] == "agent:agent-2"]) == 1, "the same commit again sends nothing: %s" % res["msgs_again"])
    nb = both(res["next_before"])
    expect("AHEAD: HACK-001 was handed in again at %s" % res["t2"][:7] in nb, "next says it: %s" % nb[-2000:])
    expect("handed in again" not in both(res["next_merged"]), "merged in: next says it no more: %s" % both(res["next_merged"])[-2000:])
    expect(res["hb"].returncode == 0 and field(res["claim2_after"], "Ahead-Commit") == res["t2"] and field(res["claim2_after"], "Ahead-Take") == "",
           "the heartbeat records the take-in: %s / %s" % (both(res["hb"])[-1500:], res["claim2_after"]))
    expect(field(res["task2_after"], "Ahead-Redos") == "1", "counted: %s" % res["task2_after"])
    expect("ahead: took in HACK-001's %s" % res["t2"][:7] in res["worklog2"], "in the worklog: %s" % res["worklog2"][-1500:])
    expect("handed in again" not in both(res["next_after"]), "next is quiet: %s" % both(res["next_after"])[-1500:])
    return "one message, next until merged in, heartbeat records it"


def a_cancelled_dependency_blocks_the_task(r):
    res = scene("cancel")
    expect(res["cancel1"].returncode == 0 and res["release5"].returncode == 0, "cancel and release: %s %s" % (
        both(res["cancel1"])[-1500:], both(res["release5"])[-1500:]))
    expect(res["w6"].returncode == 0, "HACK-006 starts on HACK-005: %s" % both(res["w6"])[-2000:])
    for t, how in (("HACK-002", "cancelled"), ("HACK-003", "cancelled"), ("HACK-006", "released")):
        c, k = res["claim-" + t], res["task-" + t]
        expect(field(c, "State") == "BLOCKED" and field(k, "State") == "BLOCKED", "%s is BLOCKED: %s" % (t, c))
        expect(how in field(k, "Ahead-Lost"), "%s says why (%s): %s" % (t, how, k))
        told = [l for l in res["msgs-" + t] if " | blocker | " in l]
        expect(len(told) == 1 and how in told[0], "%s's owner is told once: %s" % (t, res["msgs-" + t]))
    d2 = both(res["done2"])
    expect(res["done2"].returncode == 3 and "HACK-001 is CANCELLED, not INTEGRATED" in d2, "nothing of it is handed in: %s" % d2[-2000:])
    d6 = both(res["done6"])
    expect(res["done6"].returncode == 3 and "HACK-005 is AVAILABLE, not INTEGRATED" in d6, "nor of the other: %s" % d6[-2000:])
    expect(res["state2_end"] == "BLOCKED", "still BLOCKED: %s" % res["state2_end"])
    expect("AHEAD: HACK-002 is BLOCKED" in both(res["next2"]), "next says so: %s" % both(res["next2"])[-2000:])
    return "three tasks BLOCKED with the reason, one message each, done refused"


def the_depth_is_bounded(r):
    res = scene("depth")
    expect("- **Depends on:** HACK-001" in res["deps2"], "the fixture made HACK-002 depend on HACK-001: %s" % res["deps2"][-800:])
    w = both(res["w3_one"])
    expect(res["w3_one"].returncode == 3 and "HACK-002 (REVIEW, not merged) stands on unmerged work itself: HACK-002 depends on HACK-001 (REVIEW)" in w
           and "Ahead-Depth is 1" in w, "two levels refused by default: %s" % w[-2000:])
    expect(res["left3"], "nothing left")
    d = both(res["redone2"])
    expect(res["redone2"].returncode == 3 and "HACK-001 is REVIEW, not INTEGRATED" in d, "HACK-002 cannot hand in again either: %s" % d[-2000:])
    w2 = both(res["w3_two"])
    expect(res["w3_two"].returncode == 0 and field(res["claim3"], "Ahead-On") == "HACK-002", "Ahead-Depth: 2 lets it: %s" % w2[-2000:])
    return "depth 2 refused at 1, allowed at 2"


TESTS = [a_task_starts_on_a_dependency_in_review, a_dependency_only_claimed_is_still_refused, done_waits_for_the_dependency,
         a_new_commit_of_the_dependency_reaches_the_owner, a_cancelled_dependency_blocks_the_task, the_depth_is_bounded]
NEEDS = {"a_task_starts_on_a_dependency_in_review": ["ahead", "unread", "cancel"], "a_dependency_only_claimed_is_still_refused": ["ahead"],
         "done_waits_for_the_dependency": ["ahead", "depth"], "a_new_commit_of_the_dependency_reaches_the_owner": ["redo"],
         "a_cancelled_dependency_blocks_the_task": ["cancel"], "the_depth_is_bounded": ["depth"]}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--case")
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args()
    tests = [t for t in TESTS if not args.case or t.__name__ == args.case]
    scenes = sorted({s for t in tests for s in NEEDS[t.__name__]})
    tmp = tempfile.mkdtemp(prefix="uak-claim-ahead-")
    try:
        r = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))

        def build(name):
            started = time.monotonic()
            try:
                _results[name] = SCENES[name](r)
            except Exception as exc:  # noqa: BLE001
                _results[name] = exc
            return name, time.monotonic() - started

        def one_test(test):
            started = time.monotonic()
            try:
                return test.__name__, True, "%s, %.1fs" % (test(r), time.monotonic() - started)
            except Exception as exc:  # noqa: BLE001
                return test.__name__, False, str(exc)[:3000]

        with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as pool:
            for name, secs in pool.map(build, scenes):
                print("scene %s %.1fs" % (name, secs), flush=True)
            results = list(pool.map(one_test, tests))
    finally:
        rmtree(tmp)
    for name, ok, info in results:
        print(("PASS " if ok else "FAIL ") + name + " (" + info + ")")
    passed = sum(1 for _, ok, _ in results if ok)
    print("CLAIM_AHEAD_RESULT %s passed=%d failed=%d" % ("PASS" if passed == len(results) else "FAIL", passed, len(results) - passed))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
