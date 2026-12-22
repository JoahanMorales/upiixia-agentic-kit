#!/usr/bin/env python3
"""UAK-397: stale list diagnostics count files and keep a workflow annotation on one line."""
import argparse
import os
import runpy
import tempfile
from pathlib import Path

from test_kit_hashes_stale import LIST, SCRIPT, fixture, run, stale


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
        assert "2 missing files (of kit/a.txt: 2 versions, kit/b.txt: 1 version)" in text, text
        assert text.count("kit/a.txt") == 1 and "0 extra" in text, text

    # A list written on a CRLF checkout can carry that version after the file goes back to LF.
    assert run(root, []).returncode == 0
    a.write_bytes(b"alpha\n")
    with (root / LIST).open("a") as known:
        known.write("abcdef123456" + "0" * 28 + "\n")
    result = run(root, ["--check"])
    assert result.returncode == 1 and "0 missing" in result.stderr, result
    assert "2 extra" in result.stderr and "kit/a.txt" in result.stderr and "abcdef123456" in result.stderr, result.stderr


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
        for test in (missing_counts_files_not_hashes, esc_escapes_percent_first):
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
