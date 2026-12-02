#!/usr/bin/env python3
"""UAK-228: approved tasks are merged together, tested once, and the base is the commit that was tested.

  a_conflict_names_both_tasks            a task refused because its change meets another task's on the same lines is
                                         told which task: one CONFLICT line names both, with the file, and the task's
                                         owner gets it as a request; the MERGE_HUMAN line is today's
  approved_tasks_land_in_one_candidate   three approved tasks (two of them queued by nobody) land through one `uak merge`:
                                         one candidate, in the order of the queue, the smoke run once for all of it,
                                         every task INTEGRATED in ONE push of base and claims
  the_base_is_the_commit_that_was_tested Merge-Engine: ci: the candidate goes to a branch of its own and the base moves to
                                         exactly that commit once its runs are green; while they run the base stays, a
                                         task approved meanwhile waits for the next candidate, and the next merge says it
                                         goes on with the candidate
  a_red_candidate_sends_back_only_its_culprit  one task of four breaks the smoke: found by halves (the first half alone,
                                         then the rest), sent back to its owner with the job and the lines, the other
                                         three land; the number of test runs is bounded
  an_unstable_job_is_recorded_and_not_blamed   a Verify that fails once and passes run again alone is recorded on claims
                                         (meta/unstable.md, once) and blames nobody; on the forge (ci) the failed jobs
                                         are run again once and the job is recorded the same way
  a_task_for_the_human_leaves_the_candidate    a task with a file outside its Paths goes to the human queue with its
                                         reason; the others land, the lock is not lost
  a_killed_merge_leaves_nothing_between  the train's merge is SIGKILLed inside each of its pushes (stalled by the
                                         remote's pre-receive hook): the base and the claims are as they were or fully
                                         moved, never between; the next `uak merge` lands everything and says it starts again
  one_task_is_merged_as_today            one approved task: today's lines, record and pushes (3), no TRAIN line, in the
                                         same time as with Merge-Train-Max: 1 (today's merge) or less

Real Git, real `uak` (claims review mode) on local bare remotes; the forge is a `gh` stub in PATH that answers per commit.
Windows runs a_conflict_names_both_tasks and one_task_is_merged_as_today only (the others take over 300 s there; the
result line says what it skipped); they run on Linux and macOS.
Standard library only. Run: python3 kit/.uak/tests/test_merge_train.py [--case NAME]."""
import argparse
import os
import signal
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_hack import Failure, Runner, expect, resolve_binary  # noqa: E402
from test_review_merge import approve, judge  # noqa: E402
from test_region_claims import PR, PROJECT, both, field, rmtree, uak, write  # noqa: E402

WINDOWS = os.name == "nt"
GH_URL = "https://github.com/org/repo.git"
GH_PR = "https://github.com/org/repo/pull/1"
TRAIN_PROJECT = PROJECT + "Merge-Adopt-Seconds: 1\n"
CI_PROJECT = TRAIN_PROJECT + "Merge-Engine: ci\nMerge-Engine-Checks: build\n"
FILES = {"HACK-001": "src/a.txt", "HACK-002": "src/b.txt", "HACK-003": "src/c.txt", "HACK-004": "src/d.txt"}
HOOK = """#!/bin/sh
# Counts the pushes; armed with N, the Nth push says it is inside and waits to be killed.
echo push >> "$GIT_DIR/pushes"
if [ -f "$GIT_DIR/arm" ]; then
  n=$(cat "$GIT_DIR/arm"); c=$(wc -l < "$GIT_DIR/pushes" | tr -d ' ')
  if [ "$c" -eq "$n" ]; then touch "$GIT_DIR/inside"; sleep 120; fi
fi
exit 0
"""
# gh api .../commits/SHA/check-runs | .../status | .../actions/runs?head_sha=SHA, gh run rerun|view: per commit, from files.
GH_STUB = r"""#!/usr/bin/env bash
printf '%s\n' "$*" >> "$MOCK_DIR/calls"
[ "$1" = auth ] && exit 0
if [ "$1" = run ]; then
  case "$2" in
    rerun) printf '%s\n' "$3" >> "$MOCK_DIR/reruns"; [ ! -f "$MOCK_DIR/after-rerun" ] || cp "$MOCK_DIR/after-rerun" "$MOCK_DIR/checks-$(cat "$MOCK_DIR/rerun-sha")"; exit 0;;
    view) printf 'tests/test_x.py:12: AssertionError: the job failed here\n'; exit 0;;
  esac
  exit 1
fi
[ "$1" = api ] || exit 1
sha=$(printf '%s\n' "$2" | sed -n 's@.*/commits/\([0-9a-f]*\)/.*@\1@p;s@.*head_sha=\([0-9a-f]*\).*@\1@p' | head -n 1)
case "$2" in
  */check-runs) if [ -f "$MOCK_DIR/checks-$sha" ]; then cat "$MOCK_DIR/checks-$sha"; else cat "$MOCK_DIR/checks-default"; fi;;
  */status) echo 'pending|0';;
  */protection/required_status_checks) exit 1;;
  *actions/runs*) case "$*" in *'.id'*) [ ! -f "$MOCK_DIR/checks-$sha" ] || ! grep -q failure "$MOCK_DIR/checks-$sha" || echo "77|failure";;
                  *) echo completed;; esac;;
  *) exit 1;;
esac
"""
_results = {}


PACKAGE = Path(__file__).resolve().parents[2]


def runner(scratch):
    r = Runner(PACKAGE, scratch, resolve_binary("bash"), resolve_binary("git"))
    stub, mock = scratch / "stub", scratch / "mock"
    stub.mkdir()
    mock.mkdir()
    (stub / "gh").write_text(GH_STUB, encoding="utf-8", newline="\n")
    os.chmod(str(stub / "gh"), os.stat(str(stub / "gh")).st_mode | stat.S_IXUSR)
    r.env["PATH"] = stub.as_posix() + os.pathsep + r.env["PATH"]
    r.env["MOCK_DIR"] = mock.as_posix()
    (mock / "checks-default").write_text("build|in_progress|\n", encoding="utf-8")
    return r


def board(r, name, count, verify=None, project=TRAIN_PROJECT, forge=False):
    """`count` tasks HACK-001.. on src/a.txt.. ; the smoke counts its runs in a file outside the repository and is red
    when a file under src/ says BREAK."""
    paths = {t: FILES[t] for t in list(FILES)[:count]}
    if forge:  # the engine reads a github.com remote; git reaches the local bare repo through url.<path>.insteadOf
        remote = r.scratch / name / "remote.git"
        r.env["GIT_CONFIG_COUNT"] = "3"
        r.env["GIT_CONFIG_KEY_2"] = "url.%s.insteadOf" % remote.as_posix()
        r.env["GIT_CONFIG_VALUE_2"] = GH_URL
    else:
        r.env["GIT_CONFIG_COUNT"] = "2"
    f = r.fixture(name, paths=paths, count=count)
    f.smoke_runs = r.scratch / name / "smoke-runs"
    sections = (f.seed / ".uak/TASKS.md").read_text(encoding="utf-8").split("\n## ")
    for i, t in enumerate(paths):
        v = (verify or {}).get(t, "grep -q ready-%s %s" % (t, paths[t]))
        sections[i + 1] = sections[i + 1].replace(".uak/bin/smoke --package-only", v)
    (f.seed / ".uak/TASKS.md").write_text("\n## ".join(sections), encoding="utf-8")
    (f.seed / ".uak/PROJECT.md").write_text(project, encoding="utf-8")
    (f.seed / ".uak/bin/smoke").write_text(
        "#!/usr/bin/env bash\nset -eu\ncd \"$(dirname \"$0\")/../..\"\necho run >> '%s'\n"
        "if grep -rq BREAK src/; then echo 'FIXTURE_FAIL: src/ says BREAK'; exit 1; fi\necho FIXTURE_PRODUCT_PASS\n"
        % f.smoke_runs.as_posix(), encoding="utf-8")
    for t, p in paths.items():
        write(f.seed, p, "base of %s\n" % t)
    r.g(f.seed, "add", "-A")
    r.g(f.seed, "commit", "-q", "-m", "Configure the train fixture")
    r.g(f.seed, "push", "-q", "origin", "main")
    f.main_head = r.g(f.remote, "rev-parse", "main").stdout.strip()
    for clone, wt in zip(f.clones, f.worktrees):
        r.g(wt, "fetch", "-q", "origin", "main")
        r.g(wt, "merge", "-q", "--ff-only", "origin/main")
        if forge:
            r.g(clone, "config", "remote.origin.url", GH_URL)
    (f.remote / "hooks" / "pre-receive").write_text(HOOK, encoding="utf-8", newline="\n")
    os.chmod(str(f.remote / "hooks" / "pre-receive"), 0o755)
    f.tasks = list(paths)
    judge(f)
    return f


def ship(r, f, index, task, now, files=None, approve_now=None):
    """Claim, write, push, hand in, and the judge approves the exact tip."""
    out = uak(r, f, index, "claim", task, "--branch", f.branches[index], "--worktree", f.worktrees[index].as_posix(),
              "--next", "Implement it", now=now)
    expect(out.returncode == 0, "claim %s: %s" % (task, both(out)))
    files = files or {FILES[task]: "ready-%s\n" % task}
    wt = f.worktrees[index]
    for rel, text in files.items():
        write(wt, rel, text)
    r.g(wt, "add", "--", *files)
    r.g(wt, "commit", "-q", "-m", "Implement " + task)
    r.g(wt, "push", "-q", "origin", f.branches[index])
    tip = r.g(wt, "rev-parse", "HEAD").stdout.strip()
    out = uak(r, f, index, "done", task, "--pr", f.pr, "--evidence", "Fixture acceptance", now=now + 1)
    expect(out.returncode == 0, "done %s: %s" % (task, both(out)))
    approve(f, task, tip, now=approve_now or now + 2)
    return tip


def show(r, f, rel):
    return r.g(f.remote, "show", "claims:" + rel, allowed=None).stdout


def state(r, f, task):
    return field(show(r, f, "tasks/%s.md" % task), "State")


def main_of(r, f):
    return r.g(f.remote, "rev-parse", "main").stdout.strip()


def first_parent(r, f, since):
    out = r.g(f.remote, "log", "--first-parent", "--format=%H %s", "%s..main" % since).stdout
    return [line.split(" ", 1) for line in out.splitlines()][::-1]


def smoke_count(f):
    return len(f.smoke_runs.read_text(encoding="utf-8").splitlines()) if f.smoke_runs.exists() else 0


def pushes(f):
    p = f.remote / "pushes"
    return len(p.read_text(encoding="utf-8").splitlines()) if p.exists() else 0


def reset_pushes(f):
    for name in ("pushes", "arm", "inside"):
        p = f.remote / name
        if p.exists():
            p.unlink()


def merge(r, f, index, task, now, env=None):
    return uak(r, f, index, "merge", task, now=now, env=env)


def ship_all(r, f, now=1000100, order=None, files=None):
    """Every task but HACK-001 shipped and approved in `order` (approval times rising), then HACK-001 (the head)."""
    tips = {}
    order = order or [t for t in f.tasks if t != "HACK-001"]
    for k, t in enumerate(order):
        tips[t] = ship(r, f, f.tasks.index(t), t, now + 10 * k, files=(files or {}).get(t), approve_now=now + 100 + k)
    tips["HACK-001"] = ship(r, f, 0, "HACK-001", now + 50, files=(files or {}).get("HACK-001"), approve_now=now + 200)
    return tips


def landed_together(r, f, tasks):
    """Every task INTEGRATED, the base a descendant of each Merge-Commit, and the claims agree."""
    m = main_of(r, f)
    for t in tasks:
        rec = show(r, f, "tasks/%s.md" % t)
        expect(field(rec, "State") == "INTEGRATED", "%s INTEGRATED: %s" % (t, rec[-600:]))
        mc = field(rec, "Merge-Commit")
        expect(r.g(f.remote, "merge-base", "--is-ancestor", mc, m, allowed=None).returncode == 0, "%s's merge in main" % t)
    return m


# ------------------------------------------------------------------------------------------------------------- tests
def approved_tasks_land_in_one_candidate(r):
    f = board(r, "train-three", 3)
    f.pr = PR
    ship_all(r, f, order=["HACK-003", "HACK-002"])
    reset_pushes(f)
    before = smoke_count(f)
    out = merge(r, f, 0, "HACK-001", now=1003000)
    text = both(out)
    expect(out.returncode == 0, "the train lands: " + text)
    m = landed_together(r, f, ["HACK-001", "HACK-002", "HACK-003"])
    subjects = [s for _, s in first_parent(r, f, f.main_head)]
    expect([s.split()[1] for s in subjects] == ["HACK-003", "HACK-002", "HACK-001"],
           "one candidate in the order of the queue (approval times, the head queued last): %s" % subjects)
    expect(smoke_count(f) - before == 1, "the smoke ran once for the whole candidate: %d" % (smoke_count(f) - before))
    expect("TRAIN: 3 task(s) landed in one push (HACK-003 HACK-002 HACK-001); main is %s" % m in text, "the TRAIN line: " + text)
    expect(pushes(f) == 3, "enqueue, lock, and ONE push of base and claims for all three: %d pushes" % pushes(f))
    for t in ("HACK-001", "HACK-002", "HACK-003"):
        expect(("OK merge %s | INTEGRATED |" % t) in text, "a line for %s: %s" % (t, text))
        expect(field(show(r, f, "queue/%s.md" % t), "Train") == m, "queue entry of %s names the candidate" % t)
    lock = r.g(f.remote, "ls-tree", "--name-only", "claims", "queue/merge-lock.md").stdout.strip()
    expect(lock == "", "the lock is let go")
    _results["three"] = (f, m)
    return "3 tasks, 1 smoke, 3 pushes, order HACK-003 HACK-002 HACK-001"


def the_base_is_the_commit_that_was_tested(r):
    f = board(r, "train-ci", 3, project=CI_PROJECT, forge=True)
    f.pr = GH_PR
    mock = Path(r.env["MOCK_DIR"])
    ship(r, f, 1, "HACK-002", 1000100, approve_now=1000200)
    ship(r, f, 0, "HACK-001", 1000150, approve_now=1000210)
    out = merge(r, f, 0, "HACK-001", now=1003000)
    text = both(out)
    expect(out.returncode == 3 and "MERGE_WAIT HACK-001 | TRAIN: candidate" in text, "the forge tests it, the merge waits: " + text)
    expect(main_of(r, f) == f.main_head, "the base does not move while the runs go")
    tr = show(r, f, "queue/train.md")
    cand, branch = field(tr, "Candidate"), field(tr, "Branch")
    expect(field(tr, "State") == "TESTING" and field(tr, "Members") == "HACK-002 HACK-001", "the train is recorded: " + tr)
    expect(r.g(f.remote, "rev-parse", "refs/heads/" + branch).stdout.strip() == cand, "the candidate is on its own branch")
    # A task approved while the candidate is being tested waits for the next one.
    ship(r, f, 2, "HACK-003", 1003010, approve_now=1003020)
    out3 = merge(r, f, 2, "HACK-003", now=1003030)
    expect(out3.returncode == 3 and "waits for the next candidate" in both(out3), "HACK-003 waits: " + both(out3))
    expect(field(show(r, f, "queue/train.md"), "Members") == "HACK-002 HACK-001", "the train did not take it in")
    expect(main_of(r, f) == f.main_head, "still the old base")
    # The runs of that exact commit go green: the next merge reads them and the base becomes the commit.
    (mock / ("checks-" + cand)).write_text("build|completed|success\n", encoding="utf-8")
    out = merge(r, f, 0, "HACK-001", now=1003100)
    text = both(out)
    expect(out.returncode == 0 and "TRAIN: goes on with candidate %s" % cand in text, "goes on: " + text)
    expect(main_of(r, f) == cand, "the base IS the commit whose runs were green: %s vs %s" % (main_of(r, f), cand))
    calls = (mock / "calls").read_text(encoding="utf-8")
    expect("commits/%s/check-runs" % cand in calls, "the runs of the candidate itself were read")
    landed_together(r, f, ["HACK-001", "HACK-002"])
    expect(state(r, f, "HACK-003") == "REVIEW", "HACK-003 was not in it")
    expect(r.g(f.remote, "rev-parse", "-q", "--verify", "refs/heads/" + branch, allowed=None).returncode != 0, "branch deleted")
    expect("train.md" not in r.g(f.remote, "ls-tree", "--name-only", "claims", "queue/").stdout, "the train record is gone")
    _results["ci"] = f
    return "base %s = the candidate read green; HACK-003 waited" % cand[:12]


def a_red_candidate_sends_back_only_its_culprit(r):
    f = board(r, "train-red", 4)
    f.pr = PR
    ship_all(r, f, order=["HACK-002", "HACK-003", "HACK-004"], files={"HACK-003": {FILES["HACK-003"]: "ready-HACK-003 BREAK\n"}})
    before = smoke_count(f)
    out = merge(r, f, 0, "HACK-001", now=1003000)
    text = both(out)
    expect(out.returncode == 0, "the head lands: " + text)
    landed_together(r, f, ["HACK-001", "HACK-002", "HACK-004"])
    expect(state(r, f, "HACK-003") == "REVIEW", "the culprit is not merged")
    q = show(r, f, "queue/HACK-003.md")
    expect(field(q, "State") == "RETURNED" and "smoke failed" in field(q, "Reason"), "sent back with the job: " + q)
    expect("MERGE_RETURNED HACK-003 | smoke failed on the candidate with HACK-002 before it" in text, "the line: " + text)
    expect("FIXTURE_FAIL: src/ says BREAK" in field(q, "Reason"), "with the lines that failed: " + q)
    log = show(r, f, "inbox/log.md")
    sent = [l for l in log.splitlines() if "task:HACK-003" in l and "request" in l and "sent back by the gate" in l]
    expect(len(sent) == 1, "one request to the owner: %s" % sent)
    expect("BREAK" not in r.g(f.remote, "show", "main:src/c.txt").stdout, "the base has nothing of the culprit")
    runs = smoke_count(f) - before
    # Full candidate once + its one run again (unstable check) + ceil(log2 4) = 2 halves + the rest once.
    expect(runs <= 5, "the culprit search is bounded: %d smoke runs" % runs)
    expect("testing its first 2 task(s) alone" in text and "testing its first 1 task(s) alone" in text, "by halves: " + text)
    return "culprit HACK-003 sent back, 3 landed, %d smoke runs" % runs


FLAKY = "bash '%s' %s"
FLAKY_SH = """#!/usr/bin/env bash
# Fails once in the gate's candidate (no change), then passes: an unstable job.
mark="$(dirname "$0")/flaky-$1"
case "$PWD" in */candidate) if [ ! -f "$mark" ]; then touch "$mark"; echo "flaky: failed once"; exit 1; fi;; esac
exit 0
"""


def an_unstable_job_is_recorded_and_not_blamed(r):
    sh = r.scratch / "flaky.sh"
    sh.write_text(FLAKY_SH, encoding="utf-8", newline="\n")
    f = board(r, "train-flaky", 2, verify={"HACK-002": FLAKY % (sh.as_posix(), "two")})
    f.pr = PR
    ship_all(r, f)
    out = merge(r, f, 0, "HACK-001", now=1003000)
    text = both(out)
    expect(out.returncode == 0, "lands: " + text)
    landed_together(r, f, ["HACK-001", "HACK-002"])
    u = show(r, f, "meta/unstable.md")
    lines = [l for l in u.splitlines() if l.startswith("- ")]
    expect(len(lines) == 1 and "| Verify of HACK-002 |" in lines[0], "recorded once with its name: " + u)
    expect("UNSTABLE: Verify of HACK-002 failed, then passed" in text, "said: " + text)
    expect(field(show(r, f, "queue/HACK-002.md"), "State") == "INTEGRATED", "not sent back")
    # On the forge: red, the failed jobs run again once with no change, green: recorded the same way, nobody blamed.
    g = board(r, "train-flaky-ci", 1, project=CI_PROJECT, forge=True)
    g.pr = GH_PR
    mock = Path(r.env["MOCK_DIR"])
    ship(r, g, 0, "HACK-001", 1000100, approve_now=1000200)
    out = merge(r, g, 0, "HACK-001", now=1003000)
    cand = field(show(r, g, "queue/train.md"), "Candidate")
    expect(out.returncode == 3 and cand, "waits for the forge: " + both(out))
    (mock / ("checks-" + cand)).write_text("build|completed|failure\n", encoding="utf-8")
    (mock / "after-rerun").write_text("build|in_progress|\n", encoding="utf-8")
    (mock / "rerun-sha").write_text(cand, encoding="utf-8")
    out = merge(r, g, 0, "HACK-001", now=1003100)
    expect(out.returncode == 3 and "run again once" in both(out), "red: run again once: " + both(out))
    expect((mock / "reruns").read_text(encoding="utf-8").split() == ["77"], "gh run rerun 77 --failed, once")
    expect(main_of(r, g) == g.main_head, "red: the base stays")
    (mock / ("checks-" + cand)).write_text("build|completed|success\n", encoding="utf-8")
    out = merge(r, g, 0, "HACK-001", now=1003200)
    expect(out.returncode == 0 and main_of(r, g) == cand, "green the second time: lands the same commit: " + both(out))
    u = show(r, g, "meta/unstable.md")
    expect(len([l for l in u.splitlines() if l.startswith("- ") and "| build |" in l and cand in l]) == 1, "build recorded: " + u)
    expect((mock / "reruns").read_text(encoding="utf-8").split() == ["77"], "never a second time")
    return "Verify of HACK-002 (local) and build (forge) recorded once, nobody sent back"


def a_task_for_the_human_leaves_the_candidate(r):
    f = board(r, "train-human", 3)
    f.pr = PR
    ship_all(r, f, order=["HACK-002", "HACK-003"],
             files={"HACK-002": {FILES["HACK-002"]: "ready-HACK-002\n", "src/outside.txt": "not in its Paths\n"}})
    out = merge(r, f, 0, "HACK-001", now=1003000)
    text = both(out)
    expect(out.returncode == 0, "the others land: " + text)
    landed_together(r, f, ["HACK-001", "HACK-003"])
    q = show(r, f, "queue/HACK-002.md")
    expect(field(q, "State") == "HUMAN" and "src/outside.txt" in field(q, "Reason"), "HACK-002 to the human with its reason: " + q)
    expect(text.count("MERGE_HUMAN HACK-002 |") == 1, "said once: " + text)
    expect(state(r, f, "HACK-002") == "REVIEW", "not merged")
    expect(r.g(f.remote, "cat-file", "-e", "main:src/outside.txt", allowed=None).returncode != 0, "nothing of it in main")
    return "HACK-002 to the human; HACK-001 and HACK-003 landed"


def killed(r, f, index, task, now, n):
    """`uak merge` killed (SIGKILL to its process group) inside its Nth push."""
    reset_pushes(f)
    (f.remote / "arm").write_text(str(n), encoding="utf-8")
    env = r.env.copy()
    env.update({"UAK_AGENT": "agent-%d" % (index + 1), "UAK_NOW": str(now), "UAK_REMOTE": "origin", "UAK_HUMAN": ""})
    p = subprocess.Popen([r.bash, ".uak/bin/uak", "merge", task], cwd=str(f.worktrees[index]), env=env,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    deadline, hit = time.monotonic() + 300, False
    while p.poll() is None and time.monotonic() < deadline:
        if (f.remote / "inside").exists():
            os.killpg(p.pid, signal.SIGKILL)
            hit = True
            break
        time.sleep(0.05)
    p.wait()
    (f.remote / "arm").unlink()
    time.sleep(0.5)
    return hit


def a_killed_merge_leaves_nothing_between(r):
    if WINDOWS:
        return "skipped on Windows (no process group to SIGKILL)"
    said = []
    # The pushes of a train's merge that runs alone, counted: every one of them is a point to kill it at, the last one
    # included (a kit that split the push of base and claims would make more, and be killed between them).
    f = board(r, "train-kill-count", 2)
    f.pr = PR
    ship_all(r, f)
    reset_pushes(f)
    expect(merge(r, f, 0, "HACK-001", now=1003000).returncode == 0, "the train lands alone")
    total = pushes(f)
    expect(total >= 3, "enqueue, lock and the publish: %d pushes" % total)
    for n in range(1, total + 1):
        f = board(r, "train-kill-%d" % n, 2)
        f.pr = PR
        ship_all(r, f)
        hit = killed(r, f, 0, "HACK-001", 1003000, n)
        expect(hit, "push %d was reached" % n)
        m = main_of(r, f)
        states = [state(r, f, t) for t in ("HACK-001", "HACK-002")]
        if m == f.main_head:
            expect(states == ["REVIEW", "REVIEW"], "push %d: base as it was, so no task INTEGRATED: %s" % (n, states))
        else:
            landed_together(r, f, ["HACK-001", "HACK-002"])
        out = merge(r, f, 0, "HACK-001", now=1003100)
        expect(out.returncode == 0, "push %d: the next merge lands: %s" % (n, both(out)))
        landed_together(r, f, ["HACK-001", "HACK-002"])
        if n == total:  # the lock was on the remote (the publish never landed): taken back, and said
            expect("TRAIN: starts again" in both(out), "push %d: says it starts again: %s" % (n, both(out)))
        said.append(n)
    return "killed in pushes %s: nothing between, the next merge lands" % said


def one_task_is_merged_as_today(r):
    times = {}
    outs = {}
    for label, project in (("today", TRAIN_PROJECT + "Merge-Train-Max: 1\n"), ("train", TRAIN_PROJECT)):
        f = board(r, "train-one-" + label, 1, project=project)
        f.pr = PR
        ship(r, f, 0, "HACK-001", 1000100, approve_now=1000200)
        reset_pushes(f)
        t0 = time.monotonic()
        out = merge(r, f, 0, "HACK-001", now=1003000)
        times[label] = time.monotonic() - t0
        expect(out.returncode == 0, label + ": " + both(out))
        m = main_of(r, f)
        lines = out.stdout.splitlines()
        expect(lines == ["OK merge HACK-001 | INTEGRATED | %s | review judge | atomic claims+main" % m], "%s: today's line: %r" % (label, lines))
        expect(pushes(f) == 3, "%s: 3 pushes: %d" % (label, pushes(f)))
        rec = show(r, f, "tasks/HACK-001.md")
        outs[label] = sorted(l.split(":")[0] for l in rec.splitlines() if ":" in l)
        expect(field(rec, "Smoke") == "full" and field(rec, "Integration-Proof") == "ancestry", "%s record: %s" % (label, rec))
    expect(outs["today"] == outs["train"], "the same record fields: %s vs %s" % (outs["today"], outs["train"]))
    expect(times["train"] <= max(times["today"] * 1.25, times["today"] + 5), "same time or less: %.1fs vs today %.1fs" % (times["train"], times["today"]))
    return "same line, record and pushes; %.1fs vs %.1fs" % (times["train"], times["today"])


def a_conflict_names_both_tasks(r):
    f = board(r, "train-conflict", 2)
    f.pr = PR
    ship(r, f, 0, "HACK-001", 1000100, approve_now=1000200)
    out = merge(r, f, 0, "HACK-001", now=1000300)
    expect(out.returncode == 0, "HACK-001 lands: " + both(out))
    # HACK-002, on the base before HACK-001 landed, changes the same line of src/a.txt (its Paths name it too).
    out = uak(r, f, 1, "claim", "HACK-002", "--branch", f.branches[1], "--worktree", f.worktrees[1].as_posix(), "--next", "Go", now=1000400)
    expect(out.returncode == 0, both(out))
    wt = f.worktrees[1]
    write(wt, FILES["HACK-002"], "ready-HACK-002\n")
    write(wt, FILES["HACK-001"], "HACK-002 was here\n")
    r.g(wt, "add", "-A", "src")
    r.g(wt, "commit", "-q", "-m", "Implement HACK-002")
    r.g(wt, "push", "-q", "origin", f.branches[1])
    tip = r.g(wt, "rev-parse", "HEAD").stdout.strip()
    return conflict_tail(r, f, tip)


def conflict_tail(r, f, tip):
    """HACK-002's Paths were widened to src/a.txt in the seed of this scene (see conflict_board)."""
    out = uak(r, f, 1, "done", "HACK-002", "--pr", PR, "--evidence", "Fixture acceptance", now=1000410)
    expect(out.returncode == 0, "done: " + both(out))
    approve(f, "HACK-002", tip, now=1000420)
    out = merge(r, f, 1, "HACK-002", now=1000500)
    lines = out.stdout.splitlines()
    m1 = field(show(r, f, "tasks/HACK-001.md"), "Merge-Commit")[:7]
    want = ("CONFLICT HACK-002: two tasks changed the same lines: src/a.txt: HACK-002 (being merged) and HACK-001 (in main since %s). "
            "The owner of HACK-002 merges origin/main into its branch, resolves, pushes and hands in again: uak done HACK-002" % m1)
    expect(out.returncode == 3 and "MERGE_HUMAN HACK-002 | Conflict with current base; a human must resolve and request a new review" in lines,
           "today's refusal line: " + both(out))
    expect(want in lines, "names both, with the file: " + both(out))
    log = show(r, f, "inbox/log.md")
    expect(any("task:HACK-002" in l and "request" in l and "HACK-001 (in main since" in l for l in log.splitlines()), "told to the owner")
    return "CONFLICT line names HACK-001 and HACK-002 on src/a.txt"


CASES = [a_conflict_names_both_tasks, approved_tasks_land_in_one_candidate, the_base_is_the_commit_that_was_tested,
         a_red_candidate_sends_back_only_its_culprit, an_unstable_job_is_recorded_and_not_blamed,
         a_task_for_the_human_leaves_the_candidate, a_killed_merge_leaves_nothing_between, one_task_is_merged_as_today]

# Windows is about six times slower at spawning git and bash than Linux: the two short scenes keep the file under 300 s.
WINDOWS_SET = ("a_conflict_names_both_tasks", "one_task_is_merged_as_today")


def main():
    global FILES, PACKAGE
    parser = argparse.ArgumentParser()
    parser.add_argument("--case")
    parser.add_argument("--package", type=Path, default=PACKAGE)
    args = parser.parse_args()
    PACKAGE = args.package.resolve()
    failed = 0
    for case in CASES:
        if args.case and case.__name__ != args.case:
            continue
        if WINDOWS and not args.case and case.__name__ not in WINDOWS_SET:
            continue
        scratch = Path(tempfile.mkdtemp(prefix="uak-train-"))
        if case is a_conflict_names_both_tasks:
            FILES = dict(FILES)
        t0 = time.monotonic()
        try:
            r = runner(scratch)
            if case is a_conflict_names_both_tasks:
                orig = r.fixture
                r.fixture = lambda name, paths=None, count=4, **kw: orig(
                    name, paths=dict(paths, **{"HACK-002": FILES["HACK-002"] + ", " + FILES["HACK-001"]}), count=count, **kw)
            said = case(r)
            print("PASS %s (%.0fs): %s" % (case.__name__, time.monotonic() - t0, said), flush=True)
        except Failure as e:
            failed += 1
            print("FAIL %s (%.0fs): %s" % (case.__name__, time.monotonic() - t0, str(e)[:6000]), flush=True)
        finally:
            rmtree(scratch)
    skipped = (" skipped=%d (on Windows only %s run: the others take over 300 s there; they run on Linux and macOS)"
               % (len(CASES) - len(WINDOWS_SET), " and ".join(WINDOWS_SET))) if WINDOWS and not args.case else ""
    print("MERGE_TRAIN_RESULT %s failed=%d%s" % ("PASS" if failed == 0 else "FAIL", failed, skipped))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
