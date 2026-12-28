# v7.1 amend: UAK-474 no longer waits for UAK-330

Why: the amend of 2026-12-22 took `json_field_var` away from UAK-330, whose branch does not change the guard, so the two tasks share no file region. Checked on 2026-12-27: no Path of UAK-330 is in the guard.

## UAK-474 · The guard reads a `\uXXXX` escape of the hook's payload as the character the harness runs

- **Type:** bug
- **Priority:** P1
- **Estimate:** 4 h
- **Depends on:** UAK-376 (its block `hooks-beat` overlaps every function of the guard)
- **Paths:** kit/.uak/bin/guard#json_field,#json_field_var,#new:json_unicode, kit/.uak/docs/WHY.md#new:row:UAK-474, kit/.uak/tests/test_guard_json_unicode.py, kit/.uak/tests/timings/test_guard_json_unicode.txt
- **Reads:** kit/.uak/bin/guard#check_bash,#check_prompt,#norm_cmd,#segments, kit/.uak/tests/test_v592.py#processes,#bash_payload
- **Test-First:** yes
- **Acceptance:**
  - what was seen (2026-12-21, main fc09ac6ca, the payload on stdin of `UAK_BLACKBOX=off bash kit/.uak/bin/guard bash claude`): `{"tool_name":"Bash","tool_input":{"command":"git push --force origin main"}}` exit 2 ("forced push rewrites shared history"); the same with `git pu\u0073h --force origin main` exit 0, no output. `cat .env` exit 2; `cat .en\u0076` exit 0. (`cat .\/.env` exit 2: the `\/` escape is read today.) `json_field` (guard 3935-3946) turns only `\"` and `\\` back (`gsub(/\\"/,"\"",out); gsub(/\\\\/,"\\",out)`), and `json_field_var` (3952-3987) does the same with builtins (`JF=${JF//$P_QQ/"$Q"}; JF=${JF//$P_BB/"$B"}`): a `\u` escape stays six letters for every rule, while a JSON parser gives the harness the letter. No harness is known to escape ASCII today (follow-up 71, not verified here), so the risk is low; the shape is fail-open for every rule, and for `check_prompt` (follow-up 10: a `\u00a0` between the words of a key header passes)
  - after: both readers decode `\uXXXX` in the same pass that reads the other escapes, so `\\u0073` (an escaped backslash, then letters) stays the text `\u0073`: U+0020 to U+007E become the character; U+0080 and above become its UTF-8 bytes; a high and a low surrogate together become the one character's UTF-8 bytes; `\u000a`, `\u000d` and `\u0009` become what the reader gives today for `\n`, `\r` and `\t` (so the segment rules split on them exactly as on `\n`); `\u0022` and `\u005c` become what `\"` and `\\` give
  - refused, in the `command` field only (`block`, with "the guard cannot read an escape of this command (\uXXXX that is not four hex digits, half of a surrogate pair, or a control character it has no reading for), so the command is refused. Write the character itself."): fewer than four hex digits, a surrogate with no partner, U+0000 to U+001F other than the three above, U+007F. In any other field (`prompt`, `cwd`) such an escape stays as text and nothing is refused
  - cost: a payload with no `\u` is read exactly as today (one `case`, no process; the test counts processes for `ls -la src` and `git status`: equal to main's guard). A payload with `\u` may go to the awk reader; bash 3.2 and a payload over 4,096 bytes already do
  - the test, in both readings (as Linux reads it and with `UAK_TEST_SHORT=0`) and for a payload under and over 4,096 bytes: the two commands above are refused; `git pu\ud83d\ude00sh` is read with the four UTF-8 bytes; `echo \\u0073` is read as the text `\u0073`; `\u000a` between `ls` and `git push --force` is refused as `ls\ngit push --force` is; a lone `\ud83d`, `\u00zz`, `\u0000` and `\u001b` in a command are refused with the sentence; the same four in a prompt are not; a prompt holding a key header with `\u00a0` between its words is refused by `check_prompt` as with a space
  - what must not change: every payload without `\u` gives the same JF byte for byte (test_v592.py and test_guard_rule_functions.py pass unchanged); the refusal for an awk that fails (amend of UAK-377) stays
- **Tests:** an_escaped_letter_is_read_as_the_letter, surrogate_pairs_become_one_character, an_escaped_backslash_keeps_its_letters, an_escape_the_guard_cannot_read_refuses_the_command, a_prompt_with_an_escape_is_read_decoded, no_escape_no_extra_process
- **Verify:** `python3 kit/.uak/tests/test_guard_json_unicode.py && python3 kit/.uak/tests/test_v592.py && python3 kit/.uak/tests/test_guard_rule_functions.py`
- **Next step:** the two `gsub` of `json_field` in kit/.uak/bin/guard (near line 5461 on main 767a70a3e), then the loop `while :; do pre=${s%%$P_ESC*}` of `json_field_var` (it already stops at every backslash)

