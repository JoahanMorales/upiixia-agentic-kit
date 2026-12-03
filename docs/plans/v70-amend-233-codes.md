# v7.0 follow-ups amend: UAK-233 holds the row and the function of its two codes

## UAK-233 · A free agent is offered the task it can start on work that is in review

- **Type:** feature
- **Priority:** P1
- **Estimate:** 8 h
- **Depends on:** UAK-227
- **Paths:** kit/.uak/bin/lib/status.sh#next_ahead,#status_ahead, kit/.uak/bin/uak-coordination#coord_next, kit/.uak/bin/lib/done.sh#integrate_mutate,#ahead_commits_note,#done_ahead_gate, kit/.uak/bin/lib/claim.sh#claim_ahead_check,#ahead_target, kit/.uak/docs/CLI.md#row:dependency-pending,#new:row:ahead-base, kit/.uak/docs/WHY.md, kit/.uak/tests/test_claim_ahead_next.py, kit/.uak/tests/timings/test_claim_ahead_next.txt
- **Reads:** kit/.uak/bin/lib/claim.sh, kit/.uak/bin/wt
- **Acceptance:**
  - `uak next` for a free agent still says "waits on X (REVIEW)" for a task that could start now on X; only `uak status --task` says it can. The agent that does not ask never learns it, and the 89 hours UAK-227 was built for are still waited. `uak next` offers it, after the tasks that wait for nothing, with the command that starts it (`bash .uak/bin/wt new ID`) and the cost in one line: it is redone if X changes. With `Ahead-Depth: 0` nothing is offered
  - `uak integrate ID` records a task as INTEGRATED while a task it depends on is still in REVIEW, without a word about it (the code reached the base by hand, outside the gate). It still records it, since the code is in the base, and the record and the output name each dependency that is not INTEGRATED
  - sentences that say more than was checked are made true: a value of `Ahead-Depth` too large for the shell is refused as too large, not as "is 0"; after the dependency's history was rewritten, its old commits are called rejected, not "reviewed as X"; `Ahead-Result` does not say "0 redos" when a new hand-in of the dependency was never taken in, and `uak done` asks for it first; `uak status` prints the task's real tip in the command it suggests, not the word `TIP`
  - the two new refusals of UAK-227 have their own row of result codes, and the incident (89 hours waited for a dependency that was only in review, read from the metrics of 2026-12-01) is in `kit/.uak/docs/WHY.md`
  - the two refusals get their codes back (`ahead-base`, `ahead-depth`) with one new row of result codes, and the depth refusals are told apart where they are made, in `ahead_target`: both were outside the Paths (the author, 2026-12-03)
- **Tests:** next_offers_a_task_ahead, depth_zero_offers_nothing, integrate_names_an_open_dependency, a_huge_depth_is_refused_as_too_large, a_rewritten_dependency_is_called_rejected, done_asks_for_the_pending_take_in
- **Verify:** `python3 kit/.uak/tests/test_claim_ahead_next.py && python3 kit/.uak/tests/test_claim_ahead.py`
- **Next step:** `next_ahead` in kit/.uak/bin/lib/status.sh and `coord_next` in kit/.uak/bin/uak-coordination (what a free agent is told); `integrate_mutate` and `ahead_commits_note` in kit/.uak/bin/lib/done.sh; `claim_ahead_check` in kit/.uak/bin/lib/claim.sh (the depth)
