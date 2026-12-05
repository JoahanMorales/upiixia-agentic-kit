# v7.0 hardening: three things the reviews of 2026-12-04 left open

Three tasks, short on purpose. Each closes something a review or the CI of this round showed and no open task holds.
Paths are by region; every function named starts at column 0 on origin/main, except `commit_text`, which UAK-248 adds
(approved, waiting for its merge).

## UAK-321 · The Windows tests that time out stop failing other people's pull requests

- **Type:** bug
- **Priority:** P0
- **Estimate:** 3 h
- **Depends on:** -
- **Paths:** kit/.uak/tests/test_dashboard_profiles.py, kit/.uak/tests/test_setup_prepare.py, kit/.uak/tests/test_dashboard_ask.py, kit/.uak/tests/test_merge_commit_field.py, kit/.uak/tests/timings/test_dashboard_profiles.txt, kit/.uak/tests/timings/test_setup_prepare.txt, kit/.uak/tests/timings/test_dashboard_ask.txt, kit/.uak/tests/timings/test_merge_commit_field.txt
- **Reads:** kit/.uak/tests/test_hack.py, scripts/ci_timings.py
- **Test-First:** no
- **Acceptance:**
  - what was seen (CI of 2026-12-04, Windows only): `live_url_link_is_shown_when_set` (test_dashboard_profiles), `schedule_form_writes_freeze_epoch` (test_setup_prepare) and a case of test_dashboard_ask end in `TimeoutError: timed out`, twice in a row, in at least six runs of branches that do not touch them; `first_naming_commit_wins_in_a_long_history` and `forge_subject_found_in_long_history` (test_merge_commit_field) pass 240 s on `uak integrate` in two runs of main
  - after: the cause of each is named from the job logs (a server that is asked before it listens, a fixed wait, a history larger than the case needs) and removed in the test: a wait asks until the server answers within a stated bound, and the long history is as long as the case needs and no longer. No case is deleted, skipped or given a longer bound without a measurement that says why
  - what must not change: every assertion of the four files; on Linux and macOS each file takes no longer than today
  - proof: each of the four files passes on Windows in three CI runs of the task's branch in a row; the timing files carry the measured values
- **Tests:** none
- **Verify:** `python3 kit/.uak/tests/test_dashboard_profiles.py && python3 kit/.uak/tests/test_setup_prepare.py && python3 kit/.uak/tests/test_dashboard_ask.py && python3 kit/.uak/tests/test_merge_commit_field.py`
- **Next step:** the failing lines of jobs 145312445670 (run 47408640665) and of run 47399773602's `windows (4)` and `windows (15)`

## UAK-322 · The guard reads the commit and the pull request command as the shell does

- **Type:** bug
- **Priority:** P0
- **Estimate:** 2 h
- **Depends on:** UAK-248, UAK-295
- **Paths:** kit/.uak/bin/guard#check_bash,#commit_text, kit/.uak/tests/test_guard_ai_trailer_words.py, kit/.uak/tests/timings/test_guard_ai_trailer_words.txt
- **Reads:** kit/.uak/tests/test_guard_ai_trailer.py
- **Test-First:** yes
- **Acceptance:**
  - what was seen (review of UAK-248): the check for an AI line looks for `git commit` and `gh pr create` in the raw command, so a command word written with empty quotes or a backslash inside it (the words git, commit, gh, pr, create, edit) is not read and the AI line passes; the rest of the guard already reads those words as the shell does. A pull request body has no second check. A command over 2 MiB is allowed with no line
  - after: the check decides on the command words as the shell reads them (quotes and backslashes removed), for every form UAK-248's test refuses; a command too long to read is refused with one line that says so and what to do
  - what must not change: every case of test_guard_ai_trailer.py; an honest command that only mentions the words is allowed; the time bounds of UAK-248
- **Tests:** a_quoted_or_escaped_command_word_is_still_read, a_command_too_long_to_read_is_refused_with_a_line, honest_commands_still_pass
- **Verify:** `python3 kit/.uak/tests/test_guard_ai_trailer_words.py && python3 kit/.uak/tests/test_guard_ai_trailer.py`
- **Next step:** where `check_bash` decides that the command is a commit or a pull request, before it calls `commit_text`

## UAK-323 · No gate reason carries text from outside as it came

- **Type:** bug
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** UAK-261, UAK-311
- **Paths:** kit/.uak/bin/lib/review-merge.sh#rm_gate_scope,#rm_genlib_scope,#rm_genlib_guard,#rm_generated_check,#rm_ci_commit,#rm_region_check,#new:rm_reason_text, kit/.uak/tests/test_gate_reasons_outside_text.py, kit/.uak/tests/timings/test_gate_reasons_outside_text.txt
- **Reads:** kit/.uak/bin/lib/review-merge.sh#rm_gate_log, kit/.uak/tests/test_gate_reasons_way_out.py
- **Test-First:** yes
- **Acceptance:**
  - what was seen (UAK-261, round 4): `rm_gate_log` cleans a copied log line, but these reasons still put text an agent controls into the reason as it came: a file name (`rm_gate_scope`, `rm_genlib_scope`, `rm_genlib_guard`, `rm_generated_check`), a check's name (`rm_ci_commit`) and a table's row key (`rm_region_check`). A name that spells one plain kit command between two backticks is shown whole on the human's card
  - after: one function, `rm_reason_text`, cleans each such text the way `rm_gate_log` cleans a line (backticks to quotes, control bytes to a space, the log note's opening neutralised), and each of the six functions passes its outside text through it
  - what must not change: for a name with none of those characters every reason is byte for byte main's; the cases of test_gate_reasons_way_out.py
- **Tests:** a_file_name_with_a_backtick_pair_marks_nothing, a_check_name_with_a_backtick_pair_marks_nothing, an_ordinary_name_gives_mains_reason
- **Verify:** `python3 kit/.uak/tests/test_gate_reasons_outside_text.py && python3 kit/.uak/tests/test_gate_reasons_way_out.py`
- **Next step:** each `RM_REASON=` of the six functions that holds a variable read from the candidate

## Left for later

- `uak skill remove` for the skills the installer places itself (UAK-269 keeps only external skills out): the line that places them is outside every region of `install.sh`, a file the gate sends to the human.
- `rm_regenerate`'s file names: UAK-311 holds that function and rewrites it.
