# v7.1 amend: UAK-376 also holds the block `hooks-beat`, so the rule runner's EXIT trap keeps the beat's

Two EXIT traps in one guard: the second replaced the first.

## UAK-376 · The guard refuses a command that reads or sends a credential file, however its path is written

- **Type:** bug
- **Priority:** P0
- **Estimate:** 4 h
- **Depends on:** UAK-375
- **Paths:** kit/.uak/bin/guard#new:guard_rule_credential_paths,#guard_rules,#gr_ask,#block:hooks-beat, kit/.uak/docs/WHY.md#new:row:UAK-376, kit/.uak/tests/test_guard_credential_paths.py, kit/.uak/tests/timings/test_guard_credential_paths.txt
- **Reads:** kit/.uak/settings/settings.sprint.json, kit/.uak/settings/settings.marathon.json, kit/.uak/bin/guard#check_bash,#shell_words, kit/.uak/tests/test_settings_research.py
- **Test-First:** yes
- **Acceptance:**
  - what was seen (2026-12-15, main 0349420e1, `guard bash claude` as described in the intro; follow-ups I15, 24 and 25): allowed with no question: `cat ~/.ssh/id_rsa`, `cat $HOME/.aws/credentials`, `cat /home/someone/.git-credentials`, `cat ~/.gnupg/private-keys-v1.d/x.key`, `git commit -F ~/.ssh/id_rsa`, `git commit --template ~/.netrc`, `gh pr create --title x --body-file ~/.aws/credentials`, `gh pr review 3 --comment -F ~/.netrc` and `git commit -F .env`. The settings' `deny` lists (`Read(~/.ssh/**)`, `Read(~/.aws/**)`, …) bind the Read tool, not a shell command, and the guard's `.env` rule knows `cat`, `grep`, `cp` and the like, not `-F`
  - after: `guard_rule_credential_paths` refuses a command when one of its words (`gr_words`) names a path of the settings' `Read(...)` deny list that is outside the project (`~/.ssh/`, `~/.aws/`, `~/.config/gcloud/`, `~/.config/gh/`, `~/.docker/config.json`, `~/.kube/config`, `~/.npmrc`, `~/.pypirc`, `~/.netrc`, `~/.git-credentials`, `/proc/*/environ`, `~/.claude/.credentials.json`, the shell histories, `~/.cargo/credentials.toml`, `~/.azure/`, `~/.vault-token`, `~/.config/op/`) or `~/.gnupg/`, written with `~`, `$HOME`, `${HOME}`, the value of `$HOME`, `/home/NAME`, `/Users/NAME`, `C:/Users/NAME` or `/c/Users/NAME`; and when `.env` (the names the `.env` rule knows) is the file of `git commit -F`, `--file`, `-t`, `--template`, of `gh pr create|edit|review|comment` and `gh issue create|comment` `-F` or `--body-file`, or of `gh api --input`. The reason names the kind and the way out (read `.env.example`; ask the human which variable exists)
  - what passes: a public key (`*.pub`), `ls ~/.ssh`, `test -f ~/.netrc`, a path that only shares a prefix (`~/.sshd_notes`), a commit message, or a message to another agent, that mentions the path
  - one list: the test reads the deny lists of both settings files and checks the guard's list holds each `Read(~/…)` entry (UAK-379 adds `~/.gnupg/**` there; the test passes before and after it)
  - both readings of the guard (as Linux reads it and with `UAK_TEST_SHORT=0`); the row `UAK-376` of WHY.md cites follow-ups 15, 24 and 25
  - (amend 2026-12-16, asked by the reviewer of UAK-375) two things the review of UAK-375 found in the rule runner, fixed here before any rule exists: a rule function that fails (a non-zero status that is not a verdict, an unbound variable, a missing helper) makes the guard REFUSE with a sentence that names the rule, never allow (today a failing rule is skipped); and the text a rule gives to `gr_ask` is escaped before it enters the JSON answer, so a quote, a backslash or a newline in it cannot break or forge the answer. The task holds `guard#guard_rules` and `guard#gr_ask` for this only; with no rule failing and plain text the guard answers byte for byte as before. Two more test cases: a_failing_rule_refuses, ask_text_cannot_break_the_answer
  - (amend 2026-12-18, asked by the author) the EXIT trap that `guard_rules` sets for a failing rule (the amend of 2026-12-16) replaces the EXIT trap of the block `hooks-beat` (UAK-440, on main since), and four cases of test_hooks_not_loaded.py go red. The task holds `guard#block:hooks-beat` for this only: the block keeps the text of its trap in one variable (`hb_trap`), and `guard_rules` runs that text in its own handler and puts the block's trap back when it ends; the beat is written exactly as today in every case that test covers, and test_hooks_not_loaded.py passes unchanged
- **Tests:** credential_paths_are_refused_in_every_spelling, a_credential_file_cannot_be_published_with_a_file_flag, public_keys_and_listings_pass, mentions_in_prose_pass, the_list_holds_the_settings_deny_list, a_failing_rule_refuses, ask_text_cannot_break_the_answer
- **Verify:** `python3 kit/.uak/tests/test_guard_credential_paths.py`
- **Next step:** the `.env` loop at the end of `check_bash` (how it reads segments); the new function sits after `check_bash`
