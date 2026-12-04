#!/usr/bin/env python3
"""UAK-260: `integrate` and PROTOCOL.md say the same about work merged outside the gate. Harvest: 11 lines "Missing
verifiable approval on claims" at `integrate` in 3 repositories, and an agent's note (v6.9.0, 2026-12-02): "PROTOCOL.md
says any identity records a REVIEW task merged outside the gate with Approval none, but integrate refused it".
The engine was right (an agent does not record unapproved work under review; a human does, in marathon with a reason),
so the document is made to say it, and the refusal prints the human's whole line, with `--reason "…"` wherever the engine
will ask for one (marathon, and a reject that stands on the code), so nobody composes it from memory. Never
`--integrated SHA` (review of UAK-260): a human who names the commit vouches for it, and the record said
`Reviewer: human:NAME` for work nobody reviewed, with no `Unreviewed` and, in marathon, no line in DECISIONS.md.
  - the_refusal_prints_the_humans_whole_command: the line printed is pasted as is (only NAME filled), and the WHOLE record
    it leaves is read: the fields that say the work was not reviewed, who recorded it, and the reason in DECISIONS.md;
  - protocol_matches_the_engine_for_review_without_approval: the bullet says it, and the engine does what it says;
  - verdicts_and_first_words_are_unchanged: who may record what is as before; run it with --package on the kit of before.
Real Git, a local bare remote; the fixtures of test_integrate_outside."""
import argparse
import concurrent.futures
import re
import tempfile
import time
from pathlib import Path

from test_hack import Runner, expect, resolve_binary
from test_integrate_outside import (approve, claimed_with_pushed_work, commit_file, fx, integrate, record, seed,
                                    seed_pull, squash_into_main, task_in_review)
from test_integrate_unreviewed import landed, marathon

HUMAN_LINE = re.compile(r"UAK_HUMAN=NAME UAK_AGENT= bash \.uak/bin/uak integrate HACK-001[^\n]*")


def refusal(text):
    """The refusal's own line (a note of the shell, such as a UAK_TASK taken from .uak-env, may come before it)."""
    return next((line for line in text.splitlines() if line.startswith("CONFLICT: ")), "")


def env(now="1000100"):
    return {"UAK_NOW": now, "UAK_REMOTE": "origin"}


def as_human(r, f, *extra, name="boss"):
    """The human of this fixture, under their own name (UAK_AGENT empty), as the refusal says."""
    return r.run([r.bash, ".uak/bin/uak", "integrate", "HACK-001", *extra], cwd=f.clones[0],
                 env={"UAK_AGENT": "", "UAK_HUMAN": name, **env()}, allowed=None)


def as_poser(r, f, *extra):
    """An agent that sets UAK_HUMAN to its own name: never a human (UAK-114)."""
    return r.run([r.bash, ".uak/bin/uak", "integrate", "HACK-001", *extra], cwd=f.worktrees[0],
                 env={"UAK_AGENT": "agent-1", "UAK_HUMAN": "agent-1", **env()}, allowed=None)


def squashed_unapproved(r, name, mode="sprint", later=True):
    """HACK-001 in REVIEW with no approval, squash-merged on main by a human (the commit names the PR), and main moved on
    after it when `later`: the squash commit is not the base's tip. Returns (fixture, task tip, squash commit)."""
    f = fx(r, name)
    tip = task_in_review(r, f)
    squash_into_main(r, f, f.branches[0], msg="HACK-001: the work (#1)",
                     also=("docs/later.txt", "landed after the squash\n") if later else None)
    squash = r.g(f.seed, "rev-parse", "HEAD~1" if later else "HEAD").stdout.strip()
    if mode == "marathon":
        marathon(r, f)
    return f, tip, squash


def paste(r, f, line):
    """A human pastes the printed line in their clone and fills in only their NAME."""
    return r.run([r.bash, "-c", line.replace("NAME", "boss", 1)], cwd=f.clones[0], env=env(), allowed=None)


BARE = "UAK_HUMAN=NAME UAK_AGENT= bash .uak/bin/uak integrate HACK-001"
WITH_REASON = BARE + ' --reason "…"'


def decisions(f):
    """The lines of DECISIONS.md (claims) about HACK-001."""
    if "DECISIONS.md" not in f.files("DECISIONS.md"):
        return []
    return [line for line in f.show("DECISIONS.md").splitlines() if "| HACK-001 |" in line]


def fields(rec):
    """The record as {field: value} (one line per field)."""
    return dict(line.split(": ", 1) for line in rec.splitlines() if ": " in line and not line.startswith("#"))


def review_as(r, f, tip, verdict):
    """agent-2, a registered reviewer, gives its verdict on TIP (a reject names its cause)."""
    if verdict == "approve":
        return approve(r, f, "HACK-001", tip)
    f.hack(0, "register-reviewer", "agent-2", human=True, now=1000011)
    rv = r.run([r.bash, ".uak/bin/uak", "review", "HACK-001", "--sha", tip, "--verdict", "reject", "--cause", "other",
                "--note", "src/one.txt:1 · wrong · read it"], cwd=f.clones[1],
               env={"UAK_AGENT": "agent-2", "UAK_NOW": "1000020", "UAK_REMOTE": "origin", "UAK_HUMAN": ""}, allowed=None)
    expect(rv.returncode == 0, "reject: " + rv.stdout + rv.stderr)


def landed_in_review(r, name, mode, how, verdict=None):
    """HACK-001 in REVIEW, agent-2's verdict (none, reject of the tip, or approve of the tip and one more commit after
    it), then merged on main by a human: a squash that names the PR with main moving on after it ("squash"), or a real
    merge commit of the branch ("merge"). Returns (fixture, tip, the commit that merged it)."""
    f = fx(r, name)
    tip = task_in_review(r, f)
    if verdict:
        review_as(r, f, tip, verdict)
    if verdict == "approve":
        commit_file(r, f.worktrees[0], "src/one.txt", "changed after the approval\n", "HACK-001: more")
        r.g(f.worktrees[0], "push", "-q", "origin", f.branches[0])
        tip = r.g(f.worktrees[0], "rev-parse", "HEAD").stdout.strip()
    if how == "squash":
        squash_into_main(r, f, f.branches[0], msg="HACK-001: the work (#1)", also=("docs/later.txt", "landed after the squash\n"))
        merged = r.g(f.seed, "rev-parse", "HEAD~1").stdout.strip()
    else:
        seed_pull(r, f)
        seed(r, f, "merge", "-q", "--no-ff", "-m", "Merge PR 1", "origin/" + f.branches[0])
        seed(r, f, "push", "-q", "origin", "main")
        merged = r.g(f.seed, "rev-parse", "HEAD").stdout.strip()
    if mode == "marathon":
        marathon(r, f)
    return f, tip, merged


def printed_and_pasted(r, label, mode, how, verdict, first, want, check):
    """The agent is refused with FIRST words and one human line; the human pastes it; CHECK(fixture, merged, record
    fields, DECISIONS lines) reads the whole record it left; then the line is exactly WANT (never --integrated). The
    record is read before the line is compared, so a wrong line shows what it records."""
    f, tip, merged = landed_in_review(r, "iot-line-%s-%s-%s" % (mode, how, verdict or "none"), mode, how, verdict)
    out = integrate(f)
    text = out.stdout + out.stderr
    expect(out.returncode != 0 and "State: INTEGRATED" not in record(f, "HACK-001"), "%s: an agent is refused: %s" % (label, text))
    expect(refusal(text).startswith(first), "%s: the first words stay: %s" % (label, text))
    lines = HUMAN_LINE.findall(text)
    expect(len(lines) == 1, "%s: one human line: %s" % (label, text))
    done = paste(r, f, lines[0])
    expect(done.returncode == 0, "%s: the pasted line works: %s: rc %d %s" % (label, lines[0], done.returncode, (done.stdout + done.stderr)[-600:]))
    rec = record(f, "HACK-001")
    expect("State: INTEGRATED" in rec, "%s: recorded: %s" % (label, rec))
    check(f, merged, fields(rec), decisions(f))
    expect("--integrated" not in refusal(text), "%s: the line names no commit: %s" % (label, text))
    expect(lines == [want], "%s: the whole line\n got: %s\nwant: %s" % (label, lines, want))


def unreviewed_record(label, rec, dec, mode, approval, merged, reject=False):
    """What a human's record of work nobody reviewed says: all of it."""
    expect(rec.get("Approval") == approval and rec.get("Integrated-Outside") == "yes" and rec.get("Unreviewed") == "yes"
           and rec.get("Recorded-By") == "boss" and "Reviewer" not in rec and rec.get("Merge-Commit") == merged,
           "%s: Approval %s, Integrated-Outside, Unreviewed, Recorded-By boss, no Reviewer, Merge-Commit %s: %s"
           % (label, approval, merged, rec))
    want = []
    if reject:
        want.append("merged by boss over the reject of agent-2 | Why: …")
    if mode == "marathon":
        want.append("recorded INTEGRATED without a review by boss | Why: …")
    expect(len(dec) == len(want) and all(w in line for w, line in zip(want, dec)),
           "%s: DECISIONS.md says %s: %s" % (label, want, dec))


def the_refusal_prints_the_humans_whole_command(r):
    missing = "CONFLICT: Missing verifiable approval on claims. Approve the merged SHA first: "
    rejected = "CONFLICT: Approval missing, rejected, self-made or stale for the current SHA. Approve the merged SHA first: "
    older = "CONFLICT: marathon mode: the work of HACK-001 is on main with no valid review of its tip; a human records it: "
    cases = []
    for mode in ("sprint", "marathon"):
        reason = WITH_REASON if mode == "marathon" else BARE
        # No review, a squash with main moved on: the record says nobody reviewed it (the reviewer's case of UAK-260).
        label = mode + ", no review, squash"
        cases.append(lambda label=label, mode=mode, reason=reason: printed_and_pasted(
            r, label, mode, "squash", None, missing, reason,
            lambda f, merged, rec, dec: unreviewed_record(label, rec, dec, mode, "none", merged)))
        # A reject that stands on the code: the engine asks the human why in both modes, so the line carries --reason.
        label = mode + ", a reject, squash"
        cases.append(lambda label=label, mode=mode: printed_and_pasted(
            r, label, mode, "squash", "reject", rejected, WITH_REASON,
            lambda f, merged, rec, dec: unreviewed_record(label, rec, dec, mode, "none", merged, reject=True)))
        # A real merge commit of the branch: the engine's old rule (Chilangatón, integrate_normal: "a human who merged it
        # on the forge is the approval") records the human as the reviewer, with the ancestry proof, no Unreviewed and no
        # line in DECISIONS.md even in marathon. Not this task's doing; PROTOCOL.md says it; the bare line, as printed.
        label = mode + ", no review, merge commit"

        def human_merge(f, merged, rec, dec, label=label):
            expect(rec.get("Reviewer") == "human:boss" and rec.get("Integration-Proof") == "ancestry" and rec.get("Merge-Commit") == merged
                   and "Unreviewed" not in rec and "Integrated-Outside" not in rec and not dec,
                   "%s: the engine's rule of a human merge: Reviewer human:boss, ancestry, Merge-Commit %s, nothing else: %s %s"
                   % (label, merged, rec, dec))
        cases.append(lambda label=label, mode=mode, reason=reason, check=human_merge: printed_and_pasted(
            r, label, mode, "merge", None, missing, reason, check))

    # Marathon, an approval of an older SHA: an agent is refused, and the human's line records the approval it had.
    def older_approval(f, merged, rec, dec):
        rv = fields(f.show("reviews/HACK-001.md"))
        unreviewed_record("marathon, approval of an older SHA", rec, dec, "marathon", rv["Reviewer"] + "@" + rv["SHA"][:7], merged)
    cases.append(lambda: printed_and_pasted(r, "marathon, approval of an older SHA, squash", "marathon", "squash", "approve",
                                            older, WITH_REASON, older_approval))

    def no_merge_commit():
        """Equal content from commits that name no task: the same bare line, and it works."""
        f = fx(r, "iot-line-nocommit")
        task_in_review(r, f)
        w = f.worktrees[0]
        commit_file(r, w, "src/two.txt", "second\n", "HACK-001: a second file")
        r.g(w, "push", "-q", "origin", f.branches[0])
        seed_pull(r, f)
        commit_file(r, f.seed, "docs/other.txt", "someone else's work\n", "unrelated work on main")  # no tree is the tip's
        commit_file(r, f.seed, "src/one.txt", "the work\n", "landed by another commit")
        commit_file(r, f.seed, "src/two.txt", "second\n", "landed too")
        # main moves on: with "landed too" at its tip the human's tree proof against the tip would hold (the engine's rule
        # of a proved human merge, said in PROTOCOL.md); here the line records the work as unreviewed, with no merge commit.
        commit_file(r, f.seed, "docs/after.txt", "after\n", "more unrelated work on main")
        seed(r, f, "push", "-q", "origin", "main")
        out = integrate(f)
        lines = HUMAN_LINE.findall(out.stdout + out.stderr)
        expect(out.returncode != 0 and lines == [BARE], "no merge commit found: the bare line: " + out.stdout + out.stderr)
        done = paste(r, f, lines[0])
        rec = record(f, "HACK-001")
        expect(done.returncode == 0 and "State: INTEGRATED" in rec, "it works: " + done.stdout + done.stderr)
        unreviewed_record("no merge commit found", fields(rec), decisions(f), "sprint", "none", "unknown")
    cases.append(no_merge_commit)

    def marathon_human_refusals():
        """The refusals a human can still meet (no reason; an agent posing as the human) print the same whole line."""
        f, tip, squash = squashed_unapproved(r, "iot-line-human", "marathon")
        for who, out, first in (("poser", as_poser(r, f, "--reason", "trust me"), "CONFLICT: marathon mode: the work of HACK-001 is on main"),
                                ("no reason", as_human(r, f), "CONFLICT: marathon mode: say why HACK-001 is recorded without a review: ")):
            text = out.stdout + out.stderr
            expect(out.returncode != 0 and "State: INTEGRATED" not in record(f, "HACK-001"), "%s: refused: %s" % (who, text))
            expect(refusal(text).startswith(first) and HUMAN_LINE.findall(text) == [WITH_REASON], "%s: the first words and the whole line: %s" % (who, text))
        done = paste(r, f, WITH_REASON)
        expect(done.returncode == 0, "marathon, the human's line after those refusals works: " + done.stdout + done.stderr)
        unreviewed_record("marathon, after the human's refusals", fields(record(f, "HACK-001")), decisions(f), "marathon", "none", squash)
    cases.append(marathon_human_refusals)

    def marathon_claimed_owner():
        """A CLAIMED task's owner in marathon gets the same line."""
        f = landed(r, "iot-line-claimed")
        marathon(r, f)
        out = integrate(f, agent=0)
        lines = HUMAN_LINE.findall(out.stdout + out.stderr)
        expect(out.returncode != 0 and lines == [WITH_REASON], "marathon, the owner of a CLAIMED task: the line: " + out.stdout + out.stderr)
        done = paste(r, f, lines[0])
        rec = fields(record(f, "HACK-001"))
        expect(done.returncode == 0 and rec.get("State") == "INTEGRATED" and rec.get("Unreviewed") == "yes" and rec.get("Recorded-By") == "boss"
               and "Reviewer" not in rec and len(decisions(f)) == 1,
               "marathon, a CLAIMED task: the human's line records it unreviewed, with the reason: %s %s %s" % (done.stdout + done.stderr, rec, decisions(f)))
    cases.append(marathon_claimed_owner)

    def one(case):
        try:
            case()
            return None
        except Exception as exc:  # noqa: BLE001
            return str(exc)
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        bad = [e for e in pool.map(one, cases) if e]
    expect(not bad, "\n".join(bad))
    return "%d cases pasted in sprint and marathon; whole records read" % len(cases)


def protocol_bullet(r):
    text = (r.package / ".uak/docs/PROTOCOL.md").read_text(encoding="utf-8")
    found = [line for line in text.splitlines() if line.startswith("- Work that reached the base outside the gate")]
    expect(len(found) == 1, "one bullet 'Work that reached the base outside the gate' in PROTOCOL.md: %d" % len(found))
    return found[0]


def protocol_matches_the_engine_for_review_without_approval(r):
    bullet = protocol_bullet(r)
    expect("a task in REVIEW or not yet claimed by any identity" not in bullet,
           "the bullet no longer lets any identity record a task in REVIEW: " + bullet)
    m = re.search(r"a task in REVIEW with no approval[^;.]*", bullet)
    expect(m is not None, "the bullet names a task in REVIEW with no approval: " + bullet)
    clause = m.group(0)
    expect("only a human" in clause and "not an agent" in clause and "--reason" in clause and "marathon" in clause
           and "standing reject" in clause,
           "it says a human records it, not an agent, with --reason in marathon and over a standing reject: " + clause)
    expect("UAK_HUMAN=NAME UAK_AGENT= bash .uak/bin/uak integrate ID" in bullet, "it shows the human's line: " + bullet)
    # Review of UAK-260: the line it shows names no commit, and an approval of an older SHA is said per mode.
    m = re.search(r"An agent's refusal prints the human's whole line[^\n]*", bullet)
    expect(m is not None and "--integrated" not in m.group(0) and '--reason "…"' in m.group(0), "the printed line, never --integrated: " + bullet)
    m = re.search(r"a task in REVIEW with an approval of an older SHA[^;]*", bullet)
    expect(m is not None and "any identity in sprint" in m.group(0) and "only a human with `--reason` in marathon" in m.group(0),
           "an approval of an older SHA, per mode: " + bullet)
    expect("any identity" in re.search(r"a task in REVIEW with a valid approval of the branch tip[^;]*", bullet).group(0),
           "a valid approval of the tip, any identity: " + bullet)
    # The engine's old rule of a human merge (Chilangatón) is said, so a human knows recording one makes them its reviewer.
    text = (r.package / ".uak/docs/PROTOCOL.md").read_text(encoding="utf-8")
    first = [line for line in text.splitlines() if line.startswith("- A human merged the PR on GitHub")]
    expect(len(first) == 1 and "`Reviewer: human:NAME`" in first[0] and "vouching for it as its reviewer" in first[0]
           and "For a squash merge of the approved SHA, pass `--integrated COMMIT`" in first[0],
           "the bullet before says what a human's record of a proved merge is: %s" % first)
    expect(re.search(r"not yet claimed[^;.]*by any identity", bullet) and re.search(r"CLAIMED[^;.]*by its owner or a human", bullet),
           "a task never claimed and a claimed one stay as before: " + bullet)
    # The engine does what the bullet says: an agent is refused, a human records it; in marathon only with a reason.
    for mode in ("sprint", "marathon"):
        f, _, _ = squashed_unapproved(r, "iot-doc-" + mode, mode)
        out = integrate(f)
        expect(out.returncode != 0 and "State: INTEGRATED" not in record(f, "HACK-001"), "%s: an agent is refused: %s" % (mode, out.stdout + out.stderr))
        if mode == "marathon":
            out = as_human(r, f)
            expect(out.returncode != 0 and "State: INTEGRATED" not in record(f, "HACK-001"), "marathon: a human needs a reason: " + out.stdout + out.stderr)
        out = as_human(r, f, *(("--reason", "merged on GitHub during the event") if mode == "marathon" else ()))
        rec = record(f, "HACK-001")
        expect(out.returncode == 0 and "State: INTEGRATED" in rec and "Unreviewed: yes" in rec,
               "%s: a human records it: rc %d %s %s" % (mode, out.returncode, (out.stdout + out.stderr)[-400:], rec))
    # The bullet before: a merge commit recorded by a human in marathon asks no reason and names the human as reviewer.
    f, _, _ = landed_in_review(r, "iot-doc-merge", "marathon", "merge")
    out = as_human(r, f)
    rec = fields(record(f, "HACK-001"))
    expect(out.returncode == 0 and rec.get("Reviewer") == "human:boss" and "Unreviewed" not in rec,
           "marathon, a merge commit, a human with no reason: Reviewer human:boss, no Unreviewed: %s %s" % (out.stdout + out.stderr, rec))
    return "bullet and engine agree"


# Each row: what is run, and the verdict of before: recorded (True) or refused, and the first words of the refusal.
def row_review_unapproved_squash(r, mode, who):
    f, _, _ = squashed_unapproved(r, "iot-v-sq-%s-%s" % (mode, who.replace(" ", "")), mode)
    if who == "agent":
        return f, integrate(f)
    if who == "poser":
        return f, as_poser(r, f, "--reason", "trust me")
    return f, as_human(r, f, *(("--reason", "why") if who == "human why" else ()))


def row_review_unapproved_not_on_main(r):
    f = fx(r, "iot-v-notmain")
    task_in_review(r, f)
    return f, integrate(f)


def row_review_unapproved_merged_whole(r, who):
    """A real merge commit of the branch on main, no approval: the tip is in main's history."""
    f = fx(r, "iot-v-merge-" + who)
    task_in_review(r, f)
    seed_pull(r, f)
    seed(r, f, "merge", "-q", "--no-ff", "-m", "Merge PR 1", "origin/" + f.branches[0])
    seed(r, f, "push", "-q", "origin", "main")
    return f, (integrate(f) if who == "agent" else as_human(r, f))


def row_review_approved_older_marathon(r):
    f = fx(r, "iot-v-older")
    tip = task_in_review(r, f)
    approve(r, f, "HACK-001", tip)
    commit_file(r, f.worktrees[0], "src/one.txt", "changed after the approval\n", "HACK-001: more")
    r.g(f.worktrees[0], "push", "-q", "origin", f.branches[0])
    squash_into_main(r, f, f.branches[0])
    marathon(r, f)
    return f, integrate(f)


def row_review_approved_squash(r, name="iot-v-approved"):
    f = fx(r, name)
    tip = task_in_review(r, f)
    approve(r, f, "HACK-001", tip)
    squash_into_main(r, f, f.branches[0], also=("docs/later.txt", "later\n"))
    return f, integrate(f)


def row_claimed(r, agent, mode="sprint"):
    f = landed(r, "iot-v-claimed-%d-%s" % (agent, mode))
    if mode == "marathon":
        marathon(r, f)
    return f, integrate(f, agent=agent)


def row_single_file(r):
    f = fx(r, "iot-v-onefile")
    claimed_with_pushed_work(r, f, "coincidence\n")
    seed_pull(r, f)
    commit_file(r, f.seed, "src/one.txt", "coincidence\n", "landed by another commit")
    seed(r, f, "push", "-q", "origin", "main")
    return f, integrate(f, agent=0)


def row_already_integrated(r):
    """Recorded once by an agent (approved tip, squash); a second integrate by another identity is a no-op."""
    f, _ = row_review_approved_squash(r, "iot-v-twice")
    return f, integrate(f, agent=0)


def row_registered_reviewer(r, mode):
    """agent-2 is a registered reviewer (it may review), not a reviewer of this tip: as the actor it is an agent."""
    f, _, _ = squashed_unapproved(r, "iot-v-reviewer-" + mode, mode)
    f.hack(0, "register-reviewer", "agent-2", human=True, now=1000011)
    return f, integrate(f)


def row_never_claimed(r, mode, who):
    """HACK-001 never claimed; its feat/hack-001 branch was merged on main by a human (a merge commit)."""
    f = fx(r, "iot-v-never-%s-%s" % (mode, who.replace(" ", "")))
    seed_pull(r, f)
    seed(r, f, "checkout", "-q", "-b", "feat/hack-001")
    commit_file(r, f.seed, "src/one.txt", "built by a human\n", "HACK-001: built outside the claim")
    seed(r, f, "push", "-q", "origin", "feat/hack-001")
    seed(r, f, "checkout", "-q", "main")
    seed(r, f, "merge", "-q", "--no-ff", "-m", "Merge PR 1", "feat/hack-001")
    seed(r, f, "push", "-q", "origin", "main")
    if mode == "marathon":
        marathon(r, f)
    return f, (integrate(f) if who == "agent" else as_human(r, f, "--reason", "why"))


TABLE = [
    ("REVIEW, no approval, squash, sprint, agent", lambda r: row_review_unapproved_squash(r, "sprint", "agent"),
     False, "CONFLICT: Missing verifiable approval on claims. Approve the merged SHA first: uak review HACK-001 --sha "),
    ("REVIEW, no approval, squash, sprint, human", lambda r: row_review_unapproved_squash(r, "sprint", "human"), True, None),
    ("REVIEW, no approval, squash, marathon, agent", lambda r: row_review_unapproved_squash(r, "marathon", "agent"),
     False, "CONFLICT: Missing verifiable approval on claims. Approve the merged SHA first: uak review HACK-001 --sha "),
    ("REVIEW, no approval, squash, marathon, human with no reason", lambda r: row_review_unapproved_squash(r, "marathon", "human"),
     False, "CONFLICT: marathon mode: say why HACK-001 is recorded without a review: "),
    ("REVIEW, no approval, squash, marathon, human with a reason", lambda r: row_review_unapproved_squash(r, "marathon", "human why"), True, None),
    ("REVIEW, no approval, squash, marathon, agent posing as the human", lambda r: row_review_unapproved_squash(r, "marathon", "poser"),
     False, "CONFLICT: marathon mode: the work of HACK-001 is on main with no valid review of its tip; a human records it: "),
    ("REVIEW, no approval, not on main", row_review_unapproved_not_on_main,
     False, "CONFLICT: Missing verifiable approval on claims. Approve the merged SHA first: uak review HACK-001 --sha "),
    ("REVIEW, no approval, merge commit, agent", lambda r: row_review_unapproved_merged_whole(r, "agent"),
     False, "CONFLICT: Missing verifiable approval on claims. Approve the merged SHA first: uak review HACK-001 --sha "),
    ("REVIEW, no approval, merge commit, human", lambda r: row_review_unapproved_merged_whole(r, "human"), True, None),
    ("REVIEW, approval of an older SHA, marathon, agent", row_review_approved_older_marathon,
     False, "CONFLICT: marathon mode: the work of HACK-001 is on main with no valid review of its tip; a human records it: "),
    ("REVIEW, approved tip, squash, agent", row_review_approved_squash, True, None),
    ("CLAIMED, another agent", lambda r: row_claimed(r, 1), False, "CONFLICT: HACK-001 is CLAIMED, held by agent-1: only its owner or a human"),
    ("CLAIMED, its owner, sprint", lambda r: row_claimed(r, 0), True, None),
    ("CLAIMED, its owner, marathon", lambda r: row_claimed(r, 0, "marathon"),
     False, "CONFLICT: marathon mode: the work of HACK-001 is on main with no valid review of its tip; a human records it: "),
    ("CLAIMED, one file, nobody approved", row_single_file, False, "CONFLICT: only one file matched main and nobody approved it: "),
    ("INTEGRATED already, another agent", row_already_integrated, True, None),
    ("REVIEW, no approval, squash, sprint, a registered reviewer", lambda r: row_registered_reviewer(r, "sprint"),
     False, "CONFLICT: Missing verifiable approval on claims. Approve the merged SHA first: uak review HACK-001 --sha "),
    ("REVIEW, no approval, squash, marathon, a registered reviewer", lambda r: row_registered_reviewer(r, "marathon"),
     False, "CONFLICT: Missing verifiable approval on claims. Approve the merged SHA first: uak review HACK-001 --sha "),
    ("never claimed, merged branch, sprint, agent", lambda r: row_never_claimed(r, "sprint", "agent"), True, None),
    ("never claimed, merged branch, marathon, agent", lambda r: row_never_claimed(r, "marathon", "agent"),
     False, "CONFLICT: marathon mode: the work of HACK-001 is on main with no valid review of its tip; a human records it: "),
    ("never claimed, merged branch, marathon, human with a reason", lambda r: row_never_claimed(r, "marathon", "human why"), True, None),
]


def verdicts_and_first_words_are_unchanged(r):
    def one(row):
        label, run, recorded, first = row
        f, out = run(r)
        text = out.stdout + out.stderr
        # A task never claimed whose integrate was refused has no record (nor, with no claim at all, a claims branch).
        rec = record(f, "HACK-001") if "claims" in r.g(f.remote, "branch", "--list", "claims").stdout else ""
        if recorded:
            ok = out.returncode == 0 and "State: INTEGRATED" in rec
        else:
            ok = out.returncode == 3 and "State: INTEGRATED" not in rec and refusal(text).startswith(first)
        return label, ok, "rc %d %s" % (out.returncode, text[-500:])
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(one, TABLE))
    bad = ["%s: %s" % (label, info) for label, ok, info in results if not ok]
    expect(not bad, "a verdict or first words changed:\n" + "\n".join(bad))
    return "%d cases as before" % len(TABLE)


TESTS = [the_refusal_prints_the_humans_whole_command, protocol_matches_the_engine_for_review_without_approval,
         verdicts_and_first_words_are_unchanged]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="uak-integrate-truth-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))

        def one(test):
            started = time.monotonic()
            try:
                note = test(runner)
                return test.__name__, True, "%s, %.2fs" % (note, time.monotonic() - started)
            except Exception as exc:  # noqa: BLE001
                return test.__name__, False, str(exc)[:4000]
        selected = [t for t in TESTS if not args.case or t.__name__ in args.case]
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(one, selected))
    for name, ok, info in results:
        print(("PASS " if ok else "FAIL ") + name + " (" + info + ")")
    passed = sum(1 for _, ok, _ in results if ok)
    print("INTEGRATE_OUTSIDE_TRUTH_RESULT %s passed=%d failed=%d" % ("PASS" if passed == len(results) else "FAIL", passed, len(results) - passed))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
