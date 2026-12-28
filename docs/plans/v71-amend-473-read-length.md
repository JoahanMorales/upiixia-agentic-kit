# v7.1 amend: UAK-473 also holds the test of UAK-485 that its change meets

Why: UAK-485 gave the guard a clock (a limit of 4 s and its own sentence), so most of what UAK-473 asked for is met. Measured on the guard of train 10 (2026-12-26): what is left is a machine whose `awk` is slow, and the steps where nobody looks at the clock.

## UAK-473 · A command the guard waits too long for is refused before the hook is cut, also when it is short

- **Type:** bug
- **Priority:** P0
- **Estimate:** 3 h
- **Depends on:** UAK-485, UAK-494, UAK-468
- **Paths:** kit/.uak/bin/guard#check_bash,#guard_rules,#guard_rule_environment_dump,#norm_cmd, kit/.uak/bin/lib/guard_credential_paths.sh, kit/.uak/docs/WHY.md#new:row:UAK-473, kit/.uak/tests/test_guard_read_bound.py, kit/.uak/tests/test_guard_read_length.py, kit/.uak/tests/timings/test_guard_read_bound.txt
- **Reads:** kit/.uak/settings/settings.sprint.json, kit/.uak/settings/settings.marathon.json, kit/.codex/hooks.json, kit/.cursor/hooks.json, kit/.gemini/settings.json, kit/.uak/tests/test_v592.py, kit/.uak/tests/test_guard_read_length.py
- **Test-First:** yes
- **Acceptance:**
  - What was seen (2026-12-26, the guard with UAK-485, a stand-in `awk` first on `PATH` that sleeps and then runs the real one): with 4 s a call, `git commit -m "~/a b c"` is allowed after 8.1 s, a here-document of 300 lines (5.4 KB) is refused only after 12.1 s, and 100 of those commits (2.7 KB) have no answer in 20 s. The hook that runs the guard is cut at 5 s, and a cut hook lets the command run with no rule read. Cause: no clock for a command of up to 1,000 characters, and none looked at right after each `awk` that `check_bash` waits for, between two rules of `guard_rules`, or in the loops of `guard_rule_environment_dump`.
  - After: the clock of UAK-485 (its limit of 4 s and its sentence, both unchanged) is looked at for a command of any length, right after each process the guard waits for while it reads a command, between two rules, and at every turn of the loops of `guard_rule_environment_dump` and of guard_credential_paths.sh. With the stand-in of 4 s the three commands above are refused with that sentence, each before a second `awk` starts.
  - A look at the clock is one arithmetic test, with no process: `ls -la src`, `git status` and a here-document of 300 lines cost as many processes as before the task (the test counts them), and 20 ordinary commands answer byte for byte as before, as Linux reads them and with `UAK_TEST_SHORT=0`.
  - The test reads the timeout of the five hook files and fails when the limit is not under the smallest of them. No variable raises the limit.
  - What must not change: every verdict and sentence of a command read in time; `guard prompt` and `guard agent` are not bounded here.
  - Not promised, and said in the row of WHY.md: one single process that takes longer than the hook's 5 s is still cut by the harness.
  - In test_guard_read_length.py one row changes, as this task asks: `ls` padded to 1,000 characters with 4 s gone is refused, where it was allowed; and the case that takes the machine's speed from one long step sets the new looks aside in its copy of the guard, with no threshold changed.
  - Left for the last guard task, and said in the row of WHY.md: gr_words, runs_code and guard_rule_credential_paths start two or three programs with no look between them.
- **Tests:** the_limit_is_under_every_hook_timeout, a_slow_awk_is_refused_after_its_first_call, a_quick_command_costs_no_process_more, ordinary_commands_answer_as_before
- **Verify:** `python3 kit/.uak/tests/test_guard_read_bound.py && python3 kit/.uak/tests/test_v592.py && python3 kit/.uak/tests/test_guard_rule_functions.py`
- **Next step:** the function `fits` in kit/.uak/bin/guard and its callers; every `awk` that check_bash and norm_cmd wait for
