# v7.0 stability amend: UAK-246 holds the repository's .gitattributes

## UAK-246 · Claude Code is told not to name itself in commits and pull requests

- **Type:** bug
- **Priority:** P0
- **Estimate:** 4 h
- **Depends on:** None
- **Paths:** kit/.uak/settings/settings.sprint.json, kit/.uak/settings/settings.marathon.json, .gitattributes, install.sh, kit/.uak/bin/lib/settings_merge.py, kit/.uak/tests/test_settings_attribution.py, kit/.uak/tests/timings/test_settings_attribution.txt
- **Reads:** kit/.githooks/pre-commit, kit/.githooks/pre-push, kit/.uak/bin/wt, docs/blackbox/chilangaton-2026-10.md, kit/.uak/tests/test_install_light.py, kit/.uak/settings/codex.sprint.toml, kit/.gemini/settings.json
- **Test-First:** yes
- **Acceptance:**
  - 10 of the 19 harvested repositories carry AI trailers in their commits; since 2026-11-20, 86 commits in 4 of them (harvest of 2026-12-03). One of the maintainer's projects had 20 commits on a feature branch with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`, and he redid the branch by hand. Neither settings template has an attribution key (read in the code, 2026-12-03), and docs/blackbox/chilangaton-2026-10.md row 9 reported it in October. After: both templates carry the setting that turns off Claude Code's attribution in commits and in pull requests
  - the exact key and value are taken from Claude Code's official settings documentation, and the hand-in cites the page (believed: `"attribution": {"commit": "", "pr": ""}` and the older `"includeCoAuthoredBy": false`; both are written only if the page says both are read). The test checks the installed file's shape (keys and values), never runs the harness
  - a fresh install writes the key. An `--update` of a project whose `.claude/settings.json` is an earlier kit version replaces the file as today. One the team edited gains the key, merged into their file by `kit/.uak/bin/lib/settings_merge.py` (Python 3.8 standard library): every other key and entry of theirs stays byte for byte in meaning, and the rest of the kit's changes still come as `.uak-new`, as today. A value the team set for the key is kept. A file that does not parse, or a machine with no Python, gets today's `.uak-new` and one line saying the key is missing and the command that adds it
  - the settings file the installer writes or merges has LF line endings whatever `core.autocrlf` says, and `.gitattributes` gains `.claude/settings.json text eol=lf` (seen: a hand edit re-saved all 217 lines of the marathon file with other line endings, study of 2026-12-03)
  - the hooks are copied to `.uak/githooks` by one rule that takes every hook of `kit/.githooks`, so the `commit-msg` hook of UAK-247 reaches projects with no other change to install.sh. pre-commit and pre-push are copied and made executable exactly as today, and a team's own `.githooks` stays as today
  - for Codex, Cursor and Gemini the hand-in says, citing each one's official documentation, whether a project file turns off their co-author or "Generated with" line; their files are not changed here (Left for later), and UAK-247 is their defence
  - the two templates are LF in every clone of the kit: a line of the repository's own `.gitattributes` says so. Why (the author, 2026-12-03): a Windows clone checks them out with CRLF, the installed file is now LF, and `update_keeps_what_the_team_wrote` of test_v52.py compares the two byte for byte; with the templates LF everywhere that test passes unchanged
- **Tests:** both_templates_turn_attribution_off, an_edited_settings_file_gains_only_the_key, a_team_value_for_the_key_is_kept, an_unparsable_settings_file_gets_uak_new, settings_are_written_with_lf, every_kit_hook_is_copied
- **Verify:** `python3 kit/.uak/tests/test_settings_attribution.py && python3 kit/.uak/tests/test_install_light.py`
- **Next step:** `put` and the line of install.sh that installs `settings.$mode.json`; the hook copy after `mkdir -p "$target/.uak/githooks"` and the `.gitattributes` loop; the settings page of Claude Code's documentation
