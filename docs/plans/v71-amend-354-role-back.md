# v7.1 amend: UAK-354 after UAK-387, and every refusal about the role

The entry point has no line to spare.

## UAK-354 · The reviewer role can be taken back, and every refusal about it names the human's command

- **Type:** feature
- **Priority:** P1
- **Estimate:** 5 h
- **Depends on:** UAK-387 (kit/.uak/bin/uak)
- **Paths:** kit/.uak/bin/lib/review-merge.sh#register_reviewer_mutate,#review_mutate,#new:unregister_reviewer_mutate,#rm_coord_mutate, kit/.uak/bin/uak, kit/.uak/bin/lib/security.sh#secret_exception_action, kit/.uak/bin/lib/commands.tsv#new:block:cmd-unregister-reviewer, kit/.uak/docs/CLI.md#row:register-reviewer,#new:row:unregister-reviewer, kit/.uak/bin/lib/status.sh#next_for_role, kit/.uak/tests/test_reviewer_role_back.py, kit/.uak/tests/timings/test_reviewer_role_back.txt
- **Reads:** kit/.uak/bin/lib/review-merge.sh#registered_reviewer,#review_identity_eligible, kit/.uak/bin/lib/claim.sh#retire_mutate, kit/.uak/tests/test_next_reviewer.py, kit/.uak/tests/test_reviewer_next.py
- **Test-First:** yes
- **Acceptance:**
  - what was seen (note of 2026-12-04, v6.13: "Setup registered every agent as reviewer; registered reviewers get no implementation work, so with 14 AVAILABLE tasks no agent can claim one, and there is no unregister command"; note of 2026-12-15, v6.13: "review --start refused for a fresh reviewer identity … brief --for review could say up front that the reviewer must be registered and print the command for the human"; 11 refusals "The reviewer needs an active own claim or a registered role." in the harvest, v5.3 to v6.13; read on main 0349420): `grep -n unregister kit/.uak/bin/lib/commands.tsv` finds nothing; `register_reviewer_mutate` only writes roles/reviewers/NAME.md; `next_for_role` tells a registered reviewer "it is offered reviews, never implementation work"; `review_mutate` refuses with that one sentence and no command
  - after: `UAK_HUMAN=NAME UAK_AGENT= bash .uak/bin/uak unregister-reviewer NAME...` (from the main checkout, a human only, the same rules as register-reviewer) removes roles/reviewers/NAME.md for each name; an identity without the role is offered implementation work by `next` again; an identity with no role is "OK, had no role", not an error
  - register-reviewer, when after it every identity seen on claims (meta/agents) and not retired holds the role, adds one line: nobody is offered implementation work now, and the human's unregister line
  - `next` for a registered reviewer with nothing to review while the backlog has AVAILABLE tasks names the human's unregister line for that identity (inside next's 15-line budget)
  - the refusal of `review` names both ways: claim a task with `bash .uak/bin/wt new ID`, or a human registers this identity: the exact register-reviewer line with its name. The first words of the refusal and its UAK_CODE stay as they are
  - this task touches the gate's library: the merge goes to the human
  - (amend 2026-12-23, found by the author) kit/.uak/bin/uak may hold 330 lines (test_v511.py) and is at 330 with UAK-387: no new block, the two arms `register-reviewer)` take the new word too. The two other refusals about the role (the exception of the secret scan; the merge of another agent's task) name the human's register line as `review` does, first words and code as they are. An approval already given stands: the command says so in one line and names `retire`, which voids it. A review in progress of an identity that is no longer eligible gives its lock back at once. The guard already asks for this command (UAK_HUMAN); its sentence that lists the human's commands is a follow-up
- **Tests:** unregister_takes_the_role_back, only_a_human_unregisters, registering_everyone_is_said, next_names_the_way_back, the_review_refusal_names_both_ways
- **Verify:** `python3 kit/.uak/tests/test_reviewer_role_back.py && python3 kit/.uak/tests/test_next_reviewer.py && python3 kit/.uak/tests/test_reviewer_next.py`
- **Next step:** `register_reviewer_mutate` in lib/review-merge.sh (the new mutation removes what it writes); the `land-args` block of kit/.uak/bin/uak shows how a new command's arguments are added
