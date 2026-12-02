#!/usr/bin/env python3
"""UAK-232: a command that writes an event and finds no harness or no model says so, once.
  an_unknown_agent_is_told_once   no UAK_HARNESS/UAK_MODEL and no hook file: the claim prints one line on stderr; a
                                  heartbeat of the same task and identity prints none; nothing is refused
  a_known_agent_hears_nothing     both on the command, both left by the hook in the worktree's git dir, or a person
                                  (UAK_HUMAN = the identity): no line
  the_line_names_both_ways        the line names what is missing and both ways: the variables and the session hook
Why (2026-12-01): agents started by another agent with only UAK_AGENT wrote unknown/unknown on every event, in silence.
Real Git, local bare remotes. Run: python3 kit/.uak/tests/test_who_unknown.py [--case NAME]."""
import argparse
import concurrent.futures
import tempfile
import time
from pathlib import Path

from test_hack import Runner, expect, resolve_binary
from test_coordination import config, hack

NONE = {"UAK_HARNESS": "", "UAK_MODEL": ""}


def gitdir(f, i=0):
    return Path(f.r.g(f.worktrees[i], "rev-parse", "--absolute-git-dir").stdout.strip())


def claim(f, **env):
    return hack(f, 0, "claim", "HACK-001", "--branch", f.branches[0], "--worktree", f.worktrees[0].as_posix(), **env)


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
    expect("UAK_HARNESS=" in text and "UAK_MODEL=" in text, "way 1, the variables: " + text)
    expect("session-start" in text and "hook" in text, "way 2, the session hook: " + text)
    f2 = r.fixture("wu-ways2", count=1)
    config(f2)
    res = claim(f2, UAK_HARNESS="codex", UAK_MODEL="")
    expect("harness" not in lines(res)[0].split(" not recorded")[0], "names only the model: " + lines(res)[0])
    return text


TESTS = [an_unknown_agent_is_told_once, a_known_agent_hears_nothing, the_line_names_both_ways]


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
