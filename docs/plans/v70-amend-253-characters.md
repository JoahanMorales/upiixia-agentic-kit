# v7.0 stability amend: UAK-253 counts a lesson in characters, where it is written and where it is shown

## UAK-253 · `uak next` and `status` do not stop on macOS, and a long lesson says its length

- **Type:** bug
- **Priority:** P0
- **Estimate:** 2 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/lib/memory.sh#mem_for_task,#learn_mutate,#mem_select, kit/.uak/tests/test_memory_unset.py, kit/.uak/tests/timings/test_memory_unset.txt
- **Reads:** kit/.uak/tests/test_lessons_loop.py, kit/.uak/bin/lib/status.sh, kit/.uak/bin/uak-coordination
- **Test-First:** yes
- **Acceptance:**
  - `mem_for_task` declares `local paths out shown= sim line` and reads `$out` when the task has no Paths, where `out` was never set: "out: unbound variable" on macOS bash 3.2 for `uak next` and `uak status` (read in the code, 2026-12-03). After: every local of `mem_for_task` has a value before it is read; the test runs it with bash under `set -u` for a task with no Paths, with a cached result and with lessons, and none fails; it runs in the macOS job of CI too (bash 3.2)
  - "A lesson is one fact of 300 characters or fewer" was refused 12 times in the harvest of 2026-12-03 without saying how long the text was. After: the refusal prints the length sent (after the kit joins its lines) and how many characters to cut; the limits of 300 and 12 are unchanged
  - the lessons `uak next` shows for a task with Paths are the same as before (test_lessons_loop.py passes unchanged)
  - the kit runs under `LC_ALL=C`, so the length of a lesson was counted in bytes: 200 letters with an accent were told "400 characters, cut 100" (the reviewer, 2026-12-03, with the real command), and a lesson in Spanish had less room than the sentence promised. The limit, the number in the refusal and "cut M" are in characters, counted in a way that does not depend on the locale; a lesson of 300 accented letters is accepted and one of 301 is refused
  - `mem_select` shows a lesson through a cut at 300 bytes, which showed half of such a lesson and could cut a character in two: a stored lesson is shown whole (it was already held to 300 characters when it was written), or cut at a character
- **Tests:** next_survives_a_task_without_paths_under_set_u, a_long_lesson_says_its_length
- **Verify:** `python3 kit/.uak/tests/test_memory_unset.py`
- **Next step:** the first lines of `mem_for_task` and the `[ "${#text}" -le 300 ]` line of `learn_mutate` in kit/.uak/bin/lib/memory.sh
