# worklog/WL-1797976448-codex-mac-UAK-432-hack.eQvTKU.md · UAK-432

## Live summary
- Done: Pushed 4c432badd on codex/uak-432. RED_OK before implementation on 857fa314c. test_tokens_codex_skipped, test_codex_identity_measure and test_tokens_coverage passed, 18 cases on synthetic homes.
- Decision: Clamp cached input for each sample and interval. Count adjusted sessions once, classify compressed and archived rollouts without reading them.
- Why: Unbounded cached totals gave negative input. A later normal reading must not erase a clamp in the same window.
- Failing: No focused failures. CI timings are provisional until measured.
- Commands: python3 kit/.uak/tests/test_tokens_codex_skipped.py and Verify, regions, kit_lint, staged secret scan and push hooks passed.
- Next: Serial smoke PID 23700 waits behind PID 16152. Check author-432-4c432badd-isolated logs. Open a draft only when green, check CI timings, submit evidence and ask Fable for review.

## History
- 1797976448 | CLAIMED | codex-mac | claim; next: Reproduce the reported behavior with the planned tests and record the red result before the fix.; lessons shown #15,#13,#12 | Harness: codex | Model: gpt-6.3-astra
- 1797977772 | CLAIMED | codex-mac | checkpoint; next: Serial smoke PID 23700 waits behind PID 16152. Check author-432-4c432badd-isolated logs. Open a draft only when green, check CI timings, submit evidence and ask Fable for review. | Harness: codex | Model: gpt-6.3-astra
- 1797987137 | CLAIMED | codex-mac | heartbeat; lease until 1798001537 | Harness: codex | Model: gpt-6.3-astra
- 1798005810 | CLAIMED | codex-mac | heartbeat; lease until 1798020210 | Harness: codex | Model: gpt-6.3-astra
- 1798048324 | CLAIMED | codex-mac | heartbeat; lease until 1798062724 | Harness: codex | Model: gpt-6.3-astra
- 1798059214 | CLAIMED | codex-mac | heartbeat; lease until 1798073614 | Harness: codex | Model: gpt-6.3-astra
- 1798093112 | CLAIMED | codex-mac | heartbeat; lease until 1798107512 | Harness: codex | Model: gpt-6.3-astra
- 1798104216 | CLAIMED | codex-mac | heartbeat; lease until 1798118616 | Harness: codex | Model: gpt-6.3-astra
