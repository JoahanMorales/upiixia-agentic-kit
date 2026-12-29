# STATE

Phase: execution
Updated: 1798565982
AVAILABLE: UAK-345 
CLAIMED: UAK-410 UAK-475 UAK-488 
BLOCKED: -
REVIEW: UAK-333 UAK-390 UAK-395 
INTEGRATED: (442; last 12) ... UAK-491 UAK-492 UAK-493 UAK-495 UAK-496 UAK-497 UAK-498 UAK-499 UAK-500 UAK-502 UAK-503 UAK-504 
CANCELLED: UAK-002 UAK-005 UAK-149 UAK-494 UAK-501 

Claims (first 24; status --task ID shows detail):
UAK-333 | REVIEW | codex-mac | until 1798650924
UAK-390 | REVIEW | kit-a205 | until 1798634933
UAK-395 | REVIEW | codex-mac | until 1798651541
UAK-410 | CLAIMED | kit-a207 | until 1798559727 (EXPIRED: release --expired --read-summary TOKEN)
UAK-475 | CLAIMED | kit-a206 | until 1798649460
UAK-488 | CLAIMED | kit-a208 | until 1798570339

Blockers: BLOCKED tasks; use status --task ID --summary.
Current decisions (last 5):
- 1798563109 | deadline abandoned/UAK-410.lease/1798559727 | ABANDONED | UAK-410 abandoned: lease expired 56 min ago; Claim kept, nothing released.
- 1798563676 | plan --amend | JoahanMorales/JoahanMorales | amended: UAK-475 | Why: scope or criteria fixed before review
- 1798564480 | UAK-333 | Use the current clean PR head for the standalone Mac proof. Hook approval is manual. The first claim ran on the temporary remote. | Why: UAK-330 integrated
- 1798565125 | UAK-395 | Keep the wrapper check in the new block inside the hook mode loop. Check settings metadata before reading and avoid waiting on replacement FIFOs. | Why: Th
- 1798565959 | plan --amend | JoahanMorales/JoahanMorales | amended: UAK-488 Paths: kit/.uak/bin/guard#check_bash,#new:guard_rule_kit_names, kit/.uak/bin/uak, kit/.uak/docs/WHY.md#

Global next step: available P0; else review PRs, tests, demo, rehearsal.
Why: bounded snapshot to resume without rereading history.
