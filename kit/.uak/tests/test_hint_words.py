#!/usr/bin/env python3
"""UAK-299: the hints offer what a person runs, and two sentences say what is true (review of UAK-263, UAK-264 and UAK-242).
`uak hook`, `uak cap` and `uak statusline` were answered "a script of its own", though only the harness calls them; `UAK` was
a script on a disk that ignores case; `merge ID --flag` kept a tail about `done --reviewer`; the usage line of `integrate`, `allow`,
`pr-sync` and `retire` ran on into the registry's description; the identity refusal said "as ?" for an accented letter (two bytes,
two ?); and `ASK_APPLIED` said each action is taken back by `--undo`, which takes back the last one. Only words change: the first
words, exit codes and UAK_CODE stay. Every command a hint prints is run here; what the person typed is never inside one."""
import argparse
import os
import stat
import tempfile
from pathlib import Path

from test_hack import Runner, expect, resolve_binary

HUMAN = {"UAK_HUMAN": "ana"}


def call(f, *args, env=None, cwd=None):
    e = {"UAK_AGENT": "agent-1", "UAK_NOW": "1000000", "UAK_REMOTE": "origin", "UAK_HUMAN": ""}
    e.update(env or {})
    return f.r.run([f.r.bash, ".uak/bin/uak", *args], cwd=cwd or f.worktrees[0], allowed=None, env=e)


def fail(f, *args, env=None):
    out = call(f, *args, env=env)
    expect(out.returncode == 2, "exit code 2 for %s, got %s: %s" % (args, out.returncode, out.stdout + out.stderr))
    return out.stderr


def run_hint(f, command):
    words = command.split()
    expect(words[0] == "bash" and words[1].startswith(".uak/bin/"), "a command of the kit: %r" % words)
    return f.r.run([f.r.bash] + words[1:], cwd=f.worktrees[0], allowed=None,
                   env={"UAK_AGENT": "agent-1", "UAK_NOW": "1000000", "UAK_REMOTE": "origin", "UAK_HUMAN": ""})


def a_harness_script_is_not_offered(r):
    f = r.fixture("hw-harness", count=1)
    for name in ("hook", "cap", "statusline", "uak-mcp"):
        for env in ({}, HUMAN):
            err = fail(f, name, env=env)
            expect(err.startswith("ERROR: Unknown command: %s (uak help lists them)." % name), "the old words first: " + err)
            expect("script of its own" not in err and "bash .uak/bin/%s" % name not in err, "%s is called by the harness: %s" % (name, err))
    # the ones a person runs are still offered, to a person and to an agent alike, and the command runs
    for name in ("wt", "smoke", "q", "guard", "secret-scan"):
        for env in ({}, HUMAN):
            err = fail(f, name, env=env)
            expect("%s is a script of its own, not a uak command: bash .uak/bin/%s " % (name, name) in err, "%s is offered: %s" % (name, err))
            expect("UAK_HUMAN" not in err, "no identity is offered: " + err)
    out = run_hint(f, "bash .uak/bin/wt")
    expect("Unknown command" not in out.stdout + out.stderr, "the offer runs: " + out.stdout + out.stderr)
    return "hook, cap, statusline, uak-mcp not offered; wt, smoke, q, guard, secret-scan offered"


def a_name_in_other_case_is_not_a_script(r):
    f = r.fixture("hw-case", count=1)
    # a disk that ignores case answers `-f .uak/bin/UAK` for the engine; the same entry here (a link) stands for it
    for name in ("UAK", "Uak", "uAK"):
        link = f.worktrees[0] / ".uak/bin" / name
        if not os.path.lexists(str(link)):  # on a disk that ignores case `UAK` IS the script `uak`: nothing to make
            os.symlink("uak", str(link))
        err = fail(f, name)
        expect("is a script" not in err and "bash .uak/bin/%s" % name not in err, "%s is the engine: %s" % (name, err))
    for name in ("WT", "Smoke", "Q"):
        err = fail(f, name)
        expect("is a script" not in err and "bash .uak/bin/%s" % name not in err, "%s is not the script's name: %s" % (name, err))
    expect("is a script of its own" in fail(f, "wt"), "the right case is still offered")
    return "UAK, Uak, uAK, WT, Smoke, Q"


def merge_has_no_reviewer_tail(r):
    f = r.fixture("hw-merge", count=1)
    for args in (("merge", "HACK-001", "--flag"), ("merge", "HACK-001", "word"), ("merge", "HACK-001", "--reviewr")):
        err = fail(f, *args)
        expect("ERROR: Unexpected argument: %s" % args[2] in err, "the old words first: " + err)
        if args[2] == "word":  # a bare word that could be an identity keeps the pointer test_cli_spelling_hints pins
            expect("goes to done: --reviewer word" in err, "a bare word keeps its pointer: " + err)
        else:
            expect("reviewer" not in err and "goes to done" not in err, "no tail about done for a flag: " + err)
        expect("merge takes only the task ID (bash .uak/bin/uak merge HACK-001)" in err, "the way on stays: " + err)
        out = run_hint(f, "bash .uak/bin/uak merge HACK-001")
        expect("Unexpected argument" not in out.stdout + out.stderr, "the hint is accepted: " + out.stdout + out.stderr)
    return "merge ID --flag, word, --reviewer"


def a_usage_line_ends_before_the_description(r):
    f = r.fixture("hw-usage", count=1)
    for cmd, usage in (("integrate", "integrate ID"), ("allow", "allow ID... --reason TEXT | allow --in-flight --reason TEXT"),
                       ("pr-sync", "pr-sync [ID]"), ("retire", "retire NAME...")):
        err = fail(f, cmd, "HACK-001", "--wat")
        expect("--wat is not a flag of %s; usage: %s (bash .uak/bin/uak %s --help prints it)." % (cmd, usage, cmd) in err,
               "%s: the usage ends where the description starts: %s" % (cmd, err))
        expect("   " not in err, "no run of spaces (the description is gone): " + err)
        out = run_hint(f, "bash .uak/bin/uak %s --help" % cmd)
        expect(out.returncode == 0 and out.stdout.startswith(usage), "the hint runs: " + out.stdout + out.stderr)
    err = fail(f, "claim", "HACK-001", "--agents", "a b")
    expect("usage: claim ID --branch BRANCH --worktree PATH" in err, "a usage line with no description is whole: " + err)
    return "integrate, allow, pr-sync, retire"


def the_identity_refusal_says_each_byte(r):
    f = r.fixture("hw-identity", count=1)
    # The bytes are made by bash itself (printf with octal escapes), never through the environment of the test's own process:
    # Windows hands that over as UTF-16 and MSYS re-encodes it, so an accent arrived as more than two bytes. And what bash
    # holds is counted by bash (tr and wc under LC_ALL=C), so the expected number of ? is what the kit was really given.
    script = ('export UAK_AGENT="$(printf "$HW_ESC")"; '
              'printf "HW_BAD=%s\\n" "$(printf %s "$UAK_AGENT" | LC_ALL=C tr -d "A-Za-z0-9 ._-" | LC_ALL=C wc -c)" >&2; '
              'exec "$BASH" .uak/bin/uak status')
    for esc, shown in (("caf\\303\\251", "caf??"), ("a\\377\\376b", "a??b"), ("\\351", "?")):
        out = r.run([r.bash, "-c", script], cwd=f.worktrees[0], allowed=None,
                    env={"HW_ESC": esc, "UAK_NOW": "1000000", "UAK_REMOTE": "origin", "UAK_HUMAN": ""})
        expect(out.returncode == 2, "exit code 2, got %s: %s" % (out.returncode, out.stdout + out.stderr))
        lines = out.stderr.splitlines()
        marks = [x for x in lines if x.startswith("HW_BAD=")]
        expect(len(marks) == 1, "bash counted the bytes: " + out.stderr)
        bad = int(marks[0][len("HW_BAD="):].strip())
        err = "".join(x + "\n" for x in lines if not x.startswith("HW_BAD="))
        expect(err.startswith("ERROR: Identity: use letters, digits, dot, dash or underscore. Refused:"), "the old words first: " + err)
        quoted = err.split('Refused: "', 1)[1].split('"', 1)[0]
        expect(quoted.count("?") == bad and bad >= 1, "each byte is one ? (bash held %d bad bytes): %s" % (bad, err))
        if os.name != "nt":  # the exact bytes are known only where nothing re-encodes them
            expect('Refused: "%s"' % shown in err, "each byte is one ?: " + err)
        expect("is shown as one ? (an accented letter is two bytes: ??)" in err and "as ?." not in err, "the sentence says each byte: " + err)
        expect(all(ord(c) < 128 for c in err.strip()), "plain ASCII whatever the bytes were: %r" % err)
    return "caf + 2 bytes, two bytes, one byte (counted by bash)"


def ask_applied_words_match_the_page(r):
    import shutil
    import test_dashboard_ask as ask
    for n, fragment in ((1, "ASK_APPLIED 1 action ·"), (3, "ASK_APPLIED 3 actions ·")):
        tmp = Path(tempfile.mkdtemp(prefix="uak-hw-ask-"))
        try:
            fx = ask.Ask(ROOT, tmp)
            try:
                acts = [["place", "queue", "L"], ["place", "merges", "M"], ["hide", "queue", "legend"]][:n]
                fx.tool.answer({"actions": acts, "spec": None})
                res = fx.ask("the review queue large, the last integrations, and no legend on the queue", "--yes")
                expect(res.returncode == 0, "applied: %r %r" % (res.stdout, res.stderr))
                line = [x for x in res.stdout.splitlines() if x.startswith("ASK_APPLIED")]
                expect(len(line) == 1, "one terminal line: %r" % res.stdout)
                expect(line[0] == fragment + " bash .uak/bin/uak dash ui --undo takes back the last action; run it again for the one before",
                       "the words of the setup server: %r" % line[0])
                expect("each" not in line[0], "no 'each': " + line[0])
            finally:
                fx.tool.close()
        finally:
            shutil.rmtree(str(tmp), ignore_errors=True)
    return "one action, three actions"


def what_was_typed_is_never_in_a_command(r):
    f = r.fixture("hw-untrusted", count=1)
    hostile = ["\x1b[31mred", "a\x07b", "line1\nline2", "x" * 10000, "$(touch /tmp/hw-pwned)", "`id`", "-" + "y" * 300, "--$(id)", "tab\there",
               "café", "a\r\nb"]
    for word in hostile:
        for cmd in ("heartbeat", "status", "merge"):
            args = (cmd, "HACK-001", word)
            err = fail(f, *args)
            err = "".join(x + "\n" for x in err.splitlines() if x.startswith("ERROR: Unexpected"))
            expect(err.startswith("ERROR: Unexpected argument: "), "the old words first: " + err[:200])
            expect(len(err) < 900, "bounded (%d) for %r" % (len(err), word[:20]))
            expect(all((c == "\n" or 32 <= ord(c) < 127) for c in err), "plain printable text only: %r" % err[:300])
            expect(err.count("\n") == 1, "one line: %r" % err[:300])
            for line in err.split("bash .uak/bin/uak")[1:]:
                head = line.split(")")[0]
                expect(not any(bad in head for bad in ("$", "`", "\x1b")), "typed bytes in a pasted command: %r" % head)
    err = fail(f, "heartbeat", "HACK-001", "x" * 10000)
    expect("Unexpected argument: " + "x" * 60 + "... (cut at 60) (quote" in err and "x" * 61 not in err, "cut at 60: " + err[:200])
    err = fail(f, "heartbeat", "HACK-001", "--" + "y" * 10000)
    expect("--" + "y" * 58 + "... (cut at 60). --" + "y" * 58 + "... (cut at 60) is not a flag of heartbeat" in err and "y" * 59 not in err, "a flag is cut too: " + err[:300])
    # a hint that is a command is run: the review hints take a SHA only when the word is one
    err = fail(f, "review", "HACK-001", "abcdef1234")
    expect("--sha abcdef1234 --verdict approve|reject" in err, "a SHA is the only typed word a command holds: " + err)
    err = fail(f, "review", "HACK-001", "abcdef1234" + "$(id)")
    expect("$(id)" not in err and "--sha" not in err, "a word that is not a SHA is not put in a command: " + err)
    expect(not Path("/tmp/hw-pwned").exists(), "nothing ran")
    # a clean word is shown as it was
    expect("Unexpected argument: word (quote multi-word values" in fail(f, "heartbeat", "HACK-001", "word"), "clean words are unchanged")
    return "ESC, BEL, newline, 10000 chars, $(), backticks, leading -, tab, accent, CR"


class Skip(Exception):
    pass


def no_process_is_added_on_the_error_path(r):
    f = r.fixture("hw-procs", count=1)
    shim = Path(tempfile.mkdtemp(prefix="uak-hw-shim-"))
    log = shim / "calls.log"
    log.write_bytes(b"")
    tools = ("awk", "grep", "head", "tr", "sed", "cat", "git", "cut", "sort", "wc", "date", "mktemp", "rm", "find", "uname", "ls", "basename", "dirname")
    # where each tool is, as bash sees it (a POSIX path on every system; Python's PATH walk finds no grep.exe)
    found = r.run([r.bash, "-c", 'for t in "$@"; do p=$(command -v "$t") && case $p in /*) printf "%s %s\\n" "$t" "$p";; esac; done',
                   "x", *tools], allowed=None).stdout
    real = dict(line.split(" ", 1) for line in found.splitlines() if " " in line)
    expect("grep" in real and "head" in real, "grep and head are on the PATH: %r" % found[:200])
    for tool, path in real.items():  # builtins only inside a shim: printf and exec; LF endings on every system
        w = shim / tool
        w.write_bytes(('#!/bin/sh\nprintf "%s\\n" >> "$HW_SHIM_LOG"\nexec "%s" "$@"\n' % (tool, path.strip())).encode("utf-8"))
        w.chmod(w.stat().st_mode | stat.S_IXUSR)
    env = {"HW_SHIM": shim.as_posix(), "HW_SHIM_LOG": log.as_posix()}
    # the shim directory leads PATH in the POSIX form (a D:/x entry is split at the colon by Git Bash)
    lead = 'PATH="$(cygpath -u "$HW_SHIM" 2>/dev/null || printf "%s" "$HW_SHIM"):$PATH"; '
    probe = r.run([r.bash, "-c", lead + 'command -v grep'], allowed=None, env=env).stdout.strip()
    if not probe.endswith("/grep") or "uak-hw-shim-" not in probe:
        if os.name == "nt":
            raise Skip("the stand-in tools are not found first on this PATH (grep is %r): processes cannot be counted here" % probe)
        raise AssertionError("the stand-in tools are not found first (grep is %r): a count of 0 would mean nothing" % probe)

    def count_fn(body, **extra):
        """The functions of hints.sh alone, in a bash whose PATH holds the shim: what the error path itself runs."""
        log.write_bytes(b"")
        script = (lead + 'die() { printf "%s\\n" "$*"; }; usage() { printf "%s\\n" "heartbeat ID   a description"; }; '
                  '. "$1/.uak/bin/lib/hints.sh"; UAK_BIN="$1/.uak/bin"; ' + body)
        res = r.run([r.bash, "-c", script, "x", str(f.worktrees[0])], cwd=f.worktrees[0], allowed=None,
                    env=dict(env, **extra))
        return len(log.read_text().split()), res.stdout

    # the functions of the hints alone (the dispatcher and the black box around them cost what they cost for any word)
    for word in ("word", "a\x07b\x1b[31m$(id)`x`\n" + "z" * 10000, "caf\u00e9"):
        n, out = count_fn('CMD=heartbeat; opt=$W; unexpected_arg', W=word)
        expect(n == 0, "a bare word is cleaned and cut with no process (%d): %r" % (n, out[:100]))
        n, out = count_fn('CMD=heartbeat; opt=-$W; unexpected_arg', W=word)
        expect(n == 2, "a flag costs the usage line's grep and head only (%d): %r" % (n, out[:100]))
        n, out = count_fn('CMD=merge; ID=HACK-001; opt=$W; unexpected_arg', W=word)
        expect(n == 0, "merge: no process (%d)" % n)
    for name in ("wt", "hook", "UAK", "zz$(id)", "x" * 10000):
        n, out = count_fn('CMD=$W; unknown_hint', W=name)
        expect(n <= 1, "an unknown name costs the one awk of the spelling hint (%d): %r" % (n, out[:100]))
    return "no process for a word, grep and head for a flag, one awk for a name; hostile words cost the same"


TESTS = [a_harness_script_is_not_offered, a_name_in_other_case_is_not_a_script, merge_has_no_reviewer_tail,
         a_usage_line_ends_before_the_description, the_identity_refusal_says_each_byte, ask_applied_words_match_the_page,
         what_was_typed_is_never_in_a_command, no_process_is_added_on_the_error_path]
ROOT = Path(__file__).resolve().parents[2]


def main():
    global ROOT
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=ROOT)
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    ROOT = args.package.resolve()
    for key in [k for k in os.environ if k.startswith("UAK_")]:
        del os.environ[key]
    failed = skipped = 0
    with tempfile.TemporaryDirectory(prefix="uak hint-words-") as tmp:
        runner = Runner(ROOT, Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        for test in [t for t in TESTS if not args.case or t.__name__ in args.case]:
            try:
                print("PASS %s (%s)" % (test.__name__, test(runner)), flush=True)
            except Skip as exc:
                skipped += 1
                print("SKIP %s (%s)" % (test.__name__, exc), flush=True)
            except Exception as exc:  # noqa: BLE001
                failed += 1
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:2500]), flush=True)
    print("HINT_WORDS_RESULT %s failed=%d skipped=%d" % ("PASS" if not failed else "FAIL", failed, skipped))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
