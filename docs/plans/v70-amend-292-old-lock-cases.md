# v7.0 amend: UAK-292 changes three cases that pin the old cache lock's files

The author (kit-a36) ran test_read_cache.py on a prototype: three cases pin `lock/pid` and the reaper lock, which UAK-291's lock does not have. Keeping a `pid` file would bring back the race the task removes. This amend adds those three cases and two comment regions of cache.sh to the task's Paths and writes the exception into its acceptance.

## UAK-292 · The read cache's locks and temp folders hold under a non-exclusive `mkdir`

- **Type:** bug
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** UAK-291
- **Paths:** kit/.uak/bin/lib/cache.sh#rc_lock,#rc_reap,#rc_held,#rc_unlock,#rc_get,#rc_put,#cache_put,#rc_pidline,#RC_FORMAT, kit/.uak/bin/lib/lock.sh, kit/.uak/tests/test_read_cache.py#a_cleaner_that_judged_stale_never_removes_a_retaken_lock,#a_holder_cleared_as_slow_neither_unlocks_nor_publishes,#a_fresh_lock_reap_next_to_a_dead_holder_waits_and_gives_up, kit/.uak/tests/test_cache_lock_mkdir.py, kit/.uak/tests/timings/test_cache_lock_mkdir.txt
- **Reads:** kit/.uak/tests/test_claims_perf.py
- **Test-First:** yes
- **Acceptance:**
  - kit/.uak/bin/lib/cache.sh takes its lock with `mkdir "$RC_DIR/lock"` (`rc_lock`) and its reaper's with `mkdir "$RC_DIR/lock.reap"` (`rc_reap`), and claims a temp folder with `mkdir "$tmp"` (`cache_put`, `rc_put`) and `mkdir "$TX"` (`rc_get`) (read 2026-12-04). Under the `mkdir` of Ubuntu 26.04 two writers can both hold the lock, and a reaper can remove a live one. After: both locks are `uak_lock_take` of UAK-291 (the token check of `rc_held` and `rc_unlock` keeps its meaning: a holder that was cleared neither publishes nor removes the next one's lock), and each temp folder is made by `uak_dir_new`, which fails when the folder was already there
  - `uak_dir_new` makes the folder by a step that fails when it exists whatever `mkdir` does: the hand-in says which (`mktemp -d`, or a name file written in it as in the lock) and, for `mktemp`, cites the uutils source at a pinned version for whether its `-d` is exclusive
  - the test runs two writers of the read cache under UAK-291's stand-in `mkdir`, with the interleaving forced: never two publishers of one generation, never a live lock reaped; a temp folder that exists is never reused. The file runs on Linux, macOS and Windows
  - the cases of test_read_cache.py and test_claims_perf.py pass unchanged, but for three cases of test_read_cache.py that pin the OLD lock's files: `a_cleaner_that_judged_stale_never_removes_a_retaken_lock` and `a_holder_cleared_as_slow_neither_unlocks_nor_publishes` look for the holder's name file of UAK-291's lock where they looked for `lock/pid` (the same thing is asserted: the next holder's lock stays), and their two sentences about a lock "older than a minute" say a dead holder's; `a_fresh_lock_reap_next_to_a_dead_holder_waits_and_gives_up` plants a young EMPTY lock (a taker killed between its `mkdir` and its name) where it planted a dead holder's pid file, because UAK-291's lock clears a dead holder itself and takes no reaper lock: its assertions (rc_lock returns 1, it slept between looks, a young `lock.reap` is left alone) stay as they are. `rc_pidline` and the comment that describes the old pid and `lock.reap` scheme go, and the header line of `RC_FORMAT` says the lock of lib/lock.sh. A read with the cache off is as today
- **Tests:** two_cache_writers_never_both_publish, a_live_cache_lock_is_never_reaped, a_temp_folder_that_exists_is_not_reused
- **Verify:** `python3 kit/.uak/tests/test_cache_lock_mkdir.py && python3 kit/.uak/tests/test_read_cache.py`
- **Next step:** `rc_lock`, `rc_reap` and the comment above them in kit/.uak/bin/lib/cache.sh
