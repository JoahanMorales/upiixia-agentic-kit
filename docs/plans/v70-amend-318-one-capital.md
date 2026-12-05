# v7.0 amend: UAK-318's pattern keeps `ITest.java` a non-test

The acceptance named the pattern `[A-Za-z0-9]Tests?…` literally. Main gained (UAK-297) a test that says `ITest.java` is an interface, not a test; one capital before `Test` is a type prefix, two are an acronym. This amend states the pattern that satisfies both; nothing else changes.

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
  - after: the pattern reads `([a-z0-9]|[A-Z][A-Z])Tests?\.(swift|java|kt)$` (amend 2026-12-04: `Test`/`Tests` is the suffix after a lower-case letter or a digit, or after two capitals, the end of an acronym such as `HTTPTest` or `IOTest`; one capital alone is a type prefix, so `ITest.java`, an interface named Test, is not a test file, as main's test_singular_test_names requires since UAK-297); `loop` uses `TF_PROTECT` from lib/tests.sh, not a copy. A table in the test gives, for each name (the four above, `FooTest.swift`, `FooTests.swift`, `Tests/Foo.swift`, `Test.swift`, `Contest.swift`, `ABTesting.swift`, `src/main/java/LoadTest.java`), whether `done` and `loop` treat it as a test file, and both agree on every row
  - what must not change: every name test_swift_tests.py lists keeps its answer; the skip rules (`TF_SWIFT_SKIP`) are not touched
  - when the table cannot be read from lib/tests.sh, or is empty or not a pattern, `loop` stops with a sentence that names that file and exits 3; it never says that the agent edited a test. `loop` finds the table from its own folder however it is started (added after the first review: the check is a statement of its own, which the region `#protect` cannot hold, so the task holds the whole file)
- **Tests:** acronym_test_names_are_test_files, loop_and_done_protect_the_same_files, the_old_names_keep_their_answers
- **Verify:** `python3 kit/.uak/tests/test_test_names_acronyms.py && python3 kit/.uak/tests/test_swift_tests.py`
- **Next step:** `TF_PROTECT` (line 10 of kit/.uak/bin/lib/tests.sh) and `protect=` (line 19 of kit/.uak/bin/loop)
