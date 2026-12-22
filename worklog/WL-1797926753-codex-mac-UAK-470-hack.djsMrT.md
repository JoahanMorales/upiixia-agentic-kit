# worklog/WL-1797926753-codex-mac-UAK-470-hack.djsMrT.md · UAK-470

## Live summary
- Done: 3d06027a1 pushed to codex/uak-470. Scoped setup publishing to verified adoption output. Recorded red. All three Verify suites and lint passed.
- Decision: Separate publication from replacement rights on updates
- Why: A root file the kit initially placed becomes the team file when its bytes change.
- Failing: Fixed receipt and interrupted-run regressions. One Chromium skip in the extra language test. Full package smoke pending.
- Commands: cd kit && bash .uak/bin/smoke --package-only --jobs 1 (Python 3.12.15)
- Next: Check author-470-3d06027a1.log and exit status. Once green, open the draft PR, check CI timings, submit evidence and ask Fable to review.

## History
- 1797926753 | CLAIMED | codex-mac | claim; next: the line `push_cmd="git add -A && …"` of kit/.uak/bin/start (281) and the `GENERATED=` list of kit/.uak/bin/lib/adopt.sh (865): the record is written where the run copies its new files back; lessons shown #182,#181,#180,#174,#167,#164,#163,#44,#26,#15,#13,#12 | Harness: codex | Model: gpt-6.3-astra
- 1797928847 | CLAIMED | codex-mac | checkpoint; next: Check author-470-3d06027a1.log and exit status. Once green, open the draft PR, check CI timings, submit evidence and ask Fable to review. | Harness: codex | Model: gpt-6.3-astra
