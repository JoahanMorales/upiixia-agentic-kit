# Amend of UAK-295: an agent cannot set UAK_DIRECT_MAIN

One more escape variable the guard treats as the human's. Paths unchanged.

## UAK-295 · The guard's question names `land`, and an agent cannot keep an AI line

- **Type:** bug
- **Priority:** P2
- **Estimate:** 2 h
- **Depends on:** UAK-248, UAK-270, UAK-276
- **Paths:** kit/.uak/bin/guard#check_bash, kit/.uak/tests/test_guard_human_words.py, kit/.uak/tests/timings/test_guard_human_words.txt
- **Reads:** kit/.uak/bin/lib/trailers.sh, kit/.githooks/commit-msg, kit/.uak/tests/test_guard_ai_trailer.py, kit/.uak/tests/test_guard_substitution.py
- **Test-First:** yes
- **Acceptance:**
  - the guard's question before a command with `UAK_HUMAN` lists "plan, allow, retire, register-reviewer, handover of another agent's task, a human integrate" (read 2026-12-04): `land` (UAK-276) is missing. After: the list names `land`, in the same sentence
  - UAK-247 lets a human keep an AI line on purpose with `UAK_KEEP_AI_LINE=1`, and nothing stops an agent from setting it (UAK-248 does not; read on 2026-12-04, its acceptance names no such case). After: a command that sets `UAK_KEEP_AI_LINE` for git or gh is treated as `UAK_HUMAN` is (`assigns`): the person is asked in Claude Code, refused in a harness that cannot ask, with the reason
  - a table test of the forms `assigns` already reads (`VAR=1 git commit`, `env VAR=1 …`, `export VAR=1`, inside `bash -c`), and commands that must pass: a search for the name (`rg UAK_KEEP_AI_LINE`), a commit without it. Every case of test_guard_ai_trailer.py and test_guard_substitution.py passes unchanged; no command that passed before is asked or refused except these
  - found by the author of UAK-265 on 2026-12-04, on main: an agent's command that sets `UAK_DIRECT_MAIN` passes the guard (`UAK_DIRECT_MAIN=1 git push`, `UAK_DIRECT_MAIN=1 git push origin HEAD`, `export UAK_DIRECT_MAIN=1`, `UAK_DIRECT_MAIN=1 git commit -m x`), and the pre-push hook then lets the push to the base through. After: a command that assigns `UAK_DIRECT_MAIN` is the human's, exactly as one that assigns `UAK_HUMAN`: the guard asks the person (or refuses where it cannot ask), in every form (prefix, `export`, `env NAME=1 …`, inside `bash -c`); a command that only names the variable in text (an `echo`, a `grep`) passes. A table of 30 commands, before and after: only those that assign it change.
- **Tests:** the_human_question_names_land, an_agent_setting_keep_ai_line_is_asked, searching_for_the_name_passes, an_agent_cannot_set_direct_main
- **Verify:** `python3 kit/.uak/tests/test_guard_human_words.py && python3 kit/.uak/tests/test_guard_substitution.py`
- **Next step:** the `human_cmd` lines of `check_bash` and the `ask_human` sentence at its end, in kit/.uak/bin/guard
