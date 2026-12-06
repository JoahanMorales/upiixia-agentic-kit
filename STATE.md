# STATE

Phase: execution
Updated: 1796575799
AVAILABLE: UAK-326 UAK-327 UAK-330 UAK-333 
CLAIMED: UAK-309 UAK-331 UAK-332 
BLOCKED: -
REVIEW: UAK-325 UAK-328 
INTEGRATED: (286; last 12) ... UAK-314 UAK-315 UAK-316 UAK-317 UAK-318 UAK-319 UAK-320 UAK-321 UAK-322 UAK-323 UAK-324 UAK-329 
CANCELLED: UAK-002 UAK-005 UAK-149 

Claims (first 24; status --task ID shows detail):
UAK-309 | CLAIMED | kit-a76 | until 1796568585 (EXPIRED: release --expired --read-summary TOKEN)
UAK-325 | REVIEW | kit-a73 | until 1796662199
UAK-328 | REVIEW | kit-a74 | until 1796642759
UAK-331 | CLAIMED | kit-a77 | until 1796576195
UAK-332 | CLAIMED | kit-a78 | until 1796576212

Blockers: BLOCKED tasks; use status --task ID --summary.
Current decisions (last 5):
- 1796528333 | plan --amend | JoahanMorales/JoahanMorales | amended: UAK-306 Paths: kit/.uak/bin/lib/done.sh, kit/.uak/bin/lib/review-merge.sh, kit/.uak/tests/test_locals_done_merg
- 1796528339 | allow | JoahanMorales | test change: UAK-306 | Why: UAK-306 amend: one entry of MUTANTS in test_parallel_serial.py pins the engine's line 'local c out' of rm_region_
- 1796538295 | plan --amend | JoahanMorales/JoahanMorales | amended: UAK-308 Paths: kit/.uak/bin/lib/argv.sh, kit/.uak/bin/lib/backlog.sh, kit/.uak/bin/lib/cache.sh, kit/.uak/bin/l
- 1796538442 | plan | JoahanMorales/JoahanMorales | tasks added: UAK-325 UAK-326 UAK-327 UAK-328 UAK-329 UAK-330 UAK-331 UAK-332 UAK-333 | Why: backlog without PR (Plan-Channel: cl
- 1796553168 | deadline lease/UAK-328/1796552964 | REQUIRES_RECOVERY | Claim kept; read the summary and use release --expired --read-summary. No work is deleted.

Global next step: available P0; else review PRs, tests, demo, rehearsal.
Why: bounded snapshot to resume without rereading history.
