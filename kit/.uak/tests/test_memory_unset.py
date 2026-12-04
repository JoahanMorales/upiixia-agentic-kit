#!/usr/bin/env python3
"""UAK-253: `uak next` and `uak status` do not stop with "out: unbound variable", and a long lesson says its length.
Why (2026-12-03, read in the code): `local paths out shown= sim line` left `out` unset; a task with no Paths read it under
`set -u` (the kit runs with it). Bash 3.2 (macOS) stops there; the bash 5.1 of this machine stops too, so the test
runs the real functions of memory.sh with `bash -u` on any OS. No Git, no network: a scratch folder only."""
import argparse
import os
import subprocess
import tempfile
import time
from pathlib import Path

from test_hack import Runner, expect, resolve_binary
import test_review_merge as rm

LESSON = "- 1 | 1000000 | judge | HACK-009 | src/a.txt | a label that shifts with altitude was rejected, pin it\n"


def run_shell(package, bash, tmp, body, text=""):
    """The real memory.sh under `set -u`, with the few helpers the kit's core provides replaced by plain ones."""
    tx = Path(tmp) / "tx"
    (tx / "memory").mkdir(parents=True, exist_ok=True)
    (tx / "memory" / "LESSONS.md").write_text(LESSON, encoding="utf-8")
    script = r'''
set -u
say() { printf '%s\n' "$*"; }
die() { printf 'ERROR: %s\n' "$*" >&2; exit 2; }
one_line() { local t=$1; t=${t//$'\r'/ }; t=${t//$'\n'/ }; printf '%s' "$t"; }
task_field() { printf '%s\n' "${FAKE_PATHS:-}"; }
. "$1/.uak/bin/lib/memory.sh"
TX=$2/tx TXROOT=$2 BACKLOG=$2/TASKS.md NOW=1000100 AGENT=judge ID=
''' + body
    env = {**os.environ, "MEM_TEXT_IN": text, "FAKE_PATHS": ""}
    env.pop("UAK_NOW", None)
    return subprocess.run([bash, "-c", script, "sh", str(package), str(tmp)], capture_output=True, text=True, env=env, timeout=60)


def next_survives_a_task_without_paths_under_set_u(package, bash):
    with tempfile.TemporaryDirectory(prefix="uak-memory-unset-") as tmp:
        # A task with no Paths: `out` was never set.
        none = run_shell(package, bash, tmp, 'mem_for_task HACK-001; echo "rc=$?"')
        expect("unbound" not in none.stderr and "rc=0" in none.stdout, "no Paths: " + none.stdout + none.stderr)
        # A cached result (what a claim computed), empty and not empty.
        cached = run_shell(package, bash, tmp, 'MEM_CACHE_ID=HACK-001 MEM_CACHE_OUT=; mem_for_task HACK-001; echo "rc=$?"')
        expect("unbound" not in cached.stderr and "rc=0" in cached.stdout, "empty cache: " + cached.stdout + cached.stderr)
        shown = run_shell(package, bash, tmp,
                          'MEM_CACHE_ID=HACK-001 MEM_CACHE_OUT="  #1 · 1m ago · judge: pin it"; mem_for_task HACK-001; echo "rc=$?"')
        expect("unbound" not in shown.stderr and "Lessons for these paths" in shown.stdout and "pin it" in shown.stdout and "rc=0" in shown.stdout,
               "cache with a lesson: " + shown.stdout + shown.stderr)
        # A task with Paths and a lesson on them.
        withl = run_shell(package, bash, tmp, 'FAKE_PATHS=src/a.txt mem_for_task HACK-001; echo "rc=$?"')
        expect("unbound" not in withl.stderr and "#1" in withl.stdout and "pin it" in withl.stdout and "rc=0" in withl.stdout,
               "lessons: " + withl.stdout + withl.stderr)
        # `recall` and `learn` read their own locals too: the same shell, no unbound variable.
        learn = run_shell(package, bash, tmp, 'MEM_TEXT="a fact that bites here, do this instead"; learn_mutate; echo "rc=$? $MEM_DONE"')
        expect("unbound" not in learn.stderr and "rc=0" in learn.stdout, "learn: " + learn.stdout + learn.stderr)
    return "no unbound variable with no Paths, cached, empty cache, lessons, learn"


def a_long_lesson_says_its_length(package, bash):
    with tempfile.TemporaryDirectory(prefix="uak-memory-length-") as tmp:
        # 3 lines of 120 characters: the kit joins them with spaces (and `|` becomes `/`), 362 characters in all.
        text = "\n".join(c * 120 for c in "abc")
        body = 'MEM_TEXT=$(printf "%s" "$MEM_TEXT_IN"); learn_mutate; echo "rc=$?"'
        long = run_shell(package, bash, tmp, body, text)
        out = long.stdout + long.stderr
        expect(long.returncode == 2 and "300 characters or fewer" in out, "still refused: " + out)
        expect("362 characters" in out and "cut 62" in out, "it says the length sent and how many to cut: " + out)
        # The limit is unchanged: exactly 300 is accepted, 301 is not; 12 is the least.
        ok = run_shell(package, bash, tmp, body, "x" * 300)
        expect(ok.returncode == 0 and "rc=0" in ok.stdout, "300 is accepted: " + ok.stdout + ok.stderr)
        one = run_shell(package, bash, tmp, body, "y" * 301)
        expect(one.returncode == 2 and "301 characters" in one.stderr and "cut 1" in one.stderr, "301 is refused: " + one.stderr)
        short = run_shell(package, bash, tmp, body, "y" * 11)
        expect(short.returncode == 2 and "needs the fact itself" in short.stderr, "11 is refused: " + short.stderr)
        # The pipes the kit turns into slashes do not change the count.
        pipes = run_shell(package, bash, tmp, body, "|" * 305)
        expect("305 characters" in pipes.stderr and "cut 5" in pipes.stderr, "pipes: " + pipes.stderr)
    return "length and cut named; 300 and 12 unchanged"


def a_lesson_counts_characters_not_bytes(runner):
    """UAK-253 round 2: the kit runs under LC_ALL=C, where bash counts bytes: 200 x "é" said "400 characters", and a Spanish
    lesson got half the room the sentence promised. Through the real `uak learn` (which sets LC_ALL=C) on a scratch board."""
    f = rm.fixture(runner, "chars", count=1)

    def learn(text, now):
        return rm.actor(f, "judge", "learn", text, "--path", "src/value-1.txt", now=now, allowed=None)

    def lines():
        return [l for l in f.show("memory/LESSONS.md").splitlines() if l.startswith("- ")] if "memory/LESSONS.md" in f.files("memory/") else []

    ok = learn("\u00e9" * 300, 1000001)
    expect(ok.returncode == 0 and len(lines()) == 1 and "\u00e9" * 300 in f.show("memory/LESSONS.md"), "300 accented characters (600 bytes) are accepted: " + ok.stdout + ok.stderr)
    big = learn("\u00e9" * 301, 1000002)
    msg = big.stdout + big.stderr
    expect(big.returncode != 0 and "301 characters" in msg and "cut 1." in msg and "300 characters or fewer" in msg, "301 accented characters are refused with the count: " + msg)
    expect(len(lines()) == 1, "a refused lesson recorded nothing")
    emoji = learn("\U0001F600" * 301, 1000003)
    expect(emoji.returncode != 0 and "301 characters" in emoji.stdout + emoji.stderr and "cut 1." in emoji.stdout + emoji.stderr, "emoji: " + emoji.stdout + emoji.stderr)
    emoji_ok = learn("\U0001F600" * 300, 1000004)
    expect(emoji_ok.returncode == 0, "300 emoji are accepted: " + emoji_ok.stdout + emoji_ok.stderr)
    # Mixed, and the kit's own joining of lines: 150 "é" + newline + 150 "a" = 301 characters.
    mixed = learn("\u00e9" * 150 + "\n" + "a" * 150, 1000005)
    expect(mixed.returncode != 0 and "301 characters" in mixed.stdout + mixed.stderr, "lines joined, characters counted: " + mixed.stdout + mixed.stderr)
    # ASCII as before, and the least of 12.
    ascii_long = learn("x" * 301, 1000006)
    expect(ascii_long.returncode != 0 and "301 characters" in ascii_long.stdout + ascii_long.stderr, "ascii: " + ascii_long.stdout + ascii_long.stderr)
    expect(learn("x" * 300, 1000007).returncode == 0, "300 ascii are accepted")
    short = learn("\u00e9" * 11, 1000008)
    expect(short.returncode != 0 and "needs the fact itself" in short.stdout + short.stderr, "11 characters are too few: " + short.stdout + short.stderr)
    expect(learn("\u00e9" * 12, 1000009).returncode == 0, "12 accented characters (24 bytes) are enough")
    return "characters counted through uak under LC_ALL=C: 300 accepted, 301 refused with the count, emoji, joined lines"


def a_stored_lesson_is_shown_whole(runner):
    """UAK-253 round 2: mem_select cut each lesson at 300 BYTES (awk substr under LC_ALL=C): a lesson of 300 "é" showed 150,
    and a cut inside a UTF-8 sequence left an invalid byte. Through the real `uak recall` and `uak next`."""
    f = rm.fixture(runner, "whole", count=1)
    texts = ["\u00e9" * 300, "a" + "\u00e9" * 299, "\U0001F600" * 300, "\u00e9" * 100 + "\U0001F600" * 100 + "z" * 100]
    for n, text in enumerate(texts):
        ok = rm.actor(f, "judge", "learn", text, "--path", "src/value-1.txt", now=1000001 + n)
        expect(ok.returncode == 0, "stored: " + ok.stdout + ok.stderr)
    for name, args in (("recall", ["recall", "HACK-001"]), ("next", ["next"])):
        out = rm.actor(f, "judge", *args, now=1000020, allowed=None)
        got = out.stdout + out.stderr
        expect("\ufffd" not in got, name + ": a broken character in the output")
        for text in (texts if name == "recall" else texts[1:]):   # next shows the three newest per path
            expect(text in got, "%s shows the lesson whole (%d characters): %s" % (name, len(text), got[:300]))
    return "300 accented, mixed and emoji lessons shown whole by recall and next, no broken character"


TESTS = [next_survives_a_task_without_paths_under_set_u, a_long_lesson_says_its_length, a_lesson_counts_characters_not_bytes, a_stored_lesson_is_shown_whole]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    bash = resolve_binary("bash")
    results = []
    scratch = tempfile.TemporaryDirectory(prefix="uak memory unset ")
    runner = Runner(args.package.resolve(), Path(scratch.name), bash, resolve_binary("git"))
    for test in [t for t in TESTS if not args.case or t.__name__ in args.case]:
        started = time.monotonic()
        try:
            note = test(runner) if test in (a_lesson_counts_characters_not_bytes, a_stored_lesson_is_shown_whole) else test(args.package.resolve(), bash)
            results.append((test.__name__, True, "%s, %.2fs" % (note, time.monotonic() - started)))
        except Exception as exc:  # noqa: BLE001
            results.append((test.__name__, False, str(exc)[:2500]))
    scratch.cleanup()
    for name, ok, info in results:
        print(("PASS " if ok else "FAIL ") + name + " (" + info + ")")
    passed = sum(1 for _, ok, _ in results if ok)
    print("MEMORY_UNSET_RESULT %s passed=%d failed=%d" % ("PASS" if passed == len(results) else "FAIL", passed, len(results) - passed))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
