# v7.0 follow-ups: what the reviews of 2026-12-01 left open

Eight tasks from the review notes of UAK-216 to UAK-229. Each is something a reviewer reproduced and did not reject for,
or something the day's work showed. Paths are by region so that they run at the same time as UAK-228 (the merge train),
which holds `review-merge.sh`: nothing here touches that file. Left out on purpose, for a later plan: the false "for
nothing" of UAK-225 after a rename that reuses the old name, an independent list of shell and JavaScript constants for
the test of UAK-222, the Windows seconds of `test_plan_check` (391 s, over the 300 s that allow a second run), the gate's
note that says "rows" for joined entries (it is in `review-merge.sh`), and the notes of UAK-217, UAK-220 and UAK-221.

## UAK-230 · The layout test of the agent's changes stops failing by chance

- **Type:** bug
- **Priority:** P0
- **Estimate:** 4 h
- **Depends on:** None
- **Paths:** kit/.uak/tests/test_dashboard_agent_ui.py, pages/dash/js-23-agent-changes.js, kit/.uak/tests/timings/test_dashboard_agent_ui.txt
- **Reads:** kit/.uak/tests/test_dashboard_layout.py, pages/dash/js-01-prelude.js
- **Test-First:** no (the case exists and passes most of the time; the task finds why it fails and proves the cause with a run that fails every time before the fix)
- **Acceptance:**
  - `the_humans_own_layout_survives_an_agents_change` failed at least six times on 2026-12-01, twice on main (runs 46699812648 and 46781634026), always at "and it is what the page shows after the reload, over the agent's", with the layout still in the default order. Each failure kept main red until someone ran it again, about twenty minutes each time. The cause is found and written in the test's comment with the evidence: either the page reads the person's arrangement after it draws (a defect of the page: fixed in `js-23-agent-changes.js`, and a person could see it too), or the test reads the page before it finished (a defect of the test: it waits for the thing it checks, never for a number of milliseconds)
  - a new case runs the same scene twenty times with the processor loaded and fails if one run differs; before the fix it fails on this machine or on CI, and the task says where and in how many of the twenty
  - no existing assertion is weakened: a line of the old case changes only when it is the wait itself, and the human allows it by name
- **Tests:** the_layout_survives_twenty_runs_under_load
- **Verify:** `python3 kit/.uak/tests/test_dashboard_agent_ui.py`
- **Next step:** the last lines of `the_humans_own_layout_survives_an_agents_change` in kit/.uak/tests/test_dashboard_agent_ui.py (the reload and `layout_in`); how the page restores the arrangement in pages/dash/js-23-agent-changes.js; `twenty_runs_under_load` in kit/.uak/tests/test_flaky_guard_race.py is the shape of a test under load

## UAK-231 · The join of entries refuses a list whose kind changed on the base

- **Type:** bug
- **Priority:** P0
- **Estimate:** 4 h
- **Depends on:** UAK-223
- **Paths:** kit/.uak/bin/lib/regions.py#item_join,#item_proof,#kind_changed,#moved_held, kit/.uak/tests/test_item_merge.py, kit/.uak/tests/timings/test_item_merge.txt
- **Acceptance:**
  - the proof compares the kind of the list between the base and the result, and between the merge base and the task's tip, never between the merge base and the base. When someone changes the kind of the same statement on the base while a task adds an entry, the join keeps the base's frame and writes the task's entry in the other dialect, and the proof accepts it: merge base `L=(x)`, base `declare -A L=([x]=1)`, tip `L=(x a)`, spec `L:new:item:a` gives `declare -A L=([x]=1 a)`, which bash refuses (the reviewer of UAK-223, 2026-12-01). The same the other way gives `L=(x [a]=2)`. Both the builder and the proof refuse when the kind differs between the merge base and the base, with a sentence that names both kinds, and the merge goes to the human with the base unchanged
  - the same question is asked for every pair of kinds the reader knows in each language (Python list, tuple, set, dict; JavaScript array, object; shell array, associative array): each pair is either refused or shown by the test to give a file that still means what both wrote
  - the sentence of a moved entry names the entry that moved: with every entry held, merge base `a b c` and tip `c a b`, it says `a` moved although `c` did. The refusal stays; the name is the right one
- **Tests:** a_kind_changed_on_the_base_goes_to_the_human, the_moved_entry_is_the_one_named
- **Verify:** `python3 kit/.uak/tests/test_item_merge.py`
- **Next step:** `kind_changed`, `item_join` and `item_proof` in kit/.uak/bin/lib/regions.py (where the kinds of the merge base, the base and the tip are read); `moved_held` for the name

## UAK-232 · An agent with no harness or model on record is told at once

- **Type:** feature
- **Priority:** P1
- **Estimate:** 5 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/uak-coordination#coord_who,#coord_event, kit/.uak/bin/lib/hints.sh, kit/.uak/tests/test_who_unknown.py, kit/.uak/tests/timings/test_who_unknown.txt, kit/.uak/docs/PROTOCOL.md#new:block:who
- **Reads:** kit/.uak/bin/hook, kit/.uak/bin/lib/status.sh
- **Acceptance:**
  - on 2026-12-01 every agent of the day was on the dashboard as "not recorded": they were started by another agent with only `UAK_AGENT`, in worktrees where no session hook had run, and the kit wrote `unknown/unknown` on every event without a word. The human asked why; nobody had been told. A command that writes an event (claim, heartbeat, done, review, merge) and finds no harness or no model prints one line once per task and identity: what is missing, and the two ways to give it (`UAK_HARNESS=… UAK_MODEL=…` on the command, or the session hook of the harness). It refuses nothing. Why: the policy of which model does which work cannot be measured when the record is empty, and a tool that says nothing is not used (the human, 2026-11-30)
  - the line is not printed when both are known, nor to a person at a terminal who is not an agent, nor twice for the same task and identity
  - `kit/.uak/docs/PROTOCOL.md` says, in the block for an agent that starts other agents, that each one carries its own harness and model on every command
- **Tests:** an_unknown_agent_is_told_once, a_known_agent_hears_nothing, the_line_names_both_ways
- **Verify:** `python3 kit/.uak/tests/test_who_unknown.py`
- **Next step:** `coord_who` in kit/.uak/bin/uak-coordination (it falls back to `unknown`); where the hints of a command are printed in kit/.uak/bin/lib/hints.sh

## UAK-233 · A free agent is offered the task it can start on work that is in review

- **Type:** feature
- **Priority:** P1
- **Estimate:** 8 h
- **Depends on:** UAK-227
- **Paths:** kit/.uak/bin/lib/status.sh#next_ahead,#status_ahead, kit/.uak/bin/uak-coordination#coord_next, kit/.uak/bin/lib/done.sh#integrate_mutate,#ahead_commits_note,#done_ahead_gate, kit/.uak/bin/lib/claim.sh#claim_ahead_check, kit/.uak/docs/CLI.md#row:dependency-pending, kit/.uak/docs/WHY.md, kit/.uak/tests/test_claim_ahead_next.py, kit/.uak/tests/timings/test_claim_ahead_next.txt
- **Reads:** kit/.uak/bin/lib/claim.sh, kit/.uak/bin/wt
- **Acceptance:**
  - `uak next` for a free agent still says "waits on X (REVIEW)" for a task that could start now on X; only `uak status --task` says it can. The agent that does not ask never learns it, and the 89 hours UAK-227 was built for are still waited. `uak next` offers it, after the tasks that wait for nothing, with the command that starts it (`bash .uak/bin/wt new ID`) and the cost in one line: it is redone if X changes. With `Ahead-Depth: 0` nothing is offered
  - `uak integrate ID` records a task as INTEGRATED while a task it depends on is still in REVIEW, without a word about it (the code reached the base by hand, outside the gate). It still records it, since the code is in the base, and the record and the output name each dependency that is not INTEGRATED
  - sentences that say more than was checked are made true: a value of `Ahead-Depth` too large for the shell is refused as too large, not as "is 0"; after the dependency's history was rewritten, its old commits are called rejected, not "reviewed as X"; `Ahead-Result` does not say "0 redos" when a new hand-in of the dependency was never taken in, and `uak done` asks for it first; `uak status` prints the task's real tip in the command it suggests, not the word `TIP`
  - the two new refusals of UAK-227 have their own row of result codes, and the incident (89 hours waited for a dependency that was only in review, read from the metrics of 2026-12-01) is in `kit/.uak/docs/WHY.md`
- **Tests:** next_offers_a_task_ahead, depth_zero_offers_nothing, integrate_names_an_open_dependency, a_huge_depth_is_refused_as_too_large, a_rewritten_dependency_is_called_rejected, done_asks_for_the_pending_take_in
- **Verify:** `python3 kit/.uak/tests/test_claim_ahead_next.py && python3 kit/.uak/tests/test_claim_ahead.py`
- **Next step:** `next_ahead` in kit/.uak/bin/lib/status.sh and `coord_next` in kit/.uak/bin/uak-coordination (what a free agent is told); `integrate_mutate` and `ahead_commits_note` in kit/.uak/bin/lib/done.sh; `claim_ahead_check` in kit/.uak/bin/lib/claim.sh (the depth)

## UAK-234 · A region whose name has an accent is read as a region

- **Type:** bug
- **Priority:** P1
- **Estimate:** 5 h
- **Depends on:** UAK-223
- **Paths:** kit/.uak/bin/lib/backlog.sh#normalize_paths, kit/.uak/bin/lib/plan.sh#plan_regions_check, kit/.uak/tests/test_region_names.py, kit/.uak/tests/timings/test_region_names.txt
- **Reads:** kit/.uak/bin/lib/regions.py
- **Acceptance:**
  - `u.py#ñandú` is read by `normalize_paths` as a file named `u.py#ñandú`, in silence: the task then holds a file that does not exist and the function is free for another claim. A name with a capital accent (`#Ámbito`) is folded to lower case, so it never matches the region of the file, and a file whose name has a capital accent, written exactly, is reported as "does not exist yet" (found while building UAK-224 and UAK-222, 2026-12-01). A region name is whatever the language of the file allows as a name (Python and JavaScript allow letters beyond ASCII), compared byte for byte, never folded; a name the kit cannot hold is refused with the name and the reason, never read as part of a file name
  - the fold of capitals stays where it was meant: the comparison of paths on file systems that ignore case, and only there. The test shows a path that differs only by case still meets, and a region that differs only by case does not
  - every reader gives the same answer for these names: the plan, the claim, `uak plan --check`, the hand-in and the gate, shown by one table of names run through each
- **Tests:** an_accented_region_is_a_region, a_capital_accent_is_not_folded, a_name_that_cannot_be_held_is_refused, every_reader_agrees_on_the_names
- **Verify:** `python3 kit/.uak/tests/test_region_names.py && python3 kit/.uak/tests/test_region_claims.py`
- **Next step:** `normalize_paths` in kit/.uak/bin/lib/backlog.sh (the pattern of a region name and the `sed` that folds capitals); `plan_regions_check` in kit/.uak/bin/lib/plan.sh

## UAK-235 · A task with no pull request is not counted as one

- **Type:** bug
- **Priority:** P2
- **Estimate:** 2 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/lib/dash.py#checks_refresh,#un_empty,#task_prs, kit/.uak/tests/test_dashboard_checks_pr.py, kit/.uak/tests/timings/test_dashboard_checks_pr.txt
- **Acceptance:**
  - `checks_refresh` takes any text in a task's `PR` field as a pull request: `-`, `none` and a branch name make the Checks component say "no forge" for a project whose tasks have no pull request at all, and the empty state of the card gives the wrong command (seen while reviewing UAK-216, 2026-12-01). A pull request is a URL of a forge or a number; anything else is none, in `checks_refresh` and in `un_empty`, through one function
  - the test gives each value (`-`, `none`, a branch, empty, a number, a URL of each forge the kit knows) and the state the card shows for it
- **Tests:** a_dash_is_not_a_pull_request, each_value_gives_its_state
- **Verify:** `python3 kit/.uak/tests/test_dashboard_checks_pr.py`
- **Next step:** `checks_refresh` and `task_prs` in kit/.uak/bin/lib/dash.py (the `any_pr` line); `un_empty` for the card's empty state

## UAK-236 · Every reader of a live reserve has a test that can fail

- **Type:** bug
- **Priority:** P1
- **Estimate:** 6 h
- **Depends on:** UAK-223
- **Paths:** kit/.uak/bin/lib/done.sh#claim_way_out,#done_region_check, kit/.uak/bin/lib/plan.sh#plan_amend_mutate,#plan_waits_notice, kit/.uak/tests/test_claim_narrow_readers.py, kit/.uak/tests/timings/test_claim_narrow_readers.txt
- **Reads:** kit/.uak/bin/lib/review-merge.sh, kit/.uak/bin/lib/backlog.sh
- **Acceptance:**
  - UAK-226 made every reader of what a live task holds use one helper. Three of them can be put back to the whole `Paths` and no test fails: the two of the merge gate (`rm_region_check`, `rm_genlib_claims`) and the one of the hand-in (`done_region_check`); the reviewer found no case where the result differs, only the holder named in the message. For each of the three the test builds a case where the answer differs (a task handed in and narrowed, another task that changes what it freed) and fails when the reader is put back; where no such case can exist, the test says why and the reader's comment says it too
  - two readers in `plan.sh` still read the whole `Paths` of a live task (an amend that compares with the other claims, and what `uak plan --check` says will wait): both use the helper, so a plan is not told to wait for what a handed-in task already freed
  - `claim_way_out` has its own copy of the rule of what meets, and it does not know entries of a list (UAK-223): after a refusal it can offer `PATH#NAME` as "would not wait" while the holder holds an entry of NAME. It asks the same function the claim asks
  - an amend that removes a path from a task after it was narrowed leaves `Holds` without it
- **Tests:** each_gate_reader_can_fail, the_hand_in_reader_can_fail, a_plan_does_not_wait_for_what_was_freed, the_way_out_knows_entries, an_amend_after_narrowing_updates_what_is_held
- **Verify:** `python3 kit/.uak/tests/test_claim_narrow_readers.py && python3 kit/.uak/tests/test_claim_narrow.py`
- **Next step:** `held_norm` and `claim_way_out` in kit/.uak/bin/lib/done.sh; the lines of `plan_amend_mutate` and `plan_waits_notice` in kit/.uak/bin/lib/plan.sh that read `field "$c" Paths`

## UAK-237 · The second page of the wizard says what happened to the change

- **Type:** bug
- **Priority:** P2
- **Estimate:** 4 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/lib/setup.py#SetupServer.ask_discard,#SetupServer.ask_apply, pages/setup/js-10-dash-ask.js, kit/.uak/bin/lib/workspace.js, kit/.uak/tests/test_dashboard_ask_pages.py, kit/.uak/tests/timings/test_dashboard_ask_pages.txt
- **Reads:** kit/.uak/tests/test_dashboard_ask.py, kit/.uak/docs/SECURITY.md
- **Acceptance:**
  - a page that presses Discard while another page's Apply is running gets `discarded: false` and shows the empty field, as if nothing had been applied; the change was applied. It says so, in the person's language: the change was applied from another page, and the command that takes it back (the reviewer of UAK-218, 2026-12-01)
  - a person who presses Cancel before the server answered the request has no id to send, is refused as stale and reads "decided or replaced in another page", which is not what happened. The page waits for the id, or says the request is still starting; a preview that arrives afterwards can be discarded
  - eight requests that apply the same preview at the same instant apply it once (seven are refused), and an apply racing a discard ends applied once or not at all: the reviewer ran both by hand; they are in the suite, with real threads against the real server
  - nothing of the rule changes: the person applies exactly what they were shown, and every new sentence has its Spanish
- **Tests:** a_discard_that_lost_says_it_was_applied, a_cancel_before_the_answer_is_not_called_stale, eight_applies_at_once_apply_once, an_apply_racing_a_discard_ends_whole
- **Verify:** `python3 kit/.uak/tests/test_dashboard_ask_pages.py && python3 kit/.uak/tests/test_dashboard_ask.py`
- **Next step:** `ask_discard` and `ask_apply` in kit/.uak/bin/lib/setup.py (what `discarded: false` means); `askCancel` and the stale notice in pages/setup/js-10-dash-ask.js
