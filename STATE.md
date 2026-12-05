# STATE

Phase: execution
Updated: 1796460855
AVAILABLE: (16; last 12) ... UAK-294 UAK-295 UAK-304 UAK-306 UAK-307 UAK-308 UAK-309 UAK-310 UAK-311 UAK-317 UAK-322 UAK-323 
CLAIMED: UAK-261 UAK-270 UAK-301 UAK-303 UAK-316 UAK-320 UAK-321 
BLOCKED: -
REVIEW: UAK-280 UAK-288 UAK-318 
INTEGRATED: (259; last 12) ... UAK-296 UAK-297 UAK-298 UAK-299 UAK-300 UAK-302 UAK-305 UAK-312 UAK-313 UAK-314 UAK-315 UAK-319 
CANCELLED: UAK-002 UAK-005 UAK-149 

Claims (first 24; status --task ID shows detail):
UAK-261 | CLAIMED | kit-a13 | until 1796505648
UAK-270 | CLAIMED | kit-a50 | until 1796457133 (EXPIRED: release --expired --read-summary TOKEN)
UAK-280 | REVIEW | kit-a21 | until 1796532585
UAK-288 | REVIEW | kit-a54 | until 1796547255
UAK-301 | CLAIMED | kit-a55 | until 1796469947
UAK-303 | CLAIMED | kit-a53 | until 1796461854
UAK-316 | CLAIMED | kit-a56 | until 1796472362
UAK-318 | REVIEW | kit-a38 | until 1796492652
UAK-320 | CLAIMED | kit-a52 | until 1796459452 (EXPIRED: release --expired --read-summary TOKEN)
UAK-321 | CLAIMED | kit-a49 | until 1796453609 (EXPIRED: release --expired --read-summary TOKEN)

Blockers: BLOCKED tasks; use status --task ID --summary.
Current decisions (last 5):
- 1796447454 | UAK-303 | no harness shows the 4 characters: the hooks page says stderr reaches context in one case and is silent on the transcript | Why: plan rule: either, or sile
- 1796449803 | UAK-287 | recorded INTEGRATED without a review by JoahanMorales | Why: Approved by an independent reviewer (kit-r1) at 1e0738bb5e0756e3f04acf43be6feb9ef080a9ed, and 
- 1796455283 | deadline lease/UAK-321/1796453609 | REQUIRES_RECOVERY | Claim kept; read the summary and use release --expired --read-summary. No work is deleted.
- 1796456401 | plan --amend | JoahanMorales/JoahanMorales | amended: UAK-288 Paths: kit/.uak/bin/lib/review-merge.sh#review_mutate,#new:review_after_merge,#new:review_after_target,
- 1796457886 | deadline lease/UAK-270/1796457133 | REQUIRES_RECOVERY | Claim kept; read the summary and use release --expired --read-summary. No work is deleted.

Global next step: available P0; else review PRs, tests, demo, rehearsal.
Why: bounded snapshot to resume without rereading history.
