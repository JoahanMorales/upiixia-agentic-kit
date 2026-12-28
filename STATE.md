# STATE

Phase: execution
Updated: 1798465980
AVAILABLE: UAK-333 UAK-345 UAK-390 UAK-395 UAK-410 UAK-475 UAK-488 
CLAIMED: UAK-330 
BLOCKED: -
REVIEW: UAK-473 UAK-474 
INTEGRATED: (439; last 12) ... UAK-491 UAK-492 UAK-493 UAK-495 UAK-496 UAK-497 UAK-498 UAK-499 UAK-500 UAK-502 UAK-503 UAK-504 
CANCELLED: UAK-002 UAK-005 UAK-149 UAK-494 UAK-501 

Claims (first 24; status --task ID shows detail):
UAK-330 | CLAIMED | kit-a203 | until 1798459937 (EXPIRED: release --expired --read-summary TOKEN)
UAK-473 | REVIEW | kit-a201 | until 1798536036
UAK-474 | REVIEW | kit-a204 | until 1798540158

Blockers: BLOCKED tasks; use status --task ID --summary.
Current decisions (last 5):
- 1798445099 | deadline abandoned/UAK-330.lease/1798443192 | ABANDONED | UAK-330 abandoned: lease expired 31 min ago; Claim kept, nothing released.
- 1798445099 | deadline abandoned/UAK-474.rejected/1798440685 | ABANDONED | UAK-474 abandoned: owner kit-a204 not seen for 90 min; Claim kept, nothing released.
- 1798465980 | deadline lease/UAK-330/1798459937 | REQUIRES_RECOVERY | Claim kept; read the summary and use release --expired --read-summary. No work is deleted.
- 1798465980 | deadline abandoned/UAK-330.lease/1798459937 | ABANDONED | UAK-330 abandoned: lease expired 100 min ago; Claim kept, nothing released.
- 1798465980 | deadline abandoned/UAK-473.rejected/1798452705 | ABANDONED | UAK-473 abandoned: owner kit-a201 not seen for 272 min; Claim kept, nothing released.

Global next step: available P0; else review PRs, tests, demo, rehearsal.
Why: bounded snapshot to resume without rereading history.
