# STATE

Phase: execution
Updated: 1798164628
AVAILABLE: (25; last 12) ... UAK-434 UAK-457 UAK-458 UAK-460 UAK-466 UAK-468 UAK-471 UAK-473 UAK-474 UAK-475 UAK-488 UAK-330 
CLAIMED: UAK-403 UAK-412 UAK-419 UAK-433 UAK-443 UAK-485 
BLOCKED: -
REVIEW: UAK-346 UAK-354 UAK-361 UAK-362 UAK-388 UAK-399 UAK-413 UAK-424 UAK-450 UAK-463 UAK-467 UAK-470 UAK-476 UAK-494 
INTEGRATED: (396; last 12) ... UAK-480 UAK-481 UAK-482 UAK-483 UAK-484 UAK-486 UAK-487 UAK-489 UAK-490 UAK-491 UAK-492 UAK-493 
CANCELLED: UAK-002 UAK-005 UAK-149 

Claims (first 24; status --task ID shows detail):
UAK-346 | REVIEW | kit-a104 | until 1797683181
UAK-354 | REVIEW | kit-a144 | until 1798248898
UAK-361 | REVIEW | codex-mac | until 1798196330
UAK-362 | REVIEW | codex-mac | until 1798194326
UAK-388 | REVIEW | kit-a174 | until 1798245015
UAK-399 | REVIEW | codex-mac | until 1798193145
UAK-403 | CLAIMED | kit-a183 | until 1798178693
UAK-412 | CLAIMED | kit-a146 | until 1798233533
UAK-413 | REVIEW | kit-a151 | until 1798233561
UAK-419 | CLAIMED | kit-a179 | until 1798175533
UAK-424 | REVIEW | codex-mac | until 1798193883
UAK-433 | CLAIMED | kit-a182 | until 1798249351
UAK-443 | CLAIMED | kit-a171 | until 1798174413
UAK-450 | REVIEW | kit-a178 | until 1798250726
UAK-463 | REVIEW | codex-mac | until 1798194481
UAK-467 | REVIEW | kit-a177 | until 1798249413
UAK-470 | REVIEW | codex-mac | until 1798196096
UAK-476 | REVIEW | kit-a164 | until 1798238880
UAK-485 | CLAIMED | kit-a137 | until 1798242856
UAK-494 | REVIEW | kit-a148 | until 1798220154

Blockers: BLOCKED tasks; use status --task ID --summary.
Current decisions (last 5):
- 1798163120 | plan --amend | JoahanMorales/JoahanMorales | amended: UAK-419 Paths: kit/.uak/bin/lib/done.sh#integrate_normal,#integrate_new_record,#integrate_unreviewed_record,#in
- 1798163240 | plan --amend | JoahanMorales/JoahanMorales | amended: UAK-443 Paths: kit/.uak/bin/bb#publish, kit/.uak/bin/tokens#publish_rows, kit/.uak/docs/CLI.md#new:row:claims-b
- 1798163256 | allow | JoahanMorales | test change: UAK-443 | Why: eleven existing tests read the published black box, ledger and token rows from the branch claims-box instead of c
- 1798164050 | plan --amend | JoahanMorales/JoahanMorales | amended: UAK-443 Paths: kit/.uak/bin/bb, kit/.uak/bin/tokens, kit/.uak/docs/BLACKBOX.md, kit/.uak/docs/CLI.md#new:row:cl
- 1798164628 | plan --amend | JoahanMorales/JoahanMorales | amended: UAK-433 Paths: scripts/codex_proof_steps/e2e.py#run,#report, kit/.uak/tests/test_codex_end_to_end.py, kit/.uak/

Global next step: available P0; else review PRs, tests, demo, rehearsal.
Why: bounded snapshot to resume without rereading history.
