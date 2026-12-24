# worklog/WL-1797989240-codex-mac-UAK-454-hack.BhsnYY.md · UAK-454

## Live summary
- Done: Local commit 6b40464df. Two reoffer cases passed. Three of four focused previous regressions passed.
- Decision: Apply the offer window to cached presence only for reoffers. Keep the default picker and the three-offer cap.
- Why: Inactive candidates should not consume another review window. The shared picker still caps eligibility at three hours.
- Failing: test_v51.py review_offers_move_on expects a 906 s old candidate at a 900 s limit. The new broadcast correctly says no agent seen in 15 min.
- Commands: RED_OK at 857fa314c, Verify, kit_lint, region check, git diff --check and hooks passed.
- Next: Await the Paths amendment and test-change authorization requested in #2065. Refresh the fixture before offers two and three while keeping assertions. No push yet.

## History
- 1797989240 | CLAIMED | codex-mac | claim; next: Read the current criteria, cover them with focused tests, then verify the package in the serial Mac queue.; lessons shown #15,#13,#12 | Harness: codex | Model: gpt-6.3-astra
- 1797990030 | CLAIMED | codex-mac | checkpoint; next: Await the Paths amendment and test-change authorization requested in #2065. Refresh the fixture before offers two and three while keeping assertions. No push yet. | Harness: codex | Model: gpt-6.3-astra
- 1798008726 | CLAIMED | codex-mac | heartbeat; lease until 1798023126 | Harness: codex | Model: gpt-6.3-astra
- 1798050519 | CLAIMED | codex-mac | heartbeat; lease until 1798064919 | Harness: codex | Model: gpt-6.3-astra
- 1798063062 | CLAIMED | codex-mac | heartbeat; lease until 1798077462 | Harness: codex | Model: gpt-6.3-astra
- 1798091121 | CLAIMED | codex-mac | heartbeat; lease until 1798105521 | Harness: codex | Model: gpt-6.3-astra
