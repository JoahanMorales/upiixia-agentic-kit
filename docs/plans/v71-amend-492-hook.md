# v7.1 amend: UAK-492, the switch is read by the hook

The check moves to the hook that starts the publish: kit/.uak/bin/tokens is held by UAK-432.

## UAK-492 · With the black box off, no hook publishes token counts either

- **Type:** bug
- **Priority:** P0
- **Estimate:** 2 h
- **Depends on:** UAK-352
- **Paths:** kit/.uak/bin/hook#tokens_publish, kit/.uak/docs/CLI.md#row:tokens, kit/.uak/docs/WHY.md#new:row:UAK-492, kit/.uak/tests/test_tokens_switch.py, kit/.uak/tests/timings/test_tokens_switch.txt
- **Reads:** kit/.uak/bin/tokens, kit/.uak/bin/bb, kit/.uak/bin/lib/config.sh, kit/.uak/docs/BLACKBOX.md, kit/.uak/tests/test_tokens_coverage.py, kit/.uak/tests/test_tokens_publish_reach.py, kit/.uak/tests/test_tokens_pause_said.py
- **Test-First:** yes
- **Acceptance:**
  - what was seen (2026-12-23, review of UAK-472 at 992aba099, an install with `--no-blackbox` into a throwaway repository with a local remote): the installed Stop hook still pushed `tokens/<machine>.md` to the claims branch, with the project's absolute path (`Root:`), in a commit with the person's Git name and email. `tokens_publish` of the hook starts `tokens --publish --quiet`, and nothing on that way reads the switch that BLACKBOX.md and the installer name as the way out
  - after: `tokens_publish` of the hook starts nothing when the black box is off, by the same rule as `enabled` of kit/.uak/bin/bb (`UAK_BLACKBOX` as off, 0, no or false; `Blackbox:` of the checkout's read `.uak/PROJECT.md` as off, no, false or 0 in any case). It looks before it sets its 30 min stamp, prints nothing and leaves no black box line, so that turning the box on again publishes at the next Stop. If the value cannot be read, it does what `bb` does in that case. (The check is in the hook and not in kit/.uak/bin/tokens, which UAK-432 holds.)
  - after: `tokens --publish` typed by a person still publishes with the black box off, since they asked for it. Reading (`tokens`, `--team`, the budget check) does not change
  - the team's totals then miss that machine: `--team` goes on counting it as NOT REPORTED where it does today. The row `tokens` of CLI.md says that the switch stops the automatic publish, and that the published file holds the project's path
  - the test runs the installed Stop hook, and the other hooks that call `tokens_publish`, against a local remote: off by the file, off by the variable, on; and looks at every file of the claims branch, not only at tokens/
  - what must not change: with the black box on, the file that is published, byte for byte apart from its time; the 30 min and 24 h waits; the time of a Stop hook. `Root:` stays: `--team` needs it, and the task files carry the worktree's path as well, because the protocol uses it
- **Tests:** off_in_the_file_publishes_nothing, off_by_the_variable_publishes_nothing, a_person_can_still_publish, on_publishes_as_before
- **Verify:** `python3 kit/.uak/tests/test_tokens_switch.py && python3 kit/.uak/tests/test_tokens_coverage.py && python3 kit/.uak/tests/test_tokens_publish_reach.py && python3 kit/.uak/tests/test_tokens_pause_said.py`
- **Next step:** `tokens_publish` of kit/.uak/bin/hook (180)
