# worklog/WL-1797981427-codex-mac-UAK-463-hack.YYlHRC.md · UAK-463

## Live summary
- Done: Pushed f2d6b0ddb. RED_OK, Verify 2/2 in 8.47 s, targeted land, freeze and worktree tests, lint, all three regions and hooks passed.
- Decision: Extended integrate_human_only and coord_allow_mutate. Check names without writing a role before the forge call and before generic identity validation.
- Why: The land probe used to reach readiness with Name, and a bracketed signer without an agent got only a generic error. Both now explain the placeholder.
- Failing: None. Old pending schedules were archived before any test ran. CI timing provisional.
- Commands: test_human_placeholder.py, test_land.py --case land_is_refused_to_an_agent, test_freeze_move.py --case only_a_human_moves_it, test_v51.py --case worktree_env_is_not_a_human and kit_lint.py
- Next: Serial package queue PID 28917 behind 23700. Check isolated log before drafting. Measure both CI timings, then submit to joahanmorales-11 when green.

## History
- 1797981427 | CLAIMED | codex-mac | claim; next: Read the current criteria, cover them with focused tests, then verify the package in the serial Mac queue.; lessons shown #221,#220,#195,#15,#13,#12 | Harness: codex | Model: gpt-6.3-astra
- 1797981953 | CLAIMED | codex-mac | Paths extended: +kit/.uak/bin/lib/done.sh#integrate_human_only · why: land checks the human before calling the forge but records the result through integrate later. Reject placeholders at the first check so a merge cannot precede a refusal to record it. | Harness: codex | Model: gpt-6.3-astra
- 1797982267 | CLAIMED | codex-mac | checkpoint; next: Serial package queue PID 45455 waits for 23700. Check the isolated log before opening a draft. Measure both CI timings when green, then submit to joahanmorales-11. | Harness: codex | Model: gpt-6.3-astra
- 1797982344 | CLAIMED | codex-mac | Paths extended: +kit/.uak/bin/uak-coordination#coord_allow_mutate · why: allow must show the same placeholder guidance for an angle-bracket name with or without an agent identity. Its argument preflight runs before generic identity validation. | Harness: codex | Model: gpt-6.3-astra
- 1797982493 | CLAIMED | codex-mac | checkpoint; next: Serial package queue PID 28917 behind 23700. Check isolated log before drafting. Measure both CI timings, then submit to joahanmorales-11 when green. | Harness: codex | Model: gpt-6.3-astra
- 1797991926 | CLAIMED | codex-mac | heartbeat; lease until 1798006326 | Harness: codex | Model: gpt-6.3-astra
- 1798010812 | CLAIMED | codex-mac | heartbeat; lease until 1798025212 | Harness: codex | Model: gpt-6.3-astra
- 1798066949 | CLAIMED | codex-mac | heartbeat; lease until 1798081349 | Harness: codex | Model: gpt-6.3-astra
- 1798093200 | CLAIMED | codex-mac | heartbeat; lease until 1798107600 | Harness: codex | Model: gpt-6.3-astra
- 1798104303 | CLAIMED | codex-mac | heartbeat; lease until 1798118703 | Harness: codex | Model: gpt-6.3-astra
