#!/usr/bin/env python3
"""UAK-432: protect uncached input and report unread rollouts using only synthetic Codex homes."""
import argparse
import json
import os
import re
import tempfile
import time
from pathlib import Path

from test_codex_identity_measure import codex_home, mini, rollout, rows_by, tokens
from test_hack import Runner, expect, resolve_binary


def write_rollout(path, top, sid, totals, before_window=False):
    """The first measurement can be outside --since even when the file is new."""
    lines = rollout(top, sid, totals, model=sid)
    for i in range(-len(totals), 0):
        event = json.loads(lines[i])
        age = 4 * 86400 if before_window and i == -len(totals) else 60
        event["timestamp"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - age))
        lines[i] = json.dumps(event)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def cached_above_input_is_clamped(r):
    top = mini(r, "clamp")
    home, sessions = codex_home(r, "clamp")
    write_rollout(sessions / "rollout-normal.jsonl", top, "normal", [(45, 10, 2)])
    clean = tokens(r, top, home, "--json", "--by", "model")
    expect(not clean.stderr, "a normal session should need no note: " + clean.stderr)
    # Two bad readings and a copy of the file are one clamped session.
    for suffix in ("first", "copy"):
        write_rollout(sessions / ("rollout-" + suffix + ".jsonl"), top, "first", [(20, 30, 1), (40, 60, 6)])
    # A later valid reading supplies the totals, but it cannot erase an earlier clamp in this window.
    write_rollout(sessions / "rollout-recovered.jsonl", top, "recovered", [(20, 30, 1), (40, 30, 6)])
    # Each cumulative count is valid, but the window gained 15 cached tokens and only 5 input.
    write_rollout(sessions / "rollout-window.jsonl", top, "window", [(100, 30, 10), (105, 45, 12)], before_window=True)
    result = tokens(r, top, home, "--json", "--by", "model", "--since", "2")
    values = {key: (row["input"], row["cache_read"], row["output"], row["sessions"])
              for key, row in rows_by(result).items()}
    expected = {"normal": (35, 10, 2, 1), "first": (0, 40, 6, 1),
                "recovered": (10, 30, 6, 1), "window": (0, 5, 2, 1)}
    expect(values == expected, "Expected: uncached, cached, output and sessions %r, got %r" % (expected, values))
    expect(len(result.stderr.splitlines()) == 1 and re.search(r"\b3 Codex session.*clamp", result.stderr),
           "Expected: 3 distinct clamped sessions on stderr, got " + result.stderr)
    expect("not read" not in result.stderr, "no files were skipped: " + result.stderr)


def a_clamp_in_any_copy_counts_once(r):
    top = mini(r, "copies")
    home, sessions = codex_home(r, "copies")
    # A clean copy wins by total in either traversal order. A tie must also retain the warning.
    for sid, readings in (("smaller", [(20, 30, 1)]), ("tied", [(20, 30, 1), (40, 30, 6)])):
        write_rollout(sessions / ("rollout-" + sid + "-bad.jsonl"), top, sid, readings)
        write_rollout(sessions / ("rollout-" + sid + "-clean.jsonl"), top, sid, [(40, 30, 6)])
    result = tokens(r, top, home, "--json", "--by", "model", "--since", "2")
    values = {key: (row["input"], row["cache_read"], row["output"], row["sessions"])
              for key, row in rows_by(result).items()}
    expect(values == {"smaller": (10, 30, 6, 1), "tied": (10, 30, 6, 1)},
           "each session must keep the largest totals once: %r" % values)
    expect(re.search(r"\b2 Codex session.*clamp", result.stderr),
           "Expected: 2 clamped sessions across distinct copies, got %r" % result.stderr)


def skipped_codex_files_are_named(r):
    top = mini(r, "skipped")
    home = r.scratch / "skipped-home"
    archive = home / ".codex" / "archived_sessions"
    archive.mkdir(parents=True)
    write_rollout(archive / "rollout-private.jsonl", top, "archived", [(900, 800, 5)])
    archived = tokens(r, top, home, "--json")
    expect(rows_by(archived) == {} and "1 archived" in archived.stderr,
           "Expected: one archived file even without an active sessions folder, got " + archived.stderr)

    sessions = home / ".codex" / "sessions" / "nested"
    sessions.mkdir(parents=True)
    for directory in (archive, sessions):
        (directory / "rollout-private.jsonl.zst").write_bytes(b"unread")
        (directory / "other.jsonl.zst").write_bytes(b"not a rollout")
    write_rollout(sessions / "rollout-read.jsonl", top, "read", [(25, 5, 2)])
    result = tokens(r, top, home, "--json")
    row = rows_by(result)["main"]
    expect((row["input"], row["cache_read"], row["sessions"]) == (20, 5, 1), "only active JSONL counts: %r" % row)
    note = result.stderr.strip()
    expect(len(note.splitlines()) == 1 and "3 Codex" in note and "not read" in note and
           "1 compressed" in note and "2 archived" in note, "one reason per skipped file: " + note)
    expect("rollout-private" not in note and str(home) not in note, "the note must not expose paths: " + note)
    text = tokens(r, top, home)
    expect(text.stdout.splitlines().count(note) == 1 and not text.stderr, "one note in the human view: " + text.stdout)
    quiet = tokens(r, top, home, "--quiet")
    expect(not quiet.stdout and not quiet.stderr, "--quiet must stay silent")
    # Make the find -mtime -0 edge deterministic, even on a slow machine.
    future = time.time() + 2 * 86400
    for directory in (archive, sessions):
        os.utime(directory / "rollout-private.jsonl.zst", (future, future))
    empty = tokens(r, top, home, "--json", "--since", "0")
    expect(rows_by(empty) == {} and not empty.stderr, "an empty window must need no note: " + empty.stderr)


def a_symlinked_rollout_still_counts(r):
    top = mini(r, "linked")
    home, sessions = codex_home(r, "linked")
    target = home / "saved.jsonl"
    write_rollout(target, top, "linked", [(25, 5, 2)])
    (sessions / "rollout-linked.jsonl").symlink_to(target)
    result = tokens(r, top, home, "--json")
    rows = rows_by(result)
    expect("main" in rows and not result.stderr, "missing linked rollout: " + result.stdout + result.stderr)
    row = rows["main"]
    expect((row["input"], row["cache_read"], row["sessions"]) == (20, 5, 1),
           "a link to a regular rollout must count once: %r" % row)


TESTS = [cached_above_input_is_clamped, a_clamp_in_any_copy_counts_once, skipped_codex_files_are_named]
if os.name != "nt":  # Creating a symlink on Windows may require a privilege the runner does not have.
    TESTS.append(a_symlinked_rollout_still_counts)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append", choices=[test.__name__ for test in TESTS])
    args = parser.parse_args()
    failed = 0
    with tempfile.TemporaryDirectory(prefix="uak-codex-skipped-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR", "GIT_OBJECT_DIRECTORY"):
            runner.env.pop(key, None)
        for test in TESTS:
            if args.case and test.__name__ not in args.case:
                continue
            try:
                test(runner)
                print("PASS %s" % test.__name__)
            except Exception as exc:
                failed += 1
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:2000]))
    print("TOKENS_CODEX_SKIPPED_RESULT %s failed=%d" % ("FAIL" if failed else "PASS", failed))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
