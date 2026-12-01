#!/usr/bin/env python3
"""UAK-229: the kit's promise for parallel work, proved the way a database proves a schedule serializable. Twelve tasks
whose `Paths` meet in every way the kit allows are claimed, built, handed in, reviewed and merged by four agents and two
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

The twelve tasks (HACK-001..012, every change one line with the task's ID, in its own region):
  001 whole work/src/whole_a.py          002 whole work/src/whole_b.sh        (two whole files that do not meet)
  003 funcs.py#fn_one + 011 (below)      004 funcs.py#fn_two                    (two functions of one file)
  005 consts.py#RATE   006 consts.py#LEVEL                                      (two constants of one file, UAK-222)
  007 table.md#row:alpha   008 table.md#row:beta                                (two adjacent rows of one table)
  009 notes.md#new:block:one   010 notes.md#new:block:two                       (two new blocks in one file)
  011 work/tools/ (a directory) + funcs.py#fn_one    overlaps 003 on the same function: one waits
  012 work/lib/other.py (a file outside it) + the whole of consts.py    overlaps 005 and 006: a whole file against regions
Four identities (agent-1..4) claim and build; reviewer-1 and reviewer-2 (registered in the test's own project) approve a
task they did not write. A refused claim (an overlap, or one live task per identity) is retried later in the order, as an
agent does after `uak wait`; a `merge` that finds the queue busy is retried too.

The order: from the seed, every task gets an agent and a reviewer and its steps (claim, work, done, review, merge) are put
in one random order that keeps each task's steps and each agent's tasks in sequence; the order is cut into waves of two to
six steps that run at the same time (at most 8 processes), the waves one after another. Three waves of their own hold the
kills: a claim, a `done` and a `merge`, each killed when its first push of the claims branch (or of the base, for the
merge) is stalled by the remote's pre-receive hook: the test starts the process, waits until the hook says it is inside the
push, and sends SIGKILL to the process group it created (taskkill /T on Windows). Never a process found by name.

Run: python3 kit/.uak/tests/test_parallel_serial.py            the short set of seeds (always run by CI)
     python3 kit/.uak/tests/test_parallel_serial.py --long     the long set: twenty seeds (or UAK_PARALLEL_SERIAL=long)
     python3 kit/.uak/tests/test_parallel_serial.py --seed N   one seed, again, as it was drawn
     python3 kit/.uak/tests/test_parallel_serial.py --case NAME   one of the five names
On Windows the short set is smaller (two tasks that meet, no pair of merges) because the Windows shards are full; the result line
and a NOTE say so, and --long runs everything there too.
When a seed fails: the seed, the smallest order that still fails (tasks and steps dropped while it fails, a few tries),
and the commands that reproduce it are printed, and the run stops there. The result line says which set ran and how many
seeds (PARALLEL_SERIAL_RESULT PASS short seeds=N ...). Standard library only."""
import argparse
import collections
import concurrent.futures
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
                 {"work/docs/table.md": lambda t: one_sub(t, "| `beta` | second |\n", "| `beta` | second HACK-008 |\n")}),
    "HACK-009": ("work/docs/notes.md#new:block:one",
                 {"work/docs/notes.md": lambda t: one_sub(t, "<!-- anchor one -->\n", "<!-- anchor one -->\n" + block("one", "HACK-009"))}),
    "HACK-010": ("work/docs/notes.md#new:block:two",
                 {"work/docs/notes.md": lambda t: one_sub(t, "<!-- anchor two -->\n", "<!-- anchor two -->\n" + block("two", "HACK-010"))}),
    "HACK-011": ("work/tools/, work/src/funcs.py#fn_one",
                 {"work/tools/tool.sh": lambda t: "#!/bin/sh\n# HACK-011 added this file\necho eleven\n"}),
    "HACK-012": ("work/lib/other.py, work/src/consts.py",
                 {"work/lib/other.py": lambda t: one_sub(t, "OTHER = 0\n", "OTHER = 0  # HACK-012\n")}),
}
ALL_TASKS = tuple(TASKS)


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
# pre-receive of the test's own remote. STALL (a file in the remote's directory) holds "WHAT N SECONDS": the Nth push that
# updates WHAT (claims|main) waits SECONDS inside the hook, after writing INSIDE; the test kills the pusher meanwhile.
# Nothing else changes: with no STALL file it reads the refs and exits 0.
stall=$GIT_DIR/stall
refs=$(cat)
[ -f "$stall" ] || exit 0
set -- $(cat "$stall")
what=$1; nth=$2; secs=$3
case "$refs" in *"refs/heads/$what"*) ;; *) exit 0;; esac
count=$(cat "$GIT_DIR/stall-count" 2>/dev/null || echo 0)
count=$((count + 1))
echo "$count" > "$GIT_DIR/stall-count"
[ "$count" -eq "$nth" ] || exit 0
echo "$$" > "$GIT_DIR/inside"
sleep "$secs"
exit 0
'''


class World:
    def __init__(self, r, name, tasks):
        self.r, self.tasks = r, list(tasks)
        self.clock = CLOCK0
        self.f = r.fixture(name, paths={t: TASKS[t][0] for t in self.tasks}, count=AGENTS)
        f, seed = self.f, self.f.seed
        self.remote = f.remote
        text = (seed / ".uak/TASKS.md").read_text(encoding="utf-8")
        for t in self.tasks:
            text = text.replace("## %s — Fixture verificable" % t, "## %s — Fixture verificable" % t)
        parts = text.split("## ")
        for i, part in enumerate(parts):
            for t in self.tasks:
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
        self.kill = None          # None, or [nth push to stall, seconds]
        self.tries = 0

    def __repr__(self):
        return "%s %s" % (self.kind, self.task)


class Plan:
    """What the seed draws: who builds and who reviews each task, the order of all the steps, the widths of the waves and
    the three killed steps. Nothing else is random."""

    def __init__(self, seed, tasks, kills=True, width=None):
        rng = random.Random("parallel-serial-%s" % seed)
        self.seed, self.tasks = seed, list(tasks)
        order = list(self.tasks)
        rng.shuffle(order)
        self.agent, self.reviewer, self.chain = {}, {}, collections.defaultdict(list)
        for i, task in enumerate(order):
            index = i % AGENTS if i < AGENTS else rng.randrange(AGENTS)
            self.agent[task] = "agent-%d" % (index + 1)
            self.chain[self.agent[task]].append(task)
            self.reviewer[task] = rng.choice(REVIEWERS)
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
        if kills and len(self.tasks) >= 2:
            # three different tasks when there are three; with two, one of them is killed at two of its steps
            picks = rng.sample(self.tasks, 3) if len(self.tasks) >= 3 else rng.sample(self.tasks, 2) + [rng.choice(self.tasks)]
            for kind, t in zip(("claim", "done", "merge"), picks):
                for s in steps:
                    if s.task == t and s.kind == kind:
                        s.kill = [rng.randint(1, 1), 4]
        self.kills = [(s.kind, s.task) for s in steps if s.kill]

    def describe(self):
        return "seed %s: %s | kills %s | jump after a killed merge: %s" % (
            self.seed, ", ".join("%s:%s>%s" % (t, self.agent[t], self.reviewer[t]) for t in self.tasks), self.kills, self.merge_jump)


# ---------------------------------------------------------------- the run

class Stop(Exception):
    """The run cannot go on (a step the kit should have allowed was refused, or nothing can move): a finding."""


class Run:
    def __init__(self, r, name, plan):
        self.r, self.plan = r, plan
        self.w = World(r, name, plan.tasks)
        self.problems = collections.defaultdict(list)   # test name -> sentences
        self.log = []                                    # one line per step, in the order they ran
        self.wave = 0
        self.integrated = set()
        self.claimed = {}      # task -> True once the claim is the agent's
        self.tip = {}
        self.reviewers = []
        self.lock = threading.Lock()
        self.kill_report = []
        self.jumps = 0
        for i, reviewer in enumerate(REVIEWERS):
            clone = self.w.base_dir() / ("reviewer-clone-%d" % (i + 1))
            r.g(self.w.f.base, "clone", "-q", self.w.remote, clone)
            r.g(clone, "config", "user.name", reviewer)
            r.g(clone, "config", "user.email", "reviewer@example.invalid")
            self.reviewers.append(clone)

    def say(self, line):
        with self.lock:
            self.log.append("wave %d: %s" % (self.wave, line))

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
        rem = self.w.remote
        for name in ("inside", "stall-count"):
            (rem / name).unlink() if (rem / name).exists() else None
        (rem / "stall").write_text("%s %d %d\n" % (what, nth, secs), encoding="utf-8", newline="\n")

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
                self.arm("claims", step.kill[0], step.kill[1])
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
                self.arm("claims", step.kill[0], step.kill[1])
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
                self.arm("main", step.kill[0], step.kill[1])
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
        pending = list(self.plan.steps)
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
                if s.kill:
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
            with concurrent.futures.ThreadPoolExecutor(max_workers=len(wave)) as pool:
                futs = {pool.submit(self.do, s): s for s in wave}
                for fut in concurrent.futures.as_completed(futs):
                    s = futs[fut]
                    try:
                        results[s] = fut.result()
                    except Stop:
                        raise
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
        board = {t for t in self.plan.tasks if self.w.state(t) == "INTEGRATED"}
        for t in self.plan.tasks:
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
        for t in self.plan.tasks:
            n = ids.count(t)
            if n != 1:
                self.problem("any_order_gives_what_one_after_another_gives", "%s was merged %d times (merges: %s)" % (t, n, ids))
            if w.state(t) != "INTEGRATED":
                self.problem("any_order_gives_what_one_after_another_gives", "%s ends %s, not INTEGRATED" % (t, w.state(t)))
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
            for rel in changed:
                holds = [(p, s) for p, s in paths_of(t) if p == rel or (p.endswith("/") and rel.startswith(p))]
                if any(s is None for _, s in holds):
                    continue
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
        run.finish()
    except Stop as exc:
        run.problem("any_order_gives_what_one_after_another_gives", "the run could not go on: %s" % exc)
    return run


# ---------------------------------------------------------------- two merges at the same instant

def two_merges(r, seed):
    """Two approved tasks that do not meet (drawn from the seed; the pair of adjacent rows is always the second pair),
    two `uak merge` released together. Returns (problems, log)."""
    rng = random.Random("two-merges-%s" % seed)
    free = [(a, b) for a in ALL_TASKS for b in ALL_TASKS if a < b and not overlap(a, b)]
    pair = rng.choice(free) if seed % 2 == 0 else ("HACK-007", "HACK-008")
    plan = Plan(seed, list(pair), kills=False, width=1)
    run = Run(r, "two-%s" % seed, plan)
    problems = []
    try:
        for t in pair:
            for kind in ("claim", "work", "done", "review"):
                step = Step(t, kind)
                res = run.do(step)
                if res != "ok":
                    raise Stop("%s %s: %s" % (kind, t, res))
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


# ---------------------------------------------------------------- shrinking and running seeds

CASES = ("any_order_gives_what_one_after_another_gives", "no_line_outside_a_reserve_is_changed",
         "the_board_and_the_base_agree", "a_killed_step_leaves_nothing_between", "two_merges_at_once_write_the_base_once")


def failing(run):
    return {k for k, v in run.problems.items() if v}


def shrink(r, seed, tasks, test, tries=6):
    """Fewer tasks, then one process at a time, while the same test still fails; a few tries (each is a whole run)."""
    best, width, used = list(tasks), None, 0
    for t in list(tasks):
        if used >= tries or len(best) <= 3:
            break
        cand = [x for x in best if x != t]
        used += 1
        run = run_world(r, "shrink-%s-%d" % (seed, used), Plan(seed, cand))
        if test in failing(run):
            best = cand
    if used < tries:
        run = run_world(r, "shrink-%s-serial" % seed, Plan(seed, best, width=1))
        if test in failing(run):
            width = 1
    return best, width


def report(seed, run, r, tasks):
    lines = ["", "SEED %s FAILED" % seed, run.plan.describe()]
    for test in sorted(failing(run)):
        for p in run.problems[test][:6]:
            lines.append("  [%s] %s" % (test, p))
    test = sorted(failing(run))[0]
    best, width = shrink(r, seed, tasks, test)
    lines.append("smallest order found: tasks %s%s" % (",".join(best), ", one process at a time" if width else ""))
    small = run_world(r, "shrink-final-%s" % seed, Plan(seed, best, width=width))
    lines += ["  " + l for l in small.log[-60:]]
    lines.append("reproduce: python3 kit/.uak/tests/test_parallel_serial.py --seed %s" % seed)
    lines.append("           python3 kit/.uak/tests/test_parallel_serial.py --seed %s --tasks %s%s" % (seed, ",".join(best), " --width 1" if width else ""))
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", type=int, action="append", help="run this seed again (as drawn); may be repeated")
    parser.add_argument("--long", action="store_true", help="the long set: twenty seeds (also UAK_PARALLEL_SERIAL=long)")
    parser.add_argument("--case", choices=CASES)
    parser.add_argument("--tasks", help="only these tasks (from a shrunk failure), e.g. HACK-003,HACK-011")
    parser.add_argument("--width", type=int, help="processes per wave (1 = one at a time)")
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    args = parser.parse_args()
    long_set = args.long or os.environ.get("UAK_PARALLEL_SERIAL", "").lower() == "long"
    seeds = args.seed or (LONG_SEEDS if long_set else SHORT_SEEDS)
    label = "seeds %s" % ",".join(map(str, args.seed)) if args.seed else ("long" if long_set else "short")
    tasks = args.tasks.split(",") if args.tasks else list(ALL_TASKS)
    bad = [t for t in tasks if t not in TASKS]
    if bad:
        print("unknown tasks: %s" % bad)
        return 2
    wanted = [c for c in CASES if not args.case or c == args.case]
    reduced = None
    if os.name == "nt" and not long_set and not args.seed and not args.tasks:
        # The Windows shards are full (test_ci_shards keeps the longest under 80 % of its bound): the whole short set took
        # 471 s there, and an entry above about 150 s makes that test fail. So the short set is two tasks that meet
        # (003 and 011, the same function: one waits), with the three kills, and the pair of merges is not run. Said, never silent.
        tasks = ["HACK-003", "HACK-011"]
        wanted = [c for c in wanted if c != "two_merges_at_once_write_the_base_once"]
        reduced = "windows short set: 2 of 12 tasks (HACK-003, HACK-011), no two merges at once; --long runs everything"
    totals = collections.defaultdict(list)
    started = time.monotonic()
    two_seeds = [s for s in seeds]
    if reduced:
        print("NOTE " + reduced, flush=True)
    print("PARALLEL_SERIAL %s: seeds %s, %d tasks, %d agents + %d reviewers (python3 %s --seed N reruns one; --long runs twenty)" % (
        label, ",".join(map(str, seeds)), len(tasks), AGENTS, len(REVIEWERS), Path(__file__).name), flush=True)
    failed = None
    with tempfile.TemporaryDirectory(prefix="uak-parallel-serial-") as tmp:
        r = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        for seed in seeds:
            t0 = time.monotonic()
            if wanted != ["two_merges_at_once_write_the_base_once"]:
                plan = Plan(seed, tasks, width=args.width)
                print(plan.describe(), flush=True)
                run = run_world(r, "seed-%s" % seed, plan)
                for name in CASES[:4]:
                    totals[name].append("seed %s %d steps" % (seed, len(run.log)))
                    if run.problems.get(name):
                        totals[name + "!"] += run.problems[name]
                print("seed %s: %.0fs, %d steps in %d waves, %d clock jumps, killed (SIGKILL): %s" % (seed, time.monotonic() - t0, len(run.log), run.wave, run.jumps, ", ".join(run.kill_report)), flush=True)
                if failing(run):
                    failed = (seed, run)
                    break
            if "two_merges_at_once_write_the_base_once" in wanted and seed in two_seeds:
                t1 = time.monotonic()
                problems, log = two_merges(r, seed)
                totals["two_merges_at_once_write_the_base_once"].append("seed %s" % seed)
                print("two merges at once, seed %s: %.0fs, %s" % (seed, time.monotonic() - t1, "ok" if not problems else "FAILED"), flush=True)
                if problems:
                    totals["two_merges_at_once_write_the_base_once!"] += problems
                    print("\n".join(["SEED %s: two merges at the same instant" % seed] + problems + log))
                    print("reproduce: python3 kit/.uak/tests/test_parallel_serial.py --seed %s --case two_merges_at_once_write_the_base_once" % seed)
                    failed = (seed, None)
                    break
        if failed and failed[1] is not None:
            print(report(failed[0], failed[1], r, tasks))
    ok_all = True
    for name in wanted:
        if name == "a_killed_step_leaves_nothing_between" and name not in totals:
            continue
        errs = totals.get(name + "!", [])
        ran = totals.get(name, [])
        ok = not errs and bool(ran) and not (failed and name in ("any_order_gives_what_one_after_another_gives",) and False)
        ok_all &= ok
        print(("PASS " if ok else "FAIL ") + name + " (%s)" % ("%d seeds: %s" % (len(ran), ",".join(x.split()[1] for x in ran if x.startswith("seed"))) if ok else str(errs[:2])[:800]))
    if reduced:
        print("SKIP two_merges_at_once_write_the_base_once (%s)" % reduced)
    secs = time.monotonic() - started
    print("PARALLEL_SERIAL_RESULT %s %s seeds=%d tasks=%d in %.0fs%s" % (
        "PASS" if ok_all and not failed else "FAIL", label, len(seeds), len(tasks), secs,
        (" (" + reduced + ")") if reduced else ("" if long_set or args.seed else " (the short set; --long or UAK_PARALLEL_SERIAL=long runs twenty seeds)")))
    return 0 if ok_all and not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
