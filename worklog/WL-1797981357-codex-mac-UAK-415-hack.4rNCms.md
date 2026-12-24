# worklog/WL-1797981357-codex-mac-UAK-415-hack.4rNCms.md · UAK-415

## Live summary
- Done: Local commit 06fc405ec. RED_OK, 3 new cases, 8 identity and 12 ledger cases passed with isolated markers. Lint, regions and hooks passed.
- Decision: Only the added hook check fits the reserved new block. Fable notified in #2018 about both scope issues.
- Why: Moving existing hook lines into a new block fails region validation. CODEX_CI is inherited by a legacy empty-environment fixture.
- Failing: test_codex_identity_measure.py the_four_places_answer_alike fails in the live Codex shell and passes with CODEX_CI unset. The new tests exercise that marker explicitly.
- Commands: test_codex_ci_harness.py, test_codex_identity_measure.py and test_command_ledger.py with env -u CODEX_CI, kit_lint.py and regions.py check
- Next: Await hook scope and authorization for the existing fixture. Group the full detection logic, isolate the fixture, verify with the normal shell, then publish and queue the package.

## History
- 1797981357 | CLAIMED | codex-mac | claim; next: Read the current criteria, cover them with focused tests, then verify the package in the serial Mac queue.; lessons shown #15,#13,#12 | Harness: codex | Model: gpt-6.3-astra
- 1797982106 | CLAIMED | codex-mac | checkpoint; next: Await hook scope and authorization for the existing fixture. Group the full detection logic, isolate the fixture, verify with the normal shell, then publish and queue the package. | Harness: codex | Model: gpt-6.3-astra
- 1797991137 | CLAIMED | codex-mac | heartbeat; lease until 1798005537 | Harness: codex | Model: gpt-6.3-astra
- 1798009448 | CLAIMED | codex-mac | heartbeat; lease until 1798023848 | Harness: codex | Model: gpt-6.3-astra
- 1798054348 | CLAIMED | codex-mac | heartbeat; lease until 1798068748 | Harness: codex | Model: gpt-6.3-astra
- 1798091138 | CLAIMED | codex-mac | heartbeat; lease until 1798105538 | Harness: codex | Model: gpt-6.3-astra
