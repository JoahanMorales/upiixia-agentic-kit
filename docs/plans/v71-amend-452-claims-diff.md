# v7.1 amend: UAK-452 holds the two functions of claims_diff.py that compare the trees, and one new function

The old-against-new comparison of the claims tree cannot be equal once the tick writes a message and its receipt.

## UAK-452 · A task nobody is finishing is offered to a free agent first, and the human hears of it once

- **Type:** feature
- **Priority:** P0
- **Estimate:** 5 h
- **Depends on:** -
- **Paths:** kit/.uak/bin/uak-coordination#coord_tick_mutate,#coord_next,#new:coord_abandoned_scan, scripts/claims_diff.py#normalize,#compare, kit/.uak/docs/WHY.md#new:row:UAK-452, kit/.uak/tests/test_abandoned_task_offered.py, kit/.uak/tests/timings/test_abandoned_task_offered.txt
- **Reads:** kit/.uak/bin/lib/claim.sh#release_mutate,#task_stalled, kit/.uak/bin/lib/messages.sh#msg_append,#msg_away
- **Test-First:** yes
- **Acceptance:**
  - what was seen (2026-12-16, main 2f26f717b): the tick writes a `REQUIRES_RECOVERY` receipt for an expired CLAIMED lease and nothing else (uak-coordination:226-231); a REVIEW claim is skipped (line 228), so a rejected task whose owner left is never noticed; `next` says "LEASE EXPIRED" only to a session that is on that task (line 735). In the largest project two P0 tasks were never merged: one rejected and then its lease expired at 00:22 and sat CLAIMED for 10 h, one rejected three times whose owner's machine wrote `away`; a P1 that depended on the first waited 14 h. In another project 4 claims had expired leases at the freeze
  - after: a task is abandoned when (a) its CLAIMED lease expired, or (b) it is REVIEW, its last verdict is a reject, and its owner wrote `away` or was not seen for `Stall-Seconds`
  - for each abandoned P0 or P1 task the tick sends one message to the humans (`human`, kind info: the ID, why, the owner, the command that takes it over) once per task and cause
  - `next` (`coord_next`) for an agent with no task of its own lists abandoned tasks before new work, at most three lines: `TAKE OVER ID (P0, lease expired 40 min ago, rejected: first line of the reject) · read status --task ID --summary, then release ID --expired --read-summary TOKEN`; case (b) names the human's `handover` line, since a REVIEW task's lease does not expire
  - nothing is released or deleted by the tick (as today)
  - the test: an expired P0 claim gives one human message and the TAKE OVER line to another agent; a second tick sends no second message; a P2 gives the line but no message; a REVIEW task with a reject and its owner away gives both; a REVIEW task with an approval gives neither
  - (amend 2026-12-16, asked by the author) `scripts/claims_diff.py` compares today's claims tree with the old engine's, and `test_claims_perf.old_and_new_engines_print_the_same_and_write_the_same_tree` runs it: the one message to the human and its once-only receipt are new state, so 8 of its 38 steps (those with an expired P0 claim) differ. The task holds `normalize` and `compare` of that script to leave out exactly what this task writes (the files `deadlines/abandoned-*`, the line of DECISIONS.md and the scheduler's `info` line of inbox/log.md that go with them, and the STATE.md change they cause), as UAK-208 and UAK-226 narrowed it; nothing else the comparison checks is relaxed, and a case shows that a different extra file still fails it. The scan for abandoned tasks, written twice in the tick and in `next`, becomes one new function `coord_abandoned_scan`
- **Tests:** an_expired_lease_is_offered_first, the_human_hears_once, a_rejected_task_whose_owner_left_counts, an_approved_task_is_not_abandoned, nothing_is_released_by_the_tick
- **Verify:** `python3 kit/.uak/tests/test_abandoned_task_offered.py`
- **Next step:** the lease loop of `coord_tick_mutate` in kit/.uak/bin/uak-coordination (it already finds expired claims)
