# v7.0 follow-ups amend: UAK-235 gets `un_checks`

## UAK-235 · A task with no pull request is not counted as one

- **Type:** bug
- **Priority:** P2
- **Estimate:** 2 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/lib/dash.py#checks_refresh,#un_empty,#task_prs,#un_checks, kit/.uak/tests/test_dashboard_checks_pr.py, kit/.uak/tests/timings/test_dashboard_checks_pr.txt
- **Acceptance:**
  - `checks_refresh` takes any text in a task's `PR` field as a pull request: `-`, `none` and a branch name make the Checks component say "no forge" for a project whose tasks have no pull request at all, and the empty state of the card gives the wrong command (seen while reviewing UAK-216, 2026-12-01). A pull request is a URL of a forge or a number; anything else is none, in `checks_refresh` and in `un_empty`, through one function
  - the test gives each value (`-`, `none`, a branch, empty, a number, a URL of each forge the kit knows) and the state the card shows for it
  - `un_empty` only receives a sentence and cannot see the tasks; `un_checks` hands them to it, one line, so the card's empty state asks the same function. Why (the author, 2026-12-02): the hand-in was refused because that line is in `un_checks`, which was not in the Paths
- **Tests:** a_dash_is_not_a_pull_request, each_value_gives_its_state
- **Verify:** `python3 kit/.uak/tests/test_dashboard_checks_pr.py`
- **Next step:** `checks_refresh` and `task_prs` in kit/.uak/bin/lib/dash.py (the `any_pr` line); `un_empty` for the card's empty state
