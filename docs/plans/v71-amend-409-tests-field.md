# v7.1 amend: UAK-409 makes two cases main has faster

## UAK-409 · test_owner_conflicts_once runs in under 240 s on Windows and its timing file says what it measures

- **Type:** test
- **Priority:** P1
- **Estimate:** 4 h
- **Depends on:** None
- **Paths:** kit/.uak/tests/test_owner_conflicts_once.py, kit/.uak/tests/timings/test_owner_conflicts_once.txt
- **Reads:** kit/.uak/bin/lib/lint.sh, kit/.uak/bin/lib/backlog.sh, kit/.uak/bin/lib/plan.sh, scripts/kit_lint.py
- **Test-First:** no (it changes a test's cost, not the kit's behaviour)
- **Acceptance:** what was seen (follow-up 69; read on main 0349420e1 on 2026-12-15): the timing file says `ci 70` and `windows 420`, while CI measured 912 s on Windows, 97 s on Linux and 176 s on macOS; `the_lint_output_is_the_same` runs lint three times per case of the corpus (the new code, the old code appended by `with_old_code`, and the slow way), about 1215 extra programs, after: the old code stays the oracle over the whole corpus, but answers from a file a question it was already asked, and is run without that memory on a reduced fixture (15 tasks by 15 rows), its output compared too (stricter than the first plan, decided 2026-12-24); every case still asserts byte-equal output, and the corpus still holds at least 20 conflict lines, the file runs under 240 s on Windows (80 % of the 300 s retry bound) on a CI run of the branch; the timing file holds the measured numbers and the run; test_ci_shards.py passes with them, what must not change: the names of the cases and what each proves (the docstring says which oracle each uses)
- **Tests:** None
- **Verify:** `python3 kit/.uak/tests/test_owner_conflicts_once.py && python3 kit/.uak/tests/test_ci_shards.py`
- **Next step:** `the_lint_output_is_the_same`: the `with_old_code(old)` call and the loop over `corpus()`
