# v7.0 amend: UAK-306 follows one pinned engine line in test_parallel_serial.py

The test's self-check holds the engine's text `local c out` to break it; the task changes that line, so the pinned text changes with it.

## UAK-306 · Every `local` of done.sh and review-merge.sh has a first value

- **Type:** bug
- **Priority:** P2
- **Estimate:** 4 h
- **Depends on:** UAK-257, UAK-260, UAK-261, UAK-274, UAK-276, UAK-277, UAK-279, UAK-281, UAK-287, UAK-288, UAK-289, UAK-294, UAK-311
- **Paths:** kit/.uak/bin/lib/done.sh, kit/.uak/bin/lib/review-merge.sh, kit/.uak/tests/test_parallel_serial.py#MUTANTS, kit/.uak/tests/test_locals_done_merge.py, kit/.uak/tests/timings/test_locals_done_merge.txt
- **Reads:** kit/.uak/tests/test_memory_unset.py
- **Test-First:** yes
- **Acceptance:**
  - `mem_for_task` read an unset local ("out: unbound variable" in the next command, UAK-253), and its reviewer named places to look at, none confirmed, two of them here: `rm_train_ci` (review-merge.sh) and `ahead_commits_note` (done.sh) (2026-12-03). After: in both files every name a `local` declares has a value there (`local a= b=`; an array `=()`), unless it is in the test's allow-list with a reason (a name whose unset state is read on purpose, such as `IFS`, which `=` would empty)
  - the test counts the names declared with no value in the two files and fails above zero outside the allow-list; it runs `rm_train_ci` and `ahead_commits_note` under `set -u` on their empty-input path; the hand-in says, for each of the two, whether it failed before
  - no behaviour changes: the cases of every existing test of the two files pass unchanged
  - (amend 2026-12-06) `MUTANTS` of test_parallel_serial.py holds, as the text it breaks, two lines of `rm_region_check` with its `local c out`; that text follows the engine's line (`local c= out=`) in both strings of that one entry, and nothing else of that test changes
- **Tests:** done_and_merge_locals_have_values, the_two_named_places_survive_set_u
- **Verify:** `python3 kit/.uak/tests/test_locals_done_merge.py`
- **Next step:** `grep -nE '^[[:space:]]*local ' kit/.uak/bin/lib/done.sh kit/.uak/bin/lib/review-merge.sh`
