# STATE

Phase: execution
Updated: 1797904761
AVAILABLE: (90; last 12) ... UAK-459 UAK-460 UAK-461 UAK-462 UAK-463 UAK-464 UAK-465 UAK-466 UAK-467 UAK-468 UAK-469 UAK-330 
CLAIMED: UAK-351 UAK-352 UAK-382 UAK-387 UAK-398 UAK-400 UAK-451 UAK-453 UAK-456 
BLOCKED: -
REVIEW: UAK-343 UAK-346 UAK-376 
INTEGRATED: (314; last 12) ... UAK-356 UAK-375 UAK-377 UAK-380 UAK-383 UAK-384 UAK-438 UAK-440 UAK-441 UAK-447 UAK-448 UAK-452 
CANCELLED: UAK-002 UAK-005 UAK-149 

Claims (first 24; status --task ID shows detail):
UAK-343 | REVIEW | kit-a101 | until 1797709786
UAK-346 | REVIEW | kit-a104 | until 1797683181
UAK-351 | CLAIMED | kit-a110 | until 1797916522
UAK-352 | CLAIMED | kit-a111 | until 1797916571
UAK-376 | REVIEW | kit-a97 | until 1797717536
UAK-382 | CLAIMED | kit-a107 | until 1797916552
UAK-387 | CLAIMED | kit-a112 | until 1797916527
UAK-398 | CLAIMED | kit-a108 | until 1797916542
UAK-400 | CLAIMED | kit-a109 | until 1797916560
UAK-451 | CLAIMED | kit-a113 | until 1797916534
UAK-453 | CLAIMED | kit-a114 | until 1797918277
UAK-456 | CLAIMED | kit-a115 | until 1797918268

Blockers: BLOCKED tasks; use status --task ID --summary.
Current decisions (last 5):
- 1797613831 | allow | JoahanMorales | test change: UAK-383 | Why: the only deleted line is the TESTS list, rewritten to add the new case; every assertion is kept
- 1797615697 | plan --amend | JoahanMorales/JoahanMorales | amended: UAK-376 Paths: kit/.uak/bin/guard#new:guard_rule_credential_paths,#guard_rules,#gr_ask,#block:hooks-beat, kit/.
- 1797620097 | allow | JoahanMorales | test change: UAK-384 | Why: cases moved whole to a second file; four cases with no Windows-specific subject skip on Windows only; a reviewer 
- 1797901481 | deadline abandoned/UAK-376.rejected/1797633100 | ABANDONED | UAK-376 abandoned: owner kit-a97 not seen for 4505 min; Claim kept, nothing released.
- 1797904761 | plan --amend | JoahanMorales/JoahanMorales | amended: UAK-456 Paths: kit/.uak/bin/lib/tx.sh#identity_case_check, kit/.uak/bin/uak-coordination#coord_event, kit/.uak/

Global next step: available P0; else review PRs, tests, demo, rehearsal.
Why: bounded snapshot to resume without rereading history.
