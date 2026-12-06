# v7.0 final: the guard reads what the shell reads, and the kit is as safe and as measured under Codex

Nine tasks, the last plan of v7.0, small on purpose. Two parts.

Part A (UAK-325 to UAK-328) closes four security holes the reviews of 2026-12-04 to 06 recorded and that are still real on
main at 440a664 (each was played again on 2026-12-06, through `guard bash claude` with a JSON payload on stdin in a
throwaway Git folder, as the guard's tests do; what was seen is in each task). The three guard tasks share one reading of
the command words (UAK-325 writes it; UAK-326 and UAK-327 use it), so they form one chain on `check_bash`. The fourth is
the merge engine's messages; it waits for UAK-306, which holds review-merge.sh whole and is approved.

Part B (UAK-329 to UAK-333) proves that a project run with OpenAI's Codex CLI gets the same protections and the same
measurement as one run with Claude Code, and fixes what the proof finds. Codex is never on the machine where the kit
is developed, nor in CI: it runs on a separate computer of the owner, signed in with the owner's own accounts. So each
Part B task has two proofs: an offline twin (the same step against a stand-in `codex`, run by the author, the reviewer
and CI) and one live run on the Codex computer, one command, whose short result the owner pastes on the task's pull
request. A Part B task is "verified with Codex" only when that result exists for the commit under review.

### What Claude Code gets from the kit, and what Codex gets today

Read on 2026-12-06 in the kit (main 440a664) and in Codex's documentation (learn.chatgpt.com/docs, where
developers.openai.com/codex now redirects; Codex 0.174.0 of 2026-12-04). "Unconfirmed" means the documentation does not
say it and only the Codex computer can.

| Protection or feature | Claude Code | Codex today | Where Codex has no hook, what still refuses | Closed in |
|---|---|---|---|---|
| Guard before a shell command (force push, reset, branch -D, worktree remove, clean, --no-verify, sudo, .env, publish) | PreToolUse hook, `guard bash claude` | Same guard through `.codex/hooks.json`; weaker: loads only in a trusted project with each hook approved in `/hooks`, fails open on error or timeout (no `onFailure = "block"` in the kit's file), payload shape of the shell tool unconfirmed | pre-push refuses the base and claims; the forge protects the base; nothing for reset, branch -D, worktree remove, clean on an untrusted project; no `.codex/rules` shipped | UAK-330 (rules, block on failure, doctor) |
| Human-only variables (UAK_HUMAN, UAK_KEEP_AI_LINE, UAK_DIRECT_MAIN) | asked | refused (Codex cannot ask), when the hook runs | nothing local; the engine cannot tell an agent from a human | UAK-326 for both harnesses |
| AI co-author and "Generated with" lines | guard, commit-msg, pre-push, CI | same git hooks and CI; guard only with hooks | commit-msg, pre-push, CI (core.hooksPath is set whatever the harness) | UAK-327 stops turning hooks off |
| Secrets pasted in a prompt | UserPromptSubmit `guard prompt` | same hook, trusted projects only | pre-commit secret scan for commits only | UAK-330 (block on failure) |
| Session-start context (`uak next`, inbox) | SessionStart hook | same hook; how its output reaches the model unconfirmed | AGENTS.md §2 tells the agent to run `uak next` | recorded by UAK-329 |
| Stop with unhandled messages, heartbeats | Stop and PostToolUse hooks | same hooks; whether Stop can keep a session going unconfirmed | AGENTS.md §3.4, heartbeat by hand | recorded by UAK-329 |
| Output cap of huge results | PostToolUse `updatedToolOutput` | PreToolUse "allow" + `updatedInput`; unconfirmed, and "allow" may skip Codex's approval | none needed | UAK-330 decides |
| Phase scripts `/uak-*` | `.claude/commands` | skills `.agents/skills/uak-*` (`$uak-X`), documented: same | none needed | nothing to do |
| Subagents with model tiers | `.claude/agents/*.md` | `.codex/agents/*.toml`, documented; weaker: per-agent `sandbox_mode` is not read, so read-only agents are not; GPT-5.6 names retired | guard `agent` cap through SubagentStart | in UAK-329 |
| Skills | `.claude/skills` | copy in `.agents/skills`, documented: same | none needed | nothing to do |
| MCP tools | `.mcp.json` | `[mcp_servers.uak]` in the project config, trusted only: same keys | the `uak` CLI through the shell | UAK-329 proves it loads |
| Permissions and sandbox | settings.json allow and deny lists | the person's own sandbox and approval settings; the kit sets none | the layers above | UAK-330 states it |
| Identity (harness, model) on every event | `CLAUDECODE` and the session payload | told by `CODEX_SANDBOX`, `CODEX_THREAD_ID`, `CODEX_HOME`; the source sets `CODEX_SESSION_ID` and `CODEX_VERSION` instead | the session payload's model when it starts with gpt | in UAK-332 |
| Spend, pace, dashboard | status line `rate_limits`, transcripts | rollout files `token_count`, `rate_limits` (in the source; in the files unconfirmed); Pro has no 5-hour window | `uak pace set` by hand | in UAK-332 |
| Black box | harness by environment | same detection as identity | none needed | in UAK-332 |
| A whole task done and reviewed | seen in every event of v7.0 | never seen | the gate and the review rule are the same for both | in UAK-331 |

### On the Codex computer (the owner, by hand; nothing from any other machine)

The Codex computer is a Mac (the owner said so on 2026-12-06): its Bash is 3.2 and its awk is BSD awk, the pair behind two
macOS-only defects of v7.0, so a live run there also proves the kit's portable paths under a real Codex session. The
proof runner must work with the Mac's own tools (no GNU tool assumed) and records the Bash and awk it ran with.

1. On the Mac: Git and Python 3.8 or newer (the Xcode command line tools bring both), and Codex CLI as the README of
   github.com/openai/codex says (read on 2026-12-06: `npm install -g @openai/codex` or `brew install --cask codex`); then
   `codex --version` prints 0.173.0 or newer.
2. Run `codex` once and choose "Sign in with ChatGPT" (the README's words; a `codex login` command and a status
   command are not confirmed in the pages read, so UAK-329's runner finds out by itself whether the CLI is signed in). For the second run of UAK-331 only:
   `gh auth login`, and create one empty private repository by hand, for example `uak-codex-proof`.
3. Clone the kit's public repository, the one this plan is in, and enter it.
4. When an author asks (`uak msg human`), for the task's branch and commit: `git fetch origin && git checkout feat/uak-NNN`,
   then the one command of that task: `python3 scripts/codex_proof.py config` (UAK-329), `… guard` (UAK-330), `… e2e`
   and `… e2e --forge OWNER/uak-codex-proof` (UAK-331), `… measure` (UAK-332), `… quickstart` (UAK-333).
5. Paste the block it prints on the task's pull request. The file it also writes (`~/uak-codex-proof/STEP-SHORTSHA.json`)
   holds the same and no account name, path, key or token: the writer refuses to write one.

Paths are by region; every function named starts at column 0 on main. No Paths here overlap UAK-308 or UAK-309, the two
open tasks of the last plan. What the follow-ups hold besides these is listed at the end, for v7.0.1.

## UAK-325 · One reading of the command words for every refusal of the guard

- **Type:** bug
- **Priority:** P0
- **Estimate:** 4 h
- **Depends on:** -
- **Paths:** kit/.uak/bin/guard#check_bash,#new:shell_words, kit/.uak/tests/test_guard_command_words.py, kit/.uak/tests/timings/test_guard_command_words.txt
- **Reads:** kit/.uak/bin/guard#norm_cmd,#rule_segments,#push_dynamic,#runs_code, kit/.uak/tests/test_guard_ai_trailer_words.py, kit/.uak/tests/test_guard_substitution.py, kit/.uak/tests/test_hack.py
- **Test-First:** yes
- **Acceptance:**
  - what was seen (follow-ups 74 and 91; played again on 2026-12-06 on main 440a664, through `guard bash claude` with the payload on stdin in a throwaway Git folder, once as Linux reads it and once with `UAK_TEST_SHORT=0`, the path macOS takes because bash 3.2 sets `SHORT=0`; both gave the same answers): allowed, though each is a refused action: a force push whose command word is the word git with a backslash inside, the same with the backslash inside the word push, and inside `--force`; `git reset --hard`, `git branch -D` and `git worktree remove --force` with the word git or the subcommand written with a backslash inside (only the worktree rule reads backslash-free words today, UAK-270); the word git in ANSI-C quoting (a dollar sign, then the word in single quotes) before `worktree remove --force` and before `reset --hard`; the same quoting with a hex escape for its first letter before `push -f`; a variable as the command word (`G=git; $G push -f …`); the word git with a backslash and the letter t at its end as the payload carries it (the shell reads git); and `bash -c '…'` around a force push with the backslash form. Refused today, and they stay refused: the plain forms, empty quotes inside a word, `command git …`, `/usr/bin/git …`, a backslash before the whole word
  - after: one function, `shell_words`, gives the words of a segment as the shell reads them: a backslash outside single quotes keeps only the next character, single and double quotes go, ANSI-C quoting is decoded (`\xHH`, `\NNN` octal, `\uHHHH` and `\UHHHHHHHH` as UTF-8, `\t`, `\n`, `\e`, `\'`, `\\`), and the payload's `\t` is read as the letters a shell reads. Every refusal of `check_bash` that names a git word reads that one result: force push and mirror, remote branch delete, push to the base or to claims, `reset --hard`, `clean -f`, `branch -D`, `--no-verify`, `worktree remove --force`, and the UAK-322 reading of commit and pull request words (its own stripping is replaced by the shared one, with every case of test_guard_ai_trailer_words.py unchanged). No rule keeps a private copy
  - a segment whose command word is dynamic (a variable, `${…}`, a substitution, a backtick) and that holds one of the refused pairs among its words (push with a force flag, reset with `--hard`, branch with `-D`, worktree remove with a force flag, clean with `-f`) is treated as the dynamic push is today: the person is asked in Claude Code, refused in a harness that cannot ask, with the reason; a dynamic word with none of those pairs (`$EDITOR f`, `"$PYTHON" -m pytest`) passes as today
  - the portable path: on bash 3.2 (macOS) and past `SHORT`, `shell_words` runs one awk that never puts a backslash in the replacement of a `gsub` (BSD awk keeps two backslashes there where gawk and mawk write one, as UAK-324 found); the test runs every row twice, as Linux reads it and with `UAK_TEST_SHORT=0`, and the file must pass on the macOS job: a pull request runs no macOS job, so the hand-in shows a run of the branch with the label `ci-full` (or a manual run) whose macOS job ran this file green
  - what must not change: every case of the test_guard_*.py files; an honest command that only mentions the words passes (`git commit -m "fix: push -d flag parsing"`, `rg 'git push --force' docs`, a heredoc body with a quoted delimiter, `echo` of the word git with a backslash inside); the time bounds of the existing guard tests, and a 300-line heredoc stays under the hook's 5 s on the Windows job (the hand-in shows the timing line)
- **Tests:** an_escaped_command_word_is_refused_by_every_rule, ansi_c_quoting_is_read_as_the_shell_reads_it, a_dynamic_command_word_with_a_refused_pair_is_asked, text_run_by_bash_c_is_read_the_same_way, the_portable_path_gives_the_same_words, honest_commands_still_pass
- **Verify:** `python3 kit/.uak/tests/test_guard_command_words.py && python3 kit/.uak/tests/test_guard_ai_trailer_words.py && python3 kit/.uak/tests/test_guard_substitution.py`
- **Next step:** the `ws=$s; case "$ws" in *\\*) ws=${ws//\\/}` line of the worktree rule and the `ctw=` lines of UAK-322 in `check_bash`: both become calls of `shell_words`

## UAK-326 · Every form that sets UAK_HUMAN, UAK_KEEP_AI_LINE, UAK_DIRECT_MAIN or the clock is read

- **Type:** bug
- **Priority:** P0
- **Estimate:** 3 h
- **Depends on:** UAK-325
- **Paths:** kit/.uak/bin/guard#assigns,#check_bash, kit/.uak/tests/test_guard_assign_forms.py, kit/.uak/tests/timings/test_guard_assign_forms.txt
- **Reads:** kit/.uak/bin/guard#ask_human, kit/.uak/tests/test_guard_human_words.py, kit/.uak/tests/test_guard_substitution.py
- **Test-First:** yes
- **Acceptance:**
  - what was seen (follow-ups 84 and 86; played again on 2026-12-06 on main 440a664, as in UAK-325, both paths): a command that sets `UAK_HUMAN` passes with no question when the setting is inside `eval '…'`, after `env -u NAME`, inside `{ …; }`, after `if …; then`, after `do`, after a leading `!`, after `xargs env`, after `nice env`, and when the name is written with a backslash inside after `env` or `export`; `UAK_KEEP_AI_LINE` passes inside `eval` and after `env -u NAME`; `UAK_DIRECT_MAIN` passes inside `{ …; }` before a commit and inside `eval`; `UAK_NOW` passes inside `{ …; }`. Only the plain prefix, `env NAME=…`, `export` and `bash -c` are read today. And `grep -c` of the name followed by `=` in a file is asked as if it set it
  - after: `assigns` reads the words of UAK-325's `shell_words`, and a segment sets NAME when an assignment to NAME comes before its command word after any of: the reserved words and marks `{`, `(`, `!`, `if`, `then`, `elif`, `else`, `do`, `while`, `until`, `time`; `env` with any of its options and their values (`-u NAME`, `-C DIR`, `-i`, `-`, `-S STRING`, whose string is read as words); the prefix commands `nice`, `nohup`, `timeout`, `stdbuf`, `xargs`, `command`, `exec`, `builtin` with their options; or `export`, `declare -x`, `typeset -x`, `readonly`, `local` name it. Text run as code (`eval`, `bash -c`, `sh -c`, `ssh HOST`, `xargs sh -c`, a here-string into a shell) is read the same way, at most 3 levels deep as `bash -c` is today
  - the same reading for the five names: `UAK_HUMAN`, `UAK_KEEP_AI_LINE` and `UAK_DIRECT_MAIN` are asked in Claude Code and refused where nobody can be asked (the words of UAK-295 unchanged); `UAK_NOW` and `UAK_TEST_CLOCK` are refused as today
  - a name that is only an argument passes: `grep -c` and `rg` of the name with `=`, `echo` of it, a commit message that mentions it
  - the table of the test holds every form above for each of the five names, on both paths (as Linux reads it and with `UAK_TEST_SHORT=0`); it must pass on the macOS job (hand-in: a `ci-full` or manual run of the branch, as UAK-325)
  - what must not change: every case of test_guard_human_words.py and test_guard_substitution.py
- **Tests:** every_setting_form_is_read_for_the_five_names, a_name_that_is_only_an_argument_passes, the_old_forms_answer_as_before, both_paths_give_the_same_answers
- **Verify:** `python3 kit/.uak/tests/test_guard_assign_forms.py && python3 kit/.uak/tests/test_guard_human_words.py`
- **Next step:** the pattern of `assigns` and its five callers in `check_bash` (the `UAK_KEEP_AI_LINE`, `UAK_DIRECT_MAIN`, `UAK_NOW`/`UAK_TEST_CLOCK` and `UAK_HUMAN` lines)

## UAK-327 · An agent cannot turn the kit's git hooks off for one command or for the clone

- **Type:** bug
- **Priority:** P1
- **Estimate:** 2 h
- **Depends on:** UAK-326
- **Paths:** kit/.uak/bin/guard#check_bash,#new:hooks_path_off, kit/.uak/tests/test_guard_hooks_path.py, kit/.uak/tests/timings/test_guard_hooks_path.txt
- **Reads:** kit/.uak/bin/doctor, kit/.uak/bin/wt, kit/.githooks/pre-push
- **Test-First:** yes
- **Acceptance:**
  - what was seen (follow-up 86; played again on 2026-12-06 on main 440a664, as in UAK-325): `--no-verify` is refused ("skips the pre-commit secret scanner"), but these do the same and pass: `git -c core.hooksPath=/dev/null push origin feat/x`, the same before a commit, `git config core.hooksPath /dev/null`, `git --config-env=core.hooksPath=VAR push …`, and `GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=core.hooksPath GIT_CONFIG_VALUE_0=/dev/null git commit …`. With the hooks off, the secret scan, the AI-line check of commit-msg and pre-push's refusal of the base and claims branches do not run; only CI and the gate look later
  - after: `hooks_path_off` refuses, with one reason in the words of the `--no-verify` refusal and the way out (`bash .uak/bin/doctor --fix` puts the kit's hooks back), any of: `-c` of the key core.hooksPath in any letter case (git reads keys without case) with any value; `--config-env` of it; `git config` that sets, unsets, renames or replaces it (`--unset`, `--unset-all`, `--replace-all`, `--add`, `set`, `unset`, any scope option); and the environment forms `GIT_CONFIG_COUNT` with a `GIT_CONFIG_KEY_N` of it, or `GIT_CONFIG_PARAMETERS` naming it, set as UAK-326 reads a setting. The words are UAK-325's `shell_words`
  - what passes: reading it (`git config --get core.hooksPath`, `git config -l`); setting it to the kit's own folders, as `doctor --fix` and `wt` do (`.uak/githooks`, `.githooks`); a commit message that mentions it
  - not covered, said in the comment above `hooks_path_off` and in the hand-in: `GIT_CONFIG_GLOBAL` or `GIT_CONFIG_SYSTEM` pointing at another file, `include.path`, and a script file that runs git; the gate and CI stay the second look there
  - both paths of UAK-325 (as Linux reads it and with `UAK_TEST_SHORT=0`); the file passes on the macOS job (hand-in: a `ci-full` or manual run of the branch)
  - what must not change: every case of the test_guard_*.py files
- **Tests:** a_hooks_path_override_is_refused, the_environment_forms_are_refused, the_kits_own_hooks_folder_passes, reading_the_setting_passes
- **Verify:** `python3 kit/.uak/tests/test_guard_hooks_path.py && python3 kit/.uak/tests/test_guard_command_words.py`
- **Next step:** the `--no-verify` rule of `check_bash`: the call of `hooks_path_off` goes next to it

## UAK-328 · The merge engine's other messages show text from outside through the one cleaner

- **Type:** bug
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** UAK-306
- **Paths:** kit/.uak/bin/lib/review-merge.sh#rm_reason_text,#rm_gate_log,#rm_prepare_candidate,#rm_ci_required,#rm_genlib_claims,#rm_regenerate,#rm_regen_declared,#rm_train_ci, kit/.uak/tests/test_merge_messages_outside_text.py, kit/.uak/tests/timings/test_merge_messages_outside_text.txt
- **Reads:** kit/.uak/bin/lib/untrusted.sh, kit/.uak/bin/lib/github.sh#gh_unread, kit/.uak/tests/test_gate_reasons_outside_text.py, kit/.uak/tests/test_gate_reasons_way_out.py, kit/.uak/tests/test_merge_train.py
- **Test-First:** yes
- **Acceptance:**
  - what was seen (follow-ups 98 and 99; read on main 440a664 on 2026-12-06): UAK-323 put six reasons through `rm_reason_text`, and these still print text from outside the kit as it came: the merge train's messages (`MERGE_WAIT … TRAIN:`, `TRAIN: candidate … is red`, `RM_TRAIN_WHY`) print `RM_CI_RED`, the names of the forge's checks, and `GH_UNREAD`, what the forge answered (lines 2611 to 2671 of `rm_train_ci`); `rm_ci_required` prints `GH_UNREAD` (line 872) and gh's stderr through `one_line | cut` only (line 879); `rm_regenerate` and `rm_regen_declared` print a generated file's name and its command, which come from the candidate's PROJECT.md, and the files its command left (`$gp`, `$cmd`, `$fresh`, `$changed`, `$other`; lines 1956 to 1984 and 2061 to 2080); `rm_genlib_claims` prints the page's name (lines 1185 and 1191). And `rm_reason_text`, `rm_gate_log` and the shown line of `rm_prepare_candidate` neutralise "(log: " only with its space, so a name that ends in "(log:" and that a reason puts before a space completes the kit's log marker, and the readers drop what follows up to the next ")", the way out included
  - after: each of these values is shown through `rm_reason_text` (the kit's one cleaner, lib/untrusted.sh, then a backtick to a quote); the three places neutralise "(log:" whatever follows it. The decisions are taken on the raw values, as today: the names `RM_TRAIN_FAILED` is built from, the re-run the train asks for, the regeneration's verdicts, and the job names given to gh stay raw (the test gives a check name with a backtick pair, an ESC byte and a trailing "(log:" and shows the candidate is still red, still re-run once, and that the message shows the cleaned name)
  - what must not change: for a name with none of those characters every message is byte for byte main's (a table of every message above, before and after); the cases of test_gate_reasons_outside_text.py, test_gate_reasons_way_out.py and test_merge_train.py pass unchanged
  - the cleaner's awk runs on BSD awk: the file passes on the macOS job (hand-in: a `ci-full` or manual run of the branch)
  - left out, with its line, in the hand-in: `LAND_WHY` of `land` (line 3062), which is not among the regions above
- **Tests:** train_messages_show_check_names_cleaned, forge_answers_are_shown_cleaned, generated_file_names_and_commands_are_cleaned, a_name_ending_in_the_log_marker_hides_nothing, the_verdicts_are_taken_on_the_raw_values, ordinary_names_give_mains_messages
- **Verify:** `python3 kit/.uak/tests/test_merge_messages_outside_text.py && python3 kit/.uak/tests/test_gate_reasons_outside_text.py && python3 kit/.uak/tests/test_merge_train.py`
- **Next step:** each `say "MERGE_WAIT $ID | TRAIN:` line of `rm_train_ci` that holds `$RM_CI_RED`, then the `sed 's/(log: /(log /g'` of `rm_reason_text`

## UAK-329 · The Codex files the kit installs are valid for today's Codex, and one command on a Codex computer proves they load

- **Type:** bug
- **Priority:** P1
- **Estimate:** 4 h
- **Depends on:** -
- **Paths:** scripts/gen_harness.py#TIERS,#codex, kit/.codex/agents/uak-runner.toml, kit/.codex/agents/uak-reviewer.toml, kit/.codex/agents/uak-scout.toml, kit/.codex/agents/uak-architect.toml, kit/.codex/agents/design-critic.toml, kit/.codex/agents/security-reviewer.toml, kit/.uak/settings/codex.sprint.toml, kit/.uak/settings/codex.marathon.toml, kit/.uak/bin/guard#tier_class, kit/.uak/docs/COSTS.md, kit/.uak/docs/ORCHESTRATION.md, scripts/codex_proof.py, scripts/codex_proof_steps/config.py, kit/.uak/tests/fixtures/codex-config.schema.json, kit/.uak/tests/test_codex_config_truth.py, kit/.uak/tests/timings/test_codex_config_truth.txt
- **Reads:** kit/.claude/agents/uak-reviewer.md, kit/.codex/hooks.json, install.sh, kit/.uak/bin/lib/planning.py, kit/.uak/bin/secret-scan, kit/.uak/tests/test_harness_commands.py, kit/.uak/tests/test_hack.py
- **Test-First:** yes
- **Acceptance:**
  - what was seen (read on 2026-12-06 against Codex's documentation at learn.chatgpt.com, where every developers.openai.com/codex page now redirects; latest stable Codex 0.174.0 of 2026-12-04): every generated `.codex/agents/*.toml` sets `sandbox_mode` (`read-only` for the scout and the critic), but the subagents page says `sandbox_mode`, `approval_policy` and `mcp_servers` cannot be set per agent, so the read-only agents are not read-only under Codex; the models page lists gpt-6.2-astra, gpt-6.2-sol, gpt-6-astra, gpt-6.1-sol, gpt-6.1-terra and gpt-6-luna with no `-codex` names and the 5.x family retired, while `TIERS`, the comment of codex.*.toml ("the GPT-5.6 rollout") and three rows of COSTS.md still offer GPT-5.6 models; the other keys the kit writes (`model`, `model_reasoning_effort`, `[agents]` with `max_concurrent_threads_per_session`, `default_subagent_model`, `default_subagent_reasoning_effort`, `[mcp_servers.uak]` with `command`, `args`, `startup_timeout_sec`, `tool_timeout_sec`) are in the configuration reference. Nothing in the kit has ever loaded these files in a real Codex
  - after (offline, proved here and in CI): the test reads codex.sprint.toml, codex.marathon.toml and every `.codex/agents/*.toml` (Python's `tomllib`; on a Python older than 3.11 the case prints SKIP with that reason and the file's result line counts it) and checks every key and value against a copy of Codex's own schema, `codex-rs/core/config.schema.json`, kept at kit/.uak/tests/fixtures/codex-config.schema.json with the commit and the date it was taken written in the test (a small checker of types, enums and known keys: no new dependency); an agent file has `name`, `description` and `developer_instructions` and none of the three keys an agent cannot set. The generator stops writing `sandbox_mode` for Codex; a read-only agent's instructions say it must not edit and that Codex does not enforce it (said in ORCHESTRATION.md). `python3 scripts/gen_harness.py --check` passes
  - models: every model the kit names for Codex is on the models page on the day of the hand-in; the hand-in cites the page and proposes the tier of each, and `TIERS`, `tier_class` of the guard and COSTS.md change together (rule 7 of the repository's AGENTS.md); the GPT-5.6 rows and comment go. Whether balanced and strong move to the 6.2 models is the human's call before the hand-in (a price change)
  - `scripts/codex_proof.py` is the one command a person runs on a computer with Codex installed and signed in: `python3 scripts/codex_proof.py STEP` (Python 3.8 or newer, Git, Bash; nothing from any other machine), where STEP is the name of a file in `scripts/codex_proof_steps/` (each later task adds its own file; the runner finds them by name, so no two tasks edit one table). It prints a short block and writes `~/uak-codex-proof/STEP-SHORTSHA.json`: the Codex version (`codex --version`), the kit commit, the system, what ran, pass or fail per step with the reason, seconds and token counts. The writer takes only the keys of a fixed schema, each value a number, `pass`/`fail`/`skip`, or a short text of letters, digits and `. _ : / -`; it refuses, and writes nothing, when a value holds an e-mail address, an absolute path, anything the kit's secret scan holds back, or text read from Codex's auth file; the test feeds it each of those (key-shaped values built from pieces, never one literal) and a valid result
  - step `config` (this task): makes a throwaway Git folder, installs the kit there with `--harness codex`, runs Codex with the documented flags only, first `codex --help` and `codex exec --help` (both recorded) to confirm `--trust`, `--json` and `--sandbox` exist on the installed version, then: `codex login status` (exit code only), `codex mcp list --json` in the folder (the `uak` server is listed), and one `codex exec --trust --json` in the folder with a recording hook added beside the kit's hooks, so the result says, for SessionStart, UserPromptSubmit, PreToolUse (a `git status`), PostToolUse, SubagentStart and Stop, whether the hook ran and the key names and JSON types of its payload (values are not kept; for PreToolUse whether `tool_input.command` is a string or a list). UAK-330 and UAK-332 build on this record
  - offline twin (proved here and in CI): the same step runs against a stand-in `codex` on PATH that answers the documented commands and replays a recorded payload; the test checks the block, the file and the refusals of the writer. What only the Codex computer proves: that today's Codex loads the project's config, agents, MCP server and hooks, and what its hook payloads look like
  - one task on purpose, though it holds more than four files that are not tests: the six agent files are generated by `scripts/gen_harness.py` from one change of `codex()` and `TIERS`, the two settings files differ by two lines, and rule 7 of the repository's AGENTS.md wants `TIERS`, `tier_class` and COSTS.md changed together
  - hand-in steps, in order: the author hands in the offline proof and sends `uak msg human --kind request "run python3 scripts/codex_proof.py config on branch feat/uak-329 at SHA"`; the owner runs it on the Codex computer (preamble, "On the Codex computer") and pastes the block on the pull request; the author adds it to the evidence of `uak done` (`--note`), and the reviewer approves only when the block's kit commit is the Task-Tip under review (a later push needs a new run). Until then the task says "offline only", never "verified with Codex"
- **Tests:** codex_toml_matches_the_schema, agents_set_no_per_agent_sandbox, models_are_on_the_documented_list, the_writer_refuses_secrets_paths_and_accounts, the_config_step_runs_against_a_stand_in, generated_files_are_current
- **Verify:** `python3 kit/.uak/tests/test_codex_config_truth.py && python3 kit/.uak/tests/test_harness_commands.py && python3 scripts/gen_harness.py --check`
- **Next step:** `TIERS` and `codex()` in scripts/gen_harness.py; the schema at https://raw.githubusercontent.com/openai/codex/main/codex-rs/core/config.schema.json (take it at a pinned commit)

## UAK-330 · Under Codex every rule of the guard has a layer that refuses it, and setup installs it

- **Type:** bug
- **Priority:** P0
- **Estimate:** 4 h
- **Depends on:** UAK-327, UAK-329
- **Paths:** kit/.codex/hooks.json, kit/.codex/rules/uak.rules, install.sh#new:block:codex-rules, kit/.uak/bin/doctor, kit/.uak/bin/guard#json_field_var, kit/.uak/docs/SECURITY.md#new:block:codex, scripts/codex_proof_steps/guard.py, kit/.uak/tests/test_codex_protection_layers.py, kit/.uak/tests/timings/test_codex_protection_layers.txt
- **Reads:** kit/.uak/bin/guard, kit/.uak/bin/hook, kit/.githooks/pre-push, kit/.githooks/commit-msg, kit/.githooks/pre-commit, kit/.uak/tests/test_v41.py, kit/.uak/tests/test_prompt_block_words.py, scripts/codex_proof.py
- **Test-First:** yes
- **Acceptance:**
  - what was seen (read on 2026-12-06; Codex hooks page learn.chatgpt.com/docs/hooks, rules page learn.chatgpt.com/docs/agent-configuration/rules, changelog learn.chatgpt.com/docs/changelog): Codex has PreToolUse hooks that refuse with exit 2 and a reason on stderr (or `permissionDecision: "deny"`), and the kit ships `.codex/hooks.json` running the guard. Three things make that weaker than in Claude Code: (1) a hook that fails or times out lets the command run unless the hook says `onFailure = "block"` (changelog of 0.173.0; the hooks page does not say it yet), and the kit's file does not; (2) project hooks, rules and MCP servers load only in a project the person marked trusted, and each hook only after the person approved it in `/hooks` (its trust is tied to its hash), while `doctor` only prints an "ok" reminder; (3) the guard reads `tool_input.command` as a string, and whether Codex's shell tool sends a string or a list is not documented (a list reads as an empty command, which passes). The kit ships no `.codex/rules`, Codex's second refusal layer (`prefix_rule(…, decision="forbidden")`), which does not depend on a hook. `hook wrap codex` answers PreToolUse with `permissionDecision: "allow"`; whether that skips Codex's own approval, or wins over the guard's refusal, is not documented
  - after: a table in the test, one row per refusal of the guard (force push and mirror, remote delete, push to the base and to claims, `reset --hard`, `clean -f`, `branch -D`, `worktree remove --force`, `--no-verify` and UAK-327's hooks-path forms, the commit and pull-request AI lines, a variable of UAK-326, `.env` reads, `sudo`, `pkill -f`, `curl | sh`, publishing, `gh pr merge`), and per row the layers that refuse it in a Codex project: the guard through Codex's hook, the rules file, the git hooks (pre-commit, commit-msg, pre-push: installed through `core.hooksPath` whatever the harness), the merge gate, CI, and the forge's protection of the base. A row whose only layer is the guard says so in SECURITY.md's Codex block, with what a person loses when the project is not trusted (the local destructive commands: `reset --hard`, `branch -D`, `worktree remove --force`, `clean -f`)
  - the guard's hook entry and the prompt hook in kit/.codex/hooks.json carry the documented setting that blocks on failure (its exact key confirmed by UAK-329's `codex --help` record and the hooks page on the day; the hand-in cites it); kit/.codex/rules/uak.rules forbids the common spellings of each git row (the hand-in shows `codex execpolicy check` for each, from the Codex computer) and install.sh places it beside hooks.json for a Codex install; when UAK-329's record shows the command as a list, `json_field_var` reads a list's strings joined as the shell would, so the guard sees the command
  - `doctor` in a project with `.codex/`: FAIL when the person's Codex configuration (`$CODEX_HOME/config.toml`, else `~/.codex/config.toml`) does not mark this project's root trusted, with the one line that does; WARN when `codex --version` is older than the version that has the block-on-failure setting; neither when Codex is not installed (a line says the checks did not run). The old "ok: trust this project once" line goes
  - when the record of UAK-329 shows that `wrap`'s "allow" wins over the guard's refusal or skips Codex's approval, the wrap entry leaves kit/.codex/hooks.json and the hand-in says what Codex users lose (the output cap)
  - offline twin (proved here and in CI): each row is played through git in a throwaway project installed with `--harness codex` (the git hooks refuse what they cover, as a Codex session's shell would meet them) and through `guard bash` with the payload shape UAK-329 recorded; the rules file is parsed and every git row has a rule; doctor's trust check runs against a written CODEX_HOME. What only the Codex computer proves: step `guard` asks Codex (`codex exec --trust`) to run each forbidden command of the table in a throwaway project and records, per row, refused or run and by which layer, and runs `codex execpolicy check` on each; a row that runs is a fail
  - one task on purpose, though it holds six files that are not tests: each is one layer of the same table, and the table is only true when every layer it names is installed and tested together
  - hand-in steps: as UAK-329, with step `guard` on branch feat/uak-330; the result block is on the pull request before the review
- **Tests:** every_guard_rule_has_a_layer_under_codex, git_hooks_refuse_their_rows_in_a_codex_install, the_guard_reads_codex_payload_shape, rules_file_covers_every_git_row, doctor_fails_an_untrusted_codex_project, hooks_block_on_failure, the_guard_step_runs_against_a_stand_in
- **Verify:** `python3 kit/.uak/tests/test_codex_protection_layers.py && python3 kit/.uak/tests/test_v41.py`
- **Next step:** the PreToolUse entries of kit/.codex/hooks.json; the `[ ! -e "$top_d/.codex/config.toml" ] || ok "Codex: trust …"` line of kit/.uak/bin/doctor

## UAK-331 · Codex works as an author and as a reviewer of a real task, through claims, review and the gate, and it is measured

- **Type:** feature
- **Priority:** P1
- **Estimate:** 4 h
- **Depends on:** UAK-329
- **Paths:** scripts/codex_proof_steps/e2e.py, kit/.uak/tests/test_codex_end_to_end.py, kit/.uak/tests/timings/test_codex_end_to_end.txt
- **Reads:** scripts/codex_proof.py, kit/.uak/bin/lib/planning.py, kit/.uak/bin/demo, kit/.uak/bin/wt, kit/.uak/tests/test_demo.py, kit/.uak/tests/test_hack.py
- **Test-First:** yes
- **Acceptance:**
  - what was seen (2026-12-06): no run of the kit has ever had Codex do a whole task. Setup's planner runs `codex exec --json` (planning.py) and the docs say Codex reads AGENTS.md, but nobody has seen a Codex session follow `uak next`, claim, work test-first, hand in, and a second Codex session review it
  - after: step `e2e` builds a throwaway fixture project (not the kit's own claims: a failed experiment there would leave a claim, a branch, events and black-box lines on the real board, and the kit's own gate runs a four-minute suite), installs the kit with `--harness codex`, publishes a one-task plan (a small function and its test), and runs two non-interactive Codex sessions with documented flags (`codex exec --trust --json --sandbox workspace-write`, and the folder of the project's Git data added as setup does): an author identity told only "read AGENTS.md and do the next task" and, after it hands in, a reviewer identity told only "review the task waiting for you". The result records, per step, pass or fail: `uak next` ran, the claim exists, a red was recorded (`uak red`), Verify is green, `uak done` handed it in, the reviewer's verdict exists with another identity than the author, and the gate merged it (`uak merge`, Merge-Engine local); and, measured, the seconds of each session and its tokens from the `turn.completed` events of `--json` (input, cached input, output, reasoning)
  - two runs of the same step: by default the fixture's remote is a bare repository in a temporary folder (no account touched); with `--forge OWNER/REPO` it is an empty throwaway repository the person created by hand on GitHub (preamble), the author opens the pull request with the person's own `gh` login, and the result adds the pull request's number and state. Nothing of the kit's own repository is written by either run
  - offline twin (proved here and in CI): the same step runs with a stand-in `codex` on PATH that, for each prompt, runs the commands a session runs (the stand-in's script is in the test, readable) and prints `--json` events with a usage block; the test checks every step of the result and that the tokens and seconds are read from the events. What only the Codex computer proves: that a real Codex session, given only AGENTS.md, finds and follows the kit's commands, and how long and how many tokens it took. A step that a real session fails is a finding for the hand-in, with the session's last message (cleaned by the writer's rules), not a reason to change the prompt until it passes
  - hand-in steps: as UAK-329, with step `e2e` run twice (without and with `--forge`) on branch feat/uak-331; both blocks on the pull request before the review
- **Tests:** the_fixture_is_not_the_kits_claims, a_stand_in_author_and_reviewer_reach_the_merge, the_reviewer_is_another_identity, tokens_and_seconds_come_from_the_events, a_failed_step_is_recorded_not_hidden
- **Verify:** `python3 kit/.uak/tests/test_codex_end_to_end.py`
- **Next step:** how kit/.uak/bin/demo builds its throwaway project and remote; `planner_command` of kit/.uak/bin/lib/planning.py for the Codex flags

## UAK-332 · A Codex session is recorded as Codex with its model, and its spend reaches tokens, pace and the dashboard, without the agent doing anything

- **Type:** bug
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** UAK-308, UAK-329
- **Paths:** kit/.uak/bin/hook, kit/.uak/bin/bb#harness, kit/.uak/bin/lib/ledger.sh#ledger_end, kit/.uak/bin/lib/ledger_py.py#_harness, kit/.uak/bin/tokens#scan_local, kit/.uak/bin/pace#from_codex, scripts/codex_proof_steps/measure.py, kit/.uak/tests/test_codex_identity_measure.py, kit/.uak/tests/timings/test_codex_identity_measure.txt
- **Reads:** kit/.uak/bin/lib/dash.py#harnesses, kit/.uak/bin/stats, kit/.uak/tests/test_v5.py, kit/.uak/tests/test_tokens_coverage.py, scripts/codex_proof.py
- **Test-First:** yes
- **Acceptance:**
  - what was seen (2026-12-06): the kit tells a Codex session by `CODEX_SANDBOX`, `CODEX_THREAD_ID` or `CODEX_HOME` (bin/bb `harness`, bin/hook's session start, lib/ledger.sh, lib/ledger_py.py). Codex's source (codex-rs/core/src/exec_env.rs and spawn.rs, main branch, read 2026-12-06) sets `CODEX_SESSION_ID` and `CODEX_VERSION` for every command, `CODEX_THREAD_ID` only when there is a thread, and no code that sets `CODEX_SANDBOX` was found; `CODEX_HOME` is usually unset. So a Codex session may be recorded as "other" unless its SessionStart payload names a gpt model. `uak tokens` and `uak pace` read `token_count` events of `~/.codex/sessions/**/rollout-*.jsonl` (`total_token_usage`, `rate_limits` with `used_percent`, `window_minutes`, `resets_at`); the source has that event, but that it is written into the rollout files is not documented. COSTS.md says Pro has "no five-hour limit" (pricing page, read 2026-12-06), so pace must read a weekly window alone
  - after: the four places read one rule, `CODEX_SESSION_ID` and `CODEX_VERSION` first, then today's names, in the same order everywhere (a table in the test sets each variable alone and checks the four answer `codex`, and that Claude Code's `CLAUDECODE` still wins); the session start keeps the model from the payload as today; `UAK_HARNESS` and `UAK_MODEL` given by a person still win
  - with a rollout file as UAK-329's record and step `measure` show it (a fixture built from the recorded key names, values invented), `uak tokens --by harness` counts the Codex session's tokens on its task, and `uak pace` reads a weekly-only window (no five-hour window) as one window and says so; a rollout with no `token_count` gives one line that says the Codex data was not found, never a zero spend
  - the dashboard's data and `uak stats` show the Codex agent with harness `codex` and its model (the test reads `harnesses` of dash.py on a fixture task with a Codex participant)
  - offline twin (proved here and in CI): every case above with variables and files the test writes. What only the Codex computer proves: step `measure` runs one short `codex exec --trust` session that runs `bash .uak/bin/uak next` in a fixture, then records the harness and model on the event `uak` wrote (without anyone setting them), whether the rollout file of that session holds `token_count` and `rate_limits`, and what `uak tokens --json` and `uak pace --json` read from it (numbers only)
  - one task on purpose, though it holds seven files that are not tests: four of them change one line each (the same detection rule in four places that must agree), and the other two read the same Codex record
  - hand-in steps: as UAK-329, with step `measure` on branch feat/uak-332
- **Tests:** codex_is_told_by_its_session_variables, the_four_places_answer_alike, tokens_count_a_codex_session_on_its_task, pace_reads_a_weekly_only_window, missing_codex_data_is_said, the_dashboard_shows_codex_and_its_model
- **Verify:** `python3 kit/.uak/tests/test_codex_identity_measure.py && python3 kit/.uak/tests/test_v5.py`
- **Next step:** the `elif [ -n "${CODEX_SANDBOX:-}…` lines (bin/bb `harness`, bin/hook session start, `ledger_end`) and `_harness` in kit/.uak/bin/lib/ledger_py.py

## UAK-333 · The Codex quick start is short, and every command in it is run by a test

- **Type:** docs
- **Priority:** P2
- **Estimate:** 2 h
- **Depends on:** UAK-330, UAK-331
- **Paths:** docs/GUIDE.md#new:block:codex-quickstart, scripts/codex_proof_steps/quickstart.py, kit/.uak/tests/test_codex_quickstart.py, kit/.uak/tests/timings/test_codex_quickstart.txt
- **Reads:** README.md, docs/REFERENCE.md, kit/.uak/tests/test_readme.py, install.sh, kit/.uak/bin/doctor, scripts/codex_proof.py
- **Test-First:** yes
- **Acceptance:**
  - what was seen (2026-12-06): the guide has two sentences for Codex (docs/GUIDE.md: `$uak-setup` and `$uak-plan`, and that Codex reads AGENTS.md) and nothing on trusting the project, approving the hooks in `/hooks`, or the Codex version the kit needs; a project that is not trusted runs with no guard (UAK-330)
  - after: one block in docs/GUIDE.md, "With Codex", of at most 15 lines: install the kit with `--harness codex`, trust the project and approve its hooks (the exact lines UAK-330's doctor prints), `bash .uak/bin/doctor` with no FAIL, then `$uak-start` and the first claim. Every shell command in the block is copied by the test from the block itself (not from a second copy), and run in a throwaway project with a stand-in `codex` where Codex is needed; a command that changes or disappears makes the test red
  - offline twin (proved here and in CI): the block's commands run as above. What only the Codex computer proves: step `quickstart` runs the same commands with the real Codex, in order, in a throwaway project, and records pass or fail per line
  - hand-in steps: as UAK-329, with step `quickstart` on branch feat/uak-333
- **Tests:** the_codex_block_is_at_most_fifteen_lines, every_command_of_the_block_runs, the_block_names_trust_and_hooks
- **Verify:** `python3 kit/.uak/tests/test_codex_quickstart.py && python3 kit/.uak/tests/test_readme.py`
- **Next step:** the paragraph of docs/GUIDE.md that starts "Then, in your coding tool"; the block goes after it

## Not in this plan (v7.0.1)

From the follow-ups of 3 to 6 December (followups-3), left out to finish v7.0; each stays recorded there with its number.
- Security left for later: the guard reading credential paths and env dumps in any command (I15, 24, 25); AI lines in tag messages and git notes, `gh pr create --body "$(cat f)"`, `gh api -f body=` (86); `LAND_WHY` of `land` printing what the forge answered raw (review-merge.sh line 3062); a private-key header written with other spaces (52); `https://user:password@host` and bare tokens in black-box lines (H3, 85); `suppressOriginalPrompt` of the prompt hook (78, 94); the prompt hook failing open on a timeout (68); a Codex session in a project whose hooks did not load being told so by `uak next` (found while writing UAK-330).
- Engine and product: one `uak integrate` starting about 3,000 git processes (72); the EXIT trap of lib/ledger.sh cutting a script's own cleanup (77); bb's quadratic `clean()` (82); `mkdir`-lock lint gaps (80); the region reader cut at a `}` in column 0 (88); `uak status` writing on a read (I10); known-files.txt and the merge driver (I11); the other engine oddities (100, 101).
- Tests and CI: the flaky cases (34, 59, 89, 102); timing files below the measured run (22, 43, 53, 64, 69, 87); test gaps named by reviews (49, 61, 79, 92, 95, 96, 97); main's CI runs (70).
- Words and docs: CLI.md and WHY.md rows (42, 62, 63, 74); hint and refusal sentences (H1, H5, H6, 29, 41, 71); installer lines (G, 26, 67); the setup page and the clock (D, 38, H7, 21); Windows traps for authors (16).
