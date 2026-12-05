#!/usr/bin/env python3
"""UAK-316: the second half of UAK-260's truth table. test_integrate_outside_truth.py took 314 s on Windows and 293 s on
macOS (run 47314924359, 2026-12-04) against the 300 s a file may take to be run again, so the cases moved here as they were,
and the boards with them:
  - verdicts_and_first_words_are_unchanged: the nine rows of TABLE (the table stays in the other file: test_integrate_truthful
    reads it from there), run on every system as before;
  - the_named_and_other_boards_agree_with_the_engine: the boards of NAMED and OTHER (Linux all of them, macOS one of each,
    Windows none: named_other_boards) against NAMED_ENGINE and OTHER_ENGINE, and the guard over what they printed; the lines
    of this case are the lines the protocol case of test_integrate_outside_truth.py had for them, and the pool is the one that
    file built them in;
  - the_two_files_cover_every_row: the tables are IMPORTED from the other file, never copied, and this case checks that the
    boards the two files run are every board of MATRIX_ENGINE, NAMED_ENGINE and OTHER_ENGINE on Linux (the other systems run
    the subsets that file's comments say), so a row added to a table that no board reaches is not silently run by neither.
Real Git, a local bare remote; the fixtures of test_integrate_outside."""
import argparse
import concurrent.futures
import os
import sys
import tempfile
import threading
import time
from pathlib import Path

import test_integrate_outside_truth as truth
from test_hack import Runner, expect, resolve_binary
from test_integrate_outside_truth import (MATRIX_ENGINE, NAMED_BOARDS, NAMED_ENGINE, OTHER_BOARDS, OTHER_ENGINE, TABLE, matrix_boards,
                                          named_board_cells, named_other_boards, other_board_cells, record, refusal)

_NAMED_OTHER_LOCK = threading.Lock()
_NAMED_SEEN, _OTHER_SEEN = {}, {}


def engine_named_other(r):
    """The engine's answer in every cell of the NAMED and OTHER boards this system runs, built once per run in one pool:
    ({cell: (code, output)} of NAMED, the same of OTHER)."""
    with _NAMED_OTHER_LOCK:
        if not _NAMED_SEEN and not _OTHER_SEEN:
            named, other = named_other_boards()
            boards = [(_NAMED_SEEN, named_board_cells, b) for b in named] + [(_OTHER_SEEN, other_board_cells, b) for b in other]
            with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
                for (into, _, _), seen in zip(boards, pool.map(lambda b: b[1](r, *b[2]), boards)):
                    into.update(seen)
        return _NAMED_SEEN, _OTHER_SEEN


def verdicts_and_first_words_are_unchanged(r):
    def one(row):
        label, run, recorded, first = row
        f, out = run(r)
        text = out.stdout + out.stderr
        # A task never claimed whose integrate was refused has no record (nor, with no claim at all, a claims branch).
        rec = record(f, "HACK-001") if "claims" in r.g(f.remote, "branch", "--list", "claims").stdout else ""
        if recorded:
            ok = out.returncode == 0 and "State: INTEGRATED" in rec
        else:
            ok = out.returncode == 3 and "State: INTEGRATED" not in rec and refusal(text).startswith(first)
        return label, ok, "rc %d %s" % (out.returncode, text[-500:])
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(one, TABLE))
    bad = ["%s: %s" % (label, info) for label, ok, info in results if not ok]
    expect(not bad, "a verdict or first words changed:\n" + "\n".join(bad))
    return "%d cases as before" % len(TABLE)


def the_named_and_other_boards_agree_with_the_engine(r):
    engine_named_other(r)
    for name, table, got, boards in zip(("NAMED_ENGINE", "OTHER_ENGINE"), (NAMED_ENGINE, OTHER_ENGINE), (_NAMED_SEEN, _OTHER_SEEN), named_other_boards()):
        want = {cell for cell in table if cell[:2] in boards}
        expect(set(got) == want, "%s: cells built %d of %d" % (name, len(got), len(want)))
        bad = ["%s: %s, the engine %s\n    %s" % (" ".join(cell), table[cell], got[cell][0], got[cell][1][-300:].replace("\n", " | "))
               for cell in sorted(want) if got[cell][0] != table[cell]]
        expect(not bad, "%d of %d cells differ from %s:\n%s" % (len(bad), len(table), name, "\n".join(bad[:30])))
    bad = [g for g in truth._GUARD if g]
    expect(not bad, "\n".join(bad))
    return "the engine agrees with the %d + %d cells run" % (len(_NAMED_SEEN), len(_OTHER_SEEN))


def the_two_files_cover_every_row(r):
    """Every row of every table is run, on Linux, by exactly one of the two files, and each system runs its declared
    subset of that (Windows no NAMED or OTHER board, macOS one of each, as the other file says)."""
    ours = {"verdicts_and_first_words_are_unchanged", "the_named_and_other_boards_agree_with_the_engine",
            "the_two_files_cover_every_row"}
    theirs = {t.__name__ for t in truth.TESTS}
    expect(ours == {t.__name__ for t in TESTS} and not ours & theirs and len(TESTS) == 3 and len(truth.TESTS) == 2,
           "each case is in one file: %s | %s" % (sorted(ours), sorted(theirs)))
    expect(theirs == {"the_refusal_prints_the_humans_whole_command", "protocol_matches_the_engine_for_review_without_approval"},
           "the cases that stayed: %s" % sorted(theirs))
    expect(len(TABLE) == 9, "TABLE is the table of the other file, imported, with its %d rows" % len(TABLE))
    boards = {"MATRIX_ENGINE": ({c[:2] for c in MATRIX_ENGINE}, {(m, s) for m in truth.MODES for s in truth.STATES}, set(matrix_boards())),
              "NAMED_ENGINE": ({c[:2] for c in NAMED_ENGINE}, set(NAMED_BOARDS), set(named_other_boards()[0])),
              "OTHER_ENGINE": ({c[:2] for c in OTHER_ENGINE}, set(OTHER_BOARDS), set(named_other_boards()[1]))}
    for name, (of_table, linux, here) in boards.items():
        expect(of_table == linux, "%s: its rows name boards %s, Linux runs %s: a row no board reaches runs in neither file"
               % (name, sorted(of_table - linux), sorted(linux - of_table)))
        expect(here <= linux and (here or os.name == "nt"), "%s: this system runs %s of %s" % (name, sorted(here), sorted(linux)))
    cells = sum(len([c for c in table if c[:2] in here]) for table, here in
                ((MATRIX_ENGINE, boards["MATRIX_ENGINE"][2]), (NAMED_ENGINE, boards["NAMED_ENGINE"][2]), (OTHER_ENGINE, boards["OTHER_ENGINE"][2])))
    if os.name != "nt" and sys.platform != "darwin":
        expect(cells == len(MATRIX_ENGINE) + len(NAMED_ENGINE) + len(OTHER_ENGINE), "Linux runs every cell: %d" % cells)
    return "the boards of the two files reach %d of %d cells here (%d + %d + %d in the tables)" % (
        cells, len(MATRIX_ENGINE) + len(NAMED_ENGINE) + len(OTHER_ENGINE), len(MATRIX_ENGINE), len(NAMED_ENGINE), len(OTHER_ENGINE))


TESTS = [verdicts_and_first_words_are_unchanged, the_named_and_other_boards_agree_with_the_engine, the_two_files_cover_every_row]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="uak-integrate-rows-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))

        def one(test):
            started = time.monotonic()
            try:
                note = test(runner)
                return test.__name__, True, "%s, %.2fs" % (note, time.monotonic() - started)
            except Exception as exc:  # noqa: BLE001
                return test.__name__, False, str(exc)[:6000]
        selected = [t for t in TESTS if not args.case or t.__name__ in args.case]
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(one, selected))
    for name, ok, info in results:
        print(("PASS " if ok else "FAIL ") + name + " (" + info + ")")
    passed = sum(1 for _, ok, _ in results if ok)
    print("INTEGRATE_OUTSIDE_ROWS_RESULT %s passed=%d failed=%d" % ("PASS" if passed == len(results) else "FAIL", passed, len(results) - passed))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
