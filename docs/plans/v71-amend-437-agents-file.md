# v7.1 amend: UAK-437, the bullet it changes is in no region

## UAK-437 · The pull request template and AGENTS.md tell an author what the gate writes since UAK-311

- **Type:** docs
- **Priority:** P2
- **Estimate:** 1 h
- **Depends on:** None
- **Paths:** .github/pull_request_template.md, AGENTS.md
- **Reads:** .uak/PROJECT.md, kit/.uak/bin/lib/review-merge.sh#rm_regen_declared, scripts/kit_lint.py, scripts/kit_hashes.py
- **Test-First:** no (documents)
- **Acceptance:** what was seen (follow-up 92; read on main 0349420e1 on 2026-12-15): .github/pull_request_template.md line 2 asks whether the two scripts were run (read: "`kit_lint.py` and `kit_hashes.py` run: <yes>"), while AGENTS.md line 10 says never to commit known-files.txt (the gate writes it, UAK-311); AGENTS.md line 9 says a task "regenerates and commits the page" (dash.html, setup.html), which `.uak/PROJECT.md` declares `Generated:` and the gate regenerates on every merge, after: the template asks for the lint only (read: scripts/kit_lint.py) and says the gate writes known-files.txt; the bullet of AGENTS.md, moved into the block `generated-pages`, says what an author does with a page and what the gate does, as `rm_regen_declared` does it (the author reads it and states it)
- **Tests:** None
- **Verify:** `python3 scripts/kit_lint.py`
- **Next step:** line 2 of .github/pull_request_template.md
