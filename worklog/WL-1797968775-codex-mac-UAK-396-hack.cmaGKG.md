# worklog/WL-1797968775-codex-mac-UAK-396-hack.cmaGKG.md · UAK-396

## Live summary
- Done: macOS, Python 3.12 at 24ed9b663293351d9f38bf2626c3f0fee0164ad1. The saved-identity correction and worktree-identity suites passed. kit_lint passed. GitHub Actions runs the full suites. · red at ef116cd: FAIL the_stated_fix_changes_a_kept_model (AssertionError: UAK_HARNESS is missing this correction step: delete `uak-harne
- Decision: Document the fix in the two CLI rows. Resolve the worktree Git directory and verify it is inside the fixture before unlinking its kept values.
- Why: Correcting an identity must not alter the other field or the main checkout. Digits in the black-box reader belong to UAK-415.
- Failing: No focused failure after implementation. Full package smoke pending, timings provisional until CI.
- Commands: python3 kit/.uak/tests/test_kept_identity_fix.py and python3 scripts/kit_lint.py passed. Checked scope, staged scan, commit and push hooks.
- Next: Integrated in main: unknown (recorded by JoahanMorales)

## History
- 1797968775 | CLAIMED | codex-mac | claim; next: Prove the missing kept identity instructions with a failing test before updating both CLI rows.; lessons shown #31,#30,#27,#15,#13,#12 | Harness: codex | Model: gpt-6.3-astra
- 1797969585 | CLAIMED | codex-mac | checkpoint; next: Serial smoke PID 16152 waits for UAK-363. Check author-396-32373c9b9-isolated logs, then open a draft when green, confirm matrix timings, submit evidence and request review from Fable. | Harness: codex | Model: gpt-6.3-astra
- 1797979251 | CLAIMED | codex-mac | heartbeat; lease until 1797993651 | Harness: codex | Model: gpt-6.3-astra
- 1797989050 | CLAIMED | codex-mac | heartbeat; lease until 1798003450 | Harness: codex | Model: gpt-6.3-astra
- 1798045348 | CLAIMED | codex-mac | heartbeat; lease until 1798059748 | Harness: codex | Model: gpt-6.3-astra
- 1798061530 | CLAIMED | codex-mac | heartbeat; lease until 1798075930 | Harness: codex | Model: gpt-6.3-astra
- 1798093146 | CLAIMED | codex-mac | heartbeat; lease until 1798107546 | Harness: codex | Model: gpt-6.3-astra
- 1798104248 | CLAIMED | codex-mac | heartbeat; lease until 1798118648 | Harness: codex | Model: gpt-6.3-astra
- 1798106584 | REVIEW | codex-mac | done; PR https://github.com/JoahanMorales/upiixia-agentic-kit/pull/388; evidence: macOS, Python 3.12 at 24ed9b663293351d9f38bf2626c3f0fee0164ad1. The saved-identity correction and worktree-identity suites passed. kit_lint passed. GitHub Actions runs the full suites. · red at ef116cd: FAIL the_stated_fix_changes_a_kept_model (AssertionError: UAK_HARNESS is missing this correction step: delete `uak-harne; reviewer: - | Harness: codex | Model: gpt-6.3-astra
- 1798112818 | REVIEW | kit-r1 | review; approve; SHA 24ed9b663293351d9f38bf2626c3f0fee0164ad1; reviewer kit-r1 (checks running) | Harness: claude-code | Model: claude-opus-5-6
- 1798123824 | INTEGRATED | JoahanMorales | integrate; recorded by JoahanMorales; PR https://github.com/JoahanMorales/upiixia-agentic-kit/pull/388; merged unknown; proof ancestry; Merge-Commit unknown: no merge of UAK-396 on main: the first commit with this tip is another task's merge and none names UAK-396 | Harness: unknown | Model: unknown
