# v7.1 amend: UAK-497, the way out for an AI trailer line

Why: the follow-up was created with the Paths of UAK-467; the repair is written, and this is what it covers.

## UAK-497 · The way out for an AI trailer line keeps every tree as it is, merges included

- **Type:** bug
- **Priority:** P0
- **Estimate:** 3 h
- **Depends on:** UAK-467
- **Paths:** kit/.uak/bin/lib/trailers.sh#TRAILERS_AWK, kit/.uak/bin/lib/trailers.sh#trailers_pre_push, kit/.uak/tests/test_trailers_way_out.py, kit/.uak/tests/timings/test_trailers_way_out.txt, kit/.uak/tests/test_commit_msg_trailers.py#the_refusal_needs_no_force_push, kit/.uak/tests/test_trailers_author_identity.py#a_line_and_an_identity_are_both_answered
- **Test-First:** yes
- **Acceptance:**
  - What was seen (2026-12-24, main and v7.1 train 5): when a pushed message holds a line that names an AI tool, pre-push prints `git rebase -i BASE`. On a branch with a merge commit, a person who follows it loses in silence an edit made by hand inside the merge: the test runs that command and the trees differ. `trailers_pre_push` is the only place that prints it.
  - After: The printed command changes only messages: `git filter-branch --msg-filter` over `HEAD --not --remotes`, with each commit named by its id and each line by its number, so no text of a message is in the command. A trailer folded over several lines goes whole. The first 20 lines are shown, but the command covers all of them.
  - After: A refused line together with a tool as author or committer is one command (`--env-filter` and `--msg-filter`), no longer two steps with new ids between them.
  - After: When the last commit is the only one with a line: `git commit --amend --only`, with its own message less the line. It does nothing on another commit, and what is staged stays staged.
  - After: A check follows: `git diff OLD HEAD` prints nothing. After filter-branch the old commits stay at `refs/before-OLD`; after an amend only the reflog has the old one.
  - After: A commit that a remote-tracking branch holds is not touched. For a line in one of those the text says to leave it there: the CI step prints its way out, a new branch and a new pull request, with no force-push (rule 7 of AGENTS.md).
  - Three lines of two existing tests pin the old advice and change with it: the one of `the_refusal_needs_no_force_push` that expects `git rebase -i BASE`, and the two of `a_line_and_an_identity_are_both_answered` that expect the reword step after the filter-branch. No other line of an existing test changes.
- **Tests:** test_trailers_way_out.py: a merge with an edit by hand, many commits with one more on the remote, the last commit alone, a line with an identity
- **Verify:** `python3 kit/.uak/tests/test_trailers_way_out.py`
- **Next step:** `trailers_pre_push` in kit/.uak/bin/lib/trailers.sh
