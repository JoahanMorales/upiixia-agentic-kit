# v7.1 amend: UAK-463 holds the test of the printed digest

Why: The repair of UAK-463 changes what one line of test_digest_waiting.py reads; that change was allowed on 2026-12-24 and its Paths did not hold the test.

## UAK-463 · A human name that is the hint's placeholder is refused

- **Type:** bug
- **Priority:** P2
- **Estimate:** 1 h
- **Depends on:** -
- **Paths:** kit/.uak/bin/uak-coordination#coord_mark_human, kit/.uak/tests/test_human_placeholder.py, kit/.uak/tests/timings/test_human_placeholder.txt, kit/.uak/bin/lib/done.sh#integrate_human_only, kit/.uak/bin/uak-coordination#coord_allow_mutate, kit/.uak/tests/test_digest_waiting.py#printed
- **Reads:** kit/.uak/bin/lib/hints.sh, kit/.uak/bin/lib/workspace.js
- **Test-First:** yes
- **Acceptance:** what was seen (2026-12-16, main 2f26f717b): 21 hints in lib/*.sh and uak-coordination print `UAK_HUMAN=NAME`; nothing refuses that word as a name. One project's DECISIONS records an `allow` by the human "TU_NOMBRE": a person typed the hint's placeholder, after: before anything is written, a human name equal (case-blind) to `NAME`, `HUMAN`, `YOUR_NAME`, `TU_NOMBRE`, `TUNOMBRE`, `NOMBRE`, `USER`, or one written with `<` or `>`, is refused: "UAK_HUMAN is the person's own name, not the placeholder NAME of the hint", the test: `allow` with each placeholder is refused and writes nothing; a real name passes
- **Tests:** placeholders_are_refused, a_real_name_passes
- **Verify:** `python3 kit/.uak/tests/test_human_placeholder.py`
- **Next step:** the first line of `coord_mark_human` in kit/.uak/bin/uak-coordination
