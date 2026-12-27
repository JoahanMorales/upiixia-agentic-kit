# v7.1 amend: UAK-504, the design picker's test leaves the table of slow files

Why: UAK-503 took a reverse DNS lookup out of the design picker. The first full CI run after it (51965180926, 2026-12-26) measured test_design_pick at 21.3 s on macOS, 13.3 s on Linux and 22.2 s on Windows; the table still says 439 s and the six suite shards are predicted with 412 s that no longer exist.

## UAK-504 · The design picker's test: the time macOS measured after UAK-503

- **Type:** chore
- **Priority:** P0
- **Estimate:** 30 min
- **Depends on:** UAK-503
- **Paths:** kit/.uak/tests/test_ci_shards.py#MEASURED_MACOS_S, kit/.uak/tests/timings/test_design_pick.txt
- **Reads:** kit/.uak/tests/test_ci_timings.py, scripts/ci_timings.py, kit/.uak/tests/test_design_pick.py
- **Test-First:** no
- **Acceptance:**
  - kit/.uak/tests/timings/test_design_pick.txt holds what `python3 scripts/ci_timings.py --run 51965180926 --write test_design_pick` writes (ci 27, windows 28, with its two comment lines).
  - In kit/.uak/tests/test_ci_shards.py only the entry `"test_design_pick"` leaves `MEASURED_MACOS_S`: that table anchors the slow files to what CI measured, within 15 %, and this file is no longer one of them (21 s measured, and the rule's entry of 27 s, the measure x 1.25, can never sit within 15 % of it). No other entry, case or assertion changes.
  - test_ci_shards, test_ci_timings and test_ci_tiers pass; no job count, bound or margin changes.
  - Why no test first: no behaviour changes; a number in a table follows a measurement.
- **Verify:** `python3 kit/.uak/tests/test_ci_shards.py && python3 kit/.uak/tests/test_ci_timings.py && python3 kit/.uak/tests/test_ci_tiers.py`
- **Next step:** the maintainer writes it from the run named above
