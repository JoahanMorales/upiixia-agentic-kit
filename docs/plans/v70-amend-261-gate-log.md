# v7.0 amend: UAK-261 holds `rm_gate_log`

The third review found the copied-backtick hole still open through the other callers of `rm_gate_log` (the generated-file reasons reach the human queue). The fix belongs in `rm_gate_log` itself, which the task did not hold. This amend adds that region and one acceptance line.

## UAK-261 · Two reasons of the gate say the way out: a rewritten base, and no product smoke

- **Type:** bug
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/lib/review-merge.sh#rm_cand_merge,#rm_prepare_candidate,#rm_gate_log, kit/.uak/tests/test_gate_reasons_way_out.py, kit/.uak/tests/timings/test_gate_reasons_way_out.txt
- **Reads:** kit/.uak/bin/lib/smoke-init.sh, kit/.uak/bin/start
- **Test-First:** yes
- **Acceptance:**
  - an agent's note (v6.9.0, 2026-12-01): "merge of an approved task falls to MERGE_HUMAN with 'Task-Base not available' after rewriting the base branch's history". The reason names nothing else. After: when the recorded Task-Base is not in the fetched history, the reason says so with its short SHA, that the base's history no longer holds it (rewritten or force-pushed), and the way out: the owner merges the new base into the branch and hands it in again for a new review. The gate does not compute another Task-Base itself (Left for later)
  - "merge gate sends every PR to the human because .uak/bin/smoke-project does not exist and setup never asked for it" (v6.7.0, 2026-11-21). After: when the smoke fails because the base has no `.uak/bin/smoke-project`, the reason says so and prints the `init-smoke` line `uak start` prints for this project (`smoke-init.sh suggest`), and that a human commits it to the base; a smoke that fails for any other cause keeps today's reason
  - in both cases the gate decides exactly as before (the merge still goes to the human), and the first words of each reason stay
  - (amend, review round 3, 2026-12-04) `rm_gate_log` is the one place every gate reason copies a log line from: it turns each backtick of the copied line into a quote, so no reason built by any caller (generated-file reasons go to the human queue too) can carry a copied pair that a card would keep whole as the kit's own command; a test builds a generated-file reason whose log line is exactly one pair starting with the kit's command prefix and shows the card keeps no copied pair and shortens the path inside it; the smoke-red and Verify-red reasons of other causes are covered the same way
- **Tests:** a_lost_task_base_names_the_way_out, a_missing_smoke_project_names_init_smoke
- **Verify:** `python3 kit/.uak/tests/test_gate_reasons_way_out.py`
- **Next step:** the `Task-Base not available` line of `rm_cand_merge` and the `rm_run_smoke` line of `rm_prepare_candidate` in kit/.uak/bin/lib/review-merge.sh
