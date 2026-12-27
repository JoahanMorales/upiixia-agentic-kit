# v7.1 amend: UAK-449, the adapter gets the gate's environment

A local pass became a refusal at the gate.

## UAK-449 · `smoke --affected` runs the project's product smoke as the gate does, so lint and type errors show before the hand-in

- **Type:** bug
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** -
- **Paths:** kit/.uak/bin/smoke, kit/.uak/tests/test_smoke_affected_product.py, kit/.uak/tests/timings/test_smoke_affected_product.txt
- **Reads:** kit/.uak/bin/lib/smoke-init.sh, kit/.uak/bin/lib/review-merge.sh#rm_run_smoke, kit/.uak/tests/test_red_amended_verify.py
- **Test-First:** yes
- **Acceptance:**
  - what was seen (2026-12-16, main 2f26f717b): `smoke --affected` turns product mode into package mode (smoke:27) and ends with `PRODUCT_UNVERIFIED: --package-only does not run the app nor enable product auto-merge.` (smoke:462) without running `.uak/bin/smoke-project`; the gate runs it on the candidate. In the largest project the project's adapter ran ruff and `tsc -b`: 8 of the 9 failed CI runs and 4 gate refusals were lint or type errors found after an approval, and authors reported `smoke --affected` as "package-only, PRODUCT_UNVERIFIED" five times
  - after: with `--affected` and an executable `.uak/bin/smoke-project`, smoke runs the adapter once (`smoke-init.sh gate`, as the gate does) after the affected tests and prints its verdict line (`PRODUCT_PASS`, `PRODUCT_FAIL` and its first failing line); a FAIL makes the exit non-zero; no adapter keeps today's line
  - on PASS it writes the tip's SHA to `uak-out/smoke-affected` in the main checkout's git dir (the stamp UAK-450 reads)
  - `--list` and the merge gate's own call (which never passes `--affected`) are unchanged; this block is not UAK-360's `affected-verify`
  - the test: a throwaway project whose adapter runs a stand-in linter that fails on a marker: `smoke --affected` prints `PRODUCT_FAIL` and exits non-zero; without the marker `PRODUCT_PASS`, exit 0 and the stamp; no adapter: `PRODUCT_UNVERIFIED` as before
  - (amend 2026-12-22, after the first review) the adapter must get exactly the environment the merge gate's call gives it: in package mode `smoke` sets `PYTHONIOENCODING` and `PYTHONUTF8` for its own tests on a line outside every region, and the block inherited them, so a check that prints a character outside the console's code page passed here and failed at the gate. The task holds the whole file `kit/.uak/bin/smoke` until it merges; it changes only that one line (to keep the caller's two values) and its own block `affected-product`, which gives them back to the adapter and sets `UAK_PORT` as the gate does. After the run, when the adapter changed tracked files, no stamp is written and one line names the files and says the merge gate refuses that
- **Tests:** affected_runs_the_adapter, a_failing_adapter_fails_affected, a_pass_writes_the_stamp, no_adapter_is_said_as_before
- **Verify:** `python3 kit/.uak/tests/test_smoke_affected_product.py`
- **Next step:** kit/.uak/bin/smoke, before the `if [ "$mode" = package ] || [ "$mode" = light ]` that prints PRODUCT_UNVERIFIED
