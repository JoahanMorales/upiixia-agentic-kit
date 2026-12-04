# STATE

Phase: execution
Updated: 1796353542
AVAILABLE: (22; last 12) ... UAK-269 UAK-270 UAK-271 UAK-272 UAK-275 UAK-277 UAK-279 UAK-280 UAK-281 UAK-283 UAK-285 UAK-286 
CLAIMED: UAK-241 UAK-247 UAK-256 UAK-257 UAK-258 UAK-274 UAK-276 UAK-278 UAK-284 
BLOCKED: -
REVIEW: UAK-246 UAK-252 UAK-260 UAK-263 UAK-264 UAK-273 
INTEGRATED: (211; last 12) ... UAK-238 UAK-239 UAK-240 UAK-242 UAK-243 UAK-244 UAK-245 UAK-250 UAK-251 UAK-253 UAK-262 UAK-282 
CANCELLED: UAK-002 UAK-005 UAK-149 

Claims (first 24; status --task ID shows detail):
UAK-241 | CLAIMED | kit-a3 | until 1796347677 (EXPIRED: release --expired --read-summary TOKEN)
UAK-246 | REVIEW | kit-a4 | until 1796439942
UAK-247 | CLAIMED | kit-a8 | until 1796352760 (EXPIRED: release --expired --read-summary TOKEN)
UAK-252 | REVIEW | kit-a7 | until 1796431076
UAK-256 | CLAIMED | kit-4 | until 1796432282
UAK-257 | CLAIMED | kit-3 | until 1796353905
UAK-258 | CLAIMED | kit-2 | until 1796352904 (EXPIRED: release --expired --read-summary TOKEN)
UAK-260 | REVIEW | kit-a9 | until 1796433948
UAK-263 | REVIEW | kit-a11 | until 1796437169
UAK-264 | REVIEW | kit-a10 | until 1796437743
UAK-273 | REVIEW | kit-6 | until 1796430562
UAK-274 | CLAIMED | kit-a1 | until 1796356169
UAK-276 | CLAIMED | kit-a5 | until 1796355736
UAK-278 | CLAIMED | kit-a2 | until 1796355684
UAK-284 | CLAIMED | kit-a6 | until 1796354408

Blockers: BLOCKED tasks; use status --task ID --summary.
Current decisions (last 5):
- 1796341769 | UAK-274 | rounds are foreground child uak merge processes; dedup on the MERGE_* ID line; clock date +%s, tests shim date | Why: gate logic reused unchanged; nothing 
- 1796344142 | plan --amend | JoahanMorales/JoahanMorales | amended: UAK-273 Paths: .github/workflows/test.yml, scripts/ci_select.py#decide,#matrices,#report,#github_output,#plan_i
- 1796346353 | plan --amend | JoahanMorales/JoahanMorales | amended: UAK-256 Paths: kit/.uak/bin/lib/tests.sh#TF_PROTECT,#TF_DEF,#TF_WRONG_RED,#TF_RIGHT_RED, kit/.uak/tests/test_sw
- 1796347906 | deadline lease/UAK-241/1796347677 | REQUIRES_RECOVERY | Claim kept; read the summary and use release --expired --read-summary. No work is deleted.
- 1796350403 | allow | JoahanMorales | test change: UAK-284 | Why: test_agents_lock_race.py twelve_launches_keep_the_cap: two lines change so that a failed run also prints the look

Global next step: available P0; else review PRs, tests, demo, rehearsal.
Why: bounded snapshot to resume without rereading history.
