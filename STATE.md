# STATE

Phase: execution
Updated: 1796119035
AVAILABLE: UAK-223 UAK-227 UAK-228 UAK-229 
CLAIMED: UAK-218 UAK-226 
BLOCKED: -
REVIEW: UAK-216 UAK-222 UAK-224 UAK-225 
INTEGRATED: (181; last 12) ... UAK-208 UAK-209 UAK-210 UAK-211 UAK-212 UAK-213 UAK-214 UAK-215 UAK-217 UAK-219 UAK-220 UAK-221 
CANCELLED: UAK-002 UAK-005 UAK-149 

Claims (first 24; status --task ID shows detail):
UAK-216 | REVIEW | kit-a2 | until 1796205435
UAK-218 | CLAIMED | kit-a3 | until 1796114787 (EXPIRED: release --expired --read-summary TOKEN)
UAK-222 | REVIEW | kit-a1 | until 1796201154
UAK-224 | REVIEW | kit-a4 | until 1796198586
UAK-225 | REVIEW | kit-a6 | until 1796201032
UAK-226 | CLAIMED | kit-a5 | until 1796115803 (EXPIRED: release --expired --read-summary TOKEN)

Blockers: BLOCKED tasks; use status --task ID --summary.
Current decisions (last 5):
- 1796101410 | plan --amend | JoahanMorales/JoahanMorales | amended: UAK-222 Paths: kit/.uak/bin/lib/regions.py#python_regions,#shell_regions,#js_regions,#find_regions,#allowed_lin
- 1796103255 | plan --amend | JoahanMorales/JoahanMorales | amended: UAK-218 Paths: kit/.uak/bin/lib/dash.py, kit/.uak/bin/dash, kit/.uak/bin/lib/planning.py, kit/.uak/bin/lib/setu
- 1796103313 | plan --amend | JoahanMorales/JoahanMorales | amended: UAK-226 Paths: kit/.uak/bin/lib/done.sh, kit/.uak/bin/lib/claim.sh#check_collisions,#claim_refusal_record, kit/
- 1796105749 | allow | JoahanMorales | test change: UAK-216 | Why: the one changed line is the assertion of hidden_parts_leave_the_picture that required the chip visible; the task'
- 1796105803 | plan --amend | JoahanMorales/JoahanMorales | amended: UAK-226 Paths: kit/.uak/bin/lib/done.sh, kit/.uak/bin/lib/claim.sh#check_collisions,#claim_refusal_record, kit/

Global next step: available P0; else review PRs, tests, demo, rehearsal.
Why: bounded snapshot to resume without rereading history.
