# v7.1 amend: UAK-448 holds `plan_mutate` for the one line that makes `plan --check` say it

The task's fifth test (`plan_check_says_it`) needs a line in a function the task did not hold.

## UAK-448 · `plan --check` and lint say when a task names tests but nothing in its Paths can hold a test file

- **Type:** bug
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** -
- **Paths:** kit/.uak/bin/lib/lint.sh#lint_tests_named, kit/.uak/bin/lib/plan.sh#plan_mutate, kit/.uak/tests/test_lint_tests_have_a_place.py, kit/.uak/tests/timings/test_lint_tests_have_a_place.txt
- **Reads:** kit/.uak/bin/lib/tests.sh, kit/.uak/bin/lib/done.sh#test_gate, kit/.uak/templates/PROJECT.sprint.md
- **Test-First:** yes
- **Acceptance:**
  - what was seen (2026-12-16, main 2f26f717b): `lint_tests_named` warns only when a feature or bug lists no Tests (lint.sh:109); nothing checks that the Paths can hold the file the named tests need. The sprint template has `Additive-Paths: -` (PROJECT.sprint.md:66). In the largest project six tasks named Tests with Paths of documents only: 7 human amends that only added a test file, 2 rejects whose one defect was "test file outside Paths" and one refused `done`
  - after: for a task with Tests and no `Test-First: no`, when no entry of its Paths and none of `Additive-Paths` matches a test file of the kit's test patterns (the ones `done` uses to find named tests: `test_*.py`, `*_test.py`, `*.test.*`, `*.spec.*`, `*_test.go`, `*Test.java`, `*Tests.swift` and test folders such as `tests/`, `__tests__/`, `e2e/`), lint prints `LINT WARNING: ID names tests but no entry of its Paths can hold a test file: add the test file (or its folder) to Paths`
  - `plan FILE --check` prints the same line for the plan's tasks (it runs lint on the plan); it stays a warning, never an error
  - the test: a task with Tests and Paths `docs/README.md` warns; with `tests/test_readme.py` added it does not; with `Additive-Paths: tests/` in PROJECT.md it does not; with `Test-First: no (why)` it does not
  - (amend 2026-12-16, asked by the author) `plan FILE --check` does not call `lint_tests_named`: it calls only `lint_paths_hint "$PLAN_FILE"` in `plan_mutate` (plan.sh:1196). The task holds `plan_mutate` for one added line after that call, which runs `lint_tests_named "$PLAN_FILE"` when the function exists and never fails the check; nothing else in `plan_mutate` changes
- **Tests:** tests_without_a_place_warn, a_test_file_in_paths_is_enough, additive_paths_count, test_first_no_is_silent, plan_check_says_it
- **Verify:** `python3 kit/.uak/tests/test_lint_tests_have_a_place.py`
- **Next step:** the read loop at the end of `lint_tests_named` in kit/.uak/bin/lib/lint.sh
