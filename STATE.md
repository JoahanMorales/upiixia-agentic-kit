# STATE

Phase: execution
Updated: 1796372284
AVAILABLE: (30; last 12) ... UAK-298 UAK-299 UAK-301 UAK-302 UAK-303 UAK-304 UAK-305 UAK-306 UAK-307 UAK-308 UAK-309 UAK-310 
CLAIMED: UAK-259 UAK-261 UAK-265 UAK-268 UAK-271 UAK-272 UAK-275 UAK-280 UAK-283 UAK-291 UAK-296 
BLOCKED: -
REVIEW: UAK-247 UAK-254 UAK-258 UAK-260 UAK-267 UAK-276 UAK-278 
INTEGRATED: (224; last 12) ... UAK-256 UAK-257 UAK-262 UAK-263 UAK-264 UAK-266 UAK-273 UAK-274 UAK-282 UAK-284 UAK-297 UAK-300 
CANCELLED: UAK-002 UAK-005 UAK-149 

Claims (first 24; status --task ID shows detail):
UAK-247 | REVIEW | kit-a8 | until 1796446431
UAK-254 | REVIEW | kit-a4 | until 1796448502
UAK-258 | REVIEW | kit-2 | until 1796446013
UAK-259 | CLAIMED | kit-a12 | until 1796368475 (EXPIRED: release --expired --read-summary TOKEN)
UAK-260 | REVIEW | kit-a9 | until 1796454554
UAK-261 | CLAIMED | kit-a13 | until 1796452364
UAK-265 | CLAIMED | kit-a14 | until 1796372213 (EXPIRED: release --expired --read-summary TOKEN)
UAK-267 | REVIEW | kit-a17 | until 1796449031
UAK-268 | CLAIMED | kit-a18 | until 1796372181 (EXPIRED: release --expired --read-summary TOKEN)
UAK-271 | CLAIMED | kit-a19 | until 1796372174 (EXPIRED: release --expired --read-summary TOKEN)
UAK-272 | CLAIMED | kit-a20 | until 1796372135 (EXPIRED: release --expired --read-summary TOKEN)
UAK-275 | CLAIMED | kit-a15 | until 1796372158 (EXPIRED: release --expired --read-summary TOKEN)
UAK-276 | REVIEW | kit-a5 | until 1796445552
UAK-278 | REVIEW | kit-a2 | until 1796450183
UAK-280 | CLAIMED | kit-a21 | until 1796372188 (EXPIRED: release --expired --read-summary TOKEN)
UAK-283 | CLAIMED | kit-a26 | until 1796386581
UAK-291 | CLAIMED | kit-a25 | until 1796386622
UAK-296 | CLAIMED | kit-a22 | until 1796372166 (EXPIRED: release --expired --read-summary TOKEN)

Blockers: BLOCKED tasks; use status --task ID --summary.
Current decisions (last 5):
- 1796372181 | deadline lease/UAK-268/1796372181 | REQUIRES_RECOVERY | Claim kept; read the summary and use release --expired --read-summary. No work is deleted.
- 1796372181 | deadline lease/UAK-271/1796372174 | REQUIRES_RECOVERY | Claim kept; read the summary and use release --expired --read-summary. No work is deleted.
- 1796372222 | UAK-291 | wait for test change allow before the one push | Why: test_agents_lock_race.py holders run agents_lock cut out of the guard: no $here, cannot load lock.sh 
- 1796372277 | plan --amend | JoahanMorales/JoahanMorales | amended: UAK-291 Paths: kit/.uak/bin/lib/lock.sh, kit/.uak/bin/guard#agents_lock, kit/.uak/tests/test_lock_shared.py, ki
- 1796372284 | allow | JoahanMorales | test change: UAK-291 | Why: One line of the helper lock_function in test_agents_lock_race.py changes (its return value gains the text of lib/

Global next step: available P0; else review PRs, tests, demo, rehearsal.
Why: bounded snapshot to resume without rereading history.
