# worklog/WL-1798093236-codex-mac-UAK-361-hack.HY0ZXf.md · UAK-361

## Live summary
- Done: Claim created; implementation pending
- Decision: Own branch and worktree
- Why: Parallel work without touching the main checkout
- Failing: No validation run yet
- Commands: `python3 kit/.uak/tests/test_wt_repair.py && python3 kit/.uak/tests/test_wt_resume_claim.py`
- Next: Write the focused tests, reproduce the reported defect, check the fix and use the serial Mac queue.

## History
- 1798093236 | CLAIMED | codex-mac | claim; next: Write the focused tests, reproduce the reported defect, check the fix and use the serial Mac queue.; lessons shown #15,#13,#12 | Harness: codex | Model: gpt-6.3-astra
- 1798093582 | CLAIMED | codex-mac | Paths extended: +kit/.uak/bin/lib/claim.sh#claim_mutate · why: A release between wt repair checking ownership and the resume transaction lets claim_mutate fall through to a new claim. Check the repair-only condition inside that transaction so repair never takes ownership. | Harness: codex | Model: gpt-6.3-astra
