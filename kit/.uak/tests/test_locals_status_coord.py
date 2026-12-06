#!/usr/bin/env python3
"""UAK-307: every name a `local` declares in status.sh, claim.sh, messages.sh and uak-coordination has a first value.
Why (2026-12-03, UAK-253): `local paths out shown= sim line` left `out` unset; the kit runs under `set -u`, so a path that read it
stopped with "out: unbound variable". The rule is the one of UAK-306: `local a= b=`, an array `=()`; a name whose unset state is
read on purpose goes in ALLOWED with the reason (none here: no `${x+..}`, `[ -v x ]` or `${x-..}` reads these names).
The test counts the bare names, and runs `msg_inbox_run` and `coord_participant` under `set -u` on their empty-input path
with the real files sourced. No Git, no network: a scratch folder only."""
import argparse
import re
import subprocess
import tempfile
import time
from pathlib import Path

from test_hack import expect, resolve_binary

FILES = ["lib/status.sh", "lib/claim.sh", "lib/messages.sh", "uak-coordination"]
ALLOWED = {}   # (file, name) -> reason; empty on purpose
NAME = re.compile(r"^[A-Za-z_][A-Za-z_0-9]*$")
START = re.compile(r"(?:^|[;&|{(]|\b(?:then|do|else)\b)\s*local\s+")


def bare_names(line):
    """The names a `local` on this line declares with no `=` (quotes, `$(..)` and `${..}` are skipped whole)."""
    found = []
    if line.lstrip().startswith("#"):
        return found
    m = START.search(line)
    if not m:
        return found
    i, n = m.end(), len(line)
    while i < n:
        while i < n and line[i] in " \t":
            i += 1
        if i >= n or line[i] in ";|&<>)":
            break
        j, quote, depth = i, None, 0
        while j < n:
            c = line[j]
            if quote:
                if c == "\\" and quote == '"':
                    j += 2
                    continue
                if c == quote:
                    quote = None
            elif c == "\\":
                j += 2
                continue
            elif c in "\"'":
                quote = c
            elif c == "(" and j > i and line[j - 1] == "=":   # an array value: rd=(a b)
                depth += 1
            elif c == "$" and j + 1 < n and line[j + 1] in "({":
                depth += 1
                j += 2
                continue
            elif depth and c in ")}":
                depth -= 1
            elif depth == 0 and c in " \t;|&<>)":
                break
            j += 1
        token = line[i:j]
        if NAME.match(token):
            found.append(token)
        i = j
    return found


def bare_locals(package):
    out = []
    for rel in FILES:
        path = Path(package) / ".uak" / "bin" / rel
        for number, line in enumerate(path.read_text(encoding="utf-8").split("\n"), 1):
            for name in bare_names(line):
                if (rel, name) not in ALLOWED:
                    out.append("%s:%d %s" % (rel, number, name))
    return out


def status_and_coordination_locals_have_values(package, bash):
    # The counter itself: it sees a bare name, an array, and leaves values and `;` tails alone.
    expect(bare_names("  local a b=1 c") == ["a", "c"], "the counter misses bare names: %r" % bare_names("  local a b=1 c"))
    expect(bare_names("  local x=$(f a b); y z") == [], "a command substitution is one word: %r" % bare_names("  local x=$(f a b); y z"))
    expect(bare_names("  local x; x=1") == ["x"], "a name before ; is bare")
    expect(bare_names("  local x=; y=2") == [], "a name with = has its value")
    expect(bare_names("  local rd=() q=\"a b\" r") == ["r"], "an array and a quoted value are values")
    expect(bare_names("  # local nothing here") == [], "a comment is not code")
    expect(bare_names("    if [ -n \"$x\" ]; then local late; fi") == ["late"], "a local after then is counted")
    bare = bare_locals(package)
    expect(not bare, "%d names declared by `local` with no value outside the allow-list: %s" % (len(bare), "; ".join(bare[:40])))
    return "no bare `local` name in %d files (allow-list: %d)" % (len(FILES), len(ALLOWED))


def run_set_u(package, bash, tmp, source, body):
    script = "set -u\n. \"$1/.uak/bin/%s\"\n%s\n" % (source, body)
    return subprocess.run([bash, "-c", script, "sh", str(package)], capture_output=True, text=True, timeout=60, cwd=str(tmp))


def inbox_and_participant_survive_set_u(package, bash):
    with tempfile.TemporaryDirectory(prefix="uak-locals-") as tmp:
        # msg_inbox_run, nothing unread: the empty-input path, with the helpers of core.sh replaced by plain ones.
        inbox = run_set_u(package, bash, tmp, "lib/messages.sh", r'''
say() { printf '%s\n' "$*"; }
fresh_state() { :; }
msg_select() { :; }
AGENT=judge MSG_MODE=unread MSG_ACK=no
msg_inbox_run; echo "rc=$?"
MSG_MODE=peek
msg_inbox_run; echo "rc=$?"''')
        expect("unbound" not in inbox.stderr and "INBOX judge: no new messages" in inbox.stdout and inbox.stdout.count("rc=0") == 2,
               "msg_inbox_run, no messages: " + inbox.stdout + inbox.stderr)
        # coord_participant: a command with no role, a review with no verdict, and a claim that is already listed.
        part = run_set_u(package, bash, tmp, "uak-coordination", r'''
coord_model=m AGENT=judge HUMAN= RECORD=rec REVIEW_VERDICT=
coord_bi_v=
coord_bi_read() { coord_bi_v=${COORD_V-}; }
coord_put() { echo "put $2 $3"; }
CMD=status; coord_participant; echo "none rc=$?"
CMD=review; coord_participant; echo "review rc=$?"
CMD=claim; coord_participant; echo "claim rc=$?"
COORD_V="author judge (m)"; CMD=claim; coord_participant; echo "again rc=$?"''')
        out = part.stdout
        expect("unbound" not in part.stderr and "none rc=0" in out and "review rc=0" in out and "claim rc=0" in out and "again rc=0" in out,
               "coord_participant: " + out + part.stderr)
        expect(out.count("put Participants author judge (m)") == 1, "one claim wrote one entry, the listed one wrote none: " + out)
    return "msg_inbox_run (unread, peek) and coord_participant (no role, no verdict, new, listed) run under set -u"


TESTS = [status_and_coordination_locals_have_values, inbox_and_participant_survive_set_u]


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
    print("LOCALS_STATUS_COORD_RESULT %s passed=%d failed=%d" % ("PASS" if passed == len(results) else "FAIL", passed, len(results) - passed))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
