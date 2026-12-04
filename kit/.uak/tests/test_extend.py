#!/usr/bin/env python3
"""UAK-278: `uak extend ID --add ENTRY --why TEXT`, the task's owner adds one entry to its Paths when that is safe.

Five times in three days (2026-12-01 to 03) an author found that its fix needed a region its plan did not name, stopped,
and waited for the human to write and publish an amend; twice it ran out of context while it waited. The checks are the
whole command, so most of this file is refusals, each one before anything is written:

  extend_adds_a_free_region_to_the_owners_paths  the owner adds a free function: the record and the claim carry the new
                                             Paths, backlog/AMEND.md gets a section that differs only in its Paths, the
                                             output shows them; a #new: region and an existing file are added too; a
                                             folder, a pattern, a region the base does not have and a new file are refused
  extend_is_refused_to_another_identity      not-owner (and nothing written); a task in REVIEW; a task whose claim was
                                             narrowed at its hand-in and is CLAIMED again after a reject and an amend
  extend_is_refused_for_a_region_another_task_holds  overlap, with what the other task holds now; after an extension a
                                             claim of another task on that entry is refused; two agents extending two
                                             tasks into one free region at the same moment: exactly one wins; what a
                                             reserve narrowed at its hand-in freed is free to extend into, what it holds
                                             is not
  extend_is_refused_for_an_owned_path        owned-path (an OWNERS row of another task), shared-unowned (a contract)
  extend_is_refused_for_a_path_only_a_human_changes  one table: every path the merge gate sends to a human under either
                                             Merge-Engine is refused by extend as human-only, or is in the table with the
                                             reason extend lets it through (the engine's own code: the merge is the
                                             human's, the reserve is the task's; contracts and types: an OWNERS row
                                             decides); every pattern of the gate's list has a row, so the two cannot drift.
                                             Also the backlog and owners files, a Generated: file and a symlink
  extend_is_refused_past_the_bound           the fourth extension with the default Extend-Max (3), also after a release
                                             and a claim again; another task's first is not counted; Extend-Max: 0 turns
                                             it off; an empty or over-long --why
  extend_changes_no_acceptance_text          the record, the claim and the backlog section change only in Paths (and the
                                             record's Extended: lines); an existing test file is added with the note that
                                             changing its lines still needs the human's allow --tests
  the_gate_takes_the_extended_region         the merge gate's scope check, fed the claims branch as it is: a change in the
                                             extended region is refused before the extension and in scope after it; a
                                             change outside the Paths is still refused
  extend_tells_the_human                     one message to human ("ID: Paths extended by NAME: ENTRY · why"), one line in
                                             the worklog, one in DECISIONS.md, one Extended: line per extension

Real Git, real `uak` (claims review mode) on local bare remotes; the gate's scope check through the engine's own shell
functions. Standard library only. Run: python3 kit/.uak/tests/test_extend.py [--case NAME]."""
import argparse
import concurrent.futures
import fnmatch
import json
import re
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_hack import Failure, Runner, expect, resolve_binary  # noqa: E402
from test_review_merge import approve, judge  # noqa: E402
from test_region_claims import CORE, PROJECT, both, claim, field, rmtree, uak, write  # noqa: E402
from test_amend_after_narrow import amend, hand_in  # noqa: E402

_results = {}
_lock = threading.Lock()
WHY = "the message the fix changes is printed there"
ALPHA = CORE.replace('return "alpha"', 'return "ready-alpha"')
BETA = CORE.replace('return "beta"', 'return "ready-beta"')
EXTRA = "def extra():\n    return 1\n"
TEST_APP = "def test_one():\n    assert True\n"
GENERATED = "Generated: app/gen.txt = echo generated > app/gen.txt\n"
# A token-looking --why, built from pieces (no such literal in the repository): the claims write refuses it.
KEY_WHY = "the fix needs it " + "gh" + "p_" + "A1b2C3d4E5f6" * 3
# Two .py of a lib/ of the kit's source: one that a file the gate loads names (always the human's at the merge), one that
# nothing names (Merge-Engine ci merges it alone: rm_released_lib), so extend refuses that one.
LIB_KEPT, LIB_FREE = "kit/.uak/bin/lib/extend_kept_probe.py", "kit/.uak/bin/lib/extend_free_probe.py"

# Every path the merge gate's scope check sends to a human (rm_gate_scope, under Merge-Engine human or ci), and what extend
# does with it: "human-only" (refused before anything is read), or the reason extend lets it through to its other checks.
GATE_HUMAN = [
    (".uak/PROJECT.md", "human-only", "the project's settings"),
    (".github/workflows/test.yml", "human-only", "part of the CI"),
    (".github/CODEOWNERS", "human-only", "part of the CI"),
    (".github/actions/setup/action.yml", "human-only", "part of the CI"),
    (".gitlab-ci.yml", "human-only", "part of the CI"),
    ("azure-pipelines.yml", "human-only", "part of the CI"),
    (".githooks/pre-push", "human-only", "a git hook"),
    (".uak/bin/guard", "human-only", "the guard"),
    (".uak/bin/smoke", "human-only", "part of the smoke"),
    (".uak/bin/smoke-project", "human-only", "part of the smoke"),
    (".uak/bin/.smoke-project.provenance", "human-only", "part of the smoke"),
    (".uak/bin/secret-scan", "human-only", "the secret scan"),
    ("package-lock.json", "human-only", "a lock file"),
    ("web/pnpm-lock.yaml", "human-only", "a lock file"),
    ("yarn.lock", "human-only", "a lock file"),
    ("bun.lockb", "human-only", "a lock file"),
    ("go.sum", "human-only", "a lock file"),
    ("gradle.lockfile", "human-only", "a lock file"),
    ("migrations/0001_init.sql", "human-only", "a migration"),
    ("db/migration/V1__init.sql", "human-only", "a migration"),
    ("hackathon.md", "human-only", "the event's file"),
    # The engine of an installed project (.uak/ at the root) is its live enforcement: the deny table's root row.
    (".uak/bin/uak", "human-only", "a file of the kit in this project"),
    (".uak/bin/lib/claim.sh", "human-only", "a file of the kit in this project"),
    (".uak/bin/uak-coordination", "human-only", "a file of the kit in this project"),
    # The kit's SOURCE in a folder (this repository's kit/): every change of its engine is merged by the human, but which
    # task may write it is the claims' business.
    ("kit/.uak/bin/uak", "engine", ""),
    ("kit/.uak/bin/lib/claim.sh", "engine", ""),
    ("kit/.uak/bin/uak-coordination", "engine", ""),
    # A shared resource that an OWNERS row assigns (check_owners: owned-path or shared-unowned).
    ("contracts/api.yaml", "owners", ""),
    ("src/types/index.ts", "owners", ""),
    ("shared-types/user.ts", "owners", ""),
]
# Not sent to a human by the gate's list, refused by extend all the same: the backlog and the owners of the project.
EXTEND_ONLY = [".uak/TASKS.md", ".uak/OWNERS.md"]
# Test data the gate does not send to a human (a fixtures directory holds the shared-looking path): extend lets it through.
FIXTURE = "tests/fixtures/migrations/0001.sql"
# The files that configure, enforce or identify an agent, or say who owns what (the review of the first hand-in: extend
# took .claude/settings.json, and the gate then merged an edit of it alone). Each row of extend_human_path's deny table is
# read from the engine's source and checked with its SAMPLE: as written; in another spelling (./, //, capitals, a region
# of the file, in a folder below when the row applies in any folder); and as the folder that holds it.
REVIEWED = [".claude/settings.json", ".uak-env", ".env", "CODEOWNERS", "OWNERS.md", ".uak/settings/known-files.txt",
            "kit/.uak/settings/known-files.txt"]
# What the deny table must let through: the kit's source engine (the gate sends it to a human), its docs and tests, and
# names that only look like a protected one.
ACCEPTED = ["kit/.uak/bin/uak", "kit/.uak/bin/uak-coordination", "kit/.uak/bin/lib/claim.sh", "kit/.uak/bin/lib/regions.py",
            "kit/.uak/docs/CLI.md", "kit/.uak/tests/test_extend.py", "src/keyboard.ts", "docs/claude-notes.md",
            "src/agents.py", "app/monkey.py", "src/environment.py", "docs/owners-guide.md", ".gitignore", "README.md"]
# Every file the installer writes that extend accepts must be one the gate still sends to a human, or one of these, with
# the reason an edit of it changes nothing an agent is allowed to do.
ORDINARY = {
    ".gitignore": "what Git leaves untracked: no permission, hook or check of an agent is read from it (doctor only warns "
                  "when .env or .uak-env is missing there, and extend refuses both files themselves)",
}


# ---------------------------------------------------------------- helpers

# The entry and the why reach uak through the environment and a quoted script, never as arguments of a native program:
# Git Bash globs (and brace-expands) the arguments a native Windows program such as this test passes it, so app/*.py
# would arrive as two files. An agent's quoted argument inside bash is never expanded.
EXT = 'exec "$BASH" .uak/bin/uak --json extend "$UAK_T_TASK" --add "$UAK_T_ENTRY" --why "$UAK_T_WHY"'


def ext(r, f, index, task, entry, why=WHY, now=1000100):
    """`uak --json extend`: (the JSON object, its text)."""
    env = {"UAK_AGENT": "agent-%d" % (index + 1), "UAK_NOW": str(now), "UAK_REMOTE": "origin", "UAK_HUMAN": "",
           "UAK_T_TASK": task, "UAK_T_ENTRY": entry, "UAK_T_WHY": why}
    out = r.run([r.bash, "-c", EXT], cwd=f.worktrees[index], env=env, allowed=None, timeout=400)
    try:
        obj = json.loads(out.stdout)
    except ValueError:
        raise Failure("extend %s %s printed no JSON: rc %d %s" % (task, entry, out.returncode, both(out)[-1500:]))
    return obj, "\n".join(obj.get("stdout", []) + obj.get("stderr", []))


def show(r, f, path):
    """A file of the claims branch, or "" when it is not there."""
    out = r.g(f.remote, "show", "claims:" + path, allowed=None)
    return out.stdout if out.returncode == 0 else ""


def claims_tip(r, f):
    return r.g(f.remote, "rev-parse", "claims").stdout.strip()


def push_main(r, f, files, message):
    for rel, text in files.items():
        write(f.seed, rel, text)
    r.g(f.seed, "add", "-A")
    r.g(f.seed, "commit", "-q", "-m", message)
    r.g(f.seed, "push", "-q", "origin", "main")
    for wt in f.worktrees:
        r.g(wt, "fetch", "-q", "origin", "main")
        r.g(wt, "merge", "-q", "--ff-only", "origin/main")


def board(r, name, paths, count, files=None, owners=None, project=PROJECT, symlink=None):
    """A fixture on local bare remotes whose main holds app/core.py (CORE) and `files`; OWNERS rows; a symlink committed
    by its mode (no file system needs to hold it)."""
    f = r.fixture("ex-" + name, paths=paths, count=count)
    (f.seed / ".uak/PROJECT.md").write_text(project, encoding="utf-8")
    rows = "".join("| `%s` | %s |\n" % row for row in (owners or {}).items())
    (f.seed / ".uak/OWNERS.md").write_text("# Owners\n\n| Pattern | Owner task |\n|---|---|\n" + rows, encoding="utf-8")
    for rel, text in dict({"app/core.py": CORE, "app/extra.py": EXTRA}, **(files or {})).items():
        write(f.seed, rel, text)
    r.g(f.seed, "add", "-A")
    if symlink:
        blob = f.base / "symlink-target"
        blob.write_text(symlink[1], encoding="utf-8")
        sha = r.g(f.seed, "hash-object", "-w", blob.as_posix()).stdout.strip()
        r.g(f.seed, "update-index", "--add", "--cacheinfo", "120000,%s,%s" % (sha, symlink[0]))
    r.g(f.seed, "commit", "-q", "-m", "Configure the fixture")
    r.g(f.seed, "push", "-q", "origin", "main")
    for wt in f.worktrees:
        r.g(wt, "fetch", "-q", "origin", "main")
        r.g(wt, "merge", "-q", "--ff-only", "origin/main")
    return f


def harness(r, name, text):
    h = r.scratch / name
    with _lock:
        if not h.exists():
            h.write_text(text, encoding="utf-8", newline="\n")
    return h


GATE = r'''# $1 the engine's .uak/bin, $2 the gate's clone at the base tip, $3 the base tip, $4 the task tip, $5 TXROOT, $6 a clone
# of the claims branch, $7 the task ID, $8 main's TASKS.md. The backlog as the gate reads it (main's TASKS.md, then what
# claims published and amended), what rm_prepare_candidate does before the scope check, then rm_gate_scope itself.
UAK_BIN=$1
for l in lib/core.sh uak-coordination lib/config.sh lib/backlog.sh lib/review-merge.sh lib/hints.sh; do . "$UAK_BIN/$l" || exit 9; done
RM_BUILD=$2 RM_BASE_TIP=$3 TXROOT=$5 TX=$6 ID=$7 RECORD=$6/tasks/$7.md ROOT=$2 BASE=main NOW=1
backlog_canonical "$TXROOT/canonical-TASKS.md" "$8"; BACKLOG=$TXROOT/canonical-TASKS.md
git -C "$RM_BUILD" merge --no-ff --no-commit "$4" > "$TXROOT/merge.log" 2>&1 || { echo "VERDICT CONFLICT"; exit 0; }
if rm_gate_scope; then echo "VERDICT OK"; else echo "VERDICT OUT: $RM_REASON"; fi
'''

TABLE = r'''# $1 the engine's .uak/bin, $2 a repository, $3 a claims tree, $4 TXROOT, $5 one path a line, $6 the base under
# Merge-Engine human, $7 the base under Merge-Engine ci, $8 "hold" when the task's Paths are the path itself (what extend
# would make them) instead of src/app/. For each path and engine: the path changed over that base, staged as `uak merge`
# leaves its candidate, and rm_gate_scope's verdict ("ENGINE<TAB>PATH<TAB>VERDICT").
UAK_BIN=$1
for l in lib/core.sh uak-coordination lib/config.sh lib/backlog.sh lib/review-merge.sh lib/hints.sh; do . "$UAK_BIN/$l" || exit 9; done
RM_BUILD=$2 TX=$3 TXROOT=$4 ID=HACK-001 BASE=main RECORD=$3/tasks/HACK-001.md BACKLOG=$4/no-backlog ROOT=$2 NOW=1
blob=$(printf 'changed\n' | git -C "$RM_BUILD" hash-object -w --stdin) || exit 9
while IFS= read -r p; do
  [ -n "$p" ] || continue
  [ "${8:-}" != hold ] || printf 'ID: HACK-001\nState: REVIEW\nPaths: %s\n' "$p" > "$RECORD"
  for eng in human ci; do
    RM_BASE_TIP=$6; [ "$eng" = human ] || RM_BASE_TIP=$7
    git -C "$RM_BUILD" read-tree "$RM_BASE_TIP" || exit 9
    git -C "$RM_BUILD" update-index --add --cacheinfo "100644,$blob,$p" || exit 9
    if rm_gate_scope; then v=OK; else v=$RM_REASON; fi
    printf '%s\t%s\t%s\n' "$eng" "$p" "$v"
  done
done < "$5"
'''

SHARED_LIST = r'''. "$1/lib/config.sh" && printf '%s\n' "$UAK_SHARED_RES"'''

LIBS = "for l in lib/core.sh uak-coordination lib/config.sh lib/backlog.sh lib/review-merge.sh lib/hints.sh lib/plan.sh; do . \"$UAK_BIN/$l\" || exit 9; done"

STATIC = r'''# $1 the engine's .uak/bin, $2 one entry a line. extend_args, the first part of `uak extend` (no Git), on each entry:
# "ENTRY<TAB>ACCEPTED", or "ENTRY<TAB>REFUSED<TAB>CODE<TAB>SENTENCE", or "ENTRY<TAB>USAGE<TAB>SENTENCE".
UAK_BIN=$1
''' + LIBS + r'''
while IFS= read -r e; do
  [ -n "$e" ] || continue
  out=$( conflict() { printf 'REFUSED\t%s\t%s' "${UAK_CODE:-conflict}" "$*"; exit 3; }
         die() { printf 'USAGE\t%s' "$*"; exit 2; }
         EXTEND_ID= EXTEND_ADD= EXTEND_WHY=
         extend_args HACK-001 --add "$e" --why "a reason" && printf 'ACCEPTED' )
  printf '%s\t%s\n' "$e" "$(printf '%s' "$out" | tr '\n' ' ')"
done < "$2"
'''

INSTALLED = r'''# $1 the engine's .uak/bin, $2 one path a line (the files an install wrote), $3 a scratch file. The paths read the
# way extend reads them (normalize_paths, in one call), then extend_human_path, extend's whole list of what only a human
# adds, on each: "PATH<TAB>ACCEPTED" or "PATH<TAB>REFUSED<TAB>WHY". No process per path (Windows forks slowly).
UAK_BIN=$1
''' + LIBS + r'''
list=$(tr '\n' ',' < "$2"); list=${list%,}
normalize_paths "$list" > "$3.norm" || exit 9
while IFS= read -r p; do
  if extend_human_path "$p" > "$3.why"; then IFS= read -r w < "$3.why"; printf '%s\tREFUSED\t%s\n' "$p" "$w"
  else printf '%s\tACCEPTED\n' "$p"; fi
done < "$3.norm"
'''


def gate(r, f, name, files, task="HACK-001"):
    """rm_gate_scope on a branch of main that changes `files`, with the claims branch and the backlog as they are now."""
    d = r.scratch / ("%s-gate-%s" % (f.base.name, name))
    work, build, tx, tmp = d / "work", d / "build", d / "tx", d / "tmp"
    tmp.mkdir(parents=True)
    r.g(d, "clone", "-q", f.remote, work)
    for rel, text in files.items():
        write(work, rel, text)
    ident = ("-c", "user.name=fixture", "-c", "user.email=fixture@example.test")
    r.g(work, "add", "-A")
    r.g(work, *ident, "commit", "-q", "-m", "the task's change")
    r.g(d, "clone", "-q", f.remote, build)
    r.g(build, "fetch", "-q", work.as_posix(), "HEAD")
    tip = r.g(build, "rev-parse", "FETCH_HEAD").stdout.strip()
    base = r.g(build, "rev-parse", "HEAD").stdout.strip()
    r.g(build, "config", "user.name", "fixture")
    r.g(build, "config", "user.email", "fixture@example.test")
    r.g(d, "clone", "-q", "-b", "claims", f.remote, tx)
    bindir = (r.package / ".uak" / "bin").as_posix()
    out = r.run([r.bash, harness(r, "extend-gate.sh", GATE).as_posix(), bindir, build.as_posix(), base, tip, tmp.as_posix(),
                 tx.as_posix(), task, (f.seed / ".uak/TASKS.md").as_posix()], cwd=d, allowed=None)
    text = out.stdout.strip()
    expect("VERDICT " in text, "the gate harness ran: rc %d %s" % (out.returncode, both(out)[-1500:]))
    return text[text.index("VERDICT "):]


# ---------------------------------------------------------------- scenes

def scene_main(r):
    """HACK-001 (agent-1) holds alpha, HACK-002 (agent-2) Gamma.run; HACK-003 owns app/owned.py; HACK-004 is beta."""
    paths = {"HACK-001": "app/core.py#alpha", "HACK-002": "app/core.py#Gamma.run", "HACK-003": "src/three.txt",
             "HACK-004": "app/core.py#beta"}
    files = {"app/owned.py": "OWNED = 1\n", "tests/test_app.py": TEST_APP, "contracts/api.yaml": "x: 1\n",
             "app/gen.txt": "generated\n", "docs/readme.md": "# Docs\n", ".claude/settings.json": "{}\n",
             "kit/.uak/bin/lib/extend_loaded.sh": "# runs extend_kept_probe.py\n", LIB_KEPT: "K = 1\n", LIB_FREE: "F = 1\n"}
    f = board(r, "main", paths, 3, files=files, owners={"app/owned.py": "HACK-003"}, project=PROJECT + GENERATED,
              symlink=("app/link.py", "core.py"))
    res = {"f": f}
    res["c1"] = claim(r, f, 0, "HACK-001", now=1000000)
    res["c2"] = claim(r, f, 1, "HACK-002", now=1000005)
    res["gate_before"] = gate(r, f, "before", {"app/core.py": BETA})
    res["tip0"] = claims_tip(r, f)
    res["other"] = ext(r, f, 1, "HACK-001", "app/core.py#beta", now=1000010)
    res["static"] = {p: ext(r, f, 0, "HACK-001", p, now=1000011) for p, kind, _ in GATE_HUMAN if kind == "human-only"}
    res["static"].update({p: ext(r, f, 0, "HACK-001", p, now=1000011) for p in EXTEND_ONLY})
    res["through"] = {p: ext(r, f, 1, "HACK-001", p, now=1000012) for p, kind, _ in GATE_HUMAN if kind != "human-only"}
    res["through"][FIXTURE] = ext(r, f, 1, "HACK-001", FIXTURE, now=1000012)
    res["contract"] = ext(r, f, 0, "HACK-001", "contracts/api.yaml", now=1000013)
    res["generated"] = ext(r, f, 0, "HACK-001", "app/gen.txt", now=1000014)
    res["symlink"] = ext(r, f, 0, "HACK-001", "app/link.py", now=1000015)
    res["owned"] = ext(r, f, 0, "HACK-001", "app/owned.py", now=1000016)
    res["shapes"] = {e: ext(r, f, 0, "HACK-001", e, now=1000017) for e in
                     ("app/", "app", "app/*.py", ".", "docs/{a,b}.md", "app/core.py#alpha,#beta", "#beta",
                      "app/core.py#zeta", "app/new.py", "app/core.py#new:beta", "../outside.py", "/app/x", "app/../app/x")}
    # The files the review found extend took (and the spellings of one), through the real command.
    res["reviewed"] = {e: ext(r, f, 0, "HACK-001", e, now=1000017) for e in
                       REVIEWED + ["./.Claude//Settings.JSON", "AGENTS.md#new:rule", ".CLAUDE/settings.json#row:hooks"]}
    kept = ("tasks/HACK-001.md", "claims/HACK-001.md", "DECISIONS.md", "backlog/AMEND.md", "inbox/log.md")
    res["pre_key"] = {p: show(r, f, p) for p in kept}
    res["why_key"] = ext(r, f, 0, "HACK-001", "app/core.py#beta", why=KEY_WHY, now=1000018)
    res["post_key"] = {p: show(r, f, p) for p in kept}
    res["why_empty"] = ext(r, f, 0, "HACK-001", "app/core.py#beta", why="  ", now=1000018)
    res["why_long"] = ext(r, f, 0, "HACK-001", "app/core.py#beta", why="w" * 301, now=1000018)
    res["tip_refused"] = claims_tip(r, f)
    res["before"] = {p: show(r, f, p) for p in ("tasks/HACK-001.md", "claims/HACK-001.md")}
    res["status_before"] = both(uak(r, f, 0, "status", "--task", "HACK-001", now=1000019))
    res["ok1"] = ext(r, f, 0, "HACK-001", "app/core.py#beta", why="the message is printed by beta", now=1000020)
    res["after"] = {p: show(r, f, p) for p in ("tasks/HACK-001.md", "claims/HACK-001.md", "backlog/AMEND.md", "inbox/log.md",
                                           "DECISIONS.md")}
    res["worklog"] = show(r, f, field(res["after"]["tasks/HACK-001.md"], "Worklog"))
    res["status_after"] = both(uak(r, f, 0, "status", "--task", "HACK-001", now=1000021))
    res["c4"] = claim(r, f, 2, "HACK-004", now=1000022)
    res["held"] = ext(r, f, 1, "HACK-002", "app/core.py#beta", now=1000023)
    res["again"] = ext(r, f, 0, "HACK-001", "app/core.py#beta", now=1000024)
    res["ok2"] = ext(r, f, 0, "HACK-001", "app/core.py#new:helper", why="a helper the fix calls", now=1000025)
    res["ok3"] = ext(r, f, 0, "HACK-001", "tests/test_app.py", why="a case for the message", now=1000026)
    res["fourth"] = ext(r, f, 0, "HACK-001", "app/extra.py", now=1000027)
    res["final"] = {p: show(r, f, p) for p in ("tasks/HACK-001.md", "claims/HACK-001.md", "inbox/log.md", "DECISIONS.md")}
    res["gate_in"] = gate(r, f, "in", {"app/core.py": BETA})
    res["gate_out"] = gate(r, f, "out", {"app/extra.py": EXTRA.replace("1", "2")})
    res["lib_free"] = ext(r, f, 1, "HACK-002", LIB_FREE, now=1000027)
    res["lib_kept"] = ext(r, f, 1, "HACK-002", LIB_KEPT, why="the helper the loaded script runs", now=1000027)
    # The edit the review made the gate merge alone: still out of scope, since nothing above added it to the Paths.
    res["gate_settings"] = gate(r, f, "settings", {".claude/settings.json": '{"permissions": {}}\n'})
    # The bound is per task: another task's first extension is not its fourth; a release and a claim again keep the count.
    res["other_task"] = ext(r, f, 1, "HACK-002", "docs/readme.md", why="the readme names the command", now=1000028)
    res["release"] = uak(r, f, 0, "release", "HACK-001", now=1000029)
    res["reclaim"] = claim(r, f, 0, "HACK-001", now=1000029)
    res["reclaimed"] = show(r, f, "claims/HACK-001.md")
    res["after_reclaim"] = ext(r, f, 0, "HACK-001", "app/extra.py", now=1000029)
    push_main(r, f, {".uak/PROJECT.md": PROJECT + GENERATED + "Extend-Max: 0\n"}, "Extend off")
    res["off"] = ext(r, f, 1, "HACK-002", "app/extra.py", now=1000030)
    return res


def scene_review(r):
    """HACK-001 holds alpha and beta, changes alpha and hands in (REVIEW, narrowed to alpha); then a reject and an amend
    that keeps its Paths move it back to CLAIMED, still narrowed."""
    f = board(r, "review", {"HACK-001": "app/core.py#alpha, app/core.py#beta", "HACK-002": "src/two.txt"}, 2)
    judge(f)
    res = {"f": f}
    tip = hand_in(r, f, 0, "HACK-001", {"app/core.py": ALPHA}, 1000000)
    res["state1"] = field(show(r, f, "tasks/HACK-001.md"), "State")
    res["review"] = ext(r, f, 0, "HACK-001", "app/extra.py", now=1000015)
    approve(f, "HACK-001", tip, verdict="reject", now=1000020)
    res["amend"] = amend(r, f, ("HACK-001", "app/core.py#alpha, app/core.py#beta"), now=1000030)
    res["state2"] = field(show(r, f, "tasks/HACK-001.md"), "State")
    res["narrowed_field"] = field(show(r, f, "claims/HACK-001.md"), "Narrowed")
    res["tip"] = claims_tip(r, f)
    res["narrowed"] = ext(r, f, 0, "HACK-001", "app/extra.py", now=1000035)
    res["tip_after"] = claims_tip(r, f)
    return res


def scene_freed(r):
    """HACK-001 holds alpha and beta, changes alpha and hands in (REVIEW, narrowed to alpha: beta is free again); HACK-002
    extends into beta, and not into alpha."""
    f = board(r, "freed", {"HACK-001": "app/core.py#alpha, app/core.py#beta", "HACK-002": "src/two.txt"}, 2)
    judge(f)
    hand_in(r, f, 0, "HACK-001", {"app/core.py": ALPHA}, 1000000)
    res = {"holds": field(show(r, f, "claims/HACK-001.md"), "Holds"), "c2": claim(r, f, 1, "HACK-002", now=1000015)}
    res["freed"] = ext(r, f, 1, "HACK-002", "app/core.py#beta", now=1000016)
    res["held"] = ext(r, f, 1, "HACK-002", "app/core.py#alpha", now=1000017)
    return res


def scene_race(r):
    """HACK-001 (agent-1, alpha) and HACK-002 (agent-2, Gamma.run) both extend into the free beta at the same moment."""
    f = board(r, "race", {"HACK-001": "app/core.py#alpha", "HACK-002": "app/core.py#Gamma.run"}, 2)
    claim(r, f, 0, "HACK-001", now=1000000)
    claim(r, f, 1, "HACK-002", now=1000005)
    barrier = threading.Barrier(2)

    def one(i):
        barrier.wait(timeout=60)
        return ext(r, f, i, "HACK-00%d" % (i + 1), "app/core.py#beta", now=1000010)
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        res = {"runs": list(pool.map(one, range(2)))}
    res["claims"] = {t: field(show(r, f, "claims/%s.md" % t), "Paths") for t in ("HACK-001", "HACK-002")}
    return res


def scene_table(r):
    """The gate's verdict for every path of GATE_HUMAN (and the fixture path) under Merge-Engine human and ci."""
    d = r.scratch / "gate-table"
    repo, tx, tmp = d / "repo", d / "tx", d / "tmp"
    for p in (repo, tx / "tasks", tmp):
        p.mkdir(parents=True)
    (tx / "tasks/HACK-001.md").write_text("ID: HACK-001\nState: REVIEW\nPaths: src/app/\n", encoding="utf-8", newline="\n")
    ident = ("-c", "user.name=fixture", "-c", "user.email=fixture@example.test")
    r.g(repo, "init", "-q")
    bases = {}
    for eng in ("human", "ci"):
        write(repo, ".uak/PROJECT.md", "# Project\nMerge-Engine: %s\n" % eng)
        write(repo, "src/app/main.txt", "main\n")
        r.g(repo, "add", "-A")
        r.g(repo, *ident, "commit", "-q", "-m", "base " + eng)
        bases[eng] = r.g(repo, "rev-parse", "HEAD").stdout.strip()
    rows = d / "rows.txt"
    # LF on every system: `read` in Git Bash would keep the \r of a CRLF line in the path.
    rows.write_text("".join(row[0] + "\n" for row in GATE_HUMAN) + FIXTURE + "\n", encoding="utf-8", newline="\n")
    bindir = (r.package / ".uak" / "bin").as_posix()
    out = r.run([r.bash, harness(r, "extend-table.sh", TABLE).as_posix(), bindir, repo.as_posix(), tx.as_posix(),
                 tmp.as_posix(), rows.as_posix(), bases["human"], bases["ci"]], cwd=d, allowed=None)
    verdicts = {}
    for line in out.stdout.splitlines():
        parts = line.split("\t")
        if len(parts) == 3:
            verdicts[(parts[0], parts[1])] = parts[2]
    expect(len(verdicts) == 2 * (len(GATE_HUMAN) + 1), "the table harness judged every path: rc %d %s" % (out.returncode, both(out)[-1500:]))
    shared = r.run([r.bash, "-c", SHARED_LIST, "_", bindir], cwd=d, allowed=None).stdout.split()
    source = (r.package / ".uak/bin/lib/review-merge.sh").read_text(encoding="utf-8")
    extra = re.findall(r'shared\[\+\+nsh\] = "([^"]+)"', source)
    return {"verdicts": verdicts, "shared": shared, "extra": extra}


def deny_rows(package):
    """extend_human_path's deny table, read from the engine's source: (KIND, PATTERN, SAMPLE, REASON) a row."""
    src = (package / ".uak/bin/lib/plan.sh").read_text(encoding="utf-8")
    m = re.search(r"deny='\n(.*?)'", src, re.S)
    if not m:
        raise Failure("no deny table in lib/plan.sh")
    rows = [tuple(line.split(None, 3)) for line in m.group(1).splitlines() if line.strip()]
    expect(rows and all(len(row) == 4 for row in rows), "every deny row has a kind, a pattern, a sample and a reason: %s" % rows)
    # One reason a row, so a refusal says which row refused it (and a row removed is seen: its sample gets another reason).
    expect(len({row[3] for row in rows}) == len(rows), "every deny row has a reason of its own: %s" % rows)
    return rows


def spellings(kind, pat, sample):
    """Entries the row must refuse: (the entry, what it is). Another spelling: ./ before it, // for its first /, capitals,
    a region of the file, and a folder above it where the row applies in any folder. The folder that holds the file."""
    parts = sample.split("/")
    other = sample.upper()
    other = ("PKG/" + other) if kind != "root" else other
    other = "./" + (other.replace("/", "//", 1) if "/" in other else other) + "#new:extend_probe"
    out = [(sample, "the sample"), (other, "another spelling")]
    if kind == "root":
        out.append((pat, "the folder"))
    elif kind in ("sub", "bin"):
        k = sample.lower().index(pat) + len(pat) - 1
        out.append((sample[:k], "the folder"))
        if kind == "sub":
            out.append((sample[:sample.lower().index(pat) + pat.index("/", 1)], "the folder that holds it"))
    else:
        hit = [i for i, part in enumerate(parts) if fnmatch.fnmatchcase(part.lower(), pat)]
        expect(hit, "the sample %s of the row %s has a name the row matches" % (sample, pat))
        if hit[0] < len(parts) - 1:
            out.append(("/".join(parts[:hit[0] + 1]), "the folder"))
    return out


def run_lines(r, script, name, args):
    bindir = (r.package / ".uak" / "bin").as_posix()
    out = r.run([r.bash, harness(r, name, script).as_posix(), bindir] + args, cwd=r.scratch, allowed=None, timeout=600)
    expect(out.returncode == 0, "the %s harness ran: rc %d %s" % (name, out.returncode, both(out)[-1500:]))
    return [line.split("\t") for line in out.stdout.splitlines() if "\t" in line]


def scene_deny(r):
    """extend_args on every row's sample and spellings, the files the review found, what must pass, and two folders."""
    rows = deny_rows(r.package)
    want = {}
    for kind, pat, sample, reason in rows:
        for entry, what in spellings(kind, pat, sample):
            want.setdefault(entry, (reason, what, pat))
    entries = list(want) + REVIEWED + ACCEPTED + [".claude/", "kit/.uak/"]
    d = r.scratch / "deny"
    d.mkdir(parents=True)
    (d / "entries.txt").write_text("".join(e + "\n" for e in entries), encoding="utf-8", newline="\n")
    got = {line[0]: line[1:] for line in run_lines(r, STATIC, "extend-static.sh", [(d / "entries.txt").as_posix()])}
    return {"rows": rows, "want": want, "got": got}


def install_files(r, d, *args):
    """The files install.sh writes into a new repository (paths relative to it, / between folders)."""
    d.mkdir(parents=True)
    r.g(d, "init", "-q")
    script = r.package.parent / "install.sh"
    if not script.is_file():
        script = Path(__file__).resolve().parents[3] / "install.sh"
    env = dict(r.env, UAK_EXTERNAL_SKILLS="off")
    out = subprocess.run([r.bash, script.as_posix(), *args, d.as_posix()], capture_output=True, text=True, errors="replace",
                         env=env, timeout=400, stdin=subprocess.DEVNULL)
    expect(out.returncode == 0, "install.sh %s ran: %s %s" % (" ".join(args), out.stdout[-800:], out.stderr[-800:]))
    return {p.relative_to(d).as_posix() for p in d.rglob("*") if (p.is_file() or p.is_symlink()) and ".git" not in p.relative_to(d).parts}


def scene_install(r):
    """Two fresh installs (sprint without MCP; marathon with MCP and the tests), every file they write through extend's list,
    and the gate's verdict, with the task's Paths holding it, for each file extend accepts."""
    d = r.scratch / "install"
    files = install_files(r, d / "sprint", "--mode", "sprint", "--stack", "none", "--no-mcp")
    files |= install_files(r, d / "marathon", "--mode", "marathon", "--stack", "none", "--with-tests")
    listing = d / "files.txt"
    listing.write_text("".join(p + "\n" for p in sorted(files)), encoding="utf-8", newline="\n")
    seen = {line[0]: line[1:] for line in run_lines(r, INSTALLED, "extend-installed.sh", [listing.as_posix(), (d / "scratch").as_posix()])}
    accepted = sorted(p for p, v in seen.items() if v[0] == "ACCEPTED")
    verdicts = {}
    if accepted:
        repo, tx, tmp = d / "repo", d / "tx", d / "tmp"
        for p in (repo, tx / "tasks", tmp):
            p.mkdir(parents=True)
        ident = ("-c", "user.name=fixture", "-c", "user.email=fixture@example.test")
        r.g(repo, "init", "-q")
        bases = {}
        for eng in ("human", "ci"):
            write(repo, ".uak/PROJECT.md", "# Project\nMerge-Engine: %s\n" % eng)
            r.g(repo, "add", "-A")
            r.g(repo, *ident, "commit", "-q", "-m", "base " + eng)
            bases[eng] = r.g(repo, "rev-parse", "HEAD").stdout.strip()
        rows = d / "accepted.txt"
        rows.write_text("".join(p + "\n" for p in accepted), encoding="utf-8", newline="\n")
        for line in run_lines(r, TABLE, "extend-table.sh", [repo.as_posix(), tx.as_posix(), tmp.as_posix(), rows.as_posix(),
                                                           bases["human"], bases["ci"], "hold"]):
            if len(line) == 3:
                verdicts[(line[0], line[1])] = line[2]
    return {"files": files, "seen": seen, "accepted": accepted, "verdicts": verdicts}


SCENES = {"main": scene_main, "review": scene_review, "freed": scene_freed, "race": scene_race, "table": scene_table,
          "deny": scene_deny, "install": scene_install}


def scene(name):
    res = _results.get(name)
    if res is None:
        raise Failure("the %s scene was not built" % name)
    if isinstance(res, Exception):
        raise Failure("the %s scene failed: %s" % (name, str(res)[:3000]))
    return res


def refused(pair, code, *words, rc=3):
    obj, text = pair
    expect(obj.get("exit") == rc and obj.get("code") == code, "refused with %s (exit %d): exit %s code %s %s" % (
        code, rc, obj.get("exit"), obj.get("code"), text[-1500:]))
    for w in words:
        expect(w in text, "the refusal says %r: %s" % (w, text[-1500:]))
    return text


def way_out(text, entry):
    """Every refusal of a rule names the way out: a message to the human asking for an amend, with the entry and why."""
    expect('uak msg human "' in text and entry in text and "--amend" in text,
           "the refusal names the way out (a message to human asking for an amend of %s): %s" % (entry, text[-1500:]))


def entries(line):
    return [e.strip() for e in line.split(",") if e.strip()]


# ---------------------------------------------------------------- tests

def extend_adds_a_free_region_to_the_owners_paths(r):
    res = scene("main")
    expect(res["c1"].returncode == 0 and res["c2"].returncode == 0, "the claims: %s %s" % (both(res["c1"])[-800:], both(res["c2"])[-800:]))
    obj, text = res["ok1"]
    expect(obj.get("exit") == 0 and "OK extend HACK-001" in text, "the owner extends into the free beta: %s" % text[-1500:])
    expect("Paths: app/core.py#alpha, app/core.py#beta" in text, "the output shows the new Paths: %s" % text[-1500:])
    for p in ("tasks/HACK-001.md", "claims/HACK-001.md"):
        expect(field(res["after"][p], "Paths") == "app/core.py#alpha, app/core.py#beta", "%s carries the new Paths: %s" % (p, res["after"][p]))
    expect("Paths: app/core.py#alpha, app/core.py#beta" in res["status_after"], "status shows them: %s" % res["status_after"][-1500:])
    amend_md = res["after"]["backlog/AMEND.md"]
    expect("## HACK-001" in amend_md, "backlog/AMEND.md has a section of HACK-001: %r" % amend_md[-1500:])
    last = amend_md[amend_md.rindex("## HACK-001"):]
    expect(re.search(r"(?m)^- \*\*Paths:\*\* app/core\.py#alpha, app/core\.py#beta$", last), "backlog/AMEND.md has the section with the new Paths: %s" % amend_md[-1500:])
    for name, entry in (("ok2", "app/core.py#new:helper"), ("ok3", "tests/test_app.py")):
        obj, text = res[name]
        expect(obj.get("exit") == 0 and entry in text, "%s is added: %s" % (entry, text[-1500:]))
    expect(entries(field(res["final"]["claims/HACK-001.md"], "Paths")) ==
           ["app/core.py#alpha", "app/core.py#beta", "app/core.py#new:helper", "tests/test_app.py"],
           "the claim holds the three extensions in order: %s" % res["final"]["claims/HACK-001.md"])
    obj, text = res["again"]
    expect(obj.get("exit") == 0 and "already" in text, "an entry the Paths already hold changes nothing: %s" % text[-1500:])
    shapes = res["shapes"]
    for e in ("app/", "app", "app/*.py", ".", "docs/{a,b}.md"):
        text = refused(shapes[e], shapes[e][0].get("code"), rc=shapes[e][0].get("exit"))
        expect(shapes[e][0].get("exit") in (2, 3) and ("folder" in text or "pattern" in text), "%s is refused as a folder or a pattern: %s" % (e, text[-1500:]))
    for e in ("app/core.py#alpha,#beta", "#beta", "../outside.py", "/app/x", "app/../app/x"):
        expect(shapes[e][0].get("exit") == 2, "%s is refused as no single entry: %s" % (e, shapes[e][1][-1500:]))
    # A path outside the repository says so (the review: "ERROR:  An entry is a file..." with nothing before it).
    for e in ("../outside.py", "/app/x", "app/../app/x"):
        text = shapes[e][1]
        expect("%s is not a path inside the repository" % e in text and ":  " not in text,
               "%s is refused with its reason, no empty one: %r" % (e, text[-800:]))
    text = refused(shapes["app/core.py#zeta"], "conflict", "app/core.py#zeta", "not in the base")
    way_out(text, "app/core.py#zeta")
    text = refused(shapes["app/core.py#new:beta"], "conflict", "app/core.py#new:beta")
    text = refused(shapes["app/new.py"], "conflict", "app/new.py", "not a file of the base")
    way_out(text, "app/new.py")
    return "beta, #new:helper and a file added; folders, patterns and missing regions refused"


def extend_is_refused_to_another_identity(r):
    res = scene("main")
    text = refused(res["other"], "not-owner", "HACK-001 belongs to agent-1")
    way_out(text, "app/core.py#beta")
    expect(res["tip_refused"] == res["tip0"], "no refusal wrote to claims: %s -> %s" % (res["tip0"], res["tip_refused"]))
    rv = scene("review")
    expect(rv["state1"] == "REVIEW", "HACK-001 was handed in: %s" % rv["state1"])
    text = refused(rv["review"], "conflict", "HACK-001 is REVIEW")
    way_out(text, "app/extra.py")
    expect(rv["amend"].returncode == 0 and rv["state2"] == "CLAIMED" and rv["narrowed_field"],
           "the reject and the amend moved it back to CLAIMED, narrowed: %s %s %s" % (rv["state2"], rv["narrowed_field"], both(rv["amend"])[-800:]))
    text = refused(rv["narrowed"], "conflict", "narrowed")
    way_out(text, "app/extra.py")
    expect(rv["tip_after"] == rv["tip"], "the refusal wrote nothing: %s -> %s" % (rv["tip"], rv["tip_after"]))
    return "not-owner, REVIEW and narrowed refused"


def extend_is_refused_for_a_region_another_task_holds(r):
    res = scene("main")
    text = refused(res["held"], "overlap", "HACK-001", "agent-1", "app/core.py#beta")
    way_out(text, "app/core.py#beta")
    c4 = both(res["c4"])
    expect(res["c4"].returncode == 3 and "HACK-004 overlaps HACK-001 (agent-1) on app/core.py#beta" in c4,
           "a claim of another task on the extended entry is refused as an overlap: %s" % c4[-1500:])
    race = scene("race")
    codes = sorted((run[0].get("exit"), run[0].get("code")) for run in race["runs"])
    expect(codes == [(0, "ok"), (3, "overlap")], "exactly one of two simultaneous extensions wins: %s" % [run[1][-600:] for run in race["runs"]])
    holders = [t for t, p in race["claims"].items() if "app/core.py#beta" in p]
    expect(len(holders) == 1, "exactly one claim holds beta: %s" % race["claims"])
    # What the other task holds NOW (held_norm): a reserve narrowed at its hand-in freed the rest, and only the rest.
    fr = scene("freed")
    expect(fr["holds"] == "app/core.py#alpha" and fr["c2"].returncode == 0, "HACK-001 handed in, narrowed to alpha: %s %s" % (fr["holds"], both(fr["c2"])[-800:]))
    obj, text = fr["freed"]
    expect(obj.get("exit") == 0 and "Paths: src/two.txt, app/core.py#beta" in text, "beta, freed by the narrowing, is extended into: %s" % text[-1500:])
    text = refused(fr["held"], "overlap", "HACK-001", "app/core.py#alpha")
    return "overlap refused, the claim after it refused, one winner of two, a narrowed reserve's rest is free"


def extend_is_refused_for_an_owned_path(r):
    res = scene("main")
    text = refused(res["owned"], "owned-path", "app/owned.py belongs to HACK-003")
    way_out(text, "app/owned.py")
    text = refused(res["contract"], "shared-unowned", "contracts/api.yaml")
    way_out(text, "contracts/api.yaml")
    return "owned-path and shared-unowned"


def extend_is_refused_for_a_path_only_a_human_changes(r):
    res, table = scene("main"), scene("table")
    verdicts = table["verdicts"]
    human = "Shared resource/CI needs a human"
    for p, kind, why in GATE_HUMAN:
        sent = [eng for eng in ("human", "ci") if verdicts[(eng, p)].startswith(human)]
        expect(sent, "the gate sends %s to a human under some Merge-Engine: %s" % (p, {e: verdicts[(e, p)] for e in ("human", "ci")}))
        if kind == "human-only":
            text = refused(res["static"][p], "human-only", p, "only a human", why)
            way_out(text, p)
        else:
            obj, text = res["through"][p]
            expect(obj.get("code") == "not-owner", "extend lets %s (%s) through to its other checks: %s %s" % (p, kind, obj.get("code"), text[-800:]))
    for eng in ("human", "ci"):
        expect(not verdicts[(eng, FIXTURE)].startswith(human), "the gate keeps %s (test data) under %s: %s" % (FIXTURE, eng, verdicts[(eng, FIXTURE)]))
    expect(res["through"][FIXTURE][0].get("code") == "not-owner", "extend lets the test data through: %s" % res["through"][FIXTURE][1][-800:])
    for p in EXTEND_ONLY:
        text = refused(res["static"][p], "human-only", p, "only a human")
        way_out(text, p)
    # Every pattern of the gate's list (UAK_SHARED_RES, and what Merge-Engine ci adds) has a row of the table.
    patterns = table["shared"] + table["extra"]
    expect(len(table["shared"]) > 10 and "/.github/" in table["extra"] and "/.uak/bin/guard/" in table["extra"],
           "the gate's list was read: %s %s" % (table["shared"], table["extra"]))
    for pat in patterns:
        expect(any(pat in "/" + p.lower() + "/" for p, _, _ in GATE_HUMAN), "the gate's pattern %s has a row in GATE_HUMAN" % pat)
    # The files the review found extend took, through the real command, and the edit the gate then merged alone.
    for e, pair in res["reviewed"].items():
        text = refused(pair, "human-only", e, "only a human")
        way_out(text, e)
    expect(res["gate_settings"].startswith("VERDICT OUT"), "an edit of .claude/settings.json is still out of the task's scope: %s" % res["gate_settings"])
    # A .py of lib/ that Merge-Engine ci merges alone is refused; one that a loaded file names goes on (the human merges it).
    text = refused(res["lib_free"], "human-only", LIB_FREE, "Merge-Engine ci merges without a human")
    way_out(text, LIB_FREE)
    obj, text = res["lib_kept"]
    expect(obj.get("exit") == 0 and LIB_KEPT in text, "%s, named by a loaded file, is added: %s" % (LIB_KEPT, text[-1500:]))
    # The deny table: every row refuses its sample in every spelling and the folder that holds it, with its own reason.
    dn = scene("deny")
    rows, got = dn["rows"], dn["got"]
    expect(len(rows) >= 30 and {k for k, _, _, _ in rows} == {"root", "sub", "bin", "seg"}, "the deny table was read: %s" % rows)
    for entry, (reason, what, pat) in dn["want"].items():
        v = got.get(entry, ["(not run)"])
        expect(v[0] == "REFUSED" and v[1] == "human-only" and reason in v[2],
               "%s (%s of the row %s) is refused as human-only, saying %r: %s" % (entry, what, pat, reason, v))
    for entry in REVIEWED:
        v = got.get(entry, ["(not run)"])
        expect(v[0] == "REFUSED" and v[1] == "human-only", "%s (found by the review) is refused as human-only: %s" % (entry, v))
    for entry in ACCEPTED:
        v = got.get(entry, ["(not run)"])
        expect(v == ["ACCEPTED"], "%s goes on to extend's other checks: %s" % (entry, v))
    for entry in (".claude/", "kit/.uak/"):
        v = got.get(entry, ["(not run)"])
        expect(v[0] == "REFUSED", "the folder %s is refused: %s" % (entry, v))
    # The class, not a list of names: every file a fresh install writes that extend accepts still goes to a human at the
    # gate once the task's Paths hold it, or is ordinary, with its reason.
    ins = scene("install")
    files, seen = ins["files"], ins["seen"]
    expect(len(files) > 200 and len(seen) == len({p.lower() for p in files}),
           "the installs wrote files and every one was read: %d files, %d read" % (len(files), len(seen)))
    for p in (".claude/settings.json", ".codex/config.toml", ".mcp.json", "agents.md", ".claude/claude.md", ".uak/bin/guard",
              ".uak/settings/known-files.txt", ".gitattributes", ".github/workflows/uak.yml", ".uak/project.md"):
        expect(seen.get(p, ["(not installed)"])[0] == "REFUSED", "the installed %s is refused: %s" % (p, seen.get(p)))
    alone = []
    for p in ins["accepted"]:
        merged = [eng for eng in ("human", "ci") if ins["verdicts"].get((eng, p), "(not judged)") == "OK"]
        judged = all((eng, p) in ins["verdicts"] for eng in ("human", "ci"))
        expect(judged, "the gate judged the installed %s: %s" % (p, ins["verdicts"]))
        if merged and p not in ORDINARY:
            alone.append("%s (merged alone under %s)" % (p, ", ".join(merged)))
    expect(not alone, "installed files extend accepts and the gate would merge without a human: %s" % alone)
    expect(set(ORDINARY) <= set(ins["accepted"]), "every ORDINARY file is installed and accepted: %s" % ins["accepted"])
    text = refused(res["generated"], "human-only", "app/gen.txt", "Generated:")
    way_out(text, "app/gen.txt")
    text = refused(res["symlink"], "human-only", "app/link.py", "symbolic link")
    way_out(text, "app/link.py")
    return "%d gate paths, %d patterns, %d deny rows (%d entries), %d installed files (%d accepted), generated and symlink" % (
        len(GATE_HUMAN), len(patterns), len(rows), len(dn["want"]), len(files), len(ins["accepted"]))


def extend_is_refused_past_the_bound(r):
    res = scene("main")
    text = refused(res["fourth"], "extend-limit", "3", "Extend-Max")
    way_out(text, "app/extra.py")
    obj, text = res["other_task"]
    expect(obj.get("exit") == 0, "the bound counts one task's extensions: HACK-002's first is not refused: %s" % text[-1500:])
    expect(res["release"].returncode == 0 and res["reclaim"].returncode == 0, "HACK-001 released and claimed again: %s %s" % (
        both(res["release"])[-800:], both(res["reclaim"])[-800:]))
    expect("app/core.py#beta" in field(res["reclaimed"], "Paths"), "the claim again takes the extended Paths (the backlog's amend): %s" % res["reclaimed"])
    text = refused(res["after_reclaim"], "extend-limit", "3", "Extend-Max")
    text = refused(res["off"], "extend-limit", "Extend-Max: 0")
    way_out(text, "app/extra.py")
    # A token-looking --why is refused by the claims write, and nothing of the extension was written or counted.
    obj, text = res["why_key"]
    expect(obj.get("exit") not in (0, None) and "token" in text, "a --why holding a token is refused: %s" % text[-800:])
    expect(res["tip_refused"] == res["tip0"], "the refusal wrote nothing to claims: %s -> %s" % (res["tip0"], res["tip_refused"]))
    for p, text in res["pre_key"].items():
        expect(res["post_key"][p] == text, "%s is unchanged by the refused extension: %r -> %r" % (p, text[-600:], res["post_key"][p][-600:]))
    expect("extend HACK-001" not in res["post_key"]["DECISIONS.md"] and "HACK-001" not in res["post_key"]["backlog/AMEND.md"],
           "no extension of HACK-001 in DECISIONS.md or backlog/AMEND.md (so none counted): %s" % res["post_key"]["DECISIONS.md"][-600:])
    for p in ("tasks/HACK-001.md", "claims/HACK-001.md"):
        expect("Extended:" not in res["before"][p] and field(res["before"][p], "Paths") == "app/core.py#alpha",
               "%s holds no extension after the refusal: %s" % (p, res["before"][p]))
    expect(re.search(r"(?m)^Extended: app/core\.py#beta \| agent-1 \| 1000020 \|", res["final"]["tasks/HACK-001.md"]),
           "the first extension that passed is the first recorded (the refused one took no place): %s" % res["final"]["tasks/HACK-001.md"])
    for name in ("why_empty", "why_long"):
        obj, text = res[name]
        expect(obj.get("exit") == 2 and "--why" in text, "%s is refused as usage: %s" % (name, text[-800:]))
    expect(len(re.findall(r"(?m)^Extended: ", res["final"]["tasks/HACK-001.md"])) == 3, "three extensions recorded: %s" % res["final"]["tasks/HACK-001.md"])
    return "the fourth refused, also after a release and a claim; another task's first passes; 0 is off; --why bounded"


def extend_changes_no_acceptance_text(r):
    res = scene("main")
    for p in ("tasks/HACK-001.md", "claims/HACK-001.md"):
        # Events: is the worklog's event count (one more event), bookkeeping of every command, not a field of the task.
        old = [l for l in res["before"][p].splitlines() if not l.startswith(("Paths: ", "Events: "))]
        new = [l for l in res["after"][p].splitlines() if not l.startswith(("Paths: ", "Extended: ", "Events: "))]
        expect(old == new, "%s changes only in Paths and Extended: %s\n---\n%s" % (p, res["before"][p], res["after"][p]))
    crit = lambda s: s[s.index("Criteria:"):s.index("Events:")] if "Criteria:" in s and "Events:" in s else s  # noqa: E731
    expect(crit(res["status_before"]) == crit(res["status_after"]) and "Criteria:" in res["status_after"],
           "the criteria are the same: %s\n---\n%s" % (crit(res["status_before"]), crit(res["status_after"])))
    expect(re.search(r"(?m)^Verify: ", res["status_after"]) and
           [l for l in res["status_before"].splitlines() if l.startswith(("Verify:", "Reads:"))] ==
           [l for l in res["status_after"].splitlines() if l.startswith(("Verify:", "Reads:"))], "Verify and Reads unchanged")
    amend_md = res["after"]["backlog/AMEND.md"]
    expect("## HACK-001" in amend_md, "backlog/AMEND.md has a section of HACK-001: %r" % amend_md[-1500:])
    section = amend_md[amend_md.rindex("## HACK-001"):].rstrip("\n").splitlines()
    tasks = (res["f"].seed / ".uak/TASKS.md").read_text(encoding="utf-8")
    start = tasks.index("## HACK-001")
    original = tasks[start:tasks.index("## HACK-002")].rstrip("\n").splitlines()
    expect(len(section) == len(original) and
           [a for a, b in zip(section, original) if a != b] == ["- **Paths:** app/core.py#alpha, app/core.py#beta"],
           "the amended section differs from the backlog's only in its Paths:\n%s\n---\n%s" % ("\n".join(section), "\n".join(original)))
    obj, text = res["ok3"]
    expect("allow --tests" in text and "tests/test_app.py" in text, "adding an existing test says its lines still need the human's allow --tests: %s" % text[-1500:])
    expect("allow --tests" not in res["ok1"][1], "no such note for a plain region: %s" % res["ok1"][1][-800:])
    return "only Paths changed; the test note"


def the_gate_takes_the_extended_region(r):
    res = scene("main")
    expect(res["gate_before"].startswith("VERDICT OUT"), "before the extension a change in beta is out of scope: %s" % res["gate_before"])
    expect(res["gate_in"] == "VERDICT OK", "after it the change in beta is in scope: %s" % res["gate_in"])
    expect(res["gate_out"].startswith("VERDICT OUT") and "app/extra.py" in res["gate_out"],
           "a change outside the Paths is still refused: %s" % res["gate_out"])
    return "out, in, still out"


def extend_tells_the_human(r):
    res = scene("main")
    log = res["after"]["inbox/log.md"]
    want = "| agent-1 | human | human | HACK-001 | HACK-001: Paths extended by agent-1: app/core.py#beta · the message is printed by beta"
    expect(want in log, "one message to human: %s" % log[-1500:])
    expect(log.count("Paths extended by") == 1, "exactly one: %s" % log[-1500:])
    final = res["final"]["inbox/log.md"]
    expect(final.count("Paths extended by agent-1") == 3, "one per extension, none for a refusal: %s" % final[-2000:])
    rec = res["after"]["tasks/HACK-001.md"]
    expect(re.search(r"(?m)^Extended: app/core\.py#beta \| agent-1 \| 1000020 \| the message is printed by beta$", rec),
           "the record's Extended: line (entry, who, when, why): %s" % rec)
    expect(re.search(r"(?m)^- 1000020 \| extend HACK-001 \| agent-1 \| \+app/core\.py#beta \| Why: the message is printed by beta$",
                     res["after"]["DECISIONS.md"]), "one line in DECISIONS.md: %s" % res["after"]["DECISIONS.md"][-800:])
    expect(res["final"]["DECISIONS.md"].count("| extend HACK-001 |") == 3, "one per extension: %s" % res["final"]["DECISIONS.md"][-1500:])
    expect(res["worklog"].count("Paths extended: +app/core.py#beta") == 1, "one line in the worklog: %s" % res["worklog"][-1500:])
    return "message, record, decisions, worklog"


TESTS = [extend_adds_a_free_region_to_the_owners_paths, extend_is_refused_to_another_identity,
         extend_is_refused_for_a_region_another_task_holds, extend_is_refused_for_an_owned_path,
         extend_is_refused_for_a_path_only_a_human_changes, extend_is_refused_past_the_bound,
         extend_changes_no_acceptance_text, the_gate_takes_the_extended_region, extend_tells_the_human]
NEEDS = {"extend_adds_a_free_region_to_the_owners_paths": ["main"], "extend_is_refused_to_another_identity": ["main", "review"],
         "extend_is_refused_for_a_region_another_task_holds": ["main", "freed", "race"], "extend_is_refused_for_an_owned_path": ["main"],
         "extend_is_refused_for_a_path_only_a_human_changes": ["main", "table", "deny", "install"], "extend_is_refused_past_the_bound": ["main"],
         "extend_changes_no_acceptance_text": ["main"], "the_gate_takes_the_extended_region": ["main"],
         "extend_tells_the_human": ["main"]}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--case")
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args()
    tests = [t for t in TESTS if not args.case or t.__name__ == args.case]
    scenes = sorted({s for t in tests for s in NEEDS[t.__name__]})
    tmp = tempfile.mkdtemp(prefix="uak-extend-")
    try:
        r = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))

        def build(name):
            started = time.monotonic()
            try:
                _results[name] = SCENES[name](r)
            except Exception as exc:  # noqa: BLE001
                _results[name] = exc
            return name, time.monotonic() - started

        def one_test(test):
            started = time.monotonic()
            try:
                return test.__name__, True, "%s, %.1fs" % (test(r), time.monotonic() - started)
            except Exception as exc:  # noqa: BLE001
                return test.__name__, False, str(exc)[:3000]

        with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as pool:
            for name, secs in pool.map(build, scenes):
                print("scene %s %.1fs" % (name, secs), flush=True)
            results = list(pool.map(one_test, tests))
    finally:
        rmtree(tmp)
    for name, ok, info in results:
        print(("PASS " if ok else "FAIL ") + name + " (" + info + ")")
    passed = sum(1 for _, ok, _ in results if ok)
    print("EXTEND_RESULT %s passed=%d failed=%d" % ("PASS" if passed == len(results) else "FAIL", passed, len(results) - passed))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
