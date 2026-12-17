#!/usr/bin/env python3
"""UAK-336: adoption writes a short PROJECT.md, a map for a human to trim, an OWNERS.md with no row and a report.
Why (2026-12-15): an install copied PROJECT.marathon.md (placeholders to fill, `Plan-Channel: main`: a solo agent cannot
claim until a human merges the backlog) and OWNERS.template.md (12 rows naming HACK-001 and HACK-002: `uak lint` said
"owner not in TASKS" for a project that has none). `python3 .uak/bin/lib/adopt_write.py ROOT READER.json FACTS.json`
(READER is UAK-334's contract) writes four new files and refuses to write over any that exists.
The project is a Node monorepo in a throwaway folder (history, own tests, own CI, own hook, README, AGENTS.md), the kit is
installed there plainly, the reader's answer and the facts are written by hand. Real install.sh and real Git, no network."""
import argparse
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from test_hack import Runner, expect, resolve_binary
from test_skills_windows_clone import repo

PURPOSE_SENTENCE = "Pásala is a party game about passing a secret object between friends in under a minute."
KEYS = ("Mode", "Backlog-Approved", "Test-First", "Plan-Channel", "Pilot-Paths", "Autonomy", "Auto-Merge", "Review-Mode",
        "Lease-Seconds", "Events-Per-Session", "Subagent-Hard-Cap", "Blackbox", "Additive-Paths", "Live-URL")
FILES = (".uak/PROJECT.md", ".uak/MAP.md", ".uak/OWNERS.md", ".uak/ADOPTION.md")

READER = {
    "version": 1, "commits": 3, "dirty": False,
    "modules": [
        {"path": "server/", "files": 14, "languages": ["JavaScript"], "stack": "express", "test": "npm --prefix server test"},
        {"path": "web/", "files": 30, "languages": ["JavaScript", "CSS"], "stack": "vite", "test": None},
    ],
    "tests": [{"command": "npm --prefix server test", "where": ".github/workflows/ci.yml", "source": "ci"}],
    "ci": [{"file": ".github/workflows/ci.yml", "kind": "github",
            "jobs": [{"id": "test", "name": "Server tests"}, {"id": "lint", "name": "Lint"}, {"id": "build"}],
            "run": ["npm --prefix server test"]}],
    "hooks": {"manager": "", "hooks_path": None, "own": ["pre-commit"]},
    "agent_files": ["AGENTS.md", "CLAUDE.md", ".claude/settings.json"],
    "pr_template": None,
    "shared": ["package-lock.json", ".github/workflows/ci.yml"],
    "left_alone": ["node_modules/", "dist/"],
    "tools_missing": [], "remote": None,
}
PROPOSALS = [
    {"file": ".gitignore", "what": "13 lines the kit's folders need ignored"},
    {"file": ".claude/settings.json", "what": "the guard hook, so agents' commands are checked", "command": "git apply .uak/adopt/proposed.patch"},
    {"file": "AGENTS.md", "what": "one line that points at the kit's rules", "command": "echo 'Kit rules: .uak/AGENTS.kit.md' >> AGENTS.md"},
]
FACTS = {
    "pilot": "server/", "proposals": PROPOSALS,
    "check": {"command": "npm --prefix server test", "result": "pass"},
    "ci": {"workflow": ".github/workflows/uak.yml"},
    "secrets": [{"path": "test/fixtures/aws.txt", "line": 1, "rule": "SEC_CLOUD_ACCESS"}],
}


# Reading the Markdown back, as CommonMark and GFM do, for the constructs the writer uses: a code span (a run of N backticks
# up to the next run of exactly N; one space stripped from each side when both sides are spaces and it is not all spaces),
# a backslash before ASCII punctuation, the character reference &#32;, spaces at the end of a line dropped, and a table row
# split on its pipes (cells()). Outside a code span, an unescaped character that can open markup is read as markup, never
# as text: `<` before a letter, `/`, `!` or `?` (raw HTML, an autolink), an entity such as `&amp;`, `[` (a link, an
# image), `*`, `_` or `~` before a character that is not a space (emphasis, strikethrough), and GFM's extended autolinks
# (`http://`, `https://`, `ftp://`, `www.`, `mailto:`, `xmpp:`, an address with `@`). That is stricter than GFM (a lone
# `*x` renders as text there); the writer escapes every one, so a case passes only when no reader can see markup.
# Cross-checked against markdown-it-py and marked (GFM).
PUNCT = set("!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~")
AUTOLINK = re.compile(r"(?i)(https?://|ftp://|www\.|mailto:|xmpp:)|[A-Za-z0-9._+-]@[A-Za-z0-9]")


def opens_markup(s, i):
    c, nxt = s[i], s[i + 1:i + 2]
    if c == "<":
        return bool(re.match(r"[A-Za-z/!?]", nxt))
    if c == "&":
        return bool(re.match(r"&(#[0-9]{1,7}|#[xX][0-9a-fA-F]{1,6}|[A-Za-z][A-Za-z0-9]*);", s[i:]))
    if c == "[":
        return True
    if c in "*_~":
        return nxt not in ("", " ")
    return False


def inline(s):
    """[(kind, text)]: kind is "code", "text" or "markup" (what a reader would not show as the characters written)."""
    out, buf, raw, i = [], [], [], 0
    s = s.rstrip(" ")

    def unescaped_run():
        # an autolink is found in a run of text with no escape in it (an escape breaks the run in every reader)
        if AUTOLINK.search("".join(raw)):
            out.append(("markup", "".join(raw)))
        del raw[:]
    while i < len(s):
        c = s[i]
        if c == "\\" and i + 1 < len(s) and s[i + 1] in PUNCT:
            unescaped_run()
            buf.append(s[i + 1])
            i += 2
        elif s.startswith("&#32;", i):
            unescaped_run()
            buf.append(" ")
            i += 5
        elif c != "`" and opens_markup(s, i):
            out.append(("markup", c))
            buf.append(c)
            raw.append(c)
            i += 1
        elif c == "`":
            unescaped_run()
            j = i
            while j < len(s) and s[j] == "`":
                j += 1
            n, k, close = j - i, j, -1
            while k < len(s):
                if s[k] != "`":
                    k += 1
                    continue
                m = k
                while m < len(s) and s[m] == "`":
                    m += 1
                if m - k == n:
                    close = k
                    break
                k = m
            if close < 0:
                buf.append(s[i:j])
                i = j
                continue
            body = s[j:close]
            if len(body) >= 2 and body[0] == " " and body[-1] == " " and body.strip(" "):
                body = body[1:-1]
            if buf:
                out.append(("text", "".join(buf)))
                buf = []
            out.append(("code", body))
            i = close + n
        else:
            buf.append(c)
            raw.append(c)
            i += 1
    unescaped_run()
    if buf:
        out.append(("text", "".join(buf)))
    return out


def plain(nodes):
    expect(not [t for k, t in nodes if k == "markup"], "a reader sees markup, not the characters written: %r" % (nodes,))
    return nodes


def codes(nodes):
    return [t for k, t in plain(nodes) if k == "code"]


def flat(nodes):
    return "".join(t for _, t in plain(nodes))


def split_row(s, parity):
    """GFM readers split a row on its pipes in two ways. marked: a pipe after an ODD number of backslashes is escaped (it
    counts their parity). markdown-it and cmark-gfm: a pipe right after a backslash is escaped, whatever came before it.
    An escaped pipe loses the one backslash before it and is part of the cell."""
    parts, cur = [], []
    for i, c in enumerate(s):
        if c != "|":
            cur.append(c)
            continue
        n = len(s[:i]) - len(s[:i].rstrip("\\"))
        if (n % 2 == 1) if parity else n >= 1:
            cur[-1] = "|"
        else:
            parts.append("".join(cur))
            cur = []
    parts.append("".join(cur))
    return parts


def cells(row):
    """The cells of one GFM table row, each read as inline content; both ways of splitting must give the same cells."""
    s = row.strip()
    expect(s.startswith("|") and s.endswith("|") and not s.endswith("\\|"), "not a table row: %r" % row)
    by_parity, by_neighbour = split_row(s[1:-1], True), split_row(s[1:-1], False)
    expect(by_parity == by_neighbour, "GFM readers split this row differently: %r" % row)
    return [inline(p.strip(" ")) for p in by_parity]


def section(text, title):
    """The lines of the section `## TITLE` (up to the next `## `)."""
    lines = text.splitlines()
    i = [n for n, l in enumerate(lines) if l == "## " + title]
    expect(len(i) == 1, "one section %r: %s" % (title, text[:600]))
    out = []
    for l in lines[i[0] + 1:]:
        if l.startswith("## "):
            break
        out.append(l)
    return out


def table_rows(text, title):
    return [cells(l) for l in section(text, title) if l.startswith("|") and not l.startswith("|---")][1:]


def items_of(text, title):
    return [inline(l[2:]) for l in section(text, title) if l.startswith("- ")]


def put(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="")


def project(r):
    """The Node monorepo, the kit installed plainly, the kit's PROJECT.md and OWNERS.md removed, a one-task backlog."""
    d = repo(r, "node-monorepo")
    put(d / "README.md", "# Pásala\n\n" + PURPOSE_SENTENCE + "\n")
    put(d / "AGENTS.md", "# Rules\nUse tabs.\n")
    put(d / "package.json", json.dumps({"name": "pasala", "private": True, "workspaces": ["server", "web"]}) + "\n")
    put(d / "package-lock.json", "{}\n")
    put(d / "server/package.json", json.dumps({"name": "server", "scripts": {"test": "node --test"}}) + "\n")
    put(d / "server/index.js", "module.exports = (a, b) => a + b;\n")
    put(d / "server/test/sum.test.js", "const t = require('node:test'); const a = require('node:assert');\n"
        "t('sum', () => a.equal(require('../index.js')(1, 2), 3));\n")
    put(d / "web/package.json", json.dumps({"name": "web"}) + "\n")
    put(d / "web/main.js", "console.log('web');\n")
    put(d / ".github/workflows/ci.yml", "name: ci\non: [push]\njobs:\n  test:\n    name: Server tests\n    runs-on: ubuntu-latest\n"
        "    steps:\n      - run: npm --prefix server test\n")
    r.g(d, "add", "-A")
    r.g(d, "commit", "-q", "-m", "first")
    put(d / "server/extra.js", "module.exports = 1;\n")
    r.g(d, "add", "-A")
    r.g(d, "commit", "-q", "-m", "second")
    put(d / ".git/hooks/pre-commit", "#!/bin/sh\nexit 0\n")
    os.chmod(d / ".git/hooks/pre-commit", 0o755)
    put(d / "web/more.js", "console.log('more');\n")
    r.g(d, "add", "-A")
    r.g(d, "commit", "-q", "-m", "third")
    e = r.env.copy()
    e["UAK_EXTERNAL_SKILLS"] = "off"
    out = subprocess.run([r.bash, str(r.package.parent / "install.sh"), "--mode", "marathon", str(d)], capture_output=True, text=True,
                         errors="replace", env=e, timeout=240, stdin=subprocess.DEVNULL)
    expect(out.returncode == 0, "install failed: " + out.stdout[-400:] + out.stderr[-400:])
    (d / ".uak/PROJECT.md").unlink()
    (d / ".uak/OWNERS.md").unlink()
    put(d / ".uak/TASKS.md", "# TASKS\n\n## T-001 · the first task\n\n- **Type:** feature\n- **Priority:** P1\n- **Estimate:** 1 h\n"
        "- **Depends on:** None\n- **Paths:** server/index.js\n- **Verify:** `true`\n")
    return d


def inputs(d, reader=READER, facts=FACTS):
    """The two JSON files go beside the project, never in it (a read-only root must stay untouched)."""
    d = d.parent / (d.name + ".in")
    put(d / "reader.json", json.dumps(reader))
    put(d / "facts.json", json.dumps(facts))
    return d / "reader.json", d / "facts.json"


def write(r, d, reader=READER, facts=FACTS, writer=None):
    rj, fj = inputs(d, reader, facts)
    w = writer or (d / ".uak/bin/lib/adopt_write.py")
    return subprocess.run(["python3", "-I", str(w), str(d), str(rj), str(fj)], capture_output=True, text=True, errors="replace",
                          env=r.env, timeout=60, stdin=subprocess.DEVNULL)


def adopted(r):
    """The monorepo with the four files written, once for every test that only reads them."""
    if not hasattr(r, "_adopted"):
        r._adopted = None
        d = project(r)
        out = write(r, d)
        expect(out.returncode == 0, "the writer failed: %s %s" % (out.stdout[-400:], out.stderr[-400:]))
        r._adopted = d
    expect(r._adopted is not None, "the project could not be built or written (see the first failure)")
    return r._adopted


def cfg(r, d, file, key):
    out = subprocess.run([r.bash, "-c", '. "$1"; uak_cfg "$2" "$3"', "x", str(r.package / ".uak/bin/lib/config.sh"), str(file), key],
                         capture_output=True, text=True, errors="replace", env=r.env, timeout=30)
    return out.stdout.strip()


def read(d, name):
    return (d / name).read_text(encoding="utf-8")


def project_md_is_short_and_has_no_placeholder(r):
    d = adopted(r)
    text = read(d, ".uak/PROJECT.md")
    n = len(text.splitlines())
    expect(n <= 40, "PROJECT.md has %d lines, at most 40" % n)
    expect(not re.search(r"<[^<>\n]*>", text), "a <...> placeholder is left: %s" % re.findall(r"<[^<>\n]*>", text))
    purpose = [l for l in text.splitlines() if "README.md" in l]
    expect(purpose, "one line of purpose points to README.md")
    expect("party game" not in text and "Pásala" not in text, "no text is copied from the README")
    f = d / ".uak/PROJECT.md"
    want = {"Mode": "marathon", "Backlog-Approved": "no", "Test-First": "yes", "Plan-Channel": "claims", "Pilot-Paths": "server/"}
    for k, v in want.items():
        expect(cfg(r, d, f, k) == v, "%s reads back %r, wanted %r" % (k, cfg(r, d, f, k), v))
    marathon = read(r.package, ".uak/templates/PROJECT.marathon.md")
    block = marathon[marathon.index("```text"):]
    for k in re.findall(r"^([A-Z][A-Za-z-]+): ", block, re.M):
        expect(re.search(r"^%s: " % re.escape(k), text, re.M), "the key %s of the marathon block is missing" % k)
    expect(re.search(r"^# Merge-Engine-Checks: .*Server tests.*Lint.*build", text, re.M),
           "the commented Merge-Engine-Checks line names the CI jobs by name, else by id: " + text[-700:])
    expect(cfg(r, d, f, "Merge-Engine-Checks") == "", "the line stays a comment until a human turns Merge-Engine: ci on")
    expect(cfg(r, d, f, "Merge-Engine") == "", "Merge-Engine is not set")
    return "%d lines" % n


def plan_channel_is_claims_and_pilot_is_set(r):
    d = adopted(r)
    f = d / ".uak/PROJECT.md"
    expect(cfg(r, d, f, "Plan-Channel") == "claims", "the plan is published on claims, without a pull request")
    expect(cfg(r, d, f, "Pilot-Paths") == "server/", "the pilot is the --pilot value")
    # no pilot: a dash; a bare project, the package's own writer
    bare = r.scratch / "bare"
    (bare / ".uak").mkdir(parents=True)
    out = write(r, bare, facts=dict(FACTS, pilot=None), writer=r.package / ".uak/bin/lib/adopt_write.py")
    expect(out.returncode == 0, "no pilot: " + out.stderr[-300:])
    expect(cfg(r, d, bare / ".uak/PROJECT.md", "Pilot-Paths") == "-", "no pilot is a dash")
    other = r.scratch / "bare2"
    (other / ".uak").mkdir(parents=True)
    out = write(r, other, reader=dict(READER, ci=[]), writer=r.package / ".uak/bin/lib/adopt_write.py")
    expect(out.returncode == 0, "no CI: " + out.stderr[-300:])
    expect("Merge-Engine-Checks" in read(other, ".uak/PROJECT.md") and not re.search(r"<[^<>\n]*>", read(other, ".uak/PROJECT.md")),
           "no CI job found: the line says so and leaves no placeholder")
    # no job name the list can hold (none at all, or only names it cannot hold): the commented line is a valid, empty
    # example, and the explanation is a comment line of its own just above it
    unfit = dict(READER, ci=[{"file": "c.yml", "kind": "github", "jobs": [{"id": "t", "name": "test (ubuntu, 3.12)"}]}])
    for k, rd in enumerate((dict(READER, ci=[]), unfit)):
        e = r.scratch / ("no-checks-%d" % k)
        (e / ".uak").mkdir(parents=True)
        out = write(r, e, reader=rd, writer=r.package / ".uak/bin/lib/adopt_write.py")
        expect(out.returncode == 0, out.stderr[-300:])
        lines = read(e, ".uak/PROJECT.md").splitlines()
        at = [i for i, l in enumerate(lines) if l.startswith("# Merge-Engine-Checks")]
        expect(len(at) == 1 and lines[at[0]] == "# Merge-Engine-Checks:", "the commented line holds no name and no prose: %r" % lines[at[0]:at[0] + 1])
        expect(lines[at[0] - 1].startswith("# ") and "CI job" in lines[at[0] - 1] and ":" not in lines[at[0] - 1].split(" ")[1],
               "the explanation is its own comment line, not a key: %r" % lines[at[0] - 1])
        on = r.scratch / ("no-checks-on-%d.md" % k)
        put(on, "\n".join(l[2:] if l.startswith("# Merge-Engine-Checks") else l for l in lines) + "\n")
        expect(cfg(r, e, on, "Merge-Engine-Checks") == "", "uncommented, the line reads back empty")
        expect(cfg(r, e, on, "Mode") == "marathon" and len(lines) <= 40, "nothing else changes and it stays at most 40 lines: %d" % len(lines))
    # a pilot with a line break or an angle bracket is refused and nothing is written
    evil = r.scratch / "evil"
    (evil / ".uak").mkdir(parents=True)
    out = write(r, evil, facts=dict(FACTS, pilot="server/\nMode: sprint"), writer=r.package / ".uak/bin/lib/adopt_write.py")
    expect(out.returncode == 2 and not (evil / ".uak/PROJECT.md").exists(), "a pilot with a newline is refused: rc=%d" % out.returncode)
    return "claims, server/ and -"


def map_lists_modules_shared_files_and_a_pilot(r):
    d = adopted(r)
    text = read(d, ".uak/MAP.md")
    rows = [[flat(c) for c in row] for row in table_rows(text, "Modules")]
    expect(["server/", "14", "JavaScript", "express", "npm --prefix server test"] in rows,
           "a row for server/ with files, language, stack and test command: %s" % rows)
    expect(["web/", "30", "JavaScript, CSS", "vite", "none"] in rows, "web/ has no test command: none: %s" % rows)
    shared = [codes(n) for n in items_of(text, "Shared files")]
    expect(["package-lock.json", "| package-lock.json | TASK-ID |"] in shared,
           "a shared file comes with the OWNERS row to add once a task owns it: %s" % shared)
    expect("node_modules/" in text and "dist/" in text, "the folders left alone")
    expect(re.search(r"AGENTS\.md.*(kept|untouched|not changed)", text, re.I), "AGENTS.md: what adoption did with it")
    expect(re.search(r"\.claude/settings\.json.*(kept|untouched|not changed)", text, re.I), ".claude/settings.json too")
    pilot = text[text.lower().index("pilot"):]
    expect("proposal" in pilot.lower() and "server/" in pilot, "the pilot is said as a proposal: " + pilot[:400])
    expect("web/" not in pilot.split("\n\n")[0], "the module with no test command is not the pilot")
    # the smallest module with a test command is the proposal, whatever the order
    two = dict(READER, modules=[
        {"path": "a/", "files": 90, "languages": ["Go"], "stack": "go", "test": "go test ./..."},
        {"path": "b/", "files": 5, "languages": ["Go"], "stack": "go", "test": "go test ./b/..."},
        {"path": "c/", "files": 1, "languages": ["Go"], "stack": "go", "test": None}])
    bare = r.scratch / "small"
    (bare / ".uak").mkdir(parents=True)
    out = write(r, bare, reader=two, writer=r.package / ".uak/bin/lib/adopt_write.py")
    expect(out.returncode == 0, out.stderr[-300:])
    m = read(bare, ".uak/MAP.md")
    expect("`b/`" in m[m.lower().index("proposed pilot"):], "the smallest module that has a test command: " + m[-600:])
    none = dict(READER, modules=[{"path": "c/", "files": 1, "languages": ["Go"], "stack": "go", "test": None}])
    bare = r.scratch / "nopilot"
    (bare / ".uak").mkdir(parents=True)
    expect(write(r, bare, reader=none, writer=r.package / ".uak/bin/lib/adopt_write.py").returncode == 0, "no module with a test")
    expect("no pilot is proposed" in read(bare, ".uak/MAP.md").lower(), "no test command anywhere: no pilot is proposed")
    return "2 modules, 2 shared"


def owners_has_no_row_for_a_missing_task(r):
    d = adopted(r)
    text = read(d, ".uak/OWNERS.md")
    tpl = read(r.package, ".uak/templates/OWNERS.template.md")
    head = tpl[:tpl.index("| pyproject.toml")]
    expect(text.startswith(head), "the header of the template, as it is: " + text[:300])
    rows = [l for l in text.splitlines() if l.startswith("|") and not l.startswith("| Pattern") and not l.startswith("|---")]
    expect(not rows, "no row: %s" % rows)
    expect("HACK-" not in text, "no row names a task that does not exist")
    lint = subprocess.run([r.bash, ".uak/bin/uak", "lint"], cwd=d, capture_output=True, text=True, errors="replace", env=r.env,
                          timeout=120, stdin=subprocess.DEVNULL)
    expect("owner not in TASKS" not in lint.stdout + lint.stderr, "lint is quiet about owners: " + (lint.stdout + lint.stderr)[-500:])
    # the same project with the kit's own OWNERS.md: the message the file exists to prevent
    control = r.scratch / "control"
    shutil.copytree(d, control, symlinks=True)
    shutil.copy(r.package / ".uak/templates/OWNERS.template.md", control / ".uak/OWNERS.md")
    lint = subprocess.run([r.bash, ".uak/bin/uak", "lint"], cwd=control, capture_output=True, text=True, errors="replace", env=r.env,
                          timeout=120, stdin=subprocess.DEVNULL)
    expect("owner not in TASKS" in lint.stdout + lint.stderr, "the template's rows do trip lint here: " + (lint.stdout + lint.stderr)[-400:])
    return "0 rows"


def the_report_says_every_proposal_with_its_command(r):
    d = adopted(r)
    text = read(d, ".uak/ADOPTION.md")
    n = len(text.splitlines())
    expect(n <= 60, "ADOPTION.md has %d lines, at most 60" % n)
    for p in PROPOSALS:
        expect(p["file"] in text and p["what"] in text, "the proposal for %s is told" % p["file"])
    expect(text.count("git apply .uak/adopt/proposed.patch") >= 2, "the patch command appears for the proposals that ride on it")
    expect("echo 'Kit rules: .uak/AGENTS.kit.md' >> AGENTS.md" in text, "a proposal's own one-line command is shown as given")
    expect(".gitignore" in text and "git apply .uak/adopt/proposed.patch" in text, "a proposal with no command of its own gets the patch")
    found = [n for n in items_of(text, "Secrets already in the history")]
    expect(codes(found[0]) == ["test/fixtures/aws.txt", "SEC_CLOUD_ACCESS"] and "line 1" in flat(found[0]),
           "a secret finding: path, line, rule: %s" % found)
    expect(re.search(r"rotate", text, re.I), "a real secret is rotated")
    expect("secret-exception" in text, "and a false positive has its command")
    only = text[text.lower().index("only you decide"):]
    for word in ("pilot", "proposal", "secret"):
        expect(word in only.lower(), "what only the human decides names the %s" % word)
    expect("npm --prefix server test" in text and "pass" in text, "the own check and its result")
    expect(text.rstrip().splitlines()[-1].strip("` ") == "bash .uak/bin/uak start", "the last line is the next command")
    expect(not re.search(r"/home/|/tmp/|@", text), "no absolute path or address")
    # a red check is said, never called pass
    red = r.scratch / "red"
    (red / ".uak").mkdir(parents=True)
    out = write(r, red, facts=dict(FACTS, check={"command": "npm test", "result": "red", "exit": 3}, secrets=[]),
                writer=r.package / ".uak/bin/lib/adopt_write.py")
    expect(out.returncode == 0, out.stderr[-300:])
    t = read(red, ".uak/ADOPTION.md")
    expect(re.search(r"red.*3", t, re.I) and "pass" not in t.lower().replace("passes", ""), "red with its exit code, no word pass: " + t)
    # many findings are counted and pointed to
    W = r.package / ".uak/bin/lib/adopt_write.py"
    many = r.scratch / "many"
    (many / ".uak").mkdir(parents=True)
    big = dict(FACTS, secrets=[{"path": "s%d" % i, "line": i + 1, "rule": "R"} for i in range(200)])
    expect(write(r, many, facts=big, writer=W).returncode == 0, "many findings")
    m = read(many, ".uak/ADOPTION.md")
    expect(len(m.splitlines()) <= 60 and "194 more findings" in m and "secret-scan --tracked" in m, "findings counted: %d" % len(m.splitlines()))
    ok = r.scratch / "nineteen"
    (ok / ".uak").mkdir(parents=True)
    expect(write(r, ok, facts=dict(FACTS, secrets=[], proposals=[{"file": "f%d" % i, "what": "w"} for i in range(19)]), writer=W).returncode == 0
           and len(read(ok, ".uak/ADOPTION.md").splitlines()) <= 60 and "more proposals" not in read(ok, ".uak/ADOPTION.md")
           and "## Proposals" not in read(ok, ".uak/MAP.md"), "19 proposals fit, all shown, none moved to the map")
    return "%d lines" % n


def proposals_past_the_cap_are_counted_and_listed_in_the_map(r):
    """60 lines hold what they can, each proposal whole with its command; the rest are counted and the map lists all of
    them, so nothing is refused for a number the person cannot change."""
    W = r.package / ".uak/bin/lib/adopt_write.py"
    long = "printf '%s\\n' " + "y" * 3000 + " | git apply -"
    props = [{"file": "f%d.txt" % i, "what": "w%d" % i, "command": ("echo %d >> f%d.txt" % (i, i)) if i % 3 else long} for i in range(200)]
    jobs = [{"id": "t", "name": "test (ubuntu, 3.12)"}, {"id": "u", "name": "Lint"}]
    d = r.scratch / "overfull"
    (d / ".uak").mkdir(parents=True)
    out = write(r, d, reader=dict(READER, ci=[{"file": "ci.yml", "kind": "github", "jobs": jobs}]), facts=dict(FACTS, proposals=props), writer=W)
    expect(out.returncode == 0, "too many proposals is not a refusal: %s" % out.stderr[-300:])
    a = read(d, ".uak/ADOPTION.md")
    n = len(a.splitlines())
    expect(n <= 60, "ADOPTION.md has %d lines" % n)
    shown = [l for l in section(a, "Proposals (nothing is applied)") if l.startswith("  apply: ")]
    expect(shown and [codes(inline(l[len("  apply: "):]))[0] for l in shown] == [p["command"] for p in props[:len(shown)]],
           "each shown proposal has its whole command")
    rest = 200 - len(shown)
    expect(re.search(r"^- and %d more proposals, not shown here: \.uak/MAP\.md, section Proposals, lists all 200 with their commands$" % rest, a, re.M),
           "the rest are counted and the place of the whole list is named: " + a)
    m = read(d, ".uak/MAP.md")
    listed = [l for l in section(m, "Proposals (nothing is applied)") if l.startswith("  apply: ")]
    expect([codes(inline(l[len("  apply: "):]))[0] for l in listed] == [p["command"] for p in props], "the map lists all 200, whole")
    files = [codes(i)[0] for i in items_of(m, "Proposals (nothing is applied)")]
    expect(files == [p["file"] for p in props], "with their files")
    expect("above and in .uak/MAP.md" in a, "what only the human decides points at both")
    return "%d shown, %d in the map" % (len(shown), rest)


def the_writer_never_writes_over_a_file(r):
    w = r.package / ".uak/bin/lib/adopt_write.py"
    for name in FILES:
        d = r.scratch / ("over-" + Path(name).stem)
        (d / ".uak").mkdir(parents=True)
        put(d / name, "the team's own\n")
        out = write(r, d, writer=w)
        expect(out.returncode == 2, "%s exists: rc=%d %s" % (name, out.returncode, out.stderr[-200:]))
        expect(name in out.stderr + out.stdout, "the refusal names the file")
        expect(read(d, name) == "the team's own\n", "%s is as it was" % name)
        others = [f for f in FILES if f != name and (d / f).exists()]
        expect(not others, "nothing else is written: %s" % others)
    # a symlink in the place of a file is a file that exists
    d = r.scratch / "over-link"
    (d / ".uak").mkdir(parents=True)
    try:
        os.symlink(str(d / "nowhere"), str(d / ".uak/MAP.md"))
        link = True
    except (OSError, NotImplementedError):
        link = False
    if link:
        expect(write(r, d, writer=w).returncode == 2 and not (d / ".uak/PROJECT.md").exists(), "a dangling link is not written through")
    # bad input writes nothing
    d = r.scratch / "bad"
    (d / ".uak").mkdir(parents=True)
    put(d / "reader.json", "{not json")
    put(d / "facts.json", "{}")
    out = subprocess.run(["python3", "-I", str(w), str(d), str(d / "reader.json"), str(d / "facts.json")], capture_output=True, text=True,
                         errors="replace", env=r.env, timeout=60)
    expect(out.returncode == 2 and not any((d / f).exists() for f in FILES), "a reader that is not JSON: refused, nothing written")
    out = subprocess.run(["python3", "-I", str(w), str(d)], capture_output=True, text=True, errors="replace", env=r.env, timeout=60)
    expect(out.returncode == 2, "the arguments are ROOT READER FACTS")
    # a second run on the adopted project changes nothing
    a = adopted(r)
    before = {f: read(a, f) for f in FILES}
    out = write(r, a)
    expect(out.returncode == 2 and before == {f: read(a, f) for f in FILES}, "a second run refuses and changes nothing")
    return "4 files, 3 bad inputs"


def commands_are_written_exactly(r):
    W = r.package / ".uak/bin/lib/adopt_write.py"
    long = "echo " + "x" * 400 + " | wc -c"
    cmds = ["cat a.patch | git apply -", long, "git apply `echo p`", "sh -c 'echo ``` | cat'", "git apply -- 'ü ñ.patch' && true || false",
            "a  b   c  ", " a ", " lead", "trail ", "`x`", "``", "a\\|b", "x\\", "<b>&amp;</b> *e* _u_ [l](u)"]
    for check in ("npm test | tee log; echo `date`", " npm test "):
        d = r.scratch / ("exact-%d" % len(check))
        (d / ".uak").mkdir(parents=True)
        facts = dict(FACTS, proposals=[{"file": "f%d" % i, "what": "w", "command": c} for i, c in enumerate(cmds)],
                     check={"command": check, "result": "pass"}, ci={"exception": " bash x | y --reason 'a  b' "})
        out = write(r, d, facts=facts, writer=W)
        expect(out.returncode == 0, out.stderr[-300:])
        text = read(d, ".uak/ADOPTION.md")
        got = [codes(inline(l[len("  apply: "):])) for l in text.splitlines() if l.startswith("  apply: ")]
        expect(got == [[c] for c in cmds], "each command reads back byte for byte: %r" % [g for g, c in zip(got, cmds) if g != [c]])
        own = [l for l in text.splitlines() if l.startswith("- The project's own check")]
        expect(len(own) == 1 and codes(inline(own[0][2:])) == [check], "the check command reads back whole: %r" % own)
        ex = [l for l in text.splitlines() if l.startswith("A real secret")]
        expect(len(ex) == 1 and codes(inline(ex[0])) == [" bash x | y --reason 'a  b' "], "the exception command reads back whole: %r" % ex)
    for b, bad in enumerate(("a\nb", "a\rb", "a\x1bb", "a\u2028b", "a\x85b", "a\x00b", "a\ud800b", ["a"], 7, "", "   ")):
        for where, f in (("proposal", dict(FACTS, proposals=[{"file": "f", "what": "w", "command": bad}])),
                         ("check", dict(FACTS, check={"command": bad, "result": "pass"})),
                         ("exception", dict(FACTS, ci={"exception": bad}))):
            if where == "check" and bad == "":
                continue    # no check command: the line names none
            e = r.scratch / ("badcmd-%s-%d" % (where, b))
            (e / ".uak").mkdir(parents=True)
            out = write(r, e, facts=f, writer=W)
            expect(out.returncode == 2 and not any((e / x).exists() for x in FILES) and "Traceback" not in out.stderr,
                   "%s command %r is refused, not changed: rc=%d %s" % (where, bad, out.returncode, out.stderr[-200:]))
    e = r.scratch / "badpath"
    (e / ".uak").mkdir(parents=True)
    out = write(r, e, facts=dict(FACTS, ci={}, secrets=[{"path": "a\nb", "line": 1, "rule": "R"}]), writer=W)
    expect(out.returncode == 2, "the exception command is built from a path with a line break: refused")
    return "%d commands" % len(cmds)


def an_unusable_root_is_a_plain_refusal(r):
    W = r.package / ".uak/bin/lib/adopt_write.py"
    def refused(d, why):
        out = write(r, d, writer=W)
        expect(out.returncode == 2 and "Traceback" not in out.stderr and len(out.stderr.strip().splitlines()) == 1,
               "%s: one plain line and exit 2, got rc=%d %r" % (why, out.returncode, out.stderr[-300:]))
        expect("wrote" not in out.stdout, "%s: nothing says it wrote" % why)
        return out
    d = r.scratch / "uak-is-a-file"
    d.mkdir()
    put(d / ".uak", "a file\n")
    out = refused(d, ".uak is a file")
    expect(".uak exists and is not a folder" in out.stderr, "the refusal says what is wrong: %r" % out.stderr)
    expect(read(d, ".uak") == "a file\n", "and it is as it was")
    d = r.scratch / "uak-dangling"
    d.mkdir()
    try:
        os.symlink(str(d / "nowhere"), str(d / ".uak"))
        refused(d, ".uak is a dangling link")
        expect(not (d / "nowhere").exists(), "nothing is created through the link")
    except (OSError, NotImplementedError):
        pass
    if os.name != "nt" and hasattr(os, "geteuid") and os.geteuid() != 0:
        d = r.scratch / "read-only-root"
        d.mkdir()
        os.chmod(d, 0o555)
        try:
            refused(d, "a read-only root")
        finally:
            os.chmod(d, 0o755)
        expect(not (d / ".uak").exists(), "no .uak left behind")
        # a .uak the writer did not make stays; one it made is removed when the third file cannot be written
        d = r.scratch / "read-only-uak"
        (d / ".uak").mkdir(parents=True)
        os.chmod(d / ".uak", 0o555)
        try:
            refused(d, "a read-only .uak")
        finally:
            os.chmod(d / ".uak", 0o755)
        expect((d / ".uak").is_dir() and not any((d / f).exists() for f in FILES), "the folder that was there stays, empty")
    d = r.scratch / "no-root"
    out = subprocess.run(["python3", "-I", str(W), str(d), str(d / "r.json"), str(d / "f.json")], capture_output=True, text=True, env=r.env)
    expect(out.returncode == 2 and "Traceback" not in out.stderr, "a root that does not exist")
    return "file, link, read-only"


def a_rollback_says_nothing_was_written(r):
    """The fourth file cannot be created (a folder holds its name's place after the check): the three are removed, the
    .uak the writer made is removed, and nothing says 'wrote'."""
    W = r.package / ".uak/bin/lib/adopt_write.py"
    code = ("import builtins, os, runpy, sys\n"
            "real = builtins.open\n"
            "def fake(p, mode='r', *a, **k):\n"
            "    if str(p).endswith('ADOPTION.md') and mode == 'xb':\n"
            "        real(p, 'wb').close()  # somebody made it between the check and the write\n"
            "    return real(p, mode, *a, **k)\n"
            "builtins.open = fake\n"
            "sys.argv = sys.argv[1:]\n"
            "runpy.run_path(sys.argv[0], run_name='__main__')\n")
    d = r.scratch / "rollback"
    d.mkdir()
    rj, fj = inputs(d)
    out = subprocess.run(["python3", "-I", "-c", code, str(W), str(d), str(rj), str(fj)], capture_output=True, text=True, env=r.env, timeout=60)
    expect(out.returncode == 2, "the write failed: rc=%d %s" % (out.returncode, out.stderr[-300:]))
    expect("wrote" not in out.stdout, "nothing printed says wrote: %r" % out.stdout)
    expect(not any((d / f).is_file() for f in FILES[:3]), "the three files that were written are gone")
    expect((d / ".uak/ADOPTION.md").is_file() and (d / ".uak").is_dir(), "the file somebody else made is not ours to remove, so its folder stays")
    # without that file: the folder the writer made is removed with the files
    code2 = code.replace("real(p, 'wb').close()  # somebody made it between the check and the write", "raise PermissionError(13, 'denied')")
    e = r.scratch / "rollback2"
    e.mkdir()
    rj, fj = inputs(e)
    out = subprocess.run(["python3", "-I", "-c", code2, str(W), str(e), str(rj), str(fj)], capture_output=True, text=True, env=r.env, timeout=60)
    expect(out.returncode == 2 and "wrote" not in out.stdout and not (e / ".uak").exists(), "the folder the writer made is removed: %s" % out.stderr[-200:])
    return "rolled back"


CONTROL = ["a\nb", "a\rb", "a\tb", "a\x00b", "e\x1bc", "a\x7fb", "n\x85o", "a\x9bb", "l\u2028m", "z\u2029y", "a\ud800b", "a\udfffb"]


def every_place():
    """Each place a value from the input is shown: a function from the value to (READER, FACTS)."""
    mod = dict(READER["modules"][0])
    return {
        "module path": lambda v: (dict(READER, modules=[dict(mod, path=v)]), FACTS),
        "language": lambda v: (dict(READER, modules=[dict(mod, languages=["Go", v])]), FACTS),
        "stack": lambda v: (dict(READER, modules=[dict(mod, stack=v)]), FACTS),
        "module test": lambda v: (dict(READER, modules=[dict(mod, test=v)]), FACTS),
        "shared": lambda v: (dict(READER, shared=["a.lock", v]), FACTS),
        "left alone": lambda v: (dict(READER, left_alone=[v]), FACTS),
        "agent file": lambda v: (dict(READER, agent_files=[v]), FACTS),
        "job name": lambda v: (dict(READER, ci=[{"file": "c.yml", "kind": "github", "jobs": [{"id": "t", "name": v}]}]), FACTS),
        "job id": lambda v: (dict(READER, ci=[{"file": "c.yml", "kind": "github", "jobs": [{"id": v, "name": None}]}]), FACTS),
        "proposal file": lambda v: (READER, dict(FACTS, proposals=[{"file": v, "what": "w"}])),
        "proposal what": lambda v: (READER, dict(FACTS, proposals=[{"file": "f", "what": v}])),
        "secret path": lambda v: (READER, dict(FACTS, secrets=[{"path": v, "line": 1, "rule": "R"}])),
        "secret rule": lambda v: (READER, dict(FACTS, secrets=[{"path": "p", "line": 1, "rule": v}])),
        "hidden secret": lambda v: (READER, dict(FACTS, secrets=[{"path": "p%d" % i, "line": 1, "rule": "R"} for i in range(8)] +
                                                  [{"path": v, "line": 1, "rule": "R"}])),
        "pilot": lambda v: (READER, dict(FACTS, pilot=v)),
    }


def refused_everywhere(r, places, bads, tag):
    W = r.package / ".uak/bin/lib/adopt_write.py"
    n = 0
    for where, make in places.items():
        for c, bad in enumerate(bads):
            reader, facts = make(bad)
            e = r.scratch / ("%s-%s-%d" % (tag, where.replace(" ", "-"), c))
            (e / ".uak").mkdir(parents=True)
            out = write(r, e, reader=reader, facts=facts, writer=W)
            expect(out.returncode == 2 and not any((e / x).exists() for x in FILES) and "Traceback" not in out.stderr
                   and len(out.stderr.strip().splitlines()) == 1 and "wrote" not in out.stdout,
                   "%s %r: refused in one line, nothing written: rc=%d %r" % (where, bad, out.returncode, out.stderr[-300:]))
            n += 1
    return n


def control_characters_are_refused_everywhere(r):
    """A control or line-end character (C0, DEL, C1, U+2028, U+2029, a lone surrogate) in any value the writer would show:
    exit 2, one plain line, nothing written. Never a space in its place."""
    W = r.package / ".uak/bin/lib/adopt_write.py"
    places = every_place()
    n = refused_everywhere(r, places, CONTROL, "ctl")
    # the same places with a plain value are written (the refusal is the character's, not the place's)
    for where, make in places.items():
        reader, facts = make("plain-value")
        e = r.scratch / ("ctl-ok-%s" % where.replace(" ", "-"))
        (e / ".uak").mkdir(parents=True)
        out = write(r, e, reader=reader, facts=facts, writer=W)
        expect(out.returncode == 0, "%s with a plain value: %s" % (where, out.stderr[-300:]))
    return "%d refusals" % n


def direction_controls_are_refused_zero_width_is_kept(r):
    """U+202A..U+202E and U+2066..U+2069 (embeddings, overrides, isolates) reorder what follows them on screen: a name that
    holds one misleads a person even when written exactly, so it is refused like a control character, in every place.
    Zero-width characters and the neighbours of those ranges are written as they are (names_read_back_exactly reads them
    back from every place; here a description and a module path)."""
    W = r.package / ".uak/bin/lib/adopt_write.py"
    ends = ["a\u202ab", "\u202e" + "gpj.exe", "a\u2066b", "a\u2069b"]
    n = refused_everywhere(r, every_place(), ends, "bidi")
    n += refused_everywhere(r, {"module path": every_place()["module path"]}, ["a\u202bb", "a\u202cb", "a\u202db", "a\u2067b", "a\u2068b"], "bidi-mid")
    kept = ["zero\u200bwidth\u200c\u200d\u2060\ufeff", "l\u200er\u200fm\u061c", "nbsp\u202f", "fmt\u206a\u206f"]
    d = r.scratch / "zero-width"
    (d / ".uak").mkdir(parents=True)
    mods = [dict(READER["modules"][0], path=k) for k in kept]
    out = write(r, d, reader=dict(READER, modules=mods), facts=dict(FACTS, proposals=[{"file": "f", "what": k} for k in kept]), writer=W)
    expect(out.returncode == 0, "zero-width characters are written: %s" % out.stderr[-300:])
    got = [nodes for nodes in items_of(read(d, ".uak/ADOPTION.md"), "Proposals (nothing is applied)")]
    expect([n_[1] for n_ in got] == [("text", ": " + k) for k in kept], "each description reads back with them: %r" % got)
    expect([codes(row[0]) for row in table_rows(read(d, ".uak/MAP.md"), "Modules")] == [[k] for k in kept], "each path too")
    return "%d refusals, %d kept" % (n, len(kept))


# Descriptions are a stranger's text: each reads back as these characters, and no reader sees a tag, an entity, a link,
# an image, emphasis, strikethrough or an autolink in them.
DESCRIPTIONS = ["<img src=x onerror=alert(1)>", "a <b>bold</b> word </p> <!-- c --> <?php ?>", "&amp; &lt;b&gt; &#60; &#x3C; &copy;",
                "[click](http://e) and ![i](x) and [r][1] [x]", "*not em* and **not strong**", "_not em_ and __not strong__",
                "~~not struck~~ and ~one~", "see http://evil.example/x and https://e.example/?a=1",
                "visit www.evil.example or WWW.EVIL.EXAMPLE", "write to me@evil.example", "mailto:me@x.example xmpp:me@x.example",
                "ftp://x.example/f", "a\\*b \\` \\\\ \\", "`code` | pipe | # h ! > q", "snake_case and 2*3*4 and a~b"]


def descriptions_are_text_never_markup(r):
    W = r.package / ".uak/bin/lib/adopt_write.py"
    d = r.scratch / "descriptions"
    (d / ".uak").mkdir(parents=True)
    props = [{"file": "f%d" % i, "what": w} for i, w in enumerate(DESCRIPTIONS)]
    out = write(r, d, facts=dict(FACTS, proposals=props, secrets=[]), writer=W)
    expect(out.returncode == 0, out.stderr[-300:])
    got = items_of(read(d, ".uak/ADOPTION.md"), "Proposals (nothing is applied)")
    expect(len(got) == len(DESCRIPTIONS), "one item per proposal: %d" % len(got))
    for w, nodes in zip(DESCRIPTIONS, got):
        expect(nodes == [("code", nodes[0][1]), ("text", ": " + w)], "the description %r reads back as text: %r" % (w, nodes))
    return "%d descriptions" % len(DESCRIPTIONS)


# Names a stranger's repository can hold, none with a control character: each must read back as it is.
HOSTILE = ["p|q", "t`x`", "```", "<img src=x onerror=alert(1)>", "x | fake | row |", "a\\|b", "a\\", "\\|", " lead", "trail ",
           " both ", "  ", "`", "``a``", "&amp;", "*em* _u_", "[l](http://e)", "# h", "~~s~~", "a`b", "ab", "é ü/ñ",
           "Mode: sprint", "@PILOT@", "x" * 300 + "/",
           # a backslash and a pipe in one value, in any order and number: no table escape reads back the same in every
           # GFM reader, so the value is listed under the table
           "\\\\|", "\\\\\\|", "|\\", "a|b\\c", "\\`|`", " \\| ",
           # zero-width characters are written as they are (U+202F and U+206A sit beside the refused direction controls)
           "a\u200bb", "\u200d", "\ufeffx", "a\u2060b", "l\u200er", "a\u202fb", "a\u206ab"]
BELOW = re.compile(r"see below \((\d+)\)")


def modules_below(text):
    """The values listed under the Modules table, by number: `- (N) COLUMN: VALUE`."""
    out = {}
    for nodes in items_of(text, "Modules"):
        m = re.match(r"\((\d+)\) (Path|Languages|Stack|Test command): $", nodes[0][1]) if nodes[0][0] == "text" else None
        expect(m and len(nodes) == 2 and nodes[1][0] == "code", "an item under the table: %r" % (nodes,))
        expect(int(m.group(1)) == len(out) + 1, "the items under the table are numbered 1, 2, ...: %r" % (nodes,))
        out[int(m.group(1))] = (m.group(2), nodes[1][1])
    return out


def cell_values(nodes, below, column, seen):
    """The values a cell shows: its code spans, and for each `see below (N)` marker the value listed as N (in order)."""
    vals = []
    for k, t in plain(nodes):
        if k == "code":
            expect(not ("\\" in t and "|" in t), "a value with a backslash and a pipe is in a table cell: %r" % t)
            vals.append(t)
            continue
        for piece in t.split(","):
            if piece.strip(" "):
                m = BELOW.fullmatch(piece.strip(" "))
                expect(m, "a cell holds text that is neither a separator nor a marker: %r" % t)
                n = int(m.group(1))
                expect(n == len(seen) + 1 and below.get(n, ("", ""))[0] == column, "marker %d in the %s column, in order" % (n, column))
                seen.append(n)
                vals.append(below[n][1])
    return vals


def a_broken_contract_is_refused(r):
    """A field of the reader or the facts that is not what the contract says is refused, never skipped or replaced by a
    default: a list that is not one, an entry that is not a string, a count that is not a whole number, an unknown result."""
    W = r.package / ".uak/bin/lib/adopt_write.py"
    mod = dict(READER["modules"][0])
    cases = [("shared a string", dict(READER, shared="package-lock.json"), FACTS),
             ("shared entry a number", dict(READER, shared=["a.lock", 3]), FACTS),
             ("shared entry an object", dict(READER, shared=[{"path": "a.lock"}]), FACTS),
             ("left_alone entry empty", dict(READER, left_alone=[""]), FACTS),
             ("agent_files a string", dict(READER, agent_files="AGENTS.md"), FACTS),
             ("modules an object", dict(READER, modules={"path": "a/"}), FACTS),
             ("modules entry a string", dict(READER, modules=["a/"]), FACTS),
             ("files a string", dict(READER, modules=[dict(mod, files="14")]), FACTS),
             ("files a bool", dict(READER, modules=[dict(mod, files=True)]), FACTS),
             ("files negative", dict(READER, modules=[dict(mod, files=-1)]), FACTS),
             ("test a list", dict(READER, modules=[dict(mod, test=["npm", "test"])]), FACTS),
             ("languages a string", dict(READER, modules=[dict(mod, languages="Go")]), FACTS),
             ("path missing", dict(READER, modules=[{k: v for k, v in mod.items() if k != "path"}]), FACTS),
             ("commits missing", {k: v for k, v in READER.items() if k != "commits"}, FACTS),
             ("ci an object", dict(READER, ci={"file": "x"}), FACTS),
             ("jobs a string", dict(READER, ci=[{"file": "x", "jobs": "test"}]), FACTS),
             ("job with no name and no id", dict(READER, ci=[{"file": "x", "jobs": [{"run": ["make"]}]}]), FACTS),
             ("proposals an object", READER, dict(FACTS, proposals={"file": "f"})),
             ("proposal with no what", READER, dict(FACTS, proposals=[{"file": "f"}])),
             ("check result unknown", READER, dict(FACTS, check={"command": "npm test", "result": "green"})),
             ("check exit a string", READER, dict(FACTS, check={"command": "npm test", "result": "red", "exit": "3"})),
             ("secret line a string", READER, dict(FACTS, secrets=[{"path": "p", "line": "1", "rule": "R"}])),
             ("secret with no rule", READER, dict(FACTS, secrets=[{"path": "p", "line": 1}]))]
    for i, (why, reader, facts) in enumerate(cases):
        e = r.scratch / ("contract-%d" % i)
        (e / ".uak").mkdir(parents=True)
        out = write(r, e, reader=reader, facts=facts, writer=W)
        expect(out.returncode == 2 and not any((e / x).exists() for x in FILES) and "Traceback" not in out.stderr
               and len(out.stderr.strip().splitlines()) == 1, "%s: refused in one line, rc=%d %r" % (why, out.returncode, out.stderr[-300:]))
    return "%d refusals" % len(cases)


def names_read_back_exactly(r):
    """Every module, language, stack, test command, shared file, folder and agent file is written so that reading the
    Markdown back (GFM, a table cell included) gives the same characters: nothing cut, dropped or replaced, and two
    different names never show the same."""
    W = r.package / ".uak/bin/lib/adopt_write.py"
    mods = [{"path": h, "files": 3, "languages": [h, "Go"], "stack": h, "test": h} for h in HOSTILE]
    reader = dict(READER, modules=mods, shared=list(HOSTILE), left_alone=list(HOSTILE), agent_files=list(HOSTILE) + ["AGENTS.md"])
    whats = ["a*b* <b>x</b> `c` [x](y) | t | &amp; ~~s~~ \\ _u_ # h !", "trail  ", "  lead", "\\"]
    facts = dict(FACTS, proposals=[{"file": h, "what": whats[i % len(whats)], "command": h} for i, h in enumerate(HOSTILE[:8])],
                 secrets=[{"path": h, "line": 7, "rule": h} for h in HOSTILE[:5]])
    d = r.scratch / "hostile"
    (d / ".uak").mkdir(parents=True)
    out = write(r, d, reader=reader, facts=facts, writer=W)
    expect(out.returncode == 0, out.stderr[-300:])
    m = read(d, ".uak/MAP.md")
    rows = table_rows(m, "Modules")
    expect(len(rows) == len(HOSTILE), "one row per module, none split or merged: %d rows" % len(rows))
    below, seen = modules_below(m), []
    for h, row in zip(HOSTILE, rows):
        expect(len(row) == 5, "the row of %r has %d cells" % (h, len(row)))
        got = (cell_values(row[0], below, "Path", seen), flat(row[1]), cell_values(row[2], below, "Languages", seen),
               cell_values(row[3], below, "Stack", seen), cell_values(row[4], below, "Test command", seen))
        expect(got == ([h], "3", [h, "Go"], [h], [h]), "the row of %r reads back as %r" % (h, got))
    both = [h for h in HOSTILE if "\\" in h and "|" in h]
    expect(seen == list(below) and [v for _, v in below.values()] == [h for h in both for _ in range(4)],
           "only a value with a backslash and a pipe is listed under the table, each once per place: %r" % below)
    cell_rows = [l for l in section(m, "Modules") if l.startswith("|")]
    expect(not any("\\\\|" in l for l in cell_rows), "no table row holds a backslash right before an escaped pipe")
    shared = [codes(i) for i in items_of(m, "Shared files")]
    for h, got in zip(HOSTILE, shared):
        want = [h] if re.search(r"[|` ]", h) else [h, "| %s | TASK-ID |" % h]
        expect(got == want, "shared %r reads back as %r" % (h, got))
    expect(len(shared) == len(HOSTILE), "one line per shared file")
    no_row = [i for i in items_of(m, "Shared files") if len(codes(i)) == 1]
    expect(all("no OWNERS.md row can hold it" in flat(i) for i in no_row), "a pattern an OWNERS row cannot hold is said so")
    expect([codes(i) for i in items_of(m, "Folders left alone")] == [[h] for h in HOSTILE], "the folders left alone, exactly")
    expect([codes(i)[0] for i in items_of(m, "Agent files")] == HOSTILE + ["AGENTS.md"], "the agent files, exactly")
    expect([n for n in items_of(m, "Agent files") if codes(n) == ["AGENTS.md"]][0][1][1].startswith(": kept as it is; the kit's rules"),
           "a known agent file still gets its own sentence")
    a = read(d, ".uak/ADOPTION.md")
    props = items_of(a, "Proposals (nothing is applied)")
    for i, (p, nodes) in enumerate(zip(facts["proposals"], props)):
        expect(nodes[0] == ("code", p["file"]) and nodes[1] == ("text", ": " + p["what"]),
               "the proposal for %r reads back with its description: %r" % (p["file"], nodes))
    secrets = items_of(a, "Secrets already in the history")
    expect([codes(s) for s in secrets] == [[h, h] for h in HOSTILE[:5]], "secret findings: path and rule exactly: %r" % secrets)
    for f in FILES:
        t = read(d, f)
        expect(not re.search("[\x00-\x09\x0b-\x1f\x7f-\x9f\u2028\u2029]", t), "%s holds a control or line-end character" % f)
    expect(not any(l.startswith("#") and not l.startswith("## ") and l != "# MAP" for l in m.splitlines()), "no heading from the data")
    return "%d names" % len(HOSTILE)


def job_names_are_kept_exactly_or_left_out_and_said(r):
    """The commented Merge-Engine-Checks line holds each job name exactly, as the comma list doctor and the gate read once
    a person removes the `# `; a name that list cannot hold (a comma, a backtick, a space or `*` at an end) is left out
    of it and ADOPTION.md shows it exactly. No name makes a line of its own and none changes a key."""
    W = r.package / ".uak/bin/lib/adopt_write.py"
    fit = ["p|q", "<img src=x onerror=alert(1)>", "Mode: sprint", "Plan-Channel: main", "@PILOT@", "a\\b", "x" * 300, "build #1 (linux)"]
    unfit = ["test (ubuntu, 3.12)", "a`b", " lead", "trail ", "*star", "star*", "*"]
    jobs = [{"id": "id-%d" % i, "name": n} for i, n in enumerate(fit + unfit)] + [{"id": "only-id", "name": None}, {"id": "dup", "name": "p|q"}]
    d = r.scratch / "jobs"
    (d / ".uak").mkdir(parents=True)
    out = write(r, d, reader=dict(READER, ci=[{"file": "ci.yml", "kind": "github", "jobs": jobs}]), writer=W)
    expect(out.returncode == 0, out.stderr[-300:])
    pm = read(d, ".uak/PROJECT.md")
    tpl = read(r.package, ".uak/templates/PROJECT.adopt.md")
    expect(len(pm.splitlines()) == len(tpl.splitlines()), "no line of its own reaches PROJECT.md")
    line = [l for l in pm.splitlines() if l.startswith("# Merge-Engine-Checks: ")]
    expect(len(line) == 1, "one commented line")
    on = r.scratch / "jobs-on.md"
    put(on, line[0][2:] + "\n")
    v = cfg(r, d, on, "Merge-Engine-Checks")
    expect([x.strip(" \t") for x in v.split(",")] == fit + ["only-id"],
           "uncommented, the line reads back as the names, in order, once each: %r" % v)
    expect(cfg(r, d, d / ".uak/PROJECT.md", "Mode") == "marathon" and cfg(r, d, d / ".uak/PROJECT.md", "Plan-Channel") == "claims",
           "a job name that looks like a key changes nothing")
    expect(cfg(r, d, d / ".uak/PROJECT.md", "Pilot-Paths") == "server/", "a job named @PILOT@ fills nothing")
    a = read(d, ".uak/ADOPTION.md")
    left = [i for i in items_of(a, "What was found") if "left out of" in flat(i)]
    expect(len(left) == 1 and codes(left[0])[1:] == unfit, "the names left out are shown exactly: %r" % left)
    expect(codes(left[0])[0] == "# Merge-Engine-Checks:", "and where they were left out of")
    # every name fits: no such line
    e = r.scratch / "jobs-fit"
    (e / ".uak").mkdir(parents=True)
    expect(write(r, e, writer=W).returncode == 0 and "left out of" not in read(e, ".uak/ADOPTION.md"), "nothing left out, nothing said")
    return "%d kept, %d left out" % (len(fit) + 1, len(unfit))


def the_pilot_proposal_is_exact(r):
    """A long module path with a pipe is proposed whole, and `Pilot-Paths: PATH` is the line to type, with no table
    escape in it; a module whose path Pilot-Paths cannot hold is passed over and the map says how many were."""
    W = r.package / ".uak/bin/lib/adopt_write.py"
    long = "packages/" + "very-long-name-" * 8 + "x|y/"
    mods = [{"path": long, "files": 2, "languages": ["Go"], "stack": "go", "test": "go test ./... | tee out"},
            {"path": "a,b/", "files": 1, "languages": ["Go"], "stack": "go", "test": "go test"},
            {"path": " sp/", "files": 1, "languages": ["Go"], "stack": "go", "test": "go test"},
            {"path": "big/", "files": 50, "languages": ["Go"], "stack": "go", "test": "go test"}]
    d = r.scratch / "pilot-long"
    (d / ".uak").mkdir(parents=True)
    out = write(r, d, reader=dict(READER, modules=mods), writer=W)
    expect(out.returncode == 0, out.stderr[-300:])
    m = read(d, ".uak/MAP.md")
    sec = [l for l in section(m, "Proposed pilot") if l]
    expect(codes(inline(sec[0])) == [long, "go test ./... | tee out"], "the pilot and its test, whole: %r" % sec[0])
    expect(codes(inline(sec[1])) == ["Pilot-Paths: " + long], "the line to set, whole: %r" % sec[1])
    expect("\\|" not in "\n".join(sec), "no table escape outside a table")
    expect(len(sec) == 3 and sec[2].startswith("2 module(s) with a test command were passed over"), "the passed over are counted: %r" % sec)
    on = r.scratch / "pilot-on.md"
    put(on, codes(inline(sec[1]))[0] + "\n")
    expect(cfg(r, d, on, "Pilot-Paths") == long, "set as proposed, it reads back as the module's path")
    e = r.scratch / "pilot-set"
    (e / ".uak").mkdir(parents=True)
    out = write(r, e, reader=dict(READER, modules=mods), facts=dict(FACTS, pilot=long), writer=W)
    expect(out.returncode == 0 and cfg(r, e, e / ".uak/PROJECT.md", "Pilot-Paths") == long, "and given as --pilot, it is written as it is")
    a = read(e, ".uak/ADOPTION.md")
    now = [i for i in items_of(a, "Only you decide") if flat(i).startswith("the pilot")]
    expect(len(now) == 1 and codes(now[0])[-1] == long, "the report shows the pilot whole: %r" % now)
    return "%d characters" % len(long)


def project_md_guards_hold(r):
    """The 40-line bound, the placeholder check and the pilot check each refuse on their own, whatever the others do."""
    base = r.package / ".uak"
    def kit(name, template):
        k = r.scratch / name
        (k / ".uak/bin/lib").mkdir(parents=True)
        (k / ".uak/templates").mkdir()
        shutil.copy(base / "bin/lib/adopt_write.py", k / ".uak/bin/lib/adopt_write.py")
        shutil.copy(base / "templates/OWNERS.template.md", k / ".uak/templates/OWNERS.template.md")
        put(k / ".uak/templates/PROJECT.adopt.md", template)
        d = r.scratch / (name + "-project")
        (d / ".uak").mkdir(parents=True)
        return k / ".uak/bin/lib/adopt_write.py", d
    tpl = read(r.package, ".uak/templates/PROJECT.adopt.md")
    w, d = kit("long-kit", tpl + "# extra\n" * 3)       # 42 lines
    out = write(r, d, writer=w)
    expect(out.returncode == 2 and not any((d / f).exists() for f in FILES), "a PROJECT.md of 42 lines is refused: rc=%d" % out.returncode)
    w, d = kit("edge-kit", tpl + "# extra\n")            # 40 lines: the bound is at most 40
    expect(write(r, d, writer=w).returncode == 0, "40 lines is allowed")
    w, d = kit("hole-kit", tpl.replace("See README.md.", "<one line for what this is>"))
    out = write(r, d, writer=w)
    expect(out.returncode == 2 and not any((d / f).exists() for f in FILES), "a placeholder left in the template is refused")
    w, d = kit("left-kit", tpl.replace("Test-First: yes", "Test-First: @LEFT@"))
    expect(write(r, d, writer=w).returncode == 2, "an unfilled @KEY@ is refused")
    W = r.package / ".uak/bin/lib/adopt_write.py"
    for b, bad in enumerate(("server/\nMode: sprint", "a`b", "a\u2028b", "a\x85b", " lead", "trail ", "*star", ["server/"], 5, True)):
        e = r.scratch / ("pilot-%d" % b)
        (e / ".uak").mkdir(parents=True)
        out = write(r, e, facts=dict(FACTS, pilot=bad), writer=W)
        expect(out.returncode == 2 and not any((e / f).exists() for f in FILES), "pilot %r is refused: rc=%d" % (bad, out.returncode))
    for g, good in enumerate(("server/", "server/,web/", "-", None, "a<b>", "x|y/", "@CHECKS@", "star*")):
        e = r.scratch / ("pilot-ok-%d" % g)
        (e / ".uak").mkdir(parents=True)
        out = write(r, e, facts=dict(FACTS, pilot=good), writer=W)
        expect(out.returncode == 0 and cfg(r, e, e / ".uak/PROJECT.md", "Pilot-Paths") == (good or "-"), "pilot %r is written as given" % (good,))
    return "42, 40, placeholder, 10 bad pilots"


TESTS = [project_md_is_short_and_has_no_placeholder, plan_channel_is_claims_and_pilot_is_set,
         map_lists_modules_shared_files_and_a_pilot, owners_has_no_row_for_a_missing_task,
         the_report_says_every_proposal_with_its_command, the_writer_never_writes_over_a_file, commands_are_written_exactly,
         an_unusable_root_is_a_plain_refusal, a_rollback_says_nothing_was_written, control_characters_are_refused_everywhere,
         a_broken_contract_is_refused, names_read_back_exactly, job_names_are_kept_exactly_or_left_out_and_said, the_pilot_proposal_is_exact,
         proposals_past_the_cap_are_counted_and_listed_in_the_map, project_md_guards_hold,
         direction_controls_are_refused_zero_width_is_kept, descriptions_are_text_never_markup]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    fails = 0
    with tempfile.TemporaryDirectory(prefix="uak-adopt-write-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        for test in TESTS:
            if args.case and test.__name__ not in args.case:
                continue
            started = time.monotonic()
            try:
                note = test(runner)
                print("PASS %s (%s, %.2fs)" % (test.__name__, note, time.monotonic() - started))
            except Exception as exc:  # noqa: BLE001
                fails += 1
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:2500]))
    print("ADOPT_PROJECT_AND_MAP_RESULT %s failed=%d" % ("PASS" if not fails else "FAIL", fails))
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
