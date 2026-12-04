# v7.0 amend: UAK-261 holds `rm_gate_log` and keeps the readers

The amend `v70-amend-261-gate-log.md` was built from the plan's first section and dropped the three reader entries the way-out amend had granted (the page's helper, `setup.py#without_paths`, `dash.html`). This amend is the union: the way-out amend's section plus the region `rm_gate_log` and the gate-log acceptance line.

## UAK-261 · Two reasons of the gate say the way out: a rewritten base, and no product smoke

- **Type:** bug
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/lib/review-merge.sh#rm_cand_merge,#rm_prepare_candidate,#rm_gate_log, pages/dash/js-03-helpers.js, kit/.uak/bin/lib/setup.py#without_paths, kit/.uak/bin/lib/dash.html, kit/.uak/tests/test_gate_reasons_way_out.py, kit/.uak/tests/timings/test_gate_reasons_way_out.txt
- **Reads:** kit/.uak/bin/lib/smoke-init.sh, kit/.uak/bin/start
- **Test-First:** yes
- **Acceptance:**
  - an agent's note (v6.9.0, 2026-12-01): "merge of an approved task falls to MERGE_HUMAN with 'Task-Base not available' after rewriting the base branch's history". The reason names nothing else. After: when the recorded Task-Base is not in the fetched history, the reason says so with its short SHA, that the base's history no longer holds it (rewritten or force-pushed), and the way out that works in that state, tested by doing it: a human merges the pull request on the forge (a merge commit or a squash: both were tested), then `uak integrate ID` records it. The reason also says that merging the base into the branch and handing in again keep the recorded base, so the gate would answer the same (found by the author on 2026-12-04: the reason shows only when neither the base nor the branch holds the recorded Task-Base, and nothing rewrites Task-Base on a hand-in). It never suggests putting the old base back into the history. When no Task-Base is recorded at all, the reason says that instead of a SHA. The verdict does not change
  - "merge gate sends every PR to the human because .uak/bin/smoke-project does not exist and setup never asked for it" (v6.7.0, 2026-11-21). After: when the smoke fails because the base has no `.uak/bin/smoke-project`, the reason says so and prints the `init-smoke` line `uak start` prints for this project (`smoke-init.sh suggest`), and that a human commits it to the base; a smoke that fails for any other cause keeps today's reason
  - in both cases the gate decides exactly as before (the merge still goes to the human), and the first words of each reason stay
  - found by the reviewer on 2026-12-04: the dashboard card of a task that needs a human shows the reason through `noPath` (the page) and, when the setup server serves the data, through `without_paths` (setup.py): both cut `--path /api/queue` to `--path queue`, so the command a person copies from the card is broken. After: text between backticks is left whole by both functions (the page already removes the marks when it shows text), the two commands of these reasons are written between backticks, and everything outside backticks is shortened as today. A test renders the real card with the reason the real gate printed and finds the command byte for byte as the terminal prints it; no line of an existing dashboard test changes.
  - (amend, review round 3, 2026-12-04) `rm_gate_log` is the one place every gate reason copies a log line from: it turns each backtick of the copied line into a quote, so no reason built by any caller (generated-file reasons go to the human queue too) can carry a copied pair that a card would keep whole as the kit's own command; a test builds a generated-file reason whose log line is exactly one pair starting with the kit's command prefix and shows the card keeps no copied pair and shortens the path inside it; the smoke-red and Verify-red reasons of other causes are covered the same way
- **Tests:** a_lost_task_base_names_the_way_out, a_missing_smoke_project_names_init_smoke, the_card_shows_the_command_whole
- **Verify:** `python3 kit/.uak/tests/test_gate_reasons_way_out.py`
- **Next step:** the `Task-Base not available` line of `rm_cand_merge` and the `rm_run_smoke` line of `rm_prepare_candidate` in kit/.uak/bin/lib/review-merge.sh
