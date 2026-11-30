# STATE

Phase: execution
Updated: 1796000410
AVAILABLE: UAK-167 UAK-212 
CLAIMED: UAK-211 
BLOCKED: -
REVIEW: -
INTEGRATED: (171; last 12) ... UAK-199 UAK-200 UAK-201 UAK-202 UAK-203 UAK-204 UAK-205 UAK-206 UAK-207 UAK-208 UAK-209 UAK-210 
CANCELLED: UAK-002 UAK-005 UAK-149 

Claims (first 24; status --task ID shows detail):
UAK-211 | CLAIMED | kit-a4 | until 1796000037 (EXPIRED: release --expired --read-summary TOKEN)

Blockers: BLOCKED tasks; use status --task ID --summary.
Current decisions (last 5):
- 1795985083 | allow | JoahanMorales | test change: UAK-166 | Why: the bound of dash.html goes from 256 to 320 KiB, as the amend v612-amend-166-size.md says
- 1795986847 | plan --amend | JoahanMorales/JoahanMorales | amended: UAK-163 Paths: pages/setup/js-01-core.js, pages/setup/js-06-blocked-resume.js, pages/setup/js-07-closed-roles.j
- 1795992400 | allow | JoahanMorales | test change: UAK-163 | Why: the join screen is written like the other screens, so the order assertion of the ten setup screens leaves it out
- 1795993973 | plan --amend | JoahanMorales/JoahanMorales | amended: UAK-211 Paths: kit/.uak/bin/clock, kit/.uak/bin/lib/dash.py#build,#new:event_times, pages/dash/js-20-countdown.
- 1796000410 | deadline lease/UAK-211/1796000037 | REQUIRES_RECOVERY | Claim kept; read the summary and use release --expired --read-summary. No work is deleted.

Global next step: available P0; else review PRs, tests, demo, rehearsal.
Why: bounded snapshot to resume without rereading history.
