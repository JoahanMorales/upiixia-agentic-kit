# v7.1 amend: UAK-438 lands a probe, and holds test_parallel_serial.py for a traceback on a hang

Three runs did not reproduce the Windows failure; a new macOS hang appeared.

## UAK-438 · The two jobs that failed in the v7.0.0 release run with no test failing are explained

- **Type:** test
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** -
- **Paths:** kit/.uak/tests/test_hook_session_start_clones.py, kit/.uak/tests/timings/test_hook_session_start_clones.txt, kit/.uak/tests/timings/test_setup_planning.txt, kit/.uak/tests/test_parallel_serial.py
- **Reads:** .github/workflows/test.yml, scripts/ci_timings.py, scripts/ci_shards.py
- **Test-First:** no (a finding and numbers; a test only if the cause is in the kit)
- **Acceptance:**
  - what was seen (run 49635451597, full matrix on the release branch, 2026-12-15): `windows (20)` ended with process exit code 2304 in the middle of `test_hook_session_start_clones`, no case reported as failed; `suite (macos-latest, 3)` took 845 s against 441 s in its table and `test_setup_planning` was cut at the job's bound. Windows passed when run again. The same family as the Windows exit 3840 seen in v7.0
  - after: the pull request says, from the job logs of that run and of five green runs of main, what ended the Windows process (the kit, the test, or the runner) and whether the macOS job was a slow runner or a file that grew; if the cause is in the kit or the test it is fixed with a case that fails before; if it is the runner, the two timing files are written from green runs of main so that one slow runner does not cut the file, and the pull request says so in one line
  - no CI cap in `.github/workflows/test.yml` changes (those are the human's)
  - (amend 2026-12-16, asked by the author) three full-matrix runs on the branch did not reproduce the Windows exit 2304, and reading `start_kill_tree` found no path from the hook to the step's own shell; so for the Windows job the task is met by a Windows-only probe in test_hook_session_start_clones.py that, the next time it happens, leaves in the job log the chain of ancestors of the test with their exit codes and the processes under it at that second (it prints nothing on other systems and changes no case), plus a note in that test file's own header that says what was ruled out; the cause itself goes to a later task once a log shows it. The third run found a second, different macOS failure: test_parallel_serial printed its last seed and then nothing for 24 minutes until the job's bound cut it (a hang after the seeds, not a slow runner). The task also holds kit/.uak/tests/test_parallel_serial.py for one thing only: a `faulthandler.dump_traceback_later` (and a line before and after `checks.result()` and `side.shutdown()`) so the next hang shows where it stands; no case, bound or timing of that file changes
- **Tests:** kit/.uak/tests/test_hook_session_start_clones.py
- **Verify:** `python3 kit/.uak/tests/test_hook_session_start_clones.py && python3 kit/.uak/tests/test_ci_timings.py`
- **Next step:** `gh api repos/JoahanMorales/upiixia-agentic-kit/actions/runs/49635451597/jobs --paginate -q '.jobs[]|select(.conclusion!="success")|.id'`
