# v7.1 amend: UAK-503, its ten test files named one by one

Why: the six suite shards of CI are predicted at 4054 s of the 4080 allowed (2026-12-26), and the test files still to land take them over it. No job, bound or margin changes: the files themselves get faster.

## UAK-503 · The slowest test files run their independent scenes three at a time

- **Type:** chore
- **Priority:** P0
- **Estimate:** 3 h
- **Depends on:** UAK-493
- **Paths:** kit/.uak/tests/test_merge_train.py, kit/.uak/tests/test_merge_one_commit_less.py, kit/.uak/tests/test_merger_role.py, kit/.uak/tests/test_integrate_unreviewed.py, kit/.uak/tests/test_inbox_mark_local.py, kit/.uak/tests/test_done_base_ref.py, kit/.uak/tests/test_adopt_setup_commit.py, kit/.uak/tests/test_adopt_setup_edits.py, kit/.uak/tests/test_done_gate_preview.py, kit/.uak/tests/test_merge_push_reason.py, kit/.uak/tests/timings/test_merge_train.txt, kit/.uak/tests/timings/test_merge_one_commit_less.txt, kit/.uak/tests/timings/test_merger_role.txt, kit/.uak/tests/timings/test_integrate_unreviewed.txt, kit/.uak/tests/timings/test_done_base_ref.txt, kit/.uak/tests/timings/test_adopt_setup_edits.txt, kit/.uak/tests/timings/test_done_gate_preview.txt, kit/.uak/tests/timings/test_merge_push_reason.txt, kit/.uak/bin/lib/gallery_pick.py
- **Reads:** kit/.uak/tests/test_ci_shards.py, kit/.uak/tests/test_ci_timings.py, kit/.uak/bin/lib/setup.py, kit/.uak/bin/lib/design_round.py, kit/.uak/tests/test_design_pick.py
- **Test-First:** no
- **Acceptance:**
  - Nine test files run the scenes that share nothing three at a time (one at a time on Windows), each in its own temporary folder and environment, and print their lines in the old order: test_merge_train, test_merge_one_commit_less, test_merger_role, test_integrate_unreviewed, test_inbox_mark_local, test_done_base_ref, test_adopt_setup_edits (with the `main` it shares with test_adopt_setup_commit, which stays at one), test_done_gate_preview, test_merge_push_reason. Scenes that race on purpose or share a folder stay alone.
  - No scene, input or assertion is removed or changed: the same test names and the same number of result lines as before; a scene that fails still fails the file with its own message; nothing is left behind, also after a red run. The only existing lines that change are the loop of `main` in each file and the few helper lines that made a scene depend on another (a counter under a lock, a copy of a shared table).
  - The design picker (kit/.uak/bin/lib/gallery_pick.py) starts without a reverse DNS lookup, as lib/setup.py and lib/design_round.py already do; what it serves and refuses does not change (test_design_pick passes unchanged).
  - The timing files of the changed tests hold estimates until the first full CI run, and are then corrected with its measured times; test_ci_shards, test_ci_timings and test_ci_tiers pass.
  - Why no test first: nothing the kit does changes; the proof is the same result lines before and after, and product mutations that turn each file red before and after with the same message.
- **Verify:** `python3 kit/.uak/tests/test_ci_shards.py && python3 kit/.uak/tests/test_ci_timings.py && python3 kit/.uak/tests/test_merger_role.py && python3 kit/.uak/tests/test_design_pick.py`
- **Next step:** patches and notes are with the maintainer
