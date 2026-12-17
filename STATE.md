# STATE

Phase: execution
Updated: 1797475304
AVAILABLE: (108; last 12) ... UAK-458 UAK-459 UAK-460 UAK-461 UAK-462 UAK-463 UAK-464 UAK-465 UAK-466 UAK-467 UAK-468 UAK-469 
CLAIMED: UAK-330 UAK-438 UAK-447 
BLOCKED: -
REVIEW: UAK-334 UAK-440 UAK-441 
INTEGRATED: (302; last 12) ... UAK-329 UAK-331 UAK-332 UAK-336 UAK-337 UAK-338 UAK-340 UAK-341 UAK-375 UAK-380 UAK-448 UAK-452 
CANCELLED: UAK-002 UAK-005 UAK-149 

Claims (first 24; status --task ID shows detail):
UAK-330 | CLAIMED | kit-a81 | until 1796658516 (EXPIRED: release --expired --read-summary TOKEN)
UAK-334 | REVIEW | kit-a85 | until 1797553881
UAK-438 | CLAIMED | kit-a88 | until 1797461802 (EXPIRED: release --expired --read-summary TOKEN)
UAK-440 | REVIEW | kit-a89 | until 1797551112
UAK-441 | REVIEW | kit-a90 | until 1797547360
UAK-447 | CLAIMED | kit-a91 | until 1797548105

Blockers: BLOCKED tasks; use status --task ID --summary.
Current decisions (last 5):
- 1797462048 | deadline lease/UAK-438/1797461802 | REQUIRES_RECOVERY | Claim kept; read the summary and use release --expired --read-summary. No work is deleted.
- 1797465304 | deadline lease/UAK-338/1797465046 | REQUIRES_RECOVERY | Claim kept; read the summary and use release --expired --read-summary. No work is deleted.
- 1797465304 | deadline lease/UAK-452/1797465021 | REQUIRES_RECOVERY | Claim kept; read the summary and use release --expired --read-summary. No work is deleted.
- 1797475155 | plan --amend | JoahanMorales/JoahanMorales | amended: UAK-447 Paths: kit/.uak/bin/uak-coordination#coord_freeze_allowed,#coord_allow_mutate, kit/.uak/bin/uak#new:blo
- 1797475304 | plan --amend | JoahanMorales/JoahanMorales | amended: UAK-376 Paths: kit/.uak/bin/guard#new:guard_rule_credential_paths, kit/.uak/docs/WHY.md#new:row:UAK-376, kit/.u

Global next step: available P0; else review PRs, tests, demo, rehearsal.
Why: bounded snapshot to resume without rereading history.
