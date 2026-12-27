# v7.1 amend: UAK-378 finds its command as the forced-push rule does

Why: two versions were compared on 365 texts (2026-12-26); the one that reads only the option word let 71 pass that the settings mean to ask.

## UAK-378 · The guard asks for an option the settings ask for when it is written so their pattern cannot see it

- **Type:** bug
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** UAK-375
- **Paths:** kit/.uak/bin/guard#new:guard_rule_asked_options, kit/.uak/docs/WHY.md#new:row:UAK-378, kit/.uak/tests/test_guard_asked_options.py, kit/.uak/tests/timings/test_guard_asked_options.txt
- **Reads:** kit/.uak/settings/settings.sprint.json, kit/.uak/settings/settings.marathon.json, kit/.uak/bin/guard#shell_words
- **Test-First:** yes
- **Acceptance:**
  - what was seen (2026-12-15, main 0349420e1; follow-up 24, review of UAK-254): the settings allow `Bash(git blame:*)`, `Bash(git rev-list:*)` and `Bash(rg:*)` and ask `Bash(git blame *--con*)`, `Bash(git rev-list *--ou*)`, `Bash(rg *--pre*)`: patterns on the text as typed. `git blame --c""ontents=/etc/passwd README.md` and `git rev-list --o""utput=x HEAD` hold no `--con` or `--ou` as text, and the guard allows them (`guard bash claude`); whether Claude Code joins quotes before it matches is not in its documentation (unverified). `rg --hostname-bin ./x foo` (rg runs the program to find the host name) is allowed by `Bash(rg:*)` and asked by nothing
  - after: `guard_rule_asked_options` asks, with the option's name, when the words of the command hold an option of the settings' ask list for its command and the raw text does not hold it as typed (a quote, a backslash or `$'…'` inside the option word): `--output` of git log, show, diff, blame and rev-list; `--contents`, `-S` and `--ignore-revs-file` of git blame; `--upload-pack` of git fetch; `-X`, `--exclude-from` and `--exclude-per-directory` of git ls-files; `--no-index` of git diff; `--pre` and `--hostname-bin` of rg; `--files0-from` of wc and du; `-q` and `--jq` of the gh read commands. A plain spelling is left to the settings, so nobody is asked twice; `--hostname-bin` is asked in any spelling (no settings entry has it)
  - what passes: the same commands without those options, in any spelling; a message that mentions them
  - both readings of the guard; the row `UAK-378` of WHY.md cites follow-up 24
  - amended 2026-12-26: the option is also asked when, for gh's -q, a quote, a TAB or a joined line comes before it, in `{-q,env}`, and with a joined line inside an option; behind `timeout`, `nohup`, `xargs`, `if`/`then` and `{ }` too. amended again 2026-12-26 (review 1): the rule finds its command as the forced-push rule does, the command's name as a word anywhere in its segment and the subcommand anywhere after it, so a word, an assignment, a redirection or an option of git's own before it hides nothing (`git -C 'my dir'`, `timeout -s KILL 5`, `xargs -a f`, `env -u FOO`, `A="b c"`, `2>/dev/null` first); a test runs each such frame through both rules. A separator inside quotes, a redirection in the middle, a substitution, a comment or a here-document does not cut the command for this rule. The payload is read once, with the same words the forced-push rule reads (`shell_words`), in place of the two readings named before; the reading first asks the clock of UAK-485. Amended 2026-12-26 (review 2): the body of a here-document is read as commands whenever the forced-push rule reads it as commands (the shell that runs it named before or after the `<<`, or behind a pipe: `<<'EOF' bash`, `cat <<'EOF' | bash`, `| sh`, `| tee f | sh`), and a test runs each such frame through both rules; when a bound of the reading is passed (a word longer than 1,024 characters, more than 64 pieces inside braces) the rule asks instead of letting the command pass. What is still not seen is said, with an example each, in the rule's HONEST LIMIT and in its row of WHY.md
- **Tests:** a_quote_split_option_is_asked, a_plain_option_is_left_to_the_settings, rg_hostname_bin_is_asked, commands_without_the_options_pass
- **Verify:** `python3 kit/.uak/tests/test_guard_asked_options.py`
- **Next step:** the `ask` lists of kit/.uak/settings/settings.sprint.json and settings.marathon.json: the table of the test starts from them
