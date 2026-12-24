# STATE

Phase: execution
Updated: 1798084921
AVAILABLE: (53; last 12) ... UAK-467 UAK-468 UAK-469 UAK-471 UAK-472 UAK-473 UAK-474 UAK-475 UAK-476 UAK-483 UAK-488 UAK-330 
CLAIMED: (35; last 12) ... UAK-445 UAK-454 UAK-455 UAK-461 UAK-463 UAK-465 UAK-470 UAK-481 UAK-484 UAK-485 UAK-486 UAK-489 
BLOCKED: -
REVIEW: UAK-346 UAK-355 UAK-397 UAK-414 UAK-487 UAK-490 UAK-491 
INTEGRATED: (343; last 12) ... UAK-449 UAK-451 UAK-452 UAK-453 UAK-456 UAK-459 UAK-462 UAK-477 UAK-478 UAK-479 UAK-480 UAK-482 
CANCELLED: UAK-002 UAK-005 UAK-149 

Claims (first 24; status --task ID shows detail):
UAK-346 | REVIEW | kit-a104 | until 1797683181
UAK-355 | REVIEW | kit-a141 | until 1798169670
UAK-357 | CLAIMED | codex-mac | until 1798073602 (EXPIRED: release --expired --read-summary TOKEN)
UAK-359 | CLAIMED | codex-mac | until 1798075300 (EXPIRED: release --expired --read-summary TOKEN)
UAK-363 | CLAIMED | codex-mac | until 1798073589 (EXPIRED: release --expired --read-summary TOKEN)
UAK-386 | CLAIMED | codex-mac | until 1798080232 (EXPIRED: release --expired --read-summary TOKEN)
UAK-391 | CLAIMED | codex-mac | until 1798073608 (EXPIRED: release --expired --read-summary TOKEN)
UAK-392 | CLAIMED | codex-mac | until 1798075924 (EXPIRED: release --expired --read-summary TOKEN)
UAK-393 | CLAIMED | codex-mac | until 1798076889 (EXPIRED: release --expired --read-summary TOKEN)
UAK-394 | CLAIMED | codex-mac | until 1798081170 (EXPIRED: release --expired --read-summary TOKEN)
UAK-396 | CLAIMED | codex-mac | until 1798075930 (EXPIRED: release --expired --read-summary TOKEN)
UAK-397 | REVIEW | codex-mac | until 1798062923
UAK-399 | CLAIMED | codex-mac | until 1798077472 (EXPIRED: release --expired --read-summary TOKEN)
UAK-401 | CLAIMED | codex-mac | until 1798076254 (EXPIRED: release --expired --read-summary TOKEN)
UAK-403 | CLAIMED | codex-mac | until 1798078977 (EXPIRED: release --expired --read-summary TOKEN)
UAK-406 | CLAIMED | codex-mac | until 1798077480 (EXPIRED: release --expired --read-summary TOKEN)
UAK-414 | REVIEW | kit-a129 | until 1798156201
UAK-415 | CLAIMED | codex-mac | until 1798068748 (EXPIRED: release --expired --read-summary TOKEN)
UAK-422 | CLAIMED | codex-mac | until 1798063047 (EXPIRED: release --expired --read-summary TOKEN)
UAK-423 | CLAIMED | kit-a128 | until 1798089604
UAK-424 | CLAIMED | codex-mac | until 1798077674 (EXPIRED: release --expired --read-summary TOKEN)
UAK-427 | CLAIMED | codex-mac | until 1798073627 (EXPIRED: release --expired --read-summary TOKEN)
UAK-428 | CLAIMED | codex-mac | until 1798081336 (EXPIRED: release --expired --read-summary TOKEN)
UAK-429 | CLAIMED | codex-mac | until 1798078983 (EXPIRED: release --expired --read-summary TOKEN)

Blockers: BLOCKED tasks; use status --task ID --summary.
Current decisions (last 5):
- 1798081985 | plan --amend | JoahanMorales/JoahanMorales | amended: UAK-489 Paths: kit/.uak/bin/lib/tests.sh#tf_findings,#tf_missing_names, kit/.uak/bin/lib/done.sh#test_gate, kit
- 1798082991 | deadline abandoned/UAK-490.rejected/1798077875 | ABANDONED | UAK-490 abandoned: owner kit-a136 not seen for 96 min; Claim kept, nothing released.
- 1798084909 | allow | JoahanMorales | test change: UAK-486 | Why: test_gate_node_next.py only (commit 539bc092e): a copy is expected where a link was
- 1798084915 | allow | JoahanMorales | test change: UAK-423 | Why: test_region_claims.py only: the right end of each function, and one refusal that came from the defect
- 1798084921 | allow | JoahanMorales | test change: UAK-485 | Why: test_guard_ai_trailer_words.py, test_guard_environment_dump.py and test_guard_credential_paths.py only (commit 00

Global next step: available P0; else review PRs, tests, demo, rehearsal.
Why: bounded snapshot to resume without rereading history.
