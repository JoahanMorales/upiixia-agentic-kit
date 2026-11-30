## UAK-220 · A comment does not keep `dash.py` with the human at the gate

- **Type:** fix
- **Priority:** P1
- **Estimate:** 2 h
- **Depends on:** UAK-213
- **Paths:** kit/.uak/bin/lib/status.sh, kit/.uak/tests/test_generated_scope.py, kit/.uak/tests/timings/test_generated_scope.txt
- **Acceptance:**
  - under `Merge-Engine: ci`, a task whose only engine file is `kit/.uak/bin/lib/dash.py` is no longer sent to the human for it: no file the gate loads (`bin/uak`, `bin/uak-coordination`, every `.sh`, `.awk` and `.tsv` of `lib/`) names `dash.py`. Today one comment does (`status.sh`, "lib/dash.py computes the same ones"); it is reworded so that it says the same without the file's name. The rule of `rm_released_lib` is not changed or loosened. Why: the merge of UAK-167 (2026-11-30), the first after UAK-213, passed its generated page and still ended in `MERGE_HUMAN UAK-167 | Shared resource/CI needs a human: kit/.uak/bin/lib/dash.py`; every task of the dashboard edits that file, so every one of them was landed by a person who added no check
  - a test reads the released list of the repository's own tip and fails when `dash.py` is not in it, with a message that names the loaded file and the line that mentions it, so that the next comment that names it is caught by CI and not by a merge that stops
  - nothing that the gate calls is released by this: the test also holds that no loaded file runs or sources `dash.py` (it is started only by `bin/dash`, which the gate does not load); if one does, the task stops and says so instead of rewording
- **Tests:** dash_py_is_released_under_ci, no_loaded_file_runs_dash_py
- **Verify:** `python3 kit/.uak/tests/test_generated_scope.py`
- **Next step:** `rm_released_lib` in kit/.uak/bin/lib/review-merge.sh (a `.py` of lib is released only when no loaded file names its basename, comments included); line 32 of kit/.uak/bin/lib/status.sh

## UAK-221 · Two tests that fail by chance on Windows no longer turn main red

- **Type:** fix
- **Priority:** P1
- **Estimate:** 6 h
- **Depends on:** UAK-214
- **Paths:** kit/.uak/tests/test_setup_language.py, kit/.uak/tests/test_hook_session_start_clones.py, kit/.uak/tests/timings/test_setup_language.txt, kit/.uak/tests/timings/test_hook_session_start_clones.txt
- **Acceptance:**
  - the cause of each failure is found and written in the hand-in, not guessed, from the logs of the runs or by reproducing it on the Windows runner: `git_failures_are_plain` of `test_setup_language.py` ("TimeoutError: timed out", then `PermissionError: [WinError 32]` on its temporary directory; run 46451588451, job `windows (12)`), and `killed_flush_leaves_no_clone_on_windows` with `killed_bb_flush_is_recovered_and_published_once` of `test_hook_session_start_clones.py` (the clone directory of a killed flush still there; run 46451325383, job `windows (8)`). Why: on 2026-11-30 two commits that changed only documents of plans turned main red, one after the other, each with a different one of these; the same code passed on the next run; nobody can merge on a red main
  - when the cause is in the test (a limit too short for the runner, a directory removed while a child still holds it, a check made before the process it waits for has ended), the test is fixed without weakening what it asserts: no assertion removed, no retry around an assertion, a wait only where it has a stated bound and waits for the event the assertion is about
  - when the cause is in the product (a clone a killed flush really leaves, a server that really does not answer in time), the task stops there: it writes what it found with the evidence, and asks the human for the amend that adds the product's file; it does not make the test pass around a defect
  - each of the two files passes 20 times in a row on the Windows runner (a run of the workflow that repeats them, or the shards of 20 runs), and the count is in the hand-in
- **Tests:** git_failures_are_plain, killed_flush_leaves_no_clone_on_windows, killed_bb_flush_is_recovered_and_published_once
- **Verify:** `python3 kit/.uak/tests/test_setup_language.py && python3 kit/.uak/tests/test_hook_session_start_clones.py`
- **Next step:** the logs of jobs 141963372327 and 141962452768 (`gh run view --job N --log`); how UAK-214 showed its cause before fixing
