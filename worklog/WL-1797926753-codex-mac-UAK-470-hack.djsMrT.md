# worklog/WL-1797926753-codex-mac-UAK-470-hack.djsMrT.md · UAK-470

## Live summary
- Done: cc1dd8e3f pushed. The synthetic MCP marker leaked via proposed.patch on 3d06027a1; the strengthened test failed then passed locally and on a bare remote with each proposal choice. All three Verify suites and lint passed on the fix.
- Decision: Exclude existing credential files from copy-in and proposed diffs, even if Git ignores them
- Why: A patch may reproduce a secret on its deleted lines, even when the original file was never staged.
- Failing: Superseded smoke on 3d06027a1 was intentionally stopped (143). The current full run targets cc1dd8e3f. Extra setup_language had one browser skip.
- Commands: Python 3.12.15, test_adopt_setup_commit.py, test_start_adopted.py, test_adopt_takes_over_nothing.py, kit_lint.py, then smoke --package-only --jobs 1
- Next: Check author-470-cc1dd8e3f.finish and .log. Open the draft PR after green, check CI timings, submit evidence and request Fable review.

## History
- 1797926753 | CLAIMED | codex-mac | claim; next: the line `push_cmd="git add -A && …"` of kit/.uak/bin/start (281) and the `GENERATED=` list of kit/.uak/bin/lib/adopt.sh (865): the record is written where the run copies its new files back; lessons shown #182,#181,#180,#174,#167,#164,#163,#44,#26,#15,#13,#12 | Harness: codex | Model: gpt-6.3-astra
- 1797928847 | CLAIMED | codex-mac | checkpoint; next: Check author-470-3d06027a1.log and exit status. Once green, open the draft PR, check CI timings, submit evidence and ask Fable to review. | Harness: codex | Model: gpt-6.3-astra
- 1797929545 | CLAIMED | codex-mac | checkpoint; next: Check author-470-cc1dd8e3f.finish and .log. Open the draft PR after green, check CI timings, submit evidence and request Fable review. | Harness: codex | Model: gpt-6.3-astra
- 1797938667 | CLAIMED | codex-mac | heartbeat; lease until 1797953067 | Harness: codex | Model: gpt-6.3-astra
- 1797947701 | CLAIMED | codex-mac | heartbeat; lease until 1797962101 | Harness: codex | Model: gpt-6.3-astra
- 1797957239 | CLAIMED | codex-mac | heartbeat; lease until 1797971639 | Harness: codex | Model: gpt-6.3-astra
