#!/usr/bin/env python3
"""UAK-334: what an existing project already has. One reader, read-only, the same answer for the setup page's first
screen and for every step of putting the kit in a project that is already there (UAK-335 to UAK-338 build on it).

    python3 .uak/bin/lib/adopt_read.py ROOT      prints ONE JSON object on stdout and writes nothing

It never writes to ROOT (not a file, not `.git`), never runs a project's own code (no hook, no test, no package script,
no program the project's Git configuration names), never reads through a symbolic link (no part of a path it reads
may be one), never uses the network, and reads no file larger than 256 KB as text (`dirty` hashes a tracked file of up
to 16 MB as bytes). The CI files are read line by line, with no YAML library.

WHY GIT CANNOT RUN THE PROJECT'S CODE HERE (safe by construction, not by a list of names). Git starts programs the
repository's configuration names in a few places: a clean, smudge or process filter when it reads a work-tree file's
content (`status`, `diff`, `add`, `checkout`), an fsmonitor when it reads the index, a hook, an external diff, a pager,
and a fetch (upload-pack, ssh, credential helper) when an object of a partial clone is missing. Emptying each by its
name cannot be made safe: a filter's name can hold "=", which `-c` splits on, and the next Git release may add a
program. So the reader only runs Git commands that never read a work-tree file's content: `rev-parse`, `remote`,
`config --get`/`--list`, `rev-list --count --missing=allow-any` (commits only; --missing turns lazy fetching off),
`ls-files --stage --debug` (what the index records: object, mode, size, modification time) and `ls-tree -r HEAD`
(trees only, and never in a partial clone, where a missing tree would be fetched). None of them runs a filter, a hook,
a pager, an alias or an external diff, whatever the project's configuration says; the one program left, the fsmonitor
of the index, has a fixed key (`-c core.fsmonitor=`, empty = off on every Git version) that no name can mis-split.
`dirty` is then decided in Python by comparing what the index recorded with lstat (see the contract). Git itself is
the first git on PATH that is not inside ROOT (a bare "git" may be looked up in the current folder, which may be
the project), and runs with no GIT_* variable of the caller's environment (GIT_DIR, GIT_INDEX_FILE,
GIT_CONFIG_* would point it at another repository or add configuration). A repository Git refuses (ownership,
safe.directory) or cannot read is "not a repository": its messages go nowhere.

Every path in the answer is relative to ROOT and written with "/"; no absolute path, user name or e-mail
address is printed (a remote is reduced to `forge` and `slug`; a hooks folder outside ROOT is named "(outside the
project)"). Exit 2 and a message on stderr when ROOT is not a folder.

THE CONTRACT (keys in this order; a key never goes missing, an unknown thing is "", null or []):

  version      1
  commits      number of commits on HEAD (0: not a repository Git opens here, no commit yet, or Git cannot count them)
  dirty        true when a tracked file has uncommitted changes, decided with no Git command that reads a work-tree
               file: the index differs from HEAD's tree (a staged change, a conflict, a file added to or removed from
               the index; not compared in a partial clone, nor when HEAD's tree cannot be read), or a tracked file is
               gone, is no longer a file (a folder, a link to a folder on its way), changed its executable bit (where
               Git tracks it), or has a size or modification time other than the index recorded (or one Git would
               not trust: "racy") and its bytes, hashed as Git hashes a blob with NO filter or line-ending conversion,
               are not the index's object (a file over 16 MB is not hashed and counts as changed). Untracked files,
               submodules and files marked skip-worktree or assume-unchanged do not count. False when ROOT is not a
               repository or Git cannot list its index. A file a filter or autocrlf rewrites, touched since the index
               was written, can read true where `git status` says clean.
  modules      one per top-level folder, and per workspace folder (package.json "workspaces", pnpm-workspace.yaml), that
               holds code; sorted by path. A folder that holds no code (docs/) is not a module. The root itself is the
               module "./" only when code files sit directly in it. Each:
                 path       "server/" (ends in "/"; "./" is the root)
                 files      how many code files it holds (a known code extension; at most 50000 files are read in all)
                 languages  the languages of those files, most files first, then by name:
                            javascript typescript python go rust java kotlin ruby php csharp swift c cpp vue svelte
                 stack      express, vite, nextjs, fastapi, django, go, spring-boot, expo or "" (from the folder's own
                            package.json dependencies, pyproject/requirements, go.mod, pom.xml, build.gradle; a folder
                            with no manifest of its own takes the root's)
                 test       the command, typed from the root, that tests this module, or null: the first entry of
                            `tests` whose `where` is this folder (a folder with no manifest of its own: the first one
                            whose `where` is ".")
  tests        every test command found, best first: those the CI runs (source "ci"), then package scripts and a
               Makefile `test:` (source "script"), then configuration (pytest.ini, [tool.pytest], go.mod, Cargo.toml,
               pom.xml, build.gradle: source "config"). Each:
                 command    typed from the root: `npm test`, `cd server && npm test`, `npm --prefix web test`,
                            `pnpm --dir web test`, `pytest api`, `go -C svc test ./...`, `make -C x test`
                 where      the folder it works in ("." for the root, "server/" otherwise)
                 source     "ci", "script" or "config"
               A CI command is listed when one of its `&&`, `;` or `|` parts is npm/pnpm test, pytest, go test, cargo
               test, mvn test, gradle test or make test. A script or config of the same tool in the same folder as a CI
               command is not listed twice: the CI's wins. A package.json "test" of "no test specified" is no test.
  ci           the CI files, GitHub workflows first, then gitlab, circleci, jenkins, azure. Each:
                 file   path of the file
                 kind   github, gitlab, circleci, azure or jenkins
                 jobs   for github and gitlab: [{"id", "name" (the id when the file gives none), "run": [the `run:` or
                        `script:` lines, in order, a block's lines one by one]}]; [] for the others (their lines are
                        still searched for test commands)
  hooks        manager    husky, lefthook, pre-commit or ""
               hooks_path the set core.hooksPath (relative to ROOT), or null
               own        names of the non-sample hook files in the folder Git runs hooks from, sorted ([] for none)
  agent_files  those of AGENTS.md CLAUDE.md .claude/settings.json .claude/CLAUDE.md GEMINI.md .cursor/rules/
               .github/copilot-instructions.md that exist, in that order
  pr_template  path of the pull request template, or null
  shared       the files that match the kit's shared resources (UAK_SHARED_RES, read from lib/config.sh next to this
               file; a copy below when that file is missing): lock files, workflows, migrations; sorted
  left_alone   node_modules/ dist/ build/ vendor/ .venv/ wherever they exist (never read), and the folders the root
               .gitignore names that exist; sorted
  tools_missing  the first word of every test command that is not on PATH, sorted
  remote       {"forge": github|gitlab|azure|bitbucket|other, "slug": "owner/repo"} of `origin` (else the first
               remote), or null (no remote, or one that is a path on this machine)
"""
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
from pathlib import Path

VERSION = 1
MAX_FILE = 262144
MAX_FILES = 50000
# The copy of UAK_SHARED_RES of lib/config.sh, used only when that file is not next to this one.
SHARED_RES = ('/contracts/ /types/ /shared-types/ /migrations/ /db/migration/ /gradle.lockfile/ /.github/workflows/ '
              '/.gitlab-ci.yml/ /azure-pipelines.yml/ /package-lock.json/ /pnpm-lock.yaml/ .lock/ .lockb/ /go.sum/ '
              '/.uak/bin/smoke/ /.uak/bin/smoke-project/ /.uak/bin/.smoke-project.provenance/ /.uak/bin/secret-scan/ '
              '/.uak/bin/uak/ /.uak/bin/lib/ /.uak/bin/uak-coordination/ /.githooks/ /hackathon.md/ /.uak/project.md/')
ALWAYS_LEFT = ("node_modules", "dist", "build", "vendor", ".venv")
LANGUAGES = {".js": "javascript", ".mjs": "javascript", ".cjs": "javascript", ".jsx": "javascript",
             ".ts": "typescript", ".tsx": "typescript", ".mts": "typescript", ".cts": "typescript", ".py": "python",
             ".go": "go", ".rs": "rust", ".java": "java", ".kt": "kotlin", ".kts": "kotlin", ".rb": "ruby",
             ".php": "php", ".cs": "csharp", ".swift": "swift", ".c": "c", ".h": "c", ".cc": "cpp", ".cpp": "cpp",
             ".hpp": "cpp", ".vue": "vue", ".svelte": "svelte"}
AGENT_FILES = ("AGENTS.md", "CLAUDE.md", ".claude/settings.json", ".claude/CLAUDE.md", "GEMINI.md", ".cursor/rules/",
               ".github/copilot-instructions.md")
TEST_COMMAND = re.compile(
    r"(?:(?:npm|pnpm)\s+(?:(?:--prefix\s+\S+|--dir\s+\S+|--filter\s+\S+|-C\s+\S+|-\S+)\s+)*(?:run\s+)?test"
    r"|(?:python3?\s+-m\s+)?pytest"
    r"|go\s+test"
    r"|cargo\s+test"
    r"|(?:\./)?mvnw?\s+(?:\S+\s+)*?test"
    r"|(?:\./)?gradlew?\s+(?:\S+\s+)*?test"
    r"|make\s+(?:\S+\s+)*?test)(?=\s|$)")
GITLAB_RESERVED = ("stages", "variables", "default", "include", "workflow", "image", "services", "cache", "before_script",
                   "after_script")
SOURCE_RANK = {"ci": 0, "script": 1, "config": 2}


def _plain(root, rel, kind):
    """True when ROOT/rel is a `kind` ("file" or "dir") reached with no symbolic link on the way: not the last part,
    and not a folder before it (a linked folder would let a file outside ROOT be read). lstat says "link" for a link,
    which is neither a folder to go through nor a file or folder to answer with."""
    parts = rel.split("/") if rel else []
    path, info = root, None
    for part in parts:
        if part in ("", ".", ".."):
            return False
        if info is not None and not stat.S_ISDIR(info.st_mode):
            return False
        path = os.path.join(path, part)
        try:
            info = os.lstat(path)
        except (OSError, ValueError):
            return False
    if info is None:
        return kind == "dir" and os.path.isdir(root)
    return stat.S_ISREG(info.st_mode) if kind == "file" else stat.S_ISDIR(info.st_mode)


def _read(root, rel):
    """The text of a regular file inside ROOT reached with no link, or ""."""
    try:
        if not _plain(root, rel, "file"):
            return ""
        with open(os.path.join(root, *rel.split("/")), "rb") as handle:
            return handle.read(MAX_FILE).decode("utf-8", "replace")
    except (OSError, ValueError):
        return ""


def _is_dir(root, rel):
    return _plain(root, rel, "dir")


def _is_file(root, rel):
    return _plain(root, rel, "file")


_PROGRAM = {}


def _git_program(root):
    """The absolute path of the first git on PATH that is not inside ROOT (links resolved). A bare "git" would be
    looked up in the current folder too (first, on Windows; through a PATH entry "" or "." elsewhere), and the current
    folder may be the project, which could hold a program named git; a PATH folder may also lie inside the project."""
    if root not in _PROGRAM:
        _PROGRAM[root] = None
        name = "git.exe" if os.name == "nt" else "git"
        for folder in os.environ.get("PATH", "").split(os.pathsep):
            path = os.path.abspath(os.path.join(folder.strip().strip('"'), name))
            if os.path.isfile(path) and os.access(path, os.X_OK) and _inside(root, path) is None:
                _PROGRAM[root] = path
                break
    return _PROGRAM[root]


def _git(root, *args):
    """(returncode, stdout bytes) of one Git command in ROOT; (1, b"") when Git cannot be run. Only the commands the
    module docstring names are used. The caller's GIT_* variables are dropped; `-c core.fsmonitor=` keeps the index's
    fsmonitor program from starting (the only program those commands could start)."""
    program = _git_program(root)
    if not program:
        return 1, b""
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
    try:
        done = subprocess.run([program, "-C", root, "-c", "core.fsmonitor="] + list(args), stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env, timeout=30)
        return done.returncode, done.stdout
    except (OSError, subprocess.SubprocessError, ValueError):
        return 1, b""


def _git_text(root, *args):
    code, out = _git(root, *args)
    return code, out.decode("utf-8", "replace")


def _promisor(root):
    """True when Git could fetch a missing object here (a partial clone: extensions.partialClone or a
    remote.NAME.promisor key, whatever its value), or when the configuration cannot be listed."""
    code, out = _git(root, "config", "-z", "--list")
    if code:
        return True
    for item in out.split(b"\0"):
        key = item.split(b"\n", 1)[0].lower()
        if key == b"extensions.partialclone" or (key.startswith(b"remote.") and key.endswith(b".promisor")):
            return True
    return False


MAX_HASH = 16 * 1024 * 1024


def _index(listed):
    """The entries of `git ls-files -z --stage -v --debug`: [(tag, mode, oid, stage, path, mtime, size)] with path as
    bytes and mtime as (seconds, nanoseconds); None when the output is not in that shape."""
    out, at = [], 0
    while at < len(listed):
        end = listed.find(b"\0", at)
        if end < 0:
            return None
        head, at = listed[at:end], end + 1
        lines = []
        while listed.startswith(b"  ", at):  # the debug lines; the next entry starts with its tag, never a space
            stop = listed.find(b"\n", at)
            if stop < 0:
                return None
            lines.append(listed[at:stop].decode("ascii", "replace"))
            at = stop + 1
        found = re.match(rb"(\S+) ([0-7]+) ([0-9a-f]+) ([0-3])\t(.+)$", head, re.S)
        mtime = next((m for m in (re.match(r"\s*mtime: (\d+):(\d+)$", l) for l in lines) if m), None)
        size = next((m for m in (re.match(r"\s*size: (\d+)(\s|$)", l) for l in lines) if m), None)
        if not (found and mtime and size):
            return None
        out.append((found.group(1).decode("ascii", "replace"), int(found.group(2), 8), found.group(3).decode("ascii"),
                    int(found.group(4)), found.group(5), (int(mtime.group(1)), int(mtime.group(2))), int(size.group(1))))
    return out


def _blob_id(data, length):
    digest = hashlib.sha256() if length == 64 else hashlib.sha1()
    digest.update(b"blob %d\0" % len(data))
    digest.update(data)
    return digest.hexdigest()


def _same_bytes(path, info, oid):
    """True when the file (or link) at `path` hashes, as a Git blob with no filter, to `oid`."""
    try:
        if stat.S_ISLNK(info.st_mode):
            data = os.readlink(path)
        else:
            with open(path, "rb") as handle:
                data = handle.read(MAX_HASH + 1)
            if len(data) > MAX_HASH:
                return False  # not hashed: it counts as changed
    except (OSError, ValueError):
        return False
    return _blob_id(data, len(oid)) == oid


def _dirty(root, commits):
    """The contract's `dirty`, from the index as Git lists it and lstat; Git never reads a work-tree file here."""
    code, listed = _git(root, "ls-files", "-z", "--stage", "-v", "--debug")
    entries = _index(listed) if code == 0 else None
    if entries is None:
        return False
    if not _promisor(root):
        code, tree = _git(root, "ls-tree", "-r", "-z", "--full-tree", "HEAD") if commits else (1, b"")
        if code and not commits and _git(root, "rev-parse", "-q", "--verify", "HEAD")[0]:
            code, tree = 0, b""  # no commit yet: HEAD's tree is empty
        if code == 0:
            head = {}
            for item in tree.split(b"\0"):
                meta, _, path = item.partition(b"\t")
                fields = meta.split(b" ")
                if path and len(fields) == 3 and fields[0] != b"160000":
                    head[path] = (int(fields[0], 8), fields[2].decode("ascii", "replace"))
            index = dict((path, (mode, oid)) for _, mode, oid, _, path, _, _ in entries if mode != 0o160000)
            if index != head:
                return True
    trust_x = os.name != "nt" and _git_text(root, "config", "--bool", "--get", "core.filemode")[1].strip() != "false"
    code, where = _git_text(root, "rev-parse", "--git-path", "index")
    try:
        written = os.stat(os.path.join(root, where.strip())).st_mtime_ns if code == 0 and where.strip() else None
    except (OSError, ValueError):
        written = None
    base, folders, unsure = os.path.normpath(os.fsencode(root)), {}, []
    for tag, mode, oid, _, rel, (sec, nsec), size in entries:
        if mode == 0o160000 or tag[:1] == "S" or tag[:1].islower():
            continue  # a submodule, skip-worktree, assume-unchanged
        parts = rel.split(b"/")
        path = os.path.join(base, *parts)
        try:  # an index path that leads out of ROOT ("..", or a backslash or drive on Windows) counts as a change
            inside = os.path.commonpath([base, os.path.normpath(path)]) == base
        except ValueError:
            inside = False
        if not inside:
            return True
        for depth in range(1, len(parts)):
            folder = b"/".join(parts[:depth])
            if folder not in folders:
                try:
                    folders[folder] = stat.S_ISDIR(os.lstat(os.path.join(base, *parts[:depth])).st_mode)
                except (OSError, ValueError):
                    folders[folder] = False
            if not folders[folder]:
                return True  # gone, or a link on the way: Git does not follow it either
        try:
            info = os.lstat(path)
        except (OSError, ValueError):
            return True
        if mode == 0o120000:
            if not (stat.S_ISLNK(info.st_mode) or stat.S_ISREG(info.st_mode)):
                return True
        elif not stat.S_ISREG(info.st_mode) or (trust_x and bool(info.st_mode & stat.S_IXUSR) != bool(mode & 0o100)):
            return True
        now_sec, now_nsec = divmod(info.st_mtime_ns, 1000000000)
        same = (info.st_size & 0xFFFFFFFF) == size and (now_sec & 0xFFFFFFFF) == sec and (nsec == 0 or now_nsec == nsec)
        if same and written is not None:  # "racy": changed in the same tick the index was written (Git's rule)
            index_sec, index_nsec = divmod(written, 1000000000)
            same = (index_sec, index_nsec) > (sec, nsec) if nsec else index_sec > sec
        if not same:
            unsure.append((path, info, oid))
    return any(not _same_bytes(path, info, oid) for path, info, oid in unsure)


def _indent(line):
    return len(line) - len(line.lstrip(" "))


def _value(text):
    """A YAML scalar written on one line: quotes removed, a trailing comment cut."""
    text = text.strip()
    if text[:1] in ("'", '"'):
        end = text.find(text[0], 1)
        if end > 0:
            return text[1:end]
    cut = re.search(r"\s#", text)
    return (text[:cut.start()] if cut else text).strip()


def _block(lines, start, parent):
    """The lines of a block scalar that begins after lines[start] (a `|` or `>` header at indent `parent`):
    ([text of each non-empty, non-comment line], index of the first line after the block)."""
    out, k = [], start + 1
    while k < len(lines):
        raw = lines[k]
        if raw.strip() and _indent(raw) <= parent:
            break
        text = raw.strip()
        if text and not text.startswith("#"):
            out.append(text)
        k += 1
    return out, k


def _is_header(value):
    return re.match(r"[|>][+-]?\d?\s*(#.*)?$", value) is not None


def _split(line):
    """The parts of a shell line between `&&`, `||`, `;` and `|` that are outside quotes: a command inside a quoted
    string (`echo "cd server && npm test"`) is text, not a command."""
    parts, now, quote, i = [], "", "", 0
    while i < len(line):
        ch = line[i]
        if quote:
            now += ch
            quote = "" if ch == quote else quote
        elif ch in "'\"":
            quote = ch
            now += ch
        elif ch in ";|" or line.startswith("&&", i):
            parts.append(now)
            now = ""
            i += 1 if line.startswith(("&&", "||"), i) else 0
        else:
            now += ch
        i += 1
    parts.append(now)
    return parts


def _tests_in(line, cur):
    """(commands, folder): the test commands of one shell line, and the folder a `cd` left us in. `cur` is "" or a
    relative folder; a command found after `cd server &&` is written `cd server && npm test`."""
    found = []
    for part in _split(line):
        part = part.strip()
        if not part:
            continue
        move = re.match(r"cd\s+(\S+)$", part)
        if move:
            folder = move.group(1).strip("'\"")
            while folder.startswith("./"):
                folder = folder[2:]
            folder = folder.rstrip("/")
            cur = "" if folder in ("", ".") or folder.startswith(("/", "~", "$")) or ".." in folder.split("/") else folder
            continue
        bare = re.sub(r"^(?:[A-Za-z_][A-Za-z0-9_]*=\S*\s+)+", "", part)
        if TEST_COMMAND.match(bare):
            found.append((("cd %s && " % cur if cur else "") + part, cur))
    return found, cur


def _github(text):
    """[(id, name, [run lines], [(command, folder)])] of one workflow file."""
    lines = text.splitlines()
    start = next((i for i, raw in enumerate(lines) if re.match(r"jobs:\s*(#.*)?$", raw)), None)
    if start is None:
        return []
    bodies, job_indent = [], None
    for raw in lines[start + 1:]:
        text_ = raw.strip()
        if not text_ or text_.startswith("#"):
            continue
        ind = _indent(raw)
        if ind == 0:
            break
        job_indent = ind if job_indent is None else job_indent
        head = re.match(r"([\"']?)([\w.\-]+)\1\s*:\s*(#.*)?$", text_) if ind == job_indent else None
        if head:
            bodies.append((head.group(2), []))
        elif bodies:
            bodies[-1][1].append(raw)
    jobs = []
    for job_id, body in bodies:
        field = min([_indent(r) for r in body if r.strip() and not r.strip().startswith("#")] or [0])
        name, run, tests, k = "", [], [], 0
        while k < len(body):
            raw = body[k]
            ind, text_ = _indent(raw), raw.strip()
            if ind == field and text_.startswith("name:"):
                name = _value(text_[5:])
            if ind == field and re.match(r"steps:\s*(#.*)?$", text_):
                steps = []
                k += 1
                step_indent = None
                while k < len(body):
                    raw = body[k]
                    text_ = raw.strip()
                    if not text_ or text_.startswith("#"):
                        k += 1
                        continue
                    ind = _indent(raw)
                    step_indent = ind if step_indent is None else step_indent
                    if ind < step_indent or (ind == step_indent and not text_.startswith("-")):
                        break
                    if ind == step_indent and text_.startswith("-"):
                        steps.append([])
                    if steps:
                        steps[-1].append(raw)
                    k += 1
                for step in steps:
                    _step(step, run, tests)
                continue
            k += 1
        jobs.append((job_id, name or job_id, run, tests))
    return jobs


def _step(step, run, tests):
    """One step of a workflow job: its `run:` lines are added to `run`, the test commands in them to `tests`."""
    first = re.sub(r"^(\s*)-\s+", lambda m: m.group(1) + "  ", step[0], count=1)
    lines = [first] + step[1:]
    keys = min(_indent(r) for r in lines if r.strip())
    folder = ""
    for raw in lines:
        match = re.match(r"working-directory:\s*(.*)$", raw.strip())
        if match and _indent(raw) == keys:
            folder = _value(match.group(1))
            while folder.startswith("./"):
                folder = folder[2:]
            folder = "" if folder in ("", ".") or folder.startswith(("/", "~", "$")) or ".." in folder.split("/") else folder.rstrip("/")
    k = 0
    cur = folder
    while k < len(lines):
        raw = lines[k]
        match = re.match(r"run:\s*(.*)$", raw.strip())
        if match and _indent(raw) == keys:
            value = match.group(1)
            if _is_header(value):
                got, k = _block(lines, k, keys)
            else:
                got, k = ([_value(value)] if _value(value) else []), k + 1
            for text_ in got:
                run.append(text_)
                found, cur = _tests_in(text_, cur)
                tests.extend(found)
            continue
        k += 1


def _gitlab(text):
    lines = text.splitlines()
    jobs, k = [], 0
    while k < len(lines):
        head = re.match(r"([\w.\-]+):\s*(#.*)?$", lines[k])
        k += 1
        if not head:
            continue
        body = []
        while k < len(lines) and (not lines[k].strip() or lines[k].strip().startswith("#") or _indent(lines[k]) > 0):
            body.append(lines[k])
            k += 1
        job_id = head.group(1)
        if job_id in GITLAB_RESERVED or job_id.startswith("."):
            continue
        field = min([_indent(r) for r in body if r.strip() and not r.strip().startswith("#")] or [0])
        run, tests, j = [], [], 0
        while j < len(body):
            raw = body[j]
            match = re.match(r"script:\s*(.*)$", raw.strip())
            if not match or _indent(raw) != field:
                j += 1
                continue
            value = match.group(1)
            got, cur = [], ""
            if value and not value.startswith("#"):
                got.append(_value(value))
            j += 1
            while j < len(body):
                raw = body[j]
                text_ = raw.strip()
                if not text_ or text_.startswith("#"):
                    j += 1
                    continue
                ind = _indent(raw)
                if not (ind > field or (ind == field and text_.startswith("- "))):
                    break
                if text_.startswith("- "):
                    item = text_[2:].strip()
                    if _is_header(item):
                        extra, j = _block(body, j, ind)
                        got.extend(extra)
                        continue
                    got.append(_value(item))
                j += 1
            for text_ in got:
                if text_:
                    run.append(text_)
                    found, cur = _tests_in(text_, cur)
                    tests.extend(found)
            break
        if run:
            jobs.append((job_id, job_id, run, tests))
    return jobs


def _loose(text):
    """The test commands of a CI file read line by line, with no structure (circleci, azure, jenkins)."""
    out = []
    for raw in text.splitlines():
        line = re.sub(r"^\s*-?\s*", "", raw)
        line = re.sub(r"^(?:run|command|script|bash|sh|bat)\s*:?\s+", "", line)
        found, _ = _tests_in(line.strip("'\" "), "")
        out.extend(found)
    return out


def _ci(root):
    """([ci entries], [(command, folder)] the CI runs)."""
    entries, tests = [], []

    def add(rel, kind, parsed, loose=None):
        jobs = []
        for job_id, name, run, found in parsed:
            jobs.append({"id": job_id, "name": name, "run": run})
            tests.extend(found)
        for found in loose or []:
            tests.append(found)
        entries.append({"file": rel, "kind": kind, "jobs": jobs})

    folder = os.path.join(root, ".github", "workflows")
    if _is_dir(root, ".github/workflows"):
        try:
            names = sorted(n for n in os.listdir(folder) if n.endswith((".yml", ".yaml")))
        except OSError:
            names = []
        for name in names:
            if _is_file(root, ".github/workflows/" + name):
                add(".github/workflows/" + name, "github", _github(_read(root, ".github/workflows/" + name)))
    for rel, kind, parser in ((".gitlab-ci.yml", "gitlab", _gitlab), (".circleci/config.yml", "circleci", None),
                              ("Jenkinsfile", "jenkins", None), ("azure-pipelines.yml", "azure", None)):
        if _is_file(root, rel):
            text = _read(root, rel)
            add(rel, kind, parser(text) if parser else [], None if parser else _loose(text))
    return entries, tests


def _walk(root, ignored):
    """(files, left_alone): every file below ROOT as a relative "/" path, without .git and without the folders left
    alone; links are never followed."""
    files, left = [], set()
    for here, dirs, names in os.walk(root, followlinks=False):
        rel = os.path.relpath(here, root).replace(os.sep, "/")
        rel = "" if rel == "." else rel
        keep = []
        for name in sorted(dirs):
            path = (rel + "/" + name) if rel else name
            if name == ".git" and not rel:
                continue
            if os.path.islink(os.path.join(here, name)):
                continue
            if name in ALWAYS_LEFT or path in ignored:
                left.add(path + "/")
            else:
                keep.append(name)
        dirs[:] = keep
        for name in sorted(names):
            if not os.path.islink(os.path.join(here, name)) and os.path.isfile(os.path.join(here, name)):
                files.append((rel + "/" + name) if rel else name)
        if len(files) >= MAX_FILES:
            break
    return files[:MAX_FILES], left


def _gitignored(root):
    """The folders of ROOT that its .gitignore names with a plain name or path (no pattern characters)."""
    out = set()
    for raw in _read(root, ".gitignore").splitlines():
        line = raw.strip()
        if not line or line.startswith(("#", "!")) or re.search(r"[*?\[\\]", line):
            continue
        line = line.strip("/")
        if line and ".." not in line.split("/") and _is_dir(root, line):
            out.add(line)
    return out


def _shared_patterns():
    here = Path(__file__).resolve().with_name("config.sh")
    try:
        found = re.search(r"(?m)^UAK_SHARED_RES='([^'\n]*)'", here.read_text(encoding="utf-8", errors="replace"))
    except OSError:
        found = None
    return (found.group(1) if found else SHARED_RES).split()


def _workspaces(root):
    """The folders a package.json "workspaces" or a pnpm-workspace.yaml names, as relative paths."""
    patterns = []
    try:
        data = json.loads(_read(root, "package.json") or "{}")
        spaces = data.get("workspaces") if isinstance(data, dict) else None
        if isinstance(spaces, dict):
            spaces = spaces.get("packages")
        patterns += [p for p in spaces if isinstance(p, str)] if isinstance(spaces, list) else []
    except ValueError:
        pass
    inside = False
    for raw in _read(root, "pnpm-workspace.yaml").splitlines():
        if re.match(r"packages:\s*(#.*)?$", raw):
            inside = True
        elif inside and raw.strip().startswith("- "):
            patterns.append(_value(raw.strip()[2:]))
        elif inside and raw.strip() and not raw.strip().startswith("#") and not raw[:1].isspace():
            inside = False
    out = []
    for pattern in patterns:
        pattern = pattern.strip().strip("/")
        if not pattern or pattern.startswith(("!", "/")) or ".." in pattern.split("/") or "**" in pattern:
            continue
        if pattern.endswith("/*") and "*" not in pattern[:-2]:
            base = pattern[:-2]
            try:
                names = sorted(os.listdir(os.path.join(root, *base.split("/")))) if _is_dir(root, base) else []
            except OSError:
                continue
            out += [base + "/" + n for n in names if _is_dir(root, base + "/" + n)]
        elif "*" not in pattern and _is_dir(root, pattern):
            out.append(pattern)
    return out


def _manifest(root, rel, package_manager):
    """What one folder's own files say: (has a manifest, stack, [(kind, source)] of its test)."""
    def text(name):
        return _read(root, (rel + "/" + name) if rel else name)

    def has(name):
        return _is_file(root, (rel + "/" + name) if rel else name)

    package, build = text("package.json"), text("pom.xml") + text("build.gradle") + text("build.gradle.kts")
    python = (text("pyproject.toml") + text("requirements.txt") + text("setup.cfg")).lower()
    try:
        data = json.loads(package) if package else None
    except ValueError:
        data = None
    data = data if isinstance(data, dict) else {}
    deps = {}
    for key in ("dependencies", "devDependencies"):
        if isinstance(data.get(key), dict):
            deps.update(data[key])
    scripts = data.get("scripts") if isinstance(data.get("scripts"), dict) else {}
    script = scripts.get("test")
    folder = (rel + "/") if rel else ""
    tests_dir = os.path.join(root, *(folder + "tests").split("/")) if folder else os.path.join(root, "tests")
    py_tests = False
    if _is_dir(root, folder + "tests"):
        try:
            py_tests = any(n.startswith("test_") and n.endswith(".py") for n in os.listdir(tests_dir))
        except OSError:
            pass
    test = []
    if isinstance(script, str) and script.strip() and "no test specified" not in script:
        test.append(("node", "script"))
    elif "pytest" in python or has("pytest.ini") or has("tox.ini") or py_tests:
        test.append(("pytest", "config"))
    elif has("go.mod"):
        test.append(("go", "config"))
    elif has("Cargo.toml"):
        test.append(("cargo", "config"))
    elif has("pom.xml"):
        test.append(("mvn", "config"))
    elif has("build.gradle") or has("build.gradle.kts"):
        test.append(("gradle", "config"))
    elif re.search(r"(?m)^test:", text("Makefile")):
        test.append(("make", "script"))
    if "expo" in deps:
        stack = "expo"
    elif "next" in deps:
        stack = "nextjs"
    elif has("go.mod"):
        stack = "go"
    elif has("manage.py") or "django" in python:
        stack = "django"
    elif "spring" in build.lower():
        stack = "spring-boot"
    elif "fastapi" in python:
        stack = "fastapi"
    elif "express" in deps:
        stack = "express"
    elif "vite" in deps:
        stack = "vite"
    else:
        stack = ""
    own = bool(package or python or build or test or has("go.mod") or has("Cargo.toml") or has("Makefile") or has("manage.py"))
    return own, stack, test


def _quote(path):
    return path if re.fullmatch(r"[\w./@+-]+", path) else "'" + path.replace("'", "'\\''") + "'"


def _command(kind, rel, package_manager):
    where = _quote(rel) if rel else ""
    if kind == "node":
        if not rel:
            return package_manager + " test"
        return ("pnpm --dir %s test" if package_manager == "pnpm" else "npm --prefix %s test") % where
    table = {"pytest": ("pytest", "pytest %s"), "go": ("go test ./...", "go -C %s test ./..."),
             "cargo": ("cargo test", "cargo test --manifest-path " + (where + "/Cargo.toml")),
             "mvn": ("mvn test", "mvn -f " + (where + "/pom.xml") + " test"),
             "gradle": ("gradle test", "gradle -p %s test"), "make": ("make test", "make -C %s test")}
    root_form, folder_form = table[kind]
    return root_form if not rel else (folder_form % where if "%s" in folder_form else folder_form)


def _family(command):
    """The tool a test command runs (the key two commands of one folder are the same test by)."""
    bare = re.sub(r"^cd\s+\S+\s*&&\s*", "", command)
    bare = re.sub(r"^(?:[A-Za-z_][A-Za-z0-9_]*=\S*\s+)+", "", bare)
    word = bare.split()[0] if bare.split() else ""
    word = word.replace("./", "", 1) if word.startswith("./") else word
    return {"npm": "node", "pnpm": "node", "python": "pytest", "python3": "pytest", "mvnw": "mvn",
            "gradlew": "gradle"}.get(word, word)


def _first_word(command):
    bare = command
    while True:
        moved = re.sub(r"^cd\s+\S+\s*&&\s*", "", bare)
        moved = re.sub(r"^(?:[A-Za-z_][A-Za-z0-9_]*=\S*\s+)+", "", moved)
        if moved == bare:
            break
        bare = moved
    words = bare.split()
    return words[0] if words else ""


def _modules(root, files):
    """Each folder that holds code, as (path, [code files]); the root as "" when code sits directly in it."""
    held = {}
    for rel in files:
        ext = os.path.splitext(rel)[1].lower()
        if ext not in LANGUAGES:
            continue
        top = rel.split("/")[0] if "/" in rel else ""
        if top.startswith("."):
            continue
        held.setdefault(top, []).append(rel)
    return held


def _remote(root):
    code, names = _git_text(root, "remote")
    names = names.split()
    if code or not names:
        return None
    code, url = _git_text(root, "config", "--get", "remote.%s.url" % ("origin" if "origin" in names else names[0]))
    url = url.strip()
    found = re.match(r"^[A-Za-z][A-Za-z0-9+.-]*://(?:[^@/]*@)?([^/:]+)(?::\d+)?/(.+?)/?$", url) or \
        re.match(r"^(?:[^@/\\:]+@)?([A-Za-z0-9.-]+):(?!//)([^\\].*?)/?$", url)
    if code or not found or "." not in found.group(1):
        return None
    host, path = found.group(1).lower(), found.group(2)
    path = path[:-4] if path.endswith(".git") else path
    if not path or path.startswith("/"):
        return None
    if host == "github.com":
        forge = "github"
    elif host == "gitlab.com" or host.startswith("gitlab."):
        forge = "gitlab"
    elif host in ("dev.azure.com", "ssh.dev.azure.com") or host.endswith(".visualstudio.com"):
        forge = "azure"
    elif host == "bitbucket.org":
        forge = "bitbucket"
    else:
        forge = "other"
    return {"forge": forge, "slug": path}


def _inside(root, path):
    """`path` relative to ROOT when it is inside it, else None."""
    try:
        real_root, real = os.path.realpath(root), os.path.realpath(path)
        if os.path.commonpath([real_root, real]) != real_root:
            return None
        rel = os.path.relpath(real, real_root).replace(os.sep, "/")
        return rel
    except (OSError, ValueError):
        return None


def _hooks(root, in_repo, manager):
    out = {"manager": manager, "hooks_path": None, "own": []}
    if not in_repo:
        return out
    folder = None
    code, value = _git_text(root, "config", "--get", "core.hooksPath")
    value = value.strip()
    if not code and value:
        path = os.path.expanduser(value)
        folder = path if os.path.isabs(path) else os.path.join(root, path)
        inside = _inside(root, folder)
        out["hooks_path"] = inside if inside is not None else "(outside the project)"
    else:
        code, value = _git_text(root, "rev-parse", "--git-path", "hooks")
        if not code and value.strip():
            folder = value.strip() if os.path.isabs(value.strip()) else os.path.join(root, value.strip())
    shim = isinstance(out["hooks_path"], str) and out["hooks_path"].startswith(".husky")
    try:
        names = os.listdir(folder) if folder and not shim else []
    except OSError:
        names = []
    out["own"] = sorted(n for n in names if not n.endswith(".sample") and not n.startswith(".")
                        and os.path.isfile(os.path.join(folder, n)))
    return out


def _pr_template(root):
    for folder in (".github", "", "docs"):
        base = os.path.join(root, folder) if folder else root
        try:
            names = sorted(os.listdir(base))
        except OSError:
            continue
        for name in names:
            rel = (folder + "/" + name) if folder else name
            low = name.lower()
            if low == "pull_request_template.md" and _is_file(root, rel):
                return rel
            if low == "pull_request_template" and _is_dir(root, rel):
                return rel + "/"
    return None


def read(root):
    """The whole answer for the project at `root`, a dict in the order of the contract."""
    root = str(root)
    code, shown = _git_text(root, "rev-parse", "--is-inside-work-tree", "--show-prefix")
    in_repo = code == 0 and not shown.split("\n", 1)[-1].strip()
    commits, dirty = 0, False
    if in_repo:
        code, counted = _git_text(root, "rev-list", "--count", "--missing=allow-any", "HEAD")
        commits = int(counted.strip()) if code == 0 and counted.strip().isdigit() else 0
        dirty = shown.startswith("true\n") and _dirty(root, commits)  # a bare repository has no work tree
    files, left = _walk(root, _gitignored(root))
    left.update(n + "/" for n in _gitignored(root))
    left.update(n + "/" for n in ALWAYS_LEFT if _is_dir(root, n))
    package_manager = "pnpm" if _is_file(root, "pnpm-lock.yaml") else "npm"
    ci, ci_found = _ci(root)

    held = _modules(root, files)
    folders = set(p for p in held if p)
    spaces = [w for w in _workspaces(root) if any(f.startswith(w + "/") for f in files if os.path.splitext(f)[1].lower() in LANGUAGES)]
    paths = sorted(folders | set(spaces))
    commands, seen = [], set()
    for command, where in ci_found:
        key = (command, where)
        if key not in seen:
            seen.add(key)
            commands.append({"command": command, "where": where + "/" if where else ".", "source": "ci"})
    covered = set((c["where"], _family(c["command"])) for c in commands)
    root_own, root_stack, root_test = _manifest(root, "", package_manager)
    infos = {"": (root_own, root_stack, root_test)}
    for path in paths:
        infos[path] = _manifest(root, path, package_manager)
    for path in [""] + paths:
        own, stack, test = infos[path]
        where = path + "/" if path else "."
        for kind, source in test:
            command = _command(kind, path, package_manager)
            key = (where, _family(command))
            if key not in covered:
                covered.add(key)
                commands.append({"command": command, "where": where, "source": source})
    commands.sort(key=lambda c: SOURCE_RANK[c["source"]])

    shared_patterns = _shared_patterns()
    modules = []
    for path in sorted(set(held) | set(spaces), key=lambda p: (p != "", p)):
        if path:
            prefix = path + "/"
            code_files = [f for f in files if f.startswith(prefix) and os.path.splitext(f)[1].lower() in LANGUAGES]
        else:
            code_files = held.get("", [])
        if not code_files:
            continue
        counts = {}
        for f in code_files:
            lang = LANGUAGES[os.path.splitext(f)[1].lower()]
            counts[lang] = counts.get(lang, 0) + 1
        own, stack, test = infos.get(path, (False, "", []))
        where = path + "/" if path else "."
        if not own and path:
            stack = root_stack
        pool = [c for c in commands if c["where"] == where] if (own or not path) else [c for c in commands if c["where"] == "."]
        modules.append({"path": path + "/" if path else "./", "files": len(code_files),
                        "languages": sorted(counts, key=lambda l: (-counts[l], l)),
                        "stack": stack, "test": pool[0]["command"] if pool else None})
    shared = sorted(f for f in files if any(p in "/" + f.lower() + "/" for p in shared_patterns))
    missing = sorted({w for w in (_first_word(c["command"]) for c in commands) if w and "/" not in w and shutil.which(w) is None})
    manager = ""
    if _is_dir(root, ".husky"):
        manager = "husky"
    elif _is_file(root, "lefthook.yml") or _is_file(root, "lefthook.yaml"):
        manager = "lefthook"
    elif _is_file(root, ".pre-commit-config.yaml"):
        manager = "pre-commit"
    agents = [a for a in AGENT_FILES if (_is_dir(root, a.rstrip("/")) if a.endswith("/") else _is_file(root, a))]
    return {"version": VERSION, "commits": commits, "dirty": dirty, "modules": modules, "tests": commands, "ci": ci,
            "hooks": _hooks(root, in_repo, manager), "agent_files": agents, "pr_template": _pr_template(root),
            "shared": shared, "left_alone": sorted(left), "tools_missing": missing, "remote": _remote(root) if in_repo else None}


def main(argv):
    if len(argv) != 2:
        sys.stderr.write("usage: adopt_read.py ROOT\n")
        return 2
    if not os.path.isdir(argv[1]):
        sys.stderr.write("adopt_read: ROOT is not a folder\n")
        return 2
    sys.stdout.write(json.dumps(read(os.path.abspath(argv[1])), indent=2) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
