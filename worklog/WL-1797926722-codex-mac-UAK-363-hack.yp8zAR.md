# worklog/WL-1797926722-codex-mac-UAK-363-hack.yp8zAR.md · UAK-363

## Live summary
- Done: 4c8c95f8c pushed to codex/uak-363. Added whoami, roles and events hints. Recorded red, verified both hint suites, CLI spelling and lint.
- Decision: Map the three spellings to working kit commands
- Why: Existing help already supplies the actual entry points.
- Failing: None in focused tests. Full package smoke pending.
- Commands: cd kit && bash .uak/bin/smoke --package-only --jobs 1 (Python 3.12.15)
- Next: Check author-363-4c8c95f8c.log and exit status. Once green, open the draft PR, check CI timings, submit evidence and ask Fable to review.

## History
- 1797926722 | CLAIMED | codex-mac | claim; next: the first `case "$CMD" in` of `unknown_hint`, next to the `agents)` line; lessons shown #52,#24,#23,#15,#13,#12 | Harness: codex | Model: gpt-6.3-astra
- 1797928872 | CLAIMED | codex-mac | checkpoint; next: Check author-363-4c8c95f8c.log and exit status. Once green, open the draft PR, check CI timings, submit evidence and ask Fable to review. | Harness: codex | Model: gpt-6.3-astra
- 1797938643 | CLAIMED | codex-mac | heartbeat; lease until 1797953043 | Harness: codex | Model: gpt-6.3-astra
- 1797947675 | CLAIMED | codex-mac | heartbeat; lease until 1797962075 | Harness: codex | Model: gpt-6.3-astra
- 1797957215 | CLAIMED | codex-mac | heartbeat; lease until 1797971615 | Harness: codex | Model: gpt-6.3-astra
- 1797966463 | CLAIMED | codex-mac | heartbeat; lease until 1797980863 | Harness: codex | Model: gpt-6.3-astra
