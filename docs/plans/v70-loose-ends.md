# v7.0: what the reviews of 3 December left open

Four tasks from the reviews of UAK-251, UAK-282, UAK-240 and UAK-242. The first two are in the guard; the last two change only
tests, so the gate can land them by itself, both in one candidate of the merge train (the case with more than one task has still
not run on this repository).

## UAK-283 · The prompt scan holds back a password said in a sentence, and the secrets it never looked for

- **Type:** bug
- **Priority:** P1
- **Estimate:** 4 h
- **Depends on:** UAK-252
- **Paths:** kit/.uak/bin/guard#check_prompt, kit/.uak/tests/test_prompt_secret_table.py, kit/.uak/tests/timings/test_prompt_secret_table.txt
- **Reads:** kit/.uak/bin/lib/core.sh, kit/.uak/bin/secret-scan, kit/.uak/tests/test_secret_lists_agree.py
- **Test-First:** yes
- **Acceptance:**
  - UAK-251 lets a value pass when it is a word that is an identifier with no digit, so that `la clave: id_usuario` is not held back; its reviewer (2026-12-03, 208 inputs against the code before and after) found the cost: `the password is hunter_two`, `la contraseña es Mexico_lindo` and the like, held back before, now reach the agent. A value after the word and `is`, `es`, `was`, `era`, `será` in a sentence is held back again whatever its shape, unless it is a placeholder (`<…>`, `${…}`, `***`); after `:` or `=` the rule of UAK-251 stays, so code and field names still pass
  - a value passes as code today when it merely CONTAINS `getenv(` or `os.environ`: `getenv(x)hunter2` passes. The value must BE the lookup: it ends where the call or the name ends, and anything after it is judged as a value
  - a message of 100 KB with a password near its end takes 16 to 23 s to be held back (0.04 s before UAK-251): the text after a match is taken from the matched line, not by cutting the whole message again. Held back or passed, a message of 100 KB is answered in under 1 s on the machine of CI, and one with a thousand matches in under 3 s
  - the scan never looked for these, before or after UAK-251, and holds them back now, each with its kind in the message: a database address with a password (`postgres://`, `mysql://`, `mongodb+srv://`, `redis://` and `https://user:pass@host`), a line `Authorization: Bearer …` or `curl -u user:pass`, a JWT, tokens of npm (`npm_`) and Hugging Face (`hf_`), a Slack app token (`xapp-`), a SendGrid key (`SG.`), an AWS secret key on its line (`aws_secret_access_key = …`), `SECRET_KEY=…` and `export NAME_KEY=…` or `NAME_TOKEN=…` with a value that is not a lookup or a placeholder, a password in JSON (`"password": "…"`), the key word in capitals with its accent (`CONTRASEÑA`), and a password of plain words in quotes after the key word. The shapes shared with `secret_like` and the file scan are the same shapes (the table of UAK-252 runs through this reader too)
  - what must still pass, each a row of the table: an address with no password, `https://example.com/path`, a JWT-looking word of two parts, `Authorization: Bearer <token>`, `export API_KEY=$OTHER`, `SECRET_KEY = os.environ["SECRET_KEY"]`, a 40-character commit id, a UUID, and every row that passes after UAK-251
  - no row that is held back today passes after; the hand-in gives the table before and after (the reviewer's 208 inputs are rebuilt from their description, at least 200 rows)
- **Tests:** a_password_said_in_a_sentence_is_held_back, a_value_must_be_the_lookup, a_long_message_is_answered_quickly, an_address_with_a_password_is_held_back, a_bearer_line_is_held_back, a_token_of_another_service_is_held_back, a_password_in_json_is_held_back, what_passed_still_passes
- **Verify:** `python3 kit/.uak/tests/test_prompt_secret_table.py`
- **Next step:** `check_prompt` in kit/.uak/bin/guard (the password rule's skip of code and placeholders, and `after=${text#*"$p"}`); `secret_like` in kit/.uak/bin/lib/core.sh for the shapes it already has

## UAK-284 · A lock left by a launcher that died is taken again

- **Type:** bug
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** UAK-282
- **Paths:** kit/.uak/bin/guard#agents_lock, kit/.uak/tests/test_agents_lock_race.py, kit/.uak/tests/timings/test_agents_lock_race.txt
- **Reads:** kit/.uak/bin/doctor
- **Test-First:** yes
- **Acceptance:**
  - a launcher killed between making the lock and writing its name in it, or between taking its name out and removing the lock, leaves an EMPTY lock; every later launch of a subagent then waits about nine seconds and is refused ("another subagent launch is being counted; try again in a few seconds"), for ever: nothing clears it (the reviewer of UAK-282, 2026-12-03, on the branch and on the main branch, with a lock one hour old). An empty lock older than a bound that no live launcher reaches (the function's own wait, with a margin) is removed by the next launcher, by a step that fails if the lock is no longer empty; a lock a live launcher is still writing its name into is never removed
  - a holder whose process is gone but whose number was given to another process is never judged dead (the same review): the holder's file also carries when its process started, where the system can tell (`/proc`, `ps -o lstart=`), and a holder whose number now belongs to a process started later is dead; where the start cannot be read the rule of today stays, and the hand-in says on which systems that is
  - the step `rm` of the holder's name must succeed before the lock is removed: no test fails today when that condition is taken out, because the test's third launcher has always written its name by then. A second stop of the test seam, between making the lock and writing the name, lets a case hold the launcher there: with the condition taken out the case is red
  - what must not change: two launchers never hold the lock at once (the three cases of UAK-282 pass unchanged, and its stress), the cap holds, and a refused launch never goes on without the lock
- **Tests:** an_empty_lock_is_taken_again, a_lock_being_signed_is_never_removed, a_number_given_to_another_process_is_dead, the_name_must_be_removed_first
- **Verify:** `python3 kit/.uak/tests/test_agents_lock_race.py && python3 kit/.uak/tests/test_v57_tools.py`
- **Next step:** `agents_lock` in kit/.uak/bin/guard (the look that finds no holder file, and the bound of 80 looks)

## UAK-285 · The amend's check is held by a case whose other task was itself narrowed

- **Type:** test
- **Priority:** P2
- **Estimate:** 1 h
- **Depends on:** UAK-240
- **Paths:** kit/.uak/tests/test_amend_after_narrow.py, kit/.uak/tests/timings/test_amend_after_narrow.txt
- **Reads:** kit/.uak/bin/lib/plan.sh, kit/.uak/bin/lib/done.sh
- **Test-First:** no (the code is right; the hand-in shows the new case red on a broken copy)
- **Acceptance:**
  - no test fails when the amend's check skips a holder that was itself narrowed at its hand-in (the reviewer of UAK-240, 2026-12-03, who built the board by hand and saw the double hold under that change). A case builds it: HACK-001 narrowed and rejected, HACK-002 narrowed at its own hand-in and still holding the region HACK-001 lost: the amend of HACK-001 that keeps the region is refused; and the same with HACK-002 narrowed AWAY from the region: the amend passes
  - shown on a copy of the kit whose check skips a narrowed holder: the first half of the case is red
  - no existing line of the test changes
- **Tests:** a_narrowed_holder_still_counts
- **Verify:** `python3 kit/.uak/tests/test_amend_after_narrow.py`
- **Next step:** `an_amend_does_not_take_back_what_another_task_took` in kit/.uak/tests/test_amend_after_narrow.py (how the board is built)

## UAK-286 · The page test presses only what a person can see

- **Type:** test
- **Priority:** P2
- **Estimate:** 1 h
- **Depends on:** UAK-242
- **Paths:** kit/.uak/tests/test_dashboard_ask_pages.py#new:seen_and_enabled, kit/.uak/tests/timings/test_dashboard_ask_pages.txt
- **Reads:** pages/setup/js-10-dash-ask.js
- **Test-First:** no (no behaviour changes; the hand-in shows the new case red when the button is hidden)
- **Acceptance:**
  - `a_discard_that_lost_says_it_was_applied` presses Discard from the page's own script, because the page's look at the server every two seconds could hide the button between two steps of the test; a click made that way also lands on a button a person cannot see (the reviewer of UAK-242, 2026-12-03). A new case does the same walk and, at the moment of the press, holds that the button is in the page, shown and not disabled; where the page's look has already hidden it, the case waits for the state a person would see and says which one it met
  - shown on a copy of the page where Discard is hidden from the start: the new case is red
  - no existing line of the test changes; the new case is added to the list of cases the way the file's last task did
- **Tests:** a_person_can_press_what_the_test_presses
- **Verify:** `python3 kit/.uak/tests/test_dashboard_ask_pages.py`
- **Next step:** `a_discard_that_lost_says_it_was_applied` in kit/.uak/tests/test_dashboard_ask_pages.py (the scripted click)

## Left for later

- Every `local` of the kit's shell given a first value, with one test under `set -u` for all libraries (the review of UAK-253 named five places to look at; none confirmed): it touches every library, so it goes after the tasks that hold them.
- The setup page in Spanish shows the checks of `doctor` in English.
- The line of the terminal `ASK_APPLIED … take each back with` (the review of UAK-242).
- `uak next --json`, with the flag after the command, is refused; the form is `uak --json next`.
- The four characters of a held-back value shown on the terminal: whether the harness writes a hook's words to its transcript was not checked.
