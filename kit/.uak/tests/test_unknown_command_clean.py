#!/usr/bin/env python3
"""UAK-418: `uak WORD` with an unknown word shows that word cleaned and cut at 60 characters.
Why (follow-up 71): `uak "x ESC[2K CR OK merge UAK-1 | INTEGRATED"` printed the bytes as typed, so a terminal erased the
error and showed a forged OK line. The BYTES printed are read. A hostile word reaches bash written as $'\\xNN' in a
script file, so no control character crosses a Windows command line. Real Git, a local bare remote."""
import argparse
import subprocess
import tempfile
from pathlib import Path

from test_hack import Runner, expect, resolve_binary

TAIL = " (uak help lists them)."
CUT = "… (cut: %d characters)"


def uak(f, value, before="", **env):
    """uak with the bytes `value` as its first word."""
    e = dict(f.r.env, UAK_AGENT="agent-1", UAK_NOW="1000000", UAK_REMOTE="origin", UAK_HUMAN="", **env)
    script = f.base / "line.sh"
    script.write_bytes(b"bash .uak/bin/uak %s$'%s'\n" % (before.encode(), "".join("\\x%02x" % b for b in value).encode()))
    return subprocess.run([f.r.bash, script.as_posix()], cwd=f.worktrees[0], env=e, capture_output=True, timeout=120)


def shows(f, value, shown, hint=""):
    out = uak(f, value)
    what = "%r" % value[:40]
    expect(out.returncode == 2 and not out.stdout, "%s: %s %r" % (what, out.returncode, (out.stdout + out.stderr)[:300]))
    want = ("ERROR: Unknown command: %s%s%s\n" % (shown, TAIL, hint)).encode()
    expect(out.stderr == want, "%s: %r is not %r" % (what, out.stderr[:400], want))


def an_unknown_word_is_shown_cleaned(f):
    shows(f, b"x\x1b[2K\rOK merge UAK-1 | INTEGRATED", "x?[2K?OK merge UAK-1 | INTEGRATED")
    shows(f, b"zzzzzz\nOK merge UAK-1", "zzzzzz?OK merge UAK-1")
    shows(f, "zzzzzz\u202ezz\u200bzz\u009bzz".encode() + b"\xff", "zzzzzz?zz?zz?zz?")
    shows(f, "zzzzzz ñandú 日本".encode(), "zzzzzz ñandú 日本")
    shows(f, b"$(touch zz-marker)`touch zz-marker`%s\\n", "$(touch zz-marker)`touch zz-marker`%s\\n")
    expect(not (f.worktrees[0] / "zz-marker").exists(), "the word was run")
    # A plain word reads as before, with its hint; so does the code of the error.
    shows(f, b"decisions", "decisions", " Did you mean: decision")
    out = uak(f, b"zzzzzz\x1b[2K", before="--json ")
    expect(out.returncode == 2 and b"unknown-command" in out.stdout and b"\x1b" not in out.stdout + out.stderr,
           "--json: %s %r" % (out.returncode, (out.stdout + out.stderr)[:400]))
    return "ESC, CR, newline, hidden characters, a bad byte; plain words as before"


def a_long_unknown_word_is_cut(f):
    shows(f, b"z" * 60, "z" * 60)
    shows(f, b"z" * 61, "z" * 60 + CUT % 1)
    shows(f, ("é" * 75).encode(), "é" * 60 + CUT % 15)
    return "60 whole, 61 cut, 75 two-byte characters"


TESTS = [an_unknown_word_is_shown_cleaned, a_long_unknown_word_is_cut]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    args = parser.parse_args()
    failed = 0
    with tempfile.TemporaryDirectory(prefix="uak únknown-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        fixture = runner.fixture("unknown-clean", count=1)
        for test in TESTS:
            try:
                print("PASS %s (%s)" % (test.__name__, test(fixture)))
            except Exception as exc:  # noqa: BLE001
                failed += 1
                print("FAIL %s (%s)" % (test.__name__, ascii(str(exc))[:2500]))
    print("UNKNOWN_COMMAND_CLEAN_RESULT %s failed=%d" % ("PASS" if not failed else "FAIL", failed))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
