# v7.1 amend: UAK-390 changes the four zones that its own purpose changes

Why: the text asked that the intake accept exactly what the form accepts and that every case of test_setup_zone_posix.py stay: that case pinned the intake as refusing four zones that the form takes.

## UAK-390 · The intake takes the zones the form takes, and the clock's refusal is in Spanish on the Spanish page

- **Type:** bug
- **Priority:** P2
- **Estimate:** 2 h
- **Depends on:** UAK-330
- **Paths:** kit/.uak/bin/lib/planning.py#INTAKE_ZONE, kit/.uak/bin/lib/workspace.js, kit/.uak/tests/test_intake_zone_form.py, kit/.uak/tests/timings/test_intake_zone_form.txt, kit/.uak/tests/test_setup_zone_posix.py#the_intake_answers_as_before, kit/.uak/bin/lib/planning.py#INTAKE_FIELDS
- **Reads:** kit/.uak/bin/lib/setup.py#TIME_ZONE,#real_zone, kit/.uak/bin/clock, kit/.uak/tests/test_setup_guide.py, kit/.uak/tests/test_setup_zone_posix.py
- **Test-First:** yes
- **Acceptance:** what was seen (2026-12-15, main 0349420e1; follow-ups I6 and 21): `INTAKE_ZONE` (planning.py) is `(UTC|[A-Za-z]+(/[A-Za-z0-9_+-]+){1,2})\Z`; its `fullmatch` is None for `CST6`, `Iceland` and `Japan`, which setup.py's `TIME_ZONE` takes since UAK-296, so a pasted schedule with the zone the clock told the person to type is refused by the intake; the `NOTES` table of workspace.js has no line for the clock's refusal ("the time zone '…' cannot be resolved on this computer …", grep: no match), so the Spanish page shows it in English, after: the intake accepts exactly what the form accepts (the same pattern, then `real_zone`); `NOTES` holds the clock's refusal and its `pip install tzdata` sentence in Spanish, with the zone kept as written, what must not change: every case of test_setup_guide.py (`spanish_journey_has_no_english` included) and test_setup_zone_posix.py, correction (2026-12-25): of the existing tests only the_intake_answers_as_before changes: GMT, CST6, CST6CDT,M3.2.0,M11.1.0 and IST-5:30 are taken by the intake too, and its docstring says so; the intake's own limit of 60 characters for a zone becomes the form's 80
- **Tests:** the_intake_takes_a_posix_zone, the_intake_takes_a_single_word_zone, the_clock_refusal_reads_in_spanish
- **Verify:** `python3 kit/.uak/tests/test_intake_zone_form.py && python3 kit/.uak/tests/test_setup_guide.py`
- **Next step:** `INTAKE_ZONE` and its one use (`type_ == "zone"`) in kit/.uak/bin/lib/planning.py; `var NOTES` in workspace.js
