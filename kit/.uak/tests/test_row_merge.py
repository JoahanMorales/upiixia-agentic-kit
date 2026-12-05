#!/usr/bin/env python3
"""UAK-210: a conflict between a task's branch and the base that lies only in Markdown files where the task holds rows
(`PATH#row:KEY`, `PATH#new:row:KEY`, UAK-209) is joined by the gate: in its own clone it builds each such file from the
base, puts the task's rows as reviewed in place of the rows it holds, and the rows it adds after the last row of the
same table in the base (after the row they followed in the task's branch, when that row is still there). The result is
proved before it lands (every line outside the held rows is the base's, byte for byte; every held row is the reviewed
tip's; no row lost, none doubled; each held row under the header it has in the tip), then scope, smoke and Verify run
on it as on any merge. Anything else is today's refusal.

  two_tasks_adding_a_row_at_the_end_both_land     two tasks each add a row at the end of one table: both land through
                                                  the gate; CRLF; with a Generated: file in the same conflict
  neighbouring_rows_changed_by_two_tasks_both_land adjacent rows of two tasks; both tables; a row added in the middle;
                                                  the row it followed deleted on the base; a held row deleted
  a_conflict_outside_the_held_rows_is_refused     a non-row line in the conflict, a held row the base changed, the same
                                                  new KEY on the base, a block held too, another file, no final newline,
                                                  a lone CR, a hostile KEY: today's refusal, nothing resolved
  the_landed_file_is_base_plus_the_held_rows      the landed bytes exactly; every other path is the plain merge's
  no_row_is_lost_or_doubled                       the proof refuses a lost or doubled row whatever built it
  done_does_not_warn_for_rows_the_gate_joins      `uak done` says ROWS instead of UPSTREAM for such a file only
  the_record_names_the_joined_files               `Rows-Joined:`, the forge sentence, the human's commands
  a_task_without_rows_is_unchanged                no row held: the same output, no new git command

Why: two tasks that each add one row at the end of WHY.md (what almost every task of the kit does) conflict every
time, and each conflict cost a push, 30 to 60 minutes of CI, a hand-in and a review, as the generated files did before
UAK-203. Real Git and real `uak merge` (claims review mode) for the flows; the kinds through a harness that sources the
engine's libraries and calls the gate's own functions on a merge in a scratch repository; the builder and the proof of
lib/regions.py called directly. Standard library only. Run: python3 kit/.uak/tests/test_row_merge.py [--case NAME]."""
import argparse
import collections
import concurrent.futures
import importlib.util
import os
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.dont_write_bytecode = True  # no __pycache__ under kit/ (test_hack, test_review_merge, lib/regions.py)
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_hack import Failure, Runner, expect, resolve_binary  # noqa: E402
from test_review_merge import approve, judge  # noqa: E402

CLI = "docs/cli.md"
GEN = "gen/known.txt"
GEN_CMD = "bash gen/make.sh"
GEN_MAKE = "set -eu\ngrep '^| `' docs/cli.md | LC_ALL=C sort > gen/known.txt\n"
PR = "https://github.com/org/repo/pull/1"
REFUSAL = "Conflict with current base; a human must resolve and request a new review"
PLAIN_OUT = ["MERGE_HUMAN HACK-001 | " + REFUSAL,
             "HUMAN: review the reason; if the PR is fine, merge %s on the forge, then record it: an agent runs bash .uak/bin/uak integrate HACK-001 when the merged commit has an approval; "
             'otherwise a human records it: UAK_HUMAN=NAME UAK_AGENT= bash .uak/bin/uak integrate HACK-001 --reason "…"' % PR]
NOTE = ("NOTE HACK-001: the gate joined the rows of %s after a conflict with main, so the forge may still show the pull "
        "request as conflicting although the merge is in main." % CLI)
HINT = ("HUMAN: %s conflicts with main only in rows: git fetch origin && git merge --no-edit origin/main; keep both sides' "
        "rows in %s; git add %s && git commit --no-edit" % (CLI, CLI, CLI))
ROWS_SAID = ("ROWS: %s changed on main too, in rows HACK-001 does not hold: the merge gate joins them when it merges; "
             "nothing to fix." % CLI)
NEW_GIT = ("worktree", "commit-tree", "update-index", "checkout-index", "ls-files -u", "merge-file")
PROJECT = ("# Fixture\nMode: sprint\nAutonomy: yes\nAuto-Merge: yes\nBacklog-Approved: yes\nBacklog-Proposed-Epoch: 1000000\n"
           "Freeze-Epoch: 9999999\nReview-Mode: claims\nEvents-Per-Session: 100000\nCheckpoint-Percent: 60\n"
           "Merge-Lease-Seconds: 1800\nMerge-Wait-Seconds: 600\n")

# The file both tasks share: two tables; `claim` and `done` have a row in each (rows 5, 13 and 6, 14), `wait` one (7).
HEAD1, DELIM1 = "| Command | What |\n", "|---|---|\n"
CLAIM1, DONE1, WAIT = "| `claim` | claims a task |\n", "| `done` | hands it in |\n", "| `wait` | waits |\n"
CLAIM2, DONE2 = "| `claim ID` | one |\n", "| `done ID` | two |\n"
DOC = ("# CLI\n\n" + HEAD1 + DELIM1 + CLAIM1 + DONE1 + WAIT + "\n## Usage\n\n| Usage | Notes |\n| --- | --- |\n" + CLAIM2 + DONE2 +
       "\nEnd.\n")
ALPHA = "| `alpha` | added by HACK-001 |\n"
BETA = "| `beta` | added by HACK-002 |\n"
CLAIM1X = "| `claim` | claims a task, ready-claim |\n"
DONE1X = "| `done` | hands it in, ready-done |\n"
CLAIM2X = "| `claim ID` | one, ready-claim |\n"
DONE2X = "| `done ID` | two, ready-done |\n"
BLOCK = "<!-- uak-region:begin intro -->\nIntro.\n<!-- uak-region:end intro -->\n\n"


def sub(text, *pairs):
    """text with each (old, new) replaced once; old must be there exactly once (a fixture typo fails loudly)."""
    for old, new in pairs:
        if text.count(old) != 1:
            raise Failure("fixture: %r occurs %d times" % (old, text.count(old)))
        text = text.replace(old, new)
    return text


def crlf(text):
    return text.replace("\n", "\r\n")


HARNESS = r'''# $1 the engine's .uak/bin, $2 a repository at the base tip (the gate's clone), $3 the base tip, $4 the task tip,
# $5 a temp dir (TXROOT), $6 TX (claims/ of the other live tasks: none), $7 a backlog with HACK-001's Paths,
# $8 plain|lose|double. What rm_prepare_candidate does: merge --no-ff --no-commit, then the conflict resolution
# (rm_row_conflict, which also hands generated files to rm_generated_conflict), then the scope check on the result.
# lose|double: the builder's output (regions.py rowjoin --out FILE) is damaged before the gate stages and proves it, as
# a bug in the builder would: a base row dropped, or the task's row written twice.
UAK_BIN=$1
for l in lib/core.sh uak-coordination lib/config.sh lib/backlog.sh lib/review-merge.sh lib/hints.sh; do . "$UAK_BIN/$l" || exit 9; done
RM_BUILD=$2 RM_BASE_TIP=$3 RM_REVIEWED_TIP=$4 TXROOT=$5 TX=$6 BACKLOG=$7 RECORD=$5/no-record ROOT=$2 ID=HACK-001 BASE=main NOW=1
RM_GATE_PATH=$PATH RM_MAIN=$5 RM_GATE_PORT=9999 RM_REGEN= RM_REGENERATED= RM_GEN_HINT= RM_ROWS_JOINED= RM_ROW_HINT=
: > "$TXROOT/merge-generated"
git -C "$RM_BUILD" show "$RM_BASE_TIP:.uak/PROJECT.md" > "$TXROOT/merge-engine-project" 2>/dev/null || : > "$TXROOT/merge-engine-project"
if [ "$8" != plain ] && typeset -f regions_py > /dev/null 2>&1; then
  eval "rows_orig_$(typeset -f regions_py)"
  regions_py() {
    local a o= want=no rc=0
    for a in "$@"; do if [ "$want" = yes ]; then o=$a; want=no; fi; [ "$a" != --out ] || want=yes; done
    rows_orig_regions_py "$@" || rc=$?
    # overwrite: a builder that does not see a held row the base changed (it refused) writes the tip's row over it.
    if [ "$1" = rowjoin ] && [ "$ROWS_DAMAGE" = overwrite ] && [ "$rc" -ne 0 ] && [ -n "$o" ]; then
      git -C "$RM_BUILD" show "$RM_BASE_TIP:docs/cli.md" |
        awk 'index($0, "| `claim` | claims it") == 1 { print "| `claim` | claims a task, ready-claim |"; next } { print }' > "$o" && rc=0
      printf '%s\n' overwrite >> "$TXROOT/damaged"
    fi
    if [ "$1" = rowjoin ] && [ -n "$o" ] && [ -f "$o" ]; then
      case "$ROWS_DAMAGE" in
        lose) awk 'index($0, "| `wait`") == 1 && !d { d = 1; next } { print }' "$o" > "$o.damaged";;
        double) awk '{ print } index($0, "| `alpha`") == 1 && !d { print; d = 1 }' "$o" > "$o.damaged";;
      esac
      [ ! -f "$o.damaged" ] || { mv "$o.damaged" "$o"; printf '%s\n' "$ROWS_DAMAGE" >> "$TXROOT/damaged"; }
    fi
    return "$rc"
  }
  ROWS_DAMAGE=$8
fi
if git -C "$RM_BUILD" merge --no-ff --no-commit "$RM_REVIEWED_TIP" > "$TXROOT/merge.log" 2>&1; then echo "VERDICT CLEAN"
elif rm_row_conflict; then echo "VERDICT RESOLVED"; else echo "VERDICT REFUSED"; fi
printf 'UNMERGED %s\n' "$(git -C "$RM_BUILD" ls-files -u | wc -l | tr -d ' ')"
printf 'DOCUNMERGED %s\n' "$(git -C "$RM_BUILD" ls-files -u -- docs/cli.md | wc -l | tr -d ' ')"
printf 'JOINED %s\n' "$RM_ROWS_JOINED"
printf 'REGEN %s\n' "${RM_REGEN:-no}"
[ -z "$RM_ROW_HINT" ] || printf '%s\n' "$RM_ROW_HINT" | sed 's/^/ROWHINT /'
printf 'BLOB %s\n' "$(git -C "$RM_BUILD" rev-parse -q --verify ":docs/cli.md" 2>/dev/null)"
git -C "$RM_BUILD" diff --quiet -- docs/cli.md && echo "DIRTY no" || echo "DIRTY yes"
[ ! -f "$TXROOT/damaged" ] || sort -u "$TXROOT/damaged" | sed 's/^/DAMAGED /'
if [ -z "$(git -C "$RM_BUILD" ls-files -u)" ]; then
  if rm_gate_scope; then echo "SCOPE OK"; else echo "SCOPE OUT: $RM_REASON"; fi
fi
'''

_lock = threading.Lock()
_results = {}
_mod = {}


# ---------------------------------------------------------------- helpers

def write(repo, rel, data):
    target = repo / rel
    if target.is_symlink():
        raise Failure("refusing to write through a symlink: %s" % target)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data if isinstance(data, bytes) else data.encode("utf-8"))


def regions_module(r):
    with _lock:
        if "m" not in _mod:
            spec = importlib.util.spec_from_file_location("uak_regions_rows", r.package / ".uak/bin/lib/regions.py")
            m = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(m)
            _mod["m"] = m
    return _mod["m"]


def api(r, name):
    """A function the builder or the proof of lib/regions.py must provide; missing is a failed assertion."""
    m = regions_module(r)
    expect(callable(getattr(m, name, None)), "lib/regions.py has no %s()" % name)
    return getattr(m, name)


def harness(r):
    h = r.scratch / "row-merge-harness.sh"
    with _lock:
        if not h.exists():
            h.write_text(HARNESS, encoding="utf-8", newline="\n")
    return h


def blob_bytes(r, repo, sha):
    return subprocess.run([r.git, "cat-file", "blob", sha], cwd=str(repo), stdout=subprocess.PIPE, env=r.env).stdout


def kind(r, name, paths, base, tip, moved, mode="plain"):
    """A scratch repository: base (the merge base), the task's commit on a branch, the base's own later commit; the harness
    merges the task's tip into the base tip with HACK-001's Paths. base/tip/moved: path -> text|bytes|None (delete)."""
    d = r.scratch / ("kind-" + name)
    repo, tmp, tx = d / "repo", d / "tmp", d / "tx"
    repo.mkdir(parents=True)
    tmp.mkdir()
    (tx / "claims").mkdir(parents=True)

    def commit(changes, message):
        for rel, data in changes.items():
            if data is None:
                r.g(repo, "rm", "-q", "--", rel)
            else:
                write(repo, rel, data)
        r.g(repo, "add", "-A")
        r.g(repo, "-c", "user.name=fixture", "-c", "user.email=fixture@example.test", "commit", "-q", "--allow-empty", "-m", message)
        return r.g(repo, "rev-parse", "HEAD").stdout.strip()

    r.g(repo, "init", "-q")
    r.g(repo, "config", "user.name", "gate")
    r.g(repo, "config", "user.email", "gate@example.test")
    r.g(repo, "symbolic-ref", "HEAD", "refs/heads/main")
    commit(dict({"README.md": "fixture\n", "src/c.txt": "c\n"}, **base), "base")
    r.g(repo, "checkout", "-q", "-b", "task")
    tip_sha = commit(tip, "task")
    r.g(repo, "checkout", "-q", "-f", "main")
    base_sha = commit(moved, "moved")
    r.g(repo, "checkout", "-q", "--detach", base_sha)
    backlog = d / "TASKS.md"
    backlog.write_text("# TASKS\n\n## HACK-001 — a task\n\n- **Priority:** P0\n- **Paths:** %s\n- **Depends on:** None\n"
                       "- **Verify:** true\n" % paths, encoding="utf-8")
    out = r.run([r.bash, harness(r).as_posix(), (r.package / ".uak" / "bin").as_posix(), repo.as_posix(), base_sha, tip_sha,
                 tmp.as_posix(), tx.as_posix(), backlog.as_posix(), mode], cwd=d, allowed=None, timeout=300)
    res = {}
    for line in out.stdout.splitlines():
        key, _, rest = line.partition(" ")
        res.setdefault(key, []).append(rest)
    expect(out.returncode == 0 and "VERDICT" in res and "BLOB" in res,
           "%s: the harness ran: %s" % (name, (out.stdout + out.stderr)[-1500:]))
    res["repo"], res["dir"] = repo, d
    sha = one(res, "BLOB")
    res["bytes"] = blob_bytes(r, repo, sha) if sha else None
    return res


def one(res, key):
    return (res.get(key) or [""])[0]


def lands(r, name, paths, base, tip, moved, want, joined=CLI):
    """A kind the gate joins: resolved, the joined bytes exactly, staged and in the work tree, recorded, in scope."""
    res = kind(r, name, paths, base, tip, moved)
    expect(one(res, "VERDICT") == "RESOLVED", "%s: the gate joins the rows: %s" % (name, {k: v for k, v in res.items() if k != "bytes"}))
    want_b = want if isinstance(want, bytes) else want.encode("utf-8")
    expect(res["bytes"] == want_b, "%s: the joined file:\nwant %r\ngot  %r" % (name, want_b, res["bytes"]))
    expect(one(res, "UNMERGED") == "0" and one(res, "DIRTY") == "no", "%s: nothing left unmerged, work tree = index: %s" % (name, res))
    expect(one(res, "JOINED") == joined, "%s: RM_ROWS_JOINED names the file: %r" % (name, one(res, "JOINED")))
    expect(one(res, "SCOPE") == "OK", "%s: the joined result passes the scope and region check: %s" % (name, res.get("SCOPE")))
    return res


def refused(r, name, paths, base, tip, moved, hint=False, mode="plain"):
    """A kind the gate does not join: today's refusal, the Markdown file still unmerged (nothing staged for it)."""
    res = kind(r, name, paths, base, tip, moved, mode=mode)
    expect(one(res, "VERDICT") == "REFUSED", "%s: refused: %s" % (name, {k: v for k, v in res.items() if k != "bytes"}))
    expect(int(one(res, "DOCUNMERGED") or 0) > 0, "%s: %s is left unmerged, as Git left it: %s" % (name, CLI, res.get("DOCUNMERGED")))
    expect(not one(res, "JOINED"), "%s: nothing recorded as joined: %r" % (name, one(res, "JOINED")))
    if hint:
        expect(res.get("ROWHINT") == [CLI], "%s: the rows the gate could join are named for the human's hint: %s" % (name, res.get("ROWHINT")))
    else:
        expect("ROWHINT" not in res, "%s: no rows hint: %s" % (name, res.get("ROWHINT")))
    return res


def rows_of(text):
    """Every line of a Markdown file that starts with a pipe (the fixture's tables), as a Counter of the raw lines."""
    return collections.Counter(l for l in text.splitlines(True) if l.startswith("|"))


# ---------------------------------------------------------------- the whole gate (real uak done and uak merge)

def uak(r, f, index, *args, now, env=None):
    e = {"UAK_AGENT": "agent-%d" % (index + 1), "UAK_NOW": str(now), "UAK_REMOTE": "origin", "UAK_HUMAN": ""}
    e.update(env or {})
    return r.run([r.bash, ".uak/bin/uak", *map(str, args)], cwd=f.worktrees[index], env=e, allowed=None, timeout=400)


def git_trace(r, name):
    log = r.scratch / ("git-" + name + ".log")
    return {"GIT_TRACE": log.as_posix()}, log


def git_cmds(log):
    if not log.exists():
        return []
    key = "trace: built-in: git "
    return [l.split(key, 1)[1] for l in log.read_text(encoding="utf-8", errors="replace").splitlines() if key in l]


def new_git(cmds):
    return [l for l in cmds if l.startswith(NEW_GIT) or (l.startswith("hash-object") and " -w" in " " + l)]


def gen_text(doc):
    return "".join(sorted(l for l in doc.splitlines(True) if l.startswith("| `")))


def board(r, name, paths, verify, generated=False, files=None):
    f = r.fixture("rm-" + name, paths=paths, count=2)
    tasks = (f.seed / ".uak/TASKS.md").read_text(encoding="utf-8").split("## ")
    for i, part in enumerate(tasks):
        for t, word in verify.items():
            if part.startswith(t):
                tasks[i] = part.replace(".uak/bin/smoke --package-only", "grep -q %s %s" % (word, CLI))
    (f.seed / ".uak/TASKS.md").write_text("## ".join(tasks), encoding="utf-8")
    (f.seed / ".uak/PROJECT.md").write_text(PROJECT + ("Generated: %s = %s\n" % (GEN, GEN_CMD) if generated else ""), encoding="utf-8")
    (f.seed / ".uak/bin/smoke").write_text(
        "#!/usr/bin/env bash\nset -eu\ncd \"$(dirname \"$0\")/../..\"\nbash -n .uak/bin/uak\n"
        "[ -f .uak/bin/smoke-project ] || { echo PRODUCT_UNVERIFIED; exit 2; }\nbash .uak/bin/smoke-project\necho FIXTURE_PRODUCT_PASS\n",
        encoding="utf-8")
    (f.seed / ".uak/bin/smoke-project").write_text("#!/usr/bin/env bash\nset -eu\n[ ! -f .red-product-gate ]\n", encoding="utf-8")
    seed_files = {CLI: DOC, "src/one.txt": "seed\n", "gen/make.sh": GEN_MAKE}
    if generated:
        seed_files[GEN] = gen_text(DOC)
    seed_files.update(files or {})
    for rel, text in seed_files.items():
        write(f.seed, rel, text)
    r.g(f.seed, "add", "-A")
    r.g(f.seed, "commit", "-m", "Configure the fixture")
    r.g(f.seed, "push", "origin", "main")
    for wt in f.worktrees:
        r.g(wt, "fetch", "origin", "main")
        r.g(wt, "merge", "-q", "--ff-only", "origin/main")
    f.generated = generated
    judge(f)
    return f


def ship(r, f, index, task, files, now):
    """claim, write the files (and the generated file), commit, push, done, approved by the registered judge."""
    out = uak(r, f, index, "claim", task, "--branch", f.branches[index], "--worktree", f.worktrees[index].as_posix(),
              "--next", "Implement it", now=now)
    expect(out.returncode == 0, "claim %s: %s" % (task, out.stdout + out.stderr))
    wt = f.worktrees[index]
    for rel, text in files.items():
        write(wt, rel, text)
    if f.generated:
        write(wt, GEN, gen_text(files[CLI]))
    r.g(wt, "add", "-A")
    r.g(wt, "commit", "-m", "Implement " + task)
    r.g(wt, "push", "origin", f.branches[index])
    tip = r.g(wt, "rev-parse", "HEAD").stdout.strip()
    done = uak(r, f, index, "done", task, "--pr", PR, "--evidence", "Fixture acceptance", now=now + 10)
    expect(done.returncode == 0, "done %s: %s" % (task, done.stdout + done.stderr))
    approve(f, task, tip, now=now + 11)
    return tip, done


def land_on_main(r, f, files):
    """The base moves without the gate (a direct push, or a task that landed elsewhere)."""
    for rel, text in files.items():
        write(f.seed, rel, text)
    r.g(f.seed, "add", "-A")
    r.g(f.seed, "commit", "-m", "Main moved")
    r.g(f.seed, "push", "origin", "main")


END_PATHS = {"HACK-001": CLI + "#new:row:alpha", "HACK-002": CLI + "#new:row:beta"}
SCENES = {
    # name: (paths, verify words, generated, HACK-002 lands through the gate first: its files | None, main moves: files, HACK-001's files)
    "end": (END_PATHS, {"HACK-001": "alpha", "HACK-002": "beta"}, False,
            {CLI: sub(DOC, (WAIT, WAIT + BETA))}, None, {CLI: sub(DOC, (WAIT, WAIT + ALPHA))}),
    "gen": (END_PATHS, {"HACK-001": "alpha", "HACK-002": "beta"}, True,
            {CLI: sub(DOC, (WAIT, WAIT + BETA))}, None, {CLI: sub(DOC, (WAIT, WAIT + ALPHA))}),
    "neighbours": ({"HACK-001": CLI + "#row:claim", "HACK-002": CLI + "#row:done"}, {"HACK-001": "ready-claim", "HACK-002": "ready-done"},
                   False, {CLI: sub(DOC, (DONE1, DONE1X))}, None, {CLI: sub(DOC, (CLAIM1, CLAIM1X))}),
    "outside": ({"HACK-001": CLI + "#row:claim", "HACK-002": "src/two.txt"}, {"HACK-001": "ready-claim"}, False,
                None, {CLI: sub(DOC, (DELIM1, "|:---|---|\n"))}, {CLI: sub(DOC, (CLAIM1, CLAIM1X))}),
    "mixed": ({"HACK-001": CLI + "#new:row:alpha, src/one.txt", "HACK-002": "src/two.txt"}, {"HACK-001": "alpha"}, False,
              None, {CLI: sub(DOC, (WAIT, WAIT + BETA)), "src/one.txt": "main's edit\n"},
              {CLI: sub(DOC, (WAIT, WAIT + ALPHA)), "src/one.txt": "HACK-001's edit\n"}),
    "plain": ({"HACK-001": CLI, "HACK-002": "src/two.txt"}, {"HACK-001": "alpha"}, False,
              None, {CLI: sub(DOC, (WAIT, WAIT + BETA))}, {CLI: sub(DOC, (WAIT, WAIT + ALPHA))}),
}


def run_scene(r, name):
    paths, verify, generated, first, moved, mine = SCENES[name]
    f = board(r, name, paths, verify, generated)
    res = {"f": f}
    if first is not None:
        tip2, _ = ship(r, f, 1, "HACK-002", first, 1000000)
        shim, log = git_trace(r, name + "-happy")
        res["happy"] = uak(r, f, 1, "merge", "HACK-002", now=1000030, env=shim)
        res["happy_git"] = git_cmds(log)
        expect(res["happy"].returncode == 0 and "INTEGRATED" in res["happy"].stdout,
               "%s: HACK-002 lands first (no conflict): %s" % (name, res["happy"].stdout + res["happy"].stderr))
    else:
        land_on_main(r, f, moved)
    for wt in f.worktrees:
        r.g(wt, "fetch", "origin", "main")
    res["main_before"] = r.g(f.remote, "rev-parse", "main").stdout.strip()
    res["base_doc"] = r.g(f.remote, "show", "main:" + CLI).stdout
    res["tip"], res["done"] = ship(r, f, 0, "HACK-001", mine, 1000040)
    shim, log = git_trace(r, name + "-merge")
    res["merge"] = uak(r, f, 0, "merge", "HACK-001", now=1000070, env=shim)
    res["merge_git"] = git_cmds(log)
    res["main_after"] = r.g(f.remote, "rev-parse", "main").stdout.strip()
    res["record"] = f.show("tasks/HACK-001.md")
    return res


def scene_result(name):
    res = _results.get(name)
    if res is None:
        raise Failure("the %s scene was not built" % name)
    if isinstance(res, Exception):
        raise Failure("the %s scene failed: %s" % (name, str(res)[:2500]))
    return res


def field(text, key):
    for line in text.splitlines():
        if line.startswith(key + ": "):
            return line[len(key) + 2:]
    return None


def landed(r, res, rel=CLI):
    return r.g(res["f"].remote, "show", "%s:%s" % (res["main_after"], rel)).stdout


def merged_through_gate(r, name):
    res = scene_result(name)
    out = res["merge"]
    expect(out.returncode == 0 and "OK merge HACK-001 | INTEGRATED" in out.stdout,
           "%s: HACK-001 lands through the gate: %s" % (name, out.stdout + out.stderr))
    parents = r.g(res["f"].remote, "rev-list", "--parents", "-n", "1", res["main_after"]).stdout.split()[1:]
    expect(parents == [res["main_before"], res["tip"]], "%s: the landed commit merges the base tip and the reviewed tip: %s" % (name, parents))
    return res


def refused_at_gate(name):
    res = scene_result(name)
    out = res["merge"]
    lines = out.stdout.splitlines()
    expect(out.returncode == 3 and lines and lines[0] == PLAIN_OUT[0], "%s: today's refusal: %s" % (name, out.stdout + out.stderr))
    expect(res["main_after"] == res["main_before"], "%s: the base did not move" % name)
    expect(field(res["record"], "Rows-Joined") is None, "%s: nothing recorded as joined" % name)
    return res


# ---------------------------------------------------------------- the named tests

def two_tasks_adding_a_row_at_the_end_both_land(r):
    res = merged_through_gate(r, "end")
    want = sub(DOC, (WAIT, WAIT + BETA + ALPHA))
    expect(landed(r, res) == want, "end: base's row, then the task's, after the last row of the table: %r" % landed(r, res))
    gen = merged_through_gate(r, "gen")
    expect(landed(r, gen) == want, "gen: the rows joined: %r" % landed(r, gen))
    expect(landed(r, gen, GEN) == gen_text(want), "gen: the generated file is the base's command run on the joined file: %r" % landed(r, gen, GEN))
    expect(field(gen["record"], "Regenerated") == GEN and field(gen["record"], "Rows-Joined") == CLI,
           "gen: the record names both: %r / %r" % (field(gen["record"], "Regenerated"), field(gen["record"], "Rows-Joined")))
    base = {CLI: DOC}
    lands(r, "end", CLI + "#new:row:alpha", base, {CLI: sub(DOC, (WAIT, WAIT + ALPHA))}, {CLI: sub(DOC, (WAIT, WAIT + BETA))}, want)
    lands(r, "end-crlf", CLI + "#new:row:alpha", {CLI: crlf(DOC).encode()}, {CLI: crlf(sub(DOC, (WAIT, WAIT + ALPHA))).encode()},
          {CLI: crlf(sub(DOC, (WAIT, WAIT + BETA))).encode()}, crlf(want).encode())
    # Two rows added together stay together and in their order.
    two = ALPHA + "| `alpha2` | also HACK-001 |\n"
    lands(r, "end-two-rows", CLI + "#new:row:alpha,#new:row:alpha2", base, {CLI: sub(DOC, (WAIT, WAIT + two))},
          {CLI: sub(DOC, (WAIT, WAIT + BETA))}, sub(DOC, (WAIT, WAIT + BETA + two)))
    g = {".uak/PROJECT.md": "# Project\nGenerated: %s = %s\n" % (GEN, GEN_CMD), "gen/make.sh": GEN_MAKE}
    res_g = kind(r, "end-gen", CLI + "#new:row:alpha", dict(g, **{CLI: DOC, GEN: gen_text(DOC)}),
                 {CLI: sub(DOC, (WAIT, WAIT + ALPHA)), GEN: gen_text(sub(DOC, (WAIT, WAIT + ALPHA)))},
                 {CLI: sub(DOC, (WAIT, WAIT + BETA)), GEN: gen_text(sub(DOC, (WAIT, WAIT + BETA)))})
    expect(one(res_g, "VERDICT") == "RESOLVED" and one(res_g, "REGEN") == "yes" and one(res_g, "JOINED") == CLI,
           "rows and a generated file in one conflict: both resolved: %s" % {k: v for k, v in res_g.items() if k != "bytes"})
    expect(res_g["bytes"] == want.encode(), "end-gen: the joined file: %r" % res_g["bytes"])
    return "both land; CRLF, two rows, with a generated file"


def neighbouring_rows_changed_by_two_tasks_both_land(r):
    res = merged_through_gate(r, "neighbours")
    want = sub(DOC, (CLAIM1, CLAIM1X), (DONE1, DONE1X))
    expect(landed(r, res) == want, "neighbours: both rows changed: %r" % landed(r, res))
    base = {CLI: DOC}
    lands(r, "neighbours", CLI + "#row:claim", base, {CLI: sub(DOC, (CLAIM1, CLAIM1X))}, {CLI: sub(DOC, (DONE1, DONE1X))}, want)
    lands(r, "both-tables", CLI + "#row:claim", base, {CLI: sub(DOC, (CLAIM1, CLAIM1X), (CLAIM2, CLAIM2X))},
          {CLI: sub(DOC, (DONE1, DONE1X), (DONE2, DONE2X))}, sub(DOC, (CLAIM1, CLAIM1X), (CLAIM2, CLAIM2X), (DONE1, DONE1X), (DONE2, DONE2X)))
    # A row added in the middle goes after the row it followed in the task's branch.
    lands(r, "middle", CLI + "#new:row:alpha", base, {CLI: sub(DOC, (CLAIM1, CLAIM1 + ALPHA))}, {CLI: sub(DOC, (DONE1, DONE1X))},
          sub(DOC, (CLAIM1, CLAIM1 + ALPHA), (DONE1, DONE1X)))
    # The row it followed is gone on the base: after the last row of the same table.
    lands(r, "anchor-deleted", CLI + "#new:row:alpha", base, {CLI: sub(DOC, (DONE1, DONE1 + ALPHA))}, {CLI: sub(DOC, (DONE1, ""))},
          sub(DOC, (DONE1, ""), (WAIT, WAIT + ALPHA)))
    # A held row the task deletes is deleted; the base's neighbour stays.
    lands(r, "held-deleted", CLI + "#row:claim", base, {CLI: sub(DOC, (CLAIM1, ""))}, {CLI: sub(DOC, (DONE1, DONE1X))},
          sub(DOC, (CLAIM1, ""), (DONE1, DONE1X)))
    # The base adds a table elsewhere: kept as it is.
    extra = "\n## More\n\n| Key | Value |\n|---|---|\n| `zeta` | z |\n"
    lands(r, "table-added", CLI + "#row:claim", base, {CLI: sub(DOC, (CLAIM1, CLAIM1X))},
          {CLI: sub(DOC, (DONE1, DONE1X), ("End.\n", "End.\n" + extra))}, sub(DOC, (CLAIM1, CLAIM1X), (DONE1, DONE1X), ("End.\n", "End.\n" + extra)))
    return "neighbours, both tables, middle, anchor deleted, held row deleted, a table added"


def a_conflict_outside_the_held_rows_is_refused(r):
    # The control first: the same rows with no non-row line in the conflict land (so the refusals below are not a gate
    # that refuses everything).
    merged_through_gate(r, "neighbours")
    res = refused_at_gate("outside")
    expect(res["merge"].stdout.splitlines() == PLAIN_OUT, "outside: exactly today's two lines: %r" % res["merge"].stdout)
    base = {CLI: DOC}
    claim_x = {CLI: sub(DOC, (CLAIM1, CLAIM1X))}
    add_a = {CLI: sub(DOC, (WAIT, WAIT + ALPHA))}
    refused(r, "delimiter", CLI + "#row:claim", base, claim_x, {CLI: sub(DOC, (DELIM1, "|:---|---|\n"))})
    refused(r, "header", CLI + "#row:claim", base, claim_x, {CLI: sub(DOC, (HEAD1, "| Command | What | Since |\n"),
                                                                       (DELIM1, "|---|---|---|\n"), (DONE1, DONE1X))})
    refused(r, "text-line", CLI + "#new:row:alpha", base, add_a, {CLI: sub(DOC, (WAIT, WAIT + "Note.\n"))})
    refused(r, "base-same-row", CLI + "#row:claim", base, claim_x, {CLI: sub(DOC, (CLAIM1, "| `claim` | claims it |\n"))})
    refused(r, "base-held-row", CLI + "#row:claim", base, claim_x, {CLI: sub(DOC, (DONE1, DONE1X), (CLAIM2, CLAIM2X))})
    refused(r, "new-key-on-base", CLI + "#new:row:alpha", base, add_a, {CLI: sub(DOC, (WAIT, WAIT + "| `alpha` | added on main |\n"))})
    refused(r, "block-too", CLI + "#row:claim,#block:intro", {CLI: BLOCK + DOC}, {CLI: BLOCK + sub(DOC, (CLAIM1, CLAIM1X))},
            {CLI: BLOCK + sub(DOC, (DONE1, DONE1X))})
    refused(r, "other-file", CLI + "#new:row:alpha", dict(base, **{"src/c.txt": "c\n"}), dict(add_a, **{"src/c.txt": "c\nt\n"}),
            {CLI: sub(DOC, (WAIT, WAIT + BETA)), "src/c.txt": "c\nm\n"}, hint=True)
    tail = "# CLI\n\n" + HEAD1 + DELIM1 + CLAIM1 + WAIT.rstrip("\n")
    refused(r, "no-final-newline", CLI + "#new:row:alpha", {CLI: tail}, {CLI: tail + "\n" + ALPHA.rstrip("\n")},
            {CLI: tail + "\n" + BETA.rstrip("\n")})
    refused(r, "lone-cr", CLI + "#row:claim", base, claim_x, {CLI: sub(DOC, (DONE1, "| `done` | hands\rit in |\n"))})
    hostile = refused(r, "hostile-key", CLI + "#new:row:a$(touch${IFS}pwned)", base, add_a, {CLI: sub(DOC, (WAIT, WAIT + BETA))})
    expect(not any(p.name == "pwned" for p in hostile["dir"].rglob("*")), "hostile-key: nothing a KEY says is run")
    # The builder alone refuses the same kinds (no Git, no shell).
    row_join = api(r, "row_join")
    for name, specs, b, t in (("delimiter", ["row:claim"], sub(DOC, (DELIM1, "|:---|---|\n")), sub(DOC, (CLAIM1, CLAIM1X))),
                              ("base-held-row", ["row:claim"], sub(DOC, (DONE1, DONE1X), (CLAIM2, CLAIM2X)), sub(DOC, (CLAIM1, CLAIM1X))),
                              ("new-key-on-base", ["new:row:alpha"], sub(DOC, (WAIT, WAIT + "| `alpha` | x |\n")), sub(DOC, (WAIT, WAIT + ALPHA)))):
        got = row_join(CLI, DOC, b, t, specs)
        expect(isinstance(got, tuple) and len(got) == 2 and got[0] is None and got[1],
               "row_join %s: refused with a reason: %r" % (name, got))
    return "control lands; outside refused as today; 11 kinds refused, nothing resolved"


def the_landed_file_is_base_plus_the_held_rows(r):
    res = merged_through_gate(r, "end")
    f = res["f"]
    want = sub(DOC, (WAIT, WAIT + BETA + ALPHA)).encode("utf-8")
    got = subprocess.run([r.git, "cat-file", "blob", "%s:%s" % (res["main_after"], CLI)], cwd=str(f.remote), stdout=subprocess.PIPE,
                         env=r.env).stdout
    expect(got == want, "the landed bytes:\nwant %r\ngot  %r" % (want, got))
    # Every other path is exactly what a plain merge of the two gives; the Markdown file is its only conflict.
    plain = r.scratch / "rm-end-plain"
    r.g(r.scratch, "clone", "-q", "--no-checkout", f.remote.as_posix(), plain.as_posix())
    r.g(plain, "checkout", "-q", "--detach", res["main_before"])
    r.g(plain, "-c", "user.name=x", "-c", "user.email=x@example.test", "merge", "--no-ff", "--no-commit", res["tip"], allowed=None)
    stage0, unmerged = {}, set()
    for line in r.g(plain, "ls-files", "-s").stdout.splitlines():
        meta, path = line.split("\t", 1)
        mode, sha, st = meta.split()
        (unmerged.add(path) if st != "0" else stage0.__setitem__(path, (mode, sha)))
    expect(unmerged == {CLI}, "the plain merge conflicts only in %s: %s" % (CLI, sorted(unmerged)))
    tree = {}
    for line in r.g(f.remote, "ls-tree", "-r", res["main_after"]).stdout.splitlines():
        meta, path = line.split("\t", 1)
        mode, _, sha = meta.split()
        tree[path] = (mode, sha)
    entry = tree.pop(CLI)
    expect(tree == stage0, "every other path is the plain merge's: %s" % sorted(set(tree.items()) ^ set(stage0.items()))[:6])
    expect(entry[0] == "100644", "the joined file keeps mode 100644: %s" % entry[0])
    # The builder alone: base + the held rows, exactly.
    row_join = api(r, "row_join")
    cases = [
        ("end", ["new:row:alpha"], sub(DOC, (WAIT, WAIT + BETA)), sub(DOC, (WAIT, WAIT + ALPHA)), sub(DOC, (WAIT, WAIT + BETA + ALPHA))),
        ("neighbours", ["row:claim"], sub(DOC, (DONE1, DONE1X)), sub(DOC, (CLAIM1, CLAIM1X)), sub(DOC, (CLAIM1, CLAIM1X), (DONE1, DONE1X))),
        ("middle", ["new:row:alpha"], sub(DOC, (DONE1, DONE1X)), sub(DOC, (CLAIM1, CLAIM1 + ALPHA)), sub(DOC, (CLAIM1, CLAIM1 + ALPHA), (DONE1, DONE1X))),
        ("anchor-deleted", ["new:row:alpha"], sub(DOC, (DONE1, "")), sub(DOC, (DONE1, DONE1 + ALPHA)), sub(DOC, (DONE1, ""), (WAIT, WAIT + ALPHA))),
        ("crlf", ["new:row:alpha"], crlf(sub(DOC, (WAIT, WAIT + BETA))), crlf(sub(DOC, (WAIT, WAIT + ALPHA))), crlf(sub(DOC, (WAIT, WAIT + BETA + ALPHA)))),
        ("both-tables", ["row:claim"], sub(DOC, (DONE1, DONE1X), (DONE2, DONE2X)), sub(DOC, (CLAIM1, CLAIM1X), (CLAIM2, CLAIM2X)),
         sub(DOC, (CLAIM1, CLAIM1X), (CLAIM2, CLAIM2X), (DONE1, DONE1X), (DONE2, DONE2X))),
    ]
    for name, specs, b, t, w in cases:
        m = crlf(DOC) if name == "crlf" else DOC
        got = row_join(CLI, m, b, t, specs)
        expect(got == (w, None), "row_join %s:\nwant %r\ngot  %r" % (name, (w, None), got))
    return "landed bytes exact; every other path is the plain merge; row_join exact in %d kinds" % len(cases)


def no_row_is_lost_or_doubled(r):
    row_proof = api(r, "row_proof")
    base, tip = sub(DOC, (WAIT, WAIT + BETA)), sub(DOC, (WAIT, WAIT + ALPHA))
    good = sub(DOC, (WAIT, WAIT + BETA + ALPHA))
    specs = ["new:row:alpha"]
    expect(row_proof(CLI, base, tip, good, specs) == [], "the right result is proved: %r" % row_proof(CLI, base, tip, good, specs))
    bad = {
        "a base row lost": sub(DOC, (WAIT, WAIT + ALPHA)),
        "a base row lost (another)": sub(DOC, (WAIT, BETA + ALPHA)),
        "the held row lost": base,
        "a base row doubled": sub(DOC, (WAIT, WAIT + BETA + BETA + ALPHA)),
        "the held row doubled": sub(DOC, (WAIT, WAIT + BETA + ALPHA + ALPHA)),
        "the held row outside the table": sub(DOC, (WAIT, WAIT + BETA), ("End.\n", "End.\n" + ALPHA)),
        "the held row in another table": sub(DOC, (WAIT, WAIT + BETA), (DONE2, DONE2 + ALPHA)),
        "the held row as the tip did not write it": sub(DOC, (WAIT, WAIT + BETA + "| `alpha` | changed |\n")),
        "a line outside the rows changed": sub(good, ("End.\n", "End!\n")),
        "a CR added to a base row": sub(good, (BETA, BETA.replace("\n", "\r\n"))),
        "the final newline lost": good[:-1],
    }
    for name, text in bad.items():
        got = row_proof(CLI, base, tip, text, specs)
        expect(isinstance(got, list) and got, "row_proof refuses %s: %r" % (name, got))
    # Two held rows in another order than the tip's: every row is there once, so only the order says it.
    two, a2 = ["new:row:alpha", "new:row:alpha2"], "| `alpha2` | also HACK-001 |\n"
    expect(row_proof(CLI, base, sub(DOC, (WAIT, WAIT + ALPHA + a2)), sub(DOC, (WAIT, WAIT + BETA + a2 + ALPHA)), two),
           "row_proof refuses the held rows in another order than the tip's")
    n_specs = ["row:claim"]
    nb, nt = sub(DOC, (DONE1, DONE1X)), sub(DOC, (CLAIM1, CLAIM1X))
    expect(row_proof(CLI, nb, nt, sub(DOC, (CLAIM1, CLAIM1X), (DONE1, DONE1X)), n_specs) == [], "neighbours: proved")
    expect(row_proof(CLI, nb, nt, sub(DOC, (CLAIM1, CLAIM1X + CLAIM1X), (DONE1, DONE1X)), n_specs), "neighbours: a doubled held row refused")
    expect(row_proof(CLI, nb, nt, sub(DOC, (CLAIM1, CLAIM1X)), n_specs), "neighbours: the base's change lost, refused")
    # A held row the base changed: B and T alone cannot see it (the tip's row in place of the base's looks right), so the
    # gate's proof takes the merge base too and refuses it.
    held_b = sub(DOC, (CLAIM1, "| `claim` | claims it |\n"), (DONE1, DONE1X))
    over = sub(DOC, (CLAIM1, CLAIM1X), (DONE1, DONE1X))
    expect(row_proof(CLI, held_b, nt, over, n_specs) == [], "without the merge base the overwrite is invisible to the proof")
    expect(row_proof(CLI, held_b, nt, over, n_specs, mb_text=DOC), "with the merge base: a held row the base changed is refused")
    # The gate proves what it staged, not what it built: a builder that drops a base row or writes the task's row twice
    # (the harness damages regions.py rowjoin's output) is refused, nothing resolved.
    for mode in ("lose", "double"):
        res = refused(r, "damaged-" + mode, CLI + "#new:row:alpha", {CLI: DOC}, {CLI: tip}, {CLI: base}, mode=mode)
        expect(res.get("DAMAGED") == [mode], "damaged-%s: the builder's output was damaged (regions.py rowjoin --out FILE): %s" % (mode, res.get("DAMAGED")))
    # A builder that overwrites a held row the base changed: the gate's proof reads the merge base and refuses it.
    res = refused(r, "damaged-overwrite", CLI + "#row:claim", {CLI: DOC}, {CLI: sub(DOC, (CLAIM1, CLAIM1X))},
                  {CLI: sub(DOC, (CLAIM1, "| `claim` | claims it |\n"), (DONE1, DONE1X))}, mode="overwrite")
    expect(res.get("DAMAGED") == ["overwrite"], "damaged-overwrite: the builder wrote the tip's row over the base's: %s" % res.get("DAMAGED"))
    # On the real gate: the landed file has every row of the base and every row of the task, once.
    for name, extra in (("end", ALPHA), ("neighbours", None)):
        res = merged_through_gate(r, name)
        got = rows_of(landed(r, res))
        if extra:
            want = rows_of(res["base_doc"]) + collections.Counter([extra])
        else:
            want = rows_of(sub(DOC, (CLAIM1, CLAIM1X), (DONE1, DONE1X)))
        expect(got == want, "%s: rows landed: %s" % (name, sorted((got - want) + (want - got))))
    return "%d bad results refused by the proof; damaged builder output refused at the gate" % len(bad)


def done_does_not_warn_for_rows_the_gate_joins(r):
    text = scene_result("end")["done"].stdout
    expect("UPSTREAM: %s" % CLI not in text, "end: no UPSTREAM warning for rows the gate joins: " + text)
    expect(ROWS_SAID in text, "end: says the gate joins them: " + text)
    expect("Fix now, not at merge" not in text, "end: no 'Fix now' when nothing is left to fix: " + text)
    mixed = scene_result("mixed")["done"].stdout
    expect(ROWS_SAID in mixed and "UPSTREAM: src/one.txt changed on main too" in mixed and "Fix now, not at merge" in mixed,
           "mixed: the rows are joined, the other file keeps its warning and the fix: " + mixed)
    for name in ("outside", "plain"):
        t = scene_result(name)["done"].stdout
        expect("UPSTREAM: %s changed on main too" % CLI in t and "Fix now, not at merge" in t and "ROWS:" not in t,
               "%s: the warning stays (%s): %s" % (name, "a non-row line" if name == "outside" else "no row held", t))
    return "ROWS for joinable rows; UPSTREAM kept for a non-row line, another file and a task without rows"


def the_record_names_the_joined_files(r):
    res = merged_through_gate(r, "end")
    expect(field(res["record"], "Rows-Joined") == CLI, "Rows-Joined: in the record: " + res["record"])
    note = [l for l in res["merge"].stdout.splitlines() if "forge" in l]
    expect(note == [NOTE], "one sentence says the forge may still show the pull request as conflicting: %s" % note)
    happy = scene_result("end")["happy"]
    expect("forge" not in happy.stdout, "no NOTE on a merge with no conflict: " + happy.stdout)
    mixed = refused_at_gate("mixed")
    expect(HINT in mixed["merge"].stdout.splitlines(), "mixed: the human's commands for the rows: " + mixed["merge"].stdout)
    for name in ("outside", "plain"):
        expect(HINT not in scene_result(name)["merge"].stdout, "%s: no rows hint: %s" % (name, scene_result(name)["merge"].stdout))
    expect(field(scene_result("plain")["record"], "Rows-Joined") is None, "no record line without a join")
    return "Rows-Joined: %s; NOTE line; the human's commands" % CLI


def a_task_without_rows_is_unchanged(r):
    res = scene_result("plain")
    out = res["merge"]
    expect(out.returncode == 3 and out.stdout.splitlines() == PLAIN_OUT, "the same output as before UAK-210: %r" % out.stdout)
    expect(res["main_after"] == res["main_before"], "nothing landed")
    expect(field(res["record"], "Rows-Joined") is None, "no Rows-Joined line")
    added = new_git(res["merge_git"])
    expect(not added, "no new git command on the conflict of a task without rows: %s" % added)
    k = kind(r, "no-rows", CLI, {CLI: DOC}, {CLI: sub(DOC, (WAIT, WAIT + ALPHA))}, {CLI: sub(DOC, (WAIT, WAIT + BETA))})
    expect(one(k, "VERDICT") == "REFUSED" and "ROWHINT" not in k and not one(k, "JOINED") and one(k, "DOCUNMERGED") != "0",
           "the harness: a whole-file holder is refused, nothing resolved, no hint: %s" % {a: b for a, b in k.items() if a != "bytes"})
    # A file with no conflict: the happy path of a row task starts none of the commands a join uses.
    happy = scene_result("end")["happy_git"]
    expect(happy and not new_git(happy), "no conflict: no new git command: %s" % new_git(happy))
    return "same two lines, no new git command; the happy path of a row task unchanged"


TESTS = [two_tasks_adding_a_row_at_the_end_both_land, neighbouring_rows_changed_by_two_tasks_both_land,
         a_conflict_outside_the_held_rows_is_refused, the_landed_file_is_base_plus_the_held_rows, no_row_is_lost_or_doubled,
         done_does_not_warn_for_rows_the_gate_joins, the_record_names_the_joined_files, a_task_without_rows_is_unchanged]
NEEDS = {"two_tasks_adding_a_row_at_the_end_both_land": ("end", "gen"),
         "neighbouring_rows_changed_by_two_tasks_both_land": ("neighbours",),
         "a_conflict_outside_the_held_rows_is_refused": ("neighbours", "outside"),
         "the_landed_file_is_base_plus_the_held_rows": ("end",),
         "no_row_is_lost_or_doubled": ("end", "neighbours"),
         "done_does_not_warn_for_rows_the_gate_joins": ("end", "mixed", "outside", "plain"),
         "the_record_names_the_joined_files": ("end", "mixed", "outside", "plain"),
         "a_task_without_rows_is_unchanged": ("plain", "end")}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--case")
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args()
    tests = [t for t in TESTS if not args.case or t.__name__ == args.case]
    if not tests:
        print("no test named %s" % args.case)
        return 2
    scenes = sorted({s for t in tests for s in NEEDS[t.__name__]})
    with tempfile.TemporaryDirectory(prefix="uak-row-merge-") as tmp:
        r = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        harness(r)

        def build(name):
            started = time.monotonic()
            try:
                _results[name] = run_scene(r, name)
            except Exception as exc:  # noqa: BLE001
                _results[name] = exc
            return name, time.monotonic() - started

        def one_test(test):
            started = time.monotonic()
            try:
                return test.__name__, True, "%s, %.1fs" % (test(r), time.monotonic() - started)
            except Exception as exc:  # noqa: BLE001
                return test.__name__, False, str(exc)[:2500]

        with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as pool:
            for name, secs in pool.map(build, scenes):
                print("scene %s %.1fs" % (name, secs), flush=True)
            results = list(pool.map(one_test, tests))
    for name, ok, info in results:
        print(("PASS " if ok else "FAIL ") + name + " (" + info + ")")
    passed = sum(1 for _, ok, _ in results if ok)
    print("ROW_MERGE_RESULT %s passed=%d failed=%d" % ("PASS" if passed == len(results) else "FAIL", passed, len(results) - passed))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
