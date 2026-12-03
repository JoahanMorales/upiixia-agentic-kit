# v7.0 follow-ups amend: UAK-234 holds the two cases that asserted the old reading

## UAK-234 · A region whose name has an accent is read as a region

- **Type:** bug
- **Priority:** P1
- **Estimate:** 5 h
- **Depends on:** UAK-223
- **Paths:** kit/.uak/bin/lib/backlog.sh#normalize_paths, kit/.uak/bin/lib/plan.sh#plan_regions_check, kit/.uak/tests/test_region_names.py, kit/.uak/tests/timings/test_region_names.txt, kit/.uak/tests/test_plan_check.py#names_the_kit_reads_otherwise_are_not_offered,#prop_files
- **Reads:** kit/.uak/bin/lib/regions.py
- **Acceptance:**
  - `u.py#ñandú` is read by `normalize_paths` as a file named `u.py#ñandú`, in silence: the task then holds a file that does not exist and the function is free for another claim. A name with a capital accent (`#Ámbito`) is folded to lower case, so it never matches the region of the file, and a file whose name has a capital accent, written exactly, is reported as "does not exist yet" (found while building UAK-224 and UAK-222, 2026-12-01). A region name is whatever the language of the file allows as a name (Python and JavaScript allow letters beyond ASCII), compared byte for byte, never folded; a name the kit cannot hold is refused with the name and the reason, never read as part of a file name
  - the fold of capitals stays where it was meant: the comparison of paths on file systems that ignore case, and only there. The test shows a path that differs only by case still meets, and a region that differs only by case does not
  - every reader gives the same answer for these names: the plan, the claim, `uak plan --check`, the hand-in and the gate, shown by one table of names run through each
  - two cases of `test_plan_check.py` assert the old reading (a name beyond ASCII "cannot be written in Paths", read as another file or folded): they now assert that such a name is offered as written, and the property's files gain two names the kit still refuses so that it keeps three refusals (the author, 2026-12-03; a human allows the changed lines)
- **Tests:** an_accented_region_is_a_region, a_capital_accent_is_not_folded, a_name_that_cannot_be_held_is_refused, every_reader_agrees_on_the_names
- **Verify:** `python3 kit/.uak/tests/test_region_names.py && python3 kit/.uak/tests/test_region_claims.py`
- **Next step:** `normalize_paths` in kit/.uak/bin/lib/backlog.sh (the pattern of a region name and the `sed` that folds capitals); `plan_regions_check` in kit/.uak/bin/lib/plan.sh
