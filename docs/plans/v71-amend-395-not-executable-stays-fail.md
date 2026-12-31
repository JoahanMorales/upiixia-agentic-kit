# v7.1 amend: UAK-395 keeps main's FAIL for a commit-msg hook that is not executable

Why: the plan's sentence would turn a FAIL of main into a WARN: with a non-executable hook git skips it, and doctor would go from exit 1 to PASS; found in review round 1.

## UAK-395 · doctor says when this repository's own commit-msg hook is gone, and a pipe as settings.json never stops it

- **Type:** bug
- **Priority:** P2
- **Estimate:** 2 h
- **Depends on:** UAK-330
- **Paths:** kit/.uak/bin/doctor#settings_py,#new:block:own-commit-msg, kit/.uak/tests/test_doctor_own_hooks.py, kit/.uak/tests/timings/test_doctor_own_hooks.txt
- **Reads:** .githooks/commit-msg, kit/.uak/tests/test_hooks_health.py, kit/.uak/tests/test_doctor_stability.py
- **Test-First:** yes
- **Acceptance:**
  - what was seen (read on 2026-12-15; follow-ups 45 and 54): doctor skips `commit-msg` in the kit's own repository (lines 110 to 112, "no commit-msg there"), but since UAK-305 its `.githooks` holds `commit-msg` (`ls .githooks`: commit-msg pre-commit pre-push), so deleting it is never said. A FIFO as .claude/settings.json: follow-up 54 says doctor opens the file and would hang; in a bare throwaway repository doctor ended in under 25 s (exit 1, no line about settings), so the case of an installed project is not known
  - after: in the kit's own repository a missing or non-executable `.githooks/commit-msg` is a WARN that names it and how to restore it (`git checkout origin/main -- .githooks/commit-msg`); in an installed project a FIFO, a folder or a link loop as .claude/settings.json is named and never read, and doctor ends in under 10 s
  - every case of test_hooks_health.py and test_doctor_stability.py passes unchanged
  - amended 2026-12-30: a `.githooks/commit-msg` that is there but not executable stays what main already says, a FAIL said once with its fix and exit 1 (git skips such a hook, so doctor must not pass); only the missing hook is the new WARN. The words "or non-executable" of the line above no longer hold
- **Tests:** the_own_commit_msg_hook_missing_is_said, a_fifo_settings_file_is_named_not_read
- **Verify:** `python3 kit/.uak/tests/test_doctor_own_hooks.py && python3 kit/.uak/tests/test_hooks_health.py`
- **Next step:** the `for hk in pre-commit pre-push commit-msg` loop of kit/.uak/bin/doctor (its commit-msg skip goes into the new block `own-commit-msg`), then `settings_py`, the one place doctor opens .claude/settings.json
