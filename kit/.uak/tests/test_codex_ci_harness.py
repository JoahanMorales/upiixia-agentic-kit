#!/usr/bin/env python3
"""UAK-415: CODEX_CI alone identifies Codex, and the black box keeps a recorded harness name."""
import argparse
import os
import tempfile
from pathlib import Path

from test_codex_identity_measure import four_answers, mini, quiet_env, start, state
from test_hack import Runner, expect, resolve_binary


def codex_ci_alone_is_codex_in_bb_hook_and_ledger(r):
    top = mini(r, "codex-ci")
    answers = four_answers(r, top, {"CODEX_CI": "1"})
    expect(all(h == "codex" for h in answers.values()), "CODEX_CI alone: expected: codex in all four, found %s" % answers)
    # An old session's file must not decide the result for a model without the gpt prefix.
    (top / ".git/uak-harness").write_bytes(b"cursor\n")
    result = start(r, top, '{"session_id":"s-5","source":"startup","model":"example-1"}', CODEX_CI="1")
    got = state(top, "uak-harness")
    expect(result.returncode == 0 and got == "codex\n", "non-gpt model: expected: codex, found %r" % got)


def claudecode_still_wins(r):
    answers = four_answers(r, mini(r, "claude"), {"CODEX_CI": "1", "CLAUDECODE": "1"})
    expect(all(h == "claude-code" for h in answers.values()), "expected: claude-code in all four, found %s" % answers)


def codex_ci_yields_to_cursor_and_gemini(r):
    top = mini(r, "mixed")
    wrong = {}
    for marker in ("CURSOR_AGENT", "CURSOR_TRACE_ID", "CURSOR_VERSION", "GEMINI_CLI"):
        expected = "gemini-cli" if marker == "GEMINI_CLI" else "cursor"
        answers = four_answers(r, top, {"CODEX_CI": "1", marker: "1"})
        if any(value != expected for value in answers.values()):
            wrong[marker] = answers
    expect(not wrong, "CODEX_CI must yield to Cursor and Gemini in all four readers: %s" % wrong)


def an_explicit_harness_overrides_codex_ci(r):
    answers = four_answers(r, mini(r, "explicit"), {"CODEX_CI": "1", "UAK_HARNESS": "custom"})
    expect(all(value == "custom" for value in answers.values()), "explicit harness must win: %s" % answers)


def bb_keeps_the_digits_of_a_harness(r):
    top = mini(r, "recorded")
    (top / ".git/uak-harness").write_bytes(b"Agent_42-v1.7|\r\nignored\n")
    got = r.run([r.bash, ".uak/bin/bb", "harness"], cwd=top, env=quiet_env(CODEX_CI="")).stdout.strip()
    expect(got == "Agent_42-v1.7", "recorded harness: expected: Agent_42-v1.7, found %r" % got)


TESTS = [codex_ci_alone_is_codex_in_bb_hook_and_ledger, claudecode_still_wins,
         codex_ci_yields_to_cursor_and_gemini, an_explicit_harness_overrides_codex_ci, bb_keeps_the_digits_of_a_harness]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    args = parser.parse_args()
    failed = 0
    with tempfile.TemporaryDirectory(prefix="uak-codex-ci-") as tmp:
        os.environ["GIT_CONFIG_GLOBAL"] = os.devnull
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY"):
            runner.env.pop(key, None)
        for test in TESTS:
            try:
                test(runner)
                print("PASS %s" % test.__name__)
            except Exception as exc:  # noqa: BLE001
                failed += 1
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:1500]))
    print("CODEX_CI_HARNESS_RESULT %s failed=%d" % ("FAIL" if failed else "PASS", failed))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
