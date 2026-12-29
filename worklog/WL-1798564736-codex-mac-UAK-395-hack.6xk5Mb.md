# worklog/WL-1798564736-codex-mac-UAK-395-hack.6xk5Mb.md · UAK-395

## Live summary
- Done: Draft PR #485 at 1d4bc1a5ccc02414ec1918e07991d100cbab6c13. Added the source wrapper warning and named special settings paths. Verified all three paths against GitHub.
- Decision: Keep the wrapper check in the new block inside the hook mode loop. Check settings metadata before reading and avoid waiting on replacement FIFOs.
- Why: The source wrapper is skipped by the installed hook loop. The original scope includes the new block and settings_py. No broader change was needed.
- Failing: None on the Mac. Red reproduced both cases at 78c3b8daf. GitHub CI and independent review pending.
- Commands: python3 kit/.uak/tests/test_doctor_own_hooks.py && python3 kit/.uak/tests/test_hooks_health.py && python3 kit/.uak/tests/test_doctor_stability.py && python3 kit/.uak/tests/test_doctor_kit_home_and_size.py && python3 kit/.uak/tests/test_python38_compat.py && python3 scripts/kit_lint.py
- Next: Submit UAK-395 for independent review. Follow CI and feedback on #478 and #485. No merge to main.

## History
- 1798564736 | CLAIMED | codex-mac | claim; next: the `for hk in pre-commit pre-push commit-msg` loop of kit/.uak/bin/doctor (its commit-msg skip goes into the new block `own-commit-msg`), then `settings_py`, the one place doctor opens .claude/settings.json; lessons shown #333,#327,#141,#15,#13,#12 | Harness: codex | Model: gpt-6.3-astra
- 1798565125 | CLAIMED | codex-mac | checkpoint; next: Submit UAK-395 for independent review. Follow CI and feedback on #478 and #485. No merge to main. | Harness: codex | Model: gpt-6.3-astra
