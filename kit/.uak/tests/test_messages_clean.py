#!/usr/bin/env python3
"""UAK-422: the persisted review message and the extension line use the same display policy."""
import argparse
import subprocess
import tempfile
from pathlib import Path

from test_hack import Runner, resolve_binary
from test_region_claims import rmtree
from test_review_merge import actor, fixture, judge, ready


def a_reject_note_reaches_the_inbox_cleaned(r):
    f = fixture(r, "clean-review", count=1)
    judge(f)
    tip = ready(f, 0, "HACK-001")
    actor(f, "judge", "review", "HACK-001", "--sha", tip, "--verdict", "reject",
          "--note", "keep café | a\x1b[31mred\x07 note\u202e here", now=1000021)
    rows = [line for line in f.show("inbox/log.md").split("\n") if " | reject | HACK-001 | " in line]
    assert len(rows) == 1, repr(rows)
    assert rows[0].endswith("Rejected SHA %s by judge · keep café / a?[31mred? note? here. "
                            "Fix, push, and rerun /uak-ship" % tip[:7]), repr(rows[0])


def extension(r, *entries):
    record = r.scratch / "task.md"
    record.write_bytes("".join("Extended: " + item + "\n" for item in entries).encode("utf-8"))
    cmd = 'set -eu; . "$UAK_BIN/lib/status.sh"; status_extended "$1"; printf "%s" "$EXT_LINE"'
    env = dict(r.env, UAK_BIN=(r.package / ".uak/bin").as_posix())
    out = subprocess.run([r.bash, "-c", cmd, "status", record.as_posix()], cwd=r.scratch,
                         env=env, capture_output=True, timeout=15)
    assert out.returncode == 0, repr(out.stderr)
    return out.stdout.decode("utf-8")


def bidi_and_line_separators_are_cleaned_in_the_extension_line(r):
    actual = extension(r, "a\u202e.py | na\u2028me | 1 | why\u2029now", "b.py | Zoë | 2 | déjà vu",
                       "é" * 121 + " | " + "n" * 61 + " | 3 | " + "w" * 161)
    expected = ("Paths extended by the author: a?.py (na?me: why?now); b.py (Zoë: déjà vu); "
                + "é" * 120 + "... (" + "n" * 60 + "...: " + "w" * 160 + "...)")
    assert actual == expected, repr(actual)


def an_empty_entry_prints_its_path(r):
    actual = extension(r, "a.py |  | 1 | ", "b.py | Sam | 2 | ", "c.py |  | 3 | owner asked")
    assert actual == "Paths extended by the author: a.py; b.py (Sam: ?); c.py (?: owner asked)", repr(actual)


TESTS = (a_reject_note_reaches_the_inbox_cleaned, bidi_and_line_separators_are_cleaned_in_the_extension_line,
         an_empty_entry_prints_its_path)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append", choices=[case.__name__ for case in TESTS])
    args = parser.parse_args()
    failed = 0
    tmp = tempfile.mkdtemp(prefix="uak-messages-clean-")
    try:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR", "GIT_OBJECT_DIRECTORY",
                    "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_NAMESPACE", "UAK_TASK", "UAK_MULTI_CLAIM"):
            runner.env.pop(key, None)
        runner.env["UAK_BASE"] = "main"
        for case in TESTS:
            if args.case and case.__name__ not in args.case:
                continue
            try:
                case(runner)
                print("PASS", case.__name__, flush=True)
            except Exception as exc:
                failed += 1
                print("FAIL %s: %s: %s" % (case.__name__, type(exc).__name__, ascii(str(exc))[:1800]), flush=True)
    finally:
        rmtree(tmp)
    print("MESSAGES_CLEAN_RESULT %s failed=%d" % ("FAIL" if failed else "PASS", failed))
    return int(bool(failed))


if __name__ == "__main__":
    raise SystemExit(main())
