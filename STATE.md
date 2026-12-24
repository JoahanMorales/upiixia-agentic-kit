# STATE

Phase: execution
Updated: 1798080559
AVAILABLE: (56; last 12) ... UAK-469 UAK-471 UAK-472 UAK-473 UAK-474 UAK-475 UAK-476 UAK-481 UAK-483 UAK-488 UAK-489 UAK-330 
CLAIMED: (33; last 12) ... UAK-432 UAK-436 UAK-445 UAK-454 UAK-455 UAK-461 UAK-463 UAK-465 UAK-470 UAK-484 UAK-485 UAK-486 
BLOCKED: -
REVIEW: UAK-346 UAK-397 UAK-414 UAK-487 UAK-490 UAK-491 
INTEGRATED: (343; last 12) ... UAK-449 UAK-451 UAK-452 UAK-453 UAK-456 UAK-459 UAK-462 UAK-477 UAK-478 UAK-479 UAK-480 UAK-482 
CANCELLED: UAK-002 UAK-005 UAK-149 

Claims (first 24; status --task ID shows detail):
UAK-346 | REVIEW | kit-a104 | until 1797683181
UAK-357 | CLAIMED | codex-mac | until 1798073602 (EXPIRED: release --expired --read-summary TOKEN)
UAK-359 | CLAIMED | codex-mac | until 1798075300 (EXPIRED: release --expired --read-summary TOKEN)
UAK-363 | CLAIMED | codex-mac | until 1798073589 (EXPIRED: release --expired --read-summary TOKEN)
UAK-386 | CLAIMED | codex-mac | until 1798080232 (EXPIRED: release --expired --read-summary TOKEN)
UAK-391 | CLAIMED | codex-mac | until 1798073608 (EXPIRED: release --expired --read-summary TOKEN)
UAK-392 | CLAIMED | codex-mac | until 1798075924 (EXPIRED: release --expired --read-summary TOKEN)
UAK-393 | CLAIMED | codex-mac | until 1798076889 (EXPIRED: release --expired --read-summary TOKEN)
UAK-394 | CLAIMED | codex-mac | until 1798081170
UAK-396 | CLAIMED | codex-mac | until 1798075930 (EXPIRED: release --expired --read-summary TOKEN)
UAK-397 | REVIEW | codex-mac | until 1798062923
UAK-399 | CLAIMED | codex-mac | until 1798077472 (EXPIRED: release --expired --read-summary TOKEN)
UAK-401 | CLAIMED | codex-mac | until 1798076254 (EXPIRED: release --expired --read-summary TOKEN)
UAK-403 | CLAIMED | codex-mac | until 1798078977 (EXPIRED: release --expired --read-summary TOKEN)
UAK-406 | CLAIMED | codex-mac | until 1798077480 (EXPIRED: release --expired --read-summary TOKEN)
UAK-414 | REVIEW | kit-a129 | until 1798156201
UAK-415 | CLAIMED | codex-mac | until 1798068748 (EXPIRED: release --expired --read-summary TOKEN)
UAK-422 | CLAIMED | codex-mac | until 1798063047 (EXPIRED: release --expired --read-summary TOKEN)
UAK-423 | CLAIMED | kit-a128 | until 1798089604
UAK-424 | CLAIMED | codex-mac | until 1798077674 (EXPIRED: release --expired --read-summary TOKEN)
UAK-427 | CLAIMED | codex-mac | until 1798073627 (EXPIRED: release --expired --read-summary TOKEN)
UAK-428 | CLAIMED | codex-mac | until 1798081336
UAK-429 | CLAIMED | codex-mac | until 1798078983 (EXPIRED: release --expired --read-summary TOKEN)
UAK-431 | CLAIMED | codex-mac | until 1798067496 (EXPIRED: release --expired --read-summary TOKEN)

Blockers: BLOCKED tasks; use status --task ID --summary.
Current decisions (last 5):
- 1798079233 | deadline lease/UAK-403/1798078977 | REQUIRES_RECOVERY | Claim kept; read the summary and use release --expired --read-summary. No work is deleted.
- 1798079233 | deadline lease/UAK-429/1798078983 | REQUIRES_RECOVERY | Claim kept; read the summary and use release --expired --read-summary. No work is deleted.
- 1798080106 | plan --amend | JoahanMorales/JoahanMorales | amended: UAK-445 Paths: kit/.uak/bin/lib/review-merge.sh#merge_run_gate,#rm_coord_mutate, kit/.uak/tests/test_merge_one_
- 1798080559 | deadline lease/UAK-386/1798080232 | REQUIRES_RECOVERY | Claim kept; read the summary and use release --expired --read-summary. No work is deleted.
- 1798080559 | deadline lease/UAK-436/1798080226 | REQUIRES_RECOVERY | Claim kept; read the summary and use release --expired --read-summary. No work is deleted.

Global next step: available P0; else review PRs, tests, demo, rehearsal.
Why: bounded snapshot to resume without rereading history.
