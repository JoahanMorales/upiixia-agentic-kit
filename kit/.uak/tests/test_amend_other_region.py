#!/usr/bin/env python3
"""UAK-401: plan --amend compares regions of one file after both tasks narrowed their claims.
Run the real commands against a disposable local bare remote and read the published Paths there."""
import argparse
import tempfile
import time
from pathlib import Path

from test_amend_after_narrow import amend, claims_tip, hand_in
from test_hack import Runner, expect, resolve_binary
from test_region_claims import board, both, field, rmtree
from test_review_merge import approve, judge

SOURCE = "def a():\n    return 1\n\n\ndef b():\n    return 2\n\n\ndef c():\n    return 3\n"
KEEP = "app/f.py#a"


def rejected_task(r, name):
    f = board(r, name, {"HACK-001": KEEP + ", src/one.txt", "HACK-002": "app/f.py#b, src/two.txt"}, 2,
              files={"app/f.py": SOURCE})
    judge(f)
    tip = hand_in(r, f, 0, "HACK-001", {"app/f.py": SOURCE.replace("return 1", "return 11")}, 1000000)
    hand_in(r, f, 1, "HACK-002", {"app/f.py": SOURCE.replace("return 2", "return 22")}, 1000020)
    for task, held in (("HACK-001", KEEP), ("HACK-002", "app/f.py#b")):
        claim = f.show("claims/%s.md" % task)
        expect(field(claim, "Narrowed") and field(claim, "Holds") == held,
               "%s must narrow to %s at hand-in: %s" % (task, held, claim))
    approve(f, "HACK-001", tip, verdict="reject", now=1000050)
    return f


def an_amend_beside_another_region_passes(r):
    f = rejected_task(r, "amend-beside")
    # Keeping #a alone skips the overlap check in plan.sh. Adding the free #c makes it compare
    # two regions of app/f.py and makes a stale Paths value fail the readback.
    requested = KEEP + ", app/f.py#c"
    out = amend(r, f, ("HACK-001", requested))
    expect(out.returncode == 0 and "OK plan" in both(out), "keeping #a and adding #c: %s" % both(out)[-1500:])
    for path in ("claims/HACK-001.md", "tasks/HACK-001.md"):
        record = f.show(path)
        expect(field(record, "State") == "CLAIMED" and field(record, "Paths") == requested,
               "%s must be CLAIMED with exactly %s: %s" % (path, requested, record))
    expect(field(f.show("claims/HACK-002.md"), "Holds") == "app/f.py#b", "HACK-002 lost #b")
    return "published Paths: " + requested


def an_amend_onto_a_held_region_is_refused(r):
    f = rejected_task(r, "amend-onto")
    before = claims_tip(r, f)
    out = amend(r, f, ("HACK-001", KEEP + ", app/f.py#b"))
    expect(out.returncode == 3 and "The new Paths of HACK-001 overlap HACK-002" in both(out),
           "adding #b must name its holder: rc %d %s" % (out.returncode, both(out)[-1500:]))
    expect(claims_tip(r, f) == before, "the refused amend changed the claims branch")
    return "HACK-002 named, claims unchanged"


TESTS = [an_amend_beside_another_region_passes, an_amend_onto_a_held_region_is_refused]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append", choices=[test.__name__ for test in TESTS])
    args = parser.parse_args()
    failed = 0
    tmp = tempfile.mkdtemp(prefix="uak-amend-region-")
    try:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        for test in TESTS:
            if args.case and test.__name__ not in args.case:
                continue
            started = time.monotonic()
            try:
                note = test(runner)
                print("PASS %s (%s, %.2fs)" % (test.__name__, note, time.monotonic() - started), flush=True)
            except Exception as exc:  # noqa: BLE001
                failed += 1
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:2500]), flush=True)
    finally:
        rmtree(tmp)
    print("AMEND_OTHER_REGION_RESULT %s failed=%d" % ("FAIL" if failed else "PASS", failed))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
