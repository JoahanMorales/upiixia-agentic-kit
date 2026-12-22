# worklog/WL-1797926707-codex-mac-UAK-435-hack.BdFZtq.md · UAK-435

## Live summary
- Done: Package smoke at 2e7c56414 reached test_read_cache.py with 17 passing cases and one time limit failure. Focused rerun passed on the same SHA. Fable notified via #1863.
- Decision: Queue a full rerun with the same suite, fixture isolation and a smaller concurrent workload. Keep all logs.
- Why: The lock cleared and the cache updated. Only the elapsed time exceeded the local assertion. This task changes agent instructions, not the cache.
- Failing: a_dead_lock_does_not_stall_a_put: 4.7 s vs <4 s in the suite, then 2.0 s in isolation.
- Commands: python3 .uak/tests/test_read_cache.py --case a_dead_lock_does_not_stall_a_put, then bash .uak/bin/smoke --package-only --jobs 1
- Next: Monitor PID 5604 after UAK-363 and UAK-397 finish. Logs author-435-2e7c56414-isolated-retry3-isolated. Open a draft only when the full suite passes.

## History
- 1797926707 | CLAIMED | codex-mac | claim; next: step 4 of kit/.claude/agents/uak-reviewer.md; lessons shown #127,#15,#13,#12 | Harness: codex | Model: gpt-6.3-astra
- 1797928918 | CLAIMED | codex-mac | checkpoint; next: Check author-435-2e7c56414.log and exit status. Once green, open the draft PR, check CI timings, submit evidence and ask Fable to review. | Harness: codex | Model: gpt-6.3-astra
- 1797938659 | CLAIMED | codex-mac | heartbeat; lease until 1797953059 | Harness: codex | Model: gpt-6.3-astra
- 1797947693 | CLAIMED | codex-mac | heartbeat; lease until 1797962093 | Harness: codex | Model: gpt-6.3-astra
- 1797953887 | CLAIMED | codex-mac | checkpoint; next: Monitor PID 5604 after UAK-363 and UAK-397 finish. Logs author-435-2e7c56414-isolated-retry3-isolated. Open a draft only when the full suite passes. | Harness: codex | Model: gpt-6.3-astra
- 1797963104 | CLAIMED | codex-mac | heartbeat; lease until 1797977504 | Harness: codex | Model: gpt-6.3-astra
- 1797972585 | CLAIMED | codex-mac | heartbeat; lease until 1797986985 | Harness: codex | Model: gpt-6.3-astra
- 1797981672 | CLAIMED | codex-mac | heartbeat; lease until 1797996072 | Harness: codex | Model: gpt-6.3-astra
