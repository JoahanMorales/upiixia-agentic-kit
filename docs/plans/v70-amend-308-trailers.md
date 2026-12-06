# v7.0 amend: UAK-308 also holds trailers.sh

The lint this task adds reads every library; trailers.sh was not in the Paths and has bare locals.

## UAK-308 · Every `local` of the other libraries has a first value, and the lint keeps it so

- **Type:** bug
- **Priority:** P2
- **Estimate:** 4 h
- **Depends on:** UAK-241, UAK-252, UAK-256, UAK-258, UAK-268, UAK-271, UAK-275, UAK-276, UAK-278, UAK-293, UAK-297, UAK-299, UAK-300, UAK-306, UAK-307, UAK-313, UAK-318, UAK-319
- **Paths:** kit/.uak/bin/lib/argv.sh, kit/.uak/bin/lib/backlog.sh, kit/.uak/bin/lib/cache.sh, kit/.uak/bin/lib/config.sh, kit/.uak/bin/lib/core.sh, kit/.uak/bin/lib/github.sh, kit/.uak/bin/lib/hints.sh, kit/.uak/bin/lib/json.sh, kit/.uak/bin/lib/ledger.sh, kit/.uak/bin/lib/lint.sh, kit/.uak/bin/lib/lock.sh, kit/.uak/bin/lib/memory.sh, kit/.uak/bin/lib/net.sh, kit/.uak/bin/lib/plan.sh, kit/.uak/bin/lib/security.sh, kit/.uak/bin/lib/smoke-init.sh, kit/.uak/bin/lib/tests.sh, kit/.uak/bin/lib/trailers.sh, kit/.uak/bin/lib/tx.sh, kit/.uak/bin/lib/wait.sh, scripts/kit_lint.py#new:check_bare_local,#new:BARE_LOCAL_ALLOWED,#main, kit/.uak/tests/test_locals_other_libs.py, kit/.uak/tests/timings/test_locals_other_libs.txt
- **Reads:** kit/.uak/tests/test_memory_unset.py, kit/.uak/tests/test_locals_done_merge.py
- **Test-First:** yes
- **Acceptance:**
  - `state_load` of core.sh is the last place the reviewer of UAK-253 named. After: in every other library every name a `local` declares has a value there, with the rule of UAK-306; the test counts them and runs `state_load` under `set -u` on an empty claims folder
  - a check of `scripts/kit_lint.py` fails on a `local` that names a variable with no `=` in any file of `kit/.uak/bin/lib/*.sh` and in the coordination file it reads (read: kit/.uak/bin/uak-coordination, done by UAK-307), naming file and line, unless the name is in `BARE_LOCAL_ALLOWED` with a reason: an allow-list. It passes on the tree after this task and fails on a copy with one bare `local`
  - no behaviour changes: the cases of every existing test of these libraries pass unchanged
  - one task for nineteen files on purpose: each changes only its `local` lines, by one mechanical rule, most by fewer than ten names (about 250 in all, counted 2026-12-04), and the lint can land only when every library passes it
  - (amend 2026-12-06) kit/.uak/bin/lib/trailers.sh joins the Paths: the plan's count left it out, it declares 17 names with no value (lines 234, 247, 261, 278), and the lint of this task reads every file of `kit/.uak/bin/lib/*.sh`, so it could not pass without it. The same rule applies there, nothing else of the file changes
- **Tests:** other_library_locals_have_values, state_load_survives_set_u, the_lint_refuses_a_bare_local
- **Verify:** `python3 kit/.uak/tests/test_locals_other_libs.py && python3 kit/.uak/tests/test_memory_unset.py`
- **Next step:** `grep -nE '^[[:space:]]*local '` over the libraries; `main` of scripts/kit_lint.py after UAK-293
