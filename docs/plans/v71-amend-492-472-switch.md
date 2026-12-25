# v7.1 amend: UAK-492 and UAK-472, the black box switch stops every automatic publish

The review of UAK-472 found that token counts were pushed with the black box off.

## UAK-492 · With the black box off, no hook publishes token counts either

- **Type:** bug
- **Priority:** P0
- **Estimate:** 2 h
- **Depends on:** UAK-352
- **Paths:** kit/.uak/bin/tokens, kit/.uak/docs/CLI.md#row:tokens, kit/.uak/docs/WHY.md#new:row:UAK-492, kit/.uak/tests/test_tokens_switch.py, kit/.uak/tests/timings/test_tokens_switch.txt
- **Reads:** kit/.uak/bin/hook#tokens_publish, kit/.uak/bin/bb, kit/.uak/bin/lib/config.sh, kit/.uak/docs/BLACKBOX.md, kit/.uak/tests/test_tokens_coverage.py, kit/.uak/tests/test_tokens_publish_reach.py, kit/.uak/tests/test_tokens_pause_said.py
- **Test-First:** yes
- **Acceptance:**
  - what was seen (2026-12-23, review of UAK-472 at 992aba099, an install with `--no-blackbox` into a throwaway repository with a local remote): the installed Stop hook still pushed `tokens/<machine>.md` to the claims branch, with the project's absolute path (`Root:`), in a commit with the person's Git name and email. `tokens_publish` of the hook starts `tokens --publish --quiet`, and nothing on that way reads the switch that BLACKBOX.md and the installer name as the way out
  - after: `tokens --publish --quiet`, the hooks' automatic publish, writes and pushes nothing when the black box is off, by the same rule as `enabled` of kit/.uak/bin/bb (`UAK_BLACKBOX` as off, 0, no or false; `Blackbox:` of the checkout's `.uak/PROJECT.md` as off, no, false or 0 in any case), read before the transcripts are scanned. It ends 0, prints nothing and leaves no black box line. If the value cannot be read, it does what `bb` does in that case
  - after: `tokens --publish` typed by a person still publishes with the black box off, since they asked for it, and says in one line that the automatic publish is off. Reading (`tokens`, `--team`, the budget check) does not change
  - the team's totals then miss that machine: `--team` goes on counting it as NOT REPORTED where it does today. The row `tokens` of CLI.md says that the switch stops the automatic publish, and that the published file holds the project's path
  - the test runs the installed Stop hook, and the other hooks that call `tokens_publish`, against a local remote: off by the file, off by the variable, on; and looks at every file of the claims branch, not only at tokens/
  - what must not change: with the black box on, the file that is published, byte for byte apart from its time; the 30 min and 24 h waits; the time of a Stop hook. `Root:` stays: `--team` needs it, and the task files carry the worktree's path as well, because the protocol uses it
- **Tests:** off_in_the_file_publishes_nothing, off_by_the_variable_publishes_nothing, a_person_can_still_publish, on_publishes_as_before
- **Verify:** `python3 kit/.uak/tests/test_tokens_switch.py && python3 kit/.uak/tests/test_tokens_coverage.py && python3 kit/.uak/tests/test_tokens_publish_reach.py && python3 kit/.uak/tests/test_tokens_pause_said.py`
- **Next step:** the line `if [ "$publish" = yes ]; then` of kit/.uak/bin/tokens (437)

## UAK-472 · The installer's closing text says who the black box's commit names

- **Type:** bug
- **Priority:** P0
- **Estimate:** 1 h
- **Depends on:** UAK-492 (with the black box off nothing else is pushed by itself)
- **Paths:** install.sh, kit/.uak/tests/test_blackbox_wording_install.py, kit/.uak/tests/timings/test_blackbox_wording_install.txt
- **Reads:** kit/.uak/docs/BLACKBOX.md, kit/.uak/tests/test_blackbox_wording.py, kit/.uak/tests/test_install_choice.py
- **Test-First:** yes
- **Acceptance:**
  - correction (2026-12-23, main 10de9bece, an install into a throwaway repository with a local remote): the plan said that the lines carry no names, paths or code, and that is false. `clean` of kit/.uak/bin/bb takes out what looks like a secret (the whole line), e-mail addresses, commit IDs, and the paths it knows (the repository, the home folder, the temporary folders). It does not know a person's name, a relative path, another absolute path or a piece of code: a note with all four was published as written. The same push carries `metrics/*.tsv`, with commands, times and the agent's name. So no sentence may say or suggest that the notes hold no names, paths or code; where the text below still says it, this point wins
  - what was seen (2026-12-21, main fc09ac6ca, `sed -n 735,736p install.sh`): every install ends with "Black box: on. Agents record kit problems in claims:blackbox/ so the kit can be fixed" and "(no code, paths or identities). Turn off any time: 'Blackbox: off' in .uak/PROJECT.md." The text is inside the `cat <<EOF` at the end of the file, outside every function, so only the whole file can hold it (the split from UAK-471: with install.sh in that task, the privacy wording would wait for the installer's fix)
  - after, the closing text says: "Black box: on. Kit problems, the uak commands run and token counts (with this folder's path) are pushed to this repository's claims branch, in commits with your Git name and email. Notes can contain names, paths or code, and anyone who can read the repository can read them. Turn off: commit 'Blackbox: off' in .uak/PROJECT.md, or install with --no-blackbox." With the black box off (`--no-blackbox`, or an --update of a project that has it off) it says "Black box: off." and no more: true once UAK-492 is on main, and the test shows it by running the installed Stop hook against a local remote in both states. "commit" is there because each checkout reads its own `.uak/PROJECT.md`: an older worktree goes on with the old value (review of 2026-12-23)
  - the test runs one real install into a throwaway repository (`--mode sprint --harness claude --terminal`, `UAK_EXTERNAL_SKILLS=off`, stdin closed, bounded at 120 s) and reads the closing text with a reader of its own: the block that holds "Black box:" says that the commit carries the Git name and email and that a note can hold names, paths or code, and it holds none of `anonym`, `no code`, `no names`, `no identities`. A note with those kinds of text, published to a local remote, shows that the sentence is true; a second install with `--no-blackbox` has neither the word nor the sentence
  - what must not change: the lines `Done. Next:`, `Continue in the terminal:`, `Continue in the browser:` and `Next:` that other tools read (test_install_choice.py passes unchanged); no other line of install.sh
- **Tests:** the_closing_text_says_who_the_commit_names, no_blackbox_says_only_off
- **Verify:** `python3 kit/.uak/tests/test_blackbox_wording_install.py && python3 kit/.uak/tests/test_install_choice.py`
- **Next step:** the line `Black box: $blackbox. Agents record kit problems…` of install.sh (735)
