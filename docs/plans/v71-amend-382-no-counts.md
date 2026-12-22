# v7.1 amend: UAK-382 keeps no count at all, reads positions in shell and JS, and fits a re-run on Windows

The first review found a lost protection and a bound that was the growing count again.

## UAK-382 · test_region_claims bounds what means a wrong span, not counts that grow with every task

- **Type:** test
- **Priority:** P0
- **Estimate:** 3 h
- **Depends on:** -
- **Paths:** kit/.uak/tests/test_region_claims.py, kit/.uak/tests/timings/test_region_claims.txt
- **Reads:** kit/.uak/bin/lib/regions.py
- **Test-First:** no (no behaviour of the kit changes; the hand-in shows the new check red on a copy of regions.py that makes every Python span one line too long)
- **Acceptance:**
  - what was seen (`git log -- kit/.uak/tests/test_region_claims.py`, 2026-12-15; follow-up 35): `MEASURED` was measured again by hand five times since 2026-12-04, three of them because main was red: 61ad37c97 (2026-12-04), ecdc5f8d1 (2026-12-05, "216 names not the first, bound 214") and 0349420e1 (2026-12-10, "245 names not the first, bound 242"). The bound of each kind of refusal is the measured count plus 10 % and 5 (`the_regions_of_the_kits_own_files_never_cross`), and the counts of "twice" (554) and "not the first name" (245) rise with the kit's code. Also: the file took 299 s on Windows in job 146142802213 (run 47668768182), its entry says `windows 257`
  - after: no count of the kit's own files is compared with a number measured by hand. Each name refused as "twice" or "not the first name" is checked one by one against the reading the test already makes without the code under test (Python's `ast`; for shell and JavaScript the statement's own text): the name is given a value more than once, or is not the first name of its statement; one that is not fails with its file and line. "also a function", "end not certain" and "crosses a region" keep fixed bounds that do not grow with the kit (1, 0, 0)
  - proved in the test: a copy of a kit file with 100 more constants of each refused kind keeps the test green; a copy of regions.py that makes every Python span one line too long makes it red
  - the Windows time fits its entry and stays under 300 s (the hand-in shows a Windows run of the branch); moving and editing lines of an existing case needs the human's allow of the tests (read `uak allow UAK-382 --tests`), which the hand-in asks for
  - (amend 2026-12-21, after the first review) three corrections to the lines above. (1) The fixed bound of "also a function" (1) was already false on main (3 real names, two added by ordinary work in a week) and the bound of "end not certain" (0) goes red on one ordinary here-document constant: no kind of refusal keeps a count; each refusal of EVERY kind ("twice", "not the first name", "also a function", "end not certain") is checked one by one by the second reading and fails with its file and line when it is not what it says; only "crosses a region" keeps its bound of 0. (2) The second reading knows WHERE a line is in shell and JS as it does in Python: a value given inside a function body, a here-document or a string is not a value at the top of the file, so a reader that counts such lines (and so stops reading a real constant as a region) is red with the file and line of that constant. (3) The file takes at most 280 s on Windows, measured, so a first failure is still run again
- **Tests:** growing_kit_files_need_no_new_bound, a_wrong_span_everywhere_is_still_red, each_refusal_is_checked_by_the_other_reading
- **Verify:** `python3 kit/.uak/tests/test_region_claims.py`
- **Next step:** `MEASURED` and the bound loop at the end of `the_regions_of_the_kits_own_files_never_cross`
