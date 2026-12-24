#!/usr/bin/env python3
"""UAK-229: the kit's promise for parallel work, proved the way a database proves a schedule serializable. Sixteen tasks
(and two that try to break the rule) whose `Paths` meet in every way the kit allows are claimed, built, handed in, reviewed and merged by four agents and two
reviewers as real `uak` processes, several at the same instant, on a repository of its own with a claims branch and a
local bare remote. The order is drawn from a seed that the test prints first. Whatever the order, the result must be one
that the tasks, done one after another, could have made:

  any_order_gives_what_one_after_another_gives  every task INTEGRATED once, none lost, none doubled; the base's files equal
                                                 what merging the same tasks one by one, in the order they were integrated,
                                                 makes on a fresh copy (built inside the test)
  no_line_outside_a_reserve_is_changed          each merge's diff, task by task, lies inside the task's `Paths`, read with
                                                 the kit's own region reader (lib/regions.py check)
  the_board_and_the_base_agree                  no task INTEGRATED whose change is not in the base, none in the base and
                                                 not INTEGRATED; no lock, claim or worktree left that blocks the next command
  a_killed_step_leaves_nothing_between          a claim, a `done` and a `merge` are SIGKILLed (the process group the test
                                                 started, by its PID) while the push to the remote is stalled by a hook of the
                                                 test's own remote (a dropped connection half way, 2026-12-01); the base and
                                                 the claims are either as before or fully moved, and the work goes on
  two_merges_at_once_write_the_base_once        two approved tasks, two `uak merge` released at the same instant: one wins,
                                                 the other waits or retries, both end INTEGRATED once
  the_checks_can_fail                           this test's own detectors, each run against a copy of the kit broken on purpose
                                                 in the way it must notice (an exact, asserted replacement in the copy: the
                                                 overlap check off, the gate's region check off, the merge lock off, the row
                                                 join broken, the merge dropping a line, the base and claims pushed in two
                                                 pushes; and each rule of the claim's overlap reading turned off one way and the
                                                 other: the directory, the whole file, the function, the row, the new block and
                                                 the different file) and each must say so: a check that cannot fail proves
                                                 nothing (UAK-229 first review, 2026-12-01: two of seven broken kits went
                                                 unnoticed; second review: the directory rule off went unnoticed). The output
                                                 ends with one line per way two reserves meet: its pairs, its rules off, caught

The tasks (HACK-001..014, 017, 018, every change one line with the task's ID, in its own region):
  001 whole work/src/whole_a.py          002 whole work/src/whole_b.sh        (two whole files that do not meet)
  003 funcs.py#fn_one + 011 (below)      004 funcs.py#fn_two                    (two functions of one file)
  005 consts.py#RATE   006 consts.py#LEVEL                                      (two constants of one file, UAK-222)
  007 table.md#row:alpha   008 table.md#row:beta                                (two adjacent rows of one table)
  009 notes.md#new:block:one   010 notes.md#new:block:two                       (two new blocks in one file)
  011 work/tools/ (a directory) + funcs.py#fn_one    overlaps 003 on the same function: one waits
  012 work/lib/other.py (a file outside it) + the whole of consts.py    overlaps 005 and 006: a whole file against regions
  013 table.md#new:row:delta   014 table.md#new:row:epsilon            (two rows added at the end of one table: the result
                                                 depends on the order they are merged, and the reference repeats that order)
  017 work/tools/keep.sh       a file under the directory 011 holds: one waits
  018 table.md#row:beta        the row 008 holds: one waits (both write on that row; the reference repeats their order)
  019 notes.md#new:block:one   the block 009 adds: claimed only by a self-check (done one after the other, the second
                               would not be new: there is no serial result)
Merges of 007+008 and of 013+014 are held back until both tasks of the pair are claimed, so that the second to merge always meets
a conflict the gate must join (the record says Rows-Joined, and the files must equal the one-by-one reference byte for byte).
A second phase of every seed, after the others, runs HACK-015 (holds consts.py#RATE and ALSO edits LEVEL) and HACK-016 (holds
table.md#row:gamma and ALSO appends to whole_a.py, a file it does not hold): `done` must refuse the first (and warns of the
second, as the kit does), a branch that gained the stray line after the approval must be refused by the merge with the kit's own
reason and leave the base alone, then the stray line is taken out and the task is integrated like the others.
Four identities (agent-1..4) claim and build; reviewer-1 and reviewer-2 (registered in the test's own project) approve a
task they did not write. A refused claim (an overlap, or one live task per identity) is retried later in the order, as an
agent does after `uak wait`; a `merge` that finds the queue busy is retried too.

The order: from the seed, every task gets an agent and a reviewer and its steps (claim, work, done, review, merge) are put
in one random order that keeps each task's steps and each agent's tasks in sequence; the order is cut into waves of two to
six steps that run at the same time (at most 8 processes), the waves one after another. Waves of their own hold the
kills: a claim, a `done` and two merges, each killed inside the Nth push (of the claims branch or the base) the step makes,
stalled by the remote's pre-receive hook: the test starts the process, waits until the hook says it is inside the push, and
sends SIGKILL to the process group it created (taskkill /T on Windows). Never a process found by name. The kit pushes the
base and the claims in ONE atomic push (lib/review-merge.sh, rm_coord_update: `git push --atomic ... claims ... main`) after one
queue push (two when the queue is not free): a claim makes 1 push, a `done` 1, a merge 2. N is drawn from the seed over those; the
second merge is killed in its LAST push, counted in a merge that ran alone, so that a kit that splits the push (base, then claims) is killed between them.

Run: python3 kit/.uak/tests/test_parallel_serial.py            the short set of seeds (always run by CI)
     python3 kit/.uak/tests/test_parallel_serial.py --long     the long set: twenty seeds (or UAK_PARALLEL_SERIAL=long)
     python3 kit/.uak/tests/test_parallel_serial.py --seed N   one seed, again, as it was drawn
     python3 kit/.uak/tests/test_parallel_serial.py --case NAME   one of the six names (the five of the plan and the_checks_can_fail)
     python3 kit/.uak/tests/test_parallel_serial.py --breakers free|queued|adopted   the two breakers alone, in a world of their
                                                 own: as the seeds run them (free), or with one of the two moments forced in which a
                                                 merge train rightly lands one breaker inside the other's refused merge (UAK-480)
On Windows the short set is smaller (the three tasks that meet on a function and on a directory, the kills, the two merges at
once, the self-checks that only claim; no breakers, no self-check that builds and merges) so that the file stays under 300 s
there; the result line and a NOTE say what it skips, and --long runs everything there too.
When a seed fails: the seed, the smallest order that still fails (tasks and steps dropped while it fails, a few tries),
and the commands that reproduce it are printed, and the run stops there. The result line says which set ran and how many
seeds (PARALLEL_SERIAL_RESULT PASS short seeds=N ...). Standard library only."""
import argparse
import collections
import concurrent.futures
import faulthandler
import importlib.util
import os
import random
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.dont_write_bytecode = True  # no __pycache__ under kit/ (test_hack, test_review_merge, lib/regions.py)
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_hack import Failure, Runner, expect, resolve_binary  # noqa: E402
from test_review_merge import actor  # noqa: E402

PR = "https://github.com/org/repo/pull/%d"
SHORT_SEEDS = (1,)
LONG_SEEDS = tuple(range(1, 21))
AGENTS = 4
REVIEWERS = ("reviewer-1", "reviewer-2")
MAX_PROCS = 8
LEASE = 600
PROJECT = ("# Parallel fixture\nMode: sprint\nAutonomy: yes\nAuto-Merge: yes\nBacklog-Approved: yes\n"
           "Backlog-Proposed-Epoch: 1000000\nFreeze-Epoch: 99999999\nReview-Mode: claims\nEvents-Per-Session: 100000\n"
           "Checkpoint-Percent: 60\nLease-Seconds: 100000\nReview-Lease-Seconds: 100000\n"
           "Merge-Lease-Seconds: %d\nMerge-Wait-Seconds: 25\n" % LEASE)
CLOCK0 = 1000000
ADOPT = 1200   # Merge-Adopt-Seconds, the kit's default (PROJECT above sets none): after it any agent may merge an approved task

# ---------------------------------------------------------------- the base and the twelve tasks

BASE = {
    "work/src/whole_a.py": "# whole file a\nVALUE_A = 1\n",
    "work/src/whole_b.sh": "#!/bin/sh\n# whole file b\necho b\n",
    "work/src/funcs.py": ("def fn_one():\n    first = 1\n    return first\n\n\n"
                          "def fn_two():\n    second = 2\n    return second\n"),
    "work/src/consts.py": '"""constants"""\n\nRATE = 1\n\n# the level\nLEVEL = 2\n',
    "work/docs/table.md": ("# Table\n\n| Key | Note |\n|---|---|\n| `alpha` | first |\n| `beta` | second |\n"
                           "| `gamma` | third |\n"),
    "work/docs/notes.md": ("# Notes\n\nIntro.\n\n<!-- anchor one -->\n\nMiddle text of the notes.\n\n"
                           "<!-- anchor two -->\n\nEnd.\n"),
    "work/tools/keep.sh": "#!/bin/sh\necho keep\n",
    "work/lib/other.py": "# other\nOTHER = 0\n",
}


def one_sub(text, old, new):
    if text.count(old) != 1:
        raise Failure("fixture: %r occurs %d times" % (old, text.count(old)))
    return text.replace(old, new)


def block(name, task):
    return "<!-- uak-region:begin %s -->\n%s wrote this block.\n<!-- uak-region:end %s -->\n" % (name, task, name)


def on_row(text, key, task):
    """The task's ID at the end of the row KEY of the table, whatever other tasks wrote on that row before (two tasks that
    hold one row run one after the other, in either order: the reference repeats that order)."""
    new, n = re.subn(r"(?m)^(\| `%s` \| .*?) \|$" % re.escape(key), r"\1 %s |" % task, text)
    if n != 1:
        raise Failure("fixture: the row %s occurs %d times" % (key, n))
    return new


# task -> (Paths, {file: change(text) -> text}); the change is one line (or one block) with the task's ID in its own region
TASKS = {
    "HACK-001": ("work/src/whole_a.py", {"work/src/whole_a.py": lambda t: t + "# HACK-001 was here\n"}),
    "HACK-002": ("work/src/whole_b.sh", {"work/src/whole_b.sh": lambda t: t + "# HACK-002 was here\n"}),
    "HACK-003": ("work/src/funcs.py#fn_one",
                 {"work/src/funcs.py": lambda t: one_sub(t, "    return first\n", "    return first  # HACK-003\n")}),
    "HACK-004": ("work/src/funcs.py#fn_two",
                 {"work/src/funcs.py": lambda t: one_sub(t, "    return second\n", "    return second  # HACK-004\n")}),
    "HACK-005": ("work/src/consts.py#RATE",
                 {"work/src/consts.py": lambda t: one_sub(t, "RATE = 1\n", "RATE = 1  # HACK-005\n")}),
    "HACK-006": ("work/src/consts.py#LEVEL",
                 {"work/src/consts.py": lambda t: one_sub(t, "LEVEL = 2\n", "LEVEL = 2  # HACK-006\n")}),
    "HACK-007": ("work/docs/table.md#row:alpha",
                 {"work/docs/table.md": lambda t: one_sub(t, "| `alpha` | first |\n", "| `alpha` | first HACK-007 |\n")}),
    "HACK-008": ("work/docs/table.md#row:beta",
                 {"work/docs/table.md": lambda t: on_row(t, "beta", "HACK-008")}),
    "HACK-009": ("work/docs/notes.md#new:block:one",
                 {"work/docs/notes.md": lambda t: one_sub(t, "<!-- anchor one -->\n", "<!-- anchor one -->\n" + block("one", "HACK-009"))}),
    "HACK-010": ("work/docs/notes.md#new:block:two",
                 {"work/docs/notes.md": lambda t: one_sub(t, "<!-- anchor two -->\n", "<!-- anchor two -->\n" + block("two", "HACK-010"))}),
    "HACK-011": ("work/tools/, work/src/funcs.py#fn_one",
                 {"work/tools/tool.sh": lambda t: "#!/bin/sh\n# HACK-011 added this file\necho eleven\n"}),
    "HACK-012": ("work/lib/other.py, work/src/consts.py",
                 {"work/lib/other.py": lambda t: one_sub(t, "OTHER = 0\n", "OTHER = 0  # HACK-012\n")}),
}
TASKS["HACK-013"] = ("work/docs/table.md#new:row:delta",
                     {"work/docs/table.md": lambda t: t + "| `delta` | fourth HACK-013 |\n"})
TASKS["HACK-014"] = ("work/docs/table.md#new:row:epsilon",
                     {"work/docs/table.md": lambda t: t + "| `epsilon` | fifth HACK-014 |\n"})
# A file under the directory HACK-011 holds (work/tools/): the second of the two to claim waits for the first (UAK-229 second
# review, 2026-12-01: no task held a path under a directory another held, and the kit's prefix test went untested).
TASKS["HACK-017"] = ("work/tools/keep.sh",
                     {"work/tools/keep.sh": lambda t: one_sub(t, "echo keep\n", "echo keep  # HACK-017\n")})
# The same row as HACK-008 (row:beta): two rows of one table that meet, so one waits.
TASKS["HACK-018"] = ("work/docs/table.md#row:beta",
                     {"work/docs/table.md": lambda t: on_row(t, "beta", "HACK-018")})
STRAY = {}
TASKS["HACK-015"] = ("work/src/consts.py#RATE",
                     {"work/src/consts.py": lambda t: re.sub(r"^(RATE = 1.*)$", r"\1  # HACK-015", t, flags=re.M)})
STRAY["HACK-015"] = {"work/src/consts.py": lambda t: re.sub(r"^(LEVEL = 2.*)$", r"\1  # STRAY-015", t, flags=re.M)}
TASKS["HACK-016"] = ("work/docs/table.md#row:gamma",
                     {"work/docs/table.md": lambda t: re.sub(r"^(\| `gamma` \| third.*) \|$", r"\1 HACK-016 |", t, flags=re.M)})
STRAY["HACK-016"] = {"work/src/whole_a.py": lambda t: t + "# STRAY-016\n"}
# Claimed only by a self-check, never run to the end: the same new block as HACK-009. Done one after the other, the second
# would be refused by `done` ("already has block:one in the base, so it is not new"), so there is no serial result to compare.
CLAIM_ONLY = ("HACK-019",)
TASKS["HACK-019"] = ("work/docs/notes.md#new:block:one",
                     {"work/docs/notes.md": lambda t: one_sub(t, "<!-- anchor one -->\n", "<!-- anchor one -->\n" + block("one", "HACK-019"))})
ALL_TASKS = tuple(t for t in TASKS if t not in STRAY and t not in CLAIM_ONLY)
BREAKERS = tuple(STRAY)   # the tasks that try to break the rule: a second phase of every seed, after the others
# Pairs whose merges must meet: each merge waits until the other task is claimed, so the second one to merge was cut from a
# base without the first one's lines and the gate has to join them (adjacent rows; two rows added at the end of one table).
JOIN_PAIRS = (("HACK-007", "HACK-008"), ("HACK-013", "HACK-014"))
# What the kit answers to a task whose branch also changes something outside its reserve (read from the kit, 2026-12-02):
# `done` refuses a line outside the regions (exit 3) but only WARNS of a file outside Paths (SCOPE?, exit 0); the merge
# refuses both (exit 3, MERGE_HUMAN, the task stays in REVIEW, the base does not move).
BREAK_EXPECT = {
    "HACK-015": {"done_code": 3, "done_text": "HACK-015 changes lines outside its regions",
                 "merge_text": "Change outside the regions of HACK-015"},
    "HACK-016": {"done_code": 0, "done_text": "Files outside the Paths of HACK-016:work/src/whole_a.py",
                 "merge_text": "Edits a file outside Paths: work/src/whole_a.py"},
}
# The pushes of one step that touch the claims branch or the base, read from the kit's remote hook (2026-12-02): a claim
# makes 1, a done 1, a merge 2 (the queue entry with the lock, UAK-445, then ONE atomic push of the claims and the base:
# lib/review-merge.sh rm_coord_update, `git push --atomic ... claims ... main`). A merge counts its own pushes at run time.
PUSHES = {"claim": 1, "done": 1, "merge": 2}


def verify_command(task):
    """The task's Verify: its own line is in the merged tree (run by the gate on the merge result)."""
    return "grep -rq %s work" % task


def apply_task(task, files):
    """The task's change on a dict of file texts (a copy comes back): what the agent writes, and what the reference repeats."""
    out = dict(files)
    for rel, change in TASKS[task][1].items():
        out[rel] = change(out.get(rel, ""))
    return out


def paths_of(task):
    """[(path, spec|None)] from the Paths line: a whole path or directory has no spec."""
    res = []
    for item in TASKS[task][0].split(","):
        item = item.strip()
        path, _, spec = item.partition("#")
        res.append((path, spec or None))
    return res


# ---------------------------------------------------------------- processes (the ones the test starts, and only those)

def kill_tree(proc):
    """SIGKILL of the process group the test made for this process (Windows: taskkill /T /F by its PID)."""
    if proc.poll() is not None:
        return False
    if os.name == "nt":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True)
    else:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except OSError:
            proc.kill()
    return True


class Proc:
    """A command started by the test: output to files, its own process group, so that it can be waited for or killed."""

    def __init__(self, r, command, cwd, env):
        effective = r.env.copy()
        effective.update(env or {})
        self.command = command
        self.out, self.err = tempfile.TemporaryFile(), tempfile.TemporaryFile()
        kw = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {"start_new_session": True}
        self.p = subprocess.Popen(command, cwd=cwd, env=effective, stdout=self.out, stderr=self.err, **kw)
        self.killed = False

    def kill(self):
        self.killed = kill_tree(self.p)
        return self.killed

    def finish(self, timeout=400):
        try:
            self.p.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            kill_tree(self.p)
            self.p.wait()
        self.out.seek(0)
        self.err.seek(0)
        self.stdout = self.out.read().decode("utf-8", "replace")
        self.stderr = self.err.read().decode("utf-8", "replace")
        self.out.close()
        self.err.close()
        self.code = self.p.returncode
        return self

    @property
    def text(self):
        return self.stdout + self.stderr


# ---------------------------------------------------------------- the world: one repository, one remote, four clones

HOOK = r'''#!/bin/sh
# pre-receive of the test's own remote. Every push is logged (the refs it updates, one line each, in `pushlog`: the test
# counts the pushes of a step). STALL (a file in the remote's directory) holds "WHAT N SECONDS": the Nth push that updates
# WHAT (claims, main, or any = either) waits SECONDS inside the hook, after writing INSIDE; the test kills the pusher
# meanwhile. Nothing else changes: with no STALL file it exits 0.
stall=$GIT_DIR/stall
refs=$(cat)
printf '%s\n' "$refs" | awk '{ printf "%s ", $3 } END { print "" }' >> "$GIT_DIR/pushlog"
# HOLD (a file in the remote's directory) holds a task's ID: the push that would publish that task's merge lock (the claims
# tip it brings has queue/merge-lock.md with "Task: ID") waits here, after writing HELD, until the test takes HOLD away
# (an event of the test; 150 s at most). Nothing else changes: with no HOLD file nothing is read.
hold=$GIT_DIR/hold
if [ -f "$hold" ]; then
  new=$(printf '%s\n' "$refs" | awk '$3 == "refs/heads/claims" { print $2 }')
  if [ -n "$new" ] && git cat-file -p "$new:queue/merge-lock.md" 2>/dev/null | grep -qx "Task: $(cat "$hold")"; then
    echo "$$" > "$GIT_DIR/held"
    n=0; while [ -f "$hold" ] && [ "$n" -lt 150 ]; do sleep 1; n=$((n + 1)); done
  fi
fi
[ -f "$stall" ] || exit 0
set -- $(cat "$stall")
what=$1; nth=$2; secs=$3
case "$what" in
  any) case "$refs" in *"refs/heads/claims"*|*"refs/heads/main"*) ;; *) exit 0;; esac;;
  *) case "$refs" in *"refs/heads/$what"*) ;; *) exit 0;; esac;;
esac
count=$(cat "$GIT_DIR/stall-count" 2>/dev/null || echo 0)
count=$((count + 1))
echo "$count" > "$GIT_DIR/stall-count"
[ "$count" -eq "$nth" ] || exit 0
echo "$$" > "$GIT_DIR/inside"
sleep "$secs"
exit 0
'''


class World:
    def __init__(self, r, name, tasks, breakers=()):
        self.r, self.tasks = r, list(tasks)
        self.clock = CLOCK0
        self.f = r.fixture(name, paths={t: TASKS[t][0] for t in self.tasks + list(breakers)}, count=AGENTS)
        f, seed = self.f, self.f.seed
        self.remote = f.remote
        text = (seed / ".uak/TASKS.md").read_text(encoding="utf-8")
        parts = text.split("## ")
        for i, part in enumerate(parts):
            for t in self.tasks + list(breakers):
                if part.startswith(t):
                    parts[i] = part.replace(".uak/bin/smoke --package-only", verify_command(t))
        (seed / ".uak/TASKS.md").write_text("## ".join(parts), encoding="utf-8")
        (seed / ".uak/PROJECT.md").write_text(PROJECT, encoding="utf-8")
        (seed / ".uak/bin/smoke").write_text(
            "#!/usr/bin/env bash\nset -eu\ncd \"$(dirname \"$0\")/../..\"\nbash -n .uak/bin/uak\n"
            "[ -f .uak/bin/smoke-project ] || { echo PRODUCT_UNVERIFIED; exit 2; }\nbash .uak/bin/smoke-project\n"
            "echo FIXTURE_PRODUCT_PASS\n", encoding="utf-8")
        (seed / ".uak/bin/smoke-project").write_text("#!/usr/bin/env bash\nset -eu\n[ ! -f .red-product-gate ]\n", encoding="utf-8")
        for rel, body in BASE.items():
            target = seed / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(body.encode("utf-8"))
        r.g(seed, "add", "-A")
        r.g(seed, "commit", "-m", "Configure the parallel fixture")
        r.g(seed, "push", "origin", "main")
        hook = self.remote / "hooks" / "pre-receive"
        hook.write_text(HOOK, encoding="utf-8", newline="\n")
        os.chmod(hook, 0o755)
        self.base_sha = r.g(self.remote, "rev-parse", "main").stdout.strip()
        for clone in f.clones:
            r.g(clone, "fetch", "origin")
        for reviewer in REVIEWERS:
            self.actor("human-registrar", "register-reviewer", reviewer, human=True)
        self.trees = {}  # task -> worktree

    def base_dir(self):
        return self.f.base

    # ---- identities and commands
    def agent(self, index):
        return "agent-%d" % (index + 1)

    def env(self, who, human=False):
        return {"UAK_AGENT": who, "UAK_NOW": str(self.clock), "UAK_REMOTE": "origin", "UAK_HUMAN": who if human else "",
                "UAK_REVIEW_MODE": "claims"}

    def actor(self, who, *args, human=False):
        out = self.r.run([self.r.bash, ".uak/bin/uak", *map(str, args)], cwd=self.f.clones[0], env=self.env(who, human),
                         allowed=None, timeout=300)
        if out.returncode:
            raise Failure("uak %s as %s: %s" % (" ".join(map(str, args)), who, out.stdout + out.stderr))
        return out

    def spawn(self, who, cwd, *args):
        return Proc(self.r, [self.r.bash, ".uak/bin/uak", *map(str, args)], cwd, self.env(who))

    def git(self, cwd, *args, allowed=(0,)):
        return self.r.g(cwd, *args, allowed=allowed)

    # ---- reading the remote
    def show(self, ref, path):
        out = self.r.g(self.remote, "show", "%s:%s" % (ref, path), allowed=None)
        return out.stdout if out.returncode == 0 else None

    def claims_files(self, prefix=""):
        out = self.r.g(self.remote, "ls-tree", "-r", "--name-only", "claims", "--", prefix, allowed=None)
        return out.stdout.splitlines() if out.returncode == 0 else []

    def head(self, ref):
        out = self.r.g(self.remote, "rev-parse", "-q", "--verify", ref, allowed=None)
        return out.stdout.strip()

    def state(self, task):
        text = self.show("claims", "tasks/%s.md" % task) or ""
        m = re.search(r"^State:\s*(\S+)", text, re.M)
        return m.group(1) if m else None

    def base_files(self):
        out = {}
        for rel in BASE:
            out[rel] = self.show("main", rel)
        for task in ALL_TASKS:
            for rel in TASKS[task][1]:
                if rel not in out:
                    out[rel] = self.show("main", rel)
        return out


# ---------------------------------------------------------------- what overlaps (the test's own reading of Paths, to judge the kit's refusals)

def specs_meet(a, b):
    """Two Paths items of one file: a whole file meets everything in it, equal regions meet, others do not."""
    return a is None or b is None or a == b


def paths_meet(pa, pb):
    for fa, sa in pa:
        for fb, sb in pb:
            da, db = fa.endswith("/"), fb.endswith("/")
            if da and (fb.startswith(fa) or fa == fb):
                return True
            if db and fa.startswith(fb):
                return True
            if fa == fb and not da and not db and specs_meet(sa, sb):
                return True
    return False


def overlap(a, b):
    return paths_meet(paths_of(a), paths_of(b))


# ---------------------------------------------------------------- the order

STEPS = ("claim", "work", "done", "review", "merge")


class Step:
    def __init__(self, task, kind):
        self.task, self.kind = task, kind
        self.not_before = 0       # wave number before which it is not tried again
        self.waits_for = set()    # tasks that must be INTEGRATED first (a refused claim: uak wait ID --for integrated)
        self.kill = None          # None, or [what (claims|main|any), nth push to stall (or "last"), seconds]
        self.tries = 0

    def __repr__(self):
        return "%s %s" % (self.kind, self.task)


class Plan:
    """What the seed draws: who builds and who reviews each task, the order of all the steps, the widths of the waves and
    the three killed steps. Nothing else is random."""

    def __init__(self, seed, tasks, kills=True, width=None, breakers=BREAKERS):
        rng = random.Random("parallel-serial-%s" % seed)
        self.seed, self.tasks = seed, list(tasks)
        self.breakers = list(breakers)
        order = list(self.tasks)
        rng.shuffle(order)
        self.agent, self.reviewer, self.chain = {}, {}, collections.defaultdict(list)
        for i, task in enumerate(order):
            index = i % AGENTS if i < AGENTS else rng.randrange(AGENTS)
            self.agent[task] = "agent-%d" % (index + 1)
            self.chain[self.agent[task]].append(task)
            self.reviewer[task] = rng.choice(REVIEWERS)
        # The merge of a pair that must join waits for the other one's claim. A task that meets one of the pair (HACK-018 the
        # row of HACK-008) waits for that one's merge, so it must not stand before the other one of the pair in its agent's
        # chain (one identity = one live task): the other one moves up, just before it (seed 1, 2026-12-01: 018 before 007 in
        # agent-3's chain, 008's merge waiting for 007's claim, 018 waiting for 008: nothing could move).
        for a, b in JOIN_PAIRS:
            for held, other in ((a, b), (b, a)):
                if held not in self.agent or other not in self.agent:
                    continue
                mine = self.chain[self.agent[other]]
                for x in list(mine):
                    if x not in (a, b) and overlap(x, held) and mine.index(x) < mine.index(other):
                        mine.remove(other)
                        mine.insert(mine.index(x), other)
        # one random order of every step that keeps each task's steps in sequence, and an agent's next claim after its
        # previous hand-in (one identity = one live task)
        cursor = {t: 0 for t in self.tasks}
        done_at = {}
        steps = []
        pending = list(self.tasks)
        while pending:
            ready = []
            for t in pending:
                kind = STEPS[cursor[t]]
                if kind == "claim":
                    mine = self.chain[self.agent[t]]
                    k = mine.index(t)
                    if k and mine[k - 1] not in done_at:
                        continue
                ready.append(t)
            t = rng.choice(ready)
            steps.append(Step(t, STEPS[cursor[t]]))
            if STEPS[cursor[t]] == "done":
                done_at[t] = True
            cursor[t] += 1
            if cursor[t] == len(STEPS):
                pending.remove(t)
        self.steps = steps
        self.widths = [rng.randint(2, 6) for _ in range(400)]
        if width:
            self.widths = [width] * 400
        self.merge_jump = rng.random() < 0.5
        self.kill_nth = {}
        if kills and len(self.tasks) >= 2:
            # four different tasks when there are four: a claim, a done, a merge killed inside the Nth push of the step
            # (N drawn over the pushes the kit makes: PUSHES) and a merge killed inside its LAST push (the push that moves
            # the base, wherever the kit puts it); with fewer, one task is killed at two of its steps (no second merge)
            if len(self.tasks) >= 4:
                picks = rng.sample(self.tasks, 4)
                kinds = ("claim", "done", "merge", "merge")
            else:
                picks = rng.sample(self.tasks, 3) if len(self.tasks) >= 3 else rng.sample(self.tasks, 2) + [rng.choice(self.tasks)]
                kinds = ("claim", "done", "merge")
            for i, (kind, t) in enumerate(zip(kinds, picks)):
                for s in steps:
                    if s.task == t and s.kind == kind:
                        s.kill = ["any", "last" if i == 3 else rng.randint(1, PUSHES[kind]), 4]
                        self.kill_nth[(kind, t)] = s.kill[1]
        self.kills = [(s.kind, s.task) for s in steps if s.kill]
        # the tasks that try to break the rule: their own agent and reviewer, drawn after everything else
        for t, a in zip(self.breakers, rng.sample(range(AGENTS), AGENTS)):
            self.agent[t] = "agent-%d" % (a + 1)
            self.reviewer[t] = rng.choice(REVIEWERS)

    def describe(self):
        return "seed %s: %s | kills %s | jump after a killed merge: %s" % (
            self.seed, ", ".join("%s:%s>%s" % (t, self.agent[t], self.reviewer[t]) for t in self.tasks + self.breakers),
            ["%s %s push %s" % (k, t, self.kill_nth[(k, t)]) for k, t in self.kills], self.merge_jump)


# ---------------------------------------------------------------- the run

class Stop(Exception):
    """The run cannot go on (a step the kit should have allowed was refused, or nothing can move): a finding."""


class Run:
    def __init__(self, r, name, plan):
        self.r, self.plan = r, plan
        self.w = World(r, name, plan.tasks, plan.breakers)
        self.problems = collections.defaultdict(list)   # test name -> sentences
        self.log = []                                    # one line per step, in the order they ran
        self.wave = 0
        self.integrated = set()
        self.claimed = {}      # task -> True once the claim is the agent's
        self.tip = {}
        self.reviewers = []
        self.lock = threading.Lock()
        self.kill_report = []
        self.started = time.monotonic()
        self.merge_pushes = None   # the pushes of a merge that touch the claims or the base, counted in a merge that ran alone
        self.pending = []
        self.checked = list(plan.tasks)   # the tasks the board and the base are compared on (the breakers join them in phase 2)
        self.joined = []
        self.jumps = 0
        self.at_window, self.past_window = threading.Event(), threading.Event()   # window_point (--breakers adopted)
        for i, reviewer in enumerate(REVIEWERS):
            clone = self.w.base_dir() / ("reviewer-clone-%d" % (i + 1))
            r.g(self.w.f.base, "clone", "-q", self.w.remote, clone)
            r.g(clone, "config", "user.name", reviewer)
            r.g(clone, "config", "user.email", "reviewer@example.invalid")
            self.reviewers.append(clone)

    def say(self, line):
        with self.lock:
            self.log.append("wave %d (%.0fs): %s" % (self.wave, time.monotonic() - self.started, line))

    def problem(self, test, text):
        with self.lock:
            self.problems[test].append(text)

    # ---- one step
    def agent_index(self, task):
        return int(self.plan.agent[task].split("-")[1]) - 1

    def clone_of(self, task):
        return self.w.f.clones[self.agent_index(task)]

    def tree(self, task):
        return self.w.base_dir() / ("tree-" + task.lower())

    def arm(self, what, nth, secs):
        if nth == "last":   # the last push the kit makes in a merge (counted in a merge that ran alone, else the known count)
            nth = self.merge_pushes or PUSHES["merge"]
        rem = self.w.remote
        for name in ("inside", "stall-count"):
            (rem / name).unlink() if (rem / name).exists() else None
        (rem / "stall").write_text("%s %d %d\n" % (what, nth, secs), encoding="utf-8", newline="\n")

    def clear_pushlog(self):
        (self.w.remote / "pushlog").unlink() if (self.w.remote / "pushlog").exists() else None

    def pushes_logged(self):
        log = self.w.remote / "pushlog"
        lines = log.read_text(encoding="utf-8").splitlines() if log.exists() else []
        return len([l for l in lines if "refs/heads/claims" in l or "refs/heads/main" in l])

    def disarm(self):
        for name in ("stall", "inside", "stall-count"):
            p = self.w.remote / name
            if p.exists():
                p.unlink()

    def run_command(self, step, who, cwd, *args):
        """Start the command; if the step is to be killed, wait for the remote's hook to say the push is half way and
        send SIGKILL to the process group this test made. Returns (Proc, killed)."""
        proc = self.w.spawn(who, cwd, *args)
        killed = False
        if step.kill:
            deadline = time.monotonic() + 120
            inside = self.w.remote / "inside"
            while proc.p.poll() is None and time.monotonic() < deadline:
                if inside.exists():
                    killed = proc.kill()
                    break
                time.sleep(0.05)
        proc.finish()
        if step.kill:
            self.disarm()
        return proc, killed

    def do(self, step):
        """Run one step as the process(es) it is. Returns 'ok', 'retry' (refused: try later, with step.waits_for or
        step.not_before set) or 'killed'. Anything else raises Stop."""
        t, kind = step.task, step.kind
        who = self.plan.agent[t]
        clone = self.clone_of(t)
        wt = self.tree(t)
        branch = "feat/" + t.lower()
        w = self.w
        if kind == "claim":
            w.git(clone, "fetch", "-q", "origin")
            if wt.exists():
                w.git(wt, "checkout", "-q", "-B", branch, "origin/main")
            else:
                w.git(clone, "worktree", "add", "-q", "-b", branch, wt.as_posix(), "origin/main")
            if step.kill:
                self.arm(*step.kill)
            proc, killed = self.run_command(step, who, wt, "claim", t, "--branch", branch, "--worktree", wt.as_posix(),
                                            "--next", "Implement it")
            self.say("%s claim %s -> %s%s" % (who, t, proc.code, " KILLED" if killed else ""))
            if killed:
                return "killed"
            if proc.code == 0:
                self.claimed[t] = True
                return "ok"
            if "already has claims/%s" % t in proc.text and "Owner: %s" % who in proc.text:
                self.claimed[t] = True
                return "ok"
            m = re.search(r"%s overlaps (HACK-\d+)" % t, proc.text)
            if proc.code == 3 and m:
                blocker = m.group(1)
                if not overlap(t, blocker):
                    self.problem("any_order_gives_what_one_after_another_gives",
                                 "%s was refused for an overlap with %s, whose Paths do not meet: %s" % (t, blocker, proc.text.strip()[:300]))
                step.waits_for = {blocker}
                return "retry"
            raise Stop("claim %s refused for a reason the kit does not name as an overlap: %s" % (t, proc.text.strip()[:500]))
        if kind == "work":
            files = {rel: (wt / rel).read_text(encoding="utf-8") if (wt / rel).exists() else "" for rel in TASKS[t][1]}
            for rel, text in apply_task(t, files).items():
                target = wt / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(text.encode("utf-8"))
            w.git(wt, "add", "-A")
            w.git(wt, "commit", "-q", "-m", "Implement " + t)
            w.git(wt, "push", "-q", "origin", branch)
            self.tip[t] = w.git(wt, "rev-parse", "HEAD").stdout.strip()
            self.say("%s work %s -> %s" % (who, t, self.tip[t][:7]))
            return "ok"
        if kind == "done":
            if step.kill:
                self.arm(*step.kill)
            proc, killed = self.run_command(step, who, wt, "done", t, "--pr", PR % int(t[-3:]), "--evidence", "Fixture acceptance")
            self.say("%s done %s -> %s%s" % (who, t, proc.code, " KILLED" if killed else ""))
            if killed:
                return "killed"
            if proc.code == 0:
                return "ok"
            raise Stop("done %s refused: %s" % (t, proc.text.strip()[:600]))
        if kind == "review":
            who = self.plan.reviewer[t]
            cwd = self.reviewers[REVIEWERS.index(who)]
            proc, _ = self.run_command(step, who, cwd, "review", t, "--sha", self.tip[t], "--verdict", "approve")
            self.say("%s review %s -> %s" % (who, t, proc.code))
            if proc.code == 0:
                return "ok"
            raise Stop("review %s refused: %s" % (t, proc.text.strip()[:600]))
        if kind == "merge":
            if step.kill:
                self.arm(*step.kill)
            proc, killed = self.run_command(step, who, wt, "merge", t)
            self.say("%s merge %s -> %s%s" % (who, t, proc.code, " KILLED" if killed else ""))
            if killed:
                return "killed"
            if proc.code == 0 and "INTEGRATED" in proc.stdout:
                with self.lock:
                    self.integrated.add(t)
                return "ok"
            if "MERGE_BUSY" in proc.text or "MERGE_WAIT" in proc.text or "Queue busy" in proc.text:
                step.not_before = self.wave + 2
                return "retry"
            raise Stop("merge %s was not integrated and not asked to wait: %s" % (t, proc.text.strip()[:900]))
        raise Stop("unknown step " + kind)

    # ---- the waves
    def eligible(self, step, reached, live):
        t, kind = step.task, step.kind
        if step.not_before > self.wave or (step.waits_for - self.integrated):
            return False
        if kind == "merge":
            for a, b in JOIN_PAIRS:   # the second of a pair to merge must have been cut before the first one landed
                partner = b if t == a else a if t == b else None
                if partner in self.plan.tasks and (partner, "claim") not in reached:
                    return False
            if step.kill and step.kill[1] == "last" and self.merge_pushes is None and any(
                    x.kind == "merge" and not x.kill for x in self.pending):
                return False   # a merge that ran alone says how many pushes the kit makes in one
        if kind == "review":
            # UAK-228: a merge lands every approved task in one train, whichever task it was run for (seed 1: HACK-008 was
            # approved in wave 13 and landed in the train of `merge HACK-014` that wave, before HACK-007 was claimed in wave
            # 18; its own merge, held back, found it INTEGRATED and HACK-007 was cut from a base that held it: no join). So
            # the pair is held back at the approval too: neither of the two is approved before the other one is claimed.
            for a, b in JOIN_PAIRS:
                partner = b if t == a else a if t == b else None
                if partner in self.plan.tasks and (partner, "claim") not in reached:
                    return False
        if kind == "claim":
            mine = self.plan.chain[self.plan.agent[t]]
            k = mine.index(t)
            if k and (mine[k - 1], "done") not in reached:
                return False
            if step.kill and any(overlap(t, o) for o in live):
                return False
            return True
        i = STEPS.index(kind)
        return (t, STEPS[i - 1]) in reached

    def actor_of(self, step):
        return self.plan.reviewer[step.task] if step.kind == "review" else self.plan.agent[step.task]

    def go(self):
        pending = self.pending = list(self.plan.steps)
        reached = set()
        guard = 0
        while pending:
            guard += 1
            if guard > 600:
                raise Stop("more than 600 waves: the run does not end. Pending: %s" % pending[:8])
            live = [t for t in self.plan.tasks if (t, "claim") in reached and t not in self.integrated]
            width = min(self.plan.widths[self.wave % 400], MAX_PROCS)
            wave, who, tasks = [], set(), set()
            for s in pending:
                if len(wave) >= width:
                    break
                if not self.eligible(s, reached, live):
                    continue
                if self.actor_of(s) in who or s.task in tasks:
                    continue
                if s.kill or (s.kind == "merge" and self.merge_pushes is None):   # a kill, or the merge that is counted, runs alone
                    if wave:
                        break
                    wave.append(s)
                    break
                wave.append(s)
                who.add(self.actor_of(s))
                tasks.add(s.task)
            if not wave:
                if any(s.not_before > self.wave for s in pending):
                    self.wave += 1
                    continue
                if self.w.claims_files("queue/merge-lock.md") and self.jumps < 6:
                    self.jump("nothing can move and a merge lock stands")
                    continue
                raise Stop("stuck: no step can run. Pending: %s; integrated %s" % (pending[:8], sorted(self.integrated)))
            results = {}
            counting = len(wave) == 1 and wave[0].kind == "merge" and not wave[0].kill and self.merge_pushes is None
            if counting:
                self.clear_pushlog()
            with concurrent.futures.ThreadPoolExecutor(max_workers=len(wave)) as pool:
                futs = {pool.submit(self.do, s): s for s in wave}
                for fut in concurrent.futures.as_completed(futs):
                    s = futs[fut]
                    try:
                        results[s] = fut.result()
                    except Stop:
                        raise
            if counting and results[wave[0]] == "ok":
                self.merge_pushes = self.pushes_logged()
                self.say("a merge that ran alone made %d pushes to the claims branch or the base" % self.merge_pushes)
            killed_now = []
            for s, res in results.items():
                if res == "ok":
                    pending.remove(s)
                    reached.add((s.task, s.kind))
                elif res == "killed":
                    killed_now.append(s)
                    s.kill = None
                    s.not_before = self.wave + 1
                elif res == "retry":
                    s.tries += 1
                    if s.tries > 40:
                        raise Stop("%s was refused 40 times" % s)
                    if s.kind == "merge" and not any(o.kind == "merge" and o is not s for o in wave) and self.w.claims_files("queue/merge-lock.md"):
                        self.jump("a merge found the queue busy with no other merge running")
            for s in [x for x in results if results[x] == "ok" and x.kind == "merge"]:
                self.release_tree(s.task)
            self.w.clock += 5
            self.quiet("wave %d" % self.wave, quiet=True)
            if killed_now:
                self.after_kill(killed_now[0])
            if self.after_kill_pending:
                self.quiet("the next command after the kill of %s" % self.after_kill_pending, kill=True)
                self.after_kill_pending = None
            self.wave += 1
        return self

    after_kill_pending = None

    # ---- the tasks that try to break the rule
    def breaker(self, t):
        """A task whose branch also changes what it does not hold (a line outside its regions, a file outside its Paths).
        The kit must refuse it: `done` where it can, the merge always, with its own reason; the base must not move; then the
        stray change is taken out and the task goes to the end like the others. The merge is reached the way a hand-edited
        branch reaches it: `done` passed on a clean branch, the reviewer approved, then the branch gained a commit."""
        test, exp, w = "no_line_outside_a_reserve_is_changed", BREAK_EXPECT[t], self.w
        who, rv, wt, branch = self.plan.agent[t], self.plan.reviewer[t], self.tree(t), "feat/" + t.lower()
        reviewer_clone = self.reviewers[REVIEWERS.index(rv)]
        if self.do(Step(t, "claim")) != "ok":
            raise Stop("%s could not be claimed in the second phase" % t)
        own, stray = TASKS[t][1], STRAY[t]
        rels = sorted(set(own) | set(stray))
        base = {rel: (wt / rel).read_text(encoding="utf-8") if (wt / rel).exists() else "" for rel in rels}
        clean = {rel: own[rel](base[rel]) if rel in own else base[rel] for rel in rels}
        dirty = {rel: stray[rel](clean[rel]) if rel in stray else clean[rel] for rel in rels}

        def commit(texts, message):
            for rel, text in texts.items():
                (wt / rel).parent.mkdir(parents=True, exist_ok=True)
                (wt / rel).write_bytes(text.encode("utf-8"))
            w.git(wt, "add", "-A")
            w.git(wt, "commit", "-q", "-m", message)
            w.git(wt, "push", "-q", "origin", branch)
            return w.git(wt, "rev-parse", "HEAD").stdout.strip()

        def command(who_, cwd, *args):
            return w.spawn(who_, cwd, *args).finish()

        def merge():
            for _ in range(40):
                proc = command(who, wt, "merge", t)
                if not ("MERGE_BUSY" in proc.text or "Queue busy" in proc.text):
                    return proc
                time.sleep(1)
            raise Stop("%s: the queue stayed busy for 40 tries" % t)
        hand_in = ("done", t, "--pr", PR % int(t[-3:]), "--evidence", "Fixture acceptance")

        commit(dirty, "Implement %s (and a change outside its reserve)" % t)
        proc = command(who, wt, *hand_in)
        self.say("%s done %s with a stray change -> %s" % (who, t, proc.code))
        if proc.code != exp["done_code"] or exp["done_text"] not in proc.text:
            self.problem(test, "`done` of %s with a change outside its reserve answered %s, not %s with %r: %s" % (
                t, proc.code, exp["done_code"], exp["done_text"], proc.text.strip()[:500]))
        tip = commit(clean, "Take the stray change out")
        proc = command(who, wt, *hand_in)
        if proc.code:
            raise Stop("done %s on the clean branch was refused: %s" % (t, proc.text.strip()[:500]))
        proc = command(rv, reviewer_clone, "review", t, "--sha", tip, "--verdict", "approve")
        if proc.code:
            raise Stop("review of %s refused: %s" % (t, proc.text.strip()[:500]))
        approved = [tip]   # the clean tips a reviewer approved: what a train may rightly land, whoever runs the merge
        self.window_point(t, "approved")
        tip = commit(dirty, "Hand edit: the stray change again")
        proc = command(rv, reviewer_clone, "review", t, "--sha", tip, "--verdict", "approve")
        if proc.code:
            if self.taken_by_a_train(t, approved):
                return
            raise Stop("review of %s (hand-edited tip) refused: %s" % (t, proc.text.strip()[:500]))
        self.window_point(t, "stray")
        proc = merge()
        self.say("%s merge %s with a stray change -> %s" % (who, t, proc.code))
        self.window_point(t, "after-stray", proc)
        if proc.code == 0 or self.landed(proc, t):
            if self.taken_by_a_train(t, approved):
                return
            self.problem(test, "the merge of %s landed a change outside its reserve in the base: %s" % (t, proc.text.strip()[:400]))
            with self.lock:
                self.integrated.add(t)
            return
        if exp["merge_text"] not in proc.text:
            self.problem(test, "the merge of %s refused, but not with %r: %s" % (t, exp["merge_text"], proc.text.strip()[:500]))
        if w.state(t) == "INTEGRATED" or self.marker_in_base(t) or any("STRAY-" in (w.show("main", rel) or "") for rel in rels):
            self.problem(test, "the merge of %s was refused and the base holds a line of it anyway" % t)
        if self.until_refused:
            return
        tip = commit(clean, "Fix: the stray change taken out")
        proc = command(rv, reviewer_clone, "review", t, "--sha", tip, "--verdict", "approve")
        if proc.code:
            raise Stop("review of %s (fixed) refused: %s" % (t, proc.text.strip()[:500]))
        self.window_point(t, "fixed")
        proc = merge()
        self.say("%s merge %s fixed -> %s" % (who, t, proc.code))
        if proc.code == 0 and self.landed(proc, t):
            with self.lock:
                self.integrated.add(t)
        else:
            raise Stop("the fixed %s was not integrated: %s" % (t, proc.text.strip()[:600]))
        self.release_tree(t)

    until_refused = False

    def landed(self, proc, t):
        """Whether `uak merge` integrated THIS task: its own line of the output (`OK merge ID | INTEGRATED | ...`, or
        `OK merge ID | already INTEGRATED by ...`) or its own record on the claims branch. Never the word anywhere in the
        output: a merge lands every approved task that waits in one train (UAK-228), so the refusal of one breaker can stand
        next to `OK merge OTHER | INTEGRATED` (UAK-480: run 50237248746, macOS, 2026-12-18, HACK-016 was called landed)."""
        own = re.search(r"(?m)^OK merge %s \| (already )?INTEGRATED\b" % re.escape(t), proc.stdout)
        return bool(own) or self.w.state(t) == "INTEGRATED"

    def taken_by_a_train(self, t, approved):
        """Whether another merge's train integrated this breaker from a clean tip its reviewer approved (one of `approved`):
        the kit's right, not a stray change landed. Then it is merged once, by that merge: its later steps are skipped and its
        tree is released; the checks of the base (no STRAY- line, no line outside a reserve) run for it at the end as for
        every task. Read from the remote only: the record says INTEGRATED and the one merge of the task in the base has an
        approved clean tip as the commit it merged."""
        w = self.w
        if w.state(t) != "INTEGRATED":
            return False
        mine = [sha for sha, x in self.merges() if x == t]
        if len(mine) != 1:
            return False
        tip = w.git(w.remote, "rev-parse", "-q", "--verify", mine[0] + "^2", allowed=None).stdout.strip()
        if tip not in approved:
            return False
        self.say("%s was integrated by another merge's train from its approved clean tip %s" % (t, tip[:7]))
        with self.lock:
            self.integrated.add(t)
        self.release_tree(t)
        return True

    # ---- the two moments in which a train lands one breaker inside the other's refused merge, forced (UAK-480)
    window = None        # None (the breakers run free), "queued" or "adopted"
    window_seen = False  # the other breaker's own `OK merge ID | INTEGRATED` line stood in the refused merge's output

    def window_point(self, t, where, proc=None):
        """With the first breaker HELD and the second the one whose merge with a stray change runs meanwhile:
          queued   HELD's merge after its fix has queued the task (WAITING) and is stopped inside the push of its merge lock (the
                   remote's hook, HOLD) until the other's merge with a stray change has ended: that merge takes the lock, finds
                   HELD waiting in the queue and lands it in its train, next to its own refusal (what run 50237248746 showed)
          adopted  HELD stops right after the approval of its clean tip until the other's merge with a stray change has ended,
                   and the clock passes Merge-Adopt-Seconds first, so that merge may adopt HELD and land its clean tip
        Events of the test, no sleep to win a race. Without a window (every seed) this does nothing."""
        if not self.window or len(self.plan.breakers) != 2:
            return
        held, other = self.plan.breakers
        hold, inside = self.w.remote / "hold", self.w.remote / "held"

        def wait(ready, what):
            deadline = time.monotonic() + 150
            while not ready():
                if time.monotonic() > deadline:
                    raise Stop("the forced window (%s): %s never happened" % (self.window, what))
                time.sleep(0.1)
        if t == held and self.window == "queued" and where == "fixed":
            hold.write_text(held + "\n", encoding="utf-8", newline="\n")
        if t == held and self.window == "adopted" and where == "approved":
            self.at_window.set()
            wait(self.past_window.is_set, "the end of the merge of %s with a stray change" % other)
        if t == other and where == "stray":
            if self.window == "queued":
                wait(inside.exists, "the push of the merge lock of %s" % held)
            else:
                wait(self.at_window.is_set, "the approval of the clean tip of %s" % held)
                self.w.clock += ADOPT + 1
        if t == other and where == "after-stray":
            self.window_seen = bool(re.search(r"(?m)^OK merge %s \| INTEGRATED\b" % re.escape(held), proc.stdout))
            if not self.window_seen:
                self.say("the merge of %s said: %s" % (other, proc.text.strip()[:900]))
            if hold.exists():
                hold.unlink()
            self.past_window.set()

    def second_phase(self):
        """After the others: the breakers, together (their agents and reviewers differ)."""
        if not self.plan.breakers:
            return
        self.checked += self.plan.breakers
        self.wave += 1
        with concurrent.futures.ThreadPoolExecutor(max_workers=len(self.plan.breakers)) as pool:
            for fut in [pool.submit(self.breaker, t) for t in self.plan.breakers]:
                fut.result()

    def jump(self, why):
        self.jumps += 1
        self.w.clock += LEASE + 1
        self.say("time passes: the clock moves %d s (%s)" % (LEASE + 1, why))

    def after_kill(self, step):
        """Right after the kill, before any other command: the remote is as before or fully moved."""
        self.kill_report.append("%s %s" % (step.kind, step.task))
        self.quiet("right after the kill of %s %s" % (step.kind, step.task), kill=True)
        self.after_kill_pending = "%s %s" % (step.kind, step.task)
        if step.kind == "merge" and self.plan.merge_jump:
            self.jump("a merge was killed holding the lock")

    def release_tree(self, task):
        out = self.w.git(self.clone_of(task), "worktree", "remove", self.tree(task).as_posix(), allowed=None)
        if out.returncode:
            self.problem("the_board_and_the_base_agree", "worktree of %s cannot be removed after its merge: %s" % (task, (out.stdout + out.stderr).strip()[:300]))

    # ---- what must hold, read from the remote only
    def merges(self):
        """[(commit, task)] oldest first: the merge commits of the gate on the first-parent line of main."""
        out = self.w.r.g(self.w.remote, "log", "--first-parent", "--reverse", "--format=%H %s", "main").stdout.splitlines()
        res = []
        for line in out:
            sha, _, subject = line.partition(" ")
            m = re.match(r"Merge (HACK-\d+) reviewed by", subject)
            if m:
                res.append((sha, m.group(1)))
        return res

    def marker_in_base(self, task):
        n = 0
        for rel in TASKS[task][1]:
            text = self.w.show("main", rel) or ""
            n += len(re.findall(r"\b%s\b" % task, text))
        return n

    def quiet(self, label, kill=False, quiet=False):
        """The board and the base agree at a moment when no process of ours runs."""
        test = "a_killed_step_leaves_nothing_between" if kill else "the_board_and_the_base_agree"
        in_base = collections.Counter(t for _, t in self.merges())
        board = {t for t in self.checked if self.w.state(t) == "INTEGRATED"}
        for t in self.checked:
            if in_base[t] > 1:
                self.problem(test, "%s: %s merged into the base %d times" % (label, t, in_base[t]))
            if (in_base[t] > 0) != (t in board):
                self.problem(test, "%s: %s is %s on the claims branch and %s in the base" % (
                    label, t, "INTEGRATED" if t in board else (self.w.state(t) or "unknown"), "present" if in_base[t] else "absent"))
            if (self.marker_in_base(t) > 0) != (in_base[t] > 0):
                self.problem(test, "%s: the lines of %s are %s in the base files, its merge is %s" % (
                    label, t, "present" if self.marker_in_base(t) else "absent", "there" if in_base[t] else "not there"))
        live = [f.split("/")[-1][:-3] for f in self.w.claims_files("claims/")]
        for i, a in enumerate(live):
            for b in live[i + 1:]:
                if a in TASKS and b in TASKS and overlap(a, b):
                    self.problem("any_order_gives_what_one_after_another_gives", "%s: %s and %s are both claimed and their Paths meet" % (label, a, b))

    # ---- the end of a run
    def finish(self):
        w, r = self.w, self.w.r
        order = self.merges()
        ids = [t for _, t in order]
        for t in self.checked:
            n = ids.count(t)
            if n != 1:
                self.problem("any_order_gives_what_one_after_another_gives", "%s was merged %d times (merges: %s)" % (t, n, ids))
            if w.state(t) != "INTEGRATED":
                self.problem("any_order_gives_what_one_after_another_gives", "%s ends %s, not INTEGRATED" % (t, w.state(t)))
        # the pairs whose merges must meet in a conflict: the gate joined their rows (the record says so), and the base has them
        # in the order the merges were made (the reference below applies the tasks in that order and the files must be equal)
        for a, b in JOIN_PAIRS:
            if a in self.plan.tasks and b in self.plan.tasks:
                got = [t for t in (a, b) if re.search(r"^Rows-Joined:", w.show("claims", "tasks/%s.md" % t) or "", re.M)]
                self.joined += got
                if not got:
                    self.problem("any_order_gives_what_one_after_another_gives",
                                 "%s and %s were both claimed before either merged and the gate never had to join their rows: the case did not happen" % (a, b))
        # the base against the same tasks one by one, in the order they were integrated, on a fresh copy
        ref = dict(BASE)
        for t in ids:
            ref = apply_task(t, ref)
        base_tree = set(r.g(w.remote, "ls-tree", "-r", "--name-only", self.w.base_sha, "--", "work").stdout.split())
        main_tree = set(r.g(w.remote, "ls-tree", "-r", "--name-only", "main", "--", "work").stdout.split())
        if main_tree != set(ref):
            self.problem("any_order_gives_what_one_after_another_gives",
                         "the files of work/ in the base differ from the one-by-one result: only in the base %s, only in the reference %s"
                         % (sorted(main_tree - set(ref)), sorted(set(ref) - main_tree)))
        for rel in sorted(set(ref) & main_tree):
            got = w.show("main", rel)
            if got != ref[rel]:
                self.problem("any_order_gives_what_one_after_another_gives",
                             "%s: the base has\n%s\nthe tasks one by one (%s) make\n%s" % (rel, got, " ".join(ids), ref[rel]))
        for rel in main_tree:
            if "STRAY-" in (w.show("main", rel) or ""):
                self.problem("no_line_outside_a_reserve_is_changed", "%s holds a line a task wrote outside its reserve (STRAY-): the base has it" % rel)
        touched = r.g(w.remote, "diff", "--name-only", w.base_sha, "main").stdout.split()
        outside = [p for p in touched if not p.startswith("work/")]
        if outside:
            self.problem("any_order_gives_what_one_after_another_gives", "the base changed files no task writes: %s" % outside)
        # no line outside a reserve
        regions = (self.w.r.package / ".uak/bin/lib/regions.py")
        scratch = self.w.base_dir() / "reserve"
        scratch.mkdir(exist_ok=True)
        for sha, t in order:
            parent = sha + "^1"
            changed = r.g(w.remote, "diff", "--name-only", parent, sha).stdout.split()
            specs, files = [], []
            if not changed:
                self.problem("no_line_outside_a_reserve_is_changed", "the merge of %s changed nothing" % t)
            for rel in changed:
                holds = [(p, s) for p, s in paths_of(t) if p == rel or (p.endswith("/") and rel.startswith(p))]
                if any(s is None for _, s in holds):
                    continue   # held whole (a file or a directory): only the files it holds may change, which this is
                reg = [(p, s) for p, s in paths_of(t) if p == rel and s]
                if not reg:
                    self.problem("no_line_outside_a_reserve_is_changed", "%s changed %s, which its Paths (%s) do not reach" % (t, rel, TASKS[t][0]))
                    continue
                files.append("%s\t%s" % (rel, rel))
                specs += ["self\t%s\t%s" % (p, s) for p, s in reg]
            if not files:
                continue
            (scratch / "files").write_text("\n".join(files) + "\n", encoding="utf-8", newline="\n")
            (scratch / "specs").write_text("\n".join(specs) + "\n", encoding="utf-8", newline="\n")
            out = r.run([sys.executable, "-I", str(regions), "check", "--repo", str(w.remote), "--old", parent, "--new", sha,
                         "--files", str(scratch / "files"), "--specs", str(scratch / "specs"), "--task", t], allowed=None)
            if out.returncode:
                self.problem("no_line_outside_a_reserve_is_changed", "%s: the region reader says its merge %s changes lines outside its reserve: %s"
                             % (t, sha[:7], out.stdout.strip()[:500]))
        # the board and the base
        planned = sorted("%s %s" % k for k in self.plan.kills)
        if planned != sorted(self.kill_report):
            self.problem("a_killed_step_leaves_nothing_between", "kills planned %s, delivered %s (the kill never reached the push)" % (planned, sorted(self.kill_report)))
        self.quiet("the end")
        if w.claims_files("queue/merge-lock.md"):
            self.problem("the_board_and_the_base_agree", "the merge lock is still there at the end")
        left = [f for f in w.claims_files("claims/")]
        if left:
            self.problem("the_board_and_the_base_agree", "claims left behind at the end: %s" % left)
        for clone in w.f.clones:
            listed = r.g(clone, "worktree", "list", "--porcelain").stdout
            stale = [l for l in listed.splitlines() if l.startswith("worktree ") and "/tree-hack-" in l.replace("\\", "/")]
            if stale:
                self.problem("the_board_and_the_base_agree", "worktrees left behind: %s" % stale)
        for sha, t in order:
            rec = w.show("claims", "tasks/%s.md" % t) or ""
            m = re.search(r"^Merge-Commit:\s*(\S+)", rec, re.M)
            if not m or m.group(1) != sha:
                self.problem("the_board_and_the_base_agree", "%s: the record says Merge-Commit %s, the base has its merge at %s" % (t, m.group(1) if m else None, sha))
        return self


def run_world(r, name, plan):
    """One whole run. Returns the Run; a Stop is a problem under the first test's name, with the log."""
    run = Run(r, name, plan)
    try:
        run.go()
        run.second_phase()
        run.finish()
    except Stop as exc:
        run.problem("any_order_gives_what_one_after_another_gives", "the run could not go on: %s" % exc)
    return run


def breakers_alone(r, name, window=None):
    """The two breakers in a world of their own, with no other task: as every seed runs them (window None), or with one of
    the two moments forced in which a train rightly lands one of them inside the other's refused merge (Run.window_point).
    The same checks as a seed's end. A forced window that did not happen is a problem too: the run proves nothing then."""
    run = Run(r, name, small_plan(1, [], breakers=list(BREAKERS)))
    run.window = window
    try:
        run.second_phase()
        run.finish()
    except Stop as exc:
        run.problem("any_order_gives_what_one_after_another_gives", "the run could not go on: %s" % exc)
    if window and not run.window_seen:
        run.problem("no_line_outside_a_reserve_is_changed", "the forced window (%s) did not happen: the merge of %s with a stray "
                    "change did not land %s in its train, so this run does not show how such a merge is read" % (
                        window, BREAKERS[1], BREAKERS[0]))
    return run


# ---------------------------------------------------------------- two merges at the same instant

def two_merges(r, seed, pair=None, name=None):
    """Two approved tasks that do not meet (drawn from the seed; the pair of adjacent rows is always the second pair),
    two `uak merge` released together. Returns (problems, log)."""
    rng = random.Random("two-merges-%s" % seed)
    free = [(a, b) for a in ALL_TASKS for b in ALL_TASKS if a < b and not overlap(a, b)]
    pair = pair or (rng.choice(free) if seed % 2 == 0 else ("HACK-007", "HACK-008"))
    plan = Plan(seed, list(pair), kills=False, width=1, breakers=())
    run = Run(r, name or "two-%s" % seed, plan)
    problems = []

    def prepare(t):
        for kind in ("claim", "work", "done", "review"):
            res = run.do(Step(t, kind))
            if res != "ok":
                raise Stop("%s %s: %s" % (kind, t, res))
    try:
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:   # the two tasks are built side by side
            for fut in [pool.submit(prepare, t) for t in pair]:
                fut.result()
        barrier = threading.Barrier(2)
        out = {}

        def merge(t):
            barrier.wait(timeout=30)
            out[t] = run.w.spawn(plan.agent[t], run.tree(t), "merge", t).finish()
        threads = [threading.Thread(target=merge, args=(t,)) for t in pair]
        [th.start() for th in threads]
        [th.join() for th in threads]
        for t in pair:
            run.say("merge %s -> %s %s" % (t, out[t].code, out[t].stdout.strip().splitlines()[:1]))
        wins = [t for t in pair if out[t].code == 0 and "INTEGRATED" in out[t].stdout]
        for t in pair:
            if t in wins:
                continue
            txt = out[t].text
            if not ("MERGE_BUSY" in txt or "MERGE_WAIT" in txt or "Queue busy" in txt):
                problems.append("the second merge of %s neither integrated nor was asked to wait: %s" % (t, txt.strip()[:600]))
                continue
            again = run.w.spawn(plan.agent[t], run.tree(t), "merge", t).finish()
            run.say("merge %s again -> %s %s" % (t, again.code, again.stdout.strip().splitlines()[:1]))
            if again.code != 0 or "INTEGRATED" not in again.stdout:
                problems.append("the retried merge of %s did not integrate: %s" % (t, again.text.strip()[:600]))
        merges = run.merges()
        ids = [t for _, t in merges]
        if sorted(ids) != sorted(pair):
            problems.append("the base holds the merges %s, wanted each of %s once" % (ids, pair))
        else:
            ref = dict(BASE)
            for t in ids:
                ref = apply_task(t, ref)
            for rel in sorted({k for t in pair for k in TASKS[t][1]}):
                if run.w.show("main", rel) != ref[rel]:
                    problems.append("%s: the base is not the two tasks one after the other: %r" % (rel, run.w.show("main", rel)))
            # one wrote the base on top of the other: the line of the base is base -> first -> second, nothing lost
            parents = r.g(run.w.remote, "rev-list", "--first-parent", "--reverse", "main").stdout.split()
            if len(merges) == 2 and merges[1][0] != parents[-1]:
                problems.append("the second merge is not the tip of the base")
            if r.g(run.w.remote, "rev-parse", merges[1][0] + "^1").stdout.strip() != merges[0][0]:
                problems.append("the second merge was not written on top of the first: two writers wrote the base from the same point")
        for t in pair:
            if run.w.state(t) != "INTEGRATED":
                problems.append("%s ends %s" % (t, run.w.state(t)))
        if run.w.claims_files("queue/merge-lock.md"):
            problems.append("the merge lock is left")
    except Stop as exc:
        problems.append("could not set the pair up: %s" % exc)
    return problems, run.log


# ---------------------------------------------------------------- what keeps two writers off the base (UAK-228)

GUARD_STALL = {"lock": 20, "base": 12}   # seconds the first merge waits inside its publish (the remote's hook)


def lock_holders(w):
    """Problems of the merge lock's history on the claims branch: it never goes from one holder to another without being let
    go between (two merges holding it at once)."""
    revs = w.r.g(w.remote, "rev-list", "--reverse", "claims", "--", "queue/merge-lock.md").stdout.split()
    held, out = None, []
    for rev in revs:
        text = w.show(rev, "queue/merge-lock.md")
        who = None
        if text:
            f = dict(re.findall(r"(?m)^(Owner|Task): (.*)$", text))
            who = (f.get("Owner"), f.get("Task"))
        if held and who and who != held:
            out.append("the merge lock went from %s to %s with no release between (claims %s): two merges held it at once" % (
                "/".join(held), "/".join(who), rev[:12]))
        held = who
    return out


def base_guards(r, name, parts=("lock", "base")):
    """With a merge train the second of two merges is refused at its publish because the base moved, so a test of two merges
    at once no longer sees what the lock does. What protects the base is the lock AND the base check, each seen here alone:
      lock  HACK-001's merge holds the lock and waits inside its publish (the remote's hook); HACK-002's merge, started then,
            must not take the lock: the claims branch's history of queue/merge-lock.md never goes from one holder to another
            without the lock being let go between
      base  HACK-004's merge waits inside its publish while the base is moved by a push that is not a merge of the kit (a
            person's commit): the merge must refuse its candidate as built on a base that is no longer the base (the kit's
            reason: "Base moved"), not offer it to the base again (a forge that merges by API, or a forced update, would take it)
    Both end with every task INTEGRATED once and the base holding each change and the person's commit. Returns (problems, log)."""
    tasks = (["HACK-001", "HACK-002"] if "lock" in parts else []) + (["HACK-004"] if "base" in parts else [])
    plan = small_plan(1, tasks)
    run = Run(r, name, plan)
    problems = []

    def prepare(t):
        for kind in ("claim", "work", "done", "review"):
            res = run.do(Step(t, kind))
            if res != "ok":
                raise Stop("%s %s: %s" % (kind, t, res))

    def stalled(part, task):
        """Starts the merge of `task` and returns (its Proc, whether it got inside its publish)."""
        run.arm("main", 1, GUARD_STALL[part])
        proc = run.w.spawn(plan.agent[task], run.tree(task), "merge", task)
        deadline, inside = time.monotonic() + 200, run.w.remote / "inside"
        while proc.p.poll() is None and time.monotonic() < deadline and not inside.exists():
            time.sleep(0.05)
        return proc, inside.exists()

    def land(t, first):
        out = first
        for _ in range(3):
            if run.w.state(t) == "INTEGRATED":
                return
            out = run.w.spawn(plan.agent[t], run.tree(t), "merge", t).finish()
            run.say("merge %s again -> %s %s" % (t, out.code, out.stdout.strip().splitlines()[:1]))
        if run.w.state(t) != "INTEGRATED":
            problems.append("%s did not integrate after the guard was seen: %s" % (t, out.text.strip()[-400:]))
    try:
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            for fut in [pool.submit(prepare, t) for t in tasks]:
                fut.result()
        if "lock" in parts:
            a, b = "HACK-001", "HACK-002"
            pa, got_in = stalled("lock", a)
            if not got_in:
                problems.append("the merge of %s never reached its publish: %s" % (a, pa.finish().text.strip()[-400:]))
            pb = run.w.spawn(plan.agent[b], run.tree(b), "merge", b)
            outs = {b: pb.finish(), a: pa.finish()}
            run.disarm()
            for t in (a, b):
                run.say("merge %s (lock) -> %s %s" % (t, outs[t].code, outs[t].stdout.strip().splitlines()[:1]))
            problems += lock_holders(run.w)
            for t in (a, b):
                land(t, outs[t])
        if "base" in parts:
            c = "HACK-004"
            pc, got_in = stalled("base", c)
            if not got_in:
                problems.append("the merge of %s never reached its publish: %s" % (c, pc.finish().text.strip()[-400:]))
            else:
                person = run.w.base_dir() / ("person-" + name)
                run.w.git(run.w.base_dir(), "clone", "-q", run.w.remote.as_posix(), person.as_posix())
                (person / "PERSON.md").write_text("a commit pushed by a person, not by the kit\n", encoding="utf-8")
                run.w.git(person, "add", "PERSON.md")
                run.w.git(person, "commit", "-q", "-m", "A person's commit")
                run.w.git(person, "push", "-q", "origin", "HEAD:main")
            out = pc.finish()
            run.disarm()
            run.say("merge %s (base moved) -> %s %s" % (c, out.code, out.stdout.strip().splitlines()[:1]))
            if got_in and ("Base moved" not in out.text or "Contention exceeded" in out.text):
                problems.append("the base moved while the merge of %s was publishing and the merge did not refuse its candidate as "
                                "built on an old base (\"Base moved\"): %s" % (c, out.text.strip()[-500:]))
            land(c, out)
            if got_in and run.w.show("main", "PERSON.md") is None:
                problems.append("the person's commit is not in the base after the merge of %s: it was written over" % c)
        ids = [t for _, t in run.merges()]
        for t in tasks:
            if ids.count(t) != 1 or run.marker_in_base(t) != 1:
                problems.append("%s is merged %d times and its line is in the base %d times (merges %s)" % (t, ids.count(t), run.marker_in_base(t), ids))
        if run.w.claims_files("queue/merge-lock.md"):
            problems.append("the merge lock is left")
    except Stop as exc:
        problems.append("could not set the guards up: %s" % exc)
    return problems, run.log


# ---------------------------------------------------------------- the checks can fail

# Each entry: the kit broken on purpose in one way, by an exact replacement (file, old text, new text, how many times the old
# text must occur: a change of the engine makes the replacement fail loudly, so that no self-check ever tests nothing).
MUTANTS = {
    "overlap": ("the claim's overlap check off (two regions of one file never meet)", [
        (".uak/bin/lib/backlog.sh", '      if(px!=py) return 0\n      if(sx=="" || sy=="") return 1\n',
         '      if(px!=py) return 0\n      if(sx!="" || sy!="") return 0\n      if(sx=="" || sy=="") return 1\n', 2)]),
    "region": ("the merge gate's region check off", [
        (".uak/bin/lib/review-merge.sh", "rm_region_check() {\n  local c= out=\n", "rm_region_check() {\n  return 0\n  local c= out=\n", 1)]),
    "lock": ("the merge lock off (a second merge is never told the queue is busy)", [
        (".uak/bin/lib/review-merge.sh", 'if [ -f "$lock" ] && ! rm_lock_owned && ! {', 'if false && ! rm_lock_owned && ! {', 1)]),
    "join": ("the row join broken (the branch's file taken whole)", [
        (".uak/bin/lib/regions.py", '    problems = row_proof(path, base_text, tip_text, text, specs, mb_text=mb_text)\n    if problems:\n'
         '        return None, " ".join(problems)\n    return text, None', "    return tip_text, None", 1)]),
    "ours": ("the merge of the gate drops the base's conflicting lines (-X ours)", [
        (".uak/bin/lib/review-merge.sh", 'git -C "$RM_BUILD" merge --no-ff --no-commit "$RM_REVIEWED_TIP"',
         'git -C "$RM_BUILD" merge --no-ff --no-commit -X ours "$RM_REVIEWED_TIP"', 1)]),
    "split": ("the base pushed first, then the claims, in two pushes instead of one atomic push", [
        (".uak/bin/lib/review-merge.sh",
         'git -C "$TX" push --atomic --porcelain origin HEAD:refs/heads/claims refs/uak/candidate:refs/heads/"$BASE" > "$TXROOT/merge-push" 2>&1 && return 0',
         '{ git -C "$TX" push --porcelain origin refs/uak/candidate:refs/heads/"$BASE" && git -C "$TX" push --porcelain origin HEAD:refs/heads/claims; } > "$TXROOT/merge-push" 2>&1 && return 0', 1)]),
}
# One rule of the kit's overlap reading (lib/backlog.sh overlaps and overlap_on, the same lines twice) turned off per entry, one
# for each way the Paths of two tasks meet (UAK-229 second review: the prefix test was off and nothing noticed). A rule that
# makes two reserves meet is turned off and the pair that meets that way is claimed by two agents: both get it, and the test
# must say so; a rule that keeps two reserves apart is turned off and the pair that shares the file that way is claimed: the
# second is refused, and the test must say the refusal names Paths that do not meet.
_OV = ".uak/bin/lib/backlog.sh"
_ROW = "if(nx ~ /^row:/ || ny ~ /^row:/) return nx==ny"
MUTANTS.update({
    "prefix": ("the directory rule off (a file under a directory another task holds never meets it)", [
        (_OV, 'if(px=="." || py=="." || index(px,py "/")==1 || index(py,px "/")==1) return 1', 'if(px=="." || py==".") return 1', 2)]),
    "whole": ("the whole-file rule off (a whole file never meets a region of it)", [
        (_OV, '      if(sx=="" || sy=="") return 1\n', '      if(0) return 1\n', 2)]),
    "function": ("the function rule off (one function of a file never meets itself)", [
        (_OV, '      return nx==ny || index(nx,ny ".")==1 || index(ny,nx ".")==1\n', '      return 0\n', 2)]),
    "function-apart": ("the function rule off the other way (two functions of one file always meet)", [
        (_OV, '      return nx==ny || index(nx,ny ".")==1 || index(ny,nx ".")==1\n', '      return 1\n', 2)]),
    "new-same": ("the new-block rule off one way (one new block of a file never meets itself)", [
        (_OV, 'if(kx=="new" && ky=="new") return nx==ny', 'if(kx=="new" && ky=="new") return 0', 2)]),
    "row-same": ("the row rule off one way (one row of a table never meets itself)", [
        (_OV, _ROW, _ROW.replace("return nx==ny", "return 0"), 2)]),
    "row-apart": ("the row rule off the other way (two rows of one table always meet)", [
        (_OV, _ROW, _ROW.replace("return nx==ny", "return 1"), 2)]),
    "new-apart": ("the new-block rule off (two new blocks of one file always meet)", [
        (_OV, 'if(kx=="new" && ky=="new") return nx==ny', 'if(kx=="new" && ky=="new") return 1', 2)]),
    "files-apart": ("the file rule off (two different whole files always meet)", [
        (_OV, '      if(px!=py) return 0\n', '      if(0) return 0\n', 2)]),
})
# UAK-228: with a merge train, the lock off alone no longer shows in two merges at once (the base check refuses the second
# publish), so what protects the base is seen one guard at a time (base_guards): the lock off is the entry above, the base
# check off is this one (both checks: the single merge's finalize and the train's), and the real kit says nothing there.
MUTANTS.update({
    "base": ("the base check off (a candidate built on a base that moved is published anyway)", [
        (".uak/bin/lib/review-merge.sh", '[ "$current_base" = "$RM_BASE_TIP" ] || {', 'true || {', 1),
        (".uak/bin/lib/review-merge.sh", '[ "$current_base" = "$RM_TRAIN_BASE" ] || {', 'true || {', 1)]),
})
BASE_GUARDS = {"lock": ("lock",), "base": ("base",)}   # the part of base_guards each one is seen in
# The pair each claim self-check claims, in this order (the second claim is the one the broken kit gets wrong).
CLAIM_CHECKS = {
    "overlap": ("HACK-003", "HACK-011"),       # one function, held by two tasks
    "function": ("HACK-003", "HACK-011"),
    "function-apart": ("HACK-003", "HACK-004"),  # fn_one and fn_two
    "prefix": ("HACK-011", "HACK-017"),        # work/tools/ and work/tools/keep.sh
    "whole": ("HACK-005", "HACK-012"),         # consts.py#RATE and the whole consts.py
    "row-same": ("HACK-008", "HACK-018"),      # row:beta twice
    "row-apart": ("HACK-007", "HACK-008"),     # row:alpha and row:beta
    "new-apart": ("HACK-009", "HACK-010"),     # new:block:one and new:block:two
    "new-same": ("HACK-009", "HACK-019"),      # new:block:one twice (HACK-019 is claimed only here, see CLAIM_ONLY)
    "files-apart": ("HACK-001", "HACK-002"),   # whole_a.py and whole_b.sh
}
# The way each pair of tasks meets, and the self-check that turns the kit's rule for it off (printed with the result).
WAYS = (("whole files", "HACK-001/002 (two files), HACK-012/005 (a whole file and a region of it)", ("files-apart", "whole")),
        ("functions of one file", "HACK-003/011 (one function), HACK-003/004 (two functions)", ("function", "overlap", "function-apart")),
        ("rows of one table", "HACK-008/018 (one row), HACK-007/008 (adjacent rows, joined by the gate)", ("row-same", "row-apart", "join")),
        ("new blocks", "HACK-009/010 (two new blocks of one file), HACK-009/019 (one new block, claims only)", ("new-apart", "new-same")),
        ("a file and a directory above it", "HACK-011/017 (work/tools/ and work/tools/keep.sh)", ("prefix",)))
CHEAPEST = tuple(CLAIM_CHECKS)   # what runs on Windows: the claim self-checks (two claims each); the others build and merge


def mutant_runner(r, key, scratch):
    """A copy of the kit under test, broken in the one way MUTANTS[key] says, and a runner for it."""
    copy = scratch / ("kit-" + key)
    shutil.copytree(r.package, copy, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    for rel, old, new, count in MUTANTS[key][1]:
        path = copy / rel
        text = path.read_bytes().decode("utf-8")
        if "\r\n" in text:   # a checkout with CRLF line endings (Windows): the replacement keeps them
            old, new = old.replace("\n", "\r\n"), new.replace("\n", "\r\n")
        if text.count(old) != count:
            raise Failure("self-check %s: %s holds the text to break %d times, not %d (the engine changed: update MUTANTS) -- %r"
                          % (key, rel, text.count(old), count, old[:80]))
        path.write_bytes(text.replace(old, new).encode("utf-8"))
    return Runner(copy, scratch / ("run-" + key), r.bash, r.git)


def small_plan(seed, tasks, breakers=()):
    plan = Plan(seed, list(tasks), kills=False, width=1, breakers=breakers)
    for i, t in enumerate(plan.tasks):
        plan.agent[t], plan.reviewer[t] = "agent-%d" % (i + 1), REVIEWERS[i % 2]
    return plan


def selfcheck(r, key, scratch):
    """The test's own checks against the broken kit: returns (flagged, what it said). Never raises for a kit that behaves
    well: that is the finding (flagged False)."""
    mr = mutant_runner(r, key, scratch)
    if key in CLAIM_CHECKS:   # two claims, one after the other: the test's own judge of a refusal (do) and of two live
        pair = CLAIM_CHECKS[key]   # claims (quiet) must notice what the broken rule lets through or refuses

        def claims(runner, name):
            run = Run(runner, name, small_plan(1, list(pair)))
            got = [run.do(Step(t, "claim")) for t in pair]
            run.quiet("self-check")
            return run.problems.get("any_order_gives_what_one_after_another_gives", []), got
        if any(t in CLAIM_ONLY for t in pair):   # a pair the seeds never run: the real kit first, where nothing may be said
            said, got = claims(r, "sc-real-" + key)
            if said or got[1] == "ok":
                return False, "the real kit is judged wrong on %s too (claims %s): %s" % (" and ".join(pair), got, (said or ["both claimed"])[0][:160])
        said, got = claims(mr, "sc-" + key)
        return bool(said), (said or ["nothing said (claims of %s: %s)" % (" and ".join(pair), ", ".join(got))])[0][:200]
    if key == "region":   # a branch that gained a line outside its region after the approval: the gate must refuse it
        run = Run(mr, "sc-region", small_plan(1, [], breakers=["HACK-015"]))
        run.until_refused = True
        run.breaker("HACK-015")
        said = [p for p in run.problems.get("no_line_outside_a_reserve_is_changed", []) if "landed a change outside" in p]
        return bool(said), (said or ["nothing said"])[0][:160]
    if key == "split":   # a merge killed inside its last push: base and claims must be both moved or both as before
        run = Run(mr, "sc-split", small_plan(1, ["HACK-001"]))
        for kind in ("claim", "work", "done", "review"):
            if run.do(Step("HACK-001", kind)) != "ok":
                raise Failure("self-check split: %s did not run" % kind)
        step = Step("HACK-001", "merge")
        step.kill = ["any", PUSHES["merge"] + 1, 4]   # the broken kit makes one push more than the real one
        if run.do(step) != "killed":
            return False, "the merge was not killed inside a third push: the kit makes no more pushes than the real one"
        run.after_kill(step)
        said = run.problems.get("a_killed_step_leaves_nothing_between", [])
        return bool(said), (said or ["nothing said"])[0][:160]
    if key in BASE_GUARDS:   # the guard alone, after the real kit was seen to say nothing in the same scenario (both guards on;
        if key == "lock":    # run with the lock, the third self-check, so that the longest of them starts early)
            said, _ = base_guards(r, "sc-real-guards")
            if said:
                return False, "the real kit is judged wrong where the base is guarded: %s" % said[0][:160]
        problems, _ = base_guards(mr, "sc-guard-" + key, BASE_GUARDS[key])
        if key == "lock":   # and two merges at the same instant, as before the train
            problems += two_merges(mr, 1, pair=("HACK-007", "HACK-008"), name="sc-" + key)[0]
        return bool(problems), (problems or ["nothing said"])[0][:160]
    # lock, join, ours: two merges at the same instant on adjacent rows (the second one meets a conflict the gate must join)
    problems, _ = two_merges(mr, 1, pair=("HACK-007", "HACK-008"), name="sc-" + key)
    return bool(problems), (problems or ["nothing said"])[0][:160]


def the_checks_can_fail(r, keys=None):
    """Every detector of this test run against a copy of the kit broken the way it must notice. Returns (problems, lines)."""
    keys = keys or list(MUTANTS)
    scratch = r.scratch / "selfcheck"
    scratch.mkdir(exist_ok=True)
    problems, lines = [], []

    def one(key):
        t0 = time.monotonic()
        try:
            flagged, said = selfcheck(r, key, scratch)
        except Stop as exc:
            flagged, said = False, "the scenario could not run: %s" % exc
        return key, flagged, said, time.monotonic() - t0
    caught = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        for key, flagged, said, secs in pool.map(one, keys):
            caught[key] = flagged
            lines.append("self-check %s: %s: %s (%.0fs)" % (key, MUTANTS[key][0], "flagged" if flagged else "NOT FLAGGED", secs))
            lines.append("    " + said.replace("\n", " ")[:200])
            if not flagged:
                problems.append("against the kit with %s, this test's own checks said nothing: %s" % (MUTANTS[key][0], said))
    for way, pairs, checks in WAYS:   # every way two reserves meet: its pairs, and its rule turned off (caught or not run here)
        lines.append("way %s: %s; rule off: %s" % (way, pairs, ", ".join(
            "%s %s" % (k, "caught" if caught.get(k) else "NOT CAUGHT" if k in caught else "not run here") for k in checks)))
    return problems, lines


# ---------------------------------------------------------------- shrinking and running seeds

CASES = ("any_order_gives_what_one_after_another_gives", "no_line_outside_a_reserve_is_changed",
         "the_board_and_the_base_agree", "a_killed_step_leaves_nothing_between", "two_merges_at_once_write_the_base_once",
         "the_checks_can_fail")


def failing(run):
    return {k for k, v in run.problems.items() if v}


def shrink(r, seed, tasks, test, tries=6, breakers=BREAKERS):
    """Fewer tasks, then one process at a time, while the same test still fails; a few tries (each is a whole run)."""
    best, width, used = list(tasks), None, 0
    for t in list(tasks):
        if used >= tries or len(best) <= 3:
            break
        cand = [x for x in best if x != t]
        used += 1
        run = run_world(r, "shrink-%s-%d" % (seed, used), Plan(seed, cand, breakers=breakers))
        if test in failing(run):
            best = cand
    if used < tries:
        run = run_world(r, "shrink-%s-serial" % seed, Plan(seed, best, width=1, breakers=breakers))
        if test in failing(run):
            width = 1
    return best, width


def report(seed, run, r, tasks, breakers=BREAKERS, shrink_it=True):
    lines = ["", "SEED %s FAILED" % seed, run.plan.describe()]
    for test in sorted(failing(run)):
        for p in run.problems[test][:6]:
            lines.append("  [%s] %s" % (test, p))
    test = sorted(failing(run))[0]
    if not shrink_it:
        lines.append("  " + "\n  ".join(run.log[-30:]))
        lines.append("reproduce: python3 kit/.uak/tests/test_parallel_serial.py --seed %s" % seed)
        return "\n".join(lines)
    best, width = shrink(r, seed, tasks, test, breakers=breakers)
    lines.append("smallest order found: tasks %s%s" % (",".join(best), ", one process at a time" if width else ""))
    small = run_world(r, "shrink-final-%s" % seed, Plan(seed, best, width=width, breakers=breakers))
    lines += ["  " + l for l in small.log[-60:]]
    lines.append("reproduce: python3 kit/.uak/tests/test_parallel_serial.py --seed %s" % seed)
    lines.append("           python3 kit/.uak/tests/test_parallel_serial.py --seed %s --tasks %s%s" % (seed, ",".join(best), " --width 1" if width else ""))
    return "\n".join(lines)


def timed(fn, *args):
    t0 = time.monotonic()
    return fn(*args), time.monotonic() - t0


def breakers_main(args):
    """--breakers: one world with HACK-015 and HACK-016 only. Prints the steps, what the base holds and one result line."""
    t0 = time.monotonic()
    window = None if args.breakers == "free" else args.breakers
    with tempfile.TemporaryDirectory(prefix="uak-parallel-serial-") as tmp:
        where = Path(tmp)
        if args.keep:
            args.keep.mkdir(parents=True)
            where = args.keep.resolve()
        r = Runner(args.package.resolve(), where, resolve_binary("bash"), resolve_binary("git"))
        run = breakers_alone(r, "breakers-" + args.breakers, window)
        print("\n".join(run.log))
        print("merges in the base: %s; states: %s" % (" ".join(t for _, t in run.merges()) or "none",
                                                      ", ".join("%s %s" % (t, run.w.state(t)) for t in BREAKERS)))
        stray = sorted(rel for rel in BASE if "STRAY-" in (run.w.show("main", rel) or ""))
        print("files of the base with a STRAY- line: %s" % (", ".join(stray) or "none"))
    bad = failing(run)
    for test in sorted(bad):
        for p in run.problems[test]:
            print("  [%s] %s" % (test, p))
    for name in CASES[:3]:
        print(("FAIL " if name in bad else "PASS ") + name + " (the breakers alone, %s)" % args.breakers)
    print("PARALLEL_SERIAL_RESULT %s breakers=%s in %.0fs" % ("FAIL" if bad else "PASS", args.breakers, time.monotonic() - t0))
    return 1 if bad else 0


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", type=int, action="append", help="run this seed again (as drawn); may be repeated")
    parser.add_argument("--long", action="store_true", help="the long set: twenty seeds (also UAK_PARALLEL_SERIAL=long)")
    parser.add_argument("--case", choices=CASES)
    parser.add_argument("--tasks", help="only these tasks (from a shrunk failure), e.g. HACK-003,HACK-011")
    parser.add_argument("--width", type=int, help="processes per wave (1 = one at a time)")
    parser.add_argument("--no-shrink", action="store_true", help="on a failure, print it and stop (no search for the smallest order)")
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--breakers", choices=("free", "queued", "adopted"),
                        help="only the two breakers, in a world of their own: free, or one forced window (UAK-480)")
    parser.add_argument("--keep", type=Path, help="with --breakers: leave the world in this folder (it must not exist)")
    args = parser.parse_args()
    if args.breakers:
        return breakers_main(args)
    long_set = args.long or os.environ.get("UAK_PARALLEL_SERIAL", "").lower() == "long"
    seeds = args.seed or (LONG_SEEDS if long_set else SHORT_SEEDS)
    label = "seeds %s" % ",".join(map(str, args.seed)) if args.seed else ("long" if long_set else "short")
    tasks = args.tasks.split(",") if args.tasks else list(ALL_TASKS)
    bad = [t for t in tasks if t not in TASKS or t in STRAY or t in CLAIM_ONLY]
    if bad:
        print("unknown tasks: %s" % bad)
        return 2
    wanted = [c for c in CASES if not args.case or c == args.case]
    checks_keys = list(MUTANTS)
    reduced = None
    breakers = BREAKERS
    if os.name == "nt" and not long_set and not args.seed and not args.tasks:
        # The whole short set took 471 s on Windows (before the cut of the first review), over the 300 s past which a failing file is
        # not run again (test_ci_shards: no_file_takes_more_than_300_s_on_windows). So the short set there is the three tasks
        # that meet (003 and 011 on one function, 011 and 017 on a directory and a file under it) with the kills, the two
        # merges at once, and the self-checks that only claim (every rule of the overlap reading, one way and the other); the
        # breakers and the self-checks that build and merge (region, lock, join, ours, split) run on Linux and macOS. Said, never silent.
        tasks = ["HACK-003", "HACK-011", "HACK-017"]
        breakers = ()
        checks_keys = list(CHEAPEST)
        skipped = [k for k in MUTANTS if k not in CHEAPEST]
        reduced = ("windows short set: 3 of %d tasks (%s), no breakers (HACK-015, HACK-016), %d of %d self-checks (not %s); "
                   "--long runs everything" % (len(ALL_TASKS), ", ".join(tasks), len(CHEAPEST), len(MUTANTS), ", ".join(skipped)))
    totals = collections.defaultdict(list)
    started = time.monotonic()
    if reduced:
        print("NOTE " + reduced, flush=True)
    print("PARALLEL_SERIAL %s: seeds %s, %d tasks, %d agents + %d reviewers (python3 %s --seed N reruns one; --long runs twenty)" % (
        label, ",".join(map(str, seeds)), len(tasks), AGENTS, len(REVIEWERS), Path(__file__).name), flush=True)
    failed = None
    # UAK-438: a macOS job once printed its last seed line and then nothing for 24 minutes. Normal runs take 564 s at most (the timing
    # file: ci 564, windows 311) and the step's own bound is 5100 s (--bound in test.yml): a hang is told by a traceback of every thread
    # on stderr at 1500 s, then the run goes on (exit=False). A normal end cancels it.
    faulthandler.dump_traceback_later(1500, exit=False, file=sys.stderr)
    with tempfile.TemporaryDirectory(prefix="uak-parallel-serial-") as tmp:
        r = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        # The two merges at once and the self-checks are worlds of their own (their own remote, their own clones): they run
        # while the seed's main run waits on its stalled pushes and its queue, two of them at a time.
        side = concurrent.futures.ThreadPoolExecutor(max_workers=2)
        checks = side.submit(the_checks_can_fail, r, checks_keys) if "the_checks_can_fail" in wanted else None
        for seed in seeds:
            t0 = time.monotonic()
            two = None
            if "two_merges_at_once_write_the_base_once" in wanted:
                two = (side.submit(timed, two_merges, r, seed), 0)
            if [c for c in wanted if c in CASES[:4]]:
                plan = Plan(seed, tasks, width=args.width, breakers=breakers)
                print(plan.describe(), flush=True)
                run = run_world(r, "seed-%s" % seed, plan)
                for name in CASES[:4]:
                    totals[name].append("seed %s %d steps" % (seed, len(run.log)))
                    if run.problems.get(name):
                        totals[name + "!"] += run.problems[name]
                print("seed %s: %.0fs, %d steps in %d waves, %d clock jumps, rows joined: %s, a merge makes %s pushes, killed (SIGKILL): %s" % (
                    seed, time.monotonic() - t0, len(run.log), run.wave, run.jumps, ",".join(run.joined) or "none", run.merge_pushes,
                    ", ".join(run.kill_report)), flush=True)
                if failing(run):
                    failed = (seed, run)
            if two:
                (problems, log), took = two[0].result()
                totals["two_merges_at_once_write_the_base_once"].append("seed %s" % seed)
                print("two merges at once, seed %s: %.0fs, %s" % (seed, took, "ok" if not problems else "FAILED"), flush=True)
                if problems:
                    totals["two_merges_at_once_write_the_base_once!"] += problems
                    print("\n".join(["SEED %s: two merges at the same instant" % seed] + problems + log))
                    print("reproduce: python3 kit/.uak/tests/test_parallel_serial.py --seed %s --case two_merges_at_once_write_the_base_once" % seed)
                    failed = failed or (seed, None)
            if failed:
                break
        if failed and failed[1] is not None:
            print(report(failed[0], failed[1], r, tasks, breakers, shrink_it=not args.no_shrink))
        if checks:
            print("WAIT checks.result()", flush=True)
            try:
                problems, lines = checks.result()
            except Failure as exc:
                problems, lines = [str(exc)], []
            print("WAIT checks.result() done", flush=True)
            totals["the_checks_can_fail"].append("seed 0")
            print("\n".join(lines))
            print("the checks can fail: %d detectors, %s" % (len(checks_keys), "ok" if not problems else "FAILED"), flush=True)
            totals["the_checks_can_fail!"] += problems
        print("WAIT side.shutdown()", flush=True)
        side.shutdown()
        print("WAIT side.shutdown() done", flush=True)
    faulthandler.cancel_dump_traceback_later()
    ok_all = True
    for name in wanted:
        if name == "a_killed_step_leaves_nothing_between" and name not in totals:
            continue
        errs = totals.get(name + "!", [])
        ran = totals.get(name, [])
        ok = not errs and bool(ran)
        ok_all &= ok
        if ok:
            note = "%d seeds: %s" % (len(ran), ",".join(x.split()[1] for x in ran if x.startswith("seed")))
        elif errs:
            note = str(errs[:2])[:800]
        else:   # never ran: say why, not an empty list
            if not failed:
                note = "not run: nothing asked for it"
            elif failed[1] is None:
                note = "not run: stopped at seed %s, where the two merges at once case failed" % failed[0]
            else:
                note = "not run: stopped at seed %s before it, on: %s" % (failed[0], "; ".join(
                    "%s: %s" % (k, v[0][:200]) for k, v in sorted(failed[1].problems.items()) if v)[:400])
        print(("PASS " if ok else "FAIL ") + name + " (%s)" % note)
    if reduced and "two_merges_at_once_write_the_base_once" not in wanted:
        print("SKIP two_merges_at_once_write_the_base_once (%s)" % reduced)
    secs = time.monotonic() - started
    print("PARALLEL_SERIAL_RESULT %s %s seeds=%d tasks=%d in %.0fs%s" % (
        "PASS" if ok_all and not failed else "FAIL", label, len(seeds), len(tasks), secs,
        (" (" + reduced + ")") if reduced else ("" if long_set or args.seed else " (the short set; --long or UAK_PARALLEL_SERIAL=long runs twenty seeds)")))
    return 0 if ok_all and not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
