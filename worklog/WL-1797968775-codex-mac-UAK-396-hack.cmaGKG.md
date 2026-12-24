# worklog/WL-1797968775-codex-mac-UAK-396-hack.cmaGKG.md · UAK-396

## Live summary
- Done: Pushed 32373c9b9. RED_OK for missing correction steps. The focused case verified both saved values independently and checked the next event in a disposable worktree.
- Decision: Document the fix in the two CLI rows. Resolve the worktree Git directory and verify it is inside the fixture before unlinking its kept values.
- Why: Correcting an identity must not alter the other field or the main checkout. Digits in the black-box reader belong to UAK-415.
- Failing: No focused failure after implementation. Full package smoke pending, timings provisional until CI.
- Commands: python3 kit/.uak/tests/test_kept_identity_fix.py and python3 scripts/kit_lint.py passed. Checked scope, staged scan, commit and push hooks.
- Next: Serial smoke PID 16152 waits for UAK-363. Check author-396-32373c9b9-isolated logs, then open a draft when green, confirm matrix timings, submit evidence and request review from Fable.

## History
- 1797968775 | CLAIMED | codex-mac | claim; next: Prove the missing kept identity instructions with a failing test before updating both CLI rows.; lessons shown #31,#30,#27,#15,#13,#12 | Harness: codex | Model: gpt-6.3-astra
- 1797969585 | CLAIMED | codex-mac | checkpoint; next: Serial smoke PID 16152 waits for UAK-363. Check author-396-32373c9b9-isolated logs, then open a draft when green, confirm matrix timings, submit evidence and request review from Fable. | Harness: codex | Model: gpt-6.3-astra
- 1797979251 | CLAIMED | codex-mac | heartbeat; lease until 1797993651 | Harness: codex | Model: gpt-6.3-astra
- 1797989050 | CLAIMED | codex-mac | heartbeat; lease until 1798003450 | Harness: codex | Model: gpt-6.3-astra
- 1798045348 | CLAIMED | codex-mac | heartbeat; lease until 1798059748 | Harness: codex | Model: gpt-6.3-astra
- 1798061530 | CLAIMED | codex-mac | heartbeat; lease until 1798075930 | Harness: codex | Model: gpt-6.3-astra
- 1798093146 | CLAIMED | codex-mac | heartbeat; lease until 1798107546 | Harness: codex | Model: gpt-6.3-astra
- 1798104248 | CLAIMED | codex-mac | heartbeat; lease until 1798118648 | Harness: codex | Model: gpt-6.3-astra
