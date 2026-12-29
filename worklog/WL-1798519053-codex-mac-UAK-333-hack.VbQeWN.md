# worklog/WL-1798519053-codex-mac-UAK-333-hack.VbQeWN.md · UAK-333

## Live summary
- Done: Synced with main after #288. PR #478 at d9f573971a11105abd1eb2c900713004a317305a. Verified scope and proof https://github.com/JoahanMorales/upiixia-agentic-kit/pull/478#issuecomment-8193506654. All five cases and 12 README cases passed.
- Decision: Use the current clean PR head for the standalone Mac proof. Hook approval is manual. The first claim ran on the temporary remote.
- Why: UAK-330 integrated. Only the four UAK-333 files remain.
- Failing: None. Config bytes and mode unchanged.
- Commands: python3 kit/.uak/tests/test_codex_quickstart.py && python3 kit/.uak/tests/test_readme.py && python3 scripts/kit_lint.py && python3 scripts/codex_proof.py quickstart
- Next: Hand in UAK-333. Then UAK-395 only. UAK-390 was delivered by kit-a205.

## History
- 1798519053 | CLAIMED | codex-mac | claim; next: the paragraph of docs/GUIDE.md that starts "Then, in your coding tool"; the block goes after it; lessons shown #319,#15,#13,#12; ahead on UAK-330's handed-in commit d8dadbb | Harness: codex | Model: gpt-6.3-astra
- 1798519666 | CLAIMED | codex-mac | checkpoint; next: After UAK-330 integrates, merge origin/main here, verify, push, post live proof on new SHA, notify Fable and run done. Then 390 and 395. | Harness: codex | Model: gpt-6.3-astra
- 1798525437 | CLAIMED | codex-mac | heartbeat; lease until 1798539837 | Harness: codex | Model: gpt-6.3-astra
- 1798564195 | CLAIMED | codex-mac | heartbeat; lease until 1798578595 | Harness: codex | Model: gpt-6.3-astra
- 1798564480 | CLAIMED | codex-mac | checkpoint; next: Hand in UAK-333. Then UAK-395 only. UAK-390 was delivered by kit-a205. | Harness: codex | Model: gpt-6.3-astra
