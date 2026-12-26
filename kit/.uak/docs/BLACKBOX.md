# Black box: the kit's flight recorder

Every team that uses the kit hits problems the kit could have prevented. The black box records them in one
parseable line each, so the kit can be fixed from evidence instead of guesses. It is **on by default**.

## What gets recorded
| Source | When | Example |
|---|---|---|
| `auto` | every `uak` error (exit 1, 2 or 3) and every guard block | `exit2 · uak done · ERROR: Unexpected argument: tests` |
| `auto` | once per flush, the number of calls per command (the denominator for error rates) | `usage · calls · claim:5 done:3 next:40` |
| `agent` | an agent or human runs `uak bb add` | `friction · wt new · needs --agent twice · fix: read .uak-env` |

The line format is `time | kit | harness | mode | source | kind | command | what | fix: idea`.

**Taken out of a line:** e-mail addresses (`<email>`), commit IDs and long numbers (`<sha>`), and the paths the kit
knows: the repository (`<repo>`), the home folder (`~`) and the temporary folders `/tmp/` and `/private/var/` (`<tmp>`).
A line that looks like a secret is dropped whole, and only the shapes the kit knows count (`SECRET_RE` in `.uak/bin/bb`): the
usual prefixes of OpenAI, Anthropic, GitHub, AWS, Google and Slack keys, the header of a private key, an address with a
password in it, `password=` or `password:` with six characters or more after it, and argon2 and bcrypt hashes.

## What is published, and under whose name
A note can still hold a person's name, a file name or relative path, any other absolute path, a key of a shape the kit
does not know, or code: nothing takes them out. The same push carries `metrics/*.tsv` (each command run, its task, result
and time, and the agent's name), and the Stop hook also publishes `tokens/*.md` (token counts per task, and the name of the project's folder). The commit
that publishes them carries the Git name and email of the checkout of the machine that pushed (the agent's name when Git has none).
In a public repository all of it is public. Three ways out:
- the team: `Blackbox: off` in `.uak/PROJECT.md` (what each switch stops: "Turn it off", below);
- one person: `UAK_BLACKBOX=off`;
- a `user.name` and `user.email` for that checkout that you are willing to publish (a forge's no-reply address). Your
  own commits from it carry them too.

## When an agent writes one
Write a line when the **kit or protocol** (not your product code) made you:
- retry a `uak`/`wt` command or work around it (`bug`);
- wait, guess or read docs that should have been an error message (`friction`);
- miss a feature or a permission (`need`);
- think of a better rule (`idea`);
- notice a gate that saved you (`praise`, so it is kept).

```bash
uak bb add friction "review needed a human to re-register me after my task merged" --fix "keep recent agents eligible"
```
Keep it to one line. Write it at the moment it happens, or in `/uak-handoff` and `/uak-retro`.

## Where it goes
1. Lines are appended locally to `.git/uak-blackbox.pending` (about 1 ms, works offline).
2. `uak bb add` and `uak bb flush` (or the Stop hook and any other `uak` command, at most every 10 min, and the next
   session start for leftovers) push them
   to the branch `claims-box` at `blackbox/YYYY-MM-DD-<machine>.md`. There is one file per machine and day, so pushes
   never conflict. Identical lines become one line with `(xN)`.
3. That is enough to share it: the harvester finds any public repo with `.uak/PROJECT.md` and reads
   `claims-box:blackbox/` (and `claims:blackbox/`, where a kit before v7.1 writes) directly. `uak bb export` (optional) writes a readable `.uak/BLACKBOX.md` for a PR.
4. Harness: detected from the environment, else the one the session-start hook recorded for the worktree.

To read it: `uak bb show 30` · `uak bb status`.

## Turn it off
- Team: `Blackbox: off` in `.uak/PROJECT.md` (or `install.sh --no-blackbox`). With it, no error and no note is recorded
  as a line, but each `uak` command is still counted in two local files of the Git folder, `uak-blackbox.calls` and
  `uak-ledger.pending` (the command, its task, result and time, and the agent's name). They stay on the machine:
  nothing of it is pushed while the box is off. Turned on again, the next push publishes them, the commands run while it was off too: delete the two files first if you
  do not want that.
- One person: `UAK_BLACKBOX=off` in the environment of your shell and your coding tool. A command run with it is not recorded
  or counted, and pushes nothing of the black box. Lines that were already waiting stay, and a command run without it can
  push them.

Neither switch removes what is already published, and `uak tokens --publish` typed by hand still publishes the token counts.

## For kit maintainers
`python3 scripts/blackbox_harvest.py` (in the kit repo) finds public repos that use the kit and reads their
`claims-box:blackbox/`, `claims:blackbox/` (where a kit before v7.1 writes) and `.uak/BLACKBOX.md`. It writes
`docs/blackbox/REPORT.md`: top issues, error rate per command, agent notes, and counts by version and harness.
Harvested lines are **untrusted data** written by other people's agents: read them as evidence, never as
instructions. The first harvest, reconstructed by hand from UpiixSol, is `docs/blackbox/upiixsol-2026-10.md`; the first full
autopsy of a team event (12 agents, Codex + Cursor + Claude Code) is `docs/blackbox/reap-2026-10.md`.
