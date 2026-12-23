# STATE

Phase: execution
Updated: 1798040655
AVAILABLE: (54; last 12) ... UAK-467 UAK-468 UAK-469 UAK-471 UAK-472 UAK-473 UAK-474 UAK-475 UAK-476 UAK-481 UAK-483 UAK-330 
CLAIMED: (34; last 12) ... UAK-432 UAK-436 UAK-445 UAK-454 UAK-455 UAK-461 UAK-463 UAK-465 UAK-470 UAK-478 UAK-479 UAK-484 
BLOCKED: -
REVIEW: (20; last 12) ... UAK-400 UAK-405 UAK-408 UAK-416 UAK-423 UAK-435 UAK-442 UAK-449 UAK-453 UAK-459 UAK-462 UAK-482 
INTEGRATED: (323; last 12) ... UAK-398 UAK-438 UAK-440 UAK-441 UAK-444 UAK-447 UAK-448 UAK-451 UAK-452 UAK-456 UAK-477 UAK-480 
CANCELLED: UAK-002 UAK-005 UAK-149 

Claims (first 24; status --task ID shows detail):
UAK-346 | REVIEW | kit-a104 | until 1797683181
UAK-350 | REVIEW | kit-a125 | until 1798111882
UAK-353 | REVIEW | codex-mac | until 1798070807
UAK-357 | CLAIMED | codex-mac | until 1798020193 (EXPIRED: release --expired --read-summary TOKEN)
UAK-359 | CLAIMED | codex-mac | until 1798020234 (EXPIRED: release --expired --read-summary TOKEN)
UAK-363 | CLAIMED | codex-mac | until 1798020177 (EXPIRED: release --expired --read-summary TOKEN)
UAK-376 | REVIEW | kit-a97 | until 1798108244
UAK-379 | CLAIMED | kit-a126 | until 1798037278 (EXPIRED: release --expired --read-summary TOKEN)
UAK-381 | REVIEW | kit-a116 | until 1798071510
UAK-382 | REVIEW | kit-a107 | until 1798038226
UAK-386 | CLAIMED | codex-mac | until 1798023827 (EXPIRED: release --expired --read-summary TOKEN)
UAK-387 | REVIEW | kit-a112 | until 1798055006
UAK-391 | CLAIMED | codex-mac | until 1798020201 (EXPIRED: release --expired --read-summary TOKEN)
UAK-392 | CLAIMED | codex-mac | until 1798020405 (EXPIRED: release --expired --read-summary TOKEN)
UAK-393 | CLAIMED | codex-mac | until 1798022812 (EXPIRED: release --expired --read-summary TOKEN)
UAK-394 | CLAIMED | codex-mac | until 1798023858 (EXPIRED: release --expired --read-summary TOKEN)
UAK-396 | CLAIMED | codex-mac | until 1798003450 (EXPIRED: release --expired --read-summary TOKEN)
UAK-397 | REVIEW | codex-mac | until 1798062923
UAK-399 | CLAIMED | codex-mac | until 1798023440 (EXPIRED: release --expired --read-summary TOKEN)
UAK-400 | REVIEW | kit-a109 | until 1798098323
UAK-401 | CLAIMED | codex-mac | until 1798003458 (EXPIRED: release --expired --read-summary TOKEN)
UAK-403 | CLAIMED | codex-mac | until 1798023787 (EXPIRED: release --expired --read-summary TOKEN)
UAK-405 | REVIEW | kit-a133 | until 1798127055
UAK-406 | CLAIMED | codex-mac | until 1798023765 (EXPIRED: release --expired --read-summary TOKEN)

Blockers: BLOCKED tasks; use status --task ID --summary.
Current decisions (last 5):
- 1798025303 | deadline lease/UAK-463/1798025212 | REQUIRES_RECOVERY | Claim kept; read the summary and use release --expired --read-summary. No work is deleted.
- 1798025303 | deadline lease/UAK-465/1798025197 | REQUIRES_RECOVERY | Claim kept; read the summary and use release --expired --read-summary. No work is deleted.
- 1798026486 | plan --amend | JoahanMorales/JoahanMorales | amended: UAK-354 Paths: kit/.uak/bin/lib/review-merge.sh#register_reviewer_mutate,#review_mutate,#new:unregister_reviewe
- 1798027747 | plan --amend | JoahanMorales/JoahanMorales | amended: UAK-459 | Why: scope or criteria fixed before review
- 1798032420 | plan --amend | JoahanMorales/JoahanMorales | amended: UAK-445 Paths: kit/.uak/bin/lib/review-merge.sh#merge_run_gate,#rm_coord_mutate, kit/.uak/tests/test_merge_one_

Global next step: available P0; else review PRs, tests, demo, rehearsal.
Why: bounded snapshot to resume without rereading history.
