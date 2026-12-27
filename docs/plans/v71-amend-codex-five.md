# v7.1 amend: UAK-393, 394, 415, 454 and 461, where the plan met a test of main

Five plans asked for something an existing test forbids. Three change here and leave the test alone; two need one small edit of a test.

## UAK-393 · The machine notes of `uak next` skip `none` inside a chain and never wait on a planted pipe

- **Type:** bug
- **Priority:** P2
- **Estimate:** 2 h
- **Depends on:** -
- **Paths:** kit/.uak/bin/lib/status.sh#machine_notes, kit/.uak/tests/test_machine_notes_edges.py, kit/.uak/tests/timings/test_machine_notes_edges.txt
- **Reads:** kit/.uak/tests/test_next_machine_notes.py, kit/.uak/tests/test_next_kit_check_bounded.py
- **Test-First:** yes
- **Acceptance:**
  - what was seen (read on 2026-12-15; follow-ups I2 and 44, reviews of UAK-258 and UAK-314): `none`, `manual`, `n/a` and `-` count as no tool only as the whole Verify (CLI.md, row `next`); in `none && python3 x` the part `none` is looked up as a command and named missing (`machine_notes`, the parts loop); the claim file `uak-kit-latest.ask` is made with `set -C` (lines 766 and 777), which refuses an existing regular file only: a FIFO at that path blocks the open; no case fails when `set -C` is removed
  - after: those four words are no tool as the first word of any part; the claim is not opened when the path exists and is not a regular file (said once, `next` goes on in under 2 s with no network ask); a case with two writers at once fails on a copy without `set -C`
  - every case of test_next_machine_notes.py and test_next_kit_check_bounded.py passes unchanged
  - (amend 2026-12-22, from the author's questions) the first part is withdrawn: `none`, `manual`, `n/a` and `-` stay no tool only as the WHOLE Verify, as on main (test_next_kit_check_bounded.py, `verify_none_names_no_tool`, holds it and passes unchanged). The case `none_inside_a_chain_is_no_tool` becomes `none_inside_a_chain_is_named_as_on_main`. The FIFO and the two writers stay as written
- **Tests:** none_inside_a_chain_is_named_as_on_main, a_fifo_claim_never_blocks_next, two_writers_make_one_claim
- **Verify:** `python3 kit/.uak/tests/test_machine_notes_edges.py && python3 kit/.uak/tests/test_next_machine_notes.py`
- **Next step:** the parts loop of `machine_notes tools` and the `( set -C; …)` lines of `machine_notes kit`

## UAK-394 · The integrate hint lists only the commit that merged the task

- **Type:** bug
- **Priority:** P2
- **Estimate:** 1 h
- **Depends on:** -
- **Paths:** kit/.uak/bin/lib/done.sh#integrate_mutate, kit/.uak/tests/test_integrate_hint_first_parent.py, kit/.uak/tests/timings/test_integrate_hint_first_parent.txt, kit/.uak/tests/test_integrate_outside_truth.py
- **Reads:** kit/.uak/tests/test_integrate_outside_truth.py
- **Test-First:** yes
- **Acceptance:**
  - what was seen (read on 2026-12-15; follow-up 33, review of UAK-260): the hint "uak integrate ID --integrated COMMIT … (git log --oneline BASE -- FILE lists it after a git fetch)" (done.sh line 399) lists, for a task merged with a merge commit, every commit of the task's branch that touched the file as well as the merge
  - after: the hint says `git log --oneline --first-parent BASE -- FILE`, which lists the merge (and a squash) only; a case with a merge commit runs the printed command in its fixture and finds the merge first and no commit of the branch
  - other words of the line unchanged
  - (amend 2026-12-22, from the author's questions) test_integrate_outside_truth.py holds the old words of the hint and runs the old command, so it joins the Paths for exactly two insertions of ` --first-parent` (the text `approved` and the `log` call after it); every check stays. That edit needs the human's `uak allow UAK-394 --tests`: it is not given by this amend
- **Tests:** the_hint_lists_the_merge_only
- **Verify:** `python3 kit/.uak/tests/test_integrate_hint_first_parent.py`
- **Next step:** the `Changed again: uak integrate` printf of `integrate_mutate`

## UAK-415 · A Codex session that sets only CODEX_CI is recorded as Codex in the four places that tell the harness, and the black box keeps a harness name's digits

- **Type:** bug
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/bb#harness, kit/.uak/bin/hook#new:block:harness-env, kit/.uak/bin/lib/ledger.sh#ledger_end, kit/.uak/bin/lib/ledger_py.py#_harness, kit/.uak/tests/test_codex_ci_harness.py, kit/.uak/tests/timings/test_codex_ci_harness.txt, kit/.uak/tests/test_codex_identity_measure.py
- **Reads:** kit/.uak/tests/test_codex_identity_measure.py, scripts/codex_proof_steps/measure.py
- **Test-First:** yes
- **Acceptance:**
  - what was seen (follow-up 117; read on main 0349420e1 on 2026-12-15): `grep -rn CODEX_CI kit/ scripts/` outside tests finds only measure.py's list of probed names; the four places that tell Codex (bb line 43, hook line 952, ledger.sh line 33, ledger_py.py line 18) read `CODEX_SESSION_ID`, `CODEX_VERSION`, `CODEX_SANDBOX`, `CODEX_THREAD_ID` and `CODEX_HOME` only. UAK-332's reviewer saw the Mac's Codex give a hook only `CODEX_CI`, and a session with a model whose name does not start with `gpt` is then not recognised at the hook
  - after: `CODEX_CI` set alone makes each of the four say codex; `CLAUDECODE` still comes first in each; the hook's lines move into one block, `harness-env`, unchanged otherwise
  - what was seen (joined from UAK-396; read on 2026-12-15; follow-ups 27 and 31, reviews of UAK-275): `harness` of kit/.uak/bin/bb reads the kept file through `tr -cd 'a-z-'` (bb line 48), so digits and dots of the name are lost, while ledger.sh keeps `A-Za-z0-9._-` (line 38)
  - after: bb keeps the same characters as ledger.sh
  - what must not change: every case of test_codex_identity_measure.py and test_command_ledger.py
  - (amend 2026-12-22, from the author's questions) (1) the hook's existing lines do not move: the block `harness-env` holds only the new check, placed before them, and leaves `CLAUDECODE` and a set `UAK_HARNESS` first. (2) test_codex_identity_measure.py joins the Paths for one word: `CODEX_CI` in `MARKERS`, so that its fixtures start clean when the suite runs inside Codex; no check changes. That edit needs the human's `uak allow UAK-415 --tests`: it is not given by this amend
- **Tests:** codex_ci_alone_is_codex_in_bb_hook_and_ledger, claudecode_still_wins, bb_keeps_the_digits_of_a_harness
- **Verify:** `python3 kit/.uak/tests/test_codex_ci_harness.py && python3 kit/.uak/tests/test_codex_identity_measure.py`
- **Next step:** the `elif [ -n "${CODEX_SESSION_ID:-}…` line of `harness` in kit/.uak/bin/bb; the same line in the other three; the `uak-harness` line of bb's `harness`

## UAK-454 · A review offer that lapsed goes only to agents seen recently, and to all when none is

- **Type:** bug
- **Priority:** P2
- **Estimate:** 2 h
- **Depends on:** -
- **Paths:** kit/.uak/bin/lib/messages.sh#msg_reoffer_reviews, kit/.uak/tests/test_reoffer_live_agents.py, kit/.uak/tests/timings/test_reoffer_live_agents.txt
- **Reads:** kit/.uak/bin/lib/messages.sh#msg_pick_reviewer,#msg_seen_all
- **Test-First:** yes
- **Acceptance:**
  - what was seen (2026-12-16, main 2f26f717b): the re-offer picks through `msg_pick_reviewer`, which keeps any agent seen in the last 3 h (`if (age > 10800) continue`, messages.sh:168) and prefers online ones; with nobody online it picks one seen up to 3 h ago. In the largest project a re-review went at 22:32 and 22:52 to agents that never started, and was approved at 23:32
  - after: a re-offer (not the first offer of a hand-in) picks only among agents seen within `Review-Offer-Seconds`; when none is, it goes to `all` at once with the reason "no agent seen in N min"
  - the test: a lapsed offer with one agent seen 2 min ago goes to it; with the only other agent seen 40 min ago it goes to all
  - (amend 2026-12-22, from the author's questions) "seen recently" for a re-offer is within two and a half times `Review-Offer-Seconds` (2,250 s by default), not once: test_v51.py `review_offers_move_on` has live agents seen 906 s and 2,205 s before a re-offer and passes unchanged. The case with an agent seen 40 min ago (2,400 s) still goes to all; one more case at each side of the limit
- **Tests:** a_reoffer_goes_to_a_live_agent, no_live_agent_means_all
- **Verify:** `python3 kit/.uak/tests/test_reoffer_live_agents.py`
- **Next step:** the `reviewer=$(msg_pick_reviewer …)` line in `msg_reoffer_reviews`

## UAK-461 · `plan --check` and lint say when a Paths entry is a shared file with no OWNERS row, before the claim refuses it

- **Type:** bug
- **Priority:** P1
- **Estimate:** 2 h
- **Depends on:** -
- **Paths:** kit/.uak/bin/lib/lint.sh#lint_paths_hint, kit/.uak/tests/test_lint_shared_owners.py, kit/.uak/tests/timings/test_lint_shared_owners.txt
- **Reads:** kit/.uak/bin/lib/config.sh, kit/.uak/bin/lib/backlog.sh#check_owners
- **Test-First:** yes
- **Acceptance:**
  - what was seen (2026-12-16, main 2f26f717b): the claim refuses "Shared resource without an owner in OWNERS.md: web/package-lock.json" (one project's skeleton task could not be claimed), while `uak lint` and `plan --check` pass the same plan; v71.md lists it under "Left out" (no part made a task). Shared files were 12 of 57 gate refusals in eight projects
  - after: lint and `plan --check` print `LINT WARNING: ID holds PATH, a shared resource (lock file, workflow, migration) with no OWNERS row: the claim will refuse it; add the row (PATH | ID) to .uak/OWNERS.md`, for each Paths entry that matches `UAK_SHARED_RES` of lib/config.sh and has no OWNERS row; a warning only
  - the test: a task with `web/package-lock.json` and no row warns; with the row it does not; a plain source file never warns
  - (amend 2026-12-22, from the author's questions) the warning shows exactly where the claim would refuse: the same list of names as `check_owners` in lib/backlog.sh (one list, used by both, or a test that compares them), not the wider `UAK_SHARED_RES`. A path that the claim accepts never warns: the existing case `a_clean_plan_prints_nothing_new` passes unchanged
- **Tests:** a_shared_file_without_owner_warns, an_owners_row_silences_it, plain_files_never_warn
- **Verify:** `python3 kit/.uak/tests/test_lint_shared_owners.py`
- **Next step:** `lint_paths_hint` in kit/.uak/bin/lib/lint.sh, which already walks each task's Paths

