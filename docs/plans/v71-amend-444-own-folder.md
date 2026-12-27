# v7.1 amend: UAK-444, no reader writes through a link; a file on both branches is read whole

The first review made the digest overwrite a file outside through a link held on claims.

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
  - (amend 2026-12-22, after the first review) (1) No reader writes through anything a branch holds: what the digest takes from the box branch is laid in a folder of its own that the kit creates, never inside the checkout of claims, and never through a link or onto a path that is not a plain file in a plain folder; a test holds a link (a file and a folder) on claims with the same name on the box branch and shows that a file outside is untouched. (2) A black box or metrics file of one machine and day that is on BOTH branches is read whole: when one copy begins with all the lines of the other, the longer one is read; otherwise the lines of the older copy and then the lines of the newer one (the day a machine moves to the box branch its morning lines stayed on claims: "the newer file wins" dropped them). A token file on both branches still reads the newer one, told by what the file itself says when it can be, so that no fetch of the whole history is needed; a fetch that deepens is bounded (at most 50 commits) and, past it, the box copy is read. (3) A name clash (a folder where a file is, a name over 200 characters) is one line of error or a skipped entry, never a traceback, in each reader. (4) The digest makes each folder once, not once per file
- **Tests:** dash_snapshot_joins_both_branches, digest_tokens_read_both, harvest_reads_both, no_box_branch_is_no_error
- **Verify:** `python3 kit/.uak/tests/test_box_branch_readers.py`
- **Next step:** `snapshot` in kit/.uak/bin/lib/dash.py, where the claims tree is extracted
