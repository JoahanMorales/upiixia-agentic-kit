# v7.0 closing: the generated file that conflicts in every pull request, the agents nobody closes, one cleaner, and a `next` that never waits on the network

Ten tasks from what was found on 2026-12-04, after v70-last.md was published (follow-ups section I, and the timing of
UAK-260's test file measured on run 47314924359). v7.0 goes to student teams right before their hackathons, so the four
P0 tasks are the ones a team meets in its first hour: a pull request that conflicts after every merge, a laptop full of
idle agent sessions, text from a stranger reaching the terminal, and a first `uak next` that hangs. Paths are by region
and were checked on origin/main at c42ed43b1 (every file exists, every function starts at column 0, every row key is
found). A task waits, by its `Depends on`, for each live task (CLAIMED or REVIEW) that holds the same file or region.
Tasks that are AVAILABLE and hold a whole library only to give every `local` a value (UAK-306, UAK-307, UAK-308) or to
rewrite the documents at the end (UAK-310) were written to come last: the amend that publishes this plan adds the new
tasks that share their files to their `Depends on` (UAK-306: UAK-311; UAK-307: UAK-314; UAK-308: UAK-313, UAK-318,
UAK-319; UAK-310: UAK-311, UAK-316). Left for later, with their reason, at the end.

## UAK-311 · A pull request never carries `known-files.txt`: the gate writes it into every merge

- **Type:** bug
- **Priority:** P0
- **Estimate:** 4 h
- **Depends on:** UAK-261, UAK-272
- **Paths:** kit/.uak/bin/lib/review-merge.sh#rm_prepare_candidate,#rm_train_build,#rm_regenerate,#merge_run_gate,#new:rm_regen_declared, scripts/kit_hashes.py#shipped,#main, .github/workflows/test.yml, AGENTS.md, CONTRIBUTING.md, kit/.uak/docs/WHY.md#new:row:known-files.txt, kit/.uak/tests/test_generated_every_merge.py, kit/.uak/tests/timings/test_generated_every_merge.txt
- **Reads:** kit/.uak/bin/lib/config.sh, kit/.uak/tests/test_generated_conflict.py, kit/.uak/tests/test_gate_scope.py, kit/.uak/tests/test_install_light.py, kit/.uak/tests/test_tutorial_video.py, install.sh, kit/.uak/bin/skill, scripts/ci_select.py
- **Test-First:** yes
- **Acceptance:**
  - what was seen (read 2026-12-04): all 18 open pull requests change `kit/.uak/settings/known-files.txt` (4 to 13 added lines each); `feat/uak-258` holds two commits "Merge main into feat/uak-258: known-files.txt regenerated (the only conflict)", `feat/uak-260` holds eight "known-files" commits. Each merge to main adds lines in the same sorted list, so the other pull requests conflict on GitHub, and GitHub runs no `pull_request` workflow for a pull request with a conflict: the author merges main by hand, regenerates, pushes, and waits a new CI round (one pull request was resolved three times). The gate already regenerates the file when it is the only conflict (UAK-203), but only inside its own clone: the forge still shows the conflict and the pull request's CI does not run
  - the fix chosen, and why: pull requests stop carrying the file; the gate regenerates it on every merge commit it makes. Rejected, and not written: an attributes line `merge=union` (the readers would accept it: install.sh and `skill` test one hash per line with `grep -qx`, the tests read it as a set; but GitHub's mergeability does not use the union driver (GitHub community discussion 9288, not contradicted by GitHub's documentation), so the forge would still show the conflict, and the union's unsorted lines would fail `kit_hashes.py --check` and the gate's own check of the file). Rejected: a commit by CI on main after each merge (main is protected; the merge train's candidates are checked before they reach main, so they need the file already)
  - after: whenever the base tip's PROJECT.md declares `Generated: PATH = COMMAND`, the gate runs COMMAND on the merge commit (the regeneration of UAK-203, `rm_regenerate`, now also without a conflict) and the file in the commit that lands is COMMAND's output, whether the branch changed the file, left it as on its merge base, or changed it by hand. This happens before smoke and Verify, in the single merge (`rm_prepare_candidate`) and for each tip of the train (`rm_train_build`), so the tests the gate runs read the file that lands. The record says `Regenerated: PATH` only when the output differs from the merge's own file; the NOTE "the forge may still show the pull request as conflicting" is printed only when there was a conflict, and every sentence the gate prints about the file is tested in its state (no change, changed without conflict, changed after a conflict, COMMAND failed, over `Generated-Seconds`)
  - `scripts/kit_hashes.py` reads the history once (one `git log` over `kit/` with the raw changes of every commit against each parent, plus the root commits' trees), not one `git ls-tree` per commit: the output is byte for byte the old one on this repository's history (the hand-in shows both files' hashes and both times; today `--check` takes 55 s on a Jetson for 2,232 commits) and on the test's fixture history with a merge, a rename, a mode change, a deleted file and a skipped path
  - CI: on a `pull_request` event and on `workflow_dispatch`, the jobs run `python3 scripts/kit_hashes.py` (write) before the tests instead of `--check`, so a pull request's tests read the list of its merge result; on a push to main and to `uak-train/**` they keep `--check`. The step's name says which. Its first line on main, when the list is stale (a forge merge outside the gate), names the merge to blame and the command (`python3 scripts/kit_hashes.py`, then commit on main); the wording of UAK-272 for the rest stays
  - AGENTS.md (the repository's, line 10) and CONTRIBUTING.md say: never commit `known-files.txt` in a pull request, the gate writes it; a branch that has it changed puts back main's copy with `git checkout origin/main -- kit/.uak/settings/known-files.txt`. The test pastes that command into a branch that changed the file and reads the branch's diff: the file is no longer in it. WHY.md gains the row `known-files.txt` with this evidence
  - what must not change: a conflict in a generated file is still resolved as UAK-203 does (the cases of test_generated_conflict.py and test_gate_scope.py pass unchanged); a COMMAND that changes another file, leaves an untracked one, moves HEAD or deletes the file is refused as today, by the same sentences; a project with no `Generated:` line starts no new process at merge (the test counts them); the key and COMMAND are read from the base only
  - Left out, said in the hand-in: a merge done on the forge outside the gate (`land`, the GitHub button) leaves main's list stale until someone runs the command on main; CI on main says so in its first line
- **Tests:** a_branch_without_the_file_lands_it_regenerated, a_hand_edited_list_lands_as_the_command_writes_it, the_train_regenerates_each_tip, smoke_reads_the_regenerated_list, no_generated_line_starts_nothing, the_conflict_note_only_after_a_conflict, one_history_read_gives_the_same_list, the_pasted_checkout_drops_the_file_from_the_branch
- **Verify:** `python3 kit/.uak/tests/test_generated_every_merge.py && python3 kit/.uak/tests/test_generated_conflict.py`
- **Next step:** the line `rm_gate_env; rm_regenerate || return 1` in `rm_cand_merge` (read it, do not edit: UAK-261 holds it) and where `rm_prepare_candidate` calls `rm_gate_env`; `shipped` in scripts/kit_hashes.py

## UAK-312 · `uak up` closes the windows of finished tasks it opened, and says how many are alive

- **Type:** bug
- **Priority:** P0
- **Estimate:** 3 h
- **Depends on:** none
- **Paths:** kit/.uak/bin/up, kit/.uak/docs/CLI.md#row:up, kit/.uak/tests/test_up_tmux_tidy.py, kit/.uak/tests/timings/test_up_tmux_tidy.txt
- **Reads:** kit/.uak/bin/wt, kit/.uak/bin/lib/commands.tsv, kit/.uak/bin/lib/status.sh, kit/.uak/bin/lib/json.sh
- **Test-First:** yes
- **Acceptance:**
  - what was seen (2026-12-04, a teammate's machine): 27 agent sessions alive since 27 October, about 3 GB of memory. `up --tmux` (kit/.uak/bin/up) opens one tmux window per task, named by the task's ID, in the session `uak-<repo>`, and nothing ever closes one (read on main 2026-12-04)
  - after: every window `up` opens is marked with tmux user options (`@uak-task ID` on the window; `@uak-up` on a session `up` created), and its window id is used, never its name, to find it again. `uak up --tidy` (also with no N) reads the board once (one status read, not one per window) and closes each marked window of the session whose task is INTEGRATED or CANCELLED; a window of a task in AVAILABLE, CLAIMED, BLOCKED or REVIEW is kept. It prints one line per window closed (`UP: closed ID (INTEGRATED)`) and one summary (`UP: N windows alive: X working, Y in review, Z released`). Every `up N --tmux` does the same before it opens new windows
  - never closes what it did not open: a window without the marker (opened by an older kit, or by a person) and any other session are not touched. Windows of `uak-<repo>` without the marker whose name is the ID of a finished task are counted and named, with the one command a person runs to close each (`tmux kill-window -t ID-of-the-window`, by id); the test pastes that command into its tmux and reads the window list after
  - `up` without `--tmux` and with marked windows alive prints the summary line and `uak up --tidy` as the command that closes the finished ones; with none alive it prints what it prints today. With no tmux on the machine (Windows' Git Bash), `--tidy` says tmux is not here and exits 0
  - every sentence above is tested in its state (nothing alive, only finished, mixed, unmarked finished, no tmux, a session that is not `up`'s), with a stand-in `tmux` on PATH (set from inside bash) that records every call: the test reads the whole record and fails on any `kill-window` of a window that is not marked and finished, and on any `kill-session`. One more case runs a real tmux where it is installed and prints a counted SKIP where it is not
  - what must not change: `up N` still claims through `wt new` and opens the same windows with the same commands; the cap of `Max-Worktree-Agents`; the registry's usage line (kit/.uak/bin/lib/commands.tsv, held whole by UAK-294) and the generated row of CLI.md's command index are not changed here, only the prose row of `up` (the registry gains `--tidy` with UAK-294 or later)
- **Tests:** tidy_closes_only_finished_marked_windows, a_window_in_review_is_kept, an_unmarked_window_is_named_not_closed, the_pasted_kill_command_closes_that_window, up_says_how_many_are_alive, tidy_without_tmux_says_so, no_session_is_ever_killed
- **Verify:** `python3 kit/.uak/tests/test_up_tmux_tidy.py`
- **Next step:** the `if [ "$tmux" = yes ]` block at the end of kit/.uak/bin/up; `uak --json status` for the states (CLI.md, "Result codes and `--json`")

## UAK-313 · One cleaner for every text the kit shows from an untrusted source, and the lint asks for it

- **Type:** bug
- **Priority:** P0
- **Estimate:** 4 h
- **Depends on:** none
- **Paths:** kit/.uak/bin/lib/untrusted.sh, kit/.uak/bin/lib/untrusted.py, kit/.uak/bin/lib/memory.sh#mem_select,#mem_similar, scripts/kit_lint.py#PORTABILITY,#check_portability,#new:CLEAN_COPIES, kit/.uak/tests/test_untrusted_clean.py, kit/.uak/tests/timings/test_untrusted_clean.txt
- **Reads:** kit/.uak/bin/lib/core.sh, kit/.uak/tests/test_lesson_read_cap.py, kit/.uak/tests/test_lessons_loop.py
- **Test-First:** yes
- **Acceptance:**
  - what was seen (reviews of UAK-300, UAK-276, UAK-247 and UAK-264, 2026-12-03 and 04): the kit has three hand-written copies of one byte-level cleaner, `clean()` inside `mem_select` (memory.sh, on main), `land_clean` (UAK-276's branch) and `clean()` of trailers.sh (UAK-247's branch), plus the identity's own rule (core.sh). They disagree: the lessons' copy lets bidi controls and U+2028 through, and `mem_similar` has a filter of its own that no test pins under `LC_ALL=C`. The callers that print lessons raw are UAK-320's
  - after: kit/.uak/bin/lib/untrusted.sh holds the one shell cleaner: `UAK_CLEAN_AWK`, the awk functions as text that an awk caller puts before its own program, and `uak_clean MAX` that filters stdin to stdout with it; kit/.uak/bin/lib/untrusted.py holds `clean(text, max_chars)` for Python. Both read bytes and keep only an allow-list: printable ASCII; a valid UTF-8 character that is not a control (C0, DEL, C1 U+0080 to U+009F), not invisible (U+200B to U+200F, U+2060, U+FEFF), not a bidi control (U+202A to U+202E, U+2066 to U+2069) and not U+2028 or U+2029. A tab is a space; every other character, and every byte that starts no valid UTF-8 character (a lone continuation, a lead cut short, an overlong lead, a surrogate, above U+10FFFF), is `?`. MAX counts characters, a cut never falls inside one, and a cut text ends with `…` and says how many characters were left out (the lessons' "(cut: N more)" wording stays)
  - untrusted.sh is sourced by the files that use it (memory.sh here), never added to the dispatcher's list of libraries (kit/.uak/bin/uak keeps its 330-line cap)
  - one table of bytes in the test (every class above, at the start, middle and end, at MAX and MAX+1) is run through both cleaners and both give the same output, under `LC_ALL=C` and under a UTF-8 locale, on Linux, macOS and Windows
  - `mem_select` and `mem_similar` use `UAK_CLEAN_AWK`; their own copies go. A lesson planted by hand with ESC, BEL, a bidi control, U+2028 and invalid bytes shows `?` in their place in what the next command and the recall command print (read through the kit's own command, as a person runs it), and the test reads the whole output of each
  - scripts/kit_lint.py gains the rule `clean-copy` in PORTABILITY: a shell line that decodes UTF-8 by hand or tests the C1 range (`index(BYTES,` or the bounds 128 and 159 on one line, or `\200-\237`) outside untrusted.sh is a finding that names `uak_clean`; `CLEAN_COPIES` lists each copy left for a later move, by file and function, with its reason (`land_run`, UAK-276; trailers.sh `clean`, UAK-247; core.sh `identity`, held by UAK-275 and UAK-299), and a copy not in the list fails. The test runs the lint on a copy of the tree with one new copy added and reads the finding
  - one task, not two, on purpose: a cleaner with no caller proves nothing, and the lint rule has nothing to point to without it; `mem_select` is the caller whose copy the shared one replaces
  - what must not change: the cases of test_lesson_read_cap.py and test_lessons_loop.py pass unchanged; plain ASCII lessons print byte for byte as today; no new process per lesson (the cleaner runs inside the reader's own awk)
- **Tests:** both_cleaners_agree_on_the_byte_table, a_cut_never_splits_a_character, a_planted_lesson_reaches_no_terminal_raw, mem_similar_filters_under_lc_all_c, the_lint_finds_a_new_copy, the_listed_copies_pass_the_lint
- **Verify:** `python3 kit/.uak/tests/test_untrusted_clean.py && python3 kit/.uak/tests/test_lesson_read_cap.py && python3 scripts/kit_lint.py`
- **Next step:** `clean()` and `u8()` inside the awk of `mem_select` (kit/.uak/bin/lib/memory.sh): they become `UAK_CLEAN_AWK`; the rule `config-reader-copy` in scripts/kit_lint.py is the model of the new one

## UAK-314 · The first `uak next` of the day never waits on a silent server, and a bad cache cannot break it

- **Type:** bug
- **Priority:** P0
- **Estimate:** 3 h
- **Depends on:** none
- **Paths:** kit/.uak/bin/lib/status.sh#machine_notes,#new:kit_latest_ask, kit/.uak/docs/CLI.md#row:next, kit/.uak/tests/test_next_kit_check_bounded.py, kit/.uak/tests/timings/test_next_kit_check_bounded.txt
- **Reads:** kit/.uak/bin/uak-coordination, kit/.uak/bin/lib/net.sh, kit/.uak/bin/lib/json.sh, kit/.uak/tests/test_next_machine_notes.py
- **Test-First:** yes
- **Acceptance:**
  - what was seen (review of UAK-258, 2026-12-04; read on main at c42ed43b1, where UAK-258 is merged): once a day `machine_notes kit` asks for the kit's tags with `git ls-remote` inside `uak next`, bounded only by a low-speed limit, so a server that accepts the connection and stays silent made the first `next` wait 31 s. The cache `uak-kit-latest` is read with a loose pattern (`[0-9]*.[0-9]*.[0-9]*`) and its parts go into `$((10#…))`: a corrupt value prints a bash error and cuts the rest of `next`, and a value such as `1.2.a[$(…)]` is run by the arithmetic (it needs write access to `.git`). A directory or an unwritable file at that path prints a shell error on every `next` (the redirect fails before its `2>/dev/null`) and asks the network every time; the cache is written in place. A Verify of `none` or `manual` is named as a missing tool. The update line says `--update .`, which is the worktree when `next` runs in one. The JSON keys `missing_tools`, `kit_here`, `kit_newest` and `kit_command` are in no document
  - after: `next` never waits on the network for this note. When the cache is older than a day, `next` starts the ask in the background (detached, stopped after 20 s by its own timer, no `timeout` needed) and prints what the cache already says; the answer is written to a temp file and renamed over the cache, and shows from the next `next` on. The time of the ask is written first, so ten agents that run `next` at once start one ask, not ten (no `mkdir` lock: UAK-293's lint keeps them out). The hand-in times `next` against a stand-in server that accepts and never answers: under 2 s more than with no network, on each system
  - the cache is read with the same strict check as the network's answer (three numbers of digits only, each at most 6 digits); anything else is ignored and asked again, with no error printed and the rest of `next` printed whole. A directory at that path, or a file that cannot be written: one line once a day that says the path and that the check is off until it can be written, never a shell error
  - the words `none`, `manual`, `n/a` and `-` as the whole Verify are not tools. The update line names the main checkout (the root of the common Git directory), quoted as today, and the test pastes it and reads where install.sh ran
  - CLI.md's `next` rows say the note, when it is asked, and the four JSON keys with their meaning
  - what must not change: the lines of `next` when the cache is fresh, the "Missing here" line for a real tool, `UAK_KIT_PIN` turning the note off, and the cases of test_next_machine_notes.py pass unchanged
- **Tests:** a_silent_server_does_not_slow_next, ten_nexts_start_one_ask, a_corrupt_cache_is_ignored_quietly, arithmetic_in_the_cache_is_never_run, an_unwritable_cache_says_so_once, verify_none_names_no_tool, the_pasted_update_line_runs_on_the_main_checkout
- **Verify:** `python3 kit/.uak/tests/test_next_kit_check_bounded.py && python3 kit/.uak/tests/test_next_machine_notes.py`
- **Next step:** the `kit)` branch of `machine_notes` in kit/.uak/bin/lib/status.sh (the `ls-remote` line and the `printf … > "$cdir/uak-kit-latest"`)

## UAK-315 · Two slow test files fit under the 300 s bound of a re-run again

- **Type:** improvement
- **Priority:** P1
- **Estimate:** 2 h
- **Depends on:** UAK-291
- **Paths:** kit/.uak/tests/test_agents_lock_race.py#twelve_launches_keep_the_cap,#main, kit/.uak/tests/timings/test_agents_lock_race.txt, kit/.uak/tests/test_merge_wait.py, kit/.uak/tests/timings/test_merge_wait.txt
- **Reads:** scripts/ci_select.py, scripts/ci_timings.py, scripts/kit_lint.py
- **Test-First:** no (the cases exist and pass; the task makes them cheaper on the slow systems and proves it with a CI run)
- **Acceptance:**
  - what was seen (2026-12-03 and 04): test_agents_lock_race.py took 462 s on Windows (its timing line says `windows 515`) and `twelve_launches_keep_the_cap` reached 76 of the 80 looks there; test_merge_wait.py says `ci 323` (macOS 258.2 s on run 47259086670). A file over 300 s is not run again when it fails (scripts/ci_select.py, "not run again: … takes N s"), so one slow runner fails the job with no second try
  - after: each file's measured time is under 240 s on every system of a CI run, so its timing line (max × 1.25) is under 300 s: by fewer rounds on the slow system with the reason in the case's note (as `twelve_launches_without_an_exclusive_mkdir` does on Windows), or a cheaper set-up, never by deleting a case or an assertion; a case that does not run on a system prints a counted SKIP with its reason. The hand-in names the CI run measured and `scripts/ci_timings.py --run N` agrees with both timing files
  - `twelve_launches_keep_the_cap` says in its note the most looks seen and fails at the bound as today; on Windows it keeps at least 8 rounds
  - what must not change: every case of both files still runs on Linux; the assertions are the same lines; `lock_function` of the lock test is UAK-291's, and the measure is taken after UAK-291 lands, because its cases then go through lib/lock.sh
- **Tests:** twelve_launches_keep_the_cap, twelve_launches_without_an_exclusive_mkdir, merge_wait_lands_when_the_forge_turns_green, merge_wait_stops_at_the_train_bound, a_stale_candidate_ends_as_the_next_merge_does
- **Verify:** `python3 kit/.uak/tests/test_agents_lock_race.py && python3 kit/.uak/tests/test_merge_wait.py && python3 scripts/kit_lint.py`
- **Next step:** `rounds = 20` in `twelve_launches_keep_the_cap`; `WINDOWS_SET` and `CASES` of test_merge_wait.py

## UAK-316 · UAK-260's truth table runs under the re-run bound on macOS and Windows

- **Type:** improvement
- **Priority:** P1
- **Estimate:** 2 h
- **Depends on:** UAK-260, UAK-287
- **Paths:** kit/.uak/tests/test_integrate_outside_truth.py, kit/.uak/tests/timings/test_integrate_outside_truth.txt, kit/.uak/tests/test_integrate_outside_rows.py, kit/.uak/tests/timings/test_integrate_outside_rows.txt
- **Reads:** scripts/ci_select.py, scripts/ci_timings.py, kit/.uak/bin/lib/done.sh
- **Test-First:** no (the cases exist on UAK-260's branch; the task moves them and measures them)
- **Acceptance:**
  - what was seen (run 47314924359, 2026-12-04): test_integrate_outside_truth.py (UAK-260's branch) took 141 s on Linux, 293 s on macOS and 314 s on Windows, while its timing file says `ci 179` and `windows 259`; `scripts/ci_timings.py --run 47314924359` asks to raise both. Raised, both lines pass 300 s, so a failure of this file is never run again
  - after: the file is split in two by its cases: the new file test_integrate_outside_rows.py takes the cases that build the boards of `TABLE`, `NAMED` and `OTHER`, the old one keeps the rest (the hand-in names each case, where it went, and its seconds on macOS and Windows), each file measured under 240 s on every system of one CI run, each with its own timing file from that run. A case that still cannot fit runs its boards on Linux and prints a counted SKIP with its reason elsewhere, as `WINDOWS_BOARDS` does today. No row, cell or assertion is dropped: each file prints the boards it ran on that system, and on Linux their union is every board of today
  - what must not change: the cases and their assertions (moved, not edited: the hand-in shows the move as a diff that only moves lines); UAK-287's rows and UAK-310's PROTOCOL.md lines are where those tasks put them
- **Tests:** the_refusal_prints_the_humans_whole_command, verdicts_and_first_words_are_unchanged, protocol_matches_the_engine_for_review_without_approval
- **Verify:** `python3 kit/.uak/tests/test_integrate_outside_truth.py && python3 kit/.uak/tests/test_integrate_outside_rows.py`
- **Next step:** `TESTS`, `TABLE`, `NAMED_BOARDS`, `OTHER_BOARDS` and `WINDOWS_BOARDS` in test_integrate_outside_truth.py (on main after UAK-287)

## UAK-317 · The "needs a human" card shows the way-out command on its own line and copies that

- **Type:** bug
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** UAK-261
- **Paths:** pages/dash/js-06-summary-blocks.js, pages/dash/css-summary.css, kit/.uak/bin/lib/dash.html, kit/.uak/tests/test_dash_needs_way_out.py, kit/.uak/tests/timings/test_dash_needs_way_out.txt
- **Reads:** kit/.uak/bin/lib/dash.py, pages/dash/js-03-helpers.js, pages/dash/ORDER, scripts/gen_pages.py, web/DESIGN.md
- **Test-First:** yes
- **Acceptance:**
  - what was seen (review of UAK-261, 2026-12-04; read on main): each entry of the "needs a human" list prints the reason, with the command that resolves it, inside one paragraph of text, and its copy button copies the status command of the task (`needsBlock` in pages/dash/js-06-summary-blocks.js), not that command. A person in the middle of an event copies the wrong line
  - after: an entry whose reason carries a way-out command (the marked command UAK-261 adds to the gate's reasons) shows the reason in words and, under it, that command alone in the copy box; the button copies exactly that command. An entry with no command keeps the status command it copies today. The look follows the design chain: the recipe row of web/DESIGN.md, screenshots in `.uak-shots/UAK-317/` at the seven widths, a SHIP from `design-critic`
  - tested in Chromium (Playwright) and under node: an entry with a command, one without, one whose command is long (it wraps, never overflows at 320 px), and a reason holding a second backtick span that is not the command; each copy writes to the clipboard what the box shows (the test reads the clipboard), and the copied command pasted into a shell runs the kit's command (the test runs it against a fixture board and reads its whole output)
  - what must not change: the other blocks of the summary, the counts at the foot of the card, the Spanish page's words for the rest; dash.html is regenerated from its parts (`scripts/gen_pages.py --check` passes)
- **Tests:** the_way_out_command_is_its_own_line, copy_copies_the_way_out_command, an_entry_without_a_command_copies_status, a_long_command_wraps_at_320, the_copied_command_runs
- **Verify:** `python3 kit/.uak/tests/test_dash_needs_way_out.py && python3 scripts/gen_pages.py --check`
- **Next step:** `needsOfProject` (the `humanQueue(d).forEach` line) and `needsBlock` (its `copyBox(` call) in pages/dash/js-06-summary-blocks.js; how UAK-261 marks the command in a reason

## UAK-318 · `APITest.swift`, `UITest.kt` and `DBTest.java` are test files, and `uak loop` protects what `done` protects

- **Type:** bug
- **Priority:** P1
- **Estimate:** 2 h
- **Depends on:** none
- **Paths:** kit/.uak/bin/lib/tests.sh#TF_PROTECT, kit/.uak/bin/loop#protect, kit/.uak/tests/test_test_names_acronyms.py, kit/.uak/tests/timings/test_test_names_acronyms.txt
- **Reads:** kit/.uak/bin/lib/done.sh, kit/.uak/tests/test_swift_tests.py
- **Test-First:** yes
- **Acceptance:**
  - what was seen (review of UAK-297, 2026-12-04; read on main): `TF_PROTECT` matches `[a-z0-9]Tests?\.(swift|java|kt)$`, so a test file whose name ends in an acronym before `Test` (`APITest.swift`, `UITest.kt`, `DBTest.java`, `IOTest.swift`) is not a test file: "Tests only grow" does not guard it and the red check does not look in it (read kit/.uak/bin/red). kit/.uak/bin/loop keeps its own shorter copy of the pattern (`protect`), with no Swift, Java or Kotlin names at all, so a loop can edit those tests freely (review of UAK-256)
  - after: the pattern reads `[A-Za-z0-9]Tests?\.(swift|java|kt)$`; `loop` uses `TF_PROTECT` from lib/tests.sh, not a copy. A table in the test gives, for each name (the four above, `FooTest.swift`, `FooTests.swift`, `Tests/Foo.swift`, `Test.swift`, `Contest.swift`, `ABTesting.swift`, `src/main/java/LoadTest.java`), whether `done` and `loop` treat it as a test file, and both agree on every row
  - what must not change: every name test_swift_tests.py lists keeps its answer; the skip rules (`TF_SWIFT_SKIP`) are not touched
- **Tests:** acronym_test_names_are_test_files, loop_and_done_protect_the_same_files, the_old_names_keep_their_answers
- **Verify:** `python3 kit/.uak/tests/test_test_names_acronyms.py && python3 kit/.uak/tests/test_swift_tests.py`
- **Next step:** `TF_PROTECT` (line 10 of kit/.uak/bin/lib/tests.sh) and `protect=` (line 19 of kit/.uak/bin/loop)

## UAK-319 · The owners check of a plan reads each path once, not once per pair

- **Type:** improvement
- **Priority:** P2
- **Estimate:** 3 h
- **Depends on:** UAK-268
- **Paths:** kit/.uak/bin/lib/backlog.sh#owner_conflicts, kit/.uak/bin/lib/lint.sh#lint_design,#lint_paths_hint, kit/.uak/tests/test_owner_conflicts_once.py, kit/.uak/tests/timings/test_owner_conflicts_once.txt
- **Reads:** kit/.uak/bin/lib/plan.sh, kit/.uak/tests/test_lint_paths_hint.py
- **Test-First:** yes
- **Acceptance:**
  - what was seen (review of UAK-268, 2026-12-04): with 40 tasks and as many OWNERS.md rows, `owner_conflicts` (kit/.uak/bin/lib/backlog.sh) runs `normalize_paths` and `overlaps` for every pair, 4,873 extra programs for one `uak lint` or `plan --check`; on Git Bash each program costs tens of milliseconds, so a team's first plan waits minutes. `lint_design` and `lint_paths_hint` call `task_field` once per task
  - after: `owner_conflicts` normalizes each task's Paths and each owner pattern once and decides every pair in one awk (the overlap rule read from `overlaps`, as `plan_waits_readback` does); `lint_design` and `lint_paths_hint` read every task's fields in one pass. The test counts the programs `uak lint` starts on a backlog of 40 tasks and 40 owner rows: at most 60 more than on an empty backlog, and its output is byte for byte the old one on the same backlog (the old function is kept in the test as the reference)
  - what must not change: every warning, its words and its order; the cases of test_lint_paths_hint.py and UAK-268's test pass unchanged
- **Tests:** owner_conflicts_reads_each_path_once, the_lint_output_is_the_same, forty_tasks_start_few_programs
- **Verify:** `python3 kit/.uak/tests/test_owner_conflicts_once.py && python3 kit/.uak/tests/test_lint_paths_hint.py`
- **Next step:** the `for id in $ids` loop of `owner_conflicts`; `plan_waits_readback` in kit/.uak/bin/lib/plan.sh (read it: it reads the overlap rule from backlog.sh once)

## UAK-320 · Metrics, the dashboard's data and garden show lessons through the shared cleaner

- **Type:** bug
- **Priority:** P1
- **Estimate:** 2 h
- **Depends on:** UAK-313
- **Paths:** kit/.uak/bin/lib/metrics.py#load,#render_trend, kit/.uak/bin/lib/dash.py#build, kit/.uak/bin/garden, kit/.uak/tests/test_lessons_shown_clean.py, kit/.uak/tests/timings/test_lessons_shown_clean.txt
- **Reads:** kit/.uak/bin/lib/untrusted.py, kit/.uak/bin/lib/untrusted.sh, kit/.uak/bin/metrics, kit/.uak/tests/test_metrics.py
- **Test-First:** yes
- **Acceptance:**
  - what was seen (review of UAK-300, 2026-12-04; read on main): the trend of the metrics command prints a lesson's task field raw (`render_trend`; ESC and BEL reach the terminal), garden prints a lesson's text raw (its section "LESSONS whose paths are gone"), and dash.py (`build`) and metrics.py (`load`) read lessons with no clean and no cap
  - after: metrics.py `load` cleans every lesson field with `clean` of untrusted.py (1,000 characters), so `render_trend` and the JSON carry cleaned text; dash.py `build` does the same for its lessons; garden cleans each lesson's text with `uak_clean` (160 characters, as its cut does today). A lesson planted by hand with ESC, BEL, a bidi control, U+2028 and invalid bytes shows `?` in their place in the trend, in `--json`, in garden's report and in the dashboard's data, and the test reads the whole output of each
  - what must not change: the cases of test_metrics.py pass unchanged; plain ASCII lessons print byte for byte as today
- **Tests:** metrics_trend_prints_the_cleaned_task, metrics_json_carries_cleaned_lessons, garden_prints_the_cleaned_lesson, the_dashboard_data_holds_cleaned_lessons
- **Verify:** `python3 kit/.uak/tests/test_lessons_shown_clean.py && python3 kit/.uak/tests/test_metrics.py`
- **Next step:** the `lessons[int(p[0])] = …` line of `load` in kit/.uak/bin/lib/metrics.py; the lessons loop of `build` in kit/.uak/bin/lib/dash.py; section 3 of kit/.uak/bin/garden

## Left for later

- `integrate` and `cancel` closing the window `up` opened (I.1): `integrate_mutate` is held by UAK-260, UAK-287 and UAK-289; UAK-312 closes them from `up`, which is enough for a team. `doctor`'s warning is held by UAK-255 and UAK-290.
- Moving `land_clean` (UAK-276), trailers.sh's `clean` (UAK-247) and the identity's rule (core.sh, held by UAK-275 and UAK-299) to the shared cleaner: none is on main or free yet; UAK-313 lists each in `CLEAN_COPIES` so the lint keeps new copies out meanwhile.
- `uak status` writes to claims on its first call after a hand-in (I.10): the read runs the deadline reconcile (`tick`) by design; what it wrote needs a diagnosis before a change, and a wrong change here breaks leases for every team. `timeline` leaving `__pycache__` goes with it.
- "Tests only grow" reads data rows of a new test file as skips (I.18): it needs a decision on what a sanctioned table of skip words looks like; until then a human `allow` works.
- The widths of UAK-257 (I.3), the Spanish words of the clock's refusal and POSIX zones at intake (I.6, I.21; `clock` and setup.py are held by UAK-296), and the setup page's `doctor` findings in English: wording and page work after UAK-296, through the design chain.
- `merge --wait` edges (I.14, I.20: MERGE_HUMAN and MERGE_RETURNED ending the wait, MERGE_BUSY, the hand-in note relayed, an unreadable PROJECT.md, the MCP tool reaching it): the wait works for the cases teams meet; each is a case of its own for v7.1.
- The guard blocking reads of credential paths from any Bash command (I.15): `check_bash` is held by UAK-248, UAK-270 and UAK-295, and it is a security design for `security-reviewer`, not a closing task.
- Windows traps for authors in the agent instructions (I.16): `kit/AGENTS.md` is held by UAK-249 and UAK-310, and its 100-line budget is nearly spent; a CONTRIBUTING.md section after UAK-311.
- UAK-256's remaining edges (I.8: the bare XCTAssert declared right-red, SwiftUI `.disabled(`, `Tests/` capital protecting csproj and fixtures, Xcode helper files) and Swift's `fit(`/`pending(` (I.17): each needs a decision on what a test file is; UAK-318 fixes the names and the loop's copy only.
- Where a landing's reason is recorded on claims (I.5): UAK-287's, which already holds the record of a human's integrate.
- The smoke saying "coordination verified" when it left tests out (I.7): it runs only in the kit's own repository; after UAK-267, which holds `smoke`.
- An old-format subagent lock met during an update mid-session (I.4): after UAK-291 lands the new format.
- A merge on the forge outside the gate leaves `known-files.txt` stale on main until someone regenerates it (UAK-311): `land` could run the command; a decision about `land`, after UAK-276.
