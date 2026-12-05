# v7.0 amend: UAK-286 holds the case it adds

The plan's Paths named only the helper. The hand-in was refused because the new case, its constant and the list of cases were nobody's.

## UAK-286 · The page test presses only what a person can see

- **Type:** test
- **Priority:** P2
- **Estimate:** 1 h
- **Depends on:** UAK-242
- **Paths:** kit/.uak/tests/test_dashboard_ask_pages.py#new:seen_and_enabled,#new:SEEN_AND_ENABLED,#new:a_person_can_press_what_the_test_presses,#TESTS, kit/.uak/tests/timings/test_dashboard_ask_pages.txt
- **Reads:** pages/setup/js-10-dash-ask.js
- **Test-First:** no (no behaviour changes; the hand-in shows the new case red when the button is hidden)
- **Acceptance:**
  - `a_discard_that_lost_says_it_was_applied` presses Discard from the page's own script, because the page's look at the server every two seconds could hide the button between two steps of the test; a click made that way also lands on a button a person cannot see (the reviewer of UAK-242, 2026-12-03). A new case does the same walk and, at the moment of the press, holds that the button is in the page, shown and not disabled; where the page's look has already hidden it, the case waits for the state a person would see and says which one it met
  - shown on a copy of the page where Discard is hidden from the start: the new case is red
  - no existing line of the test changes; the new case is added to the list of cases the way the file's last task did
  - (amend 2026-12-05) the plan named only the helper `seen_and_enabled`; the case it asks for (`a_person_can_press_what_the_test_presses`), the script text the helper runs in the page (`SEEN_AND_ENABLED`) and the list of cases (`TESTS`, which gains the one name) are held too. No other line of the file changes
- **Tests:** a_person_can_press_what_the_test_presses
- **Verify:** `python3 kit/.uak/tests/test_dashboard_ask_pages.py`
- **Next step:** `a_discard_that_lost_says_it_was_applied` in kit/.uak/tests/test_dashboard_ask_pages.py (the scripted click)
