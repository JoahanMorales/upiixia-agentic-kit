# v7.1 amend: UAK-462, three checks, no product adapter, nothing changed, the whole installer file

The two commands the plan named never ran design-lint, and one of them runs the project's own product command.

## UAK-462 · `install.sh --update` runs the new kit's checks on the project and lists what would turn its CI red, before anything is committed

- **Type:** feature
- **Priority:** P1
- **Estimate:** 4 h
- **Depends on:** -
- **Paths:** install.sh, kit/.uak/tests/test_update_preview.py, kit/.uak/tests/timings/test_update_preview.txt
- **Reads:** kit/.github/workflows/uak.yml, kit/.uak/bin/smoke, kit/.uak/tests/test_update_local_patches.py
- **Test-First:** yes
- **Acceptance:**
  - what was seen (2026-12-16, main 2f26f717b): `grep -n "design-lint" install.sh` finds nothing: an update replaces the engine and prints what it replaced (UAK-259) but runs none of the new checks (read lint, design-lint). One project updated from 5.4.2 to 5.8.0 and its main went red at once (`DESIGN_LINT_FAIL 8 finding(s) in 5 file(s)`), merged red and fixed 7 minutes later; another's CI failed 21 times in one evening at "Kit syntax" after an upgrade
  - after: at the end of `--update`, the installer runs in the project, from the new engine, `bash .uak/bin/smoke` once (what the kit's CI step "Product smoke" runs) and the "Kit syntax" step's command, each bounded to 300 s, and prints `UPDATE CHECK: PASS`, or `UPDATE CHECK: the project's CI would fail at STEP` with the first 5 findings and "fix them in the same pull request as the update"; nothing is committed or reverted
  - `--update --no-check` skips it and says so; a first install never runs it
  - the test updates a throwaway project installed from an older copy of the engine with a file the new design-lint refuses: the output names the step and the file; a clean project gives PASS; `--no-check` runs nothing
  - (amend 2026-12-21, asked by the author before any code) four corrections. (1) The checks are three, not two: the syntax list and the secret scan of `bash .uak/bin/smoke`, the command of the Kit syntax step, and `bash .uak/bin/design-lint` on the project (the two commands named above never run design-lint, so the test line about a file the new design-lint refuses could not pass); the step names printed are `Kit smoke`, `Kit syntax` and `Design lint`. (2) The project's own product adapter (`.uak/bin/smoke-project`: the team's build, tests or app boot) is NOT run by the update: it can write into the project, use the network and take minutes; the output says in one line that the product smoke was not run and names the command (`bash .uak/bin/smoke`); a project with no adapter is not a failure. (3) The checks change nothing: the project's files, its `.git` and the home folder are byte for byte what the update left, also when a check fails or the installer is stopped while they run; what they write goes to a temporary folder removed at the end; no network call. (4) `--no-check` is read by the option parser and the checks are called at the end of the update, both outside any one block: the task holds the whole file `install.sh` until it merges, and changes only those places plus its own marked block `update-preview`
- **Tests:** an_update_names_what_would_fail, a_clean_update_passes, no_check_skips_it, a_first_install_runs_no_check
- **Verify:** `python3 kit/.uak/tests/test_update_preview.py`
- **Next step:** install.sh, the end of the `--update` path, after the local patches are saved
