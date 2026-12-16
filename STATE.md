# STATE

Phase: execution
Updated: 1797451301
AVAILABLE: (108; last 12) ... UAK-458 UAK-459 UAK-460 UAK-461 UAK-462 UAK-463 UAK-464 UAK-465 UAK-466 UAK-467 UAK-468 UAK-469 
CLAIMED: UAK-330 UAK-337 UAK-338 UAK-340 UAK-341 UAK-375 UAK-380 UAK-438 UAK-440 UAK-441 UAK-447 UAK-448 UAK-452 
BLOCKED: -
REVIEW: UAK-334 UAK-336 
INTEGRATED: (293; last 12) ... UAK-320 UAK-321 UAK-322 UAK-323 UAK-324 UAK-325 UAK-326 UAK-327 UAK-328 UAK-329 UAK-331 UAK-332 
CANCELLED: UAK-002 UAK-005 UAK-149 

Claims (first 24; status --task ID shows detail):
UAK-330 | CLAIMED | kit-a81 | until 1796658516 (EXPIRED: release --expired --read-summary TOKEN)
UAK-334 | REVIEW | kit-a85 | until 1797536520
UAK-336 | REVIEW | kit-a86 | until 1797536529
UAK-337 | CLAIMED | kit-a87 | until 1797461413
UAK-338 | CLAIMED | kit-a94 | until 1797465046
UAK-340 | CLAIMED | kit-a95 | until 1797464983
UAK-341 | CLAIMED | kit-a96 | until 1797465029
UAK-375 | CLAIMED | kit-a83 | until 1797461418
UAK-380 | CLAIMED | kit-a84 | until 1797461433
UAK-438 | CLAIMED | kit-a88 | until 1797461802
UAK-440 | CLAIMED | kit-a89 | until 1797464987
UAK-441 | CLAIMED | kit-a90 | until 1797464998
UAK-447 | CLAIMED | kit-a91 | until 1797465039
UAK-448 | CLAIMED | kit-a93 | until 1797465008
UAK-452 | CLAIMED | kit-a92 | until 1797465021

Blockers: BLOCKED tasks; use status --task ID --summary.
Current decisions (last 5):
- 1797373637 | plan | JoahanMorales/JoahanMorales | tasks added: UAK-334 UAK-335 UAK-336 UAK-337 UAK-338 UAK-339 UAK-340 UAK-341 UAK-342 UAK-343 UAK-344 UAK-345 UAK-346 UAK-347 UAK
- 1797450455 | plan | JoahanMorales/JoahanMorales | tasks added: UAK-440 UAK-441 UAK-442 UAK-443 UAK-444 UAK-445 UAK-446 UAK-447 UAK-448 UAK-449 UAK-450 UAK-451 UAK-452 UAK-453 UAK
- 1797451165 | extend UAK-340 | kit-a95 | +kit/.uak/docs/CLI.md#new:row:outside-pilot | Why: lint requires every result code in the Result codes table; outside-pilot is new
- 1797451289 | plan --amend | JoahanMorales/JoahanMorales | amended: UAK-448 Paths: kit/.uak/bin/lib/lint.sh#lint_tests_named, kit/.uak/tests/test_lint_tests_have_a_place.py, kit/.
- 1797451301 | allow | JoahanMorales | test change: UAK-448 | Why: test_lint_large_backlog.py::lint_output_is_unchanged compares lint's output with a golden text; its fixture names

Global next step: available P0; else review PRs, tests, demo, rehearsal.
Why: bounded snapshot to resume without rereading history.
