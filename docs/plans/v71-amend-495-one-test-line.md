# v7.1 amend: UAK-495 changes one line of a test that expected the fetched tags

Why: Without fetched tags the task branch is no longer cut at its own tag, so uak integrate reads all its commits and refuses the same history for the exact reason (a file is not on the base as the branch has it).

## UAK-495 · The transaction clone follows no link that claims holds, and fetches no tags

- **Type:** fix
- **Priority:** P0
- **Estimate:** 3 h
- **Depends on:** UAK-491
- **Paths:** kit/.uak/bin/lib/tx.sh#fresh_state,#new:tx_plain_tree, kit/.uak/bin/lib/cache.sh#rc_get, kit/.uak/docs/WHY.md#new:row:UAK-495, kit/.uak/tests/test_tx_plain_tree.py, kit/.uak/tests/timings/test_tx_plain_tree.txt, kit/.uak/tests/test_outside_git_config.py#a_branch_cut_short_is_no_false_yes
- **Reads:** kit/.uak/bin/lib/status.sh, kit/.uak/bin/uak-coordination
- **Test-First:** yes
- **Acceptance:** What was seen (2026-12-25, main 369f0eedb): `fresh_state` checks `claims` out with the symbolic links it holds, and `rc_get` copies such a clone. With `STATE.md` and `meta/agents` as links on claims, one `uak heartbeat` wrote over a file outside the clone, made a file in the folder the other link points at, and answered OK. Anyone who can push to `claims` can do that to every person of the project., After: no command that writes through the transaction clone writes, reads or removes anything through an entry of `claims` that is not a plain file or a plain folder (mode 100644, 100755 or 040000: a link and a submodule are refused), with the read cache on and off; the refusal is one line that names the entry and says that a person has to remove it from the branch, with a command that works; nothing is pushed., After: the clone fetches no tags (`--no-tags`), also when the person's git config asks for them (`remote.*.tagOpt`, `fetch.*`); one exception: with `integrate --integrated COMMIT`, where a person may name a tag, the later fetch of the base follows git's own rule for tags, as before., An ordinary claims branch behaves as before, and a command takes no longer than before (at most one more git process on a real claims tree of some thousands of files).
- **Tests:** a_linked_state_file_is_not_written_through, a_linked_folder_is_not_written_through, a_submodule_entry_is_refused, the_cache_does_not_bring_a_link_back, no_tag_is_fetched, an_ordinary_branch_is_as_before
- **Verify:** `python3 kit/.uak/tests/test_tx_plain_tree.py`
- **Next step:** line 69 of kit/.uak/bin/lib/tx.sh (`git -C "$TX" checkout -q -b claims refs/uak/claims`)
