# v7.1 amend: UAK-456, a handover moves no machine, ways out that work, bounded exemptions

The first review found a receiver locked out by a handover and a printed way out that does not work in a worktree.

## UAK-456 · One agent name is refused on a second machine while it is active on the first

- **Type:** feature
- **Priority:** P1
- **Estimate:** 4 h
- **Depends on:** -
- **Paths:** kit/.uak/bin/lib/tx.sh#identity_case_check, kit/.uak/bin/uak-coordination#coord_event, kit/.uak/docs/WHY.md#new:row:UAK-456, kit/.uak/tests/test_identity_one_machine.py, kit/.uak/tests/timings/test_identity_one_machine.txt, scripts/claims_diff.py#normalize
- **Reads:** kit/.uak/bin/tokens, kit/.uak/bin/bb, kit/.uak/bin/lib/claim.sh#handover_mutate
- **Test-First:** yes
- **Acceptance:**
  - what was seen (2026-12-16, main 2f26f717b): `identity_case_check` (tx.sh:238) refuses only a name that differs in case; `coord_event` writes Agent, Started, Events and Human in `meta/agents/NAME.md`, never where the identity runs. In the largest project's ledger rows one reviewer name worked from the lead's machine and from a teammate's laptop in the same hours, including a merge; two more names did the same
  - after: `coord_event` writes `Machine:` (the number `tokens` and `bb` already use: cksum of the host name modulo 100000) and `Machine-Seen:` on every write; a write from another machine while `Machine-Seen` is within `Presence-Seconds` (default 1800) is refused before anything is written: "NAME is active on another machine (seen N min ago): take your own name (UAK_AGENT=NAME-2 or git config uak.name PREFIX), or wait N min"
  - a human's own name (UAK_HUMAN = UAK_AGENT) is never refused; a `handover` to this identity on this machine moves `Machine` with it
  - the test: two clones that report different host names (a stand-in `hostname` on PATH) write as `ana-1`: the second is refused within the window and passes after it; a human name passes on both
  - (amend 2026-12-21, asked by the author) the lines `Machine:` and `Machine-Seen:` that `coord_event` now writes to an agent file make test_claims_perf.py (old and new engines write the same tree) differ on a developer machine. The task holds `scripts/claims_diff.py#normalize` for this only: it drops those two lines before comparing, as it does for the lines of UAK-452; no existing test line changes
  - (amend 2026-12-21, after the first review) four corrections. (1) A handover does NOT move `Machine` or `Machine-Seen` of the agent that receives the task: the line above that says it moves them locked a receiver out of its own machine for the whole window (the giver's worktree is always on the giver's machine, and the handover's own message sends the receiver to fetch on another machine). Only a write made AS an agent, from a machine, sets that agent's two lines. (2) The refusal names only ways out that work when followed to the letter from where the command was run: in a task worktree the name comes from `.uak-env`, so the sentence does not offer `UAK_AGENT=…` or `git config uak.name` there; it says how long to wait, and how to take a new name for new work (`wt new ID --agent NAME`); the test runs each way out it prints. (3) The minutes are true under clock skew: the wait printed is the window plus the skew, and a `Machine-Seen` more than one window in the future is ignored, as today. (4) The exemptions the author added are kept and bounded: a CI runner (`CI` or `GITHUB_ACTIONS` exactly `true`) is not refused and writes no `Machine`; the names `scheduler` and `github` are exempt only for the writes the kit itself makes under them (the tick and the forge events), so a claim, a done or a review made as `scheduler` from a second machine is refused like any other name; a near name (`scheduler-2`, `sam-1`) is never exempt. The row of WHY.md lists the limits: a shared checkout (network drive, container) counts as one machine, and a missing `cksum` writes no `Machine`
- **Tests:** a_second_machine_is_refused_while_active, it_passes_after_the_window, a_human_name_is_never_refused, handover_moves_the_machine
- **Verify:** `python3 kit/.uak/tests/test_identity_one_machine.py`
- **Next step:** `identity_case_check` in kit/.uak/bin/lib/tx.sh
