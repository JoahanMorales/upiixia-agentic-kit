# v7.0 amend: UAK-317 holds the two card readers of test_gate_reasons_way_out.py

UAK-261's test reads the card's first paragraph for the command; UAK-317 moves the command to its own box.

## UAK-317 · The "needs a human" card shows the way-out command on its own line and copies that

- **Type:** bug
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** UAK-261
- **Paths:** pages/dash/js-06-summary-blocks.js, pages/dash/css-summary.css, kit/.uak/bin/lib/dash.html, kit/.uak/tests/test_gate_reasons_way_out.py#card_under_node,#card_in_browser, kit/.uak/tests/test_dash_needs_way_out.py, kit/.uak/tests/timings/test_dash_needs_way_out.txt
- **Reads:** kit/.uak/bin/lib/dash.py, pages/dash/js-03-helpers.js, pages/dash/ORDER, scripts/gen_pages.py, web/DESIGN.md
- **Test-First:** yes
- **Acceptance:**
  - what was seen (review of UAK-261, 2026-12-04; read on main): each entry of the "needs a human" list prints the reason, with the command that resolves it, inside one paragraph of text, and its copy button copies the status command of the task (`needsBlock` in pages/dash/js-06-summary-blocks.js), not that command. A person in the middle of an event copies the wrong line
  - after: an entry whose reason carries a way-out command (the marked command UAK-261 adds to the gate's reasons) shows the reason in words and, under it, that command alone in the copy box; the button copies exactly that command. An entry with no command keeps the status command it copies today. The look follows the design chain: the recipe row of web/DESIGN.md, screenshots in `.uak-shots/UAK-317/` at the seven widths, a SHIP from `design-critic`
  - tested in Chromium (Playwright) and under node: an entry with a command, one without, one whose command is long (it wraps, never overflows at 320 px), and a reason holding a second backtick span that is not the command; each copy writes to the clipboard what the box shows (the test reads the clipboard), and the copied command pasted into a shell runs the kit's command (the test runs it against a fixture board and reads its whole output)
  - what must not change: the other blocks of the summary, the counts at the foot of the card, the Spanish page's words for the rest; dash.html is regenerated from its parts (`scripts/gen_pages.py --check` passes)
  - (amend 2026-12-05, asked by the author) test_gate_reasons_way_out.py (UAK-261, landed the same day) reads the card through two helpers, `card_under_node` and `card_in_browser`, which return the text of the card's first paragraph and ask that the card hold `uak status --task ID`. This task moves the way-out command out of the paragraph into its own box and that box replaces the status command. The two helpers return the card's whole text as a person reads it (the paragraph and then the command's box) and find the card by its task id; every assertion of the cases that call them stays as written (the command whole, once, byte for byte, no backtick), and no other line of that file changes
- **Tests:** the_way_out_command_is_its_own_line, copy_copies_the_way_out_command, an_entry_without_a_command_copies_status, a_long_command_wraps_at_320, the_copied_command_runs
- **Verify:** `python3 kit/.uak/tests/test_dash_needs_way_out.py && python3 scripts/gen_pages.py --check`
- **Next step:** `needsOfProject` (the `humanQueue(d).forEach` line) and `needsBlock` (its `copyBox(` call) in pages/dash/js-06-summary-blocks.js; how UAK-261 marks the command in a reason
