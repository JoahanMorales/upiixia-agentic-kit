# v7.1 amend: UAK-413 keeps two refusals of main

## UAK-413 · The other ways to turn the kit's git hooks off are refused, and a read is not

- **Type:** bug
- **Priority:** P1
- **Estimate:** 4 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/guard#hooks_path_off, kit/.uak/tests/test_guard_hooks_path_more.py, kit/.uak/tests/timings/test_guard_hooks_path_more.txt
- **Reads:** kit/.uak/tests/test_guard_hooks_path.py, kit/.uak/bin/wt, kit/.uak/bin/doctor
- **Test-First:** yes
- **Acceptance:** what was seen (follow-up 120; played on 2026-12-15 on main 0349420e1 through `guard check`): allowed: `env -S git\ config\ core.hooksPath\ x`, `$(which git) -c core.hooksPath=x commit -m a`, `git${IFS}config core.hooksPath x`, `git difftool --extcmd=sh HEAD`, `git filter-branch --msg-filter cat HEAD`, `GIT_DIR=/tmp/x git commit -m a`. Refused although nothing turns hooks off: `git config core.hooksPath | xargs echo`, `git config --global --edit`, and `git -c core.hooksPath=.githooks commit -m a` (the kit's own folder, while `git config core.hooksPath .githooks` is allowed), each with the sentence "core.hooksPath set by this command … turns the kit's git hooks off", after: the first six are refused with the reason of `hooks_path_off`, as are backticks for the program word, a key built at run time (`core.hooks$(echo P)ath`, already refused, stays so), `git filter-branch --env-filter/--index-filter` and `git --git-dir=… commit`; the read `git config core.hooksPath | xargs echo` passes; the other two (`git config --global --edit` and a per-command `-c` of the kit's own folders) stay refused, as main's test_guard_hooks_path.py asks (decided 2026-12-24: letting them pass would loosen a guarantee for little use), the two mutation survivors of UAK-327's review are caught: the row `echo .githooks; git config core.hooksPath '.githooks '` and a `--get`/`--list` read flag, what must not change: every case of the test_guard_*.py files
- **Tests:** env_split_and_substituted_programs_are_refused, filter_branch_difftool_and_git_dir_are_refused, a_piped_read_passes, the_trailing_space_folder_is_not_the_kits
- **Verify:** `python3 kit/.uak/tests/test_guard_hooks_path_more.py && python3 kit/.uak/tests/test_guard_hooks_path.py`
- **Next step:** the loop of `hooks_path_off` over the words of each segment: the program word and the `env -S` split
