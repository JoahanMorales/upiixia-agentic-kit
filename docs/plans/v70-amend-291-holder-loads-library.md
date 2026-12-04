# Amend of UAK-291: the lock test's helper loads the library

One helper line of an existing test must change so its cut-out holders can load the new library. Paths gain that helper's region.

## UAK-291 · One lock for the kit that does not trust `mkdir`, and the subagent lock uses it

- **Type:** bug
- **Priority:** P1
- **Estimate:** 4 h
- **Depends on:** UAK-284
- **Paths:** kit/.uak/bin/lib/lock.sh, kit/.uak/bin/guard#agents_lock, kit/.uak/tests/test_lock_shared.py, kit/.uak/tests/timings/test_lock_shared.txt, kit/.uak/tests/test_agents_lock_race.py#lock_function
- **Reads:** kit/.uak/tests/test_agents_lock_race.py, kit/.uak/tests/test_v57_tools.py, kit/.uak/bin/lib/cache.sh
- **Test-First:** yes
- **Acceptance:**
  - Ubuntu 26.04 ships the Rust coreutils (uutils 0.10 or older), whose `mkdir` exits 0 when the folder exists by the time it ends, so two processes both "make" a `mkdir` lock (diagnosis of 2026-12-04; CI rounds of 6 and 8 launches let in with a cap of 4). UAK-284 fixed the subagent lock inside `agents_lock` (its branch: a name file `o.PID.TOKEN[.START]` written after the `mkdir`, held only when it is the only name, a tie-break by PID then TOKEN, an empty lock older than 30 s removed by `rmdir`, the process start on Linux and macOS). After: that mechanism is a library, kit/.uak/bin/lib/lock.sh, with `uak_lock_take DIR WAIT`, `uak_lock_held DIR` and `uak_lock_drop DIR`, and `agents_lock` calls it; nothing else of the guard changes
  - `agents_lock` behaves as on UAK-284's branch: the cases of test_agents_lock_race.py and test_v57_tools.py pass unchanged, its test seam `UAK_TEST_LOCK_PAUSE` keeps its files (`.at`, `.mk`, `.in`, `.saw`) and its refusal and bound stay. lock.sh is sourced only when a subagent launch takes the lock: the hand-in times a plain `guard bash` call before and after
  - the test forces the race on purpose, on every system: a stand-in `mkdir`, placed first on PATH from inside bash (Git Bash included), that does what uutils does: it checks that the path is absent, waits at a barrier file until a second caller has passed the same check, makes the folder and exits 0 when it is a folder by then. Two takers under it: never both hold, in 50 rounds; with a plain `mkdir` lock in place of the library (a copy of the old code) the case is red
  - a taker killed between its `mkdir` and its name, and one killed after taking its name out, leave a lock the next taker gets within the bound; a holder whose PID now belongs to a later process is dead (the cases of UAK-284, run through the library)
  - Bash 3.2 and Git Bash: no `flock`, no tool the kit does not already require; the file runs (not skipped) on the Linux, macOS and Windows jobs
  - found by the author on 2026-12-04: test_agents_lock_race.py cuts `agents_lock` out of the guard (its helper `lock_function`) and runs it alone, so once `agents_lock` calls the library the holders of 8 cases cannot load it. One line of that helper changes, with a human allow: it puts the library's text ahead of the function it cuts out. No assertion of that file changes, and every one of its 10 cases passes.
- **Tests:** two_takers_never_both_hold_under_a_non_exclusive_mkdir, a_plain_mkdir_lock_fails_the_same_race, a_dead_takers_lock_is_taken_again, the_subagent_lock_runs_through_the_library
- **Verify:** `python3 kit/.uak/tests/test_lock_shared.py && python3 kit/.uak/tests/test_agents_lock_race.py`
- **Next step:** `agents_lock` on `origin/feat/uak-284` (the loop with `in`, `at`, `seen`); how the guard finds `$here/lib`
