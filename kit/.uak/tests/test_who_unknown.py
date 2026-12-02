#!/usr/bin/env python3
"""UAK-232: a command that writes an event and finds no harness or no model says so, once.
  an_unknown_agent_is_told_once   no UAK_HARNESS/UAK_MODEL and no hook file: the claim prints one line on stderr; a
                                  heartbeat of the same task and identity prints none; nothing is refused
  a_known_agent_hears_nothing     both on the command, both left by the hook in the worktree's git dir, or a person
                                  (UAK_HUMAN = the identity): no line
  the_line_names_both_ways        the line names what is missing and both ways, each true: the variables on the command
                                  (the participant record then carries the real harness and model) and the session hook, said
                                  to save them only when the harness itself starts the session; the hook run by hand leaves the
                                  model unknown, and the line does not claim otherwise
  the_once_is_per_task_and_agent  a second task of the same agent, and another agent on the same task, each hear a line
  a_file_that_cannot_be_written   a read-only git dir: the line, no shell error, the same exit code (skipped on Windows and
                                  as root: the result line says so)
  a_value_not_accepted_is_said    a value given with a space or ; is said not accepted, with the characters allowed
Why (2026-12-01): agents started by another agent with only UAK_AGENT wrote unknown/unknown on every event, in silence.
Real Git, local bare remotes. Run: python3 kit/.uak/tests/test_who_unknown.py [--case NAME]."""
import argparse
import os
import concurrent.futures
import tempfile
import time
from pathlib import Path

from test_hack import Runner, expect, resolve_binary
from test_coordination import config, hack

NONE = {"UAK_HARNESS": "", "UAK_MODEL": ""}


def gitdir(f, i=0):
    return Path(f.r.g(f.worktrees[i], "rev-parse", "--absolute-git-dir").stdout.strip())


def claim(f, allowed=(0,), **env):
    return hack(f, 0, "claim", "HACK-001", "--branch", f.branches[0], "--worktree", f.worktrees[0].as_posix(), allowed=allowed, **env)


def lines(res):
    return [l for l in res.stderr.splitlines() if "UAK_HARNESS" in l and "UAK_MODEL" in l]


def an_unknown_agent_is_told_once(r):
    f = r.fixture("wu-once", count=1)
    config(f)
    first = claim(f, **NONE)
    expect(len(lines(first)) == 1, "one line on the claim: " + first.stderr)
    expect("UAK_HARNESS" not in first.stdout, "stdout stays as it was: " + first.stdout)
    second = hack(f, 0, "heartbeat", "HACK-001", now=1000010, **NONE)
    expect(not lines(second), "not twice: " + second.stderr)
    expect("UAK_MODEL" not in second.stdout, "not on stdout: " + second.stdout)
    # only a model missing: harness known
    f2 = r.fixture("wu-model", count=1)
    config(f2)
    one = claim(f2, UAK_HARNESS="codex", UAK_MODEL="")
    expect(len(lines(one)) == 1 and "model" in lines(one)[0], "model missing: " + one.stderr)
    return "one line, then none"


def a_known_agent_hears_nothing(r):
    f = r.fixture("wu-known", count=1)
    config(f)
    res = claim(f, UAK_HARNESS="codex", UAK_MODEL="model-a")
    expect(not lines(res), "both on the command: " + res.stderr)
    f2 = r.fixture("wu-hook", count=1)
    config(f2)
    (gitdir(f2) / "uak-harness").write_text("claude-code\n", encoding="utf-8")
    (gitdir(f2) / "uak-model").write_text("model-h\n", encoding="utf-8")
    res = claim(f2, **NONE)
    expect(not lines(res), "both left by the hook: " + res.stderr)
    f3 = r.fixture("wu-human", count=1)
    config(f3)
    res = hack(f3, 0, "claim", "HACK-001", "--branch", f3.branches[0], "--worktree", f3.worktrees[0].as_posix(),
               UAK_AGENT="joahan", UAK_HUMAN="joahan", allowed=None, **NONE)
    expect(not lines(res), "a person at a terminal: " + res.stderr)
    return "silent"


def the_line_names_both_ways(r):
    f = r.fixture("wu-ways", count=1)
    config(f)
    res = claim(f, **NONE)
    line = lines(res)
    expect(len(line) == 1, "the line: " + res.stderr)
    text = line[0]
    expect("harness" in text and "model" in text, "says what is missing: " + text)
    expect("UAK_HARNESS=NAME UAK_MODEL=NAME bash .uak/bin/uak" in text and "always works" in text, "way 1, the variables: " + text)
    expect("session hook saves them only when the harness itself starts the session" in text, "way 2, the session hook, true: " + text)
    expect("started by another agent must be given them by the one that starts it" in text, "who gives them: " + text)
    expect("by hand" not in text and "in this worktree" not in text and "session-start" not in text,
           "does not claim that running the hook by hand records them: " + text)
    # way 1 is true: the variables give the participant record the real harness and model
    f1 = r.fixture("wu-way1", count=1)
    config(f1)
    res = claim(f1, UAK_HARNESS="codex", UAK_MODEL="model-x")
    expect(not lines(res), "known: " + res.stderr)
    blob = "\n".join(l for l in f1.show("tasks/HACK-001.md").splitlines() if l.startswith("Participants: "))
    expect("author agent-1 (model-x)" in blob, "the record carries the model given on the command: " + blob)
    log = f1.show(f1.worklog("HACK-001"))
    expect("Harness: codex | Model: model-x" in log, "and the harness: " + log[-400:])
    # way 2 is as said: the hook run by hand (no payload, no harness detected) leaves the model unknown
    f2 = r.fixture("wu-hand", count=1)
    config(f2)
    clean = {"CLAUDECODE": "", "CODEX_SANDBOX": "", "CODEX_THREAD_ID": "", "CODEX_HOME": "", "CURSOR_TRACE_ID": "",
             "CURSOR_AGENT": "", "CURSOR_VERSION": "", "GEMINI_CLI": "", **NONE}
    r.run([r.bash, "-c", "bash .uak/bin/hook session-start </dev/null >/dev/null 2>&1; true"], cwd=f2.worktrees[0], env=clean)
    expect(not (gitdir(f2) / "uak-model").exists(), "the hook by hand saved a model: the line's wording must change")
    res = claim(f2, **NONE)
    expect(len(lines(res)) == 1 and "model" in lines(res)[0], "after the hook by hand the model is still missing: " + res.stderr)
    f3 = r.fixture("wu-ways2", count=1)
    config(f3)
    res = claim(f3, UAK_HARNESS="codex", UAK_MODEL="")
    expect("harness" not in lines(res)[0].split(" not recorded")[0], "names only the model: " + lines(res)[0])
    return text


def the_once_is_per_task_and_agent(r):
    f = r.fixture("wu-scope", count=1, paths={"HACK-001": "src/one.txt", "HACK-002": "src/two.txt"})
    config(f)
    first = claim(f, **NONE)
    expect(len(lines(first)) == 1, "first task: " + first.stderr)
    hack(f, 0, "release", "HACK-001", now=1000015, allowed=None, **NONE)
    second = hack(f, 0, "claim", "HACK-002", "--branch", f.branches[0], "--worktree", f.worktrees[0].as_posix(), now=1000020, allowed=None, **NONE)
    expect(len(lines(second)) == 1, "a second task of the same agent says it once more (rc %s): %s" % (second.returncode, second.stderr))
    again = hack(f, 0, "heartbeat", "HACK-002", now=1000030, **NONE)
    expect(not lines(again), "and then not again: " + again.stderr)
    f2 = r.fixture("wu-agents", count=2)
    config(f2)
    a = claim(f2, **NONE)
    expect(len(lines(a)) == 1 and "of agent-1" in lines(a)[0], "agent-1: " + a.stderr)
    b = hack(f2, 1, "claim", "HACK-002", "--branch", f2.branches[1], "--worktree", f2.worktrees[1].as_posix(), **NONE)
    expect(len(lines(b)) == 1 and "of agent-2" in lines(b)[0], "another agent has its own line: " + b.stderr)
    # the same worktree (one git dir), another identity on the same task: its own line, not the first agent's file
    hack(f, 0, "release", "HACK-002", now=1000035, allowed=None, **NONE)
    other = hack(f, 0, "claim", "HACK-002", "--branch", f.branches[0], "--worktree", f.worktrees[0].as_posix(), now=1000040, allowed=None, UAK_AGENT="agent-9", **NONE)
    expect(len(lines(other)) == 1 and "of agent-9" in lines(other)[0], "same git dir, another agent: " + other.stderr)
    return "per task and per agent"


def a_file_that_cannot_be_written(r):
    if os.name == "nt" or (hasattr(os, "geteuid") and os.geteuid() == 0):
        return "read-only git dir NOT checked here (%s)" % ("Windows" if os.name == "nt" else "root")
    f = r.fixture("wu-ro", count=1)
    config(f)
    base = claim(f, allowed=None, **NONE)
    f2 = r.fixture("wu-ro2", count=1)
    config(f2)
    gd = gitdir(f2)
    first = claim(f2, allowed=None, **NONE)   # claims write nothing in the git dir the test makes read-only below
    for told in gd.glob("uak-told-*"):
        told.unlink()
    gd.chmod(0o555)
    try:
        if os.access(gd, os.W_OK):
            return "read-only git dir NOT checked here (the platform cannot make a directory read-only)"
        hb = hack(f2, 0, "heartbeat", "HACK-001", now=1000020, allowed=None, **NONE)
        hb2 = hack(f2, 0, "heartbeat", "HACK-001", now=1000030, allowed=None, **NONE)
    finally:
        gd.chmod(0o755)
    expect(first.returncode == base.returncode, "baseline: %s vs %s" % (first.returncode, base.returncode))
    for res in (hb, hb2):
        expect("denied" not in res.stderr.lower() and "uak-told" not in res.stderr, "no shell error: " + res.stderr)
        expect(len(lines(res)) == 1, "the line is printed (it may repeat when the file cannot be written): " + res.stderr)
        expect(res.returncode == 0, "exit code unchanged: %s %s" % (res.returncode, res.stderr))
    return "read-only git dir: line (repeats), no error, same exit code"


def a_value_not_accepted_is_said(r):
    f = r.fixture("wu-bad", count=1)
    config(f)
    res = claim(f, UAK_HARNESS="codex", UAK_MODEL="two words;x")
    line = lines(res)
    expect(len(line) == 1, "the line: " + res.stderr)
    expect("model (given, not accepted: only letters, digits and . _ : / - are allowed)" in line[0], "says it was given and not accepted: " + line[0])
    expect("harness" not in line[0].split(" not recorded")[0], "the harness was fine: " + line[0])
    f3 = r.fixture("wu-badh", count=1)
    config(f3)
    res = claim(f3, UAK_HARNESS="my harness", UAK_MODEL="model-a")
    expect(len(lines(res)) == 1 and "harness (given, not accepted" in lines(res)[0] and "model (" not in lines(res)[0], "harness not accepted: " + res.stderr)
    f2 = r.fixture("wu-empty", count=1)
    config(f2)
    res = claim(f2, **NONE)
    expect("not accepted" not in lines(res)[0], "nothing given, nothing refused: " + lines(res)[0])
    return "not accepted, said"


TESTS = [an_unknown_agent_is_told_once, a_known_agent_hears_nothing, the_line_names_both_ways, the_once_is_per_task_and_agent,
         a_file_that_cannot_be_written, a_value_not_accepted_is_said]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="uak-who-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))

        def one(test):
            started = time.monotonic()
            try:
                note = test(runner)
                return test.__name__, True, "%s, %.2fs" % (note, time.monotonic() - started)
            except Exception as exc:  # noqa: BLE001
                return test.__name__, False, str(exc)[:2500]
        selected = [t for t in TESTS if not args.case or t.__name__ in args.case]
        with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as pool:
            results = list(pool.map(one, selected))
    for name, ok, info in results:
        print(("PASS " if ok else "FAIL ") + name + " (" + info + ")")
    passed = sum(1 for _, ok, _ in results if ok)
    print("WHO_UNKNOWN_RESULT %s passed=%d failed=%d" % ("PASS" if passed == len(results) else "FAIL", passed, len(results) - passed))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
