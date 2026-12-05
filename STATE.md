# STATE

Phase: execution
Updated: 1796432047
AVAILABLE: (21; last 12) ... UAK-301 UAK-303 UAK-304 UAK-306 UAK-307 UAK-308 UAK-309 UAK-310 UAK-311 UAK-316 UAK-317 UAK-320 
CLAIMED: UAK-261 UAK-269 UAK-277 UAK-279 UAK-280 UAK-287 UAK-298 UAK-299 UAK-313 
BLOCKED: -
REVIEW: UAK-248 UAK-267 UAK-283 UAK-292 UAK-302 UAK-318 UAK-319 
INTEGRATED: (245; last 12) ... UAK-278 UAK-282 UAK-284 UAK-285 UAK-291 UAK-296 UAK-297 UAK-300 UAK-305 UAK-312 UAK-314 UAK-315 
CANCELLED: UAK-002 UAK-005 UAK-149 

Claims (first 24; status --task ID shows detail):
UAK-248 | REVIEW | kit-a30 | until 1796517312
UAK-261 | CLAIMED | kit-a13 | until 1796505648
UAK-267 | REVIEW | kit-a17 | until 1796517548
UAK-269 | CLAIMED | kit-a48 | until 1796445501
UAK-277 | CLAIMED | kit-a47 | until 1796445584
UAK-279 | CLAIMED | kit-a39 | until 1796417262 (EXPIRED: release --expired --read-summary TOKEN)
UAK-280 | CLAIMED | kit-a21 | until 1796372188 (EXPIRED: release --expired --read-summary TOKEN)
UAK-283 | REVIEW | kit-a26 | until 1796495094
UAK-287 | CLAIMED | kit-a46 | until 1796445515
UAK-292 | REVIEW | kit-a36 | until 1796509762
UAK-298 | CLAIMED | kit-a45 | until 1796428814 (EXPIRED: release --expired --read-summary TOKEN)
UAK-299 | CLAIMED | kit-a43 | until 1796419929 (EXPIRED: release --expired --read-summary TOKEN)
UAK-302 | REVIEW | kit-a41 | until 1796509777
UAK-313 | CLAIMED | kit-a34 | until 1796415581 (EXPIRED: release --expired --read-summary TOKEN)
UAK-318 | REVIEW | kit-a38 | until 1796492652
UAK-319 | REVIEW | kit-a44 | until 1796517327

Blockers: BLOCKED tasks; use status --task ID --summary.
Current decisions (last 5):
- 1796419346 | deadline lease/UAK-302/1796417271 | REQUIRES_RECOVERY | Claim kept; read the summary and use release --expired --read-summary. No work is deleted.
- 1796420241 | plan --amend | JoahanMorales/joahanmorales-11 | amended: UAK-261 Paths: kit/.uak/bin/lib/review-merge.sh#rm_cand_merge,#rm_prepare_candidate, pages/dash/js-03-helper
- 1796420334 | deadline lease/UAK-299/1796419929 | REQUIRES_RECOVERY | Claim kept; read the summary and use release --expired --read-summary. No work is deleted.
- 1796420499 | plan --amend | JoahanMorales/joahanmorales-11 | amended: UAK-261 Paths: kit/.uak/bin/lib/review-merge.sh#rm_cand_merge,#rm_prepare_candidate,#rm_gate_log, kit/.uak/t
- 1796430942 | deadline lease/UAK-298/1796428814 | REQUIRES_RECOVERY | Claim kept; read the summary and use release --expired --read-summary. No work is deleted.

Global next step: available P0; else review PRs, tests, demo, rehearsal.
Why: bounded snapshot to resume without rereading history.
