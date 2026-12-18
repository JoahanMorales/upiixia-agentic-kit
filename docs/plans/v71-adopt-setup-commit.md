# v7.1, third part: the setup commit of an adopted project takes only what the kit placed

The source is the two reviews of UAK-346 on 2026-12-18 (the guide's "Adopt an existing project"). Both rejected for the
same class of defect, and it is not the guide's: the guide only repeats the line `uak start` prints. Looked for on main
9927763c5 on 2026-12-18 before it became a task. No project or person is named.

1 task, 4 h, UAK-470. UAK-346 (the guide's block) waits for it and then copies its line.

## UAK-470 · The setup commit of an adopted project takes only what the kit placed, and adoption says which of the team's untracked files hold secrets

- **Type:** bug
- **Priority:** P0
- **Estimate:** 4 h
- **Depends on:** UAK-343
- **Paths:** kit/.uak/bin/start, kit/.uak/bin/lib/adopt.sh, kit/.uak/bin/lib/workspace.js, kit/.uak/tests/test_adopt_setup_commit.py, kit/.uak/tests/timings/test_adopt_setup_commit.txt, kit/.uak/tests/test_setup_language.py
- **Reads:** install.sh#adopt, kit/.uak/bin/lib/adopt_write.py, kit/.uak/bin/secret-scan, kit/.uak/tests/test_start_adopted.py, kit/.uak/tests/test_adopt_takes_over_nothing.py, docs/GUIDE.md#block:adopt
- **Test-First:** yes
- **Acceptance:**
  - what was seen (2026-12-18, reviews of UAK-346, played in throwaway repositories with a bare remote): a team repository with its own pre-commit hook (so adoption leaves the hooks alone and the kit's secret scan never runs), a `.gitignore` that does not name `.env`, and untracked files of the team: `.env`, `.claude/settings.local.json`, `.codex/auth.json`, `.cursor/mcp.json`, `.mcp.json`. `uak start` prints, as the step "Publish the kit" and as its `push the kit to main` way out, `git add -A && git commit -m 'chore: uak setup' && git push -u origin HEAD:main` (kit/.uak/bin/start lines 148 and 281). Run as printed, it commits and pushes every one of those files; nothing refuses or warns; the installer's output and `.uak/ADOPTION.md` say there is no secret finding. `.uak/installed-files.txt` does not list the root files the installer creates or merges (`.claude/settings.json`, `.claude/CLAUDE.md`, `.codex/config.toml`, `.codex/hooks.json`, `.cursor/hooks.json`, `.cursor/rules/uak.mdc`, `.gemini/settings.json`, `.gitattributes`, `.github/workflows/uak.yml`, `.github/pull_request_template.md`, `AGENTS.md`), so no command can be built from it today
  - after, the record: a finished adoption (and an update of one) writes `.uak/adopt/placed.txt`: one path per line, every file the run created in the project, inside `.uak/` or not, and nothing the team had (tracked or untracked) before the run; paths with a space, a tab or a non-ASCII byte are written so that `git add --pathspec-from-file` reads them (the test stages from the file and compares the index with the set of files the run created, taken from a listing before and after)
  - after, the line: in a project with `.uak/ADOPTED`, both places of `start` print `git add --pathspec-from-file=.uak/adopt/placed.txt && git commit -m 'chore: uak setup' && git push -u REMOTE HEAD:BASE`, and one more hint line says that a protected BASE takes the same commit through a pull request; without `.uak/ADOPTED` the line is today's, byte for byte (the test compares with main's `start`). When the record is missing or is not a regular file, `start` says so and prints no `git add` line
  - after, the warning: adoption looks at the team's untracked, not ignored files (names only, never contents) and lists in its output and in `.uak/ADOPTION.md`, under what only the human decides, those whose name is a secret's by the kit's own rule (the patterns of kit/.uak/bin/secret-scan for file names, plus `.env`, `.env.*`, `*.pem`, `auth.json`, `oauth*.json`, `settings.local.json`, `.mcp.json` and `mcp.json` the team already had), at most 20 and then a count; and when the team's hooks are kept it says in one sentence that the kit's secret scan does not run on the team's commits until the hooks call it. With none, it says nothing new
  - the test plays the fixture above with and without the proposal applied: after the printed line, none of the team's untracked files is in the commit or on the remote, every file of `.uak/adopt/placed.txt` is, and `uak plan` and `uak start` then go on; a second adoption (update) keeps the record true; hostile names (a newline, a leading dash, `..`, 300 characters, an ANSI escape) never reach a command line or the terminal raw
  - the new lines of `start` carry their codes and their Spanish in kit/.uak/bin/lib/workspace.js (GATE and CODES), and test_setup_language.py gains only the new names in `start_codes()`
- **Tests:** placed_txt_lists_what_the_run_created_and_nothing_else, the_printed_line_commits_none_of_the_teams_files, a_plain_project_prints_todays_line, adoption_names_untracked_secret_files, kept_hooks_are_said_not_to_scan
- **Verify:** `python3 kit/.uak/tests/test_adopt_setup_commit.py && python3 kit/.uak/tests/test_start_adopted.py && python3 kit/.uak/tests/test_adopt_takes_over_nothing.py`
- **Next step:** the line `push_cmd="git add -A && …"` of kit/.uak/bin/start (281) and the `GENERATED=` list of kit/.uak/bin/lib/adopt.sh (865): the record is written where the run copies its new files back
