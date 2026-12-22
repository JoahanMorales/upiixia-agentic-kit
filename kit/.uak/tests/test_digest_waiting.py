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
One fixture carries the six plan cases (real Git, a local bare remote, the records written straight on claims)."""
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


def approval(tid, sha, verdict="approve", eol="\n", reviewer="agent-2", owner=None):
    """A review file; with an owner, every field `uak review` writes (what a merge takes when the SHA is the tip)."""
    text = "ID: %s\nSHA: %s\nVerdict: %s\nReviewer: %s\nReviewed: 1000100\n" % (tid, sha, verdict, reviewer)
    if owner:
        text += "Owner: %s\nCommand: uak review\nEligible-Via: fixture\n" % owner
    return text.replace("\n", eol)


def fixture(r):
    """What must be listed, and next to each what must not:
    approved    HACK-001 (its review file with CRLF); not HACK-018 (approved at an older commit), HACK-019 (rejected),
                HACK-017 (CANCELLED, a forged second State line says REVIEW), `bad id-001` (a file name that is no ID)
    human queue HACK-002 (its review file is whole and approves an OLDER commit than the one handed in: the human's form);
                not HACK-006 (INTEGRATED, a stale queue entry), HACK-019 (its entry says RETURNED, not HUMAN)
    frozen      HACK-003 (CLAIMED), HACK-011 (BLOCKED); not HACK-008 (the first Freeze-Allowed of its section says yes; the
                section of HACK-003 says no and then yes), HACK-009 and others (a line of ALLOW.md), HACK-012 (AVAILABLE)
    on the base HACK-004 (REVIEW, Task-Tip, no branch ref), HACK-010 (AVAILABLE, origin/feat/hack-010), HACK-013 (CLAIMED, the
                remote branch), HACK-014 (REVIEW, its Task-Tip fast-forwarded onto main); not HACK-003 (its branch is at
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
    f = r.fixture("waiting", paths=tasks(19), count=1)
    f.claim(0, "HACK-009")
    seed, clone = f.seed, f.clones[0]
    root = r.g(seed, "rev-parse", "HEAD").stdout.strip()
    tips = {}
    for name, files in (("feat/hack-004", 2), ("feat/hack-006", 1), ("feat/hack-010", 1), ("feat/hack-013", 1), ("hotfix", 1)):
        r.g(seed, "checkout", "-q", "-b", name, root)
        for i in range(files):
            tips[name] = commit(r, seed, "src/%s/%d.txt" % (name.replace("/", "-"), i), "%s: %d" % (name, i))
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
    r.g(seed, "push", "-q", "origin", "main", "feat/hack-013", "feat/hack-010", "other-012")
    r.g(clone, "fetch", "-q", "origin")
    r.g(clone, "branch", "feat/hack-015", tips["feat/hack-006"])
    wts = f.base / "agent-1-wt"
    for path, how in ((wts / "hack-005", ["-b", "feat/hack-005"]), (wts / "hack-007", ["-b", "feat/hack-007"]),
                      (wts / "hack-003", ["-b", "feat/hack-003"]), (f.base / "other-root" / "hack-006", ["--detach"]),
                      (wts / "HACK-016", ["--detach"]), (wts / "old-12", ["--detach"])):
        r.g(clone, "worktree", "add", "-q", *how, path, "origin/main")
    (wts / "hack-007" / "left-over.txt").write_text("not committed\n", encoding="utf-8")
    sha, old = "a" * 40, "d" * 40
    put = {
        "tasks/HACK-001.md": record("HACK-001", "REVIEW", Owner="agent-1" + ESC + "]0;pwn\x07", Branch="feat/hack-001", Task_Tip=sha,
                                    Updated="1000000", PR="https://example.invalid/pull/1", Next="wait"),
        "reviews/HACK-001.md": approval("HACK-001", sha, eol="\r\n"),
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
        "tasks/HACK-015.md": record("HACK-015", "CLAIMED", Owner="agent-2", Branch="feat/hack-015", Task_Base=tips["feat/hack-006"], Next="build"),
        "tasks/HACK-016.md": record("HACK-016", "INTEGRATED", Owner="agent-2"),
        "tasks/HACK-017.md": record("HACK-017", "CANCELLED", Note="x", State="REVIEW", Task_Tip=sha),
        "reviews/HACK-017.md": approval("HACK-017", sha),
        "tasks/HACK-018.md": record("HACK-018", "REVIEW", Owner="agent-2", Task_Tip=sha, Updated="1000000", Next="wait"),
        "reviews/HACK-018.md": approval("HACK-018", old),
        "tasks/HACK-019.md": record("HACK-019", "REVIEW", Owner="agent-2", Task_Tip=sha, Updated="1000000", Next="wait"),
        "reviews/HACK-019.md": approval("HACK-019", sha, verdict="reject"),
        "queue/HACK-019.md": "ID: HACK-019\nState: RETURNED\nOwner: agent-2\nUpdated: 1000200\nReason: the train left it\n",
        "tasks/OLD-12.md": record("OLD-12", "INTEGRATED", Owner="agent-2"),
        "tasks/bad id-001.md": record("bad id-001", "REVIEW", Owner="agent-2", Task_Tip=sha, Updated="1000000", Next="wait"),
        "reviews/bad id-001.md": approval("bad id-001", sha),
        "backlog/ALLOW.md": "# Freeze exceptions (uak allow)\n\n" + "".join(
            "- HACK-%03d | 1000350 | ana | demo fix\n" % i for i in (1, 2, 9, 15, 18, 19)),
    }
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
ON_APPROVED = ("%s (REVIEW): its tip %s is already on origin/main; an agent asks to record it: bash .uak/bin/uak integrate %s"
               + IF_HUMAN + HUMAN)
ON_CLAIMED = ("%s (CLAIMED): %s; %sits owner %s records it: bash .uak/bin/uak integrate %s \u00b7 or a human, saying why: " + HUMAN)
ON_AVAILABLE = ("%s (AVAILABLE): origin/feat/%s (as fetched here) is at %s, already on origin/main; while origin has that branch, "
                "any agent records it: bash .uak/bin/uak integrate %s")
FETCHED = "origin/%s (as fetched here) is at %s, already on origin/main"
WHILE = "while origin has that branch, "
L1 = "HACK-001 is approved and not merged (owner agent-1?]0;pwn?): bash .uak/bin/uak merge HACK-001"
L2 = ("HACK-002 is in the human queue: Smoke red?[31m: exit 2? ?gnp · if its pull request is fine, merge it on the forge, "
      "then a human records it and says why: " + HUMAN % "HACK-002")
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
    return [L1, L2] + L3 + STATE["l4"] + [L5, L6]


def once(r, line):
    out = STATE["out"]
    expect(out.splitlines().count(line) == 1, "expected once: %r\nthe digest:\n%s" % (line, out))


def approved_unmerged_is_listed_first(r):
    lines, out = want(r), STATE["out"]
    all_lines = out.splitlines()
    expect(all_lines[:1] and all_lines[0].startswith("Human digest | epoch "), "the title stays the first line:\n" + out)
    expect(all_lines[1:3] == [HEAD, L1], "the section opens the digest and the approved task is its first line:\n" + out)
    expect(block(out) == lines, "each line once, in the order of the plan.\nexpected:\n%s\ngot:\n%s" % ("\n".join(lines), out))
    expect(out.count("is approved and not merged") == 1,
           "only an approval of the handed-in commit, of a task still open, in a record whose name is an ID:\n" + out)
    return "%d lines in order, the approved task first" % len(lines)


def the_human_queue_is_listed(r):
    want(r)
    once(r, L2)
    out = STATE["out"]
    expect(out.count("is in the human queue") == 1, "one entry: a task in the queue is not also 'approved', an integrated one is done:\n" + out)
    return "the reason is printed, the command is integrate"


def freeze_blocked_tasks_are_listed(r):
    want(r)
    for line in L3:
        once(r, line)
    out = STATE["out"]
    expect(out.count("the freeze blocks") == 2, "only tasks in flight with no exception (not Freeze-Allowed, not in ALLOW.md, not "
           "AVAILABLE, not already on main):\n" + out)
    f = fixture(r)
    before = digest(r, f, now="1000200")
    expect("the freeze blocks" not in before and L1 in before, "before the freeze no task is blocked by it:\n" + before)
    push_claims(r, f, {"backlog/FREEZE.md": "# Freeze moved (uak allow --until)\n\n- 1000900 | ana | one more hour\n"})
    moved = digest(r, f)
    expect("the freeze blocks" not in moved and L1 in moved, "a human moved the freeze past now: no task is blocked:\n" + moved)
    push_claims(r, f, {"backlog/FREEZE.md": "# Freeze moved (uak allow --until)\n\n- 1000900 | ana | one more hour\n- 1000350 | ana | no\n"})
    again = digest(r, f)
    expect(block(again) == want(r), "the moved freeze is over: the same section as before:\n" + again)
    return "CLAIMED and BLOCKED with no exception, only after the freeze, not while a human moved it"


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


def nothing_waiting_prints_nothing_new(r):
    f = r.fixture("waiting-none", paths=tasks(3), count=1)
    f.claim(0, "HACK-001")
    out = digest(r, f)
    for word in (HEAD, "approved and not merged", "human queue", "the freeze blocks", "is already on", "belong to no task", "wt rm"):
        expect(word not in out, "nothing waits, yet the digest says %r:\n%s" % (word, out))
    expect(out.splitlines()[0].startswith("Human digest | epoch ") and "Rule: " in out, "the digest itself is printed:\n" + out)
    (f.worktrees[0] / ".uak/bin/lib/untrusted.sh").unlink()
    out = digest(r, f)
    lines = [l for l in out.splitlines() if l.startswith(HEAD[:-1])]
    expect(len(lines) == 1 and "not read (" in lines[0] and "untrusted.sh is missing: bash .uak/bin/doctor)" in lines[0] and "Rule: " in out,
           "without the kit's cleaner the section says it was not read, and the digest goes on:\n" + out)
    return "one claim, one root commit: not a word; without the cleaner: one line that says so"


def at_most_15_lines(r):
    f = r.fixture("waiting-many", paths=tasks(21), count=1)
    f.claim(0, "HACK-021")
    r.run([r.bash, "-c", 'for i in $(seq 1 55); do git commit -q --allow-empty -m "direct $i" || exit 1; done'], cwd=f.seed)
    r.g(f.seed, "push", "-q", "origin", "main")
    r.g(f.clones[0], "fetch", "-q", "origin")
    sha, put = "b" * 40, {}
    for i in range(1, 15):
        tid = "HACK-%03d" % i
        put["tasks/%s.md" % tid] = record(tid, "REVIEW", Owner="agent-1", Task_Tip=sha, Updated="1000000", Next="wait")
        put["reviews/%s.md" % tid] = "ID: %s\nSHA: %s\nVerdict: approve\nReviewer: agent-2\nReviewed: 1000100\n" % (tid, sha)
    push_claims(r, f, put)
    got = block(digest(r, f))
    more = "and 2 more (they show here once these are done: bash .uak/bin/uak digest)"
    expect(len(got) == 14 and got[-1] == more and got[12].startswith("HACK-013 is approved"),
           "15 items: 13 lines and the count of the rest, 15 lines with the title.\n" + "\n".join(got))
    push_claims(r, f, {"tasks/HACK-014.md": record("HACK-014", "CANCELLED")})
    got = block(digest(r, f))
    line = OUTSIDE % ("50", "last 50")
    expect(len(got) == 14 and got[-1] == line and got[12].startswith("HACK-013 is approved"),
           "14 items fit whole (15 lines with the title), the last 50 of 56 commits counted.\n" + "\n".join(got))
    return "15 items print as 15 lines with the count of the rest; 14 items print whole; 56 commits count as the last 50"


def the_cost_does_not_grow_with_integrated_tasks(r):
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
    if bash_major(r) < 4:
        return "not counted: this bash is %d and has no $BASHPID (the count holds where bash is 4 or newer)" % bash_major(r)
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


def seen_agent(f, name):
    """The record of an identity uak has seen on claims, copied from agent-1's."""
    return f.show("meta/agents/agent-1.md").replace("agent-1", name)


def run_fixture(r):
    """Records `uak integrate` takes (made from a real claim's record and worklog) and worktrees in every state, so each
    printed command is RUN as the person its line names.
    on the base  HACK-003 REVIEW, approved by agent-2, merged by hand      -> an agent (the human form follows)
                 HACK-004 REVIEW, no approval, merged by hand              -> a human, with --reason
                 HACK-005 CLAIMED by agent-2, merged by hand               -> its owner (or a human)
                 HACK-007 AVAILABLE, origin/feat/hack-007 merged by hand   -> any agent
                 HACK-010 never claimed (no record on claims, the backlog knows it), origin/feat/hack-010 merged -> any agent
                 HACK-011 REVIEW, two commits, the approval is of the FIRST, merged -> a human, with --reason
                 HACK-012 REVIEW, approved by agent-9 who was retired afterwards, merged -> the agent's command or, when it
                          answers that a human records it (marathon), the human form; sprint records it as not reviewed
    human queue  HACK-013 REVIEW, a valid approval of its tip, not merged yet -> an agent, once it is merged
    not listed   HACK-006 CLAIMED by agent-1, three commits of its own, fast-forwarded: the base's first-parent line holds
                          them like anyone's direct commits, so they count as outside
                 HACK-014 CLAIMED by agent-2, NO commit of its own: its branch was fast-forwarded over another person's direct
                          commit (`uak integrate HACK-014` would record that commit as the task's)
                 HACK-015 CLAIMED by agent-2, its branch dup-015 is at the merged tip the record of HACK-003 names
                 HACK-008 AVAILABLE, its merged branch is other-008 (integrate: "Missing verifiable HEAD or Task-Tip")
                 HACK-009 CLAIMED a moment ago on a reused branch: the local origin/reuse-009 is stale, at a commit merged
                          before the claim (its Task-Base holds it)
    worktrees    HACK-020 on a branch, clean -> wt rm; HACK-021 a detached HEAD with a commit on no branch; HACK-022 stopped in a
                 rebase; HACK-023 in a merge; HACK-024 in a cherry-pick; HACK-025 locked; HACK-026 clean with three ignored
                 paths -> wt rm, the line says so; HACK-027 detached at the base -> wt rm; HACK-028 only .uak-env (the kit's own);
                 HACK-029 a stopped revert; HACK-030 a bisect; HACK-031 a stopped `git am`; HACK-032 a submodule, added and
                 committed; HACK-033 a repository inside it added as a gitlink (no .gitmodules); HACK-034 a submodule added and
                 removed again (its git folder stays under the worktree's own): git removes none of the three
    Not on Windows (they cost many seconds there and their answer cannot differ): 023, 024, 029, 030, 031 are the same test of
    a file in the worktree's git folder as the rebase (022), which runs everywhere; 032, 033, 034 read that same folder and
    the worktree's path, both read on Windows by 022 and by the `git status` of every row."""
    if "run" in STATE:
        return STATE["run"]
    f = r.fixture("waiting-run", paths=tasks(34), count=2, shared_repo=True)
    f.claim(0, "HACK-001")
    f.claim(1, "HACK-002")
    seed, clone = f.seed, f.clones[0]
    root = r.g(seed, "rev-parse", "HEAD").stdout.strip()
    tips, first = {}, {}
    for name, n in (("feat/hack-006", 3), ("feat/hack-003", 1), ("feat/hack-004", 1), ("feat/hack-005", 1), ("feat/hack-007", 1),
                    ("other-008", 1), ("reuse-009", 1), ("feat/hack-010", 1), ("feat/hack-011", 2), ("feat/hack-012", 1),
                    ("feat/hack-013", 1)):
        r.g(seed, "checkout", "-q", "-b", name, root)
        for i in range(n):
            tips[name] = commit(r, seed, "src/%s/%d.txt" % (name.replace("/", "-"), i), "%s: %d" % (name, i))
            first.setdefault(name, tips[name])
    r.g(seed, "checkout", "-q", "main")
    r.g(seed, "merge", "-q", "--ff-only", "feat/hack-006")
    tips["direct"] = commit(r, seed, "notes-of-another.txt", "direct: another person's commit")
    r.g(seed, "branch", "feat/hack-014", tips["direct"])
    r.g(seed, "branch", "dup-015", tips["feat/hack-003"])
    merged = ("feat/hack-003", "feat/hack-004", "feat/hack-005", "feat/hack-007", "other-008", "reuse-009", "feat/hack-010",
              "feat/hack-011", "feat/hack-012")
    for name in merged:
        r.g(seed, "merge", "-q", "--no-ff", "-m", "Merged by hand: " + name, name)
    main = r.g(seed, "rev-parse", "HEAD").stdout.strip()
    r.g(seed, "push", "-q", "origin", "main", "feat/hack-014", "dup-015", *[k for k in tips if k != "direct"])
    r.g(clone, "fetch", "-q", "origin")
    r.g(seed, "push", "-q", "origin", ":reuse-009")
    template = f.show("tasks/HACK-001.md")
    worklog = f.show(f.worklog("HACK-001"))
    put = {}

    def task(tid, owner, state, branch, **more):
        wl = "worklog/WL-1000000-%s-%s-fixture.md" % (owner, tid)
        put[wl] = worklog
        put["tasks/%s.md" % tid] = setf(template.replace("HACK-001", tid), Owner=owner, State=state, Branch=branch,
                                        Worktree="/nowhere/" + tid, Worklog=wl, Task_Base=root, **more)

    def approve(tid, sha, reviewer="agent-2"):
        put["reviews/%s.md" % tid] = approval(tid, sha, reviewer=reviewer, owner="agent-1")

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
    task("HACK-012", "agent-1", "REVIEW", "feat/hack-012", Task_Tip=tips["feat/hack-012"])
    approve("HACK-012", tips["feat/hack-012"], reviewer="agent-9")
    put["meta/agents/agent-9.md"] = seen_agent(f, "agent-9")
    put["meta/retired/agent-9.md"] = "Agent: agent-9\nRetired-By: ana\nRetired: 1000300\n"
    task("HACK-013", "agent-1", "REVIEW", "feat/hack-013", Task_Tip=tips["feat/hack-013"])
    approve("HACK-013", tips["feat/hack-013"])
    put["queue/HACK-013.md"] = "ID: HACK-013\nState: HUMAN\nOwner: agent-1\nUpdated: 1000200\nReason: Smoke red: exit 2\n"
    task("HACK-014", "agent-2", "CLAIMED", "feat/hack-014")
    task("HACK-015", "agent-2", "CLAIMED", "dup-015")
    wts = f.base / "agent-1-wt"
    states = ["020", "021", "022", "025", "026", "027", "028"] + (
        [] if os.name == "nt" else ["023", "024", "029", "030", "031", "032", "033", "034"])
    for n in states:
        put["tasks/HACK-%s.md" % n] = record("HACK-" + n, "INTEGRATED", Owner="agent-1")
        how = ["--detach"] if n in ("021", "027") else ["-b", "feat/hack-" + n]
        r.g(clone, "worktree", "add", "-q", *how, wts / ("hack-" + n), "origin/main")
    exclude = Path(r.g(clone, "rev-parse", "--absolute-git-dir").stdout.strip()) / "info" / "exclude"
    exclude.parent.mkdir(parents=True, exist_ok=True)
    exclude.write_text(".env\n.uak-env\nnode_modules/\n*.log\n", encoding="utf-8")
    r.g(wts / "hack-021", "commit", "-q", "--allow-empty", "-m", "on no branch")
    STATE["lost"] = r.g(wts / "hack-021", "rev-parse", "HEAD").stdout.strip()
    r.g(wts / "hack-022", "commit", "-q", "--allow-empty", "-m", "one")
    out = r.g(wts / "hack-022", "rebase", "--exec", "false", "HEAD~1", allowed=None)
    expect(out.returncode != 0, "the fixture's rebase did not stop: " + out.stdout + out.stderr)
    if "023" in states:
        r.g(clone, "branch", "empty-side", "origin/main")
        side = f.base / "side"
        r.g(clone, "worktree", "add", "-q", side, "empty-side")
        r.g(side, "commit", "-q", "--allow-empty", "-m", "an empty commit")
        r.g(wts / "hack-023", "merge", "-q", "--no-ff", "--no-commit", "empty-side")
        out = r.g(wts / "hack-024", "cherry-pick", "empty-side", allowed=None)
        expect(out.returncode != 0, "the fixture's cherry-pick did not stop: " + out.stdout + out.stderr)
        # A revert of an empty commit, not committed, changes nothing; a bisect only starts; a patch of a file that is there stops `am`.
        r.g(wts / "hack-029", "commit", "-q", "--allow-empty", "-m", "an empty commit to revert")
        r.g(wts / "hack-029", "revert", "--no-commit", "HEAD")
        r.g(wts / "hack-030", "bisect", "start")
        patch = f.base / "one.patch"
        patch.write_bytes(r.g(seed, "format-patch", "-1", "--stdout", tips["feat/hack-003"]).stdout.encode("utf-8"))
        out = r.g(wts / "hack-031", "am", patch, allowed=None)
        expect(out.returncode != 0, "the fixture's am did not stop: " + out.stdout + out.stderr)
        for n, name in (("029", "REVERT_HEAD"), ("030", "BISECT_LOG"), ("031", "rebase-apply")):
            gd = Path(r.g(wts / ("hack-" + n), "rev-parse", "--absolute-git-dir").stdout.strip())
            expect((gd / name).exists(), "the fixture's worktree hack-%s has no %s" % (n, name))
        lib = f.base / "lib"
        lib.mkdir()
        r.g(lib, "init", "-q")
        r.g(lib, "config", "user.name", "Fixture")
        r.g(lib, "config", "user.email", "fixture@example.invalid")
        commit(r, lib, "lib.txt", "a library")
        for n in ("032", "034"):
            r.g(wts / ("hack-" + n), "-c", "protocol.file.allow=always", "submodule", "--quiet", "add", lib.as_posix(), "vendor/lib")
            r.g(wts / ("hack-" + n), "commit", "-q", "-m", "a submodule")
        r.g(wts / "hack-034", "rm", "-q", "vendor/lib")
        r.g(wts / "hack-034", "commit", "-q", "-m", "the submodule is gone")
        inner = wts / "hack-033" / "vendor" / "inner"
        inner.mkdir(parents=True)
        r.g(inner, "init", "-q")
        r.g(inner, "config", "user.name", "Fixture")
        r.g(inner, "config", "user.email", "fixture@example.invalid")
        commit(r, inner, "inner.txt", "a repository inside")
        r.g(wts / "hack-033", "-c", "advice.addEmbeddedRepo=false", "add", "vendor/inner")
        r.g(wts / "hack-033", "commit", "-q", "-m", "a gitlink with no .gitmodules")
    r.g(clone, "worktree", "lock", wts / "hack-025")
    (wts / "hack-026" / ".env").write_text("KEY=value\n", encoding="utf-8")
    (wts / "hack-026" / "build.log").write_text("x\n", encoding="utf-8")
    (wts / "hack-026" / "node_modules" / "a").mkdir(parents=True)
    (wts / "hack-026" / "node_modules" / "a" / "index.js").write_text("x\n", encoding="utf-8")
    (wts / "hack-028" / ".uak-env").write_text("# the kit's own file\n", encoding="utf-8")
    for n in states:
        expect(r.g(wts / ("hack-" + n), "status", "--porcelain").stdout == "", "the fixture's worktree hack-%s shows a change" % n)
    push_claims(r, f, put)
    STATE["run"], STATE["run_tips"], STATE["run_states"] = f, tips, states
    STATE["run_out"] = digest(r, f)
    return f


def printed(r, f, line, start, cwd, agent, end=None, must=True):
    """Runs the command a line prints, byte for byte, as the one the line names."""
    expect(start in line, "no command %r in the line %r" % (start, line))
    cmd = line[line.index(start):]
    if end:
        expect(end in cmd, "the line %r does not go on with %r" % (line, end))
        cmd = cmd[:cmd.index(end)]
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


def line_of(out, tid):
    got = [l for l in block(out) if l.startswith(tid + " ")]
    expect(len(got) == 1, "expected one line of %s in the section:\n%s" % (tid, out))
    return got[0]


def state_of(f, tid):
    return re.search(r"^State: (.*)$", f.show("tasks/%s.md" % tid), re.M).group(1)


def each_integrate_line_runs_as_printed(r):
    f = run_fixture(r)
    out, tips = STATE["run_out"], STATE["run_tips"]
    short = dict((k, v[:7]) for k, v in tips.items())
    queue = ("HACK-013 is in the human queue: Smoke red: exit 2 \u00b7 if its pull request is fine, merge it on the forge, then an "
             "agent asks to record it: bash .uak/bin/uak integrate HACK-013" + IF_HUMAN + HUMAN % "HACK-013")
    want_lines = {
        "HACK-003": ON_APPROVED % ("HACK-003", short["feat/hack-003"], "HACK-003", "HACK-003"),
        "HACK-004": ON_REVIEW % ("HACK-004", short["feat/hack-004"], "HACK-004"),
        "HACK-005": ON_CLAIMED % ("HACK-005", FETCHED % ("feat/hack-005", short["feat/hack-005"]), WHILE, "agent-2", "HACK-005", "HACK-005"),
        "HACK-007": ON_AVAILABLE % ("HACK-007", "hack-007", short["feat/hack-007"], "HACK-007"),
        "HACK-010": ON_AVAILABLE % ("HACK-010", "hack-010", short["feat/hack-010"], "HACK-010"),
        "HACK-011": ON_REVIEW % ("HACK-011", short["feat/hack-011"], "HACK-011"),
        "HACK-012": ON_APPROVED % ("HACK-012", short["feat/hack-012"], "HACK-012", "HACK-012"),
        "HACK-013": queue,
    }
    for tid, line in sorted(want_lines.items()):
        expect(line_of(out, tid) == line, "the line of %s.\nexpected: %s\ngot:      %s" % (tid, line, line_of(out, tid)))
    expect(block(out)[0] == queue, "the queue's entry comes before the tasks on the base:\n" + out)
    expect("it is approved" not in out and "is approved, " not in out,
           "no line of a task on the base says it is approved (a reviewer retired afterwards voids it):\n" + out)
    for tid, why in (("HACK-006", "three commits of its own, fast-forwarded: on the first-parent line they look like anyone's direct commits"),
                     ("HACK-014", "no commit of its own: its branch was fast-forwarded over another person's commit, and integrate would record that commit as the task's"),
                     ("HACK-015", "its branch is at the merged tip the record of HACK-003 names: integrate would record the merge of HACK-003 as its own"),
                     ("HACK-008", "its merged branch is not feat/hack-008: integrate answers 'Missing verifiable HEAD or Task-Tip' to everyone"),
                     ("HACK-009", "claimed after the commit its stale origin/reuse-009 names was merged: no work of this claim is on the base")):
        expect(not [l for l in block(out) if l.startswith(tid + " ")], "%s is listed; %s:\n%s" % (tid, why, out))
    count = OUTSIDE % ("8", "24")
    expect([l for l in block(out) if "belong to no task" in l] == [count],
           "outside: the three commits fast-forwarded for HACK-006, the direct commit, other-008, reuse-009 and their two merges; "
           "not the commit and the merge of HACK-010, which nobody claimed.\nexpected: %s\n%s" % (count, out))
    # As printed: the agent form refused to a human without a reason and to an agent that is not the owner is why each line names who.
    no = r.run([r.bash, "-c", "bash .uak/bin/uak integrate HACK-004"], cwd=f.worktrees[1], allowed=None,
               env={"UAK_REMOTE": "origin", "UAK_NOW": "1000500", "UAK_HUMAN": "", "UAK_AGENT": "agent-2"})
    expect(no.returncode != 0, "an agent recorded an unapproved task: the fixture no longer shows why the human's form is printed")
    no = r.run([r.bash, "-c", "bash .uak/bin/uak integrate HACK-005"], cwd=f.worktrees[0], allowed=None,
               env={"UAK_REMOTE": "origin", "UAK_NOW": "1000500", "UAK_HUMAN": "", "UAK_AGENT": "agent-1"})
    expect(no.returncode != 0, "another agent recorded a claimed task: the fixture no longer shows why the owner is named")
    who = agent_then_human(r, f, want_lines["HACK-003"], "agent-2", f.worktrees[1], f.clones[0])
    expect(who == "agent", "a valid approval of the merged tip: the agent's command records it, yet it was refused")
    printed(r, f, want_lines["HACK-004"], "UAK_HUMAN=NAME", f.clones[0], "")
    printed(r, f, want_lines["HACK-005"], "bash .uak/bin/uak integrate", f.worktrees[1], "agent-2", end=" \u00b7 or a human")
    printed(r, f, want_lines["HACK-007"], "bash .uak/bin/uak integrate", f.worktrees[0], "agent-1")
    printed(r, f, want_lines["HACK-010"], "bash .uak/bin/uak integrate", f.worktrees[0], "agent-1")
    printed(r, f, want_lines["HACK-011"], "UAK_HUMAN=NAME", f.clones[0], "")
    retired = agent_then_human(r, f, want_lines["HACK-012"], "agent-2", f.worktrees[1], f.clones[0])
    # Sprint takes the agent's command and records the work as NOT reviewed: the approval of a retired reviewer is none,
    # which is why the line does not say "approved" (marathon refuses the agent: marathon_prints_the_human_form_only).
    record_012 = f.show("tasks/HACK-012.md")
    expect(retired == "human" or "\nUnreviewed: yes\n" in record_012,
           "the fixture's reviewer agent-9 is retired, yet the record of HACK-012 does not say Unreviewed: the row shows nothing:\n" + record_012)
    # The queue's entry: a person merges the pull request, then the line's command runs.
    r.g(f.seed, "merge", "-q", "--no-ff", "-m", "Merged by hand: feat/hack-013", "feat/hack-013")
    r.g(f.seed, "push", "-q", "origin", "main")
    r.g(f.clones[0], "fetch", "-q", "origin")
    who = agent_then_human(r, f, queue, "agent-2", f.worktrees[1], f.clones[0])
    expect(who == "agent", "a queue entry with a valid approval of the merged tip: the agent's command records it, yet it was refused")
    for tid in sorted(want_lines):
        expect(state_of(f, tid) == "INTEGRATED", "%s: its command ran as printed and the ledger says %s" % (tid, state_of(f, tid)))
    for tid in ("HACK-006", "HACK-014", "HACK-015"):
        expect(state_of(f, tid) == "CLAIMED", "%s was not listed and nobody ran a command for it, yet it is %s" % (tid, state_of(f, tid)))
    after = digest(r, f, now="1000600")
    left = [l for l in block(after) if re.match(r"HACK-0(0[3-7]|1[0-5]) ", l)]
    expect(not left, "a command ran as printed and its line is still there:\n" + "\n".join(left))
    count = OUTSIDE % ("8", "26")
    expect([l for l in block(after) if "belong to no task" in l] == [count],
           "after the eight records the same eight commits are outside (the commit of HACK-013 and its merge are its own).\nexpected: %s\n%s" % (count, after))
    STATE["run_out"] = after
    return ("approved: an agent, the human form after it; no approval or one of an older commit: a human with --reason; a reviewer "
            "retired afterwards: recorded by %s, not reviewed; CLAIMED: its owner; AVAILABLE with "
            "and without a record: any agent; the queue's entry once merged: an agent; fast-forwarded with three commits, with "
            "none, and at another task's tip: not listed; 8 commands run, 8 lines gone, 8 of 24 commits outside, 8 of 26 after"
            % ("the agent's command" if retired == "agent" else "the human's form"))


def wt_rm_is_offered_only_where_nothing_is_lost(r):
    f = run_fixture(r)
    out, states = STATE["run_out"], STATE["run_states"]
    clone, wts = f.clones[0], f.base / "agent-1-wt"
    plain = "HACK-%s is integrated and its worktree has no uncommitted change; remove it: bash .uak/bin/wt rm HACK-%s"
    ignored = ("HACK-026 is integrated and its worktree has no uncommitted change, but 3 ignored file(s) or folder(s) such as .env "
               "go with it; remove it: bash .uak/bin/wt rm HACK-026")
    offered = {"020": plain % ("020", "020"), "026": ignored, "027": plain % ("027", "027"), "028": plain % ("028", "028")}
    why = {"021": "a detached HEAD with a commit on no branch: removing it loses the commit", "022": "stopped in a rebase",
           "023": "in a merge", "024": "in a cherry-pick", "025": "locked: wt rm cannot remove it", "029": "a revert is stopped in it",
           "030": "a bisect is running in it", "031": "a `git am` is stopped in it",
           "032": "it holds a submodule: git cannot remove it", "033": "it holds a repository added as a gitlink: git cannot remove it",
           "034": "a submodule's git folder is still under its own: git cannot remove it"}
    expect(not [l for l in block(out) if " more (they show here once these are done" in l],
           "the section is cut at its 15 lines: a worktree offered by mistake would not show, so the rows below prove nothing:\n" + out)
    for n in states:
        got = [l for l in block(out) if "wt rm HACK-" + n in l]
        if n in offered:
            expect(got == [offered[n]], "the worktree of HACK-%s.\nexpected: %s\ngot: %s\n%s" % (n, offered[n], got, out))
        else:
            expect(not got, "wt rm is offered for HACK-%s (%s):\n%s" % (n, why[n], "\n".join(got)))
    for n in ("032", "033", "034"):
        if n in states:
            no = r.run([r.bash, "-c", "bash .uak/bin/wt rm HACK-" + n], cwd=clone, allowed=None,
                       env={"UAK_REMOTE": "origin", "UAK_NOW": "1000500", "UAK_HUMAN": "", "UAK_AGENT": ""})
            expect(no.returncode != 0 and (wts / ("hack-" + n)).exists(),
                   "wt rm HACK-%s removed the worktree: the fixture no longer shows why it is not offered" % n)

    def dangling():
        return sorted(l for l in r.g(clone, "fsck", "--lost-found", allowed=None).stdout.splitlines() if l.startswith("dangling commit"))

    before = dangling()
    for n in ("020", "026", "027"):
        printed(r, f, offered[n], "bash .uak/bin/wt rm", clone, "")
        expect(not (wts / ("hack-" + n)).exists(), "wt rm HACK-%s ran and the worktree is still there" % n)
    for n in ("020", "026"):
        r.g(clone, "rev-parse", "--verify", "-q", "refs/heads/feat/hack-" + n)
    expect(dangling() == before, "a commit became unreachable: %r, before %r" % (dangling(), before))
    expect(r.g(wts / "hack-021", "rev-parse", "HEAD").stdout.strip() == STATE["lost"], "the detached worktree and its commit are kept")
    after = digest(r, f, now="1000700")
    left = [l for l in block(after) if re.search(r"wt rm HACK-0(20|26|27)$", l)]
    expect(not left and offered["028"] in block(after), "the removed worktrees are gone from the digest, the other stays:\n" + after)
    skipped = (", in a merge, a cherry-pick, a revert, a bisect or an am, with a submodule, a gitlink or a removed submodule's folder"
               if "023" in states else "; the merge, cherry-pick, revert, bisect, am and submodule rows not run on Windows (the same "
               "tests of the worktree's git folder and path as the rebase)")
    return "offered: on a branch, detached at the base, with ignored paths (said), with .uak-env only; not offered: commits on no branch, in a rebase, locked%s; 3 ran, no commit lost, the branches kept" % skipped


def marathon_fixture(r):
    """Marathon, its commands run as printed:
    HACK-003 REVIEW, a valid approval of the merged tip   -> an agent (the human form follows)
    HACK-004 REVIEW, approved by agent-9, retired afterwards -> the agent is refused, the human form of the same line works
    HACK-005 never claimed, origin/feat/hack-005 merged   -> a human, with --reason"""
    f = r.fixture("waiting-marathon", paths=tasks(5), count=2, shared_repo=True)
    f.claim(0, "HACK-001")
    f.claim(1, "HACK-002")
    seed, clone = f.seed, f.clones[0]
    root = r.g(seed, "rev-parse", "HEAD").stdout.strip()
    tips = {}
    for name in ("feat/hack-003", "feat/hack-004", "feat/hack-005"):
        r.g(seed, "checkout", "-q", "-b", name, root)
        tips[name] = commit(r, seed, "src/%s/0.txt" % name.replace("/", "-"), name)
    r.g(seed, "checkout", "-q", "main")
    commit(r, seed, ".uak/PROJECT.md", "direct: marathon", (seed / ".uak/PROJECT.md").read_text(encoding="utf-8") + "Mode: marathon\n")
    for name in sorted(tips):
        r.g(seed, "merge", "-q", "--no-ff", "-m", "Merged by hand: " + name, name)
    r.g(seed, "push", "-q", "origin", "main", *sorted(tips))
    r.g(clone, "fetch", "-q", "origin")
    template, worklog, put = f.show("tasks/HACK-001.md"), f.show(f.worklog("HACK-001")), {}
    for tid, reviewer in (("HACK-003", "agent-2"), ("HACK-004", "agent-9")):
        branch = "feat/" + tid.lower()
        wl = "worklog/WL-1000000-agent-1-%s-fixture.md" % tid
        put[wl] = worklog
        put["tasks/%s.md" % tid] = setf(template.replace("HACK-001", tid), Owner="agent-1", State="REVIEW", Branch=branch,
                                        Worktree="/nowhere/" + tid, Worklog=wl, Task_Base=root, Task_Tip=tips[branch])
        put["reviews/%s.md" % tid] = approval(tid, tips[branch], reviewer=reviewer, owner="agent-1")
    put["meta/agents/agent-9.md"] = seen_agent(f, "agent-9")
    put["meta/retired/agent-9.md"] = "Agent: agent-9\nRetired-By: ana\nRetired: 1000300\n"
    push_claims(r, f, put)
    return f, tips


def marathon_prints_the_human_form_only(r):
    """In marathon `uak integrate` records unreviewed work only for a human with a reason: no owner's or agent's form is printed
    for a task that is not in REVIEW; a task in REVIEW prints the same two forms as in sprint.
    Last on the first fixture: it adds a commit to its base."""
    f = fixture(r)
    seed = f.seed
    commit(r, seed, ".uak/PROJECT.md", "direct: marathon", (seed / ".uak/PROJECT.md").read_text(encoding="utf-8") + "Mode: marathon\n")
    r.g(seed, "push", "-q", "origin", "main")
    r.g(f.clones[0], "fetch", "-q", "origin")
    out, tips = digest(r, f), STATE["tips"]
    for tid, branch in (("HACK-013", "feat/hack-013"), ("HACK-010", "feat/hack-010")):
        state = "CLAIMED" if tid == "HACK-013" else "AVAILABLE"
        line = "%s (%s): %s; %sa human records it and says why: %s" % (tid, state, FETCHED % (branch, tips[branch][:7]), WHILE, HUMAN % tid)
        expect(line_of(out, tid) == line, "marathon, the line of %s.\nexpected: %s\ngot:      %s" % (tid, line, line_of(out, tid)))
    expect("records it: bash .uak/bin/uak integrate" not in "\n".join(l for l in block(out) if "(REVIEW)" not in l),
           "marathon: no agent records unreviewed work, yet a line prints the agent's form:\n" + out)
    # The freeze's line, run as printed by a human (the quoted TEXT is one word to the shell, as in the integrate lines).
    frozen = [l for l in block(out) if l.startswith("HACK-003 (CLAIMED): the freeze blocks")]
    expect(frozen == [L3[0]], "the freeze's line of HACK-003:\n" + out)
    printed(r, f, frozen[0], "UAK_HUMAN=NAME", f.clones[0], "")
    after = digest(r, f)
    expect("HACK-003 (CLAIMED): the freeze blocks" not in after and L3[1] in after,
           "the allow ran as printed: its line is gone, the other task's stays:\n" + after)
    f, tips = marathon_fixture(r)
    out = digest(r, f)
    short = dict((k, v[:7]) for k, v in tips.items())
    lines = {"HACK-003": ON_APPROVED % ("HACK-003", short["feat/hack-003"], "HACK-003", "HACK-003"),
             "HACK-004": ON_APPROVED % ("HACK-004", short["feat/hack-004"], "HACK-004", "HACK-004"),
             "HACK-005": "HACK-005 (AVAILABLE): %s; %sa human records it and says why: %s" % (
                 FETCHED % ("feat/hack-005", short["feat/hack-005"]), WHILE, HUMAN % "HACK-005")}
    for tid, line in sorted(lines.items()):
        expect(line_of(out, tid) == line, "marathon, the line of %s.\nexpected: %s\ngot:      %s" % (tid, line, line_of(out, tid)))
    expect("it is approved" not in out, "marathon: no line says it is approved:\n" + out)
    who = agent_then_human(r, f, lines["HACK-003"], "agent-2", f.worktrees[1], f.clones[0])
    expect(who == "agent", "marathon, a valid approval of the merged tip: the agent's command records it, yet it was refused")
    who = agent_then_human(r, f, lines["HACK-004"], "agent-2", f.worktrees[1], f.clones[0])
    expect(who == "human", "marathon: the fixture's reviewer agent-9 is retired, yet an agent recorded its approval: the row shows nothing")
    printed(r, f, lines["HACK-005"], "UAK_HUMAN=NAME", f.clones[0], "")
    for tid in sorted(lines):
        expect(state_of(f, tid) == "INTEGRATED", "marathon, %s: its command ran as printed and the ledger says %s" % (tid, state_of(f, tid)))
    after = block(digest(r, f, now="1000600"))
    expect(not [l for l in after if re.match(r"HACK-00[345] ", l)], "marathon: a command ran as printed and its line is still there:\n" + "\n".join(after))
    return ("a CLAIMED and an AVAILABLE task on the base: the human's form with --reason, no owner's form; REVIEW with an approval: "
            "the agent's form runs, and with a reviewer retired afterwards it is refused and the human's form of the same line "
            "works; a task nobody claimed: the human's form runs; 3 lines gone")


TESTS = [approved_unmerged_is_listed_first, the_human_queue_is_listed, freeze_blocked_tasks_are_listed,
         a_branch_on_main_is_named_with_integrate, commits_outside_tasks_are_counted, clean_integrated_worktrees_are_listed,
         text_from_records_is_printed_clean, nothing_is_written_and_no_forge_is_called, nothing_waiting_prints_nothing_new,
         at_most_15_lines, the_cost_does_not_grow_with_integrated_tasks, each_integrate_line_runs_as_printed,
         wt_rm_is_offered_only_where_nothing_is_lost, marathon_prints_the_human_form_only]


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
