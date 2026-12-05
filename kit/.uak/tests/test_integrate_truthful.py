#!/usr/bin/env python3
"""UAK-287: a human who records work nobody approved is recorded as that, not as its reviewer. Review of UAK-260
(2026-12-03): a human's `integrate` of a task in REVIEW merged on the forge with no approval of the merged tip (no review,
a reject, an approval of an older commit), as a merge commit or a squash still at the base's tip, was recorded
`Reviewer: human:NAME` with an ancestry or tree proof, no `Unreviewed`, no `Integrated-Outside`, and no reason in
sprint: a later reader could not tell "someone reviewed this" from "someone let it through". Also (author of UAK-260,
2026-12-04): in sprint an agent that set UAK_HUMAN to its own name recorded it, because only marathon asked
`integrate_human_only`.
After: with no valid approval of the merged tip the record has `Approval: none` (or REVIEWER@SHA of an older approval),
`Integrated-Outside: yes`, `Unreviewed: yes`, `Recorded-By: NAME` and never `Reviewer`; wherever a human's word replaces
a review or an owner (no approval, a reject, a CLAIMED task of another owner, a CANCELLED task, one matching file) it
is `integrate_human_only` and `--reason` in every mode, written to DECISIONS.md once.
  - a_human_record_without_approval_names_no_reviewer: no review, a reject, an older approval; merge commit and squash
    at the tip; and a human who is also a registered reviewer: the record and every reader of it (status, the worklog's
    event, timeline, metrics, the review file);
  - a_human_gives_a_reason_in_every_mode: sprint and marathon, bare refused with the whole line, with a reason recorded;
  - an_agent_under_its_own_name_is_refused_in_sprint: the poser rows of WHO;
  - the_pasted_human_line_leaves_the_whole_record: the agent's refusal pasted as a person would, twice at once; an old
    record (main's `Reviewer: human:NAME`) is still read and never rewritten;
  - an_approved_tip_is_recorded_as_before: Reviewer: REVIEWER (merge commit, squash with --integrated, approved ancestor);
  - the_who_may_table_changes_only_two_things: WHO (before = main's kit, after = this one) and UAK-260's TABLE.
Real Git, a local bare remote; the fixtures of test_integrate_outside and test_integrate_outside_truth."""
import argparse
import concurrent.futures
import os
import threading
import tempfile
import time
from pathlib import Path

from test_hack import Runner, expect, resolve_binary
from test_integrate_outside import (approve, claimed_with_pushed_work, commit_file, fx, integrate, record, seed, seed_pull,
                                    squash_into_main, task_in_review)
from test_integrate_unreviewed import landed, marathon
import test_integrate_outside_truth as t260
from test_integrate_outside_truth import (HUMAN_LINE, REASON, WITH_REASON, as_human, as_poser, decisions, env, fields,
                                          refusal, review_as)

SAY_WHY = "CONFLICT: say why HACK-001 is recorded without a review: "
FIRST = {
    "say-why": SAY_WHY,
    "no-review": "CONFLICT: the work of HACK-001 is on main with no valid review of its tip; a human records it: ",
    "say-why-marathon": "CONFLICT: marathon mode: say why HACK-001 is recorded without a review: ",
    "missing": "CONFLICT: Missing verifiable approval on claims. Approve the merged SHA first: ",
    "held": "CONFLICT: HACK-001 is CLAIMED, held by agent-1: only its owner or a human",
    "cancelled": "CONFLICT: HACK-001 is CANCELLED, not REVIEW; a human records its merge on main: ",
    "one-file": "CONFLICT: only one file matched main and nobody approved it: ",
    "reject-why": "CONFLICT: agent-2 rejected this code of HACK-001. A human who merged it anyway records why: ",
}
LINES = {"merged by boss over the reject of agent-2": "reject", "recorded INTEGRATED without a review by boss": "without",
         "cancelled task recorded INTEGRATED by boss": "cancelled"}


def code(f, out, dec_before=0):
    """`refused:KEY` (the first words of the refusal), or the record: `rev:REVIEWER` or `out:APPROVAL` (none, older,
    tip) with `,unreviewed`, and `+KIND` for each new line of DECISIONS.md."""
    has_claims = "claims" in f.r.g(f.remote, "branch", "--list", "claims").stdout  # a task never claimed may have none
    rec = fields(record(f, "HACK-001")) if has_claims and "tasks/HACK-001.md" in f.files("tasks/") else {}
    if rec.get("State") != "INTEGRATED":
        line = refusal(out.stdout + out.stderr)
        return "refused:" + next((k for k, first in FIRST.items() if line.startswith(first)), "? rc %d %s" % (out.returncode, line[:160]))
    if "Reviewer" in rec:
        c = "rev:" + rec["Reviewer"]
    else:
        a = rec.get("Approval", "?")
        c = "out:" + ("none" if a == "none" else "agent-2" if a.startswith("agent-2@") else a)
    c += ",unreviewed" if rec.get("Unreviewed") == "yes" else ""
    for line in (decisions(f) if has_claims else [])[dec_before:]:
        c += "+" + next((k for t, k in LINES.items() if "| %s | Why: " % t in line), "? " + line)
    return c


def merged_board(r, name, mode="sprint", state="none", how="merge"):
    """HACK-001 in REVIEW (STATE: none, reject, older), merged on main as a merge commit or a squash at the tip."""
    f = fx(r, name)
    if mode == "marathon":
        marathon(r, f)
    tip = task_in_review(r, f)
    if state != "none":
        review_as(r, f, tip, "reject" if state == "reject" else "approve")
    if state == "older":
        commit_file(r, f.worktrees[0], "src/one.txt", "changed after the approval\n", "HACK-001: more")
        r.g(f.worktrees[0], "push", "-q", "origin", f.branches[0])
    seed_pull(r, f)
    if how == "merge":
        seed(r, f, "merge", "-q", "--no-ff", "-m", "Merge PR 1", "origin/" + f.branches[0])
    else:
        seed(r, f, "merge", "--squash", "-q", "origin/" + f.branches[0])
        seed(r, f, "commit", "-q", "-m", "HACK-001: the work (#1)")
    seed(r, f, "push", "-q", "origin", "main")
    return f, tip, r.g(f.seed, "rev-parse", "HEAD").stdout.strip()


def with_reason(*extra):
    return ("--reason", REASON) + extra


# ---- WHO: who may record what, before (main's kit) and after (this one) ---------------------------------------------
def b_review(mode, how, who, reason):
    def run(r):
        f, _, _ = merged_board(r, "it-w-%s-%s-%s-%s" % (mode, how, who, "r" if reason else "n"), mode, "none", how)
        extra = with_reason() if reason else ()
        return f, (as_poser(r, f, *extra) if who == "poser" else as_human(r, f, *extra))
    return run


def b_claimed(who, reason):
    def run(r):
        f = landed(r, "it-w-claimed-%s-%s" % (who, "r" if reason else "n"))
        extra = with_reason() if reason else ()
        if who == "poser":  # agent-2 under its own name as UAK_HUMAN, not the owner
            return f, r.run([r.bash, ".uak/bin/uak", "integrate", "HACK-001", *extra], cwd=f.worktrees[1],
                            env={"UAK_AGENT": "agent-2", "UAK_HUMAN": "agent-2", **env()}, allowed=None)
        return f, as_human(r, f, *extra)
    return run


def b_cancelled(r):
    f = landed(r, "it-w-cancelled-poser")
    f.hack(0, "release", "HACK-001", "--cancel", "dropped", now=1000010)
    return f, r.run([r.bash, ".uak/bin/uak", "integrate", "HACK-001", *with_reason()], cwd=f.worktrees[1],
                    env={"UAK_AGENT": "agent-2", "UAK_HUMAN": "agent-2", **env()}, allowed=None)


def b_one_file(who):
    def run(r):
        f = fx(r, "it-w-onefile-" + who)
        claimed_with_pushed_work(r, f, "coincidence\n")
        seed_pull(r, f)
        commit_file(r, f.seed, "src/one.txt", "coincidence\n", "landed by another commit")
        seed(r, f, "push", "-q", "origin", "main")
        if who == "poser":  # its owner, agent-1, under its own name as UAK_HUMAN
            return f, as_poser(r, f, *with_reason())
        return f, as_human(r, f, *(with_reason() if who == "human why" else ()))
    return run


# (label, builder, before: main's answer, after: this kit's). "Only two things change, each in its rows": a human with no
# reason in sprint, and an agent under its own name as UAK_HUMAN in sprint (kind "reason" and "poser").
WHO = [
    ("REVIEW, no approval, merge commit, sprint, a poser", b_review("sprint", "merge", "poser", True), "poser",
     "rev:human:agent-1", "refused:no-review"),
    ("REVIEW, no approval, squash at the tip, sprint, a poser", b_review("sprint", "squash", "poser", True), "poser",
     "rev:human:agent-1", "refused:no-review"),
    ("CLAIMED by another, sprint, a poser", b_claimed("poser", True), "poser", "out:none,unreviewed", "refused:no-review"),
    ("CANCELLED, sprint, a poser with a reason", b_cancelled, "poser", "out:none,unreviewed+cancelled", "refused:cancelled"),
    ("CLAIMED, one matching file, sprint, its owner as a poser", b_one_file("poser"), "poser", "out:none,unreviewed", "refused:no-review"),
    ("REVIEW, no approval, merge commit, sprint, a human with no reason", b_review("sprint", "merge", "human", False), "reason",
     "rev:human:boss", "refused:say-why"),
    ("REVIEW, no approval, squash at the tip, sprint, a human with no reason", b_review("sprint", "squash", "human", False), "reason",
     "rev:human:boss", "refused:say-why"),
    ("CLAIMED by another, sprint, a human with no reason", b_claimed("human", False), "reason", "out:none,unreviewed", "refused:say-why"),
    ("CLAIMED, one matching file, sprint, a human with no reason", b_one_file("human"), "reason", "out:none,unreviewed", "refused:say-why"),
    ("REVIEW, no approval, merge commit, sprint, a human with a reason", b_review("sprint", "merge", "human", True), "fields",
     "rev:human:boss", "out:none,unreviewed+without"),
    ("REVIEW, no approval, merge commit, marathon, a human with a reason", b_review("marathon", "merge", "human", True), "fields",
     "rev:human:boss", "out:none,unreviewed+without"),
    ("CLAIMED by another, sprint, a human with a reason", b_claimed("human", True), "fields", "out:none,unreviewed",
     "out:none,unreviewed+without"),
    ("CLAIMED, one matching file, sprint, a human with a reason", b_one_file("human why"), "fields", "out:none,unreviewed",
     "out:none,unreviewed+without"),
]
_WHO_LOCK = threading.Lock()
_WHO_SEEN = {}


def who_seen(r):
    """Every row of WHO and of UAK-260's TABLE, run once (the tests read them): {label: (code, output)}."""
    with _WHO_LOCK:
        if not _WHO_SEEN:
            # Windows: UAK-260's TABLE is run there by test_integrate_outside_truth (verdicts_and_first_words_are_unchanged).
            rows = [(label, run) for label, run, *_ in WHO] + ([] if os.name == "nt" else [("260: " + label, run) for label, run, _, _ in t260.TABLE])

            def one(row):
                f, out = row[1](r)
                return row[0], (code(f, out), out.stdout + out.stderr)
            with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
                _WHO_SEEN.update(pool.map(one, rows))
        return _WHO_SEEN


def who_rows(r, kinds):
    seen = who_seen(r)
    bad = ["%s: %s, the engine %s\n    %s" % (label, after, seen[label][0], seen[label][1][-400:].replace("\n", " | "))
           for label, _, kind, _, after in WHO if kind in kinds and seen[label][0] != after]
    expect(not bad, "\n".join(bad))
    return sum(1 for row in WHO if row[2] in kinds)


# ---- the readers of a record -----------------------------------------------------------------------------------------
def uak(r, f, *args):
    return r.run([r.bash, ".uak/bin/uak", *args], cwd=f.clones[0], env={"UAK_AGENT": "agent-2", "UAK_HUMAN": "", **env()}, allowed=None)


def readers(r, f, label, approval="none"):
    """What each reader of the record shows for a human's record of unreviewed work: the record itself, `status --task`,
    the worklog's integrate event, `timeline`, `metrics` and the review file. None says the human reviewed it."""
    rec = fields(record(f, "HACK-001"))
    expect(rec.get("State") == "INTEGRATED" and rec.get("Approval") == approval and rec.get("Integrated-Outside") == "yes"
           and rec.get("Unreviewed") == "yes" and rec.get("Recorded-By") == "boss" and "Reviewer" not in rec,
           "%s: the record: %s" % (label, rec))
    status = uak(r, f, "status", "--task", "HACK-001")
    expect(status.returncode == 0 and "human:" not in status.stdout, "%s: status: %s" % (label, status.stdout[-600:]))
    ev = [line for line in f.show(f.worklog("HACK-001")).splitlines() if "integrate; recorded by boss" in line]
    expect(len(ev) == 1 and "outside the gate, approval " + approval.split("@")[0] in ev[0] and "unreviewed" in ev[0],
           "%s: the worklog's event: %s" % (label, ev))
    tl = uak(r, f, "timeline", "HACK-001")
    expect(tl.returncode == 0 and "Unreviewed" in tl.stdout and "outside the gate" in tl.stdout and "human:" not in tl.stdout,
           "%s: timeline: %s" % (label, tl.stdout[-800:]))
    mt = uak(r, f, "metrics")
    expect(mt.returncode == 0 and "Unreviewed: yes 1" in mt.stdout, "%s: metrics: %s" % (label, mt.stdout[-1500:]))
    if "reviews/HACK-001.md" in f.files("reviews/"):
        expect("boss" not in f.show("reviews/HACK-001.md"), "%s: the review file names nobody new" % label)


# ---- the tests -------------------------------------------------------------------------------------------------------
def a_human_record_without_approval_names_no_reviewer(r):
    def one(case):
        state, how, registered = case
        label = "%s, %s%s" % (state, how, ", the human is a registered reviewer" if registered else "")
        f, tip, merged = merged_board(r, "it-a-%s-%s-%s" % (state, how, int(registered)), "sprint", state, how)
        if registered:
            f.hack(1, "register-reviewer", "boss", human=True, now=1000012)
        out = as_human(r, f, *with_reason())
        expect(out.returncode == 0, "%s: recorded: %s" % (label, out.stdout + out.stderr))
        sha7 = fields(f.show("reviews/HACK-001.md")).get("SHA", "")[:7] if state == "older" else ""
        readers(r, f, label, "agent-2@" + sha7 if state == "older" else "none")
        expect(fields(record(f, "HACK-001")).get("Merge-Commit") == merged, "%s: Merge-Commit is the merge" % label)
        want = {"none": ["without"], "reject": ["reject"], "older": []}[state]
        got = [next((k for t, k in LINES.items() if t in line), line) for line in decisions(f)]
        expect(got == want, "%s: DECISIONS.md %s, not %s" % (label, got, want))
        return label
    cases = [(s, h, False) for s in ("none", "reject", "older") for h in ("merge", "squash")] + [("none", "merge", True)]
    if os.name == "nt":  # a bash start there costs about five times Linux's: one way of each review, and the reviewer human
        cases = [("none", "squash", False), ("reject", "merge", False), ("older", "squash", False), ("none", "merge", True)]
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        done = list(pool.map(one, cases))
    return "%d records name no reviewer, read by six readers" % len(done)


def a_human_gives_a_reason_in_every_mode(r):
    def one(mode):
        f, _, merged = merged_board(r, "it-r-" + mode, mode)
        bare = as_human(r, f)
        text = bare.stdout + bare.stderr
        first = SAY_WHY if mode == "sprint" else FIRST["say-why-marathon"]
        expect(bare.returncode == 3 and refusal(text).startswith(first) and HUMAN_LINE.findall(text) == [WITH_REASON]
               and "State: INTEGRATED" not in record(f, "HACK-001"), "%s: bare, refused with the whole line: %s" % (mode, text))
        ok = as_human(r, f, *with_reason())
        expect(ok.returncode == 0 and code(f, ok) == "out:none,unreviewed+without", "%s: with a reason: %s %s" % (mode, code(f, ok), ok.stdout + ok.stderr))
        return mode
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(one, ("sprint", "marathon")))
    n = who_rows(r, ("reason", "fields"))
    return "both modes ask a reason; %d rows of WHO as written" % n


def an_agent_under_its_own_name_is_refused_in_sprint(r):
    n = who_rows(r, ("poser",))
    seen = who_seen(r)
    for label, *_ in [row for row in WHO if row[2] == "poser"]:
        text = seen[label][1]
        expect("UAK_HUMAN=NAME UAK_AGENT= bash .uak/bin/uak integrate HACK-001" in text and '--reason "…"' in text,
               "%s: the refusal prints the human's whole line: %s" % (label, text[-400:]))
    return "%d poser rows refused, each with the human's whole line" % n


def legacy(r, f, text):
    """Rewrite tasks/HACK-001.md on claims as main's kit wrote it (a raw commit of the record, as a migration would).
    Written as bytes, LF as the kit writes it: write_text on Windows wrote CRLF (CI run 47460783591), a record no kit
    wrote, and the comparison of the text after `integrate` failed with the record untouched."""
    w = f.base / "legacy"
    r.g(f.clones[0], "fetch", "-q", "origin", "claims")
    r.g(f.clones[0], "worktree", "add", "-q", "--detach", str(w), "FETCH_HEAD")
    (w / "tasks/HACK-001.md").write_bytes(text.encode("utf-8"))
    r.g(w, "commit", "-q", "-am", "a record of before")
    r.g(w, "push", "-q", "origin", "HEAD:claims")


def blob(r, f, path):
    """The blob id of PATH on claims: the same id is the same bytes, whatever a reader's newlines."""
    return r.g(f.remote, "rev-parse", "claims:" + path).stdout.strip()


def first_difference(a, b):
    """Where two texts part, as repr of up to 80 characters of each from there ("" when they are the same)."""
    i = next((n for n, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
    return "" if a == b else "at %d: %r != %r" % (i, a[i:i + 80], b[i:i + 80])


def the_pasted_human_line_leaves_the_whole_record(r):
    f, _, merged = merged_board(r, "it-p")
    out = integrate(f)
    lines = HUMAN_LINE.findall(out.stdout + out.stderr)
    expect(out.returncode == 3 and lines == [WITH_REASON], "the agent's refusal prints the human's line: " + out.stdout + out.stderr)
    barrier = threading.Barrier(2)

    def go(i):
        # Each at its own second, as two people are: with one UAK_NOW both commits would be the same bytes (one SHA).
        barrier.wait(timeout=30)
        return r.run([r.bash, "-c", lines[0].replace("NAME", "boss", 1).replace("…", REASON)], cwd=f.clones[0],
                     env=env(str(1000100 + i)), allowed=None)
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        both = list(pool.map(go, range(2)))
    expect(all(o.returncode == 0 for o in both) and sum("already INTEGRATED" in o.stdout for o in both) == 1,
           "twice at once: one records, the other finds it done: %s" % [o.stdout + o.stderr for o in both])
    readers(r, f, "the pasted line")
    rec = fields(record(f, "HACK-001"))
    expect(rec.get("Merge-Commit") == merged and rec.get("Integration-Proof") == "ancestry", "the proof is kept: %s" % rec)
    dec = decisions(f)
    expect(len(dec) == 1 and "| recorded INTEGRATED without a review by boss | Why: " + REASON in dec[0], "one DECISIONS line: %s" % dec)
    # An old record (main's kit: the human as the reviewer) is read as it is and never rewritten.
    old = record(f, "HACK-001")
    for k in ("Approval: none", "Integrated-Outside: yes", "Unreviewed: yes", "Recorded-By: boss"):
        old = old.replace(k + "\n", "")
    old = old.replace("State: INTEGRATED\n", "State: INTEGRATED\nReviewer: human:boss\n")
    legacy(r, f, old)
    planted = blob(r, f, "tasks/HACK-001.md")
    expect(fields(record(f, "HACK-001")) == fields(old) and fields(old).get("Reviewer") == "human:boss" and "Unreviewed" not in fields(old),
           "an old record is planted: %s" % first_difference(record(f, "HACK-001"), old))
    for args in (("status", "--task", "HACK-001"), ("timeline", "HACK-001"), ("metrics",)):
        o = uak(r, f, *args)
        expect(o.returncode == 0, "an old record: %s reads it: %s" % (args[0], o.stdout + o.stderr))
    again = as_human(r, f, *with_reason())
    expect(again.returncode == 0 and "already INTEGRATED" in again.stdout and blob(r, f, "tasks/HACK-001.md") == planted,
           "an old record: integrate leaves it as it is (blob %s, then %s; %s): %s" % (
               planted, blob(r, f, "tasks/HACK-001.md"), first_difference(old, record(f, "HACK-001")), again.stdout + again.stderr))
    return "the pasted line: the whole record, one DECISIONS line, twice at once one record; an old record read as it is"


def an_approved_tip_is_recorded_as_before(r):
    def merge_commit(_):
        f = fx(r, "it-ok-merge")
        tip = task_in_review(r, f)
        approve(r, f, "HACK-001", tip)
        seed_pull(r, f)
        seed(r, f, "merge", "-q", "--no-ff", "-m", "Merge PR 1", "origin/" + f.branches[0])
        seed(r, f, "push", "-q", "origin", "main")
        return "merge commit, a human", f, as_human(r, f)

    def squash(_):
        f = fx(r, "it-ok-squash")
        tip = task_in_review(r, f)
        approve(r, f, "HACK-001", tip)
        squash_into_main(r, f, f.branches[0], msg="HACK-001: the work (#1)", also=("docs/later.txt", "later\n"))
        squashed = r.g(f.seed, "rev-parse", "HEAD~1").stdout.strip()
        return "squash with --integrated, an agent", f, f.hack(1, "integrate", "HACK-001", "--integrated", squashed, now=1000100, allowed=None)

    def ancestor(_):
        f = fx(r, "it-ok-ancestor")
        tip = task_in_review(r, f)
        approve(r, f, "HACK-001", tip)
        seed_pull(r, f)
        seed(r, f, "merge", "-q", "--no-ff", "-m", "Merge PR 1", "origin/" + f.branches[0])
        seed(r, f, "push", "-q", "origin", "main")
        commit_file(r, f.worktrees[0], "src/one.txt", "a nit after the approval\n", "HACK-001: nit")
        r.g(f.worktrees[0], "push", "-q", "origin", f.branches[0])
        return "approved ancestor, a human", f, as_human(r, f)
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(lambda c: c(None), (merge_commit, squash, ancestor)))
    for label, f, out in results:
        rec = fields(record(f, "HACK-001"))
        expect(out.returncode == 0 and rec.get("State") == "INTEGRATED" and rec.get("Reviewer") == "agent-2"
               and not {"Integrated-Outside", "Approval", "Recorded-By"} & set(rec) and not decisions(f)
               and (label.startswith("approved ancestor") or "Unreviewed" not in rec),
               "%s: Reviewer agent-2 as before: %s %s" % (label, rec, out.stdout + out.stderr))
    return "%d approved tips credit their reviewer" % len(results)


def the_who_may_table_changes_only_two_things(r):
    # The table itself: before -> after changes only in the two kinds of row, never a refusal into a record, and no
    # record after names a human as the reviewer.
    for label, _, kind, before, after in WHO:
        if before.startswith("refused:"):
            expect(after.startswith("refused:"), "%s: refused before, %s after" % (label, after))
        elif after.startswith("refused:"):
            expect(kind in ("poser", "reason"), "%s: recorded before, refused after, but it is neither kind" % label)
        expect("human:" not in after, "%s: after names a human as the reviewer" % label)
    seen = who_seen(r)
    who_rows(r, ("poser", "reason", "fields"))
    bad = []
    for label, _, recorded, first in ([] if os.name == "nt" else t260.TABLE):
        c, text = seen["260: " + label]
        ok = (not c.startswith("refused:")) if recorded else (refusal(text).startswith(first))
        if not ok or "rev:human:" in c:
            bad.append("%s: %s %s" % (label, c, text[-300:]))
    expect(not bad, "UAK-260's TABLE: a verdict or first words changed:\n" + "\n".join(bad))
    return "%d rows of WHO and %d of UAK-260's TABLE" % (len(WHO), len(t260.TABLE))


TESTS = [a_human_record_without_approval_names_no_reviewer, a_human_gives_a_reason_in_every_mode,
         an_agent_under_its_own_name_is_refused_in_sprint, the_pasted_human_line_leaves_the_whole_record,
         an_approved_tip_is_recorded_as_before, the_who_may_table_changes_only_two_things]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="uak-integrate-truthful-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))

        def one(test):
            started = time.monotonic()
            try:
                return test.__name__, True, "%s, %.2fs" % (test(runner), time.monotonic() - started)
            except Exception as exc:  # noqa: BLE001
                return test.__name__, False, str(exc)[:6000]
        selected = [t for t in TESTS if not args.case or t.__name__ in args.case]
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(one, selected))
    for name, ok, info in results:
        print(("PASS " if ok else "FAIL ") + name + " (" + info + ")")
    passed = sum(1 for _, ok, _ in results if ok)
    print("INTEGRATE_TRUTHFUL_RESULT %s passed=%d failed=%d" % ("PASS" if passed == len(results) else "FAIL", passed, len(results) - passed))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
