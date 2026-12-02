# v7.0: the first task that rides the merge train

One small task that touches no file of the kit's engine, so that the gate of this repository lands it by itself through the
merge train (UAK-228): a candidate branch, one run of the forge, the base moved to the tested commit. Everything merged so far
touched the engine and went to the human (this project has one human, so no reviewer of another human exists). The task is
real: it closes the one mutant the last review of UAK-235 found alive.

## UAK-238 · Every blank is tried at each place of a pull request field

- **Type:** test
- **Priority:** P2
- **Estimate:** 1 h
- **Depends on:** UAK-235
- **Paths:** kit/.uak/tests/test_dashboard_checks_pr.py, kit/.uak/tests/timings/test_dashboard_checks_pr.txt
- **Reads:** kit/.uak/bin/lib/dash.py, pages/dash/js-21-live.js
- **Test-First:** no (the case passes on the code as it is; it is shown to fail by breaking the code in a copy)
- **Acceptance:**
  - the blanks of a `PR` field are written out three times in the page (`ckIsPr`, and the start and the end of the trim in `ckElse`) and once in `task_prs`. The table of the test holds a handful of rows written by hand; with U+00A0 taken out of the page's trim at the END of the field, every test still passes (the reviewer of UAK-235, 2026-12-02, round 5). A new case generates the rows instead: each of the 29 characters Python's `strip()` removes, and U+FEFF and U+200B which are not blanks, at the start, at the end, at both ends and right after `://` of a readable pull request address, and around a number; for each row the answer of `task_prs` is the one the rule gives (a padded readable address or number is still read; a blank right after `://` leaves no address; U+FEFF and U+200B are text), and the page's own code, run under node as the file already does, gives the same answer
  - the case fails when any one of the four places loses any one blank: shown, in a copy of the kit, for U+00A0 and U+2028 taken out of each place in turn (eight broken copies, eight reds), and the hand-in lists them
  - where node is missing the case prints `SKIP … (no node)` for the half that needs the page and the result line counts it, as the file's other case does; the Python half always runs
  - no existing line of the test changes
- **Tests:** every_blank_is_tried_at_each_place
- **Verify:** `python3 kit/.uak/tests/test_dashboard_checks_pr.py`
- **Next step:** `TABLE` and `the_page_agrees_on_every_row` in kit/.uak/tests/test_dashboard_checks_pr.py (how the page's code is taken from the generated dash.html and run under node); `ws` in `task_prs` of kit/.uak/bin/lib/dash.py
