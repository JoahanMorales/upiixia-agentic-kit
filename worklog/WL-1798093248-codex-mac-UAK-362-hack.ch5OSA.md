# worklog/WL-1798093248-codex-mac-UAK-362-hack.ch5OSA.md · UAK-362

## Live summary
- Done: on 18b8356f3bc72197b8390bd349c96322bff03d73: python3 kit/.uak/tests/test_design_shoot_node.py PASS (6 of 6; RED_OK at 3080c12 before the repair, the new case red) and test_design_shoot_qa.py PASS (8 of 8); test_design_shoot_timeout, test_design_shoot_full PASS; kit_lint PASS; CI run 51772510976 · red at 3080c12: FAIL a_page_that_never_goes_idle_is_still_captured (AssertionError: DESIGN_SHOOT R1: captured none; already had 0
- Decision: Preserve Python priority. Resolve Node from the project and hand off the three shared probes through private JSON.
- Why: The focused checks cover the task contract. Fable asked to put UAK-470 first and use GitHub for the complete suites.
- Failing: No focused failures. Package completion pending.
- Commands: Task Verify, focused regressions and python3 scripts/kit_lint.py. Branch and hooks checked.
- Next: Integrated in main: unknown (recorded by JoahanMorales)

## History
- 1798093248 | CLAIMED | codex-mac | claim; next: Write the focused tests, reproduce the reported defect, check the fix and use the serial Mac queue.; lessons shown #15,#13,#12 | Harness: codex | Model: gpt-6.3-astra
- 1798094488 | CLAIMED | codex-mac | checkpoint; next: No active local package queue. Await Joahan on PR gating and branch synchronization per #2314. Keep this branch and do not merge PRs. | Harness: codex | Model: gpt-6.3-astra
- 1798104385 | CLAIMED | codex-mac | heartbeat; lease until 1798118785 | Harness: codex | Model: gpt-6.3-astra
- 1798107926 | REVIEW | codex-mac | done; PR https://github.com/JoahanMorales/upiixia-agentic-kit/pull/397; evidence: macOS, Python 3.12 at 873fc10b14cfb53f1e1c20460a9b8dea57b409e2. All five Node tests, the QA, full capture and timeout suites passed. A separate Chromium run on this commit loaded a symlinked round at three widths, produced six PNGs and qa.json, and verified the 1920 px visual mass measurement. kit_lint passed. GitHub Actions runs the full suites. · red at 10de9be: FAIL node_playwright_is_found_from_the_project (AssertionError: playwright: expected Node capture, got no capture tool); reviewer: - | Harness: codex | Model: gpt-6.3-astra
- 1798111745 | REVIEW | kit-r1 | review; reject; SHA 873fc10b14cfb53f1e1c20460a9b8dea57b409e2; reviewer kit-r1; cause failure-path-not-handled (checks running) | Harness: claude-code | Model: claude-opus-5-6
- 1798194427 | REVIEW | kit-a170 | handover; codex-mac → kit-a170 by kit-a170 | Harness: claude-code | Model: claude-opus-5-6
- 1798198369 | REVIEW | kit-a170 | done; PR https://github.com/JoahanMorales/upiixia-agentic-kit/pull/397; evidence: on 18b8356f3bc72197b8390bd349c96322bff03d73: python3 kit/.uak/tests/test_design_shoot_node.py PASS (6 of 6; RED_OK at 3080c12 before the repair, the new case red) and test_design_shoot_qa.py PASS (8 of 8); test_design_shoot_timeout, test_design_shoot_full PASS; kit_lint PASS; CI run 51772510976 · red at 3080c12: FAIL a_page_that_never_goes_idle_is_still_captured (AssertionError: DESIGN_SHOOT R1: captured none; already had 0; reviewer: - | Harness: claude-code | Model: claude-opus-5-6
- 1798199504 | REVIEW | kit-r2 | review; approve; SHA 18b8356f3bc72197b8390bd349c96322bff03d73; reviewer kit-r2 (checks green) | Harness: claude-code | Model: claude-opus-5-6
- 1798232517 | INTEGRATED | JoahanMorales | integrate; recorded by JoahanMorales; PR https://github.com/JoahanMorales/upiixia-agentic-kit/pull/397; merged unknown; proof ancestry; Merge-Commit unknown: no merge of UAK-362 on main: the first commit with this tip is another task's merge and none names UAK-362 | Harness: unknown | Model: unknown
