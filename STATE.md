# STATE

Phase: execution
Updated: 1798114265
AVAILABLE: (46; last 12) ... UAK-466 UAK-467 UAK-468 UAK-471 UAK-473 UAK-474 UAK-475 UAK-476 UAK-483 UAK-488 UAK-330 UAK-403 
CLAIMED: UAK-412 UAK-418 UAK-464 UAK-472 UAK-494 
BLOCKED: -
REVIEW: (46; last 12) ... UAK-469 UAK-470 UAK-481 UAK-484 UAK-485 UAK-486 UAK-487 UAK-489 UAK-490 UAK-491 UAK-492 UAK-493 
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
UAK-412 | CLAIMED | kit-a146 | until 1798127407
UAK-415 | REVIEW | codex-mac | until 1798194618
UAK-418 | CLAIMED | kit-a147 | until 1798127383
UAK-422 | REVIEW | codex-mac | until 1798193252
UAK-423 | REVIEW | kit-a128 | until 1798171764
UAK-424 | REVIEW | codex-mac | until 1798193883

Blockers: BLOCKED tasks; use status --task ID --summary.
Current decisions (last 5):
- 1798112902 | allow | JoahanMorales | test change: UAK-427 | Why: test_setup_wizard.py: request waits 30 s instead of 10, and the helper's exit shuts down only a live thread and a
- 1798113734 | UAK-494 | follow-up of UAK-327 by joahanmorales-11: The guard reads what follows a quoted here-document whose last line ends in a backslash | Why: same Paths, no sco
- 1798113739 | plan --amend | JoahanMorales/JoahanMorales | amended: UAK-494 Paths: kit/.uak/bin/guard#check_bash,#new:hooks_path_off, kit/.uak/tests/test_guard_hooks_path.py, kit/
- 1798114239 | plan --amend | JoahanMorales/JoahanMorales | amended: UAK-418 Paths: kit/.uak/bin/uak#new:block:unknown-command, kit/.uak/tests/test_unknown_command_clean.py, kit/.u
- 1798114252 | allow | JoahanMorales | test change: UAK-418 | Why: test_v511.py, one line: the unknown word is expected cleaned (backslash and quote kept, control characters gone) 

Global next step: available P0; else review PRs, tests, demo, rehearsal.
Why: bounded snapshot to resume without rereading history.
