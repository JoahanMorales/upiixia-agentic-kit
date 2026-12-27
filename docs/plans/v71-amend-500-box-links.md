# v7.1 amend: UAK-500, the black box and the token rows write to their branch only

Why: follow-up of UAK-443, found by its reviewer (2026-12-24): a link on the branch made `bb` and `tokens --publish` write outside their folder.

## UAK-500 · bb and tokens --publish write to the branch claims-box only, whatever links the branch holds

- **Type:** bug
- **Priority:** P0
- **Estimate:** 2 h
- **Depends on:** UAK-443, UAK-457
- **Paths:** kit/.uak/bin/lib/box.sh, kit/.uak/bin/bb, kit/.uak/bin/tokens, kit/.uak/tests/test_box_branch_links.py, kit/.uak/tests/timings/test_box_branch_links.txt
- **Reads:** kit/.uak/bin/lib/tx.sh, kit/.uak/tests/test_tokens_pause_said.py, kit/.uak/tests/test_box_branch_writers.py
- **Test-First:** yes
- **Acceptance:**
  - What was seen: `bb` (add, flush) and `tokens --publish` check the branch out into a temporary folder and write their file there. With a link in the place of `blackbox`, `metrics`, `tokens` or of one file, put there by anyone who can push to the branch, the kit writes over a person's own file; with `tokens` linked it also says "published" and nothing was.
  - After: the branch is not checked out. The one old file is read from Git's objects and the commit is made without a working folder, so no link of the branch exists on the disk. A folder that is not a plain folder, or a file that is not a plain file (a link, a submodule, a file in the place of a folder), is refused with one line that names it and says to remove it from that branch; nothing is written anywhere; `bb flush --quiet` stays silent, and the lines wait.
  - The honest case publishes the same files, modes, author and message as before.
  - `tokens --publish` twice in one minute pushes nothing the second time and says so, keeping its first words "published to".
  - No line of an existing test changes.
- **Tests:** nothing_is_written_through_a_link, no_other_entry_is_taken_for_a_folder_or_a_file, an_honest_branch_gets_what_it_got, published_is_said_of_a_push_only
- **Verify:** `python3 kit/.uak/tests/test_box_branch_links.py`
- **Next step:** `publish` in kit/.uak/bin/bb and `publish_rows` in kit/.uak/bin/tokens; patches and notes are with the maintainer
