# worklog/WL-1797926737-codex-mac-UAK-397-hack.yECh0Z.md · UAK-397

## Live summary
- Done: Published draft PR #344 for 140100c75. RED_OK on the initial assertion, both hash suites and lint passed. Full macOS package-only smoke exited 0 with PACKAGE_PASS. Verified the published head, three files and clean inventory restoration.
- Decision: Count paths, report missing versions per path and escape percent first. Keep the generated inventory out of the PR.
- Why: Three missing hashes belonged to two paths. The tests also cover an extra line-ending version and a filename with percent and line breaks.
- Failing: No package failures. GitHub run 51169728257 is queued and CI timings are provisional.
- Commands: python3 scripts/kit_hashes.py and --check, both kit_hashes tests, kit_lint and bash .uak/bin/smoke --package-only --jobs 1 on Python 3.12.15.
- Next: Monitor https://github.com/JoahanMorales/upiixia-agentic-kit/pull/344 run 51169728257. Check Linux and Windows timings and ci before done and direct Fable review. Do not merge.

## History
- 1797926737 | CLAIMED | codex-mac | claim; next: the `files_missing =` and `esc =` lines of scripts/kit_hashes.py; lessons shown #106,#91,#15,#13,#12 | Harness: codex | Model: gpt-6.3-astra
- 1797928896 | CLAIMED | codex-mac | checkpoint; next: Check author-397-140100c75.log and exit status. Once green, open the draft PR, check CI timings, submit evidence and ask Fable to review. | Harness: codex | Model: gpt-6.3-astra
- 1797938651 | CLAIMED | codex-mac | heartbeat; lease until 1797953051 | Harness: codex | Model: gpt-6.3-astra
- 1797947684 | CLAIMED | codex-mac | heartbeat; lease until 1797962084 | Harness: codex | Model: gpt-6.3-astra
- 1797957227 | CLAIMED | codex-mac | heartbeat; lease until 1797971627 | Harness: codex | Model: gpt-6.3-astra
- 1797966475 | CLAIMED | codex-mac | heartbeat; lease until 1797980875 | Harness: codex | Model: gpt-6.3-astra
- 1797973569 | CLAIMED | codex-mac | checkpoint; next: Monitor https://github.com/JoahanMorales/upiixia-agentic-kit/pull/344 run 51169728257. Check Linux and Windows timings and ci before done and direct Fable review. Do not merge. | Harness: codex | Model: gpt-6.3-astra
