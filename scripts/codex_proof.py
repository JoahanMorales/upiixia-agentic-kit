#!/usr/bin/env python3
"""The one command a person runs on a computer with Codex CLI installed and signed in (UAK-329):

    python3 scripts/codex_proof.py STEP [ARGS]      from a clone of the kit's repository

STEP is the name of a file in scripts/codex_proof_steps/ (config, and the steps later tasks add: guard, e2e, measure,
quickstart); the runner finds them by name, so a new step is one new file and no table to edit. It needs Python 3.8 or
newer (standard library only), Git and Bash, and nothing from any other machine. It prints a short block to paste on the
pull request and writes the same to ~/uak-codex-proof/STEP-SHORTSHA.json.

What it never does: ask for input; change the person's Codex configuration (config.toml is read before the step and put
back byte for byte after it: `codex exec --trust` saves the trust of the throwaway folder there, and its help says so),
their global Git configuration, or anything outside one throwaway folder (removed at the end) and the result folder.
What a result never holds: an account name or e-mail address, an absolute path, a key or token (the kit's secret scan
runs on it), text of Codex's auth file. The writer refuses such a result and writes nothing (exit 3).

A step file defines `run(proof, args)` and uses the Proof object below: `record` a pass/fail/skip per check with a short
reason code, `fact` short values, `hint` one sentence that says what to do next, `project` for a throwaway project with
the kit installed, `codex_run` and `codex_exec` to run Codex, `add_recording_hooks` and `hook_records` for the shapes of
Codex's hook payloads. Optional: `NEEDS_CODEX = False` for a step that runs without Codex.

Every way out ends the same way, in this order (normal end, a failing step, an exception, a timeout, Ctrl+C, SIGTERM,
SIGHUP): every process the runner started is stopped (its whole process group and every descendant seen by `ps`, first
SIGTERM, after GRACE seconds SIGKILL, then checked gone within KILL_WAIT seconds; on Windows `taskkill /T /F`, the whole
tree), only then config.toml is put back (the last write to it: no process of the run is left to write after it), then
the throwaway folder is removed, then the lock is released. A signal never interrupts that clean-up: the handler only
notes it, and the running command is stopped at its next check (a quarter of a second). If a process cannot be stopped
the result says so (fact codex_processes = still-running, codex_config = codex-still-running, exit 1) and the block
tells the person how to stop it; it never says "restored" then.

config.toml is put back THROUGH its path as the person has it: the bytes and the mode read before Codex started (after
the lock is taken), a symlink stays a symlink (re-made if Codex replaced it) and its target gets the bytes back, a file
that did not exist is removed again. A restore that does not end with the same kind of file, bytes and mode says
restore-failed, never restored or unchanged.

One run at a time: the lock is the folder ~/uak-codex-proof/.lock (made with mkdir, which only one process can win),
holding the runner's process id and start time. It is stale, and taken over, when that process no longer exists on this
computer, when it is older than LOCK_STALE seconds (no run lasts that long), or when it has had no owner file for 60
seconds. A second run while one is alive stops at once with exit 4 and one sentence, and writes nothing.

Known limits of the writer, on purpose: a secret split across two fields is not seen as one (each value is checked on
its own); a JWT-shaped value (three base64url parts) passes the kit's secret scan, so only the auth-file check and the
character set stand between such a value and the result.

Exit codes: 0 every check passed, 1 a check failed (the result is written), 2 usage, 3 the writer refused the result,
4 something the runner needs is missing (Codex, Git, Bash, Python 3.8) or another run holds the lock.
Test: kit/.uak/tests/test_codex_config_truth.py runs step config against a stand-in codex."""
import hashlib
import importlib.util
import json
import os
import platform
import re
import shlex
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.dont_write_bytecode = True  # nothing written into the clone
REPO = Path(__file__).resolve().parents[1]
STEPS_DIR = REPO / "scripts" / "codex_proof_steps"
RESULT_FOLDER = "uak-codex-proof"
MIN_CODEX = (0, 173, 0)
INSTALL_CODEX = ("Codex CLI was not found on PATH: install it as the README of github.com/openai/codex says "
                 "(npm install -g @openai/codex, or brew install --cask codex), sign in by running codex once, "
                 "then run this command again.")
RECORDER = "uak proof recorder"
SCHEMA = 1
GRACE = 3.0       # seconds a stopped process gets after SIGTERM before SIGKILL
KILL_WAIT = 5.0   # seconds to see it gone after SIGKILL
POLL = 0.25       # how often a running command looks for a signal
LOCK_NAME = ".lock"
LOCK_STALE = 12 * 3600
STEP_NAME = re.compile(r"[a-z][a-z0-9_]*")

# ---------------------------------------------------------------- the result and its writer

OUTCOMES = ("pass", "fail", "skip")
TEXT = re.compile(r"[A-Za-z0-9._:/-]*")  # always with fullmatch: a trailing newline is a character outside the set
MAX_TEXT = 240
# Each top-level key and its kind; every key is required. "text" is letters, digits and . _ : / - only.
TOP = {"schema": "int", "step": "text", "result": "outcome", "kit_commit": "text", "kit_worktree": "text",
       "codex_version": "text", "os": "text", "os_release": "text", "machine": "text", "bash_version": "text",
       "awk": "text", "python_version": "text", "git_version": "text", "started": "text", "seconds": "number",
       "steps": "steps", "facts": "facts"}
STEP_KEYS = {"name": "text", "result": "outcome", "reason": "text", "seconds": "number", "tokens_input": "int",
             "tokens_cached": "int", "tokens_output": "int", "tokens_reasoning": "int"}
STEP_REQUIRED = ("name", "result", "reason", "seconds")
FACT_KEYS = {"name": "text", "value": "value"}
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+")
PATHISH = re.compile(r"(^[/~\\])|(^[A-Za-z]:[/\\])|\\|(^|[^A-Za-z0-9])(Users|home|private|var/folders|tmp)/")
AUTH_RUN = re.compile(r"[A-Za-z0-9_-]{20,}")
AUTH_WINDOW = 16


class Refused(Exception):
    """The result holds something it must not: nothing is written. The message names the field, never the value."""

    def __init__(self, field, kind):
        Exception.__init__(self, "the result was not written: %s holds %s" % (field, KIND_WORDS.get(kind, kind)))
        self.field, self.kind = field, kind


KIND_WORDS = {"email": "an e-mail address", "path": "an absolute path or a home folder", "secret": "what the kit's secret "
              "scan holds back", "auth": "text of Codex's auth file", "key": "a key outside the result's schema",
              "charset": "a character outside letters, digits and . _ : / -", "type": "a value of the wrong kind",
              "result": "a result that is not pass, fail or skip", "length": "a text over %d characters" % MAX_TEXT,
              "scan": "a value the secret scan could not check (it did not run)",
              "step": "a step name that is not a lowercase letter followed by lowercase letters, digits or _"}


def lookup_env(env):
    merged = dict(os.environ)
    merged.update(env or {})
    return merged


def codex_home(env=None):
    env = lookup_env(env)
    if env.get("CODEX_HOME"):
        return Path(env["CODEX_HOME"])
    return Path(env.get("HOME") or os.path.expanduser("~")) / ".codex"


def auth_runs(env=None):
    """Runs of 20+ token characters in the string values of Codex's auth file; kept in memory only, never shown."""
    path = codex_home(env) / "auth.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    runs, stack = [], [data]
    while stack:
        item = stack.pop()
        if isinstance(item, dict):
            stack.extend(item.values())
        elif isinstance(item, list):
            stack.extend(item)
        elif isinstance(item, str):
            runs.extend(AUTH_RUN.findall(item))
    return runs


def home_markers(env=None):
    env = lookup_env(env)
    marks = set()
    for value in (env.get("HOME"), env.get("USERPROFILE"), os.path.expanduser("~")):
        if value:
            text = value.replace("\\", "/").rstrip("/")
            text = re.sub(r"^[A-Za-z]:", "", text).lstrip("/")
            if len(text) >= 6:
                marks.add(text.lower())
    return marks


def check_text(field, value, auth, homes):
    if not isinstance(value, str):
        raise Refused(field, "type")
    if EMAIL.search(value):
        raise Refused(field, "email")
    low = value.lower()
    if PATHISH.search(value) or any(h in low for h in homes):
        raise Refused(field, "path")
    if auth and len(value) >= AUTH_WINDOW:
        blob = "\n".join(auth)
        if any(value[i:i + AUTH_WINDOW] in blob for i in range(len(value) - AUTH_WINDOW + 1)):
            raise Refused(field, "auth")
    if not TEXT.fullmatch(value):
        raise Refused(field, "charset")
    if len(value) > MAX_TEXT:
        raise Refused(field, "length")


def check_value(field, kind, value, auth, homes):
    number = isinstance(value, (int, float)) and not isinstance(value, bool)
    if kind == "int":
        if not (number and isinstance(value, int) and value >= 0):
            raise Refused(field, "type")
    elif kind == "number":
        if not (number and value >= 0 and value == value and value != float("inf")):
            raise Refused(field, "type")
    elif kind == "outcome":
        if value not in OUTCOMES:
            raise Refused(field, "result" if isinstance(value, str) else "type")
    elif kind == "value":
        if not number:
            check_text(field, value, auth, homes)
    else:
        check_text(field, value, auth, homes)


def check_entries(field, entries, keys, required, auth, homes):
    if not isinstance(entries, list) or len(entries) > 400:
        raise Refused(field, "type")
    for n, entry in enumerate(entries):
        where = "%s[%d]" % (field, n)
        if not isinstance(entry, dict):
            raise Refused(where, "type")
        for key in entry:
            if key not in keys:
                raise Refused(where, "key")
        for key in required:
            if key not in entry:
                raise Refused(where + "." + key, "key")
        for key, value in entry.items():
            check_value(where + "." + key, keys[key], value, auth, homes)


def validate(result, env=None):
    """Refused unless every key is the schema's and every value is a number, an outcome or a short safe text."""
    if not isinstance(result, dict):
        raise Refused("result", "type")
    auth, homes = auth_runs(env), home_markers(env)
    for key in result:
        if key not in TOP:
            raise Refused(key if TEXT.fullmatch(str(key)) and len(str(key)) < 40 else "a key", "key")
    for key in TOP:
        if key not in result:
            raise Refused(key, "key")
    # The step names the result file: the writer itself refuses anything but a step name (no ../, no folder).
    if not (isinstance(result["step"], str) and STEP_NAME.fullmatch(result["step"])):
        raise Refused("step", "step")
    for key, kind in TOP.items():
        if kind == "steps":
            check_entries(key, result[key], STEP_KEYS, STEP_REQUIRED, auth, homes)
        elif kind == "facts":
            check_entries(key, result[key], FACT_KEYS, ("name", "value"), auth, homes)
        else:
            check_value(key, kind, result[key], auth, homes)


def secret_scan(text, bash):
    """The kit's own scanner (kit/.uak/bin/secret-scan) on the exact bytes that would be written."""
    folder = tempfile.mkdtemp(prefix="uak-proof-scan-")
    try:
        Path(folder, "result.json").write_bytes(text.encode("utf-8"))
        scanner = (REPO / "kit/.uak/bin/secret-scan").as_posix()
        try:
            done = subprocess.run([bash, scanner, "--directory", Path(folder).as_posix(), "--decisions",
                                   Path(folder, "no-decisions").as_posix()], stdin=subprocess.DEVNULL,
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=120)
        except (OSError, subprocess.SubprocessError):
            raise Refused("the result", "scan")
        if done.returncode == 1:
            raise Refused("the result", "secret")
        if done.returncode != 0:
            raise Refused("the result", "scan")
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def result_name(result):
    step, sha = result.get("step"), result.get("kit_commit", "")
    if not (isinstance(step, str) and STEP_NAME.fullmatch(step)):
        raise Refused("step", "step")
    return "%s-%s.json" % (step, sha[:12] if re.fullmatch(r"[0-9a-f]{12,40}", sha) else "nogit")


def write_result(result, folder, env=None, bash=None):
    """Validate, scan and write RESULT as FOLDER/STEP-SHORTSHA.json; Refused (and nothing written) otherwise."""
    validate(result, env)
    text = json.dumps(result, indent=2) + "\n"
    secret_scan(text, bash or find_bash())
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / result_name(result)
    part = folder / (".writing-" + path.name)
    part.write_bytes(text.encode("utf-8"))
    os.replace(str(part), str(path))
    return path


# ---------------------------------------------------------------- the shape of a hook payload (values are not kept)

KEY = re.compile(r"^[A-Za-z0-9_]{1,40}$")
NAME = re.compile(r"^[A-Za-z0-9_.:-]{1,60}$")


def json_type(value):
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "list"
    return "object" if isinstance(value, dict) else "other"


def shape_of(obj):
    keys, unreadable = {}, 0
    for key, value in obj.items():
        if isinstance(key, str) and KEY.match(key):
            keys[key] = json_type(value)
        else:
            unreadable += 1
    return keys, unreadable


def hook_shape(payload):
    """Key names and JSON types of a hook payload; of its values only the event, the tool's name and the model (Codex's
    own identifiers, checked against a strict pattern), and whether the command was `git status`."""
    keys, unreadable = shape_of(payload)
    event = payload.get("hook_event_name")
    tool = payload.get("tool_name")
    model = payload.get("model")
    out = {"event": event if isinstance(event, str) and NAME.match(event) else "unknown",
           "tool_name": tool if isinstance(tool, str) and NAME.match(tool) else None,
           "model": model if isinstance(model, str) and re.match(r"^[a-z0-9][a-z0-9.-]{0,40}$", model) else None,
           "keys": keys, "unreadable_keys": unreadable, "tool_input": None, "command_shape": None, "git_status": False}
    tool_input = payload.get("tool_input")
    if isinstance(tool_input, dict):
        out["tool_input"], extra = shape_of(tool_input)
        out["unreadable_keys"] += extra
        command = tool_input.get("command")
        out["command_shape"] = "missing" if "command" not in tool_input else json_type(command)
        if isinstance(command, list):
            command = " ".join(str(c) for c in command)
        out["git_status"] = isinstance(command, str) and "git status" in command
    return out


def record_hook(outfile):
    """`codex_proof.py --record-hook FILE`, run by Codex as a hook: one line of shape per call; silent, always exit 0."""
    try:
        payload = json.loads(sys.stdin.read() or "{}")
        if isinstance(payload, dict):
            with open(outfile, "a", encoding="utf-8") as f:
                f.write(json.dumps(hook_shape(payload)) + "\n")
    except Exception:  # noqa: BLE001 - a recorder must never change what Codex does
        pass
    return 0


# ---------------------------------------------------------------- running things

def find_bash():
    if os.name == "nt":  # System32's bash is WSL's launcher, not Git Bash
        for root in (os.environ.get("ProgramFiles", "C:/Program Files"), os.environ.get("ProgramW6432", "")):
            candidate = Path(root, "Git", "bin", "bash.exe") if root else None
            if candidate and candidate.is_file():
                return str(candidate)
    return shutil.which("bash")


def safe(text, default="unknown", limit=60):
    """A system string (a version, a release) as a result text: other characters become -, cut at LIMIT."""
    text = re.sub(r"[^A-Za-z0-9._:/-]", "-", (text or "").strip())[:limit]
    return text or default


def version_in(text, pattern=r"\d+(\.\d+)+"):
    m = re.search(pattern, text or "")
    return m.group(0) if m else "unknown"


class Ran(object):
    def __init__(self, returncode, stdout, stderr, seconds, timed_out=False):
        self.returncode, self.stdout, self.stderr = returncode, stdout, stderr
        self.seconds, self.timed_out = seconds, timed_out


class ExecRun(object):
    def __init__(self, ran, events):
        self.ran, self.events = ran, events
        self.returncode, self.seconds, self.timed_out = ran.returncode, ran.seconds, ran.timed_out
        self.tokens = {"input": 0, "cached": 0, "output": 0, "reasoning": 0}
        self.event_types, self.item_types, self.last_message, self.turns = [], [], "", 0
        fields = (("input", "input_tokens"), ("cached", "cached_input_tokens"), ("output", "output_tokens"),
                  ("reasoning", "reasoning_output_tokens"))
        for event in events:
            kind = event.get("type")
            if isinstance(kind, str) and NAME.match(kind) and kind not in self.event_types:
                self.event_types.append(kind)
            item = event.get("item") if isinstance(event.get("item"), dict) else {}
            itype = item.get("type")
            if isinstance(itype, str) and NAME.match(itype) and itype not in self.item_types:
                self.item_types.append(itype)
            if itype == "agent_message" and isinstance(item.get("text"), str):
                self.last_message = item["text"]
            if kind == "turn.completed":
                self.turns += 1
                usage = event.get("usage") if isinstance(event.get("usage"), dict) else {}
                for mine, theirs in fields:
                    value = usage.get(theirs)
                    if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
                        self.tokens[mine] += value


class StepStop(Exception):
    """End the step here; the reason is already recorded."""


class Interrupted(BaseException):
    """A signal reached the runner. Raised by Proof.run once what it ran is stopped (never by the signal handler, so
    nothing is cut half-way); a BaseException, so a step's `except Exception` cannot swallow it."""

    def __init__(self, signum):
        BaseException.__init__(self, signum)
        self.signum = signum


class Proof(object):
    """What a step file gets: see the module's docstring."""

    def __init__(self, step):
        self.step, self.repo, self.kit = step, REPO, REPO / "kit"
        self.steps, self.facts, self.hints = [], [], []
        self.codex = shutil.which("codex")
        self.bash = find_bash()
        self.git = shutil.which("git")
        self.scratch = None
        self.env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
        for k in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_PREFIX"):
            self.env.pop(k, None)
        self.user_config = codex_home() / "config.toml"
        self.user_config_before = None  # a FileState, read once the lock is held and before Codex runs (main)
        self.codex_help_text = None
        self.signal = None       # the first signal the runner got (the handler only notes it)
        self.phase = "setup"     # setup, step (a signal ends the step), cleanup (nothing ends it)
        self.survivors = []      # (process group, [process ids]) that SIGKILL did not end
        self.stopped = 0         # commands the runner had to stop (timeout, signal, error, or left a process behind)

    # recording
    def record(self, name, result, reason, seconds=0.0, tokens=None):
        entry = {"name": name, "result": result, "reason": safe(reason, "none"), "seconds": round(max(seconds, 0.0), 2)}
        if tokens:
            entry.update(tokens_input=tokens["input"], tokens_cached=tokens["cached"], tokens_output=tokens["output"],
                         tokens_reasoning=tokens["reasoning"])
        self.steps.append(entry)
        return result == "pass"

    def check(self, name, ok, reason_ok, reason_fail, seconds=0.0, tokens=None):
        return self.record(name, "pass" if ok else "fail", reason_ok if ok else reason_fail, seconds, tokens)

    def skip(self, names, reason):
        for name in names:
            self.record(name, "skip", reason)

    def fact(self, name, value):
        value = value if isinstance(value, (int, float)) else safe(str(value), "none", MAX_TEXT)
        self.facts.append({"name": name, "value": value})

    def fact_list(self, name, items):
        """ITEMS joined by / as one or more facts NAME, NAME.2 … of at most MAX_TEXT characters each."""
        chunks, cur = [], ""
        for item in items:
            item = safe(item, limit=MAX_TEXT)
            if cur and len(cur) + 1 + len(item) > MAX_TEXT:
                chunks.append(cur)
                cur = ""
            cur = item if not cur else cur + "/" + item
        chunks.append(cur or "none")
        for n, chunk in enumerate(chunks):
            self.facts.append({"name": name if n == 0 else "%s.%d" % (name, n + 1), "value": chunk})

    def hint(self, sentence):
        if sentence not in self.hints:
            self.hints.append(sentence)

    def stop(self, sentence=None):
        if sentence:
            self.hint(sentence)
        raise StepStop()

    # running
    def run(self, argv, cwd=None, timeout=120, env=None):
        """Run ARGV with no input (stdin closed), in its own process group (Windows: its own tree). Whatever it started
        is stopped whole (stop_tree) when it times out, when the runner gets a signal, on any exception, and when it
        ends but leaves a process behind; during the step a signal then ends the step with Interrupted."""
        if self.signal and self.phase == "step":
            raise Interrupted(self.signal)
        started = time.monotonic()
        extra = {"start_new_session": True} if os.name != "nt" else {}
        try:
            proc = subprocess.Popen([str(a) for a in argv], cwd=str(cwd) if cwd else None, env=env or self.env,
                                    stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, **extra)
        except OSError as exc:
            return Ran(127, "", str(exc), time.monotonic() - started)
        out = err = None
        timed_out = ended_at = None
        try:
            while True:
                try:
                    out, err = proc.communicate(timeout=POLL)
                    break
                except subprocess.TimeoutExpired:
                    pass
                now = time.monotonic()
                if self.signal and self.phase == "step":
                    break
                if now - started >= timeout:
                    timed_out = True
                    break
                if proc.poll() is not None:  # it ended, but something it started still holds its output open
                    ended_at = ended_at or now
                    if now - ended_at > GRACE:
                        break
        except BaseException:
            self.stop_tree(proc)
            raise
        if self.stop_tree(proc) or out is None:
            self.stopped += 1
        if out is None:
            try:
                out, err = proc.communicate(timeout=2)
            except (subprocess.TimeoutExpired, OSError, ValueError) as exc:
                out, err = getattr(exc, "output", None), getattr(exc, "stderr", None)
                for pipe in (proc.stdout, proc.stderr):
                    try:
                        pipe.close()
                    except (OSError, ValueError):
                        pass
        if self.signal and self.phase == "step":
            raise Interrupted(self.signal)
        return Ran(proc.returncode if proc.returncode is not None else -9, (out or b"").decode("utf-8", "replace"),
                   (err or b"").decode("utf-8", "replace"), time.monotonic() - started, bool(timed_out))

    def stop_tree(self, proc):
        """stop_tree(PROC); a survivor is kept for the result. True when anything had to be stopped."""
        had, survivors = stop_tree(proc)
        if survivors:
            self.survivors.append((proc.pid, survivors))
        return had

    def git_run(self, folder, *args):
        return self.run([self.git, "-C", folder, "-c", "commit.gpgsign=false"] + list(args))

    def codex_run(self, args, cwd=None, timeout=120):
        return self.run([self.codex] + list(args), cwd=cwd, timeout=timeout)

    def codex_exec(self, cwd, args, prompt, timeout=900):
        """`codex exec ARGS PROMPT` in CWD; ARGS must hold --json. The JSONL events are read; nothing is printed."""
        ran = self.codex_run(["exec"] + list(args) + [prompt], cwd=cwd, timeout=timeout)
        events = []
        for line in ran.stdout.splitlines():
            line = line.strip()
            if line.startswith("{"):
                try:
                    event = json.loads(line)
                except ValueError:
                    continue
                if isinstance(event, dict):
                    events.append(event)
        return ExecRun(ran, events)

    def throwaway(self, name):
        path = Path(self.scratch, name)
        path.mkdir(parents=True)
        return Path(os.path.realpath(str(path)))

    def project(self, name="project", mode="sprint", harness="codex"):
        """A throwaway Git project with one empty commit and the kit installed (install.sh --harness HARNESS); None
        when a part fails, with the step `project` recorded either way."""
        started = time.monotonic()
        folder = self.throwaway(name)
        steps = (["init", "-q"], ["symbolic-ref", "HEAD", "refs/heads/main"],
                 ["-c", "user.name=uak-proof", "-c", "user.email=uak-proof@example.invalid", "commit", "-q",
                  "--allow-empty", "-m", "throwaway"])
        for args in steps:
            ran = self.git_run(folder, *args)
            if ran.returncode:
                self.record("project", "fail", "git-exit-%d" % ran.returncode, time.monotonic() - started)
                self.hint("Git could not make a throwaway repository: check that git works in a terminal, then run "
                          "this command again.")
                return None
        env = dict(self.env, UAK_EXTERNAL_SKILLS="off")
        ran = self.run([self.bash, (self.repo / "install.sh").as_posix(), "--mode", mode, "--harness", harness,
                        folder.as_posix()], env=env, timeout=300)
        if ran.returncode:
            self.record("project", "fail", "install-exit-%d" % ran.returncode, time.monotonic() - started)
            self.hint("The kit's installer failed in the throwaway folder: run this command again; if it fails "
                      "twice, paste this block on the pull request as it is.")
            return None
        exclude = folder / ".git" / "info" / "exclude"
        exclude.parent.mkdir(parents=True, exist_ok=True)
        with open(str(exclude), "a", encoding="utf-8") as f:
            f.write("\n.uak-proof/\n")
        self.record("project", "pass", "installed-" + harness + "-" + mode, time.monotonic() - started)
        return folder

    def add_recording_hooks(self, project, events):
        """Add, beside the kit's own hooks in PROJECT/.codex/hooks.json, one recorder per event: it keeps the key names
        and types of each payload in PROJECT/.uak-proof/hooks.jsonl (read with hook_records)."""
        out = project / ".uak-proof" / "hooks.jsonl"
        out.parent.mkdir(parents=True, exist_ok=True)
        command = " ".join(shlex.quote(p) for p in (Path(sys.executable).as_posix(), Path(__file__).resolve().as_posix(),
                                                   "--record-hook", out.as_posix()))
        path = project / ".codex" / "hooks.json"
        data = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {"hooks": {}}
        for event in events:
            data.setdefault("hooks", {}).setdefault(event, []).append(
                {"hooks": [{"type": "command", "command": command, "timeout": 30, "statusMessage": RECORDER}]})
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        return out

    def hook_records(self, project):
        records = []
        path = project / ".uak-proof" / "hooks.jsonl"
        text = path.read_text(encoding="utf-8") if path.is_file() else ""
        for line in text.splitlines():
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            if isinstance(rec, dict):
                records.append(rec)
        return records

    def user_config_changed(self):
        return self.user_config_before is not None and not FileState(self.user_config).same(self.user_config_before)

    def user_hooks(self):
        """yes, no or unknown: does the person have hooks at user level (CODEX_HOME/hooks.json, or a [hooks] table in
        config.toml)? Only the answer is kept, never what the hooks are."""
        found = "no"
        path = codex_home() / "hooks.json"
        if os.path.lexists(str(path)):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                hooks = data.get("hooks") if isinstance(data, dict) else None
                found = "yes" if hooks else found
            except (OSError, ValueError):
                found = "unknown"
        before = self.user_config_before
        text = (before.data or b"").decode("utf-8", "replace") if before is not None else ""
        top = True
        for line in text.splitlines():
            if re.match(r"\s*\[\[?\s*hooks\s*[.\]]", line) or (top and re.match(r"\s*hooks\s*=", line)):
                return "yes"
            if line.strip().startswith("["):
                top = False
        return found


def read_bytes(path):
    try:
        return Path(path).read_bytes()
    except OSError:
        return None


class FileState(object):
    """What a path is: its kind seen without following a symlink (absent, file, symlink, other), the symlink's target,
    and through the path the bytes and the permission bits."""

    def __init__(self, path):
        self.kind, self.link, self.data, self.mode = "absent", None, None, None
        try:
            st = os.lstat(str(path))
        except OSError:
            return
        if stat.S_ISLNK(st.st_mode):
            self.kind, self.link = "symlink", os.readlink(str(path))
        elif stat.S_ISREG(st.st_mode):
            self.kind = "file"
        else:
            self.kind = "other"
            return
        try:
            self.mode = stat.S_IMODE(os.stat(str(path)).st_mode)
            with open(str(path), "rb") as f:
                self.data = f.read()
        except OSError:  # a symlink to nothing, or a file the runner cannot read
            pass

    def same(self, other):
        return (self.kind, self.link, self.data, self.mode) == (other.kind, other.link, other.data, other.mode)


def put_back(path, before):
    """Make PATH what BEFORE was, through the path as the person has it: a symlink is re-made if it was replaced and its
    target gets the bytes back; a file is written in place (same file, same mode); a path that was absent is removed.
    OSError when it cannot; the caller compares the result either way."""
    path = Path(path)
    now = FileState(path)
    if before.kind == "absent":
        if now.kind != "absent":
            os.remove(str(path))
        return
    if before.kind == "symlink" and (now.kind != "symlink" or now.link != before.link):
        part = path.with_name(path.name + ".uak-proof-link")
        if os.path.lexists(str(part)):
            os.remove(str(part))
        os.symlink(before.link, str(part))
        os.replace(str(part), str(path))  # replaces the name only: the link comes back, its target is not touched
    elif before.kind == "file" and now.kind == "symlink":
        os.remove(str(path))
    elif before.kind not in ("file", "symlink"):
        return  # not a regular file: nothing the runner may write
    if before.data is None:
        return  # a symlink to nothing, or unreadable before: nothing to write back
    if FileState(path).data != before.data:
        with open(str(path), "wb") as f:  # through the symlink, into the same file: its mode stays
            f.write(before.data)
    if FileState(path).mode != before.mode:
        os.chmod(str(path), before.mode)


def ps_table():
    """{pid: (ppid, pgid, zombie)} of every process (POSIX `ps`), or None when ps cannot be run."""
    try:
        done = subprocess.run(["ps", "-A", "-o", "pid=", "-o", "ppid=", "-o", "pgid=", "-o", "stat="],
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return None
    if done.returncode != 0:
        return None
    table = {}
    for line in done.stdout.decode("ascii", "replace").splitlines():
        parts = line.split()
        if len(parts) >= 4 and parts[0].isdigit() and parts[1].isdigit() and parts[2].isdigit():
            table[int(parts[0])] = (int(parts[1]), int(parts[2]), parts[3].startswith("Z"))
    return table


def family_of(table, leader, known=()):
    """The live processes of LEADER's group, of the processes in KNOWN, and every descendant of those (zombies left
    out: they are dead and only wait to be reaped)."""
    found = {pid for pid, (_ppid, pgid, _z) in table.items() if pgid == leader}
    found |= {pid for pid in known if pid in table}
    found.add(leader)
    grew = True
    while grew:
        more = {pid for pid, (ppid, _pgid, _z) in table.items() if ppid in found and pid not in found}
        found |= more
        grew = bool(more)
    found.discard(os.getpid())
    return {pid for pid in found if pid in table and not table[pid][2]}


def stop_tree(proc, grace=GRACE, kill_wait=KILL_WAIT):
    """Stop PROC and everything it started. Returns (had, survivors): had is True when anything was still running,
    survivors the process ids still alive after SIGKILL and KILL_WAIT seconds (empty: all gone, checked)."""
    if os.name == "nt":
        if proc.poll() is not None:
            return False, []  # what an ended process left behind cannot be found by its tree on Windows
        try:
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], stdin=subprocess.DEVNULL,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
        except (OSError, subprocess.SubprocessError):
            pass
        try:
            proc.wait(timeout=kill_wait)
            return True, []
        except subprocess.TimeoutExpired:
            return True, [proc.pid]
    leader = proc.pid  # start_new_session: it leads its own process group

    def alive(known):
        proc.poll()  # reap the leader once it is dead
        table = ps_table()
        if table is None:  # no ps: the group alone, by signal 0
            try:
                os.killpg(leader, 0)
            except OSError:
                return set()
            return {leader}
        return family_of(table, leader, known)

    family = alive(set())
    if not family:
        return False, []
    for sig, wait in ((signal.SIGTERM, grace), (signal.SIGKILL, kill_wait)):
        try:
            os.killpg(leader, sig)
        except OSError:
            pass
        for pid in family - {leader}:  # a descendant that left the group (setsid) is still the run's
            try:
                os.kill(pid, sig)
            except OSError:
                pass
        deadline = time.monotonic() + wait
        while True:
            family = alive(family)
            if not family:
                return True, []
            if time.monotonic() >= deadline:
                break
            time.sleep(0.1)
    return True, sorted(family)


def remove_tree(path):
    def retry(func, name, _info):  # Git objects are read-only on Windows
        try:
            os.chmod(name, 0o700)
            func(name)
        except OSError:
            pass
    if sys.version_info >= (3, 12):
        shutil.rmtree(str(path), onexc=retry)
    else:
        shutil.rmtree(str(path), onerror=retry)


# ---------------------------------------------------------------- the run

def steps_available():
    return sorted(p.stem for p in STEPS_DIR.glob("*.py") if re.match(r"^[a-z][a-z0-9_]*$", p.stem))


def load_step(name):
    spec = importlib.util.spec_from_file_location("codex_proof_step_" + name, str(STEPS_DIR / (name + ".py")))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def project_trust(config_text, folder):
    """yes, untrusted or no: what the person's config.toml says about FOLDER (the kit's clone)."""
    names = {str(folder), folder.as_posix(), os.path.realpath(str(folder))}
    lines = config_text.splitlines()
    for n, line in enumerate(lines):
        m = re.match(r"""^\s*\[projects\.(?:"((?:[^"\\]|\\.)*)"|'([^']*)')\]\s*$""", line)
        if not m:
            continue
        key = m.group(1).replace("\\\\", "\\") if m.group(1) is not None else m.group(2)
        if key.rstrip("/\\") not in {x.rstrip("/\\") for x in names}:
            continue
        for follow in lines[n + 1:]:
            if follow.strip().startswith("["):
                break
            t = re.match(r"""^\s*trust_level\s*=\s*["']([a-z]+)["']""", follow)
            if t:
                return "yes" if t.group(1) == "trusted" else "untrusted"
    return "no"


def system_facts(proof):
    def out(argv):
        ran = proof.run(argv, timeout=20) if argv[0] else Ran(127, "", "", 0)
        return (ran.stdout + "\n" + ran.stderr) if ran.returncode == 0 else ""
    bash = out([proof.bash, "-c", 'printf "%s" "$BASH_VERSION"']) if proof.bash else ""
    awk_bin = shutil.which("awk")
    awk_text = ""
    if awk_bin:
        for args in (["--version"], ["-W", "version"], ["-version"]):
            awk_text = out([awk_bin] + args)
            if awk_text.strip():
                break
    flavor = ("gnu" if "GNU Awk" in awk_text else "mawk" if "mawk" in awk_text else "busybox" if "BusyBox" in awk_text
              else "bsd" if re.search(r"awk version \d", awk_text) else "other" if awk_bin else "none")
    release = platform.mac_ver()[0] or platform.release()
    return {"os": safe(platform.system()), "os_release": safe(release), "machine": safe(platform.machine()),
            "bash_version": version_in(bash), "awk": flavor + ":" + version_in(awk_text, r"\d[\d.]*"),
            "python_version": safe(platform.python_version()),
            "git_version": version_in(out([proof.git, "--version"]) if proof.git else "")}


def print_block(result, hints):
    lines = ["uak codex proof", "step %s: %s" % (result["step"], result["result"].upper()),
             "kit_commit: %s (%s)" % (result["kit_commit"], result["kit_worktree"]),
             "codex: %s" % result["codex_version"],
             "system: %s %s %s · bash %s · awk %s · python %s · git %s" % (
                 result["os"], result["os_release"], result["machine"], result["bash_version"], result["awk"],
                 result["python_version"], result["git_version"]),
             "started: %s · seconds: %s" % (result["started"], result["seconds"])]
    for s in result["steps"]:
        line = "%s %s %s %.1fs" % (s["result"].upper(), s["name"], s["reason"], s["seconds"])
        if "tokens_input" in s:
            line += " tokens in %d cached %d out %d reasoning %d" % (s["tokens_input"], s["tokens_cached"],
                                                                     s["tokens_output"], s["tokens_reasoning"])
        lines.append(line)
    lines += ["fact %s = %s" % (f["name"], f["value"]) for f in result["facts"]]
    print("----- paste everything between the two dashed lines on the pull request -----")
    print("```text")
    print("\n".join(lines))
    print("```")
    print("----- end of the block -----")
    print("The same is in ~/%s/%s" % (RESULT_FOLDER, result_name(result)))
    for sentence in hints:
        print("Next: " + sentence)


def usage(stream):
    stream.write("Usage: python3 scripts/codex_proof.py STEP [ARGS]\nSteps (files in scripts/codex_proof_steps/): %s\n"
                 % ", ".join(steps_available()))


def main(argv):
    if argv[:1] == ["--record-hook"] and len(argv) == 2:
        return record_hook(argv[1])
    if not argv or argv[0] in ("-h", "--help"):
        usage(sys.stdout if argv else sys.stderr)
        return 0 if argv else 2
    name, args = argv[0], argv[1:]
    if not re.match(r"^[a-z][a-z0-9_]*$", name) or not (STEPS_DIR / (name + ".py")).is_file():
        sys.stderr.write("There is no step %r. The steps are: %s. Run, for example: python3 scripts/codex_proof.py config\n"
                         % (name[:40], ", ".join(steps_available())))
        return 2
    if sys.version_info < (3, 8):
        print("This runner needs Python 3.8 or newer: install the Xcode command line tools (xcode-select --install) "
              "and run it with python3.")
        return 4
    proof = Proof(name)
    module = load_step(name)
    for tool, words in ((proof.git, "Git was not found on PATH: install the Xcode command line tools "
                                     "(xcode-select --install), then run this command again."),
                        (proof.bash, "Bash was not found on PATH: it comes with macOS; open a new Terminal window and "
                                      "run this command again.")):
        if not tool:
            print(words)
            return 4
    if getattr(module, "NEEDS_CODEX", True) and not proof.codex:
        print(INSTALL_CODEX)
        return 4

    def on_signal(signum, _frame):
        # Only noted: the running command is stopped at its next check and the clean-up runs to its end, uncut.
        if proof.signal is None:
            proof.signal = signum
            try:
                os.write(2, b"Stopping: ending what this run started, then putting your Codex config.toml back.\n")
            except OSError:
                pass
    for sig in ("SIGINT", "SIGTERM", "SIGHUP", "SIGBREAK"):
        if hasattr(signal, sig):
            signal.signal(getattr(signal, sig), on_signal)
    folder = Path(os.path.expanduser("~")) / RESULT_FOLDER
    lock, holder = take_lock(folder)
    if lock is None:
        if holder is None:
            print("The folder ~/%s could not be made: check that your home folder is writable, then run this command "
                  "again." % RESULT_FOLDER)
        else:
            who = ("process %d, started %s" % (holder[0], time.strftime("%H:%M:%S", time.localtime(holder[1])))
                   if holder[0] > 0 else "it is starting")
            print("Another run of this command is going on (%s): let it finish, then run this command again; if no "
                  "other run is going on, delete the folder ~/%s/%s first." % (who, RESULT_FOLDER, LOCK_NAME))
        return 4
    try:
        return run_locked(proof, module, name, args, folder)
    finally:
        release_lock(lock)


def run_locked(proof, module, name, args, folder):
    """The run itself, with the lock held: see the module's docstring for the order of the clean-up."""
    # "Before" is read now: after the lock (no other run's trust entry can be in it) and before anything runs Codex.
    proof.user_config_before = FileState(proof.user_config)
    started, clock = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), time.monotonic()
    head = proof.run([proof.git, "-C", REPO, "rev-parse", "HEAD"])
    commit = head.stdout.strip() if head.returncode == 0 and re.match(r"^[0-9a-f]{40}$", head.stdout.strip()) else "unknown"
    dirty = proof.run([proof.git, "-C", REPO, "status", "--porcelain", "--untracked-files=no"])
    worktree = "unknown" if dirty.returncode else ("changed" if dirty.stdout.strip() else "clean")
    config_text = (proof.user_config_before.data or b"").decode("utf-8", "replace")
    proof.fact("kit_checkout_trusted", project_trust(config_text, REPO))
    codex_version = "none"
    proof.scratch = tempfile.mkdtemp(prefix="uak-codex-proof-")
    try:
        proof.phase = "step"
        if proof.codex:
            ran = proof.codex_run(["--version"], timeout=60)
            codex_version = version_in(ran.stdout, r"\d+\.\d+\.\d+(-[A-Za-z0-9.]+)?") if ran.returncode == 0 else "unknown"
            numbers = tuple(int(x) for x in re.findall(r"\d+", codex_version)[:3]) if codex_version[:1].isdigit() else ()
            new_enough = len(numbers) == 3 and numbers >= MIN_CODEX
            proof.check("codex_version", new_enough, "ok", "exit-%d" % ran.returncode if ran.returncode else "older-than-0.173.0",
                        ran.seconds)
            if not new_enough:
                proof.stop("Codex is missing or older than 0.173.0: update it (npm install -g @openai/codex@latest, or "
                           "brew upgrade --cask codex) and run this command again.")
        module.run(proof, args)
    except StepStop:
        pass
    except Interrupted:
        pass  # recorded below, with a signal that came at any other moment
    except KeyboardInterrupt:  # only if a signal came before the handler was set
        proof.signal = proof.signal or getattr(signal, "SIGINT", 2)
    except Exception as exc:  # noqa: BLE001 - recorded, never shown with its text (it could hold a path)
        proof.record("runner", "fail", "error-" + type(exc).__name__)
        proof.hint("The runner itself failed: paste this block on the pull request as it is.")
    finally:
        # Nothing the step ran is still running (Proof.run stops all of it on every way out), so this is the last write
        # to config.toml; then the throwaway folder goes.
        proof.phase = "cleanup"
        restore_user_config(proof)
        remove_tree(proof.scratch)
    if proof.signal:
        proof.record("runner", "fail", "signal-%d" % proof.signal)
        proof.hint("The run was stopped by a signal before it finished: run the same command again and let it finish.")
    result = {"schema": SCHEMA, "step": name, "result": "fail" if any(s["result"] == "fail" for s in proof.steps) else "pass",
              "kit_commit": commit, "kit_worktree": worktree, "codex_version": codex_version}
    result.update(system_facts(proof))
    result.update(started=started, seconds=round(time.monotonic() - clock, 1), steps=proof.steps, facts=proof.facts)
    try:
        write_result(result, folder, bash=proof.bash)
    except Refused as exc:
        print("%s. Nothing was written: run the step again; if this comes back, paste only this message on the pull "
              "request." % str(exc).capitalize())
        return 3
    print_block(result, proof.hints)
    return 0 if result["result"] == "pass" else 1


def restore_user_config(proof):
    """Put the person's Codex config.toml back as it was before the run (Codex saves --trust and hook trust there):
    through the path, same bytes, same mode, a symlink stays one (put_back). Honest in every state: unchanged, restored,
    restore-failed, or codex-still-running when a process of the run could not be stopped (it could write after)."""
    before = proof.user_config_before
    proof.fact("codex_processes", "still-running" if proof.survivors else "none-left")
    proof.fact("commands_stopped_by_runner", proof.stopped)
    changed = not FileState(proof.user_config).same(before)
    if changed:
        try:
            put_back(proof.user_config, before)
        except OSError:
            pass
    ok = FileState(proof.user_config).same(before)
    state = ("codex-still-running" if proof.survivors else "restore-failed" if not ok else
             "restored" if changed else "unchanged")
    proof.fact("codex_config", state)
    proof.record("codex_config_unchanged", "pass" if state in ("restored", "unchanged") else "fail", state)
    if proof.survivors:
        groups = " ".join(str(group) for group, _pids in proof.survivors)
        proof.record("codex_processes", "fail", "still-running")
        proof.hint("A process this run started could not be stopped (process group %s): stop it in Terminal with "
                   "kill -9 -%s (or quit codex in Activity Monitor), then open ~/.codex/config.toml and delete any "
                   "[projects] entry whose folder name starts with uak-codex-proof." % (groups, groups.split()[0]))
    elif not ok:
        proof.hint("Codex changed your config.toml during the run and it could not be put back exactly: open it and "
                   "delete the [projects] entry whose folder name starts with uak-codex-proof (and check that it is "
                   "still the file or link it was).")


# ---------------------------------------------------------------- one run at a time

def pid_alive(pid):
    """Whether process PID exists on this computer (never sends it a signal that does anything)."""
    if pid <= 0:
        return False
    if os.name == "nt":  # os.kill(pid, 0) would END the process on Windows
        import ctypes
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.OpenProcess.restype = ctypes.c_void_p  # a HANDLE is pointer-sized
        kernel.OpenProcess.argtypes = (ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong)
        kernel.GetExitCodeProcess.argtypes = (ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulong))
        kernel.CloseHandle.argtypes = (ctypes.c_void_p,)
        handle = kernel.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return ctypes.get_last_error() == 5  # access denied: it exists
        code = ctypes.c_ulong()
        try:
            return bool(kernel.GetExitCodeProcess(handle, ctypes.byref(code))) and code.value == 259  # STILL_ACTIVE
        finally:
            kernel.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


def lock_holder(lock):
    """(pid, started) of the live run that holds LOCK, or None when the lock is stale (module docstring)."""
    try:
        words = (lock / "owner").read_text(encoding="ascii").split()
        pid, started = int(words[0]), int(words[1])
    except (OSError, ValueError, IndexError):
        try:
            made = lock.stat().st_mtime
        except OSError:
            return None
        return (0, int(made)) if time.time() - made < 60 else None  # being made right now, or left half-made
    if time.time() - started > LOCK_STALE or not pid_alive(pid):
        return None
    return pid, started


def take_lock(folder):
    """(lock, None) when this run holds the lock now; (None, (pid, started)) when a live run holds it; (None, None) when
    the folder cannot be made."""
    lock = Path(folder) / LOCK_NAME
    try:
        Path(folder).mkdir(parents=True, exist_ok=True)
    except OSError:
        return None, None
    for attempt in range(3):
        try:
            os.mkdir(str(lock))  # atomic: of two runs only one makes it
        except FileExistsError:
            holder = lock_holder(lock)
            if holder is not None:
                return None, holder
            aside = Path(folder) / (".lock-stale-%d-%d" % (os.getpid(), attempt))
            try:
                os.rename(str(lock), str(aside))  # of two runs only one moves the stale lock away
            except OSError:
                continue
            remove_tree(aside)
            continue
        except OSError:
            return None, None
        (lock / "owner").write_text("%d %d\n" % (os.getpid(), int(time.time())), encoding="ascii")
        return lock, None
    return None, lock_holder(lock) or (0, int(time.time()))


def release_lock(lock):
    """Remove LOCK if it is still this run's (a run that lasted past LOCK_STALE may have lost it)."""
    try:
        words = (lock / "owner").read_text(encoding="ascii").split()
    except OSError:
        return
    if words[:1] == [str(os.getpid())]:
        remove_tree(lock)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
