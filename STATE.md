# STATE

Phase: execution
Updated: 1796420241
AVAILABLE: (24; last 12) ... UAK-301 UAK-303 UAK-304 UAK-306 UAK-307 UAK-308 UAK-309 UAK-310 UAK-311 UAK-316 UAK-317 UAK-320 
CLAIMED: UAK-261 UAK-279 UAK-280 UAK-292 UAK-298 UAK-299 UAK-302 UAK-313 UAK-319 
BLOCKED: -
REVIEW: UAK-248 UAK-249 UAK-267 UAK-271 UAK-272 UAK-276 UAK-283 UAK-312 UAK-318 
INTEGRATED: (240; last 12) ... UAK-275 UAK-278 UAK-282 UAK-284 UAK-285 UAK-291 UAK-296 UAK-297 UAK-300 UAK-305 UAK-314 UAK-315 
CANCELLED: UAK-002 UAK-005 UAK-149 

Claims (first 24; status --task ID shows detail):
UAK-248 | REVIEW | kit-a30 | until 1796495760
UAK-249 | REVIEW | kit-a31 | until 1796499868
UAK-261 | CLAIMED | kit-a13 | until 1796505648
UAK-267 | REVIEW | kit-a17 | until 1796500833
UAK-271 | REVIEW | kit-a19 | until 1796498902
UAK-272 | REVIEW | kit-a20 | until 1796498504
UAK-276 | REVIEW | kit-a5 | until 1796502504
UAK-279 | CLAIMED | kit-a39 | until 1796417262 (EXPIRED: release --expired --read-summary TOKEN)
UAK-280 | CLAIMED | kit-a21 | until 1796372188 (EXPIRED: release --expired --read-summary TOKEN)
UAK-283 | REVIEW | kit-a26 | until 1796495094
UAK-292 | CLAIMED | kit-a36 | until 1796418089 (EXPIRED: release --expired --read-summary TOKEN)
UAK-298 | CLAIMED | kit-a45 | until 1796428814
UAK-299 | CLAIMED | kit-a43 | until 1796419929 (EXPIRED: release --expired --read-summary TOKEN)
UAK-302 | CLAIMED | kit-a41 | until 1796417271 (EXPIRED: release --expired --read-summary TOKEN)
UAK-312 | REVIEW | kit-a33 | until 1796505927
UAK-313 | CLAIMED | kit-a34 | until 1796415581 (EXPIRED: release --expired --read-summary TOKEN)
UAK-318 | REVIEW | kit-a38 | until 1796492652
UAK-319 | CLAIMED | kit-a44 | until 1796427924

Blockers: BLOCKED tasks; use status --task ID --summary.
Current decisions (last 5):
- 1796415927 | deadline lease/UAK-313/1796415581 | REQUIRES_RECOVERY | Claim kept; read the summary and use release --expired --read-summary. No work is deleted.
- 1796419346 | deadline lease/UAK-279/1796417262 | REQUIRES_RECOVERY | Claim kept; read the summary and use release --expired --read-summary. No work is deleted.
- 1796419346 | deadline lease/UAK-292/1796418089 | REQUIRES_RECOVERY | Claim kept; read the summary and use release --expired --read-summary. No work is deleted.
- 1796419346 | deadline lease/UAK-302/1796417271 | REQUIRES_RECOVERY | Claim kept; read the summary and use release --expired --read-summary. No work is deleted.
- 1796420241 | plan --amend | JoahanMorales/joahanmorales-11 | amended: UAK-261 Paths: kit/.uak/bin/lib/review-merge.sh#rm_cand_merge,#rm_prepare_candidate, pages/dash/js-03-helper

Global next step: available P0; else review PRs, tests, demo, rehearsal.
Why: bounded snapshot to resume without rereading history.
