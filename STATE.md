# STATE

Phase: execution
Updated: 1798024490
AVAILABLE: (58; last 12) ... UAK-467 UAK-468 UAK-469 UAK-471 UAK-472 UAK-473 UAK-474 UAK-475 UAK-476 UAK-481 UAK-483 UAK-330 
CLAIMED: (35; last 12) ... UAK-431 UAK-432 UAK-436 UAK-454 UAK-455 UAK-461 UAK-463 UAK-465 UAK-470 UAK-478 UAK-479 UAK-484 
BLOCKED: -
REVIEW: UAK-346 UAK-350 UAK-353 UAK-376 UAK-381 UAK-382 UAK-387 UAK-397 UAK-400 UAK-435 UAK-442 UAK-449 UAK-453 UAK-462 UAK-482 
INTEGRATED: (323; last 12) ... UAK-398 UAK-438 UAK-440 UAK-441 UAK-444 UAK-447 UAK-448 UAK-451 UAK-452 UAK-456 UAK-477 UAK-480 
CANCELLED: UAK-002 UAK-005 UAK-149 

Claims (first 24; status --task ID shows detail):
UAK-346 | REVIEW | kit-a104 | until 1797683181
UAK-350 | REVIEW | kit-a125 | until 1798105930
UAK-353 | REVIEW | codex-mac | until 1798070807
UAK-357 | CLAIMED | codex-mac | until 1798020193 (EXPIRED: release --expired --read-summary TOKEN)
UAK-359 | CLAIMED | codex-mac | until 1798020234 (EXPIRED: release --expired --read-summary TOKEN)
UAK-363 | CLAIMED | codex-mac | until 1798020177 (EXPIRED: release --expired --read-summary TOKEN)
UAK-376 | REVIEW | kit-a97 | until 1798108244
UAK-379 | CLAIMED | kit-a126 | until 1798037278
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
UAK-406 | CLAIMED | codex-mac | until 1798023765 (EXPIRED: release --expired --read-summary TOKEN)
UAK-408 | CLAIMED | kit-a127 | until 1798037298

Blockers: BLOCKED tasks; use status --task ID --summary.
Current decisions (last 5):
- 1798022871 | deadline lease/UAK-393/1798022812 | REQUIRES_RECOVERY | Claim kept; read the summary and use release --expired --read-summary. No work is deleted.
- 1798023336 | plan --amend | JoahanMorales/JoahanMorales | amended: UAK-379 Paths: kit/.uak/settings/settings.sprint.json, kit/.uak/settings/settings.marathon.json, kit/.uak/docs/
- 1798023367 | deadline lease/UAK-454/1798023126 | REQUIRES_RECOVERY | Claim kept; read the summary and use release --expired --read-summary. No work is deleted.
- 1798023558 | deadline lease/UAK-399/1798023440 | REQUIRES_RECOVERY | Claim kept; read the summary and use release --expired --read-summary. No work is deleted.
- 1798024490 | plan --amend | JoahanMorales/JoahanMorales | amended: UAK-414 Paths: scripts/codex_proof_steps/e2e.py#uak_env,#session,#build_fixture,#forge_ready,#clean_words, kit/

Global next step: available P0; else review PRs, tests, demo, rehearsal.
Why: bounded snapshot to resume without rereading history.
