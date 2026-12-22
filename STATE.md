# STATE

Phase: execution
Updated: 1797916990
AVAILABLE: (90; last 12) ... UAK-459 UAK-460 UAK-461 UAK-462 UAK-463 UAK-464 UAK-465 UAK-466 UAK-467 UAK-468 UAK-469 UAK-330 
CLAIMED: UAK-351 UAK-382 UAK-398 UAK-400 UAK-453 
BLOCKED: -
REVIEW: UAK-346 UAK-352 UAK-376 UAK-387 UAK-451 UAK-456 
INTEGRATED: (315; last 12) ... UAK-356 UAK-375 UAK-377 UAK-380 UAK-383 UAK-384 UAK-438 UAK-440 UAK-441 UAK-447 UAK-448 UAK-452 
CANCELLED: UAK-002 UAK-005 UAK-149 

Claims (first 24; status --task ID shows detail):
UAK-346 | REVIEW | kit-a104 | until 1797683181
UAK-351 | CLAIMED | kit-a110 | until 1797996668
UAK-352 | REVIEW | kit-a111 | until 1797995786
UAK-376 | REVIEW | kit-a97 | until 1797717536
UAK-382 | CLAIMED | kit-a107 | until 1798000153
UAK-387 | REVIEW | kit-a112 | until 1797997248
UAK-398 | CLAIMED | kit-a108 | until 1797916542 (EXPIRED: release --expired --read-summary TOKEN)
UAK-400 | CLAIMED | kit-a109 | until 1797916560 (EXPIRED: release --expired --read-summary TOKEN)
UAK-451 | REVIEW | kit-a113 | until 1797994176
UAK-453 | CLAIMED | kit-a114 | until 1797918277
UAK-456 | REVIEW | kit-a115 | until 1798003390

Blockers: BLOCKED tasks; use status --task ID --summary.
Current decisions (last 5):
- 1797909446 | plan --amend | JoahanMorales/JoahanMorales | amended: UAK-453 Paths: kit/.uak/bin/lib/status.sh#print_digest,#new:digest_waiting, kit/.uak/tests/test_digest_waiting.
- 1797910839 | plan --amend | JoahanMorales/JoahanMorales | amended: UAK-387 Paths: kit/.uak/bin/uak#new:block:uak-env,#new:block:command-help, kit/.uak/bin/lib/core.sh#bad_id, kit
- 1797912339 | plan --amend | JoahanMorales/JoahanMorales | amended: UAK-351 | Why: scope or criteria fixed before review
- 1797913746 | allow | JoahanMorales | test change: UAK-382 | Why: the task itself rewrites this test: counts that grew with every task are replaced by a check of each refusal one 
- 1797916024 | plan --amend | JoahanMorales/JoahanMorales | amended: UAK-382 | Why: scope or criteria fixed before review

Global next step: available P0; else review PRs, tests, demo, rehearsal.
Why: bounded snapshot to resume without rereading history.
