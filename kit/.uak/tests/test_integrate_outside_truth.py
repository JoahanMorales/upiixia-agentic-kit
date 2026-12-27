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
MATRIX cell by cell (Windows runs 3 of the 8 boards: WINDOWS_BOARDS). Third review: "any commit the human names with
`--integrated`" was false for a commit that is not the work's, which MATRIX never named: NAMED is the engine's answer for
nine wrong or odd values of `--integrated`, OTHER for a task BLOCKED or CANCELLED, and the document is checked against
both (the engine against all of them on Linux, one board of each on macOS, none on Windows).
  - the_refusal_prints_the_humans_whole_command: every refusal of an agent that a human can record prints one human
    line, the line is pasted as is (NAME and the reason filled) and records; work not on main prints none; no refusal
    built in this file hands a human an `--integrated` line that records them as the reviewer (guard_paste);
  - protocol_matches_the_engine_for_review_without_approval: PROTOCOL.md's table and sentences against MATRIX (and
    mutations of the document are caught), and the engine against MATRIX;
  - verdicts_and_first_words_are_unchanged: the cases outside MATRIX (claimed, never claimed, a poser, one file, twice).
    With --package on the kit of before, this test and the engine half of the one above pass: the verdicts are as before.
UAK-316: the file took 314 s on Windows and 293 s on macOS (run 47314924359) against the 300 s a file may take to be run again.
  - verdicts_and_first_words_are_unchanged moved, as it was, to test_integrate_outside_rows.py (TABLE stays here: test_integrate_truthful
    reads it); so did the boards of NAMED and OTHER and the lines that checked them against NAMED_ENGINE and OTHER_ENGINE
    (the_named_and_other_boards_agree_with_the_engine there). That file imports every table from this one.
Real Git, a local bare remote; the fixtures of test_integrate_outside."""
import argparse
import concurrent.futures
import os
import re
import sys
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
    if mode == "marathon" or not reject:  # UAK-287: in sprint too, once
        want.append("recorded INTEGRATED without a review by boss | Why: …")
    expect(len(dec) == len(want) and all(w in line for w, line in zip(want, dec)),
           "%s: DECISIONS.md says %s: %s" % (label, want, dec))


# ---- The guard (fourth review of UAK-260): a refusal never hands a person a line that makes them the reviewer ----------
# Round 4's refusal printed `uak integrate ID --integrated COMMIT` with no valid approval of the tip: a human who pasted
# it with the squash was recorded as the reviewer (Reviewer: human:NAME) of code nobody reviewed, with no reason. Every
# refusal the file builds goes through guard_paste: one that names `--integrated` is pasted by a human, COMMIT replaced by
# the commit that merged it (with --reason when it names one), and the record must not credit that human as the reviewer
# unless the refusal says so (`--reason` and "reviewer").
_GUARD = []


def guard_paste(r, f, label, text, commit, claims):
    if "--integrated" not in text:
        return
    out = as_human(r, f, "--integrated", commit, *(["--reason", REASON] if "--reason" in text else []))
    rec = fields(record(f, "HACK-001"))
    bad = rec.get("Reviewer", "").startswith("human:") and not ("--reason" in text and "reviewer" in text)
    _GUARD.append("GUARD %s: a human who pastes its `--integrated` line is recorded as the reviewer (%s, rc %d): %s"
                  % (label, rec.get("Reviewer"), out.returncode, refusal(text)) if bad else None)
    r.g(f.remote, "update-ref", "refs/heads/claims", claims)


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
    "say-why-sprint": "CONFLICT: say why HACK-001 is recorded without a review: ",  # UAK-287: a human says why in sprint too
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
            guard_paste(r, f, "MATRIX %s %s %s %s" % (mode, state, merge, who), out.stdout + out.stderr, commit, before)
    return seen


_MATRIX_LOCK = threading.Lock()
_MATRIX_SEEN = {}
# Windows runs these boards only (a bash start there costs about five times Linux's, and the whole MATRIX would take
# over 600 s, past the 300 s a file may take to be run again): an agent refused and the human's line printed, bare and
# with --reason, in both modes, and the work not on main; Linux and macOS run all eight. NAMED and OTHER (third review):
# Linux runs all their boards, macOS one of each (the one with the most kinds of answer), Windows none. The file took
# 264 s of the 300 a file may take to be run again on Windows and 189 s on macOS (run 47269602537), and all of NAMED
# and OTHER cost about half of MATRIX again.
WINDOWS_BOARDS = (("sprint", "none"), ("marathon", "none"), ("marathon", "reject"))
NAMED_BOARDS = tuple((mode, state) for mode in MODES for state in ("none", "approve"))
OTHER_BOARDS = tuple((mode, state) for mode in MODES for state in ("BLOCKED", "CANCELLED"))
MACOS_NAMED_BOARDS, MACOS_OTHER_BOARDS = (("marathon", "none"),), (("marathon", "CANCELLED"),)


def named_other_boards():
    """The boards of NAMED and of OTHER this system runs."""
    if os.name == "nt":
        return (), ()
    if sys.platform == "darwin":
        return MACOS_NAMED_BOARDS, MACOS_OTHER_BOARDS
    return NAMED_BOARDS, OTHER_BOARDS


def matrix_boards():
    """The boards of MATRIX this system runs (UAK-316: those of NAMED and OTHER are built by test_integrate_outside_rows.py)."""
    return WINDOWS_BOARDS if os.name == "nt" else [(mode, state) for mode in MODES for state in STATES]


def engine_matrix(r):
    """The engine's answer in every cell of MATRIX (on Windows, of WINDOWS_BOARDS), built once per run in one pool (the
    tests read them): {cell: (code, output)}."""
    with _MATRIX_LOCK:
        if not _MATRIX_SEEN:
            boards = [(_MATRIX_SEEN, matrix_board_cells, b) for b in matrix_boards()]
            with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
                for (into, _, _), seen in zip(boards, pool.map(lambda b: b[1](r, *b[2]), boards)):
                    into.update(seen)
        return _MATRIX_SEEN


# ---- NAMED: `--integrated X` where X is not the commit that holds the work --------------------------------------------
# Third review of UAK-260: MATRIX names only the right commit, and PROTOCOL.md said "any commit the human names with
# `--integrated`" records the human as the reviewer. The engine's integrated_check proves a named commit only when the
# tip is in its history or the commit's tree is its parent's with the tip's changes laid over it; any other commit falls
# to the content path, whose record keeps the commit NAMED as its Merge-Commit. Each board: HACK-001 in REVIEW (STATE:
# none or a valid approval), squash-merged on main and main moved on (MATRIX's squash-moved), and X typed as: the commit
# after the squash (main's tip), the commit before it, the task branch's tip, a commit of another branch pushed to the
# remote, a SHA nobody has, the squash's short SHA, a tag on the squash, the word `main`, and nothing. The squash itself
# is MATRIX's squash-moved column `--integrated`. Codes as MATRIX's, and `@WHICH`: the commit Merge-Commit holds (work:
# the squash; local-main: what `main` is in the clone that ran it).
NAMED_LINES = ("agent", "human", "human --reason")
NAMED_VALUES = ("later", "before", "tip", "other", "made-up", "short", "tag", "main", "empty")
NAMED_REFUSALS = dict(REFUSALS, **{"no-commit": "CONFLICT: COMMIT not in the remote history of main."})
NAMED_TEXT = """
# mode   review  named   | agent | human | human --reason
sprint   none    later   | missing | out-none@later | out-none@later
sprint   none    before  | missing | out-none@before | out-none@before
sprint   none    tip     | missing | out-none@tip | out-none@tip
sprint   none    other   | missing | no-commit | no-commit
sprint   none    made-up | missing | no-commit | no-commit
sprint   none    short   | missing | rev-human@work | rev-human@work
sprint   none    tag     | missing | rev-human@work | rev-human@work
sprint   none    main    | missing | no-commit | no-commit
sprint   none    empty   | missing | out-none@work | out-none@work
sprint   approve later   | out-tip@later | out-tip@later | out-tip@later
sprint   approve before  | out-tip@before | out-tip@before | out-tip@before
sprint   approve tip     | out-tip@tip | out-tip@tip | out-tip@tip
sprint   approve other   | no-commit | no-commit | no-commit
sprint   approve made-up | no-commit | no-commit | no-commit
sprint   approve short   | rev-agent2@work | rev-agent2@work | rev-agent2@work
sprint   approve tag     | rev-agent2@work | rev-agent2@work | rev-agent2@work
sprint   approve main    | no-commit | no-commit | no-commit
sprint   approve empty   | out-tip@work | out-tip@work | out-tip@work
marathon none    later   | missing | say-why | out-none@later+marathon
marathon none    before  | missing | say-why | out-none@before+marathon
marathon none    tip     | missing | say-why | out-none@tip+marathon
marathon none    other   | missing | no-commit | no-commit
marathon none    made-up | missing | no-commit | no-commit
marathon none    short   | missing | rev-human@work | rev-human@work
marathon none    tag     | missing | rev-human@work | rev-human@work
marathon none    main    | missing | no-commit | no-commit
marathon none    empty   | missing | say-why | out-none@work+marathon
marathon approve later   | out-tip@later | out-tip@later | out-tip@later
marathon approve before  | out-tip@before | out-tip@before | out-tip@before
marathon approve tip     | out-tip@tip | out-tip@tip | out-tip@tip
marathon approve other   | no-commit | no-commit | no-commit
marathon approve made-up | no-commit | no-commit | no-commit
marathon approve short   | rev-agent2@work | rev-agent2@work | rev-agent2@work
marathon approve tag     | rev-agent2@work | rev-agent2@work | rev-agent2@work
marathon approve main    | no-commit | no-commit | no-commit
marathon approve empty   | out-tip@work | out-tip@work | out-tip@work
"""


def parse_cells(text, keys, lines):
    """A table of codes: KEYS words, then one code per line of LINES: {(word, ..., line): code}."""
    cells = {}
    for row in text.strip().splitlines():
        if row.startswith("#"):
            continue
        head, *codes = [part.strip() for part in row.split("|")]
        expect(len(head.split()) == keys and len(codes) == len(lines), "row %s: %d codes" % (head, len(codes)))
        for who, code in zip(lines, codes):
            cells[tuple(head.split()) + (who,)] = code
    return cells


NAMED = parse_cells(NAMED_TEXT, 3, NAMED_LINES)
expect(len(NAMED) == 2 * 2 * len(NAMED_VALUES) * len(NAMED_LINES), "NAMED has every cell: %d" % len(NAMED))


def named_board(r, mode, state):
    """HACK-001 in REVIEW with STATE, squashed on main and main moved past it; a tag on the squash and a branch
    `elsewhere` on the remote, fetched in both clones. Returns (fixture, the squash, {value: what is typed})."""
    f = fx(r, "iot-n-%s-%s" % (mode, state))
    if mode == "marathon":
        marathon(r, f)
    tip = task_in_review(r, f)
    if state == "approve":
        review_as(r, f, tip, "approve")
    seed_pull(r, f)
    head = lambda: r.g(f.seed, "rev-parse", "HEAD").stdout.strip()  # noqa: E731
    before = head()
    seed(r, f, "merge", "--squash", "-q", "origin/" + f.branches[0])
    seed(r, f, "commit", "-q", "-m", "HACK-001: the work (#1)")
    squash = head()
    seed(r, f, "tag", "v-work", squash)
    commit_file(r, f.seed, "docs/later.txt", "landed after the squash\n", "unrelated")
    later = head()
    seed(r, f, "checkout", "-q", "-b", "elsewhere", before)
    commit_file(r, f.seed, "docs/elsewhere.txt", "another branch\n", "another branch's work")
    other = head()
    seed(r, f, "checkout", "-q", "main")
    seed(r, f, "push", "-q", "origin", "main", "elsewhere", "refs/tags/v-work")
    for clone in f.clones:
        r.g(clone, "fetch", "-q", "--tags", "origin")
    made_up = "".join(("0123456789abcdef", "fedcba9876543210", "01234567"))
    return f, squash, {"later": later, "before": before, "tip": tip, "other": other, "made-up": made_up, "short": squash[:7],
                       "tag": "v-work", "main": "main", "empty": ""}


def named_run(r, f, who, value):
    """One line of NAMED_LINES with `--integrated VALUE` (an empty VALUE is typed as "")."""
    if who == "agent":
        return f.hack(1, "integrate", "HACK-001", "--integrated", value, now=1000100, allowed=None)
    line = BARE + ' --integrated "%s"' % value + (' --reason "…"' if "--reason" in who else "")
    return paste(r, f, line, REASON)


def named_observe(r, f, out, who, commits, before, sha7, dec_before, actor=None, refusals=None):
    """The cell's code: a refusal's name, or the record's code, `@` the commit its Merge-Commit holds, and the lines
    of DECISIONS.md (as MATRIX writes them)."""
    text = out.stdout + out.stderr
    rec = fields(record(f, "HACK-001"))
    if rec.get("State") != "INTEGRATED":
        if out.returncode != 3:
            return "rc %d: %s" % (out.returncode, text[-300:])
        line = refusal(text)
        return next((code for code, first in (refusals or NAMED_REFUSALS).items() if line.startswith(first)), "refused: " + line[:200])
    names = {"agent-2": "REVIEWER", "human:boss": "human:NAME", "agent-2@" + sha7: "REVIEWER@SHA"}
    got = {k: names.get(rec[k], rec[k]) for k in ("Reviewer", "Integrated-Outside", "Approval", "Unreviewed") if k in rec}
    code = next((c for c, want in CODE_FIELDS.items() if want == got), "record %s" % got)
    actor = actor or ("agent-2" if who == "agent" else "boss")
    if ("Integrated-Outside" in rec) != (rec.get("Recorded-By") == actor) or ("Integrated-Outside" not in rec and "Recorded-By" in rec):
        code += " !Recorded-By %s" % rec.get("Recorded-By")
    code += "@" + commits.get(rec.get("Merge-Commit"), str(rec.get("Merge-Commit")))
    for line in decisions(f)[dec_before:]:
        if "| merged by boss over the reject of agent-2 | Why: " + REASON in line:
            code += "+reject"
        elif "| recorded INTEGRATED without a review by boss | Why: " + REASON in line:
            code += "+marathon"
        elif "| cancelled task recorded INTEGRATED by boss | Why: " + REASON in line:
            code += "+cancelled"
        else:
            code += "+? " + line
    kept = REASON in r.g(f.remote, "diff", before, "claims").stdout
    if kept != bool(decisions(f)[dec_before:]):
        code += " !the reason is %s" % ("written outside DECISIONS.md" if kept else "missing")
    return code


def named_board_cells(r, mode, state):
    f, squash, values = named_board(r, mode, state)
    before = r.g(f.remote, "rev-parse", "claims").stdout.strip()
    review = fields(f.show("reviews/HACK-001.md")) if "reviews/HACK-001.md" in f.files("reviews/") else {}
    sha7 = review.get("SHA", "")[:7] or "-"
    dec_before = len(decisions(f))
    seen = {}
    for who in NAMED_LINES:
        clone = f.clones[1] if who == "agent" else f.clones[0]
        commits = {sha: name for name, sha in values.items() if len(sha) == 40}
        commits[squash] = "work"
        commits.setdefault(r.g(clone, "rev-parse", "main").stdout.strip(), "local-main")
        for value in NAMED_VALUES:
            out = named_run(r, f, who, values[value])
            seen[(mode, state, value, who)] = (named_observe(r, f, out, who, commits, before, sha7, dec_before), out.stdout + out.stderr)
            r.g(f.remote, "update-ref", "refs/heads/claims", before)
            guard_paste(r, f, "NAMED %s %s %s %s" % (mode, state, value, who), out.stdout + out.stderr, squash, before)
    return seen



# ---- OTHER: a task BLOCKED or CANCELLED whose work reached main (third review: the document named neither) ---------
# HACK-001 claimed by agent-1, two files pushed and landed on main by other commits (test_integrate_unreviewed's
# `landed`), then BLOCKED by its owner (uak log --state BLOCKED) or cancelled (uak release --cancel). Lines: its owner,
# another agent, a human bare and with --reason. Merge-Commit is `landed`: the commit of main that has the tip's tree.
OTHER_LINES = ("owner", "agent", "human", "human --reason")
OTHER_REFUSALS = dict(REFUSALS, **{
    "held": "CONFLICT: HACK-001 is BLOCKED, held by agent-1: only its owner or a human",
    "cancelled-human": "CONFLICT: HACK-001 is CANCELLED, not REVIEW; a human records its merge on main: ",
    "cancelled-why": "CONFLICT: HACK-001 is CANCELLED: say why it is recorded anyway: ",
})
OTHER_TEXT = """
# mode   state     | owner | agent | human | human --reason
sprint   BLOCKED   | out-none@landed | held | out-none@landed | out-none@landed
sprint   CANCELLED | cancelled-human | cancelled-human | cancelled-why | out-none@landed+cancelled
marathon BLOCKED   | marathon-human | held | say-why | out-none@landed+marathon
marathon CANCELLED | cancelled-human | cancelled-human | cancelled-why | out-none@landed+cancelled+marathon
"""


OTHER = parse_cells(OTHER_TEXT, 2, OTHER_LINES)
expect(len(OTHER) == 2 * 2 * len(OTHER_LINES), "OTHER has every cell: %d" % len(OTHER))


def other_board_cells(r, mode, state):
    f = landed(r, "iot-o-%s-%s" % (mode, state))
    commits = {r.g(f.seed, "rev-parse", "HEAD").stdout.strip(): "landed"}
    if state == "BLOCKED":
        f.hack(0, "log", "HACK-001", "--state", "BLOCKED", "waiting on a key", now=1000010)
    else:
        f.hack(0, "release", "HACK-001", "--cancel", "dropped", now=1000010)
    expect(fields(record(f, "HACK-001")).get("State") == state, "the fixture is %s" % state)
    if mode == "marathon":
        marathon(r, f)
    before = r.g(f.remote, "rev-parse", "claims").stdout.strip()
    dec_before = len(decisions(f))
    seen = {}
    for who in OTHER_LINES:
        if who in ("owner", "agent"):
            out = f.hack(0 if who == "owner" else 1, "integrate", "HACK-001", now=1000100, allowed=None)
        else:
            out = paste(r, f, BARE + (' --reason "…"' if "--reason" in who else ""), REASON)
        actor = {"owner": "agent-1", "agent": "agent-2"}.get(who, "boss")
        seen[(mode, state, who)] = (named_observe(r, f, out, who, commits, before, "-", dec_before, actor, OTHER_REFUSALS),
                                    out.stdout + out.stderr)
        r.g(f.remote, "update-ref", "refs/heads/claims", before)
        guard_paste(r, f, "OTHER %s %s %s" % (mode, state, who), out.stdout + out.stderr, next(iter(commits)), before)
    return seen

# ---- UAK-287: the engine's answers now, next to MATRIX, NAMED and OTHER (what PROTOCOL.md says until UAK-310) -------------
# A human's record of a merge with no valid approval of the merged tip names no reviewer: `Approval: none` (or the older
# approval), `Integrated-Outside: yes`, `Unreviewed: yes`, `Recorded-By`; where the human's word replaces the review (no
# approval, a reject) or the owner (BLOCKED by another) it asks `--reason` in sprint too (`say-why-sprint`), written to
# DECISIONS.md (`+marathon` names that line's words, `recorded INTEGRATED without a review by NAME`, in both modes), once
# when a reject's line already holds it in sprint. An approval of an older SHA needs no human in sprint, as for an agent.
# PROTOCOL.md's table and sentences are checked against these (UAK-310), and the engine against them.
MATRIX_ENGINE_TEXT = """
# mode   review  merged as    | agent | agent --integrated | human | human --reason | human --integrated | human --integrated --reason
sprint   none    merge        | missing | missing | say-why-sprint | out-none+marathon | say-why-sprint | out-none+marathon
sprint   none    squash-tip   | missing | missing | say-why-sprint | out-none+marathon | say-why-sprint | out-none+marathon
sprint   none    squash-moved | missing | missing | say-why-sprint | out-none+marathon | say-why-sprint | out-none+marathon
sprint   none    unmerged     | not-on-main | not-on-main | not-on-main | not-on-main | not-on-main | not-on-main
sprint   reject  merge        | rejected | rejected | reject-why | out-none+reject | reject-why | out-none+reject
sprint   reject  squash-tip   | rejected | rejected | reject-why | out-none+reject | reject-why | out-none+reject
sprint   reject  squash-moved | rejected | rejected | reject-why | out-none+reject | reject-why | out-none+reject
sprint   reject  unmerged     | not-on-main | not-on-main | reject-why | not-on-main | reject-why | not-on-main
sprint   older   merge        | out-older | out-older | out-older | out-older | out-older | out-older
sprint   older   squash-tip   | out-older | out-older | out-older | out-older | out-older | out-older
sprint   older   squash-moved | out-older | out-older | out-older | out-older | out-older | out-older
sprint   older   unmerged     | not-on-main | not-on-main | not-on-main | not-on-main | not-on-main | not-on-main
sprint   approve merge        | rev-agent2 | rev-agent2 | rev-agent2 | rev-agent2 | rev-agent2 | rev-agent2
sprint   approve squash-tip   | rev-agent2 | rev-agent2 | rev-agent2 | rev-agent2 | rev-agent2 | rev-agent2
sprint   approve squash-moved | out-tip | rev-agent2 | out-tip | out-tip | rev-agent2 | rev-agent2
sprint   approve unmerged     | not-on-main | not-on-main | not-on-main | not-on-main | not-on-main | not-on-main
marathon none    merge        | missing | missing | say-why | out-none+marathon | say-why | out-none+marathon
marathon none    squash-tip   | missing | missing | say-why | out-none+marathon | say-why | out-none+marathon
marathon none    squash-moved | missing | missing | say-why | out-none+marathon | say-why | out-none+marathon
marathon none    unmerged     | not-on-main | not-on-main | not-on-main | not-on-main | not-on-main | not-on-main
marathon reject  merge        | rejected | rejected | reject-why | out-none+reject+marathon | reject-why | out-none+reject+marathon
marathon reject  squash-tip   | rejected | rejected | reject-why | out-none+reject+marathon | reject-why | out-none+reject+marathon
marathon reject  squash-moved | rejected | rejected | reject-why | out-none+reject+marathon | reject-why | out-none+reject+marathon
marathon reject  unmerged     | not-on-main | not-on-main | reject-why | not-on-main | reject-why | not-on-main
marathon older   merge        | marathon-human | marathon-human | say-why | out-older+marathon | say-why | out-older+marathon
marathon older   squash-tip   | marathon-human | marathon-human | say-why | out-older+marathon | say-why | out-older+marathon
marathon older   squash-moved | marathon-human | marathon-human | say-why | out-older+marathon | say-why | out-older+marathon
marathon older   unmerged     | not-on-main | not-on-main | not-on-main | not-on-main | not-on-main | not-on-main
marathon approve merge        | rev-agent2 | rev-agent2 | rev-agent2 | rev-agent2 | rev-agent2 | rev-agent2
marathon approve squash-tip   | rev-agent2 | rev-agent2 | rev-agent2 | rev-agent2 | rev-agent2 | rev-agent2
marathon approve squash-moved | out-tip | rev-agent2 | out-tip | out-tip | rev-agent2 | rev-agent2
marathon approve unmerged     | not-on-main | not-on-main | not-on-main | not-on-main | not-on-main | not-on-main
"""
MATRIX_ENGINE = parse_cells(MATRIX_ENGINE_TEXT, 3, LINES)
expect(set(MATRIX_ENGINE) == set(MATRIX), "MATRIX_ENGINE has every cell of MATRIX: %d" % len(MATRIX_ENGINE))
NAMED_ENGINE = {**NAMED, **{
    (mode, "none", value, who): (("say-why-sprint" if mode == "sprint" else "say-why") if who == "human" else
                                 "out-none@%s+marathon" % ("work" if value in ("short", "tag", "empty") else value))
    for mode in MODES for value in ("later", "before", "tip", "short", "tag", "empty") for who in ("human", "human --reason")}}
OTHER_ENGINE = {**OTHER, ("sprint", "BLOCKED", "human"): "say-why-sprint",
                ("sprint", "BLOCKED", "human --reason"): "out-none@landed+marathon"}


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
    "`UAK_HUMAN=NAME UAK_AGENT= bash .uak/bin/uak integrate ID --reason \"…\"` (write why in place of …)",
    # changed_again_after_it_landed backs this one in the four reviews of the tip and both modes.
    "for work not on the base the refusal prints no such line, and for a task in REVIEW it prints `uak integrate ID "
    "--integrated COMMIT` (COMMIT replaced by the commit that merged it, for a file the base changed again after it "
    "landed) only when the tip has a valid approval, and otherwise says that the tip needs a review first or a human's "
    "decision.",
    # UAK-310: the engine's answers of UAK-287 (MATRIX_ENGINE): no reviewer is named where the tip has no valid approval.
    # The one path apart (integrate_approved_ancestor) is told after it and held by test_docs_v70_rules (EXTRA_ENGINE).
    "work with no valid approval of the merged tip names no reviewer, save on the one path of `integrate_approved_ancestor` "
    "told below. Whether the base proves it (a merge commit of the branch, a squash nothing has followed yet, or a commit "
    "named with `--integrated` that holds the work) or only the tip's own diff does, the record says `Integrated-Outside: "
    "yes`, `Approval: none` (or `REVIEWER@SHA` of an approval on record that is not valid for the merged tip, such as one "
    "of an older SHA), `Unreviewed: yes` and `Recorded-By: NAME`, and never a `Reviewer` field",
    "A record with `Integrated-Outside: yes` also says who ran it: `Recorded-By: NAME`",
    # NAMED backs these (NAMED_CLASS names each value's class as they do).
    "A commit named with `--integrated` holds the work when it is in the base's history and either the branch tip is in "
    "its history or its tree is its parent's tree with every file the task changed (from its `Task-Base` to the tip) as "
    "the tip has it, and it changes one of those files (`integrated_check`; with `Review-Mode: gh` it must also be the PR's "
    "merge commit on GitHub); its short SHA or a tag on it is the same commit.",
    "Any other commit integrate can read (a later commit of the base, one before the work, a commit of the task's branch "
    "that is not on the base) proves nothing: the base is then read by the tip's own diff, as with no `--integrated`, and "
    "the record is that row's, but its `Merge-Commit` holds the commit that was named: `Merge-Commit` can name a commit "
    "that is not the work (the engine's behaviour, kept).",
    "A value that is no commit integrate fetched (the base's history and the tags on it, the task's branch, the claims "
    "branch), such as another branch's commit, a SHA nobody has or the word `main`, is refused with `COMMIT not in the "
    "remote history of BASE.` (an agent with no valid approval is refused first, as with no `--integrated`). An empty "
    "value is no `--integrated` at all.",
    # the_refusal_prints_the_humans_whole_command's changed_again_after_it_landed backs this one.
    "A file the base changed again after the work landed no longer reads so: that work counts as not on the base, and a "
    "task in REVIEW is then recorded only by naming the commit that merged it with `--integrated`.",
    # OTHER (and verdicts_and_first_words_are_unchanged for CLAIMED and never claimed) backs this one.
    # test_docs_v70_rules (EXTRA_ENGINE) backs the tasks whose tip has a valid approval and the tasks not claimed now.
    "a CLAIMED or BLOCKED task is recorded by its owner or by a human, a task not claimed now (`AVAILABLE`: never "
    "claimed, or released) by anyone, and a CANCELLED task only by a human, with `--reason` (written to DECISIONS.md), "
    "in both modes. A record that says `Unreviewed: yes` (no valid approval of the tip) is only a human's in marathon; "
    "there, and in sprint for a human who records a CLAIMED or BLOCKED task, the human gives `--reason` (written to "
    "DECISIONS.md), save for a task not claimed now, where none is asked.",
)
PROVED_CELL = ("the tip in the base's history (a merge commit of the branch), the base's newest commit made of the tip's "
               "changes on its parent (a squash nothing has followed yet), or a commit named with `--integrated` that "
               "holds the work")
# What the sentences above make of each value of NAMED: the commit that holds the work, a commit that proves nothing
# (and no value), or no commit integrate fetched.
NAMED_CLASS = {"short": "proved", "tag": "proved", "later": "content", "before": "content", "tip": "content",
               "empty": "content", "other": "unread", "made-up": "unread", "main": "unread"}


def doc_section(text):
    return text.split("\n## Merged outside uak\n", 1)[-1].split("\n## ", 1)[0] if "\n## Merged outside uak\n" in text else ""


def doc_table(section):
    rows = [[c.strip() for c in line.strip().strip("|").split("|")] for line in section.splitlines()
            if line.startswith("|") and not line.startswith("|---")]
    return (rows[0], rows[1:]) if rows else ([], [])


def doc_cell(cell, mode, reason):
    """What a cell of the table says for this mode and a reason given or not: 'refused', or (the record's fields with their
    placeholders, whether the reason is asked and so kept); or a problem (a str). A reason is asked `in marathon` or `in
    every mode` (UAK-287: a human says why in sprint too, where no valid approval of the tip replaces the review)."""
    m = re.fullmatch(r"sprint: (.+); marathon: (.+)", cell)
    part = (m.group(1) if mode == "sprint" else m.group(2)) if m else cell
    if part == "refused":
        return "refused"
    record_part, _, cond = part.partition("; with `--reason` ")
    if cond not in ("", "in marathon", "in every mode"):
        return "cannot read the condition `%s`" % cond
    fields_ = dict(re.findall(r"`([A-Za-z-]+): ([^`]+)`", record_part))
    if re.sub(r"`[A-Za-z-]+: [^`]+`(, )?", "", record_part):
        return "cannot read the record `%s`" % record_part
    asked = cond == "in every mode" or (cond == "in marathon" and mode == "marathon")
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
    for mode, state, merge, who in MATRIX_ENGINE:
        integ = "--integrated" in who
        base = "absent" if merge == "unmerged" else "proved" if merge in ("merge", "squash-tip") or integ else "content"
        found = [row for row in rows if len(row) == 4 and state in next((v for k, v in STATE_ROWS.items() if row[0] == k), ())
                 and base == next((v for k, v in BASE_ROWS.items() if row[1].startswith(k)), None)]
        if len(found) != 1:
            problems.append("%s: %d rows of the table cover it" % ((mode, state, merge, who), len(found)))
            continue
        says = doc_cell(found[0][2 if who.startswith("agent") else 3], mode, "--reason" in who)
        want = matrix_says(MATRIX_ENGINE[(mode, state, merge, who)])
        if says != want:
            problems.append("%s %s %s %s: the table says %s, the engine %s (%s)"
                            % (mode, state, merge, who, says, want, MATRIX_ENGINE[(mode, state, merge, who)]))
    return problems + named_check(rows) + other_check()


def named_check(rows):
    """NAMED against the table and the sentences on `--integrated`: a value that holds the work is the proved row and its
    Merge-Commit is the work; one that proves nothing is the diff-only row and its Merge-Commit is the value named (no
    value: the commit found); one integrate did not fetch is refused."""
    problems = []
    for row in rows:
        if len(row) == 4 and row[1].startswith("the tip in the base's history") and row[1] != PROVED_CELL:
            problems.append("the proved row %s says `%s`, not `%s`" % (row[0], row[1], PROVED_CELL))
    for (mode, state, value, who), code in NAMED_ENGINE.items():
        cls, (base, dec) = NAMED_CLASS[value], code_parts(code)
        rec, _, at = base.partition("@")
        label = "NAMED %s %s %s %s (%s)" % (mode, state, value, who, code)
        if cls == "unread":
            if rec in CODE_FIELDS:
                problems.append("%s: the document says refused" % label)
            continue
        first = "a valid approval" if state == "approve" else "none, or a reject"
        lead = next(k for k, v in BASE_ROWS.items() if v == cls)
        found = [row for row in rows if len(row) == 4 and row[0] == first and row[1].startswith(lead)]
        if len(found) != 1:
            problems.append("%s: %d rows of the table cover it" % (label, len(found)))
            continue
        says = doc_cell(found[0][2 if who == "agent" else 3], mode, "--reason" in who)
        want = (tuple(sorted(CODE_FIELDS[rec].items())), bool(dec)) if rec in CODE_FIELDS else "refused"
        if says != want:
            problems.append("%s: the table says %s" % (label, says))
        elif rec in CODE_FIELDS and at != ("work" if cls == "proved" or value == "empty" else value):
            problems.append("%s: Merge-Commit holds %s, not what the document says" % (label, at))
    return problems


def other_check():
    """OTHER_ENGINE against the last bullet: a CLAIMED or BLOCKED task is recorded by its owner in sprint and by a human with
    --reason in both modes (written to DECISIONS.md), another agent never; CANCELLED only a human with --reason, written
    to DECISIONS.md, in both modes."""
    problems = []
    for (mode, state, who), code in OTHER_ENGINE.items():
        human, reason = who.startswith("human"), "--reason" in who
        if state == "CANCELLED":
            records, lines = human and reason, ["cancelled"] + (["marathon"] if mode == "marathon" else [])
        else:
            records = (who == "owner" and mode == "sprint") or (human and reason)
            lines = ["marathon"] if human else []
        base, dec = code_parts(code)
        if (base.partition("@")[0] in CODE_FIELDS) != records or (records and dec != lines):
            problems.append("OTHER %s %s %s (%s): the document says %s" % (mode, state, who, code,
                                                                          "recorded, DECISIONS.md %s" % lines if records else "refused"))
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
    """The document's errors of before and their kin, each one a false claim the check must catch (UAK-310: the document of
    after UAK-287; the human's cells say `Unreviewed: yes` and a reason in every mode, and no human is a reviewer)."""
    proved, content = "the tip in the base's history", "the tip's own diff only"
    human_e = "`Integrated-Outside: yes`, `Approval: none`, `Unreviewed: yes`; with `--reason` in every mode |"
    agent_d = ("sprint: `Integrated-Outside: yes`, `Approval: REVIEWER@SHA`, `Unreviewed: yes`; marathon: refused |"
               " `Integrated-Outside: yes`, `Approval: REVIEWER@SHA`, `Unreviewed: yes`; with `--reason` in marathon |")
    return [
        ("a human's unreviewed squash main moved past: a reason asked in marathon only",
         table_row(text, "none, or a reject", content, "with `--reason` in every mode", "with `--reason` in marathon")),
        ("a human's merge commit: a reason asked in marathon only",
         table_row(text, "none, or a reject", proved, "with `--reason` in every mode", "with `--reason` in marathon")),
        ("a human's merge commit: no reason asked",
         table_row(text, "none, or a reject", proved, "; with `--reason` in every mode", "")),
        ("an approval of an older SHA: a reason asked in every mode",
         table_row(text, "an approval of an older SHA", content, "with `--reason` in marathon |", "with `--reason` in every mode |")),
        ("an approval of an older SHA: any identity in marathon",
         table_row(text, "an approval of an older SHA", content, agent_d, agent_d.replace("sprint: ", "", 1).replace("; marathon: refused", "", 1))),
        ("a human's merge commit: the human is the reviewer",
         table_row(text, "none, or a reject", proved, human_e, "`Reviewer: human:NAME`; with `--reason` over a reject |")),
        ("a human's merge commit: Integrated-Outside: yes missing",
         table_row(text, "none, or a reject", proved, "`Integrated-Outside: yes`, `Approval: none`", "`Approval: none`")),
        ("a human's unreviewed squash: no Unreviewed",
         table_row(text, "none, or a reject", content, "`Approval: none`, `Unreviewed: yes`", "`Approval: none`")),
        ("a human's squash: the old reason words",
         table_row(text, "none, or a reject", content, "with `--reason` in every mode", "with `--reason` in marathon and over a reject")),
        ("a human's merge commit with no review: the reviewer again",
         text.replace("and never a `Reviewer` field", "and a `Reviewer: human:NAME` for a merge commit", 1)),
        ("the printed line: --reason in marathon only",
         text.replace("`UAK_HUMAN=NAME UAK_AGENT= bash .uak/bin/uak integrate ID --reason \"…\"` (write why in place of …)",
                      "`UAK_HUMAN=NAME UAK_AGENT= bash .uak/bin/uak integrate ID`, plus `--reason \"…\"` in marathon (write why in place of …)", 1)),
        # Third review: the two sentences it found false, and their kin.
        ("any commit the human names", text.replace("or a commit named with `--integrated` that holds the work)",
                                                    "or any commit the human names with `--integrated`)", 1)),
        ("Merge-Commit is the work's commit", text.replace(
            "but its `Merge-Commit` holds the commit that was named: `Merge-Commit` can name a commit that is not the work",
            "and its `Merge-Commit` is the work's commit", 1)),
        ("the table: the commit named", text.replace("or a commit named with `--integrated` that holds the work |",
                                                     "or the commit named with `--integrated` |")),
        ("a commit before the work proves it", text.replace("(a later commit of the base, one before the work, ",
                                                            "(a later commit of the base, ", 1)),
        ("a CANCELLED task by its owner", text.replace("a CANCELLED task only by a human, with `--reason`",
                                                       "a CANCELLED task by its owner or a human, with `--reason`", 1)),
        ("a BLOCKED task by nobody", text.replace("a CLAIMED or BLOCKED task", "a CLAIMED task", 1)),
        ("a BLOCKED task of another owner by a human with no reason in sprint", text.replace(
            "there, and in sprint for a human who records a CLAIMED or BLOCKED task, the human gives", "there the human gives", 1)),
        ("a BLOCKED task by its owner in marathon", text.replace("is only a human's in marathon;",
                                                                 "is a human's or its owner's in marathon;", 1)),
    ]


def protocol_matches_the_engine_for_review_without_approval(r):
    text = (r.package / ".uak/docs/PROTOCOL.md").read_text(encoding="utf-8")
    problems = doc_check(text)
    expect(not problems, "PROTOCOL.md, ## Merged outside uak, against MATRIX:\n" + "\n".join(problems[:40]))
    for label, mutated in mutations(text):
        expect(mutated != text and doc_check(mutated), "a document that says %s is caught" % label)
    for old in ("a task in REVIEW or not yet claimed by any identity", "no reason asked in marathon", "any commit the human names", "recorded as its reviewer, `Reviewer: human:NAME`",
                "a CLAIMED task is recorded by its owner or a human, a task not yet claimed"):
        expect(old not in text, "PROTOCOL.md no longer says: " + old)
    seen = engine_matrix(r)
    expect(len(seen) == (len(WINDOWS_BOARDS) * len(MERGES) * len(LINES) if os.name == "nt" else len(MATRIX)), "cells built: %d" % len(seen))
    bad = ["%s %s %s %s: MATRIX_ENGINE %s, the engine %s\n    %s" % (*cell, MATRIX_ENGINE[cell], seen[cell][0], seen[cell][1][-300:].replace("\n", " | "))
           for cell in MATRIX_ENGINE if cell in seen and seen[cell][0] != MATRIX_ENGINE[cell]]
    expect(not bad, "%d of %d cells differ from MATRIX:\n%s" % (len(bad), len(seen), "\n".join(bad[:30])))
    return "the table agrees with %d + %d + %d cells, %d mutations caught, the engine agrees with the %d cells of MATRIX run" % (
        len(MATRIX), len(NAMED), len(OTHER), len(mutations(text)), len(seen))


# ---- The printed line ---------------------------------------------------------------------------------------------
def the_refusal_prints_the_humans_whole_command(r):
    printed = []

    def matrix_refusals():
        """Every refusal of an agent in MATRIX that a human can record prints that human's line, and it records."""
        seen = engine_matrix(r)
        bad = []
        for (mode, state, merge, who), code in MATRIX_ENGINE.items():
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
            want, human = WITH_REASON, "human --reason"  # UAK-287: a human says why in every mode
            if lines != [want]:
                bad.append("%s: the line %s, not [%s]: %s" % (label, lines, want, refusal(text)))
            elif code_parts(MATRIX_ENGINE[(mode, state, merge, human)])[0] not in CODE_FIELDS or seen[(mode, state, merge, human)][0] != MATRIX_ENGINE[(mode, state, merge, human)]:
                bad.append("%s: the line pasted (%s) does not record: %s" % (label, human, seen[(mode, state, merge, human)][0]))
            printed.append(label)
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
        expect(out.returncode != 0 and lines == [WITH_REASON], "no merge commit found: the line with --reason: " + out.stdout + out.stderr)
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

    def changed_again_after_it_landed():
        """Main changed the work's file after the squash: no content proof, only the squash named with --integrated
        records it. Round 4 printed that line in every review of the tip, and a human who pasted it with no valid
        approval was recorded as the reviewer of code nobody reviewed (fourth review of UAK-260). Now: with a valid
        approval the line, which an author and a human paste with the commit the printed git log lists, crediting the
        reviewer; with none, an approval of an older SHA or a reject, no `--integrated` at all. Both modes. A CLAIMED task
        gets no such way."""
        head = ("Not on main either: src/one.txt is not on main as the task branch has it: the work did not land, or main "
                "changed it again after it landed. Changed again: ")
        tail = ". Not landed: uak merge lands it once approved"
        approved = ("uak integrate HACK-001 --integrated COMMIT, with COMMIT replaced by the commit of main that merged it "
                    "(git log --oneline --first-parent origin/main -- src/one.txt lists it after a git fetch); any identity runs it and the "
                    "record credits the reviewer of the tip")
        unapproved = ("the tip has no valid approval, so it needs a review first (uak review HACK-001 by a reviewer other "
                      "than its author) or a human's decision (Merged outside uak in .uak/docs/PROTOCOL.md says what a "
                      "human's record means)")

        def board(mode_state):
            mode, state = mode_state
            label = "changed again, %s, %s" % (mode, state)
            f = fx(r, "iot-line-changed-%s-%s" % (mode, state))
            if mode == "marathon":
                marathon(r, f)
            tip = task_in_review(r, f)
            if state != "none":
                review_as(r, f, tip, "reject" if state == "reject" else "approve")
            if state == "older":
                commit_file(r, f.worktrees[0], "src/one.txt", "changed after the approval\n", "HACK-001: more")
                r.g(f.worktrees[0], "push", "-q", "origin", f.branches[0])
            squash_into_main(r, f, f.branches[0], msg="HACK-001: the work (#1)", also=("src/one.txt", "changed again\n"))
            squash = r.g(f.seed, "rev-parse", "HEAD~1").stdout.strip()
            claims = r.g(f.remote, "rev-parse", "claims").stdout.strip()
            dec = len(decisions(f))
            want = head + (approved if state == "approve" else unapproved) + tail
            for who, out in (("an agent", integrate(f)), ("a human", as_human(r, f, "--reason", REASON))):
                text = out.stdout + out.stderr
                guard_paste(r, f, "%s, %s" % (label, who), text, squash, claims)  # first: it judges any text
                expect(out.returncode == 3 and refusal(text).endswith(want) and "record it as a human" not in text
                       and (state == "approve" or "--integrated" not in text),
                       "%s, %s: the ending %s, and `--integrated` only with a valid approval: %s" % (label, who, want, refusal(text)))
            if state != "approve":
                return
            # The line as printed, COMMIT replaced by the commit the printed git log lists for the squash (its short SHA).
            r.g(f.clones[0], "fetch", "-q", "origin")
            log = r.g(f.clones[0], "log", "--oneline", "--first-parent", "origin/main", "--", "src/one.txt").stdout.splitlines()
            short = next((line.split()[0] for line in log if line.endswith(" HACK-001: the work (#1)")), "")
            expect(short and squash.startswith(short), "%s: the printed git log lists the squash: %s" % (label, log))
            words = approved.split(",")[0].replace("COMMIT", short).split()[1:]
            for who, run in (("its author", lambda: f.hack(0, *words, now=1000100, allowed=None)),
                             ("a human", lambda: as_human(r, f, *words[2:]))):
                out = run()
                rec = fields(record(f, "HACK-001"))
                expect(out.returncode == 0 and rec.get("State") == "INTEGRATED" and rec.get("Reviewer") == "agent-2"
                       and rec.get("Merge-Commit") == squash and not {"Unreviewed", "Integrated-Outside", "Approval", "Recorded-By"} & set(rec)
                       and len(decisions(f)) == dec,
                       "%s, the line pasted by %s: the record credits agent-2, all of it: %s %s %s"
                       % (label, who, out.stdout + out.stderr, rec, decisions(f)))
                r.g(f.remote, "update-ref", "refs/heads/claims", claims)

        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(board, [(mode, state) for mode in MODES for state in STATES]))
        g = landed(r, "iot-line-changed-claimed")
        seed_pull(r, g)
        commit_file(r, g.seed, "src/one.txt", "changed again\n", "unrelated")
        seed(r, g, "push", "-q", "origin", "main")
        for who, out in (("its owner", integrate(g, agent=0)), ("a human", as_human(r, g, "--reason", "why"))):
            line = refusal(out.stdout + out.stderr)
            expect(out.returncode == 3 and line == "CONFLICT: src/one.txt is not on main as the task branch has it: the "
                   "work did not land, or main changed it again after it landed",
                   "CLAIMED, changed again, %s: refused with no way that does not exist: %s" % (who, line))

    def one(case):
        try:
            case()
            return None
        except Exception as exc:  # noqa: BLE001
            return str(exc)
    # The cases run while MATRIX is built (matrix_refusals waits for it), not after it. Windows does not run
    # changed_again_after_it_landed (third review; the file's 300 s there): it checks words of the shell, not the system's.
    cases = [no_merge_commit, marathon_human_refusals, marathon_claimed_owner]
    if os.name != "nt":
        cases.append(changed_again_after_it_landed)
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(cases) + 1) as pool:
        bad = [e for e in pool.map(one, [matrix_refusals] + cases) if e]
    # The guard over every refusal built here (MATRIX and changed_again_after_it_landed; those of NAMED and OTHER: the rows file).
    engine_matrix(r)
    bad += [g for g in _GUARD if g]
    expect(os.name == "nt" or len(_GUARD) >= 4, "the guard pasted the `--integrated` lines: %d" % len(_GUARD))
    expect(not bad, "\n".join(bad))
    return "%d refusals of MATRIX print the line and it records; %d more cases pasted; %d `--integrated` lines pasted by the guard" % (
        len(printed), len(cases), len(_GUARD))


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


TESTS = [the_refusal_prints_the_humans_whole_command, protocol_matches_the_engine_for_review_without_approval]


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
