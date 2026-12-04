# STATE

Phase: execution
Updated: 1796354992
AVAILABLE: (20; last 12) ... UAK-269 UAK-270 UAK-271 UAK-272 UAK-275 UAK-277 UAK-279 UAK-280 UAK-281 UAK-283 UAK-285 UAK-286 
CLAIMED: UAK-241 UAK-247 UAK-254 UAK-256 UAK-257 UAK-258 UAK-259 UAK-274 UAK-276 UAK-278 UAK-284 
BLOCKED: -
REVIEW: UAK-252 UAK-260 UAK-264 UAK-273 
INTEGRATED: (213; last 12) ... UAK-240 UAK-242 UAK-243 UAK-244 UAK-245 UAK-246 UAK-250 UAK-251 UAK-253 UAK-262 UAK-263 UAK-282 
CANCELLED: UAK-002 UAK-005 UAK-149 

Claims (first 24; status --task ID shows detail):
UAK-241 | CLAIMED | kit-a3 | until 1796347677 (EXPIRED: release --expired --read-summary TOKEN)
UAK-247 | CLAIMED | kit-a8 | until 1796352760 (EXPIRED: release --expired --read-summary TOKEN)
UAK-252 | REVIEW | kit-a7 | until 1796431076
UAK-254 | CLAIMED | kit-a4 | until 1796368688
UAK-256 | CLAIMED | kit-4 | until 1796432282
UAK-257 | CLAIMED | kit-3 | until 1796353905 (EXPIRED: release --expired --read-summary TOKEN)
UAK-258 | CLAIMED | kit-2 | until 1796352904 (EXPIRED: release --expired --read-summary TOKEN)
UAK-259 | CLAIMED | kit-a12 | until 1796368475
UAK-260 | REVIEW | kit-a9 | until 1796433948
UAK-264 | REVIEW | kit-a10 | until 1796441392
UAK-273 | REVIEW | kit-6 | until 1796430562
UAK-274 | CLAIMED | kit-a1 | until 1796356169
UAK-276 | CLAIMED | kit-a5 | until 1796355736
UAK-278 | CLAIMED | kit-a2 | until 1796355684
UAK-284 | CLAIMED | kit-a6 | until 1796354408 (EXPIRED: release --expired --read-summary TOKEN)

Blockers: BLOCKED tasks; use status --task ID --summary.
Current decisions (last 5):
- 1796350403 | allow | JoahanMorales | test change: UAK-284 | Why: test_agents_lock_race.py twelve_launches_keep_the_cap: two lines change so that a failed run also prints the look
- 1796354070 | deadline lease/UAK-247/1796352760 | REQUIRES_RECOVERY | Claim kept; read the summary and use release --expired --read-summary. No work is deleted.
- 1796354070 | deadline lease/UAK-257/1796353905 | REQUIRES_RECOVERY | Claim kept; read the summary and use release --expired --read-summary. No work is deleted.
- 1796354070 | deadline lease/UAK-258/1796352904 | REQUIRES_RECOVERY | Claim kept; read the summary and use release --expired --read-summary. No work is deleted.
- 1796354769 | deadline lease/UAK-284/1796354408 | REQUIRES_RECOVERY | Claim kept; read the summary and use release --expired --read-summary. No work is deleted.

Global next step: available P0; else review PRs, tests, demo, rehearsal.
Why: bounded snapshot to resume without rereading history.
