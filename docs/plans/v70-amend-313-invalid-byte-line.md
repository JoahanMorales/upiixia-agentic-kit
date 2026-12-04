# Amend of UAK-313: one line of an existing test pins the old form of an invalid byte

The plan said both that every invalid byte becomes `?` and that test_lesson_read_cap.py passes unchanged; its case `the_cut_keeps_whole_letters` pins `\xNN`. Paths gain that case and the acceptance names the one line.

## UAK-313 · One cleaner for every text the kit shows from an untrusted source, and the lint asks for it

- **Type:** bug
- **Priority:** P0
- **Estimate:** 4 h
- **Depends on:** none
- **Paths:** kit/.uak/bin/lib/untrusted.sh, kit/.uak/bin/lib/untrusted.py, kit/.uak/bin/lib/memory.sh#mem_select,#mem_similar, scripts/kit_lint.py#PORTABILITY,#check_portability,#new:CLEAN_COPIES, kit/.uak/tests/test_untrusted_clean.py, kit/.uak/tests/timings/test_untrusted_clean.txt, kit/.uak/tests/test_lesson_read_cap.py#the_cut_keeps_whole_letters
- **Reads:** kit/.uak/bin/lib/core.sh, kit/.uak/tests/test_lesson_read_cap.py, kit/.uak/tests/test_lessons_loop.py
- **Test-First:** yes
- **Acceptance:**
  - what was seen (reviews of UAK-300, UAK-276, UAK-247 and UAK-264, 2026-12-03 and 04): the kit has three hand-written copies of one byte-level cleaner, `clean()` inside `mem_select` (memory.sh, on main), `land_clean` (UAK-276's branch) and `clean()` of trailers.sh (UAK-247's branch), plus the identity's own rule (core.sh). They disagree: the lessons' copy lets bidi controls and U+2028 through, and `mem_similar` has a filter of its own that no test pins under `LC_ALL=C`. The callers that print lessons raw are UAK-320's
  - after: kit/.uak/bin/lib/untrusted.sh holds the one shell cleaner: `UAK_CLEAN_AWK`, the awk functions as text that an awk caller puts before its own program, and `uak_clean MAX` that filters stdin to stdout with it; kit/.uak/bin/lib/untrusted.py holds `clean(text, max_chars)` for Python. Both read bytes and keep only an allow-list: printable ASCII; a valid UTF-8 character that is not a control (C0, DEL, C1 U+0080 to U+009F), not invisible (U+200B to U+200F, U+2060, U+FEFF), not a bidi control (U+202A to U+202E, U+2066 to U+2069) and not U+2028 or U+2029. A tab is a space; every other character, and every byte that starts no valid UTF-8 character (a lone continuation, a lead cut short, an overlong lead, a surrogate, above U+10FFFF), is `?`. MAX counts characters, a cut never falls inside one, and a cut text ends with `…` and says how many characters were left out (the lessons' "(cut: N more)" wording stays)
  - untrusted.sh is sourced by the files that use it (memory.sh here), never added to the dispatcher's list of libraries (kit/.uak/bin/uak keeps its 330-line cap)
  - one table of bytes in the test (every class above, at the start, middle and end, at MAX and MAX+1) is run through both cleaners and both give the same output, under `LC_ALL=C` and under a UTF-8 locale, on Linux, macOS and Windows
  - `mem_select` and `mem_similar` use `UAK_CLEAN_AWK`; their own copies go. A lesson planted by hand with ESC, BEL, a bidi control, U+2028 and invalid bytes shows `?` in their place in what the next command and the recall command print (read through the kit's own command, as a person runs it), and the test reads the whole output of each
  - scripts/kit_lint.py gains the rule `clean-copy` in PORTABILITY: a shell line that decodes UTF-8 by hand or tests the C1 range (`index(BYTES,` or the bounds 128 and 159 on one line, or `\200-\237`) outside untrusted.sh is a finding that names `uak_clean`; `CLEAN_COPIES` lists each copy left for a later move, by file and function, with its reason (`land_run`, UAK-276; trailers.sh `clean`, UAK-247; core.sh `identity`, held by UAK-275 and UAK-299), and a copy not in the list fails. The test runs the lint on a copy of the tree with one new copy added and reads the finding
  - one task, not two, on purpose: a cleaner with no caller proves nothing, and the lint rule has nothing to point to without it; `mem_select` is the caller whose copy the shared one replaces
  - what must not change: the cases of test_lesson_read_cap.py and test_lessons_loop.py pass unchanged, but for one line of `the_cut_keeps_whole_letters` that pins the old form of a byte that is not UTF-8 (`\xNN`, four characters a byte): with one cleaner each such byte is one `?`, and that line says so (a human allows the change); plain ASCII lessons print byte for byte as today; no new process per lesson (the cleaner runs inside the reader's own awk)
- **Tests:** both_cleaners_agree_on_the_byte_table, a_cut_never_splits_a_character, a_planted_lesson_reaches_no_terminal_raw, mem_similar_filters_under_lc_all_c, the_lint_finds_a_new_copy, the_listed_copies_pass_the_lint
- **Verify:** `python3 kit/.uak/tests/test_untrusted_clean.py && python3 kit/.uak/tests/test_lesson_read_cap.py && python3 scripts/kit_lint.py`
- **Next step:** `clean()` and `u8()` inside the awk of `mem_select` (kit/.uak/bin/lib/memory.sh): they become `UAK_CLEAN_AWK`; the rule `config-reader-copy` in scripts/kit_lint.py is the model of the new one
