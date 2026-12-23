# STATE

Phase: execution
Updated: 1798065452
AVAILABLE: (60; last 12) ... UAK-474 UAK-475 UAK-476 UAK-481 UAK-483 UAK-485 UAK-486 UAK-487 UAK-488 UAK-489 UAK-491 UAK-330 
CLAIMED: (35; last 12) ... UAK-436 UAK-445 UAK-454 UAK-455 UAK-461 UAK-463 UAK-465 UAK-470 UAK-478 UAK-479 UAK-484 UAK-490 
BLOCKED: -
REVIEW: (20; last 12) ... UAK-400 UAK-405 UAK-408 UAK-416 UAK-423 UAK-435 UAK-442 UAK-449 UAK-453 UAK-459 UAK-462 UAK-482 
INTEGRATED: (323; last 12) ... UAK-398 UAK-438 UAK-440 UAK-441 UAK-444 UAK-447 UAK-448 UAK-451 UAK-452 UAK-456 UAK-477 UAK-480 
CANCELLED: UAK-002 UAK-005 UAK-149 

Claims (first 24; status --task ID shows detail):
UAK-346 | REVIEW | kit-a104 | until 1797683181
UAK-350 | REVIEW | kit-a125 | until 1798111882
UAK-353 | REVIEW | codex-mac | until 1798070807
UAK-357 | CLAIMED | codex-mac | until 1798073602
UAK-359 | CLAIMED | codex-mac | until 1798075300
UAK-363 | CLAIMED | codex-mac | until 1798073589
UAK-376 | REVIEW | kit-a97 | until 1798108244
UAK-379 | CLAIMED | kit-a126 | until 1798037278 (EXPIRED: release --expired --read-summary TOKEN)
UAK-381 | REVIEW | kit-a116 | until 1798071510
UAK-382 | REVIEW | kit-a107 | until 1798038226
UAK-386 | CLAIMED | codex-mac | until 1798068123
UAK-387 | REVIEW | kit-a112 | until 1798055006
UAK-391 | CLAIMED | codex-mac | until 1798073608
UAK-392 | CLAIMED | codex-mac | until 1798075924
UAK-393 | CLAIMED | codex-mac | until 1798076889
UAK-394 | CLAIMED | codex-mac | until 1798068774
UAK-396 | CLAIMED | codex-mac | until 1798075930
UAK-397 | REVIEW | codex-mac | until 1798062923
UAK-399 | CLAIMED | codex-mac | until 1798077472
UAK-400 | REVIEW | kit-a109 | until 1798098323
UAK-401 | CLAIMED | codex-mac | until 1798076254
UAK-403 | CLAIMED | codex-mac | until 1798078977
UAK-405 | REVIEW | kit-a133 | until 1798141931
UAK-406 | CLAIMED | codex-mac | until 1798077480

Blockers: BLOCKED tasks; use status --task ID --summary.
Current decisions (last 5):
- 1798065428 | allow | JoahanMorales | test change: UAK-379 | Why: test_settings_research.py: about 27 lines change and 33 dangerous rows are added; approved by the maintainer on 2
- 1798065434 | allow | JoahanMorales | test change: UAK-414 | Why: test_codex_end_to_end.py: two lines change; approved by the maintainer on 2026-12-23
- 1798065440 | allow | JoahanMorales | test change: UAK-445 | Why: test_merge_train.py: three counts of the train (lines 321, 1132, 1169) and their wording; approved by the maintai
- 1798065446 | allow | JoahanMorales | test change: UAK-478 | Why: a case moves from test_adopt_takes_over_nothing.py to test_adopt_check_bound.py; approved by the maintainer on 20
- 1798065452 | allow | JoahanMorales | test change: UAK-479 | Why: test_v592.py counter, and up to 3 measures in test_guard_environment_dump.py; approved by the maintainer on 2026-

Global next step: available P0; else review PRs, tests, demo, rehearsal.
Why: bounded snapshot to resume without rereading history.
