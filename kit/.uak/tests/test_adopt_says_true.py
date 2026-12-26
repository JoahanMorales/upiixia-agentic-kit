#!/usr/bin/env python3
"""UAK-496 (v7.1): what adoption says and does is true for the shapes of project the end-to-end test of UAK-347 plays. Why
(2026-12-25): a project of shell scripts had "none found" under Modules; with no test command the report said only "not run";
a missing pytest behind `python3 -m pytest` was called red; `Pilot-Paths: -`, a choice the report offers, was asked for ever;
that TODO pointed at a proposal that was not there; and every proposal had one command, which applied all of them.

  tools   (a folder with blanks in its name) shell scripts, AGENTS.md, .gitignore, a pull request template, no test at all
  mono    server/ has a test, web/ (the pilot) has none
  whole   adopted with `--pilot -`; its CI holds a command too long to read
  runner  its CI runs `bash tests/run.sh`, a test adoption does not know how to run
  long    --pilot web/, whose CI test is too long to read; server/ has one that is read
  gone    its npm test names a program that is not there
  odd     the same, and the name holds a character that turns the text around (U+202E)

Real install.sh and Git, local bare remotes, throwaway folders, no network.
Run: python3 kit/.uak/tests/test_adopt_says_true.py [--case NAME] [--package KIT]."""
import argparse
import json
import os
import re
import shutil
import sys
import tempfile
import time
from pathlib import Path

from test_hack import Runner, expect, resolve_binary

WINDOWS = os.name == "nt"
PATCH = ".uak/adopt/proposed.patch"
QUIET = ("-c", "maintenance.auto=false", "-c", "gc.auto=0")
CI = "name: ci\non: [push]\njobs:\n  test:\n    runs-on: ubuntu-latest\n    steps:\n      - run: %s\n"
TASKS = """## APP-001 · Rotate
- **Priority:** P0
- **Paths:** scripts/rotate.sh
- **Depends on:** None
- **Verify:** true
"""
PROJECTS = {
    "tools": ("team tools (ops)", [], {
        "README.md": "# Tools\n", "AGENTS.md": "# Agents\n\nNever run a script against production.\n", ".gitignore": "*.tgz\n.env\n",
        ".github/pull_request_template.md": "## What\n", "scripts/backup.sh": "#!/bin/sh\ntar -czf a.tgz a\n",
        "scripts/rotate.sh": "#!/bin/sh\nls\n", "lib/common.bash": "say() { echo hi; }\n", "docs/use.md": "# Use\n"}),
    "mono": ("mono", ["--pilot", "web/"], {
        "README.md": "# Mono\n", "package.json": json.dumps({"name": "mono", "private": True, "workspaces": ["server", "web"]}) + "\n",
        "server/package.json": json.dumps({"name": "server", "scripts": {"test": "node --test"}}) + "\n", "server/index.js": "exports.a = 1;\n",
        "web/package.json": json.dumps({"name": "web"}) + "\n", "web/app.js": "export const a = 1;\n", "scripts/deploy.sh": "#!/bin/sh\nls\n"}),
    "whole": ("whole", ["--pilot", "-"], {
        "README.md": "# Whole\n", "tool.sh": "#!/bin/sh\nls\n", ".github/workflows/ci.yml": CI % ("pytest " + "x" * 2500)}),
    "runner": ("runner", [], {
        "README.md": "# Runner\n", "tool.sh": "#!/bin/sh\nls\n", "tests/run.sh": "#!/bin/sh\nexit 0\n", ".github/workflows/ci.yml": CI % "bash tests/run.sh"}),
    "long": ("long", ["--pilot", "web/"], {
        "README.md": "# Long\n", "server/index.js": "exports.a = 1;\n", "web/app.js": "export const a = 1;\n",
        "server/package.json": json.dumps({"name": "server", "scripts": {"test": "node --test"}}) + "\n", "web/package.json": json.dumps({"name": "web"}) + "\n",
        ".github/workflows/ci.yml": CI % ("cd web && npm test -- " + "x" * 2500)}),
    "gone": ("gone", [], {"README.md": "# Gone\n", "a.js": "1\n", "package.json": json.dumps({"name": "gone", "scripts": {"test": "uak-no-such-runner --ci"}}) + "\n"}),
    "odd": ("odd", [], {"README.md": "# Odd\n", "a.js": "1\n", "package.json": json.dumps({"name": "odd", "scripts": {"test": "uak\u202eodd"}}) + "\n"}),
}


def write(path, body, mode=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(body.encode("utf-8"))
    if mode:
        path.chmod(mode)


def read(d, name):
    return (d / name).read_text(encoding="utf-8")


class World:
    """The projects, each built and adopted once, when a case first asks for it."""

    def __init__(self, r):
        self.r, self.made, self.said = r, {}, {}

    def git(self, d, *args, allowed=(0,), env=None):
        return self.r.run([self.r.git, *QUIET, *map(str, args)], cwd=d, allowed=allowed, env=env)

    def adopted(self, name):
        if name not in self.made:
            folder, options, files = PROJECTS[name]
            d = self.r.scratch / name / folder
            d.mkdir(parents=True)
            self.git(d, "init", "-q", "-b", "main")
            self.git(d, "config", "user.name", "Ana")
            self.git(d, "config", "user.email", "ana@example.invalid")
            for rel, body in files.items():
                write(d / rel, body)
            self.git(d, "add", "-A")
            self.git(d, "commit", "-q", "-m", "Start")
            out = self.r.run([self.r.bash, str(self.r.package.parent / "install.sh"), "--adopt", *options, str(d)], cwd=self.r.scratch, allowed=None)
            expect(out.returncode == 0 and (d / ".uak/ADOPTED").is_file(), "%s is adopted: %s" % (name, (out.stdout + out.stderr)[-1500:]))
            changed = [l for l in self.git(d, "status", "--porcelain").stdout.splitlines() if not l.startswith("?? ")]
            expect(not changed, "%s: nothing that was there changed: %s" % (name, changed))
            for rel, body in files.items():
                expect((d / rel).read_bytes() == body.encode("utf-8"), "%s: %s has its bytes" % (name, rel))
            self.made[name], self.said[name] = d, out.stdout + out.stderr
        return self.made[name]

    def published(self, name):
        """The adopted project with its proposals dropped and everything pushed to a bare remote."""
        d = self.adopted(name)
        remote = d.parent / "remote.git"
        if not remote.exists():
            self.git(d.parent, "init", "-q", "--bare", "-b", "main", remote)
            self.git(d, "remote", "add", "origin", remote.as_posix())
            self.git(d, "push", "-q", "-u", "origin", "main")
            (d / PATCH).rename(d.parent / "kept.patch") if (d / PATCH).exists() else None
            self.push(d, "chore: uak setup")
        return d

    def push(self, d, why):
        human = {"UAK_DIRECT_MAIN": "1"}
        self.git(d, "add", "-A", env=human)
        self.git(d, "commit", "-q", "-m", why, env=human)
        self.git(d, "push", "-q", "origin", "main", env=human)

    def start(self, d):
        return self.r.run([self.r.bash, ".uak/bin/start"], cwd=d, env={"UAK_START_CODES": "1"}, allowed=None, timeout=120)


def modules(d):
    """MAP.md's table: {path: (files, languages, test)}."""
    table = read(d, ".uak/MAP.md").split("## Modules", 1)[1].split("\n## ", 1)[0]
    rows = [[c.strip().replace("`", "") for c in l.strip("|").split("|")] for l in table.splitlines() if l.startswith("| ") and not l.startswith("| Path")]
    return dict((c[0], (c[1], c[2], c[4])) for c in rows)


def denied(words):
    """What says that a project has no test: adoption cannot know it, whatever the project (two reviews of UAK-496)."""
    return re.findall(r"(?i)(?:has|have|is|are|with) no tests?\b|no test command was found|found no test|no module has a test|without a test", words)


def own_check(d):
    lines = [l for l in read(d, ".uak/ADOPTION.md").splitlines() if l.startswith("- The project's own check")]
    expect(len(lines) == 1, "one line of the report is about the own check: %s" % lines)
    return lines[0]


def reading(w, name, files):
    """What the reader says of a folder that holds FILES (no Git, no adoption)."""
    d = w.r.scratch / ("read-" + name)
    for rel, body in files.items():
        write(d / rel, body)
    out = w.r.run([sys.executable, "-I", "-B", str(w.r.package / ".uak/bin/lib/adopt_read.py"), str(d)])
    return dict((m["path"], (m["files"], m["languages"], m["test"])) for m in json.loads(out.stdout)["modules"])


def a_shell_project_has_modules(w):
    got = modules(w.adopted("tools"))
    expect(got == {"scripts/": ("2", "shell", "none"), "lib/": ("1", "shell", "none")}, "each folder of scripts is a module of shell: %s" % got)
    got = reading(w, "root", {"tool.sh": "ls\n", "README.md": "# x\n"})
    expect(got == {"./": (1, ["shell"], None)}, "a script at the top: %s" % got)
    # A project of another language is read as before: its scripts/ is no module (it would be the smallest one and take
    # the root's test, so the pilot proposed), and no count holds a script.
    got = reading(w, "mixed", {"package.json": "{\"scripts\": {\"test\": \"node --test\"}}\n", "src/a.js": "1\n", "src/run.sh": "ls\n",
                               "src/b.js": "1\n", "scripts/deploy.sh": "ls\n"})
    expect(got == {"src/": (2, ["javascript"], "npm test")}, "a JavaScript project is read as before: %s" % got)
    return "scripts/ and lib/"


def no_test_command_is_said(w):
    d = w.adopted("tools")
    line = own_check(d)
    expect("adoption recognised no test command it can run, which does not say that the project has none: the gate checks secrets and syntax only until "
           "a person runs init-smoke" in line, "it is said: " + line)
    expect(not (d / ".uak/bin/smoke-project").exists(), "and no adapter is there")
    page = read(d, ".uak/MAP.md")
    expect("none under Test command says that adoption recognised none it can show, not that the folder has none" in page and not denied(page), "MAP.md: " + page)
    # A command too long to read is one that was found.
    line = own_check(w.adopted("whole"))
    expect(not denied(line) and "was not run" in line and "2000 characters" in line and "ci.yml" in line,
           "a CI command too long to read is not no command: " + line)
    # A part of the project was not read and nothing was found in the rest: that there is none is not known, so it is not said.
    for told in ({"cut": {"lists": 3}}, {"incomplete": ["ci"]}):
        line = judged(w, "unread-" + list(told)[0], {"tool.sh": "ls\n"}, reader=told)[0]
        expect(not denied(line) and "UNVERIFIED: adoption recognised no test command it can run, and not everything was read" in line and list(list(told.values())[0])[0] in line,
               "not everything was read: " + line)
    # The pilot has none and the project has one: the sentence is about the pilot.
    line = own_check(w.adopted("mono"))
    expect(not denied(line) and "adoption recognised no test command it can run for the pilot `web/`, which does not say that it has none: the gate checks" in line,
           "the pilot without a test: " + line)
    expect("if a test command was recognised for it and its program is on PATH, that command runs now" in w.said["mono"] and "own test command runs now" not in w.said["mono"],
           "nothing runs for this pilot, and nothing says that it does: " + w.said["mono"])
    return "four states"


def judged(w, name, files, pilot=None, reader=None):
    """(the report's line on the own check, MAP.md) of a folder that holds FILES, when no command was chosen for the check:
    the reader, its list of what it does not judge, and the writer, with no Git and no adoption."""
    r, d = w.r, w.r.scratch / ("judged-" + re.sub(r"\W+", "-", name))
    for rel, body in files.items():
        write(d / "project" / rel, body)
    lib = r.package / ".uak/bin/lib"
    facts = json.loads(r.run([sys.executable, "-I", "-B", str(lib / "adopt_read.py"), str(d / "project")]).stdout)
    facts.update(reader or {})
    write(d / "reader.json", json.dumps(facts))
    seen = r.run([sys.executable, "-I", "-B", str(lib / "adopt_read.py"), "--unjudged", str(d / "project")], allowed=None)
    check = {"command": None, "result": "none", "note": "none chosen"}
    write(d / "facts.json", json.dumps({"pilot": pilot, "check": check, "unjudged": json.loads(seen.stdout) if seen.returncode == 0 else None}))
    (d / "out").mkdir()
    r.run([sys.executable, "-I", "-B", str(lib / "adopt_write.py"), str(d / "out"), str(d / "reader.json"), str(d / "facts.json")])
    return own_check(d / "out"), read(d / "out", ".uak/MAP.md")


def a_test_that_is_not_run_is_named(w):
    """There is a test and adoption does not run it: the report names it and says why, never that there is none."""
    line = own_check(w.adopted("runner"))
    expect(not denied(line) and "`bash tests/run.sh` in .github/workflows/ci.yml looks like a test and was not run" in line, "adopted: " + line)
    if WINDOWS:   # the rest starts some 200 processes and reads text alone, the same on every system
        return "one adoption; the other shapes run on Linux and macOS"
    line = own_check(w.adopted("long"))
    expect(not denied(line) and "was not run" in line and "2000 characters" in line, "the pilot's test is too long to read: " + line)
    bad, sh = [], {"tool.sh": "ls\n"}
    ci = lambda run: dict(sh, **{".github/workflows/ci.yml": CI % run})
    make = lambda body: dict(sh, Makefile=body)
    rows = [(run, ci(run), None, "`%s` in .github/workflows/ci.yml" % run) for run in (
        "bash tests/run.sh", "bats tests", "python3 -m unittest", "nox", "dotnet test", "tox -e py311", "yarn test", "./run_tests.sh", "make check",
        "mvn verify", "bundle exec rspec", "npx vitest run", "sudo ./runtests.sh", "npm run test:unit", "python3 manage.py test")]
    rows += [
        ("block", ci("|\n          pip install -r dev.txt\n          bash tests/run.sh"), None, "`bash tests/run.sh`"),
        ("gitlab", dict(sh, **{".gitlab-ci.yml": "unit:\n  script:\n    - bats tests\n"}), None, "`bats tests` in .gitlab-ci.yml"),
        ("circle", dict(sh, **{".circleci/config.yml": "jobs:\n  a:\n    steps:\n      - run: bats tests\n"}), None, "`bats tests` in .circleci/config.yml"),
        ("travis", dict(sh, **{".travis.yml": "language: c\nscript: bash tests/run.sh\n"}), None, "`bash tests/run.sh` in .travis.yml"),
        ("jenkins", dict(sh, Jenkinsfile="stage('Unit tests') {\n  steps { script { build() } }\n}\n"), None, "a word in Jenkinsfile may name a test"),
        ("a job", dict(sh, **{".github/workflows/ci.yml": "jobs:\n  unit-tests:\n    steps:\n      - run: ./ci.sh\n"}), None, "a word in .github/workflows/ci.yml may name a test"),
        ("a known command, a CI it does not read", dict(sh, **{".travis.yml": "script: pytest -q\n"}), None, "`pytest -q` in .travis.yml looks like a test and was not run"),
        ("a CI file cut", dict(sh, **{".travis.yml": "script: ./ci.sh\n" + "# x\n" * 300000}), None, "not all of .travis.yml was read"),
        ("a secret", ci("bash tests/run.sh --token $" + "{{ secrets.T }}"), None, "holds a value"),
        ("a script", dict(sh, **{"package.json": json.dumps({"scripts": {"test:unit": "node a.js", "test": "echo no test specified"}})}), None, "`test:unit` in package.json"),
        ("a target", make("check: all\n\tsh a.sh\n"), None, "`check` in Makefile"),
        ("a file", dict(sh, **{"tests/run.sh": "ls\n"}), None, "`tests/run.sh` looks like a file of tests, and no command that runs it was recognised"),
        ("a bats file", dict(sh, **{"a.bats": "@test\n"}), None, "`a.bats` looks like a file of tests"),
        ("the pilot's file", {"web/app.js": "1\n", "web/app.test.js": "1\n"}, "web/", "`web/app.test.js` looks like a file of tests"),
        ("the pilot, from the top", dict(ci("bash tests/run.sh"), **{"web/app.js": "1\n"}), "web/", "`bash tests/run.sh`"),
        ("the pilot, a known one from the top", dict({"web/app.js": "1\n", "web/package.json": "{}"}, **{".github/workflows/ci.yml": CI % "npm test"}), "web/", "`npm test` was recognised, was not chosen"),
        ("two pilots", {"web/app.js": "1\n", "web/package.json": json.dumps({"scripts": {"test": "node --test"}}), "lib/a.js": "1\n"}, "web/, lib/", "`npm --prefix web test`"),
    ]
    for name, files, pilot, words in rows:
        line, page = judged(w, name, files, pilot)
        if denied(line) or "UNVERIFIED: adoption recognised no test command it can run" not in line or words not in line:
            bad.append("%s: it says %s" % (name, line))
        if denied(page):
            bad.append("%s: MAP.md says %s" % (name, denied(page)))
    # There is a test behind a name that says nothing: no reader of words finds it. What was not judged is said, with the CI's jobs.
    behind = dict(sh, **{"package.json": json.dumps({"scripts": {"ci": "jest --ci"}}), "ci.sh": "pytest\n", "Makefile": "all:\n\tpytest\n"})
    job = "steps of the CI that were not recognised as a test were not judged: job `build` of .github/workflows/ci.yml"
    for name, files, words in [(run, dict(behind, **{".github/workflows/ci.yml": (CI % run).replace("  test:", "  build:")}), job)
                               for run in ("npm run ci", "./ci.sh", "make")] + [
            ("travis", dict(behind, **{".travis.yml": "script: ./ci.sh\n"}), "were not judged: .travis.yml"),
            ("circle", dict(behind, **{".circleci/config.yml": "jobs:\n  a:\n    steps:\n      - run: ./ci.sh\n"}), "were not judged: .circleci/config.yml"),
            ("no CI", behind, "which does not say that the project has none")]:
        line, page = judged(w, "behind-" + name, files)
        if denied(line + page) or "adoption recognised no test command it can run" not in line or words not in line:
            bad.append("behind %s: it says %s, MAP.md %s" % (name, line, denied(page)))
    # Nothing here looks like a test: none is named.
    for name, files, pilot in (
            ("none", sh, None), ("a syntax check", ci("bash -n tool.sh"), None), ("installs", ci("pip install pytest && npm install jest"), None),
            ("lint", ci("shellcheck tool.sh"), None), ("latest", ci("npm publish --tag latest"), None), ("words", dict(sh, **{"docs/testing.md": "x\n", "contest/a.sh": "ls\n"}), None),
            ("another part", {"server/a.js": "1\n", "server/a.test.js": "1\n", "web/app.js": "1\n", "web/package.json": "{}"}, "web/")):
        files = dict((k, v.replace("  test:", "  lint:")) for k, v in files.items())   # a job named test is one that looks like it
        line = judged(w, "no-" + name, files, pilot)[0]
        if denied(line) or "the gate checks secrets and syntax only" not in line or "UNVERIFIED" in line:
            bad.append("%s: there is none, it says %s" % (name, line))
    expect(not bad, "%d of them: %s" % (len(bad), " || ".join(bad)))
    return "%d shapes" % (len(rows) + 8)


# The kit's own init_smoke with nothing around it; with a file `said`, the command is not run: it "said" that and ended with `code`.
UAK = """#!/usr/bin/env bash
ROOT=$PWD
die() { printf '%%s\\n' "$1" >&2; exit 2; }
printf '%%s\\n' "$3" >> ran
. '%s'
if [ -f said ]; then SMOKE_COMMAND="cat said >&2; exit $(cat code)"; else SMOKE_COMMAND=$3; fi
init_smoke
"""
HEAD = "\n> x@1.0.0 test\n> uak-no-such-runner --ci\n\n"
E404 = ("npm error code E404\nnpm error 404 Not Found - GET https://registry.npmjs.org/%s - Not found\nnpm error 404\n"
        "npm error 404  '%s' is not in this registry.\nnpm error 404\nnpm error 404 tarball, folder, http url, or git url.\n"
        "npm error A complete log of this run can be found in: /home/a/.npm/_logs/0.log\n")
RUNNER, TOOL = "uak-no-such-runner", "uak-no-such-tool"
# (the command, what it said, its exit code, the program it lacks). Recorded from the programs named.
SAID = [
    (TOOL + " -q", "bash: line 1: %s: command not found\n" % TOOL, 127, TOOL),                       # bash 5
    (TOOL + " -q", "bash: %s: command not found\n" % TOOL, 127, TOOL),                               # bash 3.2
    (TOOL, "bash: l\u00ednea 1: %s: orden no encontrada\n" % TOOL, 127, TOOL),                       # bash in Spanish
    (TOOL, "bash: ligne 1\u00a0: %s\u00a0: commande introuvable\n" % TOOL, 127, TOOL),               # bash in French
    ("npm test", HEAD + "sh: 1: %s: not found\n" % RUNNER, 127, RUNNER),                             # npm 10, dash
    ("npm test", HEAD + "sh: %s: command not found\n" % RUNNER, 127, RUNNER),                        # npm, sh of macOS (bash 3.2)
    ("npm test", HEAD + "sh: line 1: %s: command not found\n" % RUNNER, 127, RUNNER),                # npm, sh that is bash 5
    ("npm test", HEAD + "sh: %s: not found\n" % RUNNER, 127, RUNNER),                                # npm, busybox
    ("npm test --silent", "sh: 1: %s: not found\n" % RUNNER, 127, RUNNER),
    ("npm run all -- --ci", "\n> x@1.0.0 all\n> npm run test\n\n" + HEAD + "sh: 1: %s: not found\n" % RUNNER, 127, RUNNER),
    ("npm run pre", "\n> x@1.0.0 prepre\n> uak-no-such-first\n\nsh: 1: uak-no-such-first: not found\n", 127, "uak-no-such-first"),
    ("npm test --workspace packages/one", "sh: 1: uak-no-such-one: not found\nnpm error Lifecycle script `test` failed with error:\nnpm error code 127\n"
     "npm error command failed\nnpm error command sh -c uak-no-such-one\n", 127, "uak-no-such-one"),
    ("cd server && npm test", "sh: 1: uak-no-such-server: not found\nnpm ERR! Test failed.  See above for more details.\n", 127, "uak-no-such-server"),
    ("npm test", HEAD + "'%s' is not recognized as an internal or external command,\r\noperable program or batch file.\r\n" % RUNNER, 1, RUNNER),   # cmd
    ("npm test", HEAD + "\"%s\" no se reconoce como un comando interno o externo,\r\nprograma o archivo por lotes ejecutable.\r\n" % RUNNER, 1, RUNNER),
    ("pnpm test", HEAD + "sh: 1: %s: not found\n\u2009ELIFECYCLE\u2009 Test failed. See above for more details.\n" % RUNNER, 1, RUNNER),
    ("yarn test", "$ %s --ci\n/bin/sh: 1: %s: not found\nerror Command failed with exit code 127.\ninfo Visit https://yarnpkg.com/en/docs/cli/run for documentation about this command.\n" % (RUNNER, RUNNER), 127, RUNNER),
    ("npx uak-no-such", E404 % ("uak-no-such", "uak-no-such@*"), 1, "uak-no-such"),
    ("npx --yes uak-no-such@2 run", (E404 % ("uak-no-such", "uak-no-such@2")).replace("npm error", "npm ERR!"), 1, "uak-no-such"),
    ("npx -y @uak/no-such", E404 % ("@uak%2fno-such", "@uak/no-such@*"), 1, "@uak/no-such"),
    ("npx --no uak-no-such", "npm error npx canceled due to missing packages and no YES option: [\"uak-no-such@2.0.0\"]\nnpm error A complete log\n", 1, "uak-no-such"),
    ("npm run far", "\n> x@1.0.0 far\n> npx uak-no-such\n\n" + E404 % ("uak-no-such", "uak-no-such@*"), 1, "uak-no-such"),
]
# Of those, the checks with more than one part: npm goes on after a workspace that fails, so a test may have failed too.
MANY = ("npm run pre", "npm test --workspace packages/one")
# Commands that failed and did not say for certain that a program of theirs is missing: red, as before.
RED = [
    ("node t.js", "bash: other: command not found\n", 127), ("node t.js " + TOOL, "bash: line 1: %s: command not found\n" % TOOL, 127),
    (TOOL, "bash: %s: command not found\n1 test failed\n" % TOOL, 127), (TOOL, "it says bash: %s: command not found\n" % TOOL, 127),
    (TOOL, "bash: %s: command not found\n" % TOOL, 1), (TOOL + "; node t.js", "bash: %s: command not found\n" % TOOL, 127),
    (TOOL + " || node t.js", "bash: %s: command not found\n" % TOOL, 127), ("./no.sh", "bash: line 1: ./no.sh: No such file or directory\n", 127),
    ("local-tool", "bash: local-tool: command not found\n", 127),   # it is there: these are the words of a test
    ("npm run words", "sh: 1: %s: not found\n" % RUNNER, 127), ("npm test", HEAD + "sh: 1: %s: not found\n1 failing\n" % RUNNER, 127),
    ("npm test", HEAD + "sh: 1: %s: not found\n" % RUNNER, 1), ("npm test", HEAD + "sh: 1: other: not found\n", 127),
    ("npm run local", "sh: 1: local-tool: not found\n", 127), ("npm test", HEAD + "1 failing\nnpm ERR! Test failed.  See above for more details.\n", 1),
    ("npm run odd", "sh: 1: uak\u202eodd: not found\n", 127), ("npm run odd2", "sh: 1: uak\u0085odd: not found\n", 127), ("npm run odd3", "sh: 1: uak\u2028odd: not found\n", 127),
    ("npx uak-no-such", E404 % ("dep", "dep@^1"), 1), ("npx uak-no-such", E404 % ("uak-no-such", "uak-no-such@*") + "1 failing\n", 1),
    ("npx uak-no-such", "npm error code ENOTFOUND\nnpm error network request to https://registry.npmjs.org/uak-no-such failed\n", 1),
    ("node t.js", E404 % ("uak-no-such", "uak-no-such@*"), 1),
]


def a_missing_module_is_named(w):
    """The check runs as before; only what a FAILED one says for certain is called missing (a lookup before it was wrong three times)."""
    r, d = w.r, w.r.scratch / "a check"
    py = "python3" if shutil.which("python3") else "python"
    scripts = {"test": RUNNER + " --ci", "all": "npm run test", "far": "npx uak-no-such", "local": "local-tool", "words": "node t.js", "pre": "echo ok",
               "prepre": "uak-no-such-first", "odd": "uak\u202eodd", "odd2": "uak\u0085odd", "odd3": "uak\u2028odd",
               "gyp": "node-gyp --version && node -e 0", "own": "npx mycli", "both": "node t.js && uak-no-such-two",
               "flags": "python3" + " -W" * 80 + " x"}
    write(d / "package.json", json.dumps({"name": "x", "version": "1.0.0", "bin": {"mycli": "cli.js"}, "scripts": scripts, "workspaces": ["packages/*"]}))
    write(d / "cli.js", "#!/usr/bin/env node\n", 0o755)
    write(d / "server/package.json", json.dumps({"name": "server", "scripts": {"test": "uak-no-such-server"}}))
    write(d / "packages/one/package.json", json.dumps({"name": "one", "version": "1.0.0", "scripts": {"test": "uak-no-such-one", "check": "node -e \"process.exit(1)\""}}))
    write(d / "packages/two/package.json", json.dumps({"name": "two", "version": "1.0.0", "scripts": {"check": "uak-no-such-two --ci"}}))
    write(d / "flock/package.json", json.dumps({"name": "flock", "scripts": {"test": RUNNER}, "workspaces": ["*"]}))
    write(d / "flock/.npmrc", "workspaces=true\n")
    write(d / "libs/uak_here.py", "")
    write(d / "src/inner_mod.py", "")
    write(d / "local_mod.py", "")
    write(d / "server/own_mod.py", "")
    write(d / "local_pkg/__init__.py", "")
    write(d / "needs_pkg/__init__.py", "import uak_no_such_module\n")
    write(d / "fails.py", "import sys\nsys.stderr.write(sys.argv[1].replace('+', ' ').replace('|', chr(10)) + chr(10))\nsys.exit(int(sys.argv[2]))\n")
    write(d / ".uak/bin/uak", UAK % (r.package / ".uak/bin/lib/smoke-init.sh").as_posix(), 0o755)
    write(d / "node_modules/.bin/local-tool", "#!/bin/sh\n", 0o755)
    write(d / "node_modules/.bin/local-tool.cmd", "@exit /b 0\n")
    shutil.copytree(str(d / "node_modules/.bin"), str(r.scratch / "path-bin"))
    env = {"PATH": str(r.scratch / "path-bin") + os.pathsep + r.env["PATH"], "PYTHONPATH": "", "CI": "1", "npm_config_offline": "true"}
    adapter, marks = d / ".uak/bin/smoke-project", d / ".uak/bin/.smoke-project.provenance"

    def ask(command, said=None, code=0):
        for p in (d / "ran", d / "said", d / "code", adapter, marks):
            if p.exists():
                p.unlink()
        if said is not None:
            write(d / "said", said)
            write(d / "code", str(code))
        write(d / "reader.json", json.dumps({"tests": [{"command": command, "where": ".", "source": "ci"}], "modules": [], "tools_missing": []}))
        out = r.run([r.bash, "-c", "ulimit -t 25 2> /dev/null; exec bash \"$1\" \"$2\" \"$3\" - \"$4\" 2> \"$4\"", "_", str(r.package / ".uak/bin/lib/adopt_checks.sh"), str(d), str(d / "reader.json"),
                     str(d / "err.txt")], env=env, allowed=None)
        expect(out.returncode == 0, "%s: rc %d %s" % (command, out.returncode, read(d, "err.txt")[-600:]))
        expect((d / "ran").exists() and adapter.is_file(), "%s is started, once and as before" % command)
        answer = json.loads(out.stdout)
        expect(("Product-Result: PASS" in read(d, ".uak/bin/.smoke-project.provenance")) == (answer["result"] == "pass"), "%s: the provenance and %s" % (command, answer))
        return answer
    bad = []
    gone = "uak_no_such_module"
    rows = [(py + " -m %s -q" % gone, None, 1, gone), (py + " -W ignore -m %s.main" % gone, None, 1, gone), ("cd server && %s -um %s" % (py, gone), None, 1, gone),
            ("PYTHONPATH=src %s -m %s" % (py, gone), None, 1, gone), (py + " -m json.uak_no", None, 1, "json.uak_no"), (TOOL + " -q", None, 127, TOOL),
            ("CI=1 %s 2>&1" % TOOL, None, 127, TOOL), ("npm --prefix server test", "sh: 1: uak-no-such-server: not found\n", 127, "uak-no-such-server")]
    # More than one part: red as on main, with the name as a hint. Nothing says which part, folder or interpreter lacks it.
    many = [("%s -c \"\" && %s -m %s" % (py, py, gone), None, 1, gone), ("PYTHONPATH=libs %s -m uak_here && %s -m uak_here" % (py, py), None, 1, "uak_here"),
            ("python3 -m uak_here && v/bin/python -m uak_here", "v/bin/python: No module named uak_here\n", 1, "uak_here"),
            ("%s -m json.tool package.json && npm --prefix server test" % py, "sh: 1: uak-no-such-server: not found\n", 127, "uak-no-such-server"),
            ("npm run both", "sh: 1: uak-no-such-two: not found\n", 127, "uak-no-such-two"),
            ("npm run check -ws", "a: 1 failing\nnpm error code 1\n\nsh: 1: uak-no-such-two: not found\nnpm error code 127\n", 127, "uak-no-such-two"),
            ("cd flock && npm test", "sh: 1: %s: not found\n" % RUNNER, 127, RUNNER)]
    given, red = (SAID[::6] + SAID[13:15], RED[::6]) if WINDOWS else (SAID, RED)   # text alone, read the same on every system
    rows += [row for row in given if row[0] not in MANY]
    many += [row for row in given if row[0] in MANY]
    npm = shutil.which("npm") and shutil.which("node")
    if npm:
        rows += [("npm test", None, None, RUNNER)]
        many += [("npm run check --workspaces", None, None, "uak-no-such-two")]
    for command, said, code, tool in rows + many:
        answer = ask(command, said, code)
        want = {"command": command, "result": "red" if (command, said, code, tool) in many else "missing-tool", "tool": tool, "exit": answer.get("exit") if code is None else code}
        told = "adopt_checks: the check did not pass (exit %s), and its last lines say that %s was not found; something else may have failed too.\n" % (answer.get("exit"), tool)
        if answer != want or not answer.get("exit") or told not in read(d, "err.txt"):
            bad.append("%s, which said %r: %s, it says %s" % (command, said, want, answer))
    # What it said is bounded before it is read: one long line, or a script with many options, does not hang the adoption.
    for command, said, code in ((TOOL, "sh: " + "9" * 65000, 127), (TOOL, "bash" + ": 9" * 20000, 127), ("npm run flags", "python3: No module named x\n", 1),
                                (TOOL, "it says " + "/" * 900 + "sh: 1: %s: not found" % TOOL + "\n" * 15900, 127)):   # part of a line is no line
        started = time.monotonic()
        answer = ask(command, said, code)
        if answer != {"command": command, "result": "red", "exit": code} or time.monotonic() - started > 20:
            bad.append("%s, which said %.30r and more: %s in %d s" % (command, said, answer, time.monotonic() - started))
    # What passes is never called missing, whatever it prints.
    fine = [py + " -m local_mod", "PYTHONPATH=src " + py + " -m inner_mod", TOOL + " || true", ">out.txt %s -c \"\"" % py, "if true; then %s -m local_mod; fi" % py, "local-tool"]
    for command, said in [(c, None) for c in fine] + ([("npm run gyp", None), ("npm run own", None)] if npm else []) + [(c, s) for c, s, _, _ in given[::4]]:
        answer = ask(command, said, 0)
        if answer != {"command": command, "result": "pass"}:
            bad.append("%s passes, it says %s" % (command, answer))
    # What ran and failed is red, also when a test prints such words.
    reds = [("%s fails.py '%s' %d" % (py, words, code), None, code) for words, code in (
        ("/usr/bin/python3:+No+module+named+pytest", 1), ("bash:+%s:+command+not+found" % TOOL, 127), ("ModuleNotFoundError:+No+module+named+'x'".replace("'", ""), 1))]
    reds += [(py + " -m local_pkg", None, 1), (py + " -m needs_pkg.main", None, 1)]
    # A module of the project that ran, and passes on what a copy of itself said elsewhere.
    reds += [(py + " -m local_mod", "/usr/bin/python3: No module named local_mod\n", 1), ("cd server && %s -m own_mod" % py, "/usr/bin/python3: No module named own_mod\n", 1)]
    reds += [(py + " -m pytest", words, 1) for words in ("/usr/bin/python3: No module named pytest\n1 failed\n", "E  /usr/bin/x: No module named pytest\n", "/usr/bin/python3: No module named other\n",
                                                         "/usr/bin/python3: No module named pytest.__main__; 'pytest' is a package and cannot be directly executed\n")]
    for command, said, code in reds + red:
        answer = ask(command, said, code)
        if answer != {"command": command, "result": "red", "exit": code}:
            bad.append("%s, which said %r, is red, it says %s" % (command, said, answer))
    expect(not bad, "%d answers are not as expected:\n%s" % (len(bad), " || ".join(bad)))
    for name in ("said", "code"):
        (d / name).unlink()
    # Without the file of what it said, and with a program the reader lists, it answers as before.
    write(d / "reader.json", json.dumps({"tests": [{"command": TOOL, "where": ".", "source": "ci"}], "modules": [], "tools_missing": []}))
    out = r.run([r.bash, str(r.package / ".uak/bin/lib/adopt_checks.sh"), str(d), str(d / "reader.json")], env=env)
    expect(json.loads(out.stdout) == {"command": TOOL, "result": "red", "exit": 127}, "no file to read: " + out.stdout)
    # The report says what is known: the check did not pass, and its last lines name what was not found. Never that no test
    # failed, nor who lacks it. A check with one part is not called red; one with more is, as on main.
    lacks = "its last lines say that `%s` was not found, and something else may have failed too: install it or correct its name, then run the check again"
    red_on = "it is red on HEAD (exit %d), which a failing test gives and so does something it needs that is missing: the adapter is written, nothing calls it green"
    decide = "- the own check, which did not pass: install what its last lines say was not found (`%s`) or correct its name, or keep working without the gate's product check"
    fix = "- a red own check: fix the test or what it needs, or keep working without the gate's product check"
    for i, (check, words, then) in enumerate((
            (ask(py + " -m " + gone), "`: it did not pass on HEAD (exit 1): the adapter is written, nothing calls it green; " + lacks % gone, decide % gone),
            (ask(*SAID[4][:3]), "`: it did not pass on HEAD (exit 127): the adapter is written, nothing calls it green; " + lacks % RUNNER, decide % RUNNER),
            (ask(*many[2][:3]), "`: " + red_on % 1 + "; " + lacks % "uak_here", fix), (ask(*many[5][:3]), "`: " + red_on % 127 + "; " + lacks % "uak-no-such-two", fix),
            ({"command": TOOL, "result": "missing-tool", "tool": TOOL}, "`: its tool `%s` was not found on this machine: its command was not run and no adapter was written" % TOOL, "- a red own check: none"),
            ({"command": "make test", "result": "red", "exit": 127}, "`: " + red_on % 127, fix), ({"command": "make test", "result": "red", "exit": 2}, "`: " + red_on % 2, fix))):
        p = r.scratch / ("report-%d" % i)
        (p / "out").mkdir(parents=True)
        write(p / "reader.json", "{\"commits\": 1}")
        write(p / "facts.json", json.dumps({"check": check}))
        r.run([sys.executable, "-I", "-B", str(r.package / ".uak/bin/lib/adopt_write.py"), str(p / "out"), str(p / "reader.json"), str(p / "facts.json")])
        line, page = own_check(p / "out"), read(p / "out", ".uak/ADOPTION.md").splitlines()
        expect(line.endswith(words + ".") and then in page, "the report of %s: %s || %s" % (check, line, [l for l in page if "own check" in l]))
    if not npm:
        return "%d missing, %d of many parts, no npm here" % (len(rows), len(many))
    # A whole adoption: the run is said, the adapter stays, UNVERIFIED.
    g = w.adopted("gone")
    line = own_check(g)
    expect("`npm test`: it did not pass on HEAD (exit " in line and lacks % RUNNER in line, "adopted: " + line)
    expect((g / ".uak/bin/smoke-project").is_file() and "Product-Result: UNVERIFIED" in read(g, ".uak/bin/.smoke-project.provenance"), "the adapter is there, UNVERIFIED")
    expect("the project's test command was started with a reduced environment" in w.said["gone"] and "test ran" not in w.said["gone"] and "was not run" not in w.said["gone"],
           "that it was started is said: " + w.said["gone"])
    if not WINDOWS:   # a name that no report can hold does not stop the adoption
        line = own_check(w.adopted("odd"))
        expect("`npm test`: it is red on HEAD (exit 127)" in line and "\u202e" not in line, "an odd name: " + line)
        out = w.start(w.published("gone")).stdout
        expect("your own check is not verified on HEAD" in out and "red on HEAD" not in out and "fix the test, the command or what it needs, then: " in out, "start agrees: " + out)
    return "%d missing, %d of many parts, %d red" % (len(rows), len(many), len(reds + red))


def asked(out):
    """The lines of `choose the pilot`, or []."""
    lines = out.stdout.splitlines()
    at = [i for i, l in enumerate(lines) if l.startswith("TODO") and "choose the pilot" in l]
    return [l.strip() for l in lines[at[0]:at[0] + 5] if l.startswith("  ") or l.startswith("TODO")] if at else []


def the_whole_repository_can_be_chosen(w):
    # `--pilot -` is a choice, written as one; no --pilot is the default, and nothing says a person chose it.
    project = read(w.adopted("whole"), ".uak/PROJECT.md")
    expect("\nPilot-Paths: -\nPilot-Chosen: yes\n" in project, "--pilot - is written as a choice: " + project)
    d = w.published("tools")
    project = read(d, ".uak/PROJECT.md")
    expect("\nPilot-Paths: -\n" in project and "Pilot-Chosen" not in project, "nobody chose yet: " + project)
    expect("add the line `Pilot-Chosen: yes`" in read(d, ".uak/ADOPTION.md"), "the report says how to choose it")
    write(d / ".uak/TASKS.md", TASKS)
    write(d / ".uak/PROJECT.md", project.replace("Backlog-Approved: no", "Backlog-Approved: yes"))
    w.push(d, "chore: plan")
    out = w.start(d)
    said = asked(out)
    expect(said and "START READY" not in out.stdout, "it is still asked: " + out.stdout)
    way = [l for l in said if "add the line Pilot-Chosen: yes" in l]
    expect(way, "and the TODO says how to choose the whole repository: %s" % said)
    # Written here and not pushed is not chosen; `no` is not chosen; pushed, it is, and nothing else is left to do.
    chosen = read(d, ".uak/PROJECT.md").replace("Pilot-Paths: -\n", "Pilot-Paths: -\nPilot-Chosen: %s\n")
    write(d / ".uak/PROJECT.md", chosen % "yes")
    expect(asked(w.start(d)), "not chosen until it is pushed")
    write(d / ".uak/PROJECT.md", chosen % "no")
    w.push(d, "chore: no choice")
    expect(asked(w.start(d)), "Pilot-Chosen: no is no choice")
    write(d / ".uak/PROJECT.md", chosen % "yes")
    w.push(d, "chore: the whole repository")
    out = w.start(d)
    expect(out.returncode == 0 and not asked(out) and "START READY" in out.stdout, "the choice is taken: rc %d %s" % (out.returncode, out.stdout))
    out = w.r.run([w.r.bash, ".uak/bin/uak", "plan", ".uak/TASKS.md", "--check"], cwd=d, allowed=None)
    expect("Pilot-" not in out.stdout + out.stderr, "the plan check reads the key as before: " + out.stdout + out.stderr)
    return "START READY"


def a_pilot_is_pointed_at_only_when_proposed(w):
    for name, proposed in (("mono", True), ("tools", False)):
        d = w.published(name)
        was = read(d, ".uak/PROJECT.md")
        now = re.sub(r"(?m)^Pilot-Paths: .*\n(Pilot-Chosen: .*\n)?", "Pilot-Paths: -\n", was)
        if now != was:
            write(d / ".uak/PROJECT.md", now)
            w.push(d, "chore: no pilot")
        expect(("A proposal, not a decision: " in read(d, ".uak/MAP.md")) == proposed, name + ": what MAP.md says")
        said = asked(w.start(d))
        expect(said, name + ": the pilot is asked for")
        expect(any("the proposal is in .uak/MAP.md" in l for l in said) == proposed, "%s: a proposal is named only when there is one: %s" % (name, said))
        expect(any("no pilot is proposed" in l for l in said) != proposed, "%s: that there is none is said: %s" % (name, said))
    kept = read(d, ".uak/MAP.md")
    (d / ".uak/MAP.md").unlink()
    said = asked(w.start(d))
    write(d / ".uak/MAP.md", kept)
    expect(said and not any("MAP.md" in l for l in said), "a MAP.md that is gone is not named: %s" % said)
    return "with and without"


def commands_of(report):
    """[(file, command)] of the report's proposals."""
    found = re.findall(r"(?m)^- (`+)(.+?)\1: .*\n  apply: (`+)(.+?)\3$", report)
    return [(f[1], f[3]) for f in found]


def each_proposal_applies_alone(w):
    r, d = w.r, w.adopted("tools")
    given = commands_of(read(d, ".uak/ADOPTION.md"))
    files = sorted(f for f, _ in given)
    expect(files == [".github/pull_request_template.md", ".gitignore", "AGENTS.md"], "the proposals: %s" % given)
    if not (d / PATCH).exists():
        shutil.copy(str(d.parent / "kept.patch"), str(d / PATCH))
    dirty = lambda at: sorted(l[3:].strip("\"") for l in w.git(at, "status", "--porcelain", "-uno").stdout.splitlines() if PATCH not in l)
    done = []
    for name, command in given:
        out = r.run([r.bash, "-c", command], cwd=d, allowed=None)   # pasted, one after the other
        done.append(name)
        expect(out.returncode == 0 and dirty(d) == sorted(done), "%s applies %s alone: rc %d %s %s" % (command, name, out.returncode, dirty(d), out.stderr))
    w.git(d, "checkout", "-q", "--", *files)
    whole = [l for l in read(d, ".uak/ADOPTION.md").splitlines() if "at once" in l]
    expect(len(whole) == 1 and "apply: `git apply %s`" % PATCH in whole[0], "and one line applies them all: %s" % whole)
    r.run([r.bash, "-c", "git apply " + PATCH], cwd=d)
    expect(dirty(d) == files, "all of them: %s" % dirty(d))
    w.git(d, "checkout", "-q", "--", *files)
    # Names with blanks, a quote and what git reads as a pattern: adoption's own words for them, run in a repository.
    names = ["a b/it's $HOME.md", "a b/it's [x].md", "a b/x", "a b/plain.md"] + ([] if WINDOWS else ["a b/*", "a b/back\\slash"])
    code = re.search(r"(?s)<<'PYEOF'\n(.*?)\nPYEOF\n", read(r.package, ".uak/bin/lib/adopt.sh")).group(1)
    p = r.scratch / "odd names"
    write(p / "work/ad.py", code)
    write(p / "work/props", "".join("%s\tsource\twhat it is\n" % n for n in names))
    write(p / "work/none", "")
    r.run([sys.executable, "-I", "-B", p / "work/ad.py", "facts", "", p / "work/props", p / "work/none", p / "work/none", p / "work/facts.json"])
    facts = json.loads(read(p, "work/facts.json"))
    g = p / "repo"
    g.mkdir()
    w.git(g, "init", "-q", "-b", "main")
    for body in ("one\n", "two\n"):
        for n in names:
            write(g / n, body)
        w.git(g, "add", "-A") if body == "one\n" else None
    write(g / PATCH, w.git(g, "diff").stdout)
    w.git(g, "checkout", "-q", "--", ".")
    for item in facts["proposals"]:
        out = r.run([r.bash, "-c", item.get("command") or "false"], cwd=g, allowed=None)
        now = [n for n in names if (g / n).read_bytes() != b"one\n"]
        expect(out.returncode == 0 and now == [item["file"]], "%s changes %s alone: rc %d %s %s" % (item.get("command"), item["file"], out.returncode, now, out.stderr))
        w.git(g, "checkout", "-q", "--", ".")
    return "%d and %d odd names" % (len(given), len(names))


TESTS = [a_shell_project_has_modules, no_test_command_is_said, a_test_that_is_not_run_is_named, a_missing_module_is_named, each_proposal_applies_alone,
         the_whole_repository_can_be_chosen, a_pilot_is_pointed_at_only_when_proposed]

# `uak start` asks many programs of Git, which costs several times as much on Windows (test_start_adopted.py runs it there).
NOT_ON_WINDOWS = (the_whole_repository_can_be_chosen, a_pilot_is_pointed_at_only_when_proposed)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    fails = 0
    with tempfile.TemporaryDirectory(prefix="uak-says-true-") as tmp:
        world = World(Runner(args.package.resolve(), Path(tmp).resolve(), resolve_binary("bash"), resolve_binary("git")))
        for test in TESTS:
            if args.case and test.__name__ not in args.case:
                continue
            if WINDOWS and test in NOT_ON_WINDOWS:
                print("SKIP %s (Linux and macOS only: start has its own Windows test)" % test.__name__, flush=True)
                continue
            started = time.monotonic()
            try:
                note = test(world)
                print("PASS %s (%s, %.2fs)" % (test.__name__, note, time.monotonic() - started), flush=True)
            except Exception as exc:  # noqa: BLE001
                fails += 1
                print("FAIL %s (%.2fs: %s: %s)" % (test.__name__, time.monotonic() - started, type(exc).__name__, str(exc)[:3000]), flush=True)
    print("ADOPT_SAYS_TRUE_RESULT %s failed=%d" % ("PASS" if not fails else "FAIL", fails))
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
