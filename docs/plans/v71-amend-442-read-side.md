# v7.1 amend: UAK-442 also holds the functions that read the mark

The mark is read by functions the task did not hold.

## UAK-442 · `uak inbox` keeps its read mark on the machine and publishes it with the agent's next write

- **Type:** feature
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** -
- **Paths:** kit/.uak/bin/lib/messages.sh#msg_ack_mutate,#msg_last_read,#msg_select,#msg_inbox_run,#new:msg_mark_local, kit/.uak/docs/CLI.md#row:inbox, kit/.uak/bin/lib/tx.sh#mutate, kit/.uak/tests/test_inbox_mark_local.py, kit/.uak/tests/timings/test_inbox_mark_local.txt
- **Reads:** kit/.uak/bin/lib/messages.sh#msg_seen_all,#msg_inbox_run, kit/.uak/bin/lib/commands.tsv
- **Test-First:** yes
- **Acceptance:**
  - what was seen (2026-12-16, main 2f26f717b): `msg_ack_mutate` writes `inbox/read/$AGENT.md` in the claims clone (messages.sh:442), so every `uak inbox` that reads a new message is one push to claims. In the largest project's claims history (`awk` over the subjects of `git log origin/claims`, 1,309 commits): 70 commits are `uak: inbox`, each one moving the ref that claims, hand-ins and verdicts must win
  - after: `uak inbox` writes the mark to `uak-inbox-read/AGENT` in the main checkout's git dir and makes no claims commit; what it shows and the "unread" count on this machine read that file first
  - the next transaction of the same identity on that machine (any command that pushes to claims) carries the mark into `inbox/read/AGENT.md` in its own commit, when the local mark is newer; a mark older than the one on claims is never written
  - presence (`msg_seen_all`) still counts the identity's other writes; the CLI row of `inbox` says the read mark reaches claims with the next write
  - the test: three `uak inbox` calls make no claims commit; a `heartbeat` afterwards carries the newest mark; another machine's clone reads it after that; a mark on claims newer than the local one is kept
  - (amend 2026-12-21, asked by the author) the Paths held only the side that writes the mark; the side that reads it lives in `msg_last_read` and `msg_select` (the 6-hour window of a new identity and the Thread-Read of a claim), and `msg_inbox_run` still opens a transaction. The task also holds those three functions, one new helper `msg_mark_local` that reads and validates the local file, and the row `inbox` of CLI.md (the line that says the read mark reaches claims with the next write). `uak inbox`, with or without `--ack`, makes no commit and no push; where it fetched before reading on main it still may, and offline it answers from what the clone already has, saying so
- **Tests:** inbox_makes_no_claims_commit, the_next_write_carries_the_mark, an_older_mark_never_overwrites, this_machine_reads_its_own_mark
- **Verify:** `python3 kit/.uak/tests/test_inbox_mark_local.py`
- **Next step:** `msg_ack_mutate` in kit/.uak/bin/lib/messages.sh (line 441 builds the file); `mutate` in lib/tx.sh for the carry
