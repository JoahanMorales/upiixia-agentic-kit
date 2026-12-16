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
SHOWN_PROPOSALS = 12
SHOWN_SECRETS = 6
KEPT = {
    "AGENTS.md": "kept as it is; the kit's rules are in .uak/AGENTS.kit.md and the one line that points to them is a proposal",
    "CLAUDE.md": "kept as it is; the kit's text is in .claude/CLAUDE.md when the project has none",
    ".claude/settings.json": "kept as it is; the kit's hooks (the guard) are a proposal",
    ".claude/CLAUDE.md": "kept as it is",
}


class Refused(Exception):
    pass


def clean(v, limit=160):
    """One printable line: no control character, no pipe (a table cell), cut at LIMIT."""
    s = "" if v is None else str(v)
    s = re.sub(r"[\x00-\x1f\x7f]+", " ", s).replace("|", "/")
    s = s.strip()
    return s if len(s) <= limit else s[:limit - 3] + "..."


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
    elif not isinstance(pilot, str) or re.search(r"[\x00-\x1f\x7f<>`]", pilot) or pilot != pilot.strip():
        raise Refused("pilot is not a path list (no line break, angle bracket or backtick)")
    names = job_names(reader)
    checks = ", ".join(names) if names else "(the reader found no CI job: name the required checks here)"
    out = template.replace("@PILOT@", pilot).replace("@CHECKS@", checks)
    if len(out.splitlines()) > 40 or re.search(r"<[^<>\n]*>|@[A-Z]+@", out):
        raise Refused("PROJECT.md would not be short and complete")
    return out


def module_rows(reader):
    rows = []
    for m in items(reader.get("modules")):
        if not isinstance(m, dict):
            continue
        langs = ", ".join(clean(x, 30) for x in items(m.get("languages"))) or "-"
        files = m.get("files") if isinstance(m.get("files"), int) else 0
        rows.append((clean(m.get("path"), 80), files, langs, clean(m.get("stack"), 30) or "-", clean(m.get("test"), 100) or None))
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
    shared = [clean(text_of(s), 120) for s in items(reader.get("shared"))]
    L += ["| %s | TASK-ID |" % s for s in shared if s] or ["| none found | - |"]
    L += ["", "## Folders left alone", ""]
    L += ["- `%s`" % clean(text_of(s), 80) for s in items(reader.get("left_alone"))] or ["- none"]
    L += ["", "## Agent files", ""]
    found = [clean(text_of(a), 80) for a in items(reader.get("agent_files"))]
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
    cmd, res = clean(check.get("command"), 100), clean(check.get("result"), 30)
    say = {"pass": "it passes on HEAD, and it is now the gate's product check",
           "red": "it is red on HEAD (exit %s): the adapter is written, nothing calls it green" % clean(check.get("exit", "?"), 10),
           "missing-tool": "its tool is not on this machine: nothing was run and no adapter was written",
           "none": "the project has no test command: the gate checks secrets and syntax only until a person runs init-smoke"}
    return ["- The project's own check%s: %s." % (" `%s`" % cmd if cmd else "", say.get(res, "result %s" % res))]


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
    for p in props[:SHOWN_PROPOSALS]:
        L += ["- `%s`: %s" % (clean(p.get("file"), 80), clean(p.get("what"), 120)),
              "  apply: `%s`" % (clean(p.get("command"), 160) or PATCH)]
    if len(props) > SHOWN_PROPOSALS:
        L.append("- and %d more: all of them are in .uak/adopt/proposed.patch (`%s`)" % (len(props) - SHOWN_PROPOSALS, PATCH))
    if not props:
        L.append("- none")
    if secrets:
        L += ["", "## Secrets already in the history", ""]
        for s in secrets[:SHOWN_SECRETS]:
            L.append("- %s:%s %s" % (clean(s.get("path"), 100), clean(s.get("line"), 10), clean(s.get("rule"), 40)))
        if len(secrets) > SHOWN_SECRETS:
            L.append("- and %d more findings" % (len(secrets) - SHOWN_SECRETS))
        s = secrets[0]
        ex = clean(ci.get("exception"), 200) or "bash .uak/bin/uak secret-exception TASK-ID --path %s --rule %s --reason TEXT" % (
            shlex.quote(clean(s.get("path"), 100)), shlex.quote(clean(s.get("rule"), 40)))
        L += ["A real secret is rotated, never excepted. A false positive: `%s`" % ex]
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
        if len(bodies["ADOPTION.md"].splitlines()) > 60:
            raise Refused("ADOPTION.md would pass 60 lines")
        (root / ".uak").mkdir(exist_ok=True)
        done = []
        try:
            for n in NAMES:
                with open(targets[n], "x", encoding="utf-8", newline="\n") as f:
                    done.append(targets[n])
                    f.write(bodies[n])
                print("wrote .uak/" + n)
        except OSError as e:
            for p in done:
                try:
                    p.unlink()
                except OSError:
                    pass
            raise Refused("could not write: %s" % clean(e, 80))
    except Refused as e:
        print("adopt_write: %s" % e, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
