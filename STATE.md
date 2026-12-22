# STATE

Phase: execution
Updated: 1797928896
AVAILABLE: (94; last 12) ... UAK-472 UAK-473 UAK-474 UAK-475 UAK-476 UAK-478 UAK-479 UAK-481 UAK-482 UAK-483 UAK-484 UAK-330 
CLAIMED: UAK-363 UAK-376 UAK-382 UAK-387 UAK-397 UAK-400 UAK-435 UAK-442 UAK-444 UAK-449 UAK-453 UAK-456 UAK-470 UAK-477 UAK-480 
BLOCKED: -
REVIEW: UAK-346 UAK-351 UAK-381 UAK-398 UAK-462 
INTEGRATED: (317; last 12) ... UAK-375 UAK-377 UAK-380 UAK-383 UAK-384 UAK-438 UAK-440 UAK-441 UAK-447 UAK-448 UAK-451 UAK-452 
CANCELLED: UAK-002 UAK-005 UAK-149 

Claims (first 24; status --task ID shows detail):
UAK-346 | REVIEW | kit-a104 | until 1797683181
UAK-351 | REVIEW | kit-a110 | until 1798005196
UAK-363 | CLAIMED | codex-mac | until 1797943272
UAK-376 | CLAIMED | kit-a97 | until 1798008047
UAK-381 | REVIEW | kit-a116 | until 1798014423
UAK-382 | CLAIMED | kit-a107 | until 1798010766
UAK-387 | CLAIMED | kit-a112 | until 1798006312
UAK-397 | CLAIMED | codex-mac | until 1797943296
UAK-398 | REVIEW | kit-a108 | until 1798005975
UAK-400 | CLAIMED | kit-a109 | until 1798005851
UAK-435 | CLAIMED | codex-mac | until 1797941107
UAK-442 | CLAIMED | kit-a117 | until 1797932855
UAK-444 | CLAIMED | kit-a119 | until 1797932846
UAK-449 | CLAIMED | kit-a118 | until 1797932838
UAK-453 | CLAIMED | kit-a114 | until 1798009782
UAK-456 | CLAIMED | kit-a115 | until 1798003390
UAK-462 | REVIEW | kit-a120 | until 1798013801
UAK-470 | CLAIMED | codex-mac | until 1797943247
UAK-477 | CLAIMED | kit-a121 | until 1797939669
UAK-480 | CLAIMED | kit-a122 | until 1797939684

Blockers: BLOCKED tasks; use status --task ID --summary.
Current decisions (last 5):
- 1797927304 | plan --amend | JoahanMorales/JoahanMorales | amended: UAK-330 Paths: kit/.codex/hooks.json, kit/.codex/rules/uak.rules, install.sh#new:block:codex-rules, kit/.uak/bi
- 1797928016 | plan --amend | JoahanMorales/JoahanMorales | amended: UAK-381 Paths: kit/.uak/bin/lib/trailers.sh#TRAILERS_AWK,#trailers_pre_push, kit/.uak/tests/test_trailers_more_
- 1797928847 | UAK-470 | Separate publication from replacement rights on updates | Why: A root file the kit initially placed becomes the team file when its bytes change.
- 1797928872 | UAK-363 | Map the three spellings to working kit commands | Why: Existing help already supplies the actual entry points.
- 1797928896 | UAK-397 | Group diagnostics by path and preserve Git path bytes | Why: One path can have multiple absent revisions.

Global next step: available P0; else review PRs, tests, demo, rehearsal.
Why: bounded snapshot to resume without rereading history.
