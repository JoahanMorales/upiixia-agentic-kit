# v7.0 amend: UAK-288 holds `integrated_event` of metrics.py

The review after the merge writes one event in the INTEGRATED state, as the plan asks. metrics.py reads the last event in that state as the integration, so the metrics and the autopsy of the task would become false. The author asked for the one region that reads it.

## UAK-288 · A reviewer reviews work after it was merged without a review

- **Type:** feature
- **Priority:** P0
- **Estimate:** 4 h
- **Depends on:** UAK-287
- **Paths:** kit/.uak/bin/lib/review-merge.sh#review_mutate,#new:review_after_merge,#new:review_after_target, kit/.uak/bin/lib/metrics.py#integrated_event, kit/.uak/docs/CLI.md#row:review, kit/.uak/tests/test_review_after_merge.py, kit/.uak/tests/timings/test_review_after_merge.txt
- **Reads:** kit/.uak/bin/lib/claim.sh, kit/.uak/bin/lib/messages.sh, kit/.uak/bin/lib/done.sh, kit/.uak/tests/test_v55.py
- **Test-First:** yes
- **Acceptance:**
  - after UAK-287 a record says `Unreviewed: yes`, and nothing lets anyone review that code: `review_mutate` has no case for an INTEGRATED task (read 2026-12-04; what it does there today was not run, and the hand-in shows it). The human decided (2026-12-03) that it is reviewed after the merge by a reviewer agent. After: `uak review ID --start` and `uak review ID --sha SHA --verdict approve|reject` on an INTEGRATED task whose record has `Unreviewed: yes` and no `Reviewed-After-Merge` is a review after the merge. `--start` takes the review lock as today and prints the commit to review and the one diff command that shows the merged work (`git diff A B` with the record's Task-Base and Task-Tip, or the merge commit's first parent and the merge commit when Task-Base is not there)
  - `--sha` must be the record's `Task-Tip` or its `Merge-Commit` (7 or more characters); anything else is refused with both values. The reviewer passes the rule of a normal review, unchanged: not the record's `Owner` (for a task never claimed that is who recorded it), an identity `review_identity_eligible` accepts, the review lock of another reviewer respected (`own-review`, `review-locked` and their first words)
  - an approve writes `Reviewed-After-Merge: approve by NAME at SHA` (SHA short, with the time), one event, and one message to the task and to `human`. `Unreviewed: yes`, `Approval` and `Recorded-By` stay: they say how the code reached the base
  - a reject needs `--cause` as today, writes `Reviewed-After-Merge: reject by NAME at SHA`, and opens a follow-up with the reviewer's note as its title (`followup_mutate`, as `uak followup ID --title TEXT`; the record names the new task). Where the follow-up is refused (`Plan-Channel` is not claims) the reject is still recorded and the message to `human` holds the note and says a plan adds the task. The human hears every reject after the merge in one message
  - nothing is blocked and nothing moves back: the task stays INTEGRATED, its dependents stay free, `reviews/ID.md` (the review before the merge, a reject a human merged over included) is not changed. A second verdict after the merge is refused with the first one named
  - a review of a task in REVIEW is exactly today's: the cases of test_v55.py and every existing review test pass unchanged; `review_mutate` gains only the line that sends the INTEGRATED case to `review_after_merge`. The `review` rows of CLI.md say the case
  - (amend 2026-12-05, asked by the author) the event of a review after the merge is written in the task's worklog with the state INTEGRATED, and `integrated_event` of metrics.py takes the last event in that state as the integration: without a change `uak metrics --task ID` and autopsy would name the reviewer and the review's time as the integration. `integrated_event` skips the events of a review after the merge; a row shows the integration's agent, time and counts are the same before and after such a review
- **Tests:** an_unreviewed_merge_can_be_reviewed_after, the_author_cannot_review_after_the_merge, an_approve_after_the_merge_is_recorded, a_reject_after_the_merge_opens_a_followup, a_reject_without_claims_plans_tells_the_human, a_second_verdict_after_the_merge_is_refused, a_reviewed_task_is_not_reviewed_again
- **Verify:** `python3 kit/.uak/tests/test_review_after_merge.py && python3 kit/.uak/tests/test_v55.py`
- **Next step:** the first lines of `review_mutate` (`RECORD=$(task_file)`, the owner check) in kit/.uak/bin/lib/review-merge.sh; `followup_mutate` in kit/.uak/bin/lib/claim.sh (call it, do not edit)
