# v7.1 amend: UAK-344 also holds the Spanish texts of its new lines of `start`

The setup page shows `uak start`'s lines in Spanish from a table in workspace.js; a new line with no entry fails an existing test.

## UAK-344 · `uak start` in an adopted project says what adoption left to the human, in order, up to the first claim

- **Type:** feature
- **Priority:** P1
- **Estimate:** 2 h
- **Depends on:** -
- **Paths:** kit/.uak/bin/start#new:block:adopt, kit/.uak/tests/test_start_adopted.py, kit/.uak/tests/timings/test_start_adopted.txt, kit/.uak/bin/lib/workspace.js, kit/.uak/tests/test_setup_language.py
- **Reads:** kit/.uak/bin/start, kit/.uak/bin/lib/smoke-init.sh, kit/.uak/tests/test_v59.py
- **Test-First:** yes
- **Acceptance:**
  - what was seen (2026-12-15, main 0349420e1): `uak start` knows the install, the remote, doctor, the kit on main, the plan, autonomy, approval, the reviewer and the product smoke (lines 280 to 366 of kit/.uak/bin/start); in marathon the missing smoke is a NOTE ("not blocking in marathon: the human merges on GitHub"). Nothing in it reads an adoption: proposals not applied, a pilot not chosen, a red own check
  - after: when `.uak/ADOPTED` exists, one block of start adds, before the plan step: TODO "apply or drop the adoption's proposals" while `git apply --check .uak/adopt/proposed.patch` still succeeds (the command and `.uak/ADOPTION.md` named); TODO "choose the pilot" while `Pilot-Paths` is `-` (the proposal of `.uak/MAP.md` named); TODO "your own check is red on HEAD" while the smoke provenance says `UNVERIFIED`; NOTE "import the team's issues: bash .uak/bin/uak adopt issues" while the backlog is empty. Each uses start's own `need`/`note` and result codes, so `uak start --json` carries them; without `.uak/ADOPTED` the output is byte for byte main's (the test compares)
  - the test builds an adopted-shape project by hand (history, own tests, CI, hook, README, AGENTS.md, the kit installed plainly, then `.uak/ADOPTED`, a proposal patch and the keys written by the test), with a bare remote, and checks each line appears and goes away when its cause is fixed
  - (amend 2026-12-17, asked by the author) every `ok`/`need`/`note` line of kit/.uak/bin/start needs its Spanish pattern in the GATE table of kit/.uak/bin/lib/workspace.js (test_setup_guide.gate_lines_are_translated), and every code its text in CODES, in English and Spanish (test_setup_language.texts_are_keyed_by_code). The task holds workspace.js for the GATE patterns and the CODES texts of the block's lines only, and test_setup_language.py for the new names in `start_codes()` only; the codes are then written by name in start, not through a variable; no other line of either file changes
- **Tests:** start_names_unapplied_proposals, start_asks_for_the_pilot, start_names_a_red_own_check, start_suggests_the_issue_import, a_plain_project_starts_as_before
- **Verify:** `python3 kit/.uak/tests/test_start_adopted.py`
- **Next step:** the `# 6. The plan:` comment of kit/.uak/bin/start: the block goes just before it
