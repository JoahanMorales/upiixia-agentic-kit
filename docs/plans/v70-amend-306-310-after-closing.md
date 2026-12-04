# Amend of UAK-306, 307, 308 and 310: they come after the closing plan

The closing plan (v70-closing.md) was written so the tasks that give every `local` a value and the last documents task come after the new tasks that share their files. Only `Depends on` changes.

## UAK-306 · Every `local` of done.sh and review-merge.sh has a first value

- **Type:** bug
- **Priority:** P2
- **Estimate:** 4 h
- **Depends on:** UAK-257, UAK-260, UAK-261, UAK-274, UAK-276, UAK-277, UAK-279, UAK-281, UAK-287, UAK-288, UAK-289, UAK-294, UAK-311
- **Paths:** kit/.uak/bin/lib/done.sh, kit/.uak/bin/lib/review-merge.sh, kit/.uak/tests/test_locals_done_merge.py, kit/.uak/tests/timings/test_locals_done_merge.txt
- **Reads:** kit/.uak/tests/test_memory_unset.py
- **Test-First:** yes
- **Acceptance:**
  - `mem_for_task` read an unset local ("out: unbound variable" in the next command, UAK-253), and its reviewer named places to look at, none confirmed, two of them here: `rm_train_ci` (review-merge.sh) and `ahead_commits_note` (done.sh) (2026-12-03). After: in both files every name a `local` declares has a value there (`local a= b=`; an array `=()`), unless it is in the test's allow-list with a reason (a name whose unset state is read on purpose, such as `IFS`, which `=` would empty)
  - the test counts the names declared with no value in the two files and fails above zero outside the allow-list; it runs `rm_train_ci` and `ahead_commits_note` under `set -u` on their empty-input path; the hand-in says, for each of the two, whether it failed before
  - no behaviour changes: the cases of every existing test of the two files pass unchanged
- **Tests:** done_and_merge_locals_have_values, the_two_named_places_survive_set_u
- **Verify:** `python3 kit/.uak/tests/test_locals_done_merge.py`
- **Next step:** `grep -nE '^[[:space:]]*local ' kit/.uak/bin/lib/done.sh kit/.uak/bin/lib/review-merge.sh`

## UAK-307 · Every `local` of status, claim, messages and the coordination has a first value

- **Type:** bug
- **Priority:** P2
- **Estimate:** 3 h
- **Depends on:** UAK-258, UAK-275, UAK-279, UAK-289, UAK-290, UAK-294, UAK-304, UAK-314
- **Paths:** kit/.uak/bin/lib/status.sh, kit/.uak/bin/lib/claim.sh, kit/.uak/bin/lib/messages.sh, kit/.uak/bin/uak-coordination, kit/.uak/tests/test_locals_status_coord.py, kit/.uak/tests/timings/test_locals_status_coord.txt
- **Reads:** kit/.uak/tests/test_memory_unset.py
- **Test-First:** yes
- **Acceptance:**
  - of the places the reviewer of UAK-253 named, `msg_inbox_run` (messages.sh) and `coord_participant` (uak-coordination) are here, not confirmed. After: in the four files every name a `local` declares has a value there, with the allow-list and the rule of UAK-306
  - the test counts them (zero outside the allow-list) and runs the two functions under `set -u` on their empty-input path; the hand-in says whether each failed before
  - no behaviour changes: the cases of every existing test of the four files pass unchanged
- **Tests:** status_and_coordination_locals_have_values, inbox_and_participant_survive_set_u
- **Verify:** `python3 kit/.uak/tests/test_locals_status_coord.py`
- **Next step:** `grep -nE '^[[:space:]]*local '` over the four files

## UAK-308 · Every `local` of the other libraries has a first value, and the lint keeps it so

- **Type:** bug
- **Priority:** P2
- **Estimate:** 4 h
- **Depends on:** UAK-241, UAK-252, UAK-256, UAK-258, UAK-268, UAK-271, UAK-275, UAK-276, UAK-278, UAK-293, UAK-297, UAK-299, UAK-300, UAK-306, UAK-307, UAK-313, UAK-318, UAK-319
- **Paths:** kit/.uak/bin/lib/argv.sh, kit/.uak/bin/lib/backlog.sh, kit/.uak/bin/lib/cache.sh, kit/.uak/bin/lib/config.sh, kit/.uak/bin/lib/core.sh, kit/.uak/bin/lib/github.sh, kit/.uak/bin/lib/hints.sh, kit/.uak/bin/lib/json.sh, kit/.uak/bin/lib/ledger.sh, kit/.uak/bin/lib/lint.sh, kit/.uak/bin/lib/lock.sh, kit/.uak/bin/lib/memory.sh, kit/.uak/bin/lib/net.sh, kit/.uak/bin/lib/plan.sh, kit/.uak/bin/lib/security.sh, kit/.uak/bin/lib/smoke-init.sh, kit/.uak/bin/lib/tests.sh, kit/.uak/bin/lib/tx.sh, kit/.uak/bin/lib/wait.sh, scripts/kit_lint.py#new:check_bare_local,#new:BARE_LOCAL_ALLOWED,#main, kit/.uak/tests/test_locals_other_libs.py, kit/.uak/tests/timings/test_locals_other_libs.txt
- **Reads:** kit/.uak/tests/test_memory_unset.py, kit/.uak/tests/test_locals_done_merge.py
- **Test-First:** yes
- **Acceptance:**
  - `state_load` of core.sh is the last place the reviewer of UAK-253 named. After: in every other library every name a `local` declares has a value there, with the rule of UAK-306; the test counts them and runs `state_load` under `set -u` on an empty claims folder
  - a check of `scripts/kit_lint.py` fails on a `local` that names a variable with no `=` in any file of `kit/.uak/bin/lib/*.sh` and in the coordination file it reads (read: kit/.uak/bin/uak-coordination, done by UAK-307), naming file and line, unless the name is in `BARE_LOCAL_ALLOWED` with a reason: an allow-list. It passes on the tree after this task and fails on a copy with one bare `local`
  - no behaviour changes: the cases of every existing test of these libraries pass unchanged
  - one task for nineteen files on purpose: each changes only its `local` lines, by one mechanical rule, most by fewer than ten names (about 250 in all, counted 2026-12-04), and the lint can land only when every library passes it
- **Tests:** other_library_locals_have_values, state_load_survives_set_u, the_lint_refuses_a_bare_local
- **Verify:** `python3 kit/.uak/tests/test_locals_other_libs.py && python3 kit/.uak/tests/test_memory_unset.py`
- **Next step:** `grep -nE '^[[:space:]]*local '` over the libraries; `main` of scripts/kit_lint.py after UAK-293

## UAK-310 · PROTOCOL.md, AGENTS.md and WHY.md say what v7.0 does

- **Type:** docs
- **Priority:** P2
- **Estimate:** 3 h
- **Depends on:** UAK-247, UAK-248, UAK-249, UAK-257, UAK-260, UAK-273, UAK-274, UAK-276, UAK-278, UAK-281, UAK-287, UAK-288, UAK-289, UAK-290, UAK-311, UAK-316
- **Paths:** kit/.uak/docs/PROTOCOL.md, kit/AGENTS.md, kit/.uak/docs/WHY.md, kit/.uak/tests/test_integrate_outside_truth.py, kit/.uak/tests/test_docs_v70_rules.py, kit/.uak/tests/timings/test_docs_v70_rules.txt
- **Reads:** kit/.uak/bin/lib/done.sh, kit/.uak/bin/lib/review-merge.sh, kit/.uak/bin/lib/lint.sh, kit/.uak/tests/test_integrate_truthful.py
- **Test-First:** yes
- **Acceptance:**
  - after UAK-287 the bullets of PROTOCOL.md on work merged outside the gate still say that a human who records a proved merge is its reviewer (`Reviewer: human:NAME`, "vouching for it as its reviewer"); kit/AGENTS.md §3 rule 8 says "A PR merged by a human while its owner is away: any agent runs `uak integrate ID`" with no condition; WHY.md says "anyone may record it" (review of UAK-260, 2026-12-03). After: PROTOCOL.md says what UAK-287 records on every path, that UAK-288 reviews it after the merge (by whom, what an approve and a reject leave), how UAK-289 offers and asks for it, and where UAK-290 counts it; AGENTS.md rule 8 and the `uak integrate` row of WHY.md say the condition in the same words
  - AGENTS.md rule 4 of the kit's repository wants a WHY.md row for each new rule: rows for the AI lines refused (UAK-246 to UAK-249), `extend` and `Extend-Max` (UAK-278), `land` (UAK-276), `merge --wait` (UAK-274), the docs tier (UAK-273), `UI-Widths` (UAK-257) and the review after the merge (UAK-287, UAK-288), each with its incident and date
  - kit/AGENTS.md stays within its budget (`uak lint`: 100 lines, 1300 words): the hand-in shows the counts before and after
  - the test reads PROTOCOL.md and the engine together: each sentence on who records what is checked against a run of `integrate`, as UAK-260's test does; existing lines of `protocol_matches_the_engine_for_review_without_approval` (the text it looks for in PROTOCOL.md) change, with the diff, and a human allows them
  - no file under kit/.uak/bin changes
- **Tests:** protocol_says_what_integrate_records, agents_rule_says_the_condition, why_has_a_row_per_v70_rule
- **Verify:** `python3 kit/.uak/tests/test_docs_v70_rules.py && python3 kit/.uak/tests/test_integrate_outside_truth.py`
- **Next step:** the section "Merged outside uak" of kit/.uak/docs/PROTOCOL.md (as UAK-260 left it); rule 8 of §3 in kit/AGENTS.md; the `uak integrate` row of kit/.uak/docs/WHY.md
