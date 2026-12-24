# worklog/WL-1797968755-codex-mac-UAK-401-hack.PA6EDv.md · UAK-401

## Live summary
- Done: Pushed 911a250e2. Both amendment cases passed. Keeping #a and adding #c published the exact Paths on claims and tasks. Taking #b named HACK-002 and left the claims tip unchanged.
- Decision: Compare narrowed regions in a real two-task board, including a free third region to force the overlap check.
- Why: A whole-file mutation of the other claim in a disposable plan.sh at line 277 caused the positive test to fail. Test-First no, the original engine is correct.
- Failing: No focused failure after implementation. Full package smoke pending, timings provisional until CI.
- Commands: python3 kit/.uak/tests/test_amend_other_region.py and python3 scripts/kit_lint.py passed. Checked scope, staged scan, commit and push hooks.
- Next: Serial smoke PID 16152 waits for UAK-363. Check author-401-911a250e2-isolated logs, then open a draft when green, confirm matrix timings, submit evidence and request review from Fable.

## History
- 1797968755 | CLAIMED | codex-mac | claim; next: Check the two region cases and run a whole-file mutation in a disposable checkout.; lessons shown #15,#13,#12 | Harness: codex | Model: gpt-6.3-astra
- 1797969573 | CLAIMED | codex-mac | checkpoint; next: Serial smoke PID 16152 waits for UAK-363. Check author-401-911a250e2-isolated logs, then open a draft when green, confirm matrix timings, submit evidence and request review from Fable. | Harness: codex | Model: gpt-6.3-astra
- 1797979257 | CLAIMED | codex-mac | heartbeat; lease until 1797993657 | Harness: codex | Model: gpt-6.3-astra
- 1797989058 | CLAIMED | codex-mac | heartbeat; lease until 1798003458 | Harness: codex | Model: gpt-6.3-astra
- 1798045661 | CLAIMED | codex-mac | heartbeat; lease until 1798060061 | Harness: codex | Model: gpt-6.3-astra
- 1798061854 | CLAIMED | codex-mac | heartbeat; lease until 1798076254 | Harness: codex | Model: gpt-6.3-astra
- 1798093153 | CLAIMED | codex-mac | heartbeat; lease until 1798107553 | Harness: codex | Model: gpt-6.3-astra
- 1798104255 | CLAIMED | codex-mac | heartbeat; lease until 1798118655 | Harness: codex | Model: gpt-6.3-astra
