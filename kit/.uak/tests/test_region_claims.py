#!/usr/bin/env python3
"""UAK-204: two tasks can work in one file when they claim different regions of it (`PATH#NAME`, `PATH#block:NAME`,
`PATH#new:NAME`); a bare PATH is still the whole file.

  regions_are_found_in_python_shell_and_js  functions, classes, methods, nested functions, decorators and comments
                                            above, two definitions of one name, CRLF, shell here-documents and one-liners,
                                            JS functions and arrows; a file that does not parse is a sentence, never a crash
  a_marked_block_is_a_region                blocks in any text file; unbalanced, nested, duplicated markers are refused;
                                            a marker moved over code, changed or added is refused (checker and gate)
  disjoint_regions_can_be_claimed_together  alpha, beta and Gamma.run held at once; `uak next` offers a free region of a
                                            held file; `uak status` and its data show the regions
  whole_file_overlaps_every_region          the overlap rules by name (file, directory, Class/Class.method, blocks, new)
  a_missing_region_is_refused_at_plan       a name the base lacks (listing the ones it has), no parser, new that exists,
                                            a file that does not parse, an unknown region kind (the version sentence)
  change_outside_the_region_is_refused      `uak done` and the gate refuse a hunk outside the task's regions, naming it;
                                            straddling hunks, deleted held regions, mode changes, deleted files; a region
                                            of the task that grows over code it does not hold (a string, a call, an
                                            indentation, a moved brace) or changes how that code is read is refused
  new_code_needs_a_declared_new_region      new top-level code goes in PATH#new:NAME; two live claims cannot declare one
  refusal_names_the_holder_and_the_region   "HACK-004 overlaps HACK-003 (agent-3) on app/core.py#Gamma.run", and
                                            `uak wait --for free` returns on release; the holder gets one message
  two_region_tasks_merge_without_a_human    two region tasks land one after the other through the gate; a real textual
                                            conflict between regions goes to the human as today
  bare_paths_behave_as_before               normalize_paths and overlaps give the old answers for bare paths, the old
                                            overlap sentence, and no plan, claim, next or status of bare paths runs regions.py
UAK-209, rows of Markdown tables (`PATH#row:KEY`, `PATH#new:row:KEY`):
  rows_are_found_in_a_markdown_table        rows of every table; none in a fence, an HTML comment, a pipe line with no
                                            delimiter under it or a table with no leading pipe; CRLF; `regions.py list`
  a_row_key_is_a_whole_word                 KEY = the first cell's first word (it ends at a space, a tab, a comma or the
                                            cell's end); claim vs claims, done vs done-x, case; hostile KEYs refused
  a_missing_row_is_refused_at_plan          a KEY the base lacks (with the keys it has), not Markdown, new that exists
  disjoint_rows_can_be_claimed_together     two keys of one file at once; whole file, block, same key refused; wait --for free
  a_change_to_another_row_is_refused        rows changed, moved, removed, re-keyed, split or hidden outside the task's keys
  a_new_row_needs_a_declared_key            a row under a new KEY needs PATH#new:row:KEY; never a holder's KEY
  a_comment_between_rows_is_not_needed      adjacent rows of two tasks with no marker; a comment ends a table for the parser
  plans_without_rows_behave_as_before       UAK-204 values, overlaps and block sentences on Markdown files unchanged
UAK-222, a statement at the top of a file that gives a name its value (`PATH#NAME`, `PATH#new:NAME`):
  a_constant_is_a_region                    Python, JS and shell assignments with the comments above; the table of
                                            definitions unchanged; plan, done, new:, Reads and the gate resolve it
  a_table_of_many_lines_is_one_region       a list, a mapping, a string, an array, a $( ) over many lines; a statement
                                            whose end cannot be told is no region and says its line
  a_name_given_twice_is_refused             twice, +=, two arms of an if, a function too, several names in one statement
  a_loose_line_is_still_nobodys             an import, a call, an expression: refused, with the line, the whole file or
                                            an amend
  two_tasks_hold_two_constants_of_one_file  by name no overlap; the gate lands one beside the other; adjacent statements
  the_regions_of_the_kits_own_files_never_cross  every Python, shell and JS file of this repository: no two regions
                                            cross, every name resolves or is refused, a change in and next to a region
UAK-382, what means a wrong span, not counts that grow with the kit:
  growing_kit_files_need_no_new_bound       100 more functions, constants and refused names of each kind in a copy of a
                                            kit file of each language stay green: no kind of refusal keeps a count
  a_wrong_span_everywhere_is_still_red      a copy of regions.py with every Python span one line too long is red
  each_refusal_is_checked_by_the_other_reading  a refusal of any kind that the file does not show is red with its file and
                                            line: a value in a function body, a here-document or a string is not one at
                                            the top of the file (shell and JavaScript are read a second time, by position)
  a_shell_function_ends_where_the_reader_ends_it  the one allowance (amend of 2026-12-22): six files on which regions.py
                                            ends a shell function before bash does, or does not; the second reading agrees
                                            because it asks the reader for that end, pinned here by number; five ordinary
                                            functions with a here-document word the reader does not recognise are green

On Windows the scenes of NOT_ON_WINDOWS are not built (their reasons are there): the cases that need one print SKIP, or
PASS with what they checked before asking for it, and the result line counts the skips. `--windows-plan` does so anywhere.

Real Git, real `uak` (claims review mode) on local bare remotes; the gate's scope check through a harness that sources the
engine's libraries on a merge in a scratch repository; regions.py's finder and checker imported directly. Standard
library only. Run: python3 kit/.uak/tests/test_region_claims.py [--case NAME]."""
import argparse
import ast
import bisect
import concurrent.futures
import functools
import importlib.util
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_hack import Failure, Runner, expect, resolve_binary  # noqa: E402
from test_review_merge import approve, judge  # noqa: E402

PR = "https://github.com/org/repo/pull/1"
REFUSAL = "Conflict with current base; a human must resolve and request a new review"
CORE = '''"""Fixture module."""


def alpha():
    return "alpha"


def beta():
    return "beta"


class Gamma:
    def run(self):
        return "run"

    def stop(self):
        return "stop"


def delta():
    return "delta"
def epsilon():
    return "epsilon"
'''
NOTES = "# Notes\n\n<!-- uak-region:begin intro -->\nHello.\n<!-- uak-region:end intro -->\n\nThe end.\n"
# Review round 1 (kit-r2): two false allows, reproduced; and the class around them.
REVIEW_B0 = "# uak-region:begin A\nx = 1\n# uak-region:end A\ny = 2\ndef g():\n    return 1\n"
REVIEW_B1 = "# uak-region:begin A\nx = 1\ny = 2\ndef g():\n    evil()\n    return 1\n# uak-region:end A\n"
REVIEW_S0 = 'def f():\n    pass\ndef g():\n    """doc"""\n    return evil()\ndef h():\n    return 1\n'
REVIEW_S1 = "def f():\n    s = '''\ndef g():\n    \"\"\"doc\"\"\"\n    return evil()\n'''\ndef h():\n    return 1\n"
B_BASE = ("y = 0\n# uak-region:begin A\nx = 1\n# uak-region:end A\ndef g():\n    return 1\ndef f():\n    return 0\n"
          "# uak-region:begin C\nc = 3\n# uak-region:end C\nw = 2\n# uak-region:begin D\nd = 4\n# uak-region:end D\n")
B_MOVED_PURE = B_BASE.replace("# uak-region:end A\ndef g():\n    return 1\n", "def g():\n    return 1\n# uak-region:end A\n")
B_MOVED = B_MOVED_PURE.replace("    return 1\n", "    evil()\n    return 1\n")
SH_BASE = "f() {\n  a\n}\ng() {\n  b\n}\nh() {\n  c\n}\n"
JS_BASE = "function f() {\n  a();\n}\nfunction g() {\n  b();\n}\nfunction h() {\n  c();\n}\n"
PY_BASE = "def f():\n    return 1\ny = 2\ndef g():\n    return 2\nclass C:\n    x = 1\ndef k():\n    return 3\n"
# Review round 2: bytes, not text, so no checkout can change them. CR_BRANCH: `g`, not held, gains CRs (bash then
# fails on it: syntax error near unexpected token $'{\r'); N_BASE: a file with no parser, the task holds block A.
CR_BASE = b"f() {\n  echo f\n}\ng() {\n  echo g\n}\n"
CR_BRANCH = b"f() {\n  echo f\n}\ng() {\r\n  echo g\r\n}\r\n"
N_BASE = b"x\n\n# uak-region:begin A\na\n# uak-region:end A\nsecret\n\n\nlast\n"
# UAK-209: rows of Markdown tables. Lines 9-14 and 20-25 are rows; the fence (27-31), the HTML comment (33-37), a pipe
# line with no delimiter under it (39-40) and a table with no leading pipe (42-44) have none.
ROWS_MD = ("# CLI\n\n<!-- uak-region:begin intro -->\nIntro.\n<!-- uak-region:end intro -->\n\n"
           "| Command | What |\n|---|---|\n| `claim` | claims a task |\n| `done` | hands it in |\n| `wait` | waits |\n"
           "| `claims` | the claims branch |\n|\t`log`\t| tabbed |\n| `done-x` | not done |\n\n## Usage\n\n"
           "| Usage | Notes |\n| :--- | ---: |\n| `claim ID --branch B` | one |\n| `done ID --pr URL` | two |\n"
           "| `status [ID \\| --task ID]` | three |\n| `UAK_TASK`, `UAK_PORT` | four |\n| sprint: freeze | five |\n"
           "| `Claim` | case |\n\n```text\n| inside | a fence |\n|---|---|\n| claim | not a row |\n```\n\n"
           "<!--\n| Hidden | x |\n|---|---|\n| claim | hidden |\n-->\n\n| not a header |\n| not a delimiter |\n\n"
           "a | b\n---|---\nclaim | no leading pipe\n")
ROWS_WANT = {"row:claim": [(9, 9), (20, 20)], "row:done": [(10, 10), (21, 21)], "row:wait": [(11, 11)], "row:claims": [(12, 12)],
             "row:log": [(13, 13)], "row:done-x": [(14, 14)], "row:status": [(22, 22)], "row:UAK_TASK": [(23, 23)],
             "row:sprint:": [(24, 24)], "row:Claim": [(25, 25)]}
ROW_PATHS = {"HACK-001": "docs/cli.md#row:claim", "HACK-002": "docs/cli.md#row:done", "HACK-003": "docs/cli.md",
             "HACK-004": "docs/cli.md#block:intro", "HACK-005": "docs/cli.md#row:claim", "HACK-006": "docs/cli.md#new:row:zeta",
             "HACK-007": "docs/cli.md#new:row:zeta"}


def md_edit(text, line, new):
    """ROWS_MD with line `line` (1-based) replaced by `new` (None deletes it; a list inserts several lines)."""
    lines = text.split("\n")
    lines[line - 1:line] = [] if new is None else (new if isinstance(new, list) else [new])
    return "\n".join(lines)
PROJECT = ("# Fixture\nMode: sprint\nAutonomy: yes\nAuto-Merge: yes\nBacklog-Approved: yes\nBacklog-Proposed-Epoch: 1000000\n"
           "Freeze-Epoch: 9999999\nReview-Mode: claims\nEvents-Per-Session: 100000\nCheckpoint-Percent: 60\n"
           "Merge-Lease-Seconds: 1800\nMerge-Wait-Seconds: 600\nPlan-Channel: claims\n")

_lock = threading.Lock()
_results = {}
_mod = {}


def regions_module(r):
    with _lock:
        if "m" not in _mod:
            spec = importlib.util.spec_from_file_location("uak_regions", r.package / ".uak/bin/lib/regions.py")
            m = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(m)
            _mod["m"] = m
    return _mod["m"]


def write(repo, rel, data):
    target = repo / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data if isinstance(data, bytes) else data.encode("utf-8"))


def both(out):
    return out.stdout + out.stderr


# ---------------------------------------------------------------- harnesses (the engine's own shell functions)

LIB_HARNESS = r'''# $1 the engine's .uak/bin, $2 a scratch dir, $3 a corpus file (one Paths value a line), $4 old.sh (the previous
# normalize_paths/overlaps, renamed old_*). Prints, per value, the new and old normalized lines; then, per pair of values,
# the new and old overlap answers.
set -o pipefail
UAK_BIN=$1; T=$2
. "$UAK_BIN/lib/core.sh" && . "$UAK_BIN/lib/backlog.sh" || exit 9
[ -z "$4" ] || . "$4" || exit 9
n=0
while IFS= read -r v || [ -n "$v" ]; do
  n=$((n + 1)); normalize_paths "$v" > "$T/new-$n" 2> "$T/err-$n"; printf 'NORM %s new rc=%s %s\n' "$n" "$?" "$(tr '\n\t' '|>' < "$T/new-$n")"
  [ -z "$4" ] || { old_normalize_paths "$v" > "$T/old-$n" 2>/dev/null; printf 'NORM %s old rc=%s %s\n' "$n" "$?" "$(tr '\n' '|' < "$T/old-$n")"; }
  printf 'ERR %s %s\n' "$n" "$(tr '\n' ' ' < "$T/err-$n")"
done < "$3"
i=1
while [ "$i" -le "$n" ]; do
  j=1
  while [ "$j" -le "$n" ]; do
    if overlaps "$T/new-$i" "$T/new-$j"; then a=yes; else a=no; fi
    b=-; [ -z "$4" ] || { if old_overlaps "$T/old-$i" "$T/old-$j"; then b=yes; else b=no; fi; }
    printf 'OV %s %s %s %s %s\n' "$i" "$j" "$a" "$b" "$(overlap_on "$T/new-$i" "$T/new-$j" | tr '\t' '>')"
    j=$((j + 1))
  done
  i=$((i + 1))
done
'''

GATE_HARNESS = r'''# $1 the engine's .uak/bin, $2 the gate's clone at the base tip, $3 the base tip, $4 the task tip, $5 TXROOT, $6 TX (claims:
# claims/*.md of the other live tasks), $7 the task ID, $8 a backlog with its section. What rm_prepare_candidate does
# before the scope check: merge --no-ff --no-commit; then rm_gate_scope itself.
set -o pipefail
UAK_BIN=$1
for l in lib/core.sh uak-coordination lib/config.sh lib/backlog.sh lib/review-merge.sh lib/hints.sh; do . "$UAK_BIN/$l" || exit 9; done
RM_BUILD=$2 RM_BASE_TIP=$3 TXROOT=$5 TX=$6 ID=$7 BACKLOG=$8 RECORD=$5/no-record ROOT=$2 BASE=main NOW=1
git -C "$RM_BUILD" merge --no-ff --no-commit "$4" > "$TXROOT/merge.log" 2>&1 || { echo "VERDICT CONFLICT"; exit 0; }
if rm_gate_scope; then echo "VERDICT OK"; else echo "VERDICT OUT: $RM_REASON"; fi
'''

OLD_LIB = r'''# normalize_paths and overlaps as they were before UAK-204 (origin/main f722e0a8), renamed old_*.
old_normalize_paths() {
  # Accented capitals fold too (awk's tolower leaves UTF-8 bytes alone): Botón and BOTÓN are one file on macOS and
  # Windows. Byte-sequence replacements, the same under GNU and BSD sed.
  printf '%s\n' "$1" | sed 's/Á/á/g;s/É/é/g;s/Í/í/g;s/Ó/ó/g;s/Ú/ú/g;s/Ü/ü/g;s/Ñ/ñ/g;s/À/à/g;s/È/è/g;s/Ì/ì/g;s/Ò/ò/g;s/Ù/ù/g;s/Â/â/g;s/Ê/ê/g;s/Î/î/g;s/Ô/ô/g;s/Û/û/g;s/Ç/ç/g;s/Ã/ã/g;s/Õ/õ/g' | awk '
    BEGIN {bad=0}
    function emit(p,   n, seg, i, out, g) {
      gsub(sprintf("%c",96),"",p);
      sub(/^[[:space:]]*/,"",p); sub(/[[:space:]]*$/,"",p);
      sub(/[[:space:]]+\([^)]*\)$/,"",p);
      gsub(/\\/,"/",p); while(p ~ /^\.\//) sub(/^\.\//,"",p);
      gsub(/\/+/,"/",p);
      while(p ~ /\/\.\//) gsub(/\/\.\//,"/",p);
      sub(/\/\.$/,"",p); sub(/\/$/,"",p); p=tolower(p);
      if(p=="" || p ~ /^\// || p ~ /^[A-Za-z]:/ || p ~ /(^|\/)\.\.(\/|$)/) {bad=1; return}
      n=split(p,seg,"/"); out=""; g=0
      for(i=1;i<=n;i++) {
        if(seg[i] ~ /^\[.*\]$/) { out=out (out==""?"":"/") seg[i]; continue }
        if(seg[i] ~ /[*?[]/) { g=1; break }
        out=out (out==""?"":"/") seg[i]
      }
      if(out=="") out=".";
      print out;
    }
    function expand(p,   o, c, pre, body, post, n, alt, i) {
      o=index(p,"{"); if(!o) { emit(p); return }
      c=index(substr(p,o),"}"); if(!c) { emit(p); return }
      pre=substr(p,1,o-1); body=substr(p,o+1,c-2); post=substr(p,o+c)
      n=split(body,alt,"\001"); for(i=1;i<=n;i++) expand(pre alt[i] post)
    }
    {
      line=$0; out=""; depth=0
      for(i=1;i<=length(line);i++) { ch=substr(line,i,1)
        if(ch=="{") depth++; else if(ch=="}" && depth>0) depth--
        if(ch=="," && depth>0) ch="\001"
        out=out ch }
      n=split(out,a,",");
      for(i=1;i<=n;i++) expand(a[i]);
    }
    END {exit bad}' | sort -u
}
old_overlaps() {
  awk 'NR==FNR {a[++n]=$0;next}
    {for(i=1;i<=n;i++) if(a[i]=="." || $0=="." || a[i]==$0 ||
      index(a[i],$0 "/")==1 || index($0,a[i] "/")==1) exit 1}' "$1" "$2"
  [ "$?" -eq 1 ]
}
'''


def harness(r, name, text):
    h = r.scratch / name
    with _lock:
        if not h.exists():
            h.write_text(text, encoding="utf-8", newline="\n")
    return h


def lib_run(r, name, values, old=False):
    d = r.scratch / ("lib-" + name)
    d.mkdir(parents=True)
    corpus = d / "corpus.txt"
    corpus.write_text("".join(v + "\n" for v in values), encoding="utf-8", newline="\n")
    old_sh = ""
    if old:
        old_sh = harness(r, "old-lib.sh", OLD_LIB).as_posix()
    out = r.run([r.bash, harness(r, "lib-harness.sh", LIB_HARNESS).as_posix(), (r.package / ".uak/bin").as_posix(),
                 d.as_posix(), corpus.as_posix(), old_sh], timeout=600)
    norm, err, ov = {}, {}, {}
    for line in out.stdout.splitlines():
        p = line.split(" ", 4)
        if p[0] == "NORM":
            rest = line.split(" ", 3)[3]
            norm[(int(p[1]), p[2])] = rest
        elif p[0] == "ERR":
            err[int(p[1])] = line.split(" ", 2)[2] if len(line.split(" ", 2)) > 2 else ""
        elif p[0] == "OV":
            q = line.split(" ", 5)
            ov[(int(q[1]), int(q[2]))] = (q[3], q[4], q[5] if len(q) > 5 else "")
    return norm, err, ov


def gate_case(r, name, task_paths, tip_changes, moved=None, others=None, base_extra=None):
    """A scratch repository: base (app/core.py, notes.md), the task's commit on a branch, the base's own later commit;
    the harness merges the task into the base tip and runs the gate's scope check. others: {ID: Paths} live claims."""
    d = r.scratch / ("gate-" + name)
    repo, tmp, tx = d / "repo", d / "tmp", d / "tx"
    (tx / "claims").mkdir(parents=True)
    tmp.mkdir()
    repo.mkdir()
    r.g(repo, "init", "-q")
    r.g(repo, "config", "user.name", "gate")
    r.g(repo, "config", "user.email", "gate@example.test")
    r.g(repo, "symbolic-ref", "HEAD", "refs/heads/main")

    def commit(changes, message):
        for rel, data in changes.items():
            if data is None:
                r.g(repo, "rm", "-q", "--", rel)
            elif data != "+x":
                write(repo, rel, data)
        r.g(repo, "add", "-A")
        for rel, data in changes.items():
            if data == "+x":  # the index mode, whatever the file system keeps (Windows has no x bit)
                os.chmod(repo / rel, os.stat(repo / rel).st_mode | stat.S_IXUSR)
                r.g(repo, "update-index", "--chmod=+x", "--", rel)
        r.g(repo, "commit", "-q", "--allow-empty", "-m", message)
        return r.g(repo, "rev-parse", "HEAD").stdout.strip()

    commit(dict({"README.md": "fixture\n", "app/core.py": CORE, "notes.md": NOTES, "app/a#b.txt": "hash\n"}, **(base_extra or {})), "base")
    r.g(repo, "checkout", "-q", "-b", "task")
    tip = commit(tip_changes, "task")
    r.g(repo, "checkout", "-q", "-f", "main")
    base = commit(moved or {}, "moved")
    r.g(repo, "checkout", "-q", "--detach", base)
    backlog = d / "TASKS.md"
    backlog.write_text("# TASKS\n\n## HACK-001 — a task\n\n- **Priority:** P0\n- **Paths:** %s\n- **Depends on:** None\n"
                       "- **Verify:** true\n" % task_paths, encoding="utf-8")
    for oid, paths in (others or {}).items():
        (tx / "claims" / (oid + ".md")).write_text("ID: %s\nOwner: agent-9\nState: CLAIMED\nPaths: %s\n" % (oid, paths), encoding="utf-8")
    out = r.run([r.bash, harness(r, "gate-harness.sh", GATE_HARNESS).as_posix(), (r.package / ".uak/bin").as_posix(),
                 repo.as_posix(), base, tip, tmp.as_posix(), tx.as_posix(), "HACK-001", backlog.as_posix()], allowed=None, timeout=300)
    verdict = [l for l in out.stdout.splitlines() if l.startswith("VERDICT")]
    expect(len(verdict) == 1, "gate %s: one verdict, got: %s" % (name, both(out)[-3000:]))
    return verdict[0]


# ---------------------------------------------------------------- fixtures with real uak

def uak(r, f, index, *args, now, env=None, timeout=400):
    e = {"UAK_AGENT": "agent-%d" % (index + 1), "UAK_NOW": str(now), "UAK_REMOTE": "origin", "UAK_HUMAN": ""}
    e.update(env or {})
    return r.run([r.bash, ".uak/bin/uak", *map(str, args)], cwd=f.worktrees[index], env=e, allowed=None, timeout=timeout)


def py_shim(r):
    """python3, python and py first in PATH, each logging its arguments before running the real one: which commands
    start regions.py."""
    d = r.scratch / "py-shim"
    log = r.scratch / "py-shim.log"
    with _lock:
        if not d.exists():
            d.mkdir()
            real = Path(sys.executable).as_posix()
            for n in ("python3", "python", "py"):
                p = d / n
                p.write_text('#!/bin/sh\nprintf "%%s\\n" "$*" >> "%s"\nexec "%s" "$@"\n' % (log.as_posix(), real), encoding="utf-8", newline="\n")
                p.chmod(p.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    sep = ";" if os.name == "nt" else ":"
    return {"PATH": d.as_posix() + sep + r.env.get("PATH", "")}, log


def board(r, name, paths, count, files=None, project=None):
    f = r.fixture("rc-" + name, paths=paths, count=count)
    (f.seed / ".uak/PROJECT.md").write_text(project or PROJECT, encoding="utf-8")
    for rel, text in dict({"app/core.py": CORE, "notes.md": NOTES, "app/broken.py": "def x(:\n    pass\n"}, **(files or {})).items():
        write(f.seed, rel, text)
    r.g(f.seed, "add", "-A")
    r.g(f.seed, "commit", "-m", "Configure the fixture")
    r.g(f.seed, "push", "origin", "main")
    for wt in f.worktrees:
        r.g(wt, "fetch", "origin", "main")
        r.g(wt, "merge", "-q", "--ff-only", "origin/main")
    return f


def claim(r, f, index, task, now=1000000, env=None):
    return uak(r, f, index, "claim", task, "--branch", f.branches[index], "--worktree", f.worktrees[index].as_posix(),
               "--next", "Implement it", now=now, env=env)


def plan_task(tid, paths):
    return ("## %s — a task\n\n- **Priority:** P1\n- **Paths:** %s\n- **Depends on:** None\n"
            "- **Verify:** .uak/bin/smoke --package-only\n\n" % (tid, paths))


def plan(r, f, body, *flags, now=1000300, env=None):
    path = f.worktrees[0] / ("plan-%d.md" % time.monotonic_ns())
    path.write_text("# Wave\n\n" + body, encoding="utf-8")
    return uak(r, f, 0, "plan", path.as_posix(), *flags, now=now, env=dict({"UAK_HUMAN": "joahan"}, **(env or {})))


BOARD_PATHS = {"HACK-001": "app/core.py#alpha", "HACK-002": "app/core.py#beta", "HACK-003": "app/core.py#Gamma.run",
               "HACK-004": "app/core.py#Gamma", "HACK-005": "app/core.py", "HACK-006": "app/core.py#new:helper",
               "HACK-007": "`app/core.py#new:helper` (new)", "HACK-008": "src/one.txt", "HACK-009": "src/one.txt"}


def scene_board(r):
    """Seven identities on one board: region claims side by side, refusals, next, status, wait, plan."""
    f = board(r, "board", BOARD_PATHS, 7)
    shim, log = py_shim(r)
    res = {"f": f}
    # Bare paths first, with the python shim: nothing of them starts regions.py.
    res["bare1"] = claim(r, f, 5, "HACK-008", env=shim)
    res["bare2"] = claim(r, f, 6, "HACK-009", now=1000001, env=shim)
    res["bare_status"] = uak(r, f, 5, "status", now=1000002, env=shim)
    res["bare_next"] = uak(r, f, 6, "next", now=1000003, env=shim)
    res["bare_plan"] = plan(r, f, plan_task("HACK-030", "src/thirty.txt"), now=1000004, env=shim)
    res["bare_log"] = log.read_text(encoding="utf-8") if log.exists() else ""
    res["c1"] = claim(r, f, 0, "HACK-001", now=1000010)
    res["c2"] = claim(r, f, 1, "HACK-002", now=1000011)
    res["c3"] = claim(r, f, 2, "HACK-003", now=1000012)
    res["c4"] = claim(r, f, 3, "HACK-004", now=1000013)
    res["c5"] = claim(r, f, 3, "HACK-005", now=1000014)
    res["next4"] = uak(r, f, 3, "next", now=1000015, env={"UAK_DEDUPE": "off"})
    res["status"] = uak(r, f, 0, "status", now=1000016)
    meta, data = r.scratch / "board-meta", r.scratch / "board-data"
    meta.write_text("", encoding="utf-8")
    data.write_text("", encoding="utf-8")
    res["status_data_run"] = uak(r, f, 0, "status", now=1000017, env={"UAK_JSON_META": meta.as_posix(), "UAK_JSON_DATA": data.as_posix()})
    res["status_data"] = data.read_text(encoding="utf-8")
    wait_env = {"UAK_WAIT_EVERY": "1"}
    res["wait1"] = uak(r, f, 3, "wait", "HACK-003", "--for", "free", "app/core.py#Gamma", "--timeout", "2", now=1000020, env=wait_env)
    res["wait2"] = uak(r, f, 3, "wait", "HACK-003", "--for", "free", "app/core.py#Gamma", "--timeout", "2", now=1000021, env=wait_env)
    res["log_after_waits"] = f.show("inbox/log.md")
    res["release3"] = uak(r, f, 2, "release", "HACK-003", now=1000030)
    res["wait3"] = uak(r, f, 3, "wait", "HACK-003", "--for", "free", "app/core.py#Gamma", "--timeout", "5", now=1000031, env=wait_env)
    res["c4b"] = claim(r, f, 3, "HACK-004", now=1000032)
    res["c6"] = claim(r, f, 4, "HACK-006", now=1000033)
    res["release8"] = uak(r, f, 5, "release", "HACK-008", now=1000034)
    res["c7"] = claim(r, f, 5, "HACK-007", now=1000035)
    # Plan: every problem of a region list in one --check, then a publish and an amend.
    bad = (plan_task("HACK-020", "app/core.py#nope") + plan_task("HACK-021", "notes.md#alpha") +
           plan_task("HACK-022", "app/core.py#new:alpha") + plan_task("HACK-023", "app/broken.py#x") +
           plan_task("HACK-024", "app/core.py#zone:x") + plan_task("HACK-025", "app/missing.py#x") +
           plan_task("HACK-027", "app/a#b.txt"))
    res["plan_bad"] = plan(r, f, bad, "--check", now=1000040, env=shim)
    res["plan_log"] = log.read_text(encoding="utf-8") if log.exists() else ""
    res["plan_ok"] = plan(r, f, plan_task("HACK-026", "notes.md#block:intro, app/core.py#new:helper2,#Gamma.stop, app/a\\#b.txt"), now=1000041)
    res["plan_amend"] = plan(r, f, plan_task("HACK-026", "app/core.py#nope2"), "--amend", now=1000042)
    return res


def ship(r, f, index, task, files, now, push_done=True):
    out = claim(r, f, index, task, now=now)
    expect(out.returncode == 0, "claim %s: %s" % (task, both(out)))
    wt = f.worktrees[index]
    for rel, text in files.items():
        write(wt, rel, text)
    r.g(wt, "add", "-A")
    r.g(wt, "commit", "-m", "Implement " + task)
    r.g(wt, "push", "origin", f.branches[index])
    tip = r.g(wt, "rev-parse", "HEAD").stdout.strip()
    if not push_done:
        return tip, None
    done = uak(r, f, index, "done", task, "--pr", PR, "--evidence", "Fixture acceptance", now=now + 10)
    return tip, done


def redo(r, f, index, task, files, now):
    wt = f.worktrees[index]
    for rel, text in files.items():
        write(wt, rel, text)
    r.g(wt, "add", "-A")
    r.g(wt, "commit", "-m", "Again " + task)
    r.g(wt, "push", "origin", f.branches[index])
    return uak(r, f, index, "done", task, "--pr", PR, "--evidence", "Fixture acceptance", now=now)


def scene_done(r):
    """`uak done` on a region claim: a change in another region, one outside every region, then only its own region;
    a task that declares a new region adds a function there."""
    f = board(r, "done", {"HACK-001": "app/core.py#alpha", "HACK-002": "app/core.py#beta,#new:helper"}, 2)
    res = {"f": f}
    alpha = CORE.replace('return "alpha"', 'return "ready-alpha"')
    _, res["other_region"] = ship(r, f, 0, "HACK-001", {"app/core.py": alpha.replace('return "beta"', 'return "B"')}, 1000000)
    res["outside"] = redo(r, f, 0, "HACK-001", {"app/core.py": alpha + "Z = 1\n"}, 1000020)
    res["inside"] = redo(r, f, 0, "HACK-001", {"app/core.py": alpha}, 1000030)
    helper = CORE.replace('return "beta"', 'return "ready-beta"').replace(
        'class Gamma:', 'def helper():\n    return "helper"\n\n\nclass Gamma:')
    _, res["new_ok"] = ship(r, f, 1, "HACK-002", {"app/core.py": helper}, 1000040)
    return res


def scene_merge(r):
    """Three region tasks of one file, claimed side by side, approved; the gate lands epsilon, refuses delta (its last
    line touches epsilon's first: a real textual conflict), then lands alpha, behind the base, without a human."""
    paths = {"HACK-001": "app/core.py#alpha", "HACK-002": "app/core.py#epsilon", "HACK-003": "app/core.py#delta"}
    f = r.fixture("rc-merge", paths=paths, count=3)
    tasks = (f.seed / ".uak/TASKS.md").read_text(encoding="utf-8").split("## ")
    for i, part in enumerate(tasks):
        for t, word in (("HACK-001", "alpha"), ("HACK-002", "epsilon"), ("HACK-003", "delta")):
            if part.startswith(t):
                tasks[i] = part.replace(".uak/bin/smoke --package-only", "grep -q ready-%s app/core.py" % word)
    (f.seed / ".uak/TASKS.md").write_text("## ".join(tasks), encoding="utf-8")
    (f.seed / ".uak/PROJECT.md").write_text(PROJECT, encoding="utf-8")
    (f.seed / ".uak/bin/smoke").write_text(
        "#!/usr/bin/env bash\nset -eu\ncd \"$(dirname \"$0\")/../..\"\nbash -n .uak/bin/uak\npython3 -c 'import ast,sys; ast.parse(open(\"app/core.py\").read())' 2>/dev/null || python -c 'import ast; ast.parse(open(\"app/core.py\").read())'\n"
        "echo FIXTURE_PRODUCT_PASS\n", encoding="utf-8")
    write(f.seed, "app/core.py", CORE)
    r.g(f.seed, "add", "-A")
    r.g(f.seed, "commit", "-m", "Configure the fixture")
    r.g(f.seed, "push", "origin", "main")
    for wt in f.worktrees:
        r.g(wt, "fetch", "origin", "main")
        r.g(wt, "merge", "-q", "--ff-only", "origin/main")
    judge(f)
    res = {"f": f}
    edits = {"HACK-001": CORE.replace('return "alpha"', 'return "ready-alpha"'),
             "HACK-002": CORE.replace("def epsilon():", "def epsilon():  # ready-epsilon"),
             "HACK-003": CORE.replace('return "delta"', 'return "ready-delta"')}
    for i, t in enumerate(("HACK-001", "HACK-002", "HACK-003")):
        tip, done = ship(r, f, i, t, {"app/core.py": edits[t]}, 1000000 + 100 * i)
        expect(done.returncode == 0, "done %s: %s" % (t, both(done)))
        approve(f, t, tip, now=1000000 + 100 * i + 11)
        res["tip-" + t] = tip
    res["m2"] = uak(r, f, 1, "merge", "HACK-002", now=1000400)
    res["m3"] = uak(r, f, 2, "merge", "HACK-003", now=1000410)
    res["m1"] = uak(r, f, 0, "merge", "HACK-001", now=1000420)
    res["main"] = r.g(f.remote, "show", "main:app/core.py").stdout
    res["rec1"] = f.show("tasks/HACK-001.md")
    res["rec2"] = f.show("tasks/HACK-002.md")
    res["rec3"] = f.show("tasks/HACK-003.md")
    res["queue3"] = r.g(f.remote, "show", "claims:queue/HACK-003.md", allowed=None).stdout
    res["queue1"] = r.g(f.remote, "show", "claims:queue/HACK-001.md", allowed=None).stdout
    return res


def scene_rows(r):
    """UAK-209 on a real board: rows of docs/cli.md claimed side by side, the refusals, wait, done and plan."""
    f = board(r, "rows", ROW_PATHS, 5, files={"docs/cli.md": ROWS_MD})
    cli, wait_env = "docs/cli.md", {"UAK_WAIT_EVERY": "1"}
    res = {"f": f}
    res["c1"] = claim(r, f, 0, "HACK-001", now=1000000)
    res["c2"] = claim(r, f, 1, "HACK-002", now=1000001)
    res["c3"] = claim(r, f, 2, "HACK-003", now=1000002)
    res["c4"] = claim(r, f, 2, "HACK-004", now=1000003)
    res["c5"] = claim(r, f, 2, "HACK-005", now=1000004)
    res["status"] = uak(r, f, 0, "status", now=1000005)
    res["wait1"] = uak(r, f, 2, "wait", "HACK-001", "--for", "free", cli + "#row:claim", "--timeout", "2", now=1000006, env=wait_env)
    res["c6"] = claim(r, f, 3, "HACK-006", now=1000007)
    res["c7"] = claim(r, f, 4, "HACK-007", now=1000008)
    # HACK-002 holds the rows of `done`: a change to a row of `claim` (HACK-001's) is refused, its own rows pass.
    res["d_other"] = redo(r, f, 1, "HACK-002", {cli: md_edit(ROWS_MD, 9, "| `claim` | CLAIMS |")}, 1000020)
    res["d_own"] = redo(r, f, 1, "HACK-002", {cli: md_edit(md_edit(ROWS_MD, 10, "| `done` | DONE |"), 21, "| `done ID` | X |")}, 1000030)
    # HACK-006 declares new:row:zeta: a row under another key is refused, a row of zeta passes.
    res["n_bad"] = redo(r, f, 3, "HACK-006", {cli: md_edit(ROWS_MD, 12, ["| `claims` | the claims branch |", "| `eta` | new |"])}, 1000040)
    res["n_ok"] = redo(r, f, 3, "HACK-006", {cli: md_edit(ROWS_MD, 12, ["| `claims` | the claims branch |", "| `zeta` | new |"])}, 1000050)
    res["release1"] = uak(r, f, 0, "release", "HACK-001", now=1000060)
    res["wait2"] = uak(r, f, 2, "wait", "HACK-001", "--for", "free", cli + "#row:claim", "--timeout", "5", now=1000061, env=wait_env)
    res["c5b"] = claim(r, f, 2, "HACK-005", now=1000062)
    bad = (plan_task("HACK-020", cli + "#row:nope") + plan_task("HACK-021", "app/core.py#row:alpha") +
           plan_task("HACK-022", cli + "#new:row:claim") + plan_task("HACK-023", cli + "#row:inside"))
    res["plan_bad"] = plan(r, f, bad, "--check", now=1000070)
    res["plan_hostile"] = plan(r, f, plan_task("HACK-024", cli + "#row:a$(touch${IFS}pwned)"), "--check", now=1000071)
    res["pwned"] = any(p.name == "pwned" for wt in f.worktrees for p in wt.iterdir())
    res["plan_ok"] = plan(r, f, plan_task("HACK-025", cli + "#row:wait,#new:row:theta"), now=1000072)
    return res


SCENES = {"board": scene_board, "done": scene_done, "merge": scene_merge, "rows": scene_rows}
# UAK-382 (amend of 2026-12-22, c): what Windows does not build. Every `uak`, git or bash a scene starts costs one to two
# seconds there, and the four scenes were 113 to 183 s of the file's 292 s (run 50990085589). Windows builds the scenes
# whose answers could differ there and runs every case that starts no scene (regions.py on CRLF and bytes, the overlap
# rules in bash, the gate's scope check through bash, the kit's own files); Linux and macOS build and run everything.
NOT_ON_WINDOWS = {
    "merge": "three region tasks landed by `uak merge`: what is particular to regions there is the gate's scope check, "
             "which Windows runs through bash in the gate cases of a_marked_block_is_a_region, "
             "change_outside_the_region_is_refused, a_change_to_another_row_is_refused and "
             "two_tasks_hold_two_constants_of_one_file; the landing itself reads no path form and no line ending of its own",
    "rows": "row claims on a real board repeat for `#row:KEY` the claim, wait, done and plan that the board and done scenes "
            "run on Windows for `#NAME`; what is particular to rows (keys, tables, CRLF, hostile keys in bash) runs on "
            "Windows in rows_are_found_in_a_markdown_table, a_row_key_is_a_whole_word and the checker and gate cases"}
# The cases that have checked this much before they ask for a scene Windows does not build: they pass there, saying so.
PART_ON_WINDOWS = {"a_change_to_another_row_is_refused": "the checker cases, the joined tables and the gate both ways ran",
                   "a_new_row_needs_a_declared_key": "the checker cases ran"}
_not_here, _built = {}, {}


class Elsewhere(Exception):
    """A case asked for a scene this system does not build: the reason, from NOT_ON_WINDOWS."""


def scene(name):
    if name in _not_here:
        raise Elsewhere(_not_here[name])
    if name in _built:
        _built[name].wait()  # the scenes are built while the cases that need none run
    res = _results.get(name)
    if res is None:
        raise Failure("the %s scene was not built" % name)
    if isinstance(res, Exception):
        raise Failure("the %s scene failed: %s" % (name, str(res)[:3000]))
    return res


def field(text, key):
    for line in text.splitlines():
        if line.startswith(key + ": "):
            return line[len(key) + 2:]
    return ""


# ---------------------------------------------------------------- tests

PY = '''import os


# about alpha
@decorated
@twice(1)
def alpha():
    return 1


def beta():
    def inner():
        return 2
    return inner()


class Gamma:
    """A class."""

    def run(self):
        return 3

    async def stop(self):
        return 4


if os.name == "nt":
    def twin():
        return "nt"
else:
    def twin():
        return "posix"

X = 5
'''


def regions_are_found_in_python_shell_and_js(r):
    m = regions_module(r)
    regs, kind, _ = m.find_regions("app/core.py", PY)
    expect(kind == "python", "python kind: %s" % kind)
    want = {"alpha": [(4, 8)], "beta": [(11, 14)], "beta.inner": [(12, 13)], "Gamma": [(17, 24)], "Gamma.run": [(20, 21)],
            "Gamma.stop": [(23, 24)], "twin": [(28, 29), (31, 32)]}
    expect(regs == want, "Python regions (comments and decorators above, nested, methods, async, one name twice): %s" % regs)
    crlf, _, _ = m.find_regions("app/core.py", PY.replace("\n", "\r\n"))
    expect(crlf == want, "a CRLF file has the same regions: %s" % crlf)
    sh = ("#!/usr/bin/env bash\n# one\none() {\n  echo 1\n}\nfunction two {\n  cat <<EOF\nnot() {\nEOF\n  echo 2\n}\n"
          "three() { echo 3; }\nfour()\n{\n  echo 4\n}\nouter() {\n  inner() {\n    :\n  }\n}\n")
    regs, kind, _ = m.find_regions("bin/tool", sh)
    expect(kind == "shell", "a bash shebang is shell: %s" % kind)
    expect(regs == {"one": [(2, 5)], "two": [(6, 11)], "three": [(12, 12)], "four": [(13, 16)], "outer": [(17, 21)],
                    "outer.inner": [(18, 20)]}, "shell regions (not the shebang, not a here-document): %s" % regs)
    js = ("// load\nexport async function load(a) {\n  return a;\n}\nconst add = (a, b) => a + b;\n"
          "module.exports.mul = function (a, b) {\n  return a * b;\n};\nexport class Box {\n  open() {}\n}\nlet x = 1;\n")
    regs, kind, _ = m.find_regions("web/app.js", js)
    expect(regs == {"load": [(1, 4)], "add": [(5, 5)], "module.exports.mul": [(6, 8)], "Box": [(9, 11)]},
           "JS regions: %s" % regs)
    # A file that does not parse, or a lone CR: a sentence, never a crash, never a region list.
    for name, text, words in (("bad.py", "def f(:\n  pass\n", "does not parse as Python (line 1"),
                              ("cr.py", "def f():\r    return 1\n", "carriage return without a line feed")):
        try:
            m.find_regions(name, text)
            raise Failure("%s must be refused" % name)
        except m.Refused as exc:
            expect(words in str(exc), "%s: %s" % (name, exc))
    p = r.scratch / "cli-bad.py"
    p.write_text("def f(:\n", encoding="utf-8")
    out = r.run([sys.executable, (r.package / ".uak/bin/lib/regions.py").as_posix(), "list", p.as_posix()], allowed=None)
    expect(out.returncode == 1 and "Traceback" not in both(out) and "does not parse" in out.stdout, "the CLI: %s" % both(out))
    return "Python, shell, JS, CRLF; a broken file is one sentence"


def a_marked_block_is_a_region(r):
    m = regions_module(r)
    regs, kind, _ = m.find_regions("notes.md", NOTES)
    expect(kind is None and regs == {"block:intro": [(3, 5)]}, "a block in Markdown (no parser): %s %s" % (kind, regs))
    regs, _, _ = m.find_regions("app/x.py", "# uak-region:begin top\nA = 1\n# uak-region:end top\n\n\ndef f():\n    pass\n")
    expect(regs == {"block:top": [(1, 3)], "f": [(6, 7)]}, "a block in Python beside functions: %s" % regs)
    for text, words in (("uak-region:begin a\n", "never ends it"), ("uak-region:end a\n", "no begin a open"),
                        ("uak-region:begin a\nuak-region:begin b\nuak-region:end b\nuak-region:end a\n", "do not nest"),
                        ("uak-region:begin a\nuak-region:end a\nuak-region:begin a\nuak-region:end a\n", "twice")):
        try:
            m.find_regions("x.txt", text)
            raise Failure("markers %r must be refused" % text)
        except m.Refused as exc:
            expect(words in str(exc), "%r: %s" % (text, exc))
    # Only a block of a file with no parser can be claimed, and a change inside it is allowed, outside it is not.
    new = NOTES.replace("Hello.", "Hello, world.")
    expect(m.check_file("notes.md", NOTES, new, ["block:intro"], [], "HACK-001") == [], "an edit inside the block")
    errs = m.check_file("notes.md", NOTES, new.replace("The end.", "The end!"), ["block:intro"], [], "HACK-001")
    expect(len(errs) == 1 and "outside every region" in errs[0], "an edit outside the block: %s" % errs)
    gate = gate_case(r, "block", "notes.md#block:intro", {"notes.md": new})
    expect(gate == "VERDICT OK", "the gate takes an edit inside the block: %s" % gate)
    # Review round 1: a block is where the base and its unchanged markers put it. Moving an end marker over code the
    # task does not hold (no line of that code changes: a pure insertion of the marker) is refused, naming that code.
    held = [("HACK-002 (agent-2)", "g")]
    cases = [  # (name, own, new text, None = allowed or words of the refusal)
        ("end-moved-over-g", ["block:A"], B_MOVED_PURE, "lines 5-6 of the base, in region g, not a region of HACK-001, left its place"),
        ("end-moved-names-block", ["block:A"], B_MOVED_PURE, "app/b.py#block:A of HACK-001 now spans them"),
        ("end-moved-held", ["block:A"], B_MOVED, "the branch changes app/b.py#g (lines 5-6 of the base, lines 4-6 of the branch), which HACK-002 (agent-2) holds"),
        ("grows-between-markers", ["block:A"], B_BASE.replace("x = 1\n", "x = 1\nx2 = 2\n\n"), None),
        ("outside-moved-in", ["block:A"], B_BASE.replace("y = 0\n# uak-region:begin A\n", "# uak-region:begin A\ny = 0\n"),
         "line 1 of the base, outside every region, left its place outside the regions of HACK-001: app/b.py#block:A of HACK-001 now spans them"),
        ("marker-renamed", ["block:A"], B_BASE.replace("begin A", "begin B").replace("end A", "end B"), "the branch adds, removes or changes the marker lines of a block"),
        ("marker-added-in-own", ["f"], B_BASE.replace("    return 0\n", "    # uak-region:begin Z\n    return 0\n    # uak-region:end Z\n"),
         "the branch adds, removes or changes the marker lines of a block (line 8 of the branch `# uak-region:begin Z`"),
        ("new-block-wraps-code", ["new:N"], B_BASE.replace("y = 0\n", "# uak-region:begin N\ny = 0\n# uak-region:end N\n"),
         "line 1 of the base, outside every region, left its place outside the regions of HACK-001: app/b.py#new:N of HACK-001 now spans them"),
        ("paren-between-blocks", ["block:C", "block:D"], B_BASE.replace("c = 3\n", "c = dict(\n").replace("d = 4\n", ")\n"),
         "the branch reads line 12 (line 12 of the base), outside every region, in another context than the base"),
    ]
    for name, own, new_b, words in cases:
        errs = m.check_file("app/b.py", B_BASE, new_b, own, held, "HACK-001")
        if words is None:
            expect(errs == [], "%s must be allowed: %s" % (name, errs))
        else:
            expect(errs and any(words in e for e in errs), "%s must be refused with %r: %s" % (name, words, errs))
    errs = m.check_file("app/b.py", REVIEW_B0, REVIEW_B1, ["block:A"], held, "HACK-001")
    expect(errs and any("in region g, not a region of HACK-001, left its place" in e for e in errs), "the reviewer's reproduction: %s" % errs)
    gate = gate_case(r, "block-end-moved", "app/b.py#block:A", {"app/b.py": REVIEW_B1}, others={"HACK-002": "app/b.py#g"},
                     base_extra={"app/b.py": REVIEW_B0})
    expect("Change outside the regions of HACK-001" in gate and "in region g, not a region of HACK-001" in gate,
           "the gate refuses an end marker moved over g: %s" % gate)
    return "block found; unbalanced, nested, duplicated refused; checked; %d moved-marker cases and the gate" % len(cases)


def disjoint_regions_can_be_claimed_together(r):
    res = scene("board")
    for k in ("c1", "c2", "c3"):
        expect(res[k].returncode == 0 and "OK claim" in res[k].stdout, "%s: %s" % (k, both(res[k])))
    nxt = both(res["next4"])
    expect("HACK-006" in nxt and "HACK-004" not in nxt.split("CONFLICT")[0].split("\n")[0], "next offers HACK-006, a free region of the held app/core.py: %s" % nxt)
    st = res["status"].stdout
    for t, region in (("HACK-001", "app/core.py#alpha"), ("HACK-002", "app/core.py#beta"), ("HACK-003", "app/core.py#Gamma.run")):
        line = [l for l in st.splitlines() if l.startswith(t + " |")]
        expect(line and line[0].endswith("| regions: " + region), "status shows %s's region: %s" % (t, st))
    rows = [l.split("\t") for l in res["status_data"].splitlines() if l.startswith("task\t")]
    by = {row[1]: row for row in rows}
    expect(by.get("HACK-001", [""] * 10)[-1] == "app/core.py#alpha" and len(by["HACK-001"]) == 10,
           "the data form has the regions as a 10th field: %s" % by.get("HACK-001"))
    expect(len(by.get("HACK-008", [])) == 6, "a bare-path row keeps its 6 fields: %s" % by.get("HACK-008"))
    expect(res["c4b"].returncode == 0, "Gamma once Gamma.run is released: %s" % both(res["c4b"]))
    return "alpha, beta, Gamma.run together; next offers HACK-006; status and data show regions"


def whole_file_overlaps_every_region(r):
    values = ["app/core.py", "app/core.py#alpha", "app/core.py#beta", "app/core.py#Gamma", "app/core.py#Gamma.run",
              "app/core.py#new:helper", "app/core.py#new:helper", "app/core.py#block:top", "app/core.py#block:other",
              "app/", "app/other.py#alpha", "app/core.pyc", "app/core.py#Gammas"]
    _, _, ov = lib_run(r, "overlap", values)
    yes = {(1, 2), (1, 3), (1, 6), (1, 8), (2, 2), (4, 5), (6, 7), (8, 2), (8, 6), (10, 2), (10, 11), (10, 12)}
    no = {(2, 3), (2, 4), (2, 6), (3, 5), (6, 2), (8, 9), (2, 11), (1, 11), (1, 12), (2, 12), (4, 13), (5, 13)}
    for i, j in yes:
        expect(ov[(i, j)][0] == "yes" and ov[(j, i)][0] == "yes", "%s and %s must overlap: %s" % (values[i - 1], values[j - 1], ov[(i, j)]))
    for i, j in no:
        expect(ov[(i, j)][0] == "no" and ov[(j, i)][0] == "no", "%s and %s must not overlap: %s" % (values[i - 1], values[j - 1], ov[(i, j)]))
    res = scene("board")
    expect(res["c5"].returncode == 3 and "HACK-005 overlaps HACK-001 (agent-1) on app/core.py#alpha" in both(res["c5"]),
           "the whole file is refused while a region is held: %s" % both(res["c5"]))
    return "%d overlapping and %d disjoint pairs; whole file refused on a real board" % (len(yes), len(no))


def a_missing_region_is_refused_at_plan(r):
    res = scene("board")
    out = both(res["plan_bad"])
    expect(res["plan_bad"].returncode != 0 and "PLAN CHECK FAILED" in out, "the check fails: %s" % out)
    for words in ("app/core.py#nope: has no region nope in the base; it has: Gamma, Gamma.run, Gamma.stop, alpha, beta, delta, epsilon.",
                  "notes.md#alpha: has no parser for functions", "app/core.py#new:alpha: already has alpha in the base",
                  "app/broken.py#x: does not parse as Python (line 1", "app/missing.py#x: is not a file in the base (main)",
                  "app/core.py#zone:x: the region kind zone: is unknown to this uak (", "the plan needs a newer uak",
                  "if app/a#b.txt is itself a file name, write its # as \\#"):
        expect(words in out, "plan says %r: %s" % (words, out))
    expect(res["plan_ok"].returncode == 0 and "OK plan" in res["plan_ok"].stdout, "a block, a new name, a method and an escaped # publish: %s" % both(res["plan_ok"]))
    expect(res["plan_amend"].returncode == 3 and "has no region nope2" in both(res["plan_amend"]), "amend checks too: %s" % both(res["plan_amend"]))
    return "6 kinds of problem in one check; publish and amend"


def change_outside_the_region_is_refused(r):
    m = regions_module(r)
    alpha = CORE.replace('return "alpha"', 'return "ready-alpha"')
    cases = [  # (name, own, others, new text, None = allowed or words of the refusal)
        ("in-region", ["alpha"], [], alpha, None),
        ("other-region", ["alpha"], [], alpha.replace('return "beta"', 'return "B"'), "line 9 of the branch (hunk @@ -9,1 +9,1 @@) falls in region beta, not a region of HACK-001"),
        ("top-level", ["alpha"], [], alpha + "Z = 1\n", "falls outside every region"),
        ("straddle", ["alpha"], [], CORE.replace('    return "alpha"\n\n\ndef beta():', '    return "A"\n\n\ndef beta2():'), "falls in region beta2"),
        ("blank-lines", ["alpha"], [], CORE.replace('    return "alpha"\n', '    return "alpha"\n\n'), None),
        ("comment-above", ["beta"], [], CORE.replace("def beta():", "# about beta\ndef beta():"), None),
        ("class-holds-method", ["Gamma"], [], CORE.replace('return "run"', 'return "R"'), None),
        ("method-not-class", ["Gamma.stop"], [], CORE.replace('return "run"', 'return "R"'), "falls in region Gamma.run"),
        ("deletes-held", ["Gamma"], [("HACK-002 (agent-2)", "Gamma.stop")], CORE.replace('\n    def stop(self):\n        return "stop"\n', ""),
         "the branch deletes or renames app/core.py#Gamma.stop, which HACK-002 (agent-2) holds"),
        ("unparseable", ["alpha"], [], CORE.replace('return "alpha"', 'return "alpha"(('), "in the branch does not parse as Python"),
        ("crlf", ["alpha"], [], None, None),
        ("deletes-other", ["alpha"], [], CORE.replace('\n    def stop(self):\n        return "stop"\n', ""), "of the base (hunk @@ -16,3 +15,0 @@) falls in region Gamma.stop"),
        ("block-crosses", ["block:mid"], [], None, "falls in region alpha"),
    ]
    for name, own, others, new, words in cases:
        old = CORE
        if name == "crlf":
            old, new = CORE.replace("\n", "\r\n"), alpha.replace("\n", "\r\n")
        if name == "block-crosses":  # a block that starts in alpha and ends in beta: alpha's lines are not the block's alone
            old = CORE.replace("def alpha():\n", "def alpha():\n    # uak-region:begin mid\n").replace("def beta():\n", "def beta():\n    # uak-region:end mid\n")
            new = old.replace('return "alpha"', 'return "A"')
        errs = m.check_file("app/core.py", old, new, own, others, "HACK-001")
        if words is None:
            expect(errs == [], "%s must be allowed: %s" % (name, errs))
        else:
            expect(errs and any(words in e for e in errs), "%s must be refused with %r: %s" % (name, words, errs))
    crlf_bad = m.check_file("app/core.py", CORE.replace("\n", "\r\n"), alpha.replace('return "beta"', 'return "B"').replace("\n", "\r\n"), ["alpha"], [], "HACK-001")
    expect(crlf_bad and "region beta" in crlf_bad[0], "CRLF, another region: %s" % crlf_bad)
    # Review round 1: a region of the task whose extent grows over code it does not hold, or whose lines change how that
    # code is read, with every changed line inside the task's regions as the branch draws them.
    in_other = "in another context than the base"
    grown = [  # (name, path, base, own, new text, None = allowed or words of the refusal)
        ("string-swallows-g", "app/s.py", REVIEW_S0, ["f"], REVIEW_S1, "lines 3-5 of the base, in region g, not a region of HACK-001, left its place outside the regions of HACK-001: app/s.py#f of HACK-001 now spans them"),
        ("string-deletes-g", "app/s.py", REVIEW_S0, ["f"], REVIEW_S1, "the branch deletes or renames app/s.py#g"),
        ("call-swallows-top-level", "app/p.py", PY_BASE, ["f"], PY_BASE.replace("    return 1\ny = 2\n", "    foo(\ny = 2\n    )\n"),
         "line 3 of the base, outside every region, left its place outside the regions of HACK-001: app/p.py#f of HACK-001 now spans them"),
        ("indent-swallows-C", "app/p.py", PY_BASE, ["g"], PY_BASE.replace("class C:\n    x = 1\n", "    class C:\n        x = 1\n"), "in region C, not a region of HACK-001"),
        ("class-swallows-k", "app/p.py", PY_BASE, ["C"], PY_BASE.replace("def k():\n    return 3\n", "    def k():\n        return 3\n"), "in region k, not a region of HACK-001"),
        ("else-between-blocks", "app/p.py", "def f():\n    if c:\n        # uak-region:begin A\n        x = 1\n        # uak-region:end A\n        y = 2\n", ["block:A"],
         "def f():\n    if c:\n        # uak-region:begin A\n        x = 1\n    else:\n        # uak-region:end A\n        y = 2\n", "the branch reads line 7 (line 6 of the base), in region f, not a region of HACK-001, " + in_other),
        ("own-moved", "app/p.py", PY_BASE, ["f"], PY_BASE.replace("def f():\n    return 1\n", "") + "def f():\n    return 1\n", "app/p.py#f of HACK-001 stands at line 8 of the branch"),
        ("new-inside-other", "app/core.py", CORE, ["new:extra"], CORE.replace('    return "beta"', '    # uak-region:begin extra\n    X = 1\n    # uak-region:end extra\n    return "beta"'),
         "the new region at lines 9-11 of the branch lies in region beta, not a region of HACK-001"),
        ("sh-brace-past-g", "app/x.sh", SH_BASE, ["f"], SH_BASE.replace("  a\n}\n", "  a\n", 1).replace("  b\n}\n", "  b\n}\n}\n"), "the branch adds or moves line 6, outside every region"),
        ("sh-brace-into-h", "app/x.sh", SH_BASE, ["f", "h"], SH_BASE.replace("  a\n}\n", "  a\n", 1).replace("  c\n}\n", "  c\n  }\n}\n"),
         "the branch reads lines 3-5 (lines 4-6 of the base), in region g, not a region of HACK-001, " + in_other),
        ("sh-quote-between", "app/x.sh", SH_BASE, ["f", "h"], SH_BASE.replace("  a\n", '  x="\n').replace("  c\n", '  "\n  c\n'),
         "the branch reads lines 4-6 (lines 4-6 of the base), in region g, not a region of HACK-001, " + in_other),
        ("js-brace-into-h", "app/x.js", JS_BASE, ["f", "h"], JS_BASE.replace("  a();\n}\n", "  a();\n", 1).replace("  c();\n}\n", "  c();\n  }\n}\n"),
         "the branch reads lines 3-5 (lines 4-6 of the base), in region g, not a region of HACK-001, " + in_other),
        ("js-template-between", "app/x.js", JS_BASE, ["f", "h"], JS_BASE.replace("  a();\n", "  a(`\n").replace("  c();\n", "  `);\n  c();\n"),
         "the branch reads lines 4-6 (lines 4-6 of the base), in region g, not a region of HACK-001, " + in_other),
        ("py-pure-insertion", "app/p.py", PY_BASE, ["f"], PY_BASE.replace("    return 1\n", "    z = 0\n    return 1\n"), None),
        ("py-own-deleted", "app/p.py", PY_BASE, ["f"], PY_BASE.replace("def f():\n    return 1\n", ""), None),
        ("sh-quotes-and-blocks", "app/x.sh", SH_BASE, ["f"], SH_BASE.replace("  a\n", "  a \"}\" '{' $(echo \"x\") ${v} # }\n  case $x in a) b ;; esac\n"
                                                                             "  if t; then u; else v; fi\n  cat <<'EOF'\n}\nEOF\n"), None),
        ("js-strings-and-regex", "app/x.js", JS_BASE, ["f"], JS_BASE.replace("  a();\n", "  a(/[{]'/g, `x${y}`, '}', \"{\");\n  // }\n  /* { */\n"), None),
    ]
    for name, path, base, own, new, words in grown:
        errs = m.check_file(path, base, new, own, [], "HACK-001")
        if words is None:
            expect(errs == [], "%s must be allowed: %s" % (name, errs))
        else:
            expect(errs and any(words in e for e in errs), "%s must be refused with %r: %s" % (name, words, errs))
    # Review round 2: every line the task does not hold stays byte for byte, its line ending included; normalising
    # (CRLF, whitespace, the final newline, a BOM, decoding) only finds the regions. Read as git_blob reads a blob.
    out_n = "falls outside every region"
    endings = [  # (name, path, base bytes, own, branch bytes, None = allowed or words of the refusal)
        ("cr-in-g", "app/cr.sh", CR_BASE, ["f"], CR_BRANCH, "lines 4-6 of the branch (hunk @@ -4,3 +4,3 @@) falls in region g, not a region of HACK-001"),
        ("cr-secret", "n.txt", N_BASE, ["block:A"], N_BASE.replace(b"secret\n", b"secret\r\n"), "line 6 of the branch (hunk @@ -6,1 +6,1 @@) " + out_n),
        ("crlf-to-lf", "n.txt", N_BASE.replace(b"\n", b"\r\n"), ["block:A"], N_BASE.replace(b"\n", b"\r\n").replace(b"secret\r\n", b"secret\n"), out_n),
        ("trailing-space", "n.txt", N_BASE, ["block:A"], N_BASE.replace(b"secret\n", b"secret \n"), out_n),
        ("tab-for-spaces", "app/cr.sh", CR_BASE, ["f"], CR_BASE.replace(b"  echo g", b"\techo g"), "falls in region g, not a region of HACK-001"),
        ("final-newline-removed", "n.txt", N_BASE, ["block:A"], N_BASE[:-1], "line 9 of the branch (hunk @@ -9,1 +9,1 @@) " + out_n),
        ("final-newline-added", "n.txt", N_BASE[:-1], ["block:A"], N_BASE, out_n),
        ("bom-added", "n.txt", N_BASE, ["block:A"], b"\xef\xbb\xbf" + N_BASE, "adds or removes a byte order mark"),
        ("bom-on-blank-next-to-own", "n.txt", N_BASE[2:], ["block:A"], b"\xef\xbb\xbf" + N_BASE[2:], "adds or removes a byte order mark"),
        ("form-feed", "n.txt", N_BASE, ["block:A"], N_BASE.replace(b"secret", b"sec\x0cret"), "line 6 of the branch (hunk @@ -6,1 +6,1 @@) " + out_n),
        ("line-separator", "n.txt", N_BASE, ["block:A"], N_BASE.replace(b"secret", "sec\u2028ret".encode("utf-8")), "line 6 of the branch (hunk @@ -6,1 +6,1 @@) " + out_n),
        ("nul", "n.txt", N_BASE, ["block:A"], N_BASE.replace(b"secret", b"secret\x00"), out_n),
        ("nul-python", "app/p.py", PY_BASE.encode(), ["f"], PY_BASE.encode().replace(b"y = 2", b"y = 2\x00"), "in the branch does not parse as Python"),
        ("invalid-utf8", "n.txt", N_BASE.replace(b"secret", b"secret\xfe"), ["block:A"], N_BASE.replace(b"secret", b"secret\xff"), out_n),
        ("ws-only-blank", "n.txt", N_BASE, ["block:A"], N_BASE.replace(b"secret\n\n", b"secret\n  \n"), "line 7 of the branch (hunk @@ -7,1 +7,1 @@) " + out_n),
        ("blank-removed", "n.txt", N_BASE, ["block:A"], N_BASE.replace(b"\n\nlast", b"\nlast"), "line 8 of the base (hunk @@ -8,1 +7,0 @@) " + out_n),
        ("blank-added", "app/cr.sh", CR_BASE, ["f"], CR_BASE.replace(b"  echo g\n", b"  echo g\n\n"), "falls in region g, not a region of HACK-001"),
        ("blank-next-to-own", "n.txt", N_BASE, ["block:A"], N_BASE.replace(b"x\n\n", b"x\n \n\n"), None),
        ("crlf-own-only", "app/cr.sh", CR_BASE, ["f"], CR_BASE.replace(b"  echo f\n}\n", b"  echo f\r\n}\r\n"), None),
        ("crlf-throughout", "app/cr.sh", CR_BASE.replace(b"\n", b"\r\n"), ["f"], CR_BASE.replace(b"\n", b"\r\n").replace(b"echo f", b"echo F"), None),
        ("final-newline-own", "n.txt", N_BASE.replace(b"secret\n\n\nlast\n", b""), ["block:A"], N_BASE.replace(b"secret\n\n\nlast\n", b"")[:-1], None),
    ]
    for name, path, base, own, new, words in endings:
        errs = m.check_file(path, base.decode("utf-8", "surrogateescape"), new.decode("utf-8", "surrogateescape"), own, [], "HACK-001")
        if words is None:
            expect(errs == [], "%s must be allowed: %s" % (name, errs))
        else:
            expect(errs and any(words in e for e in errs), "%s must be refused with %r: %s" % (name, words, errs))
    # The gate: the base tip vs the merge, whatever the branch declares.
    beta_moved = {"app/core.py": CORE.replace('return "beta"', 'return "moved-beta"')}
    gates = [
        ("g-in", "app/core.py#alpha", {"app/core.py": alpha}, beta_moved, "VERDICT OK"),
        ("g-other", "app/core.py#alpha", {"app/core.py": alpha.replace('return "run"', 'return "R"')}, beta_moved, "falls in region Gamma.run, not a region of HACK-001"),
        ("g-top", "app/core.py#alpha", {"app/core.py": alpha + "Z = 1\n"}, None, "Change outside the regions of HACK-001: app/core.py: the change at line 24 of the branch"),
        ("g-delete", "app/core.py#alpha", {"app/core.py": None}, None, "Region claim on app/core.py"),
        ("g-mode", "app/core.py#alpha", {"app/core.py": "+x"}, None, "Region claim on app/core.py"),
        ("g-held", "app/core.py#Gamma", {"app/core.py": CORE.replace('\n    def stop(self):\n        return "stop"\n', "")}, None, "which HACK-002 (agent-9) holds"),
        ("g-whole", "app/core.py", {"app/core.py": alpha + "Z = 1\n"}, beta_moved, "VERDICT OK"),
        ("g-hash-file", "app/a\\#b.txt", {"app/a#b.txt": "edited\n"}, None, "VERDICT OK"),
        ("g-hash-out", "app/core.py#alpha", {"app/a#b.txt": "edited\n"}, None, "Edits a file outside Paths: app/a#b.txt"),
    ]
    for name, paths, tip, moved, words in gates:
        others = {"HACK-002": "app/core.py#Gamma.stop"} if name == "g-held" else None
        v = gate_case(r, name, paths, tip, moved=moved, others=others)
        expect(words in v, "gate %s: want %r, got %s" % (name, words, v))
    for name, tip, words in (("g-cr", CR_BRANCH, "falls in region g, not a region of HACK-001"),
                             ("g-cr-own", CR_BASE.replace(b"  echo f\n", b"  echo F\r\n"), "VERDICT OK")):
        v = gate_case(r, name, "app/cr.sh#f", {"app/cr.sh": tip}, base_extra={"app/cr.sh": CR_BASE})
        expect(words in v, "gate %s: want %r, got %s" % (name, words, v))
        gates.append(name)
    res = scene("done")
    o = both(res["other_region"])
    expect(res["other_region"].returncode == 3 and "HACK-001 changes lines outside its regions" in o and
           "falls in region beta, not a region of HACK-001" in o, "done refuses another region: %s" % o)
    o = both(res["outside"])
    expect(res["outside"].returncode == 3 and "falls outside every region" in o, "done refuses top-level code: %s" % o)
    expect(res["inside"].returncode == 0 and "REVIEW" in both(res["inside"]), "done takes its own region: %s" % both(res["inside"]))
    return "%d checker cases, %d grown-region cases, %d line-ending and byte cases, %d gate cases, 3 dones" % (
        len(cases), len(grown), len(endings), len(gates))


def new_code_needs_a_declared_new_region(r):
    m = regions_module(r)
    added = CORE.replace("class Gamma:", 'def helper():\n    return "h"\n\n\nclass Gamma:')
    errs = m.check_file("app/core.py", CORE, added, ["beta"], [], "HACK-001")
    expect(errs and "falls in region helper, not a region of HACK-001" in errs[0], "a new function outside a new region: %s" % errs)
    errs = m.check_file("app/core.py", CORE, CORE + "\n\nHELPER = 1\n", ["beta"], [], "HACK-001")
    expect(errs and "outside every region" in errs[0], "new top-level code outside every region: %s" % errs)
    expect(m.check_file("app/core.py", CORE, added, ["beta", "new:helper"], [], "HACK-001") == [], "inside new:helper")
    errs = m.check_file("app/core.py", CORE, CORE.replace('return "beta"', 'return "b"'), ["new:beta"], [], "HACK-001")
    expect(errs and "already exists in the base, so it is no longer new" in errs[0], "new: of an existing name: %s" % errs)
    block = CORE + "\n# uak-region:begin extra\nEXTRA = 1\n# uak-region:end extra\n"
    expect(m.check_file("app/core.py", CORE, block, ["new:extra"], [], "HACK-001") == [], "a new marked block")
    res = scene("done")
    expect(res["new_ok"].returncode == 0, "done with a new function in new:helper: %s" % both(res["new_ok"]))
    board_res = scene("board")
    expect(board_res["c6"].returncode == 0, "HACK-006 declares new:helper: %s" % both(board_res["c6"]))
    expect(board_res["c7"].returncode == 3 and "HACK-007 overlaps HACK-006 (agent-5) on app/core.py#new:helper" in both(board_res["c7"]),
           "a second new:helper is refused: %s" % both(board_res["c7"]))
    return "new function and block in a declared region; a second declaration refused"


def refusal_names_the_holder_and_the_region(r):
    res = scene("board")
    out = both(res["c4"])
    expect(res["c4"].returncode == 3 and "HACK-004 overlaps HACK-003 (agent-3) on app/core.py#Gamma.run; pick another task, or wait once: "
           "uak wait HACK-003 --for free app/core.py#Gamma (retrying the claim changes nothing)." in out, "claim refusal: %s" % out)
    expect(res["wait1"].returncode == 4 and "HELD app/core.py#Gamma by HACK-003 (agent-3)" in res["wait1"].stdout, "wait while held: %s" % both(res["wait1"]))
    expect(res["wait2"].returncode == 4, "wait again: %s" % both(res["wait2"]))
    sent = [l for l in res["log_after_waits"].splitlines() if "| agent-4 | agent:agent-3 |" in l and "waits for app/core.py#Gamma" in l]
    expect(len(sent) == 1, "the holder got one message for two waits: %s" % sent)
    expect(res["release3"].returncode == 0, "release: %s" % both(res["release3"]))
    expect(res["wait3"].returncode == 0 and "FREE app/core.py#Gamma" in res["wait3"].stdout, "wait returns on release: %s" % both(res["wait3"]))
    return "claim, wait, one message, free"


def two_region_tasks_merge_without_a_human(r):
    res = scene("merge")
    expect(res["m2"].returncode == 0 and field(res["rec2"], "State") == "INTEGRATED", "epsilon lands: %s" % both(res["m2"])[-2500:])
    expect(field(res["rec3"], "State") == "REVIEW" and REFUSAL in both(res["m3"]) + res["queue3"],
           "a textual conflict goes to the human as today: %s / %s" % (both(res["m3"])[-1500:], res["queue3"]))
    expect(res["m1"].returncode == 0 and field(res["rec1"], "State") == "INTEGRATED" and field(res["queue1"], "State") in ("", "INTEGRATED"),
           "alpha lands behind the base, no human: %s / %s" % (both(res["m1"])[-2500:], res["queue1"]))
    main = res["main"]
    expect("ready-alpha" in main and "# ready-epsilon" in main and "ready-delta" not in main, "main has both: %s" % main)
    return "epsilon and alpha landed by the gate; delta's conflict queued"


OLD_CORPUS = ["src/a.py", "src/A.PY", "./src//b/", "src/{api,web}/**", "app/[slug]/page.tsx", "`src/a.ts` (new)", "src/*.py",
              ".", "*", "kit/.uak/bin/lib/claim.sh, kit/AGENTS.md", "Botón/x.txt", "notes#1.txt", "a/b#2", "x#-y", "src/a.py,src/b",
              "src/a.py, src/a.py", "docs/", "a\\b.txt", "src", "src/ab.py"]


def bare_paths_behave_as_before(r):
    norm, err, ov = lib_run(r, "bare", OLD_CORPUS, old=True)
    for i in range(1, len(OLD_CORPUS) + 1):
        expect(norm[(i, "new")] == norm[(i, "old")], "%r: new %s, old %s" % (OLD_CORPUS[i - 1], norm[(i, "new")], norm[(i, "old")]))
    for (i, j), (a, b, on) in ov.items():
        expect(a == b and on == "", "%r vs %r: new %s, old %s, region %r" % (OLD_CORPUS[i - 1], OLD_CORPUS[j - 1], a, b, on))
    res = scene("board")
    expect(res["bare1"].returncode == 0, "bare claim: %s" % both(res["bare1"]))
    expect(res["bare2"].returncode == 3 and "CONFLICT: HACK-009 overlaps HACK-008 (agent-6); pick another task, or wait once: "
           "uak wait HACK-008 --for integrated (retrying the claim changes nothing)." in both(res["bare2"]), "the old sentence: %s" % both(res["bare2"]))
    line = [l for l in res["bare_status"].stdout.splitlines() if l.startswith("HACK-008 |")]
    expect(line and line[0].endswith("| active | until %s" % line[0].rsplit(" ", 1)[-1]) and "regions" not in line[0], "status line: %s" % line)
    expect(res["bare_plan"].returncode == 0, "bare plan: %s" % both(res["bare_plan"]))
    expect("regions.py" not in res["bare_log"], "no regions.py for bare paths: %s" % res["bare_log"][-2000:])
    expect("regions.py" in res["plan_log"], "positive control: a region plan starts regions.py (the shim works): %s" % res["plan_log"][-2000:])
    return "%d values and %d pairs as before; old sentence; no regions.py" % (len(OLD_CORPUS), len(ov))


# ---------------------------------------------------------------- UAK-209: rows of Markdown tables

def row_regs(regs):
    return {k: v for k, v in regs.items() if k.startswith("row:")}


def rows_are_found_in_a_markdown_table(r):
    m = regions_module(r)
    regs, kind, _ = m.find_regions("docs/cli.md", ROWS_MD, rows=True)
    expect(row_regs(regs) == ROWS_WANT, "rows of both tables, none in a fence, an HTML comment, a pipe line with no "
           "delimiter or a table with no leading pipe: %s" % row_regs(regs))
    expect(regs.get("block:intro") == [(3, 5)] and kind is None, "the block is still there, and no function parser: %s %s" % (kind, regs))
    crlf, _, _ = m.find_regions("docs/cli.md", ROWS_MD.replace("\n", "\r\n"), rows=True)
    expect(row_regs(crlf) == ROWS_WANT, "a CRLF file has the same rows: %s" % row_regs(crlf))
    upper, _, _ = m.find_regions("docs/CLI.MARKDOWN", ROWS_MD, rows=True)
    expect(row_regs(upper) == ROWS_WANT, "a .markdown file, any case: %s" % row_regs(upper))
    expect(row_regs(m.find_regions("docs/cli.txt", ROWS_MD, rows=True)[0]) == {}, "only Markdown has rows")
    expect(row_regs(m.find_regions("docs/cli.md", ROWS_MD)[0]) == {}, "rows are only looked for when asked (a plan with a row:)")
    try:  # no scene is needed for it: it stood in a_missing_row_is_refused_at_plan, which Windows does not run
        m.find_regions("x.md", "| a |\n|---|\n| b |\r| c |\n", rows=True)
        raise Failure("a lone CR must be refused")
    except m.Refused as exc:
        expect("carriage return" in str(exc), "lone CR: %s" % exc)
    # Header and delimiter: the cell counts must agree (GFM); a delimiter needs a dash in every cell.
    for text in ("| a | b |\n|---|\n| x | y |\n", "| a |\n| : |\n| x |\n", "    | a |\n    |---|\n    | x |\n"):
        expect(row_regs(m.find_regions("t.md", text, rows=True)[0]) == {}, "not a table: %r" % text)
    expect(row_regs(m.find_regions("t.md", "  | a | b |\n  | --- | :-: |\n   | x | y |\n", rows=True)[0]) == {"row:x": [(3, 3)]},
           "up to three spaces before the pipes")
    # A fence opened with more backticks closes only with as many; a tilde fence is a fence.
    fenced = "````\n```\n| a |\n|---|\n| x |\n````\n~~~\n| a |\n|---|\n| y |\n~~~\n| a |\n|---|\n| z |\n"
    expect(row_regs(m.find_regions("t.md", fenced, rows=True)[0]) == {"row:z": [(14, 14)]}, "fences: %s" % m.find_regions("t.md", fenced, rows=True)[0])
    # `regions.py list` gives each KEY with its lines; on the kit's own CLI.md, `claim` is a row of both tables.
    p = r.scratch / "rows-list.md"
    p.write_bytes(ROWS_MD.encode("utf-8"))
    script = (r.package / ".uak/bin/lib/regions.py").as_posix()
    out = r.run([sys.executable, script, "list", p.as_posix()], allowed=None)
    expect(out.returncode == 0 and "row:claim\t9-9,20-20\n" in out.stdout and "row:status\t22-22\n" in out.stdout
           and "block:intro\t3-5\n" in out.stdout, "list: %s" % both(out))
    out = r.run([sys.executable, script, "list", (r.package / ".uak/docs/CLI.md").as_posix()], allowed=None)
    got = dict(l.split("\t") for l in out.stdout.splitlines() if l.startswith("row:"))
    expect(out.returncode == 0 and len(got.get("row:claim", "").split(",")) == 2 and len(got) > 50,
           "the kit's CLI.md: row:claim in both tables (%s), %d keys" % (got.get("row:claim"), len(got)))
    return "%d keys in two tables; fences, comments, non-tables skipped; CRLF; list; CLI.md has %d keys" % (len(ROWS_WANT), len(got))


def a_row_key_is_a_whole_word(r):
    m = regions_module(r)
    regs, _, _ = m.find_regions("docs/cli.md", ROWS_MD, rows=True)
    for spec, want in (("row:claim", [(9, 9), (20, 20)]), ("row:claims", [(12, 12)]), ("row:done", [(10, 10), (21, 21)]),
                       ("row:done-x", [(14, 14)]), ("row:UAK_TASK", [(23, 23)]), ("row:UAK_PORT", []), ("row:sprint", []),
                       ("row:sprint:", [(24, 24)]), ("row:Claim", [(25, 25)]), ("row:log", [(13, 13)]), ("row:status", [(22, 22)]),
                       ("row:clai", []), ("row:CLAIM", [])):
        expect(m.spans_for(spec, regs) == want, "%s: %s, want %s" % (spec, m.spans_for(spec, regs), want))
    edge = ("| k | v |\n|---|---|\n|claim|tight|\n| claim.x | dot |\n| claim/x | slash |\n| `cl`aim` | ticks |\n"
            "| `a\\|b` c | escaped |\n| **bold** | stars |\n| Setup's | quote |\n|  | empty |\n")
    regs = m.find_regions("e.md", edge, rows=True)[0]
    expect(row_regs(regs) == {"row:claim": [(3, 3), (6, 6)], "row:claim.x": [(4, 4)], "row:claim/x": [(5, 5)]},
           "a word ends at a space, a tab, a comma or the cell's end; a word with a quote, a backslash or a star is no "
           "KEY: %s" % row_regs(regs))
    values = ["docs/cli.md#row:claim", "docs/cli.md#row:claims", "docs/cli.md#row:done-x", "docs/cli.md#new:row:zeta",
              "docs/cli.md#block:intro", "docs/cli.md", "docs/cli.md#row:a$(id)", "docs/cli.md#row:", "docs/cli.md#row:a*b",
              "docs/cli.md#row:-x", "docs/cli.md#row:§1.3", "docs/cli.md#row:a.b", "docs/cli.md#row:a", "docs/cli.md#new:row:zeta",
              "docs/cli.md#row:zeta", "docs/cli.md#claim", "docs/cli.md#row:a'b", "docs/cli.md#row:a|b", "docs/cli.md#row:a\\b"]
    norm, err, ov = lib_run(r, "rowkeys", values)
    for i in (1, 2, 3, 10, 11, 12, 13, 15):
        expect(norm[(i, "new")] == "rc=0 docs/cli.md>%s|" % values[i - 1].split("#", 1)[1], "%r: %s %s" % (values[i - 1], norm[(i, "new")], err.get(i)))
    expect(norm[(4, "new")] == "rc=0 docs/cli.md>new:row:zeta|", "new:row: %s" % norm[(4, "new")])
    for i in (7, 8, 9, 17, 18, 19):
        expect(not norm[(i, "new")].startswith("rc=0") and "a row KEY is the first word" in err.get(i, ""),
               "%r is refused with the rule: %s / %s" % (values[i - 1], norm[(i, "new")], err.get(i)))
    yes = {(1, 1), (1, 5), (1, 6), (4, 14), (4, 15), (5, 15)}
    no = {(1, 2), (1, 3), (2, 3), (12, 13), (1, 16), (1, 4), (10, 1)}
    for i, j in yes:
        expect(ov[(i, j)][0] == "yes" and ov[(j, i)][0] == "yes", "%s and %s overlap: %s" % (values[i - 1], values[j - 1], ov[(i, j)]))
    for i, j in no:
        expect(ov[(i, j)][0] == "no" and ov[(j, i)][0] == "no", "%s and %s do not overlap: %s" % (values[i - 1], values[j - 1], ov[(i, j)]))
    return "13 keys at their edges, %d edge rows, %d specs, %d+%d overlap pairs" % (edge.count("\n") - 2, len(values), len(yes), len(no))


def a_missing_row_is_refused_at_plan(r):
    res = scene("rows")
    out = both(res["plan_bad"])
    expect(res["plan_bad"].returncode != 0 and "PLAN CHECK FAILED" in out, "the check fails: %s" % out)
    for words in ("docs/cli.md#row:nope: has no row nope in the base; its rows are: Claim, UAK_TASK, claim, claims, done, done-x, log, sprint:, status, wait.",
                  "app/core.py#row:alpha: is not Markdown", "docs/cli.md#new:row:claim: already has row:claim in the base",
                  "claim it as docs/cli.md#row:claim", "docs/cli.md#row:inside: has no row inside in the base"):
        expect(words in out, "plan says %r: %s" % (words, out))
    hostile = both(res["plan_hostile"])
    expect(res["plan_hostile"].returncode != 0 and "a row KEY is the first word" in hostile and not res["pwned"],
           "a KEY with shell text is refused, never run: %s" % hostile)
    expect(res["plan_ok"].returncode == 0 and "OK plan" in res["plan_ok"].stdout, "a row and a new row publish: %s" % both(res["plan_ok"]))
    return "missing row (with the keys), not Markdown, new that exists, a row in a fence, a hostile KEY; publish"


def disjoint_rows_can_be_claimed_together(r):
    res = scene("rows")
    for k in ("c1", "c2", "c6"):
        expect(res[k].returncode == 0 and "OK claim" in res[k].stdout, "%s: %s" % (k, both(res[k])))
    for k, words in (("c3", "HACK-003 overlaps HACK-001 (agent-1) on docs/cli.md#row:claim"),
                     ("c4", "HACK-004 overlaps HACK-001 (agent-1) on docs/cli.md#row:claim"),
                     ("c5", "HACK-005 overlaps HACK-001 (agent-1) on docs/cli.md#row:claim; pick another task, or wait once: "
                            "uak wait HACK-001 --for free docs/cli.md#row:claim (retrying the claim changes nothing)."),
                     ("c7", "HACK-007 overlaps HACK-006 (agent-4) on docs/cli.md#new:row:zeta")):
        expect(res[k].returncode == 3 and words in both(res[k]), "%s: %s" % (k, both(res[k])))
    st = res["status"].stdout
    for t, region in (("HACK-001", "docs/cli.md#row:claim"), ("HACK-002", "docs/cli.md#row:done")):
        line = [l for l in st.splitlines() if l.startswith(t + " |")]
        expect(line and line[0].endswith("| regions: " + region), "status shows %s's row: %s" % (t, st))
    expect(res["wait1"].returncode == 4 and "HELD docs/cli.md#row:claim by HACK-001 (agent-1)" in res["wait1"].stdout,
           "wait while held: %s" % both(res["wait1"]))
    expect(res["release1"].returncode == 0, "release: %s" % both(res["release1"]))
    expect(res["wait2"].returncode == 0 and "FREE docs/cli.md#row:claim" in res["wait2"].stdout, "wait returns on release: %s" % both(res["wait2"]))
    expect(res["c5b"].returncode == 0, "the row once released: %s" % both(res["c5b"]))
    return "claim and done rows together; whole file, block, same row and same new row refused; wait, free"


def a_change_to_another_row_is_refused(r):
    m = regions_module(r)
    own, held = ["row:claim"], [("HACK-002 (agent-2)", "row:done")]
    md = ROWS_MD
    cases = [  # (name, new text, None = allowed or words of the refusal)
        ("own-row", md_edit(md, 9, "| `claim` | CLAIMS |"), None),
        ("own-rows-both-tables", md_edit(md_edit(md, 9, "| `claim` | A |"), 20, "| `claim ID` | B |"), None),
        ("own-row-crlf", md_edit(md, 9, "| `claim` | claims a task |\r"), None),
        ("own-row-removed", md_edit(md, 20, None), None),
        ("own-row-added-next-to-it", md_edit(md, 9, ["| `claim` | claims a task |", "| `claim` --x | more |"]), None),
        ("held-row", md_edit(md, 10, "| `done` | DONE |"), "falls in region row:done, not a region of HACK-001, which HACK-002 (agent-2) holds"),
        ("held-row-removed", md_edit(md, 21, None), "row:done, not a region of HACK-001, which HACK-002 (agent-2) holds"),
        ("unheld-row", md_edit(md, 11, "| `wait` | WAITS |"), "falls in region row:wait, not a region of HACK-001"),
        ("unheld-row-crlf", md_edit(md, 11, "| `wait` | waits |\r"), "falls in region row:wait"),
        ("unheld-row-trailing-space", md_edit(md, 11, "| `wait` | waits | "), "falls in region row:wait"),
        ("own-key-to-held-key", md_edit(md, 9, "| `done` | claims a task |"), "falls in region row:done, not a region of HACK-001, which HACK-002 (agent-2) holds"),
        ("own-key-to-prefix", md_edit(md, 9, "| `claimx` | claims a task |"), "falls in region row:claimx, not a region of HACK-001"),
        ("other-key-to-own-key", md_edit(md, 11, "| `claim` | waits |"), "falls in region row:wait, not a region of HACK-001"),
        ("own-row-escaped-pipe-key", md_edit(md, 9, "| `wait\\|claim` | x |"), "falls outside every region"),
        ("own-row-moved", md_edit(md_edit(md, 9, None), 11, ["| `claims` | the claims branch |", "| `claim` | claims a task |"]),
         "a region of a task moves only with the whole file claimed"),
        ("unheld-rows-swapped", md_edit(md_edit(md, 11, "| `claims` | the claims branch |"), 12, "| `wait` | waits |"), "row:"),
        ("header-edited", md_edit(md, 7, "| Command | Why |"), "falls outside every region"),
        ("delimiter-edited", md_edit(md, 8, "|:--|---|"), "falls outside every region"),
        ("blank-line-splits-table", md_edit(md, 9, ["| `claim` | claims a task |", ""]), "line 10 of the branch"),
        ("fence-opened-above", md_edit(md, 6, "```"), "falls outside every region"),
        ("own-row-becomes-fence", md_edit(md, 9, "```"), "falls outside every region"),
        ("own-row-becomes-quote", md_edit(md, 9, "> claim | x |"), "falls outside every region"),
        ("own-row-loses-pipe", md_edit(md, 9, "claim | claims a task |"), "falls outside every region"),
        ("fake-row-in-fence", md_edit(md, 30, "| claim | edited |"), "falls outside every region"),
        ("fake-row-in-comment", md_edit(md, 36, "| claim | edited |"), "falls outside every region"),
        ("row-added-to-pipeless-table", md_edit(md, 44, ["claim | no leading pipe", "| claim | more |"]), "falls outside every region"),
    ]
    for name, new, words in cases:
        errs = m.check_file("docs/cli.md", md, new, own, held, "HACK-001")
        if words is None:
            expect(errs == [], "%s must be allowed: %s" % (name, errs))
        else:
            expect(errs and any(words in e for e in errs), "%s must be refused with %r: %s" % (name, words, errs))
    # A row the branch moves into another table's context (a blank line removed joins two tables) is refused.
    two = "| a | b |\n|---|---|\n| claim | 1 |\n\n| c | d |\n|---|---|\n| wait | 2 |\n"
    errs = m.check_file("t.md", two, two.replace("| claim | 1 |\n\n", "| claim | 1 |\n"), own, [], "HACK-001")
    expect(errs, "joining two tables must be refused: %s" % errs)
    # A fence the task opens in its own block reaches a text line it does not hold: no byte of that line changes, its
    # role does (text -> code), so only the context check sees it.
    base3 = "| a |\n|---|\n| claim |\n\n<!-- uak-region:begin intro -->\nIntro.\n<!-- uak-region:end intro -->\n\nplain\n"
    errs = m.check_file("docs/cli.md", base3, base3.replace("Intro.\n", "Intro.\n```\n"), ["block:intro", "row:claim"], held, "HACK-001")
    expect(errs and any("the branch reads line 10 (line 9 of the base), outside every region, in another context than the base: "
                        "a fence, an HTML comment or a table" in e for e in errs), "a fence opened over a line the task does not hold: %s" % errs)
    edited = md_edit(md, 10, "| `done` | DONE |")
    gate = gate_case(r, "row-other", "docs/cli.md#row:claim", {"docs/cli.md": edited}, others={"HACK-002": "docs/cli.md#row:done"},
                     base_extra={"docs/cli.md": md})
    expect("Change outside the regions of HACK-001" in gate and "row:done" in gate and "HACK-002 (agent-9)" in gate,
           "the gate refuses another task's row, naming it and its holder: %s" % gate)
    gate = gate_case(r, "row-own", "docs/cli.md#row:claim", {"docs/cli.md": md_edit(md, 9, "| `claim` | X |")},
                     others={"HACK-002": "docs/cli.md#row:done"}, base_extra={"docs/cli.md": md})
    expect(gate == "VERDICT OK", "the gate takes its own row: %s" % gate)
    res = scene("rows")  # last: Windows does not build it (NOT_ON_WINDOWS) and everything above has run by then
    o = both(res["d_other"])
    expect(res["d_other"].returncode == 3 and "falls in region row:claim, not a region of HACK-002, which HACK-001 (agent-1) holds" in o,
           "done refuses a change to another task's row: %s" % o)
    expect(res["d_own"].returncode == 0 and "REVIEW" in both(res["d_own"]), "done takes its own rows: %s" % both(res["d_own"]))
    return "%d checker cases, joined tables, done both ways, the gate both ways" % len(cases)


def a_new_row_needs_a_declared_key(r):
    m = regions_module(r)
    md = ROWS_MD
    held = [("HACK-002 (agent-2)", "row:done"), ("HACK-003 (agent-3)", "new:row:eta")]
    zeta = md_edit(md, 12, ["| `claims` | the claims branch |", "| `zeta` | new |"])
    cases = [  # (name, own, new text, None = allowed or words of the refusal)
        ("undeclared", ["row:claim"], zeta, "falls in region row:zeta, not a region of HACK-001"),
        ("declared", ["new:row:zeta"], zeta, None),
        ("declared-twice-two-tables", ["new:row:zeta"], md_edit(zeta, 23, ["| `status [ID \\| --task ID]` | three |", "| zeta 2 | two |"]), None),
        ("next-to-a-held-row", ["new:row:zeta"], md_edit(md, 10, ["| `done` | hands it in |", "| zeta | between |"]), None),
        ("declared-but-edits-a-row", ["new:row:zeta"], md_edit(zeta, 9, "| `claim` | X |"), "falls in region row:claim, not a region of HACK-001"),
        ("key-of-a-holder", ["new:row:zeta"], md_edit(md, 12, ["| `claims` | the claims branch |", "| done again | x |"]),
         "falls in region row:done, not a region of HACK-001, which HACK-002 (agent-2) holds"),
        ("key-another-declares-new", ["new:row:zeta"], md_edit(md, 12, ["| `claims` | the claims branch |", "| eta | x |"]),
         "falls in region row:eta, not a region of HACK-001, which HACK-003 (agent-3) holds"),
        ("outside-any-table", ["new:row:zeta"], md + "\n| zeta | alone |\n", "falls outside every region"),
        ("in-a-fence", ["new:row:zeta"], md_edit(md, 30, ["| claim | not a row |", "| zeta | fenced |"]), "falls outside every region"),
        ("exists-in-base", ["new:row:claim"], md_edit(md, 9, "| `claim` | X |"), "already exists in the base, so it is no longer new"),
    ]
    for name, own, new, words in cases:
        errs = m.check_file("docs/cli.md", md, new, own, held, "HACK-001")
        if words is None:
            expect(errs == [], "%s must be allowed: %s" % (name, errs))
        else:
            expect(errs and any(words in e for e in errs), "%s must be refused with %r: %s" % (name, words, errs))
    res = scene("rows")
    o = both(res["n_bad"])
    expect(res["n_bad"].returncode == 3 and "falls in region row:eta, not a region of HACK-006" in o, "done refuses an undeclared row: %s" % o)
    expect(res["n_ok"].returncode == 0 and "REVIEW" in both(res["n_ok"]), "done takes the declared new row: %s" % both(res["n_ok"]))
    return "%d checker cases; done refuses eta, takes zeta" % len(cases)


def a_comment_between_rows_is_not_needed(r):
    m = regions_module(r)
    table = "| Command | What |\n|---|---|\n| claim | a |\n| done | b |\n| wait | c |\n"
    expect("uak-region" not in table and row_regs(m.find_regions("t.md", table, rows=True)[0]) ==
           {"row:claim": [(3, 3)], "row:done": [(4, 4)], "row:wait": [(5, 5)]}, "adjacent rows, no marker")
    one = table.replace("| claim | a |", "| claim | A |")
    two = table.replace("| done | b |", "| done | B |")
    both_ = one.replace("| done | b |", "| done | B |")
    expect(m.check_file("t.md", table, one, ["row:claim"], [("HACK-002 (agent-2)", "row:done")], "HACK-001") == [], "claim's row")
    expect(m.check_file("t.md", table, two, ["row:done"], [("HACK-001 (agent-1)", "row:claim")], "HACK-002") == [], "done's row, next line")
    errs = m.check_file("t.md", table, both_, ["row:claim"], [("HACK-002 (agent-2)", "row:done")], "HACK-001")
    expect(errs and "row:done" in errs[0], "one task cannot take the next row: %s" % errs)
    # The renderer: a comment between two rows ends the table; the parser agrees, so a marker there is never needed.
    commented = table.replace("| done | b |\n", "<!-- uak-region:begin x -->\n| done | b |\n<!-- uak-region:end x -->\n")
    expect(row_regs(m.find_regions("t.md", commented, rows=True)[0]) == {"row:claim": [(3, 3)]},
           "rows after a comment are text, as the forge shows them: %s" % row_regs(m.find_regions("t.md", commented, rows=True)[0]))
    return "two tasks on adjacent rows, no marker; a comment ends the table for the parser as for the renderer"


def plans_without_rows_behave_as_before(r):
    m = regions_module(r)
    # The UAK-204 region values give the same normalized lines and overlap answers as before rows existed.
    values = ["app/core.py", "app/core.py#alpha", "app/core.py#block:top", "app/core.py#new:helper", "app/core.py#Gamma.run",
              "notes.md#block:intro", "notes.md", "app/core.py#zone:x", "x#-y", "notes#1.txt"]
    norm, err, ov = lib_run(r, "norow", values)
    want = ["rc=0 app/core.py|", "rc=0 app/core.py>alpha|", "rc=0 app/core.py>block:top|", "rc=0 app/core.py>new:helper|",
            "rc=0 app/core.py>Gamma.run|", "rc=0 notes.md>block:intro|", "rc=0 notes.md|", None, "rc=0 x#-y|", "rc=0 notes#1.txt|"]
    for i, w in enumerate(want, 1):
        if w is not None:
            expect(norm[(i, "new")] == w, "%r: %s" % (values[i - 1], norm[(i, "new")]))
    expect("the region kind zone: is unknown to this uak (" in err.get(8, "") and "the plan needs a newer uak" in err.get(8, ""),
           "an unknown kind keeps the version sentence: %s" % err.get(8))
    for (i, j), want_ov in (((1, 2), "yes"), ((2, 4), "no"), ((3, 2), "yes"), ((6, 7), "yes"), ((4, 4), "yes"), ((2, 5), "no")):
        expect(ov[(i, j)][0] == want_ov, "%s vs %s: %s" % (values[i - 1], values[j - 1], ov[(i, j)]))
    # A block claim on a Markdown file with tables: rows are not regions, so the sentences are the ones of UAK-204.
    md = ROWS_MD
    expect(m.check_file("docs/cli.md", md, md.replace("Intro.", "Intro!"), ["block:intro"], [], "HACK-001") == [], "an edit in the block")
    errs = m.check_file("docs/cli.md", md, md_edit(md, 11, "| `wait` | W |"), ["block:intro"], [], "HACK-001")
    expect(len(errs) == 1 and "falls outside every region" in errs[0] and "row:" not in errs[0], "a row edit is outside the block: %s" % errs)
    added = md.replace("Intro.\n", "Intro.\n\n| a | b |\n|---|---|\n| claim | in the block |\n")
    expect(m.check_file("docs/cli.md", md, added, ["block:intro"], [], "HACK-001") == [], "a table added in the block: %s" %
           m.check_file("docs/cli.md", md, added, ["block:intro"], [], "HACK-001"))
    res = scene("board")
    expect("notes.md#alpha: has no parser for functions" in both(res["plan_bad"]), "a function in Markdown is still refused")
    expect(res["plan_ok"].returncode == 0, "a block plan publishes: %s" % both(res["plan_ok"]))
    return "UAK-204 values and overlaps unchanged; block claims on a Markdown file with tables unchanged"


# ---------------------------------------------------------------- UAK-222: constants and tables

K_PY = ('"""Fixture: constants beside functions."""\nimport os\n\n# the largest page\nLIMIT = 5\nNAME: str = "x"\nONLY: int\n'
        '\n\ndef f():\n    return LIMIT\n')
K_JS = "// the limit\nexport const LIMIT = 5;\nlet b = 2;\nvar c = 3\nconst add = (x, y) => x + y;\n"
K_SH = ('#!/usr/bin/env bash\n# the limit\nLIMIT=5\nreadonly NAME="x"\nexport ZONE=utc\ndeclare -a LIST=(a b)\nTZ=utc date\n'
        'f() {\n  INNER=1\n}\n')


def line_edit(text, line, new):
    """text with line `line` (1-based) replaced by `new` (a list inserts several lines)."""
    lines = text.split("\n")
    lines[line - 1:line] = new if isinstance(new, list) else [new]
    return "\n".join(lines)


def plan_cli(r, name, files, specs):
    """regions.py plan on a scratch repository holding `files`: (exit code, sentences)."""
    repo = r.scratch / ("plan-" + name)
    repo.mkdir(parents=True)
    r.g(repo, "init", "-q")
    r.g(repo, "config", "user.name", "plan")
    r.g(repo, "config", "user.email", "plan@example.test")
    for rel, data in files.items():
        write(repo, rel, data)
    r.g(repo, "add", "-A")
    r.g(repo, "commit", "-q", "-m", "base")
    spec_file = repo.parent / ("plan-" + name + ".tsv")
    spec_file.write_text("".join("%s\t%s\n" % (p, s) for p, s in specs), encoding="utf-8", newline="\n")
    out = r.run([sys.executable, (r.package / ".uak/bin/lib/regions.py").as_posix(), "plan", "--repo", repo.as_posix(),
                 "--rev", "HEAD", "--specs", spec_file.as_posix()], allowed=None)
    return out.returncode, out.stdout


def a_constant_is_a_region(r):
    m = regions_module(r)
    for path, text, defs, want, absent in (
            ("app/k.py", K_PY, {"f": [(10, 11)]}, {"LIMIT": [(4, 5)], "NAME": [(6, 6)]}, ("ONLY", "os")),
            ("web/k.js", K_JS, {"add": [(5, 5)]}, {"LIMIT": [(1, 2)], "b": [(3, 3)], "c": [(4, 4)]}, ()),
            ("bin/k.sh", K_SH, {"f": [(8, 10)]}, {"LIMIT": [(2, 3)], "NAME": [(4, 4)], "ZONE": [(5, 5)], "LIST": [(6, 6)]},
             ("TZ", "INNER"))):
        regs, _, _ = m.find_regions(path, text)
        expect(regs == defs, "%s: the table of definitions is as before (no constant in it): %s" % (path, regs))
        consts, refused = m.top_statements(path, text)
        expect(consts == want and not refused, "%s: the constants with the comments above: %s %s" % (path, consts, refused))
        for name, spans in want.items():
            expect(m.spans_for(name, regs) == spans, "%s#%s resolves to its statement: %s" % (path, name, m.spans_for(name, regs)))
        for name in absent:
            expect(m.spans_for(name, regs) == [] and name not in consts, "%s#%s is no region: %s" % (path, name, consts))
        expect(m.spans_for("add" if path.endswith(".js") else "f", regs) == list(defs.values())[0], "the function keeps its one span")
    # done and the gate: a change in the statement is the task's; the next statement is another region.
    new = K_PY.replace("LIMIT = 5", "LIMIT = 6")
    expect(m.check_file("app/k.py", K_PY, new, ["LIMIT"], [], "HACK-001") == [], "a change in LIMIT by its holder")
    expect(m.check_file("app/k.py", K_PY, K_PY.replace("# the largest", "# the biggest"), ["LIMIT"], [], "HACK-001") == [],
           "the comment above is the statement's")
    errs = m.check_file("app/k.py", K_PY, new.replace('"x"', '"y"'), ["LIMIT"], [], "HACK-001")
    expect(errs and "falls in region NAME, not a region of HACK-001" in errs[0], "NAME is not LIMIT's: %s" % errs)
    for path, text, old, edited, own in (("web/k.js", K_JS, "let b = 2;", "let b = 3;", "b"),
                                         ("bin/k.sh", K_SH, "declare -a LIST=(a b)", "declare -a LIST=(a b c)", "LIST")):
        expect(m.check_file(path, text, text.replace(old, edited), [own], [], "HACK-001") == [], "%s#%s changed by its holder" % (path, own))
        errs = m.check_file(path, text, text.replace(old, edited), ["LIMIT"], [], "HACK-001")
        expect(errs and "not a region of HACK-001" in errs[0], "%s#%s is not LIMIT's: %s" % (path, own, errs))
    # PATH#new:NAME adds one; it is refused when NAME is already a constant, at done and when the plan is checked.
    expect(m.check_file("app/k.py", K_PY, K_PY + "EXTRA = 1\n", ["new:EXTRA"], [], "HACK-001") == [], "new:EXTRA adds it")
    errs = m.check_file("app/k.py", K_PY, K_PY + "EXTRA = 1\n", ["new:OTHER"], [], "HACK-001")
    expect(errs and "outside every region" in errs[0] and "app/k.py#new:EXTRA" in errs[0], "a new constant names its new: %s" % errs)
    errs = m.check_file("app/k.py", K_PY, new, ["new:LIMIT"], [], "HACK-001")
    expect(errs and "already exists in the base, so it is no longer new" in errs[0], "new:LIMIT at done: %s" % errs)
    rc, out = plan_cli(r, "const", {"app/k.py": K_PY, "web/k.js": K_JS, "bin/k.sh": K_SH},
                       [("app/k.py", "LIMIT"), ("app/k.py", "new:EXTRA"), ("web/k.js", "c"), ("bin/k.sh", "LIST")])
    expect(rc == 0 and out == "", "a plan naming constants publishes: %s %s" % (rc, out))
    rc, out = plan_cli(r, "const-new", {"app/k.py": K_PY, "bin/k.sh": K_SH}, [("app/k.py", "new:LIMIT"), ("bin/k.sh", "new:ZONE")])
    expect(rc == 1 and "app/k.py#new:LIMIT: already has LIMIT in the base: it is not new; claim it as app/k.py#LIMIT." in out
           and "bin/k.sh#new:ZONE: already has ZONE in the base" in out, "new: of a constant refused at plan: %s" % out)
    # Reads: the bytes of the statement.
    expect(m.region_text(K_PY, "app/k.py", "LIMIT") == "# the largest page\nLIMIT = 5\n", "Reads read the statement")
    gate = gate_case(r, "const-in", "app/k.py#LIMIT", {"app/k.py": new}, base_extra={"app/k.py": K_PY})
    expect(gate == "VERDICT OK", "the gate takes a change in the held constant: %s" % gate)
    gate = gate_case(r, "const-out", "app/k.py#LIMIT", {"app/k.py": new.replace('"x"', '"y"')}, base_extra={"app/k.py": K_PY})
    expect("Change outside the regions of HACK-001" in gate and "region NAME" in gate, "the gate refuses NAME: %s" % gate)
    return "Python, JS, shell constants; done, new:, plan, Reads, gate"


T_PY = ('# the tiles the dashboard knows\nTILES = [\n    "board",\n    "queue",\n]\nMAP = {\n    "a": 1,\n    "b": (2,\n          3),\n}\n'
        'TEXT = """\nline one\n"""\n\n\ndef f():\n    return TILES\n')
T_JS = ("const TABLE = {\n  a: 1,\n  b: [\n    2,\n  ],\n};\nconst T = `\nx ${y}\n`;\nconst NOSEMI = {\n  a: 1\n}\nconst V = base\n"
        "  ++counter\nconst W = a\n  .b()\n  .c();\n")
T_SH = ('ARR=(\n  a  # one\n  "b c"\n)\nMSG="line one\nline two"\nOUT=$(\n  echo hi\n)\nH=$(cat <<EOF\nbody\nEOF\n)\n'
        'LONG=one\\\ntwo\nf() {\n  :\n}\n')


def a_table_of_many_lines_is_one_region(r):
    m = regions_module(r)
    cases = (("app/t.py", T_PY, {"TILES": [(1, 5)], "MAP": [(6, 10)], "TEXT": [(11, 13)]}, {}),
             ("web/t.js", T_JS, {"TABLE": [(1, 6)], "T": [(7, 9)], "NOSEMI": [(10, 12)], "W": [(15, 17)]}, {"V": "line 13"}),
             ("bin/t.sh", T_SH, {"ARR": [(1, 4)], "MSG": [(5, 6)], "OUT": [(7, 9)], "LONG": [(14, 15)]}, {"H": "line 10"}))
    for path, text, want, unsure in cases:
        consts, refused = m.top_statements(path, text)
        expect(consts == want, "%s: one region per statement, every line of it: %s" % (path, consts))
        expect(sorted(refused) == sorted(unsure) and all(words in refused[n] for n, words in unsure.items()),
               "%s: a statement whose end cannot be told is refused with its line: %s" % (path, refused))
        regs, _, _ = m.find_regions(path, text)
        for name in unsure:
            expect(m.spans_for(name, regs) == [], "%s#%s is never guessed: %s" % (path, name, m.spans_for(name, regs)))
    # A line in the middle of the table is its holder's; the line after the table is not.
    new = T_PY.replace('    "queue",', '    "queue",\n    "agents",')
    expect(m.check_file("app/t.py", T_PY, new, ["TILES"], [], "HACK-001") == [], "an entry added to TILES by its holder")
    errs = m.check_file("app/t.py", T_PY, new, ["MAP"], [], "HACK-001")
    expect(errs and "falls in region TILES, not a region of HACK-001" in errs[0], "TILES is not MAP's: %s" % errs)
    errs = m.check_file("app/t.py", T_PY, T_PY.replace('    "a": 1,', '    "a": 9,'), ["TILES"], [], "HACK-001")
    expect(errs and "falls in region MAP" in errs[0], "MAP is not TILES's: %s" % errs)
    sh = T_SH.replace('  "b c"\n', '  "b c"\n  d\n')
    expect(m.check_file("bin/t.sh", T_SH, sh, ["ARR"], [], "HACK-001") == [], "an entry added to the array by its holder")
    errs = m.check_file("bin/t.sh", T_SH, T_SH.replace("body", "evil"), ["ARR", "OUT"], [], "HACK-001")
    expect(errs and "line 11 of the branch" in errs[0], "the here-document of an unsure statement is nobody's: %s" % errs)
    js = T_JS.replace("    2,\n", "    2,\n    3,\n")
    expect(m.check_file("web/t.js", T_JS, js, ["TABLE"], [], "HACK-001") == [], "an entry added to the JS table by its holder")
    errs = m.check_file("web/t.js", T_JS, T_JS.replace("  ++counter", "  ++other"), ["NOSEMI", "W"], [], "HACK-001")
    expect(errs and "line 14 of the branch" in errs[0], "the line of an unsure statement is nobody's: %s" % errs)
    # The statement grows over the next one: refused, as for a function.
    swallow = T_PY.replace('    "queue",\n]\n', '    "queue",\n    dict(\n').replace("          3),\n}\n", "          3),\n}),\n]\n")
    expect(swallow != T_PY and "dict(" in swallow and "}),\n]" in swallow, "the fixture: %s" % swallow)
    errs = m.check_file("app/t.py", T_PY, swallow, ["TILES"], [], "HACK-001")
    expect(errs, "TILES may not swallow MAP: %s" % errs)
    return "%d files: lists, mappings, strings, templates, arrays, $( ); unsure statements refused" % len(cases)


D_PY = ('X = 1\nX = 2\nY = 1\nY += 1\nif c:\n    Z = 1\nelse:\n    Z = 2\n\n\ndef g():\n    pass\n\n\ng = 3\nA, B = 1, 2\nC = D = 3\n'
        'ONE = 1\n')
D_JS = "var v = 1;\nv = 2;\nconst { a, b } = o;\nfunction g() {}\nvar g = 1;\nlet p = 1, q = 2;\nconst ONE = 1;\n"
D_SH = "S=1\nS=2\nT=1\nT+=2\nif c; then\n  U=1\nelse\n  U=2\nfi\ng() {\n  :\n}\ng=1\nONE=1\n"


def a_name_given_twice_is_refused(r):
    m = regions_module(r)
    cases = (("app/d.py", D_PY, {"ONE": [(18, 18)], "A": [(16, 16)], "C": [(17, 17)]},
              {"X": ("line 1", "line 2"), "Y": ("line 3", "line 4"), "Z": ("line 6", "line 8"), "g": ("lines 11-12", "line 15"),
               "B": ("line 16", "app/d.py#A"), "D": ("line 17", "app/d.py#C")}),
             ("web/d.js", D_JS, {"ONE": [(7, 7)], "a": [(3, 3)], "p": [(6, 6)]},
              {"v": ("line 1", "line 2"), "g": ("line 4", "line 5"), "b": ("line 3", "web/d.js#a"), "q": ("line 6", "web/d.js#p")}),
             ("bin/d.sh", D_SH, {"ONE": [(14, 14)]},
              {"S": ("line 1", "line 2"), "T": ("line 3", "line 4"), "U": ("line 6", "line 8"), "g": ("lines 10-12", "line 13")}))
    for path, text, want, refused_want in cases:
        consts, refused = m.top_statements(path, text)
        expect(consts == want, "%s: only the names given once are regions: %s" % (path, consts))
        expect(sorted(refused) == sorted(refused_want), "%s: the refused names: %s" % (path, sorted(refused)))
        regs, _, _ = m.find_regions(path, text)
        for name, words in refused_want.items():
            expect(all(w in refused[name] for w in words), "%s#%s is refused with %s: %s" % (path, name, words, refused[name]))
            expect(m.spans_for(name, regs) == [], "%s#%s never resolves to the first: %s" % (path, name, m.spans_for(name, regs)))
        first = text.split("\n")[0]
        name = first.split()[1] if first.startswith("var ") else first.split("=")[0].strip()
        errs = m.check_file(path, text, line_edit(text, 1, first + " "), [name], [], "HACK-001")
        expect(errs and refused[name] in " ".join(errs), "%s: done says why %s is refused: %s" % (path, name, errs))
    rc, out = plan_cli(r, "twice", {"app/d.py": D_PY}, [("app/d.py", "X"), ("app/d.py", "B"), ("app/d.py", "g"), ("app/d.py", "ONE")])
    expect(rc == 1 and "app/d.py#X: X is given a value more than once" in out and "write app/d.py#A" in out and
           "app/d.py#g: g is a function or a class" in out and "app/d.py#ONE" not in out, "the plan refuses each with its lines: %s" % out)
    # A function that was a region alone stays one; with a constant of its name it is refused, never the first.
    expect(m.find_regions("app/d.py", D_PY)[0]["g"] == [(11, 12)], "the table of definitions still has g")
    return "Python, JS, shell: twice, +=, if arms, function and constant, several names in one statement"


L_PY = 'import os\n\nA = 1\nprint("x")\nB = 2\n\n\ndef f():\n    return A\n'
L_SH = "set -e\nA=1\necho hi\nB=2\n"
L_JS = "import x from './x.js';\nconst A = 1;\nconsole.log(A);\nconst B = 2;\n"


def a_loose_line_is_still_nobodys(r):
    m = regions_module(r)
    checked = 0
    for path, text, loose, held in (("app/l.py", L_PY, (1, 4), (3, 5)), ("bin/l.sh", L_SH, (1, 3), (2, 4)), ("web/l.js", L_JS, (1, 3), (2, 4))):
        own = ["A", "B"] + (["f"] if path.endswith(".py") else [])
        lines = text.split("\n")
        for n in loose:
            errs = m.check_file(path, text, line_edit(text, n, lines[n - 1] + " "), own, [], "HACK-001")
            expect(len(errs) == 1 and "line %d of the branch" % n in errs[0] and "outside every region" in errs[0] and
                   "the whole file claimed (%s)" % path in errs[0] and "amend" in errs[0] and "row:" not in errs[0],
                   "%s: line %d is nobody's: %s" % (path, n, errs))
            checked += 1
        for n in held:
            expect(m.check_file(path, text, line_edit(text, n, lines[n - 1] + " "), own, [], "HACK-001") == [],
                   "%s: line %d is held: %s" % (path, n, lines[n - 1]))
    # Nothing refused before is accepted: a loose line next to a held statement, a line added after it.
    errs = m.check_file("app/l.py", L_PY, L_PY.replace("A = 1\n", "A = 1\nprint(A)\n"), ["A"], [], "HACK-001")
    expect(errs and "outside every region" in errs[0], "a call added after A: %s" % errs)
    errs = m.check_file("app/l.py", L_PY, L_PY.replace("A = 1\n", "A = 1; evil()\n"), ["A"], [], "HACK-001")
    expect(errs, "a second statement on A's line makes A no region: %s" % errs)
    gate = gate_case(r, "loose", "app/l.py#A,#B", {"app/l.py": L_PY.replace("import os", "import sys")}, base_extra={"app/l.py": L_PY})
    expect("Change outside the regions of HACK-001" in gate and "outside every region" in gate, "the gate refuses the import: %s" % gate)
    return "%d loose lines in Python, shell and JS refused, with the line and the way out" % checked


P_PY = 'A = 1\n\nB = 2\nC = 3\nD = 4\n\n\ndef f():\n    return A\n'


def two_tasks_hold_two_constants_of_one_file(r):
    m = regions_module(r)
    values = ["app/p.py#A", "app/p.py#B", "app/p.py#f", "app/p.py", "app/p.py#new:E", "app/p.py#block:x", "app/p.py#A"]
    _, _, ov = lib_run(r, "constants", values)
    for i, j, want in ((1, 2, "no"), (1, 3, "no"), (1, 5, "no"), (1, 4, "yes"), (1, 6, "yes"), (1, 7, "yes")):
        expect(ov[(i, j)][0] == want and ov[(j, i)][0] == want, "%s and %s: %s" % (values[i - 1], values[j - 1], ov[(i, j)]))
    # Two constants a blank line apart, and a function with a constant: the gate lands each beside the other.
    for name, own, mine, theirs in (("ab", "app/p.py#B", ("B = 2", "B = 20"), ("A = 1", "A = 10")),
                                    ("fa", "app/p.py#f", ("return A", "return A + 1"), ("D = 4", "D = 40"))):
        gate = gate_case(r, "two-" + name, own, {"app/p.py": P_PY.replace(*mine)}, moved={"app/p.py": P_PY.replace(*theirs)},
                         base_extra={"app/p.py": P_PY})
        expect(gate == "VERDICT OK", "%s lands beside the other task's change: %s" % (name, gate))
    # Next to each other: each task's change is inside its own statement and nowhere else.
    both_c = P_PY.replace("B = 2\nC = 3", "B = 21\nC = 31")
    for own, line, other in (("B", "B = 2", "C = 3"), ("C", "C = 3", "B = 2")):
        expect(m.check_file("app/p.py", P_PY, P_PY.replace(line, line + "1"), [own], [("HACK-002 (agent-2)", other[0])], "HACK-001") == [],
               "%s changes its own statement" % own)
        errs = m.check_file("app/p.py", P_PY, both_c, [own], [("HACK-002 (agent-2)", other[0])], "HACK-001")
        expect(errs and "falls in region %s, not a region of HACK-001" % other[0] in errs[0], "%s may not change %s: %s" % (own, other[0], errs))
    gate = gate_case(r, "two-adjacent", "app/p.py#C", {"app/p.py": P_PY.replace("C = 3", "C = 31")},
                     moved={"app/p.py": P_PY.replace("B = 2", "B = 21")}, base_extra={"app/p.py": P_PY})
    expect(gate in ("VERDICT OK", "VERDICT CONFLICT"), "adjacent statements: landed or a textual conflict for the human, never "
           "a scope refusal: %s" % gate)
    return "overlap by name; the gate lands B beside A and f beside D; adjacent B and C stay apart (%s)" % gate


# UAK-222, the kit's own files. The span of every constant is checked against a reading the code under test did not make:
# Python by `ast` and a plain scan up for the comments; shell by `bash -n`; JavaScript by the parser inside Node (acorn).
REFUSAL_KINDS = (("twice", "is given a value more than once"), ("also a function", "is a function or a class"),
                 ("not the first name", "is given its value in the statement at"), ("end not certain", "cannot be told for certain"),
                 ("crosses a region", "share lines: it is no region"))
# UAK-382: no count of the kit's own files is compared with a number measured by hand, for no kind of refusal: each name
# refused as "twice", "not the first name", "also a function" or "end not certain" is checked one by one against a reading
# of our own (`_refusal_problem`), and so is each name that reading takes for a plain constant (the kit holds it or refuses
# it). Only "crosses a region" keeps a bound, 0: it means two regions on one line, whatever the kit's size.
JS_PARSE = r"""
const acorn = require('internal/deps/acorn/acorn/dist/acorn');
const items = JSON.parse(require('fs').readFileSync(0, 'utf8'));
const out = items.map(function (it) {
  let tree = null, err = '';
  for (const type of ['module', 'script']) {
    try { tree = acorn.parse(it.text, {ecmaVersion: 'latest', sourceType: type, locations: true, allowHashBang: true}); break; }
    catch (e) { err = String(e.message); }
  }
  if (!tree) return {ok: false, why: err};
  const body = tree.body, n = body[0];
  const decl = n && (n.type === 'ExportNamedDeclaration' ? n.declaration : n);
  const names = [];
  if (decl && decl.type === 'VariableDeclaration') for (const d of decl.declarations) if (d.id.type === 'Identifier') names.push(d.id.name);
  return {ok: true, count: body.length, kind: decl ? decl.type : '', first: n ? n.loc.start.line : 0, last: n ? n.loc.end.line : 0, names: names};
});
process.stdout.write(JSON.stringify(out));
"""


def _independent_python(text):
    """{name: (first, last, shared)} for the first name of every assignment at the top of a Python file, by `ast` alone: the
    comment lines right above are found by a plain scan up (a `#` in column 0, no blank line, nothing of another statement)."""
    src = text.replace("\r\n", "\n")
    raw = src.split("\n")
    body = ast.parse(src).body
    out, prev_end = {}, 0
    for idx, node in enumerate(body):
        if isinstance(node, ast.Assign) or (isinstance(node, ast.AnnAssign) and node.value is not None):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            names = sorted((x.lineno, x.col_offset, x.id) for t in targets for x in ast.walk(t)
                           if isinstance(x, ast.Name) and isinstance(x.ctx, ast.Store))
            if names:
                first = node.lineno
                while first - 1 > prev_end and raw[first - 2].startswith("#") and "uak-region:" not in raw[first - 2] \
                        and not (first - 1 == 1 and raw[0].startswith("#!")):
                    first -= 1
                while first < node.lineno and first <= 2 and re.match(r"^[ \t\f]*#.*?coding[:=]", raw[first - 1]):
                    first += 1
                shared = prev_end >= node.lineno or (idx + 1 < len(body) and body[idx + 1].lineno <= node.end_lineno)
                out.setdefault(names[0][2], []).append((first, node.end_lineno, shared))
        prev_end = node.end_lineno
    return out, body


def _comment_start(raw, k, prefixes):
    """The first line of the comments right above line k (1-based), the way a person reads them: lines with the same
    indentation that start with one of prefixes, no blank line between, never the `#!` line or a region marker."""
    cols = len(raw[k - 1]) - len(raw[k - 1].lstrip(" \t"))
    first = k
    while first > 1:
        above = raw[first - 2]
        if not above.strip().startswith(prefixes) or len(above) - len(above.lstrip(" \t")) != cols or "uak-region:" in above \
                or (first == 2 and above.startswith("#!")):
            break
        first -= 1
    return first


def _bash_parses(bash, text):
    done = subprocess.run([bash, "-n"], input=text.encode("utf-8", "surrogateescape"), stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)
    return done.returncode == 0


@functools.lru_cache(maxsize=4)
def _python_tree(text):
    return ast.parse(text.replace("\r\n", "\n"))


@functools.lru_cache(maxsize=4)
def _python_bindings(text):
    """({name: [line of each value given to it at the top of the module]}, the functions and classes there), by `ast`."""
    tree = _python_tree(text)
    given, defs, todo = {}, set(), [(n, n.lineno) for n in tree.body]
    while todo:
        node, line = todo.pop()
        line = getattr(node, "lineno", line)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            defs.add(node.name)
            continue
        if isinstance(node, (ast.Lambda, ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
            continue
        name = None
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            name = node.id
        elif isinstance(node, ast.alias) and node.name != "*":
            name = node.asname or node.name.split(".")[0]
        elif isinstance(node, ast.ExceptHandler) or type(node).__name__ in ("MatchAs", "MatchStar"):
            name = node.name
        elif type(node).__name__ == "MatchMapping":
            name = node.rest
        if name:
            given.setdefault(name, []).append(line)
        todo.extend((child, line) for child in ast.iter_child_nodes(node))
    return given, defs


# ---------------------------------------------------------------- UAK-382: the second reading knows where a line is
# Shell and JavaScript are read here a second time, by a reader that shares no line with regions.py: regions.py reads a
# shell file line by line (a regular expression for a function's first line, its end by indentation, a table of here-
# document lines); this one reads it character by character as bash does, with a stack of what is open (quotes, $( ), ${ },
# arrays, { }, ( ), case, here-documents by their terminators), and so knows of every `NAME=` whether it starts a command
# and inside what. bash then confirms where it puts the functions (`_functions_as_bash_reads_them`).
#
# Where it is blind, and the wrong reading of regions.py that would be missed:
#   - a function whose body is not `{ }` or `( )`, or one made with `eval` or an alias: its body reads as the top of the
#     file, so a reader that counted the values in it would not be caught for that function;
#   - `$((` is read as arithmetic, never as `$( (`: a value in such a subshell would read as text and a true refusal that
#     names it would be called false (red, never a silent pass);
#   - bash confirms that each function this reader found is one whole command and that the file still parses without
#     them; it cannot say that a function ends EARLIER than found (the function then holds whole commands that follow it):
#     a value in those commands is called "inside the function", so a true refusal naming it turns red, never green;
#   - regions.py ends a function at the first line back at the indentation of its first line (its stated rule), and on
#     main true refusals rest on values in the rest of such a function (adopt.sh: the body of adopt_main stands at
#     column 0; clock: a line of Python at column 0 in a string inside epoch_in). The amend of 2026-12-22 states it as a
#     limit and `_sh_lost_to_the_reader` is the one place that allows it: a reader that counted function-body values only
#     there is not caught; in a function that stands indented under its first line it is. That one place does not read
#     the file a second time: it asks regions.py itself where it ends each function (the only use of the code under test
#     in this reading; its comment says why), and that answer is held from outside by ends written as numbers and by the
#     floor of `_sh_ordinary`;
#   - the second half of that limit (the amend of 2026-12-22 after the fourth review): regions.py knows a here-document
#     only by a plain name, the first on its line, and reads the text of any other as code. `_sh_text_lost_to_the_reader`,
#     beside the first half, takes a line of such text for the top of the file as the reader does, asking the reader's own
#     table which here-documents it knows: a reader that counted values in the text of a here-document it does not know is
#     not caught; in the text of one it knows it is. NOT conceded, and red on a valid file today: text of such a
#     here-document that holds a lone quote (`cat <<\EOF`, a line `don't`) opens a string TO THE READER, and it then loses
#     the real constants below ("the kit neither holds it nor refuses it"), which is the reader's defect truly told;
#   - text in quotes that opens and closes on one line that is itself at the top (hook: `awk '… {keep=(n > last)} …'`):
#     regions.py reads by line and counts it, and so does `_sh_values`; a reader that counted more of such text is not
#     caught. Text in quotes or in a $( ) that runs over lines is not a value: a line that starts inside it is refused;
#   - it reads bash: a file of another shell that bash does not parse is refused aloud, not guessed.
_SH_ASSIGN = re.compile(r"([A-Za-z_][A-Za-z0-9_]*)(\[[^\]\n]*\])?(\+?=)")
_SH_WORD = re.compile(r"[^\s;&|<>()'\"`$\\]+")
_SH_FNAME = re.compile(r"[A-Za-z_][\w.:-]*$")
_SH_PARENS = re.compile(r"[ \t]*\([ \t]*\)")
# The word of a here-document as bash takes it: pieces in single or double quotes whole (a blank in them is part of the
# word: `<<"END OF"`), a backslash with the character after it, and plain characters up to a blank or an operator.
_SH_HERE_WORD = re.compile(r"""[ \t]*((?:'[^'\n]*'|"(?:\\.|[^"\\\n])*"|\\.|[^\s;&|<>()'"\\])+)""")
_SH_HERE_PIECE = re.compile(r"""'([^'\n]*)'|"((?:\\.|[^"\\\n])*)"|\\(.)|(.)""", re.S)
_SH_DECL = ("export", "readonly", "declare", "typeset", "local")
_SH_STARTS = ("if", "then", "else", "elif", "do", "while", "until", "!", "time")
_SH_ENDS = " \t\n;&|<>()"


def _sh_here_end(word):
    """The line that ends the here-document whose word is written `word`: the word with its quotes removed as bash removes
    them (all is literal in single quotes; in double quotes a backslash goes only before `$`, a backquote, `"` or a
    backslash; outside quotes a backslash goes and the character after it stays)."""
    out = []
    for single, double, escaped, plain in _SH_HERE_PIECE.findall(word):
        out.append(single or re.sub(r'\\([$`"\\])', r"\1", double) or escaped or plain)
    return "".join(out)


@functools.lru_cache(maxsize=8)
def _shell_reading(text):
    """What a shell file holds, read as bash reads it. values: {name: [(line, where, statement)]} for every `NAME=` that
    starts a command (or follows export, readonly, declare, typeset, local): where is "" at the top of the file (an `if`,
    a loop, a `{ }` or a `( )` there is still the top) or says what holds it; funcs: [(name, start, end, cut)] in
    characters; here: the lines of here-documents; heredocs: [(where its `<<` starts, where its word ends, its first line of
    text, the line that ends it)]; stmts: the commands that give values; unread: why it could not read."""
    s = text.replace("\r\n", "\n")
    starts = [0] + [k + 1 for k, ch in enumerate(s) if ch == "\n"]
    values, funcs, here, stmts, unread, at, spans, heredocs = {}, [], set(), [], [], [], [], []
    stack = []  # what is open: [kind, ...]
    cmd, decl, inword, redir, fn_kw, fn_wait, cur, loop = True, False, False, False, False, None, None, False
    kw, first, pending, i, n = 0, 0, [], 0, len(s)

    def push(frame):
        stack.append(frame)
        at.append(i)

    def pop():
        spans.append((at.pop(), i, stack[-1][0]))
        return stack.pop()

    def line_of(k):
        return bisect.bisect_right(starts, k)

    def where():
        for f in stack:
            if f[0] == "fn":
                return "inside the body of the function %s" % f[1]
        return "inside a $( ) or a string" if any(f[0] in ("$(", "`", '"', "${") for f in stack) else ""

    def flag(key):
        for st in [cur] + [f[3] for f in stack if f[0] == "$("]:
            if st is not None:
                st[key] = True

    def end_command():
        nonlocal cmd, decl, cur, loop
        if cur is not None:
            cur["end"] = i
        cmd, decl, cur, loop = True, False, None, False

    def value(m):
        nonlocal cur
        if cur is None:
            cur = {"line": line_of(first), "start": first, "names": [], "only": True, "odd": False, "here": False, "case": False,
                   "end": None, "top": not stack and not kw}
            stmts.append(cur)
        cur["names"].append(m.group(1))
        cur["odd"] = cur["odd"] or bool(m.group(2)) or m.group(3) == "+="
        values.setdefault(m.group(1), []).append((line_of(m.start()), where(), cur))

    def substitution():
        nonlocal cmd, decl, cur, inword
        push(["$(", cmd, decl, cur, True])
        cmd, decl, cur, inword = True, False, None, False

    def close_function(end):
        opened = at[-1]
        f = pop()
        funcs.append((f[1], f[2], end, not pending, opened))

    while i < n:
        c = s[i]
        top = stack[-1][0] if stack else ""
        if top == "'":
            j = s.find("'", i)
            if j < 0:
                break
            i = j  # the string's span ends at its closing quote: the lines it runs over are text (`trap '…'` in guard)
            pop()
            i = j + 1
        elif top in ('"', "`", "$'"):
            if c == "\\":
                i += 2
            elif c == ("'" if top == "$'" else top):
                pop()
                i += 1
            elif top == '"' and s.startswith("$((", i):
                push(["((", 2])
                i += 3
            elif top == '"' and s.startswith("$(", i):
                substitution()
                i += 2
            elif top == '"' and s.startswith("${", i):
                push(["${"])
                i += 2
            elif top == '"' and c == "`":
                push(["`"])
                i += 1
            else:
                i += 1
        elif top == "((":
            stack[-1][1] += (c == "(") - (c == ")")
            if not stack[-1][1]:
                pop()
            i += 1
        elif top in ("${", "[["):
            if c == "\\":
                i += 2
            elif top == "${" and c == "}":
                pop()
                i += 1
            elif top == "[[" and s.startswith("]]", i) and (i + 2 >= n or s[i + 2] in _SH_ENDS):
                pop()
                i += 2
            elif c == '"' or c == "`" or (c == "'" and not any(f[0] == '"' for f in stack)):
                push([c])
                i += 1
            elif s.startswith("$((", i):
                push(["((", 2])
                i += 3
            elif s.startswith("$(", i):
                substitution()
                i += 2
            elif s.startswith("${", i):
                push(["${"])
                i += 2
            else:
                i += 1
        elif s.startswith("\\\n", i):
            i += 2
        elif c in " \t":
            inword = False
            i += 1
        elif c == "\n":
            inword = False
            if top != "arr":
                end_command()
            i += 1
            while pending:
                word, dash, opened, closed = pending.pop(0)
                found, text_from = False, line_of(i)
                while i < n and not found:
                    j = s.find("\n", i)
                    j = n if j < 0 else j
                    here.add(line_of(i))
                    found = (s[i:j].lstrip("\t") if dash else s[i:j]) == word
                    i = min(j + 1, n)
                if not found:
                    unread.append("the here-document %s never ends" % word)
                heredocs.append((opened, closed, text_from, line_of(i - 1)))
        elif c == "#" and not inword:
            j = s.find("\n", i)
            i = n if j < 0 else j
        elif s.startswith("&>", i):
            redir, inword = True, False
            i += 2
        elif c in ";&|":
            inword = False
            if top == "case" and s.startswith((";;", ";&"), i):
                stack[-1][1] = "pat"
                while i + 1 < n and s[i + 1] in ";&":
                    i += 1
            end_command()
            i += 1
        elif c in "<>":
            inword = False
            if s.startswith("<<<", i):
                redir = True
                i += 3
            elif s.startswith("<<", i):
                i += 2
                dash = s.startswith("-", i)
                m = _SH_HERE_WORD.match(s, i + dash)
                if m:
                    pending.append((_sh_here_end(m.group(1)), dash, i - 2, m.end()))
                    i = m.end()
                    flag("here")
                else:
                    unread.append("line %d: a << with no word after it" % line_of(i))
            elif s.startswith(("<(", ">("), i):
                substitution()
                inword = False
                stack[-1][4] = False
                i += 2
            else:
                while i < n and s[i] in "<>&|":
                    i += 1
                redir = True
        elif c == "(":
            inword = False
            if top == "case" and stack[-1][1] != "body":
                i += 1
            elif fn_wait:
                push(["fn", fn_wait[0], fn_wait[1]])
                fn_wait, cmd = None, True
                i += 1
            elif cmd and s.startswith("((", i):
                push(["((", 2])
                cmd = False
                i += 2
            else:
                push(["("])
                cmd = True
                i += 1
        elif c == ")":
            inword = False
            i += 1
            if top == "case":
                stack[-1][1] = "body"
                cmd, decl = True, False
            elif top == "$(":
                _, cmd, decl, cur, inword = pop()
            elif top == "arr":
                cmd, inword = pop()[1], True
            elif top == "(":
                pop()
                cmd = False
            elif top == "fn":
                close_function(i)
                cmd = False
            else:
                unread.append("line %d: a ) that closes nothing" % line_of(i - 1))
        else:
            if not inword:
                inword = True
                m = _SH_WORD.match(s, i)
                w = m.group(0) if m else ""
                whole = i + len(w) >= n or s[i + len(w)] in _SH_ENDS
                a = _SH_ASSIGN.match(s, i)
                if redir:
                    redir = False
                elif top == "arr":
                    pass
                elif top == "case" and stack[-1][1] != "body":
                    if whole and w == "in" and stack[-1][1] == "head":
                        stack[-1][1] = "pat"
                    elif whole and w == "esac" and stack[-1][1] == "pat":
                        pop()
                        kw -= 1
                        cmd = False
                elif fn_kw:
                    fn_kw, fn_wait, cmd, inword = False, (w, first), True, False
                    m2 = _SH_PARENS.match(s, i + len(w))
                    i = m2.end() if m2 else i + len(w)
                    continue
                elif loop and whole and w == "do":  # `for NAME do`: over the arguments
                    loop, cmd, inword = False, True, False
                    kw += 1
                    i += 2
                    continue
                elif cmd or decl:
                    if cmd and cur is None:
                        first = i
                    if a:
                        fn_wait = None
                        value(a)
                        i = a.end()
                        if s.startswith("(", i):
                            push(["arr", cmd])
                            i += 1
                        continue
                    if not cmd:
                        pass  # an option or a bare name after export, declare, local: no value
                    elif whole and w == "{":
                        push(["fn", fn_wait[0], fn_wait[1]] if fn_wait else ["{"])
                        fn_wait, inword = None, False
                        i += 1
                        continue
                    elif whole and w == "}":
                        if top == "fn":
                            close_function(i + 1)
                        elif top == "{":
                            pop()
                        else:
                            unread.append("line %d: a } that closes nothing" % line_of(i))
                        cmd = False
                    elif whole and w in _SH_STARTS:
                        kw += w in ("if", "do")
                        inword = False
                        i += len(w)
                        continue
                    elif whole and w in ("fi", "done"):
                        kw -= 1
                        cmd = False
                    elif whole and w == "esac" and top == "case":
                        pop()
                        kw -= 1
                        cmd = False
                    elif whole and w == "case":
                        push(["case", "head"])
                        kw += 1
                        flag("case")
                        cmd = False
                    elif whole and w in ("for", "select"):
                        loop, cmd = True, False
                    elif whole and w == "function":
                        fn_kw, cmd, inword = True, False, False
                        i += len(w)
                        continue
                    elif whole and w == "[[":
                        push(["[["])
                        cmd = False
                        i += 2
                        continue
                    elif whole and w in _SH_DECL:
                        decl, cmd = True, False
                    else:
                        m2 = _SH_PARENS.match(s, i + len(w)) if whole and _SH_FNAME.match(w) else None
                        if m2:
                            fn_wait, cmd, inword = (w, i), True, False
                            i = m2.end()
                            continue
                        cmd, fn_wait = False, None
                        if cur is not None:
                            cur["only"] = False
            c = s[i]
            if c == "\\":
                i += 2
            elif c in "'\"`":
                push([c])
                i += 1
            elif s.startswith("$'", i):
                push(["$'"])
                i += 2
            elif s.startswith("$((", i):
                push(["((", 2])
                i += 3
            elif s.startswith("$(", i):
                substitution()
                i += 2
            elif s.startswith("${", i):
                push(["${"])
                i += 2
            else:
                i += 1
    if stack:
        unread.append("it ends with %s still open" % ", ".join(f[0] for f in stack))
    text_lines = set()
    for a, b, kind in spans:
        if kind in ("'", '"', "$'", "`", "$(", "${", "((", "arr"):
            text_lines.update(range(line_of(a) + 1, line_of(b) + 1))
    return {"text": s, "lines": s.split("\n"), "values": values, "funcs": funcs, "here": here, "stmts": stmts, "unread": unread,
            "line_of": line_of, "text_lines": text_lines, "heredocs": heredocs}


def _sh_alone(rd, st):
    """The command st only gives values, has no here-document and no `case` in it, and nothing else shares its lines: the
    kind of statement whose end a plain reading can tell."""
    s, a, b = rd["text"], st["start"], st["end"]
    if b is None or not st["only"] or st["here"] or st["case"]:
        return False
    rest = s[b:(s.find("\n", b) + 1 or len(s) + 1) - 1]
    looks_like_code = re.search(r"(?m)^[ \t]*(?:function[ \t]+\w|[A-Za-z_][\w.:-]*[ \t]*\([ \t]*\))", s[a:b].split("\n", 1)[-1] if "\n" in s[a:b] else "")
    return not s[s.rfind("\n", 0, a) + 1:a].strip() and re.match(r";?[ \t]*(?:#.*)?$", rest) is not None and not looks_like_code


@functools.lru_cache(maxsize=8)
def _sh_ends_by_the_reader(m, text):
    """The line where the finder m itself ends each function of `_shell_reading(text)["funcs"]`, in their order: its own
    `scan_end`, asked as its `shell_regions` asks it (its lines, the line that opens the body, the indentation of the
    function's first line, its own table of here-document lines)."""
    rd = _shell_reading(text)
    lines = m.split_lines(rd["text"])
    skip = m.heredoc_lines(lines)
    ends = []
    for _, a, _, _, opened in rd["funcs"]:
        head = rd["lines"][rd["line_of"](a) - 1]
        ends.append(m.scan_end(lines, rd["line_of"](opened), len(head) - len(head.lstrip(" \t")), skip))
    return tuple(ends)


def _sh_lost_to_the_reader(rd, m, index, k):
    """THE ALLOWANCE (plan v7.1, amend of 2026-12-22 to UAK-382, point a), in this one place. Line k is in the body of
    the function rd["funcs"][index] as bash reads it, and regions.py does not keep it there: its reader ends a shell
    function at the first line back at the indentation of the function's first line, and every line of the body after that
    end is the top of the file TO THE READER; a value given there counts for it (161 lines in 57 refusals on main;
    `MSG_WHERE_NOTE` in lib/messages.sh is a real constant lost to it). This task cannot change regions.py and must be
    green on main, so the second reading takes those lines for the top too.
    BY DESIGN (the maintainer's decision of 2026-12-22, after the third review) the end is THE READER'S OWN ANSWER: the
    finder under test is asked where it ends the function (`_sh_ends_by_the_reader`: its `scan_end`), and nothing of its
    rule is written again here. The copy of the rule that stood here did not match it (the reader sets aside only the
    here-documents whose word it recognises: `<<\\EOF`, `<<'END-USAGE'`, `<<1EOF` and a second one on a line are none to
    it) and turned ordinary functions red. What is conceded is a defect of the reader, so only the reader can say how
    far it goes. Everything up to the reader's end is judged by the second reading alone, as everywhere else.
    Two things keep the reader from widening its own allowance: the ends it gives today are written as numbers in ENDS and
    HERE_WORDS (a_shell_function_ends_where_the_reader_ends_it), and on the kit's own files every function that stands
    indented under its first line must end, to the reader, where bash ends it (`_sh_ordinary`, in the case of the kit's
    own files): a reader that cut such a function short would be red with its file and line.
    A later task on regions.py that ends a function where bash ends it REMOVES this function, `_sh_ends_by_the_reader`
    and the one call in `_sh_place`: the reader must then agree with bash, and the files of ENDS and HERE_WORDS say
    "inside" for every line of a body."""
    return k > _sh_ends_by_the_reader(m, rd["text"])[index]


@functools.lru_cache(maxsize=8)
def _sh_here_by_the_reader(m, text):
    """The lines the finder m itself takes for the text of here-documents (and the lines that end them): its own
    `heredoc_lines`, asked as its `shell_regions` and `top_statements` ask it, which reads the words with its own
    `SH_HEREDOC`."""
    return frozenset(m.heredoc_lines(m.split_lines(_shell_reading(text)["text"])))


def _sh_text_lost_to_the_reader(rd, m, k):
    """THE ALLOWANCE, its second half (plan v7.1, the amend of 2026-12-22 to UAK-382 after the fourth review), right beside
    the first. Line k is the text of a here-document as bash reads it, and regions.py does not know that here-document:
    its reader knows one only when its word is a plain name (`[A-Za-z_]` then letters, digits or `_`, in quotes or not)
    and it is the first on its line; with any other word (`<<\\EOF`, `<<'END-USAGE'`, `<<"END OF"`, `<<1EOF`, `<<!`, a
    second here-document on a line) it reads the TEXT as code, so a line `NAME=1` there is a value at the top of the file
    TO THE READER, and it refuses NAME as "twice" in a valid file. This task cannot change regions.py and must be green on
    ordinary work, so the second reading takes such a line for the top too (inside a function the first half decides:
    such text, back at the function's indentation, ends the function to the reader).
    As in the first half nothing of the reader's rule is written again here: the reader is asked which here-documents it
    knows (`_sh_here_by_the_reader`: its own `heredoc_lines`, which reads the words with its own `SH_HEREDOC`). NOT
    conceded: the text of a here-document the reader does know (`<<EOF`, `<<'EOF'`, `<<"EOF"`, `<<-EOF`) is text
    wherever it stands, and a reader that counted a value there is red. What keeps the reader from widening this
    allowance by forgetting words: what it says of thirteen words is written as numbers in HERE_TEXTS
    (a_here_document_is_read_as_bash_reads_it), and on the kit's own files every here-document alone on its line whose
    word the reader's own `SH_HEREDOC` takes must be in the reader's table (the floor in the case of the kit's own files).
    A later task on regions.py that reads the word of a here-document as bash does REMOVES this function with
    `_sh_lost_to_the_reader`, and the rows of HERE_TEXTS marked "not known" tell its author so."""
    return k not in _sh_here_by_the_reader(m, rd["text"])


def _sh_ordinary(rd, index):
    """The last line of the function rd["funcs"][index] when it is written the ordinary way, else 0: every line of its
    body stands indented deeper than its first line and its last line, a `}` or a `)`, stands at the indentation of the
    first. No rule of regions.py is used to say so, only the columns of the file and the end bash confirmed."""
    lines = rd["lines"]
    _, a, b, _, opened = rd["funcs"][index]
    head = lines[rd["line_of"](a) - 1]
    col, first, last = len(head) - len(head.lstrip(" \t")), rd["line_of"](opened), rd["line_of"](b - 1)
    if last <= first or len(lines[last - 1]) - len(lines[last - 1].lstrip(" \t")) != col or not lines[last - 1].lstrip(" \t").startswith(("}", ")")):
        return 0
    if any(l.strip() and len(l) - len(l.lstrip(" \t")) <= col for l in lines[first:last - 1]):
        return 0
    return last


def _sh_place(rd, k, m):
    """"" when line k of a shell file is at the top of the file, else what holds it: a here-document, a string or a $( )
    that runs over lines, or the body of a function, from the functions bash confirmed and never from regions.py. One
    allowance, in two halves that stand side by side: the lines of a body after the line where the finder m ends the
    function are the top of the file (`_sh_lost_to_the_reader`), and so is the text of a here-document that m does not
    know (`_sh_text_lost_to_the_reader`; in a function body that m still holds it stays inside). The text of a
    here-document m knows is text wherever it stands."""
    if k in rd["text_lines"]:
        return "starts inside a string or a $( )"
    if k in rd["here"] and not _sh_text_lost_to_the_reader(rd, m, k):
        return "is the text of a here-document"
    for index, (name, a, b, _, opened) in enumerate(rd["funcs"]):
        if rd["line_of"](opened) < k <= rd["line_of"](b - 1) and not _sh_lost_to_the_reader(rd, m, index, k):
            return "is the text of a here-document" if k in rd["here"] else "is inside the body of the function %s" % name
    return ""


def _sh_values(rd, name, a, b, m):
    """How many times lines a-b of a shell file give name a value at the top of the file: `NAME=` as the start of a word
    (text in quotes on a line that is itself at the top counts, as regions.py reads by line: see the blind spots). m: the
    finder under test, asked only inside the one allowance (`_sh_place`)."""
    lines = rd["lines"]
    return sum(len(re.findall(r"(?<![\w$.-])%s(?:\[[^\]\n]*\])?\+?=" % re.escape(name), lines[k - 1]))
               for k in range(a, min(b, len(lines)) + 1) if not lines[k - 1].lstrip().startswith("#") and not _sh_place(rd, k, m))


def _functions_as_bash_reads_them(bash, items):
    """items: [(file, its shell reading)]. For each file bash must take, as whole commands, the file with every function
    the reading found cut out (a `:` in its place) and those functions alone. One bash for all the files; one a file only
    to name the file that fails. Returns how many functions bash confirmed."""
    def probe(rd):
        s, rest, cut, last = rd["text"], [], [], 0
        for name, a, b, clean, _ in sorted(rd["funcs"], key=lambda f: f[1]):
            if a < last or not clean:
                continue  # a function inside another one; one whose here-document ends after it
            rest.append(s[last:a] + ":" + "\n" * s.count("\n", a, b))
            cut.append(s[a:b])
            last = b
        return "".join(rest) + s[last:] + "\n" + "\n".join(cut) + "\n", len(cut)
    probes = [(rel, rd) + probe(rd) for rel, rd in items if rd["funcs"]]
    if not _bash_parses(bash, "\n".join(p[2] for p in probes)):
        for rel, rd, text, _ in probes:
            expect(_bash_parses(bash, text) or not _bash_parses(bash, rd["text"]),
                   "%s: bash does not read its functions where the second reading puts them (%s): with them cut out, or "
                   "alone, the file no longer parses" % (rel, ", ".join("%s at line %d" % (f[0], rd["line_of"](f[1])) for f in rd["funcs"][:8])))
    return sum(p[3] for p in probes)


# JavaScript: regions.py keeps a function from its first line to the next line at column 0 (indentation); this reader
# closes it where its brackets close, with strings, templates, comments and regular expressions blanked first.
# Where it is blind: (1) like regions.py it calls a function only what starts at column 0 (the parts under pages/ are the
# inside of one function each, cut in files): a `var` in a callback or in an indented function is a value at the top for
# both readings, so a reader that began to count `let`, `const` or a plain `x = 1` there would be caught, one that counts
# `var` there is not told from the code under test; (2) a `/` is a regular expression by the word or the sign before it,
# as every reader without a grammar does: a division read as one would blank code to the end of the line, and a value
# there would read as text (a true refusal turns red, never a silent pass).
_JS_ID = r"[A-Za-z_$][\w$]*"
_JS_DECL = re.compile(r"(?:export[ \t]+)?(?:const|let|var)[ \t]")
_JS_REGEX_BEFORE = ("return", "typeof", "case", "do", "else", "in", "of", "void", "yield", "await", "delete", "new")


def _js_declared(code):
    """The names a declaration gives, in order: `code` is its text after const / let / var, strings blanked."""
    names, depth, head, piece = [], 0, True, ""
    for k, c in enumerate(code + ","):
        if k == len(code):
            depth = 0  # the text may stop inside a bracket (a line cut at its `;`)
        if c in "{([":
            depth += 1
        elif c in "})]":
            depth -= 1
        if depth < 0 or (c == ";" and depth == 0):
            c, depth = ",", 0
        if c == "=" and depth == 0 and head and code[k + 1:k + 2] not in ("=", ">") and code[k - 1:k] not in ("=", "!", "<", ">"):
            head = False
        if c == "," and depth == 0:
            found = re.findall(r"(%s)[ \t\n]*(:?)" % _JS_ID, piece.split(":", 1)[0] if not piece.lstrip().startswith(("{", "[")) else piece)
            names += [x for x, colon in found if not colon][:None if piece.lstrip().startswith(("{", "[")) else 1]
            head, piece = True, ""
        elif head:
            piece += c
    return names


@functools.lru_cache(maxsize=8)
def _js_reading(text):
    """(lines of the code with strings, templates, comments and regular expressions blanked; for each line (brackets open
    at its start, whether it starts inside a template or a comment); {line: name} for the lines of a function or a class
    that starts at column 0; the names of those)."""
    s = text.replace("\r\n", "\n")
    out, stack, state, i, n, prev = [], [], [(0, False)], 0, len(s), ""
    while i < n:
        c, top = s[i], (stack[-1] if stack else "")
        if c == "\n":
            if top in ("'", '"', "//"):
                stack.pop()
            out.append("\n")
            state.append((sum(1 for f in stack if f in ("{", "(", "[", "${")), bool(stack) and stack[-1] in ("`", "/*")))
            i += 1
        elif top == "//":
            i += 1
        elif top == "/*":
            if s.startswith("*/", i):
                stack.pop()
                i += 1
            i += 1
        elif top in ("'", '"', "`"):
            if c == "\\" and s[i + 1:i + 2] != "\n":
                i += 2
            elif c == top:
                stack.pop()
                out.append(c)
                prev = "a"
                i += 1
            elif top == "`" and s.startswith("${", i):
                stack.append("${")
                i += 2
            else:
                i += 1
        elif s.startswith("//", i) or s.startswith("/*", i):
            stack.append(s[i:i + 2])
            i += 2
        elif c in "'\"`":
            stack.append(c)
            out.append(c)
            i += 1
        elif c == "/" and (prev == "" or prev in "(,=:[!&|?{};+-*%<>~^" or prev in _JS_REGEX_BEFORE):
            j, cls = i + 1, False
            while j < n and s[j] != "\n" and (s[j] != "/" or cls):
                if s[j] == "\\":
                    j += 1
                elif s[j] in "[]":
                    cls = s[j] == "["
                j += 1
            out.append("a")
            i, prev = (j if s[j:j + 1] == "\n" else j + 1), "a"
        elif c.isalnum() or c in "_$":
            j = i
            while j < n and (s[j].isalnum() or s[j] in "_$"):
                j += 1
            out.append(s[i:j])
            i, prev = j, s[i:j]
        else:
            if c in "{([":
                stack.append(c)
            elif c in "})]" and top in {"}": ("{", "${"), ")": ("(",), "]": ("[",)}[c]:
                stack.pop()
            if not c.isspace():
                prev = c
            out.append(c)
            i += 1
    lines = "".join(out).split("\n")
    state += [state[-1]] * (len(lines) + 1 - len(state))
    in_def, defs = {}, set()
    for k, line in enumerate(lines, 1):
        if state[k - 1] != (0, False) or k in in_def:
            continue
        m = re.match(r"(?:export[ \t]+(?:default[ \t]+)?)?(?:(?:async[ \t]+)?function\b[ \t]*\*?|(?:abstract[ \t]+)?class\b)[ \t]*(%s)?" % _JS_ID, line)
        if not m:
            m = re.match(r"(?:(?:export[ \t]+)?(?:const|let|var)[ \t]+)?(%s(?:\.%s)*)[ \t]*(?::[^=]*)?=[ \t]*(?:async\b[ \t]*)?"
                         r"(?:function\b|\([^()]*\)[ \t]*(?::[^=]*)?=>|%s[ \t]*=>)" % (_JS_ID, _JS_ID, _JS_ID), line)
        if not m:
            continue
        defs.add(m.group(1))
        brace, j = False, k
        while j <= len(lines):
            brace = brace or "{" in lines[j - 1]
            in_def[j] = m.group(1)
            if state[j][0] == 0 and (brace or lines[j - 1].rstrip().endswith(";")):
                break
            j += 1
    return lines, state, in_def, defs


def _js_values(rd, name, a, b):
    """How many times lines a-b give name a value at the top of the file: a declaration or an assignment that starts at
    column 0 with nothing open, or a `var` inside brackets (it is the file's own unless a function holds it)."""
    lines, state, in_def, _ = rd
    ident = r"(?<![\w$.])%s(?![\w$])" % re.escape(name)
    count = 0
    for k in range(a, min(b, len(lines)) + 1):
        line, (depth, in_text) = lines[k - 1], state[k - 1]
        if in_text or k in in_def:
            continue
        if depth == 0 and _JS_DECL.match(line):
            if k == a:
                count += _js_declared("\n".join(lines[a - 1:b]).split(None, 2 if line.startswith("export") else 1)[-1]).count(name)
        elif depth == 0:
            count += len(re.findall(r"^(?:%s[ \t]*(?:(?:\*\*|<<|>>>?|&&|\|\||\?\?|[-+*/%%&|^])?=(?![=>])|\+\+|--)|(?:\+\+|--)[ \t]*%s)" % (ident, ident), line))
        elif k > a or not _JS_DECL.match(lines[a - 1]) or state[a - 1][0]:
            count += sum(_js_declared(seg.split(";", 1)[0]).count(name) for seg in re.split(r"\bvar\b", line)[1:])
    return count


def _js_alone(rd, k, path):
    """Line k is one whole declaration of one plain name, closed by its `;`: one whose end a plain reading can tell."""
    lines, state, in_def, _ = rd
    line = lines[k - 1]
    m = re.match(r"(?:export[ \t]+)?(?:const|let|var)[ \t]+(%s)[ \t]*=(?![=>])" % _JS_ID, line)
    if not m or state[k - 1] != (0, False) or state[k][0] or k in in_def or path.lower().endswith(("x",)):
        return None
    depth = semis = 0
    for c in line:
        depth += (c in "{([") - (c in "})]")
        semis += c == ";" and depth == 0
    names = _js_declared(line.split(None, 2 if line.startswith("export") else 1)[-1])
    return m.group(1) if semis == 1 and line.rstrip().endswith(";") and names == [m.group(1)] else None


def _places(words):
    """[(first, last)] of every "line N" / "lines N-M" in words."""
    return [(int(a), int(b or a)) for a, b in re.findall(r"lines? (\d+)(?:-(\d+))?", words)]


def _top_values(lang, text, name, a, b, m):
    """How many times lines a-b give name a value at the top of the file, by the second reading (m: see `_sh_values`)."""
    if lang == "python":
        return sum(1 for k in _python_bindings(text)[0].get(name, []) if a <= k <= b)
    return _sh_values(_shell_reading(text), name, a, b, m) if lang == "shell" else _js_values(_js_reading(text), name, a, b)


def _own_line(lang, text, name, why, m):
    """The line a failure about a refusal names: the first line the refusal cites where the second reading does see a
    value at the top of the file (the constant's own line, not a line in a function body that a wrong reader counted
    before it); the first line cited when it sees none."""
    places = _places(why.split("at the top of the file (", 1)[-1]) or [(0, 0)]
    return next((a for a, b in places if a and _top_values(lang, text, name, a, b, m)), places[0][0])


def _refusal_problem(lang, text, name, kind, why, path, m):
    """None when the file itself shows what the refusal says about name, else what it does not show. Python is read with
    `ast`; shell and JavaScript with the readers above, which know where each line is. kind: a key of REFUSAL_KINDS. m: the
    finder under test, asked only where it ends a shell function (the one allowance, `_sh_lost_to_the_reader`)."""
    defs = _python_bindings(text)[1] if lang == "python" else set()
    sh = _shell_reading(text) if lang == "shell" else None
    js = _js_reading(text) if lang == "js" else None

    def values(a, b):
        return _top_values(lang, text, name, a, b, m)

    def held(a, b):
        """What holds lines a-b when they give name no value at the top of the file."""
        if sh:
            said = [(k, _sh_place(sh, k, m)) for k in range(a, b + 1)]
            return "; ".join("line %d %s" % kv for kv in said if kv[1]) or "no %s= starts a word there" % name
        if js:
            lines, state, in_def, _ = js
            return "; ".join("line %d %s" % (k, "is inside the function or class %s" % in_def[k] if k in in_def else "starts inside a "
                                             "template or a comment") for k in range(a, b + 1) if k in in_def or state[k - 1][1]) \
                or "nothing there declares it or gives it a value"
        return "ast sees no value given to it there"

    if kind == "end not certain":
        said = re.search(r"is given its value at (lines? [\d-]+), whose statement cannot be told", why)
        if not said:
            return "its sentence names no line"
        a, b = _places(said.group(1))[0]
        if lang == "python":
            body = _python_tree(text).body
            for idx, node in enumerate(body):
                if node.lineno == a and isinstance(node, (ast.Assign, ast.AnnAssign)):
                    if (idx and body[idx - 1].end_lineno >= a) or (idx + 1 < len(body) and body[idx + 1].lineno <= node.end_lineno):
                        return None
            return "no assignment at line %d shares a line with another statement: its end is the end ast gives" % a
        if sh:
            mine = [v[2] for v in sh["values"].get(name, []) if v[0] == a and not v[1]]
            if not mine:
                return "line %d does not start a command that gives it a value (%s)" % (a, held(a, a))
            # Amend of 2026-12-22 (b): the reader calls the end uncertain when the TEXT of the statement holds `<<` or the
            # word `case`, wherever (a string, a comment after it): `MSG="in any case"` is refused, and truly so.
            s, st = sh["text"], mine[0]
            said_so = s[s.rfind("\n", 0, st["start"]) + 1:(s.find("\n", st["end"]) + 1 or len(s) + 1) - 1] if st["end"] is not None else ""
            if "<<" in said_so or re.search(r"\bcase\b", said_so):
                return None
            return ("its statement is an assignment alone on its lines, with no `<<` and no word `case` in its text: its end "
                    "can be told") if _sh_alone(sh, st) and not st["odd"] else None
        if not values(a, a):
            return "line %d gives it no value at the top of the file (%s)" % (a, held(a, a))
        return "its statement is one declaration of one name, closed by its `;` on its own line: its end can be told" \
            if _js_alone(js, a, path) == name else None
    if kind == "not the first name":
        said = re.search(r"in the statement at (lines? [\d-]+), whose region is ([A-Za-z_$][\w$]*)", why)
        if not said:
            return "its sentence names no statement and no first name"
        (a, b), first = _places(said.group(1))[0], said.group(2)
        if first == name:
            return "it is the first name of its statement"
        names = []
        if lang == "python":
            for node in _python_tree(text).body:
                if (node.lineno, node.end_lineno) == (a, b) and isinstance(node, (ast.Assign, ast.AnnAssign)) and node.value is not None:
                    targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                    names = [x[2] for x in sorted((x.lineno, x.col_offset, x.id) for t in targets for x in ast.walk(t)
                                                  if isinstance(x, ast.Name) and isinstance(x.ctx, ast.Store))]
        elif sh:
            names = ([v[2]["names"] for v in sh["values"].get(first, []) if v[0] == a and not v[1] and not _sh_place(sh, a, m)] or [[]])[0]
        elif js[1][a - 1] == (0, False) and a not in js[2] and _JS_DECL.match(js[0][a - 1]):
            names = _js_declared("\n".join(js[0][a - 1:b]).split(None, 2 if js[0][a - 1].startswith("export") else 1)[-1])
        if names[:1] == [first] and name in names[1:]:
            return None
        return "lines %d-%d are not a statement at the top of the file that gives %s first and %s after it (it gives: %s)" % (
            a, b, first, name, ", ".join(names) or "nothing")
    places = _places(why.split("at the top of the file (", 1)[-1].split("): it is no region", 1)[0])
    for a, b in sorted(set(places)):
        if values(a, b) < places.count((a, b)):
            return "%s gives it no value at the top of the file (%s)" % ("line %d" % a if a == b else "lines %d-%d" % (a, b), held(a, b))
    if kind == "twice":
        return None if len(places) > 1 else "the file gives it a value only once"
    if lang == "python":
        defined = name in defs
    else:
        defined = name in ({f[0] for f in sh["funcs"]} if sh else js[3])
    return None if places and defined else "the file defines no function or class of that name" if places else "no value is given to it"


class _ParsedOnce:
    """`ast` as the finder under test sees it in this file, with the tree of each text kept. check_file parses the base and
    the branch three times each (the regions, the statements, the context), and the case of the kit's own files asks about
    each file up to six times: 9 of 10 parses were of a text already parsed, and they were most of the 256 s this file took
    on Windows. The same call gives the same tree (regions.py only reads it); no probe is dropped or changed."""
    def __init__(self):
        self._trees = {}

    def __getattr__(self, name):
        return getattr(ast, name)

    def parse(self, source, *args, **kwargs):
        if args or kwargs or not isinstance(source, str):
            return ast.parse(source, *args, **kwargs)
        tree = self._trees.get(source)
        if tree is None:
            if len(self._trees) >= 12:
                self._trees.clear()
            tree = self._trees[source] = ast.parse(source)
        return tree


def the_regions_of_the_kits_own_files_never_cross(r, m=None, root=None, files=None):
    """m, root, files: another finder and other files (the cases below); by default the kit's finder and every file of it."""
    own = files is None
    m = m or regions_module(r)
    if isinstance(m, type(ast)) and getattr(m, "ast", None) is ast:
        m.ast = _ParsedOnce()
    if own:
        top = r.run([r.git, "-C", r.package.as_posix(), "rev-parse", "--show-toplevel"], allowed=None)
        root = Path(top.stdout.strip()) if top.returncode == 0 and top.stdout.strip() else r.package
        listed = r.run([r.git, "-C", root.as_posix(), "-c", "core.quotePath=false", "ls-files", "-z"], allowed=None)
        files = sorted(p for p in listed.stdout.split("\0") if p)
        expect(files, "git ls-files lists the repository: %s" % listed.stderr)
    bash = resolve_binary("bash")
    seen = regions = consts_n = changes = skipped = 0
    kinds = {k: 0 for k, _ in REFUSAL_KINDS}
    by_lang = {"python": 0, "shell": 0, "js": 0}
    shell_items, js_items, jobs, sh_read, plain_n, ordinary_n, here_n = [], [], [], [], 0, 0, 0
    for rel in files:
        try:
            data = (root / rel).read_bytes()
        except OSError:
            continue
        text = data.decode("utf-8", "surrogateescape")
        if b"\0" in data or m.kind_of(rel, text) is None:
            continue
        try:
            regs, kind, _ = m.find_regions(rel, text)
        except m.Refused:
            skipped += 1
            continue
        consts, refused = m.top_statements(rel, text)
        seen += 1
        regions += len(regs) + len(consts)
        consts_n += len(consts)
        for n, why in refused.items():
            hit = [k for k, words in REFUSAL_KINDS if words in why]
            expect(len(hit) == 1, "%s#%s is refused for none of the stated kinds (or two): %s" % (rel, n, why))
            kinds[hit[0]] += 1
            if hit[0] != "crosses a region":
                wrong = _refusal_problem(kind, text, n, hit[0], why, rel, m)
                expect(wrong is None, "%s:%d: %s is refused as '%s', but %s: %s" % (
                    rel, _own_line(kind, text, n, why, m) if wrong else 0, n, hit[0], wrong, why))
        # What the second reading takes for a plain constant, the kit holds or refuses (and each refusal was checked above).
        if kind == "shell":
            mine = _shell_reading(text)
            expect(not mine["unread"], "%s: the second reading cannot read it as bash would (%s): nothing of it is checked by "
                   "position" % (rel, "; ".join(mine["unread"][:3])))
            sh_read.append((rel, mine))
            # The floor under the one allowance (`_sh_lost_to_the_reader` asks the reader where a function ends): a function
            # written the ordinary way ends, to the reader, where bash ends it. A reader that cut one short is red here.
            for index, end in enumerate(_sh_ends_by_the_reader(m, mine["text"])):
                last = _sh_ordinary(mine, index)
                ordinary_n += bool(last)
                expect(not last or end == last, "%s:%d: the function %s stands indented under its first line and ends at line %d "
                       "as bash reads it; the reader ends it at line %d: the lines between would be the top of the file to it"
                       % (rel, mine["line_of"](mine["funcs"][index][1]), mine["funcs"][index][0], last, end))
            # The floor under the other half (`_sh_text_lost_to_the_reader` asks the reader which here-documents it knows):
            # a here-document alone on its line whose word the reader's own pattern takes whole is in the reader's table,
            # all of it. A reader whose table forgot such a one (and so read its text as code, unseen) is red here.
            for a, b, first, last in mine["heredocs"]:
                at_line = mine["line_of"](a)
                if mine["lines"][at_line - 1].count("<<") == 1 and m.SH_HEREDOC.fullmatch(mine["text"][a:b]):
                    here_n += 1
                    gone = [k for k in range(first, last + 1) if k not in _sh_here_by_the_reader(m, mine["text"])]
                    expect(not gone, "%s:%d: the reader's own pattern takes the word of this here-document (%s), and its table of "
                           "here-document lines does not hold line %d of its text (lines %d-%d): it would read that text as code"
                           % (rel, at_line, mine["text"][a:b], (gone or [0])[0], first, last))
            for st in mine["stmts"]:
                if st["top"] and not st["odd"] and _sh_alone(mine, st) and not _sh_place(mine, st["line"], m):
                    for nm in st["names"]:
                        plain_n += 1
                        expect(nm in consts or nm in refused, "%s:%d: %s is given a value by a statement alone on its lines at the "
                               "top of the file, and the kit neither holds it nor refuses it" % (rel, st["line"], nm))
        elif kind == "js":
            mine = _js_reading(text)
            for k in range(1, len(mine[0]) + 1):
                nm = _js_alone(mine, k, rel)
                plain_n += bool(nm)
                expect(not nm or nm in consts or nm in refused or nm in regs, "%s:%d: %s is declared by a statement alone on its "
                       "line at the top of the file, and the kit neither holds it nor refuses it" % (rel, k, nm))
        spans = sorted([(s, e, n, "def") for n, sp in regs.items() for s, e in sp] + [(s, e, n, "const") for n, sp in consts.items() for s, e in sp])
        for i, (s, e, n, k) in enumerate(spans):
            for s2, e2, n2, k2 in spans[i + 1:]:
                if s2 > e:
                    break
                nested = s <= s2 and e2 <= e or s2 <= s and e <= e2
                if "const" in (k, k2):
                    ok = nested and (n.startswith("block:") or n2.startswith("block:"))
                else:
                    ok = nested
                expect(ok, "%s: %s (%d-%d) and %s (%d-%d) cross" % (rel, n, s, e, n2, s2, e2))
        for n in set(regs) | set(consts) | set(refused):
            if n.startswith("block:"):
                continue
            got = m.spans_for(n, regs)
            if n in refused:
                expect(got == [] and re.search(r"\blines? \d", refused[n]), "%s#%s is refused with its lines: %s" % (rel, n, refused[n]))
            else:
                expect(got and (n not in consts or (len(got) == 1 and n not in regs)), "%s#%s resolves to one region: %s" % (rel, n, got))
        raw = m.split_lines(text)
        by_lang[kind] += len(consts)
        # The span of each constant against a reading of our own: where the statement starts, where it ends, and what lies
        # next to it. `after` / `before`: the first line of another statement's code after / before, by the same reading.
        after, before = {}, {}
        if kind == "python":
            indep, body = _independent_python(text)
            for n, (s, e) in ((n, sp[0]) for n, sp in consts.items()):
                mine = indep.get(n)
                expect(mine and len(mine) == 1 and not mine[0][2] and mine[0][:2] == (s, e),
                       "%s#%s: the kit says lines %d-%d, ast and the comments above say %s" % (rel, n, s, e, mine))
                nxt = [min([b.lineno] + [d.lineno for d in getattr(b, "decorator_list", [])]) for b in body if b.lineno > mine[0][1]]
                prev = [b.end_lineno for b in body if b.end_lineno < mine[0][0]]
                after[n], before[n] = (nxt[0] if nxt else None), (prev[-1] if prev else None)  # another statement's code
            for n in indep:
                expect(n in consts or n in refused, "%s#%s is an assignment at the top of the file and the kit neither holds it nor refuses it" % (rel, n))
            for node in body:  # the names a statement gives after its first one are refused, never forgotten
                if isinstance(node, ast.Assign):
                    for n in sorted({x.id for t in node.targets for x in ast.walk(t) if isinstance(x, ast.Name) and isinstance(x.ctx, ast.Store)}):
                        expect(n in consts or n in refused, "%s:%d: %s is given a value by an assignment at the top of the file and the "
                               "kit neither holds it nor refuses it" % (rel, node.lineno, n))
        else:
            for n, sp in consts.items():
                s, e = sp[0]
                (shell_items if kind == "shell" else js_items).append((rel, n, s, e, raw))
                prefixes = ("#",) if kind == "shell" else ("//", "/*", "*", "@")
                code = lambda k: raw[k - 1].strip() and not raw[k - 1].strip().startswith(prefixes)  # noqa: E731
                nxt = [k for k in range(e + 1, len(raw) + 1) if code(k)]
                after[n] = nxt[0] if nxt else None
                stmt = next(k for k in range(s, e + 1) if code(k))
                first = _comment_start(raw, stmt, prefixes)
                expect(s == first, "%s#%s: the comments right above its statement start at line %d, the kit's span at %d" % (rel, n, first, s))
                prv = [k for k in range(s - 1, 0, -1) if code(k)]
                before[n] = prv[0] if prv else None

        def editable(k):
            line = raw[k - 1]
            return line.strip() and not line.rstrip("\r").endswith("\\") and not re.match(r"^\s*[A-Za-z_]\w*\s*$", line)

        def edit(k):
            lines = text.replace("\r\n", "\n").split("\n")
            crlf = "\r\n" in text
            lines[k - 1] += " "
            return ("\r\n" if crlf else "\n").join(lines)

        # One constant and one definition a file (check_file reads the whole file twice: a change to every name took over 20
        # minutes), the k-th of each for the k-th file.
        for pool in (sorted(consts), sorted(n for n in regs if not n.startswith("block:") and n not in refused)):
            if pool:
                n = pool[seen % len(pool)]
                got = m.spans_for(n, regs)
                if n in consts:
                    s, e = consts[n][0]
                    inner = [k for k in (e, s) if editable(k) and s <= k <= e]
                    out_after = [k for k in range(after[n], len(raw) + 1) if editable(k)][:1] if after.get(n) else []
                    out_before = [k for k in range(before[n], 0, -1) if editable(k)][:1] if before.get(n) else []
                else:
                    inner = [k for s, e in got for k in range(e, s - 1, -1) if editable(k)][:1]
                    last = max(e for _, e in got)
                    out_after = [k for k in range(last + 1, len(raw) + 1) if editable(k)][:1]
                    out_before = []
                jobs.append((rel, text, edit, n, inner[:1], out_after[:1], out_before[:1], n in consts))
    # Python was compared with ast above. Shell: the span is one complete statement and not a line more.
    checked_sh = multi_sh = 0
    by_file = {}
    for item in shell_items:
        by_file.setdefault(item[0], []).append(item)
    for rel, items in by_file.items():
        texts = []
        for _, n, s, e, raw in items:
            body = raw[s - 1:e]
            stmt = next(i for i, l in enumerate(body) if l.strip() and not l.strip().startswith("#"))
            expect(all(l.strip().startswith("#") or "uak-region:" in l for l in body[:stmt]), "%s#%s: lines before its statement are not comments" % (rel, n))
            expect(re.match(r"[ \t]*(?:(?:readonly|export|declare|typeset)(?:[ \t]+-[A-Za-z]+)*[ \t]+)?%s(?:\[[^\]]*\])?\+?=" % re.escape(n), body[stmt]),
                   "%s#%s: its span (lines %d-%d) does not start at its assignment: %s" % (rel, n, s, e, body[stmt]))
            expect(not re.search(r"(?<!\\)(?:\\\\)*\\$", body[-1]) and not re.match(r"^\s*(?:&&|\|\||\||\)|;)", raw[e] if e < len(raw) else ""),
                   "%s#%s: line %d continues past the end of its span (lines %d-%d)" % (rel, n, e + 1, s, e))
            texts.append("\n".join(body[stmt:]))
        if not _bash_parses(bash, "\n".join(texts) + "\n"):  # all of a file's statements at once; one by one only to name the culprit
            for (_, n, s, e, _), t in zip(items, texts):
                expect(_bash_parses(bash, t + "\n"), "%s#%s: `bash -n` does not take lines %d-%d as a complete statement" % (rel, n, s, e))
        for (_, n, s, e, _), t in zip(items, texts):
            checked_sh += 1
            ls = t.split("\n")
            if len(ls) > 1:
                multi_sh += 1
                # a proper prefix of the statement that ends on a line (not on a `\` continuation) and parses would be a
                # whole statement of its own: the span would hold more than one
                for k in range(1, len(ls)):
                    if re.search(r"(?<!\\)(?:\\\\)*\\$", ls[k - 1]):
                        continue
                    part = "\n".join(ls[:k]) + "\n"  # bash -n takes a cut array (`X=(a`) as whole: our reader must close it too
                    expect(_shell_reading(part)["unread"] or not _bash_parses(bash, part),
                           "%s#%s: lines %d-%d: its first %d lines are already a complete statement, the span holds more" % (rel, n, s, e, k))
    fn_n = _functions_as_bash_reads_them(bash, sh_read)
    # JavaScript: one statement, a declaration that starts and ends on the span's own lines, naming the name.
    js_note = "no JavaScript constant"
    if js_items:
        node = shutil.which("node")
        parsed = None
        if node:
            payload = json.dumps([{"text": "\n".join(raw[s - 1:e])} for _, _, s, e, raw in js_items])
            done = subprocess.run([node, "--expose-internals", "-e", JS_PARSE], input=payload.encode("utf-8", "surrogateescape"),
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=300)
            if done.returncode == 0:
                parsed = json.loads(done.stdout.decode("utf-8"))
            else:
                js_note = "JavaScript parts skipped: node has no acorn to load (%s)" % done.stderr.decode("utf-8", "replace").strip().splitlines()[-1][:120]
        else:
            js_note = "JavaScript parts skipped: node is not on PATH"
        if parsed is not None:
            for (rel, n, s, e, raw), got in zip(js_items, parsed):
                width = e - s + 1
                where = "%s#%s (lines %d-%d)" % (rel, n, s, e)
                expect(got["ok"], "%s: the parser does not take the span as a program: %s" % (where, got.get("why")))
                expect(got["count"] == 1 and got["kind"] == "VariableDeclaration", "%s: the span holds %d statements, not one declaration" % (where, got["count"]))
                expect(got["last"] == width, "%s: the declaration ends at line %d of the span's %d" % (where, got["last"], width))
                expect(all(raw[k - 1].strip().startswith(("//", "/*", "*", "@")) or not raw[k - 1].strip() or "uak-region:" in raw[k - 1]
                           for k in range(s, s + got["first"] - 1)), "%s: lines before the declaration are not comments" % where)
                expect(n in got["names"] or not got["names"], "%s: the declaration names %s" % (where, got["names"]))
            js_note = "%d JavaScript spans parsed alone" % len(js_items)
    # The probe: a change inside a constant (or definition) is accepted, a change on the line of the next (or the previous)
    # statement, found by the reading of our own, is refused.
    for rel, text, edit, n, inner, out_after, out_before, is_const in jobs:
        for k in inner:
            errs = m.check_file(rel, text, edit(k), [n], [], "HACK-001")
            expect(errs == [], "%s: a change at line %d inside %s is refused: %s" % (rel, k, n, errs))
            changes += 1
        for k in out_after + out_before:
            errs = m.check_file(rel, text, edit(k), [n], [], "HACK-001")
            expect(errs, "%s: a change at line %d, outside %s, is accepted" % (rel, k, n))
            changes += 1
    # The kit itself: enough files are read, and Python and shell still have constants (every Python assignment is held or
    # refused above, and each refusal is checked). Not JavaScript: a --package copy of the kit alone holds none.
    expect(not own or seen > 50 and by_lang["python"] and by_lang["shell"], "the kit's constants are gone: %d files, %s" % (seen, by_lang))
    expect(not kinds["crosses a region"], "%d names are refused as 'crosses a region': two regions share a line" % kinds["crosses a region"])
    return ("%d files, %d regions, %d constants (%s) each span checked against ast / bash -n (%d shell, %d of them of many lines) / acorn "
            "(%s); %d names refused: %s, each checked by position (%d shell functions placed as bash reads them; %d shell functions indented under their first "
            "line, each ended by the reader where bash ends it; %d here-documents of a word the reader knows, each in its table; %d plain statements of "
            "shell and JavaScript held or refused); %d changes (one constant and one definition a file, in, and next to by the other "
            "reading); %d files unread (%s)" % (seen, regions, consts_n, ", ".join("%s %d" % kv for kv in sorted(by_lang.items())), checked_sh,
                                                multi_sh, js_note, sum(kinds.values()), ", ".join("%s %d" % (k, v) for k, v in kinds.items()),
                                                fn_n, ordinary_n, here_n, plain_n, changes, skipped, root.name))


GROWN = {  # what a kit file gains with ordinary work, 100 times: a function, a constant (the function has a local of its
    # name), a name given twice, two names in one statement; then names that are also functions, and statements whose end a
    # plain reading cannot tell
    "a.py": ("def uak_f%(i)d():\n    UAKC%(i)d = 0\n    return UAKC%(i)d\n\n\nUAKC%(i)d = %(i)d\nUAKT%(i)d = 1\nUAKT%(i)d = 2\n"
             "UAKA%(i)d, UAKB%(i)d = 1, 2\n", "def uak_g%(i)d():\n    pass\n\n\nuak_g%(i)d = 1\n", "UAKS%(i)d = 1; UAKR%(i)d = 2\n", 2),
    "a.sh": ("uak_f%(i)d() {\n  local UAKC%(i)d=0\n  UAKC%(i)d=1\n  cat <<EOF\nUAKC%(i)d=2\nEOF\n}\nUAKC%(i)d=%(i)d\nUAKT%(i)d=1\n"
             "UAKT%(i)d=2\nUAKA%(i)d=1 UAKB%(i)d=2\n", "uak_g%(i)d() {\n  :\n}\nuak_g%(i)d=1\n",
             "UAKH%(i)d=$(cat <<'EOF'\nsome text, UAKC%(i)d=3\nEOF\n)\n"
             # ordinary work that regions.py refuses as "end not certain" (the text of the statement holds `<<` or the word
             # `case`: amend of 2026-12-22, b), and truly so
             "UAKM%(i)d=\"in any case\"\nUAKU%(i)d='use <<END'\nUAKN%(i)d=\"a << 2\"\n", 4),
    "a.js": ("function uakF%(i)d() {\n  var uakC%(i)d = 0;\n  return `\nvar uakC%(i)d = 1;\n` + uakC%(i)d;\n}\nconst uakC%(i)d = %(i)d;\n"
             "let uakT%(i)d = 1;\nuakT%(i)d = 2;\nconst uakA%(i)d = 1, uakB%(i)d = 2;\n", "function uakG%(i)d() {}\nvar uakG%(i)d = 1;\n",
             "const uakU%(i)d = 1; var uakW%(i)d = 2;\n", 1)}


def _copies(r, name, more=False):
    """A directory with a copy of one kit file a language; more: each with what GROWN adds (100 of the ordinary, 3 of the
    rare)."""
    root = Path(tempfile.mkdtemp(prefix=name + "-", dir=r.scratch.as_posix()))
    added = {"a.py": ".uak/bin/lib/design_prior.py", "a.sh": ".uak/bin/lib/config.sh", "a.js": ".uak/bin/lib/workspace.js"}
    for rel, source in added.items():
        data = (r.package / source).read_bytes().replace(b"\r\n", b"\n")  # a Windows checkout: one line ending in the copy
        if more:
            often, fn, unsure, _ = GROWN[rel]
            data += b"\n" + "".join([often % {"i": i} for i in range(100)] + [(fn + unsure) % {"i": i} for i in range(3)]).encode("ascii")
        write(root, rel, data)
    return root, sorted(added)


def _red(check):
    """The sentence check fails with, or "" when it passes."""
    try:
        check()
    except Failure as exc:
        return str(exc)
    return ""


def growing_kit_files_need_no_new_bound(r):
    counts = []
    for more in (False, True):
        root, files = _copies(r, "grow", more)
        out = the_regions_of_the_kits_own_files_never_cross(r, root=root, files=files)
        counts.append([int(x) for x in re.search(r"(\d+) constants .*refused: twice (\d+), also a function (\d+), not the first name "
                                                 r"(\d+), end not certain (\d+),", out).groups()])
    grown = [b - a for a, b in zip(*counts)]
    # 100 constants and 100 first names a file; 100 twice; 3 also functions; 100 not first; the unsure ones (2 a line in Python)
    want = [600, 300, 9, 300, 3 * sum(g[3] for g in GROWN.values())]
    expect(grown == want, "what 3 grown files add (constants, twice, also a function, not the first name, end not certain) is "
           "%s, each held or refused and checked: %s, want %s" % (grown, counts, want))
    return "300 functions with 600 constants beside them; refused names grew by %d, %d, %d and %d, still green" % tuple(grown[1:])


def a_wrong_span_everywhere_is_still_red(r):
    source = (r.package / ".uak/bin/lib/regions.py").read_text(encoding="utf-8")
    old = 'give(first, "const", a, b, start)'
    expect(source.count(old) == 1, "the line this case changes is in regions.py once: %d" % source.count(old))
    copy = r.scratch / "regions_one_line_too_long.py"
    copy.write_bytes(source.replace(old, 'give(first, "const", a, b + 1, start)').encode("utf-8"))
    spec = importlib.util.spec_from_file_location("uak_regions_wrong", copy)
    wrong = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(wrong)
    root, files = _copies(r, "wrong")
    said = _red(lambda: the_regions_of_the_kits_own_files_never_cross(r, m=wrong, root=root, files=files))
    expect("the kit says lines" in said or "refused as 'crosses a region'" in said or ") cross" in said, "every Python span one line too long: %r" % said)
    return "red: %s" % said[:120]


LIE_SH = ("ONE=1\nTWO=2\nf() {\n  TWO=3\n  local ONE=4\n  h=1\n}\ncat <<EOF\nTWO=5\nEOF\nMSG=\"a\nTWO=6\"\nh() { :; }\nARR=(a\n  b)\n"
          "if c; then\n  TWO=7\nfi\n"
          # a string of each kind of quote, each over two lines and each a word of a command (the lines of a value, like
          # MSG above, are its statement's own to regions.py; these it must read as text by the quote alone, as it must
          # `trap '…'` in guard): ', $'…', a backquote and "
          "trap 'a\nTWO=8' EXIT\nprintf '%s' $'a\nTWO=9'\n: `echo a\nTWO=10`\necho \"a\nTWO=11\"\n")
# The three ordinary statements of the second review: regions.py refuses each (its text holds `<<` or the word `case`).
ORDINARY_SH = ("MSG=\"in any case\"\nU='use <<EOF'\nN=\"a << 2\"\nPLAIN=1  # as plain as any\n"
               # `case` inside a longer word is not the word case: both are plain constants (a reader that looked for the
               # letters would refuse them, and that refusal is red: "its end can be told")
               "lowercase=1\nX=\"showcase\"\n")
LIE_JS = ("const ONE = 1;\nconst TWO = 2;\nfunction f() {\n  var TWO = 3;\n  var h = 1;\n}\nconst T = `\nvar TWO = 4;\n`;\nfunction h() {}\n"
          "/* var TWO = 5; */ if (ONE) { let TWO = 6; }\n")
LIE_PY = "ONE = 1\nTWO = 2\n\n\ndef f():\n    TWO = 3\n    h = 1\n\n\ndef h():\n    pass\n"
TWICE, ALSO = "%s is given a value more than once at the top of the file (%s): it is no region", \
    "%s is a function or a class (line %d) and is also given a value at the top of the file (line %d): it is no region"
UNSURE = "%s is given its value at line %d, whose statement cannot be told for certain (a guess): it is no region"
LIES = {  # file: [(name, kind, the false sentence, the line the failure names (the constant's own), words of the failure)]
    "a.sh": (LIE_SH, [
        ("TWO", "twice", TWICE % ("TWO", "line 2, line 4"), 2, "line 4 is inside the body of the function f"),
        ("ONE", "twice", TWICE % ("ONE", "line 1, line 5"), 1, "line 5 is inside the body of the function f"),
        ("TWO", "twice", TWICE % ("TWO", "line 2, line 9"), 2, "line 9 is the text of a here-document"),
        ("TWO", "twice", TWICE % ("TWO", "line 2, line 12"), 2, "line 12 starts inside a string or a $( )"),
        ("TWO", "twice", TWICE % ("TWO", "line 2, line 20"), 2, "line 20 starts inside a string or a $( )"),
        ("TWO", "twice", TWICE % ("TWO", "line 2, line 22"), 2, "line 22 starts inside a string or a $( )"),
        ("TWO", "twice", TWICE % ("TWO", "line 2, line 24"), 2, "line 24 starts inside a string or a $( )"),
        ("TWO", "twice", TWICE % ("TWO", "line 2, line 26"), 2, "line 26 starts inside a string or a $( )"),
        ("TWO", "twice", TWICE % ("TWO", "line 4, line 2"), 2, "line 4 is inside the body of the function f"),
        ("TWO", "twice", TWICE % ("TWO", "line 1, line 2"), 2, "line 1 gives it no value"),
        ("TWO", "twice", TWICE % ("TWO", "line 2"), 2, "only once"),
        ("TWO", "not the first name", "TWO is given its value in the statement at line 1, whose region is ONE: write x#ONE", 1, "it gives: ONE"),
        ("h", "also a function", ALSO % ("h", 13, 6), 6, "line 6 is inside the body of the function f"),
        ("TWO", "also a function", ALSO % ("TWO", 3, 2), 2, "defines no function or class of that name"),
        ("ONE", "end not certain", UNSURE % ("ONE", 1), 1, "its end can be told"),
        ("ARR", "end not certain", UNSURE % ("ARR", 14), 14, "its end can be told")]),
    # a statement whose text (its comment too) holds neither `<<` nor the word case: a false "end not certain" is red
    "o.sh": (ORDINARY_SH, [("PLAIN", "end not certain", UNSURE % ("PLAIN", 4), 4, "its end can be told")]),
    "a.js": (LIE_JS, [
        ("TWO", "twice", TWICE % ("TWO", "line 2, line 4"), 2, "line 4 is inside the function or class f"),
        ("TWO", "twice", TWICE % ("TWO", "line 2, line 8"), 2, "line 8 starts inside a template or a comment"),
        ("TWO", "twice", TWICE % ("TWO", "line 2, line 11"), 2, "line 11 gives it no value"),
        ("TWO", "twice", TWICE % ("TWO", "line 1, line 2"), 2, "line 1 gives it no value"),
        ("TWO", "not the first name", "TWO is given its value in the statement at line 1, whose region is ONE: write x#ONE", 1, "it gives: ONE"),
        ("h", "also a function", ALSO % ("h", 10, 5), 5, "line 5 is inside the function or class f"),
        ("TWO", "also a function", ALSO % ("TWO", 3, 2), 2, "defines no function or class of that name"),
        ("ONE", "end not certain", UNSURE % ("ONE", 1), 1, "its end can be told")]),
    "a.py": (LIE_PY, [
        ("TWO", "twice", TWICE % ("TWO", "line 2, line 6"), 2, "line 6 gives it no value"),
        ("TWO", "not the first name", "TWO is given its value in the statement at line 1, whose region is ONE: write x#ONE", 1, "it gives: ONE"),
        ("h", "also a function", ALSO % ("h", 10, 7), 7, "line 7 gives it no value"),
        ("TWO", "also a function", ALSO % ("TWO", 5, 2), 2, "defines no function or class of that name"),
        ("ONE", "end not certain", UNSURE % ("ONE", 1), 1, "shares a line with another statement")])}


def each_refusal_is_checked_by_the_other_reading(r):
    """A finder that refuses a name for what the file does not show fails with the file and the line: a value in a function
    body, in a here-document or in a string is not one at the top of the file; a statement alone on its lines has an end."""
    real = regions_module(r)
    root = Path(tempfile.mkdtemp(prefix="lies-", dir=r.scratch.as_posix()))
    # First what is true: the fixtures of the cases above hold every kind of refusal, a shell array cut over two lines and
    # constants beside functions; the real finder is green on them, and so are the files the lies are told about.
    true = {"k.py": K_PY, "k.js": K_JS, "k.sh": K_SH, "t.py": T_PY, "t.js": T_JS, "t.sh": T_SH, "d.py": D_PY, "d.js": D_JS, "d.sh": D_SH}
    true.update({rel: text for rel, (text, _) in LIES.items()})
    for rel, text in true.items():
        write(root, rel, text)
    out = the_regions_of_the_kits_own_files_never_cross(r, root=root, files=sorted(true))
    seen = [int(x) for x in re.search(r"refused: twice (\d+), also a function (\d+), not the first name (\d+), end not certain (\d+),", out).groups()]
    expect(all(seen), "the fixtures hold every kind of refusal, each one true: %s" % out)
    consts, refused = real.top_statements("a.sh", LIE_SH)
    expect(consts.get("ARR") == [(14, 15)] and "ONE" in consts and "MSG" in consts,
           "an array over two lines is one region (`bash -n` alone takes its first line as whole): %s" % consts)
    plain, unsure = real.top_statements("o.sh", ORDINARY_SH)
    expect(sorted(plain) == ["PLAIN", "X", "lowercase"] and sorted(unsure) == ["MSG", "N", "U"] and all("cannot be told for certain" in w for w in unsure.values()),
           "regions.py calls the end of a statement uncertain when its text holds `<<` or the word case, and of no other, "
           "not of `lowercase=1` or `X=\"showcase\"` (the run above was green on these: an ordinary constant is no red): "
           "%s, %s" % (sorted(plain), unsure))
    expect("(line 2, line 17)" in refused.get("TWO", ""), "shell: TWO has two values at the top (the second in an `if`), and none of "
           "those in a function, a here-document or a string of any kind of quote is one: %s" % refused.get("TWO"))
    for rel, text in (("a.js", LIE_JS), ("a.py", LIE_PY)):
        consts = real.top_statements(rel, text)[0]
        expect("ONE" in consts and "TWO" in consts, "%s: a name given a value once at the top is a region, whatever a function, a "
               "template, a comment or a block holds: %s" % (rel, sorted(consts)))
    told = 0
    for rel, (text, lies) in LIES.items():
        for name, kind, why, line, words in lies:
            class Liar:
                def __getattr__(self, attr):
                    return getattr(real, attr)

                def top_statements(self, path, source):
                    consts, refused = real.top_statements(path, source)
                    consts.pop(name, None)
                    return consts, dict(refused, **{name: why})
            said = _red(lambda: the_regions_of_the_kits_own_files_never_cross(r, m=Liar(), root=root, files=[rel]))
            expect("%s:%d: %s is refused as '%s', but " % (rel, line, name, kind) in said and words in said,
                   "%s, %s said of %s (%s): want line %d and %r, got %r" % (rel, kind, name, why, line, words, said))
            told += 1
    return "%d true refusals of every kind green; %d false ones red, each with its file and line" % (sum(seen), told)


ENDS = {  # file: (text, the line of the X= that bash reads in the body of f, whether regions.py keeps that line in f, the
    # lines of f as regions.py gives them today, written here as numbers: a reader whose ends move is red on them)
    "first-line-back.sh": ("X=2\nf() {\nX=1\n}\n", 3, False, (2, 2)),  # the reviewer's: the FIRST line of the body at column 0
    "indented.sh": ("X=2\nf() {\n  X=1\n}\n", 3, True, (2, 4)),
    "later-line-back.sh": ("X=2\nf() {\n  :\necho\n  X=1\n}\n", 5, False, (2, 3)),  # indented, but after a line back at column 0
    "brace-below.sh": ("X=2\nf()\n{\nX=1\n}\n", 4, False, (2, 3)),
    "here-document.sh": ("X=2\nf() {\n  cat <<EOF\ntext\nEOF\n  X=1\n}\n", 6, True, (2, 7)),  # its text at column 0 ends nothing
    "indented-function.sh": ("X=2\n  f() {\n  X=1\n  }\n", 3, False, (2, 2))}  # "back" is the indentation of f's first line, not column 0
# The third review: a here-document whose word regions.py does not recognise (it knows `[A-Za-z_]\w*`, in quotes or not;
# bash takes any word). Its text at column 0 then ends the function TO THE READER, and the rest of an ordinary, valid body
# is the top of the file to it: `rc` below is "twice". The second reading must not be red on such a file (ordinary work).
_USAGE_BODY = "usage: tool [--force]\n%s\n  rc=0\n  if [ -n \"${1:-}\" ]; then\n    rc=2\n  fi\n  return \"$rc\"\n}\n"
HERE_WORDS = {  # file: (text, the lines of usage as regions.py gives them today, the name it refuses, the lines it counts)
    "backslash-word.sh": ("usage() {\n  cat <<\\EOF\n" + _USAGE_BODY % "EOF", (1, 2), "rc", "line 5, line 7"),
    "word-with-a-dash.sh": ("usage() {\n  cat <<'END-USAGE'\n" + _USAGE_BODY % "END-USAGE", (1, 2), "rc", "line 5, line 7"),
    "word-that-starts-with-a-digit.sh": ("usage() {\n  cat <<1EOF\n" + _USAGE_BODY % "1EOF", (1, 2), "rc", "line 5, line 7"),
    # two on one line: regions.py knows the first one only, and ends the function at the first line of the second's text
    "two-on-one-line.sh": ("usage() {\n  cat <<A <<B\nfirst\nA\n" + _USAGE_BODY % "B", (1, 4), "rc", "line 7, line 9"),
    # the kin: a `NAME=` at column 0 in the text of such a here-document. regions.py ends usage at line 3 and reads line 4,
    # text to bash, as a second value of NAME at the top of the file: NAME is refused as "twice". It is a line of the body
    # after the reader's end, so it is inside the limit the amend states and the second reading takes it for the top too.
    "a-name-in-the-text.sh": ("NAME=2\nusage() {\n  cat <<\\EOF\nNAME=1\nEOF\n  rc=0\n}\n", (2, 3), "NAME", "line 1, line 4")}


def a_shell_function_ends_where_the_reader_ends_it(r):
    """The limit the amend of 2026-12-22 states (a), pinned on six files as regions.py answers them today: the second
    reading takes for the top of the file exactly the lines of a function body that regions.py reads as the top
    (`_sh_lost_to_the_reader`, which asks regions.py where it ends the function), and no other line of a body. The end
    regions.py gives each function is written in ENDS and HERE_WORDS as a number."""
    real = regions_module(r)
    root = Path(tempfile.mkdtemp(prefix="ends-", dir=r.scratch.as_posix()))
    for rel, (text, line, kept, span) in ENDS.items():
        write(root, rel, text)
        got = real.find_regions(rel, text)[0].get("f")
        expect(got == [span], "%s: regions.py gives f lines %d-%d today (its end is pinned here by number): %s" % (rel, span[0], span[1], got))
        consts, refused = real.top_statements(rel, text)
        if kept:
            expect(consts.get("X") == [(1, 1)] and "X" not in refused, "%s: regions.py keeps line %d in f, so X has one value at "
                   "the top and is a region: %s %s" % (rel, line, consts, refused))
        else:
            expect("X" not in consts and "(line 1, line %d)" % line in refused.get("X", ""), "%s: regions.py ends f before line "
                   "%d and counts its X= as a second value at the top: %s %s" % (rel, line, consts, refused))
        rd = _shell_reading(text)
        expect([f[0] for f in rd["funcs"]] == ["f"] and rd["values"]["X"][-1][:2] == (line, "inside the body of the function f"),
               "%s: as bash reads it, line %d is in the body of f: %s" % (rel, line, [v[:2] for v in rd["values"]["X"]]))
        expect(_sh_ends_by_the_reader(real, rd["text"]) == (span[1],), "%s: asked for the end of f, regions.py says line %d, "
               "as it does in its regions: %s" % (rel, span[1], _sh_ends_by_the_reader(real, rd["text"])))
        place = _sh_place(rd, line, real)
        expect(place == ("is inside the body of the function f" if kept else ""), "%s: line %d is %s to the second reading, "
               "and regions.py %s" % (rel, line, place or "the top of the file", "keeps it in f" if kept else "reads it as the top"))
    the_regions_of_the_kits_own_files_never_cross(r, root=root, files=sorted(ENDS))  # green on what the reader really says
    # Here-documents whose word regions.py does not recognise: where it ends the function, by number; what it refuses; and
    # the whole check green on each file, as it must be on ordinary work.
    for rel, (text, span, name, counted) in HERE_WORDS.items():
        write(root, rel, text)
        got = real.find_regions(rel, text)[0].get("usage")
        expect(got == [span], "%s: regions.py gives usage lines %d-%d today (its end is pinned here by number): %s" % (rel, span[0], span[1], got))
        refused = real.top_statements(rel, text)[1]
        expect(sorted(refused) == [name] and "more than once at the top of the file (%s)" % counted in refused[name],
               "%s: regions.py reads the rest of the body as the top of the file and refuses %s as twice (%s): %s" % (rel, name, counted, refused))
        rd = _shell_reading(text)
        last = text.count("\n")
        expect(not rd["unread"] and [(f[0], rd["line_of"](f[2] - 1)) for f in rd["funcs"]] == [("usage", last)],
               "%s: as bash reads it, usage ends at line %d, the last: %s %s" % (rel, last, rd["funcs"], rd["unread"]))
        expect(_sh_ends_by_the_reader(real, rd["text"]) == (span[1],), "%s: asked for the end of usage, regions.py says line "
               "%d, as it does in its regions: %s" % (rel, span[1], _sh_ends_by_the_reader(real, rd["text"])))
        places = [_sh_place(rd, k, real) for k in range(1, last + 1)]
        expect(all(places[k - 1] == "" for k in range(span[1] + 1, last + 1)) and not any(places[:span[0]])
               and all(p in ("is inside the body of the function usage", "is the text of a here-document") for p in places[span[0]:span[1]]),
               "%s: to the second reading the body up to line %d is inside usage (or the text of a here-document there) and "
               "every line after it the top of the file, as regions.py reads it: %s" % (rel, span[1], places))
        said = _red(lambda: the_regions_of_the_kits_own_files_never_cross(r, root=root, files=[rel]))
        expect(not said, "%s: an ordinary, valid function must be green against the real regions.py: %s" % (rel, said))
    # Outside the allowance point 2 of the amend of 2026-12-21 holds: a reader that counts a line it keeps in f is red.
    told = 0
    for rel, (text, line, kept, _) in ENDS.items():
        if not kept:
            continue

        class Liar:
            def __getattr__(self, attr):
                return getattr(real, attr)

            def top_statements(self, path, source):
                consts, refused = real.top_statements(path, source)
                consts.pop("X", None)
                return consts, dict(refused, X=TWICE % ("X", "line %d, line 1" % line))
        said = _red(lambda: the_regions_of_the_kits_own_files_never_cross(r, m=Liar(), root=root, files=[rel]))
        want = "%s:1: X is refused as 'twice', but line %d gives it no value at the top of the file (line %d is inside the body of the " \
               "function f)" % (rel, line, line)
        expect(want in said, "%s: a reader that counts line %d must be red with %r: %r" % (rel, line, want, said))
        told += 1
    return ("6 files: the second reading puts the end of f where regions.py puts it, each end pinned by number; %d here-documents "
            "whose word regions.py does not recognise green; %d wrong readers red" % (len(HERE_WORDS), told))


# The fourth review: the words of here-documents as bash takes them. Each row stands twice, at the top of a file and in a
# function, with a line `NAME=1` in the text and a real `NAME=2` on line 1:
#   top: NAME=2 / cat WORD / [before] / NAME=1 / END / rc=0            in a function: NAME=2 / usage() { / cat WORD / [before]
#                                                                       / NAME=1 / END / rc=0 / }
# row: (the redirection, lines of text before NAME=1, the line that ends it, the line of NAME=1 at the top and in the
# function, the last line of usage as regions.py gives it today, whether regions.py knows the word). All written as
# numbers: the day regions.py reads these words as bash does, the rows of a word it "does not know" fail and tell their
# author to remove `_sh_text_lost_to_the_reader` (and `_sh_lost_to_the_reader`).
HERE_TEXTS = {
    "a-blank-in-double-quotes": ('<<"END OF"', "", "END OF", 3, 4, 3, False),
    "a-blank-in-single-quotes": ("<<'END USAGE'", "", "END USAGE", 3, 4, 3, False),
    "blanks-and-a-redirection-after": ("<<'E O F' >&2", "", "E O F", 3, 4, 3, False),
    "a-backslash": ("<<\\EOF", "", "EOF", 3, 4, 3, False),
    "a-dash-in-quotes": ("<<'END-USAGE'", "", "END-USAGE", 3, 4, 3, False),
    "a-digit-first": ("<<1EOF", "", "1EOF", 3, 4, 3, False),
    "a-dot": ("<<EOF.txt", "", "EOF.txt", 3, 4, 3, False),
    "a-bang": ("<<!", "", "!", 3, 4, 3, False),
    "the-second-on-a-line": ("<<A <<B", "first\nA\n", "B", 5, 6, 5, False),  # regions.py knows A, the first, and not B
    # the words regions.py knows: the text is text to it too, NAME is a region, and a reader that counted line 3 is red
    "a-plain-name": ("<<EOF", "", "EOF", 3, 4, 7, True),
    "a-name-in-single-quotes": ("<<'EOF'", "", "EOF", 3, 4, 7, True),
    "a-name-in-double-quotes": ('<<"EOF"', "", "EOF", 3, 4, 7, True),
    "a-name-after-a-dash": ("<<-EOF", "", "\tEOF", 3, 4, 7, True)}


def a_here_document_is_read_as_bash_reads_it(r):
    """The second reading takes the word of a here-document as bash does (pieces in quotes whole, blanks and all; the end
    is the word with its quotes and backslashes removed), at the top of a file and in a function. Where regions.py does not
    know the word it reads the text as code and refuses NAME as "twice": the second half of the limit the amend of
    2026-12-22 states, accepted in `_sh_text_lost_to_the_reader`, so each such file is green. Where it knows the word,
    nothing is conceded: a reader that counted the text is red."""
    real = regions_module(r)
    bash = resolve_binary("bash")
    root = Path(tempfile.mkdtemp(prefix="here-", dir=r.scratch.as_posix()))
    files, bad, told = {}, [], 0
    for key, (word, before, end, k_top, k_fn, fn_end, known) in HERE_TEXTS.items():
        files[key + ".top.sh"] = ("NAME=2\ncat %s\n%sNAME=1\n%s\nrc=0\n" % (word, before, end), k_top, None, known, k_top - before.count("\n"))
        files[key + ".fn.sh"] = ("NAME=2\nusage() {\n  cat %s\n%sNAME=1\n%s\n  rc=0\n}\n" % (word, before, end), k_fn, fn_end, known, k_fn - before.count("\n"))
    for rel, (text, k, fn_end, known, first) in files.items():
        write(root, rel, text)
        last = text.count("\n")
        expect(_bash_parses(bash, text), "%s: bash takes the file" % rel)
        # what regions.py says today, by number
        regs = real.find_regions(rel, text)[0]
        consts, refused = real.top_statements(rel, text)
        expect(fn_end is None or regs.get("usage") == [(2, fn_end)], "%s: regions.py gives usage lines 2-%s today (pinned here by "
               "number): %s" % (rel, fn_end, regs))
        if known:
            expect(consts.get("NAME") == [(1, 1)] and not refused, "%s: regions.py knows this word: line %d is text to it and NAME, "
                   "given a value once, is a region: %s %s" % (rel, k, consts, refused))
        else:
            expect(sorted(refused) == ["NAME"] and "more than once at the top of the file (line 1, line %d)" % k in refused["NAME"],
                   "%s: regions.py does not know this word today: it reads line %d, text to bash, as a value at the top of the file "
                   "and refuses NAME as twice (pinned here by number; a reader that now reads the word as bash does: remove the "
                   "allowance, `_sh_text_lost_to_the_reader` and `_sh_lost_to_the_reader`): %s %s" % (rel, k, consts, refused))
        # the second reading: bash's
        rd = _shell_reading(text)
        if rd["unread"] or rd["here"] != set(range(first, k + 2)) or [v[0] for v in rd["values"].get("NAME", [])] != [1]:
            bad.append("%s: as bash reads it lines %d-%d are the text of a here-document and its end, and NAME is given a value on "
                       "line 1 alone; the second reading says: text %s, NAME at %s, unread %s" % (
                           rel, first, k + 1, sorted(rd["here"]), [v[:2] for v in rd["values"].get("NAME", [])], rd["unread"]))
            continue
        if fn_end is not None and [(f[0], rd["line_of"](f[2] - 1)) for f in rd["funcs"]] != [("usage", last)]:
            bad.append("%s: as bash reads it usage ends at line %d, the last: %s" % (rel, last, rd["funcs"]))
            continue
        place = _sh_place(rd, k, real)
        if place != ("is the text of a here-document" if known else ""):
            bad.append("%s: line %d %s to the second reading; regions.py %s" % (
                rel, k, place or "is the top of the file", "knows the word: it is text" if known else "does not know the word and "
                "reads it as the top of the file (the conceded limit)"))
    if _red(lambda: the_regions_of_the_kits_own_files_never_cross(r, root=root, files=sorted(files))):
        for rel in sorted(files):  # one by one only to name each file that is red
            said = _red(lambda: the_regions_of_the_kits_own_files_never_cross(r, root=root, files=[rel]))
            if said:
                bad.append("a valid file must be green against the real regions.py: %s" % said[:400])
    expect(not bad, "%d of %d files: %s" % (len(bad), len(files), " | ".join(bad)))
    # Not conceded: the text of a here-document whose word regions.py knows. A reader that counts it is red.
    for rel, (text, k, fn_end, known, _) in files.items():
        if not known:
            continue

        class Liar:
            def __getattr__(self, attr):
                return getattr(real, attr)

            def top_statements(self, path, source):
                consts, refused = real.top_statements(path, source)
                consts.pop("NAME", None)
                return consts, dict(refused, NAME=TWICE % ("NAME", "line 1, line %d" % k))
        said = _red(lambda: the_regions_of_the_kits_own_files_never_cross(r, m=Liar(), root=root, files=[rel]))
        want = "%s:1: NAME is refused as 'twice', but line %d gives it no value at the top of the file (line %d is the text of a " \
               "here-document)" % (rel, k, k)
        expect(want in said, "%s: a reader that counts line %d, the text of a here-document whose word it knows, must be red with "
               "%r: %r" % (rel, k, want, said))
        told += 1
    return ("%d files (each word at the top of a file and in a function): %d words regions.py does not know, its refusal pinned by "
            "number and accepted; %d it knows, where %d readers that count the text are red"
            % (len(files), sum(1 for v in HERE_TEXTS.values() if not v[6]), sum(1 for v in HERE_TEXTS.values() if v[6]), told))


TESTS = [regions_are_found_in_python_shell_and_js, a_marked_block_is_a_region, disjoint_regions_can_be_claimed_together,
         whole_file_overlaps_every_region, a_missing_region_is_refused_at_plan, change_outside_the_region_is_refused,
         new_code_needs_a_declared_new_region, refusal_names_the_holder_and_the_region, two_region_tasks_merge_without_a_human,
         bare_paths_behave_as_before, rows_are_found_in_a_markdown_table, a_row_key_is_a_whole_word,
         a_missing_row_is_refused_at_plan, disjoint_rows_can_be_claimed_together, a_change_to_another_row_is_refused,
         a_new_row_needs_a_declared_key, a_comment_between_rows_is_not_needed, plans_without_rows_behave_as_before]
NEEDS = {"rows_are_found_in_a_markdown_table": (), "a_row_key_is_a_whole_word": (), "a_missing_row_is_refused_at_plan": ("rows",),
         "disjoint_rows_can_be_claimed_together": ("rows",), "a_change_to_another_row_is_refused": ("rows",),
         "a_new_row_needs_a_declared_key": ("rows",), "a_comment_between_rows_is_not_needed": (),
         "plans_without_rows_behave_as_before": ("board",),"regions_are_found_in_python_shell_and_js": (), "a_marked_block_is_a_region": (),
         "disjoint_regions_can_be_claimed_together": ("board",), "whole_file_overlaps_every_region": ("board",),
         "a_missing_region_is_refused_at_plan": ("board",), "change_outside_the_region_is_refused": ("done",),
         "new_code_needs_a_declared_new_region": ("done", "board"), "refusal_names_the_holder_and_the_region": ("board",),
         "two_region_tasks_merge_without_a_human": ("merge",), "bare_paths_behave_as_before": ("board",)}
TESTS += [a_constant_is_a_region, a_table_of_many_lines_is_one_region, a_name_given_twice_is_refused, a_loose_line_is_still_nobodys,
          two_tasks_hold_two_constants_of_one_file, the_regions_of_the_kits_own_files_never_cross]
NEEDS.update({"a_constant_is_a_region": (), "a_table_of_many_lines_is_one_region": (), "a_name_given_twice_is_refused": (),
              "a_loose_line_is_still_nobodys": (), "two_tasks_hold_two_constants_of_one_file": (),
              "the_regions_of_the_kits_own_files_never_cross": ()})
TESTS += [growing_kit_files_need_no_new_bound, a_wrong_span_everywhere_is_still_red, each_refusal_is_checked_by_the_other_reading,
          a_shell_function_ends_where_the_reader_ends_it, a_here_document_is_read_as_bash_reads_it]
NEEDS.update({"growing_kit_files_need_no_new_bound": (), "a_wrong_span_everywhere_is_still_red": (),
              "each_refusal_is_checked_by_the_other_reading": (), "a_shell_function_ends_where_the_reader_ends_it": (),
              "a_here_document_is_read_as_bash_reads_it": ()})


def rmtree(path):
    """Windows: a file Git left read-only, or one a process still holds for a moment, must not fail the run."""
    def onerror(func, p, _):
        try:
            os.chmod(p, stat.S_IWRITE)
            func(p)
        except OSError:
            pass
    for _ in range(3):
        shutil.rmtree(path, onerror=onerror)
        if not os.path.exists(path):
            return
        time.sleep(1)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--case")
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--windows-plan", action="store_true", help="build only the scenes Windows builds (NOT_ON_WINDOWS), on any system")
    args = parser.parse_args()
    tests = [t for t in TESTS if not args.case or t.__name__ == args.case]
    if not tests:
        print("ERROR no case is named %s; the cases are: %s" % (args.case, ", ".join(t.__name__ for t in TESTS)))
        print("REGION_CLAIMS_RESULT FAIL passed=0 failed=0 (no case ran)")
        return 2
    if os.name == "nt" or args.windows_plan:
        _not_here.update(NOT_ON_WINDOWS)
    scenes = sorted({s for t in tests for s in NEEDS[t.__name__]} - set(_not_here))
    _built.update({name: threading.Event() for name in scenes})
    tmp = tempfile.mkdtemp(prefix="uak-region-claims-")
    builders = []
    try:
        r = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))

        def build(name):
            started = time.monotonic()
            try:
                _results[name] = SCENES[name](r)
            except Exception as exc:  # noqa: BLE001
                _results[name] = exc
            finally:
                _built[name].set()
            print("scene %s %.1fs" % (name, time.monotonic() - started), flush=True)

        def one_test(test):
            started = time.monotonic()
            try:
                return test.__name__, "PASS", "%s, %.1fs" % (test(r), time.monotonic() - started)
            except Elsewhere as exc:
                part = PART_ON_WINDOWS.get(test.__name__)
                if part:
                    return test.__name__, "PASS", "on Windows %s; its part on a real board runs on Linux and macOS: %s" % (part, exc)
                return test.__name__, "SKIP", "on Windows it runs on Linux and macOS only: %s" % exc
            except Exception as exc:  # noqa: BLE001
                return test.__name__, "FAIL", str(exc)[:3000]

        # The scenes are built in threads of their own while the cases that need none run (the case of the kit's own
        # files first, the longest); a case that needs a scene waits for it in `scene`, after what it can check without.
        builders = [threading.Thread(target=build, args=(name,)) for name in scenes]
        for b in builders:
            b.start()
        order = sorted(tests, key=lambda t: (bool(NEEDS[t.__name__]), t is not the_regions_of_the_kits_own_files_never_cross))
        with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as pool:
            done = dict(zip(order, pool.map(one_test, order)))
        results = [done[t] for t in tests]
    finally:
        for b in builders:
            b.join()
        rmtree(tmp)
    for name, how, info in results:
        print(how + " " + name + " (" + info + ")")
    count = {how: sum(1 for _, h, _ in results if h == how) for how in ("PASS", "FAIL", "SKIP")}
    print("REGION_CLAIMS_RESULT %s passed=%d failed=%d%s" % ("FAIL" if count["FAIL"] else "PASS", count["PASS"], count["FAIL"],
                                                            " skipped=%d" % count["SKIP"] if count["SKIP"] else ""))
    return 1 if count["FAIL"] or not results else 0


if __name__ == "__main__":
    raise SystemExit(main())
