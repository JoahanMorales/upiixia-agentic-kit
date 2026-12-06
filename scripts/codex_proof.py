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

Exit codes: 0 every check passed, 1 a check failed (the result is written), 2 usage, 3 the writer refused the result,
4 something the runner needs is missing (Codex, Git, Bash, Python 3.8).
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

# ---------------------------------------------------------------- the result and its writer

OUTCOMES = ("pass", "fail", "skip")
TEXT = re.compile(r"^[A-Za-z0-9._:/-]*$")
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
              "scan": "a value the secret scan could not check (it did not run)"}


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
    if not TEXT.match(value):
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
            raise Refused(key if TEXT.match(str(key)) and len(str(key)) < 40 else "a key", "key")
    for key, kind in TOP.items():
        if key not in result:
            raise Refused(key, "key")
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
    sha = result.get("kit_commit", "")
    return "%s-%s.json" % (result["step"], sha[:12] if re.match(r"^[0-9a-f]{12,40}$", sha) else "nogit")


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
        self.user_config_before = read_bytes(self.user_config)
        self.codex_help_text = None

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
        """Run ARGV with no input (stdin closed), in its own process group, killed whole at TIMEOUT seconds."""
        started = time.monotonic()
        extra = {"start_new_session": True} if os.name != "nt" else {}
        try:
            proc = subprocess.Popen([str(a) for a in argv], cwd=str(cwd) if cwd else None, env=env or self.env,
                                    stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, **extra)
        except OSError as exc:
            return Ran(127, "", str(exc), time.monotonic() - started)
        try:
            out, err = proc.communicate(timeout=timeout)
            timed_out = False
        except subprocess.TimeoutExpired:
            kill_tree(proc)
            out, err = proc.communicate()
            timed_out = True
        return Ran(proc.returncode, out.decode("utf-8", "replace"), err.decode("utf-8", "replace"),
                   time.monotonic() - started, timed_out)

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
        return read_bytes(self.user_config) != self.user_config_before


def read_bytes(path):
    try:
        return Path(path).read_bytes()
    except OSError:
        return None


def kill_tree(proc):
    try:
        if os.name != "nt":
            os.killpg(proc.pid, signal.SIGKILL)
        else:
            proc.kill()
    except OSError:
        pass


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

    def stop_on_signal(signum, _frame):
        raise SystemExit(128 + signum)
    for sig in ("SIGTERM", "SIGHUP"):
        if hasattr(signal, sig):
            signal.signal(getattr(signal, sig), stop_on_signal)
    started, clock = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), time.monotonic()
    head = proof.run([proof.git, "-C", REPO, "rev-parse", "HEAD"])
    commit = head.stdout.strip() if head.returncode == 0 and re.match(r"^[0-9a-f]{40}$", head.stdout.strip()) else "unknown"
    dirty = proof.run([proof.git, "-C", REPO, "status", "--porcelain", "--untracked-files=no"])
    worktree = "unknown" if dirty.returncode else ("changed" if dirty.stdout.strip() else "clean")
    config_text = (proof.user_config_before or b"").decode("utf-8", "replace")
    proof.fact("kit_checkout_trusted", project_trust(config_text, REPO))
    codex_version = "none"
    proof.scratch = tempfile.mkdtemp(prefix="uak-codex-proof-")
    try:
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
    except KeyboardInterrupt:
        proof.record("runner", "fail", "interrupted")
        proof.hint("The run was interrupted: run the same command again and let it finish.")
    except SystemExit as exc:
        proof.record("runner", "fail", "signal-%s" % exc.code)
        proof.hint("The run was stopped by a signal: run the same command again and let it finish.")
    except Exception as exc:  # noqa: BLE001 - recorded, never shown with its text (it could hold a path)
        proof.record("runner", "fail", "error-" + type(exc).__name__)
        proof.hint("The runner itself failed: paste this block on the pull request as it is.")
    finally:
        restore_user_config(proof)
        remove_tree(proof.scratch)
    result = {"schema": SCHEMA, "step": name, "result": "fail" if any(s["result"] == "fail" for s in proof.steps) else "pass",
              "kit_commit": commit, "kit_worktree": worktree, "codex_version": codex_version}
    result.update(system_facts(proof))
    result.update(started=started, seconds=round(time.monotonic() - clock, 1), steps=proof.steps, facts=proof.facts)
    try:
        write_result(result, Path(os.path.expanduser("~")) / RESULT_FOLDER, bash=proof.bash)
    except Refused as exc:
        print("%s. Nothing was written: run the step again; if this comes back, paste only this message on the pull "
              "request." % str(exc).capitalize())
        return 3
    print_block(result, proof.hints)
    return 0 if result["result"] == "pass" else 1


def restore_user_config(proof):
    """Put the person's Codex config.toml back byte for byte (Codex saves --trust and hook trust there)."""
    now = read_bytes(proof.user_config)
    if now == proof.user_config_before:
        proof.fact("codex_config", "unchanged")
        proof.record("codex_config_unchanged", "pass", "unchanged")
        return
    try:
        if proof.user_config_before is None:
            os.remove(str(proof.user_config))
        else:
            part = proof.user_config.with_name(proof.user_config.name + ".uak-proof-restore")
            part.write_bytes(proof.user_config_before)
            os.replace(str(part), str(proof.user_config))
    except OSError:
        pass
    ok = read_bytes(proof.user_config) == proof.user_config_before
    proof.fact("codex_config", "restored" if ok else "restore-failed")
    proof.record("codex_config_unchanged", "pass" if ok else "fail", "restored" if ok else "restore-failed")
    if not ok:
        proof.hint("Codex changed your config.toml during the run and it could not be put back: open it and delete the "
                   "[projects] entry whose folder name starts with uak-codex-proof.")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
