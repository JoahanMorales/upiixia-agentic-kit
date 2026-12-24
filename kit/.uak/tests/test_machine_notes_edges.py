#!/usr/bin/env python3
"""UAK-393: each Verify part may name no tool, and the kit check must not open a planted pipe."""
import argparse
import os
import stat
import subprocess
import tempfile
import time
from pathlib import Path

from test_hack import Runner, expect, resolve_binary
from test_next_machine_notes import Box, GONE, NOW, PRE, lacking, offered
from test_next_kit_check_bounded import asks, claim_of


def none_inside_a_chain_is_named_as_on_main(r):
    for word in ("none", "manual", "n/a", "-", " NONE "):
        expect(not lacking(r, word), "A whole Verify of %r should name no tool" % word)
    for verify, expected in (("none && " + GONE + " x", "none " + GONE),
                             (GONE + " x || manual", GONE + " manual"),
                             ("none && true || manual", "none manual")):
        got = lacking(r, verify)
        expect(got == expected, "Expected %r for %r, got %r" % (expected, verify, got))
    return "whole Verify markers and command names in chains"


# Time the actual note apart from the cost of a Git transaction. No remote call here, even on a regression.
SOURCE = r'''
set -u
UAK_BIN=$1 ROOT=$2 NOW=$3
. "$UAK_BIN/lib/core.sh"
. "$UAK_BIN/lib/status.sh"
kit_latest_ask() { echo ask >> "$ROOT/asks"; }
'''


def notes(r, root, code, timeout):
    return r.run([r.bash, "-c", SOURCE + code, "notes", (r.package / ".uak/bin").as_posix(), root.as_posix(), str(NOW)],
                 cwd=root, timeout=timeout)


def plant(path):
    if hasattr(os, "mkfifo"):
        os.mkfifo(path)
    else:
        path.mkdir()  # Windows: exercise the same non-regular-file refusal with a directory.


def a_fifo_claim_never_blocks_next(r):
    root = r.scratch / "bounded"
    claim = root / ".git/uak-kit-latest.ask"
    claim.parent.mkdir(parents=True)
    plant(claim)
    start = time.monotonic()
    try:
        out = notes(r, root, "machine_notes kit; machine_notes kit", timeout=2)
    except subprocess.TimeoutExpired as exc:  # Runner has killed the whole process tree, including the blocked writer.
        raise AssertionError("machine_notes blocked on the non-regular claim for two seconds") from exc
    elapsed = time.monotonic() - start
    expect(elapsed < 2 and not out.stderr and len(out.stdout.splitlines()) == 1 and claim.name in out.stdout,
           "Expected: one quick note naming the claim, got %.3fs %s %s" % (elapsed, out.stdout, out.stderr))
    expect(not (root / "asks").exists(), "a planted claim cannot start a lookup")
    expect(stat.S_ISFIFO(claim.stat().st_mode) if hasattr(os, "mkfifo") else claim.is_dir(), "claim replaced")

    if claim.is_dir():
        claim.rmdir()
    else:
        claim.unlink()
    restored = notes(r, root, "machine_notes kit", timeout=5)
    expect(not restored.stderr and (root / "asks").read_text(encoding="utf-8").splitlines() == ["ask"],
           "the lookup should resume as soon as the obstruction is gone")

    # End to end in a second clone. Both Git remotes are local and the shim records every tag request.
    b = Box(r, "next-pipe", [("HACK-001", "P1", "true")])
    plant(claim_of(b))
    env = dict(b.env, UAK_AGENT="agent-1", UAK_NOW=str(NOW), UAK_REMOTE="origin")
    start = time.monotonic()
    result = r.run([r.bash, "-c", PRE + "exec bash .uak/bin/uak next --full", "next", b.bin.as_posix(), "--"],
                   cwd=b.f.worktrees[0], env=env, timeout=30)
    expect(offered(result) == ["HACK-001"] and result.stdout.count(claim.name) == 1,
           "next must offer the task and name the claim once: " + result.stdout + result.stderr)
    expect(asks(b) == 0, "next asked for tags despite the planted claim")
    kind = "FIFO" if hasattr(os, "mkfifo") else "directory"
    return "%s, notes %.3fs, full next %.3fs, no tag request" % (kind, elapsed, time.monotonic() - start)


def two_writers_make_one_claim(r):
    root = r.scratch / "writers"
    # A directory for the cache forces an 'off' claim. Each winner must announce it, and no cache
    # timestamp can let a second winner silently skip its work. This also detects a lost noclobber
    # when the two writers happen to run one after another after the barrier.
    (root / ".git/uak-kit-latest").mkdir(parents=True)
    out = notes(r, root, r'''
writer() {
  : > "$ROOT/ready-$1"
  while [ ! -f "$ROOT/ready-$2" ]; do sleep 0.02; done
  machine_notes kit
}
writer a b & a=$!
writer b a & b=$!
wait "$a" && wait "$b"
''', timeout=10)
    lines = out.stdout.splitlines()
    expect(len(lines) == 1 and "check for a newer kit is off" in lines[0] and not out.stderr,
           "Expected: exactly one writer won the claim, got %r %s" % (lines, out.stderr))
    expect((root / ".git/uak-kit-latest.ask").read_text(encoding="utf-8").splitlines() == ["%d off" % NOW],
           "the winning claim must survive the other writer")
    expect(not (root / "asks").exists(), "the disabled check must not start a lookup")
    return "two writers, one off claim"


TESTS = [none_inside_a_chain_is_named_as_on_main, a_fifo_claim_never_blocks_next, two_writers_make_one_claim]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append", choices=[t.__name__ for t in TESTS])
    args = parser.parse_args()
    failed = 0
    with tempfile.TemporaryDirectory(prefix="uak-machine-edges-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY",
                    "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_QUARANTINE_PATH", "UAK_TASK", "UAK_SESSION",
                    "UAK_MULTI_CLAIM", "UAK_KIT_PIN", "UAK_JSON_META"):
            runner.env.pop(key, None)
        runner.env["UAK_BASE"] = "main"
        for test in TESTS:
            if args.case and test.__name__ not in args.case:
                continue
            try:
                print("PASS %s (%s)" % (test.__name__, test(runner)))
            except Exception as exc:  # noqa: BLE001
                failed += 1
                print("FAIL %s (%s: %s)" % (test.__name__, type(exc).__name__, str(exc)[:1600]))
    print("MACHINE_NOTES_EDGES_RESULT %s failed=%d" % ("FAIL" if failed else "PASS", failed))
    return int(bool(failed))


if __name__ == "__main__":
    raise SystemExit(main())
