# v7.1, fifth part: the guard that runs out of time, the gate that empties a checkout's node_modules, and three checks that say ok without having read

The source is the maintainer's list of follow-ups (notes of 2026-12-21 to 2026-12-23): other agents' notes, untrusted.
Every task below was looked for on main 857fa314c on 2026-12-23 before it was written, and what is called "measured"
was run then, bounded, on a 6-core ARM Linux machine with other work on it (bash 5.1, mawk) and in a container with
bash 3.2 and no network (one CPU, the busybox awk: the times of a real Mac are not known). A command shown to the guard
was only text in a JSON payload, never run. No project or person is named.

7 tasks, 28 h, UAK-485 to UAK-491. Two are P0: UAK-485 (the guard) and UAK-486 (the merge gate). Three subjects of the
list are not tasks here, and the last section says why: the installer's fetch (UAK-476 is that task, published and
free), the time of `guard_rules` (measured: it is not the cause), and the guard's clock (UAK-473 stays, after UAK-485).

How they avoid waiting. No two tasks of this plan hold the same region but UAK-485 and UAK-488 (both edit
`check_bash`): UAK-488 is second. UAK-485 waits for UAK-376, whose block `hooks-beat` overlaps every function of the
guard; UAK-486 for UAK-350 (`rm_gate_node`, `rm_link_dir`, `rm_regenerate`); UAK-488 also for UAK-387 (kit/.uak/bin/uak
whole); UAK-489 for UAK-400 (`tf_findings`) and UAK-482 (`test_gate`). UAK-487 and UAK-490 wait for nobody;
UAK-491 waits for UAK-405 (`integrated_outside_check`).

Permission asked at once: UAK-485 and UAK-486 change cases of tests that are, or will be, on main, and UAK-490 a comment and
the probe of one (test_hook_session_start_clones.py; no case changes). Each task
names them in a line that begins "tests of main that change". The human's `uak allow ID --tests` is needed before
`done`, and for no other test.

## UAK-485 · The guard refuses a command too long for it to read before its first pattern, and no pattern of it is a square under bash 3.2

- **Type:** bug
- **Priority:** P0
- **Estimate:** 5 h
- **Depends on:** UAK-376 (its block `hooks-beat` overlaps every function of the guard)
- **Paths:** kit/.uak/bin/guard#check_bash,#new:guard_read_bound, kit/.uak/docs/WHY.md#new:row:UAK-485, kit/.uak/tests/test_guard_read_length.py, kit/.uak/tests/timings/test_guard_read_length.txt, kit/.uak/tests/test_guard_ai_trailer_words.py#a_command_too_long_to_read_is_refused_with_a_line, kit/.uak/tests/test_guard_environment_dump.py#_R6_COST, kit/.uak/tests/test_guard_credential_paths.py
- **Reads:** kit/.uak/bin/guard#json_field_var,#json_field,#norm_cmd,#segments,#rule_segments,#shell_words,#block, kit/.uak/bin/lib/guard_credential_paths.sh, kit/.uak/settings/settings.sprint.json, kit/.uak/tests/test_v592.py#processes
- **Test-First:** yes
- **Acceptance:**
  - what was seen, bash 3.2 (2026-12-23, main 857fa314c, `guard bash claude` in the container): `echo "` and `${x}` 1,000 times 0.36 s, 2,000 times 1.21 s, 4,000 times (16 KB) 4.59 s: a square. The author of UAK-376 saw no answer in 60 s for 30,000. An ORDINARY command meets it too: a here-document of a shell script (`git -C "$r" log -1; f_1 "${a_b}" | sed "s/x/y/"`, one a line) takes 0.96 s at 4 KB, 6.1 s at 9 KB, over 8 s at 18 KB. The line is guard 2160, `case "$swq" in *_*"{"*[,.]*"}"*|…) asd=1;; esac`, four globs with four stars each over the whole command: in a copy of the guard where the line is only `asd=1`, `${x}` × 4,000 takes 0.24 s, × 30,000 1.2 s, and the script 1.4 s at 9 KB and 2.8 s at 18 KB
  - what was seen, every system (2026-12-23, the same main, Linux): `git status`, 30,000 blank lines, `ls` 6.3 s (16,000: 2.2 s; 4,000: 0.35 s); `git commit -m "` and `;` 30,000 times 6.5 s (16,000: 2.3 s; 8,000: 0.8 s); `; true` 20,000 times 7.0 s (5,000: 0.7 s); `<.` 60,000 times over 9 s (15,000: 2.5 s; 8,000: 1.0 s). In all four the time is in one place, the loop over the segments (`while IFS= read -r seg`, guard 2184 to 2634: 2.09 of 2.3 s, 2.22 of 2.5 s, 6.01 of 7.0 s, 1.91 of 2.2 s). The hook is cut at 5 s (settings.sprint.json line 229) and the harness then runs the command unread, so every rule of the guard falls with one long line
  - what ordinary commands need (2026-12-23, only the lengths, of 79,144 shell commands agents ran on one machine): half are under 10 separators, 99 % under 6.2 KB, 99.9 % under 16.2 KB; 74 are over 16 KB, 6 over 32 KB, none over 65,536 bytes (the longest 65,368), one has more than 4,000 separators (5,189) and none more than 8,000. On Linux here-documents of 64 KB take 0.27 to 1.0 s and of 131,072 bytes 0.5 s. So no length alone is right: `;` × 16,000 is 16 KB and takes 2.3 s, a 64 KB file takes 0.3 s
  - after, the bound: `guard_read_bound` is the first line of `check_bash`, before any pattern, and reads two numbers of the command as the hook gave it: its bytes, and its separators (each `;`, `&`, `|`, `<`, `>`, `(`, `)`, backtick, newline and written `\n`). Over either limit it refuses (`block`, exit 2). bash 4 and later: 131,072 bytes and 8,000 separators. bash 3.2: 65,536 bytes and 4,000 separators. No variable raises them
  - after, the sentence, one line, with the number it met: "this command is too long for the guard to read in time (N bytes or N separators; the limit here is L), and a hook that runs out of time lets a command run unread, so it is refused. Nothing ran. Put the text in a file with your file tool and run or pass the file: bash FILE, git commit -F FILE, gh pr create --body-file FILE."
  - after, guard line 2160: no glob with more than one star between two literals runs over a command longer than `SHORT`. For a longer one `asd=1` is set without looking (it only makes the guard read more, never less). The author looks at every `case` over `$1`, `$cmd`, `$rcmd`, `$swq`, `$ctw` and `$envcmd` in `check_bash` (23 on main) the same way under bash 3.2, and the hand-in lists each with its time at the limit
  - cost: a command of at most 4,096 bytes costs no process more than on main (its length is one `${#1}`, and it cannot hold 4,000 separators and be slow: measured 0.35 s on Linux, 0.9 s under bash 3.2 for 4,000 `;`); a longer one costs one awk, linear, that counts the separators. That awk failing, or printing anything but a number, refuses with the sentence `swfail`
  - the test: every shape above at its limit is answered in under 4 s, and one byte or one separator over it is refused with the sentence in under 1 s; the shapes at 10 times the limit too. Here-documents of 20, 40 and 60 KB (a Markdown text, a Python file, a shell script under 4,000 separators) get main's answer. A refused command (`git push --force`) after 60 KB of text is still refused with its own sentence. 40 ordinary commands answer byte for byte as main's guard, as Linux reads them and with `UAK_TEST_SHORT=0`. The rows for bash 3.2 run where the test finds one (macOS) and are named as skipped elsewhere; the hand-in runs them in a container with bash 3.2, and asks for the whole matrix (label `ci-full`) BEFORE the first review
  - tests of main that change: test_guard_ai_trailer_words.py `a_command_too_long_to_read_is_refused_with_a_line` (its last row wants a commit of 2,097,152 characters read; it is now refused as too long; its three rows over 2 MiB pass as they are, the sentence keeps their words); test_guard_environment_dump.py, the second row of `_R6_COST` (a here-document of 10,000 lines, 160 KB, that the guard without the rule must allow: it becomes 3,500 lines); and of UAK-376's test_guard_credential_paths.py, once on main, the two rows of 131,072 and 131,073 characters of `_READ` where the guard runs under bash 3.2, and the sentence `CAP_SAYS` of the second, which the new bound answers first
  - what must not change: every verdict and sentence of a command under the limits; `guard prompt`, `guard agent` and `guard push-ref`; the cap of 2 MiB in kit/.uak/bin/lib/trailers.sh and its callers, and the cap and deadline of guard_credential_paths.sh (now a second net: not removed here)
  - not promised, and said in the row `UAK-485` of WHY.md: a command under both limits made of many segments that each start a process (about 2 to 3 ms a segment: 1,990 of `git commit -m "~/a b c"` take over 5 s). It is linear work inside a loop, and the clock of UAK-473 is what stops it
- **Tests:** every_known_slow_shape_is_answered_in_time_at_the_limit, one_over_the_limit_is_refused_before_any_pattern, ordinary_here_documents_are_read_as_before, a_refused_command_after_a_long_text_is_still_refused, a_short_command_costs_no_process_more, a_failing_count_refuses
- **Verify:** `python3 kit/.uak/tests/test_guard_read_length.py && python3 kit/.uak/tests/test_v592.py && python3 kit/.uak/tests/test_guard_ai_trailer_words.py && python3 kit/.uak/tests/test_guard_environment_dump.py && python3 kit/.uak/tests/test_guard_credential_paths.py`
- **Next step:** the first line of `check_bash` in kit/.uak/bin/guard (1952), then line 2160

## UAK-486 · No command the merge gate runs can reach the checkout's node_modules: the candidate gets folders of its own, never a link

- **Type:** bug
- **Priority:** P0
- **Estimate:** 6 h
- **Depends on:** UAK-350 (`rm_gate_node`, `rm_gate_node_copy`, `rm_link_dir`, `rm_regenerate`)
- **Paths:** kit/.uak/bin/lib/review-merge.sh#rm_gate_node,#new:rm_gate_node_copy,#rm_link_dir,#rm_regenerate, kit/.uak/docs/WHY.md#new:row:UAK-486, kit/.uak/tests/test_gate_node_own_folders.py, kit/.uak/tests/timings/test_gate_node_own_folders.txt, kit/.uak/tests/test_gate_node_next.py
- **Reads:** kit/.uak/bin/lib/review-merge.sh#rm_gate_env,#rm_run_smoke,#rm_run_verify,#rm_generated_check,#rm_regen_run,#rm_regen_drop,#rm_exit_cleanup, kit/.uak/tests/test_v51.py#merge_gate_links_node_modules, kit/.uak/tests/test_generated_conflict.py, kit/.uak/stacks/nextjs/STACK.md, kit/.uak/stacks/expo/STACK.md, kit/.uak/stacks/fastapi-react/STACK.md
- **Test-First:** yes
- **Acceptance:**
  - what was seen (2026-12-23, main 857fa314c): `rm_gate_node` (review-merge.sh 1426) links the candidate's `node_modules` to the worktree's or the main checkout's when the lockfile is the same (`rm_link_dir`, line 1418), and `rm_run_smoke` (1682), `rm_run_verify` (1685) and the `Generated:` commands (1778, 1996) then run the project's own commands in that candidate. `npm ci` empties `node_modules` through a link: reproduced with npm 10.8.2, offline, in two throwaway folders: the checkout's `node_modules` held `dep` and a file KEEP; after `npm ci` in the candidate it held nothing, and the candidate had a real folder. The merge is green and the person's checkout is broken
  - it is the kit's own recipe: the smoke that kit/.uak/stacks/nextjs/STACK.md (41) and expo/STACK.md (37) tell a project to use runs `npm ci`, and fastapi-react/STACK.md (195) says why. UAK-350 closes only the npm the gate itself starts; its comment says "A smoke, a Verify or a generator that runs npm itself comes after and meets the links"
  - after, the rule: when the first command of the project runs in the candidate, and in the worktree of a regeneration, no `node_modules` the gate put there is a link or a junction, and none holds a hard link to a file of a checkout. Every package gets what UAK-350 gives a Next one: a copy of the `node_modules` whose lockfile is the same, copy-on-write where a trial on one file works (`cp -c`, `cp --reflink=auto`), else a plain copy. Decided here against a link that is only taken away before a known `npm ci`: pnpm, yarn, bun, a script of the project and an absolute path to npm would each need a rule
  - after, the order: for a package that names `next`, as UAK-350 leaves it (npm ci first). For any other with the same lockfile, the copy first and `npm ci` only when there is nothing to copy, as today. The links inside a copied folder stay as they are when they lead inside the candidate; a link in it that leads into a checkout (an npm workspace member, `file:`) is made again to the same place of the candidate, or taken out with a line in gate-node.log when the candidate has no such place
  - after, a copy that fails (disk full, no permission): the half-made folder is removed, the log says so in one line, and there is no link instead
  - cost, said in the hand-in with numbers: measured here, 20,000 files of 8 KB (160 MB) copied without copy-on-write in 1.4 s, on a disk whose cache held them. The hand-in gives the seconds and the megabytes for a real Next project and a real Expo one on Linux, and for a folder of 20,000 files on the macOS and Windows jobs. The folder is made once for a candidate, a train included, and goes with it. The log line of a copy keeps its seconds
  - the test, with a stand-in npm that empties `node_modules` through a link as npm 10.8.2 does (and one row with the real npm, offline, where there is one): a smoke, a Verify and a `Generated:` command that each run `npm ci`; the root, a folder two levels down, and a workspace member; a checkout whose own `node_modules` is a link; a command that writes in a file of `node_modules` in place. After each, every byte, name and link of the main checkout's and the worktree's `node_modules` is as before. The same rows are red on main and with UAK-350 alone
  - tests of main that change: test_gate_node_next.py, which UAK-350 adds: `other_packages_keep_the_link` (the packages now have a folder; its rows and its log line are written again), and the rows of `a_next_package_gets_a_real_folder`, `the_gates_npm_never_reaches_the_checkout` and `a_next_package_without_npm_is_copied` that expect a link (`c.linked`). No other: test_v51.py `merge_gate_links_node_modules` reads only that the packages are found, and test_generated_conflict.py makes its own link
  - what must not change: a candidate with the same lockfile still finds its packages with no network; the reasons the gate gives; `rm_exit_cleanup` never follows a link when it removes; the gate commits nothing of `node_modules`
  - not promised, and said in the row `UAK-486` of WHY.md: a command of the project that names the checkout by its path (`UAK_MAIN_CHECKOUT` is given to it for its data), and the virtualenv, which the gate puts on PATH from the checkout (a `pip install` in a smoke writes there, today as after)
- **Tests:** a_smoke_that_runs_npm_ci_leaves_the_checkout_whole, a_verify_and_a_generator_leave_it_whole, a_workspace_member_is_not_reached, no_link_and_no_hard_link_to_a_checkout, a_failed_copy_leaves_no_link, a_same_lockfile_needs_no_network
- **Verify:** `python3 kit/.uak/tests/test_gate_node_own_folders.py && python3 kit/.uak/tests/test_gate_node_next.py && python3 kit/.uak/tests/test_v51.py && python3 kit/.uak/tests/test_generated_conflict.py`
- **Next step:** the pass `links` of `rm_gate_node` in kit/.uak/bin/lib/review-merge.sh as UAK-350 leaves it, the line `if rm_link_dir "${src}node_modules" "$nm"; then`

## UAK-487 · A pull request is parsed by bash 3.2 and its awk programs run on the one-true-awk, before anybody reviews it

- **Type:** feature
- **Priority:** P1
- **Estimate:** 4 h
- **Depends on:** -
- **Paths:** scripts/kit_lint.py#new:bash32_command,#new:check_bash32,#main, scripts/awk_tests.py, kit/.uak/docs/WHY.md#new:row:UAK-487, kit/.uak/tests/test_lint_bash32_and_awk.py, kit/.uak/tests/timings/test_lint_bash32_and_awk.txt
- **Reads:** scripts/kit_lint.py#bash_scripts,#check_portability, scripts/ci_select.py, .github/workflows/test.yml, AGENTS.md
- **Test-First:** yes
- **Acceptance:**
  - what was seen (2026-12-23, main 857fa314c): `check_portability` of kit_lint.py runs `bash -n` with the bash of the machine (line 136), 5 on the Linux job, and a pull request has no macOS job (AGENTS.md rule 8). So a file that bash 3.2 cannot parse passes: `x=$(… case $l in a) echo 1;; esac …)` is `rc 0` for bash 5.1 and "syntax error near unexpected token `;;'" for 3.2 (reproduced in the container). UAK-350 passed its Linux reviews with that shape. And UAK-376 was approved in its twelfth round, then was red on macOS twice: its awk function changed its own argument while `split` read it, which mawk and gawk allow and the one-true-awk does not. The 70 shell files of main (install.sh, the git hooks, kit/.uak/bin and its lib) all parse under 3.2 today
  - after, what kit_lint does alone: `check_bash32` parses every file of `bash_scripts` with a bash 3.2 when the machine has one, and never uses the network. It looks, in this order, at `UAK_BASH32` (a path), `/bin/bash` when that is version 3.2 (a Mac), and a docker image `bash:3.2` that is ALREADY on the machine (`docker image inspect`, then one `docker run --rm --pull never --network none` with the repository read-only, for all files at once; bounded at 60 s). A file that does not parse is a finding: `FILE · bash32-syntax · ` and bash's own line. With none of the three it prints one line, "bash 3.2: not here, so the shell files were not parsed by it (docker pull bash:3.2 once, or set UAK_BASH32)", and passes; with `UAK_LINT_NEED_BASH32=1` the same is a finding, so that CI cannot lose the check in silence
  - after, the awk: `python3 scripts/awk_tests.py --base REF` lists the shell and awk files the branch changed under kit/.uak/bin and kit/.githooks, takes the test files that name them (the choice ci_select.py makes for Windows, imported, not copied) and the ones the branch adds or edits, and runs each with a folder first on PATH whose `awk` is `original-awk`. One line a file, `PASS` or `FAIL`; a file that fails with it and passes with the machine's awk is told as such. `--limit SECONDS` (default 900) is the bound of the whole run, and the files not reached are named and fail it. Without `original-awk` on PATH it says so and exits 2
  - what the human must do (a CI file is the human's, no agent edits it; the hand-in carries it as a patch, not applied): in the Linux suite job that has `matrix.shard.checks`, before "The kit's own rules as checks", a step `docker pull bash:3.2` (pinned by digest) and `sudo apt-get install -y original-awk`; `UAK_LINT_NEED_BASH32: "1"` in the `env:` of the lint's step; and after it, for a pull request, the step `python3 scripts/awk_tests.py --base "origin/$GITHUB_BASE_REF"`. The job `docs` needs none of it. Until the human applies it, the check works only on the machines of the authors, and the row of WHY.md says so
  - the test, with no docker and no network: a stand-in bash that says 3.2 and refuses one file gives the finding; `UAK_BASH32` naming a bash 5 is refused as not 3.2; with none, the line and rc 0, and with `UAK_LINT_NEED_BASH32=1` a finding; a stand-in docker is called with `--pull never` and `--network none` or not at all. A throwaway repository with one script whose awk prints otherwise under a stand-in `original-awk`: the runner fails and names it, and passes with the script put right. Where a real 3.2 is found, the shape above is refused by it
  - what must not change: every finding and rc of kit_lint on main; the time of kit_lint where no 3.2 is found; a run without `UAK_LINT_NEED_BASH32` never fails for a missing tool
  - not promised: a parse says nothing of what 3.2 does slowly or otherwise (UAK-485), and `original-awk` of Debian is not the very version of macOS. The whole matrix stays the proof
- **Tests:** a_file_bash32_cannot_parse_is_a_finding, no_bash32_is_said_and_fails_only_when_asked, the_lint_never_uses_the_network, a_test_that_fails_on_the_other_awk_is_named, files_not_reached_fail_the_run
- **Verify:** `python3 kit/.uak/tests/test_lint_bash32_and_awk.py && python3 scripts/kit_lint.py`
- **Next step:** the line `r = subprocess.run(["bash", "-n", str(p)], …)` of `check_portability` in scripts/kit_lint.py (136)

## UAK-488 · An agent's command cannot set the UAK_ names that make the kit run a program or write a file

- **Type:** bug
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** UAK-485 (`check_bash`), UAK-376 (`guard_rules`, the block `hooks-beat`), UAK-387 (kit/.uak/bin/uak)
- **Paths:** kit/.uak/bin/guard#check_bash,#new:guard_rule_kit_names, kit/.uak/bin/uak, kit/.uak/docs/WHY.md#new:row:UAK-488, kit/.uak/docs/SECURITY.md, kit/.uak/tests/test_guard_kit_names.py, kit/.uak/tests/timings/test_guard_kit_names.txt
- **Reads:** kit/.uak/bin/guard#guard_rules,#gr_words,#block, kit/.uak/bin/lib/plan.sh#plan_waits_notice, kit/.uak/bin/lib/backlog.sh, kit/.uak/bin/lib/json.sh, kit/.uak/bin/lib/core.sh#result_code, kit/.uak/bin/lib/ledger.sh, kit/.uak/bin/lib/design_round.py, kit/.uak/bin/uak-mcp, kit/.uak/tests/test_region_claims.py
- **Test-First:** yes
- **Acceptance:**
  - what was seen (2026-12-23, main 857fa314c, `guard check`): `UAK_REGIONS_PY=/tmp/x.sh bash .uak/bin/uak plan f.md --check`, `UAK_JSON_META=src/app.py` before a plain call of the engine, `export UAK_JSON_DATA=/tmp/f; bash .uak/bin/uak status` and `UAK_EXTERNAL_SKILLS_GIT=/tmp/x bash install.sh .` are allowed; `UAK_NOW=1` before the same call is refused. The engine runs `"$UAK_REGIONS_PY" - "$PLAN_FILE" …` (plan.sh 454; also 184 and backlog.sh 334) and appends to `"$UAK_JSON_META"` (core.sh 28, seven places) with no look at the value. A person who allows `bash .uak/bin/uak` to an agent for good has allowed any program with it
  - the names, read one by one in the 104 the engine reads. They run a program: UAK_REGIONS_PY; UAK_BASH (uak-mcp 53); UAK_SETUP_BASH (setup.py 51); UAK_DESIGN_SHOOT (design_round.py 1393); UAK_GH (github.sh 19, adopt 43, hook 1067); UAK_EXTERNAL_SKILLS_GIT (install.sh 537); UAK_CALLER_GIT_SSH and UAK_CALLER_GIT_SSH_COMMAND (net.sh 23). They choose what is fetched or loaded: UAK_EXTERNAL_SKILLS_TSV. They write a file they name: UAK_JSON_META, UAK_JSON_DATA, UAK_LG_OWED (ledger.sh 65), UAK_FG_LOG (hook 18). The author looks at the rest once more and adds what he finds to the table, with its line
  - after, the engine: kit/.uak/bin/uak unsets UAK_REGIONS_PY with the names of Git it already unsets at its start, so the interpreter is always the one the engine finds. No test and no document sets it from outside
  - after, the guard: a rule function `guard_rule_kit_names` refuses a command in which a word, as `gr_words` gives them, is one of those names followed by `=` or `+=` (before a command, or after `export`, `env`, `declare`, `typeset`, `readonly`, `local`), or is the name alone after `read`, `printf -v` or `export`: "NAME makes the kit run a program or write a file, so an agent's command does not set it. Run the command without it; a person who needs it sets it in their own shell before they start the agent." A value the person's shell already holds is not touched
  - what passes: a message, a here-document or a `grep` that only mentions a name; `echo $UAK_GH`; `unset UAK_JSON_META`; the names an agent is told to set (UAK_AGENT, UAK_HARNESS, UAK_MODEL, UAK_SESSION, UAK_TASK, UAK_RAW, UAK_EXTERNAL_SKILLS=off, the bounds in seconds); the kit's own test files, which set the names inside Python and not in the command
  - cost: a command with none of the names costs one `case` and no process (counted for `ls -la src`, `git status` and a call of the engine with `UAK_AGENT=x` before it). `check_bash` is held only for the test that sends a command with `UAK_` to the segments; when that needs no edit the hand-in says so
  - tests of main that change: none. test_region_claims.py `scene_board` sets UAK_JSON_META and UAK_JSON_DATA for the engine from Python, which is why the engine keeps reading those two
  - not promised, and said in SECURITY.md and in the row `UAK-488` of WHY.md: a name put together by the shell (`n=UAK_GH; export $n=x`), a script file that sets it, and a file the agent can write anyway. The rule is about a command that looks like a plain call of the kit and is not
- **Tests:** every_name_of_the_table_is_refused_in_each_form, a_mention_is_not_a_setting, the_names_an_agent_sets_still_pass, the_engine_ignores_an_inherited_regions_python, no_name_no_process
- **Verify:** `python3 kit/.uak/tests/test_guard_kit_names.py && python3 kit/.uak/tests/test_guard_rule_functions.py && python3 kit/.uak/tests/test_v592.py && python3 kit/.uak/tests/test_region_claims.py`
- **Next step:** the line `unset GIT_DIR GIT_WORK_TREE …` of kit/.uak/bin/uak (8), then a function next to `guard_rule_environment_dump` in kit/.uak/bin/guard

## UAK-489 · `done` never says that the tests only grew when it could not list or read them

- **Type:** bug
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** UAK-400 (`tf_findings`), UAK-482 (`test_gate`)
- **Paths:** kit/.uak/bin/lib/tests.sh#tf_findings,#tf_missing_names, kit/.uak/bin/lib/done.sh#test_gate, kit/.uak/docs/WHY.md#new:row:UAK-489, kit/.uak/tests/test_test_gate_unread.py, kit/.uak/tests/timings/test_test_gate_unread.txt
- **Reads:** kit/.uak/tests/test_v510.py, kit/.uak/tests/test_swift_tests.py, kit/.uak/tests/test_test_names_acronyms.py, scripts/adoption_eval.py
- **Test-First:** yes
- **Acceptance:**
  - what was seen (2026-12-23, main 857fa314c, a throwaway repository whose branch takes the assertions out of two existing test files): `tf_findings` prints one FAIL, for tests/test_x.py; the second file, whose name holds `ñ` and a double quote, is not named at all, because `git diff --name-status` without `-z` prints it quoted (tests.sh 58). With an `awk` that ends with status 2: nothing printed. With a `grep` that ends with status 2: nothing, rc 0. With a range whose base does not exist: nothing, rc 0 (`|| return 0`, line 58). `test_gate` (done.sh 118) sends the errors to /dev/null, does not read the status and looks only for `^FAIL` (122 and 123), so each of these is "the tests only grew"
  - on the branch of UAK-400 (e297bf07a, 2026-12-23) a failing awk gives a FAIL that says the file could not be read; a failing grep and a missing base are still silent, and the quoted name is still read wrongly. That is what is left for this task
  - after, `tf_findings`: the names are listed with `-z` and read whole (a quote, a backslash, a tab, a letter outside ASCII, a newline); when it came to its end it writes the number of test files it read in `tf-read` of its temporary folder (`$3`; a file left there before is removed first), so its output stays the lines of today, and it returns other than 0 when git, grep, awk or a temporary file failed. grep's status 1 (no match) is an answer, 2 and over is a failure
  - after, `test_gate`: with a status other than 0, or no number in `tf-read`, it refuses with the code `tests-unread`: "The test files of ID could not be checked (what failed), so done does not say that they only grew. Nothing was written. Run it again; if it fails again: git fetch, and look at git, grep and awk on this machine." The human's `allow --tests` does not cover it: it allows a change that was read. `grep -q '^FAIL'` and `grep '^WARN'` of `test_gate` are judged by their status the same way
  - after, `tf_missing_names`: the same listing with `-z` and the same rule, so that a listing that failed is "could not be checked" and not "names tests the branch does not add"
  - the test: each program (git diff of the names, git diff of a file, grep, awk) made to fail in turn by a stand-in first on PATH, at its first call and at a later one: `done` refuses with `tests-unread` and writes nothing on the claims branch. Names with a quote, a tab, `ñ`, a space and a newline: a weakened assertion is found in each. A branch with no test file, and one that only adds tests, pass as today
  - tests of main that change: none. test_v510.py, test_swift_tests.py and test_test_names_acronyms.py read the lines `tf_findings` prints, which is why the count goes to a file
  - what must not change: every FAIL and WARN line of today for a file that is read; the bounds of UAK-400; `scripts/adoption_eval.py`, which calls the function from outside
- **Tests:** a_failing_program_refuses_instead_of_ok, a_missing_base_refuses, a_quoted_name_is_read, no_test_file_is_still_ok, missing_names_are_not_invented_when_the_listing_failed
- **Verify:** `python3 kit/.uak/tests/test_test_gate_unread.py && python3 kit/.uak/tests/test_v510.py && python3 kit/.uak/tests/test_swift_tests.py && python3 kit/.uak/tests/test_test_names_acronyms.py`
- **Next step:** the line `git -C "$wt" -c core.quotePath=false diff --no-renames --name-status "$range" 2>/dev/null > "$tmp/tf-ns" || return 0` of `tf_findings` in kit/.uak/bin/lib/tests.sh (58)

## UAK-490 · On Git Bash the hook ends a background git by its own Windows process, so no shell the kit did not start gets the signal

- **Type:** bug
- **Priority:** P1
- **Estimate:** 4 h
- **Depends on:** -
- **Paths:** kit/.uak/bin/hook#start_kill_tree,#new:start_native_winpid, kit/.uak/bin/lib/status.sh#kit_latest_ask, kit/.uak/docs/WHY.md#new:row:UAK-490, kit/.uak/tests/test_kill_tree_native_windows.py, kit/.uak/tests/timings/test_kill_tree_native_windows.txt, kit/.uak/tests/test_hook_session_start_clones.py
- **Reads:** kit/.uak/bin/hook#start_limited,#start_tree,#start_more,#start_windows, kit/.uak/bin/lib/smoke-init.sh, kit/.uak/tests/test_hook_session_start_speed.py, docs/plans/v71-amend-438-probe.md
- **Test-First:** yes
- **Acceptance:**
  - what was seen: the step's own Bash was ended by signal 9 (exit 2304 = 9 x 256) in runs 49635451597 (attempt 1), 49661867194 and 51350754651, and by signal 15 (exit 3840 = 15 x 256) in run 45645537660, always in the session-start tests, with no case failed. KILL_GUARD refused nothing and no `kill` line names that Bash. In the three exits 2304 the runner's line comes 5.0 s after the Bash ended (the runner waits 5 s for its output), which puts the end within about 0.25 s of a `kill -KILL` of `start_kill_tree` to a `/ucrt64/bin/git`. The 3840 is from before UAK-221 added STOP; the 2304 are from after it
  - the cause this task starts from (read in the source, not yet reproduced): when an MSYS process that stands for a native program takes a fatal signal, the runtime runs `exit_process_tree` (msys2-runtime, winsup/cygwin/include/cygwin/exit_process.h). It walks the Windows process table by parent PID, does not compare creation times, and sends the same signal with `kill()` to every MSYS group leader it meets. A process whose parent ended long ago keeps that parent's PID; when Windows gives that PID to the git being killed, or to a native child of it, the walk takes that process and all below it for git's. Reported upstream for this function in git-for-windows/git issue 6435 (comment of 2026-11-06); Git's own copy was fixed on 2026-11-25, the runtime's main branch still had no such check on 2026-12-23
  - first, the test that decides it (Windows only; elsewhere it says SKIP and why). It starts at least 40 Bashes of its own, each through a native launcher that ends at once, and keeps the dead launchers' PIDs. A native program under a Bash job then starts short native children until one gets one of those PIDs, keeps that child and says so (bounded: 5,000 children or 120 s, then the case fails as "not forced", never PASS). Then the real `start_kill_tree` gets the job. On main the orphan Bash of that PID ends with 2304: the hand-in shows it red. If it stays alive on main with the PID forced, the cause above is wrong: stop, write that in the hand-in, and change nothing in the product
  - after: on Git Bash, a listed process that stands for a native program gets no STOP, TERM, CONT or KILL from `start_kill_tree`. Its Windows PID is read from `/proc/PID/winpid` while the MSYS process is alive, and that one process is ended with `taskkill /F /PID N`, never with `/T` (a tree by parent PID is the same defect). The MSYS process then ends by itself; the hook waits for it at most 2 s and never signals it. A PID that cannot be read as digits, or a process already gone, is skipped. MSYS processes (bash, sleep) keep today's STOP, list again, TERM, CONT, KILL
  - how a native program is told from an MSYS one is decided on the runner and written in the hand-in with its evidence (the candidate: `/proc/PID/exename` outside `/usr/bin` and `/bin`); when it cannot be told, the process is treated as native
  - `kit_latest_ask` has a copy of the same kill over a `git ls-remote`: it gets the same rule
  - what must not change: Linux and macOS send the same signals in the same order; no new process in the hook's foreground, nor in a job that ends within its limit; a killed flush still leaves no clone and its lines are published once
  - the comment over the UAK-438 probe in test_hook_session_start_clones.py says "nothing in the kit reaches the step's own shell": it is put right with what the test showed. The probe stays, and its first line also prints the PID of the dead parent at the top of the chain; the watcher prints one line if a process with that PID appears. No case of that file changes
- **Tests:** an_orphan_shell_with_a_reused_parent_pid_survives_the_kill, a_native_git_past_its_limit_is_gone, a_native_process_gets_no_msys_signal, posix_signals_are_the_same
- **Verify:** `python3 kit/.uak/tests/test_kill_tree_native_windows.py && python3 kit/.uak/tests/test_hook_session_start_clones.py && python3 kit/.uak/tests/test_hook_session_start_locks.py`
- **Next step:** write `an_orphan_shell_with_a_reused_parent_pid_survives_the_kill` and run it alone on a Windows runner against main's `start_kill_tree`; touch the hook only after it is red

## UAK-491 · The check that finds work already on main reads the task's files the same whatever the user's Git config says

- **Type:** bug
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** UAK-405
- **Paths:** kit/.uak/bin/lib/review-merge.sh#integrated_outside_check, kit/.uak/docs/WHY.md#new:row:UAK-491, kit/.uak/tests/test_outside_git_config.py, kit/.uak/tests/timings/test_outside_git_config.txt
- **Reads:** kit/.uak/bin/lib/done.sh#integrate_mutate, kit/.uak/tests/test_integrate_outside_cost.py, kit/.uak/tests/test_integrate_truthful.py
- **Test-First:** yes
- **Acceptance:**
  - what was seen, in the review of UAK-405 on 2026-12-23 (the `git log` line is the same on main): with `log.showSignature=true` in the user's config and a signed commit, the text of the signature joins the name of the commit's first file in the list of `git log --name-only -z`. That name is on neither side, "absent on both sides" is a match, and `uak integrate` recorded approved work that never landed as INTEGRATED (`outside:content:1`)
  - what was seen, in the function alone: with `diff.ignoreSubmodules=all` a submodule change that did not land is left out of the list, so it is never compared
  - after: with each of the two settings, alone and together, given in the global config and in the repository's, work that did not land is refused with the name of its file, and work that landed is recorded. The signed commit of the test carries a signature the test makes itself, with no key of the user and no network
  - the candidate for the fix is `--no-show-signature --ignore-submodules=none` on that `git log`; it was not tried. The hand-in lists every other setting of Git that can change what the Git commands of this function print or answer (`log.*`, `diff.*`, `core.*`, `submodule.*`, attributes and replace refs included), with what was run for each; one that gives a false yes is closed here too
  - what must not change: `RM_PROOF` and `RM_REASON` of every case of test_integrate_outside_cost.py, test_integrate_truthful.py and test_integrate_outside_rows.py, which pass unchanged, and the number of git processes
  - the merge goes to the human (review-merge.sh is the merge gate's library)
- **Tests:** a_signed_commit_with_signatures_shown_is_no_false_yes, a_submodule_change_is_compared_whatever_the_config, integrate_refuses_unlanded_signed_work, landed_work_is_still_recorded
- **Verify:** `python3 kit/.uak/tests/test_outside_git_config.py && python3 kit/.uak/tests/test_integrate_outside_cost.py && python3 kit/.uak/tests/test_integrate_truthful.py && python3 kit/.uak/tests/test_integrate_outside_rows.py`
- **Next step:** write `a_signed_commit_with_signatures_shown_is_no_false_yes` and see it red on the function as UAK-405 leaves it

## The tasks

| ID | Title | Priority | Estimate | Waits for | Model |
|---|---|---|---|---|---|
| UAK-485 | The guard's bound on what it reads; no square under bash 3.2 | P0 | 5 h | after UAK-376 | strong |
| UAK-486 | The gate's candidate has node_modules of its own | P0 | 6 h | after UAK-350 | strong |
| UAK-487 | bash 3.2 and the one-true-awk on a pull request | P1 | 4 h | - | normal |
| UAK-488 | The UAK_ names an agent's command cannot set | P1 | 3 h | after UAK-485, UAK-376, UAK-387 | strong |
| UAK-489 | `done` refuses when it could not read the tests | P1 | 3 h | after UAK-400, UAK-482 | strong |
| UAK-490 | On Git Bash the hook never sends a signal to a native git | P1 | 4 h | - | strong |
| UAK-491 | The user's Git config cannot make unlanded work look landed | P1 | 3 h | after UAK-405 | strong |

The merge of UAK-485, UAK-486, UAK-488 and UAK-491 goes to the human (they change what the guard refuses, what the gate
runs and what counts as merged).

## Not planned

- The installer's `git fetch` with no total bound, and test_install_choice on the network: that is UAK-476, published
  and free (a bound of 60 s with its child processes, `UAK_EXTERNAL_SKILLS=off` in `Case.env`). Seen
  again on 2026-12-23: a local listener that accepts and never answers TLS held `git fetch` with the installer's own
  options (`http.lowSpeedTime=30`) for the 45 s it was given. It waits only for UAK-462, which holds install.sh. One
  thing its text did not know: the hang of test_install_choice on macOS of 2026-12-22 was UAK-462's own, and is fixed.
- `guard_rules` finds its rules in less time: measured, not the cause. With the search replaced by a fixed list a call
  of the guard takes 22.1 to 22.3 ms instead of 22.7 to 23.3 (`git status`, 100 calls, twice): about 1 ms. The
  test makes about 3,700 calls, so the search is about 4 of its 205 to 219 s; the rest is 3,700 starts of a guard that
  bash parses whole each time. With UAK-376 a call costs 3.5 ms more (30.5 against 26.9 ms), of which the search is a
  part not measured. What would help the test is fewer calls or two files, a task on a test, after UAK-376.
- UAK-473 stays: the clock in the loops is what stops linear work under UAK-485's limits. Its cap of 262,144 bytes is
  not needed any more (see below).
- The virtualenv of the checkout on the gate's PATH (UAK-486, not promised): no harm was seen.

## To publish

Before or with this plan, UAK-473 needs an amend, or two tasks promise two different caps: its `Depends on` gains
UAK-485; the criterion "after, the size" (262,144 bytes) goes, with the test `an_oversized_command_is_refused_before_any_rule`
and the sentence on 262,145 bytes; the rest stays. UAK-475 already waits for UAK-473. Nobody has claimed UAK-473.

```
UAK_HUMAN=NAME bash .uak/bin/uak plan docs/plans/v71-urgent.md --check
UAK_HUMAN=NAME bash .uak/bin/uak plan docs/plans/v71-urgent.md
```
