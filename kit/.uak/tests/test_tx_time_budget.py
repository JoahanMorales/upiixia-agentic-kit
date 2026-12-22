#!/usr/bin/env python3
"""UAK-441: a write to claims has a time budget. With 31 agents on five machines writing to one claims branch (the autopsy
of 2026-12-16), 25 commands were killed by their harness's time limit in the middle of a transaction and 11 gave up
after 30 attempts and 650 to 2,559 s each. The transaction now reads `UAK_TX_SECONDS` (default 100 under a harness, none
outside one, 0 = none) between attempts: when the time since the command began plus the last attempt would pass it, it
stops with exit 75, pushes nothing, and prints the command to run again; every RETRY line says the attempt and the
seconds.

Real git and a local bare remote. The stand-in for the other writers is the remote's own pre-receive hook: while a
`standin` file is in the remote, every push that reaches it finds claims moved one commit (the hook commits on the tip
the writer fetched), so the writer's push is refused as contention, exactly as when another agent pushed after its fetch.
One writer at a time, never a pool of processes. The time since the command began is bash's SECONDS, which bash takes
from the environment when it starts: SECONDS=N makes a command that began N seconds ago, so no case waits 100 s."""
import argparse
import os
import re
import tempfile
from pathlib import Path

from test_hack import Runner, expect, resolve_binary

HOOK = r'''#!/bin/sh
# pre-receive of the test's remote. Every push is counted (`pushes`). With `standin` here, claims moves one commit under
# the push (another writer won the race); with `slow` here (seconds), the push waits that long first.
cat > /dev/null
printf x >> "$GIT_DIR/pushes"
[ ! -f "$GIT_DIR/slow" ] || sleep "$(cat "$GIT_DIR/slow")"
[ -f "$GIT_DIR/standin" ] || exit 0
unset GIT_QUARANTINE_PATH GIT_OBJECT_DIRECTORY GIT_ALTERNATE_OBJECT_DIRECTORIES
GIT_AUTHOR_NAME=stand-in GIT_AUTHOR_EMAIL=stand-in@example.invalid GIT_COMMITTER_NAME=stand-in
GIT_COMMITTER_EMAIL=stand-in@example.invalid
export GIT_AUTHOR_NAME GIT_AUTHOR_EMAIL GIT_COMMITTER_NAME GIT_COMMITTER_EMAIL
tip=$(git rev-parse -q --verify refs/heads/claims) || exit 0
new=$(git commit-tree -p "$tip" -m "stand-in" "$tip^{tree}") || exit 1
git update-ref refs/heads/claims "$new" "$tip" || exit 1
exit 0
'''

AGAIN = "Run the same command again: "
LATER = re.compile(r"^RETRY-LATER claim HACK-001 \| (\d+) attempts? in (\d+) s, the claims branch moved under each one; "
                   r"nothing was written\. Run the same command again: (bash \.uak/bin/uak .*)$")
RETRY = re.compile(r"^RETRY claim HACK-001 \| attempt (\d+), (\d+) s \| remote contention; refetch and revalidate$")


def world(r, name):
    """A project with one task, its claims branch made by a first claim and release of HACK-002, the stand-in on."""
    f = r.fixture(name, count=1, paths={"HACK-001": "src/one.txt", "HACK-002": "src/two.txt"})
    f.claim(0, "HACK-002")
    f.hack(0, "release", "HACK-002")
    hook = f.remote / "hooks" / "pre-receive"
    hook.parent.mkdir(parents=True, exist_ok=True)
    hook.write_text(HOOK, encoding="utf-8", newline="\n")
    os.chmod(hook, 0o755)
    (f.remote / "standin").write_text("on\n", encoding="utf-8")
    f.tmp = f.base / "tmp"
    f.tmp.mkdir()
    return f


def claim_args(f, next_step="Write the first test"):
    return ["claim", "HACK-001", "--branch", f.branches[0], "--worktree", f.worktrees[0].as_posix(), "--next", next_step]


def run(r, f, args, **env):
    """One writer, alone. The harness variables are only the ones the case gives."""
    full = {"UAK_AGENT": "agent-1", "UAK_NOW": "1000000", "UAK_REMOTE": "origin", "UAK_HUMAN": "",
            "UAK_HARNESS": "", "CLAUDECODE": "", "UAK_TX_SECONDS": "", "UAK_MAX_ATTEMPTS": "",
            "TMPDIR": str(f.tmp)}
    full.update({k: str(v) for k, v in env.items()})
    return r.run([r.bash, ".uak/bin/uak", *args], cwd=f.worktrees[0], env=full, allowed=None, timeout=600)


def pushes(f):
    p = f.remote / "pushes"
    n = len(p.read_text(encoding="utf-8")) if p.is_file() else 0
    if p.is_file():
        p.unlink()
    return n


def later(out):
    lines = [l for l in out.stderr.splitlines() if l.startswith("RETRY-LATER")]
    expect(len(lines) == 1, "expected one RETRY-LATER line, got %r\n%s" % (lines, out.stderr[-3000:]))
    m = LATER.match(lines[0])
    expect(m is not None, "the RETRY-LATER line is not in the agreed words: %r" % lines[0])
    return int(m.group(1)), int(m.group(2)), m.group(3)


def retries(out):
    rows = [l for l in out.stderr.splitlines() if l.startswith("RETRY ")]
    parsed = [RETRY.match(l) for l in rows]
    expect(all(parsed), "a RETRY line without attempt and seconds: %r" % [l for l, m in zip(rows, parsed) if not m])
    return [(int(m.group(1)), int(m.group(2))) for m in parsed]


def claims_log(r, f):
    return r.g(f.remote, "log", "--format=%s", "claims").stdout.splitlines()


def a_budget_stops_between_attempts(r):
    f = world(r, "budget-stops")
    pushes(f)
    out = run(r, f, claim_args(f), UAK_HARNESS="test", UAK_TX_SECONDS=3)
    expect(out.returncode == 75, "a spent budget exits 75, got %d\n%s" % (out.returncode, out.stderr[-3000:]))
    n, s, _ = later(out)
    seen = retries(out)
    made = pushes(f)
    expect(n >= 1 and n == len(seen) == made, "N attempts = RETRY lines = pushes the remote saw: %d, %d, %d" % (n, len(seen), made))
    expect(n < 30, "the budget stopped it, not UAK_MAX_ATTEMPTS: %d attempts" % n)
    expect([a for a, _ in seen] == list(range(1, n + 1)), "attempts numbered 1..N: %r" % seen)
    # The stop comes before an attempt that would pass the budget: every attempt began inside it.
    starts = [0] + [t for _, t in seen[:-1]]
    expect(all(t <= 3 for t in starts), "an attempt began after the budget: %r" % seen)
    expect(s >= seen[-1][1], "the seconds of the stop count from the command's start: %d < %r" % (s, seen[-1]))
    # An attempt that started always finishes: one attempt longer than the whole budget is still made, once.
    (f.remote / "slow").write_text("2\n", encoding="utf-8")
    out = run(r, f, claim_args(f), UAK_HARNESS="test", UAK_TX_SECONDS=1)
    (f.remote / "slow").unlink()
    expect(out.returncode == 75, "a budget shorter than one attempt still stops with 75, got %d\n%s" % (out.returncode, out.stderr[-3000:]))
    n, s, _ = later(out)
    expect(n == 1 and pushes(f) == 1 and s >= 2, "one whole attempt (its push reached the remote), then the stop: %d attempts, %d s" % (n, s))
    # The last attempt's length counts: begun 94 s ago, a 4 s attempt ends near 98 s, and the next would pass 100.
    (f.remote / "slow").write_text("4\n", encoding="utf-8")
    out = run(r, f, claim_args(f), UAK_TX_SECONDS=100, SECONDS=94)
    (f.remote / "slow").unlink()
    n, s, _ = later(out)
    expect(out.returncode == 75 and n == 1 and pushes(f) == 1, "elapsed + last attempt past the budget: stop after 1, got %d attempts" % n)
    # Only the last attempt's length, not the whole time: begun 50 s ago, short attempts fit a 100 s budget.
    out = run(r, f, claim_args(f), UAK_TX_SECONDS=100, SECONDS=50, UAK_MAX_ATTEMPTS=3)
    expect(out.returncode == 1 and pushes(f) == 3 and "RETRY-LATER" not in out.stderr,
           "short attempts inside the budget run to UAK_MAX_ATTEMPTS: %d\n%s" % (out.returncode, out.stderr[-2000:]))
    return "stopped after %d attempt(s) at 3 s; a 2 s attempt under a 1 s budget made once" % made


def nothing_is_written_when_it_stops(r):
    f = world(r, "budget-nothing")
    before = claims_log(r, f)
    out = run(r, f, claim_args(f), UAK_HARNESS="test", UAK_TX_SECONDS=2)
    expect(out.returncode == 75, "expected the budget's stop, got %d\n%s" % (out.returncode, out.stderr[-3000:]))
    n, _, _ = later(out)
    after = claims_log(r, f)
    added = after[:len(after) - len(before)]
    expect(after[len(added):] == before and len(added) == n and set(added) == {"stand-in"},
           "claims gains only the stand-in's commits, one per attempt: %r" % added)
    files = r.g(f.remote, "ls-tree", "-r", "--name-only", "claims").stdout.splitlines()
    expect("claims/HACK-001.md" not in files and "tasks/HACK-001.md" not in files, "no record of HACK-001 on claims: %r" % files)
    left = sorted(p.name for p in f.tmp.iterdir() if p.name.startswith("hack."))
    expect(left == [], "the transaction's clones are removed: %r" % left)
    expect("OK claim" not in out.stdout, "no OK line: %r" % out.stdout[-500:])
    # The ledger records the stop as exit 75, code contention.
    ledger = (f.clones[0] / ".git" / "uak-ledger.pending").read_text(encoding="utf-8").splitlines()
    row = ledger[-1].split("\t") if ledger else []
    expect(row[1:5] == ["claim", "HACK-001", "75", "contention"], "the ledger row of the stop: %r" % row)
    return "%d stand-in commits, no record, no clone left" % n


def the_command_to_run_again_is_printed(r):
    f = world(r, "budget-again")
    tricky = "it's $HOME `id` \"two\"  spaces; a\\b \u00f1 end"
    args = claim_args(f, tricky)
    out = run(r, f, args, UAK_HARNESS="test", UAK_TX_SECONDS=1)
    expect(out.returncode == 75, "expected the budget's stop, got %d\n%s" % (out.returncode, out.stderr[-3000:]))
    _, _, again = later(out)
    expect(all(32 <= ord(c) < 127 for c in again), "the command is printable ASCII (every other byte as $'\\NNN'): %r" % again)
    expect(again.startswith("bash .uak/bin/uak claim HACK-001 --branch %s --worktree " % f.branches[0]),
           "the arguments as given, in order: %r" % again)
    # A character a terminal hides (a bidi control) in an argument: the command is not printed, and the line says so.
    hidden = run(r, f, claim_args(f, "fix \u202e it"), UAK_HARNESS="test", UAK_TX_SECONDS=1)
    expect(hidden.returncode == 75 and "\u202e" not in hidden.stderr, "stop, and no bidi control on the terminal: %d" % hidden.returncode)
    line = [l for l in hidden.stderr.splitlines() if l.startswith("RETRY-LATER")]
    expect(len(line) == 1 and line[0].endswith("nothing was written. Run the same command again, as you typed it (not printed "
                                               "here: an argument holds a character a terminal hides).") and "bash .uak" not in line[0],
           "the command is not printed when the cleaner would change an argument: %r" % line)
    (f.remote / "standin").unlink()
    # Run from a file, byte for byte: on Windows a command-line argument to bash.exe lost a backslash (CI run 49896943930).
    script = f.base / "again.sh"
    script.write_bytes((again + "\n").encode("utf-8"))
    rerun = r.run([r.bash, script.as_posix()], cwd=f.worktrees[0],
                  env={"UAK_AGENT": "agent-1", "UAK_NOW": "1000000", "UAK_REMOTE": "origin", "UAK_HUMAN": "",
                       "TMPDIR": str(f.tmp)}, allowed=None)
    expect(rerun.returncode == 0 and "OK claim HACK-001" in rerun.stdout,
           "the printed command, run as it is, claims: %d\n%s\n%s" % (rerun.returncode, rerun.stdout[-2000:], rerun.stderr[-2000:]))
    record = f.show("tasks/HACK-001.md") + f.show(f.worklog("HACK-001"))
    expect(tricky in record, "the --next value arrived byte for byte: %r" % record[-1500:])
    return "rerun claimed HACK-001 with the same --next; a bidi control keeps the command unprinted"


def retry_lines_say_attempt_and_seconds(r):
    f = world(r, "budget-retry")
    out = run(r, f, claim_args(f), UAK_MAX_ATTEMPTS=3, SECONDS=500)
    expect(out.returncode == 1 and "claims contention: 3 attempts" in out.stderr,
           "no budget outside a harness: UAK_MAX_ATTEMPTS ends it as before, got %d\n%s" % (out.returncode, out.stderr[-3000:]))
    seen = retries(out)
    expect([a for a, _ in seen] == [1, 2, 3], "one RETRY line per attempt, numbered: %r" % seen)
    expect(all(500 <= t < 560 for _, t in seen) and [t for _, t in seen] == sorted(t for _, t in seen),
           "the seconds since the command began (it began 500 s ago here), never going back: %r" % seen)
    return "RETRY lines %r" % seen


def no_budget_outside_a_harness(r):
    f = world(r, "budget-none")
    # The command began 200 s ago: past the default budget (100 s) of a harness at its first check.
    for name, env in (("UAK_HARNESS", {"UAK_HARNESS": "test"}), ("CLAUDECODE", {"CLAUDECODE": "1"}),
                      ("a Codex variable", {"CODEX_THREAD_ID": "t-1"})):
        out = run(r, f, claim_args(f), SECONDS=200, UAK_MAX_ATTEMPTS=3, **env)
        expect(out.returncode == 75, "%s set: the default budget of 100 s stops it, got %d\n%s" % (name, out.returncode, out.stderr[-3000:]))
        n, s, _ = later(out)
        expect(n == 1 and pushes(f) == 1 and s >= 200, "%s: one attempt, then the stop: %d attempts in %d s" % (name, n, s))
    for name, env in (("no harness", {}), ("UAK_TX_SECONDS=0", {"UAK_HARNESS": "test", "UAK_TX_SECONDS": 0})):
        out = run(r, f, claim_args(f), SECONDS=200, UAK_MAX_ATTEMPTS=3, **env)
        expect(out.returncode == 1 and "claims contention: 3 attempts" in out.stderr and "RETRY-LATER" not in out.stderr,
               "%s: no budget, UAK_MAX_ATTEMPTS ends it, got %d\n%s" % (name, out.returncode, out.stderr[-3000:]))
        expect(pushes(f) == 3, "%s: three attempts" % name)
    # A budget in a form the shell would misread is refused before any attempt; leading zeros are decimal.
    out = run(r, f, claim_args(f), UAK_HARNESS="test", UAK_TX_SECONDS="1x", UAK_MAX_ATTEMPTS=2)
    expect(out.returncode == 2 and "UAK_TX_SECONDS" in out.stderr and pushes(f) == 0,
           "a budget that is not whole seconds is an error, nothing tried: %d\n%s" % (out.returncode, out.stderr[-2000:]))
    out = run(r, f, claim_args(f), SECONDS=200, UAK_TX_SECONDS="0300", UAK_MAX_ATTEMPTS=2)
    expect(out.returncode == 1 and pushes(f) == 2, "0300 is 300 s, not 192: %d\n%s" % (out.returncode, out.stderr[-2000:]))
    return "harness 100 s, none outside, 0 = none"


TESTS = [a_budget_stops_between_attempts, nothing_is_written_when_it_stops, the_command_to_run_again_is_printed,
         retry_lines_say_attempt_and_seconds, no_budget_outside_a_harness]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case")
    args = parser.parse_args()
    ok_all = True
    with tempfile.TemporaryDirectory(prefix="uak-tx-budget-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        for test in TESTS:
            if args.case and test.__name__ != args.case:
                continue
            try:
                print("PASS %s (%s)" % (test.__name__, test(runner)))
            except Exception as exc:  # noqa: BLE001
                ok_all = False
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:3000]))
    print("TX_TIME_BUDGET_RESULT " + ("PASS" if ok_all else "FAIL"))
    return 0 if ok_all else 1


if __name__ == "__main__":
    raise SystemExit(main())
