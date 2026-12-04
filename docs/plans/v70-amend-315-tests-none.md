# v7.0 amend: UAK-315's Tests line is exactly none

The earlier amend wrote a sentence after `none new` on the Tests line, and `uak done` reads everything on that line as test names. The line is now the single word the hand-in check accepts; the sentence moved to the body.

## UAK-315 · Two slow test files fit under the 300 s bound of a re-run again

- **Type:** improvement
- **Priority:** P1
- **Estimate:** 2 h
- **Depends on:** UAK-291
- **Paths:** kit/.uak/tests/test_agents_lock_race.py#twelve_launches_keep_the_cap,#main, kit/.uak/tests/timings/test_agents_lock_race.txt, kit/.uak/tests/test_merge_wait.py, kit/.uak/tests/timings/test_merge_wait.txt
- **Reads:** scripts/ci_select.py, scripts/ci_timings.py, scripts/kit_lint.py
- **Test-First:** no (the cases exist and pass; the task makes them cheaper on the slow systems and proves it with a CI run)
- **Acceptance:**
  - what was seen (2026-12-03 and 04): test_agents_lock_race.py took 462 s on Windows (its timing line says `windows 515`) and `twelve_launches_keep_the_cap` reached 76 of the 80 looks there; test_merge_wait.py says `ci 323` (macOS 258.2 s on run 47259086670). A file over 300 s is not run again when it fails (scripts/ci_select.py, "not run again: … takes N s"), so one slow runner fails the job with no second try
  - after: each file's measured time is under 240 s on every system of a CI run, so its timing line (max × 1.25) is under 300 s: by fewer rounds on the slow system with the reason in the case's note (as `twelve_launches_without_an_exclusive_mkdir` does on Windows), or a cheaper set-up, never by deleting a case or an assertion; a case that does not run on a system prints a counted SKIP with its reason. The hand-in names the CI run measured and `scripts/ci_timings.py --run N` agrees with both timing files
  - `twelve_launches_keep_the_cap` says in its note the most looks seen and fails at the bound as today; on Windows it keeps at least 8 rounds
  - what must not change: every case of both files still runs on Linux; the assertions are the same lines; `lock_function` of the lock test is UAK-291's, and the measure is taken after UAK-291 lands, because its cases then go through lib/lock.sh
- **Tests:** none
- **Verify:** `python3 kit/.uak/tests/test_agents_lock_race.py && python3 kit/.uak/tests/test_merge_wait.py && python3 scripts/kit_lint.py`
- **Next step:** `rounds = 20` in `twelve_launches_keep_the_cap`; `WINDOWS_SET` and `CASES` of test_merge_wait.py

No test is new. The cases this task keeps true already exist on main and the hand-in shows each still red under its mutation: `twelve_launches_keep_the_cap`, `twelve_launches_without_an_exclusive_mkdir`, `merge_wait_lands_when_the_forge_turns_green`, `merge_wait_stops_at_the_train_bound`, `a_stale_candidate_ends_as_the_next_merge_does`.
