# v7.0 stability amend: UAK-263 raises the line bound of the dispatcher

## UAK-263 · A wrong command or flag points at what exists

- **Type:** improvement
- **Priority:** P2
- **Estimate:** 2 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/lib/hints.sh#unknown_hint,#unexpected_arg, kit/.uak/bin/lib/claim.sh#claim_args_check, kit/.uak/tests/test_unknown_command_hints.py, kit/.uak/tests/timings/test_unknown_command_hints.txt, kit/.uak/tests/test_v511.py#engine_is_split_and_finds_its_libraries
- **Reads:** kit/.uak/bin/lib/commands.tsv, kit/.uak/bin/uak, kit/.uak/tests/test_cli_spelling_hints.py
- **Test-First:** yes
- **Acceptance:**
  - in the harvest of 2026-12-03, `uak wt` was answered "Unknown command: wt … Did you mean: up" 10 times and `uak cli` "Did you mean: claim" twice. After: a name that is a script of `.uak/bin` and not a uak command is answered with that script (`bash .uak/bin/wt new ID`, `bash .uak/bin/smoke`), never with an unrelated command; `uak cli` says `uak help` lists the commands
  - `uak claim ID` without `--branch` and `--worktree` says, after today's words, that a task is started with `bash .uak/bin/wt new ID`, which claims it
  - "Unexpected argument: --agents (quote multi-word values …)": for a word that starts with `-` the hint says it is not a flag of that command and prints the command's usage line; the quoting hint stays for a bare word
  - the first words, exit codes and UAK_CODE of these errors are unchanged, and the cases of test_cli_spelling_hints.py pass unchanged
  - `engine_is_split_and_finds_its_libraries` of test_v511.py holds the dispatcher `kit/.uak/bin/uak` to 300 lines, and it has exactly 300 on the main branch: any task that adds a line to it fails (the author of UAK-278, 2026-12-03; UAK-274, UAK-276 and UAK-278 each add a block of a few lines for a new command or flag). The bound becomes 330, with a comment that says what it is for (the dispatcher only dispatches: logic goes to the libraries) and names the blocks v7.0 adds; a human allows the changed line
- **Tests:** a_kit_script_name_points_at_the_script, claim_without_flags_points_at_wt_new, an_unknown_flag_prints_the_usage
- **Verify:** `python3 kit/.uak/tests/test_unknown_command_hints.py && python3 kit/.uak/tests/test_cli_spelling_hints.py`
- **Next step:** `unknown_hint` and `unexpected_arg` in kit/.uak/bin/lib/hints.sh; `claim_args_check` in kit/.uak/bin/lib/claim.sh
