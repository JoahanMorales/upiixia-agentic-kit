# worklog/WL-1797952107-codex-mac-UAK-461-hack.sjdZSF.md · UAK-461

## Live summary
- Done: Pushed d7784c649 on codex/uak-461. RED_OK on missing owner warning. Verify passed 3/3, map and plan regressions passed 3/3, kit lint passed.
- Decision: Run the shared path warning in lint and plan --check before a code map exists. Use UAK_SHARED_RES, normalized paths and the existing owner overlap logic.
- Why: Missing ownership was previously reported only at claim. The shared list and claim patterns differ. Fable notified in #1857.
- Failing: No focused failures. Windows seconds are provisional pending CI.
- Commands: python3 kit/.uak/tests/test_lint_shared_owners.py and python3 scripts/kit_lint.py. Checked regions, staged secret scan and push hooks.
- Next: Queued full package-only smoke after UAK-470 and at least 30 minutes after UAK-353 starts, PID 904, logs author-461-d7784c649-isolated. Open draft after green, measure CI, then request Fable review.

## History
- 1797952107 | CLAIMED | codex-mac | claim; next: Reproduce the missing shared-file owner warning in both lint and plan --check.; lessons shown #24,#23,#15,#13,#12 | Harness: codex | Model: gpt-6.3-astra
- 1797952605 | CLAIMED | codex-mac | checkpoint; next: Queued full package-only smoke after UAK-470 and at least 30 minutes after UAK-353 starts, PID 904, logs author-461-d7784c649-isolated. Open draft after green, measure CI, then request Fable review. | Harness: codex | Model: gpt-6.3-astra
- 1797963132 | CLAIMED | codex-mac | heartbeat; lease until 1797977532 | Harness: codex | Model: gpt-6.3-astra
- 1797972606 | CLAIMED | codex-mac | heartbeat; lease until 1797987006 | Harness: codex | Model: gpt-6.3-astra
