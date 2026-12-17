# v7.1 amend: UAK-441 holds one new block in `uak` that keeps the arguments as given

The retry-later line cannot name the command without it.

## UAK-441 · A write to claims says each attempt and stops cleanly before the harness's time limit, with the command to run again

- **Type:** bug
- **Priority:** P0
- **Estimate:** 4 h
- **Depends on:** -
- **Paths:** kit/.uak/bin/lib/tx.sh#transaction, kit/.uak/docs/CLI.md#new:row:UAK_TX_SECONDS, kit/.uak/docs/WHY.md#new:row:UAK-441, kit/.uak/tests/test_tx_time_budget.py, kit/.uak/tests/timings/test_tx_time_budget.txt, kit/.uak/bin/uak#new:block:given-args
- **Reads:** kit/.uak/bin/lib/core.sh, kit/.uak/bin/lib/review-merge.sh#rm_coord_update, kit/.uak/tests/test_hack.py
- **Test-First:** yes
- **Acceptance:**
  - what was seen (2026-12-16, main 2f26f717b): `sed -n 329,339p kit/.uak/bin/lib/tx.sh`: on a rejected push the loop prints `RETRY $CMD $ID | remote contention; refetch and revalidate`, sleeps a jittered 0.05 to 4 s and starts a fresh clone; it gives up only at `${UAK_MAX_ATTEMPTS:-30}` attempts (line 333), whatever the time spent. Nothing bounds the call's wall time. The autopsy's ledger rows of the largest project: 25 commands ended with exit 130 or 143 at 59, 119, 199, 299 and 301 s (the harnesses' limits), a `done` after 1,215 s and a merge "Process interrupted; needs revalidation"; 11 commands failed after 30 attempts and 650 to 2,559 s each, 16,912 s in all; one attempt on a Windows laptop cost 30 to 85 s
  - after: the loop reads a budget, `UAK_TX_SECONDS` (whole seconds; default 100 when `CLAUDECODE`, a Codex variable or `UAK_HARNESS` is set, else no budget); before a new attempt, when the time since the command began plus the last attempt's duration would pass the budget, it stops: nothing is pushed, the clone is removed, exit 75, and one line "RETRY-LATER $CMD $ID | N attempts in S s, the claims branch moved under each one; nothing was written. Run the same command again: bash .uak/bin/uak …" with the command as given (arguments quoted by `printf %q`, values cleaned by the one cleaner)
  - each RETRY line says the attempt number and the seconds spent: `RETRY claim HACK-001 | attempt 4, 37 s | remote contention; refetch and revalidate`
  - an attempt that started always finishes (the budget is read only between attempts), so a machine whose single attempt is longer than the budget still makes one attempt per call; `UAK_MAX_ATTEMPTS` keeps its meaning; a budget of 0 means none
  - the merge gate's own queue loop (`rm_coord_update`) is not changed here: the gate keeps its lease and renewer
  - the test runs two writers on a local bare remote where a stand-in pushes to claims after every fetch: with `UAK_TX_SECONDS=3` the writer stops with exit 75, the line and a command that, run again once the stand-in stops, succeeds; without a budget it ends at `UAK_MAX_ATTEMPTS` as before; the RETRY lines carry attempt and seconds
  - (amend 2026-12-16, asked by the author) the line that tells the person to run the same command again must carry the command as it was given, and by the time `transaction` runs `uak` has already shifted and rewritten its arguments (the status and next aliases, `merge --wait`, `land`, `extend`, the option loop); BASH_ARGV is empty without extdebug and macOS has no /proc. The task holds one new block of three lines in kit/.uak/bin/uak, `given-args`, that keeps the arguments as given before anything changes them; nothing else in that file changes
- **Tests:** a_budget_stops_between_attempts, nothing_is_written_when_it_stops, the_command_to_run_again_is_printed, retry_lines_say_attempt_and_seconds, no_budget_outside_a_harness
- **Verify:** `python3 kit/.uak/tests/test_tx_time_budget.py`
- **Next step:** `transaction` in kit/.uak/bin/lib/tx.sh, the block after `[ "${QUIET:-no}" = yes ] || say "RETRY …"`
