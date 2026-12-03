# v7.0 follow-ups 2 amend: UAK-244 fixes the one test whose fault is the test

## UAK-244 · A test of the lessons stops turning the main branch red by chance

- **Type:** test
- **Priority:** P1
- **Estimate:** 2 h
- **Depends on:** None
- **Paths:** kit/.uak/tests/test_lessons_loop.py#claim_is_not_slower, kit/.uak/tests/timings/test_lessons_loop.txt
- **Reads:** kit/.uak/bin/guard, kit/.uak/bin/lib/claim.sh, kit/.uak/tests/test_v57_tools.py, kit/.uak/tests/test_hook_session_start_clones.py
- **Test-First:** no (the case is red only by chance; the hand-in shows it under load before and after)
- **Acceptance:**
  - the task named three tests; the author looked for the cause of each first (2026-12-03) and two of them are not faults of a test. `subagent_cap_holds_under_parallel_launches` failed with 8 launches allowed and 4 reservations kept (run 46928023905): a race in `agents_lock` of the guard when it breaks a stale lock, which is the kit's code and another task. The Windows death with exit code 2304 inside test_hook_session_start_clones.py (run 46819668173) is a SIGKILL as MSYS reports it, sent by nothing the test's kill guard saw: its cause was not found and nothing is changed for it. The hand-in records both with their evidence
  - `claim_is_not_slower` held a claim with ten lessons to 300 ms more than a claim with none (CI run 46699812648: 451 ms on a busy shard): a bound on wall time measures the machine. It holds the ratio of the two best times of the same run instead, and the count of processes, which is the proof, stays as it is; the case is skipped on no system
  - shown with six busy loops beside it: the case alone three times before the change and three times after, each from a clean copy of the code (the hand-in gives the six result lines); three greens after
  - existing lines of the test change: a human allows them, with the diff
- **Tests:** none
- **Verify:** `python3 kit/.uak/tests/test_lessons_loop.py`
- **Next step:** `claim_is_not_slower` in kit/.uak/tests/test_lessons_loop.py
