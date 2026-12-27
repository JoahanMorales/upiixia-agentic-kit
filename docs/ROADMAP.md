# Roadmap

## Now: v6.6 → v7.0 (from the audit of Nov 2026, `docs/audit-2026-11.md`)

**v6.6 · The defects the audit found (shipped 2026-11-21).** One live task per identity holds for heartbeat, log and checkpoint; the MCP
`uak_cli` cannot run a passed command unseen; the guard treats substitutions inside quotes as code, sees `gh … merge`
with flags and refuses a plain push to claims; the merge lock's renewer dies with its parent; an unapproved task cannot be
recorded INTEGRATED by its owner; temp files and Python subprocesses get names and timeouts.

Left from v6.6: a pre-push hook that reads the real ref (the guard only reads text), `guard` reading `Mode`
case-insensitively, the P2 items of the audit (#9 other Python helpers, #11 identities).

**v6.7 · Everything measurable (shipped 2026-11-21).** A ledger of every command (name, outcome, milliseconds) published with the black box;
`uak metrics`: calls and error rate per command, time per step, review rejections, rework after a reject, reverts and
reopened tasks, human interventions with their reason, work outside the kit (commits on main without a task, and a
`manual` note for "I had to do this by hand"), tokens per task and per step. Each speed number next to an instability
number. `uak autopsy` writes the event report (timeline, top issues, metrics) from claims.
Who did what: every task records the agents that touched it (author, reviewers, who merged) and the model and harness
each one ran, per step. The board explains itself: REVIEW is split into what it is really waiting for (a reviewer,
changes after a reject with the count, CI, a human merge) with the time spent in each, so a card that sits for hours
says why. Clicking a task opens its whole story: every move with its time, agent, model, verdict and reason, the
rejects and what changed after each, CI runs, tokens, drawn as a timeline a human can audit.

**v6.8 · Lighter (shipped 2026-11-22).** Plan: `docs/plans/plan-v68.md` (UAK-127…139) and eight follow-ups the
reviews asked for (UAK-140…147). An install of under 260 files (was 534); CI in 18 jobs per commit (was 121), split by
measured times; `uak smoke --affected`; `status` and `next` on one cached fetch of claims; `Merge-Engine: ci`; the
`Merge-Commit` field; REVIEW sub-states on every surface; the ledger of every command; hooks health in `doctor` and
`wt new`; tokens by message time; the three flaky tests.

Left from v6.8: `Merge-Engine: ci` releases nine files, so it saves few of the merges that wait for a human. A
two-approval variant was built and dropped (UAK-149, 2026-11-22): the libraries it would release are sourced into the
gate's own process, so an approved edit can redefine the gate (an override of `approval_check` landed through a real
merge on a fixture; `state.awk`'s output is eval'd), and a filter of forbidden words cannot close that. Releasing engine
code needs a gate that does not run the code it merges; that is not designed yet. Generated files no longer send a task
to the human (`Generated: PATH = COMMAND`, UAK-148); a whole `integrate` starts about 1,500 git processes, and `heartbeat` 139
(target 20); the dashboard's tokens change only when someone runs `uak tokens --publish`; `autopsy`, `design` and
`pace set` stay "outcome not recorded" in the ledger; `smoke --affected` selects by a text match on command names;
`test_flaky_guard_race` still takes about 21 minutes on Windows (UAK-150 split the file, the longest shard is predicted
158 s under its margin; UAK-151 measured that the lease runs alone take 862 to 1336 s, so no split gets it under half
the bound, and a test now proves its load: 60 jobs, a pool of 4, at least one hog); that proof does not see a case that
stops waiting for its results or swallows a failure; `test_merge_engine_policy` ran 1000 s on Windows against an entry
of 905; `test_merge_renewer_orphan` failed once on a slow Windows runner; the dashboard's reader of PROJECT.md does not strip bullets or backticks as the shell reader does, and treats
a lease of 0 differently; a `|` in free text splits a row of `uak board --md`; `tokens --since 0` can read a transcript
written in the same second; a non-numeric `UAK_RC_SPINS` disables the read cache's give-up; `wt new` prints no notice
when a global `core.hooksPath` names a missing directory; `install.sh` run from a checkout copies Python's
`__pycache__` directories (13 files that pushed a local install from 248 to 261).

**v6.9 · The visual setup, one design, and nothing left running (shipped 2026-11-28).** Plan: `docs/plans/visual-setup.md` (written
2026-11-23, UAK-152 … UAK-162). The contributed wizard and unified dashboard (external PR #2 and its two follow-up
deliveries) come in with their history and are brought to v6.8; then: the wizard acts for the human only when a human
runs it; one server per project that ends by itself, no child that outlives it, an idle page that starts no process;
one design system for the wizard and the dashboard, chosen by the human from three directions, and `design-lint` reads
HTML; a flow of ten screens that covers adoption of an existing repository, the project's rules, the design direction
and deployment; Spanish written from the engine's codes, not its sentences; the install asks "browser or terminal" and
both reach the same place; the dashboard redrawn, still one file with no server. With it ships what plan v6.9 already
landed (generated files at the gate, the split of `test_flaky_guard`).

**v6.13 · The agentic dashboard, and the start of the parallel engine (shipped 2026-12-01).** Plans v6.10 to v6.13
(`docs/plans/v610-*` to `v613-*`; v6.10 to v6.12 were names of plans and were never released). The dashboard: an agent
changes a person's dashboard through validated actions (`uak dash ui`), a person says what they want to see and their own
coding tool proposes the actions with a preview (`uak dash ask`), nine more components, components written as specs, a
countdown, checks and deployment, the join path and a form filled from a document (UAK-163 to 167, 209 to 218). The
engine: tasks that claim regions, rows of tables, the declared footprint (UAK-204 to 210). It also carries six of the
eight tasks of v7.0 (UAK-222, 224, 225, 226, 227, 229).

Later, after v6.9: **`npx upiixia-agentic-kit`**, a second way to install, never a requirement (git clone stays): a
thin launcher with no dependencies and no `postinstall` that carries the installed files and runs `install.sh`, pinned
by version (`@7.0.0`), published from CI on the tag with provenance; on Windows it finds Git Bash or says how to get
it. The name is free on npm (`uak` is taken). Needs the human's npm account and a token as a repository secret.

**v7.0 · Many agents on the same files, without waiting for nothing (shipped 2026-12-15).** The parallel engine, built on what a processor
does. Finer reserves: a constant, a table or one entry of a list is held like a function, and the merge keeps the entries
of two tasks. A task that is handed in holds only what it wrote. A task starts on the work it depends on while that work
waits for its review, and what stands on unmerged work is kept apart until it is safe. Approved tasks are merged
together: one run of CI for all, and the base is the commit that was tested. The plan's check says which tasks will wait,
how long the plan takes at best and what to write instead, so that the agent that plans uses it. It is measured (how wide
the work was, how much of the waiting was for nothing) and proved by one test: many agents, every order, a merge killed
half way, and the result is what one agent after another would have made. Plan: `docs/plans/v70-parallel.md`. Order
decided by the human on 2026-11-30: the engine, then an existing project, then the kit that improves itself.
It ships with the plans that followed it (`docs/plans/v70-*`): the security hardening of the guard, the locks that do not
trust `mkdir`, what real projects hit, and the first verification under Codex (UAK-329, 331, 332). Not in v7.0: UAK-330
(a layer that refuses each rule of the guard under Codex; pull request #288, green in CI, never proved on a real Codex)
and UAK-333 (a short Codex quick start) move to v7.0.1; until then the guard hook fails open under Codex.

**v7.1 · Marathon in a codebase that already exists.** `install --adopt`: reads the stack, the test command and the CI
that are there, writes a short PROJECT.md and a map for a human to trim, takes over no file; tasks imported from the
issues the team already has; a pilot scope (one module's paths) before the whole repo; quality gates that use the
project's own checks. Two modes stay (sprint, marathon): adoption is a way to install marathon, not a third mode.

**v7.2 · Lighter and faster: a project in the least time possible.** Decided by the human on 2026-12-24. It starts by
measuring: the same small app built with the kit and without it, reported as time, defects and tokens. Then the cost of
what an agent reads and runs at every step (rules, skills, hooks, commands, CI minutes) goes down where the measure says
it is spent, with no guarantee of the gates given up; the small follow-ups found while v7.1 was built go here too.

**v7.3 · A kit that improves itself, behind a gate.** Scenario evals (`uak eval`): seeded mini-repos that replay each
failure class of the black boxes against the engine, reported as k of n; mutation tests of the guard and the gates (remove
a rule, a scenario must fail). While agents work: a repeated error in a session brings its lesson into context, and a
correction made twice becomes a candidate check. After an event: `uak improve` clusters the black box, proposes a
lesson, a hint or a rule as a PR, and it is adopted only if the evals pass and a human approves; it never edits the guard
or the gates, and every adoption can be reverted.

**v7.4 · The project's video.** `uak video`: a script built only from the repo's facts, ElevenLabs narration with word
timings, real captures of the app, the terminal and the dashboard, a HyperFrames render with burned captions and a
measured MP4; `/uak-video` runs it end to end. Plan: `docs/plans/video.md` (written 2026-11-10, not published yet).

Waiting: the fork with the TLA+ model of claims, the revert rate in `stats`, WHY.md enforcers and verification skills
(merge when its author finishes).

## Still open from earlier roadmaps

- **Process targets of the claims engine.** v6.0 shipped the redesign below (persistent claims repo, reads without a
  checkout, tip-keyed cache, reused worktree), but the counts did not reach their targets: `next` 93 processes (target
  40), `status` 61 (30), `heartbeat` 139 (20), kept as expected failures in `test_claims_perf`. The reads are in v6.8 (UAK-130); `heartbeat` stays open.
- A harness eval set from black box failures, run per release → v7.3 (`uak eval`; the test of v7.0's engine is its first scenario).
- Token budgets per task (`Token-Budget`, warned by `next`) → v6.7.
- Lessons ranked by how often they were recalled, expiry for stale ones → v7.3.
- A live Windows Cursor session and a live Codex session with the rewritten hooks, drift recorded with `uak bb`.
- Antigravity CLI support (the successor of Gemini CLI) once its hook and config docs settle.
- Cursor token spend, if Cursor publishes a usage API or a local log.
- `uak map`: optional tree-sitter backend, and call edges (not only imports).
- `uak board --watch` in the demo animation.
- Ideas: Linear and Jira ID prefixes with two-way sync (see v7.1's issue import); localized agent-facing texts
  (`UAK_LANG`); `uak loop --parallel` for more test runners.

## Shipped

What each release shipped is in `CHANGELOG.md`; the plans they were built from are in `docs/plans/`.

- **v6.5** (Nov 2026): eight fixes from the black box harvest of 14 repos. **v6.4**: the creativity index for design
  rounds. **v6.3**: a design taste the kit learns and ships. **v6.2**: landing rounds with human picks.
  **v6.1**: what two hackathons taught.
- **v6.0 · The claims transaction without the process storm.** The design this file used to list as "next", built as
  UAK-001 … UAK-008: a persistent claims repo per clone, reads through one `git cat-file --batch` into one awk pass, a
  tip-keyed cache of the parsed state, mutations on a reused worktree, old and new engines proven identical on the
  protocol suites, `hook stop` and `session-start` on the new read path. Why: on Git Bash a process costs 20–50 ms and
  `uak next` started about 200.
- **v5.11**: the kit developed with itself; one config reader, a command registry, result codes and `--json`.
  Porting the engine to Go or Rust was estimated and decided against (`docs/plans/port-go.md`).
- **v5.0**: one round trip per call, `uak wait`, `uak map`, path-anchored memory, `uak tokens`, `uak loop`,
  `handover`, stack presets, the weekly black box harvest, the animated demo.
- v4.3 (MLB autopsy) and v4.2 (Reap autopsy): `docs/blackbox/`. v3.1: `uak stats`, `uak board`, `uak up`, `uak demo`.
