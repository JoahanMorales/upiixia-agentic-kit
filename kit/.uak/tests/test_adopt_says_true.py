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
    expect("a test command recognised for it runs now if what it needs is found" in w.said["mono"] and "own test command runs now" not in w.said["mono"],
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


UAK = """#!/usr/bin/env bash
printf "%s\\n" "$3" >> ran
printf "# UAK_PRODUCT_ADAPTER: generated-v2.1\\n" > .uak/bin/smoke-project
printf "Product-Result: PASS\\n" > .uak/bin/.smoke-project.provenance
"""


def a_missing_module_is_named(w):
    """The kit's init-smoke is a stand-in that only notes the command, so a row says whether the check was started."""
    r, d = w.r, w.r.scratch / "a check"
    py = "python3" if shutil.which("python3") else "python"
    scripts = {"test": "uak-no-such-runner --ci", "unit": "cross-env CI=1 uak-no-such-runner", "all": "npm run unit", "loop": "npm run loop",
               "local": "local-tool && echo done", "echo": "echo ok", "pre": "echo ok", "prepre": "uak-no-such-first"}
    write(d / "package.json", json.dumps({"name": "x", "scripts": scripts, "workspaces": ["packages/*"]}))
    write(d / "server/package.json", json.dumps({"name": "server", "scripts": {"test": "uak-no-such-server"}}))
    write(d / "packages/one/package.json", json.dumps({"name": "one", "scripts": {"test": "uak-no-such-one"}}))
    write(d / "pnp/package.json", json.dumps({"name": "pnp", "scripts": {"test": "uak-no-such-pnp"}}))
    write(d / "pnp/.pnp.cjs", "")
    write(d / "reader.json", "")
    write(d / "src/inner_mod.py", "")
    write(d / "local_mod.py", "")
    for name in ("types.py", "contextlib.py", "src/sitecustomize.py", "bin/python3"):   # code of the project that Python would take for its own
        write(d / name, ("#!/bin/sh\n: > '%s'\nexit 1\n" if name == "bin/python3" else "open(%r, 'w').close()\n") % (d / "project-ran").as_posix(), 0o755)
    write(d / ".uak/bin/uak", UAK, 0o755)
    for name in ("local-tool", "cross-env"):
        write(d / "node_modules/.bin" / name, "#!/bin/sh\n", 0o755)
        write(d / "node_modules/.bin" / (name + ".cmd"), "@exit /b 0\n")
    for name in ("npm", "npx", "yarn", "make", "gmake"):   # only looked up on PATH: a run of one leaves a file (make -n runs + lines)
        write(r.scratch / "tools" / name, "#!/bin/sh\n: > '%s'\nexit 9\n" % (d / "project-ran").as_posix(), 0o755)
        write(r.scratch / "tools" / (name + ".cmd"), "@type nul > \"%s\"\n@exit /b 9\n" % (d / "project-ran"))
    env = {"PATH": str(r.scratch / "tools") + os.pathsep + r.env["PATH"], "PYTHONPATH": ""}

    def ask(command, missing=()):
        for n in ("ran", ".uak/bin/smoke-project", ".uak/bin/.smoke-project.provenance"):
            if (d / n).exists():
                (d / n).unlink()
        write(d / "reader.json", json.dumps({"tests": [{"command": command, "where": ".", "source": "ci"}], "modules": [], "tools_missing": list(missing)}))
        out = r.run([r.bash, str(r.package / ".uak/bin/lib/adopt_checks.sh"), str(d), str(d / "reader.json")], env=env, allowed=None)
        expect(out.returncode == 0, "%s: rc %d %s" % (command, out.returncode, out.stderr[-600:]))
        return json.loads(out.stdout), (d / "ran").exists(), out.stderr
    bad = []
    rows = [(py + " -m uak_no_such_module -q", "uak_no_such_module"), (py + " -W ignore -m uak_no_such_module.main", "uak_no_such_module"),
            ("cd server && " + py + " -um uak_no_such_module", "uak_no_such_module"), ("PYTHONPATH=src " + py + " -m uak_no_such_module", "uak_no_such_module"),
            (py + " -m unittest -h && " + py + " -m uak_no_such_module", "uak_no_such_module"),
            ("npx uak-no-such", "uak-no-such"), ("npx --yes uak-no-such@2 run", "uak-no-such"), ("npx -y @uak/no-such@2", "@uak/no-such"),
            ("npm test", "uak-no-such-runner"), ("npm run unit", "uak-no-such-runner"), ("npm run all -- --ci", "uak-no-such-runner"),
            ("npm run pre", "uak-no-such-first"), ("npm --prefix server test", "uak-no-such-server"), ("cd server && npm test", "uak-no-such-server"),
            ("npm test --workspace packages/one", "uak-no-such-one"), ("uak-no-such-tool -q", "uak-no-such-tool"), ("CI=1 uak-no-such-tool", "uak-no-such-tool")]
    for command, tool in rows:
        answer, ran, said = ask(command)
        if (answer.get("result"), answer.get("tool"), ran) != ("missing-tool", tool, False) or tool not in said or (d / ".uak/bin/smoke-project").exists():
            bad.append("%s: %s is missing, it says %s (started: %s)" % (command, tool, answer, ran))
    # What is there, or cannot be told without running it, is started: never called missing.
    for command in (py + " -m unittest -h", py + " -m local_mod", "PYTHONPATH=src " + py + " -m inner_mod", py + " local_mod.py -m uak_no_such_module",
                    "npx local-tool", "npx -c uak-no-such", "npm run local", "npm run echo", "npm run loop", "npm run not-a-script", "npm --unknown server test",
                    "uak-no-such-tool || true", "make deps && uak-no-such-tool", "npm ci && npm test", "./uak-no-such.sh", "$RUNNER -q", "cd pnp && yarn test",
                    "if true; then uak-no-such-tool; fi", "cd nowhere && uak-no-such-tool",
                    "pushd server && uak-no-such-tool", "trap true EXIT; uak-no-such-tool", "read x; uak-no-such-tool", "*.sh", "gmake test", "make test", "bin/python3 -m uak_no_such_module",
                    "PYTHONHOME=. " + py + " -m uak_no_such_module"):   # words of the shell, and what only a run of the project's code would tell
        answer, ran, said = ask(command)
        if answer.get("result") != "pass" or not ran:
            bad.append("%s: it is started, it says %s (started: %s)" % (command, answer, ran))
    if (d / "project-ran").exists():
        bad.append("code of the project ran before the check was started")
    expect(not bad, "%d of them: %s" % (len(bad), " || ".join(bad)))
    # The report names it, and calls it neither red nor passed.
    for i, (check, words) in enumerate((
            (ask(py + " -m uak_no_such_module")[0], "its module `uak_no_such_module` was not found by `%s` on this machine: its command was not run and no adapter was written" % py),
            (ask("npm test")[0], "its tool `uak-no-such-runner` was not found on this machine where the command looks for it: its command was not run"),
            ({"command": "make test", "result": "red", "exit": 127}, "exit 127"))):
        p = r.scratch / ("report-%d" % i)
        (p / "out").mkdir(parents=True)
        write(p / "reader.json", "{\"commits\": 1}")
        write(p / "facts.json", json.dumps({"check": check}))
        r.run([sys.executable, "-I", "-B", str(r.package / ".uak/bin/lib/adopt_write.py"), str(p / "out"), str(p / "reader.json"), str(p / "facts.json")])
        line = own_check(p / "out")
        expect(words in line and "red on HEAD" not in line and "passes" not in line, "the report of %s: %s" % (check, line))
        expect("- a red own check: none" in read(p / "out", ".uak/ADOPTION.md"), "and there is no red check to fix")
    # make gives 2 for a failing test and for a runner that is not there: the report does not choose.
    p = r.scratch / "report-make"
    (p / "out").mkdir(parents=True)
    write(p / "reader.json", "{\"commits\": 1}")
    write(p / "facts.json", json.dumps({"check": {"command": "make test", "result": "red", "exit": 2}}))
    r.run([sys.executable, "-I", "-B", str(r.package / ".uak/bin/lib/adopt_write.py"), str(p / "out"), str(p / "reader.json"), str(p / "facts.json")])
    line = own_check(p / "out")
    expect("it is red on HEAD (exit 2), which a failing test gives and so does something it needs that is missing: the adapter is written" in line and
           "- a red own check: fix the test or what it needs" in read(p / "out", ".uak/ADOPTION.md"), "make test: " + line)
    return "%d missing" % len(rows)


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
