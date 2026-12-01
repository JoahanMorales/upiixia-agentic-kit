#!/usr/bin/env python3
"""UAK-117: `uak metrics` prints every speed number next to its instability number, from claims only.
Why (audit of v6.5.0, docs/audit-2026-11.md section 4): `stats` counts events but pairs no speed with its cost and has no
per-command error rate or duration. A synthetic claims checkout (--claims DIR, in a folder with a space and an accent)."""
import argparse
import calendar
import json
import os
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_hack import expect, resolve_binary  # noqa: E402

T0 = 1800000000
DAY = 86400


def put(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="")


def task(c, tid, state="INTEGRATED", hist=(), extra=""):
    put(c / "tasks" / (tid + ".md"), "# %s\nID: %s\nState: %s\nOwner: a-1\nUpdated: %d\n%s" % (tid, tid, state, T0, extra))
    lines = "\n".join("- %d | %s | %s | %s | Harness: claude-code | Model: m1" % h for h in hist)
    put(c / "worklog" / ("WL-1-a-1-%s-hack.x.md" % tid), "# worklog/WL-1-a-1-%s-hack.x.md · %s\n\n## History\n%s\n" % (tid, tid, lines))


def claims(tmp, n_ledger=30):
    c = Path(tmp) / "claims é dir"
    # UAK-001: rejected once, approved, merged by the gate. UAK-002: straight through, integrated by hand, later reopened.
    task(c, "UAK-001", hist=[(T0, "CLAIMED", "a-1", "claim"), (T0 + 3600, "REVIEW", "a-1", "done; PR x"),
                             (T0 + 4200, "REVIEW", "r-1", "review; reject; SHA abcdef0123; reviewer r-1"),
                             (T0 + 5400, "REVIEW", "a-1", "done; PR x"),
                             (T0 + 6000, "REVIEW", "r-1", "review; approve; SHA 1234567abc; reviewer r-1"),
                             (T0 + 7200, "INTEGRATED", "a-2", "merge; smoke PASS")])
    task(c, "UAK-002", hist=[(T0, "CLAIMED", "a-1", "claim"), (T0 + 7200, "REVIEW", "a-1", "done"),
                             (T0 + 7300, "REVIEW", "r-1", "review; approve; SHA 7654321abc; reviewer r-1"),
                             (T0 + 9000, "INTEGRATED", "h-1", "integrate; recorded by h-1"),
                             (T0 + 9500, "CLAIMED", "a-1", "claim")], extra="Unreviewed: yes\n")
    task(c, "UAK-005", hist=[(T0, "CLAIMED", "a-1", "claim"), (T0 + 100, "REVIEW", "a-1", "done"),
                             (T0 + 200, "REVIEW", "r-1", "review; approve; SHA aaaaaaa111; reviewer r-1"),
                             (T0 + 300, "REVIEW", "a-1", "done"),
                             (T0 + 400, "REVIEW", "r-1", "review; approve; SHA bbbbbbb222; reviewer r-1"),
                             (T0 + 500, "INTEGRATED", "Ana", "integrate; recorded by Ana")])
    put(c / "meta" / "agents" / "Ana.md", "# Ana\nAgent: Ana\nRole: human\n")
    task(c, "UAK-003", state="CLAIMED", hist=[(T0 + DAY, "CLAIMED", "a-1", "claim")])
    put(c / "backlog" / "TASKS.md", "## UAK-004 · fix (follow-up of UAK-001)\n\n- **Type:** follow-up\n- **Follow-up of:** UAK-001\n")
    put(c / "queue" / "UAK-001.md", "# q\nTask: UAK-001\nReason: Shared resource/CI needs a human: kit/x\nUpdated: %d\n" % T0)
    put(c / "queue" / "UAK-002.md", "# q\nTask: UAK-002\nReason: Waiting for queue\nUpdated: %d\n" % T0)
    put(c / "DECISIONS.md", "# d\n- %d | allow | Ana | freeze exception: UAK-001 | Why: x\n" % T0)
    rows = ["# ledger: epoch, command, task, exit, code, ms, agent, harness"]
    rows.append("#sum\tclaim\tfail\t5")
    for i in range(n_ledger):  # status: 30 calls, 3 fail, ms 10..300
        rows.append("%d\tstatus\t-\t%s\t-\t%d\ta-1\tclaude-code" % (T0 + i, "2" if i % 10 == 0 else "0", 10 * (i + 1)))
    rows.append("%d\tdone\tUAK-001\t1\tred-missing\t500\ta-1\tclaude-code" % (T0 + 50))
    rows.append("%d\tdone\tUAK-001\t0\t-\t700\ta-1\tclaude-code" % (T0 + 60))
    rows.append("%d\tbb\t-\t-\t-\t-\ta-1\tclaude-code" % (T0 + 70))  # ended in an exec: outcome unknown
    put(c / "metrics" / "2027-01-15-1.tsv", "\r\n".join(rows) + "\r\n")  # CRLF on purpose
    return c


def run(r, c, *args, extra=None):
    env = dict(os.environ, UAK_METRICS_NOW=str(T0 + 3 * DAY))
    for k in ("UAK_REMOTE", "UAK_BASE"):
        env.pop(k, None)
    p = subprocess.run([r["bash"], str(r["pkg"] / "bin" / "metrics"), "--claims", str(c)] + list(args), cwd=str(c.parent), env=env,
                       capture_output=True, text=True, timeout=120)
    expect(p.returncode == 0, "rc %d: %s" % (p.returncode, p.stdout + p.stderr))
    return p.stdout


def throughput_is_printed_with_instability(r):
    out = run(r, claims(r["tmp"]))
    expect("integrated 3 · reopened 1 · followed up 1 · Unreviewed 1" in out, out)
    expect("reopened 1 of 3 · followed up 1 of 3 · Unreviewed 1 of 3" in out, out)
    expect("claim to INTEGRATED: median 2.0 h (3 tasks)" in out, out)  # 7200 s, 9000 s and 500 s -> median 2 h
    expect("rejected at least once: 1 of 3 reviewed tasks" in out and "new tip after an approval (rework without a reject): 1 of 3 reviewed" in out and "review rounds per task: 1.67 (5 rounds in 3 tasks, 1 of 5 rounds rejected;" in out, out)
    order = [out.index(k) for k in ("tasks integrated per day", "speed and its cost", "per command", "human interventions", "work outside the kit")]
    expect(order == sorted(order), "sections out of order")
    expect("sent to a human: 1 of 2 queued tasks (Shared resource/CI needs a human 1)" in out and "1 freeze exceptions" in out, out)
    expect("no human (event `merge`): 1 of 3" in out and "base history is not available here" in out and "not told apart): 2 of 3" in out and "with an agent identity 1 of 2 · by a human (Role: human) 1 of 2 · Unreviewed: yes 1 of 2" in out and "manual notes: not recorded yet" in out, out)
    return "throughput next to reopened, followed up, Unreviewed"


def per_command_error_rate_and_p95(r):
    out = run(r, claims(r["tmp"]))
    line = [x for x in out.splitlines() if x.strip().startswith("status ") and "call(s)" in x][0]
    expect("30 call(s)" in line and "errors 3 of 30 (10%)" in line and "median 155 ms" in line and "p95 290 ms" in line, line)
    claim = [x for x in out.splitlines() if x.strip().startswith("claim ") and "call(s)" in x][0]
    expect("5 call(s)" in claim and "errors 5 of 5" in claim and "(" not in claim.split("errors")[1].split("·")[0], claim)
    bb = [x for x in out.splitlines() if x.strip().startswith("bb ") and "call(s)" in x][0]
    expect("errors 0 of 0" in bb, bb)  # an exec'd command: outcome unknown, not counted as a success
    return "error rate, median, p95 per command"


def small_samples_print_counts(r):
    out = run(r, claims(r["tmp"], n_ledger=5))
    line = [x for x in out.splitlines() if x.strip().startswith("status ") and "call(s)" in x][0]
    expect("errors 1 of 5" in line and "%" not in line and "p95 -" in line, line)
    expect("%" not in out.split("work outside")[0].split("human interventions")[0].split("tasks integrated per day")[1], "percentage under 20 events")
    return "counts, no percentage under 20"


def merge_paths_classified_by_base_history(r):
    c = claims(r["tmp"])
    # More tasks: engine merge commit + integrate, forge PR merge, forge squash, none found. PR numbers come from the PR field.
    for tid, pr in (("UAK-010", "pull/3"), ("UAK-011", "pull/7"), ("UAK-012", "pull/9"), ("UAK-013", "pull/new/feat/uak-013")):
        task(c, tid, hist=[(T0, "CLAIMED", "a-1", "claim"), (T0 + 60, "INTEGRATED", "a-3", "integrate; recorded by a-3")],
             extra="PR: https://github.com/o/r/%s\n" % pr)
    # A task whose own Merge-Commit field names another task's merge must not take that one's class.
    put(c / "tasks" / "UAK-013.md", (c / "tasks" / "UAK-013.md").read_text() + "Merge-Commit: deadbeef\n")
    repo = c.parent
    g = lambda *a: subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "init.defaultBranch=main"] + list(a), cwd=str(repo),
                                  capture_output=True, text=True, check=True)
    g("init", "-q")
    for subject in ("root", "Merge UAK-010 reviewed by kit-r1 (human-authorized merge: engine file)", "Merge pull request #7 from o/feat/uak-011",
                    "UAK-012: a squash (#9)", "harness: regenerate (UAK-013 changed its source)"):
        g("commit", "-q", "--allow-empty", "-m", subject)
    out = run(r, c)
    for want in ("by the gate, no human (event `merge`): 1 of 7", "engine merge commit, then integrate): 1 of 7",
                 "then recorded with integrate: 2 of 7", "merge commit not found or of another kind: 3 of 7",
                 "classified by the base's own history"):
        expect(want in out, want + "\n" + out)
    m = json.loads(run(r, c, "--json"))["merge_paths"]
    expect(m["basis"] == "base history" and m["gate_built_human_landed"] == {"n": 1, "of": 7} and m["forge"] == {"n": 2, "of": 7}
           and m["gate_pushed"] == {"n": 1, "of": 7} and m["recorded_unclassified"] == {"n": 3, "of": 7}, m)
    return "gate / engine merge landed by a human / forge, from the base history"


def task_view_lists_review_rounds(r):
    c = claims(r["tmp"])
    out = run(r, c, "--task", "UAK-001")
    expect("review rounds: 2" in out and "1. reject by r-1 on abcdef0" in out and "2. approve by r-1 on 1234567" in out, out)
    expect("integrated: by a-2 (gate merge)" in out, out)
    expect("done 2 (1 failed)" in out and "error: done exit 1 red-missing" in out, out)
    expect("REJECTED (rework)" in out and "APPROVED (waiting for the merge)" in out and "REVIEW (waiting for a reviewer)" in out, out)
    expect("integrated: by h-1 (integrate), recorded Unreviewed" in run(r, c, "--task", "UAK-002"), "uak-002")
    return "one task: states, rounds, who integrated, errors"


def json_has_stable_keys(r):
    c = claims(r["tmp"])
    m = json.loads(run(r, c, "--json"))
    expect(list(m) == ["since_days", "tasks", "throughput", "flow", "commands", "human", "merge_paths", "outside"], list(m))
    expect(sorted(m["throughput"]) == ["days", "followed_up", "integrated", "reopened", "unreviewed"], m["throughput"])
    expect(sorted(m["flow"]) == ["claim_to_integrated_hours", "new_tip_after_approval", "rejected_tasks", "review_rounds"], m["flow"])
    expect(m["throughput"]["reopened"] == {"n": 1, "of": 3} and m["flow"]["rejected_tasks"] == {"n": 1, "of": 3}, m["flow"])
    st = [x for x in m["commands"] if x["command"] == "status"][0]
    expect(st["errors"] == {"n": 3, "of": 30} and st["p95_ms"] == 290 and sorted(st) == ["calls", "command", "errors", "median_ms", "p95_ms", "timed"], st)
    expect(m["outside"]["manual_notes"] == {"recorded": False, "count": 0}, m["outside"])
    t = json.loads(run(r, c, "--task", "UAK-001", "--json"))
    expect(sorted(t) == ["commands", "errors", "integrated", "owner", "rounds", "state", "states", "task"], sorted(t))
    w = json.loads(run(r, c, "--since", "2", "--json"))  # window: only the task last moved within 2 days
    expect(w["tasks"]["n"] == 1 and w["since_days"] == 2, w["tasks"])
    return "documented keys"


def old_lines_are_counted_apart(r):
    """UAK-136: lines with no exit code (written before every command was timed) are counted as 'outcome not recorded'."""
    c = claims(r["tmp"])
    out = run(r, c)
    bb = [x for x in out.splitlines() if x.strip().startswith("bb ") and "call(s)" in x][0]
    expect("outcome not recorded: 1" in bb, bb)
    st = [x for x in out.splitlines() if x.strip().startswith("status ") and "call(s)" in x][0]
    expect("outcome not recorded" not in st, st)
    # A command that ran with an exit code and ms never prints "errors 0 of 0" nor "median -".
    rows = open(str(c / "metrics" / "2027-01-15-1.tsv"), encoding="utf-8", newline="").read()
    rows += "%d\tmetrics\t-\t0\t-\t42\ta-1\tclaude-code\r\n" % (T0 + 80)
    put(c / "metrics" / "2027-01-15-1.tsv", rows)
    out = run(r, c)
    mt = [x for x in out.splitlines() if x.strip().startswith("metrics ") and "call(s)" in x][0]
    expect("errors 0 of 1" in mt and "median 42 ms" in mt and "outcome not recorded" not in mt, mt)
    return "old lines apart"


def git(cwd, *args, **env):
    e = dict(os.environ, **env)
    p = subprocess.run(["git"] + list(args), cwd=str(cwd), env=e, capture_output=True, text=True)
    expect(p.returncode == 0, "git %s: %s" % (args, p.stderr))


def direct_commits_inside_a_window(r):
    """UAK-136: 'commits on the base with no task' is computed inside a --since window (first-parent commits of it)."""
    c = claims(r["tmp"])
    repo = Path(r["tmp"]) / "repo é"
    repo.mkdir()
    git(repo, "init", "-q")
    git(repo, "symbolic-ref", "HEAD", "refs/heads/main")
    for i, (when, msg) in enumerate([(T0 - 20 * DAY, "root"), (T0 - 10 * DAY, "old direct"), (T0 + 2 * DAY + 100, "direct in the window"),
                                     (T0 + 2 * DAY + 200, "UAK-001 · a task commit")]):
        (repo / "f").write_text(str(i))
        git(repo, "add", "f")
        d = "@%d +0000" % when
        git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", msg, GIT_AUTHOR_DATE=d, GIT_COMMITTER_DATE=d)
    env = dict(os.environ, UAK_METRICS_NOW=str(T0 + 3 * DAY))
    for k in ("UAK_REMOTE", "UAK_BASE"):
        env.pop(k, None)
    def go(*a):
        p = subprocess.run([r["bash"], str(r["pkg"] / "bin" / "metrics"), "--claims", str(c)] + list(a), cwd=str(repo), env=env,
                           capture_output=True, text=True, timeout=120)
        expect(p.returncode == 0, p.stdout + p.stderr)
        return p.stdout
    whole = go()
    expect("commits on the base with no task: 2 of 4 first-parent commits" in whole, whole)
    win = go("--since", "1")
    expect("commits on the base with no task: 1 of 2 first-parent commits" in win, win)
    expect("n/a" not in win.split("work outside the kit")[1].split("recorded as")[0], win)
    return "window counts first-parent commits"


def manual_notes_print_zero(r):
    """UAK-136: 'manual notes' prints a count, 0 included, once a black box of the window comes from a version that records them."""
    c = claims(r["tmp"])
    put(c / "blackbox" / "2027-01-15.md", "# Black box\n\n- 2027-01-15T10:00Z | v6.6.0 | claude-code | solo | auto | bug | status | old kit | fix: -\n")
    out = run(r, c)
    expect("manual notes: not recorded yet" in out, out)   # only a version that does not record them
    put(c / "blackbox" / "2027-01-16.md", "# Black box\n\n- 2027-01-16T10:00Z | v6.7.0 | claude-code | solo | auto | bug | status | new kit | fix: -\n")
    out = run(r, c)
    expect("manual notes: 0" in out, out)
    m = json.loads(run(r, c, "--json"))
    expect(m["outside"]["manual_notes"] == {"recorded": True, "count": 0}, m["outside"])
    return "zero is printed"


# ---- UAK-201: `uak metrics --trend` (weeks, causes, lessons) -------------------------------------------------------------
def ts(day, hour=12):
    y, m, d = (int(x) for x in day.split("-"))
    return calendar.timegm((y, m, d, hour, 0, 0))


NOW = ts("2026-11-27")   # a Friday: its week starts Monday 2026-11-23; last 7 days = 11-20 12:00 .. 11-27 12:00


def mk(c, tid, claim_day, done_day, rej=None, how="merge", paths="", shown=""):
    """A task claimed on claim_day, rejected once when `rej` is not None ('' = a reject with no cause: an old entry), integrated."""
    t0 = ts(claim_day, 8)
    h = [(t0, "CLAIMED", "a-1", "claim; next: x" + ("; lessons shown " + shown if shown else ""))]
    if rej is not None:
        h.append((t0 + 600, "REVIEW", "r-1", "review; reject; SHA abcdef0123; reviewer r-1" + ("; cause " + rej if rej else "")))
        h.append((t0 + 900, "REVIEW", "a-1", "done; PR x"))
    h.append((t0 + 1200, "REVIEW", "r-1", "review; approve; SHA 1234567abc; reviewer r-1"))
    h.append((ts(done_day), "INTEGRATED", "a-2" if how == "merge" else "h-1", "merge; smoke PASS" if how == "merge" else "integrate; recorded by h-1"))
    task(c, tid, hist=h, extra=("Paths: %s\n" % paths if paths else ""))


def trend_claims(tmp):
    c = Path(tmp) / "claims é dir"
    # Week of 11-16: six tasks, four rejected (timing x2, wording-false x1, one with no cause), two integrated by a human, plus an old reject with no cause.
    for i, (rej, how) in enumerate([("timing", "merge"), ("timing", "merge"), ("wording-false", "integrate"), (None, "integrate"), (None, "merge"), ("", "merge")]):
        mk(c, "UAK-1%02d" % i, "2026-11-16", "2026-11-17", rej=rej, how=how)
    # Week of 11-23: six tasks, one rejected for security, all by the gate; two saw lessons #1 and #2.
    for i, rej in enumerate(["security", None, None, None, None, None]):
        mk(c, "UAK-2%02d" % i, "2026-11-24", "2026-11-25", rej=rej, shown="#1,#2" if i < 2 else "")
    # Week of 11-09: three tasks only.
    for i in range(3):
        mk(c, "UAK-3%02d" % i, "2026-11-10", "2026-11-11", rej="protocol" if i == 0 else None)
    return c


def trend(r, c, *args):
    return run(r, c, "--trend", *args, extra=None) if False else run_at(r, c, NOW, "--trend", *args)


def run_at(r, c, now, *args):
    env = dict(os.environ, UAK_METRICS_NOW=str(now))
    p = subprocess.run([r["bash"], str(r["pkg"] / "bin" / "metrics"), "--claims", str(c)] + list(args), cwd=str(c.parent), env=env,
                       capture_output=True, text=True, timeout=120)
    expect(p.returncode == 0, "rc %d: %s" % (p.returncode, p.stdout + p.stderr))
    return p.stdout


def block(out, title):
    lines = out.splitlines()
    i = [n for n, l in enumerate(lines) if l.startswith(title)][0]
    j = i + 1
    while j < len(lines) and lines[j].startswith("  "):
        j += 1
    return "\n".join(lines[i:j])


def trend_compares_two_weeks(r):
    out = trend(r, trend_claims(r["tmp"]))
    a, b = block(out, "week of 2026-11-16"), block(out, "week of 2026-11-23")
    expect("6 task(s) integrated" in a and "rejected at least once: 4 of 6 (67%)" in a, a)
    expect("needed a human at merge (integrated after the gate did not merge): 2 of 6 (33%)" in a, a)
    expect("review rounds per task: 1.67 (10 rounds, 6 reviewed tasks)" in a, a)
    expect("6 task(s) integrated" in b and "rejected at least once: 1 of 6 (17%)" in b and "2 of 6" not in b and "0 of 6 (0%)" in b, b)
    expect("review rounds per task: 1.17 (7 rounds, 6 reviewed tasks)" in b, b)
    expect("claim to INTEGRATED: median 28.0 h (6 tasks)" in b, b)  # claimed 08:00, integrated 12:00 the next day = 28 h
    last, before = block(out, "last 7 days ("), block(out, "the 7 days before")
    expect("1 of 6 (17%)" in last and "4 of 6 (67%)" in before, last + before)
    expect(out.index("week of 2026-11-16") < out.index("week of 2026-11-23") < out.index("last 7 days"), out)
    t = json.loads(trend(r, trend_claims(r["tmp"]), "--json"))
    expect(sorted(t) == ["before_that", "last_7_days", "lessons", "min_tasks", "weeks"] and t["last_7_days"]["rejected"] == {"n": 1, "of": 6}, sorted(t))
    return "two weeks and the rolling 7 against 7"


def a_week_with_few_tasks_says_so(r):
    out = trend(r, trend_claims(r["tmp"]))
    w = block(out, "week of 2026-11-09")
    expect("3 task(s) integrated · fewer than 5 tasks" in w and "rejected at least once: 1 of 3 (fewer than 5 tasks: no percentage)" in w, w)
    expect("%" not in w.replace("no percentage", "") and "n/a: fewer than 5 tasks" in w, w)
    expect("median n/a" in w and "per task: n/a" in w, w)
    full = block(out, "week of 2026-11-16")
    expect("fewer than 5" not in full.split("\n")[0], full)
    # the week with exactly five tasks gets its percentage
    c = Path(r["tmp"]) / "five"
    for i in range(5):
        mk(c, "UAK-4%02d" % i, "2026-11-24", "2026-11-25", rej="timing" if i == 0 else None)
    five = block(run_at(r, c, NOW, "--trend"), "week of 2026-11-23")
    expect("1 of 5 (20%)" in five and "fewer than 5 tasks" not in five, five)
    # an empty ledger: no task at all
    empty = Path(r["tmp"]) / "empty"
    (empty / "tasks").mkdir(parents=True)
    out = run_at(r, empty, NOW, "--trend")
    expect("0 task(s) integrated" in out and "no lessons recorded" in out, out)
    return "under five: counts and the words, never a percentage"


def causes_are_counted_per_week(r):
    out = trend(r, trend_claims(r["tmp"]))
    a, b = block(out, "week of 2026-11-16"), block(out, "week of 2026-11-23")
    expect("reject causes (4 rejects): timing 2 · no cause recorded 1 · wording-false 1" in a, a)
    expect("reject causes (1 reject): security 1" in b, b)
    expect("reject causes (1 reject): protocol 1" in block(out, "week of 2026-11-09"), out)
    # a line from before the causes existed is never guessed
    expect("no cause recorded 1" in a and "no cause recorded" not in b, out)
    # a corrupt ledger line next to good ones does not stop the report
    c = trend_claims(r["tmp"])
    put(c / "metrics" / "2026-11-20-1.tsv", "garbage\n\t\t\n#sum\tx\n")
    expect("reject causes (4 rejects)" in trend(r, c), "corrupt ledger")
    return "causes per week, old rejects as no cause recorded"


def lesson_effect_is_counted_or_too_few(r):
    c = Path(r["tmp"]) / "lessons"
    mk(c, "UAK-500", "2026-11-01", "2026-11-02", rej="timing", paths="kit/x/a.py")        # the lesson's own task: rejected for timing
    mk(c, "UAK-501", "2026-11-02", "2026-11-03", rej="wording-false", paths="kit/y.py")    # a lesson whose task has other causes
    for i in range(5):   # before lesson #1 (11-10) on its path: two rejected with timing
        mk(c, "UAK-51%d" % i, "2026-11-05", "2026-11-06", rej="timing" if i < 2 else None, paths="kit/x/b.py")
    mk(c, "UAK-519", "2026-11-05", "2026-11-06", paths="docs/z.md")                         # other paths: not counted
    for i in range(5):   # saw lesson #1: none rejected with timing, one with another cause
        mk(c, "UAK-52%d" % i, "2026-11-20", "2026-11-21", rej="security" if i == 0 else None, paths="kit/x/c.py", shown="#1")
    for i in range(3):   # saw lesson #2 only: too few
        mk(c, "UAK-53%d" % i, "2026-11-21", "2026-11-22", paths="kit/y.py", shown="#2")
    put(c / "memory" / "LESSONS.md", "# Lessons\n\n- 1 | %d | kit-r1 | UAK-500 | kit/x/* | a lesson\n- 2 | %d | kit-r1 | UAK-501 | kit/y.py | another\n"
        "- 3 | %d | kit-r1 | UAK-530 | kit/z.py | no reject behind it\n" % (ts("2026-11-10"), ts("2026-11-11"), ts("2026-11-12")))
    out = trend(r, c)
    expect("lesson #1 (cause timing, from UAK-500): saw it 0 of 5 tasks rejected with it · before it 2 of 5" in out, out)
    expect("lesson #2 (cause wording-false, from UAK-501): too few to tell (3 tasks saw it, 3 before it)" in out
           or "lesson #2 (cause wording-false, from UAK-501): too few to tell (3 tasks saw it" in out, out)
    expect("lesson #3 (from UAK-530): its task has no recorded reject cause: cannot be judged (0 tasks saw it)" in out, out)
    # a forgotten lesson disappears; shown counts are in the week lines
    put(c / "memory" / "LESSONS.md", (c / "memory" / "LESSONS.md").read_text() + "- 4 | %d | kit-r1 | - | - | forget #1\n" % ts("2026-11-13"))
    expect("lesson #1" not in trend(r, c), "forgotten")
    wk = block(trend(r, c), "week of 2026-11-16")
    expect("lessons shown at claim (8 claims): #1 x5 · #2 x3" in wk or "lessons shown at claim (8 claims): #2 x3 · #1 x5" in wk, wk)
    return "saw vs before, too few to tell, no cause"


# ---- UAK-208: refused claims, the forge's checks at review, the trend as data ---------------------------------------------
def refusal(c, tid, held_by, on, epoch, name=None):
    put(c / "refusals" / ("%s--%d-%s.md" % (tid, epoch, name or held_by)),
        "# refusal\nTask: %s\nHeld-By: %s\nHolder: a-9\nOn: %s\nRefused: %d\nAgent: a-1\n" % (tid, held_by, on, epoch))


def waiting_claims(tmp):
    c = Path(tmp) / "claims é dir"
    # Week of 11-23: UAK-501 refused 09:00 on a.py#f, claimed 13:00 (4 h). UAK-502 refused 09:00 on a.py#f and 10:00 on b.py, claimed
    # the next day 09:00 (24 h on a.py#f, 23 h on b.py). UAK-503 was refused and never claimed: it counts nowhere.
    task(c, "UAK-501", hist=[(ts("2026-11-24", 13), "CLAIMED", "a-1", "claim; next: x"), (ts("2026-11-24", 20), "INTEGRATED", "a-2", "merge")])
    task(c, "UAK-502", hist=[(ts("2026-11-23", 7), "CLAIMED", "a-1", "claim; next: x"), (ts("2026-11-25", 9), "CLAIMED", "a-1", "claim; next: x"),
                             (ts("2026-11-25", 20), "INTEGRATED", "a-2", "merge")])
    task(c, "UAK-503", state="AVAILABLE", hist=[])
    refusal(c, "UAK-501", "UAK-500", "a.py#f", ts("2026-11-24", 9))
    refusal(c, "UAK-502", "UAK-500", "a.py#f", ts("2026-11-24", 9))
    refusal(c, "UAK-502", "UAK-499", "b.py", ts("2026-11-24", 10))
    refusal(c, "UAK-503", "UAK-500", "a.py#f", ts("2026-11-24", 9))
    # Week of 11-16: one task refused 08:00 on c.py, claimed 10:00 (2 h). Week of 11-09: nothing recorded (an old ledger).
    task(c, "UAK-504", hist=[(ts("2026-11-17", 10), "CLAIMED", "a-1", "claim; next: x"), (ts("2026-11-17", 20), "INTEGRATED", "a-2", "merge")])
    refusal(c, "UAK-504", "UAK-498", "c.py", ts("2026-11-17", 8))
    for i in range(3):
        mk(c, "UAK-3%02d" % i, "2026-11-10", "2026-11-11")
    return c


def a_refused_claim_is_recorded(r):
    from test_hack import Runner
    run = Runner(r["kit"], Path(r["tmp"]), r["bash"], resolve_binary("git"))
    f = run.fixture("m208-refused", {"HACK-001": "src/one.txt", "HACK-002": "src/one.txt", "HACK-003": "src/one.txt"}, count=3)
    first = f.claim(0, "HACK-001", now=1000000)
    expect("refusals/" not in " ".join(f.files(".")) and "refusals" not in first.stdout, "a claim that succeeds at once writes nothing new: " + " ".join(f.files(".")))
    out = f.claim(1, "HACK-002", now=1000600, allowed=(3,))
    expect("overlaps HACK-001" in out.stdout + out.stderr, "still a refusal: " + out.stdout + out.stderr)
    names = [n for n in f.files(".") if n.startswith("refusals/")]
    expect(len(names) == 1, "one record: %s" % names)
    rec = f.show(names[0])
    for want in ("Task: HACK-002", "Held-By: HACK-001", "On: src/one.txt", "Refused: 1000600", "Agent: agent-2"):
        expect(want in rec, "%s in the record: %s" % (want, rec))
    f.claim(1, "HACK-002", now=1000900, allowed=(3,))
    expect(len([n for n in f.files(".") if n.startswith("refusals/")]) == 1, "the same refusal again keeps the first time: %s" % f.files("."))
    # A claims branch that refuses the push: the refusal stays a plain refusal, never a new error.
    hook = f.remote / "hooks" / "pre-receive"
    hook.parent.mkdir(exist_ok=True)
    hook.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8", newline="\n")
    hook.chmod(hook.stat().st_mode | stat.S_IXUSR)
    out = f.claim(2, "HACK-003", now=1001000, allowed=(3,))
    expect("overlaps HACK-001" in out.stdout + out.stderr and "GIT_ERROR" not in out.stdout + out.stderr, "plain refusal when the push fails: " + out.stdout + out.stderr)
    return "refused once: task, holder, file, time; a failing push is still a refusal"


def waiting_hours_are_counted_per_week(r):
    out = trend(r, waiting_claims(r["tmp"]))
    a, b, old = block(out, "week of 2026-11-23"), block(out, "week of 2026-11-16"), block(out, "week of 2026-11-09")
    expect("waited for another task's claim: 28.0 h in 2 task(s)" in a, a)   # 4 h + 24 h; UAK-503 never claimed
    expect("most waited for: a.py#f 28.0 h (2 tasks) · b.py 23.0 h (1 task)" in a, a)
    expect("waited for another task's claim: 2.0 h in 1 task(s)" in b and "most waited for: c.py 2.0 h (1 task)" in b, b)
    expect("waited for another task's claim: no data" in old, old)
    j = json.loads(trend(r, waiting_claims(r["tmp"]), "--json"))
    w = [x for x in j["weeks"] if x["label"] == "week of 2026-11-23"][0]["waiting"]
    expect(w["tasks"] == 2 and w["hours"] == 28.0 and w["files"][0] == {"on": "a.py#f", "hours": 28.0, "tasks": 2}, json.dumps(w))
    return "hours from the first refusal to the claim, per week, top files; no data for old weeks"


# ---- the forge's checks at review: a fake `gh` on PATH, as test_merge_engine_policy does ------------------------------------
GH_FAKE = """#!/usr/bin/env bash
[ -z "${MOCK_LOG:-}" ] || printf '%s\\n' "$*" >> "$MOCK_LOG"
[ -z "${MOCK_SLOW:-}" ] || sleep "$MOCK_SLOW"
[ -z "${MOCK_GH_DOWN:-}" ] || exit 1
case "$2" in */check-runs) cat "$MOCK_CHECKS";; *) exit 1;; esac
"""


def forge_runner(r):
    import test_merge_engine_policy as pol
    run = pol.runner(Path(r["tmp"]))
    (Path(r["tmp"]) / "stub" / "gh").write_text(GH_FAKE, encoding="utf-8", newline="\n")
    run.env["MOCK_LOG"] = (Path(r["tmp"]) / "gh.log").as_posix()
    return pol, run


def review_events(f):
    return [l for l in f.show(f.worklog("HACK-001")).splitlines() if "| review; " in l]


def verdict_records_the_checks(r):
    pol, run = forge_runner(r)
    pol.forge(run, "m208-checks")
    f = pol.fixture(run, "m208-checks", "src/app.txt")
    tip = pol.ship(f, run)                                                   # approved while every check is green
    for k, (text, verdict) in enumerate([("lint|completed|failure\n", "reject"), ("build|in_progress|\nlint|completed|success\n", "reject"),
                                         (pol.GREEN, "reject")]):
        pol.checks(run, text)
        pol.approve(f, "HACK-001", tip, now=1000040 + k, verdict=verdict)
    ev = review_events(f)
    got = [e.split(" | ")[3].rsplit("(", 1)[-1].rstrip(")") for e in ev]
    expect(got == ["checks green", "checks red", "checks running", "checks green"], "the checks at each verdict: %s" % ev)
    expect("Checks: green" in f.show("reviews/HACK-001.md"), f.show("reviews/HACK-001.md"))
    return "green, red, running, green: what the forge said when the reviewer looked"


def a_failed_check_with_a_bar_in_its_name_is_red(r):
    pol, run = forge_runner(r)
    pol.forge(run, "m208-bar")
    f = pol.fixture(run, "m208-bar", "src/app.txt")
    tip = pol.ship(f, run)
    cases = [("build|completed|success\nlint (a|b)|completed|failure\n", "red"),
             ("build|completed|success\nlint|completed|failure\r\n", "red"),
             ("build|completed|success\nlint|completed|\n", "unknown"),
             ("build|completed|success\nlint|completed|brand_new_word\n", "unknown"),
             ("build|completed|success\ngarbage\n", "unknown"),
             ("build|completed|success\nlint|completed|succ", "unknown"),
             ("build|completed|success\r\nlint|completed|skipped\r\n", "green"),
             ("", "unknown")]
    for k, (text, want) in enumerate(cases):
        pol.checks(run, text)
        pol.approve(f, "HACK-001", tip, now=1000060 + k, verdict="reject")
        got = review_events(f)[-1].split(" | ")[3].rsplit("(", 1)[-1].rstrip(")")
        expect(got == "checks " + want, "%r gave %s, wanted %s" % (text, got, want))
    return "a bar in a name cannot hide a failure; a line that does not parse is unknown, never skipped"


def no_forge_records_unknown(r):
    from test_review_merge import fixture, ready, approve
    pol, run = forge_runner(r)
    f = fixture(run, "m208-noforge", count=1)
    tip = ready(f, 0, "HACK-001")
    pol.judge(f)
    approve(f, "HACK-001", tip)
    ev = review_events(f)
    expect(len(ev) == 1 and ev[0].split(" | ")[3].endswith("(checks unknown)"), "no forge: %s" % ev)
    expect("Checks: unknown" in f.show("reviews/HACK-001.md"), f.show("reviews/HACK-001.md"))
    log = Path(run.env["MOCK_LOG"])
    expect(not log.exists() or log.read_text(encoding="utf-8").strip() == "", "no network call without a forge: %s" % (log.read_text() if log.exists() else ""))
    return "unknown, and the forge was never called"


def a_slow_forge_does_not_delay_the_review(r):
    pol, run = forge_runner(r)
    pol.forge(run, "m208-slow")
    f = pol.fixture(run, "m208-slow", "src/app.txt")
    tip = pol.ship(f, run)
    run.env["MOCK_SLOW"] = "25"
    started = time.monotonic()
    out = pol.approve(f, "HACK-001", tip, now=1000050, verdict="reject")
    took = time.monotonic() - started
    expect(out.returncode == 0 and took < 15, "the review returned after %.1f s: %s" % (took, out.stdout + out.stderr))
    expect(review_events(f)[-1].split(" | ")[3].endswith("(checks unknown)"), review_events(f)[-1])
    return "a forge that sleeps 25 s: the review took %.1f s and recorded unknown" % took


def trend_is_given_as_data(r):
    c = waiting_claims(r["tmp"])
    mk(c, "UAK-601", "2026-11-24", "2026-11-25", rej="timing")
    mk(c, "UAK-602", "2026-11-24", "2026-11-25", rej="timing")
    for tid, checks_ in (("UAK-601", "green"), ("UAK-602", "red")):
        p = c / "worklog" / ("WL-1-a-1-%s-hack.x.md" % tid)
        p.write_text(p.read_text(encoding="utf-8").replace("reviewer r-1; cause timing", "reviewer r-1 (checks " + checks_ + "); cause timing"), encoding="utf-8", newline="")
    out = trend(r, c)
    expect("rejects given on a green commit: 1 of 2 rejects" in block(out, "week of 2026-11-23"), block(out, "week of 2026-11-23"))
    raw = trend(r, c, "--json")
    j = json.loads(raw)                                                       # the whole stdout is one JSON document
    w = [x for x in j["weeks"] if x["label"] == "week of 2026-11-23"][0]
    expect(w["rejects_on_green"] == {"n": 1, "of": 2, "tasks": 1, "unknown": 0}, json.dumps(w["rejects_on_green"]))
    tb = w["tasks_behind"]
    expect(sorted(tb) == ["claim_to_integrated", "integrated", "lessons_shown", "reject_causes", "rejected", "rejects_on_green", "reviewed", "waiting"], sorted(tb))
    expect(tb["integrated"] == 4 and tb["waiting"] == 2 and tb["rejected"] == 2 and tb["reject_causes"] == {"timing": 2}, json.dumps(tb))
    old = [x for x in j["weeks"] if x["label"] == "week of 2026-11-09"][0]
    expect(old["waiting"] == {"tasks": 0, "hours": None, "files": []} and old["rejects_on_green"]["of"] == 0, json.dumps(old["waiting"]))
    expect("last_7_days" in j and "waiting" in j["last_7_days"] and "tasks_behind" in j["before_that"], sorted(j["last_7_days"]))
    return "valid JSON, a count of tasks behind every number, no data as zero tasks"



TESTS = [a_refused_claim_is_recorded, waiting_hours_are_counted_per_week, verdict_records_the_checks, a_failed_check_with_a_bar_in_its_name_is_red, no_forge_records_unknown,
         a_slow_forge_does_not_delay_the_review, trend_is_given_as_data, trend_compares_two_weeks, a_week_with_few_tasks_says_so, causes_are_counted_per_week, lesson_effect_is_counted_or_too_few, merge_paths_classified_by_base_history, throughput_is_printed_with_instability, per_command_error_rate_and_p95, small_samples_print_counts, task_view_lists_review_rounds,
         json_has_stable_keys, old_lines_are_counted_apart, direct_commits_inside_a_window, manual_notes_print_zero]


# ---- UAK-225: how parallel the work really was ---------------------------------------------------------------------------
def plan_line(c, ids, epoch):
    p = c / "DECISIONS.md"
    old = p.read_text(encoding="utf-8") if p.exists() else "# d\n"
    put(p, old + "- %d | plan | h-1 | tasks added: %s | Why: x\n" % (epoch, " ".join(ids)))


def base_repo(repo, merges):
    """A repo whose main has a 10-line f.txt and one engine merge commit per (task, line number changed)."""
    repo.mkdir(parents=True, exist_ok=True)
    git(repo, "init", "-q")
    git(repo, "symbolic-ref", "HEAD", "refs/heads/main")
    lines = ["line %d" % i for i in range(1, 11)]
    (repo / "f.txt").write_text("\n".join(lines) + "\n")
    git(repo, "add", "f.txt")
    git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "root")
    for tid, n in merges:
        lines[n - 1] = "%s changed %d" % (tid, n)
        (repo / "f.txt").write_text("\n".join(lines) + "\n")
        git(repo, "add", "f.txt")
        git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "Merge %s reviewed by kit-r1" % tid)


def parallel_claims(tmp, paths=("f.txt", "f.txt")):
    """UAK-701 holds f.txt from T0 to T0+2 h (in review from +1 h, approved +1.25 h). UAK-702 was planned before, wanted f.txt,
    was refused once at +1 h and claimed at +3 h: ready and held out 2.0 h, of which 1.0 h after a refusal. UAK-703 depends on 701
    and was claimed at +2.5 h: it waited 1.0 h for 701 while 701 was in review (+1 h .. +2 h)."""
    c = Path(tmp) / "claims é dir"
    task(c, "UAK-701", hist=[(T0, "CLAIMED", "a-1", "claim"), (T0 + 3600, "REVIEW", "a-1", "done; PR x"),
                             (T0 + 4500, "REVIEW", "r-1", "review; approve; SHA 1234567abc; reviewer r-1"),
                             (T0 + 7200, "INTEGRATED", "a-2", "merge; smoke PASS")], extra="Paths: %s\n" % paths[0])
    task(c, "UAK-702", hist=[(T0 + 10800, "CLAIMED", "a-1", "claim"), (T0 + 14400, "REVIEW", "a-1", "done; PR x"),
                             (T0 + 14500, "REVIEW", "r-1", "review; approve; SHA 7654321abc; reviewer r-1"),
                             (T0 + 20000, "INTEGRATED", "a-2", "merge; smoke PASS")], extra="Paths: %s\n" % paths[1])
    task(c, "UAK-703", hist=[(T0 + 9000, "CLAIMED", "a-1", "claim"), (T0 + 12600, "REVIEW", "a-1", "done; PR x"),
                             (T0 + 16000, "INTEGRATED", "a-2", "merge; smoke PASS")], extra="Paths: g.txt\nDepends: UAK-701\n")
    plan_line(c, ["UAK-701", "UAK-702", "UAK-703"], T0 - 100)
    refusal(c, "UAK-702", "UAK-701", "f.txt", T0 + 3600)
    return c


def pj(r, c, *args):
    return json.loads(run(r, c, "--json", *args))["tasks"]["parallel"]


def a_wait_nobody_tried_is_counted(r):
    c = parallel_claims(r["tmp"])
    base_repo(c.parent, [("UAK-701", 2), ("UAK-702", 8)])
    w = pj(r, c)["waits"]["path"]
    expect(w["hours"] == 2.0 and w["tried_hours"] == 1.0 and w["untried_hours"] == 1.0 and w["tasks"] == 1, json.dumps(w))
    expect(w["hours"] == w["tried_hours"] + w["untried_hours"], "the two parts add up to the whole, never to more")
    out = run(r, c)
    expect("waited for a path held by another task: 2.0 h" in out and "of those: 1.0 h after a refused claim" in out
           and "1.0 h nobody tried" in out, out)
    return "ready and held out: 2.0 h, 1.0 h of it after a refusal, 1.0 h nobody tried"


def the_wait_for_a_dependency_in_review_is_counted(r):
    c = parallel_claims(r["tmp"])
    base_repo(c.parent, [("UAK-701", 2), ("UAK-702", 8)])
    p = pj(r, c)
    d = p["waits"]["dependency_in_review"]
    expect(d["hours"] == 1.0 and d["tasks"] == 1, json.dumps(d))   # 701 handed in at +1 h, integrated at +2 h; before it was being built
    expect(p["waits"]["path"]["tasks"] == 1, "703's wait is not also a path wait: " + json.dumps(p["waits"]))
    expect("waited for a dependency that was handed in and not yet integrated: 1.0 h" in run(r, c), run(r, c))
    return "1.0 h in review, not counted as a wait for a path"


def false_sharing_is_the_share_of_waits_for_nothing(r):
    c = parallel_claims(r["tmp"])
    base_repo(c.parent, [("UAK-701", 2), ("UAK-702", 8)])
    f = pj(r, c)["false_sharing"]
    expect(f["share"] == {"n": 1, "of": 1} and f["not_known"] == 0 and f["files"][0]["on"] == "f.txt" and f["files"][0]["hours"] == 2.0, json.dumps(f))
    expect("touched no line in common, by the merged lines: 1 of 1" in run(r, c), run(r, c))
    sub = Path(r["tmp"]) / "same line"
    sub.mkdir()
    c = parallel_claims(sub)
    base_repo(c.parent, [("UAK-701", 5), ("UAK-702", 5)])
    f = pj(r, c)["false_sharing"]
    expect(f["share"] == {"n": 0, "of": 1} and f["files"] == [], json.dumps(f))
    # Both reserved the same region: a region in common, whatever the lines.
    sub = Path(r["tmp"]) / "same region"
    sub.mkdir()
    c = parallel_claims(sub, paths=("f.txt#top", "f.txt#top"))
    base_repo(c.parent, [("UAK-701", 2), ("UAK-702", 8)])
    expect(pj(r, c)["false_sharing"]["share"] == {"n": 0, "of": 1}, "the same region is a real wait")
    # Two different regions of one file do not wait for each other at all (the engine lets both claim).
    sub = Path(r["tmp"]) / "other region"
    sub.mkdir()
    c = parallel_claims(sub, paths=("f.txt#top", "f.txt#bottom"))
    base_repo(c.parent, [("UAK-701", 2), ("UAK-702", 8)])
    expect(pj(r, c)["waits"]["path"]["hours"] == 0.0, "different regions: no wait")
    return "1 of 1 for other lines, 0 of 1 for the same line or region"


def the_width_of_the_work_is_shown(r):
    c = parallel_claims(r["tmp"])
    base_repo(c.parent, [("UAK-701", 2), ("UAK-702", 8)])
    p = pj(r, c)
    b = p["building"]
    expect(b["most_at_once"] == 2 and b["days"] == 1 and b["median_day_peak"] == 2, json.dumps(b))   # 702 and 703 are built together from +3 h
    k = p["work_per_clock_hour"]
    expect(k["work_hours"] == 3.0 and k["clock_hours"] == 5.6 and k["value"] == 0.54, json.dumps(k))
    wt = p["waits"]
    expect(wt["review"]["hours"] == 0.3 and wt["merge"]["hours"] == 2.3 and wt["person"]["hours"] == 0.0, json.dumps(wt))
    expect(p["regions"] == {"n": 0, "of": 3}, json.dumps(p["regions"]))
    out = run(r, c)
    expect("How parallel the work was" in out and "most tasks being built at once: 2" in out and "0.54 h of work per hour of the clock" in out, out)
    t = json.loads(run(r, c, "--trend", "--json"))
    expect(all("parallel" in w for w in t["weeks"]) and "parallel" in t["last_7_days"], sorted(t["weeks"][0]))
    return "peak, day median, work per clock hour, the five waits, the share with regions"


def a_number_not_known_is_not_zero(r):
    c = Path(r["tmp"]) / "claims é dir"
    task(c, "UAK-801", hist=[(T0, "CLAIMED", "a-1", "claim"), (T0 + 3600, "INTEGRATED", "a-2", "merge")], extra="Paths: a.py\n")
    p = pj(r, c)
    expect(p["building"]["most_at_once"] is None and p["building"]["median_day_peak"] is None and p["work_per_clock_hour"]["value"] is None, json.dumps(p))
    expect(p["waits"]["path"] is None and p["waits"]["dependency_in_review"] is None, "no plan record: ready cannot be told: " + json.dumps(p["waits"]))
    expect(p["false_sharing"]["share"] is None, json.dumps(p["false_sharing"]))
    out = run(r, c)
    expect("How parallel the work was" in out and "most tasks being built at once: not known" in out, out)
    # A pair that waited whose merges cannot be found is shown as not known, and the share stays unknown.
    sub = Path(r["tmp"]) / "no merges"
    sub.mkdir()
    c = parallel_claims(sub)
    f = pj(r, c)["false_sharing"]
    expect(f["share"] is None and f["not_known"] == 1, json.dumps(f))
    expect("1 pair(s) not known" in run(r, c), run(r, c))
    return "null in JSON and not known in text, never 0"


TESTS += [a_wait_nobody_tried_is_counted, the_wait_for_a_dependency_in_review_is_counted, false_sharing_is_the_share_of_waits_for_nothing,
          the_width_of_the_work_is_shown, a_number_not_known_is_not_zero]


# ---- UAK-225, after the first review: what the numbers must not get wrong ---------------------------------------------------
def gx(cwd, *args, input=None):
    p = subprocess.run(["git"] + list(args), cwd=str(cwd), input=input, capture_output=True)
    expect(p.returncode == 0, "git %s: %s" % (args, p.stderr.decode("utf-8", "replace")))
    return p.stdout.decode("utf-8", "replace").strip()


def plumbing_repo(repo, commits):
    """A repo on main with one commit per (subject, {path: text, or None to remove}), made by one `git fast-import`: no file is
    written on disk, so a name no file system can hold (or holds differently) is still a name in the commit."""
    repo.mkdir(parents=True, exist_ok=True)
    gx(repo, "init", "-q")
    gx(repo, "symbolic-ref", "HEAD", "refs/heads/main")
    out = bytearray()
    for i, (subject, files) in enumerate(commits):
        sub = subject.encode("utf-8")
        out += b"commit refs/heads/main\ncommitter t <t@t> %d +0000\ndata %d\n%s\n" % (T0 + i * 60, len(sub), sub)
        for path, text in files.items():
            q = '"%s"' % path.replace("\\", "\\\\").replace('"', '\\"') if any(c in path for c in '"\\\n') else path
            if text is None:
                out += b"D " + q.encode("utf-8") + b"\n"
            else:
                body = text.encode("utf-8")
                out += b"M 100644 inline " + q.encode("utf-8") + b"\ndata %d\n%s\n" % (len(body), body)
        out += b"\n"
    gx(repo, "fast-import", "--quiet", input=bytes(out))


def ten(**edit):
    return ["line %d" % i if str(i) not in edit else edit[str(i)] for i in range(1, 11)]


def txt(lines):
    return "\n".join(lines) + "\n"


def false_pair(r, name, commits, paths=("f.txt", "f.txt")):
    """UAK-702 waited for UAK-701 (parallel_claims); the base has `commits` (701's merge and 702's among them)."""
    sub = Path(r["tmp"]) / name
    sub.mkdir()
    c = parallel_claims(sub, paths=paths)
    plumbing_repo(c.parent, commits)
    return pj(r, c)["false_sharing"], None


def M(tid):
    return "Merge %s reviewed by kit-r1" % tid


def lines_follow_the_file_when_other_merges_shift_it(r):
    root = ("root", {"f.txt": txt(ten())})
    a = ten(**{"2": "A2"})
    x = ["x%d" % i for i in range(1, 6)] + a
    third = (M("UAK-799"), {"f.txt": txt(x)})
    # B edits the line that was A's (now line 7, five lines pushed down): they met. Before the fix: "for nothing".
    b7 = list(x)
    b7[6] = "B7"
    f, out = false_pair(r, "down", [root, (M("UAK-701"), {"f.txt": txt(a)}), third, (M("UAK-702"), {"f.txt": txt(b7)})])
    expect(f["share"] == {"n": 0, "of": 1} and f["files"] == [] and f["not_known"] == 0, json.dumps(f))
    # B edits line 2, which is one of the five new lines and not A's: for nothing. Before the fix: a real meeting.
    b2 = list(x)
    b2[1] = "B2"
    f, out = false_pair(r, "up", [root, (M("UAK-701"), {"f.txt": txt(a)}), third, (M("UAK-702"), {"f.txt": txt(b2)})])
    expect(f["share"] == {"n": 1, "of": 1} and f["files"][0]["on"] == "f.txt", json.dumps(f))
    # Lines taken away above A's line pull it up: A edits 8, 3 lines go from the top, B edits 5 (A's line).
    a8 = ten(**{"8": "A8"})
    cut = a8[3:]
    b5 = list(cut)
    b5[4] = "B5"
    f, out = false_pair(r, "pulled", [root, (M("UAK-701"), {"f.txt": txt(a8)}), (M("UAK-798"), {"f.txt": txt(cut)}), (M("UAK-702"), {"f.txt": txt(b5)})])
    expect(f["share"] == {"n": 0, "of": 1}, json.dumps(f))
    # The file is deleted and put back between the two: the lines cannot be followed, so the pair is not known.
    f, out = false_pair(r, "deleted", [root, (M("UAK-701"), {"f.txt": txt(a)}), ("drop", {"f.txt": None}),
                                       ("back", {"f.txt": txt(a)}), (M("UAK-702"), {"f.txt": txt(b7)})])
    expect(f["share"] is None and f["not_known"] == 1, json.dumps(f))
    return "A's line is followed through a merge that shifts it: both directions, upward, and a deleted file is not known"


def adjacent_lines_meet_and_new_is_read_against_old(r):
    root = ("root", {"f.txt": txt(ten())})
    # Adjacent: A edits 5, B edits 6: they met. A line between: A edits 5, B edits 7: they did not.
    for name, n, want in (("adj", "6", 0), ("gap", "7", 1)):
        f, out = false_pair(r, name, [root, (M("UAK-701"), {"f.txt": txt(ten(**{"5": "A5"}))}),
                                      (M("UAK-702"), {"f.txt": txt(ten(**{"5": "A5", n: "B"}))})])
        expect(f["share"] == {"n": want, "of": 1}, name + " " + json.dumps(f))
    # New against old: B puts four lines where line 3 was; A's line 5 is not one B changed. The new lines of B (3..6) would meet
    # A's line 5, its old line (3) does not: for nothing.
    a5 = ten(**{"5": "A5"})
    b = a5[:2] + ["b1", "b2", "b3", "b4"] + a5[3:]
    f, out = false_pair(r, "newold", [root, (M("UAK-701"), {"f.txt": txt(a5)}), (M("UAK-702"), {"f.txt": txt(b)})])
    expect(f["share"] == {"n": 1, "of": 1}, json.dumps(f))
    return "adjacent lines meet, one line apart does not, the later change is read by its old lines"


def a_part_is_never_larger_than_its_whole(r):
    c = Path(r["tmp"]) / "claims é dir"
    hist = lambda cl, done, it: [(T0 + int(cl * 3600), "CLAIMED", "a-1", "claim"), (T0 + int(done * 3600), "REVIEW", "a-1", "done; PR x"),
                                 (T0 + int(it * 3600), "INTEGRATED", "a-2", "merge; smoke PASS")]
    # 701 holds f.txt 1..5 h, 702 holds it 2..7 h, 703 was ready from 0 and claimed at 8 h: it waited 6 h (1..7), not 4 + 5.
    task(c, "UAK-701", hist=hist(1, 2, 5), extra="Paths: f.txt\n")
    task(c, "UAK-702", hist=hist(2, 3, 7), extra="Paths: f.txt\n")
    task(c, "UAK-703", hist=hist(8, 9, 10), extra="Paths: f.txt\n")
    plan_line(c, ["UAK-701", "UAK-702", "UAK-703"], T0)
    plumbing_repo(c.parent, [("root", {"f.txt": txt(ten())}), (M("UAK-701"), {"f.txt": txt(ten(**{"2": "A"}))}),
                             (M("UAK-702"), {"f.txt": txt(ten(**{"2": "A", "5": "B"}))}), (M("UAK-703"), {"f.txt": txt(ten(**{"2": "A", "5": "B", "8": "C"}))})])
    p = pj(r, c)
    path, files = p["waits"]["path"]["hours"], p["false_sharing"]["files"]
    expect(path == 7.0, json.dumps(p["waits"]["path"]))   # 702 waited 1 h for 701, 703 waited 6 h for both
    expect(files and files[0]["on"] == "f.txt" and files[0]["hours"] == 7.0 and files[0]["pairs"] == 3, json.dumps(files))
    expect(all(x["hours"] <= path for x in files), "no file's hours exceed the path line")
    return "two holders at once: the file's hours are the clock hours (7.0), not the pair hours (10.0)"


def a_file_name_git_quotes_is_read(r):
    # git writes é.txt as "\303\251.txt" in a diff header unless told not to. Two merges edit it on the same line: a real meeting.
    a, b = ten(**{"3": "A3"}), ten(**{"3": "A3", "4": "B4"})
    for name, written, path in (("accent", "é.txt", "é.txt"), ("hash", "n\\#1.txt", "n#1.txt")):
        f, out = false_pair(r, name, [("root", {"a.txt": txt(ten()), path: txt(ten())}),
                                      (M("UAK-701"), {"a.txt": txt(ten(**{"5": "x"})), path: txt(a)}),
                                      (M("UAK-702"), {path: txt(b)})], paths=(written, written))
        expect(f["share"] == {"n": 0, "of": 1} and f["not_known"] == 0, "%s: %s" % (name, json.dumps(f)))
    # A header that cannot be read is not known, never the previous file's: a file whose name has a quote in it.
    if os.name != "nt":   # Windows refuses a quote in a path: there the case cannot exist
        q = 'q"x.txt'
        f, out = false_pair(r, "quote", [("root", {q: txt(ten())}), (M("UAK-701"), {q: txt(a)}), (M("UAK-702"), {q: txt(b)})], paths=(q, q))
        expect(f["share"] is None and f["not_known"] == 1 or f["share"] == {"n": 0, "of": 1}, "never a number from another file: " + json.dumps(f))
    return "é.txt and n#1.txt are found by their names; a name git cannot give plainly is not known or right, never another file's"


def a_shallow_clone_is_not_known(r):
    src = Path(r["tmp"]) / "src"
    plumbing_repo(src, [("root", {"f.txt": txt(ten())}), (M("UAK-701"), {"f.txt": txt(ten(**{"2": "A"}))}), (M("UAK-702"), {"f.txt": txt(ten(**{"2": "A", "8": "B"}))})])
    clone = Path(r["tmp"]) / "shallow clone é"
    gx(r["tmp"], "clone", "-q", "--depth", "2", src.as_uri(), str(clone))
    expect(gx(clone, "rev-parse", "--is-shallow-repository") == "true", "the clone is shallow")
    c = parallel_claims(clone)
    f = pj(r, c)["false_sharing"]
    # 701's merge is the boundary: git shows its whole file as new lines. Not a number.
    expect(f["share"] is None and f["not_known"] == 1, json.dumps(f))
    return "the boundary merge of a shallow clone is not known"


OVERLAP_CASES = [
    ("a.py", "a.py"), ("src", "src/a.py"), ("a.py", "a.py#f"), ("a.py#f", "a.py#g"), ("a.py#C", "a.py#C.m"), ("a.md#row:K", "a.md#row:K2"),
    ("a.md#row:K", "a.md#row:K"), ("a.md#new:X", "a.md#X"), ("a.md#new:X", "a.md#new:X"), ("a.md#new:X", "a.md#new:Y"),
    ("a.py#block:1", "a.py#f"), ("a.py#block:1", "a.py#block:2"), ("a.py#block:1", "a.py#new:x"), ("src/**", "src/a.py"),
    ("src/**", "lib/a.py"), (".", "x/y"), ("**/*.py", "docs/a.md"), ("A.PY", "a.py"), ("Src/A.py", "src"), ("notes\\#1.txt", "notes#1.txt"),
    ("a\\#b.txt", "a.txt"), ("a\\#b.txt", "a#b.txt"), ("a#b.txt", "a.txt"), ("`a.py` (new)", "a.py"), ("a.py (new)", "a.py"),
    ("a.py#f,#g", "a.py#g"), ("a.py#f,#g", "a.py#h"), ("{a,b}/x", "a/x"), ("{a,b}/x", "c/x"), ("./a/./b", "a/b"), ("a//b", "a/b"),
    ("a/b/.", "a/b"), ("a/b/", "a/b/c"), ("ÁB.md", "áb.md"), ("Ä.md", "ä.md"), ("Ö.md", "ö.md"), ("src/[slug]/p.tsx", "src/x"),
    ("a.md#row:K,#row:K2", "a.md#row:K2"), ("a.py#new:row:K", "a.py#row:K"), ("a.py#f", "a.py#f.g"), ("a.py#F", "a.py#f"),
    ("a b.md", "a b.md"), ("a.py#$x", "a.py#$x"), ("../x", "x"), ("/abs", "abs"), ("a/./././b", "a/b"),
    ("`a.py`, `b.py` (new)", "b.py"), ("{a,b}.py#f", "b.py#f"), ("Dir\\sub\\f.txt", "dir/sub"), ("a.py#kind:x", "a.py"),
    ("a.md#row:K 1", "a.md#row:K"), ("x/[a]/y", "x/[a]"), ("{a,b", "a"),
]

OVERLAP_HARNESS = r"""# $1 the engine's .uak/bin, $2 a scratch dir, $3 the cases (two Paths values a line, tab between). Prints, per case, whether
# `overlaps` says yes and what normalize_paths made of each value.
UAK_BIN=$1; T=$2
. "$UAK_BIN/lib/core.sh" && . "$UAK_BIN/lib/backlog.sh" || exit 9
n=0
while IFS=$'\t' read -r a b; do
  n=$((n + 1))
  normalize_paths "$a" > "$T/a" 2>/dev/null; normalize_paths "$b" > "$T/b" 2>/dev/null
  if overlaps "$T/a" "$T/b"; then o=yes; else o=no; fi
  printf 'CASE %s %s|%s|%s\n' "$n" "$o" "$(tr '\n\t' '~>' < "$T/a")" "$(tr '\n\t' '~>' < "$T/b")"
done < "$3"
"""


def the_overlap_rule_is_the_engines(r):
    sys.path.insert(0, str(r["pkg"] / "bin" / "lib"))
    import metrics
    tmp = Path(r["tmp"])
    put(tmp / "cases.tsv", "".join("%s\t%s\n" % c for c in OVERLAP_CASES))
    put(tmp / "h.sh", OVERLAP_HARNESS)
    (tmp / "w").mkdir()
    env = dict(os.environ, LC_ALL="C")   # the engine folds accents with sed, by name: Ä is not in its list whatever the locale
    p = subprocess.run([r["bash"], str(tmp / "h.sh"), str(r["pkg"] / "bin"), str(tmp / "w"), str(tmp / "cases.tsv")], capture_output=True, text=True,
                       encoding="utf-8", env=env, timeout=240)
    expect(p.returncode == 0, p.stdout + p.stderr)
    rows = [l for l in p.stdout.splitlines() if l.startswith("CASE ")]
    expect(len(rows) == len(OVERLAP_CASES) >= 47, "%d rows: %s" % (len(rows), p.stdout[:300]))
    mine_of = lambda es: set(path + (">" + spec if spec else "") for path, spec in es)
    theirs = lambda text: set(x for x in text.split("~") if x)
    for (a, b), row in zip(OVERLAP_CASES, rows):
        head, na, nb = row.split("|", 2)
        ea, eb = metrics.reserve(a), metrics.reserve(b)
        mine = bool(metrics.overlap_pairs(ea, eb))
        expect(head.split()[2] == ("yes" if mine else "no") and mine_of(ea) == theirs(na) and mine_of(eb) == theirs(nb),
               "%r vs %r: engine %s (%r | %r), port %s (%r | %r)" % (a, b, head.split()[2], na, nb, mine, sorted(mine_of(ea)), sorted(mine_of(eb))))
    return "%d pairs of Paths: the same normalized reserve and the same answer in the shell and in metrics" % len(rows)


def a_zero_for_an_unknown_is_null(r):
    c = Path(r["tmp"]) / "claims é dir"
    task(c, "UAK-811", hist=[(T0, "CLAIMED", "a-1", "claim"), (T0 + 3600, "INTEGRATED", "a-2", "merge")], extra="Paths: a.py\n")
    task(c, "UAK-812", hist=[(T0 + 600, "CLAIMED", "a-1", "claim"), (T0 + 4000, "INTEGRATED", "a-2", "merge")], extra="Paths: b.py\n")
    w = pj(r, c)["waits"]
    expect(w["review"] is None and w["merge"] is None and w["person"] is None, "no review event: " + json.dumps(w))
    out = run(r, c)
    expect("waited for the review (hand-in to verdict): not known · for the merge (approval to INTEGRATED): not known · for a person: not known" in out, out)
    # No task at all in the period: the regions count is null, not 0 of 0.
    c2 = Path(r["tmp"]) / "empty" / "claims é dir"
    put(c2 / "DECISIONS.md", "# d\n")
    task(c2, "UAK-813", state="AVAILABLE", hist=[], extra="Paths: a.py\n")
    p = pj(r, c2)
    expect(p["tasks"] == 0 and p["regions"] is None and p["waits"]["review"] is None, json.dumps(p))
    expect("whose Paths hold a region and not only whole files: not known" in run(r, c2), run(r, c2))
    return "review, merge, person and regions are null when nothing they are computed from happened"


def a_released_task_waits_up_to_each_claim(r):
    c = Path(r["tmp"]) / "claims é dir"
    h = lambda x: T0 + int(x * 3600)
    task(c, "UAK-901", hist=[(h(0), "CLAIMED", "a-1", "claim"), (h(9), "REVIEW", "a-1", "done; PR x"), (h(10), "INTEGRATED", "a-2", "merge; smoke PASS")], extra="Paths: f.txt\n")
    # 902: ready at 0 h, claimed at 2 h (2 h held out), released at 3 h, claimed again at 6 h (3 h more), integrated at 8 h.
    task(c, "UAK-902", hist=[(h(2), "CLAIMED", "a-1", "claim"), (h(3), "AVAILABLE", "a-1", "release"), (h(6), "CLAIMED", "a-1", "claim"),
                             (h(7), "REVIEW", "a-1", "done; PR x"), (h(8), "INTEGRATED", "a-2", "merge; smoke PASS")], extra="Paths: f.txt\n")
    plan_line(c, ["UAK-901", "UAK-902"], T0 - 100)
    w = pj(r, c)["waits"]["path"]
    expect(w["hours"] == 5.0 and w["tasks"] == 1, json.dumps(w))
    out = run(r, c)
    expect("whether or not an agent was free" in out and "tasks never claimed are not in this block" in out, out)
    return "2 h up to the first claim and 3 h from the release to the second"


TESTS += [lines_follow_the_file_when_other_merges_shift_it, adjacent_lines_meet_and_new_is_read_against_old, a_part_is_never_larger_than_its_whole,
          a_file_name_git_quotes_is_read, a_shallow_clone_is_not_known, the_overlap_rule_is_the_engines, a_zero_for_an_unknown_is_null,
          a_released_task_waits_up_to_each_claim]


# ---- UAK-225, after the second review: a file renamed between the merges, hours per file, a task not integrated ---------------
def pair_only(r, name, p701, p702, commits=None, state702="INTEGRATED"):
    """UAK-701 holds its Paths 0..2 h and is integrated; UAK-702 (planned before) is claimed at 3 h: one pair, 702 waited for 701."""
    c = Path(r["tmp"]) / name / "claims é dir"
    h = lambda x: T0 + int(x * 3600)
    task(c, "UAK-701", hist=[(h(0), "CLAIMED", "a-1", "claim"), (h(1), "REVIEW", "a-1", "done; PR x"), (h(2), "INTEGRATED", "a-2", "merge; smoke PASS")],
         extra="Paths: %s\n" % p701)
    hist = [(h(3), "CLAIMED", "a-1", "claim"), (h(4), "REVIEW", "a-1", "done; PR x")]
    if state702 == "INTEGRATED":
        hist.append((h(5), "INTEGRATED", "a-2", "merge; smoke PASS"))
    task(c, "UAK-702", state=state702, hist=hist, extra="Paths: %s\n" % p702)
    plan_line(c, ["UAK-701", "UAK-702"], T0 - 100)
    if commits:
        plumbing_repo(c.parent, commits)
    return c


FS_LINE = "  waits over a file where the merged changes touched no line in common, by the merged lines: "
NOT_FOLLOWED = ("a merge not found, a file renamed, deleted or created between the two merges, a diff git cannot give plainly, "
                "or more pairs than are read")


def fs_line(out):
    got = [l for l in out.splitlines() if l.startswith(FS_LINE)]
    expect(len(got) == 1, out)
    return got[0][len(FS_LINE):]


def a_rename_between_the_merges_is_not_known(r):
    a, b = ten(**{"2": "A2"}), ten(**{"2": "B2"})
    root = ("root", {"f.txt": txt(ten())})
    # A third merge renames f.txt to g.txt; 702 edits g.txt on the line 701 wrote. Before the fix: "1 of 1" for nothing.
    c = pair_only(r, "between", "f.txt", "f.txt, g.txt", [root, (M("UAK-701"), {"f.txt": txt(a)}), (M("UAK-799"), {"f.txt": None, "g.txt": txt(a)}),
                                                         (M("UAK-702"), {"g.txt": txt(b)})])
    f = pj(r, c)["false_sharing"]
    expect(f["share"] is None and f["not_known"] == 1 and f["not_integrated"] == 0 and f["files"] == [], json.dumps(f))
    expect(fs_line(run(r, c)) == "not known (1 pair(s) not known: %s)" % NOT_FOLLOWED, run(r, c))
    # The same with a directory renamed between: d/f.txt becomes e/f.txt.
    c = pair_only(r, "dir", "d", "d, e", [("root", {"d/f.txt": txt(ten())}), (M("UAK-701"), {"d/f.txt": txt(a)}),
                                          (M("UAK-799"), {"d/f.txt": None, "e/f.txt": txt(a)}), (M("UAK-702"), {"e/f.txt": txt(b)})])
    f = pj(r, c)["false_sharing"]
    expect(f["share"] is None and f["not_known"] == 1, "directory: " + json.dumps(f))
    # The earlier merge is the one that renamed (f.txt gone, g.txt added in it): where its lines went is not followed.
    c = pair_only(r, "earlier", "f.txt", "f.txt, g.txt", [root, (M("UAK-701"), {"f.txt": None, "g.txt": txt(a)}), (M("UAK-702"), {"g.txt": txt(b)})])
    f = pj(r, c)["false_sharing"]
    expect(f["share"] is None and f["not_known"] == 1, "earlier renamed: " + json.dumps(f))
    # The later merge is the one that renamed: it removed every line of f.txt, 701's among them: a real meeting.
    c = pair_only(r, "later", "f.txt", "f.txt, g.txt", [root, (M("UAK-701"), {"f.txt": txt(a)}),
                                                        (M("UAK-702"), {"f.txt": None, "g.txt": txt(ten(**{"2": "A2", "9": "B9"}))})])
    f = pj(r, c)["false_sharing"]
    expect(f["share"] == {"n": 0, "of": 1} and f["not_known"] == 0, "later renamed: " + json.dumps(f))
    expect(fs_line(run(r, c)) == "0 of 1 waited pair(s)", run(r, c))
    return "renamed between (file or directory) and renamed by the earlier merge: not known; renamed by the later merge: a real meeting"


def a_path_reserved_and_never_touched_waits_for_nothing(r):
    root = ("root", {"f.txt": txt(ten()), "g.txt": txt(ten())})
    # 702 reserved f.txt too and changed only g.txt: f.txt is still there at its merge, untouched. A wait for nothing.
    c = pair_only(r, "later", "f.txt", "f.txt, g.txt", [root, (M("UAK-701"), {"f.txt": txt(ten(**{"2": "A2"}))}), (M("UAK-702"), {"g.txt": txt(ten(**{"2": "B2"}))})])
    f = pj(r, c)["false_sharing"]
    expect(f["share"] == {"n": 1, "of": 1} and f["not_known"] == 0 and f["files"][0]["on"] == "f.txt", json.dumps(f))
    expect(fs_line(run(r, c)) == "1 of 1 waited pair(s)", run(r, c))
    # 701 reserved f.txt and changed only g.txt: nothing it merged is under the path 702 waited for.
    c = pair_only(r, "earlier", "f.txt, g.txt", "f.txt", [root, (M("UAK-701"), {"g.txt": txt(ten(**{"2": "A2"}))}), (M("UAK-702"), {"f.txt": txt(ten(**{"2": "B2"}))})])
    f = pj(r, c)["false_sharing"]
    expect(f["share"] == {"n": 1, "of": 1} and f["not_known"] == 0, json.dumps(f))
    # 701 deleted f.txt and added nothing: its lines are gone, 702 changed g.txt only. For nothing.
    c = pair_only(r, "deleted", "f.txt", "f.txt, g.txt", [root, (M("UAK-701"), {"f.txt": None}), (M("UAK-702"), {"g.txt": txt(ten(**{"2": "B2"}))})])
    f = pj(r, c)["false_sharing"]
    expect(f["share"] == {"n": 1, "of": 1} and f["not_known"] == 0, "deleted: " + json.dumps(f))
    return "a reserve one task never changed is a wait for nothing, in both orders, and so is a file the earlier merge only deleted"


def the_hours_per_file_are_not_a_sum(r):
    c = Path(r["tmp"]) / "claims é dir"
    hist = lambda cl, done, it: [(T0 + int(cl * 3600), "CLAIMED", "a-1", "claim"), (T0 + int(done * 3600), "REVIEW", "a-1", "done; PR x"),
                                 (T0 + int(it * 3600), "INTEGRATED", "a-2", "merge; smoke PASS")]
    # 703 reserves f.txt and g.txt, ready at 0, claimed at 8 h; 701 holds f.txt 1..5 h, 702 holds g.txt 1..5.2 h: 4.2 h of waiting.
    task(c, "UAK-701", hist=hist(1, 4, 5), extra="Paths: f.txt\n")
    task(c, "UAK-702", hist=hist(1, 4, 5.2), extra="Paths: g.txt\n")
    task(c, "UAK-703", hist=hist(8, 9, 10), extra="Paths: f.txt, g.txt\n")
    plan_line(c, ["UAK-701", "UAK-702", "UAK-703"], T0)
    t20 = ["line %d" % i for i in range(1, 21)]
    f1, g1 = list(t20), list(t20)
    f1[1], g1[1] = "701", "702"
    f3, g3 = list(f1), list(g1)
    f3[10] = g3[10] = "703"
    plumbing_repo(c.parent, [("root", {"f.txt": txt(t20), "g.txt": txt(t20)}), (M("UAK-701"), {"f.txt": txt(f1)}), (M("UAK-702"), {"g.txt": txt(g1)}),
                             (M("UAK-703"), {"f.txt": txt(f3), "g.txt": txt(g3)})])
    p = pj(r, c)
    expect(p["waits"]["path"]["hours"] == 4.2 and p["waits"]["path"]["tasks"] == 1, json.dumps(p["waits"]["path"]))
    out = run(r, c)
    expect("    most hours of it, per file (a task can wait over several files in the same hours, so these do not add up): "
           "g.txt 4.2 h (1 pair(s)) · f.txt 4.0 h (1 pair(s))" in out.splitlines(), out)
    return "4.2 h on the path line; g.txt 4.2 h and f.txt 4.0 h said not to be a sum"


def a_pair_not_integrated_is_not_known_with_its_reason(r):
    c = pair_only(r, "open", "f.txt", "f.txt", [("root", {"f.txt": txt(ten())}), (M("UAK-701"), {"f.txt": txt(ten(**{"2": "A2"}))})], state702="REVIEW")
    f = pj(r, c)["false_sharing"]
    expect(f["share"] is None and f["not_known"] == 1 and f["not_integrated"] == 1, json.dumps(f))
    expect(fs_line(run(r, c)) == "not known (1 pair(s) not known: a task of the pair is not integrated yet)", run(r, c))
    # Both reasons: 702 waited for 701 and their merges are not on the base; 704, still in review, waited for both.
    c = parallel_claims(Path(r["tmp"]) / "mixed")
    task(c, "UAK-704", state="REVIEW", hist=[(T0 + 6 * 3600, "CLAIMED", "a-1", "claim"), (T0 + 7 * 3600, "REVIEW", "a-1", "done; PR x")], extra="Paths: f.txt\n")
    plan_line(c, ["UAK-704"], T0 - 100)
    f = pj(r, c)["false_sharing"]
    expect(f["share"] is None and f["not_known"] == 3 and f["not_integrated"] == 2, json.dumps(f))
    expect(fs_line(run(r, c)) == "not known (3 pair(s) not known: 2 with a task of the pair not integrated yet; the others: %s)" % NOT_FOLLOWED, run(r, c))
    return "a task not integrated is named as the reason, alone when it is the only one"


def real_merge_repo(repo, steps):
    """main with a 10-line f.txt, then per (subject, {path: text}, how): a branch off main that commits the files, merged into main
    with --no-ff (how "merge") or with -s ours, which keeps main's tree (how "ours")."""
    repo.mkdir(parents=True, exist_ok=True)
    g = lambda *a: gx(repo, "-c", "user.name=t", "-c", "user.email=t@t", *a)
    g("init", "-q")
    g("symbolic-ref", "HEAD", "refs/heads/main")
    put(repo / "f.txt", txt(ten()))
    g("add", "f.txt")
    g("commit", "-q", "-m", "root")
    for i, (subject, files, how) in enumerate(steps):
        g("checkout", "-q", "-b", "b%d" % i, "main")
        for path, text in files.items():
            put(repo / path, text)
        g("add", "--", *files)
        g("commit", "-q", "-m", "work %d" % i)
        g("checkout", "-q", "main")
        g("merge", "-q", "--no-ff", "-m", subject, *(("-s", "ours") if how == "ours" else ()), "b%d" % i)


def lines_are_followed_through_real_merge_commits(r):
    """The chain of a file is read along the base's first parents with -m: a merge that keeps main's file (-s ours) is not in it,
    a merge that brings a change from its second parent is, with the hunks against its first parent. So every entry of the chain
    changed the file, and nothing is guessed from a commit without it."""
    a = ten(**{"2": "A2"})
    x = ["x%d" % i for i in range(1, 6)] + a
    rewrite = ["junk"] * 30
    for name, n, want in (("met", 6, 0), ("apart", 1, 1)):
        b = list(x)
        b[n] = "B"
        c = parallel_claims(Path(r["tmp"]) / name)
        real_merge_repo(c.parent, [(M("UAK-701"), {"f.txt": txt(a)}, "merge"), (M("UAK-799"), {"f.txt": txt(x)}, "merge"),
                                   ("Merge branch kept", {"f.txt": txt(rewrite)}, "ours"), (M("UAK-702"), {"f.txt": txt(b)}, "merge")])
        f = pj(r, c)["false_sharing"]
        expect(f["share"] == {"n": want, "of": 1} and f["not_known"] == 0, "%s: %s" % (name, json.dumps(f)))
    return "701's line followed through a real merge that shifts it and past a merge that kept main's file: met on it, apart off it"


TESTS += [a_rename_between_the_merges_is_not_known, a_path_reserved_and_never_touched_waits_for_nothing, the_hours_per_file_are_not_a_sum,
          a_pair_not_integrated_is_not_known_with_its_reason, lines_are_followed_through_real_merge_commits]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    ap.add_argument("--case")
    a = ap.parse_args()
    failed = 0
    tests = [t for t in TESTS if not a.case or t.__name__ == a.case]
    with tempfile.TemporaryDirectory(prefix="uak metrics é ") as tmp:
        for t in tests:
            sub = tempfile.mkdtemp(dir=tmp)
            env = {"bash": resolve_binary("bash"), "pkg": a.package.resolve() / ".uak", "kit": a.package.resolve(), "tmp": sub}
            try:
                print("PASS %s (%s)" % (t.__name__, t(env)))
            except Exception as exc:  # noqa: BLE001
                failed += 1
                print("FAIL %s (%s)" % (t.__name__, str(exc)[:1500]))
    print("METRICS_RESULT %s passed=%d failed=%d" % ("PASS" if not failed else "FAIL", len(tests) - failed, failed))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
