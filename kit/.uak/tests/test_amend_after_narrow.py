#!/usr/bin/env python3
"""UAK-240: an amend does not give back a region another task took.

  an_amend_does_not_take_back_what_another_task_took  HACK-001 holds alpha, beta and a file, changes only alpha and hands
                                             in (its reserve narrows to alpha); HACK-002 claims beta; HACK-001 is
                                             rejected. An amend of HACK-001 that keeps its Paths (only Verify changes) is
                                             refused before anything is written: the sentence names beta, HACK-002, its
                                             owner and the two ways out; HACK-001 stays in REVIEW with its reject. Two tasks
                                             amended in one file are judged with their NEW Paths, in either order
  an_amend_that_drops_the_lost_entry_passes  the same HACK-001 amended without beta passes, goes back to CLAIMED, and
                                             `uak status --task` of both tasks shows no entry held twice
  a_task_that_lost_nothing_amends_as_before  a narrowed, rejected task nobody took anything from amends with its Paths (and
                                             a free file more); a task never narrowed amends with its Paths; an added path
                                             another task holds is still refused with the sentence of today
  the_entry_inside_the_other_is_kept         the rewrite of Holds at an amend keeps, of an old entry and a new one that
                                             overlap, the one inside the other: old app/core.py#alpha with new app/core.py,
                                             old app/consts.py#LIMITS:item:a with new app/consts.py#LIMITS

  a_narrowed_holder_still_counts             UAK-285: the other task of the overlap was itself narrowed at its hand-in. HACK-002
                                             claims the beta HACK-001 freed, changes beta, hands in (Holds: beta): the amend
                                             of HACK-001 that keeps beta is refused, nothing written. HACK-002 changes only
                                             another file (narrowed AWAY from beta): the same amend passes

Real Git, real `uak` (claims review mode) on local bare remotes. Standard library only.
Run: python3 kit/.uak/tests/test_amend_after_narrow.py [--case NAME]."""
import argparse
import concurrent.futures
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_hack import Failure, Runner, expect, resolve_binary  # noqa: E402
from test_review_merge import approve, judge  # noqa: E402
from test_region_claims import CORE, PR, board, both, claim, field, rmtree, uak, write  # noqa: E402

_results = {}
ALPHA = CORE.replace('return "alpha"', 'return "ready-alpha"')
CONSTS = 'LIMITS = [\n    "a",\n    "b",\n]\nOTHER = 7\n\n\ndef use():\n    return LIMITS, OTHER\n'
ITEM_A = CONSTS.replace('    "a",\n', '    "a first",\n')
WHOLE = "app/core.py#alpha, app/core.py#beta, src/one.txt"


def section(tid, paths, verify="echo amended"):
    return ("## %s — a task\n\n- **Priority:** P1\n- **Paths:** %s\n- **Depends on:** None\n"
            "- **Verify:** %s\n\n" % (tid, paths, verify))


def amend(r, f, *sections, check=False, now=1000300):
    path = f.worktrees[0] / ("amend-%d.md" % time.monotonic_ns())
    path.write_text("# Amend\n\n" + "".join(section(*s) for s in sections), encoding="utf-8")
    flags = ("--amend", "--check") if check else ("--amend",)
    return uak(r, f, 0, "plan", path.as_posix(), *flags, now=now, env={"UAK_HUMAN": "joahan"})


def commit(r, f, index, files, message):
    wt = f.worktrees[index]
    for rel, text in files.items():
        write(wt, rel, text)
    r.g(wt, "add", "-A")
    r.g(wt, "commit", "-q", "-m", message)
    r.g(wt, "push", "-q", "origin", f.branches[index])
    return r.g(wt, "rev-parse", "HEAD").stdout.strip()


def hand_in(r, f, index, task, files, now):
    """Claim, change `files`, push, uak done (the reserve narrows to what changed), then a reject of that tip."""
    c = claim(r, f, index, task, now=now)
    expect(c.returncode == 0, "claim %s: %s" % (task, both(c)[-1500:]))
    tip = commit(r, f, index, files, "Implement " + task)
    d = uak(r, f, index, "done", task, "--pr", PR, "--evidence", "Fixture acceptance", now=now + 10)
    expect(d.returncode == 0, "done %s: %s" % (task, both(d)[-1500:]))
    return tip


def status(r, f, task, now):
    return both(uak(r, f, 0, "status", "--task", task, now=now))


def claims_tip(r, f):
    return r.g(f.remote, "rev-parse", "claims").stdout.strip()


def entries(line):
    return {e.strip() for e in line.split(",") if e.strip()}


# ---------------------------------------------------------------- scenes

def scene_lost(r):
    """HACK-001 narrows to alpha; HACK-002 claims beta, which the hand-in freed; HACK-001 is rejected. Then the amends."""
    f = board(r, "amend-lost", {"HACK-001": WHOLE, "HACK-002": "app/core.py#beta", "HACK-003": "src/three.txt"}, 2)
    judge(f)
    res = {"f": f}
    tip = hand_in(r, f, 0, "HACK-001", {"app/core.py": ALPHA}, 1000000)
    res["narrowed"] = f.show("claims/HACK-001.md")
    res["c2"] = claim(r, f, 1, "HACK-002", now=1000015)
    approve(f, "HACK-001", tip, verdict="reject", now=1000020)
    res["lost"] = status(r, f, "HACK-001", 1000021)
    res["before"] = {p: f.show(p) for p in ("claims/HACK-001.md", "tasks/HACK-001.md", "reviews/HACK-001.md")}
    res["tip_before"] = claims_tip(r, f)
    # One file, two tasks, with --check (nothing written): HACK-002 gives beta up, in either order; or keeps it.
    res["order_a"] = amend(r, f, ("HACK-001", WHOLE), ("HACK-002", "src/two.txt"), check=True, now=1000025)
    res["order_b"] = amend(r, f, ("HACK-002", "src/two.txt"), ("HACK-001", WHOLE), check=True, now=1000026)
    res["kept_by_2"] = amend(r, f, ("HACK-001", WHOLE), ("HACK-002", "app/core.py#beta"), check=True, now=1000027)
    res["same"] = amend(r, f, ("HACK-001", WHOLE), now=1000030)
    res["after"] = {p: f.show(p) for p in res["before"]}
    res["tip_after"] = claims_tip(r, f)
    res["state_after"] = status(r, f, "HACK-001", 1000031)
    res["drop"] = amend(r, f, ("HACK-001", "app/core.py#alpha, src/one.txt"), now=1000040)
    res["st1"] = status(r, f, "HACK-001", 1000041)
    res["st2"] = status(r, f, "HACK-002", 1000042)
    return res


def scene_nothing(r):
    """HACK-001 narrows to alpha and is rejected; nobody took anything. HACK-003 is claimed, never handed in."""
    f = board(r, "amend-nothing", {"HACK-001": WHOLE, "HACK-002": "app/core.py#beta", "HACK-003": "src/three.txt"}, 2)
    judge(f)
    res = {"f": f}
    tip = hand_in(r, f, 0, "HACK-001", {"app/core.py": ALPHA}, 1000000)
    res["c3"] = claim(r, f, 1, "HACK-003", now=1000015)
    approve(f, "HACK-001", tip, verdict="reject", now=1000020)
    res["same"] = amend(r, f, ("HACK-001", WHOLE + ", src/two.txt"), now=1000030)
    res["rec1"] = f.show("claims/HACK-001.md")
    res["task1"] = f.show("tasks/HACK-001.md")
    res["never"] = amend(r, f, ("HACK-003", "src/three.txt"), now=1000040)
    res["added"] = amend(r, f, ("HACK-003", "src/three.txt, app/core.py#beta"), now=1000050)
    return res


def scene_inside(r):
    """HACK-001 holds alpha, beta, one entry of LIMITS and OTHER; changes alpha and the entry; rejected; amended to the
    whole app/core.py and the whole LIMITS."""
    paths = "app/core.py#alpha, app/core.py#beta, app/consts.py#LIMITS:item:a, app/consts.py#OTHER"
    f = board(r, "amend-inside", {"HACK-001": paths}, 1, files={"app/consts.py": CONSTS})
    judge(f)
    res = {"f": f}
    tip = hand_in(r, f, 0, "HACK-001", {"app/core.py": ALPHA, "app/consts.py": ITEM_A}, 1000000)
    res["narrowed"] = f.show("claims/HACK-001.md")
    approve(f, "HACK-001", tip, verdict="reject", now=1000020)
    res["amend"] = amend(r, f, ("HACK-001", "app/core.py, app/consts.py#LIMITS"), now=1000030)
    res["claim"] = f.show("claims/HACK-001.md")
    res["task"] = f.show("tasks/HACK-001.md")
    return res


SCENES = {"lost": scene_lost, "nothing": scene_nothing, "inside": scene_inside}


def scene(name):
    res = _results.get(name)
    if res is None:
        raise Failure("the %s scene was not built" % name)
    if isinstance(res, Exception):
        raise Failure("the %s scene failed: %s" % (name, str(res)[:3000]))
    return res


# ---------------------------------------------------------------- tests

def an_amend_does_not_take_back_what_another_task_took(r):
    res = scene("lost")
    expect(field(res["narrowed"], "Holds") == "app/core.py#alpha", "HACK-001 narrowed to alpha: %s" % res["narrowed"])
    expect(res["c2"].returncode == 0, "HACK-002 claims the beta the hand-in freed: %s" % both(res["c2"])[-1500:])
    expect("Lost: app/core.py#beta (HACK-002, agent-2" in res["lost"], "status says HACK-001 lost beta: %s" % res["lost"][-1500:])
    text = both(res["same"])
    want = ("CONFLICT: The Paths of HACK-001 name app/core.py#beta, which HACK-002 (claimed by agent-2) took after the "
            "hand-in of HACK-001 freed it: an amend does not give it back. Drop app/core.py#beta from the Paths of HACK-001 "
            "in the amend, or wait for HACK-002 to free it (uak wait HACK-002 --for free app/core.py#beta) and amend again. "
            "Nothing was written: HACK-001 stays in REVIEW.")
    expect(res["same"].returncode == 3 and want in text, "the amend that keeps beta is refused, naming it: rc %d %s" % (res["same"].returncode, text[-2000:]))
    expect(res["tip_after"] == res["tip_before"], "nothing was written to claims: %s -> %s" % (res["tip_before"], res["tip_after"]))
    expect(res["after"] == res["before"], "the claim, the record and the review are unchanged: %s" % res["after"])
    expect(field(res["after"]["tasks/HACK-001.md"], "State") == "REVIEW" and field(res["after"]["reviews/HACK-001.md"], "Verdict") == "reject",
           "HACK-001 stays in REVIEW with its reject: %s" % res["after"])
    expect(res["state_after"].startswith("HACK-001 | REVIEW"), "status after the refusal: %s" % res["state_after"][-1500:])
    for name in ("order_a", "order_b"):
        out = res[name]
        expect(out.returncode == 0 and "OK plan --check" in both(out),
               "%s: HACK-002 gives beta up in the same file, so HACK-001 may keep it: rc %d %s" % (name, out.returncode, both(out)[-1500:]))
    kept = both(res["kept_by_2"])
    expect(res["kept_by_2"].returncode != 0 and "The Paths of HACK-001 name app/core.py#beta, which HACK-002 (claimed by agent-2)" in kept,
           "HACK-002 keeps beta in the same file: refused: rc %d %s" % (res["kept_by_2"].returncode, kept[-1500:]))
    return "refused, nothing written; one file judged with the NEW Paths in both orders"


def an_amend_that_drops_the_lost_entry_passes(r):
    res = scene("lost")
    out = res["drop"]
    expect(out.returncode == 0 and "OK plan" in both(out), "the amend without beta passes: rc %d %s" % (out.returncode, both(out)[-1500:]))
    expect(res["st1"].startswith("HACK-001 | CLAIMED"), "HACK-001 is CLAIMED again: %s" % res["st1"][-1500:])
    held = {}
    for task, text in (("HACK-001", res["st1"]), ("HACK-002", res["st2"])):
        expect("Lost:" not in text, "%s lost nothing now: %s" % (task, text[-1500:]))
        held[task] = entries(field(text, "Paths"))
    expect(held["HACK-001"] == {"app/core.py#alpha", "src/one.txt"} and held["HACK-002"] == {"app/core.py#beta"},
           "what each holds: %s" % held)
    expect(not held["HACK-001"] & held["HACK-002"], "no entry held twice: %s" % held)
    return "passed; HACK-001 %s, HACK-002 %s" % (sorted(held["HACK-001"]), sorted(held["HACK-002"]))


def a_task_that_lost_nothing_amends_as_before(r):
    res = scene("nothing")
    out = res["same"]
    expect(out.returncode == 0 and "OK plan" in both(out), "the narrowed task that lost nothing amends with its Paths and a free file: rc %d %s"
           % (out.returncode, both(out)[-1500:]))
    for name in ("rec1", "task1"):
        expect(field(res[name], "State") == "CLAIMED" and field(res[name], "Paths") == WHOLE + ", src/two.txt",
               "%s: CLAIMED with the new Paths: %s" % (name, res[name]))
    expect(res["never"].returncode == 0, "a task never narrowed amends with its Paths: %s" % both(res["never"])[-1500:])
    text = both(res["added"])
    expect(res["added"].returncode == 3 and "The new Paths of HACK-003 overlap HACK-001 (claimed by agent-1): split the work or ask them." in text,
           "an added path another task holds is refused as today: rc %d %s" % (res["added"].returncode, text[-1500:]))
    return "passed; passed; refused as today"


def the_entry_inside_the_other_is_kept(r):
    res = scene("inside")
    expect(field(res["narrowed"], "Holds") == "app/consts.py#LIMITS:item:a, app/core.py#alpha",
           "narrowed to alpha and the entry a: %s" % res["narrowed"])
    expect(res["amend"].returncode == 0, "the amend to the whole file and the whole list: %s" % both(res["amend"])[-1500:])
    want = "app/consts.py#LIMITS:item:a, app/core.py#alpha"
    for name in ("claim", "task"):
        expect(field(res[name], "Holds") == want, "the %s keeps the entry inside the other: %s" % (name, res[name]))
        expect(field(res[name], "Paths") == "app/core.py, app/consts.py#LIMITS", "the %s has the new Paths: %s" % (name, res[name]))
    return "Holds: " + want


TESTS = [an_amend_does_not_take_back_what_another_task_took, an_amend_that_drops_the_lost_entry_passes,
         a_task_that_lost_nothing_amends_as_before, the_entry_inside_the_other_is_kept]
NEEDS = {"an_amend_does_not_take_back_what_another_task_took": ["lost"], "an_amend_that_drops_the_lost_entry_passes": ["lost"],
         "a_task_that_lost_nothing_amends_as_before": ["nothing"], "the_entry_inside_the_other_is_kept": ["inside"]}


# ---------------------------------------------------------------- UAK-285 (added after the cases above, none of them changed)

def scene_narrowed_other(r, name, changed):
    """HACK-001 narrows to alpha; HACK-002 (beta and a file) claims beta, changes `changed` and is handed in, so it is
    narrowed too; HACK-001 is rejected; then the amend of HACK-001 that keeps its whole Paths."""
    f = board(r, name, {"HACK-001": WHOLE, "HACK-002": "app/core.py#beta, src/two.txt"}, 2)
    judge(f)
    res = {"f": f}
    tip = hand_in(r, f, 0, "HACK-001", {"app/core.py": ALPHA}, 1000000)
    hand_in(r, f, 1, "HACK-002", changed, 1000020)
    res["two"] = f.show("claims/HACK-002.md")
    approve(f, "HACK-001", tip, verdict="reject", now=1000050)
    res["before"] = {p: f.show(p) for p in ("claims/HACK-001.md", "tasks/HACK-001.md", "reviews/HACK-001.md")}
    res["tip_before"] = claims_tip(r, f)
    res["amend"] = amend(r, f, ("HACK-001", WHOLE), now=1000060)
    res["tip_after"] = claims_tip(r, f)
    res["after"] = {p: f.show(p) for p in res["before"]}
    res["st1"] = status(r, f, "HACK-001", 1000061)
    return res


SCENES["narrowed_holds"] = lambda r: scene_narrowed_other(
    r, "amend-other-holds", {"app/core.py": CORE.replace('return "beta"', 'return "ready-beta"')})
SCENES["narrowed_away"] = lambda r: scene_narrowed_other(r, "amend-other-away", {"src/two.txt": "TWO\n"})


def a_narrowed_holder_still_counts(r):
    held, away = scene("narrowed_holds"), scene("narrowed_away")
    expect(field(held["two"], "Narrowed") != "" and field(held["two"], "Holds") == "app/core.py#beta",
           "HACK-002 was narrowed at its own hand-in and holds beta: %s" % held["two"])
    text = both(held["amend"])
    expect(held["amend"].returncode == 3 and "The Paths of HACK-001 name app/core.py#beta, which HACK-002 (claimed by agent-2) took" in text,
           "the amend that keeps beta is refused, though HACK-002 was narrowed: rc %d %s" % (held["amend"].returncode, text[-2000:]))
    expect(held["tip_after"] == held["tip_before"] and held["after"] == held["before"], "nothing was written: %s" % held["after"])
    expect(field(away["two"], "Narrowed") != "" and field(away["two"], "Holds") == "src/two.txt",
           "HACK-002 was narrowed away from beta: %s" % away["two"])
    expect(away["amend"].returncode == 0 and "OK plan" in both(away["amend"]),
           "the same amend passes when HACK-002 let beta go: rc %d %s" % (away["amend"].returncode, both(away["amend"])[-2000:]))
    expect(away["st1"].startswith("HACK-001 | CLAIMED"), "HACK-001 is CLAIMED again: %s" % away["st1"][-1500:])
    return "refused while the narrowed HACK-002 holds beta; passes once it holds only its file"


TESTS.append(a_narrowed_holder_still_counts)
NEEDS["a_narrowed_holder_still_counts"] = ["narrowed_holds", "narrowed_away"]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--case")
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--jobs", type=int, default=3)
    args = parser.parse_args()
    tests = [t for t in TESTS if not args.case or t.__name__ == args.case]
    scenes = sorted({s for t in tests for s in NEEDS[t.__name__]})
    tmp = tempfile.mkdtemp(prefix="uak-amend-after-narrow-")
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
    print("AMEND_AFTER_NARROW_RESULT %s passed=%d failed=%d" % ("PASS" if passed == len(results) else "FAIL", passed, len(results) - passed))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
