# v7.0 amend: UAK-294 holds the constants that pin the old sentence

Three older tests compare the human hint byte for byte, so the sentence this task must change cannot change without them. One more message, in the same file as a region the task holds, says the old sentence. The author asked for both.

## UAK-294 · Every message that says "any agent records a merged pull request" says the condition

- **Type:** improvement
- **Priority:** P2
- **Estimate:** 2 h
- **Depends on:** UAK-274, UAK-276, UAK-277, UAK-278, UAK-280, UAK-287
- **Paths:** kit/.uak/bin/lib/claim.sh#check_dependencies,#claim_ahead_check, kit/.uak/bin/lib/review-merge.sh#rm_human_hint, kit/.uak/bin/lib/commands.tsv, kit/.uak/docs/CLI.md#row:integrate, kit/.uak/tests/test_integrate_condition_words.py, kit/.uak/tests/test_merge_human_names_land.py#BY_HAND,#OLD, kit/.uak/tests/test_generated_conflict.py#PLAIN_OUT, kit/.uak/tests/test_row_merge.py#PLAIN_OUT, kit/.uak/tests/timings/test_integrate_condition_words.txt
- **Reads:** kit/.uak/bin/lib/done.sh, scripts/gen_registry.py
- **Test-First:** yes
- **Acceptance:**
  - the review of UAK-260 (2026-12-03) found the rule said without its condition: the `dependency-in-review` refusal of `check_dependencies` ("If its PR is already merged, any agent can run: uak integrate"), the human-queue hint of `rm_human_hint` ("then any agent runs: bash .uak/bin/uak integrate ID"), and the `integrate` row of commands.tsv, from which the command index of CLI.md is generated ("any agent records a task whose approved SHA is already in main"). After: each says it in the words of UAK-287: an agent records it when the merged commit has an approval; otherwise a human records it, and the line of the human with `--reason`. `rm_human_hint` keeps UAK-277's `land` line first
  - commands.tsv is regenerated into CLI.md (`python3 scripts/gen_registry.py`; `--check` passes); the blocks other tasks added to commands.tsv are kept as they are
  - the first words, exit codes and UAK_CODE of the two messages stay; the cases of test_merge_human_names_land.py pass unchanged
  - (amend 2026-12-05, asked by the author) the hint of `rm_human_hint` is compared byte for byte by three older tests: the constants BY_HAND and OLD of test_merge_human_names_land.py and PLAIN_OUT of test_generated_conflict.py and of test_row_merge.py. Those constants take the new sentence and nothing else in the three files changes: the comparisons stay whole-output comparisons. The message of `claim_ahead_check` in claim.sh says the same old sentence ("any agent can run: uak integrate") and takes the condition too; words only, no behaviour
- **Tests:** the_dependency_refusal_says_the_condition, the_human_queue_says_the_condition, the_registry_row_says_the_condition
- **Verify:** `python3 kit/.uak/tests/test_integrate_condition_words.py && python3 kit/.uak/tests/test_merge_human_names_land.py`
- **Next step:** the `dependency-in-review` line of `check_dependencies` in kit/.uak/bin/lib/claim.sh; `rm_human_hint` after UAK-277; the `integrate` row of kit/.uak/bin/lib/commands.tsv
