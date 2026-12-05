#!/usr/bin/env python3
"""UAK-289: reviewers are offered the work merged without a review, and anyone may ask one by name. After UAK-288 a reviewer
can review an INTEGRATED task whose record says `Unreviewed: yes`, but nobody was told it waits: `coord_review_candidate`
read only claims in REVIEW, `integrate` sent no offer, and `uak msg NAME --kind review` asked the author as readily as anyone.
After:
  - an_unreviewed_record_offers_one_reviewer: `integrate` that records `Unreviewed: yes` sends ONE `review` message to one
    reviewer `msg_pick_reviewer` chooses (never the record's Owner, nor the agent that records it), naming the SHA and the
    command that starts the review after the merge; none when only those two could take it; a repeated integrate sends none;
  - next_offers_a_review_after_the_merge: a registered reviewer with nothing in REVIEW to review is offered the OLDEST such
    task (by the record's Updated, not by ID): `Review after the merge: ID (merged without a review at SHA): /uak-review ID`;
  - a_reviewers_wait_still_waits: `uak wait --for message` of a registered reviewer (the candidate's caller with no
    state_load before it) still waits and times out: a review after the merge does not wake it, and it does not fail;
  - an_ask_to_the_author_is_refused: `uak msg NAME --kind review --task ID` about such a task is refused when NAME is the
    record's Owner or the sender itself, saying the reviewer must be another identity than the author; other asks, other
    kinds and a review ask about a task in REVIEW are sent as today;
  - an_ask_by_name_is_offered_first: the task last offered to this agent by name comes before the oldest;
  - a_review_in_review_comes_first: a review of work in REVIEW is offered first (to a registered reviewer and in the
    "Meanwhile" line); with none, the Meanwhile line offers the review after the merge, never of the agent's own task;
  - next_reads_no_record_twice: the candidate reads state_load's variables: `next` with 200 INTEGRATED tasks merged without
    a review starts at most two processes more than with the same 200 reviewed (no process per task).
One fixture for every case (real Git, a local bare remote), the cases in order: each starts where the one before left it."""
import argparse
import os
import re
import tempfile
import time
from pathlib import Path

from test_hack import Runner, expect, resolve_binary
from test_integrate_outside import commit_file, record, seed, seed_pull
from test_integrate_outside_truth import REASON, as_human, fields, refusal
from test_v592 import bash_major, processes

WINDOWS = os.name == "nt"
AUTHOR = "the reviewer must be another identity than the author"


def env(who, now):
    return {"UAK_AGENT": who, "UAK_REMOTE": "origin", "UAK_HUMAN": "", "UAK_NOW": str(now), "UAK_DEDUPE": "off"}


def uak(r, f, who, now, *args):
    """WHO's `uak ARGS` from its own main checkout (agent-N: clone N-1)."""
    return r.run([r.bash, ".uak/bin/uak", *args], cwd=f.clones[int(who.rsplit("-", 1)[1]) - 1], env=env(who, now), allowed=None)


def messages(f):
    """The message log on claims as (to, kind, task, text)."""
    out = []
    for line in f.show("inbox/log.md").splitlines():
        if re.match(r"^- [0-9]+ \| ", line):
            cols = line.split(" | ", 6)
            out.append((cols[3], cols[4], cols[5], cols[6]))
    return out


def claims_tip(r, f):
    return r.g(f.remote, "rev-parse", "claims").stdout.strip()


def offer_line(task, tip):
    return "Review after the merge: %s (merged without a review at %s): /uak-review %s" % (task, tip[:7], task)


def offers(text):
    return [line for line in text.splitlines() if line.startswith("Review after the merge: ")]


def next_of(r, f, who, now):
    out = uak(r, f, who, now, "next")
    expect(out.returncode == 0, "uak next of %s: %s" % (who, out.stdout + out.stderr))
    return out.stdout


def hand_in(r, f, index, task, rel, now):
    """agent-(INDEX+1) commits REL on its claimed TASK, pushes and hands it in (REVIEW)."""
    w = f.worktrees[index]
    commit_file(r, w, rel, "the work of %s\n" % task, task + ": the work")
    r.g(w, "push", "-q", "origin", f.branches[index])
    f.hack(index, "done", task, "--pr", "https://example.invalid/pull/%s" % task[-1], "--evidence", "x", "--no-red", "fixture", now=now)
    return r.g(w, "rev-parse", "HEAD").stdout.strip()


def build(r):
    """HACK-001 by agent-1 handed in, approved by agent-3 at that commit, then given one more commit (the tip) that nobody
    reviewed; merged on main as a merge commit and recorded by agent-3 at 1000100 (sprint: an older approval, so no human;
    `Unreviewed: yes`, `Recorded-By: agent-3`). HACK-002, never claimed, built on feat/hack-002, merged before and recorded
    by agent-3 at 1000090 (so it is the OLDER one, with the larger ID). agent-1, agent-2 and agent-3 are registered
    reviewers; agent-3 holds HACK-003; agent-2 has done nothing yet (never seen, so the pick never chooses it)."""
    f = r.fixture("rao", count=3)
    ctx = {"f": f}
    f.claim(0, "HACK-001")
    older = hand_in(r, f, 0, "HACK-001", "src/one.txt", 1000010)
    out = r.run([r.bash, ".uak/bin/uak", "register-reviewer", "agent-1", "agent-2", "agent-3"], cwd=f.clones[0],
                env={"UAK_AGENT": "", "UAK_HUMAN": "boss", "UAK_NOW": "1000011", "UAK_REMOTE": "origin"}, allowed=None)
    expect(out.returncode == 0, "register-reviewer: " + out.stdout + out.stderr)
    f.claim(2, "HACK-003", now=1000012)
    out = uak(r, f, "agent-3", 1000020, "review", "HACK-001", "--sha", older, "--verdict", "approve")
    expect(out.returncode == 0, "agent-3 approves the handed-in commit: " + out.stdout + out.stderr)
    commit_file(r, f.worktrees[0], "src/one.txt", "the work, and more\n", "HACK-001: after the approval")
    r.g(f.worktrees[0], "push", "-q", "origin", f.branches[0])
    ctx["tip1"], ctx["older1"] = r.g(f.worktrees[0], "rev-parse", "HEAD").stdout.strip(), older
    seed_pull(r, f)
    seed(r, f, "checkout", "-q", "-b", "feat/hack-002")
    commit_file(r, f.seed, "src/two.txt", "built outside the claim\n", "HACK-002: built outside the claim")
    ctx["tip2"] = r.g(f.seed, "rev-parse", "HEAD").stdout.strip()
    seed(r, f, "push", "-q", "origin", "feat/hack-002")
    seed(r, f, "checkout", "-q", "main")
    seed(r, f, "merge", "-q", "--no-ff", "-m", "Merge PR 2", "feat/hack-002")
    seed(r, f, "merge", "-q", "--no-ff", "-m", "Merge PR 1", "origin/" + f.branches[0])
    seed(r, f, "push", "-q", "origin", "main")
    ctx["log0"] = len(messages(f))
    out = f.hack(2, "integrate", "HACK-002", now=1000090, allowed=None)
    expect(out.returncode == 0, "integrate of HACK-002 (never claimed) by agent-3: " + out.stdout + out.stderr)
    ctx["out2"], ctx["log2"] = out, len(messages(f))
    out = f.hack(2, "integrate", "HACK-001", now=1000100, allowed=None)
    expect(out.returncode == 0, "agent-3 records HACK-001 over its approval of an older commit: " + out.stdout + out.stderr)
    for task, owner in (("HACK-001", "agent-1"), ("HACK-002", "agent-3")):
        rec = fields(record(f, task))
        expect(rec.get("State") == "INTEGRATED" and rec.get("Unreviewed") == "yes" and rec.get("Owner") == owner and
               rec.get("Recorded-By") == "agent-3" and "Reviewer" not in rec, "%s is recorded merged without a review: %r" % (task, rec))
    expect(fields(record(f, "HACK-001")).get("Approval") == "agent-3@" + older[:7] and
           fields(record(f, "HACK-001")).get("Task-Tip") == ctx["tip1"], "HACK-001: the older approval: %r" % record(f, "HACK-001"))
    return ctx


def an_unreviewed_record_offers_one_reviewer(r, ctx):
    f = ctx["f"]
    log = messages(f)
    two, one = log[ctx["log0"]:ctx["log2"]], log[ctx["log2"]:]
    # HACK-002: its Owner (agent-3, who recorded it) is never chosen; agent-2 was never seen: agent-1.
    expect(len(two) == 1 and two[0][:3] == ("agent:agent-1", "review", "HACK-002"), "HACK-002: one review offer to one reviewer, not its owner agent-3: %r" % two)
    task, text = two[0][2], two[0][3]
    expect("The work of HACK-002 was merged without a review at %s" % ctx["tip2"][:7] in text and "recorded by agent-3" in text,
           "the offer says what was merged without a review, at which SHA, by whom: " + text)
    expect("bash .uak/bin/uak review HACK-002 --start" in text and "/uak-review HACK-002" in text,
           "the offer names the command that starts the review after the merge: " + text)
    # HACK-001: its Owner agent-1 is online and idle, the pick's first choice if it were not the author; agent-3 recorded
    # it (and approved an older commit), so it does not offer it to itself; agent-2 was never seen: nobody, so no offer.
    expect(one == [], "HACK-001: no offer to its owner agent-1 nor to agent-3 who records it: %r" % one)
    held = claims_tip(r, f)
    again = [as_human(r, f, "--reason", REASON), f.hack(2, "integrate", "HACK-002", now=1000095, allowed=None)]
    if WINDOWS:  # a bash start costs about five times Linux's there
        print("NOTE an_unreviewed_record_offers_one_reviewer: the repeated integrate by agent-2 is not run on Windows (one slow call; two other repeats run)")
    else:
        again.append(f.hack(1, "integrate", "HACK-001", now=1000096, allowed=None))
    for out in again:
        expect(out.returncode == 0 and "already INTEGRATED" in out.stdout, "a repeated integrate: " + out.stdout + out.stderr)
    expect(claims_tip(r, f) == held and len(messages(f)) == len(log), "a repeated integrate sends no second offer")
    return "one offer for HACK-002 (agent-1); none for HACK-001 (only its owner and its recorder could take it); %d repeated integrates sent none" % len(again)


def next_offers_a_review_after_the_merge(r, ctx):
    f = ctx["f"]
    text = next_of(r, f, "agent-2", 1000120)
    expect(offers(text) == [offer_line("HACK-002", ctx["tip2"])],
           "a registered reviewer with nothing in REVIEW is offered the OLDEST (HACK-002, recorded at 1000090): " + text)
    expect("Coding work comes after" in text and "| AVAILABLE |" not in text, "the review comes before coding work: " + text)
    return "agent-2 offered HACK-002, the oldest"


def a_reviewers_wait_still_waits(r, ctx):
    """`uak wait --for message` of a registered reviewer calls the candidate outside `next`, before any state_load (CI run
    47512239518: "UAK_S_tasks: unbound variable", the wait ended at once). With the reviews after the merge waiting and
    nothing in REVIEW, it waits as before and times out: only a task entering REVIEW or a new message wakes it."""
    f = ctx["f"]
    e = env("agent-2", 1000125)
    e["UAK_WAIT_EVERY"] = "1"
    started = time.monotonic()
    out = r.run([r.bash, ".uak/bin/uak", "wait", "--for", "message", "--timeout", "3"], cwd=f.clones[1], env=e, allowed=None)
    took = time.monotonic() - started
    expect(out.returncode == 4 and "WAIT_TIMEOUT" in out.stdout and "unbound" not in out.stderr and took >= 2,
           "the wait of registered reviewer agent-2 waits its 3 s (a deadline in whole seconds: 2 s at least) and times out (rc %d after %.1fs): %s" % (out.returncode, took, (out.stdout + out.stderr)[-600:]))
    return "waited %.1fs, WAIT_TIMEOUT" % took


def an_ask_to_the_author_is_refused(r, ctx):
    f = ctx["f"]
    held, n = claims_tip(r, f), len(messages(f))
    rows = [("the author of HACK-001", "agent-2", "agent-1", "HACK-001"), ("the sender itself", "agent-2", "agent-2", "HACK-001"),
            ("the author asks itself", "agent-3", "agent-3", "HACK-002")]
    if WINDOWS:  # each row is a bash start, about five times Linux's there: the two kinds of refusal are enough
        print("NOTE an_ask_to_the_author_is_refused: the rows 'the author in a list' and 'agent:NAME' are not run on Windows (two slow calls; the author and the sender rows run)")
    else:
        rows += [("the author in a list", "agent-2", "agent-3,agent-1", "HACK-001"), ("agent:NAME", "agent-2", "agent:agent-3", "HACK-002")]
    for label, sender, to, task in rows:
        out = uak(r, f, sender, 1000150, "msg", to, "--kind", "review", "--task", task, "please review it after the merge")
        line = refusal(out.stdout + out.stderr)
        expect(out.returncode == 3 and AUTHOR in line and task in line, "%s: refused, saying %r: %s" % (label, AUTHOR, (out.stdout + out.stderr)[-600:]))
    expect(claims_tip(r, f) == held and len(messages(f)) == n, "a refused ask sends nothing")
    sent = [("agent-1", "agent-2", "info", "HACK-001", "agent:agent-2"),   # another kind: as today
            ("agent-1", "agent-2", "review", "HACK-001", "agent:agent-2")]  # the author asks another: allowed (asking is not reviewing)
    for sender, to, kind, task, target in sent:
        out = uak(r, f, sender, 1000160, "msg", to, "--kind", kind, "--task", task, "src/one.txt: please read it")
        expect(out.returncode == 0 and "OK msg #" in out.stdout, "%s %s to %s: sent: %s" % (sender, kind, to, out.stdout + out.stderr))
        expect(messages(f)[-1][:3] == (target, kind, task), "%s %s: the line: %r" % (sender, kind, messages(f)[-1]))
    return "%d asks refused, %d sent" % (len(rows), len(sent))


def an_ask_by_name_is_offered_first(r, ctx):
    f = ctx["f"]
    text = next_of(r, f, "agent-2", 1000170)
    expect(offers(text) == [offer_line("HACK-001", ctx["tip1"])],
           "agent-1 asked agent-2 by name for HACK-001: it comes before the oldest (HACK-002): " + text)
    ctx["named"] = claims_tip(r, f)
    return "HACK-001, asked by name, before HACK-002"


def a_review_in_review_comes_first(r, ctx):
    f = ctx["f"]
    tip3 = hand_in(r, f, 2, "HACK-003", "src/three.txt", 1000300)
    text = next_of(r, f, "agent-2", 1000310)
    expect("Review first (registered reviewer): https://example.invalid/pull/3 of HACK-003" in text and not offers(text),
           "HACK-003 in REVIEW comes before the reviews after the merge (HACK-001 by name, HACK-002 the oldest): " + text)
    # agent-3 waits on its own review: nothing else in REVIEW, so the Meanwhile line offers the review after the merge,
    # HACK-001: never HACK-002, its own (the older one), and HACK-001 was last offered to agent-2, not to agent-3.
    text = next_of(r, f, "agent-3", 1000320)
    expect(offers(text) == [offer_line("HACK-001", ctx["tip1"])] and "Meanwhile" not in text,
           "agent-3 in REVIEW, nothing else in REVIEW: offered HACK-001 after the merge, not its own HACK-002: " + text)
    # A review ask about a task in REVIEW is sent as today, even to its owner.
    out = uak(r, f, "agent-2", 1000330, "msg", "agent-3", "--kind", "review", "--task", "HACK-003", "SHA %s: read it" % tip3[:7])
    expect(out.returncode == 0 and messages(f)[-1][:3] == ("agent:agent-3", "review", "HACK-003"), "a review ask about HACK-003 in REVIEW: " + out.stdout + out.stderr)
    done = "agent-2 offered HACK-003 first; agent-3's Meanwhile offers HACK-001"
    if WINDOWS:  # a claim, a commit, a push and a hand-in more: the Meanwhile line's REVIEW-first row runs on Linux and macOS
        print("NOTE a_review_in_review_comes_first: the Meanwhile row with a task in REVIEW is not run on Windows (four slow calls; Linux and macOS run it)")
        return done
    f.claim(0, "HACK-004", now=1000340)
    hand_in(r, f, 0, "HACK-004", "src/four.txt", 1000350)
    text = next_of(r, f, "agent-3", 1000360)
    expect("Meanwhile (yours waits on its review): review https://example.invalid/pull/4 of HACK-004: /uak-review HACK-004" in text
           and not offers(text), "agent-3's Meanwhile line: HACK-004 in REVIEW first: " + text)
    return done + "; then HACK-004 in REVIEW first"


def many_tip(i):
    return "%040x" % (0xabc0000 + i)


def many(r, f, base, reviewed):
    """Claims = BASE plus 200 INTEGRATED records (HACK-101..300, owner agent-9, all older than HACK-002), put on the remote's
    claims branch directly (a scratch clone, then update-ref, as test_review_after_merge does). REVIEWED: half with a
    Reviewer, half merged without a review and reviewed after it (UAK-288); else all merged without a review. The log
    gains a review ask of HACK-001 to agent-3, so nothing is asked of agent-2 by name any more: it is offered the oldest;
    agent-7 holds a live review lock on HACK-101."""
    work = f.base / ("many-%s" % reviewed)
    if not work.exists():
        r.g(f.base, "clone", "-q", f.remote, work)
        r.g(work, "config", "user.name", "Fixture")
        r.g(work, "config", "user.email", "fixture@example.invalid")
    r.g(work, "fetch", "-q", "origin", "+refs/heads/claims:refs/remotes/origin/claims")
    r.g(work, "checkout", "-q", "-f", "--detach", base)
    tasks = work / "tasks"
    for i in range(101, 301):
        task = "HACK-%03d" % i
        tip = many_tip(i)
        body = ["# " + task, "ID: " + task, "State: INTEGRATED", "Owner: agent-9", "Branch: feat/" + task.lower(),
                "Worklog: -", "Updated: %d" % (999000 + i), "Merge-Commit: " + tip, "Task-Tip: " + tip]
        if reviewed and i % 2:
            body += ["Reviewer: agent-8"]
        else:
            body += ["Integrated-Outside: yes", "Approval: none", "Recorded-By: boss", "Unreviewed: yes"]
            body += ["Reviewed-After-Merge: approve by agent-8 at %s (999999)" % tip[:7]] if reviewed else []
        (tasks / (task + ".md")).write_text("\n".join(body) + "\n", encoding="utf-8")
    # Another reviewer's live lock on the oldest (UAK-288's --start): it is not offered while that review runs.
    (work / "reviews").mkdir(exist_ok=True)
    (work / "reviews" / "HACK-101.reviewing").write_text("Reviewer: agent-7\nSHA: %s\nStarted: 1000300\nUntil: 2000000\n" % many_tip(101), encoding="utf-8")
    log = work / "inbox" / "log.md"
    text = log.read_bytes().decode("utf-8")
    n = len(re.findall(r"(?m)^- [0-9]+ \| ", text)) + 1
    log.write_bytes((text + "- %d | 1000390 | agent-1 | agent:agent-3 | review | HACK-001 | please review it after the merge\n" % n).encode("utf-8"))
    r.g(work, "add", "tasks", "inbox", "reviews")
    r.g(work, "commit", "-q", "-m", "200 INTEGRATED records")
    sha = r.g(work, "rev-parse", "HEAD").stdout.strip()
    r.g(work, "push", "-q", "origin", "%s:refs/heads/many-%s" % (sha, reviewed))
    return sha


def next_reads_no_record_twice(r, ctx):
    f = ctx["f"]
    if bash_major(r) < 4:
        return "not counted on bash %d (no $BASHPID to tell processes apart; Linux and Windows count them)" % bash_major(r)
    counts, texts = {}, {}
    for reviewed in (True, False):
        r.g(f.remote, "update-ref", "refs/heads/claims", many(r, f, ctx["named"], reviewed))
        n, out = processes(r, f.clones[1], [".uak/bin/uak", "next"], "", env("agent-2", 1000400))
        expect(out.returncode == 0, "next with 200 INTEGRATED tasks: " + out.stdout + out.stderr)
        counts[reviewed], texts[reviewed] = n, out.stdout
    expect(offers(texts[True]) == [offer_line("HACK-002", ctx["tip2"])],
           "200 older records with a Reviewer or reviewed after the merge are never offered: HACK-002 is the oldest: " + texts[True])
    expect(offers(texts[False]) == [offer_line("HACK-102", many_tip(102))],
           "of 200 more merged without a review, the oldest nobody else is reviewing (agent-7 holds HACK-101): " + texts[False])
    expect(counts[False] - counts[True] <= 2, "200 tasks merged without a review: %d processes, 200 reviewed: %d: more than two more" % (counts[False], counts[True]))
    return "%d processes with 200 reviewed, %d with 200 merged without a review" % (counts[True], counts[False])


TESTS = [an_unreviewed_record_offers_one_reviewer, next_offers_a_review_after_the_merge, a_reviewers_wait_still_waits, an_ask_to_the_author_is_refused,
         an_ask_by_name_is_offered_first, a_review_in_review_comes_first, next_reads_no_record_twice]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    args = parser.parse_args()
    results = []
    with tempfile.TemporaryDirectory(prefix="uak-review-after-offer-") as tmp:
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
    print("REVIEW_AFTER_OFFER_RESULT %s passed=%d failed=%d" % ("PASS" if passed == len(results) else "FAIL", passed, len(results) - passed))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
