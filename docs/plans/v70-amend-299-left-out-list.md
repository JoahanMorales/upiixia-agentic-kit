# v7.0 amend: UAK-299 lists the scripts a hint leaves out, not the ones it lets in

The task asked for an allow-list of scripts a hint may name. An existing test pins that a script added to `.uak/bin` later is found and offered; an allow-list would break it. The list is turned around: it names the scripts only the harness or the kit calls. Decided by Claude under the standing delegation on 2026-12-04, from the author (kit-a43) report.

## UAK-299 · Hints offer what a person runs, and two sentences say what is true

- **Type:** improvement
- **Priority:** P2
- **Estimate:** 3 h
- **Depends on:** UAK-275
- **Paths:** kit/.uak/bin/lib/hints.sh#unknown_hint,#unexpected_arg, kit/.uak/bin/lib/core.sh#identity, kit/.uak/bin/lib/dash.py#ask_apply, kit/.uak/tests/test_hint_words.py, kit/.uak/tests/timings/test_hint_words.txt
- **Reads:** kit/.uak/bin/lib/commands.tsv, kit/.uak/tests/test_unknown_command_hints.py, kit/.uak/tests/test_refusals_name_value.py
- **Test-First:** yes
- **Acceptance:**
  - the review of UAK-263 (2026-12-03): `uak hook`, `uak cap` and `uak statusline` are answered "a script of its own", though only the harness calls them; on a disk that ignores case `uak UAK` says "UAK is a script of its own"; `merge ID --flag` keeps the old tail "a reviewer name goes to done: --reviewer --flag"; the usage line of `integrate`, `allow`, `pr-sync` and `retire` runs on into the registry's description. After: a script is named only when it is one a person runs: the scripts that only the harness or the kit itself calls (`hook`, `cap`, `statusline`, `uak-mcp`, and the engine `uak` in any case of its letters) are never named, by a list in the hint that the hand-in gives; every other script on disk is still found, because a script a team adds later must be offered (the existing case of test_unknown_command_hints.py with `zzlater` pins that and does not change: this is why the list says what is left out and not what is let in), the name is compared with its case, the `merge` tail is gone, and a usage line ends where the registry's description starts (three spaces)
  - the identity refusal says an accented letter is shown as one `?` per byte, not "as ?" (review of UAK-264); the test sends bytes that are not UTF-8 text and reads the line
  - the terminal line `ASK_APPLIED N actions · take each back with: … --undo` of `ask_apply` in dash.py keeps the old "each", while `--undo` takes back only the last action (review of UAK-242). After: it says what the setup server says since UAK-242 (`--undo takes back the last action; run it again for the one before`), for one action and for several
  - first words, exit codes and UAK_CODE stay; the cases of test_unknown_command_hints.py and test_refusals_name_value.py pass unchanged
- **Tests:** a_harness_script_is_not_offered, a_name_in_other_case_is_not_a_script, merge_has_no_reviewer_tail, a_usage_line_ends_before_the_description, the_identity_refusal_says_each_byte, ask_applied_words_match_the_page
- **Verify:** `python3 kit/.uak/tests/test_hint_words.py && python3 kit/.uak/tests/test_unknown_command_hints.py`
- **Next step:** `unknown_hint` and the `merge:*` line of `unexpected_arg` in kit/.uak/bin/lib/hints.sh; the `Identity:` line of `identity` in kit/.uak/bin/lib/core.sh (after UAK-275); `ask_apply` in kit/.uak/bin/lib/dash.py
