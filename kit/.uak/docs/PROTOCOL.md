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
<!-- uak-region:begin who -->
## An agent that starts other agents: harness and model (UAK-232)
- An agent that starts other agents passes each child its own harness and model on every command: `UAK_HARNESS=NAME UAK_MODEL=NAME bash .uak/bin/uak ...`. The names come from the one that starts the child: its own record of what it launched (the harness it ran the child in, the model it chose for it). Do not count on the worktree: the harness's session hook saves them only when the harness itself starts the session (it reads the model from what the harness sends it); run by hand it saves the model never and the harness only if it detects one. An agent started by another agent often has no such hook. Without the names the kit records `unknown` on every event and the dashboard shows the agent as "not recorded", so the policy of which model does which work cannot be measured.
- A command that writes an event and finds no harness or no model prints one line on stderr, once per task and identity, naming what is missing (and, when a value was given with characters not allowed, that it was not accepted) and the two ways to give it: the variables on the command (always works), or the harness's own session hook (only when the harness starts the session). The events that print it: claim, heartbeat, checkpoint, done, review with a verdict, merge. It refuses nothing, and it is silent when both are known and for a person who runs under their own name (`UAK_HUMAN` = the identity). The "once" is a file `uak-told-TASK-AGENT` in the worktree's git dir: not pushed, so a fresh clone says it once more; where that file cannot be written (read-only git dir) the line may repeat on every event, with no error and no failure.
<!-- uak-region:end who -->
## Merged outside uak
- A human merged the PR on GitHub and the owner agent is offline: any agent runs `uak integrate ID`. It needs a valid approval for the merged SHA and proof that the SHA is in the remote base. For a squash merge, pass `--integrated COMMIT`. Without an approval only the human who merged records it (`UAK_HUMAN=NAME UAK_AGENT= bash .uak/bin/uak integrate ID`), and over a standing reject with `--reason TEXT`.
- Work that reached the base outside the gate (a squash merge, a PR merged after more commits than the approved SHA, a branch carrying base merges, equal content from another commit, or a task never claimed whose `feat/<id>` branch was merged): `uak integrate ID` also records it when the task's own diff is on the base. Its own diff is its commits the base does not have, base merges dropped; every file they touched must read on the base as the branch tip has it (never the whole tree hash). The record says `Integrated-Outside: yes` and `Approval: REVIEWER@SHA` or `none`; `uak stats` and `dash` count those apart from gated merges, dependents unblock and the claim is released. A CLAIMED task is recorded by its owner or a human; a task in REVIEW or not yet claimed by any identity. `uak merge` is unchanged.
- Generated files that every task touches (permission matrices, OpenAPI dumps, snapshots) get one owner in `OWNERS.md`. Other tasks regenerate them after `git merge --no-edit origin/main` instead of hand-merging.
- New test files outside a task's `Paths`: list the test dirs in `Additive-Paths` (PROJECT.md). New files there pass the scope gate; edits to existing files still need a reservation.

## Offline
If the remote is unreachable, `status` and `next` print `NO REMOTE`. No claim is created offline. Keep a local checkpoint and reconcile when the remote returns. Clock drift over 60 s (from the GitHub Date header) prints `CLOCK_SKEW`.
