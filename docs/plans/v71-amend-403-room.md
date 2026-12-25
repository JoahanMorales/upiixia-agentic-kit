# v7.1 amend: UAK-403 makes room in AGENTS.md

Why: AGENTS.md is at its limit of 1300 words, so the block fits only if rule 9 gives back text that is history or no longer true.

## UAK-403 · Kit authors read the Windows traps before they write a test

- **Type:** docs
- **Priority:** P2
- **Estimate:** 1 h
- **Depends on:** -
- **Paths:** AGENTS.md, docs/perf-windows.md
- **Reads:** scripts/kit_lint.py, kit/.uak/bin/lib/lint.sh
- **Test-First:** no (a document)
- **Acceptance:** what was seen (2026-12-15; follow-up I16): AGENTS.md rule 2 lists the macOS traps (Bash 3.2, BSD awk, `pwd -P`) and none of Windows; `grep -rn cygpath AGENTS.md kit/.uak/docs/` finds nothing. The reviews of v7.0 met each of: paths `D:/` against `/d/`, Git Bash expanding globs and braces in an argument a native program gets, a stand-in on PATH that a native program does not see, CRLF in files a test writes, after: a block of at most 8 lines under rule 2: use the path form git prints (`git rev-parse --show-toplevel`), `cygpath -w` only for a native Windows program; quote an argument with `*` or `{` for a native program; put a stand-in on PATH as an `.exe`-free script only for bash callers; write test files with `newline="\n"` (Python) or `printf`; each line names the review or the incident it comes from, the file stays at or under the 1300 words `uak lint` allows (it has 1300 today): room comes only from rule 9, whose parenthesis on an open question (run 45645537660) moves to docs/perf-windows.md and whose sentence on what no test prints yet goes if it is no longer true; no other rule changes, `python3 scripts/kit_lint.py` and `bash .uak/bin/uak lint` pass
- **Tests:** none
- **Verify:** `python3 scripts/kit_lint.py`
- **Next step:** rule 2 "Portability" of AGENTS.md
