#!/usr/bin/env python3
"""UAK-334: the one read-only reader of an existing project (lib/adopt_read.py) and the setup page's first screen that
now takes its facts from it. Four projects are built in throwaway folders (a Node monorepo, a Python project with pytest,
a Go project, one with no tests), each with three commits, a README, an agent file, its own CI file and an own hook; the
reader's answer for each is a fixed expected JSON. Real Git, no network, nothing of the project is ever run."""
import argparse
import base64
import hashlib
import importlib.util
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MODULE = None
HOME_LIKE = []


def reader(package=None):
    return (Path(package) if package else ROOT) / ".uak/bin/lib/adopt_read.py"


def git(folder, *args, env=None):
    done = subprocess.run(["git", "-C", str(folder), "-c", "user.name=T", "-c", "user.email=t@example.invalid",
                           "-c", "commit.gpgsign=false", "-c", "core.hooksPath="] + list(args), stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, env=dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1"))
    assert done.returncode == 0, "git %s: %s" % (" ".join(args), done.stdout.decode(errors="replace"))
    return done.stdout.decode()


def put(folder, files):
    for rel, text in files.items():
        path = Path(folder) / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


def project(tmp, name, files, remote=None, hook=None, extra=None):
    """A repository with three commits: the README, the files, then a change."""
    folder = Path(tmp) / name
    folder.mkdir(parents=True)
    git(folder, "init", "-q", "-b", "main")
    # UAK-477: Git starts its own maintenance after a commit, detached where it can; a copy of the fixture (twin_of)
    # then listed a lock file that was gone before it was read. No process of Git's is left working in the fixture.
    for key, value in (("gc.auto", "0"), ("maintenance.auto", "false"), ("gc.autoDetach", "false")):
        git(folder, "config", key, value)
    put(folder, {"README.md": "# %s\n" % name})
    git(folder, "add", "-A")
    git(folder, "commit", "-q", "-m", "one")
    put(folder, files)
    git(folder, "add", "-A")
    git(folder, "commit", "-q", "-m", "two")
    put(folder, {"README.md": "# %s\n\nMore.\n" % name})
    git(folder, "add", "-A")
    git(folder, "commit", "-q", "-m", "three")
    if remote:
        git(folder, "remote", "add", "origin", remote)
    hooks = folder / ".git/hooks"
    hooks.mkdir(exist_ok=True)
    (hooks / "pre-commit.sample").write_text("#!/bin/sh\n")
    for hook_name in ("pre-commit",) if hook is None else hook:
        (hooks / hook_name).write_text("#!/bin/sh\nexit 0\n")
    for rel, text in (extra or {}).items():  # after the commits: ignored or untracked things
        put(folder, {rel: text})
    return folder


def run(folder, package=None, path=None, extra_env=None, cwd=None):
    env = dict(os.environ)
    if path is not None:
        env["PATH"] = path
    env.update(extra_env or {})
    done = subprocess.run([sys.executable, str(reader(package)), str(folder)], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          env=env, timeout=60, cwd=cwd)
    assert done.returncode == 0, done.stderr.decode(errors="replace")
    return done.stdout.decode(), json.loads(done.stdout.decode())


CI_NODE = """name: CI
on: [push]
jobs:
  server-tests:
    name: Server tests
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - run: npm ci
      - name: Test
        working-directory: server
        run: npm test
  web:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - run: |
          npm ci
          # a comment
          npm run build --workspace web
"""
CI_PY = """stages:
  - test
unit:
  stage: test
  image: python:3.12
  script:
    - pip install -e .
    - pytest -q
lint:
  script: ruff check .
"""


def node_project(tmp):
    return project(tmp, "shop", {
        "package.json": json.dumps({"name": "shop", "private": True, "workspaces": ["server", "web"]}),
        "package-lock.json": "{}\n",
        "server/package.json": json.dumps({"scripts": {"test": "jest"}, "dependencies": {"express": "4"}}),
        "server/index.js": "x\n", "server/routes/users.js": "x\n", "server/test/users.test.js": "x\n",
        "web/package.json": json.dumps({"scripts": {"test": "vitest run"}, "dependencies": {"vite": "5", "react": "18"}}),
        "web/src/main.tsx": "x\n", "web/src/App.tsx": "x\n", "web/src/util.js": "x\n",
        "docs/guide.md": "g\n", "node_modules/x/index.js": "x\n", "dist/bundle.js": "x\n", "coverage/lcov.info": "x\n",
        ".gitignore": "node_modules/\ndist/\ncoverage/\n*.log\n",
        ".github/workflows/ci.yml": CI_NODE, ".github/pull_request_template.md": "t\n", "AGENTS.md": "a\n",
    }, remote="https://tok@github.com/acme/shop.git")


NODE_EXPECTED = {
    "version": 1, "commits": 3, "dirty": False, "dirty_unseen": [],
    "modules": [
        {"path": "server/", "files": 3, "languages": ["javascript"], "stack": "express", "test": "cd server && npm test"},
        {"path": "web/", "files": 3, "languages": ["typescript", "javascript"], "stack": "vite", "test": "npm --prefix web test"}],
    "tests": [{"command": "cd server && npm test", "where": "server/", "source": "ci", "hidden": False},
              {"command": "npm --prefix web test", "where": "web/", "source": "script", "hidden": False}],
    "ci": [{"file": ".github/workflows/ci.yml", "kind": "github", "jobs": [
        {"id": "server-tests", "name": "Server tests", "tests": ["cd server && npm test"], "lines": 2},
        {"id": "web", "name": "web", "tests": [], "lines": 2}]}],
    "hooks": {"manager": "", "hooks_path": None, "own": ["pre-commit"], "folder": "inside"},
    "agent_files": ["AGENTS.md"], "pr_template": ".github/pull_request_template.md",
    "shared": [".github/workflows/ci.yml", "package-lock.json"],
    "left_alone": ["coverage/", "dist/", "node_modules/"], "tools_missing": None,
    "remote": {"forge": "github", "slug": "acme/shop"}, "git": {"layout": "folder"},
    "incomplete": [], "cut": {}}


def python_project(tmp):
    return project(tmp, "api", {
        "pyproject.toml": "[project]\nname='api'\ndependencies=['fastapi']\n[tool.pytest.ini_options]\ntestpaths=['tests']\n",
        "app/main.py": "x\n", "app/models.py": "x\n", "tests/test_main.py": "x\n", ".gitlab-ci.yml": CI_PY, "CLAUDE.md": "c\n",
        ".gitignore": ".venv/\n",
    }, remote="git@gitlab.com:team/api.git", hook=("commit-msg",), extra={".venv/lib/x.py": "x\n"})


PY_EXPECTED = {
    "version": 1, "commits": 3, "dirty": False, "dirty_unseen": [],
    "modules": [
        {"path": "app/", "files": 2, "languages": ["python"], "stack": "fastapi", "test": "pytest -q"},
        {"path": "tests/", "files": 1, "languages": ["python"], "stack": "fastapi", "test": "pytest -q"}],
    "tests": [{"command": "pytest -q", "where": ".", "source": "ci", "hidden": False}],
    "ci": [{"file": ".gitlab-ci.yml", "kind": "gitlab", "jobs": [
        {"id": "unit", "name": "unit", "tests": ["pytest -q"], "lines": 2},
        {"id": "lint", "name": "lint", "tests": [], "lines": 1}]}],
    "hooks": {"manager": "", "hooks_path": None, "own": ["commit-msg"], "folder": "inside"},
    "agent_files": ["CLAUDE.md"], "pr_template": None, "shared": [".gitlab-ci.yml"], "left_alone": [".venv/"],
    "tools_missing": None, "remote": {"forge": "gitlab", "slug": "team/api"}, "git": {"layout": "folder"},
    "incomplete": [], "cut": {}}


def go_project(tmp):
    folder = project(tmp, "svc", {
        "go.mod": "module example.com/svc\n\ngo 1.22\n", "go.sum": "\n", "main.go": "package main\n",
        "internal/store/store.go": "package store\n", "internal/store/store_test.go": "package store\n",
        "vendor/x/y.go": "package y\n", "azure-pipelines.yml": "steps:\n- script: go build ./...\n",
        "CLAUDE.md": "c\n", ".cursor/rules/style.mdc": "s\n", ".github/copilot-instructions.md": "i\n",
        "lefthook.yml": "pre-push: {}\n"}, hook=("pre-push",))
    put(folder, {"main.go": "package main\n// edited\n", "untracked.txt": "u\n"})
    return folder


GO_EXPECTED = {
    "version": 1, "commits": 3, "dirty": True, "dirty_unseen": [],
    "modules": [
        {"path": "./", "files": 1, "languages": ["go"], "stack": "go", "test": "go test ./..."},
        {"path": "internal/", "files": 2, "languages": ["go"], "stack": "go", "test": "go test ./..."}],
    "tests": [{"command": "go test ./...", "where": ".", "source": "config", "hidden": False}],
    "ci": [{"file": "azure-pipelines.yml", "kind": "azure", "jobs": []}],
    "hooks": {"manager": "lefthook", "hooks_path": None, "own": ["pre-push"], "folder": "inside"},
    "agent_files": ["CLAUDE.md", ".cursor/rules/", ".github/copilot-instructions.md"], "pr_template": None,
    "shared": ["azure-pipelines.yml", "go.sum"], "left_alone": ["vendor/"], "tools_missing": None, "remote": None, "git": {"layout": "folder"},
    "incomplete": [], "cut": {}}


def plain_project(tmp):
    folder = project(tmp, "site", {
        "index.html": "<p>hi</p>\n", "site.js": "x\n", "assets/app.js": "x\n", "Jenkinsfile": "pipeline { sh 'echo build' }\n",
        "AGENTS.md": "a\n", ".githooks/pre-commit": "#!/bin/sh\n"}, remote="ssh://git@github.com/acme/site")
    git(folder, "config", "core.hooksPath", ".githooks")
    return folder


PLAIN_EXPECTED = {
    "version": 1, "commits": 3, "dirty": False, "dirty_unseen": [],
    "modules": [{"path": "./", "files": 1, "languages": ["javascript"], "stack": "", "test": None},
                {"path": "assets/", "files": 1, "languages": ["javascript"], "stack": "", "test": None}],
    "tests": [], "ci": [{"file": "Jenkinsfile", "kind": "jenkins", "jobs": []}],
    "hooks": {"manager": "", "hooks_path": ".githooks", "own": ["pre-commit"], "folder": "inside"},
    "agent_files": ["AGENTS.md"], "pr_template": None, "shared": [".githooks/pre-commit"], "left_alone": [],
    "tools_missing": [], "remote": {"forge": "github", "slug": "acme/site"}, "git": {"layout": "folder"},
    "incomplete": [], "cut": {}}


def expected(table, found):
    """The expected answer; the tools not on PATH are whatever this machine lacks (asked the same way as the reader)."""
    out = json.loads(json.dumps(table))
    if out["tools_missing"] is None:
        words = {t["command"].split("&&")[-1].split()[0] for t in out["tests"]}
        out["tools_missing"] = sorted(w for w in words if shutil.which(w) is None)
    return out


def tree_hash(folder):
    """Every file under the folder, .git included, by path, size, mtime and content."""
    digest = hashlib.sha256()
    for here, dirs, names in os.walk(str(folder)):
        dirs.sort()
        for name in sorted(names):
            path = os.path.join(here, name)
            stat = os.lstat(path)
            digest.update(("%s|%d|%d\n" % (os.path.relpath(path, str(folder)), stat.st_size, stat.st_mtime_ns)).encode())
            if os.path.isfile(path) and not os.path.islink(path):
                digest.update(Path(path).read_bytes())
    return digest.hexdigest()


# ---- the tests -------------------------------------------------------------------------------------------------

def the_reader_writes_nothing(tmp):
    keys = ["version", "commits", "dirty", "dirty_unseen", "modules", "tests", "ci", "hooks", "agent_files", "pr_template",
            "shared", "left_alone", "tools_missing", "remote", "git", "incomplete", "cut"]
    for make in (node_project, python_project, go_project, plain_project):
        folder = make(tmp)
        git(folder, "status", "-s")  # leave the index as Git left it
        before = tree_hash(folder)
        text, found = run(folder)
        run(folder)
        assert tree_hash(folder) == before, "%s: the reader changed something" % folder.name
        assert list(found) == keys, "the keys, in order: %r" % list(found)
        assert text.count("\n{") == 0 and text.lstrip().startswith("{"), "one JSON object"
    bare = Path(tmp) / "not-a-repo"
    put(bare, {"package.json": '{"scripts": {"test": "jest"}}', "src/a.js": "x\n"})
    before = tree_hash(bare)
    _, found = run(bare)
    assert tree_hash(bare) == before and not (bare / ".git").exists(), "a folder without Git is read and left alone"
    assert found["commits"] == 0 and found["dirty"] is False and found["remote"] is None and found["hooks"]["own"] == []
    assert found["hooks"]["folder"] is None and found["dirty_unseen"] == [] and found["incomplete"] == [], found
    assert found["tests"] == [{"command": "npm test", "where": ".", "source": "script", "hidden": False}], found["tests"]
    missing = subprocess.run([sys.executable, str(reader()), str(Path(tmp) / "nowhere")], stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE)
    assert missing.returncode == 2 and not missing.stdout and str(tmp).encode() not in missing.stderr, missing


def workspace_folders_get_their_stack_and_test(tmp):
    folder = node_project(tmp)
    _, found = run(folder)
    want = expected(NODE_EXPECTED, found)
    assert found == want, "the Node monorepo:\n%s\nexpected\n%s" % (json.dumps(found, indent=1), json.dumps(want, indent=1))
    for make, table in ((python_project, PY_EXPECTED), (go_project, GO_EXPECTED), (plain_project, PLAIN_EXPECTED)):
        _, found = run(make(tmp))
        want = expected(table, found)
        assert found == want, "%s:\n%s\nexpected\n%s" % (make.__name__, json.dumps(found, indent=1), json.dumps(want, indent=1))
    # globs of a pnpm workspace, and the package manager of the lock file
    pnpm = Path(tmp) / "pnpm"
    put(pnpm, {"pnpm-workspace.yaml": "packages:\n  - 'packages/*'\n  - '!packages/old'\n", "pnpm-lock.yaml": "x\n",
               "packages/a/package.json": '{"scripts": {"test": "vitest"}, "dependencies": {"next": "14"}}',
               "packages/a/index.ts": "x\n", "packages/b/package.json": '{"scripts": {"test": "echo \\"no test specified\\""}}',
               "packages/b/index.js": "x\n", "packages/c/x.py": "x\n", "packages/c/pytest.ini": "[pytest]\n"})
    _, found = run(pnpm)
    by = {m["path"]: m for m in found["modules"]}
    assert by["packages/a/"]["test"] == "pnpm --dir packages/a test" and by["packages/a/"]["stack"] == "nextjs", by
    assert by["packages/b/"]["test"] is None, "no test specified is no test: %r" % by["packages/b/"]
    assert by["packages/c/"]["test"] == "pytest packages/c", by["packages/c/"]
    assert "packages/" in by, "the top-level folder is a module too"


def the_ci_command_comes_first(tmp):
    folder = project(tmp, "mixed", {
        "package.json": '{"scripts": {"test": "mocha"}}', "pytest.ini": "[pytest]\n", "index.js": "x\n",
        "Makefile": "test:\n\techo hi\n", "lib/go.mod": "module x\n", "lib/x.go": "x\n",
        ".github/workflows/t.yml": "jobs:\n  t:\n    steps:\n      - run: python -m pytest -x\n      - run: cd sub && cargo test\n"
                                   "      - run: echo \"npm test\" && make -C x test | tee out\n"})
    _, found = run(folder)
    got = [(t["command"], t["source"]) for t in found["tests"]]
    assert got[0] == ("python -m pytest -x", "ci") and ("cd sub && cargo test", "ci") in got, got
    sources = [s for _, s in got]
    assert sources == sorted(sources, key=["ci", "script", "config"].index), "ci, then script, then config: %r" % got
    assert ("npm test", "script") in got and got.index(("npm test", "script")) < [c for c, _ in got].index("go -C lib test ./..."), got
    assert not any(c == "pytest" for c, _ in got), "the same tool in the same folder is listed once, as the CI runs it: %r" % got
    assert ("make -C x test", "ci") in got and not any("echo" in c for c, _ in got), got
    assert ("go -C lib test ./...", "config") in got and got[-1][1] == "config", got


def own_hooks_and_managers_are_found(tmp):
    _, found = run(node_project(tmp))
    assert found["hooks"] == {"manager": "", "hooks_path": None, "own": ["pre-commit"], "folder": "inside"}, found["hooks"]
    _, found = run(plain_project(tmp))
    assert found["hooks"] == {"manager": "", "hooks_path": ".githooks", "own": ["pre-commit"], "folder": "inside"}, found["hooks"]
    for rel, text, manager in ((".husky/pre-commit", "x\n", "husky"), ("lefthook.yaml", "x: 1\n", "lefthook"),
                               (".pre-commit-config.yaml", "repos: []\n", "pre-commit")):
        folder = project(tmp, "m-" + manager, {rel: text}, hook=())
        _, found = run(folder)
        assert found["hooks"] == {"manager": manager, "hooks_path": None, "own": [], "folder": "inside"}, (manager, found["hooks"])
    folder = project(tmp, "no-hooks", {"a.py": "x\n"}, hook=())
    _, found = run(folder)
    assert found["hooks"] == {"manager": "", "hooks_path": None, "own": [], "folder": "inside"}, "a sample hook is no hook: %r" % found["hooks"]
    folder = project(tmp, "husky-shim", {".husky/pre-commit": "npm test\n", ".husky/_/pre-commit": "#!/bin/sh\n"}, hook=())
    git(folder, "config", "core.hooksPath", ".husky/_")
    _, found = run(folder)
    assert found["hooks"] == {"manager": "husky", "hooks_path": ".husky/_", "own": [], "folder": "inside"}, \
        "husky's generated shims are not hooks of the project's own: %r" % found["hooks"]


def shared_files_follow_the_kits_list(tmp):
    config = (ROOT / ".uak/bin/lib/config.sh").read_text(encoding="utf-8")
    line = next(l for l in config.splitlines() if l.startswith("UAK_SHARED_RES='"))
    spec = importlib.util.spec_from_file_location("adopt_read_under_test", str(reader()))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.SHARED_RES == line[len("UAK_SHARED_RES='"):-1], "the copy in the reader is the kit's list"
    files = {"db/migrations/001.sql": "x\n", "yarn.lock": "x\n", "Cargo.lock": "x\n", "src/app.js": "x\n", "secrets/k.txt": "x\n",
             "contracts/api.json": "{}\n", "package-lock.json": "{}\n", "Gemfile.LOCK": "x\n"}
    folder = project(tmp, "shared", files)
    _, found = run(folder)
    assert found["shared"] == ["Cargo.lock", "Gemfile.LOCK", "contracts/api.json", "db/migrations/001.sql", "package-lock.json",
                               "yarn.lock"], found["shared"]
    # the list is read from config.sh next to the reader: a package whose list names /secrets/ finds that folder too
    package = Path(tmp) / "pkg"
    (package / ".uak/bin/lib").mkdir(parents=True)
    shutil.copy(str(reader()), str(package / ".uak/bin/lib/adopt_read.py"))
    (package / ".uak/bin/lib/config.sh").write_text(line.replace("UAK_SHARED_RES='", "UAK_SHARED_RES='/secrets/ ") + "\n")
    _, other = run(folder, package=package)
    assert "secrets/k.txt" in other["shared"] and "src/app.js" not in other["shared"], other["shared"]


def no_absolute_path_is_printed(tmp):
    needles = [str(tmp), os.path.realpath(str(tmp)), str(Path.home()), "t@example.invalid", "tok@", "secret"]
    user = os.environ.get("USER") or os.environ.get("USERNAME") or ""
    if len(user) > 3:
        needles.append(user)
    for make in (node_project, python_project, go_project, plain_project):
        text, _ = run(make(tmp))
        for needle in needles:
            assert needle not in text, "%s: %r is printed" % (make.__name__, needle)
    folder = project(tmp, "odd", {"a.py": "x\n"}, remote="https://user:secret@example.com/team/odd.git")
    outside = Path(tmp) / "outside-hooks"
    outside.mkdir()
    (outside / "pre-push-outside").write_text("#!/bin/sh\n")
    git(folder, "config", "core.hooksPath", str(outside))
    text, found = run(folder)
    assert found["hooks"] == {"manager": "", "hooks_path": "(outside the project)", "own": [], "folder": "outside"}, found["hooks"]
    assert "pre-push-outside" not in text, "a folder outside the project is never listed"
    assert found["remote"] == {"forge": "other", "slug": "team/odd"} and "secret" not in text and str(tmp) not in text, found["remote"]
    git(folder, "config", "core.hooksPath", str(folder / ".git/hooks"))
    _, found = run(folder)
    assert found["hooks"]["hooks_path"] == ".git/hooks", "an absolute path inside the project is made relative"
    git(folder, "remote", "set-url", "origin", str(outside))
    _, found = run(folder)
    assert found["remote"] is None, "a remote that is a folder on this machine says nothing: %r" % found["remote"]


def setup_page_answers_as_before(tmp):
    srv = types.SimpleNamespace(installer=str(Path(tmp) / "install.sh"))
    fields = ["repo", "commits", "hooks", "ci", "tests", "stack", "harness", "kit_files"]

    def detect(folder):
        got = MODULE.detect_project(srv, folder)
        assert sorted(got) == sorted(fields), "the same fields: %r" % sorted(got)
        return got

    old = project(tmp, "old-one", {".husky/pre-commit": "x\n", ".github/workflows/ci.yml": "name: ci\n",
                                   "package.json": '{"scripts": {"test": "vitest"}, "dependencies": {"next": "14"}}',
                                   ".claude/settings.json": "{}\n"}, hook=())
    got = detect(old)
    assert (got["repo"], got["commits"], got["hooks"], got["ci"], got["tests"], got["stack"], got["harness"]) == \
        ("existing", 3, "husky", "GitHub Actions", "npm test", "nextjs", ["claude"]), got
    fresh = Path(tmp) / "fresh-one"
    fresh.mkdir()
    git(fresh, "init", "-q", "-b", "main")
    (fresh / "lefthook.yml").write_text("pre-commit: {}\n")
    got = detect(fresh)
    assert (got["repo"], got["commits"], got["hooks"], got["ci"], got["tests"], got["stack"]) == ("new", 0, "lefthook", "", "", ""), got
    assert not (fresh / ".uak").exists() and not (old / ".uak").exists()
    got = detect(project(tmp, "own-hook", {"a.txt": "x\n"}))
    assert got["hooks"] == "git hooks of its own", got
    got = detect(project(tmp, "py", {"pyproject.toml": "[project]\ndependencies=['fastapi']\n", "tests/test_a.py": "x\n"}, hook=()))
    assert (got["tests"], got["stack"], got["hooks"]) == ("pytest", "fastapi-react", ""), got
    for name, files, tests, stack in (("go", {"go.mod": "module x\n"}, "go test ./...", "go"),
                                      ("rs", {"Cargo.toml": "[package]\n"}, "cargo test", ""),
                                      ("jv", {"pom.xml": "<project>spring-boot</project>"}, "mvn test", "spring-boot"),
                                      ("mk", {"Makefile": "test:\n\ttrue\n"}, "make test", ""),
                                      ("dj", {"manage.py": "x\n"}, "", "django"),
                                      ("ex", {"package.json": '{"dependencies": {"expo": "1"}}'}, "", "expo")):
        got = detect(project(tmp, name, files, hook=()))
        assert (got["tests"], got["stack"]) == (tests, stack), (name, got)
    got = detect(node_project(tmp))
    assert (got["tests"], got["stack"], got["hooks"]) == ("cd server && npm test", "", "git hooks of its own"), got
    got = detect(Path(tmp) / "nothing-here")
    assert got["repo"] == "new" and got["commits"] == 0, "a folder that does not exist is a new project: %r" % got


# ---- the project's own programs never run (each case first shows, on a twin copy, that plain Git DOES run them) -----

MARK_SCRIPT = ("import sys\nopen(sys.argv[1], 'a').close()\n"
               "if sys.argv[2:3] == ['cat']:\n    sys.stdout.buffer.write(sys.stdin.buffer.read())\n")


class Marks:
    """A folder of marker files inside the test's own temp dir, and the command that creates one."""

    def __init__(self, tmp):
        self.folder = Path(tmp) / "marks"
        self.folder.mkdir(exist_ok=True)
        self.script = Path(tmp) / "mark.py"
        self.script.write_text(MARK_SCRIPT)

    def command(self, name, cat=False):
        return '"%s" "%s" "%s"%s' % (Path(sys.executable).as_posix(), self.script.as_posix(),
                                      (self.folder / name).as_posix(), " cat" if cat else "")

    def script_file(self, path, name):
        """An executable script at `path` that creates the marker `name` (a hook, or an fsmonitor given as a path)."""
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text("#!/bin/sh\n%s\n" % self.command(name))
        os.chmod(str(path), 0o755)

    def fired(self):
        return sorted(p.name for p in self.folder.iterdir())

    def clear(self):
        for item in self.folder.iterdir():
            item.unlink()


def plain_git(folder, *args, env=None):
    """Git as a person would run it in the folder (no -c of the test's own)."""
    return subprocess.run(["git", "-C", str(folder)] + list(args), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          timeout=60, env=env)


def config_string(text):
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def append_config(folder, text):
    with open(str(Path(folder) / ".git/config"), "a", encoding="utf-8") as handle:
        handle.write(text)


def stale(folder):
    """Every work-tree file gets an old modification time: Git no longer trusts what the index recorded and reads them."""
    for here, dirs, names in os.walk(str(folder)):
        dirs[:] = [d for d in dirs if d != ".git"]
        for name in names:
            os.utime(os.path.join(here, name), (1000000000, 1000000000))


def twin_of(folder):
    """A copy of the fixture, for the plain Git commands that prove it hostile. UAK-477: Git's own lock files (`*.lock`
    in a git dir) are left out, and a file of a git dir that is gone between the listing and the copy is not an error
    (Git removes its temporary files when it likes); every other copy error still fails the case."""
    twin = Path(str(folder) + "-twin")

    def in_git_dir(path):
        return ".git" in os.path.relpath(path, str(folder)).split(os.sep)

    def no_locks(here, names):
        return [name for name in names if name.endswith(".lock")] if in_git_dir(here) else []

    def copy(source, target):
        try:
            return shutil.copy2(source, target)
        except FileNotFoundError as gone:  # the error names the file it missed; where it names none, look again
            missed = gone.filename == source if gone.filename is not None else not os.path.lexists(source)
            if not missed or not in_git_dir(source):
                raise
            return target

    shutil.copytree(str(folder), str(twin), symlinks=True, ignore=no_locks, copy_function=copy)
    return twin


def reader_starts_nothing(folder, marks):
    marks.clear()
    _, found = run(folder)
    assert marks.fired() == [], "the reader started the project's own program: %r" % marks.fired()
    return found


# Filter names Git accepts as a config subsection and a .gitattributes value can select: "=" (round 2: `-c` splits a
# key at its first "="), dots and ".clean" inside, quotes, a backslash, a leading "-", shell characters, non-ASCII.
SELECTABLE = ["evil", "x=y", "f=", "=x", "f=x", "a.b", "x.clean", "x.clean=", "x.y=z.clean", 'q"uote', "back\\slash",
              "-lead", "--lead=x", "semi;colon", "hash#", "br]ack[et", "dollar$HOME", "\u00fc\u00f1"]
# A name with a space or a tab is a valid subsection, but .gitattributes ends a value at whitespace: nothing selects it.
UNSELECTABLE = ["a b", "tab\tname"]


def a_project_s_own_programs_never_run(tmp):
    """Clean and smudge filters (required) under every hostile name, written by hand into .git/config, and a
    post-index-change hook: plain `git status` runs every clean filter and the hook, `git checkout` every smudge. The
    names with "=" also stand alone (round 2's repository): together with the others, a reader that passes the names
    to `-c` may fail at once on another name and hide that one."""
    marks = Marks(tmp)
    for label, selectable, unselectable in (("equals", ["x=y", "f=", "x.clean="], []), ("all", SELECTABLE, UNSELECTABLE)):
        files = dict(("f%d.txt" % i, "line %d\n" % i) for i in range(len(selectable)))
        folder = project(tmp, "filters-" + label, files, hook=())
        put(folder, {".gitattributes": "".join("f%d.txt filter=%s\n" % (i, n) for i, n in enumerate(selectable))})
        git(folder, "add", "-A")
        git(folder, "commit", "-q", "-m", "attributes")
        block = ""
        for i, name in enumerate(selectable + unselectable):
            block += "[filter %s]\n\tclean = %s\n\tsmudge = %s\n\trequired = true\n" % (
                config_string(name), config_string(marks.command("clean-%d" % i, cat=True)),
                config_string(marks.command("smudge-%d" % i, cat=True)))
        append_config(folder, block)
        listed = git(folder, "config", "--name-only", "--get-regexp", r"^filter\..*\.clean$").splitlines()
        assert sorted(listed) == sorted("filter.%s.clean" % n for n in selectable + unselectable), listed
        marks.script_file(folder / ".git/hooks/post-index-change", "hook")
        stale(folder)
        twin = twin_of(folder)
        marks.clear()
        plain_git(twin, "status", "--porcelain")
        want = sorted(["hook"] + ["clean-%d" % i for i in range(len(selectable))])
        assert marks.fired() == want, "the fixture is hostile: plain git status runs %r" % marks.fired()
        marks.clear()
        for name in files:
            (twin / name).unlink()
        plain_git(twin, "checkout", "--", ".")
        want = sorted(["hook"] + ["smudge-%d" % i for i in range(len(selectable))])
        assert marks.fired() == want, "plain checkout smudges: %r" % marks.fired()
        found = reader_starts_nothing(folder, marks)
        assert found["commits"] == 4 and found["dirty"] is False, (label, found["commits"], found["dirty"])


def process_filters_never_run(tmp):
    """A long-running process filter with required = true, one repository per name (plain Git stops at the first)."""
    marks = Marks(tmp)
    for i, name in enumerate(("p=x", "-p", "p.process", "evil")):
        folder = project(tmp, "process-%d" % i, {"a.txt": "a\n"}, hook=())
        put(folder, {".gitattributes": "a.txt filter=%s\n" % name})
        git(folder, "add", "-A")
        git(folder, "commit", "-q", "-m", "attributes")
        append_config(folder, "[filter %s]\n\tprocess = %s\n\trequired = true\n" % (
            config_string(name), config_string(marks.command("process-%d" % i))))
        stale(folder)
        twin = twin_of(folder)
        marks.clear()
        plain_git(twin, "status", "--porcelain")
        assert marks.fired() == ["process-%d" % i], "plain git status starts the process filter: %r" % marks.fired()
        reader_starts_nothing(folder, marks)


def fsmonitor_never_runs(tmp):
    """core.fsmonitor as a program with arguments and as the path of a hook script (relative to the work tree, like
    .git/hooks/fsmonitor-watchman; Git hands the path to a shell, so a temp dir with a space would break an absolute
    one): plain `git status` runs both."""
    marks = Marks(tmp)
    for label in ("program", "path"):
        folder = project(tmp, "fsmonitor-" + label, {"a.py": "x\n", ".gitattributes": "a.py filter=plain\n"})
        marks.script_file(folder / ".git/fsmonitor-hook", "fsmonitor-path")
        value = marks.command("fsmonitor-program") if label == "program" else ".git/fsmonitor-hook"
        git(folder, "config", "filter.plain.clean", "cat")  # a file Git reads through a filter, as in the other cases
        git(folder, "config", "core.fsmonitor", value)
        stale(folder)
        twin = twin_of(folder)
        marks.clear()
        seen = plain_git(twin, "status", "--porcelain")
        assert marks.fired() == ["fsmonitor-" + label], "plain git status runs the fsmonitor: %r (git said %r)" % (
            marks.fired(), seen.stderr.decode(errors="replace")[:300])
        found = reader_starts_nothing(folder, marks)
        assert found["commits"] == 3 and found["dirty"] is False, found


def an_included_config_and_a_submodule_start_nothing(tmp):
    """A filter and an fsmonitor from a file .git/config includes, and a submodule whose own configuration has both."""
    marks = Marks(tmp)
    folder = project(tmp, "included", {"a.txt": "a\n"})
    put(folder, {".gitattributes": "*.txt filter=inc\n"})
    git(folder, "add", "-A")
    git(folder, "commit", "-q", "-m", "attributes")
    extra = folder / ".git/extra.config"  # inside ROOT: an include from outside is not read at all (see below)
    extra.write_text("[filter \"inc\"]\n\tclean = %s\n[core]\n\tfsmonitor = %s\n" % (
        config_string(marks.command("include-clean", cat=True)), config_string(marks.command("include-fsmonitor"))))
    append_config(folder, "[include]\n\tpath = %s\n" % config_string(extra.as_posix()))
    sub = project(tmp, "included/sub", {"s.txt": "s\n", ".gitattributes": "*.txt filter=subf\n"}, hook=())
    append_config(sub, "[filter \"subf\"]\n\tclean = %s\n" % config_string(marks.command("sub-clean", cat=True)))
    git(folder, "add", "sub")
    put(folder, {".gitmodules": "[submodule \"sub\"]\n\tpath = sub\n\turl = ./sub\n"})
    git(folder, "add", ".gitmodules")
    git(folder, "commit", "-q", "-m", "submodule")
    stale(folder)
    twin = twin_of(folder)
    marks.clear()
    plain_git(twin, "status", "--porcelain")
    assert marks.fired() == ["include-clean", "include-fsmonitor", "sub-clean"], "plain git status runs %r" % marks.fired()
    found = reader_starts_nothing(folder, marks)
    assert found["commits"] == 5 and found["dirty"] is False, (found["commits"], found["dirty"])


def raw_commit(folder, tree, parent):
    """A commit object written as is (its tree or parent may be missing here); HEAD's branch moves to it."""
    body = "tree %s\nparent %s\nauthor T <t@example.invalid> 1 +0000\ncommitter T <t@example.invalid> 1 +0000\n\nraw\n" % (
        tree, parent)
    done = subprocess.run(["git", "-C", str(folder), "hash-object", "-t", "commit", "-w", "--stdin", "--literally"],
                          input=body.encode(), stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)
    assert done.returncode == 0, done.stderr
    git(folder, "update-ref", "refs/heads/main", done.stdout.decode().strip())


def a_partial_clone_fetches_nothing(tmp):
    """A promisor remote whose upload-pack is the project's program: Git fetches a missing tree (git status) or a
    missing parent commit (git rev-list) by running it; the reader reads neither."""
    marks = Marks(tmp)
    upstream = project(tmp, "upstream", {"z.txt": "z\n"}, hook=())
    tree, parent = git(upstream, "rev-parse", "HEAD^{tree}").strip(), git(upstream, "rev-parse", "HEAD").strip()
    for label in ("tree", "parent"):
        folder = project(tmp, "partial-" + label, {"a.txt": "a\n"})
        git(folder, "remote", "add", "origin", upstream.as_posix())
        git(folder, "config", "remote.origin.promisor", "true")
        git(folder, "config", "remote.origin.uploadpack", marks.command("upload-pack"))
        if label == "tree":
            raw_commit(folder, tree, git(folder, "rev-parse", "HEAD").strip())
            proof = ("status", "--porcelain")
        else:
            raw_commit(folder, git(folder, "rev-parse", "HEAD^{tree}").strip(), parent)
            proof = ("rev-list", "--count", "HEAD")
        twin = twin_of(folder)
        marks.clear()
        plain_git(twin, *proof)
        if label == "parent" and not marks.fired():
            # Git 2.56 no longer fetches a missing parent for rev-list (2.34 does: --missing=allow-any holds it there);
            # the fixture is still armed: looking the parent up fetches it through the project's program
            plain_git(twin, "cat-file", "-e", parent)
        assert marks.fired() == ["upload-pack"], "plain git %s fetches through the project's program: %r" % (proof[0], marks.fired())
        found = reader_starts_nothing(folder, marks)
        assert found["remote"] is None, "a remote that is a folder here says nothing: %r" % found["remote"]
        if label == "tree":
            assert found["commits"] == 4, found["commits"]


def git_in_the_project_folder_is_not_run(tmp):
    """A program named git in the project, and the reader started from there with "." in PATH."""
    if os.name == "nt":
        return  # the twin would need an .exe; the same code path runs on Linux and macOS
    marks = Marks(tmp)
    folder = project(tmp, "own-git", {"a.py": "x\n"})
    marks.script_file(folder / "git", "own-git")
    path = "." + os.pathsep + os.environ.get("PATH", "")
    subprocess.run(["git", "--version"], cwd=str(folder), env=dict(os.environ, PATH=path), stdout=subprocess.PIPE,
                   stderr=subprocess.PIPE, timeout=60)
    assert marks.fired() == ["own-git"], "a bare git started from the project runs its program: %r" % marks.fired()
    for path in (path, str(folder) + os.pathsep + os.environ.get("PATH", "")):  # ".", then the project's own folder
        marks.clear()
        _, found = run(folder, path=path, cwd=str(folder))
        assert marks.fired() == [], "the reader ran the project's git (PATH %s...)" % path[:20]
        assert found["commits"] == 3, "the real git answered: %r" % found["commits"]


def the_callers_git_environment_is_not_used(tmp):
    """GIT_DIR, GIT_WORK_TREE, GIT_INDEX_FILE and GIT_CONFIG_* of the caller would point Git at another repository."""
    other = project(tmp, "other", {"o.txt": "o\n", "p.txt": "p\n"})
    git(other, "commit", "-q", "--allow-empty", "-m", "four")
    folder = project(tmp, "mine", {"a.py": "x\n"})
    env = {"GIT_DIR": str(other / ".git"), "GIT_WORK_TREE": str(other), "GIT_INDEX_FILE": str(other / ".git/index"),
           "GIT_CONFIG_PARAMETERS": "'core.hookspath'='elsewhere'", "GIT_CONFIG_COUNT": "1",
           "GIT_CONFIG_KEY_0": "core.hooksPath", "GIT_CONFIG_VALUE_0": "elsewhere"}
    seen = plain_git(folder, "rev-list", "--count", "HEAD", env=dict(os.environ, **env))
    assert seen.stdout.decode().strip() == "4", "the environment moves plain Git: %r" % seen.stdout
    _, alone = run(folder)
    _, moved = run(folder, extra_env=env)
    assert moved == alone and moved["commits"] == 3 and moved["hooks"]["hooks_path"] is None, moved


def a_repository_git_refuses_is_read_without_crash(tmp):
    """Git refuses a repository another user owns (safe.directory); its message must not reach the answer."""
    if os.name == "nt":
        return  # the stand-in below is a shell script
    folder = project(tmp, "not-mine", {"a.py": "x\n"}, remote="https://github.com/acme/x.git")
    refused = plain_git(folder, "rev-parse", "--show-prefix", env=dict(os.environ, GIT_TEST_ASSUME_DIFFERENT_OWNER="1"))
    if refused.returncode == 0:
        return  # a Git older than its ownership check (2.35.2)
    assert b"safe.directory" in refused.stderr, refused.stderr
    stand_in = Path(tmp) / "bin"
    stand_in.mkdir()
    (stand_in / "git").write_text('#!/bin/sh\nGIT_TEST_ASSUME_DIFFERENT_OWNER=1 exec "%s" "$@"\n' % shutil.which("git"))
    os.chmod(str(stand_in / "git"), 0o755)
    text, found = run(folder, path=str(stand_in) + os.pathsep + os.environ.get("PATH", ""))
    assert (found["commits"], found["dirty"], found["remote"], found["hooks"]["own"]) == (0, False, None, []), found
    assert "safe.directory" not in text and "dubious" not in text, text


def a_link_out_of_the_project_is_not_followed(tmp):
    outside = Path(tmp) / "outside.json"
    outside.write_text('{"scripts": {"test": "jest"}, "dependencies": {"next": "14"}}')
    away = Path(tmp) / "away"
    put(away, {"workflows/ci.yml": "jobs:\n  t:\n    steps:\n      - run: npm test\n",
               "pkgs/a/package.json": '{"scripts": {"test": "jest"}}', "pkgs/a/index.js": "x\n"})
    folder = project(tmp, "linked", {"src/a.js": "x\n", "package.json": '{"workspaces": ["pkgs/*"]}'})
    try:
        os.symlink(str(outside), str(folder / "src/package.json"))
        os.symlink(str(outside), str(folder / ".gitignore"))
        os.symlink(str(away), str(folder / ".github"), target_is_directory=True)  # .github/workflows/ci.yml through a link
        os.symlink(str(away / "pkgs"), str(folder / "pkgs"), target_is_directory=True)
    except (OSError, NotImplementedError):
        return  # no symbolic links here (Windows without the privilege)
    _, found = run(folder)
    assert found["tests"] == [] and found["ci"] == [], "a link was read: %r %r" % (found["tests"], found["ci"])
    assert [m["path"] for m in found["modules"]] == ["src/"] and found["modules"][0]["stack"] == "", found["modules"]


def git_says_dirty(folder):
    """What `git status` says, asked without letting it write the index."""
    seen = plain_git(folder, "status", "--porcelain", "--untracked-files=no", env=dict(os.environ, GIT_OPTIONAL_LOCKS="0"))
    return bool(seen.stdout.strip())


def dirty_means_tracked_files_only(tmp):
    folder = project(tmp, "d", {"a.py": "x\n", "lib/x.py": "lx\n", "b.py": "b\n", "c.py": "c\n"})

    def check(want, why):
        got = run(folder)[1]["dirty"]
        assert got is want, "%s: the reader says %r" % (why, got)
        assert git_says_dirty(folder) is want, "%s: git status disagrees with the fixture" % why

    put(folder, {"untracked.txt": "u\n"})
    check(False, "an untracked file is not a change to a tracked file")
    os.utime(str(folder / "a.py"), (1000000000, 1000000000))
    check(False, "a file touched, its bytes the same")
    put(folder, {"a.py": "changed\n"})
    check(True, "a tracked file changed")
    git(folder, "add", "a.py")
    check(True, "a staged change")
    git(folder, "commit", "-q", "-m", "x")
    check(False, "committed")
    (folder / "b.py").unlink()
    check(True, "a tracked file is gone")
    git(folder, "checkout", "--", "b.py")
    check(False, "back")
    # racy: size and times (the change time too) exactly as the index records them, but the index was written in that
    # same tick. Only an index written by hand holds the stat data of bytes it does not name.
    past = 1000000000 * 1000000000 + 123456789
    (folder / "c.py").write_text("C\n")
    os.utime(str(folder / "c.py"), ns=(past, past))
    write_index_as_is(folder, {"c.py": git(folder, "rev-parse", "HEAD:c.py").strip()})
    check(False, "a change Git cannot see either: size and times as recorded, the index written later")
    os.utime(str(folder / ".git/index"), ns=(past, past))
    check(True, "the index written in the same tick as the file: the bytes decide")
    git(folder, "checkout", "--", "c.py")
    git(folder, "update-index", "--refresh")
    check(False, "back")
    # the index written in the tick the file changed: Git smudged its size (0); the bytes still decide
    future = (int(time.time()) + 3600) * 1000000000
    os.utime(str(folder / "a.py"), ns=(future, future))
    git(folder, "update-index", "--refresh")
    check(False, "a racily clean entry, smudged by Git, whose bytes are the index's")
    git(folder, "update-index", "--skip-worktree", "b.py")
    git(folder, "update-index", "--assume-unchanged", "a.py")
    (folder / "b.py").unlink()
    put(folder, {"a.py": "edited under assume-unchanged\n"})
    check(False, "skip-worktree and assume-unchanged files are not looked at")
    git(folder, "update-index", "--no-skip-worktree", "b.py")
    git(folder, "update-index", "--no-assume-unchanged", "a.py")
    git(folder, "checkout", "--", "a.py", "b.py")
    check(False, "back")
    put(folder, {"new.py": "n\n"})
    git(folder, "add", "-N", "new.py")
    check(True, "a file added with intent to add")
    git(folder, "rm", "-q", "--cached", "new.py")
    check(False, "back")
    if os.name != "nt":
        os.chmod(str(folder / "a.py"), 0o755)
        check(True, "the executable bit changed")
        os.chmod(str(folder / "a.py"), 0o644)
        check(False, "back")
        git(folder, "config", "core.fileMode", "false")
        os.chmod(str(folder / "a.py"), 0o755)
        check(False, "the executable bit where Git does not track it (core.fileMode false)")
        os.chmod(str(folder / "a.py"), 0o644)
        git(folder, "config", "core.fileMode", "true")
        copy = Path(tmp) / "lib-copy"
        shutil.copytree(str(folder / "lib"), str(copy))
        shutil.rmtree(str(folder / "lib"))
        os.symlink(str(copy), str(folder / "lib"))
        check(True, "a tracked folder replaced by a link (to a copy with the same size and time)")
    big = project(tmp, "big", {"a.py": "x\n"})
    (big / "big.bin").write_bytes(b"\0" * (16 * 1024 * 1024 + 1))
    git(big, "add", "big.bin")
    git(big, "commit", "-q", "-m", "big")
    assert run(big)[1]["dirty"] is False, "a big file as the index recorded it"
    os.utime(str(big / "big.bin"), (1000000000, 1000000000))
    assert run(big)[1]["dirty"] is True, "a file over 16 MB is not hashed: touched, it counts as changed"
    fresh = Path(tmp) / "fresh"
    fresh.mkdir()
    git(fresh, "init", "-q", "-b", "main")
    assert run(fresh)[1]["dirty"] is False, "an empty repository"
    put(fresh, {"a.py": "x\n"})
    git(fresh, "add", "a.py")
    assert run(fresh)[1]["dirty"] is True, "a file staged before the first commit"
    bare = Path(tmp) / "bare.git"
    git(Path(tmp), "clone", "-q", "--bare", str(folder), str(bare))
    _, found = run(bare)
    assert (found["commits"], found["dirty"]) == (4, False), "a bare repository has no work tree: %r" % found


def write_index(folder, entries):
    """A version 2 index written byte by byte: [(path bytes, stat of the file it stands for, blob id)]. Git refuses
    to add a path like "../x" itself; a hostile repository can ship such an index anyway."""
    body = b"DIRC" + struct.pack(">II", 2, len(entries))
    for path, info, oid in sorted(entries):
        sec, nsec = divmod(info.st_mtime_ns, 1000000000)
        body += struct.pack(">10I", sec, nsec, sec, nsec, 0, 0, 0o100644, 0, 0, info.st_size & 0xFFFFFFFF)
        body += bytes.fromhex(oid) + struct.pack(">H", min(len(path), 0xFFF)) + path
        body += b"\0" * (8 - (62 + len(path)) % 8)
    (Path(folder) / ".git/index").write_bytes(body + hashlib.sha1(body).digest())


def write_index_as_is(folder, older, index=None):
    """A version 2 index of every tracked file with the stat data it has now (as Git records it: no device, inode or
    owner on Windows), naming for each path in `older` that blob id (HEAD's, as committed: on Windows the bytes
    written as text end in CRLF) instead of the file's own."""
    entries = []
    for line in git(folder, "ls-files", "-s", "-z").split("\0"):
        if not line:
            continue
        meta, path = line.split("\t", 1)
        mode, oid, _ = meta.split()
        oid = older.get(path, oid)
        info = os.lstat(str(Path(folder) / path))
        csec, cnsec = divmod(info.st_ctime_ns, 1000000000)
        msec, mnsec = divmod(info.st_mtime_ns, 1000000000)
        owner = (0, 0, 0, 0) if os.name == "nt" else (info.st_dev, info.st_ino, info.st_uid, info.st_gid)
        dev, ino, uid, gid = (v & 0xFFFFFFFF for v in owner)
        entries.append((path.encode(), struct.pack(">10I", csec & 0xFFFFFFFF, cnsec, msec & 0xFFFFFFFF, mnsec, dev, ino,
                                                   int(mode, 8), uid, gid, info.st_size & 0xFFFFFFFF), oid))
    body = b"DIRC" + struct.pack(">II", 2, len(entries))
    for path, stat_data, oid in sorted(entries):
        body += stat_data + bytes.fromhex(oid) + struct.pack(">H", min(len(path), 0xFFF)) + path
        body += b"\0" * (8 - (62 + len(path)) % 8)
    Path(index or Path(folder) / ".git/index").write_bytes(body + hashlib.sha1(body).digest())


def an_index_path_out_of_the_project_counts_as_a_change(tmp):
    """An index entry "../outside.txt" (or, on Windows, one with a backslash) whose size, time and bytes match a file
    outside ROOT: the reader never looks there. The repository is a partial clone, so HEAD's tree is not compared."""
    outside = Path(tmp) / "outside.txt"
    outside.write_text("o\n")
    oid = hashlib.sha1(b"blob 2\0o\n").hexdigest()
    names = [b"../outside.txt"] + ([b"sub\\..\\..\\outside.txt"] if os.name == "nt" else [])
    for i, name in enumerate(names):
        folder = project(tmp, "crafted-%d" % i, {"a.txt": "a\n"})
        git(folder, "config", "remote.origin.promisor", "true")
        if name.startswith(b"sub"):
            (folder / "sub").mkdir()
        write_index(folder, [(name, outside.stat(), oid)])
        listed = plain_git(folder, "ls-files", "-z").stdout
        assert listed == name + b"\0", "Git lists the crafted entry: %r" % listed
        assert run(folder)[1]["dirty"] is True, "the entry %r is a change, never a file outside the project" % name


def a_quoted_command_is_text(tmp):
    folder = project(tmp, "quoted", {"a.js": "x\n", ".github/workflows/t.yml":
                                     "jobs:\n  t:\n    steps:\n      - run: echo \"cd server && npm test now\"\n"
                                     "      - run: echo 'pytest' ; echo done\n"})
    _, found = run(folder)
    assert found["tests"] == [], "text inside quotes is no command: %r" % found["tests"]


# ---- round 4: any content is read without failing; nothing outside the project is listed or opened ---------------

def run_clean(folder, why, package=None, extra_env=None, timeout=40):
    """The reader on a hostile folder: exit 0, nothing on stderr, no traceback, one JSON object, within `timeout`."""
    env = dict(os.environ, **(extra_env or {}))
    try:
        done = subprocess.run([sys.executable, str(reader(package)), str(folder)], stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, env=env, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise AssertionError("%s: the reader did not answer within %d s" % (why, timeout))
    out, err = done.stdout.decode("utf-8", "replace"), done.stderr.decode("utf-8", "replace")
    assert done.returncode == 0, "%s: exit %d: %s" % (why, done.returncode, err[-600:])
    assert err == "", "%s: stderr: %s" % (why, err[-600:])
    assert "Traceback" not in out, "%s: a traceback in the answer" % why
    try:
        found = json.loads(out)
    except ValueError:
        raise AssertionError("%s: the answer is not JSON: %r" % (why, out[:300]))
    assert isinstance(found, dict) and found.get("version") == 1, "%s: not the reader's object: %r" % (why, out[:300])
    assert "incomplete" in found and "dirty_unseen" in found, "%s: the answer says what it could not read" % why
    return out, found


DEEP = "[" * 1500 + "]" * 1500
# Every package.json the review named, and more: nesting, numbers, encodings, a top level of the wrong type, each field of
# the wrong type. Text is written as UTF-8; bytes as they are.
HOSTILE_JSON = [
    ("nested arrays", DEEP),
    ("nested objects", '{"a":' * 1500 + "1" + "}" * 1500),
    ("nested under workspaces", '{"workspaces": %s}' % DEEP),
    ("nested under workspaces.packages", '{"workspaces": {"packages": %s}}' % DEEP),
    ("nested beside a test script", '{"scripts": {"test": "jest", "x": %s}}' % DEEP),
    ("nested under dependencies", '{"dependencies": {"express": %s}}' % DEEP),
    ("250 KB of digits as the name", '{"name": %s}' % ("9" * 250000)),
    ("250 KB of digits as a version", '{"version": 1%s, "scripts": {"test": "jest"}}' % ("0" * 250000)),
    ("a huge exponent", '{"n": 1e999999999, "m": -1e-999999999, "scripts": {"test": "jest"}}'),
    ("duplicate keys", '{"scripts": {"test": "jest"}, "scripts": "x", "workspaces": 1, "workspaces": ["a"]}'),
    ("NaN and Infinity", '{"n": NaN, "m": -Infinity, "o": Infinity, "scripts": {"test": "jest"}}'),
    ("UTF-16", '{"scripts": {"test": "jest"}}'.encode("utf-16")),
    ("UTF-16 without a BOM", '{"scripts": {"test": "jest"}}'.encode("utf-16-le")),
    ("invalid UTF-8", b'{"name": "\xff\xfe\xc3", "scripts": {"test": "\xed\xa0\x80"}}'),
    ("lone surrogates", '{"name": "\\ud800", "workspaces": ["\\ud800", "a\\udfff/*", "\\udc80x"],'
                        ' "dependencies": {"\\ud800": "1"}, "scripts": {"test": "jest"}}'),
    ("a NUL in a workspace", '{"workspaces": ["a\\u0000b", "pkgs/\\u0000*"]}'),
    ("a string", '"hello"'), ("a number", "42"), ("null", "null"), ("a list", '[{"scripts": {"test": "jest"}}]'),
    ("true", "true"), ("empty", ""), ("only a BOM", b"\xef\xbb\xbf"), ("truncated", '{"scripts": {"test": "je'),
    ("binary", bytes(range(256)) * 4),
    ("name as a list", '{"name": ["a"], "scripts": {"test": "jest"}}'),
    ("scripts as a string", '{"scripts": "jest"}'), ("scripts as a list", '{"scripts": ["jest"]}'),
    ("scripts.test as a number", '{"scripts": {"test": 1}}'), ("scripts.test as an object", '{"scripts": {"test": {"a": 1}}}'),
    ("workspaces as a number", '{"workspaces": 7}'), ("workspaces as a string", '{"workspaces": "server"}'),
    ("workspaces as true", '{"workspaces": true}'),
    ("packages as a number", '{"workspaces": {"packages": 7}}'), ("packages as a string", '{"workspaces": {"packages": "x"}}'),
    ("packages as an object", '{"workspaces": {"packages": {"a": 1}}}'),
    ("packages of every type", '{"workspaces": {"packages": [1, null, true, ["x"], {"y": 2}, 1.5]}}'),
    ("dependencies of the wrong types", '{"dependencies": ["express"], "devDependencies": "vite"}'),
    ("dependencies as a number", '{"dependencies": 5, "devDependencies": null}'),
]


# A workspace folder's package.json goes through the same parse as the root's; these kinds are tried there too.
IN_A_WORKSPACE_TOO = ["nested arrays", "nested objects", "nested under dependencies", "250 KB of digits as a version",
                      "UTF-16", "lone surrogates", "a string", "scripts as a string", "dependencies of the wrong types"]
STILL_READ = ["250 KB of digits as a version", "a huge exponent", "NaN and Infinity", "lone surrogates", "name as a list"]


def write_bytes(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data if isinstance(data, bytes) else data.encode("utf-8", "surrogatepass"))


def hostile_package_json_never_stops_the_reader(tmp):
    """Each package.json at the root (and some in a workspace folder, the other place one is parsed): exit 0, JSON, no
    traceback, nothing on stderr, and no part left unread (the parse itself gives its default)."""
    for i, (label, data) in enumerate(HOSTILE_JSON):
        for place in ("root", "workspace") if label in IN_A_WORKSPACE_TOO else ("root",):
            folder = Path(tmp) / ("pj-%d-%s" % (i, place))
            put(folder, {"server/index.js": "x\n", "index.js": "x\n"})
            if place == "root":
                write_bytes(folder / "package.json", data)
            else:
                put(folder, {"package.json": '{"workspaces": ["server"]}'})
                write_bytes(folder / "server/package.json", data)
            _, found = run_clean(folder, "%s (%s)" % (label, place))
            assert found["incomplete"] == [], "%s (%s): a part was left unread: %r" % (label, place, found["incomplete"])
            if label in STILL_READ:  # the rest of the file is read: its test script is found
                want = "npm test" if place == "root" else "npm --prefix server test"
                assert want in [t["command"] for t in found["tests"]], "%s (%s): %r" % (label, place, found["tests"])
    bom = Path(tmp) / "pj-bom"
    write_bytes(bom / "package.json", b"\xef\xbb\xbf" + b'{"scripts": {"test": "jest"}, "dependencies": {"express": "4"}}')
    put(bom, {"index.js": "x\n"})
    _, found = run_clean(bom, "a BOM")
    assert found["tests"] == [{"command": "npm test", "where": ".", "source": "script", "hidden": False}], "a BOM is read: %r" % found["tests"]
    assert found["modules"][0]["stack"] == "express", found["modules"]
    # the setup page imports the reader: the deepest file must not reach it as an exception either
    srv = types.SimpleNamespace(installer=str(Path(tmp) / "install.sh"))
    got = MODULE.detect_project(srv, Path(tmp) / "pj-0-root")
    assert got["repo"] == "new" and "incomplete" not in got, got


REDOS = "npm " + "--dir -a " * 40 + "x"  # 2^40 ways to split for a regex whose options overlap
HOSTILE_TEXT = [
    ("nesting", DEEP + "\n" + "{" * 3000 + "\n"),
    ("one 250 KB line of digits", "9" * 250000),
    ("a 300 KB file cut inside a character", "\u00e9" * 150000),
    ("NUL bytes", b"jobs:\x00\n  t:\x00\n    steps:\n      - run: npm\x00 test\n" * 50),
    ("invalid UTF-8", b"jobs:\n  t\xff:\n    steps:\n      - run: \xc3\x28 npm test\n"),
    ("UTF-16", "jobs:\n  t:\n    steps:\n      - run: npm test\n".encode("utf-16")),
    ("lone surrogates as text", "packages:\n  - '\\ud800'\njobs:\n  \\udfff:\n    script: \\ud800\n"),
    ("carriage returns only", "jobs:\r  t:\r    steps:\r      - run: npm test\r"),
    ("200 KB of spaces", " " * 200000 + "x"),
    ("indentation 5000 deep", "".join(" " * i + "- run: |\n" for i in range(0, 5000, 7))),
    ("ends after jobs", "jobs:\n"), ("ends after steps", "jobs:\n  t:\n    steps:\n"),
    ("ends after a block header", "jobs:\n  t:\n    steps:\n      - run: |\n"),
    ("ends after script", "unit:\n  script:\n"), ("ends after a list block", "unit:\n  script:\n    - |\n"),
    ("a step that is only a dash", "jobs:\n  t:\n    steps:\n      -\n      - \n      -run:\n"),
    ("packages with nothing", "packages:\n  -\n  - \n  - ''\n  - \"\n"),
    ("tabs", "jobs:\n\tt:\n\t\tsteps:\n\t\t\t- run: npm test\n"),
    ("a run line that backtracks", "jobs:\n  t:\n    steps:\n      - run: %s\nunit:\n  script:\n    - %s\n- %s\n" % (
        REDOS, REDOS, REDOS)),
    ("a long chain of parts", "jobs:\n  t:\n    steps:\n      - run: %s\n" % ("cd a && " * 20000)),
    ("unbalanced quotes", "jobs:\n  t:\n    steps:\n      - run: \"npm test\n      - run: 'x\n"),
    ("a test target and junk", "test:\n" + "\x00\xff" * 100),
]
# Every file the reader reads as text (built from the code: _ci, _workspaces, _manifest, _gitignored), at the root and in
# a workspace folder for the ones a folder has.
TEXT_FILES = [".github/workflows/ci.yml", ".github/workflows/b.yaml", ".gitlab-ci.yml", ".circleci/config.yml",
              "Jenkinsfile", "azure-pipelines.yml", "pnpm-workspace.yaml", ".gitignore", "pyproject.toml",
              "requirements.txt", "setup.cfg", "pom.xml", "build.gradle", "build.gradle.kts", "Makefile"]
FOLDER_FILES = ["pyproject.toml", "requirements.txt", "setup.cfg", "pom.xml", "build.gradle", "build.gradle.kts", "Makefile"]


def hostile_files_of_every_kind_never_stop_the_reader(tmp):
    """The same family for every other file the reader reads: each content in every file at once, and every file the
    reader only looks for (go.mod, Cargo.toml, manage.py, pytest.ini, tox.ini, tests/) as a folder or a FIFO."""
    for i, (label, data) in enumerate(HOSTILE_TEXT):
        folder = Path(tmp) / ("tx-%d" % i)
        put(folder, {"package.json": '{"workspaces": ["pkgs/*"]}', "pkgs/a/index.js": "x\n", "index.py": "x\n"})
        for rel in TEXT_FILES + ["pkgs/a/" + f for f in FOLDER_FILES]:
            write_bytes(folder / rel, data)
        started = time.monotonic()
        _, found = run_clean(folder, label)
        assert found["incomplete"] == [], "%s: a part was left unread: %r" % (label, found["incomplete"])
        assert time.monotonic() - started < 30, "%s: %.1f s" % (label, time.monotonic() - started)
    odd = Path(tmp) / "odd-kinds"
    put(odd, {"index.py": "x\n"})
    for rel in TEXT_FILES + ["package.json", "go.mod", "Cargo.toml", "manage.py", "pytest.ini", "tox.ini"]:
        (odd / rel).mkdir(parents=True)
    (odd / "tests").write_text("not a folder\n")
    _, found = run_clean(odd, "each file a folder")
    assert found["incomplete"] == [] and found["ci"] == [] and found["tests"] == [], found
    if hasattr(os, "mkfifo"):
        fifo = Path(tmp) / "fifos"
        put(fifo, {"index.py": "x\n", ".github/workflows/.keep": ""})
        for rel in TEXT_FILES + ["package.json"]:
            (fifo / rel).parent.mkdir(parents=True, exist_ok=True)
            os.mkfifo(str(fifo / rel))
        _, found = run_clean(fifo, "each file a FIFO (opening one would wait for ever)", timeout=30)
        assert found["incomplete"] == [], found["incomplete"]
    repo = project(tmp, "odd-config", {"a.py": "x\n"})
    append_config(repo, '[remote "origin"]\n\turl = %s/x\n' % ("a:" * 50000))
    git(repo, "config", "core.hooksPath", "~nobody-here-%d/\\x:y" % os.getpid())
    _, found = run_clean(repo, "a long remote and an odd hooks path")
    assert found["incomplete"] == [] and found["hooks"]["own"] == [], found


BREAKS = {"_ci": "def _ci(root):\n", "_repository": "def _repository(root):\n", "_read_all": "def _read_all(root):\n"}


def broken_package(tmp, name, function, how="raise"):
    """A copy of the reader and setup.py whose `function` raises (an exception whose text holds a secret) or, for
    how="dumps", returns what JSON cannot write."""
    package = Path(tmp) / ("pkg-" + name)
    (package / ".uak/bin/lib").mkdir(parents=True)
    for file in ("adopt_read.py", "setup.py", "config.sh"):
        shutil.copy(str(ROOT / ".uak/bin/lib" / file), str(package / ".uak/bin/lib" / file))
    path = package / ".uak/bin/lib/adopt_read.py"
    source = path.read_text(encoding="utf-8")
    anchor = BREAKS.get(function, function)
    assert anchor in source, "the reader has the part %s" % function
    line = "raise RecursionError('SECRET-%s')\n" % name if how == "raise" else "return {'version': 1, 'x': {1, 2}}\n"
    line = ("    " + line) if anchor.startswith("def ") else line
    path.write_text(source.replace(anchor, anchor + line, 1), encoding="utf-8")
    return package


def load_setup(package):
    spec = importlib.util.spec_from_file_location("adopt_setup_" + package.name.replace("-", "_"),
                                                  str(package / ".uak/bin/lib/setup.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def the_reading_says_what_it_could_not_read(tmp):
    """A part that fails anyway leaves its keys at their defaults and names itself in `incomplete` with a fixed word,
    never the error's text; the setup page then never says "new" for a project it could not read."""
    folder = project(tmp, "readable", {"package.json": '{"scripts": {"test": "jest"}}', "index.js": "x\n",
                                       ".github/workflows/ci.yml": CI_NODE})
    srv = types.SimpleNamespace(installer=str(Path(tmp) / "install.sh"))
    package = broken_package(tmp, "ci", "_ci")
    text, found = run_clean(folder, "the CI part fails", package=package)
    assert found["incomplete"] == ["ci"] and found["ci"] == [], (found["incomplete"], found["ci"])
    assert found["commits"] == 3 and found["tests"] == [{"command": "npm test", "where": ".", "source": "script", "hidden": False}], found
    assert "SECRET" not in text, "the error's text is never printed"
    got = load_setup(package).detect_project(srv, folder)
    assert (got["repo"], got["commits"], got["ci"], got.get("incomplete")) == ("existing", 3, "", ["ci"]), got
    package = broken_package(tmp, "repository", "_repository")
    text, found = run_clean(folder, "the repository part fails", package=package)
    assert found["incomplete"] == ["repository"] and found["commits"] == 0, found
    got = load_setup(package).detect_project(srv, folder)
    assert got["repo"] == "" and got.get("incomplete") == ["repository"], "a reading that failed is never 'new': %r" % got
    package = broken_package(tmp, "all", "_read_all")
    text, found = run_clean(folder, "the whole reading fails", package=package)
    keys = ["version", "commits", "dirty", "dirty_unseen", "modules", "tests", "ci", "hooks", "agent_files", "pr_template",
            "shared", "left_alone", "tools_missing", "remote", "git", "incomplete", "cut"]
    assert list(found) == keys and found["incomplete"] == ["reader"] and found["tests"] == [], found
    assert "SECRET" not in text
    got = load_setup(package).detect_project(srv, folder)
    assert got["repo"] == "" and got.get("incomplete") == ["reader"], got
    spec = importlib.util.spec_from_file_location("broken_reader_all", str(package / ".uak/bin/lib/adopt_read.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    answer = module.read(folder)  # the function a caller imports never raises either
    assert list(answer) == keys and answer["incomplete"] == ["reader"], answer
    package = broken_package(tmp, "dumps", "_read_all", how="dumps")
    text, found = run_clean(folder, "an answer JSON cannot write", package=package)
    assert found["incomplete"] == ["reader"] and list(found) == keys, found
    # a reader that cannot even be loaded: the setup page still answers, and says it could not read
    package = broken_package(tmp, "load", "import hashlib\n")
    got = load_setup(package).detect_project(srv, folder)
    assert got["repo"] == "" and got.get("incomplete") == ["reader"] and got["tests"] == "", got


AUDIT = r'''
import importlib.util, json, os, pathlib, sys  # pathlib first: it keeps its own reference to os.stat
touched = []
def note(kind, path):
    if isinstance(path, int) or path is None:
        return
    try:
        touched.append((kind, os.fsdecode(path)))
    except Exception:
        pass
def hook(event, args):
    if event in ("open", "os.listdir", "os.scandir") and args:
        note(event, args[0])
sys.addaudithook(hook)
def wrapped(name):
    real = getattr(os, name)
    def call(path, *rest, **named):
        note(name, path)
        return real(path, *rest, **named)
    return call
os.stat, os.lstat = wrapped("stat"), wrapped("lstat")
spec = importlib.util.spec_from_file_location("audited_reader", sys.argv[1])
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
found = module.read(os.path.abspath(sys.argv[2]))
sys.stdout.write(json.dumps({"found": found, "touched": touched}))
'''


def audited(tmp, folder, away, extra_env=None):
    """The reader in-process (as the setup page runs it) with every open, listing and stat recorded: (answer, the
    calls that reached `away` lexically or through a link). An lstat of a link itself is not "through" it."""
    script = Path(tmp) / "audit.py"
    script.write_text(AUDIT)
    done = subprocess.run([sys.executable, "-I", str(script), str(reader()), str(folder)], stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, timeout=60, env=dict(os.environ, **(extra_env or {})))
    assert done.returncode == 0, done.stderr.decode(errors="replace")[-800:]
    seen = json.loads(done.stdout.decode())
    marks = [os.path.normcase(os.path.abspath(str(a))) for a in away]
    marks += [os.path.normcase(os.path.realpath(str(a))) for a in away]
    bad = []
    for kind, path in seen["touched"]:
        path = os.path.abspath(path)
        real = os.path.join(os.path.realpath(os.path.dirname(path)), os.path.basename(path)) if kind == "lstat" \
            else os.path.realpath(path)
        for candidate in (os.path.normcase(path), os.path.normcase(real)):
            if any(candidate == m or candidate.startswith(m + os.sep) for m in marks):
                bad.append("%s %s" % (kind, path))
                break
    return seen["found"], json.dumps(seen["found"]), bad


SECRET_NAMES = ["id_ed25519", "known_hosts", "zz-private-name"]


def secret_folder(path):
    path = Path(path)
    path.mkdir(parents=True, exist_ok=True)
    for name in SECRET_NAMES:
        (path / name).write_text("#!/bin/sh\n")
    return path


def small_repo(tmp, name, files=None):
    folder = Path(tmp) / name
    folder.mkdir(parents=True)
    git(folder, "init", "-q", "-b", "main")
    put(folder, dict({"a.py": "x\n"}, **(files or {})))
    git(folder, "add", "-A")
    git(folder, "commit", "-q", "-m", "one")
    return folder


def links_work(tmp):
    try:
        os.symlink(str(tmp), str(Path(tmp) / "link-probe"), target_is_directory=True)
        return True
    except (OSError, NotImplementedError):
        return False


def hooks_outside_the_project_are_not_listed(tmp):
    """core.hooksPath outside ROOT (absolute, under ~, "../"), through a link inside ROOT, and a .git/hooks that is a
    link: no name from there reaches the answer, and nothing there is listed, opened or stat'ed."""
    away = secret_folder(Path(tmp) / "away" / "ssh")
    home = Path(tmp) / "home"
    secret_folder(home / "sshlike")
    env = {"HOME": str(home), "USERPROFILE": str(home)}
    cases = [("absolute", str(away)), ("home", "~/sshlike"), ("parent", "../away/ssh"), ("parent after a folder", "a/../../away/ssh")]
    for label, value in cases:
        folder = small_repo(tmp, "hk-" + label.replace(" ", "-"), {"a/x.py": "x\n"})
        git(folder, "config", "core.hooksPath", value)
        found, text, bad = audited(tmp, folder, [Path(tmp) / "away", home], env)
        assert found["hooks"] == {"manager": "", "hooks_path": "(outside the project)", "own": [], "folder": "outside"}, (label, found["hooks"])
        assert not any(n in text for n in SECRET_NAMES), "%s: a name from outside the project is printed" % label
        assert bad == [], "%s: the reader reached outside the project: %r" % (label, bad[:5])
    folder = small_repo(tmp, "hk-inside", {".githooks/pre-commit": "#!/bin/sh\n", "sub/x.py": "x\n"})
    git(folder, "config", "core.hooksPath", "sub/../.githooks")
    found, _, bad = audited(tmp, folder, [Path(tmp) / "away"])
    assert found["hooks"] == {"manager": "", "hooks_path": ".githooks", "own": ["pre-commit"], "folder": "inside"}, found["hooks"]
    if not links_work(tmp):
        return  # Windows without the privilege for links
    folder = small_repo(tmp, "hk-link-config")
    os.symlink(str(away), str(folder / "hooks-here"), target_is_directory=True)
    git(folder, "config", "core.hooksPath", "hooks-here")
    found, text, bad = audited(tmp, folder, [Path(tmp) / "away"])
    assert found["hooks"] == {"manager": "", "hooks_path": "hooks-here", "own": [], "folder": "link"}, found["hooks"]
    assert bad == [] and not any(n in text for n in SECRET_NAMES), bad
    os.mkdir(str(folder / "real"))
    git(folder, "config", "core.hooksPath", "hooks-here/../real")
    found, text, bad = audited(tmp, folder, [Path(tmp) / "away"])
    assert found["hooks"]["folder"] == "outside" and found["hooks"]["own"] == [] and bad == [], (found["hooks"], bad)
    folder = small_repo(tmp, "hk-link-git")
    shutil.rmtree(str(folder / ".git/hooks"))
    os.symlink(str(away), str(folder / ".git/hooks"), target_is_directory=True)
    found, text, bad = audited(tmp, folder, [Path(tmp) / "away"])
    assert found["hooks"] == {"manager": "", "hooks_path": None, "own": [], "folder": "link"}, found["hooks"]
    assert bad == [] and not any(n in text for n in SECRET_NAMES), bad
    folder = small_repo(tmp, "hk-link-hook")
    os.symlink(str(away / "known_hosts"), str(folder / ".git/hooks/pre-push"))
    found, _, bad = audited(tmp, folder, [Path(tmp) / "away"])
    assert found["hooks"]["own"] == ["pre-push"] and bad == [], "a hook that is a link is named, never followed: %r" % bad


def nothing_outside_the_project_is_listed_or_opened(tmp):
    """A `.git` FILE pointing to a repository outside ROOT, workspace patterns that leave ROOT (package.json and
    pnpm-workspace.yaml), .gitignore lines that do, and a .github or docs folder that is a link."""
    away = Path(tmp) / "away"
    other = small_repo(tmp, "away/other", {"b.py": "y\n"})
    secret_folder(other / ".git/hooks")
    secret_folder(away / "pkgs/zz-private-name")
    put(away, {"pkgs/zz-private-name/package.json": '{"scripts": {"test": "jest"}}', "pkgs/zz-private-name/i.js": "x\n"})
    folder = Path(tmp) / "pointer"
    folder.mkdir()
    (folder / ".git").write_text("gitdir: %s\n" % (other / ".git").as_posix())
    put(folder, {"a.py": "x\n", "b.py": "y\n"})
    found, text, bad = audited(tmp, folder, [away])
    # round 4: history, index and configuration of a git dir outside ROOT are not read at all (they were counted)
    assert found["commits"] == 0 and found["hooks"]["own"] == [] and found["hooks"]["folder"] == "outside", found
    assert found.get("git") == {"layout": "gitfile-outside"} and found["remote"] is None, found
    assert found["incomplete"] == ["repository", "hooks", "remote"], found["incomplete"]
    assert bad == [] and not any(n in text for n in SECRET_NAMES), "the git dir outside ROOT was read: %r" % bad[:5]
    (folder / "b.py").write_text("z\n")
    _, found = run_clean(folder, "an index outside ROOT")
    assert (found["dirty"], found["dirty_unseen"]) == (False, ["index"]), "an index outside ROOT is never compared: %r" % found
    absolute = (away / "pkgs").as_posix()
    patterns = ["../*", "../away/pkgs/*", "../away/pkgs/zz-private-name", absolute + "/*", absolute + "/zz-private-name",
                "pkgs/../../away/pkgs/*", "./../away/pkgs/*", "~/*", "\\\\server\\share\\*", "C:/*", "C:\\\\*", "..\\\\away\\\\*"]
    ws = Path(tmp) / "ws"
    mirror = "/" + absolute.lstrip("/").split(":", 1)[-1].lstrip("/")  # the absolute path, inside ws once its "/" goes
    put(ws, {"package.json": json.dumps({"workspaces": patterns + [mirror + "/*"]}), "pkgs/x/index.js": "x\n",
             "pnpm-workspace.yaml": "packages:\n" + "".join("  - '%s'\n" % p for p in patterns),
             ".gitignore": "../away\n../away/pkgs/zz-private-name\nC:\n",  # "/x" is anchored at ROOT: inside
             mirror.lstrip("/") + "/zz-mirror/index.js": "x\n"})
    found, text, bad = audited(tmp, ws, [away])
    assert not any("zz-mirror" in m["path"] for m in found["modules"]), "an absolute pattern is not a folder of ROOT: %r" % found["modules"]
    assert "pkgs/" in [m["path"] for m in found["modules"]] and found["left_alone"] == [], found
    assert bad == [] and "zz-private-name" not in text, "a workspace pattern left the project: %r" % bad[:5]
    if not links_work(tmp):
        return
    linked = Path(tmp) / "linked-folders"
    put(linked, {"a.py": "x\n"})
    put(away, {"gh/pull_request_template.md": "t\n", "gh/workflows/ci.yml": "jobs:\n  t:\n    steps:\n      - run: npm test\n",
               "docs/pull_request_template.md": "t\n"})
    os.symlink(str(away / "gh"), str(linked / ".github"), target_is_directory=True)
    os.symlink(str(away / "docs"), str(linked / "docs"), target_is_directory=True)
    found, text, bad = audited(tmp, linked, [away])
    assert found["pr_template"] is None and found["ci"] == [] and bad == [], (found["pr_template"], bad[:5])


def dirty_sees_a_change_with_size_and_time_restored(tmp):
    """Round 3: bytes changed, size and modification time put back (touch -r): Git sees the change time (ctime) and
    reads the file; so does the reader. And `dirty_unseen` says what was not looked at."""
    folder = project(tmp, "ctime", {"a.py": "one\n", "b.py": "b\n"})
    past = 1000000000
    if os.name != "nt":  # Git for Windows keeps the creation time as ctime: a write does not move it
        os.utime(str(folder / "a.py"), (past, past))
        git(folder, "update-index", "--refresh")
        time.sleep(1.2)  # the change time moves to another second (Git built without nanoseconds compares seconds)
        (folder / "a.py").write_text("two\n")
        os.utime(str(folder / "a.py"), (past, past))
        assert git_says_dirty(folder) is True, "the fixture: git status sees the change"
        _, found = run_clean(folder, "ctime")
        assert found["dirty"] is True, "size and time restored, the bytes changed: %r" % found["dirty"]
        assert found["dirty_unseen"] == [], found["dirty_unseen"]
        git(folder, "checkout", "--", "a.py")
    _, found = run_clean(folder, "back")
    assert (found["dirty"], found["dirty_unseen"]) == (False, []), found
    git(folder, "update-index", "--skip-worktree", "b.py")
    _, found = run_clean(folder, "flagged")
    assert found["dirty_unseen"] == ["flagged"], found["dirty_unseen"]
    git(folder, "update-index", "--no-skip-worktree", "b.py")
    git(folder, "config", "remote.origin.promisor", "true")
    _, found = run_clean(folder, "partial clone")
    assert found["dirty_unseen"] == ["head"], found["dirty_unseen"]
    git(folder, "config", "--unset", "remote.origin.promisor")
    big = project(tmp, "big-unseen", {"a.py": "x\n"})
    (big / "big.bin").write_bytes(b"\0" * (16 * 1024 * 1024 + 1))
    git(big, "add", "big.bin")
    git(big, "commit", "-q", "-m", "big")
    os.utime(str(big / "big.bin"), (past, past))
    _, found = run_clean(big, "large")
    assert (found["dirty"], found["dirty_unseen"]) == (True, ["large-files"]), found
    sub = small_repo(tmp, "with-sub")
    inner = small_repo(tmp, "with-sub/inner")
    git(sub, "add", "inner")
    git(sub, "commit", "-q", "-m", "sub")
    (inner / "a.py").write_text("changed inside\n")
    _, found = run_clean(sub, "submodule")
    assert (found["dirty"], found["dirty_unseen"]) == (False, ["submodules"]), found
    broken = small_repo(tmp, "bad-index")
    (broken / ".git/index").write_bytes(b"DIRC" + b"\xff" * 40)
    assert plain_git(broken, "ls-files").returncode != 0, "the fixture: Git cannot read this index"
    _, found = run_clean(broken, "an index Git cannot read")
    assert (found["dirty"], found["dirty_unseen"]) == (False, ["index"]), found


FAULTS = r"""
import importlib.util, json, os, re, subprocess, sys
spec = importlib.util.spec_from_file_location("faulty_reader", sys.argv[1])
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
fault = sys.argv[3]
def boom(*args, **named):
    raise RecursionError("SECRET-fault")
def proxy(real, **swap):
    class Proxy:
        def __getattr__(self, name):
            return swap[name] if name in swap else getattr(real, name)
    return Proxy()
def lstat_failing(last):
    return lambda path, *a, **k: boom() if os.path.basename(os.fsdecode(path)) == last else os.lstat(path, *a, **k)
if fault in ("_github", "_gitlab", "_loose", "_value"):
    setattr(module, fault, boom)
elif fault == "gitignore":
    real_read = module._read
    module._read = lambda root, rel: boom() if rel == ".gitignore" else real_read(root, rel)
elif fault == "open":
    module.open = boom
elif fault == "int":
    module.int = boom
elif fault == "listdir":
    module.os = proxy(os, listdir=boom)
elif fault == "lstat":
    module.os = proxy(os, lstat=boom)
elif fault.endswith("-lstat"):
    module.os = proxy(os, lstat=lstat_failing(fault[:-6]))
elif fault == "makefile":
    module.re = proxy(re, search=lambda p, *a, **k: boom() if p == "(?m)^test:" else re.search(p, *a, **k))
elif fault == "git":
    module.subprocess = proxy(subprocess, run=boom)
else:
    raise SystemExit("unknown fault")
sys.stdout.write(json.dumps(module.read(os.path.abspath(sys.argv[2]))))
"""


def a_parse_that_fails_anyway_gives_its_default(tmp):
    """The guards no file content can reach today (a callee that raises: a parser, open, lstat, listdir, int, Git
    itself) are reached by making that callee raise: the part is still read, with the default of what failed."""
    folder = project(tmp, "faulty", {"package.json": '{"scripts": {"test": "jest"}}', "a.py": "x\n", "lib/x.py": "x\n",
                                     "pnpm-workspace.yaml": "packages:\n  - 'lib'\n", ".gitignore": "coverage/\n",
                                     "coverage/c.txt": "c\n", "Makefile": "test:\n\ttrue\n", ".gitlab-ci.yml": CI_PY,
                                     ".github/workflows/ci.yml": CI_NODE, "Jenkinsfile": "sh 'make test'\n"})
    os.utime(str(folder / "a.py"), (1000000000, 1000000000))  # stale: its bytes are hashed
    script = Path(tmp) / "faults.py"
    script.write_text(FAULTS)
    checks = {
        "_github": lambda f: [c["jobs"] for c in f["ci"] if c["kind"] == "github"] == [[]],
        "_gitlab": lambda f: [c["jobs"] for c in f["ci"] if c["kind"] == "gitlab"] == [[]],
        "_loose": lambda f: "jenkins" in [c["kind"] for c in f["ci"]] and "make test" not in [t["command"] for t in f["tests"]],
        "_value": lambda f: True, "makefile": lambda f: True, "lstat": lambda f: True, "index-lstat": lambda f: True,
        "gitignore": lambda f: "coverage/" not in f["left_alone"],
        "open": lambda f: f["dirty"] is True and f["ci"][0]["jobs"] == [] and "npm test" not in [t["command"] for t in f["tests"]],
        "int": lambda f: (f["commits"], f["dirty"], f["dirty_unseen"]) == (0, False, ["index"]),
        "listdir": lambda f: "github" not in [c["kind"] for c in f["ci"]],
        "pre-commit-lstat": lambda f: f["hooks"]["own"] == [],
        "a.py-lstat": lambda f: f["dirty"] is True, "lib-lstat": lambda f: f["dirty"] is True,
        "git": lambda f: (f["commits"], f["remote"], f["hooks"]["folder"]) == (0, None, None),
    }
    for fault, check in checks.items():
        done = subprocess.run([sys.executable, "-I", str(script), str(reader()), str(folder), fault], stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, timeout=60)
        assert done.returncode == 0, "%s: the reading raised: %s" % (fault, done.stderr.decode(errors="replace")[-600:])
        found = json.loads(done.stdout.decode())
        assert found["incomplete"] == [], "%s: the part was left unread instead of taking the default: %r" % (fault, found["incomplete"])
        assert check(found), "%s: %s" % (fault, json.dumps(found)[:1500])
        assert b"SECRET" not in done.stdout


# ---- round 4: secrets, content from outside ROOT, the read cap, bounded hashing ---------------------------------------

def canaries():
    """Two tokens built at run time (no key is ever written in this file): one in the shape of the kit's GitHub rule,
    which the scrub finds anywhere, and one with no shape at all, which it hides only where a value is known to sit."""
    return "gh" + "p_" + "Zx81Qm" * 6, "cAn" + "ArYq7Lm2Vw"


def load_reader(package=None, name="adopt_read_in_process"):
    spec = importlib.util.spec_from_file_location(name, str(reader(package)))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def canary_fixtures(s, u):
    """(label, files, what to do in Git or None, texts the answer must hold): every file the reader opens and every
    place of the answer a project's text can reach, each with a canary in it."""
    def workflow(*lines):
        return {".github/workflows/ci.yml": "jobs:\n  t:\n    steps:\n" + "".join("      - run: %s\n" % l for l in lines)}

    def remote(url):
        return lambda folder: git(folder, "remote", "add", "origin", url)

    def history(folder):
        git(folder, "checkout", "-q", "-b", s)
        git(folder, "commit", "-q", "--allow-empty", "-m", "subject " + s)
        git(folder, "tag", "t-" + s)

    def own_hook(folder):
        (folder / ".git/hooks" / s).write_text("#!/bin/sh\n")

    def hooks_path(folder):
        put(folder, {"hooks-%s/pre-push" % s: "#!/bin/sh\n"})
        git(folder, "config", "core.hooksPath", "hooks-" + s)

    def config_values(folder):
        append_config(folder, "[http]\n\textraheader = AUTHORIZATION: bearer %s\n[credential]\n\thelper = store %s\n"
                              "[remote \"origin\"]\n\turl = https://github.com/acme/x.git\n\tpushurl = https://%s:%s@github.com/acme/x.git\n"
                      % (u, s, u, u))
        (folder / ".git/description").write_text(s + "\n")

    def outside_hooks(folder):
        git(folder, "config", "core.hooksPath", "/home/%s/%s" % (u, s))
    return [
        ("an environment value with a password in a URL", workflow("DATABASE_URL=postgres://user:%s@db/x npm test" % u), None,
         ['"DATABASE_URL=UAK_HIDDEN npm test"']),
        ("an environment value", workflow("API_KEY=%s pytest -q" % u), None, ['"API_KEY=UAK_HIDDEN pytest -q"']),
        ("an environment value with a plain name", workflow("CONN=%s go test ./..." % u), None, ['"CONN=UAK_HIDDEN go test ./..."']),
        ("env before a command (no test command: run lines are not printed)", workflow("env TOKEN=%s go test ./..." % u), None,
         ['"lines": 1']),
        ("a bearer header", workflow('go test ./x -args -H "Authorization: Bearer %s"' % u), None, ['"go test ./x -args -H UAK_HIDDEN"']),
        ("user options", workflow("go test ./a --user deploy:%s" % u, "go test ./b -u deploy:%s" % u),
         None, ['"go test ./a --user UAK_HIDDEN"', '"go test ./b -u UAK_HIDDEN"']),
        ("token and password options", workflow("go test ./d --token %s --password=%s --api-key %s" % (u, u, u)), None,
         ['"go test ./d --token UAK_HIDDEN --password=UAK_HIDDEN --api-key UAK_HIDDEN"']),
        ("a password glued to -p", workflow("go test ./m -p%s -h db" % u), None, ['"go test ./m UAK_HIDDEN -h db"']),
        ("a block of lines", {".github/workflows/ci.yml": "jobs:\n  t:\n    steps:\n      - run: |\n          export SECRET=%s\n"
                                                          "          echo %s\n" % (u, s)}, None, ['"lines": 2']),
        ("URLs with credentials", workflow("go test ./g https://%s:%s@github.com/a/b.git https://%s@github.com/a/c.git"
                                           % (u, u, s)), None, ['"go test ./g UAK_HIDDEN UAK_HIDDEN"']),
        ("a bearer word", workflow("go test ./e Bearer %s" % u), None, ['"go test ./e Bearer UAK_HIDDEN"']),
        ("a basic word", workflow("go test ./e Basic %s" % u), None, ['"go test ./e Basic UAK_HIDDEN"']),
        ("a named value in a quoted argument", workflow("go test ./c -d 'api_key=%s'" % u), None,
         ['"go test ./c -d \'api_key=UAK_HIDDEN\'"']),
        ("a working directory", {".github/workflows/ci.yml": "jobs:\n  t:\n    steps:\n      - working-directory: %s\n"
                                                             "        run: npm test\n" % s,
                                 s + "/package.json": '{"scripts": {"test": "jest"}}', s + "/i.js": "x\n"}, None,
         ['"cd UAK_HIDDEN && npm test"']),
        ("a job id and name", {".github/workflows/ci.yml": "jobs:\n  %s:\n    name: deploy %s\n    steps:\n      - run: make\n"
                                                           % (s, s)}, None, ['"id": "UAK_HIDDEN"']),
        ("a workflow's file name", {".github/workflows/%s.yml" % s: "jobs:\n  t:\n    steps:\n      - run: make\n"}, None,
         ['".github/workflows/UAK_HIDDEN"']),
        ("GitLab lines", {".gitlab-ci.yml": "unit:\n  script:\n    - API_KEY=%s pytest\n    - pytest --header \"PRIVATE-TOKEN: %s\"\n"
                          % (u, u)}, None, ['"API_KEY=UAK_HIDDEN pytest"', '"pytest --header UAK_HIDDEN"']),
        ("a GitLab script on one line", {".gitlab-ci.yml": "unit:\n  script: TOKEN=%s make test\n" % u}, None,
         ['"TOKEN=UAK_HIDDEN make test"']),
        ("CircleCI", {".circleci/config.yml": "jobs:\n  t:\n    steps:\n      - run: TOKEN=%s npm test\n" % u}, None,
         ['"TOKEN=UAK_HIDDEN npm test"']),
        ("Jenkins", {"Jenkinsfile": "pipeline {\nsh 'SECRET=%s make test'\n}\n" % u}, None, ['"SECRET=UAK_HIDDEN make test"']),
        ("Azure", {"azure-pipelines.yml": "steps:\n- script: PASSWORD=%s go test ./...\n" % u}, None,
         ['"PASSWORD=UAK_HIDDEN go test ./..."']),
        ("package scripts", {"package.json": json.dumps({"scripts": {"test": "TOKEN=%s jest %s" % (u, s)}, "dependencies": {s: "1"}}),
                             "i.js": "x\n"}, None, ['"npm test"']),
        ("a workspace's scripts", {"package.json": '{"workspaces": ["pkgs/*"]}', "pkgs/a/i.js": "x\n",
                                   "pkgs/a/package.json": json.dumps({"scripts": {"test": "API_KEY=%s vitest %s" % (u, s)}})},
         None, ['"npm --prefix pkgs/a test"']),
        ("a Makefile recipe", {"Makefile": "test:\n\tTOKEN=%s pytest %s\n" % (u, s), "a.py": "x\n"}, None, ['"make test"']),
        ("pyproject", {"pyproject.toml": "[tool.pytest.ini_options]\naddopts = \"--token %s %s\"\n" % (u, s), "a.py": "x\n"}, None,
         ['"pytest"']),
        ("tox, nox and the rest", {"tox.ini": "[testenv]\ncommands = pytest --token %s %s\n" % (u, s), "noxfile.py": "K = '%s'\n" % s,
                                   "setup.cfg": "[tool:pytest]\naddopts = %s\n" % u, "requirements.txt": "pytest\n# %s\n" % s,
                                   "pytest.ini": "[pytest]\naddopts = %s %s\n" % (u, s), "a.py": "x\n"}, None, ['"pytest"']),
        ("manifests", {"go.mod": "module example.com/%s\n" % s, "Cargo.toml": "[package]\nname = \"%s\"\n" % s,
                       "pom.xml": "<project>%s</project>" % s, "build.gradle": "// %s\n" % s, "main.go": "package main\n"}, None,
         ['"go test ./..."']),
        ("file and folder names", {"migrations/%s.sql" % s: "x\n", "%s/app.py" % s: "x\n", ".gitignore": "%s-build/\n" % s,
                                   "%s-build/x.txt" % s: "x\n", "pnpm-workspace.yaml": "packages:\n  - '%s'\n" % s,
                                   "%s/pytest.ini" % s: "[pytest]\n"}, None,
         ['"migrations/UAK_HIDDEN"', '"UAK_HIDDEN/"', '"modules": 1']),
        ("agent files and a template", {"AGENTS.md": s, "CLAUDE.md": u, ".github/pull_request_template.md": s + u, "a.py": "x\n"},
         None, ['"AGENTS.md"']),
        ("a remote with credentials", {"a.py": "x\n"}, remote("https://%s@github.com/acme/shop.git" % u), ['"slug": "acme/shop"']),
        ("a remote's name", {"a.py": "x\n"}, remote("git@github.com:acme/%s.git" % s), ['"slug": "UAK_HIDDEN"', '"remote"\n']),
        ("a branch, a tag and a subject", {"a.py": "x\n"}, history, ['"commits": 4']),
        ("a hook's name", {"a.py": "x\n"}, own_hook, ['"UAK_HIDDEN"']),
        ("a hooks folder", {"a.py": "x\n"}, hooks_path, ['"hooks_path": "UAK_HIDDEN"']),
        ("values of the configuration", {"a.py": "x\n"}, config_values, ['"slug": "acme/x"']),
        ("a hooks folder outside", {"a.py": "x\n"}, outside_hooks, ['"(outside the project)"']),
    ]


def a_secret_never_reaches_the_answer(tmp):
    """Round 4: a canary in every file the reader opens and every place of the answer (run lines, environment values,
    options, URLs, scripts, recipes, tool sections, remote URLs, branch, tag and commit names, file, folder, job and
    hook names, configuration values): neither canary is ever printed, and where the scrub acts it says UAK_HIDDEN."""
    s, u = canaries()
    for i, (label, files, steps, wanted) in enumerate(canary_fixtures(s, u)):
        if steps is None:
            folder = Path(tmp) / ("canary-%d" % i)
            put(folder, files)
        else:
            folder = project(tmp, "canary-%d" % i, files, hook=())
            steps(folder)
        text, found = run_clean(folder, label)
        for test in found["tests"]:
            assert test.get("hidden") is ("UAK_HIDDEN" in test["command"]), "%s: `hidden` says what was hidden: %r" % (label, test)
        for needle in (s, u, s[4:16], u[3:]):
            assert needle not in text, "%s: a canary is printed:\n%s" % (label, text[:3000])
        lines = text.replace("\r\n", "\n")  # Windows prints its line ends
        for want in wanted:
            assert want in lines, "%s: %r is not in the answer:\n%s" % (label, want, text[:3000])
    assert i + 1 >= 30, "30 fixtures at least: %d" % (i + 1)


def a_command_keeps_what_it_needs_to_run(tmp):
    """A test command keeps its program, arguments and the names of its environment; a value is kept only when it is
    a fixed word (CI=1, NODE_ENV=test) or the name of another variable ($TOKEN), else it is UAK_HIDDEN and `hidden`
    says so (a CI expression `${{ ... }}` means nothing to a shell: hidden too). Run lines are never printed: a job
    gives its id, its name, the test commands found in it and how many lines it runs."""
    folder = Path(tmp) / "keeps"
    long_line = "echo " + "word " * 80
    put(folder, {"go.mod": "module x\n", "main.go": "package main\n", ".github/workflows/ci.yml": (
        "jobs:\n  t:\n    steps:\n      - run: CI=1 NODE_ENV=test npm test\n"
        "      - run: TOKEN=$TOKEN DB=${{ secrets.DB }} pytest api\n"
        "      - run: DATABASE_URL=\"postgres://u:p4ss@h/db\" go test ./...\n"
        "      - run: %s\n" % long_line)})
    text, found = run_clean(folder, "commands")
    assert found["tests"] == [
        {"command": "CI=1 NODE_ENV=test npm test", "where": ".", "source": "ci", "hidden": False},
        {"command": "TOKEN=$TOKEN DB=UAK_HIDDEN pytest api", "where": ".", "source": "ci", "hidden": True},
        {"command": "DATABASE_URL=UAK_HIDDEN go test ./...", "where": ".", "source": "ci", "hidden": True}], found["tests"]
    job = found["ci"][0]["jobs"][0]
    assert job == {"id": "t", "name": "t", "tests": ["CI=1 NODE_ENV=test npm test", "TOKEN=$TOKEN DB=UAK_HIDDEN pytest api",
                                                     "DATABASE_URL=UAK_HIDDEN go test ./..."], "lines": 4}, job
    assert "word word" not in text and '"run"' not in text, "no run line is printed"
    assert [m["test"] for m in found["modules"]] == ["CI=1 NODE_ENV=test npm test"], found["modules"]


def secret_shapes():
    """One string of each kind the kit's secret-scan RULES name, built from pieces."""
    return {"SEC_PRIVATE_KEY": "-----BEGIN " + "RSA PRIVATE" + " KEY-----", "SEC_CLOUD_ACCESS": "AK" + "IA" + "QWERTYUI12345678",
            "SEC_GITHUB": "github" + "_pat_" + "b2" * 15, "SEC_ANTHROPIC": "sk-" + "ant-" + "c3" * 10,
            "SEC_OPENAI": "sk-" + "proj-" + "d4" * 10, "SEC_OPENAI_RUNS": "sk-" + "alpha-" + "d4f6" * 5,
            "SEC_STRIPE": "sk" + "_live_" + "e5" * 10, "SEC_SLACK": "xo" + "xb-" + "1234567890" + "-abcdef",
            "SEC_CLOUD_SECRET": "aws_secret_access_key=" + "f7" * 20}


def the_kits_own_secret_rules_are_read(tmp):
    """The scrub reads the RULES of the kit's secret-scan next to it (never a copy of its own): every rule is loaded, a
    string of each kind is hidden in a run line, and a rule added to that file in a package is honoured."""
    scan = (ROOT / ".uak/bin/secret-scan").read_text(encoding="utf-8", errors="replace")
    names = re.findall(r"(?m)^(?:RULES=')?(SEC_[A-Z_]+)\|-i?E\|", scan)
    module = load_reader()
    assert hasattr(module, "_secret_rules"), "the reader reads the kit's rules"
    assert [n for n, _ in module._secret_rules()] == names and len(names) >= 9, (names, module._secret_rules())
    shapes = secret_shapes()
    assert sorted(shapes) == sorted(names), "a string for every rule: %r" % names
    folder = Path(tmp) / "shapes"
    put(folder, {"main.go": "package main\n", ".github/workflows/ci.yml": "jobs:\n  t:\n    steps:\n" + "".join(
        "      - run: go test ./s%d '%s'\n" % (i, v) for i, v in enumerate(shapes.values())) +
        "      - run: go test ./z zqzq123456\n"})
    text, found = run_clean(folder, "shapes")
    for name, value in shapes.items():
        assert value not in text and value[-12:] not in text, "%s is printed: %s" % (name, text)
    commands = [t["command"] for t in found["tests"]]
    assert len(commands) == len(shapes) + 1 and all("UAK_HIDDEN" in c for c in commands[:-1]), commands
    assert "zqzq123456" in text, "no rule of the kit has that shape"
    package = Path(tmp) / "pkg-rules"
    (package / ".uak/bin/lib").mkdir(parents=True)
    for file in ("adopt_read.py", "config.sh"):
        shutil.copy(str(ROOT / ".uak/bin/lib" / file), str(package / ".uak/bin/lib" / file))
    (package / ".uak/bin/secret-scan").write_text(scan.replace("RULES='", "RULES='SEC_ZZ_TEST|-E|zqzq[0-9]{6}\n", 1),
                                                  encoding="utf-8")
    text, _ = run_clean(folder, "a rule added", package=package)
    assert "zqzq123456" not in text and "UAK_HIDDEN" in text, "the package's own rules are the ones read"
    # Git on Windows may check secret-scan out with CRLF line ends (CI run 49995554522): every rule still holds
    with open(str(package / ".uak/bin/secret-scan"), "w", encoding="utf-8", newline="\r\n") as handle:
        handle.write(scan)
    text, _ = run_clean(folder, "CRLF", package=package)
    for name, value in shapes.items():
        assert value not in text and value[-12:] not in text, "%s is printed from a CRLF copy: %s" % (name, text)


GIT_CALLS = r"""
import importlib.util, json, os, subprocess, sys
spec = importlib.util.spec_from_file_location("calls_reader", sys.argv[1])
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
calls = []
real = subprocess.run
def run(argv, *a, **k):
    env = k.get("env") or {}
    calls.append({"argv": [str(x) for x in argv], "env": {n: env.get(n) for n in
                  ("GIT_CONFIG_GLOBAL", "GIT_CONFIG_SYSTEM", "GIT_CONFIG_NOSYSTEM", "HOME")}})
    return real(argv, *a, **k)
class Proxy:
    def __getattr__(self, name):
        return run if name == "run" else getattr(subprocess, name)
module.subprocess = Proxy()
found = module.read(os.path.abspath(sys.argv[2]))
sys.stdout.write(json.dumps({"found": found, "calls": calls}))
"""


def git_calls(tmp, folder, extra_env=None):
    script = Path(tmp) / "git-calls.py"
    script.write_text(GIT_CALLS)
    done = subprocess.run([sys.executable, "-I", str(script), str(reader()), str(folder)], stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, timeout=60, env=dict(os.environ, **(extra_env or {})))
    assert done.returncode == 0, done.stderr.decode(errors="replace")[-800:]
    seen = json.loads(done.stdout.decode())
    return seen["found"], seen["calls"]


def history_and_configuration_from_outside_are_not_read(tmp):
    """Round 4: a git dir outside ROOT (a `.git` file: a linked worktree, a submodule, any other), a commondir, a
    core.worktree, an alternates file or an include that leads out, a link in the git dir: Git is not asked for history,
    index or configuration there (the layout is said, the parts are `incomplete`), and nothing there is touched. The
    configuration is read with includes off, the user's and the system's never colour the answer."""
    s, _ = canaries()
    away = Path(tmp) / "away"
    other = small_repo(tmp, "away/other", {"b.py": "y\n", "c.py": "z\n"})
    git(other, "remote", "add", "origin", "https://github.com/acme/%s.git" % s)
    secret_folder(away / "inner")
    unread = ["repository", "hooks", "remote"]

    def check(folder, layout, label, folder_word="outside"):
        found, text, bad = audited(tmp, folder, [away])
        assert found.get("git") == {"layout": layout}, (label, found.get("git"))
        assert (found["commits"], found["remote"], found["dirty"], found["dirty_unseen"]) == (0, None, False, ["index"]), (label, found)
        assert found["incomplete"] == unread and found["hooks"]["folder"] == folder_word, (label, found["incomplete"], found["hooks"])
        assert s not in text and s[4:16] not in text and not any(n in text for n in SECRET_NAMES), (label, text[:2000])
        assert bad == [], "%s: the reader reached outside the project: %r" % (label, bad[:5])
        return found
    # a linked worktree of a repository outside
    git(other, "worktree", "add", "-q", str(Path(tmp) / "linked-wt"))
    check(Path(tmp) / "linked-wt", "worktree", "a linked worktree")
    # a submodule's work tree (its git dir lives in the parent's .git/modules)
    sub = Path(tmp) / "sub-like"
    put(sub, {"a.py": "x\n", ".git": "gitdir: ../away/other/.git/modules/sub\n"})
    check(sub, "submodule", "a submodule")
    # an include that leads out: absolute, under ~, conditional, nested in an include inside
    home = Path(tmp) / "home"
    home.mkdir()
    for where in (away / "x.config", home / "x.config"):
        where.write_text('[remote "origin"]\n\turl = https://github.com/acme/%s.git\n' % s)
    for label, text in (("absolute", "[include]\n\tpath = %s\n" % config_string((away / "x.config").as_posix())),
                        ("home", "[include]\n\tpath = ~/x.config\n"),
                        ("conditional", "[includeIf \"onbranch:main\"]\n\tpath = %s\n" % config_string((away / "x.config").as_posix())),
                        ("relative", "[include]\n\tpath = ../../away/x.config\n"),
                        ("prefix", "[include]\n\tpath = %(prefix)/etc/x.config\n"),
                        ("nested", "[include]\n\tpath = inside.config\n")):
        folder = small_repo(tmp, "inc-" + label)
        append_config(folder, text)
        (folder / ".git/inside.config").write_text("[include]\n\tpath = %s\n" % config_string((away / "x.config").as_posix()))
        if label == "absolute":
            seen = plain_git(folder, "remote", "get-url", "origin", env=dict(os.environ, HOME=str(home)))
            assert s in seen.stdout.decode(), "the fixture: plain Git takes the remote from outside"
        found, text_, bad = audited(tmp, folder, [away, home], {"HOME": str(home), "USERPROFILE": str(home)})
        assert found.get("git") == {"layout": "includes"} and found["remote"] is None and found["commits"] == 0, (label, found)
        assert found["incomplete"] == unread and s not in text_ and bad == [], (label, found["incomplete"], bad[:5])
    if hasattr(os, "mkfifo"):  # listing the configuration opens no include, even started from inside the project
        os.mkfifo(str(away / "fifo"))
        folder = small_repo(tmp, "inc-fifo")
        append_config(folder, "[include]\n\tpath = %s\n" % config_string((away / "fifo").as_posix()))
        started = time.monotonic()
        _, found = run(folder, cwd=str(folder))
        assert found.get("git") == {"layout": "includes"} and time.monotonic() - started < 20, (found.get("git"), found["incomplete"])
    # an include inside ROOT is allowed, and still not read for the answer (includes are off)
    folder = small_repo(tmp, "inc-inside")
    (folder / ".git/inside.config").write_text('[remote "origin"]\n\turl = https://github.com/acme/%s.git\n' % s)
    append_config(folder, "[include]\n\tpath = inside.config\n")
    found, text, bad = audited(tmp, folder, [away])
    assert found.get("git") == {"layout": "folder"} and found["commits"] == 1 and found["remote"] is None, found
    assert found["incomplete"] == [] and s not in text, found
    # a commondir, a core.worktree and an alternates file that lead out
    folder = small_repo(tmp, "common")
    (folder / ".git/commondir").write_text(str(other / ".git") + "\n")
    check(folder, "common-outside", "commondir")
    folder = small_repo(tmp, "core-worktree", {"a.py": "x\n"})
    git(folder, "config", "core.worktree", str(away / "inner"))
    check(folder, "core-worktree", "core.worktree")
    folder = small_repo(tmp, "alternates")
    (folder / ".git/objects/info").mkdir(parents=True, exist_ok=True)
    (folder / ".git/objects/info/alternates").write_text(str(other / ".git/objects") + "\n")
    check(folder, "alternates", "alternates")
    if links_work(tmp):
        folder = Path(tmp) / "git-link"
        put(folder, {"a.py": "x\n"})
        os.symlink(str(other / ".git"), str(folder / ".git"), target_is_directory=True)
        check(folder, "link", "a .git that is a link", "link")
        folder = small_repo(tmp, "objects-link")
        shutil.move(str(folder / ".git/objects"), str(away / "objects-moved"))
        os.symlink(str(away / "objects-moved"), str(folder / ".git/objects"), target_is_directory=True)
        check(folder, "link", "objects through a link", "link")
    # the user's and the system's configuration never colour the answer
    folder = small_repo(tmp, "global")
    _, alone = run(folder)
    (home / ".gitconfig").write_text("[core]\n\thooksPath = global-hooks\n[remote \"origin\"]\n\turl = https://github.com/acme/g.git\n")
    put(home, {".config/git/config": "[core]\n\thooksPath = xdg-hooks\n"})
    _, moved = run(folder, extra_env={"HOME": str(home), "USERPROFILE": str(home), "XDG_CONFIG_HOME": str(home / ".config")})
    assert moved == alone and moved["hooks"]["hooks_path"] is None and moved["remote"] is None, moved
    found, calls = git_calls(tmp, small_repo(tmp, "calls", {"z.py": "z\n"}))
    assert found["commits"] == 1 and calls, "Git was asked"
    for call in calls:
        assert call["env"]["GIT_CONFIG_GLOBAL"] == os.devnull and call["env"]["GIT_CONFIG_SYSTEM"] == os.devnull, call
        assert call["env"]["GIT_CONFIG_NOSYSTEM"] == "1", call
        assert "remote" not in call["argv"], "`git remote` reads the configuration with its includes: %r" % call["argv"]
        if "config" in call["argv"]:
            assert "--no-includes" in call["argv"], call["argv"]


def git_names_the_git_dir_that_was_checked(tmp):
    """Git's own reading (rev-parse --path-format=relative --git-dir --git-common-dir) must name the git dir and the
    common dir checked inside ROOT; a reading that disagrees (made here by changing the common dir the reader
    resolved) reads nothing more."""
    folder = small_repo(tmp, "agree", {"z.py": "z\n"})
    decoy = small_repo(tmp, "agree/decoy")
    script = Path(tmp) / "disagree.py"
    script.write_text(
        "import importlib.util, json, os, sys\n"
        "spec = importlib.util.spec_from_file_location('disagree', sys.argv[1])\n"
        "m = importlib.util.module_from_spec(spec)\n"
        "spec.loader.exec_module(m)\n"
        "real = m._git_layout\n"
        "def moved(root):\n"
        "    layout, gitdir, common, config = real(root)\n"
        "    return (layout, gitdir, 'decoy/.git', config) if gitdir else (layout, gitdir, common, config)\n"
        "m._git_layout = moved\n"
        "sys.stdout.write(json.dumps(m.read(os.path.abspath(sys.argv[2]))))\n")
    done = subprocess.run([sys.executable, "-I", str(script), str(reader()), str(folder)], stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, timeout=60)
    assert done.returncode == 0, done.stderr.decode(errors="replace")[-800:]
    found = json.loads(done.stdout.decode())
    assert found.get("git") == {"layout": "mismatch"} and found["commits"] == 0, (found["git"], found["commits"], decoy.name)
    _, found = run(folder)
    assert found.get("git") == {"layout": "folder"} and found["commits"] == 1, found
    # Git is never asked before the git dir is checked
    module = load_reader(name="unchecked_reader")
    assert module._git(str(folder), "rev-parse", "--git-dir") == (1, b""), "Git was run in ROOT before the check"
    # a `.git` folder Git cannot open, inside another repository: Git never looks above ROOT for one
    parent = small_repo(tmp, "parent", {"p.py": "p\n"})
    git(parent, "remote", "add", "origin", "https://github.com/acme/parent.git")
    inner = parent / "inner"
    put(inner, {"a.py": "x\n"})
    (inner / ".git").mkdir()
    assert plain_git(inner, "rev-parse", "--git-dir").returncode == 0, "the fixture: plain Git finds the repository above"
    _, found = run(inner)
    assert (found.get("git"), found["commits"], found["remote"], found["incomplete"]) == ({"layout": "folder"}, 0, None, []), found


SCANDIR_AUDIT = r'''
import importlib.util, json, os, sys
followed = []
real_scandir = os.scandir
class Entry:
    def __init__(self, entry):
        self._e = entry
        self.name, self.path = entry.name, entry.path
    def is_symlink(self):
        return self._e.is_symlink()
    def _note(self, what, follow):
        if follow and self._e.is_symlink():
            followed.append("%s %s" % (what, self.name))
    def is_dir(self, *, follow_symlinks=True):
        self._note("is_dir", follow_symlinks)
        return self._e.is_dir(follow_symlinks=follow_symlinks)
    def is_file(self, *, follow_symlinks=True):
        self._note("is_file", follow_symlinks)
        return self._e.is_file(follow_symlinks=follow_symlinks)
    def stat(self, *, follow_symlinks=True):
        self._note("stat", follow_symlinks)
        return self._e.stat(follow_symlinks=follow_symlinks)
    def inode(self):
        return self._e.inode()
    def __fspath__(self):
        return self.path
class Listing:
    def __init__(self, it):
        self._it = it
    def __iter__(self):
        return self
    def __next__(self):
        return Entry(next(self._it))
    def __enter__(self):
        return self
    def __exit__(self, *a):
        self._it.close()
    def close(self):
        self._it.close()
os.scandir = lambda path=".": Listing(real_scandir(path))
spec = importlib.util.spec_from_file_location("scandir_reader", sys.argv[1])
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
found = module.read(os.path.abspath(sys.argv[2]))
sys.stdout.write(json.dumps({"found": found, "followed": followed}))
'''


def the_walk_never_looks_through_a_link(tmp):
    """Listing the project, an entry that is a link (to a folder outside, to a file) is not followed, not even by the
    stat that tells a folder from a file."""
    if not links_work(tmp):
        return
    away = secret_folder(Path(tmp) / "away")
    folder = Path(tmp) / "walk"
    put(folder, {"src/a.py": "x\n"})
    os.symlink(str(away), str(folder / "src/linked"), target_is_directory=True)
    os.symlink(str(away / "known_hosts"), str(folder / "src/file-link"))
    script = Path(tmp) / "scandir-audit.py"
    script.write_text(SCANDIR_AUDIT)
    done = subprocess.run([sys.executable, "-I", str(script), str(reader()), str(folder)], stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, timeout=60)
    assert done.returncode == 0, done.stderr.decode(errors="replace")[-800:]
    seen = json.loads(done.stdout.decode())
    assert seen["followed"] == [], "the walk looked through a link: %r" % seen["followed"]
    assert [m["path"] for m in seen["found"]["modules"]] == ["src/"] and seen["found"]["modules"][0]["files"] == 1, seen["found"]


def the_read_cap_holds(tmp):
    """No file is read past 256 KB: what a CI file or a package.json says after that is not in the answer."""
    folder = Path(tmp) / "capped"
    pad = "# " + "x" * 98 + "\n"
    put(folder, {".github/workflows/ci.yml": "jobs:\n" + pad * 2700 + "  t:\n    steps:\n      - run: pytest late\n",
                 "package.json": " " * 270000 + '{"scripts": {"test": "jest"}, "dependencies": {"next": "14"}}', "i.js": "x\n",
                 ".gitlab-ci.yml": pad * 2700 + "unit:\n  script: go test ./...\n"})
    started = time.monotonic()
    _, found = run_clean(folder, "past the cap")
    assert found["tests"] == [] and [c["jobs"] for c in found["ci"]] == [[], []], (found["tests"], found["ci"])
    assert found["modules"][0]["stack"] == "", found["modules"]
    assert time.monotonic() - started < 20
    for rel in (".github/workflows/ci.yml", ".gitlab-ci.yml", "package.json"):
        text = (folder / rel).read_text()
        (folder / rel).write_text(text.replace(pad * 2700, pad * 2000).replace(" " * 270000, " " * 200000))
    _, found = run_clean(folder, "under the cap")
    assert len(found["tests"]) == 3 and found["modules"][0]["stack"] == "nextjs", (found["tests"], found["modules"])


def hashing_is_bounded(tmp):
    """`dirty` hashes at most MAX_HASH_TOTAL bytes in all (64 MB): past that the rest counts as changed and
    `dirty_unseen` says "budget". Shown with the bound lowered in-process (the setup page imports the reader too)."""
    folder = project(tmp, "budget", {"a.py": "a" * 1000, "b.py": "b" * 1000, "c.py": "c" * 1000, "d.py": "d" * 1000})
    for name in ("a.py", "b.py", "c.py", "d.py"):
        os.utime(str(folder / name), (1000000000, 1000000000))  # stale: every file is hashed
    module = load_reader(name="budget_reader")
    assert getattr(module, "MAX_HASH_TOTAL", None) == 64 * 1024 * 1024, "the bound of all hashing"
    found = module.read(str(folder))
    assert (found["dirty"], found["dirty_unseen"]) == (False, []), found
    module.MAX_HASH_TOTAL = 2500
    found = module.read(str(folder))
    assert (found["dirty"], found["dirty_unseen"]) == (True, ["budget"]), found


def a_command_is_listed_once(tmp):
    """The CI runs `pytest ml` from the root and the folder's configuration gives the same `pytest ml`: one entry, and
    the module's test is that command."""
    folder = Path(tmp) / "once"
    put(folder, {"ml/pytest.ini": "[pytest]\n", "ml/x.py": "x\n", ".github/workflows/ci.yml":
                 "jobs:\n  t:\n    steps:\n      - run: pytest ml\n"})
    _, found = run_clean(folder, "once")
    assert found["tests"] == [{"command": "pytest ml", "where": ".", "source": "ci", "hidden": False}], found["tests"]
    assert [(m["path"], m["test"]) for m in found["modules"]] == [("ml/", "pytest ml")], found["modules"]


# ---- round 6: an allow-list by word, bounded and linear ----------------------------------------------------------

def seven_canaries():
    """Seven values, built at run time, none written whole in this file: a 12-character password with &, ',', ; and a
    space; a base64 value with / and +; a value with no shape at all; one in the shape of the kit's GitHub rule; 40 hex
    digits; one with @, : and !; a JWT-like value with dots."""
    return [("punctuated", "Qz&7" + ",v;K" + " m2x"), ("base64", "Tm9/" + "dGhp+bmc/" + "c2Vj/b3J0" + "YQ=="),
            ("no shape", "wqzkv" + "jxbrfy"), ("github", "gh" + "p_" + "Zx81Qm" * 6),
            ("hex", hashlib.sha1(b"uak-334-canary").hexdigest()), ("at and colon", "Wq9@" + "kd:Lr4!"),
            ("jwt-like", "eyJ" + "hbGciOi" + ".eyJzdWIi" + "Oi4xMjM0" + ".SflKxwRJ")]


# Every carrier the round-5 review found leaking, as a CI run line that is a test command (so it reaches `tests`,
# `modules[].test` and, through adopt_write.py, MAP.md and ADOPTION.md). {v}: the value as one shell word (in double
# quotes when it holds a space or a shell operator); {d}: in double quotes; {s}: in single quotes; {c}: as it is,
# inside a quoted string; {u}: as it would sit in a URL (a space written %20).
CARRIERS = [
    ("docker --env=NAME=value", "go test ./f{n} -- docker run --env=FOO={v}"),
    ("-eNAME=value", "go test ./f{n} -- docker run -eFOO={v}"),
    ("--build-arg=NAME=value", "go test ./f{n} -- docker build --build-arg=X={v}"),
    ("bash -c with an environment value", "go test ./f{n} -- bash -c 'FOO={d} npm test'"),
    ("sh -c with an environment value", "go test ./f{n} -- sh -c \"FOO={s} make\""),
    ("PowerShell $env:", "go test ./f{n} -- pwsh -c $env:FOO={d}"),
    ("NAME+=value", "go test ./f{n} -- FOO+={v}"),
    ("a name with - before =", "go test ./f{n} -- FOO-BAR={v}"),
    ("a name with . before =", "go test ./f{n} -- a.b={v}"),
    ("-Dname=value", "go test ./f{n} -- -Dsonar.login={v}"),
    ("-Pname=value", "go test ./f{n} -- -Pfoo={v}"),
    ("--env.NAME=value", "go test ./f{n} -- --env.FOO={v}"),
    ("pass:value", "go test ./f{n} -- pass:{v}"),
    ("auth: value", "go test ./f{n} -- auth: {v}"),
    ("key:value", "go test ./f{n} -- key:{v}"),
    ("pw: value", "go test ./f{n} -- pw: {v}"),
    ("a value glued to & and a tail", "go test ./f{n} -- password={v}&2abX"),
    ("a label inside a quoted string", "go test ./f{n} -- -d \"password: {c}\""),
    ("password: \"value\"", "go test ./f{n} -- password: {d}"),
    ("a query string", "go test ./f{n} -- https://x.example.com/a?token={u}"),
    ("userinfo with a slash", "go test ./f{n} -- https://deploy:{u}@github.com/a/b.git"),
    ("-u user:value", "go test ./f{n} -- -u deploy:{v}"),
    ("-p glued", "go test ./f{n} -- -p{v}"),
    ("-u glued", "go test ./f{n} -- -udeploy:{v}"),
    ("--password value", "go test ./f{n} -- --password {v}"),
    ("--api-key=value", "go test ./f{n} -- --api-key={v}"),
    ("--header with a token", "go test ./f{n} -- --header \"X-Token: {c}\""),
    ("-H with a bearer", "go test ./f{n} -- -H \"Authorization: Bearer {c}\""),
    ("an environment prefix", "FOO={v} go test ./f{n}"),
    ("a quoted environment prefix", "FOO={d} go test ./f{n}"),
    ("the word after Bearer", "go test ./f{n} -- Bearer {v}"),
    ("the word after token", "go test ./f{n} -- token {v}"),
    ("--option=value with a secret's name", "go test ./f{n} --license-key={v}"),
    ("a quoted -u", "go test ./f{n} -- '-u' deploy:{v}"),
    ("a quoted --password", "go test ./f{n} -- \"--password\" {v}"),
    ("-token value", "go test ./f{n} -- -token {v}"),
    ("-api-key value", "go test ./f{n} -- -api-key {v}"),
    ("-key value", "go test ./f{n} -- -key {v}"),
    ("-password value", "go test ./f{n} -- -password {v}"),
    ("--jwt value", "go test ./f{n} -- --jwt {v}"),
    ("--dsn value", "go test ./f{n} -- --dsn {v}"),
    ("--otp value", "go test ./f{n} -- --otp {v}"),
    ("--signature value", "go test ./f{n} -- --signature {v}"),
    ("--pin value", "go test ./f{n} -- --pin {v}"),
    ("token = value", "go test ./f{n} -- token = {v}"),
    ("mysql -p glued", "go test ./f{n} -- mysql -p{v}"),
    ("a password after a separator", "go test ./f{n} -- bash -c 'cargo test;mysql -p{d}'"),
    ("sudo mysql -p glued", "go test ./f{n} -- sudo mysql -p{v}"),
    ("curl -u", "go test ./f{n} -- curl -u deploy:{v}"),
    ("sshpass -p", "go test ./f{n} -- sshpass -p {v}"),
    ("docker login -p", "go test ./f{n} -- docker login -u deploy -p {v}"),
    ("redis-cli -a", "go test ./f{n} -- redis-cli -a {v}"),
    ("mongosh -p", "go test ./f{n} -- mongosh -u deploy -p {v}"),
    ("htpasswd -b", "go test ./f{n} -- htpasswd -b users deploy {v}"),
    ("smbclient -U", "go test ./f{n} -- smbclient -U deploy%{v}"),
    ("wget --password=", "go test ./f{n} -- wget --password={v}"),
    ("-p after the program's --", "go test ./f{n} -p 4 -- -p {v}"),
    ("NAME=value after the command", "go test ./f{n} FOO={v}"),
]


def carrier_lines(value):
    word = '"%s"' % value if re.search(r"[\s&;|<>()]", value) else value
    out = []
    for n, (label, form) in enumerate(CARRIERS):
        out.append((label, "%02d" % n, form.replace("{n}", "%02d" % n).replace("{v}", word).replace("{d}", '"%s"' % value)
                    .replace("{s}", "'%s'" % value).replace("{c}", value).replace("{u}", value.replace(" ", "%20"))))
    return out


def tails(value):
    """The value and every 4-character piece of it: none may reach the answer (no part of a word, no tail)."""
    return [value] + sorted(set(value[i:i + 4] for i in range(len(value) - 3)))


def no_carrier_lets_a_value_through(tmp):
    """Round 6 (the product): every carrier form the review found x seven values (each 4-character piece checked in the
    raw bytes of the answer); each form is a test command the reader lists (so the check is not empty) and says hidden;
    the answer then goes through adopt_write.py (UAK-336, the consumer on main) and no piece reaches a written file."""
    writer = ROOT / ".uak/bin/lib/adopt_write.py"
    assert writer.is_file(), "adopt_write.py is in the package"
    for name, value in seven_canaries():
        folder = Path(tmp) / ("carry-" + re.sub(r"\W", "-", name))
        lines = carrier_lines(value)
        put(folder, {"go.mod": "module x\n", "main.go": "package main\n", ".github/workflows/ci.yml": "jobs:\n" + "".join(
            "  j%s:\n    steps:\n      - run: %s\n" % (n, line) for _, n, line in lines)})
        text, found = run_clean(folder, name)
        commands = [t["command"] for t in found["tests"]]
        for label, n, line in lines:
            listed = [t for t in found["tests"] if ("./f%s" % n) in t["command"]]
            assert len(listed) == 1, "%s / %s: the form is a listed test command: %r" % (name, label, commands)
            assert listed[0]["hidden"] is True and "UAK_HIDDEN" in listed[0]["command"], (name, label, listed)
        for piece in tails(value):
            assert piece not in text, "%s: %r is printed: %s" % (name, piece, [c for c in commands if piece in c] or text[:2000])
        out = Path(tmp) / ("written-" + re.sub(r"\W", "-", name))
        out.mkdir()
        (out / "reader.json").write_text(text, encoding="utf-8")
        (out / "facts.json").write_text(json.dumps({"pilot": None, "proposals": [], "check": {
            "command": found["tests"][0]["command"], "result": "red", "exit": 1}, "ci": {}, "secrets": []}), encoding="utf-8")
        target = out / "project"
        target.mkdir()
        done = subprocess.run([sys.executable, str(writer), str(target), str(out / "reader.json"), str(out / "facts.json")],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)
        assert done.returncode == 0, "%s: adopt_write refused: %s" % (name, done.stderr.decode(errors="replace")[-500:])
        written = "".join(p.read_text(encoding="utf-8") for p in sorted((target / ".uak").iterdir()))
        assert "./f00" in written, "the commands reach the written files"
        for piece in tails(value):
            assert piece not in written, "%s: %r is written by adopt_write" % (name, piece)


def blob_shapes():
    """(label, value) of the shapes the round-6 review printed through a name, built at run time: base64 with one and
    two pads, hex of 24, 32 and 40 digits, mixed letters and digits of 20, 30 and 43."""
    raw = hashlib.sha256(b"uak-334-round-7").digest() * 2
    b64 = base64.b64encode(raw[:32]).decode().replace("+", "x").replace("/", "y")
    hexa = hashlib.sha1(b"uak-334-hex").hexdigest()
    mixed = "".join(a + b for a, b in zip("qWeRtYuIoPaSdFgHjKlZxCvBnMqWe", "7392016485739201648573920164"))
    return [("base64, one pad", b64[:43] + "="), ("base64, two pads", b64[:42] + "=="), ("hex 24", hexa[:24]),
            ("hex 32", hexa[:32]), ("hex 40", hexa), ("mixed 20", mixed[:20]), ("mixed 30", mixed[:30]), ("mixed 43", mixed[:43])]


BLOB_PLACES = [("bare X=", "{x}=", "UAK_HIDDEN"), ("X==", "{x}==", "UAK_HIDDEN"), ("X=1", "{x}=1", "UAK_HIDDEN"),
               ("--X=1", "--{x}=1", "UAK_HIDDEN"), ("$X", "${x}", "UAK_HIDDEN"), ("${X}", "${{{x}}}", "UAK_HIDDEN"),
               ("X=v", "{x}=v", "UAK_HIDDEN"), ("a quoted X=1", "'{x}=1'", "'UAK_HIDDEN'"), ("-X=1", "-{x}=1", "UAK_HIDDEN")]


def no_blob_passes_as_a_name(tmp):
    """Round 7: the NAME of NAME=value, the --option of --option=value and the $NAME of a reference pass the same test as
    any word (characters, 64, no blob) and look like a name, or the WHOLE word is hidden; in a test command and in a
    job's name, no 4-character piece of the value is printed. Also: a run line is read up to its line end only (a
    U+2028 inside it is no line end)."""
    module = load_reader(name="blob_reader")
    for label, value in blob_shapes():
        body = value.rstrip("=")
        assert module._blob(body), "%s: the fixture is a blob" % label
        jobs = "".join("  j%d:\n    name: t %s\n    steps:\n      - run: go test ./p%d %s\n" % (
            k, place.replace("{x}", value), k, place.replace("{x}", value)) for k, (_, place, _) in enumerate(BLOB_PLACES))
        folder = Path(tmp) / ("blob-" + re.sub(r"\W", "-", label))
        put(folder, {"go.mod": "module x\n", "main.go": "package main\n", ".github/workflows/ci.yml": "jobs:\n" + jobs})
        text, found = run_clean(folder, label)
        assert len(found["tests"]) == len(BLOB_PLACES), (label, found["tests"])
        assert all(t["hidden"] for t in found["tests"]), (label, found["tests"])
        assert [j["name"] for j in found["ci"][0]["jobs"]] == ["t " + shown for _, _, shown in BLOB_PLACES], (label, found["ci"])
        for piece in tails(body):
            assert piece not in text, "%s: %r is printed: %s" % (label, piece, [t["command"] for t in found["tests"]])
        for _, place, shown in BLOB_PLACES:
            word = place.replace("{x}", value)
            assert module._filtered("x " + word) == ("x " + shown, True), (label, word, module._filtered("x " + word))
    folder = Path(tmp) / "line-ends"
    put(folder, {"go.mod": "module x\n", "main.go": "package main\n", ".github/workflows/ci.yml":
                 "jobs:\n  t:\n    steps:\n      - run: go test ./a\u2028b\n", ".gitlab-ci.yml": "u:\n  script:\n    - pytest a\u2029b\n",
                 ".github/workflows/crlf.yml": "jobs:\r\n  c:\r\n    name: c\r\n    steps:\r\n      - run: |\r\n          cargo test\r\n"})
    (Path(tmp) / "jenkins-crlf").mkdir()
    (Path(tmp) / "jenkins-crlf" / "Jenkinsfile").write_bytes(b"pipeline {\r\nsh 'CI=1 make test'\r\n}\r\n")  # bytes: as is
    _, found = run_clean(Path(tmp) / "jenkins-crlf", "a Jenkinsfile with CRLF line ends (Windows writes them)")
    assert [t["command"] for t in found["tests"]] == ["CI=1 make test"], found["tests"]
    _, found = run_clean(folder, "a U+2028 inside a run line")
    assert [t["command"] for t in found["tests"]] == ["go test UAK_HIDDEN", "cargo test", "pytest UAK_HIDDEN"], found["tests"]
    assert found["ci"][1]["jobs"] == [{"id": "c", "name": "c", "tests": ["cargo test"], "lines": 1}], found["ci"]


RUNNABLE = ["CI=1 npm test", "TZ=UTC pytest -q", "NODE_ENV=test jest --runInBand", "cargo test --all-features",
            "go test ./...", "python -m pytest tests/unit -x", "make test", "pnpm -r test", "npm run test:unit -- --coverage",
            "NODE_ENV=development npm test", "pytest -k \"unit or fast\"", "cd server && npm test", "npm run test",
            "npm --prefix server test", "pnpm --filter web --silent test", "npx jest --maxWorkers=50%", "pytest --cov=src",
            "npx jest --testPathPattern=unit", "npx playwright test --shard=1/3", "cargo test --target=x86_64-unknown-linux-gnu",
            "go test -count=1 ./...", "cargo test --features=serde", "npx mocha --reporter=dot", "pytest --tb=short",
            "go test -timeout=30s ./...", "cargo test -p mycrate", "pytest -p no:cacheprovider", "npx -p jest jest",
            "go test -p 4 ./...", "mkdir -p x", "python -u -m pytest"]
LISTED = ["CI=1 npm test", "TZ=UTC pytest -q", "cargo test --all-features", "go test ./...", "python -m pytest tests/unit -x",
          "make test", "pnpm -r test", "NODE_ENV=development npm test", "pytest -k \"unit or fast\"", "cd server && npm test",
          "npm run test", "npm --prefix server test", "pnpm --filter web --silent test", "pytest --cov=src",
          "cargo test --target=x86_64-unknown-linux-gnu", "go test -count=1 ./...", "cargo test --features=serde",
          "pytest --tb=short", "go test -timeout=30s ./...", "cargo test -p mycrate", "pytest -p no:cacheprovider",
          "go test -p 4 ./..."]


def plain_commands_stay_runnable(tmp):
    """A plainly safe command is printed byte for byte with `hidden` false (the word filter itself for every row, and
    the reader's answer for every row it lists as a test command: jest and `npm run test:unit` are not test tools of the
    contract, so they are checked through the filter only)."""
    module = load_reader(name="runnable_reader")
    assert hasattr(module, "_filtered"), "the reader has a word filter"
    for row in RUNNABLE:
        assert module._filtered(row) == (row, False), (row, module._filtered(row))
    folder = Path(tmp) / "runnable"
    put(folder, {"go.mod": "module x\n", "main.go": "package main\n", "server/index.js": "x\n",
                 ".github/workflows/ci.yml": "jobs:\n  t:\n    steps:\n" + "".join("      - run: %s\n" % r for r in RUNNABLE)})
    text, found = run_clean(folder, "runnable")
    assert [(t["command"], t["hidden"]) for t in found["tests"]] == [(r, False) for r in LISTED], found["tests"]


def the_word_filter_says_what_it_hides(tmp):
    """Single words, in-process: a word is printed whole or replaced whole by UAK_HIDDEN; the name of an assignment or
    of a long option stays; a quoted string is filtered inside (two levels deep at most)."""
    module = load_reader(name="filter_reader")
    assert hasattr(module, "_filtered"), "the reader has a word filter"
    rows = [("npm test -- --token abc", "npm test -- --token UAK_HIDDEN"), ("x a" * 30 + "b" * 70, "x a" * 29 + "x UAK_HIDDEN"),
            ("pytest $TOKEN ${HOME}", "pytest $TOKEN ${HOME}"), ("FOO=$BAR BAZ=${QUX} make test", "FOO=$BAR BAZ=${QUX} make test"),
            ("go test 2>&1 >/dev/null", "go test 2>&1 >/dev/null"), ("go test ./... -run 'A|B'", "go test ./... -run 'A|B'"),
            ("x --passWithNoTests --ci", "x --passWithNoTests --ci"), ("x --workers=4 --reporter=junit", "x --workers=4 --reporter=junit"),
            ("x --access-token=1", "x --access-token=UAK_HIDDEN"), ("x 'a \"b 'c' d\" e'", "x UAK_HIDDEN"),
            ("x \"a 'b c' d\"", "x \"a 'b c' d\""), ("x a" + "1b2" * 7, "x UAK_HIDDEN"), ("x 20231201120000_create_users.sql",
            "x 20231201120000_create_users.sql"), ("x x86_64-unknown-linux-gnu", "x x86_64-unknown-linux-gnu"),
            ("x 'unclosed value", "x UAK_HIDDEN"), ("x a\\ b", "x UAK_HIDDEN"), ("x `id`", "x UAK_HIDDEN"),
            ("x $(cat f)", "x UAK_HIDDEN f)"), ("x user:pw@host", "x UAK_HIDDEN"), ("x git@github.com:a/b.git", "x git@github.com:a/b.git"),
            ("x password=ab&cd2", "x UAK_HIDDEN"), ("x https://h:8080/a", "x https://h:8080/a"),
            ("x https://u:p/a", "x UAK_HIDDEN"), ("x \"pw: a b\" c", "x \"pw: UAK_HIDDEN UAK_HIDDEN\" c"), ("x pw: a b", "x pw: UAK_HIDDEN b"),
            ("x --my-auth v --ok w", "x --my-auth UAK_HIDDEN --ok w"), ("x Basic v Digest w", "x Basic UAK_HIDDEN Digest UAK_HIDDEN"),
            ("x NODE_ENV=Production PORT=123456 N=1234567", "x NODE_ENV=Production PORT=123456 N=UAK_HIDDEN"),
            ("x 1-2>>log", "x 1-2>>log"), ("x a;;;;b", "x UAK_HIDDEN"), ("x -Hx -u", "x UAK_HIDDEN -u"),
            ("x FOO=\"yes\" BAR='1'", "x FOO=\"yes\" BAR='1'"), ("x \"$HOME\" '${{ secrets.X }}'", "x \"$HOME\" 'UAK_HIDDEN'"),
            ("x " + "y" * 64, "x " + "y" * 64), ("x --=1 ---a=1", "x UAK_HIDDEN UAK_HIDDEN"), ("x --a" + "b" * 62 + "=1", "x UAK_HIDDEN"),
            # round 7: a quoted option is an option; single-dash secret options; more secret names; `name = value`
            ("x '-u' a:b c", "x '-u' UAK_HIDDEN c"), ('x "--password" c d', 'x "--password" UAK_HIDDEN d'),
            ("x -token c -api-key c -key c", "x -token UAK_HIDDEN -api-key UAK_HIDDEN -key UAK_HIDDEN"),
            ("go run . -secret c -dsn=x", "go run . -secret UAK_HIDDEN -dsn=UAK_HIDDEN"), ("x -password c d", "x UAK_HIDDEN UAK_HIDDEN d"),
            ("go test -u x -ux", "go test -u UAK_HIDDEN UAK_HIDDEN"), ("python -u x -pab", "python -u x UAK_HIDDEN"),
            ("x TOKEN=$TOKEN --token=${T} -otp=$P -pin=$P", "x TOKEN=$TOKEN --token=${T} -otp=$P UAK_HIDDEN"),
            ("x --jwt c --dsn c --otp c --sig c --signature c --pin c", "x --jwt UAK_HIDDEN --dsn UAK_HIDDEN --otp UAK_HIDDEN"
             " --sig UAK_HIDDEN --signature UAK_HIDDEN --pin UAK_HIDDEN"), ("x api_key = c d", "x api_key = UAK_HIDDEN d"),
            ("x 'api_key' = c", "x 'api_key' = UAK_HIDDEN"), ("x token = c d", "x token UAK_HIDDEN UAK_HIDDEN d"), ("x a = c", "x a = c"),
            # a secret's name hides its value, fixed or not
            ("PASSWORD=123456 DB_PIN=1234 make test", "PASSWORD=UAK_HIDDEN DB_PIN=UAK_HIDDEN make test"),
            ("x --pin=1234 PASSWORD=ci TOKEN=true -token=1", "x --pin=UAK_HIDDEN PASSWORD=UAK_HIDDEN TOKEN=UAK_HIDDEN -token=UAK_HIDDEN"),
            # a plain value of a plain option prints; a key and its value (--env.X=, -eX=) do not; names must look like names
            ("x --cov=src -count=1 --shard=1/3", "x --cov=src -count=1 --shard=1/3"),
            ("x --env.foo=bar -efoo=bar -exec=go --env=FOO=v", "x --env.foo=UAK_HIDDEN -efoo=UAK_HIDDEN -exec=UAK_HIDDEN --env=UAK_HIDDEN"),
            ("x --cov=pass:x --cov='a b' --cov=$HOME", "x --cov=UAK_HIDDEN --cov=UAK_HIDDEN --cov=$HOME"),
            ("x 9A=1 --9a=1 -A=1 --a_b=1 -a_b=1 a-b=1", "x UAK_HIDDEN UAK_HIDDEN UAK_HIDDEN UAK_HIDDEN UAK_HIDDEN UAK_HIDDEN"),
            ("x --a.b-C9=x -a.b=x", "x --a.b-C9=UAK_HIDDEN -a.b=UAK_HIDDEN"),
            ("x -aB=1 -ab=1", "x UAK_HIDDEN -ab=1"), ("x a1b2c3d4e5f6a7b8c9d0e1=$HOME a+b=$HOME", "x UAK_HIDDEN UAK_HIDDEN"), ("x --user a --header b --proxy-user c --users d",
             "x --user UAK_HIDDEN --header UAK_HIDDEN --proxy-user UAK_HIDDEN --users d"),
            # -p and -u by program: hidden unless the program takes something else there; -H always
            ("mysql -pab12 db", "mysql UAK_HIDDEN db"), ("mysql -psecret db", "mysql UAK_HIDDEN UAK_HIDDEN"), ("mysql -p db", "mysql -p UAK_HIDDEN"), ("cargo test -pcrate -p crate", "cargo test UAK_HIDDEN -p crate"),
            ("cargo test -p=crate", "cargo test UAK_HIDDEN"), ("mysql -p=x", "mysql UAK_HIDDEN"),
            ("redis-cli -a pw1 ping", "redis-cli -a UAK_HIDDEN ping"), ("smbclient -U u%p //h/s", "smbclient -U UAK_HIDDEN //h/s"),
            ("x -a b -U c", "x -a b -U c"), ("htpasswd -b f u p && make test", "htpasswd -b UAK_HIDDEN UAK_HIDDEN UAK_HIDDEN && make test"),
            ("htpasswd -cb f u p", "htpasswd -cb UAK_HIDDEN UAK_HIDDEN UAK_HIDDEN"), ("htpasswd users.db u", "htpasswd users.db u"), ("go test -- -pabc", "go test -- UAK_HIDDEN"),
            ("go test -- mysql -p x", "go test -- mysql -p UAK_HIDDEN"), ("cargo test;mysql -pabc", "cargo test;mysql UAK_HIDDEN"),
            ("cargo test && mysql -p r", "cargo test && mysql -p UAK_HIDDEN"), ("cargo test | mysql -p ab", "cargo test | mysql -p UAK_HIDDEN"),
            ("cargo test;mysql -p ab", "cargo test;mysql -p UAK_HIDDEN"), ("go test -- -v cargo -p ab", "go test -- -v cargo -p UAK_HIDDEN"),
            ("cargo test 2>&1 -p ab", "cargo test 2>&1 -p ab"), ("sudo mysql -pabc", "sudo mysql UAK_HIDDEN"),
            ("A=1 cargo test -p ab", "A=1 cargo test -p ab"), ("./bin/cargo test -p ab", "./bin/cargo test -p ab"),
            ("'cargo' test -p ab", "'cargo' test -p ab"), ("x -H a", "x -H UAK_HIDDEN"), ("cargo test -H a -Hb", "cargo test -H UAK_HIDDEN UAK_HIDDEN"),
            ("bash -c 'mysql -pab' -pcd", "bash -c 'mysql UAK_HIDDEN' UAK_HIDDEN"), ("bash -c 'cargo test -p ab'", "bash -c 'cargo test -p ab'")]
    for given, want in rows:
        assert module._filtered(given) == (want, want != given), (given, module._filtered(given), want)
    assert module._filtered("x 'a b'", 2) == ("x UAK_HIDDEN", True), "a third level of quotes is hidden whole"
    assert module._filtered("x 'a b'", 1) == ("x 'a b'", False), "a second level is read"
    assert module._filtered('x "a \\" b" c') == ('x "a UAK_HIDDEN b" c', True), "an escaped quote does not close"
    assert module._backstop("a" * 2001) == ("UAK_HIDDEN", True), "the kit's rules run on 2,000 characters at most"
    assert [module._skip_quoted(t, 0) for t in ("'ab", "'ab'c", '"a\\"', '"a"', "${{ x", "${{ x }}y", "\\", "a")] == [
        4, 4, 5, 3, 6, 8, 2, None], "where a quoted part ends; one past the end when it is not closed"
    assert module._segment("a" * 201) == "UAK_HIDDEN" and module._name("a " * 101) == "UAK_HIDDEN", "outside a reading too"
    # a CI expression in a job name: that expression alone is hidden, the paren after it stays
    assert module._name("Lint & Format (node ${{ matrix.node }})") == "Lint & Format (node UAK_HIDDEN)"
    assert module._filtered("x ${{ a }}b ${{ a }};${{ b }}") == ("x UAK_HIDDEN UAK_HIDDEN;UAK_HIDDEN", True)
    assert module._filtered("x (${{ a }})") == ("x (UAK_HIDDEN)", True) and module._filtered("x ${{ a }}b;c") == ("x UAK_HIDDEN", True)
    # the YAML keys are read with string tests, not a pattern: a key, then only a comment
    assert [module._is_key(t, "jobs") for t in ("jobs:", "jobs:  # c", "jobs: x", "jobs:#c")] == [True, True, False, True]
    assert [module._key_name(t, True) for t in ("build:", "'b-1' : # c", "build: x", "b c:", '"q\':')] == [
        "build", "b-1", None, None, None]
    assert [module._is_header(t) for t in ("|", ">-", "|+2 # c", "| x", "|2x", "x")] == [True, True, True, False, False, False]


def bounded_cases(tmp):
    """(label, folder) of the projects the review timed: a 50,000-letter job name, a 20,000-letter remote path, 60
    run lines of 4,000 letters, 10,000 '=' in every place, one line of 240 KB."""
    out = []
    folder = Path(tmp) / "long-name"
    put(folder, {"main.go": "package main\n", ".github/workflows/ci.yml": "jobs:\n  %s:\n    name: %s\n    steps:\n"
                 "      - run: go test ./...\n" % ("i" * 300, "a" * 50000)})
    out.append(("a 50,000-letter job name", folder))
    folder = Path(tmp) / "long-remote"
    folder.mkdir()
    plain_git(folder, "init", "-q")
    append_config(folder, '[remote "origin"]\n\turl = https://github.com/%s\n' % ("a" * 20000))
    put(folder, {"main.go": "package main\n"})
    out.append(("a 20,000-letter remote path", folder))
    folder = Path(tmp) / "long-lines"
    put(folder, {"main.go": "package main\n", ".github/workflows/ci.yml": "jobs:\n  t:\n    steps:\n" + "".join(
        "      - run: go test ./... %s\n" % ("a" * 4000) for _ in range(30)) + "".join(
        "      - run: go test ./... %s\n" % ("ab " * 600) for _ in range(30))})
    out.append(("60 run lines of 4,000 letters (and of 1,800)", folder))
    folder = Path(tmp) / "equals"
    folder.mkdir()
    plain_git(folder, "init", "-q")
    append_config(folder, '[remote "origin"]\n\turl = https://github.com/%s\n[core]\n\thooksPath = %s\n' % ("=" * 10000, "=" * 10000))
    put(folder, {"main.go": "package main\n", ".github/workflows/ci.yml": "jobs:\n  t:\n    name: %s\n    steps:\n"
                 "      - run: go test ./... %s\n      - run: go test ./... %s\n" % ("=" * 10000, "=" * 10000, "=" * 1980),
                 ".gitlab-ci.yml": "unit:\n  script:\n    - pytest %s\n" % ("=" * 10000)})
    out.append(("10,000 '='", folder))
    folder = Path(tmp) / "one-line"
    put(folder, {"main.go": "package main\n", ".github/workflows/ci.yml": "jobs:\n  t:\n    steps:\n      - run: go test ./... %s\n"
                 % ("a=b " * 60000), ".gitlab-ci.yml": "unit:\n  script: pytest %s\n" % ("x:y/" * 60000)})
    out.append(("one line of 240 KB", folder))
    return out


def the_reading_is_bounded_and_linear(tmp):
    """Each project the review timed is read in under 5 s here (asserted under 20 s so a slow Windows runner does not
    flake; the seconds are printed); a string over its hard length is never printed, the `cut` key counts it; and every
    rule of the kit's secret-scan, and the word filter, take linear time on 2,000-character worst cases."""
    for label, folder in bounded_cases(tmp):
        started = time.monotonic()
        text, found = run_clean(folder, label, timeout=25)
        seconds = time.monotonic() - started
        print("  %-48s %.2f s" % (label, seconds))
        assert seconds < 20, "%s: %.1f s" % (label, seconds)
        assert "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa" not in text and "=" * 70 not in text, label
        assert "cut" in found, "%s: the answer says what it cut" % label
    _, found = run_clean(Path(tmp) / "long-name", "long name")
    job = found["ci"][0]["jobs"][0]
    assert (job["id"], job["name"], found["cut"]) == ("UAK_HIDDEN", "UAK_HIDDEN", {"text": 2}), found
    _, found = run_clean(Path(tmp) / "long-remote", "long remote")
    assert found["remote"] == {"forge": "github", "slug": "UAK_HIDDEN"} and "remote" in found["incomplete"], found
    assert found["cut"] == {"text": 1}, found["cut"]
    _, found = run_clean(Path(tmp) / "equals", "equals")
    assert found["hooks"]["hooks_path"] == "UAK_HIDDEN" and found["hooks"]["folder"] == "outside", found["hooks"]
    folder = Path(tmp) / "long-folder"
    put(folder, {"main.go": "package main\n", ".github/workflows/ci.yml": "jobs:\n  t:\n    steps:\n      - working-directory: %s\n"
                 "        run: go test ./... %s\n" % ("d" * 1500, "x " * 300)})
    _, found = run_clean(folder, "a command made longer than its bound by its folder")
    assert found["tests"] == [] and found["cut"] == {"text": 1}, (found["tests"], found["cut"])
    put(folder, {".github/workflows/ci.yml": "jobs:\n  t:\n    steps:\n      - working-directory: %s\n"
                 "        run: go test ./...\n" % ("d" * 600)})
    _, found = run_clean(folder, "a folder longer than a path's bound")
    assert found["tests"] == [{"command": "cd UAK_HIDDEN && go test ./...", "where": "UAK_HIDDEN", "source": "ci",
                               "hidden": True}] and found["cut"] == {"text": 1}, (found["tests"], found["cut"])
    _, found = run_clean(Path(tmp) / "long-lines", "long lines")
    assert found["tests"] == [{"command": "go test ./... " + "ab " * 599 + "ab", "where": ".", "source": "ci", "hidden": False}], \
        found["tests"]
    assert found["cut"].get("text", 0) >= 30, found["cut"]
    module = load_reader(name="linear_reader")
    assert hasattr(module, "_filtered") and hasattr(module, "_secret_rules"), "the filter and the kit's rules"
    prefixes = ["-----BEGIN ", "AKIA", "AIza", "ghp_", "github_pat_", "sk-ant-", "sk-proj-", "sk-", "sk_live_", "xoxb-1",
                "aws_secret_access_key="]
    worst = ["a" * 2000, "=" * 2000, ":" * 2000, "/" * 2000, "-" * 2000, "1a" * 1000]
    for p in prefixes:
        worst += [(p * 2000)[:2000], (p + "=" * 2000)[:2000], (p + "a" * 2000)[:2000], (p + " " * 2000)[:2000]]
    slowest = (0.0, "")
    for name, rule in module._secret_rules():
        for case in worst:
            started = time.monotonic()
            list(rule.finditer(case))
            took = time.monotonic() - started
            slowest = max(slowest, (took, "%s on %r" % (name, case[:24])))
    print("  slowest rule on 2,000 characters: %.4f s (%s)" % slowest)
    assert slowest[0] < 1.0, slowest
    filter_cases = worst + ["'" * 2000, '"' * 2000, "\\" * 2000, "${{" * 666, "a=b " * 500, "&" * 2000, "-p " * 666,
                            "'a " * 666, "\"'a b' " * 285, "x:" * 1000, "password: " * 200]
    slowest = (0.0, "")
    for case in filter_cases:
        started = time.monotonic()
        module._filtered(case)
        slowest = max(slowest, (time.monotonic() - started, case[:24]))
    print("  slowest word filter on 2,000 characters: %.4f s (%r)" % slowest)
    assert slowest[0] < 1.0, slowest


def names_and_paths_pass_the_word_filter(tmp):
    """Strings from the project's content other than commands: a folder holding code whose name is not plain is left
    out of `modules` and counted (`cut.modules`; consumers use module paths as Pilot-Paths, so a path with the mark is
    never offered); a workspace the same; a job id, a job name, a hook name, a path segment print UAK_HIDDEN whole; a
    remote slug with a segment that is not plain is UAK_HIDDEN and `remote` is incomplete; a remote whose userinfo holds
    a slash gives the right slug and no piece of the userinfo."""
    blob = "Zx81Qm" * 5
    folder = project(tmp, "names", {"app/a.py": "x\n", blob + "/b.py": "x\n", "AK" + "IAQWERTYUI12345678/k.py": "x\n", "pkgs/" + blob + "/c.js": "x\n",
                                    "pkgs/" + blob + "/package.json": '{"scripts": {"test": "jest"}}',
                                    "package.json": '{"workspaces": ["pkgs/*"]}',
                                    ".github/workflows/ci.yml": "jobs:\n  %s:\n    name: deploy token=abc\n    steps:\n"
                                                                "      - run: make\n" % blob},
                     remote="https://u:" + "ab/cd3F" + "@github.com/acme/shop.git", hook=("pre-commit", blob))
    text, found = run_clean(folder, "names")
    assert [m["path"] for m in found["modules"]] == ["app/", "pkgs/"], found["modules"]
    assert found["cut"].get("modules") == 3, found["cut"]
    assert "QWERTYUI1234" not in text, "a folder name the kit's secret rules match is no module either"
    assert found["ci"][0]["jobs"][0]["id"] == "UAK_HIDDEN" and found["ci"][0]["jobs"][0]["name"] == "deploy token=UAK_HIDDEN", found["ci"]
    assert found["hooks"]["own"] == ["UAK_HIDDEN", "pre-commit"], found["hooks"]
    assert found["remote"] == {"forge": "github", "slug": "acme/shop"} and "remote" not in found["incomplete"], found["remote"]
    for piece in tails(blob) + ["cd3F", "ab/c"]:
        assert piece not in text, piece
    module = load_reader(name="remote_reader")
    for url, want in (("git@gitlab.com:team/api.git", {"forge": "gitlab", "slug": "team/api"}), ("localhost:a/b", None),
                      ("my host.com:a/b", None), ("host.com:/srv/x.git", None), ("a@host.com://x", None), ("C:\\x\\y", None),
                      ("https://u@github.com:8443/o/r/", {"forge": "github", "slug": "o/r"}), ("https://github.com", None)):
        assert module._remote([("remote.origin.url", url)]) == want, (url, module._remote([("remote.origin.url", url)]))
    git(folder, "remote", "set-url", "origin", "https://github.com/acme/shop?token=" + blob)
    _, found = run_clean(folder, "a query in the remote")
    assert found["remote"] == {"forge": "github", "slug": "UAK_HIDDEN"} and "remote" in found["incomplete"], found


def the_answer_says_what_it_cut(tmp):
    """The walk's cap (50,000 files) and the caps of every list are said in `cut`, never silently. Shown with the bounds
    lowered in-process."""
    folder = node_project(tmp)
    module = load_reader(name="cut_reader")
    assert getattr(module, "MAX_FILES", None) == 50000 and isinstance(getattr(module, "CAPS", None), dict), "the bounds"
    found = module.read(str(folder))
    assert found["cut"] == {}, found["cut"]
    module.MAX_FILES = 3
    found = module.read(str(folder))
    assert found["cut"].get("files") == 3, found["cut"]
    module.MAX_FILES = 50000
    put(folder, {".github/workflows/b.yml": "jobs:\n  b:\n    steps:\n      - run: npm test\n      - run: pytest x\n"
                                            "  c:\n    steps:\n      - run: make\n",
                 ".git/hooks/pre-push": "#!/bin/sh\n"})
    for key in module.CAPS:
        module.CAPS[key] = 1
    found = module.read(str(folder))
    lengths = dict((k, len(found[k])) for k in ("modules", "tests", "ci", "shared", "left_alone"))
    lengths.update(jobs=len(found["ci"][0]["jobs"]), job_tests=max(len(j["tests"]) for c in found["ci"] for j in c["jobs"]),
                   own=len(found["hooks"]["own"]))
    assert set(lengths.values()) == {1}, lengths
    # left out: ci.yml (b.yml is read first), b.yml's job c, job b's second test, tests (npm test, pytest x, npm --prefix
    # server test -> 1: web/ is no module once the modules are capped), a workspace, a module, a hook, shared (3 -> 1),
    # left alone (3 -> 1)
    assert found["cut"] == {"lists": 1 + 1 + 1 + 2 + 1 + 1 + 1 + 2 + 2}, found["cut"]
    for key in module.CAPS:
        module.CAPS[key] = 1000
    module.CAPS["workspaces"] = 1
    spaces = Path(tmp) / "spaces"
    put(spaces, {"package.json": '{"workspaces": ["pkgs/*"]}', "pkgs/a/i.js": "x\n", "pkgs/b/i.js": "x\n"})
    found = module.read(str(spaces))
    assert [m["path"] for m in found["modules"]] == ["pkgs/", "pkgs/a/"] and found["cut"] == {"lists": 1}, found


def a_git_call_that_hangs_is_named(tmp):
    """A FIFO as .git/HEAD makes Git wait for ever: each call has a short timeout and the reading a budget, the reading
    ends in well under 20 s, and `incomplete` names the repository."""
    module = load_reader(name="budget_git_reader")
    assert (getattr(module, "GIT_TIMEOUT", None), getattr(module, "GIT_BUDGET", None)) == (5, 15), "5 s a call, 15 s in all"
    plain = project(tmp, "no-time-left", {"a.py": "x\n"})
    module.GIT_BUDGET = 0
    found = module.read(str(plain))
    assert found["commits"] == 0 and found["incomplete"] == ["repository"], "no time left: Git is not asked, and it is said"
    if not hasattr(os, "mkfifo"):
        print("  (no FIFO on this system)")
        return
    folder = project(tmp, "fifo-head", {"a.py": "x\n"})
    os.unlink(str(folder / ".git/HEAD"))
    os.mkfifo(str(folder / ".git/HEAD"))
    started = time.monotonic()
    _, found = run_clean(folder, "a FIFO as HEAD", timeout=60)
    seconds = time.monotonic() - started
    print("  a FIFO as .git/HEAD: %.1f s" % seconds)
    assert seconds < 12 and "repository" in found["incomplete"], (seconds, found["incomplete"])


TESTS = [the_reader_writes_nothing, workspace_folders_get_their_stack_and_test, the_ci_command_comes_first,
         own_hooks_and_managers_are_found, shared_files_follow_the_kits_list, no_absolute_path_is_printed,
         setup_page_answers_as_before, a_project_s_own_programs_never_run, process_filters_never_run,
         fsmonitor_never_runs, an_included_config_and_a_submodule_start_nothing, a_partial_clone_fetches_nothing,
         git_in_the_project_folder_is_not_run, the_callers_git_environment_is_not_used,
         a_repository_git_refuses_is_read_without_crash, a_link_out_of_the_project_is_not_followed,
         dirty_means_tracked_files_only, an_index_path_out_of_the_project_counts_as_a_change, a_quoted_command_is_text,
         hostile_package_json_never_stops_the_reader, hostile_files_of_every_kind_never_stop_the_reader,
         the_reading_says_what_it_could_not_read, hooks_outside_the_project_are_not_listed,
         nothing_outside_the_project_is_listed_or_opened, dirty_sees_a_change_with_size_and_time_restored,
         a_parse_that_fails_anyway_gives_its_default, a_secret_never_reaches_the_answer,
         a_command_keeps_what_it_needs_to_run, the_kits_own_secret_rules_are_read,
         history_and_configuration_from_outside_are_not_read, git_names_the_git_dir_that_was_checked,
         the_walk_never_looks_through_a_link, the_read_cap_holds, hashing_is_bounded, a_command_is_listed_once,
         no_carrier_lets_a_value_through, plain_commands_stay_runnable, the_word_filter_says_what_it_hides,
         the_reading_is_bounded_and_linear, names_and_paths_pass_the_word_filter, the_answer_says_what_it_cut,
         a_git_call_that_hangs_is_named, no_blob_passes_as_a_name]


def main():
    global ROOT, MODULE
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=ROOT)
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    ROOT = args.package.resolve()
    spec = importlib.util.spec_from_file_location("adopt_setup", str(ROOT / ".uak/bin/lib/setup.py"))
    MODULE = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(MODULE)
    failed = 0
    for test in TESTS:
        if args.case and test.__name__ not in args.case:
            continue
        tmp = tempfile.mkdtemp(prefix="uak-adopt-")
        started = time.monotonic()
        try:
            test(tmp)
            print("PASS %s (%.1fs)" % (test.__name__, time.monotonic() - started))
        except Exception as exc:  # noqa: BLE001
            failed += 1
            print("FAIL %s: %s: %s" % (test.__name__, type(exc).__name__, str(exc)[:2500]))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    print("ADOPT_READ_RESULT failed=%d" % failed)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
