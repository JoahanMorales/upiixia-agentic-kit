# Changelog

## v7.0.0 · 2026-12-15 · The parallel engine

Many agents can now work on the same files without waiting for nothing, and the guard that watches them reads a command the way the shell does. The first six tasks of the engine (UAK-222, 224, 225, 226, 227, 229) were in v6.13.0; this release adds the rest of it (UAK-223, 228) and everything built after, 104 tasks in all (counted from the pull request titles merged since `v6.13.0`; `uak status` on 2026-12-15 reports 293 tasks integrated in the project's history).

**What is not in this release.** UAK-330 and UAK-333, the last two tasks of `docs/plans/v70-final.md`, move to v7.0.1. UAK-330 (pull request #288) is written and green in CI but was never proved on a real Codex, so it is not merged. The consequence for Codex is stated here once: under Codex the guard hook still fails open (if the hook errors or times out, the command runs), no `.codex/rules` file is shipped, and the project must be trusted with each hook approved before any hook runs. Codex does not get the same protection as Claude Code in this release. What is verified under Codex and is on main: that the files the kit installs load (UAK-329), one task done end to end by Codex as author and as reviewer, step `e2e` passed on a Mac (UAK-331), and how a Codex session is recorded and measured (UAK-332).

### Two tasks in one file, and approved tasks merged together

- **Entries of a list are held by their key (UAK-223).** `PATH#NAME:item:KEY` holds one entry of a list, tuple, set, array or mapping that a constant is, and `PATH#NAME:new:item:KEY` one entry a task adds. Two tasks that hold different entries do not overlap, and at the merge the entries of both are placed in the list as the base has it, each once; the gate proves the result before it writes it. A join of entries refuses a list whose kind changed on the base (UAK-231).
- **The merge train (UAK-228).** With `Merge-Engine: ci`, `uak merge` takes every approved task that is waiting, builds one candidate, and the forge tests it once; the base moves only to a commit that was tested. When the candidate is red, the gate finds the task that breaks it, lands the others and sends that one back with the lines that failed. A task the gate cannot merge alone still goes to the human queue with its reason. `uak merge ID --wait` waits for the forge's runs and then lands or answers (UAK-274). The first tasks that rode the train are two tests (UAK-238, 239).
- **A free agent is offered work that can start now (UAK-233).** `uak next` offers a task that can start on a dependency that is in review, with the command and the cost in one line (it is redone if the dependency changes).
- **Regions read more of what a person writes.** A region name with an accent is read as a region (UAK-234), one that holds a character nobody can see is refused (UAK-241), an amend does not give back a region another task took (UAK-240), and every reader of a live reserve has a test that can fail (UAK-236). The amend's check is held by a case whose other task was itself narrowed (UAK-285).
- **Cheaper to run.** A push that changes only documents runs the checks and not the matrix (UAK-273); when the forge tests the candidate whole, the gate's local smoke runs only what the change touches (UAK-281); the owners check of a plan reads each path once (UAK-319); `uak lint` stays linear on a large backlog (UAK-268).

### The person at the gate, and the work around it

- **`uak land ID --reason TEXT` (UAK-276).** A person merges an approved pull request whose required checks are green and records it, in one command, from the main checkout. It is refused to an agent. The human queue names `land` where it would work (UAK-277).
- **`uak extend ID --add ENTRY --why TEXT` (UAK-278).** The owner of a claimed task adds one region, row or file to its `Paths` when it is free, instead of stopping for an amend; the person is told, and `Extend-Max` bounds it.
- **`uak brief ID [--for review]` (UAK-280).** What an agent that takes a task over, or reviews it, needs, from what the kit already records.
- **Work merged without a review is recorded as that (UAK-287, 288, 289, 290, 260, 294).** A person who records work nobody approved is recorded as that, not as its reviewer; a reviewer agent reviews it after the merge, is offered it by `uak next` and may be asked for it by name; the count is shown where a person looks; `integrate` and `PROTOCOL.md` say the same about work merged outside the gate.
- **Smaller changes to the flow.** `wt review ID` makes and removes the review checkout (UAK-270); a task worktree keeps its agent's harness and model, and "No identity" says the fix (UAK-275); an event with no harness or model is said once (UAK-232); `uak up` closes the windows of finished tasks and says how many are alive (UAK-312); the reviewer and `done` see what the author added (UAK-279); two reasons of the gate say the way out (UAK-261); the refused first push of the install says who pushes it (UAK-265).

### The guard reads what the shell reads

- **No AI named in commits and pull requests (UAK-246, 247, 248, 249, 295, 324).** Claude Code is told not to name itself; git refuses a commit or a push that names an AI as co-author; the guard refuses a commit message or a pull request body that does, including the forms the shell would join (`g''h pr c\reate` on macOS); CI checks the commits and the pull request text; an agent cannot keep an AI line.
- **One reading of the command words (UAK-322, 325, 326, 327).** The guard reads the commit and the pull request command as the shell does, and one reading serves every refusal. Every form that sets `UAK_HUMAN`, `UAK_KEEP_AI_LINE`, `UAK_DIRECT_MAIN` or the clock is read, and an agent cannot turn the kit's git hooks off for one command or for the clone.
- **Secrets (UAK-251, 252, 283, 303).** The prompt scan stops calling code and placeholders a password; the three secret readers agree and an example env file is not a secret; a password said in a sentence is held back, together with the secrets that have a fixed shape and were never looked for. The rules that guess (`NAME_KEY=`, JSON passwords, quoted words) were left out on purpose. A held-back prompt shows the four characters only where the harness keeps them out of the transcript (UAK-303).
- **Text from outside goes through one cleaner (UAK-313, 320, 323, 328).** One shell cleaner and one Python cleaner serve every text the kit shows from an untrusted source, and the lint asks for it; lessons, metrics, the dashboard's data, gate reasons and the merge engine's other messages use it.
- **Smaller.** Hints offer what a person runs (UAK-299); a person's failed publish says the hooks wait a day, and the black box holds back an address with a password (UAK-301); the kit's own commits pass through the commit-msg hook (UAK-305).

### Locks, first values and refusals that name the way on

- **Locks that do not trust `mkdir`.** On Ubuntu 26.04 the Rust coreutils `mkdir` can succeed for two processes at once. There is one lock for the kit that does not rest on it, and the subagent lock uses it (UAK-291); the read cache's locks and temporary folders hold (UAK-292); the last two `mkdir` claims go and the lint keeps new ones out (UAK-293); two launchers never hold the subagent lock at once (UAK-282), and a lock left by a launcher that died is taken again (UAK-284).
- **Every `local` has a first value (UAK-306, 307, 308, 309),** one test sources every library under `set -u`, and the lint keeps it so.
- **Refusals say what they refused (UAK-263, 264, 262).** A wrong command or flag points at what exists; three refusals name what they refused and the way on; `tokens --publish` tells no claims branch from could not reach.
- **Speed of the first commands (UAK-253, 302, 304, 314).** `uak next` and `status` do not stop on macOS; `uak next --json` works with the flag after the command; the "Not offered ahead" line has a bound; the first `uak next` of the day never waits on a silent server and a bad cache cannot break it.

### What real projects hit

From the black boxes of 19 public repositories and two projects of the maintainer's, read on 2026-12-03 (`docs/plans/v70-stability.md`).

- **Tests and stacks.** Swift tests count as tests and a failed build is not a red (UAK-256); `FooTest.swift`, `FooSpec.swift` and `FooTest.java` are test files (UAK-297), and so are `APITest.swift`, `UITest.kt` and `DBTest.java`, with `uak loop` protecting what `done` protects (UAK-318); `smoke` leaves out a kit test whose helper is not installed (UAK-267); the design steps run on Python 3.8 and 3.9 (UAK-266); the widths of the screenshots come from `PROJECT.md` (UAK-257).
- **Setup and update.** `uak clock` refuses a time zone it cannot resolve and the setup page accepts the zone the clock asks for (UAK-250, 296); the installer names the file a link points to and never hangs on a pipe (UAK-298); an update names the kit files a project changed before it replaces them (UAK-259); `uak skill remove` takes a skill out and keeps it out (UAK-269); `doctor` names what a project lacks (UAK-255); `uak next` says what the machine lacks (UAK-258); a venue's network is said to be the network (UAK-271).
- **Less asking, less noise.** Research and reading do not ask at every step (UAK-254); a lesson planted by hand cannot flood every `uak next` (UAK-300); a long lesson says its length (UAK-253).

### The dashboard

- A pull request is a forge URL or a number, and two pages and one request tell the truth (UAK-235, 237); the sentences of the dashboard card are true in the same tab (UAK-242); the offer ahead appears in `uak --json next` and `integrate`'s note is in the singular (UAK-243); the "needs a human" card shows the way-out command on its own line and copies that (UAK-317); the page test presses only what a person can see (UAK-286); the open task is kept when the drawer is closed and reopened at once (carries pull request #170).

### Codex, as far as it is verified

- The Codex files the kit installs are valid for today's Codex, and `python3 scripts/codex_proof.py STEP` on a Codex computer proves they load (UAK-329).
- Codex works as an author and as a reviewer of a real task, through claims, review and the gate, and it is measured (UAK-331).
- A Codex session is recorded as Codex with its model, and its spend reaches tokens, pace and the dashboard without the agent doing anything (UAK-332).
- Not in this release, see the top of this section: the rules layer, the block on a failing hook, and the short Codex quick start (UAK-330, UAK-333).

### The gate, CI and the tests

- **Generated `known-files.txt` (UAK-311, 272).** A pull request never carries it: the gate writes it into every merge, and CI says in one line when it is stale and how to fix it.
- **Tests that failed by chance or by load.** The layout case (UAK-230), a test of the lessons (UAK-244), two tests tidied after their reviews (UAK-245), the Windows tests that timed out and failed other people's pull requests (UAK-321), two slow files back under the bound of a re-run (UAK-315), and the truth table of UAK-260 under the re-run bound on macOS and Windows (UAK-316).
- **CI.** A pull request no longer waits for macOS and `main` runs it; the Windows shard cap goes from 20 to 22.
- **Documents.** `PROTOCOL.md`, `AGENTS.md` and `WHY.md` say what v7.0 does (UAK-310).
- **Release files.** `docs/media/banner.png`, `docs/media/demo.svg` and `docs/EVIDENCE.md` (the count of test files) are made again for this version.

## v6.13.0 · 2026-12-01 · The agentic dashboard, and the start of the parallel engine

Versions 6.10 to 6.12 were names of plans and were never released: everything built since v6.9.0 is in this release.
It also carries the first six tasks of the v7.0 parallel engine (UAK-222, 224, 225, 226, 227, 229); v7.0 itself is
announced when the engine is complete (UAK-223 and UAK-228 are not in this version).

### The agentic dashboard

- **An agent changes a person's dashboard, and only through validated actions (UAK-217).** `uak dash ui` takes a closed
  set of actions (place, remove, size, move, accent, hide, show, title) on the person's own arrangement, prints what the
  person sees as JSON (`--state`), and takes the last change back (`--undo`). Each action is recorded with who made it
  and when (the last 20), and the summary shows the last change in one line with the command that undoes it. It never
  touches the team's layout, `PROJECT.md`, the claims or a task.
- **A person says what they want to see (UAK-218).** `uak dash ask "SENTENCE"` hands the sentence to the person's own
  coding tool (Claude Code, headless, no tools, 60 s, 256 KiB of output). The answer is data: it must be one JSON object
  with `actions` and a component `spec`, and one fault refuses all of it. The command shows a preview of what would
  change and what a new component draws with the project's data, and applies it only after the person confirms (or
  passes `--yes`). The browser setup has the same field, and the plain dashboard page shows the command.
- **The rule behind both: the browser grants no authority; the person applies exactly what they were shown.** The
  wizard routes for `ask` pass the same token and origin checks as the others, the sentence is at most 300 characters,
  and the apply step re-checks under a lock. `kit/.uak/docs/SECURITY.md` lists what each command can and cannot do.
- **Components the person arranges (UAK-166, 167, 211, 212, 216).** Nine more components in the catalogue: review
  queue, my agents, what unblocks what, event clock, last integrations, recent messages, cost per task, checks and
  deployment (UAK-166). A component can be a small JSON spec managed with `uak dash widget`, drawn with the page's
  marks in three sizes, and every component takes a look: an accent from a closed list and parts that can be hidden
  (UAK-167). A Countdown to the deadline, and `uak clock --write` records the start and the deadline (UAK-211). Checks
  and Deployment read what the forge and the deployed address say, with bounds on time and on the answers (UAK-212,
  215). An empty component says what is missing and the command that fixes it, the Countdown keeps the focus when it
  ticks, and pictures use the room that hidden parts leave (UAK-216).
- **Joining a project and starting from a document (UAK-163, 164).** A person who clones a project that already has the
  kit sees three screens (The team, Your machine, Start), in the browser and in `uak start`, and Needs you is per
  person (UAK-163). The Plan screen takes a dropped or pasted `.md` or `.txt` file; the person's coding tool proposes
  the idea's fields, each with the sentence it came from, and nothing is saved until the person says so
  (`uak start --from FILE` does the same in the terminal) (UAK-164).

### Two tasks in one file: the parallel engine so far

- **Regions (UAK-204, 209, 210, 222).** A task can claim `PATH#NAME`, a function, a class or a method, or a block
  between `uak-region:begin` and `uak-region:end`, so two tasks work in one file when they hold different parts
  (UAK-204). A row of a Markdown table is a region too, `PATH#row:KEY`, and the merge gate joins two tasks that changed
  different rows instead of sending them to a person (UAK-209, 210). A constant or a table at the top of a file is held
  like a function: Python `NAME = ...`, JavaScript `const`, `let`, `var`, shell `NAME=...`; a name given a value twice is
  refused with the lines of each (UAK-222).
- **Declared reads and honest claims (UAK-206, 207, 208).** `uak plan --check` warns about files a task names and its
  `Paths` lack (UAK-206). `Reads:` says what a task depends on and does not change; `uak done` shows a `READ-CHANGED`
  line and the diff when another task changed it, and nothing is refused (UAK-207). A refused claim is recorded, a
  verdict records what CI said, and `uak metrics --trend` gives waiting hours per week and the files most waited for
  (UAK-208).
- **The plan says who will wait (UAK-224).** `uak plan FILE --check` prints, for every two tasks that hold the same file
  or region and are not ordered, a `WAIT` line, the `Paths` entry to write instead (`FIX`), the hours the plan takes, the
  longest chain and the widest point. `UAK_PLAN_AGENTS=N` adds the hours with N agents, and `/uak-plan` tells the agent
  to read them and rewrite `Paths`.
- **A handed-in task holds only what it wrote (UAK-226).** At `uak done` the reserve of a task shrinks to the files and
  regions its branch changed; the rest is free for another claim, `uak next` and `uak wait --for free` read the same
  reserve, and a refused claim says what the holder changed so far and which `Paths` entry would not wait. After a
  reject the task takes back what is free and is told what it lost.
- **A task starts on a dependency that is in review (UAK-227).** `wt new` makes the branch from the dependency's
  handed-in commit instead of refusing with `dependency-in-review`. The task cannot be handed in until the dependency is
  integrated and the commit that merged it is in the branch; the merge gate merges nothing whose dependency is not
  integrated. A dependency that is rejected, released or cancelled tells the tasks standing on it.
- **`uak metrics` says how parallel the work was (UAK-225).** Hours a task waited for a path that another task held (and
  how many of those nobody tried to claim), hours waited for a dependency that was handed in and not yet integrated,
  the share of waits where the two merged changes touched no line in common, the most tasks built at once, hours of
  work per hour of the clock, and the share of tasks that hold regions. A number that cannot be told is `null` in
  `--json` and "not known" in text.
- **A test of the promise (UAK-229).** `test_parallel_serial.py` runs twelve tasks whose `Paths` meet in every way the
  kit allows, claimed, built, reviewed and merged by several identities at once in an order drawn from a seed, with a
  claim, a hand-in and a merge killed half way. After each run every task is integrated once or refused with a reason,
  and the files are what merging the same tasks one after another gives.

### Fixes and the gate

- **Generated pages at the gate (UAK-213, 219, 220).** A generated page under `.uak/bin/lib/` lands when the gate proves
  it matches its parts (UAK-213); the guard refuses a generator that is a symbolic link, a file named like a flag or a
  local file named like the interpreter (UAK-219); a comment no longer keeps `dash.py` with a person at the gate
  (UAK-220).
- **Tests that failed by chance (UAK-205, 214, 221).** The test of the generated pages finds the split commit by its
  hash and says so when the history is missing (UAK-205). A clean-up signal sent to a process that already ended is not
  an error, and the setup server leaves no record of children after it ends (UAK-214). Two tests that failed now and then
  on Windows are fixed, one of them in the hook, which left a push running after a killed flush (UAK-221).
- **CI.** The limit is 25 jobs per commit, with up to 16 Windows shards (the human decided on 2026-12-01: 13 shards were
  full at 1444 to 1445 s each against 1440 s).
- **Release files.** `make_media.py --dash` opens UAK-217 on the dashboard shot; `docs/media/demo.svg` is recorded again
  (it still said uak 6.8.0); `docs/EVIDENCE.md` counts 180 test files.

## v6.9.0 · 2026-11-28 · The visual setup

What landed after the contribution below (UAK-152), by task:

- **The wizard and its guard (UAK-153, 156, 192, 196).** The wizard acts for the human only when a human runs it, and the
  guard reads what a command mentions (UAK-153). It is one process per project that ends by itself, leaves no child or
  port, and an open page starts no process (UAK-156). Kills check the process start time, so the wizard never kills a
  process it did not start; the guard knows the new routes and files (UAK-196, UAK-188). Where the wizard showed a
  command to copy, it has a button that runs it (UAK-192).
- **The wizard's screens (UAK-158, 159, 161).** One design system for the wizard and the dashboard, and
  `design-lint` reads HTML (UAK-158). Ten screens with one job each, a line of nodes for the steps, and coverage of
  what the kit does today (UAK-159). The install ends by asking "browser or terminal" and both reach the same place
  (UAK-161).
- **Spanish (UAK-160).** The wizard's Spanish is written by the page from the engine's codes, not translated from the
  engine's sentences; the install question is in Spanish too.
- **The dashboard (UAK-162, 165, 194, 198).** Redrawn in the chosen direction (UAK-162). The summary is made
  of components the viewer arranges (move, hide, add), and Share (UAK-165). The Share card can be saved on a phone
  (UAK-194). On a wide monitor the page scales up from 1432 px (x1.34 at 1920 px, x1.79 at 2560 px); the cap is reached
  near 2578 px and the extra columns start near 2900 px (UAK-198).
- **The tutorial video and the README (UAK-199, 202).** The 74-second video is redrawn on the dark theme with drawn
  screens of the setup page and the dashboard, and its four agents are Asumi, Fer, Noemí and José; the poster and captions in English and Spanish are regenerated with it
  (`docs/video/`, `npm run render`). The README is rewritten in plain words and its images come from the same drawing
  (UAK-202).
- **Install and start (UAK-154, 155, 157, 185, 186, 193).** A newer kit blocks a published project only on a major
  version (UAK-154). `done --pr none` is tested under every review mode and the generated smoke does not trust file
  names (UAK-155). The hook's background start cannot hang or pile up, and it survives its own files being wrong
  (UAK-157, 185). The merge reads the review mode from the base (UAK-186). An install never copies Python's bytecode
  (UAK-193).
- **Tests and CI (UAK-148, 150, 151, 168, 187, 189, 190, 191, 195, 197).** A generated file does not send a task to the
  human (UAK-148). `test_flaky_guard` is two files and the lint says when a file is too long (UAK-150, 151). Pull
  requests wait for CI in two tiers (UAK-168). A test's seconds live in its own file (UAK-187). CI has a browser
  (Chromium), and a case that did not run says so (UAK-195). The intermittent cases are listed in one place,
  `test_ci_flaky.py`, with a timing rule for slow runners (UAK-197, 191, 189, 190). UAK-149 was cancelled after review.
- **Faster work (UAK-200, 201, 203).** `dash.html` and `setup.html` are generated from 59 parts in `pages/` by
  `scripts/gen_pages.py`, so two tasks can change one page without holding the whole file (UAK-200).
  `uak metrics --trend` compares the last seven days with the seven before; a reject carries a cause from a fixed
  list, and `claim` and `wt new` print the lessons tied to the task's paths (UAK-201). When a branch and the base
  conflict only in files declared `Generated:`, the merge gate regenerates them in its own clone instead of sending
  the task to the human (UAK-203).
- **Not in this version.** The three-screen join (UAK-163), filling the form from a pasted or dropped file (UAK-164),
  more dashboard components (UAK-166) and a component described in words (UAK-167) are planned and not built.
- **Release files.** `make_media.py --fallback` takes `--out DIR` and no longer writes into `docs/media/` by default;
  `docs/EVIDENCE.md` says the OpenAI x Kavak entry was named AXIA.

### The visual setup, as contributed (UAK-152)

The terminal-only setup was hard to follow. Now the terminal starts a local page and stays in the background;
installing, the next step, planning and progress happen in the browser. The CLI path is unchanged.
Guide: [docs/DASHBOARD.md](docs/DASHBOARD.md).

Contributed by DylanMCDS (external PR #52, 201 commits: the setup wizard, the unified dashboard, the hook's background
session start, `done --pr none`, `deploy` for plain Python, the product smoke from the start, 28 new test files). It is
merged onto v6.8.0 with its history (UAK-152; it supersedes PR #2, whose commits it contains). What changed in the merge:

- CI stays as on main (macOS on pull requests) and grows from 18 to 19 jobs per commit: the wizard's tests add about 2,100 Windows seconds, which need a tenth Windows shard (accepted by the human, 2026-11-23); the contributed light CI (macOS excluded on pull
  requests, its lint rule and `test_ci_light.py`, `test_ci_once.py`) is not taken; the lint gains the check that the
  workflow lists `workflow_dispatch`.
- `install.sh` keeps `--with-tests` and the pruning of the kit's tests and skill library by known hash; it never runs
  `rm -rf .uak/tests`. The tutorial video, poster and captions stay in the kit's `.uak/media/` and are not copied into
  a project: the wizard serves them from the kit's checkout, and shows a link to the video on GitHub when they are absent.
- `/uak-plan` keeps the design lock and the landing task for every event, short ones too, and takes the cap of tasks by
  hours x people / 1.5.
- The hook starts `uak next` and the inbox in the background and still prints the "claims as of N s ago" line;
  `next` is reviewer-aware and keeps the budget, preflight and age notes; the dashboard keeps the REVIEW sub-states
  and the single lease rule and gains the profiles, the offline mode and `Live-URL`.
- The contributed task IDs that collided with IDs of this repository are renumbered (UAK-090, the light CI, is dropped
  with its code); the UI-001 ... UI-024 numbers are unchanged:

  | Was | Now | What |
  |---|---|---|
  | UAK-009 | UAK-170 | the hooks test waits for its background publish |
  | UAK-010 | UAK-171 | install.sh leaves `.uak/INSTALLING` until its last step succeeds |
  | UAK-011 | UAK-172 | an external skill never leaves a Claude-only install with a partial `.agents/skills` |
  | UAK-012 | UAK-173 | test fixtures get their own `HOME` and `GIT_CONFIG_GLOBAL` |
  | UAK-013 | UAK-174 | session start never waits for the network |
  | UAK-038 | UAK-175 | `next` as a reviewer still offers the review waiting |
  | UAK-067 | UAK-176 | the CI runs once per SHA (the lint rule is not taken) |
  | UAK-068 | UAK-177 | session start's process count |
  | UAK-069 | UAK-178 | a reviewer is never offered implementation work |
  | UAK-091 | UAK-179 | a newer kit release never blocks a working project; the kit clone is recorded |
  | UAK-092 | UAK-180 | a project without GitHub can finish a task (`done --pr none`) |
  | UAK-093 | UAK-181 | the product smoke exists from the start and boots the app |
  | UAK-094 | UAK-182 | engine messages and caches that misled agents |
  | UAK-095 | UAK-183 | deploy for a plain Python web app |
  | UAK-096 | UAK-184 | small events get small plans |

- **The team step leads a beginner through the first run (UI-024).** Claude Code's trust question is explained before
  it is asked: it starts on "No, exit", so press ↓ until "Yes, proceed" and then Enter; the English "Ignoring …
  permissions.allow entries" warning before it is expected. Setup reads only whether Claude Code already trusts the
  folder, from Claude Code's own config, and never changes it: a ✓ or ✗ (or "could not read") beside each Claude Code
  command, with **Check again**. Launch commands appear only once the reviewer is registered (the ready line points
  there too). A running check keeps the last result on screen, dimmed, instead of emptying it; the check stops after
  45 s (a stalled HTTP transfer after 10 s) and keeps the old result with a plain error; the dashboard and the team
  step keep answering during a check instead of "An operation is running". A blocked reason is said once; the wizard
  rail no longer numbers a second 1-5 and hides after install; "Set up my project" is above the fold; buttons waiting
  for an operation say what they wait for; a planning run that broke a rule reads "Finished with problems" with one
  undo instruction and its command; a note says who runs what when two or more people share the project. Evidence:
  QA rounds of 2026-11-14 (A-F6, A-F7, A-F11, A-F15, A-F16, A-F19, B-10, D-1, D-3, D-6, D-7, D-9, D-10).

- **The dashboard tells the truth and is accessible (UI-023).** A task waiting on a dependency that is not integrated
  is its own "Waiting on dependencies" bucket, never available (nor suggested to claim); an approved review has an
  "approved" badge; only the human queue counts as "Needs a human", and a merge waiting there is setup's next step
  first, in a plain translated sentence with no absolute path. Past the freeze setup says frozen everywhere, also
  before the dashboard was opened and when only `.uak/PROJECT.md` has the freeze. Offline, the dashboard falls back to
  the last claims this clone read, marked stale with their age. Row labels are singular; muted text is 4.5:1 or more
  in light and dark; task-ID and small buttons are 24 px; the view tabs are ARIA tabs with arrow keys, wrap at 390 px
  and carry their count as a separate word; every view has a heading (and an h1 when embedded); the online dot is grey
  at 0; an offer to everyone reads "todos"; the Advanced next step is a card. Evidence: QA rounds of 2026-11-14 (A-F9;
  B-06, B-07, B-08, B-12, B-13, B-15; D WCAG 1.4.3, 2.5.3, 2.5.8, 1.3.1, tabs, 390 tab strip, green dot at 0).

- **Forms say what is wrong next to the field, and the page speaks plain Spanish all the way (UI-021, absorbs UI-022).**
  A refused or empty field (project folder, name, schedule, idea) shows its reason under it with `aria-invalid` and
  `aria-describedby` and takes the focus; the forms use the page's own translated messages instead of the browser's
  bubbles. A made-up time zone (`Mars/Base`) is refused (zoneinfo, or the IANA areas where Python has no zone
  database) and the zone list starts with the browser's zone; the schedule confirmation gives dates in the order they
  happen; a relative folder asks for the full path; the schedule fields no longer overlap and "Save the idea" has its
  gap. Every refusal of setup and of the planning module, the readiness hints, the freeze lines and the claim states
  have Spanish; a failed network Git is one plain sentence with the advice that fits (address, sign-in, connection,
  timeout) and Git's words under Technical details; the beginner view has a glossary; the header's controls have one
  visible label each; the plan cards say "Tests first"; the planner writes titles, criteria and test names in the
  idea's language. Evidence: QA rounds of 2026-11-14 (D top 1, 2, 7, 9 and other findings; A-F10, F13, F14, F20;
  B-11).

- **Branches and publishing never leave a dead end (UI-020).** Inspect warns and Install or Repair stop when the folder
  has commits and is not on `main` (a clone of a remote whose default branch is `claims` landed on `claims` and the kit
  was installed there), with the exact command (`git switch main`, or `git branch -m master main` when there is no
  `main`); the page says when the remote's default branch is `claims` and how to change it on GitHub (Settings,
  General, Default branch). The way out of unrelated history adds a second command, `git push origin main`, for a
  folder with its own commits; publish refusals carry their exact command and read in Spanish; "the command below" is
  only said when there is one; a quote mark in the project path no longer blocks the way out. Evidence: Dylan's live
  run (GitHub's default branch became `claims`) and QA round B of 2026-11-14 (B-01, B-03, B-09, B-16).

- **Coming back to a project restores where you were (UI-019).** A restart on an installed project opens on its furthest
  real step from local Git (the team step for an approved plan), finished Prepare steps fold into a done line, an
  approved plan is never offered again, the readiness check runs by itself once per inspect, re-picking keeps the last
  check (10 min), a reload keeps the tab and drafts, the name is remembered per project in `.git/uak-setup/human.json`
  and the team step asks for it inline (`/api/team` 400s now say `need`), and a closed setup shows one translated
  banner and backs off instead of polling forever. Evidence: Dylan's live run and QA rounds of 2026-11-14.

- **The setup page says what it is doing (UI-018).** Every request shows a busy label and spinner inside its button and a
  result line next to it ("Checked at 21:04 · nothing changed · 2 things to do"); a blocked button shows not-allowed
  and its reason instead of the wait cursor, and a click on it opens a dismissible notice with **Go there**; the page
  points to its own control (Publish, your name, the schedule, the plan) for the gate's next step; polling no longer
  hides Preferences or Repair, and the app-link row lays out cleanly at 390 px. Evidence: Dylan's real run.

The visual setup
- **`bash install.sh --wizard [PROJECT] [--no-open]`** (UI-001): a page on 127.0.0.1 (random port, session token in
  the URL fragment, Host/Origin/token checks, a JSON body limit) walks five steps: Welcome, Your project, Your workflow
  (Hackathon = sprint, Product = marathon, coding tools, solo), Review & install, Get ready. Nothing is written before
  Install. "Check what's next" runs `uak start`; the workspace has Configuration and Dashboard, in Spanish or English,
  light, dark or auto. Without Python 3.8+ it says so; `install.sh --mode …` never starts a server.
- **Beginner and Advanced** (UI-002): a view kept in the browser only, never a permission, mode or gate. Beginner shows
  one step from the readiness gate, why it matters and what is done, re-checks every minute and on tab focus
  (Configuration too), and opens progress when ready. Only the exact `bash .uak/bin/wt new ID` gets a Copy button.
- **"Your app"** (UI-002): a `Live-URL:` key in `.uak/PROJECT.md`, absolute https without credentials, editable in
  Configuration and shown as a link; a malformed value is treated as absent.
- **Plan in the page** (UI-004): "What are you building?" saves IDEA.md (overwrite needs confirmation); "Create the
  plan" runs Claude Code or Codex headless with a fixed argv and constant prompt; the server checks that only
  `.uak/TASKS.md` and `.uak/OWNERS.md` changed (HEAD, index with flags, Git config, hooks, every file) and runs
  `uak lint` itself. "Approve and publish" needs the typed folder name and a digest of the four reviewed files, commits
  exactly those (with `Backlog-Approved: yes`) and pushes the verified SHA to main. Gemini and Cursor say why they
  cannot plan headless.
- **Start your team** (UI-006): after Ready, "Register NAME-r" registers the reviewer from the page (the third human
  act: main checkout only, claims read before and after, self-grant and retired identities refused in plain words),
  and one Copy command per agent: Claude Code claims the task and opens in its worktree with its first prompt; Codex
  reviews as NAME-r with `$uak-review`. Commands are built only from server values and start with `UAK_HUMAN=`.
- **The journey stays visible** (UI-007): Install → Prepare → Plan → Start the team → Follow progress, each marked
  where it happens, the current one highlighted; a finished step moves focus to the next. Spanish covers the readiness
  check's lines and the Advanced dashboard; the notice under the dashboard title no longer repeats it. The typed
  approval says what to type, and Prepare warns when another person's Git/GitHub identity would sign the commits.
- **The welcome screen offers the demo video** (UI-017): "Watch the 75-second demo" plays the video UI-016 ships in
  `.uak/media/`, in the page, with captions in the page's language (English or Spanish). It never autoplays (`preload`
  none) and is hidden when the files are missing. The server serves four fixed names from its own kit (never a path
  from the request), with the Host check, `nosniff`, `Cross-Origin-Resource-Policy: same-origin` and byte ranges so the
  browser can seek. Test: `test_setup_tutorial.py`.
- **A reviewer is never offered implementation work** (UAK-178): `UAK_AGENT=luis-r uak next` offered HACK-001 to claim
  to the registered reviewer identity (test round 2026-11-13, r3 P3-6). A registered, not retired reviewer now sees
  its reviews, or "Nothing to review right now" with `uak wait --for message`; any other identity sees what it saw
  before. Test: `test_next_reviewer.py`.

Tests and docs
- **The hooks test waits for its background publish** (UAK-170): `test_tokens_coverage` returned while
  `tokens --publish` still ran inside the fixture's worktree, and Windows refused to remove it (WinError 32). The wait
  needs this machine's new totals on claims and reports a recorded publish failure first. The engine is unchanged.
- **Journey tests and docs** (UI-003): `test_dashboard_journey.py`; `docs/DASHBOARD.md`; the spec with the test behind
  each guarantee in `docs/specs/dashboard-onboarding/spec.md`.

## v6.8.0 · 2026-11-22 · Lighter

v6.7 made everything measurable, and the measurements said where the kit was heavy: 534 files in an install, 121 CI
jobs per commit, a claims fetch on every `status`, a full smoke before every push, 38 merges that waited for a human.
Thirteen planned tasks (UAK-127 … UAK-139) and eight follow-ups the reviews asked for (UAK-140 … UAK-147), each
test-first and reviewed by an agent that was not its author. The reviews rejected eleven of the twenty-one at least once with a
reproduction: a green status that would have merged engine code with no required check, two processes that both owned
the read-cache lock, a `smoke --affected` that skipped a test it needed, a cap that returned the wrong merge commit, a
`doctor --fix` that took a team's husky hooks out of use, a lock that spun a CPU for a minute.

Lighter
- **An install is under 260 files, not 534** (UAK-127): the kit's own tests stay in the kit (`install.sh --with-tests` brings
  them), external skills come with `uak skill add`, and `known-files.txt` still tells a kit file from a team file.
- **CI runs 18 jobs per commit, not 121** (UAK-128, UAK-141, UAK-144): Windows runs in shards computed from measured
  times, one run per commit, a new push to a PR cancels the old run, an empty shard fails, and the lint refuses a test
  file with no measured time on either platform.
- **`uak smoke --affected`** (UAK-129): runs the tests that name the commands and libraries a change touches, never
  fewer than three files, the full suite when the change touches the engine's core.
- **`status` and `next` reuse a claims fetch** (UAK-130, UAK-142): for `Read-Cache: N` seconds (20 by default), they say
  "claims as of N s ago", `--fresh` forces a fetch, and `status` prints "= unchanged since …" unless `--full`. The
  cache's lock is taken over atomically: 0 moments with two owners in 9,300 contended acquisitions, against 255 before.
- **One `git log` for the whole board** (UAK-140): `find_merge_commit` reads the base's history once, with no cap.
- **The budget warning never makes `status` wait** (UAK-133, UAK-143): the token scan of a task runs in the background;
  with 800 transcripts and a cold cache `status` takes 0.37 s instead of 7.69 s.

New
- **`Merge-Engine: ci`** (UAK-131): an optional policy, read from the base branch, that lets the gate merge an approved
  change to the engine when the forge's required checks are green on the exact SHA. It releases only files that are
  not loaded into the gate's own process (nine today); every shell library, `bin/uak`, the workflows, the hooks and
  PROJECT.md still go to a human. The default, `human`, is unchanged.
- **`Merge-Commit` on every integrated task** (UAK-132): the commit that brought it to the base, checked against the
  task's branch and name.
- **REVIEW sub-states everywhere** (UAK-134, UAK-145, UAK-147): `uak board`, `uak --json status` (`review_substate`,
  `review_substate_since`, `review_round`) and the dashboard show what `status` shows, and all four agree on when a
  review is over its lease, from one rule: `UAK_LEASE_SECONDS`, else `Lease-Seconds` of the base's PROJECT.md, else
  1800; `Review-Lease-Seconds`, else four times the lease.
- **The ledger times every command** (UAK-136): the 18 standalone scripts record their name, exit code and
  milliseconds too, and a command killed by a signal is recorded as such.
- **`uak autopsy` classes its errors** (UAK-137) and **`uak demo` records the model and harness** (UAK-139).

Fixed
- **Hooks in existing repos** (UAK-135, UAK-146): `doctor` checks the pre-push hook as it checks pre-commit, fails on a
  `core.hooksPath` that names a missing directory, and `--fix` restores the kit's hooks without touching a team's.
  `wt new` never points at a missing directory and never replaces the setting of another hook manager; it tells the
  team once how to call the kit's hooks from theirs. Directories are compared by identity, not by lowercase text.
- **Tokens** (UAK-133, UAK-143): `--since` counts by each message's timestamp, not by the file's date; a malformed
  timestamp counts only outside a window; a negative or non-numeric budget warns about nothing.
- **Three flaky tests and the engine race behind one of them** (UAK-138): the merge gate's lease renewer could outlive
  its owner; the port picker reads the body and binds exclusively; the MCP server exits when its input closes.
- **Fixtures no longer inherit the caller's identity**: the kit's tests pass under an agent identity, and the kit's own
  repo has its hooks (`.githooks`).

Known, for later
- `Merge-Engine: ci` saves few human merges while it releases nine files; a two-approval variant is the candidate.
- `test_flaky_guard` takes about 25 minutes on Windows.
- The dashboard's reader of PROJECT.md does not strip bullets or backticks as the shell reader does.
- A `|` in free text splits a row of `uak board --md`.

## v6.7.0 · 2026-11-21 · Everything measurable

The audit of v6.5 asked six questions the kit could not answer (how often each command runs and fails, who did a task
and with which model, why a card sits in REVIEW, what happened outside the kit, what a task cost). Eleven tasks
(UAK-116 … UAK-126), each test-first and reviewed by an agent that was not its author. The reviews rejected seven of
them at least once with a reproduction: a ledger that a healthy session never published, token totals carried to the
last task, a "waiting for CI" label that meant a failed CI, prose counted as a manual step, a merge count that mixed
three things, a red test shown twice, an anonymous report that kept paths and names.

New
- **A ledger of every command** (UAK-116): name, task, exit code, result code and milliseconds, with no extra process;
  published with the black box as `metrics/<day>-<machine>.tsv`, also from a session with no errors.
- **`uak metrics`** (UAK-117): every speed number next to an instability number, counts with denominators: tasks per
  day and what came back, hours to INTEGRATED and tasks rejected or reworked after an approval, calls, error rate,
  median and p95 per command, human interventions by reason, and how tasks reached the base, read from the base's own
  history (pushed by the gate, built by the gate and landed by a human, merged on the forge).
- **Who did what** (UAK-118): every event carries the harness and the model (`UAK_MODEL`, else what the hook saw, else
  `unknown`), and every task lists its participants by role.
- **REVIEW says what it waits for** (UAK-119): waiting for a reviewer, in review, changes requested (round N),
  re-review, approved and CI failed, approved and waiting for a human merge with the reason, approved and waiting for
  the owner; with the time in each, in `uak status` and on the dashboard, where late cards are marked.
- **A task's whole story** (UAK-120): `uak timeline ID`, and a click on a dashboard card: every move with its time,
  gap, agent, model, verdict and reason, the time in each state as a bar, who took part. Text from claims is rendered
  as text; only `https://` links become links.
- **"I had to do this by hand"** (UAK-121): `uak bb note manual "…"`, and the hook records the manual moves it
  recognizes (a worktree made by hand, a commit on the base, a forge merge after the queue asked, a refused push to
  claims) with a fixed text, only when they are the command itself.
- **`uak autopsy`** (UAK-123): the report of an event written from claims: facts, the metrics, the ten most repeated
  errors, agent notes marked as untrusted data, the slowest and most-reviewed tasks, and findings left for a person.
  `--anonymous` withholds every free text and keeps counts, kinds, roles and timings.
- **`uak plan FILE --check`** (UAK-125): every validation of a publish, nothing written, no human needed, every problem
  in one run.
- **A pre-push hook** (UAK-124, UAK-126): git itself refuses an agent's push to the base or to claims, whatever built
  the ref; an agent may still create the base on a remote that has none (`uak demo`, a new repo).

Fixed
- **Tokens** (UAK-122): a session started outside the repo counts where its tool calls ran; a session that leaves the
  repo stops counting; `uak tokens --by step` splits author, review, merge and lead; `tokens --budget-check ID`.
- `guard` reads `Mode` trimmed and case-insensitively.

Known limits: a green CI re-run leaves no trace on claims, so "CI failed" stays until the next `done`; commands that
replace the shell record no exit code or duration; on bash 3.2 durations are whole seconds; `uak tokens --since` cuts by
a transcript's modification time, so a long resumed session brings its whole history; `uak board` and `--json status`
do not show the sub-states yet.

Design prior: unchanged (1 profile, 2 projects, 6 rounds, 12 picks).

## v6.6.0 · 2026-11-21 · The defects the audit found

A read-only audit of the engine at v6.5.0 (`docs/audit-2026-11.md`) found eleven defects; the seven that could let an
agent break a rule of the protocol are fixed here. Six tasks (UAK-110 … UAK-115), each test-first and reviewed by an
agent that was not its author. The reviews earned their cost: two tasks were rejected with a reproduction (a resume path
that renewed a second task; an approval of an older commit counted as a review of what landed) and the guard went back
once because it asked a human about commands agents run all day.

Fixed
- **One identity, one live task, for every command that renews a lease** (UAK-110): after its claim on X expires and it
  claims Y, an identity can no longer renew X with `heartbeat`, `log`, `checkpoint`, `handoff` or a `wt new` resume. A
  claim with a damaged `Lease-Until` counts as live, and `tick` reports it. First found by a TLA+ model of the claims
  protocol in a fork.
- **The guard sees more of what runs** (UAK-111): a command substitution inside double quotes is checked (and the block
  says to use single quotes or a quoted heredoc for prose); `gh … merge` is blocked with flags between the words; a plain
  `git push` to the claims branch is blocked; a push whose ref is a variable asks. Everyday forms stay quiet: the
  current-branch idioms, `gh pr view $PR --json mergeable`, `git -C "$WT" push`, quoted heredoc bodies. Works on bash 3.2.
- **The MCP `uak_cli` tool cannot run a passed command unseen** (UAK-112): the refusal looks past `--json`, covers `red`,
  and its list is checked against `commands.tsv`.
- **The merge lock's renewer stops when its merge dies** (UAK-113): a killed merge no longer leaves the queue locked.
- **An integrate outside the gate says whether anyone reviewed it** (UAK-114): an approval counts only when it covers
  the branch tip. Otherwise sprint records `Unreviewed: yes` and warns; marathon needs a human with `--reason`. `Mode`
  is read from the remote base, trimmed and case-insensitive. `uak stats` counts the unreviewed ones.
- **Temp files and timeouts** (UAK-115): `wt`, `doctor` and `bb export` use `mktemp` and clean up; `uak dash` gives up
  on an unreachable remote after 30 s.

Known limits, kept on the roadmap: the guard reads text, so a script written to a file and then run, or a ref built by
an arbitrary command, is not seen (a pre-push hook that reads the real ref is planned); identities are self-declared.

Design prior: unchanged (1 profile, 2 projects, 6 rounds, 12 picks).

## v6.5.0 · 2026-11-20 · What the black boxes said in November

A harvest of the black boxes of the 14 repos that use the kit (1,409 events; `docs/blackbox/harvest-2026-11.md`): UpiixSol
on v6.0–v6.1, a private sprint on v6.4, and the kit's own box, which had 61 errors that never left the maintainer's
machine. Eight findings, eight tasks (UAK-087 … UAK-094), each test-first, reviewed by an agent that was not its author
and merged with the full suite.

Fixed
- **`review` and `merge` no longer contradict each other** (UAK-087): an approval by an identity never seen on claims, or
  retired, does not block a valid reviewer; the new verdict replaces it and says so. An approval by a seen identity
  answers as before.
- **`wt new ID --agent NAME` resumes a claim that already belongs to NAME** (UAK-088), after a handover or from another
  machine: it fetches the branch, repoints the claim's worktree and says it resumed. Another identity's claim still
  refuses, and names the owner.
- **The black box is published without harness hooks** (UAK-089): any `uak` command starts the flush in the background
  when pending lines are older than 10 minutes. Teams that drive agents from subagents or plain shells no longer lose it.
- **The weekly harvest finds the repos again** (UAK-090): discovery uses `gh search code --filename`; an empty harvest
  with a token fails the job instead of ending green with no issue (it had never opened one).
- **`integrate` records a task whose reviewed code is already on main** (UAK-092): an approved SHA that is an ancestor of
  main integrates even when the branch got later commits, and names them; commits on main after the approved SHA are
  named as unreviewed; a human can record a CANCELLED task whose PR was merged, and its dependents can be claimed.
  Code no valid reviewer approved stays refused for agents.
- **A design critique survives commits that touch no UI** (UAK-093), and `done` names the fallback when the session does
  not list the design-critic agent (any subagent with the critic's prompt file).
- **The banner's version comes from `VERSION`** (UAK-094): `kit_lint` compares them and the release checklist lists it
  (v6.4.0 found the banner still saying v6.1).
- test_v592 and test_hook_claims: two parallel cases could share one scratch file on Windows' coarse clock.

New
- **A guessed spelling gets the right one back** (UAK-091): an unknown command names the nearest one (`decisions` →
  `decision`), `review --approve` answers with `--verdict approve`, a bare SHA or name gets its flag, `done --pr BRANCH`
  says a branch is not a URL. Exit codes and `UAK_CODE` are unchanged; the error keeps its first words.

Design prior: unchanged (1 profile, 2 projects, 6 rounds, 12 picks).

## v6.4.0 · 2026-11-16 · Six variants that are not the same landing

colonIA's second round bred six heroes from the human's two picks, and the human said it in one line: "todos son
iguales". All six put the headline on the left and a hex map on the right, and R1/v1's papel picado (the identity the
human loved) was gone, because no gene carried it and TASK.md told every child to "keep the rest of the parent's look".
Five tasks (UAK-082 … UAK-086), each test-first, reviewed by an agent that was not its author, and merged with the full
suite. Bred again with the creativity index at 4, the round scored 54/100 (R2: 27), and the human closed it with
three picks: "deternos aquí ya es perfecto".

What a round now carries
- **A creativity index** 1-5 (`Design-Creativity` in PROJECT.md, `uak design round --creativity N`; default 3, UAK-084).
  Every variant gets a hero `composition` (poster, full-bleed + bottom band, stage left / copy right, monument, number
  grid, diagonal, frame…) and a `motif`, the page's one identity idea, from families that do not depend on the domain
  (a craft of the place, an everyday object, a typographic poster, cartography, documentary photography, an
  illustrated character, a specimen sheet, signage). Siblings get distinct ones; at 3+ a child leaves its parent's
  composition unless the human's note praises the layout.
- **A praised motif survives breeding**: the child keeps the parent's motif, quoted from its `<!-- motif: -->` comment,
  even when the parent predates motifs; "too many objects" in the note keeps the motif and cuts the objects. At 3+ TASK.md
  no longer pulls the child back to the parent's layout (UAK-085).
- **Clone warnings and a score**: the capture records each hero's signature at 1920 (headline box plus the visual mass
  measured in the screenshot, text masked, color ignored) and `uak design shoot` flags siblings that came out the same
  and scores the round 0-100 (calibrated on the real R2: 27, four clones).
- **Bred rounds keep what was picked**: the picked palettes, distinct display faces across siblings, and at most
  `Design-Max-WebGL` (default 2) three.js stages per round (UAK-083).

What the capture does
- `uak design shoot --again` re-shoots captured variants; a missing Python Playwright prints the install line (UAK-083).
- Screenshots are taken before the long QA pass, with full-page timeouts that grow with the page (≥ 90 s); a timeout
  names the viewport and keeps the others and `qa.json`; a `.shoot.lock` in the round folder serializes agents that shoot
  at once (UAK-086; colonIA R3/v4 lost its 390 capture five times).

Fixed
- test_tokens_coverage no longer fails on Windows CI with WinError 32: it waits for each hook's own publish and retries
  the cleanup (UAK-082).

Design prior (regenerated): 1 profile, 2 projects, 6 rounds, 12 picks → imagery (3D cut-out), layout (scroll story),
motion (entrance; scroll below 1).

## v6.3.0 · 2026-11-13 · A design taste the kit learns, and ships to everyone

Two real projects judged by the human through the landing tournament of v6.2 (AXIA: 3 rounds, 18 variants, ~1.68 M
tokens; colonIA: 1 round) showed where the rounds went wrong: every page sat in a 600–900 px column on a desktop, all six
variants of a round used the same fonts, breeding drifted to all-dark, three.js heroes ran at 8 fps, colors were
labels instead of palettes (AXIA R3 measured 1 % saturated pixels), heroes carried 60–135 words, and the "stretched"
images were squashed by `object-fit: fill`. Twenty tasks (UAK-062 … UAK-081), each test-first, reviewed by an agent that
was not its author, and merged with the full suite.

What the kit learns
- **A taste profile** per person (`~/.uak/taste`) and per team (`.uak/design/taste.json` in the repo), folded from every
  pick and note: traits, never pages or hex (UAK-062, 064, 076). One person, one profile (case, accents, aliases,
  `--merge`). `uak design taste` shows it; saving picks in `uak design pick` updates it.
- **The kit ships a default prior** (`kit/.uak/settings/design-prior.json`, UAK-075): only traits the maintainers picked in
  at least 2 projects (style traits — type, scale, color, ground, palette — need 3), so every team starts from what
  worked without everyone getting the same landing. First prior: 2 projects, 4 rounds, 9 picks → imagery
  (illustration, 3D cut-out), layout (scroll story), motion (entrance). Regenerated at every release (CONTRIBUTING.md).
- **Round 1 of a new project** is drawn team → personal → prior, shaped by the project (seed from its name, brand colors,
  the material it really has, a "subject world"), and never repeats a past direction (UAK-063).
- **Breeding reads the notes**: the gene a note names is the one that mutates; values the human rejected never reach a
  wildcard; near-identical picks explore with wildcards instead of failing (UAK-065, 080).

What every round now carries
- **A `stage` gene** (three.js, point cloud, scroll-driven, canvas, SVG/CSS, video, still) and rules for everyone: design
  for 1440/1920 first, full-bleed hero, a stand-by loop for the projector, no upscaled or distorted rasters
  (UAK-068, 081).
- **An exact font pair per variant**, distinct in the round and from past directions (36 vetted pairs; UAK-071).
- **Light and dark in balance**: at least a third of each, in fresh and bred rounds (UAK-072).
- **Palettes with harmony**: one dominant hue, tinted neutrals, at most two saturated hues, contrast checked before
  building; `uak design palettes` is a palette round that costs no agents (UAK-078).
- **Budgets**: animation (three.js low-power, DPR ≤ 1.5, 30 fps; frame time measured, "heavy" flagged; UAK-073) and
  information density (~45 words in the hero fold, no text over the stage's focal point; "dense" flagged; UAK-077).
- **A brief that reads real IDEA.md files** (Spanish headings, the wow inside the flow table, product screens vs cut-outs,
  real map data; UAK-074).

What the capture and the picker show
- Captures over a local http server with software WebGL at 1920, 1280 and 390, media seeked so videos are not blank,
  full pages, and a QA line: narrow page, upscaled or distorted image, page errors, frame time, density, color use and
  palette drift (UAK-067, 069, 073, 077, 078, 081). `design-lint` lints a round's static pages (UAK-066).
- **Tokens and time per round** (UAK-070): `uak design done --tokens N`, `uak design report [--all]`, and a cost line
  from measured medians by stage family (on this machine: ~75k per light variant, ~154k per three.js one), with a wall-
  time estimate and a sprint deadline warning.

Fixed
- `uak plan` and `uak lint` could accept a Verify that does not parse when the machine was loaded: a `printf | head`
  pipeline under `pipefail` lost the error (UAK-079; it was the "flaky" test_v59).

## v6.2.0 · 2026-11-11 · Landings people want to look at

The human scored the six frontends the kit had built (F0, [docs/design/failures.md](docs/design/failures.md)): **2.8 of
5**. Two scored 1. What they marked was not the tells the gates already ban (centered hero, emoji icons and "template"
were marked zero times) but giant type (168 and 207 px on the two called "giant"; the one scored 5 tops out at 36 px),
plain pages with nothing to look at, and palettes without a reason. The kit's own skills asked for "bigger" and "the most
saturated". So the landing becomes a tournament the human judges, built from real material. Eight tasks (UAK-054 …
UAK-061), each test-first, reviewed by an agent that was not its author, and merged through the kit's own gate.

The landing tournament
- **`uak design round`** (UAK-057): N variants of the same landing (6–8, at most 20), each with a design genome of 8
  genes (type, scale, color, layout, components, imagery, motion, voice) and a recipe; no two share more than 3 genes;
  the same seed gives the same round. `brief.md` takes the story beats from IDEA.md and lists a missing one as missing.
  It prints the cost (variants × tokens) and writes nothing without `--yes`. `uak design shoot` captures 1280 and 390.
- **`uak design pick`** (UAK-058): every variant at 1280 and 390 with its genome in the human's browser (also over
  Tailscale), keyboard picking, a note per pick, saved to `picks.json` by a server bound to 127.0.0.1 and the Tailscale
  address only, with Host, Origin and content-type checks.
- **`uak design round --from R<k>`** (UAK-059): the next round is bred from the picks (one-gene mutations, crossovers of
  two picks, two wildcards); each genome records its parents; the human's notes reach the children; it says when the
  direction has converged.
- **`/uak-design-lock` starts with a landing round** (UAK-060): 6 variants (8 for 24 h or more), one agent each, the human
  sees the cost first, picks 2, one bred round of 4, and makes the final pick; under 6 h, one round of 4. The winner's
  genome fills DESIGN.md and the landing is rebuilt for real in the first hours.

Building each landing
- **`landing-story` follows the MotionSites workflow** (UAK-056): material first (the team's logo, mascot, photos, map or
  real product screen; it asks once), the closest examples, a precise spec, build, and a look-and-fix loop until its
  rubric clears 8/10. Without that skill, the same order with the kit's screenshots. Bounds from F0 override any example:
  hero ≤ 96 px at 1280 and ≤ 48 px at 390, body 16–18 px, buttons 40–52 px, at most 6 palette colors. `product-ui` asks
  whether the hero is the most important thing, not the biggest.
- **The installer brings the MotionSites skill** (UAK-055), pinned to a commit and checked against its git tree hash,
  into `.claude/skills` and `.agents/skills`; never committed to the kit (its examples and media are © MotionSites).
  Offline or refused: the install goes on and says so; `doctor` reports it. Its promotional block is not shown in kit runs.
- **`design-lint` warns on giant type and controls** (UAK-061): font sizes over 96 px (px, rem, Tailwind, the max of a
  `clamp()`), over 12vw, and controls over 56 px tall; `--strict` fails on them.

The gate
- **The merge gate runs the suite in parallel shards** (UAK-054): `--jobs N|auto` or `Smoke-Jobs:` in `.uak/PROJECT.md`,
  the split CI already uses, a private TMPDIR and HOME per shard: 749 → 333 s on the Jetson. The kit's own gate uses it
  (its dogfood shim passes `Smoke-Jobs` on).
- **`kit_lint` refuses an argparse test without `--package`**: smoke runs every test with it, and one that lacked it
  turned the gate red for every later task.
- Fixed while integrating: tests that split a TMPDIR with a space and an accent, a shell-script stub Windows could not
  run, and Windows output lines ending in CR.

## v6.1.1 · 2026-11-10 · The risks v6.1.0's reviews left open, and the frictions of building it

Nine tasks (UAK-045 … UAK-053), the same flow: test first, an independent reviewer, every CI run of the SHA green.
Four come from risks a reviewer approved but wrote down in v6.1.0; four from what slowed down building v6.1.0 itself.

From the v6.1.0 reviews
- **Outside the gate, one file and no approval needs a human** (UAK-045): a one-file task whose content equals main by
  coincidence is no longer credited as integrated by an agent.
- **`doctor` compares skill copies with POSIX tools only** (UAK-046): `diff --strip-trailing-cr` does not exist on macOS
  before 13, so every run there called the skills stale. CRLF-only differences are not stale.
- **An edited kit skill in `.cursor/skills` is kept** (UAK-047): install removes a copy only when it equals a version the
  kit shipped, and names the ones it keeps.
- **Cursor IDs from Cursor's own pages** (UAK-048): fast tier `composer-2.5[]` (empty brackets pick the standard
  variant), strong tier `claude-opus-5[effort=high]`, the only Opus ID with effort that Cursor documents.

From building v6.1.0 with the kit
- **`plan --amend` checks overlaps the way claims do** (UAK-050): amending a task that holds no reservation warns and
  publishes; tasks amended in one file are checked against each other's new Paths. (v6.1.0 needed four amends in a fixed
  order.) The first amend of a task that existed only in main's TASKS.md now writes.
- **`uak lint` and `uak plan` print a `LINT HINT`** when a task's own words name a function or file the code map places
  outside its Paths (UAK-051): 4 of 16 tasks in v6.1.0 needed a Paths amend for that.
- **`Merge-Smoke: affected`** (UAK-052, opt-in in PROJECT.md): the merge gate runs lint, Verify and only the test files
  that name a changed file; any engine change (`.uak/bin/`) still runs everything; CI always runs all.
- **A refused `wt new` leaves no identity** (UAK-049): not reproducible on v6.1.0 (the identities we suspected did hold
  claims); kept as a regression test, one case per refusal kind.
- **One canonical-backlog builder** (UAK-053): `coord_init` uses `backlog_canonical`; a "not in TASKS.md" refusal says
  which backlog it read and how to refresh.
- **`smoke` does not pass its shard list to the tests it runs**: a test that starts its own smoke inherited
  `UAK_SMOKE_TESTS` and looked for files its package lacked (it bit twice, the second time in this release's CI).

## v6.1.0 · 2026-11-10 · What two hackathons taught: every harness gets the commands, claims match main, and the numbers are real

Built from the black boxes of the first two events on v6.0.0: DevDay-Exchange (37 of 41 tasks through the kit) and
deus-ex-machina (OpenAI x Kavak, first place; 120 of 155 commits on main made outside tasks, so claims ended at 6 of
23 integrated and tokens came from 1 of 3 Macs). 18 tasks (UAK-027 … UAK-044), each test-first, reviewed by an agent
that was not its author and merged through the kit's own flow. A minor version, not a patch: the team's pre-commit hook
now refuses product commits on main, and Codex, Cursor and Gemini get new files (`.agents/skills/uak-*`,
`.gemini/commands/`).

Every harness, every platform
- **The `/uak-*` phase scripts are native in Codex, Cursor and Gemini CLI** (UAK-040). One source generates an Agent
  Skill per phase in `.agents/skills/uak-X/` (Codex `$uak-X`, Cursor `/uak-X`; never model-invoked) and a
  `.gemini/commands/uak-X.toml`. Codex no longer reads custom prompts; before this, those harnesses had no `/uak-*`.
- **Skills survive a Windows clone** (UAK-041). `.agents/skills` is a real folder, not a symlink: Git for Windows
  checked the committed link out as a one-line text file and Codex and Cursor lost every skill. `doctor` flags a link
  checked out as a file or a stale copy and `doctor --fix`/`start --fix` repair it; `--harness gemini` alone gets skills.
- **Model IDs checked against the official pages** (UAK-042): Gemini's strong tier moves to `gemini-3.1-pro-preview`
  (Google shut down `gemini-3-pro-preview`).
- **Windows fixes found by CI:** the Codex tick read its harness file as `codex\r` and never published tokens (UAK-043);
  gitleaks exceptions were lost when `.gitleaksignore` had CRLF or no final newline (UAK-044).

Claims that match main
- **`uak integrate` records work that reached main outside the gate** (UAK-033): squash merges, PRs merged after more
  commits, branches that carried base merges, identical content landed by another commit, and a task still AVAILABLE
  or CLAIMED whose branch was merged. It compares the task's own commits with main file by file, never the whole tree;
  the record says `Integrated-Outside: yes` and the approval it had, and `stats`/`dash` count it apart. `uak merge` is
  unchanged.
- **Product commits on main are refused** (UAK-035): in a team repo with a backlog, the pre-commit hook refuses a commit
  on the base branch in the main checkout unless it only touches the kit's own files (the plan, PROJECT.md, a kit
  update); a human hotfix is `UAK_DIRECT_MAIN=1 git commit …` (logged). `uak stats` prints "Direct to main: N of M".
- **Registered reviewers get the review work first** (UAK-038): `next` offers reviewable REVIEW tasks before coding,
  `wait --for message` wakes on new review work, and `status --summary ID` works.
- `status` reads the canonical backlog (main + plan + amendments) on every read path (UAK-034).

Numbers that are real
- **Token spend from every machine** (UAK-036): published from session start and the Codex hooks too; a failed publish
  leaves a black box line; `tokens --team` names the machines that never reported, and the main checkout's share is
  shown and warned above 50 %. On macOS the team view read nothing when the claims had no black box files (UAK-043).
- **A metric that was not measured is `null`, never 0** (UAK-039, sprint rule 9).

Fixes from the events
- CI template installs `web/`, `frontend/`, `client/` and root dependencies (npm, pnpm, yarn) before the product smoke
  (UAK-027): DevDay's main failed 9 times in a row with `tsc: not found`.
- `q "cmd1 && cmd2"` runs a quoted Verify with `bash -c` (UAK-029); the design gallery's page passes design-lint
  (UAK-028); `done` accepts one `*-1280.png`/`*-390.png` and the design critic names the files exactly (UAK-030); a
  FREEZE claim refusal says not to retry (UAK-031); no git identity → `wt` and `doctor` print the `git config` command
  (UAK-032); a gitleaks finding is cleared by its fingerprint (`secret-exception ID --fingerprint FP`, UAK-037).

## v6.0.0 · 2026-11-07 · The claims engine without the process storm, built with the kit itself

The first release the kit planned, reviewed and merged through its own gates: 19 tasks (UAK-001 … UAK-021) on the
claims branch, each test-first, reviewed by an agent that was not its author, merged after every CI run of its SHA
was green on Linux, macOS and Windows. It is a major version because the claims reads, STATE.md and the merge gate's
scope check were rewritten, and `uak merge` now always runs the main checkout's engine; the commands, their output and
the claims format are unchanged, and a differential check proves it (`scripts/claims_diff.py`).

Claims engine and speed
- **`uak next`, `uak status` and `uak heartbeat` read the claims state in one awk pass**, not a subshell per field.
  Processes on a 12-task fixture: `next` 208 → 93 (idle agent 258 → 122), `status` 190 → 61, `heartbeat` 240 → 139.
  Time on a Windows 11 laptop (Git Bash): `next` 5.1 → 3.6 s, `status` 4.5 → 2.9 s, `heartbeat` 6.3 → 5.0 s
  ([docs/perf-windows.md](docs/perf-windows.md)).
- **STATE.md in one pass**: 4 processes for any number of tasks (130 on 12 records and 346 on 48 before), the same
  bytes as before over six fixtures.
- **The merge gate's scope check is one awk pass**, and a cache of the parsed claims state is keyed on the claims tip.
- **The old and new engines print the same and write the same claims tree**: `scripts/claims_diff.py` runs a 38-step
  scenario (claims, conflicts, reviews, merges, expired leases, `release --expired`) on both and compares exit codes,
  output and the tree after every step, in CI.
- The hook reuses its last inbox while it is recent and the claims tip has not moved, and runs the pace check in the
  background: fewer round trips per tool call.
- A process counter for `next`, `status` and `heartbeat` (`test_claims_perf.py`), so a regression shows as a number.

Plans, claims and reviews
- Fixed: `uak next` hid an AVAILABLE task with no claims record when an earlier task depended on it; a test also pins
  that a task in REVIEW or closed is never offered.
- Fixed: `uak plan` warned "can never be claimed" for a path whose OWNERS row belongs to an INTEGRATED task (claim
  allows it); `plan --amend` now checks the live claims only against the Paths it adds, so changing a task's
  dependencies no longer waits for every claim under its Paths.
- `uak merge` runs the main checkout's engine, never the branch's own copy.
- A review refused in the author's worktree says why (that worktree's `.uak-env` names the author) and where to review
  from, instead of leaving `UAK_ENV_OVERRIDE` as the only way out.

CI and tests
- The suite runs in 4 shards per OS, balanced by measured time (`kit_lint --ci-shards`): about 7 minutes instead of
  15.6. CI and smoke find the test files themselves; a shard naming an unknown test fails.
- The merge gate runs smoke and Verify with the caller's own SSH settings.
- 283 integration tests on Linux, macOS and Windows.

Windows and portability
- The engine parses on bash 3.2 (macOS), including `$(( ))` inside `$( )`; `status` and `next` print no carriage
  return from a CRLF checkout; the hook reads an epoch written with CRLF.
- Timing tests measure a slow runner twice before failing; their limits are unchanged.

## v5.11.0 · 2026-11-02 · An engine you can change without breaking it
The kit stays in Bash and Python: no Go or Rust engine (`docs/plans/port-go.md` keeps the estimate). Its structure
changed instead, so a change touches one place and a check catches the drift. Each step has a test in `test_v511.py`.
- **`uak` split by command family.** 1,995 lines with a 255-line `mutate` became a 258-line dispatcher over
  `lib/core.sh`, `config.sh`, `backlog.sh`, `tx.sh`, `claim.sh`, `done.sh`, `plan.sh`, `status.sh`, `wait.sh`,
  `lint.sh` and `json.sh`, next to the existing families. Each command's mutation is a function of its own. The 252
  existing tests pass unchanged; a test keeps `uak` under 300 lines.
- **One command registry**, `lib/commands.tsv`: per command its route (a script, a transaction, a function), its
  mutation, its file, its MCP tool and its help line. `uak help`, dispatch and the transaction read it at run time;
  `scripts/gen_registry.py` writes the command index of CLI.md from it; uak-mcp takes from it which commands
  `uak_cli` runs and which run only in the shell. `kit_lint` checks that every route exists, every function is in the
  file named, every tool is real and every command has a prose row. Adding a command is one row plus its code.
- **One reader of PROJECT.md**, `lib/config.sh` (`uak_cfg FILE KEY [DEFAULT]`), in builtins so guard and hook use it
  with no process. It replaces 13 copies in `uak`, `uak-coordination`, guard, hook, pace, cap, up, garden, bb, start,
  doctor and install.sh; bold, backticks, CRLF and trailing spaces read the same everywhere. `kit_lint` refuses a new
  copy.
- **`uak --json CMD …`** (or `UAK_JSON=1`): the same command, its result as one JSON object (`ok`, `exit`, `result`,
  `code`, `message`, `state`, `next`, the text line by line; `status` adds every task). `code` is stable when the
  wording changes: 40 codes for the refusals agents meet most (`overlap`, `lease-active`, `dependency-pending`,
  `tests-weakened`, `red-missing`, `push-failed`…), documented in CLI.md and checked by `kit_lint`. The text agents
  read is unchanged.
- **The kit is developed with the kit.** The repository has its own `.uak/`: the roadmap as `.uak/TASKS.md` (test-first,
  `Tests:` per task), `Review-Mode: claims`, `Plan-Channel: claims`, and 3-line shims in `.uak/bin` to the engine in
  `kit/` of the same checkout. The merge gate runs `kit_lint` and the whole suite on the merged result. The first
  phase is the claims transaction without the process storm (UAK-001 … UAK-008, `next` ≤ 40 processes). `kit_lint`
  lints that backlog offline on every push.
- Fixed: the engine found its libraries and scripts (`graph`, `secret-scan`) under the checkout's `.uak/bin`, not its
  own folder, so an engine run from another path half-worked (lint skipped the graph silently). `uak` now resolves its
  folder from `$0` without a subshell (two fewer processes per call).
- **`secret-scan` in one pass per rule, not ~20 processes per file.** It runs in the pre-commit hook and twice in
  every merge gate. On the kit's own 374 files: 8,244 processes and 11.4 s on Linux before, 58 and 0.2 s now; on Git
  Bash, where a process costs 20-50 ms, that was minutes per scan. Tracked and staged files are still read from the
  index (`git grep --cached`), the output is the same path by path (a differential run over every rule, CRLF, paths
  with spaces and accents, `.env` files, exceptions, staged and directory modes), and a key inside a binary file is
  now found: GNU grep 3.5+ sent "Binary file matches" to stderr, which the scan discarded.
- Fixed: a human's `uak next` printed `Events: /90 alert (total )`; it prints 0.
- `uak help` and the CLI.md index name every placeholder in English (`--branch BRANCH`, `msg TO TEXT`).

## v5.10.1 · 2026-11-02 · The kit checks itself
v5.10.0's CI found two test bugs on Windows and macOS, and the first run of a new lint found a real one.
- **`scripts/kit_lint.py` in CI: the kit's own rules as checks, not prose.** Portability (bash 4+ syntax, GNU-only
  flags without their BSD fallback, awk intervals, `awk -W version` without `/dev/null`, class substitutions that are
  quadratic on bash 3.2, CRLF, `bash -n`), structure (every command documented in CLI.md, every test file in `smoke`
  and in the Windows matrix, every installed skill vendored and recorded in SOURCES.md, scripts executable, the
  AGENTS.md budget), and `uak garden` on a fresh install of each mode (no doc names what does not exist). A deliberate
  exception carries `kit-lint: ok (why)`.
- **guard on a heredoc of HTML or tabs** (found by the lint): `<` and tabs were replaced with `${s//…}`, which costs
  matches × length on bash 3.2. Past 1 KB (always on bash 3.2) the v5.9.1 awk does it; a differential run with the
  long paths forced on short input (3,000 cases, mawk and BSD awk) shows no difference.
- `uak red` names the error line as the reason (`AssertionError: …`), not the `assert x == y` source line Python 3.11+
  echoes in its traceback.
- `uak next` keeps its 15-line budget: TEST FIRST shows there only with `Test-First: yes` (or a bug task) and a live
  lease; the claim always shows it.
- The adoption eval for v5.10 (`docs/evals/`): with the kit, 2 of 2 Sonnet sessions wrote the named tests, a stub and
  saw the red before the code; on v5.9.2, 0 of 2 (the code first, the tests after, never seen failing).
- `docs/ARCHITECTURE.md` (the pieces, where to change what, why it got hard to change, the scaling plan) and
  `docs/plans/port-go.md` (an estimate for a Go or Rust engine).

## v5.10.0 · 2026-11-02 · Test-first that agents cannot short-cut, and a harness that gets pruned
Agents optimize toward green. Stuck on red they edit the assertion, add a skip or delete the test; a test written
after the code passes by construction; a test that only checks "the mock was called" passes whatever the code does.
Research on agents gaming tests (EvilGenie, SpecBench, 2026) finds the same, and a rule in prose is a suggestion, so
each short cut is now a check. Each has a test in `test_v510.py`.
- **Tests only grow.** `uak done` refuses, in every mode, a changed or removed existing assertion or test definition,
  a deleted test file, an added `skip`/`only`/`todo`/`xfail`, and tests taken out of the run in the runner's config
  (`--deselect`, `testPathIgnorePatterns`…). A moved or re-indented line is fine. It warns when new assertions only
  check mock calls. A wrong test is reported, not changed: a human allows it with `uak allow ID --tests --reason`.
- **The task's tests are its spec.** `Tests:` lists the behaviors as test names (`places_order_when_stock_is_enough`);
  `done` checks each is in an added test line; `uak lint` warns on a feature or bug task without them; `/uak-plan`
  writes them.
- **`uak red ID`: the red, on an assertion.** It runs the task's Verify with the test written and the code not yet,
  refuses a pass (the test checks nothing new) and a red on a missing module, file or name, no tests collected or a
  syntax error, and records the right red for `done`. `Test-First: yes` (new installs, both modes) makes it a gate;
  a bug task always needs it; `--no-red "why"` tells the reviewer why nothing could fail first.
- **Skill `test-first`** (own, both modes; replaces superpowers' TDD, still `--skills tdd`): names → red → green,
  Fakes with state instead of mocks, the regression test before a fix, tests by layer (unit, integration on the
  production database engine, contract, architecture with `import-linter`/`dependency-cruiser`, e2e), contracts
  between services, and The Clean Coder's professionalism (done means done, say no with an alternative). The
  reviewer reads the tests first.
- **Each rule reaches the agent when it applies** (a harness review of this release): the claim and `uak next` say
  `TEST FIRST` with the task's test names until its red is recorded, the session card says when to run `red`, the
  default next step is "write its tests, see them fail, then implement" (it said "implement and run"), the MCP server
  has `uak_red` (the task's Verify only: no command from the client) and `uak_ship` takes `no_red` and `no_ui`
  (15 tools), and `/uak-retro` runs `uak garden`. `scripts/adoption_eval.py` measures it with a real agent: red before
  the code, a test before the code, existing tests kept, named tests written, gate refusals.
- **`uak garden`**: the harness kept small and true. Instruction budget, docs that name a command, script, doc or
  skill that does not exist, lessons whose paths are gone, commands never called, black box lines that repeat, and
  the corrections a human typed in local transcripts (a correction typed twice is a check the harness lacks).
- **Marathon gets the whole design chain**: `/uak-design-lock`, the `design-critic`, `product-ui`, `landing-story`,
  `redesign-existing-projects` and a Frontend section (states, WCAG 2.2 AA, LCP/CLS budgets). Marathon used to drop
  the critic while `UI-Paths` made `done` ask for its verdict.
- **design-lint knows the 2026 tells** (from Impeccable's detector): gradient text, glows and text shadows, an italic
  serif display headline, a pill chip above the hero heading, icon tiles stacked above headings, em dashes all over
  the copy, and marketing filler ("seamless", "elevate your", "supercharge").
- **Fixes from v5.9.2's CI.** Bash 3.2 (macOS) made `${s//[class]/}` quadratic: the guard took 47 s on a 300-line
  heredoc, past the 5 s hook timeout. Strings over 1 KB go through `tr` there, and on bash 3.2 the readers use awk and sed as before v5.9.2 (a process is cheap on macOS). A command with no risky segment no longer
  feeds an empty here-document (a fork on Git Bash). The process counts are checked where bash has `$BASHPID`.
- `uak demo` shows the red before the loop (and `done` checks it): the animated demo walks the test-first cycle.
- Roadmap: the claims transaction redesign for Windows (`uak next` ~200 processes), with targets and the proof method.

## v5.9.2 · 2026-11-02 · The hooks stop starting processes
On Git Bash a process costs 20 to 50 ms, and the kit's hooks ran around every command an agent sent: `guard bash`
before it, `hook tick` and `hook output` after it, about 140 processes and 5.1 s per command on a teammate's Windows
laptop. Measured there before and after, in [docs/perf-windows.md](docs/perf-windows.md); `test_v592.py` counts the
processes and fails on v5.9.1.
- **guard and the tick read with builtins.** The payload by `read`, fields by parameter expansion, one `git rev-parse`
  for the top and the git dir, `.uak-env` and `PROJECT.md` by loops, the clock once, state files that hold their epoch.
  Each guard rule runs its grep only when the segment holds its words. guard bash: 35 → 1 processes (1064 → 79 ms);
  tick: 85 → 3 (3395 → 222 ms); one Bash command in Claude Code: **5.1 s → 0.52 s**.
- **A long heredoc no longer outlasts the hook timeout.** guard's `json_field` added one character at a time: a
  300-line heredoc took 35 s, past the 5 s timeout, and a timed-out hook lets the command run. It is one `match()` now
  (1.2 s).
- **Same answers.** The old and the new guard were run side by side on 6,620 commands, payloads and prompts (rules,
  known bypasses, escapes, CRLF, 3,000 and 3,000 random ones on Git Bash and on Linux): no difference in exit code or
  output.
- **Long payloads stay linear.** Review on Linux found the hook's builtin readers copying the rest of the payload at
  each escape: an 800-line heredoc took the tick 10.6 s, 40 KB of output 1.3 s (0.2 s on v5.9.1). They now read the
  payload's first 4 KB, where the harnesses put the ids and the command, and hand anything past it to the sed and awk
  they replaced; stdin is read 8 KB by `read`, the rest by `cat`. The tick is now faster than v5.9.1 at every size
  (400 KB of output: 0.64 → 0.14 s).
- Not yet: `uak next`/`status` (about 200 processes, most of them the claims transaction's git calls), `hook stop`
  and `session-start`.

## v5.9.1 · 2026-10-30 · What Windows runs is not what the kit found
A teammate ran the kit's suite and the HackADA product on a Windows laptop of the event
([docs/blackbox/windows-audit-2026-10.md](docs/blackbox/windows-audit-2026-10.md), 19 rows). Nothing hung; what broke
was the gap between finding a program and running it, and between `.uak/` and the project's own files. Each fix has a
test in `test_v591.py` that fails on v5.9.0.
- **doctor runs Python instead of finding it.** `python3` was the Store alias (exits 49) and doctor said OK; it now
  tries `python3`, `python` and `py` and names the one that answers. The tests use `sys.executable`, decode child output
  with `errors="replace"`, and the product CI's syntax step falls back to `python`.
- **`uak start` knows the latest kit without `~/.uak-kit`.** It asks the kit's GitHub for the newest tag (5 s low-speed
  limit offline) and says `git clone … ~/.uak-kit, then install.sh --update`; the stray "No such file or directory"
  line is gone.
- **doctor checks what `--update` cannot touch:** `zoneinfo` without `tzdata` in `pyproject.toml`/`uv.lock` (FAIL on
  Windows), a Node under the `engines` of the project or its direct dependencies (FAIL: npm had skipped Vite 8's native
  binding and the build failed), and a Vite one level down with no `envDir` while the root `.env` has the keys.
- **Codex, Cursor and Gemini hooks never run a bare `bash`.** From PowerShell or cmd that is WSL's launcher; each hook
  now starts through `git -c alias…` (Git's own shell, from the top level, without the alias's git variables).
- **LF for the kit's scripts.** `install.sh` adds `text=auto eol=lf` for `.uak/**`, `.githooks/**` and `*.sh` to the
  project's `.gitattributes`.
- Tests: a push the local remote hung up on is retried once; the handover test asks bash for the path (`/tmp` is
  `%TEMP%` in Git Bash); the MCP tool tests close their pipes.

## v5.9.0 · 2026-10-29 · A copied repo keeps its old kit
We won HackADA (first place) on a repository copied from the previous hackathon, `.uak/` included: it ran uak 5.3.0,
without the frontend gate or any fix of v5.4 to v5.8. The autopsy ([docs/blackbox/hackada-2026-10.md](docs/blackbox/hackada-2026-10.md))
found 14 rows; 8 were already fixed by releases the event did not have. Each new fix has a test in `test_v59.py` that
fails on v5.8.0.
- **`uak start` says when the kit is old.** It compares the project's `.uak/VERSION` with `~/.uak-kit` (or
  `UAK_KIT_HOME`) and that clone's latest `v*` tag, and makes the update a step: `bash ~/.uak-kit/install.sh --mode
  <mode> --update .` (`git pull` first when only the tag is newer). `UAK_KIT_PIN=1` stays on purpose.
- **A Verify that does not parse never reaches the gate.** `uak plan` and `plan --amend` refuse it with bash's error,
  and `uak lint` fails it. An unbalanced quote had been approved and then went red at the gate as "unexpected end of
  file".
- **A green Verify with a missing command is red.** `! rg …` passes wherever rg is missing (Git Bash on Windows has
  none): the gate now refuses a passing Verify whose log says "command not found", and lint warns about a negated rg.
- **`doctor` names the Verify tools this laptop lacks** (uv, npm, rg, go, mvn…, read from the plan's Verify lines),
  with the winget line for uv on Windows.
- **Keys reach the worktrees.** `wt new` links the main checkout's git-ignored `.env`, `web/.env` and `app/.env` into
  the new worktree (a copy on Windows); the fastapi-react `vite.config.ts` reads the root `.env` (`envDir: ".."`);
  `product-ui`'s map recipe gives the map's container a real height. The map had said "needs a key" in every worktree,
  and in the README's screenshot.

## v5.8.0 · 2026-10-29 · The frontend gate reaches every screen
Friends used the frontend gate and the result was still mediocre. Two audits found why: a static read of the kit
next to the Hacktoberfest screens, and an experiment that built a product following the kit literally (5/10 for the
main screen, 4/10 for the landing). The design lock worked; nothing carried it to the other screens, and nobody had
to look. Each fix has a test in `test_v58.py` (frontend) or `test_v571.py` (the rest) that fails on v5.7.0.
- **UI tasks ship with what was seen.** `UI-Paths` in PROJECT.md (written by the installer for fastapi-react,
  nextjs and expo): `uak done` on a task that writes there needs `.uak-shots/ID/1280.png`, `390.png` and the
  design critic's `critic.txt` saying `VERDICT: SHIP <sha7>` for the current commit (`--no-ui "why"` for a change
  with nothing visible). The critic must open every PNG it grades, scores 0/1/2 per check, and compares with the
  locked screens and real references. The reviewer captures the screen too and puts one visual line in the note.
- **The design lock owns the whole look.** It owns DESIGN.md, the tokens, the UI kit and the shell (`App.tsx` /
  `layout.tsx`, which the stack used to say nobody edits): `AppShell`, `NavBar`, `PageHeader`, `PageLayout` and
  components with sizes. It locks three screens (wow, a flow, a list or detail), not one; directions differ in layout,
  not only palette, are scored on projector legibility, distinctiveness and fit, and their numbers come from the
  fixtures. `DESIGN.md` comes from a template with required numbers (type scale, spacing, radius, tokens with ink
  colors) and a screen → recipe → hero table; `uak lint` fails a template field left empty and warns about a UI task
  without `Recipe:`. Every web stack has a `## UI paths` table, so Next.js and Expo no longer guess Vite's paths.
- **At claim, a UI task is told what to open:** its recipe row, the locked screen with that recipe, `product-ui`.
- **design-lint** now fails on colored side stripes, gradients and `rgb()`/`hsl()` in feature code, arbitrary pixel
  values, tracked uppercase eyebrows, 3-byte emoji (✨ ⚡ ✅ ★), Inter/Roboto/Geist through `next/font` or tokens,
  more than one glass surface, heavy shadows, tile servers that need a key, token pairs under 4.5:1 contrast
  (`--warn-ink` on `--warn`), more than 6 type sizes, hex outside `:root` in the lock's HTML, and a DESIGN.md with no
  tokens behind it.
- **Skills agree.** `design-taste-frontend` is no longer installed (`--skills taste` opts in): it asked for
  "artsy" variance, mandatory dark mode, `text-gray-600` and Geist. `product-ui` drops glass, adds map (muted keyless
  basemap) and chart (uncertainty band, direct labels, one annotation) recipes, and replaces "Linear or Stripe level?"
  with checkable questions; `landing-story` crops the wow at 2× instead of shrinking the whole app into a frame.
- **The rest of the audit lists.** A migration under `db/migration/fixtures/` is still a shared resource; the gate
  stops servers its Verify started; `done --to` refuses retired, human and unknown names; `juan-pablo` next to
  `juan-pablo-1` is a human; "Known:" never offers retired names; lint warns when a Verify needs a scaffold file
  another task creates; `Botón` and `BOTÓN` overlap; the re-offer pass reads the log once.
- **Portability (bash 3.2 + original-awk audit).** CRLF checkouts no longer break `map impact` (the contract coach
  on Windows), CRLF plans publish, `pace` reads Codex under `C:/Users/José Pérez`, identities that differ only in
  case are refused, Git Bash path conversion is off in secret-scan, start, map, wt and hook, no slow `/dev/tcp`
  probes on Windows, skills are copied (not symlinked) for Codex and Cursor on Windows, no GNU `\|` in grep, and
  `map` works on git older than 2.31.

## v5.7.0 · 2026-10-29 · What the audit left open
Everything v5.6.0 listed as "known and not yet fixed", plus the rest of the nine audit reports and the second
Hacktoberfest autopsy. Each fix has a test that fails on v5.6.0 (`test_v57.py`, `test_v57_tools.py`,
`test_v57_install.py`, `tests/test_mcp_tools.py`).
- **Claims can no longer grant authority.** `Autonomy`, `Auto-Merge`, `Review-Mode`, `Freeze-Epoch`,
  `Backlog-Approved` and `Review-Independence` are read only from `.uak/PROJECT.md` on main; a `meta/config.md`
  pushed to claims with the public `Config-Source` hash no longer changes them.
- **The merge gate runs the backlog's Verify and checks its Paths**, not the task record every claim rewrites, and
  refuses an approval by an identity that never worked on claims (a forged review signed "ghost" merged before).
  What claims still trusts on push, and how to close it (`Review-Mode: gh` + branch protection), is now in
  SECURITY.md §What the claims branch trusts.
- **`Review-Independence: human`** (PROJECT.md): the approval must come from another human's agent.
- **Human authority and the clock.** A Bash command that sets `UAK_HUMAN` always asks the human in Claude Code,
  even when allow-listed; Codex, Cursor and Gemini refuse it (the human runs it in a terminal). Setting `UAK_NOW` is
  blocked. `gh pr merge` and pushes to main/master are blocked in every mode, sprint included (5 of 33 Hacktoberfest
  merges skipped the gate that way); sprint settings no longer allow `gh pr merge`.
- **No secrets on claims.** `msg`, `checkpoint`, `log`, review notes and decisions are refused when they carry
  something that looks like a key, token, JWT, private key or a database URL with a password.
- **Messages.** A task's thread reaches whoever takes it next (claim or handover); review offers go only to
  identities the gate lets review; `uak msg NAME` for a human goes to their digest; `uak msg hack-002` is the task;
  `wait --for message` returns only for messages newer than the wait; `inbox` prints 15 messages per call and
  `--ack` covers only those; `review --decline` (and `--stop`) re-offer at once.
- **Claims.** `handover` rewrites the worktree's `.uak-env` only after the push is confirmed; an old owner whose
  expired lease another agent released gets a conflict on heartbeat and checkpoint; `src/{api,web}/**` reserves
  both directories, `` `src/a.ts` (new) `` is `src/a.ts`, `app/[slug]/page.tsx` is a file, not all of `app/`;
  `Depends on` as a list or in lower case counts; one damaged `Lease-Until` no longer stops every command; a REVIEW
  task whose SHA was rejected can be amended (it goes back to CLAIMED); an OWNERS row of an INTEGRATED task is advice;
  every retry runs on a fresh clock; `done` warns about files outside Paths and uses the local code map only on a real
  worktree of this repository; `status --task` prints the criteria, and `STATE.md` marks expired leases.
- **Gate.** The merge lock is renewed in the background while smoke and Verify run, and its own merger takes it
  back after an interruption; a base that moved or an owner's push during the gate is `MERGE_WAIT`, not the human
  queue; the same human-queue reason is not sent twice; adopters can merge GitHub-approved tasks in gh mode; the gate
  port is probed and follows `UAK_PORT_BASE`; a failed gate quotes the cause ("command not found") instead of the
  kit's own summary line.
- **Humans.** A human opens `uak decision` on any task; `CHECKPOINT NOW`, `pace` and a flag where the ID goes print
  the exact syntax.
- **guard, hook, wt.** The subagent cap holds under parallel launches (a lock); the PowerShell tool is guarded and
  capped; JSON decoding is linear (1.6 MB in 0.7 s, was 75 s) and stderr counts for the output cap; injected
  messages say how many more wait; pr-sync covers every REVIEW task the agent owns; `wt session` keeps the port
  and Claude's permissions; `wt rm --review` refuses a task worktree or one mid-rebase; `wt new` after a release
  continues `origin/feat/<id>`; `wt pr` handles SSH host aliases; `loop --each` never runs a file name as shell;
  `curl` to a URL with userinfo is blocked; more `.env` reads are caught.
- **MCP and installer.** A cancelled request is not answered and its process is killed (SIGTERM, then SIGKILL);
  every tool's arguments are checked against its schema; the clients wait 1200 s, longer than any tool; protocol
  2024-11-05 and batches; the instructions card names only real tools. `install.sh --update` keeps a `--no-mcp`
  install without MCP (`--mcp` adds it back), options without a value say so, and the setup skill lists every stack.
- **Docs.** No `$UAK_TASK` in commands (it is empty outside Claude Code); `map impact ID` reads tasks published with
  `uak plan`; the review skill declines with `--decline`; the integrate and identity hints are exact.

## v5.6.0 · 2026-10-29 · A full audit after the Hacktoberfest
Nine parallel reviews of the kit (gate, messages, claims, wt/hooks/guard, MCP and installer, portability, docs, a
second autopsy, security), each finding reproduced before it counted. What this release fixes; each has a test in
`test_v55.py` that fails on v5.5.1:
- **A reject could still be undone.** In v5.5.0 a second reviewer could reject too (becoming the rejecter) and then
  approve, or approve the rejected SHA after the owner merged main into the branch. A reject now covers its code
  across clean merges of the base, `--start` skips a rejected SHA, any other reviewer's verdict on it is refused, and
  only the rejecter changes it. A human who merges over a reject runs `integrate ID --reason TEXT`: it goes to
  DECISIONS and to the rejecter.
- **Windows with Git's default `core.autocrlf=true`: every command after the first failed** ("Presence-Seconds must
  be an integer"). uak's checkout of claims is always LF, and field reads drop a stray CR.
- **guard read the command differently from git.** A backslash-newline, a JSON tab, quotes, `(…)`, `&`, `>`, `-fu`,
  `--for`, `--mirr`, `--har`, `-d -f`, `git commit -n`, `rm -f -r /`, `rm -rf -- /` and `pkill --full` all got
  past it; a 300-line heredoc took 7.5 s, past the hook's 5 s timeout (0.06 s now). It no longer blocks
  `cp .env.example .env`, commit messages that mention push, `curl … | sha256sum`, `rm -rf *.egg-info`, or feature
  names and sentences that look like keys or passwords ("task-assignment…", "the password reset email is broken").
- **The output-cap wrapper (Codex, Cursor, Gemini) auto-approved compound commands.** It answers "allow" so the
  harness takes the rewritten command; it now wraps only when every segment is a known read/test/build command and
  nothing is redirected to a file.
- **MCP:** `uak_cli` refuses the subcommands that run a command you pass (`loop`, `init-smoke`, `deploy`, `up`): guard
  never sees them there. The output cap no longer doubles short outputs (a 1 MB line came back twice).
- **pr-sync:** a PR comment is `info`, quoted as data, and only from the repository's owners, members and
  collaborators; a failed check or a forge merge is still a `request`.
- **Messages:** a contract to one consumer no longer hides an earlier contract from the same sender to another; the
  6-hour window for new identities applies to broadcasts only (a request by name, or to an owned task, is never too
  old); the Stop hook blocks once per batch of messages, not every minute.
- **Installer:** a `.gitignore` without a final newline is no longer corrupted (`node_modules.env`); an install into a
  subfolder of a repository is refused (the secret scan never ran there); a project's own hooks in `.git/hooks` or
  `.githooks` keep running; `--update` with another `--mode` is refused.
- **Gate:** in `Review-Mode: gh` an early merge waits instead of going to the human queue (the reason's text had
  changed and never matched); a new file with an accented name is a new file; an unpushed branch is the owner's
  wait, not a human-queue entry.
- **Claims:** `handover` of an expired claim needs its read token, as `release --expired` does; `Freeze-Epoch` and
  every PROJECT.md key written in bold count for the engine as they did for lint and doctor; an identity whose agent
  file `uak away` wrote can claim; a dependency that was cancelled says so instead of waiting forever.
- **Commands that hung for ever** when a flag lost its value (`loop --task`, `board --watch`, `graph --min-wave1`,
  `up 1 --tool`) stop. `status --task` prints PR, Task-Tip, Paths and Verify (what reviewers are told to read there).
  `review` without `--sha` says so; `msg --kind …` with no recipient is refused. Docs: the recovery command, the
  human-merge `done`, `register-reviewer` from the main checkout, the security reviewer's verdict.

Known and not yet fixed (design work, next release): nothing on the claims branch is authenticated, so a forged
record can still run its Verify on another machine or approve a merge; `UAK_HUMAN` and `UAK_NOW` are environment
variables an agent can set; sprint allows `gh pr merge`; messages to a task do not reach its next owner; the merge
lock is not renewed during a long gate.

## v5.5.1 · 2026-10-28 · Hotfix: the MCP server could make the main repository bare
- **Started from a task worktree, uak-mcp made the main repository bare.** Since v5.4.5 the launch configs start the
  server through `git -c alias.uak-mcp=…`; in a linked worktree git exports `GIT_DIR` to the alias, the server passed
  it on, and uak's temp `git init` re-initialized the main repository with `core.bare=true`. Every git command there
  then failed ("this operation must be run in a work tree"). The server drops git's `GIT_*` variables, and `uak`
  ignores them too. **Already hit?** `bash .uak/bin/doctor --fix` (or `git --git-dir=<repo>/.git config core.bare
  false`). The MCP test now starts the server from a task worktree and checks the repository stays a checkout.
- `design-gallery --serve` waits up to 15 s for its server (a cold Python on a busy Mac took over 5 s, and the URL
  never printed).

## v5.5.0 · 2026-10-28 · The Hacktoberfest autopsy
An overnight sprint on v5.4.2: 5 humans, 13 identities on Claude Code and Codex, macOS and Windows, 33 of 35 tasks
integrated ([autopsy](docs/blackbox/hacktoberfest-2026-10.md), 18 findings). Each kit failure has a test in
`test_v55.py` that fails on v5.4.5.
- **A reject stands until a new commit.** A task rejected for a real bug was approved at the same SHA by another
  reviewer 15 min later; the approve replaced the reject, the task merged, and the bug surfaced 10 h later. Now only
  the rejecter can change that verdict; anyone else's approve waits for a new SHA.
- **No verdict over a held review.** `review --start` said CONFLICT, the chained approve still landed. A verdict
  while someone else holds the review of that SHA is refused.
- **No review offers to a human the Mac renamed.** 22 offers went to a human's name: on macOS `meta/agents/Name.md`
  opened the `name.md` already there, so `Role: human` was recorded under another case. Humans match case-blind.
- **Merge gate false positives.** A test repository's `migrations/*.sql` under `fixtures/` is not a shared resource;
  a new file carried from a dependency's branch names that task and the order to merge; the candidate gets its own
  `UAK_PORT` (an approved e2e failed with "no UAK_PORT" from the main checkout).
- **`.env.example` is readable.** The deny rule `Read(./.env.*)` covered it; an agent could not add two variable
  names and four merges waited on a human. The deny list names the secret variants instead.
- **Errors that say the whole command.** `done` without flags names both `--pr` and `--evidence` and prints the
  command (6 failures there); `wt pr` prints the `done` that follows; a claim refused for a dependency or an overlap
  in REVIEW says not to retry and gives `uak wait ID --for integrated` (31 refused claims, 14 by one agent);
  `status --task` no longer says AVAILABLE for a task whose claim has landed.
- **Codex and Windows.** `wt new` prints `codex --add-dir <shared .git>` (Codex's sandbox could not write the
  worktree's git metadata: 5 black-box lines); `wt stop` finds listeners with `netstat` and stops them with
  `taskkill /T` (Git Bash has no `lsof` or `ss`).
- **Plan rules for the two holes behind the demo** (`modes/sprint.md`, `/uak-demo`). The pipeline looked up
  `run_stage` in 8 modules and no task wrote one, so every run replayed the same recorded project whatever the judge
  typed; no API keys all night, and the task that needed them was never finished. A contract that says "each module exposes X"
  needs a task that implements X; a fallback to the recording must say so; keys in the first hour; the rehearsal
  tries an input that is not in the fixtures.

## v5.4.5 · 2026-10-27 · Windows, for real
The suite now runs on a Windows runner in CI (Git Bash, a CRLF checkout as on a new machine, the MCP server
started the way Claude Code starts it with a user's PATH), and on Linux from a temp folder named `José Pérez`.
What it found:
- **The MCP server did not start on Windows.** `.mcp.json` (and Cursor's, Gemini's, Codex's) ran `bash`; with a
  user's PATH (Git for Windows adds only `Git\cmd`) that is WSL's launcher in System32. It now starts through `git`,
  on PATH everywhere, which runs the alias in its own shell at the repo root.
- **Every MCP tool answered "Windows Subsystem for Linux has no installed distributions".** Python on Windows looks
  in System32 before PATH; the server now finds Git Bash (next to `git`, `UAK_BASH`, `CLAUDE_CODE_GIT_BASH_PATH`).
- **MCP text arrived altered on Windows.** Git Bash re-parses a command line: `df['count']` became `df[count]` and
  `*` became file names. The server passes arguments in the environment there (`lib/argv.sh`). Its commands no
  longer inherit its stdin (the client's JSON-RPC channel), which made every tool wait out its timeout; a cancelled
  tool stops its whole process tree (`taskkill /T`).
- **The hook saw no file on Windows.** Claude Code names `C:\Users\RUNNER~1\…\lib\x.py`; git names `C:/Users/…`.
  The code map at each read (lens) never fired there; the UI gate named the file wrong.
- **The merge gate never linked node_modules on Windows.** Git Bash rewrote `cmd //c mklink /J` ("Invalid switch");
  junctions are made without path conversion, a lockfile is compared ignoring CR, and the kept gate log says what
  happened to each `node_modules`.
- **`design-gallery` wrote nothing on Windows** (`C:/…` was not taken as absolute).
- **A `.uak-env` saved with CRLF left the agent with no identity.**
- **`uak tokens` found no transcripts for a home with an accent** (`C:\Users\José`): Claude Code names the folder per
  UTF-16 unit; the kit counted bytes.
- **`uak demo` broke in a folder with spaces.**
- `learn --path all` is `*` for everyone (a bare `*` typed in PowerShell reaches Git Bash globbed).

## v5.4.4 · 2026-10-27 · Nothing waits on the terminal
After doctor hung on macOS, every command was rerun with the terminal held open, BSD awk and an editor that never
returns: nothing else read the terminal or opened an editor. What a human at a terminal could still hit:
- **Verify runs without the terminal** (`q`, `cap`, `loop`, the merge gate). vitest and jest enter watch mode
  when stdin is a TTY; with the output going to a log, it looked frozen.
- **Every `git merge` hint says `--no-edit`** (`done`, `integrate`, `map drift`, the kit-version notice, guard,
  `/uak-ship`). In a terminal, or a harness with a pty, git opened an editor for the merge message and waited.
- **`q` no longer prints a false error** on the first failure (`q-last-fail: No such file or directory`).
- **CI runs the suite with stdin held open** on Linux and macOS, so a command that reads it fails there first.

## v5.4.3 · 2026-10-27 · doctor no longer hangs on macOS
- **`uak doctor` finished on macOS.** It probed the awk with `awk -W version`; BSD awk ignores `-W`, runs `version`
  as the program and waits on the terminal, so doctor froze at minute 0. The probe now reads `/dev/null`. A test runs
  doctor with an awk that behaves that way and the terminal left open. The bug template's hint has the same fix.

## v5.4.2 · 2026-10-27 · A landing that tells the idea
- **`landing-story` (new skill, sprint and every web stack).** The landing is a P0 task built from `IDEA.md`, never
  from a template: a headline of 8 words or fewer from the one line, one number with its source, the wow as a real
  screenshot or loop of the product, three steps each with its own screen, the people it serves, and one action.
  The look comes from the design lock through `frontend-design`'s plan-and-review, with boldness in one place. It
  loads fast on venue Wi-Fi, deploys with the product, and passes a 5-second test and a "cover the logo" test.
  `/uak-plan` adds it (after the design lock, `Freeze-Allowed: yes` in sprint); `design-critic` applies both tests.
- **`design-lint --file` compares physical paths.** On macOS `/var` links to `/private/var`, so the post-edit hook
  found no file there and said nothing.
- **`design-gallery` is a gallery wall**, not a card kit (it looked generated; the kit's own rules flagged it).

## v5.4.1 · 2026-10-27 · The human sees the design lock; the MCP tools, tested where anyone looks
- **`uak design-gallery`**, hung like a gallery wall: each direction matted, the phone leaning on the projector shot, a placard with the intent, and a red dot on the agent's pick. Claude Code runs in a terminal, so the design lock's screenshots were files nobody
  opened. The lock now saves `N-1280.png`, `N-390.png` and `N.md` (name, intent, the agent's pick) and the gallery
  opens them side by side in the human's browser (`open`, `xdg-open`, `start`, `wslview`), with no network. Over SSH
  it serves them instead, in the background, on `127.0.0.1` and the machine's Tailscale address, and prints both URLs
  and the `ssh -L` tunnel (`--stop` ends it).
- **`tests/test_mcp_tools.py`.** It installs the kit into a fresh repo and calls every MCP tool through JSON-RPC:
  discovery (14 tools, schemas that refuse unknown arguments), then a whole task (claim, checkpoint, ship, review,
  wait, merge), messages, memory, the code map, tokens and the CLI passthrough. CI runs it on Linux and macOS.
- **`server.json`**: the MCP registry manifest (`io.github.JoahanMorales/upiixia-agentic-kit`), kept at the kit's
  version by a test.
- **Bash 3.2.** `design-lint` had a `case` inside `$(...)`, which macOS's `/bin/bash` cannot parse; the macOS CI caught
  it (it parses every kit script with `/bin/bash` 3.2); the scripts were rechecked under Bash 3.2 before this release.
- **`known-files.txt` lists the new skills.** They were untracked when the list was generated.

## v5.4.0 · 2026-10-27 · Chilangatón (first place): frontends that don't look generated, deploy in one command, and the autopsy
5 humans and 10 Claude Code identities on macOS and Windows, 35 tasks in 7 hours on venue Wi-Fi
(`docs/blackbox/chilangaton-2026-10.md`). The suite was green; none of these was covered by a test.
- **`merge` of a task another agent already merged is `OK`, not a human-queue entry.** The owner's merge waited on
  "Queue busy" while an adopter merged the approved task; its next lock found no claim, sent the task to the human
  queue as "Task without claim; cannot merge", wrote `Next: Humano: …` on the INTEGRATED record and messaged the
  human. Now it prints `OK merge ID | already INTEGRATED by NAME | COMMIT` and exits 0, at the precheck, while
  waiting for the lock, or when a forge merge recorded with `integrate` lands while it validates the candidate.
- **The base fetch of `done`/`integrate`/`merge` retries 3 times and says why.** It was the one network call with
  no retry, and it reported "Could not read PROJECT.md on remote main" with git's error dropped: 10 `done` failed that
  way over 2 hours of venue Wi-Fi, and nobody saw the cause.
- **`done` after a handover from another machine.** When the claim's Worktree does not exist here and this checkout
  is on the task's branch, `done` uses it and records the new path on the task and the claim. It died with
  "Missing worktree to record Task-Tip" after a Windows → macOS handover; the error now names the path and the branch.
- **`wt rm --review PATH` removes a detached review checkout.** Verify leaves untracked build output, so the
  reviewer's `git worktree remove` refused, `--force` was blocked, and the guard's hint (`wt rm ID`) named the owner's
  worktree. It refuses a checkout on a branch or with edits to tracked files, and the main checkout. The guard and
  the reviewer subagents (all harnesses) name it.
- **FastAPI stack: `tzdata` at setup.** `ZoneInfo("America/Mexico_City")` failed to import on Windows, and the fix
  had to go through the lockfile owner and a human merge.
- **The frontend: a skill for app screens, a gate, and a design lock that cannot be skipped.** The first UI was
  redone 3 hours in. The plan wrote the visual direction as a sentence ("sober, public-document look"), skipped the
  screenshots and gave the lock 40 min shared with the map; 10 views started before the design system, each on raw
  `stone-*`/`emerald-*` classes, a hand-typed orange and its own badge and toggle; and `design-taste-frontend` says on
  line 1 it is not for app screens, and reads "accessible public service" as GOV.UK. Now:
  - `product-ui` (new skill, sprint and every web stack): layout recipes for maps with panels, dashboards, detail
    pages, flows and lists, hierarchy in five rules, the craft details, and a 3-second judge test.
  - `uak design-lint`: raw palette classes, hex colors and local copies of UI kit components fail (91 findings on that
    first UI). The FastAPI + React smoke and `design-critic` run it.
  - `/uak-plan` makes the design lock its own wave-1 task, verified by screenshots, and every UI task depends on it.
    `/uak-design-lock` never takes the direction from a sentence; accessibility is a floor, never a style; it ships the
    UI kit with the tokens.
  - `design-critic` compares each screen with the locked screenshot and fails the admin-template look. IDEA asks for
    2–3 visual references.
- **Reviews go to agents only.** The rotation's pick took any identity seen on claims: 14 of 48 offers went to
  `github` (the sender of pr-sync messages, idle and with no verdicts, so always the best pick) and 3 to a human's
  `UAK_HUMAN` name; each waited 15 min for the re-offer, and one PR was never reviewed. Now a reviewer has an agent
  `github` is never picked, and a human who writes anything under their own name (`UAK_HUMAN`) is marked `Role: human`
  on claims, so the rotation skips them.
- **`done` never adopts the main checkout** as the task's worktree after a handover (the claim refuses it too).
- **The `uak` CI workflow installs the stack's tools.** 59 of 60 runs failed with `uv: command not found`, so every PR
  was red and pr-sync told each task "CI failed". uv, Node 22, Java 21 or Go are set up when their project files exist.
- **pr-sync skips bots and tells forge merges.** CodeRabbit (a plain login, HTML-comment bodies) reached agents as
  requests. A PR merged on GitHub while its task is open on claims now says so once, with `uak integrate ID`: two
  tasks stayed in REVIEW after the event.
- **sprint: any agent merges an approval after 5 min** (`Merge-Adopt-Seconds: 300` in the sprint template; 20 min
  elsewhere). Approvals waited 11 min on average for their owner, up to 28, with 12 "merge it now" messages.
- **A retry reuses the base it fetched.** Under claims contention `done`/`integrate`/`merge` fetched the whole base
  again on every try; the next try now copies it from the previous try's objects.
- **The hook stops heartbeating a task that moved.** After a handover to another machine, the old session's
  heartbeats kept failing ("belongs to", "has no active claim"); the first such beat stops them and the agent hears
  it once.
- **Errors that say the fix.** An unknown option names itself and the command's usage (`done` failed with a bare
  "Invalid option."); `checkpoint` names the missing fields; `plan` shows the section format; a claim push without
  Git credentials says `gh auth login && gh auth setup-git` and points to `uak start`.
- **The design gate right after each UI edit.** The post-edit hook runs `design-lint` on the file an agent just wrote
  and puts the findings in its context, as Impeccable does with its detector. `done` runs it on the lines the task
  adds. The lint also knows the AI tells: emoji icons, bounce easing, Inter/Roboto/Arial by default.
- **`frontend-design` (Anthropic, Apache-2.0, pinned) is the design lock's skill.** It plans tokens, checks the plan
  against a list of AI tells, builds, then critiques from screenshots, and it covers app screens.
  `design-taste-frontend` stays for landing and hero pages.
- **`uak deploy [--write] [--disk PATH]`.** It reads the project (FastAPI with or without React, Django, Next.js,
  Streamlit, Go, Spring Boot, Expo web, Vite) and writes a Dockerfile, `.dockerignore` and a Render Blueprint (health
  check, `.env.example` names as dashboard secrets, a persistent disk), or points Next.js to Vercel. It never writes over a
  file, and `.env` never enters the image. The FastAPI and FastAPI + React images were built and run with Docker
  (`/api/health` ok, the React build served). `/uak-plan` puts it in Setup, and the sprint deploys the walking skeleton at
  T0+2h. The deploy file had been hand-written 30 min before the deadline.
- **A human records a forge merge.** `UAK_HUMAN=NAME UAK_AGENT= uak integrate ID` integrates a PR the human merged on
  GitHub with no approval on claims (recorded as `human:NAME`). PB-027 stayed in REVIEW for lack of it.
- **Messages.** "Missing remote" names the folder, its remotes and the way out; "Invalid remote" says git's reason.
- `test_v54.py`: 14 scenarios that fail on v5.3.0, the queue race among them.

## v5.3.0 · 2026-10-23 · `uak start`: from install to the first claim, every step named
A solo marathon project spent two hours before its first claim. Each blocker was one line to fix (the kit not on
main, an unapproved plan, `gh` review with one human, an OWNERS row), and each was found by hand: `uak next` said only
"No eligible candidate".
- **`uak start [--fix]`.** It checks, in order: the kit, the remote, doctor's failures, `.uak/` pushed to the base (the agents read the base's copy, not yours), a plan with clean `lint`, `Autonomy`, the plan's approval, then what `next` offers. Each step is `OK` or a `TODO` with its one fix. The last line is `START READY · bash .uak/bin/wt new ID` (exit 0) or how many steps remain (exit 1). It notes when nobody can review the first PR on claims (no registered reviewer, no second agent). `--fix` does doctor's hook fixes and, when gh says you are the repo's only collaborator, sets `Review-Mode: claims` (you push it). The installer, `/uak-setup`, `/uak-start` and the setup skill point to it.
- **`next` says why it offers nothing.** It gives the gate's own refusal for each open task, and tasks with the same reason share a line: an unapproved backlog (with the minutes left and who approves it), an overlap with a named claim (it opens when that one merges), an OWNERS row. It also names the dependency the waiting tasks need. The unapproved-backlog refusal now says where to set `Backlog-Approved: yes`.
- **`lint` groups OWNERS rows by missing owner.** The template's rows name HACK-001 and HACK-002, so a plan with another prefix got 12 identical "owner not in TASKS" lines. Now there is one line per owner, with its rows and the fix.
- **Wording.** `clock` lists the design lock before the first claim (it comes first), the human-queue line of `stats` has no trailing `·`, and the digest says "1 task waits". The plugin manifest says 5.3.0: it still said 5.0.0, so `/plugin` installs kept the v5.0 cache.
- `test_v53.py`: 3 scenarios that fail on v5.2.1. One walks a solo marathon from an empty repo to its first merge: `start` at each step, `--fix`, the root task writing under its dependent's OWNERS row, the review by a second identity, the human merge, then the dependent task.

## v5.2.1 · 2026-10-23 · A full audit: updates that respect the team, and the small things tests missed
Every command installed, updated and driven by hand in fresh repos, a v5.0 install, a husky repo and the 3-agent
demo, plus a read of the engine. The suite was green; none of these was covered by a test.
- **`install.sh --update` recognizes the kit's own old files.** `kit/.uak/settings/known-files.txt` lists the Git hash of every version the kit ever shipped (generated by `scripts/kit_hashes.py` from the history, checked in CI); an unedited earlier version is updated in place (`^ … updated`), only a file the team edited gets a `.uak-new`. An update from v5.0 now writes 0 `.uak-new` files instead of 16, so `settings.json` gets the v5.1/v5.2 hooks (SessionEnd `uak away`, the map lens). `doctor` lists the `.uak-new` files still waiting.
- **Updates keep the team's hooks.** A `.githooks/pre-commit` the team extended is kept (`--update` removed it whenever it still called `secret-scan`), and a `core.hooksPath` of another hook manager (husky, lefthook) is kept with a note on how to add the scan; `doctor` checks that hook calls it instead of failing, and `--fix` never overwrites it. The other mode's agents and commands are removed only when they are the kit's. A dangling `.agents/skills` symlink no longer aborts the install.
- **A root task may write where a task that depends on it owns.** An OWNERS row no longer refuses a task its owner depends on (directly or through others): the owner cannot start first, so there are never two writers. A team's marathon project stalled at its first task this way: the root task had a mock file under a mocks package owned by a second task that depends on the root; the claim was refused for good and `uak next` offered nothing. Tasks that still can never be claimed (Paths under another task's OWNERS row, no dependency) are named by `uak plan` when it publishes them and by `uak lint`, and the claim's refusal says the three ways out.
- **Marathon works for one human.** GitHub never lets a PR's author approve it, so `Review-Mode: gh` (the marathon default) blocked every merge on a solo repo, and nothing said why ("two hours and I still cannot start; it asks for the approval of another GitHub account"). `install.sh --solo` sets `Review-Mode: claims` (agent identities review each other with `uak review`; the human still merges); `/uak-setup` asks how many humans can approve; `doctor` fails when you are the repo's only collaborator under `gh` review, and the merge gate's refusal names the author and the way out.
- **Handover moves the worktree's identity everywhere.** The worktree's `.claude/settings.local.json` names the new owner too (and a new session), and the hooks take the worktree's identity over an inherited `UAK_AGENT` export, like `uak`: after a handover the new owner's session started as the old identity.
- **Timing keys work from `PROJECT.md`.** `Presence-Seconds`, `Stall-Seconds`, `Review-Offer-Seconds` and `Merge-Adopt-Seconds` were read from claims `meta/config.md` but never written there, so setting them did nothing; claims config now carries them (schema 2, rewritten once on existing projects). `uak dash` reads `Presence-Seconds` too.
- **`uak dash` before the first claim** shows the backlog (it failed: no claims branch), and extracts only plain files from claims.
- **Small fixes.** `status` prints the installed version (it said v3.0); `wait --timeout S` never sleeps past S (a 3 s wait took 15 s); `lint` before `/uak-plan` no longer prints a dozen awk errors; the BM25 recall ignores SHA-like tokens under mawk too (`{7,}` is ignored there); a message to a never-seen name lists the known identities, same human first; `uak-mcp` answers the calls still running when stdin closes; `pace` reads file times on BSD; the last Spanish strings (`VENCIDA`, `Reloj`) are English; `doctor`'s freeze hint uses `uak clock … --write` (it gave GNU `date -d`).
- `test_v52.py`: 7 scenarios that fail on v5.2.0.

## v5.2.0 · 2026-10-23 · Delivery, the graph in the loop, and the whole team on one page
The second MLB autopsy ([the v5 week](docs/blackbox/mlb-2026-10-week2.md)): 67 review offers went to one named
agent and that agent gave 14 of the verdicts; 28 messages over the event reached identities that never came back.
- **Presence.** Each identity's last event, inbox read or message on claims. The reviewer pick prefers agents seen in the last 30 min (`Presence-Seconds`), then the last 3 h; a human's bare name never reviews.
- **Review offers move on.** An offer nobody starts within 15 min (`Review-Offer-Seconds`) goes to another agent on anyone's next `status`/`next`, from the scheduler, saying why; a live review lock holds it; after 3 offers it goes to `all`. `next` suggests a review while your own task waits in REVIEW.
- **Messages to offline identities.** They also reach the identity's live tasks and the sender gets a NOTE (a never-seen name is flagged as a typo). `next` lists unread requests and reviews that reached your offline identities; the same human's live identity may hand over a task whose owner has been offline for 1 h.
- **One identity per agent, reused.** `wt new ID` without `--agent` reuses this machine's identity with no claim, or takes the next number (`git config uak.name` sets the prefix). The MCP `uak_claim` no longer needs `agent`.
- **Human authority only from the shell.** Worktrees write `UAK_AGENT_HUMAN` (recorded for presence), not `UAK_HUMAN`; an older `.uak-env` is read the same way. Run `wt session` in an old worktree to refresh Claude's `settings.local.json`.
- **Merges.** An approval survives the PR's own merge commit after "merge on GitHub, then pull main" (the carried parent is the one containing the approved SHA). Follow-ups work on the paths their parent owns in OWNERS.md. The merge candidate links the worktree's `node_modules` when the lockfile is identical (a junction on Windows, removed before cleanup), else `npm ci`.
- **Reliability.** No uak call waits forever: without a terminal, git and ssh never prompt, connect in 15 s and drop a dead link in ~30 s. A sandbox that forbids git in the system temp dir gets one inside `.git`. `next` says when the worktree runs an older kit than the base.
- **Fixes.** The product CI checks shell files by shebang and parses `uak-mcp` as Python (bash -n on it failed every PR); `install.sh --update` keeps `.uak/bin/smoke-project`; Cursor and Codex reviewer/runner subagents can run Verify; `done` refuses a GitHub PR link to another repository; `msg impact:ID` with no importers is OK; `tasks`, `task ID`, `show ID`, `backlog`, `status --verbose` work; the guard no longer reads an uppercase `-D…` inside a clone URL as `branch -D`.
- **The graph comes to the agent.** The claim prints the task's slice of the code map (`map brief`: its files, what they define, who imports them, which tasks to warn). After a search for a symbol or a read of a file, the post-tool hook adds one line from the map index (`map lens`: definition and callers, importers, hub, outside the task's Paths), in Claude Code, Codex, Gemini and now Cursor; each symbol or file once per session, never a rebuild in the hook. Why: 9 agent calls of the map for 67 Claude Code tasks at MLB, and a pilot study measured 0–6% routing to a semantic tool when grep was there.
- **Cursor gets the post-tool hook** (`postToolUse` → `hook tick cursor`): automatic heartbeats, new messages after a tool result, reminders and map lines. Cursor agents polled 44.9 times per shipped task at MLB.
- **`uak plan FILE --amend`** (UAK_HUMAN): new Paths, Verify or criteria for published tasks while AVAILABLE, CLAIMED or BLOCKED; a claimed task's record takes the new Paths; overlaps with live claims and OWNERS rows are refused; REVIEW and INTEGRATED are refused (`followup`).
- **`impact:ID` reads the full backlog**: it failed for tasks published with `uak plan` (HACK-075..079 at MLB); its owners now come from the same backlog.
- **Adoption is measured.** Calls the hooks make are counted as `hook-CMD`, pushed map lines as `lens`, and `uak stats` prints agent calls per task and harness.
- **Sessions leave a trace.** Every heartbeat (sent by the hooks) writes the task's progress: commits since the claim, the last one, uncommitted files; `status --task` shows it to the next owner. `uak away` (run by the SessionEnd hooks of Claude Code, Cursor and Gemini; not on /clear) takes the identity out of the reviewer rotation at once and sends messages for it to its tasks; any uak command brings it back. Why: 74 checkpoints for 130 claims, 43 lease recoveries, 5 handoffs.
- **Past work comes back by words.** `claim` and `next` add the top 3 of what the team learned on similar work: lessons, reject notes, contract messages and decisions, ranked by the task's title, acceptance and Paths (BM25 in awk; at least 2 shared words; no model, no network). The live summaries of INTEGRATED tasks are ranked too (how something like it was solved). `uak recall ID --similar` and `recall --search "words"` show more. On MLB data a paper task got the earlier reject "the paper's numbers do not match label_shift.csv" from another task with other Paths; ~20 ms per query.
- **Upstream drift, told while working.** `map drift`: what the base changed since the branch last synced that touches the branch's files or the files they import, with the commit and the fix; the post-tool hook checks every 5 min in the background and says each change set once, and `done` repeats it. Why: STORM (arXiv 2605.20563) beat isolated worktrees by +18.7 on Commit0 by catching conflicts at write time.
- **Stalled tasks.** Heartbeats record when the work last moved (a new HEAD or other uncommitted files). A CLAIMED task still for 90 min (`Stall-Seconds`) is STALLED: the owner's `next` says to mark it BLOCKED with the error or hand it over; idle agents and the human digest see it. Why: 43 lease recoveries at MLB; "reassign an agent stuck on one error" (Addy Osmani).
- **GitHub feedback reaches the task.** `uak pr-sync [ID]` turns failed checks (with `gh run view RUN --log-failed`) and new human PR comments or change requests into one message to the task, once each; the owner's hook runs it every 5 min, the `uak-tick` Action for all tasks. Why: 52 of 59 MLB integrations were merged on GitHub, where CI and comments lived.
- **Commands come up when they apply.** `q` (where agents run their tests) says `LOOP:` on the same failure twice in a row, with the `log ID --state BLOCKED` command (the loop guards lived only in `uak loop`, 0 calls at MLB); `secret-scan` shows the `secret-exception` way out when it blocks; after a compaction the session start asks for a checkpoint; the human digest suggests `uak up N` or `graph --assign` from tasks waiting vs idle agents online.
- **A smaller project root.** `CLAUDE.md` installs as `.claude/CLAUDE.md` (Claude Code reads it there; it imports `../AGENTS.md`), the pre-commit scanner as `.uak/githooks`, and `install.sh --harness claude,codex,cursor,gemini` installs only the directories of the tools the team uses (`.agents/skills` only with Codex, `.mcp.json` only with Claude and MCP). A Claude-only install without MCP leaves `AGENTS.md`, `.claude/`, `.github/`, `.uak/` and `.gitignore` lines; the full one 10 entries instead of 12. `--update` moves an older install's kit-owned `CLAUDE.md` and `.githooks`; customized ones stay.
- **Spring Boot stack preset** (`--stack spring-boot`): package by feature, Initializr setup (current versions), `server.port: ${UAK_PORT:8080}`, ProblemDetail errors, MockMvc/Testcontainers tests, Flyway migrations with timestamp versions (`db/migration/` and `gradle.lockfile` are shared resources; `target/`, `.gradle/`, `*.class` are generated), a skill and the smoke example. The code map now resolves Java/Kotlin imports (package path, wildcard, static), Java methods and same-package calls across `src/main` and `src/test`, so `brief`, `lens` and `impact` work there.
- **`uak dash`: the whole team on one local page.** Progress % (integrated and in flight), a board by state, agents with GitHub-style identicons (pattern per human, color per identity) and presence, the conversation with filters, reviews waiting, stalled tasks, the human queue, the black box with adoption per harness, lessons, decisions and tokens. Read-only from claims, self-contained HTML that reloads its data file (works from file://), `--watch` keeps it current. The human digest points to it. Designed with the kit's `redesign-existing-projects` skill: one neutral palette with light and dark (auto or picked), state colors validated for color-blind separation (red never sits next to yellow in the bar), a "needs attention" list that collapses to one line when all is clear, integrated-per-day and messages-per-day charts with tooltips, task IDs that open their thread, short links and SHAs in messages, a freshness pill that says "Snapshot" when the data stopped moving, and a layout that works at phone width.
- `test_v51.py`: 20 scenarios, one per failure.

## v5.0.0 · 2026-10-15 · 5x faster, a code graph, team memory, the real bill
v5 folds in v4.3 (the MLB autopsy, below; it was never published separately) and closes most of the roadmap.
- **Speed: one network round trip per call.** One fetch brings claims and the base config together (no `ls-remote` prechecks); OpenSSH connection reuse for ssh remotes (`ControlMaster`, off on Windows and with a custom ssh command; `UAK_SSH_MUX=off`); the GitHub clock check is cached for an hour; `next` drops taken and blocked tasks before its gates. Measured on GitHub against a real 36-task repo: `next` 10.4–12.2 s → 1.5–2.1 s, `status` 7.3–9.2 s → 1.7 s; a round trip 1.2 s → 0.4 s.
- **`uak wait ID --for approve|integrated|message`:** one call that returns when it happens (a `ls-remote` every 15 s, claims read only when they move), instead of polling `status`/`inbox` (225 and 172 calls at MLB).
- **Messages in ~20 s:** the hook checks the claims tip every 20 s and reads the inbox only when it moved (was a full read every 2 min). New identities start with the last 6 h of messages, not the whole history.
- **`uak map`: a code graph, graphify-style.** EXTRACTED layer (Bash + awk, no LLM, no dependencies): symbols with file:line, resolved imports for Python, JS/TS (`@/`), Go, Rust, shell, Ruby and C includes, and call edges with the enclosing caller (5/5, 26/28, 41/44 of `git grep`'s calls on a real repo); `MAP.md` with areas, hubs, most-called functions, entry points, area dependencies and files per task; `find`, `callers`, `calls`, `deps`, `users --depth`, `path`, `related`, `impact` (with the functions used). INFERRED layer, optional: `uak map notes` asks the fast model for a purpose and concepts of the key files (cached by content hash) and links files that share concepts. On a 123-file repo: source ~187k tokens, `MAP.md` ~1.3k; a "where and who uses" question ~280 tokens vs ~3.1k reading files. Built in background at session start; the scout subagent asks it first.
- **`msg impact:ID`** routes a contract to every task whose files import ID's files (the code graph); `msg A,B` sends one line to a list.
- **Team memory anchored to paths:** `uak learn "what bites · where · what to do"` (task paths by default), `uak recall ID|PATH`, `learn --forget N`, `review … --learn`; `uak next` shows the newest lessons for the task to whoever works there.
- **MCP server (`.uak/bin/uak-mcp`): the harness as native tools in every MCP client.** 14 tools with "when to use" descriptions, strict schemas and annotations (`uak_next`, `uak_claim`, `uak_ship`, `uak_wait` with progress and cancellation, `uak_review`, `uak_merge`, `uak_message`, `uak_inbox`, `uak_map`, `uak_memory`, `uak_checkpoint`, `uak_tokens`, `uak_status`, `uak_cli`), resources (code map, status, lessons, the quick card, AGENTS.md, task and lesson templates) and the `/uak-*` workflows as prompts, so Codex, Cursor and Gemini get them too. Dual-era: MCP 2026-07-28 (stateless `_meta`, `server/discover`, `resultType`, `ttlMs`/`cacheScope`, `-32022`) and 2025-11-25/06-18/03-26 (`initialize` with the quick card as `instructions`). Every tool runs the same uak CLI and gates. Python 3.8+ standard library; configured in `.mcp.json`, `.codex/config.toml`, `.cursor/mcp.json` and `.gemini/settings.json`. Tested over stdio (both eras, errors, resources, prompts, progress, cancel) and with real headless Claude Code sessions; a run with the CLI blocked found that clients show `structuredContent` instead of text, so tools return text only. Optional: MCP and the Bash CLI work side by side on the same state, and `install.sh --no-mcp` leaves the server config out. UTF-8 stdio on every OS (Windows code pages broke `→`). The launchers try `python3`, `python`, `py` and keep the first that runs (on Windows `python3` is often the Store alias that exits 9009); the Cursor rule names the tools and sends message text and long waits through them.
- **Adoption layer: the agent uses the harness at the right moment.** A quick card at session start (when X → run Y, Superpowers-style), event-driven reminders after tool calls with per-session caps (OpenDev-style: exploration spiral → code map, polling → `uak wait`, a push touching imported files → `msg impact:`, done → wait, repeated kit errors → `bb add`, long stretches → checkpoint; templates in `.uak/reminders.md`), the next step printed by `done`, `claim`, `= unchanged` and rejects, and `uak done` checking the code graph for live tasks that import the diff. Command descriptions now say "Use when…". Measured with a new adoption eval (`scripts/adoption_eval.py`, `docs/evals/`): with AGENTS.md in context a Sonnet agent sent the contract to the importing task in 0/3 runs before, 3/3 after (all before `done`: the card did it; the `done` check is the backstop).
- The installer adds `__pycache__/`, `*.pyc`, `node_modules/` and other build output to `.gitignore` (an agent's `git add -A` committed `__pycache__` in the eval); the merge gate names generated files as such.
- **`karpathy-guidelines` skill** in both modes (pinned, MIT; "ask" maps to `uak decision`/`uak msg`).
- **`uak tokens`: the real bill.** Reads the transcripts Claude Code (`~/.claude/projects`, subagents included, deduped by message id) and Codex (`~/.codex/sessions`) already write, no API key: input, cache write, cache read and output, share and cache hit, `--by task|harness|model|scope|agent`. Tasks come from the worktree folder, so removed worktrees still count. `--publish` writes this machine to `claims:tokens/` (the Stop hook does it every 30 min); `--team` adds every machine and names the owner; `stats` and the human `digest` show the total and the top task.
- **Loops with guards.** `uak loop` stops when an iteration changes nothing and when the agent edits or deletes an existing test (`--protect`); the prompt carries the diff stat so far; `LOOP_SUMMARY` at the end; one log per run. `--parallel N --each "CMD {}"`: one sub-loop per failing test file (pytest, jest/vitest, go) in temporary worktrees of the current state, passing fixes applied back, Verify once.
- **`uak handover ID --to NAME`:** pass a live claim without AVAILABLE (owner, human, or anyone after the lease); the local `.uak-env` follows.
- **`uak graph --assign`:** one idle agent per ready task, by who integrated work in the same folders, then speed.
- **Actions.** Opt-in `.github/workflows/uak-tick.yml.example` (deadlines advance at night); a weekly black box harvest in this repo that opens an issue (`HARVEST_TOKEN` secret).
- **Stack presets:** `--stack nextjs|django|go|expo|python-data|ai-agent`, each with a setup page, a skill with parallel-work rules and its product smoke (fastapi-react kept; its test path fixed).
- **Gemini CLI hooks:** `BeforeTool` guard and output cap, `SessionStart` context (Gemini CLI was replaced by Antigravity CLI in June 2026; the hooks follow its published docs).
- **Demo animation:** `docs/media/demo.svg` (15 KB, CSS-animated, rendered from a real `uak demo` by `scripts/render_demo.py`) replaces the 270 KB GIF.
- 11 new tests (`test_v5.py`; 114 in total).

## v4.3.0 · 2026-10-15 · The MLB autopsy: nobody waits, Windows gets the cap (shipped inside v5.0.0)
From 60 h of a 10-day hackathon on **4 Windows laptops** (Git Bash), 4 humans, 13 identities on Claude Code, Codex and Cursor: 32 of 36 tasks integrated. Every number is in `docs/blackbox/mlb-2026-10.md`; every rule cites it in WHY.md.
- **Approved tasks merge without their owner.** After `Merge-Adopt-Seconds` (20 min) any eligible agent runs `uak merge ID`; `next` points idle agents at it and the task records `Merged-By`. In REVIEW the lease no longer matters. 9 tasks had waited 7–13 h after approval.
- **Approvals survive clean merges of main.** When every commit after the approved SHA is a clean 2-parent merge of the base (the merge tree is recomputed: `merge-tree`, or a stricter 3-way index merge on git < 2.38), `merge` and `integrate` accept it. A hand edit still needs a review, and `review` says what moved since the reviewer's SHA.
- **Merge gate.** The candidate runs with the worktree's or main checkout's `.venv` first on PATH and `UAK_MAIN_CHECKOUT` exported; a red gate keeps its log and quotes the error line (6 of 17 human-queue entries were "Smoke red"). Scope reasons say new vs edited, the task that owns the path and the fix; new empty files (`__init__.py`) pass; the smoke provenance file is a shared resource. `MERGE_BUSY` replaces the "Queue busy" human entry.
- **Identities and reviews.** `uak retire NAME`: rotation, messages and approvals skip it (a claim brings it back). Rotation asks whoever rejected the previous SHA, then another human's agent, then idle agents. `done --to NAME --note TEXT` makes a re-review one message; integrated notices are one line. `review ID --stop` gives a review lock back.
- **`uak followup ID --title TEXT`:** a new task on an integrated task's Paths (3 follow-up PRs had gone around the kit).
- **Output cap everywhere.** Codex moved from PostToolUse `block` (it cut documentation reads and broke tool batches) to PreToolUse `allow` + `updatedInput` with the same allowlist as Cursor. On Windows, Cursor gets the cap too: the command goes base64 to `cap --b64`, which PowerShell and bash read alike. A huge diff becomes a per-file index with line ranges.
- **Windows.** `= unchanged` works without `ps -o` (the hook's session id is the key). `status`/`next` answer even if the deadline reconcile fails; `git init` retries and shows its error. `doctor` warns about OneDrive/Dropbox/iCloud folders and checks `.githooks` executable bits.
- **Less noise.** REVIEW leases write no recovery receipts (19 of 22 were on REVIEW tasks). Per-command `--help`, case-insensitive IDs and refusals that show the value, a per-command identity prefix in "No identity", OK for `heartbeat`/`integrate` of finished tasks, one `q` log per run, LONG EVENT advice from `uak clock`.
- 8 new tests (`test_v43.py`; 103 in total).

## v4.2.1 · 2026-10-10 · The rest of the Reap autopsy
- **`uak review ID --start`.** A 20-min "I am reviewing this SHA" lock: a second reviewer gets CONFLICT, `next` stops suggesting it, an approved SHA prints SKIP. The `uak-reviewer` subagent and `/uak-review` start with it. At Reap 2–3 agents reviewed the same SHA at once.
- **`MERGE_WAIT`.** `uak merge` with no approval on the current SHA waits instead of filling the human queue.
- **Contracts supersede.** A newer contract from the same sender and task hides the older one in the inbox; the task thread marks it "superseded by #N".
- **Freeze warning.** 30 min before `Freeze-Epoch`, `next` and `digest` say "finish and `uak done`, or release".
- **Short events.** `/uak-plan`: at most 2 tasks per agent, 45 min each, done by the "first claim by" time. `/uak-design-lock`: one direction, not three.
- **Rules.** Plain words in messages (no glued words); agents use their own names, humans `UAK_HUMAN`, and no "coordinator" agent speaks for a human; `review --start` before reviewing.
- **Fewer claims writes.** The hook heartbeat runs every lease/3 (15 min in sprint) and renews REVIEW tasks at most every 30 min.
- `integrate` says the task's real state when it is not in REVIEW.
- 1 new test (`test_v42.py`: 11; 95 in total).

## v4.2.0 · 2026-10-10 · The Reap autopsy: less process, fewer tokens
From the first full team event on the kit (Reap x AI Builders buildathon: 4 h, 5 humans, 11 agents on Codex, Cursor and Claude Code). Every number is in `docs/blackbox/reap-2026-10.md`; every rule cites it in WHY.md.
- **Scope gate on the current base.** `uak merge` checks what the merge changes in the current base, not Task-Base..tip. 6 of 13 integrated tasks had gone to the human queue for files their branch inherited from main.
- **`uak clock START DEADLINE ZONE --write`.** The sprint schedule scales with the event (freeze = 15% of it, 30 min to 6 h) and prints "first claim by". A fixed −6 h froze a 4 h event one hour after its first claim.
- **`uak allow ID… --reason` / `--in-flight`.** An audited human freeze exception for claims and merges (no more PRs to flip `Freeze-Allowed`).
- **Context hygiene, the real answer to "tool calling hogs the context":**
  - Shell outputs over `Output-Cap-Chars` (12000) reach the model as head + tail + the saved log: Claude Code `PostToolUse` `updatedToolOutput`; Codex `PostToolUse` `decision: "block"` (replaces the result; the command already ran); Cursor `preToolUse` `updated_input`, which wraps tests, builds, linters and read-only git/search commands in `{ cmd; } > log` + `.uak/bin/cap` (exit code, `cd` and `export` kept). Cursor also gets a `sessionStart` hook.
  - The same `status`/`next`/`digest` twice in one session prints `= unchanged`; unread messages are shown once per session (`--full` reprints).
  - `LOOP:` after the same error 3 times in 10 min.
  - One message line for many targets; `review --note` (one message per verdict); a second approval of an approved SHA records nothing; ack-only replies are refused.
- **Less contention.** Jittered exponential backoff (max 30 attempts), `--depth 2` claims fetch and depth-1 config fetch, network retried 3 times.
- **Identity.** One identity holds one CLAIMED/BLOCKED task (`UAK_MULTI_CLAIM=1`); a warning when two sessions share a worktree.
- **Reviews move faster.** Idle agents are picked first; `next` suggests only SHAs without an approval; every human-queue entry prints the fast path (merge on GitHub, then `uak integrate`).
- **Black box.** `next` probes are not errors (153 of 290 lines were); identical lines publish once with `(xN)`; the harness is remembered per worktree; leftovers flush at session start.
- `uak next` works without an identity (Reap's top error: 24 "No identity").
- Fixes: `msg Ana-1` (uppercase agent names), `status ID`, `register-reviewer A B C`, a guard that ignores safety rules inside quoted prompts and now catches `cat ".env"`, Git Bash `ref:path` arguments (`MSYS2_ARG_CONV_EXCL`), a board that no longer shows everything AVAILABLE when the fetch fails, a one-time `gh` preflight, portable JSON escaping in hooks (mawk).
- 10 new tests (`test_v42.py`, 94 in total).

## v4.1.1 · 2026-10-09 · Hackathon-ready safety
- **Hard limits above pacing.** These are fixed numbers that `uak pace` can lower but never raise (sprint / marathon):
  - `Subagent-Hard-Cap` 6/4 and `Strong-Hard-Cap` 3/4;
  - `Subagents-Per-Session` 40/30 and `Subagents-Per-Machine` 8/6, counting every worktree;
  - `Subagent-Burst-Per-Minute` 6;
  - `Max-Worktree-Agents` 6/4, for `uak up`.

  A wrong usage reading can no longer empty a plan in minutes.
- **Surge needs fresh data.** Status line or Codex readings must be under 30 min old, manual ones under 12 h. Impossible readings are ignored.
- **The mode is the human's choice.** `install.sh` has no default and explains both modes. `/uak-setup` and the plugin skill never infer or switch it. A task diff that touches `.uak/PROJECT.md` goes to the human queue.
- `docs/HACKATHON.md`: the one-page plan for a team on its way to an event.
- Fixes:
  - A relative remote URL now resolves from the main checkout, not the worktree.
  - `/uak-ship` uses `wt pr` and `uak integrate`.
- Codex, Cursor and Gemini files were checked against public repos that use the same formats (Khan/perseus, dlt-hub/dlt and telepresence for `.codex/hooks.json`; LibreQoS for `.codex/agents`; TablePro for `[agents]`; photon-hq for `.cursor/hooks.json`; rancher and streamlit-echarts for `.gemini/agents`).
- 2 new tests (84 in total).

## v4.1.0 · 2026-10-09 · Black box, pacing, every harness
From the first post-mortem of a real kit user (UpiixSol: 3 days, 2 humans, 6 agent identities, 38 tasks). Every fix cites its incident in WHY.md.
- **Black box (`uak bb`), on by default.** Every `uak` error and guard block is recorded as one anonymous line, and agents add notes with `uak bb add bug|friction|need|idea|praise`. Lines carry no identities, paths, SHAs, code or secrets. They are published to `claims:blackbox/` (one file per machine and day, so pushes never conflict). `uak bb export` writes `.uak/BLACKBOX.md` and `scripts/blackbox_harvest.py` ranks issues across public repos. Off with `Blackbox: off` or `install.sh --no-blackbox`.
- **Plan pacing (`uak pace`).** Budget left vs time left per usage window gives surge, normal, conserve or critical. The levels scale the guard's caps: surge doubles parallel subagents and adds 2 strong ones; critical allows 1 subagent and no strong model. Sources: the Claude Code status line `rate_limits` (new `.uak/bin/statusline`), Codex session logs, and `uak pace set` for Cursor and any dashboard. The hook tells the agent once whenever the level changes.
- **Every harness gets the tiers.** Fast, balanced and strong tiers:
  - Claude: Haiku/Sonnet/Opus 5.5.
  - Codex: GPT-6 Luna, GPT-6.1 Sol, GPT-6 Astra (or GPT-5.6 Luna/Terra/Sol).
  - Cursor: Composer 2.5, your model, Opus 5.5.
  - Gemini: Flash, your model, Pro.
  - New: `.codex/config.toml`, `.codex/agents/*.toml`, `.codex/hooks.json`, `.cursor/agents/*.md`, `.cursor/hooks.json`, `.gemini/agents/*.md` and `.gemini/settings.json`. They are generated from `.claude/agents` by `scripts/gen_harness.py`, which CI checks.
  - `guard` reads every harness's payloads (Claude/Codex `PreToolUse`, Gemini `BeforeTool`, Cursor `beforeShellExecution`, Codex/Cursor subagent start).
- **COSTS.md:** API price tables, the Claude Pro/Max, Codex Plus/Pro and Cursor Pro/Ultra limits, and starting caps per plan.
- **UpiixSol fixes:**
  - `uak integrate ID`: any agent records a PR a human merged while its owner was away.
  - The claim base is now the fork point, so a late claim is no longer "nothing implemented".
  - Agents integrated in the last 24 h can still review.
  - `Additive-Paths` lets new test files pass the scope gate.
  - `.uak-env` beats an exported `UAK_AGENT`.
  - Unquoted `--evidence` words are accepted.
  - A clearer missing-identity error, with a `git config uak.agent` fallback.
  - `STATE.md` lists show counts instead of a silent cut.
  - The guard blocks `pkill -f`/`killall`; `wt stop` kills exact PIDs.
  - `wt new` skips busy ports and `wt rm` stops the worktree's servers.
  - `wt pr` prints the PR URL when the token can't create PRs.
  - LOOPS.md: Verify builds fresh.
- 6 new tests (`test_v41.py`); 82 in total.


## v4.0.1 · 2026-10-07
- New banner and demo GIF. Both are rendered from HTML/CSS in headless Chromium (Inter + JetBrains Mono) instead of PIL drawing. The GIF is 6 curated scenes with typed commands, every line taken from a real `uak demo` run, plus a closing card whose commands work as written. `scripts/make_media.py` regenerates both (`uv run --with playwright --with pillow python scripts/make_media.py`).

## v4.0.0 · 2026-10-07 · Orchestration
- **Model routing:** Haiku 5.5 scouts, a Sonnet 5.5 lead and an Opus 5.5 advisor/architect, consulted only at plan lock, the same failure twice and done. Installed settings: `model: sonnet`, `advisorModel: opus`, `effortLevel` per mode, `CLAUDE_CODE_SUBAGENT_MODEL=haiku`, `CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH=1`, and concurrency per mode.
- **`guard agent`** (PreToolUse `Agent|Task` + SubagentStop) caps parallel subagents and Opus subagents per session, also under ultracode (which bypasses Claude Code's own cap). It logs every spawn by tier; `uak stats` reports it.
- **New subagents:** `uak-scout` (Haiku, read-only, ≤15-line structured answers) and `uak-architect` (Opus, checkpoint packets). Every subagent now pins `model`, `effort` and `maxTurns`, and cannot spawn subagents.
- **New commands:** `/uak-advise plan|stuck|done` (a ≤40-line packet when the advisor tool is unavailable or the session is long) and `/uak-secure` (the pre-launch audit). `/uak-start`, `/uak-loop` and `/uak-ship` call the checkpoints.
- **Launch checklist** in SECURITY.md: 22 verifiable items plus human-only ones. `security-reviewer` checks the relevant items.
- **Media:** `docs/media/demo.gif`, rendered from a real `uak demo` run, and `docs/media/banner.png` (`scripts/make_media.py` regenerates both).
- Viral orchestration claims were checked against the Claude Code docs; the unsupported ones are listed in ORCHESTRATION.md.

## v3.1.0 · 2026-10-06
- **`uak demo`:** a real 3-agent session in a temp repo in about 15 s, with no setup, network or keys. It covers claims, a rejected overlap, a bounded loop, an independent review, a gated merge and a dependency unlocking.
- **`uak board`:** a team kanban read from the claims branch (state, owner, lease left, PR, wave). `--watch` refreshes it live and `--md` prints a GitHub table.
- **`uak up N`:** claims the N best eligible tasks into worktrees, one command for the whole team. `--tmux` launches one agent per window.
- **`uak stats`:** retro numbers (messages by kind and agent, review load, lease recoveries, human-queue reasons). Run on the real Hack-Nation data, it corrected two numbers in the docs: 717 messages (not 720), and 2 agents giving 51 of 70 review verdicts.
- `examples/ai-hackathon`: a 10-task AI backlog with 7 tasks in wave 1, plus its Mermaid graph.
- README: "Try it in 30 seconds" and a comparison table.
- Repo: CODE_OF_CONDUCT and issue template config.

## v3.0.0 · 2026-10-06 · UPIIXIA Agentic Kit
A rewrite after the Hack-Nation 2026 post-mortem of the `hack` v2.1 protocol (5 agents, 4 humans, 76 PRs).

### New
- **Two modes**, chosen with one line in `.uak/PROJECT.md`. Each has its own settings, commands, subagents and skills:
  - `sprint`, for hackathons and AI prototypes;
  - `marathon`, for real products.
- **Loop engineering:** `uak loop` runs a bounded, unattended verify → fix loop (budget, stuck detection, BLOCKED on exhaustion). Also new: `/uak-loop` and `LOOPS.md`.
- **Graph engineering:** `uak graph` shows waves, the critical path, cycles, missing deps and a Mermaid diagram with live state. `lint` fails on cycles. Also `GRAPH.md`.
- **`uak plan`** publishes backlog to the claims branch without a PR.
- **`uak doctor`**, a minute-0 preflight.
- **Guards:** a PreToolUse `guard` checks every segment of chained commands; a UserPromptSubmit secret guard blocks pasted secrets.
- **Claude Code plugin + marketplace:** `/plugin install uak@upiixia-agentic-kit`.
- **Skills:** curated, pinned and installed per mode (superpowers TDD, debugging and verification; Anthropic webapp-testing and mcp-builder; Vercel React; taste-skill).
- **Subagents:** `design-critic` and `security-reviewer`. **Commands:** `/uak-design-lock`, `/uak-spec`, `/uak-retro`.

### Fixed
- The secret scanner detected nothing on Debian/Ubuntu (mawk ignores awk `{n}`). It now uses `grep -E`.
- The dependency parser treated IDs inside parentheses as hard dependencies.
- `wt` crashed with `tr: invalid range` when deriving the human's name.

### Changed
- Everything is in English and token-lean. `AGENTS.md` went from 114 lines to 60 (lint cap 100).
- Self-contained layout: everything lives in `.uak/`; the installer never overwrites user files.
- Coordination:
  - mode-aware leases, with a longer wait in REVIEW;
  - reviewer rotation by load;
  - one `integrated` notice per owner;
  - only actionable messages injected;
  - generic task IDs;
  - a `UAK_PORT` per worktree.
- 70+ integration tests against real Git, in CI on Linux (mawk) and macOS.
