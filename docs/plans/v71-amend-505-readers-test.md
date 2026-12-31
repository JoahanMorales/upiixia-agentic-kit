# v7.1 amend: UAK-505 changes the lines of test_box_branch_readers.py that held the rule it replaces

Why: that test of main asserts that of a token file on both branches only the newer one is read, which is the defect; the plan did not name the file.

## UAK-505 · A publish of tokens keeps the rows of the tasks that left its window, and the dashboard reads the older file too

- **Type:** bug
- **Priority:** P1
- **Estimate:** 4 h
- **Depends on:** none
- **Paths:** kit/.uak/bin/tokens#publish_rows,#new:kept_rows, kit/.uak/bin/lib/dash.py#snapshot, kit/.uak/docs/WHY.md#new:row:UAK-505, kit/.uak/tests/test_tokens_kept_rows.py, kit/.uak/tests/timings/test_tokens_kept_rows.txt, kit/.uak/tests/test_box_branch_readers.py
- **Reads:** kit/.uak/bin/tokens#scan_local,#fold,#plain_rows,#team_rows,#report, kit/.uak/bin/lib/box.sh, kit/.uak/bin/lib/status.sh, kit/.uak/tests/test_tokens_window.py, kit/.uak/tests/test_tokens_publish_reach.py, kit/.uak/tests/test_tokens_coverage.py
- **Test-First:** yes
- **Acceptance:**
  - what was seen (2026-12-30, main b060a8021): `uak tokens --publish` writes claims-box:tokens/MACHINE.md from the scan of the last 30 days alone and replaces the file (its header says "one file per machine, replaced"). The harness deletes its transcripts after about 30 days (the oldest one on the machine was 18 days old), so a later scan cannot bring an older task back. The file published that day held 261 of the 454 tasks of the project; the file of the same machine still on the branch claims (stamped 2026-12-15) holds 107 of the missing 193, and the dashboard drops it: for a token file on both branches `snapshot` of dash.py keeps only the newer one
  - after, the publish: before writing, `publish_rows` reads the machine's own file as it is published now (claims-box, and the one on claims when claims-box has none or lacks a task), and the new file holds, for every task that is not `main`: each row of the new scan, and each published row whose key (task, harness, model, scope, step) the new scan does not have. Where both have the key, the row with the larger sum of its four counts stays (a task that is half out of the window never goes down). The rows of `main` are the new scan's alone
  - after, the file says what it is: its first line keeps the form `# Tokens · machine M · updated STAMP · …` that dash.py and status.sh read, and one more line says that rows of tasks are kept from earlier publishes and `main` is the last N days. A kept row is byte for byte the published one; a published line that is not a row of the known form (a wrong count of fields, a count that is not a number, a key with a control byte) is dropped, never copied
  - after, the dashboard: for a token file of one machine on both branches, `snapshot` reads the rows of both under the same rule (per key the larger; `main` from the newer file alone), so the 107 tasks show their tokens again without anyone publishing
  - a failed read of the earlier file (no remote, no branch, no file) is not a failed publish: the scan alone is published, as today, and the black box line of a failed publish is unchanged
  - `uak tokens`, `--team`, `--by`, `--since`, `--json` and `--budget-check` print what they print on main for a file without kept rows; the publish costs at most one more `git fetch` of the two branches and no process per row
  - every case of test_tokens_window.py, test_tokens_publish_reach.py and test_tokens_coverage.py passes unchanged
  - amended 2026-12-30: tests of main that change: test_box_branch_readers.py held the rule this task replaces (a token file on both branches: the newer one alone). Four fixture lines make the older copies' rows `main` rows (still the newer file's alone) and six assertion lines follow; no case is removed and no other line of it changes
  - amended 2026-12-30: the line that says rows are kept is written only when a row was kept, and the first line stays byte for byte main's (test_box_branch_links.py and test_tokens_switch.py hold them); when the merge itself fails nothing is published and the reason is said, because the published file is the only copy of the old rows
- **Tests:** a_task_out_of_the_window_keeps_its_rows, a_task_half_in_the_window_never_goes_down, main_is_the_new_scan_alone, a_line_that_is_no_row_is_not_copied, the_dashboard_reads_both_branches, no_earlier_file_publishes_the_scan
- **Verify:** `python3 kit/.uak/tests/test_tokens_kept_rows.py && python3 kit/.uak/tests/test_tokens_window.py && python3 kit/.uak/tests/test_tokens_publish_reach.py`
- **Next step:** `publish_rows` of kit/.uak/bin/tokens (where it writes `tokens/$(machine).md` into the fresh clone of claims-box: the earlier file is already there), then the `tokens/` branch of `snapshot` in kit/.uak/bin/lib/dash.py
