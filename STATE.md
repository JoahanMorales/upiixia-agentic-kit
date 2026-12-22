# STATE

Phase: execution
Updated: 1797936145
AVAILABLE: (94; last 12) ... UAK-472 UAK-473 UAK-474 UAK-475 UAK-476 UAK-478 UAK-479 UAK-481 UAK-482 UAK-483 UAK-484 UAK-330 
CLAIMED: UAK-363 UAK-376 UAK-381 UAK-382 UAK-397 UAK-400 UAK-435 UAK-442 UAK-444 UAK-449 UAK-453 UAK-470 
BLOCKED: -
REVIEW: UAK-346 UAK-351 UAK-387 UAK-398 UAK-456 UAK-462 UAK-477 UAK-480 
INTEGRATED: (317; last 12) ... UAK-375 UAK-377 UAK-380 UAK-383 UAK-384 UAK-438 UAK-440 UAK-441 UAK-447 UAK-448 UAK-451 UAK-452 
CANCELLED: UAK-002 UAK-005 UAK-149 

Claims (first 24; status --task ID shows detail):
UAK-346 | REVIEW | kit-a104 | until 1797683181
UAK-351 | REVIEW | kit-a110 | until 1798005196
UAK-363 | CLAIMED | codex-mac | until 1797943272
UAK-376 | CLAIMED | kit-a97 | until 1798008047
UAK-381 | CLAIMED | kit-a116 | until 1798014423
UAK-382 | CLAIMED | kit-a107 | until 1798010766
UAK-387 | REVIEW | kit-a112 | until 1798018921
UAK-397 | CLAIMED | codex-mac | until 1797943296
UAK-398 | REVIEW | kit-a108 | until 1798005975
UAK-400 | CLAIMED | kit-a109 | until 1798005851
UAK-435 | CLAIMED | codex-mac | until 1797943318
UAK-442 | CLAIMED | kit-a117 | until 1797932855 (EXPIRED: release --expired --read-summary TOKEN)
UAK-444 | CLAIMED | kit-a119 | until 1798017547
UAK-449 | CLAIMED | kit-a118 | until 1797932838 (EXPIRED: release --expired --read-summary TOKEN)
UAK-453 | CLAIMED | kit-a114 | until 1798021466
UAK-456 | REVIEW | kit-a115 | until 1798016493
UAK-462 | REVIEW | kit-a120 | until 1798013801
UAK-470 | CLAIMED | codex-mac | until 1797943945
UAK-477 | REVIEW | kit-a121 | until 1798020275
UAK-480 | REVIEW | kit-a122 | until 1798018109

Blockers: BLOCKED tasks; use status --task ID --summary.
Current decisions (last 5):
- 1797933925 | deadline lease/UAK-449/1797932838 | REQUIRES_RECOVERY | Claim kept; read the summary and use release --expired --read-summary. No work is deleted.
- 1797933925 | deadline abandoned/UAK-442.lease/1797932855 | ABANDONED | UAK-442 abandoned: lease expired 17 min ago; Claim kept, nothing released.
- 1797933925 | deadline abandoned/UAK-449.lease/1797932838 | ABANDONED | UAK-449 abandoned: lease expired 18 min ago; Claim kept, nothing released.
- 1797933925 | deadline abandoned/UAK-462.rejected/1797927821 | ABANDONED | UAK-462 abandoned: owner kit-a120 not seen for 108 min; Claim kept, nothing released.
- 1797936145 | plan --amend | JoahanMorales/JoahanMorales | amended: UAK-453 Paths: kit/.uak/bin/lib/status.sh#print_digest,#new:digest_waiting, kit/.uak/tests/test_digest_waiting.

Global next step: available P0; else review PRs, tests, demo, rehearsal.
Why: bounded snapshot to resume without rereading history.
