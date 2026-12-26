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
  one_task_is_merged_as_today            one approved task: today's lines, record, queue entry and pushes (2), no TRAIN
                                         line; the time against Merge-Train-Max: 1 (today's merge) is printed, loosely bounded
  a_member_that_may_not_merge_alone_waits_out  later members: an approval for an older tip, a reject, an approval by its
                                         own author, a push while the candidate is built, a dependency on another member
                                         (left out, one line each with the reason, joins later) and a file outside its
                                         Paths (to the human); the rest land, tested once
  a_member_that_pushes_during_the_test_is_not_landed  a member pushed while the candidate was tested: nothing lands,
                                         it is named, a new candidate without it lands the rest
  a_forged_candidate_branch_never_lands  the train branch moved to another commit while its runs went green: the base
                                         stays, nothing INTEGRATED, the candidate and its branch dropped
  rows_joined_belong_to_their_task       a row join inside the candidate is recorded (Rows-Joined, NOTE) on its task only
  a_failed_job_is_run_again_only_when_it_really_starts  forge: no re-run while the run is in progress; a refused
                                         re-run is said and not recorded; a started one is recorded once; red again: sent back
  a_candidate_that_can_never_pass_does_not_hold_the_queue  forge: a final answer drops the candidate at once, no answer
                                         drops it after Merge-Train-Wait-Seconds; its tasks to the human, branch and record
                                         removed, the next merge starts clean
  a_red_forge_candidate_is_split_in_halves  red twice on the forge: the next candidate is its first half alone
  a_forge_that_cannot_be_read_blames_nobody  a forge call that fails (502, a rate limit) or answers something else (an
                                         HTML page) is no answer: the merge waits and blames nobody; the forge back, the
                                         failed jobs are asked to run again
  a_forge_unread_until_the_bound_goes_to_the_human  the listing of the runs fails until Merge-Train-Wait-Seconds: each
                                         member to the human ("the forge could not be read"), branch and record removed
  a_red_check_of_another_app_stands      the listing is read and holds no failed workflow run: the red stands, the task
                                         is sent back and the line says why, when the read of the workflow runs agrees;
                                         disagreeing, it waits
  a_forge_answer_cut_short_is_unread     each of the five forge reads, answered in each wrong way (failed, empty, HTML,
                                         JSON error, cut mid-line, cut before its end line, a wrong count or total, a
                                         line after it, an unknown word, no answer in time) on a green and a red
                                         candidate: a wait, nobody blamed, nothing asked, recorded, landed or sent on

Real Git, real `uak` (claims review mode) on local bare remotes; the forge is a `gh` stub in PATH that answers per commit.
Windows runs a_conflict_names_both_tasks and one_task_is_merged_as_today only (the others take over 300 s there; the
result line says what it skipped); they run on Linux and macOS.
Standard library only. Run: python3 kit/.uak/tests/test_merge_train.py [--case NAME]."""
import argparse
import concurrent.futures
import os
import re
import shutil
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
FILES = {"HACK-001": "src/a.txt", "HACK-002": "src/b.txt", "HACK-003": "src/c.txt", "HACK-004": "src/d.txt",
         "HACK-005": "src/e.txt", "HACK-006": "src/f.txt", "HACK-007": "src/g.txt", "HACK-008": "src/h.txt"}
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
# The stand-in prints what the real gh prints (UAK-228, fourth review): it answers an api call only when it is asked with
# the kit's own query for that read (GH_Q_* of lib/github.sh, copied into the mock dir as q-NAME by runner()), and any
# other call (a Go template, another query) is refused, so a kit that asks gh something else reads nothing here. Its rows
# have the shape of the real gh's answers to those queries, recorded in RECORDED (the_templates_match_the_real_gh runs
# the stand-in and compares): ids digits, an absent conclusion empty, every answer ending with `uak-end N T`.
GH_STUB = r"""#!/usr/bin/env bash
printf '%s\n' "$*" >> "$MOCK_DIR/calls"
[ "$1" = auth ] && exit 0
end() { printf 'uak-end %s %s\n' "$1" "${2:-$1}"; }
rows() { [ -s "$1" ] && awk 'END { print NR }' "$1" || echo 0; }
if [ "$1" = run ]; then
  case "$2" in
    rerun) # As GitHub: refused while the run is in progress; `rerun-refuse` holds another refusal to give. As gh: an id
           # that is not an integer is no run (`4.6728318316e+10`, what a template prints for a run id).
      printf '%s\n' "$3" >> "$MOCK_DIR/rerun-asked"
      case "$3" in ''|*[!0-9]*) echo "invalid run ID: $3" >&2; exit 1;; esac
      if [ -f "$MOCK_DIR/rerun-refuse" ]; then cat "$MOCK_DIR/rerun-refuse" >&2; exit 1; fi
      if [ -f "$MOCK_DIR/rerun-sha" ] && grep -Eq 'in_progress|queued' "$MOCK_DIR/checks-$(cat "$MOCK_DIR/rerun-sha")" 2>/dev/null; then
        echo "run $3 cannot be rerun; This workflow is already running" >&2; exit 1; fi
      printf '%s\n' "$3" >> "$MOCK_DIR/reruns"; [ ! -f "$MOCK_DIR/after-rerun" ] || cp "$MOCK_DIR/after-rerun" "$MOCK_DIR/checks-$(cat "$MOCK_DIR/rerun-sha")"; exit 0;;
    view) printf 'tests/test_x.py:12: AssertionError: the job failed here\n'; exit 0;;
  esac
  exit 1
fi
[ "$1" = api ] || exit 1
q=; prev=; for a in "$@"; do [ "$prev" != --jq ] || q=$a; prev=$a; done
asked=; for n in checks status runs failed required; do [ "$q" != "$(cat "$MOCK_DIR/q-$n")" ] || asked=$n; done
want() { [ "$asked" = "$1" ] || { echo "the stand-in answers this read only when asked with the kit's query for $1 (gh api --jq)" >&2; exit 1; }; }
sha=$(printf '%s\n' "$2" | sed -n 's@.*/commits/\([0-9a-f]*\)/.*@\1@p;s@.*head_sha=\([0-9a-f]*\).*@\1@p' | head -n 1)
case "$2" in
  */check-runs) want checks; [ ! -f "$MOCK_DIR/checks-fail" ] || { cat "$MOCK_DIR/checks-fail" >&2; exit 1; }
                f="$MOCK_DIR/checks-$sha"; [ -f "$f" ] || f="$MOCK_DIR/checks-default"; cat "$f"; end "$(rows "$f")";;
  */status) want status; if [ -f "$MOCK_DIR/status-answer" ]; then cat "$MOCK_DIR/status-answer"; else echo 'pending|0'; fi; echo 'uak-end 1 -';;
  */protection/required_status_checks) # Not protected (404), unless `protection-answer` holds the names (contexts, then checks).
                want required; [ ! -f "$MOCK_DIR/protection-fail" ] || { cat "$MOCK_DIR/protection-fail" >&2; exit 1; }
                [ -f "$MOCK_DIR/protection-answer" ] || { echo 'gh: Not Found (HTTP 404)' >&2; exit 1; }
                cat "$MOCK_DIR/protection-answer"; n=$(rows "$MOCK_DIR/protection-answer"); echo "uak-end $((n / 2))+$((n - n / 2)) -";;
  *actions/runs*) # One workflow run (77) per commit: in progress while a check is, failed when one failed; none when empty.
                  # The listing of failed runs (GH_Q_FAILED): `runs-fail` fails the call with its text, `runs-answer` is the
                  # whole answer as it is; `wf-answer` the same for the read of the workflow runs (GH_Q_RUNS).
                  case "$asked" in
                    failed) [ ! -f "$MOCK_DIR/runs-fail" ] || { cat "$MOCK_DIR/runs-fail" >&2; exit 1; }
                            [ ! -f "$MOCK_DIR/runs-answer" ] || { cat "$MOCK_DIR/runs-answer"; exit 0; };;
                    runs) [ ! -f "$MOCK_DIR/wf-answer" ] || { cat "$MOCK_DIR/wf-answer"; exit 0; };;
                    *) want runs;;
                  esac
                  f="$MOCK_DIR/checks-$sha"; [ -f "$f" ] || f="$MOCK_DIR/checks-default"; [ -s "$f" ] || { end 0; exit 0; }
                  run=completed; concl=success; ! grep -q failure "$f" || concl=failure
                  if grep -Eq 'in_progress|queued' "$f"; then run=in_progress; concl=; fi
                  case "$asked" in failed) echo "77|$run|$concl";; *) echo "$run|$concl";; esac; end 1;;
  *) exit 1;;
esac
"""
_results = {}
_skips = []  # cases or parts that did not run (SKIP ...), counted on the result line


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
    kit_queries_to(mock)
    return r


def kit_words():
    """The five queries (GH_Q_*) and the two closed sets (GH_RUN_STATUS, GH_CONCLUSION) as lib/github.sh holds them:
    read from the file, never retyped."""
    text = (PACKAGE / ".uak/bin/lib/github.sh").read_text(encoding="utf-8")
    queries = {m.group(1).lower(): m.group(2) for m in re.finditer(r"^GH_Q_([A-Z]+)='([^']*)'$", text, re.M)}
    sets = {m.group(1): m.group(2) for m in re.finditer(r"^GH_(RUN_STATUS|CONCLUSION)='([^']*)'$", text, re.M)}
    return queries, sets


def kit_queries_to(d):
    """q-NAME in d: the kit's query of each read, for a stand-in that answers those queries only."""
    queries, _ = kit_words()
    for name in ("checks", "status", "runs", "failed", "required"):
        with open(str(d / ("q-" + name)), "w", encoding="utf-8", newline="") as fh:
            fh.write(queries.get(name, "(the kit has no query GH_Q_%s)" % name.upper()))


def board(r, name, count, verify=None, project=TRAIN_PROJECT, forge=False, paths=None, seed=None):
    """`count` tasks HACK-001.. on src/a.txt.. ; the smoke counts its runs in a file outside the repository and is red
    when a file under src/ says BREAK."""
    paths = dict({t: FILES[t] for t in list(FILES)[:count]}, **(paths or {}))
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
        if "#" not in p:
            write(f.seed, p, "base of %s\n" % t)
    for rel, text in (seed or {}).items():
        write(f.seed, rel, text)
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
    expect(pushes(f) == 2, "enqueue with the lock, and ONE push of base and claims for all three: %d pushes" % pushes(f))
    for t in ("HACK-001", "HACK-002", "HACK-003"):
        expect(("OK merge %s | INTEGRATED |" % t) in text, "a line for %s: %s" % (t, text))
        expect(field(show(r, f, "queue/%s.md" % t), "Train") == m, "queue entry of %s names the candidate" % t)
    lock = r.g(f.remote, "ls-tree", "--name-only", "claims", "queue/merge-lock.md").stdout.strip()
    expect(lock == "", "the lock is let go")
    _results["three"] = (f, m)
    return "3 tasks, 1 smoke, 2 pushes, order HACK-003 HACK-002 HACK-001"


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
    expect("the commit that was tested (smoke and the Verify of each task on that commit; Verify of HACK-002 failed once and passed "
           "when run a second time alone, with no change)" in text and "once, on that commit" not in text, "says what ran: " + text)
    expect("UNSTABLE: times each job is recorded in meta/unstable.md: Verify of HACK-002 1." in out.stdout.splitlines(), "the count: " + text)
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


GIT_WRAP = """#!/bin/sh
# git as the kit runs it, with one hook: the first clone of a train's candidate runs $MOCK_DIR/on-clone once, first.
if [ "$1" = clone ] && [ -f "$MOCK_DIR/on-clone" ]; then
  case "$*" in */candidate) mv "$MOCK_DIR/on-clone" "$MOCK_DIR/on-clone.ran"; sh "$MOCK_DIR/on-clone.ran" >/dev/null 2>&1;; esac
fi
exec '%s' "$@"
"""


def claims_edit(r, f, rel, change):
    """A raw push to claims (what an identity with write access can do): rel becomes change(text)."""
    d = f.base / ("raw-claims-%d" % int(time.monotonic() * 1000))
    r.g(f.base, "clone", "-q", "-b", "claims", f.remote.as_posix(), d.as_posix())
    p = d / rel
    p.write_text(change(p.read_text(encoding="utf-8")), encoding="utf-8")
    r.g(d, "-c", "user.name=raw", "-c", "user.email=raw@x", "commit", "-q", "-am", "raw edit of " + rel)
    r.g(d, "push", "-q", "origin", "claims")


def backlog_edit(r, f, task, old, new):
    """The backlog on main changes for one task (as `uak plan` would): its section gets new for old."""
    tp = f.seed / ".uak/TASKS.md"
    r.g(f.seed, "pull", "-q", "origin", "main")
    parts = tp.read_text(encoding="utf-8").split("\n## ")
    parts = [p.replace(old, new) if p.startswith(task) else p for p in parts]
    tp.write_text("\n## ".join(parts), encoding="utf-8")
    r.g(f.seed, "commit", "-q", "-am", "Backlog: " + task)
    r.g(f.seed, "push", "-q", "origin", "main")
    for wt in f.worktrees:
        r.g(wt, "fetch", "-q", "origin", "main")


def told(r, f, task, line):
    """How many requests to task:TASK in the claims message log carry this TRAIN line."""
    want = "| task:%s | request | %s | Merge of %s: %s" % (task, task, task, line[len("TRAIN: "):].replace("|", "/"))
    return sum(1 for l in show(r, f, "inbox/log.md").splitlines() if l.endswith(want))


def left_line(task, why):
    return "TRAIN: %s left out of this candidate: %s. It stays in REVIEW; nothing was queued for a human." % (task, why)


def a_member_that_may_not_merge_alone_waits_out(r):
    """Every guard of a member that is not the first: its approval (for an older tip, a reject, its author's own, lost
    while the candidate is built), its dependency on another member, its scope. Left out with its reason, or to the
    human with today's reason; the rest land."""
    f = board(r, "train-guards", 8)
    f.pr = PR
    tips = {}
    for k, t in enumerate(["HACK-002", "HACK-003", "HACK-004", "HACK-005", "HACK-006", "HACK-007", "HACK-008"]):
        files = {FILES[t]: "ready-%s\n" % t, "src/outside.txt": "not in its Paths\n"} if t == "HACK-007" else None
        tips[t] = ship(r, f, f.tasks.index(t), t, 1000100 + 10 * k, files=files, approve_now=1000300 + k)
    tips["HACK-001"] = ship(r, f, 0, "HACK-001", 1000250, approve_now=1000400)
    # HACK-002: its author pushed after the approval.
    wt = f.worktrees[1]
    write(wt, FILES["HACK-002"], "ready-HACK-002 and more\n")
    r.g(wt, "commit", "-q", "-am", "More after the approval")
    r.g(wt, "push", "-q", "origin", f.branches[1])
    new2 = r.g(wt, "rev-parse", "HEAD").stdout.strip()
    # HACK-003: rejected on its tip.
    out = uak(r, f, 0, "review", "HACK-003", "--sha", tips["HACK-003"], "--verdict", "reject", "--cause", "other",
              "--note", "src/c.txt:1 · wrong · read it", now=1000500, env={"UAK_AGENT": "judge"})
    expect(out.returncode == 0, "reject: " + both(out))
    # HACK-004: an approval written as its own author (a raw push to claims; `uak review` refuses it).
    claims_edit(r, f, "reviews/HACK-004.md", lambda s: s.replace("Reviewer: judge", "Reviewer: agent-4"))
    # HACK-005 depends on HACK-006, a member of the same candidate.
    backlog_edit(r, f, "HACK-005", "**Depends on:** ninguna", "**Depends on:** HACK-006")
    # HACK-008: its author pushes while the candidate is being built (after it was chosen).
    real_git = resolve_binary("git")
    wrap = r.scratch / "gitwrap"
    wrap.mkdir()
    (wrap / "git").write_text(GIT_WRAP % real_git, encoding="utf-8", newline="\n")
    os.chmod(str(wrap / "git"), 0o755)
    mock = Path(r.env["MOCK_DIR"])
    (mock / "on-clone").write_text("cd '%s' && echo late >> %s && '%s' commit -q -am late && '%s' push -q origin '%s'\n" % (
        f.worktrees[7].as_posix(), FILES["HACK-008"], real_git, real_git, f.branches[7]), encoding="utf-8")
    smoke0 = smoke_count(f)
    out = merge(r, f, 0, "HACK-001", now=1003000, env={"PATH": wrap.as_posix() + os.pathsep + r.env["PATH"]})
    text = both(out)
    expect((mock / "on-clone.ran").exists(), "HACK-008's author pushed during the build")
    new8 = r.g(f.worktrees[7], "rev-parse", "HEAD").stdout.strip()
    expect(out.returncode == 0, "the rest land: " + text)
    landed_together(r, f, ["HACK-001", "HACK-006"])
    for t in ("HACK-002", "HACK-003", "HACK-004", "HACK-005", "HACK-007", "HACK-008"):
        expect(state(r, f, t) == "REVIEW", "%s is not merged: %s" % (t, text))
    want = [
        left_line("HACK-002", "its approval is for an older tip (judge approved %s; the tip is now %s): it needs a review of the tip"
                  % (tips["HACK-002"][:7], new2[:7])),
        left_line("HACK-003", "its last review is a reject by judge on %s" % tips["HACK-003"][:7]),
        left_line("HACK-004", "its only approval is by its own author, agent-4"),
        left_line("HACK-005", "it depends on HACK-006, which is REVIEW, not INTEGRATED: it joins a candidate once HACK-006 has landed"),
        left_line("HACK-008", "while the candidate was built, its approval is for an older tip (judge approved %s; the tip is now %s): "
                  "it needs a review of the tip" % (tips["HACK-008"][:7], new8[:7])),
    ]
    lines = out.stdout.splitlines()
    for w in want:
        expect(lines.count(w) == 1, "said once: %s\nin: %s" % (w, text))
    # The owner of each task left out is told too, as a request to task:ID (UAK-228 review: only the merger saw it).
    for w in want:
        t = w.split()[1]
        expect(told(r, f, t, w) == 1, "%s's owner is told: %s\nlog: %s" % (t, w, show(r, f, "inbox/log.md")[-3000:]))
    q7 = show(r, f, "queue/HACK-007.md")
    expect(field(q7, "State") == "HUMAN" and "src/outside.txt" in field(q7, "Reason"), "HACK-007 (not first) to the human: " + q7)
    for t in ("HACK-002", "HACK-003", "HACK-004", "HACK-005", "HACK-008"):
        expect(field(show(r, f, "queue/%s.md" % t), "State") != "HUMAN", "%s is not a human's problem" % t)
    subjects = [s.split()[1] for _, s in first_parent(r, f, f.main_head)]
    expect(subjects[-2:] == ["HACK-006", "HACK-001"], "one candidate of HACK-006 and HACK-001: %s" % subjects)
    expect(smoke_count(f) - smoke0 == 1, "tested once: %d" % (smoke_count(f) - smoke0))
    for name, rel in (("HACK-002", "src/b.txt"), ("HACK-007", "src/outside.txt"), ("HACK-008", "src/h.txt")):
        expect("ready-" + name not in r.g(f.remote, "show", "main:" + rel, allowed=None).stdout, "nothing of %s in main" % name)
    # The task that waited for its dependency joins the next candidate.
    out = merge(r, f, 4, "HACK-005", now=1003100)
    expect(out.returncode == 0 and state(r, f, "HACK-005") == "INTEGRATED", "HACK-005 lands after HACK-006: " + both(out))
    # Left out again for the same reason: said again, but its owner is not told a second time.
    for w in want[:3]:
        t = w.split()[1]
        expect(w in out.stdout.splitlines() and told(r, f, t, w) == 1, "%s told once, not at every merge: %s" % (t, both(out)))
    return "6 guards of later members held; HACK-006 and HACK-001 landed, then HACK-005"


def a_member_that_pushes_during_the_test_is_not_landed(r):
    """The Verify of HACK-002 pushes a new commit to HACK-003's branch while the candidate is tested: nothing of the
    candidate lands, HACK-003 is named, and a new candidate without it lands the rest."""
    f = board(r, "train-moved", 3)
    f.pr = PR
    sh = r.scratch / "mover.sh"
    sh.write_text("#!/usr/bin/env bash\nmark=\"$(dirname \"$0\")/moved\"\n[ -f \"$mark\" ] && exit 0\ntouch \"$mark\"\n"
                  "cd '%s' && echo late > %s && git -c user.name=p -c user.email=p@x commit -q -am 'late push' && git push -q origin HEAD\n"
                  % (f.worktrees[2].as_posix(), FILES["HACK-003"]), encoding="utf-8", newline="\n")
    backlog_edit(r, f, "HACK-002", "grep -q ready-HACK-002", "bash '%s' && grep -q ready-HACK-002" % sh.as_posix())  # CI's temp folder has a space
    for wt in f.worktrees:
        r.g(wt, "merge", "-q", "--ff-only", "origin/main")
    f.main_head = main_of(r, f)
    ship_all(r, f)
    out = merge(r, f, 0, "HACK-001", now=1003000)
    text = both(out)
    expect((r.scratch / "moved").exists(), "HACK-003's author pushed during the test: " + text)
    expect(out.returncode == 0, "the others land: " + text)
    landed_together(r, f, ["HACK-001", "HACK-002"])
    expect(state(r, f, "HACK-003") == "REVIEW", "HACK-003 is not landed: " + text)
    expect(r.g(f.remote, "show", "main:src/c.txt").stdout == "base of HACK-003\n", "nothing of HACK-003 in main")
    new3 = r.g(f.worktrees[2], "rev-parse", "HEAD").stdout.strip()
    expect("TRAIN: nothing landed: HACK-003 changed while the candidate was tested (its tip is now %s" % new3[:7] in text, "named: " + text)
    expect(any(l.startswith("TRAIN: HACK-003 left out of this candidate: its approval is for an older tip") for l in out.stdout.splitlines()),
           "left out of the next candidate: " + text)
    return "HACK-003 pushed during the test: named, left out; HACK-002 and HACK-001 landed"


def a_forged_candidate_branch_never_lands(r):
    """The train branch on the remote is moved to another commit while its runs go green: the base does not move to
    it, nothing is INTEGRATED, and the candidate is dropped so the next merge starts clean."""
    f = board(r, "train-forged", 2, project=CI_PROJECT, forge=True)
    f.pr = GH_PR
    mock = Path(r.env["MOCK_DIR"])
    ship_all(r, f)
    out = merge(r, f, 0, "HACK-001", now=1003000)
    tr = show(r, f, "queue/train.md")
    cand, branch = field(tr, "Candidate"), field(tr, "Branch")
    expect(out.returncode == 3 and cand, "the forge tests it: " + both(out))
    r.g(f.remote, "update-ref", "refs/heads/" + branch, f.main_head)
    (mock / ("checks-" + cand)).write_text("build|completed|success\n", encoding="utf-8")
    out = merge(r, f, 0, "HACK-001", now=1003100)
    text = both(out)
    expect(out.returncode == 3, "refused: " + text)
    expect(main_of(r, f) == f.main_head, "the base did not move")
    expect([state(r, f, t) for t in ("HACK-001", "HACK-002")] == ["REVIEW", "REVIEW"], "nothing INTEGRATED: " + text)
    expect("TRAIN: starts again: %s holds %s, not the candidate that was tested (%s): someone pushed to it"
           % (branch, f.main_head[:7], cand[:7]) in text, "said: " + text)
    expect(not show(r, f, "queue/train.md").strip(), "the train record is gone")
    expect(r.g(f.remote, "rev-parse", "-q", "--verify", "refs/heads/" + branch, allowed=None).returncode != 0, "its branch is gone")
    return "forged %s refused and dropped; the base stayed" % branch


def a_failed_job_is_run_again_only_when_it_really_starts(r):
    """On the forge: a red job while its run is still going is not asked to run again (the forge refuses it then); a
    re-run the forge refuses is said, not recorded; one it starts is recorded once; red again, the task is sent back."""
    f = board(r, "train-rerun", 1, project=CI_PROJECT, forge=True)
    f.pr = GH_PR
    mock = Path(r.env["MOCK_DIR"])
    ship(r, f, 0, "HACK-001", 1000100, approve_now=1000200)
    out = merge(r, f, 0, "HACK-001", now=1003000)
    cand = field(show(r, f, "queue/train.md"), "Candidate")
    expect(out.returncode == 3 and cand, "the forge tests it: " + both(out))
    checks = mock / ("checks-" + cand)
    (mock / "rerun-sha").write_text(cand, encoding="utf-8")

    def step(now, content):
        checks.write_text(content, encoding="utf-8")
        o = merge(r, f, 0, "HACK-001", now=now)
        return o, both(o), field(show(r, f, "queue/train.md"), "Rerun")

    # 1. build failed, another job still runs: nothing is asked yet.
    o, text, rerun = step(1003100, "build|completed|failure\nother|in_progress|\n")
    expect(o.returncode == 3 and not (mock / "rerun-asked").exists(), "no re-run asked while the run goes: " + text)
    expect("is red (build (failure)) while its run is still in progress" in text and "run again once" not in text, "said: " + text)
    expect(rerun == "no", "nothing recorded: " + rerun)
    # 2. complete, but the forge refuses the re-run: said with its answer, not recorded, nobody blamed.
    (mock / "rerun-refuse").write_text("HTTP 403: Resource not accessible by integration\n", encoding="utf-8")
    o, text, rerun = step(1003200, "build|completed|failure\n")
    expect(o.returncode == 3 and (mock / "rerun-asked").read_text(encoding="utf-8").split() == ["77"], "asked once: " + text)
    expect("the forge did not run its failed jobs again (refused 77: HTTP 403: Resource not accessible by integration)" in text
           and "run again once" not in text, "the refusal is said: " + text)
    expect(rerun == "no" and not (mock / "reruns").exists(), "not recorded as run again")
    expect(state(r, f, "HACK-001") == "REVIEW" and field(show(r, f, "queue/HACK-001.md"), "State") != "RETURNED", "nobody blamed")
    # 3. the forge starts it: recorded once, said with the run.
    (mock / "rerun-refuse").unlink()
    (mock / "after-rerun").write_text("build|in_progress|\n", encoding="utf-8")
    o, text, rerun = step(1003300, "build|completed|failure\n")
    expect((mock / "reruns").read_text(encoding="utf-8").split() == ["77"] and rerun == "yes", "started and recorded: " + text)
    expect("its failed jobs run again once (run 77 started), with no change" in text, "said: " + text)
    # 4. red again once complete: a real failure, the task goes back to its owner, the base stays. The verdict was read
    # from the checks; the lines that failed come from the listing of the runs, which fails here: said, not invented.
    (mock / "runs-fail").write_text("HTTP 502: Bad Gateway\n", encoding="utf-8")
    o, text, rerun = step(1003400, "build|completed|failure\n")
    expect(o.returncode == 3 and "MERGE_RETURNED HACK-001 | build (failure) failed on the forge for candidate %s (and again when run once more)" % cand in text,
           "sent back: " + text)
    expect("(and again when run once more): (the failed lines could not be read from the forge)" in text, "the lines unread, said: " + text)
    expect((mock / "reruns").read_text(encoding="utf-8").split() == ["77"], "never a second re-run")
    expect(main_of(r, f) == f.main_head and field(show(r, f, "queue/HACK-001.md"), "State") == "RETURNED", "the base stayed")
    return "in progress: waited; refused: said; started: recorded once; red again: sent back"


def red_candidate(r, name, count, project=CI_PROJECT):
    """`count` tasks in one candidate on the forge, its build check red and complete (one failed workflow run, 77)."""
    f = board(r, name, count, project=project, forge=True)
    f.pr = GH_PR
    mock = Path(r.env["MOCK_DIR"])
    if count == 1:
        ship(r, f, 0, "HACK-001", 1000100, approve_now=1000200)
    else:
        ship_all(r, f)
    out = merge(r, f, 0, "HACK-001", now=1003000)
    tr = show(r, f, "queue/train.md")
    cand = field(tr, "Candidate")
    expect(out.returncode == 3 and cand, "the forge tests it: " + both(out))
    (mock / ("checks-" + cand)).write_text("build|completed|failure\n", encoding="utf-8")
    (mock / "rerun-sha").write_text(cand, encoding="utf-8")
    return f, mock, cand, field(tr, "Branch")


def nobody_blamed(r, f, mock, tasks, label):
    expect(not (mock / "rerun-asked").exists() and not (mock / "reruns").exists(), "%s: no re-run asked" % label)
    expect(field(show(r, f, "queue/train.md"), "Rerun") == "no", "%s: nothing recorded as a re-run" % label)
    for t in tasks:
        expect(state(r, f, t) == "REVIEW" and field(show(r, f, "queue/%s.md" % t), "State") not in ("RETURNED", "HUMAN"),
               "%s: %s is not blamed" % (label, t))
    expect(main_of(r, f) == f.main_head, "%s: the base stayed" % label)


def a_forge_that_cannot_be_read_blames_nobody(r):
    """A forge call that fails (HTTP 502, a rate limit) or answers something else (an HTML page) is no answer: the
    merge waits, says the forge could not be read and that nobody was blamed, records nothing; once the forge answers,
    the failed jobs are asked to run again. Why (UAK-228, second review): the listing of the runs failed, printed
    nothing, was read as "no failed run", and the task was sent back with no re-run asked."""
    f, mock, cand, _ = red_candidate(r, "train-unread", 1)
    said = []
    for label, knob, text, want in (
            ("502", "runs-fail", "HTTP 502: Bad Gateway (https://api.github.com/repos/org/repo/actions/runs)\n",
             "the forge could not be read for its failed workflow runs (gh exited 1: HTTP 502: Bad Gateway"),
            ("rate limit", "runs-fail", "HTTP 403: API rate limit exceeded for installation ID 1\n",
             "the forge could not be read for its failed workflow runs (gh exited 1: HTTP 403: API rate limit exceeded"),
            ("html", "runs-answer", "<!DOCTYPE html>\n<html><body>Unicorn! 502</body></html>\n",
             "the forge could not be read for its failed workflow runs (no end line after the last 2 row(s): the answer was cut short)"),
            ("checks 502", "checks-fail", "HTTP 502: Bad Gateway\n",
             "TRAIN: the forge could not be read for candidate %s of HACK-001" % cand),
            ("protection 502", "protection-fail", "gh: Server Error (HTTP 502)\n",
             "(GitHub could not be read for the required status checks of main (gh: Server Error (HTTP 502)))"),
            ("status html", "status-answer", "<html>Bad Gateway</html>|0\n",
             "(GitHub could not be read for the commit statuses of the tip (an unknown state: <html>Bad Gateway</html>))"),
            ("runs html", "wf-answer", "<html>\n",
             "(GitHub could not be read for the workflow runs of the tip (no end line after the last 1 row(s): the answer was cut short))")):
        (mock / knob).write_text(text, encoding="utf-8")
        out = merge(r, f, 0, "HACK-001", now=1003100 + 10 * len(said))
        (mock / knob).unlink()
        t = both(out)
        expect(out.returncode == 3 and ("MERGE_WAIT HACK-001 | " in t) and want in t, "%s: it waits and says why: %s" % (label, t))
        expect("nobody was blamed" in t and "MERGE_RETURNED" not in t and "MERGE_HUMAN" not in t, "%s: nobody blamed: %s" % (label, t))
        nobody_blamed(r, f, mock, ["HACK-001"], label)
        said.append(label)
    # The forge answers again: the failed jobs are asked to run again, once.
    (mock / "after-rerun").write_text("build|in_progress|\n", encoding="utf-8")
    out = merge(r, f, 0, "HACK-001", now=1003200)
    expect((mock / "rerun-asked").read_text(encoding="utf-8").split() == ["77"] and field(show(r, f, "queue/train.md"), "Rerun") == "yes"
           and "its failed jobs run again once (run 77 started)" in both(out), "the forge back: the re-run is asked: " + both(out))
    return "%s: waited, nobody blamed; the forge back: run 77 again" % ", ".join(said)


def a_forge_unread_until_the_bound_goes_to_the_human(r):
    """The listing of the runs fails at every merge until Merge-Train-Wait-Seconds: each member to the human queue with
    the reason that the forge could not be read, the branch and the record removed; no re-run asked, nobody sent back."""
    f, mock, cand, branch = red_candidate(r, "train-unread-bound", 2, project=CI_PROJECT + "Merge-Train-Wait-Seconds: 600\n")
    (mock / "runs-fail").write_text("HTTP 502: Bad Gateway\n", encoding="utf-8")
    out = merge(r, f, 0, "HACK-001", now=1003100)
    expect(out.returncode == 3 and "could not be read for its failed workflow runs" in both(out), "within the bound it waits: " + both(out))
    nobody_blamed(r, f, mock, ["HACK-001", "HACK-002"], "within the bound")
    out = merge(r, f, 0, "HACK-001", now=1003700)
    text = both(out)
    why = ("the forge gave no final answer for candidate %s in 700 s (Merge-Train-Wait-Seconds: 600); the last: build (failure) is red and "
           "the forge could not be read for the failed workflow runs of the candidate (gh exited 1: HTTP 502: Bad Gateway); nobody was blamed") % cand
    for t in ("HACK-002", "HACK-001"):
        q = show(r, f, "queue/%s.md" % t)
        expect(field(q, "State") == "HUMAN" and why in field(q, "Reason"), "%s to the human with the reason: %s\n%s" % (t, q, text))
        expect(("MERGE_HUMAN %s | " % t) in text and state(r, f, t) == "REVIEW", "said for %s: %s" % (t, text))
    expect(not (mock / "rerun-asked").exists() and "MERGE_RETURNED" not in text, "no re-run asked, nobody sent back: " + text)
    expect(main_of(r, f) == f.main_head and not show(r, f, "queue/train.md").strip(), "the base stayed, the record is gone")
    expect(r.g(f.remote, "rev-parse", "-q", "--verify", "refs/heads/" + branch, allowed=None).returncode != 0, "its branch is gone")
    return "502 until 600 s: both to the human, the forge could not be read"


def a_red_check_of_another_app_stands(r):
    """The whole listing of the runs holds no failed workflow run (the red check is another app's): when the read of the
    workflow runs of the same commit agrees (none failed there either), nothing to run again, the red stands, the task
    goes back to its owner and the line says why. When they disagree (the read of the workflow runs says one failed),
    that is no answer: the merge waits, nobody is blamed, nothing is asked or recorded (UAK-228, third review)."""
    f, mock, cand, _ = red_candidate(r, "train-other-app", 1)
    (mock / "runs-answer").write_text("77|completed|success\nuak-end 1 1\n", encoding="utf-8")
    out = merge(r, f, 0, "HACK-001", now=1003100)
    text = both(out)
    expect(out.returncode == 3 and "MERGE_WAIT HACK-001 | TRAIN: candidate %s is red (build (failure)) and the forge could not be read for its "
           "failed workflow runs (the listing holds no failed run, and the read of the workflow runs of the same commit counts 1 failed: "
           "they disagree): nobody was blamed" % cand in text, "disagreeing: it waits: " + text)
    nobody_blamed(r, f, mock, ["HACK-001"], "disagreeing")
    (mock / "wf-answer").write_text("completed|success\nuak-end 1 1\n", encoding="utf-8")
    out = merge(r, f, 0, "HACK-001", now=1003200)
    text = both(out)
    expect(out.returncode == 3 and "MERGE_RETURNED HACK-001 | build (failure) failed on the forge for candidate %s (the forge lists no failed "
           "workflow run of it to run again: the red check is not of a workflow, so the red stands)" % cand in text, "sent back, said why: " + text)
    expect(not (mock / "rerun-asked").exists() and field(show(r, f, "queue/HACK-001.md"), "State") == "RETURNED", "no re-run, returned")
    return "the listing and the workflow runs disagree: waited; they agree, no failed workflow run: the red stands, HACK-001 returned"


# The five reads a verdict of the train rests on, and how each can come back wrong. FAULT wraps the stub: `fault` in the mock
# dir names a read and a mode; that read of the next calls answers so. A whole answer is the stub's (`uak-end` last).
# `float` and `novalue` are what the real gh prints for a Go template (UAK-228, fourth review): a number as a float
# (`4.6728318316e+10`, a total `1.07e+02`) and a JSON null as `<no value>`; the kit's queries never print them (the
# recordings, the_templates_match_the_real_gh), so where they appear the query went wrong and the read is unread.
READS = ("checks", "status", "runswf", "runsid", "prot")
MODES = ("exit1", "empty", "html", "json", "cutline", "cutrows", "count", "total", "after", "word", "hang", "float", "novalue")
WORD = {"checks": "finished", "status": "okay", "runswf": "exploded", "runsid": "exploded", "prot": "<no value>"}
FAULT = r"""#!/usr/bin/env bash
call=other
case "$*" in
  *check-runs*) call=checks;; */status*) call=status;; *protection*) call=prot;;
  *actions/runs*"$(cat "$MOCK_DIR/q-failed")"*) call=runsid;; *actions/runs*) call=runswf;;
esac
real="$(dirname "$0")/gh.real"
[ -f "$MOCK_DIR/fault" ] && [ "$(cut -d'|' -f1 "$MOCK_DIR/fault")" = "$call" ] || exec "$real" "$@"
echo "$call" >> "$MOCK_DIR/faulted"
answer() { "$real" "$@" > "$MOCK_DIR/fault-real" 2>/dev/null; }
case "$(cut -d'|' -f2 "$MOCK_DIR/fault")" in
  exit1) echo 'HTTP 502: Bad Gateway' >&2; exit 1;;
  empty) exit 0;;
  html) printf '<!DOCTYPE html>\n<html><body>Unicorn!</body></html>\n';;
  json) printf '{"message":"API rate limit exceeded for installation ID 1","documentation_url":"https://docs.github.com/rest"}\n';;
  cutline) answer "$@"; head -n 1 "$MOCK_DIR/fault-real" | awk '{ printf "%s", substr($0, 1, int(length($0) / 2) + 1) }';;
  cutrows) answer "$@"; sed '$d' "$MOCK_DIR/fault-real";;
  count) answer "$@"; sed '$s/^uak-end [0-9+]* /uak-end 9 /' "$MOCK_DIR/fault-real";;
  total) answer "$@"; sed '$s/ [0-9-]*$/ 99/' "$MOCK_DIR/fault-real";;
  after) answer "$@"; cat "$MOCK_DIR/fault-real"; echo 'build|completed|success';;
  word) answer "$@"
        case "$call" in
          checks) sed '1s/|[a-z_]*|/|finished|/' "$MOCK_DIR/fault-real";;
          status) sed '1s/^[a-z_]*|/okay|/' "$MOCK_DIR/fault-real";;
          prot) sed '1s/.*/<no value>/' "$MOCK_DIR/fault-real";;
          *) sed '1s/|[a-z_]*$/|exploded/' "$MOCK_DIR/fault-real";;
        esac;;
  hang) sleep "${FAULT_SLEEP:-5}"; exec "$real" "$@";;
  float) answer "$@"
         case "$call" in
           runsid) sed '1s/^[0-9]*|/4.6728318316e+10|/' "$MOCK_DIR/fault-real";;
           status) sed '1s/|[0-9]*$/|1.3e+01/' "$MOCK_DIR/fault-real";;
           prot) sed '$s/^uak-end [0-9]*/uak-end 1e+00/' "$MOCK_DIR/fault-real";;
           *) sed '$s/ [0-9]*$/ 1.07e+02/' "$MOCK_DIR/fault-real";;
         esac;;
  novalue) answer "$@"
           case "$call" in
             status) sed '1s/^[a-z_]*|/<no value>|/' "$MOCK_DIR/fault-real";;
             prot) awk -v n="$(wc -l < "$MOCK_DIR/fault-real")" 'NR == n - 1 { $0 = "<no value>" } 1' "$MOCK_DIR/fault-real";;
             runswf) sed '1s/.*/in_progress|<no value>/' "$MOCK_DIR/fault-real";;
             *) sed '1s/|[a-z_]*|[a-z_]*$/|in_progress|<no value>/' "$MOCK_DIR/fault-real";;
           esac;;
esac
exit 0
"""
# rm_train_ci itself, on a candidate the forge has tested (resumed), the coordination calls only written down: each line of
# $3 is `read mode color`; one block a cell.
CI_HARNESS = r"""UAK_BIN=$1 TXROOT=$2 CELLS=$3 SHA=$4
for l in lib/core.sh uak-coordination lib/config.sh lib/backlog.sh lib/review-merge.sh lib/github.sh; do . "$UAK_BIN/$l" || exit 9; done
rm_coord_update() { printf '%s\n' "$1" >> "$TXROOT/log"; return 0; }
rm_train_human() { printf 'human\n' >> "$TXROOT/log"; say "MERGE_HUMAN $RM_TRAIN_LAND | $1"; }
rm_base_config() { printf '%s' "$2"; }
ID=HACK-001 BASE=main REMOTE_URL=https://github.com/org/repo.git RM_ENGINE=ci RM_ENGINE_CHECKS=build NOW=1003100
while read -r read mode color; do
  cp "$MOCK_DIR/checks-$color" "$MOCK_DIR/checks-$SHA"
  rm -f "$MOCK_DIR/rerun-asked" "$MOCK_DIR/reruns" "$MOCK_DIR/faulted" "$TXROOT/log"
  printf '%s|%s\n' "$read" "$mode" > "$MOCK_DIR/fault"
  # Only a cell about the bound has a short one (HANG_BOUND, below the stub's FAULT_SLEEP); a read that is not the faulted
  # one must never run out on a busy machine, so every other cell has a bound a loaded machine does not reach.
  if [ "$mode" = hang ]; then export UAK_FORGE_READ_SECONDS=${HANG_BOUND:-3}; else export UAK_FORGE_READ_SECONDS=120; fi
  s0=$SECONDS
  out=$( (RM_TRAIN_LAND=HACK-001 RM_TRAIN_LAND_COMMIT=$SHA RM_TRAIN_RESUMED=yes RM_TRAIN_BRANCH=uak-train/main-x RM_TRAIN_RERUN=no \
          RM_TRAIN_FAILED= RM_TRAIN_STARTED=1003000 RM_HELD=no
          rm_train_ci; echo "RC=$? RERUN=$RM_TRAIN_RERUN STARTED=$RM_TRAIN_STARTED") 2>&1 )
  printf 'CELL %s %s %s secs=%s faulted=%s asked=%s log=%s\n' "$read" "$mode" "$color" "$((SECONDS - s0))" \
    "$(cat "$MOCK_DIR/faulted" 2>/dev/null | head -n 1)" "$(cat "$MOCK_DIR/rerun-asked" 2>/dev/null | tr '\n' ' ')" "$(cat "$TXROOT/log" 2>/dev/null | tr '\n' ' ')"
  printf '%s\n' "$out" | sed 's/^/  /'
done < "$CELLS"
"""


def install_fault(r):
    stub = Path(r.env["PATH"].split(os.pathsep)[0])
    if not (stub / "gh.real").exists():
        (stub / "gh").rename(stub / "gh.real")
        (stub / "gh").write_text(FAULT, encoding="utf-8", newline="\n")
        os.chmod(str(stub / "gh"), 0o755)


def fault(mock, read=None, mode=None):
    for name in ("fault", "faulted", "rerun-asked", "reruns"):
        if (mock / name).exists():
            (mock / name).unlink()
    if read:
        (mock / "fault").write_text("%s|%s\n" % (read, mode), encoding="utf-8")


def unread_cell(read, mode, color, text, secs=0):
    """What every cell must show: a wait that says the forge could not be read, nobody blamed, nothing sent to the human."""
    label = "%s/%s/%s" % (read, mode, color)
    expect("MERGE_WAIT HACK-001 | " in text and "could not be read" in text, "%s: a wait, the forge unread: %s" % (label, text[-900:]))
    expect("MERGE_RETURNED" not in text and "MERGE_HUMAN" not in text and "OK merge" not in text, "%s: nobody blamed, nothing landed: %s" % (label, text[-900:]))
    if mode == "word":
        expect(WORD[read] in text, "%s: the unknown word is named: %s" % (label, text[-900:]))
    if mode == "novalue":
        expect("<no value>" in text, "%s: the <no value> is named: %s" % (label, text[-900:]))
    if mode == "float":
        expect("e+" in text, "%s: the float is named: %s" % (label, text[-900:]))
    if mode == "hang":
        expect(secs <= 8 and "no answer in" in text, "%s: stopped at the bound (%s s): %s" % (label, secs, text[-900:]))


def a_forge_answer_cut_short_is_unread(r):
    """Each of the five reads a verdict of the train rests on (the check runs, the commit status, the workflow runs, the
    listing of the failed runs, the protection's required checks), answered in each wrong way (gh exits 1; exit 0 with
    nothing, an HTML page, a JSON error object; cut in the middle of a line; cut between lines, the end line missing; the
    end line with a wrong count, a wrong total; a line after it; an unknown word in a field; no answer within the bound),
    on a green and on a red candidate: a wait, nobody blamed, no re-run asked or recorded, the bound's clock not reset,
    nothing landed or sent to the human. Function level (rm_train_ci on a resumed candidate) for the whole table; full
    `uak merge` runs for one mode of each read on each candidate, the cut listing `77|failure` + half of run 78 end to end,
    and the forge whole again: the green lands, the red's failed jobs are asked to run again once. Why (UAK-228, third
    review): an answer cut short with exit 0 passed a check made line by line and the task was sent back with no re-run."""
    install_fault(r)
    mock = Path(r.env["MOCK_DIR"])
    sha = "c" * 40
    (mock / "checks-green").write_text("build|completed|success\n", encoding="utf-8")
    (mock / "checks-red").write_text("build|completed|failure\n", encoding="utf-8")
    (mock / "protection-answer").write_text("build\nbuild\n", encoding="utf-8")
    (mock / "rerun-sha").write_text(sha, encoding="utf-8")
    cells = [(rd, m, c) for c in ("green", "red") for rd in READS for m in MODES]
    (r.scratch / "cells").write_text("".join("%s %s %s\n" % c for c in cells), encoding="utf-8")
    (r.scratch / "ci-harness.sh").write_text(CI_HARNESS, encoding="utf-8", newline="\n")
    tx = r.scratch / "harness-tx"
    tx.mkdir()
    t0 = time.monotonic()
    out = r.run([r.bash, (r.scratch / "ci-harness.sh").as_posix(), (PACKAGE / ".uak/bin").as_posix(), tx.as_posix(),
                 (r.scratch / "cells").as_posix(), sha], env={"HANG_BOUND": "4", "FAULT_SLEEP": "10"}, allowed=None, timeout=600)
    blocks = re.split(r"(?m)^CELL ", out.stdout)[1:]
    expect(len(blocks) == len(cells), "every cell ran (%d of %d): %s" % (len(blocks), len(cells), both(out)[-2000:]))
    unread = not_read = 0
    for (rd, m, c), block in zip(cells, blocks):
        head, text = block.split("\n", 1)
        meta = dict(kv.split("=", 1) for kv in head.split(" ")[3:] if "=" in kv)
        tail = re.search(r"RC=(\d+) RERUN=(\S*) STARTED=(\S*)", text)
        expect(head.startswith("%s %s %s " % (rd, m, c)) and tail, "cell %s %s %s: %s" % (rd, m, c, block[-900:]))
        if rd == "runsid" and c == "green":
            # A green candidate's verdict does not rest on the listing of failed runs: it is not read, and it lands.
            expect(tail.group(1) == "0" and not meta.get("faulted"), "%s/%s/green: not read, green: %s" % (rd, m, block[-600:]))
            not_read += 1
            continue
        expect(meta.get("faulted") == rd, "%s/%s/%s: the read was reached: %s" % (rd, m, c, block[-600:]))
        unread_cell(rd, m, c, text, int(meta.get("secs", "0")))
        expect(tail.group(1) == "3" and tail.group(2) == "no" and tail.group(3) == "1003000",
               "%s/%s/%s: rc 3, no re-run recorded, the clock kept: %s" % (rd, m, c, tail.group(0)))
        expect(not meta.get("asked") and not meta.get("log"), "%s/%s/%s: nothing asked or recorded: %s" % (rd, m, c, head))
        unread += 1
    took = time.monotonic() - t0
    # Full merges: one mode of each read on each candidate (the protection's HTML page on the green one: review 3's second
    # finding), then the cut listing, then the forge whole.
    full = []
    for color in ("green", "red"):
        f = board(r, "train-cut-" + color, 1, project=CI_PROJECT, forge=True)
        f.pr = GH_PR
        ship(r, f, 0, "HACK-001", 1000100, approve_now=1000200)
        fault(mock)
        out = merge(r, f, 0, "HACK-001", now=1003000)
        cand = field(show(r, f, "queue/train.md"), "Candidate")
        expect(out.returncode == 3 and cand, "%s: the forge tests it: %s" % (color, both(out)))
        (mock / ("checks-" + cand)).write_text("build|completed|%s\n" % ("success" if color == "green" else "failure"), encoding="utf-8")
        (mock / "rerun-sha").write_text(cand, encoding="utf-8")
        picks = [("checks", "cutrows"), ("status", "word"), ("runswf", "count"), ("prot", "html" if color == "green" else "json")]
        if color == "red":
            picks += [("runsid", "cutline"), ("runsid", "total")]
        now = 1003100
        for rd, m in picks:
            fault(mock, rd, m)
            now += 10
            out = merge(r, f, 0, "HACK-001", now=now)
            expect(out.returncode == 3 and (mock / "faulted").exists(), "%s %s/%s: reached: %s" % (color, rd, m, both(out)))
            unread_cell(rd, m, color, both(out))
            nobody_blamed(r, f, mock, ["HACK-001"], "%s %s/%s" % (color, rd, m))
            expect(field(show(r, f, "queue/train.md"), "Started") == "1003000", "%s %s/%s: the bound's clock kept" % (color, rd, m))
            full.append("%s/%s/%s" % (rd, m, color))
        fault(mock)
        if color == "red":
            # The reviewer's row: the listing cut inside its second line, exit 0.
            (mock / "runs-answer").write_text("77|completed|failure\n78|completed|su", encoding="utf-8")
            out = merge(r, f, 0, "HACK-001", now=now + 10)
            text = both(out)
            expect(out.returncode == 3 and "could not be read for its failed workflow runs (an answer cut short, with no final newline: 78|completed|su)" in text,
                   "the cut listing: a wait that says so: " + text)
            nobody_blamed(r, f, mock, ["HACK-001"], "the cut listing")
            (mock / "runs-answer").unlink()
            (mock / "after-rerun").write_text("build|in_progress|\n", encoding="utf-8")
            out = merge(r, f, 0, "HACK-001", now=now + 20)
            expect((mock / "rerun-asked").read_text(encoding="utf-8").split() == ["77"] and field(show(r, f, "queue/train.md"), "Rerun") == "yes"
                   and "its failed jobs run again once (run 77 started)" in both(out), "the forge whole: run 77 again, once: " + both(out))
        else:
            out = merge(r, f, 0, "HACK-001", now=now + 10)
            expect(out.returncode == 0 and main_of(r, f) == cand and state(r, f, "HACK-001") == "INTEGRATED", "the forge whole: it lands: " + both(out))
    return ("table %d cells (%d reads x %d modes x 2 candidates): %d a wait, %d not read (the listing on a green candidate, which "
            "lands) in %.0fs; full merges %d (%s), the cut listing waited; whole again: the green landed, run 77 asked once"
            % (len(cells), len(READS), len(MODES), unread, not_read, took, len(full), ", ".join(full)))


def a_candidate_that_can_never_pass_does_not_hold_the_queue(r):
    """A final answer of the forge (no run of the required check, everything else complete) drops the candidate at
    once; no answer at all drops it after Merge-Train-Wait-Seconds. Its members go to the human with the reason, its
    branch and record are removed, and the next merge starts clean. A bound of 0, or too large for the shell, is the
    default (10800 s), said once a merge: 0 dropped every candidate at once, 99999999999999999999 never expired."""
    said = []
    for label, project, checks, nows in (
            ("final", CI_PROJECT, "other|completed|success\n", [1003100]),
            ("silent", CI_PROJECT + "Merge-Train-Wait-Seconds: 600\n", "", [1003300, 1003700]),
            ("zero", CI_PROJECT + "Merge-Train-Wait-Seconds: 0\n", "", [1003300, 1013900]),
            ("huge", CI_PROJECT + "Merge-Train-Wait-Seconds: 99999999999999999999\n", "", [1003300, 1013900])):
        f = board(r, "train-never-" + label, 2, project=project, forge=True)
        f.pr = GH_PR
        mock = Path(r.env["MOCK_DIR"])
        ship_all(r, f)
        out = merge(r, f, 0, "HACK-001", now=1003000)
        tr = show(r, f, "queue/train.md")
        cand, branch = field(tr, "Candidate"), field(tr, "Branch")
        expect(out.returncode == 3 and cand, "%s: the forge tests it: %s" % (label, both(out)))
        (mock / ("checks-" + cand)).write_text(checks, encoding="utf-8")
        for k, now in enumerate(nows):
            out = merge(r, f, 0, "HACK-001", now=now)
            text = both(out)
            if label in ("zero", "huge"):
                value = "0" if label == "zero" else "99999999999999999999"
                default = ("TRAIN: Merge-Train-Wait-Seconds: %s in PROJECT.md is not a number of seconds from 1 to 999999999; "
                           "the default, 10800 s, is used." % value)
                expect(out.stdout.splitlines().count(default) == 1 and "integer expression" not in text,
                       "%s: the default, said once: %s" % (label, text))
            if k < len(nows) - 1:
                expect(out.returncode == 3 and "MERGE_WAIT HACK-001 | TRAIN: candidate" in text and field(show(r, f, "queue/train.md"), "State") == "TESTING",
                       "%s: within the bound it waits: %s" % (label, text))
        expect(out.returncode == 3, "%s: refused: %s" % (label, text))
        why = ("no check run of the tip matches the required build" if label == "final"
               else "the forge gave no final answer for candidate %s in 700 s (Merge-Train-Wait-Seconds: 600)" % cand if label == "silent"
               else "the forge gave no final answer for candidate %s in 10900 s (Merge-Train-Wait-Seconds: 10800)" % cand)
        for t in ("HACK-002", "HACK-001"):
            q = show(r, f, "queue/%s.md" % t)
            expect(field(q, "State") == "HUMAN" and why in field(q, "Reason"), "%s: %s to the human with the reason: %s\n%s" % (label, t, q, text))
            expect(("MERGE_HUMAN %s | " % t) in text, "%s: said for %s: %s" % (label, t, text))
            expect(state(r, f, t) == "REVIEW", "%s: %s not merged" % (label, t))
        expect(main_of(r, f) == f.main_head, "%s: the base stayed" % label)
        expect(not show(r, f, "queue/train.md").strip(), "%s: the train record is gone" % label)
        expect(r.g(f.remote, "rev-parse", "-q", "--verify", "refs/heads/" + branch, allowed=None).returncode != 0, "%s: its branch is gone" % label)
        out = merge(r, f, 0, "HACK-001", now=nows[-1] + 100)
        expect(out.returncode == 3 and "goes on with" not in both(out) and "TRAIN: candidate" in both(out) and "pushed to uak-train/" in both(out),
               "%s: the next merge starts clean: %s" % (label, both(out)))
        said.append(label)
    return "dropped to the human: %s" % ", ".join(said)


def a_red_forge_candidate_is_split_in_halves(r):
    """Red on the forge twice (the second time after its failed jobs ran again): the next candidate is its first half
    alone, a smaller set, the head out of it when it is not in that half."""
    f = board(r, "train-split", 4, project=CI_PROJECT, forge=True)
    f.pr = GH_PR
    mock = Path(r.env["MOCK_DIR"])
    ship_all(r, f, order=["HACK-002", "HACK-003", "HACK-004"])
    out = merge(r, f, 0, "HACK-001", now=1003000)
    tr = show(r, f, "queue/train.md")
    cand = field(tr, "Candidate")
    expect(out.returncode == 3 and field(tr, "Members") == "HACK-002 HACK-003 HACK-004 HACK-001", "4 tasks: " + both(out))
    (mock / ("checks-" + cand)).write_text("build|completed|failure\n", encoding="utf-8")
    (mock / "rerun-sha").write_text(cand, encoding="utf-8")
    (mock / "after-rerun").write_text("build|completed|failure\n", encoding="utf-8")
    out = merge(r, f, 0, "HACK-001", now=1003100)
    expect(field(show(r, f, "queue/train.md"), "Rerun") == "yes", "run again once: " + both(out))
    out = merge(r, f, 0, "HACK-001", now=1003200)
    text = both(out)
    tr = show(r, f, "queue/train.md")
    expect(out.returncode == 3 and field(tr, "Members") == "HACK-002 HACK-003" and field(tr, "Candidate") != cand,
           "the next candidate is the first half alone: %s\n%s" % (tr, text))
    expect(left_line("HACK-001", "the last candidate was red on the forge, and the first half of it (HACK-002 HACK-003) is tested alone first")
           in out.stdout.splitlines(), "the head is told why: " + text)
    expect(main_of(r, f) == f.main_head, "nothing landed")
    return "4 red, then HACK-002 HACK-003 alone"


GAMMA = "| `gamma` | added by HACK-003 |\n"


def rows_joined_belong_to_their_task(r):
    """HACK-002 and HACK-003 each add a row at the end of one table: HACK-003, merged on HACK-002 in the candidate, is
    joined by rows; HACK-002 and HACK-001 are not. Each record says only what happened to its own task."""
    from test_row_merge import BETA, CLI, DOC, WAIT, sub
    paths = {"HACK-002": CLI + "#new:row:beta", "HACK-003": CLI + "#new:row:gamma"}
    f = board(r, "train-rows", 3, paths=paths, seed={CLI: DOC},
              verify={"HACK-002": "grep -q beta " + CLI, "HACK-003": "grep -q gamma " + CLI})
    f.pr = PR
    ship_all(r, f, order=["HACK-002", "HACK-003"], files={"HACK-002": {CLI: sub(DOC, (WAIT, WAIT + BETA))},
                                                         "HACK-003": {CLI: sub(DOC, (WAIT, WAIT + GAMMA))}})
    out = merge(r, f, 0, "HACK-001", now=1003000)
    text = both(out)
    expect(out.returncode == 0, "the three land: " + text)
    landed_together(r, f, ["HACK-002", "HACK-003", "HACK-001"])
    doc = r.g(f.remote, "show", "main:" + CLI).stdout
    expect(sub(DOC, (WAIT, WAIT + BETA + GAMMA)) == doc, "both rows in main: " + doc)
    joined = {t: field(show(r, f, "tasks/%s.md" % t), "Rows-Joined") or None for t in ("HACK-002", "HACK-003", "HACK-001")}
    expect(joined == {"HACK-002": None, "HACK-003": CLI, "HACK-001": None}, "each its own Rows-Joined: %s" % joined)
    notes = [l for l in out.stdout.splitlines() if l.startswith("NOTE ")]
    expect(notes == ["NOTE HACK-003: the gate joined the rows of %s after a conflict with main, so the forge may still show "
                     "the pull request as conflicting although the merge is in main." % CLI], "the NOTE of HACK-003 only: %s" % notes)
    return "Rows-Joined only on HACK-003"


def killed(r, f, index, task, now, n):
    """`uak merge` killed (SIGKILL to its process group) inside its Nth push."""
    reset_pushes(f)
    (f.remote / "arm").write_text(str(n), encoding="utf-8")
    env = r.env.copy()
    env.update({"UAK_AGENT": "agent-%d" % (index + 1), "UAK_NOW": str(now), "UAK_REMOTE": "origin", "UAK_HUMAN": ""})
    env["TMPDIR"] = str(r.scratch)  # a SIGKILLed merge leaves its hack.* folders: here they go with the scene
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
    expect(total >= 2, "enqueue with the lock, and the publish: %d pushes" % total)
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
        expect(pushes(f) == 2, "%s: 2 pushes: %d" % (label, pushes(f)))
        rec = show(r, f, "tasks/HACK-001.md")
        # Every field and its value; the commits and the scratch names differ between the two boards.
        # The board's folder in Worktree: is written as the shell sees it (/tmp/... on Git Bash): the board's name is enough.
        norm = re.sub(r"[0-9a-f]{40}", "SHA", rec.replace("train-one-" + label, "BOARD"))
        outs[label] = sorted(re.sub(r"hack\.[A-Za-z0-9]+", "hack.X", l) for l in norm.splitlines() if ":" in l)
        expect(field(rec, "Smoke") == "full" and field(rec, "Integration-Proof") == "ancestry", "%s record: %s" % (label, rec))
        q = show(r, f, "queue/HACK-001.md")
        outs[label + "-queue"] = sorted(re.sub(r"[0-9a-f]{40}", "SHA", l) for l in q.splitlines() if ":" in l)
    expect(outs["today"] == outs["train"], "the same record: %s vs %s" % (outs["today"], outs["train"]))
    expect(outs["today-queue"] == outs["train-queue"], "the same queue entry: %s vs %s" % (outs["today-queue"], outs["train-queue"]))
    # The time is printed, and bounded only loosely: a loaded machine once made the train 15.8 s against 4.7 s.
    expect(times["train"] <= times["today"] * 3 + 30, "not far slower: %.1fs vs today %.1fs" % (times["train"], times["today"]))
    return "same line, record, queue entry and pushes; %.1fs vs today %.1fs" % (times["train"], times["today"])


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


# ---- The real gh (UAK-228, fourth review) ------------------------------------------------------------------------------
# Every read a verdict of the gate rests on had been tested against stand-ins only, and the real gh 2.102.0 did not print
# what they printed: a run id as a float (`4.6728318316e+10`), a null conclusion as `<no value>`. What follows are the real
# gh's answers to the kit's own queries, recorded on 2026-12-02 (gh 2.102.0, authenticated, GET only) from commits of
# public repositories, kept as they came (repository and commit names are public): a commit whose checks and runs were in
# progress, one red with a run still queued and a check named with `|`, one red and complete, one green, the two pages of
# a listing of 109 runs, and one with commit statuses only. RECORDED_QUERIES are the queries they were recorded with: a
# change of the kit's queries fails the_templates_match_the_real_gh until they are recorded again (run it with
# UAK_TEST_REAL_GH=1 and copy each live answer). The protection's required checks cannot be read on a repository one does
# not administer (the endpoint answers 404, as it did for cli/cli, pytorch/pytorch, microsoft/vscode, rust-lang/rust,
# nodejs/node, astral-sh/ruff and kubernetes/kubernetes): the same object, documented as the same, is the branch's
# `protection.required_status_checks`, and the kit's query was run on it (RECORDED_REQUIRED, `prefix` then the query).
# RECORDED_OLD are the real gh's answers to the Go templates the kit used before (the defect, kept as evidence).
RECORDED_QUERIES = {
    'checks': '(.check_runs[] | "\\(.name // "")|\\(.status)|\\(.conclusion // "")"), "uak-end \\(.check_runs | length) \\(.total_count)"',
    'status': '"\\(.state)|\\(.total_count)", "uak-end 1 -"',
    'runs': '(.workflow_runs[] | "\\(.status)|\\(.conclusion // "")"), "uak-end \\(.workflow_runs | length) \\(.total_count)"',
    'failed': '(.workflow_runs[] | "\\(.url | split("/") | last)|\\(.status)|\\(.conclusion // "")"), "uak-end \\(.workflow_runs | length) \\(.total_count)"',
    'required': '(.contexts // [])[], ((.checks // [])[] | .context // ""), "uak-end \\(.contexts | length)+\\(.checks | length) -"',
}
RECORDED = {
    'running': {
        "repo": 'nodejs/node', "sha": '2bf7a7ccebbbd40f930b97fe39a9766d03bdfbef', "base": 'main', "required": 'lint-py, test-macOS',
        'checks': ('test-tarball-linux|completed|success\n'
            'aarch64-darwin: with shared libraries / build|in_progress|\n'
            'x86_64-darwin: with shared libraries / build|in_progress|\n'
            'x86_64-linux: with shared libraries and perfetto / build|in_progress|\n'
            'aarch64-linux: Cache V8 build|in_progress|\n'
            'lint-readme|completed|success\n'
            'test-linux (ubuntu-24.04)|completed|success\n'
            'Build slim tarball|completed|success\n'
            'test-linux (ubuntu-24.04-arm)|completed|success\n'
            'coverage-linux|in_progress|\n'
            'build-tarball|completed|success\n'
            'test-macOS|in_progress|\n'
            'lint-yaml|completed|success\n'
            'coverage-windows|in_progress|\n'
            'lint-cpp|completed|success\n'
            'lint-pr-url|completed|success\n'
            'lint-js-and-md|completed|success\n'
            'lint-addon-docs|completed|success\n'
            'format-cpp|completed|success\n'
            'lint-py|completed|success\n'
            'lint-sh|completed|success\n'
            'lint-commit-message|completed|success\n'
            'lint-codeowners|completed|success\n'
            'build-docs|completed|success\n'
            'uak-end 24 24\n'),
        'status': ('pending|0\n'
            'uak-end 1 -\n'),
        'runs': ('completed|success\n'
            'in_progress|\n'
            'in_progress|\n'
            'completed|success\n'
            'in_progress|\n'
            'in_progress|\n'
            'completed|success\n'
            'completed|success\n'
            'completed|success\n'
            'uak-end 9 9\n'),
        'failed': ('46921012486|completed|success\n'
            '46921012119|in_progress|\n'
            '46921012307|in_progress|\n'
            '46921012021|completed|success\n'
            '46921012455|in_progress|\n'
            '46921012733|in_progress|\n'
            '46921012587|completed|success\n'
            '46921012209|completed|success\n'
            '46921012437|completed|success\n'
            'uak-end 9 9\n'),
    },
    'red': {
        "repo": 'astral-sh/ruff', "sha": '477a51798a348e0a70a9fdcc2fdf94ccbfbc9637', "base": 'main', "required": 'cargo test (linux)',
        'checks': ('CodSpeed Performance Analysis|completed|failure\n'
            'all required checks passed|completed|success\n'
            'benchmarks walltime (colour_science|static_frame)|completed|success\n'
            'benchmarks walltime (pandas|tanjun)|completed|success\n'
            'benchmarks walltime (pydantic|freqtrade|multithreaded|altair)|completed|success\n'
            'benchmarks walltime (sympy)|completed|success\n'
            'benchmarks instrumented ty (simulation: micro)|completed|success\n'
            'benchmarks instrumented ty (simulation: module_resolution)|completed|success\n'
            'benchmarks instrumented ty (memory: constraint_set)|completed|success\n'
            'benchmarks instrumented ty (memory: projects)|completed|success\n'
            'benchmarks instrumented ty (memory: micro)|completed|success\n'
            'benchmarks instrumented ty (simulation: projects)|completed|success\n'
            'benchmarks instrumented ty (simulation: constraint_set)|completed|success\n'
            'formatter instabilities and black similarity|completed|skipped\n'
            'fuzz parser|completed|skipped\n'
            'ecosystem|completed|skipped\n'
            'check playground|completed|skipped\n'
            'benchmarks instrumented (ruff)|completed|skipped\n'
            'ty completion evaluation|completed|success\n'
            'Fuzz for new ty panics|completed|success\n'
            'test ruff-lsp|completed|success\n'
            'benchmarks walltime (build)|completed|success\n'
            'test scripts|completed|success\n'
            'cargo shear|completed|success\n'
            'benchmarks instrumented ty (build)|completed|success\n'
            'cargo test (wasm)|completed|success\n'
            'cargo build (msrv)|completed|success\n'
            'cargo test (namespace-profile-macos-15)|completed|success\n'
            'cargo test (linux, release)|completed|success\n'
            'cargo test (namespace-profile-windows-2022-x86-64-16x32)|completed|success\n'
            'cargo publish dry-run|completed|success\n'
            'cargo clippy|completed|success\n'
            'cargo fuzz build|completed|success\n'
            'cargo test (linux)|completed|success\n'
            'custom-publish-mirror|completed|skipped\n'
            'custom-notify-dependents|completed|skipped\n'
            'custom-publish-playground|completed|skipped\n'
            'announce|completed|skipped\n'
            'custom-publish-docs|completed|skipped\n'
            'custom-publish-versions|completed|skipped\n'
            'custom-publish-crates|completed|skipped\n'
            'custom-publish-wasm|completed|skipped\n'
            'custom-publish-pypi|completed|skipped\n'
            'host|completed|skipped\n'
            'build-global-artifacts|completed|skipped\n'
            'custom-build-wasm|completed|skipped\n'
            'custom-build-docker|completed|skipped\n'
            'custom-build-binaries|completed|skipped\n'
            'release-gate|completed|skipped\n'
            'plan|completed|cancelled\n'
            'Compute memory usage diff|completed|success\n'
            'Compute diagnostic diff|completed|success\n'
            'Determine changes|completed|success\n'
            'shellcheck|completed|success\n'
            'mkdocs|completed|success\n'
            'cargo fmt|completed|success\n'
            'python package|completed|success\n'
            'prek|completed|success\n'
            'uak-end 58 58\n'),
        'status': ('pending|0\n'
            'uak-end 1 -\n'),
        'runs': ('completed|failure\n'
            'completed|success\n'
            'completed|success\n'
            'queued|\n'
            'completed|success\n'
            'uak-end 5 5\n'),
        'failed': ('31124505157|completed|failure\n'
            '31124505141|completed|success\n'
            '31124503991|completed|success\n'
            '31124503505|queued|\n'
            '31124503880|completed|success\n'
            'uak-end 5 5\n'),
    },
    'redfinal': {
        "repo": 'cli/cli', "sha": '9f8d4886b951bb50cf5447c98c8038295f2b87c5', "base": 'main', "required": 'build (*',
        'checks': ('CodeQL|completed|success\n'
            'CodeQL-Build (go, manual, ./.github/codeql/codeql-config.yml)|completed|success\n'
            'CodeQL-Build (actions, none, security-and-quality)|completed|success\n'
            'lint|completed|success\n'
            'integration-tests (windows-latest)|completed|success\n'
            'integration-tests (ubuntu-latest)|completed|success\n'
            'build (windows-latest)|completed|failure\n'
            'integration-tests (macos-latest)|completed|success\n'
            'govulncheck|completed|success\n'
            'build (macos-latest)|completed|failure\n'
            'build (ubuntu-latest)|completed|failure\n'
            'uak-end 11 11\n'),
        'status': ('pending|0\n'
            'uak-end 1 -\n'),
        'runs': ('completed|success\n'
            'completed|success\n'
            'completed|failure\n'
            'uak-end 3 3\n'),
        'failed': ('46697246216|completed|success\n'
            '46697246145|completed|success\n'
            '46697246159|completed|failure\n'
            'uak-end 3 3\n'),
    },
    'green': {
        "repo": 'cli/cli', "sha": 'c93d9229bbee5cda699d19a474b5eaaef95f77d3', "base": 'trunk', "required": 'build (*',
        'checks': ('CodeQL|completed|success\n'
            'close-no-help-wanted|completed|skipped\n'
            'close-from-default-branch|completed|skipped\n'
            'check-requirements / close-unmet-requirements|completed|skipped\n'
            'check-requirements / check-requirements|completed|skipped\n'
            'label-external|completed|skipped\n'
            'close-unmet-requirements|completed|skipped\n'
            'ready-for-review|completed|skipped\n'
            'build (windows-latest)|completed|success\n'
            'integration-tests (macos-latest)|completed|success\n'
            'build (macos-latest)|completed|success\n'
            'integration-tests (ubuntu-latest)|completed|success\n'
            'integration-tests (windows-latest)|completed|success\n'
            'build (ubuntu-latest)|completed|success\n'
            'CodeQL-Build (go, manual, ./.github/codeql/codeql-config.yml)|completed|success\n'
            'govulncheck|completed|success\n'
            'CodeQL-Build (actions, none, security-and-quality)|completed|success\n'
            'lint|completed|success\n'
            'uak-end 18 18\n'),
        'status': ('pending|0\n'
            'uak-end 1 -\n'),
        'runs': ('completed|skipped\n'
            'completed|success\n'
            'completed|success\n'
            'completed|success\n'
            'uak-end 4 4\n'),
        'failed': ('46699281707|completed|skipped\n'
            '46699277787|completed|success\n'
            '46699277747|completed|success\n'
            '46699277917|completed|success\n'
            'uak-end 4 4\n'),
    },
    'pages': {
        "repo": 'cli/cli', "sha": '88e8d7abc3e5b1429f05d6902e7da61b91f23f1b', "base": 'main', "required": None,
        'failed': ('46925121473|completed|success\n'
            '46924621071|completed|success\n'
            '46918774478|completed|success\n'
            '46913098833|completed|success\n'
            '46912555902|completed|success\n'
            '46906808938|completed|success\n'
            '46901959247|completed|success\n'
            '46901422343|completed|success\n'
            '46900608797|completed|success\n'
            '46900084975|completed|success\n'
            '46900081219|completed|success\n'
            '46900068859|completed|success\n'
            '46899503563|completed|success\n'
            '46899502126|completed|success\n'
            '46897943020|completed|success\n'
            '46897943088|completed|success\n'
            '46894951621|completed|success\n'
            '46890788840|completed|success\n'
            '46890124934|completed|success\n'
            '46885672923|completed|success\n'
            '46881624850|completed|success\n'
            '46881061633|completed|success\n'
            '46878178756|completed|success\n'
            '46876898972|completed|success\n'
            '46876819524|completed|success\n'
            '46876022115|completed|success\n'
            '46876021462|completed|success\n'
            '46875949060|completed|success\n'
            '46875948536|completed|success\n'
            '46874376469|completed|success\n'
            '46870394266|completed|success\n'
            '46869825026|completed|success\n'
            '46864468771|completed|success\n'
            '46860345390|completed|success\n'
            '46859928297|completed|success\n'
            '46854632330|completed|success\n'
            '46850529796|completed|success\n'
            '46850489872|completed|success\n'
            '46850011521|completed|success\n'
            '46849512159|completed|success\n'
            '46849511257|completed|success\n'
            '46844991652|completed|success\n'
            '46841409483|completed|success\n'
            '46840942687|completed|success\n'
            '46836052250|completed|success\n'
            '46832836525|completed|success\n'
            '46832336041|completed|success\n'
            '46829075722|completed|success\n'
            '46825694449|completed|success\n'
            '46825244960|completed|success\n'
            '46819738205|completed|success\n'
            '46816655740|completed|success\n'
            '46816246950|completed|success\n'
            '46812591627|completed|success\n'
            '46809648936|completed|success\n'
            '46809316145|completed|success\n'
            '46807790203|completed|success\n'
            '46807790127|completed|success\n'
            '46807732795|completed|success\n'
            '46807734104|completed|success\n'
            '46807436977|completed|success\n'
            '46807161590|completed|success\n'
            '46806886764|completed|success\n'
            '46806887343|completed|success\n'
            '46805884921|completed|success\n'
            '46805421761|completed|success\n'
            '46802404326|completed|success\n'
            '46802056518|completed|success\n'
            '46801352735|completed|success\n'
            '46800435845|completed|success\n'
            '46798090612|completed|success\n'
            '46795460343|completed|success\n'
            '46795069827|completed|success\n'
            '46792305024|completed|success\n'
            '46792253120|completed|success\n'
            '46791928661|completed|success\n'
            '46791578859|completed|success\n'
            '46791578171|completed|success\n'
            '46791548100|completed|success\n'
            '46791547241|completed|success\n'
            '46791212362|completed|success\n'
            '46791212976|completed|success\n'
            '46790772526|completed|success\n'
            '46787420777|completed|success\n'
            '46787161007|completed|success\n'
            '46784235975|completed|success\n'
            '46781798142|completed|success\n'
            '46781338726|completed|success\n'
            '46775125280|completed|success\n'
            '46772379421|completed|success\n'
            '46768570921|completed|success\n'
            '46768075023|completed|success\n'
            '46762672276|completed|success\n'
            '46758776852|completed|success\n'
            '46758162966|completed|success\n'
            '46752204829|completed|success\n'
            '46747784461|completed|success\n'
            '46747099242|completed|success\n'
            '46741363447|completed|success\n'
            '46736905036|completed|success\n'
            'uak-end 100 109\n'
            '46736365482|completed|success\n'
            '46729826269|completed|success\n'
            '46728508406|completed|failure\n'
            '46728375968|completed|success\n'
            '46728336805|completed|success\n'
            '46728318316|completed|failure\n'
            '46728312593|completed|success\n'
            '46728312711|completed|success\n'
            '46728312620|completed|success\n'
            'uak-end 9 109\n'),
    },
    'statuses': {
        "repo": 'kubernetes/kubernetes', "sha": '9e04099552957d7192a8043c01c658d03a43fa1a', "base": 'master', "required": 'pull-kubernetes-e2e-gce',
        'checks': 'uak-end 0 0\n',
        'status': ('success|13\n'
            'uak-end 1 -\n'),
        'runs': 'uak-end 0 0\n',
        'failed': 'uak-end 0 0\n',
    },
}
RECORDED_REQUIRED = {"repo": "cli/cli", "base": "trunk", "endpoint": "repos/cli/cli/branches/trunk",
                     "prefix": ".protection.required_status_checks | ",
                     "answer": ('build (macos-latest)\n'
                      'build (ubuntu-latest)\n'
                      'build (windows-latest)\n'
                      'build (macos-latest)\n'
                      'build (ubuntu-latest)\n'
                      'build (windows-latest)\n'
                      'uak-end 3+3 -\n')}
RECORDED_OLD = {
    "running.checks": ('test-tarball-linux|completed|success\n'
        'aarch64-darwin: with shared libraries / build|in_progress|<no value>\n'
        'x86_64-darwin: with shared libraries / build|in_progress|<no value>\n'
        'x86_64-linux: with shared libraries and perfetto / build|in_progress|<no value>\n'
        'aarch64-linux: Cache V8 build|in_progress|<no value>\n'
        'lint-readme|completed|success\n'
        'test-linux (ubuntu-24.04)|completed|success\n'
        'Build slim tarball|completed|success\n'
        'test-linux (ubuntu-24.04-arm)|completed|success\n'
        'coverage-linux|in_progress|<no value>\n'
        'build-tarball|completed|success\n'
        'test-macOS|in_progress|<no value>\n'
        'lint-yaml|completed|success\n'
        'coverage-windows|in_progress|<no value>\n'
        'lint-cpp|completed|success\n'
        'lint-pr-url|completed|success\n'
        'lint-js-and-md|completed|success\n'
        'lint-addon-docs|completed|success\n'
        'format-cpp|completed|success\n'
        'lint-py|completed|success\n'
        'lint-sh|completed|success\n'
        'lint-commit-message|completed|success\n'
        'lint-codeowners|completed|success\n'
        'build-docs|completed|success\n'
        'uak-end 24 24\n'),
    "red.failed": ('3.1124505157e+10|completed|failure\n'
        '3.1124505141e+10|completed|success\n'
        '3.1124503991e+10|completed|success\n'
        '3.1124503505e+10|queued|<no value>\n'
        '3.112450388e+10|completed|success\n'
        'uak-end 5 5\n'),
}
# Replays RECORDED as the real gh answered: `gh api ENDPOINT ... --jq QUERY` prints the recording of that endpoint only
# when QUERY is the one it was recorded with (q-NAME in REPLAY_DIR); a protection nobody recorded answers as the real gh
# did (404). Any other call is refused. REPLAY_ANY=1 prints the recording whatever the query (RECORDED_OLD).
REPLAY = r"""#!/usr/bin/env bash
[ "$1" = api ] || { echo "replay: only gh api" >&2; exit 1; }
q=; prev=; for a in "$@"; do [ "$prev" != --jq ] || q=$a; prev=$a; done
case "$2" in */protection/required_status_checks)
  grep -q "^$2	" "$REPLAY_DIR/index" || {
    echo '{"message":"Not Found","documentation_url":"https://docs.github.com/rest/branches/branch-protection#get-status-checks-protection","status":"404"}'
    echo 'gh: Not Found (HTTP 404)' >&2; exit 1; };;
esac
while IFS='	' read -r ep name file; do
  [ "$ep" = "$2" ] || continue
  [ -n "${REPLAY_ANY:-}" ] || [ "$q" = "$(cat "$REPLAY_DIR/q-$name")" ] || continue
  cat "$REPLAY_DIR/$file"; exit 0
done < "$REPLAY_DIR/index"
echo "replay: the real gh was not recorded answering this: $*" >&2; exit 1
"""
# The kit's own reads on one commit, as `uak merge` makes them (rm_ci_commit: protection, check runs, commit status,
# workflow runs; gh_failed_runs: the listing), with whatever gh is first in PATH. REQUIRED `-`: the listing only.
KIT_READS = r"""UAK_BIN=$1 REPO=$2 SHA=$3 BASE=$4 REQUIRED=$5
for l in lib/core.sh uak-coordination lib/config.sh lib/backlog.sh lib/review-merge.sh lib/github.sh; do . "$UAK_BIN/$l" || exit 9; done
TXROOT=$(mktemp -d "${TMPDIR:-/tmp}/uak-reads.XXXXXX") || exit 9
RM_ENGINE=ci RM_ENGINE_CHECKS=$REQUIRED
if [ "$REQUIRED" != - ]; then
  rc=0; rm_ci_commit "$REPO" "$SHA" || rc=$?
  printf 'rc=%s\nunread=%s\nwait=%s\nrunning=%s\ncount=%s\nwf_failed=%s\nsrc=%s\nred=%s\nreason=%s\n' "$rc" "$RM_CI_UNREAD" \
    "$RM_CI_WAIT" "$RM_CI_RUNNING" "$RM_CI_COUNT" "$RM_CI_WF_FAILED" "$RM_CI_REQ_SRC" "$RM_CI_RED" "$(one_line "$RM_REASON")"
fi
lrc=0; gh_failed_runs "$REPO" "$SHA" > "$TXROOT/ids" || lrc=$?
printf 'listing=%s\nids=%s\nlisting_unread=%s\n' "$lrc" "$(tr '\n' ' ' < "$TXROOT/ids" | sed 's/ $//')" "$GH_UNREAD"
rm -rf "$TXROOT"
"""
READ_OF = {"checks": "repos/{repo}/commits/{sha}/check-runs", "status": "repos/{repo}/commits/{sha}/status",
           "runs": "repos/{repo}/actions/runs?head_sha={sha}&per_page=100",
           "failed": "repos/{repo}/actions/runs?head_sha={sha}&per_page=100"}
PAGED = ("checks", "runs", "failed")


def shape(read, line, sets):
    """What a line of a read's answer is, its values left out: `end`, `row` (the grammar the kit parses) or `OTHER: line`."""
    st, cc = "(%s)" % sets["RUN_STATUS"], "(%s)" % sets["CONCLUSION"]
    if re.fullmatch(r"uak-end [0-9]+(\+[0-9]+)? ([0-9]+|-)", line):
        return "end"
    grammar = {"checks": r"(?!<no value>\|).*\|%s\|%s?" % (st, cc), "status": r"(success|pending|failure|error)\|[0-9]+",
               "runs": r"%s\|%s?" % (st, cc), "failed": r"[0-9]+\|%s\|%s?" % (st, cc), "required": r"(?!<no value>$).+"}[read]
    return "row" if re.fullmatch(grammar, line) else "OTHER: " + line


def shapes(read, text, sets):
    return sorted(set(shape(read, l, sets) for l in text.splitlines()))


def kit_reads(r, env, fx, gh_dir):
    """KIT_READS on fixture fx with gh_dir first in PATH; its key=value lines."""
    path = r.scratch / "kit-reads.sh"
    path.write_text(KIT_READS, encoding="utf-8", newline="\n")
    env = dict(env, PATH=gh_dir + os.pathsep + env["PATH"])
    out = subprocess.run([r.bash, path.as_posix(), (PACKAGE / ".uak/bin").as_posix(), fx["repo"], fx["sha"], fx["base"],
                          fx["required"] or "-"], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         universal_newlines=True, encoding="utf-8", errors="replace", timeout=600)
    got = dict(l.split("=", 1) for l in out.stdout.splitlines() if "=" in l and re.match(r"^[a-z_]+=", l))
    expect(out.returncode == 0 and "listing" in got, "the kit's reads ran on %s@%s: %s" % (fx["repo"], fx["sha"][:12], out.stdout[-1500:]))
    return got


# What the kit must make of each recording: the verdict a single merge or a train rests on.
def expect_recorded(tag, got):
    say = "%s: %s" % (tag, got)
    if tag != "pages":
        expect(got["unread"] == "no" and "could not be read" not in got["reason"], "%s: read, not unread: %s" % (tag, say))
    expect(got["listing"] == "0" and not got["listing_unread"], "the listing of the failed runs is read: " + say)
    if tag == "running":   # checks and runs in progress, their conclusion null: running, a wait; nothing failed
        expect(got["wait"] == "yes" and got["running"] == "yes" and got["reason"].startswith("Merge-Engine ci: waiting for ")
               and "test-macOS" in got["reason"] and got["ids"] == "", "in progress: a wait: " + say)
    elif tag == "red":     # a check failed, another cancelled, a workflow run still queued: red while running; one failed run
        expect(got["running"] == "yes" and "CodSpeed Performance Analysis (failure)" in got["red"] and "plan (cancelled)" in got["red"]
               and "colour_science" not in got["red"] and got["wf_failed"] == "1" and got["ids"] == "31124505157", "red, running: " + say)
    elif tag == "redfinal":  # complete and red: the failed run's id, an integer that `gh run rerun` takes
        expect(got["running"] == "no" and got["red"] == "build (windows-latest) (failure), build (macos-latest) (failure), build (ubuntu-latest) (failure)"
               and got["wf_failed"] == "1" and got["ids"] == "46697246159", "red, complete: " + say)
    elif tag == "green":   # the forge's required checks (RECORDED_REQUIRED) all success: green
        expect(got["rc"] == "0" and got["count"] == "3" and got["src"] == "the required status checks of trunk on GitHub" and got["ids"] == "",
               "green: " + say)
    elif tag == "pages":   # two pages (100 + 9 of 109): both failed runs, on the second page
        expect(got["ids"] == "46728508406 46728318316", "the pages add up, the failed runs listed: " + say)
    elif tag == "statuses":  # 13 commit statuses, success; no check run yet: a wait for the required check
        expect(got["wait"] == "yes" and "no check found on the tip yet" in got["reason"], "statuses only: a wait: " + say)


def replay_dir(r, name, entries, queries):
    d = r.scratch / name
    d.mkdir()
    index = []
    for i, (endpoint, read, text) in enumerate(entries):
        (d / ("a%d" % i)).write_text(text, encoding="utf-8", newline="\n")
        index.append("%s\t%s\ta%d\n" % (endpoint, read, i))
    (d / "index").write_text("".join(index), encoding="utf-8", newline="\n")
    for read, q in queries.items():
        with open(str(d / ("q-" + read)), "w", encoding="utf-8", newline="") as fh:
            fh.write(q)
    gh = d / "bin"
    gh.mkdir()
    (gh / "gh").write_text(REPLAY, encoding="utf-8", newline="\n")
    os.chmod(str(gh / "gh"), 0o755)
    return d, gh.as_posix()


def real_gh_ready():
    if os.environ.get("UAK_TEST_REAL_GH") != "1":
        return "UAK_TEST_REAL_GH is not 1"
    try:
        ok = subprocess.run(["gh", "auth", "status"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60).returncode == 0
    except (OSError, subprocess.SubprocessError) as e:
        return "gh: %s" % e
    return None if ok else "gh is not authenticated"


def the_templates_match_the_real_gh(r):
    """The kit asks the real gh what it parses (UAK-228, fourth review). Offline, always: the recordings were made with the
    kit's queries as they are; none holds a float or a `<no value>`; every line has the shape the kit's parsers take; the
    kit's own reads (rm_ci_commit, gh_failed_runs) on the replayed answers decide what each commit is (in progress: a
    wait; red: its integer run ids; green: green; two pages: both failed runs); the real gh's answers to the old Go
    templates (a float id, `<no value>`) are unread; the stand-in of this file, asked with the kit's queries, prints only
    lines of the recordings' shapes and refuses a Go template. Live, with UAK_TEST_REAL_GH=1 and gh authenticated: the
    same queries against the same public commits (GET only) give answers of the recorded shapes, and the kit reads them."""
    queries, sets = kit_words()
    expect(queries == RECORDED_QUERIES, "the kit's queries are the ones the real gh was recorded answering (record again "
           "with UAK_TEST_REAL_GH=1 when they change): kit %s, recorded %s" % (queries, RECORDED_QUERIES))
    expect(set(sets) == {"RUN_STATUS", "CONCLUSION"}, "the closed sets are read from github.sh: %s" % sets)
    # 1. The recordings: whole, no float, no <no value>, every line of the grammar.
    answers = [(tag, read, fx[read]) for tag, fx in RECORDED.items() for read in READ_OF if read in fx]
    answers.append(("required", "required", RECORDED_REQUIRED["answer"]))
    for tag, read, text in answers:
        expect(text.endswith("\n") and text.splitlines()[-1].startswith("uak-end "), "%s/%s ends with its end line" % (tag, read))
        expect("<no value>" not in text and not re.search(r"[0-9]e[+-][0-9]", text), "%s/%s: no null or float printed: %s" % (tag, read, text[:300]))
        bad = [s for s in shapes(read, text, sets) if s.startswith("OTHER")]
        expect(not bad, "%s/%s: every line is one the kit parses: %s" % (tag, read, bad))
    expect(any("|" in l.rsplit("|", 2)[0] for l in RECORDED["red"]["checks"].splitlines()), "a real check name holds `|`")
    expect(RECORDED["pages"]["failed"].count("uak-end ") == 2, "the listing came in two pages")
    # 2. The kit's own reads on the replayed recordings.
    entries = []
    for tag, fx in RECORDED.items():
        for read in READ_OF:
            if read in fx:
                entries.append((READ_OF[read].format(**fx), read, fx[read]))
    entries.append(("repos/%(repo)s/branches/%(base)s/protection/required_status_checks" % RECORDED_REQUIRED, "required",
                    RECORDED_REQUIRED["answer"]))
    _, gh = replay_dir(r, "replay", entries, RECORDED_QUERIES)
    env = dict(r.env, REPLAY_DIR=(r.scratch / "replay").as_posix())
    said = []
    for tag, fx in RECORDED.items():
        expect_recorded(tag, kit_reads(r, env, fx, gh))
        said.append(tag)
    # 3. The real gh's answers to the old templates: unread, the float and the <no value> named.
    old = [("repos/nodejs/node/commits/%s/check-runs" % RECORDED["running"]["sha"], "checks", RECORDED_OLD["running.checks"]),
           ("repos/astral-sh/ruff/actions/runs?head_sha=%s&per_page=100" % RECORDED["red"]["sha"], "failed", RECORDED_OLD["red.failed"])]
    _, ghold = replay_dir(r, "replay-old", old, RECORDED_QUERIES)
    env_old = dict(r.env, REPLAY_DIR=(r.scratch / "replay-old").as_posix(), REPLAY_ANY="1")
    got = kit_reads(r, env_old, RECORDED["running"], ghold)
    expect(got["unread"] == "yes" and "<no value>" in got["reason"], "the old template's <no value>: unread: %s" % got)
    got = kit_reads(r, env_old, dict(RECORDED["red"], required=None), ghold)
    expect(got["listing"] == "1" and "3.1124505157e+10" in got["listing_unread"], "the old template's float id: unread: %s" % got)
    # 4. The stand-in prints the recordings' shapes, and only for the kit's queries.
    stub = Path(r.env["PATH"].split(os.pathsep)[0]) / "gh"
    mock = Path(r.env["MOCK_DIR"])
    sha = "d" * 40
    seen = {}
    for rows in ("build|in_progress|\nlint|queued|\n", "build|completed|failure\nlint|completed|success\n"):
        (mock / ("checks-" + sha)).write_text(rows, encoding="utf-8")
        for read in ("checks", "status", "runs", "failed"):
            o = r.run([r.bash, stub.as_posix(), "api", READ_OF[read].format(repo="org/repo", sha=sha), "--paginate", "--jq", queries[read]])
            seen.setdefault(read, set()).update(shapes(read, o.stdout, sets))
    (mock / "protection-answer").write_text("build\nbuild\n", encoding="utf-8")
    o = r.run([r.bash, stub.as_posix(), "api", "repos/org/repo/branches/main/protection/required_status_checks", "--jq", queries["required"]])
    (mock / "protection-answer").unlink()
    seen["required"] = set(shapes("required", o.stdout, sets))
    for read, got_shapes in seen.items():
        expect(got_shapes == {"row", "end"}, "the stand-in's %s answer has the real gh's shapes: %s" % (read, sorted(got_shapes)))
    o = r.run([r.bash, stub.as_posix(), "api", READ_OF["failed"].format(repo="org/repo", sha=sha), "--paginate", "--template",
               '{{range .workflow_runs}}{{.id}}|{{.status}}|{{.conclusion}}{{"\\n"}}{{end}}'], allowed=None)
    expect(o.returncode != 0 and not o.stdout.strip(), "the stand-in refuses a Go template: %s" % both(o))
    # 5. Live: the same queries, the same commits, the real gh.
    why = real_gh_ready()
    if why:
        print("SKIP the_templates_match_the_real_gh live part (no live forge: %s)" % why, flush=True)
        _skips.append("the_templates_match_the_real_gh/live")
        return "recordings of %d commits read as recorded (%s), the old templates' float and <no value> unread, the stand-in of the real shapes; live: skipped" % (len(RECORDED), ", ".join(said))
    live = dict(os.environ)
    for tag, fx in RECORDED.items():
        for read in READ_OF:
            if read not in fx:
                continue
            cmd = ["gh", "api", READ_OF[read].format(**fx)] + (["--paginate"] if read in PAGED else []) + ["--jq", queries[read]]
            o = subprocess.run(cmd, env=live, stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, timeout=300)
            expect(o.returncode == 0, "live %s/%s: gh answered: %s" % (tag, read, o.stderr[-400:]))
            expect("<no value>" not in o.stdout and not re.search(r"[0-9]e[+-][0-9]", o.stdout), "live %s/%s: no null or float" % (tag, read))
            expect(shapes(read, o.stdout, sets) == shapes(read, fx[read], sets),
                   "live %s/%s: the shape of the recording: %s vs %s" % (tag, read, shapes(read, o.stdout, sets), shapes(read, fx[read], sets)))
        got = kit_reads(r, live, fx, os.path.dirname(shutil.which("gh", path=live.get("PATH")) or "gh"))
        expect(got.get("unread", "no") == "no" and got["listing"] == "0", "live %s: the kit reads the real gh: %s" % (tag, got))
    o = subprocess.run(["gh", "api", RECORDED_REQUIRED["endpoint"], "--jq", RECORDED_REQUIRED["prefix"] + queries["required"]], env=live,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, timeout=300)
    expect(o.returncode == 0 and shapes("required", o.stdout, sets) == shapes("required", RECORDED_REQUIRED["answer"], sets),
           "live required: the shape of the recording: %s" % (o.stdout + o.stderr)[-400:])
    return "recordings of %d commits read as recorded (%s), the old templates' float and <no value> unread, the stand-in of the real shapes; live: the same shapes, read" % (len(RECORDED), ", ".join(said))


def a_running_candidate_waits_then_lands_or_is_run_again(r):
    """The healthy forge end to end, the stand-in answering with the real gh's recorded rows (RECORDED): checks and
    workflow runs in progress (their conclusion empty, as the real gh prints a null for the kit's query) is a wait that
    says the runs go, never "could not be read"; the same candidate complete and green lands. A complete red candidate:
    its failed run is asked to run again once, by the integer id the real listing gave; red again, its task is sent back."""
    def rows(text):
        return "".join(l + "\n" for l in text.splitlines() if not l.startswith("uak-end "))
    mock = Path(r.env["MOCK_DIR"])
    f = board(r, "train-real-green", 1, project=CI_PROJECT, forge=True)
    f.pr = GH_PR
    ship(r, f, 0, "HACK-001", 1000100, approve_now=1000200)
    out = merge(r, f, 0, "HACK-001", now=1003000)
    cand = field(show(r, f, "queue/train.md"), "Candidate")
    expect(out.returncode == 3 and cand, "the forge tests it: " + both(out))
    (mock / ("checks-" + cand)).write_text(rows(RECORDED["running"]["checks"]) + "build|in_progress|\n", encoding="utf-8")
    (mock / "wf-answer").write_text(RECORDED["running"]["runs"], encoding="utf-8")
    (mock / "runs-answer").write_text(RECORDED["running"]["failed"], encoding="utf-8")
    out = merge(r, f, 0, "HACK-001", now=1003100)
    text = both(out)
    expect(out.returncode == 3 and ("MERGE_WAIT HACK-001 | TRAIN: candidate %s of HACK-001" % cand) in text and "waiting for " in text
           and "build" in text and "when the runs have finished" in text, "in progress: a wait for the runs: " + text)
    expect("could not be read" not in text and "MERGE_HUMAN" not in text, "in progress is not unread: " + text)
    nobody_blamed(r, f, mock, ["HACK-001"], "in progress")
    (mock / ("checks-" + cand)).write_text(rows(RECORDED["green"]["checks"]) + "build|completed|success\n", encoding="utf-8")
    (mock / "wf-answer").write_text(RECORDED["green"]["runs"], encoding="utf-8")
    (mock / "runs-answer").write_text(RECORDED["green"]["failed"], encoding="utf-8")
    out = merge(r, f, 0, "HACK-001", now=1003200)
    expect(out.returncode == 0 and main_of(r, f) == cand and state(r, f, "HACK-001") == "INTEGRATED", "green: it lands: " + both(out))
    # Red and complete: run 46697246159 (the real listing's failed run) asked once, then blamed.
    for name in ("wf-answer", "runs-answer"):
        (mock / name).unlink()
    g = board(r, "train-real-red", 1, project=CI_PROJECT, forge=True)
    g.pr = GH_PR
    ship(r, g, 0, "HACK-001", 1000100, approve_now=1000200)
    out = merge(r, g, 0, "HACK-001", now=1003000)
    cand = field(show(r, g, "queue/train.md"), "Candidate")
    expect(out.returncode == 3 and cand, "the forge tests the red one: " + both(out))
    red = rows(RECORDED["redfinal"]["checks"]) + "build|completed|failure\n"
    (mock / ("checks-" + cand)).write_text(red, encoding="utf-8")
    (mock / "rerun-sha").write_text(cand, encoding="utf-8")
    (mock / "wf-answer").write_text(RECORDED["redfinal"]["runs"], encoding="utf-8")
    (mock / "runs-answer").write_text(RECORDED["redfinal"]["failed"], encoding="utf-8")
    (mock / "after-rerun").write_text(red.replace("build|completed|failure", "build|in_progress|"), encoding="utf-8")
    out = merge(r, g, 0, "HACK-001", now=1003100)
    text = both(out)
    def asked():
        return (mock / "rerun-asked").read_text(encoding="utf-8").split() if (mock / "rerun-asked").exists() else []
    expect(out.returncode == 3 and asked() == ["46697246159"]
           and "its failed jobs run again once (run 46697246159 started)" in text and field(show(r, g, "queue/train.md"), "Rerun") == "yes",
           "red: the real failed run asked to run again, once, by its integer id: " + text)
    (mock / ("checks-" + cand)).write_text(red, encoding="utf-8")
    out = merge(r, g, 0, "HACK-001", now=1003200)
    text = both(out)
    expect(out.returncode == 3 and "MERGE_RETURNED HACK-001 | " in text and "(and again when run once more)" in text
           and asked() == ["46697246159"], "red again: sent back, no second re-run: " + text)
    expect(main_of(r, g) == g.main_head and field(show(r, g, "queue/HACK-001.md"), "State") == "RETURNED", "the base stayed")
    return "real rows in progress: a wait; green: landed; red: run 46697246159 asked once, then HACK-001 sent back"


CASES = [a_conflict_names_both_tasks, approved_tasks_land_in_one_candidate, the_base_is_the_commit_that_was_tested,
         a_red_candidate_sends_back_only_its_culprit, an_unstable_job_is_recorded_and_not_blamed,
         a_task_for_the_human_leaves_the_candidate, a_killed_merge_leaves_nothing_between, one_task_is_merged_as_today,
         a_member_that_may_not_merge_alone_waits_out, a_member_that_pushes_during_the_test_is_not_landed,
         a_forged_candidate_branch_never_lands, rows_joined_belong_to_their_task,
         a_failed_job_is_run_again_only_when_it_really_starts, a_candidate_that_can_never_pass_does_not_hold_the_queue,
         a_red_forge_candidate_is_split_in_halves, a_forge_that_cannot_be_read_blames_nobody,
         a_forge_unread_until_the_bound_goes_to_the_human, a_red_check_of_another_app_stands, a_forge_answer_cut_short_is_unread,
         the_templates_match_the_real_gh, a_running_candidate_waits_then_lands_or_is_run_again]

# Windows is about six times slower at spawning git and bash than Linux: the two short scenes keep the file under 300 s.
WINDOWS_SET = ("a_conflict_names_both_tasks", "one_task_is_merged_as_today")
# The scenes run three at a time: each has a Runner, a folder, remotes and a `gh` stand-in of its own, and its clock is
# UAK_NOW. These run first, with nothing beside them: the first compares the seconds of two merges, the second bounds the
# seconds of a read that hangs, the third prints its own SKIP line.
ALONE = (one_task_is_merged_as_today, a_forge_answer_cut_short_is_unread, the_templates_match_the_real_gh)


def main():
    global PACKAGE
    parser = argparse.ArgumentParser()
    parser.add_argument("--case")
    parser.add_argument("--package", type=Path, default=PACKAGE)
    parser.add_argument("--jobs", type=int, default=1 if WINDOWS else 3, help="independent scenes at once")
    args = parser.parse_args()
    PACKAGE = args.package.resolve()
    failed = 0

    def one(case):
        """(passed, its line) of one scene, in a folder of its own that is gone when it ends."""
        scratch = Path(tempfile.mkdtemp(prefix="uak-train-"))
        t0 = time.monotonic()
        try:
            r = runner(scratch)
            if case is a_conflict_names_both_tasks:
                orig = r.fixture
                r.fixture = lambda name, paths=None, count=4, **kw: orig(
                    name, paths=dict(paths, **{"HACK-002": FILES["HACK-002"] + ", " + FILES["HACK-001"]}), count=count, **kw)
            said = case(r)
            return True, "PASS %s (%.0fs): %s" % (case.__name__, time.monotonic() - t0, said)
        except Failure as e:
            return False, "FAIL %s (%.0fs): %s" % (case.__name__, time.monotonic() - t0, str(e)[:6000])
        finally:
            rmtree(scratch)

    cases = [c for c in CASES if (not args.case or c.__name__ == args.case)
             and (not WINDOWS or args.case or c.__name__ in WINDOWS_SET)]
    done = {case: one(case) for case in cases if case in ALONE}
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, args.jobs)) as pool:
        running = {case: pool.submit(one, case) for case in cases if case not in ALONE}
        for case in cases:  # the lines in the order of CASES
            ok, line = done[case] if case in done else running[case].result()
            failed += not ok
            print(line, flush=True)
    skipped = len(_skips)
    why = ["%s (no live forge)" % s for s in _skips]
    if WINDOWS and not args.case:
        skipped += len(CASES) - len(WINDOWS_SET)
        why.append("on Windows only %s run: the others take over 300 s there; they run on Linux and macOS" % " and ".join(WINDOWS_SET))
    print("MERGE_TRAIN_RESULT %s failed=%d skipped=%d%s" % ("PASS" if failed == 0 else "FAIL", failed, skipped,
                                                           (" (%s)" % "; ".join(why)) if why else ""))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
