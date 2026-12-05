# STATE

Phase: execution
Updated: 1796465411
AVAILABLE: UAK-281 UAK-304 UAK-306 UAK-307 UAK-308 UAK-309 UAK-310 UAK-311 UAK-317 UAK-322 UAK-323 
CLAIMED: UAK-261 UAK-286 UAK-289 UAK-290 UAK-294 UAK-295 UAK-303 UAK-321 
BLOCKED: -
REVIEW: UAK-316 UAK-318 
INTEGRATED: (264; last 12) ... UAK-298 UAK-299 UAK-300 UAK-301 UAK-302 UAK-305 UAK-312 UAK-313 UAK-314 UAK-315 UAK-319 UAK-320 
CANCELLED: UAK-002 UAK-005 UAK-149 

Claims (first 24; status --task ID shows detail):
UAK-261 | CLAIMED | kit-a13 | until 1796505648
UAK-286 | CLAIMED | kit-a61 | until 1796479736
UAK-289 | CLAIMED | kit-a57 | until 1796476430
UAK-290 | CLAIMED | kit-a58 | until 1796476421
UAK-294 | CLAIMED | kit-a60 | until 1796479741
UAK-295 | CLAIMED | kit-a59 | until 1796478138
UAK-303 | CLAIMED | kit-a53 | until 1796461854 (EXPIRED: release --expired --read-summary TOKEN)
UAK-316 | REVIEW | kit-a56 | until 1796548446
UAK-318 | REVIEW | kit-a38 | until 1796492652
UAK-321 | CLAIMED | kit-a49 | until 1796453609 (EXPIRED: release --expired --read-summary TOKEN)

Blockers: BLOCKED tasks; use status --task ID --summary.
Current decisions (last 5):
- 1796462337 | plan --amend | JoahanMorales/JoahanMorales | amended: UAK-290 Paths: kit/.uak/bin/lib/status.sh#print_digest, kit/.uak/bin/lib/metrics.py#build,#render, kit/.uak/bin
- 1796462710 | plan --amend | JoahanMorales/JoahanMorales | amended: UAK-290 Paths: kit/.uak/bin/lib/status.sh#print_digest, kit/.uak/bin/lib/metrics.py#build,#render, kit/.uak/bin
- 1796462719 | allow | JoahanMorales | test change: UAK-290 | Why: UAK-290 amend: one comparison of an_approve_after_the_merge_is_recorded changes to leave out the two new fields a
- 1796465404 | plan --amend | JoahanMorales/JoahanMorales | amended: UAK-294 Paths: kit/.uak/bin/lib/claim.sh#check_dependencies, kit/.uak/bin/lib/review-merge.sh#rm_human_hint, ki
- 1796465411 | allow | JoahanMorales | test change: UAK-294 | Why: UAK-294 amend: the constants BY_HAND, OLD and PLAIN_OUT of three older tests pin the old hint sentence byte for b

Global next step: available P0; else review PRs, tests, demo, rehearsal.
Why: bounded snapshot to resume without rereading history.
