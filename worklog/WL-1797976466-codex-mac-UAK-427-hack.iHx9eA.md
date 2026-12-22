# worklog/WL-1797976466-codex-mac-UAK-427-hack.iHx9eA.md · UAK-427

## Live summary
- Done: Claim created; implementation pending
- Decision: Own branch and worktree
- Why: Parallel work without touching the main checkout
- Failing: No validation run yet
- Commands: `python3 kit/.uak/tests/test_setup_server_helpers.py && python3 kit/.uak/tests/test_setup_wizard.py`
- Next: Reproduce the reported behavior with the planned tests and record the red result before the fix.

## History
- 1797976466 | CLAIMED | codex-mac | claim; next: Reproduce the reported behavior with the planned tests and record the red result before the fix.; lessons shown #15,#13,#12 | Harness: codex | Model: gpt-6.3-astra
- 1797977192 | CLAIMED | codex-mac | Paths extended: +kit/.uak/tests/test_dashboard_profiles.py#wait_until_it_answers · why: The patient startup loop waits 30 seconds before it calls __exit__ even when the thread is already dead. Stop that wait for a dead thread so the real default path reports GET / in under five seconds. | Harness: codex | Model: gpt-6.3-astra
