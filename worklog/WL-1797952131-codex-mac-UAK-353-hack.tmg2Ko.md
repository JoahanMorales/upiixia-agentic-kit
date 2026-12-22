# worklog/WL-1797952131-codex-mac-UAK-353-hack.tmg2Ko.md · UAK-353

## Live summary
- Done: Pushed 0f6f3432a on codex/uak-353. Recorded RED_OK before implementing the Cursor-only doctor warning, always-on agent rule and documented setting. Verify passed 3/3, two doctor regressions and kit_lint passed.
- Decision: Scope attribution advice to local agents, distinguish editor and CLI settings and leave the guard and hooks unchanged.
- Why: The official Git documentation and support distinguish local from hosted agent attribution. The kit only detects the .cursor directory.
- Failing: No focused failures. CI timings remain estimates until measured.
- Commands: python3 kit/.uak/tests/test_cursor_attribution.py and python3 scripts/kit_lint.py. Checked regions, staged secret scan and push hooks.
- Next: Queued full package-only smoke after UAK-435, PID 98906, logs author-353-0f6f3432a-isolated. Check status before starting anything. Open draft after green, measure CI, then request Fable review.

## History
- 1797952131 | CLAIMED | codex-mac | claim; next: Check the official Cursor documentation and reproduce the missing doctor warning.; lessons shown #141,#124,#123,#27,#24,#23,#15,#13,#12 | Harness: codex | Model: gpt-6.3-astra
- 1797952626 | CLAIMED | codex-mac | checkpoint; next: Queued full package-only smoke after UAK-435, PID 98906, logs author-353-0f6f3432a-isolated. Check status before starting anything. Open draft after green, measure CI, then request Fable review. | Harness: codex | Model: gpt-6.3-astra
- 1797963120 | CLAIMED | codex-mac | heartbeat; lease until 1797977520 | Harness: codex | Model: gpt-6.3-astra
- 1797972596 | CLAIMED | codex-mac | heartbeat; lease until 1797986996 | Harness: codex | Model: gpt-6.3-astra
