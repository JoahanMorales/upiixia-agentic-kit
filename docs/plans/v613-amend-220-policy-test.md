## UAK-220 · A comment does not keep `dash.py` with the human at the gate

- **Type:** fix
- **Priority:** P1
- **Estimate:** 2 h
- **Depends on:** UAK-213
- **Paths:** kit/.uak/bin/lib/status.sh, kit/.uak/tests/test_generated_scope.py, kit/.uak/tests/test_merge_engine_policy.py, kit/.uak/tests/timings/test_generated_scope.txt, kit/.uak/tests/timings/test_merge_engine_policy.txt
- **Acceptance:**
  - under `Merge-Engine: ci`, a task whose only engine file is `kit/.uak/bin/lib/dash.py` is no longer sent to the human for it: no file the gate loads (`bin/uak`, `bin/uak-coordination`, every `.sh`, `.awk` and `.tsv` of `lib/`) names `dash.py`. Today one comment does (`status.sh`, "lib/dash.py computes the same ones"); it is reworded so that it says the same without the file's name. The rule of `rm_released_lib` is not changed or loosened. Why: the merge of UAK-167 (2026-11-30), the first after UAK-213, passed its generated page and still ended in `MERGE_HUMAN UAK-167 | Shared resource/CI needs a human: kit/.uak/bin/lib/dash.py`; every task of the dashboard edits that file, so every one of them was landed by a person who added no check
  - `released_set_matches_the_source_chain` of `test_merge_engine_policy.py` held the opposite as an example: its last loop says `dash.py` and `ledger_py.py` must stay with the human because a loaded file names them. `dash.py` leaves that loop, `ledger_py.py` stays (a loaded file runs it), and nothing else of that case changes: the released set must still equal the `.py` and `.html` that no loaded file names. Why: the first build of this task (2026-11-30, run 46516452453) was red only on that line, "dash.py is named by a loaded file"; the line recorded what the rule gave on the day it was written, not a decision that the dashboard's engine is the human's
  - a test reads the released list of the repository's own tip and fails when `dash.py` is not in it, with a message that names the loaded file and the line that mentions it, so that the next comment that names it is caught by CI and not by a merge that stops
  - nothing that the gate calls is released by this: the test also holds that no loaded file runs or sources `dash.py` (it is started only by `bin/dash`, which the gate does not load); if one does, the task stops and says so instead of rewording
- **Tests:** dash_py_is_released_under_ci, no_loaded_file_runs_dash_py
- **Verify:** `python3 kit/.uak/tests/test_generated_scope.py && python3 kit/.uak/tests/test_merge_engine_policy.py`
- **Next step:** `rm_released_lib` in kit/.uak/bin/lib/review-merge.sh (a `.py` of lib is released only when no loaded file names its basename, comments included); line 32 of kit/.uak/bin/lib/status.sh
