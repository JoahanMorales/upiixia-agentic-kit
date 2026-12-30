# worklog/WL-1798564736-codex-mac-UAK-395-hack.6xk5Mb.md · UAK-395

## Live summary
- Done: Round 2 PR #485 at 8e40b246afa09bd7770a41f99f8ebf21a15ab1de. Preserved the executable-bit failure and covered the stat-to-open FIFO swap. Integrated current origin/main into this branch.
- Decision: Warn only for absence. Let the existing permissions check fail or fix a wrapper on POSIX. Use a healthy scratch repository for exact exit status.
- Why: An unrelated failure could otherwise hide the false PASS reported by kit-r1. UAK-395 was amended on December 30.
- Failing: The strengthened test caught the old WARN. Both swap mutants were detected. All final checks passed on macOS.
- Commands: python3 kit/.uak/tests/test_doctor_own_hooks.py && python3 kit/.uak/tests/test_hooks_health.py && python3 kit/.uak/tests/test_doctor_stability.py && python3 kit/.uak/tests/test_doctor_kit_home_and_size.py && python3 kit/.uak/tests/test_python38_compat.py && python3 scripts/kit_lint.py
- Next: Independent review of #485 and #478. Monitor CI and further requests. No main merge.

## History
- 1798564736 | CLAIMED | codex-mac | claim; next: the `for hk in pre-commit pre-push commit-msg` loop of kit/.uak/bin/doctor (its commit-msg skip goes into the new block `own-commit-msg`), then `settings_py`, the one place doctor opens .claude/settings.json; lessons shown #333,#327,#141,#15,#13,#12 | Harness: codex | Model: gpt-6.3-astra
- 1798565125 | CLAIMED | codex-mac | checkpoint; next: Submit UAK-395 for independent review. Follow CI and feedback on #478 and #485. No merge to main. | Harness: codex | Model: gpt-6.3-astra
- 1798565141 | REVIEW | codex-mac | done; PR https://github.com/JoahanMorales/upiixia-agentic-kit/pull/485; evidence: macOS Python 3.12.15 at 1d4bc1a5ccc02414ec1918e07991d100cbab6c13. python3 kit/.uak/tests/test_doctor_own_hooks.py && python3 kit/.uak/tests/test_hooks_health.py passed 2/2 + 5/5. FIFO without a writer, directory and link loop took 0.35s each. test_doctor_stability.py 11/11, test_doctor_kit_home_and_size.py 3/3 and test_python38_compat.py 2/2 passed. Separate stat/open FIFO replacement test passed. kit_lint 0 findings, bash -n and both region checks passed. · red at 78c3b8d: FAIL the_own_commit_msg_hook_missing_is_said (AssertionError: expected one actionable WARN for .githooks/commit-msg (mis; reviewer: - | Harness: codex | Model: gpt-6.3-astra
- 1798641883 | REVIEW | kit-r1 | review; reject; SHA 1d4bc1a5ccc02414ec1918e07991d100cbab6c13; reviewer kit-r1; cause other (checks green) | Harness: claude-code | Model: claude-opus-5-6
- 1798642567 | CLAIMED | codex-mac | heartbeat; lease until 1798656967 | Harness: codex | Model: gpt-6.3-astra
- 1798642988 | CLAIMED | codex-mac | checkpoint; next: Independent review of #485 and #478. Monitor CI and further requests. No main merge. | Harness: codex | Model: gpt-6.3-astra
