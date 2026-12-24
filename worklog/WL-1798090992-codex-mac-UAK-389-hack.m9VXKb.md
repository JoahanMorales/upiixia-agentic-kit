# worklog/WL-1798090992-codex-mac-UAK-389-hack.m9VXKb.md · UAK-389

## Live summary
- Done: Pushed ad8115c7b on codex/uak-389. Four clock cases, clock_zone and setup_zone_posix passed. One setup case skipped.
- Decision: Require a matching zone-data abbreviation when both offsets are zero.
- Why: The focused checks cover the task contract. Fable asked to put UAK-470 first and use GitHub for the complete suites.
- Failing: One setup_zone_posix skip. No failed assertions.
- Commands: Task Verify, focused regressions and python3 scripts/kit_lint.py. Branch and hooks checked.
- Next: No active local package queue. Await Joahan on PR gating and branch synchronization per #2314. Keep this branch and do not merge PRs.

## History
- 1798090992 | CLAIMED | codex-mac | claim; next: Read the current criteria, cover them with focused tests, then verify the package in the serial Mac queue.; lessons shown #90,#15,#13,#12 | Harness: codex | Model: gpt-6.3-astra
- 1798094499 | CLAIMED | codex-mac | checkpoint; next: No active local package queue. Await Joahan on PR gating and branch synchronization per #2314. Keep this branch and do not merge PRs. | Harness: codex | Model: gpt-6.3-astra
- 1798104372 | CLAIMED | codex-mac | heartbeat; lease until 1798118772 | Harness: codex | Model: gpt-6.3-astra
