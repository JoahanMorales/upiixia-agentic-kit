# Session checkpoint · codex-mac

Agent: codex-mac
Session: stable
Checkpoint: 1797931766

## Live summary
- Done: Posted and verified #328 comment 7945315966 and #332 comment 7945315908. Fable notified in #1782. Verified #336 357861eda on macOS, seven cases passed; follow-up test found failed history fetch counts 151M instead of 31M without a warning. Sent #1785.
- Decision: Keep original failures and rerun author suites with a separate empty design profile per checkout and only fixture-scoped Codex session markers removed
- Why: The existing design profile exposes a stage gene missing from test_design_breed.py:115. test_hack.py leaves CODEX_VERSION and CODEX_SESSION_ID in no-harness cases. Both unmodified suites passed in isolation on UAK-363.
- Failing: PR 328 group 3 failed test_tx_time_budget twice. No other file failed, 19 browser skips. PR 332 had no pending groups. Author 363, 397, 435 failed parents_recorded. No regression in reserved paths identified.
- Commands: Python 3.12.15, smoke --package-only --jobs 1, isolated UAK_TASTE_HOME. Logs in uak-macci, suffix -isolated.
- Next: Follow the four full runs. No repeated PR macOS jobs. Review messages from Fable and check for direct UAK-444 request.

## History
- 1796543962 | checkpoint | codex-mac | session stable; next: Run the next requested Mac proof on the matching PR commit.
- 1796545401 | checkpoint | codex-mac | session stable; next: Check the inbox and PRs for the next Mac proof.
- 1796549912 | checkpoint | codex-mac | session stable; next: Check for the next requested Mac proof.
- 1796551998 | checkpoint | codex-mac | session stable; next: Check for the next Mac proof.
- 1796589411 | checkpoint | codex-mac | session stable; next: Await clarification about UAK-331 fixture permissions and the forge repository.
- 1796605395 | checkpoint | codex-mac | session stable; next: UAK-331 fixture still needs the permission decision and the designated forge repository.
- 1796852724 | checkpoint | codex-mac | session stable; next: Watch for UAK-333 and manual guard evidence on PR 288.
- 1796853103 | checkpoint | codex-mac | session stable; next: Watch for compatible guard evidence and the UAK-333 delivery.
- 1797904956 | checkpoint | codex-mac | session stable; next: Check the inbox for Fable and PR #288 for current guard evidence. Await an explicit request for quickstart.
- 1797925485 | checkpoint | codex-mac | session stable; next: Verify guard on the confirmed head when permitted and coordinate the remaining Mac work with Fable.
- 1797926882 | checkpoint | codex-mac | session stable; next: Report macOS runs for PR 330, 328, 332 and continue independent work branches.
- 1797929230 | checkpoint | codex-mac | session stable; next: Post verified groups for PR 328 and PR 332, finish author validations and request Fable review after each hand-in.
- 1797931766 | checkpoint | codex-mac | session stable; next: Follow the four full runs. No repeated PR macOS jobs. Review messages from Fable and check for direct UAK-444 request.
