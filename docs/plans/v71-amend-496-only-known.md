# v7.1 amend: UAK-496 names a missing tool from what the check itself says

Why: the test of UAK-347 (three real shapes of project, adopted from the installer to the first claim) shows these defects; the follow-up was created with the Paths of UAK-342.

## UAK-496 · What adoption says and does is true for the three shapes of project the end-to-end test plays

- **Type:** bug
- **Priority:** P0
- **Estimate:** 4 h
- **Depends on:** UAK-342
- **Paths:** kit/.uak/bin/lib/adopt_read.py, kit/.uak/bin/lib/adopt_checks.sh, kit/.uak/bin/lib/adopt_write.py, kit/.uak/bin/lib/adopt.sh, kit/.uak/bin/start#block:adopt, kit/.uak/bin/lib/workspace.js, kit/.uak/docs/CLI.md#block:pilot-paths, kit/.uak/docs/WHY.md#new:row:UAK-496, kit/.uak/tests/test_adopt_says_true.py, kit/.uak/tests/timings/test_adopt_says_true.txt
- **Reads:** install.sh, kit/.uak/bin/lib/plan.sh, kit/.uak/tests/test_adopt_read.py, kit/.uak/tests/test_adopt_own_checks.py
- **Test-First:** yes
- **Acceptance:**
  - What was seen (2026-12-25, train 5 with UAK-339): (1) a project of shell scripts has "none found" under Modules in `.uak/MAP.md` (`LANGUAGES` has no `.sh`); (2) with no test command at all, `.uak/ADOPTION.md` says "The project's own check: not run." and never the sentence written for that case, because adopt.sh calls adopt_checks.sh only when something is runnable; (3) with `python3 -m pytest` and no pytest, the report says that the check is red on HEAD and asks to fix the test: the module is not named as missing; (4) `Pilot-Paths: -`, which ADOPTION.md offers as a choice, is a TODO of `uak start` for ever, so START READY is never reached; (5) that TODO sends the reader to a proposal in MAP.md also when MAP.md says that no pilot is proposed; (6) "each proposal: apply it or leave it" gives the same command for every proposal, and it applies all of them.
  - After: (1) a shell project's folders are modules, named as such; (2) the report has the sentence for a project with no test command, and says what the gate checks then; (3) the check runs as before, and when it did not pass, its own last lines name the missing tool or module, for `python3 -m X`, `npx X`, `npm run` with a missing program and a plain command: with one part it is said that it did not pass, that this name was not found and that something else may have failed too, never that it is red or that it passed; with several parts (`a && b`, workspaces), where a real failure can hide, or when no name can be told, it stays red as before, with the name added when it is known; (4) a person who chose the whole repository reaches START READY, and a project where nobody chose yet is still asked: the two are told apart by a line of PROJECT.md, `Pilot-Chosen: yes`, that `--pilot -` or a person writes, not by a guess; (5) the TODO names a proposal only when there is one; (6) each proposal has a command that applies that one alone, and it works when pasted.
  - Nothing that a person wrote is changed by any of it; the other outputs of the adoption stay as they are.
- **Tests:** a_shell_project_has_modules, no_test_command_is_said, a_missing_module_is_named, the_whole_repository_can_be_chosen, a_pilot_is_pointed_at_only_when_proposed, each_proposal_applies_alone
- **Verify:** `python3 kit/.uak/tests/test_adopt_says_true.py`
- **Next step:** `LANGUAGES` in kit/.uak/bin/lib/adopt_read.py (line 267); notes and rough fixes of the end-to-end test are with the maintainer
