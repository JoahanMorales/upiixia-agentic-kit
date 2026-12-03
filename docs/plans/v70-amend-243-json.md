# v7.0 follow-ups 2 amend: UAK-243 holds the function that builds the JSON

## UAK-243 · The offer of a task ahead can be read by a program, and its row cites a measure that exists

- **Type:** improvement
- **Priority:** P2
- **Estimate:** 2 h
- **Depends on:** UAK-233
- **Paths:** kit/.uak/bin/uak-coordination#coord_next, kit/.uak/bin/lib/json.sh#json_run, kit/.uak/bin/lib/done.sh#integrate_mutate, kit/.uak/docs/WHY.md, kit/.uak/tests/test_claim_ahead_next.py, kit/.uak/tests/timings/test_claim_ahead_next.txt
- **Reads:** kit/.uak/bin/lib/status.sh, kit/.uak/bin/lib/claim.sh, kit/.uak/tests/test_claim_ahead.py
- **Test-First:** yes
- **Acceptance:**
  - `uak next --json` answers an offer ahead with code `ok` and nothing but the text to tell it from a plain offer (the reviewer of UAK-233, 2026-12-03): the JSON carries the task, the dependency it stands on and that it is ahead, in fields a program reads
  - a task whose Priority is not P0, P1 or P2 is never offered ahead, and nothing says why: either it is offered after those, or `uak next` says in one line that it is not offered ahead and why. The author picks one, says which in the hand-in, and the test holds it
  - the note of `integrate` says "before they were merged" for one dependency: singular for one, plural for more
  - the row of WHY.md says "the metrics of 2026-12-01 read 89 hours" and no file of the repository holds that measure: the row keeps a number only if the hand-in shows the command that gives it today, on this repository's claims, and then the row says the date of THAT measure; else the number goes and the row says what was seen (tasks waited for dependencies that were only in review) with the two task ids
  - no test of this file fails when `ahead_commits_note` always says "rejected" (only an older file notices): a case of this file holds the sentence of the plain case ("reviewed as")
  - the JSON of a command is built by `json_run`, which prints a fixed set of keys: the offer ahead is one more key (`ahead`, with the task, the dependency and its commit), present only for an offer ahead, so nothing that reads today's JSON changes (the author, 2026-12-03)
- **Tests:** an_offer_ahead_is_told_apart_in_json, a_task_of_no_listed_priority_is_answered, one_open_dependency_is_said_in_the_singular, the_plain_case_says_reviewed_as
- **Verify:** `python3 kit/.uak/tests/test_claim_ahead_next.py && python3 kit/.uak/tests/test_claim_ahead.py`
- **Next step:** the loop of `coord_next` in kit/.uak/bin/uak-coordination that makes the offer ahead (the `Ahead:` line); the NOTE of `integrate_mutate` in kit/.uak/bin/lib/done.sh; the row "Starting ahead" of kit/.uak/docs/WHY.md
