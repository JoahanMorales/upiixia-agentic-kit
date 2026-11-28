## UAK-206 · `plan --check` says which files a task will need and does not name, and when a task is too wide

- **Type:** feature
- **Priority:** P0
- **Estimate:** 4 h
- **Depends on:** UAK-204
- **Paths:** kit/.uak/bin/lib/plan.sh, kit/.uak/bin/lib/hints.sh, kit/.uak/docs/CLI.md, kit/.uak/docs/WHY.md, kit/.uak/tests/test_plan_check.py, kit/.uak/tests/timings/test_plan_check.txt
- **Acceptance:**
  - `uak plan FILE --check` (and the publish, as a warning that does not stop it) prints, per task, the files the task's own text points at and its Paths do not hold: a kit command named in the Acceptance or the Tests (`uak wait`, `uak status`…) whose implementing file, as `kit/.uak/bin/lib/commands.tsv` gives it, is not in Paths; and a file of the repository written in backticks in the Acceptance that is not in Paths. A file named only in `Next step`, or after "read", is not reported. Each line names the task, the file and the words that point at it. Why: on 2026-11-28 two tasks stopped before any code because their plans left out the files their own criteria named (UAK-201: the option parser and the reviewer files; UAK-204: `wait.sh`, `status.sh` and the parser), and over 162 tasks, 36 of the 65 amends that could be compared added Paths; tasks amended after the claim were rejected 65 % of the time against 32 % for the rest
  - a task with more than four Paths that are not tests, timings or documents gets one line that says so and gives the number. Why: over the same 162 tasks, those with 1 to 4 Paths were rejected 27 % of the time and those with 5 to 8, 54 %
  - both are warnings with the word `WARN`: the check still ends `OK plan --check` when nothing else is wrong, a plan with no such case prints nothing new, and the check does not take more than 300 ms longer on a plan of twenty tasks
- **Tests:** a_command_named_without_its_file_is_reported, a_file_named_in_acceptance_is_reported, next_step_and_read_are_not_reported, a_wide_task_is_reported, a_clean_plan_prints_nothing_new, warnings_do_not_stop_the_publish
- **Verify:** `python3 kit/.uak/tests/test_plan_check.py`
- **Next step:** `plan_check_run` in kit/.uak/bin/lib/plan.sh; the third column of kit/.uak/bin/lib/commands.tsv gives the file of each command (read it, do not edit it); how a task's fields are read: `task_field` in kit/.uak/bin/lib/backlog.sh (read it)

## UAK-208 · The ledger records what a study of the kit needs: time blocked by a claim, and what CI said when the verdict was given

- **Type:** feature
- **Priority:** P1
- **Estimate:** 5 h
- **Depends on:** UAK-206
- **Paths:** kit/.uak/bin/lib/claim.sh, kit/.uak/bin/lib/review-merge.sh, kit/.uak/bin/metrics, kit/.uak/bin/lib/metrics.py, kit/.uak/docs/CLI.md, kit/.uak/docs/WHY.md, kit/.uak/tests/test_metrics.py, kit/.uak/tests/timings/test_metrics.txt
- **Acceptance:**
  - a refused claim leaves a record: which task was refused, which task held what (file or region), and when; `uak metrics --trend` gives, per week, the hours tasks waited for another task's claim (from the first refusal to the claim that succeeded) and the three files or regions most waited for. Why: on 2026-11-28 a reading of the whole ledger (162 tasks, 516 claim-hours) could not say how long tasks waited for a file another task held, which is the number that says whether region claims (UAK-204) made the work faster
  - a verdict records what the forge's checks said for the reviewed commit at that moment: `green`, `red`, `running` or `unknown` (no forge, no network, or the call took more than 5 s; the review is never delayed or refused for it); `uak metrics --trend` gives, per week, how many rejects were given on a green commit. Why: the same reading found that 41 of 57 rejects that named a real defect were on a commit whose checks are green today, but the checks were read weeks later, not when the reviewer looked
  - the claims that showed lessons and the cause of each reject are already recorded (UAK-201); `uak metrics --trend --json` gives every number of the trend as data, with the count of tasks behind each, so that a study does not parse sentences
  - nothing changes for a project with no forge; a claim that succeeds at once writes nothing new; `claim` is not slower by more than 100 ms
- **Tests:** a_refused_claim_is_recorded, waiting_hours_are_counted_per_week, verdict_records_the_checks, no_forge_records_unknown, a_slow_forge_does_not_delay_the_review, trend_is_given_as_data
- **Verify:** `python3 kit/.uak/tests/test_metrics.py`
- **Next step:** `check_collisions` in kit/.uak/bin/lib/claim.sh (where a claim is refused); `review_mutate` in kit/.uak/bin/lib/review-merge.sh and `rm_ci_checks` in the same file (how the gate already asks the forge); the trend in kit/.uak/bin/lib/metrics.py; the gate's library is the human's file, so the merge goes to the human

## UAK-207 · A task declares what it reads, and the kit says when that changed under it

- **Type:** feature
- **Priority:** P0
- **Estimate:** 12 h
- **Depends on:** UAK-208
- **Paths:** kit/.uak/bin/lib/plan.sh, kit/.uak/bin/lib/backlog.sh, kit/.uak/bin/lib/done.sh, kit/.uak/bin/lib/review-merge.sh, kit/.uak/bin/lib/regions.py, kit/.uak/bin/lib/hints.sh, kit/.uak/bin/lib/status.sh, kit/.uak/bin/lib/lint.sh, kit/AGENTS.md, kit/.claude/commands/uak-plan.md, kit/.agents/skills/uak-plan/SKILL.md, kit/.gemini/commands/uak-plan.toml, kit/.uak/docs/CLI.md, kit/.uak/docs/WHY.md, kit/.uak/tests/test_read_footprint.py, kit/.uak/tests/timings/test_read_footprint.txt
- **Acceptance:**
  - a task may carry `Reads:` next to `Paths:`: files or regions (`PATH#NAME`, as UAK-204 names them) the task depends on and does not change. `Reads` never blocks a claim and never overlaps anything: two tasks may read what a third writes. A region that does not exist in the base is refused at `plan` as a `Paths` region is. Why: regions (UAK-204) check what a task writes; WHY.md says they do not protect two regions that depend on each other's behaviour, and the published work nearest to this validates what was read only per file (STORM, 2026). A task that calls a function another task changed while it worked finds out at the merged smoke, after review, or not at all
  - `uak done` compares each region the task reads between the base when the task was claimed and the base now: for one that changed it prints one line, `READ-CHANGED PATH#NAME by UAK-NNN (owner)`, with the command that shows the change, and the record of the hand-in lists them; the hand-in is not refused. `uak status --task ID` shows the same at any time
  - the gate does the comparison again between the base the review saw and the base it lands on: when a read region changed after the approval, the record of the merge says `Reads-Changed:` with the regions, the gate runs the smoke and Verify on the merged result as it always does, and the reviewer and the author get one message each; the merge is not refused for it. The kit says plainly, in WHY.md, that this is a check of what was declared: a dependency nobody declared is still found only by the smoke
  - `uak done` proposes what was not declared: for a hand-in whose diff, inside the task's own regions, names a function or class of the repository outside the task's Paths and Reads (found by name with the parser of UAK-204, in Python, shell and JavaScript), it prints up to five lines `READS? PATH#NAME` as a suggestion for the next plan; it never changes the task
  - the plan command of each coding tool tells the planner to write `Reads` for what a task calls and does not own (the Claude Code file is the source; the others are regenerated with `python3 scripts/gen_harness.py`); `uak lint` accepts the field
  - nothing changes for a task with no `Reads`; `done` is not slower by more than 300 ms for a task that reads ten regions; a kit older than this one ignores the field
- **Tests:** reads_never_block_a_claim, a_missing_read_region_is_refused_at_plan, done_reports_a_read_region_that_changed, done_names_who_changed_it, the_gate_records_reads_changed_after_approval, the_merge_is_not_refused, undeclared_reads_are_suggested, a_task_without_reads_is_unchanged
- **Verify:** `python3 kit/.uak/tests/test_read_footprint.py && python3 kit/.uak/tests/test_region_claims.py && python3 kit/.uak/tests/test_merge_engine_policy.py`
- **Next step:** how `Paths` are read and normalised (`task_field`, `normalize_paths` in kit/.uak/bin/lib/backlog.sh) and how a region's text is found in a version of a file (kit/.uak/bin/lib/regions.py); `done_region_check` in kit/.uak/bin/lib/done.sh and `rm_region_check` in kit/.uak/bin/lib/review-merge.sh; the base of the claim is in the task's record; the gate's library is the human's file, so the merge goes to the human
