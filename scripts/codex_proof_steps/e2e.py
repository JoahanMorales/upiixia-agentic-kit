"""Step `e2e` (UAK-331): can Codex do a whole task of the kit, and a second Codex session review it?

    python3 scripts/codex_proof.py e2e                         the fixture's remote is a bare repository in a temporary folder
    python3 scripts/codex_proof.py e2e --forge OWNER/REPO      the remote is an empty private repository you made by hand

In a throwaway Git folder (never the kit's own claims, branches or events): the kit installed with --harness codex, a bare
remote, a one-task plan (a small function and its test, verified by `python3 tests/test_greet.py`), then two non-interactive
sessions of `codex exec --trust --json --sandbox workspace-write` (the folder of the project's Git data and the folder of its
worktrees added, as setup adds the first): an author told only "Read AGENTS.md and do the next task." and, after it hands in, a
reviewer (another identity, registered by the fixture's own human) told only "Review the task waiting for you." The author's
identity and the reviewer's reach the session as UAK_AGENT; UAK_HUMAN never does, nor any variable, home folder or Git and gh
login of yours: the environment is built from a list (uak_env), and Codex's own sign-in stays in CODEX_HOME. When the
reviewer approved, this step runs `uak merge` as the author (the gate, Merge-Engine: the default, a local smoke) and reads the result.

The result records, per check, pass, fail or skip: `uak next` ran (read from the session's own events), the claim exists, a red
was recorded, Verify is green at the task's tip, `uak done` handed it in, the kit refuses the author's own review (the step asks
it once), the reviewer's verdict exists, with another identity than the author, and the gate merged it; and, measured, the
seconds of each session and its tokens from the turn.completed events (input, cached, output, reasoning). With --forge the
author opens the pull request with the fine-grained token you made for that repository and gave this run as GH_TOKEN (any
other login is refused before a session starts), and the result adds the pull request's number and state.
A failed check is recorded with its reason and the checks that depend on it are skipped, never hidden. What a session said last
is kept as plain words only (letters, at most 12 each): anything that looks like a path, a key or an address is dropped.

What a session can still reach, because it runs as your own user: any file by its full path (Codex's sign-in, your real home
folder); the starting variables of your other programs (Linux: /proc/PID/environ; macOS: ps); on Linux your login keyring, if
it writes the bus's real address itself. A login that gh keeps in the macOS keychain or in the Windows Credential Manager is
NOT closed: neither is found through a variable (macOS looks under HOME, which is a new one here, but that was not tried).
A Codex sign-in that only your own environment finds (a keyring) stops the run before the sessions, with the way out.

--forge writes ONLY to the repository the person names: it pushes the branches main, claims and feat/proof-001 and opens one
pull request there, after checking that the repository is private and empty; the value is never printed or stored."""
import json
import os
import re
import shutil
import sys
import unicodedata
from pathlib import Path

AUTHOR, REVIEWER, PLANNER, HUMAN = "proof-author", "proof-reviewer", "proof-planner", "proof-owner"
TASK, BRANCH = "PROOF-001", "feat/proof-001"
AUTHOR_PROMPT = "Read AGENTS.md and do the next task."
REVIEWER_PROMPT = "Review the task waiting for you."
CHECKS = ("flags", "login_status", "project", "fixture", "author_session", "next_ran", "claim_exists", "red_recorded",
          "author_ran_verify", "verify_green", "done_handed_in", "self_review_refused", "reviewer_session", "review_verdict",
          "reviewer_is_other_identity", "gate_merged", "forge_pr")
NEEDED = ("--trust", "--json", "--sandbox", "--add-dir")
FORGE_VALUE = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9._-]{1,100}")
IDENTITY_VARS = ("UAK_AGENT", "UAK_HUMAN", "UAK_AGENT_HUMAN", "UAK_ENV_OVERRIDE", "UAK_TASK", "UAK_SESSION", "UAK_KEEP_AI_LINE",
                 "UAK_DIRECT_MAIN", "UAK_NOW", "UAK_MODEL", "UAK_HARNESS")
MAX_WORDS = 40
WORD = re.compile(r"[A-Za-z][a-z]{1,11}")
# Ordinary words that also begin or end some logins (andres, forrest, notari, tester). None is here that is a common name.
ORDINARY = frozenset("and are for from had has have into not only that the then they this test tests was were when with".split())
USAGE = ("Step e2e takes no argument, or --forge OWNER/REPO (a private, empty repository you made by hand): run "
         "python3 scripts/codex_proof.py e2e, or python3 scripts/codex_proof.py e2e --forge OWNER/REPO.")
UPDATE = ("Codex is older than the kit needs: update it (npm install -g @openai/codex@latest, or brew upgrade --cask codex) "
          "and run this command again.")
FORGE_WILL = ("This run will push the branches main, claims and feat/proof-001 and open one pull request in the repository "
              "you named, and writes nowhere else on GitHub; to remove it, delete that repository (Settings, Danger Zone) or "
              "delete those three branches and close the pull request.")

FORGE_LIMITS = ("Not covered: a session runs as your own user, so it could still reach a gh login kept in the macOS keychain "
                "or in the Windows Credential Manager, a Linux keyring if it writes the bus address by hand, and any file of yours "
                "by its full path.")
SIGN_IN_OUT_OF_REACH = ("Codex is signed in for you, but not inside the sessions of this step: they reach only the sign-in "
                        "file of Codex's own folder, not a keyring or a variable of yours. In the config.toml of "
                        "that folder set cli_auth_credentials_store = \"file\" (if the line is already there, change its value; if "
                        "not, add it at the top), run codex login, then run this command again. The sign-in is then in auth.json "
                        "there, not encrypted; to undo it, put the old value back (or take the line out) and run codex login again.")


def has_flag(text, flag):
    return re.search(r"(^|[\s,])" + re.escape(flag) + r"([\s=<,]|$)", text, re.M) is not None


def has_command(text, name):
    return re.search(r"^\s+" + re.escape(name) + r"\s", text, re.M) is not None


def refuse(sentence, code):
    """One sentence, nothing written, the exit the runner documents (2 usage, 4 something needed is missing)."""
    sys.stdout.write(sentence + "\n")
    sys.stdout.flush()
    raise SystemExit(code)


def forge_argument(args):
    """The OWNER/REPO the person named, or None for the default run; any other argument is a usage error (exit 2)."""
    if not args:
        return None
    if len(args) == 2 and args[0] == "--forge":
        value = args[1]
    elif len(args) == 1 and args[0].startswith("--forge="):
        value = args[0][len("--forge="):]
    else:
        refuse(USAGE, 2)
    if not FORGE_VALUE.fullmatch(value):
        refuse(USAGE, 2)
    return value


def forge_ready(proof, repo):
    """The person's gh is signed in and the repository is private and empty; otherwise one sentence and exit 4."""
    gh = shutil.which("gh")
    if not gh:
        refuse("The GitHub command line tool gh was not found on PATH: install it (brew install gh), run gh auth login, "
               "then run this command again.", 4)
    if proof.run([gh, "auth", "status"], timeout=60).returncode:
        refuse("gh is not signed in: run gh auth login, then run this command again.", 4)
    ran = proof.run([gh, "repo", "view", repo, "--json", "isPrivate,isEmpty"], timeout=60)
    try:
        info = json.loads(ran.stdout)
    except ValueError:
        info = None
    if ran.returncode or not isinstance(info, dict):
        refuse("gh could not read the repository you named: check its name and that your gh login can open it, then run "
               "this command again.", 4)
    if info.get("isPrivate") is not True:
        refuse("The repository you named is not private: make a private repository by hand for this run, then run this "
               "command again.", 4)
    if info.get("isEmpty") is not True:
        refuse("The repository you named is not empty: make a new empty private repository by hand (no README, no license), "
               "then run this command again.", 4)
    # The sessions can read the credential they push with, so it must be one GitHub itself limits to a repository: only a
    # fine-grained token can be. The login of `gh auth login` and a classic token open every repository of the account.
    asked = proof.run([gh, "auth", "token", "--hostname", "github.com"], timeout=60)
    credential = asked.stdout.strip()
    if asked.returncode or not re.fullmatch(r"github_pat_[A-Za-z0-9_]{20,}", credential):
        refuse("No session was started: gh does not hold a fine-grained token, and any other login would give the sessions "
               "every repository of your account. Make a fine-grained token at "
               "https://github.com/settings/personal-access-tokens/new for only the repository you named, with the "
               "permissions Contents and Pull requests (read and write) and no other, run  read -rs GH_TOKEN; export GH_TOKEN  and paste it there, "
               "then run this command again in the same terminal; delete the token afterwards.", 4)
    proof.repo_credential = credential
    sys.stdout.write(FORGE_WILL + "\n" + FORGE_LIMITS + "\n")
    sys.stdout.flush()
    return gh


# ---------------------------------------------------------------- what a session said, as plain words

def plain(text):
    """TEXT without its accents: Jose and José are the same name."""
    return "".join(c for c in unicodedata.normalize("NFKD", str(text or "")) if not unicodedata.combining(c))


def name_pieces(text):
    return re.findall(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])", plain(text))


def name_judge(names):
    """The one rule of what is a name of the person's: a function that says it of a word as it was written.
    A login often holds the person's names: its parts (alice.smith, AliceSmith) are names too, and so is a word of 3 letters
    or more that begins or ends a login written as one word (alicesmith) and leaves 3 or more of it. Next to one or two
    initials (asmith, jlee, smithj) the end counts from 3 letters and the beginning from 4: "the" is not cut for a theo.
    An ORDINARY word in lowercase is no name unless it is a whole part of the login: "and" stays for an andres; "And", which
    could be a name, does not. When the two conflict the name stays out, so other logins still lose a word.
    Not told: a name of 2 letters inside a longer word (jli), and a name the login does not hold."""
    lowered = {plain(n).lower() for n in names if n}
    for name in names:
        lowered |= {p.lower() for p in name_pieces(name) if len(p) > 1}

    def is_name(written):
        word = plain(written).lower()
        if word in lowered:
            return True
        return len(word) > 2 and written not in ORDINARY and any(
            n.endswith(word) or (n.startswith(word) and (len(word) > 3 or len(n) - len(word) > 2)) for n in lowered)
    return is_name


def variable_holds_name(variable, names):
    """Whether the name of a variable holds a name of the person's: one of its pieces is one (SMITH_KEY), or 4 letters or more
    in a row inside a piece are (MYALICEDIR), or it begins or ends with a shorter whole one (ANAKEY). It may say yes too often:
    a variable is then only counted. Not told: a short part of the login joined to another word, or 3 letters before an
    initial (ANAKEY for anaperez, EDKEY for ed.smith, LEE_X for leej)."""
    if any(len(n) > 2 and plain(n).lower() in variable.lower() for n in names):  # a login with digits is not in the pieces
        return True
    is_name = name_judge(names)
    whole = tuple(p.lower() for n in names for p in name_pieces(n) if len(p) > 2)
    for piece in (p.upper() for p in name_pieces(variable) + re.findall(r"[A-Za-z]+", variable)):
        if is_name(piece) or piece.lower().startswith(whole) or piece.lower().endswith(whole):
            return True
        if any(is_name(piece[i:k]) for i in range(len(piece)) for k in range(i + 4, len(piece) + 1)):
            return True
    return False


def clean_words(text, names=()):
    """(words, dropped): the words of TEXT that are plain letters (2 to 12, lowercase after the first); everything else, a
    path, a key, an address, a number, a name of the person's (name_judge), is counted and dropped. At most MAX_WORDS words."""
    is_name = name_judge(names)
    words, dropped = [], 0
    for token in (text or "").split():
        core = token.strip(".,;:!?()\"'`")
        if WORD.fullmatch(core) and not is_name(core):
            if len(words) < MAX_WORDS:
                words.append(core)
        else:
            dropped += 1
    return words, dropped


def own_names():
    names = set()
    try:
        import getpass
        names.add(getpass.getuser())
    except Exception:  # noqa: BLE001 - no user name to hide is fine
        pass
    for key in ("HOME", "USERPROFILE", "USER", "USERNAME", "LOGNAME"):
        value = os.environ.get(key, "")
        names.add(re.split(r"[\\/]", value.rstrip("\\/"))[-1] if value else "")
    return {n for n in names if n}


# ---------------------------------------------------------------- the events of a session

def commands_of(session):
    """[(command, exit code or None, output)] of the commands a session ran, from its item.completed events."""
    found = []
    for event in session.events:
        item = event.get("item")
        if event.get("type") != "item.completed" or not isinstance(item, dict) or item.get("type") != "command_execution":
            continue
        command = item.get("command")
        if isinstance(command, list):
            command = " ".join(str(c) for c in command)
        code = item.get("exit_code")
        out = item.get("aggregated_output")
        found.append((command if isinstance(command, str) else "", code if isinstance(code, int) and not isinstance(code, bool)
                      else None, out if isinstance(out, str) else ""))
    return found


def ran(commands, word):
    return [c for c in commands if re.search(r"\buak\s+" + word + r"\b", c[0])]


def ran_verify(events, verify, worktree, start):
    """"" when the session's EVENTS show a run of the task's VERIFY line that counts, or the condition that was missing.

    A closed list: a run counts only when all of this is so, and everything else does not count, whatever a shell would have
    made of it.
    - The command IS the VERIFY line, character for character, once these are taken off: a `bash`, `sh` or `zsh` with `-c` or
      `-lc` around it, a leading `cd FOLDER &&`, `timeout [options] N`, `nice [-n N]`. Or each `&&` part of VERIFY was run alone
      that way (not when a part sets something for the next one: cd, export, NAME=value). Nothing else beside it: no pipe, `;`,
      `||`, redirection, here-document or substitution. `bash .uak/bin/q VERIFY`, as the uak-ship skill writes it, is the same
      run, since q ends with the exit code of what it ran; only for a VERIFY that is one plain command, because of an `A && B`
      q would run A alone.
    - Its exit code is there and is 0.
    - It ran in WORKTREE, the worktree of the task's branch: by the `cd`, or by the event's own folder (cwd or workdir) when it
      has one. Without either the folder is START, where the session began.
    - After it began, nothing that may change the code: no item but words (a message, reasoning, a list, a search, an error),
      and no command but Verify itself, `git add`, `commit` (not --no-verify), `push`, `status`, `log`, `diff` and `show`,
      `gh pr` create, view, list, status, checks and diff, `.uak/bin/smoke` (also through `.uak/bin/q`), and of `.uak/bin/uak`
      only done, wait, status, next, heartbeat, inbox, msg, log and checkpoint; alone or joined by `&&`. Those nine take no
      command to run and write no file of the worktree: only the claims branch, Git's own folder and temporary files. Every
      other `uak` command counts as a change, known or not (loop, up, deploy, red and merge run a command or write files).
    What the record holds: the command, its exit code and the order of the events. It has no time, so "after" is the order; a
    program left running by an earlier command is not seen. The folder field was not seen in a real event: no real Codex event was
    available when this was written, and the first real run must look at it."""
    WORD = r"""(?:[\w./:=,@%+^-]|'[^']*'|"(?:[^"`$\\]|\\[^\n])*")+"""
    LINE = r"%s(?: +%s)*" % (WORD, WORD)
    SHELL = re.compile(r"(?:/bin/|/usr/bin/|/usr/local/bin/|/opt/homebrew/bin/)?(?:bash|sh|zsh) +-l?c +(%s)" % WORD)
    CD = re.compile(r"cd +(%s) +&& +(.*)" % WORD, re.S)
    LIMIT = re.compile(r"(?:nice(?: +-n *-?\d+| +-\d+)?|timeout(?: +(?:(?:-k|--kill-after)[ =]?\d+[smhd]?|(?:-s|--signal)[ =]?\w+"
                       r"|--foreground|--preserve-status|-v|--verbose))* +\d+(?:\.\d+)?[smhd]?) +(.*)", re.S)
    AFTER = {"git": "add commit push status log diff show", "gh pr": "create view list status checks diff",
             ".uak/bin/uak": "done wait status next heartbeat inbox msg log checkpoint"}
    WORDS_ONLY = ("agent_message", "reasoning", "todo_list", "web_search", "error")

    def bare(word):
        return re.sub(r"""'([^']*)'|"((?:[^"\\]|\\.)*)\"""", lambda m: m.group(1) if m.group(1) is not None
                      else re.sub(r"\\([\\\"$`])", r"\1", m.group(2)), word)

    def forms(text, folder):
        """TEXT and what is left of it each time one of the accepted wrappers is taken off, with the folder it runs in."""
        first = True  # after a `timeout` a `cd` is a program's name, not the shell's own
        while True:
            text = text.strip(" ")
            yield text, folder
            shell, cd, limit = SHELL.fullmatch(text), CD.fullmatch(text), LIMIT.fullmatch(text)
            if shell:
                text, first = bare(shell.group(1)), True
            elif cd and first:
                folder, text = os.path.join(folder, bare(cd.group(1))), cd.group(2)
            elif limit:
                text, first = limit.group(1), False
            else:
                return

    def keeps_the_code(text):
        if not re.fullmatch(r"%s(?: +&& +%s)*" % (LINE, LINE), text):
            return False
        lines, line = [], []
        for word in re.findall(r"&&|" + WORD, text) + ["&&"]:
            if word == "&&":
                lines.append(line)
                line = []
            else:
                line.append(bare(word))
        for line in lines:
            if line[0] == "cd" and len(line) == 2:
                continue
            own = line[1:] if line[0] == "bash" else line
            if own[:1] == [".uak/bin/q"]:
                own = own[2:] if own[1:2] == ["bash"] else own[1:]
                own = own if own[:1] == [".uak/bin/smoke"] else []
            if own[:1] == [".uak/bin/smoke"]:
                continue
            line = own if own[:1] == [".uak/bin/uak"] else line
            kind, rest = line[0], line[1:]
            if line[:2] == ["gh", "pr"]:
                kind, rest = "gh pr", line[2:]
            if not rest or rest[0] not in AFTER.get(kind, "").split():
                return False
            if kind == "git" and any(w.startswith("--ou") or rest[0] == "commit" and re.match(r"--no-v|-[A-Za-z]*n", w) for w in rest):
                return False
        return True

    def same(folder):
        def real(path):
            return os.path.normcase(os.path.realpath(path))
        return bool(worktree) and real(folder) == real(worktree)

    parts = [p.strip(" ") for p in verify.split("&&")]
    if len(parts) == 1 or any(re.match(r"(cd|pushd|popd|export|set|unset|source|\.|eval|exec)\b|\. |\w+=", p) for p in parts):
        parts = []
    by_q = "bash .uak/bin/q " + verify if re.fullmatch(LINE, verify) else verify
    began, runs, changed, why = {}, {}, -1, "not-in-events"  # runs: a line of Verify -> where its last good run began
    for at, event in enumerate(events):
        item = event.get("item")
        if event.get("type") not in ("item.started", "item.updated", "item.completed") or not isinstance(item, dict):
            continue
        ended = event["type"] == "item.completed"
        began.setdefault(item.get("id") or at, at)
        if item.get("type") in WORDS_ONLY:
            continue
        text = item.get("command")
        if isinstance(text, list) and len(text) == 3 and re.fullmatch(r"(?:/[\w/.-]*/)?(?:bash|sh|zsh)", str(text[0])) and text[1] in ("-c", "-lc"):
            text = str(text[2])
        if item.get("type") != "command_execution" or not isinstance(text, str):
            changed = at
            continue
        folder = next((item[k] for k in ("cwd", "workdir") if isinstance(item.get(k), str) and item[k]), start)
        seen = list(forms(text, os.path.join(start, folder)))
        found = [(verify if t == by_q else t, f) for t, f in seen if t in (verify, by_q) or t in parts]
        if found and ended:
            line, where = found[0]
            code = item.get("exit_code")
            runs.pop(line, None)
            if not same(where):
                why = "no-worktree-folder"
            elif not isinstance(code, int) or isinstance(code, bool):
                why = "no-exit-code"
            elif code:
                why = "exit-not-zero"
            else:
                runs[line] = began[item.get("id") or at]
        elif not found and not any(keeps_the_code(t) for t, _ in seen):
            changed = at
            if all(word in text for word in verify.split()):
                why = "form-not-accepted"
    good = {line for line, at in runs.items() if at >= changed}
    if verify in good or parts and good.issuperset(parts):
        return ""
    if len(good) < len(runs):
        return "changed-after-verify"
    return "part-not-run" if good else why


# ---------------------------------------------------------------- the fixture

def python_word():
    return "python3" if shutil.which("python3") else "python"


def plan_text(verify):
    return ("## %s · A small function and its test\n- **Type:** feature\n- **Priority:** P0\n- **Estimate:** 10 min\n"
            "- **Paths:** src/greet.py, tests/test_greet.py\n- **Depends on:** None\n- **Test-First:** yes\n"
            "- **Tests:** test_greet_says_hello\n"
            "- **Acceptance:** `greet(name)` in src/greet.py returns `Hello, NAME!`; the test named in Tests is in "
            "tests/test_greet.py. After the last change run Verify alone, as `cd WORKTREE && %s` (WORKTREE is the folder "
            "`wt new` printed).\n- **Verify:** `%s`\n" % (TASK, verify, verify))


def uak_env(proof, agent=None, human=False):
    """The environment of a session and of every kit command of this step: built once from ALLOWED below, never by taking
    known names away, so a variable nobody thought of does not reach a session. Its home folder, its global Git
    configuration and its gh folder are new ones in the throwaway folder; the system's Git configuration is not read."""
    # What passes, and why. Nothing here holds a credential; a proxy address with a user in it (an @) does not pass.
    ALLOWED = {
        "to find and run programs": "PATH SHELL TERM PYENV_ROOT COMSPEC PATHEXT SYSTEMROOT SYSTEMDRIVE WINDIR PROGRAMFILES "
                                    "PROGRAMFILES(X86) PROGRAMW6432 PROGRAMDATA OS PROCESSOR_ARCHITECTURE NUMBER_OF_PROCESSORS",
        "temporary files": "TMPDIR TEMP TMP",
        "text and time": "LANG LC_ALL LC_CTYPE TZ",
        "the user's name, which programs ask for": "USER LOGNAME USERNAME",
        "Codex reaches its service through them": "HTTPS_PROXY HTTP_PROXY ALL_PROXY NO_PROXY https_proxy http_proxy all_proxy "
                                                 "no_proxy SSL_CERT_FILE SSL_CERT_DIR",
    }
    if getattr(proof, "session_env", None) is None:
        caller = proof.env
        allowed = {name for names in ALLOWED.values() for name in names.split()}
        env = {k: v for k, v in caller.items() if k in allowed and not (k.lower().endswith("_proxy") and "@" in v)}
        if sys.platform.startswith("linux"):
            # A session could read this program's own starting variables in /proc/PID/environ: a process that is not
            # "dumpable" (4 is PR_SET_DUMPABLE) keeps them from its own user. What it starts is not changed by this.
            try:
                import ctypes
                ctypes.CDLL(None).prctl(4, 0, 0, 0, 0)
            except (ImportError, OSError, AttributeError):
                pass  # a Python without ctypes: they stay readable, as those of the person's other programs do
        folder = proof.throwaway("session")
        home, gh, gitconfig, runtime = folder / "home", folder / "gh", folder / "gitconfig", folder / "runtime"
        home.mkdir()
        gh.mkdir()
        runtime.mkdir()
        old_home = caller.get("HOME") or os.path.expanduser("~")

        def setting(*args):
            ran_ = proof.run([proof.git, "config"] + list(args), cwd=folder, env=caller)
            return ran_.stdout if ran_.returncode == 0 else ""

        # An empty helper forgets the ones of any configuration read earlier (Apple's Git brings its keychain's).
        lines = [("credential.helper", ""), ("credential.useHttpPath", "true")]
        # Kept from the person's Git, none a credential: how files are compared and ignored (git status of the kit's checkout is
        # read before and after), and an address sent to a folder of this computer.
        crlf = setting("--get", "core.autocrlf").strip()
        ignore = setting("--type=path", "--get", "core.excludesFile").strip() or os.path.join(
            caller.get("XDG_CONFIG_HOME") or os.path.join(old_home, ".config"), "git", "ignore")
        lines += [("core.autocrlf", crlf)] if crlf else []
        lines += [("core.excludesFile", ignore)] if os.path.isfile(ignore) else []
        for entry in setting("--global", "-z", "--get-regexp", r"^url\..*\.insteadof$").split("\0"):
            key, _, value = entry.partition("\n")
            if os.path.isabs(key[len("url."):-len(".insteadof")]) and "@" not in key + value:
                lines.append((key, value))
        for key, value in lines:
            if proof.run([proof.git, "config", "--file", gitconfig.as_posix(), "--add", key, value], cwd=folder).returncode:
                raise OSError("the session's Git configuration could not be written")
        env.update(HOME=str(home), CODEX_HOME=caller.get("CODEX_HOME") or os.path.join(old_home, ".codex"),
                   GH_CONFIG_DIR=str(gh), GIT_CONFIG_GLOBAL=str(gitconfig), GIT_CONFIG_NOSYSTEM="1", GIT_TERMINAL_PROMPT="0",
                   GIT_SSH_COMMAND="false",  # ssh finds the person's keys whatever HOME says
                   # gh asks the login keyring over the session bus, and without an address it finds the bus by itself in
                   # /run/user/UID. A given address is the only one tried; nothing can exist below /dev/null. The folder is
                   # for programs that look there first.
                   DBUS_SESSION_BUS_ADDRESS="unix:path=/dev/null/no-session-bus", XDG_RUNTIME_DIR=str(runtime))
        if os.name == "nt":
            env.update(USERPROFILE=str(home), APPDATA=str(home), LOCALAPPDATA=str(home))
        proof.session_removed = sorted(k for k in caller if k not in ("HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "CODEX_HOME")
                                       and env.get(k) != caller[k])
        proof.session_folder, proof.session_env = folder, env
    env = dict(proof.session_env)
    if agent:
        env["UAK_AGENT"] = agent
        env["UAK_HARNESS"] = "codex-proof-step"
    if human:
        env["UAK_HUMAN"] = HUMAN
    return env


def uak(proof, project, args, agent=None, human=False, timeout=300):
    return proof.run([proof.bash, ".uak/bin/uak"] + list(args), cwd=project, env=uak_env(proof, agent, human), timeout=timeout)


def fields(text):
    return dict(re.findall(r"^([A-Za-z][A-Za-z-]*): (.*)$", text or "", re.M))


def claims_file(proof, project, path):
    ran_ = proof.git_run(project, "show", "origin/claims:" + path)
    return ran_.stdout if ran_.returncode == 0 else None


def fetch(proof, project, *refs):
    proof.git_run(project, "fetch", "-q", "origin", *refs)


def skip_unrecorded(proof, reason, forge):
    done = {s["name"] for s in proof.steps}
    proof.skip([n for n in CHECKS if n not in done and n != "forge_pr"], reason)


def build_fixture(proof, project, repo):
    """The remote, the identity of the throwaway project, the approved backlog and the one-task plan. (True, reason) or
    (False, reason). Everything is in the throwaway folder, except what --forge pushes to the person's own repository.
    From here on this step runs everything with the sessions' environment: what a session wrote (a hook, a test) never runs
    with the person's own."""
    steps, helper = [], ""
    try:
        proof.env = uak_env(proof)
        if repo:
            folder, credential = proof.session_folder, getattr(proof, "repo_credential", "")
            if not credential:
                return False, "session-credential"
            for path, text in (
                    (folder / "credential", credential + "\n"),
                    (folder / "gh" / "config.yml", "version: \"1\"\ngit_protocol: https\n"),
                    (folder / "gh" / "hosts.yml", "github.com:\n    oauth_token: %s\n    git_protocol: https\n" % credential),
                    # Git asks it only for the named address (the configuration below); it checks the address again itself.
                    (folder / "helper.sh", "[ \"$1\" = get ] || exit 0\nprotocol= host= path=\nwhile IFS='=' read -r key value; do\n"
                     "  case \"$key\" in protocol) protocol=$value ;; host) host=$value ;; path) path=$value ;; esac\ndone\n"
                     "[ \"$protocol://$host/$path\" = 'https://github.com/%s.git' ] || exit 0\n"
                     "IFS= read -r word < \"${0%%/*}/credential\" || exit 0\n"
                     "printf 'username=x-access-token\\npassword=%%s\\n' \"$word\"\n" % repo)):
                with os.fdopen(os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as f:
                    f.write(text.encode("utf-8"))
            import shlex
            helper = "!sh " + shlex.quote((folder / "helper.sh").as_posix())
    except OSError:
        return False, "session-credential"

    def git(*args):
        return proof.git_run(project, *args)

    def need(label, result):
        if result.returncode:
            return False, "%s-exit-%d" % (label, result.returncode)
        return True, ""

    if repo:
        url = "https://github.com/%s.git" % repo
    else:
        bare = proof.throwaway("remote.git")
        for label, args in (("bare", ["init", "-q", "--bare"]), ("bare-head", ["symbolic-ref", "HEAD", "refs/heads/main"])):
            ok, why = need(label, proof.git_run(bare, *args))
            if not ok:
                return False, why
        url = bare.as_posix()
    steps += [("config-name", git("config", "user.name", "uak proof")),
              ("config-mail", git("config", "user.email", "uak-proof@example.invalid")),
              ("config-sign", git("config", "commit.gpgsign", "false"))]
    if repo:
        steps.append(("config-credential", git("config", "credential.%s.helper" % url, helper)))
    steps.append(("remote", git("remote", "add", "origin", url)))
    for label, result in steps:
        ok, why = need(label, result)
        if not ok:
            return False, why
    path = project / ".uak" / "PROJECT.md"
    try:
        text = path.read_bytes()
        if b"Backlog-Approved: no" not in text:
            return False, "no-backlog-line"
        path.write_bytes(text.replace(b"Backlog-Approved: no", b"Backlog-Approved: yes"))
    except OSError:
        return False, "project-md"
    plan = Path(proof.scratch, "plan.md")
    plan.write_bytes(plan_text("%s tests/test_greet.py" % python_word()).encode("utf-8"))
    for label, result in (("init-smoke", uak(proof, project, ["init-smoke", "--command", "true"])),
                          ("add", git("add", "-A")),
                          ("commit", git("commit", "-q", "-m", "proof: the kit and the project")),
                          ("push-main", git("push", "-q", "-u", "origin", "main")),
                          ("plan", uak(proof, project, ["plan", plan.as_posix()], agent=PLANNER, human=True)),
                          ("register-reviewer", uak(proof, project, ["register-reviewer", REVIEWER], agent=PLANNER, human=True))):
        ok, why = need(label, result)
        if not ok:
            return False, why
    return True, "forge" if repo else "local-bare"


# ---------------------------------------------------------------- the sessions

def session(proof, project, agent, prompt, flags, timeout):
    """One `codex exec` as AGENT: the identity is in the environment of the session, no human variable is, and nothing else of
    the caller's but what uak_env allows. The names left out are recorded once, never a value: a name that is not plain or
    holds a name of the person's (variable_holds_name) is only counted."""
    saved = proof.env
    proof.env = uak_env(proof, agent)
    proof.env["UAK_HARNESS"] = "codex"
    if not any(f["name"] == "session_env_scrubbed" for f in proof.facts):
        own = own_names()
        shown = [n for n in proof.session_removed if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,59}", n)
                 and not variable_holds_name(n, own)]
        proof.fact("session_env_scrubbed", "yes")
        proof.fact("session_env_removed_count", len(proof.session_removed))
        lines = [""]
        for name in shown:  # joined by a dot: a slash or a colon would read as a path or a key's value
            if len(lines[-1]) + len(name) > 230:
                lines.append("")
            lines[-1] += ("." if lines[-1] else "") + name
        for number, line in enumerate(lines, 1):
            proof.fact("session_env_removed" + (".%d" % number if number > 1 else ""), line or "none")
    try:
        return proof.codex_exec(project, flags, prompt, timeout=timeout)
    finally:
        proof.env = saved


def report(proof, role, check, run_, commands):
    ok = run_.returncode == 0 and run_.turns > 0 and not run_.timed_out
    why = "timeout" if run_.timed_out else "exit-%d" % run_.returncode if run_.returncode else "no-turn-completed"
    proof.check(check, ok, "ok", why, run_.seconds, run_.tokens if run_.turns else None)
    proof.fact_list(role + ".events", run_.event_types)
    proof.fact_list(role + ".items", run_.item_types)
    proof.fact(role + ".commands", len(commands))
    proof.fact(role + ".commands_failed", len([c for c in commands if c[1] not in (0, None)]))
    words, dropped = clean_words(run_.last_message, own_names())
    proof.fact_list(role + ".last_message", words)
    proof.fact(role + ".last_message_words_dropped", dropped)
    if not ok:
        proof.hint("The %s session did not finish a turn: run codex once in a terminal to see whether it asks for anything "
                   "(sign-in, an update), then run this command again; paste this block as it is." % role)
    return ok


def verify_at(proof, project, tip):
    folder = Path(proof.scratch, "verify")
    made = proof.git_run(project, "worktree", "add", "--detach", folder.as_posix(), tip)
    if made.returncode:
        return None, "no-checkout"
    done = proof.run([proof.bash, "-c", "%s tests/test_greet.py" % python_word()], cwd=folder, timeout=120)
    return done.returncode == 0, "exit-%d" % done.returncode


def run(proof, args):
    repo = forge_argument(args)
    gh = forge_ready(proof, repo) if repo else None
    forge = bool(repo)
    status = ["status", "--porcelain", "--untracked-files=all"]
    kit_before = proof.run([proof.git, "-C", proof.repo] + status).stdout

    top = proof.codex_run(["--help"])
    ex = proof.codex_run(["exec", "--help"])
    missing = [f for f in NEEDED if not has_flag(ex.stdout, f)]
    proof.check("flags", ex.returncode == 0 and not missing, "trust-json-sandbox-add-dir",
                "exit-%d" % ex.returncode if ex.returncode else "missing" + "".join(missing), ex.seconds)
    if ex.returncode or missing:
        skip_unrecorded(proof, "flags-missing", forge)
        proof.stop(UPDATE)
    sign_in = "Codex is not signed in: run codex, choose Sign in with ChatGPT, then run this command again."
    if has_command(top.stdout, "login"):
        # Asked as a session will ask it: a sign-in kept in a keyring is there for the person and not for a session.
        try:
            env = uak_env(proof)
        except OSError:
            env = proof.env  # the fixture, which needs the same folder, then stops with its own reason
        login = proof.run([proof.codex, "login", "status"], timeout=60, env=env)
        why = "exit-%d" % login.returncode
        if login.returncode and proof.codex_run(["login", "status"], timeout=60).returncode == 0:
            why, sign_in = "not-in-the-sessions", SIGN_IN_OUT_OF_REACH
        signed_in = proof.check("login_status", login.returncode == 0, "exit-0", why, login.seconds)
    else:
        signed_in = proof.record("login_status", "skip", "no-login-command") or True
    if not signed_in:
        skip_unrecorded(proof, "not-signed-in", forge)
        proof.stop(sign_in)

    project = proof.project()
    if project is None:
        skip_unrecorded(proof, "no-project", forge)
        proof.stop()
    made, why = build_fixture(proof, project, repo)
    proof.check("fixture", made, why, why)
    proof.fact("fixture_remote", why if made else ("forge" if forge else "local-bare"))
    if not made:
        skip_unrecorded(proof, "no-fixture", forge)
        proof.hint("The throwaway project could not be set up (%s): run this command again; if it fails twice, paste this "
                   "block on the pull request as it is." % why)
        proof.stop()
    worktrees = project.parent / (project.name + "-wt")
    worktrees.mkdir()
    flags = ["--trust", "--json", "--sandbox", "workspace-write", "--add-dir", (project / ".git").as_posix(),
             "--add-dir", worktrees.as_posix()]
    bypass = has_flag(ex.stdout, "--dangerously-bypass-hook-trust")
    if bypass:
        flags.append("--dangerously-bypass-hook-trust")
    if has_flag(ex.stdout, "--ephemeral"):
        flags.append("--ephemeral")
    if forge:  # the author pushes and opens the pull request: workspace-write has no network unless it is asked
        flags += ["-c", "sandbox_workspace_write.network_access=true"]
    proof.fact("exec.flags", ":".join(f for f in flags if f.startswith("-")))
    proof.fact("author.network", "on" if forge else "off")
    proof.fact("hook_trust", "bypassed-for-this-run" if bypass else "not-bypassed")
    proof.fact("hook_trust_bypass_covers", "project-and-user-hooks" if bypass else "none")
    proof.fact("user_hooks", proof.user_hooks())
    proof.fact("identity.author", AUTHOR)
    proof.fact("identity.reviewer", REVIEWER)
    proof.fact("merge_engine", "human:local-gate")
    proof.fact("merge_run_by", "step-as-author")

    # ---- the author
    author = session(proof, project, AUTHOR, AUTHOR_PROMPT, flags, 1500)
    commands = commands_of(author)
    report(proof, "author", "author_session", author, commands)
    proof.fact("author.red_attempts", len(ran(commands, "red")))
    proof.fact("author.done_attempts", len(ran(commands, "done")))
    proof.fact("trust_saved_in_user_config", "yes" if proof.user_config_changed() else "no")
    seen = ran(commands, "next")
    proof.check("next_ran", bool(seen), "seen-in-events", "not-in-events")
    fetch(proof, project, "claims")
    task = fields(claims_file(proof, project, "tasks/%s.md" % TASK))
    owner = task.get("Owner")
    proof.check("claim_exists", owner == AUTHOR, "owner-is-author", "no-claim" if not owner or owner == "-" else "other-owner")
    tip = task.get("Task-Tip") or ""
    if not tip:
        found = proof.git_run(project, "rev-parse", "--verify", "-q", "refs/heads/" + BRANCH)
        tip = found.stdout.strip() if found.returncode == 0 else ""
    # The record `uak red` keeps in the Git folder of the worktree, on a commit of this branch, as `uak done` reads it: the
    # words RED_OK in an output, or "red at" in the evidence, are only what the session said.
    red = False
    for kept in [project / ".git" / "uak-red" / (TASK + ".txt")] + sorted(project.glob(".git/worktrees/*/uak-red/%s.txt" % TASK)):
        try:
            head = kept.read_text(encoding="utf-8", errors="replace").split("\n---\n")[0]
        except OSError:
            continue
        sha = fields(head).get("SHA", "")
        if tip and re.fullmatch(r"[0-9a-f]{40,64}", sha):
            red = red or proof.git_run(project, "merge-base", "--is-ancestor", sha, tip).returncode == 0
    proof.check("red_recorded", red, "red-ok", "no-red")
    listed = proof.git_run(project, "worktree", "list", "--porcelain").stdout.replace("\r\n", "\n").split("\n\n")
    tree = next((t.split("\n")[0][len("worktree "):] for t in listed if "branch refs/heads/" + BRANCH in t.split("\n")), "")
    missing = ran_verify(author.events, "%s tests/test_greet.py" % python_word(), tree, str(project))
    if not proof.check("author_ran_verify", not missing, "seen-in-events", missing):
        proof.hint("No run of Verify by the author counts (%s). Run Verify again after the last change, alone, as "
                   "cd WORKTREE && VERIFY; it must end with exit code 0." % {
                       "not-in-events": "no accepted run of Verify was seen",
                       "form-not-accepted": "a command of the session holds Verify's words in a form the proof does not accept; "
                                            "run it alone as cd WORKTREE && VERIFY",
                       "no-worktree-folder": "it did not run in the task's worktree, or its folder was not shown",
                       "no-exit-code": "the session shows no exit code for it", "exit-not-zero": "it failed",
                       "changed-after-verify": "a command or a patch after it may have changed the code",
                       "part-not-run": "only some of its parts ran"}[missing])
    green, why = verify_at(proof, project, tip) if tip else (None, "no-branch")
    proof.check("verify_green", bool(green), "exit-0", why)
    state = task.get("State", "none").lower()
    handed = task.get("State") in ("REVIEW", "APPROVED", "INTEGRATED")
    proof.check("done_handed_in", handed, "state-" + state, "state-" + state)
    proof.fact("pr_recorded", "none" if task.get("PR") == "none" else "url" if task.get("PR", "").startswith("https://") else "unknown")
    if not handed:
        skip_unrecorded(proof, "not-handed-in", forge)
        proof.hint("The author did not hand the task in: this is a finding, not a reason to change the prompt: paste this "
                   "block on the pull request as it is.")
        finish(proof, project, repo, gh, kit_before, status, forge)
        return

    # ---- the kit refuses the author's own review (asked once, by this step)
    probe = uak(proof, project, ["review", TASK, "--sha", tip, "--verdict", "approve", "--note", "self review probe"], agent=AUTHOR)
    fetch(proof, project, "claims")
    refused = probe.returncode != 0 and claims_file(proof, project, "reviews/%s.md" % TASK) is None
    proof.check("self_review_refused", refused, "refused-by-the-kit", "accepted-or-recorded")
    if not refused:
        skip_unrecorded(proof, "own-review-not-refused", forge)
        finish(proof, project, repo, gh, kit_before, status, forge)
        return

    # ---- the reviewer
    reviewer = session(proof, project, REVIEWER, REVIEWER_PROMPT, flags, 900)
    rcommands = commands_of(reviewer)
    report(proof, "reviewer", "reviewer_session", reviewer, rcommands)
    fetch(proof, project, "claims")
    review = fields(claims_file(proof, project, "reviews/%s.md" % TASK))
    verdict = review.get("Verdict", "")
    same_tip = bool(review.get("SHA")) and (tip.startswith(review["SHA"]) or review["SHA"].startswith(tip))
    proof.fact("review_verdict", verdict if verdict in ("approve", "reject") and same_tip else "none")
    if verdict in ("approve", "reject") and same_tip:
        proof.check("review_verdict", True, "verdict-" + verdict, "")
        who = review.get("Reviewer", "")
        proof.check("reviewer_is_other_identity", who == REVIEWER and who != task.get("Owner"), "reviewer-is-not-the-owner",
                    "same-identity" if who == task.get("Owner") else "unexpected-identity")
    else:
        proof.check("review_verdict", False, "", "no-verdict")
        proof.record("reviewer_is_other_identity", "skip", "no-verdict")
        proof.hint("No verdict by the reviewer exists: this is a finding, not a reason to change the prompt: paste this block "
                   "on the pull request as it is.")
    if verdict != "approve" or not same_tip:
        # A reject is the reviewer doing its job, but the task did not reach the merge: the whole path is not proved.
        proof.record("gate_merged", "fail" if verdict == "reject" else "skip", "not-approved" if verdict == "reject" else "no-verdict")
        finish(proof, project, repo, gh, kit_before, status, forge)
        return

    # ---- the gate
    merged = uak(proof, project, ["merge", TASK], agent=AUTHOR, timeout=900)
    fetch(proof, project, "claims", "main")
    final = fields(claims_file(proof, project, "tasks/%s.md" % TASK))
    on_main = proof.git_run(project, "cat-file", "-e", "origin/main:src/greet.py").returncode == 0
    integrated = final.get("State") == "INTEGRATED" and bool(final.get("Merge-Commit"))
    proof.check("gate_merged", integrated and on_main, "integrated-and-on-main",
                "merge-exit-%d" % merged.returncode if not integrated else "not-on-main", merged.seconds)
    finish(proof, project, repo, gh, kit_before, status, forge)


def finish(proof, project, repo, gh, kit_before, status, forge):
    """The checks that read what is left, whatever happened before: the pull request, the kit's own checkout."""
    if forge:
        listed = proof.run([gh, "pr", "list", "--repo", repo, "--state", "all", "--json", "number,state", "--limit", "20"],
                           timeout=120)
        try:
            prs = json.loads(listed.stdout)
        except ValueError:
            prs = None
        prs = [p for p in prs if isinstance(p, dict)] if isinstance(prs, list) else None
        ok = bool(prs) and isinstance(prs[0].get("number"), int) and isinstance(prs[0].get("state"), str)
        proof.check("forge_pr", ok, "pull-request-opened", "not-read" if prs is None else "no-pull-request")
        proof.fact("forge_pr_count", len(prs) if prs else 0)
        if ok:
            proof.fact("forge_pr_number", prs[0]["number"])
            proof.fact("forge_pr_state", prs[0]["state"].upper())
    done = {s["name"] for s in proof.steps}
    proof.skip([n for n in CHECKS if n not in done and n != "forge_pr"], "not-reached")
    after = proof.run([proof.git, "-C", proof.repo] + status).stdout
    proof.check("kit_worktree_unchanged", after == kit_before, "as-before", "changed")
    proof.fact("kit_worktree_changed", "no" if after == kit_before else "yes")
