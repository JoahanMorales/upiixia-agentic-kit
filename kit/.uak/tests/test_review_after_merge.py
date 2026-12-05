#!/usr/bin/env python3
"""UAK-288: a reviewer reviews work after it was merged without a review. After UAK-287 a record of work nobody approved says
`Unreviewed: yes` (with `Approval`, `Recorded-By`, no `Reviewer`), and nothing let anyone review that code: on main,
`uak review` of an INTEGRATED task wrote an ordinary review over `reviews/ID.md` (a reject there replaced the approval the
record names, and `--start` said "it needs a merge"). The human decided (2026-12-03) that such work is reviewed after the
merge by a reviewer agent.
After: `uak review ID --start` and `--sha SHA --verdict approve|reject` on an INTEGRATED task whose record says
`Unreviewed: yes` is a review after the merge: the rule of a normal review (not the Owner, an eligible identity, another
reviewer's lock), `--sha` only the record's Task-Tip or Merge-Commit, the verdict ADDED as `Reviewed-After-Merge` (the
fields that say how the code reached the base stay), one event, one message to the task and to `human`; a reject opens a
follow-up titled with the note (or, without Plan-Channel: claims, tells the human a plan adds it); nothing moves back.
  - an_unreviewed_merge_can_be_reviewed_after: --start (lock, the commit, the one diff command), the other reviewer's lock
    (`review-locked` and the verdict's words), every SHA that is not the commit that landed refused with both values;
  - the_author_cannot_review_after_the_merge: the owner (also from its own worktree), a never-claimed task's recorder, an
    identity that is no reviewer, the human who recorded it: the words of a normal review;
  - an_approve_after_the_merge_is_recorded: the record gains one line and loses none, reviews/ID.md (a reject a human merged
    over) unchanged, one event no reader takes for a review before the merge, one message, Participants unchanged;
  - a_reject_after_the_merge_opens_a_followup: --cause and --note needed, the follow-up, a note with newlines forges no line,
    the dependent stays free;
  - a_reject_without_claims_plans_tells_the_human: the reject is recorded, the human's message holds the note;
  - a_second_verdict_after_the_merge_is_refused: by the same or another reviewer, and two reviewers at once;
  - a_reviewed_task_is_not_reviewed_again: an INTEGRATED task with a review before its merge records nothing.
Real Git, a local bare remote; the fixtures of test_integrate_outside and test_integrate_truthful."""
import argparse
import concurrent.futures
import os
import re
import tempfile
import threading
import time
from pathlib import Path

from test_hack import Runner, expect, resolve_binary
from test_integrate_outside import commit_file, record, seed, seed_pull
from test_integrate_outside_truth import REASON, as_human, fields, refusal

ID = "HACK-001"
NOTE = "src/one.txt:1 - the bytes are wrong - cat src/one.txt"  # ASCII: a Windows argv
WHO = {"agent-1": 0, "agent-2": 1, "agent-3": 2}


def env(who, now="1000300"):
    e = {"UAK_AGENT": who, "UAK_REMOTE": "origin", "UAK_HUMAN": ""}
    if now:
        e["UAK_NOW"] = now
    return e


def review(r, f, who, *args, now="1000300", cwd=None):
    """WHO's `uak review HACK-001 ARGS` from its own clone (agent-1: the author's)."""
    return r.run([r.bash, ".uak/bin/uak", "review", ID, *args], cwd=cwd or f.clones[WHO[who]], env=env(who, now), allowed=None)


def claims_tip(r, f):
    return r.g(f.remote, "rev-parse", "claims").stdout.strip()


def messages(f):
    """The lines of the message log (claims) as (to, kind, task, text)."""
    if "inbox/log.md" not in f.files("inbox/"):
        return []
    out = []
    for line in f.show("inbox/log.md").splitlines():
        if re.match(r"^- [0-9]+ \| ", line):
            cols = line.split(" | ", 6)
            out.append((cols[3], cols[4], cols[5], cols[6]))
    return out


def events(f):
    wl = fields(record(f, ID))["Worklog"]
    return [line for line in f.show(wl).splitlines() if line.startswith("- 10")]


def maybe(f, path):
    return f.show(path) if path in f.files(path) else None


def plan_channel(r, f):
    """Plan-Channel: claims on main (followup_mutate reads PROJECT.md of the base)."""
    seed_pull(r, f)
    p = f.seed / ".uak" / "PROJECT.md"
    p.write_bytes(p.read_bytes() + b"Plan-Channel: claims\n")
    r.g(f.seed, "add", ".uak/PROJECT.md")
    r.g(f.seed, "commit", "-q", "-m", "Plan-Channel: claims")
    seed(r, f, "push", "-q", "origin", "main")


def board(r, name, pre="none", plan=False):
    """HACK-001 by agent-1 in REVIEW with two commits (OLDER, then TIP), merged on main as a merge commit with no approval of
    the tip (PRE none, or a reject by agent-2), recorded by the human boss with a reason (UAK-287: Unreviewed: yes). PRE
    approve: agent-2 approved the tip and agent-1 records the merge (Reviewer: agent-2). agent-2 and agent-3 are registered
    reviewers; HACK-002 depends on HACK-001. Returns (fixture, older, tip, merge commit, Task-Base)."""
    f = r.fixture(name, count=3, dependencies={"HACK-002": ID})
    if plan:
        plan_channel(r, f)
    f.claim(0, ID)
    w = f.worktrees[0]
    (w / ".uak-env").write_bytes(("UAK_TASK=%s\nUAK_AGENT=agent-1\n" % ID).encode())
    commit_file(r, w, "src/one.txt", "first try\n", ID + ": first try")
    older = r.g(w, "rev-parse", "HEAD").stdout.strip()
    commit_file(r, w, "src/one.txt", "the work\n", ID + ": the work")
    tip = r.g(w, "rev-parse", "HEAD").stdout.strip()
    r.g(w, "push", "-q", "origin", f.branches[0])
    f.hack(0, "done", ID, "--pr", "https://example.invalid/pull/1", "--evidence", "x", "--no-red", "fixture", now=1000010)
    f.hack(0, "register-reviewer", "agent-2", "agent-3", human=True, now=1000011)
    if pre != "none":
        args = ("--verdict", "approve") if pre == "approve" else ("--verdict", "reject", "--cause", "other", "--note", "before")
        out = review(r, f, "agent-2", "--sha", tip, *args, now="1000020")
        expect(out.returncode == 0, "the review before the merge: " + out.stdout + out.stderr)
    seed_pull(r, f)
    seed(r, f, "merge", "-q", "--no-ff", "-m", "Merge PR 1", "origin/" + f.branches[0])
    seed(r, f, "push", "-q", "origin", "main")
    merged = r.g(f.seed, "rev-parse", "HEAD").stdout.strip()
    if pre == "approve":
        out = f.hack(0, "integrate", ID, now=1000100, allowed=None)
    else:
        out = as_human(r, f, "--reason", REASON)
    expect(out.returncode == 0, "integrate: " + out.stdout + out.stderr)
    rec = fields(record(f, ID))
    expect(rec.get("State") == "INTEGRATED" and rec.get("Merge-Commit") == merged and rec.get("Task-Tip") == tip,
           "the fixture's record: %r" % rec)
    if pre == "approve":
        expect(rec.get("Reviewer") == "agent-2" and "Unreviewed" not in rec, "a reviewed merge: %r" % rec)
    else:
        expect(rec.get("Unreviewed") == "yes" and rec.get("Recorded-By") == "boss" and "Reviewer" not in rec, "UAK-287's record: %r" % rec)
    return f, older, tip, merged, rec["Task-Base"]


def refused(out, first, label):
    line = refusal(out.stdout + out.stderr)
    expect(out.returncode != 0 and line.startswith(first), "%s: expected a refusal starting %r, got rc %d: %s" % (
        label, first, out.returncode, (out.stdout + out.stderr)[-1200:]))
    return line


def an_unreviewed_merge_can_be_reviewed_after(r):
    f, older, tip, merged, base = board(r, "ram-start")
    out = review(r, f, "agent-2", "--start")
    text = out.stdout + out.stderr
    expect(out.returncode == 0 and "OK review --start %s" % ID in text, "--start: " + text)
    expect("git diff %s %s" % (base[:7], tip[:7]) in text, "--start prints the one diff of the merged work (Task-Base, Task-Tip): " + text)
    expect("Task-Tip %s" % tip[:7] in text and "Merge-Commit %s" % merged[:7] in text, "--start names the commit to review: " + text)
    lock = fields(f.show("reviews/%s.reviewing" % ID))
    expect(lock.get("Reviewer") == "agent-2" and lock.get("SHA") == tip, "--start takes the review lock: %r" % lock)
    expect(maybe(f, "reviews/%s.md" % ID) is None, "--start writes no review")
    held = claims_tip(r, f)
    refused(review(r, f, "agent-3", "--start"), "CONFLICT: agent-2 is already reviewing %s at this SHA (" % ID, "another reviewer's --start")
    line = refused(review(r, f, "agent-3", "--sha", tip, "--verdict", "approve"), "CONFLICT: agent-2 is reviewing %s at this SHA (" % ID, "another reviewer's verdict")
    expect(line.endswith("their verdict decides. Nothing recorded."), "the words of a normal review: " + line)
    commit_file(r, f.worktrees[1], "src/two.txt", "another branch\n", "not HACK-001")
    other = r.g(f.worktrees[1], "rev-parse", "HEAD").stdout.strip()
    r.g(f.worktrees[1], "push", "-q", "origin", f.branches[1])
    wrong = [("6 characters of the tip", tip[:6]), ("6 of the merge commit", merged[:6]), ("the older commit", older),
             ("7 of the older commit", older[:7]), ("the Task-Base, on main", base), ("another branch's commit", other),
             ("a made-up SHA", "0123456789abcdef0123456789abcdef01234567"), ("the tip and one more character", tip + "0"),
             ("a branch name", "main"), ("HEAD", "HEAD"), ("the tip's parent by name", tip[:7] + "^")]
    if os.name == "nt":  # a bash start there costs about five times Linux's: one SHA of each kind
        wrong = [w for w in wrong if w[0] in ("6 characters of the tip", "the older commit", "another branch's commit", "a branch name")]
    for label, sha in wrong:
        line = refused(review(r, f, "agent-2", "--sha", sha, "--verdict", "approve"),
                       "CONFLICT: --sha %s is not the commit of %s that landed on main: " % (sha, ID), label)
        expect(tip[:7] in line and merged[:7] in line, "%s: the refusal names both values: %s" % (label, line))
        expect(claims_tip(r, f) == held, "%s: nothing recorded" % label)
    out = review(r, f, "agent-2", "--sha", merged[:7], "--verdict", "approve", "--note", "read it whole")
    expect(out.returncode == 0, "an approve naming 7 characters of the Merge-Commit: " + out.stdout + out.stderr)
    rec = fields(record(f, ID))
    expect(rec.get("Reviewed-After-Merge") == "approve by agent-2 at %s (1000300)" % merged[:7], "the record: %r" % rec)
    expect("reviews/%s.reviewing" % ID not in f.files("reviews/"), "the verdict gives the lock back")
    return "start, lock, %d SHAs refused, approve at the merge commit" % len(wrong)


def unclaimed_board(r, name):
    """HACK-003, never claimed: agent-1 built it on feat/hack-003 outside the kit, a person merged it, agent-1 records it
    (Owner: agent-1, who recorded it; no Task-Base). Returns (fixture, tip, merge commit)."""
    f = r.fixture(name, count=3)
    seed_pull(r, f)
    seed(r, f, "checkout", "-q", "-b", "feat/hack-003")
    commit_file(r, f.seed, "src/three.txt", "built outside the claim\n", "HACK-003: built outside the claim")
    tip = r.g(f.seed, "rev-parse", "HEAD").stdout.strip()
    seed(r, f, "push", "-q", "origin", "feat/hack-003")
    seed(r, f, "checkout", "-q", "main")
    seed(r, f, "merge", "-q", "--no-ff", "-m", "Merge PR 3", "feat/hack-003")
    seed(r, f, "push", "-q", "origin", "main")
    merged = r.g(f.seed, "rev-parse", "HEAD").stdout.strip()
    out = f.hack(0, "integrate", "HACK-003", now=1000100, allowed=None)
    expect(out.returncode == 0, "integrate of a task never claimed: " + out.stdout + out.stderr)
    rec = fields(record(f, "HACK-003"))
    expect(rec.get("Owner") == "agent-1" and rec.get("Unreviewed") == "yes" and "Task-Base" not in rec and
           rec.get("Merge-Commit") == merged, "the never-claimed record: %r" % rec)
    f.hack(0, "register-reviewer", "agent-2", human=True, now=1000011)
    return f, tip, merged


def the_author_cannot_review_after_the_merge(r):
    f, _, tip, _, _ = board(r, "ram-author")
    held = claims_tip(r, f)
    own = "CONFLICT: The owner cannot approve their own task."
    rows = [("the owner's --start", review(r, f, "agent-1", "--start"), own),
            ("the owner's approve", review(r, f, "agent-1", "--sha", tip, "--verdict", "approve"), own),
            ("the owner's reject", review(r, f, "agent-1", "--sha", tip, "--verdict", "reject", "--cause", "other", "--note", NOTE), own),
            # In the author's worktree its .uak-env wins over the shell's UAK_AGENT: the owner still, said as for a normal review.
            ("from the author's worktree", review(r, f, "agent-2", "--sha", tip, "--verdict", "approve", cwd=f.worktrees[0]),
             own + " This worktree's .uak-env names agent-1 (the shell had agent-2)"),
            ("no reviewer (no claim, no role)", review(r, f, "agent-9", "--sha", tip, "--verdict", "approve", cwd=f.clones[2]),
             "CONFLICT: The reviewer needs an active own claim or a registered role."),
            ("the human who recorded it", r.run([r.bash, ".uak/bin/uak", "review", ID, "--sha", tip, "--verdict", "approve"],
                                                cwd=f.clones[0], env={"UAK_AGENT": "", "UAK_HUMAN": "boss", "UAK_NOW": "1000300",
                                                                      "UAK_REMOTE": "origin"}, allowed=None), "CONFLICT: ")]
    for label, out, first in rows:
        refused(out, first, label)
        expect(claims_tip(r, f) == held, "%s: nothing recorded" % label)
    expect("Reviewed-After-Merge" not in record(f, ID), "no verdict after the refusals")
    u, utip, umerged = unclaimed_board(r, "ram-author-unclaimed")
    held = claims_tip(r, u)
    out = r.run([r.bash, ".uak/bin/uak", "review", "HACK-003", "--sha", utip, "--verdict", "approve"], cwd=u.clones[0],
                env=env("agent-1"), allowed=None)
    refused(out, own, "the recorder of a task never claimed")
    expect(claims_tip(r, u) == held, "the recorder: nothing recorded")
    out = r.run([r.bash, ".uak/bin/uak", "review", "HACK-003", "--start"], cwd=u.clones[1], env=env("agent-2"), allowed=None)
    text = out.stdout + out.stderr
    expect(out.returncode == 0 and "git diff %s^1 %s" % (umerged[:7], umerged[:7]) in text,
           "no Task-Base: the diff of the merge commit's first parent and the merge commit: " + text)
    return "%d refusals with a normal review's words; never claimed: recorder refused, merge-commit diff" % (len(rows) + 1)


def integration_view(r, f):
    """What metrics (the task's and the project's, --json) and the autopsy say, read at one clock (UAK_NOW 1000900)."""
    out = []
    for args in (("metrics", "--task", ID, "--json"), ("metrics", "--json"), ("autopsy", "--since", "1970-01-01", "--out", str(f.base / "autopsy.md"))):
        o = r.run([r.bash, ".uak/bin/uak", *args], cwd=f.clones[1], env=env("agent-2", "1000900"), allowed=None)
        expect(o.returncode == 0, "%s: %s" % (args[0], o.stdout + o.stderr))
        out.append(o.stdout if args[0] == "metrics" else (f.base / "autopsy.md").read_bytes().decode("utf-8"))
    return out


def an_approve_after_the_merge_is_recorded(r):
    f, _, tip, merged, _ = board(r, "ram-approve", pre="reject")
    before, rv, msgs, evs = record(f, ID), f.show("reviews/%s.md" % ID), messages(f), events(f)
    view = integration_view(r, f)
    expect("Rejected-By: agent-2" in rv, "the reject a human merged over: " + rv)
    out = review(r, f, "agent-3", "--sha", tip, "--verdict", "approve", "--note", "read src/one.txt")
    expect(out.returncode == 0, "approve after the merge: " + out.stdout + out.stderr)
    after = record(f, ID)
    # Events and Sessions count the event itself (coord_event), as for every command.
    counters = ("Events: ", "Sessions: ")
    gone = [line for line in before.splitlines() if line not in after.splitlines() and not line.startswith(counters)]
    added = [line for line in after.splitlines() if line not in before.splitlines() and not line.startswith(counters)]
    expect(not gone and added == ["Reviewed-After-Merge: approve by agent-3 at %s (1000300)" % tip[:7]],
           "the record gains one line and keeps every other (Unreviewed, Approval, Recorded-By, Participants): gone %r added %r" % (gone, added))
    rec = fields(after)
    expect(rec["Unreviewed"] == "yes" and rec["Approval"] == "none" and rec["Recorded-By"] == "boss" and "Reviewer" not in rec,
           "how the code reached main stays: %r" % rec)
    expect(f.show("reviews/%s.md" % ID) == rv, "reviews/%s.md, the review before the merge, is unchanged" % ID)
    new_ev = events(f)[len(evs):]
    expect(len(new_ev) == 1 and " | review after the merge; approve; SHA %s; reviewer agent-3" % tip in new_ev[0],
           "one event: %r" % new_ev)
    expect(not any(" | review; " in e for e in new_ev), "no event a reader takes for a review before the merge: %r" % new_ev)
    new_msg = messages(f)[len(msgs):]
    expect(len(new_msg) == 1 and new_msg[0][0] == "task:%s,human" % ID and new_msg[0][1] == "info" and
           "approved by agent-3" in new_msg[0][3] and "read src/one.txt" in new_msg[0][3], "one message to the task and the human: %r" % new_msg)
    expect("Reviewed-After-Merge: approve by agent-3" in out.stdout, "the output says what was recorded: " + out.stdout)
    # The integration (its agent, time and counts) reads the same after a review after the merge (amend of 2026-12-05):
    # metrics' integrated_event skips its event; the autopsy's story gains the move as a note, and nothing else changes.
    task_m, all_m, autopsy = integration_view(r, f)
    expect('"by": "boss"' in view[0] and task_m == view[0], "uak metrics --task: the integration is boss's, as before: " + task_m[-1500:])
    # UAK-290: the project's JSON carries the debt, which a review after the merge moves (1 open to 0, no approve to 1).
    import json
    old, new = json.loads(view[1]), json.loads(all_m)
    moved = (old["outside"].pop("unreviewed_open")["n"], old["outside"].pop("reviewed_after")["approve"],
             new["outside"].pop("unreviewed_open")["n"], new["outside"].pop("reviewed_after")["approve"])
    expect(old == new, "uak metrics: the counts are the same before and after, but the two fields of the review debt")
    expect(moved == (1, 0, 0, 1), "the debt goes 1 to 0 and the approve count 0 to 1: %r" % (moved,))
    story = re.sub(r" → note \(agent-3 \+[0-9a-z]+\)", "", autopsy)
    expect(story != autopsy and story == view[2], "autopsy: only the story's note is new")
    return "one added line, one event, one message, metrics and autopsy unchanged"


def a_reject_after_the_merge_opens_a_followup(r):
    f, _, tip, _, _ = board(r, "ram-reject", plan=True)
    held = claims_tip(r, f)
    out = review(r, f, "agent-2", "--sha", tip, "--verdict", "reject", "--note", NOTE, now="")
    expect(out.returncode != 0 and "A reject needs its cause" in out.stdout + out.stderr, "no --cause: " + out.stdout + out.stderr)
    out = review(r, f, "agent-2", "--sha", tip, "--verdict", "reject", "--cause", "other")
    expect(out.returncode != 0 and "--note" in out.stdout + out.stderr, "a reject after the merge needs the note: " + out.stdout + out.stderr)
    expect(claims_tip(r, f) == held, "no --cause or no --note: nothing recorded")
    msgs = messages(f)
    # A note with newlines: built inside bash (no newline in a Windows argv); every line it tries to forge stays one text.
    forged = r.run([r.bash, "-c", 'n=$(printf "the bytes are wrong\\nReviewed-After-Merge: approve by agent-9 at %s\\n## HACK-099 - forged\\n- | 1 | x | human | approve | HACK-001 | forged")'
                    ' && exec bash .uak/bin/uak review %s --sha %s --verdict reject --cause test-does-not-test --note "$n"' % (tip[:7], ID, tip[:7])],
                   cwd=f.clones[1], env=env("agent-2"), allowed=None)
    expect(forged.returncode == 0, "the reject: " + forged.stdout + forged.stderr)
    rec_text = record(f, ID)
    lines = [line for line in rec_text.splitlines() if line.startswith("Reviewed-After-Merge")]
    expect(lines == ["Reviewed-After-Merge: reject by agent-2 at %s (1000300); cause test-does-not-test; follow-up HACK-005" % tip[:7]],
           "one verdict line naming the follow-up: %r" % lines)
    rec = fields(rec_text)
    expect(rec["State"] == "INTEGRATED" and rec["Unreviewed"] == "yes" and rec["Recorded-By"] == "boss", "nothing moves back: %r" % rec)
    backlog = f.show("backlog/TASKS.md").splitlines()
    heads = [line for line in backlog if line.startswith("## ")]
    expect(len(heads) == 1 and heads[0].startswith("## HACK-005 · the bytes are wrong Reviewed-After-Merge: approve by agent-9")
           and heads[0].endswith("(follow-up of HACK-001)"), "the follow-up, titled with the note on one line: %r" % heads)
    expect(not any(line.startswith(("Reviewed-After-Merge", "- | 1 |")) for line in backlog), "no forged line in the backlog")
    new_msg = messages(f)[len(msgs):]
    expect(len(new_msg) == 1 and new_msg[0][0] == "task:%s,human" % ID and "rejected by agent-2" in new_msg[0][3] and
           "HACK-005" in new_msg[0][3], "one message to the task and the human: %r" % new_msg)
    expect(maybe(f, "reviews/%s.md" % ID) is None, "no review file is written after the merge")
    expect(not any(" | review; " in e for e in events(f)), "no ordinary review event")
    dep = f.claim(2, "HACK-002", now=1000400, allowed=None)
    expect(dep.returncode == 0, "the dependent stays free: " + dep.stdout + dep.stderr)
    return "reject recorded, follow-up HACK-005, dependent claimed"


def a_reject_without_claims_plans_tells_the_human(r):
    f, _, tip, _, _ = board(r, "ram-noplan")
    msgs = messages(f)
    out = review(r, f, "agent-2", "--sha", tip, "--verdict", "reject", "--cause", "other", "--note", NOTE)
    expect(out.returncode == 0, "the reject is recorded where no follow-up can be: " + out.stdout + out.stderr)
    rec = fields(record(f, ID))
    expect(rec.get("Reviewed-After-Merge") == "reject by agent-2 at %s (1000300); cause other; no follow-up (Plan-Channel is not claims)" % tip[:7],
           "the record: %r" % rec)
    expect(rec["State"] == "INTEGRATED" and rec["Unreviewed"] == "yes", "nothing moves back: %r" % rec)
    expect(maybe(f, "backlog/TASKS.md") is None, "no follow-up task")
    new_msg = messages(f)[len(msgs):]
    expect(len(new_msg) == 1 and new_msg[0][0] == "task:%s,human" % ID, "one message to the task and the human: %r" % new_msg)
    text = new_msg[0][3]
    expect(NOTE.replace("|", "/") in text and "a plan adds the task" in text and "rejected by agent-2" in text,
           "the human's message holds the note and says a plan adds the task: " + text)
    return "reject recorded, the human told"


def a_second_verdict_after_the_merge_is_refused(r):
    f, _, tip, merged, _ = board(r, "ram-second")
    start = claims_tip(r, f)
    out = review(r, f, "agent-2", "--sha", tip, "--verdict", "approve")
    expect(out.returncode == 0, "the first verdict: " + out.stdout + out.stderr)
    first = "approve by agent-2 at %s (1000300)" % tip[:7]
    held, rec = claims_tip(r, f), record(f, ID)
    rows = [("another reviewer's approve", "agent-3", ("--sha", tip, "--verdict", "approve")),
            ("another reviewer's reject", "agent-3", ("--sha", merged, "--verdict", "reject", "--cause", "other", "--note", NOTE)),
            ("the same reviewer again", "agent-2", ("--sha", tip, "--verdict", "approve")),
            ("the same reviewer's reject", "agent-2", ("--sha", tip, "--verdict", "reject", "--cause", "other", "--note", NOTE)),
            ("a --start", "agent-3", ("--start",))]
    for label, who, args in rows:
        refused(review(r, f, who, *args, now="1000400"), "CONFLICT: %s was already reviewed after the merge: %s." % (ID, first), label)
        expect(claims_tip(r, f) == held and record(f, ID) == rec, "%s: nothing recorded" % label)
    # Two reviewers at once, on the commit before the first verdict (the test's own bare remote is set back each round).
    runs = 2 if os.name == "nt" else 10
    winners = set()
    for n in range(runs):
        r.g(f.remote, "update-ref", "refs/heads/claims", start)
        msgs, evs = len(messages(f)), len(events(f))
        barrier = threading.Barrier(2)

        def one(who, verdict):
            barrier.wait(timeout=30)
            extra = ("--cause", "other", "--note", NOTE) if verdict == "reject" else ()
            return who, verdict, review(r, f, who, "--sha", tip, "--verdict", verdict, *extra, now=str(1000500 + n))
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            got = list(pool.map(lambda a: one(*a), [("agent-2", "approve"), ("agent-3", "reject")]))
        ok = [(who, verdict) for who, verdict, out in got if out.returncode == 0]
        expect(len(ok) == 1, "round %d: exactly one verdict: %r" % (n, [(w, v, o.returncode, (o.stdout + o.stderr)[-300:]) for w, v, o in got]))
        who, verdict = ok[0]
        loser = next(out for w, _, out in got if w != who)
        refusal_line = refusal(loser.stdout + loser.stderr)
        expect(refusal_line.startswith("CONFLICT: %s was already reviewed after the merge: %s by %s" % (ID, verdict, who)),
               "round %d: the other is refused naming the first: %s" % (n, (loser.stdout + loser.stderr)[-400:]))
        lines = [line for line in record(f, ID).splitlines() if line.startswith("Reviewed-After-Merge")]
        expect(len(lines) == 1 and lines[0].startswith("Reviewed-After-Merge: %s by %s at %s" % (verdict, who, tip[:7])),
               "round %d: one consistent record: %r" % (n, lines))
        expect(len(messages(f)) == msgs + 1 and len(events(f)) == evs + 1, "round %d: one message and one event" % n)
        winners.add(who)
    return "%d refusals; %d rounds of two at once, one verdict each (winners %s)" % (len(rows), runs, ", ".join(sorted(winners)))


def a_reviewed_task_is_not_reviewed_again(r):
    f, _, tip, merged, _ = board(r, "ram-reviewed", pre="approve")
    held, rec, rv = claims_tip(r, f), record(f, ID), f.show("reviews/%s.md" % ID)
    first = "CONFLICT: %s is INTEGRATED and its record does not say Unreviewed: yes (Reviewer: agent-2): " % ID
    rows = [("--start", ("--start",)), ("a reject", ("--sha", tip, "--verdict", "reject", "--cause", "other", "--note", NOTE)),
            ("an approve", ("--sha", tip, "--verdict", "approve")), ("an approve of the merge commit", ("--sha", merged, "--verdict", "approve"))]
    for label, args in rows:
        line = refused(review(r, f, "agent-3", *args), first, label)
        expect("uak followup %s --title" % ID in line, "%s: the next step for more work: %s" % (label, line))
        expect(claims_tip(r, f) == held and record(f, ID) == rec and f.show("reviews/%s.md" % ID) == rv, "%s: nothing recorded" % label)
    return "%d refused, record and reviews/%s.md unchanged" % (len(rows), ID)


TESTS = [an_unreviewed_merge_can_be_reviewed_after, the_author_cannot_review_after_the_merge, an_approve_after_the_merge_is_recorded,
         a_reject_after_the_merge_opens_a_followup, a_reject_without_claims_plans_tells_the_human,
         a_second_verdict_after_the_merge_is_refused, a_reviewed_task_is_not_reviewed_again]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="uak-review-after-merge-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))

        def one(test):
            started = time.monotonic()
            try:
                return test.__name__, True, "%s, %.2fs" % (test(runner), time.monotonic() - started)
            except Exception as exc:  # noqa: BLE001
                return test.__name__, False, str(exc)[:6000]
        selected = [t for t in TESTS if not args.case or t.__name__ in args.case]
        with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
            results = list(pool.map(one, selected))
    for name, ok, info in results:
        print(("PASS " if ok else "FAIL ") + name + " (" + info + ")")
    passed = sum(1 for _, ok, _ in results if ok)
    print("REVIEW_AFTER_MERGE_RESULT %s passed=%d failed=%d" % ("PASS" if passed == len(results) else "FAIL", passed, len(results) - passed))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
