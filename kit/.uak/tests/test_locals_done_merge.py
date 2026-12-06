#!/usr/bin/env python3
"""UAK-306: every name a `local` declares in done.sh and review-merge.sh has a first value.
Why (2026-12-03, UAK-253): `local paths out shown= sim line` left `out` unset; the kit runs under `set -u`, so a path that read
it stopped with "out: unbound variable". The rule is the one of UAK-307 (status.sh and others): `local a= b=`, an array `=()`.
A name whose unset state is read on purpose goes in ALLOWED with the reason; none here: no `${x+..}`, `${x-..}` or `[ -v x ]`
reads a name these files declare local (the kit's reads are `${x:-..}` and `${x:+..}`, which treat unset and empty alike).
The reader understands `local NAME`, `local NAME=VALUE` (quotes, `$(..)`, `${..}`, `name=(..)` skipped whole), after `;`, `&&`,
`||`, `{`, `(`, `then`, `do`, `else`. It does NOT understand, and FAILS LOUDLY on instead of skipping: an option (`local -r`, `-a`,
`-i`, `-x`), a token that is neither NAME nor NAME=VALUE (`local $x`, `local a[0]=1`), a `local` line ending in a backslash, a
`local` in code position the reader does not start from, and `declare`/`typeset`/`readonly` (other than `typeset -f`, which tests
that a function exists). Names set by `read`, `printf -v`, `for`, `getopts`, `mapfile` need no check: the rule is about
declaration, and such a name still gets its `=` here. The test also runs `rm_train_ci` (review-merge.sh) and `ahead_commits_note`
(done.sh) under `set -u` on their empty-input path with the real files sourced. No Git, no network: a scratch folder only."""
import argparse
import re
import subprocess
import tempfile
import time
from pathlib import Path

from test_hack import expect, resolve_binary

FILES = ["lib/done.sh", "lib/review-merge.sh"]
ALLOWED = {}   # (file, name) -> reason; empty on purpose
NAME = re.compile(r"^[A-Za-z_][A-Za-z_0-9]*$")
START = re.compile(r"(?:^|[;&|{(]|\b(?:then|do|else)\b)\s*local\s+")
WORD = re.compile(r"(?<![A-Za-z_0-9$.-])local\s+[A-Za-z_$\"'-]")
OTHER = re.compile(r"(?:^|[;&|{(]|\b(?:then|do|else)\b)\s*(declare|typeset|readonly)\b(\s+-\w+)?")


class Unreadable(Exception):
    pass


def tokens(line, i):
    """The words after `local ` from position i to the end of the command, as (start, text)."""
    out, n = [], len(line)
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
        out.append((i, line[i:j]))
        i = j
    return out


def in_quotes(line, pos):
    quote = None
    i = 0
    while i < pos:
        c = line[i]
        if quote:
            if c == "\\" and quote == '"':
                i += 2
                continue
            if c == quote:
                quote = None
        elif c == "\\":
            i += 2
            continue
        elif c in "\"'":
            quote = c
        i += 1
    return quote is not None


def bare_names(line):
    """The names a `local` on this line declares with no `=`. Raises Unreadable for any form it does not understand."""
    if line.lstrip().startswith("#"):
        return []
    for m in OTHER.finditer(line):
        if m.group(1) == "typeset" and (m.group(2) or "").strip() == "-f":
            continue
        raise Unreadable("`%s` is not understood: %s" % (m.group(1), line.strip()[:120]))
    found, spans = [], []
    for m in START.finditer(line):
        spans.append((m.start(), m.end()))
        if line.rstrip().endswith("\\"):
            raise Unreadable("a `local` line that continues on the next line: %s" % line.strip()[:120])
        for _, token in tokens(line, m.end()):
            name = token.split("=", 1)[0]
            if not NAME.match(name):
                raise Unreadable("a `local` word the reader cannot parse (%r): %s" % (token, line.strip()[:120]))
            if "=" not in token:
                found.append(token)
    for m in WORD.finditer(line):
        if not in_quotes(line, m.start()) and not any(a <= m.start() < b for a, b in spans):
            raise Unreadable("a `local` in a place the reader does not start from: %s" % line.strip()[:120])
    return found


def bare_locals(package, texts=None):
    out = []
    for rel in FILES:
        text = (texts or {}).get(rel)
        if text is None:
            text = (Path(package) / ".uak" / "bin" / rel).read_text(encoding="utf-8")
        for number, line in enumerate(text.split("\n"), 1):
            for name in bare_names(line):
                if (rel, name) not in ALLOWED:
                    out.append("%s:%d %s" % (rel, number, name))
    return out


def loud(line):
    try:
        bare_names(line)
    except Unreadable:
        return True
    return False


def done_and_merge_locals_have_values(package, bash):
    # The counter itself: it sees a bare name, an array, and leaves values and `;` tails alone.
    expect(bare_names("  local a b=1 c") == ["a", "c"], "the counter misses bare names: %r" % bare_names("  local a b=1 c"))
    expect(bare_names("  local x=$(f a b); y z") == [], "a command substitution is one word")
    expect(bare_names("  local x; x=1") == ["x"], "a name before ; is bare")
    expect(bare_names("  local x=; y=2") == [], "a name with = has its value")
    expect(bare_names("  local rd=() q=\"a b\" r") == ["r"], "an array and a quoted value are values")
    expect(bare_names("  # local nothing here") == [], "a comment is not code")
    expect(bare_names("    if [ -n \"$x\" ]; then local late; fi") == ["late"], "a local after then is counted")
    expect(bare_names("  [ -n \"$x\" ] && local late") == ["late"], "a local after && is counted")
    expect(bare_names("  say \"a local value stays\"") == [], "the word local in a sentence is not a declaration")
    expect(bare_names("  typeset -f coord_init >/dev/null 2>&1 && coord_init") == [], "typeset -f only tests a function")
    # What it does not understand it refuses, never skips.
    for odd in ("  local -r a=1", "  local -a list", "  local $x", "  local a[0]=1", "  declare v", "  typeset -i n", "  readonly k=1",
                "  local a \\", "  case x in y) local zz;; esac"):
        expect(loud(odd), "the reader skipped a form it cannot parse: %r" % odd)
    # Every value-less `local NAME=` of the real files, made bare again, is found: a fixed local that loses its value goes red.
    expect(not bare_locals(package), "bare locals in the real files: %s" % bare_locals(package)[:10])
    texts = {rel: (Path(package) / ".uak" / "bin" / rel).read_text(encoding="utf-8") for rel in FILES}
    mutated = 0
    for rel, text in texts.items():
        lines = text.split("\n")
        for number, line in enumerate(lines):
            if line.lstrip().startswith("#") or not START.search(line):
                continue
            for start, token in tokens(line, START.search(line).end()):
                if not re.match(r"^[A-Za-z_][A-Za-z_0-9]*=$", token):
                    continue
                at = start + len(token) - 1
                found = bare_names(line[:at] + line[at + 1:])   # the rest of the file is clean (asserted below)
                expect(token[:-1] in found and found.count(token[:-1]) == 1,
                       "%s:%d: `%s` made bare again was not found alone: %r" % (rel, number + 1, token, found))
                mutated += 1
    expect(mutated >= 100, "the mutation walk saw only %d empty-valued locals" % mutated)
    bare = bare_locals(package)
    expect(not bare, "%d names declared by `local` with no value outside the allow-list: %s" % (len(bare), "; ".join(bare[:40])))
    return "no bare `local` name in %d files (allow-list: %d); %d value-less locals each re-made bare are found" % (len(FILES), len(ALLOWED), mutated)


def run_set_u(package, bash, tmp, source, body):
    helpers = (r'''say() { printf '%s\n' "$*"; }
short7() { printf '%.7s' "$1"; }
field() { local line; [ -f "$1" ] || return 0; while IFS= read -r line || [ -n "$line" ]; do case "$line" in "$2: "*) printf '%s\n' "${line#"$2: "}"; return 0;; esac; done < "$1"; }
fv() { FV=$(field "$1" "$2"); }
''')
    script = "set -u\n%s. \"$1/.uak/bin/%s\"\n%s\n" % (helpers, source, body)
    return subprocess.run([bash, "-c", script, "sh", str(package)], capture_output=True, text=True, timeout=60, cwd=str(tmp))


def the_two_named_places_survive_set_u(package, bash):
    with tempfile.TemporaryDirectory(prefix="uak-locals-") as tmp:
        # ahead_commits_note: a record without Ahead-On (the empty-input path), then one whose task is unknown to the store.
        Path(tmp, "tasks").mkdir()
        Path(tmp, "tasks", "UAK-A.md").write_text("Task-Base: abc\nState: REVIEW\nTask-Tip: def\n", encoding="utf-8")
        Path(tmp, "rec.md").write_text("Ahead-On: UAK-A\nAhead-Commit: abc1234\n", encoding="utf-8")
        Path(tmp, "bare.md").write_text("State: REVIEW\n", encoding="utf-8")
        ahead = run_set_u(package, bash, tmp, "lib/done.sh", r'''
TX=$PWD ID=UAK-B BASE=main
RECORD=bare.md; ahead_commits_note "$PWD" tip; echo "none rc=$? note=[$AHEAD_NOTE] kept=[$AHEAD_KEPT]"
RECORD=rec.md; ahead_commits_note "$PWD" tip; echo "listed rc=$? kept=$AHEAD_KEPT"; echo "$AHEAD_NOTE"''')
        expect("unbound" not in ahead.stderr and "none rc=0 note=[] kept=[]" in ahead.stdout and "listed rc=0" in ahead.stdout
               and "AHEAD: UAK-B started on UAK-A's handed-in commit abc1234" in ahead.stdout,
               "ahead_commits_note: " + ahead.stdout + ahead.stderr)
        # rm_train_ci: the remote is not on github.com; green at once; red while running; red, final answer; red and re-run asked.
        train = run_set_u(package, bash, tmp, "lib/review-merge.sh", r'''
ID=UAK-B BASE=main TXROOT=$PWD RM_TRAIN_LAND_COMMIT=cafe RM_TRAIN_LAND="UAK-B" RM_TRAIN_STARTED=0 NOW=0 RM_TRAIN_RESUMED=1 RM_TRAIN_BRANCH=uak-train/main-cafe
RM_TRAIN_RERUN=no RM_TRAIN_FAILED= RM_CI_COUNT=3 RM_CI_RED= RM_CI_WAIT=no RM_CI_RUNNING=no RM_CI_UNREAD=no RM_CI_WF_READ=no RM_CI_WF_FAILED=0 RM_REASON= GH_UNREAD=
rm_train_repo() { return 1; }
rm_train_bound() { RM_TRAIN_BOUND=100; }
rm_train_final() { return 1; }
rm_train_human() { :; }
rm_train_resave() { :; }
rm_coord_update() { :; }
gh_failed_runs() { return 1; }
gh_failed_lines() { :; }
gh_rerun_failed() { printf 'started 77\n'; }
rm_ci_commit() { return "$CI_RC"; }
rm_train_ci > out1; echo "norepo rc=$?"
rm_train_repo() { echo o/r; }
CI_RC=0; rm_train_ci > out2; echo "green rc=$?"
CI_RC=1 RM_CI_RED="build (x)" RM_CI_RUNNING=yes; rm_train_ci > out3; echo "running rc=$?"
RM_CI_RUNNING=no; rm_train_ci > out4; echo "rerun rc=$?"
RM_TRAIN_RERUN=none RM_TRAIN_LAND="UAK-B"; rm_train_ci > out5; echo "single rc=$?"
RM_TRAIN_RERUN=none RM_TRAIN_LAND="UAK-B UAK-C"; rm_train_ci > out6; echo "split rc=$?"
cat out1 out4 | cut -c1-60''')
        out = train.stdout
        expect("unbound" not in train.stderr and "norepo rc=3" in out and "green rc=0" in out and "running rc=3" in out
               and "rerun rc=3" in out and "single rc=4" in out and "split rc=4" in out, "rm_train_ci: " + out + train.stderr)
    return "ahead_commits_note (no record, a listed one) and rm_train_ci (no remote, green, running, re-run, single, split) run under set -u"


TESTS = [done_and_merge_locals_have_values, the_two_named_places_survive_set_u]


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
    print("LOCALS_DONE_MERGE_RESULT %s passed=%d failed=%d" % ("PASS" if passed == len(results) else "FAIL", passed, len(results) - passed))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
