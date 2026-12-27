#!/usr/bin/env python3
"""UAK-319: the owners check of a plan read every path once per PAIR of (task, OWNERS row): 40 tasks and 40 rows started
4,873 extra programs for one `uak lint` or `plan --check`, and on Git Bash a program costs tens of milliseconds. The rule
is now read once per task and once per row, and decided for every pair by one awk. The assertions count the programs
lint starts (PATH shims that tick a file), never seconds, and compare the output with the OLD functions run on THIS
system over the same backlogs (byte for byte: stdout, stderr, exit code), with awk, sort and line ends as they are here.
Real Git, a local bare remote.
What each case compares with (UAK-409: the file took 13 to 15 min on Windows, 48,000 processes, most of them the old code
asking the same thing again): the_lint_output_is_the_same runs the OLD functions, as they were, over the whole corpus, and the
helpers they call answer a question they were already asked from a file (MEMORY); forty_tasks_start_few_programs runs them with
no memory over 15 tasks and 15 rows, and compares that output with the new code's too. Two clones run at the same time."""
import argparse
import concurrent.futures
import re
import tempfile
from pathlib import Path

from test_hack import Runner, expect, resolve_binary
from test_lint_large_backlog import awk_version, shims, unified

SLOW_CASES = ("plain", "hostile-paths", "not-utf8")  # the cases the slow way is also run over
NO_ROWS = "# Owners\n\n| Pattern | Owner task |\n|---|---|\n"
SLACK = 60  # programs more than on an empty backlog, for 40 tasks and 40 OWNERS rows


def backlog(n):
    """n tasks without a Verify, Reads or Tests (other checks start no program for them); each writes in its own
    src/mNNN/, HACK-003 and HACK-004 also in src/shared/"""
    lines = ["# TASKS", ""]
    for i in range(1, n + 1):
        paths = ["src/m%03d/a.py" % i, "src/m%03d/b.py" % i]
        if i in (3, 4):
            paths.append("src/shared/")
        lines += ["## HACK-%03d — Task %d" % (i, i), "", "- **Priority:** P1", "- **Paths:** " + ", ".join(paths),
                  "- **Depends on:** None", ""]
    return "\n".join(lines)


def owners(n):
    """n rows: the first n - 2 give each task its own directory (never a conflict), one gives src/m005/ to HACK-009
    (HACK-005 can never be claimed), one gives src/shared/ to the last task (HACK-003 and HACK-004 collide)."""
    rows = ["| `src/m%03d/` | HACK-%03d |" % (i, i) for i in range(1, n - 1)]
    rows += ["| `src/m005/` | HACK-009 |", "| `src/shared/` | HACK-%03d |" % n]
    return "# Owners\n\n| Pattern | Owner task |\n|---|---|\n" + "\n".join(rows) + "\n"


def both(first, second):
    """The answers of two calls made at the same time: the new code and the old one, each in its own clone."""
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        a, b = pool.submit(first), pool.submit(second)
        return a.result(), b.result()


def memory_env(r, case):
    """The environment that lets a clone with_memory remember its answers; none for "": it asks everything again."""
    d = r.scratch / "oc-memory"
    d.mkdir(exist_ok=True)
    return {"UAK_OC_MEMORY": d.as_posix() if case else "", "UAK_OC_CASE": case}


def clones(r):
    """(the new code, the old code, the slow way): three clones of one fixture, for every case (`run` writes both files anew)."""
    if not hasattr(r, "oc_clones"):
        new, old, slow = r.fixture("oc", count=3).clones
        with_old_code(old)
        with_memory(old)
        # The new code finds the pairs one at a time, as the old code did, when normalize_paths is no longer the text it
        # expects (here: one space more in the line that prints a region): slower, the same answer.
        lib = slow / ".uak/bin/lib/backlog.sh"
        text = lib.read_bytes().decode("utf-8")
        mark = 'if(!chk) print out "\\t" spec'
        expect(mark in text, "normalize_paths prints its regions as this test expects")
        lib.write_bytes(text.replace(mark, 'if(!chk)  print out "\\t" spec', 1).encode("utf-8"))
        with_memory(slow)
        r.oc_clones = new, old, slow
    return r.oc_clones


def run(r, c, tasks, own, count=False, command=("lint",), memory=""):
    """(exit code, stdout, stderr, programs started) of `uak lint` over these two files (str or bytes). memory: the name of
    the case, for a clone with_memory; without it that clone asks everything again."""
    for name, text in ((".uak/TASKS.md", tasks), (".uak/OWNERS.md", own)):
        (c / name).write_bytes(text if isinstance(text, bytes) else text.encode("utf-8"))
    env = {"UAK_AGENT": "agent-1", "UAK_REMOTE": "origin", "UAK_HUMAN": "", **memory_env(r, memory)}
    mark = r.scratch / ("oc-count-" + c.name)
    if not count:
        out = r.run([r.bash, ".uak/bin/uak", *command], cwd=c, env=env, allowed=None)
        return out.returncode, out.stdout, out.stderr, 0
    mark.write_bytes(b"")
    env["UAK_COUNT"] = mark.as_posix()
    # The shim directory goes on PATH from inside bash, as an MSYS path (see test_lint_large_backlog).
    out = r.run([r.bash, "-c", 'd=$(cygpath -u "$1" 2>/dev/null) || d=$1; PATH="$d:$PATH"; export PATH; shift; exec bash .uak/bin/uak "$@"',
                 "_", shims(r).as_posix(), *command], cwd=c, env=env, allowed=None)
    return out.returncode, out.stdout, out.stderr, mark.stat().st_size


# --- what the corpus holds -------------------------------------------------------------------------------------------
def section(tid, paths=None, depends="None", extra=(), title="Task"):
    lines = ["## %s — %s" % (tid, title), "", "- **Priority:** P1"]
    if paths is not None:
        lines.append("- **Paths:** " + paths)
    if depends is not None:
        lines.append("- **Depends on:** " + depends)
    return "\n".join(lines + list(extra) + ["", ""])


# One task for each way a Paths line can be written. A task whose line the kit refuses is left out of the owners check.
HOSTILE_PATHS = [
    "src/a.py, ./src/b.py ,`src/c.py`,",
    None,                                              # no Paths field at all
    "",                                                # a Paths field with nothing in it
    "src/dup/a.py",                                    # the ID appears twice: the first Paths of the two sections
    "src/rep1/",                                       # a repeated field in one section: the first one
    "src/r.py#func, #other, src/t.md#row:k1, src/n.py#new:thing, src/c.py#Class.method, src/l.py#ITEMS:item:k1",
    "src/g*/x.py, **/y.py, src/[ab]/z",                # globs: cut at the first one
    "src/{p,q}/f.py, my dir/a b.py",                   # braces, a space
    "it's/x\"y.py, src/Ñandú/BOTÓN.py, src/ñandú/botón.py",
    "src/lit\\n/x\\t.py, src\\win\\file.py, src/./a//b",   # a literal \n and \t, back slashes
    "$(touch PWN), `touch PWN2`, src/$(touch PWN3)/x",
    "../out, src/ok/",                                 # refused: the whole line
    "/abs/x, src/ok2/",
    "C:/x, src/ok3/",
    ".",                                               # the whole repository
    "notes#1.txt, src/x.py#, #orphan",
    ", , src/commas/",
    ", ".join("src/e%03d/f.py" % i for i in range(300)),   # 300 entries
    "src/ñ#naïve, src/b.py#f\xa0g",                    # a region name with a blank that cannot be seen
]


def hostile_backlog():
    out = ["# TASKS", "", "- **Paths:** orphan/before/any/section", ""]
    for i, p in enumerate(HOSTILE_PATHS, 1):
        out.append(section("HACK-%03d" % (100 + i), p))
    out.append(section("HACK-104", "src/other/b.py"))                     # the second section of HACK-104
    out.append("## HACK-105 — repeated\n\n- **Paths:** src/rep1/\n- **Paths:** src/rep2/\n- **Depends on:** None\n")
    out.append(section("HACK-200", "src/dup/", depends="None"))
    out.append(section("HACK-201", "src/", depends="HACK-103"))           # waits on the task HACK-103
    out.append(section("HACK-202", "src/other/", depends="HACK-201 (soon)", extra=["- **Follow-up of:** HACK-104"]))
    out.append(section("HACK-203", "src/e150/", depends="HACK-202, HACK-999"))
    return "\n".join(out)


HOSTILE_ROWS = [
    ("src/", "HACK-200"), ("src/a.py", "HACK-201"), ("src/*.py", "HACK-202"), ("src/{p,q}/", "HACK-203"),
    ("src/dup/", "HACK-200"), ("src/other/", ""), (" ", "HACK-203"), ("src/ñandú/", "HACK-201"),
    ("my dir/", "HACK-202"), ("src/a.py, src/rep2/", "HACK-203"), ("src/r.py#func", "HACK-200"), ("**", "HACK-201"),
    ("../x", "HACK-202"), ("$(touch PWN4)", "HACK-203"), ("src/x#y", "HACK-200"), ("src/e299/", "HACK-201"),
    ("src/e000/f.py, src/e001/", "HACK-202"), ("SRC/OK/", "HACK-200"), ("src/ok2", "HACK-202"), ("src/shared/*", "HACK-203"),
    ("src/l.py#ITEMS:item:k1", "HACK-200"), ("src/t.md#row:k1", "HACK-201"), ("src/n.py#new:thing", "HACK-202"),
]


def hostile_owners(eol="\n"):
    lines = ["# Owners", "", "Some words | with a pipe | HACK-777 in a sentence", "<!-- a comment | HACK-888 -->",
             "| Pattern | Owner task |", "|---|---|"]
    lines += ["| `%s` | %s |" % (p, o) for p, o in HOSTILE_ROWS]
    lines += ["| `src/zz/` | HACK-203 | a third cell |", "|`src/tight/`|HACK-200|", "| `a|b` | HACK-200 |"]
    return eol.join(lines) + eol


def plain_rows(n):
    return "# Owners\n\n| Pattern | Owner task |\n|---|---|\n" + "".join(
        "| `src/m%03d/` | HACK-%03d |\n" % (i, i) for i in range(1, n + 1))


def corpus():
    """(name, TASKS.md, OWNERS.md), every one as bytes: the ways a backlog or an OWNERS file reads differently."""
    plain = backlog(12)
    cases = [
        ("plain", plain, owners(12)),
        ("hostile-paths", hostile_backlog(), hostile_owners()),
        ("plain-backlog-hostile-rows", plain, hostile_owners()),
        ("crlf", plain.replace("\n", "\r\n"), hostile_owners("\r\n")),
        ("hostile-crlf", hostile_backlog().replace("\n", "\r\n"), hostile_owners("\r\n")),
        ("no-final-newline", plain.rstrip("\n"), owners(12).rstrip("\n")),
        ("many-rows", plain, plain_rows(60)),
        ("no-rows", plain, NO_ROWS),
        ("no-tasks", "# TASKS\n", owners(12)),
    ]
    out = [(n, t.encode("utf-8"), o.encode("utf-8")) for n, t, o in cases]
    # bytes that are not UTF-8, in a path and in a pattern
    out.append(("not-utf8", backlog(12).encode("utf-8") + b"\n## HACK-300 \xe2\x80\x94 bytes\n\n- **Paths:** src/m001/\xff\xfe.py, src/m002/b.py#f\xc3\n- **Depends on:** None\n",
                owners(12).encode("utf-8") + b"| `src/m003/\xff` | HACK-001 |\n| `src/m004/` | HACK-0\xe9 |\n| `src/m005/\xc3\x28` | HACK-009 |\n"))
    return out


# --- the code as it was before UAK-319 (main, 2026-12-04), run on the same system as the new one -------------------
OLD_FUNCTIONS = r'''
owner_conflicts() { # [ID...] (default: every task of the backlog)
  local id ids=$*
  [ -n "$ids" ] || ids=$(awk '/^## [A-Z][A-Z0-9]*-[0-9]/ {print $2}' "$BACKLOG" 2>/dev/null)
  owner_rows > "$TXROOT/oc-owners"
  [ -s "$TXROOT/oc-owners" ] || return 0
  for id in $ids; do
    ( ID=$id
      normalize_paths "$(task_field Paths)" > "$TXROOT/oc-paths" 2>/dev/null || exit 0
      while IFS='|' read -r pat owner; do
        [ -n "$pat" ] && [ "$owner" != "$id" ] || continue
        normalize_paths "$pat" > "$TXROOT/oc-owner" 2>/dev/null || continue
        overlaps "$TXROOT/oc-paths" "$TXROOT/oc-owner" || continue
        owner_is_self "$owner" || owner_waits_on_me "$owner" && continue
        # An owner already INTEGRATED: its row is advice and claim allows the path (check_owners), so no warning.
        # Why (UAK-019): plan said "can never be claimed" for UAK-018, which claimed fine.
        [ "$(field "$TX/tasks/$owner.md" State)" = INTEGRATED ] || printf '%s|%s|%s\n' "$id" "$pat" "$owner"
      done < "$TXROOT/oc-owners" )
  done
}
lint_design() {
  local d ui id tp
  for d in "$ROOT/web/DESIGN.md" "$ROOT/DESIGN.md"; do
    [ -f "$d" ] || continue
    if grep -q '`<[^`]*>`' "$d"; then
      say "LINT: ${d#"$ROOT"/} still has template fields: $(grep -n '`<[^`]*>`' "$d" | head -n 3 | cut -d: -f1 | tr '\n' ' ')(line numbers). The design lock fills every one." >&2
      LINT_ERRORS=$((LINT_ERRORS + 1))
    fi
    grep -q '^## Screens' "$d" || say "LINT WARNING: ${d#"$ROOT"/} has no '## Screens' table (screen → recipe → hero): .uak/templates/DESIGN.template.md" >&2
  done
  [ -s "$BACKLOG" ] || return 0
  if [ -f "$TXROOT/coord-source" ]; then ui=$(coord_source_field UI-Paths -)
  else ui=$(uak_cfg "$ROOT/.uak/PROJECT.md" UI-Paths); fi
  [ -n "$ui" ] && [ "$ui" != - ] || return 0
  normalize_paths "$ui" > "$TXROOT/lint-ui" 2>/dev/null || return 0
  for id in $(awk '/^## [A-Z][A-Z0-9]*-[0-9]/ {print $2}' "$BACKLOG"); do
    tp=$(ID=$id task_field Paths)
    case "$tp" in *DESIGN.md*|*design-lock*) continue;; esac
    normalize_paths "$tp" > "$TXROOT/lint-tp" 2>/dev/null || continue
    overlaps "$TXROOT/lint-tp" "$TXROOT/lint-ui" || continue
    awk -v id="$id" '/^## / { on = ($2 == id) } on && /Recipe:/ { f = 1 } END { exit !f }' "$BACKLOG" ||
      say "LINT WARNING: $id writes UI but names no recipe: add to its Acceptance \"Recipe: <map + panel | dashboard | detail | flow | list> · Hero: <element>\" (web/DESIGN.md, ## Screens)." >&2
  done
}
'''


def with_old_code(root):
    """Append the old functions to the lint.sh under `root` (a clone or a worktree): a later definition replaces the earlier."""
    with open(root / ".uak/bin/lib/lint.sh", "a", encoding="utf-8", newline="\n") as fh:
        fh.write(OLD_FUNCTIONS)


# The old code and the slow way ask normalize_paths and overlaps about every PAIR of (task, row), and who waits on whom about
# every pair that overlaps: thousands of programs for some hundred different questions. In a clone with_memory the four
# helpers, called by owner_conflicts, answer a question asked before (the same text; for the last two the same case, task
# and owner) from a file, with builtins only. The first answer is always the helper's own. Two questions with one file name
# (a/b and a_b) are told apart by the question written in it: the second is asked each time.
MEMORY = r'''
oc_name() { # sets OCF: a file name from the start of the texts given
  local t= s=
  OCF=
  for t in "$@"; do
    s=${t:0:60}
    OCF="$OCF-${#t}-${s//[!abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789]/_}"
  done
}
oc_known() { # FILE QUESTION: 0 when FILE answers this question; sets OCRC
  local q=
  OCRC=
  [ -f "$1" ] || return 1
  { IFS= read -r -d "$OCSEP" q; IFS= read -r -d "$OCSEP" OCRC; } < "$1" || return 1
  [ "$q" = "$2" ]
}
OCSEP=$'\036'
oc_asks() { [ -n "${UAK_OC_MEMORY:-}" ] && case "$1" in owner_conflicts|lint_design) ;; *) false;; esac; }
normalize_paths() {
  oc_asks "${FUNCNAME[1]:-}" || { real_normalize_paths "$@"; return; }
  oc_normalize "$1"
}
oc_normalize() {
  local f= l= rc=0
  oc_name "$1"; f="$UAK_OC_MEMORY/n$OCF"
  if oc_known "$f" "$1"; then rc=$OCRC
  elif [ -f "$f" ]; then real_normalize_paths "$1"; return
  else
    real_normalize_paths "$1" > "$f.out" || rc=$?
    printf '%s%s%s%s' "$1" "$OCSEP" "$rc" "$OCSEP" > "$f"
  fi
  while IFS= read -r l; do printf '%s\n' "$l"; done < "$f.out"
  return "$rc"
}
overlaps() {
  local f= a= b= rc=0
  oc_asks "${FUNCNAME[1]:-}" || { real_overlaps "$@"; return; }
  IFS= read -r -d '' a < "$1" || :
  IFS= read -r -d '' b < "$2" || :
  oc_name "$a" "$b"; f="$UAK_OC_MEMORY/o$OCF"
  if oc_known "$f" "$a|$b"; then return "$OCRC"; fi
  if [ "${FUNCNAME[1]}" = owner_conflicts ] && oc_no_row "$1"; then return 1; fi
  real_overlaps "$1" "$2" || rc=$?
  [ -f "$f" ] || printf '%s%s%s%s' "$a|$b" "$OCSEP" "$rc" "$OCSEP" > "$f"
  return "$rc"
}
oc_no_row() { # PATHS-FILE: 0 when they overlap no row of another task, asked once for a task, over all those rows together
  local f="$UAK_OC_MEMORY/rows-$UAK_OC_CASE-$ID" p= o= rc=0
  if ! oc_known "$f" "$ID"; then
    while IFS='|' read -r p o; do
      [ -z "$p" ] || [ "$o" = "$ID" ] || oc_normalize "$p" 2>/dev/null || :
    done < "$TXROOT/oc-owners" > "$f.rows"
    real_overlaps "$1" "$f.rows" || rc=$?
    printf '%s%s%s%s' "$ID" "$OCSEP" "$rc" "$OCSEP" > "$f"
    OCRC=$rc
  fi
  [ "$OCRC" -ne 0 ]
}
oc_of_case() { # HELPER OWNER
  local f="$UAK_OC_MEMORY/$1-$UAK_OC_CASE-$ID-$2" rc=0
  if oc_known "$f" "$ID $2"; then return "$OCRC"; fi
  "$1" "$2" || rc=$?
  printf '%s%s%s%s' "$ID $2" "$OCSEP" "$rc" "$OCSEP" > "$f"
  return "$rc"
}
owner_is_self() {
  if oc_asks "${FUNCNAME[1]:-}"; then oc_of_case real_owner_is_self "$1"; else real_owner_is_self "$1"; fi
}
owner_waits_on_me() {
  if oc_asks "${FUNCNAME[1]:-}"; then oc_of_case real_owner_waits_on_me "$1"; else real_owner_waits_on_me "$1"; fi
}
'''


def with_memory(root):
    """The four helpers of the backlog.sh under `root` keep their text under the name real_X; MEMORY defines X."""
    lib = root / ".uak/bin/lib/backlog.sh"
    text = lib.read_bytes().decode("utf-8")
    for name in ("normalize_paths", "overlaps", "owner_is_self", "owner_waits_on_me"):
        head = "\n%s() {" % name
        expect(text.count(head) == 1, "backlog.sh defines %s once, as this test expects" % name)
        text = text.replace(head, "\nreal_%s() {" % name)
    lib.write_bytes((text + MEMORY).encode("utf-8"))


def same(text, c):
    return text.replace(str(c), "CLONE").replace(c.as_posix(), "CLONE")


def conflicts(out):
    return len(re.findall(r"can never be claimed", out))


def uak_ui(c, ui):
    """UI-Paths for lint_design: set in PROJECT.md of the clone."""
    p = c / ".uak/PROJECT.md"
    text = p.read_text(encoding="utf-8")
    p.write_text(text + "UI-Paths: " + ui + "\n", encoding="utf-8", newline="\n")


def the_lint_output_is_the_same(r):
    c, old, slow = clones(r)
    version = awk_version(r)
    seen = total = 0
    for name, tasks, own in corpus():
        (code, out, err, _), (ocode, oout, oerr, _) = both(lambda: run(r, c, tasks, own), lambda: run(r, old, tasks, own, memory=name))
        expect((code, same(out, c), same(err, c)) == (ocode, same(oout, old), same(oerr, old)),
               "awk: %s\nlint over the case %r printed other than the old code (exit %d, was %d)\nstdout, old to new:\n%s\nstderr, old to new:\n%s"
               % (version, name, code, ocode, unified(same(oout, old), same(out, c), "old code", "now"),
                  unified(same(oerr, old), same(err, c), "old code", "now")))
        if name in SLOW_CASES:
            scode, sout, serr, _ = run(r, slow, tasks, own, memory=name)
            expect((scode, same(sout, slow), same(serr, slow)) == (ocode, same(oout, old), same(oerr, old)),
                   "awk: %s\nthe slow way over the case %r printed other than the old code:\n%s"
                   % (version, name, unified(same(oerr, old), same(serr, slow), "old code", "slow way")))
        expect(not list(c.rglob("PWN*")) and not list(old.rglob("PWN*")) and not list(slow.rglob("PWN*")),
               "a pattern was run as a command in the case %r" % name)
        seen += conflicts(err)
        total += 1
    slow_programs = no_memory(r)[1][3]
    expect(slow_programs > 600, "the slow way was not taken (%d programs): the test would prove nothing about it" % slow_programs)
    expect(seen >= 20, "the corpus must hold conflicts for the comparison to mean something: %d lines" % seen)
    # UI-Paths: lint_design reads every task's Paths and Recipe in one pass; the answer must not change either. No OWNERS row
    # here: it reads none, and the loop above compared the conflicts of these two backlogs.
    cases = corpus()
    for name, ui, case in (("a directory", "src/m001/, src/m002/", 0), ("a glob", "src/*/a.py", 0), ("unreadable", "../x", 1),
                           ("refused", ".", 1), ("only the second Paths of a repeated ID", "src/other/", 1)):
        _, tasks, _ = cases[case]
        tasks = tasks.replace(b"- **Priority:** P1", b"- **Priority:** P1\n- **Acceptance:** Recipe: list \xc2\xb7 Hero: x", 1)
        for root in (c, old):
            p = root / ".uak/PROJECT.md"
            p.write_text(re.sub(r"(?m)^UI-Paths:.*\n", "", p.read_text(encoding="utf-8")) + "UI-Paths: " + ui + "\n", encoding="utf-8", newline="\n")
        texts = [(code, same(out, root), same(err, root)) for root, (code, out, err, _) in zip((c, old), both(
            lambda: run(r, c, tasks, NO_ROWS), lambda: run(r, old, tasks, NO_ROWS, memory="ui")))]
        expect(texts[0] == texts[1], "awk: %s\nlint_design over UI-Paths %s printed other than the old code:\n%s"
               % (version, ui, unified(texts[1][2], texts[0][2], "old code", "now")))
        if name == "a directory":
            expect("writes UI but names no recipe" in texts[0][2], "lint_design must have said something for the comparison to mean something")
    for root in (c, old):  # as they were, for the cases after this one
        p = root / ".uak/PROJECT.md"
        p.write_text(re.sub(r"(?m)^UI-Paths:.*\n", "", p.read_text(encoding="utf-8")), encoding="utf-8", newline="\n")
    return "%d cases and 5 UI-Paths the same as the old code; %d conflict lines; awk %s" % (total, seen, version)


def plan_check_is_the_same(r):
    """`uak plan FILE --check` (owner_conflicts with the plan's IDs, over the backlog plus the plan) says the same."""
    from test_coordination import config, hack
    f = r.fixture("oc-plan", paths={"HACK-001": "src/one/", "HACK-002": "src/two/", "HACK-003": "src/three/"}, count=2, owners={
        "src/one/": "HACK-001", "src/*/x.py": "HACK-002", "src/two/": "HACK-002", "src/": "HACK-003", "my dir/": "HACK-001"})
    config(f, Plan_Channel="claims")
    with_old_code(f.worktrees[1])
    with_memory(f.worktrees[1])
    plans = []
    for root in f.worktrees:  # the new code, the old code
        plan = root / "plan.md"
        plan.write_text("# Plan\n\n" + section("HACK-010", "src/one/new.py, src/y/x.py") + section("HACK-011", "src/two/z, my dir/a")
                        + section("HACK-012", "src/three/q", depends="HACK-003") + section("HACK-013", "elsewhere/")
                        + section("HACK-014", "src/one/n#func, $(touch PWN)")
                        + "\n".join("## HACK-%03d — t\n\n- **Priority:** P1\n- **Paths:** src/m%03d/\n- **Depends on:** None\n- **Verify:** true\n" % (i, i) for i in range(40, 50)),
                        encoding="utf-8")
        text = plan.read_text(encoding="utf-8").replace("- **Depends on:** None\n\n", "- **Depends on:** None\n- **Verify:** true\n\n")
        plan.write_text(text, encoding="utf-8")
        plans.append(plan)
    texts = [(out.returncode, same(out.stdout, root), same(out.stderr, root)) for root, out in zip(f.worktrees, both(
        lambda: hack(f, 0, "plan", plans[0], "--check", UAK_HUMAN="", allowed=None),
        lambda: hack(f, 1, "plan", plans[1], "--check", UAK_HUMAN="", UAK_AGENT="agent-1", allowed=None, **memory_env(r, "plan"))))]
    expect(texts[0] == texts[1], "plan --check printed other than the old code:\n%s" % unified(texts[1][1] + texts[1][2], texts[0][1] + texts[0][2], "old code", "now"))
    expect(texts[0][1].count("can never be claimed") >= 3, "the plan must warn for the comparison to mean something: " + texts[0][1][-600:])
    return "plan --check: %d warnings, as the old code" % texts[0][1].count("can never be claimed")


def programs(r, c, n):
    """(programs over an empty backlog, over n tasks), both with n OWNERS rows, of the new code; counted once for each n."""
    seen = r.__dict__.setdefault("oc_programs", {})
    if n in seen:
        return seen[n]
    empty = run(r, c, "# TASKS\n", owners(n), count=True)[3]
    code, out, err, started = run(r, c, backlog(n), owners(n), count=True)
    expect(code != 0 and conflicts(err) == 3, "lint over %d tasks must name HACK-003, HACK-004 and HACK-005 (exit %d): %s" % (n, code, err[-400:]))
    seen[n] = empty, started
    return seen[n]


def owner_conflicts_reads_each_path_once(r):
    """Four times the tasks and four times the rows start (nearly) the same programs more than an empty backlog with the
    same rows: no program belongs to a pair or to a path. (Other checks of lint start one program for each OWNERS row,
    and those are in the empty backlog's count too.)"""
    c = clones(r)[0]
    more = {}
    for n in (10, 40):
        empty, started = programs(r, c, n)
        more[n] = started - empty
    expect(more[10] > 0, "the counter saw nothing")
    expect(more[40] - more[10] <= 10, "10 tasks and 10 rows started %d programs more than an empty backlog, 40 and 40 started %d: "
           "expected a fixed start-up, not one program for each path" % (more[10], more[40]))
    return "programs more than an empty backlog: %s" % more


def no_memory(r):
    """What `run` gives, counted, for the old code over 15 tasks and 15 rows and for the slow way over 14 and 14, both asking
    everything themselves; run once, for the two cases that read it."""
    if not hasattr(r, "oc_no_memory"):
        _, old, slow = clones(r)
        shims(r)
        r.oc_no_memory = both(lambda: run(r, old, backlog(15), owners(15), count=True), lambda: run(r, slow, backlog(14), owners(14), count=True))
    return r.oc_no_memory


def forty_tasks_start_few_programs(r):
    c, old, _ = clones(r)
    empty, now = programs(r, c, 40)
    # The old code over 15 tasks and 15 rows shows the counter sees the problem (690 programs there, 4,800 over 40 and 40). It
    # has no memory here, so its output is also the check of the memory the_lint_output_is_the_same gives it.
    ocode, oout, oerr, before = no_memory(r)[0]
    (_, _, _, empty15), (code, out, err, _) = both(lambda: run(r, old, "# TASKS\n", owners(15), count=True), lambda: run(r, c, backlog(15), owners(15)))
    before -= empty15
    expect(before > 600, "the old code must show the problem (%d programs more than an empty backlog for 15 tasks and 15 rows): "
           "the counter is blind" % before)
    expect(now - empty <= SLACK, "40 tasks and 40 OWNERS rows started %d programs, %d more than on an empty backlog (%d): expected at "
           "most %d more (the old code started %d more for 15 and 15)" % (now, now - empty, empty, SLACK, before))
    expect((code, same(out, c), same(err, c)) == (ocode, same(oout, old), same(oerr, old)),
           "lint over 15 tasks and 15 rows printed other than the old code:\n%s"
           % unified(same(oout + oerr, old), same(out + err, c), "old code", "now"))
    return "40 tasks x 40 rows: %d programs, %d more than an empty backlog; the old code %d more for 15 and 15" % (now, now - empty, before)


TESTS = [owner_conflicts_reads_each_path_once, the_lint_output_is_the_same, plan_check_is_the_same, forty_tasks_start_few_programs]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    fails = 0
    with tempfile.TemporaryDirectory(prefix="uak-owner-conflicts-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        for test in TESTS:
            if args.case and test.__name__ not in args.case:
                continue
            try:
                print("PASS %s (%s)" % (test.__name__, test(runner)))
            except Exception as exc:  # noqa: BLE001
                fails += 1
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:12000]))
    print("OWNER_CONFLICTS_ONCE_RESULT %s failed=%d" % ("PASS" if not fails else "FAIL", fails))
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
