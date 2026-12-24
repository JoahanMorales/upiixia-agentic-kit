# worklog/WL-1797989204-codex-mac-UAK-393-hack.Yn54j6.md · UAK-393

## Live summary
- Done: Local commit d5b9660c2. Verify passed 3+5. The kit update check ignored the FIFO, full next took 1.179 s. A copy without noclobber failed three times.
- Decision: Use the portable directory helper for the warning. Do not touch the old regression until authorized.
- Why: The new contract skips none inside chains. The old test explicitly expects none to be missing.
- Failing: test_next_kit_check_bounded.py 6/7. verify_none_names_no_tool line 405 expects the opposite of the new contract.
- Commands: RED_OK at 857fa314c, Verify, kit_lint, region check, git diff --check and hooks passed.
- Next: Await the Paths amendment and test-change authorization requested in #2064, then rerun Verify and the old regression. No push yet.

## History
- 1797989204 | CLAIMED | codex-mac | claim; next: Read the current criteria, cover them with focused tests, then verify the package in the serial Mac queue.; lessons shown #213,#203,#198,#15,#13,#12 | Harness: codex | Model: gpt-6.3-astra
- 1797990009 | CLAIMED | codex-mac | checkpoint; next: Await the Paths amendment and test-change authorization requested in #2064, then rerun Verify and the old regression. No push yet. | Harness: codex | Model: gpt-6.3-astra
- 1798008412 | CLAIMED | codex-mac | heartbeat; lease until 1798022812 | Harness: codex | Model: gpt-6.3-astra
- 1798050206 | CLAIMED | codex-mac | heartbeat; lease until 1798064606 | Harness: codex | Model: gpt-6.3-astra
- 1798062489 | CLAIMED | codex-mac | heartbeat; lease until 1798076889 | Harness: codex | Model: gpt-6.3-astra
- 1798091110 | CLAIMED | codex-mac | heartbeat; lease until 1798105510 | Harness: codex | Model: gpt-6.3-astra
