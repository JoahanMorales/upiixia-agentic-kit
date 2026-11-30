# STATE

Phase: execution
Updated: 1796083046
AVAILABLE: UAK-218 UAK-216 
CLAIMED: UAK-217 UAK-220 UAK-221 
BLOCKED: -
REVIEW: -
INTEGRATED: (178; last 12) ... UAK-205 UAK-206 UAK-207 UAK-208 UAK-209 UAK-210 UAK-211 UAK-212 UAK-213 UAK-214 UAK-215 UAK-219 
CANCELLED: UAK-002 UAK-005 UAK-149 

Claims (first 24; status --task ID shows detail):
UAK-217 | CLAIMED | kit-a1 | until 1796084049
UAK-220 | CLAIMED | kit-a5 | until 1796088115
UAK-221 | CLAIMED | kit-a4 | until 1796079297 (EXPIRED: release --expired --read-summary TOKEN)

Blockers: BLOCKED tasks; use status --task ID --summary.
Current decisions (last 5):
- 1796072684 | plan --amend | JoahanMorales/JoahanMorales | amended: UAK-221 Paths: kit/.uak/tests/test_setup_language.py, kit/.uak/tests/test_hook_session_start_clones.py, kit/.ua
- 1796072691 | allow | JoahanMorales | test change: UAK-221 | Why: two lines call another helper with a longer stated wait; the assertion (status 200) is the same
- 1796083028 | allow | JoahanMorales | test change: UAK-217 | Why: the one changed line is the bound of dash.html, 320 KiB to 384 KiB, asked by the task's own criterion (the human 
- 1796083041 | plan --amend | JoahanMorales/JoahanMorales | amended: UAK-220 Paths: kit/.uak/bin/lib/status.sh, kit/.uak/tests/test_generated_scope.py, kit/.uak/tests/timings/test_
- 1796083046 | allow | JoahanMorales | test change: UAK-220 | Why: dash.py leaves the example loop of released_set_matches_the_source_chain; ledger_py.py stays; the rule and the eq

Global next step: available P0; else review PRs, tests, demo, rehearsal.
Why: bounded snapshot to resume without rereading history.
