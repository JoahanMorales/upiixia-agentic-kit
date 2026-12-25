# v7.1 amend: UAK-472, --no-blackbox really turns it off

The installer said off while the box stayed on in some existing projects.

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
  - what must not change (apart from the line 718 above): the lines `Done. Next:`, `Continue in the terminal:`, `Continue in the browser:` and `Next:` that other tools read (test_install_choice.py passes unchanged); no other line of install.sh
  - `--no-blackbox` really leaves the box off, and the text says what is so (review of UAK-492, 2026-12-23): install.sh:718 changes only a line that is exactly `Blackbox: on`, so with a read PROJECT.md that has it with CRLF or a trailing space, has `Blackbox: yes`, `**on**`, or has no such line, the installer printed "Black box: off." while the box stayed on. After: in each of these the file ends with one `Blackbox: off` that `enabled` of kit/.uak/bin/bb reads as off, the rest of the file byte for byte as it was (its line ends too); if it cannot be written, the installer says that the box is still on and how to turn it off. The text is chosen by what `bb` would answer after the install, not by the flag
- **Tests:** no_blackbox_turns_off_every_form_of_on, the_closing_text_says_who_the_commit_names, no_blackbox_says_only_off
- **Verify:** `python3 kit/.uak/tests/test_blackbox_wording_install.py && python3 kit/.uak/tests/test_install_choice.py`
- **Next step:** the line `Black box: $blackbox. Agents record kit problems…` of install.sh (735)
