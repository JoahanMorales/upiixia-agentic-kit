# v7.0: the gate's own smoke must pass under its own load

The first task sent to the merge train (UAK-238, 2026-12-02) never reached it: the gate runs the suite first, four shards at
once, and one case of the train's own test fails there, twice out of two (`.git/uak-out/gate-UAK-238-smoke-*.log`:
`checks/cutrows/red`, then `status/exit1/green`, both `secs=1 faulted=`). Alone on an idle machine the same case passes (86 s).
Until it passes under the gate's load, every merge of this repository ends at the human.

## UAK-239 · The forge-fault table does not depend on a one-second bound

- **Type:** test
- **Priority:** P1
- **Estimate:** 2 h
- **Depends on:** UAK-228
- **Paths:** kit/.uak/tests/test_merge_train.py#a_forge_answer_cut_short_is_unread, kit/.uak/tests/test_merge_train.py#CI_HARNESS, kit/.uak/tests/timings/test_merge_train.txt
- **Reads:** kit/.uak/bin/lib/github.sh, kit/.uak/bin/lib/review-merge.sh
- **Test-First:** no (the case is red only under load; the hand-in shows it red before and green after under the same load)
- **Acceptance:**
  - `a_forge_answer_cut_short_is_unread` runs its whole table with `UAK_FORGE_READ_SECONDS=1`. Only the mode `hang` needs a short bound; in every other cell a read that comes BEFORE the faulted one (or the faulted one itself) is stopped at one second when the machine is busy, the fake `gh` never writes `faulted`, and the cell fails with `the read was reached`. After the change, a short bound is used only where the cell is about the bound (`hang`), and every other cell runs with a bound a loaded machine does not reach; a `hang` cell whose earlier reads may be slow must not fail for that either (its sleep and its bound are set so that only the faulted read can run out)
  - shown under load, on the code before and after: with six busy loops running beside it (one per core), the case alone (`--case a_forge_answer_cut_short_is_unread`) three times in a row: red at least once before the change, green three times after. The hand-in gives the commands and the six result lines
  - the table keeps every cell (130) and every assertion; no cell is dropped or made weaker, and the full merges at the end are unchanged unless they carry the same one-second bound (then the same rule)
  - any other place of the file where a bound of one or two seconds can fail a case that is not about the bound is listed in the hand-in (found by reading, not fixed here unless it is in the Paths)
  - the case is not slower than today by more than 20 s on an idle machine
- **Tests:** a_forge_answer_cut_short_is_unread
- **Verify:** `python3 kit/.uak/tests/test_merge_train.py --case a_forge_answer_cut_short_is_unread`
- **Next step:** the `r.run(… env={"UAK_FORGE_READ_SECONDS": "1", "FAULT_SLEEP": "5"} …)` line of the case and the loop over the cells in `CI_HARNESS`; `gh_read` in kit/.uak/bin/lib/github.sh (how the bound stops a call)
