# worklog/WL-1797952107-codex-mac-UAK-461-hack.sjdZSF.md · UAK-461

## Live summary
- Done: Package-only smoke at d7784c649 stopped in test_plan_check.py. Inventory restored. Isolated reproduction confirmed the same failure.
- Decision: Leave existing tests unchanged and wait for the owner rule clarification requested in message 1975.
- Why: UAK_SHARED_RES includes status.sh and wait.sh, but check_owners does not refuse these entries. The literal acceptance conflicts with the unchanged clean plan regression.
- Failing: PLAN_CHECK_RESULT FAIL passed=30 failed=1. a_clean_plan_prints_nothing_new also failed alone.
- Commands: bash .uak/bin/smoke --package-only --jobs 1 and python3 kit/.uak/tests/test_plan_check.py --case a_clean_plan_prints_nothing_new
- Next: Check the reply from Fable on the scope, keep the original test intact, then verify the aligned rule and rerun isolated package smoke on a new commit before a draft.

## History
- 1797952107 | CLAIMED | codex-mac | claim; next: Reproduce the missing shared-file owner warning in both lint and plan --check.; lessons shown #24,#23,#15,#13,#12 | Harness: codex | Model: gpt-6.3-astra
- 1797952605 | CLAIMED | codex-mac | checkpoint; next: Queued full package-only smoke after UAK-470 and at least 30 minutes after UAK-353 starts, PID 904, logs author-461-d7784c649-isolated. Open draft after green, measure CI, then request Fable review. | Harness: codex | Model: gpt-6.3-astra
- 1797963132 | CLAIMED | codex-mac | heartbeat; lease until 1797977532 | Harness: codex | Model: gpt-6.3-astra
- 1797972606 | CLAIMED | codex-mac | heartbeat; lease until 1797987006 | Harness: codex | Model: gpt-6.3-astra
- 1797977913 | CLAIMED | codex-mac | checkpoint; next: Check the reply from Fable on the scope, keep the original test intact, then verify the aligned rule and rerun isolated package smoke on a new commit before a draft. | Harness: codex | Model: gpt-6.3-astra
- 1797987114 | CLAIMED | codex-mac | heartbeat; lease until 1798001514 | Harness: codex | Model: gpt-6.3-astra
- 1798005785 | CLAIMED | codex-mac | heartbeat; lease until 1798020185 | Harness: codex | Model: gpt-6.3-astra
- 1798046931 | CLAIMED | codex-mac | heartbeat; lease until 1798061331 | Harness: codex | Model: gpt-6.3-astra
- 1798059195 | CLAIMED | codex-mac | heartbeat; lease until 1798073595 | Harness: codex | Model: gpt-6.3-astra
- 1798091130 | CLAIMED | codex-mac | heartbeat; lease until 1798105530 | Harness: codex | Model: gpt-6.3-astra
