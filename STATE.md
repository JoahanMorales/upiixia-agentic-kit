# STATE

Phase: execution
Updated: 1796443606
AVAILABLE: (21; last 12) ... UAK-304 UAK-306 UAK-307 UAK-308 UAK-309 UAK-310 UAK-311 UAK-316 UAK-317 UAK-320 UAK-322 UAK-323 
CLAIMED: UAK-261 UAK-269 UAK-270 UAK-277 UAK-279 UAK-287 UAK-293 UAK-313 UAK-321 
BLOCKED: -
REVIEW: UAK-280 UAK-283 UAK-318 
INTEGRATED: (252; last 12) ... UAK-292 UAK-296 UAK-297 UAK-298 UAK-299 UAK-300 UAK-302 UAK-305 UAK-312 UAK-314 UAK-315 UAK-319 
CANCELLED: UAK-002 UAK-005 UAK-149 

Claims (first 24; status --task ID shows detail):
UAK-261 | CLAIMED | kit-a13 | until 1796505648
UAK-269 | CLAIMED | kit-a48 | until 1796445501
UAK-270 | CLAIMED | kit-a50 | until 1796457133
UAK-277 | CLAIMED | kit-a47 | until 1796524370
UAK-279 | CLAIMED | kit-a39 | until 1796417262 (EXPIRED: release --expired --read-summary TOKEN)
UAK-280 | REVIEW | kit-a21 | until 1796524362
UAK-283 | REVIEW | kit-a26 | until 1796520025
UAK-287 | CLAIMED | kit-a46 | until 1796445515
UAK-293 | CLAIMED | kit-a51 | until 1796457074
UAK-313 | CLAIMED | kit-a34 | until 1796415581 (EXPIRED: release --expired --read-summary TOKEN)
UAK-318 | REVIEW | kit-a38 | until 1796492652
UAK-321 | CLAIMED | kit-a49 | until 1796453609

Blockers: BLOCKED tasks; use status --task ID --summary.
Current decisions (last 5):
- 1796420499 | plan --amend | JoahanMorales/joahanmorales-11 | amended: UAK-261 Paths: kit/.uak/bin/lib/review-merge.sh#rm_cand_merge,#rm_prepare_candidate,#rm_gate_log, kit/.uak/t
- 1796430942 | deadline lease/UAK-298/1796428814 | REQUIRES_RECOVERY | Claim kept; read the summary and use release --expired --read-summary. No work is deleted.
- 1796439006 | plan | JoahanMorales/JoahanMorales | tasks added: UAK-321 UAK-322 UAK-323 | Why: backlog without PR (Plan-Channel: claims)
- 1796440062 | plan --amend | JoahanMorales/joahanmorales-11 | amended: UAK-277 | Why: scope or criteria fixed before review
- 1796443606 | allow | JoahanMorales | test change: UAK-287 | Why: UAK-287 plan: test_v54 (Reviewer: human:boss -> unreviewed fields, --reason), integrate_human of test_integrate_o

Global next step: available P0; else review PRs, tests, demo, rehearsal.
Why: bounded snapshot to resume without rereading history.
