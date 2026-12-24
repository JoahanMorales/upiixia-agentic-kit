#!/usr/bin/env python3
"""UAK-394: run the git log suggested by integrate_mutate in lib/done.sh against a real merge.
The task creates the file on its branch, so only the merge introduces it on main."""
import argparse
import re
import tempfile
import time
from pathlib import Path

from test_hack import Runner, resolve_binary
from test_integrate_outside import approve, commit_file, fx, integrate, seed, seed_pull
from test_integrate_outside_truth import refusal


def the_hint_lists_the_merge_only(r):
    f = fx(r, "hint-first-parent")
    f.claim(0, "HACK-001")
    work = f.worktrees[0]
    branch = []
    for version in ("draft", "final"):
        commit_file(r, work, "src/one.txt", version + "\n", "HACK-001: " + version)
        branch.append(r.g(work, "rev-parse", "HEAD").stdout.strip())
    r.g(work, "push", "-q", "origin", f.branches[0])
    f.hack(0, "done", "HACK-001", "--pr", "https://example.invalid/pull/1", "--evidence", "fixture", now=1000010)
    approve(r, f, "HACK-001", branch[-1])

    # Ask before the merge. Once the approved tip is an ancestor, integrate succeeds without a hint.
    out = integrate(f)
    line = refusal(out.stdout + out.stderr)
    hint = re.search(r"Changed again: uak integrate HACK-001 --integrated COMMIT, with COMMIT replaced by the commit "
                     r"of main that merged it \((git log --oneline (?:--first-parent )?origin/main -- src/one\.txt) "
                     r"lists it after a git fetch\); any identity runs it and the record credits the reviewer of the tip", line)
    assert out.returncode == 3 and hint, "missing integrate hint: " + line
    command = hint.group(1).split()

    seed_pull(r, f)
    seed(r, f, "merge", "-q", "--no-ff", "-m", "Merge HACK-001", "origin/" + f.branches[0])
    merge = seed(r, f, "rev-parse", "HEAD").stdout.strip()
    seed(r, f, "push", "-q", "origin", "main")
    reader = f.clones[1]
    r.g(reader, "fetch", "-q", "origin")
    lines = r.g(reader, *command[1:]).stdout.splitlines()
    listed = [r.g(reader, "rev-parse", row.split()[0]).stdout.strip() for row in lines]
    assert listed == [merge], "the hint must list only merge %s, excluding branch commits %s, got %s" % (merge[:7], branch, lines)
    assert "--first-parent" in command, hint.group(1)
    return "%s lists only %s" % (hint.group(1), merge[:7])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", choices=[the_hint_lists_the_merge_only.__name__])
    args = parser.parse_args()
    started = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="uak-hint-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        try:
            note = the_hint_lists_the_merge_only(runner)
        except Exception as exc:  # noqa: BLE001
            print("FAIL the_hint_lists_the_merge_only (%s: %s)" % (type(exc).__name__, str(exc)[:1500]))
            print("INTEGRATE_HINT_FIRST_PARENT_RESULT FAIL failed=1")
            return 1
    print("PASS the_hint_lists_the_merge_only (%s, %.2fs)" % (note, time.monotonic() - started))
    print("INTEGRATE_HINT_FIRST_PARENT_RESULT PASS failed=0")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
