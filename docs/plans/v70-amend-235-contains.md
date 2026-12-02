# v7.0 follow-ups amend: UAK-235 after its second review

## UAK-235 · A task with no pull request is not counted as one

- **Type:** bug
- **Priority:** P2
- **Estimate:** 2 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/lib/dash.py#checks_refresh,#un_empty,#task_prs,#un_checks, pages/dash/js-21-live.js, kit/.uak/tests/test_dashboard_checks_pr.py, kit/.uak/tests/timings/test_dashboard_checks_pr.txt
- **Acceptance:**
  - `checks_refresh` takes any text in a task's `PR` field as a pull request: `-`, `none` and a branch name make the Checks component say "no forge" for a project whose tasks have no pull request at all, and the empty state of the card gives the wrong command (seen while reviewing UAK-216, 2026-12-01). A pull request is a URL of a forge or a number; anything else is none, in `checks_refresh` and in `un_empty`, through one function
  - the test gives each value (`-`, `none`, a branch, empty, a number, a URL of each forge the kit knows) and the state the card shows for it
  - `un_empty` only receives a sentence and cannot see the tasks; `un_checks` hands them to it, one line, so the card's empty state asks the same function. Why (the author, 2026-12-02): the hand-in was refused because that line is in `un_checks`, which was not in the Paths
  - a field that holds an address (`scheme://…`) that is not a pull request the kit can read (a merge request of another forge, a pull request of another GitHub host, a GitHub pull request address with `/files`, a query or a fragment) is not "no pull request": the engine stores any `https://…` a task hands in, and for such a project the card said, truly, that checks are read from GitHub pull requests and no open task links one in that form (`no_forge`); it keeps saying so. Only what is not an address at all (`-`, `none`, a branch name, empty) is "no pull request". Three answers, from the one function: a pull request the kit reads, an address it cannot read, none. The page's own rule (`ckIsPr` in the dashboard's parts) already tells them apart and must agree with it on every row of the test's table. Why (the reviewer, 2026-12-02): the first version turned every address it could not read into "No task has an open pull request", which is false for a project whose merge requests are on another forge; the plan's own sentence "anything else is none" was wrong
  - a field that HOLDS an address without being exactly one (two pull request addresses, an address followed by a note, an address with a space in it) is an address the kit cannot read, not "none": the engine stores it, and "No task has an open pull request" is false for a person who pasted two real ones (the reviewer, 2026-12-02, second round). The rule is the same in the engine and in the page (`ckIsPr` in `pages/dash/js-21-live.js`, now in the Paths): the field contains `scheme://` followed by something. The test file's result line counts the cases it skipped (`failed=N skipped=K`), as the root `AGENTS.md` asks of a case that needs node or a browser
- **Tests:** a_dash_is_not_a_pull_request, each_value_gives_its_state
- **Verify:** `python3 kit/.uak/tests/test_dashboard_checks_pr.py`
- **Next step:** `checks_refresh` and `task_prs` in kit/.uak/bin/lib/dash.py (the `any_pr` line); `un_empty` for the card's empty state
