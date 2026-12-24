# worklog/WL-1797976415-codex-mac-UAK-357-hack.qLgScp.md · UAK-357

## Live summary
- Done: Pushed 17a75ccf9 on codex/uak-357. RED_OK before implementation on 857fa314c. test_plan_estimate_line 2/2 and unchanged test_plan_check 31/31 passed.
- Decision: Estimate ends at its own line, including before Test-First, Freeze-Allowed, Recipe or unknown fields.
- Why: The previous parser appended unrecognized fields and silently lost estimated hours.
- Failing: No focused failures. CI timings are provisional until measured.
- Commands: python3 kit/.uak/tests/test_plan_estimate_line.py and Verify, regions, kit_lint, staged secret scan and push hooks passed.
- Next: Serial smoke PID 23700 waits behind PID 16152. Check author-357-17a75ccf9-isolated logs. Open a draft only when green, check CI timings, submit evidence and ask Fable for review.

## History
- 1797976415 | CLAIMED | codex-mac | claim; next: Reproduce the reported behavior with the planned tests and record the red result before the fix.; lessons shown #80,#45,#39,#15,#13,#12 | Harness: codex | Model: gpt-6.3-astra
- 1797977750 | CLAIMED | codex-mac | checkpoint; next: Serial smoke PID 23700 waits behind PID 16152. Check author-357-17a75ccf9-isolated logs. Open a draft only when green, check CI timings, submit evidence and ask Fable for review. | Harness: codex | Model: gpt-6.3-astra
- 1797987123 | CLAIMED | codex-mac | heartbeat; lease until 1798001523 | Harness: codex | Model: gpt-6.3-astra
- 1798005793 | CLAIMED | codex-mac | heartbeat; lease until 1798020193 | Harness: codex | Model: gpt-6.3-astra
- 1798046946 | CLAIMED | codex-mac | heartbeat; lease until 1798061346 | Harness: codex | Model: gpt-6.3-astra
- 1798059202 | CLAIMED | codex-mac | heartbeat; lease until 1798073602 | Harness: codex | Model: gpt-6.3-astra
- 1798092824 | CLAIMED | codex-mac | heartbeat; lease until 1798107224 | Harness: codex | Model: gpt-6.3-astra
- 1798104202 | CLAIMED | codex-mac | heartbeat; lease until 1798118602 | Harness: codex | Model: gpt-6.3-astra
