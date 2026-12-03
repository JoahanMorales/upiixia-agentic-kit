# v7.0 follow-ups 2 amend: UAK-241 holds the function that prints its note

## UAK-241 · A region name holds no character that cannot be seen

- **Type:** bug
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** UAK-234
- **Paths:** kit/.uak/bin/lib/backlog.sh#normalize_paths, kit/.uak/bin/lib/plan.sh#plan_regions_check, kit/.uak/bin/lib/metrics.py#reserve, kit/.uak/tests/test_region_name_bytes.py, kit/.uak/tests/timings/test_region_name_bytes.txt
- **Reads:** kit/.uak/bin/lib/regions.py, kit/.uak/tests/test_region_names.py, kit/.uak/tests/test_plan_check.py
- **Test-First:** yes
- **Acceptance:**
  - since UAK-234 every byte beyond ASCII counts as a letter of a region name, so `x.py#new:a<U+200B>b` and `x.py#new:ab` are two reserves that look the same on the screen (the reviewer of UAK-234, 2026-12-03). A name that holds U+200B, U+200C, U+200D, U+2060, U+FEFF, U+00A0, any other blank Python's `isspace()` knows, a control character, or bytes that are not UTF-8, is refused with the entry, the code point (or the byte) and where it is in the name
  - a name, or a part of it after a dot, that starts with a combining mark of the common blocks (U+0300–036F, U+1AB0–1AFF, U+1DC0–1DFF, U+20D0–20FF, U+FE20–FE2F) is refused the same way; the kit carries no table of every combining mark of Unicode (the author, 2026-12-03: 290 ranges), and the hand-in says so
  - the note about the two forms of one name is printed by `plan_regions_check`, the one place that sees every task of the plan, and only where Python is found; the lists of code points are written once as text and read by both readers, so the answer does not depend on the Python or awk at hand
  - composed and decomposed forms (`ñ` as one code point, `n` + U+0303) are two names because the file's bytes decide; they are still accepted, and when a plan holds both forms of one name in one file, `plan --check` says so in one line (a note, not a refusal)
  - the answers are the same in the caller's locale and under `LC_ALL=C`, on Linux, macOS and Windows (the test runs both)
  - `reserve()` in metrics.py reads Paths with its own copy of the rule: it refuses and accepts the same entries as `normalize_paths` for the table of this test and of test_region_names.py (one table, both readers)
  - the partial case of `plan --check` lost its only example with UAK-234 (an entry whose one part cannot be written is offered without that part and the JSON lists it under `refused`): a case of this file builds it with a name the kit still refuses
  - every Paths value of docs/plans and of the live tasks of this repository reads as before (the hand-in says how many were compared)
- **Tests:** an_invisible_character_is_refused, a_name_of_combining_marks_is_refused, both_forms_of_a_name_are_said, metrics_reads_names_as_the_claim_does, a_part_left_out_is_listed
- **Verify:** `python3 kit/.uak/tests/test_region_name_bytes.py && python3 kit/.uak/tests/test_region_names.py`
- **Next step:** the awk of `normalize_paths` in kit/.uak/bin/lib/backlog.sh that classifies the bytes of a name; `reserve` in kit/.uak/bin/lib/metrics.py
