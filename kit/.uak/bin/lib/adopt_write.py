#!/usr/bin/env python3
"""UAK-336: the four files adoption writes in a project that already exists.

    python3 .uak/bin/lib/adopt_write.py ROOT READER.json FACTS.json

READER is the answer of adopt_read.py (UAK-334): commits (int), modules [{path, files, languages, stack, test}] (test a
string or null), ci [{file, kind, jobs: [{id, name, run}]}], agent_files, shared and left_alone (lists of strings).
FACTS is one object:
  pilot       the --pilot value (a string; "-" is the whole repository, chosen by a person) or null (nobody chose)
  proposals   [{file, what, command?}]: what adoption proposes and does not apply; `command` is the one line that applies
              it, else `git apply .uak/adopt/proposed.patch`
  all         the one line that applies every proposal at once (a string) or null
  check       {command, result, exit?, tool?, for?, note?}: UAK-337; result is pass, red, missing-tool or none
  unjudged    the answer of `adopt_read.py --unjudged`, when check is none: with it (and what READER could not read) the
              report names what looks like a test and was not run; it never says that the project has no test
  ci          UAK-338's answer (an object; `exception` may hold the command for a false positive)
  secrets     [{path, line, rule}]: findings of the scan, never a value
It writes ROOT/.uak/PROJECT.md (from templates/PROJECT.adopt.md), MAP.md, OWNERS.md (the template's header, no row) and
ADOPTION.md, all four or none, and refuses (exit 2, one line, nothing written) when any of the four exists, or when an
input is not usable.

The rule for every value that comes from the input: it is written EXACTLY or the writer refuses. A path, a module, a
pattern, a file name, a command, a job name, a language or a rule is written in a Markdown code span that holds its own
backticks (code()). In a table cell (MAP.md's Modules) `|` is written `\\|`: GFM splits the row before the code span is
read and gives the pipe back. That holds only when no backslash is in the value: GFM readers disagree on `\\\\|` (marked
counts the backslashes' parity, markdown-it looks only at the one before the pipe), so no escape reads back the
same everywhere. A value that holds a backslash and a pipe is never put in a cell: the cell says `see below (N)` and the
value is listed under the table as item N, in a plain code span. A description is written as text with every Markdown
character backslash-escaped, and `:`, `@` and the `.` of `www.` too, so that no GFM autolink is made of it (text()). A
control or line-end character (C0, DEL, C1, U+2028, U+2029), a direction control (U+202A..U+202E, U+2066..U+2069: it
reorders what a person sees) or a lone surrogate in any of them: refuse. Zero-width characters are written as they are.
Nothing is cut, dropped or replaced. Where a value cannot be what it would be used as (a Pilot-Paths value, a name in the
comma list of Merge-Engine-Checks, an OWNERS.md pattern), it is not offered as one and the file says so, showing the value
exactly."""
import json
import os
import re
import shlex
import sys
from pathlib import Path

NAMES = ("PROJECT.md", "MAP.md", "OWNERS.md", "ADOPTION.md")
PATCH = "git apply .uak/adopt/proposed.patch"
SHOWN_SECRETS = 6
MAX_REPORT = 60
KEPT = {
    "AGENTS.md": "kept as it is; the kit's rules are in .uak/AGENTS.kit.md and the one line that points to them is a proposal",
    "CLAUDE.md": "kept as it is; the kit's text is in .claude/CLAUDE.md when the project has none",
    ".claude/settings.json": "kept as it is; the kit's hooks (the guard) are a proposal",
    ".claude/CLAUDE.md": "kept as it is",
}
RESULTS = {"pass": "it passes on HEAD, and it is now the gate's product check",
           "red": ("it is red on HEAD (exit %s), which a failing test gives and so does something it needs that is missing: the adapter "
                   "is written, nothing calls it green"),
           "missing-tool": "its tool was not found on this machine: its command was not run and no adapter was written",
           "none": ("adoption recognised no test command it can run, which does not say that the project has none: the gate checks "
                    "secrets and syntax only until a person runs init-smoke")}
NOT_FOUND = ("it ended with exit 127 on HEAD, which a shell gives when a program is not found, so nothing says that a test "
             "failed: the adapter is written, nothing calls it green")
LACKS = ("it ended with exit %s on HEAD, and its tool was not found on this machine, so nothing says that a test failed: the "
         "adapter is written, nothing calls it green")   # it ran and said so (UAK-496)


class Refused(Exception):
    pass


# Every character that ends a line or moves the cursor: C0, DEL, C1 (U+0085 is a line end), U+2028, U+2029; the
# direction controls (embeddings, overrides, isolates: a name holding one shows the rest of its line reordered); and a
# lone surrogate (JSON can carry one; it cannot be written as UTF-8).
CTRL = re.compile("[\x00-\x1f\x7f-\x9f\u2028\u2029\u202a-\u202e\u2066-\u2069\ud800-\udfff]")
# What CommonMark/GFM can read as markup in running text, each written with a backslash before it (text()): `:` and `@`
# end the schemes and addresses of GFM's autolinks, and the `.` of `www.` starts one.
MARKUP = re.compile(r"[\\`*_\[\]<>&|~!#:@]|(?<=[wW]{3})\.")
NO_CHECKS = ("# The reader found no CI job name that the line below can hold; name the required checks there when "
             "Merge-Engine is ci.")
CELL_CANNOT = "A table cell cannot hold these exactly (a backslash and a pipe in one value): each is here, numbered as in the table."


def shown(v):
    """A value inside a refusal message: one line, every character kept (JSON escapes), never cut."""
    return json.dumps(v)


def one_line(v, what):
    """V must be a non-empty string with no control or line-end character; else the writer refuses."""
    if not isinstance(v, str) or v == "":
        raise Refused("%s is not a non-empty string: %s" % (what, shown(v)))
    if CTRL.search(v):
        raise Refused("%s holds a control, line-end or direction character, so it cannot be written exactly: %s" % (what, shown(v)))
    return v


def code(v, what, in_cell=False):
    """V exactly, in an inline code span: a fence one backtick longer than its longest run of backticks, and one space on
    each side when V starts or ends with a backtick or both starts and ends with a space (CommonMark strips exactly one
    space from each side of such a span, so V reads back whole). In a table cell, `|` becomes `\\|` and nothing else:
    the caller never puts a value with a backslash and a pipe in a cell (map_md())."""
    s = one_line(v, what)
    fence = "`" * (max([len(m) for m in re.findall("`+", s)] + [0]) + 1)
    pad = s[0] == "`" or s[-1] == "`" or (s[0] == " " and s[-1] == " " and s.strip(" ") != "")
    body = " %s " % s if pad else s
    if in_cell:
        body = body.replace("|", "\\|")
    return fence + body + fence


def text(v, what):
    """A description, as running text that renders to V exactly: every Markdown character is backslash-escaped; a
    space at the end (a line end would drop it) is a character reference."""
    s = MARKUP.sub(lambda m: "\\" + m.group(0), one_line(v, what))
    t = s.rstrip(" ")
    return t + "&#32;" * (len(s) - len(t))


def strings(src, key, what):
    """A list of strings (absent or null is an empty list); anything else is refused, never skipped."""
    v = src.get(key)
    if v is None:
        return []
    if not isinstance(v, list):
        raise Refused("%s.%s is not a list" % (what, key))
    return [one_line(x, "%s.%s[%d]" % (what, key, i)) for i, x in enumerate(v)]


def objects(src, key, what):
    v = src.get(key)
    if v is None:
        return []
    if not isinstance(v, list) or not all(isinstance(x, dict) for x in v):
        raise Refused("%s.%s is not a list of objects" % (what, key))
    return v


def count(v, what):
    if isinstance(v, bool) or not isinstance(v, int) or v < 0:
        raise Refused("%s is not a whole number: %s" % (what, shown(v)))
    return v


def load(path, what):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise Refused("%s is not readable JSON: %s" % (what, shown(str(e))))
    if not isinstance(data, dict):
        raise Refused("%s is not a JSON object" % what)
    return data


def pilot_value_ok(s):
    """uak_cfg reads `Pilot-Paths: S` back as S: it removes backticks, `*` and spaces after the colon and spaces at the end."""
    return "`" not in s and s[0] not in " *" and s[-1] != " "


def check_name_ok(s):
    """One name of the comma list Merge-Engine-Checks (doctor and the gate split on `,`, trim, a trailing `*` is a prefix,
    and uak_cfg removes backticks and a leading `*` or space)."""
    return "," not in s and "`" not in s and s[0] not in " *" and s[-1] not in " *"


def owners_pattern_ok(s):
    """An OWNERS.md row is split on `|`, its backticks are removed and its cells trimmed; patterns have no spaces."""
    return not re.search(r"[|` ]", s)


def job_names(reader):
    """The CI job names (else ids), in order, once each: (those Merge-Engine-Checks can hold, those it cannot)."""
    names = []
    for i, c in enumerate(objects(reader, "ci", "READER")):
        jobs = c.get("jobs")
        if jobs is None:
            continue
        if not isinstance(jobs, list) or not all(isinstance(j, dict) for j in jobs):
            raise Refused("READER.ci[%d].jobs is not a list of objects" % i)
        for k, j in enumerate(jobs):
            n = j.get("name") if j.get("name") not in (None, "") else j.get("id")
            n = one_line(n, "READER.ci[%d].jobs[%d] name (or id)" % (i, k))
            if n not in names:
                names.append(n)
    return [n for n in names if check_name_ok(n)], [n for n in names if not check_name_ok(n)]


def the_pilot(facts):
    p = facts.get("pilot")
    if p is None or p in ("", "-"):
        return "-"
    p = one_line(p, "FACTS.pilot")
    if not pilot_value_ok(p):
        raise Refused("FACTS.pilot cannot be read back from PROJECT.md as it is (a backtick, or a space or `*` at the start, "
                      "or a space at the end): %s" % shown(p))
    return p


def project_md(template, reader, facts):
    if re.search(r"<[^<>\n]*>", template):
        raise Refused("templates/PROJECT.adopt.md holds a <...> placeholder")
    kept, _ = job_names(reader)
    if not kept:   # a valid, empty example; the explanation is a comment line of its own
        template = re.sub(r"(?m)^# Merge-Engine-Checks: @CHECKS@$", NO_CHECKS + "\n# Merge-Engine-Checks:", template)
    values = {"PILOT": the_pilot(facts), "CHECKS": ", ".join(kept)}

    def fill(m):
        if m.group(1) not in values:
            raise Refused("templates/PROJECT.adopt.md holds @%s@, which the writer does not fill" % m.group(1))
        return values[m.group(1)]
    out = re.sub(r"@([A-Z]+)@", fill, template)   # one pass: a value that holds @PILOT@ stays as it is
    if out.count("\n") > 40:
        raise Refused("PROJECT.md would have more than 40 lines")
    if facts.get("pilot") == "-":   # --pilot -: a person's choice, told apart from the default by a line of its own (UAK-496)
        out = out.replace("\nPilot-Paths: -\n", "\nPilot-Paths: -\nPilot-Chosen: yes\n", 1)
    return out


def modules(reader):
    rows = []
    for i, m in enumerate(objects(reader, "modules", "READER")):
        w = "READER.modules[%d]" % i
        test = m.get("test")
        stack = m.get("stack")
        rows.append({"path": one_line(m.get("path"), w + ".path"), "files": count(m.get("files"), w + ".files"),
                     "languages": strings(m, "languages", w), "stack": None if stack in (None, "") else one_line(stack, w + ".stack"),
                     "test": None if test is None else one_line(test, w + ".test")})
    return rows


def pilot_proposal(rows):
    """The smallest module that has a test command and whose path can be one Pilot-Paths value; and how many with a test
    command were passed over because their path cannot be one."""
    withtest = [r for r in rows if r["test"]]
    fit = [r for r in withtest if pilot_value_ok(r["path"]) and "," not in r["path"]]
    return (min(fit, key=lambda r: (r["files"], r["path"])) if fit else None), len(withtest) - len(fit)


def proposals(facts):
    out = []
    for i, p in enumerate(objects(facts, "proposals", "FACTS")):
        w = "FACTS.proposals[%d]" % i
        c = p.get("command")
        if c is None:
            c = PATCH
        elif not isinstance(c, str) or c.strip(" ") == "":
            raise Refused("%s.command is not a command: %s" % (w, shown(c)))
        out.append(["- %s: %s" % (code(p.get("file"), w + ".file"), text(p.get("what"), w + ".what")),
                    "  apply: " + code(c, w + ".command")])
    return out


def map_md(reader, facts, rows, every_proposal):
    L = ["# MAP", "", "What adoption found, for a human to trim. Nothing here is a rule until a task owns it.", "",
         "## Modules", "", "| Path | Files | Languages | Stack | Test command |", "|---|---|---|---|---|"]
    below = []

    def cell(v, column):
        if "\\" in v and "|" in v:
            below.append("- (%d) %s: %s" % (len(below) + 1, column, code(v, "a value of the column " + column)))
            return "see below (%d)" % len(below)
        return code(v, "a value of the column " + column, True)
    for m in rows:
        path = cell(m["path"], "Path")    # numbered in the order the row is read
        langs = ", ".join(cell(x, "Languages") for x in m["languages"]) or "none"
        L.append("| %s | %d | %s | %s | %s |" % (path, m["files"], langs,
                                                 cell(m["stack"], "Stack") if m["stack"] else "none",
                                                 cell(m["test"], "Test command") if m["test"] else "none"))
    if not rows:
        L.append("| none found | 0 | none | none | none |")
    if below:
        L += ["", CELL_CANNOT, ""] + below
    if not all(m["test"] for m in rows):
        L += ["", "none under Test command says that adoption recognised none it can show, not that the folder has none."]
    L += ["", "## Shared files", "", "Each needs one writer. Once a task owns one, add its row to .uak/OWNERS.md (TASK-ID is that task).", ""]
    shared = strings(reader, "shared", "READER")
    for s in shared:
        if owners_pattern_ok(s):
            L.append("- %s: add the row %s" % (code(s, "a shared file"), code("| %s | TASK-ID |" % s, "an OWNERS row")))
        else:
            L.append("- %s: no OWNERS.md row can hold it (a row is split on pipes, loses its backticks and its patterns have "
                     "no space): the human decides who owns it" % code(s, "a shared file"))
    if not shared:
        L.append("- none found")
    L += ["", "## Folders left alone", ""]
    L += ["- " + code(s, "a folder left alone") for s in strings(reader, "left_alone", "READER")] or ["- none"]
    L += ["", "## Agent files", ""]
    L += ["- %s: %s" % (code(a, "an agent file"), KEPT.get(a, "kept as it is; the kit does not read it"))
          for a in strings(reader, "agent_files", "READER")] or ["- none found"]
    L += ["", "## Proposed pilot", ""]
    p, passed = pilot_proposal(rows)
    if p:
        L += ["A proposal, not a decision: %s, the smallest module with a test command adoption recognised and a path Pilot-Paths can hold (%d files, %s)." % (
                  code(p["path"], "the pilot"), p["files"], code(p["test"], "a test command")),
              "To adopt it, set %s in .uak/PROJECT.md." % code("Pilot-Paths: " + p["path"], "the pilot line")]
    else:
        L += ["Adoption recognised no module with both a test command it can show and a path Pilot-Paths can hold, so no pilot is "
              "proposed. A person may choose a folder all the same: `Pilot-Paths` in .uak/PROJECT.md."]
    if passed:
        L += ["%d module(s) with a test command were passed over: a Pilot-Paths value cannot hold their path (a comma, a "
              "backtick, a space or an asterisk at the start, a space at the end)." % passed]
    if every_proposal is not None:
        L += ["", "## Proposals (nothing is applied)", ""]
        L += [line for p in every_proposal for line in p]
    return "\n".join(L) + "\n"


def owners_md(template):
    i = template.find("| Pattern | Owner task |")
    if i < 0:
        raise Refused("OWNERS.template.md has no table header")
    j = template.find("\n", template.find("\n", i) + 1)
    return template[:j + 1]


def is_red(check):
    """The project's test command ran and failed. Exit 127 is the shell's word for a program that is not there, not a red test."""
    return isinstance(check, dict) and check.get("result") == "red" and check.get("exit") != 127


def in_pilot(pilot, where):
    """Whether what is run in the folder WHERE may be the pilot's: in it, or at the top, which may be for any part."""
    parts = [p.strip() for p in pilot.split(",")]
    return pilot == "-" or where in (".", "./", "", None) or any(where.startswith(p.rstrip("/") + "/") for p in parts if p)


def not_judged(reader, facts):
    """What adoption saw that is, or looks like, a test and did not run, each as a clause of its own, best first (UAK-496)."""
    pilot, out = the_pilot(facts), []

    def plain(v):
        return isinstance(v, str) and v.strip(" ") != "" and not CTRL.search(v)

    def show(v):
        return code(v, "what looks like a test")
    for t in objects(reader, "tests", "READER"):   # adoption knows the command and did not choose it
        if not in_pilot(pilot, t.get("where")):
            continue
        what = "a command that holds a value adoption does not show or cannot write" if t.get("hidden") is True or not plain(t.get("command")) else show(t["command"])
        out.append(what + " was recognised, was not chosen and was not run")
    seen = facts.get("unjudged") if isinstance(facts.get("unjudged"), dict) else {}
    for f in seen.get("found") or []:
        if not in_pilot(pilot, f.get("where")):
            continue
        name = show(f["name"]) if plain(f.get("name")) else None
        at = f["from"] if plain(f.get("from")) else "a file of the project"
        kind = f.get("kind")
        if kind == "long":
            out.append("a command in %s, longer than the 2000 characters adoption reads, looks like a test and was not run" % at)
        elif kind == "command":
            out.append("%s in %s looks like a test and was not run" % (name or "a command that holds a value adoption does not show", at))
        elif kind == "script":
            out.append("%s in %s is named like a test and was not run" % (name or "a script", at))
        elif kind == "mention":
            out.append("a word in %s may name a test, and what runs it was not recognised" % at)
        elif kind == "unread":
            out.append("not all of %s was read" % at)
        elif kind == "file":
            out.append("%s looks like a file of tests, and no command that runs it was recognised" % (name or "one file"))
    return out


def ci_not_judged(reader, facts):
    """The CI's jobs (else its files), whose other steps may run the tests under a name that says nothing (./ci.sh), or ""."""
    names = []
    for c in objects(reader, "ci", "READER"):
        at = one_line(c.get("file"), "READER.ci.file") if c.get("file") else "a CI file"
        jobs = [j for j in c.get("jobs") or [] if isinstance(j, dict)]
        names += ["job %s of %s" % (code(j.get("name") or j.get("id"), "a job name"), at) for j in jobs] or [at]
    seen = facts.get("unjudged") if isinstance(facts.get("unjudged"), dict) else {}
    names += strings(seen, "ci", "FACTS.unjudged")
    if not names:
        return ""
    more = " and %d more" % (len(names) - 3) if len(names) > 3 else ""
    return "; steps of the CI that were not recognised as a test were not judged: " + ", ".join(names[:3]) + more


def not_read(reader, facts):
    """What was not read of what could hold a test command, or ""."""
    lost = [p for p in strings(reader, "incomplete", "READER") if p in ("files", "ci", "modules", "reader")]
    if isinstance(facts.get("unjudged"), dict) and facts["unjudged"].get("found") is None:
        lost.append("what looks like a test")
    cut = reader.get("cut") if isinstance(reader.get("cut"), dict) else {}
    left = ["%s %d" % (k, v) for k, v in cut.items() if isinstance(v, int) and not isinstance(v, bool)]
    return "; ".join((["could not be read: " + ", ".join(lost)] if lost else []) +
                     (["left out by a bound of the reader: " + ", ".join(left)] if left else []))


def check_line(facts, reader):
    check = facts.get("check")
    if check is None or (isinstance(check, dict) and check.get("result") in (None, "")):
        return "- The project's own check: not run."
    if not isinstance(check, dict) or check.get("result") not in RESULTS:
        raise Refused("FACTS.check.result is not one of %s" % ", ".join(sorted(RESULTS)))
    c = check.get("command")
    if c not in (None, "") and (not isinstance(c, str) or c.strip(" ") == ""):
        raise Refused("FACTS.check.command is not a command: %s" % shown(c))
    say = RESULTS[check["result"]]
    if check["result"] == "none":
        # What a reader did not recognise may be there all the same: this never says that the project has no test.
        found, part, ci = not_judged(reader, facts), not_read(reader, facts), ci_not_judged(reader, facts)
        if the_pilot(facts) != "-":   # another part may have one
            say = say.replace("the project has", "it has").replace("it can run", "it can run for the pilot " + code(the_pilot(facts), "the pilot"))
        if found or part:
            what = say.rsplit(", which does not say", 1)[0]
            what += "; " + found[0] + (" (and %d more)" % (len(found) - 1) if len(found) > 1 else "") if found else ", and not everything was read (%s)" % part
            return ("- The project's own check: UNVERIFIED: %s%s; the gate has no product check until a person runs "
                    "`bash .uak/bin/uak init-smoke --command 'THE COMMAND'`." % (what, ci))
        say += ci
    if check["result"] == "missing-tool" and check.get("tool"):
        name = code(check["tool"], "FACTS.check.tool")
        if check.get("exit") is not None:
            say = LACKS % count(check["exit"], "FACTS.check.exit")
        say = say.replace("its tool", "its %s %s" % ("module" if check.get("for") else "tool", name))
        if check.get("for"):
            say = say.replace("on this machine", "by %s on this machine" % code(check["for"], "FACTS.check.for"))
    elif check["result"] == "red" and not is_red(check):
        say = NOT_FOUND
    elif check["result"] == "red":
        e = check.get("exit")
        say = say % ("code not given" if e is None else str(count(e, "FACTS.check.exit")))
    return "- The project's own check%s: %s." % ("" if c in (None, "") else " " + code(c, "FACTS.check.command"), say)


def secret_lines(facts):
    secrets = objects(facts, "secrets", "FACTS")
    if not secrets:
        return []
    L = ["", "## Secrets already in the history", ""]
    for i, s in enumerate(secrets):
        w = "FACTS.secrets[%d]" % i
        line = "- %s line %d: %s" % (code(s.get("path"), w + ".path"), count(s.get("line"), w + ".line"), code(s.get("rule"), w + ".rule"))
        if i < SHOWN_SECRETS:
            L.append(line)
    if len(secrets) > SHOWN_SECRETS:
        L.append("- and %d more findings, not shown here: `bash .uak/bin/secret-scan --tracked` lists all" % (len(secrets) - SHOWN_SECRETS))
    ci = facts.get("ci") if isinstance(facts.get("ci"), dict) else {}
    if ci.get("exception") is not None:
        ex = ci["exception"]
        if not isinstance(ex, str) or ex.strip(" ") == "":
            raise Refused("FACTS.ci.exception is not a command: %s" % shown(ex))
    else:
        ex = "bash .uak/bin/uak secret-exception TASK-ID --path %s --rule %s --reason TEXT" % (
            shlex.quote(secrets[0]["path"]), shlex.quote(secrets[0]["rule"]))
    L += ["", "A real secret is rotated, never excepted. A false positive: " + code(ex, "the secret-exception command")]
    return L


def adoption_md(reader, facts, rows, props, shown_props, left_out):
    L = ["# ADOPTION", "", "The kit was installed here. No file of the team was changed; every change it would make is a proposal below.", "",
         "## What was found", "",
         "- %d commits, %d modules, %d CI file(s), %d shared file(s); details in .uak/MAP.md." % (
             count(reader.get("commits"), "READER.commits"), len(rows), len(objects(reader, "ci", "READER")),
             len(strings(reader, "shared", "READER"))),
         check_line(facts, reader)]
    if left_out:
        L.append("- CI job names left out of the `# Merge-Engine-Checks:` line of .uak/PROJECT.md, which cannot hold them (a "
                 "comma, a backtick, a space or an asterisk at an end): " + ", ".join(code(n, "a job name") for n in left_out))
    L += ["", "## Proposals (nothing is applied)", ""]
    L += [line for p in props[:shown_props] for line in p]
    if shown_props < len(props):
        L.append("- and %d more proposals, not shown here: .uak/MAP.md, section Proposals, lists all %d with their commands"
                 % (len(props) - shown_props, len(props)))
    if not props:
        L.append("- none")
    elif facts.get("all") is not None:
        L.append("- everything in the patch at once, apply: " + code(facts["all"], "FACTS.all"))
    secrets = secret_lines(facts)
    pilot = code(the_pilot(facts), "the pilot")
    if facts.get("pilot") == "-":
        pilot += ", chosen (`Pilot-Chosen: yes`)"
    elif the_pilot(facts) == "-":
        pilot += (", which nobody chose yet: set a folder, or add the line `Pilot-Chosen: yes` under it to choose the whole "
                  "repository, then push the file")
    L += secrets
    L += ["", "## Only you decide", "",
          "- the pilot (`Pilot-Paths` in .uak/PROJECT.md; `-` is the whole repository): now " + pilot,
          "- each proposal%s: apply it or leave it" % (" (above and in .uak/MAP.md)" if shown_props < len(props) else " above"),
          "- a secret finding: rotate it, or except it if it is a false positive" if secrets else "- a secret finding: none to decide",
          "- a red own check: fix the test or what it needs, or keep working without the gate's product check"
          if is_red(facts.get("check")) else "- a red own check: none"]
    L += ["", "## Next", "", "`bash .uak/bin/uak start`"]
    return "\n".join(L) + "\n"


def bodies_of(project, owners, reader, facts):
    rows = modules(reader)
    props = proposals(facts)
    _, left_out = job_names(reader)
    pm = project_md(project, reader, facts)
    # As many proposals as 60 lines hold, whole; the rest are counted and all of them go to MAP.md. Never a cut command.
    for k in range(len(props), -1, -1):
        report = adoption_md(reader, facts, rows, props, k, left_out)
        if report.count("\n") <= MAX_REPORT:
            break
    else:
        raise Refused("ADOPTION.md cannot hold its fixed parts in %d lines" % MAX_REPORT)
    return {"PROJECT.md": pm, "MAP.md": map_md(reader, facts, rows, props if k < len(props) else None),
            "OWNERS.md": owners_md(owners), "ADOPTION.md": report}


def main(argv):
    if len(argv) != 4:
        print("usage: adopt_write.py ROOT READER.json FACTS.json", file=sys.stderr)
        return 2
    try:
        root = Path(argv[1])
        if not root.is_dir():
            raise Refused("%s is not a folder" % shown(argv[1]))
        reader, facts = load(argv[2], "READER"), load(argv[3], "FACTS")
        tpl = Path(__file__).resolve().parents[2] / "templates"
        try:
            project = (tpl / "PROJECT.adopt.md").read_text(encoding="utf-8")
            owners = (tpl / "OWNERS.template.md").read_text(encoding="utf-8")
        except OSError as e:
            raise Refused("a template is missing: %s" % shown(str(e)))
        targets = {n: root / ".uak" / n for n in NAMES}
        for n, p in targets.items():
            if os.path.lexists(p):
                raise Refused(".uak/%s exists: adoption never writes over a file" % n)
        data = {k: v.encode("utf-8") for k, v in bodies_of(project, owners, reader, facts).items()}
        uak, made, done = root / ".uak", False, []
        if os.path.lexists(uak) and not uak.is_dir():
            raise Refused(".uak exists and is not a folder")
        try:
            if not uak.is_dir():
                uak.mkdir()
                made = True
            for name in NAMES:
                with open(targets[name], "xb") as f:
                    done.append(targets[name])
                    f.write(data[name])
        except OSError as e:
            for q in done:
                try:
                    q.unlink()
                except OSError:
                    pass
            if made:
                try:
                    uak.rmdir()
                except OSError:
                    pass
            raise Refused("could not write in %s: %s" % (shown(argv[1]), getattr(e, "strerror", None) or shown(str(e))))
        for name in NAMES:
            print("wrote .uak/" + name)
    except Refused as e:
        print("adopt_write: %s" % e, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
