# v7.1 amend: UAK-459, one way out that always works

A protected base is merged by a person on the forge, then recorded.

## UAK-459 · A push the forge refuses at merge says the forge's reason, and a protected base names the way that works

- **Type:** bug
- **Priority:** P1
- **Estimate:** 2 h
- **Depends on:** -
- **Paths:** kit/.uak/bin/lib/review-merge.sh#rm_coord_update, kit/.uak/tests/test_merge_push_reason.py, kit/.uak/tests/timings/test_merge_push_reason.txt
- **Reads:** kit/.uak/bin/lib/tx.sh#transaction, kit/.uak/bin/lib/untrusted.sh
- **Test-First:** yes
- **Acceptance:**
  - what was seen (2026-12-16, main 2f26f717b): when the atomic push of claims and the base is refused for anything but contention, `rm_coord_update` sets `RM_REASON='Queue/base push rejected; check remote, atomic push and permissions'` (review-merge.sh:764) and drops `$TXROOT/merge-push`; the claims transaction already shows the push's last lines (tx.sh). One project: 9 merges refused with that fixed text while the forge answered that the protected branch needs a status check
  - after: the reason adds the first `remote:` or `!` line of the push output, cleaned by the one cleaner and cut to 140 characters; when it names a protected branch (`GH006`, `protected branch`, `required status check`) it adds "the base is protected: set Merge-Engine: ci in .uak/PROJECT.md, or a person runs uak land ID"
  - this task touches the gate's library: the merge goes to the human
  - the test: a bare remote whose `pre-receive` hook refuses the base with a protected-branch line: the merge's human-queue reason holds that line and the way out; a hook that prints a control byte shows it as `?`
  - (amend 2026-12-23, after the first review) one way out for every protected base, the one that always works: a person merges the pull request on the forge's page, then `bash .uak/bin/uak integrate ID` records it. This replaces the sentence above that names `Merge-Engine: ci` and `uak land`. Those two are named only where the kit already knows that they work: the line of `rm_human_hint` (it names `land` only when the checks are known) stays as it is, and the reason never contradicts it. The kit does not guess from the forge's text which rule refused, so a linear history, a signature, a restricted push or a list of checks it cannot read need no case of their own
- **Tests:** the_forge_reason_is_kept, a_protected_base_names_the_way, the_reason_is_cleaned
- **Verify:** `python3 kit/.uak/tests/test_merge_push_reason.py`
- **Next step:** the `RM_REASON='Queue/base push rejected …'` line of `rm_coord_update`
