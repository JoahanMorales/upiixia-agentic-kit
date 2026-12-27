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

ONLY WHAT IS PLAINLY SAFE IS PRINTED (an allow-list by word, not a list of a secret's shapes). Every string of the
answer that comes from the project's content (a test command, a job's id and name, a path, a file, folder, hook or
workspace name, a remote's slug) is split into shell words by a small tokenizer of this file (white space outside
'...' and "..." ends a word; ; & | < > ( ) outside quotes split it into pieces), and each word is printed WHOLE or
replaced WHOLE by UAK_HIDDEN, never a part of it. A word is plainly safe when all of these hold:
  - at most 64 characters, all of A-Za-z0-9 and _ . / : @ % + , - (or exactly $NAME or ${NAME}, a variable's name);
  - not a blob: no run of 20 or more of A-Za-z0-9+_- in which a letter and a digit stand side by side twice or more
    (one pass; the other allowed characters . / : @ % , end a run; x86_64-unknown-linux-gnu and
    20231201120000_create_users pass, a key's body does not). So the true width of the test: any word of at most 19
    characters, and any word of letters only up to 64, prints as a bare word whatever it is;
  - no "=", except:
      NAME=value (an environment name, [A-Za-z_][A-Za-z0-9_]*): NAME is kept and the WHOLE value is UAK_HIDDEN
        unless it is a fixed word (empty, 0, 1, true, false, yes, no, on, off, test, ci, development, production, utc,
        in any case), a number of at most 6 digits or $NAME/${NAME}: `CI=1 npm test` and `TZ=UTC pytest -q` run as
        the CI runs them;
      --option=value and -option=value (--[a-z][A-Za-z0-9.-]*, or one dash and lower case only, -[a-z][a-z0-9.-]*):
        the option is kept and the value printed when it is fixed or itself a plainly safe word (`--cov=src`,
        `-count=1`: hiding it would protect nothing that `--cov src` does not print), except for a key and its value
        (a dot in the option, --env.FOO=, or one dash then e, -efoo=: fixed words only);
      a NAME or an option whose name says it holds a secret (pass, pwd, auth, secret, token, key, credential, cookie,
        bearer, login, or a part pin, jwt, dsn, otp, sig...: PASSWORD=123456, DB_PIN=1234, --pin=1234, TOKEN=true)
        hides any value but $NAME/${NAME};
      the NAME, the option and the $NAME pass the same test as a word (characters, 64, no blob) and look like a name,
        or the WHOLE word is hidden (-eFOO=, FOO+=, FOO-BAR=, -Dx.y=, $env:FOO=, a key's body before = or ==);
  - no userinfo (scheme://...@, user:password@host, scheme://user:password with its @ cut off: only host:port is
    plain) and no query (? and # are not allowed characters);
  - no value after a secret's label in the word itself (pass:x, auth:x, key:x, pw:x, token:x...);
  - not the word after: -H; -p or -u, unless the program of that command takes something else there (HARMLESS:
    cargo, npm, npx, pnpm, pytest, go, mkdir, make, uv, tox for -p; python for -u); -a of redis-cli and -U of
    smbclient; an option, quoted or not, one dash or two, whose name says it holds a secret (--password, -token,
    "--api-key", --my-auth, --jwt, --pin...; --passWithNoTests excepted), --user, --header, --proxy-user; a label
    that ends in ":" and names one (password:, Authorization:); Bearer, Basic, Digest, token; the "=" of `name =
    value` after a secret's name; and nothing after htpasswd -b in that command. The program of a command is its
    first word that is no NAME=value, after the start, a separator (&& || | ; &) or "--";
  - not a value glued to -p, -u or -H (-pVALUE, -uUSER:VALUE, -p=VALUE), whatever the program.
A word with operators inside (2>&1, >/dev/null) is printed only when each piece is plainly safe and each operator
one of the shell's, else it is UAK_HIDDEN whole (password=x&tail gives UAK_HIDDEN: no tail). A piece that is exactly one closed CI
expression ${{ ... }} is hidden alone (`(node ${{ matrix.node }})` gives `(node UAK_HIDDEN)`). A file is read line
by line at a line feed only (a U+2028 inside a run line ends no line). A quoted word is filtered inside and rebuilt with its quotes (`bash -c 'FOO=v npm test'` gives `bash -c
'FOO=UAK_HIDDEN npm test'`), two levels of quotes deep at most (a third is hidden whole); inside a quoted string,
everything after a secret's label is hidden ("password: a b c" gives "password: UAK_HIDDEN UAK_HIDDEN UAK_HIDDEN").
A path is filtered segment by segment ("migrations/UAK_HIDDEN"). Last, the RULES of the kit's own secret-scan (read
from ../secret-scan next to this file, its shell quoting undone and its POSIX classes written for Python, never a copy
kept here; when that file cannot be read, any run of 20 or more letters, digits, _ and - instead) run over every final
string, each at most 2,000 characters by then: a word a match touches is UAK_HIDDEN whole. A test command with a
hidden word says so (`hidden`: it then needs that value from its environment to run as the CI runs it).
What this CANNOT promise: a secret with no recognisable shape that is itself a plainly safe word, as a bare positional
argument (`node t.js hunter2`), the value of an option not named above (`-k hunter2`, `--db=hunter2`) or a
NAME of at most 19 characters, is printed as it is; a value
written unquoted with a space in it is two shell words, as the shell reads it, and its second word is judged alone.
Every word that is not plain is hidden. Run lines, package scripts, Makefile recipes, tool sections, commit subjects,
branch names and configuration values other than the remote's URL and core.hooksPath are never printed.

BOUNDED AND LINEAR. Before it is processed, each string taken from the project is held to a hard length: a name (a
job's id or name, a file or folder name) 200 characters, a test command 2,000, a remote URL 500, a path 500.
A longer one is never cut and printed: a test command is not listed, a name or a path is UAK_HIDDEN, a remote's
slug is UAK_HIDDEN (and `remote` is incomplete), a core.hooksPath is not looked at; `cut.text` counts each. Every
list is capped (CAPS below; `cut.lists` counts what was left out), the walk stops at 50,000 files (`cut.files`). No
regular expression on the project's text has a quantifier before an alternation or a quantifier inside a quantified
group; the tokenizer and the filter read each character a fixed number of times. Every Git call has 5 seconds, and
all of them together 15 (a FIFO as .git/HEAD makes Git wait for ever): a call that runs out of time names
`repository` in `incomplete`.

ANY CONTENT IS READ WITHOUT FAILING. Every parse of a project's bytes (JSON, the line readers, a number, a decode)
goes through one helper that returns a default on any Exception (RecursionError and MemoryError included); every
part of the answer is read under a guard of its own, and the whole reading under one more. Whatever still fails
leaves that part at its default and names it in `incomplete` with a fixed word (never the error's text, which may
carry the project's bytes): exit 0 and one JSON object, always, for a ROOT that is a folder.

Every path in the answer is relative to ROOT and written with "/"; no absolute path, user name or e-mail
address is printed (a remote is reduced to `forge` and `slug`; a hooks folder outside ROOT is named "(outside the
project)"). Exit 2 and a message on stderr when ROOT is not a folder.

WHAT IS NOT JUDGED (UAK-496). `adopt_read.py --unjudged ROOT` prints {"found": [...], "ci": [...]}. `found` is what looks like
a test and is not in `tests`: a help to the person, by a list of words, so that it is empty proves nothing (`npm run ci`,
`./ci.sh` and `make` may run the tests). `ci` is the CI files that `ci` below does not list. Each of `found` has `kind` (command,
long, script, file, mention, or unread for a file read in part), `name` (null when it is not plainly safe), `where` (as in `tests`) and `from` (the file it was read in).
A command is one more that the CI runs, printed through the same filter as a test command, whole or not at all.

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
               holds code; sorted by path. A folder that holds no code (docs/) is not a module, nor is one whose path
               is not plainly safe (see ONLY WHAT IS PLAINLY SAFE: a consumer offers a module's path as Pilot-Paths;
               `cut.modules` counts them). The root itself is the module "./" only when code files sit directly in
               it. Each:
                 path       "server/" (ends in "/"; "./" is the root)
                 files      how many code files it holds (a known code extension; at most 50000 files are read in all)
                 languages  the languages of those files, most files first, then by name:
                            javascript typescript python go rust java kotlin ruby php csharp swift c cpp vue svelte;
                            shell only in a project with a file of none of these (see _languages)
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
                 hidden     true when a word of the command was replaced by UAK_HIDDEN (see ONLY WHAT IS PLAINLY
                            SAFE): the command then needs that value from its environment to run as the CI runs it
               A CI command is listed when one of its `&&`, `;` or `|` parts is npm/pnpm test, pytest, go test, cargo
               test, mvn test, gradle test or make test. A script or config of the same tool in the same folder as a CI
               command, or one written exactly as a command already listed, is not listed twice: the CI's wins (a
               module whose own command is that one has it as its `test`). A package.json "test" of "no test specified" is no test.
  ci           the CI files, GitHub workflows first, then gitlab, circleci, jenkins, azure. Each:
                 file   path of the file
                 kind   github, gitlab, circleci, azure or jenkins
                 jobs   for github and gitlab: [{"id", "name" (the id when the file gives none), "tests": [the test
                        commands found in its `run:` or `script:` lines, as in `tests`], "lines": how many such lines
                        it has}]; [] for the others (their lines are still searched for test commands). The lines
                        themselves are never printed (no consumer reads them)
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
               configuration with includes off. A slug with a segment that is not plainly safe (a query, a token)
               is "UAK_HIDDEN" and `incomplete` names remote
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
                 repository   commits, dirty, dirty_unseen (also for a git dir that is not read: see `git`, and when
                              a Git call ran out of time)
                 files        modules, shared, left_alone (the walk of the folder)
                 ci           ci (and the CI's test commands)
                 modules      modules, tests, tools_missing
                 hooks        hooks (also for a git dir that is not read)
                 agent_files  agent_files
                 pr_template  pr_template
                 remote       remote (also for a git dir that is not read, and for a slug that is hidden)
                 reader       everything: the whole answer holds its defaults
  cut          what was left out or not read because of a bound, {} when nothing was; only these keys, in this
               order, each present only when not 0:
                 files    50000: the walk stopped at that many files; files past them are not counted or listed
                 text     how many strings were longer than their hard length (see BOUNDED)
                 lists    how many items the caps left out of the answer's lists
                 modules  how many folders holding code were no module because their path is not plainly safe
"""
import bisect
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import threading
import time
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
SHELL = {".sh": "shell", ".bash": "shell"}
AGENT_FILES = ("AGENTS.md", "CLAUDE.md", ".claude/settings.json", ".claude/CLAUDE.md", "GEMINI.md", ".cursor/rules/",
               ".github/copilot-instructions.md")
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
OUTSIDE = "(outside the project)"
# THE HARD LENGTHS (see BOUNDED in the docstring): a string of the project longer than its length is never processed
# further nor printed (UAK_HIDDEN in its place, or not listed), and `cut.text` counts it.
MAX_WORD = 64
MAX_NAME = 200
MAX_COMMAND = 2000
MAX_URL = 500
MAX_PATH = 500
# How many items each list of the answer holds at most; what is left out is counted in `cut.lists`.
CAPS = {"ci": 50, "jobs": 100, "job_tests": 20, "tests": 100, "modules": 200, "workspaces": 200, "own": 100, "shared": 500,
        "left_alone": 200}
CUT_KEYS = ("files", "text", "lists", "modules")
GIT_TIMEOUT = 5    # seconds for one Git call
GIT_BUDGET = 15    # seconds for every Git call of one reading together
LETTERS = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz")
DIGITS = frozenset("0123456789")
WORD_CHARS = LETTERS | DIGITS | frozenset("_./:@%+,-")
BLOB_CHARS = LETTERS | DIGITS | frozenset("+_-")
SPACES = frozenset(" \t\r\n\f\v")
OPERATORS = frozenset(";&|<>()")
SHELL_OPS = ("&&", "||", "|", ";", "&", ">", ">>", "<", "<<", ">&", "<&", "&>", "&>>", "(", ")", ";;", "|&")
FIXED = frozenset(("", "0", "1", "true", "false", "yes", "no", "on", "off", "test", "ci", "development", "production", "utc"))
SECRET_PARTS = ("pass", "pwd", "auth", "secret", "token", "key", "credential", "cookie", "bearer", "login")
LABEL_PARTS = SECRET_PARTS + ("pw",)
SECRET_SHORT = ("pin", "jwt", "dsn", "otp")  # whole parts of a name (DB_PIN, --jwt, SENTRY_DSN); a part starting sig too
SECRET_LONG = ("--user", "--header", "--proxy-user")  # options whose value is a secret though their name says none
NOT_SECRET = ("passwithnotests", "pass-with-no-tests")
SECRET_WORDS = ("bearer", "basic", "token", "digest")
LOWER = frozenset("abcdefghijklmnopqrstuvwxyz")
SEPARATORS = ("&&", "||", "|", ";", "&", "|&", ";;", "(", ")")  # a new command starts after one (redirections do not)
# -p and -u: the word after them (or glued to them) is hidden, as mysql, curl, sshpass, docker login, mongosh and most
# programs read a password or a user:password there; for these programs they mean something else and print (-p: cargo
# a package, npm and npx a package, pytest a plugin, go a count, mkdir parents, make its database, uv a Python, tox
# parallel; -u: python unbuffered). -H is hidden everywhere.
HARMLESS = {"p": frozenset(("cargo", "npm", "npx", "pnpm", "pytest", "py.test", "go", "mkdir", "make", "uv", "tox")),
            "u": frozenset(("python", "python3"))}
# the word after these options of these programs is a secret: a password (redis-cli -a), user%password (smbclient -U)
PROGRAM_SECRETS = {"redis-cli": ("-a",), "smbclient": ("-U",)}
REST_SECRET = {"htpasswd": "b"}  # htpasswd -b FILE USER PASSWORD: the rest of that command is hidden
# Only when ../secret-scan cannot be read: any run that could be a key's body.
FALLBACK_RULE = ("FALLBACK", re.compile(r"[A-Za-z0-9_-]{20,}"))
POSIX_CLASSES = (("[:space:]", " \\t\\n\\r\\f\\v"), ("[:alnum:]", "A-Za-z0-9"), ("[:alpha:]", "A-Za-z"), ("[:digit:]", "0-9"),
                 ("[:upper:]", "A-Z"), ("[:lower:]", "a-z"), ("[:xdigit:]", "0-9A-Fa-f"))
_RULES = []
_STATE = threading.local()  # the reading under way: cut, Git's deadline, what was hidden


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


def _count(key, n=1):
    """Adds n to `cut[key]` of the reading under way (nothing when no reading is under way: a direct call)."""
    cut = getattr(_STATE, "cut", None)
    if cut is not None:
        cut[key] = cut.get(key, 0) + n


def _skip_quoted(text, i):
    """The index after the quoted part ('...' or "..." with its backslashes), the escaped character or the CI
    expression ${{ ... }} that starts at text[i]; len(text) + 1 when it is not closed; None when none starts there."""
    n, c = len(text), text[i]
    if c == "\\":
        return i + 2
    if c == "'":
        end = text.find("'", i + 1)
        return n + 1 if end < 0 else end + 1
    if c == '"':
        i += 1
        while i < n and text[i] != '"':
            i += 2 if text[i] == "\\" else 1
        return n + 1 if i >= n else i + 1
    if text.startswith("${{", i):
        end = text.find("}}", i + 3)
        return n + 1 if end < 0 else end + 2
    return None


def _chunks(text):
    """[(start, end)] of the words of `text`: split at white space outside quotes. Every index is passed once."""
    spans, i, n = [], 0, len(text)
    while i < n:
        if text[i] in SPACES:
            i += 1
            continue
        start = i
        while i < n and text[i] not in SPACES:
            i = _skip_quoted(text, i) or i + 1
        spans.append((start, min(i, n)))
    return spans


def _pieces(chunk):
    """[(is an operator, text)] of one word split at the shell's operator characters ; & | < > ( ) outside quotes."""
    out, i, start, n = [], 0, 0, len(chunk)
    while i < n:
        if chunk[i] in OPERATORS:
            if i > start:
                out.append((False, chunk[start:i]))
            j = i
            while j < n and chunk[j] in OPERATORS:
                j += 1
            out.append((True, chunk[i:j]))
            i = start = j
        else:
            i = _skip_quoted(chunk, i) or i + 1
    if start < n:
        out.append((False, chunk[start:]))
    return out


def _quoted(word):
    """The inside of a word that is exactly one closed '...' or "..." part, else None."""
    if len(word) >= 2 and word[0] in "'\"" and word[-1] == word[0] and _skip_quoted(word, 0) == len(word):
        return word[1:-1]
    return None


def _identifier(name):
    """An environment name: [A-Za-z_][A-Za-z0-9_]*, at most 64 characters, not a blob (a key's body is no name)."""
    return (0 < len(name) <= MAX_WORD and name[0] in LETTERS | {"_"} and all(c in LETTERS or c in DIGITS or c == "_" for c in name)
            and not _blob(name))


def _option(name):
    """A long option's name: --[a-z][A-Za-z0-9.-]* or, Go and Java style, -[a-z][a-z0-9.-]* (one dash, lower case:
    -eFOO is docker's -e FOO, no option); at most 64 characters, not a blob."""
    if name.startswith("--"):
        body, allowed = name[2:], LETTERS | DIGITS | frozenset(".-")
    elif name.startswith("-"):
        body, allowed = name[1:], LOWER | DIGITS | frozenset(".-")
    else:
        return False
    return 0 < len(name) <= MAX_WORD and body[:1] in LOWER and all(c in allowed for c in body) and not _blob(name)


def _variable(word):
    """$NAME or ${NAME}: the name of another variable, never a value (the name passes _identifier)."""
    if word.startswith("${") and word.endswith("}"):
        return _identifier(word[2:-1])
    return word.startswith("$") and _identifier(word[1:])


def _fixed(value):
    """A value that cannot carry a secret: a fixed word (any case), a number of at most 6 digits, or a variable."""
    return value.lower() in FIXED or (0 < len(value) <= 6 and all(c in DIGITS for c in value)) or _variable(value)


def _secret_name(name):
    """True when a variable's or an option's name says it holds a secret: it holds pass, pwd, auth, secret, token, key,
    credential, cookie, bearer or login, or a part (between _ - .) is pin, jwt, dsn or otp or starts with sig;
    --passWithNoTests excepted."""
    low = name.lower().lstrip("-")
    if low in NOT_SECRET:
        return False
    if any(p in low for p in SECRET_PARTS):
        return True
    return any(p in SECRET_SHORT or p.startswith("sig") for p in low.replace("-", "_").replace(".", "_").split("_"))


def _secret_option(name):
    """An option (-x or --x, no =) whose next word is a secret."""
    return _option(name) and (name.lower() in SECRET_LONG or _secret_name(name))


def _unquoted(word):
    inner = _quoted(word)
    return word if inner is None else inner


def _program(word):
    """The program a command word names: its unquoted last path segment, in lower case."""
    return _unquoted(word).rsplit("/", 1)[-1].lower()


def _expression(piece):
    """True when the piece is exactly one closed CI expression ${{ ... }}: hidden alone, never a tail of anything."""
    return piece.startswith("${{") and _skip_quoted(piece, 0) == len(piece)


def _blob(word):
    """True when the word holds a run of 20 or more letters, digits, +, _ and - in which a letter and a digit stand
    side by side at least twice (aB3dE5...: the body of a key, a hash): a name such as x86_64-unknown-linux-gnu or
    20231201120000_create_users has fewer. One pass."""
    run = changes = 0
    last = ""
    for c in word:
        if c in BLOB_CHARS:
            run += 1
            kind = "d" if c in DIGITS else ("a" if c in LETTERS else "")
            if kind and last and kind != last:
                changes += 1
            last = kind
            if run >= 20 and changes >= 2:
                return True
        else:
            run = changes = 0
            last = ""
    return False


def _plain_word(word):
    """The test of a plainly safe word (see ONLY WHAT IS PLAINLY SAFE in the docstring): short, of the allowed characters only, not a
    blob, no userinfo, no value after a secret's label (pass:x)."""
    if not 0 < len(word) <= MAX_WORD or any(c not in WORD_CHARS for c in word) or _blob(word):
        return False
    if "@" in word and ("://" in word or ":" in word.split("@", 1)[0]):
        return False  # scheme://user@host, user:password@host
    scheme = word.find("://")
    if scheme >= 0:
        authority = word[scheme + 3:].split("/", 1)[0]
        if ":" in authority and any(c not in DIGITS for c in authority.split(":", 1)[1]):
            return False  # scheme://user:password (its @ cut off by an operator): only host:port is plain
    colon = word.find(":")
    if 0 <= colon < len(word) - 1 and any(p in word[:colon].lower() for p in LABEL_PARTS):
        return False  # pass:x, auth:x, key:x, pw:x
    return True


def _trigger(word, program, prev):
    """True when the word says the next one is a secret: -H; -u or -p unless the program takes something else there
    (HARMLESS); an option of the program that takes one (PROGRAM_SECRETS); an option, quoted or not, one dash or
    two, that names one (--token, -api-key, "--password", --my-auth, --pin...); a secret's label (password:,
    Authorization:); Bearer, Basic, Digest, token; "=" after a secret's name (token = VALUE)."""
    word = _unquoted(word)
    low = word.lower()
    if word == "-H" or low in SECRET_WORDS or (word in ("-u", "-p") and program not in HARMLESS[word[1]]):
        return True
    if word in PROGRAM_SECRETS.get(program, ()) or _secret_option(word):
        return True
    if word == "=" and _secret_name(_unquoted(prev)):
        return True
    return low.endswith(":") and any(p in low[:-1] for p in LABEL_PARTS)


def _glued(word):
    """-pVALUE, -uUSER:VALUE, -p=VALUE, -HHEADER: a value glued to -p, -u or -H, for every program (-ptoken123 is
    mysql's password "token123", not an option named ptoken123)."""
    return len(word) > 2 and word[0] == "-" and word[1] in "upH"


def _word(word, depth, program=None):
    """(the word as printed, whether it was hidden): whole, or MARK whole. NAME=value keeps NAME and hides the value
    unless it is a fixed word; --option=value (and -option=value) keeps the option and prints the value when it is a
    plainly safe word; a secret's name, or a key and its value (--env.X=, -eX=), hide any value but the name of another
    variable (TOKEN=$TOKEN); a NAME or an option
    that is not plainly a name hides the whole word. A quoted word is filtered inside (two levels deep at most)."""
    inner = _quoted(word)
    if inner is not None:
        if depth >= 2:
            return MARK, True
        shown, hidden = _filtered(inner, depth + 1)
        return word[0] + shown + word[-1], hidden
    if _glued(word):
        return MARK, True
    if word == "=":  # `name = value`: the = alone says nothing (after a secret's name the next word is hidden)
        return word, False
    name, eq, value = word.partition("=")
    if eq:
        bare = _unquoted(value)
        if (_option(name) or _identifier(name)) and _variable(bare):
            return word, False
        if _option(name):
            keyed = "." in name or (name[1] != "-" and name.startswith("-e"))  # --env.FOO=v, -efoo=v: a key, its value
            if not _secret_name(name) and (_fixed(bare) or (not keyed and _plain_word(bare))):
                return word, False
            return name + "=" + MARK, True
        if _identifier(name):
            if not _secret_name(name) and _fixed(bare):
                return word, False
            return name + "=" + MARK, True
        return MARK, True
    if _variable(word):
        return word, False
    if not _plain_word(word):
        return MARK, True
    return word, False


def _chunk(chunk, depth, program=None):
    """One word between white space, split at operators (2>&1, >/dev/null): printed whole when every piece is plainly
    safe and every operator one of the shell's, else MARK whole, so no tail of a value cut at & ; | < > is printed. A
    piece that is exactly one CI expression ${{ ... }} is closed, so it alone is hidden ("(node ${{ x }})")."""
    pieces = _pieces(chunk)
    if len(pieces) == 1 and not pieces[0][0]:
        return _word(chunk, depth, program)
    out, hidden = [], False
    for is_op, piece in pieces:
        if is_op:
            if piece not in SHELL_OPS:
                return MARK, True
            out.append(piece)
        elif _expression(piece):
            out.append(MARK)
            hidden = True
        elif _word(piece, depth, program)[1]:
            return MARK, True
        else:
            out.append(piece)
    return "".join(out), hidden


def _next_program(program, chunk):
    """The program of the command after this word: none after a separator (&& ; | ...) or after "--" (the words that
    follow belong to another program); the first word that is no NAME=value names it."""
    if chunk == "--":
        return None
    for is_op, piece in _pieces(chunk):
        if is_op:
            program = None if piece in SEPARATORS else program
        elif program is None and not _assignment(piece):
            program = _program(piece)
    return program


def _filtered(text, depth=0):
    """(text with every word that is not plainly safe replaced WHOLE by MARK, whether one was): the allow-list by word
    of ONLY WHAT IS PLAINLY SAFE in the docstring. Linear in the length of the text (each level of quotes reads it once
    more, two at most). hide: 1 the next word, 2 the rest of a quoted string, 3 the rest of this command."""
    out, last, hidden, hide, program, prev = [], 0, False, 0, None, ""
    for start, end in _chunks(text):
        chunk = text[start:end]
        if hide == 3 and chunk in SEPARATORS:
            hide = 0
        shown, was = (MARK, True) if hide else _chunk(chunk, depth, program)
        if hide in (0, 1):  # inside a quoted string, everything after a secret's label is the secret
            rest = program in REST_SECRET and chunk[:1] == "-" and REST_SECRET[program] in chunk
            hide = 3 if rest else ((2 if depth else 1) if _trigger(chunk, program, prev) else 0)
        program, prev = _next_program(program, chunk), chunk
        out.append(text[last:start])
        out.append(shown)
        last, hidden = end, hidden or was
    out.append(text[last:])
    return "".join(out), hidden


def _assignment(word):
    name, eq, _ = word.partition("=")
    return bool(eq) and _identifier(name)


def _bare(part):
    """A shell part without the NAME=value words before its command."""
    for start, end in _chunks(part):
        if not _assignment(part[start:end]):
            return part[start:]
    return ""


def _is_test(part):
    """True when the part runs a test tool of the contract: npm or pnpm test (options before it), pytest, python -m
    pytest, go test, cargo test, mvn, gradle or make with a word test. Word by word, no regular expression."""
    bare = _bare(part)
    words = [bare[s:e] for s, e in _chunks(bare)]
    if not words:
        return False
    head, rest = words[0], words[1:]
    if head in ("npm", "pnpm"):
        k = 0
        while k < len(rest) and rest[k].startswith("-"):
            takes = rest[k] in ("--prefix", "--dir", "--filter", "-C") and k + 1 < len(rest) and not rest[k + 1].startswith("-")
            k += 2 if takes else 1
        if k < len(rest) and rest[k] == "run":
            k += 1
        return k < len(rest) and rest[k] == "test"
    if head in ("python", "python3"):
        return rest[:2] == ["-m", "pytest"]
    if head in ("go", "cargo"):
        return rest[:1] == ["test"]
    if head in ("mvn", "./mvn", "mvnw", "./mvnw", "gradle", "./gradle", "gradlew", "./gradlew", "make"):
        return "test" in rest
    return head == "pytest"


def _segment(text):
    """A name (a file, a folder, a job id, a hook): itself when it is a plainly safe word, else MARK."""
    if len(text) > MAX_NAME:
        _count("text")
        return MARK
    return text if _plain_word(text) else MARK


def _path(text):
    """A relative path: each segment itself when it is a plainly safe word, else MARK; MARK when it is too long."""
    if len(text) > MAX_PATH:
        _count("text")
        return MARK
    return "/".join(part if not part or _plain_word(part) else MARK for part in text.split("/"))


def _plain_path(text):
    """A path printed as it is: each segment plainly safe, and no rule of the kit's secret-scan matches it."""
    return all(_plain_word(part) for part in text.split("/")) and not _backstop(text)[1]


def _name(text):
    """A name written by the project (a job's): filtered word by word; MARK when it is too long."""
    if len(text) > MAX_NAME:
        _count("text")
        return MARK
    return _filtered(text)[0]


def _backstop(text):
    """(text, hidden): the LAST line, the kit's secret rules over a final string of at most MAX_COMMAND characters
    (each rule's cost on 2,000 characters is pinned by the test); every word a match touches becomes MARK whole."""
    if len(text) > MAX_COMMAND:
        return MARK, True
    covered = [0] * (len(text) + 1)
    for _, rule in _secret_rules():
        for match in rule.finditer(text):
            covered[match.start()] += 1
            covered[match.end()] -= 1
    inside, depth = [], 0
    for value in covered[:-1]:
        depth += value
        inside.append(depth > 0)
    if not any(inside):
        return text, False
    out, last = [], 0
    for start, end in _chunks(text):
        if any(inside[start:end]):
            out.append(text[last:start] + MARK)
            last = end
    out.append(text[last:])
    return "".join(out), True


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
    return _run_git([program, "-C", root, "-c", "core.fsmonitor="] + list(args), env)


def _run_git(argv, env):
    """(returncode, stdout) of one Git call, within GIT_TIMEOUT and what is left of the reading's GIT_BUDGET (a FIFO
    as .git/HEAD makes Git wait for ever; with no time left the call times out at once); a call that runs out of time
    marks the reading (`incomplete` then names the repository)."""
    deadline = getattr(_STATE, "deadline", None)
    wait = GIT_TIMEOUT if deadline is None else min(GIT_TIMEOUT, deadline - time.monotonic())
    try:
        done = subprocess.run(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env,
                              timeout=wait)
        return done.returncode, done.stdout
    except subprocess.TimeoutExpired:
        _STATE.git_late = True
        return 1, b""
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
    code, listed = _run_git([program, "config", "--file", os.path.join(root, *rel.split("/")), "--no-includes", "-z",
                             "--list"], env)
    if code:
        return None
    items = []
    for entry in listed.split(b"\0"):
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
        size = next((m for m in (re.match(r"\s*size: (\d+)(?!\S)", l) for l in lines) if m), None)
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


def _rest_is_empty(text):
    """True when `text` is only white space, then perhaps a comment (# ...)."""
    rest = text.lstrip()
    return not rest or rest[0] == "#"


def _is_key(text, key):
    """True for the line `key:` with nothing after it but a comment (jobs:, steps:, packages:)."""
    return text.startswith(key + ":") and _rest_is_empty(text[len(key) + 1:])


def _key_name(text, quotes):
    """The NAME of a line `NAME:` (letters, digits, _ . -; in quotes when `quotes`) with nothing after it but a
    comment, else None. No regular expression: a name of 50,000 letters is read once."""
    quote = text[0] if quotes and text[:1] in ("'", '"') else ""
    i = j = len(quote)
    while j < len(text) and (text[j].isalnum() or text[j] in "_.-"):
        j += 1
    if j == i or not text.startswith(quote, j):
        return None
    rest = text[j + len(quote):].lstrip() if quotes else text[j:]
    return text[i:j] if rest[:1] == ":" and _rest_is_empty(rest[1:]) else None


def _is_header(value):
    """A YAML block scalar's header: | or >, then perhaps + or -, perhaps one digit, then perhaps a comment."""
    if value[:1] not in ("|", ">"):
        return False
    i = 1 + (value[1:2] in ("+", "-") and value[1:2] != "")
    i += value[i:i + 1].isdigit()
    return _rest_is_empty(value[i:])


def _split(line):
    """The parts of a shell line between `&&`, `||`, `;` and `|` that are outside quotes: a command inside a quoted
    string (`echo "cd server && npm test"`) is text, not a command."""
    parts, start, i, n = [], 0, 0, len(line)
    while i < n:
        ch = line[i]
        if ch in "'\"":
            end = line.find(ch, i + 1)
            i = n if end < 0 else end + 1
        elif ch in ";|" or line.startswith("&&", i):
            parts.append(line[start:i])
            i += 2 if line.startswith(("&&", "||"), i) else 1
            start = i
        else:
            i += 1
    parts.append(line[start:])
    return parts


def _tests_in(line, cur):
    """(commands, folder): the test commands of one shell line as (command, folder, hidden), and the folder a `cd`
    left us in. `cur` is "" or a relative folder; a command found after `cd server &&` is written `cd server && npm
    test`. A command is printed through the word filter (_filtered); one longer than MAX_COMMAND is not listed
    (`cut.text` counts it), so no command is ever cut."""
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
        if _is_test(part):
            command = ("cd %s && " % cur if cur else "") + part
            if len(command) > MAX_COMMAND:
                _count("text")
                _near("long", None, cur)
                continue
            shown, hidden = _filtered(command)
            found.append((shown, cur, hidden))
        elif getattr(_STATE, "near", None) is not None and _looks_like_a_test(part):
            command = ("cd %s && " % cur if cur else "") + part
            _near("long" if len(command) > MAX_COMMAND else "command", command, cur)
    return found, cur


TEST_WORDS = frozenset("""test tests testing unittest unittests spec specs e2e pytest bats nox tox jest vitest mocha ava jasmine karma
 cypress playwright rspec phpunit pest ctest minitest nose2 nosetests behave cucumber selenium gotestsum nextest junit coverage""".split())
NO_TEST = frozenset("latest greatest contest fastest attest protest".split())
# Programs that only name, read, move or check the form of a test's files.
NOT_TESTERS = frozenset("""echo printf cd export set test [ [[ mkdir rm cp mv ls cat chmod tar zip git curl wget pip pip3 pipx apt apt-get apk
 brew shellcheck shfmt eslint prettier ruff black flake8 isort mypy pylint codecov""".split())
FETCHES = frozenset("install i ci add get restore download uninstall".split())


def _test_word(text):
    """True when a part of a word (split at what is no letter or digit) is one for a test: tests, run_tests, RunTests."""
    return any(p in TEST_WORDS or re.match(r"test(s|suite|suites|runner|case|cases|all|unit|\d+)$", p) is not None
               or (p.endswith(("test", "tests")) and p not in NO_TEST and p[:-1] not in NO_TEST)
               for p in re.split(r"[^a-z0-9]+", text.lower()))


def _looks_like_a_test(part, line=False):
    """True when a shell part that is no test command of the contract still looks like one: by a word of it, or by what a
    build tool does at that word (make check, mvn verify, gradle build). Not what only fetches, reads or names tests.
    With `line` it is any line of a CI file, whose first word may be a key (unit-tests:) or a call (stage('Tests'))."""
    bare = _bare(part[:MAX_COMMAND])
    words = [bare[s:e].strip("'\"") for s, e in _chunks(bare)]
    while words and words[0] in ("sudo", "env", "exec", "time", "if", "then", "!", "do", "-"):
        words = words[1:]
    if not words or words[0].startswith("#") or words[0] in NOT_TESTERS or (words[0] in ("bash", "sh") and "-n" in words[1:]):
        return False
    if not line and (words[0].endswith(":") or "(" in words[0]):
        return False
    head = words[0].rsplit("/", 1)[-1]
    does = {"make": ("check",), "mvn": ("verify", "install"), "mvnw": ("verify", "install"), "gradle": ("check", "build"),
            "gradlew": ("check", "build"), "rake": ("spec",)}.get(head, ())
    for word in words:
        if word in does or _test_word(word):
            return True
        if word in FETCHES:
            return False
    return False


def _near(kind, name, where):
    """Notes one thing that looks like a test (only under unjudged())."""
    near = getattr(_STATE, "near", None)
    if near is None:
        return
    if kind == "long" or name is None:
        name = None
    else:
        shown, hidden = _filtered(name)
        shown, caught = _backstop(shown)
        name = None if hidden or caught or MARK in shown or any(ord(c) < 32 or ord(c) == 127 for c in shown) else shown
    near.append({"kind": kind, "name": name, "where": where + "/" if where else ".", "from": getattr(_STATE, "source", None)})


def _lines(text):
    """The lines of a file, split at a line feed only: a U+2028 or a form feed inside a run line is no line end, as YAML
    reads it; a carriage return before the line feed is dropped (a Windows checkout: sh 'make test'\\r would keep its
    closing quote)."""
    return [line[:-1] if line.endswith("\r") else line for line in text.split("\n")]


def _github(text):
    """[(id, name, number of run lines, [(command, folder, hidden)])] of one workflow file."""
    lines = _lines(text)
    start = next((i for i, raw in enumerate(lines) if _is_key(raw, "jobs")), None)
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
        head = _key_name(text_, True) if ind == job_indent else None
        if head:
            bodies.append((head, []))
        elif bodies:
            bodies[-1][1].append(raw)
    jobs = []
    for job_id, body in bodies:
        field = min([_indent(r) for r in body if r.strip() and not r.strip().startswith("#")] or [0])
        name, run, tests, k = "", [0], [], 0
        while k < len(body):
            raw = body[k]
            ind, text_ = _indent(raw), raw.strip()
            if ind == field and text_.startswith("name:"):
                name = _value(text_[5:])
            if ind == field and _is_key(text_, "steps"):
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
        jobs.append((job_id, name or job_id, run[0], tests))
    return jobs


def _step(step, run, tests):
    """One step of a workflow job: its `run:` lines are counted in run[0], the test commands in them added to `tests`
    (the lines themselves are never printed)."""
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
                run[0] += 1
                found, cur = _tests_in(text_, cur)
                tests.extend(found)
            continue
        k += 1


def _gitlab(text):
    lines = _lines(text)
    jobs, k = [], 0
    while k < len(lines):
        head = _key_name(lines[k], False)
        k += 1
        if not head:
            continue
        body = []
        while k < len(lines) and (not lines[k].strip() or lines[k].strip().startswith("#") or _indent(lines[k]) > 0):
            body.append(lines[k])
            k += 1
        job_id = head
        if job_id in GITLAB_RESERVED or job_id.startswith("."):
            continue
        field = min([_indent(r) for r in body if r.strip() and not r.strip().startswith("#")] or [0])
        run, tests, j = 0, [], 0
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
                    run += 1
                    found, cur = _tests_in(text_, cur)
                    tests.extend(found)
            break
        if run:
            jobs.append((job_id, job_id, run, tests))
    return jobs


def _loose(text):
    """The test commands of a CI file read line by line, with no structure (circleci, azure, jenkins)."""
    out = []
    for raw in _lines(text):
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
        for job_id, name, count, found in parsed:
            tests.extend(found)
            if len(jobs) >= CAPS["jobs"]:
                _count("lists")
                continue
            mine = [command for command, _, _ in found]
            if len(mine) > CAPS["job_tests"]:
                _count("lists", len(mine) - CAPS["job_tests"])
            jobs.append({"id": job_id, "name": name, "tests": mine[:CAPS["job_tests"]], "lines": count})
        for found in loose or []:
            tests.append(found)
        entries.append({"file": rel, "kind": kind, "jobs": jobs})

    flows = [n for n in _listdir(root, ".github/workflows") if n.endswith((".yml", ".yaml"))
             and _is_file(root, ".github/workflows/" + n)]
    if len(flows) > CAPS["ci"]:
        _count("lists", len(flows) - CAPS["ci"])  # not even read
    for name in flows[:CAPS["ci"]]:
        _STATE.source = ".github/workflows/" + name
        add(".github/workflows/" + name, "github", _safe([], _github, _read(root, ".github/workflows/" + name)))
    for rel, kind, parser in ((".gitlab-ci.yml", "gitlab", _gitlab), (".circleci/config.yml", "circleci", None),
                              ("Jenkinsfile", "jenkins", None), ("azure-pipelines.yml", "azure", None)):
        if _is_file(root, rel):
            text, _STATE.source = _read(root, rel), rel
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
    if len(files) > MAX_FILES or (stack and len(files) >= MAX_FILES):
        _count("files", MAX_FILES - (getattr(_STATE, "cut", None) or {}).get("files", 0))  # said: cut.files = the cap
    return files[:MAX_FILES], left


def _gitignored(root):
    """The folders of ROOT that its .gitignore names with a plain name or path (no pattern characters, nothing that
    leaves ROOT: ".." or, on Windows, a drive)."""
    def lines():
        out = set()
        for raw in _lines(_read(root, ".gitignore")):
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
        for raw in _lines(_read(root, "pnpm-workspace.yaml")):
            if _is_key(raw, "packages"):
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
    if len(out) > CAPS["workspaces"]:
        _count("lists", len(out) - CAPS["workspaces"])
    return out[:CAPS["workspaces"]]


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


def _languages(files):
    """The code extensions of this project. Shell scripts are its code only when it has no other (UAK-496): beside another
    language they are its helpers, and scripts/ would be its smallest module, take the root's test and be the pilot proposed."""
    return LANGUAGES if any(os.path.splitext(f)[1].lower() in LANGUAGES for f in files) else SHELL


def _modules(root, files):
    """Each folder that holds code, as (path, [code files]); the root as "" when code sits directly in it."""
    held, known = {}, _languages(files)
    for rel in files:
        ext = os.path.splitext(rel)[1].lower()
        if ext not in known:
            continue
        top = rel.split("/")[0] if "/" in rel else ""
        if top.startswith("."):
            continue
        held.setdefault(top, []).append(rel)
    return held


def _remote(config):
    """The contract's `remote`, from the repository's own configuration listed with includes off (`git remote` would
    read the includes): `origin`'s URL, else the first remote's (the last URL a remote is given wins, as in Git). Read
    with plain string operations: the host is what follows the LAST @ (a password may hold a /), the slug is printed
    only when each of its segments is a plainly safe word, else it is UAK_HIDDEN (and `remote` is incomplete)."""
    urls = {}
    for key, value in config:
        if key.startswith("remote.") and key.endswith(".url") and len(key) > 11:
            urls[key[7:-4]] = value
    if not urls:
        return None
    url = (urls["origin"] if "origin" in urls else next(iter(urls.values()))).strip()
    long_url = len(url) > MAX_URL
    if long_url:
        _count("text")
        url = url[:MAX_URL]
    scheme = url.find("://")
    if scheme > 0:
        rest = url[scheme + 3:]
        rest = rest[rest.rfind("@") + 1:]
        host, _, path = rest.partition("/")
        host = host[:host.find(":")] if ":" in host else host
    else:
        rest = url[url.rfind("@") + 1:]
        colon = rest.find(":")
        if colon <= 0:
            return None
        host, path = rest[:colon], rest[colon + 1:]
        if path.startswith("\\") or any(not (c in LETTERS or c in DIGITS or c in ".-") for c in host):
            return None
    host = host.lower()
    if "." not in host:
        return None
    path = path[:-1] if path.endswith("/") else path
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
    if long_url or not _plain_path(path):
        _STATE.remote_hidden = True
        return {"forge": forge, "slug": MARK}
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
    if len(value) > MAX_PATH:  # never looked at: Git cannot use such a path either
        _count("text")
        out["hooks_path"], out["folder"] = MARK, "outside"
        return out
    if value:
        rel, place = _local(root, _safe(value, os.path.expanduser, value))
        out["hooks_path"] = (rel or ".") if place != "outside" else OUTSIDE
    else:
        rel, place = _local(root, _join(common, "hooks"))
    out["folder"] = place
    if rel is None or (out["hooks_path"] or "").startswith(".husky"):
        return out  # outside ROOT (a link on the way is refused by _listdir), or husky's own shim folder

    def hook(name):
        info = _safe(None, os.lstat, os.path.join(root, *(rel.split("/") if rel else []), name))
        return info is not None and (stat.S_ISREG(info.st_mode) or stat.S_ISLNK(info.st_mode))
    own = sorted(n for n in _listdir(root, rel) if not n.endswith(".sample") and not n.startswith(".") and hook(n))
    if len(own) > CAPS["own"]:
        _count("lists", len(own) - CAPS["own"])
    out["own"] = own[:CAPS["own"]]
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
    left = sorted(left)
    for name, items in (("shared", shared), ("left_alone", left)):
        if len(items) > CAPS[name]:
            _count("lists", len(items) - CAPS[name])
    return files, left[:CAPS["left_alone"]], shared[:CAPS["shared"]]


def _layout(root, files, ci_found):
    """(modules, tests, tools_missing). A folder that holds code and whose path is not plainly safe (see ONLY WHAT IS PLAINLY SAFE) is
    no module and gets no test command of its own: it is counted in `cut.modules` (its path would be offered as a
    Pilot-Paths value). The files below a folder are counted with one sort and a binary search per folder."""
    package_manager = "pnpm" if _is_file(root, "pnpm-lock.yaml") else "npm"
    held = _modules(root, files)
    known = _languages(files)
    order = sorted(f for f in files if os.path.splitext(f)[1].lower() in known)
    names = sorted(set(known.values()))
    sums = dict((lang, [0]) for lang in names)
    for f in order:
        lang = known[os.path.splitext(f)[1].lower()]
        for name in names:
            sums[name].append(sums[name][-1] + (name == lang))

    def below(path):
        """{language: number of code files} below the folder `path`."""
        lo, hi = bisect.bisect_left(order, path + "/"), bisect.bisect_left(order, path + "0")  # "0" follows "/"
        return dict((n, sums[n][hi] - sums[n][lo]) for n in names if sums[n][hi] > sums[n][lo])
    tops = [p for p in held if p]
    spaces = [w for w in _workspaces(root) if below(w)]
    bad = set(p for p in tops + spaces if not _plain_path(p))
    if bad:
        _count("modules", len(bad))
    paths = sorted((set(tops) | set(spaces)) - bad)
    if len(paths) > CAPS["modules"]:
        _count("lists", len(paths) - CAPS["modules"])
        paths = paths[:CAPS["modules"]]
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
    if len(commands) > CAPS["tests"]:
        _count("lists", len(commands) - CAPS["tests"])
        commands = commands[:CAPS["tests"]]
    modules = []
    for path in ([""] if held.get("") else []) + paths:
        if path:
            counts = below(path)
        else:
            counts = {}
            for f in held[""]:
                lang = known[os.path.splitext(f)[1].lower()]
                counts[lang] = counts.get(lang, 0) + 1
        if not counts:
            continue
        own, stack, test = infos.get(path, (False, "", []))
        where = path + "/" if path else "."
        if not own and path:
            stack = root_stack
        pool = [c for c in commands if c["where"] == where] if (own or not path) else [c for c in commands if c["where"] == "."]
        listed = [c["command"] for c in commands]
        mine = own_command.get(path) if (own or not path) and own_command.get(path) in listed else None
        modules.append({"path": path + "/" if path else "./", "files": sum(counts.values()),
                        "languages": sorted(counts, key=lambda l: (-counts[l], l)),
                        "stack": stack, "test": pool[0]["command"] if pool else mine})
    missing = sorted({w for w in (_first_word(c["command"]) for c in commands)
                      if w and "/" not in w and MARK not in w and shutil.which(w) is None})
    return modules, commands, missing


def _manager(root):
    if _is_dir(root, ".husky"):
        return "husky"
    if _is_file(root, "lefthook.yml") or _is_file(root, "lefthook.yaml"):
        return "lefthook"
    return "pre-commit" if _is_file(root, ".pre-commit-config.yaml") else ""


def _answer(incomplete, commits=0, dirty=False, unseen=(), modules=(), tests=(), ci=(), hooks=None, agents=(),
            pr_template=None, shared=(), left=(), missing=(), remote=None, layout="unreadable", cut=None):
    """The answer in the order of the contract; every value has its default."""
    hooks = hooks or {"manager": "", "hooks_path": None, "own": [], "folder": None}
    cut = cut or {}
    return {"version": VERSION, "commits": commits, "dirty": dirty, "dirty_unseen": list(unseen), "modules": list(modules),
            "tests": list(tests), "ci": list(ci), "hooks": hooks, "agent_files": list(agents), "pr_template": pr_template,
            "shared": list(shared), "left_alone": list(left), "tools_missing": list(missing), "remote": remote,
            "git": {"layout": layout}, "incomplete": [p for p in PARTS if p in incomplete],
            "cut": dict((k, cut[k]) for k in CUT_KEYS if cut.get(k))}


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
    if getattr(_STATE, "git_late", False):  # a Git call ran out of time: what Git answered is not the whole answer
        failed.add("repository")
    if getattr(_STATE, "remote_hidden", False):
        failed.add("remote")
    return _answer(failed, commits, dirty, unseen, modules, tests, ci, hooks, agents, pr_template, shared, left, missing,
                   remote, layout, getattr(_STATE, "cut", None))


def _final(answer):
    """The answer with every string of the project's content that was not filtered where it was read through the
    filter of its place (paths segment by segment, names word by word), and every string through _backstop; a test
    command _backstop changes is marked hidden. Module paths, the remote's slug, test commands and the tools' names
    were filtered where they were made; agent files and the pull request template are the reader's own names."""
    out = json.loads(json.dumps(answer))

    def path(text):
        return _backstop(_path(text))[0]
    for test in out["tests"]:
        test["command"], caught = _backstop(test["command"])
        test["where"] = path(test["where"])
        test["hidden"] = bool(test["hidden"] or caught)
    for module in out["modules"]:
        module["test"] = None if module["test"] is None else _backstop(module["test"])[0]
    for entry in out["ci"]:
        entry["file"] = path(entry["file"])
        for job in entry["jobs"]:
            job["id"], job["name"] = _backstop(_segment(job["id"]))[0], _backstop(_name(job["name"]))[0]
            job["tests"] = [_backstop(t)[0] for t in job["tests"]]
    hooks = out["hooks"]
    if hooks["hooks_path"] not in (None, MARK, OUTSIDE):
        hooks["hooks_path"] = path(hooks["hooks_path"])
    hooks["own"] = [_backstop(_segment(n))[0] for n in hooks["own"]]
    for key in ("shared", "left_alone"):
        out[key] = [path(p) for p in out[key]]
    cut = getattr(_STATE, "cut", None) or {}
    out["cut"] = dict((k, cut[k]) for k in CUT_KEYS if cut.get(k))
    return out


def read(root):
    """The whole answer for the project at `root`, a dict in the order of the contract. It never raises an
    Exception: what fails is named in `incomplete` ("reader" when the whole reading failed)."""
    _STATE.cut, _STATE.deadline, _STATE.git_late, _STATE.remote_hidden = {}, time.monotonic() + GIT_BUDGET, False, False
    try:
        return _final(_read_all(str(root)))
    except Exception:  # noqa: BLE001
        return _answer({"reader"})
    finally:
        _STATE.cut, _STATE.deadline = None, None


OTHER_CI = (".travis.yml", "bitbucket-pipelines.yml", "appveyor.yml", ".appveyor.yml", ".drone.yml", ".woodpecker.yml", ".cirrus.yml",
            ".buildkite/pipeline.yml", "codemagic.yaml")
MAKEFILES = ("Makefile", "makefile", "GNUmakefile", "justfile", "Justfile", "Taskfile.yml", "Taskfile.yaml")
TEST_FILES = ("noxfile.py", "tox.ini", "phpunit.xml", "phpunit.xml.dist")
TEST_CODE = frozenset(LANGUAGES) | frozenset(SHELL) | frozenset(
    ".bats .ps1 .bat .cmd .pl .t .feature .robot .ex .exs .scala .dart .lua .r .jl .hs .clj .zsh .fish .jsx .tsx .mts .cts".split())


def _near_ci(root):
    """What the CI files run or name that looks like a test and `tests` does not hold."""
    near = _STATE.near
    _ci(root)
    for rel in OTHER_CI:
        if _is_file(root, rel):
            _STATE.source = rel
            for command, where, _ in _loose(_read(root, rel)):
                _near("command", command, where)
    flows = [".github/workflows/" + n for n in _listdir(root, ".github/workflows") if n.endswith((".yml", ".yaml"))]
    for rel in flows[:CAPS["ci"]] + [".gitlab-ci.yml", ".circleci/config.yml", "Jenkinsfile", "azure-pipelines.yml"] + list(OTHER_CI):
        text = _read(root, rel)
        if not text or any(n["from"] == rel for n in near):
            continue
        _STATE.source = rel
        # A line that no reader of commands took: a job, a stage or a step named for its tests. A command of `tests` is no
        # news here, and a line that only fetches a tool is none.
        _STATE.near = None
        known = _safe([], _loose, text)
        _STATE.near = near
        lines = [re.sub(r"^\s*(?:-\s+)?(?:name|run|script|stage)?\s*:?\s*", "", raw) for raw in _lines(text) if not raw.strip().startswith("#")]
        if not known and any(_looks_like_a_test(line, True) for line in lines):
            _near("mention", None, "")
        elif len(text) >= MAX_FILE:
            _near("unread", None, "")


def _near_files(root):
    """Scripts and make targets named for tests, then files that look like tests."""
    files = [f for f in _files(root)[0] if not f.startswith(".")]   # not a tool's own folder, nor the kit's
    for rel in files:
        folder, _, name = rel.rpartition("/")
        if name in ("package.json", "composer.json", "deno.json"):
            data = _json(_read(root, rel))
            table = data.get("tasks" if name == "deno.json" else "scripts") if isinstance(data, dict) else None
            for key, value in (table.items() if isinstance(table, dict) else ()):
                if _test_word(key) and not (key == "test" and (name == "package.json" or "no test specified" in str(value))):
                    _STATE.source = rel
                    _near("script", key, folder)
        elif name in MAKEFILES:
            for raw in _lines(_read(root, rel)):
                target = re.match(r"(?:  )?([\w.-]+)\s*:(?!=)", raw)
                if target and (_test_word(target.group(1)) or target.group(1) == "check") and target.group(1) != ".PHONY":
                    _STATE.source = rel
                    _near("script", target.group(1), folder)
    for rel in files:
        folder, _, name = rel.rpartition("/")
        stem, ext = os.path.splitext(name)
        if name in TEST_FILES or ext.lower() == ".bats" or (ext.lower() in TEST_CODE and (
                _test_word(re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", stem)) or any(_test_word(p) for p in folder.split("/")))):
            _STATE.source = rel if _path(rel) == rel else None
            _near("file", rel, folder)


def unjudged(root):
    """The answer of WHAT IS NOT JUDGED, the CI's first. It raises no Exception: {"found": null} when it cannot tell."""
    _STATE.cut, _STATE.deadline, _STATE.git_late, _STATE.remote_hidden = {}, None, False, False
    _STATE.near, _STATE.source = [], None
    try:
        _near_ci(root)
        _near_files(root)
        for item in _STATE.near:
            if item["from"] is not None and _backstop(_path(item["from"]))[0] != item["from"]:
                item["from"] = None
            if item["where"] != "." and _backstop(_path(item["where"]))[0] != item["where"]:
                item["where"] = "."   # it may be anywhere: never said to be outside a pilot
        return {"found": _STATE.near, "ci": [rel for rel in OTHER_CI if _is_file(root, rel)]}
    except Exception:  # noqa: BLE001
        return {"found": None}
    finally:
        _STATE.cut, _STATE.near = None, None


def main(argv):
    ask = read
    if argv[1:2] == ["--unjudged"]:
        ask, argv = unjudged, argv[:1] + argv[2:]
    if len(argv) != 2:
        sys.stderr.write("usage: adopt_read.py [--unjudged] ROOT\n")
        return 2
    if not os.path.isdir(argv[1]):
        sys.stderr.write("adopt_read: ROOT is not a folder\n")
        return 2
    try:
        text = json.dumps(ask(os.path.abspath(argv[1])), indent=2)
    except Exception:  # noqa: BLE001 - an answer JSON cannot write: still one JSON object, and it says so
        text = json.dumps(_answer({"reader"}), indent=2)
    sys.stdout.write(text + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
