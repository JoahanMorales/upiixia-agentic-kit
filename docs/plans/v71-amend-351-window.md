# v7.1 amend: UAK-351, the 10 s window and "at most 10 s later" read together

The two sentences could not both hold to the second.

## UAK-351 · A product smoke waits through a dev server's first 5xx instead of failing on it

- **Type:** bug
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** -
- **Paths:** kit/.uak/bin/lib/smoke-init.sh#smoke_boot, kit/.uak/tests/test_smoke_boot_dev_5xx.py, kit/.uak/tests/timings/test_smoke_boot_dev_5xx.txt
- **Reads:** kit/.uak/bin/lib/smoke-init.sh#smoke_probe,#smoke_stop,#smoke_detect, kit/.uak/tests/test_smoke_onboarding.py
- **Test-First:** yes
- **Acceptance:**
  - what was seen (notes of 2026-12-11, v6.13, Claude Code and Cursor: "merge gate smoke fails with next dev ENOENT .next/dev/server/pages/_app/build-manifest.json in the temp candidate; diff only touches pure game logic" and "/ returns 500 (missing .next/dev build-manifest), so every approved task goes to the human queue"; read on main 0349420): the adapter `init-smoke` writes for Next.js boots `npm run dev -- --port $PORT --hostname 127.0.0.1` (`smoke_detect`), whose first request compiles the page, and `smoke_boot` ends its wait at the first 5xx: `[5][0-9][0-9]) break;;`, then BOOT_FAIL
  - after: a 5xx is final only when the app has answered 5xx on every probe for at least 10 s, or at the timeout; a 5xx followed by an answer below 500 inside that window is BOOT_PASS, and the line says so ("answered 500 first, then 200 after N s"). An app that keeps answering 5xx fails as today, with its output, at most 10 s later than today and never after the timeout; an app that exits, and an app that never answers, fail as today
  - the test boots a stand-in server (Python's http.server, started by `smoke_boot` itself as any adapter is) that answers 500 to its first three requests and 200 after: BOOT_PASS; one that always answers 500: BOOT_FAIL within 15 s; one that answers 404: BOOT_PASS at once, as today
  - (amend 2026-12-21, asked by the author and the reviewer) the two lines above cannot both hold to the second: today the smoke fails at the first 5xx, so an app that keeps answering 5xx fails exactly as much later as the window lasts. The window stays "5xx on every probe for at least 10 s" as counted in whole seconds; "at most 10 s later than today" reads "9 to 12 s later than today" (the probe step and the whole-second clock), and never after the timeout
- **Tests:** a_first_5xx_then_200_passes, a_5xx_that_stays_fails_within_the_window, a_4xx_still_passes_at_once
- **Verify:** `python3 kit/.uak/tests/test_smoke_boot_dev_5xx.py && python3 kit/.uak/tests/test_smoke_onboarding.py`
- **Next step:** the `case "$code" in [1-4][0-9][0-9]) rc=0; break;; [5][0-9][0-9]) break;; esac` line of `smoke_boot`
