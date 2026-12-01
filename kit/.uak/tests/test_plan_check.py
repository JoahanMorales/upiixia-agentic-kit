#!/usr/bin/env python3
"""UAK-125: `uak plan FILE --check` (and `--amend --check`) runs every validation of the publish and writes nothing:
no commit, no push, no message; it needs no UAK_HUMAN and reports EVERY problem of the file in one run.
Why (2026-11-20 and 21): the v6.5 plan failed at publish on a missing `Depends on` and the human ran the command twice;
an amend of UAK-083 was refused for a task in REVIEW; the only way to validate a plan was to publish it, and publishing
is reserved to the human. Real Git, local bare remotes."""
import argparse
import concurrent.futures
import itertools
import json
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from test_hack import Runner, expect, resolve_binary
from test_coordination import config, hack

COUNTER = itertools.count(1)


def section(tid, paths="src/new.txt", priority="P0", depends="None", verify="echo ok", title="check"):
    lines = ["## %s — %s" % (tid, title), ""]
    if priority is not None:
        lines.append("- **Priority:** %s" % priority)
    if paths is not None:
        lines.append("- **Paths:** %s" % paths)
    if depends is not None:
        lines.append("- **Depends on:** %s" % depends)
    lines += ["- **Acceptance:** salida comprobable", "- **Verify:** %s" % verify, "", ""]
    return "\n".join(lines)


def plan_file(f, *sections):
    path = f.worktrees[0] / ("plan-check-%d.md" % next(COUNTER))
    path.write_text("# Plan\n\n" + "".join(sections), encoding="utf-8")
    return path


def refs(r, f):
    return r.g(f.remote, "for-each-ref", "--format=%(refname) %(objectname)").stdout


def run_check(f, path, *flags, human=""):
    return hack(f, 0, "plan", path, *flags, "--check", UAK_HUMAN=human, allowed=None)


def check_passes_a_valid_plan(r):
    f = r.fixture("pc-valid", count=1)
    config(f, Plan_Channel="claims")
    out = run_check(f, plan_file(f, section("HACK-010"), section("HACK-011", "src/other.txt", depends="HACK-010")))
    text = out.stdout + out.stderr
    expect(out.returncode == 0 and "OK plan --check | 2 tasks would be published" in out.stdout, "a valid plan passes: rc %d %s" % (out.returncode, text[-500:]))
    expect("board can change" in text, "it says what it cannot promise: " + text[-500:])
    return "OK line"


def check_writes_nothing(r):
    f = r.fixture("pc-writes", count=1)
    config(f, Plan_Channel="claims")
    f.claim(0, "HACK-001")
    before = refs(r, f)
    path = plan_file(f, section("HACK-010"))
    out = run_check(f, path)
    expect(out.returncode == 0, "check passes: " + out.stdout + out.stderr)
    expect(refs(r, f) == before, "no commit or push reached the remote: %s vs %s" % (before, refs(r, f)))
    inbox = f.hack(0, "inbox", "--peek", allowed=None)
    expect("HACK-010" not in inbox.stdout + inbox.stderr, "no message to anyone: " + inbox.stdout)
    # the same file then publishes for real (and only a human can)
    nohuman = hack(f, 0, "plan", path, UAK_HUMAN="", allowed=None)
    expect(nohuman.returncode != 0 and "needs UAK_HUMAN" in nohuman.stdout + nohuman.stderr, "the publish still needs a human: " + nohuman.stderr)
    pub = hack(f, 0, "plan", path, UAK_HUMAN="joahan", allowed=None)
    expect(pub.returncode == 0 and "OK plan | tasks published" in pub.stdout, "the publish keeps its output: " + pub.stdout + pub.stderr)
    return "refs unchanged"


def check_needs_no_human(r):
    f = r.fixture("pc-human", count=1)
    config(f, Plan_Channel="claims")
    out = run_check(f, plan_file(f, section("HACK-010")), human="")
    expect(out.returncode == 0 and "OK plan --check" in out.stdout, "an agent without UAK_HUMAN may check: " + out.stdout + out.stderr)
    out = run_check(f, plan_file(f, section("HACK-010")), human="joahan")
    expect(out.returncode == 0, "a human may too: " + out.stdout + out.stderr)
    return "agent and human"


def check_reports_every_problem(r):
    f = r.fixture("pc-every", count=1)
    config(f, Plan_Channel="claims")
    path = plan_file(f,
                     section("HACK-001", title="dup"),
                     section("HACK-011", paths=None, priority=None),
                     section("HACK-012", verify="bash -c 'echo broken"),
                     section("HACK-013", depends="HACK-099"),
                     section("HACK-014"))
    out = run_check(f, path)
    text = out.stdout + out.stderr
    expect(out.returncode != 0 and "OK plan --check" not in out.stdout, "problems fail the check: rc %d %s" % (out.returncode, text[-800:]))
    for needle in ("HACK-001 already exists in the backlog or is duplicated", "HACK-011 needs Priority.", "HACK-011 needs Paths.",
                   "HACK-012's Verify does not parse", "HACK-013's Depends on names HACK-099"):
        expect(needle in text, "reported: %s in %s" % (needle, text[-1200:]))
    expect("HACK-014" not in text, "a valid task is not named: " + text[-800:])
    return "all problems in one run"


def amend_check_names_a_task_in_review(r):
    f = r.fixture("pc-review", count=2)
    config(f, Plan_Channel="claims")
    f.claim(0, "HACK-001")
    f.hack(0, "done", "HACK-001", "--pr", "https://example.invalid/pull/1", "--evidence", "fixture", now=1000010)
    before = refs(r, f)
    path = plan_file(f, section("HACK-001", "src/one.txt"), section("HACK-077", "src/x.txt"))
    out = run_check(f, path, "--amend")
    text = out.stdout + out.stderr
    expect(out.returncode != 0 and "HACK-001 is in REVIEW: its review covers the old criteria" in text, "REVIEW is named: " + text[-800:])
    expect("HACK-077 is not in the backlog" in text, "every problem, not the first: " + text[-800:])
    expect(refs(r, f) == before and "State: REVIEW" in f.show("tasks/HACK-001.md"), "still REVIEW, nothing written")
    return "REVIEW named"


def scoped(tid, paths="src/new.txt", acceptance="salida comprobable", tests=None, next_step=None, title="scope"):
    lines = ["## %s — %s" % (tid, title), "", "- **Priority:** P0", "- **Paths:** %s" % paths, "- **Depends on:** None",
             "- **Acceptance:** %s" % acceptance]
    if tests:
        lines.append("- **Tests:** %s" % tests)
    if next_step:
        lines.append("- **Next step:** %s" % next_step)
    return "\n".join(lines + ["- **Verify:** echo ok", "", ""])


def warns(out):
    return [l for l in (out.stdout + out.stderr).splitlines() if l.startswith("WARN")]


def a_command_named_without_its_file_is_reported(r):
    f = r.fixture("pc-cmd", count=1)
    config(f, Plan_Channel="claims")
    path = plan_file(f,
                     scoped("HACK-010", acceptance="`uak wait ID --for free` returns once the path is released"),
                     scoped("HACK-011", acceptance="salida comprobable", tests="prints_status_line (uak status --summary)"),
                     scoped("HACK-012", paths="src/x.txt, .uak/bin/lib/wait.sh", acceptance="uak wait returns"),
                     scoped("HACK-013", acceptance="uak red fails on an assertion"))
    out = run_check(f, path)
    lines = warns(out)
    expect(out.returncode == 0 and "OK plan --check | 4 tasks would be published" in out.stdout, "warnings do not fail: %s %s" % (out.returncode, out.stdout + out.stderr))
    w10 = [l for l in lines if "HACK-010" in l]
    expect(len(w10) == 1 and ".uak/bin/lib/wait.sh" in w10[0] and "uak wait" in w10[0], "task, file and words: %s" % lines)
    expect(any("HACK-011" in l and ".uak/bin/lib/status.sh" in l and "uak status" in l for l in lines), "the Tests line counts: %s" % lines)
    expect(any("HACK-013" in l and ".uak/bin/red" in l and "uak red" in l for l in lines), "a file of bin/ not lib/: %s" % lines)
    expect(not any("HACK-012" in l for l in lines), "the file in Paths holds it: %s" % lines)
    # the kit repository keeps its code under kit/.uak: the same command, the file compared as tracked there
    f2 = r.fixture("pc-cmd-kit", count=1)
    config(f2, Plan_Channel="claims")
    (f2.seed / "kit/.uak/bin/lib").mkdir(parents=True)
    (f2.seed / "kit/.uak/bin/lib/wait.sh").write_text("# kit layout\n", encoding="utf-8")
    r.g(f2.seed, "add", "kit")
    r.g(f2.seed, "commit", "-m", "kit layout")
    r.g(f2.seed, "push", "origin", "main")
    path2 = plan_file(f2,
                      scoped("HACK-020", paths="kit/.uak/bin/lib/wait.sh", acceptance="`uak wait` returns"),
                      scoped("HACK-021", paths=".uak/bin/lib/wait.sh", acceptance="`uak wait` returns"),
                      scoped("HACK-022", acceptance="`uak wait` returns"))
    lines2 = warns(run_check(f2, path2))
    expect(not any("HACK-020" in l or "HACK-021" in l for l in lines2), "either layout's path holds it: %s" % lines2)
    expect(any("HACK-022" in l and "wait.sh" in l for l in lines2), "and the others are reported: %s" % lines2)
    return "commands mapped"


def a_file_named_in_acceptance_is_reported(r):
    f = r.fixture("pc-file", count=1)
    config(f, Plan_Channel="claims", Generated=".uak/OWNERS.md = echo regenerate")
    path = plan_file(f,
                     scoped("HACK-010", acceptance="the parser in `.uak/bin/lib/backlog.sh` accepts a second form"),
                     scoped("HACK-011", paths=".uak/bin/lib/", acceptance="`.uak/bin/lib/backlog.sh` accepts it"),
                     scoped("HACK-012", paths=".uak/bin/lib/backlog.sh#task_field", acceptance="`.uak/bin/lib/backlog.sh` accepts it"),
                     scoped("HACK-013", acceptance="`src/not-in-the-repository.txt` is created and `a b` is a phrase"),
                     scoped("HACK-014", acceptance="the tests in `.uak/tests/test_hack.py` and `.uak/tests/timings/test_hack.txt` and `.uak/OWNERS.md` stay"),
                     scoped("HACK-015", acceptance="`.uak/bin/lib/backlog.sh` and `.uak/bin/lib/tx.sh` change"))
    out = run_check(f, path)
    lines = warns(out)
    w10 = [l for l in lines if "HACK-010" in l]
    expect(len(w10) == 1 and ".uak/bin/lib/backlog.sh" in w10[0] and "Acceptance" in w10[0], "one line with task, file, words: %s" % lines)
    for tid in ("HACK-011", "HACK-012", "HACK-013", "HACK-014"):
        expect(not any(tid in l for l in lines), "%s is not reported: %s" % (tid, lines))
    expect(len([l for l in lines if "HACK-015" in l]) == 2, "one line per file: %s" % lines)
    return "files named"


def next_step_and_read_are_not_reported(r):
    f = r.fixture("pc-read", count=1)
    config(f, Plan_Channel="claims")
    path = plan_file(f,
                     scoped("HACK-010", next_step="`.uak/bin/lib/backlog.sh` and `uak wait` first", acceptance="salida comprobable"),
                     scoped("HACK-011", acceptance="a field is parsed like `task_field` in `.uak/bin/lib/backlog.sh` (read it, do not edit it)"),
                     scoped("HACK-012", acceptance="read `.uak/bin/lib/backlog.sh` before it; the gate in `.uak/bin/lib/tx.sh` changes"))
    lines = warns(run_check(f, path))
    expect(not any("HACK-010" in l or "HACK-011" in l for l in lines), "Next step and read: %s" % lines)
    expect(not any("backlog.sh" in l for l in lines) and any("HACK-012" in l and "tx.sh" in l for l in lines),
           "only the file that is not read: %s" % lines)
    return "exempt"


def a_wide_task_is_reported(r):
    f = r.fixture("pc-wide", count=1)
    config(f, Plan_Channel="claims")
    five = "src/a.txt, src/b.txt, src/c.txt, src/d.txt, src/e.txt"
    extras = ", .uak/tests/test_a.py, .uak/tests/timings/test_a.txt, docs/a.md, docs/b.md"
    path = plan_file(f, scoped("HACK-010", paths=five + extras), scoped("HACK-011", paths="src/a.txt, src/b.txt, src/c.txt, src/d.txt" + extras),
                     scoped("HACK-012", paths="src/{a,b,c}.txt, src/d.txt, src/e.txt"))
    lines = warns(run_check(f, path))
    w10 = [l for l in lines if "HACK-010" in l]
    expect(len(w10) == 1 and "5 Paths" in w10[0] and "more than four" in w10[0], "the number, once: %s" % lines)
    expect(not any("HACK-011" in l for l in lines), "four and documents, tests, timings: %s" % lines)
    expect(any("HACK-012" in l and "5 Paths" in l for l in lines), "braces count each file: %s" % lines)
    return "wide"


def a_clean_plan_prints_nothing_new(r):
    f = r.fixture("pc-clean", count=1)
    config(f, Plan_Channel="claims")
    path = plan_file(f, section("HACK-010"), section("HACK-011", "src/other.txt", depends="HACK-010"),
                     scoped("HACK-012", paths=".uak/bin/lib/wait.sh, .uak/bin/lib/status.sh", acceptance="`uak wait` and `uak status` agree about `.uak/bin/lib/wait.sh`",
                            next_step="`.uak/bin/lib/plan.sh`"))
    out = run_check(f, path)
    expect(out.returncode == 0 and "WARN" not in out.stdout + out.stderr, "nothing new: " + out.stdout + out.stderr)
    expect(out.stdout.splitlines()[0] == "OK plan --check | 3 tasks would be published" and len(out.stdout.splitlines()) == 2,
           "exactly what it printed before: " + out.stdout)
    # twenty tasks, every one with mentions: the check takes well under a second
    many = [scoped("HACK-%03d" % (100 + i), acceptance="`uak wait` and `.uak/bin/lib/backlog.sh` and `.uak/bin/lib/tx.sh` change " * 3,
                   paths="src/f%d.txt, src/g%d.txt, src/h%d.txt, src/i%d.txt" % ((i,) * 4)) for i in range(20)]
    twenty = plan_file(f, *many)
    out = run_check(f, twenty)
    expect(len(warns(out)) == 60, "three warnings per task: %d" % len(warns(out)))
    # the check itself, alone: the function the plan calls, once over the twenty tasks (the other validations of the
    # publish cost what they cost with or without it)
    script = ("say() { printf '%s\\n' \"$*\"; }; UAK_BIN=$1/.uak/bin; TX=$1; BASE=main; TXROOT=$2; "
              ". \"$UAK_BIN/lib/config.sh\"; . \"$UAK_BIN/lib/hints.sh\"; plan_scope_hints \"$3\"")
    work = Path(tempfile.mkdtemp(prefix="uak-scope-", dir=str(f.base)))
    started = time.monotonic()
    done = r.run([r.bash, "-c", script, "scope", f.worktrees[0].as_posix(), work.as_posix(), Path(twenty).as_posix()], cwd=f.worktrees[0], env={}, allowed=None)
    spent = time.monotonic() - started
    expect(done.stdout.count("WARN") == 60, "the function alone says the same: " + done.stdout[-300:] + done.stderr[-300:])
    expect(spent < 1.5, "twenty tasks take %.2fs (limit 1.5 s on any runner; the rule is 0.3 s on a normal one)" % spent)
    return "clean, %.2fs for 20" % spent


def warnings_do_not_stop_the_publish(r):
    f = r.fixture("pc-publish", count=1)
    config(f, Plan_Channel="claims")
    path = plan_file(f, scoped("HACK-010", acceptance="`uak wait` returns and `.uak/bin/lib/backlog.sh` changes"),
                     scoped("HACK-011", paths="a.txt, b.txt, c.txt, d.txt, e.txt"))
    pub = hack(f, 0, "plan", path, UAK_HUMAN="joahan", allowed=None)
    text = pub.stdout + pub.stderr
    expect(pub.returncode == 0 and "OK plan | tasks published" in pub.stdout, "published: " + text)
    expect(len(warns(pub)) == 3 and all("HACK-01" in l for l in warns(pub)), "the warnings are shown: " + text)
    shown = f.hack(0, "status", "HACK-010", "--summary", allowed=None)
    expect(shown.returncode == 0 and "HACK-010" in shown.stdout, "the task exists: " + shown.stdout + shown.stderr)
    return "published with warnings"


# UAK-224: the plan says which tasks will wait, what to write instead, and how long it takes. The fixture's base holds
# the kit itself, so `.uak/bin/lib/plan.sh` (functions) and `.uak/docs/CLI.md` (table rows) are real files with regions.
PLAN_SH = ".uak/bin/lib/plan.sh"
CLI_MD = ".uak/docs/CLI.md"


def timed(tid, paths, hours=None, depends="None", acceptance="salida comprobable", next_step=None):
    lines = ["## %s \u2014 timed" % tid, "", "- **Priority:** P0", "- **Paths:** %s" % paths, "- **Depends on:** %s" % depends]
    if hours is not None:
        lines.append("- **Estimate:** %s" % hours)
    lines.append("- **Acceptance:** %s" % acceptance)
    if next_step:
        lines.append("- **Next step:** %s" % next_step)
    return "\n".join(lines + ["- **Verify:** echo ok", "", ""])


def waits(out):
    return [l for l in (out.stdout + out.stderr).splitlines() if l.startswith("WAIT ")]


def fixes(out):
    return [l.strip() for l in (out.stdout + out.stderr).splitlines() if l.strip().startswith("FIX ")]


def two_tasks_on_one_file_are_named(r):
    f = r.fixture("pc-pair", count=1)
    config(f, Plan_Channel="claims")
    out = run_check(f, plan_file(f, timed("HACK-010", PLAN_SH), timed("HACK-011", PLAN_SH)))
    lines = waits(out)
    expect(out.returncode == 0 and "OK plan --check | 2 tasks would be published" in out.stdout, "a notice, not a refusal: %s %s" % (out.returncode, out.stdout + out.stderr))
    expect(lines == ["WAIT %s: HACK-010, HACK-011 hold it whole; none depends on another, so they are built one after the other, in the order of the plan (1 pair)" % PLAN_SH],
           "one line: the file, both tasks and what they hold: %s" % lines)
    # many tasks on one file: the file once, then the tasks, never one line per pair
    many = plan_file(f, *[timed("HACK-%03d" % (100 + i), PLAN_SH) for i in range(12)])
    big = waits(run_check(f, many))
    expect(len(big) == 1 and big[0].startswith("WAIT %s: HACK-100, HACK-101, HACK-102, ... (12 tasks) hold it whole;" % PLAN_SH) and big[0].endswith("(66 pairs)"),
           "twelve tasks, 66 pairs, one line: %s" % big)
    # a plan of one task prints none of it
    one = run_check(f, plan_file(f, timed("HACK-010", PLAN_SH, "2 h")))
    expect(one.stdout.strip().splitlines()[0] == "OK plan --check | 1 tasks would be published" and len(one.stdout.splitlines()) == 2
           and not waits(one) and not fixes(one), "one task, nothing new: " + one.stdout)
    return "named once"


def the_rewritten_paths_are_offered(r):
    f = r.fixture("pc-fix", count=1)
    config(f, Plan_Channel="claims")
    path = plan_file(f,
                     timed("HACK-010", PLAN_SH, acceptance="`plan_check_run` prints it; `nothing_of_this_name` is not a region", next_step="`plan_mutate`"),
                     timed("HACK-011", PLAN_SH + ", " + CLI_MD, acceptance="the row `plan` of the table and `plan_reads_check`"),
                     timed("HACK-012", PLAN_SH, acceptance="text that names no region"),
                     timed("HACK-013", "src/new-thing.txt, src/other.txt"),
                     timed("HACK-014", "src/new-thing.txt"))
    out = run_check(f, path)
    text = out.stdout + out.stderr
    got = fixes(out)
    f10 = [l for l in got if "HACK-010" in l and PLAN_SH in l]
    expect(f10 and "`%s#plan_check_run,#plan_mutate`" % PLAN_SH in f10[0], "its own words, as written: %s" % got)
    expect("nothing_of_this_name" not in text, "never a region the base lacks: " + text)
    f11 = [l for l in got if "HACK-011" in l]
    expect(any("`%s#plan_reads_check`" % PLAN_SH in l for l in f11), "a function named in backticks: %s" % got)
    f12 = [l for l in got if "HACK-012" in l]
    expect(f12 and "no entry to paste" in f12[0] and "in its Paths write" not in f12[0], "none named: no entry to paste: %s" % got)
    f13 = [l for l in got if "HACK-013" in l or "HACK-014" in l]
    expect(f13 and all("cannot be held by region" in l and "new file" in l and "Depends on" in l for l in f13), "a file that cannot: both other ways: %s" % got)
    # what it prints can be pasted: the same plan with those entries has no pair left
    done = plan_file(f,
                     timed("HACK-010", PLAN_SH + "#plan_check_run,#plan_mutate"),
                     timed("HACK-011", PLAN_SH + "#plan_reads_check, " + CLI_MD + "#row:plan"),
                     timed("HACK-012", PLAN_SH + "#plan_amend_mutate"))
    again = run_check(f, done)
    expect(again.returncode == 0 and not waits(again), "the rewritten Paths are valid and free: %s" % (again.stdout + again.stderr))
    return "offered and pasteable"


def a_live_task_of_the_board_counts(r):
    f = r.fixture("pc-live", {"HACK-001": CLI_MD, "HACK-002": "src/two.txt"}, count=2)
    config(f, Plan_Channel="claims")
    f.claim(0, "HACK-001")
    path = plan_file(f, timed("HACK-010", CLI_MD, acceptance="the row `plan` changes"), timed("HACK-011", "src/other.txt"),
                     timed("HACK-012", CLI_MD, depends="HACK-001"))
    out = run_check(f, path)
    lines = waits(out)
    expect(out.returncode == 0 and len(lines) == 1, "one pair with the live task, ordered one not named: %s %s" % (lines, out.stdout + out.stderr))
    expect("HACK-001" in lines[0] and "HACK-010" in lines[0] and "agent-1" in lines[0] and "CLAIMED" in lines[0] and "whole" in lines[0],
           "the live task, its owner, its state and what it holds: %s" % lines)
    got = fixes(out)
    expect(len(got) == 3, "three lines, the live task has no region named so no entry, the new one has, and those left whole still wait: %s" % got)
    expect(got[2] == "FIX HACK-012, HACK-001 (live) keep `%s` whole (no entry above for them), so they still wait for HACK-010 even once the entries above are pasted: "
           "one of them must wait, or order them with `Depends on`." % CLI_MD, "the tasks left whole still wait for the one with an entry: %s" % got)
    expect(got[0].startswith("FIX HACK-010: in its Paths write `%s#row:plan` instead of `%s`" % (CLI_MD, CLI_MD)), "the new task's own entry: %s" % got)
    expect(got[1].startswith("FIX HACK-012, HACK-001 (live, agent-1): their text names no region of `%s`, so there is no entry to paste" % CLI_MD)
           and "a live task is narrowed by an amend (the human runs `uak plan FILE --amend`)" in got[1], "the live task is named, with the amend that narrows it, and no entry: %s" % got)
    # in REVIEW it still holds the file
    f.hack(0, "done", "HACK-001", "--pr", "https://example.invalid/pull/1", "--evidence", "fixture", now=1000010)
    review = waits(run_check(f, path))
    expect(len(review) == 1 and "REVIEW" in review[0], "REVIEW holds: %s" % review)
    return "live named"


def the_plan_says_its_longest_chain_and_its_width(r):
    f = r.fixture("pc-time", count=1)
    config(f, Plan_Channel="claims")
    path = plan_file(f, timed("HACK-010", "src/a.txt", "4 h"), timed("HACK-011", "src/b.txt", "3 h", depends="HACK-010"),
                     timed("HACK-012", "src/c.txt", "120 min"))
    out = run_check(f, path)
    expect("9 h of work, 7 h at best with any number of agents; the chain is HACK-010, HACK-011" in out.stdout,
           "the sentence: " + out.stdout + out.stderr)
    expect("PLAN: at most 2 tasks can be built at the same time (the widest point of the plan)." in out.stdout.splitlines(), "the width: " + out.stdout)
    one = hack(f, 0, "plan", path, "--check", UAK_HUMAN="", UAK_PLAN_AGENTS="1", allowed=None)
    expect(any(l.startswith("PLAN: with 1 agent: 9 h (an estimate:") for l in one.stdout.splitlines()), "one agent does it all one after another: " + one.stdout)
    two = hack(f, 0, "plan", path, "--check", UAK_HUMAN="", UAK_PLAN_AGENTS="2", allowed=None)
    expect(any(l.startswith("PLAN: with 2 agents: 7 h (an estimate:") for l in two.stdout.splitlines()), "two agents: " + two.stdout)
    day = run_check(f, plan_file(f, timed("HACK-010", "src/a.txt", "1 d"), timed("HACK-011", "src/b.txt", "30 min")))
    expect("8.5 h of work" in day.stdout, "a day is eight hours, as the graph reads it: " + day.stdout)
    # no number when a task has no Estimate or one that is not time
    bad = run_check(f, plan_file(f, timed("HACK-010", "src/a.txt", "4 h"), timed("HACK-011", "src/b.txt"), timed("HACK-012", "src/c.txt", "a week")))
    text = bad.stdout
    expect("HACK-011 has no Estimate" in text and "HACK-012" in text and "'a week'" in text, "which tasks and why: " + text)
    expect(" h of work" not in text and " 0 h" not in text, "no number, never zero: " + text)
    return "sentence, agents, units, unknown"


def a_chain_of_shared_paths_is_marked(r):
    f = r.fixture("pc-chain", count=1)
    config(f, Plan_Channel="claims")
    out = run_check(f, plan_file(f, timed("HACK-010", PLAN_SH, "2 h"), timed("HACK-011", PLAN_SH, "2 h"), timed("HACK-012", PLAN_SH, "2 h")))
    text = out.stdout
    expect("6 h of work, 6 h at best with any number of agents; the chain is HACK-010, HACK-011, HACK-012; 4 h of it is the wait for %s" % PLAN_SH in text,
           "the sentence with the wait: " + text)
    expect("PLAN: that chain is made only of shared paths (a wait, not a dependency: no `Depends on` joins them): holding regions instead of whole files would cut it; see the FIX lines above." in text.splitlines(),
           "marked as one regions could cut: " + text)
    mixed = run_check(f, plan_file(f, timed("HACK-010", "src/a.txt", "2 h"), timed("HACK-011", "src/b.txt", "2 h", depends="HACK-010")))
    expect("made only of shared paths" not in mixed.stdout and "of it is the wait" not in mixed.stdout, "a chain of dependencies is not marked: " + mixed.stdout)
    return "marked"


def ordered_tasks_are_not_named(r):
    f = r.fixture("pc-ordered", count=1)
    config(f, Plan_Channel="claims")
    path = plan_file(f, timed("HACK-010", PLAN_SH), timed("HACK-011", "src/mid.txt", depends="HACK-010"),
                     timed("HACK-012", PLAN_SH, depends="HACK-011"))
    out = run_check(f, path)
    expect(out.returncode == 0 and not waits(out) and not fixes(out), "ordered through another task: %s" % (out.stdout + out.stderr))
    both = plan_file(f, timed("HACK-010", PLAN_SH, depends="HACK-011"), timed("HACK-011", PLAN_SH))
    expect(not waits(run_check(f, both)), "ordered directly, in either order of the file")
    return "ordered"


def the_numbers_are_given_as_json(r):
    f = r.fixture("pc-json", {"HACK-001": CLI_MD, "HACK-002": "src/two.txt"}, count=2)
    config(f, Plan_Channel="claims")
    f.claim(0, "HACK-001")
    path = plan_file(f, timed("HACK-010", PLAN_SH, "2 h", acceptance="`plan_mutate`"), timed("HACK-011", PLAN_SH, "3 h", acceptance="`plan_reads_check`"),
                     timed("HACK-012", CLI_MD, "1 h", acceptance="the row `plan`"))
    out = hack(f, 0, "--json", "plan", path, "--check", UAK_HUMAN="", UAK_PLAN_AGENTS="2", allowed=None)
    wrapper = json.loads(out.stdout)
    lines = [l for l in wrapper["stdout"] if l.startswith("PLAN_JSON ")]
    expect(wrapper["ok"] and len(lines) == 1, "one JSON line in the result of uak --json: " + out.stdout[-600:])
    data = json.loads(lines[0][len("PLAN_JSON "):])
    expect(data["v"] == 1 and data["tasks"] == 3, "version and size: %s" % data)
    expect({p["file"] for p in data["pairs"]} == {PLAN_SH, CLI_MD}, "pairs by file: %s" % data["pairs"])
    pair = [p for p in data["pairs"] if p["file"] == PLAN_SH][0]
    expect(pair["tasks"] == ["HACK-010", "HACK-011"] and pair["live"] is False, "tasks of the pair: %s" % pair)
    live = [p for p in data["pairs"] if p["file"] == CLI_MD][0]
    expect(live["live"] is True and "HACK-001" in live["tasks"], "the live one: %s" % live)
    fix = [x for x in data["fixes"] if x["task"] == "HACK-010"][0]
    expect(fix["replace"] == PLAN_SH and fix["with"] == PLAN_SH + "#plan_mutate" and fix["how"] == "regions", "per-task fix: %s" % fix)
    expect(data["chain"]["tasks"] == ["HACK-011", "HACK-010"] or data["chain"]["tasks"] == ["HACK-010", "HACK-011"], "chain: %s" % data["chain"])
    expect(data["hours"]["work"] == 6 and data["hours"]["at_best"] == 5 and data["hours"]["agents"] == 2 and data["width"] == 2, "numbers: %s %s" % (data["hours"], data["width"]))
    return "json line"


TESTS = [check_passes_a_valid_plan, check_writes_nothing, check_needs_no_human, check_reports_every_problem,
         amend_check_names_a_task_in_review, a_command_named_without_its_file_is_reported, a_file_named_in_acceptance_is_reported,
         next_step_and_read_are_not_reported, a_wide_task_is_reported, a_clean_plan_prints_nothing_new, warnings_do_not_stop_the_publish]
REGIONS_PY = Path(__file__).resolve().parents[1] / "bin" / "lib" / "regions.py"
LISTING = "python3 .uak/bin/lib/regions.py list"


def add_base(r, f, files):
    """Files that the base branch holds (the fixture's base is the kit); the plan reads them from origin/main."""
    for name, text in files.items():
        (f.seed / name).parent.mkdir(parents=True, exist_ok=True)
        (f.seed / name).write_text(text, encoding="utf-8")
        r.g(f.seed, "add", name)
    r.g(f.seed, "commit", "-m", "base files for the plan")
    r.g(f.seed, "push", "origin", "main")


TWO_FUNCS = "def q():\n    return 1\n\n\ndef r():\n    return 2\n"


def count_regions(path):
    out = subprocess.run([sys.executable, str(REGIONS_PY), "list", str(path)], capture_output=True, text=True, check=True)
    return len([l for l in out.stdout.splitlines() if l])


def json_of(out):
    lines = [l for l in json.loads(out.stdout)["stdout"] if l.startswith("PLAN_JSON ")]
    expect(len(lines) == 1, "one PLAN_JSON line: " + out.stdout[-500:])
    return json.loads(lines[0][len("PLAN_JSON "):])


def a_hash_in_a_file_name_is_written_as_paths_reads_it(r):
    f = r.fixture("pc-hash", count=1)
    config(f, Plan_Channel="claims")
    add_base(r, f, {"we#ird.py": TWO_FUNCS})
    plan_text = "we\\#ird.py"  # what CLI.md requires in a plan: the # of a file name is \\#
    path = plan_file(f, timed("HACK-010", plan_text, acceptance="`q` is renamed"), timed("HACK-011", plan_text, acceptance="`r` is renamed"))
    out = run_check(f, path)
    expect(out.returncode == 0, "a notice, not a refusal: " + out.stdout + out.stderr)
    expect(waits(out) == ["WAIT we\\#ird.py: HACK-010, HACK-011 hold it whole; none depends on another, so they are built one after the other, in the order of the plan (1 pair)"],
           "the file as Paths writes it: %s" % waits(out))
    expect(fixes(out) == ["FIX HACK-010: in its Paths write `we\\#ird.py#q` instead of `we\\#ird.py` (named in backticks in its text: check these are what it edits).",
                         "FIX HACK-011: in its Paths write `we\\#ird.py#r` instead of `we\\#ird.py` (named in backticks in its text: check these are what it edits)."],
           "the entry to paste and the entry it replaces, both as the plan has them: %s" % fixes(out))
    # the JSON says the same: replace is in the plan, with is pasteable, file is the real name
    data = json_of(hack(f, 0, "--json", "plan", path, "--check", UAK_HUMAN="", allowed=None))
    one = [x for x in data["fixes"] if x["task"] == "HACK-010"][0]
    expect(one["file"] == "we#ird.py" and one["replace"] == "we\\#ird.py" and one["with"] == "we\\#ird.py#q", "json entries: %s" % one)
    # pasted: no wait left ...
    pasted = plan_file(f, timed("HACK-010", "we\\#ird.py#q"), timed("HACK-011", "we\\#ird.py#r"))
    again = run_check(f, pasted)
    expect(again.returncode == 0 and not waits(again), "the pasted entries are free: " + again.stdout + again.stderr)
    # ... and the real file is still held, not a phantom named `we#ird.py#q`: a third task that takes the whole file waits for both
    third = run_check(f, plan_file(f, timed("HACK-010", "we\\#ird.py#q"), timed("HACK-011", "we\\#ird.py#r"), timed("HACK-012", plan_text)))
    got = waits(third)
    expect(len(got) == 1 and got[0].startswith("WAIT we\\#ird.py: ") and "HACK-012 holds it whole" in got[0] and "HACK-010 holds it #q" in got[0] and "HACK-011 holds it #r" in got[0],
           "the real file is still held by the pasted entries: %s" % got)
    return "hash name end to end"


def a_space_in_a_file_name_needs_no_escape(r):
    f = r.fixture("pc-space", count=1)
    config(f, Plan_Channel="claims")
    add_base(r, f, {"two words.py": TWO_FUNCS})
    out = run_check(f, plan_file(f, timed("HACK-010", "two words.py", acceptance="`q`"), timed("HACK-011", "two words.py", acceptance="`r`")))
    expect(waits(out)[0].startswith("WAIT two words.py: ") and fixes(out)[0].startswith("FIX HACK-010: in its Paths write `two words.py#q` instead of `two words.py` "), "space as is: %s" % (out.stdout + out.stderr))
    again = run_check(f, plan_file(f, timed("HACK-010", "two words.py#q"), timed("HACK-011", "two words.py#r")))
    expect(not waits(again) and again.returncode == 0, "pasted: " + again.stdout + again.stderr)
    return "space"


def tasks_that_name_nothing_get_no_entry_to_paste(r):
    f = r.fixture("pc-none", count=1)
    config(f, Plan_Channel="claims")
    n = count_regions(Path(__file__).resolve().parents[1] / "bin" / "lib" / "plan.sh")
    path = plan_file(f, timed("HACK-010", PLAN_SH, acceptance="text that names no region"), timed("HACK-011", PLAN_SH, acceptance="more text"))
    out = run_check(f, path)
    got = fixes(out)
    expect(len(got) == 1, "one line for the file: %s" % got)
    head = "FIX HACK-010, HACK-011: their text names no region of `%s`, so there is no entry to paste. `%s` can be held by region (%d regions; `%s %s` lists them)" % (PLAN_SH, PLAN_SH, n, LISTING, PLAN_SH)
    expect(got[0].startswith(head), "what it says, the count and the command: %s" % got)
    expect("must name only the regions IT edits" in got[0] and "different" in got[0], "each its own: %s" % got)
    tail = got[0].split("NOT an answer for any task:", 1)
    expect(len(tail) == 2 and 1 <= len(re.findall(r"#[A-Za-z_.:]+", tail[1])) <= 5 and "`" not in tail[1], "up to five examples of the syntax, marked, never in backticks: %s" % got)
    expect("in its Paths write" not in out.stdout and "write `" not in out.stdout, "nothing to paste: " + out.stdout)
    data = json_of(hack(f, 0, "--json", "plan", path, "--check", UAK_HUMAN="", allowed=None))
    expect([x["with"] for x in data["fixes"]] == [None, None] and all(x["how"] == "none-named" and x["why"] for x in data["fixes"]),
           "json: with is null and says why: %s" % data["fixes"])
    # one names its region, the other names none: the first gets its entry, the other none, and never the same entry
    mixed = run_check(f, plan_file(f, timed("HACK-010", PLAN_SH, acceptance="`plan_mutate`"), timed("HACK-011", PLAN_SH, acceptance="no region")))
    got = fixes(mixed)
    expect(got[0].startswith("FIX HACK-010: in its Paths write `%s#plan_mutate` instead of `%s`" % (PLAN_SH, PLAN_SH)) and got[1].startswith("FIX HACK-011: its text names no region"),
           "one entry, one none: %s" % got)
    return "no entry, example marked"


def the_entries_offered_to_two_tasks_never_overlap(r):
    f = r.fixture("pc-overlap", count=1)
    config(f, Plan_Channel="claims")
    both = plan_file(f, timed("HACK-010", PLAN_SH, acceptance="`plan_mutate`"), timed("HACK-011", PLAN_SH, acceptance="`plan_mutate` too"))
    out = run_check(f, both)
    expect(fixes(out) == ["FIX HACK-010 and HACK-011: both name `#plan_mutate` of `%s`: one of them must wait, or order them with `Depends on`." % PLAN_SH],
           "a FIX that changes nothing is not offered: %s" % fixes(out))
    expect("in its Paths write" not in out.stdout, "no entry: " + out.stdout)
    data = json_of(hack(f, 0, "--json", "plan", both, "--check", UAK_HUMAN="", allowed=None))
    expect(all(x["with"] is None and x["how"] == "same-named" for x in data["fixes"]) and len(data["fixes"]) == 2, "json: %s" % data["fixes"])
    # a partial overlap: the second keeps what is free and is told about the rest
    mixed = plan_file(f, timed("HACK-010", PLAN_SH, acceptance="`plan_mutate`"), timed("HACK-011", PLAN_SH, acceptance="`plan_mutate` and `plan_check_run`"),
                      timed("HACK-012", PLAN_SH, acceptance="`plan_reads_check`"))
    out = run_check(f, mixed)
    data = json_of(hack(f, 0, "--json", "plan", mixed, "--check", UAK_HUMAN="", allowed=None))
    entries = {x["task"]: x["with"] for x in data["fixes"] if x["with"]}
    expect(entries == {"HACK-011": PLAN_SH + "#plan_check_run", "HACK-012": PLAN_SH + "#plan_reads_check"}, "what both name is offered to neither: %s" % entries)
    got = fixes(out)
    expect("FIX HACK-010 and HACK-011: both name `#plan_mutate` of `%s`: one of them must wait, or order them with `Depends on`." % PLAN_SH in got, "the shared one is said: %s" % got)
    expect(any(l.startswith("FIX HACK-011: in its Paths write `%s#plan_check_run` instead of" % PLAN_SH) and "`#plan_mutate` is also named by HACK-010: if both edit it, one of them must wait, or order them with `Depends on`" in l for l in got),
           "the second keeps what is free and is told about the rest: %s" % got)
    names = [set(w[len(PLAN_SH) + 1:].split(",#")) for w in entries.values()]
    expect(not (names[0] & names[1]), "no two entries overlap: %s" % entries)
    return "disjoint"


def the_reason_of_a_file_that_does_not_parse_is_whole(r):
    f = r.fixture("pc-parse", count=1)
    config(f, Plan_Channel="claims")
    add_base(r, f, {"bad.py": "def (:\n  x = \n"})
    out = run_check(f, plan_file(f, timed("HACK-010", "bad.py"), timed("HACK-011", "bad.py")))
    expect(fixes(out) == ["FIX HACK-010, HACK-011: `bad.py` cannot be held by region (it does not parse: bad.py does not parse as Python (line 1: invalid syntax); its regions cannot be found: claim the whole file): "
                         "give each task its own new file, or make one of them `Depends on` the other."], "the reason whole, not cut in a word: %s" % fixes(out))
    return "reason whole"


def a_directory_and_a_file_in_it_are_each_named(r):
    f = r.fixture("pc-dir", count=1)
    config(f, Plan_Channel="claims")
    d = ".uak/bin/lib/"
    out = run_check(f, plan_file(f, timed("HACK-010", d, acceptance="`plan_mutate`"), timed("HACK-011", PLAN_SH, acceptance="`plan_reads_check`")))
    got = waits(out)
    expect(len(got) == 1 and got[0] == "WAIT %s: HACK-010 holds `%s`; HACK-011 holds `%s`; none depends on another, so they are built one after the other, in the order of the plan (1 pair)" % (PLAN_SH, d, PLAN_SH),
           "each task's own entry: %s" % got)
    fx = fixes(out)
    expect(len(fx) == 1 and fx[0].startswith("FIX HACK-010 holds the directory `%s`, which covers `%s` of HACK-011:" % (d, PLAN_SH)) and "one by one" in fx[0] and "Depends on" in fx[0],
           "the directory's task is not told about a path it never wrote: %s" % fx)
    expect("write `%s#" % PLAN_SH not in fx[0] and "instead of `%s`" % PLAN_SH not in " ".join(fx), "no entry on the file for it: %s" % fx)
    data = json_of(hack(f, 0, "--json", "plan", plan_file(f, timed("HACK-010", d), timed("HACK-011", PLAN_SH)), "--check", UAK_HUMAN="", allowed=None))
    expect([(x["task"], x["with"], x["how"]) for x in data["fixes"] if x["task"] == "HACK-010"] == [("HACK-010", None, "directory")], "json: %s" % data["fixes"])
    return "directory"


def the_hours_of_four_plans_are_exact(r):
    f = r.fixture("pc-hours", count=1)
    config(f, Plan_Channel="claims")

    def lines(plan, agents=None):
        env = {"UAK_HUMAN": ""}
        if agents:
            env["UAK_PLAN_AGENTS"] = str(agents)
        out = hack(f, 0, "plan", plan, "--check", allowed=None, **env)
        return out.stdout.splitlines()

    def width(n):
        return "PLAN: at most %d task%s can be built at the same time (the widest point of the plan)." % (n, "" if n == 1 else "s")
    chain = plan_file(f, timed("HACK-010", "src/a.txt", "2 h"), timed("HACK-011", "src/b.txt", "2 h", depends="HACK-010"), timed("HACK-012", "src/c.txt", "2 h", depends="HACK-011"))
    got = lines(chain)
    expect("PLAN: 6 h of work, 6 h at best with any number of agents; the chain is HACK-010, HACK-011, HACK-012" in got and width(1) in got, "chain of 3: %s" % got)
    free = plan_file(f, timed("HACK-010", "src/a.txt", "1 h"), timed("HACK-011", "src/b.txt", "2 h"), timed("HACK-012", "src/c.txt", "3 h"))
    got = lines(free)
    expect("PLAN: 6 h of work, 3 h at best with any number of agents; the chain is HACK-012" in got and width(3) in got, "three independent: %s" % got)
    got = lines(free, 2)
    expect(any(l.startswith("PLAN: with 2 agents: 3 h (an estimate:") for l in got), "longest first, 2 agents: 3 h and not 4: %s" % got)
    got = lines(free, 1)
    expect(any(l.startswith("PLAN: with 1 agent: 6 h (an estimate:") for l in got), "one agent: %s" % got)
    shared = plan_file(f, timed("HACK-010", PLAN_SH, "2 h"), timed("HACK-011", PLAN_SH, "2 h"), timed("HACK-012", "src/c.txt", "3 h"))
    got = lines(shared)
    expect("PLAN: 7 h of work, 4 h at best with any number of agents; the chain is HACK-010, HACK-011; 2 h of it is the wait for %s" % PLAN_SH in got and width(2) in got
           and any("made only of shared paths" in l for l in got), "two sharing a file plus one: %s" % got)
    diamond = plan_file(f, timed("HACK-010", "src/a.txt", "1 h"), timed("HACK-011", "src/b.txt", "2 h", depends="HACK-010"),
                        timed("HACK-012", "src/c.txt", "3 h", depends="HACK-010"), timed("HACK-013", "src/d.txt", "1 h", depends="HACK-011, HACK-012"))
    got = lines(diamond)
    expect("PLAN: 7 h of work, 5 h at best with any number of agents; the chain is HACK-010, HACK-012, HACK-013" in got and width(2) in got, "diamond: %s" % got)
    got = lines(diamond, 2)
    expect(any(l.startswith("PLAN: with 2 agents: 5 h (an estimate:") for l in got), "diamond with 2 agents: %s" % got)
    # singular and plural of the agents line are right
    expect(not any("the 1 tasks" in l for l in lines(free, 1)), "grammar")
    return "four plans, exact"


def a_dependency_through_a_task_outside_the_plan_orders_them(r):
    f = r.fixture("pc-outside", {"HACK-001": CLI_MD, "HACK-002": "src/two.txt"}, count=2, dependencies={"HACK-002": "HACK-001"})
    config(f, Plan_Channel="claims")
    f.claim(0, "HACK-001")
    tail = timed("HACK-010", CLI_MD, "2 h", depends="HACK-002", acceptance="`row`")
    path = plan_file(f, tail)
    out = run_check(f, path)
    expect(out.returncode == 0 and not waits(out), "HACK-010 waits for HACK-002 which waits for HACK-001: not a pair with the live one: %s" % (out.stdout + out.stderr))
    free = run_check(f, plan_file(f, timed("HACK-010", CLI_MD, "2 h", acceptance="`row`")))
    expect(len(waits(free)) == 1 and "HACK-001 (live, agent-1, CLAIMED)" in waits(free)[0], "without the dependency it does wait: %s" % waits(free))
    # in the plan too: A (plan) <- X (board, outside the plan) is not a way round the ordering of the plan's own tasks
    both = plan_file(f, timed("HACK-010", "src/a.txt", "2 h"), timed("HACK-011", "src/b.txt", "3 h", depends="HACK-002"))
    got = hack(f, 0, "plan", both, "--check", UAK_HUMAN="", allowed=None).stdout.splitlines()
    expect("PLAN: 5 h of work, 3 h at best with any number of agents; the chain is HACK-011" in got, "a plan task depending on an open board task: %s" % got)
    return "through the board"


TESTS += [two_tasks_on_one_file_are_named, the_rewritten_paths_are_offered, a_live_task_of_the_board_counts,
          the_plan_says_its_longest_chain_and_its_width, a_chain_of_shared_paths_is_marked, ordered_tasks_are_not_named,
          the_numbers_are_given_as_json, a_hash_in_a_file_name_is_written_as_paths_reads_it, a_space_in_a_file_name_needs_no_escape,
          tasks_that_name_nothing_get_no_entry_to_paste, the_entries_offered_to_two_tasks_never_overlap,
          the_reason_of_a_file_that_does_not_parse_is_whole, a_directory_and_a_file_in_it_are_each_named, the_hours_of_four_plans_are_exact,
          a_dependency_through_a_task_outside_the_plan_orders_them]


# ---- an entry is offered only after the kit reads it back (the second reject of UAK-224: a FIX that, pasted, meant
# another file or was refused). File names stay ASCII (macOS and Windows store some letters of a name otherwise);
# the odd letters are in region names, which are the files' content.

def check_with_json(f, path):
    out = hack(f, 0, "plan", path, "--check", UAK_HUMAN="", UAK_PLAN_JSON="1", allowed=None)
    lines = [l for l in out.stdout.splitlines() if l.startswith("PLAN_JSON ")]
    expect(len(lines) == 1, "one PLAN_JSON line: rc %s %s" % (out.returncode, (out.stdout + out.stderr)[-1500:]))
    return out, json.loads(lines[0][len("PLAN_JSON "):])


def held_regions(wait_line):
    """{task: set of regions} for every task of a WAIT line that holds regions (`HACK-010 holds it #a,#b`)."""
    out = {}
    for t, regs in re.findall(r"(HACK-\d+) holds it (#[^;]*?)(?=; |$)", wait_line):
        out[t] = set(regs[1:].split(",#"))
    return out


def pasted_entries_hold_what_they_say(f, tasks, data, wholes):
    """Paste every entry the check offered (`with` in place of `replace`) and add HACK-099, which holds each file of
    `wholes` whole; then, through the kit's own --check: (a) the plan is accepted; (b) every pasted task still holds
    the real file (it waits for HACK-099 on that file, never a phantom file); (c) the kit reads each region back as the
    one offered (its WAIT line); (d) no two pasted entries wait for each other. `tasks` is [(ID, Paths)]."""
    offered = {}
    for x in data["fixes"]:
        if x.get("with"):
            expect(x["file"] in wholes, "an entry for a file of the test: %s" % x)
            offered.setdefault(x["task"], []).append(x)
    secs = []
    for tid, paths in tasks:
        p = paths
        for x in offered.get(tid, []):
            expect(x["replace"] and x["replace"] in p, "the entry it replaces is in its Paths: %s / %s" % (x, p))
            p = p.replace(x["replace"], x["with"], 1)
        secs.append(timed(tid, p))
    secs.append(timed("HACK-099", ", ".join(wholes)))
    out, again = check_with_json(f, plan_file(f, *secs))
    text = out.stdout + out.stderr
    expect(out.returncode == 0 and "ERROR" not in text and "CONFLICT" not in text, "(a) the pasted plan is accepted: " + text[-3000:])
    lines = {l.split(": ", 1)[0][len("WAIT "):]: l for l in waits(out)}
    pairs = {(tuple(sorted(p["tasks"])), p["file"]) for p in again["pairs"]}
    for t, xs in offered.items():
        for x in xs:
            expect((tuple(sorted((t, "HACK-099"))), x["file"]) in pairs, "(b) %s still holds the real file %s: %s" % (t, x["file"], sorted(pairs)))
            line = [l for name, l in lines.items() if name.replace("\\#", "#") == x["file"]]
            expect(line, "(b) a WAIT line for %s: %s" % (x["file"], list(lines)))
            got = held_regions(line[0]).get(t)
            expect(got == {r[1:] for r in x["regions"]}, "(c) the kit reads %s's regions back as offered: %s, offered %s (%s)" % (t, got, x["regions"], line[0]))
    both = [t for t in offered]
    for a in both:
        for b in both:
            if a < b:
                common = {x["file"] for x in offered[a]} & {x["file"] for x in offered[b]}
                for fl in common:
                    expect(((a, b), fl) not in pairs, "(d) %s and %s were offered entries of %s that the kit says overlap: %s" % (a, b, fl, text[-2000:]))
    return out


U_PY = ("def ñandú():\n    return 1\n\n\ndef ok():\n    return 2\n\n\nclass Árbol:\n    def m(self):\n        return 3\n\n\n"
        "def Ok():\n    return 4\n\n\ndef nandu():\n    return 5\n")
V_PY = "def Ñandú():\n    return 1\n\n\ndef ok():\n    return 2\n\n\ndef other():\n    return 3\n"
T_MD = "# t\n\n| Key | What |\n|---|---|\n| Ünï | u |\n| Éxito | e |\n| Ñandú | n |\n| ñandú | n2 |\n| ok | o |\n"
R1_SH = "foo:bar() {\n  echo 1\n}\n\nbaz() {\n  echo 2\n}\n"


def names_the_kit_reads_otherwise_are_not_offered(r):
    f = r.fixture("pc-readback", count=1)
    config(f, Plan_Channel="claims")
    add_base(r, f, {"u.py": U_PY, "v.py": V_PY, "t.md": T_MD, "r1.sh": R1_SH})
    named_ = [("HACK-010", "u.py", "ñandú"), ("HACK-011", "u.py", "ok"), ("HACK-012", "u.py", "Árbol.m"), ("HACK-013", "u.py", "Ok"),
              ("HACK-014", "u.py", "nandu"), ("HACK-020", "t.md", "Ünï"), ("HACK-021", "t.md", "Éxito"), ("HACK-022", "t.md", "Ñandú"),
              ("HACK-023", "t.md", "ñandú"), ("HACK-024", "t.md", "ok"), ("HACK-030", "v.py", "Ñandú` and `ok"), ("HACK-031", "v.py", "other"),
              ("HACK-040", "r1.sh", "foo:bar"), ("HACK-041", "r1.sh", "baz")]
    path = plan_file(f, *[timed(t, p, acceptance="`%s` changes" % n) for t, p, n in named_])
    out, data = check_with_json(f, path)
    text = out.stdout + out.stderr
    got = fixes(out)
    by = {t: [l for l in got if l.startswith("FIX %s:" % t)] for t, _, _ in named_}
    # 1. a name that is not ASCII is read as ANOTHER FILE: never offered, and the line says what the kit reads
    for t, phantom in (("HACK-010", "u.py#ñandú"), ("HACK-012", "u.py#árbol.m")):
        expect(by[t] and "cannot be written in Paths" in by[t][0] and "no entry to paste" in by[t][0] and "the file `%s`" % phantom in by[t][0],
               "%s: the kit's reading, no entry: %s" % (t, got))
    written = re.findall(r"write `([^`]*)`", "\n".join(got))
    expect(not any(bad in e for e in written for bad in ("u.py#ñandú", "Ñandú", "rbol", "foo:bar", "Ünï", "Éxito")), "no entry that the kit reads otherwise is offered: %s" % written)
    for t, entry in (("HACK-011", "u.py#ok"), ("HACK-013", "u.py#Ok"), ("HACK-014", "u.py#nandu"), ("HACK-023", "t.md#row:ñandú"),
                     ("HACK-024", "t.md#row:ok"), ("HACK-030", "v.py#ok"), ("HACK-031", "v.py#other"), ("HACK-041", "r1.sh#baz")):
        expect(by[t] and by[t][0].startswith("FIX %s: in its Paths write `%s` instead of" % (t, entry)), "%s gets %s: %s" % (t, entry, got))
    # 2. a row key with an accented capital: the publish would refuse it (its words, whole), or read another row
    for t, words in (("HACK-020", "has no row ünï in the base"), ("HACK-021", "has no row éxito in the base"), ("HACK-022", "lines")):
        expect(by[t] and "cannot be written in Paths" in by[t][0] and "no entry to paste" in by[t][0] and words in by[t][0], "%s: %s" % (t, got))
    expect(by["HACK-030"] and "`#Ñandú` cannot be written in Paths" in by["HACK-030"][0] and "v.py#ñandú#ok" not in text,
           "a part that cannot be written is left out of the entry and said: %s" % got)
    # 3. a shell function named foo:bar: the kit's refusal, whole
    expect(by["HACK-040"] and "cannot be written in Paths" in by["HACK-040"][0] and "the region kind foo: is unknown to this uak" in by["HACK-040"][0], "foo:bar: %s" % got)
    # a task left with the whole file still waits for those that got an entry, and a line says so
    still = [l for l in got if "keep `u.py` whole" in l or "keeps `u.py` whole" in l]
    expect(still and "HACK-010" in still[-1] and "HACK-012" in still[-1] and all(t in still[-1] for t in ("HACK-011", "HACK-013", "HACK-014")) and "still wait" in still[-1],
           "the tasks left whole are told they still wait: %s" % got)
    # the JSON says the same
    js = {x["task"]: x for x in data["fixes"]}
    for t in ("HACK-010", "HACK-012", "HACK-020", "HACK-021", "HACK-022", "HACK-040"):
        expect(js[t]["with"] is None and js[t]["how"] == "not-writable" and js[t]["why"], "json %s: %s" % (t, js[t]))
    expect(js["HACK-030"]["with"] == "v.py#ok" and [x["region"] for x in js["HACK-030"]["refused"]] == ["#Ñandú"], "json partial: %s" % js["HACK-030"])
    expect(js["HACK-010"]["waits_for"] == ["HACK-011", "HACK-013", "HACK-014"], "json: who it still waits for: %s" % js["HACK-010"])
    # end to end: pasted, the plan still holds the real files, regions as offered, and none of them waits for another
    tasks = [(t, p) for t, p, _ in named_]
    pasted_entries_hold_what_they_say(f, tasks, data, ["u.py", "t.md", "v.py", "r1.sh"])
    return "no phantom file, the kit's reasons"


PROP_SEED = 20261201
ACCENTED = "áéíóúñüÁÉÍÓÚÑÜ"


def prop_files(seed):
    """A shell file with 22 functions, a file with no parser with 8 marked blocks and a Markdown table of 16 rows, names
    drawn from `seed` over ASCII, accented letters, capitals, digits and _ . : - $ (a block takes $; a function and a
    row take the rest), with a few families on purpose: a name and name.x1, a name with an accented capital and the
    same name folded, ok and Ok. The blocks have a file of their own: a block overlaps every function of its file."""
    import random
    import string
    rnd = random.Random(seed)
    tail = string.ascii_letters + string.digits + "_.:-" + ACCENTED

    def draw(k, first, rest, n):
        out = []
        while len(out) < k:
            w = rnd.choice(first) + "".join(rnd.choice(rest) for _ in range(rnd.randint(0, n)))
            if w not in out:
                out.append(w)
        return out
    funcs = draw(16, string.ascii_letters + "_", tail, 5)
    funcs += [funcs[0] + ".x1", funcs[1] + "-b", "ok", "Ok", "aÑo", "año"]
    blocks = draw(8, string.ascii_letters + string.digits + "_.$-", string.ascii_letters + string.digits + "_.$-", 5)
    rows = draw(12, string.ascii_letters + ACCENTED, tail, 4) + ["Ñu", "ñu", "ok", "Ok"]
    sh = "".join("%s() {\n  echo %d\n}\n\n" % (n, i) for i, n in enumerate(funcs))
    cfg = "".join("# uak-region:begin %s\nV%d=1\n# uak-region:end %s\n\n" % (n, i, n) for i, n in enumerate(blocks))
    md = "# p\n\n| Key | What |\n|---|---|\n" + "".join("| %s | %d |\n" % (n, i) for i, n in enumerate(rows))
    return {"prop.sh": sh, "prop.cfg": cfg, "prop.md": md}, rnd


def every_offered_entry_reads_back_as_built(r):
    f = r.fixture("pc-property", count=1)
    config(f, Plan_Channel="claims")
    files, rnd = prop_files(PROP_SEED)
    add_base(r, f, files)
    tmp = f.worktrees[0] / "prop-list"
    tmp.mkdir(exist_ok=True)
    listed = {}
    for name, text in files.items():
        (tmp / name).write_text(text, encoding="utf-8")
        listed[name] = [l.split("\t")[0] for l in subprocess.run([sys.executable, str(REGIONS_PY), "list", str(tmp / name)], capture_output=True,
                                                                  check=True).stdout.decode("utf-8").splitlines() if l]
    expect(sum(len(v) for v in listed.values()) >= 42, "the base has the names drawn: %s" % listed)
    # each task names its own share of a file's names (1 to 3, shuffled by the seed): what makes two of them wait is
    # then only how the kit reads them (a name read as another, a family of names), never one name named twice
    tasks, secs = [], []
    for fl, names in listed.items():
        names = list(names)
        rnd.shuffle(names)
        while names:
            k = min(len(names), rnd.randint(1, 3))
            pick, names = names[:k], names[k:]
            words = [n.split(":", 1)[1] if n.startswith(("block:", "row:")) else n for n in pick]
            tid = "HACK-%03d" % (200 + len(tasks))
            tasks.append((tid, fl))
            secs.append(timed(tid, fl, acceptance=" and ".join("`%s`" % w for w in words)))
    out, data = check_with_json(f, plan_file(f, *secs))
    got = fixes(out)
    text_entries = sorted(re.findall(r"in its Paths write `([^`]*)`", "\n".join(got)))
    json_entries = sorted(x["with"] for x in data["fixes"] if x.get("with"))
    expect(text_entries == json_entries, "the text and the JSON offer the same entries: %s / %s" % (text_entries, json_entries))
    refused = [x for x in data["fixes"] if x.get("how") == "not-writable"] + [y for x in data["fixes"] for y in x.get("refused", [])]
    expect(all((x.get("why") or "").strip() for x in refused), "every refusal says why: %s" % refused)
    expect(len(json_entries) >= 6 and len(refused) >= 3, "seed %d draws both kinds: %d offered, %d refused: %s" % (PROP_SEED, len(json_entries), len(refused), got))
    pasted_entries_hold_what_they_say(f, tasks, data, list(files))
    return "seed %d: %d names in 3 files, %d tasks, %d entries offered and read back, %d refused" % (
        PROP_SEED, sum(len(v) for v in listed.values()), len(tasks), len(json_entries), len(refused))


def the_small_follow_ups(r):
    f = r.fixture("pc-follow", count=1)
    config(f, Plan_Channel="claims")
    odd = "it's $(x).py"
    add_base(r, f, {odd: TWO_FUNCS, "full.py": TWO_FUNCS, "w.py": TWO_FUNCS, "fam.py": "class A:\n    def b(self):\n        return 1\n"})
    # the listing command is quoted for the shell: pasted, it lists the file instead of splitting or running $( )
    out = run_check(f, plan_file(f, timed("HACK-010", odd), timed("HACK-011", odd)))
    cmd = "%s 'it'\"'\"'s $(x).py'" % LISTING
    line = [l for l in fixes(out) if "no entry to paste" in l]
    expect(line and "`%s` lists them" % cmd in line[0], "quoted for the shell: %s" % fixes(out))
    listed = r.run([r.bash, "-c", cmd], cwd=f.seed, allowed=None)
    expect(listed.returncode == 0 and listed.stdout.startswith("q\t"), "pasted into a shell, it lists the file: %s %s" % (listed.stdout, listed.stderr))
    # every region taken: no examples sentence with an empty list
    out = run_check(f, plan_file(f, timed("HACK-020", "full.py#q"), timed("HACK-021", "full.py#r"), timed("HACK-022", "full.py")))
    line = [l for l in fixes(out) if l.startswith("FIX HACK-022:")]
    expect(line and "Syntax examples" not in line[0] and not line[0].endswith(": .") and line[0].endswith("."), "no empty examples: %s" % fixes(out))
    # two tasks that name the same region keep the file whole and still wait for the one that got an entry: said
    path = plan_file(f, timed("HACK-030", "w.py", acceptance="`q`"), timed("HACK-031", "w.py", acceptance="`q` too"), timed("HACK-032", "w.py", acceptance="`r`"))
    out, data = check_with_json(f, path)
    still = [l for l in fixes(out) if "keep `w.py` whole" in l]
    expect(still and still[0].startswith("FIX HACK-030, HACK-031 keep `w.py` whole") and "still wait for HACK-032" in still[0], "said: %s" % fixes(out))
    expect([x.get("waits_for") for x in data["fixes"] if x["task"] == "HACK-030"] == [["HACK-032"]], "json: %s" % data["fixes"])
    # two names that differ and overlap for uak (a class and its method) are said as such, never "both name"
    path = plan_file(f, timed("HACK-035", "fam.py", acceptance="`A`"), timed("HACK-036", "fam.py", acceptance="`A.b`"))
    out, data = check_with_json(f, path)
    expect(fixes(out) == ["FIX HACK-035 and HACK-036: `#A` (HACK-035) and `#A.b` (HACK-036) of `fam.py` overlap by uak's rule (a region holds its methods, "
                          "a block holds every region of its file): one of them must wait, or order them with `Depends on`."], "overlapping names: %s" % fixes(out))
    expect(sorted((x["task"], x["how"], x["with"]) for x in data["fixes"]) == [("HACK-035", "overlapping", None), ("HACK-036", "overlapping", None)], "json: %s" % data["fixes"])
    # past the third task each gets its own entry, never "each as above"
    funcs = ["plan_check_run", "plan_mutate", "plan_reads_check", "plan_amend_mutate", "plan_regions_check", "plan_waits_notice"]
    out = run_check(f, plan_file(f, *[timed("HACK-%03d" % (40 + i), PLAN_SH, acceptance="`%s`" % n) for i, n in enumerate(funcs)]))
    got = fixes(out)
    for i, n in enumerate(funcs):
        expect(any(l.startswith("FIX HACK-%03d: in its Paths write `%s#%s` instead of" % (40 + i, PLAN_SH, n)) for l in got), "own entry for HACK-%03d: %s" % (40 + i, got))
    expect(not any("each as above" in l for l in got), "no collapse: %s" % got)
    return "quoted, no empty examples, still waits said, no collapse"


TESTS += [names_the_kit_reads_otherwise_are_not_offered, every_offered_entry_reads_back_as_built, the_small_follow_ups]


def patch_overlaps(path, *swaps):
    """Rewrite the rule of `overlaps` (backlog.sh, the function the read-back asks) in this copy of the kit: each
    (old, new) must be found exactly once in that function, or the case fails here instead of testing nothing."""
    text = path.read_text(encoding="utf-8")
    start = text.find("\noverlaps() {\n")
    end = text.find("\n}\n", start)
    expect(start >= 0 and end > start, "overlaps() is in %s" % path)
    body = text[start:end]
    for old, new in swaps:
        expect(body.count(old) == 1, "the text to patch is in overlaps() once, found %d times: %r" % (body.count(old), old))
        body = body.replace(old, new)
    path.write_text(text[:start] + body + text[end:], encoding="utf-8", newline="\n")


# The kit's rule made to differ from the plan's own pre-filter (ov() in plan.sh) on purpose: aa and bb overlap, and cc
# does not overlap its whole file. The read-back is what must follow it.
RULE_AA_BB = ('      return nx==ny || index(nx,ny ".")==1 || index(ny,nx ".")==1\n',
              '      if((nx ny)=="aabb" || (nx ny)=="bbaa") return 1\n      return nx==ny || index(nx,ny ".")==1 || index(ny,nx ".")==1\n')
RULE_CC = ('      if(sx=="" || sy=="") return 1\n', '      if(sx=="" || sy=="") return (sx sy)!="cc"\n')
# The rule's last line indented otherwise: plan.sh can no longer read the rule out of backlog.sh and asks `overlaps`
# itself, once per pair (the same answers, slower).
RULE_UNREADABLE = ("\n    }' \"$1\" \"$2\"", "\n     }' \"$1\" \"$2\"")
W_PY = "".join("def %s():\n    return %d\n\n\n" % (n, i) for i, n in enumerate(("aa", "bb", "cc", "dd")))


def the_kits_own_rule_decides_what_is_offered(r):
    f = r.fixture("pc-rule", count=1)
    config(f, Plan_Channel="claims")
    add_base(r, f, {"w.py": W_PY, "e#.py": TWO_FUNCS, "d#1/x.py": TWO_FUNCS, "Ärbol.py": TWO_FUNCS})
    backlog = f.worktrees[0] / ".uak" / "bin" / "lib" / "backlog.sh"
    patch_overlaps(backlog, RULE_AA_BB, RULE_CC)
    tasks = [("HACK-010", "w.py", "aa"), ("HACK-011", "w.py", "bb"), ("HACK-012", "w.py", "cc"), ("HACK-013", "w.py", "dd"),
             ("HACK-020", "e#.py", "q"), ("HACK-021", "e#.py", "r"), ("HACK-030", "d#1/x.py", "q"), ("HACK-031", "d#1/x.py", "r"),
             ("HACK-040", "ärbol.py", "q"), ("HACK-041", "ärbol.py", "r")]
    path = plan_file(f, *[timed(t, p, acceptance="`%s` changes" % n) for t, p, n in tasks])
    out, data = check_with_json(f, path)
    got = fixes(out)
    by = {t: [l for l in got if l.startswith("FIX %s:" % t)] for t, _, _ in tasks}
    js = {x["task"]: x for x in data["fixes"]}
    # (A) ov() finds aa and bb apart; the kit's rule says they overlap: bb is not offered, in the kit's words
    expect(by["HACK-010"] and by["HACK-010"][0].startswith("FIX HACK-010: in its Paths write `w.py#aa` instead of `w.py`"), "aa offered: %s" % got)
    expect(by["HACK-011"] and "no entry to paste" in by["HACK-011"][0] and "write `w.py#bb`" not in "\n".join(got)
           and "uak's overlap rule (overlaps) finds `w.py#bb` overlaps `w.py#aa`, which HACK-010 is offered above" in by["HACK-011"][0],
           "(A) bb follows the kit's rule, not ov(): %s" % got)
    expect(js["HACK-011"]["with"] is None and [x["kind"] for x in js["HACK-011"]["refused"]] == ["overlap"], "json (A): %s" % js["HACK-011"])
    # (B) the kit's rule says cc does not overlap its whole file: pasted, it would no longer hold the file
    expect(by["HACK-012"] and "no entry to paste" in by["HACK-012"][0] and "write `w.py#cc`" not in "\n".join(got)
           and "uak's overlap rule (overlaps) does not find `w.py#cc` overlapping the whole file `w.py`" in by["HACK-012"][0],
           "(B) cc follows the kit's rule, not ov(): %s" % got)
    expect(js["HACK-012"]["with"] is None and js["HACK-012"]["how"] == "not-writable", "json (B): %s" % js["HACK-012"])
    expect(by["HACK-013"] and by["HACK-013"][0].startswith("FIX HACK-013: in its Paths write `w.py#dd` instead of `w.py`"), "dd, which no rule touches, is offered: %s" % got)
    # a # in a file or directory name, written as the plan has it: the entry it replaces is given, never "(a pattern)"
    for t, entry_, raw in (("HACK-020", "e\\#.py#q", "e#.py"), ("HACK-021", "e\\#.py#r", "e#.py"), ("HACK-030", "d\\#1/x.py#q", "d#1/x.py"),
                           ("HACK-031", "d\\#1/x.py#r", "d#1/x.py")):
        expect(by[t] and by[t][0].startswith("FIX %s: in its Paths write `%s` instead of `%s` (" % (t, entry_, raw)), "%s replaces %s: %s" % (t, raw, got))
        expect(js[t]["replace"] == raw and js[t]["with"] == entry_, "json %s: %s" % (t, js[t]))
    # the entry reads back as a region of ANOTHER file: uak folds the case of A to Z and of some accented capitals
    # (normalize_paths), not of Ä, so `Ärbol.py` (the base's name) is not `ärbol.py`, the file the task holds
    for t, n in (("HACK-040", "q"), ("HACK-041", "r")):
        expect(by[t] and "no entry to paste" in by[t][0] and "uak reads `Ärbol.py#%s` as a region of the file `Ärbol.py`, which is not `ärbol.py`, the file the task holds" % n in by[t][0],
               "%s: another file, said: %s" % (t, got))
    expect("write `Ärbol.py#" not in "\n".join(got), "no entry for another file: %s" % got)
    # the rule unreadable from backlog.sh: the same answers through `overlaps` itself, and no awk noise
    first = got
    patch_overlaps(backlog, RULE_UNREADABLE)
    out = run_check(f, path)
    expect(fixes(out) == first, "the same answers when the rule is asked pair by pair: %s / %s" % (fixes(out), first))
    expect("syntax error" not in out.stderr and "awk:" not in out.stderr, "no awk noise: %s" % out.stderr[-1500:])
    return "the kit's rule decides (A, B, another file, pair by pair); # names replaced as written"


# ov() (plan.sh) groups the tasks of a file and keeps two tasks from being offered one region before anything is read
# back; it is a copy of the rule of `overlaps` (backlog.sh), so both are asked the same pairs, in both orders.
OV_TABLE = [
    (("a.py", ""), ("a.py", ""), 1, "whole/whole"), (("src", ""), ("src/a.py", ""), 1, "dir/file"), (("src", ""), ("src/a.py", "q"), 1, "dir/region"),
    (("src2", ""), ("src/a.py", ""), 0, "a prefix that is no directory"), ((".", ""), ("a.py", "q"), 1, "the repo"), (("a.b", ""), ("axb/c", ""), 0, "a dot is a dot"),
    (("a.py", ""), ("a.py", "q"), 1, "whole/region"), (("a.py", "q"), ("a.py", "r"), 0, "region/other region"), (("a.py", "q"), ("b.py", "q"), 0, "two files"),
    (("a.py", "Class"), ("a.py", "Class.method"), 1, "Class/Class.method"), (("a.py", "Class.m"), ("a.py", "Class.n"), 0, "two methods"),
    (("a.py", "Cla"), ("a.py", "Class.m"), 0, "a prefix that is no parent"), (("t.md", "row:K"), ("t.md", "row:K2"), 0, "row:K/row:K2"),
    (("t.md", "row:K"), ("t.md", "row:K"), 1, "one row"), (("t.md", "row:K"), ("t.md", "new:row:K"), 1, "row/new row"), (("t.md", "row:K"), ("t.md", "K"), 0, "row/function"),
    (("a.py", "new:X"), ("a.py", "X"), 1, "new:X/X"), (("a.py", "new:X"), ("a.py", "new:Y"), 0, "two new"), (("a.py", "new:X"), ("a.py", "new:X"), 1, "one new"),
    (("a.py", "block:N"), ("a.py", "q"), 1, "block/function"), (("a.py", "block:N"), ("a.py", "new:X"), 1, "block/new"), (("a.py", "block:N"), ("t.md", "q"), 0, "block/other file"),
    (("t.md", "block:N"), ("t.md", "row:K"), 1, "block/row"), (("a.py", "block:N"), ("a.py", "block:M"), 0, "two blocks"), (("a.py", "block:N"), ("a.py", "block:N"), 1, "one block"),
    (("a.py", "Ok"), ("a.py", "ok"), 0, "folded case"), (("t.md", "row:Ñu"), ("t.md", "row:ñu"), 0, "folded row"), (("a.py", "Árbol"), ("a.py", "Árbol.m"), 1, "non-ASCII parent"),
    (("we#ird.py", "q"), ("we#ird.py", ""), 1, "# in a file name"), (("we#ird.py", "q"), ("we", "ird.py"), 0, "# in a name, not a region"),
    (("d#1", ""), ("d#1/x.py", "q"), 1, "# in a directory"),
]


def ov_agrees_with_the_kits_rule(r):
    text = (r.package / PLAN_SH).read_text(encoding="utf-8")
    m = re.search(r"^def ov\(x, y\):\n.*?(?=^\S)", text, re.S | re.M)
    expect(m, "ov() is in plan.sh")
    space = {"re": re}
    exec(m.group(0), space)  # noqa: S102 - the plan's own function, read from the kit under test
    ov = space["ov"]
    d = r.scratch / "ov-table"
    d.mkdir(exist_ok=True)
    pairs = [(x, y, want, why) for x, y, want, why in OV_TABLE] + [(y, x, want, why + " (swapped)") for x, y, want, why in OV_TABLE]
    for i, (x, y, _, _) in enumerate(pairs):
        for name, (p, s) in (("x", x), ("y", y)):
            (d / ("%s%d" % (name, i))).write_text(p + ("\t" + s if s else "") + "\n", encoding="utf-8", newline="\n")
    script = ('. "$1/.uak/bin/lib/backlog.sh"; i=0; while [ -f "$2/x$i" ]; do '
              'if overlaps "$2/x$i" "$2/y$i"; then echo "$i 1"; else echo "$i 0"; fi; i=$((i + 1)); done')
    out = r.run([r.bash, "-c", script, "bash", r.package.as_posix(), d.as_posix()], env={"LC_ALL": "C"})
    kit = dict(l.split() for l in out.stdout.splitlines())
    expect(len(kit) == len(pairs), "overlaps answered every pair: %s" % out.stdout)
    wrong = ["%s: %s %s ov %s, overlaps %s, expected %s" % (why, x, y, ov(x, y), kit[str(i)], want) for i, (x, y, want, why) in enumerate(pairs)
             if bool(ov(x, y)) != (kit[str(i)] == "1") or bool(ov(x, y)) != bool(want)]
    expect(not wrong, "ov() and the kit's rule disagree: %s" % wrong)
    return "%d pairs, ov() and overlaps agree" % len(pairs)


TESTS += [the_kits_own_rule_decides_what_is_offered, ov_agrees_with_the_kits_rule]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="uak-plan-check-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))

        def one(test):
            started = time.monotonic()
            try:
                note = test(runner)
                return test.__name__, True, "%s, %.2fs" % (note, time.monotonic() - started)
            except Exception as exc:  # noqa: BLE001
                return test.__name__, False, str(exc)[:2500]
        selected = [t for t in TESTS if not args.case or t.__name__ in args.case]
        with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as pool:
            results = list(pool.map(one, selected))
    for name, ok, info in results:
        print(("PASS " if ok else "FAIL ") + name + " (" + info + ")")
    passed = sum(1 for _, ok, _ in results if ok)
    print("PLAN_CHECK_RESULT %s passed=%d failed=%d" % ("PASS" if passed == len(results) else "FAIL", passed, len(results) - passed))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
