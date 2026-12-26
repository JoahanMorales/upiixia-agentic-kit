#!/usr/bin/env python3
"""UAK-347: three real shapes of project are adopted end to end. Every part of adoption has a test of its own; no test
installed the kit into a project with a history, tests, CI, hooks and agent files of its own and then reached a claim.
The kit is installed as README.md tells a person to: a copy at ~/.uak-kit and `bash ~/.uak-kit/install.sh … .` from the
project's folder. Real git and local bare remotes; `gh` and `pytest` are stand-ins; no network, nothing installed.

  shop    Node: npm workspaces, Express in server/, Vite in web/, `node --test`; GitHub Actions; own pre-commit and pre-push;
          an AGENTS.md of 120 lines and a PR template; adopted with --pilot server/
  ledger  Python: pyproject.toml with pytest's table, tests pytest and unittest both run; GitLab CI; an own commit-msg; its
          own CLAUDE.md and .claude/settings.json
  ops     no test at all: shell scripts, an AGENTS.md, CircleCI; an own pre-commit and an own prepare-commit-msg

  a_node_monorepo_… / a_python_project_… / a_project_without_tests_is_adopted_without_changes
                         every file, link and folder that was there has the same bytes and mode, .git with its hooks
                         included; .git/config gained the [uak] section only; git sees new files only; PROJECT.md is short;
                         MAP.md names the modules; the proposals apply
  the_teams_checks_are_the_gate                the team's own test, and what is said when it cannot run or there is none
  own_hooks_still_run_after_the_human_steps    each step is the command the kit prints; then a commit and a push
  the_first_claim_is_reached_inside_the_pilot  issues, a filled task, a person's plan and approval, START READY, wt new

Run: python3 kit/.uak/tests/test_adopt_end_to_end.py [--case NAME] [--package KIT]. Each case runs alone: a project is
adopted once per run, by the first case that needs it."""
import argparse
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from test_hack import Runner, expect, resolve_binary

WINDOWS = os.name == "nt"
URL = "https://github.com/acme/shop.git"
PATCH = ".uak/adopt/proposed.patch"
PERSON = {"UAK_AGENT": "", "UAK_HUMAN": ""}
MAIN = dict(PERSON, UAK_DIRECT_MAIN="1")
PLACED = "--pathspec-from-file=.uak/adopt/placed.txt"   # what adoption created, and none of the team's files (UAK-470)
PUSH_KIT = "git add %s && git commit %s -m 'chore: uak setup' && git push -u origin HEAD:main" % (PLACED, PLACED)
# What an own hook does: it says its name and leaves a mark, and it can refuse (so a hook that ran is one that counts).
HOOK = "#!/bin/sh\n# the team's own\necho \"TEAM %(name)s\" >&2\necho %(name)s >> '%(log)s'\n%(body)s\n"

SHOP = {
    "README.md": "# Shop\n\nAn Express API and a Vite page.\n",
    "package.json": json.dumps({"name": "shop", "private": True, "workspaces": ["server", "web"],
                                "scripts": {"test": "npm test --workspaces"}}, indent=2) + "\n",
    ".gitignore": "node_modules/\ndist/\n",
    "AGENTS.md": "# How we work in Shop\n\n" + "".join("- Rule %d: ask before changing the public API.\n" % i for i in range(1, 119)),
    ".github/workflows/ci.yml": "name: ci\non: [push, pull_request]\njobs:\n  test:\n    name: unit tests\n    runs-on: ubuntu-latest\n"
                                "    steps:\n      - uses: actions/checkout@v4\n      - run: npm ci\n      - run: npm test\n",
    ".github/pull_request_template.md": "## What\n\n## How it was tested\n",
    "server/package.json": json.dumps({"name": "server", "version": "1.0.0", "main": "index.js", "scripts": {"test": "node --test", "start": "node index.js"},
                                       "dependencies": {"express": "^4.19.2"}}, indent=2) + "\n",
    "server/index.js": "const express = require('express');\nconst { total } = require('./price');\nconst app = express();\n"
                       "app.get('/total', (q, s) => s.json({ total: total([1, 2]) }));\napp.listen(process.env.PORT || 3000);\n",
    "server/price.js": "exports.total = (xs) => xs.reduce((a, b) => a + b, 0);\n",
    "server/price.test.js": "const test = require('node:test');\nconst assert = require('node:assert');\n"
                            "test('the total is the sum', () => assert.strictEqual(require('./price').total([1, 2]), 3));\n",
    "web/package.json": json.dumps({"name": "web", "version": "1.0.0", "type": "module", "scripts": {"test": "node --test", "build": "vite build"},
                                    "devDependencies": {"vite": "^5.4.0"}}, indent=2) + "\n",
    "web/index.html": "<!doctype html>\n<title>Shop</title>\n<script type=\"module\" src=\"/src/main.js\"></script>\n",
    "web/src/main.js": "import { money } from './money.js';\ndocument.title = money(3);\n",
    "web/src/money.js": "export const money = (n) => '$' + n.toFixed(2);\n",
    "web/src/money.test.js": "import test from 'node:test';\nimport assert from 'node:assert';\nimport { money } from './money.js';\n"
                             "test('two decimals', () => assert.strictEqual(money(3), '$3.00'));\n",
}
LEDGER = {
    "README.md": "# Ledger\n\nA small library that adds up entries.\n",
    "pyproject.toml": "[project]\nname = \"ledger\"\nversion = \"0.1.0\"\n\n[tool.pytest.ini_options]\ntestpaths = [\"tests\"]\n",
    ".gitlab-ci.yml": "stages: [test]\nunit:\n  stage: test\n  image: python:3.12\n  script:\n    - pip install pytest\n    - pytest -q\n",
    ".gitignore": "__pycache__/\n.venv/\n",
    "CLAUDE.md": "# Ledger\n\nAmounts are integers, in cents.\n",
    ".claude/settings.json": json.dumps({"permissions": {"allow": ["Bash(pytest:*)"]}, "env": {"LEDGER": "test"}}, indent=2) + "\n",
    "ledger/__init__.py": "def balance(entries):\n    return sum(entries)\n",
    "tests/__init__.py": "",
    "tests/test_balance.py": "import unittest\n\nfrom ledger import balance\n\n\nclass Balance(unittest.TestCase):\n"
                             "    def test_adds_up(self):\n        self.assertEqual(balance([5, -2]), 3)\n",
}
OPS = {
    "README.md": "# Ops\n\nThe scripts we run by hand.\n",
    "AGENTS.md": "# Ops\n\nNever run a script against production.\n",
    ".circleci/config.yml": "version: 2.1\njobs:\n  syntax:\n    docker:\n      - image: cimg/base:stable\n    steps:\n      - checkout\n"
                            "      - run: bash -n scripts/backup.sh scripts/rotate.sh\nworkflows:\n  main:\n    jobs: [syntax]\n",
    "scripts/backup.sh": "#!/bin/sh\nset -eu\ntar -czf \"$1.tgz\" \"$1\"\n",
    "scripts/rotate.sh": "#!/bin/sh\nset -eu\nls -t ./*.tgz | tail -n +8\n",
}
HOOKS = {
    "shop": {"pre-commit": "! git diff --cached | grep -q '^+.*TEAM-STOP'", "pre-push": "cat > /dev/null"},
    "ledger": {"commit-msg": "! grep -q TEAM-STOP \"$1\""},
    "ops": {"pre-commit": "for f in scripts/*.sh; do sh -n \"$f\" || exit 1; done", "prepare-commit-msg": "echo 'Ticket: OPS-1' >> \"$1\""},
}
FILES = {"shop": SHOP, "ledger": LEDGER, "ops": OPS}
EXECUTABLE = ("scripts/backup.sh", "scripts/rotate.sh")
ISSUES = [{"number": 7, "title": "The total ignores the discount", "body": "Buy two, pay one.", "labels": [{"name": "bug"}],
           "url": "https://github.com/acme/shop/issues/7"},
          {"number": 9, "title": "Show the total in the page", "body": "", "labels": [], "url": "https://github.com/acme/shop/issues/9"}]
# It answers what the kit reads of GitHub (acme/shop, three people, a push permission) and refuses everything else.
GH = """#!/usr/bin/env bash
printf '%%s\\n' "$*" >> '%(log)s'
case "$*" in
  'auth status'*) exit 0;;
  'issue list '*) cat '%(issues)s';;
  'pr list '*) printf '[]\\n';;
  *collaborators*) printf '3\\n';;
  *permissions*) printf 'true,true,true\\n';;
  *) echo 'the stand-in gh has no answer for this' >&2; exit 1;;
esac
"""


def text(out):
    return out.stdout + out.stderr


def write(path, body, mode=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(body.encode("utf-8"))
    if mode:
        path.chmod(mode)


def snapshot(root):
    """Every file, link and folder under ROOT, .git included: its mode, and its bytes or the link's target."""
    out = {}
    for d, dirs, files in os.walk(str(root)):
        for n in dirs + files:
            p = os.path.join(d, n)
            st = os.lstat(p)
            what = os.readlink(p) if stat.S_ISLNK(st.st_mode) else Path(p).read_bytes() if stat.S_ISREG(st.st_mode) else None
            out[os.path.relpath(p, str(root)).replace(os.sep, "/")] = (oct(st.st_mode), what)
    out["."] = (oct(os.lstat(str(root)).st_mode), None)
    return out


def without_uak(config):
    """.git/config with its [uak] section cut out: adoption may add uak.* keys and nothing else."""
    return re.sub(rb"(?m)^\[uak\]\n(?:[ \t][^\n]*\n)*", b"", config)


class World:
    """The three projects, each built, adopted and taken through the person's steps once, when a case first asks for it."""

    def __init__(self, r):
        self.r, self.made, self.asked, self.published = r, {}, {}, {}
        r.env.pop("UAK_KIT_HOME", None)   # a person sets none: the kit's folder is the one install.sh records
        r.env.update({"npm_config_update_notifier": "false", "npm_config_offline": "true", "npm_config_audit": "false",
                      "npm_config_fund": "false"})
        self.kit = Path(r.env["HOME"]) / ".uak-kit"
        shutil.copytree(r.package, self.kit / "kit", symlinks=True, ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copy2(str(r.package.parent / "install.sh"), str(self.kit / "install.sh"))
        self.bin = r.scratch / "stand-ins"
        write(self.bin / "issues.json", json.dumps(ISSUES))
        self.gh_log = r.scratch / "gh.log"
        write(self.bin / "gh", GH % {"log": self.gh_log.as_posix(), "issues": (self.bin / "issues.json").as_posix()}, 0o755)
        # pytest, as a program on PATH: it runs the same tests with unittest and says it is the one that did.
        self.pytest_log = r.scratch / "pytest.log"
        write(r.scratch / "with-pytest/pytest", "#!/bin/sh\necho \"$*\" >> '%s'\nexec '%s' -m unittest discover -t . -s tests\n"
              % (self.pytest_log.as_posix(), Path(sys.executable).as_posix()), 0o755)
        # A Python with no pytest module, for a CI that says `python3 -m pytest`: everything else goes to the real one. It says
        # what Python says, its own path first: the kit believes no other form (UAK-496).
        write(r.scratch / "no-module/python3", "#!/bin/sh\ncase \"$1 $2\" in '-m pytest'|'-c '*'import pytest'*|'-c '*find_spec*pytest*) echo \"$0: No module named pytest\" >&2; exit 1;; esac\n"
              "exec '%s' \"$@\"\n" % Path(sys.executable).as_posix(), 0o755)
        self.path = os.pathsep.join([str(self.bin)] + self.no_pytest(r.env["PATH"]))
        r.env["PATH"] = self.path

    def no_pytest(self, path):
        """PATH with no pytest: a folder that holds one is stood in for by a folder of links to the rest of it."""
        out = []
        for i, d in enumerate(p for p in path.split(os.pathsep) if os.path.isdir(p)):
            names = os.listdir(d)
            if any(re.match(r"(pytest|py\.test)(\.|$)", n) for n in names) and not WINDOWS:
                shadow = self.r.scratch / ("path-%d" % i)
                shadow.mkdir()
                for n in names:
                    if not re.match(r"(pytest|py\.test)", n):
                        os.symlink(os.path.join(d, n), str(shadow / n))
                d = str(shadow)
            out.append(d)
        return out

    def sh(self, d, line, env=None, timeout=240):
        """One command line, as a person pastes it in the project's folder."""
        return self.r.run([self.r.bash, "-c", line], cwd=d, env=env or PERSON, allowed=None, timeout=timeout)

    def log(self, name):
        p = self.r.scratch / (name + "-hooks.log")
        said = p.read_text(encoding="utf-8").split() if p.exists() else []
        p.write_text("", encoding="utf-8")
        return said

    def build(self, name, folder, changed=None):
        r, d = self.r, self.r.scratch / folder / name
        d.mkdir(parents=True)
        r.g(d, "init", "-q", "-b", "main")
        r.g(d, "config", "user.name", "Ana")
        r.g(d, "config", "user.email", "ana@example.invalid")
        files = list(dict(FILES[name], **(changed or {})).items())
        for i, part in enumerate((files[:1], files[1:-2], files[-2:])):   # three commits
            for rel, body in part:
                write(d / rel, body, 0o755 if rel in EXECUTABLE else None)
            r.g(d, "add", "-A")
            r.g(d, "commit", "-q", "-m", ("Start", "The code and its CI", "One more piece")[i])
        remote = d.parent / "remote.git"
        r.g(d.parent, "init", "-q", "--bare", "-b", "main", str(remote))
        r.g(d, "remote", "add", "origin", URL if name == "shop" else remote.as_posix())
        if name == "shop":   # GitHub's address, answered by the bare repository, in the person's own git configuration
            r.g(d, "config", "--global", "url.%s.insteadOf" % remote.as_posix(), URL)
        r.g(d, "push", "-q", "-u", "origin", "main")
        for hook, body in HOOKS[name].items():
            write(d / ".git/hooks" / hook, HOOK % {"name": hook, "body": body, "log": (r.scratch / (name + "-hooks.log")).as_posix()}, 0o755)
        return d

    def with_first(self, folder):
        return dict(PERSON, PATH=str(self.r.scratch / folder) + os.pathsep + self.path)

    def adopted(self, name, pytest="with"):
        """The project just adopted: (its folder, what install.sh said, the snapshots before and after). pytest (ledger):
        "with" it on PATH, "without", or "no-module": a CI that runs `python3 -m pytest` and a Python that has none."""
        key = name if pytest == "with" else name + "-" + pytest
        if key not in self.made:
            ci = {".gitlab-ci.yml": LEDGER[".gitlab-ci.yml"].replace("- pytest -q", "- python3 -m pytest -q")}
            d = self.build(name, key, ci if pytest == "no-module" else None)
            env = PERSON
            if name == "ledger" and pytest != "without":
                env = self.with_first("no-module" if pytest == "no-module" else "with-pytest")
            before = snapshot(d)
            out = self.sh(d, "bash ~/.uak-kit/install.sh --adopt %s." % ("--pilot server/ " if name == "shop" else ""), env=env)
            self.made[key] = (d, out, before, snapshot(d))
        d, out, before, after = self.made[key]
        expect(out.returncode == 0 and (d / ".uak/ADOPTED").is_file(), "%s is adopted: %s" % (key, text(out)[-1500:]))
        return self.made[key]

    def ready(self, name):
        """The person's steps after the adoption, each the command the kit prints; the same folder from here on."""
        key = name + " ready"
        if key not in self.made:
            d = self.adopted(name)[0]
            self.log(name)
            report = (d / ".uak/ADOPTION.md").read_text(encoding="utf-8")
            apply = "git apply " + PATCH
            expect("apply: `%s`" % apply in report, "the report names the command that applies a proposal: " + report)
            out = self.sh(d, apply)
            expect(out.returncode == 0, "%s: the proposals apply: %s" % (name, text(out)))
            out = self.sh(d, "bash .uak/bin/uak start")
            expect(PUSH_KIT in text(out), "start prints the command that publishes the kit: " + text(out)[-1500:])
            self.asked[name] = self.log(name)   # the team's hooks that ran while the kit only looked
            out = self.sh(d, PUSH_KIT, env=MAIN)
            expect(out.returncode == 0, "%s: a person publishes the kit: %s" % (name, text(out)[-1500:]))
            self.published[name] = self.log(name)
            fix = self.sh(d, "bash .uak/bin/doctor --fix")
            expect("core.hooksPath=.uak/githooks (fixed)" in text(fix), "%s: doctor --fix sets the kit's hooks: %s" % (name, text(fix)[-1500:]))
            self.made[key] = d
            self.asked[name] += self.log(name)
        return self.made[key]


def nothing_changed(w, name, modules, proposed):
    """What is true of each adoption. Returns the folder, what was said, and the report."""
    d, out, before, after = w.adopted(name)
    bad = []
    for rel, was in sorted(before.items()):
        now = after.get(rel)
        if rel == ".git/config" and now:
            now = (now[0], without_uak(now[1]))
        if now != was:
            bad.append("%s: %s" % (rel, "gone" if now is None else "mode %s, was %s" % (now[0], was[0]) if now[0] != was[0] else "other bytes"))
    expect(not bad, "%s: files that were there changed: %s" % (name, "; ".join(bad)))
    expect(".git/hooks/%s" % sorted(HOOKS[name])[0] in before and len(before) > len(FILES[name]), "the snapshot holds the hooks and the files")
    extra = sorted(p for p in after if p.startswith(".git/") and p not in before and not p.startswith(".git/uak-"))
    expect(not extra, "%s: only the kit's own uak-* records are added to .git: %s" % (name, extra[:5]))
    status = w.r.g(d, "status", "--porcelain").stdout.splitlines()
    expect(status and all(l.startswith("?? ") for l in status), "%s: git sees new files only: %s" % (name, status[:10]))
    expect("Adopted " in out.stdout and "no file that was there was changed" in out.stdout, "it says so: " + out.stdout[-800:])
    project = (d / ".uak/PROJECT.md").read_text(encoding="utf-8")
    expect(len(project.splitlines()) <= 40, "%s: PROJECT.md has %d lines" % (name, len(project.splitlines())))
    expect("\nPilot-Paths: %s\n" % ("server/" if name == "shop" else "-") in project, "the pilot: " + project)
    got = [l for l in w.r.g(d, "apply", "--numstat", PATCH).stdout.splitlines()]
    expect(sorted(l.split("\t")[2] for l in got) == sorted(proposed), "%s: the proposals: %s" % (name, got))
    check = w.r.g(d, "apply", "--check", PATCH, allowed=None)
    expect(check.returncode == 0, "%s: the proposals apply: %s" % (name, text(check)))
    table = (d / ".uak/MAP.md").read_text(encoding="utf-8").split("## Modules", 1)[1].split("\n## ", 1)[0]
    rows = [[c.strip().strip("`") for c in l.strip("|").split("|")] for l in table.splitlines() if l.startswith("| `") or l.startswith("| none")]
    missing = [m for m in modules if not any(r[0] == m[0] and r[3] == m[1] and r[4] == m[2] for r in rows)]
    report = (d / ".uak/ADOPTION.md").read_text(encoding="utf-8")
    return d, out, report, "MAP.md does not list %s: %s" % (missing, table.strip()) if missing else ""


def a_node_monorepo_is_adopted_without_changes(w):
    if not shutil.which("npm", path=w.path):
        raise RuntimeError("this case needs Node and npm on PATH")
    d, out, report, no_map = nothing_changed(w, "shop", [("server/", "express", "npm --prefix server test"), ("web/", "vite", "npm --prefix web test")],
                                             [".gitignore", "AGENTS.md", ".github/pull_request_template.md"])
    expect(not no_map, no_map)
    expect(len((d / "AGENTS.md").read_text(encoding="utf-8").splitlines()) == 120, "AGENTS.md has the team's 120 lines")
    expect((d / ".uak/AGENTS.kit.md").is_file() and "AGENTS.kit.md" in (d / ".claude/CLAUDE.md").read_text(encoding="utf-8"), "the kit's rules are beside it")
    expect("`unit tests`" in report or "unit tests" in (d / ".uak/PROJECT.md").read_text(encoding="utf-8"), "the CI job's name is read")
    return "%d new files" % len([p for p in w.made["shop"][3] if p not in w.made["shop"][2]])


def a_python_project_is_adopted_without_changes(w):
    d, out, report, no_map = nothing_changed(w, "ledger", [("ledger/", "none", "pytest -q")], [".gitignore", ".claude/settings.json"])
    expect(not no_map, no_map)
    expect("guard is NOT active in Claude Code" in out.stdout, "it says the guard waits for the proposal: " + out.stdout[-1500:])
    return "as it was"


def a_project_without_tests_is_adopted_without_changes(w):
    d, out, report, no_map = nothing_changed(w, "ops", [("scripts/", "none", "none")], ["AGENTS.md"])
    expect(not no_map, no_map)
    return "as it was"


def smoke(w, d, env=None):
    return w.sh(d, "bash .uak/bin/smoke", env=env)


def together(bad):
    """Every part of a case is tried, and each one that fails is said."""
    expect(not bad, "%d of them: %s" % (len(bad), " || ".join(bad)))


def the_teams_checks_are_the_gate(w):
    bad = []
    check = lambda ok, why: ok or bad.append(why)
    # shop: the pilot's own test is the check, and a break of the pilot's code is a red one.
    d, out, _, _ = w.adopted("shop")
    report = (d / ".uak/ADOPTION.md").read_text(encoding="utf-8")
    check("`npm --prefix server test`: it passes on HEAD" in report, "shop: the report says the server's test passed: " + report)
    got = smoke(w, d)
    check(got.returncode == 0 and "PRODUCT_PASS" in text(got), "shop: the smoke runs the server's test: " + text(got)[-800:])
    code = (d / "server/price.js").read_bytes()
    write(d / "server/price.js", "exports.total = () => 0;\n")
    got = smoke(w, d)
    check(got.returncode != 0 and "PRODUCT_FAIL" in text(got) and "PRODUCT_PASS" not in text(got), "shop: a broken server fails it: rc %d %s" % (got.returncode, text(got)[-800:]))
    (d / "server/price.js").write_bytes(code)
    if WINDOWS:   # the stand-in pytest is a shell script, which Windows does not run by name; and each adoption is slow there
        together(bad)
        return "a server test; the other two projects run on Linux and macOS"
    # ledger with pytest: it is pytest that ran, in the adoption and in the smoke, and it can be red.
    d = w.adopted("ledger")[0]
    env = w.with_first("with-pytest")
    report = (d / ".uak/ADOPTION.md").read_text(encoding="utf-8")
    check("`pytest -q`: it passes on HEAD" in report, "ledger: the report says pytest passed: " + report)
    w.pytest_log.write_text("", encoding="utf-8")
    got = smoke(w, d, env)
    check(got.returncode == 0 and "PRODUCT_PASS" in text(got) and w.pytest_log.read_text(encoding="utf-8") == "-q\n", "ledger: the smoke runs pytest -q: " + text(got)[-800:])
    code = (d / "ledger/__init__.py").read_bytes()
    write(d / "ledger/__init__.py", "def balance(entries):\n    return 'nothing'\n")
    got = smoke(w, d, env)
    check(got.returncode != 0 and "PRODUCT_FAIL" in text(got), "ledger: a broken library fails it: rc %d %s" % (got.returncode, text(got)[-800:]))
    (d / "ledger/__init__.py").write_bytes(code)
    # ledger on a machine with no pytest: it is named as missing, there is no adapter, and nothing calls it a pass.
    for how in ("without", "no-module"):
        d, out, _, _ = w.adopted("ledger", how)
        report = (d / ".uak/ADOPTION.md").read_text(encoding="utf-8")
        line = [l for l in report.splitlines() if l.startswith("- The project's own check")][0]
        # Without the program the check is not run; with a Python that has no such module it ran, and its last words name it.
        want = "its tool `pytest` was not found on this machine: its command was not run" if how == "without" else "its last lines say that `pytest` was not found"
        check(want in line and "it is red" not in line, "pytest %s: the report names it as missing, it says: %s" % (how, line))
        said = [l for l in (text(out) + report).splitlines() if re.search(r"\b(pass|passes|passed)\b", re.sub(r"(did not|not) pass(ed)?\b", "", l), re.I)]
        check(not said, "pytest %s: nothing says pass: %s" % (how, said))
        got = smoke(w, d, w.with_first("no-module"))
        check("PRODUCT_PASS" not in text(got), "pytest %s: the smoke is no pass: rc %d %s" % (how, got.returncode, text(got)[-800:]))
        if how == "without":
            check("pytest is not on PATH" in text(out), "the installer names it as missing: " + text(out)[-1500:])
            check(not (d / ".uak/bin/smoke-project").exists(), "no pytest: no adapter is written")
            check("PRODUCT_UNVERIFIED" in text(got), "no pytest: the smoke says it checked no product: rc %d %s" % (got.returncode, text(got)[-800:]))
    # ops: no test command, no adapter, and both the report and start say so.
    d, out, _, _ = w.adopted("ops")
    report = (d / ".uak/ADOPTION.md").read_text(encoding="utf-8")
    line = [l for l in report.splitlines() if l.startswith("- The project's own check")][0]
    check(not (d / ".uak/bin/smoke-project").exists(), "ops: no adapter is written")
    check("no test command" in line, "ops: the report says the project has no test command, it says: " + line)
    got = smoke(w, d)
    check("PRODUCT_PASS" not in text(got) and "PRODUCT_UNVERIFIED" in text(got), "ops: the smoke says it checked no product: rc %d %s" % (got.returncode, text(got)[-800:]))
    d = w.ready("ops")
    got = w.sh(d, "bash .uak/bin/uak start")
    check("main has no .uak/bin/smoke-project" in text(got), "ops: start says there is no product check: " + text(got)[-1500:])
    together(bad)
    return "a server test, pytest or its absence, and none"


def own_hooks_still_run_after_the_human_steps(w):
    r, bad = w.r, []
    check = lambda ok, why: ok or bad.append(why)
    change = {"shop": ("web/src/money.js", "export const money = (n) => '$' + Number(n).toFixed(2);\n"),
              "ledger": ("ledger/__init__.py", "def balance(entries):\n    return sum(entries, 0)\n"),
              "ops": ("scripts/rotate.sh", "#!/bin/sh\nset -eu\nls -t ./*.tgz | tail -n +9\n")}
    for name in (("shop",) if WINDOWS else ("shop", "ledger", "ops")):   # an adoption is slow there
        d = w.ready(name)
        mine = sorted(h for h in HOOKS[name] if h != "pre-push")
        check(sorted(w.published[name]) == sorted(HOOKS[name]), "%s: the team's hooks ran when the kit was published: %s" % (name, w.published[name]))
        check(not w.asked[name], "%s: start and doctor only look, yet they ran the team's %s" % (name, w.asked[name]))
        for h in HOOKS[name]:
            check((d / ".git/hooks" / h).read_bytes() == w.made[name][2][".git/hooks/" + h][1], "%s: %s is still the team's" % (name, h))
        rel, body = change[name]
        write(d / rel, body)
        out = w.sh(d, "git add -A && git commit -m 'A usual change'")
        ran = w.log(name)
        check(out.returncode == 0 and "SECRET_SCAN_PASS" in text(out), "%s: a usual commit passes, with the kit's scan: %s" % (name, text(out)[-800:]))
        check(sorted(ran) == mine, "%s: a commit runs the team's %s once each, it ran %s" % (name, " and ".join(mine), ran or "none"))
        if name == "ops":
            check("Ticket: OPS-1" in r.g(d, "log", "-1", "--format=%B").stdout, "ops: what the team's prepare-commit-msg writes is in the message")
        if name != "ops":   # the own hook still decides
            write(d / rel, body + ("// TEAM-STOP\n" if name == "shop" else "\n"))
            out = w.sh(d, "git commit -am '%s'" % ("Stop" if name == "shop" else "TEAM-STOP"))
            check(out.returncode != 0 and w.log(name) == mine, "%s: the team's hook stops a commit: %s" % (name, text(out)[-800:]))
            r.g(d, "checkout", "-q", "HEAD", "--", rel)
        out = w.sh(d, "git push origin main")
        check(out.returncode == 0, "%s: a push passes: %s" % (name, text(out)[-800:]))
        ran = w.log(name)
        check(ran == [h for h in HOOKS[name] if h == "pre-push"], "%s: the push ran %s" % (name, ran))
        out = w.sh(d, "bash .uak/bin/uak lint")
        check(out.returncode == 0 and "LINT: " not in text(out), "%s: the kit's lint passes: rc %d %s" % (name, out.returncode, text(out)[-800:]))
        check(r.g(d, "status", "--porcelain").stdout == "", "%s: nothing is left to commit" % name)
    together(bad)
    return "each once"


def the_first_claim_is_reached_inside_the_pilot(w):
    r, d = w.r, w.ready("shop")
    human = dict(PERSON, UAK_HUMAN="ana")
    agent = dict(PERSON, UAK_AGENT="ana-1", UAK_MODEL="stand-in-model")
    out = w.sh(d, "bash .uak/bin/uak adopt issues")
    draft = d / ".uak/adopt/issues-plan.md"
    expect(out.returncode == 0 and draft.is_file(), "the issues become a draft: " + text(out)[-800:])
    body = draft.read_text(encoding="utf-8")
    expect("## DRAFT P-001 · The total ignores the discount" in body and "## DRAFT P-002 · Show the total in the page" in body, "both issues: " + body)
    # The person fills the first one as the draft's own comment asks, and nothing else.
    head, rest = body.split("## DRAFT P-001", 1)
    one, two = rest.split("## DRAFT P-002", 1)
    for key, value in (("Paths", "server/price.js, server/price.test.js"), ("Tests", "the_discount_is_taken_off"), ("Acceptance", "two for the price of one")):
        one = re.sub(r"(?m)^- \*\*%s:\*\*[^\n]*$" % key, "- **%s:** %s" % (key, value), one, count=1)
    write(draft, head + "## P-001" + one + "## DRAFT P-002" + two)
    out = w.sh(d, "bash .uak/bin/uak plan " + draft.relative_to(d).as_posix(), env=human)
    expect(out.returncode == 0 and "OK plan" in text(out), "a person publishes it: " + text(out)[-1500:])
    out = w.sh(d, "bash .uak/bin/uak start")
    expect("approve the plan" in text(out) and "START READY" not in text(out), "start waits for the approval: " + text(out)[-1500:])
    project = (d / ".uak/PROJECT.md").read_text(encoding="utf-8")
    write(d / ".uak/PROJECT.md", project.replace("Backlog-Approved: no", "Backlog-Approved: yes"))
    out = w.sh(d, "git add -A && git commit -m 'chore: approve the plan' && git push origin main", env=dict(MAIN, UAK_HUMAN="ana"))
    expect(out.returncode == 0, "a person approves it: " + text(out)[-800:])
    out = w.sh(d, "bash .uak/bin/uak start", env=agent)
    last = [l for l in out.stdout.splitlines() if l.strip()][-1]
    expect(out.returncode == 0 and last.startswith("START READY · bash .uak/bin/wt new P-001"), "start ends ready: " + text(out)[-2500:])
    # A task on web/ is outside the pilot: the plan check refuses it, before anything is claimed and with the claim's own rule.
    write(d / ".uak/adopt/web.md", "# Plan\n\n## P-010 · A page\n\n- **Type:** feature\n- **Priority:** P2\n- **Paths:** web/src/main.js\n- **Depends on:** None\n"
          "- **Tests:** the_page\n- **Verify:** `npm --prefix web test`\n")
    out = w.sh(d, "bash .uak/bin/uak plan .uak/adopt/web.md --check", env=human)
    expect(out.returncode != 0 and "P-010 writes web/src/main.js, outside Pilot-Paths (server/)" in text(out), "a task on web/ is refused: " + text(out)[-800:])
    (d / ".uak/adopt/web.md").unlink()
    out = w.sh(d, last.split(" · ", 1)[1].split("   ")[0], env=agent)
    expect(out.returncode == 0, "wt new claims it: " + text(out)[-1500:])
    trees = [l[9:] for l in r.g(d, "worktree", "list", "--porcelain").stdout.splitlines() if l.startswith("worktree ")]
    expect(len(trees) == 2 and (Path(trees[1]) / "server/price.js").is_file(), "with a worktree of its own: %s" % trees)
    out = w.sh(d, "bash .uak/bin/uak status --task P-001", env=agent)
    expect("P-001 | CLAIMED" in text(out) and "ana-1" in text(out), "the claim is on the remote: " + text(out)[-800:])
    writes = [l for l in w.gh_log.read_text(encoding="utf-8").splitlines() if re.search(r"-X|--method|create|comment|close|merge", l)]
    expect(not writes, "GitHub is only read: %s" % writes)
    return "P-001"


# On Windows each process costs several times what it does on Linux, and the whole file would take minutes: the shop's
# adoption, its check and its hooks run there (paths, line ends, Git Bash); these cases add the same shell and Python code.
NOT_ON_WINDOWS = {a_python_project_is_adopted_without_changes: "one adoption is enough there",
                  a_project_without_tests_is_adopted_without_changes: "one adoption is enough there",
                  the_first_claim_is_reached_inside_the_pilot: "claims have their own Windows tests, and this one costs minutes there"}
TESTS = [a_node_monorepo_is_adopted_without_changes, a_python_project_is_adopted_without_changes,
         a_project_without_tests_is_adopted_without_changes, the_teams_checks_are_the_gate,
         own_hooks_still_run_after_the_human_steps, the_first_claim_is_reached_inside_the_pilot]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    parser.add_argument("--keep", action="store_true", help="leave the projects in their folder, and say where")
    args = parser.parse_args()
    fails = 0
    tmp = tempfile.mkdtemp(prefix="uak-e2e-")
    try:
        world = World(Runner(args.package.resolve(), Path(tmp).resolve(), resolve_binary("bash"), resolve_binary("git")))
        for test in TESTS:
            if args.case and test.__name__ not in args.case:
                continue
            if WINDOWS and test in NOT_ON_WINDOWS:
                print("SKIP %s (Linux and macOS only: %s)" % (test.__name__, NOT_ON_WINDOWS[test]), flush=True)
                continue
            started = time.monotonic()
            try:
                note = test(world)
                print("PASS %s (%s, %.2fs)" % (test.__name__, note, time.monotonic() - started), flush=True)
            except Exception as exc:  # noqa: BLE001
                fails += 1
                print("FAIL %s (%.2fs: %s)" % (test.__name__, time.monotonic() - started, str(exc)[:3000]), flush=True)
    finally:
        if args.keep:
            print("kept: " + tmp)
        else:
            shutil.rmtree(tmp, ignore_errors=True)
    print("ADOPT_END_TO_END_RESULT %s failed=%d" % ("PASS" if not fails else "FAIL", fails))
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
