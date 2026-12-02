# STATE

Phase: execution
Updated: 1796252154
AVAILABLE: UAK-233 UAK-234 UAK-236 UAK-237 
CLAIMED: UAK-238 
BLOCKED: -
REVIEW: -
INTEGRATED: (195; last 12) ... UAK-222 UAK-223 UAK-224 UAK-225 UAK-226 UAK-227 UAK-228 UAK-229 UAK-230 UAK-231 UAK-232 UAK-235 
CANCELLED: UAK-002 UAK-005 UAK-149 

Claims (first 24; status --task ID shows detail):
UAK-238 | CLAIMED | kit-a2 | until 1796266554

Blockers: BLOCKED tasks; use status --task ID --summary.
Current decisions (last 5):
- 1796222977 | plan --amend | JoahanMorales/JoahanMorales | amended: UAK-228 Paths: kit/.uak/bin/lib/review-merge.sh, kit/.uak/bin/lib/github.sh, kit/.uak/tests/test_merge_train.py
- 1796224601 | plan --amend | JoahanMorales/JoahanMorales | amended: UAK-235 Paths: kit/.uak/bin/lib/dash.py#checks_refresh,#un_empty,#task_prs,#un_checks, kit/.uak/tests/test_dash
- 1796233979 | UAK-228 | jq for all five reads; run id from the run's url string | Why: real gh 2.102.0 prints floats and <no value> in Go templates; gh's jq decodes numbers as flo
- 1796246945 | deadline lease/UAK-235/1796239562 | REQUIRES_RECOVERY | Claim kept; read the summary and use release --expired --read-summary. No work is deleted.
- 1796252099 | plan | JoahanMorales/JoahanMorales | tasks added: UAK-238 | Why: backlog without PR (Plan-Channel: claims)

Global next step: available P0; else review PRs, tests, demo, rehearsal.
Why: bounded snapshot to resume without rereading history.
