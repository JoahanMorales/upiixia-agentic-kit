## UAK-219 · The guard of generated pages refuses a generator it cannot vouch for: a symbolic link, a file named like a flag, a local interpreter

- **Type:** fix
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** UAK-213
- **Paths:** kit/.uak/bin/lib/review-merge.sh, kit/.uak/docs/WHY.md#row:UAK-213, kit/.uak/tests/test_generated_scope.py, kit/.uak/tests/timings/test_generated_scope.txt
- **Acceptance:**
  - a generated page goes to the human when the generator, or any file argument of the base's command, is a symbolic link in the base (mode 120000), or lies under a directory that is one. Why: the second review of UAK-213 (2026-11-30) landed a forged page with no human in a scratch gate: the command was `bash scripts/link.sh`, `scripts/link.sh` linked to `../real/gen.sh`, `real/` was in the task's Paths, and the branch rewrote `real/gen.sh` and the page; the guard watches the directory of the word, not of what the word points to
  - a word that begins with `-` and names a file of the base is not skipped as a flag: the page goes to the human. A first word that names a file of the base (`./bash`, `bash` when the base has a file `bash` at its root) is not taken for the interpreter: the page goes to the human
  - nothing else changes: the lines of this repository (`python3 scripts/kit_hashes.py`, `python3 scripts/gen_pages.py`) are accepted as before, and every case of UAK-213 still holds; each new refusal is a real run of the gate that lands the forgery before the fix and refuses it after, and the before and after are in the hand-in
- **Tests:** a_generator_that_is_a_link_goes_to_the_human, a_file_named_like_a_flag_goes_to_the_human, a_local_file_named_like_the_interpreter_goes_to_the_human
- **Verify:** `python3 kit/.uak/tests/test_generated_scope.py && python3 kit/.uak/tests/test_gate_scope.py && python3 kit/.uak/tests/test_merge_engine_policy.py`
- **Next step:** `rm_genlib_guard` in kit/.uak/bin/lib/review-merge.sh (how each word of the command is resolved against the base, and where flags are skipped); the cases of kit/.uak/tests/test_generated_scope.py; a comment in that library must not contain the basename of a page of `lib/` (the gate would then count the page as a file it loads); the gate's library is the human's file, so this merge goes to the human
