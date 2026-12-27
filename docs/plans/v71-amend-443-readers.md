# v7.1 amend: UAK-443, its own readers and its sentences

Why: with only the two writers in Paths, `bb show`, `bb export` and `tokens --team` would lose every new row, the programs would name the wrong branch, and thirteen tests read the published rows from the old one. `bb` and `tokens` are whole files because their headers and the publish message of `tokens` are outside any function; no other live claim holds them.

## UAK-443 · The black box, the ledger rows and the token rows go to a branch of their own, so they never move the claims branch

- **Type:** feature
- **Priority:** P1
- **Estimate:** 4 h
- **Depends on:** UAK-352 (it changes `bb#publish` and `tokens#publish_rows` first: the signer identity)
- **Paths:** kit/.uak/bin/bb, kit/.uak/bin/tokens, kit/.uak/docs/BLACKBOX.md, kit/.uak/docs/CLI.md#new:row:claims-box, kit/.uak/tests/test_bb_flush_no_hooks.py, kit/.uak/tests/test_blackbox_wording_install.py, kit/.uak/tests/test_command_ledger.py, kit/.uak/tests/test_hook_session_start_clones.py, kit/.uak/tests/test_hooks_not_loaded.py, kit/.uak/tests/test_tokens_coverage.py, kit/.uak/tests/test_tokens_pause_said.py, kit/.uak/tests/test_tokens_switch.py, kit/.uak/tests/test_v41.py, kit/.uak/tests/test_v42.py, kit/.uak/tests/test_v5.py, kit/.uak/tests/test_claims_signer_identity.py, kit/.uak/tests/test_tokens_elsewhere.py, kit/.uak/tests/test_box_branch_writers.py, kit/.uak/tests/timings/test_box_branch_writers.txt
- **Reads:** kit/.uak/bin/lib/tx.sh#fresh_state, kit/.uak/bin/hook#bb_flush_job
- **Test-First:** yes
- **Acceptance:**
  - what was seen (2026-12-16, main 2f26f717b): bb pushes `blackbox/DAY-MACHINE.md` and `metrics/DAY-MACHINE.tsv` with its own `git push -q origin HEAD:refs/heads/claims` (bb:133), and tokens pushes `tokens/MACHINE.md` the same way (tokens:283). In the largest project's claims history: 142 `blackbox` commits and 17 `tokens` commits of 1,309, 159 pushes that moved the ref every claim, hand-in and verdict had to win
  - after: both publish to the branch `claims-box` (same paths, same files, one file per machine and day as today), created as an orphan when missing; a push to it retries as it does today; nothing they write goes to `claims` any more
  - a machine that cannot push to `claims-box` (a protected or refused ref) says so in the same words as today's failed publish, naming the branch
  - the CLI table gets a row `claims-box`: what lives there and that it is never needed to coordinate
  - the test publishes black-box lines and token rows from two clones to a local bare remote: `git log origin/claims` gains no commit; `origin/claims-box` holds both machines' files; a second publish of the same day replaces its file as before
  - after, the two readers nobody else covers: `bb show` and `bb export` (`all_lines`) and `tokens --team` (`team_rows`) read `claims` and `claims-box`; a machine with a token file on both counts once, the newer by its `updated` stamp; a missing `claims-box` is no error
  - after, the sentences of `bb` and `tokens`, their header comments and BLACKBOX.md name `claims-box`
  - after, a remote with no branch at all gets no publish: the lines stay pending and the token publish says that the remote has no branch yet. Why: the first branch pushed to an empty GitHub repository becomes its default, and the setup page only recognises `claims` in that place. Seen on 41c9027f5: `bb add` against an empty bare remote leaves `claims-box` as its only branch (main leaves `claims`)
  - the thirteen existing tests in Paths change only the name of the branch they read (`claims` to `claims-box`; `claims_files` of test_tokens_switch.py reads both); the setup of test_blackbox_wording_install.py also pushes an empty commit to `main` before it installs, because a remote with no branch gets no publish; no assertion changes or is removed
  - not here: the pre-push refusal of an agent's push to `claims-box` (UAK-339 holds that file now; its follow-up adds it before the release); install.sh (closing text) and docs/GUIDE.md still say the claims branch; UAK-471 changes them before the release
- **Tests:** the_black_box_goes_to_claims_box, token_rows_go_to_claims_box, claims_gains_no_commit, a_missing_box_branch_is_created, show_and_team_read_both_branches, an_empty_remote_gets_no_branch
- **Verify:** `python3 kit/.uak/tests/test_box_branch_writers.py`
- **Next step:** `publish` in kit/.uak/bin/bb, the fetch and push of `refs/heads/claims`
