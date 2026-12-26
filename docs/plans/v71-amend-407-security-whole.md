# v7.1 amend: UAK-407 holds SECURITY.md whole

Why: the page's older lines on the prompt guard are replaced, not only a new block added (found when the patches were prepared, 2026-12-26).

## UAK-407 · A message held back as a secret is not shown again by Claude Code, and the documents say what the prompt guard holds and when it lets a message through

- **Type:** bug
- **Priority:** P1
- **Estimate:** 5 h
- **Depends on:** UAK-379 (the two settings files have no region: the shorter task first)
- **Paths:** kit/.uak/bin/guard#new:block:prompt-entry, kit/.uak/settings/settings.sprint.json, kit/.uak/settings/settings.marathon.json, kit/.uak/docs/SECURITY.md, kit/.uak/tests/test_prompt_secret_table.py#the_block_names_kind_place_and_four_characters,#what_is_shown_is_clean, kit/.uak/tests/test_prompt_hook_original.py, kit/.uak/tests/timings/test_prompt_hook_original.txt
- **Reads:** kit/.uak/bin/guard#check_prompt, kit/.uak/tests/test_prompt_block_words.py, kit/.uak/bin/bb#harness, kit/.codex/hooks.json
- **Test-First:** yes
- **Acceptance:**
  - what was seen (follow-ups 78, 94 and 68; read on main 0349420e1 on 2026-12-15): `grep -rn suppressOriginalPrompt kit/` finds nothing; `check_prompt` ends with its words on stderr and `exit 2` (guard lines 3042 to 3049), and the hooks run `guard prompt` with no harness word (settings.sprint.json line 216), while the bash hook already runs `guard bash claude`. UAK-303's author read on Claude Code's hooks page that a UserPromptSubmit block ends with "Original prompt:" and the whole prompt unless the hook prints `suppressOriginalPrompt` true, so the secret is shown again and may stay in the session's transcript. This draft was written offline: the author reads code.claude.com/docs/en/hooks on the day and quotes the field's words in the comment above the output
  - after: the settings run `guard prompt claude`; with that word, a held-back message prints on stdout the block JSON the page documents for UserPromptSubmit, with today's words as its reason and `suppressOriginalPrompt` true, and ends as the page says; without the word (Codex, Cursor, `check-prompt`) the output is byte for byte main's. The test parses the JSON and checks the decision, the reason, the field, and that no character of the planted secret is in stdout or stderr
  - test_prompt_secret_table.py: the labels that still say "four characters" and "show their prefix" (lines 193 and 808, the function name) say what the guard shows since UAK-303 (kind, line and column); the human runs `allow --tests` for that change
  - SECURITY.md: the block that today lists "API keys … private keys; passwords" (line 73) lists the kinds `check_prompt` holds on main (each named from the code), says that a message the hook does not judge within its 5 s time limit is sent (the hook fails open, follow-up 68), and what the page says of the transcript
  - what must not change: every case of test_prompt_block_words.py and test_prompt_secret_table.py other than the two labels
  - amended 2026-12-26: SECURITY.md is held whole, as lines 73-76 and 78 outside the new block are replaced. In test_prompt_secret_table.py two result lines and one docstring that still described the four characters (gone since UAK-303) say what is shown now; no input or assertion changes. The reason given to the harness is cut at 1,024 bytes
- **Tests:** claude_gets_the_block_json_with_the_prompt_suppressed, no_character_of_the_secret_is_printed, other_harnesses_get_mains_words
- **Verify:** `python3 kit/.uak/tests/test_prompt_hook_original.py && python3 kit/.uak/tests/test_prompt_block_words.py && python3 kit/.uak/tests/test_prompt_secret_table.py`
- **Next step:** the `prompt)` arm of guard's last `case` (the new block reads the harness word as `bash)` does, runs `check_prompt` as it is, which UAK-380 holds, and turns its words and its `exit 2` into the JSON)
