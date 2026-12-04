#!/usr/bin/env python3
"""UAK-260: `integrate` and PROTOCOL.md say the same about work merged outside the gate. Harvest: 11 lines "Missing
verifiable approval on claims" at `integrate` in 3 repositories, and an agent's note (v6.9.0, 2026-12-02): "PROTOCOL.md
says any identity records a REVIEW task merged outside the gate with Approval none, but integrate refused it".
The engine was right (an agent does not record unapproved work under review; a human does), so the document is made to
say it, and the refusal prints the human's whole line, with `--reason "…"` in marathon and over a reject, never
`--integrated SHA` (a human who names the commit is recorded as its reviewer).
MATRIX is the engine's answer in every case of a task in REVIEW merged outside the gate: 2 modes x 4 reviews of the tip
(none, a reject, an approval of an older SHA, a valid approval) x 4 ways it reached main (a merge commit of the branch, a
squash at main's tip, a squash main moved past, not merged) x 6 lines (an agent, an agent with --integrated, and a human
bare, with --reason, with --integrated, with both). Second review of UAK-260: sentences of PROTOCOL.md were false in cells
nobody had built, so the document's table is read and checked against MATRIX cell by cell, and the engine is run against
MATRIX cell by cell (Windows runs 3 of the 8 boards: WINDOWS_BOARDS).
  - the_refusal_prints_the_humans_whole_command: every refusal of an agent that a human can record prints one human
    line, the line is pasted as is (NAME and the reason filled) and records; work not on main prints none;
  - protocol_matches_the_engine_for_review_without_approval: PROTOCOL.md's table and sentences against MATRIX (and
    mutations of the document are caught), and the engine against MATRIX;
  - verdicts_and_first_words_are_unchanged: the cases outside MATRIX (claimed, never claimed, a poser, one file, twice).
    With --package on the kit of before, this test and the engine half of the one above pass: the verdicts are as before.
Real Git, a local bare remote; the fixtures of test_integrate_outside."""
import argparse
import concurrent.futures
import os
import re
import tempfile
import threading
import time
from pathlib import Path

from test_hack import Runner, expect, resolve_binary
from test_integrate_outside import (approve, claimed_with_pushed_work, commit_file, fx, integrate, record, seed,
                                    seed_pull, squash_into_main, task_in_review)
from test_integrate_unreviewed import landed, marathon

HUMAN_LINE = re.compile(r"UAK_HUMAN=NAME UAK_AGENT= bash \.uak/bin/uak integrate HACK-001[^\n]*")
BARE = "UAK_HUMAN=NAME UAK_AGENT= bash .uak/bin/uak integrate HACK-001"
WITH_REASON = BARE + ' --reason "…"'
REASON = "R260 why it went in"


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
    """An agent that sets UAK_HUMAN to its own name: never a human in marathon (UAK-114)."""
    return r.run([r.bash, ".uak/bin/uak", "integrate", "HACK-001", *extra], cwd=f.worktrees[0],
                 env={"UAK_AGENT": "agent-1", "UAK_HUMAN": "agent-1", **env()}, allowed=None)


def squashed_unapproved(r, name, mode="sprint"):
    """HACK-001 in REVIEW with no approval, squash-merged on main by a human (the commit names the PR), main moved on
    after it. Returns (fixture, task tip, squash commit)."""
    f = fx(r, name)
    tip = task_in_review(r, f)
    squash_into_main(r, f, f.branches[0], msg="HACK-001: the work (#1)", also=("docs/later.txt", "landed after the squash\n"))
    squash = r.g(f.seed, "rev-parse", "HEAD~1").stdout.strip()
    if mode == "marathon":
        marathon(r, f)
    return f, tip, squash


def paste(r, f, line, reason="…"):
    """A human pastes the printed line in their clone and fills in their NAME (and writes why in place of …)."""
    return r.run([r.bash, "-c", line.replace("NAME", "boss", 1).replace("…", reason)], cwd=f.clones[0], env=env(), allowed=None)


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


# ---- MATRIX: the engine's answers, built on 2026-12-03 from the kit of this task (the verdicts are main's) ----------
LINES = ("agent", "agent --integrated", "human", "human --reason", "human --integrated", "human --integrated --reason")
# Refused: the first words of the refusal, or `not-on-main` (it says "Not on main either"). Recorded: the record's fields
# (CODE_FIELDS; Recorded-By is who ran it whenever Integrated-Outside is there, and Merge-Commit is the commit that merged
# it), and each line the reason left in DECISIONS.md: `+reject` (merged by NAME over the reject of agent-2) and
# `+marathon` (recorded INTEGRATED without a review by NAME). With neither, the reason given is written nowhere.
REFUSALS = {
    "missing": "CONFLICT: Missing verifiable approval on claims. Approve the merged SHA first: uak review HACK-001 --sha ",
    "rejected": "CONFLICT: Approval missing, rejected, self-made or stale for the current SHA. Approve the merged SHA first: ",
    "marathon-human": "CONFLICT: marathon mode: the work of HACK-001 is on main with no valid review of its tip; a human records it: ",
    "say-why": "CONFLICT: marathon mode: say why HACK-001 is recorded without a review: ",
    "reject-why": "CONFLICT: agent-2 rejected this code of HACK-001. A human who merged it anyway records why: ",
}
CODE_FIELDS = {
    "rev-agent2": {"Reviewer": "REVIEWER"},
    "rev-human": {"Reviewer": "human:NAME"},
    "out-tip": {"Integrated-Outside": "yes", "Approval": "REVIEWER@SHA"},
    "out-older": {"Integrated-Outside": "yes", "Approval": "REVIEWER@SHA", "Unreviewed": "yes"},
    "out-none": {"Integrated-Outside": "yes", "Approval": "none", "Unreviewed": "yes"},
}
MATRIX_TEXT = """
# mode   review  merged as    | agent | agent --integrated | human | human --reason | human --integrated | human --integrated --reason
sprint   none    merge        | missing | missing | rev-human | rev-human | rev-human | rev-human
sprint   none    squash-tip   | missing | missing | rev-human | rev-human | rev-human | rev-human
sprint   none    squash-moved | missing | missing | out-none | out-none | rev-human | rev-human
sprint   none    unmerged     | not-on-main | not-on-main | not-on-main | not-on-main | not-on-main | not-on-main
sprint   reject  merge        | rejected | rejected | reject-why | rev-human+reject | reject-why | rev-human+reject
sprint   reject  squash-tip   | rejected | rejected | reject-why | rev-human+reject | reject-why | rev-human+reject
sprint   reject  squash-moved | rejected | rejected | reject-why | out-none+reject | reject-why | rev-human+reject
sprint   reject  unmerged     | not-on-main | not-on-main | reject-why | not-on-main | reject-why | not-on-main
sprint   older   merge        | out-older | out-older | rev-human | rev-human | rev-human | rev-human
sprint   older   squash-tip   | out-older | out-older | rev-human | rev-human | rev-human | rev-human
sprint   older   squash-moved | out-older | out-older | out-older | out-older | rev-human | rev-human
sprint   older   unmerged     | not-on-main | not-on-main | not-on-main | not-on-main | not-on-main | not-on-main
sprint   approve merge        | rev-agent2 | rev-agent2 | rev-agent2 | rev-agent2 | rev-agent2 | rev-agent2
sprint   approve squash-tip   | rev-agent2 | rev-agent2 | rev-agent2 | rev-agent2 | rev-agent2 | rev-agent2
sprint   approve squash-moved | out-tip | rev-agent2 | out-tip | out-tip | rev-agent2 | rev-agent2
sprint   approve unmerged     | not-on-main | not-on-main | not-on-main | not-on-main | not-on-main | not-on-main
marathon none    merge        | missing | missing | rev-human | rev-human | rev-human | rev-human
marathon none    squash-tip   | missing | missing | rev-human | rev-human | rev-human | rev-human
marathon none    squash-moved | missing | missing | say-why | out-none+marathon | rev-human | rev-human
marathon none    unmerged     | not-on-main | not-on-main | not-on-main | not-on-main | not-on-main | not-on-main
marathon reject  merge        | rejected | rejected | reject-why | rev-human+reject | reject-why | rev-human+reject
marathon reject  squash-tip   | rejected | rejected | reject-why | rev-human+reject | reject-why | rev-human+reject
marathon reject  squash-moved | rejected | rejected | reject-why | out-none+reject+marathon | reject-why | rev-human+reject
marathon reject  unmerged     | not-on-main | not-on-main | reject-why | not-on-main | reject-why | not-on-main
marathon older   merge        | marathon-human | marathon-human | rev-human | rev-human | rev-human | rev-human
marathon older   squash-tip   | marathon-human | marathon-human | rev-human | rev-human | rev-human | rev-human
marathon older   squash-moved | marathon-human | marathon-human | say-why | out-older+marathon | rev-human | rev-human
marathon older   unmerged     | not-on-main | not-on-main | not-on-main | not-on-main | not-on-main | not-on-main
marathon approve merge        | rev-agent2 | rev-agent2 | rev-agent2 | rev-agent2 | rev-agent2 | rev-agent2
marathon approve squash-tip   | rev-agent2 | rev-agent2 | rev-agent2 | rev-agent2 | rev-agent2 | rev-agent2
marathon approve squash-moved | out-tip | rev-agent2 | out-tip | out-tip | rev-agent2 | rev-agent2
marathon approve unmerged     | not-on-main | not-on-main | not-on-main | not-on-main | not-on-main | not-on-main
"""


def parse_matrix():
    cells = {}
    for line in MATRIX_TEXT.strip().splitlines():
        if line.startswith("#"):
            continue
        head, *codes = [part.strip() for part in line.split("|")]
        mode, state, merge = head.split()
        expect(len(codes) == len(LINES), "MATRIX row %s: %d codes" % (head, len(codes)))
        for who, code in zip(LINES, codes):
            cells[(mode, state, merge, who)] = code
    expect(len(cells) == 2 * 4 * 4 * len(LINES), "MATRIX has every cell: %d" % len(cells))
    return cells


MATRIX = parse_matrix()
MODES = ("sprint", "marathon")
STATES = ("none", "reject", "older", "approve")
MERGES = ("merge", "squash-tip", "squash-moved", "unmerged")


def code_parts(code):
    """'rev-human+reject' -> ('rev-human', ['reject'])."""
    base, *dec = code.split("+")
    return base, dec


# ---- The engine against MATRIX ------------------------------------------------------------------------------------
def matrix_board(r, mode, state):
    """HACK-001 in REVIEW with STATE, and on the remote the three ways main can hold it (a merge commit of the branch; a
    squash naming the PR; that squash and one commit after it), kept under refs of their own. Main itself is unchanged.
    Returns (fixture, {merged as: (main's commit, the commit that merged it)})."""
    f = fx(r, "iot-m-%s-%s" % (mode, state))
    if mode == "marathon":
        marathon(r, f)  # before the work, so a squash can be main's tip
    tip = task_in_review(r, f)
    if state != "none":
        review_as(r, f, tip, "reject" if state == "reject" else "approve")
    if state == "older":
        commit_file(r, f.worktrees[0], "src/one.txt", "changed after the approval\n", "HACK-001: more")
        r.g(f.worktrees[0], "push", "-q", "origin", f.branches[0])
    seed_pull(r, f)
    head = lambda: r.g(f.seed, "rev-parse", "HEAD").stdout.strip()  # noqa: E731
    base = head()
    seed(r, f, "checkout", "-q", "-b", "matrix-merge", base)
    seed(r, f, "merge", "-q", "--no-ff", "-m", "Merge PR 1", "origin/" + f.branches[0])
    merge = head()
    seed(r, f, "checkout", "-q", "-b", "matrix-squash", base)
    seed(r, f, "merge", "--squash", "-q", "origin/" + f.branches[0])
    seed(r, f, "commit", "-q", "-m", "HACK-001: the work (#1)")
    squash = head()
    commit_file(r, f.seed, "docs/later.txt", "landed after the squash\n", "unrelated")
    moved = head()
    seed(r, f, "push", "-q", "origin", "matrix-merge", "matrix-squash")
    seed(r, f, "checkout", "-q", "main")
    return f, {"merge": (merge, merge), "squash-tip": (squash, squash), "squash-moved": (moved, squash), "unmerged": (base, base)}


def run_line(r, f, who, commit):
    """One line of LINES: an agent (agent-2) with its own name, or the human's line pasted with NAME and the reason."""
    if who.startswith("agent"):
        extra = ["--integrated", commit] if "--integrated" in who else []
        return f.hack(1, "integrate", "HACK-001", *extra, now=1000100, allowed=None)
    line = BARE + (" --integrated " + commit if "--integrated" in who else "") + (' --reason "…"' if "--reason" in who else "")
    return paste(r, f, line, REASON)


def observe(r, f, out, who, commit, before, sha7, dec_before):
    """The cell's code as MATRIX writes it, from the exit code, the refusal, the whole record, DECISIONS.md and claims."""
    text = out.stdout + out.stderr
    rec = fields(record(f, "HACK-001"))
    if rec.get("State") != "INTEGRATED":
        line = refusal(text)
        if out.returncode != 3:
            return "rc %d: %s" % (out.returncode, text[-300:])
        if "Not on main either: " in line:
            return "not-on-main"
        return next((code for code, first in REFUSALS.items() if line.startswith(first)), "refused: " + line[:200])
    names = {"agent-2": "REVIEWER", "human:boss": "human:NAME", "agent-2@" + sha7: "REVIEWER@SHA"}
    got = {k: names.get(rec[k], rec[k]) for k in ("Reviewer", "Integrated-Outside", "Approval", "Unreviewed") if k in rec}
    code = next((c for c, want in CODE_FIELDS.items() if want == got), "record %s" % got)
    actor = "agent-2" if who.startswith("agent") else "boss"
    if ("Integrated-Outside" in rec) != (rec.get("Recorded-By") == actor) or ("Integrated-Outside" not in rec and "Recorded-By" in rec):
        code += " !Recorded-By %s" % rec.get("Recorded-By")
    if rec.get("Merge-Commit") != commit:
        code += " !Merge-Commit %s" % rec.get("Merge-Commit")
    dec = decisions(f)[dec_before:]
    for line in dec:
        if "| merged by boss over the reject of agent-2 | Why: " + REASON in line:
            code += "+reject"
        elif "| recorded INTEGRATED without a review by boss | Why: " + REASON in line:
            code += "+marathon"
        else:
            code += "+? " + line
    kept = REASON in r.g(f.remote, "diff", before, "claims").stdout
    if kept != bool(dec):
        code += " !the reason is %s" % ("written outside DECISIONS.md" if kept else "missing")
    return code


def matrix_board_cells(r, mode, state):
    """Every cell of one board: main is set to each way it reached main, and claims is put back after each line."""
    f, ways = matrix_board(r, mode, state)
    before = r.g(f.remote, "rev-parse", "claims").stdout.strip()
    review = fields(f.show("reviews/HACK-001.md")) if "reviews/HACK-001.md" in f.files("reviews/") else {}
    sha7 = review.get("SHA", "")[:7] or "-"
    dec_before = len(decisions(f))
    seen = {}
    for merge in MERGES:
        main, commit = ways[merge]
        r.g(f.remote, "update-ref", "refs/heads/main", main)
        for who in LINES:
            out = run_line(r, f, who, commit)
            seen[(mode, state, merge, who)] = (observe(r, f, out, who, commit, before, sha7, dec_before), out.stdout + out.stderr)
            r.g(f.remote, "update-ref", "refs/heads/claims", before)
    return seen


_MATRIX_LOCK = threading.Lock()
_MATRIX_SEEN = {}
# Windows runs these boards only (a bash start there costs about five times Linux's, and the whole MATRIX would take
# over 600 s, past the 300 s a file may take to be run again): an agent refused and the human's line printed, bare and
# with --reason, in both modes, and the work not on main; Linux and macOS run all eight.
WINDOWS_BOARDS = (("sprint", "none"), ("marathon", "none"), ("marathon", "reject"))


def engine_matrix(r):
    """The engine's answer in every cell of MATRIX (on Windows, of WINDOWS_BOARDS), built once per run (both tests read
    it): {cell: (code, output)}."""
    with _MATRIX_LOCK:
        if not _MATRIX_SEEN:
            boards = list(WINDOWS_BOARDS) if os.name == "nt" else [(mode, state) for mode in MODES for state in STATES]
            with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
                for seen in pool.map(lambda b: matrix_board_cells(r, *b), boards):
                    _MATRIX_SEEN.update(seen)
        return _MATRIX_SEEN


# ---- PROTOCOL.md against MATRIX -------------------------------------------------------------------------------------
STATE_ROWS = {"a valid approval": ("approve",), "an approval of an older SHA": ("older",), "none, or a reject": ("none", "reject"),
              "any": STATES}
BASE_ROWS = {"the tip in the base's history": "proved", "the tip's own diff only": "content", "the work is not on the base": "absent"}
HEADER = ["Review of the branch tip", "What the base shows", "An agent", "A human"]
# The sentences around the table that the cells of MATRIX back (a reason kept only where asked; who ran it; the line
# printed), and the engine's old rule, which rows 1, 3 and 5 of the table show.
SENTENCES = (
    "a reason the table asks for is written to DECISIONS.md, and one it does not ask for is accepted and written nowhere",
    "When the table refuses an agent and lets a human record it, the agent's refusal prints the human's whole line, "
    "`UAK_HUMAN=NAME UAK_AGENT= bash .uak/bin/uak integrate ID`, plus `--reason \"…\"` in marathon and over a reject",
    "for work not on the base the agent's refusal prints no such line",
    "a human who records a merge the base proves (a merge commit of the branch, a squash nothing has followed yet, or any "
    "commit the human names with `--integrated`) is recorded as its reviewer, `Reviewer: human:NAME`, even when nobody "
    "reviewed the code, in both modes: no reason is asked except over a reject, and none is kept",
    "A record with `Integrated-Outside: yes` also says who ran it: `Recorded-By: NAME`",
    "a CLAIMED task is recorded by its owner or a human, a task not yet claimed by any identity; with no valid approval "
    "of its tip, in marathon only a human records it, with `--reason`",
)


def doc_section(text):
    return text.split("\n## Merged outside uak\n", 1)[-1].split("\n## ", 1)[0] if "\n## Merged outside uak\n" in text else ""


def doc_table(section):
    rows = [[c.strip() for c in line.strip().strip("|").split("|")] for line in section.splitlines()
            if line.startswith("|") and not line.startswith("|---")]
    return (rows[0], rows[1:]) if rows else ([], [])


def doc_cell(cell, mode, reject, reason):
    """What a cell of the table says for this mode, a reject or not, and a reason given or not: 'refused', or (the
    record's fields with their placeholders, whether the reason is asked and so kept); or a problem (a str)."""
    m = re.fullmatch(r"sprint: (.+); marathon: (.+)", cell)
    part = (m.group(1) if mode == "sprint" else m.group(2)) if m else cell
    if part == "refused":
        return "refused"
    record_part, _, cond = part.partition("; with `--reason` ")
    if cond not in ("", "in marathon", "over a reject", "in marathon and over a reject"):
        return "cannot read the condition `%s`" % cond
    fields_ = dict(re.findall(r"`([A-Za-z-]+): ([^`]+)`", record_part))
    if re.sub(r"`[A-Za-z-]+: [^`]+`(, )?", "", record_part):
        return "cannot read the record `%s`" % record_part
    asked = ("in marathon" in cond and mode == "marathon") or ("over a reject" in cond and reject)
    if asked and not reason:
        return "refused"
    return (tuple(sorted(fields_.items())), asked)


def matrix_says(code):
    base, dec = code_parts(code)
    if base not in CODE_FIELDS:
        return "refused"
    return (tuple(sorted(CODE_FIELDS[base].items())), bool(dec))


def doc_check(text):
    """Every way PROTOCOL.md's section disagrees with MATRIX (empty when it agrees in every cell)."""
    section = doc_section(text)
    problems = ["the sentence is missing: " + s for s in SENTENCES if s not in " ".join(section.split())]
    header, rows = doc_table(section)
    if header != HEADER:
        return problems + ["the table's header is %s, not %s" % (header, HEADER)]
    for mode, state, merge, who in MATRIX:
        integ = "--integrated" in who
        base = "absent" if merge == "unmerged" else "proved" if merge in ("merge", "squash-tip") or integ else "content"
        found = [row for row in rows if len(row) == 4 and state in next((v for k, v in STATE_ROWS.items() if row[0] == k), ())
                 and base == next((v for k, v in BASE_ROWS.items() if row[1].startswith(k)), None)]
        if len(found) != 1:
            problems.append("%s: %d rows of the table cover it" % ((mode, state, merge, who), len(found)))
            continue
        says = doc_cell(found[0][2 if who.startswith("agent") else 3], mode, state == "reject", "--reason" in who)
        want = matrix_says(MATRIX[(mode, state, merge, who)])
        if says != want:
            problems.append("%s %s %s %s: the table says %s, the engine %s (%s)"
                            % (mode, state, merge, who, says, want, MATRIX[(mode, state, merge, who)]))
    return problems


def table_row(text, first, second, old, new):
    """TEXT with OLD replaced by NEW in the one table row whose first cells are FIRST and SECOND (a mutation)."""
    out, done = [], 0
    for line in text.split("\n"):
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if line.startswith("|") and len(cells) == 4 and cells[0] == first and cells[1].startswith(second) and old in line:
            line, done = line.replace(old, new, 1), done + 1
        out.append(line)
    expect(done == 1, "the mutation applies to one row: %s / %s / %s" % (first, second, old))
    return "\n".join(out)


def mutations(text):
    """The document's errors of before and their kin, each one a false claim the check must catch."""
    proved, content = "the tip in the base's history", "the tip's own diff only"
    human_e = "| `Reviewer: human:NAME`; with `--reason` over a reject |"
    agent_d = ("sprint: `Integrated-Outside: yes`, `Approval: REVIEWER@SHA`, `Unreviewed: yes`; marathon: refused |"
               " `Integrated-Outside: yes`, `Approval: REVIEWER@SHA`, `Unreviewed: yes`; with `--reason` in marathon |")
    return [
        ("a human's unreviewed squash main moved past: no reason asked in marathon",
         table_row(text, "none, or a reject", content, "with `--reason` in marathon and over a reject", "with `--reason` over a reject")),
        ("a human's merge commit: a reason asked in marathon",
         table_row(text, "none, or a reject", proved, human_e, "| `Reviewer: human:NAME`; with `--reason` in marathon and over a reject |")),
        ("an approval of an older SHA: any identity in marathon",
         table_row(text, "an approval of an older SHA", content, agent_d, agent_d.replace("sprint: ", "", 1).replace("; marathon: refused", "", 1))),
        ("a human's merge commit: Integrated-Outside: yes",
         table_row(text, "none, or a reject", proved, human_e, "| `Reviewer: human:NAME`, `Integrated-Outside: yes`; with `--reason` over a reject |")),
        ("a human's unreviewed squash: no Unreviewed",
         table_row(text, "none, or a reject", content, "`Approval: none`, `Unreviewed: yes`", "`Approval: none`")),
        ("a human's merge commit with no review: in sprint only", text.replace("reviewed the code, in both modes:", "reviewed the code, in sprint:", 1)),
        ("the printed line: --reason in marathon only", text.replace("in marathon and over a reject (write why", "in marathon (write why", 1)),
    ]


def protocol_matches_the_engine_for_review_without_approval(r):
    text = (r.package / ".uak/docs/PROTOCOL.md").read_text(encoding="utf-8")
    problems = doc_check(text)
    expect(not problems, "PROTOCOL.md, ## Merged outside uak, against MATRIX:\n" + "\n".join(problems[:40]))
    for label, mutated in mutations(text):
        expect(mutated != text and doc_check(mutated), "a document that says %s is caught" % label)
    for old in ("a task in REVIEW or not yet claimed by any identity", "no reason asked in marathon"):
        expect(old not in text, "PROTOCOL.md no longer says: " + old)
    seen = engine_matrix(r)
    expect(len(seen) == (len(WINDOWS_BOARDS) * len(MERGES) * len(LINES) if os.name == "nt" else len(MATRIX)), "cells built: %d" % len(seen))
    bad = ["%s %s %s %s: MATRIX %s, the engine %s\n    %s" % (*cell, MATRIX[cell], seen[cell][0], seen[cell][1][-300:].replace("\n", " | "))
           for cell in MATRIX if cell in seen and seen[cell][0] != MATRIX[cell]]
    expect(not bad, "%d of %d cells differ from MATRIX:\n%s" % (len(bad), len(seen), "\n".join(bad[:30])))
    return "the table agrees with %d cells, %d mutations caught, the engine agrees with the %d cells run" % (len(MATRIX), len(mutations(text)), len(seen))


# ---- The printed line ---------------------------------------------------------------------------------------------
def the_refusal_prints_the_humans_whole_command(r):
    seen = engine_matrix(r)
    bad, printed = [], 0
    for (mode, state, merge, who), code in MATRIX.items():
        if not who.startswith("agent") or code_parts(code)[0] in CODE_FIELDS or (mode, state, merge, who) not in seen:
            continue
        text = seen[(mode, state, merge, who)][1]
        lines = HUMAN_LINE.findall(text)
        label = "%s %s %s %s" % (mode, state, merge, who)
        if merge == "unmerged":
            # Not on main: no human records it, so no line (it ended in a stray "." before: "integrate HACK-001. Not on").
            if lines or "Not on main either: " not in refusal(text):
                bad.append("%s: not on main, no human line: %s" % (label, refusal(text)))
            continue
        want = WITH_REASON if mode == "marathon" or state == "reject" else BARE
        human = "human --reason" if want == WITH_REASON else "human"
        if lines != [want]:
            bad.append("%s: the line %s, not [%s]: %s" % (label, lines, want, refusal(text)))
        elif code_parts(MATRIX[(mode, state, merge, human)])[0] not in CODE_FIELDS or seen[(mode, state, merge, human)][0] != MATRIX[(mode, state, merge, human)]:
            bad.append("%s: the line pasted (%s) does not record: %s" % (label, human, seen[(mode, state, merge, human)][0]))
        printed += 1
    expect(not bad, "\n".join(bad))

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
        # main moves on, so no commit of main proves the tip: the line records the work as unreviewed, no merge commit.
        commit_file(r, f.seed, "docs/after.txt", "after\n", "more unrelated work on main")
        seed(r, f, "push", "-q", "origin", "main")
        out = integrate(f)
        lines = HUMAN_LINE.findall(out.stdout + out.stderr)
        expect(out.returncode != 0 and lines == [BARE], "no merge commit found: the bare line: " + out.stdout + out.stderr)
        done = paste(r, f, lines[0])
        rec = record(f, "HACK-001")
        expect(done.returncode == 0 and "State: INTEGRATED" in rec, "it works: " + done.stdout + done.stderr)
        unreviewed_record("no merge commit found", fields(rec), decisions(f), "sprint", "none", "unknown")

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

    def one(case):
        try:
            case()
            return None
        except Exception as exc:  # noqa: BLE001
            return str(exc)
    cases = [no_merge_commit, marathon_human_refusals, marathon_claimed_owner]
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        bad = [e for e in pool.map(one, cases) if e]
    expect(not bad, "\n".join(bad))
    return "%d refusals of MATRIX print the line and it records; %d more cases pasted" % (printed, len(cases))


# ---- Verdicts outside MATRIX: recorded (True) or refused, and the first words of the refusal, as before ------------------
def row_poser(r):
    f, _, _ = squashed_unapproved(r, "iot-v-poser", "marathon")
    return f, as_poser(r, f, "--reason", "trust me")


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


def row_registered_reviewer(r):
    """agent-2 is a registered reviewer (it may review), not a reviewer of this tip: as the actor it is an agent."""
    f, _, _ = squashed_unapproved(r, "iot-v-reviewer")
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


MARATHON_REFUSAL = "CONFLICT: marathon mode: the work of HACK-001 is on main with no valid review of its tip; a human records it: "
TABLE = [
    ("REVIEW, no approval, squash, marathon, agent posing as the human", row_poser, False, MARATHON_REFUSAL),
    ("REVIEW, no approval, squash, sprint, a registered reviewer", row_registered_reviewer,
     False, "CONFLICT: Missing verifiable approval on claims. Approve the merged SHA first: uak review HACK-001 --sha "),
    ("CLAIMED, another agent", lambda r: row_claimed(r, 1), False, "CONFLICT: HACK-001 is CLAIMED, held by agent-1: only its owner or a human"),
    ("CLAIMED, its owner, sprint", lambda r: row_claimed(r, 0), True, None),
    ("CLAIMED, its owner, marathon", lambda r: row_claimed(r, 0, "marathon"), False, MARATHON_REFUSAL),
    ("CLAIMED, one file, nobody approved", row_single_file, False, "CONFLICT: only one file matched main and nobody approved it: "),
    ("INTEGRATED already, another agent", row_already_integrated, True, None),
    ("never claimed, merged branch, marathon, agent", lambda r: row_never_claimed(r, "marathon", "agent"), False, MARATHON_REFUSAL),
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


TESTS = [the_refusal_prints_the_humans_whole_command, verdicts_and_first_words_are_unchanged,
         protocol_matches_the_engine_for_review_without_approval]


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
                return test.__name__, False, str(exc)[:6000]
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
