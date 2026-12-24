#!/usr/bin/env python3
"""UAK-436: compare the CLI's prose rows with the dispatcher, wt and up, outside the generated index."""
import argparse
import re
from pathlib import Path


def command_row(package, name):
    cli = (package / ".uak/docs/CLI.md").read_text(encoding="utf-8")
    commands = cli.split("\n## Commands\n", 1)[1].split("\n## ", 1)[0]
    rows = [line for line in commands.splitlines() if line.startswith(("| `" + name + " ", "| `" + name + "`"))]
    assert len(rows) == 1, "expected one %s row under ## Commands, found %d" % (name, len(rows))
    return rows[0]


def the_json_rows_match_the_block(package):
    uak = (package / ".uak/bin/uak").read_text(encoding="utf-8")
    block = uak.split("# uak-region:begin json-after-command", 1)[1].split("# uak-region:end json-after-command", 1)[0]
    case = re.search(r'^\s*case "\$1" in ([a-z|-]+)\)', block, re.M)
    assert case and '"${!#}" = --json' in block and "set -- --json" in block, "expected the final --json rewrite in uak"
    commands = set(case.group(1).split("|"))
    assert commands == {"next", "status", "digest"}, "check which CLI rows accept a trailing --json: %s" % commands
    for name in sorted(commands):
        row = command_row(package, name)
        for example in ("uak --json " + name, "uak " + name + " --json"):
            assert "`" + example + "`" in row, "missing equivalent form in the %s row: %s" % (name, example)
        assert "`--json` once" in row or "single `--json`" in row, "the %s row must say to pass --json just once" % name


def the_wt_row_names_its_subcommands(package):
    wt = (package / ".uak/bin/wt").read_text(encoding="utf-8")
    usage = re.search(r"^(wt review ID) \[(--[\w-]+) \[(--[\w-]+)\]\]", wt, re.M)
    assert usage, "expected the optional removal flags in the wt review usage"
    review, remove, drop = usage.groups()
    row = command_row(package, "wt")
    for name in ("new", "review"):
        assert re.search(r"^  %s\)" % name, wt, re.M), "wt no longer dispatches " + name
        assert "`wt %s ID`" % name in row, "the wt row needs wt %s ID" % name
    for flag in (remove, drop):
        assert flag + ")" in wt, "wt no longer parses " + flag
    assert "`%s %s [%s]`" % (review, remove, drop) in row, "the wt row must show how to remove a review checkout"
    assert "detached" in row and "commit" in row and "untracked files" in row, "explain what reviewers get and can discard"


def the_up_row_says_how_the_name_is_made(package):
    up = (package / ".uak/bin/up").read_text(encoding="utf-8")
    tr = re.search(r"^s=.*?uak-.*?\|\s*tr -c '([^']+)' '([^']+)'", up, re.M)
    assert tr and "LC_ALL=C" in up, "expected up to translate the bytes of its tmux session name"
    allowed, replacement = tr.groups()
    row = command_row(package, "up")
    assert "`uak-<repo>`" in row and "each byte outside `%s` becomes `%s`" % (allowed, replacement) in row, (
        "up uses tr -c %r %r for its session name" % (allowed, replacement))


TESTS = [the_json_rows_match_the_block, the_wt_row_names_its_subcommands, the_up_row_says_how_the_name_is_made]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    failed = 0
    for test in TESTS:
        if args.case and test.__name__ not in args.case:
            continue
        try:
            test(args.package)
            print("PASS " + test.__name__)
        except Exception as exc:  # noqa: BLE001
            failed += 1
            print("FAIL %s (%s: %s)" % (test.__name__, type(exc).__name__, exc))
    print("DOCS_V71_ROWS_RESULT %s failed=%d" % ("FAIL" if failed else "PASS", failed))
    return int(bool(failed))


if __name__ == "__main__":
    raise SystemExit(main())
