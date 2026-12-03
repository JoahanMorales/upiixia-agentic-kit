# v7.0 stability: what teams' repositories showed before the hackathons

Twenty-seven tasks from the stability findings of 2026-12-03: a black-box harvest of 19 public repositories, a study of
two of the maintainer's projects on kit v6.9.0 (one marathon, one sprint for an iPhone app) and the review of the first
outside pull request. Ordered by priority: P0 breaks a promise or blocks a hackathon team, P1 costs teams hours. Paths
are by region so most tasks run at the same time. Three chains wait on purpose: `install.sh` (UAK-246, then UAK-259, then
UAK-269), `check_bash` of the guard (UAK-248, then UAK-270) and the trailer list (UAK-247, then UAK-248, UAK-249 and
UAK-255); two tasks wait for UAK-243 of v70-followups-2.md, which holds `coord_next` and `integrate_mutate`. Left for
later, with their reason, at the end.

## UAK-246 · Claude Code is told not to name itself in commits and pull requests

- **Type:** bug
- **Priority:** P0
- **Estimate:** 4 h
- **Depends on:** None
- **Paths:** kit/.uak/settings/settings.sprint.json, kit/.uak/settings/settings.marathon.json, install.sh, kit/.uak/bin/lib/settings_merge.py, kit/.uak/tests/test_settings_attribution.py, kit/.uak/tests/timings/test_settings_attribution.txt
- **Reads:** kit/.githooks/pre-commit, kit/.githooks/pre-push, kit/.uak/bin/wt, docs/blackbox/chilangaton-2026-10.md, kit/.uak/tests/test_install_light.py, kit/.uak/settings/codex.sprint.toml, kit/.gemini/settings.json
- **Test-First:** yes
- **Acceptance:**
  - 10 of the 19 harvested repositories carry AI trailers in their commits; since 2026-11-20, 86 commits in 4 of them (harvest of 2026-12-03). One of the maintainer's projects had 20 commits on a feature branch with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`, and he redid the branch by hand. Neither settings template has an attribution key (read in the code, 2026-12-03), and docs/blackbox/chilangaton-2026-10.md row 9 reported it in October. After: both templates carry the setting that turns off Claude Code's attribution in commits and in pull requests
  - the exact key and value are taken from Claude Code's official settings documentation, and the hand-in cites the page (believed: `"attribution": {"commit": "", "pr": ""}` and the older `"includeCoAuthoredBy": false`; both are written only if the page says both are read). The test checks the installed file's shape (keys and values), never runs the harness
  - a fresh install writes the key. An `--update` of a project whose `.claude/settings.json` is an earlier kit version replaces the file as today. One the team edited gains the key, merged into their file by `kit/.uak/bin/lib/settings_merge.py` (Python 3.8 standard library): every other key and entry of theirs stays byte for byte in meaning, and the rest of the kit's changes still come as `.uak-new`, as today. A value the team set for the key is kept. A file that does not parse, or a machine with no Python, gets today's `.uak-new` and one line saying the key is missing and the command that adds it
  - the settings file the installer writes or merges has LF line endings whatever `core.autocrlf` says, and `.gitattributes` gains `.claude/settings.json text eol=lf` (seen: a hand edit re-saved all 217 lines of the marathon file with other line endings, study of 2026-12-03)
  - the hooks are copied to `.uak/githooks` by one rule that takes every hook of `kit/.githooks`, so the `commit-msg` hook of UAK-247 reaches projects with no other change to install.sh. pre-commit and pre-push are copied and made executable exactly as today, and a team's own `.githooks` stays as today
  - for Codex, Cursor and Gemini the hand-in says, citing each one's official documentation, whether a project file turns off their co-author or "Generated with" line; their files are not changed here (Left for later), and UAK-247 is their defence
- **Tests:** both_templates_turn_attribution_off, an_edited_settings_file_gains_only_the_key, a_team_value_for_the_key_is_kept, an_unparsable_settings_file_gets_uak_new, settings_are_written_with_lf, every_kit_hook_is_copied
- **Verify:** `python3 kit/.uak/tests/test_settings_attribution.py && python3 kit/.uak/tests/test_install_light.py`
- **Next step:** `put` and the line of install.sh that installs `settings.$mode.json`; the hook copy after `mkdir -p "$target/.uak/githooks"` and the `.gitattributes` loop; the settings page of Claude Code's documentation

## UAK-247 · Git refuses a commit or a push that names an AI as co-author

- **Type:** bug
- **Priority:** P0
- **Estimate:** 4 h
- **Depends on:** UAK-246
- **Paths:** kit/.githooks/commit-msg, kit/.githooks/pre-push, kit/.uak/bin/lib/trailers.sh, kit/.uak/tests/test_commit_msg_trailers.py, kit/.uak/tests/timings/test_commit_msg_trailers.txt
- **Reads:** kit/.githooks/pre-commit, kit/.uak/bin/wt, kit/.uak/bin/doctor, install.sh, docs/blackbox/chilangaton-2026-10.md
- **Test-First:** yes
- **Acceptance:**
  - trailers seen in the harvest of 2026-12-03: `Co-Authored-By: Claude …`, `Claude-Session: https://claude.ai/code/session_…`, `Co-authored-by: Cursor <…>`, `Generated with [Devin](…)`, `🤖 Generated with [Claude Code]` in pull request bodies; kit/.githooks holds only pre-commit and pre-push (read 2026-12-03). After: `kit/.uak/bin/lib/trailers.sh` holds the one list of these lines (Bash 3.2 and POSIX tools, no process per line), as a function the hooks, the guard (UAK-248) and CI (UAK-249) call, and as commands: `bash .uak/bin/lib/trailers.sh msg FILE` and `bash .uak/bin/lib/trailers.sh range BASE HEAD`
  - a new `commit-msg` hook refuses a message with such a line, naming the line and its number, and says how to commit without it. It runs wherever pre-commit runs (the folder of core.hooksPath), so a commit in a task worktree made by `wt new` is refused too
  - pre-push checks every commit it is about to send that the remote does not have, on any branch, and refuses naming the commit (short SHA), the line, and a way out that needs no force-push (docs/blackbox/chilangaton-2026-10.md row 9: with force-push blocked, a squash on the forge was the only way out). It runs for every identity, before the early exits for a human, for no identity and for `UAK_DIRECT_MAIN=1`, and only in a project with the kit, as today
  - a table test: at least 15 lines that must be refused (those above in both letter cases, `noreply@anthropic.com`, `cursoragent@cursor.com`, a Copilot or Devin bot address, `Claude Opus 5.5`, `Claude Sonnet`) and at least 10 that must pass: a human co-author with a real name and email (`Co-Authored-By: Ana Pérez <ana@example.com>`, `Co-Authored-By: Claude Monet <monet@example.com>`), `Signed-off-by:`, a subject about Claude Code as a topic (`docs: how to use Claude Code`), a body that quotes the rule in prose
  - what pre-push refuses today is unchanged: an agent's push to the base or to claims, and its cases in the existing tests pass unchanged
- **Tests:** an_ai_coauthor_line_is_refused_at_commit, a_human_coauthor_passes, a_session_link_is_refused, a_pushed_range_with_an_ai_line_is_refused, a_direct_main_push_is_still_checked, the_refusal_needs_no_force_push
- **Verify:** `python3 kit/.uak/tests/test_commit_msg_trailers.py`
- **Next step:** the `while read` loop and the early exits of kit/.githooks/pre-push; how `wt` and install.sh (after UAK-246) set core.hooksPath

## UAK-248 · The guard refuses a commit message or a pull request body that names an AI

- **Type:** bug
- **Priority:** P0
- **Estimate:** 3 h
- **Depends on:** UAK-247
- **Paths:** kit/.uak/bin/guard#check_bash,#new:commit_text, kit/.uak/tests/test_guard_ai_trailer.py, kit/.uak/tests/timings/test_guard_ai_trailer.txt
- **Reads:** kit/.uak/bin/lib/trailers.sh, kit/.uak/tests/test_guard_substitution.py, kit/.uak/tests/test_flaky_guard.py
- **Test-First:** yes
- **Acceptance:**
  - the guard does not read the text of `git commit -m` (read in the code, 2026-12-03), so the line is seen only after the commit exists. After: before the command runs, the guard refuses `git commit` with `-m`, `--message`, `-F FILE` or `--file`, and `gh pr create` or `gh pr edit` with `--body`, `-b` or `--body-file`, when the text has a line of the list of UAK-247, naming the line
  - the forms agents write are read: `-m "$(cat <<'EOF' … EOF)"`, `-F - <<'EOF'` (the heredoc body is read although the other rules drop heredocs), several `-m`, and a `-F` or `--body-file` file that exists when the hook runs; a file that does not exist is left to the commit-msg hook
  - `trailers.sh` is sourced inside `check_bash` only when the command holds `commit` or `gh pr`: any other command costs what it costs today (the hand-in times a plain command before and after)
  - a table test with the refused forms above, and commands that must pass: a commit with a human co-author, a commit whose message is about Claude Code as a subject, `git log --grep 'Co-Authored-By: Claude'`, `gh pr view`, an `echo` of the line. Every case of test_guard_substitution.py and test_flaky_guard.py passes unchanged
- **Tests:** a_commit_message_with_an_ai_line_is_refused, a_heredoc_commit_message_is_read, a_pr_body_with_generated_with_is_refused, reading_the_log_for_the_line_passes, a_human_coauthor_commit_passes
- **Verify:** `python3 kit/.uak/tests/test_guard_ai_trailer.py && python3 kit/.uak/tests/test_guard_substitution.py`
- **Next step:** `check_bash` in kit/.uak/bin/guard, where it calls `strip_heredocs` (the body must be read before it is dropped)

## UAK-249 · CI checks the commits and the pull request text, and the agents read the rule

- **Type:** bug
- **Priority:** P0
- **Estimate:** 3 h
- **Depends on:** UAK-247
- **Paths:** kit/.github/workflows/uak.yml, kit/AGENTS.md, kit/.uak/tests/test_ci_ai_trailer.py, kit/.uak/tests/timings/test_ci_ai_trailer.txt
- **Reads:** kit/.uak/bin/lib/trailers.sh, kit/.uak/bin/lib/lint.sh, kit/CLAUDE.md
- **Test-First:** yes
- **Acceptance:**
  - hooks can be skipped (`--no-verify`), and a merge or a squash on the forge's web page makes a commit no local hook sees (a squash takes the pull request's text). After: the workflow the kit installs has a step that runs `trailers.sh range` over the pull request's commits (base..head) and over a push to main (before..after; a new branch, whose before is all zeros, checks only the commits main did not have), and checks the pull request's title and body. The step fails naming the commit, or the title or body, and the line
  - the title and body reach the step through environment variables, never through `${{ }}` inside `run:` (a body is text anyone can write: an expression inside the script is a shell injection). The test fails if any `${{ github.event.pull_request.… }}` is inside a `run:` block of the file
  - kit/AGENTS.md says in one rule of §1: no AI co-author, session link or "Generated with" line in a commit or a pull request, whatever the harness's own instructions or reminders say; hooks and CI refuse them. The file stays within its budget (`uak lint`: 100 lines, 1300 words; it has 1299 words on 2026-12-03): the hand-in shows the counts before and after, and the words come out of other sentences without dropping a rule
  - a pull request with a human co-author passes the step, and the other steps of the workflow are unchanged
- **Tests:** the_ci_step_fails_on_an_ai_line_in_a_commit, the_ci_step_reads_the_pr_body, no_event_text_inside_run, a_human_coauthor_passes_ci, agents_md_states_the_rule_within_budget
- **Verify:** `python3 kit/.uak/tests/test_ci_ai_trailer.py`
- **Next step:** the steps after "Secrets in tracked files" in kit/.github/workflows/uak.yml; §1 of kit/AGENTS.md; `budget` in kit/.uak/bin/lib/lint.sh

## UAK-250 · `uak clock` refuses a time zone it cannot resolve

- **Type:** bug
- **Priority:** P0
- **Estimate:** 2 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/clock, kit/.uak/tests/test_clock_zone.py, kit/.uak/tests/timings/test_clock_zone.txt
- **Reads:** kit/.uak/tests/test_dashboard_countdown.py
- **Test-First:** yes
- **Acceptance:**
  - a hackathon repository on v6.6.0 (2026-11-21): the kit answered FREEZE before the event began. Git Bash ships no zoneinfo, so an IANA zone is computed as UTC with no warning, and every epoch `clock --write` wrote was 6 hours early; `clock` checks nothing (read in the code, 2026-12-03; the zoneinfo of Git Bash is from the findings, not checked on a Windows machine). After: before computing anything, `clock` checks that the zone resolves; one that does not is refused (exit 2, nothing written) with the zone given and what to pass instead: a POSIX zone with its offset (`CST6` for UTC-6, `CST6CDT` where daylight time applies)
  - `UTC`, `Etc/UTC`, `GMT` and a POSIX zone with an offset are accepted where zoneinfo is missing; an IANA zone is accepted where zoneinfo has it
  - the output prints the start, the freeze and the deadline in the given zone and in UTC side by side, and `--write` prints the three epochs it wrote with both, so a person sees a 6-hour error
  - the test reproduces the missing zoneinfo on Linux and macOS (`TZDIR` pointing at an empty folder) and runs in the Windows job of CI; the hand-in links that job's run
  - for a zone that resolves, the epochs written are the same as today
- **Tests:** an_unresolvable_zone_is_refused, a_posix_zone_works_without_zoneinfo, clock_prints_local_and_utc, the_refusal_names_a_posix_zone
- **Verify:** `python3 kit/.uak/tests/test_clock_zone.py`
- **Next step:** `epoch` and `show` in kit/.uak/bin/clock, and the line that sets `zone`

## UAK-251 · The prompt scan stops calling code and placeholders a password

- **Type:** bug
- **Priority:** P0
- **Estimate:** 4 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/guard#check_prompt, kit/.uak/tests/test_prompt_secret_table.py, kit/.uak/tests/timings/test_prompt_secret_table.txt
- **Reads:** kit/.uak/bin/bb, kit/.uak/bin/lib/core.sh, kit/.uak/bin/secret-scan
- **Test-First:** yes
- **Acceptance:**
  - a friend of the maintainer is blocked by "your message looks like it contains a secret" again and again, and `check_prompt` writes nothing to the black box, so no harvested line shows it. Run on the kit's code on 2026-12-03, these were blocked as a password: `password = os.getenv("DB_PASSWORD")`, `password: process.env.DB_PASSWORD`, `la clave: id_usuario es la llave`, `contraseña: min-8-caracteres`, `password: ********`; and as an API key: `use sk-learn-<ten digits>-<ten letters> model`. After: all six pass
  - the password rule skips a value that is code or a placeholder: a call or a lookup (`os.getenv(`, `getenv(`, `process.env.`, `ENV[`, `os.environ`), `${…}`, `$VAR`, `<…>`, a run of `*` or `x`, a word that is an identifier with no digit. A value with digits or symbols that is none of those is still blocked (`password: hunter2!`, `contraseña es S3cr3t#2026`, `sudo password is p4ss-w0rd`)
  - `sk-` is blocked only in a real key shape (the documented prefixes such as `sk-proj-`, `sk-ant-`, `sk-svcacct-`, `sk-admin-`, `sk_live_`, `rk_test_`, and `sk-` followed by 32 or more letters and digits with no dash); `sk-learn-…` and `sk-task-assignment-…` pass
  - a block names the kind, where it is (line and column in the message) and the first 4 characters of the match, never more of it. Every block writes one black box line with the kind only (no characters of the value, no position)
  - the AWS, GitHub, Google, Slack, Stripe and private key patterns block exactly as today, and a 40-character SHA and a UUID pass. One table in the test holds at least 20 texts that must be blocked and 20 that must pass
- **Tests:** code_that_reads_a_password_passes, a_placeholder_password_passes, a_real_password_is_still_blocked, sk_learn_is_not_a_key, a_real_key_shape_is_blocked, the_block_names_kind_place_and_four_characters, every_prompt_block_reaches_the_black_box
- **Verify:** `python3 kit/.uak/tests/test_prompt_secret_table.py`
- **Next step:** the password `grep -Eio` and the two `sk-` greps of `check_prompt` in kit/.uak/bin/guard; how `block` writes the black box line

## UAK-252 · The three secret readers agree, and an example env file is not a secret

- **Type:** bug
- **Priority:** P0
- **Estimate:** 3 h
- **Depends on:** UAK-251
- **Paths:** kit/.uak/bin/lib/core.sh#secret_like, kit/.uak/bin/secret-scan, kit/.uak/tests/test_secret_lists_agree.py, kit/.uak/tests/timings/test_secret_lists_agree.txt
- **Reads:** kit/.uak/bin/guard, kit/.uak/bin/lib/tx.sh
- **Test-First:** yes
- **Acceptance:**
  - three lists decide what a secret is: `check_prompt` of the guard, `secret_like` in core.sh (used by tx.sh before a command writes to the claims branch) and `RULES` of secret-scan (files). They disagree: `use sk-learn-<ten digits>-<ten letters> model` is a key for `secret_like` (so a message holding it is refused on the claims branch) and not for secret-scan (read in the code, 2026-12-03). After: one table of the shared kinds (sk- keys, GitHub tokens, AWS keys, Google keys, Slack tokens, private keys) runs through the three readers, and the test fails when one blocks what another passes. The kinds only one reader has (JWT, database URLs, npm, Hugging Face, cloud secrets) stay its own and are listed in the test as such
  - the `.env` rule of secret-scan treats a name that ends in `.example`, `.sample`, `.template` or `.dist` after other parts (`.env.test.example`, `.env.local.sample`, `.env.production.template`) as an example, like `.env.example` today; `.env`, `.env.local`, `.env.test` and `.env.example.bak` are still refused. This case was a guess in the findings: the hand-in says whether it failed before the change
  - real keys are still refused by all three readers, and every existing case of the secret scan passes unchanged
- **Tests:** the_three_readers_agree_on_shared_kinds, a_compound_example_env_is_not_a_secret, a_real_env_file_is_still_refused, a_learn_word_reaches_claims
- **Verify:** `python3 kit/.uak/tests/test_secret_lists_agree.py`
- **Next step:** `secret_like` in kit/.uak/bin/lib/core.sh; `RULES` and the `case "$name"` of `.env` in kit/.uak/bin/secret-scan

## UAK-253 · `uak next` and `status` do not stop on macOS, and a long lesson says its length

- **Type:** bug
- **Priority:** P0
- **Estimate:** 2 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/lib/memory.sh#mem_for_task,#learn_mutate, kit/.uak/tests/test_memory_unset.py, kit/.uak/tests/timings/test_memory_unset.txt
- **Reads:** kit/.uak/tests/test_lessons_loop.py, kit/.uak/bin/lib/status.sh, kit/.uak/bin/uak-coordination
- **Test-First:** yes
- **Acceptance:**
  - `mem_for_task` declares `local paths out shown= sim line` and reads `$out` when the task has no Paths, where `out` was never set: "out: unbound variable" on macOS bash 3.2 for `uak next` and `uak status` (read in the code, 2026-12-03). After: every local of `mem_for_task` has a value before it is read; the test runs it with bash under `set -u` for a task with no Paths, with a cached result and with lessons, and none fails; it runs in the macOS job of CI too (bash 3.2)
  - "A lesson is one fact of 300 characters or fewer" was refused 12 times in the harvest of 2026-12-03 without saying how long the text was. After: the refusal prints the length sent (after the kit joins its lines) and how many characters to cut; the limits of 300 and 12 are unchanged
  - the lessons `uak next` shows for a task with Paths are the same as before (test_lessons_loop.py passes unchanged)
- **Tests:** next_survives_a_task_without_paths_under_set_u, a_long_lesson_says_its_length
- **Verify:** `python3 kit/.uak/tests/test_memory_unset.py`
- **Next step:** the first lines of `mem_for_task` and the `[ "${#text}" -le 300 ]` line of `learn_mutate` in kit/.uak/bin/lib/memory.sh

## UAK-254 · Research and reading do not ask at every step

- **Type:** bug
- **Priority:** P1
- **Estimate:** 4 h
- **Depends on:** UAK-246
- **Paths:** kit/.uak/settings/settings.sprint.json, kit/.uak/settings/settings.marathon.json, kit/.uak/tests/test_settings_research.py, kit/.uak/tests/timings/test_settings_research.txt
- **Reads:** kit/.uak/bin/guard, kit/.uak/bin/lib/core.sh, kit/.uak/bin/lib/status.sh, kit/.uak/tests/test_flaky_guard.py
- **Test-First:** yes
- **Acceptance:**
  - the maintainer did research with many web searches and every one asked; he rewrote the settings by hand (study of 2026-12-03). The allow lists have only narrow Bash prefixes and no `WebSearch`, and marathon has `WebFetch` and `Bash(curl:*)` under `ask` (read 2026-12-03). After: both modes allow `WebSearch`, `WebFetch` and the read-only shell an agent uses to read code (`cat`, `head`, `tail`, `wc`, `grep`, `jq`, `git ls-files`, `git blame`, `git grep` and the like), each entry chosen so that no form of the command that writes matches it
  - the exact rule syntax (a prefix with `:*`, a wildcard inside a rule, and whether a command with an assignment in front, such as `UAK_AGENT=NAME bash .uak/bin/uak next`, matches `Bash(bash .uak/bin/uak:*)`) is taken from Claude Code's official permissions documentation, and the hand-in cites the page. If an assignment in front does not match (the kit's own errors tell agents to write it: `identity` in core.sh), the lists gain only rules that end in the kit's own scripts, never a rule that matches any command after an assignment
  - the hand-in says, for `git -C`, `git worktree add`, `git stash` and `python3`, whether each asks today and why it stays or goes (`git -C` would match any git command, a push included)
  - installs (`npm install`, `pip install`, marathon's `uv add`), `docker`, `curl`, `wget` and `gh api` still ask where they ask today; no entry is added for them, the entries sprint has today stay, and no entry of `deny` changes
  - a table test reads the two installed files and, with the matching rule of the cited page written in the test, checks that about 60 research and reading commands match an allow entry, and that about 25 dangerous ones (`find . -delete`, `find . -exec rm {} ;`, `sort -o f g`, `sed -i`, `tee f`, `git -C x push origin main`, `UAK_AGENT=x rm -rf .`, `UAK_AGENT=x git push origin main`, `git push origin main`, `cat .env`, `curl -d @.env URL`) match no allow entry or are blocked by `guard check`; the test says which of the two for each
  - doctor's hint about missing entries is UAK-255's
- **Tests:** research_commands_are_allowed_in_both_modes, writing_forms_match_no_allow_entry, an_env_prefix_cannot_widen_the_list, installs_and_docker_still_ask
- **Verify:** `python3 kit/.uak/tests/test_settings_research.py`
- **Next step:** the `permissions` of both templates; the permissions page of Claude Code's documentation

## UAK-255 · doctor names what a project lacks

- **Type:** improvement
- **Priority:** P1
- **Estimate:** 4 h
- **Depends on:** UAK-247
- **Paths:** kit/.uak/bin/doctor, kit/.uak/tests/test_doctor_stability.py, kit/.uak/tests/timings/test_doctor_stability.txt
- **Reads:** kit/.uak/settings/settings.sprint.json, kit/.uak/settings/settings.marathon.json, kit/.uak/bin/lib/gallery_pick.py, kit/.uak/bin/design, install.sh, kit/.uak/tests/test_doctor_skills_compare.py
- **Test-First:** yes
- **Acceptance:**
  - `.claude/settings.json` without the attribution key the kit's template of its mode has (UAK-246): a WARN naming the key and the command that adds it. Settings without allow entries the template has (UAK-254): one WARN with their count, the first three and the command (`install.sh --update`, then merge the `.uak-new`); a WARN, never a FAIL, since a team may have removed them on purpose
  - the kit's `commit-msg` hook (UAK-247) missing from the hooks folder fails as a missing pre-commit fails, and `--fix` restores it the same way
  - "design pick fails on python 3.9 … design shoot needs playwright not preinstalled" (v6.7.0, 2026-11-21). After: in a project whose mode installs the design chain, doctor says which Python runs the design steps and WARNs when it is older than 3.8 (UAK-266 makes 3.8 work), and when Playwright cannot be imported, with the install command; a project without the design chain hears nothing
  - a task whose Verify starts a command this machine lacks (`xcodebuild`, `xcodegen`, `swift`, `go`, `cargo`, `mvn`, `uv`, `npm` …: the first word of each part between `&&`, `||` and `;`, after `cd DIR` and assignments) gets one WARN line per command naming the tasks (seen: a Verify that needs `xcodebuild` offered to a machine without it, the iPhone project on v6.9.0)
  - an external skill named in `.uak/skills-removed` (one name per line, written by UAK-269) is not reported missing
  - for a project that has all of these, every line doctor printed before is the same (test_doctor_skills_compare.py passes unchanged)
- **Tests:** doctor_warns_without_the_attribution_key, doctor_counts_missing_allow_entries, doctor_fails_without_commit_msg, doctor_names_a_missing_verify_tool, doctor_checks_playwright_for_design, a_removed_external_skill_is_not_missing
- **Verify:** `python3 kit/.uak/tests/test_doctor_stability.py && python3 kit/.uak/tests/test_doctor_skills_compare.py`
- **Next step:** the hooks loop (`for hk in pre-commit pre-push`), `restore_hook`, the Python lines and the external skills loop of kit/.uak/bin/doctor

## UAK-256 · Swift tests count as tests, and a failed build is not a red

- **Type:** bug
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/lib/tests.sh#TF_PROTECT,#TF_DEF,#TF_WRONG_RED,#TF_RIGHT_RED, kit/.uak/tests/test_swift_tests.py, kit/.uak/tests/timings/test_swift_tests.txt
- **Reads:** kit/.uak/bin/red, kit/.uak/bin/lib/done.sh, kit/.uak/bin/loop
- **Test-First:** yes
- **Acceptance:**
  - in the maintainer's iPhone project on v6.9.0 (study of 2026-12-03): tests.sh knows no Swift test (`Tests/`, `*Tests.swift`, XCTest `func test…`, Swift Testing `@Test`), so `uak done` said the branch did not add the named tests and "tests only grow" protected nothing; the project patched its own copy of tests.sh, which the next update erases. After: a file under a `Tests/` folder or named `*Tests.swift` is a test file; `func test…` and `@Test` are test definitions; a `Tests:` name matches a Swift test function as it matches a Python one
  - `uak red` recorded RED_OK when the Swift build failed. After: a build failure (`error: cannot find … in scope`, `** BUILD FAILED **`, `** TEST BUILD FAILED **`, `error: no such module`) is a wrong red, and an XCTest or Swift Testing assertion failure (`XCTAssertEqual failed`, `Expectation failed`, `Test Case '…' failed`) is a right red. The lines come from a real `swift test` or `xcodebuild test` log where the hand-in can run one, else from Apple's documented output; the hand-in says which
  - the Python, JavaScript, Go, Java and Rust cases of the existing tests pass unchanged; `tests/` keeps its meaning, and `Contests.swift` is not a test file
- **Tests:** swift_test_files_are_tests, xctest_and_swift_testing_names_count, a_swift_build_failure_is_a_wrong_red, an_xctest_assertion_is_a_right_red, contests_swift_is_not_a_test
- **Verify:** `python3 kit/.uak/tests/test_swift_tests.py`
- **Next step:** the four constants at the top of kit/.uak/bin/lib/tests.sh; `tf_red_kind` reads them

## UAK-257 · The widths of the screenshots come from PROJECT.md

- **Type:** bug
- **Priority:** P1
- **Estimate:** 2 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/lib/done.sh#ui_gate,#ui_brief, kit/.uak/docs/CLI.md#row:done, kit/.uak/tests/test_ui_widths.py, kit/.uak/tests/timings/test_ui_widths.txt
- **Reads:** kit/.uak/bin/lib/config.sh, kit/.claude/agents/design-critic.md
- **Test-First:** yes
- **Acceptance:**
  - `done` demanded `1280.png` and `390.png` from an iPhone app with no 1280 view (the iPhone project, v6.9.0); the project wrote `UI-Paths: -` to get past it, so its screens shipped with no screenshot and no critic. After: `UI-Widths` in PROJECT.md (widths in px, comma-separated, default `1280, 390`) decides which screenshots `done` asks for and what `ui_brief` says at claim; `UI-Widths: 390` asks only for `390.png` (or one `<screen>-390.png`), and the critic's verdict is still required
  - a value that is not a list of whole numbers from 200 to 4000 is refused by `done` with the value and the default, never read as empty
  - without the key, `done` asks exactly what it asks today, in the same words
  - the `done` row of CLI.md names the key, and the refusal says which widths it wants and where they are set
- **Tests:** ui_widths_390_asks_only_for_390, a_bad_ui_widths_is_refused, no_key_asks_for_1280_and_390
- **Verify:** `python3 kit/.uak/tests/test_ui_widths.py`
- **Next step:** the `for f in 1280 390` loop of `ui_gate` and the last line of `ui_brief` in kit/.uak/bin/lib/done.sh; `coord_source_field` reads a key from the base

## UAK-258 · `uak next` says what this machine lacks: a tool of the Verify, or a newer kit

- **Type:** improvement
- **Priority:** P1
- **Estimate:** 4 h
- **Depends on:** UAK-243
- **Paths:** kit/.uak/bin/uak-coordination#coord_next, kit/.uak/bin/lib/status.sh#new:machine_notes, kit/.uak/tests/test_next_machine_notes.py, kit/.uak/tests/timings/test_next_machine_notes.txt
- **Reads:** kit/.uak/bin/start, kit/.uak/bin/hook, kit/.uak/tests/test_start_version_gate.py
- **Test-First:** yes
- **Acceptance:**
  - a task whose Verify needs `xcodebuild` and `xcodegen` was offered to a machine without them (the iPhone project, v6.9.0). After: among tasks of the same priority, `uak next` offers one whose Verify commands are all on this machine before one that needs a missing command; when it offers one that needs a missing command it says so in one line naming the command. It never hides a task. The command is the first word of each part between `&&`, `||` and `;`, after `cd DIR` and assignments
  - both of the maintainer's projects run v6.9.0, four releases behind; of 12 active harvested repositories only the kit itself runs v6.13 and one runs v5.2.0 (harvest of 2026-12-03). `uak start` names a newer release (test_start_version_gate.py), but nobody runs start once the work begins. After: `uak next`, and so the session start that shows its output, prints one line when a newer kit release exists: the version here, the newest, and the one command that updates, the same command `uak start` prints. It blocks nothing
  - the newest version is looked up at most once a day per clone (the answer and its time cached in the git directory), with the same low-speed limit as start; offline, or with `UAK_KIT_PIN` set, nothing is printed and nothing waits; with a fresh cache `uak next` makes no network call (the test counts them with a fake git)
  - `uak next --json` carries both as fields a program reads (`missing_tools`, `kit_update`)
  - for a machine with every tool and the newest kit, `uak next` prints what it prints today
- **Tests:** next_prefers_a_task_whose_tools_are_here, next_names_a_missing_verify_tool, next_says_a_newer_kit_once_a_day, an_offline_next_says_nothing_about_the_kit, next_json_carries_machine_notes
- **Verify:** `python3 kit/.uak/tests/test_next_machine_notes.py && python3 kit/.uak/tests/test_start_version_gate.py`
- **Next step:** the offer loop of `coord_next` in kit/.uak/bin/uak-coordination (after UAK-243); `vnum` and the tag lookup of kit/.uak/bin/start; `start_next_inbox` in kit/.uak/bin/hook shows `uak next --full`

## UAK-259 · An update names the kit files a project changed before it replaces them

- **Type:** bug
- **Priority:** P1
- **Estimate:** 4 h
- **Depends on:** UAK-246
- **Paths:** install.sh, kit/.uak/tests/test_update_local_patches.py, kit/.uak/tests/timings/test_update_local_patches.txt
- **Reads:** scripts/kit_hashes.py, kit/.uak/bin/start, kit/.uak/tests/test_install_light.py
- **Test-First:** yes
- **Acceptance:**
  - the iPhone project patched its copy of `.uak/bin/lib/tests.sh` ("kit: reconocer pruebas de Swift", v6.9.0); the next `install.sh --update` removes `.uak/bin`, `docs`, `modes`, `templates`, `settings` and `stacks` and copies them again (read in install.sh, 2026-12-03), and the patch is gone without a word. After: before it removes them, the update compares each of their files with the version the project's `.uak/VERSION` shipped and names each file that differs
  - the shipped version is read from a manifest the install writes (`.uak/MANIFEST`: the Git blob hash of each file it placed under those folders) and, for a project installed before the manifest, from the kit clone's tag of that version when the clone has it; when neither exists the update says in one line that it cannot tell
  - before a changed file is replaced, its diff against the shipped version goes to `.uak/local-patches/<old version>-<date>.patch` (the whole file when no shipped version is known), and the update prints the files and the command that applies the patch again (`git apply --3way …`). It never stops the update
  - `smoke-project` and `.smoke-project.provenance` are kept as today, and an update of an unchanged install prints nothing new (test_install_light.py passes unchanged)
- **Tests:** an_update_names_a_patched_kit_file, the_patch_is_saved_before_the_replace, an_unpatched_update_is_quiet, an_install_without_manifest_says_it_cannot_tell
- **Verify:** `python3 kit/.uak/tests/test_update_local_patches.py && python3 kit/.uak/tests/test_install_light.py`
- **Next step:** the loop `for part in bin docs modes templates settings stacks` of install.sh, after `kit_snapshot > "$keep/kit-before"`

## UAK-260 · `integrate` and PROTOCOL.md say the same about work merged outside the gate

- **Type:** bug
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** UAK-243
- **Paths:** kit/.uak/bin/lib/done.sh#integrate_normal,#integrate_mutate, kit/.uak/docs/PROTOCOL.md, kit/.uak/tests/test_integrate_outside_truth.py, kit/.uak/tests/timings/test_integrate_outside_truth.txt
- **Reads:** kit/.uak/bin/lib/review-merge.sh, kit/.uak/tests/test_integrate_outside.py, kit/.uak/tests/test_integrate_unreviewed.py
- **Test-First:** yes
- **Acceptance:**
  - 11 lines "Missing verifiable approval on claims" at `integrate` in 3 harvested repositories, and an agent's note (v6.9.0, 2026-12-02): "PROTOCOL.md says any identity records a REVIEW task merged outside the gate with Approval none, but integrate refused it". The engine refuses an agent there and accepts a human (`integrate_mutate`: "Unreviewed work under review is a human's to record"). After: the bullet "Work that reached the base outside the gate" of PROTOCOL.md says what the engine does: a task in REVIEW with no approval is recorded by a human (in marathon with `--reason`); a task never claimed, and a claimed task by its owner, as today. The engine's rule does not change: an agent still cannot record unreviewed work of a task in REVIEW
  - each refusal of that case prints the human's command whole: the task, `--integrated <SHA>` when the merge commit on the base is found, and `--reason "…"` in marathon (`UAK_HUMAN=NAME UAK_AGENT= bash .uak/bin/uak integrate ID --integrated SHA --reason "…"`); the approve command it prints today keeps the merged SHA
  - what `integrate` records and refuses is unchanged in every case of test_integrate_outside.py and test_integrate_unreviewed.py, and the first words of each refusal stay
- **Tests:** the_refusal_prints_the_humans_whole_command, protocol_matches_the_engine_for_review_without_approval
- **Verify:** `python3 kit/.uak/tests/test_integrate_outside_truth.py && python3 kit/.uak/tests/test_integrate_outside.py`
- **Next step:** `INT_WHY` in `integrate_normal` and the two `conflict` lines of `integrate_mutate` that name a human, in kit/.uak/bin/lib/done.sh; the bullet of kit/.uak/docs/PROTOCOL.md under the `who` block

## UAK-261 · Two reasons of the gate say the way out: a rewritten base, and no product smoke

- **Type:** bug
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/lib/review-merge.sh#rm_cand_merge,#rm_prepare_candidate, kit/.uak/tests/test_gate_reasons_way_out.py, kit/.uak/tests/timings/test_gate_reasons_way_out.txt
- **Reads:** kit/.uak/bin/lib/smoke-init.sh, kit/.uak/bin/start
- **Test-First:** yes
- **Acceptance:**
  - an agent's note (v6.9.0, 2026-12-01): "merge of an approved task falls to MERGE_HUMAN with 'Task-Base not available' after rewriting the base branch's history". The reason names nothing else. After: when the recorded Task-Base is not in the fetched history, the reason says so with its short SHA, that the base's history no longer holds it (rewritten or force-pushed), and the way out: the owner merges the new base into the branch and hands it in again for a new review. The gate does not compute another Task-Base itself (Left for later)
  - "merge gate sends every PR to the human because .uak/bin/smoke-project does not exist and setup never asked for it" (v6.7.0, 2026-11-21). After: when the smoke fails because the base has no `.uak/bin/smoke-project`, the reason says so and prints the `init-smoke` line `uak start` prints for this project (`smoke-init.sh suggest`), and that a human commits it to the base; a smoke that fails for any other cause keeps today's reason
  - in both cases the gate decides exactly as before (the merge still goes to the human), and the first words of each reason stay
- **Tests:** a_lost_task_base_names_the_way_out, a_missing_smoke_project_names_init_smoke
- **Verify:** `python3 kit/.uak/tests/test_gate_reasons_way_out.py`
- **Next step:** the `Task-Base not available` line of `rm_cand_merge` and the `rm_run_smoke` line of `rm_prepare_candidate` in kit/.uak/bin/lib/review-merge.sh

## UAK-262 · `tokens --publish` tells "no claims branch" from "could not reach", and stops repeating

- **Type:** bug
- **Priority:** P1
- **Estimate:** 2 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/tokens, kit/.uak/tests/test_tokens_publish_reach.py, kit/.uak/tests/timings/test_tokens_publish_reach.txt
- **Reads:** kit/.uak/bin/hook, kit/.uak/tests/test_tokens_coverage.py
- **Test-First:** yes
- **Acceptance:**
  - 8 lines "no claims branch to publish to" in 5 harvested repositories (2026-12-03), written again at every Stop hook; `publish_rows` says it for any failure of `ls-remote`, with no credentials or no network too (read 2026-12-03). After: an absent branch (`ls-remote --exit-code` exit 2) is "no claims branch"; any other failure says the remote could not be reached and prints git's first error line
  - after a failure to reach the remote, the quiet publish of the Stop hook (`tokens --publish --quiet`) does not try again on this clone for 24 hours (a stamp in the git directory) and writes no black box line in that time; a `tokens --publish` without `--quiet` tries at once
  - with the remote reachable, what is published and printed is as today (test_tokens_coverage.py passes unchanged)
- **Tests:** an_unreachable_remote_is_not_a_missing_branch, a_failed_publish_backs_off_for_a_day, a_person_publish_tries_at_once
- **Verify:** `python3 kit/.uak/tests/test_tokens_publish_reach.py`
- **Next step:** the `ls-remote` line of `publish_rows` and the `if [ "$publish" = yes ]` block of kit/.uak/bin/tokens

## UAK-263 · A wrong command or flag points at what exists

- **Type:** improvement
- **Priority:** P2
- **Estimate:** 2 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/lib/hints.sh#unknown_hint,#unexpected_arg, kit/.uak/bin/lib/claim.sh#claim_args_check, kit/.uak/tests/test_unknown_command_hints.py, kit/.uak/tests/timings/test_unknown_command_hints.txt
- **Reads:** kit/.uak/bin/lib/commands.tsv, kit/.uak/bin/uak, kit/.uak/tests/test_cli_spelling_hints.py
- **Test-First:** yes
- **Acceptance:**
  - in the harvest of 2026-12-03, `uak wt` was answered "Unknown command: wt … Did you mean: up" 10 times and `uak cli` "Did you mean: claim" twice. After: a name that is a script of `.uak/bin` and not a uak command is answered with that script (`bash .uak/bin/wt new ID`, `bash .uak/bin/smoke`), never with an unrelated command; `uak cli` says `uak help` lists the commands
  - `uak claim ID` without `--branch` and `--worktree` says, after today's words, that a task is started with `bash .uak/bin/wt new ID`, which claims it
  - "Unexpected argument: --agents (quote multi-word values …)": for a word that starts with `-` the hint says it is not a flag of that command and prints the command's usage line; the quoting hint stays for a bare word
  - the first words, exit codes and UAK_CODE of these errors are unchanged, and the cases of test_cli_spelling_hints.py pass unchanged
- **Tests:** a_kit_script_name_points_at_the_script, claim_without_flags_points_at_wt_new, an_unknown_flag_prints_the_usage
- **Verify:** `python3 kit/.uak/tests/test_unknown_command_hints.py && python3 kit/.uak/tests/test_cli_spelling_hints.py`
- **Next step:** `unknown_hint` and `unexpected_arg` in kit/.uak/bin/lib/hints.sh; `claim_args_check` in kit/.uak/bin/lib/claim.sh

## UAK-264 · Three refusals name what they refused and the way on

- **Type:** improvement
- **Priority:** P2
- **Estimate:** 3 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/lib/core.sh#identity, kit/.uak/bin/lib/tx.sh#require_owner, kit/.uak/bin/lib/backlog.sh#backlog_read_note, kit/.uak/tests/test_refusals_name_value.py, kit/.uak/tests/timings/test_refusals_name_value.txt
- **Reads:** kit/.uak/bin/lib/claim.sh, kit/.uak/bin/lib/plan.sh, kit/.uak/bin/lib/done.sh, kit/.uak/templates/PROJECT.marathon.md
- **Test-First:** yes
- **Acceptance:**
  - "Identity: use letters, digits, dot, dash or underscore." (harvest, v6.13.0, 2026-12-03, on `claim` and `status`) says neither the value refused nor where it came from. After: it prints the value (quoted, a control character shown as `?`, cut at 40 characters) and its source (`UAK_AGENT`, `uak.agent` of the git config, or `UAK_HUMAN`)
  - `uak done`, `heartbeat` or `log` after the claim's lease ran out says "has no active claim" with no word that it expired. After: when the task's record shows that this identity held it and the lease ended, the refusal says the lease ended, when, and the command that takes the task again
  - in marathon with `Plan-Channel: main` and an empty backlog, a solo agent cannot claim a first task until a human pushes a plan to main, and the refusal ("ID is not in TASKS.md … ask whoever ran uak plan …") does not say so. After: when the channel is main and the backlog read holds no task, the note says that a plan reaches agents only through main, that a human publishes it, and the command (as plan.sh runs it)
  - the first words, exit codes and UAK_CODE of the three errors are unchanged
- **Tests:** an_invalid_identity_shows_the_value_and_source, an_expired_claim_says_it_expired, an_empty_main_channel_says_a_human_publishes
- **Verify:** `python3 kit/.uak/tests/test_refusals_name_value.py`
- **Next step:** `identity` in kit/.uak/bin/lib/core.sh; `require_owner` in kit/.uak/bin/lib/tx.sh; `backlog_read_note` in kit/.uak/bin/lib/backlog.sh

## UAK-265 · The refused first push of the install says who pushes it

- **Type:** improvement
- **Priority:** P2
- **Estimate:** 2 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/guard#push_base_msg, kit/.uak/tests/test_guard_setup_push.py, kit/.uak/tests/timings/test_guard_setup_push.txt
- **Reads:** kit/.githooks/pre-push, kit/.githooks/pre-commit, kit/.uak/bin/lib/setup.py, kit/.uak/bin/lib/review-merge.sh
- **Test-First:** yes
- **Acceptance:**
  - the first push of the install to main is refused by the kit's own guard with "a push to main skips the merge gate. Push your feat/ branch; bash .uak/bin/uak merge ID lands it on main." (4 lines in the harvest of 2026-12-03); in one project 69 minutes passed before the setup commit landed (the cause of the delay is a guess). That advice names a task and a merge that do not exist yet. After: when the project's backlog has no task heading yet (the case pre-commit already treats as setup), the refusal says the kit's setup is pushed by a person from their own terminal (`UAK_DIRECT_MAIN=1 git push origin main`) or by the setup page's "Publish the kit to main"; with tasks, today's words
  - an agent's push to main is refused in every case, with tasks or without: a table test of `git push origin main`, `git push -u origin main`, `git push origin HEAD:main` and the pre-push path `guard push-ref refs/heads/main`; no command that passed before is refused
- **Tests:** a_setup_push_names_the_human_way, an_agent_push_to_main_is_refused_with_or_without_tasks
- **Verify:** `python3 kit/.uak/tests/test_guard_setup_push.py`
- **Next step:** `push_base_msg` in kit/.uak/bin/guard (called by `check_bash` and by `push-ref`)

## UAK-266 · The design steps run on Python 3.8 and 3.9

- **Type:** bug
- **Priority:** P2
- **Estimate:** 2 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/lib/gallery_pick.py#serve_foreground, kit/.uak/bin/lib/design_prior.py#main, kit/.uak/bin/lib/setup.py#write_launcher, kit/.uak/tests/test_python38_compat.py, kit/.uak/tests/timings/test_python38_compat.txt
- **Reads:** kit/.uak/bin/design, kit/.uak/bin/uak-mcp
- **Test-First:** yes
- **Acceptance:**
  - "design pick fails on python 3.9: write_text newline kwarg" (v6.7.0, 2026-11-21). `Path.write_text(newline=)` exists from Python 3.10, and three places use it (`serve_foreground` in gallery_pick.py, `main` in design_prior.py, `write_launcher` in setup.py; read 2026-12-03), while the kit says Python 3.8+. After: the three write LF through `open(…, "w", encoding="utf-8", newline="\n")`, and the bytes written are the same as today
  - a test reads every Python file of `kit/.uak/bin` and its `lib` (uak-mcp too) and fails, naming file and line, on a call 3.8 lacks from a short list: `write_text` or `read_text` with `newline=`, `str.removeprefix` and `removesuffix`, a `match` statement, `zip(strict=)`, a `X | Y` type outside an annotation
  - the Playwright check is UAK-255's
- **Tests:** no_kit_python_calls_a_310_only_api, design_writes_lf_as_before
- **Verify:** `python3 kit/.uak/tests/test_python38_compat.py`
- **Next step:** the `write_text` lines of the three functions

## UAK-267 · `smoke` leaves out a kit test whose helper is not installed

- **Type:** bug
- **Priority:** P2
- **Estimate:** 2 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/smoke, kit/.uak/tests/test_smoke_leftover_kit_test.py, kit/.uak/tests/timings/test_smoke_leftover_kit_test.txt
- **Reads:** install.sh, kit/.uak/bin/lib/tests.sh, kit/.uak/tests/test_smoke_affected.py
- **Test-First:** yes
- **Acceptance:**
  - "smoke --affected fails in an installed project: the one kit test under .uak/tests imports the helper test_hack, which is not installed (ModuleNotFoundError)" (v6.9.0, 2026-12-02). A light install keeps a kit test the project edited (`prune_known` in install.sh) but not `test_hack.py`, and smoke runs every `.uak/tests/test_*.py` once the folder exists, so the merge gate's smoke fails on it too. After: a test file that imports `test_hack` while `.uak/tests/test_hack.py` is absent is left out of the run with one line naming it and why (a kit test kept by the light install; the kit's suite runs in the kit's repository); `--affected` makes the same choice
  - a project's own test file that fails to import for any other reason still fails the smoke
  - in the kit's repository and after `install.sh --with-tests` (test_hack.py present) the same files run as today (test_smoke_affected.py passes unchanged)
- **Tests:** a_kept_kit_test_without_its_helper_is_left_out, a_projects_broken_import_still_fails
- **Verify:** `python3 kit/.uak/tests/test_smoke_leftover_kit_test.py && python3 kit/.uak/tests/test_smoke_affected.py`
- **Next step:** the `tests=$(LC_ALL=C ls -1 .uak/tests …)` line of kit/.uak/bin/smoke

## UAK-268 · `uak lint` stays linear on a large backlog

- **Type:** bug
- **Priority:** P2
- **Estimate:** 4 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/lib/lint.sh#lint_verify_scaffold,#lint_verify_syntax,#lint_reads,#lint_tests_named, kit/.uak/tests/test_lint_large_backlog.py, kit/.uak/tests/timings/test_lint_large_backlog.txt
- **Reads:** kit/.uak/bin/lib/backlog.sh, kit/.uak/tests/test_lint_paths_hint.py
- **Test-First:** yes
- **Acceptance:**
  - "uak lint did not finish in 25 min on Git Bash with a 134-task backlog: the nested task-by-task loop forks per pair" (v6.9.0, 2026-12-01). `lint_verify_scaffold` runs, for each task whose Verify needs a project file, `task_field` (one awk over the whole backlog) for every other task, and the other checks run `task_field` once per task (read 2026-12-03). After: each of these checks reads the backlog in one pass; the processes lint starts grow at most linearly with the tasks: the test counts them with a wrapper on PATH for 20 and 160 tasks and fails when the ratio is over 10, so it does not depend on the machine's speed
  - lint prints the same lines in the same order as today for the backlogs of the existing lint tests and for this repository's own backlog (the hand-in shows the diff, empty)
  - `owner_conflicts` (backlog.sh) is measured too; if it is a cost, the hand-in says so and it is an amend
- **Tests:** lint_processes_grow_linearly, lint_output_is_unchanged
- **Verify:** `python3 kit/.uak/tests/test_lint_large_backlog.py && python3 kit/.uak/tests/test_lint_paths_hint.py`
- **Next step:** the nested `for t in …` of `lint_verify_scaffold` in kit/.uak/bin/lib/lint.sh

## UAK-269 · `uak skill remove` takes a skill out and keeps it out

- **Type:** feature
- **Priority:** P2
- **Estimate:** 3 h
- **Depends on:** UAK-259
- **Paths:** kit/.uak/bin/skill, install.sh#ext_fetch, kit/.uak/tests/test_skill_remove.py, kit/.uak/tests/timings/test_skill_remove.txt
- **Reads:** kit/.uak/settings/external-skills.tsv, kit/.uak/bin/doctor, kit/.uak/tests/test_external_skills.py
- **Test-First:** yes
- **Acceptance:**
  - "removing an unwanted external skill: no uak command; doctor then warns it is missing and every install --update fetches it again" (v6.9.0, 2026-12-01). After: `bash .uak/bin/uak skill remove NAME` removes the skill's folders (`.claude/skills/NAME`, `.agents/skills/NAME`), adds NAME to `.uak/skills-removed` (one name per line, kept by every update) and says to commit both
  - `install.sh --update` skips a name of that file in `ext_fetch` with one line; `skill add NAME` takes the name out of the file and installs the skill again; doctor's side is UAK-255's
  - only a skill of the kit or of external-skills.tsv is removed by name; a team's own skill folder is refused with that reason, and a name with `/`, `..` or a leading dot is refused as `add` refuses it
- **Tests:** skill_remove_records_the_opt_out, an_update_does_not_fetch_a_removed_skill, skill_add_takes_it_back, a_teams_own_skill_is_not_removed
- **Verify:** `python3 kit/.uak/tests/test_skill_remove.py && python3 kit/.uak/tests/test_external_skills.py`
- **Next step:** the argument check of kit/.uak/bin/skill (`add` only today); `ext_fetch` in install.sh

## UAK-270 · `wt review ID` makes and removes the review checkout

- **Type:** feature
- **Priority:** P2
- **Estimate:** 4 h
- **Depends on:** UAK-248
- **Paths:** kit/.uak/bin/wt, kit/.uak/bin/guard#check_bash, kit/.claude/agents/uak-reviewer.md, kit/.codex/agents/uak-reviewer.toml, kit/.cursor/agents/uak-reviewer.md, kit/.gemini/agents/uak-reviewer.md, kit/.uak/tests/test_wt_review.py, kit/.uak/tests/timings/test_wt_review.txt
- **Reads:** scripts/gen_harness.py, kit/.uak/bin/lib/status.sh, kit/.uak/tests/test_wt_refused_identity.py
- **Test-First:** yes
- **Acceptance:**
  - in the harvest of 2026-12-03, `git worktree add` by hand in 10 notes of 7 repositories and `worktree remove --force` blocked 12 times in 5; the kit's reviewer agent itself says `git worktree add -q ../review-ID origin/<branch>`, and an agent's note asks for `wt review ID`. After: `bash .uak/bin/wt review ID` makes a detached checkout of the task's handed-in SHA (the one `uak status --task ID` names) next to the task worktrees, links the dependencies where `wt new` links them, and prints its path and the command that removes it; `wt review ID --rm` removes it as `wt rm --review PATH` does today
  - the guard's refusal of `worktree remove --force` names `bash .uak/bin/wt rm --review PATH` with the path of the refused command filled in; `worktree remove --force` is refused in every form it is refused today
  - the reviewer agent of the four harnesses says `wt review ID` (the Codex, Cursor and Gemini files regenerated by `python3 scripts/gen_harness.py`)
  - the refusals "--agent: letters, digits, dot, dash or underscore only." and "--human: …" of `wt` show the value refused, as UAK-264 does for the identity of `uak`
- **Tests:** wt_review_makes_a_checkout_of_the_handed_in_sha, wt_review_rm_removes_it, the_force_refusal_names_the_path, wt_shows_a_refused_agent_value
- **Verify:** `python3 kit/.uak/tests/test_wt_review.py`
- **Next step:** the `rm)` branch of kit/.uak/bin/wt (the `--review` case); the `*git*worktree*remove*` rule of `check_bash` in kit/.uak/bin/guard; step 4 of kit/.claude/agents/uak-reviewer.md

## UAK-271 · A venue's network is said to be the network

- **Type:** improvement
- **Priority:** P2
- **Estimate:** 2 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/lib/tx.sh#fresh_state, kit/.uak/bin/lib/net.sh#new:net_unreachable_hint, kit/.uak/tests/test_network_unreachable.py, kit/.uak/tests/timings/test_network_unreachable.txt
- **Reads:** kit/.uak/bin/lib/status.sh, kit/.uak/bin/uak
- **Test-First:** yes
- **Acceptance:**
  - "Remote unreachable (3 tries). ssh: connect to host github.com port 22: Connection refused" (or "timed out"): 13 lines in 4 harvested repositories (2026-12-03), on `digest`, `tick`, `inbox`, `checkpoint`, `followup` and `away`. After: the error says, after today's words, that the network cannot reach the remote and the kit is not broken, and which work goes on offline (editing and committing in the worktree, and what else the hand-in finds)
  - when git's error is ssh on port 22 refused or timed out, it gives the two ways over port 443, common on university networks: `git remote set-url origin https://github.com/OWNER/REPO.git` with the owner and repository read from the remote URL, or `ssh.github.com` on port 443 in `~/.ssh/config`; a remote that is not GitHub gets the sentence without the GitHub commands
  - UAK_CODE `remote-unreachable`, the first words and the three tries are unchanged
- **Tests:** an_ssh_port_22_failure_names_https, the_unreachable_error_says_it_is_the_network
- **Verify:** `python3 kit/.uak/tests/test_network_unreachable.py`
- **Next step:** the `Remote unreachable` line of `fresh_state` in kit/.uak/bin/lib/tx.sh

## UAK-272 · CI says in one line that known-files.txt is stale and how to fix it

- **Type:** improvement
- **Priority:** P2
- **Estimate:** 1 h
- **Depends on:** None
- **Paths:** scripts/kit_hashes.py#main, kit/.uak/tests/test_kit_hashes_stale.py, kit/.uak/tests/timings/test_kit_hashes_stale.txt
- **Reads:** .github/workflows/test.yml, CONTRIBUTING.md
- **Test-First:** yes
- **Acceptance:**
  - the first outside pull request (#170) added a line to `kit/.uak/settings/known-files.txt` by hand and did not run `scripts/kit_hashes.py`; the check prints its message on stderr deep in the job's log. After: `kit_hashes.py --check` prints, as its first line, and as a GitHub error annotation when `GITHUB_ACTIONS` is set (`::error file=kit/.uak/settings/known-files.txt::…`), one line: the file is stale, how many hashes are missing and how many extra, and the command that fixes it (`python3 scripts/kit_hashes.py`, then commit the file; never edited by hand)
  - with a current file, the output and the exit code are as today, and the step of .github/workflows/test.yml is unchanged
- **Tests:** a_stale_list_says_the_fix_in_one_line, a_stale_list_is_an_annotation_in_ci, a_current_list_is_quiet_as_before
- **Verify:** `python3 kit/.uak/tests/test_kit_hashes_stale.py`
- **Next step:** the `--check` branch of `main` in scripts/kit_hashes.py

## Left for later

- F5: `design-lint` reads web files only; a reader for SwiftUI is new work, too big for v7.0. The project's workaround (`UI-Paths: -`) keeps working, and UAK-257 lets it keep its screenshots at the widths it has.
- G2: `Subagents-Per-Session: 30` blocked an evaluation round, and only a human editing PROJECT.md lifts it. How a hard cap is lifted for a planned round is the human's decision about the gate.
- H: the dashboard card that shows the kit's version gap. It is page work that goes through the design chain; the session start and `uak next` (UAK-258) reach people first.
- I: letting an agent record a task in REVIEW merged on the forge with no approval, as PROTOCOL.md says today. It is the human's decision; UAK-260 makes the document say what the engine does.
- I: the gate computing a new Task-Base from the merge base after the base's history was rewritten. It changes what the gate proves, so the human decides; UAK-261 says what happened and the way out.
- J2: the setup page asking for the product check and running `init-smoke`. It is page work; `uak start` already lists it and UAK-261 puts the command in the gate's reason.
- M: CONTRIBUTING.md and the pull request template (what an outside contributor can run). The maintainer is rewriting them now; UAK-272 is the CI side.
- A: Codex, Cursor and Gemini settings that drop their own co-author or "Generated with" line. UAK-246 finds whether a project file exists for each; changing those files is a later task, and UAK-247 to UAK-249 refuse the lines whatever the harness.
- A: a squash option for `uak merge` (docs/blackbox/chilangaton-2026-10.md row 9) is a decision about how the gate merges; UAK-247 stops the line before a push, so no history needs rewriting.
