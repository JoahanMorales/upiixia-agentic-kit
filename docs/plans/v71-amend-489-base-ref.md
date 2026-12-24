# v7.1 amend: UAK-489, the test that expected the old code

One test of main names the code that this task replaces.

## UAK-489 · `done` never says that the tests only grew when it could not list or read them

- **Type:** bug
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** UAK-400 (`tf_findings`), UAK-482 (`test_gate`)
- **Paths:** kit/.uak/bin/lib/tests.sh#tf_findings,#tf_missing_names, kit/.uak/bin/lib/done.sh#test_gate, kit/.uak/docs/WHY.md#new:row:UAK-489, kit/.uak/tests/test_test_gate_unread.py, kit/.uak/tests/timings/test_test_gate_unread.txt, kit/.uak/tests/test_done_base_ref.py, kit/.uak/docs/CLI.md#new:row:tests-unread
- **Reads:** kit/.uak/tests/test_v510.py, kit/.uak/tests/test_swift_tests.py, kit/.uak/tests/test_test_names_acronyms.py, scripts/adoption_eval.py
- **Test-First:** yes
- **Acceptance:**
  - what was seen (2026-12-23, main 857fa314c, a throwaway repository whose branch takes the assertions out of two existing test files): `tf_findings` prints one FAIL, for tests/test_x.py; the second file, whose name holds `ñ` and a double quote, is not named at all, because `git diff --name-status` without `-z` prints it quoted (tests.sh 58). With an `awk` that ends with status 2: nothing printed. With a `grep` that ends with status 2: nothing, rc 0. With a range whose base does not exist: nothing, rc 0 (`|| return 0`, line 58). `test_gate` (done.sh 118) sends the errors to /dev/null, does not read the status and looks only for `^FAIL` (122 and 123), so each of these is "the tests only grew"
  - on the branch of UAK-400 (e297bf07a, 2026-12-23) a failing awk gives a FAIL that says the file could not be read; a failing grep and a missing base are still silent, and the quoted name is still read wrongly. That is what is left for this task
  - after, `tf_findings`: the names are listed with `-z` and read whole (a quote, a backslash, a tab, a letter outside ASCII, a newline); when it came to its end it writes the number of test files it read in `tf-read` of its temporary folder (`$3`; a file left there before is removed first), so its output stays the lines of today, and it returns other than 0 when git, grep, awk or a temporary file failed. grep's status 1 (no match) is an answer, 2 and over is a failure
  - after, `test_gate`: with a status other than 0, or no number in `tf-read`, it refuses with the code `tests-unread`: "The test files of ID could not be checked (what failed), so done does not say that they only grew. Nothing was written. Run it again; if it fails again: git fetch, and look at git, grep and awk on this machine." The human's `allow --tests` does not cover it: it allows a change that was read. `grep -q '^FAIL'` and `grep '^WARN'` of `test_gate` are judged by their status the same way
  - after, `tf_missing_names`: the same listing with `-z` and the same rule, so that a listing that failed is "could not be checked" and not "names tests the branch does not add"
  - the test: each program (git diff of the names, git diff of a file, grep, awk) made to fail in turn by a stand-in first on PATH, at its first call and at a later one: `done` refuses with `tests-unread` and writes nothing on the claims branch. Names with a quote, a tab, `ñ`, a space and a newline: a weakened assertion is found in each. A branch with no test file, and one that only adds tests, pass as today
  - tests of main that change: one, found while building. test_done_base_ref.py expects the code `tests-missing` when the base cannot be read; by this task that answer is `tests-unread`. Only that expected code changes: the case still demands a refusal. CLI.md gets the row of the new code. test_v510.py, test_swift_tests.py and test_test_names_acronyms.py read the lines `tf_findings` prints, which is why the count goes to a file
  - what must not change: every FAIL and WARN line of today for a file that is read; the bounds of UAK-400; `scripts/adoption_eval.py`, which calls the function from outside
- **Tests:** a_failing_program_refuses_instead_of_ok, a_missing_base_refuses, a_quoted_name_is_read, no_test_file_is_still_ok, missing_names_are_not_invented_when_the_listing_failed
- **Verify:** `python3 kit/.uak/tests/test_test_gate_unread.py && python3 kit/.uak/tests/test_v510.py && python3 kit/.uak/tests/test_swift_tests.py && python3 kit/.uak/tests/test_test_names_acronyms.py`
- **Next step:** the line `git -C "$wt" -c core.quotePath=false diff --no-renames --name-status "$range" 2>/dev/null > "$tmp/tf-ns" || return 0` of `tf_findings` in kit/.uak/bin/lib/tests.sh (58)
