# v7.1 amend: UAK-387 also holds `lib/core.sh#identity`

A long `.uak-env` stalled the commands that refuse with No identity.

## UAK-387 · What `uak` echoes of an ID or a `.uak-env` line is cleaned, and `review --help` lists the causes

- **Type:** bug
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** -
- **Paths:** kit/.uak/bin/uak, kit/.uak/bin/lib/core.sh#bad_id,#identity, kit/.uak/tests/test_dispatcher_echo_clean.py, kit/.uak/tests/timings/test_dispatcher_echo_clean.txt
- **Reads:** kit/.uak/bin/lib/untrusted.sh, kit/.uak/bin/lib/hints.sh, kit/.uak/bin/lib/memory.sh#REJECT_CAUSES, kit/.uak/tests/test_v511.py, kit/.uak/tests/test_unknown_command_hints.py
- **Test-First:** yes
- **Acceptance:**
  - what was seen (2026-12-15, main 0349420e1; follow-ups 27, 29 and 41): in a throwaway Git folder, `bash kit/.uak/bin/uak` with the word `zz`, ESC `[31mRED`, a CR and `OK fake` printed `ERROR: Unknown command: zz`, then the ESC, the CR and `OK fake` as they came (`od -c`), from line 123 of kit/.uak/bin/uak; `bad_id` (core.sh) prints `'$1'` as typed; the `.uak-env` reader skips a `UAK_AGENT` value with a character outside `A-Za-z0-9_.-` with `continue` and no word (bin/uak line 46), so the identity silently stays the shell's; the help of review (read `uak review --help`) prints the usage line with `--cause CAUSE` and not the eight causes of `REJECT_CAUSES`, so a reviewer probes with a write to learn them
  - after: the ID of `bad_id` is shown through `uak_clean`, cut at 40 characters with the cut said; the first words and `UAK_CODE` stay; a skipped `.uak-env` line prints once on stderr which key it skipped and why (no value shown); the help of review prints a second line `--cause: one of …` read from `REJECT_CAUSES`
  - kit/.uak/bin/uak stays within the 330 lines test_v511.py holds; every case of test_unknown_command_hints.py passes unchanged
  - the `Unknown command` line of the run above (follow-up 71 too) is UAK-418's, in its block `unknown-command`
  - (amend 2026-12-21, asked by the gate) the lines that read `.uak-env` and print the shell value sit in the dispatcher outside every region (and one in `hack_env_file`), so the change cannot fit in two new blocks. The task holds the whole file `kit/.uak/bin/uak` until it merges; it changes only the `.uak-env` reading, the skip line, the cleaned echo and the help line, and every existing region marker stays where it is
  - (amend 2026-12-22, asked by the author) a `.uak-env` an agent can write must not stall a command: the dispatcher says the first 5 skipped lines and then one line with how many more were skipped, and `identity` in lib/core.sh (it reads `.uak-env` again when there is no identity and started three processes for every `UAK_AGENT=` line: 8,000 lines took 63.8 s on main) keeps the last such line in its loop and cleans it once after it: the same sentence, the same bytes. With 8,000 bad lines every command answers in under 2 s here, also the ten that refuse with No identity
- **Tests:** a_bad_id_is_shown_cleaned, a_skipped_uak_env_line_is_said, review_help_lists_the_causes
- **Verify:** `python3 kit/.uak/tests/test_dispatcher_echo_clean.py && python3 kit/.uak/tests/test_v511.py`
- **Next step:** the `.uak-env` loop at the top of kit/.uak/bin/uak (into the new block `uak-env`), then the `uak CMD --help` loop after `usage` (into the new block `command-help`); `bad_id` in lib/core.sh
