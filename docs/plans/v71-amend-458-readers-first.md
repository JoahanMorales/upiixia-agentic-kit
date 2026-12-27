# v7.1 amend: UAK-458, the readers first

Why: a sweep on 2026-12-25 ran today's kit against a record that says `~/REST`: `red` from the main checkout ran in the main checkout and said nothing, a second claim of the same worktree was accepted, and `done` from the main checkout failed. Each worktree and each person runs its own version of the kit, so a writer in the same release as the readers breaks the ones that have not updated. This release teaches every reader both forms; the writers follow one release later (v7.2).

## UAK-458 · Every reader of a task's worktree path takes a path written from the home folder

- **Type:** bug
- **Priority:** P2
- **Estimate:** 2 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/lib/core.sh#new:wt_path_field,#field,#fv,#sv, kit/.uak/bin/lib/status.sh#digest_waiting, kit/.uak/docs/WHY.md#new:row:UAK-458, kit/.uak/tests/test_worktree_path_home.py, kit/.uak/tests/timings/test_worktree_path_home.txt
- **Reads:** kit/.uak/bin/red, kit/.uak/bin/start, kit/.uak/bin/brief, kit/.uak/bin/wt, kit/.uak/bin/uak-coordination
- **Test-First:** yes
- **Acceptance:**
  - What was seen: `Worktree:` is an absolute path in every record, and 13 functions and three scripts read it; in a public project that shows each person's home folder. Nothing can write a shorter form while a reader takes `~/REST` as it is.
  - After: `wt_path_field` turns `~/REST` into this machine's path only when that folder exists here, and else leaves it as it is written (another person's folder is never shown as one of mine); `field`, `fv` and `sv` call it for the key `Worktree` alone; the awk of `digest_waiting` compares the same way. An absolute path, `-`, an empty value and any other key come back byte for byte as before.
  - After: with a record that says `~/REST` for a worktree that exists here, `red`, `brief`, `heartbeat`, `done` from the main checkout and from the worktree, a handover and a second claim of the same worktree (refused) do what they do with the absolute path. HOME unset, `/`, a link, or with blanks and accents does no harm.
  - Nothing is written in the new form in this release, and WHY.md says why.
  - `status` and `next` take no measurable extra time.
- **Tests:** every_reader_takes_a_home_path, another_persons_folder_stays_as_written, absolute_records_are_unchanged, nothing_writes_the_new_form
- **Verify:** `python3 kit/.uak/tests/test_worktree_path_home.py`
- **Next step:** a new `wt_path_field` in kit/.uak/bin/lib/core.sh, then `field`
