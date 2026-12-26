# PROJECT (marathon mode, adopted)
> This project already existed. The kit's settings live here; what the product is lives in README.md.

## Purpose
See README.md.

## Executable config
```text
Mode: marathon
Backlog-Proposed-Epoch: 0
Backlog-Approved: no
Autonomy: yes
Auto-Merge: no
Review-Mode: gh
Plan-Channel: claims
Freeze-Epoch: 0
Lease-Seconds: 14400
Review-Lease-Seconds: 86400
Events-Per-Session: 150
Checkpoint-Percent: 60
Merge-Lease-Seconds: 1800
Merge-Wait-Seconds: 180
Max-Parallel-Subagents: 3
Opus-Subagents-Per-Session: 4
Pace: auto
Subagent-Hard-Cap: 4
Strong-Hard-Cap: 4
Subagents-Per-Session: 30
Subagents-Per-Machine: 6
Subagent-Burst-Per-Minute: 6
Max-Worktree-Agents: 4
Blackbox: on
Live-URL: -
Additive-Paths: -
Gate-Files: -
Test-First: yes
Pilot-Paths: @PILOT@
# Merge-Engine-Checks: @CHECKS@
```
