# v7.1 amend: UAK-460 names the gate's functions it changes

Why: The listed files are put in the gate's candidate only while the smoke or a Verify runs, their text is hidden from every log and reason, and the two project templates say how to name them. They are copies, never links: a Verify of somebody's branch must not be able to write the person's own file.

## UAK-460 · The gate's candidate gets the git-ignored files the project lists, and a missing tool is said as the gate machine's, not as red code

- **Type:** feature
- **Priority:** P1
- **Estimate:** 4 h
- **Depends on:** UAK-457 (both change `rm_gate_log`: the shorter first)
- **Paths:** kit/.uak/bin/lib/review-merge.sh#rm_gate_env,#rm_gate_log, kit/.uak/templates/PROJECT.marathon.md, kit/.uak/tests/test_gate_files_and_env.py, kit/.uak/tests/timings/test_gate_files_and_env.txt, kit/.uak/bin/lib/review-merge.sh#new:rm_gate_files,#new:rm_gate_files_out,#new:rm_gate_hide,#new:rm_env_reason,#rm_run_smoke,#rm_run_verify,#rm_verify_missing,#rm_prepare_candidate,#rm_human_hint,#rm_train_local,#rm_train_job, kit/.uak/templates/PROJECT.sprint.md, kit/.uak/templates/PROJECT.adopt.md
- **Reads:** kit/.uak/bin/wt#wt_link_env, kit/.uak/bin/lib/review-merge.sh#rm_gate_node,#rm_prepare_candidate
- **Test-First:** yes
- **Acceptance:** what was seen (2026-12-16, main 2f26f717b): `rm_gate_env` puts a virtualenv first on PATH and picks a port (review-merge.sh:1369-1392); no git-ignored file reaches the candidate (`grep -n '\.env' kit/.uak/bin/lib/review-merge.sh` finds only a comment), while `wt new` links `.env`, `web/.env` and `app/.env` into each worktree (wt:100-108). Agents' notes in three projects: an Android task's Verify needs `local.properties` ("SDK location not found" in the candidate), a project's tool lives under a Homebrew PATH, a Vitest needs another Node; 12 "smoke red" and 8 "Verify red" of 57 gate refusals in eight projects, several of them this, after: `Gate-Files:` in the read project file (comma-separated paths, default `-`) names git-ignored files the gate COPIES from the owner's worktree (else the main checkout) into the candidate, on every system, so that a Verify of somebody's branch cannot write the person's own file; a path that is tracked, absent or outside the checkout is skipped with one line in the gate log, a smoke or Verify failure whose log line says `command not found`, `: not found`, `SDK location not found` or `is not recognized` starts its reason with `ENV:` and says "the gate's machine lacks it; the owner runs uak merge ID on a machine that has it, or add the file to Gate-Files"; other reds are unchanged, the marathon and sprint templates carry `Gate-Files: -` with a comment (the sprint one is held by UAK-446; this task edits the marathon one and says so in the hand-in), this task touches the gate's library: the merge goes to the human, the test: a Verify that reads a git-ignored `local.properties` fails in the candidate without `Gate-Files` with an `ENV:` reason, and passes with it; a tracked path in Gate-Files is skipped and said
- **Tests:** gate_files_reach_the_candidate, a_missing_tool_is_an_env_reason, tracked_or_absent_files_are_skipped
- **Verify:** `python3 kit/.uak/tests/test_gate_files_and_env.py`
- **Next step:** `rm_gate_env` in kit/.uak/bin/lib/review-merge.sh, after the virtualenv loop
