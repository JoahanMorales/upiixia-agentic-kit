# STATE

Phase: execution
Updated: 1796406252
AVAILABLE: (26; last 12) ... UAK-303 UAK-304 UAK-306 UAK-307 UAK-308 UAK-309 UAK-310 UAK-311 UAK-316 UAK-317 UAK-319 UAK-320 
CLAIMED: (17; last 12) ... UAK-280 UAK-283 UAK-285 UAK-292 UAK-296 UAK-299 UAK-302 UAK-305 UAK-312 UAK-313 UAK-314 UAK-315 
BLOCKED: -
REVIEW: UAK-259 UAK-261 UAK-267 UAK-271 UAK-272 UAK-276 UAK-278 UAK-318 
INTEGRATED: (231; last 12) ... UAK-263 UAK-264 UAK-265 UAK-266 UAK-273 UAK-274 UAK-275 UAK-282 UAK-284 UAK-291 UAK-297 UAK-300 
CANCELLED: UAK-002 UAK-005 UAK-149 

Claims (first 24; status --task ID shows detail):
UAK-248 | CLAIMED | kit-a30 | until 1796411613
UAK-249 | CLAIMED | kit-a31 | until 1796411590
UAK-255 | CLAIMED | kit-a32 | until 1796411600
UAK-259 | REVIEW | kit-a12 | until 1796488513
UAK-261 | REVIEW | kit-a13 | until 1796487031
UAK-267 | REVIEW | kit-a17 | until 1796482355
UAK-268 | CLAIMED | kit-a18 | until 1796372181 (EXPIRED: release --expired --read-summary TOKEN)
UAK-271 | REVIEW | kit-a19 | until 1796458816
UAK-272 | REVIEW | kit-a20 | until 1796482215
UAK-276 | REVIEW | kit-a5 | until 1796482232
UAK-278 | REVIEW | kit-a2 | until 1796461290
UAK-279 | CLAIMED | kit-a39 | until 1796417262
UAK-280 | CLAIMED | kit-a21 | until 1796372188 (EXPIRED: release --expired --read-summary TOKEN)
UAK-283 | CLAIMED | kit-a26 | until 1796484456
UAK-285 | CLAIMED | kit-a42 | until 1796419951
UAK-292 | CLAIMED | kit-a36 | until 1796418089
UAK-296 | CLAIMED | kit-a22 | until 1796372166 (EXPIRED: release --expired --read-summary TOKEN)
UAK-299 | CLAIMED | kit-a43 | until 1796419929
UAK-302 | CLAIMED | kit-a41 | until 1796417271
UAK-305 | CLAIMED | kit-a40 | until 1796417255
UAK-312 | CLAIMED | kit-a33 | until 1796413998
UAK-313 | CLAIMED | kit-a34 | until 1796415581
UAK-314 | CLAIMED | kit-a35 | until 1796414012
UAK-315 | CLAIMED | kit-a37 | until 1796417283

Blockers: BLOCKED tasks; use status --task ID --summary.
Current decisions (last 5):
- 1796400012 | plan --amend | JoahanMorales/JoahanMorales | amended: UAK-283 | Why: scope or criteria fixed before review
- 1796401181 | UAK-313 | invalid byte = one ?; U+FE0F/ZWJ/ZWNJ = ? on purpose; always source untrusted.sh | Why: one cleaner, one contract
- 1796403819 | plan --amend | JoahanMorales/JoahanMorales | amended: UAK-292 Paths: kit/.uak/bin/lib/cache.sh#rc_lock,#rc_reap,#rc_held,#rc_unlock,#rc_get,#rc_put,#cache_put, kit/.
- 1796403844 | allow | JoahanMorales | test change: UAK-292 | Why: Three cases of test_read_cache.py pin the old cache lock's files (lock/pid, a reaper lock) that UAK-291's lock do
- 1796404955 | plan --amend | JoahanMorales/JoahanMorales | amended: UAK-318 Paths: kit/.uak/bin/lib/tests.sh#TF_PROTECT, kit/.uak/bin/loop#protect, kit/.uak/tests/test_test_names_

Global next step: available P0; else review PRs, tests, demo, rehearsal.
Why: bounded snapshot to resume without rereading history.
