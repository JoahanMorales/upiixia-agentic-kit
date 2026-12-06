#!/usr/bin/env python3
"""UAK-310: PROTOCOL.md, AGENTS.md and WHY.md say what v7.0 does, held to the code and not to themselves.

Review of UAK-260 (2026-12-03): after UAK-287 the bullets of PROTOCOL.md on work merged outside the gate still said that a
human who records a proved merge is its reviewer, rule 8 of AGENTS.md said "any agent runs `uak integrate ID`" with no
condition, and WHY.md said "anyone may record it". Every sentence below is read from a file of the kit (the registry, the
engine's libraries, the stats and doctor commands), never pasted a second time as the expected value.

  - protocol_says_what_integrate_records: the table of "Merged outside uak" against the engine's own tables (UAK-260's
    doc_check, which test_integrate_outside_truth runs the engine against); the sentence on what integrate writes to
    DECISIONS.md run as a rule on every row the engine was run on (those tables and EXTRA_ENGINE), with the two wordings
    rejected in review and mutations of it caught by their words and by the rows they contradict; each sentence on what integrate records
    (UAK-287), who reviews it after the merge (UAK-288), how it is offered and asked (UAK-289) and where it is counted
    (UAK-290) against the code that does it: every field, function, command and printed line the document names is in the
    code, and a document with one of them changed is caught (mutations);
  - agents_rule_says_the_condition: the words of the condition are the registry's (the `integrate` row of commands.tsv,
    UAK-294); rule 8 of AGENTS.md and the `uak integrate` row of WHY.md say them, and AGENTS.md stays within the budget
    `uak lint` checks (its own lines and words, read from lint.sh);
  - why_has_a_row_per_v70_rule: WHY.md has one row for each rule of v7.0 that AGENTS.md rule 4 of the kit's repository
    asks for, citing its task and an incident with a date, and the thing it names exists in the code.
Text checks only: no engine run (test_integrate_outside_truth runs the engine). Standard library only."""
import argparse
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from test_hack import expect  # noqa: E402
from test_integrate_outside_truth import (CODE_FIELDS, MATRIX_ENGINE, NAMED_ENGINE, OTHER_ENGINE, code_parts, doc_check,  # noqa: E402
                                          doc_section)

DATE = re.compile(r"20\d\d-\d\d-\d\d")


class Pkg:
    def __init__(self, package):
        self.package = package.resolve()
        self.bin = self.package / ".uak/bin"

    def read(self, rel):
        """A file of the package as text: bytes decoded as UTF-8, line ends made LF (a Windows checkout may hold CRLF)."""
        data = (self.package / rel).read_bytes().decode("utf-8")
        return data.replace("\r\n", "\n")

    def lib(self):
        """Every shell and Python file of the engine, by its name with `/` on every system (Windows paths use `\\`): the
        code the documents are held to."""
        out = {}
        for path in sorted(self.bin.rglob("*")):
            if path.is_file() and "__pycache__" not in path.parts and path.suffix in ("", ".sh", ".py", ".tsv"):
                try:
                    out[path.relative_to(self.bin).as_posix()] = path.read_bytes().decode("utf-8").replace("\r\n", "\n")
                except UnicodeDecodeError:
                    pass
        expect("lib/done.sh" in out and "guard" in out and "lib/commands.tsv" in out,
               "the engine's files are read: %s" % sorted(out)[:5])
        return out


def one_line(text):
    return " ".join(text.split())


def registry_row(pkg, name):
    """The registry's row of a command: (the first line of its usage text, the rest after three spaces)."""
    rows = [line.split("\t") for line in pkg.read(".uak/bin/lib/commands.tsv").splitlines() if line and not line.startswith("#")]
    found = [row for row in rows if row[0] == name and len(row) >= 6 and row[5].strip().startswith(name + " ID")]
    expect(len(found) == 1, "the registry has one usage row for %s: %d" % (name, len(found)))
    return found[0][5]


def condition(pkg):
    """UAK-294's words, from the registry: who records a task merged outside the gate."""
    usage = registry_row(pkg, "integrate")
    m = re.search(r"(an agent records it when the merged commit has an approval, otherwise a human, with --reason)", usage)
    expect(m, "the integrate row of the registry says the condition: %s" % usage)
    return m.group(1)


_DEFINED = {}


def defined(code, name):
    """NAME is a function of the engine (a shell function or a Python def); the names are read once per reading of the code."""
    if id(code) not in _DEFINED:
        names = set()
        for text in code.values():
            for shell, py in re.findall(r"^\s*(?:([A-Za-z_][A-Za-z0-9_]*)\(\)|def ([A-Za-z_][A-Za-z0-9_]*)\()", text, re.M):
                names.add(shell or py)
        _DEFINED.clear()
        _DEFINED[id(code)] = (code, names)
    return name in _DEFINED[id(code)][1]


def printed(code, fragment):
    """FRAGMENT is in the file that prints it (by name), once the quoting of the shell is looked through."""
    return any(fragment in text for text in code.values())


# ---- PROTOCOL.md ------------------------------------------------------------------------------------------------------
FIELDS_RECORDED = ("Unreviewed", "Integrated-Outside", "Recorded-By", "Approval")
# What the document says in words, and the code that must hold it: (a fragment of the document, a fragment of the code).
# The fragments of the code are the engine's own printed words or names; the document is the other half of each pair.
PROTOCOL_FACTS = (
    # UAK-287 (done.sh): what every path records, who may, the reason.
    ("`Integrated-Outside: yes`, `Approval: none` (or `REVIEWER@SHA` of an approval on record that is not valid for the merged tip, "
     "such as one of an older SHA), `Unreviewed: yes` and `Recorded-By: NAME`",
     'put "$RECORD" Integrated-Outside yes; put "$RECORD" Approval "$approval"; put "$RECORD" Recorded-By "$AGENT"'),
    ("and never a `Reviewer` field", 'put "$RECORD" Reviewer "$APPROVED_BY"'),
    ("`integrate_human_only`", "integrate_human_only() {"),
    ("gives `--reason` in every mode", "say why $ID is recorded without a review"),
    # DECISIONS_DOC (below) is the sentence on DECISIONS.md, held to the engine's rows; these pin its words to the code.
    ("`recorded INTEGRATED without a review by NAME`", "recorded INTEGRATED without a review by $HUMAN"),
    ("`merged by NAME over the reject of R`", "merged by $HUMAN over the reject of $RM_REJECTER"),
    ("`cancelled task recorded INTEGRATED by NAME`", "cancelled task recorded INTEGRATED by $HUMAN"),
    ("`Why: The task's own diff is on BASE` whatever reason was given (`integrate_new_record`)", "WHY_TEXT=\"The task's own diff is on $BASE\""),
    ("save where none is asked: a task held by another owner (CLAIMED or BLOCKED) whose tip has a valid approval, and a task not claimed now (`AVAILABLE`)",
     "[ \"$unreviewed\" != yes ] || integrate_unreviewed_record \"$word\""),
    ("`integrate_approved_ancestor`", "integrate_approved_ancestor() {"),
    ("so it carries both", "[ -z \"${INT_UNREVIEWED:-}\" ] || unreviewed=yes"),
    ("when N is not 0; `uak metrics`", '[ "${N:-0}" -eq 0 ] ||'),
    # UAK-288 (review-merge.sh): the review after the merge.
    ("`review_after_merge`", "review_after_merge() {"),
    ("`Reviewed-After-Merge: approve by NAME at SHA (TIME)`", 'line="$v by $AGENT at $sha7 ($NOW)"'),
    ("`; cause C; follow-up ID`", 'line="$line${REVIEW_CAUSE:+; cause $REVIEW_CAUSE}"'),
    ("`; no follow-up (Plan-Channel is not claims)`", "; no follow-up (Plan-Channel is not claims)"),
    ("A second verdict is refused", "was already reviewed after the merge"),
    ("`uak followup ID --title TEXT`", "uak followup $ID --title TEXT"),
    # UAK-289 (messages.sh, uak-coordination): offered and asked.
    ("`msg_pick_reviewer`", "msg_pick_reviewer"),
    ("naming the commit that landed (the record's `Task-Tip`)", '[ "$unreviewed" != yes ] || msg_offer_after_merge "$tip"'),
    ("of those whose last `review` message names that agent the oldest, else the oldest of all", '$5 == "review" { to[$6] = $4 }'),
    ("a registered reviewer that holds no claim", '[ -f "$TX/roles/reviewers/$AGENT.md" ]'),
    ("`Review after the merge: ID (merged without a review at SHA): /uak-review ID`",
     "Review after the merge: ${coord_ram%% *} (merged without a review at ${coord_ram#* }): /uak-review ${coord_ram%% *}"),
    ("`uak msg NAME --kind review --task ID \"…\"`", "uak msg NAME --kind review --task $MSG_TASK"),
    ("the reviewer must be another identity than the author", "the reviewer must be another identity than the author"),
    # UAK-290 (status.sh, stats, doctor, metrics.py): where it is counted.
    ("`Merged without a review, not yet reviewed after: N (IDs…)`", "Merged without a review, not yet reviewed after: $rd_n ($rd_list)"),
    ("`not yet reviewed after the merge: N (IDs…)`", "not yet reviewed after the merge: %d%s"),
    ("`unreviewed_open`", '"unreviewed_open"'),
    ("`reviewed_after`", '"reviewed_after"'),
    ("tasks merged without a review have not been reviewed after the merge", "tasks merged without a review have"),
)


# ---- What integrate writes to DECISIONS.md, held to the engine's behaviour (third author of UAK-310) ---------------------
# Two rejects of UAK-310 were one sentence on DECISIONS.md, each true in the branch of the code its author read and false in
# a state nobody ran: "written once" (marathon over a reject writes two lines), then "in sprint one line ... in marathon the
# first line in every case" (a CANCELLED task writes its own line). The sentence is now the rule of the code, and the test
# runs that rule (doc_decisions) on every row the engine was run on: MATRIX_ENGINE, NAMED_ENGINE and OTHER_ENGINE (which
# test_integrate_outside_truth and test_integrate_outside_rows build on the engine) and EXTRA_ENGINE (the states those
# tables lack). A wording put back in its place fails twice: its words are not the document's, and the rule it states
# (DECISIONS_MUTATIONS) disagrees with a row of the engine.
DECISIONS_DOC = (
    "What reaches DECISIONS.md (`integrate_normal`, `integrate_mutate`, `integrate_unreviewed_record`): only a human's record "
    "writes there, at most one line of each kind, in this order: `merged by NAME over the reject of R` when a reject of the "
    "tip stands (a task in REVIEW; R is told), `cancelled task recorded INTEGRATED by NAME` for a CANCELLED task, then "
    "`recorded INTEGRATED without a review by NAME` when the record says `Unreviewed: yes`, in marathon always, in sprint "
    "only where a human's word replaces a review or an owner and neither line before it was written.")
DECISIONS_WHY = ("Each line ends with `Why: ` and the reason given, save for a task not claimed now, whose line says `Why: The "
                 "task's own diff is on BASE` whatever reason was given (`integrate_new_record`).")
# The three lines, as the rows of the engine name them (+reject, +cancelled, +marathon), and the code that writes each one
# and decides when: every append to DECISIONS.md between integrate_normal and the end of integrate_mutate is one of these.
LINES_CODE = {
    "reject": ("merged by $HUMAN over the reject of $RM_REJECTER", ("if rm_standing_reject; then", "INT_DEC=reject")),
    "cancelled": ("cancelled task recorded INTEGRATED by $HUMAN", ("CANCELLED)", "word=yes INT_DEC=cancelled")),
    "marathon": ("recorded INTEGRATED without a review by $HUMAN",
                 ('if [ -n "$marathon" ] || { [ "$1" = yes ] && [ -z "${INT_DEC:-}" ]; }; then',
                  '[ "$unreviewed" != yes ] || integrate_unreviewed_record "$word"')),
}
# EXTRA_ENGINE: the engine's answers in the states MATRIX, NAMED and OTHER lack, run on 2026-12-05 on the kit of this task
# with the fixtures of test_integrate_outside and test_integrate_unreviewed (each case built, then its owner agent-1,
# another agent agent-2, a human bare and a human with --reason, claims put back after each). Not run here (text checks
# only). Codes as MATRIX's (CODE_FIELDS; rev-unrev: `Reviewer` and `Unreviewed: yes`); a refusal by its kind; `!own`: the
# line's Why is the engine's own text, not the reason given.
EXTRA_CASES = {  # case: (state, review of the tip, one matching file)
    "reject-of-an-older-sha": ("REVIEW", "reject-old", False), "ancestor": ("REVIEW", "ancestor", False),
    "ancestor-mixed": ("REVIEW", "ancestor", False), "claimed": ("CLAIMED", "none", False),
    "claimed-one-file": ("CLAIMED", "none", True), "claimed-older": ("CLAIMED", "older", False),
    "claimed-approved": ("CLAIMED", "approve", False), "blocked-approved": ("BLOCKED", "approve", False),
    "cancelled-approved": ("CANCELLED", "approve", False), "available-merged": ("AVAILABLE", "none", False),
    "available-content": ("AVAILABLE", "none", False), "available-one-file": ("AVAILABLE", "none", True),
    "available-released-approved": ("AVAILABLE", "approve", False),
}
EXTRA_TEXT = """
# mode   case                        | owner | agent | human | human --reason
sprint   reject-of-an-older-sha      | rejected | rejected | say-why | out-none+marathon
marathon reject-of-an-older-sha      | rejected | rejected | say-why | out-none+marathon
sprint   ancestor                    | rev-agent2 | rev-agent2 | rev-agent2 | rev-agent2
marathon ancestor                    | rev-agent2 | rev-agent2 | rev-agent2 | rev-agent2
sprint   ancestor-mixed              | rev-unrev | rev-unrev | rev-unrev | rev-unrev
marathon ancestor-mixed              | marathon-human | marathon-human | say-why | rev-unrev+marathon
sprint   claimed                     | out-none | held | say-why | out-none+marathon
marathon claimed                     | marathon-human | held | say-why | out-none+marathon
sprint   claimed-one-file            | one-file | held | say-why | out-none+marathon
marathon claimed-one-file            | one-file | held | say-why | out-none+marathon
sprint   claimed-older               | out-older | held | say-why | out-older+marathon
marathon claimed-older               | marathon-human | held | say-why | out-older+marathon
sprint   claimed-approved            | out-tip | held | out-tip | out-tip
marathon claimed-approved            | out-tip | held | out-tip | out-tip
sprint   blocked-approved            | out-tip | held | out-tip | out-tip
marathon blocked-approved            | out-tip | held | out-tip | out-tip
sprint   cancelled-approved          | cancelled-human | cancelled-human | say-why | out-tip+cancelled
marathon cancelled-approved          | cancelled-human | cancelled-human | say-why | out-tip+cancelled
sprint   available-merged            | out-none | out-none | out-none | out-none
marathon available-merged            | marathon-human | marathon-human | out-none+marathon!own | out-none+marathon!own
sprint   available-content           | out-none | out-none | out-none | out-none
marathon available-content           | marathon-human | marathon-human | out-none+marathon!own | out-none+marathon!own
sprint   available-one-file          | one-file | one-file | out-none+marathon!own | out-none+marathon!own
marathon available-one-file          | one-file | one-file | out-none+marathon!own | out-none+marathon!own
sprint   available-released-approved | out-tip | out-older | out-older | out-older
marathon available-released-approved | out-tip | marathon-human | out-older+marathon!own | out-older+marathon!own
"""
EXTRA_LINES = ("owner", "agent", "human", "human --reason")
RECORDS = dict(CODE_FIELDS, **{"rev-unrev": {"Reviewer": "REVIEWER", "Unreviewed": "yes"}})
ASKS_WHY = ("say-why", "say-why-sprint", "reject-why", "cancelled-why")  # a human bare refused for want of a reason


def extra_engine():
    cells = {}
    for row in EXTRA_TEXT.strip().splitlines():
        if row.startswith("#"):
            continue
        head, *codes = [part.strip() for part in row.split("|")]
        mode, case = head.split()
        expect(case in EXTRA_CASES and len(codes) == len(EXTRA_LINES), "EXTRA row %s" % head)
        cells.update({(mode, case, who): code for who, code in zip(EXTRA_LINES, codes)})
    expect(len(cells) == 2 * len(EXTRA_CASES) * len(EXTRA_LINES), "EXTRA_ENGINE has every cell: %d" % len(cells))
    return cells


_ROWS = []


def engine_rows():
    """Every row the engine was run on: (label, mode, state, review of the tip, one file, who, code). Built once."""
    if _ROWS:
        return _ROWS
    rows = _ROWS
    for (mode, review, merge, who), code in MATRIX_ENGINE.items():
        rows.append(("MATRIX %s %s %s" % (mode, review, merge), mode, "REVIEW", review, False, who, code))
    for (mode, review, value, who), code in NAMED_ENGINE.items():
        rows.append(("NAMED %s %s %s" % (mode, review, value), mode, "REVIEW", review, False, who, code))
    for (mode, state, who), code in OTHER_ENGINE.items():
        rows.append(("OTHER %s %s" % (mode, state), mode, state, "none", False, who, code))
    for (mode, case, who), code in extra_engine().items():
        state, review, one = EXTRA_CASES[case]
        rows.append(("EXTRA %s %s" % (mode, case), mode, state, review, one, who, code))
    return rows


def record_of(code):
    """(the record's fields or None when refused, the lines DECISIONS.md gained, whether their Why is the engine's own)."""
    base, dec = code_parts(code)
    fields = RECORDS.get(base.partition("@")[0])
    return fields, [d.split("!")[0] for d in dec], any("!own" in d for d in dec)


def human_word(state, review, one, human):
    """Where a human's word replaces a review or an owner, as the document lists it: no approval, a reject, a task of
    another owner, a CANCELLED task, one matching file."""
    return human and ((state == "REVIEW" and review in ("none", "reject", "reject-old")) or state in ("CLAIMED", "BLOCKED", "CANCELLED")
                      or (one and review == "none"))


def doc_decisions(mode, state, review, one, human, unreviewed):
    """DECISIONS_DOC as a rule: the lines a recorded row gains, in order."""
    if not human:
        return []
    lines = (["reject"] if state == "REVIEW" and review == "reject" else []) + (["cancelled"] if state == "CANCELLED" else [])
    if unreviewed and (mode == "marathon" or (human_word(state, review, one, human) and not lines)):
        lines.append("marathon")
    return lines


def doc_asks_reason(mode, state, review, one, unreviewed):
    """Whether a human is asked `--reason`, as the bullets say: where a human's word replaces a review or an owner, save a
    task held by another owner whose tip has a valid approval and a task not claimed now; a CANCELLED task always; in
    marathon any record that says `Unreviewed: yes`, save a task not claimed now."""
    if state == "AVAILABLE":
        return False
    word = human_word(state, review, one, True) and not (state in ("CLAIMED", "BLOCKED") and review == "approve")
    return state == "CANCELLED" or word or (mode == "marathon" and unreviewed)


def decisions_problems(rule):
    """Every row of the engine where RULE (mode, state, review, one, human, unreviewed) -> lines disagrees with it."""
    problems = []
    for label, mode, state, review, one, who, code in engine_rows():
        fields, lines, own = record_of(code)
        if fields is None:
            if lines:
                problems.append("%s %s (%s): refused, yet DECISIONS.md gained %s" % (label, who, code, lines))
            continue
        want = rule(mode, state, review, one, who.startswith("human"), fields.get("Unreviewed") == "yes")
        if lines != want:
            problems.append("%s %s (%s): the engine wrote %s, the document says %s" % (label, who, code, lines, want))
        elif lines and own != (state == "AVAILABLE"):
            problems.append("%s %s (%s): the Why of its line is %s" % (label, who, code, "the engine's" if own else "the reason"))
    return problems


def records_problems():
    """The other claims of the bullets on the engine's rows: who is asked a reason, no `Reviewer` without a valid approval
    but on the path of integrate_approved_ancestor (which may carry both), the record of a valid approval of a task not
    in REVIEW, and a record that says `Unreviewed: yes` only a human's in marathon."""
    problems, rows = [], engine_rows()
    by = {(label, who): code for label, _, _, _, _, who, code in rows}
    for label, mode, state, review, one, who, code in rows:
        fields, _, _ = record_of(code)
        if who in ("human", "human --integrated"):
            done = record_of(by.get((label, who + " --reason"), "-"))[0]
            if done is not None:
                asked = record_of(code)[0] is None and code in ASKS_WHY
                if asked != doc_asks_reason(mode, state, review, one, done.get("Unreviewed") == "yes"):
                    problems.append("%s %s (%s): a reason is %s" % (label, who, code, "asked" if asked else "not asked"))
        if fields is None:
            continue
        if "Reviewer" in fields and review not in ("approve", "ancestor"):
            problems.append("%s %s (%s): a Reviewer with no valid approval" % (label, who, code))
        if fields.get("Unreviewed") == "yes" and "Reviewer" in fields and review != "ancestor":
            problems.append("%s %s (%s): Reviewer and Unreviewed off the path of integrate_approved_ancestor" % (label, who, code))
        if state in ("CLAIMED", "BLOCKED", "CANCELLED") and review == "approve" and code_parts(code)[0] != "out-tip":
            problems.append("%s %s (%s): a valid approval of a task not in REVIEW" % (label, who, code))
        if mode == "marathon" and fields.get("Unreviewed") == "yes" and not who.startswith("human"):
            problems.append("%s %s (%s): an agent's record says Unreviewed: yes in marathon" % (label, who, code))
    return problems


def lines_code_problems(code):
    """Each line of DECISIONS.md and its condition are the code's, and integrate appends nothing else there."""
    done = code["lib/done.sh"]
    start, mutate = done.find("integrate_normal() {"), done.find("integrate_mutate() {")
    region = done[start:done.find("\n}\n", mutate)] if start >= 0 and mutate > start else ""
    appends = [line for line in region.splitlines() if '>> "$TX/DECISIONS.md"' in line]
    problems = [] if len(appends) == len(LINES_CODE) else ["integrate appends %d lines to DECISIONS.md, not %d" % (len(appends), len(LINES_CODE))]
    for kind, (words, conds) in LINES_CODE.items():
        if not any(words in line for line in appends):
            problems.append("integrate no longer writes `%s`" % words)
        problems += ["the code no longer decides `%s` by: %s" % (kind, c) for c in conds if c not in region]
    return problems


_ENGINE_PROBLEMS = {}


def engine_problems(pkg, code):
    """The rule of DECISIONS_DOC and the other claims against the engine's rows, and the lines against the code: none of it
    reads the document, so it is worked out once per package."""
    if pkg.package not in _ENGINE_PROBLEMS:
        _ENGINE_PROBLEMS[pkg.package] = decisions_problems(doc_decisions) + records_problems() + lines_code_problems(code)
    return list(_ENGINE_PROBLEMS[pkg.package])


# Wordings a hurried edit writes in place of DECISIONS_DOC, each with the rule it states: the two rejected ones put back,
# and mutations of the cancelled line and of the order.
def _rejected_once(mode, state, review, one, human, unreviewed):
    asked = human and (human_word(state, review, one, human) or (mode == "marathon" and unreviewed))
    return (["reject"] if state == "REVIEW" and review == "reject" else ["marathon"]) if asked and unreviewed else []


def _rejected_by_mode(mode, state, review, one, human, unreviewed):
    if not (human and unreviewed and (human_word(state, review, one, human) or mode == "marathon")):
        return []
    reject = ["reject"] if state == "REVIEW" and review == "reject" else []
    return reject + ["marathon"] if mode == "marathon" else reject or ["marathon"]


DECISIONS_MUTATIONS = (
    ("reject 1 put back: written once",
     "The reason is written to DECISIONS.md once: `recorded INTEGRATED without a review by NAME` or, over a standing reject, "
     "`merged by NAME over the reject of R` (R is told).", _rejected_once),
    ("reject 2 put back: one line in sprint, the first in every case in marathon",
     "The reason is written to DECISIONS.md: in sprint one line, `recorded INTEGRATED without a review by NAME`, or over a "
     "standing reject `merged by NAME over the reject of R` instead (R is told); in marathon the first line is written in "
     "every case, so over a reject both are.", _rejected_by_mode),
    ("no cancelled line", DECISIONS_DOC.replace("`cancelled task recorded INTEGRATED by NAME` for a CANCELLED task, then ", "then "),
     lambda m, s, r, o, h, u: [x for x in doc_decisions(m, s, r, o, h, u) if x != "cancelled"]),
    ("the cancelled line instead of the other in marathon too", DECISIONS_DOC.replace("in marathon always, in sprint only where",
                                                                                      "in either mode only where"),
     lambda m, s, r, o, h, u: doc_decisions("sprint", s, r, o, h, u)),
    ("the cancelled line whenever a human records",
     DECISIONS_DOC.replace("for a CANCELLED task", "whenever a human records"),
     lambda m, s, r, o, h, u: ((["reject"] if s == "REVIEW" and r == "reject" else []) + ["cancelled"] +
                               (["marathon"] if u and m == "marathon" else [])) if h else []),
)


def protocol_problems(pkg, text):
    """Every way the document disagrees with the code (empty when it agrees)."""
    code = pkg.lib()
    section = one_line(doc_section(text))
    problems = list(doc_check(text))
    for doc_fragment, code_fragment in PROTOCOL_FACTS:
        if doc_fragment.replace("`", "") not in section.replace("`", ""):
            problems.append("the document does not say: " + doc_fragment)
        if not printed(code, code_fragment):
            problems.append("the code no longer holds: " + code_fragment)
    for name in re.findall(r"`([a-z_]+_[a-z_]+)`", section):
        if name.startswith(("review_", "integrate_", "msg_")) and not defined(code, name):
            problems.append("the document names a function the engine does not have: " + name)
    for field in FIELDS_RECORDED + ("Reviewed-After-Merge", "Reviewer"):
        if "`%s" % field not in section or not printed(code, field):
            problems.append("the document or the code lacks the field " + field)
    # UAK-290: the places that count the debt are the ones the document names, and each reads the field.
    for place, files in (("digest", ("lib/status.sh",)), ("stats", ("stats",)), ("metrics", ("lib/metrics.py",)), ("doctor", ("doctor",))):
        if "`uak %s`" % place not in section:
            problems.append("the document does not name `uak %s` as a place the debt is counted" % place)
        for rel in files:
            expect(rel in code, "%s is a file of the engine" % rel)
            if "Reviewed-After-Merge" not in code[rel]:
                problems.append("%s does not read Reviewed-After-Merge: the document says it counts the debt" % rel)
    # What reaches DECISIONS.md: the sentence, its rule against the engine's rows, its lines and conditions in the code.
    for sentence in (DECISIONS_DOC, DECISIONS_WHY):
        if sentence.replace("`", "") not in section.replace("`", ""):
            problems.append("the document does not say: " + sentence)
    problems += engine_problems(pkg, code)
    # The words of the condition (UAK-294) are the registry's.
    if condition(pkg) not in section:
        problems.append("the document does not say the condition in the registry's words")
    # The old rule is gone (review of UAK-260).
    for old in ("is recorded as its reviewer, `Reviewer: human:NAME`", "vouching for it as its reviewer", "The engine's old rule",
                "a reject (write why", "with `--reason` over a reject", "with `--reason` in marathon and over a reject"):
        if old in section:
            problems.append("the document still says: " + old)
    return problems


def mutations(text, cond):
    """The false sentences a hurried edit writes, each of which the check must catch."""
    def swap(old, new):
        expect(old in text, "the mutation applies: %s" % old)
        return text.replace(old, new, 1)
    return [
        ("a human is recorded as the reviewer", swap("and never a `Reviewer` field", "and the human is its `Reviewer: human:NAME`")),
        ("no Unreviewed", swap("such as one of an older SHA), `Unreviewed: yes`", "such as one of an older SHA)")),
        ("a reason in marathon only", swap("gives `--reason` in every mode", "gives `--reason` in marathon")),
        ("the reviewer may be the author", swap("the reviewer must be another identity than the author", "the author may review it")),
        ("a second verdict is recorded", swap("A second verdict is refused", "A second verdict replaces the first")),
        ("a reject moves the task back", swap("; cause C; follow-up ID`", "; cause C; the task goes back to REVIEW`")),
        ("a function the engine lacks", swap("`review_after_merge`", "`review_after_the_merge`")),
        ("the debt counted nowhere", swap("`uak doctor`", "`uak garden`")),
        ("a reason asked of a task not claimed now", swap("save for a task not claimed now, where none is asked", "in both modes")),
        ("a mixed ancestor without Unreviewed", swap("so it carries both", "and never Unreviewed")),
        ("a field the engine does not write", swap("`unreviewed_open`", "`unreviewed_now`")),
        ("another condition", swap(cond, cond.replace("a human, with --reason", "any agent"))),
    ]


def protocol_says_what_integrate_records(pkg):
    text = pkg.read(".uak/docs/PROTOCOL.md")
    problems = protocol_problems(pkg, text)
    expect(not problems, "PROTOCOL.md, ## Merged outside uak, against the code:\n" + "\n".join(problems[:40]))
    cond = condition(pkg)
    cases = mutations(text, cond)
    for label, mutated in cases:
        expect(mutated != text and protocol_problems(pkg, mutated), "a document that says %s is caught" % label)
    # Each wording of DECISIONS.md a hurried edit writes: its words are caught, and the rule it states is false on the engine.
    for label, wording, rule_ in DECISIONS_MUTATIONS:
        expect(wording != DECISIONS_DOC and DECISIONS_DOC.replace("`", "") in one_line(text).replace("`", ""), "the mutation applies: " + label)
        flat = one_line(text).replace(one_line(DECISIONS_DOC), one_line(wording), 1)
        expect(flat != one_line(text) and protocol_problems(pkg, flat), "a document that says %s is caught" % label)
        wrong = decisions_problems(rule_)
        expect(wrong, "%s: the rule it states agrees with every row of the engine, so it is no mutation" % label)
    rows = engine_rows()
    return ("%d sentences held to the code, DECISIONS.md held to %d rows of the engine (%d written by a human), the table to the "
            "engine's tables, %d mutations and %d wordings of DECISIONS.md caught" % (
                len(PROTOCOL_FACTS), len(rows), sum(1 for row in rows if record_of(row[6])[1]), len(cases), len(DECISIONS_MUTATIONS)))


# ---- AGENTS.md ----------------------------------------------------------------------------------------------------------
def budget(pkg):
    """The numbers `uak lint` checks, read from lint.sh (the limits) and counted as it counts (awk NR and NF)."""
    m = re.search(r'budget "\$ROOT/AGENTS\.md" (\d+) (\d+)', pkg.read(".uak/bin/lib/lint.sh"))
    expect(m, "lint.sh budgets AGENTS.md")
    body = pkg.read("AGENTS.md")
    return int(m.group(1)), int(m.group(2)), body.count("\n") + (0 if body.endswith("\n") or not body else 1), sum(len(line.split()) for line in body.split("\n"))


def rule(text, section, number):
    block = re.search(r"^## %s\..*?(?=^## )" % section, text, re.M | re.S)
    expect(block, "AGENTS.md has section %s" % section)
    found = re.search(r"^%d\. (.*)$" % number, block.group(0), re.M)
    expect(found, "section %s has a rule %d" % (section, number))
    return found.group(1)


def agents_problems(pkg, text, why):
    cond = condition(pkg)
    problems = []
    r8 = one_line(rule(text, "3", 8))
    if cond not in r8:
        problems.append("rule 8 of section 3 does not say the condition in the registry's words: " + r8[:160])
    if "any agent runs `uak integrate ID`" in r8:
        problems.append("rule 8 still says any agent runs integrate")
    rows = [row for row in why.splitlines() if row.startswith("| `uak integrate`")]
    if len(rows) != 1:
        problems.append("WHY.md has %d rows for `uak integrate`" % len(rows))
    elif cond not in one_line(rows[0]):
        problems.append("the `uak integrate` row of WHY.md does not say the condition in the registry's words")
    elif "anyone may record it" in rows[0]:
        problems.append("the `uak integrate` row of WHY.md still says anyone may record it")
    return problems


def agents_rule_says_the_condition(pkg):
    text, why = pkg.read("AGENTS.md"), pkg.read(".uak/docs/WHY.md")
    problems = agents_problems(pkg, text, why)
    expect(not problems, "\n".join(problems))
    lines_max, words_max, lines, words = budget(pkg)
    expect(lines <= lines_max and words <= words_max, "AGENTS.md is %d lines / %d words (max %d / %d)" % (lines, words, lines_max, words_max))
    cond = condition(pkg)
    for label, bad_text, bad_why in (
            ("rule 8 without the condition", text.replace(cond, "any agent runs `uak integrate ID`", 1), why),
            ("rule 8 with another condition", text.replace(cond, cond.replace("otherwise a human", "otherwise any agent"), 1), why),
            ("WHY: anyone may record it", text, why.replace(cond, "anyone may record it", 1)),
            ("WHY: another condition", text, why.replace(cond, cond.replace("with --reason", "with no reason"), 1))):
        expect((bad_text != text or bad_why != why) and agents_problems(pkg, bad_text, bad_why), "%s is caught" % label)
    return "rule 8 and the WHY row say the registry's condition; AGENTS.md %d/%d lines, %d/%d words; 4 mutations caught" % (
        lines, lines_max, words, words_max)


# ---- WHY.md -------------------------------------------------------------------------------------------------------------
# One row for each new rule of v7.0 (rule 4 of the kit's repository): the words the row's first cell must name, the tasks it
# cites, and the fact of the code that makes the row about something that exists: (file by name or "repo:PATH", fragment).
WHY_ROWS = (
    ("AI lines refused", ("UAK-246", "UAK-247", "UAK-248", "UAK-249"), ("commit-msg", "pre-push", "guard", "CI"),
     (("guard", "commit_text() {"), ("repo:kit/.githooks/commit-msg", "trailers.sh"), ("repo:kit/.uak/settings/settings.sprint.json", "attribution"))),
    ("extend", ("UAK-278",), ("`uak extend ID", "`Extend-Max`"), (("lib/commands.tsv", "extend ID --add ENTRY --why TEXT"), ("lib/plan.sh", "Extend-Max"))),
    ("land", ("UAK-276",), ("`uak land ID",), (("lib/commands.tsv", "land ID --reason TEXT"), ("lib/review-merge.sh", "land_run() {"))),
    ("merge --wait", ("UAK-274",), ("`uak merge ID --wait`",), (("lib/commands.tsv", "merge ID --wait"), ("lib/review-merge.sh", "UAK_MERGE_WAIT_EVERY"))),
    ("docs tier", ("UAK-273",), ("tier `docs`",), (("repo:scripts/ci_select.py", 'return "docs", _docs_why(changed)'),)),
    ("UI-Widths", ("UAK-257",), ("`UI-Widths`",), (("lib/done.sh", "UI-Widths"),)),
    ("review after the merge", ("UAK-287", "UAK-288"), ("`Unreviewed: yes`", "`Reviewed-After-Merge`"),
     (("lib/done.sh", "integrate_human_only() {"), ("lib/review-merge.sh", "review_after_merge() {"))),
    ("offered and counted", ("UAK-289", "UAK-290"), ("`msg_offer_after_merge`", "`uak digest`"),
     (("lib/messages.sh", "msg_offer_after_merge() {"), ("lib/status.sh", "Merged without a review, not yet reviewed after"))),
    ("guard commands", ("UAK-295", "UAK-322", "UAK-324"), ("`UAK_KEEP_AI_LINE`", "`UAK_DIRECT_MAIN`", "2 MiB"),
     (("guard", "assigns UAK_KEEP_AI_LINE"), ("guard", "assigns UAK_DIRECT_MAIN"), ("guard", "this command is too long for the guard to read"))),
    ("prompt block", ("UAK-303",), ("kind", "line", "column"), (("guard", "line %d, column %d"),)),
    ("gate way out", ("UAK-261", "UAK-317"), ("way out", "Needs you"), (("repo:kit/.uak/bin/lib/dash.html", "Needs you"),)),
)


def why_rows(why):
    return [[c.strip() for c in line.strip().strip("|").split("|", 1)] for line in why.splitlines()
            if line.startswith("|") and not line.startswith("|---")]


def why_problems(pkg, why, root):
    code = pkg.lib()
    problems, rows = [], why_rows(why)
    for key, ids, words, facts in WHY_ROWS:
        found = [row for row in rows if len(row) == 2 and all(i in row[0] + " " + row[1] for i in ids)
                 and all(w.lower() in row[0].lower() for w in words[:1])]
        if len(found) != 1:
            problems.append("%s: %d rows of WHY.md name %s with %r in the rule" % (key, len(found), ", ".join(ids), words[0]))
            continue
        rule_cell, why_cell = found[0]
        for word in words:
            if word.lower() not in rule_cell.lower():
                problems.append("%s: the rule cell does not name %s" % (key, word))
        if not DATE.search(why_cell):
            problems.append("%s: the incident has no date (YYYY-MM-DD)" % key)
        if len(why_cell.split()) < 12:
            problems.append("%s: the incident is not told" % key)
        for where, fragment in facts:
            if where.startswith("repo:"):
                path = root / where[5:]
                held = path.is_file() and fragment in path.read_bytes().decode("utf-8", "replace").replace("\r\n", "\n")
            else:
                expect(where in code, "%s is a file of the engine" % where)
                held = fragment in code[where]
            if not held:
                problems.append("%s: %s no longer holds %r, so the row is about nothing" % (key, where, fragment))
    return problems


def why_has_a_row_per_v70_rule(pkg):
    root = HERE.parents[2]
    why = pkg.read(".uak/docs/WHY.md")
    problems = why_problems(pkg, why, root)
    expect(not problems, "WHY.md against the rules of v7.0:\n" + "\n".join(problems[:30]))
    rows = [line for line in why.splitlines() if line.startswith("| ")]
    cases = 0
    for key, ids, words, _ in WHY_ROWS:
        victims = [line for line in rows if ids[0] in line and words[0].lower() in line.split("|")[1].lower()]
        expect(len(victims) == 1, "%s: one row to break: %d" % (key, len(victims)))
        for label, broken in (("the row is missing", why.replace(victims[0] + "\n", "", 1)),
                              ("the incident has no date", why.replace(victims[0], DATE.sub("some day", victims[0]), 1))):
            expect(broken != why and why_problems(pkg, broken, root), "%s: %s is caught" % (key, label))
            cases += 1
    expect("anyone may record it" not in why, "WHY.md no longer says anyone may record it")
    return "%d rules have their row (task, incident, date, the code it is about), %d mutations caught" % (len(WHY_ROWS), cases)


TESTS = [protocol_says_what_integrate_records, agents_rule_says_the_condition, why_has_a_row_per_v70_rule]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=HERE.parents[1])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    pkg, fails = Pkg(args.package), 0
    for test in TESTS:
        if args.case and test.__name__ not in args.case:
            continue
        started = time.monotonic()
        try:
            note = test(pkg)
            print("PASS %s (%s, %.2fs)" % (test.__name__, note, time.monotonic() - started))
        except Exception as exc:  # noqa: BLE001
            fails += 1
            print("FAIL %s (%s)" % (test.__name__, str(exc)[:3000]))
    print("DOCS_V70_RULES_RESULT %s failed=%d" % ("PASS" if not fails else "FAIL", fails))
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
