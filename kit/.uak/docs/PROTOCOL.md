# Protocol: state, leases, reviews, merges

## Source of truth: the `claims` branch
| Path | Content |
|---|---|
| `tasks/ID.md`, `claims/ID.md` | The durable record, and the live reservation (CLAIMED/BLOCKED/REVIEW) |
| `worklog/WL-*.md` | A 6-line live summary (Done, Decision, Why, Failing, Commands, Next) plus an append-only history |
| `inbox/log.md` | All agent messages, append-only |
| `backlog/TASKS.md`, `backlog/OWNERS.md` | Tasks and owners published with `uak plan` |
| `STATE.md`, `DECISIONS.md` | A bounded snapshot (60 lines or fewer), and decisions and receipts |
| `reviews/`, `roles/reviewers/` | Per-SHA approvals and reviewer roles |
| `queue/`, `deadlines/`, `meta/` | Merge queue and lock, deadline receipts, config, counters and sessions |

Every change is a commit pushed fast-forward. On contention, uak fetches, rebases, **re-validates every gate** and retries. Losing a race on one task never blocks a different task.

## Leases and continuity
- A claim lasts `Lease-Seconds` (sprint 2700, marathon 14400). In REVIEW it lasts `Review-Lease-Seconds` (4× by default), because reviews and humans are slow.
- An expired lease becomes `REQUIRES_RECOVERY`. The claim and summary are kept, never deleted. To recover, read the summary and pass its `Read-token`: proof that you read it.
- Running out of tokens: `/uak-handoff`, then `uak release ID`. The next `claim` reuses the same worklog and its exact `Next`.
- Budget: `Events-Per-Session` events. At `Checkpoint-Percent`, `CHECKPOINT NOW` blocks new claims until you checkpoint.

## Decisions and deadlines
| Situation | Mechanism |
|---|---|
| Backlog not approved | After 10 min, only P0 can start, and only with `Autonomy: yes`. |
| Reversible product question | `uak decision ID --option "TEXT" --why "TEXT" --reversible yes --authorized yes --class routine` (`--class` routine\|money\|accounts\|publish\|scope). After 15 min an authorized routine option is applied and logged. |
| Money, accounts, publishing, scope | Never by timeout. The task stays BLOCKED; take another task. |
| Freeze (`Freeze-Epoch`) | New claims and merges only for `Freeze-Allowed: yes`. |

Deadlines run when any agent calls `next` or `status` (or cron or a GitHub Action calls `uak tick`). With nobody online, no deadline fires.

## Review and merge
1. `done` records the task tip and asks the least-loaded active agent for a review.
2. The reviewer runs Verify in a temp worktree, then `review --sha <current HEAD>`. A new push invalidates the approval.
3. `merge` (sprint, `Auto-Merge: yes`) takes a leased lock and re-checks everything against the **current** base:
   - the approved SHA;
   - the diff stays inside `Paths`;
   - no shared or CI files without an owner;
   - the secret scan;
   - `smoke` and Verify, with no tracked file modified.
     With `Merge-Smoke: affected` in PROJECT.md the smoke gets only the test files that name a changed file or changed themselves; a change under `.uak/bin` (the engine) or to `test_hack.py` runs them all. The record says `Smoke: affected N of M test files`. Default `full`; CI runs every test.
     `Smoke-Jobs: N` in .uak/PROJECT.md (or `smoke --package-only --jobs N`; `auto` = CPUs minus one, at most 4) runs the test files in N parallel shards balanced by the CI timings, each with its own TMPDIR and HOME; any failing shard fails the smoke and prints its last 40 lines. Default 1 (serial).

   Then it pushes base and claims atomically. If anything fails, the task goes to the human queue (`digest`) and the agent moves on.
4. Human merges: `done ID --pr URL --evidence "human merge" --integrated COMMIT`, verified by ancestry or a rebuilt tree hash, so squash and rebase merges work.
5. In marathon, agents only pre-review. Humans merge through branch protection and CI.

<!-- uak-region:begin ahead -->
## Starting ahead (UAK-227)
- A task whose dependency is handed in (REVIEW) and not merged can start now: `bash .uak/bin/wt new ID` makes its branch from the dependency's handed-in commit (its `Task-Tip`, read from the dependency's branch on the remote), and the claim records `Ahead-On: DEP`, `Ahead-Commit: SHA` and `Task-Base: SHA`. `uak status --task ID` says it first (`Starts on: …`). A dependency only CLAIMED, BLOCKED or AVAILABLE is refused as before: its work is not finished. Two dependencies in REVIEW at once are refused (one at a time). Why: on 2026-11-30 tasks waited 89 hours in all for dependencies that were only in review; a handed-in task is approved far more often than not, and a guess that is right costs nothing.
- What stands on unmerged work stays apart: `done` is refused while any dependency is not INTEGRATED (`uak wait DEP --for integrated`), then until the tip holds the commit that merged it (`git fetch origin && git merge --no-edit origin/BASE`, a merge, never a rewrite). At that hand-in `Task-Base` becomes that commit, the PR's diff is the task's own change, and `Ahead-Result: paid …` records the outcome. The hand-in and `uak review --start` name the dependency's commits on the branch as reviewed as the dependency and not under this review. The merge gate merges nothing whose dependency is not INTEGRATED, whatever the order of approval, a `Depends on` added after the hand-in included.
- A wrong guess is handled: a new hand-in of the dependency at another commit (new commits after a reject) sets `Ahead-Take: SHA` on every task standing on it and sends its owner one message with the merge to run; `uak next` repeats it until the worktree holds it, and the next heartbeat records it (`Ahead-Commit`, `Ahead-Redos`, a worklog line). A dependency released or cancelled moves those tasks to BLOCKED with `Ahead-Lost` (who, when, why) and one `blocker` message: nothing of them is handed in before it is INTEGRATED; a cancelled one never is, and its human decides.
- Depth: a task may stand on a handed-in task whose own dependencies are handed in and not merged only up to `Ahead-Depth: N` in PROJECT.md (1 when absent, 0 = nobody starts ahead). With `done` waiting for every dependency, such a chain arises only when a `Depends on` is added to a task already handed in (a change to the backlog on the base); the bound keeps it from growing.
<!-- uak-region:end ahead -->
<!-- uak-region:begin train -->
## The merge train (UAK-228)
- `uak merge ID` takes the merge lock as before, then every other task that is approved and waiting joins one candidate with ID: in REVIEW, its current tip approved, its dependencies INTEGRATED, and allowed today (as the identity that queued it, or as the merging identity after `Merge-Adopt-Seconds`). Order: the queue's (Queued, or the approval's time for a task nobody queued), then the ID; a task that depends on another of the train waits for the next candidate. At most `Merge-Train-Max: N` tasks (PROJECT.md, default 8; `1` is the merge one task at a time, as before). Alone, a task is merged exactly as before (same lines, record and three pushes). A task that was reviewed or queued but does not join is told why, one line each: `TRAIN: ID left out of this candidate: REASON` (an approval for an older tip, a reject, an approval by its own author, a dependency on a task not yet INTEGRATED, the cap).
- The candidate is the base with each task merged in turn, each checked on the commit before it as a single merge is checked (approved commit, scope, regions, rows and entries joined and proved, secrets, generated files). A task that fails a check leaves it: to the human queue with its reason (`MERGE_HUMAN`), or out of this candidate when it only waits; the others go on and the lock stays with the train.
- Tested once. `Merge-Engine: human` (default): the project's smoke once and the Verify of each task, on the candidate's exact commit (a job that failed and is run again alone runs twice, and the `TRAIN:` line says so). `Merge-Engine: ci`: the same, then the candidate is pushed to its own branch `uak-train/BASE-SHA12` and the forge's runs of that commit are its test (the required checks, read as for a PR's tip); the train is recorded on claims (`queue/train.md`, State TESTING) and the lock let go while they run; any later `uak merge` reads the runs and goes on (`TRAIN: goes on with candidate …`), or starts again when the base moved or a task of it changed (`TRAIN: starts again: …`). A task approved meanwhile waits for the next candidate. The workflow must run on pushes to `uak-train/**`. The base's required status checks are met by the candidate's own runs: a check belongs to a commit, and the base is moved to that same commit, already up to date with the base. A rule that requires a pull request (or an approving review on the forge) is not met by a push: the identity that runs `uak merge` must be allowed to push the base directly (no such rule, or a bypass the human grants it); the review is the approval on claims of each task's exact tip. The forge's answer is read as it is: a job that failed while its run is still in progress waits until the run is complete (the forge runs nothing again before), and the failed jobs are run again only when the forge says it started them (`Rerun: yes`); a refusal is said with the forge's words and nobody is blamed. A candidate that can never pass does not hold the queue: when the answer is final (no check run of the commit matches a required check and everything else is complete, a failed commit status, no checks to require) it is dropped at once; with no final answer for `Merge-Train-Wait-Seconds` (PROJECT.md, default 10800, 3 h, counted from the push of the candidate or from its re-run) it is dropped too. Its tasks go to the human queue with the reason (`MERGE_HUMAN`), its branch and `queue/train.md` are removed, and the next `uak merge` starts clean. A candidate whose branch no longer holds the commit that was tested, or a task of it that changed while it was tested, is dropped and built again. The kit's own workflow runs its whole matrix there, and the push of main to that same commit runs no test job again (tier `tested`, naming the run that passed it).
- Landing: the base is moved to the tested commit itself (never a new merge of it) and every task of it is recorded INTEGRATED in ONE atomic push of base and claims (the train's branch is deleted in that push). A merge killed at any point leaves both as they were or fully moved; the next `uak merge` takes back its own lock and says it starts again.
- Red: a job that fails is run again alone, once per candidate, with no change; green then, it is recorded in claims `meta/unstable.md` (time, candidate, job, tasks), the merge prints how many times each job is recorded there, and it blames nobody (on the forge: `gh run rerun ID --failed`, once). Red again: locally the culprit is found by halves over the candidate's own commits (the first half alone, then the half that holds the failure: at most ceil(log2 N) more tests), the tasks before it land, it is sent back to its owner (`MERGE_RETURNED`, queue `RETURNED`, a `request` with the job and the lines that failed), and the tasks after it are built again without it. On the forge a red candidate lands nothing and its first half alone is the next candidate (queue/train.md State SPLIT; the merging task is in it only when it is in that half), down to the one task that fails, which is sent back. A RETURNED task joins a train again when its owner runs `uak merge ID`.
- A conflict names the other task: `CONFLICT ID: two tasks changed the same lines: FILE: ID (being merged) and OTHER (in BASE since SHA | earlier in this candidate)`, read from the gate's `Merge ID reviewed by` commits (or a forge merge of a task's branch) on the base side since the merge base; the owner of ID gets it as a `request`.
<!-- uak-region:end train -->
## Merged outside uak
- A human merged the PR on GitHub and the owner agent is offline: any agent runs `uak integrate ID`. It needs a valid approval for the merged SHA and proof that the SHA is in the remote base. For a squash merge, pass `--integrated COMMIT`. Without an approval only the human who merged records it (`UAK_HUMAN=NAME UAK_AGENT= bash .uak/bin/uak integrate ID`), and over a standing reject with `--reason TEXT`.
- Work that reached the base outside the gate (a squash merge, a PR merged after more commits than the approved SHA, a branch carrying base merges, equal content from another commit, or a task never claimed whose `feat/<id>` branch was merged): `uak integrate ID` also records it when the task's own diff is on the base. Its own diff is its commits the base does not have, base merges dropped; every file they touched must read on the base as the branch tip has it (never the whole tree hash). The record says `Integrated-Outside: yes` and `Approval: REVIEWER@SHA` or `none`; `uak stats` and `dash` count those apart from gated merges, dependents unblock and the claim is released. A CLAIMED task is recorded by its owner or a human; a task in REVIEW or not yet claimed by any identity. `uak merge` is unchanged.
- Generated files that every task touches (permission matrices, OpenAPI dumps, snapshots) get one owner in `OWNERS.md`. Other tasks regenerate them after `git merge --no-edit origin/main` instead of hand-merging.
- New test files outside a task's `Paths`: list the test dirs in `Additive-Paths` (PROJECT.md). New files there pass the scope gate; edits to existing files still need a reservation.

## Offline
If the remote is unreachable, `status` and `next` print `NO REMOTE`. No claim is created offline. Keep a local checkpoint and reconcile when the remote returns. Clock drift over 60 s (from the GitHub Date header) prints `CLOCK_SKEW`.
