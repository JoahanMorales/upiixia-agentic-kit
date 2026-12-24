# v7.1 amend: UAK-423 puts right the ends UAK-382 pinned

UAK-382 is on main; its test holds the numbers of the old reader.

## UAK-423 · The reader of regions ends a shell function where the shell does, not at a brace inside quoted text

- **Type:** bug
- **Priority:** P1
- **Estimate:** 4 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/lib/regions.py#scan_end,#shell_regions,#heredoc_lines,#shell_context, kit/.uak/tests/test_region_reader_shell_text.py, kit/.uak/tests/timings/test_region_reader_shell_text.txt, kit/.uak/tests/test_region_claims.py
- **Reads:** kit/.uak/tests/test_region_claims.py, kit/.uak/tests/test_region_names.py, kit/.uak/bin/lib/plan.sh, kit/.uak/bin/lib/done.sh, scripts/kit_lint.py
- **Test-First:** yes
- **Acceptance:**
  - what was seen (follow-ups 88 and 114; played on 2026-12-15 with `regions.find_regions`): a function `f` whose single-quoted awk text has `{ print }` and `}` at column 0, then `echo after` and its own `}`, reads as lines 1 to 2 of 7; on main kit/.uak/bin/lib/ledger.sh's `ledger_owed` reads as lines 63 to 74 while it ends at line 80 (line 75 starts at column 0 inside a double-quoted string), so a change in lines 75 to 80 is "nobody's" when the task is handed in, with no cause named. `shell_context` reads the words after `|` in a case pattern as a command position (UAK-326 worked around it by quoting the words)
  - after: a function ends at the first line at its indentation that is outside single and double quotes, `$( )` and here-documents; the sample reads 1 to 7, `ledger_owed` reads 63 to 80; a case pattern `a|if)` opens no block
  - the hand-in lists every kit file whose spans change (before and after) and which open tasks of the plan hold one of those regions
  - what must not change: every case of test_region_claims.py and test_region_names.py; the kit's lint passes
  - UAK-382 landed first and its test_region_claims.py pins, in `a_shell_function_ends_where_the_reader_ends_it` and `a_here_document_is_read_as_bash_reads_it`, the wrong ends this task puts right: those rows get the end bash gives (the closing brace of the function), and the assertion that a constant is refused as given twice becomes one that none is refused. No other case of that file changes. A function closed by `done; }` on one line ends at that line
- **Tests:** a_brace_in_quoted_text_does_not_end_a_function, ledger_owed_reads_to_its_last_line, a_case_pattern_word_is_not_a_command
- **Verify:** `python3 kit/.uak/tests/test_region_reader_shell_text.py && python3 kit/.uak/tests/test_region_claims.py && python3 kit/.uak/tests/test_region_names.py`
- **Next step:** `scan_end`: skip lines that start inside a quote, read with the same walk `shell_context` makes
