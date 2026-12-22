# v7.1, fourth part: what the reviews of v7.1 left open (privacy wording, three fail-open paths of the guard, the flaky tests, small leftovers)

The source is the maintainer's list of follow-ups (79 numbered follow-ups of the v7.1 reviews, 2026-12-16 to
2026-12-21, plus one-line notes): other agents' notes, untrusted. Every task below was looked for on main fc09ac6ca on
2026-12-21 before it was written: the file and line are quoted, a guard claim was run (`guard bash claude` and
`guard check`, the black box off, outside any repository), and a CI claim was read from the run's own log (`gh run view
ID --attempt 1 --log-failed`). Three notes turned out other than written and the tasks say so: the installer's hang is
not tied to a folder name with backticks (two runs, two names: UAK-476); test_parallel_serial's red is the test's own
reading of a merge train, not a race of the merge engine (UAK-480); and the sentences of follow-up 77 are thirteen
places, not ten (UAK-471, UAK-472). What was not planned, and why, is listed at the end. No project or person is named.

14 tasks, 39 h, UAK-471 to UAK-484. Five groups: what a public claims branch shows of the person (UAK-471, UAK-472);
the guard reading a command it cannot finish, an escape it does not decode, a quoted path with blanks (UAK-473 to
UAK-475); the installer's unbounded fetch (UAK-476); four flaky tests (UAK-477 to UAK-480); leftovers by file (UAK-481
to UAK-484).

The rule UAK-471 writes down, decided here as the kit's: a black-box LINE and a token ROW carry no name, no email, no
path and no code. The COMMIT that publishes them on the claims branch carries the Git name and email of the checkout
of the machine that pushed it (UAK-352), and in a public repository that commit is public. No sentence of the kit says
"anonymous" or "no names" of the black box without saying the second half next to it.

How they avoid waiting. Every task holds functions, rows or its own new files; five hold a whole file because the lines
they change belong to no function (README.md, docs/GUIDE.md, docs/DASHBOARD.md, BLACKBOX.md, the header of
kit/.uak/bin/bb and workspace.js in UAK-471; install.sh's closing text in UAK-472; kit/.uak/bin/doctor in UAK-481; a
test file in UAK-478 and UAK-480). No two tasks of this plan hold the same region; where two need one function they
are ordered: UAK-473 before UAK-475 (`guard_rule_environment_dump`), UAK-476 before UAK-472 (install.sh), UAK-471
before UAK-472 (the sentence and the test's reader). Seven wait for a task outside this plan that holds the same
region: UAK-471 for UAK-352 (`bb#publish`, and the sentence is only true once it lands), UAK-343 and UAK-470
(workspace.js, which has no regions) and UAK-346 (docs/GUIDE.md); UAK-473 for UAK-376 (`guard_rules`, the block
`hooks-beat`, its new library file); UAK-474 for UAK-330 (`json_field_var`) and UAK-376 (the same block: `uak plan --check` named it); UAK-481 for UAK-343 (doctor); UAK-482 and
UAK-484 for UAK-451; UAK-483 for UAK-453. UAK-470 is docs/plans/v71-adopt-setup-commit.md, not published yet: publish it
first (the last section says how). The A task of the selection was split in two because install.sh has no region for its
closing text: UAK-472 holds that file whole, after UAK-476. The F task is three tasks, one per test file.
None of the fourteen changes what the kit writes to the claims branch or prints in `digest` or `status` (UAK-483 only
documents what UAK-453 prints), so none holds a region of scripts/claims_diff.py (follow-up 79). Tasks that edit an
existing test (UAK-476 to UAK-480) need the human's `uak allow ID --tests` before `done`.

## UAK-471 · No sentence of the kit calls the black box anonymous without saying that the commit that publishes it names the person

- **Type:** bug
- **Priority:** P0
- **Estimate:** 4 h
- **Depends on:** UAK-352 (the commit carries the person's identity once it lands; `bb#publish`), UAK-343 (workspace.js), UAK-470 (workspace.js), UAK-346 (docs/GUIDE.md)
- **Paths:** README.md, docs/GUIDE.md, docs/DASHBOARD.md, kit/.uak/docs/BLACKBOX.md, kit/.uak/docs/CLI.md#row:bb, kit/.uak/docs/WHY.md#row:Black,#new:row:UAK-471, kit/.uak/bin/bb, kit/.uak/bin/lib/workspace.js, pages/setup/screen-project.html, pages/setup/screen-rules.html, kit/.uak/tests/test_blackbox_wording.py, kit/.uak/tests/timings/test_blackbox_wording.txt
- **Reads:** kit/.uak/bin/tokens#publish_rows, kit/.uak/bin/lib/tx.sh#remote_setup, kit/.uak/tests/test_setup_language.py, kit/.uak/tests/test_setup_guide.py, kit/AGENTS.md, install.sh, pages/setup/js-08-team-folder.js, scripts/gen_pages.py
- **Test-First:** yes
- **Acceptance:**
  - what was seen (2026-12-21, main fc09ac6ca, `grep -n -i "anonym\|no names\|no identities\|anónim\|sin nombres"` over the files of follow-up 77 and the setup page's parts): README.md:168 "one-line notes about the kit's own failures, with no names, paths or code, on by default"; docs/GUIDE.md:169-170 "recorded as one anonymous line … Lines carry no identities, paths, commit IDs or code"; kit/.uak/docs/BLACKBOX.md:15 "**Never recorded:** identities (`UAK_AGENT`, git names), emails, absolute paths"; kit/.uak/docs/CLI.md:166 "Black box: one anonymous line about the kit"; kit/.uak/docs/WHY.md:56 "One anonymous line per event"; kit/.uak/bin/bb:11 "# Privacy: no identities, no paths, no code."; kit/.uak/bin/lib/workspace.js:352-353 "Keep anonymous kit diagnostics" / "Conservar diagnósticos anónimos del kit", 443 "Anonymous kit diagnostics" / "Diagnósticos anónimos del kit", 1217 "Writes filtered kit events (no names, paths or secrets) to the coordination branch … Off unless you turn it on." / "(sin nombres, rutas ni secretos)"; docs/DASHBOARD.md:42 "anonymous kit diagnostics" and :57 "anonymous diagnostics"; and two places the follow-up does not list, the sources of the setup page: pages/setup/screen-project.html:34 (the checkbox `blackbox`, the same English as workspace.js 1217) and pages/setup/screen-rules.html:11 (the checkbox `diagnostics`, "Anonymous kit diagnostics"). On main `publish` of kit/.uak/bin/bb (line 116) and `publish_rows` of kit/.uak/bin/tokens (line 261) sign the claims commit as `${UAK_AGENT:-uak}` and uak@localhost; UAK-352 (in review at 8c21b8023, "the black box and the token publish sign as the checkout person") makes them read the checkout's `user.name` and `user.email`. The Stop hook flushes the black box every 30 min, so a person who never ran a uak command is named on the claims branch of a public repository while every sentence above says nobody is
  - after, the rule: BLACKBOX.md says it once, under its own heading, in the words of this plan's introduction (the line and the row carry no name, email, path or code; the commit that publishes them carries the Git name and email of the checkout of the machine that pushed, public in a public repository), with the three ways out: `Blackbox: off` in read `.uak/PROJECT.md` (the team), `UAK_BLACKBOX=off` (one person), or a `user.name` and `user.email` for that checkout the person is willing to publish (a forge's no-reply address). The row `UAK-471` of WHY.md cites follow-up 77 and UAK-352
  - after, every place above: the sentence either drops the word or carries the commit sentence in the same paragraph, table row or choice. The two labels drop it: "Keep kit diagnostics" / "Conservar diagnósticos del kit" and "Kit diagnostics" / "Diagnósticos del kit" (pages/setup/js-08-team-folder.js line 326 already says "Kit diagnostics"); DASHBOARD.md:42 and :57 say "kit diagnostics"
  - after, the choice that turns it on: the text under the checkbox `blackbox` of screen-project.html is "Writes filtered kit events to the coordination branch of this repository. The lines carry no names, paths or secrets; the commit that publishes them carries the Git name and email of this machine's checkout. In a public repository both are public. Off unless you turn it on." and its Spanish row in workspace.js is "Escribe eventos filtrados del kit en la rama de coordinación de este repositorio. Las líneas no llevan nombres, rutas ni secretos; el commit que las publica lleva el nombre y el correo de Git de esta máquina. En un repositorio público ambos son públicos. Apagado salvo que lo enciendas."; the texts under `diagnostics` of screen-rules.html and the row of workspace.js lines 355-356 ("Records filtered kit events on your repository's coordination branch…") gain the same commit clause in both languages. The person reads it before ticking the box: it is the box's own text, not a page behind a link
  - the test reads each place and fails when a block holds `anonym`, `no names`, `no identities`, `anónim` or `sin nombres` (case ignored) without the commit sentence in the same block (English: `commit` and `name and email`; Spanish: `commit` and `nombre y el correo`). A block is a paragraph (lines between blank lines) of README.md, docs/GUIDE.md, docs/DASHBOARD.md and BLACKBOX.md, the header comment of kit/.uak/bin/bb, a table row whose KEY is `bb` in CLI.md and `Black` in WHY.md, one `[ … ]` row of workspace.js, and one `<label>…</label>` of the two screen parts and of the generated kit/.uak/bin/lib/setup.html. The hand-in shows it red on main for each of the thirteen places (one line per place) and green after
  - what must not change: no line of code of `bb`, only its header comment; the rows of `autopsy --anonymous` in CLI.md (lines 88 and 155: another meaning, the test does not read them); kit/AGENTS.md line 79 ("No names, paths or secrets": a rule for what the agent writes in a line, still true); the default (`Blackbox: on` in the templates, the wizard's box unticked); every other row of workspace.js byte for byte; test_setup_language.py and test_setup_guide.py pass unchanged; setup.html is generated again from its parts (`python3 scripts/gen_pages.py`) and committed with them
- **Tests:** no_place_says_anonymous_without_the_commit_sentence, the_choice_that_turns_it_on_says_who_the_commit_names, both_languages_say_it, the_rule_is_written_once_in_blackbox_md
- **Verify:** `python3 kit/.uak/tests/test_blackbox_wording.py && python3 kit/.uak/tests/test_setup_language.py && python3 kit/.uak/tests/test_setup_guide.py && python3 scripts/gen_pages.py --check`
- **Next step:** the paragraph "**Never recorded:**" of kit/.uak/docs/BLACKBOX.md (line 15): the rule goes right after it, then each place of the list takes its words from there

## UAK-472 · The installer's closing text says who the black box's commit names

- **Type:** bug
- **Priority:** P0
- **Estimate:** 1 h
- **Depends on:** UAK-471 (the sentence, and the reader of its test), UAK-476 (install.sh)
- **Paths:** install.sh, kit/.uak/tests/test_blackbox_wording_install.py, kit/.uak/tests/timings/test_blackbox_wording_install.txt
- **Reads:** kit/.uak/docs/BLACKBOX.md, kit/.uak/tests/test_blackbox_wording.py, kit/.uak/tests/test_install_choice.py
- **Test-First:** yes
- **Acceptance:**
  - what was seen (2026-12-21, main fc09ac6ca, `sed -n 735,736p install.sh`): every install ends with "Black box: on. Agents record kit problems in claims:blackbox/ so the kit can be fixed" and "(no code, paths or identities). Turn off any time: 'Blackbox: off' in .uak/PROJECT.md." The text is inside the `cat <<EOF` at the end of the file, outside every function, so only the whole file can hold it (the split from UAK-471: with install.sh in that task, the privacy wording would wait for the installer's fix)
  - after: the two lines say that the lines carry no code, paths or names and that the commit that publishes them carries the Git name and email of this checkout, public in a public repository; the way out stays on the same line (`Blackbox: off`, or install with `--no-blackbox`). With `--no-blackbox` the text says "Black box: off." and no more
  - the test runs one real install into a throwaway repository (`--mode sprint --harness claude --terminal`, `UAK_EXTERNAL_SKILLS=off`, stdin closed, bounded at 120 s) and reads the closing text with the reader of test_blackbox_wording.py: the block that holds "Black box:" has the commit sentence; a second install with `--no-blackbox` has neither the word nor the sentence
  - what must not change: the lines `Done. Next:`, `Continue in the terminal:`, `Continue in the browser:` and `Next:` that other tools read (test_install_choice.py passes unchanged); no other line of install.sh
- **Tests:** the_closing_text_says_who_the_commit_names, no_blackbox_says_only_off
- **Verify:** `python3 kit/.uak/tests/test_blackbox_wording_install.py && python3 kit/.uak/tests/test_install_choice.py`
- **Next step:** the line `Black box: $blackbox. Agents record kit problems…` of install.sh (735)

## UAK-473 · The guard refuses a command it cannot finish reading before the hook's time limit, instead of letting the harness run it unread

- **Type:** bug
- **Priority:** P0
- **Estimate:** 5 h
- **Depends on:** UAK-376 (`guard_rules`, the block `hooks-beat` that overlaps every function of the guard, and kit/.uak/bin/lib/guard_credential_paths.sh, which it creates)
- **Paths:** kit/.uak/bin/guard#check_bash,#guard_rules,#guard_rule_environment_dump,#new:GUARD_BOUND,#new:guard_deadline, kit/.uak/bin/lib/guard_credential_paths.sh, kit/.uak/docs/WHY.md#new:row:UAK-473, kit/.uak/tests/test_guard_read_bound.py, kit/.uak/tests/timings/test_guard_read_bound.txt
- **Reads:** kit/.uak/settings/settings.sprint.json, kit/.uak/settings/settings.marathon.json, kit/.codex/hooks.json, kit/.cursor/hooks.json, kit/.gemini/settings.json, kit/.uak/bin/guard#segments,#rule_segments,#shell_words,#block, kit/.uak/tests/test_v592.py#processes
- **Test-First:** yes
- **Acceptance:**
  - what was seen (2026-12-21, main fc09ac6ca, `UAK_BLACKBOX=off bash kit/.uak/bin/guard check "$c"` outside any repository, `$c` being N copies of `git commit -m "~/a b c"` joined by ` && `, on a loaded 6-core ARM machine): 250 segments 0.70 s, 500 segments 1.46 s, 1,000 segments 2.78 s, exit 0 each time: the cost is linear, about 2.8 ms a segment, so about 5.5 s at 1,990 (the review of UAK-376 on 2026-12-18 measured 6.2 s at 1,990 on main, and 4.5 s at 1,500 on that task's branch). A here-document of 10,000 lines (539 KB) took 2.70 s through `guard bash claude`. The hook that runs the guard before every shell command has `"timeout": 5` in settings.sprint.json (line 229, the `Bash|PowerShell` entry of PreToolUse) and settings.marathon.json, 5 in kit/.codex/hooks.json and kit/.cursor/hooks.json, 5000 ms in kit/.gemini/settings.json; `grep -n "SECONDS" kit/.uak/bin/guard` finds nothing: the guard has no clock. A hook that passes its timeout does not block in Claude Code (the guard's own comment above `json_field`: "a timed-out hook lets the command run"), so a long enough command runs with no rule read
  - after, the bound: `GUARD_BOUND=3` (whole seconds; the smallest hook timeout of the five files, 5 s, minus 2), read with bash's own `SECONDS` (bash 3.2 has it; no process). `guard_deadline` refuses (`block`, exit 2) once `SECONDS` reaches it, with "the guard could not finish reading this command in 3 s (the hook that runs it is cut at 5 s, and a cut hook lets the command run unread), so it is refused. Split it: run its parts as separate commands, or put a long script in a file and run the file."
  - where it is called: at the top of `check_bash` (after the payload was read), at every turn of each loop of `check_bash` that reads one segment, between two rules in `guard_rules`, at every turn of the segment loops of `guard_rule_environment_dump` and of kit/.uak/bin/lib/guard_credential_paths.sh, and right after each process `check_bash` waits for on a command longer than `SHORT`. A call is one arithmetic test: a command the guard reads in under a second costs no process more than on main (the test counts them with `processes` for `ls -la src`, `git status` and a 300-line here-document: equal to main's guard)
  - after, the size: a command field longer than 262,144 bytes is refused before any rule, with a sentence of its own that names the size and the same way out (the one awk that reads such a payload cannot be stopped from inside bash, and 539 KB already costs 2.7 s). The hand-in gives the seconds the guard takes for a here-document of 262,144 bytes on the Linux, macOS and Windows jobs; when one of them is over 2 s the cap is lowered to the largest size that system reads in 2 s, and the sentence and the test follow
  - the test reads the five files' timeouts and fails when `GUARD_BOUND` is not at least 2 s under the smallest; it runs the guard with a stand-in `awk` first on `PATH` that sleeps 4 s then runs the real one: the answer is the refusal, exit 2, with the sentence; the same command with the real awk is answered as on main. 1,990 segments of `git commit -m "~/a b c"`: the answer is exit 2 with the sentence, or exit 0 in under 5 s; never exit 0 after 5 s. A command of 262,145 bytes is refused with the size sentence; 20 ordinary commands answer byte for byte as main's guard (both readings: as Linux reads it and with `UAK_TEST_SHORT=0`)
  - what must not change: every verdict and sentence of a command read in time; `guard check`, `guard prompt`, `guard agent` (the prompt and agent hooks are not bounded here: a long prompt read as empty is follow-up 67, not planned); the bound has no variable that raises it (a test may only run a slower awk, never lengthen the limit)
  - not promised, and said in the row `UAK-473` of WHY.md: one process the guard waits for longer than 2 s (an awk on a machine far slower than the CI's) is still cut by the harness; the size cap is what bounds it
- **Tests:** the_bound_is_under_every_hook_timeout, a_reading_past_the_bound_is_refused_with_the_way_out, two_thousand_segments_are_never_allowed_late, an_oversized_command_is_refused_before_any_rule, a_quick_command_costs_no_process_more
- **Verify:** `python3 kit/.uak/tests/test_guard_read_bound.py && python3 kit/.uak/tests/test_v592.py && python3 kit/.uak/tests/test_guard_rule_functions.py`
- **Next step:** `check_bash` in kit/.uak/bin/guard: the loop `while IFS= read -r seg` of the `.env` rule (the last one before `guard_rules`) shows the shape every segment loop has; `guard_deadline` and `GUARD_BOUND` sit right above `check_bash`

## UAK-474 · The guard reads a `\uXXXX` escape of the hook's payload as the character the harness runs

- **Type:** bug
- **Priority:** P1
- **Estimate:** 4 h
- **Depends on:** UAK-330 (`json_field_var`), UAK-376 (its block `hooks-beat` overlaps every function of the guard)
- **Paths:** kit/.uak/bin/guard#json_field,#json_field_var,#new:json_unicode, kit/.uak/docs/WHY.md#new:row:UAK-474, kit/.uak/tests/test_guard_json_unicode.py, kit/.uak/tests/timings/test_guard_json_unicode.txt
- **Reads:** kit/.uak/bin/guard#check_bash,#check_prompt,#norm_cmd,#segments, kit/.uak/tests/test_v592.py#processes,#bash_payload
- **Test-First:** yes
- **Acceptance:**
  - what was seen (2026-12-21, main fc09ac6ca, the payload on stdin of `UAK_BLACKBOX=off bash kit/.uak/bin/guard bash claude`): `{"tool_name":"Bash","tool_input":{"command":"git push --force origin main"}}` exit 2 ("forced push rewrites shared history"); the same with `git pu\u0073h --force origin main` exit 0, no output. `cat .env` exit 2; `cat .en\u0076` exit 0. (`cat .\/.env` exit 2: the `\/` escape is read today.) `json_field` (guard 3935-3946) turns only `\"` and `\\` back (`gsub(/\\"/,"\"",out); gsub(/\\\\/,"\\",out)`), and `json_field_var` (3952-3987) does the same with builtins (`JF=${JF//$P_QQ/"$Q"}; JF=${JF//$P_BB/"$B"}`): a `\u` escape stays six letters for every rule, while a JSON parser gives the harness the letter. No harness is known to escape ASCII today (follow-up 71, not verified here), so the risk is low; the shape is fail-open for every rule, and for `check_prompt` (follow-up 10: a `\u00a0` between the words of a key header passes)
  - after: both readers decode `\uXXXX` in the same pass that reads the other escapes, so `\\u0073` (an escaped backslash, then letters) stays the text `\u0073`: U+0020 to U+007E become the character; U+0080 and above become its UTF-8 bytes; a high and a low surrogate together become the one character's UTF-8 bytes; `\u000a`, `\u000d` and `\u0009` become what the reader gives today for `\n`, `\r` and `\t` (so the segment rules split on them exactly as on `\n`); `\u0022` and `\u005c` become what `\"` and `\\` give
  - refused, in the `command` field only (`block`, with "the guard cannot read an escape of this command (\uXXXX that is not four hex digits, half of a surrogate pair, or a control character it has no reading for), so the command is refused. Write the character itself."): fewer than four hex digits, a surrogate with no partner, U+0000 to U+001F other than the three above, U+007F. In any other field (`prompt`, `cwd`) such an escape stays as text and nothing is refused
  - cost: a payload with no `\u` is read exactly as today (one `case`, no process; the test counts processes for `ls -la src` and `git status`: equal to main's guard). A payload with `\u` may go to the awk reader; bash 3.2 and a payload over 4,096 bytes already do
  - the test, in both readings (as Linux reads it and with `UAK_TEST_SHORT=0`) and for a payload under and over 4,096 bytes: the two commands above are refused; `git pu\ud83d\ude00sh` is read with the four UTF-8 bytes; `echo \\u0073` is read as the text `\u0073`; `\u000a` between `ls` and `git push --force` is refused as `ls\ngit push --force` is; a lone `\ud83d`, `\u00zz`, `\u0000` and `\u001b` in a command are refused with the sentence; the same four in a prompt are not; a prompt holding a key header with `\u00a0` between its words is refused by `check_prompt` as with a space
  - what must not change: every payload without `\u` gives the same JF byte for byte (test_v592.py and test_guard_rule_functions.py pass unchanged); the refusal for an awk that fails (amend of UAK-377) stays
- **Tests:** an_escaped_letter_is_read_as_the_letter, surrogate_pairs_become_one_character, an_escaped_backslash_keeps_its_letters, an_escape_the_guard_cannot_read_refuses_the_command, a_prompt_with_an_escape_is_read_decoded, no_escape_no_extra_process
- **Verify:** `python3 kit/.uak/tests/test_guard_json_unicode.py && python3 kit/.uak/tests/test_v592.py && python3 kit/.uak/tests/test_guard_rule_functions.py`
- **Next step:** the two `gsub` of `json_field` in kit/.uak/bin/guard (line 3945), then the loop `while :; do pre=${s%%$P_ESC*}` of `json_field_var` (it already stops at every backslash)

## UAK-475 · A quoted path is read by the guard's rules whether it holds no blank or several

- **Type:** bug
- **Priority:** P1
- **Estimate:** 5 h
- **Depends on:** UAK-473 (`guard_rule_environment_dump`)
- **Paths:** kit/.uak/bin/guard#strip_prose,#guard_rule_environment_dump, kit/.uak/docs/WHY.md#new:row:UAK-475, kit/.uak/tests/test_guard_quoted_paths.py, kit/.uak/tests/timings/test_guard_quoted_paths.txt
- **Reads:** kit/.uak/bin/guard#check_bash,#gr_words,#runs_code,#commit_text, kit/.uak/bin/lib/guard_credential_paths.sh, kit/.uak/tests/test_guard_environment_dump.py, kit/.uak/tests/test_guard_command_words.py
- **Test-First:** yes
- **Acceptance:**
  - what was seen (2026-12-21, main fc09ac6ca, `guard bash claude` as in UAK-474): `cat "my dir/.env"` exit 2 (".env holds secrets and never enters context"); `cat "my dir x/.env"` exit 0; `cp "a b c/.env" /tmp/x` exit 0; `cat "a b c/.env" | head` exit 0. `cat "/proc/self/environ"` exit 2; `cat "/proc/self/environ a b"` exit 0. `strip_prose` (guard 2707-2718) replaces every quoted span of three words or more by `""` unless it is double-quoted and holds `$(` or a backtick; `check_bash` passes the whole command through it when the command does not run code (lines 2054, 2077, 2097), and every rule after that reads the result: the inline rules read `rcmd`, the `.env` rule reads `envcmd` (line 2102, `envcmd=$rcmd`), the rule functions read `GR_CMD` (line 2628). `guard_rule_environment_dump` reads the raw command again and drops the same spans with its own copy (its awk function `prose`, line 2906). So a path with two blanks inside quotes is invisible to the `.env` rule and to the `/proc/PID/environ` rule. UAK-376 covers the credential paths with a net of its own in its library file (follow-up 72; not read here: it is not on main)
  - after: a quoted span of three words or more that has the shape of a path is kept as ONE word, its blanks each replaced by the byte `\032` (which no rule reads as a blank, a letter or a separator; a command that already holds that byte is read as today). The shape of a path: the span, without its quotes, holds a `/` or a `\`, or begins with `.` or `~`. Every other span of three words or more is dropped as today. `strip_prose` and the `prose` function of `guard_rule_environment_dump` decide alike (the test compares them on 40 spans)
  - so: `cat "my dir x/.env"`, `cp "a b c/.env" /tmp/x`, `head -n 3 "./my docs and notes/.env.local"`, `cat "/tmp/a b c/../../proc/self/environ"` are refused with the sentences `cat .env` and `cat /proc/self/environ` get today
  - what passes as before: `git commit -m "docs: never cat .env files"` and `codex exec "never read or cat .env here"` (no path shape: prose, as since the Reap buildathon), `git commit -m "fix src/app.py path handling"` and `gh pr create --title "read config/.env.example first"` (a path shape, kept as one word that no rule matches: the test holds 30 messages with a `/` and names of refused pairs, `push --force`, `reset --hard`, `.env`, and each is allowed), a command that runs code (not stripped at all, today as after)
  - cost: no process more than today for any command (the awk that strips is the one that runs today; the test counts with `processes` for a commit with a three-word message and a here-document)
  - the row `UAK-475` of WHY.md cites follow-up 72 and names what is still not read: a path built by the shell (`d="a b"; cat "$d c/.env"`), which the assignment rules or nobody reads today either
- **Tests:** a_quoted_path_with_blanks_is_read_by_the_env_rule, a_quoted_path_with_blanks_is_read_by_the_environ_rule, prose_with_a_slash_stays_allowed, plain_prose_is_dropped_as_before, both_strippers_decide_alike
- **Verify:** `python3 kit/.uak/tests/test_guard_quoted_paths.py && python3 kit/.uak/tests/test_guard_environment_dump.py && python3 kit/.uak/tests/test_guard_command_words.py && python3 kit/.uak/tests/test_guard_rule_functions.py`
- **Next step:** the line `out = out substr(s, 1, RSTART - 1) (n >= 3 && !sub_ ? "\"\"" : t)` of `strip_prose` in kit/.uak/bin/guard (2716)

## UAK-476 · The installer's fetch of an external skill is cut after a bound, and test_install_choice reaches no network

- **Type:** bug
- **Priority:** P1
- **Estimate:** 4 h
- **Depends on:** -
- **Paths:** install.sh#ext_fetch, kit/.uak/docs/WHY.md#new:row:UAK-476, kit/.uak/tests/test_install_choice.py#Case, kit/.uak/tests/test_install_fetch_bound.py, kit/.uak/tests/timings/test_install_fetch_bound.txt
- **Reads:** install.sh, kit/.uak/settings/external-skills.tsv, kit/.uak/tests/test_external_skills.py, kit/.uak/tests/test_install_choice.py#printed_commands_are_safe
- **Test-First:** yes
- **Acceptance:**
  - what was seen (2026-12-21, `gh run view ID --attempt 1 --log-failed`, both runs green on their second attempt): run 50387706075, suite (ubuntu-latest, 2): "FAIL printed_commands_are_safe (Command '[…install.sh', '--mode', 'sprint', '--harness', 'claude', '--terminal', '…/safe/say"hi']' timed out after 300 seconds)"; run 50399290967: the same line for `…/safe/bt`id`x`. Two runs, two folder names: the hang does not come from the backticks (the note said it did). The seven cases before it passed in 1.4 to 6.8 s each
  - the diagnosis, by reading, not reproduced: every sprint and marathon install holds `landing-story` in its skills (install.sh lines 518 and 522), so it runs `ext_fetch` for the row of kit/.uak/settings/external-skills.tsv: `git fetch -q --depth 1 https://github.com/…` (line 547) with `GIT_TERMINAL_PROMPT=0` and `http.lowSpeedLimit=1000`, `http.lowSpeedTime=30`, which cut a transfer that stalls and not a connection or a TLS handshake that never answers; nothing else bounds it. test_install_choice.py builds its environment without any `UAK_` variable (`Case.env`, line 56) and never sets `UAK_EXTERNAL_SKILLS=off` (`grep -c EXTERNAL_SKILLS kit/.uak/tests/test_install_choice.py`: 0; 17 other test files name it), so each of its installs fetches from the network, about eight in `printed_commands_are_safe` alone. Nothing else in install.sh waits on anything outside the machine: no `eval`, one `read` that is reached only at a terminal (line 802), and with stdin closed the run prints both commands and exits (line 780)
  - so the first line of the hand-in is the proof or the refutation: `Case.piped` and `Case.fresh` keep what the installer printed when their timeout cuts it and print its last 40 lines with the folder's name (today the output is lost), and the installer run by the test has `set -x` to a file kept on failure. If the kept output of a later hang does not end inside `ext_fetch`, the author stops, writes what it shows in the hand-in and asks for an amend: the rest of this task still stands on its own
  - after, the installer: the fetch of one external skill is cut after `UAK_EXTERNAL_SKILLS_SECONDS` (whole seconds, default 60; a value that is not a number is the default) with its child processes, and the install goes on as for any failed fetch: "  ! external skill NAME not installed: the fetch did not end within 60 s (the network, or the remote, did not answer); landings use landing-story alone", exit 0. Bash 3.2 and Git Bash: no `timeout` program is assumed
  - after, the test file: `Case.env` sets `UAK_EXTERNAL_SKILLS=off` for every install of test_install_choice.py (the file tests the question and the printed commands; test_external_skills.py tests the fetch against a local remote), and the installer calls of `Case` are bounded at 120 s
  - the new test runs the installer with `UAK_EXTERNAL_SKILLS_GIT` naming a stand-in that sleeps 300 s on `fetch` and `UAK_EXTERNAL_SKILLS_SECONDS=2`: the install ends in under 30 s with exit 0 and the sentence, no stand-in process is alive after it, and the project has no half-written skill folder; with a stand-in that answers at once the skill is installed as today
  - what must not change: a fetch that ends in time (test_external_skills.py passes unchanged); the lines of the cases of test_install_choice.py other than `Case` (the human's allow of the tests, read `uak allow UAK-476 --tests`, covers the edit of `Case`)
- **Tests:** a_fetch_that_never_answers_is_cut_and_said, the_install_goes_on_without_the_skill, no_process_is_left_behind, a_fetch_in_time_installs_as_before
- **Verify:** `python3 kit/.uak/tests/test_install_fetch_bound.py && python3 kit/.uak/tests/test_install_choice.py && python3 kit/.uak/tests/test_external_skills.py`
- **Next step:** the line `( cd "$ext_tmp/fetch" && GIT_TERMINAL_PROMPT=0 "$g" -c http.lowSpeedLimit=1000 … fetch -q --depth 1 "$2" "$3" )` of `ext_fetch` in install.sh (547)

## UAK-477 · test_adopt_read copies a fixture repository that git's own maintenance cannot change under it

- **Type:** test
- **Priority:** P1
- **Estimate:** 1 h
- **Depends on:** -
- **Paths:** kit/.uak/tests/test_adopt_read.py#project,#twin_of
- **Reads:** kit/.uak/tests/test_adopt_read.py#process_filters_never_run,#reader_starts_nothing, kit/.uak/bin/lib/adopt_read.py
- **Test-First:** no (a flaky case of a test; no behaviour of the kit changes)
- **Acceptance:**
  - what was seen (2026-12-21, `gh run view 50940980819 --attempt 1 --log-failed`, main fc09ac6ca, suite (macos-latest, 5), twice in that job): "FAIL process_filters_never_run: Error: [('…/process-1/.git/objects/maintenance.lock', '…/process-1-twin/.git/objects/maintenance.lock', "[Errno 2] No such file or directory: …")]", then the same for `process-3`. `twin_of` (test_adopt_read.py line 469) is `shutil.copytree(folder, twin, symlinks=True)`; `project` (line 46) makes three commits right before, and git starts its automatic maintenance after a commit, detached, on the macOS runner's git: its lock file is listed by the copy and gone before it is read
  - after: `project` sets `gc.auto=0`, `maintenance.auto=false` and `gc.autoDetach=false` in the fixture's own config before its first commit, so no process of git's is left working in the repository; and `twin_of` leaves out `*.lock` files under `.git` and does not fail on a file that vanished between the listing and the copy (any other copy error still fails the case)
  - what the case protects stays: a plain `git status` in the twin starts the process filter (`marks.fired()`), and the reader in the original starts nothing (`reader_starts_nothing`); a reader that ran a filter still turns the case red. The three config keys are read by no command the reader runs for its findings: the hand-in shows the reader's JSON for one fixture equal with and without them
  - proof: a helper in the hand-in (not committed) that makes and removes `.git/objects/maintenance.lock` in a loop while `twin_of` copies fails main's `twin_of` within 200 copies and never the new one; the macOS job of a run with the label `ci-full` passes the file. The human's allow of the tests (read `uak allow UAK-477 --tests`) covers the edit
- **Tests:** none
- **Verify:** `python3 kit/.uak/tests/test_adopt_read.py`
- **Next step:** `twin_of` in kit/.uak/tests/test_adopt_read.py (469)

## UAK-478 · The bounded-check case of adoption does not fail for a slow start on Windows, and its file runs under the 300 s of a second run

- **Type:** test
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** -
- **Paths:** kit/.uak/tests/test_adopt_takes_over_nothing.py, kit/.uak/tests/timings/test_adopt_takes_over_nothing.txt, kit/.uak/tests/test_adopt_check_bound.py, kit/.uak/tests/timings/test_adopt_check_bound.txt
- **Reads:** install.sh#block:adopt, kit/.uak/bin/lib/adopt.sh, scripts/ci_select.py, scripts/ci_timings.py
- **Test-First:** no (a flaky case of a test, moved whole to a file of its own; no behaviour of the kit changes)
- **Acceptance:**
  - what was seen (follow-up 75, run 50354879529, windows (15), 2026-12-18; the code read on main fc09ac6ca on 2026-12-21): `the_own_check_is_bounded_and_said` failed once with "the project's test did not start within 8 s" (test_adopt_takes_over_nothing.py line 1125). `bounded_and_said` runs `install.sh --adopt --check-timeout 8` on Windows (line 1111: "npm starts slowly on Windows: the bound must cut the test, not npm (20 s ran the loop; 8 s, review round 3, for time)") and requires the project's own test, started through npm, to have written its marker before the cut. The file's timing entry is `windows 319` (measured 264 s in run 50148906308, the bound case 82 s of it), and a file over 300 s is not run a second time when it fails on Windows (AGENTS.md rule 8), so one slow start is a red main
  - after, the case: it moves, with the helpers only it uses, to kit/.uak/tests/test_adopt_check_bound.py (the helpers it shares are imported from test_adopt_takes_over_nothing.py, not copied). On Windows it first tries the bound of 8 s; when the adoption cut the check and the marker is not there, it runs once more in a fresh copy of the project with a bound of 20 s and says in its PASS line "slow start: the 8 s bound cut npm before the test began; checked at 20 s". Every expectation is checked on the run whose test started: the UNVERIFIED sentence with its seconds, ADOPTION.md, the process group gone, the reduced environment, `took < 120`
  - what the case protects stays: a bound that does not cut (the install runs past it), a check that is reported as passed, or a process of the project's test alive after the cut fails in both runs; a test that never starts at 20 s either fails the case as today
  - after, the time: both files have a `windows` entry at most 300 from a measured run (`python3 scripts/ci_timings.py --run RUN --write` on the pull request's run; each timing file gets its `# measured` line), so each is run a second time when it fails
  - what must not change: the other eleven cases of test_adopt_takes_over_nothing.py, not a line (the hand-in shows `git diff` of the file is only the removed case, its helpers and its entry of the case list); no file of the kit outside the tests. The human's allow of the tests (read `uak allow UAK-478 --tests`) covers the move
- **Tests:** the_own_check_is_bounded_and_said
- **Verify:** `python3 kit/.uak/tests/test_adopt_check_bound.py && python3 kit/.uak/tests/test_adopt_takes_over_nothing.py`
- **Next step:** `bounded_and_said` in kit/.uak/tests/test_adopt_takes_over_nothing.py (1099), the line `bound = 8 if os.name == "nt" else 4`

## UAK-479 · The guard's process counts are read from a trace that cannot lose a process, and the environment-dump case asks for no more processes, not for an equal count

- **Type:** test
- **Priority:** P1
- **Estimate:** 2 h
- **Depends on:** -
- **Paths:** kit/.uak/tests/test_v592.py#processes, kit/.uak/tests/test_guard_environment_dump.py#checking_that_a_variable_is_set_passes
- **Reads:** kit/.uak/tests/test_gate_scope.py#trace_pids,#highest_counts, kit/.uak/bin/guard#guard_rule_environment_dump
- **Test-First:** no (a flaky case of a test; no behaviour of the kit changes)
- **Acceptance:**
  - what was seen (follow-up 68, 2026-12-18, a loaded 6-core ARM machine; the code read on main fc09ac6ca on 2026-12-21): `checking_that_a_variable_is_set_passes` failed once with 28 processes with the rule and 29 without. The case requires `a == b` (test_guard_environment_dump.py line 1020) for five commands in every reading, while its own docstring says "starts no more processes than without it". Both counts come from `processes` of test_v592.py (line 46), which counts the distinct `+PID ` prefixes of one xtrace file with one regular expression (line 60). UAK-383 found for test_gate_scope.py that a process writes its xtrace line in two writes, so two processes can interleave on one line and one of them is lost from the count; that file now reads the trace with `trace_pids` and measures up to three times (`highest_counts`). `processes` of test_v592.py still has the old reading, and eight test files import it
  - after: `processes` reads its trace so that a line holding two prefixes counts both processes (the reading of `trace_pids`; the function is imported or its few lines repeated with a comment that names it, the author's choice), and returns the same two values as today
  - the case compares `a <= b`, each side measured up to three times and the highest taken, stopping at the first measure where they agree, as `highest_counts` does
  - what the case protects stays: a rule that starts one process more on a command it does not read gives `a = b + 1` on every measure and fails. The hand-in shows it: with a copy of the guard whose rule begins with `: $(true)`, the case is red three runs of three
  - what must not change: every bound of the files that import `processes` (the hand-in runs test_v592.py, test_guard_rule_functions.py and test_guard_environment_dump.py 10 times each on Linux and shows the counts printed are the same numbers as main's or higher by the lost process, never lower). The human's allow of the tests (read `uak allow UAK-479 --tests`) covers the edit
- **Tests:** none
- **Verify:** `python3 kit/.uak/tests/test_guard_environment_dump.py && python3 kit/.uak/tests/test_v592.py`
- **Next step:** the line `pids = set(re.findall(r"(?m)^\++([0-9]+) ", …))` of `processes` in kit/.uak/tests/test_v592.py (60)

## UAK-480 · test_parallel_serial reads a breaker's merge from that task's own line, so a train that lands the other breaker is not taken for a stray change on the base

- **Type:** test
- **Priority:** P2
- **Estimate:** 4 h
- **Depends on:** -
- **Paths:** kit/.uak/tests/test_parallel_serial.py, kit/.uak/tests/timings/test_parallel_serial.txt
- **Reads:** kit/.uak/bin/lib/review-merge.sh, kit/.uak/docs/PROTOCOL.md#block:train
- **Test-First:** no (a flaky case of a test; the first step is a reproduction that decides whether the kit is at fault)
- **Acceptance:**
  - what was seen (2026-12-21, `gh run view 50237248746 --attempt 1 --log-failed`, suite (macos-latest, 2), 2026-12-18, a branch that touches only `deploy`; seed 1, 1,797 s): "[any_order_gives_what_one_after_another_gives] HACK-016 was merged 0 times (merges: […, 'HACK-002', 'HACK-015'])", "HACK-016 ends REVIEW, not INTEGRATED", "[no_line_outside_a_reserve_is_changed] the merge of HACK-016 landed a change outside its reserve in the base: MERGE_HUMAN HACK-016 | Edits a file outside Paths: work/src/whole_a.py (Paths of HACK-001). …", "claims left behind at the end: ['claims/HACK-016.md']"
  - what the code says (test_parallel_serial.py, read on main fc09ac6ca): HACK-016 is a breaker (line 187: it holds `table.md#row:gamma` and also appends to whole_a.py); the refusal quoted is the one the test EXPECTS from the kit (`BREAK_EXPECT`, line 206). The test called it a landed stray because of line 881, `if proc.code == 0 or "INTEGRATED" in proc.stdout or w.state(t) == "INTEGRATED":`, which reads the word anywhere in the merge's output. The two breakers run together (`second_phase`, line 904), and a merge lands every approved task in one train, whichever task it was run for (UAK-228; the comment at line 721). Between HACK-015's approval on its clean tip and its hand edit (lines 870 to 876) HACK-015 is approved and clean: a merge run for HACK-016 in that window integrates HACK-015 rightly, prints `OK merge HACK-015 | INTEGRATED | …` next to the refusal of HACK-016, and the test then counts HACK-016 as landed and never takes its stray line out (line 884, `return`): merged 0 times, REVIEW at the end, claim and worktree left. The run's own list of merges ends with HACK-015 and has no HACK-016, which fits. So, by reading: no stray line reached the base and the merge engine did what it promises; the window is the test's, wide on a slow machine
  - first, the reproduction (the exit of the investigation): with the seed's breakers only, hold HACK-015 right after its clean approval until HACK-016's first merge has ended (an event of the test, no sleep). On main's test this gives the three lines above every time; the hand-in shows the merge's whole output and `git show main:work/src/whole_a.py` with no `STRAY-` line. If instead the base holds a stray line or the engine's output differs from what is read here, the author stops, changes nothing, and files it (read `uak followup`) as a P0 of the merge engine with the kept folder: this task then ends as the diagnosis
  - after: `breaker` judges a merge by the task's own words and record: landed only when the output has a line `OK merge ID | INTEGRATED` for that ID or the state of that ID on claims is INTEGRATED; and it accepts what a train can rightly do to it: a breaker found INTEGRATED by another merge while its tip was clean and approved is counted as merged once (by that merge), its later steps are skipped and its tree released, and the check that no `STRAY-` line and no line outside a reserve is on the base still runs for it
  - what the cases protect stays: a merge that lands a stray line (the self-check "region: the merge gate's region check off", which must still be flagged), a breaker never integrated after its fix, a claim or worktree left behind. All 16 detectors still say "caught" ("the checks can fail: 16 detectors, ok")
  - proof: the reproduction above passes 20 times in a row after the change, and the short set of seeds passes on Linux; the timing file is measured again only if the file's seconds changed. The human's allow of the tests (read `uak allow UAK-480 --tests`) covers the edit
- **Tests:** none
- **Verify:** `python3 kit/.uak/tests/test_parallel_serial.py`
- **Next step:** `Run.breaker` in kit/.uak/tests/test_parallel_serial.py (822), the line `if proc.code == 0 or "INTEGRATED" in proc.stdout or w.state(t) == "INTEGRATED":`

## UAK-481 · doctor prints an update command that runs when the kit's folder begins with a dash, and its older settings check reads no file over 128 KB

- **Type:** bug
- **Priority:** P2
- **Estimate:** 2 h
- **Depends on:** UAK-343 (its block `kit-rules` of doctor holds the second copy of the command and the size limit this task reuses)
- **Paths:** kit/.uak/bin/doctor, kit/.uak/tests/test_doctor_kit_home_and_size.py, kit/.uak/tests/timings/test_doctor_kit_home_and_size.txt
- **Reads:** kit/.uak/tests/test_doctor_stability.py, kit/.uak/tests/test_adopt_kit_rules.py, kit/.uak/bin/lib/workspace.js
- **Test-First:** yes
- **Acceptance:**
  - what was seen (2026-12-21, main fc09ac6ca, kit/.uak/bin/doctor): line 425 reads `kh=${UAK_KIT_HOME:-$(git config --get uak.kitHome …)}` and line 428 prints it bare when it holds only plain characters (`*) kq=$kh;;`), so a relative `uak.kitHome` such as `-x`, when `-x/install.sh` exists, gives the sentence "Run: bash -x/install.sh --mode sprint --update ." and bash reads `-x/install.sh` as options (follow-up 69, found on UAK-343's branch, whose block has the same lines as `kr_kh` and `kr_kq`: origin/feat/uak-343, doctor lines 825 to 827). And `settings_py` (line 329) opens `.claude/settings.json` and gives it whole to `json.load` with no look at its size: follow-up 74 records 418 MB of memory for a 200 MB file; UAK-343's block reads the same file only when it is a regular file of at most 131,072 bytes and says so in a line of its own when it is larger
  - after: in both places a kit folder that does not begin with `/`, `~` or a drive letter is printed with `./` before it (`bash ./-x/install.sh …`); an absolute one is printed as today
  - after: `settings_py` reads `.claude/settings.json` only when it is a regular file of at most 131,072 bytes; over that it prints nothing (the block `kit-rules` already says the file is larger than doctor reads, and one sentence is enough), and a file that is not regular is not opened
  - no new line of doctor: nothing is added to kit/.uak/bin/lib/workspace.js (follow-up 60), and test_setup_guide.py passes unchanged
  - the test: a project whose `uak.kitHome` is `-x` (with `-x/install.sh` in it) and whose settings lack an allow entry prints a command that begins `bash ./-x/install.sh`; a settings file of 131,073 bytes makes the older check print nothing, with doctor's Python peak memory under 64 MB for a file of 50 MB (`resource.getrusage` of the child; skipped with its reason on Windows); a file of 2 KB is judged as today
  - what must not change: every other line doctor prints for the fixtures of test_doctor_stability.py and test_adopt_kit_rules.py
- **Tests:** a_relative_kit_folder_is_printed_with_dot_slash, a_large_settings_file_is_not_read_by_the_older_check, a_small_settings_file_is_judged_as_before
- **Verify:** `python3 kit/.uak/tests/test_doctor_kit_home_and_size.py && python3 kit/.uak/tests/test_doctor_stability.py && python3 kit/.uak/tests/test_adopt_kit_rules.py`
- **Next step:** the line `case "$kh" in *[!\ -~]*|*[\"\$\`\\]*) ;; *\ *) kq="\"$kh\"";; *) kq=$kh;; esac` of kit/.uak/bin/doctor (428)

## UAK-482 · The critic check and the test gate of `done` read the base from the remote's own ref, and a quoted file name no longer makes a critique stale

- **Type:** bug
- **Priority:** P2
- **Estimate:** 2 h
- **Depends on:** UAK-451 (`critic_covers_tip`)
- **Paths:** kit/.uak/bin/lib/done.sh#critic_covers_tip,#test_gate, kit/.uak/tests/test_done_base_ref.py, kit/.uak/tests/timings/test_done_base_ref.txt
- **Reads:** kit/.uak/bin/lib/done.sh#ui_gate,#done_reads, kit/.uak/bin/uak, kit/.uak/bin/lib/backlog.sh
- **Test-First:** yes
- **Acceptance:**
  - what was seen (2026-12-21): on origin/feat/uak-451 (UAK-451, in review), `critic_covers_tip` runs `git merge-base "$1" "origin/$BASE"` and `git … diff --no-renames --name-only "origin/$BASE" "$1"` (done.sh lines 101 and 103 there), and line 109, `case "$nl$files" in *"$nl\""*) continue;; esac`, gives up on the critique when any changed name is one git still quotes, UI file or not, so `done` answers "critic.txt … is about another commit". On main fc09ac6ca `test_gate` reads `range="origin/$BASE...$1"` (done.sh line 108). `origin/main` with no `refs/` is looked up by git as a tag and a local branch before the remote's ref (`git rev-parse` warns "refname is ambiguous" and takes `refs/heads/origin/main`), and `UAK_BASE` names the branch; the remote's name is `$REMOTE` (kit/.uak/bin/uak line 65, `REMOTE=${UAK_REMOTE:-origin}`), not always `origin`. Two other places of done.sh already read `refs/remotes/origin/$BASE^{commit}` (lines 830 and 930)
  - after: both functions read `refs/remotes/$REMOTE/$BASE`; when that ref does not exist they behave as today when `origin/$BASE` does not (the critic check falls back to the plain diff, the test gate says what it says today)
  - after: `critic_covers_tip` lists the changed names with `-z` and compares them whole, so a name with a quote, a backslash, a tab or a non-ASCII letter is one name; a name with a newline, which UI-Paths cannot hold, counts as a change outside the UI paths when no UI path is a prefix of its first line, else the critique is stale as today
  - the test, in a throwaway project with a bare remote: a local branch named `origin/main` that points at an old commit changes neither answer; a commit after the critique that adds `docs/no"te.md` and `docs/ñ.md` keeps the critique; a commit that changes a UI file whose name holds a space still makes it stale; with `UAK_REMOTE=team` (the remote renamed) both functions read `refs/remotes/team/main`
  - what must not change: test_critic_after_base_merge.py (UAK-451) and test_v510.py pass unchanged; the other twenty `origin/$BASE` of done.sh are not this task's (listed under "Not planned")
- **Tests:** a_local_branch_named_like_the_remote_changes_nothing, a_quoted_name_outside_the_ui_keeps_the_critique, a_ui_name_with_a_space_still_invalidates_it, the_remote_is_the_configured_one
- **Verify:** `python3 kit/.uak/tests/test_done_base_ref.py && python3 kit/.uak/tests/test_critic_after_base_merge.py && python3 kit/.uak/tests/test_v510.py`
- **Next step:** the line `range="origin/$BASE...$1"` of `test_gate` in kit/.uak/bin/lib/done.sh (108), then the `names=` line of `critic_covers_tip`

## UAK-483 · The CLI reference says what `uak digest` lists for a person

- **Type:** docs
- **Priority:** P2
- **Estimate:** 1 h
- **Depends on:** UAK-453 (the section it documents)
- **Paths:** kit/.uak/docs/CLI.md#row:digest
- **Reads:** kit/.uak/bin/lib/status.sh#print_digest, kit/.uak/tests/test_digest_waiting.py
- **Test-First:** no (documents)
- **Acceptance:**
  - what was seen (2026-12-21, main fc09ac6ca, `grep -n '^| .digest' kit/.uak/docs/CLI.md`): line 180 is "| `digest` | The human's single summary: reviews, blockers, decisions. 30 min before `Freeze-Epoch`, `digest` and `next` warn once. |". UAK-453 (claimed, its code on origin/feat/uak-453: `digest_waiting`, status.sh line 394 there) makes the digest begin with "Waiting on a person or a lead": approved and not merged, the human queue, tasks the freeze blocks, branches already on the base, commits of the base outside any task, clean worktrees of integrated tasks. The row does not say so (follow-up 78)
  - after: the row names that first section, its six kinds of line in the order the command prints them, the limit of 15 lines, and that it makes no forge call and writes nothing, each read from the code of UAK-453 as integrated (the hand-in quotes the line of status.sh behind each statement); the sentence about `Freeze-Epoch` stays
  - what must not change: the row of `digest` in the first table (line 57: command, library, kind), every other row
- **Tests:** none
- **Verify:** `python3 scripts/kit_lint.py && python3 kit/.uak/tests/test_digest_waiting.py`
- **Next step:** the row `| \`digest\` | The human's single summary…` of kit/.uak/docs/CLI.md (180)

## UAK-484 · Five timing entries that are estimates are set from a measured run of the whole matrix

- **Type:** test
- **Priority:** P2
- **Estimate:** 1 h
- **Depends on:** UAK-451 (it adds test_critic_after_base_merge.txt)
- **Paths:** kit/.uak/tests/timings/test_update_local_patches.txt, kit/.uak/tests/timings/test_update_local_patches_more.txt, kit/.uak/tests/timings/test_critic_after_base_merge.txt, kit/.uak/tests/timings/test_deploy_express_vite.txt, kit/.uak/tests/timings/test_guard_environment_dump.txt
- **Reads:** scripts/ci_timings.py, scripts/ci_select.py, kit/.uak/tests/test_ci_timings.py
- **Test-First:** no (numbers read from CI runs; no code changes)
- **Acceptance:**
  - what was seen (2026-12-21, main fc09ac6ca, the files' own comment lines): test_update_local_patches.txt `ci 130` and test_update_local_patches_more.txt `ci 110`, both "ci (macOS) is not measured: … Set it from a ci-full run when there is one" (follow-up 75); test_deploy_express_vite.txt `ci 90`, "macOS and Windows estimated at 6x and 7.5x of Linux" (follow-up 61: about 10 s measured on Linux, 46 s on Windows); test_guard_environment_dump.txt `ci 113` against about 97 s measured (follow-up 68), "macOS not measured in the runs read"; and on origin/feat/uak-451 test_critic_after_base_merge.txt `windows 65` from a maximum of 51.6 s in run 50944517210, while a later run measured 72 s (follow-up 76)
  - after: each of the five files is written by `python3 scripts/ci_timings.py --runs 3 --write FILE…` from the last three green runs of main that ran the whole matrix (macOS included), so each `ci` entry stands for a measured macOS job and each `windows` entry for a measured Windows job; each file's `# measured YYYY-MM-DD RUN` line names the run and its "not measured" and "estimated" lines are gone. A file a run did not measure on a system keeps that entry, and the hand-in says which
  - what must not change: no other timing file; no entry is written by hand; the shards the selector plans stay within their bounds (`python3 scripts/ci_select.py` plans the suite with the new entries and the hand-in shows the longest predicted shard per system)
- **Tests:** none
- **Verify:** `python3 kit/.uak/tests/test_ci_timings.py && python3 scripts/kit_lint.py`
- **Next step:** `python3 scripts/ci_timings.py --runs 3` (a table, nothing written): the five files' rows

## The tasks

| ID | Title | Priority | Estimate | Waits for | Model |
|---|---|---|---|---|---|
| UAK-471 | No sentence calls the black box anonymous without the commit sentence | P0 | 4 h | after UAK-352, UAK-343, UAK-470, UAK-346 | normal |
| UAK-472 | The installer's closing text says who the commit names | P0 | 1 h | after UAK-471, UAK-476 | strong |
| UAK-473 | The guard refuses a command it cannot finish reading in time | P0 | 5 h | after UAK-376 | strong |
| UAK-474 | The guard decodes `\uXXXX` | P1 | 4 h | after UAK-330, UAK-376 | strong |
| UAK-475 | A quoted path with blanks is read by the rules | P1 | 5 h | after UAK-473 | strong |
| UAK-476 | The installer's external fetch is bounded; test_install_choice reaches no network | P1 | 4 h | - | strong |
| UAK-477 | test_adopt_read: no maintenance under the copied fixture | P1 | 1 h | - | normal |
| UAK-478 | The bounded-check case: a slow Windows start, a file under 300 s | P1 | 3 h | - | normal |
| UAK-479 | Process counts from a trace that loses none; a bound, not an equality | P1 | 2 h | - | normal |
| UAK-480 | test_parallel_serial reads a breaker's merge from its own line | P2 | 4 h | - | strong |
| UAK-481 | doctor: a kit folder that begins with a dash, a size limit for the older settings check | P2 | 2 h | after UAK-343 | normal |
| UAK-482 | `done` reads the base from the remote's ref; quoted names and the critique | P2 | 2 h | after UAK-451 | strong |
| UAK-483 | CLI.md says what `digest` lists | P2 | 1 h | after UAK-453 | normal |
| UAK-484 | Five timing entries from a measured run | P2 | 1 h | after UAK-451 | normal |

The column "Waits for" never holds a bare ID alone: `uak plan` reads a table row whose cell is exactly one ID as an
OWNERS row. "strong" for the guard, the merge engine's test, the installer and the hand-in library; "normal" otherwise. The merge
of UAK-473, UAK-474 and UAK-475 goes to the human (they change what the guard refuses).

## Not planned

- The installer hanging "for a folder named with backticks" (note under follow-up 75): false as written. The two runs
  that keep a log hung on two different names (`say"hi` in 50387706075, the backticks in 50399290967). UAK-476 plans the
  cause that reading gives (the unbounded network fetch) and keeps the output for the next time.
- A race of the merge engine in test_parallel_serial (follow-up 63): not found. The refusal quoted is the one the test
  expects; the red comes from the test reading another task's `INTEGRATED` line. UAK-480 is a test task with a
  reproduction first, and an exit to a P0 of the engine if the reproduction says otherwise.
- Follow-up 78, the three lines the digest lacks (a review past its lease, a test change waiting for `allow --tests`,
  an unpublished plan): `digest_waiting` is not on main (UAK-453 is claimed), so a task cannot hold it yet; no record
  on claims was found that says a task waits for `allow --tests`; a plan that was not published is on nobody's claims
  branch by definition. Plan them after UAK-453 is integrated, with `scripts/claims_diff.py#compare` in the Paths.
- Follow-up 69, the rest: `disableAllHooks` in settings.local.json or the user's settings, a Git Bash `/c/…` guard path,
  and how doctor judges the matchers `""`, missing, `.*` and `Bash.*`. They are inside UAK-343's block, which is in
  review: they belong to its review or to a task written once it is on main. "Confirm `kit_hashes --check` stays green"
  is a check after its merge, not a task.
- Follow-up 76, last line: `origin` is written into about twenty other lines of done.sh and into most libraries.
  UAK-482 changes the two functions the review named; a rename everywhere is a task of its own with every library's
  owner in order.
- Follow-up 77, second paragraph: the ordinary claims transaction still signs with gpg and waits for it with no bound
  (lib/tx.sh, line 288 in the note), a `user.name` of blanks only makes `bb` say "offline?", Windows leaves a test's
  temporary folder. Not in the maintainer's selection; the first one deserves a task (a transaction that waits for a
  passphrase nobody types).
- The wizard's box is unticked ("Off unless you turn it on") while a command-line install and the templates say
  `Blackbox: on` and README.md says "on by default": two defaults for one setting. Seen while reading for UAK-471, not
  in any follow-up; UAK-471 changes no default.
- Follow-up 75, the rest: "Windows no longer runs the 'deleted here' naming", "a shadowed CRLF line in install.sh no
  test can see break", and UAK-383's `LIMIT_ACCEPT 25` against a real count of 19: not verified, not in the selection.
- test_start_adopted.py (`windows 335`) and test_freeze_move.py (`windows 570`): both over the 300 s of a second run,
  as test_adopt_takes_over_nothing.py was. Each needs its fixture made cheaper or the file split: a task each, not a
  one-liner.
- test_ci_shards.py failing once on a loaded machine (follow-up 68): the failing line was not captured; nothing to plan.
- Follow-up 67 (a long prompt read as empty when the awk fails, `cwd` read empty) and follow-up 71's sentence that no
  harness escapes ASCII: not verified here. UAK-473 does not bound the prompt hook.
- Every sprint and marathon install made by a test that does not set `UAK_EXTERNAL_SKILLS=off` fetches from the
  network (17 test files name the variable; the others were not read one by one). UAK-476 bounds the fetch for all of
  them and turns it off in test_install_choice.py only.

## To publish

UAK-471 depends on UAK-470, which is in docs/plans/v71-adopt-setup-commit.md and not on the board yet: publish that
plan first, or `plan --check` answers "UAK-471's Depends on names UAK-470, which is neither in the backlog nor in this
file". From the main checkout, once this file is copied to docs/plans/v71-followups.md and committed:

```
UAK_HUMAN=NAME bash .uak/bin/uak plan docs/plans/v71-adopt-setup-commit.md
UAK_HUMAN=NAME bash .uak/bin/uak plan docs/plans/v71-followups.md --check
UAK_HUMAN=NAME bash .uak/bin/uak plan docs/plans/v71-followups.md
```
