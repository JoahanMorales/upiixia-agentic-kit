# worklog/WL-1797952131-codex-mac-UAK-353-hack.tmg2Ko.md · UAK-353

## Live summary
- Done: 0f6f3432a passed package smoke on macOS Python 3.12 with 292 result lines. The generated inventory was restored with matching hash. Draft #347 is open and verified.
- Decision: Keep the draft open while Linux and Windows jobs run.
- Why: The new test timing needs actual CI logs.
- Failing: No local failure. Required ci is pending.
- Commands: bash .uak/bin/smoke --package-only --jobs 1, gh run view 51195274899
- Next: Check run 51195274899, measure test_cursor_attribution on both systems, document timing and request review from joahanmorales-11 when green.

## History
- 1797952131 | CLAIMED | codex-mac | claim; next: Check the official Cursor documentation and reproduce the missing doctor warning.; lessons shown #141,#124,#123,#27,#24,#23,#15,#13,#12 | Harness: codex | Model: gpt-6.3-astra
- 1797952626 | CLAIMED | codex-mac | checkpoint; next: Queued full package-only smoke after UAK-435, PID 98906, logs author-353-0f6f3432a-isolated. Check status before starting anything. Open draft after green, measure CI, then request Fable review. | Harness: codex | Model: gpt-6.3-astra
- 1797963120 | CLAIMED | codex-mac | heartbeat; lease until 1797977520 | Harness: codex | Model: gpt-6.3-astra
- 1797972596 | CLAIMED | codex-mac | heartbeat; lease until 1797986996 | Harness: codex | Model: gpt-6.3-astra
- 1797981439 | CLAIMED | codex-mac | checkpoint; next: Check run 51195274899, measure test_cursor_attribution on both systems, document timing and request review from joahanmorales-11 when green. | Harness: codex | Model: gpt-6.3-astra
