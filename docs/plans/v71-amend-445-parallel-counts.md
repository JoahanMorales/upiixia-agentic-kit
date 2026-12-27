# v7.1 amend: UAK-445, the parallel test counts the pushes too

CI found a second test of main that holds the old number.

## UAK-445 · A merge that finds the queue free takes it and the lock in one claims commit

- **Type:** feature
- **Priority:** P1
- **Estimate:** 4 h
- **Depends on:** -
- **Paths:** kit/.uak/bin/lib/review-merge.sh#merge_run_gate,#rm_coord_mutate, kit/.uak/tests/test_merge_one_commit_less.py, kit/.uak/tests/timings/test_merge_one_commit_less.txt, kit/.uak/tests/test_merge_train.py, kit/.uak/tests/test_parallel_serial.py
- **Reads:** kit/.uak/bin/lib/review-merge.sh#rm_coord_update,#merge_tick_lock, kit/.uak/tests/test_land.py
- **Test-First:** yes
- **Acceptance:**
  - what was seen (2026-12-16, main 2f26f717b): `merge_run_gate` calls `rm_coord_update enqueue` (review-merge.sh:2964) and then `rm_coord_update lock` (line 2972), two claims commits, before the gate and the atomic `finalize`. The largest project's claims history: 270 `merge` commits for 83 merges and 10 train runs
  - after: `enqueue` with no other entry WAITING or holding the lock writes the queue entry and the lock in the same commit (a new action `enqueue_lock` of `rm_coord_mutate`); with another entry in the queue it enqueues as today and the lock is taken later as today
  - the lock's rules (lease, expiry, its own earlier lock taken back) are those of `lock`; the finalize push stays atomic with the base
  - this task touches the gate's library: the merge goes to the human
  - the test: a merge on an empty queue makes two claims commits (enqueue-and-lock, finalize) where it made three; with a WAITING entry of another task it makes three as before; an interrupted merge's own lock is taken back as before
  - decided 2026-12-23: `test_merge_train.py` counts the pushes of a merge on a free queue, and this task makes them 2 instead of 3. Only those three numbers change (`approved_tasks_land_in_one_candidate` 3 to 2, `a_killed_merge_leaves_nothing_between` at least 3 to at least 2, `one_task_is_merged_as_today` 3 to 2) with the words that say them; no other check of that file changes, and a person allows it first
  - test_parallel_serial.py counts the pushes of a merge as well: its number goes from 3 to 2, the message of its self-check from "fourth" to "third", and the comments with them. The self-check still kills a kit that splits the last push between the base and the claims
- **Tests:** an_empty_queue_takes_the_lock_with_the_entry, a_busy_queue_enqueues_as_before, an_own_old_lock_is_taken_back
- **Verify:** `python3 kit/.uak/tests/test_merge_one_commit_less.py && python3 kit/.uak/tests/test_land.py`
- **Next step:** `merge_run_gate` in kit/.uak/bin/lib/review-merge.sh, the two calls at the enqueue
