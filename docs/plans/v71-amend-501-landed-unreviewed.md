# v7.1 amend: UAK-501, what landed beyond the approved commit is recorded as unreviewed

Why: follow-up of UAK-358 (2026-12-24): on the gated path a task approved at one commit, with more merged into it afterwards, was recorded as reviewed.

## UAK-501 · What landed with an approved task and was not in its approved commit is recorded as unreviewed on the gated path too

- **Type:** bug
- **Priority:** P0
- **Estimate:** 4 h
- **Depends on:** UAK-358
- **Paths:** kit/.uak/bin/lib/done.sh#new:integrate_landing,#new:integrate_name_landed,#new:integrate_approval,#integrate_normal,#integrate_mutate,#integrate_approved_ancestor,#done_mutate, kit/.uak/docs/PROTOCOL.md, kit/.uak/tests/test_integrate_carried.py, kit/.uak/tests/timings/test_integrate_carried.txt
- **Reads:** kit/.uak/bin/lib/done.sh#integrate_name_unreviewed, kit/.uak/bin/lib/review-merge.sh, kit/.uak/tests/test_integrate_unreviewed.py
- **Test-First:** yes
- **Acceptance:**
  - What was seen: a task in REVIEW is approved at a commit; its branch then merges another branch that nobody reviewed; the result reaches the base with a merge commit. `uak integrate` records `Reviewer:` and no `Unreviewed`, in sprint and in marathon. The same false record comes from `uak integrate --integrated COMMIT`, from `uak done --integrated COMMIT`, from commits pushed after `done` whose branch was deleted, and from a change by hand inside the merge commit on the base.
  - After: whatever reached the base and was neither in the approved commit, nor in the base before, nor only brought by a clean merge of the base, is recorded as PROTOCOL.md's row "an approval of an older SHA": `Integrated-Outside: yes`, `Approval: REVIEWER@SHA`, `Unreviewed: yes`, no `Reviewer`, with the commits named; in marathon an agent is refused and a human gives `--reason`. `uak done --integrated` refuses and names `uak integrate`.
  - Accepted, and said in PROTOCOL.md: a branch with a merge of the base after its approval that was moved onto the base with no merge commit, or landed in parts, is recorded as unreviewed; so is a conflict that somebody resolved inside the merge commit on the base.
  - An approved task, with or without clean merges of the base after the approval, squashed or not, is recorded as before. `integrate_name_unreviewed` of UAK-358 is not changed.
  - No line of an existing test changes.
- **Tests:** another_branch_merged_after_the_approval_is_named, naming_the_commit_credits_nobody, a_merge_waits_for_a_review_of_the_new_tip, commits_of_a_deleted_branch_are_named, a_change_inside_the_merge_on_main_is_named, each_landing_is_read, an_approved_task_is_recorded_as_before, a_branch_moved_to_main_after_its_merge_is_credited, what_landed_is_told_apart
- **Verify:** `python3 kit/.uak/tests/test_integrate_carried.py`
- **Next step:** `integrate_normal` in kit/.uak/bin/lib/done.sh; patches and notes are with the maintainer
