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
program. So the reader only runs Git commands that never read a work-tree file's content: `rev-parse`,
`config --file F --no-includes --list` (with no repository), `rev-list --count --missing=allow-any` (commits only;
--missing turns lazy fetching off),
`ls-files --stage --debug` (what the index records: object, mode, size, modification and change times) and
`ls-tree -r HEAD` (trees only, and never in a partial clone, where a missing tree would be fetched). None of them runs a filter, a hook,
a pager, an alias or an external diff, whatever the project's configuration says; the one program left, the fsmonitor
of the index, has a fixed key (`-c core.fsmonitor=`, empty = off on every Git version) that no name can mis-split.
`dirty` is then decided in Python by comparing what the index recorded with lstat (see the contract). Git itself is
the first git on PATH that is not inside ROOT (a bare "git" may be looked up in the current folder, which may be
the project), and runs with no GIT_* variable of the caller's environment (GIT_DIR, GIT_INDEX_FILE,
GIT_CONFIG_* would point it at another repository or add configuration) and with the user's and the system's
configuration replaced by the null device (GIT_CONFIG_GLOBAL, GIT_CONFIG_SYSTEM, and GIT_CONFIG_NOSYSTEM for a Git
older than 2.32): a person's ~/.gitconfig never colours the answer. A repository Git refuses (ownership,
safe.directory, which only those files could set) or cannot read is "not a repository": its messages go nowhere.

THE GIT DIR IS CHECKED BEFORE GIT IS ASKED ANYTHING (`git.layout` says what was found). Git reads the files of its
git dir, of the common dir a `commondir` file names, of an `objects/info/alternates`, and every file a configuration
includes (`[include]`, `[includeIf]`), wherever they are; even `git config --no-includes` opens the includes of the
repository's own configuration when it starts. So, in Python and with lstat only: `.git` must be a folder of ROOT, or
a file whose `gitdir: ` names a folder inside ROOT (read as Git reads it), or ROOT is itself a bare repository; its
commondir must lie inside ROOT; no entry of the git dir or the common dir (hooks/ aside: see `hooks`), of objects/,
objects/info/ or objects/pack/ may be a symbolic link; there is no alternates file. Its configuration files (config,
config.worktree) are listed by Git with no repository at all (GIT_DIR set to the null device, `--file`,
`--no-includes`), and every include they name, nested ones too (10 deep at most), must be a file inside ROOT reached
with no link (or one that does not exist): a path under ~ or %(prefix) is outside. core.worktree must not be set.
Only then is Git run in ROOT, with the folder above ROOT as its ceiling (GIT_CEILING_DIRECTORIES: it never looks for
a repository above ROOT), and its first answer, `rev-parse --path-format=relative --git-dir --git-common-dir`, must
name those same folders, else nothing more is asked (layout "mismatch"; a Git older than 2.31, which has no
--path-format, ends there too). A linked worktree and a submodule have their git dir outside the folder by design: they are named (layout
"worktree", "submodule"), and their history, index and configuration are not read. Every value the answer takes
from the configuration (remote, core.hooksPath, core.filemode, a partial clone's keys) comes from that listing, with
includes off; `git remote` (which reads the includes) is never run.

NOTHING OUTSIDE ROOT IS LISTED, OPENED OR STAT'ED for the answer, whatever a file of the project or its Git
configuration names: a git dir, a common dir, an include, a hooks folder (core.hooksPath, a `.git/hooks` that is a
link), a workspace pattern ("../*", an absolute path, a Windows drive or backslash), a .gitignore line. Such a folder is
only said to be outside (`hooks.folder`, `git.layout`), never named or listed. The walk of the folder lists with
scandir and never follows a link, not even to tell a folder from a file.

A SECRET NEVER REACHES THE ANSWER, as far as a scrub can tell one. A command the CI runs is read for what it runs:
  - every word `NAME=value` (an environment prefix, `export`, `env`, a make variable, `-e`) keeps NAME and its value
    becomes UAK_HIDDEN, unless the value is a fixed word (empty, 0, 1, true, false, yes, no, on, off, test, ci, in any
    case) or names another variable ($NAME, ${NAME}): `CI=1 npm test` still runs as the CI runs it, `DATABASE_URL=...`
    gives `DATABASE_URL=UAK_HIDDEN`; a CI expression `${{ ... }}` is hidden (it means nothing to a shell);
  - the value of a long option whose name speaks of a secret (--header, --user, --proxy-user, --cookie, --key, --pass,
    --oauth2-bearer, and any --...token..., --...passw..., --...secret..., --...api-key..., --...auth...,
    --...credential...), whether given as `--x=value` or as the next word; in a run line also the short -H, -u and -p
    (`-pVALUE` too: a `mkdir -p dir` then shows `-p UAK_HIDDEN`, which nothing reads as a command);
  - then the shape scrub below.
The shape scrub replaces, in any text: the userinfo of a URL (`scheme://user:pass@` gives `scheme://UAK_HIDDEN@`); the
word after Bearer, and after Basic when it looks like base64 (8 characters or more with a digit, +, / or =); the value
after a name that speaks of a secret followed by = or : (`password: x`, `api_key=x`; a value that starts with $ is a
variable's name and stays); and every match of the RULES of the kit's own secret-scan (read from ../secret-scan next to
this file, its shell quoting undone and its POSIX classes written for Python, never a copy kept here; when that file
cannot be read, any run of 20 or more letters, digits, _ and - is hidden instead). The shape scrub runs once more over
EVERY string of the answer before it is printed: a path, a folder, a job, a hook or a remote named with a secret's
shape shows UAK_HIDDEN in its place. A test command whose text was changed says so (`hidden`). A run line is scrubbed
within its first 4096 characters (cut at a space) and then cut at 200 characters, ending in " UAK_CUT".
What the scrub CANNOT promise: a secret with no recognisable shape passed as a bare positional argument (`deploy
s3cr3t`), as the value of a short option other than -H, -u, -p or of an option not named above (`-k s3cr3t`), inside
a quoted string with no name before it, split over two lines or encoded, or a file, folder, job or branch name with
no secret's shape: those are printed as they are. Package scripts, Makefile recipes, tool sections, commit subjects,
branch names and configuration values other than the remote's URL and core.hooksPath are never printed.

ANY CONTENT IS READ WITHOUT FAILING. Every parse of a project's bytes (JSON, the line readers, a number, a decode)
goes through one helper that returns a default on any Exception (RecursionError and MemoryError included); every
part of the answer is read under a guard of its own, and the whole reading under one more. Whatever still fails
leaves that part at its default and names it in `incomplete` with a fixed word (never the error's text, which may
carry the project's bytes): exit 0 and one JSON object, always, for a ROOT that is a folder.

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
               Git tracks it), or has a size, modification time or change time (ctime) other than the index recorded
               (or one Git would not trust: "racy"; every file, when the index's own time cannot be looked at) and
               its bytes, hashed as Git hashes a blob with NO filter or line-ending conversion, are not the index's
               object (a file over 16 MB is not hashed and counts as changed; and once 64 MB in all have been hashed,
               the next file to hash counts as changed). Untracked files,
               submodules and files marked skip-worktree or assume-unchanged do not count. False when ROOT is not a
               repository or Git cannot list its index. A file a filter or autocrlf rewrites, touched since the index
               was written, can read true where `git status` says clean.
  dirty_unseen what `dirty` did not look at, from this closed list, in this order ([] when it looked at everything):
                 index        Git could not list the index of this work tree: nothing was compared (dirty is false)
                 head         the index was not compared with HEAD's tree (a partial clone, or the tree unreadable)
                 submodules   the index holds submodules: their content is not looked into
                 flagged      files marked skip-worktree or assume-unchanged are not looked at
                 large-files  a file over 16 MB was counted as changed without its bytes being compared
                 budget       64 MB had been hashed: a file was counted as changed without its bytes being compared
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
                 hidden     true when a value in the command was replaced by UAK_HIDDEN (see A SECRET above): the
                            command then needs that value from its environment to run as the CI runs it
               A CI command is listed when one of its `&&`, `;` or `|` parts is npm/pnpm test, pytest, go test, cargo
               test, mvn test, gradle test or make test. A script or config of the same tool in the same folder as a CI
               command, or one written exactly as a command already listed, is not listed twice: the CI's wins (a
               module whose own command is that one has it as its `test`). A package.json "test" of "no test specified" is no test.
  ci           the CI files, GitHub workflows first, then gitlab, circleci, jenkins, azure. Each:
                 file   path of the file
                 kind   github, gitlab, circleci, azure or jenkins
                 jobs   for github and gitlab: [{"id", "name" (the id when the file gives none), "run": [the `run:` or
                        `script:` lines, in order, a block's lines one by one, scrubbed and cut (see A SECRET):
                        what the CI runs, not a copy of the file]}]; [] for the others (their lines are still searched
                        for test commands)
  hooks        manager    husky, lefthook, pre-commit or ""
               hooks_path the set core.hooksPath (relative to ROOT; "(outside the project)" when it is outside, or
                          a ".." in it follows a link or a missing folder, which can lead anywhere), or null
               own        names of the non-sample hook files (or links) in the folder Git runs hooks from, sorted ([]
                          for none); only a folder inside ROOT, reached with no link on the way, is listed
               folder     "inside" (that folder was listed, or does not exist), "outside" (outside ROOT: not listed,
                          no name said), "link" (a link on the way: not listed), or null (not a repository)
  agent_files  those of AGENTS.md CLAUDE.md .claude/settings.json .claude/CLAUDE.md GEMINI.md .cursor/rules/
               .github/copilot-instructions.md that exist, in that order
  pr_template  path of the pull request template, or null
  shared       the files that match the kit's shared resources (UAK_SHARED_RES, read from lib/config.sh next to this
               file; a copy below when that file is missing): lock files, workflows, migrations; sorted
  left_alone   node_modules/ dist/ build/ vendor/ .venv/ wherever they exist (never read), and the folders the root
               .gitignore names that exist; sorted
  tools_missing  the first word of every test command that is not on PATH, sorted
  remote       {"forge": github|gitlab|azure|bitbucket|other, "slug": "owner/repo"} of `origin` (else the first
               remote), or null (no remote, or one that is a path on this machine); from the repository's own
               configuration with includes off
  git          {"layout": what holds the repository}, one of:
                 none             no `.git` here and ROOT is not a bare repository: Git is not asked anything
                 folder           `.git` is a folder of ROOT
                 gitfile          `.git` is a file naming a git dir inside ROOT
                 bare             ROOT is itself a bare repository
                 unreadable       `.git` or its configuration cannot be read as Git reads it: not a repository
               and, for each of the following, Git is not asked anything here either, `commits`, `dirty` and `remote`
               keep their defaults, `hooks.folder` is "outside" ("link" for link) and `incomplete` names
               repository, hooks and remote:
                 worktree         `.git` names a git dir outside ROOT in a `worktrees/` folder (a linked worktree)
                 submodule        `.git` names a git dir outside ROOT below a `modules/` folder (a submodule)
                 gitfile-outside  `.git` names another git dir outside ROOT
                 common-outside   the git dir's `commondir` leads outside ROOT (or through a link)
                 core-worktree    the configuration sets core.worktree
                 includes         the configuration includes a file outside ROOT (or through a link, under ~ or
                                  %(prefix), not a file, or more than 10 deep)
                 alternates       objects/info/alternates exists: objects would be read from elsewhere
                 link             `.git`, or an entry of the git dir Git reads, is a symbolic link
                 mismatch         Git named another git dir than the one checked
  incomplete   the parts that could not be read, from this closed list, in this order ([] when nothing failed); each
               one's keys hold their defaults, so a caller must never take them for an empty project:
                 repository   commits, dirty, dirty_unseen (also for a git dir that is not read: see `git`)
                 files        modules, shared, left_alone (the walk of the folder)
                 ci           ci (and the CI's test commands)
                 modules      modules, tests, tools_missing
                 hooks        hooks (also for a git dir that is not read)
                 agent_files  agent_files
                 pr_template  pr_template
                 remote       remote (also for a git dir that is not read)
                 reader       everything: the whole answer holds its defaults
"""
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import warnings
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
# Each option of npm/pnpm matches in ONE way only (an option's value never starts with "-"): with overlapping
# alternatives a CI line of 40 "--dir -a" took 2^40 steps to fail.
TEST_COMMAND = re.compile(
    r"(?:(?:npm|pnpm)\s+(?:(?:(?:--prefix|--dir|--filter|-C)\s+[^\s-]\S*|-\S+)\s+)*(?:run\s+)?test"
    r"|(?:python3?\s+-m\s+)?pytest"
    r"|go\s+test"
    r"|cargo\s+test"
    r"|(?:\./)?mvnw?\s+(?:\S+\s+)*?test"
    r"|(?:\./)?gradlew?\s+(?:\S+\s+)*?test"
    r"|make\s+(?:\S+\s+)*?test)(?=\s|$)")
GITLAB_RESERVED = ("stages", "variables", "default", "include", "workflow", "image", "services", "cache", "before_script",
                   "after_script")
SOURCE_RANK = {"ci": 0, "script": 1, "config": 2}
# The closed lists of `incomplete` and `dirty_unseen`, in the order the answer gives them.
PARTS = ("repository", "files", "ci", "modules", "hooks", "agent_files", "pr_template", "remote", "reader")
UNSEEN = ("index", "head", "submodules", "flagged", "large-files", "budget")
# The layouts of `git` whose history, index and configuration are not read (see the contract).
NOT_READ = ("worktree", "submodule", "gitfile-outside", "common-outside", "core-worktree", "includes", "alternates", "link",
            "mismatch")
MARK = "UAK_HIDDEN"
CUT = " UAK_CUT"
MAX_RUN = 200
MAX_SCRUB = 4096
SAFE_VALUES = ("", "0", "1", "true", "false", "yes", "no", "on", "off", "test", "ci")
VARIABLE = re.compile(r"\$(?:[A-Za-z_][A-Za-z0-9_]*|\{[A-Za-z_][A-Za-z0-9_]*\})$")
ASSIGNMENT = re.compile(r"([A-Za-z_][A-Za-z0-9_]*)=(.*)$", re.S)
SECRET_OPTION = re.compile(r"--(?:header|user|proxy-user|cookie|oauth2-bearer|key|pass|"
                           r"[A-Za-z0-9-]*(?:token|passw|secret|api-?key|auth|credential)[A-Za-z0-9-]*)$", re.I)
SHORT_OPTIONS = ("-H", "-u", "-p")
USERINFO = re.compile(r"([A-Za-z][A-Za-z0-9+.-]*://)[^/\s@'\"]+@")
BEARER = re.compile(r"(?i)\b(bearer\s+)[^\s'\"]+")
BASIC = re.compile(r"(?i)\b(basic\s+)(?=[A-Za-z0-9+/=]*[0-9+/=])[A-Za-z0-9+/=]{8,}")
SECRET_NAMED = re.compile(r"(?i)([A-Za-z0-9_.-]*(?:token|secret|passw(?:or)?d|pwd|api[_-]?key|apikey|credential|"
                          r"private[_-]?key)[A-Za-z0-9_.-]*[ \t]*[=:][ \t]*[\"']?)(?![$\"'\s])[^\s\"'&;,]+")
# Only when ../secret-scan cannot be read: any run that could be a key's body.
FALLBACK_RULE = ("FALLBACK", re.compile(r"[A-Za-z0-9_-]{20,}"))
POSIX_CLASSES = (("[:space:]", " \\t\\n\\r\\f\\v"), ("[:alnum:]", "A-Za-z0-9"), ("[:alpha:]", "A-Za-z"), ("[:digit:]", "0-9"),
                 ("[:upper:]", "A-Z"), ("[:lower:]", "a-z"), ("[:xdigit:]", "0-9A-Fa-f"))
_RULES = []


def _shell_word(source, at):
    """The bytes of the shell word that starts at `at` in `source` (bytes): its '...', $'...' and "..." parts joined,
    quoting undone; it ends at the first byte outside quotes that is not a quote. A part that is not closed, or a $ or
    ` inside double quotes (an expansion), raises."""
    out, i, n = bytearray(), at, len(source)
    escapes = {b"t": b"\t", b"n": b"\n", b"r": b"\r", b"\\": b"\\", b"'": b"'", b'"': b'"', b"a": b"\a", b"e": b"\x1b"}
    while i < n:
        if source.startswith(b"$'", i):
            i += 2
            while i < n and source[i:i + 1] != b"'":
                if source[i:i + 1] == b"\\" and source[i + 1:i + 2] == b"x":
                    digits = re.match(rb"[0-9A-Fa-f]{1,2}", source[i + 2:i + 4])
                    if not digits:
                        raise ValueError("an escape")
                    out += bytes.fromhex(digits.group(0).decode().rjust(2, "0"))
                    i += 2 + len(digits.group(0))
                elif source[i:i + 1] == b"\\":
                    out += escapes.get(source[i + 1:i + 2], b"\\" + source[i + 1:i + 2])
                    i += 2
                else:
                    out += source[i:i + 1]
                    i += 1
        elif source[i:i + 1] == b"'":
            end = source.find(b"'", i + 1)
            if end < 0:
                raise ValueError("a quote")
            out += source[i + 1:end]
            i = end
        elif source[i:i + 1] == b'"':
            i += 1
            while i < n and source[i:i + 1] != b'"':
                if source[i:i + 1] in (b"$", b"`"):
                    raise ValueError("an expansion")
                if source[i:i + 1] == b"\\" and source[i + 1:i + 2] in (b"$", b"`", b'"', b"\\"):
                    i += 1
                out += source[i:i + 1]
                i += 1
        else:
            return bytes(out)
        if i >= n:
            raise ValueError("a quote")
        i += 1
    return bytes(out)


def _load_rules():
    """[(name, compiled)] of the RULES of the kit's secret-scan next to this file's folder (bin/secret-scan)."""
    source = (Path(__file__).resolve().parent.parent / "secret-scan").read_bytes()
    start = re.search(rb"(?m)^RULES=", source)
    rules = []
    for line in _shell_word(source, start.end()).decode("utf-8").split("\n"):
        name, flags, pattern = line.rstrip("\r").split("|", 2)  # Git on Windows may check the file out with CRLF
        for posix, plain in POSIX_CLASSES:
            pattern = pattern.replace(posix, plain)
        if "[:" in pattern or not flags.startswith("-") or set(flags[1:]) - set("iE"):
            raise ValueError("a rule this reader cannot read")
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            rules.append((name, re.compile(pattern, re.I if "i" in flags else 0)))
    if not rules:
        raise ValueError("no rule")
    return rules


def _secret_rules():
    """The kit's own secret rules, read once; FALLBACK_RULE alone when they cannot be read."""
    if not _RULES:
        _RULES.append(_safe(None, _load_rules) or [FALLBACK_RULE])
    return _RULES[0]


def _scrub_shapes(text):
    """`text` with every value that has the shape of a secret replaced by MARK (see A SECRET in the docstring)."""
    text = USERINFO.sub(lambda m: m.group(1) + MARK + "@", text)
    text = BEARER.sub(lambda m: m.group(1) + MARK, text)
    text = BASIC.sub(lambda m: m.group(1) + MARK, text)
    text = SECRET_NAMED.sub(lambda m: m.group(1) + MARK, text)
    for _, rule in _secret_rules():
        bounded = rule.pattern.startswith("(^|[^")  # the match starts with the character before the key: kept
        text = rule.sub(lambda m: (m.group(0)[:1] if bounded and m.group(0)[:1] and not m.group(0)[:1].isalnum() else "")
                        + MARK, text)
    return text


def _words(line):
    """The (start, end) of each shell word of `line`: words end at a space or at ; & | < > ( ) outside quotes; a quoted
    part ('...', "..." with its backslashes) and a CI expression ${{ ... }} belong to the word they sit in."""
    spans, i, n = [], 0, len(line)
    stops = ";&|<>()"
    while i < n:
        while i < n and (line[i].isspace() or line[i] in stops):
            i += 1
        start = i
        while i < n and not (line[i].isspace() or line[i] in stops):
            if line[i] == "\\":
                i += 2
            elif line[i] in "'\"":
                quote, i = line[i], i + 1
                while i < n and line[i] != quote:
                    i += 2 if (quote == '"' and line[i] == "\\") else 1
                i += 1
            elif line.startswith("${{", i):
                end = line.find("}}", i + 3)
                i = n if end < 0 else end + 2
            else:
                i += 1
        if i > start:
            spans.append((start, min(i, n)))
    return spans


def _harmless(value):
    """True for a value that cannot carry a secret: a fixed word, or the name of another variable."""
    plain = re.sub(r"[\"']", "", value)
    return plain.lower() in SAFE_VALUES or VARIABLE.match(plain) is not None


def _scrub_command(line, short=False):
    """(line with the values of its assignments and of its secret options replaced by MARK, then the shape scrub;
    whether anything changed). `short`: the short options -H, -u and -p too (run lines, which nothing runs)."""
    out, last, hide_next = [], 0, False
    for start, end in _words(line):
        word = new = line[start:end]
        assign = ASSIGNMENT.match(word)
        if hide_next:
            new, hide_next = MARK, False
        elif assign:
            new = word if _harmless(assign.group(2)) else assign.group(1) + "=" + MARK
        elif word.startswith("--"):
            name, eq, _ = word.partition("=")
            if SECRET_OPTION.match(name):
                new, hide_next = (name + "=" + MARK, False) if eq else (word, True)
        elif short and word[:2] in SHORT_OPTIONS:
            new, hide_next = (word[:2] + MARK, False) if len(word) > 2 else (word, True)
        out.append(line[last:start] + new)
        last = end
    out.append(line[last:])
    text = _scrub_shapes("".join(out))
    return text, text != line


def _run_line(text):
    """A CI run line as the answer gives it: scrubbed within its first MAX_SCRUB characters (cut at a space, so no
    secret is cut in two), then cut at MAX_RUN characters, ending in CUT when anything was cut."""
    window = text
    if len(text) > MAX_SCRUB:
        window = text[:MAX_SCRUB]
        window = window[:max(window.rfind(" "), 0)]
    clean, _ = _scrub_command(window, short=True)
    if len(clean) > MAX_RUN or len(window) < len(text):
        return clean[:MAX_RUN] + CUT
    return clean


def _bare(part):
    """A shell part without the NAME=value words before its command."""
    for start, end in _words(part):
        if not ASSIGNMENT.match(part[start:end]):
            return part[start:]
    return ""


def _safe(default, func, *args, **named):
    """func(*args) or `default` when it raises any Exception. Every parse of a project's bytes and every os call on a
    path a project names goes through here: JSON nested 1500 deep raises RecursionError, a huge input MemoryError, a
    name with a NUL or a lone surrogate ValueError; none of them may end the reading (BaseException is not caught)."""
    try:
        return func(*args, **named)
    except Exception:  # noqa: BLE001 - any content, any failure: the default
        return default


def _json(text):
    """A package.json's object, or None: a leading BOM is skipped, and an integer is not converted (Python refuses
    one of more than 4300 digits, which would drop the whole file; nothing here reads a number)."""
    return _safe(None, json.loads, text[1:] if text.startswith("\ufeff") else text, parse_int=lambda _: 0)


def _plain(root, rel, kind):
    """True when ROOT/rel is a `kind` ("file" or "dir") reached with no symbolic link on the way: not the last part,
    and not a folder before it (a linked folder would let a file outside ROOT be read). lstat says "link" for a link,
    which is neither a folder to go through nor a file or folder to answer with. On Windows a part holding a
    backslash or a colon (a drive, a stream) could leave ROOT: refused."""
    return _safe(False, _plain_walk, root, rel, kind)


def _plain_walk(root, rel, kind):
    parts = rel.split("/") if rel else []
    path, info = root, None
    for part in parts:
        if part in ("", ".", "..") or (os.name == "nt" and ("\\" in part or ":" in part)):
            return False
        if info is not None and not stat.S_ISDIR(info.st_mode):
            return False
        path = os.path.join(path, part)
        info = os.lstat(path)
    if info is None:
        return kind == "dir" and os.path.isdir(root)
    return stat.S_ISREG(info.st_mode) if kind == "file" else stat.S_ISDIR(info.st_mode)


def _read(root, rel):
    """The text of a regular file inside ROOT reached with no link, or ""."""
    def text():
        if not _plain(root, rel, "file"):
            return ""
        with open(os.path.join(root, *rel.split("/")), "rb") as handle:
            return handle.read(MAX_FILE).decode("utf-8", "replace")
    return _safe("", text)


def _listdir(root, rel):
    """The names in the folder ROOT/rel when it is inside ROOT and reached with no link, else []."""
    if not _plain(root, rel, "dir"):
        return []
    return _safe([], lambda: sorted(os.listdir(os.path.join(root, *rel.split("/")) if rel else root)))


def _local(root, value):
    """Where a path that Git or its configuration names (absolute, or relative to ROOT) lies, looked at with lstat
    only: (relative path, "inside") when it is inside ROOT and reached with no link (or does not exist); (relative
    path, "link") when a link is on the way; (None, "outside") when it is outside ROOT, or a ".." in it follows a link
    or a missing folder (which can lead anywhere)."""
    rel = value
    if os.path.isabs(value):
        rel = None
        for base in (root, _safe(root, os.path.realpath, root)):
            here, there = os.path.normcase(value), os.path.normcase(base).rstrip(os.sep)
            if here == there or here.startswith(there + os.sep):
                rel = value[len(there):]
                break
        if rel is None:
            return None, "outside"
    stack = []
    for part in rel.replace(os.sep, "/").split("/"):
        if part in ("", "."):
            continue
        if part == "..":
            if not stack or not _plain(root, "/".join(stack), "dir"):
                return None, "outside"
            stack.pop()
        else:
            stack.append(part)
    rel = "/".join(stack)
    if _plain(root, rel, "dir") or _plain(root, rel, "file"):
        return rel, "inside"
    path = root
    for part in stack:
        path = os.path.join(path, part)
        info = _safe(None, os.lstat, path)
        if info is None:
            return rel, "inside"  # not there: nothing to list
        if stat.S_ISLNK(info.st_mode):
            return rel, "link"
    return rel, "inside"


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


_GITDIR = {}


def _git_env():
    """The caller's environment without its GIT_* variables, and with the user's and the system's configuration
    replaced by the null device (GIT_CONFIG_NOSYSTEM for a Git older than 2.32, which knows no GIT_CONFIG_SYSTEM)."""
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
    env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull, GIT_CONFIG_NOSYSTEM="1")
    return env


def _git(root, *args):
    """(returncode, stdout bytes) of one Git command in ROOT; (1, b"") when Git cannot be run. Only the commands the
    module docstring names are used, and only once _git_layout checked the git dir (none before that); the folder
    above ROOT is a ceiling (GIT_CEILING_DIRECTORIES), so Git looks for a repository in ROOT only, never above it,
    and still refuses one another user owns. `-c core.fsmonitor=` keeps the index's fsmonitor program from starting
    (the only program those commands could start)."""
    program, ceiling, env = _git_program(root), _GITDIR.get(root) or "", _git_env()
    if not program or not ceiling:
        return 1, b""  # no git dir checked here yet: Git is not asked
    env["GIT_CEILING_DIRECTORIES"] = ceiling
    try:
        done = subprocess.run([program, "-C", root, "-c", "core.fsmonitor="] + list(args), stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env, timeout=30)
        return done.returncode, done.stdout
    except Exception:  # noqa: BLE001 - Git could not be run, or its output not held: no answer from Git
        return 1, b""


def _git_text(root, *args):
    code, out = _git(root, *args)
    return code, out.decode("utf-8", "replace")


def _config_file(root, rel):
    """[(key, value)] of the configuration file ROOT/rel as Git lists it with includes off and NO repository (GIT_DIR
    is the null device: Git opens no git dir, so no configuration of a repository and none of its includes), or None
    when Git cannot list it. Keys are as Git writes them: section and name in lower case."""
    program = _git_program(root)
    if not program:
        return None
    env = dict(_git_env(), GIT_DIR=os.devnull)
    try:
        done = subprocess.run([program, "config", "--file", os.path.join(root, *rel.split("/")), "--no-includes", "-z",
                               "--list"], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                              env=env, timeout=30)
    except Exception:  # noqa: BLE001
        return None
    if done.returncode:
        return None
    items = []
    for entry in done.stdout.split(b"\0"):
        if entry:
            key, _, value = entry.partition(b"\n")
            items.append((key.decode("utf-8", "replace"), value.decode("utf-8", "replace")))
    return items


def _config_get(config, key):
    """The last value of `key` in a configuration listing, or None (Git's own rule: the last one wins)."""
    found = None
    for name, value in config or ():
        if name == key:
            found = value
    return found


def _join(folder, name):
    return (folder + "/" + name) if folder else name


def _includes_inside(root, rel, items, depth=0):
    """True when every file the configuration at ROOT/rel includes (include.path, includeIf.*.path) is a file inside
    ROOT reached with no link, or one that does not exist (Git skips it), and includes only such files, 10 deep at
    most. A relative path is relative to the including file's folder; ~ and %(prefix) lead out of ROOT."""
    folder = rel.rsplit("/", 1)[0] if "/" in rel else ""
    for key, value in items:
        if not (key.startswith(("include.", "includeif.")) and key.endswith(".path")):
            continue
        if depth >= 10 or not value or value.startswith(("~", "%(")):
            return False
        target, place = _local(root, value if os.path.isabs(value) else _join(folder, value))
        if place != "inside" or not target:
            return False
        info = _safe(None, os.lstat, os.path.join(root, *target.split("/")))
        if info is None:
            continue
        nested = _config_file(root, target) if stat.S_ISREG(info.st_mode) else None
        if nested is None or not _includes_inside(root, target, nested, depth + 1):
            return False
    return True


def _outside_kind(value):
    parts = [p for p in re.split(r"[\\/]+", value) if p]
    if len(parts) >= 2 and parts[-2] == "worktrees":
        return "worktree"
    return "submodule" if "modules" in parts else "gitfile-outside"


def _links_in(root, rel, skip=()):
    """None when every entry of the folder ROOT/rel is not a link, "link" when one is, "unreadable" when the folder
    cannot be listed. scandir tells a link without following it."""
    try:
        with os.scandir(os.path.join(root, *rel.split("/")) if rel else root) as listing:
            for entry in listing:
                if entry.name not in skip and entry.is_symlink():
                    return "link"
    except OSError:
        return "unreadable"
    return None


def _git_layout(root):
    """(layout, git dir, common dir, configuration) of ROOT, checked with lstat and `git config --file` only, before
    Git is run in ROOT (see THE GIT DIR IS CHECKED in the docstring). The git dir and the common dir are relative to
    ROOT ("" is ROOT itself) and None when there is nothing to read; the configuration is [(key, value)]."""
    nothing = (None, None, None)
    info = _safe(None, os.lstat, os.path.join(root, ".git"))
    if info is None:
        if _is_file(root, "HEAD") and _is_dir(root, "objects") and _is_dir(root, "refs"):
            gitdir, layout = "", "bare"
        else:
            return ("none",) + nothing
    elif stat.S_ISLNK(info.st_mode):
        return ("link",) + nothing
    elif stat.S_ISDIR(info.st_mode):
        gitdir, layout = ".git", "folder"
    elif stat.S_ISREG(info.st_mode):
        text = _read(root, ".git").rstrip("\r\n")  # as Git reads it: "gitdir: " and the path, line ends cut
        if not text.startswith("gitdir: ") or not text[8:] or "\n" in text[8:] or "\0" in text:
            return ("unreadable",) + nothing
        gitdir, place = _local(root, text[8:])
        if place == "outside":
            return (_outside_kind(text[8:]),) + nothing
        if place == "link":
            return ("link",) + nothing
        layout = "gitfile"
    else:
        return ("unreadable",) + nothing
    if not _is_dir(root, gitdir):
        return ("unreadable",) + nothing
    common = gitdir
    info = _safe(None, os.lstat, os.path.join(root, *_join(gitdir, "commondir").split("/")))
    if info is not None:
        value = _read(root, _join(gitdir, "commondir")).strip() if stat.S_ISREG(info.st_mode) else ""
        if stat.S_ISLNK(info.st_mode):
            return ("link",) + nothing
        if not value or "\n" in value:
            return ("unreadable",) + nothing
        common, place = _local(root, value if os.path.isabs(value) else _join(gitdir, value))
        if place != "inside":
            return ("common-outside",) + nothing
        if not _is_dir(root, common):
            return ("unreadable",) + nothing
    for folder, skip in ((gitdir, ("hooks",)), (common, ("hooks",)), (_join(common, "objects"), ()),
                         (_join(common, "objects/info"), ()), (_join(common, "objects/pack"), ())):
        found = _links_in(root, folder, skip) if _is_dir(root, folder) or folder in (gitdir, common) else None
        if found:
            return (found,) + nothing
    if _safe(None, os.lstat, os.path.join(root, *_join(common, "objects/info/alternates").split("/"))) is not None:
        return ("alternates",) + nothing
    config = []
    for rel in (_join(common, "config"), _join(gitdir, "config.worktree")):
        info = _safe(None, os.lstat, os.path.join(root, *rel.split("/")))
        if info is None:
            continue
        items = _config_file(root, rel) if stat.S_ISREG(info.st_mode) else None
        if items is None:
            return ("unreadable",) + nothing
        if not _includes_inside(root, rel, items):
            return ("includes",) + nothing
        if any(key == "core.worktree" for key, _ in items):
            return ("core-worktree",) + nothing
        if rel == _join(common, "config") or (_config_get(config, "extensions.worktreeconfig") or "").lower() in (
                "true", "yes", "on", "1"):
            config += items
    return layout, gitdir, common, config


def _promisor(config):
    """True when Git could fetch a missing object here (a partial clone: extensions.partialClone or a
    remote.NAME.promisor key, whatever its value)."""
    for key, _ in config:
        if key == "extensions.partialclone" or (key.startswith("remote.") and key.endswith(".promisor")):
            return True
    return False


MAX_HASH = 16 * 1024 * 1024
MAX_HASH_TOTAL = 64 * 1024 * 1024


def _index(listed):
    """The entries of `git ls-files -z --stage -v --debug`: [(tag, mode, oid, stage, path, mtime, size, ctime)] with
    path as bytes and mtime and ctime as (seconds, nanoseconds); None when the output is not in that shape."""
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
        ctime = next((m for m in (re.match(r"\s*ctime: (\d+):(\d+)$", l) for l in lines) if m), None)
        size = next((m for m in (re.match(r"\s*size: (\d+)(\s|$)", l) for l in lines) if m), None)
        if not (found and mtime and ctime and size):
            return None
        out.append((found.group(1).decode("ascii", "replace"), int(found.group(2), 8), found.group(3).decode("ascii"),
                    int(found.group(4)), found.group(5), (int(mtime.group(1)), int(mtime.group(2))), int(size.group(1)),
                    (int(ctime.group(1)), int(ctime.group(2)))))
    return out


def _blob_id(data, length):
    digest = hashlib.sha256() if length == 64 else hashlib.sha1()
    digest.update(b"blob %d\0" % len(data))
    digest.update(data)
    return digest.hexdigest()


def _same_bytes(path, info, oid):
    """True when the file (or link) at `path` hashes, as a Git blob with no filter, to `oid`."""
    def same():
        if stat.S_ISLNK(info.st_mode):
            data = os.readlink(path)
        else:
            with open(path, "rb") as handle:
                data = handle.read(MAX_HASH + 1)
            if len(data) > MAX_HASH:
                return False  # not hashed: it counts as changed
        return _blob_id(data, len(oid)) == oid
    return _safe(False, same)


def _unseen(found):
    return [word for word in UNSEEN if word in found]


def _dirty(root, commits, config, gitdir):
    """(the contract's `dirty`, its `dirty_unseen`), from the index as Git lists it and lstat; Git never reads a
    work-tree file here, and nothing of a git dir outside ROOT is opened or stat'ed."""
    code, listed = _git(root, "ls-files", "-z", "--stage", "-v", "--debug")
    entries = _safe(None, _index, listed) if code == 0 else None
    if entries is None:
        return False, ["index"]
    unseen = set()
    if any(entry[1] == 0o160000 for entry in entries):
        unseen.add("submodules")
    if any(entry[0][:1] == "S" or entry[0][:1].islower() for entry in entries if entry[1] != 0o160000):
        unseen.add("flagged")
    compared = False
    if not _promisor(config):
        code, tree = _git(root, "ls-tree", "-r", "-z", "--full-tree", "HEAD") if commits else (1, b"")
        if code and not commits and _git(root, "rev-parse", "-q", "--verify", "HEAD")[0]:
            code, tree = 0, b""  # no commit yet: HEAD's tree is empty
        if code == 0:
            compared, head = True, {}
            for item in tree.split(b"\0"):
                meta, _, path = item.partition(b"\t")
                fields = meta.split(b" ")
                if path and len(fields) == 3 and fields[0] != b"160000":
                    head[path] = (int(fields[0], 8), fields[2].decode("ascii", "replace"))  # Git writes the mode
            index = dict((entry[4], (entry[1], entry[2])) for entry in entries if entry[1] != 0o160000)
            if index != head:
                return True, _unseen(unseen)
    if not compared:
        unseen.add("head")
    trust_x = os.name != "nt" and (_config_get(config, "core.filemode") or "true").strip().lower() not in (
        "false", "no", "off", "0")
    rel, place = _local(root, _join(gitdir, "index"))
    # The index's own time, for Git's "racy" rule; unknown (an index outside ROOT is never stat'ed): every file is hashed.
    written = _safe(None, lambda: os.lstat(os.path.join(root, *rel.split("/"))).st_mtime_ns) \
        if place == "inside" and rel else None
    base, folders, unsure = os.path.normpath(os.fsencode(root)), {}, []
    for tag, mode, oid, _, rel, (sec, nsec), size, (csec, cnsec) in entries:
        if mode == 0o160000 or tag[:1] == "S" or tag[:1].islower():
            continue  # a submodule, skip-worktree, assume-unchanged
        parts = rel.split(b"/")
        path = os.path.join(base, *parts)
        try:  # an index path that leads out of ROOT ("..", or a backslash or drive on Windows) counts as a change
            inside = os.path.commonpath([base, os.path.normpath(path)]) == base
        except ValueError:
            inside = False
        if not inside:
            return True, _unseen(unseen)
        for depth in range(1, len(parts)):
            folder = b"/".join(parts[:depth])
            if folder not in folders:
                folders[folder] = _safe(False, lambda: stat.S_ISDIR(os.lstat(os.path.join(base, *parts[:depth])).st_mode))
            if not folders[folder]:
                return True, _unseen(unseen)  # gone, or a link on the way: Git does not follow it either
        info = _safe(None, os.lstat, path)
        if info is None:
            return True, _unseen(unseen)
        if mode == 0o120000:
            if not (stat.S_ISLNK(info.st_mode) or stat.S_ISREG(info.st_mode)):
                return True, _unseen(unseen)
        elif not stat.S_ISREG(info.st_mode) or (trust_x and bool(info.st_mode & stat.S_IXUSR) != bool(mode & 0o100)):
            return True, _unseen(unseen)
        now_sec, now_nsec = divmod(info.st_mtime_ns, 1000000000)
        change_sec, change_nsec = divmod(info.st_ctime_ns, 1000000000)
        same = (info.st_size & 0xFFFFFFFF) == size and (now_sec & 0xFFFFFFFF) == sec and (nsec == 0 or now_nsec == nsec)
        # the change time as Git compares it (core.trustctime): `touch -r` puts size and mtime back, never the ctime
        same = same and (change_sec & 0xFFFFFFFF) == csec and (cnsec == 0 or change_nsec == cnsec)
        if same and written is None:
            same = False
        elif same:  # "racy": changed in the same tick the index was written (Git's rule)
            index_sec, index_nsec = divmod(written, 1000000000)
            same = (index_sec, index_nsec) > (sec, nsec) if nsec else index_sec > sec
        if not same:
            unsure.append((path, info, oid))
    hashed = 0
    for path, info, oid in unsure:
        if not stat.S_ISLNK(info.st_mode) and info.st_size > MAX_HASH:
            unseen.add("large-files")
            return True, _unseen(unseen)
        hashed += info.st_size
        if hashed > MAX_HASH_TOTAL:  # 50000 files of 16 MB would be read otherwise
            unseen.add("budget")
            return True, _unseen(unseen)
        if not _same_bytes(path, info, oid):
            return True, _unseen(unseen)
    return False, _unseen(unseen)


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
    """(commands, folder): the test commands of one shell line as (command, folder, hidden), and the folder a `cd`
    left us in. `cur` is "" or a relative folder; a command found after `cd server &&` is written `cd server && npm
    test`. A command keeps its words, with the values of its assignments and secret options hidden (_scrub_command)."""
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
        if TEST_COMMAND.match(_bare(part)):
            command, hidden = _scrub_command(("cd %s && " % cur if cur else "") + part)
            found.append((command, cur, hidden))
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
                run.append(_run_line(text_))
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
                    run.append(_run_line(text_))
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

    for name in _listdir(root, ".github/workflows"):
        if name.endswith((".yml", ".yaml")) and _is_file(root, ".github/workflows/" + name):
            add(".github/workflows/" + name, "github", _safe([], _github, _read(root, ".github/workflows/" + name)))
    for rel, kind, parser in ((".gitlab-ci.yml", "gitlab", _gitlab), (".circleci/config.yml", "circleci", None),
                              ("Jenkinsfile", "jenkins", None), ("azure-pipelines.yml", "azure", None)):
        if _is_file(root, rel):
            text = _read(root, rel)
            add(rel, kind, _safe([], parser, text) if parser else [], None if parser else _safe([], _loose, text))
    return entries, tests


def _walk(root, ignored):
    """(files, left_alone): every file below ROOT as a relative "/" path, without .git and without the folders left
    alone, in the order os.walk would give them. Listed with scandir and never through a link: an entry that is a link
    is skipped as it is, and is_dir/is_file never follow it (os.walk stats a link's target to tell a folder)."""
    files, left, stack = [], set(), [""]
    while stack and len(files) < MAX_FILES:
        rel = stack.pop()
        try:
            with os.scandir(os.path.join(root, *rel.split("/")) if rel else root) as listing:
                entries = sorted(listing, key=lambda e: e.name)
        except OSError:
            continue
        folders = []
        for entry in entries:
            path = (rel + "/" + entry.name) if rel else entry.name
            if _safe(True, entry.is_symlink):
                continue
            if _safe(False, entry.is_dir, follow_symlinks=False):
                if entry.name == ".git" and not rel:
                    continue
                if entry.name in ALWAYS_LEFT or path in ignored:
                    left.add(path + "/")
                else:
                    folders.append(path)
            elif _safe(False, entry.is_file, follow_symlinks=False):
                files.append(path)
        stack.extend(reversed(folders))
    return files[:MAX_FILES], left


def _gitignored(root):
    """The folders of ROOT that its .gitignore names with a plain name or path (no pattern characters, nothing that
    leaves ROOT: ".." or, on Windows, a drive)."""
    def lines():
        out = set()
        for raw in _read(root, ".gitignore").splitlines():
            line = raw.strip()
            if not line or line.startswith(("#", "!")) or re.search(r"[*?\[\\]", line):
                continue
            line = line.strip("/")
            if line and ".." not in line.split("/") and _is_dir(root, line):
                out.add(line)
        return out
    return _safe(set(), lines)


def _shared_patterns():
    here = Path(__file__).resolve().with_name("config.sh")
    try:
        found = re.search(r"(?m)^UAK_SHARED_RES='([^'\n]*)'", here.read_text(encoding="utf-8", errors="replace"))
    except OSError:
        found = None
    return (found.group(1) if found else SHARED_RES).split()


def _workspaces(root):
    """The folders a package.json "workspaces" or a pnpm-workspace.yaml names, as relative paths."""
    data = _json(_read(root, "package.json"))
    spaces = data.get("workspaces") if isinstance(data, dict) else None
    if isinstance(spaces, dict):
        spaces = spaces.get("packages")
    patterns = [p for p in spaces if isinstance(p, str)] if isinstance(spaces, list) else []

    def pnpm():
        found, inside = [], False
        for raw in _read(root, "pnpm-workspace.yaml").splitlines():
            if re.match(r"packages:\s*(#.*)?$", raw):
                inside = True
            elif inside and raw.strip().startswith("- "):
                found.append(_value(raw.strip()[2:]))
            elif inside and raw.strip() and not raw.strip().startswith("#") and not raw[:1].isspace():
                inside = False
        return found
    out = []
    for pattern in patterns + _safe([], pnpm):
        # only the trailing "/" goes: an absolute path keeps its leading "/", which _plain refuses (stripped, it would
        # name a folder of ROOT); ".." leaves ROOT; a Windows drive or backslash is refused by _plain too
        pattern = pattern.strip().rstrip("/")
        if not pattern or pattern.startswith("!") or ".." in pattern.split("/") or "**" in pattern:
            continue
        if pattern.endswith("/*") and "*" not in pattern[:-2]:
            base = pattern[:-2]
            out += [base + "/" + n for n in _listdir(root, base) if _is_dir(root, base + "/" + n)]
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
    data = _json(package) if package else None
    data = data if isinstance(data, dict) else {}
    deps = {}
    for key in ("dependencies", "devDependencies"):
        if isinstance(data.get(key), dict):
            deps.update(data[key])
    scripts = data.get("scripts") if isinstance(data.get("scripts"), dict) else {}
    script = scripts.get("test")
    folder = (rel + "/") if rel else ""
    py_tests = any(n.startswith("test_") and n.endswith(".py") for n in _listdir(root, folder + "tests"))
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
    elif _safe(None, re.search, r"(?m)^test:", text("Makefile")):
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
    bare = _bare(re.sub(r"^cd\s+\S+\s*&&\s*", "", command))
    word = bare.split()[0] if bare.split() else ""
    word = word.replace("./", "", 1) if word.startswith("./") else word
    return {"npm": "node", "pnpm": "node", "python": "pytest", "python3": "pytest", "mvnw": "mvn",
            "gradlew": "gradle"}.get(word, word)


def _first_word(command):
    bare = command
    while True:
        moved = _bare(re.sub(r"^cd\s+\S+\s*&&\s*", "", bare))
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


def _remote(config):
    """The contract's `remote`, from the repository's own configuration listed with includes off (`git remote` would
    read the includes): `origin`'s URL, else the first remote's (the last URL a remote is given wins, as in Git)."""
    urls = {}
    for key, value in config:
        if key.startswith("remote.") and key.endswith(".url") and len(key) > 11:
            urls[key[7:-4]] = value
    if not urls:
        return None
    url = (urls["origin"] if "origin" in urls else next(iter(urls.values()))).strip()
    found = re.match(r"^[A-Za-z][A-Za-z0-9+.-]*://(?:[^@/]*@)?([^/:]+)(?::\d+)?/(.+?)/?$", url) or \
        re.match(r"^(?:[^@/\\:]+@)?([A-Za-z0-9.-]+):(?!//)([^\\].*?)/?$", url)
    if not found or "." not in found.group(1):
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


def _hooks(root, in_repo, manager, layout, config, common):
    """The contract's `hooks`. Only a folder inside ROOT reached with no link is listed, and a name in it is looked
    at with lstat (a hook that is a link is named, never followed): core.hooksPath may name ~/.ssh, and its names must
    not reach the answer. A git dir that is not read (see `git`) is "outside" ("link" for a link), never looked into."""
    out = {"manager": manager, "hooks_path": None, "own": [], "folder": None}
    if layout in NOT_READ:
        out["folder"] = "link" if layout == "link" else "outside"
        return out
    if not in_repo:
        return out
    value = (_config_get(config, "core.hookspath") or "").strip()
    if value:
        rel, place = _local(root, _safe(value, os.path.expanduser, value))
        out["hooks_path"] = (rel or ".") if place != "outside" else "(outside the project)"
    else:
        rel, place = _local(root, _join(common, "hooks"))
    out["folder"] = place
    if rel is None or (out["hooks_path"] or "").startswith(".husky"):
        return out  # outside ROOT (a link on the way is refused by _listdir), or husky's own shim folder

    def hook(name):
        info = _safe(None, os.lstat, os.path.join(root, *(rel.split("/") if rel else []), name))
        return info is not None and (stat.S_ISREG(info.st_mode) or stat.S_ISLNK(info.st_mode))
    out["own"] = sorted(n for n in _listdir(root, rel) if not n.endswith(".sample") and not n.startswith(".") and hook(n))
    return out


def _pr_template(root):
    for folder in (".github", "", "docs"):
        for name in _listdir(root, folder):
            rel = (folder + "/" + name) if folder else name
            low = name.lower()
            if low == "pull_request_template.md" and _is_file(root, rel):
                return rel
            if low == "pull_request_template" and _is_dir(root, rel):
                return rel + "/"
    return None


def _repository(root):
    """(layout, a repository Git opens here, commits, dirty, dirty_unseen, configuration, common dir). Git is run in
    ROOT only for a git dir _git_layout found readable, and only when Git's own reading of it names the same git dir
    and common dir (relative paths: no stat of what it names)."""
    _GITDIR.pop(root, None)
    layout, gitdir, common, config = _git_layout(root)
    if gitdir is None:
        return layout, False, 0, False, (["index"] if layout in NOT_READ else []), [], None
    _GITDIR[root] = _safe(None, lambda: os.path.dirname(os.path.realpath(root)))  # the ceiling: see _git
    code, named = _git_text(root, "rev-parse", "--path-format=relative", "--git-dir", "--git-common-dir")
    lines = named.splitlines()
    if code == 0 and (len(lines) != 2 or [os.path.normpath(l) for l in lines] != [os.path.normpath(gitdir or "."),
                                                                                 os.path.normpath(common or ".")]):
        _GITDIR.pop(root, None)
        return "mismatch", False, 0, False, ["index"], [], None
    code, shown = _git_text(root, "rev-parse", "--is-inside-work-tree", "--show-prefix") if code == 0 else (1, "")
    in_repo = code == 0 and not shown.split("\n", 1)[-1].strip()
    commits, dirty, unseen = 0, False, []
    if in_repo:
        code, counted = _git_text(root, "rev-list", "--count", "--missing=allow-any", "HEAD")
        commits = _safe(0, int, counted.strip()) if code == 0 and counted.strip().isdigit() else 0
        if shown.startswith("true\n"):  # a bare repository has no work tree
            dirty, unseen = _dirty(root, commits, config, gitdir)
    return layout, in_repo, commits, dirty, unseen, config, common


def _files(root):
    """(every file below ROOT, left_alone, shared)."""
    ignored = _gitignored(root)
    files, left = _walk(root, ignored)
    left.update(n + "/" for n in ignored)
    left.update(n + "/" for n in ALWAYS_LEFT if _is_dir(root, n))
    patterns = _shared_patterns()
    shared = sorted(f for f in files if any(p in "/" + f.lower() + "/" for p in patterns))
    return files, sorted(left), shared


def _layout(root, files, ci_found):
    """(modules, tests, tools_missing)."""
    package_manager = "pnpm" if _is_file(root, "pnpm-lock.yaml") else "npm"
    held = _modules(root, files)
    folders = set(p for p in held if p)
    spaces = [w for w in _workspaces(root) if any(f.startswith(w + "/") for f in files if os.path.splitext(f)[1].lower() in LANGUAGES)]
    paths = sorted(folders | set(spaces))
    commands, seen = [], set()
    for command, where, hidden in ci_found:
        key = (command, where)
        if key not in seen:
            seen.add(key)
            commands.append({"command": command, "where": where + "/" if where else ".", "source": "ci", "hidden": hidden})
    covered = set((c["where"], _family(c["command"])) for c in commands)
    root_own, root_stack, root_test = _manifest(root, "", package_manager)
    infos = {"": (root_own, root_stack, root_test)}
    for path in paths:
        infos[path] = _manifest(root, path, package_manager)
    own_command = {}
    for path in [""] + paths:
        own, stack, test = infos[path]
        where = path + "/" if path else "."
        for kind, source in test:
            command = own_command.setdefault(path, _command(kind, path, package_manager))
            key = (where, _family(command))
            if key not in covered and command not in [c["command"] for c in commands]:  # the same words: listed once
                covered.add(key)
                commands.append({"command": command, "where": where, "source": source, "hidden": False})
    commands.sort(key=lambda c: SOURCE_RANK[c["source"]])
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
        listed = [c["command"] for c in commands]
        mine = own_command.get(path) if (own or not path) and own_command.get(path) in listed else None
        modules.append({"path": path + "/" if path else "./", "files": len(code_files),
                        "languages": sorted(counts, key=lambda l: (-counts[l], l)),
                        "stack": stack, "test": pool[0]["command"] if pool else mine})
    missing = sorted({w for w in (_first_word(c["command"]) for c in commands) if w and "/" not in w and shutil.which(w) is None})
    return modules, commands, missing


def _manager(root):
    if _is_dir(root, ".husky"):
        return "husky"
    if _is_file(root, "lefthook.yml") or _is_file(root, "lefthook.yaml"):
        return "lefthook"
    return "pre-commit" if _is_file(root, ".pre-commit-config.yaml") else ""


def _answer(incomplete, commits=0, dirty=False, unseen=(), modules=(), tests=(), ci=(), hooks=None, agents=(),
            pr_template=None, shared=(), left=(), missing=(), remote=None, layout="unreadable"):
    """The answer in the order of the contract; every value has its default."""
    hooks = hooks or {"manager": "", "hooks_path": None, "own": [], "folder": None}
    return {"version": VERSION, "commits": commits, "dirty": dirty, "dirty_unseen": list(unseen), "modules": list(modules),
            "tests": list(tests), "ci": list(ci), "hooks": hooks, "agent_files": list(agents), "pr_template": pr_template,
            "shared": list(shared), "left_alone": list(left), "tools_missing": list(missing), "remote": remote,
            "git": {"layout": layout}, "incomplete": [p for p in PARTS if p in incomplete]}


def _read_all(root):
    failed = set()

    def part(name, default, func, *args):
        try:
            return func(*args)
        except Exception:  # noqa: BLE001 - a fixed word; the error's text may carry the project's bytes
            failed.add(name)
            return default
    layout, in_repo, commits, dirty, unseen, config, common = part(
        "repository", ("unreadable", False, 0, False, [], [], None), _repository, root)
    if layout in NOT_READ:  # a git dir outside ROOT (or through a link): history, hooks and remote are not read
        failed.update(("repository", "hooks", "remote"))
    files, left, shared = part("files", ([], [], []), _files, root)
    ci, ci_found = part("ci", ([], []), _ci, root)
    modules, tests, missing = part("modules", ([], [], []), _layout, root, files, ci_found)
    hooks = part("hooks", None, lambda: _hooks(root, in_repo, _manager(root), layout, config, common))
    agents = part("agent_files", [], lambda: [a for a in AGENT_FILES if (_is_dir(root, a.rstrip("/")) if a.endswith("/")
                                                                          else _is_file(root, a))])
    pr_template = part("pr_template", None, _pr_template, root)
    remote = part("remote", None, lambda: _remote(config) if in_repo else None)
    return _answer(failed, commits, dirty, unseen, modules, tests, ci, hooks, agents, pr_template, shared, left, missing,
                   remote, layout)


def _clean(value):
    """Every string of `value` (a JSON value) through the shape scrub; the keys are the reader's own."""
    if isinstance(value, str):
        return _scrub_shapes(value)
    if isinstance(value, list):
        return [_clean(v) for v in value]
    if isinstance(value, dict):
        return dict((k, _clean(v)) for k, v in value.items())
    return value


def _scrubbed(answer):
    """The last line of defence: the answer with every string scrubbed, and a test command it changed marked hidden."""
    out = _clean(answer)
    for before, after in zip(answer["tests"], out["tests"]):
        after["hidden"] = bool(after["hidden"] or after["command"] != before["command"])
    return out


def read(root):
    """The whole answer for the project at `root`, a dict in the order of the contract. It never raises an
    Exception: what fails is named in `incomplete` ("reader" when the whole reading failed)."""
    try:
        return _scrubbed(_read_all(str(root)))
    except Exception:  # noqa: BLE001
        return _answer({"reader"})


def main(argv):
    if len(argv) != 2:
        sys.stderr.write("usage: adopt_read.py ROOT\n")
        return 2
    if not os.path.isdir(argv[1]):
        sys.stderr.write("adopt_read: ROOT is not a folder\n")
        return 2
    try:
        text = json.dumps(read(os.path.abspath(argv[1])), indent=2)
    except Exception:  # noqa: BLE001 - an answer JSON cannot write: still one JSON object, and it says so
        text = json.dumps(_answer({"reader"}), indent=2)
    sys.stdout.write(text + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
