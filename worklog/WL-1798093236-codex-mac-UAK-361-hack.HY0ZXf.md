# worklog/WL-1798093236-codex-mac-UAK-361-hack.HY0ZXf.md · UAK-361

## Live summary
- Done: Pushed d88ef0494 on codex/uak-361. Four repair cases and three resume regressions passed, including an intervening release in a disposable repo.
- Decision: Extend #2313 adds a transaction-time ownership check for repair only.
- Why: The focused checks cover the task contract. Fable asked to put UAK-470 first and use GitHub for the complete suites.
- Failing: No focused failures. Package completion pending.
- Commands: Task Verify, focused regressions and python3 scripts/kit_lint.py. Branch and hooks checked.
- Next: No active local package queue. Await Joahan on PR gating and branch synchronization per #2314. Keep this branch and do not merge PRs.

## History
- 1798093236 | CLAIMED | codex-mac | claim; next: Write the focused tests, reproduce the reported defect, check the fix and use the serial Mac queue.; lessons shown #15,#13,#12 | Harness: codex | Model: gpt-6.3-astra
- 1798093582 | CLAIMED | codex-mac | Paths extended: +kit/.uak/bin/lib/claim.sh#claim_mutate · why: A release between wt repair checking ownership and the resume transaction lets claim_mutate fall through to a new claim. Check the repair-only condition inside that transaction so repair never takes ownership. | Harness: codex | Model: gpt-6.3-astra
- 1798094456 | CLAIMED | codex-mac | checkpoint; next: No active local package queue. Await Joahan on PR gating and branch synchronization per #2314. Keep this branch and do not merge PRs. | Harness: codex | Model: gpt-6.3-astra
- 1798104379 | CLAIMED | codex-mac | heartbeat; lease until 1798118779 | Harness: codex | Model: gpt-6.3-astra
