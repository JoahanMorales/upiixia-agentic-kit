# v7.0 stability amend: UAK-256 reads Swift's patterns in Swift files only

## UAK-256 · Swift tests count as tests, and a failed build is not a red

- **Type:** bug
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/lib/tests.sh, kit/.uak/tests/test_swift_tests.py, kit/.uak/tests/timings/test_swift_tests.txt
- **Reads:** kit/.uak/bin/red, kit/.uak/bin/lib/done.sh, kit/.uak/bin/loop
- **Test-First:** yes
- **Acceptance:**
  - in the maintainer's iPhone project on v6.9.0 (study of 2026-12-03): tests.sh knows no Swift test (`Tests/`, `*Tests.swift`, XCTest `func test…`, Swift Testing `@Test`), so `uak done` said the branch did not add the named tests and "tests only grow" protected nothing; the project patched its own copy of tests.sh, which the next update erases. After: a file under a `Tests/` folder or named `*Tests.swift` is a test file; `func test…` and `@Test` are test definitions; a `Tests:` name matches a Swift test function as it matches a Python one
  - `uak red` recorded RED_OK when the Swift build failed. After: a build failure (`error: cannot find … in scope`, `** BUILD FAILED **`, `** TEST BUILD FAILED **`, `error: no such module`) is a wrong red, and an XCTest or Swift Testing assertion failure (`XCTAssertEqual failed`, `Expectation failed`, `Test Case '…' failed`) is a right red. The lines come from a real `swift test` or `xcodebuild test` log where the hand-in can run one, else from Apple's documented output; the hand-in says which
  - the Python, JavaScript, Go, Java and Rust cases of the existing tests pass unchanged; `tests/` keeps its meaning, and `Contests.swift` is not a test file
  - the first hand-in read any `func test…` as a test in every protected file, and a Go helper `func testServer() int` in `a_test.go` then counted as a test: changing its signature was refused as "an existing test changed" (the reviewer, 2026-12-03, reproduced). The patterns of a language apply to the files of that language: what defines a test, an assertion or a skip in Swift is read only in `.swift` files, and no verdict changes for a file of another language (a table of paths, definitions and logs of Python, JavaScript and TypeScript, Go, Java and Kotlin, Rust, Ruby, PHP and C# gives the same answers before and after; the reviewer's Go case is one of its rows). The task holds the whole of tests.sh for that
  - in Swift, taking out an assertion or adding a skip is seen as in the other languages (the same review: only `#expect(` and `XCTAssert` lines were seen): `#require`, `Issue.record`, `XCTFail`, `XCTUnwrap` are assertions; `XCTSkip`, `XCTSkipIf`, `XCTSkipUnless`, `.disabled(` and `.enabled(if:` are skips
  - a failure of Swift Testing that is not an expectation is a right red too: `Issue recorded`, `Caught error:` and `Time limit was exceeded` in the shape that library prints for a test; `Executed 0 tests` is not a red
  - `Tests/` with a capital now counts as a folder of tests in every language, as `tests/` did: said in the hand-in as a change, with the rows of C#, PHP and Ruby
- **Tests:** swift_test_files_are_tests, xctest_and_swift_testing_names_count, a_swift_build_failure_is_a_wrong_red, an_xctest_assertion_is_a_right_red, contests_swift_is_not_a_test
- **Verify:** `python3 kit/.uak/tests/test_swift_tests.py`
- **Next step:** the four constants at the top of kit/.uak/bin/lib/tests.sh; `tf_red_kind` reads them
