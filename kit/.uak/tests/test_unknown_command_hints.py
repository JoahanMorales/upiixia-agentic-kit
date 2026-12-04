#!/usr/bin/env python3
"""UAK-263: a wrong command or flag points at what exists.
Why (harvest 2026-12-03): `uak wt ...` answered "Unknown command ... Did you mean: up" 10 times and `uak cli` "Did you mean:
claim" twice (a script of .uak/bin is not a uak command: it runs as `bash .uak/bin/NAME`); `uak claim ID` alone said only
"claim needs --branch and --worktree"; an unknown flag was told to quote its value. Only the text gains words: the first
words, the exit codes and UAK_CODE stay. Every hint is run here. Real Git, a local bare remote."""
import argparse
import re
import tempfile
from pathlib import Path

from test_hack import Runner, expect, resolve_binary


def call(f, *args, **env):
    return f.r.run([f.r.bash, ".uak/bin/uak", *args], cwd=f.worktrees[0], allowed=None,
                   env={"UAK_AGENT": "agent-1", "UAK_NOW": "1000000", "UAK_REMOTE": "origin", "UAK_HUMAN": "", **env})


def fail(f, *args, **env):
    out = call(f, *args, **env)
    expect(out.returncode == 2, "exit code 2 (as before) for %s, got %s: %s" % (args, out.returncode, out.stdout + out.stderr))
    return out.stderr


def run_hint(f, text, command):
    """Runs a command the error text names, the way a person pastes it."""
    expect(command in text, "%r is not in: %s" % (command, text))
    words = command.split()
    expect(words[0] == "bash" and words[1].startswith(".uak/bin/"), "a command of the kit: %r" % words)
    return f.r.run([f.r.bash] + words[1:], cwd=f.worktrees[0], allowed=None,
                   env={"UAK_AGENT": "agent-1", "UAK_NOW": "1000000", "UAK_REMOTE": "origin", "UAK_HUMAN": ""})


def a_kit_script_name_points_at_the_script(r):
    f = r.fixture("unk-script", count=1)
    err = fail(f, "wt", "new", "HACK-002")
    expect(err.startswith("ERROR: Unknown command: wt (uak help lists them)."), "the old words stay first: " + err)
    expect("wt is a script of its own, not a uak command: bash .uak/bin/wt " in err, "the script named: " + err)
    expect("Did you mean" not in err, "never an unrelated command: " + err)
    for name in ("smoke", "guard", "q"):
        err = fail(f, name)
        expect("bash .uak/bin/%s " % name in err and "Did you mean" not in err, name + ": " + err)
    # the hint runs: the script answers (its own usage), it is not "Unknown command"
    out = run_hint(f, fail(f, "wt"), "bash .uak/bin/wt")
    expect("Unknown command" not in out.stdout + out.stderr and "wt new ID" in out.stdout + out.stderr, "wt answers: " + out.stdout + out.stderr)
    # found on disk: a script added later needs no list; a library, the engine and a missing name are not scripts
    script = f.worktrees[0] / ".uak/bin/zzlater"
    script.write_text("#!/usr/bin/env bash\necho later-ran \"$@\"\n", encoding="utf-8")
    err = fail(f, "zzlater", "a", "b")
    expect("bash .uak/bin/zzlater " in err, "a new script is found: " + err)
    expect("later-ran" in run_hint(f, err, "bash .uak/bin/zzlater").stdout, "and it runs")
    for name in ("uak-coordination", "uak-mcp", "uak", "qqqqqqqq", "zzmissing"):
        if name == "uak":
            continue  # the engine itself is not an unknown command
        err = fail(f, name)
        expect("is a script" not in err and "bash .uak/bin/%s" % name not in err, name + " is not offered: " + err)
    expect("Did you mean" not in fail(f, "qqqqqqqq"), "no suggestion when nothing is near")
    expect("Did you mean: decision" in fail(f, "decisions"), "a near spelling is still suggested")
    err = fail(f, "cli")
    expect("uak help" in err and "Did you mean" not in err and "bash .uak/bin/cli" not in err, "cli: " + err)
    out = run_hint(f, err, "bash .uak/bin/uak help")
    expect(out.returncode == 0 and "claim ID" in out.stdout, "uak help lists the commands: " + out.stdout)
    code = call(f, "--json", "wt")
    expect("unknown-command" in code.stdout + code.stderr, "UAK_CODE unchanged: " + code.stdout + code.stderr)
    return "wt, smoke, guard, q, a later script, cli"


def claim_without_flags_points_at_wt_new(r):
    f = r.fixture("unk-claim", count=1)
    err = fail(f, "claim", "HACK-002")
    expect(err.startswith("ERROR: claim needs --branch and --worktree."), "the old words first: " + err)
    expect("bash .uak/bin/wt new HACK-002" in err and "claims the task" in err, "the way: " + err)
    out = run_hint(f, err, "bash .uak/bin/wt new HACK-002")
    expect(out.returncode == 0 and "WT_READY: HACK-002" in out.stdout, "the hint starts the task: " + out.stdout + out.stderr)
    err = fail(f, "claim", "HACK-003", "--branch", "feat/x")
    expect("bash .uak/bin/wt new HACK-003" in err, "one flag missing says it too: " + err)
    return "claim ID"


def an_unknown_flag_prints_the_usage(r):
    f = r.fixture("unk-flag", count=1)
    err = fail(f, "claim", "HACK-001", "--agents", "a b")
    expect(err.startswith("ERROR: Unexpected argument: --agents"), "the old words first: " + err)
    expect("quote multi-word" not in err, "no quoting hint for a flag: " + err)
    expect("--agents is not a flag of claim" in err and "claim ID --branch BRANCH --worktree PATH" in err, "usage: " + err)
    out = run_hint(f, err, "bash .uak/bin/uak claim --help")
    expect(out.returncode == 0 and "claim ID --branch" in out.stdout, "the hint runs: " + out.stdout + out.stderr)
    err = fail(f, "heartbeat", "HACK-001", "--wat")
    expect("--wat is not a flag of heartbeat" in err and "heartbeat ID" in err, "other commands: " + err)
    err = fail(f, "heartbeat", "HACK-001", "word")
    expect("Unexpected argument: word (quote multi-word values: --flag \"two words\")." in err, "a bare word keeps the quoting hint: " + err)
    err = fail(f, "review", "HACK-001", "--approve")
    expect("--verdict approve" in err and "quote multi-word" not in err, "a specific hint stays: " + err)
    return "flag usage, bare word"


TESTS = [a_kit_script_name_points_at_the_script, claim_without_flags_points_at_wt_new, an_unknown_flag_prints_the_usage]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    args = parser.parse_args()
    failed = 0
    with tempfile.TemporaryDirectory(prefix="uak unknown-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        for test in TESTS:
            try:
                print("PASS %s (%s)" % (test.__name__, test(runner)))
            except Exception as exc:  # noqa: BLE001
                failed += 1
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:2500]))
    print("UNKNOWN_COMMAND_HINTS_RESULT %s" % ("PASS" if not failed else "FAIL"))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
