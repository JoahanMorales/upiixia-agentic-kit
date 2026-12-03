# STATE

Phase: execution
Updated: 1796329604
AVAILABLE: UAK-242 UAK-243 
CLAIMED: UAK-240 UAK-241 UAK-244 UAK-245 
BLOCKED: -
REVIEW: -
INTEGRATED: (201; last 12) ... UAK-228 UAK-229 UAK-230 UAK-231 UAK-232 UAK-233 UAK-234 UAK-235 UAK-236 UAK-237 UAK-238 UAK-239 
CANCELLED: UAK-002 UAK-005 UAK-149 

Claims (first 24; status --task ID shows detail):
UAK-240 | CLAIMED | kit-a1 | until 1796343678
UAK-241 | CLAIMED | kit-a3 | until 1796344004
UAK-244 | CLAIMED | kit-a5 | until 1796343682
UAK-245 | CLAIMED | kit-a2 | until 1796343673

Blockers: BLOCKED tasks; use status --task ID --summary.
Current decisions (last 5):
- 1796319109 | UAK-234 | fold only the path (FOLD list = regions.py fold); # + letter/_/$/non-ASCII starts a region; / or \# in a plain name keeps it a path | Why: acceptance UAK-2
- 1796319168 | plan --amend | JoahanMorales/JoahanMorales | amended: UAK-234 Paths: kit/.uak/bin/lib/backlog.sh#normalize_paths, kit/.uak/bin/lib/plan.sh#plan_regions_check, kit/.u
- 1796319174 | allow | JoahanMorales | test change: UAK-234 | Why: Two cases of test_plan_check.py asserted the bug this task removes: that a region name beyond ASCII (u.py#ñandú
- 1796329175 | plan | JoahanMorales/JoahanMorales | tasks added: UAK-240 UAK-241 UAK-242 UAK-243 UAK-244 UAK-245 | Why: backlog without PR (Plan-Channel: claims)
- 1796329556 | plan --amend | JoahanMorales/JoahanMorales | amended: UAK-241 Paths: kit/.uak/bin/lib/backlog.sh#normalize_paths, kit/.uak/bin/lib/metrics.py#reserve, kit/.uak/tests

Global next step: available P0; else review PRs, tests, demo, rehearsal.
Why: bounded snapshot to resume without rereading history.
