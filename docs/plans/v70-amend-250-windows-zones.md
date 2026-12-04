# v7.0 stability amend: UAK-250 makes the zones of the setup page work on Windows

## UAK-250 · `uak clock` refuses a time zone it cannot resolve

- **Type:** bug
- **Priority:** P0
- **Estimate:** 2 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/clock, kit/.uak/bin/lib/setup.py#SetupHandler.schedule, kit/.uak/tests/test_clock_zone.py, kit/.uak/tests/timings/test_clock_zone.txt
- **Reads:** kit/.uak/tests/test_dashboard_countdown.py
- **Test-First:** yes
- **Acceptance:**
  - a hackathon repository on v6.6.0 (2026-11-21): the kit answered FREEZE before the event began. Git Bash ships no zoneinfo, so an IANA zone is computed as UTC with no warning, and every epoch `clock --write` wrote was 6 hours early; `clock` checks nothing (read in the code, 2026-12-03; the zoneinfo of Git Bash is from the findings, not checked on a Windows machine). After: before computing anything, `clock` checks that the zone resolves; one that does not is refused (exit 2, nothing written) with the zone given and what to pass instead: a POSIX zone with its offset (`CST6` for UTC-6, `CST6CDT` where daylight time applies)
  - `UTC`, `Etc/UTC`, `GMT` and a POSIX zone with an offset are accepted where zoneinfo is missing; an IANA zone is accepted where zoneinfo has it
  - the output prints the start, the freeze and the deadline in the given zone and in UTC side by side, and `--write` prints the three epochs it wrote with both, so a person sees a 6-hour error
  - the test reproduces the missing zoneinfo on Linux and macOS (`TZDIR` pointing at an empty folder) and runs in the Windows job of CI; the hand-in links that job's run
  - for a zone that resolves, the epochs written are the same as today
  - refusing is not enough (the author, 2026-12-03, from the Windows job of CI): Git Bash for Windows resolves NO zone by its IANA name, the setup page offers `America/Mexico_City` first, and the tests of the setup form passed on Windows only because the clock read it as UTC in silence: every schedule set from the setup page on Windows was six hours off. After: when `date` cannot resolve a zone the clock tries, in this order, (1) Python's `zoneinfo` when it has the zone (it computes the epochs itself), (2) a short list written in the clock of zones that have ONE offset all year and have had it since 2023 (Mexico's zones without daylight time, Central America, Colombia, Peru, Ecuador, Bolivia, Venezuela, Argentina, Uruguay, Paraguay only if it has none, and the like: each with its POSIX zone, and one comment that says where the list was checked and when), and only then (3) the refusal. A zone with daylight time is never in the list
  - when the answer came from (1) or (2) the output says so in one line (`zone America/Mexico_City read as CST6: this computer has no zone data`), and the epochs are the same as on a computer that has the zone (the test compares the two on Linux, where both ways can run)
  - the tests of the setup form and of the setup's schedule pass on Windows without a changed line: `America/Mexico_City` now gives the right epochs there. The Windows job's log shows the line of the list for that zone
  - the setup page shows the clock's refusal whole (today it keeps the last 400 characters, so the sentence starts in the middle), and for a zone the clock refuses it says what to choose instead
- **Tests:** an_unresolvable_zone_is_refused, a_posix_zone_works_without_zoneinfo, clock_prints_local_and_utc, the_refusal_names_a_posix_zone
- **Verify:** `python3 kit/.uak/tests/test_clock_zone.py`
- **Next step:** `epoch` and `show` in kit/.uak/bin/clock, and the line that sets `zone`
