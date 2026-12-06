#!/usr/bin/env python3
"""UAK-310: PROTOCOL.md, AGENTS.md and WHY.md say what v7.0 does, held to the code and not to themselves.

Review of UAK-260 (2026-12-03): after UAK-287 the bullets of PROTOCOL.md on work merged outside the gate still said that a
human who records a proved merge is its reviewer, rule 8 of AGENTS.md said "any agent runs `uak integrate ID`" with no
condition, and WHY.md said "anyone may record it". Every sentence below is read from a file of the kit (the registry, the
engine's libraries, the stats and doctor commands), never pasted a second time as the expected value.

  - protocol_says_what_integrate_records: the table of "Merged outside uak" against the engine's own tables (UAK-260's
    doc_check, which test_integrate_outside_truth runs the engine against), and each sentence on what integrate records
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
from test_integrate_outside_truth import doc_check, doc_section  # noqa: E402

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


def defined(code, name):
    """NAME is a function of the engine (a shell function or a Python def)."""
    return any(re.search(r"^\s*(%s\(\)|def %s\()" % (re.escape(name), re.escape(name)), text, re.M) for text in code.values())


def printed(code, fragment):
    """FRAGMENT is in the file that prints it (by name), once the quoting of the shell is looked through."""
    return any(fragment in text for text in code.values())


# ---- PROTOCOL.md ------------------------------------------------------------------------------------------------------
FIELDS_RECORDED = ("Unreviewed", "Integrated-Outside", "Recorded-By", "Approval")
# What the document says in words, and the code that must hold it: (a fragment of the document, a fragment of the code).
# The fragments of the code are the engine's own printed words or names; the document is the other half of each pair.
PROTOCOL_FACTS = (
    # UAK-287 (done.sh): what every path records, who may, the reason.
    ("`Integrated-Outside: yes`, `Approval: none` (or `REVIEWER@SHA` of an older approval), `Unreviewed: yes` and `Recorded-By: NAME`",
     'put "$RECORD" Integrated-Outside yes; put "$RECORD" Approval "$approval"; put "$RECORD" Recorded-By "$AGENT"'),
    ("and never a `Reviewer` field", 'put "$RECORD" Reviewer "$APPROVED_BY"'),
    ("`integrate_human_only`", "integrate_human_only() {"),
    ("gives `--reason` in every mode", "say why $ID is recorded without a review"),
    ("`recorded INTEGRATED without a review by NAME`", "recorded INTEGRATED without a review by $HUMAN"),
    ("`merged by NAME over the reject of R`", "merged by $HUMAN over the reject of $RM_REJECTER"),
    # The lines of DECISIONS.md by mode (integrate_unreviewed_record): marathon writes its line in every case, sprint only
    # when no reject's line was written (INT_DEC empty), so over a reject sprint has one line and marathon two.
    ("in sprint one line", '[ "$1" = yes ] && [ -z "${INT_DEC:-}" ]'),
    ("in marathon the first line is written in every case, so over a reject both are", 'if [ -n "$marathon" ] || { [ "$1" = yes ] && [ -z "${INT_DEC:-}" ]; }; then'),
    ("`integrate_approved_ancestor`", "integrate_approved_ancestor() {"),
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
        ("no Unreviewed", swap("`Approval: none` (or `REVIEWER@SHA` of an older approval), `Unreviewed: yes`", "`Approval: none` (or `REVIEWER@SHA` of an older approval)")),
        ("a reason in marathon only", swap("gives `--reason` in every mode", "gives `--reason` in marathon")),
        ("the reviewer may be the author", swap("the reviewer must be another identity than the author", "the author may review it")),
        ("a second verdict is recorded", swap("A second verdict is refused", "A second verdict replaces the first")),
        ("a reject moves the task back", swap("; cause C; follow-up ID`", "; cause C; the task goes back to REVIEW`")),
        ("a function the engine lacks", swap("`review_after_merge`", "`review_after_the_merge`")),
        ("the debt counted nowhere", swap("`uak doctor`", "`uak garden`")),
        ("the reason written once in every mode", swap("in marathon the first line is written in every case, so over a reject both are", "in marathon too one line is written")),
        ("a reject over which sprint writes two lines", swap("in sprint one line,", "in sprint two lines,")),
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
    return "%d sentences held to the code, the table to the engine's tables, %d mutations caught" % (len(PROTOCOL_FACTS), len(cases))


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
