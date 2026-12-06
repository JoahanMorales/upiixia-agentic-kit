#!/usr/bin/env python3
"""UAK-308: every name a `local` declares in the other libraries of kit/.uak/bin/lib has a first value, and scripts/kit_lint.py
keeps it so. Why (2026-12-03, UAK-253): `local paths out shown= sim line` left `out` unset; the kit runs under `set -u`, so a path
that read it stopped with "out: unbound variable". The rule is the one of UAK-306 and UAK-307: `local a= b=`, an array `=()`
(`local -a x=()`); a name whose unset state is read on purpose goes in BARE_LOCAL_ALLOWED of scripts/kit_lint.py with the reason
(none: no `${x+..}`, `${x-..}`, `${x?..}`, `${x=..}`, `[ -v x ]`, `declare -p x` or `${!x}` reads a name these files declare local).
  other_library_locals_have_values  check_bare_local finds no bare `local` in any lib/*.sh nor in uak-coordination of the
                                   package, reads at least 700 names and 20 files; and every `NAME=` / `NAME=()` of a `local`
                                   line of the real files, made bare again (all at once, in a copy), is found: file, line, name,
                                   no more, no less
  state_load_survives_set_u        the real core.sh under `set -u`: state_load on an empty claims folder (before this task it
                                   did not stop either: its two names are assigned by `for` before they are read), then on a
                                   folder with a task and a claim, read with sv; the claims folder is read, not guessed
  the_lint_refuses_a_bare_local    a bare name, an array, an option, a continued line, a `local` after `;`, `&&`, `then`, `do`,
                                   a case pattern `)` and inside `$( )` are read; a heredoc, a comment, a string and
                                   `declare -F` / `typeset -f` are not locals; a form it cannot read (`local $x`, `local a[0]=1`,
                                   `declare v`, an unbalanced quote) FAILS LOUDLY; one bare `local` in a copy of a library is one
                                   finding with file and line; BARE_LOCAL_ALLOWED lets a named one pass and a stale entry fails
Run: python3 kit/.uak/tests/test_locals_other_libs.py [--case NAME] [--package KIT]. No Git, no network: scratch folders only."""
import argparse
import importlib.util
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from test_hack import expect, resolve_binary

REPO = Path(__file__).resolve().parents[3]
FOUND = re.compile(r"^(kit/\.uak/bin/\S+?):(\d+) · bare-local · `local (\w+)`")


def load_lint():
    p = REPO / "scripts" / "kit_lint.py"
    if not p.is_file():
        return None
    spec = importlib.util.spec_from_file_location("kit_lint_locals_under_test", str(p))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def run_lint(lint, bin_dir):
    findings = []
    counts = lint.check_bare_local(findings, bin_dir=bin_dir)
    return findings, counts


def found_set(findings):
    out = set()
    for f in findings:
        m = FOUND.match(f)
        expect(m, "a finding names file, line and name: %r" % f)
        out.add((m.group(1), int(m.group(2)), m.group(3)))
    return out


def copy_bin(package, scratch, name):
    dst = Path(scratch) / name / "kit/.uak/bin"
    shutil.copytree(str(Path(package) / ".uak/bin"), str(dst), ignore=shutil.ignore_patterns("__pycache__"))
    return dst


def other_library_locals_have_values(package, bash):
    lint = load_lint()
    if lint is None:
        return "skipped (no kit source repository: scripts/ is not shipped)"
    expect(hasattr(lint, "check_bare_local") and hasattr(lint, "BARE_LOCAL_ALLOWED"),
           "scripts/kit_lint.py has check_bare_local and BARE_LOCAL_ALLOWED")
    bin_dir = Path(package) / ".uak/bin"
    findings, counts = run_lint(lint, bin_dir)
    expect(not findings, "%d bare locals in the real files: %s" % (len(findings), "; ".join(findings[:12])))
    statements, names, files = counts
    expect(files >= 20 and names >= 700, "the check read %d files and %d names: too few (a reader that skips)" % (files, names))
    # The real files with every value of a simple `local` line taken away, all at once in a copy: found, each once.
    with tempfile.TemporaryDirectory(prefix="uak-locals-other-") as tmp:
        copy = copy_bin(package, tmp, "mutated")
        want = set()
        simple = re.compile(r"^[ \t]*local[ \t]")
        token = re.compile(r"(?<=[ \t])([A-Za-z_][A-Za-z0-9_]*)=(\(\))?(?=[ \t;]|$)")
        for path in sorted((copy / "lib").glob("*.sh")) + [copy / "uak-coordination"]:
            rel = "kit/.uak/bin/" + path.relative_to(copy).as_posix()
            lines = path.read_bytes().decode("utf-8").split("\n")
            for number, line in enumerate(lines):
                head = line.split(";")[0]   # the statement before its first `;`, when it holds no quote or substitution
                if not simple.match(line) or re.search(r"[\"'`$]", head) and "=$" not in head:
                    continue
                if re.search(r"[\"'`]|\$\(", head):
                    continue
                for m in token.finditer(head):
                    want.add((rel, number + 1, m.group(1)))
                lines[number] = token.sub(lambda m: m.group(1), head) + line[len(head):]
            path.write_bytes("\n".join(lines).encode("utf-8"))
        expect(len(want) >= 150, "the mutation walk found only %d empty-valued locals" % len(want))
        got, _ = run_lint(lint, copy)
        gotset = found_set(got)
        expect(gotset == want and len(got) == len(want),
               "every emptied local is found exactly once: missing %r, extra %r" % (sorted(want - gotset)[:5], sorted(gotset - want)[:5]))
    return "no bare `local` in %d files, %d names read; %d value-less locals each made bare again are found" % (files, names, len(want))


def state_load_survives_set_u(package, bash):
    with tempfile.TemporaryDirectory(prefix="uak-state-load-") as tmp:
        tx = Path(tmp) / "tx"
        (tx / "claims").mkdir(parents=True)
        script = r'''set -u
UAK_BIN=$1/.uak/bin
. "$UAK_BIN/lib/core.sh"
TX=$2/tx BACKLOG=$2/none.md
state_load; echo "empty rc=$? tx=[${UAK_S_TX##*/}] vars=[${UAK_S_VARS}]"
sv tasks UAK-001 State; echo "sv-empty=[$SV]"
mkdir -p "$TX/tasks"
printf 'ID: UAK-001\nState: CLAIMED\nOwner: kit-x\n' > "$TX/tasks/UAK-001.md"
printf 'ID: UAK-001\nOwner: kit-x\n' > "$TX/claims/UAK-001.md"
state_load; echo "full rc=$?"
sv tasks UAK-001 State; echo "sv-task=[$SV]"
sv claims UAK-001 Owner; echo "sv-claim=[$SV]"
sv tasks UAK-002 State; echo "sv-none=[$SV]"
'''
        r = subprocess.run([bash, "-c", script, "sh", str(package), str(tmp)], capture_output=True, text=True, timeout=60, cwd=tmp)
        out = r.stdout
        expect("unbound" not in r.stderr and r.returncode == 0, "state_load under set -u: rc=%d %s%s" % (r.returncode, out, r.stderr))
        expect("empty rc=0 tx=[tx] vars=[]" in out and "sv-empty=[]" in out, "an empty claims folder loads nothing: " + out)
        expect("full rc=0" in out and "sv-task=[CLAIMED]" in out and "sv-claim=[kit-x]" in out and "sv-none=[]" in out,
               "a task and a claim are read back with sv: " + out + r.stderr)
    return "state_load runs under set -u on an empty claims folder and on one with a task and a claim; sv reads them back"


# Each is (text, [names flagged]) as one line of lib/planted.sh, numbered from 2 (line 1 is a comment).
PLANTED = [
    ("f() { local a b=1 c; }", ["a", "c"]),
    ("  local x=$(g a b) y z=", ["y"]),
    ("  local -a arr list=()", ["arr"]),
    ("  local -r k=1 -i", []),            # an option in the middle: loud, see LOUD
    ("  local first=; local second", ["second"]),
    ("  [ -n \"$q\" ] && local late", ["late"]),
    ("  if [ -n \"$q\" ]; then local t1; fi", ["t1"]),
    ("  for q in 1 2; do local d1; done", ["d1"]),
    ("  case $q in a) local c1;; b|c) local c2= c3;; esac", ["c1", "c3"]),
    ("  v=$(local inner; printf x)", ["inner"]),
    ("  local cont=1 \\", []),
    ("    after= other", ["other"]),         # the continued line is one statement; the finding names the line of the name
    ("  local p1= \\", []),
    ("    p2=2 p3", ["p3"]),
    ("  # local commented", []),
    ("  printf '%s\\n' \"local quoted x\" 'local single y'", []),
    ("  say \"a local value stays: $(echo 'local z')\"", []),
    ("  typeset -f coord_init >/dev/null 2>&1 && coord_init", []),
    ("  declare -F uak_lock_take >/dev/null || . lock.sh", []),
    ("  cat <<EOF", []),
    ("  local heredoc_line", []),           # inside a here-document: text, not a declaration
    ("EOF", []),
    ("  local after_here", ["after_here"]),
    ("  local s1='a b' s2=\"c d\" s3=$'e\\'f' s4", ["s4"]),
    ("  local w=${x:-a b} u2=$((1 + 2)) u3", ["u3"]),
    ("  local m1=`date` m2", ["m2"]),
    ("  local r1 2>/dev/null", ["r1"]),
]

# Forms the reader does not understand: each must be a finding that says so, never a silent skip.
LOUD = ["  local $x", "  local a[0]=1", "  local a+=1", "  declare v", "  typeset -i n", "  readonly k=1", "  local -z q",
        "  local \"$x\"", "  x=\"unbalanced", "  echo local z"]


def the_lint_refuses_a_bare_local(package, bash):
    lint = load_lint()
    if lint is None:
        return "skipped (no kit source repository: scripts/ is not shipped)"
    expect(hasattr(lint, "check_bare_local") and hasattr(lint, "BARE_LOCAL_ALLOWED"),
           "scripts/kit_lint.py has check_bare_local and BARE_LOCAL_ALLOWED")
    for entry in lint.BARE_LOCAL_ALLOWED:
        expect(len(entry) == 3 and entry[0].startswith("kit/.uak/bin/") and re.match(r"^\w+$", entry[1]) and len(entry[2].strip()) >= 20,
               "an entry of BARE_LOCAL_ALLOWED is (path, name, a reason of 20 characters or more): %r" % (entry,))
    with tempfile.TemporaryDirectory(prefix="uak-locals-lint-") as tmp:
        b = copy_bin(package, tmp, "planted")
        clean, _ = run_lint(lint, b)
        expect(not clean, "the copy of the package's bin is clean: %r" % clean[:3])
        # Planted lines: exactly the named ones, with their numbers.
        body = "# planted\n" + "\n".join(t for t, _ in PLANTED if not t.startswith("  local -r k")) + "\n"
        planted = [(t, n) for t, n in PLANTED if not t.startswith("  local -r k")]
        (b / "lib/planted.sh").write_bytes(body.encode("utf-8"))
        (b / "lib/planted-crlf.sh").write_bytes(body.replace("\n", "\r\n").encode("utf-8"))
        got, _ = run_lint(lint, b)
        for name in ("lib/planted.sh", "lib/planted-crlf.sh"):
            have = sorted((m.group(2), m.group(3)) for m in (FOUND.match(f) for f in got if "/%s:" % name in f) if m)
            want = []
            for i, (text, names) in enumerate(planted):
                for nm in names:
                    want.append((str(i + 2), nm))
            expect(have == sorted(want), "%s: flagged %r, expected %r; all: %r" % (name, have, sorted(want), [f for f in got if name in f]))
        # A form it cannot read is a loud finding on its own line, in a file of its own.
        for n, odd in enumerate(LOUD):
            (b / "lib/planted-loud.sh").write_bytes(("# planted\n%s\n" % odd).encode("utf-8"))
            got, _ = run_lint(lint, b)
            mine = [f for f in got if "/planted-loud.sh" in f]
            expect(len(mine) == 1 and "cannot read" in mine[0], "%r is refused loudly, not skipped: %r" % (odd, mine))
        (b / "lib/planted-loud.sh").unlink()
        (b / "lib/planted.sh").unlink()
        (b / "lib/planted-crlf.sh").unlink()
        # A unreadable file of the tree is a finding too (an unterminated heredoc swallows the rest of the file).
        (b / "lib/planted-heredoc.sh").write_bytes(b"cat <<EOF\ntext\n  local swallowed\n")
        got, _ = run_lint(lint, b)
        expect(any("planted-heredoc.sh" in f and "cannot read" in f for f in got), "an unterminated here-document is loud: %r" % got)
        (b / "lib/planted-heredoc.sh").unlink()
        # One bare `local` in a real library: one finding with its file and line.
        for rel in ("lib/tx.sh", "lib/plan.sh"):
            c = copy_bin(package, tmp, "one-" + rel[4:-3])
            text = (c / rel).read_bytes().decode("utf-8").split("\n")
            at = next(i for i, x in enumerate(text) if re.match(r"^[A-Za-z_][A-Za-z0-9_]*\(\) \{", x))
            text.insert(at + 1, "  local brand_new")
            (c / rel).write_bytes("\n".join(text).encode("utf-8"))
            got, _ = run_lint(lint, c)
            expect(len(got) == 1 and got[0].startswith("kit/.uak/bin/%s:%d · bare-local · `local brand_new`" % (rel, at + 2)),
                   "a new bare local in %s is one finding at line %d: %r" % (rel, at + 2, got))
            # The same name allowed with a reason passes there and nowhere else; an entry that matches nothing fails.
            keep = lint.BARE_LOCAL_ALLOWED
            try:
                lint.BARE_LOCAL_ALLOWED = [("kit/.uak/bin/" + rel, "brand_new", "read as unset on purpose by a test of the lint")]
                got, _ = run_lint(lint, c)
                expect(not got, "an allowed name passes: %r" % got)
                lint.BARE_LOCAL_ALLOWED = [("kit/.uak/bin/lib/core.sh", "brand_new", "read as unset on purpose by a test of the lint")]
                got, _ = run_lint(lint, c)
                expect(len(got) == 2 and any("BARE_LOCAL_ALLOWED" in f and "matches no" in f for f in got),
                       "an allowed name is allowed in its file only, and a stale entry fails: %r" % got)
            finally:
                lint.BARE_LOCAL_ALLOWED = keep
    src = (REPO / "scripts" / "kit_lint.py").read_text(encoding="utf-8")
    expect(re.search(r"^\s*check_bare_local\(findings\)", src, re.M), "main runs check_bare_local")
    return "%d planted lines read, %d unreadable forms refused loudly; a new bare local is one finding; the allow-list works" % (
        len(planted), len(LOUD))


TESTS = [other_library_locals_have_values, state_load_survives_set_u, the_lint_refuses_a_bare_local]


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
            results.append((test.__name__, False, "AssertionError: " + str(exc)[:2500]))
    for name, ok, info in results:
        print(("PASS " if ok else "FAIL ") + name + " (" + info + ")")
    passed = sum(1 for _, ok, _ in results if ok)
    print("LOCALS_OTHER_LIBS_RESULT %s passed=%d failed=%d" % ("PASS" if passed == len(results) else "FAIL", passed, len(results) - passed))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
