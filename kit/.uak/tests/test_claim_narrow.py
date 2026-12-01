#!/usr/bin/env python3
"""UAK-226: a task that is handed in holds only what it wrote.

  next_offers_what_a_hand_in_freed            `uak next` offers a task whose Paths the hand-in freed, not "opens when
                                              that one merges"
  wait_for_free_returns_at_the_hand_in        `uak wait --for free` returns at the hand-in; the holder gets no second
                                              message
  a_handed_in_task_frees_what_it_did_not_touch the files it never changed are free at once; its Paths are not
                                              rewritten; the claim and the task record say what it held, holds and when;
                                              `uak status --task` shows it; a branch that is not pushed or a file that
                                              does not parse keeps the whole reserve and says why; a hand-in and a claim
                                              at the same instant never leave two holders of one file
  a_region_it_did_not_change_is_free          inside a file with regions only the regions it changed are held; a changed
                                              line in no region keeps the whole file
  a_reject_takes_back_what_is_free            after a reject the task holds the rest of its Paths again while nobody
                                              holds it; a second hand-in recomputes from the new tip
  a_part_lost_after_a_reject_is_named         a part another task took since the hand-in is named with its holder, and
                                              the next `done` refuses a change there, naming the holder
  the_refusal_says_what_would_not_wait        the CONFLICT keeps its first line and its code, then names what the
                                              holder's pushed branch changed ("nothing yet"), whether it is handed in, and
                                              the Paths that would not wait; a probe of `uak next` says none of it and
                                              fetches nothing
  two_narrowed_tasks_on_one_line_are_refused_at_the_merge two tasks let in by the narrowing that both changed one line:
                                              the second merge is refused by the gate, the first one landed

Real Git, real `uak` (claims review mode) on local bare remotes. Standard library only.
Run: python3 kit/.uak/tests/test_claim_narrow.py [--case NAME]."""
import argparse
import concurrent.futures
import os
import stat
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_hack import Failure, Runner, expect, resolve_binary  # noqa: E402
from test_review_merge import approve, judge  # noqa: E402
from test_region_claims import CORE, PR, PROJECT, board, both, claim, field, redo, rmtree, uak, write  # noqa: E402

_results = {}
ALPHA = CORE.replace('return "alpha"', 'return "ready-alpha"')
WAIT = {"UAK_WAIT_EVERY": "1"}
NO_DEDUPE = {"UAK_DEDUPE": "off"}


def commit(r, f, index, files, message, push=True):
    wt = f.worktrees[index]
    for rel, text in files.items():
        write(wt, rel, text)
    r.g(wt, "add", "-A")
    r.g(wt, "commit", "-q", "-m", message)
    if push:
        r.g(wt, "push", "-q", "origin", f.branches[index])
    return r.g(wt, "rev-parse", "HEAD").stdout.strip()


def done(r, f, index, task, now):
    return uak(r, f, index, "done", task, "--pr", PR, "--evidence", "Fixture acceptance", now=now)


def scene(name):
    res = _results.get(name)
    if res is None:
        raise Failure("the %s scene was not built" % name)
    if isinstance(res, Exception):
        raise Failure("the %s scene failed: %s" % (name, str(res)[:3000]))
    return res


def conflict_lines(out):
    """The CONFLICT of a refused command and the lines that follow it."""
    lines = both(out).splitlines()
    for i, line in enumerate(lines):
        if line.startswith("CONFLICT: "):
            return lines[i:]
    return []


def git_shim(r):
    """git first in PATH, logging its arguments before running the real one: which fetches a command makes."""
    d = r.scratch / "git-shim"
    log = r.scratch / "git-shim.log"
    if not d.exists():
        d.mkdir()
        p = d / "git"
        p.write_text('#!/bin/sh\nprintf "%%s\\n" "$*" >> "%s"\nexec "%s" "$@"\n' % (log.as_posix(), Path(r.git).as_posix()),
                     encoding="utf-8", newline="\n")
        p.chmod(p.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    sep = ";" if os.name == "nt" else ":"
    return {"PATH": d.as_posix() + sep + r.env.get("PATH", "")}, log


# ---------------------------------------------------------------- scenes

FREE_PATHS = {"HACK-001": "app/core.py, src/one.txt, src/two.txt", "HACK-002": "src/two.txt", "HACK-003": "src/one.txt",
              "HACK-004": "app/core.py#beta", "HACK-005": "app/core.py#alpha"}


def scene_free(r):
    """HACK-001 holds three files and changes two (src/one.txt, app/core.py's alpha); next and wait before and after its
    hand-in; then the claims it freed and the ones it did not."""
    f = board(r, "free", FREE_PATHS, 4, files={"src/one.txt": "one\n", "src/two.txt": "two\n"})
    res = {"f": f}
    res["c1"] = claim(r, f, 0, "HACK-001", now=1000000)
    res["paths_before"] = field(f.show("claims/HACK-001.md"), "Paths")
    res["tip"] = commit(r, f, 0, {"src/one.txt": "ONE\n", "app/core.py": ALPHA}, "Implement HACK-001")
    res["next_before"] = uak(r, f, 1, "next", now=1000010, env=NO_DEDUPE)
    res["wait_before"] = uak(r, f, 1, "wait", "HACK-001", "--for", "free", "src/two.txt", "--timeout", "2", now=1000011, env=WAIT)
    res["done"] = done(r, f, 0, "HACK-001", 1000020)
    res["wait_after"] = uak(r, f, 1, "wait", "HACK-001", "--for", "free", "src/two.txt", "--timeout", "20", now=1000021, env=WAIT)
    res["log"] = f.show("inbox/log.md")
    res["next_after"] = uak(r, f, 1, "next", now=1000022, env=NO_DEDUPE)
    res["claim_rec"] = f.show("claims/HACK-001.md")
    res["task_rec"] = f.show("tasks/HACK-001.md")
    res["status"] = uak(r, f, 2, "status", "--task", "HACK-001", now=1000023, env=NO_DEDUPE)
    res["c2"] = claim(r, f, 1, "HACK-002", now=1000030)
    res["c3"] = claim(r, f, 2, "HACK-003", now=1000031)
    res["c4"] = claim(r, f, 3, "HACK-004", now=1000032)
    res["c5"] = claim(r, f, 2, "HACK-005", now=1000033)
    return res


def scene_unread(r):
    """Two hand-ins whose branch cannot be read: one not pushed, one with a file that does not parse."""
    paths = {"HACK-001": "app/core.py, src/one.txt", "HACK-002": "src/one.txt", "HACK-003": "app/broken.py, src/two.txt",
             "HACK-004": "src/two.txt"}
    f = board(r, "unread", paths, 4, files={"src/one.txt": "one\n", "src/two.txt": "two\n"})
    res = {"f": f}
    claim(r, f, 0, "HACK-001", now=1000000)
    commit(r, f, 0, {"app/core.py": ALPHA}, "Implement HACK-001", push=False)
    res["done1"] = done(r, f, 0, "HACK-001", 1000010)
    res["rec1"] = f.show("claims/HACK-001.md")
    res["c2"] = claim(r, f, 1, "HACK-002", now=1000011)
    claim(r, f, 2, "HACK-003", now=1000020)
    commit(r, f, 2, {"app/broken.py": "def x(:\n    pass\n# more\n"}, "Implement HACK-003")
    res["done3"] = done(r, f, 2, "HACK-003", 1000030)
    res["rec3"] = f.show("claims/HACK-003.md")
    res["c4"] = claim(r, f, 3, "HACK-004", now=1000031)
    return res


def scene_race(r):
    """A hand-in and a claim of what it frees at the same instant, three times on fresh boards."""
    out = []
    for n in range(3):
        f = board(r, "race-%d" % n, {"HACK-001": "src/one.txt, src/two.txt", "HACK-002": "src/two.txt"}, 2,
                  files={"src/one.txt": "one\n", "src/two.txt": "two\n"})
        claim(r, f, 0, "HACK-001", now=1000000)
        commit(r, f, 0, {"src/one.txt": "ONE\n"}, "Implement HACK-001")
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            a = pool.submit(done, r, f, 0, "HACK-001", 1000010)
            b = pool.submit(claim, r, f, 1, "HACK-002", 1000010)
            d, c = a.result(), b.result()
        again = None
        if c.returncode != 0:
            again = claim(r, f, 1, "HACK-002", now=1000020)
        out.append({"done": d, "claim": c, "again": again, "a": f.show("claims/HACK-001.md"),
                    "b": r.g(f.remote, "show", "claims:claims/HACK-002.md", allowed=None).stdout})
    return out


REGION_PATHS = {"HACK-001": "app/core.py", "HACK-002": "app/core.py#beta", "HACK-003": "app/core.py#alpha",
                "HACK-004": "notes.md", "HACK-005": "notes.md#block:intro", "HACK-006": "app/core.py#Gamma.stop"}


def scene_region(r):
    """HACK-001 holds app/core.py whole and changes alpha and Gamma.run; HACK-004 holds notes.md and changes a line in no
    region."""
    f = board(r, "region", REGION_PATHS, 5)
    res = {"f": f}
    claim(r, f, 0, "HACK-001", now=1000000)
    commit(r, f, 0, {"app/core.py": ALPHA.replace('return "run"', 'return "ready-run"')}, "Implement HACK-001")
    res["done1"] = done(r, f, 0, "HACK-001", 1000010)
    res["rec1"] = f.show("claims/HACK-001.md")
    res["c2"] = claim(r, f, 1, "HACK-002", now=1000011)
    res["c3"] = claim(r, f, 2, "HACK-003", now=1000012)
    res["c6"] = claim(r, f, 2, "HACK-006", now=1000013)
    claim(r, f, 3, "HACK-004", now=1000020)
    notes = (f.worktrees[3] / "notes.md").read_text(encoding="utf-8").replace("The end.", "The very end.")
    commit(r, f, 3, {"notes.md": notes}, "Implement HACK-004")
    res["done4"] = done(r, f, 3, "HACK-004", 1000030)
    res["rec4"] = f.show("claims/HACK-004.md")
    res["c5"] = claim(r, f, 4, "HACK-005", now=1000031)
    return res


CONSTS = "LIMIT = 5\nOTHER = 7\n\n\ndef use():\n    return LIMIT + OTHER\n"
CONST_PATHS = {"HACK-001": "app/consts.py", "HACK-002": "app/consts.py#OTHER", "HACK-003": "app/consts.py#LIMIT"}


def scene_const(r):
    """HACK-001 holds app/consts.py whole and changes only the constant LIMIT."""
    f = board(r, "const", CONST_PATHS, 3, files={"app/consts.py": CONSTS})
    res = {"f": f}
    claim(r, f, 0, "HACK-001", now=1000000)
    commit(r, f, 0, {"app/consts.py": CONSTS.replace("LIMIT = 5", "LIMIT = 6")}, "Implement HACK-001")
    res["done1"] = done(r, f, 0, "HACK-001", 1000010)
    res["rec1"] = f.show("claims/HACK-001.md")
    res["c2"] = claim(r, f, 1, "HACK-002", now=1000011)
    res["c3"] = claim(r, f, 2, "HACK-003", now=1000012)
    return res


REJECT_PATHS = {"HACK-001": "src/one.txt, src/two.txt", "HACK-002": "src/two.txt", "HACK-003": "src/three.txt, src/four.txt",
                "HACK-004": "src/four.txt"}


def scene_reject(r):
    """HACK-001 is rejected while nobody took what it freed; HACK-003 is rejected after HACK-004 took a part of it."""
    files = {"src/one.txt": "one\n", "src/two.txt": "two\n", "src/three.txt": "three\n", "src/four.txt": "four\n"}
    f = board(r, "reject", REJECT_PATHS, 4, files=files)
    judge(f)
    res = {"f": f}
    claim(r, f, 0, "HACK-001", now=1000000)
    tip = commit(r, f, 0, {"src/one.txt": "ONE\n"}, "Implement HACK-001")
    res["done1"] = done(r, f, 0, "HACK-001", 1000010)
    res["free_before"] = uak(r, f, 1, "wait", "HACK-001", "--for", "free", "src/two.txt", "--timeout", "2", now=1000011, env=WAIT)
    approve(f, "HACK-001", tip, verdict="reject", now=1000020)
    res["c2"] = claim(r, f, 1, "HACK-002", now=1000021)
    res["status1"] = uak(r, f, 2, "status", "--task", "HACK-001", now=1000022, env=NO_DEDUPE)
    res["redo1"] = redo(r, f, 0, "HACK-001", {"src/two.txt": "TWO\n"}, 1000030)
    res["rec1"] = f.show("claims/HACK-001.md")
    claim(r, f, 2, "HACK-003", now=1000040)
    tip3 = commit(r, f, 2, {"src/three.txt": "THREE\n"}, "Implement HACK-003")
    res["done3"] = done(r, f, 2, "HACK-003", 1000050)
    res["c4"] = claim(r, f, 3, "HACK-004", now=1000051)
    approve(f, "HACK-003", tip3, verdict="reject", now=1000060)
    res["status3"] = uak(r, f, 0, "status", "--task", "HACK-003", now=1000061, env=NO_DEDUPE)
    res["redo3_lost"] = redo(r, f, 2, "HACK-003", {"src/four.txt": "FOUR\n"}, 1000070)
    res["redo3_ok"] = redo(r, f, 2, "HACK-003", {"src/four.txt": "four\n", "src/three.txt": "THREE AGAIN\n"}, 1000080)
    return res


def scene_refusal(r):
    """The refusals of a claim while HACK-001 works (pushed, not handed in), after its hand-in, and against a holder with
    nothing pushed; a probe of `uak next` in between."""
    way = "app/core.py#beta, app/core.py#Gamma, app/core.py#delta, app/core.py#epsilon, src/one.txt"
    paths = {"HACK-001": "app/core.py", "HACK-002": "app/core.py#beta", "HACK-003": "app/core.py, src/one.txt", "HACK-004": way,
             "HACK-005": "src/two.txt", "HACK-006": "src/two.txt"}
    f = board(r, "refusal", paths, 4, files={"src/one.txt": "one\n", "src/two.txt": "two\n"})
    res = {"f": f, "way": way}
    claim(r, f, 0, "HACK-001", now=1000000)
    commit(r, f, 0, {"app/core.py": ALPHA}, "Implement HACK-001")
    res["r_working"] = claim(r, f, 1, "HACK-002", now=1000010)
    shim, log = git_shim(r)
    res["probe"] = uak(r, f, 1, "next", now=1000011, env=dict(NO_DEDUPE, **shim))
    res["probe_git"] = log.read_text(encoding="utf-8") if log.exists() else ""
    res["branch"] = f.branches[0]
    res["done1"] = done(r, f, 0, "HACK-001", 1000020)
    res["r_handed"] = claim(r, f, 2, "HACK-003", now=1000021)
    res["c4"] = claim(r, f, 2, "HACK-004", now=1000022)
    res["c5"] = claim(r, f, 3, "HACK-005", now=1000030)
    res["r_nothing"] = claim(r, f, 1, "HACK-006", now=1000031)
    return res


def scene_merge(r):
    """HACK-001 (app/core.py) hands in alpha; HACK-002 claims beta, which it freed, and changes a line of it; HACK-001
    then changes the same line and its new tip is approved without a new hand-in. HACK-002 lands; HACK-001 is refused."""
    paths = {"HACK-001": "app/core.py", "HACK-002": "app/core.py#beta"}
    f = r.fixture("cn-merge", paths=paths, count=2)
    tasks = (f.seed / ".uak/TASKS.md").read_text(encoding="utf-8")
    (f.seed / ".uak/TASKS.md").write_text(tasks.replace(".uak/bin/smoke --package-only", "grep -q beta app/core.py"), encoding="utf-8")
    (f.seed / ".uak/PROJECT.md").write_text(PROJECT, encoding="utf-8")
    (f.seed / ".uak/bin/smoke").write_text("#!/usr/bin/env bash\nset -eu\necho FIXTURE_PRODUCT_PASS\n", encoding="utf-8")
    write(f.seed, "app/core.py", CORE)
    r.g(f.seed, "add", "-A")
    r.g(f.seed, "commit", "-q", "-m", "Configure the fixture")
    r.g(f.seed, "push", "-q", "origin", "main")
    for wt in f.worktrees:
        r.g(wt, "fetch", "-q", "origin", "main")
        r.g(wt, "merge", "-q", "--ff-only", "origin/main")
    judge(f)
    res = {"f": f}
    claim(r, f, 0, "HACK-001", now=1000000)
    commit(r, f, 0, {"app/core.py": ALPHA}, "Implement HACK-001")
    res["done1"] = done(r, f, 0, "HACK-001", 1000010)
    res["c2"] = claim(r, f, 1, "HACK-002", now=1000011)
    tip2 = commit(r, f, 1, {"app/core.py": CORE.replace('return "beta"', 'return "beta-two"')}, "Implement HACK-002")
    res["done2"] = done(r, f, 1, "HACK-002", 1000020)
    approve(f, "HACK-002", tip2, now=1000021)
    tip1 = commit(r, f, 0, {"app/core.py": ALPHA.replace('return "beta"', 'return "beta-one"')}, "Change beta too")
    res["approve1"] = approve(f, "HACK-001", tip1, now=1000030, allowed=None)
    res["m2"] = uak(r, f, 1, "merge", "HACK-002", now=1000400)
    res["m1"] = uak(r, f, 0, "merge", "HACK-001", now=1000410)
    res["rec1"] = f.show("tasks/HACK-001.md")
    res["rec2"] = f.show("tasks/HACK-002.md")
    res["queue1"] = r.g(f.remote, "show", "claims:queue/HACK-001.md", allowed=None).stdout
    res["main"] = r.g(f.remote, "show", "main:app/core.py").stdout
    return res


SCENES = {"free": scene_free, "unread": scene_unread, "race": scene_race, "region": scene_region, "const": scene_const, "reject": scene_reject,
          "refusal": scene_refusal, "merge": scene_merge}


# ---------------------------------------------------------------- tests

def next_offers_what_a_hand_in_freed(r):
    res = scene("free")
    before, after = both(res["next_before"]), both(res["next_after"])
    expect("wt new HACK-002" not in before and "HACK-001" in before, "before the hand-in HACK-002 waits for HACK-001: %s" % before[-2000:])
    expect(res["done"].returncode == 0, "done: %s" % both(res["done"])[-2000:])
    expect("wt new HACK-002" in after, "after the hand-in HACK-002 is offered: %s" % after[-2000:])
    expect("its Paths overlap HACK-001" not in after.split("wt new HACK-002")[0], "not shown as waiting: %s" % after[-2000:])
    return "offered after the hand-in"


def wait_for_free_returns_at_the_hand_in(r):
    res = scene("free")
    expect(res["wait_before"].returncode == 4 and "HELD src/two.txt by HACK-001 (agent-1)" in both(res["wait_before"]),
           "before the hand-in it is held: %s" % both(res["wait_before"])[-1500:])
    expect(res["wait_after"].returncode == 0, "the wait returns at the hand-in: %s" % both(res["wait_after"])[-1500:])
    expect("HELD" not in both(res["wait_after"]), "no holder after the hand-in: %s" % both(res["wait_after"]))
    told = [l for l in res["log"].splitlines() if "waits for src/two.txt" in l]
    expect(len(told) == 1, "the holder was told once, before the hand-in, never again: %s" % told)
    return "HELD before, free at once after; one message"


def a_handed_in_task_frees_what_it_did_not_touch(r):
    res = scene("free")
    rec, task = res["claim_rec"], res["task_rec"]
    expect(field(rec, "Paths") == res["paths_before"], "the claim's Paths are not rewritten: %s" % rec)
    expect(field(rec, "Holds") == "app/core.py#alpha, src/one.txt", "Holds: what it changed: %s" % rec)
    expect(field(rec, "Held") == "app/core.py, src/one.txt, src/two.txt", "Held: what it held before: %s" % rec)
    expect(field(rec, "Narrowed") == "1000020", "Narrowed: when: %s" % rec)
    for key in ("Holds", "Held", "Narrowed"):
        expect(field(task, key) == field(rec, key), "the task record has %s too: %s" % (key, task))
    st = both(res["status"])
    expect("Holds: app/core.py#alpha, src/one.txt (narrowed at the hand-in, epoch 1000020; it held: "
           "app/core.py, src/one.txt, src/two.txt)" in st, "status --task shows it: %s" % st[-2000:])
    expect(res["c2"].returncode == 0, "src/two.txt, never touched, is free: %s" % both(res["c2"])[-1500:])
    expect(res["c4"].returncode == 0, "beta of app/core.py, never touched, is free: %s" % both(res["c4"])[-1500:])
    expect(res["c3"].returncode == 3 and "HACK-003 overlaps HACK-001 (agent-1)" in both(res["c3"]), "src/one.txt it changed stays held: %s" % both(res["c3"])[-1500:])
    expect(res["c5"].returncode == 3 and "on app/core.py#alpha" in both(res["c5"]), "alpha it changed stays held: %s" % both(res["c5"])[-1500:])
    un = scene("unread")
    expect(un["done1"].returncode == 0 and "not pushed" in both(un["done1"]), "a branch not pushed says why: %s" % both(un["done1"])[-1500:])
    expect(field(un["rec1"], "Holds") == "" and field(un["rec1"], "Narrowed") == "" and "not pushed" in field(un["rec1"], "Not-Narrowed"),
           "and keeps the whole reserve: %s" % un["rec1"])
    expect(un["c2"].returncode == 3, "src/one.txt is still held: %s" % both(un["c2"])[-1500:])
    expect(un["done3"].returncode == 0 and "app/broken.py" in field(un["rec3"], "Not-Narrowed") and field(un["rec3"], "Narrowed") == "",
           "a file that does not parse keeps the whole reserve: %s / %s" % (both(un["done3"])[-1500:], un["rec3"]))
    expect(un["c4"].returncode == 3, "src/two.txt is still held: %s" % both(un["c4"])[-1500:])
    for n, race in enumerate(scene("race")):
        expect(race["done"].returncode == 0, "race %d: the hand-in passes: %s" % (n, both(race["done"])[-1500:]))
        expect(race["claim"].returncode in (0, 3), "race %d: the claim passes or is refused: %s" % (n, both(race["claim"])[-1500:]))
        expect(race["again"] is None or race["again"].returncode == 0, "race %d: after the hand-in the claim passes: %s" % (n, race["again"] and both(race["again"])[-1500:]))
        expect(field(race["a"], "Holds") == "src/one.txt" and "src/two.txt" in field(race["b"], "Paths"),
               "race %d: one holder per file: %s / %s" % (n, race["a"], race["b"]))
    return "two files freed, one kept; fields, status; unread branches keep it all; 3 races"


def a_region_it_did_not_change_is_free(r):
    res = scene("region")
    expect(res["done1"].returncode == 0 and field(res["rec1"], "Holds") == "app/core.py#Gamma.run, app/core.py#alpha",
           "the regions it changed: %s / %s" % (both(res["done1"])[-1500:], res["rec1"]))
    expect(res["c2"].returncode == 0, "beta is free: %s" % both(res["c2"])[-1500:])
    expect(res["c3"].returncode == 3 and "on app/core.py#alpha" in both(res["c3"]), "alpha is held: %s" % both(res["c3"])[-1500:])
    expect(res["c6"].returncode == 0, "Gamma.stop is free, Gamma.run is not: %s" % both(res["c6"])[-1500:])
    expect(res["done4"].returncode == 0 and field(res["rec4"], "Holds") == "notes.md", "a line in no region keeps the file: %s" % res["rec4"])
    expect(res["c5"].returncode == 3, "notes.md#block:intro waits: %s" % both(res["c5"])[-1500:])
    return "alpha and Gamma.run held, beta and Gamma.stop free; a line outside every region keeps the file"


def a_constant_it_changed_is_what_it_holds(r):
    res = scene("const")
    expect(res["done1"].returncode == 0 and field(res["rec1"], "Holds") == "app/consts.py#LIMIT",
           "the constant it changed: %s / %s" % (both(res["done1"])[-1500:], res["rec1"]))
    expect(res["c2"].returncode == 0, "OTHER is free: %s" % both(res["c2"])[-1500:])
    expect(res["c3"].returncode == 3 and "on app/consts.py#LIMIT" in both(res["c3"]), "LIMIT is held: %s" % both(res["c3"])[-1500:])
    return "a changed constant is held alone, the other constant is free"


def a_reject_takes_back_what_is_free(r):
    res = scene("reject")
    expect(res["done1"].returncode == 0 and res["free_before"].returncode == 0, "src/two.txt free after the hand-in: %s" % both(res["free_before"])[-1500:])
    expect(res["c2"].returncode == 3 and "HACK-002 overlaps HACK-001 (agent-1)" in both(res["c2"]),
           "after the reject HACK-001 holds src/two.txt again: %s" % both(res["c2"])[-1500:])
    st = both(res["status1"])
    expect("Holds: src/one.txt, src/two.txt (after the reject" in st, "status says it took it back: %s" % st[-2000:])
    expect(res["redo1"].returncode == 0 and field(res["rec1"], "Holds") == "src/one.txt, src/two.txt",
           "a second hand-in recomputes from the new tip: %s / %s" % (both(res["redo1"])[-1500:], res["rec1"]))
    return "taken back after the reject; recomputed at the second hand-in"


def a_part_lost_after_a_reject_is_named(r):
    res = scene("reject")
    expect(res["c4"].returncode == 0, "HACK-004 takes src/four.txt, freed by HACK-003: %s" % both(res["c4"])[-1500:])
    st = both(res["status3"])
    expect("Lost: src/four.txt (HACK-004, agent-4" in st, "status names the part and its holder: %s" % st[-2000:])
    expect("Holds: src/three.txt (after the reject of epoch 1000060:" in st, "its own reject, not another task's: %s" % st[-2000:])
    lost = both(res["redo3_lost"])
    expect(res["redo3_lost"].returncode == 3 and "src/four.txt" in lost and "HACK-004 (agent-4)" in lost,
           "done refuses a change in the part it lost, naming the holder: %s" % lost[-2000:])
    expect(res["redo3_ok"].returncode == 0, "inside what it holds the hand-in passes: %s" % both(res["redo3_ok"])[-2000:])
    return "named in status and refused at done"


def the_refusal_says_what_would_not_wait(r):
    res = scene("refusal")
    w = conflict_lines(res["r_working"])
    expect(res["r_working"].returncode == 3 and w and w[0] == "CONFLICT: HACK-002 overlaps HACK-001 (agent-1) on app/core.py; pick another "
           "task, or wait once: uak wait HACK-001 --for free app/core.py#beta (retrying the claim changes nothing).",
           "the first line as it was: %s" % both(res["r_working"])[-2000:])
    text = "\n".join(w)
    expect("HACK-001's pushed branch changed so far: app/core.py#alpha" in text, "what it changed: %s" % text)
    expect("HACK-001 is not handed in (CLAIMED)" in text, "not handed in: %s" % text)
    expect("Paths of HACK-002 that would not wait for HACK-001: none" in text, "nothing would not wait: %s" % text)
    expect("changed so far" not in both(res["probe"]) and "would not wait" not in both(res["probe"]), "the probe says none of it: %s" % both(res["probe"])[-2000:])
    fetches = [l for l in res["probe_git"].splitlines() if l.startswith("fetch") and res["branch"] in l]
    expect(not fetches, "the probe fetches nothing of the holder's branch: %s" % fetches)
    h = conflict_lines(res["r_handed"])
    text = "\n".join(h)
    expect(res["r_handed"].returncode == 3 and h and h[0] == "CONFLICT: HACK-003 overlaps HACK-001 (agent-1) on app/core.py#alpha; pick another "
           "task, or wait once: uak wait HACK-001 --for free app/core.py (retrying the claim changes nothing).", "first line: %s" % text)
    expect("HACK-001 is handed in (REVIEW)" in text, "handed in: %s" % text)
    expect("Paths of HACK-003 that would not wait for HACK-001: %s" % res["way"] in text, "the Paths that would not wait: %s" % text)
    expect(res["c4"].returncode == 0, "a task with exactly those Paths claims: %s" % both(res["c4"])[-1500:])
    n = "\n".join(conflict_lines(res["r_nothing"]))
    expect(res["r_nothing"].returncode == 3 and "HACK-005's pushed branch changed so far: nothing yet" in n, "nothing yet: %s" % n)
    return "first line kept; changed, handed in, the way out; probe silent"


def two_narrowed_tasks_on_one_line_are_refused_at_the_merge(r):
    res = scene("merge")
    expect(res["done1"].returncode == 0 and res["c2"].returncode == 0, "beta freed by the hand-in and claimed: %s" % both(res["c2"])[-1500:])
    expect(res["approve1"].returncode == 0, "the new tip of HACK-001 is approved: %s" % both(res["approve1"])[-1500:])
    expect(res["m2"].returncode == 0 and field(res["rec2"], "State") == "INTEGRATED", "HACK-002 lands: %s" % both(res["m2"])[-2000:])
    m1 = both(res["m1"]) + res["queue1"]
    expect(res["m1"].returncode != 0 and field(res["rec1"], "State") == "REVIEW", "HACK-001 is refused: %s" % m1[-2000:])
    expect("HACK-001" in m1 and "Conflict with current base" in m1, "the gate names the refused task and the conflict: %s" % m1[-2000:])
    expect('return "beta-two"' in res["main"] and "beta-one" not in res["main"], "main has only HACK-002's line: %s" % res["main"])
    return "HACK-002 landed, HACK-001 refused at the line both changed"


TESTS = [next_offers_what_a_hand_in_freed, wait_for_free_returns_at_the_hand_in, a_handed_in_task_frees_what_it_did_not_touch,
         a_region_it_did_not_change_is_free, a_constant_it_changed_is_what_it_holds, a_reject_takes_back_what_is_free, a_part_lost_after_a_reject_is_named,
         the_refusal_says_what_would_not_wait, two_narrowed_tasks_on_one_line_are_refused_at_the_merge]
NEEDS = {"next_offers_what_a_hand_in_freed": ["free"], "wait_for_free_returns_at_the_hand_in": ["free"],
         "a_handed_in_task_frees_what_it_did_not_touch": ["free", "unread", "race"], "a_region_it_did_not_change_is_free": ["region"],
         "a_constant_it_changed_is_what_it_holds": ["const"],
         "a_reject_takes_back_what_is_free": ["reject"], "a_part_lost_after_a_reject_is_named": ["reject"],
         "the_refusal_says_what_would_not_wait": ["refusal"], "two_narrowed_tasks_on_one_line_are_refused_at_the_merge": ["merge"]}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--case")
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args()
    tests = [t for t in TESTS if not args.case or t.__name__ == args.case]
    scenes = sorted({s for t in tests for s in NEEDS[t.__name__]})
    tmp = tempfile.mkdtemp(prefix="uak-claim-narrow-")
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
    print("CLAIM_NARROW_RESULT %s passed=%d failed=%d" % ("PASS" if passed == len(results) else "FAIL", passed, len(results) - passed))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
