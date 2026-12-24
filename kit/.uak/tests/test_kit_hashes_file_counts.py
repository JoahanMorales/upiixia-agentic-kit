#!/usr/bin/env python3
"""UAK-397: stale list diagnostics count files and keep a workflow annotation on one line."""
import argparse
import os
import runpy
import subprocess
import tempfile
from pathlib import Path

from test_kit_hashes_stale import LIST, SCRIPT, fixture, git, run, stale


def missing_counts_files_not_hashes(tmp):
    # Force an LF blob in Git, then give just this file a second version on disk, even on Windows.
    root = fixture(tmp, "counts", {".gitattributes": "a.txt text eol=lf\n", "a.txt": "alpha\n", "b.txt": "bravo"})
    a = root / "kit/a.txt"
    a.write_bytes(b"alpha\n")
    assert run(root, []).returncode == 0
    stale(root, ["a.txt", "b.txt"], 0)
    a.write_bytes(b"alpha\r\n")
    result = run(root, ["--check"], ci=True)
    assert result.returncode == 1, result
    for text in (result.stderr, result.stdout):
        assert "2 files with missing versions, 3 missing hashes (of kit/a.txt: 2 versions, kit/b.txt: 1 version)" in text, text
        assert text.count("kit/a.txt") == 1 and "0 extra" in text, text

    # A list written on a CRLF checkout can carry that version after the file goes back to LF.
    assert run(root, []).returncode == 0
    a.write_bytes(b"alpha\n")
    with (root / LIST).open("a") as known:
        known.write("abcdef123456" + "0" * 28 + "\n")
    result = run(root, ["--check"])
    assert result.returncode == 1 and "0 missing" in result.stderr, result
    assert "2 extra" in result.stderr and "kit/a.txt" in result.stderr and "abcdef123456" in result.stderr, result.stderr


def identical_files_each_count(tmp):
    root = fixture(tmp, "shared", {"CLAUDE.md": "old", "nested/CLAUDE.md": "old"})
    paths = [root / "kit/CLAUDE.md", root / "kit/nested/CLAUDE.md"]
    for path in paths:
        path.write_bytes(b"shared\n")
    result = run(root, ["--check"], ci=True)
    assert result.returncode == 1, result
    for text in (result.stderr, result.stdout):
        assert "2 files with missing versions, 1 missing hash " in text, text
        assert "(of kit/CLAUDE.md: 1 version, kit/nested/CLAUDE.md: 1 version)" in text, text

    # The reverse lookup of a CRLF version from another checkout must also keep both owners.
    for path in paths:
        path.write_bytes(b"shared\r\n")
    assert run(root, []).returncode == 0
    for path in paths:
        path.write_bytes(b"shared\n")
    result = run(root, ["--check"])
    assert result.returncode == 1 and "2 extra (kit/CLAUDE.md: 1 version, kit/nested/CLAUDE.md: 1 version)" in result.stderr, result

    # A shared generated variant belongs to each input file too.
    assert run(root, []).returncode == 0
    for path in paths:
        path.write_bytes(b"@AGENTS.md\n")
    result = run(root, ["--check"])
    assert result.returncode == 1 and "2 files with missing versions, 2 missing hashes" in result.stderr, result
    assert "(of kit/CLAUDE.md: 2 versions, kit/nested/CLAUDE.md: 2 versions)" in result.stderr, result


def edited_non_ascii_name_is_listed(tmp):
    name = "雪.txt"  # Git quotes this path without ls-files -z, even on a filesystem that normalizes accents.
    root = fixture(tmp, "non-ascii", {name: "committed"})
    git(root, "config", "core.quotePath", "true")
    before = set((root / LIST).read_bytes().splitlines())
    edited = b"only in the working tree"
    (root / "kit" / name).write_bytes(edited)
    expected = subprocess.run(["git", "-C", str(root), "hash-object", "--stdin"], input=edited,
                              capture_output=True, check=True, timeout=60).stdout.strip()
    result = run(root, [])
    assert result.returncode == 0, result
    after = set((root / LIST).read_bytes().splitlines())
    assert expected not in before and after == before | {expected}, (before, after, expected)
    assert run(root, ["--check"]).returncode == 0


def esc_escapes_percent_first(tmp):
    esc = runpy.run_path(str(SCRIPT))["esc"]
    for raw, escaped in (("%", "%25"), ("\r", "%0D"), ("\n", "%0A"),
                         ("kit/%0A\r\n%0D", "kit/%250A%0D%0A%250D"), ("a,b:c", "a,b:c")):
        assert esc(raw) == escaped, (raw, esc(raw), escaped)
    if os.name != "nt":  # Windows file names cannot contain control characters.
        name = "a%0A\r\nb.txt"
        root = fixture(tmp, "annotation", {name: "a"})
        stale(root, [name], 0)
        result = run(root, ["--check"], ci=True)
        assert result.returncode == 1 and len(result.stdout.splitlines()) == 1, result
        assert "kit/a%250A%0D%0Ab.txt" in result.stdout, result.stdout
        assert len(result.stderr.splitlines()) == 1, result.stderr


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path)
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    failed = 0
    with tempfile.TemporaryDirectory(prefix="uak-hash-counts-") as tmp:
        for test in (missing_counts_files_not_hashes, identical_files_each_count,
                     edited_non_ascii_name_is_listed, esc_escapes_percent_first):
            if args.case and test.__name__ not in args.case:
                continue
            try:
                test(tmp)
                print("PASS " + test.__name__)
            except Exception as exc:
                failed += 1
                print(f"FAIL {test.__name__} ({type(exc).__name__}: {exc})")
    print("KIT_HASHES_FILE_COUNTS_RESULT " + ("FAIL" if failed else "PASS"))
    return int(bool(failed))


if __name__ == "__main__":
    raise SystemExit(main())
