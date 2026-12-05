#!/usr/bin/env python3
"""UAK-277: the hint of the human queue names `land` where `land` works.

After MERGE_HUMAN the gate prints a HUMAN line (`rm_human_hint`). It sent the person to merge on the forge by hand and
run `integrate`: the three steps `uak land ID --reason "..."` (UAK-276) does in one. The hint now names land, and keeps
the manual way in one line, in the cases where land works for that task. Where land refuses (the pull request conflicts
with the base: the forge says so; the checks are not green; no approval of the head; no pull request on GitHub) the
hint is the one main printed, because a sentence shown to a person must be true in the state it is shown.

  merge_human_names_land              a task left out of a candidate (a file outside its Paths) and the members of a
                                      dropped candidate (no run of the required check): the hint names land with the
                                      task filled in; then land is run as the hint says, and it merges and records;
                                      a conflict with the base, or no checks to require: main's hint, never land, and land refuses it
  every_merge_human_hint_is_the_same  the two lines are the same for the left-out task and the dropped members (the
                                      task filled in), and every place of review-merge.sh that says MERGE_HUMAN prints
                                      the hint right after it (the single merge's, the train's)

Real Git, real `uak` and the `gh` stand-in of test_land.py on local bare remotes. Standard library only.
Run: python3 kit/.uak/tests/test_merge_human_names_land.py [--case NAME] [--package KIT]."""
import argparse
import re
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_land as tl  # noqa: E402
import test_merge_train as tmt  # noqa: E402
from test_hack import Failure, expect  # noqa: E402
from test_region_claims import both, field, rmtree  # noqa: E402

PACKAGE = Path(__file__).resolve().parents[2]
PR = tmt.GH_PR
# The line is a str whose % fills the task into its last %s as well (the sentence names it twice).
BY_HAND = type("Line", (str,), {"__mod__": lambda s, a: str.__mod__(s, a + (a[-1],))})(
    "HUMAN: by hand instead, merge %s on the forge, then record it: an agent runs bash .uak/bin/uak integrate %s when the merged commit has an approval; "
    'otherwise a human records it: UAK_HUMAN=NAME UAK_AGENT= bash .uak/bin/uak integrate %s --reason "…"')
OLD = type("Line", (str,), {"__mod__": lambda s, a: str.__mod__(s, a + (a[-1],))})(
    "HUMAN: review the reason; if the PR is fine, merge %s on the forge, then record it: an agent runs bash .uak/bin/uak integrate %s when the merged commit has an approval; "
    'otherwise a human records it: UAK_HUMAN=NAME UAK_AGENT= bash .uak/bin/uak integrate %s --reason "…"')
ONE = ('HUMAN: review the reason; if the PR is fine, one command merges it on the forge and records it: '
       'UAK_HUMAN=NAME bash .uak/bin/uak land %s --reason "…"')


def hint_of(out, task):
    """The lines that follow `MERGE_HUMAN task |` up to the next MERGE_/CONFLICT/TRAIN line."""
    lines = out.stdout.splitlines()
    at = [i for i, l in enumerate(lines) if l.startswith("MERGE_HUMAN %s | " % task)]
    expect(len(at) == 1, "MERGE_HUMAN %s said once: %s" % (task, both(out)))
    got = []
    for l in lines[at[0] + 1:]:
        if not l.startswith("HUMAN: "):
            break
        got.append(l)
    return got


def land_as_hinted(r, f, task, index, now):
    """Run exactly what the hint names: UAK_HUMAN=NAME bash .uak/bin/uak land TASK --reason TEXT, from the main checkout."""
    m = r.mock
    (m / "pr-branch").write_text(f.branches[index], encoding="utf-8")
    (m / "pr-title").write_text("%s: Fixture verificable" % task, encoding="utf-8")
    (m / "remote").write_text(f.remote.as_posix(), encoding="utf-8")
    (m / "pr-body").write_text("The work of %s.\n" % task, encoding="utf-8")
    for n in ("calls", "pr-merged"):
        if (m / n).exists():
            (m / n).unlink()
    return r.run([r.bash, ".uak/bin/uak", "land", task, "--reason", tl.REASON], cwd=f.clones[0], allowed=None, timeout=400,
                 env={"UAK_AGENT": "", "UAK_HUMAN": "boss", "UAK_NOW": str(now), "UAK_REMOTE": "origin"})


def tip_green(r, f, index):
    tip = r.g(f.worktrees[index], "rev-parse", "HEAD").stdout.strip()
    (r.mock / ("checks-" + tip)).write_text("build|completed|success\n", encoding="utf-8")
    return tip


def train_scene(r):
    """Three tasks on the forge, Merge-Engine ci: HACK-002 carries a file outside its Paths (left out of the candidate of
    HACK-001 and HACK-003); then the candidate's required check never appears (a final answer: it is dropped)."""
    f = tmt.board(r, "human-land", 3, project=tmt.CI_PROJECT, forge=True)
    f.pr = PR
    tmt.ship_all(r, f, order=["HACK-002", "HACK-003"],
                 files={"HACK-002": {tmt.FILES["HACK-002"]: "ready-HACK-002\n", "src/outside.txt": "not in its Paths\n"}})
    for i in range(3):
        tip_green(r, f, i)
    first = tmt.merge(r, f, 0, "HACK-001", now=1003000)
    expect(first.returncode == 3 and "MERGE_HUMAN HACK-002 | " in first.stdout, "HACK-002 is left out: " + both(first))
    cand = field(tmt.show(r, f, "queue/train.md"), "Candidate")
    expect(cand, "a candidate waits for the forge: " + both(first))
    (r.mock / ("checks-" + cand)).write_text("other|completed|success\n", encoding="utf-8")
    dropped = tmt.merge(r, f, 0, "HACK-001", now=1003100)
    expect(dropped.returncode == 3 and "MERGE_HUMAN HACK-001 | " in dropped.stdout and "MERGE_HUMAN HACK-003 | " in dropped.stdout,
           "the candidate is dropped, its members go to the human: " + both(dropped))
    return f, first, dropped


def merge_human_names_land(r):
    f, first, dropped = train_scene(r)
    # A task left out of a candidate, and the members of a dropped one: land is named, the task filled in, the manual way
    # kept in one line.
    expect(hint_of(first, "HACK-002") == [ONE % "HACK-002", BY_HAND % (PR, "HACK-002")], "left out: %s" % hint_of(first, "HACK-002"))
    for t in ("HACK-001", "HACK-003"):
        expect(hint_of(dropped, t) == [ONE % t, BY_HAND % (PR, t)], "dropped %s: %s" % (t, hint_of(dropped, t)))
    # And the command the hint names does what it says, for the left-out task and for a member of the dropped candidate.
    main0 = tmt.main_of(r, f)
    out = land_as_hinted(r, f, "HACK-002", 1, 1003200)
    expect(out.returncode == 0 and tmt.state(r, f, "HACK-002") == "INTEGRATED", "land HACK-002: " + both(out))
    expect(tmt.main_of(r, f) != main0 and len(tl.merge_calls(r)) == 1, "one merge on the forge: " + both(out))
    out = land_as_hinted(r, f, "HACK-001", 0, 1003300)
    expect(out.returncode == 0 and tmt.state(r, f, "HACK-001") == "INTEGRATED", "land HACK-001: " + both(out))

    # A conflict with the base: the forge says so, land refuses, so the hint is main's, with no land in it.
    c = tmt.board(r, "human-conflict", 2, project=tl.LAND_PROJECT, forge=True)
    c.pr = PR
    tmt.ship(r, c, 0, "HACK-001", 1000100, approve_now=1000200)
    out = tmt.merge(r, c, 0, "HACK-001", now=1000300)
    expect(out.returncode == 0, "HACK-001 lands: " + both(out))
    out = tmt.uak(r, c, 1, "claim", "HACK-002", "--branch", c.branches[1], "--worktree", c.worktrees[1].as_posix(), "--next", "Go", now=1000400)
    expect(out.returncode == 0, both(out))
    wt = c.worktrees[1]
    tmt.write(wt, tmt.FILES["HACK-002"], "ready-HACK-002\n")
    tmt.write(wt, tmt.FILES["HACK-001"], "HACK-002 was here\n")
    r.g(wt, "add", "-A", "src")
    r.g(wt, "commit", "-q", "-m", "Implement HACK-002")
    r.g(wt, "push", "-q", "origin", c.branches[1])
    tip = r.g(wt, "rev-parse", "HEAD").stdout.strip()
    out = tmt.uak(r, c, 1, "done", "HACK-002", "--pr", PR, "--evidence", "Fixture acceptance", now=1000410)
    expect(out.returncode == 0, "done: " + both(out))
    tmt.approve(c, "HACK-002", tip, now=1000420)
    (r.mock / ("checks-" + tip)).write_text("build|completed|success\n", encoding="utf-8")
    out = tmt.merge(r, c, 1, "HACK-002", now=1000500)
    expect(out.returncode == 3 and "MERGE_HUMAN HACK-002 | Conflict with current base" in out.stdout, "the conflict goes to the human: " + both(out))
    expect(hint_of(out, "HACK-002")[:1] == [OLD % (PR, "HACK-002")] and "land" not in " ".join(hint_of(out, "HACK-002")),
           "main's hint, never land: %s" % hint_of(out, "HACK-002"))
    (r.mock / "pr-mergeable").write_text("false", encoding="utf-8")
    (r.mock / "pr-mstate").write_text("dirty", encoding="utf-8")
    main1 = tmt.main_of(r, c)
    out = land_as_hinted(r, c, "HACK-002", 1, 1000600)
    expect(out.returncode != 0 and "conflicts with" in both(out) and not tl.merge_calls(r) and tmt.main_of(r, c) == main1
           and tmt.state(r, c, "HACK-002") == "REVIEW", "land refuses the conflict, nothing changed: " + both(out))

    # No checks to require (Merge-Engine human, no Merge-Engine-Checks, no branch protection): land refuses with "needs the
    # checks to require" whatever the reason, so the hint is main's single line, with no land in it (the first review: the
    # land line was printed for "New file outside Paths" and land, run as printed, refused).
    n = tmt.board(r, "human-nochecks", 1, project=tmt.TRAIN_PROJECT, forge=True)
    n.pr = PR
    for name in ("pr-mergeable", "pr-mstate"):  # the conflict above is over: this pull request merges clean
        (r.mock / name).unlink()
    tmt.ship(r, n, 0, "HACK-001", 1000100, files={tmt.FILES["HACK-001"]: "x\n", "src/outside.txt": "o\n"}, approve_now=1000200)
    tip_green(r, n, 0)
    out = tmt.merge(r, n, 0, "HACK-001", now=1000300)
    expect(out.returncode == 3 and "MERGE_HUMAN HACK-001 | New file outside Paths" in out.stdout, "left out for a new file: " + both(out))
    expect(hint_of(out, "HACK-001") == [OLD % (PR, "HACK-001")] and "land" not in " ".join(hint_of(out, "HACK-001")),
           "no required checks: main's single line, no land: %s" % hint_of(out, "HACK-001"))
    out = land_as_hinted(r, n, "HACK-001", 0, 1000400)
    expect(out.returncode != 0 and "needs the checks to require" in both(out) and not tl.merge_calls(r)
           and tmt.state(r, n, "HACK-001") == "REVIEW", "land refuses without required checks, as the single line says: " + both(out))
    return "left out and dropped: land named and run (merged, recorded); conflict and no required checks: main's hint, land refuses"


def every_merge_human_hint_is_the_same(r):
    f, first, dropped = train_scene(r)
    a = [l.replace("HACK-002", "ID") for l in hint_of(first, "HACK-002")]
    b = [l.replace("HACK-001", "ID") for l in hint_of(dropped, "HACK-001")]
    c = [l.replace("HACK-003", "ID") for l in hint_of(dropped, "HACK-003")]
    expect(a == b == c and len(a) == 2, "the same two lines for a task left out and for the dropped members: %s %s %s" % (a, b, c))
    # Every place that says MERGE_HUMAN prints the hint with it (the three of a single merge, the train's two).
    src = (PACKAGE / ".uak/bin/lib/review-merge.sh").read_text(encoding="utf-8").splitlines()
    places = [l for l in src if 'say "MERGE_HUMAN ' in l]
    expect(len(places) >= 5, "the places that say MERGE_HUMAN: %d" % len(places))
    # The one place without a hint is the precheck of a merge ($RM_REASON: no approval, a task not in REVIEW, ...): main
    # printed none there, and land refuses those states, so it stays without one.
    bare = [l for l in places if "rm_human_hint" not in l]
    expect(len(bare) == 1 and 'say "MERGE_HUMAN $ID | $RM_REASON"; return 3' in bare[0], "only the precheck has no hint: %s" % bare)
    expect(len(re.findall(r"^rm_human_hint\(\)", "\n".join(src), re.M)) == 1, "one hint function")
    return "left out, dropped: the same two lines; %d places say MERGE_HUMAN with the hint" % (len(places) - len(bare))


CASES = [merge_human_names_land, every_merge_human_hint_is_the_same]


def main():
    global PACKAGE
    parser = argparse.ArgumentParser()
    parser.add_argument("--case", action="append")
    parser.add_argument("--package", type=Path, default=PACKAGE)
    args = parser.parse_args()
    PACKAGE = tl.PACKAGE = tmt.PACKAGE = args.package.resolve()
    failed = 0
    for case in CASES:
        if args.case and case.__name__ not in args.case:
            continue
        scratch = Path(tempfile.mkdtemp(prefix="uak-human-land-"))
        t0 = time.monotonic()
        try:
            said = case(tl.runner(scratch))
            print("PASS %s (%.0fs): %s" % (case.__name__, time.monotonic() - t0, said), flush=True)
        except Failure as e:
            failed += 1
            print("FAIL %s (%.0fs): %s" % (case.__name__, time.monotonic() - t0, str(e)[:6000]), flush=True)
        finally:
            rmtree(scratch)
    print("HUMAN_LAND_RESULT %s failed=%d" % ("PASS" if failed == 0 else "FAIL", failed))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
