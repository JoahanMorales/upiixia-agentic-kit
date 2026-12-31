# STATE

Phase: execution
Updated: 1798699751
AVAILABLE: -
CLAIMED: UAK-505 
BLOCKED: -
REVIEW: UAK-333 UAK-395 UAK-488 
INTEGRATED: (446; last 12) ... UAK-491 UAK-492 UAK-493 UAK-495 UAK-496 UAK-497 UAK-498 UAK-499 UAK-500 UAK-502 UAK-503 UAK-504 
CANCELLED: UAK-002 UAK-005 UAK-149 UAK-494 UAK-501 

Claims (first 24; status --task ID shows detail):
UAK-333 | REVIEW | codex-mac | until 1798729228
UAK-395 | REVIEW | codex-mac | until 1798729420
UAK-488 | REVIEW | kit-a208 | until 1798784504
UAK-505 | CLAIMED | kit-a210 | until 1798711126

Blockers: BLOCKED tasks; use status --task ID --summary.
Current decisions (last 5):
- 1798642795 | UAK-333 | Use the real writer and verifier with stand-in command results for failure cases. Keep the end-to-end install and disabled MCP cases. | Why: The review fou
- 1798642988 | UAK-395 | Warn only for absence. Let the existing permissions check fail or fix a wrapper on POSIX. Use a healthy scratch repository for exact exit status. | Why: An
- 1798694174 | plan | JoahanMorales/JoahanMorales | tasks added: UAK-505 | Why: backlog without PR (Plan-Channel: claims)
- 1798696676 | plan --amend | JoahanMorales/JoahanMorales | amended: UAK-505 Paths: kit/.uak/bin/tokens#publish_rows,#new:kept_rows, kit/.uak/bin/lib/dash.py#snapshot, kit/.uak/doc
- 1798696685 | allow | JoahanMorales | test change: UAK-505 | Why: test_box_branch_readers.py held the rule UAK-505 replaces (token file on both branches: newer alone); 4 fixture l

Global next step: available P0; else review PRs, tests, demo, rehearsal.
Why: bounded snapshot to resume without rereading history.
