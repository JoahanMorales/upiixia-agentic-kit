# v7.0 amend: UAK-277 names `land` only where land works

The first review ran the hint's command in a project with no required checks: land refused. The plan said every place shows the land line; a hint must be true, so this amend makes the rule conditional and adds the missing state.

## UAK-277 · The human queue names `land`

- **Type:** improvement
- **Priority:** P1
- **Estimate:** 1 h
- **Depends on:** UAK-276
- **Paths:** kit/.uak/bin/lib/review-merge.sh#rm_human_hint, kit/.uak/tests/test_merge_human_names_land.py, kit/.uak/tests/timings/test_merge_human_names_land.txt
- **Reads:** kit/.uak/bin/lib/done.sh, kit/.uak/tests/test_land.py, kit/.uak/tests/test_review_merge.py
- **Test-First:** yes
- **Acceptance:**
  - `MERGE_HUMAN` ends with "HUMAN: review the reason; if the PR is fine, merge it on the forge, then any agent runs: bash .uak/bin/uak integrate ID" (`rm_human_hint`, read 2026-12-03): the three manual steps of the maintainer's ten landings. After UAK-276: the hint names `UAK_HUMAN=NAME bash .uak/bin/uak land ID --reason "…"` as the one command, with the task filled in, and keeps the manual way in one line; its first words stay, and the generated-file, row and conflict hints after it are unchanged
  - every place that prints `MERGE_HUMAN` with the hint (a single merge, a task left out of a candidate, a dropped candidate) shows the same line
  - (amend 2026-12-05, review round 1) the land line is shown only where `uak land` would work for that task as the gate sees it: the task has a pull request, the reason is one of the gate's own findings that land does not refuse, AND the checks to require are known (branch protection on the base or `Merge-Engine-Checks` in PROJECT.md: without them land refuses with "needs the checks to require"); in every other state the hint is main's single line, unchanged. A hint never names a command that will refuse. A case runs the gate in a project with no required checks and shows main's line there; where the land line is shown, the test runs it as printed and the task becomes INTEGRATED
- **Tests:** merge_human_names_land, every_merge_human_hint_is_the_same
- **Verify:** `python3 kit/.uak/tests/test_merge_human_names_land.py`
- **Next step:** `rm_human_hint` in kit/.uak/bin/lib/review-merge.sh and its callers (`rm_train_build`, `rm_train_human`, `merge_run_gate`)
