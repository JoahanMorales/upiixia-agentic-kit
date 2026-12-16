#!/usr/bin/env python3
"""UAK-334: the one read-only reader of an existing project (lib/adopt_read.py) and the setup page's first screen that
now takes its facts from it. Four projects are built in throwaway folders (a Node monorepo, a Python project with pytest,
a Go project, one with no tests), each with three commits, a README, an agent file, its own CI file and an own hook; the
reader's answer for each is a fixed expected JSON. Real Git, no network, nothing of the project is ever run."""
import argparse
import hashlib
import importlib.util
import json
import os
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
    "version": 1, "commits": 3, "dirty": False,
    "modules": [
        {"path": "server/", "files": 3, "languages": ["javascript"], "stack": "express", "test": "cd server && npm test"},
        {"path": "web/", "files": 3, "languages": ["typescript", "javascript"], "stack": "vite", "test": "npm --prefix web test"}],
    "tests": [{"command": "cd server && npm test", "where": "server/", "source": "ci"},
              {"command": "npm --prefix web test", "where": "web/", "source": "script"}],
    "ci": [{"file": ".github/workflows/ci.yml", "kind": "github", "jobs": [
        {"id": "server-tests", "name": "Server tests", "run": ["npm ci", "npm test"]},
        {"id": "web", "name": "web", "run": ["npm ci", "npm run build --workspace web"]}]}],
    "hooks": {"manager": "", "hooks_path": None, "own": ["pre-commit"]},
    "agent_files": ["AGENTS.md"], "pr_template": ".github/pull_request_template.md",
    "shared": [".github/workflows/ci.yml", "package-lock.json"],
    "left_alone": ["coverage/", "dist/", "node_modules/"], "tools_missing": None,
    "remote": {"forge": "github", "slug": "acme/shop"}}


def python_project(tmp):
    return project(tmp, "api", {
        "pyproject.toml": "[project]\nname='api'\ndependencies=['fastapi']\n[tool.pytest.ini_options]\ntestpaths=['tests']\n",
        "app/main.py": "x\n", "app/models.py": "x\n", "tests/test_main.py": "x\n", ".gitlab-ci.yml": CI_PY, "CLAUDE.md": "c\n",
        ".gitignore": ".venv/\n",
    }, remote="git@gitlab.com:team/api.git", hook=("commit-msg",), extra={".venv/lib/x.py": "x\n"})


PY_EXPECTED = {
    "version": 1, "commits": 3, "dirty": False,
    "modules": [
        {"path": "app/", "files": 2, "languages": ["python"], "stack": "fastapi", "test": "pytest -q"},
        {"path": "tests/", "files": 1, "languages": ["python"], "stack": "fastapi", "test": "pytest -q"}],
    "tests": [{"command": "pytest -q", "where": ".", "source": "ci"}],
    "ci": [{"file": ".gitlab-ci.yml", "kind": "gitlab", "jobs": [
        {"id": "unit", "name": "unit", "run": ["pip install -e .", "pytest -q"]},
        {"id": "lint", "name": "lint", "run": ["ruff check ."]}]}],
    "hooks": {"manager": "", "hooks_path": None, "own": ["commit-msg"]},
    "agent_files": ["CLAUDE.md"], "pr_template": None, "shared": [".gitlab-ci.yml"], "left_alone": [".venv/"],
    "tools_missing": None, "remote": {"forge": "gitlab", "slug": "team/api"}}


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
    "version": 1, "commits": 3, "dirty": True,
    "modules": [
        {"path": "./", "files": 1, "languages": ["go"], "stack": "go", "test": "go test ./..."},
        {"path": "internal/", "files": 2, "languages": ["go"], "stack": "go", "test": "go test ./..."}],
    "tests": [{"command": "go test ./...", "where": ".", "source": "config"}],
    "ci": [{"file": "azure-pipelines.yml", "kind": "azure", "jobs": []}],
    "hooks": {"manager": "lefthook", "hooks_path": None, "own": ["pre-push"]},
    "agent_files": ["CLAUDE.md", ".cursor/rules/", ".github/copilot-instructions.md"], "pr_template": None,
    "shared": ["azure-pipelines.yml", "go.sum"], "left_alone": ["vendor/"], "tools_missing": None, "remote": None}


def plain_project(tmp):
    folder = project(tmp, "site", {
        "index.html": "<p>hi</p>\n", "site.js": "x\n", "assets/app.js": "x\n", "Jenkinsfile": "pipeline { sh 'echo build' }\n",
        "AGENTS.md": "a\n", ".githooks/pre-commit": "#!/bin/sh\n"}, remote="ssh://git@github.com/acme/site")
    git(folder, "config", "core.hooksPath", ".githooks")
    return folder


PLAIN_EXPECTED = {
    "version": 1, "commits": 3, "dirty": False,
    "modules": [{"path": "./", "files": 1, "languages": ["javascript"], "stack": "", "test": None},
                {"path": "assets/", "files": 1, "languages": ["javascript"], "stack": "", "test": None}],
    "tests": [], "ci": [{"file": "Jenkinsfile", "kind": "jenkins", "jobs": []}],
    "hooks": {"manager": "", "hooks_path": ".githooks", "own": ["pre-commit"]},
    "agent_files": ["AGENTS.md"], "pr_template": None, "shared": [".githooks/pre-commit"], "left_alone": [],
    "tools_missing": [], "remote": {"forge": "github", "slug": "acme/site"}}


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
    keys = ["version", "commits", "dirty", "modules", "tests", "ci", "hooks", "agent_files", "pr_template", "shared",
            "left_alone", "tools_missing", "remote"]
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
    assert found["tests"] == [{"command": "npm test", "where": ".", "source": "script"}], found["tests"]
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
    assert found["hooks"] == {"manager": "", "hooks_path": None, "own": ["pre-commit"]}, found["hooks"]
    _, found = run(plain_project(tmp))
    assert found["hooks"] == {"manager": "", "hooks_path": ".githooks", "own": ["pre-commit"]}, found["hooks"]
    for rel, text, manager in ((".husky/pre-commit", "x\n", "husky"), ("lefthook.yaml", "x: 1\n", "lefthook"),
                               (".pre-commit-config.yaml", "repos: []\n", "pre-commit")):
        folder = project(tmp, "m-" + manager, {rel: text}, hook=())
        _, found = run(folder)
        assert found["hooks"] == {"manager": manager, "hooks_path": None, "own": []}, (manager, found["hooks"])
    folder = project(tmp, "no-hooks", {"a.py": "x\n"}, hook=())
    _, found = run(folder)
    assert found["hooks"] == {"manager": "", "hooks_path": None, "own": []}, "a sample hook is no hook: %r" % found["hooks"]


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
    (outside / "pre-push").write_text("#!/bin/sh\n")
    git(folder, "config", "core.hooksPath", str(outside))
    text, found = run(folder)
    assert found["hooks"]["hooks_path"] == "(outside the project)" and found["hooks"]["own"] == ["pre-push"], found["hooks"]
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
    twin = Path(str(folder) + "-twin")
    shutil.copytree(str(folder), str(twin), symlinks=True)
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
    extra = Path(tmp) / "extra.config"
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
    # racy: same size, same time as the index recorded, but the index was written in that same tick
    past = 1000000000 * 1000000000 + 123456789
    os.utime(str(folder / "c.py"), ns=(past, past))
    git(folder, "update-index", "--refresh")
    (folder / "c.py").write_text("C\n")
    os.utime(str(folder / "c.py"), ns=(past, past))
    check(False, "a change Git cannot see either: size and time as recorded, the index written later")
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


TESTS = [the_reader_writes_nothing, workspace_folders_get_their_stack_and_test, the_ci_command_comes_first,
         own_hooks_and_managers_are_found, shared_files_follow_the_kits_list, no_absolute_path_is_printed,
         setup_page_answers_as_before, a_project_s_own_programs_never_run, process_filters_never_run,
         fsmonitor_never_runs, an_included_config_and_a_submodule_start_nothing, a_partial_clone_fetches_nothing,
         git_in_the_project_folder_is_not_run, the_callers_git_environment_is_not_used,
         a_repository_git_refuses_is_read_without_crash, a_link_out_of_the_project_is_not_followed,
         dirty_means_tracked_files_only, an_index_path_out_of_the_project_counts_as_a_change, a_quoted_command_is_text]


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
