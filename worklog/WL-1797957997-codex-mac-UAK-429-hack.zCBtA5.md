# worklog/WL-1797957997-codex-mac-UAK-429-hack.zCBtA5.md · UAK-429

## Live summary
- Done: Pushed afdb36cad. Both cases passed for empty locks aged 15, 29 and 31 seconds. Mutation to zero took both young locks and failed the first case. Mutation to 60 waited at 31 seconds and failed the second case. Both mutations exited 1 in disposable copies.
- Decision: Freeze the clock while exercising the actual rc_lock, rc_held and rc_unlock with real temporary directories.
- Why: A wall-clock tick at 29 seconds could otherwise change the expected behavior during a slow run.
- Failing: No focused failures. Timing estimates need CI.
- Commands: python3 kit/.uak/tests/test_cache_empty_lock_age.py and python3 scripts/kit_lint.py. Staged and push hooks passed.
- Next: Serial PID 80504 waits for UAK-470 and Fable proofs. Check author-429-afdb36cad-isolated records. Open a draft after green and verify CI before sending to Fable.

## History
- 1797957997 | CLAIMED | codex-mac | claim; next: Pin the empty read-cache lock boundary at 15, 29 and 31 seconds and check mutations in disposable copies.; lessons shown #15,#13,#12 | Harness: codex | Model: gpt-6.3-astra
- 1797963466 | CLAIMED | codex-mac | checkpoint; next: Serial PID 80504 waits for UAK-470 and Fable proofs. Check author-429-afdb36cad-isolated records. Open a draft after green and verify CI before sending to Fable. | Harness: codex | Model: gpt-6.3-astra
- 1797972627 | CLAIMED | codex-mac | heartbeat; lease until 1797987027 | Harness: codex | Model: gpt-6.3-astra
- 1797981685 | CLAIMED | codex-mac | heartbeat; lease until 1797996085 | Harness: codex | Model: gpt-6.3-astra
- 1797991025 | CLAIMED | codex-mac | heartbeat; lease until 1798005425 | Harness: codex | Model: gpt-6.3-astra
- 1798009397 | CLAIMED | codex-mac | heartbeat; lease until 1798023797 | Harness: codex | Model: gpt-6.3-astra
- 1798052784 | CLAIMED | codex-mac | heartbeat; lease until 1798067184 | Harness: codex | Model: gpt-6.3-astra
- 1798064583 | CLAIMED | codex-mac | heartbeat; lease until 1798078983 | Harness: codex | Model: gpt-6.3-astra
- 1798091189 | CLAIMED | codex-mac | heartbeat; lease until 1798105589 | Harness: codex | Model: gpt-6.3-astra
- 1798104169 | CLAIMED | codex-mac | heartbeat; lease until 1798118569 | Harness: codex | Model: gpt-6.3-astra
