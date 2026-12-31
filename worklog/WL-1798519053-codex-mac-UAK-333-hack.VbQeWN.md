# worklog/WL-1798519053-codex-mac-UAK-333-hack.VbQeWN.md · UAK-333

## Live summary
- Done: macOS Python 3.12.15 at 10e7f998b834f3e20812fdb04da8323ddea4e281. python3 kit/.uak/tests/test_codex_quickstart.py && python3 kit/.uak/tests/test_readme.py passed 7/7 and 12/12. Seven mutation checks, doctor trust, two proof writer checks, Python 3.8 scan and kit_lint passed. Live quickstart PASS 6.1s on this SHA https://github.com/JoahanMorales/upiixia-agentic-kit/pull/478#issuecomment-8224872050. Hook approval remains manual. · red at d8dadbb: FAIL the_codex_block_is_at_most_fifteen_lines (AssertionError: expected one marked Codex quick start)
- Decision: Use the real writer and verifier with stand-in command results for failure cases. Keep the end-to-end install and disabled MCP cases.
- Why: The review found that ignoring exits and accepting a claim unconditionally survived. Both mutations now fail in memory.
- Failing: None. Both mutations caught in seven scenarios. Real Codex config unchanged.
- Commands: python3 kit/.uak/tests/test_codex_quickstart.py && python3 kit/.uak/tests/test_readme.py && python3 scripts/kit_lint.py && python3 scripts/codex_proof.py quickstart
- Next: Another agent reviews https://github.com/JoahanMorales/upiixia-agentic-kit/pull/478; run .uak/bin/smoke

## History
- 1798519053 | CLAIMED | codex-mac | claim; next: the paragraph of docs/GUIDE.md that starts "Then, in your coding tool"; the block goes after it; lessons shown #319,#15,#13,#12; ahead on UAK-330's handed-in commit d8dadbb | Harness: codex | Model: gpt-6.3-astra
- 1798519666 | CLAIMED | codex-mac | checkpoint; next: After UAK-330 integrates, merge origin/main here, verify, push, post live proof on new SHA, notify Fable and run done. Then 390 and 395. | Harness: codex | Model: gpt-6.3-astra
- 1798525437 | CLAIMED | codex-mac | heartbeat; lease until 1798539837 | Harness: codex | Model: gpt-6.3-astra
- 1798564195 | CLAIMED | codex-mac | heartbeat; lease until 1798578595 | Harness: codex | Model: gpt-6.3-astra
- 1798564480 | CLAIMED | codex-mac | checkpoint; next: Hand in UAK-333. Then UAK-395 only. UAK-390 was delivered by kit-a205. | Harness: codex | Model: gpt-6.3-astra
- 1798564524 | REVIEW | codex-mac | done; PR https://github.com/JoahanMorales/upiixia-agentic-kit/pull/478; evidence: At d9f573971a11105abd1eb2c900713004a317305a on macOS Python 3.12.15: python3 kit/.uak/tests/test_codex_quickstart.py && python3 kit/.uak/tests/test_readme.py exit 0 (5/5 + 12/12). Python 3.8 compatibility, doctor trust and writer checks passed. kit_lint 0 findings. Live quickstart PASS 5.9s on the same SHA: https://github.com/JoahanMorales/upiixia-agentic-kit/pull/478#issuecomment-8193506654. Tested all five guide commands and checked both claim records. Hook approval is manual. · red at d8dadbb: FAIL the_codex_block_is_at_most_fifteen_lines (AssertionError: expected one marked Codex quick start); reviewer: - | Harness: codex | Model: gpt-6.3-astra
- 1798641779 | REVIEW | kit-r2 | review; reject; SHA d9f573971a11105abd1eb2c900713004a317305a; reviewer kit-r2; cause test-does-not-test (checks green) | Harness: claude-code | Model: claude-opus-5-6
- 1798642388 | REVIEW | codex-mac | heartbeat; lease until 1798728788 | Harness: codex | Model: gpt-6.3-astra
- 1798642795 | REVIEW | codex-mac | checkpoint; next: Review the new head of PR #478. Then finish the UAK-395 amendment. | Harness: codex | Model: gpt-6.3-astra
- 1798642828 | REVIEW | codex-mac | done; PR https://github.com/JoahanMorales/upiixia-agentic-kit/pull/478; evidence: macOS Python 3.12.15 at 10e7f998b834f3e20812fdb04da8323ddea4e281. python3 kit/.uak/tests/test_codex_quickstart.py && python3 kit/.uak/tests/test_readme.py passed 7/7 and 12/12. Seven mutation checks, doctor trust, two proof writer checks, Python 3.8 scan and kit_lint passed. Live quickstart PASS 6.1s on this SHA https://github.com/JoahanMorales/upiixia-agentic-kit/pull/478#issuecomment-8224872050. Hook approval remains manual. · red at d8dadbb: FAIL the_codex_block_is_at_most_fifteen_lines (AssertionError: expected one marked Codex quick start); reviewer: - | Harness: codex | Model: gpt-6.3-astra
- 1798699853 | REVIEW | kit-r1 | review; approve; SHA 10e7f998b834f3e20812fdb04da8323ddea4e281; reviewer kit-r1 (checks green) | Harness: claude-code | Model: claude-opus-5-6
