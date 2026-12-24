# v7.1 amend: UAK-482, when in doubt the critique is asked again

A name or an entry with a special character gets main's comparison too.

## UAK-482 · The critic check and the test gate of `done` read the base from the remote's own ref, and a quoted file name no longer makes a critique stale

- **Type:** bug
- **Priority:** P2
- **Estimate:** 2 h
- **Depends on:** UAK-451 (`critic_covers_tip`)
- **Paths:** kit/.uak/bin/lib/done.sh#critic_covers_tip,#test_gate, kit/.uak/tests/test_done_base_ref.py, kit/.uak/tests/timings/test_done_base_ref.txt
- **Reads:** kit/.uak/bin/lib/done.sh#ui_gate,#done_reads, kit/.uak/bin/uak, kit/.uak/bin/lib/backlog.sh
- **Test-First:** yes
- **Acceptance:**
  - what was seen (2026-12-21): on origin/feat/uak-451 (UAK-451, in review), `critic_covers_tip` runs `git merge-base "$1" "origin/$BASE"` and `git … diff --no-renames --name-only "origin/$BASE" "$1"` (done.sh lines 101 and 103 there), and line 109, `case "$nl$files" in *"$nl\""*) continue;; esac`, gives up on the critique when any changed name is one git still quotes, UI file or not, so `done` answers "critic.txt … is about another commit". On main fc09ac6ca `test_gate` reads `range="origin/$BASE...$1"` (done.sh line 108). `origin/main` with no `refs/` is looked up by git as a tag and a local branch before the remote's ref (`git rev-parse` warns "refname is ambiguous" and takes `refs/heads/origin/main`), and `UAK_BASE` names the branch; the remote's name is `$REMOTE` (kit/.uak/bin/uak line 65, `REMOTE=${UAK_REMOTE:-origin}`), not always `origin`. Two other places of done.sh already read `refs/remotes/origin/$BASE^{commit}` (lines 830 and 930)
  - after: both functions read `refs/remotes/$REMOTE/$BASE`; when that ref does not exist they behave as today when `origin/$BASE` does not (the critic check falls back to the plain diff, the test gate says what it says today)
  - after: `critic_covers_tip` lists the changed names with `-z` and compares them whole, so a name with a quote, a backslash, a tab or a non-ASCII letter is one name; a name with a newline, which UI-Paths cannot hold, counts as a change outside the UI paths when no UI path is a prefix of its first line, else the critique is stale as today
  - the test, in a throwaway project with a bare remote: a local branch named `origin/main` that points at an old commit changes neither answer; a commit after the critique that adds `docs/no"te.md` and `docs/ñ.md` keeps the critique; a commit that changes a UI file whose name holds a space still makes it stale; with `UAK_REMOTE=team` (the remote renamed) both functions read `refs/remotes/team/main`
  - what must not change: test_critic_after_base_merge.py (UAK-451) and test_v510.py pass unchanged; the other twenty `origin/$BASE` of done.sh are not this task's (listed under "Not planned")
  - (amend 2026-12-23, after the second review) when in doubt, main's answer. A changed name counts as outside the UI paths only when the whole comparison says so AND, if the name or the UI-Paths value holds a character that the parser of Paths treats specially (a comma, `#`, `{`, `}`, a backquote, a backslash, a tab, a parenthesis, `*` before the end, `?`), main's comparison of both sides through that parser says so too. The joined runs of entries go away. So `docs/a,src/b.md` under a plain `src/` is stale, as on main: a critique asked again is the cheap mistake, a stale one kept is not. What this task still gives: a name with a quote, a non-ASCII letter or a blank, outside the UI paths, keeps the critique. No row of the two reviews that main calls stale is kept, and no ordinary value (`src/`, `app/, components/`, `web/src/**`, `apps/web/app/[id]/`) loses a critique that main keeps
- **Tests:** a_local_branch_named_like_the_remote_changes_nothing, a_quoted_name_outside_the_ui_keeps_the_critique, a_ui_name_with_a_space_still_invalidates_it, the_remote_is_the_configured_one
- **Verify:** `python3 kit/.uak/tests/test_done_base_ref.py && python3 kit/.uak/tests/test_critic_after_base_merge.py && python3 kit/.uak/tests/test_v510.py`
- **Next step:** the line `range="origin/$BASE...$1"` of `test_gate` in kit/.uak/bin/lib/done.sh (108), then the `names=` line of `critic_covers_tip`
