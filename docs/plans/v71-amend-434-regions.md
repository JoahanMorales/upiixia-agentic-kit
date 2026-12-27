# v7.1 amend: UAK-434 holds its blocks of install.sh, not the whole file

Why: UAK-434 changes how install.sh places the skills; it holds those blocks only, so that other tasks can work on the file.

## UAK-434 · A kit skill the team removed stays out on `install.sh --update`

- **Type:** bug
- **Priority:** P2
- **Estimate:** 2 h
- **Depends on:** None
- **Paths:** install.sh#block:kit-skills,#block:stack-skills,#block:phase-skills,#block:ext-fetch, kit/.uak/tests/test_install_removed_kit_skill.py, kit/.uak/tests/timings/test_install_removed_kit_skill.txt, kit/.uak/bin/skill
- **Reads:** install.sh, kit/.uak/bin/skill, kit/.uak/tests/test_skill_remove.py
- **Test-First:** yes
- **Acceptance:** what was seen (follow-up 66; read on main 0349420e1 on 2026-12-15): install.sh line 510 `for s in $skills; do putdir …` places every kit skill of the mode; only the fetch of external skills (lines 519 to 525) reads `.uak/skills-removed`, which `uak skill remove` writes for any skill; so a kit skill removed with `uak skill remove` comes back on the next `install.sh --update`, after: a name in `.uak/skills-removed` is not placed by an install or an update, and the installer says it once ("kept out: NAME (your team removed it; uak skill add NAME brings it back)"); for a skill of the stack or of a phase, which `uak skill add` does not know, the sentence says the way that works: "without its line in .uak/skills-removed, an update brings it back"; `uak skill remove` says what an update does now; an unreadable record stops the kit skills as it stops the external ones today; with no record every skill is placed as today, what must not change: every case of test_skill_remove.py
- **Tests:** a_removed_kit_skill_stays_out_on_update, no_record_places_every_skill, remove_says_what_an_update_does
- **Verify:** `python3 kit/.uak/tests/test_install_removed_kit_skill.py && python3 kit/.uak/tests/test_skill_remove.py`
- **Next step:** line 510 of install.sh: the loop moves into the block and reads the record as `ext_fetch` does
