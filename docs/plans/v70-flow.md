# v7.0 flow: what the maintainer's own session hit while building the kit with the kit

Nine tasks from the friction of 2026-12-01 to 03, when the maintainer's session built v7.0 with the kit itself: a push
of a plan ran the whole matrix, `uak merge` had to be run twice by hand, an author stopped for a human to add one
region, every command carried a long identity prefix, the human's merge was three commands from memory, a fresh agent
had nothing to start from, and each merge tested everything twice. Paths are by region so the tasks run at the same
time. The three new commands and the new flag register in `commands.tsv` and in the dispatcher `kit/.uak/bin/uak`
through blocks of their own (`#new:block:NAME`), each at its own place, so they do not wait for each other: a block that
is a plain `if` placed between the lines that set the variables passes the region check, while a new `case` item in the
dispatcher fails its context rule (both tried on a copy, 2026-12-03). Three chains wait on purpose: UAK-277 after UAK-276
(`land`), UAK-279 after UAK-278 (`extend`), and UAK-275 after UAK-264 of v70-stability.md, which holds `identity`.
Still refused after these tasks, by tests: an agent landing, an agent extending another's task or a path only a human
changes, and an identity file that grants `UAK_HUMAN`.
UAK-281 comes last and ships in v7.0 only by the human's word. Left for later, with their reason, at the end.

## UAK-273 · A push that changes only documents runs the checks, not the matrix

- **Type:** improvement
- **Priority:** P1
- **Estimate:** 4 h
- **Depends on:** None
- **Paths:** .github/workflows/test.yml, scripts/ci_select.py#decide,#matrices,#report,#github_output,#plan_issue,#cmd_issue,#main,#new:docs_only,#new:DOC_PATHS, AGENTS.md, kit/.uak/tests/test_ci_docs_only.py, kit/.uak/tests/timings/test_ci_docs_only.txt
- **Reads:** scripts/kit_lint.py, scripts/kit_hashes.py, scripts/gen_harness.py, kit/.uak/bin/lib/tests.sh, kit/.uak/tests/test_ci_tiers.py, kit/.uak/tests/test_ci_shards.py, kit/.uak/tests/test_readme.py
- **Test-First:** yes
- **Acceptance:**
  - every push to main starts the whole matrix, 24 jobs on Linux, macOS and Windows, a plan or a `.md` included: `decide` gives `full` to every push of main that no train candidate tested, and a push has no list of changed files (`changed = []` in `main`; read 2026-12-03). On 2026-12-02 five such runs queued in one afternoon, and no merge lands while main is not green. After: a push of main, and a pull request, whose every changed file is a document run tier `docs`: discover and one Linux job that runs `scripts/kit_lint.py` (it checks the pages with `gen_pages.py --check`), `scripts/kit_hashes.py --check` and `scripts/gen_harness.py --check`; no suite and no Windows job. `ci` passes when discover and that job succeeded (the gate is told what the tier planned, as for `tested`)
  - a document is a file under `docs/` or a `*.md` at the top of the repository that no test file and no check of kit_lint reads. The rule asks the selector of `smoke --affected` (`_affected`): a file it answers with a test name is not a document (test_readme.py reads README.md). A test that reads such files by a glob is found by the hand-in's search, shown with its command, and the rule keeps those files out
  - nothing under `kit/` is ever a document: those files are installed into projects and hashed in `kit/.uak/settings/known-files.txt`, and agents and tests read `kit/AGENTS.md` and `kit/.uak/docs/*`. Nothing else outside `docs/` and the top-level `*.md` is one either (the installer, the plugin, the pages, the scripts, the tests, the examples, the workflows). One changed file that is not a document gives the tier of today; a deleted document counts as a changed document
  - a push's changed files are `before..after` of the event, passed to the step through `env:`, never through `${{ }}` inside `run:`. A `before` of all zeros, one that is not in the fetched history (a force push) or any failure of the diff runs the whole matrix, as today
  - a push of a tag, of a `uak-train/**` branch (the train's candidate is tested whole, documents or not), a manual run, the label `ci-full`, a change to the workflow or the selector, and a push of main that a candidate tested (`tested`) run what they run today
  - a run of tier `docs` on main never closes the issue "main is red at SHA": a push of documents on a red main leaves the code red. Only a run whose matrix ran on that code closes it (tier `full` or `tested`)
  - the run's summary says in one line why the tier is `docs`, with the number of files; rule 8 of the root AGENTS.md says the tier in one sentence
  - the cases of test_ci_tiers.py and test_ci_shards.py pass unchanged
- **Tests:** a_docs_only_push_runs_the_checks_only, a_docs_only_pull_request_runs_the_checks_only, a_document_a_test_reads_keeps_the_tier, a_kit_file_is_never_a_document, a_train_candidate_of_documents_runs_whole, an_unreadable_before_runs_the_whole_matrix, the_docs_tier_turns_ci_green, a_docs_run_never_closes_the_red_main_issue
- **Verify:** `python3 kit/.uak/tests/test_ci_docs_only.py && python3 kit/.uak/tests/test_ci_tiers.py`
- **Next step:** `decide` and `main` of scripts/ci_select.py; the `pick` step, the `if:` of `suite` and `windows`, and `needs` of `ci` and `red-main` in .github/workflows/test.yml; `plan_issue` (who closes the issue)

## UAK-274 · `uak merge ID --wait` waits for the forge and lands

- **Type:** feature
- **Priority:** P1
- **Estimate:** 4 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/lib/review-merge.sh#merge_run,#new:merge_wait_run, kit/.uak/bin/uak#new:block:merge-wait-flag, kit/.uak/bin/lib/commands.tsv#new:block:cmd-merge-wait, kit/.uak/docs/CLI.md#row:merge, kit/.uak/tests/test_merge_wait.py, kit/.uak/tests/timings/test_merge_wait.txt
- **Reads:** kit/.uak/bin/lib/github.sh, kit/.uak/bin/uak-mcp, scripts/gen_registry.py, kit/.uak/tests/test_merge_train.py
- **Test-First:** yes
- **Acceptance:**
  - with `Merge-Engine: ci` the first `uak merge ID` pushes the candidate to `uak-train/…` and answers `MERGE_WAIT ID | TRAIN: …`; the forge's runs take about 40 min, and then a person or an agent must run `uak merge ID` again by hand (2026-12-01 to 03; an agent that stops in between may never come back). After: `uak merge ID --wait` runs today's merge and, while its answer is a wait on the forge (`MERGE_WAIT ID | TRAIN: …` or `MERGE_WAIT ID | Merge-Engine ci: waiting …`), sleeps and runs it again. It stops when the merge lands (`OK merge`), goes to the human (`MERGE_HUMAN`), is sent back (`MERGE_RETURNED`) or answers any other `MERGE_WAIT` (no approval, a branch not pushed: waiting would not help). Then it prints that answer and exits with its code
  - each round is a new `uak merge ID` process, exactly today's. No lock, lease or temp folder is held while it sleeps: killed between rounds it leaves nothing, and killed during a round it is a killed merge of today. The next `uak merge ID` goes on as today (a test kills it in its sleep, then runs merge again)
  - it never loops forever. It stops after `Merge-Train-Wait-Seconds` (read as the gate reads it, default 10800 s) plus one round, and after at most that many seconds divided by its interval plus two rounds, whatever the forge says. The interval is 60 s (`UAK_MERGE_WAIT_EVERY`, whole seconds of 1 or more, for tests)
  - it prints the first answer, then a round's answer only when its first line changes, and at most one progress line every 5 min (`MERGE_WAIT ID | still waiting for the forge: N of M min`)
  - with `Merge-Engine: human`, `--wait` runs one merge as today and says in one line that there is nothing to wait for. Without `--wait` nothing changes (lines, exit codes, records): the cases of test_merge_train.py pass unchanged. The MCP tool `uak_merge` does not pass the flag
  - the `merge` rows of CLI.md say the flag. The markers of the new block of commands.tsv are comment lines that every reader of the file skips (`reg_find`, `reg_usage`, gen_registry.py, uak-mcp, garden, hints.sh, tests.sh): a case reads `uak help`, `gen_registry.py --check` and uak-mcp's registry with the block in place
- **Tests:** merge_wait_lands_when_the_forge_turns_green, merge_wait_returns_at_once_without_an_approval, merge_wait_stops_at_the_train_bound, merge_wait_holds_nothing_while_it_sleeps, a_killed_wait_leaves_the_next_merge_as_today, merge_without_wait_is_unchanged, the_registry_skips_its_block_markers
- **Verify:** `python3 kit/.uak/tests/test_merge_wait.py`
- **Next step:** `merge_run` (one line) in kit/.uak/bin/lib/review-merge.sh; the `MERGE_WAIT` lines of `rm_train_ci`; `CI_HARNESS` and the fake forge of test_merge_train.py. The block of kit/.uak/bin/uak goes right after the line `MERGE_COMMIT= REVIEWER= CANCEL_REASON=` and takes `--wait` out of the arguments (a plain `if`); the block of commands.tsv goes right after the `merge` row and holds a second `merge` row (run `-`), which only adds a usage line

## UAK-275 · A task worktree keeps its agent's harness and model, and "No identity" says the fix

- **Type:** improvement
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** UAK-264
- **Paths:** kit/.uak/bin/uak-coordination#coord_who, kit/.uak/bin/lib/core.sh#identity, kit/.uak/bin/lib/hints.sh#who_hint, kit/.uak/docs/CLI.md#row:UAK_HARNESS,#new:row:UAK_MODEL,#row:no-identity, kit/.uak/tests/test_worktree_identity.py, kit/.uak/tests/timings/test_worktree_identity.txt
- **Reads:** kit/.uak/bin/uak, kit/.uak/bin/wt, kit/.uak/bin/hook, kit/.uak/bin/lib/ledger.sh, kit/.uak/tests/test_wt_refused_identity.py
- **Test-First:** yes
- **Acceptance:**
  - agents of the maintainer's session wrote `UAK_AGENT=NAME UAK_HARNESS=… UAK_MODEL=… bash .uak/bin/uak …` on every line and forgot it, and the black boxes of 19 repositories hold dozens of "No identity. Prefix the command with your agent name". Read in the code (2026-12-03): inside a worktree made by `wt new`, `.uak-env` (git-ignored) already gives `UAK_AGENT`, `UAK_TASK` and `UAK_SESSION`. The harness and the model come from the variables or from `uak-harness` and `uak-model` in the worktree's git folder, which only the session-start hook writes, when the harness itself starts the session; an agent started by another agent has neither (`who_hint` says so). After: a command run in a task worktree (one with `.uak-env`) with `UAK_HARNESS` or `UAK_MODEL` set writes each to that worktree's git folder when it has none. So `UAK_HARNESS=H UAK_MODEL=M bash .uak/bin/wt new ID --agent NAME` (its claim runs in the new worktree) gives them once, and later commands there with no variable run as NAME with H and M
  - the variables still win for the command they are set on, and they do not change a file that exists; the session-start hook still writes the files when the harness starts a session there. For `UAK_AGENT` today's rule stays: `.uak-env` wins over an inherited export, and `UAK_ENV_OVERRIDE=1` keeps the export (a lead's export once put a subagent's claim under the lead's name)
  - the main checkout is shared by several agents, so nothing new is written or read there: the variables, `git config uak.agent` and the hook's files, as today. A detached review checkout gets no file either (Left for later). "No identity" says where it ran and the one command that fixes it there: in the main checkout or a review checkout, `UAK_AGENT=NAME bash .uak/bin/uak CMD …` or the same command from the agent's task worktree; in a worktree with no `.uak-env`, the same prefix and that `wt new` writes the file. Its first words, exit code and UAK_CODE `no-identity` stay
  - the files name an identity and give nothing that a caller could not claim by setting the variable. `UAK_HUMAN` is never read from a file: a `.uak-env` or a git folder file that holds `UAK_HUMAN` grants nothing (`allow` and `plan` are still refused). A value with a character outside the allowed set is not written, and is said as today
  - whether a command with an assignment in front matches the harness's allow rule `Bash(bash .uak/bin/uak:*)` is not tested here (UAK-254 reads the permissions documentation); any claim about the harness in the hand-in cites Claude Code's official documentation
  - the cases: a command with no variables inside a worktree made by `wt new` runs as its agent with the recorded harness and model; outside any worktree it is refused as today; the variables override the files; two worktrees of two agents do not mix
- **Tests:** wt_new_records_the_harness_and_model_once, a_bare_command_runs_as_the_worktrees_agent, the_environment_overrides_the_recorded_values, two_worktrees_keep_their_own_identity, the_main_checkout_is_refused_with_the_fix, no_file_grants_uak_human
- **Verify:** `python3 kit/.uak/tests/test_worktree_identity.py && python3 kit/.uak/tests/test_wt_refused_identity.py`
- **Next step:** `coord_who` in kit/.uak/bin/uak-coordination (it already reads the two files); `identity` in kit/.uak/bin/lib/core.sh after UAK-264; `who_hint` in kit/.uak/bin/lib/hints.sh

## UAK-276 · `uak land ID`: the human's merge in one command

- **Type:** feature
- **Priority:** P1
- **Estimate:** 4 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/lib/review-merge.sh#new:land_run,#new:land_ready, kit/.uak/bin/lib/github.sh#new:GH_Q_PR, kit/.uak/bin/uak#new:block:land-args, kit/.uak/bin/lib/commands.tsv#new:block:cmd-land, kit/.uak/docs/CLI.md#new:row:land,#new:row:land-not-ready, kit/.uak/tests/test_land.py, kit/.uak/tests/timings/test_land.txt
- **Reads:** kit/.uak/bin/lib/done.sh, kit/.uak/tests/test_merge_train.py, kit/.uak/tests/test_integrate_outside.py
- **Test-First:** yes
- **Acceptance:**
  - when the gate answers `MERGE_HUMAN`, the person checks that the pull request is mergeable and its checks are green, merges it on the forge, updates the main checkout, and runs `UAK_HUMAN=NAME UAK_AGENT= bash .uak/bin/uak integrate ID --reason TEXT`; the maintainer's session did this ten times in three days (2026-12-01 to 03). After: `UAK_HUMAN=NAME bash .uak/bin/uak land ID --reason TEXT` does it and prints each step in one line (checked, merged, fetched, recorded)
  - only a human runs it, by the rule that `integrate` applies to a human (`integrate_human_only`: `UAK_HUMAN` in the shell, no `UAK_AGENT`, not an agent's identity on claims). Still refused: an agent; a run inside a task worktree, whose `.uak-env` fills `UAK_AGENT` (land says to run it from the main checkout); `UAK_HUMAN` from any file
  - before anything changes, it refuses (`land-not-ready`, naming what failed and what to do) unless all of these hold: the task is in REVIEW with a pull request on the forge; the gate's own `approval_check` passes for the pull request's current head, read from the forge (an approval by a reviewer who is not the author); the forge says the pull request is open and mergeable, with no conflict; every required check of that head is green (`rm_ci_commit`, the reads of the train). A forge that cannot be read in `UAK_FORGE_READ_SECONDS`, or an answer that is not whole, is a refusal that says so, never a guess (`forge-unread`)
  - it merges with a merge commit and names the head it checked, so the forge refuses if the head moved (the hand-in cites gh's documentation for that flag). The commit message is its own (`Merge pull request #N: TITLE`, then `Landed ID by NAME: REASON`), never the forge's default that copies the pull request's body (a body may hold an AI line that UAK-247 refuses on main). Then it fetches the base and records the integration by running `integrate ID --integrated SHA --reason TEXT` as that human, so what is recorded and refused is integrate's own
  - a landing can stop after the forge merged (the network drops, the fetch fails, the terminal is closed): `land ID` run again sees the pull request merged and its merge commit on the base, skips the checks and the merge, and only records (integrate with that merge commit). On a task already INTEGRATED it says so and changes nothing; a pull request closed without a merge is refused with that reason
  - without `gh` on PATH, or with a remote that is not on GitHub, land changes nothing and prints the two steps by hand, with the task filled in: merge the pull request on the forge with a merge commit, then `UAK_HUMAN=NAME UAK_AGENT= bash .uak/bin/uak integrate ID --integrated SHA --reason "…"`
  - the `land` rows of CLI.md say what it checks; its MCP column is `shell` (a human's command). integrate, merge and review do not change: their tests pass unchanged
- **Tests:** land_merges_and_records_an_approved_green_pr, land_is_refused_to_an_agent, land_is_refused_without_an_approval_of_the_head, land_is_refused_for_an_unmergeable_pr, land_is_refused_when_a_required_check_is_not_green, an_unread_forge_refuses_land, land_names_the_head_it_checked, a_second_land_finishes_after_the_forge_merged, land_without_gh_prints_the_manual_steps
- **Verify:** `python3 kit/.uak/tests/test_land.py`
- **Next step:** `approval_check`, `rm_ci_commit` and `rm_human_hint` in kit/.uak/bin/lib/review-merge.sh; `gh_whole` and the `GH_Q_*` queries in kit/.uak/bin/lib/github.sh; `integrate_human_only` in kit/.uak/bin/lib/done.sh (read it, do not edit: UAK-243 and UAK-260 hold `integrate_mutate`). The block of kit/.uak/bin/uak goes right after the line `NO_UI_TEXT= …` and leaves only the ID in the arguments

## UAK-277 · The human queue names `land`

- **Type:** improvement
- **Priority:** P1
- **Estimate:** 1 h
- **Depends on:** UAK-276
- **Paths:** kit/.uak/bin/lib/review-merge.sh#rm_human_hint, kit/.uak/tests/test_merge_human_names_land.py, kit/.uak/tests/timings/test_merge_human_names_land.txt
- **Reads:** kit/.uak/bin/lib/done.sh, kit/.uak/tests/test_land.py, kit/.uak/tests/test_review_merge.py
- **Test-First:** yes
- **Acceptance:**
  - `MERGE_HUMAN` ends with "HUMAN: review the reason; if the PR is fine, merge it on the forge, then any agent runs: bash .uak/bin/uak integrate ID" (`rm_human_hint`, read 2026-12-03): the three manual steps of the maintainer's ten landings. After UAK-276: the hint names `UAK_HUMAN=NAME bash .uak/bin/uak land ID --reason "…"` as the one command, with the task filled in, and keeps the manual way in one line; its first words stay, and the generated-file, row and conflict hints after it are unchanged
  - every place that prints `MERGE_HUMAN` with the hint (a single merge, a task left out of a candidate, a dropped candidate) shows the same line
- **Tests:** merge_human_names_land, every_merge_human_hint_is_the_same
- **Verify:** `python3 kit/.uak/tests/test_merge_human_names_land.py`
- **Next step:** `rm_human_hint` in kit/.uak/bin/lib/review-merge.sh and its callers (`rm_train_build`, `rm_train_human`, `merge_run_gate`)

## UAK-278 · An author adds the one region its fix needs: `uak extend`

- **Type:** feature
- **Priority:** P1
- **Estimate:** 4 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/lib/plan.sh#new:extend_mutate,#new:extend_args,#new:extend_human_path, kit/.uak/bin/uak#new:block:extend-args, kit/.uak/bin/lib/commands.tsv#new:block:cmd-extend, kit/.uak/docs/CLI.md#new:row:extend,#new:row:extend-limit, kit/.uak/tests/test_extend.py, kit/.uak/tests/timings/test_extend.txt
- **Reads:** kit/.uak/bin/lib/claim.sh, kit/.uak/bin/lib/backlog.sh, kit/.uak/bin/lib/done.sh, kit/.uak/bin/lib/review-merge.sh, kit/.uak/bin/lib/tx.sh, kit/.uak/tests/test_plan_amend_overlap.py
- **Test-First:** yes
- **Acceptance:**
  - five times in three days (2026-12-01 to 03) an author found that its fix needed a region its plan did not name (a row of a table, the function that prints a message). Each time it stopped, the human wrote and published an amend and launched the agent again, and twice the agent ran out of context while it waited. The maintainer decided that the author does it. After: `uak extend ID --add ENTRY --why TEXT` adds one entry to the task's Paths when every check below passes. An entry is a region, `PATH#new:NAME`, a row or a file, never a folder. The entry reaches everywhere the Paths are read: the task's record and claim, and the backlog as an amend reaches it (a section appended to `backlog/AMEND.md` that differs from the current one only in its Paths)
  - refused before anything is written, each refusal naming why and the way out (a message to `human` asking for an amend, with the entry and why), with a claim's codes where they mean the same: the caller does not own the task (`not-owner`); the task is not CLAIMED, or its claim was narrowed at a hand-in; another live task holds the entry or a part of it (`overlap`, the claim's own check with what each task holds now, `held_norm`); an OWNERS row gives it to another task (`owned-path`, `check_owners`); the region is not in the base and is not `#new:`; the task already has `Extend-Max` extensions (PROJECT.md of the base, default 3, `0` turns extend off; `extend-limit`)
  - an entry that only a human may change is refused (`human-only`): the project's settings, owners and backlog files, the workflows and the rest of `.github/`, the git hooks, the guard, the smokes, the secret scan, lock files, migrations, a symlink, and a `Generated:` file (it needs no entry). One table in the test runs every path that the gate's scope check sends to a human under either `Merge-Engine` through `extend` (refused) and through the gate (to the human), so the two lists cannot drift
  - it writes the record's `Extended:` (entry, who, when, why; one per extension), one line in the task's worklog and one in DECISIONS.md, and one message to `human` ("ID: Paths extended by NAME: ENTRY · why"). No acceptance, Verify, Tests or other field changes, and changing existing test lines still needs the human's `allow --tests`
  - `done` and the merge gate take the entry as part of the Paths: a change inside it is in scope, a change outside it is refused as before. After the extension, a claim of another task on that entry is refused as an overlap
  - still refused (test): an extension by an identity that is not the owner, of a task in REVIEW, of the project's settings file, of a workflow, of a region another live task holds, and the fourth one with the default
- **Tests:** extend_adds_a_free_region_to_the_owners_paths, extend_is_refused_to_another_identity, extend_is_refused_for_a_region_another_task_holds, extend_is_refused_for_an_owned_path, extend_is_refused_for_a_path_only_a_human_changes, extend_is_refused_past_the_bound, extend_changes_no_acceptance_text, the_gate_takes_the_extended_region, extend_tells_the_human
- **Verify:** `python3 kit/.uak/tests/test_extend.py && python3 kit/.uak/tests/test_plan_amend_overlap.py`
- **Next step:** how `plan_amend_mutate` in kit/.uak/bin/lib/plan.sh writes Paths, Holds and AMEND.md (read it, do not edit: UAK-240 holds it); `check_collisions` in kit/.uak/bin/lib/claim.sh; `check_owners` in kit/.uak/bin/lib/backlog.sh; the `keep[]` list of `rm_gate_scope` in kit/.uak/bin/lib/review-merge.sh. The block of kit/.uak/bin/uak goes right after the line `DONE_TEXT= …`, reads `--add` and `--why`, and leaves only the ID in the arguments

## UAK-279 · The reviewer and `done` see what the author added

- **Type:** improvement
- **Priority:** P1
- **Estimate:** 2 h
- **Depends on:** UAK-278
- **Paths:** kit/.uak/bin/lib/status.sh#print_task,#new:status_extended, kit/.uak/bin/lib/done.sh#done_mutate,#done_region_check, kit/.uak/tests/test_extend_seen.py, kit/.uak/tests/timings/test_extend_seen.txt
- **Reads:** kit/.uak/bin/lib/plan.sh, kit/.uak/tests/test_extend.py
- **Test-First:** yes
- **Acceptance:**
  - after UAK-278 an extension is in the record, but nothing a reviewer reads says so. After: `uak status --task ID` prints `Paths extended by the author: ENTRY (NAME: why); …` while the task lives and after, and the message `done` sends to the reviewer holds the same line, so the review judges the extensions too
  - the `SCOPE?` hint of `done` and the refusal of `done_region_check` (a change outside the task's regions) name `uak extend ID --add PATH#REGION --why "…"` first when that entry would pass its checks (UAK-278's checks, run without writing), else the human's amend, as today
  - a task never extended prints what it prints today, and the cases of the existing status and done tests pass unchanged
- **Tests:** status_shows_paths_extended_by_the_author, the_review_request_names_the_extensions, the_scope_hint_names_extend_when_it_would_pass, an_unextended_task_prints_as_before
- **Verify:** `python3 kit/.uak/tests/test_extend_seen.py`
- **Next step:** `print_task` in kit/.uak/bin/lib/status.sh; the `SCOPE?` line and the review message of `done_mutate`, and the refusal of `done_region_check`, in kit/.uak/bin/lib/done.sh

## UAK-280 · `uak brief ID`: what a fresh agent needs to take a task over

- **Type:** feature
- **Priority:** P2
- **Estimate:** 4 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/brief, kit/.uak/bin/lib/commands.tsv#new:block:cmd-brief, kit/.uak/docs/CLI.md#new:row:brief, kit/.uak/tests/test_brief.py, kit/.uak/tests/timings/test_brief.txt
- **Reads:** kit/.uak/bin/lib/status.sh, kit/.uak/bin/timeline, kit/.uak/bin/red, kit/.uak/bin/lib/memory.sh, kit/.uak/bin/lib/claim.sh, kit/.uak/bin/hook
- **Test-First:** yes
- **Acceptance:**
  - three authors ran out of context in three days (2026-12-01 to 03), and each time the maintainer wrote the successor's brief by hand: what is done, what is left, the worktree, the tip, the pull request, the human steps pending. The pieces exist, spread over `uak status --task ID --full` (acceptance, Paths, Verify, state, owner, worktree, branch, pull request, progress), `--summary` (the last checkpoint), `uak timeline ID` (moves and reviews), `uak recall ID` (lessons) and the session-start digest (read 2026-12-03). After: `uak brief ID` prints, from those and with no reader of claims of its own, a brief another agent starts from: the task and its acceptance; the Paths and their extensions; the state and the owner; the worktree and the branch; the tip and whether the remote has it (from the worktree when it is on this machine, else the remote branch); the pull request and its checks (a bounded forge read, an unread forge said as unread); the last checkpoint's done and next; whether a red is recorded on this machine; each review so far with its verdict and note; the human steps the task waits for (an `allow --tests`, an amend or extension the owner asked a human for, a `MERGE_HUMAN`); and the command that takes the task over (handover, or release of an expired lease)
  - `uak brief ID --for review` prints the reviewer's brief: the tip to review and the base it stands on, the acceptance, Tests and Verify, what to check (scope, extensions, tests only grow), and the commands that start the review and record the verdict, with the SHA filled in
  - it only reads: no claims write, no event, no lease or heartbeat (a case compares the claims branch and the worktree before and after). It never prints a secret, a Read-token, an email address or another contact of a person (a fixture with an author's email and a note shaped like a token shows neither)
  - at most 60 lines; a task that does not exist is refused as `status` refuses it
- **Tests:** a_brief_names_what_is_left_and_where, a_brief_says_an_unpushed_tip, a_brief_for_review_names_the_tip_and_commands, a_brief_reads_only, a_brief_holds_no_contact_or_secret
- **Verify:** `python3 kit/.uak/tests/test_brief.py`
- **Next step:** `print_task` and the summary lines of kit/.uak/bin/lib/status.sh; kit/.uak/bin/timeline; where kit/.uak/bin/red keeps its record (`uak-red/ID.txt` in the git folder). The block of commands.tsv goes right after the `handoff` row

## UAK-281 · When the forge tests the candidate whole, the gate's local smoke runs what the change touches

- **Type:** improvement
- **Priority:** P2
- **Estimate:** 4 h
- **Depends on:** UAK-273, UAK-274, UAK-275, UAK-276, UAK-277, UAK-278, UAK-279, UAK-280, UAK-260, UAK-267
- **Paths:** kit/.uak/bin/lib/review-merge.sh#rm_smoke_scope, kit/.uak/docs/PROTOCOL.md, kit/.uak/docs/CLI.md#row:merge, kit/.uak/tests/test_merge_forge_tests_whole.py, kit/.uak/tests/timings/test_merge_forge_tests_whole.txt
- **Reads:** kit/.uak/bin/lib/tests.sh, kit/.uak/bin/smoke, .uak/bin/smoke, kit/.uak/tests/test_merge_train.py, kit/.uak/tests/test_merge_affected.py, kit/.uak/tests/test_smoke_affected.py
- **Test-First:** yes
- **Acceptance:**
  - this task ships in v7.0 only by the human's word, given after the other tasks of this plan landed; without it, it waits for v7.1 (an approval does not merge it)
  - with `Merge-Engine: ci` the gate runs the whole local smoke (about 40 min on a 6-core machine: kit_lint and every test file) and then the forge runs the same suite on the candidate (about 38 min; 2026-12-01 to 03). After: when the base's PROJECT.md says `Merge-Engine: ci` and has no `Merge-Smoke` line, the local smoke runs the kit's rules (syntax, secrets, kit_lint where the repository has it), only the test files the candidate's change touches as `smoke --affected` chooses them (`tf_affected_select` over the files the candidate changes on its base, with UAK-267's rule for a kit test left by a light install), and each task's Verify. It says in one line which, and that the forge tests the candidate whole before the base moves (`Smoke: affected N of M test files; the forge tests the candidate whole`), in the gate's output and in the record's `Smoke` field
  - when the selector answers "all" (a file every command shares), the local step runs the test files the candidate adds or edits and each task's Verify, and says the forge runs the rest. A product's `smoke-project` runs as today in every case: the kit cannot tell what it covers
  - `Merge-Engine: human` (the forge does not test the candidate) runs the whole local smoke as today; `Merge-Smoke: full` keeps the whole local smoke under `ci`; `Merge-Smoke: affected` keeps today's meaning
  - the safety argument, written in PROTOCOL.md under "The merge train" and held by the test: under `ci` the base moves only to the candidate commit whose required checks are green on the forge (`rm_train_ci`); that commit is the one that lands (the push of the base names it); in this repository the one required check is `ci`, which passes only when the whole matrix ran on the train's branch (tier `full`, UAK-273 keeps it so); the local step is a filter that saves a forge run, never the proof. Nothing lands that the forge did not test whole: a candidate that the local step passed and the forge failed does not land (a case)
  - the cases of test_merge_train.py, test_merge_affected.py and test_smoke_affected.py pass unchanged
- **Tests:** the_ci_engine_runs_only_affected_tests_locally, the_human_engine_runs_the_whole_local_smoke, merge_smoke_full_keeps_the_whole_local_suite, the_gate_says_the_forge_tests_the_rest, an_all_answer_runs_the_added_tests_and_verify, a_candidate_red_on_the_forge_does_not_land
- **Verify:** `python3 kit/.uak/tests/test_merge_forge_tests_whole.py && python3 kit/.uak/tests/test_merge_affected.py`
- **Next step:** `rm_smoke_scope` in kit/.uak/bin/lib/review-merge.sh (it already hands smoke a list through `UAK_SMOKE_TESTS`, and reads `Merge-Smoke`); `tf_affected_select` in kit/.uak/bin/lib/tests.sh takes the folder that holds `.uak/tests` (`kit/` in this repository); the `Merge-Smoke` bullet of kit/.uak/docs/PROTOCOL.md (after UAK-260)

## UAK-282 · Two launchers never hold the subagent lock at once

- **Type:** bug
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/guard#agents_lock, kit/.uak/tests/test_agents_lock_race.py, kit/.uak/tests/timings/test_agents_lock_race.txt
- **Reads:** kit/.uak/tests/test_v57_tools.py, kit/.uak/tests/test_ci_flaky.py
- **Test-First:** yes
- **Acceptance:**
  - on the main branch the case `subagent_cap_holds_under_parallel_launches` failed with "8 allowed, 4 active, cap 4" (run 46928023905, 2026-12-02) and passed when run again; it was listed as a test that fails by chance, and it is not one: eight launches were let in and four reservations were kept, so four launchers wrote without the lock (the author of UAK-244, 2026-12-03, from the log and the code). `agents_lock` breaks a stale lock by reading the holder's pid, finding it gone, and moving the lock away: between the read and the move another launcher can take the lock, and the move takes away a LIVE lock. After the change a launcher can only remove the lock it examined: the removal is one step that fails when the lock is no longer that one (the directory is renamed to a name of its own and looked at again before it is dropped, or the holder's token is compared in the same step), and a launcher that finds the lock changed starts over
  - the test makes the race happen on purpose, not by luck: a holder that exits at a chosen moment and a third launcher that takes the lock between the waiter's read and its move (a hook in the test's environment that the function reads only when set, or a stand-in for `mv` on the PATH of the waiter); on the old code two launchers hold the lock at once and the test is red, on the new code never
  - a stress in the same file: twelve launches at once against a cap of four, twenty rounds: never more reservations kept than launches allowed, never more than four active, and no launch waits longer than the bound the function already has
  - a lock left by a killed launcher (its process gone) is still broken and the next launcher gets in, as today
  - bash 3.2 and Git Bash: no `flock`, no tool the kit does not already require
- **Tests:** a_live_lock_is_never_moved_away, a_dead_holders_lock_is_broken, twelve_launches_keep_the_cap
- **Verify:** `python3 kit/.uak/tests/test_agents_lock_race.py && python3 kit/.uak/tests/test_v57_tools.py`
- **Next step:** `agents_lock` in kit/.uak/bin/guard (the branch that breaks a stale lock, and the comment above it that already tells of "7 launches with cap 4")

## Left for later

- A push of main while a candidate is on the forge drops the candidate ("the base moved") and its 40-minute run is lost, a push of documents included. Whether a candidate may land on a base that only gained documents changes what the gate proves: the human decides. UAK-273 makes such a push cheap, not harmless.
- A reviewer's identity in a detached review checkout (`wt review ID --agent NAME`): `wt` is held by UAK-270, which makes `wt review`. Until then a reviewer prefixes its command, and UAK-275's "No identity" says so. `--harness` and `--model` flags for `wt new` wait for the same reason; the variables do it.
- `extend` for a task in REVIEW or narrowed, and taking an entry out: the human's amend, as today.
- `merge --wait` through the MCP tool `uak_merge`: a tool call has its own bound.
- `land` with a squash: a decision about how the gate merges (v70-stability.md, Left for later).
