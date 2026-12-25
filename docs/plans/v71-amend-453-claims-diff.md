# v7.1 amend: UAK-453 also holds `scripts/claims_diff.py#compare`

The digest section is a deliberate difference between the engines.

## UAK-453 · `uak digest` lists what waits on a person: approvals not merged, the human queue, the freeze, branches already on main, and commits outside any task

- **Type:** feature
- **Priority:** P1
- **Estimate:** 5 h
- **Depends on:** -
- **Paths:** kit/.uak/bin/lib/status.sh#print_digest,#new:digest_waiting, kit/.uak/tests/test_digest_waiting.py, kit/.uak/tests/timings/test_digest_waiting.txt, scripts/claims_diff.py#compare
- **Reads:** kit/.uak/bin/lib/github.sh, kit/.uak/bin/lib/done.sh#find_merge_commit, kit/.uak/bin/wt
- **Test-First:** yes
- **Acceptance:**
  - what was seen (2026-12-16, main 2f26f717b): `print_digest` lists REVIEW and BLOCKED tasks with their Next, stalled tasks, merges not yet reviewed, messages for humans and capacity (status.sh:368-456); it does not tell an approved task from one waiting for a reviewer, and says nothing of the human queue, of tasks the freeze blocks, of a task whose branch is already on main, or of commits on main that belong to no task. In the largest project the orchestrator called `uak status` 56 times through `grep`, `cut` and `awk` to find "approved, not merged", "AVAILABLE" and "EXPIRED"; one older project ended with 9 tasks open in the ledger whose pull requests were merged; in another about 120 of 155 commits on main were made outside any task
  - after: the digest begins with "Waiting on a person or a lead", one line each with the exact command, ordered by what unblocks most: approved and not merged (with the line to read and run: merge ID), entries of the human queue with their reason, tasks the freeze blocks (`allow`), tasks whose branch tip is an ancestor of the local `origin/BASE` while the ledger says CLAIMED, REVIEW or AVAILABLE (`uak integrate ID`), and "N of the last 50 commits on BASE belong to no task" when N > 0 (a commit belongs to a task when a task record names it as Merge-Commit or it is reachable only through one); worktrees of integrated tasks with no uncommitted change (`bash .uak/bin/wt rm ID`)
  - at most 15 lines (", and N more" after); no forge call; nothing is written
  - the test: a ledger with one approved task, one human-queue entry, one freeze-blocked task, one task merged on the base by hand while REVIEW, two commits on the base outside any task and one clean integrated worktree prints each line once, in that order
  - (amend 2026-12-21, asked by the author) the new section of the digest is a deliberate difference from the old engine, and test_claims_perf.py (old and new engines print the same) compares the digest. The task holds `scripts/claims_diff.py#compare` for this only: it requires the new lines under the title and compares every other line as before, as UAK-178 and UAK-452 did for theirs; no existing test line changes
- **Tests:** approved_unmerged_is_listed_first, the_human_queue_is_listed, freeze_blocked_tasks_are_listed, a_branch_on_main_is_named_with_integrate, commits_outside_tasks_are_counted, clean_integrated_worktrees_are_listed
- **Verify:** `python3 kit/.uak/tests/test_digest_waiting.py`
- **Next step:** the first loop of `print_digest` in kit/.uak/bin/lib/status.sh
