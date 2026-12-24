# worklog/WL-1797958133-codex-mac-UAK-386-hack.bkrfs1.md · UAK-386

## Live summary
- Done: Pushed 7d4ff5051. Generated exactly four files with ci_timings.py --runs 10 --write from ten green main runs ending at 50940980819. All 11 cases and lint passed. Max Linux and macOS 2802 of 5100 s, Windows 2158 of 2160 s across 17 shards.
- Decision: Use the generator and the latest successful job logs, including retries. Keep other timing files unchanged.
- Why: The previous entries missed the observed maxima. The new Windows plan fits the margin by two seconds.
- Failing: No focused failures. Recheck the current matrix before hand-in.
- Commands: python3 kit/.uak/tests/test_ci_timings.py and python3 scripts/kit_lint.py. Staged and push hooks passed.
- Next: Serial PID 80504 waits for UAK-470 and Fable proofs. Check author-386-7d4ff5051-isolated records. Open a draft after green and verify CI before sending to Fable.

## History
- 1797958133 | CLAIMED | codex-mac | claim; next: Use the last ten green main runs to regenerate only the four assigned timing files and verify the timing reader.; lessons shown #122,#111,#105,#92,#87,#84,#78,#77,#76,#15,#13 | Harness: codex | Model: gpt-6.3-astra
- 1797963568 | CLAIMED | codex-mac | checkpoint; next: Serial PID 80504 waits for UAK-470 and Fable proofs. Check author-386-7d4ff5051-isolated records. Open a draft after green and verify CI before sending to Fable. | Harness: codex | Model: gpt-6.3-astra
- 1797972659 | CLAIMED | codex-mac | heartbeat; lease until 1797987059 | Harness: codex | Model: gpt-6.3-astra
- 1797981706 | CLAIMED | codex-mac | heartbeat; lease until 1797996106 | Harness: codex | Model: gpt-6.3-astra
- 1797991046 | CLAIMED | codex-mac | heartbeat; lease until 1798005446 | Harness: codex | Model: gpt-6.3-astra
- 1798009427 | CLAIMED | codex-mac | heartbeat; lease until 1798023827 | Harness: codex | Model: gpt-6.3-astra
- 1798053723 | CLAIMED | codex-mac | heartbeat; lease until 1798068123 | Harness: codex | Model: gpt-6.3-astra
- 1798065832 | CLAIMED | codex-mac | heartbeat; lease until 1798080232 | Harness: codex | Model: gpt-6.3-astra
- 1798091211 | CLAIMED | codex-mac | heartbeat; lease until 1798105611 | Harness: codex | Model: gpt-6.3-astra
- 1798104182 | CLAIMED | codex-mac | heartbeat; lease until 1798118582 | Harness: codex | Model: gpt-6.3-astra
