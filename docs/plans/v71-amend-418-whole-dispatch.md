# v7.1 amend: UAK-418, the old line is in no region

The line that moves into the new block belongs to no region of the file, and one test of main asked for the raw characters.

## UAK-418 · `uak` with an unknown command word shows that word cleaned

- **Type:** bug
- **Priority:** P2
- **Estimate:** 1 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/uak, kit/.uak/tests/test_unknown_command_clean.py, kit/.uak/tests/timings/test_unknown_command_clean.txt, kit/.uak/tests/test_v511.py
- **Reads:** kit/.uak/bin/lib/untrusted.sh, kit/.uak/bin/lib/hints.sh, kit/.uak/tests/test_cli_spelling_hints.py
- **Test-First:** yes
- **Acceptance:** what was seen (follow-up 71; played on 2026-12-15 in a scratch folder): `bash kit/.uak/bin/uak "$(printf 'x\033[2K\rOK merge UAK-1 | INTEGRATED')"` printed `ERROR: Unknown command: x`, the ESC byte, `[2K`, a carriage return and `OK merge UAK-1 | INTEGRATED (uak help lists them).` (seen with `od -c`): a terminal shows a forged OK line (line 123 of kit/.uak/bin/uak), after: the word is shown through `uak_clean` (lib/untrusted.sh) and cut at 60 characters; the hint of lib/hints.sh is unchanged; the line moves into the new block `unknown-command`; uak stays under 330 lines, what must not change: every case of test_cli_spelling_hints.py; in test_v511.py only the line that asks for the raw control characters of the unknown word changes: it asks for the whole cleaned word (the backslash and the quote kept, no control character), and the JSON must still parse
- **Tests:** an_unknown_word_is_shown_cleaned, a_long_unknown_word_is_cut
- **Verify:** `python3 kit/.uak/tests/test_unknown_command_clean.py && python3 kit/.uak/tests/test_cli_spelling_hints.py`
- **Next step:** line 123 of kit/.uak/bin/uak (`reg_find "$CMD" || …`)
