# v7.1 amend: UAK-419 keeps the protocol's rules on which reasons are written

Why: PROTOCOL.md says that a task not claimed now gets the kit's own line whatever reason was given, and that a reason the table does not ask for is accepted and written nowhere, and test files pin both. Changing those rules is not this task's; this replaces the amend of the same day that asked for it.

## UAK-419 · An integrate reason is a real one, cleaned, cut at 300 characters, and written in every mode

- **Type:** bug
- **Priority:** P2
- **Estimate:** 3 h
- **Depends on:** UAK-394 (the three tasks change lines of `integrate_mutate`, which has no smaller region: they go shortest first)
- **Paths:** kit/.uak/bin/lib/done.sh#integrate_normal,#integrate_new_record,#integrate_unreviewed_record,#integrate_mutate, kit/.uak/tests/test_integrate_reason_clean.py, kit/.uak/tests/timings/test_integrate_reason_clean.txt
- **Reads:** kit/.uak/bin/lib/untrusted.sh, kit/.uak/bin/lib/core.sh, kit/.uak/bin/lib/review-merge.sh#land_run, kit/.uak/tests/test_integrate_unreviewed.py
- **Test-First:** yes
- **Acceptance:** what was seen (follow-ups 76 and 100; read on main 0349420e1 on 2026-12-15): the reason is checked with `[ -n "$WHY_TEXT" ]` (done.sh lines 167, 322, 325, 358), so a reason of spaces is accepted; it is written into DECISIONS.md and the rejecter's message through `one_line` (core.sh line 112: CR and LF become spaces, nothing else), so other control bytes and a reason of any length go into the claims branch as given, while `land` cleans and cuts at 300; `integrate_new_record` sets `WHY_TEXT="The task's own diff is on $BASE"` (line 262), so a human's `--reason` for an AVAILABLE task is never written, after: a reason empty once spaces are trimmed is refused as a missing one, with today's sentence; every reason written (DECISIONS.md, the message to a rejecter, the record) goes through `uak_clean` and is cut at 300 characters, as `land`; a human's `--reason` is written to DECISIONS.md in both modes wherever PROTOCOL.md asks for one; a task not claimed now keeps its line `Why: The task's own diff is on BASE`, as PROTOCOL.md says, what must not change: every case of test_integrate_unreviewed.py and test_integrate_truthful.py, and the rule of PROTOCOL.md that test_integrate_outside_truth.py pins: a reason the table does not ask for is accepted and written nowhere
- **Tests:** a_reason_of_spaces_is_refused, control_bytes_in_a_reason_are_cleaned, a_long_reason_is_cut_at_300
- **Verify:** `python3 kit/.uak/tests/test_integrate_reason_clean.py && python3 kit/.uak/tests/test_integrate_unreviewed.py`
- **Next step:** the `[ -n "$WHY_TEXT" ] ||` lines of `integrate_unreviewed_record`
