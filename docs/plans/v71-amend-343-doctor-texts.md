# v7.1 amend: UAK-343 also holds the Spanish texts of its new lines of `doctor`

The setup page shows `doctor`'s lines in Spanish from a table in workspace.js; a new line with no entry fails an existing test.

## UAK-343 · In an adopted project lint judges the kit's files, not the team's, and doctor fails when the guard is not installed

- **Type:** bug
- **Priority:** P0
- **Estimate:** 4 h
- **Depends on:** -
- **Paths:** kit/.uak/bin/lib/lint.sh#lint_all, kit/.uak/bin/doctor#new:block:kit-rules, kit/.uak/tests/test_adopt_kit_rules.py, kit/.uak/tests/timings/test_adopt_kit_rules.txt, kit/.uak/bin/lib/workspace.js
- **Reads:** install.sh, kit/.uak/settings/settings.marathon.json, kit/.uak/bin/lib/settings_merge.py, kit/.uak/tests/test_v41.py
- **Test-First:** yes
- **Acceptance:**
  - what was seen (2026-12-15, main 0349420e1): in the project of the preamble, with the team's AGENTS.md grown to 122 lines and its own PR template of 10 lines, `UAK_AGENT=probe-1 bash .uak/bin/uak lint` printed "BUDGET AGENTS.md: 122 lines / 485 words (max 100 / 1300)", "LINT: PR template must have 5 lines" and "LINT_FAILED 2": the kit's lint fails on two files that are the team's, and the start command reports a lint failure as "fix the plan". In a second project with its own `.claude/settings.json`, the install left that file without the guard (`grep -c guard .claude/settings.json` gave 0) and `bash .uak/bin/doctor` names no guard problem, so Claude Code agents ran with no PreToolUse guard and nothing said so
  - after: when `.uak/ADOPTED` exists, lint's budget of 100 lines and 1300 words applies to `.uak/AGENTS.kit.md` (the kit's rules) and not to the team's AGENTS.md, and the PR-template rule applies only when the template is the kit's (its hash is in known-files.txt); without `.uak/ADOPTED` both rules are today's
  - doctor (every project with `.claude/`): FAIL "the guard is not in .claude/settings.json: agents' commands are not checked. Apply the hooks block of .claude/settings.json.uak-new (or the adoption's proposal)" when no PreToolUse hook entry runs `guard`; WARN in an adopted project when AGENTS.md does not name `.uak/AGENTS.kit.md` (Codex, Cursor and Gemini then do not read the kit's rules), with the one line to add
  - the test builds two projects in throwaway folders (history, own tests, CI, hook, README, a long AGENTS.md and an own PR template; the second with an own `.claude/settings.json`), writes `.uak/ADOPTED` and `.uak/AGENTS.kit.md` as UAK-335 does, and checks lint passes on the team's files and still fails on an AGENTS.kit.md of 101 lines; doctor's FAIL and WARN lines, and that both go once the settings carry the guard and AGENTS.md names the file
  - (amend 2026-12-18, asked by the author; the same need as UAK-344) the setup page shows the lines of `doctor` and `start` in Spanish from tables in kit/.uak/bin/lib/workspace.js, and a new line with no entry fails existing tests (test_setup_guide spanish_journey_has_no_english, test_setup_language). The task holds workspace.js for the rows of its own new lines only (the FAIL and the WARN of doctor and their ways out, in English and Spanish, the command and the paths left as they are); no other line of the file changes
- **Tests:** lint_budget_reads_the_kits_rules_file, the_teams_pr_template_is_not_linted, a_plain_install_lints_as_before, doctor_fails_without_the_guard_hook, doctor_warns_until_agents_md_points_to_the_kit
- **Verify:** `python3 kit/.uak/tests/test_adopt_kit_rules.py && python3 kit/.uak/tests/test_v41.py`
- **Next step:** the first two statements of `lint_all` in kit/.uak/bin/lib/lint.sh (`budget "$ROOT/AGENTS.md" 100 1300` and the `pr_template` check)
