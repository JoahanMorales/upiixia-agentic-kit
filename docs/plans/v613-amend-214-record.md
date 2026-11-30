## UAK-214 · The test of the killed setup server does not fail when the child is already gone

- **Type:** fix
- **Priority:** P1
- **Estimate:** 5 h
- **Depends on:** UAK-212
- **Paths:** kit/.uak/bin/lib/setup.py, kit/.uak/tests/test_setup_processes.py, kit/.uak/tests/timings/test_setup_processes.txt
- **Acceptance:**
  - `no_child_survives_sigkill_on_linux` no longer fails with `ProcessLookupError` when the child ends between the check and the signal of its clean-up; the assertion it makes (the child dies with a server killed by SIGKILL) stays as strict as today. Why: run 46332870612 of main (2026-11-30, the merge of UAK-211) failed only with "FAIL no_child_survives_sigkill_on_linux: ProcessLookupError: [Errno 3] No such process"; the next run of main, with the same code, passed; main was red for an hour and nobody could merge
  - the cause is found and written in the hand-in, not guessed: which call raised (the clean-up after the assertion, `Wizard.stop`, or another), shown by reading the traceback of that run or by reproducing it; every other clean-up of the file that signals a process by number is checked for the same race
  - the file passes 20 times in a row on Linux, and the count is in the hand-in
  - the setup server leaves no record of its children behind when it ends: the record (`uak-wizard.children` in the git directory) is never written or created again after the way out removed it, and it is never left empty; the write and the removal cannot cross. The cause is shown before the fix (which thread writes after the removal, or where the process ends between creating the file and writing it), with a test that forces that order and fails without the fix. Why: the 20 runs this task asks for (2026-11-30) passed 18 times; the 2 failures were "FAIL no_child_survives_sigterm: AssertionError: SIGTERM: no record is left", and a loop of that case alone failed 2 times in 40 with the record present and empty after the server had ended. That is the product, not the test: a record left behind makes the next start treat numbers of processes that are not its own as its children's (it checks their start time before any signal, so nothing is killed, but it says so to the person), and it is a second way for main to go red by chance
  - the assertion of `no_child_survives_sigterm` is not weakened and gets no wait or retry added; after the fix that case passes 100 times in a row alone, and the whole file 20 times in a row, and both counts are in the hand-in
- **Tests:** a_child_that_already_ended_is_not_an_error, a_write_after_the_way_out_leaves_no_record
- **Verify:** `python3 kit/.uak/tests/test_setup_processes.py`
- **Next step:** `no_child_survives_sigkill_on_linux`, `alive` and `Wizard.stop` in kit/.uak/tests/test_setup_processes.py; the log of job 141566549710
