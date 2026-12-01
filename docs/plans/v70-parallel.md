## UAK-222 · A constant or a table of a file is held like a function

- **Type:** feature
- **Priority:** P0
- **Estimate:** 10 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/lib/regions.py#python_regions,#shell_regions,#js_regions,#find_regions,#allowed_line,#unowned_unchanged,#check_file,#spans_for,#new:top_statements, kit/.uak/tests/test_region_claims.py, kit/.uak/tests/timings/test_region_claims.txt, kit/.uak/docs/CLI.md#new:block:region-names
- **Reads:** kit/.uak/bin/lib/review-merge.sh, kit/.uak/bin/lib/claim.sh, kit/.uak/bin/lib/done.sh, kit/.uak/bin/lib/backlog.sh
- **Acceptance:**
  - `PATH#NAME` also holds a statement at the top of a file that gives NAME its value: in Python an assignment (`NAME = …`, `NAME: T = …`), in JavaScript a `const`, `let` or `var` (with or without `export`), in shell `NAME=…`, `readonly NAME=…`, `declare … NAME=…` and an array `NAME=( … )`; the region is the whole statement, with the lines it spans (a list, a table or a string of many lines) and the comments right above it. `PATH#new:NAME` adds one. Everything that works for a function works for it: the claim, the overlap between two tasks, `done`, the merge gate, read `uak wait --for free`. Why: the first trial of regions (UAK-163 with UAK-211, 2026-11-29) ended with UAK-211 taking read `dash.py` whole, because the list of known tiles is a constant and no region could hold it; from then on the tasks of the dashboard waited for one another. A processor does the same thing with its registers: two instructions that write the same register do not wait for each other when they do not need each other's value, because each is given its own copy; a file held whole by two tasks that write different names is that false dependency
  - a name that is given a value more than once at the top of the file (`X = …` twice, `X += …`, the two arms of an `if`), or that is both a function and a constant, is refused with the lines of each, never resolved to the first; a statement that gives a value to several names at once (`A, B = …`, `A = B = …`, a destructuring in JavaScript) is one region held by any of its names
  - a line at the top of a file that is in no region (an import, a call, a bare expression) is still nobody's: a task that holds regions cannot change it, and the message says which line and that the whole file, or an amend, is needed. Nothing that is refused today is accepted by this, except the lines of a held statement
  - two tasks that hold a function and a constant of one file, or two constants, are merged without a human when their lines do not touch; when the two statements are next to each other, each task's change stays inside its own
  - it holds on real code, not only on examples: for every Python, shell and JavaScript file of the kit's own repository the regions found never cross each other, every name resolves to one region or is refused with its lines, and a change made by the test inside a region is accepted while the same change one line outside it is refused. The test says how many files and regions it covered
- **Tests:** a_constant_is_a_region, a_table_of_many_lines_is_one_region, a_name_given_twice_is_refused, a_loose_line_is_still_nobodys, two_tasks_hold_two_constants_of_one_file, the_regions_of_the_kits_own_files_never_cross
- **Verify:** `python3 kit/.uak/tests/test_region_claims.py`
- **Next step:** `python_regions`, `shell_regions`, `js_regions` and `find_regions` in kit/.uak/bin/lib/regions.py (only definitions are found today); `allowed_line` and `unowned_unchanged` for the lines outside a region. This task holds `regions.py` by function so that UAK-226 can add its own at the same time: a function it needs and does not hold is asked for with an amend

## UAK-223 · Two tasks add an entry to the same list, and the merge keeps both

- **Type:** feature
- **Priority:** P1
- **Estimate:** 14 h
- **Depends on:** UAK-222, UAK-226
- **Paths:** kit/.uak/bin/lib/regions.py, kit/.uak/bin/lib/review-merge.sh, kit/.uak/bin/lib/backlog.sh#overlaps,#overlap_on, kit/.uak/tests/test_item_merge.py, kit/.uak/tests/timings/test_item_merge.txt, kit/.uak/docs/CLI.md#new:block:region-items
- **Reads:** kit/.uak/bin/lib/done.sh, kit/.uak/bin/lib/claim.sh
- **Acceptance:**
  - `PATH#NAME:new:item:KEY` holds one entry the task adds to the list, the table or the mapping that the constant NAME of UAK-222 is, and `PATH#NAME:item:KEY` one entry that is there; KEY is the entry's first word (a name in a list of names, the key of a mapping, the first cell of a row of a table), with the same rule as the KEY of a row (UAK-209). Two tasks that hold different entries of one list do not overlap; a task that holds NAME whole overlaps with every entry. Why: the registries are where every task meets: the list of cases at the end of each test file (`TESTS = […]`), the table of the dashboard's numbers, the catalogue of components; on 2026-11-30 UAK-218 waited for UAK-221 for one shared test file where each adds its own cases
  - at the merge, the entries a task adds are placed in the list as the base has it now, as the rows of a table are (UAK-210): the result holds the entries of every task merged before and this task's, each once; the gate proves the result (every entry of the base is there unchanged, the task's entries are the ones of its branch, nothing else changed in the statement, the file still parses) before it writes it, and when it cannot prove it the merge goes to the human with the reason
  - an entry with the same KEY added by two tasks is refused at the claim of the second; an entry whose KEY cannot be read (an expression, a spread, a call) makes the list not holdable by entry, said plainly with the line, and the task takes NAME whole
  - the order is kept: an entry added at the end stays after the entries of the base; where a list is sorted in the base (every key in order) the result is sorted too; the form of the list (one entry per line, or several in a line, the comma after the last) is kept as the base has it
  - the tests go from claim to merge with two tasks that add an entry to one list in Python, one in JavaScript and one in shell, the same KEY twice, the list that cannot be read by entry, a merge whose proof fails, and three tasks merged in every order giving the same file
- **Tests:** two_tasks_add_to_one_list, an_entry_is_held_by_its_key, the_same_key_twice_is_refused, a_list_that_cannot_be_read_is_taken_whole, a_join_that_is_not_proved_goes_to_the_human, the_order_of_the_base_is_kept, every_order_of_merge_gives_the_same_file
- **Verify:** `python3 kit/.uak/tests/test_item_merge.py && python3 kit/.uak/tests/test_row_merge.py && python3 kit/.uak/tests/test_region_claims.py`
- **Next step:** `row_join`, `row_proof` and `held_keys` in kit/.uak/bin/lib/regions.py and where kit/.uak/bin/lib/review-merge.sh calls `rowjoin` and `rowproof` (the same shape: build from the base, prove, then write)

## UAK-224 · Whoever writes a plan is told which tasks will wait, how long the plan takes, and what to write instead

- **Type:** feature
- **Priority:** P0
- **Estimate:** 10 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/lib/plan.sh, kit/.claude/commands/uak-plan.md, kit/.uak/tests/test_plan_check.py, kit/.uak/tests/timings/test_plan_check.txt, kit/.uak/docs/CLI.md#row:plan
- **Reads:** kit/.uak/bin/lib/regions.py, kit/.uak/bin/lib/backlog.sh
- **Acceptance:**
  - `uak plan FILE --check` (and the publish) prints, for every two tasks that hold the same file or region and are not ordered by `Depends on` (two of the file, or one of the file and one live on the board), one line: the two tasks, what they share, and that one will wait for the other. It is a notice, not a refusal. Why: the strongest way to build in parallel is worth nothing when the agent that writes the plan does not know it is there. On 2026-11-30 an agent wrote a plan with whole files in every `Paths`; the check said nothing, the tasks were built one after another, and regions had been in the kit for two days
  - the line gives the fix, ready to paste: when the shared file has regions (functions, classes, constants, blocks, rows of a table) it prints the `Paths` entry rewritten with the regions the task's own text names (its criteria and its `Next step`), and when the text names none, up to five regions of the file as they would be written; when the file cannot be held by region (it does not parse, it is not text) it says so and says the other two ways out: a new file per task, or `Depends on`
  - it says how long the plan takes, as a processor's scheduler would: the hours of all its tasks, the hours of its longest chain (by `Depends on` and by shared paths, with the tasks of the chain named), how many tasks can be built at the same time at the widest point, and the two together as one sentence: "34 h of work, 21 h at best with any number of agents; the chain is UAK-A, UAK-B, UAK-C; 9 h of it is the wait for one file". With `--agents N` it says the hours with N agents. A chain made only of shared paths is marked as one that regions could cut; a task with no `Estimate` makes the sentence say which and give no number
  - with `--json` the same is given as fields with stable names (pairs, chain, hours, width), so that an agent that plans can read it and rewrite its plan without a person; the text of `/uak-plan` tells the agent to run the check, to read those lines and to rewrite `Paths` until no chain is made only of shared paths, with one worked example of a region, a row and a new block
  - a plan of one task prints none of this; a plan of 40 tasks on the kit's own repository is checked within the bound `test_plan_scale.py` holds today
- **Tests:** two_tasks_on_one_file_are_named, the_rewritten_paths_are_offered, a_live_task_of_the_board_counts, the_plan_says_its_longest_chain_and_its_width, a_chain_of_shared_paths_is_marked, ordered_tasks_are_not_named, the_numbers_are_given_as_json
- **Verify:** `python3 kit/.uak/tests/test_plan_check.py && python3 kit/.uak/tests/test_plan_scale.py`
- **Next step:** `plan_check_run` in kit/.uak/bin/lib/plan.sh (where it prints "would be published"); `overlaps` and `overlap_on` in kit/.uak/bin/lib/backlog.sh find a shared path; `regions.py show` lists the regions of a file

## UAK-225 · How parallel the work really was is a number

- **Type:** feature
- **Priority:** P1
- **Estimate:** 8 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/lib/metrics.py, kit/.uak/tests/test_metrics.py, kit/.uak/tests/timings/test_metrics.txt, kit/.uak/docs/CLI.md#row:metrics
- **Acceptance:**
  - the metrics count the waits nobody tried: today a wait is recorded only when a claim is refused (UAK-208), so a task that an agent did not even try to claim, because it knew the file was held, waits and counts nowhere. For every task, from the histories of the claims branch alone: the hours it was ready (every dependency integrated) and could not be claimed because a live task held one of its paths, and the hours it waited for a dependency that was already handed in (in REVIEW) and not yet integrated. Why: on 2026-11-30 UAK-218 waited for UAK-221 for hours over one test file and no claim was tried, so no number moved; and UAK-216 and UAK-218 waited for UAK-217 through its review, a reject and three runs of CI while its code was written
  - false sharing has a number: of the pairs of tasks where one waited for the other over a file, the share where the two merged changes touched no line in common (and no region in common). A high share says the file was held too wide; the three files with the most hours of it are named. Why: in a processor two cores that write different variables of one cache line make each other wait for nothing; a file held whole is that line, and nobody knows today how often the wait was for nothing
  - how wide the work was: the most tasks being built at the same time and the middle value over the days of the period; the hours of work done per hour of the clock (all tasks' hours from claim to hand-in, over the hours from the first claim to the last merge); and next to it where the rest went: waiting for a path, waiting for a dependency in review, waiting for the review, waiting for the merge, waiting for a person. The share of tasks whose `Paths` hold a region and not only whole files is shown with them
  - with `--json` they are fields with stable names and `--trend` shows them per week; a number that cannot be told (fewer than two tasks, no pair that waited) is shown as not known, never as zero; everything is read from the claims branch and the base's history, as every other number of the metrics
- **Tests:** a_wait_nobody_tried_is_counted, the_wait_for_a_dependency_in_review_is_counted, false_sharing_is_the_share_of_waits_for_nothing, the_width_of_the_work_is_shown, a_number_not_known_is_not_zero
- **Verify:** `python3 kit/.uak/tests/test_metrics.py`
- **Next step:** `waits` and `waiting` in kit/.uak/bin/lib/metrics.py (they read the refusals of UAK-208); `path_overlap` there; the histories of the tasks give every state with its time

## UAK-226 · A task that is handed in holds only what it wrote

- **Type:** feature
- **Priority:** P0
- **Estimate:** 12 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/lib/done.sh, kit/.uak/bin/lib/claim.sh#check_collisions,#claim_refusal_record, kit/.uak/bin/lib/regions.py#main,#new:written, kit/.uak/bin/lib/status.sh, kit/.uak/tests/test_claim_narrow.py, kit/.uak/tests/timings/test_claim_narrow.txt, kit/.uak/docs/CLI.md#row:done
- **Reads:** kit/.uak/bin/lib/backlog.sh, kit/.uak/bin/lib/review-merge.sh
- **Acceptance:**
  - when `uak done` moves a task to REVIEW, its reserve shrinks to what its branch changed: the files it changed, and inside a file that has regions, the regions it changed (a function, a constant, a block, the rows of a table). The paths it asked for and never touched are free at once, and another task can claim them while this one waits for its review and its merge. The task's `Paths` are not rewritten: the merge gate still checks the branch against them. Why: a task keeps every file of its `Paths` from its claim to its merge, and on 2026-11-30 the time from hand-in to merge was hours (review, a reject, CI on three systems, a merge at a time); for all of it the files were held by code that was already written and could not change. A database gives a lock back when the write is over; this is the same
  - a reject gives the task back what it needs: it holds what it wrote, and takes the rest of its `Paths` again when nobody holds it; where another task has taken a part of it since, the task is told which part and who, keeps working inside what it holds, and `done` refuses a change in a part it lost with the name of the holder, never a silent overlap
  - a refused claim says how to get out: the `CONFLICT` of a held path names the regions of the file the holder's branch has changed so far (read from its pushed branch; "nothing yet" when it has none), says whether the holder is handed in (so the rest is free and the claim would pass with those regions in `Paths`) and gives the `Paths` entry that would not wait, ready for an amend. Why: the agent that is refused is the one that can act; today the message names only the task that holds the path
  - two tasks that would have overlapped at the claim and are let in by this are still merged safely: the gate checks each against the base as it is at its merge, and a line that both changed is refused there with the two tasks named. A test builds that case and shows the refusal
  - the narrowing is recorded on the task (what it held, what it holds now, when), `uak status --task ID` shows it, and it is undone by nothing but a reject or a release; a branch that cannot be read (not pushed, a file that does not parse) keeps the whole reserve and says why
- **Tests:** a_handed_in_task_frees_what_it_did_not_touch, a_region_it_did_not_change_is_free, a_reject_takes_back_what_is_free, a_part_lost_after_a_reject_is_named, the_refusal_says_what_would_not_wait, two_narrowed_tasks_on_one_line_are_refused_at_the_merge
- **Verify:** `python3 kit/.uak/tests/test_claim_narrow.py && python3 kit/.uak/tests/test_region_claims.py`
- **Next step:** `done_mutate` in kit/.uak/bin/lib/done.sh (the move to REVIEW); `check_collisions` in kit/.uak/bin/lib/claim.sh reads the paths of every live claim; `by_region` in kit/.uak/bin/lib/regions.py maps changed lines to regions

## UAK-227 · A task starts on the work it depends on while that work waits for its review

- **Type:** feature
- **Priority:** P1
- **Estimate:** 14 h
- **Depends on:** UAK-226
- **Paths:** kit/.uak/bin/lib/claim.sh, kit/.uak/bin/wt, kit/.uak/bin/lib/done.sh, kit/.uak/bin/lib/hints.sh, kit/.uak/bin/lib/status.sh, kit/.uak/tests/test_claim_ahead.py, kit/.uak/tests/timings/test_claim_ahead.txt, kit/.uak/docs/CLI.md#row:claim, kit/.uak/docs/PROTOCOL.md#new:block:ahead
- **Reads:** kit/.uak/bin/lib/review-merge.sh, kit/.uak/bin/lib/messages.sh
- **Acceptance:**
  - a task whose dependency is handed in (REVIEW) and not yet integrated can be claimed: `wt new ID` makes its branch from the dependency's handed-in commit and records on the claim which task and which commit it stands on. A dependency that is only claimed, blocked or available is still refused as today: the work must be finished, only its review and merge pending. Why: on 2026-11-30 two tasks waited for UAK-217 for hours after its code was written. A processor does not wait for a branch to be decided: it goes on along the way it expects, keeps what it did apart, and throws it away only when the guess was wrong; a handed-in task is approved far more often than not, and the guess costs nothing when it is right
  - what stands on unmerged work is kept apart until it is safe: `done` of the task is refused while its dependency is not INTEGRATED, with the one command that waits for it; when the dependency is integrated the task takes the base in (a merge, no rewrite of history) and its PR shows only its own changes
  - a wrong guess is handled, not hidden: when the dependency gets a new commit after a reject, the owner of the task that stands on it gets one message with the commit to take in, and `uak next` says it until it is done; when the dependency is cancelled or released, the task is moved to BLOCKED with the reason and nothing of it can be handed in. Each of these is recorded, so that how often starting ahead paid and how often it was redone can be counted
  - it does not chain blindly: a task can stand on a task that itself stands on unmerged work only when the project says so (`Ahead-Depth: N` in `PROJECT.md`, 1 when absent); the merge gate integrates nothing whose dependency is not integrated, whatever the order of approval
  - the reviewer of the task sees what it stands on: the hand-in and `uak review --start` say which commits are the dependency's and not under review
  - it is one task with five files of the engine because the three steps must change together: a claim ahead without the check at the hand-in would let unmerged work be handed in, and the check without the message of a wrong guess would leave a task standing on a commit that is gone
- **Tests:** a_task_starts_on_a_dependency_in_review, a_dependency_only_claimed_is_still_refused, done_waits_for_the_dependency, a_new_commit_of_the_dependency_reaches_the_owner, a_cancelled_dependency_blocks_the_task, the_depth_is_bounded
- **Verify:** `python3 kit/.uak/tests/test_claim_ahead.py`
- **Next step:** `check_dependencies` in kit/.uak/bin/lib/claim.sh (the refusal `dependency-in-review`); where kit/.uak/bin/wt makes the branch from the base; `done_mutate` in kit/.uak/bin/lib/done.sh

## UAK-228 · Approved tasks are merged together: one run of CI for all, and the base is the commit that was tested

- **Type:** feature
- **Priority:** P1
- **Estimate:** 20 h
- **Depends on:** UAK-223, UAK-227
- **Paths:** kit/.uak/bin/lib/review-merge.sh, kit/.uak/bin/lib/github.sh, kit/.uak/tests/test_merge_train.py, kit/.uak/tests/timings/test_merge_train.txt, kit/.uak/docs/CLI.md#row:merge, kit/.uak/docs/PROTOCOL.md#new:block:train
- **Reads:** kit/.uak/bin/lib/done.sh, kit/.uak/bin/lib/regions.py
- **Acceptance:**
  - `uak merge` takes every task that is approved and waiting, in the order of the queue and after its dependencies, and builds one candidate: the base with each of them merged in turn, each checked on the tree as it is at its turn exactly as a single merge is checked today (approved commit, scope, regions, rows and entries joined and proved, secrets, generated files). The candidate is pushed to a branch of its own, CI runs once on it, and when every run is green the base is moved to that same commit and every task of it is recorded INTEGRATED in one push of base and claims. Why: on 2026-11-30 the tasks were merged one at a time, each waiting for the base's CI after the one before (about half an hour each), so four approved tasks took two hours to land; and the base was red six times on commits that only changed documents, because what was pushed was never the commit that had been tested. A processor finishes many instructions out of order and still makes them final in order, several at a time, and only what is proved; what fails is dropped without a trace
  - the base is never a commit that was not tested: with `Merge-Engine: ci` nothing reaches the base except by moving it to a candidate whose runs are all green; the protected check of the forge is met by the candidate's own runs, so no rule is bypassed
  - a failure costs one task, not all: when the candidate is red, the gate finds which task breaks it by halves (the first half alone, then the rest), lands every task that is green without it, and sends the one that fails back to its owner with the job and the lines that failed. A job that fails and passes when it alone is run again, with no change, is recorded on the claims branch as unstable with its name (once per candidate, never a second time), so that it can be counted; it does not send a task back
  - what today goes to a person still does: a task the gate cannot merge alone (a file of the engine, a file outside its `Paths`, a proof that fails) leaves the candidate and goes to the human queue with its reason, and the rest go on; a task approved while a candidate is being tested waits for the next one
  - it survives being stopped: a merge killed at any point (the machine, the network) leaves the base and the claims as they were or fully moved, never between; the next `uak merge` finds the candidate, reads its runs and goes on or starts again, and says which. A test kills it at each step
  - with one task approved it does what a single merge does today, in the same time or less
- **Tests:** approved_tasks_land_in_one_candidate, the_base_is_the_commit_that_was_tested, a_red_candidate_sends_back_only_its_culprit, an_unstable_job_is_recorded_and_not_blamed, a_task_for_the_human_leaves_the_candidate, a_killed_merge_leaves_nothing_between, one_task_is_merged_as_today
- **Verify:** `python3 kit/.uak/tests/test_merge_train.py && python3 kit/.uak/tests/test_row_merge.py`
- **Next step:** the queue and its lock in kit/.uak/bin/lib/review-merge.sh (`enqueue`, `lock`, `finalize`); how it waits for the base's runs today; kit/.uak/bin/lib/github.sh reads the runs of a commit

## UAK-229 · Many agents at once, every order, a merge killed half way: the result is what one agent after another would have made

- **Type:** test
- **Priority:** P0
- **Estimate:** 10 h
- **Depends on:** None
- **Test-First:** no (the task is the test; it passes on what works today and reports what does not)
- **Paths:** kit/.uak/tests/test_parallel_serial.py, kit/.uak/tests/timings/test_parallel_serial.txt
- **Reads:** kit/.uak/bin/lib/regions.py, kit/.uak/bin/lib/review-merge.sh, kit/.uak/bin/lib/claim.sh, kit/.uak/bin/lib/done.sh
- **Acceptance:**
  - one test drives the whole way with real processes on a repository of its own: twelve tasks whose `Paths` meet in every way the kit allows (whole files, functions of one file, rows of one table, new blocks, a file and a directory above it), claimed, built, handed in, reviewed and merged by several identities at the same time, in an order drawn from a seed it prints. Why: every part of the parallel work has its own test and none proves the promise itself; a database calls it serializable: whatever the order, the result must be one that the tasks, done one after another, could have made
  - what must hold after every run, for at least twenty seeds: every task is INTEGRATED exactly once or refused with a reason the kit names; the base holds every change of every integrated task and no line that no task wrote; no line was changed outside the reserve of the task that changed it; the final files are the same as merging the same tasks one by one in the order they were integrated; the claims branch and the base agree (no task INTEGRATED whose change is not in the base, none in the base and not INTEGRATED)
  - it is also stopped on purpose: a claim, a hand-in and a merge are killed at a point drawn from the seed, and after the next command the same things hold; two merges started at the same instant never both write the base
  - when something does not hold, the test fails with the seed and the smallest order that shows it, and the task ends there: the defect is written up for a task of its own, and the case is left failing under a name that says so only when the human says to keep it; nothing of the engine is changed here
  - it runs within the time its shard has; where the whole set is too slow for every push, a short set of seeds runs always and the long one says how to run it
- **Tests:** any_order_gives_what_one_after_another_gives, no_line_outside_a_reserve_is_changed, the_board_and_the_base_agree, a_killed_step_leaves_nothing_between, two_merges_at_once_write_the_base_once
- **Verify:** `python3 kit/.uak/tests/test_parallel_serial.py`
- **Next step:** how kit/.uak/tests/test_row_merge.py and test_region_claims.py build a repository with a claims branch and run two tasks to the merge; the kit's helpers for a temporary remote
