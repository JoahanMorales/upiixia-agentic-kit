#!/usr/bin/env python3
"""UAK-440: a Claude Code session that did not load the project's hooks is told so at its first uak command.
  a_session_without_hooks_is_told_once  CLAUDECODE=1, no beat of the guard: one line on stderr naming the folder, stdout and
                                        the exit code as without it; the next command in the same worktree says nothing
  a_guard_beat_silences_it              the guard run as the PreToolUse hook (bash, agent, prompt: a JSON payload on stdin)
                                        writes the beat, so uak says nothing, also from a task worktree when the session was
                                        started in the main checkout; a beat that cannot be written changes no verdict
  an_old_beat_warns_again               a beat 120 s old is fresh, 121 s old warns; once told, the same worktree is told again
                                        only after 30 min
  other_harnesses_hear_nothing          no CLAUDECODE, another UAK_HARNESS, uak run by one of the session's own hooks
                                        (CLAUDE_PROJECT_DIR holds the guard) or a project with no Claude Code hooks to load:
                                        no line, no black-box line, the same stdout
  the_warning_is_in_the_black_box       one black-box line of kind friction per warning; with UAK_BLACKBOX=off the warning
                                        still prints and no line is added
Why (autopsy of 2026-12-16): an orchestrating session started in the home folder loaded none of the project's hooks; it
launched 169 subagents against a cap of 80 and nothing said so. Real Git, local bare remotes.
Run: python3 kit/.uak/tests/test_hooks_not_loaded.py [--case NAME]."""
import argparse
import json
import os
import subprocess
import tempfile
import time
from pathlib import Path

from test_hack import Runner, expect, resolve_binary
from test_coordination import config

WARN = "This Claude Code session did not load the project's hooks"
TEXT = ("This Claude Code session did not load the project's hooks (it was started outside the project folder, or hooks "
        "are off): the guard, the subagent caps and the secret refusals are not running. Close it and start Claude Code in ")
CLEAN = {"CLAUDECODE": "", "CLAUDE_CODE_ENTRYPOINT": "", "CLAUDE_PROJECT_DIR": "", "UAK_HARNESS": "", "UAK_BLACKBOX": ""}


def project(r, name, hooks=True):
    f = r.fixture(name, count=1)
    config(f)
    if hooks:   # the installer's file: every hook runs "$CLAUDE_PROJECT_DIR/.uak/bin/guard"
        (f.worktrees[0] / ".claude").mkdir(exist_ok=True)
        src = r.package / ".uak/settings/settings.sprint.json"
        (f.worktrees[0] / ".claude/settings.json").write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
    return f


def uak(f, now=None, cwd=None, **extra):
    env = dict(CLEAN, UAK_AGENT="agent-1", UAK_REMOTE="origin", UAK_HUMAN="")
    env.pop("UAK_NOW", None)
    if now is not None:
        env["UAK_NOW"] = str(now)
    env.update(extra)
    return f.r.run([f.r.bash, ".uak/bin/uak", "status"], cwd=cwd or f.worktrees[0], env=env, allowed=None)


def guard(f, kind, payload, cwd=None, **extra):
    env = f.r.env.copy()
    env.update(CLEAN)
    env.pop("UAK_NOW", None)
    env.update(extra)
    args = [f.r.bash, ".uak/bin/guard", kind] + (["claude"] if kind == "bash" else [])
    return subprocess.run(args, cwd=str(cwd or f.worktrees[0]), env=env, input=json.dumps(payload), capture_output=True,
                          text=True, timeout=60)


def common(f):
    out = f.r.g(f.worktrees[0], "rev-parse", "--git-common-dir").stdout.strip()
    p = Path(out)
    return p if p.is_absolute() else (f.worktrees[0] / p).resolve()


def gitdir(f):
    return Path(f.r.g(f.worktrees[0], "rev-parse", "--absolute-git-dir").stdout.strip())


def plain(text):
    """stdout without what changes from one run to the next: the clock and the age of the cached claims."""
    return [l for l in text.splitlines() if " | epoch " not in l and not l.startswith("claims as of ")]


def warned(res):
    return [l for l in res.stderr.splitlines() if WARN in l]


def bb_lines(f):
    """Black-box lines about this warning: still pending in the common git dir, or published to claims."""
    lines = []
    pending = common(f) / "uak-blackbox.pending"
    if pending.exists():
        lines += pending.read_text(encoding="utf-8").splitlines()
    names = f.r.g(f.remote, "ls-tree", "-r", "--name-only", "claims", "--", "blackbox/", allowed=None).stdout.split()
    for name in names:
        lines += f.r.g(f.remote, "show", "claims:" + name).stdout.splitlines()
    return [l for l in lines if "| friction |" in l and "hooks" in l]


def a_session_without_hooks_is_told_once(r):
    f = project(r, "hk-once")
    base = uak(f)
    expect(not warned(base), "baseline without CLAUDECODE says nothing: " + base.stderr)
    first = uak(f, CLAUDECODE="1")
    lines = warned(first)
    expect(len(lines) == 1, "one line on the first command: " + first.stderr)
    expect(lines[0].startswith(TEXT) and lines[0].endswith("."), "the whole sentence: " + lines[0])
    if os.name != "nt":
        where = os.path.realpath(str(f.worktrees[0]))
        expect(lines[0] == TEXT + where + ".", "names this folder byte for byte: " + lines[0])
    expect(first.returncode == base.returncode == 0, "nothing refused: %s %s" % (first.returncode, first.stderr))
    expect(WARN not in first.stdout, "stdout stays as it was: " + first.stdout)
    expect(plain(first.stdout) == plain(base.stdout), "the same stdout:\n%s\n---\n%s" % (base.stdout, first.stdout))
    second = uak(f, CLAUDECODE="1")
    expect(not warned(second), "not on every command: " + second.stderr)
    expect(second.returncode == 0, "second command goes on: " + second.stderr)
    return "one line, then none"


def a_guard_beat_silences_it(r):
    f = project(r, "hk-beat")
    payloads = {"bash": {"session_id": "s1", "hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": "ls"}},
                "agent": {"session_id": "s1", "hook_event_name": "PreToolUse", "tool_name": "Agent",
                          "tool_input": {"subagent_type": "uak-scout", "prompt": "x"}},
                "prompt": {"session_id": "s1", "hook_event_name": "UserPromptSubmit", "prompt": "hello"}}
    beat = common(f) / "uak-hooks-beat"
    for kind, payload in payloads.items():
        if beat.exists():
            beat.unlink()
        g = guard(f, kind, payload, CLAUDE_PROJECT_DIR=str(f.worktrees[0]))
        expect(g.returncode == 0, "%s allowed: %s %s" % (kind, g.returncode, g.stderr))
        expect(beat.is_file(), "%s wrote the beat in the common git dir" % kind)
        expect(beat.read_text(encoding="utf-8").strip().isdigit(), "%s: the beat is the time: %r" % (kind, beat.read_text()))
        for told in gitdir(f).glob("uak-hooks-told"):
            told.unlink()
        res = uak(f, CLAUDECODE="1")
        expect(not warned(res), "%s beat silences it: %s" % (kind, res.stderr))
        expect(not bb_lines(f), "%s beat: no black-box line" % kind)
    # The session started in the main checkout (its own hooks), uak run in a task worktree: the same repository's beat.
    beat.unlink()
    g = guard(f, "bash", payloads["bash"], cwd=f.clones[0], CLAUDE_PROJECT_DIR=str(f.clones[0]))
    expect(g.returncode == 0 and beat.is_file(), "the main checkout's guard writes the shared beat: " + g.stderr)
    res = uak(f, CLAUDECODE="1")
    expect(not warned(res), "a task worktree of the same repository is not accused: " + res.stderr)
    # The hook runs in another folder (the shell moved with cd): the beat goes to its project, CLAUDE_PROJECT_DIR.
    beat.unlink()
    elsewhere = r.scratch / "hk-elsewhere"
    elsewhere.mkdir(exist_ok=True)
    g = subprocess.run([r.bash, str(f.worktrees[0] / ".uak/bin/guard"), "bash", "claude"], cwd=str(elsewhere),
                       env=dict(r.env, **dict(CLEAN, CLAUDE_PROJECT_DIR=str(f.worktrees[0]))),
                       input=json.dumps(payloads["bash"]), capture_output=True, text=True, timeout=60)
    expect(g.returncode == 0 and beat.is_file(), "CLAUDE_PROJECT_DIR names the project: %s %s" % (g.returncode, g.stderr))
    # No CLAUDE_PROJECT_DIR (another harness, or by hand): the repository of the working directory, from a subfolder too.
    beat.unlink()
    sub = f.worktrees[0] / "src" / "deep"
    sub.mkdir(parents=True, exist_ok=True)
    g = subprocess.run([r.bash, str(f.worktrees[0] / ".uak/bin/guard"), "bash", "claude"], cwd=str(sub),
                       env=dict(r.env, **CLEAN), input=json.dumps(payloads["bash"]), capture_output=True, text=True, timeout=60)
    expect(g.returncode == 0 and beat.is_file(), "found from a subfolder: %s %s" % (g.returncode, g.stderr))
    # A beat that cannot be written (a directory in its place): no message, the same verdicts.
    beat.unlink()
    beat.mkdir()
    try:
        ok = guard(f, "bash", payloads["bash"], CLAUDE_PROJECT_DIR=str(f.worktrees[0]))
        blocked = guard(f, "bash", dict(payloads["bash"], tool_input={"command": "git push --force origin main"}),
                        CLAUDE_PROJECT_DIR=str(f.worktrees[0]))
        prompt = guard(f, "prompt", payloads["prompt"], CLAUDE_PROJECT_DIR=str(f.worktrees[0]))
    finally:
        beat.rmdir()
    expect(ok.returncode == 0 and ok.stderr == "", "allowed, silent: %s %r" % (ok.returncode, ok.stderr))
    expect(blocked.returncode == 2 and "UAK_GUARD: blocked" in blocked.stderr and "uak-hooks-beat" not in blocked.stderr,
           "still blocked, no write error: %s %r" % (blocked.returncode, blocked.stderr))
    expect(prompt.returncode == 0 and prompt.stderr == "", "prompt allowed, silent: %s %r" % (prompt.returncode, prompt.stderr))
    return "bash, agent and prompt beats; worktree; failed write"


def an_old_beat_warns_again(r):
    f = project(r, "hk-old")
    beat = common(f) / "uak-hooks-beat"
    t = 1700000000
    beat.write_text("%d\n" % (t - 120), encoding="utf-8")
    res = uak(f, now=t, CLAUDECODE="1")
    expect(not warned(res), "120 s old is fresh: " + res.stderr)
    beat.write_text("%d\n" % (t - 121), encoding="utf-8")
    res = uak(f, now=t, CLAUDECODE="1")
    expect(len(warned(res)) == 1, "121 s old warns: " + res.stderr)
    res = uak(f, now=t + 1799, CLAUDECODE="1")
    expect(not warned(res), "told 1799 s ago: not again: " + res.stderr)
    res = uak(f, now=t + 1800, CLAUDECODE="1")
    expect(len(warned(res)) == 1, "told 30 min ago: again: " + res.stderr)
    res = uak(f, now=t + 1801, CLAUDECODE="1")
    expect(not warned(res), "and then not on every command: " + res.stderr)
    beat.write_text("not a time\n", encoding="utf-8")
    res = uak(f, now=t + 3700, CLAUDECODE="1")
    expect(len(warned(res)) == 1, "a beat that is not a time is no beat: " + res.stderr)
    return "120 fresh, 121 warns, again after 1800 s"


def other_harnesses_hear_nothing(r):
    f = project(r, "hk-other")
    base = uak(f)
    states = {"no CLAUDECODE": {}, "UAK_HARNESS=codex": {"CLAUDECODE": "1", "UAK_HARNESS": "codex"},
              "UAK_HARNESS=cursor": {"CLAUDECODE": "1", "UAK_HARNESS": "cursor"},
              "a hook's own uak (CLAUDE_PROJECT_DIR holds the guard)": {"CLAUDECODE": "1", "CLAUDE_PROJECT_DIR": str(f.worktrees[0])}}
    for what, env in states.items():
        res = uak(f, **env)
        expect(not warned(res), "%s: no line: %s" % (what, res.stderr))
        expect(plain(res.stdout) == plain(base.stdout) and res.returncode == base.returncode, "%s: the same output" % what)
    expect(not bb_lines(f), "no black-box line")
    expect(not (gitdir(f) / "uak-hooks-told").exists(), "nothing remembered")
    # UAK_HARNESS=claude-code is Claude Code: it is told.
    res = uak(f, CLAUDECODE="1", UAK_HARNESS="claude-code")
    expect(len(warned(res)) == 1, "UAK_HARNESS=claude-code is told: " + res.stderr)
    # A CLAUDE_PROJECT_DIR with no guard (a session started in the home folder) is not a hook.
    g = project(r, "hk-home")
    res = uak(g, CLAUDECODE="1", CLAUDE_PROJECT_DIR=str(r.scratch))
    expect(len(warned(res)) == 1, "a folder without the guard is no hook: " + res.stderr)
    # A project with no Claude Code hooks to load: the sentence would be false.
    h = project(r, "hk-nohooks", hooks=False)
    res = uak(h, CLAUDECODE="1")
    expect(not warned(res), "no hooks in the project: no line: " + res.stderr)
    expect(not bb_lines(h), "no hooks in the project: no black-box line")
    # Outside a Git repository no hook can leave a beat: nothing is said there either.
    nogit = r.scratch / "hk-nogit"
    (nogit / ".claude").mkdir(parents=True)
    (nogit / ".claude/settings.json").write_text((r.package / ".uak/settings/settings.sprint.json").read_text(encoding="utf-8"),
                                                 encoding="utf-8")
    res = r.run([r.bash, str(r.package / ".uak/bin/uak"), "lint"], cwd=nogit, allowed=None,
                env=dict(CLEAN, CLAUDECODE="1", UAK_AGENT="agent-1", GIT_CEILING_DIRECTORIES=str(r.scratch)))
    expect(not warned(res), "outside a repository: no line: " + res.stderr)
    return "silent outside Claude Code, under other harnesses, in hooks, without hooks and outside Git"


def the_warning_is_in_the_black_box(r):
    f = project(r, "hk-bb")
    res = uak(f, CLAUDECODE="1")
    expect(len(warned(res)) == 1, "warned: " + res.stderr)
    found = bb_lines(f)
    expect(len(found) == 1, "one black-box line: %r" % found)
    expect("subagent caps" in found[0] and "fix:" in found[0], "says what and the fix: " + found[0])
    expect(str(f.worktrees[0]) not in found[0], "no path in the black box: " + found[0])
    again = uak(f, CLAUDECODE="1")
    expect(not warned(again) and len(bb_lines(f)) == 1, "not twice: %r" % bb_lines(f))
    off = project(r, "hk-bb-off")
    res = uak(off, CLAUDECODE="1", UAK_BLACKBOX="off")
    expect(len(warned(res)) == 1, "the warning still prints with UAK_BLACKBOX=off: " + res.stderr)
    expect(not bb_lines(off), "and no black-box line: %r" % bb_lines(off))
    expect("BB:" not in res.stdout + res.stderr, "nothing of bb shown: " + res.stdout + res.stderr)
    return "one friction line; none when off"


TESTS = [a_session_without_hooks_is_told_once, a_guard_beat_silences_it, an_old_beat_warns_again,
         other_harnesses_hear_nothing, the_warning_is_in_the_black_box]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    results = []
    with tempfile.TemporaryDirectory(prefix="uak-hooks-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        for test in TESTS:
            if args.case and test.__name__ not in args.case:
                continue
            started = time.monotonic()
            try:
                note = test(runner)
                results.append((test.__name__, True, "%s, %.2fs" % (note, time.monotonic() - started)))
            except Exception as exc:  # noqa: BLE001
                results.append((test.__name__, False, str(exc)[:2500]))
    for name, ok, info in results:
        print(("PASS " if ok else "FAIL ") + name + " (" + info + ")")
    passed = sum(1 for _, ok, _ in results if ok)
    print("HOOKS_NOT_LOADED_RESULT %s passed=%d failed=%d" % ("PASS" if passed == len(results) else "FAIL", passed,
                                                              len(results) - passed))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
