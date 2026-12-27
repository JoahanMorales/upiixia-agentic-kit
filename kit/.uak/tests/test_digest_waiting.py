#!/usr/bin/env python3
"""UAK-453: `uak digest` lists what waits on a person or a lead, one line each with the command to run.
Why (seen 2026-12-16, main 2f26f717b): the digest listed REVIEW and BLOCKED tasks with their Next and did not tell an approved
task from one waiting for a reviewer; it said nothing of the human queue, of tasks the freeze blocks, of a task whose branch is
already on the base, or of commits on the base that belong to no task. In the largest project the orchestrator called
`uak status` 56 times through grep, cut and awk to find "approved, not merged"; one older project ended with 9 tasks open in the
ledger whose pull requests were merged; in another about 120 of 155 commits on main were made outside any task.
After: right under its title the digest prints "Waiting on a person or a lead:" and, in this order, the approved tasks not
merged, the human queue with its reason, the tasks in flight the freeze blocks, the tasks whose tip is already on the local
REMOTE/BASE, the count of commits there that belong to no task and the clean worktrees of integrated tasks. 15 lines at most,
no forge call, nothing written, nothing printed when nothing waits, and no process more for a project with more records.
One fixture carries the six plan cases (real Git, a local bare remote, the records written straight on claims).
Round 4 (amend 2026-12-22, after the third review): the first line too says what to ask, never "is approved": its fixture is
built with the real flow (claim, commit, push, done, a review by another agent, that reviewer retired) in sprint and in
marathon, and every printed command runs as the person the line names. The worktree states are in test_digest_worktrees.py
(each file at most 200 s on Windows), which imports this file's helpers.
Round 5 (after the fourth review): one row for EACH condition the first line reads of a review file (the commit, Owner,
Command, Eligible-Via, a reviewer who is not the owner), each differing from the accepted row in that one thing; and a task
whose branch moved after its approval is not told to ask for a merge that `uak merge` answers with MERGE_WAIT: its line says
what a merge takes and who hands it in again, built with the real flow in sprint and in marathon (Linux and macOS; on
Windows the line is held by a record)."""
import argparse
import os
import re
import tempfile
import time
from pathlib import Path

from test_claims_perf import processes
from test_hack import Runner, expect, resolve_binary
from test_v592 import bash_major

NOW = "1000400"
# Round 5: four digests and two pushes of records that read nothing Windows reads differently (the clock against the
# freeze, a freeze a human moved, 14 items against 15, the kit's cleaner missing) run on Linux and macOS only: each `uak`
# call costs about 4 s on Windows and the file took 189 s of its 200 there (run of b83923767). Each skip says so in its
# case's result; what Windows could read differently (paths, CRLF, the commands as printed) runs there as before.
WINDOWS = os.name == "nt"
HEAD = "Waiting on a person or a lead:"
ESC = "\x1b"
STATE = {}


def record(tid, state, **fields):
    text = "# %s\nID: %s\nState: %s\n" % (tid, tid, state)
    for key, value in fields.items():
        text += "%s: %s\n" % (key.replace("_", "-"), value)
    return text


def push_claims(r, f, put):
    """Files written straight on the claims branch, one commit: {path under claims: text}."""
    STATE["n"] = STATE.get("n", 0) + 1
    work = r.scratch / ("claims-%d" % STATE["n"])
    r.g(r.scratch, "clone", "-q", "--branch", "claims", f.remote, work)
    r.g(work, "config", "user.name", "Fixture")
    r.g(work, "config", "user.email", "fixture@example.invalid")
    for path, text in put.items():
        (work / path).parent.mkdir(parents=True, exist_ok=True)
        (work / path).write_bytes(text.encode("utf-8"))
    r.g(work, "add", "-A")
    r.g(work, "commit", "-q", "-m", "records")
    r.g(work, "push", "-q", "origin", "claims")


def commit(r, repo, name, message, text="x\n"):
    (repo / name).parent.mkdir(parents=True, exist_ok=True)
    (repo / name).write_text(text, encoding="utf-8")
    r.g(repo, "add", "-A")
    r.g(repo, "commit", "-q", "-m", message)
    return r.g(repo, "rev-parse", "HEAD").stdout.strip()


def digest(r, f, now=NOW, extra=None):
    env = {"UAK_AGENT": "agent-1", "UAK_REMOTE": "origin", "UAK_HUMAN": "", "UAK_NOW": now, "UAK_DEDUPE": "off"}
    env.update(extra or {})
    out = r.run([r.bash, ".uak/bin/uak", "digest"], cwd=f.worktrees[0], env=env, allowed=None)
    expect(out.returncode == 0, "uak digest: rc %d: %s" % (out.returncode, (out.stdout + out.stderr)[-1500:]))
    return out.stdout


def block(out):
    """The lines of the new section: from its title to the first line the digest printed before this task."""
    lines = out.splitlines()
    if HEAD not in lines:
        return []
    got = []
    for line in lines[lines.index(HEAD) + 1:]:
        if line.startswith(("No pending reviews", "Rule: ", "Capacity: ", "Merged without", "Everything on one page", "- ", "  ")) \
                or " | REVIEW | " in line or " | BLOCKED | " in line or " | STALLED | " in line:
            break
        got.append(line)
    return got


def tasks(n):
    return {"HACK-%03d" % i: "src/t%02d/" % i for i in range(1, n + 1)}


def approval(tid, sha, verdict="approve", eol="\n", reviewer="agent-2", owner=None, without=None):
    """A review file; with an owner, every field `uak review` writes (what a merge takes when the SHA is the tip), less
    the one field named by `without`."""
    text = "ID: %s\nSHA: %s\nVerdict: %s\nReviewer: %s\nReviewed: 1000100\n" % (tid, sha, verdict, reviewer)
    if owner:
        for line in ("Owner: %s" % owner, "Command: uak review", "Eligible-Via: fixture"):
            if not (without and line.startswith(without + ": ")):
                text += line + "\n"
    return text.replace("\n", eol)


def fixture(r):
    """What must be listed, and next to each what must not:
    to merge    HACK-001 (its review file with CRLF); not HACK-018 (approved at an older commit), HACK-019 (rejected),
                HACK-017 (CANCELLED, a forged second State line says REVIEW), `bad id-001` (a file name that is no ID),
                HACK-020 (a review file that approves its tip without the Owner, Command and Eligible-Via `uak review` writes);
                HACK-021 too, with `uak merge`: its approved tip, on origin/empty-021, is an EMPTY commit that is not on the
                base: no file of its own reads there, so nothing says its work was squashed (integrate would refuse it);
                its record names that branch, which is still AT the approved commit: the line as before round 5
    one reason  (round 5) five tasks of agent-2 at the same Task-Tip as HACK-001, each with a review file that differs from
    each, not   an accepted one in ONE thing: HACK-022 every field, by agent-1, of an OLDER commit; HACK-023 no Command;
    listed      HACK-024 no Eligible-Via; HACK-025 no Owner; HACK-026 every field, by its owner agent-2 itself
    moved       HACK-027 (round 5): every field, by agent-1, of its Task-Tip, and origin/moved-027 is one commit further:
                `uak merge` would answer MERGE_WAIT (stale approval), so the line does not print it
    human queue HACK-002 (its review file is whole and approves an OLDER commit than the one handed in: both forms, as
                integrate takes an agent's command there in sprint and answers that a human records it in marathon);
                not HACK-006 (INTEGRATED, a stale queue entry), HACK-019 (its entry says RETURNED, not HUMAN)
    frozen      HACK-003 (CLAIMED), HACK-011 (BLOCKED); not HACK-008 (the first Freeze-Allowed of its section says yes; the
                section of HACK-003 says no and then yes), HACK-009 and others (a line of ALLOW.md), HACK-012 (AVAILABLE)
    on the base HACK-004 (REVIEW, Task-Tip, no branch ref), HACK-010 (AVAILABLE, origin/feat/hack-010), HACK-013 (CLAIMED, the
                remote branch), HACK-014 (REVIEW, its Task-Tip fast-forwarded onto main, its review a REJECT: the human's
                form only, as for HACK-004 with no review at all); not HACK-003 (its branch is at
                main's tip: no commit of its own), HACK-015 (its branch is at its Task-Base), HACK-011 (BLOCKED),
                HACK-009 (claimed a moment ago), HACK-012 (AVAILABLE; the branch its old record names is on the base, but
                integrate reads feat/hack-012 only, which nobody made)
    raw text    a line of DECISIONS.md and a message for humans with ESC, BEL and a bidi override
    commits     main: root, A and B (direct), C (HACK-014's), then five merges by hand: HACK-004 (2 commits), HACK-006 (1,
                its record names the merge), HACK-010 (1), HACK-013 (1), a hotfix of no task (1). 15 commits; A, B, the
                hotfix and its merge belong to no task
    worktrees   HACK-005 (clean); not HACK-007 (an untracked file), HACK-003 (not integrated), HACK-006 (a folder of the same length that is not MAIN-wt), HACK-016 (upper case folder), OLD-12 (wt rm takes no such ID)"""
    if "f" in STATE:
        return STATE["f"]
    f = r.fixture("waiting", paths=tasks(27), count=1)
    f.claim(0, "HACK-009")
    seed, clone = f.seed, f.clones[0]
    root = r.g(seed, "rev-parse", "HEAD").stdout.strip()
    tips = {}
    for name, files in (("feat/hack-004", 2), ("feat/hack-006", 1), ("feat/hack-010", 1), ("feat/hack-013", 1), ("hotfix", 1)):
        r.g(seed, "checkout", "-q", "-b", name, root)
        for i in range(files):
            tips[name] = commit(r, seed, "src/%s/%d.txt" % (name.replace("/", "-"), i), "%s: %d" % (name, i))
    r.g(seed, "checkout", "-q", "-b", "empty-021", root)
    r.g(seed, "commit", "-q", "--allow-empty", "-m", "twenty-one: no file")
    tips["empty-021"] = r.g(seed, "rev-parse", "HEAD").stdout.strip()
    r.g(seed, "checkout", "-q", "-b", "moved-027", root)
    tips["approved-027"] = commit(r, seed, "src/t27/a.txt", "twenty-seven: handed in and approved")
    tips["moved-027"] = commit(r, seed, "src/t27/b.txt", "twenty-seven: one more commit, not handed in")
    r.g(seed, "checkout", "-q", "main")
    project = (seed / ".uak/PROJECT.md").read_text(encoding="utf-8") + "Freeze-Epoch: 1000300\n"
    backlog = (seed / ".uak/TASKS.md").read_text(encoding="utf-8")
    for old, new in (("- **Paths:** src/t08/", "- **Paths:** src/t08/\n- **Freeze-Allowed:** yes\n- **Freeze-Allowed:** no"),
                     ("- **Paths:** src/t03/", "- **Paths:** src/t03/\n- **Freeze-Allowed:** no\n- **Freeze-Allowed:** yes")):
        expect(old in backlog, "the fixture's backlog changed: " + old)
        backlog = backlog.replace(old, new)
    (seed / ".uak/TASKS.md").write_text(backlog, encoding="utf-8")
    commit(r, seed, ".uak/PROJECT.md", "direct: the freeze", project)
    tips["direct"] = commit(r, seed, "notes.txt", "direct: notes")
    tips["ff"] = commit(r, seed, "src/t14/a.txt", "fourteen, fast-forwarded")
    merges = {}
    for name in ("feat/hack-004", "feat/hack-006", "feat/hack-010", "feat/hack-013", "hotfix"):
        r.g(seed, "merge", "-q", "--no-ff", "-m", "Merged by hand: " + name, name)
        merges[name] = r.g(seed, "rev-parse", "HEAD").stdout.strip()
    r.g(seed, "branch", "other-012", tips["hotfix"])
    r.g(seed, "push", "-q", "origin", "main", "feat/hack-013", "feat/hack-010", "other-012", "empty-021", "moved-027")
    r.g(clone, "fetch", "-q", "origin")
    r.g(clone, "branch", "feat/hack-015", tips["feat/hack-006"])
    wts = f.base / "agent-1-wt"
    for path, how in ((wts / "hack-005", ["-b", "feat/hack-005"]), (wts / "hack-007", ["-b", "feat/hack-007"]),
                      (wts / "hack-003", ["-b", "feat/hack-003"]), (f.base / "other-root" / "hack-006", ["--detach"]),
                      (wts / "HACK-016", ["--detach"]), (wts / "old-12", ["--detach"])):
        r.g(clone, "worktree", "add", "-q", *how, path, "origin/main")
    (wts / "hack-007" / "left-over.txt").write_text("not committed\n", encoding="utf-8")
    sha, old = "a" * 40, "d" * 40
    owner_1 = "agent-1" + ESC + "]0;pwn\x07"
    put = {
        "tasks/HACK-001.md": record("HACK-001", "REVIEW", Owner=owner_1, Branch="feat/hack-001", Task_Tip=sha,
                                    Updated="1000000", PR="https://example.invalid/pull/1", Next="wait"),
        "reviews/HACK-001.md": approval("HACK-001", sha, eol="\r\n", owner=owner_1),
        "tasks/HACK-002.md": record("HACK-002", "REVIEW", Owner="agent-1", Branch="feat/hack-002", Task_Tip=sha, Updated="1000000",
                                    Next="wait" + ESC + "[2J", PR="https://example.invalid/pull/2\x07"),
        "reviews/HACK-002.md": approval("HACK-002", old, owner="agent-1"),
        "queue/HACK-002.md": "ID: HACK-002\nState: HUMAN\nOwner: agent-1\nUpdated: 1000200\nReason: Smoke red" + ESC + "[31m: exit 2\x07 \u202egnp\n",
        "tasks/HACK-003.md": record("HACK-003", "CLAIMED", Owner="agent-3", Branch="feat/hack-003", Task_Base=root, Next="build"),
        "tasks/HACK-004.md": record("HACK-004", "REVIEW", Owner="agent-4", Branch="feat/hack-004", Task_Tip=tips["feat/hack-004"],
                                    Task_Base=root, Updated="1000000", Next="wait"),
        "tasks/HACK-005.md": record("HACK-005", "INTEGRATED", Owner="agent-5", Branch="feat/hack-005"),
        "tasks/HACK-006.md": record("HACK-006", "INTEGRATED", Owner="agent-6", Branch="feat/hack-006", Task_Tip=tips["feat/hack-006"],
                                    Merge_Commit=merges["feat/hack-006"]),
        "queue/HACK-006.md": "ID: HACK-006\nState: HUMAN\nOwner: agent-6\nUpdated: 1000200\nReason: stale\n",
        "tasks/HACK-007.md": record("HACK-007", "INTEGRATED", Owner="agent-7", Branch="feat/hack-007"),
        "tasks/HACK-008.md": record("HACK-008", "CLAIMED", Owner="agent-8" + ESC + "[31m", Branch="feat/hack-008", Next="build",
                                    Progress_Changed="900000", Progress="3 commit(s)" + ESC + "c \u00b7 4 files \u00b7 more"),
        "tasks/HACK-010.md": record("HACK-010", "AVAILABLE", Branch="feat/hack-010", Task_Base=root),
        "tasks/HACK-011.md": record("HACK-011", "BLOCKED", Owner="agent-2", Branch="feat/hack-010", Task_Base=root, Next="blocked"),
        "tasks/HACK-012.md": record("HACK-012", "AVAILABLE", Branch="other-012", Task_Base=root),
        "DECISIONS.md": "# DECISIONS\n- 1000000 | HACK-001 | red" + ESC + "[31m then\x07 \u202eterces | Why: a test\n"
                        "- 1000001 | HACK-002 | a line that ends in CR and LF | Why: an editor on Windows\r\n",
        "tasks/HACK-013.md": record("HACK-013", "CLAIMED", Owner="agent-2", Branch="feat/hack-013", Task_Base=root, Next="build"),
        "tasks/HACK-014.md": record("HACK-014", "REVIEW", Owner="agent-2", Task_Tip=tips["ff"], Task_Base=tips["direct"], Updated="1000000", Next="wait"),
        "reviews/HACK-014.md": approval("HACK-014", tips["ff"], verdict="reject", owner="agent-2", reviewer="agent-1"),
        "tasks/HACK-015.md": record("HACK-015", "CLAIMED", Owner="agent-2", Branch="feat/hack-015", Task_Base=tips["feat/hack-006"], Next="build"),
        "tasks/HACK-016.md": record("HACK-016", "INTEGRATED", Owner="agent-2"),
        "tasks/HACK-017.md": record("HACK-017", "CANCELLED", Note="x", State="REVIEW", Task_Tip=sha),
        "reviews/HACK-017.md": approval("HACK-017", sha),
        "tasks/HACK-018.md": record("HACK-018", "REVIEW", Owner="agent-2", Task_Tip=sha, Updated="1000000", Next="wait"),
        "reviews/HACK-018.md": approval("HACK-018", old),
        "tasks/HACK-019.md": record("HACK-019", "REVIEW", Owner="agent-2", Task_Tip=sha, Updated="1000000", Next="wait"),
        "reviews/HACK-019.md": approval("HACK-019", sha, verdict="reject"),
        "queue/HACK-019.md": "ID: HACK-019\nState: RETURNED\nOwner: agent-2\nUpdated: 1000200\nReason: the train left it\n",
        "tasks/HACK-020.md": record("HACK-020", "REVIEW", Owner="agent-2", Task_Tip=sha, Updated="1000000", Next="wait"),
        "reviews/HACK-020.md": approval("HACK-020", sha),
        "tasks/HACK-021.md": record("HACK-021", "REVIEW", Owner="agent-2", Branch="empty-021", Task_Tip=tips["empty-021"],
                                    Updated="1000000", Next="wait"),
        "reviews/HACK-021.md": approval("HACK-021", tips["empty-021"], owner="agent-2", reviewer="agent-1"),
        "reviews/HACK-022.md": approval("HACK-022", old, owner="agent-2", reviewer="agent-1"),
        "reviews/HACK-023.md": approval("HACK-023", sha, owner="agent-2", reviewer="agent-1", without="Command"),
        "reviews/HACK-024.md": approval("HACK-024", sha, owner="agent-2", reviewer="agent-1", without="Eligible-Via"),
        "reviews/HACK-025.md": approval("HACK-025", sha, owner="agent-2", reviewer="agent-1", without="Owner"),
        "reviews/HACK-026.md": approval("HACK-026", sha, owner="agent-2", reviewer="agent-2"),
        "tasks/HACK-027.md": record("HACK-027", "REVIEW", Owner="agent-2", Branch="moved-027", Task_Tip=tips["approved-027"],
                                    Updated="1000000", Next="wait"),
        "reviews/HACK-027.md": approval("HACK-027", tips["approved-027"], owner="agent-2", reviewer="agent-1"),
        "tasks/OLD-12.md": record("OLD-12", "INTEGRATED", Owner="agent-2"),
        "tasks/bad id-001.md": record("bad id-001", "REVIEW", Owner="agent-2", Task_Tip=sha, Updated="1000000", Next="wait"),
        "reviews/bad id-001.md": approval("bad id-001", sha),
        "backlog/ALLOW.md": "# Freeze exceptions (uak allow)\n\n" + "".join(
            "- HACK-%03d | 1000350 | ana | demo fix\n" % i for i in (1, 2, 9, 15, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27)),
    }
    for tid, _ in ONE_REASON:
        put["tasks/%s.md" % tid] = record(tid, "REVIEW", Owner="agent-2", Task_Tip=sha, Updated="1000000", Next="wait")
    push_claims(r, f, put)
    f.hack(0, "msg", "human", "please look" + ESC + "[2J at\x07 \u202eti")
    STATE["f"], STATE["tips"] = f, tips
    STATE["out"] = digest(r, f)
    return f


FROZEN = "%s (%s): the freeze blocks uak merge %s; a human allows it: UAK_HUMAN=NAME bash .uak/bin/uak allow %s --reason \"TEXT\""
HUMAN = 'UAK_HUMAN=NAME UAK_AGENT= bash .uak/bin/uak integrate %s --reason "TEXT"'
ON_REVIEW = ("%s (REVIEW): its tip %s is already on origin/main; that commit has no approval a merge takes, a human records it "
             "and says why: " + HUMAN)
IF_HUMAN = " \u00b7 if it answers that a human records it: "
# The two forms, wherever a review file approves: the agent's command and, after it, the human's (two IDs).
BOTH = "an agent asks to record it: bash .uak/bin/uak integrate %s" + IF_HUMAN + HUMAN
ON_APPROVED = "%s (REVIEW): its tip %s is already on origin/main; " + BOTH
IF_MERGE_HUMAN = " \u00b7 if it answers MERGE_HUMAN, a human decides: if its pull request is fine, merge it on the forge, then "
# The first line (ID, owner, ID, ID, ID): what the owner asks, and the way out the kit's own MERGE_HUMAN answer gives a person.
TO_MERGE = "%s (REVIEW): its owner %s asks to merge it: bash .uak/bin/uak merge %s" + IF_MERGE_HUMAN + BOTH
# The same task once its work reads on the base with its tip not there (ID, tip, ID, ID).
SQUASHED = ("%s (REVIEW): its tip %s is not on origin/main (as fetched here), yet every file its own commits changed reads there as "
            "the tip has it, as a squash merge leaves it; " + BOTH)
IN_QUEUE = "%s is in the human queue: %s \u00b7 if its pull request is fine, merge it on the forge, then "
ON_CLAIMED = ("%s (CLAIMED): %s; %sits owner %s records it: bash .uak/bin/uak integrate %s \u00b7 or a human, saying why: " + HUMAN)
ON_AVAILABLE = ("%s (AVAILABLE): origin/feat/%s (as fetched here) is at %s, already on origin/main; while origin has that branch, "
                "any agent records it: bash .uak/bin/uak integrate %s")
FETCHED = "origin/%s (as fetched here) is at %s, already on origin/main"
WHILE = "while origin has that branch, "
# A task whose branch moved after its approval (ID, the approved commit, the branch, where it is now, the approved commit,
# the owner): no `uak merge` to run blind (it answers MERGE_WAIT unless the new commits only merge the base), and no
# `uak done` either: its --pr and --evidence are the owner's to write.
MOVED = ("%s (REVIEW): a review approves %s and origin/%s (as fetched here) is now at %s: uak merge takes that commit only if all "
         "after %s are clean merges of origin/main; if not, it needs a review first: its owner %s hands it in again (uak done)")
# Round 5: each of these is refused for ONE reason (the others of its review file are in order): the condition it pins.
ONE_REASON = (
    ("HACK-022", "its review file, whole and by another agent, approves an OLDER commit than the one handed in (Task-Tip)"),
    ("HACK-023", "its review file has no `Command: uak review` (not written by the kit's command)"),
    ("HACK-024", "its review file has no Eligible-Via (`uak review` writes why the reviewer could review)"),
    ("HACK-025", "its review file has no Owner (`uak review` writes whose work it approved)"),
    ("HACK-026", "its review file, whole, is signed by the task's owner itself"))
L1 = TO_MERGE % ("HACK-001", "agent-1?]0;pwn?", "HACK-001", "HACK-001", "HACK-001")
L1B = TO_MERGE % ("HACK-021", "agent-2", "HACK-021", "HACK-021", "HACK-021")
L2 = IN_QUEUE % ("HACK-002", "Smoke red?[31m: exit 2? ?gnp") + BOTH % ("HACK-002", "HACK-002")
L3 = [FROZEN % (t, s, t, t) for t, s in (("HACK-003", "CLAIMED"), ("HACK-011", "BLOCKED"))]
OUTSIDE = ("%s of the %s commits on origin/main (as fetched here) belong to no task (no record names them as Merge-Commit and no "
           "merge of a task brought them in; some may be the commits of a task that was fast-forwarded). New work starts with: "
           "bash .uak/bin/wt new ID")
L5 = OUTSIDE % ("4", "15")
L6 = "HACK-005 is integrated and its worktree has no uncommitted change; remove it: bash .uak/bin/wt rm HACK-005"


def want(r):
    fixture(r)
    tips = STATE["tips"]
    STATE["l4"] = [
        ON_REVIEW % ("HACK-004", tips["feat/hack-004"][:7], "HACK-004"),
        ON_AVAILABLE % ("HACK-010", "hack-010", tips["feat/hack-010"][:7], "HACK-010"),
        ON_CLAIMED % ("HACK-013", FETCHED % ("feat/hack-013", tips["feat/hack-013"][:7]), WHILE, "agent-2", "HACK-013", "HACK-013"),
        ON_REVIEW % ("HACK-014", tips["ff"][:7], "HACK-014")]
    # Once the freeze's line of HACK-003 ran as printed (freeze_blocked_tasks_are_listed), a human allowed it: its line is gone.
    STATE["l1c"] = MOVED % ("HACK-027", tips["approved-027"][:7], "moved-027", tips["moved-027"][:7], tips["approved-027"][:7], "agent-2")
    return [L1, L1B, STATE["l1c"], L2] + (L3[1:] if STATE.get("allowed") else L3) + STATE["l4"] + [L5, L6]


def once(r, line):
    out = STATE["out"]
    expect(out.splitlines().count(line) == 1, "expected once: %r\nthe digest:\n%s" % (line, out))


def approved_unmerged_is_listed_first(r):
    lines, out = want(r), STATE["out"]
    all_lines = out.splitlines()
    expect(all_lines[:1] and all_lines[0].startswith("Human digest | epoch "), "the title stays the first line:\n" + out)
    for tid, why in ONE_REASON:
        expect(not [l for l in block(out) if l.startswith(tid + " ")],
               "%s is listed, yet %s; `uak merge` refuses it (MERGE_WAIT), so no line asks for it:\n%s" % (tid, why, out))
    expect(line_of(out, "HACK-027") == STATE["l1c"] and "uak merge HACK-027" not in out,
           "the branch of HACK-027 moved after its approval: `uak merge HACK-027` answers MERGE_WAIT (stale approval), so the line "
           "says what a merge takes and who hands it in again, with no command to run blind.\nexpected: %s\n%s" % (STATE["l1c"], out))
    expect(all_lines[1:5] == [HEAD, L1, L1B, STATE["l1c"]], "the section opens the digest and the tasks to merge are its first lines:\n" + out)
    expect(block(out) == lines, "each line once, in the order of the plan.\nexpected:\n%s\ngot:\n%s" % ("\n".join(lines), out))
    expect(out.count("asks to merge it: bash .uak/bin/uak merge ") == 2 and "squash" not in out,
           "only an approval of the handed-in commit, with the fields `uak review` writes, of a task still open, in a record whose "
           "name is an ID; and a tip with no file of its own is not said to be squashed on the base:\n" + out)
    for word in ("is approved", "it is approved", "approved and not merged"):
        expect(word not in "\n".join(block(out)), "a line says %r: the reviewer may have been retired since, and the owner's merge "
               "is then refused (third review of UAK-453):\n%s" % (word, out))
    return "%d lines in order, the task to merge first, no line says it is approved" % len(lines)


def the_human_queue_is_listed(r):
    want(r)
    once(r, L2)
    out = STATE["out"]
    expect(out.count("is in the human queue") == 1, "one entry: a task in the queue is not also 'approved', an integrated one is done:\n" + out)
    return "the reason is printed, the command is integrate in its two forms (its review approves an older commit)"


def freeze_blocked_tasks_are_listed(r):
    want(r)
    for line in L3:
        once(r, line)
    out = STATE["out"]
    expect(out.count("the freeze blocks") == 2, "only tasks in flight with no exception (not Freeze-Allowed, not in ALLOW.md, not "
           "AVAILABLE, not already on main):\n" + out)
    f = fixture(r)
    if not WINDOWS:
        before = digest(r, f, now="1000200")
        expect("the freeze blocks" not in before and L1 in before, "before the freeze no task is blocked by it:\n" + before)
        push_claims(r, f, {"backlog/FREEZE.md": "# Freeze moved (uak allow --until)\n\n- 1000900 | ana | one more hour\n"})
        moved = digest(r, f)
        expect("the freeze blocks" not in moved and L1 in moved, "a human moved the freeze past now: no task is blocked:\n" + moved)
    push_claims(r, f, {"backlog/FREEZE.md": "# Freeze moved (uak allow --until)\n\n- 1000900 | ana | one more hour\n- 1000350 | ana | no\n"})
    # The moved freeze is over, and the line of HACK-003 runs as printed by a human (the quoted TEXT is one word to the
    # shell, as in the integrate lines): one digest shows both, the section as before without that line.
    if not STATE.get("allowed"):
        printed(r, f, L3[0], "UAK_HUMAN=NAME", f.clones[0], "")
        STATE["allowed"] = True
    again = digest(r, f)
    expect(L3[0] not in again and L3[1] in again, "the allow ran as printed: its line is gone, the other task's stays:\n" + again)
    expect(block(again) == want(r), "the moved freeze is over: the same section as before, less the task a human allowed:\n" + again)
    return ("CLAIMED and BLOCKED with no exception, %s; a moved freeze that is over blocks again; the allow runs as printed and its line is gone"
            % ("before the freeze and while a human moved it: not read on Windows (the same awk and clock; Linux and macOS read them)"
               if WINDOWS else "only after the freeze, not while a human moved it"))


def a_branch_on_main_is_named_with_integrate(r):
    want(r)
    for line in STATE["l4"]:
        once(r, line)
    out = STATE["out"]
    expect(out.count("already on origin/main") == 4, "a branch with no commit of its own (at main's tip, at its Task-Base, "
           "claimed a moment ago) and a BLOCKED task are not said to be on main:\n" + out)
    expect("HACK-012 (" not in out, "a task nobody holds whose branch is not feat/<id>: integrate cannot read it, so it is not listed:\n" + out)
    return "REVIEW by Task-Tip (merged and fast-forwarded), AVAILABLE by origin/feat/<id>, CLAIMED by the remote branch and its owner"


def commits_outside_tasks_are_counted(r):
    want(r)
    once(r, L5)
    return "4 of 15: two direct commits, a hotfix and its merge; not the root, the tasks' commits or the merges that brought them"


def clean_integrated_worktrees_are_listed(r):
    want(r)
    once(r, L6)
    out = STATE["out"]
    expect(out.count("bash .uak/bin/wt rm ") == 1, "only a clean worktree of an integrated task, where wt rm ID finds it:\n" + out)
    return "the clean one only, of six worktrees"


def text_from_records_is_printed_clean(r):
    want(r)
    whole = STATE["out"]
    out = "\n".join(block(whole))
    expect(L1 in out and L2 in out, "the owner and the reason are in the new section, cleaned:\n" + out)
    older = ["HACK-001 | REVIEW | agent-1?]0;pwn? | PR https://example.invalid/pull/1", "HACK-002 | REVIEW | agent-1 | PR https://example.invalid/pull/2?",
             "  wait?[2J", "HACK-008 | STALLED | agent-8?[31m | no work moved in 1673 min \u00b7 3 commit(s)?c \u00b7 4 files"]
    for line in older:
        expect(whole.splitlines().count(line) == 1, "the digest's older lines print a record's text cleaned, expected once: %r\n%s" % (line, whole))
    for line in ("- 1000000 | HACK-001 | red?[31m then? ?terces | Why: a test",
                 "- 1000001 | HACK-002 | a line that ends in CR and LF | Why: an editor on Windows"):
        expect(whole.splitlines().count(line) == 1, "a line of DECISIONS.md prints cleaned, expected once: %r\n%s" % (line, whole))
    said = [l for l in whole.splitlines() if "please look" in l]
    expect(len(said) == 1 and said[0].endswith("please look?[2J at? ?ti"), "a message for humans prints cleaned, once:\n" + whole)
    for bad, name in ((ESC, "ESC"), ("\x07", "BEL"), ("\u202e", "a bidi override"), ("\r", "CR")):
        expect(bad not in whole, "%s reached the terminal:\n%r" % (name, whole))
    return "an owner, a reason, a pull request, a Next and a Progress with control bytes print as ?, in the new lines and the older ones"


def nothing_is_written_and_no_forge_is_called(r):
    f = fixture(r)
    shim = r.scratch / "forge-shim"
    shim.mkdir(exist_ok=True)
    marker = r.scratch / "forge-called"
    for name in ("gh", "glab", "curl"):
        (shim / name).write_text("#!/usr/bin/env bash\necho called >> '%s'\nexit 1\n" % marker.as_posix(), encoding="utf-8")
        os.chmod(shim / name, 0o755)

    def snapshot():
        refs = r.g(f.remote, "for-each-ref", "--format=%(refname) %(objectname)").stdout
        local = r.g(f.clones[0], "for-each-ref", "--format=%(refname) %(objectname)").stdout
        return refs, local, r.g(f.worktrees[0], "status", "--porcelain").stdout

    before = snapshot()
    # A tracked file touched and not changed: a plain `git status` there would write the index again.
    wt = f.base / "agent-1-wt" / "hack-005"
    stamp = time.time() - 7200
    os.utime(wt / "notes.txt", (stamp, stamp))
    index = Path(r.g(wt, "rev-parse", "--absolute-git-dir").stdout.strip()) / "index"
    index_before = index.read_bytes()
    out = digest(r, f, extra={"PATH": shim.as_posix() + os.pathsep + r.env.get("PATH", os.environ.get("PATH", ""))})
    expect(block(out) == want(r), "the same section with the forge tools replaced:\n" + out)
    expect(not marker.exists(), "the digest called a forge tool: " + (marker.read_text() if marker.exists() else ""))
    expect(snapshot() == before, "the digest changed a ref or a file:\nbefore %r\nafter %r" % (before, snapshot()))
    expect(index.read_bytes() == index_before, "the digest wrote the index of the worktree it looked at")
    return "no gh, glab or curl; the remote's refs, the clone's refs, a worktree and an index unchanged"


def quiet_fixture(r):
    """One project for three cases: one claim and one root commit (nothing waits); then 55 direct commits and 15 tasks to
    merge; the count of processes is taken in a project of its own only where it can be taken (bash 4 or newer)."""
    if "quiet" not in STATE:
        f = r.fixture("waiting-many", paths=tasks(21), count=1)
        f.claim(0, "HACK-021")
        STATE["quiet"] = f
    return STATE["quiet"]


def nothing_waiting_prints_nothing_new(r):
    f = quiet_fixture(r)
    expect("many" not in STATE, "this case reads the project before at_most_15_lines fills it: run it first or alone")
    out = digest(r, f)
    for word in (HEAD, "asks to merge", "is approved", "human queue", "the freeze blocks", "is already on", "belong to no task", "wt rm"):
        expect(word not in out, "nothing waits, yet the digest says %r:\n%s" % (word, out))
    expect(out.splitlines()[0].startswith("Human digest | epoch ") and "Rule: " in out, "the digest itself is printed:\n" + out)
    if WINDOWS:
        return "one claim, one root commit: not a word (the kit's cleaner missing: read on Linux and macOS, not on Windows)"
    cleaner = f.worktrees[0] / ".uak/bin/lib/untrusted.sh"
    kept = cleaner.read_bytes()
    cleaner.unlink()
    try:
        out = digest(r, f)
    finally:
        cleaner.write_bytes(kept)
    lines = [l for l in out.splitlines() if l.startswith(HEAD[:-1])]
    expect(len(lines) == 1 and "not read (" in lines[0] and "untrusted.sh is missing: bash .uak/bin/doctor)" in lines[0] and "Rule: " in out,
           "without the kit's cleaner the section says it was not read, and the digest goes on:\n" + out)
    return "one claim, one root commit: not a word; without the cleaner: one line that says so"


def at_most_15_lines(r):
    f = quiet_fixture(r)
    STATE["many"] = True
    # 55 empty commits on main in one process (a loop of `git commit` costs 55 on Windows).
    stream = "".join("commit refs/heads/main\ncommitter Fixture <fixture@example.invalid> %d +0000\ndata %d\ndirect %d\n%s\n"
                     % (1000000 + i, len("direct %d\n" % i), i, "from refs/heads/main^0\n" if i == 1 else "") for i in range(1, 56))
    (r.scratch / "many.stream").write_bytes(stream.encode("utf-8"))
    r.run([r.bash, "-c", 'git fast-import --quiet < "$1"', "bash", (r.scratch / "many.stream").as_posix()], cwd=f.seed)
    expect(r.g(f.seed, "rev-list", "--count", "main").stdout.strip() == "56" and r.g(f.seed, "status", "--porcelain").stdout == "",
           "the fixture's 55 direct commits")
    r.g(f.seed, "push", "-q", "origin", "main")
    r.g(f.clones[0], "fetch", "-q", "origin")
    sha, put = "b" * 40, {}
    for i in range(1, 15):
        tid = "HACK-%03d" % i
        put["tasks/%s.md" % tid] = record(tid, "REVIEW", Owner="agent-1", Task_Tip=sha, Updated="1000000", Next="wait")
        put["reviews/%s.md" % tid] = approval(tid, sha, owner="agent-1")
    push_claims(r, f, put)
    got = block(digest(r, f))
    more = "and 2 more (they show here once these are done: bash .uak/bin/uak digest)"
    expect(len(got) == 14 and got[-1] == more and got[12].startswith("HACK-013 (REVIEW): its owner agent-1 asks to merge it"),
           "15 items: 13 lines and the count of the rest, 15 lines with the title.\n" + "\n".join(got))
    if WINDOWS:
        return "15 items print as 15 lines with the count of the rest (14 items whole and the last 50 of 56 commits: read on Linux and macOS, not on Windows)"
    push_claims(r, f, {"tasks/HACK-014.md": record("HACK-014", "CANCELLED")})
    got = block(digest(r, f))
    line = OUTSIDE % ("50", "last 50")
    expect(len(got) == 14 and got[-1] == line and got[12].startswith("HACK-013 (REVIEW): its owner agent-1 asks to merge it"),
           "14 items fit whole (15 lines with the title), the last 50 of 56 commits counted.\n" + "\n".join(got))
    return "15 items print as 15 lines with the count of the rest; 14 items print whole; 56 commits count as the last 50"


def the_cost_does_not_grow_with_integrated_tasks(r):
    if bash_major(r) < 4:
        # No $BASHPID to tell the processes apart (bash 3.2 of macOS; the Windows runners answer no version to this probe):
        # the count cannot be taken, so its project of 300 records is not built either (about 20 s on Windows).
        return "not counted: this bash is %d and has no $BASHPID (the count holds where bash is 4 or newer)" % bash_major(r)
    f = r.fixture("waiting-cost", paths=tasks(2), count=1)
    f.claim(0, "HACK-001")
    counts = []
    env = {"UAK_AGENT": "agent-1", "UAK_REMOTE": "origin", "UAK_HUMAN": "", "UAK_NOW": NOW, "UAK_DEDUPE": "off"}
    for first, last in ((100, 120), (120, 400)):
        push_claims(r, f, {"tasks/OLD-%03d.md" % i: record("OLD-%03d" % i, "INTEGRATED", Owner="agent-9", Merge_Commit="c" * 40)
                           for i in range(first, last)})
        digest(r, f)
        n, out = processes(r, f.worktrees[0], [".uak/bin/uak", "digest"], "", env)
        expect(out.returncode == 0, "uak digest failed: " + (out.stdout + out.stderr)[-400:])
        counts.append(n)
    expect(counts[0] == counts[1], "uak digest: %d processes with 20 integrated tasks, %d with 300" % tuple(counts))
    return "%d processes with 20 integrated tasks and with 300" % counts[0]


def setf(text, **fields):
    """A record with these fields set (added when missing)."""
    lines = text.splitlines()
    for key, value in fields.items():
        key = key.replace("_", "-")
        hit = [i for i, l in enumerate(lines) if l.startswith(key + ": ")]
        if hit:
            lines[hit[0]] = "%s: %s" % (key, value)
        else:
            lines.append("%s: %s" % (key, value))
    return "\n".join(lines) + "\n"


def run_fixture(r):
    """Every printed command is RUN as the person its line names, first in sprint, then (the base says Mode: marathon) in
    marathon. Two tasks are built with the real flow: claimed, a commit pushed, `uak done`, approved by agent-3 with
    `uak review`, and agent-3 retired afterwards with `uak retire`: HACK-001 of agent-1 (run in sprint) and HACK-002 of
    agent-2 (run in marathon). The other records are made from a real claim's record and worklog.
    to merge     HACK-001, HACK-002 (above) -> the owner asks `uak merge`; it answers MERGE_HUMAN (the reviewer is retired);
                          a person merges the branch on the base; then the same line's two forms: sprint takes the agent's
                          and records the work as not reviewed, marathon answers that a human records it
                 HACK-003 REVIEW, approved by agent-2, SQUASHED on the base by hand (its tip is not there, its file is)
                          -> `uak integrate` in the two forms, not `uak merge`; an agent records it, reviewed
    on the base  HACK-004 REVIEW, no approval, merged by hand              -> a human, with --reason (an agent is refused)
                 HACK-005 CLAIMED by agent-2, merged by hand               -> its owner (or a human)
                 HACK-007 AVAILABLE, origin/feat/hack-007 merged by hand   -> any agent
                 HACK-010 never claimed (no record on claims, the backlog knows it), origin/feat/hack-010 merged -> any agent
                 HACK-011 REVIEW, two commits, the approval is of the FIRST, merged -> the two forms, as for a retired
                          reviewer: sprint takes the agent's command and records the work as not reviewed
                 HACK-016 REVIEW, approved by agent-2, merged by hand      -> an agent (run in marathon: reviewed)
                 HACK-022 never claimed, HACK-023 CLAIMED by agent-2, HACK-024 AVAILABLE, each merged by hand: in sprint
                          an agent's or the owner's form (as 010, 005, 007), in marathon the human's form only (022 is run)
    not listed   HACK-006 CLAIMED by agent-1, three commits of its own, fast-forwarded: the base's first-parent line holds
                          them like anyone's direct commits, so they count as outside
                 HACK-014 CLAIMED by agent-2, NO commit of its own: its branch was fast-forwarded over another person's direct
                          commit (`uak integrate HACK-014` would record that commit as the task's)
                 HACK-015 CLAIMED by agent-2, its branch dup-015 is at the merged tip the record of HACK-004 names
                 HACK-008 AVAILABLE, its merged branch is other-008 (integrate: "Missing verifiable HEAD or Task-Tip")
                 HACK-009 CLAIMED a moment ago on a reused branch: the local origin/reuse-009 is stale, at a commit merged
                          before the claim (its Task-Base holds it)
    one tip, two HACK-017 CLAIMED, its branch dup-017 is at the merged tip of feat/hack-005, which no record names: only
    tasks                 HACK-005, whose branch is feat/<its id>, is listed (both commands would record the same merge)
                 HACK-018 and HACK-019 CLAIMED, their branches x-018 and y-019 at one merged tip: neither is feat/<id>, neither listed
                 HACK-020 and HACK-021 CLAIMED, feat/hack-020 and feat/hack-021 at one merged tip: both are feat/<id>, so
                          nothing says whose the merge is: neither listed
    13 lines in sprint: the section is not cut, so a line printed by mistake would show."""
    if "run" in STATE:
        return STATE["run"]
    f = r.fixture("waiting-run", paths=tasks(24), count=3, shared_repo=True)
    seed, clone = f.seed, f.clones[0]
    root = r.g(seed, "rev-parse", "HEAD").stdout.strip()
    f.claim(0, "HACK-001")
    f.claim(1, "HACK-002")
    template = f.show("tasks/HACK-001.md")
    worklog = f.show(f.worklog("HACK-001"))
    real = {}
    f.hack(0, "register-reviewer", "agent-3", human=True, now=1000005)
    for i, tid in ((0, "HACK-001"), (1, "HACK-002")):
        commit(r, f.worktrees[i], "src/t%s/a.txt" % tid[-2:], tid + ": the work")
        r.g(f.worktrees[i], "push", "-q", "origin", f.branches[i])
        f.hack(i, "done", tid, "--pr", "https://example.invalid/pull/%d" % (i + 1), "--evidence", "fixture", now=1000010)
        real[tid] = r.g(f.remote, "rev-parse", f.branches[i]).stdout.strip()
        f.hack(2, "review", tid, "--sha", real[tid], "--verdict", "approve", now=1000020)
    r.run([r.bash, "-c", "UAK_HUMAN=ana UAK_AGENT= bash .uak/bin/uak retire agent-3"], cwd=clone,
          env={"UAK_REMOTE": "origin", "UAK_NOW": "1000300"})
    for tid in sorted(real):
        review = f.show("reviews/%s.md" % tid)
        for field in ("SHA: " + real[tid], "Verdict: approve", "Reviewer: agent-3", "Command: uak review", "Eligible-Via: "):
            expect(field in review, "the fixture's review of %s by `uak review` has no %r:\n%s" % (tid, field, review))
        expect(state_of(f, tid) == "REVIEW", "the fixture's %s is %s after done and its review" % (tid, state_of(f, tid)))
    expect("meta/retired/agent-3.md" in f.files("meta/retired/"), "the fixture's reviewer agent-3 is not retired: " + repr(f.files("meta/")))
    tips, first = {}, {}
    for name, n in (("feat/hack-006", 3), ("feat/hack-003", 1), ("feat/hack-004", 1), ("feat/hack-005", 1), ("feat/hack-007", 1),
                    ("other-008", 1), ("reuse-009", 1), ("feat/hack-010", 1), ("feat/hack-011", 2), ("feat/hack-016", 1),
                    ("x-018", 1), ("feat/hack-020", 1), ("feat/hack-022", 1), ("feat/hack-023", 1), ("feat/hack-024", 1)):
        r.g(seed, "checkout", "-q", "-b", name, root)
        for i in range(n):
            tips[name] = commit(r, seed, "src/%s/%d.txt" % (name.replace("/", "-"), i), "%s: %d" % (name, i))
            first.setdefault(name, tips[name])
    r.g(seed, "checkout", "-q", "main")
    r.g(seed, "merge", "-q", "--ff-only", "feat/hack-006")
    tips["direct"] = commit(r, seed, "notes-of-another.txt", "direct: another person's commit")
    same = (("feat/hack-014", "direct"), ("dup-015", "feat/hack-004"), ("dup-017", "feat/hack-005"), ("y-019", "x-018"),
            ("feat/hack-021", "feat/hack-020"))
    for name, at in same:
        r.g(seed, "branch", name, tips[at])
    for name in sorted(k for k in tips if k not in ("direct", "feat/hack-006", "feat/hack-003")):
        r.g(seed, "merge", "-q", "--no-ff", "-m", "Merged by hand: " + name, name)
    r.g(seed, "merge", "-q", "--squash", "feat/hack-003")
    r.g(seed, "commit", "-q", "-m", "HACK-003, squashed by hand (#3)")
    main = r.g(seed, "rev-parse", "HEAD").stdout.strip()
    expect(r.g(seed, "merge-base", "--is-ancestor", tips["feat/hack-003"], "main", allowed=None).returncode == 1,
           "the fixture's squash left the tip of feat/hack-003 off main")
    r.g(seed, "push", "-q", "origin", "main", *[k for k in tips if k != "direct"], *[name for name, _ in same])
    r.g(clone, "fetch", "-q", "origin")
    r.g(seed, "push", "-q", "origin", ":reuse-009")
    put = {}

    def task(tid, owner, state, branch, **more):
        wl = "worklog/WL-1000000-%s-%s-fixture.md" % (owner, tid)
        put[wl] = worklog
        put["tasks/%s.md" % tid] = setf(template.replace("HACK-001", tid), Owner=owner, State=state, Branch=branch,
                                        Worktree="/nowhere/" + tid, Worklog=wl, Task_Base=root, **more)

    def approve(tid, sha):
        put["reviews/%s.md" % tid] = approval(tid, sha, reviewer="agent-2", owner="agent-1")

    task("HACK-003", "agent-1", "REVIEW", "feat/hack-003", Task_Tip=tips["feat/hack-003"])
    approve("HACK-003", tips["feat/hack-003"])
    task("HACK-004", "agent-1", "REVIEW", "feat/hack-004", Task_Tip=tips["feat/hack-004"])
    task("HACK-005", "agent-2", "CLAIMED", "feat/hack-005")
    task("HACK-006", "agent-1", "CLAIMED", "feat/hack-006")
    put["tasks/HACK-007.md"] = record("HACK-007", "AVAILABLE")
    put["tasks/HACK-008.md"] = record("HACK-008", "AVAILABLE", Branch="other-008")
    task("HACK-009", "agent-2", "CLAIMED", "reuse-009")
    put["tasks/HACK-009.md"] = setf(put["tasks/HACK-009.md"], Task_Base=main)
    task("HACK-011", "agent-1", "REVIEW", "feat/hack-011", Task_Tip=tips["feat/hack-011"])
    approve("HACK-011", first["feat/hack-011"])
    task("HACK-014", "agent-2", "CLAIMED", "feat/hack-014")
    task("HACK-015", "agent-2", "CLAIMED", "dup-015")
    task("HACK-016", "agent-1", "REVIEW", "feat/hack-016", Task_Tip=tips["feat/hack-016"])
    approve("HACK-016", tips["feat/hack-016"])
    for tid, branch in (("HACK-017", "dup-017"), ("HACK-018", "x-018"), ("HACK-019", "y-019"), ("HACK-020", "feat/hack-020"),
                        ("HACK-021", "feat/hack-021"), ("HACK-023", "feat/hack-023")):
        task(tid, "agent-2", "CLAIMED", branch)
    put["tasks/HACK-024.md"] = record("HACK-024", "AVAILABLE")
    push_claims(r, f, put)
    tips.update(real)
    STATE["run"], STATE["run_tips"] = f, tips
    STATE["run_out"] = digest(r, f)
    return f


def printed(r, f, line, start, cwd, agent, end=None, must=True):
    """Runs the command a line prints, byte for byte, as the one the line names."""
    expect(start in line, "no command %r in the line %r" % (start, line))
    cmd = line[line.index(start):]
    if end:
        expect(end in cmd, "the line %r does not go on with %r" % (line, end))
        cmd = cmd[:cmd.index(end)]
    cmd = cmd.replace("UAK_HUMAN=NAME", "UAK_HUMAN=boss", 1)  # a person types their own name: the placeholder is refused
    env = {"UAK_REMOTE": "origin", "UAK_NOW": "1000500", "UAK_HUMAN": "", "UAK_AGENT": agent, "UAK_DEDUPE": "off"}
    out = r.run([r.bash, "-c", cmd], cwd=cwd, env=env, allowed=None)
    expect(not must or out.returncode == 0, "the digest printed %r for %s; run as printed it failed (rc %d):\n%s" % (
        cmd, agent or "a human", out.returncode, (out.stdout + out.stderr)[-1500:]))
    return out


def agent_then_human(r, f, line, agent, agent_cwd, human_cwd):
    """A line with both forms: the agent's command runs as printed; when it answers that a human records it, the human's
    form of the same line runs as printed and must work. Says who recorded it."""
    out = printed(r, f, line, "bash .uak/bin/uak integrate", agent_cwd, agent, end=IF_HUMAN, must=False)
    if out.returncode == 0:
        return "agent"
    said = out.stdout + out.stderr
    expect("a human records it" in said, "the agent's command of %r was refused and did not say that a human records it "
           "(the line promises that answer):\n%s" % (line, said[-1500:]))
    printed(r, f, line, "UAK_HUMAN=NAME", human_cwd, "")
    return "human"


def owner_asks_to_merge(r, f, line, tid, owner, cwd, branch):
    """The first line, run as printed by the owner it names: `uak merge` answers MERGE_HUMAN (the reviewer was retired after
    approving) and tells a person the way out the line prints after it; a person then merges the branch on the base."""
    out = printed(r, f, line, "bash .uak/bin/uak merge", cwd, owner, end=IF_MERGE_HUMAN, must=False)
    said = out.stdout + out.stderr
    expect(out.returncode != 0 and ("MERGE_HUMAN %s | The approval names agent-3, an identity never seen on claims or retired" % tid) in said,
           "the fixture's reviewer agent-3 is retired, yet `uak merge %s` by its owner did not answer MERGE_HUMAN for that:\n%s" % (tid, said[-1500:]))
    expect("on the forge, then record it: an agent runs bash .uak/bin/uak integrate %s" % tid in said
           and "otherwise a human records it: UAK_HUMAN=NAME UAK_AGENT= bash .uak/bin/uak integrate %s --reason" % tid in said,
           "the way out the line prints is no longer the one `uak merge` gives a person with MERGE_HUMAN:\n" + said[-1500:])
    expect(state_of(f, tid) == "REVIEW", "%s after the refused merge: %s" % (tid, state_of(f, tid)))
    r.g(f.seed, "fetch", "-q", "origin", branch)
    r.g(f.seed, "merge", "-q", "--no-ff", "-m", "Merged on the forge by a person: " + tid, "FETCH_HEAD")
    r.g(f.seed, "push", "-q", "origin", "main")
    r.g(f.clones[0], "fetch", "-q", "origin")


def line_of(out, tid):
    got = [l for l in block(out) if l.startswith(tid + " ")]
    expect(len(got) == 1, "expected one line of %s in the section:\n%s" % (tid, out))
    return got[0]


def state_of(f, tid):
    return re.search(r"^State: (.*)$", f.show("tasks/%s.md" % tid), re.M).group(1)


# Not RUN on Windows, where each `uak` call costs about 4 s and the file has 200 s (amend 2026-12-22): the commands of four
# lines whose words did not change in round 4 and that ran there as printed in round 3 (run 51006159807, this same pull
# request): a CLAIMED task by its owner, an AVAILABLE one with a record and one nobody claimed by an agent, and in
# marathon the one nobody claimed by a human. Their LINES are held on Windows like every other; Linux and macOS run them
# all. Every line round 4 changed (the first, the squashed, the older approval, the no-approval refusal) runs everywhere.
LINUX_AND_MACOS_ONLY = ("HACK-005", "HACK-007", "HACK-010", "HACK-022") if WINDOWS else ()


def run_lines(r):
    """The line of each task of run_fixture, in sprint."""
    short = dict((k, v[:7]) for k, v in STATE["run_tips"].items())

    def avail(tid):
        return ON_AVAILABLE % (tid, tid.lower(), short["feat/" + tid.lower()], tid)

    def claimed(tid):
        return ON_CLAIMED % (tid, FETCHED % ("feat/" + tid.lower(), short["feat/" + tid.lower()]), WHILE, "agent-2", tid, tid)

    return {
        "HACK-001": TO_MERGE % ("HACK-001", "agent-1", "HACK-001", "HACK-001", "HACK-001"),
        "HACK-002": TO_MERGE % ("HACK-002", "agent-2", "HACK-002", "HACK-002", "HACK-002"),
        "HACK-003": SQUASHED % ("HACK-003", short["feat/hack-003"], "HACK-003", "HACK-003"),
        "HACK-004": ON_REVIEW % ("HACK-004", short["feat/hack-004"], "HACK-004"),
        "HACK-005": claimed("HACK-005"), "HACK-007": avail("HACK-007"), "HACK-010": avail("HACK-010"),
        "HACK-011": ON_APPROVED % ("HACK-011", short["feat/hack-011"], "HACK-011", "HACK-011"),
        "HACK-016": ON_APPROVED % ("HACK-016", short["feat/hack-016"], "HACK-016", "HACK-016"),
        "HACK-022": avail("HACK-022"), "HACK-023": claimed("HACK-023"), "HACK-024": avail("HACK-024"),
    }


NOT_LISTED = (
    ("HACK-006", "three commits of its own, fast-forwarded: on the first-parent line they look like anyone's direct commits"),
    ("HACK-014", "no commit of its own: its branch was fast-forwarded over another person's commit, and integrate would record that commit as the task's"),
    ("HACK-015", "its branch is at the merged tip the record of HACK-004 names: integrate would record the merge of HACK-004 as its own"),
    ("HACK-008", "its merged branch is not feat/hack-008: integrate answers 'Missing verifiable HEAD or Task-Tip' to everyone"),
    ("HACK-009", "claimed after the commit its stale origin/reuse-009 names was merged: no work of this claim is on the base"),
    ("HACK-017", "its branch dup-017 is at the merged tip of feat/hack-005, the branch of HACK-005: both commands would record the same merge, and only HACK-005's branch is feat/<its id>"),
    ("HACK-018", "x-018 and y-019 are at one merged tip and neither is feat/<its id>: nothing says whose the merge is"),
    ("HACK-019", "x-018 and y-019 are at one merged tip and neither is feat/<its id>: nothing says whose the merge is"),
    ("HACK-020", "feat/hack-020 and feat/hack-021 are at one merged tip: both commands would record the same merge"),
    ("HACK-021", "feat/hack-020 and feat/hack-021 are at one merged tip: both commands would record the same merge"))


def each_integrate_line_runs_as_printed(r):
    f = run_fixture(r)
    expect("run_marathon" not in STATE, "this case reads the project in sprint: run it before marathon_prints_the_human_form_only, or alone")
    out, want_lines = STATE["run_out"], run_lines(r)
    for tid, why in NOT_LISTED:
        expect(not [l for l in block(out) if l.startswith(tid + " ")], "%s is listed; %s:\n%s" % (tid, why, out))
    expect(not [l for l in block(out) if " more (they show here once these are done" in l],
           "the section is cut: a line printed by mistake would not show, so the rows prove nothing:\n" + out)
    for tid, line in sorted(want_lines.items()):
        expect(line_of(out, tid) == line, "the line of %s.\nexpected: %s\ngot:      %s" % (tid, line, line_of(out, tid)))
    expect(block(out)[:3] == [want_lines["HACK-001"], want_lines["HACK-002"], want_lines["HACK-003"]],
           "the tasks to merge, and the one squashed on the base, open the section:\n" + out)
    for word in ("is approved", "approved and not merged"):
        expect(word not in "\n".join(block(out)), "a line says %r (a reviewer retired afterwards voids it; the reviewer of HACK-001 and "
               "HACK-002 is retired):\n%s" % (word, out))
    expect("uak merge HACK-003" not in out, "HACK-003 was squashed on the base: `uak merge` has nothing to land, the line gives integrate:\n" + out)
    count = OUTSIDE % ("13", "33")
    expect([l for l in block(out) if "belong to no task" in l] == [count],
           "outside: the three commits fast-forwarded for HACK-006, the direct commit, other-008, reuse-009, x-018 and feat/hack-020 "
           "with their merges (two tasks at one tip: neither listed) and the squash nobody recorded yet; not the commit and "
           "the merge of HACK-010 and HACK-022, which nobody claimed.\nexpected: %s\n%s" % (count, out))
    # An agent is refused where the line prints the human's form only (no approval at all).
    no = r.run([r.bash, "-c", "bash .uak/bin/uak integrate HACK-004"], cwd=f.worktrees[1], allowed=None,
               env={"UAK_REMOTE": "origin", "UAK_NOW": "1000500", "UAK_HUMAN": "", "UAK_AGENT": "agent-2"})
    expect(no.returncode != 0 and "Missing verifiable approval" in no.stdout + no.stderr,
           "an agent recorded a task under review with no approval: the fixture no longer shows why only the human's form is printed:\n"
           + (no.stdout + no.stderr)[-800:])
    who = agent_then_human(r, f, want_lines["HACK-003"], "agent-2", f.worktrees[1], f.clones[0])
    record_003 = f.show("tasks/HACK-003.md")
    expect(who == "agent" and "\nUnreviewed: yes\n" not in record_003 and "\nReviewer: agent-2\n" in record_003,
           "squashed on the base with a valid approval of its tip: the agent's command records it, reviewed by agent-2 (ran: %s):\n%s" % (who, record_003))
    printed(r, f, want_lines["HACK-004"], "UAK_HUMAN=NAME", f.clones[0], "")
    if "HACK-005" not in LINUX_AND_MACOS_ONLY:
        printed(r, f, want_lines["HACK-005"], "bash .uak/bin/uak integrate", f.worktrees[1], "agent-2", end=" \u00b7 or a human")
        printed(r, f, want_lines["HACK-007"], "bash .uak/bin/uak integrate", f.worktrees[0], "agent-1")
        printed(r, f, want_lines["HACK-010"], "bash .uak/bin/uak integrate", f.worktrees[0], "agent-1")
    # An approval of an older commit than the merged tip: sprint takes the agent's command and records the work as NOT
    # reviewed, exactly as with a retired reviewer; so both print the two forms (marathon answers that a human records it).
    who = agent_then_human(r, f, want_lines["HACK-011"], "agent-2", f.worktrees[1], f.clones[0])
    expect(who == "agent" and "\nUnreviewed: yes\n" in f.show("tasks/HACK-011.md"),
           "sprint, approved at an older commit than the merged tip: the agent's command records it as not reviewed (ran: %s):\n%s"
           % (who, f.show("tasks/HACK-011.md")))
    # The first line, built with the real flow: the owner asks, the kit answers that a human decides, a person merges, and
    # the same line's agent command records it: not reviewed, the approval of a retired reviewer being none.
    owner_asks_to_merge(r, f, want_lines["HACK-001"], "HACK-001", "agent-1", f.worktrees[0], f.branches[0])
    who = agent_then_human(r, f, want_lines["HACK-001"], "agent-2", f.worktrees[1], f.clones[0])
    expect(who == "agent" and "\nUnreviewed: yes\n" in f.show("tasks/HACK-001.md"),
           "sprint, the reviewer retired: after a person's merge the agent's command of the first line records it as not reviewed "
           "(ran: %s):\n%s" % (who, f.show("tasks/HACK-001.md")))
    ran = [t for t in ("HACK-001", "HACK-003", "HACK-004", "HACK-005", "HACK-007", "HACK-010", "HACK-011") if t not in LINUX_AND_MACOS_ONLY]
    for tid in ran:
        expect(state_of(f, tid) == "INTEGRATED", "%s: its command ran as printed and the ledger says %s" % (tid, state_of(f, tid)))
    for tid, _ in NOT_LISTED:
        if tid not in ("HACK-008", "HACK-009"):
            expect(state_of(f, tid) == "CLAIMED", "%s was not listed and nobody ran a command for it, yet it is %s" % (tid, state_of(f, tid)))
    after = digest(r, f, now="1000600")
    left = [l for l in block(after) if l.split(" ")[0] in ran or l.split(" ")[0] in dict(NOT_LISTED)]
    expect(not left, "a command ran as printed and its line is still there (or a task not listed before is listed now):\n" + "\n".join(left))
    for tid in ("HACK-002", "HACK-016", "HACK-022", "HACK-023", "HACK-024") + LINUX_AND_MACOS_ONLY[:3]:
        expect(line_of(after, tid) == want_lines[tid], "nobody ran the command of %s: its line stays.\nexpected: %s\ngot:      %s" % (tid, want_lines[tid], line_of(after, tid)))
    count = OUTSIDE % ("12", "35")
    expect([l for l in block(after) if "belong to no task" in l] == [count],
           "after the records the squash is the Merge-Commit of HACK-003 and the merge of HACK-001 and its commit are its own.\nexpected: %s\n%s" % (count, after))
    return ("the first line (real flow, reviewer retired): the owner's merge answers MERGE_HUMAN, a person merges, the line's agent "
            "command records it, not reviewed; squashed with a valid approval: integrate by an agent, reviewed; no approval: a "
            "human with --reason, an agent refused; an older commit approved: the agent's command, not reviewed; CLAIMED: its "
            "owner; AVAILABLE with and without a record: any agent; fast-forwarded, at another task's tip, and two tasks at one "
            "tip (but the one on feat/<id>): not listed; %d commands run, %d lines gone, 13 of 33 commits outside, 12 of 35 after%s"
            % (len(ran) + 2, len(ran), "; the commands of HACK-005, 007 and 010 not run on Windows (they ran there in round 3, their lines unchanged)" if LINUX_AND_MACOS_ONLY else ""))


def marathon_prints_the_human_form_only(r):
    """In marathon `uak integrate` records unreviewed work only for a human with a reason: no owner's or agent's form is printed
    for a task that is not in REVIEW; a task in REVIEW prints the same lines as in sprint. Last on run_fixture: it turns
    its base to marathon. HACK-002 was built with the real flow and its reviewer retired."""
    f = run_fixture(r)
    seed, tips = f.seed, STATE["run_tips"]
    if "run_marathon" not in STATE:
        commit(r, seed, ".uak/PROJECT.md", "direct: marathon", (seed / ".uak/PROJECT.md").read_text(encoding="utf-8") + "Mode: marathon\n")
        r.g(seed, "push", "-q", "origin", "main")
        r.g(f.clones[0], "fetch", "-q", "origin")
        STATE["run_marathon"] = True
    out, sprint = digest(r, f, now="1000700"), run_lines(r)
    lines = {"HACK-002": sprint["HACK-002"], "HACK-016": sprint["HACK-016"]}
    for tid, state in (("HACK-022", "AVAILABLE"), ("HACK-023", "CLAIMED"), ("HACK-024", "AVAILABLE")):
        branch = "feat/" + tid.lower()
        lines[tid] = "%s (%s): %s; %sa human records it and says why: %s" % (tid, state, FETCHED % (branch, tips[branch][:7]), WHILE, HUMAN % tid)
    for tid, line in sorted(lines.items()):
        expect(line_of(out, tid) == line, "marathon, the line of %s.\nexpected: %s\ngot:      %s" % (tid, line, line_of(out, tid)))
    expect("records it: bash .uak/bin/uak integrate" not in "\n".join(l for l in block(out) if "(REVIEW)" not in l),
           "marathon: no agent records unreviewed work, yet a line of a task not under review prints the agent's form:\n" + out)
    expect("is approved" not in "\n".join(block(out)), "marathon: no line says it is approved:\n" + out)
    # The first line, built with the real flow: the owner asks, the kit answers that a human decides, a person merges; the
    # line's agent command answers that a human records it, and the human's form of the same line works.
    owner_asks_to_merge(r, f, lines["HACK-002"], "HACK-002", "agent-2", f.worktrees[1], f.branches[1])
    who = agent_then_human(r, f, lines["HACK-002"], "agent-1", f.worktrees[0], f.clones[0])
    expect(who == "human" and "\nUnreviewed: yes\n" in f.show("tasks/HACK-002.md"),
           "marathon, the reviewer retired: the agent's command of the first line is refused and its human form records the work "
           "as not reviewed (ran: %s):\n%s" % (who, f.show("tasks/HACK-002.md")))
    who = agent_then_human(r, f, lines["HACK-016"], "agent-2", f.worktrees[1], f.clones[0])
    expect(who == "agent" and "\nUnreviewed: yes\n" not in f.show("tasks/HACK-016.md"),
           "marathon, a valid approval of the merged tip: the agent's command records it, reviewed (ran: %s)" % who)
    ran = [t for t in ("HACK-002", "HACK-016", "HACK-022") if t not in LINUX_AND_MACOS_ONLY]
    if "HACK-022" in ran:
        printed(r, f, lines["HACK-022"], "UAK_HUMAN=NAME", f.clones[0], "")
    for tid in ran:
        expect(state_of(f, tid) == "INTEGRATED", "marathon, %s: its command ran as printed and the ledger says %s" % (tid, state_of(f, tid)))
    after = digest(r, f, now="1000800")
    expect(not [l for l in block(after) if l.split(" ")[0] in ran], "marathon: a command ran as printed and its line is still there:\n" + after)
    for tid in [t for t in ("HACK-022", "HACK-023", "HACK-024") if t not in ran]:
        expect(line_of(after, tid) == lines[tid], "marathon: nobody ran the command of %s, its line stays:\n%s" % (tid, after))
    return ("the first line (real flow, reviewer retired): the owner's merge answers MERGE_HUMAN, a person merges, the line's agent "
            "command is refused and its human form records it, not reviewed; a valid approval of the merged tip: the agent's form "
            "runs, reviewed; a CLAIMED and an AVAILABLE task on the base: the human's form with --reason, no owner's form; a task "
            "nobody claimed: the human's form%s; %d commands run, %d lines gone"
            % (" runs" if "HACK-022" in ran else " (not run on Windows: it ran there in round 3, its line unchanged)", len(ran) + 2, len(ran)))


STALE = "Approval missing, rejected, self-made or stale for the current SHA"


def asks_merge(r, f, i, tid):
    """`bash .uak/bin/uak merge ID` by the task's owner, from its worktree: the command the first line printed until round 5."""
    out = r.run([r.bash, "-c", "bash .uak/bin/uak merge " + tid], cwd=f.worktrees[i], allowed=None,
                env={"UAK_REMOTE": "origin", "UAK_NOW": "1000500", "UAK_HUMAN": "", "UAK_AGENT": "agent-%d" % (i + 1), "UAK_DEDUPE": "off"})
    return out.returncode, out.stdout + out.stderr


def answer(said):
    """The kit's own answer to a merge, its first 150 characters: said in the case's result, not guessed."""
    got = [l for l in said.splitlines() if l.startswith(("MERGE_", "MERGED", "OK merge"))]
    return (got[0] if got else said.strip().splitlines()[-1] if said.strip() else "nothing")[:150]


def a_branch_moved_after_the_approval_is_not_told_to_merge(r):
    """Round 5, the real flow: `done`, a live registered reviewer approves the Task-Tip with `uak review`, then the owner
    pushes one more commit with no new `done`. Until round 5 the digest still printed `its owner X asks to merge it: bash
    .uak/bin/uak merge ID · if it answers MERGE_HUMAN, …`; run as printed it answered MERGE_WAIT (stale approval), an answer
    the line did not name. Four tasks of four owners, the reviewer agent-5 registered and never retired:
    HACK-001  one more commit of work after the approval (followed in sprint)
    HACK-002  the same (followed in marathon)
    HACK-003  after the approval its owner merged origin/main into the branch, nothing else: the approval still holds
    HACK-004  after the approval its branch was DELETED on the forge with nothing merged: first as fetched before (the
              remote-tracking branch still there), then pruned"""
    want(r)
    once(r, STATE["l1c"])
    if WINDOWS:
        # Every step below is a `uak` call of about 4 s there and the file has 200 s (amend 2026-12-22); nothing in them
        # is read differently on Windows: the line is built by the same awk from records and refs, held above by HACK-027.
        return "the line of a record whose branch is one commit past its approved Task-Tip; the real flow runs on Linux and macOS"
    f = r.fixture("waiting-moved", paths=tasks(4), count=5, shared_repo=True)
    seed, clone = f.seed, f.clones[0]
    f.hack(0, "register-reviewer", "agent-5", human=True, now=1000005)
    owners, first, tip = ("agent-1", "agent-2", "agent-3", "agent-4"), {}, {}
    ids = ["HACK-%03d" % (i + 1) for i in range(4)]
    for i, tid in enumerate(ids):
        f.claim(i, tid)
        commit(r, f.worktrees[i], "src/t%s/a.txt" % tid[-2:], tid + ": the work")
        r.g(f.worktrees[i], "push", "-q", "origin", f.branches[i])
        f.hack(i, "done", tid, "--pr", "https://example.invalid/pull/%d" % (i + 1), "--evidence", "fixture", now=1000010)
        first[tid] = r.g(f.remote, "rev-parse", f.branches[i]).stdout.strip()
        f.hack(4, "review", tid, "--sha", first[tid], "--verdict", "approve", now=1000020)
    r.g(clone, "fetch", "-q", "origin")
    # The row as it was: every branch at its approved commit.
    out = digest(r, f)
    for i, tid in enumerate(ids):
        line = TO_MERGE % (tid, owners[i], tid, tid, tid)
        expect(line_of(out, tid) == line, "%s, its branch at the approved commit: the line as before round 5.\nexpected: %s\n%s" % (tid, line, out))
    for i in (0, 1):
        commit(r, f.worktrees[i], "src/t%s/b.txt" % ids[i][-2:], ids[i] + ": one more commit, not handed in")
        r.g(f.worktrees[i], "push", "-q", "origin", f.branches[i])
    commit(r, seed, "notes-of-another.txt", "direct: another person's commit")
    r.g(seed, "push", "-q", "origin", "main")
    r.g(f.worktrees[2], "fetch", "-q", "origin")
    r.g(f.worktrees[2], "merge", "-q", "--no-edit", "origin/main")
    r.g(f.worktrees[2], "push", "-q", "origin", f.branches[2])
    r.g(clone, "fetch", "-q", "origin")
    for i in range(3):
        tip[ids[i]] = r.g(f.remote, "rev-parse", f.branches[i]).stdout.strip()
        expect(tip[ids[i]] != first[ids[i]], "the fixture's branch of %s did not move" % ids[i])

    def moved(i):
        tid = ids[i]
        return MOVED % (tid, first[tid][:7], f.branches[i], tip[tid][:7], first[tid][:7], owners[i])

    def follow(i, mode, now):
        """The line of a branch that moved by a commit of work, then each thing it says, done by the one it names."""
        tid = ids[i]
        out = digest(r, f, now=str(now))
        expect(line_of(out, tid) == moved(i) and ("uak merge %s " % tid) not in out + " ",
               "%s, %s: one more commit pushed after the approval and no new done.\nexpected: %s\n%s" % (mode, tid, moved(i), out))
        rc, said = asks_merge(r, f, i, tid)
        expect(rc == 3 and ("MERGE_WAIT %s" % tid) in said and STALE in said,
               "%s: `uak merge %s` by its owner no longer answers MERGE_WAIT for a stale approval (rc %d): the line says a merge "
               "does not take the commit:\n%s" % (mode, tid, rc, said[-1200:]))
        # "its owner hands it in again (uak done)": the owner does; the task then waits for a reviewer, not for a merge.
        f.hack(i, "done", tid, "--pr", "https://example.invalid/pull/%d" % (i + 1), "--evidence", "fixture, again", now=now + 10)
        again = digest(r, f, now=str(now + 20))
        expect(not [l for l in block(again) if l.startswith(tid + " ")] and ("\nTask-Tip: %s\n" % tip[tid]) in f.show("tasks/%s.md" % tid),
               "%s: the owner of %s handed it in again: Task-Tip is the new commit and nothing waits on a person until it is reviewed:\n%s"
               % (mode, tid, again))
        f.hack(4, "review", tid, "--sha", tip[tid], "--verdict", "approve", now=now + 30)
        back = digest(r, f, now=str(now + 40))
        line = TO_MERGE % (tid, owners[i], tid, tid, tid)
        expect(line_of(back, tid) == line, "%s: %s reviewed at its new commit: the line to merge is back.\nexpected: %s\n%s" % (mode, tid, line, back))
        out = printed(r, f, line, "bash .uak/bin/uak merge", f.worktrees[i], owners[i], end=IF_MERGE_HUMAN, must=False)
        said = out.stdout + out.stderr
        expect(STALE not in said and (out.returncode == 0 or ("MERGE_HUMAN %s" % tid) in said),
               "%s: the line of %s, back after the second review, run as printed by its owner: merged, or the MERGE_HUMAN the line "
               "names (rc %d):\n%s" % (mode, tid, out.returncode, said[-1200:]))
        return answer(said)

    out = digest(r, f)
    # Only merges of the base after the approval: the same line, and its first half is the true one: the merge is taken up.
    expect(line_of(out, ids[2]) == moved(2), "%s, origin/main merged into its branch after the approval.\nexpected: %s\n%s" % (ids[2], moved(2), out))
    rc, said = asks_merge(r, f, 2, ids[2])
    expect(STALE not in said and (rc == 0 or ("MERGE_HUMAN %s" % ids[2]) in said),
           "%s only merged origin/main after its approval: `uak merge` takes that commit as the line says (merged, or a human "
           "decides for another reason), rc %d:\n%s" % (ids[2], rc, said[-1200:]))
    merges_only = answer(said)
    # The branch deleted on the forge after the approval, nothing merged. As fetched before: the old line (the ref is there,
    # at the approved commit); pruned: the old line too (the owner's worktree is on this machine, at that commit). Its
    # command, run as printed by the owner, reads the worktree's commit, approved: merged, or the MERGE_HUMAN the line names.
    r.g(seed, "push", "-q", "origin", ":" + f.branches[3])
    line = TO_MERGE % (ids[3], owners[3], ids[3], ids[3], ids[3])
    expect(line_of(digest(r, f), ids[3]) == line, "%s, its branch deleted on the forge and still fetched here: the line as before\nexpected: %s" % (ids[3], line))
    r.g(clone, "fetch", "-q", "--prune", "origin")
    expect(r.g(clone, "rev-parse", "-q", "--verify", "refs/remotes/origin/" + f.branches[3], allowed=None).returncode != 0,
           "the fixture's deleted branch of %s was not pruned" % ids[3])
    pruned = digest(r, f)
    expect(line_of(pruned, ids[3]) == line, "%s, its branch deleted on the forge and pruned here: the line as before.\nexpected: %s\n%s" % (ids[3], line, pruned))
    out = printed(r, f, line, "bash .uak/bin/uak merge", f.worktrees[3], owners[3], end=IF_MERGE_HUMAN, must=False)
    said = out.stdout + out.stderr
    expect(STALE not in said and (out.returncode == 0 or ("MERGE_HUMAN %s" % ids[3]) in said),
           "%s, its branch deleted on the forge: the line's command run as printed by its owner: merged, or the MERGE_HUMAN the "
           "line names (rc %d):\n%s" % (ids[3], out.returncode, said[-1200:]))
    deleted = answer(said)
    in_sprint = follow(0, "sprint", 1000600)
    commit(r, seed, ".uak/PROJECT.md", "direct: marathon", (seed / ".uak/PROJECT.md").read_text(encoding="utf-8") + "Mode: marathon\n")
    r.g(seed, "push", "-q", "origin", "main")
    r.g(clone, "fetch", "-q", "origin")
    in_marathon = follow(1, "marathon", 1000700)
    return ("real flow, a live registered reviewer: one more commit after the approval: the line says what a merge takes and who "
            "hands it in again, no command; `uak merge` as printed before answers MERGE_WAIT (stale), in sprint and in marathon; "
            "the owner hands in again: no line; reviewed again: the line to merge is back and its command answers [%s] (sprint) "
            "and [%s] (marathon); only origin/main merged in: the same line, and `uak merge` answers [%s]; branch deleted on the "
            "forge, fetched and then pruned: the line as before, its command answers [%s]"
            % (in_sprint, in_marathon, merges_only, deleted))


TESTS = [approved_unmerged_is_listed_first, the_human_queue_is_listed, freeze_blocked_tasks_are_listed,
         a_branch_on_main_is_named_with_integrate, commits_outside_tasks_are_counted, clean_integrated_worktrees_are_listed,
         text_from_records_is_printed_clean, nothing_is_written_and_no_forge_is_called, nothing_waiting_prints_nothing_new,
         at_most_15_lines, the_cost_does_not_grow_with_integrated_tasks, each_integrate_line_runs_as_printed,
         marathon_prints_the_human_form_only, a_branch_moved_after_the_approval_is_not_told_to_merge]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    results = []
    with tempfile.TemporaryDirectory(prefix="uak-digest-waiting-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        for test in TESTS:
            if args.case and test.__name__ not in args.case:
                continue
            started = time.monotonic()
            try:
                results.append((test.__name__, True, "%s, %.2fs" % (test(runner), time.monotonic() - started)))
            except Exception as exc:  # noqa: BLE001
                results.append((test.__name__, False, str(exc)[:6000]))
    for name, ok, info in results:
        print(("PASS " if ok else "FAIL ") + name + " (" + info + ")")
    passed = sum(1 for _, ok, _ in results if ok)
    print("DIGEST_WAITING_RESULT %s passed=%d failed=%d" % ("PASS" if passed == len(results) else "FAIL", passed, len(results) - passed))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
