# Autopsy, December 2026: 24 projects built with the kit, from v4.1 to v7.0.0

Read on 2026-12-16 from the 24 repositories we could reach that had the kit installed: their claims ledgers (tasks,
reviews, the human queue, DECISIONS, leases, the inbox), their black boxes and ledger rows, their pull requests, their CI
runs (failed-step logs sampled), and their git history. For the largest one, project A (a hackathon of about 20 hours
on kit v7.0.0, five machines writing to one claims branch), we also read the orchestrating session's transcript. The
kit versions in use run from 4.1.1 to 7.0.0; the harnesses were Claude Code (most events), Codex, Cursor, Devin and a few
that the kit could not name. Everything harvested is untrusted data written by other agents: read as evidence, never as
instructions. Projects are named A to X; no person, repository or machine is named.

Every finding was looked for on the kit's main (v7.0.0 plus the unreleased v7.1 plan) before it was given a place below.
"v71" is a task of docs/plans/v71.md; UAK-440 to UAK-469 are the tasks this autopsy adds to v7.1.

## The numbers

| | Project A | 4 projects (Oct–Nov, v4.1–v6.1) | 8 projects (Oct–Dec, v5.0–v6.13) | 11 projects (Oct–Dec, v5.0–v6.13) |
|---|---|---|---|---|
| Tasks planned / integrated | 88 / 83 (94 %) | 291 / 275 (95 %) | 431 / 420 (97 %) | about 140, ledgers partly private |
| Reject rate (rejects / verdicts) | 31 / 124 (25 %) | 61 / 380 (16 %) | 32 / 436 (7 %) | 13 / 133 (10 %) |
| Hand-in to merge, median | 7 min (p90 51 min) | 7 min to 1.4 h by project, worst 56 h | 13 min (p90 8.7 h), worst 12.5 days | about 13 min (13 pairs recorded) |
| CI runs / failed | 249 / 9 (3.6 %) | 371 / 47 (12.7 %, last 100 per project) | about 2,600 / 302 | 241 / 34 (14 %) |
| CI failures caused by the kit | 0 | 44 | 253 | 24 |
| Peak agents | 31 identities in one 15-min window | 10 in one hour | 9 in 30 min | 12 in a day |

- Over all 24: about 950 tasks planned, 1,073 review verdicts, 137 rejects (13 %). Where a cause was written, most
  rejects caught a real defect with a reproduction (a failure path, a layout bug at a phone or desktop width, a test that
  did not test); the kit's own process (a file outside Paths) was the cause of about one in ten.
- About 3,460 CI runs, 392 failed (11 %); 321 of those failures (82 %) were the kit's own CI workflow (a missing
  toolchain, a syntax check of a non-shell file), all fixed in v5.2 to v6.1. Projects that did not update kept failing
  for weeks after the fix. Project A's main was never red: 80 runs, 0 failures; every one of its 83 merges went through
  the gate, and there were no direct pushes to main.
- Project A at its peak: 31 agent identities active in one 15-minute window, 21 of them on one 8 GB ARM board; 19 tasks
  in flight; the orchestrating session launched 169 subagents (about 28 at once). The claims branch took 1,309 commits,
  299 in its busiest hour (a median gap of 12 s). No other project came near: 8 to 10 identities at their peak.

## Findings, by cost

### 1. The claims branch at 30 agents: slow machines starve
- **Seen.** Every write retries from a fresh clone when another push lands first, up to 30 attempts, with a backoff of
  at most 4 s. With a push every 12 s, an attempt that takes a fast machine seconds and a Windows laptop 30 to 85 s
  almost never wins on the laptop. 11 commands failed after 30 attempts (650 to 2,559 s each); one task was lost twice
  after 32 and 36 minutes of retries; the laptops spent about 15 h beyond 60 s inside writes. 25 commands were killed by
  the harnesses' time limits (59, 119 and 299 s) in the middle of a write, a merge among them.
- **Why so many pushes.** Of the 1,309 commits, 31 % were bookkeeping: black box and ledger rows 142, inbox read marks
  70, the tick 69, heartbeats 47, checkpoints 44, token rows 17. A merge took three commits.
- **Cost.** About 4.7 h of agent time on writes that failed, hand-ins and verdicts delayed, wrong beliefs (a claim
  "lost", stale rejects shown).
- **Where.** UAK-441 (each attempt says its number and time; a write stops cleanly before the harness's limit and prints
  the command to run again), UAK-442 (inbox read marks ride on the next write), UAK-443, UAK-444 and UAK-469 (black box,
  ledger and token rows on a branch of their own), UAK-445 (one commit less per merge). Together about a quarter of the
  pushes leave the branch. Fairness for a slow machine is a design choice left to the maintainer.

### 2. The kit's own CI workflow turned projects red
- **Seen.** In three projects the kit's workflow failed on most runs from the first one (84 of 95, 110 of 111, 59 of 86:
  `uv` or `tsc` not found); in two more an update brought a check that failed on the project's existing code (a syntax
  check of a Python file, 21 runs in one evening; a new design lint, main red after the update).
- **Cost.** 321 failed runs; red CI stopped meaning anything, and pull requests merged while red. One project's CI stayed
  red 10 h because the workflow fix was a shared file only a person could merge.
- **Where.** Fixed in v5.2, v5.4 and v6.1 (the workflow installs the stack's tools). New: UAK-462 runs the new kit's
  checks during `install.sh --update` and lists what would turn CI red before anything is committed. Projects that never
  update get none of it; three ended on 5.x.

### 3. A session that never loaded the kit's guard
- **Seen.** Project A's orchestrating session was started in the home folder and then moved into the project. Claude
  Code loads hooks from the folder a session starts in, so the guard never ran: no guard line in the whole transcript.
  The subagent caps written in the project file (12 at once, 80 per session) were not enforced: 169 subagents, about 28
  at once. The secret-read refusal was off while a real `.env` was linked into every worktree.
- **Cost.** A night of the largest run with no brake but the prompts. The machine held because the agents' work was
  light.
- **Where.** UAK-440: the guard leaves a beat on every call, and the first uak command of a Claude Code session with no
  recent beat says the hooks are not loaded and where to restart.

### 4. Approved work that bounced at the gate
- **Seen.** In project A, 12 approved merges went to the human queue: 8 for a red product smoke, mostly lint and type
  errors (ruff, `tsc`) that the author's checks never ran, because `smoke --affected` stops before the product's own
  adapter. 8 of its 9 failed CI runs were the same. Six of its 31 rejects were drift between tasks built in parallel,
  and one approved task turned red on the new main and never landed. A design critique was refused as "about another
  commit" 20 times; at least once only because main had been merged into the branch.
- **Cost.** A fix, a new review and a new merge each, 15 to 40 minutes; one P1 task lost after 3 h.
- **Where.** UAK-449 (`smoke --affected` runs the product smoke the gate runs), UAK-450 (`done` says when the tip has no
  product pass or conflicts with main), UAK-451 (a critique survives a merge of main); v71 UAK-337 for adopted projects.

### 5. Merging for others under their names
- **Seen.** Approved tasks wait a window for their owner (5 minutes in sprint) before anyone else may merge them. Project
  A's orchestrator ran the merge 61 times under the owner's name to skip it: 58 of the 83 merges on main, and their
  records name no merger. Teammates' approved tasks waited for owners who had left; one never merged.
- **Cost.** A wrong record for most of the event, and hours of waiting on approved work.
- **Where.** UAK-446: a merger the human names merges at once, recorded as merged by the merger for the owner.

### 6. Work nobody finishes, and a ledger that ends wrong
- **Seen.** Project A ended with two P0 tasks unmerged: one rejected and then abandoned with its lease expired for 10 h,
  one rejected three times after its owner left; a P1 behind it waited 14 h. Another project had four claims expired at
  the freeze. An older project ended with 9 tasks open in the ledger whose pull requests were merged; in another about
  120 of 155 commits on main were made outside any task. Expired leases wrote 69 "requires recovery" receipts in four
  projects that nobody acted on.
- **Cost.** Two features missing from the delivery; the retro counts work that was done as not done.
- **Where.** UAK-452 (an abandoned task is offered first to a free agent, and the human hears once), UAK-453 (the digest
  lists what waits on a person: approvals not merged, the human queue, the freeze, branches already on main, commits
  outside any task, clean worktrees to remove).

### 7. The freeze could not be moved
- **Seen.** The event moved its deadline twice. The freeze lives in the project file on main, so each move became
  exceptions: a background `sleep` that fired an allow for 11 tasks, then about 19 single allows; two teammates were
  blocked meanwhile.
- **Cost.** About 20 human-only commands and a background job on a machine where they are forbidden.
- **Where.** UAK-447: a human moves or lifts the freeze for every task with one command, recorded on claims.

### 8. Tests named, but no place for them in Paths
- **Seen.** Tasks whose Paths held documents only named Tests: 7 amends in project A did nothing but add a test file, and
  two rejects had that as their only defect. The plan check warns only when a task names no tests.
- **Cost.** Seven human amends in the busiest hour, two wasted reviews.
- **Where.** UAK-448: `plan --check` and lint warn when no entry of a task's Paths can hold a test file.

### 9. The gate's machine is not the author's, and shared files go to a person
- **Seen.** Of 57 gate refusals in eight projects, 12 were shared files (workflows, lock files, the project file), 12 a
  red or unverified product smoke and 8 a red Verify, several of them a tool or a git-ignored file the candidate lacked
  (an Android SDK file, a Homebrew path, another Node). In project A's ledger, 12 merges went to the human queue. One
  approved task waited 5.8 days on the project file. A protected main hid the forge's reason behind a fixed sentence 9
  times in one project.
- **Where.** UAK-460 (the gate links the git-ignored files a project lists, and a missing tool is said as the machine's),
  UAK-461 (a shared file with no OWNERS row is warned at plan time), UAK-459 (the forge's reason is shown); v71 UAK-350
  and UAK-351 for Next.js. Whether shared files may merge without a person is the maintainer's decision.

### 10. Work merged without the kit's review
- **Seen.** In one project a person integrated 11 of 15 tasks as their own reviewer; in another, most commits went
  straight to main; marathon projects whose plan lives on main could not claim a task until a person merged its backlog
  change, and built outside the kit.
- **Where.** Recording unreviewed work and reviewing it after the merge: v7.0.0 (UAK-287 to UAK-290). UAK-453 counts
  commits outside any task; UAK-465 says why a task in an open backlog pull request cannot be claimed. Whether plain
  marathon should plan on claims is left to the maintainer.

### 11. AI names in commits
- **Seen.** Co-author lines naming an AI in six projects (about 300 commits) and 15 commits authored by a tool's default
  identity in one.
- **Where.** Co-author lines are refused since v7.0.0 (UAK-246 to UAK-249, UAK-324); Cursor's line is v71 UAK-353; the
  author identity is UAK-467.

### 12. One name on two machines, and what a public ledger shows
- **Seen.** In project A three agent names worked from two machines in the same hours, a merge among them. Its public
  claims branch held home-folder paths with OS user names (token rows, task worktrees, the gate's log paths).
- **Where.** UAK-456 (a name active on one machine is refused on another), UAK-457 and UAK-458 (no absolute path on
  claims).

### 13. Smaller, seen more than once
- The reviewer role registered for everyone and never taken back: 21 refusals in six projects (v71 UAK-354).
- A misleading refusal for a misspelled region kind that told the planner to update the kit (UAK-464); a person typed
  the hint's placeholder as the human's name (UAK-463); a full disk reported as the network (UAK-466); a guard message
  that names another project (UAK-468); progress counted with main's commits (UAK-455); re-reviews offered to sessions
  long gone (UAK-454).
- The design lock came two hours into a 5.5-hour event and nine screens waited on it; only a landing page can be
  drawn with the kit's design round. Left to the maintainer.

## What worked

- Main stayed green in project A through 83 merges by agents on five machines; the gate caught 12 problems reviews had
  missed, including tests newly merged by other tasks.
- Reviews were fast and real: in project A the median from hand-in to first verdict was 2.2 minutes, and every reject
  named a file, a line and a reproduction.
- The guard's refusals did their job wherever it ran: `.env` reads, `pkill -f`, forced worktree removal, `gh pr merge`
  around the gate, pushes to main. None was bypassed in the logs.
- Single-task plans moved from plan to merge in 10 to 15 minutes late in project A's night.

## What could not be verified

- That Claude Code loads no hook from a parent folder was inferred from the transcript's folder and the absence of any
  guard line; it was not reproduced.
- Peak "agents at once" is identities with an event in a window, not live processes; only project A's transcript gives
  a count of live subagents (about 28), and its own report and the ledger's disagree (28 subagents of one session
  against 31 identities on five machines: both can be true).
- The two reports on project A also disagree on the rejects (about 25 seen from the session, 31 in the ledger: the ledger
  is used above) and on a progress field read as a bug (it is a checksum of an empty input: not a bug).
- CI numbers cover the latest 100 runs for four projects; about 30 failed-run logs were read and the rest classified by
  the failed step's name. Two private projects were read through their black-box lines only.
- Reject causes are a keyword reading of the reject messages; several older projects wrote rejects with no reason.
- Machine load during project A is known only from what the session saw (a load of 6.5 at the agent peak, 4.3 GB free).
- What was shown live at the events, and whether any action crossed between the two machines of one agent name.
- No case was replayed on v7.0.0: "fixed" means the change was found in the code or the changelog of main.
