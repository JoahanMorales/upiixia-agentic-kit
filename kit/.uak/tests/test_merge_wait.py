#!/usr/bin/env python3
"""UAK-274: `uak merge ID --wait` waits for the forge's runs of the train's candidate and lands, or reports exactly as a
second `uak merge ID` does today.

  merge_wait_lands_when_the_forge_turns_green  Merge-Engine: ci: the first round pushes the candidate and answers
                                         MERGE_WAIT … TRAIN; the rounds after it say nothing while their answer is the
                                         same, one progress line once 5 min have passed on the wait's clock, and the
                                         round after the runs turn green lands (OK merge, exit 0, the base IS the
                                         candidate), printing that round's answer
  merge_wait_returns_at_once_without_an_approval  an answer that waiting cannot change (no approval on the current
                                         SHA) is printed once, with its exit code, and the wait ends without sleeping:
                                         the same lines as a plain merge; with Merge-Engine: human, one merge as today
                                         and one line that there is nothing to wait for
  merge_wait_stops_at_the_train_bound    the forge never answers: with the wait's clock still, it stops after
                                         Merge-Train-Wait-Seconds / interval + 2 rounds; with the clock past the bound,
                                         after one more round; MERGE_WAIT, exit 3, nobody sent to the human by the wait
  merge_wait_holds_nothing_while_it_sleeps  between rounds: no lock on claims, no temp folder, no process but the wait
                                         and its sleep; another agent's claim, a review and the merge of another task
                                         go through meanwhile
  a_killed_wait_leaves_the_next_merge_as_today  killed (SIGKILL to its group) in its sleep: nothing left, the next merge
                                         goes on with the candidate; a TERM to the wait during a round's forge read: the
                                         round ends as a merge does and the wait exits, nothing else; SIGKILL to the
                                         group during a read is a killed merge of today (the next one starts again and
                                         goes on); the forge green, the next merge lands
  a_stale_candidate_ends_as_the_next_merge_does  the base moves while the wait sleeps: the next round drops the
                                         candidate and builds a new one, as a second merge does today, and the wait
                                         lands it once its runs are green
  merge_without_wait_is_unchanged        without --wait: one_task_is_merged_as_today of test_merge_train.py passes
                                         unchanged (its forge cases run in that file on every pull request, and every
                                         case here compares a plain merge with the wait); --wait is no flag of another
                                         command; the MCP tool uak_merge does not pass it
  the_registry_skips_its_block_markers   the block markers of commands.tsv are comment lines every reader skips:
                                         `uak help`, gen_registry.py's checks and uak-mcp's registry, with the block in
                                         place, and the second `merge` row only adds a usage line

Real Git, real `uak` (claims review mode) on local bare remotes; the forge is test_merge_train.py's `gh` stand-in. The
wait's clock is `date +%s`: a test puts a `date` first in PATH that prints the seconds of a file it controls (no
variable of the kit). The interval is UAK_MERGE_WAIT_EVERY (1 to 3 s here; a case that sets more kills the wait or
expects no sleep). Windows runs the registry, the at-once and the unchanged cases only: the holds-nothing and killed cases
signal the wait's process group and read it with ps (none on Windows), and the green, bound and stale cases take about
30 s each here, minutes on Windows, past its 300 s per file. Each case it does not run prints SKIP and is counted.
Standard library only. Run: python3 kit/.uak/tests/test_merge_wait.py [--case NAME] [--package KIT]."""
import argparse
import concurrent.futures
import os
import re
import signal
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_merge_train as mt  # noqa: E402
from test_hack import Failure, expect  # noqa: E402
from test_merge_train import CI_PROJECT, GH_PR, TRAIN_PROJECT, board, main_of, merge, ship, show, state  # noqa: E402
from test_region_claims import PR, both, field, rmtree, uak  # noqa: E402

WINDOWS = os.name == "nt"
T0 = 2000000000
# First in PATH: `date +%s` prints the clock file when the test made one (the wait's clock), else the real date; `gh`
# stops inside a forge read while the file `hold` exists (a kill during a read), else the stand-in answers.
DATE_SHIM = """#!/bin/sh
if [ "${1:-}" = +%s ] && [ -n "${UAK_TEST_CLOCK:-}" ] && [ -f "$UAK_TEST_CLOCK" ]; then cat "$UAK_TEST_CLOCK"; exit 0; fi
PATH=${PATH#*:}; exec date "$@"
"""
GH_SHIM = """#!/bin/sh
if [ "${1:-}" = api ] && [ -f "$MOCK_DIR/hold" ]; then
  touch "$MOCK_DIR/inside-read"
  while [ -f "$MOCK_DIR/hold" ]; do sleep 0.1; done
fi
PATH=${PATH#*:}; exec gh "$@"
"""
_skips = []


class Skip(Exception):
    """A case that cannot run here: printed SKIP and counted in the result line, never PASS."""
PACKAGE = Path(__file__).resolve().parents[2]
SCRIPTS = Path(__file__).resolve().parents[3] / "scripts"


def runner(scratch):
    r = mt.runner(scratch)
    shim = scratch / "shim"
    shim.mkdir()
    for name, text in (("date", DATE_SHIM), ("gh", GH_SHIM)):
        (shim / name).write_text(text, encoding="utf-8", newline="\n")
        os.chmod(str(shim / name), os.stat(str(shim / name)).st_mode | stat.S_IXUSR)
    r.env["PATH"] = shim.as_posix() + os.pathsep + r.env["PATH"]
    r.env["UAK_TEST_CLOCK"] = (scratch / "clock").as_posix()
    r.waits = []
    return r


def clock(r, value):
    p = Path(r.env["UAK_TEST_CLOCK"])
    if value is None:
        if p.exists():
            p.unlink()
    else:
        p.write_text("%d\n" % value, encoding="utf-8")


class Wait:
    """`uak merge TASK --wait` in the background, its output in files (never a pipe a grandchild could hold open)."""
    n = 0

    def __init__(self, r, f, index, task, now, every, env=None):
        Wait.n += 1
        self.dir = r.scratch / ("wait-%d" % Wait.n)
        self.tmp = self.dir / "tmp"
        self.tmp.mkdir(parents=True)
        e = r.env.copy()
        e.update({"UAK_AGENT": "agent-%d" % (index + 1), "UAK_NOW": str(now), "UAK_REMOTE": "origin", "UAK_HUMAN": "",
                  "UAK_MERGE_WAIT_EVERY": str(every), "TMPDIR": self.tmp.as_posix()})
        e.update(env or {})
        self.out_path, self.err_path = self.dir / "out", self.dir / "err"
        self.out, self.err = open(str(self.out_path), "wb"), open(str(self.err_path), "wb")
        kw = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if WINDOWS else {"start_new_session": True}
        self.t0 = time.monotonic()
        self.p = subprocess.Popen([r.bash, ".uak/bin/uak", "merge", task, "--wait"], cwd=str(f.worktrees[index]), env=e,
                                  stdin=subprocess.DEVNULL, stdout=self.out, stderr=self.err, **kw)
        r.waits.append(self)  # killed when its case ends, passed or failed: a wait left running would go on for hours
        self.rc = None

    def text(self):
        return self.out_path.read_text(encoding="utf-8", errors="replace")

    def errors(self):
        return self.err_path.read_text(encoding="utf-8", errors="replace")

    def until(self, pred, what, timeout=300):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if pred():
                return
            if self.p.poll() is not None:
                expect(pred(), "%s: the wait ended first (exit %s): %s %s" % (what, self.p.returncode, self.text(), self.errors()))
                return
            time.sleep(0.05)
        self.killpg(signal.SIGKILL if not WINDOWS else None)
        raise Failure("%s: not within %d s: %s %s" % (what, timeout, self.text(), self.errors()))

    def finish(self, timeout=300):
        try:
            self.rc = self.p.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            self.killpg(signal.SIGKILL if not WINDOWS else None)
            raise Failure("the wait did not end within %d s: %s %s" % (timeout, self.text(), self.errors()))
        finally:
            self.out.close()
            self.err.close()
        return self.rc

    def killpg(self, sig):
        if self.p.poll() is not None:
            return
        if WINDOWS:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(self.p.pid)], capture_output=True)
        else:
            try:
                os.killpg(self.p.pid, sig)
            except OSError:
                pass
        self.p.wait()

    def group(self):
        """The commands running in the wait's process group (its session), by name."""
        out = subprocess.run(["ps", "-A", "-o", "pgid=", "-o", "comm="], capture_output=True, text=True).stdout
        return sorted(os.path.basename(c.strip().split()[0]) for g, c in
                      (l.strip().split(None, 1) for l in out.splitlines() if len(l.split()) >= 2) if g == str(self.p.pid))

    def temp_left(self):
        return sorted(p.name for p in self.tmp.iterdir())


def ci_board(r, name, count=1, project=CI_PROJECT):
    f = board(r, name, count, project=project, forge=True)
    f.pr = GH_PR
    return f


def reads_of(r, cand):
    calls = Path(r.env["MOCK_DIR"]) / "calls"
    text = calls.read_text(encoding="utf-8") if calls.exists() else ""
    return text.count("commits/%s/check-runs" % cand)


def green(r, cand):
    (Path(r.env["MOCK_DIR"]) / ("checks-" + cand)).write_text("build|completed|success\n", encoding="utf-8")


def lock_on_claims(r, f):
    return r.g(f.remote, "ls-tree", "--name-only", "claims", "queue/merge-lock.md").stdout.strip()


def first_wait(w, task):
    w.until(lambda: ("MERGE_WAIT %s | TRAIN: " % task) in w.text(), "the first answer is a wait on the forge")


def wait_lines(text, task):
    return [l for l in text.splitlines() if l.startswith("MERGE_WAIT %s | " % task)]


# ------------------------------------------------------------------------------------------------------------- tests
def merge_wait_lands_when_the_forge_turns_green(r):
    f = ci_board(r, "wait-green")
    ship(r, f, 0, "HACK-001", 1000100, approve_now=1000200)
    clock(r, T0)
    w = Wait(r, f, 0, "HACK-001", 1003000, every=1)
    first_wait(w, "HACK-001")
    cand = field(show(r, f, "queue/train.md"), "Candidate")
    expect(cand and main_of(r, f) == f.main_head, "the candidate is on the forge and the base stays: " + w.text())
    per = reads_of(r, cand)
    expect(per >= 1, "the first round read the candidate's runs")
    # Rounds with the same answer: nothing more is printed.
    w.until(lambda: reads_of(r, cand) >= 3 * per, "three rounds")
    expect(len(wait_lines(w.text(), "HACK-001")) == 1, "the same answer is printed once: " + w.text())
    # Five minutes on the wait's clock: one progress line, then none until five more.
    clock(r, T0 + 301)
    w.until(lambda: "still waiting for the forge" in w.text(), "a progress line")
    seen = reads_of(r, cand)
    w.until(lambda: reads_of(r, cand) >= seen + 2 * per, "two rounds after the progress line")
    progress = [l for l in w.text().splitlines() if "still waiting for the forge" in l]
    expect(progress == ["MERGE_WAIT HACK-001 | still waiting for the forge: 5 of 180 min"], "one progress line: %r" % progress)
    green(r, cand)
    rc = w.finish()
    text = w.text()
    expect(rc == 0, "the round after the runs turn green lands: exit %s: %s %s" % (rc, text, w.errors()))
    expect(("OK merge HACK-001 | INTEGRATED | %s |" % cand) in text and "TRAIN: goes on with candidate %s" % cand in text,
           "that round's answer is printed: " + text)
    expect(main_of(r, f) == cand and state(r, f, "HACK-001") == "INTEGRATED", "the base IS the candidate")
    expect(text.splitlines()[-1].startswith("TRAIN: 1 task(s) landed in one push (HACK-001); main is %s" % cand),
           "the landing round's lines, as a second merge prints them: " + text)
    return "candidate %s landed after %d rounds; one progress line" % (cand[:12], reads_of(r, cand) // per)


def merge_wait_returns_at_once_without_an_approval(r):
    f = ci_board(r, "wait-unapproved")
    out = uak(r, f, 0, "claim", "HACK-001", "--branch", f.branches[0], "--worktree", f.worktrees[0].as_posix(),
              "--next", "Implement it", now=1000100)
    expect(out.returncode == 0, "claim: " + both(out))
    mt.write(f.worktrees[0], "src/a.txt", "ready-HACK-001\n")
    r.g(f.worktrees[0], "add", "-A")
    r.g(f.worktrees[0], "commit", "-q", "-m", "Implement HACK-001")
    r.g(f.worktrees[0], "push", "-q", "origin", f.branches[0])
    out = uak(r, f, 0, "done", "HACK-001", "--pr", f.pr, "--evidence", "Fixture acceptance", now=1000101)
    expect(out.returncode == 0, "done: " + both(out))
    w = Wait(r, f, 0, "HACK-001", 1000200, every=600)
    rc = w.finish(timeout=400)
    took = time.monotonic() - w.t0
    plain = merge(r, f, 0, "HACK-001", now=1000200)
    expect(rc == 3 == plain.returncode, "the answer's exit code: %s (plain %s): %s" % (rc, plain.returncode, w.text()))
    expect(w.text() == plain.stdout and "MERGE_WAIT HACK-001 | " in plain.stdout and "approv" in plain.stdout,
           "the plain merge's lines, once: %r vs %r" % (w.text(), plain.stdout))
    expect(took < 300, "no sleep of 600 s: %.0f s" % took)
    expect("queue/merge-lock.md" not in lock_on_claims(r, f), "no lock")
    # Merge-Engine: human: one merge as today, and one line that there is nothing to wait for.
    h = board(r, "wait-human", 1, project=TRAIN_PROJECT)
    h.pr = PR
    ship(r, h, 0, "HACK-001", 1000100, approve_now=1000200)
    w = Wait(r, h, 0, "HACK-001", 1003000, every=600)
    rc = w.finish(timeout=400)
    lines = w.text().splitlines()
    expect(rc == 0 and state(r, h, "HACK-001") == "INTEGRATED", "it lands as today: %s %s" % (w.text(), w.errors()))
    expect(lines[0] == "OK merge HACK-001 | INTEGRATED | %s | review judge | atomic claims+main" % main_of(r, h),
           "today's line first: %r" % lines)
    expect(len(lines) == 2 and "nothing to wait for" in lines[1] and "Merge-Engine" in lines[1], "then one line: %r" % lines)
    return "no approval: %.0f s, the plain merge's lines; human engine: landed + %r" % (took, lines[1][:60])


def merge_wait_stops_at_the_train_bound(r):
    bound = 3
    f = ci_board(r, "wait-bound", project=CI_PROJECT + "Merge-Train-Wait-Seconds: %d\n" % bound)
    ship(r, f, 0, "HACK-001", 1000100, approve_now=1000200)
    # The wait's clock still (the round count is the only bound left): bound / interval + 2 rounds.
    clock(r, T0)
    w = Wait(r, f, 0, "HACK-001", 1003000, every=1)
    first_wait(w, "HACK-001")
    cand = field(show(r, f, "queue/train.md"), "Candidate")
    per = reads_of(r, cand)
    rc = w.finish(timeout=400)
    text = w.text()
    rounds = reads_of(r, cand) // per
    expect(rc == 3 and rounds == bound // 1 + 2, "stopped after %d rounds (exit %s): %s %s" % (rounds, rc, text, w.errors()))
    last = text.splitlines()[-1]
    expect(last.startswith("MERGE_WAIT HACK-001 | ") and "Merge-Train-Wait-Seconds" in last and "%d round" % rounds in last,
           "the last line says why it stopped: %r" % last)
    expect("MERGE_HUMAN" not in text and state(r, f, "HACK-001") == "REVIEW", "nobody to the human: " + text)
    expect(field(show(r, f, "queue/train.md"), "State") == "TESTING" and main_of(r, f) == f.main_head, "the train waits")
    # The clock past the bound after the first round: one more round, then it stops.
    before = reads_of(r, cand)
    w = Wait(r, f, 0, "HACK-001", 1003000, every=2)
    w.until(lambda: "TRAIN: goes on with candidate" in w.text(), "the first round")
    clock(r, T0 + bound)
    rc = w.finish(timeout=400)
    more = (reads_of(r, cand) - before) // per
    expect(rc == 3 and more == 2, "the bound passed: one more round (%d rounds, exit %s): %s" % (more, rc, w.text()))
    return "%d rounds with a still clock (bound %d s, interval 1 s); 2 with the clock past it" % (rounds, bound)


def merge_wait_holds_nothing_while_it_sleeps(r):
    if WINDOWS:
        raise Skip("no process group to signal or read on Windows")
    f = ci_board(r, "wait-nothing", count=3)
    ship(r, f, 0, "HACK-001", 1000100, approve_now=1000200)
    w = Wait(r, f, 0, "HACK-001", 1003000, every=120, env={"UAK_BLACKBOX": "off"})
    first_wait(w, "HACK-001")
    time.sleep(0.5)
    expect(w.group() == ["bash", "sleep"], "in its sleep only the wait and its sleep run: %s" % w.group())
    expect(w.temp_left() == [], "no temp folder: %s" % w.temp_left())
    expect(lock_on_claims(r, f) == "", "no lock on claims")
    # Another agent's claim, a review and the merge of another task go through meanwhile.
    out = uak(r, f, 1, "claim", "HACK-002", "--branch", f.branches[1], "--worktree", f.worktrees[1].as_posix(),
              "--next", "Implement it", now=1003010)
    expect(out.returncode == 0, "a claim goes through: " + both(out))
    ship(r, f, 2, "HACK-003", 1003020, approve_now=1003030)
    out = merge(r, f, 2, "HACK-003", now=1003040)
    expect(out.returncode == 3 and "waits for the next candidate" in both(out) and "MERGE_BUSY" not in both(out),
           "the merge of another task goes through: " + both(out))
    expect(w.group() == ["bash", "sleep"] and len(wait_lines(w.text(), "HACK-001")) == 1, "still in the same sleep: %s" % w.group())
    w.killpg(signal.SIGTERM)
    expect(w.p.returncode != 0 and w.temp_left() == [], "a TERM in the sleep ends it at once, nothing left: %s" % w.temp_left())
    w.finish()
    return "only bash+sleep, no temp folder, no lock; claim, review and merge of HACK-003 went through"


def a_killed_wait_leaves_the_next_merge_as_today(r):
    if WINDOWS:
        raise Skip("no process group to signal on Windows")
    mock = Path(r.env["MOCK_DIR"])
    f = ci_board(r, "wait-killed")
    ship(r, f, 0, "HACK-001", 1000100, approve_now=1000200)
    # SIGKILL to the whole group in its sleep.
    w = Wait(r, f, 0, "HACK-001", 1003000, every=120)
    first_wait(w, "HACK-001")
    cand = field(show(r, f, "queue/train.md"), "Candidate")
    time.sleep(0.5)
    w.killpg(signal.SIGKILL)
    w.finish()
    expect(w.temp_left() == [] and lock_on_claims(r, f) == "", "killed in its sleep: nothing left: %s" % w.temp_left())
    out = merge(r, f, 0, "HACK-001", now=1003100)
    text = both(out)
    expect(out.returncode == 3 and "TRAIN: goes on with candidate %s" % cand in text and "starts again" not in text
           and ("MERGE_WAIT HACK-001 | TRAIN: candidate %s" % cand) in text, "the next merge goes on as today: " + text)
    # A TERM to the wait while a round is inside a forge read: the round ends as a merge does, then the wait exits.
    (mock / "hold").write_text("", encoding="utf-8")
    w = Wait(r, f, 0, "HACK-001", 1003200, every=1)
    w.until(lambda: (mock / "inside-read").exists(), "a round inside a forge read")
    expect(lock_on_claims(r, f) != "", "the round holds the merge lock while it reads")
    os.kill(w.p.pid, signal.SIGTERM)
    time.sleep(1.5)
    expect(w.p.poll() is None, "the wait lets its round finish")
    (mock / "hold").unlink()
    (mock / "inside-read").unlink()
    rc = w.finish()
    expect(rc != 0 and w.temp_left() == [], "then it exits: %s %s" % (rc, w.temp_left()))
    expect(lock_on_claims(r, f) == "" and state(r, f, "HACK-001") == "REVIEW", "the round let the lock go")
    expect(field(show(r, f, "queue/HACK-001.md"), "State") == "WAITING", "not sent to the human: " + show(r, f, "queue/HACK-001.md"))
    reads = reads_of(r, cand)
    time.sleep(2)
    expect(reads_of(r, cand) == reads, "no round after the TERM")
    out = merge(r, f, 0, "HACK-001", now=1003300)
    expect(out.returncode == 3 and "TRAIN: goes on with candidate %s" % cand in both(out) and "starts again" not in both(out),
           "the next merge goes on as today: " + both(out))
    # SIGKILL to the whole group inside a read: a merge killed as today (its lock taken back by the next one).
    (mock / "hold").write_text("", encoding="utf-8")
    w = Wait(r, f, 0, "HACK-001", 1003400, every=1)
    w.until(lambda: (mock / "inside-read").exists(), "a round inside a forge read")
    w.killpg(signal.SIGKILL)
    w.finish()
    (mock / "hold").unlink()
    (mock / "inside-read").unlink()
    out = merge(r, f, 0, "HACK-001", now=1003500)
    text = both(out)
    expect(out.returncode == 3 and "TRAIN: starts again: an earlier merge by agent-1 of HACK-001 was stopped" in text
           and "TRAIN: goes on with candidate %s" % cand in text, "a killed merge of today: " + text)
    green(r, cand)
    out = merge(r, f, 0, "HACK-001", now=1003600)
    expect(out.returncode == 0 and main_of(r, f) == cand, "green: the next merge lands: " + both(out))
    return "killed in its sleep, TERMed and killed inside a read: the next merge went on; landed %s" % cand[:12]


def a_stale_candidate_ends_as_the_next_merge_does(r):
    f = ci_board(r, "wait-stale")
    ship(r, f, 0, "HACK-001", 1000100, approve_now=1000200)
    w = Wait(r, f, 0, "HACK-001", 1003000, every=3)
    first_wait(w, "HACK-001")
    old = field(show(r, f, "queue/train.md"), "Candidate")
    # The base moves (a commit of nobody's task) while the wait sleeps.
    mt.write(f.seed, "README.md", "moved\n")
    r.g(f.seed, "add", "-A")
    r.g(f.seed, "commit", "-q", "-m", "Move the base")
    r.g(f.seed, "push", "-q", "origin", "main")
    moved = main_of(r, f)
    w.until(lambda: "TRAIN: starts again: main moved since the candidate was built" in w.text(), "the next round drops it")
    w.until(lambda: field(show(r, f, "queue/train.md"), "Candidate") not in ("", old), "a new candidate")
    new = field(show(r, f, "queue/train.md"), "Candidate")
    expect(field(show(r, f, "queue/train.md"), "Base") == moved, "built on the moved base")
    green(r, new)
    rc = w.finish()
    text = w.text()
    expect(rc == 0 and main_of(r, f) == new and state(r, f, "HACK-001") == "INTEGRATED", "the new one lands: %s %s" % (text, w.errors()))
    expect(("MERGE_WAIT HACK-001 | TRAIN: candidate %s" % new) in text, "the new candidate's answer was printed: " + text)
    return "old %s dropped, new %s landed" % (old[:12], new[:12])


def merge_without_wait_is_unchanged(r):
    # --wait is a flag of merge only; a word that is not --wait is refused as before.
    f = board(r, "wait-flags", 1)
    for args, word in ((("status", "--wait"), "--wait"), (("merge", "HACK-001", "--wat"), "--wat")):
        out = uak(r, f, 0, *args, now=1000100)
        expect(out.returncode != 0 and word in both(out), "%s is refused as before: %s" % (" ".join(args), both(out)))
    # The MCP tool uak_merge runs `uak merge ID`, without the flag.
    code = ("import importlib.machinery, importlib.util, json, sys\n"
            "l = importlib.machinery.SourceFileLoader('m', sys.argv[1]); s = importlib.util.spec_from_loader('m', l)\n"
            "m = importlib.util.module_from_spec(s); l.exec_module(m)\n"
            "print(json.dumps(m.TOOL_BY_NAME['uak_merge'][4]({'task': 'HACK-001'})))\n")
    out = subprocess.run([sys.executable, "-c", code, str(PACKAGE / ".uak/bin/uak-mcp")], capture_output=True, text=True)
    expect(out.returncode == 0 and out.stdout.strip() == '["uak", "merge", "HACK-001"]', "uak_merge: %s %s" % (out.stdout, out.stderr))
    case = "one_task_is_merged_as_today"
    out = subprocess.run([sys.executable, str(Path(mt.__file__).resolve()), "--case", case, "--package", str(PACKAGE)],
                         capture_output=True, text=True, timeout=900)
    expect(out.returncode == 0 and "PASS %s" % case in out.stdout, "test_merge_train %s: %s %s" % (case, out.stdout[-3000:], out.stderr[-2000:]))
    return "%s of test_merge_train.py passes; --wait refused elsewhere; uak_merge passes no flag" % case


def the_registry_skips_its_block_markers(r):
    tsv = (PACKAGE / ".uak/bin/lib/commands.tsv").read_text(encoding="utf-8").splitlines()
    begin = [i for i, l in enumerate(tsv) if "uak-region:begin cmd-merge-wait" in l]
    end = [i for i, l in enumerate(tsv) if "uak-region:end cmd-merge-wait" in l]
    expect(len(begin) == 1 == len(end) and begin[0] < end[0], "the block is marked once: %s %s" % (begin, end))
    expect(all(tsv[i].startswith("#") for i in begin + end), "its markers are comment lines")
    inside = [l.split("\t") for l in tsv[begin[0] + 1:end[0]]]
    expect(len(inside) == 1 and inside[0][:5] == ["merge", "-", "-", "-", "-"] and inside[0][5].startswith("merge ID --wait"),
           "it holds a second merge row that only adds a usage line: %r" % inside)
    expect(tsv[begin[0] - 1].startswith("merge\tmerge_run\t"), "right after the merge row")
    # `uak help`: the usage lines, no marker.
    out = r.run([r.bash, str(PACKAGE / ".uak/bin/uak"), "help"], cwd=str(r.scratch), allowed=None)
    lines = out.stdout.splitlines()
    expect(out.returncode == 0 and "merge ID" in lines and any(l.startswith("merge ID --wait") for l in lines),
           "uak help lists both merge lines: %s" % out.stdout[-2000:])
    expect(not any("uak-region" in l or l.startswith("#") for l in lines), "no marker in uak help")
    # UAK_MERGE_ENGINE: this engine itself, not the main checkout's (a kit inside a worktree hands merge to it).
    out = r.run([r.bash, str(PACKAGE / ".uak/bin/uak"), "merge", "--help"], cwd=str(r.scratch), env={"UAK_MERGE_ENGINE": "1"}, allowed=None)
    expect(out.stdout.splitlines()[:2] == ["merge ID", inside[0][5]], "uak merge --help: %r" % out.stdout)
    out = r.run([r.bash, str(PACKAGE / ".uak/bin/uak"), "merg", "HACK-001"], cwd=str(r.scratch), allowed=None)
    expect("Did you mean: merge" in both(out) and "uak-region" not in both(out), "the nearest command: " + both(out))
    # uak-mcp's registry: merge routes to uak_merge, nothing from a marker.
    code = ("import importlib.machinery, importlib.util, json, sys\n"
            "l = importlib.machinery.SourceFileLoader('m', sys.argv[1]); s = importlib.util.spec_from_loader('m', l)\n"
            "m = importlib.util.module_from_spec(s); l.exec_module(m)\nprint(json.dumps(m.REGISTRY))\n")
    out = subprocess.run([sys.executable, "-c", code, str(PACKAGE / ".uak/bin/uak-mcp")], capture_output=True, text=True)
    expect(out.returncode == 0, "uak-mcp loads: " + out.stderr)
    reg = __import__("json").loads(out.stdout)
    expect(reg.get("merge") == "uak_merge" and not any(k.startswith("#") or "uak-region" in k for k in reg),
           "uak-mcp's registry: %s" % sorted(reg)[:8])
    # gen_registry.py's checks on this kit (its command index, routing rows, prose rows).
    gen = SCRIPTS / "gen_registry.py"
    if not gen.exists():
        _skips.append("gen_registry.py checks (no scripts/ next to this kit)")
        return "uak help, merge --help, the nearest command and uak-mcp skip the markers; gen_registry.py not found"
    code = ("import importlib.util, sys\nfrom pathlib import Path\n"
            "s = importlib.util.spec_from_file_location('g', sys.argv[1]); g = importlib.util.module_from_spec(s); s.loader.exec_module(g)\n"
            "k = Path(sys.argv[2]); g.ROOT = k.parent; g.BIN = k / '.uak/bin'; g.CLI = k / '.uak/docs/CLI.md'\n"
            "p = g.problems(); print('\\n'.join(p)); print([x['usage'] for x in g.rows() if x['name'] == 'merge'])\n"
            "sys.exit(1 if p else 0)\n")
    out = subprocess.run([sys.executable, "-c", code, str(gen), str(PACKAGE)], capture_output=True, text=True)
    expect(out.returncode == 0 and "merge ID --wait" in out.stdout, "gen_registry.py: %s %s" % (out.stdout, out.stderr))
    cli = (PACKAGE / ".uak/docs/CLI.md").read_text(encoding="utf-8")
    row = [l for l in cli.splitlines() if l.startswith("| `merge` |")]
    expect(len(row) == 1 and "merge ID · merge ID --wait" in row[0], "the command index joins the usages: %r" % row)
    expect(re.search(r"^\| `merge ID` \|.*`merge ID --wait`", cli, re.M), "the prose row of merge says the flag")
    return "uak help, merge --help, the nearest command, uak-mcp and gen_registry.py skip the markers"


CASES = [the_registry_skips_its_block_markers, merge_wait_returns_at_once_without_an_approval,
         merge_wait_lands_when_the_forge_turns_green, merge_wait_stops_at_the_train_bound,
         merge_wait_holds_nothing_while_it_sleeps, a_killed_wait_leaves_the_next_merge_as_today,
         a_stale_candidate_ends_as_the_next_merge_does, merge_without_wait_is_unchanged]
# Windows is about six times slower at spawning git and bash, and has no process group to signal.
WINDOWS_SET = ("the_registry_skips_its_block_markers", "merge_wait_returns_at_once_without_an_approval",
               "merge_without_wait_is_unchanged")
WINDOWS_WHY = {"merge_wait_holds_nothing_while_it_sleeps": "no process group to signal or read on Windows",
               "a_killed_wait_leaves_the_next_merge_as_today": "no process group to signal on Windows"}


def run_case(case):
    """One case in its own scratch folder; returns (the line it prints, failed, skipped). It stops only the waits it
    started: other cases may be running at the same time."""
    scratch = Path(tempfile.mkdtemp(prefix="uak-wait-"))
    t0 = time.monotonic()
    r = runner(scratch)
    try:
        said = case(r)
        return "PASS %s (%.0fs): %s" % (case.__name__, time.monotonic() - t0, said), 0, 0
    except Skip as e:
        return "SKIP %s (%s)" % (case.__name__, e), 0, 1
    except Failure as e:
        return "FAIL %s (%.0fs): %s" % (case.__name__, time.monotonic() - t0, str(e)[:6000]), 1, 0
    finally:
        for w in r.waits:
            w.killpg(signal.SIGKILL if not WINDOWS else None)
            for fh in (w.out, w.err):
                fh.close()
        rmtree(scratch)


def main():
    global PACKAGE
    parser = argparse.ArgumentParser()
    parser.add_argument("--case")
    parser.add_argument("--package", type=Path, default=PACKAGE)
    # Cases share nothing (a scratch folder, a runner and the waits each), so two run at a time where the machine has
    # the cores: macOS took 258 s one after the other (CI run 47259086670), over the 300 s a re-run is given.
    parser.add_argument("--jobs", type=int, default=1 if WINDOWS else 2)
    args = parser.parse_args()
    PACKAGE = args.package.resolve()
    mt.PACKAGE = PACKAGE
    failed = skipped = 0
    todo = []
    for case in CASES:
        if args.case and case.__name__ != args.case:
            continue
        if WINDOWS and not args.case and case.__name__ not in WINDOWS_SET:
            skipped += 1
            print("SKIP %s (%s)" % (case.__name__, WINDOWS_WHY.get(case.__name__, "minutes on Windows, past its 300 s per file")),
                  flush=True)
            continue
        todo.append(case)
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, args.jobs)) as pool:
        for line, f, s in pool.map(run_case, todo):
            print(line, flush=True)
            failed, skipped = failed + f, skipped + s
    skipped += len(_skips)
    why = list(_skips)
    print("MERGE_WAIT_RESULT %s failed=%d skipped=%d%s" % ("PASS" if failed == 0 else "FAIL", failed, skipped,
                                                          (" (%s)" % "; ".join(why)) if why else ""))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
