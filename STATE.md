# STATE

Phase: execution
Updated: 1798428692
AVAILABLE: UAK-333 UAK-345 UAK-390 UAK-395 UAK-410 UAK-475 UAK-488 
CLAIMED: UAK-330 UAK-378 UAK-473 UAK-474 
BLOCKED: -
REVIEW: UAK-500 
INTEGRATED: (437; last 12) ... UAK-490 UAK-491 UAK-492 UAK-493 UAK-495 UAK-496 UAK-497 UAK-498 UAK-499 UAK-502 UAK-503 UAK-504 
CANCELLED: UAK-002 UAK-005 UAK-149 UAK-494 UAK-501 

Claims (first 24; status --task ID shows detail):
UAK-330 | CLAIMED | kit-a203 | until 1798381110 (EXPIRED: release --expired --read-summary TOKEN)
UAK-378 | CLAIMED | kit-a196 | until 1798428737
UAK-473 | CLAIMED | kit-a201 | until 1798382707 (EXPIRED: release --expired --read-summary TOKEN)
UAK-474 | CLAIMED | kit-a204 | until 1798381914 (EXPIRED: release --expired --read-summary TOKEN)
UAK-500 | REVIEW | kit-a194 | until 1798453145

Blockers: BLOCKED tasks; use status --task ID --summary.
Current decisions (last 5):
- 1798428692 | deadline lease/UAK-474/1798381914 | REQUIRES_RECOVERY | Claim kept; read the summary and use release --expired --read-summary. No work is deleted.
- 1798428692 | deadline abandoned/UAK-330.lease/1798381110 | ABANDONED | UAK-330 abandoned: lease expired 793 min ago; Claim kept, nothing released.
- 1798428692 | deadline abandoned/UAK-473.lease/1798382707 | ABANDONED | UAK-473 abandoned: lease expired 766 min ago; Claim kept, nothing released.
- 1798428692 | deadline abandoned/UAK-500.rejected/1798368386 | ABANDONED | UAK-500 abandoned: owner kit-a194 not seen for 1032 min; Claim kept, nothing released.
- 1798428692 | deadline abandoned/UAK-474.lease/1798381914 | ABANDONED | UAK-474 abandoned: lease expired 779 min ago; Claim kept, nothing released.

Global next step: available P0; else review PRs, tests, demo, rehearsal.
Why: bounded snapshot to resume without rereading history.
