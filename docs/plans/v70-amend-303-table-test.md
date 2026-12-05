# v7.0 amend: UAK-303 holds the four lines of the table test it changes

The author followed the plan's rule: the hooks page does not say a block's words stay out of the transcript, so the message shows the kind and the place only. Four lines of an existing test assert the old message, and the plan listed that file under Reads only. This amend moves it to Paths.

## UAK-303 · A held-back prompt shows the four characters only where the harness keeps them out of the transcript

- **Type:** bug
- **Priority:** P2
- **Estimate:** 2 h
- **Depends on:** UAK-283
- **Paths:** kit/.uak/bin/guard#check_prompt, kit/.uak/tests/test_prompt_block_words.py, kit/.uak/tests/timings/test_prompt_block_words.txt, kit/.uak/tests/test_prompt_secret_table.py
- **Test-First:** yes
- **Acceptance:**
  - UAK-251 names the kind, the place and the first 4 characters of what the prompt scan holds back; whether the harness writes a hook's words into its transcript was not checked (review of UAK-251). After: the hand-in cites the hooks page of Claude Code's documentation (code.claude.com/docs/en/hooks) on what a `UserPromptSubmit` block shows to the person and what reaches the model's context or the transcript. If the page says the words reach either, or does not say, the block shows the kind and the place only; if it says they reach neither, the four characters stay
  - the black box line keeps the kind only, as today; what is held back and what passes is UAK-283's table, unchanged
  - (amend 2026-12-05) the hooks page does not say the words stay out of the transcript, so the block shows the kind and the place only. Four lines of test_prompt_secret_table.py assert the four characters or parse ", starts with": they change to the new words and to nothing else; what the file holds back and passes stays as it is, and its other cases pass unchanged
- **Tests:** the_block_words_follow_the_documented_rule
- **Verify:** `python3 kit/.uak/tests/test_prompt_block_words.py && python3 kit/.uak/tests/test_prompt_secret_table.py`
- **Next step:** the message of `check_prompt` in kit/.uak/bin/guard (after UAK-283)
