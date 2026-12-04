# v7.0 amend: UAK-318 holds the whole of `kit/.uak/bin/loop`

The first review found that `loop` used an empty table as a pattern that matches every file. The fix is a check after the line that reads the table: a statement that the region `#protect` (one assignment) cannot hold, so `uak done` refused it. No other open task names this file.

## UAK-318 · `APITest.swift`, `UITest.kt` and `DBTest.java` are test files, and `uak loop` protects what `done` protects

- **Type:** bug
- **Priority:** P1
- **Estimate:** 2 h
- **Depends on:** none
- **Paths:** kit/.uak/bin/lib/tests.sh#TF_PROTECT, kit/.uak/bin/loop, kit/.uak/tests/test_test_names_acronyms.py, kit/.uak/tests/timings/test_test_names_acronyms.txt
- **Reads:** kit/.uak/bin/lib/done.sh, kit/.uak/tests/test_swift_tests.py
- **Test-First:** yes
- **Acceptance:**
  - what was seen (review of UAK-297, 2026-12-04; read on main): `TF_PROTECT` matches `[a-z0-9]Tests?\.(swift|java|kt)$`, so a test file whose name ends in an acronym before `Test` (`APITest.swift`, `UITest.kt`, `DBTest.java`, `IOTest.swift`) is not a test file: "Tests only grow" does not guard it and the red check does not look in it (read kit/.uak/bin/red). kit/.uak/bin/loop keeps its own shorter copy of the pattern (`protect`), with no Swift, Java or Kotlin names at all, so a loop can edit those tests freely (review of UAK-256)
  - after: the pattern reads `[A-Za-z0-9]Tests?\.(swift|java|kt)$`; `loop` uses `TF_PROTECT` from lib/tests.sh, not a copy. A table in the test gives, for each name (the four above, `FooTest.swift`, `FooTests.swift`, `Tests/Foo.swift`, `Test.swift`, `Contest.swift`, `ABTesting.swift`, `src/main/java/LoadTest.java`), whether `done` and `loop` treat it as a test file, and both agree on every row
  - what must not change: every name test_swift_tests.py lists keeps its answer; the skip rules (`TF_SWIFT_SKIP`) are not touched
  - when the table cannot be read from lib/tests.sh, or is empty or not a pattern, `loop` stops with a sentence that names that file and exits 3; it never says that the agent edited a test. `loop` finds the table from its own folder however it is started (added after the first review: the check is a statement of its own, which the region `#protect` cannot hold, so the task holds the whole file)
- **Tests:** acronym_test_names_are_test_files, loop_and_done_protect_the_same_files, the_old_names_keep_their_answers
- **Verify:** `python3 kit/.uak/tests/test_test_names_acronyms.py && python3 kit/.uak/tests/test_swift_tests.py`
- **Next step:** `TF_PROTECT` (line 10 of kit/.uak/bin/lib/tests.sh) and `protect=` (line 19 of kit/.uak/bin/loop)
