#!/usr/bin/env python3
"""UAK-452: a task nobody is finishing is offered to a free agent first, and the human hears of it once.
The tick wrote a REQUIRES_RECOVERY receipt for an expired CLAIMED lease and nothing else, skipped every REVIEW claim, and
`next` said "LEASE EXPIRED" only to the agent on that task. Two P0 tasks of the largest project sat 10 h and 14 h unmerged.
After, a task is abandoned when (a) its lease expired, or (b) it is REVIEW, its last verdict is a reject on its tip and its
owner wrote `away` or was not seen for Stall-Seconds:
  - an_expired_lease_is_offered_first: the tick sends ONE `info` message to `human` for an expired P0 claim, none for a P2;
    `next` of another agent names both before the new work (`TAKE OVER ID (P0, lease expired 40 min ago) · ...`);
  - the_human_hears_once: later ticks send nothing more for the same task and cause;
  - a_rejected_task_whose_owner_left_counts: a REVIEW task with a reject whose owner wrote `away` (or was not seen for
    Stall-Seconds) gives the message and a TAKE OVER line naming the human's `handover`; one whose owner is still seen gives neither;
  - an_approved_task_is_not_abandoned: a REVIEW task with an approval whose owner is away and unseen gives neither;
  - a_stale_reject_is_not_abandoned: a reject of an older commit (the owner handed in again) is neither a message nor a line;
  - claims_diff_leaves_out_only_what_the_task_writes: the old/new engine comparison skips those records and nothing else;
  - nothing_is_released_by_the_tick: every claim is still there with its owner, and `next` lists at most three lines.
One fixture, one timeline (real Git, a local bare remote); each case reads what the timeline recorded."""
import argparse
import re
import tempfile
import time
from pathlib import Path

from test_hack import Runner, expect, resolve_binary
from test_review_after_offer import hand_in, messages, uak

PATHS = {"HACK-00%d" % n: "src/n%d.txt" % n for n in range(1, 8)}


def human_info(f):
    return [(task, text) for to, kind, task, text in messages(f) if to == "human" and kind == "info"]


def take_over(text):
    return [line for line in text.splitlines() if line.startswith("TAKE OVER ")]


def build(r):
    """agent-1 HACK-001 (lease ends 1001800, never renewed), agent-4 HACK-004 (P2, the same), agent-2 HACK-002 and agent-3
    HACK-003 handed in and rejected by agent-6, agent-5 HACK-005 handed in and approved by agent-6, agent-8 HACK-007 handed in, rejected, then handed in again; HACK-006 is free; agent-7 asks and ticks (agent-6 is a registered reviewer: it is never offered coding work)."""
    f = r.fixture("abandoned", paths=PATHS, count=8)
    text = (f.seed / ".uak/TASKS.md").read_text(encoding="utf-8")
    head, tail = text.split("## HACK-004", 1)
    (f.seed / ".uak/TASKS.md").write_text(head + "## HACK-004" + tail.replace("**Priority:** P0", "**Priority:** P2", 1), encoding="utf-8")
    r.g(f.seed, "add", ".uak/TASKS.md")
    r.g(f.seed, "commit", "-m", "HACK-004 is P2")
    r.g(f.seed, "push", "origin", "main")
    ctx = {"f": f}
    for index in range(5):
        f.claim(index, "HACK-00%d" % (index + 1), now=1000000)
    f.claim(7, "HACK-007", now=1000000)
    tips = {}
    for index, number in ((1, 2), (2, 3), (4, 5)):
        tips[number] = hand_in(r, f, index, "HACK-00%d" % number, "src/n%d.txt" % number, 1000010 + number)
    out = r.run([r.bash, ".uak/bin/uak", "register-reviewer", "agent-6"], cwd=f.clones[0],
                env={"UAK_AGENT": "", "UAK_HUMAN": "boss", "UAK_NOW": "1000015", "UAK_REMOTE": "origin"}, allowed=None)
    expect(out.returncode == 0, "register-reviewer: " + out.stdout + out.stderr)
    tips[7] = hand_in(r, f, 7, "HACK-007", "src/n7.txt", 1000018)
    for number, verdict in ((2, "reject"), (3, "reject"), (5, "approve"), (7, "reject")):
        out = uak(r, f, "agent-6", 1000020 + number, "review", "HACK-00%d" % number, "--sha", tips[number], "--verdict", verdict)
        expect(out.returncode == 0, "agent-6 %s HACK-00%d: %s" % (verdict, number, out.stdout + out.stderr))
    # agent-8 pushes a fix and hands in again: the reject covers an older commit, the task waits for a new review.
    again = hand_in(r, f, 7, "HACK-007", "src/n7b.txt", 1000040)
    expect(again != tips[7], "the second hand-in is a new commit")
    ctx["lease"] = int(re.search(r"^Lease-Until: (\d+)", f.show("claims/HACK-001.md"), re.M).group(1))
    # 1: nobody left, nobody expired: nothing. 2: agent-3 closes its session; the tick tells the humans of HACK-003 only.
    f.hack(6, "tick", now=1000100)
    ctx["quiet"] = human_info(f)
    expect(f.hack(2, "away", now=1000200, allowed=None).returncode == 0, "agent-3 away")
    f.hack(6, "tick", now=1000300)
    ctx["away"] = human_info(f)
    ctx["away_next"] = f.hack(6, "next", now=1000300, allowed=None).stdout
    f.hack(6, "tick", now=1000400)
    ctx["away_again"] = human_info(f)
    # 3: 40 min after the leases ended: HACK-001 (P0) and HACK-004 (P2) are abandoned; HACK-002's owner was seen 70 min ago.
    late = ctx["lease"] + 2400
    f.hack(6, "tick", now=late)
    ctx["lease_msgs"] = human_info(f)
    ctx["lease_next"] = f.hack(6, "next", now=late, allowed=None).stdout
    f.hack(6, "tick", now=late + 60)
    f.hack(1, "tick", now=late + 120)
    ctx["lease_again"] = human_info(f)
    # 4: past Stall-Seconds (5400 s) from the last time agent-2 and agent-5 were seen: HACK-002 counts, HACK-005 (approved) does not.
    stale = 1000020 + 5400 + 3000
    f.hack(6, "tick", now=stale)
    ctx["stale"] = human_info(f)
    ctx["stale_next"] = f.hack(6, "next", now=stale, allowed=None).stdout
    ctx["stale_reject_next"] = ctx["stale_next"]
    ctx["claims"] = sorted(f.files("claims/"))
    ctx["owners"] = {n: re.search(r"^Owner: (.+)$", f.show("claims/HACK-00%d.md" % n), re.M).group(1) for n in range(1, 6)}
    return ctx


def an_expired_lease_is_offered_first(r, ctx):
    quiet = ctx["quiet"]
    expect(quiet == [], "no lease expired and the rejected owner was seen: no message to the human: %r" % quiet)
    new = [m for m in ctx["lease_msgs"] if m not in ctx["away"]]
    expect(len(new) == 1 and new[0][0] == "HACK-001" and "(P0)" in new[0][1] and "lease expired 40 min ago" in new[0][1]
           and "agent-1" in new[0][1] and "release HACK-001 --expired --read-summary TOKEN" in new[0][1],
           "one message for the expired P0 claim, none for the P2 one: %r" % new)
    expect(not any(task == "HACK-004" for task, _ in ctx["stale"]), "a P2 task never reaches the human")
    out = ctx["lease_next"]
    lines = take_over(out)
    expect(lines[0] == "TAKE OVER HACK-001 (P0, lease expired 40 min ago) · read status --task HACK-001 --summary, then release "
           "HACK-001 --expired --read-summary TOKEN", "the expired P0 comes first: %r" % lines)
    expect(any(line.startswith("TAKE OVER HACK-004 (P2, lease expired 40 min ago)") for line in lines), "a P2 gives the line: %r" % lines)
    expect("TAKE OVER HACK-001" in out and "HACK-006 | AVAILABLE" in out and out.index("TAKE OVER HACK-001") < out.index("HACK-006 | AVAILABLE"), "before the new work:\n" + out)
    return "1 message, %d lines" % len(lines)


def the_human_hears_once(r, ctx):
    expect(ctx["lease_again"] == ctx["lease_msgs"], "two more ticks, no new message: %r" % ctx["lease_again"])
    expect(ctx["away_again"] == ctx["away"], "a second tick after `away`: no new message")
    tasks = [task for task, _ in ctx["stale"]]
    expect(sorted(tasks) == ["HACK-001", "HACK-002", "HACK-003"] and len(tasks) == 3, "one message per task and cause: %r" % tasks)
    return "3 messages for 3 tasks"


def a_rejected_task_whose_owner_left_counts(r, ctx):
    expect([task for task, _ in ctx["away"]] == ["HACK-003"], "rejected, owner away: the message; HACK-002's owner still seen: none: %r" % ctx["away"])
    text = ctx["away"][0][1]
    expect("owner agent-3 wrote away" in text and "UAK_HUMAN=NAME bash .uak/bin/uak handover HACK-003 --to AGENT" in text, text)
    lines = take_over(ctx["away_next"])
    expect(len(lines) == 1 and lines[0].startswith("TAKE OVER HACK-003 (P0, owner agent-3 wrote away, rejected: ") and
           lines[0].endswith("a human runs: UAK_HUMAN=NAME bash .uak/bin/uak handover HACK-003 --to agent-7"), "the line: %r" % lines)
    new = [m for m in ctx["stale"] if m not in ctx["lease_msgs"]]
    expect(len(new) == 1 and new[0][0] == "HACK-002" and "owner agent-2 not seen for " in new[0][1], "not seen for Stall-Seconds: %r" % new)
    return "away and unseen"


def an_approved_task_is_not_abandoned(r, ctx):
    expect(not any(task == "HACK-005" for task, _ in ctx["stale"]), "approved, owner unseen for 2 h: no message")
    expect("HACK-005" not in "".join(take_over(ctx["stale_next"])), "approved: no line")
    return "no message, no line"


def nothing_is_released_by_the_tick(r, ctx):
    expect(len(ctx["claims"]) == 6, "six claims still there: %r" % ctx["claims"])
    expect(ctx["owners"] == {n: "agent-%d" % n for n in range(1, 6)}, "owners unchanged: %r" % ctx["owners"])
    lines = take_over(ctx["stale_next"])
    expect(len(lines) == 3 and lines[2].endswith("and 1 more abandoned"), "at most three lines, the rest counted: %r" % lines)
    return "5 claims kept"


def a_stale_reject_is_not_abandoned(r, ctx):
    expect(not any(task == "HACK-007" for task, _ in ctx["stale"]), "its reject covers an older commit: no message")
    expect("HACK-007" not in "".join(take_over(ctx["stale_next"])), "no line")
    return "no message, no line"


def claims_diff_leaves_out_only_what_the_task_writes(r, ctx):
    """scripts/claims_diff.py compares the old and the new engine; UAK-452 narrowed it to exactly what the tick records."""
    import importlib.util
    script = Path(__file__).resolve().parents[3] / "scripts" / "claims_diff.py"
    if not script.is_file():
        return "no kit source repository here"
    spec = importlib.util.spec_from_file_location("claims_diff", str(script))
    diff = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(diff)
    base = Path("/nonexistent-base")
    dec = "- 5 | deadline abandoned/HACK-001.lease/1001800 | ABANDONED | HACK-001 abandoned: lease expired 40 min ago; Claim kept, nothing released.\n"
    msg = "- 3 | 1004200 | scheduler | human | info | HACK-001 | HACK-001 (P0) is abandoned: lease expired 40 min ago; owner agent-1; x\n"
    keep = "- 4 | 1004200 | scheduler | human | info | HACK-001 | HACK-001 (P2) is abandoned: lease expired 40 min ago\n"
    other = "- 5 | deadline lease/HACK-001/1001800 | REQUIRES_RECOVERY | x\n"
    expect(diff.normalize("a\n" + dec + msg + "b\n", base) == "a\nb\n", "both lines the task writes are left out")
    expect(diff.normalize(keep, base) == keep and diff.normalize(other, base) == other, "a P2 message and another deadline line stay")
    expect(diff.normalize(msg.replace("scheduler", "agent-2"), base) != "", "a message from an agent stays")
    def steps(tree):
        return [("step", 0, "", tree)]
    clean = {"DECISIONS.md": "x\n"}
    receipt = "deadlines/abandoned-HACK-001.lease-1001800.md"
    expect(diff.compare(steps(clean), steps(dict(clean, **{receipt: "y"}))) == [], "the receipt of an abandoned task is left out")
    for extra in ("deadlines/abandoned-HACK-001.other-1.md", "deadlines/lease-HACK-001-1001800.md", "deadlines/abandoned-HACK-001.lease-1001800.md.bak", "notes.md"):
        expect(diff.compare(steps(clean), steps(dict(clean, **{extra: "y"}))), "another extra file still differs: " + extra)
    expect(diff.compare(steps(clean), steps({"DECISIONS.md": "x\n" + diff.normalize(keep, base)})), "another extra line still differs")
    return "2 shapes left out, 4 files and 1 line still differ"


TESTS = [an_expired_lease_is_offered_first, the_human_hears_once, a_rejected_task_whose_owner_left_counts,
         an_approved_task_is_not_abandoned, nothing_is_released_by_the_tick, a_stale_reject_is_not_abandoned,
         claims_diff_leaves_out_only_what_the_task_writes]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    args = parser.parse_args()
    results = []
    with tempfile.TemporaryDirectory(prefix="uak-abandoned-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        started = time.monotonic()
        try:
            ctx = build(runner)
            print("fixture built (%.2fs)" % (time.monotonic() - started))
        except Exception as exc:  # noqa: BLE001
            ctx = None
            print("FAIL fixture: " + str(exc)[:6000])
        for test in TESTS:
            started = time.monotonic()
            if ctx is None:
                results.append((test.__name__, False, "the fixture failed"))
                continue
            try:
                results.append((test.__name__, True, "%s, %.2fs" % (test(runner, ctx), time.monotonic() - started)))
            except Exception as exc:  # noqa: BLE001
                results.append((test.__name__, False, str(exc)[:6000]))
            print(("PASS " if results[-1][1] else "FAIL ") + results[-1][0] + " (" + results[-1][2] + ")", flush=True)
    passed = sum(1 for _, ok, _ in results if ok)
    print("ABANDONED_TASK_RESULT %s passed=%d failed=%d" % ("PASS" if passed == len(results) else "FAIL", passed, len(results) - passed))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
