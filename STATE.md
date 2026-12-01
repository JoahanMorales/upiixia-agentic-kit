# STATE

Phase: execution
Updated: 1796149568
AVAILABLE: UAK-223 UAK-227 UAK-228 
CLAIMED: UAK-218 UAK-226 
BLOCKED: -
REVIEW: UAK-229 
INTEGRATED: (185; last 12) ... UAK-212 UAK-213 UAK-214 UAK-215 UAK-216 UAK-217 UAK-219 UAK-220 UAK-221 UAK-222 UAK-224 UAK-225 
CANCELLED: UAK-002 UAK-005 UAK-149 

Claims (first 24; status --task ID shows detail):
UAK-218 | CLAIMED | kit-a3 | until 1796114787 (EXPIRED: release --expired --read-summary TOKEN)
UAK-226 | CLAIMED | kit-a5 | until 1796115803 (EXPIRED: release --expired --read-summary TOKEN)
UAK-229 | REVIEW | kit-a7 | until 1796227630

Blockers: BLOCKED tasks; use status --task ID --summary.
Current decisions (last 5):
- 1796105803 | plan --amend | JoahanMorales/JoahanMorales | amended: UAK-226 Paths: kit/.uak/bin/lib/done.sh, kit/.uak/bin/lib/claim.sh#check_collisions,#claim_refusal_record, kit/
- 1796121145 | deadline lease/UAK-218/1796114787 | REQUIRES_RECOVERY | Claim kept; read the summary and use release --expired --read-summary. No work is deleted.
- 1796121145 | deadline lease/UAK-226/1796115803 | REQUIRES_RECOVERY | Claim kept; read the summary and use release --expired --read-summary. No work is deleted.
- 1796144954 | plan --amend | JoahanMorales/JoahanMorales | amended: UAK-226 Paths: kit/.uak/bin/lib/done.sh, kit/.uak/bin/lib/claim.sh#check_collisions,#claim_refusal_record, kit/
- 1796144960 | allow | JoahanMorales | test change: UAK-226 | Why: the one changed line is the assertion of a_task_without_reads_is_unchanged that regions.py never starts at a hand

Global next step: available P0; else review PRs, tests, demo, rehearsal.
Why: bounded snapshot to resume without rereading history.
