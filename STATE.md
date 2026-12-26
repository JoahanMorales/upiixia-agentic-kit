# STATE

Phase: execution
Updated: 1798251021
AVAILABLE: UAK-333 UAK-345 UAK-390 UAK-395 UAK-407 UAK-410 UAK-411 UAK-460 UAK-468 UAK-471 UAK-473 UAK-474 UAK-475 UAK-488 UAK-330 
CLAIMED: UAK-347 UAK-498 
BLOCKED: -
REVIEW: UAK-346 UAK-358 UAK-361 UAK-378 UAK-412 UAK-413 UAK-417 UAK-434 UAK-457 UAK-485 UAK-494 UAK-496 
INTEGRATED: (416; last 12) ... UAK-482 UAK-483 UAK-484 UAK-486 UAK-487 UAK-489 UAK-490 UAK-491 UAK-492 UAK-493 UAK-495 UAK-497 
CANCELLED: UAK-002 UAK-005 UAK-149 

Claims (first 24; status --task ID shows detail):
UAK-346 | REVIEW | kit-a104 | until 1798332392
UAK-347 | CLAIMED | kit-a176 | until 1798249155 (EXPIRED: release --expired --read-summary TOKEN)
UAK-358 | REVIEW | kit-a180 | until 1798303862
UAK-361 | REVIEW | kit-a167 | until 1798297629
UAK-378 | REVIEW | codex-mac | until 1798335876
UAK-412 | REVIEW | kit-a146 | until 1798304436
UAK-413 | REVIEW | kit-a151 | until 1798304464
UAK-417 | REVIEW | codex-mac | until 1798335666
UAK-434 | REVIEW | kit-a161 | until 1798337421
UAK-457 | REVIEW | kit-a172 | until 1798333578
UAK-485 | REVIEW | kit-a137 | until 1798333059
UAK-494 | REVIEW | kit-a148 | until 1798220154
UAK-496 | REVIEW | kit-a186 | until 1798336286
UAK-498 | CLAIMED | kit-a188 | until 1798249831 (EXPIRED: release --expired --read-summary TOKEN)

Blockers: BLOCKED tasks; use status --task ID --summary.
Current decisions (last 5):
- 1798244712 | allow | JoahanMorales | test change: UAK-390 | Why: test_setup_zone_posix.py, the_intake_answers_as_before only: four zones (GMT, CST6, CST6CDT with its rule, IST-5:
- 1798250670 | deadline lease/UAK-347/1798249155 | REQUIRES_RECOVERY | Claim kept; read the summary and use release --expired --read-summary. No work is deleted.
- 1798250670 | deadline lease/UAK-498/1798249831 | REQUIRES_RECOVERY | Claim kept; read the summary and use release --expired --read-summary. No work is deleted.
- 1798250670 | deadline abandoned/UAK-347.lease/1798249155 | ABANDONED | UAK-347 abandoned: lease expired 25 min ago; Claim kept, nothing released.
- 1798250670 | deadline abandoned/UAK-498.lease/1798249831 | ABANDONED | UAK-498 abandoned: lease expired 13 min ago; Claim kept, nothing released.

Global next step: available P0; else review PRs, tests, demo, rehearsal.
Why: bounded snapshot to resume without rereading history.
