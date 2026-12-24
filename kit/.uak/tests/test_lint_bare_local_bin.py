#!/usr/bin/env python3
"""UAK-430: scripts/kit_lint.py reads the shell scripts directly under kit/.uak/bin for bare locals too.
Why (follow-up 108): check_bare_local read lib/*.sh and uak-coordination only, while hook, guard, wt, up and others held
bare locals: under `set -u` a read of one stops the command. Those of today are listed by bare_local_bin_allowed (script,
name, how many), so a new one fails.
  a_new_bare_local_in_a_bin_script_fails  one bare `local` planted in a copy of a script is one finding, file and line: a new
                                   name, a name listed for another script, one more of a listed name, a script nobody listed;
                                   a Python script is not read; the word `declare` in a case pattern is no declaration
  todays_bin_locals_are_listed     the package has no finding; without the list there are findings, all of them in it
Run: python3 kit/.uak/tests/test_lint_bare_local_bin.py [--case NAME] [--package KIT]. No Git, no network: scratch folders only."""
import argparse
import re
import tempfile
from pathlib import Path

from test_hack import expect
from test_locals_other_libs import FOUND, copy_bin, load_lint, run_lint

BIN = "kit/.uak/bin/"
SKIPPED = "skipped (no kit source repository: scripts/ is not shipped)"
FUNCTION = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*\(\) *\{ *(#.*)?$")


def planted(lint, bin_dir, name, text):
    """The findings with `text` as the first line of the script's first function, and that line's number; the script is put back."""
    path = bin_dir / name
    keep = path.read_bytes()
    lines = keep.decode("utf-8").split("\n")
    at = next((i for i, x in enumerate(lines) if FUNCTION.match(x.rstrip("\r"))), None)
    expect(at is not None, "%s has a function to plant a line in" % name)
    lines.insert(at + 1, text + ("\r" if lines[at].endswith("\r") else ""))  # a Windows checkout has CRLF
    try:
        path.write_bytes("\n".join(lines).encode("utf-8"))
        return run_lint(lint, bin_dir)[0], at + 2
    finally:
        path.write_bytes(keep)


def only(got, where, name, what):
    expect(len(got) == 1 and got[0].startswith("%s%s · bare-local · `local %s` has no value" % (BIN, where, name)),
           "%s: one finding at %s expected: %r" % (what, where, got[:4]))


def a_new_bare_local_in_a_bin_script_fails(package):
    lint = load_lint()
    if lint is None:
        return SKIPPED
    expect(hasattr(lint, "bare_local_bin_allowed"), "scripts/kit_lint.py has bare_local_bin_allowed")
    with tempfile.TemporaryDirectory(prefix="uak-bare-bin-") as tmp:
        b = copy_bin(package, tmp, "planted")
        scripts = ("guard", "hook", "wt", "up", "doctor", "tokens")
        for name in scripts:
            got, line = planted(lint, b, name, "  local ok= brand_new")
            only(got, "%s:%d" % (name, line), "brand_new", "a new name in " + name)
        listed = lint.bare_local_bin_allowed()
        expect(("hook", "wtop") in listed and ("wt", "wtop") not in listed, "wtop is listed for hook alone: %r" % sorted(listed)[:5])
        got, line = planted(lint, b, "wt", "  local wtop")
        only(got, "wt:%d" % line, "wtop", "a name listed for hook, in wt")
        # One more of a listed name: any of them may be the new one, so the finding names every line.
        got, line = planted(lint, b, "map", "  local sha")
        m = re.search(r"\(one of the lines ([0-9, ]+) is new: 1 listed\)", got[0]) if len(got) == 1 else None
        expect(m and got[0].startswith(BIN + "map:") and str(line) in m.group(1).split(", ") and len(m.group(1).split(", ")) == 2,
               "a second sha in map, planted at line %d: %r" % (line, got[:4]))
        # Scripts nobody listed: a shell one is read, with CRLF or with no line that names a shell; a Python one is not.
        for body in (b"#!/usr/bin/env bash\nf() {\n  local x\n}\n", b"#!/bin/sh\r\nf() {\r\n  local x\r\n}\r\n", b"# sourced\nf() {\n  local x\n}\n"):
            (b / "zz-later").write_bytes(body)
            only(run_lint(lint, b)[0], "zz-later:3", "x", "a later script %r" % body[:12])
        (b / "zz-later").write_bytes(b"#!/usr/bin/env python3\nlocal x\n")
        expect(not run_lint(lint, b)[0], "a Python script is not read")
        # `declare` as a word of a case pattern declares nothing; as a command it is still refused.
        (b / "zz-later").write_bytes(b"#!/usr/bin/env bash\ncase $a in\n  b|declare|typeset) :;;\n  c | readonly ) :;;\nesac\n")
        got = run_lint(lint, b)[0]
        expect(not got, "declare in a case pattern: %r" % got)
        (b / "zz-later").write_bytes(b"#!/usr/bin/env bash\ncase $a in\n  b|declare) declare v;;\nesac\n")
        got = run_lint(lint, b)[0]
        expect(len(got) == 1 and got[0].startswith(BIN + "zz-later:3 · bare-local · cannot read: `declare`"), "declare v is refused: %r" % got)
    return "%d scripts; another script's name, one more of a listed name, a script not listed, case patterns" % len(scripts)


def todays_bin_locals_are_listed(package):
    lint = load_lint()
    if lint is None:
        return SKIPPED
    expect(hasattr(lint, "bare_local_bin_allowed"), "scripts/kit_lint.py has bare_local_bin_allowed")
    bin_dir = Path(package) / ".uak/bin"
    findings, _ = run_lint(lint, bin_dir)
    expect(not findings, "%d findings in the package: %r" % (len(findings), findings[:4]))
    keep = lint.bare_local_bin_allowed
    listed = keep()
    try:
        lint.bare_local_bin_allowed = dict
        findings, _ = run_lint(lint, bin_dir)
    finally:
        lint.bare_local_bin_allowed = keep
    have = set()
    for f in findings:
        m = FOUND.match(f)
        expect(m and "/" not in m.group(1)[len(BIN):], "a finding names a script directly under bin, line and name: %r" % f)
        have.add((m.group(1)[len(BIN):], m.group(3)))
    expect(have, "without the list today's bare locals are findings")
    expect(have <= set(listed), "found and not listed: %r" % sorted(have - set(listed)))
    gone = sorted({s for s, _ in listed if not (bin_dir / s).is_file()})
    expect(not gone, "listed scripts that do not exist: %r" % gone)
    return "%d names of %d scripts, all listed" % (len(have), len({s for s, _ in have}))


TESTS = [a_new_bare_local_in_a_bin_script_fails, todays_bin_locals_are_listed]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case")
    args = parser.parse_args()
    tests = [t for t in TESTS if not args.case or t.__name__ == args.case]
    failed = 0 if tests else 1
    for test in tests:
        try:
            print("PASS %s (%s)" % (test.__name__, test(args.package.resolve())))
        except Exception as exc:  # noqa: BLE001
            failed += 1
            print("FAIL %s (%s)" % (test.__name__, ascii(str(exc))[:2500]))
    print("LINT_BARE_LOCAL_BIN_RESULT %s failed=%d" % ("PASS" if not failed else "FAIL", failed))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
