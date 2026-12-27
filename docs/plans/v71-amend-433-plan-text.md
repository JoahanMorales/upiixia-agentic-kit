# v7.1 amend: UAK-433 tells the session how to run Verify

Why: The proof now asks for a Verify whose folder is shown; the plan the step writes for the session is the place that can say so, because the prompt's exact text is pinned by a test.

## UAK-433 · The Codex proof fails a run where the author never ran Verify, and its stand-in catches each forced check

- **Type:** test
- **Priority:** P2
- **Estimate:** 4 h
- **Depends on:** None
- **Paths:** scripts/codex_proof_steps/e2e.py#run,#report, kit/.uak/tests/test_codex_end_to_end.py, kit/.uak/tests/timings/test_codex_end_to_end.txt, scripts/codex_proof_steps/e2e.py#CHECKS, scripts/codex_proof_steps/e2e.py#new:ran_verify, scripts/codex_proof_steps/e2e.py#plan_text
- **Reads:** scripts/codex_proof.py
- **Test-First:** yes
- **Acceptance:** what was seen (follow-up 121a and b; read on main 0349420e1 on 2026-12-15): `red_recorded` passes on "red at" in the Evidence or on `RED_OK` in any output of the author's `red` commands (e2e.py line 372); `verify_green` is the step's own run of Verify (line 379), so a session that never ran Verify passes; UAK-331's reviewer found that forcing `next_ran`, `claim_exists`, `self_review_refused`, the same-sha check, `reviewer_is_other_identity`, `gate_merged` or half of `author_session` to true is not caught (the stand-in has no mode for them), after: a new check `author_ran_verify` (from the session's commands); `red_recorded` reads the record only; the stand-in has one mode per check above in which that step goes wrong, and each mode turns exactly its check to FAIL, what must not change: the cases of the file that pass today, and the names of the existing checks
- **Tests:** a_session_without_verify_fails, red_is_read_from_the_record_only, each_stand_in_mode_fails_its_check
- **Verify:** `python3 kit/.uak/tests/test_codex_end_to_end.py`
- **Next step:** line 372 of scripts/codex_proof_steps/e2e.py (`red = … or any("RED_OK" …)`)
