# v7.1 amend: UAK-400, the run words are whole words anywhere and the list is closed

The second review found run strings reached through another spelling of a listed word; the rest is declared out of reach.

## UAK-400 · "Tests only grow" reads a skip word inside a string of a new test file as data

- **Type:** bug
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** -
- **Paths:** kit/.uak/bin/lib/tests.sh#tf_findings, kit/.uak/tests/test_new_test_table_strings.py, kit/.uak/tests/timings/test_new_test_table_strings.txt
- **Reads:** kit/.uak/bin/lib/tests.sh#TF_SKIP,#TF_SWIFT_SKIP, kit/.uak/tests/test_singular_test_names.py, kit/.uak/tests/test_swift_tests.py
- **Test-First:** yes
- **Acceptance:**
  - what was seen (read on 2026-12-15; follow-up I18): the awk of `tf_findings` flags the first added line that matches the skip pattern (`if (s ~ sk && skip == "") skip = s`), in an added file (status A) as in an edited one; UAK-256 and UAK-297 each needed a human allow for rows of a new table that held skip words as strings (`"it.skip("`), and their authors' attempts to split the strings were refused by the harness
  - after: in an added file, a match that lies wholly inside a quoted string on its line is data, not a skip; a skip outside strings is still refused in an added file (`@pytest.mark.skip`, `it.skip(`, `XCTSkip(`, `pytest.skip("why")`); an edited file reads as on main
  - every case of test_singular_test_names.py and test_swift_tests.py passes unchanged
  - (amend 2026-12-22, after the first review) the line above ("a match that lies wholly inside a quoted string on its line is data") had a hole: a string that is RUN is not data. In an added file, a line whose string is handed to something that runs it reads whole as on main: `exec(`, `eval(`, `compile(`, `new Function(`, a shell `-c`, `<<<` or a here-document fed to an interpreter, and any other such form the author finds in the languages the reader knows; when the reader cannot tell, it reads as on main. And two shapes the first review found: inside a Python f-string `{{` and `}}` are literal braces only OUTSIDE an interpolated expression (deleting them everywhere hid `f"{ (0 and {{1} }) or pytest.skip('b') }"`), and in .js, .jsx and .tsx a `<` followed by any identifier start, after any identifier, may open JSX, where an apostrophe in text is not a quote: the reader gives up there and the rest of the file reads as on main
  - (amend 2026-12-22, after the second review) the run words are read as WORDS, anywhere in the file, and the list is closed. A new test file is read as an edited one (every string is code, as on main) when it holds, outside a string and outside a comment, one of these as a whole word, whatever stands before or after it (a dot, a bracket, a call or none): Python `exec`, `eval`, `compile`, `__import__`, `importlib`, `runsource`, `runcode`, `cProfile`, `profile`, `pdb`, `timeit`, `builtins`; JS/TS `eval`, `Function`, `_compile`, `vm`, `Reflect`, and `setTimeout`/`setInterval` whose first argument is not a function written there; and a Python file whose first two lines declare a coding other than utf-8, ascii or latin-1. Shell: a flag `-c`, `-e`, `-p` or `--eval` glued to its quote counts as the flag with a blank. That is the whole rule: a real skip hidden behind any other way to run a string (a pipe into an interpreter, a generated file, a name not in the list) is OUT OF REACH, as other shapes are on main (`from pytest import skip; skip()` is not found there either); WHY says so. A review does not reject this task for such a shape; it rejects for a listed word that does not turn the file, or for a plain skip in code read as data. Cost: a 2 MB new file at most 2 s, and no line may cost more than its length times a constant (the scan back at every `<` is bounded)
- **Tests:** a_skip_word_in_a_string_of_a_new_table_is_data, a_real_skip_in_a_new_file_is_still_refused, an_edited_file_reads_as_before
- **Verify:** `python3 kit/.uak/tests/test_new_test_table_strings.py && python3 kit/.uak/tests/test_swift_tests.py`
- **Next step:** the `/^\+/` rule of the awk in `tf_findings` (it reads `TF_NEW` already)
