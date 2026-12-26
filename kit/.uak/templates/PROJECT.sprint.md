# PROJECT · <event name> (sprint mode)

> Filled in by `/uak-setup` with the human at minute 0. uak reads the flat fields of the last block from
> the remote `main`, so a stale worktree can never change permissions.

## Event
| Field | Value |
|---|---|
| Event / challenge | `<name, number, official URL>` |
| Start | `<YYYY-MM-DD HH:MM IANA zone>` |
| Official deadline | `<YYYY-MM-DD HH:MM IANA zone>` · platforms: `<platform, form, repo>` |
| Freeze | `uak clock START DEADLINE ZONE --write` (15% of the event, 30 min to 6 h) → `Freeze-Epoch` |
| Clean rehearsal / plan B | `<deadline − 2 h>` |
| Internal submission | `<deadline − 1 h>` |
| Humans | `<name: role>` · submission owner: `<name>` (starts at T−8 h) |
| Agents | `<name-1, name-2>` per human (max 2) |
| Machines | `<laptop, Jetson…>` · ports already taken: `<8000…>` |

## Official rubric (weights sum to 100)
| ID | Criterion | Weight | Evidence in the demo |
|---|---|---:|---|
| C1 | `<criterion>` | `<%>` | `<step or artifact>` |

## Event rules
| Topic | Confirmed rule | Source |
|---|---|---|
| AI use / prior code | `<...>` | `<URL>` |
| Data and licenses | `<...>` | `<URL>` |
| Pitch and video limits | `<duration and format for each>` | `<URL>` |
| Repository requirements and disqualification rules | `<...>` | `<URL>` |
| Sponsor requirements, if required by the official rules | `<... or none>` | `<URL>` |

## Plan B
- A video of the whole flow at `<path>` (v1 at T−50%, final at T−2 h). Use it if `<network, mic, external API>` fails.

## Executable config
A human sets `yes`. A missing field means `no`.

```text
Mode: sprint
Backlog-Proposed-Epoch: 0
Backlog-Approved: no
Autonomy: yes
Auto-Merge: yes
Review-Mode: claims
Plan-Channel: claims
Freeze-Epoch: 0
Lease-Seconds: 2700
Review-Lease-Seconds: 14400
Events-Per-Session: 100
Checkpoint-Percent: 60
Merge-Lease-Seconds: 1800
Merge-Wait-Seconds: 180
Merge-Adopt-Seconds: 300
# Names, comma-separated, that merge an approved task for its owner at once (a lead). `-`: nobody.
Mergers: -
Max-Parallel-Subagents: 4
Opus-Subagents-Per-Session: 2
Pace: auto
Subagent-Hard-Cap: 6
Strong-Hard-Cap: 3
Subagents-Per-Session: 40
Subagents-Per-Machine: 8
Subagent-Burst-Per-Minute: 6
Max-Worktree-Agents: 6
Blackbox: on
Live-URL: -
Additive-Paths: -
# Git-ignored files the merge gate's checkout needs, comma-separated (local.properties, web/.env). `-`: none.
Gate-Files: -
Test-First: yes
```
