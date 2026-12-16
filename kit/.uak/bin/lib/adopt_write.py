#!/usr/bin/env python3
"""UAK-336: the four files adoption writes in a project that already exists.

    python3 .uak/bin/lib/adopt_write.py ROOT READER.json FACTS.json

READER is the answer of adopt_read.py (UAK-334: modules, ci, agent_files, shared, left_alone ...). FACTS is one object:
  pilot       the --pilot value (a string) or null
  proposals   [{file, what, command?}]: what adoption proposes and does not apply; `command` is the one line that applies
              it, else `git apply .uak/adopt/proposed.patch`
  check       {command, result, exit?}: UAK-337; result is pass, red, missing-tool or none
  ci          UAK-338's answer (an object; `exception` may hold the command for a false positive)
  secrets     [{path, line, rule}]: findings of the scan, never a value
It writes ROOT/.uak/PROJECT.md (from templates/PROJECT.adopt.md), MAP.md, OWNERS.md (the template's header, no row) and
ADOPTION.md, and refuses (exit 2, nothing written) when any of the four exists, or when an input is not usable.
Nothing else is read or written; every text from the project is reduced to one printable line."""
import json
import os
import re
import shlex
import sys
from pathlib import Path

NAMES = ("PROJECT.md", "MAP.md", "OWNERS.md", "ADOPTION.md")
PATCH = "git apply .uak/adopt/proposed.patch"
SHOWN_SECRETS = 6
KEPT = {
    "AGENTS.md": "kept as it is; the kit's rules are in .uak/AGENTS.kit.md and the one line that points to them is a proposal",
    "CLAUDE.md": "kept as it is; the kit's text is in .claude/CLAUDE.md when the project has none",
    ".claude/settings.json": "kept as it is; the kit's hooks (the guard) are a proposal",
    ".claude/CLAUDE.md": "kept as it is",
}


class Refused(Exception):
    pass


# Every character that ends a line or moves the cursor: C0, DEL, C1 (U+0085 is a line end), U+2028, U+2029.
CTRL = re.compile("[\x00-\x1f\x7f-\x9f\u2028\u2029]")


def clean(v, limit=160):
    """A NAME taken from the project (a folder, a job, a file) as data, on one line: control and line-end characters
    become a space, backticks and angle brackets (a code span, a fence, raw HTML) are dropped, cut at LIMIT. Never used for
    a command: see exact()."""
    s = "" if v is None else str(v)
    s = CTRL.sub(" ", s).replace("`", "").replace("<", "").replace(">", "").strip()
    return s if len(s) <= limit else s[:limit - 3] + "..."


def cell(v, limit=160):
    """clean() for a cell of a table: a pipe is escaped (after the cut, so the cut never leaves a lone backslash)."""
    return clean(v, limit).replace("|", "\\|")


def exact(v, what):
    """A COMMAND, byte for byte: a control or line-end character makes the writer refuse; it is never changed or cut."""
    if not isinstance(v, str) or CTRL.search(v):
        raise Refused("%s is not one line of printable text: a command is written exactly or not at all" % what)
    return v


def code(s):
    """An inline code span that holds S whatever backticks it has."""
    n = max([len(m) for m in re.findall("`+", s)] + [0])
    return "`%s`" % s if not n else "%s %s %s" % ("`" * (n + 1), s, "`" * (n + 1))


def items(v):
    return v if isinstance(v, list) else []


def text_of(v):
    if isinstance(v, dict):
        return v.get("path") or v.get("file") or v.get("name") or ""
    return v


def load(path, what):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise Refused("%s is not readable JSON: %s" % (what, clean(e, 80)))
    if not isinstance(data, dict):
        raise Refused("%s is not a JSON object" % what)
    return data


def job_names(reader):
    names = []
    for c in items(reader.get("ci")):
        for j in items(c.get("jobs") if isinstance(c, dict) else None):
            n = (j.get("name") or j.get("id")) if isinstance(j, dict) else j
            n = clean(n, 80).replace(",", " ").replace("<", "").replace(">", "")
            if n and n not in names:
                names.append(n)
    return names


def project_md(template, reader, facts):
    pilot = facts.get("pilot")
    if pilot in (None, "", "-"):
        pilot = "-"
    elif not isinstance(pilot, str) or CTRL.search(pilot) or re.search(r"[<>`]", pilot) or pilot != pilot.strip():
        raise Refused("pilot is not a path list (no line break, angle bracket or backtick)")
    names = job_names(reader)
    checks = ", ".join(names) if names else "(the reader found no CI job: name the required checks here)"
    out = template.replace("@PILOT@", pilot).replace("@CHECKS@", checks)
    if out.count("\n") > 40 or re.search(r"<[^<>\n]*>|@[A-Z]+@", out):
        raise Refused("PROJECT.md would not be short and complete")
    return out


def module_rows(reader):
    rows = []
    for m in items(reader.get("modules")):
        if not isinstance(m, dict):
            continue
        langs = ", ".join(cell(x, 30) for x in items(m.get("languages"))) or "-"
        files = m.get("files") if isinstance(m.get("files"), int) and not isinstance(m.get("files"), bool) else 0
        rows.append((cell(m.get("path"), 80), files, langs, cell(m.get("stack"), 30) or "-", cell(m.get("test"), 100) or None))
    return rows


def pilot_proposal(rows):
    withtest = [r for r in rows if r[4]]
    return min(withtest, key=lambda r: (r[1], r[0])) if withtest else None


def map_md(reader, facts):
    rows = module_rows(reader)
    L = ["# MAP", "", "What adoption found, for a human to trim. Nothing here is a rule until a task owns it.", "",
         "## Modules", "", "| Path | Files | Languages | Stack | Test command |", "|---|---|---|---|---|"]
    L += ["| `%s` | %d | %s | %s | %s |" % (p, f, lg, st, "`%s`" % t if t else "none") for p, f, lg, st, t in rows] or ["| none found | 0 | - | - | none |"]
    L += ["", "## Shared files", "",
          "Each needs one writer. Add its row to .uak/OWNERS.md once a task owns it (replace TASK-ID with that task).", "",
          "| Pattern | Owner task |", "|---|---|"]
    shared = [cell(text_of(s), 120) for s in items(reader.get("shared"))]
    L += ["| %s | TASK-ID |" % s for s in shared if s] or ["| none found | - |"]
    L += ["", "## Folders left alone", ""]
    L += ["- `%s`" % cell(text_of(s), 80) for s in items(reader.get("left_alone"))] or ["- none"]
    L += ["", "## Agent files", ""]
    found = [cell(text_of(a), 80) for a in items(reader.get("agent_files"))]
    L += ["- `%s`: %s" % (a, KEPT.get(a, "kept as it is; the kit does not read it")) for a in found if a] or ["- none found"]
    L += ["", "## Proposed pilot", ""]
    p = pilot_proposal(rows)
    if p:
        L += ["A proposal, not a decision: `%s`, the smallest module that has a test command (%d files, `%s`)." % (p[0], p[1], p[4]),
              "To adopt it, set `Pilot-Paths: %s` in .uak/PROJECT.md." % p[0]]
    else:
        L += ["No module has a test command, so no pilot is proposed. Add one test command, then choose a module."]
    return "\n".join(L) + "\n"


def owners_md(template):
    i = template.find("| Pattern | Owner task |")
    if i < 0:
        raise Refused("OWNERS.template.md has no table header")
    j = template.find("\n", template.find("\n", i) + 1)
    return template[:j + 1]


def check_lines(check):
    if not isinstance(check, dict) or not check.get("result"):
        return ["- The project's own check: not run."]
    c = check.get("command")
    cmd, res = (exact(c, "the check command") if c not in (None, "") else ""), clean(check.get("result"), 30)
    say = {"pass": "it passes on HEAD, and it is now the gate's product check",
           "red": "it is red on HEAD (exit %s): the adapter is written, nothing calls it green" % clean(check.get("exit", "?"), 10),
           "missing-tool": "its tool is not on this machine: nothing was run and no adapter was written",
           "none": "the project has no test command: the gate checks secrets and syntax only until a person runs init-smoke"}
    return ["- The project's own check%s: %s." % (" " + code(cmd) if cmd else "", say.get(res, "result %s" % res))]


def adoption_md(reader, facts):
    rows = module_rows(reader)
    props = [p for p in items(facts.get("proposals")) if isinstance(p, dict)]
    secrets = [s for s in items(facts.get("secrets")) if isinstance(s, dict)]
    ci = facts.get("ci") if isinstance(facts.get("ci"), dict) else {}
    check = facts.get("check") if isinstance(facts.get("check"), dict) else {}
    commits = reader.get("commits") if isinstance(reader.get("commits"), int) else 0
    L = ["# ADOPTION", "", "The kit was installed here. No file of the team was changed; every change it would make is a proposal below.", "",
         "## What was found", "",
         "- %d commits, %d modules, %d CI file(s), %d shared file(s); details in .uak/MAP.md." % (
             commits, len(rows), len(items(reader.get("ci"))), len(items(reader.get("shared"))))]
    L += check_lines(check)
    L += ["", "## Proposals (nothing is applied)", ""]
    for p in props:
        c = p.get("command")
        c = PATCH if c in (None, "") else exact(c, "the command of the proposal for %s" % clean(p.get("file"), 40))
        L += ["- %s: %s" % (code(clean(p.get("file"), 80)), clean(p.get("what"), 200)), "  apply: " + code(c)]
    if not props:
        L.append("- none")
    if secrets:
        L += ["", "## Secrets already in the history", ""]
        for s in secrets[:SHOWN_SECRETS]:
            L.append("- %s:%s %s" % (clean(s.get("path"), 100), clean(s.get("line"), 10), clean(s.get("rule"), 40)))
        if len(secrets) > SHOWN_SECRETS:
            L.append("- and %d more findings: `bash .uak/bin/secret-scan --tracked` lists all" % (len(secrets) - SHOWN_SECRETS))
        s = secrets[0]
        if ci.get("exception") not in (None, ""):
            ex = exact(ci.get("exception"), "the secret-exception command")
        else:
            ex = "bash .uak/bin/uak secret-exception TASK-ID --path %s --rule %s --reason TEXT" % (
                shlex.quote(exact(s.get("path"), "a finding's path")), shlex.quote(exact(s.get("rule"), "a finding's rule")))
        L += ["A real secret is rotated, never excepted. A false positive: " + code(ex)]
    L += ["", "## Only you decide", "",
          "- the pilot (`Pilot-Paths` in .uak/PROJECT.md; `-` is the whole repository): now `%s`" % (clean(facts.get("pilot"), 80) or "-"),
          "- each proposal above: apply it or leave it",
          "- a secret finding: rotate it, or except it if it is a false positive" if secrets else "- a secret finding: none to decide",
          "- a red own check: fix the test or keep working without the gate's product check" if clean(check.get("result")) == "red"
          else "- a red own check: none"]
    L += ["", "## Next", "", "`bash .uak/bin/uak start`"]
    return "\n".join(L) + "\n"


def main(argv):
    if len(argv) != 4:
        print("usage: adopt_write.py ROOT READER.json FACTS.json", file=sys.stderr)
        return 2
    try:
        root = Path(argv[1])
        if not root.is_dir():
            raise Refused("%s is not a folder" % clean(argv[1], 80))
        reader, facts = load(argv[2], "READER"), load(argv[3], "FACTS")
        tpl = Path(__file__).resolve().parents[2] / "templates"
        try:
            project = (tpl / "PROJECT.adopt.md").read_text(encoding="utf-8")
            owners = (tpl / "OWNERS.template.md").read_text(encoding="utf-8")
        except OSError as e:
            raise Refused("a template is missing: %s" % clean(e, 80))
        targets = {n: root / ".uak" / n for n in NAMES}
        for n, p in targets.items():
            if os.path.lexists(p):
                raise Refused(".uak/%s exists: adoption never writes over a file" % n)
        bodies = {"PROJECT.md": project_md(project, reader, facts), "MAP.md": map_md(reader, facts),
                  "OWNERS.md": owners_md(owners), "ADOPTION.md": adoption_md(reader, facts)}
        n = bodies["ADOPTION.md"].count("\n")
        if n > 60:
            raise Refused("ADOPTION.md would have %d lines, at most 60: nothing is cut, so nothing is written (fewer proposals)" % n)
        try:
            data = {k: v.encode("utf-8") for k, v in bodies.items()}
        except UnicodeEncodeError:
            raise Refused("an input holds a character that cannot be written as UTF-8 (a lone surrogate)")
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
            raise Refused("could not write in %s: %s" % (clean(argv[1], 80), clean(getattr(e, "strerror", None) or e, 80)))
        for name in NAMES:
            print("wrote .uak/" + name)
    except Refused as e:
        print("adopt_write: %s" % e, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
