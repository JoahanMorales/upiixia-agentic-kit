# worklog/WL-1797968828-codex-mac-UAK-392-hack.TZSer1.md · UAK-392

## Live summary
- Done: Pushed 36cb1d294. RED_OK for all three missing diagnostics. Three focused cases passed for certificate failures, interrupted SSH and a stand-in Git in Spanish.
- Decision: Give portal and proxy advice for the new network errors. Keep prior network and address diagnostics intact.
- Why: The real retry loop invokes git with LC_ALL=C and receives the English error from the Spanish stand-in. No translation table is needed.
- Failing: No focused failure after implementation. Full package smoke pending, timings provisional until CI.
- Commands: python3 kit/.uak/tests/test_net_tls_portal.py and python3 scripts/kit_lint.py passed. Checked scope, staged scan, commit and push hooks.
- Next: Serial smoke PID 16152 waits for UAK-363. Check author-392-36cb1d294-isolated logs, then open a draft when green, confirm matrix timings, submit evidence and request review from Fable.

## History
- 1797968828 | CLAIMED | codex-mac | claim; next: Test intercepted TLS, a closed SSH handshake and localized git errors before extending the network diagnostic.; lessons shown #15,#13,#12 | Harness: codex | Model: gpt-6.3-astra
- 1797969643 | CLAIMED | codex-mac | checkpoint; next: Serial smoke PID 16152 waits for UAK-363. Check author-392-36cb1d294-isolated logs, then open a draft when green, confirm matrix timings, submit evidence and request review from Fable. | Harness: codex | Model: gpt-6.3-astra
- 1797979245 | CLAIMED | codex-mac | heartbeat; lease until 1797993645 | Harness: codex | Model: gpt-6.3-astra
- 1797989043 | CLAIMED | codex-mac | heartbeat; lease until 1798003443 | Harness: codex | Model: gpt-6.3-astra
- 1798006005 | CLAIMED | codex-mac | heartbeat; lease until 1798020405 | Harness: codex | Model: gpt-6.3-astra
- 1798049271 | CLAIMED | codex-mac | heartbeat; lease until 1798063671 | Harness: codex | Model: gpt-6.3-astra
- 1798061524 | CLAIMED | codex-mac | heartbeat; lease until 1798075924 | Harness: codex | Model: gpt-6.3-astra
- 1798093138 | CLAIMED | codex-mac | heartbeat; lease until 1798107538 | Harness: codex | Model: gpt-6.3-astra
- 1798104242 | CLAIMED | codex-mac | heartbeat; lease until 1798118642 | Harness: codex | Model: gpt-6.3-astra
