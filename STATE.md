# STATE

Phase: execution
Updated: 1798003479
AVAILABLE: (64; last 12) ... UAK-468 UAK-469 UAK-471 UAK-472 UAK-473 UAK-474 UAK-475 UAK-476 UAK-481 UAK-482 UAK-483 UAK-330 
CLAIMED: (31; last 12) ... UAK-431 UAK-432 UAK-436 UAK-454 UAK-455 UAK-461 UAK-463 UAK-465 UAK-470 UAK-478 UAK-479 UAK-484 
BLOCKED: -
REVIEW: UAK-346 UAK-353 UAK-376 UAK-381 UAK-382 UAK-387 UAK-397 UAK-400 UAK-435 UAK-442 UAK-449 UAK-453 UAK-462 
INTEGRATED: (323; last 12) ... UAK-398 UAK-438 UAK-440 UAK-441 UAK-444 UAK-447 UAK-448 UAK-451 UAK-452 UAK-456 UAK-477 UAK-480 
CANCELLED: UAK-002 UAK-005 UAK-149 

Claims (first 24; status --task ID shows detail):
UAK-346 | REVIEW | kit-a104 | until 1797683181
UAK-353 | REVIEW | codex-mac | until 1798070807
UAK-357 | CLAIMED | codex-mac | until 1798001523 (EXPIRED: release --expired --read-summary TOKEN)
UAK-359 | CLAIMED | codex-mac | until 1798003436 (EXPIRED: release --expired --read-summary TOKEN)
UAK-363 | CLAIMED | codex-mac | until 1798001505 (EXPIRED: release --expired --read-summary TOKEN)
UAK-376 | REVIEW | kit-a97 | until 1798089879
UAK-381 | REVIEW | kit-a116 | until 1798071510
UAK-382 | REVIEW | kit-a107 | until 1798038226
UAK-386 | CLAIMED | codex-mac | until 1798005446
UAK-387 | REVIEW | kit-a112 | until 1798055006
UAK-391 | CLAIMED | codex-mac | until 1798001530 (EXPIRED: release --expired --read-summary TOKEN)
UAK-392 | CLAIMED | codex-mac | until 1798003443 (EXPIRED: release --expired --read-summary TOKEN)
UAK-393 | CLAIMED | codex-mac | until 1798004409
UAK-394 | CLAIMED | codex-mac | until 1798005494
UAK-396 | CLAIMED | codex-mac | until 1798003450 (EXPIRED: release --expired --read-summary TOKEN)
UAK-397 | REVIEW | codex-mac | until 1798062923
UAK-399 | CLAIMED | codex-mac | until 1798004379
UAK-400 | REVIEW | kit-a109 | until 1798078741
UAK-401 | CLAIMED | codex-mac | until 1798003458 (EXPIRED: release --expired --read-summary TOKEN)
UAK-403 | CLAIMED | codex-mac | until 1798005416
UAK-406 | CLAIMED | codex-mac | until 1798004362
UAK-415 | CLAIMED | codex-mac | until 1798005537
UAK-422 | CLAIMED | codex-mac | until 1798001551 (EXPIRED: release --expired --read-summary TOKEN)
UAK-424 | CLAIMED | codex-mac | until 1798004394

Blockers: BLOCKED tasks; use status --task ID --summary.
Current decisions (last 5):
- 1797991250 | UAK-435 | Wait for the final ci job on the original head to finish before pushing the timing-only change. | Why: The timing rule rounds the maximum plus two seconds 
- 1797991620 | plan --amend | JoahanMorales/JoahanMorales | amended: UAK-376 | Why: scope or criteria fixed before review
- 1797992016 | UAK-435 | The only delta from the Mac package-tested head is test_agent_process_limits.txt with ci 4 and windows 3. | Why: Measured 1.2 s Linux and 0.1 s Windows. Th
- 1797994731 | plan --amend | JoahanMorales/JoahanMorales | amended: UAK-393 UAK-394 Paths: kit/.uak/bin/lib/done.sh#integrate_mutate, kit/.uak/tests/test_integrate_hint_first_pare
- 1797998358 | plan --amend | JoahanMorales/JoahanMorales | amended: UAK-376 | Why: scope or criteria fixed before review

Global next step: available P0; else review PRs, tests, demo, rehearsal.
Why: bounded snapshot to resume without rereading history.
