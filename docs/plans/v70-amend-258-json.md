# v7.0 stability amend: UAK-258 holds the function that builds the JSON

## UAK-258 · `uak next` says what this machine lacks: a tool of the Verify, or a newer kit

- **Type:** improvement
- **Priority:** P1
- **Estimate:** 4 h
- **Depends on:** UAK-243
- **Paths:** kit/.uak/bin/uak-coordination#coord_next, kit/.uak/bin/lib/json.sh#json_run, kit/.uak/bin/lib/status.sh#new:machine_notes, kit/.uak/tests/test_next_machine_notes.py, kit/.uak/tests/timings/test_next_machine_notes.txt
- **Reads:** kit/.uak/bin/start, kit/.uak/bin/hook, kit/.uak/tests/test_start_version_gate.py
- **Test-First:** yes
- **Acceptance:**
  - a task whose Verify needs `xcodebuild` and `xcodegen` was offered to a machine without them (the iPhone project, v6.9.0). After: among tasks of the same priority, `uak next` offers one whose Verify commands are all on this machine before one that needs a missing command; when it offers one that needs a missing command it says so in one line naming the command. It never hides a task. The command is the first word of each part between `&&`, `||` and `;`, after `cd DIR` and assignments
  - both of the maintainer's projects run v6.9.0, four releases behind; of 12 active harvested repositories only the kit itself runs v6.13 and one runs v5.2.0 (harvest of 2026-12-03). `uak start` names a newer release (test_start_version_gate.py), but nobody runs start once the work begins. After: `uak next`, and so the session start that shows its output, prints one line when a newer kit release exists: the version here, the newest, and the one command that updates, the same command `uak start` prints. It blocks nothing
  - the newest version is looked up at most once a day per clone (the answer and its time cached in the git directory), with the same low-speed limit as start; offline, or with `UAK_KIT_PIN` set, nothing is printed and nothing waits; with a fresh cache `uak next` makes no network call (the test counts them with a fake git)
  - `uak next --json` carries both as fields a program reads (`missing_tools`, `kit_update`)
  - for a machine with every tool and the newest kit, `uak next` prints what it prints today
- **Tests:** next_prefers_a_task_whose_tools_are_here, next_names_a_missing_verify_tool, next_says_a_newer_kit_once_a_day, an_offline_next_says_nothing_about_the_kit, next_json_carries_machine_notes
- **Verify:** `python3 kit/.uak/tests/test_next_machine_notes.py && python3 kit/.uak/tests/test_start_version_gate.py`
- **Next step:** the offer loop of `coord_next` in kit/.uak/bin/uak-coordination (after UAK-243); `vnum` and the tag lookup of kit/.uak/bin/start; `start_next_inbox` in kit/.uak/bin/hook shows `uak next --full`
