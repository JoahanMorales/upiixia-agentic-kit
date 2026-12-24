# worklog/WL-1797976466-codex-mac-UAK-427-hack.iHx9eA.md · UAK-427

## Live summary
- Done: Pushed cb2e0ee86 on codex/uak-427. RED_OK before implementation on 857fa314c. test_setup_server_helpers 2/2 in 0.33 s, test_setup_wizard 17/17, test_dashboard_profiles 14/14 passed.
- Decision: Close the listener when the thread never started and use the patient 30-second request bound. Stop waiting for a dead thread in wait_until_it_answers, reserved via extend.
- Why: The old cleanup blocked forever. With only cleanup fixed the normal startup loop still exceeded 15 s, so test the unchanged default wait.
- Failing: No focused failures. CI timings are provisional until measured.
- Commands: python3 kit/.uak/tests/test_setup_server_helpers.py and Verify, regions, kit_lint, staged secret scan and push hooks passed.
- Next: Serial smoke PID 23700 waits behind PID 16152. Check author-427-cb2e0ee86-isolated logs. Open a draft only when green, check CI timings, submit evidence and ask Fable for review.

## History
- 1797976466 | CLAIMED | codex-mac | claim; next: Reproduce the reported behavior with the planned tests and record the red result before the fix.; lessons shown #15,#13,#12 | Harness: codex | Model: gpt-6.3-astra
- 1797977192 | CLAIMED | codex-mac | Paths extended: +kit/.uak/tests/test_dashboard_profiles.py#wait_until_it_answers · why: The patient startup loop waits 30 seconds before it calls __exit__ even when the thread is already dead. Stop that wait for a dead thread so the real default path reports GET / in under five seconds. | Harness: codex | Model: gpt-6.3-astra
- 1797977783 | CLAIMED | codex-mac | checkpoint; next: Serial smoke PID 23700 waits behind PID 16152. Check author-427-cb2e0ee86-isolated logs. Open a draft only when green, check CI timings, submit evidence and ask Fable for review. | Harness: codex | Model: gpt-6.3-astra
- 1797987143 | CLAIMED | codex-mac | heartbeat; lease until 1798001543 | Harness: codex | Model: gpt-6.3-astra
- 1798005817 | CLAIMED | codex-mac | heartbeat; lease until 1798020217 | Harness: codex | Model: gpt-6.3-astra
- 1798048637 | CLAIMED | codex-mac | heartbeat; lease until 1798063037 | Harness: codex | Model: gpt-6.3-astra
- 1798059227 | CLAIMED | codex-mac | heartbeat; lease until 1798073627 | Harness: codex | Model: gpt-6.3-astra
- 1798093118 | CLAIMED | codex-mac | heartbeat; lease until 1798107518 | Harness: codex | Model: gpt-6.3-astra
- 1798104223 | CLAIMED | codex-mac | heartbeat; lease until 1798118623 | Harness: codex | Model: gpt-6.3-astra
