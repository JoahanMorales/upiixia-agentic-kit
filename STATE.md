# STATE

Phase: execution
Updated: 1797991038
AVAILABLE: (64; last 12) ... UAK-468 UAK-469 UAK-471 UAK-472 UAK-473 UAK-474 UAK-475 UAK-476 UAK-481 UAK-482 UAK-483 UAK-330 
CLAIMED: (32; last 12) ... UAK-432 UAK-435 UAK-436 UAK-454 UAK-455 UAK-461 UAK-463 UAK-465 UAK-470 UAK-478 UAK-479 UAK-484 
BLOCKED: -
REVIEW: UAK-346 UAK-353 UAK-376 UAK-381 UAK-382 UAK-387 UAK-397 UAK-400 UAK-442 UAK-449 UAK-453 UAK-462 
INTEGRATED: (323; last 12) ... UAK-398 UAK-438 UAK-440 UAK-441 UAK-444 UAK-447 UAK-448 UAK-451 UAK-452 UAK-456 UAK-477 UAK-480 
CANCELLED: UAK-002 UAK-005 UAK-149 

Claims (first 24; status --task ID shows detail):
UAK-346 | REVIEW | kit-a104 | until 1797683181
UAK-353 | REVIEW | codex-mac | until 1798070807
UAK-357 | CLAIMED | codex-mac | until 1798001523
UAK-359 | CLAIMED | codex-mac | until 1798003436
UAK-363 | CLAIMED | codex-mac | until 1798001505
UAK-376 | REVIEW | kit-a97 | until 1798076165
UAK-381 | REVIEW | kit-a116 | until 1798071510
UAK-382 | REVIEW | kit-a107 | until 1798038226
UAK-386 | CLAIMED | codex-mac | until 1797996106
UAK-387 | REVIEW | kit-a112 | until 1798055006
UAK-391 | CLAIMED | codex-mac | until 1798001530
UAK-392 | CLAIMED | codex-mac | until 1798003443
UAK-393 | CLAIMED | codex-mac | until 1798004409
UAK-394 | CLAIMED | codex-mac | until 1797996491
UAK-396 | CLAIMED | codex-mac | until 1798003450
UAK-397 | REVIEW | codex-mac | until 1798062923
UAK-399 | CLAIMED | codex-mac | until 1798004379
UAK-400 | REVIEW | kit-a109 | until 1798076076
UAK-401 | CLAIMED | codex-mac | until 1798003458
UAK-403 | CLAIMED | codex-mac | until 1798005416
UAK-406 | CLAIMED | codex-mac | until 1798004362
UAK-415 | CLAIMED | codex-mac | until 1797996506
UAK-422 | CLAIMED | codex-mac | until 1798001551
UAK-424 | CLAIMED | codex-mac | until 1798004394

Blockers: BLOCKED tasks; use status --task ID --summary.
Current decisions (last 5):
- 1797989962 | UAK-406 | Disable errexit after the ledger write before restoring the status for the original EXIT trap. | Why: A failed command previously cut off cleanup. The prob
- 1797989979 | UAK-399 | Retry MERGE_BUSY for this task with status 3 under the existing time and round bounds. | Why: A busy lock can clear. Human and returned answers must end th
- 1797989994 | UAK-424 | Record the signal and let the watcher stop the server while cleanup runs once. | Why: Interrupting startup and cleanup gave exit -2 in both new cases. Wind
- 1797990009 | UAK-393 | Use the portable directory helper for the warning. Do not touch the old regression until authorized. | Why: The new contract skips none inside chains. The 
- 1797990030 | UAK-454 | Apply the offer window to cached presence only for reoffers. Keep the default picker and the three-offer cap. | Why: Inactive candidates should not consume

Global next step: available P0; else review PRs, tests, demo, rehearsal.
Why: bounded snapshot to resume without rereading history.
