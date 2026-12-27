# v7.1 amend: UAK-502, small texts that said something untrue

Why: found while UAK-443, UAK-457, UAK-471 and UAK-496 were reviewed (2026-12-24 to 26): sentences of the kit that name a branch, a command or an option wrongly, and two places that let something through.

## UAK-502 · Small texts of the kit that said something untrue, and two places that let something through

- **Type:** bug
- **Priority:** P1
- **Estimate:** 2 h
- **Depends on:** UAK-457, UAK-443, UAK-460
- **Paths:** install.sh#block:usage,#block:blackbox-text, kit/.githooks/pre-commit, kit/.uak/bin/doctor, kit/.uak/bin/skill, kit/.uak/docs/CLI.md, kit/.uak/bin/lib/review-merge.sh#rm_gate_log,#new:rm_no_folders,#rm_prepare_candidate, kit/.uak/tests/test_small_true_words.py, kit/.uak/tests/timings/test_small_true_words.txt, kit/.uak/tests/test_blackbox_wording_install.py, kit/.uak/tests/test_external_skills.py, kit/.uak/tests/test_install_removed_kit_skill.py
- **Reads:** kit/.uak/bin/lib/adopt.sh, kit/.uak/tests/test_readme.py, kit/.uak/tests/test_direct_main.py
- **Test-First:** yes
- **Acceptance:**
  - (a) The installer's sentence on the black box and the row `tokens` of CLI.md say the branch `claims-box`, where the notes and the token rows go since UAK-443; that row no longer says that the file holds the project's absolute path (false since UAK-457).
  - (b) `uak doctor` no longer names `uak start --update`, which does not exist: it says to run the kit's installer again with --update and the same options; the test does that and the skill arrives.
  - (c) `install.sh --help` shows --adopt with every option lib/adopt.sh takes, --pilot too.
  - (d) `uak skill remove` says "leave only the names that stay out."
  - (e) kit/.githooks/pre-commit: when the awk that tells the kit's own repository from a project fails, is killed or says nothing, the commit is refused with the reason, where it passed before. UAK_DIRECT_MAIN=1 still passes.
  - (f) The name of a missing command in "Verify passed while X was missing" is cleaned of folders as the quoted line is.
  - Three lines of existing tests change, each a sentence compared word for word with (a), (b) or (d); no other assertion changes.
- **Tests:** the_black_box_is_on_claims_box, doctor_names_a_way_that_exists, help_names_every_option_of_adopt, a_failed_awk_opens_no_base, a_missing_command_names_no_folder
- **Verify:** `python3 kit/.uak/tests/test_small_true_words.py`
- **Next step:** the block blackbox-text of install.sh; patches and notes are with the maintainer
