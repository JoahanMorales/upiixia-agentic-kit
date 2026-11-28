## UAK-205 · The test of the generated pages finds the split commit by its hash, and says so when the history is not there

- **Type:** fix
- **Priority:** P0
- **Estimate:** 1 h
- **Depends on:** UAK-200
- **Paths:** kit/.uak/tests/test_pages_assembled.py, kit/.uak/tests/timings/test_pages_assembled.txt
- **Acceptance:**
  - the case `generated_pages_equal_the_pages_of_today` names the commit of the split by its full hash, written in the test next to `BASE`, instead of asking `git log --diff-filter=A -- pages/PAGE/ORDER` which commit added the file. Why: on 2026-11-28 the first pull request that changed a part of a page (UAK-164, run 46193585932) failed this case on `windows (2)` in both attempts and passed on Linux and macOS: the Windows jobs check out with a depth of one commit, where the only commit is the pull request's merge commit, so the log named that commit as the one that added `ORDER`, and the case compared the branch's changed parts with the page of main before the split. Every task that edits a part would fail the same way
  - when the commit of the split or the base is not in the repository (a checkout with no history), the case does not compare anything it cannot read: it prints one line that says the history is not there and which commit it needed, and it is reported as a case that did not run, the way the kit reports one (UAK-195), never as a pass of the comparison; with the history present the comparison is the one of today, byte for byte, and a wrong hash fails the case
  - the other cases of the file do not change, and the workflow is not changed: Linux and macOS, which check out the whole history, keep running the comparison on every pull request
- **Tests:** split_commit_is_named_by_hash, shallow_checkout_says_the_history_is_missing, wrong_hash_fails
- **Verify:** `python3 kit/.uak/tests/test_pages_assembled.py`
- **Next step:** `first_parts` in kit/.uak/tests/test_pages_assembled.py (the `git log --diff-filter=A` call); a shallow clone for the new case is `git clone --depth 1 file://…` of the repository in a temporary folder; how a case reports that it did not run: search `did not run` in kit/.uak/tests
