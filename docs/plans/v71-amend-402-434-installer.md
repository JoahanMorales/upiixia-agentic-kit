# v7.1 amend: UAK-402 and UAK-434, lines of the installer that are in no region

Both move lines that belong to no region, so each holds the whole file, one after the other: UAK-434 is claimed when UAK-402 is handed in.

## UAK-402 · The installer's lines for a project's own hooks name commit-msg, and an update says what it did not save

- **Type:** bug
- **Priority:** P2
- **Estimate:** 2 h
- **Depends on:** -
- **Paths:** install.sh, kit/.uak/tests/test_install_own_hooks_words.py, kit/.uak/tests/timings/test_install_own_hooks_words.txt
- **Reads:** kit/.githooks/commit-msg, kit/.uak/tests/test_install_light.py, kit/.uak/tests/test_update_local_patches.py
- **Test-First:** yes
- **Acceptance:** what was seen (read on 2026-12-15; follow-ups 26 and 43): the line for a project that keeps its own `.githooks` (install.sh line 638) and the line for another hook manager (line 682) say how to call the kit's pre-commit and pre-push from them and do not name commit-msg (UAK-247); `local_patches` compares blob hashes (`hashlist`) and, for text, hashes without CR (`lfhash`), so a kit file whose mode alone changed, or that was only converted to CRLF, is neither saved nor named; the update ends with exit 1 when the save fails (`local_patches`), and the header (lines 1 to 22) does not say so, after: both lines also say how to call `bash .uak/githooks/commit-msg "$1"`; the update says a mode-only and a CRLF-only change in one line each: how many files, nothing to save, and why, without their paths (main's test_update_local_patches_more.py holds that such a file is not listed as a patch; decided 2026-12-24); the header says an update stops with exit 1 when it cannot save an edited kit file, every case of test_install_light.py and test_update_local_patches.py passes unchanged
- **Tests:** own_hooks_line_names_commit_msg, a_hook_manager_line_names_commit_msg, a_mode_only_change_is_named, a_crlf_only_change_is_named
- **Verify:** `python3 kit/.uak/tests/test_install_own_hooks_words.py && python3 kit/.uak/tests/test_install_light.py`
- **Next step:** the `hooks_path=.githooks; say` line and the `*) say "  ~ core.hooksPath is` line of install.sh, each into a new block (`githooks-kept`, `hook-manager-words`); the header goes into the block `usage`, and the `-h|--help` arm, which prints lines 2 to 20 by number, into `help-flag`, so it prints the block whatever its length; then `local_patches`

## UAK-434 · A kit skill the team removed stays out on `install.sh --update`

- **Type:** bug
- **Priority:** P2
- **Estimate:** 2 h
- **Depends on:** None
- **Paths:** install.sh, kit/.uak/tests/test_install_removed_kit_skill.py, kit/.uak/tests/timings/test_install_removed_kit_skill.txt
- **Reads:** install.sh, kit/.uak/bin/skill, kit/.uak/tests/test_skill_remove.py
- **Test-First:** yes
- **Acceptance:** what was seen (follow-up 66; read on main 0349420e1 on 2026-12-15): install.sh line 510 `for s in $skills; do putdir …` places every kit skill of the mode; only the fetch of external skills (lines 519 to 525) reads `.uak/skills-removed`, which `uak skill remove` writes for any skill; so a kit skill removed with `uak skill remove` comes back on the next `install.sh --update`, after: a name in `.uak/skills-removed` is not placed by an install or an update, and the installer says it once ("kept out: NAME (your team removed it; uak skill add NAME brings it back)"); an unreadable record stops the kit skills as it stops the external ones today; with no record every skill is placed as today, what must not change: every case of test_skill_remove.py
- **Tests:** a_removed_kit_skill_stays_out_on_update, no_record_places_every_skill
- **Verify:** `python3 kit/.uak/tests/test_install_removed_kit_skill.py && python3 kit/.uak/tests/test_skill_remove.py`
- **Next step:** line 510 of install.sh: the loop moves into the block and reads the record as `ext_fetch` does
