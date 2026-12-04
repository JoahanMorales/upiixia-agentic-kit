#!/usr/bin/env python3
"""UAK-262: `tokens --publish` tells "no claims branch" from "could not reach the remote", and stops repeating.
Harvest 2026-12-03: 8 lines "no claims branch to publish to" in 5 repositories, written again at every Stop hook,
for any failure of `git ls-remote` (no network, no credentials). `ls-remote --exit-code` exits 2 for an absent ref and
128 for a remote it could not read. After a failure to reach, the quiet publish of the hooks waits 24 h (a stamp in
the git directory); a person's `tokens --publish` tries at once. Real git, local paths, no network."""
import argparse
import re
import sys
import tempfile
import time
from pathlib import Path

from test_hack import Runner, expect, resolve_binary
from test_tokens_coverage import env, machine_tokens, pending_text, remove_tree, spend, tokens, with_claims

DAY = 24 * 3600


def common_dir(r, f):
    return Path(r.g(f.clones[0], "rev-parse", "--path-format=absolute", "--git-common-dir").stdout.strip())


def point_origin(r, f, url):
    r.g(f.clones[0], "remote", "set-url", "origin", url)


def failures(common):
    """Times the failure was written: the black box folds an identical line into "(xN)", so count N."""
    total = 0
    for line in pending_text(common).splitlines():
        if "tokens publish failed" in line:
            again = re.search(r"\(x(\d+)\)", line)
            total += int(again.group(1)) if again else 1
    return total


def an_unreachable_remote_is_not_a_missing_branch(r):
    # (1) the remote exists and has no claims branch: ls-remote exits 2, nothing says "could not reach".
    f = with_claims(r, "tk-reach-absent")
    cfg = spend(r, f, "tk-reach-absent", 800000, 100000)
    r.g(f.remote, "update-ref", "-d", "refs/heads/claims")
    out = tokens(r, f, cfg, "--publish")
    text = out.stdout + out.stderr
    expect("could not reach" not in text, "an absent claims branch is not an unreachable remote: " + text)
    expect(common_dir(r, f).joinpath("uak-tokens.unreachable").exists() is False, "an absent branch leaves no back-off stamp")
    # (2) a path that does not exist, and (3) a folder that is not a repository (the remote refuses to be read).
    for label, url in (("missing", f.base / "does-not-exist.git"), ("refuses", f.base / "seed-not-a-repo")):
        if label == "refuses":
            Path(url).mkdir()
        point_origin(r, f, url)
        bad = tokens(r, f, cfg, "--publish")
        text = bad.stdout + bad.stderr
        expect("could not reach the remote" in text, "%s: says it could not reach: %s" % (label, text))
        expect("no claims branch" not in text, "%s: must not say the branch is missing: %s" % (label, text))
        expect(re.search(r"(fatal|error):|does not appear|not a git|does not exist", text), "%s: prints git's own error: %s" % (label, text))
    return "absent vs unreachable"


def a_failed_publish_backs_off_for_a_day(r):
    f = with_claims(r, "tk-backoff")
    cfg = spend(r, f, "tk-backoff", 800000, 100000)
    common = common_dir(r, f)
    stamp = common / "uak-tokens.unreachable"
    point_origin(r, f, f.base / "does-not-exist.git")
    expect(tokens(r, f, cfg, "--publish", "--quiet").returncode == 0, "a background publish never fails the caller")
    expect(stamp.exists(), "the failure to reach leaves a stamp in the git directory")
    expect(failures(common) == 1, "one black box line the first time: " + pending_text(common))
    expect("could not reach" in pending_text(common) and "no claims branch" not in pending_text(common),
           "the line says the remote could not be reached: " + pending_text(common))
    # The remote is back, but the hooks keep quiet for 24 h: no attempt, no new line, the stamp stays.
    point_origin(r, f, f.remote)
    tokens(r, f, cfg, "--publish", "--quiet")
    expect(machine_tokens(r, f) is None, "no attempt inside the 24 h")
    expect(failures(common) == 1 and stamp.exists(), "no new line inside the 24 h")
    # Still quiet and unreachable again inside the 24 h: nothing written either.
    point_origin(r, f, f.base / "does-not-exist.git")
    tokens(r, f, cfg, "--publish", "--quiet")
    expect(failures(common) == 1, "the same line is not written at every hook: " + pending_text(common))
    # After 25 h it tries again, and a success removes the stamp.
    stamp.write_text("%d\n" % (int(time.time()) - 25 * 3600), encoding="utf-8")
    point_origin(r, f, f.remote)
    tokens(r, f, cfg, "--publish", "--quiet")
    expect(machine_tokens(r, f) is not None, "after 24 h it publishes")
    expect(not stamp.exists(), "a published run clears the stamp")
    # Failing again after the window writes one new line and a fresh stamp.
    point_origin(r, f, f.base / "does-not-exist.git")
    tokens(r, f, cfg, "--publish", "--quiet")
    expect(failures(common) == 2 and stamp.exists(), "a new failure is recorded once more: " + pending_text(common))
    return "24 h back-off"


def a_person_publish_tries_at_once(r):
    f = with_claims(r, "tk-person")
    cfg = spend(r, f, "tk-person", 800000, 100000)
    common = common_dir(r, f)
    stamp = common / "uak-tokens.unreachable"
    stamp.write_text("%d\n" % int(time.time()), encoding="utf-8")  # a failure a moment ago
    out = tokens(r, f, cfg, "--publish")
    expect(out.returncode == 0 and "published to claims" in out.stdout, "a person's publish ignores the back-off: " + out.stdout + out.stderr)
    expect(machine_tokens(r, f) is not None, "it reached claims")
    expect(not stamp.exists(), "and clears the stamp")
    # Unreachable by a person: tried at once and says so, on screen.
    point_origin(r, f, f.base / "does-not-exist.git")
    stamp.write_text("%d\n" % int(time.time()), encoding="utf-8")
    bad = tokens(r, f, cfg, "--publish")
    expect("could not reach the remote" in bad.stdout + bad.stderr, "a person is told at once: " + bad.stdout + bad.stderr)
    return "tries at once"


TESTS = [an_unreachable_remote_is_not_a_missing_branch, a_failed_publish_backs_off_for_a_day, a_person_publish_tries_at_once]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    tmp = tempfile.mkdtemp(prefix="uak-tokens-reach-")
    results = []
    try:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        for test in [t for t in TESTS if not args.case or t.__name__ in args.case]:
            started = time.monotonic()
            try:
                note = test(runner)
                results.append((test.__name__, True, "%s, %.2fs" % (note, time.monotonic() - started)))
            except Exception as exc:  # noqa: BLE001
                results.append((test.__name__, False, str(exc)[:2500]))
    finally:
        remove_tree(tmp)
    for name, ok, info in results:
        print(("PASS " if ok else "FAIL ") + name + " (" + info + ")")
    passed = sum(1 for _, ok, _ in results if ok)
    print("TOKENS_PUBLISH_REACH_RESULT %s passed=%d failed=%d" % ("PASS" if passed == len(results) else "FAIL", passed, len(results) - passed))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
