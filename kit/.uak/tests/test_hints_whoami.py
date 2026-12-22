#!/usr/bin/env python3
"""UAK-363: three commands seen in the 2026-12-15 harvest need directions, with the same error API."""
import argparse
import json
import tempfile
from pathlib import Path

from test_hack import Runner, expect, resolve_binary


def hint(f, command):
    err = f.hack(0, command, allowed=(2,)).stderr
    prefix = "ERROR: Unknown command: %s (uak help lists them)." % command
    expect(err.startswith(prefix), "the old words must stay first: " + err)
    result = json.loads(f.hack(0, "--json", command, allowed=(2,)).stdout)
    expect(result["code"] == "unknown-command" and result["result"] == "ERROR", str(result))
    return err[len(prefix):].strip()


def whoami_names_the_identity_sources(f):
    text = hint(f, "whoami")
    expect("shell" in text and "UAK_AGENT" in text and ".uak-env" in text and "worktree" in text,
           "Expected: UAK_AGENT in the shell and the worktree .uak-env, got %r" % text)
    expect("UAK_HUMAN" in text and "human" in text.lower(), "name the human identity: " + text)
    expect("bash .uak/bin/uak status" in text, "point at status: " + text)
    expect("agent-1" in f.hack(0, "status").stdout, "status must show the task holder")


def roles_names_register_reviewer(f):
    text = hint(f, "roles")
    expect("bash .uak/bin/uak register-reviewer NAME" in text and "human" in text.lower(),
           "Expected: a human can run register-reviewer NAME, got %r" % text)
    expect("roles/reviewers/" in text and "claims" in text, "locate the records on claims: " + text)
    expect("register-reviewer NAME" in f.hack(0, "register-reviewer", "--help").stdout,
           "check the command without granting a role")


def events_names_timeline(f):
    text = hint(f, "events")
    expect("bash .uak/bin/uak timeline ID" in text and "task" in text, "Expected: timeline ID for one task, got %r" % text)
    expect("bash .uak/bin/uak dash" in text and "team" in text, "show the team dashboard command: " + text)
    expect("HACK-001" in f.hack(0, "timeline", "HACK-001").stdout, "timeline must show the selected task")
    expect("DASH " in f.hack(0, "dash").stdout, "dash must report the generated page")


TESTS = [whoami_names_the_identity_sources, roles_names_register_reviewer, events_names_timeline]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    args = parser.parse_args()
    failed = 0
    with tempfile.TemporaryDirectory(prefix="uak hints-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        f = runner.fixture("identity-hints", count=1)
        f.claim(0, "HACK-001")
        for test in TESTS:
            try:
                test(f)
                print("PASS " + test.__name__)
            except Exception as exc:  # noqa: BLE001
                failed += 1
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:2500]))
    print("HINTS_WHOAMI_RESULT %s failed=%d" % ("FAIL" if failed else "PASS", failed))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
