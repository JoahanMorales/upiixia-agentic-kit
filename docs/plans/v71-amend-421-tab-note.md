# v7.1 amend: UAK-421, a tab in the name is said, not regenerated

## UAK-421 · A generated file whose name Git quotes is regenerated, not skipped in silence

- **Type:** bug
- **Priority:** P2
- **Estimate:** 2 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/lib/review-merge.sh#rm_regen_declared, kit/.uak/tests/test_regen_quoted_path.py, kit/.uak/tests/timings/test_regen_quoted_path.txt
- **Reads:** kit/.uak/bin/lib/review-merge.sh#rm_regenerate,#rm_generated_check, kit/.uak/tests/test_merge_messages_outside_text.py
- **Test-First:** yes
- **Acceptance:** what was seen (follow-up 106; played on 2026-12-15 in a scratch Git folder): `git --literal-pathspecs ls-files -s -- "é.txt"` printed `100644 c1b0… 0	"\303\251.txt"`; `rm_regen_declared` reads that line and keeps the file only when it ends with a tab and the name as written in `Generated:`, so a generated file with a letter outside ASCII, a quote or a tab in its name is never regenerated and nothing says so, after: the entry is read with `-z` (or `core.quotePath=false`); a `Generated:` file named with `é`, a space or a double quote is regenerated as a plain name is; one that still cannot be read (a tab in the name: the kit's own list of generated files is split on tabs, decided 2026-12-24) is named in a NOTE line, never skipped silently, what must not change: plain names give the same messages and records as main, the merge goes to the human (review-merge.sh is the merge gate's library)
- **Tests:** a_generated_file_with_an_accent_is_regenerated, a_name_with_a_tab_or_quote_is_regenerated, an_unreadable_entry_is_named
- **Verify:** `python3 kit/.uak/tests/test_regen_quoted_path.py && python3 kit/.uak/tests/test_merge_messages_outside_text.py`
- **Next step:** the `entry=$(git -C "$RM_BUILD" --literal-pathspecs ls-files -s -- "$gp" …)` line of `rm_regen_declared`
