# v7.0 amend: UAK-290 holds `fields` of dash.py

The Python reader and the shell readers do not agree on where a line of a record ends, so one hostile record can hide a task from one count and not from the others. The author found it and asked for the one function that splits.

## UAK-290 · The work merged without a review and not yet reviewed after is counted where a human looks

- **Type:** improvement
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** UAK-255, UAK-288
- **Paths:** kit/.uak/bin/lib/status.sh#print_digest, kit/.uak/bin/lib/metrics.py#build,#render, kit/.uak/bin/lib/dash.py#fields, kit/.uak/bin/stats, kit/.uak/bin/doctor, kit/.uak/tests/test_review_after_debt.py, kit/.uak/tests/timings/test_review_after_debt.txt
- **Reads:** kit/.uak/tests/test_metrics.py, kit/.uak/tests/test_doctor_stability.py
- **Test-First:** yes
- **Acceptance:**
  - the stats and metrics commands count `Unreviewed: yes` but not whether anyone looked at the code since, and the digest a human reads says nothing (read 2026-12-04). After: the debt is the INTEGRATED tasks with `Unreviewed: yes` and no `Reviewed-After-Merge` (records from before UAK-287 that say `Unreviewed: yes` count too). `uak digest` prints one line when it is not zero (`Merged without a review, not yet reviewed after: N (IDs…, at most 5 named)`); the stats command prints it under the unreviewed line; metrics.py prints it and its JSON carries it (`unreviewed_open`, and `reviewed_after` with approve and reject counts); `uak doctor` WARNs with the count and the command that lists them
  - a reject after the merge is not debt: it is counted apart, with its follow-up named
  - the line of metrics.py that explains `Integrated-Outside` says what it means after UAK-287 (work that reached the base outside the gate, a forge merge with no approval included)
  - a project with none prints what it prints today in all four (the cases of test_metrics.py and test_doctor_stability.py pass unchanged)
  - the dashboard's card is Left for later
  - (amend 2026-12-05, asked by the author) `fields` of dash.py splits a record with `splitlines()`, which also ends a line at a form feed, a vertical tab, the separators 0x1c to 0x1e, 0x85, U+2028 and U+2029; the shell readers end a line at a newline only. A record whose title holds one of those and then the words of a review after the merge would read as reviewed in metrics and as not reviewed in the digest, stats and doctor. `fields` ends a line at a newline only; a row with each of those characters shows the same count in the four places, and the fields of ordinary records read the same as before
- **Tests:** the_digest_counts_unreviewed_merges, metrics_json_carries_the_review_debt, a_reject_after_the_merge_is_not_debt, doctor_warns_about_the_review_debt, no_debt_prints_as_before
- **Verify:** `python3 kit/.uak/tests/test_review_after_debt.py && python3 kit/.uak/tests/test_metrics.py`
- **Next step:** `print_digest` in kit/.uak/bin/lib/status.sh; `rec_unrev` in `build` and the lines of `render` in kit/.uak/bin/lib/metrics.py; the `unrev=` line of kit/.uak/bin/stats
