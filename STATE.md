# STATE

Phase: execution
Updated: 1796319174
AVAILABLE: -
CLAIMED: UAK-233 UAK-234 UAK-236 UAK-237 
BLOCKED: -
REVIEW: -
INTEGRATED: (197; last 12) ... UAK-224 UAK-225 UAK-226 UAK-227 UAK-228 UAK-229 UAK-230 UAK-231 UAK-232 UAK-235 UAK-238 UAK-239 
CANCELLED: UAK-002 UAK-005 UAK-149 

Claims (first 24; status --task ID shows detail):
UAK-233 | CLAIMED | kit-a1 | until 1796332553
UAK-234 | CLAIMED | kit-a3 | until 1796333509
UAK-236 | CLAIMED | kit-a4 | until 1796331755
UAK-237 | CLAIMED | kit-a2 | until 1796331738

Blockers: BLOCKED tasks; use status --task ID --summary.
Current decisions (last 5):
- 1796318153 | UAK-233 | codes ahead-base/ahead-depth need CLI row amend | Why: gen_registry requires each code in Result codes
- 1796318195 | plan --amend | JoahanMorales/JoahanMorales | amended: UAK-233 Paths: kit/.uak/bin/lib/status.sh#next_ahead,#status_ahead, kit/.uak/bin/uak-coordination#coord_next, k
- 1796319109 | UAK-234 | fold only the path (FOLD list = regions.py fold); # + letter/_/$/non-ASCII starts a region; / or \# in a plain name keeps it a path | Why: acceptance UAK-2
- 1796319168 | plan --amend | JoahanMorales/JoahanMorales | amended: UAK-234 Paths: kit/.uak/bin/lib/backlog.sh#normalize_paths, kit/.uak/bin/lib/plan.sh#plan_regions_check, kit/.u
- 1796319174 | allow | JoahanMorales | test change: UAK-234 | Why: Two cases of test_plan_check.py asserted the bug this task removes: that a region name beyond ASCII (u.py#ñandú

Global next step: available P0; else review PRs, tests, demo, rehearsal.
Why: bounded snapshot to resume without rereading history.
