# worklog/WL-1797968793-codex-mac-UAK-455-hack.mWpjSf.md · UAK-455

## Live summary
- Done: Pushed 920f80057. RED_OK reproduced 8 commits instead of 3. The test now counts 2 before and 3 after merging 5 base commits on both default and custom remote/base refs.
- Decision: Count from Task-Base and exclude the local remote base ref. Preserve the existing count if that ref is missing.
- Why: This excludes imported history and retains the merge itself without a network round trip. Summary format unchanged.
- Failing: No focused failure after implementation. Full package smoke pending, timings provisional until CI.
- Commands: python3 kit/.uak/tests/test_progress_own_commits.py and python3 scripts/kit_lint.py passed. Checked scope, staged scan, commit and push hooks.
- Next: Serial smoke PID 16152 waits for UAK-363. Check author-455-920f80057-isolated logs, then open a draft when green, confirm matrix timings, submit evidence and request review from Fable.

## History
- 1797968793 | CLAIMED | codex-mac | claim; next: Reproduce the progress count after merging a base with five new commits, then fix the count.; lessons shown #27,#24,#23,#15,#13,#12 | Harness: codex | Model: gpt-6.3-astra
- 1797969603 | CLAIMED | codex-mac | checkpoint; next: Serial smoke PID 16152 waits for UAK-363. Check author-455-920f80057-isolated logs, then open a draft when green, confirm matrix timings, submit evidence and request review from Fable. | Harness: codex | Model: gpt-6.3-astra
- 1797979263 | CLAIMED | codex-mac | heartbeat; lease until 1797993663 | Harness: codex | Model: gpt-6.3-astra
- 1797989065 | CLAIMED | codex-mac | heartbeat; lease until 1798003465 | Harness: codex | Model: gpt-6.3-astra
- 1798007867 | CLAIMED | codex-mac | heartbeat; lease until 1798022267 | Harness: codex | Model: gpt-6.3-astra
- 1798049894 | CLAIMED | codex-mac | heartbeat; lease until 1798064294 | Harness: codex | Model: gpt-6.3-astra
- 1798093160 | CLAIMED | codex-mac | heartbeat; lease until 1798107560 | Harness: codex | Model: gpt-6.3-astra
- 1798104262 | CLAIMED | codex-mac | heartbeat; lease until 1798118662 | Harness: codex | Model: gpt-6.3-astra
