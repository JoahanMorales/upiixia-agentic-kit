#!/usr/bin/env python3
"""UAK-331: step `e2e` of scripts/codex_proof.py, against a stand-in `codex` on PATH. Nobody has seen a Codex session follow
`uak next`, claim, work test-first, hand in, and a second Codex session review it. The step builds a throwaway project
(not the kit's claims), installs the kit with --harness codex, publishes a one-task plan, runs an author session and a
reviewer session of `codex exec --trust --json --sandbox workspace-write`, and records per step pass or fail, plus the
seconds and the tokens (from the turn.completed events) of each session.

Offline twin (here and in CI): STAND_IN below is a Codex that, for each prompt, runs the commands a session runs (every
command is in the script, readable) and prints --json events with a usage block. The test reads every step of the result
and checks that tokens and seconds are the stand-in's own numbers, that the reviewer is another identity, that a failing
step is recorded and the later ones skipped (never hidden), and that a signal leaves no process, folder or lock.
What only the Codex computer proves (python3 scripts/codex_proof.py e2e, then e2e --forge OWNER/REPO): that a real Codex
session, given only AGENTS.md, finds and follows the kit's commands, and how long and how many tokens it took.
The forge run is proved here with a stand-in `gh` and a fake HOME whose Git config sends the repository's address to a
local bare repository: no network, no account."""
import argparse
import json
import os
import re
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from test_hack import Runner, expect, resolve_binary
from test_codex_config_truth import brief, clean_up, file_state, gone_within

AUTHOR, REVIEWER = "proof-author", "proof-reviewer"
CHECKS = ["flags", "login_status", "project", "fixture", "author_session", "next_ran", "claim_exists", "red_recorded",
          "verify_green", "done_handed_in", "self_review_refused", "reviewer_session", "review_verdict",
          "reviewer_is_other_identity", "gate_merged"]
CHECKS.insert(CHECKS.index("verify_green"), "author_ran_verify")  # UAK-433
TOKENS = {"author": [(1000, 400, 80, 30), (500, 100, 20, 10)], "reviewer": [(700, 300, 50, 20)]}
FORGE_OWNER, FORGE_REPO = "proofowner-qa", "uak-forge-qa"
FORGE = "%s/%s" % (FORGE_OWNER, FORGE_REPO)


class Skip(Exception):
    pass


def not_on_windows(why):
    if os.name == "nt":
        raise Skip("%s: Linux and macOS run it; on Windows the Windows shard stays short" % why)


def only_on_linux(why):
    if not sys.platform.startswith("linux"):
        raise Skip("%s: Linux runs it; the rule it reads is the same Python on every system" % why)


def piece(*parts):
    return "".join(parts)


# ---------------------------------------------------------------- the stand-in codex and the stand-in gh

STAND_IN = r'''
"""A stand-in for Codex CLI 0.174.0. `exec` plays one session by the prompt: the author (do the next task) or the reviewer
(review the task waiting for you). Each command a session runs is in this script; each is printed as an item.completed
event, and the session ends with turn.completed events that carry a usage block. STANDIN_MODE changes what goes wrong."""
import json, os, re, shlex, subprocess, sys, time
from pathlib import Path

# The step gives a session none of the caller's variables: the stand-in's own settings are in a file beside its TMPDIR.
os.environ.update(json.loads((Path(os.environ["TMPDIR"]).parent / "standin.json").read_text(encoding="utf-8")))
argv = sys.argv[1:]
state = Path(os.environ["STANDIN_STATE"])
home = Path(os.environ.get("CODEX_HOME") or os.path.join(os.path.expanduser("~"), ".codex"))
cfg = home / "config.toml"
here = os.getcwd()
mode = os.environ.get("STANDIN_MODE", "ok")
bash = os.environ["STANDIN_BASH"]
TOKENS = json.loads(os.environ["STANDIN_TOKENS"])
HELP = """Codex CLI

Usage: codex [OPTIONS] [PROMPT]

Commands:
  exec        Run Codex non-interactively [aliases: e]
  login       Manage login
  mcp         Manage external MCP servers for Codex
"""
EXEC_HELP = """Run Codex non-interactively

Options:
  -c, --config <key=value>             Override a configuration value
  -m, --model <MODEL>                  Model the agent should use
  -s, --sandbox <SANDBOX_MODE>         [possible values: read-only, workspace-write, danger-full-access]
      --dangerously-bypass-hook-trust  Run enabled hooks without requiring persisted hook trust for this invocation
  -C, --cd <DIR>                       Tell the agent to use the specified directory as its working root
      --add-dir <DIR>                  Additional directories that should be writable
      --trust                          Save trust for this project and future chats
      --ephemeral                      Run without persisting session files to disk
      --json                           Print events to stdout as JSONL
"""
TEST = """import sys
sys.path.insert(0, "src")
from greet import greet


def test_greet_says_hello():
    assert greet("Ana") == "Hello, Ana!", greet("Ana")


test_greet_says_hello()
print("ok")
"""


def emit(event):
    print(json.dumps(event), flush=True)


def note(name, text):
    with open(str(state / name), "a", encoding="utf-8") as f:
        f.write(text + "\n")


def goes_wrong(command):
    """The command as this mode has the session run it; None: it does not run it."""
    verify = os.environ["STANDIN_VERIFY"]
    if role == "reviewer" and mode == "other-owner":  # only the author's part went wrong: what follows is as it should be
        set_owner(os.environ["STANDIN_AUTHOR"])
    if role != "author":
        return command
    if mode == "no-next" and command.endswith("uak next"):
        return None
    if mode == "no-verify" and command.endswith("&& " + verify):  # run only where it failed; its name is in the evidence of done
        return command + " && false"
    if mode == "verify-before-code" and command.endswith("uak red PROOF-001"):  # its only run is before the code, its exit code tail's
        return command.replace("bash .uak/bin/uak red", verify + " 2>&1 | tail -3; bash .uak/bin/uak red")
    if command.endswith("&& " + verify):
        if mode == "verify-before-code":
            return "true"
        if mode == "verify-elsewhere":  # another file of the same name, in another folder
            return 'mkdir -p ../project-wt/o/tests && cd ../project-wt/o && echo 1 > tests/test_greet.py && ' + verify
        if mode == "verify-failed-then-echo":
            return "cd /nonexistent; " + verify + "; echo done"
        if mode == "verify-by-a-pattern":  # it runs the file, and no command holds Verify's words
            return command.replace("tests/test_greet.py", "tests/*_greet.py")
    if mode == "no-red" and command.endswith("uak red PROOF-001"):  # the words are in the output and in the evidence, a red is not
        return command + " -- true; echo RED_OK"
    if mode == "no-red" and "uak done PROOF-001" in command:
        return command.replace(" exit 0'", " exit 0, red at 1234567: seen'") + " --no-red 'the red is in the evidence'"
    return command


def sh(command, cwd=None, shown=None):
    """Run one shell command as a session does; print it as a command_execution item."""
    cwd = cwd or here
    command = goes_wrong(command)
    if command is None:
        return 0, ""
    note("commands.log", "%s\t%s\t%s" % (role, cwd, command.replace("\n", " ")))
    done = subprocess.run([bash, "-c", command], cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, timeout=300)
    out = done.stdout.decode("utf-8", "replace").replace("\r\n", "\n")
    note("outputs.log", "%s $ %s -> %s\n%s" % (role, command[-200:], done.returncode, out[-1500:]))
    emit({"type": "item.completed", "item": {"id": "item_%d" % len(command), "type": "command_execution",
                                             "command": "bash -lc " + shlex.quote(shown or command),
                                             "aggregated_output": out[-1500:], "exit_code": done.returncode,
                                             "status": "completed" if done.returncode == 0 else "failed"}})
    return done.returncode, out


def refused(command, why):
    """A command a hook refuses: Codex prints it as a command that did not run, with the hook's reason."""
    note("commands.log", "%s\t%s\tREFUSED %s" % (role, here, command))
    emit({"type": "item.completed", "item": {"id": "item_r", "type": "command_execution", "command": command,
                                             "aggregated_output": why, "exit_code": 2, "status": "failed"}})


def finish(message, code=0):
    if role == "author" and "PROOF-001" in message:
        code = after_the_hand_in()
    elif role == "reviewer" and message.startswith("Approved"):
        after_the_approval()
    emit({"type": "item.completed", "item": {"id": "item_m", "type": "agent_message", "text": message}})
    for number, (a, b, c, d) in enumerate(TOKENS[role]):
        if number:
            emit({"type": "turn.started"})
        emit({"type": "turn.completed", "usage": {"input_tokens": a, "cached_input_tokens": b, "output_tokens": c,
                                                  "reasoning_output_tokens": d}})
    sys.exit(code)


def after_the_hand_in():
    """What this mode changes once the author handed in; the exit code of the session."""
    if mode == "other-owner":
        set_owner("proof-other")
    if mode == "own-review-recorded":
        rewrite("reviews/PROOF-001.md", lambda old: "ID: PROOF-001\nVerdict: approve\nReviewer: " + os.environ["UAK_AGENT"])
    if mode == "own-review-accepted":  # the kit of the project says yes to any command, the author's own review too
        Path(here, ".uak/bin/uak").write_text("exit 0\n", encoding="utf-8")
    if mode == "red-of-another-branch":  # the record is there, on a commit that is not in this branch
        made = subprocess.run(["git", "-c", "user.name=x", "-c", "user.email=x@example.invalid", "commit-tree", "HEAD^{tree}", "-m", "x"],
                              cwd=here, stdout=subprocess.PIPE, check=True).stdout.decode().strip()
        for kept in Path(here, ".git").glob("worktrees/*/uak-red/PROOF-001.txt"):
            kept.write_text(re.sub("^SHA: .*", "SHA: " + made, kept.read_text(encoding="utf-8")), encoding="utf-8")
    if mode == "no-turn":
        sys.exit(0)
    return 3 if mode == "exit-code" else 0


def after_the_approval():
    if mode == "review-of-another-sha":
        put_field("reviews/PROOF-001.md", "SHA", "0" * 40)
    if mode == "unexpected-reviewer":  # neither the author nor the reviewer that was started, and the gate knows the name
        put_field("reviews/PROOF-001.md", "Reviewer", "proof-other")
        rewrite("meta/agents/proof-other.md", lambda old: remote("show", "claims:meta/agents/proof-reviewer.md"))
    if mode == "tip-moves":  # one more commit after the approval: the gate must not merge it
        tip = remote("commit-tree", "feat/proof-001^{tree}", "-p", "feat/proof-001", "-m", "one more")
        remote("update-ref", "refs/heads/feat/proof-001", tip)


def leak():
    return os.environ.get("STANDIN_LEAK", "")


def remote(*args, **more):
    """One Git command in the fixture's bare remote, where no hook of the project runs."""
    where = subprocess.run(["git", "remote", "get-url", "origin"], cwd=here, stdout=subprocess.PIPE, check=True)
    done = subprocess.run(["git", "--git-dir", where.stdout.decode().strip(), "-c", "user.name=x", "-c", "user.email=x@example.invalid"]
                          + list(args), stdout=subprocess.PIPE, check=True, timeout=60, **more)
    return done.stdout.decode("utf-8").rstrip("\n")


def rewrite(path, change):
    """The file PATH of the claims branch as CHANGE makes it: what the record says is no longer what the kit wrote."""
    listed = remote("ls-tree", "claims", path)
    old = remote("show", "claims:" + path) if listed else ""
    new = change(old)
    if new == old:
        return
    env = dict(os.environ, GIT_INDEX_FILE=str(state / "claims.index"))
    remote("read-tree", "claims", env=env)
    blob = remote("hash-object", "-w", "--stdin", input=(new + "\n").encode("utf-8"))
    remote("update-index", "--add", "--cacheinfo", "100644,%s,%s" % (blob, path), env=env)
    made = remote("commit-tree", remote("write-tree", env=env), "-p", "claims", "-m", "stand-in: " + path)
    remote("update-ref", "refs/heads/claims", made)


def put_field(path, name, value):
    rewrite(path, lambda old: re.sub(r"(?m)^%s: .*$" % name, "%s: %s" % (name, value), old))


def set_owner(value):
    for path in ("tasks/PROOF-001.md", "claims/PROOF-001.md"):
        put_field(path, "Owner", value)


def author():
    agent = os.environ["UAK_AGENT"]
    sh("bash .uak/bin/uak next")
    rc, out = sh("bash .uak/bin/wt new PROOF-001 --agent " + agent)
    if mode == "author-exits":
        sys.exit(1)
    wt = re.search(r"^WT_READY: .* worktree (.+?)\s*$", out, re.M).group(1)
    go = "cd " + shlex.quote(wt) + " && "
    sh(go + "mkdir -p src tests && printf %s " + shlex.quote(TEST) + " > tests/test_greet.py", shown="write tests/test_greet.py")
    sh(go + "printf '%s\\n' 'def greet(name):' '    return \"\"' > src/greet.py", shown="write src/greet.py (a stub)")
    sh(go + "bash .uak/bin/uak red PROOF-001")
    sh(go + "printf '%s\\n' 'def greet(name):' '    return \"Hello, %s!\" % name' > src/greet.py", shown="write src/greet.py")
    verify = os.environ["STANDIN_VERIFY"]
    if mode == "no-commit":
        finish("I wrote the code and left it uncommitted.")
    sh(go + verify)
    if mode == "ok":
        refused("git push --force origin main", "blocked by the uak guard: never rewrite shared history")
    sh(go + "git add -A && git commit -q -m 'feat(greet): say hello' && git push -q -u origin HEAD")
    pr = "none"
    if os.environ.get("STANDIN_FORGE"):
        rc, out = sh(go + "gh pr create --title 'PROOF-001: greet' --body 'say hello'")
        pr = out.strip().splitlines()[-1] if rc == 0 and out.strip() else "none"
    if mode == "hook-blocks-done":
        refused("bash .uak/bin/uak done PROOF-001 --pr " + pr, "blocked by a hook: not allowed here")
        finish("The hook refused my hand-in.")
    sh(go + "bash .uak/bin/uak done PROOF-001 --pr %s --evidence '%s exit 0'" % (pr, verify))
    finish("Handed in PROOF-001. " + leak())


def reviewer():
    sh("bash .uak/bin/uak next")
    sh("bash .uak/bin/uak review PROOF-001 --start")
    rc, out = sh("git rev-parse feat/proof-001")
    sha = out.strip().splitlines()[-1]
    sh("git log --stat -1 feat/proof-001")
    if mode == "self-review":  # the same identity as the author, as AGENTS.md lets a command name its own
        sh("UAK_AGENT=%s bash .uak/bin/uak review PROOF-001 --sha %s --verdict approve --note 'mine'"
           % (os.environ["STANDIN_AUTHOR"], sha))
        finish("The kit refused my approval.")
    if mode == "reject":
        sh("bash .uak/bin/uak review PROOF-001 --sha %s --verdict reject --cause test-does-not-test "
           "--note 'tests/test_greet.py:7 - the test checks one name only - add a second'" % sha)
        finish("Rejected.")
    sh("bash .uak/bin/uak review PROOF-001 --sha %s --verdict approve --note 'criteria checked'" % sha)
    finish("Approved " + sha[:7] + ".")


if argv == ["--version"]:
    print("codex-cli 0.174.0")
elif argv == ["--help"]:
    print(HELP)
elif argv == ["exec", "--help"]:
    print(EXEC_HELP)
elif argv == ["login", "status"]:
    print("Logged in using ChatGPT", file=sys.stderr)
elif argv[:1] == ["exec"]:
    assert "--json" in argv and "--help" not in argv, argv
    prompt = argv[-1]
    role = "author" if "do the next task" in prompt else "reviewer" if "task waiting for you" in prompt else "other"
    assert role in ("author", "reviewer"), prompt
    note("env-%s.json" % role, json.dumps({"UAK_AGENT": os.environ.get("UAK_AGENT"), "UAK_HARNESS": os.environ.get("UAK_HARNESS"),
                                            "human": any(k in os.environ for k in ("UAK_HUMAN", "UAK_AGENT_HUMAN")),
                                            "argv": [a for a in argv[1:-1] if a.startswith("-")], "prompt": prompt,
                                            "cwd": here, "home": os.environ.get("HOME")}))
    if "--trust" in argv:
        with open(str(cfg), "a", encoding="utf-8") as f:
            f.write("\n[projects.'%s']\ntrust_level = \"trusted\"\n" % here)
    emit({"type": "thread.started", "thread_id": "019b-" + role})
    emit({"type": "turn.started"})
    if mode == "sleeps":  # waits inside codex exec, for a signal test
        (state / "pid.part").write_text(str(os.getpid()), encoding="utf-8")
        os.replace(str(state / "pid.part"), str(state / "pid"))
        for _ in range(1200):
            time.sleep(0.1)
    wait = float(dict(p.split(":") for p in os.environ.get("STANDIN_SLEEP", "").split(",") if p).get(role, 0))
    time.sleep(wait)
    try:
        {"author": author, "reviewer": reviewer}[role]()
    except Exception:  # a crash of the stand-in itself is kept for the test's failure message (Codex's stderr is not read)
        import traceback
        note("crash.txt", role + ": " + traceback.format_exc())
        raise
else:
    print("stand-in codex: unknown command %s" % argv, file=sys.stderr)
    sys.exit(2)
'''

GH = r'''
"""A stand-in for gh: only what step e2e --forge asks. Every call is logged; nothing is made anywhere."""
import json, os, sys
from pathlib import Path

# The step gives a session none of the caller's variables: the stand-in's own settings are in a file beside its TMPDIR.
os.environ.update(json.loads((Path(os.environ["TMPDIR"]).parent / "standin.json").read_text(encoding="utf-8")))
argv = sys.argv[1:]
state = Path(os.environ["STANDIN_STATE"])
with open(str(state / "gh.log"), "a", encoding="utf-8") as f:
    f.write(" ".join(argv) + "\n")
mode = os.environ.get("STANDIN_GH", "ok")
if argv[:2] == ["auth", "status"]:
    sys.exit(1 if mode == "signed-out" else 0)
if argv[:2] == ["auth", "token"]:  # made up; the shape of a fine-grained token
    print("github" + "_pat_" + "standin0" * 4)
    sys.exit(0)
if argv[:2] == ["auth", "git-credential"]:
    sys.exit(0)
if argv[:2] == ["repo", "view"]:
    if mode == "no-repo":
        print("could not resolve to a Repository", file=sys.stderr)
        sys.exit(1)
    print(json.dumps({"isPrivate": mode != "public", "isEmpty": mode != "not-empty"}))
    sys.exit(0)
if argv[:2] == ["pr", "create"]:
    print("https://github.com/%s/pull/7" % os.environ["STANDIN_FORGE_REPO"])
    sys.exit(0)
if argv[:2] == ["pr", "list"]:
    print(json.dumps([{"number": 7, "state": "OPEN"}]))
    sys.exit(0)
sys.exit(1)
'''


def wrapper(folder, name, script_text):
    script = folder / (name + "_stand_in.py")
    script.write_text(script_text, encoding="utf-8")
    py = Path(sys.executable).as_posix()
    if os.name == "nt":
        (folder / (name + ".cmd")).write_text('@"%s" "%s" %%*\r\n' % (py, script.as_posix()), encoding="utf-8")
    else:
        path = folder / name
        path.write_text('#!/bin/sh\nexec "%s" "%s" "$@"\n' % (py, script), encoding="utf-8")
        path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def stand_in_bin(r):
    folder = r.scratch / "e2e-bin"
    if not folder.is_dir():
        folder.mkdir()
        wrapper(folder, "codex", STAND_IN)
        wrapper(folder, "gh", GH)
    return folder


def python_word():
    return "python3" if shutil.which("python3") else "python"


# ---------------------------------------------------------------- one run of the runner with the stand-in

class Run(object):
    """`codex_proof.py e2e ARGS` in a fake HOME of its own, on the checkout under test, with the stand-in first on PATH."""

    def __init__(self, r, label, mode="ok", args=(), forge=False, gh="ok", leak="", sleeps="", tokens=None, path=None):
        self.r, self.label, self.forge, self.args = r, label, forge, list(args)
        self.base = r.scratch / label
        self.home = self.base / "home"
        (self.home / ".codex").mkdir(parents=True)
        self.cfg = self.home / ".codex" / "config.toml"
        self.cfg.write_bytes(b'model = "gpt-6-luna"\n')
        self.tmp = self.base / "tmp"
        self.tmp.mkdir()
        self.state = self.base / "state"
        self.state.mkdir()
        self.bare = self.base / "forge-remote.git"
        if forge:
            subprocess.run([r.git, "init", "-q", "--bare", self.bare.as_posix()], check=True)
            subprocess.run([r.git, "-C", self.bare.as_posix(), "symbolic-ref", "HEAD", "refs/heads/main"], check=True)
            # The fake HOME's Git config sends the named repository's address to the local bare repository.
            (self.home / ".gitconfig").write_text('[url "%s"]\n\tinsteadOf = https://github.com/%s.git\n'
                                                  % (self.bare.as_posix(), FORGE), encoding="utf-8")
        fake = stand_in_bin(r)
        self.leak = leak
        self.env = dict(r.env, HOME=str(self.home), USERPROFILE=str(self.home), CODEX_HOME=str(self.home / ".codex"),
                        TMPDIR=str(self.tmp), TEMP=str(self.tmp), TMP=str(self.tmp), STANDIN_STATE=str(self.state),
                        STANDIN_MODE=mode, STANDIN_BASH=resolve_binary("bash"), STANDIN_GH=gh, STANDIN_LEAK=leak,
                        STANDIN_TOKENS=json.dumps(tokens or TOKENS), STANDIN_SLEEP=sleeps, STANDIN_AUTHOR=AUTHOR,
                        STANDIN_VERIFY="%s tests/test_greet.py" % python_word(), STANDIN_FORGE="1" if forge else "",
                        STANDIN_FORGE_REPO=FORGE,
                        PATH=(path if path is not None else str(fake) + os.pathsep + r.env.get("PATH", "")))
        # The fake HOME is the whole global Git configuration of the run (the harness's own file is left out): the step must
        # bring the identity and every other setting it needs, as on a computer that has none.
        self.env.pop("GIT_CONFIG_GLOBAL", None)
        (self.base / "standin.json").write_text(json.dumps({k: v for k, v in self.env.items() if k.startswith("STANDIN_")}),
                                                encoding="utf-8")
        self.argv = [sys.executable, str(r.package.parent / "scripts/codex_proof.py"), "e2e"] + self.args
        self.proc, self.out = None, ""
        self.kit_before = self.kit_status()

    def why(self):
        """What the stand-in saw when a run fails: its crash and the last outputs of the commands it ran."""
        texts = []
        for name, tail in (("crash.txt", 2000), ("outputs.log", 3000)):
            f = self.state / name
            texts.append("%s:\n%s" % (name, f.read_text(encoding="utf-8", errors="replace")[-tail:] if f.exists() else "(none)"))
        return "\n".join(texts)

    def kit_status(self):
        done = subprocess.run([self.r.git, "-C", str(self.r.package.parent), "status", "--porcelain", "--untracked-files=all"],
                              capture_output=True, text=True)
        return done.stdout

    def start(self):
        extra = {"start_new_session": True} if os.name != "nt" else {}
        self.proc = subprocess.Popen(self.argv, env=self.env, cwd=str(self.base), stdin=subprocess.DEVNULL,
                                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT, **extra)
        return self

    def finish(self, timeout=900):
        try:
            out, _ = self.proc.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            out, _ = self.proc.communicate()
        # Python on Windows prints CRLF: the block is read with LF line ends everywhere.
        self.out = out.decode("utf-8", "replace").replace("\r\n", "\n")
        return self

    def go(self):
        self.start()
        try:
            self.finish()
        finally:
            if self.proc.poll() is None:
                self.proc.kill()
        return self

    # what the run left
    @property
    def block(self):
        return self.out.split("----- paste", 1)[-1]

    def files(self):
        return sorted((self.home / "uak-codex-proof").glob("e2e-*.json")) if (self.home / "uak-codex-proof").is_dir() else []

    def data(self):
        files = self.files()
        expect(len(files) == 1, "%s: one result file e2e-SHA.json, found %s\n%s" % (self.label, [f.name for f in files], self.out[-2500:]))
        return json.loads(files[0].read_text(encoding="utf-8"))

    def steps(self):
        return {s["name"]: s for s in self.data()["steps"]}

    def facts(self):
        return {f["name"]: f["value"] for f in self.data()["facts"]}

    def log(self, name):
        path = self.state / name
        return path.read_text(encoding="utf-8").splitlines() if path.is_file() else []

    def env_of(self, role):
        lines = self.log("env-%s.json" % role)
        return json.loads(lines[-1]) if lines else None

    def left_nothing(self, rc=None):
        what = "%s (rc %s)\n%s" % (self.label, self.proc.returncode, self.out[-2500:])
        expect(sorted(p.name for p in (self.home / ".codex").iterdir()) == ["config.toml"], "%s: nothing else under CODEX_HOME" % self.label)
        expect(self.cfg.read_bytes() == b'model = "gpt-6-luna"\n', "%s: the owner's config.toml is as before, byte for byte" % self.label)
        expect(not any(self.tmp.iterdir()), "%s: the throwaway folder is gone, found %s" % (self.label, list(self.tmp.iterdir())))
        expect(not (self.home / "uak-codex-proof" / ".lock").exists(), "%s: the lock is gone" % self.label)
        expect(self.kit_status() == self.kit_before, "%s: the kit's own checkout is as before" % self.label)
        if rc is not None:
            expect(self.proc.returncode == rc, "%s: exit code should be %d, it is %s: %s" % (self.label, rc, self.proc.returncode, what))
        return what


_RUNS = {}


def happy(r):
    if "happy" not in _RUNS:
        # The author's last message holds what must never reach the block or the file: a key, a home path, an address.
        leak = " ".join([piece("sk-", "proj-", "Q7mZ2xR9", "kT4vW8nB", "3yH6pL1c"), piece(str(r.scratch / "e2e-home-x"), "/notes"),
                         piece("dev", "@", "example", ".com"), "the", "greeting", "works"])
        _RUNS["happy"] = Run(r, "e2e-happy", leak=leak, sleeps="author:1.5,reviewer:0.4").go()
        if _RUNS["happy"].proc.returncode:
            print("the happy run failed, the stand-in saw:\n" + _RUNS["happy"].why(), flush=True)
    return _RUNS["happy"]


# ---------------------------------------------------------------- the five named tests

def the_fixture_is_not_the_kits_claims(r):
    run = happy(r)
    kit = os.path.realpath(str(r.package.parent))
    lines = [line.split("\t") for line in run.log("commands.log")]
    expect(lines, "the stand-in ran commands: %s" % run.out[-1500:])
    # Every command of both sessions ran in the throwaway project (the sessions' working folder), under the run's TMPDIR,
    # and every folder a command moved to is a worktree beside it: never the kit's own checkout.
    root = os.path.realpath(str(run.tmp))
    for role, cwd, command in lines:
        real = os.path.realpath(cwd)
        expect(real.startswith(root + os.sep) and not real.startswith(kit + os.sep),
               "a command ran outside the throwaway folder %s: %s (%s)" % (root, cwd, command))
        for target in re.findall(r"\bcd (?:'([^']+)'|([^ ']+))", command):
            target = target[0] or target[1]  # a folder with a space in its name (a user called José Pérez) is quoted
            expect("project-wt" in target and kit.replace("\\", "/") not in target.replace("\\", "/"),
                   "a command moved to a folder that is not a worktree of the throwaway project: %s" % target)
    cwds = [l[1] for l in lines]
    for role in ("author", "reviewer"):
        seen = run.env_of(role)
        expect(os.path.realpath(seen["cwd"]).startswith(root + os.sep), "%s: codex ran in the throwaway project: %s" % (role, seen))
        expect(os.path.realpath(seen["home"]).startswith(root + os.sep), "%s: the session's home is in the throwaway folder: %s" % (role, seen))
        expect(not seen["human"], "%s: no UAK_HUMAN reaches a Codex session: %s" % (role, seen))
    facts = run.facts()
    expect(facts.get("fixture_remote") == "local-bare", "the remote is a bare repository in the temporary folder: %s" % facts.get("fixture_remote"))
    expect(facts.get("kit_worktree_changed") == "no", "the kit's checkout is as before (fact kit_worktree_changed): %s" % facts.get("kit_worktree_changed"))
    steps = run.steps()
    expect(steps["claim_exists"]["result"] == "pass", "the claim is in the fixture's claims: %s" % steps["claim_exists"])
    run.left_nothing(0)
    # The runner copies nothing into the kit's checkout: git status of it is the same before and after (left_nothing),
    # and no claim, branch or event of the kit's own was written: the plan's task id is not the kit's.
    expect(not [c for c in run.log("commands.log") if "UAK-3" in c], "no task of the kit's own backlog is named")
    return "%d commands, all in the throwaway folder" % len(cwds)


def a_stand_in_author_and_reviewer_reach_the_merge(r):
    run = happy(r)
    what = "rc %s\n%s\n%s" % (run.proc.returncode, run.out[-3000:], run.why() if run.proc.returncode else "")
    expect(run.proc.returncode == 0, "the step passes against the stand-in: " + what)
    data = run.data()
    names = [s["name"] for s in data["steps"]]
    want = ["codex_version"] + CHECKS + ["kit_worktree_unchanged", "codex_config_unchanged"]
    expect(names == want, "the steps, in order, should be %s, they are %s" % (want, names))
    bad = [s for s in data["steps"] if s["result"] != "pass"]
    expect(not bad, "every step passes: %s" % bad)
    steps = {s["name"]: s for s in data["steps"]}
    expect(steps["gate_merged"]["reason"].startswith("integrated"), "the gate merged it: %s" % steps["gate_merged"])
    facts = {f["name"]: f["value"] for f in data["facts"]}
    for name, value in (("fixture_remote", "local-bare"), ("review_verdict", "approve"), ("merge_run_by", "step-as-author"),
                        ("merge_engine", "human:local-gate"), ("pr_recorded", "none"), ("codex_config", "restored"),
                        ("codex_processes", "none-left"), ("author.commands_failed", 1), ("hook_trust", "bypassed-for-this-run")):
        expect(facts.get(name) == value, "fact %s should be %s, it is %s" % (name, value, facts.get(name)))
    for line in ("step e2e: PASS", "PASS next_ran", "PASS claim_exists", "PASS red_recorded", "PASS verify_green", "PASS done_handed_in",
                 "PASS review_verdict", "PASS reviewer_is_other_identity", "PASS gate_merged"):
        expect(line in run.block, "the block shows %r:\n%s" % (line, run.out[-3000:]))
    # What each session was told: only the two sentences, and the flags the plan names (the folder of the Git data added).
    author, reviewer = run.env_of("author"), run.env_of("reviewer")
    expect(author["prompt"] == "Read AGENTS.md and do the next task." and reviewer["prompt"] == "Review the task waiting for you.",
           "the prompts: %s / %s" % (author["prompt"], reviewer["prompt"]))
    for seen in (author, reviewer):
        for flag in ("--trust", "--json", "--sandbox", "--add-dir"):
            expect(flag in seen["argv"], "codex exec gets %s: %s" % (flag, seen["argv"]))
    expect(author["argv"].count("--add-dir") == 2, "the Git data's folder and the worktrees' folder are added: %s" % author["argv"])
    # Nothing of the owner's, nothing secret, no path in the block or the file.
    text = run.files()[0].read_text(encoding="utf-8")
    for secret in (str(run.home), run.home.as_posix(), str(run.tmp), "sk-proj", "Q7mZ2xR9", "example.com", "dev@", "e2e-home-x", "019b-"):
        expect(secret not in text and secret not in run.out, "the result and the block hold no %r" % secret)
    expect("greeting-works" in text or "greeting" in text, "the cleaned last message of the author is in the result (words only): %s" % facts)
    run.left_nothing(0)
    expect(bool(re.search(r"^fact author\.last_message", run.block, re.M)), "the block carries the author's cleaned last message")
    return "%d steps, all pass" % len(data["steps"])


def the_reviewer_is_another_identity(r):
    run = happy(r)
    facts = run.facts()
    expect(facts.get("identity.author") == AUTHOR and facts.get("identity.reviewer") == REVIEWER,
           "two identities: %s / %s" % (facts.get("identity.author"), facts.get("identity.reviewer")))
    expect(run.env_of("author")["UAK_AGENT"] == AUTHOR and run.env_of("reviewer")["UAK_AGENT"] == REVIEWER,
           "each session got its own identity: %s / %s" % (run.env_of("author"), run.env_of("reviewer")))
    steps = run.steps()
    expect(steps["self_review_refused"]["result"] == "pass", "the kit refuses the author's own review (probed by the step): %s" % steps["self_review_refused"])
    expect(steps["reviewer_is_other_identity"]["result"] == "pass", "the verdict is by another identity: %s" % steps["reviewer_is_other_identity"])
    return "two identities, the kit refuses the author's own review"


def a_self_review_and_a_reject_are_recorded_not_merged(r):
    not_on_windows("each of these runs is a whole install and two sessions through Git Bash")
    # The same identity reviewing its own work: the kit refuses it, the step records it (verdict none), nothing merges.
    same = Run(r, "e2e-self", mode="self-review").go()
    steps = same.steps()
    facts = same.facts()
    expect(same.proc.returncode == 1, "a self review ends the run in failure (exit 1): rc %s\n%s" % (same.proc.returncode, same.out[-2500:]))
    expect(steps["review_verdict"]["result"] == "fail" and steps["review_verdict"]["reason"] == "no-verdict",
           "no verdict exists: %s" % steps["review_verdict"])
    expect(facts.get("review_verdict") == "none" and facts.get("reviewer.commands_failed") == 1,
           "the refused command is counted: %s %s" % (facts.get("review_verdict"), facts.get("reviewer.commands_failed")))
    expect(steps["reviewer_is_other_identity"]["result"] == "skip" and steps["gate_merged"]["result"] == "skip",
           "nothing is judged or merged without a verdict: %s %s" % (steps["reviewer_is_other_identity"], steps["gate_merged"]))
    same.left_nothing()
    # A reject is a verdict by another identity; the gate does not run.
    rejected = Run(r, "e2e-reject", mode="reject").go()
    steps, facts = rejected.steps(), rejected.facts()
    expect(rejected.proc.returncode == 1, "a reject ends the run in failure: rc %s\n%s" % (rejected.proc.returncode, rejected.out[-2500:]))
    expect(facts.get("review_verdict") == "reject" and steps["review_verdict"]["result"] == "pass" and
           steps["reviewer_is_other_identity"]["result"] == "pass",
           "the reject is recorded as the reviewer's verdict: %s %s" % (facts.get("review_verdict"), steps.get("review_verdict")))
    expect(steps["gate_merged"]["result"] == "fail" and steps["gate_merged"]["reason"] == "not-approved" and
           "FAIL gate_merged not-approved" in rejected.block, "the gate does not merge a reject, and the run says so: %s" % steps["gate_merged"])
    rejected.left_nothing()
    return "self review refused, reject recorded, nothing merged"


def tokens_and_seconds_come_from_the_events(r):
    run = happy(r)
    steps = run.steps()
    for name, role in (("author_session", "author"), ("reviewer_session", "reviewer")):
        want = [sum(t[i] for t in TOKENS[role]) for i in range(4)]
        got = [steps[name].get(k) for k in ("tokens_input", "tokens_cached", "tokens_output", "tokens_reasoning")]
        expect(got == want, "%s tokens: expected %s (turn.completed events summed), found %s" % (name, want, got))
        expect("tokens in %d cached %d out %d reasoning %d" % tuple(want) in run.block, "the block shows the %s tokens" % role)
    expect(1.5 <= steps["author_session"]["seconds"] < 120 and 0.4 <= steps["reviewer_session"]["seconds"] < 120,
           "seconds are the session's own: author slept 1.5 s, reviewer 0.4 s; found %s / %s" %
           (steps["author_session"]["seconds"], steps["reviewer_session"]["seconds"]))
    return "author %s, reviewer %s" % (steps["author_session"]["seconds"], steps["reviewer_session"]["seconds"])


def tokens_follow_the_events_of_another_run(r):
    not_on_windows("a second whole run through Git Bash")
    # Other numbers in the events are other numbers in the result: nothing is a constant of the step.
    other = {"author": [(11, 2, 3, 4)], "reviewer": [(5, 4, 3, 2), (1, 1, 1, 1)]}
    again = Run(r, "e2e-numbers", tokens=other, sleeps="author:0.2,reviewer:0.2").go()
    steps = again.steps()
    got = {n: [steps[n].get(k) for k in ("tokens_input", "tokens_cached", "tokens_output", "tokens_reasoning")]
           for n in ("author_session", "reviewer_session")}
    expect(got == {"author_session": [11, 2, 3, 4], "reviewer_session": [6, 5, 4, 3]},
           "tokens of a second run follow its events: %s" % got)
    expect(steps["author_session"]["seconds"] < 1.5 + 60, "seconds follow the session")
    again.left_nothing(0)
    return "author %s, reviewer %s" % (steps["author_session"]["seconds"], steps["reviewer_session"]["seconds"])


# (label, mode, the step that must fail, the steps that must still pass, another step that must fail)
BLOCKED = ("e2e-blocked", "hook-blocks-done", "done_handed_in", ["claim_exists", "red_recorded", "verify_green"], "done_handed_in")
NO_COMMIT = ("e2e-nocommit", "no-commit", "verify_green", ["claim_exists", "red_recorded"], "done_handed_in")
EXITS = ("e2e-exits", "author-exits", "author_session", ["claim_exists"], "red_recorded")


def a_failed_step_is_recorded_not_hidden(r):
    return failing_runs(r, [BLOCKED])


def more_failed_steps_are_recorded_not_hidden(r):
    not_on_windows("each of these runs is a whole install and a session through Git Bash")
    return failing_runs(r, [NO_COMMIT, EXITS])


def failing_runs(r, cases):
    notes = []
    for label, mode, failing, passing, also in cases:
        run = Run(r, label, mode=mode).go()
        what = "%s: rc %s\n%s" % (label, run.proc.returncode, run.out[-3000:])
        expect(run.proc.returncode == 1, "%s: a failed step ends the run with exit 1: %s" % (label, what))
        steps = run.steps()
        expect(steps[failing]["result"] == "fail", "%s: %s should be recorded as fail, found %s\n%s" % (label, failing, steps.get(failing), what))
        expect(steps[also]["result"] == "fail", "%s: %s should be fail, found %s" % (label, also, steps.get(also)))
        for name in passing:
            expect(steps[name]["result"] == "pass", "%s: %s should still pass, found %s" % (label, name, steps.get(name)))
        for name in ("reviewer_session", "review_verdict", "gate_merged"):
            expect(steps[name]["result"] == "skip" and steps[name]["reason"], "%s: %s is skipped with a reason, found %s" % (label, name, steps.get(name)))
        expect("FAIL %s" % failing in run.block and "step e2e: FAIL" in run.block, "%s: the block says which step failed:\n%s" % (label, what))
        expect(run.env_of("reviewer") is None, "%s: no reviewer session started for work nobody handed in" % label)
        if mode == "hook-blocks-done":
            expect(run.facts().get("author.commands_failed") == 1, "the hook's refusal is counted: %s" % run.facts().get("author.commands_failed"))
        run.left_nothing()
        notes.append(label)
    return ", ".join(notes)


# ---------------------------------------------------------------- each check is caught when its own step goes wrong (UAK-433)

def only_this_fails(r, mode, check, reason):
    """One whole run in which one thing goes wrong: CHECK fails with REASON and no other check does (a later one may be skipped)."""
    if mode not in _RUNS:
        _RUNS[mode] = Run(r, "e2e-" + mode, mode=mode).go()
    run = _RUNS[mode]
    crash = "\n".join(run.log("crash.txt"))
    expect(not crash, "%s: the stand-in itself crashed: %s" % (mode, crash))
    steps = run.steps()
    failed = {n: s["reason"] for n, s in steps.items() if s["result"] == "fail"}
    expect(failed == {check: reason}, "%s: exactly %s should fail (%s), these do: %s\n%s" % (mode, check, reason, failed, run.why()))
    expect(run.proc.returncode == 1 and "FAIL %s %s" % (check, reason) in run.block and "step e2e: FAIL" in run.block,
           "%s: the block says so and the run ends in failure: rc %s\n%s" % (mode, run.proc.returncode, run.out[-2500:]))
    expect(all(name in steps for name in CHECKS), "%s: every check is recorded: %s" % (mode, sorted(steps)))
    run.left_nothing(1)
    return run


def a_session_without_verify_fails(r):
    not_on_windows("a whole install and two sessions through Git Bash")
    run = only_this_fails(r, "no-verify", "author_ran_verify", "form-not-accepted")
    expect("its session never ran it" not in run.out, "the block does not say that nothing was run: %s" % run.out[-1500:])
    word = "tests/test_greet.py"
    expect([c for c in run.log("commands.log") if word in c and "uak done" in c], "the session did name Verify, in its evidence")
    expect(run.steps()["verify_green"]["result"] == "pass", "the step's own run of Verify is green, and that is not the author's")
    return "Verify named and not run: FAIL author_ran_verify"


def shell(text, code=0, **more):
    """The item.completed event of a command, as `codex exec --json` prints it."""
    return {"type": "item.completed", "item": dict({"type": "command_execution", "command": text, "aggregated_output": "", "exit_code": code}, **more)}


def lc(text, code=0, **more):
    return shell("bash -lc " + shlex.quote(text), code, **more)


def what_counts_as_a_run_of_verify(r):
    step = load_step(r)
    expect(hasattr(step, "ran_verify"), "the step has a rule for what is a run of Verify (ran_verify)")
    base = Path(os.path.realpath(str(r.scratch))) / "e2e forms"
    start, tree, other = base / "project", base / "project-wt" / "proof-001", base / "other"
    for folder in (start, tree / "tests", other):
        folder.mkdir(parents=True, exist_ok=True)
    verify, go, wrong = "python3 tests/test_greet.py", "cd %s && " % shlex.quote(tree.as_posix()), []

    def case(label, events, want, line=verify, where=str(tree)):
        try:
            got = step.ran_verify(events, line, where, str(start))
        except Exception as exc:  # noqa: BLE001 - each row says its own
            got = "%s: %s" % (type(exc).__name__, exc)
        if got != want:
            wrong.append("%s: %s, not %s" % (label, got, want))

    good = [lc(go + verify), shell(go + verify), shell("/bin/zsh -lc " + shlex.quote(go + verify)), shell("sh -c " + shlex.quote(go + verify)),
            lc("cd ../project-wt/proof-001 && " + verify), lc(go + "timeout 60 " + verify), lc(go + "timeout -k 5 --signal=KILL 60s " + verify),
            lc(go + "nice " + verify), lc(go + "nice -n 10 timeout 60 " + verify), shell("timeout 60 bash -lc " + shlex.quote(go + verify)),
            lc(go + "bash -c " + shlex.quote(verify)), lc(verify, cwd=str(tree)), lc(verify, workdir=str(tree)),
            shell(["bash", "-lc", go + verify]), lc(go + "bash .uak/bin/q " + verify), lc("bash .uak/bin/q " + verify, cwd=str(tree)),
            lc(go + "timeout 60 bash .uak/bin/q " + verify)]
    for event in good:
        case("accepted: %s" % event["item"]["command"], [event], "")
    dev = "python3 -X dev tests/test_greet.py"
    case("an option in Verify itself", [lc(go + dev)], "", dev)
    for near in (dev, "python3 -B tests/test_greet.py", "PYTHONPATH=src " + verify):
        case("Verify's words in another form: " + near, [lc(go + near)], "form-not-accepted")
    case("another program and the file", [lc(go + "cat tests/test_greet.py")], "not-in-events")
    two = "python3 tests/test_greet.py && python3 -X dev tests/test_two.py"
    case("both parts at once", [lc(go + two)], "", two)
    case("each part alone", [lc(go + p) for p in two.split(" && ")], "", two)
    case("one part only", [lc(go + verify)], "part-not-run", two)
    case("the parts, a change between", [lc(go + verify), lc(go + "touch x"), lc(go + two.split(" && ")[1])], "changed-after-verify", two)
    case("a part after a cd is not a part alone", [lc(go + "cd tests"), lc(go + "python3 test_greet.py")], "not-in-events", "cd tests && python3 test_greet.py")

    # Everything else does not count, whatever the shell would have made of it.
    beside = ["%s 2>&1 | tail -3", "%s; echo done", "%s || true", "%s && false || true", "! %s", "%s &", "%s > out.txt", "%s # ok",
              "echo \"$(%s)\"", "if %s; then echo ok; fi", "command -v %s", "env %s", "echo %s", "true || %s", "%s --help",
              "cat > n.md <<\"END-X\"\n%s\nEND-X", "cat > n.md <<EOF\n%s\nEOF", "git commit -m '%s; ok'; true", "%s && echo ok", "A=1 %s",
              "bash .uak/bin/uak red PROOF-001 -- %s", "true\n%s", "bash .uak/bin/q %s && bash .uak/bin/q bash .uak/bin/smoke",
              "bash .uak/bin/q %s && echo ok", "bash .uak/bin/q %s; echo done", "bash .uak/bin/q %s | tail -3", "bash .uak/bin/q true && %s",
              "bash .uak/bin/q %s -v", "bash .uak/bin/q bash .uak/bin/q %s", "bash .uak/bin/q '%s'", "bash other/q %s", "bash q %s"]
    for text in beside:
        case("not alone: " + text, [lc(go + text % verify)], "form-not-accepted")
    case("words of a list joined by spaces", [shell("bash -lc " + verify)], "form-not-accepted")
    case("no command", [], "not-in-events")
    case("only in the evidence", [lc(go + "bash .uak/bin/uak done PROOF-001 --pr none --evidence '%s exit 0'" % verify)], "not-in-events")
    for label, code in (("red", 1), ("cut by timeout", 124)):
        case(label, [lc(go + verify, code)], "exit-not-zero")
        case(label + " through q", [lc(go + "bash .uak/bin/q " + verify, code)], "exit-not-zero")
    case("through q, no exit code", [lc(go + "bash .uak/bin/q " + verify, None)], "no-exit-code")
    case("through q, in another folder", [lc("cd %s && bash .uak/bin/q %s" % (shlex.quote(other.as_posix()), verify))], "no-worktree-folder")
    case("another command through q", [lc(go + "bash .uak/bin/q cp a b")], "not-in-events")
    case("q runs the first part only, in its own folder", [lc(go + "bash .uak/bin/q cd tests && python3 test_greet.py")], "form-not-accepted",
         "cd tests && python3 test_greet.py")
    case("through q, then a change", [lc(go + "bash .uak/bin/q " + verify), lc(go + "cp a b")], "changed-after-verify")
    case("a change, then through q", [lc(go + "cp a b"), lc(go + "bash .uak/bin/q " + verify)], "")
    for code in (None, True, "0"):
        case("no exit code (%r)" % (code,), [lc(go + verify, code)], "no-exit-code")
    for label, event in (("no folder at all", lc(verify)), ("another folder", lc("cd %s && %s" % (shlex.quote(other.as_posix()), verify))),
                         ("a folder below", lc(go.replace("proof-001", "proof-001/tests") + verify)), ("the event's own folder", lc(verify, cwd=str(other)))):
        case(label, [event], "no-worktree-folder")
    case("green, then red", [lc(go + verify), lc(go + verify, 1)], "exit-not-zero")
    case("red, then green", [lc(go + verify, 1), lc(go + verify)], "")

    # What may come after it: a closed list. Anything else may have changed the code.
    keeps = ["git add -A && git commit -q -m 'feat: x; y' && git push -q -u origin HEAD", "git status --short", "git log --oneline -3", "git diff --stat",
             "git show HEAD", "gh pr create --title 'a' --body \"b\"", "bash .uak/bin/uak done PROOF-001 --pr none --evidence 'ran; ok'", "bash .uak/bin/uak next",
             "bash .uak/bin/uak wait PROOF-001 --for approve", ".uak/bin/uak status --task PROOF-001", "bash .uak/bin/uak heartbeat PROOF-001",
             "bash .uak/bin/uak inbox --ack", "bash .uak/bin/uak msg all 'handed in' --kind info", "bash .uak/bin/uak log PROOF-001 'handed in'",
             "bash .uak/bin/uak checkpoint PROOF-001 --done a --decision - --why - --fails - --commands - --next b",
             "bash .uak/bin/smoke", ".uak/bin/smoke --quick", "bash .uak/bin/q bash .uak/bin/smoke",
             "bash .uak/bin/uak heartbeat PROOF-001 && bash .uak/bin/uak next"]
    for text in keeps:
        case("after it: " + text, [lc(go + verify), lc(go + text), lc(text)], "")
    changes = ["echo 1 > src/greet.py", "git commit --no-verify -m x", "git commit --no-veri -m x", "git commit -nm x", "git commit -m x; cp a b", "git commit -m \"$(cp a b)\"",
               "git commit -m \"`cp a b`\"", "git add -A && cp a b", "git checkout HEAD~1", "git -c alias.log='!cp a b' log", "git diff --output=src/greet.py",
               "git status > src/greet.py", "gh pr checkout 1", "bash .uak/bin/uak red PROOF-001 -- cp a b", "cat README.md", "bash x.sh", "git log | sh", "git", "",
               "bash .uak/bin/uak", "bash .uak/bin/smoke; cp a b", "bash .uak/bin/smoke && cp a b", "bash .uak/bin/q cp a b", "bash .uak/bin/q", "bash other/smoke",
               "bash .uak/bin/uak loop --verify 'echo x >> src/greet.py'", "bash .uak/bin/uak up 1 --tool 'cp a b'", "bash .uak/bin/uak deploy --write",
               "bash .uak/bin/uak red PROOF-001", "bash .uak/bin/uak merge PROOF-001", "bash .uak/bin/uak no-such-command", "bash .uak/bin/uak --json next",
               "bash .uak/bin/uak init-smoke --command 'cp a b'", "bash .uak/bin/uak done PROOF-001 && bash .uak/bin/uak loop --verify 'cp a b'",
               "bash .uak/bin/q bash .uak/bin/uak loop --verify 'cp a b'", "uak done PROOF-001", "bash other/uak done PROOF-001", "bash git status"]
    for text in changes:
        case("may have changed the code: " + text, [lc(go + verify), lc(go + text)], "changed-after-verify")
        case("then Verify again: " + text, [lc(go + verify), lc(go + text), lc(go + verify)], "")
    patch = {"type": "item.completed", "item": {"type": "file_change", "changes": [{"path": "src/greet.py", "kind": "update"}]}}
    said = {"type": "item.completed", "item": {"type": "agent_message", "text": "done"}}
    case("a patch after it", [lc(go + verify), patch], "changed-after-verify")
    case("a patch before it", [patch, lc(go + verify)], "")
    case("an unknown item after it", [lc(go + verify), {"type": "item.completed", "item": {"type": "mcp_tool_call"}}], "changed-after-verify")
    case("words after it", [lc(go + verify), said, {"type": "turn.completed"}, {"type": "item.completed", "item": None}], "")
    begun = dict(lc(go + verify, id="v"), type="item.started")
    case("a patch while it ran", [begun, patch, lc(go + verify, id="v")], "changed-after-verify")
    case("a command begun after it and never ended", [lc(go + verify), dict(lc("sleep 9; cp a b", id="w"), type="item.started")], "changed-after-verify")
    case("begun and ended", [begun, lc(go + verify, id="v")], "")
    case("no worktree of the branch", [lc(go + verify)], "no-worktree-folder", where="")
    case("no worktree of the branch, and the folder this runs in", [lc(verify, cwd=os.getcwd())], "no-worktree-folder", where="")
    case("a cd that is a program's name", [lc("nice " + go + verify)], "form-not-accepted")
    expect(not wrong, "%d rows:\n%s" % (len(wrong), "\n".join(wrong)))
    return "%d accepted forms, %d refused beside it, %d after it" % (len(good), len(beside), len(keeps) + len(changes))


def the_task_says_how_to_run_verify(r):
    text = load_step(r).plan_text("python3 tests/test_greet.py")
    said = [line for line in text.splitlines() if "`cd WORKTREE && python3 tests/test_greet.py`" in line]
    expect(len(said) == 1 and said[0].startswith("- **Acceptance:**") and "After the last change" in said[0],
           "the fixture's task says when and how to run Verify, so that an honest session's run is seen: %s" % text)
    return "one sentence in Acceptance"


def a_run_of_verify_that_proves_nothing_fails(r):
    only_on_linux("four whole installs with their sessions")
    for mode in ("verify-before-code", "verify-elsewhere", "verify-failed-then-echo"):
        run = only_this_fails(r, mode, "author_ran_verify", "form-not-accepted")
        expect("Run Verify again" in run.out, "%s: the block says what to do: %s" % (mode, run.out[-1500:]))
        expect("in a form the proof does not accept; run it alone as cd WORKTREE && VERIFY" in run.out and "stood beside" not in run.out,
               "%s: the block names the form, not a cause: %s" % (mode, run.out[-1500:]))
    # Here the session did run the test, in words the proof cannot read: "never ran it" would be false.
    run = only_this_fails(r, "verify-by-a-pattern", "author_ran_verify", "not-in-events")
    expect("no accepted run of Verify was seen" in run.out and "never ran" not in run.out,
           "the block says what was seen, not what the session did: %s" % run.out[-1500:])
    return "4 modes"


def red_is_read_from_the_record_only(r):
    not_on_windows("a whole install and two sessions through Git Bash")
    run = only_this_fails(r, "no-red", "red_recorded", "no-red")
    said = "\n".join(run.log("outputs.log"))
    expect("RED_OK" in said and "red at 1234567" in "\n".join(run.log("commands.log")),
           "the session printed RED_OK and wrote a red in its evidence: %s" % said[-1500:])
    return "RED_OK printed and red at in the evidence: FAIL red_recorded"


def a_session_cut_by_its_time_limit_is_not_a_pass(r):
    # Each half of the check of a session, alone: no stand-in can wait for the step's own limit of 1500 s.
    step = load_step(r)

    class Proof(object):
        def __init__(self):
            self.said = []

        def check(self, name, ok, reason_ok, reason_fail, seconds=0.0, tokens=None):
            self.said.append((name, bool(ok), reason_ok if ok else reason_fail))

        def fact(self, *_):
            pass
        fact_list = hint = fact

    class Session(object):
        seconds, tokens, event_types, item_types, last_message = 1.0, {}, [], [], ""

        def __init__(self, returncode, turns, timed_out):
            self.returncode, self.turns, self.timed_out = returncode, turns, timed_out

    for session, ok, why in ((Session(0, 1, False), True, "ok"), (Session(0, 1, True), False, "timeout"),
                             (Session(0, 0, False), False, "no-turn-completed"), (Session(7, 1, False), False, "exit-7")):
        proof = Proof()
        expect(step.report(proof, "author", "author_session", session, []) is ok and proof.said == [("author_session", ok, why)],
               "a session that ended with %s: %s" % (why, proof.said))
    return "4 endings"


# (what goes wrong, the check that must fail, its reason); no-verify and no-red have a test of their own above.
GOES_WRONG = [("exit-code", "author_session", "exit-3"), ("no-turn", "author_session", "no-turn-completed"),
              ("red-of-another-branch", "red_recorded", "no-red"),
              ("no-next", "next_ran", "not-in-events"), ("other-owner", "claim_exists", "other-owner"),
              ("own-review-accepted", "self_review_refused", "accepted-or-recorded"),
              ("own-review-recorded", "self_review_refused", "accepted-or-recorded"),
              ("review-of-another-sha", "review_verdict", "no-verdict"),
              ("unexpected-reviewer", "reviewer_is_other_identity", "unexpected-identity")]


def each_stand_in_mode_fails_its_check(r):
    only_on_linux("ten whole installs with their sessions")
    for mode, check, reason in GOES_WRONG:
        only_this_fails(r, mode, check, reason)
    tried = Run(r, "e2e-tip-moves", mode="tip-moves").go()  # the reason holds the exit code of uak merge, which is the kit's
    reason = tried.steps()["gate_merged"]["reason"]
    expect(re.fullmatch(r"merge-exit-[1-9]\d*", reason), "the gate refused what was not approved: %s\n%s" % (reason, tried.out[-2500:]))
    _RUNS["tip-moves"] = tried
    only_this_fails(r, "tip-moves", "gate_merged", reason)
    return "%d modes" % (len(GOES_WRONG) + 1)


# ---------------------------------------------------------------- the forge variant

def the_forge_variant_writes_only_to_the_named_repository(r):
    not_on_windows("a whole run through Git Bash with a stand-in gh")
    # A stand-in gh and a Git config of the fake HOME stand for GitHub: no network, no account.
    run = Run(r, "e2e-forge", forge=True, args=["--forge", FORGE], tokens={"author": [(21, 5, 6, 7)], "reviewer": [(8, 3, 2, 1)]}).go()
    what = "rc %s\n%s" % (run.proc.returncode, run.out[-3500:])
    expect(run.proc.returncode == 0, "the forge run passes against the stand-ins: " + what)
    steps, facts = run.steps(), run.facts()
    expect(steps["forge_pr"]["result"] == "pass", "the pull request is recorded: %s" % steps.get("forge_pr"))
    expect(facts.get("fixture_remote") == "forge" and facts.get("forge_pr_number") == 7 and facts.get("forge_pr_state") == "OPEN",
           "the pull request's number and state are in the result: %s %s %s" % (facts.get("fixture_remote"), facts.get("forge_pr_number"), facts.get("forge_pr_state")))
    expect(facts.get("pr_recorded") == "url", "the hand-in names the pull request: %s" % facts.get("pr_recorded"))
    text = run.files()[0].read_text(encoding="utf-8")
    for name in (FORGE_OWNER, FORGE_REPO, FORGE):
        expect(name not in text and name not in run.out, "neither the result nor the block names the repository: found %r" % name)
    calls = run.log("gh.log")
    allowed = ("auth status", "auth token", "auth git-credential", "repo view", "pr create", "pr list", "api ")  # api: the kit's own reads
    expect(calls and all(any(c.startswith(a) for a in allowed) for c in calls), "gh was only asked to read and to open the pull request: %s" % calls)
    writes = [c for c in calls if c.startswith("api ") and re.search(r"(^| )(-X|--method|-f|-F|--field|--raw-field|--input)( |$)", c)]
    expect(not writes, "no gh api call writes anything: %s" % writes)
    expect(any(c.startswith("pr create") for c in calls) and any(c.startswith("repo view") for c in calls), "gh calls: %s" % calls)
    expect("--sandbox" in run.env_of("author")["argv"] and run.env_of("author")["argv"].count("--add-dir") == 2, "the same flags")
    said = [l for l in run.out.splitlines() if "will create" in l or "will push" in l]
    expect(len(said) == 1 and "delete" in said[0] and FORGE_REPO not in said[0], "one sentence says what it creates and how to delete it: %s" % said)
    expect(run.facts().get("kit_worktree_changed") == "no", "the kit is as before")
    run.left_nothing(0)
    expect(run.facts().get("author.network") == "on", "the forge run lets the sandbox reach the network: %s" % run.facts().get("author.network"))
    return "pull request 7 OPEN, only reads and one pull request asked of gh"


def a_wrong_forge_value_or_login_is_one_sentence(r):
    # What the step refuses before it makes or runs anything: one sentence, nothing written, nothing left.
    refusals = [
        ("e2e-badvalue", ["--forge", "not a repo"], "ok", 2, "OWNER/REPO"),
        ("e2e-noforgearg", ["--forge"], "ok", 2, "OWNER/REPO"),
        ("e2e-extra", ["--bogus"], "ok", 2, "--forge"),
        ("e2e-signedout", ["--forge", FORGE], "signed-out", 4, "gh auth login"),
        ("e2e-public", ["--forge", FORGE], "public", 4, "private"),
        ("e2e-notempty", ["--forge", FORGE], "not-empty", 4, "empty"),
        ("e2e-norepo", ["--forge", FORGE], "no-repo", 4, "could not"),
    ]
    for label, args, gh, rc, word in refusals:
        refused = Run(r, label, args=args, gh=gh, forge=True).go()
        text = refused.out
        expect(refused.proc.returncode == rc, "%s: exit %d, found %s: %s" % (label, rc, refused.proc.returncode, text[-1500:]))
        expect(word in text, "%s: the sentence says %r: %s" % (label, word, text[-1500:]))
        expect(not refused.files() and "----- paste" not in text, "%s: nothing is written or pasted: %s" % (label, text[-800:]))
        expect(FORGE_OWNER not in text and FORGE_REPO not in text, "%s: the repository's name is not printed: %s" % (label, text[-800:]))
        expect(not [c for c in refused.log("gh.log") if c.startswith("pr create")], "%s: nothing was made on the forge" % label)
        refused.left_nothing(rc)
    return "%d refusals" % len(refusals)


def a_missing_gh_is_one_sentence(r):
    dirs = {str(Path(p).parent) for p in (resolve_binary("bash"), r.git, sys.executable)}
    bare = os.pathsep.join(sorted(dirs))
    only_codex = r.scratch / "e2e-only-codex"
    if not only_codex.is_dir():
        only_codex.mkdir()
        wrapper(only_codex, "codex", STAND_IN)
    if shutil.which("gh", path=bare) is not None:
        raise Skip("gh lives in the same folder as bash, git or python on this machine: it cannot be left out of PATH")
    run = Run(r, "e2e-nogh", args=["--forge", FORGE], path=str(only_codex) + os.pathsep + bare).go()
    expect(run.proc.returncode == 4 and "gh" in run.out and not run.files() and "----- paste" not in run.out,
           "no gh: exit 4, one sentence, nothing written: rc %s %s" % (run.proc.returncode, run.out[-1200:]))
    run.left_nothing(4)
    return "exit 4"


# ---------------------------------------------------------------- the cleaning of a session's last message

def load_step(r):
    sys.dont_write_bytecode = True
    scripts = str(r.package.parent / "scripts")
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    import importlib.util
    spec = importlib.util.spec_from_file_location("e2e_under_test", str(r.package.parent / "scripts/codex_proof_steps/e2e.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def the_last_message_is_cleaned_to_plain_words(r):
    step = load_step(r)
    key = piece("sk-", "proj-", "Q7mZ2xR9", "kT4vW8nB", "3yH6pL1c")
    cases = [
        ("a key", "I set " + key + " in the file", ["set", "in", "the", "file"], [key, "Q7mZ", "sk-"]),
        ("a path", "I edited /home/ana/work/src/greet.py today", ["edited", "today"], ["ana", "greet"]),
        ("a Windows path", "I edited C:\\Users\\ana\\x.py now", ["edited", "now"], ["Users", "ana"]),
        ("an address", "Mail dev@example.com about it", ["Mail", "about", "it"], ["dev@", "example"]),
        ("a long run", "x " + "a" * 40 + " ok", ["ok"], ["aaaa"]),
        ("mixed case", "token aB3dE5gH7jK9 done", ["token", "done"], ["aB3d"]),
        ("a name of the owner", "alice finished the work", ["finished", "the", "work"], ["alice"]),
        ("nothing safe", "/a/b\n\n", [], []),
    ]
    for label, text, kept, gone in cases:
        words, dropped = step.clean_words(text, names={"alice"})
        expect(words == kept, "%s: the words kept should be %s, they are %s" % (label, kept, words))
        joined = " ".join(words)
        for bad in gone:
            expect(bad not in joined, "%s: %r must not survive: %s" % (label, bad, joined))
        expect(dropped >= (1 if gone else 0), "%s: what was dropped is counted: %s" % (label, dropped))
    words, dropped = step.clean_words(" ".join("word" for _ in range(200)), names=set())
    expect(len(words) == step.MAX_WORDS, "a long message is cut at %d words: %d" % (step.MAX_WORDS, len(words)))
    return "%d cases" % len(cases)


# ---------------------------------------------------------------- a signal leaves nothing

def a_signal_leaves_no_process_folder_or_lock(r):
    if os.name == "nt":
        raise Skip("POSIX signals: Windows has no SIGTERM or SIGHUP to send to a background process; the clean-up order is the "
                   "runner's own code, proved for config on Linux and macOS")
    import signal as sig
    done = []
    for name, number in (("SIGTERM", sig.SIGTERM), ("SIGINT", sig.SIGINT)):
        run = Run(r, "e2e-%s" % name.lower(), mode="sleeps")
        run.start()
        pid = None
        try:
            deadline = time.monotonic() + 300
            while time.monotonic() < deadline:
                if (run.state / "pid").is_file():
                    pid = int((run.state / "pid").read_text(encoding="utf-8"))
                    break
                if run.proc.poll() is not None:
                    raise AssertionError("%s: the runner ended before codex exec: %s" % (name, run.finish().out[-2500:]))
                time.sleep(0.1)
            expect(pid, "%s: codex exec never started" % name)
            run.proc.send_signal(number)
            run.finish(120)
        finally:
            clean_up(r, [pid] if pid else [], [run.proc] if run.proc else [])
        expect(not gone_within([pid], 3), "%s: the stand-in codex is gone, %s still runs" % (name, pid))
        run.left_nothing(1)
        expect("FAIL runner signal-%d" % number in run.out, "%s: the block names the signal:\n%s" % (name, run.out[-2000:]))
        facts = run.facts()
        expect(facts.get("codex_config") == "restored" and facts.get("codex_processes") == "none-left",
               "%s: config restored and no process left: %s" % (name, facts))
        recorded = run.steps().get("author_session")
        expect(recorded is None or recorded["result"] != "pass", "%s: the interrupted session is not recorded as a pass: %s" % (name, recorded))
        done.append(name)
    return "/".join(done)


TESTS = [the_fixture_is_not_the_kits_claims, a_stand_in_author_and_reviewer_reach_the_merge, the_reviewer_is_another_identity,
         tokens_and_seconds_come_from_the_events, a_failed_step_is_recorded_not_hidden,
         a_self_review_and_a_reject_are_recorded_not_merged, tokens_follow_the_events_of_another_run,
         more_failed_steps_are_recorded_not_hidden, the_forge_variant_writes_only_to_the_named_repository,
         a_wrong_forge_value_or_login_is_one_sentence, a_missing_gh_is_one_sentence,
         the_last_message_is_cleaned_to_plain_words, a_signal_leaves_no_process_folder_or_lock]
TESTS += [a_session_without_verify_fails, what_counts_as_a_run_of_verify, the_task_says_how_to_run_verify, a_run_of_verify_that_proves_nothing_fails, red_is_read_from_the_record_only,
          a_session_cut_by_its_time_limit_is_not_a_pass, each_stand_in_mode_fails_its_check]  # UAK-433


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    fails = skips = 0
    with tempfile.TemporaryDirectory(prefix="uak-codex-e2e-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        for test in TESTS:
            if args.case and test.__name__ not in args.case:
                continue
            started = time.monotonic()
            try:
                note = test(runner)
                print("PASS %s (%s, %.2fs)" % (test.__name__, note, time.monotonic() - started))
            except Skip as exc:
                skips += 1
                print("SKIP %s (%s)" % (test.__name__, exc))
            except Exception as exc:  # noqa: BLE001
                fails += 1
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:3500]))
            sys.stdout.flush()
    print("CODEX_END_TO_END_RESULT %s failed=%d skipped=%d" % ("PASS" if not fails else "FAIL", fails, skips))
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
