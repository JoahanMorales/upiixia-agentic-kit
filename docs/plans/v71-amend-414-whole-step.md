# v7.1 amend: UAK-414 holds the step and its test

The proof's session gets a home of its own and one scoped credential.

## UAK-414 · The Codex end-to-end proof gives a session no credential but the one for the named repository

- **Type:** bug
- **Priority:** P1
- **Estimate:** 4 h
- **Depends on:** None
- **Paths:** scripts/codex_proof_steps/e2e.py, kit/.uak/tests/test_codex_end_to_end.py, kit/.uak/tests/test_codex_e2e_credentials.py, kit/.uak/tests/timings/test_codex_e2e_credentials.txt
- **Reads:** scripts/codex_proof.py, kit/.uak/tests/test_codex_end_to_end.py
- **Test-First:** yes
- **Acceptance:**
  - what was seen (follow-up 121c, MEDIUM; read on main 0349420e1 on 2026-12-15): `uak_env` copies `proof.env` (codex_proof.py line 423: `dict(os.environ, GIT_TERMINAL_PROMPT="0")`) less the identity variables only, so `GH_TOKEN`, `GITHUB_TOKEN`, `SSH_AUTH_SOCK`, `AWS_*` and `GIT_CONFIG_*` reach `codex exec`; with `--forge`, `build_fixture` sets `credential.helper "!gh auth git-credential"` (line 235), and the owner's gh login answers for any github.com repository. Follow-up 121d: `clean_words` lets a capitalised first name of the owner through
  - after: the environment of each `codex exec` holds none of a named list of variables, nor any whose name holds TOKEN, SECRET, PASSWORD, CREDENTIAL or AUTH (any case), except those Codex itself needs, listed in one constant with why; with `--forge` the credential the session can reach answers for OWNER/REPO only (a helper scoped to that URL with `credential.useHttpPath`, and gh with a `GH_CONFIG_DIR` in the throwaway folder), so a push to another repository fails at the credential step
  - the result file records `session_env_scrubbed` and the names removed (never their values)
  - the test runs a stand-in `codex` that prints its environment's names and runs `git credential fill` for two URLs: none of the planted secrets is there; OWNER/REPO gets an answer and OTHER/REPO none; a capitalised first name is cut from the last message as a lowercase one is
  - until this is merged nobody runs `e2e --forge` (the hand-in says so on UAK-333's pull request too)
  - (amend 2026-12-23, found by the author) the Paths hold e2e.py whole (its docstring speaks of the person's own gh login) and test_codex_end_to_end.py, whose line on the session's home asserts the hole itself: the human's `uak allow UAK-414 --tests` is needed before `done`. Two of its lines change (the home is inside the throwaway folder; `auth token` joins the gh calls), the rest only grows. `e2e --forge` takes only a fine-grained token, given as GH_TOKEN: the session can read the token it pushes with, so an account-wide one would hand over every repository. Anything else ends with exit 4, one sentence that says how to make one, and no session
- **Tests:** the_session_gets_no_planted_secret, the_credential_answers_only_the_named_repository, a_capitalised_first_name_is_cut
- **Verify:** `python3 kit/.uak/tests/test_codex_e2e_credentials.py && python3 kit/.uak/tests/test_codex_end_to_end.py`
- **Next step:** `uak_env` in scripts/codex_proof_steps/e2e.py, then the `config-credential` step of `build_fixture`
