# STATE

Phase: execution
Updated: 1798111219
AVAILABLE: (49; last 12) ... UAK-466 UAK-467 UAK-468 UAK-471 UAK-473 UAK-474 UAK-475 UAK-476 UAK-483 UAK-488 UAK-330 UAK-403 
CLAIMED: UAK-472 UAK-485 UAK-493 
BLOCKED: -
REVIEW: (44; last 12) ... UAK-463 UAK-465 UAK-469 UAK-470 UAK-481 UAK-484 UAK-486 UAK-487 UAK-489 UAK-490 UAK-491 UAK-492 
INTEGRATED: (344; last 12) ... UAK-449 UAK-451 UAK-452 UAK-453 UAK-456 UAK-459 UAK-462 UAK-477 UAK-478 UAK-479 UAK-480 UAK-482 
CANCELLED: UAK-002 UAK-005 UAK-149 

Claims (first 24; status --task ID shows detail):
UAK-346 | REVIEW | kit-a104 | until 1797683181
UAK-355 | REVIEW | kit-a141 | until 1798169670
UAK-357 | REVIEW | codex-mac | until 1798192754
UAK-359 | REVIEW | codex-mac | until 1798192885
UAK-361 | REVIEW | codex-mac | until 1798196330
UAK-362 | REVIEW | codex-mac | until 1798194326
UAK-363 | REVIEW | codex-mac | until 1798192584
UAK-386 | REVIEW | codex-mac | until 1798192686
UAK-389 | REVIEW | codex-mac | until 1798194587
UAK-391 | REVIEW | codex-mac | until 1798192795
UAK-392 | REVIEW | codex-mac | until 1798192907
UAK-393 | REVIEW | codex-mac | until 1798191459
UAK-394 | REVIEW | codex-mac | until 1798191252
UAK-396 | REVIEW | codex-mac | until 1798192984
UAK-397 | REVIEW | codex-mac | until 1798191150
UAK-399 | REVIEW | codex-mac | until 1798193145
UAK-401 | REVIEW | codex-mac | until 1798193272
UAK-406 | REVIEW | codex-mac | until 1798191721
UAK-415 | REVIEW | codex-mac | until 1798194618
UAK-422 | REVIEW | codex-mac | until 1798193252
UAK-423 | REVIEW | kit-a128 | until 1798171764
UAK-424 | REVIEW | codex-mac | until 1798193883
UAK-427 | REVIEW | codex-mac | until 1798193959
UAK-428 | REVIEW | codex-mac | until 1798193804

Blockers: BLOCKED tasks; use status --task ID --summary.
Current decisions (last 5):
- 1798108369 | allow | JoahanMorales | test change: UAK-470 | Why: test_adopt_takes_over_nothing.py, two fixtures only and no assertion: the project's .gitignore is committed, and 
- 1798108892 | UAK-470 | Keep the existing branch and draft. Publish only recorded files. Use the two fixture changes authorized in #2434 with all existing assertions intact. | Why
- 1798111095 | UAK-493 | follow-up of UAK-381 by joahanmorales-11: The tag timing case bounds the time by the machine's speed, not by one fixed second | Why: same Paths, no scope c
- 1798111185 | plan --amend | JoahanMorales/JoahanMorales | amended: UAK-493 Paths: kit/.uak/bin/lib/trailers.sh, kit/.uak/tests/test_trailers_more_shapes.py, kit/.uak/tests/timing
- 1798111198 | allow | JoahanMorales | test change: UAK-493 | Why: test_trailers_more_shapes.py, case a_tag_of_megabytes_costs_no_more_than_its_text only: the bound follows the mac

Global next step: available P0; else review PRs, tests, demo, rehearsal.
Why: bounded snapshot to resume without rereading history.
