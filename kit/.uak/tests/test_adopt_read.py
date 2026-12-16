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


def run(folder, package=None, path=None):
    env = dict(os.environ)
    if path is not None:
        env["PATH"] = path
    done = subprocess.run([sys.executable, str(reader(package)), str(folder)], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          env=env, timeout=60)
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


def a_project_s_own_programs_never_run(tmp):
    """A clean filter, a process filter and an fsmonitor of the project each would create a marker file."""
    marker = Path(tmp) / "markers"
    marker.mkdir()
    script = Path(tmp) / "touch_marker.py"
    script.write_text("import sys\nopen(sys.argv[1], 'w').close()\n" + "sys.stdin.read()\n" * 0)
    py = Path(sys.executable).as_posix()

    def command(name):
        return '"%s" "%s" "%s"' % (py, script.as_posix(), (marker / name).as_posix())

    folder = project(tmp, "hostile", {"a.py": "x\n"})
    put(folder, {".gitattributes": "a.py filter=evilprocess\nREADME.md filter=evilclean\n"})
    git(folder, "add", "-A")
    git(folder, "commit", "-q", "-m", "attributes")
    for key, value in (("filter.evilclean.clean", command("clean")), ("filter.evilprocess.process", command("process")),
                       ("core.fsmonitor", command("fsmonitor"))):
        git(folder, "config", key, value)

    def stale(path):
        for name in ("README.md", "a.py"):
            os.utime(str(Path(path) / name), (1000000000, 1000000000))  # the stat data no longer matches the index
        for item in marker.iterdir():
            item.unlink()

    twin = Path(tmp) / "hostile-twin"
    shutil.copytree(str(folder), str(twin))
    stale(twin)
    subprocess.run(["git", "-C", str(twin), "status", "--porcelain", "--untracked-files=no"], stdout=subprocess.PIPE,
                   stderr=subprocess.PIPE, timeout=60)
    assert sorted(p.name for p in marker.iterdir()) == ["clean", "fsmonitor", "process"], "the fixture is hostile: plain Git runs %r" % [p.name for p in marker.iterdir()]
    stale(folder)
    _, found = run(folder)
    assert not list(marker.iterdir()), "the reader started the project's own program: %r" % [p.name for p in marker.iterdir()]
    assert found["commits"] == 4 and found["dirty"] is False, found


def a_link_out_of_the_project_is_not_followed(tmp):
    outside = Path(tmp) / "outside.json"
    outside.write_text('{"scripts": {"test": "jest"}, "dependencies": {"next": "14"}}')
    folder = project(tmp, "linked", {"src/a.js": "x\n"})
    try:
        os.symlink(str(outside), str(folder / "package.json"))
        os.symlink(str(outside), str(folder / ".gitignore"))
    except (OSError, NotImplementedError):
        return  # no symbolic links here (Windows without the privilege)
    _, found = run(folder)
    assert found["tests"] == [] and all(m["stack"] == "" for m in found["modules"]), "a link was read: %r" % found["tests"]


def dirty_means_tracked_files_only(tmp):
    folder = project(tmp, "d", {"a.py": "x\n"})
    put(folder, {"untracked.txt": "u\n"})
    assert run(folder)[1]["dirty"] is False, "an untracked file is not a change to a tracked file"
    put(folder, {"a.py": "changed\n"})
    assert run(folder)[1]["dirty"] is True, "a tracked file changed"
    git(folder, "add", "a.py")
    assert run(folder)[1]["dirty"] is True, "a staged change"
    git(folder, "commit", "-q", "-m", "x")
    assert run(folder)[1]["dirty"] is False


def a_quoted_command_is_text(tmp):
    folder = project(tmp, "quoted", {"a.js": "x\n", ".github/workflows/t.yml":
                                     "jobs:\n  t:\n    steps:\n      - run: echo \"cd server && npm test now\"\n"
                                     "      - run: echo 'pytest' ; echo done\n"})
    _, found = run(folder)
    assert found["tests"] == [], "text inside quotes is no command: %r" % found["tests"]


TESTS = [the_reader_writes_nothing, workspace_folders_get_their_stack_and_test, the_ci_command_comes_first,
         own_hooks_and_managers_are_found, shared_files_follow_the_kits_list, no_absolute_path_is_printed,
         setup_page_answers_as_before, a_project_s_own_programs_never_run,
         a_link_out_of_the_project_is_not_followed, dirty_means_tracked_files_only, a_quoted_command_is_text]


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
