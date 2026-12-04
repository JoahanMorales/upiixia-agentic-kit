#!/usr/bin/env python3
"""UAK-300: what `uak next`, `uak recall` and `recall --similar` READ from a lesson is cut at 1,000 characters.
Why (review of UAK-253, 2026-12-03): `learn` holds a lesson to 300 characters, but a line planted by hand in LESSONS.md on the
claims branch (5,000 characters, written outside `uak learn`) was printed whole by every `uak next` for its paths. The kit runs
under LC_ALL=C, where awk's substr counts bytes: the cut walks UTF-8 characters. Lessons are data written by other agents:
a control character or an escape sequence planted in one is shown as `?`. No Git, no network: the real memory.sh in a scratch folder."""
import argparse
import os
import subprocess
import tempfile
import time
from pathlib import Path

from test_hack import expect, resolve_binary

HEAD = b"# Lessons\n\n"


def line(n, text, who=b"judge", task=b"HACK-009", paths=b"src/a.txt"):
    return b"- %d | 1000000 | %s | %s | %s | " % (n, who, task, paths) + text + b"\n"


def run_shell(package, bash, tmp, lessons, body):
    """The real memory.sh under `set -u` and LC_ALL=C (as the kit runs it), the few helpers of the core replaced by plain ones."""
    tx = Path(tmp) / "tx"
    (tx / "memory").mkdir(parents=True, exist_ok=True)
    (tx / "memory" / "LESSONS.md").write_bytes(HEAD + b"".join(lessons))
    script = r'''
set -u
say() { printf '%s\n' "$*"; }
die() { printf 'ERROR: %s\n' "$*" >&2; exit 2; }
one_line() { printf '%s' "$1"; }
task_field() { :; }
. "$1/.uak/bin/lib/memory.sh"
TX=$2/tx TXROOT=$2 BACKLOG=$2/TASKS.md NOW=1000100 AGENT=judge ID=
''' + body
    env = {**os.environ, "LC_ALL": "C"}
    env.pop("UAK_NOW", None)
    return subprocess.run([bash, "-c", script, "sh", str(package), str(tmp)], capture_output=True, env=env, timeout=60)


def strict(out):
    try:
        return out.decode("utf-8")  # strict: a broken sequence raises
    except UnicodeDecodeError as exc:
        raise AssertionError("the output is not valid UTF-8: %s" % exc)


def select(package, bash, lessons):
    with tempfile.TemporaryDirectory(prefix="uak-read-cap-") as tmp:
        r = run_shell(package, bash, tmp, lessons, 'mem_select "src/a.txt" 20; echo "rc=$?" >&2')
        expect(r.returncode == 0 and b"rc=0" in r.stderr, "mem_select ran: " + r.stderr.decode("utf-8", "replace"))
        return strict(r.stdout)


def similar(package, bash, lessons, q="alpha beta gamma"):
    with tempfile.TemporaryDirectory(prefix="uak-read-cap-") as tmp:
        r = run_shell(package, bash, tmp, lessons, 'mem_similar "$1" 3 ""'.replace("$1", "'%s'" % q))
        expect(r.returncode == 0, "mem_similar ran: " + r.stderr.decode("utf-8", "replace"))
        return strict(r.stdout)


def a_planted_long_lesson_is_cut_when_read(package, bash):
    # 5,000 ASCII characters planted by hand: 1,000 shown, the rest counted.
    out = select(package, bash, [line(1, b"x" * 5000)])
    expect("x" * 1000 in out and "x" * 1001 not in out, "1,000 characters shown, no more: %d bytes" % len(out))
    expect(out.rstrip().endswith("… (cut: 4000 characters)"), "it says it was cut and by how much: " + out[-80:])
    expect(len(out) < 1200, "the output is bounded: %d" % len(out))
    # Exactly 1,000 and 1,001.
    expect("(cut" not in select(package, bash, [line(1, b"y" * 1000)]), "1,000 characters print whole, nothing said")
    one = select(package, bash, [line(1, b"y" * 1001)])
    expect(one.rstrip().endswith("(cut: 1 characters)") and "y" * 1000 in one, "1,001: " + one[-60:])
    # Three such lines (the 16 kB of the review) are now about 3 kB.
    three = select(package, bash, [line(n, b"z" * 5000, paths=b"src/a.txt") for n in (1, 2, 3)])
    expect(len(three) < 3600, "three planted lines: %d bytes" % len(three))
    # The same in `recall --similar` (each hit is one line, bounded; the cut says how much is not shown).
    sim = similar(package, bash, [line(1, b"alpha beta gamma " + b"w" * 5000)])
    expect("alpha beta gamma" in sim and "w" * 1001 not in sim and len(sim) < 1200, "similar bounded: %d" % len(sim))
    expect("(cut: " in sim and "characters)" in sim and "w" * 168 not in sim, "similar says it was cut, at 167 characters as before: " + sim[-120:])
    # The text before the cut still reads as before.
    expect("#1 ·" in out and ": " + "x" * 10 in out, "the line keeps its shape: " + out[:60])
    # Lessons of 300 characters or fewer print as before, whole.
    short = select(package, bash, [line(1, b"a short lesson, pin it")])
    expect(short == "  #1 · 1m ago · judge · HACK-009: a short lesson, pin it\n", "short lesson unchanged: " + repr(short))
    # What a hand can plant besides length: an escape sequence, a bell, a tab: shown as text, never sent to the terminal.
    evil = select(package, bash, [line(1, b"before \x1b]0;pwned\x07 \x1b[2J after\ttab \x9b done")])
    expect("\x1b" not in evil and "\x07" not in evil and "\x9b" not in evil and "\x7f" not in evil, "no control character reaches the terminal: " + repr(evil))
    expect("before ?]0;pwned? ?[2J after tab" in evil, "controls become ?, tabs a space: " + repr(evil))
    ctl = select(package, bash, [line(1, b"a" * 10 + b"\x7f" + "\u009b\u0085".encode() + b"z")])
    expect("\x7f" not in ctl and "\u009b" not in ctl and "\u0085" not in ctl and "aaaaaaaaaa???z" in ctl, "DEL and C1 controls: " + repr(ctl))
    return "5,000 characters cut to 1,000 with the count, 1,000 whole, three lines bounded, similar cut, controls shown as ?"


def the_cut_keeps_whole_letters(package, bash):
    # 300 accented characters (600 bytes) and 300 emoji (1,200 bytes) are shown WHOLE: they are under 1,000 characters.
    for text in ("é" * 300, "\U0001F600" * 300, "é" * 100 + "\U0001F600" * 100 + "z" * 100):
        out = select(package, bash, [line(1, text.encode())])
        expect(text in out and "(cut" not in out, "%d characters shown whole" % len(text))
    # The cut falls inside no letter, at every width and position.
    for unit, name in (("é", "2 bytes"), ("€", "3 bytes"), ("\U0001F600", "4 bytes")):
        for pad in range(4):
            text = "a" * pad + unit * 1500
            out = select(package, bash, [line(1, text.encode())])   # strict decode inside: valid UTF-8
            kept = out.split(": ", 1)[1].split("… (cut")[0]
            expect(kept == text[:1000], "%s, pad %d: exactly 1,000 characters kept (%d)" % (name, pad, len(kept)))
            expect(out.rstrip().endswith("(cut: %d characters)" % (len(text) - 1000)), "%s, pad %d: the count: %s" % (name, pad, out[-50:]))
    # Bytes that are not text: shown as \xNN (as UAK-241 shows them), the cut still valid UTF-8, the terminal safe.
    raw = b"ab\xff\xc3(\xed\xa0\x80\xf8\x88\x80\x80\x80" + "é".encode() * 1200
    out = select(package, bash, [line(1, raw)])
    expect("ab\\xFF\\xC3(\\xED\\xA0\\x80\\xF8\\x88\\x80\\x80\\x80é" in out, "bytes that are not UTF-8 are written \\xNN: " + out[:80])
    expect("(cut: " in out and "�" not in out, "cut and valid: " + out[-60:])
    # A planted line is shown cut by `similar` at a letter too (the old cut was 167 BYTES).
    sim = similar(package, bash, [line(1, b"alpha beta gamma " + "é".encode() * 400)])
    expect("alpha beta gamma" in sim and "�" not in sim and "\u00e9" * 150 + "..." in sim and "\u00e9" * 151 not in sim, "similar cuts at the 167th character: " + sim[:120])
    sim2 = similar(package, bash, [line(1, b"alpha beta gamma " + "\U0001F600".encode() * 5000)])
    expect("(cut: " in sim2 and len(sim2) < 1200, "similar, emoji: %d" % len(sim2))
    # The agent and task fields of a planted line are data too.
    odd = select(package, bash, [line(1, b"fact that bites here", who=b"ev\x1b[31mil", task=b"T\x07")])
    expect("\x1b" not in odd and "\x07" not in odd and "ev?[31mil" in odd, "who and task cleaned: " + repr(odd))
    return "300 accented and 300 emoji whole; cut at 1,000 characters for 2, 3 and 4 byte letters; raw bytes written \\xNN; valid UTF-8"


TESTS = [a_planted_long_lesson_is_cut_when_read, the_cut_keeps_whole_letters]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    bash = resolve_binary("bash")
    results = []
    for test in [t for t in TESTS if not args.case or t.__name__ in args.case]:
        started = time.monotonic()
        try:
            note = test(args.package.resolve(), bash)
            results.append((test.__name__, True, "%s, %.2fs" % (note, time.monotonic() - started)))
        except Exception as exc:  # noqa: BLE001
            results.append((test.__name__, False, str(exc)[:2500]))
    for name, ok, info in results:
        print(("PASS " if ok else "FAIL ") + name + " (" + info + ")")
    passed = sum(1 for _, ok, _ in results if ok)
    print("LESSON_READ_CAP_RESULT %s passed=%d failed=%d" % ("PASS" if passed == len(results) else "FAIL", passed, len(results) - passed))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
