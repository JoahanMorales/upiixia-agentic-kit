# worklog/WL-1797926737-codex-mac-UAK-397-hack.yECh0Z.md · UAK-397

## Live summary
- Done: 140100c75 pushed to codex/uak-397. Counted stale manifest paths separately from missing versions. Recorded red, verified both hash suites and lint.
- Decision: Group diagnostics by path and preserve Git path bytes
- Why: One path can have multiple absent revisions.
- Failing: None in focused tests. Full package smoke pending.
- Commands: cd kit && bash .uak/bin/smoke --package-only --jobs 1 (Python 3.12.15)
- Next: Check author-397-140100c75.log and exit status. Once green, open the draft PR, check CI timings, submit evidence and ask Fable to review.

## History
- 1797926737 | CLAIMED | codex-mac | claim; next: the `files_missing =` and `esc =` lines of scripts/kit_hashes.py; lessons shown #106,#91,#15,#13,#12 | Harness: codex | Model: gpt-6.3-astra
- 1797928896 | CLAIMED | codex-mac | checkpoint; next: Check author-397-140100c75.log and exit status. Once green, open the draft PR, check CI timings, submit evidence and ask Fable to review. | Harness: codex | Model: gpt-6.3-astra
- 1797938651 | CLAIMED | codex-mac | heartbeat; lease until 1797953051 | Harness: codex | Model: gpt-6.3-astra
- 1797947684 | CLAIMED | codex-mac | heartbeat; lease until 1797962084 | Harness: codex | Model: gpt-6.3-astra
- 1797957227 | CLAIMED | codex-mac | heartbeat; lease until 1797971627 | Harness: codex | Model: gpt-6.3-astra
- 1797966475 | CLAIMED | codex-mac | heartbeat; lease until 1797980875 | Harness: codex | Model: gpt-6.3-astra
