# v7.1 amend: UAK-447 also holds the sentences of `next` and of the tick about the freeze

The plan kept a sentence that becomes false once the freeze is moved.

## UAK-447 · A human moves or lifts the freeze for every task with one command, recorded on claims

- **Type:** feature
- **Priority:** P0
- **Estimate:** 4 h
- **Depends on:** -
- **Paths:** kit/.uak/bin/uak-coordination#coord_freeze_allowed,#coord_allow_mutate,#coord_next,#coord_tick_mutate, kit/.uak/bin/uak#new:block:allow-until-args, kit/.uak/docs/CLI.md#row:allow, kit/.uak/docs/WHY.md#new:row:UAK-447, kit/.uak/tests/test_freeze_move.py, kit/.uak/tests/timings/test_freeze_move.txt
- **Reads:** kit/.uak/bin/clock, kit/.uak/bin/lib/review-merge.sh, kit/.uak/tests/test_hack.py
- **Test-First:** yes
- **Acceptance:**
  - what was seen (2026-12-16, main 2f26f717b): the freeze is `Freeze-Epoch` of PROJECT.md on the base (`clock --write` writes the file); claims and merges after it pass only through `coord_freeze_allowed` (uak-coordination:312), which reads `Freeze-Allowed: yes` or one line per ID in `backlog/ALLOW.md`; `allow` takes `ID…` or `--in-flight` (uak:163). In the largest project the person moved the freeze from 21:10 to 22:00, then the organisers extended the event to 07:00: that took a background `sleep 1900` that fired `allow --in-flight` (11 tasks), about 19 single `allow`s, and two teammates were blocked meanwhile
  - after: `UAK_HUMAN=NAME bash .uak/bin/uak allow --until "YYYY-MM-DD HH:MM" [ZONE] --reason TEXT` (human only, as `allow`) appends one line to `backlog/FREEZE.md` on claims: the epoch, the human, the reason; `allow --until none --reason TEXT` lifts it. The time is read as `uak clock` reads one (its zone rules), and a time in the past is refused
  - `coord_freeze_allowed` answers yes for every task while now is before the last `--until` epoch, so claims and merges (the gate calls the same function) go on until then; after it the freeze holds again with its per-task allows
  - DECISIONS gets one line; PROJECT.md is not touched
  - the uak block adds at most four lines (the file holds 316 of 330)
  - the test: freeze in the past, `allow --until` one hour ahead: a claim and a merge pass; at the hour plus one second a claim is refused as before; `--until none` lifts it; without UAK_HUMAN it is refused; a past time is refused
  - (amend 2026-12-16, asked by the reviewer) the plan said the FREEZE line of `uak next` stays unchanged, and that made a false sentence: while the freeze is moved, an agent with no candidate was told "FREEZE since N min: no new tasks unless a human runs … allow ID" and "Idle after freeze: … then stop", though a claim passes; in the event of the autopsy agents would have stopped for hours. While `coord_freeze_allowed` answers yes because of FREEZE.md, `coord_next` says the truth instead (the freeze is moved until the hour, in UTC, by whom; or lifted by whom) and does not tell the agent to stop; the receipt of `coord_tick_mutate` says the same; after the hour the old sentences return. The task holds `#coord_next` and `#coord_tick_mutate` for those sentences only. One more test case: next_tells_the_truth_while_the_freeze_is_moved
- **Tests:** until_lets_every_task_through, the_freeze_returns_after_until, until_none_lifts_it, only_a_human_moves_it, a_past_time_is_refused, next_tells_the_truth_while_the_freeze_is_moved
- **Verify:** `python3 kit/.uak/tests/test_freeze_move.py`
- **Next step:** `coord_freeze_allowed` in kit/.uak/bin/uak-coordination (three lines today)
