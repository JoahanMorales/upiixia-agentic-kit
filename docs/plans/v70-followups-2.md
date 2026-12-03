# v7.0 follow-ups, second round: what the reviews of UAK-233..239 found

Six tasks. The first is a hole in the parallel engine (two tasks hold one region and nobody is told); the last two change
only tests, so the gate can land them by itself, both in one candidate of the merge train (the case with more than one task
has not run on this repository yet). Left for later, with their reason, at the end.

## UAK-240 · An amend does not give back a region another task took

- **Type:** bug
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** UAK-236
- **Paths:** kit/.uak/bin/lib/plan.sh#plan_amend_mutate, kit/.uak/tests/test_amend_after_narrow.py, kit/.uak/tests/timings/test_amend_after_narrow.txt
- **Reads:** kit/.uak/bin/lib/done.sh, kit/.uak/bin/lib/claim.sh, kit/.uak/tests/test_claim_narrow_readers.py
- **Test-First:** yes
- **Acceptance:**
  - reproduced by the reviewer of UAK-236 (2026-12-03): HACK-001 holds `alpha`, `beta` and a file, changes only `alpha` and hands in, so its reserve narrows; HACK-002 claims `beta`; HACK-001 is rejected; an amend of HACK-001 that keeps its Paths (only Verify changes) checks nothing, because it compares the new Paths with the OLD Paths and finds nothing added, and moves the task to CLAIMED, where its whole Paths count again: both tasks hold `beta` and no command says so. After the change an amend checks, against every other live task, each entry of the new Paths that the task did not hold at the moment of the amend (what `held_paths` gives for its own claim), not only what the Paths gained
  - such an amend is refused before anything is written, naming the entry, the task that holds it and its owner, and the two ways out (drop the entry from the Paths, or wait for that task); the task stays in REVIEW with its reject, its record unchanged
  - an amend that drops the lost entry passes, and after it `uak status --task` of both tasks shows no entry held twice
  - a task that was never narrowed, and a narrowed task that lost nothing, amend exactly as today (the cases of test_plan_amend_overlap.py and test_claim_narrow_readers.py still pass unchanged)
  - two tasks amended in one file are still judged with their NEW Paths, whatever their order
  - the rewrite of `Holds` at an amend keeps, of an old entry and a new one that overlap, the one inside the other: no test fails today when the new one is always kept (the same review). A case covers it: old `f.py#a` with new `f.py`, and old `LIMITS:item:a` with new `LIMITS`
- **Tests:** an_amend_does_not_take_back_what_another_task_took, an_amend_that_drops_the_lost_entry_passes, a_task_that_lost_nothing_amends_as_before, the_entry_inside_the_other_is_kept
- **Verify:** `python3 kit/.uak/tests/test_amend_after_narrow.py && python3 kit/.uak/tests/test_plan_amend_overlap.py`
- **Next step:** the subshell of `plan_amend_mutate` in kit/.uak/bin/lib/plan.sh that builds `paths-added`; `held_paths_var` and `held_lost` in kit/.uak/bin/lib/done.sh (what a narrowed, rejected task holds)

## UAK-241 · A region name holds no character that cannot be seen

- **Type:** bug
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** UAK-234
- **Paths:** kit/.uak/bin/lib/backlog.sh#normalize_paths, kit/.uak/bin/lib/metrics.py#reserve, kit/.uak/tests/test_region_name_bytes.py, kit/.uak/tests/timings/test_region_name_bytes.txt
- **Reads:** kit/.uak/bin/lib/regions.py, kit/.uak/tests/test_region_names.py, kit/.uak/tests/test_plan_check.py
- **Test-First:** yes
- **Acceptance:**
  - since UAK-234 every byte beyond ASCII counts as a letter of a region name, so `x.py#new:a<U+200B>b` and `x.py#new:ab` are two reserves that look the same on the screen (the reviewer of UAK-234, 2026-12-03). A name that holds U+200B, U+200C, U+200D, U+2060, U+FEFF, U+00A0, any other blank Python's `isspace()` knows, a control character, or bytes that are not UTF-8, is refused with the entry, the code point (or the byte) and where it is in the name
  - a name that is only combining marks, or starts with one, is refused the same way
  - composed and decomposed forms (`ñ` as one code point, `n` + U+0303) are two names because the file's bytes decide; they are still accepted, and when a plan holds both forms of one name in one file, `plan --check` says so in one line (a note, not a refusal)
  - the answers are the same in the caller's locale and under `LC_ALL=C`, on Linux, macOS and Windows (the test runs both)
  - `reserve()` in metrics.py reads Paths with its own copy of the rule: it refuses and accepts the same entries as `normalize_paths` for the table of this test and of test_region_names.py (one table, both readers)
  - the partial case of `plan --check` lost its only example with UAK-234 (an entry whose one part cannot be written is offered without that part and the JSON lists it under `refused`): a case of this file builds it with a name the kit still refuses
  - every Paths value of docs/plans and of the live tasks of this repository reads as before (the hand-in says how many were compared)
- **Tests:** an_invisible_character_is_refused, a_name_of_combining_marks_is_refused, both_forms_of_a_name_are_said, metrics_reads_names_as_the_claim_does, a_part_left_out_is_listed
- **Verify:** `python3 kit/.uak/tests/test_region_name_bytes.py && python3 kit/.uak/tests/test_region_names.py`
- **Next step:** the awk of `normalize_paths` in kit/.uak/bin/lib/backlog.sh that classifies the bytes of a name; `reserve` in kit/.uak/bin/lib/metrics.py

## UAK-242 · The sentences of the dashboard card are true in the same tab

- **Type:** bug
- **Priority:** P2
- **Estimate:** 2 h
- **Depends on:** UAK-237
- **Paths:** kit/.uak/bin/lib/setup.py#SetupServer.ask_discard,#SetupServer.ask_apply, pages/setup/js-10-dash-ask.js, kit/.uak/bin/lib/workspace.js, kit/.uak/tests/test_dashboard_ask_pages.py, kit/.uak/tests/timings/test_dashboard_ask_pages.txt
- **Reads:** kit/.uak/bin/lib/dash.py, kit/.uak/tests/test_dashboard_ask.py
- **Test-First:** yes
- **Acceptance:**
  - a Discard pressed in the SAME page while its own Apply runs is told the change is being applied "from another page" (the reviewer of UAK-237, 2026-12-03, from the code). While the page's own Apply is in flight its Discard cannot be pressed, and the server's sentence no longer says where the Apply came from when it cannot know: it says the change is being applied (or was applied), which is true in both cases
  - "`--undo` takes back each change that was applied" is said in three sentences about the undo of the dashboard's layout (read in kit/.uak/bin/dash and `ui_undo`), and that command takes back the last action each time it runs: the sentences say what one run does and that it is run again for the one before
  - the reset `if phase != "applying"` in `ask_discard` cannot be reached since UAK-237, and `dash.ui_undo_all = None` in the racing test does nothing: both go
  - English and Spanish say the same; the screens of the changed states are captured by the test under `UAK_SHOTS`
- **Tests:** a_discard_cannot_be_pressed_during_its_own_apply, the_undo_sentence_says_what_one_run_does
- **Verify:** `python3 kit/.uak/tests/test_dashboard_ask_pages.py && python3 kit/.uak/tests/test_dashboard_ask.py`
- **Next step:** `askLeave` and the Apply handler in pages/setup/js-10-dash-ask.js; `ask_discard` in kit/.uak/bin/lib/setup.py; `ui_undo` in kit/.uak/bin/lib/dash.py (what one run takes back)

## UAK-243 · The offer of a task ahead can be read by a program, and its row cites a measure that exists

- **Type:** improvement
- **Priority:** P2
- **Estimate:** 2 h
- **Depends on:** UAK-233
- **Paths:** kit/.uak/bin/uak-coordination#coord_next, kit/.uak/bin/lib/done.sh#integrate_mutate, kit/.uak/docs/WHY.md, kit/.uak/tests/test_claim_ahead_next.py, kit/.uak/tests/timings/test_claim_ahead_next.txt
- **Reads:** kit/.uak/bin/lib/status.sh, kit/.uak/bin/lib/claim.sh, kit/.uak/tests/test_claim_ahead.py
- **Test-First:** yes
- **Acceptance:**
  - `uak next --json` answers an offer ahead with code `ok` and nothing but the text to tell it from a plain offer (the reviewer of UAK-233, 2026-12-03): the JSON carries the task, the dependency it stands on and that it is ahead, in fields a program reads
  - a task whose Priority is not P0, P1 or P2 is never offered ahead, and nothing says why: either it is offered after those, or `uak next` says in one line that it is not offered ahead and why. The author picks one, says which in the hand-in, and the test holds it
  - the note of `integrate` says "before they were merged" for one dependency: singular for one, plural for more
  - the row of WHY.md says "the metrics of 2026-12-01 read 89 hours" and no file of the repository holds that measure: the row keeps a number only if the hand-in shows the command that gives it today, on this repository's claims, and then the row says the date of THAT measure; else the number goes and the row says what was seen (tasks waited for dependencies that were only in review) with the two task ids
  - no test of this file fails when `ahead_commits_note` always says "rejected" (only an older file notices): a case of this file holds the sentence of the plain case ("reviewed as")
- **Tests:** an_offer_ahead_is_told_apart_in_json, a_task_of_no_listed_priority_is_answered, one_open_dependency_is_said_in_the_singular, the_plain_case_says_reviewed_as
- **Verify:** `python3 kit/.uak/tests/test_claim_ahead_next.py && python3 kit/.uak/tests/test_claim_ahead.py`
- **Next step:** the loop of `coord_next` in kit/.uak/bin/uak-coordination that makes the offer ahead (the `Ahead:` line); the NOTE of `integrate_mutate` in kit/.uak/bin/lib/done.sh; the row "Starting ahead" of kit/.uak/docs/WHY.md

## UAK-244 · Three tests stop turning the main branch red by chance

- **Type:** test
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** None
- **Paths:** kit/.uak/tests/test_v57_tools.py#subagent_cap_holds_under_parallel_launches, kit/.uak/tests/test_hook_session_start_clones.py, kit/.uak/tests/test_lessons_loop.py#claim_is_not_slower, kit/.uak/tests/timings/test_v57_tools.txt, kit/.uak/tests/timings/test_hook_session_start_clones.txt, kit/.uak/tests/timings/test_lessons_loop.txt
- **Reads:** kit/.uak/bin/cap, kit/.uak/bin/hook, kit/.uak/bin/lib/claim.sh
- **Test-First:** no (each case is red only by chance; the hand-in shows it red before and green after under the same load)
- **Acceptance:**
  - `subagent_cap_holds_under_parallel_launches` failed twice on the main branch on 2026-12-02; the Windows job died with exit code 2304 inside test_hook_session_start_clones.py (no failing case printed); `claim_is_not_slower` fails in the gate's smoke when the machine is busy. For each: the cause is found and written in the hand-in with its evidence (the job's log, or a run under load), not guessed
  - each case keeps what it proves. A bound on wall time that a busy machine breaks is replaced by a measure that does not depend on the machine's speed (a count, a ratio taken in the same run, an order of events), or its margin is set from runs under load; no case is skipped, on any system
  - shown for the two that run on Linux: six busy loops beside it, the case alone three times, red at least once before (or the hand-in says the load that made it red), green three times after. For the Windows death: the change, and three green runs of that job on the pull request (re-run it)
  - if the cause of one is in the kit's code and not in the test, the task stops there for that case and says so: the fix of code is another task
  - existing lines of these tests change: a human allows them, with the diff
- **Tests:** none
- **Verify:** `python3 kit/.uak/tests/test_v57_tools.py && python3 kit/.uak/tests/test_lessons_loop.py`
- **Next step:** the three cases; the logs of the failed jobs of the main branch on 2026-12-02 (`gh run list --branch main --status failure`)

## UAK-245 · Two tests are tidied after their reviews

- **Type:** test
- **Priority:** P2
- **Estimate:** 1 h
- **Depends on:** UAK-238, UAK-239
- **Paths:** kit/.uak/tests/test_dashboard_checks_pr.py#main, kit/.uak/tests/test_merge_train.py#unread_cell,#a_forge_answer_cut_short_is_unread,#CI_HARNESS, kit/.uak/tests/timings/test_dashboard_checks_pr.txt, kit/.uak/tests/timings/test_merge_train.txt
- **Reads:** kit/.uak/bin/lib/github.sh
- **Test-First:** no (no behaviour changes; the hand-in shows the same cases run and the same mutants die)
- **Acceptance:**
  - test_dashboard_checks_pr.py has two `main()`: the second was added by UAK-238 because the first could not be changed without a human's leave, and the first is dead. One `main()` is left, it runs the five cases, and the result line and the exit code are as before, with node and without
  - the cells of mode `hang` in `a_forge_answer_cut_short_is_unread` have a bound of 3 s, a sleep of 8 s and `secs <= 6`: a reviewer judged it enough and named the wider margin (bound 5, sleep 12, `secs <= 9`). The wider margin is taken only if the case stays under 20 s slower on an idle machine; else the hand-in says why it stays, with the measure
  - one broken copy of each file shows the tests still bite (a blank taken out of `ws`; the bound of a hang cell set above its sleep)
  - existing lines of these tests change: a human allows them, with the diff
- **Tests:** none
- **Verify:** `python3 kit/.uak/tests/test_dashboard_checks_pr.py`
- **Next step:** the two `def main()` of kit/.uak/tests/test_dashboard_checks_pr.py; `unread_cell` and the `env=` of the harness call in kit/.uak/tests/test_merge_train.py

## Left for later

- The train asks for `uak merge` a second time, by hand, when the forge has finished; the owner's window after an approval; and every task that touches `kit/.uak/bin/lib` goes to the human in a project with one human. These are decisions about how the gate works, for the human, not fixes.
- An identity with no `Human` field counts as another human (the name before the last dash).
- UAK-228: a huge `UAK_FORGE_READ_SECONDS`, `gh_read` stopping only gh's own process, a check named `<no value>`, the protection read on the real endpoint, timings over 300 s.
- UAK-234: the fold list of paths lacks Ä, Ö, Å; `base_tree` of `plan --check` folds with `.lower()`; a JavaScript name must start with an ASCII letter; CLI.md's Paths line.
- UAK-237: the Apply answered 409 while the page's own load runs.
- UAK-231, UAK-232, UAK-235: sentences of CLI.md and PROTOCOL.md, non-string pull request values.
