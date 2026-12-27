# v7.1 amend: UAK-444, the digest may make one more fetch for the box branch

The claims fetch is in a function the task does not hold.

## UAK-444 · The dashboard's reader, the digest and the harvest read the black box, the ledger rows and the token rows from claims-box and from claims

- **Type:** feature
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** -
- **Paths:** kit/.uak/bin/lib/dash.py#snapshot, kit/.uak/bin/lib/status.sh#digest_run, scripts/blackbox_harvest.py#kit_lines, kit/.uak/tests/test_box_branch_readers.py, kit/.uak/tests/timings/test_box_branch_readers.txt
- **Reads:** kit/.uak/bin/lib/metrics.py, kit/.uak/bin/autopsy, kit/.uak/bin/tokens
- **Test-First:** yes
- **Acceptance:**
  - what was seen (2026-12-16, main 2f26f717b): `grep -rln "blackbox/\|tokens/"` lists the readers: `dash.py` `snapshot` (which metrics, timeline and autopsy use), `stats` (fetches `claims` and reads `blackbox/*.md` and `tokens/*.md`), `garden` (`git ls-tree … -- blackbox/` on claims), `status.sh` (the digest's token line reads `$TX/tokens`) and `scripts/blackbox_harvest.py` (`contents(repo, "blackbox", "claims")`). All read the claims branch only
  - after: these three read `blackbox/`, `metrics/` and `tokens/` from `claims-box` when that branch exists, and from `claims` too (`stats` and `garden` are UAK-469) (older events stay there): the files of both are joined, the newer file wins when one machine and day is on both; a missing `claims-box` is no error
  - `dash.snapshot` lays the claims-box files into the snapshot folder it already makes, so the read metrics, timeline and autopsy need no change; `digest_run` fetches `claims-box` only for its token line, in the same fetch
  - the harvest script reads both branches of a repository
  - the test builds a bare remote whose claims branch holds day 1 and whose claims-box holds day 2 (made by hand, so it does not wait for UAK-443) and checks the read `uak metrics --json` (through `dash.snapshot`), the digest's token line and the harvest's `kit_lines` (with a stand-in for `gh`) each count both days
  - (amend 2026-12-22, asked by the author) where a line above says the digest reads the box branch "in the same fetch" as claims: that fetch lives in `tx.sh#fresh_state`, which this task does not hold. The digest may make one more fetch for the box branch (depth 1), and one that deepens it only when a file is on both branches and must be dated; a fetch that fails for another reason than a missing branch is said in one line and claims is still counted
- **Tests:** dash_snapshot_joins_both_branches, digest_tokens_read_both, harvest_reads_both, no_box_branch_is_no_error
- **Verify:** `python3 kit/.uak/tests/test_box_branch_readers.py`
- **Next step:** `snapshot` in kit/.uak/bin/lib/dash.py, where the claims tree is extracted
