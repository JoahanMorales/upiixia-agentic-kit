# STATE

Phase: execution
Updated: 1797461994
AVAILABLE: (108; last 12) ... UAK-458 UAK-459 UAK-460 UAK-461 UAK-462 UAK-463 UAK-464 UAK-465 UAK-466 UAK-467 UAK-468 UAK-469 
CLAIMED: UAK-330 UAK-338 UAK-438 UAK-440 UAK-452 
BLOCKED: -
REVIEW: UAK-334 UAK-336 UAK-337 UAK-340 UAK-341 UAK-375 UAK-380 UAK-441 UAK-447 UAK-448 
INTEGRATED: (293; last 12) ... UAK-320 UAK-321 UAK-322 UAK-323 UAK-324 UAK-325 UAK-326 UAK-327 UAK-328 UAK-329 UAK-331 UAK-332 
CANCELLED: UAK-002 UAK-005 UAK-149 

Claims (first 24; status --task ID shows detail):
UAK-330 | CLAIMED | kit-a81 | until 1796658516 (EXPIRED: release --expired --read-summary TOKEN)
UAK-334 | REVIEW | kit-a85 | until 1797540193
UAK-336 | REVIEW | kit-a86 | until 1797546026
UAK-337 | REVIEW | kit-a87 | until 1797543769
UAK-338 | CLAIMED | kit-a94 | until 1797465046
UAK-340 | REVIEW | kit-a95 | until 1797547502
UAK-341 | REVIEW | kit-a96 | until 1797547120
UAK-375 | REVIEW | kit-a83 | until 1797538311
UAK-380 | REVIEW | kit-a84 | until 1797539716
UAK-438 | CLAIMED | kit-a88 | until 1797461802 (EXPIRED: release --expired --read-summary TOKEN)
UAK-440 | CLAIMED | kit-a89 | until 1797542753
UAK-441 | REVIEW | kit-a90 | until 1797547360
UAK-447 | REVIEW | kit-a91 | until 1797548105
UAK-448 | REVIEW | kit-a93 | until 1797542568
UAK-452 | CLAIMED | kit-a92 | until 1797465021

Blockers: BLOCKED tasks; use status --task ID --summary.
Current decisions (last 5):
- 1797451289 | plan --amend | JoahanMorales/JoahanMorales | amended: UAK-448 Paths: kit/.uak/bin/lib/lint.sh#lint_tests_named, kit/.uak/tests/test_lint_tests_have_a_place.py, kit/.
- 1797451301 | allow | JoahanMorales | test change: UAK-448 | Why: test_lint_large_backlog.py::lint_output_is_unchanged compares lint's output with a golden text; its fixture names
- 1797455189 | plan --amend | JoahanMorales/JoahanMorales | amended: UAK-452 Paths: kit/.uak/bin/uak-coordination#coord_tick_mutate,#coord_next, kit/.uak/docs/WHY.md#new:row:UAK-45
- 1797456774 | plan --amend | JoahanMorales/JoahanMorales | amended: UAK-440 | Why: scope or criteria fixed before review
- 1797460947 | plan --amend | JoahanMorales/JoahanMorales | amended: UAK-441 Paths: kit/.uak/bin/lib/tx.sh#transaction, kit/.uak/docs/CLI.md#new:row:UAK_TX_SECONDS, kit/.uak/docs/W

Global next step: available P0; else review PRs, tests, demo, rehearsal.
Why: bounded snapshot to resume without rereading history.
