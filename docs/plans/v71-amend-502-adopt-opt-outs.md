# v7.1 amend: UAK-502, an adoption obeys --no-blackbox and --solo, and the help names every option

Why (2026-12-26, review 1): `install.sh --adopt --no-blackbox TARGET` exits 0, leaves `Blackbox: on` and the project then publishes its black box to `claims-box`: an opt-out ignored without a word; `--solo` is ignored the same way; and the help line leaves out options the parser takes. Earlier why: found while UAK-443, UAK-457, UAK-471 and UAK-496 were reviewed (2026-12-24 to 26): sentences of the kit that name a branch, a command or an option wrongly, and two places that let something through.

## UAK-502 · Small texts of the kit that said something untrue, and two places that let something through

- **Type:** bug
- **Priority:** P1
- **Estimate:** 4 h
- **Depends on:** UAK-457, UAK-443, UAK-460
- **Paths:** install.sh#block:usage,#block:blackbox-text, kit/.githooks/pre-commit, kit/.uak/bin/doctor, kit/.uak/bin/skill, kit/.uak/docs/CLI.md, kit/.uak/bin/lib/adopt.sh, kit/.uak/bin/lib/review-merge.sh#rm_gate_log,#new:rm_no_folders,#rm_prepare_candidate, kit/.uak/tests/test_small_true_words.py, kit/.uak/tests/timings/test_small_true_words.txt, kit/.uak/tests/test_blackbox_wording_install.py, kit/.uak/tests/test_external_skills.py, kit/.uak/tests/test_install_removed_kit_skill.py
- **Reads:** kit/.uak/docs/BLACKBOX.md, kit/.uak/bin/bb, kit/.uak/tests/test_readme.py, kit/.uak/tests/test_direct_main.py
- **Test-First:** yes
- **Acceptance:**
  - (a) The installer's sentence on the black box and the row `tokens` of CLI.md say the branch `claims-box`, where the notes and the token rows go since UAK-443; that row no longer says that the file holds the project's absolute path (false since UAK-457).
  - (b) `uak doctor` no longer names `uak start --update`, which does not exist: it says to run the kit's installer again with --update and the same options; the test does that and the skill arrives.
  - (c) `install.sh --help` shows --adopt with every option the parser of lib/adopt.sh takes (--pilot, --harness, --stack, --skills, --no-mcp, --mcp, --no-blackbox, --solo, --check-timeout, --no-check, --update), and the `USAGE` of lib/adopt.sh names the same ones; the test reads the options from the parser's `case` arms, not from `USAGE`. An option the parser takes and that does nothing is not named: it is made to work or refused.
  - (g) `install.sh --adopt --no-blackbox TARGET`: the adopted project's .uak/PROJECT.md says `Blackbox: off`, the output says so, and after it `uak bb add` and `uak bb flush` publish nothing (no `blackbox/` and no `metrics/` reaches `claims-box`), exactly as after a plain install with --no-blackbox; if the line cannot be written the adoption says that the black box is still on, as the plain install does. `--adopt --solo` leaves `Review-Mode: claims` and says so, as the plain install does. With `--adopt --update` the two options do what they do in a plain `--update`. Without the options nothing of an adoption changes (the same files, the same record).
  - (d) `uak skill remove` says "leave only the names that stay out."
  - (e) kit/.githooks/pre-commit: when the awk that tells the kit's own repository from a project fails, is killed or says nothing, the commit is refused with the reason, where it passed before. UAK_DIRECT_MAIN=1 still passes.
  - (f) The name of a missing command in "Verify passed while X was missing" is cleaned of folders as the quoted line is.
  - Three lines of existing tests change, each a sentence compared word for word with (a), (b) or (d); no other assertion changes.
- **Tests:** the_black_box_is_on_claims_box, doctor_names_a_way_that_exists, help_names_every_option_of_adopt, a_failed_awk_opens_no_base, a_missing_command_names_no_folder, an_adoption_obeys_no_blackbox_and_solo
- **Verify:** `python3 kit/.uak/tests/test_small_true_words.py`
- **Next step:** the block blackbox-text of install.sh; patches and notes are with the maintainer
