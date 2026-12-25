# worklog/WL-1797952157-codex-mac-UAK-403-hack.yhnXxs.md · UAK-403

## Live summary
- Done: Preserved six Windows portability lines on origin/codex/uak-403 at 9004dd20db8c9bd6bbae792f7e878d652fe0b480. This is incomplete work, not a PR.
- Decision: Release this reservation as requested in #2314. Keep the published branch and local worktree.
- Why: The allowed block cannot shorten existing text and the rest of the file is outside Paths. The maintainer was notified in #1858.
- Failing: The 1300 word limit prevents adding the block to 1299 words. No change outside the reserved block.
- Commands: Region check, staged scan and hooks passed. Verified remote SHA before release.
- Next: Use origin/codex/uak-403 9004dd20db8c9bd6bbae792f7e878d652fe0b480 after the human expands Paths. Shorten existing text without dropping references, then run lint, browser, docs and tier tests.

## History
- 1797952157 | CLAIMED | codex-mac | claim; next: Trace the Windows incidents and document the four traps under portability rule 2.; lessons shown #65,#63,#56 | Harness: codex | Model: gpt-6.3-astra
- 1797952587 | CLAIMED | codex-mac | checkpoint; next: Wait for the published UAK-403 Paths amend. Preserve every rule and review reference. Verify lint, browser, tier and docs tests before delivery. | Harness: codex | Model: gpt-6.3-astra
- 1797963143 | CLAIMED | codex-mac | heartbeat; lease until 1797977543 | Harness: codex | Model: gpt-6.3-astra
- 1797972616 | CLAIMED | codex-mac | heartbeat; lease until 1797987016 | Harness: codex | Model: gpt-6.3-astra
- 1797981679 | CLAIMED | codex-mac | heartbeat; lease until 1797996079 | Harness: codex | Model: gpt-6.3-astra
- 1797991016 | CLAIMED | codex-mac | heartbeat; lease until 1798005416 | Harness: codex | Model: gpt-6.3-astra
- 1798009387 | CLAIMED | codex-mac | heartbeat; lease until 1798023787 | Harness: codex | Model: gpt-6.3-astra
- 1798052609 | CLAIMED | codex-mac | heartbeat; lease until 1798067009 | Harness: codex | Model: gpt-6.3-astra
- 1798064577 | CLAIMED | codex-mac | heartbeat; lease until 1798078977 | Harness: codex | Model: gpt-6.3-astra
- 1798093180 | CLAIMED | codex-mac | heartbeat; lease until 1798107580 | Harness: codex | Model: gpt-6.3-astra
- 1798104281 | CLAIMED | codex-mac | heartbeat; lease until 1798118681 | Harness: codex | Model: gpt-6.3-astra
- 1798104822 | CLAIMED | codex-mac | checkpoint; next: Use origin/codex/uak-403 9004dd20db8c9bd6bbae792f7e878d652fe0b480 after the human expands Paths. Shorten existing text without dropping references, then run lint, browser, docs and tier tests. | Harness: codex | Model: gpt-6.3-astra
- 1798104830 | AVAILABLE | codex-mac | release; claim released by codex-mac; reason: -; summary kept | Harness: codex | Model: gpt-6.3-astra
- 1798164293 | CLAIMED | kit-a183 | claim; next: Use origin/codex/uak-403 9004dd20db8c9bd6bbae792f7e878d652fe0b480 after the human expands Paths. Shorten existing text without dropping references, then run lint, browser, docs and tier tests.; lessons shown #65,#63,#56,#15,#13,#12 | Harness: claude-code | Model: claude-opus-5-6
