## UAK-213 · A generated page that matches its parts does not send a task to the human

- **Type:** feature
- **Priority:** P0
- **Estimate:** 6 h
- **Depends on:** UAK-212
- **Paths:** kit/.uak/bin/lib/review-merge.sh, kit/.uak/bin/lib/done.sh, kit/.uak/docs/WHY.md#new:row:UAK-213, kit/.uak/tests/test_generated_scope.py, kit/.uak/tests/timings/test_generated_scope.txt
- **Acceptance:**
  - a file the base's `PROJECT.md` declares `Generated:` is not "a file outside Paths" for `uak merge` when the gate itself proves its content: on the merge result, the file is byte for byte what its command produces (`rm_generated_check`, which already runs), and every file the task changed besides it is inside the task's Paths. This holds also when the generated file lives under `.uak/bin/lib/` (today `dash.html` and `setup.html`). Why: on 2026-11-29 the four tasks that changed the dashboard (UAK-166, UAK-163, UAK-211, UAK-212) were each built, reviewed and approved, and each was sent to the human with "Edits a file outside Paths: kit/.uak/bin/lib/dash.html (Paths of UAK-006)"; the person merged four pull requests adding no check, and the plans say "the generated page is not in the Paths"
  - nothing else is released: a generated file whose content differs from its command's output, whose command fails, moves HEAD or changes other files, a file listed twice, a deletion, and every other file of `.uak/bin/lib/` go to the human as today; the command that is run is the BASE's line, never the branch's; a task that changes the generator or the `Generated:` lines goes to the human
  - `uak done` stops warning "SCOPE? Files outside the Paths" for a generated file that matches its command, and still warns for every other file
  - the record of the merge names the generated files that were accepted this way
- **Tests:** a_generated_page_under_lib_lands_without_a_human, a_page_that_differs_from_its_parts_is_refused, a_changed_generator_goes_to_the_human, another_lib_file_still_goes_to_the_human, done_does_not_warn_for_a_matching_page, the_record_names_the_generated_files
- **Verify:** `python3 kit/.uak/tests/test_generated_scope.py && python3 kit/.uak/tests/test_generated_conflict.py && python3 kit/.uak/tests/test_gate_scope.py && python3 kit/.uak/tests/test_merge_engine_policy.py`
- **Next step:** the scope pass of `uak merge` in kit/.uak/bin/lib/review-merge.sh (search "Generated: files (UAK-148)": a generated path that is a shared resource of the human is not released, and `/.uak/bin/lib/` is one; `shared_kind`), `rm_generated_check` and `rm_generated_conflict` in the same file; the `SCOPE?` hint in kit/.uak/bin/lib/done.sh; the gate's library is the human's file, so this merge goes to the human

## UAK-214 · The test of the killed setup server does not fail when the child is already gone

- **Type:** fix
- **Priority:** P1
- **Estimate:** 2 h
- **Depends on:** UAK-212
- **Paths:** kit/.uak/tests/test_setup_processes.py, kit/.uak/tests/timings/test_setup_processes.txt
- **Acceptance:**
  - `no_child_survives_sigkill_on_linux` no longer fails with `ProcessLookupError` when the child ends between the check and the signal of its clean-up; the assertion it makes (the child dies with a server killed by SIGKILL) stays as strict as today. Why: run 46332870612 of main (2026-11-30, the merge of UAK-211) failed only with "FAIL no_child_survives_sigkill_on_linux: ProcessLookupError: [Errno 3] No such process"; the next run of main, with the same code, passed; main was red for an hour and nobody could merge
  - the cause is found and written in the hand-in, not guessed: which call raised (the clean-up after the assertion, `Wizard.stop`, or another), shown by reading the traceback of that run or by reproducing it; every other clean-up of the file that signals a process by number is checked for the same race
  - the file passes 20 times in a row on Linux, and the count is in the hand-in
- **Tests:** a_child_that_already_ended_is_not_an_error
- **Verify:** `python3 kit/.uak/tests/test_setup_processes.py`
- **Next step:** `no_child_survives_sigkill_on_linux`, `alive` and `Wizard.stop` in kit/.uak/tests/test_setup_processes.py; the log of job 141566549710

## UAK-215 · The deployment check keeps its bounds when the server or the disk misbehaves

- **Type:** fix
- **Priority:** P1
- **Estimate:** 4 h
- **Depends on:** UAK-212
- **Paths:** kit/.uak/bin/lib/dash.py, kit/.uak/docs/SECURITY.md, kit/.uak/tests/test_dashboard_live.py, kit/.uak/tests/timings/test_dashboard_live.txt
- **Acceptance:**
  - a server that sends the bytes of the TLS handshake one by one does not leave a thread or a socket behind after the 3 s bound: the connection is closed whatever state it is in, and a test with a local server counts the threads and the open sockets before and after. Why: the review of UAK-212 (2026-11-30) showed that the bound is kept but the worker can outlive it, because the socket that is closed is not the one the handshake uses; one thread per minute for as long as the watcher runs
  - when the answers cannot be written beside the page (a full disk, a read-only directory), the watcher still asks at most once a minute: the time of the last request is kept in memory for the run, and the page says the answers could not be kept
  - `SECURITY.md` says what is true about the forge's token: the kit passes none itself, and the forge's tool uses the one of the person's environment, if there is one
  - nothing else of UAK-212 changes: only `https`, no redirect followed, no credentials, the body not read
- **Tests:** a_trickled_handshake_leaves_no_thread, a_failed_write_keeps_the_once_a_minute_rule, the_page_says_the_answers_were_not_kept
- **Verify:** `python3 kit/.uak/tests/test_dashboard_live.py`
- **Next step:** `probe`, `http_answer` and `deploy_refresh` in kit/.uak/bin/lib/dash.py; the section "What the dashboard asks outside this machine" of kit/.uak/docs/SECURITY.md

## UAK-216 · An empty component says what to do, and a component that ticks keeps the focus

- **Type:** fix
- **Priority:** P2
- **Estimate:** 5 h
- **Depends on:** UAK-215
- **Paths:** pages/dash/js-17-widgets.js, pages/dash/js-20-countdown.js, pages/dash/js-21-live.js, pages/dash/css-widgets.css, pages/dash/js-01-prelude.js, kit/.uak/tests/test_dashboard_layout.py, kit/.uak/tests/test_dashboard_countdown.py, kit/.uak/tests/timings/test_dashboard_layout.txt, kit/.uak/tests/timings/test_dashboard_countdown.txt
- **Acceptance:**
  - a component with nothing to show still takes one row, and that row has two parts: what is missing in plain words, and the command or the line of `PROJECT.md` that fixes it, in the mono type, selectable. Why: the design critic of UAK-212 (2026-11-30): the empty states are "a lone centred sentence", and the person has to look for the command elsewhere
  - the Countdown changes only the text of its numbers on each second; it does not rebuild its card, so a focused element or an open hover inside it stays. Why: the review of UAK-211 found that the card is emptied and redrawn every second
  - the small Countdown, once frozen, says it in at most two lines at 1280 and at 390, in English and in Spanish; in the large size at 390 the rows do not touch their dividers and the last row does not touch the bar under it
  - Cost per task reads an estimate written in minutes or in days as well as in hours; an estimate it cannot read is shown as not readable, never as zero
  - screenshots of each change at 1280 and 390, light and dark, are in `.uak-shots/UAK-216/` with the design critic's `VERDICT: SHIP` for the task's commit, and the human sees them before the review; the page is changed through its parts and regenerated with `python3 scripts/gen_pages.py`
- **Tests:** an_empty_component_gives_the_fix, the_countdown_keeps_the_focus_while_it_ticks, the_frozen_hint_takes_two_lines, cost_reads_minutes_and_days, an_unreadable_estimate_is_not_zero
- **Verify:** `python3 kit/.uak/tests/test_dashboard_layout.py && python3 kit/.uak/tests/test_dashboard_countdown.py && python3 kit/.uak/tests/test_dashboard_live.py`
- **Next step:** `tileBody` in pages/dash/js-17-widgets.js (the `why` of an empty component is one text); the tick at the end of pages/dash/js-20-countdown.js; the model of Cost per task in pages/dash/js-17-widgets.js
