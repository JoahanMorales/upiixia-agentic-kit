#!/usr/bin/env python3
"""UAK-236: every reader of what a live task holds has a test that fails when it reads the whole Paths again.

  each_gate_reader_can_fail                  the merge gate's two readers (rm_region_check, rm_genlib_claims): a task
                                             handed in and narrowed (HACK-001) freed app/core.py#beta and a generated
                                             file of lib/; another task (HACK-002) took beta and deleted it. The gate lets
                                             both through; the same engine with the reader put back to the whole Paths
                                             refuses both (so the case is one where the answer differs)
  the_hand_in_reader_can_fail                the hand-in's reader (done_region_check): the same HACK-002 is handed in by
                                             real `uak done`; with the reader put back the check refuses it, naming
                                             HACK-001 as the holder of beta
  a_plan_does_not_wait_for_what_was_freed    `uak plan --check` says no WAIT for a file the narrowed HACK-001 freed (and
                                             still says it for the file it holds); `plan --amend` lets a claimed task
                                             take that file (and still refuses the file it holds)
  the_way_out_knows_entries                  a claim refused by a holder of one entry of a list (LIMITS:item:a) is not
                                             offered LIMITS as "would not wait": the way out asks the claim's overlaps;
                                             the Paths it offers claim, LIMITS does not
  an_amend_after_narrowing_updates_what_is_held an amend that removes a path from a narrowed (rejected) task leaves Holds
                                             without it, on the claim and on the task record; a whole file it held and
                                             now holds by a region is held by that region

Real Git, real `uak` (claims review mode) on local bare remotes; the readers put back run on a copy of the engine in the
scratch dir. Standard library only. Run: python3 kit/.uak/tests/test_claim_narrow_readers.py [--case NAME]."""
import argparse
import concurrent.futures
import shutil
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_hack import Failure, Runner, expect, resolve_binary  # noqa: E402
from test_review_merge import approve, judge  # noqa: E402
from test_region_claims import CORE, PR, board, both, claim, field, plan, plan_task, rmtree, uak, write  # noqa: E402

_results = {}
ALPHA = CORE.replace('return "alpha"', 'return "ready-alpha"')
NO_BETA = CORE.replace('def beta():\n    return "beta"\n\n\n', "")
PAGE = ".uak/bin/lib/dash.html"
CONSTS = 'LIMITS = [\n    "a",\n    "b",\n]\nOTHER = 7\n\n\ndef use():\n    return LIMITS, OTHER\n'

# The reader put back to the whole Paths of the other task, by an exact replacement (file, old, new, times the old text
# must occur: a change of the engine makes the replacement fail loudly instead of testing nothing).
WHOLE = 'normalize_paths "$(field "$c" Paths)"'
PUT_BACK = {
    "hand-in": (".uak/bin/lib/done.sh", 'held_norm "$c" 2>/dev/null | awk', WHOLE + ' 2>/dev/null | awk', 1),
    "gate": (".uak/bin/lib/review-merge.sh", 'held_norm "$c" 2>/dev/null | awk', WHOLE + ' 2>/dev/null | awk', 1),
    "genlib": (".uak/bin/lib/review-merge.sh", 'held_norm "$c" > "$TXROOT/genlib-norm"', WHOLE + ' > "$TXROOT/genlib-norm"', 1),
}

HARNESS = r'''# $1 the engine's .uak/bin, $2 a checkout of claims, $3 a temp dir, $4 the reader, $5 the task, then the reader's own.
# One reader alone, with what the command around it would have written; prints OK or REFUSED: why.
UAK_BIN=$1
for l in lib/core.sh uak-coordination lib/config.sh lib/backlog.sh lib/review-merge.sh lib/done.sh; do . "$UAK_BIN/$l" || exit 9; done
TX=$2 TXROOT=$3 BASE=main ID=$5 UAK_PROBE=1
case "$4" in
  hand-in) # $6 the worktree, $7 its tip, $8 the task's regions (PATH<TAB>NAME)
    cp "$8" "$TXROOT/done-regions"; cut -f 1 "$8" | sort -u | awk '{ print $0 "\t" $0 }' > "$TXROOT/done-region-files"
    if ( done_region_check "$6" "$7" ) 2> "$TXROOT/err"; then echo OK; else printf 'REFUSED: %s\n' "$(tr '\n' ' ' < "$TXROOT/err")"; fi;;
  gate) # $6 the gate's clone (the candidate staged), $7 the base tip, $8 the task's regions
    RM_BUILD=$6 RM_BASE_TIP=$7
    cp "$8" "$TXROOT/merge-regions"; cut -f 1 "$8" | sort -u | awk '{ print $0 "\t" $0 }' > "$TXROOT/merge-region-files"
    if rm_region_check; then echo OK; else printf 'REFUSED: %s\n' "$RM_REASON"; fi;;
  genlib) # $6 the generated file
    if rm_genlib_claims "$6"; then echo OK; else printf 'REFUSED: %s\n' "$RM_REASON"; fi;;
esac
'''


def commit(r, f, index, files, message):
    wt = f.worktrees[index]
    for rel, text in files.items():
        write(wt, rel, text)
    r.g(wt, "add", "-A")
    r.g(wt, "commit", "-q", "-m", message)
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


def engine(r, which):
    """The engine's .uak/bin: the real one, or a copy in the scratch dir with one reader put back to the whole Paths."""
    if which is None:
        return r.package / ".uak/bin"
    d = r.scratch / ("engine-" + which)
    if not d.exists():
        shutil.copytree(r.package / ".uak/bin", d / ".uak/bin", ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        shutil.copy2(r.package / ".uak/VERSION", d / ".uak/VERSION")
        rel, old, new, times = PUT_BACK[which]
        p = d / rel
        text = p.read_text(encoding="utf-8")
        if text.count(old) != times:
            raise Failure("the reader %s cannot be put back: %r occurs %d times in %s, not %d" % (which, old, text.count(old), rel, times))
        p.write_bytes(text.replace(old, new).encode("utf-8"))
    return d / ".uak/bin"


def reader(r, res, which, put_back, *args):
    """One reader's verdict on the scene's claims: "OK" or "REFUSED: why"."""
    d = r.scratch / ("reader-%s-%s-%d" % (which, "back" if put_back else "real", time.monotonic_ns()))
    d.mkdir(parents=True)
    h = d / "harness.sh"
    h.write_text(HARNESS, encoding="utf-8", newline="\n")
    out = r.run([r.bash, h.as_posix(), engine(r, which if put_back else None).as_posix(), res["tx"].as_posix(), d.as_posix(), which, *args],
                cwd=d, allowed=None)
    got = (out.stdout or "").strip()
    expect(out.returncode == 0 and (got == "OK" or got.startswith("REFUSED: ")), "%s: the harness ran: %s" % (which, both(out)[-1500:]))
    return got


# ---------------------------------------------------------------- scenes

FREED_PATHS = {"HACK-001": "app/core.py#alpha, app/core.py#beta, src/one.txt, src/two.txt, " + PAGE,
               "HACK-002": "app/core.py#beta", "HACK-003": "src/three.txt"}


def scene_freed(r):
    """HACK-001 holds alpha, beta, two files and a generated file of lib/; it changes alpha and src/one.txt and is handed
    in. HACK-002 claims beta, which the hand-in freed, deletes it and is handed in. HACK-003 is claimed. Then the plan's
    two readers, and a checkout of claims and a gate's clone for the readers alone."""
    files = {"src/one.txt": "one\n", "src/two.txt": "two\n", "src/three.txt": "three\n"}
    f = board(r, "readers-freed", FREED_PATHS, 3, files=files)
    res = {"f": f}
    res["c1"] = claim(r, f, 0, "HACK-001", now=1000000)
    commit(r, f, 0, {"app/core.py": ALPHA, "src/one.txt": "ONE\n"}, "Implement HACK-001")
    res["done1"] = done(r, f, 0, "HACK-001", 1000010)
    res["rec1"] = f.show("claims/HACK-001.md")
    res["c2"] = claim(r, f, 1, "HACK-002", now=1000020)
    res["tip2"] = commit(r, f, 1, {"app/core.py": NO_BETA}, "Implement HACK-002")
    res["done2"] = done(r, f, 1, "HACK-002", 1000030)
    res["c3"] = claim(r, f, 2, "HACK-003", now=1000040)
    res["check"] = plan(r, f, plan_task("HACK-020", "src/two.txt") + plan_task("HACK-021", "src/one.txt"), "--check", now=1000050)
    res["amend_held"] = plan(r, f, plan_task("HACK-003", "src/three.txt, src/one.txt"), "--amend", now=1000051)
    res["amend_freed"] = plan(r, f, plan_task("HACK-003", "src/three.txt, src/two.txt"), "--amend", now=1000052)
    res["rec3"] = f.show("claims/HACK-003.md")
    # What the readers alone read: claims as the hand-in of HACK-002 left it (HACK-003 amended), and a gate's clone of the
    # base with HACK-002's tip staged on it (rm_region_check reads the index, :0).
    res["tx"] = r.scratch / "readers-freed-tx"
    r.g(r.scratch, "clone", "-q", "--branch", "claims", f.remote.as_posix(), res["tx"].as_posix())
    build = r.scratch / "readers-freed-build"
    r.g(r.scratch, "clone", "-q", "--branch", "main", f.remote.as_posix(), build.as_posix())
    r.g(build, "fetch", "-q", "origin", f.branches[1])
    res["base"] = r.g(build, "rev-parse", "HEAD").stdout.strip()
    r.g(build, "checkout", res["tip2"], "--", "app/core.py")
    res["build"] = build
    res["regions2"] = r.scratch / "readers-freed-regions2"
    res["regions2"].write_bytes(b"app/core.py\tbeta\n")
    return res


ENTRY_PATHS = {"HACK-001": "app/consts.py#LIMITS:item:a", "HACK-002": "app/consts.py", "HACK-003": "app/consts.py#LIMITS",
               "HACK-004": "app/consts.py#OTHER, app/consts.py#use"}


def scene_entries(r):
    """HACK-001 holds one entry of the list LIMITS; HACK-002 asks for the whole file and is refused; then the Paths the
    way out offers, and LIMITS itself."""
    f = board(r, "readers-entries", ENTRY_PATHS, 3, files={"app/consts.py": CONSTS})
    res = {"f": f}
    res["c1"] = claim(r, f, 0, "HACK-001", now=1000000)
    res["r2"] = claim(r, f, 1, "HACK-002", now=1000010)
    res["c3"] = claim(r, f, 1, "HACK-003", now=1000020)
    res["c4"] = claim(r, f, 2, "HACK-004", now=1000030)
    return res


AMEND_PATHS = {"HACK-001": "src/one.txt, src/two.txt, notes.md, app/core.py"}


def scene_amend(r):
    """HACK-001 changes src/one.txt, src/two.txt, a line of notes.md in no region and alpha of app/core.py; handed in,
    rejected, then amended: src/two.txt removed, notes.md narrowed to its block, app/core.py to alpha and beta."""
    f = board(r, "readers-amend", AMEND_PATHS, 1, files={"src/one.txt": "one\n", "src/two.txt": "two\n"})
    judge(f)
    res = {"f": f}
    res["c1"] = claim(r, f, 0, "HACK-001", now=1000000)
    notes = (f.worktrees[0] / "notes.md").read_text(encoding="utf-8").replace("The end.", "The very end.")
    tip = commit(r, f, 0, {"src/one.txt": "ONE\n", "src/two.txt": "TWO\n", "notes.md": notes, "app/core.py": ALPHA}, "Implement HACK-001")
    res["done1"] = done(r, f, 0, "HACK-001", 1000010)
    res["narrowed"] = f.show("claims/HACK-001.md")
    approve(f, "HACK-001", tip, verdict="reject", now=1000020)
    res["amend"] = plan(r, f, plan_task("HACK-001", "src/one.txt, notes.md#block:intro, app/core.py#alpha, app/core.py#beta"),
                        "--amend", now=1000030)
    res["claim"] = f.show("claims/HACK-001.md")
    res["task"] = f.show("tasks/HACK-001.md")
    return res


SCENES = {"freed": scene_freed, "entries": scene_entries, "amend": scene_amend}


# ---------------------------------------------------------------- tests

def each_gate_reader_can_fail(r):
    res = scene("freed")
    expect(res["done1"].returncode == 0 and field(res["rec1"], "Holds") == "app/core.py#alpha, src/one.txt",
           "HACK-001 holds what it changed: %s / %s" % (both(res["done1"])[-1500:], res["rec1"]))
    expect(res["c2"].returncode == 0, "HACK-002 claims beta, which the hand-in freed: %s" % both(res["c2"])[-1500:])
    args = ("HACK-002", res["build"].as_posix(), res["base"], res["regions2"].as_posix())
    real = reader(r, res, "gate", False, *args)
    expect(real == "OK", "the gate lets HACK-002 delete beta, which HACK-001 no longer holds: %s" % real)
    back = reader(r, res, "gate", True, *args)
    expect(back.startswith("REFUSED: ") and "deletes or renames app/core.py#beta, which HACK-001 (agent-1) holds" in back,
           "with the reader put back the gate refuses it (the case differs): %s" % back)
    real = reader(r, res, "genlib", False, "HACK-002", PAGE)
    expect(real == "OK", "a generated file HACK-001 named but did not change is not held: %s" % real)
    back = reader(r, res, "genlib", True, "HACK-002", PAGE)
    expect(back.startswith("REFUSED: Generated file %s" % PAGE) and "HACK-001, a live claim, holds it" in back,
           "with the reader put back it goes to the human (the case differs): %s" % back)
    held = reader(r, res, "genlib", False, "HACK-002", "app/core.py")
    expect(held.startswith("REFUSED: ") and "HACK-001" in held, "a file HACK-001 still holds stays refused: %s" % held)
    return "region gate and generated files: OK on the engine, REFUSED with the reader put back"


def the_hand_in_reader_can_fail(r):
    res = scene("freed")
    expect(res["done2"].returncode == 0, "uak done of HACK-002, which deleted the beta HACK-001 freed: %s" % both(res["done2"])[-2000:])
    expect("which HACK-001" not in both(res["done2"]), "nothing of HACK-001 in the hand-in: %s" % both(res["done2"])[-2000:])
    args = ("HACK-002", res["f"].worktrees[1].as_posix(), res["tip2"], res["regions2"].as_posix())
    real = reader(r, res, "hand-in", False, *args)
    expect(real == "OK", "the hand-in's region check alone: %s" % real)
    back = reader(r, res, "hand-in", True, *args)
    expect(back.startswith("REFUSED: CONFLICT: HACK-002 changes lines outside its regions") and
           "deletes or renames app/core.py#beta, which HACK-001 (agent-1) holds" in back,
           "with the reader put back the hand-in is refused (the case differs): %s" % back)
    return "done passes; REFUSED with the reader put back"


def waits(out):
    return [l for l in both(out).splitlines() if l.startswith("WAIT ")]


def a_plan_does_not_wait_for_what_was_freed(r):
    res = scene("freed")
    w = waits(res["check"])
    expect(not [l for l in w if l.startswith("WAIT src/two.txt")], "no wait for src/two.txt, which HACK-001 freed: %s" % both(res["check"])[-2500:])
    expect([l for l in w if l.startswith("WAIT src/one.txt") and "HACK-001" in l and "HACK-021" in l],
           "src/one.txt, which HACK-001 holds, still waits: %s" % both(res["check"])[-2500:])
    held = both(res["amend_held"])
    expect(res["amend_held"].returncode == 3 and "The new Paths of HACK-003 overlap HACK-001" in held,
           "an amend into what HACK-001 holds is refused: %s" % held[-1500:])
    expect(res["amend_freed"].returncode == 0, "an amend into what HACK-001 freed passes: %s" % both(res["amend_freed"])[-1500:])
    expect(field(res["rec3"], "Paths") == "src/three.txt, src/two.txt", "and HACK-003 holds it: %s" % res["rec3"])
    return "no WAIT and no refusal for the freed file; both kept for the held one"


def the_way_out_knows_entries(r):
    res = scene("entries")
    expect(res["c1"].returncode == 0, "HACK-001 claims one entry: %s" % both(res["c1"])[-1500:])
    text = both(res["r2"])
    expect(res["r2"].returncode == 3 and "CONFLICT: HACK-002 overlaps HACK-001 (agent-1)" in text, "the whole file waits: %s" % text[-2000:])
    expect("Paths of HACK-002 that would not wait for HACK-001: app/consts.py#OTHER, app/consts.py#use (" in text,
           "the way out offers OTHER and use, not LIMITS: %s" % text[-2000:])
    expect(res["c3"].returncode == 3 and "HACK-001" in both(res["c3"]), "LIMITS waits for the holder of its entry: %s" % both(res["c3"])[-1500:])
    expect(res["c4"].returncode == 0, "the Paths offered claim: %s" % both(res["c4"])[-1500:])
    return "offered OTHER and use; LIMITS refused, the offer claimed"


def an_amend_after_narrowing_updates_what_is_held(r):
    res = scene("amend")
    expect(res["done1"].returncode == 0 and field(res["narrowed"], "Holds") == "app/core.py#alpha, notes.md, src/one.txt, src/two.txt",
           "narrowed at the hand-in: %s / %s" % (both(res["done1"])[-1500:], res["narrowed"]))
    expect(res["amend"].returncode == 0, "the amend of the rejected task: %s" % both(res["amend"])[-1500:])
    want = "app/core.py#alpha, notes.md#block:intro, src/one.txt"
    for name in ("claim", "task"):
        expect(field(res[name], "Holds") == want, "the %s holds no removed path and no more than its Paths: %s" % (name, res[name]))
        expect(field(res[name], "Held") == field(res["narrowed"], "Held"), "Held, what it held before the hand-in, stays: %s" % res[name])
    return "Holds: " + want


TESTS = [each_gate_reader_can_fail, the_hand_in_reader_can_fail, a_plan_does_not_wait_for_what_was_freed, the_way_out_knows_entries,
         an_amend_after_narrowing_updates_what_is_held]
NEEDS = {"each_gate_reader_can_fail": ["freed"], "the_hand_in_reader_can_fail": ["freed"], "a_plan_does_not_wait_for_what_was_freed": ["freed"],
         "the_way_out_knows_entries": ["entries"], "an_amend_after_narrowing_updates_what_is_held": ["amend"]}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--case")
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--jobs", type=int, default=3)
    args = parser.parse_args()
    tests = [t for t in TESTS if not args.case or t.__name__ == args.case]
    scenes = sorted({s for t in tests for s in NEEDS[t.__name__]})
    tmp = tempfile.mkdtemp(prefix="uak-claim-narrow-readers-")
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
    print("CLAIM_NARROW_READERS_RESULT %s passed=%d failed=%d" % ("PASS" if passed == len(results) else "FAIL", passed, len(results) - passed))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
