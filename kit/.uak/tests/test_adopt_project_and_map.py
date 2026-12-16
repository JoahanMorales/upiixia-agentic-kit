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
    out = subprocess.run([r.bash, "-c", '. "$1"; uak_cfg "$2" "$3"', "x", str(d / ".uak/bin/lib/config.sh"), str(file), key],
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
    # a pilot with a line break or an angle bracket is refused and nothing is written
    evil = r.scratch / "evil"
    (evil / ".uak").mkdir(parents=True)
    out = write(r, evil, facts=dict(FACTS, pilot="server/\nMode: sprint"), writer=r.package / ".uak/bin/lib/adopt_write.py")
    expect(out.returncode == 2 and not (evil / ".uak/PROJECT.md").exists(), "a pilot with a newline is refused: rc=%d" % out.returncode)
    return "claims, server/ and -"


def map_lists_modules_shared_files_and_a_pilot(r):
    d = adopted(r)
    text = read(d, ".uak/MAP.md")
    expect(re.search(r"\|\s*`?server/`?\s*\|\s*14\s*\|\s*JavaScript\s*\|\s*express\s*\|\s*`?npm --prefix server test`?\s*\|", text),
           "a row for server/ with files, language, stack and test command: " + text[:1500])
    expect(re.search(r"\|\s*`?web/`?\s*\|\s*30\s*\|\s*JavaScript, CSS\s*\|\s*vite\s*\|\s*none\s*\|", text), "web/ has no test command: none")
    expect("| package-lock.json | " in text.replace("`", ""), "a shared file comes with the OWNERS row to add once a task owns it")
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
    expect("test/fixtures/aws.txt:1" in text and "SEC_CLOUD_ACCESS" in text, "a secret finding: path, line, rule")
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
    # many proposals and findings never break the bound
    big = dict(FACTS, proposals=[{"file": "f%d.txt" % i, "what": "w%d" % i} for i in range(200)],
               secrets=[{"path": "s%d" % i, "line": i + 1, "rule": "R"} for i in range(200)])
    many = r.scratch / "many"
    (many / ".uak").mkdir(parents=True)
    expect(write(r, many, facts=big, writer=r.package / ".uak/bin/lib/adopt_write.py").returncode == 0, "many proposals")
    m = read(many, ".uak/ADOPTION.md")
    expect(len(m.splitlines()) <= 60 and "more" in m and "proposed.patch" in m, "bounded at 60 lines, the rest is said: %d" % len(m.splitlines()))
    return "%d lines" % n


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


TESTS = [project_md_is_short_and_has_no_placeholder, plan_channel_is_claims_and_pilot_is_set,
         map_lists_modules_shared_files_and_a_pilot, owners_has_no_row_for_a_missing_task,
         the_report_says_every_proposal_with_its_command, the_writer_never_writes_over_a_file]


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
