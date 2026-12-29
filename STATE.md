# STATE

Phase: execution
Updated: 1798563610
AVAILABLE: UAK-345 UAK-395 
CLAIMED: UAK-333 UAK-410 UAK-488 
BLOCKED: -
REVIEW: UAK-390 UAK-475 
INTEGRATED: (442; last 12) ... UAK-491 UAK-492 UAK-493 UAK-495 UAK-496 UAK-497 UAK-498 UAK-499 UAK-500 UAK-502 UAK-503 UAK-504 
CANCELLED: UAK-002 UAK-005 UAK-149 UAK-494 UAK-501 

Claims (first 24; status --task ID shows detail):
UAK-333 | CLAIMED | codex-mac | until 1798539837 (EXPIRED: release --expired --read-summary TOKEN)
UAK-390 | REVIEW | kit-a205 | until 1798634933
UAK-410 | CLAIMED | kit-a207 | until 1798559727 (EXPIRED: release --expired --read-summary TOKEN)
UAK-475 | REVIEW | kit-a206 | until 1798649460
UAK-488 | CLAIMED | kit-a208 | until 1798570339

Blockers: BLOCKED tasks; use status --task ID --summary.
Current decisions (last 5):
- 1798545777 | deadline lease/UAK-390/1798545692 | REQUIRES_RECOVERY | Claim kept; read the summary and use release --expired --read-summary. No work is deleted.
- 1798546085 | plan --amend | JoahanMorales/JoahanMorales | amended: UAK-475 | Why: scope or criteria fixed before review
- 1798555939 | UAK-488 | UAK_MERGE_ENGINE left out of the table | Why: a test of main sends the text of bin/uak, which sets it
- 1798563109 | deadline lease/UAK-410/1798559727 | REQUIRES_RECOVERY | Claim kept; read the summary and use release --expired --read-summary. No work is deleted.
- 1798563109 | deadline abandoned/UAK-410.lease/1798559727 | ABANDONED | UAK-410 abandoned: lease expired 56 min ago; Claim kept, nothing released.

Global next step: available P0; else review PRs, tests, demo, rehearsal.
Why: bounded snapshot to resume without rereading history.
