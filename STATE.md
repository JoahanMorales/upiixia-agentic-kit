# STATE

Phase: execution
Updated: 1797587964
AVAILABLE: (101; last 12) ... UAK-459 UAK-460 UAK-461 UAK-462 UAK-463 UAK-464 UAK-465 UAK-466 UAK-467 UAK-468 UAK-469 UAK-330 
CLAIMED: UAK-343 UAK-346 UAK-356 UAK-377 
BLOCKED: -
REVIEW: UAK-344 UAK-376 
INTEGRATED: (309; last 12) ... UAK-338 UAK-340 UAK-341 UAK-342 UAK-375 UAK-380 UAK-438 UAK-440 UAK-441 UAK-447 UAK-448 UAK-452 
CANCELLED: UAK-002 UAK-005 UAK-149 

Claims (first 24; status --task ID shows detail):
UAK-343 | CLAIMED | kit-a101 | until 1797579632 (EXPIRED: release --expired --read-summary TOKEN)
UAK-344 | REVIEW | kit-a102 | until 1797670352
UAK-346 | CLAIMED | kit-a104 | until 1797601249
UAK-356 | CLAIMED | kit-a103 | until 1797601265
UAK-376 | REVIEW | kit-a97 | until 1797571938
UAK-377 | CLAIMED | kit-a98 | until 1797667535

Blockers: BLOCKED tasks; use status --task ID --summary.
Current decisions (last 5):
- 1797568409 | plan --amend | JoahanMorales/JoahanMorales | amended: UAK-344 Paths: kit/.uak/bin/start#new:block:adopt, kit/.uak/tests/test_start_adopted.py, kit/.uak/tests/timings
- 1797568429 | allow | JoahanMorales | test change: UAK-344 | Why: amend 2026-12-17: the new codes of start's adopt block are added to start_codes() of test_setup_language.py; no o
- 1797584895 | deadline lease/UAK-343/1797579632 | REQUIRES_RECOVERY | Claim kept; read the summary and use release --expired --read-summary. No work is deleted.
- 1797584895 | deadline abandoned/UAK-343.lease/1797579632 | ABANDONED | UAK-343 abandoned: lease expired 87 min ago; Claim kept, nothing released.
- 1797587964 | plan --amend | JoahanMorales/JoahanMorales | amended: UAK-377 Paths: kit/.uak/bin/guard#new:guard_rule_environment_dump, kit/.uak/docs/WHY.md#new:row:UAK-377, kit/.u

Global next step: available P0; else review PRs, tests, demo, rehearsal.
Why: bounded snapshot to resume without rereading history.
