# v7.1 amend: UAK-457 also cleans the log line that the gate quotes

Why: the review found that the gate's reason still published the person's home folder, inside the log line it quotes (a smoke run with the main checkout's .venv); the note beside it was already relative.

## UAK-457 · The token rows and the gate's reasons on claims hold no absolute path

- **Type:** bug
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** UAK-443 (both change `tokens#publish_rows`: the publish target first)
- **Paths:** kit/.uak/bin/tokens#publish_rows, kit/.uak/bin/lib/review-merge.sh#rm_gate_log, kit/.uak/tests/test_claims_no_local_paths.py, kit/.uak/tests/timings/test_claims_no_local_paths.txt, kit/.uak/bin/tokens#coverage,#new:root_id, kit/.uak/tests/test_v43.py#merge_gate_finds_venv_and_explains_scope, kit/.uak/tests/test_gate_reasons_way_out.py#MAIN_GATE_LOG, install.sh#block:blackbox-text
- **Reads:** kit/.uak/bin/tokens#scan_local, kit/.uak/bin/lib/untrusted.sh
- **Test-First:** yes
- **Acceptance:** what was seen (2026-12-16, main 2f26f717b): `tokens` writes `printf 'Root: %s\nRoot: %s-wt\n' "$main" "$main"` (tokens:277), the main checkout's absolute path; `rm_gate_log` returns `(log: PATH)` with the absolute path under the main checkout's git dir (review-merge.sh:1490), and that reason is written to the queue and inbox on claims. In a public project the claims branch carries three machines' home-folder paths with their OS user names, after: `Root:` holds the main checkout's folder name only and, to tell two checkouts of one name apart, the first 8 hex digits of a hash of its absolute path (`Root: NAME #1a2b3c4d`, and the `-wt` line the same); `uak tokens` matches its own rows by the same form, the gate's note becomes `(log: .git/uak-out/FILE)`, relative to the main checkout; the file is where it was, after: the log line that the reason quotes names no folder of this machine either: the main checkout's path (and its `-wt` neighbour) becomes a relative one, this person's home folder `~` and the temporary folder `<tmp>`, in the form the shell has it and in the resolved one, also in Windows' forms (`C:\`, `C:/`, `/c/`), before the line is cut, so that no half path stays; a path of somebody else that a log prints is left as it is (the rows of ORDINARY_LOGS do not change); when the cleaning fails the line is not shown, never shown raw, after: the comment at `root_id` says that the 8 digits tell folders apart and do not hide the path: who guesses the path can confirm it, this task touches the gate's library: the merge goes to the human, the test publishes token rows and makes a gate fail in a throwaway project under a folder named after a fake user, and greps the claims tree for `/home/`, `/Users/`, `C:/Users`, `/c/Users` and the fake name: none
- **Tests:** token_root_has_no_absolute_path, gate_log_note_is_relative, claims_hold_no_user_folder, gate_quoted_line_names_no_folder_of_this_machine
- **Verify:** `python3 kit/.uak/tests/test_claims_no_local_paths.py`
- **Next step:** the `Root:` printf in `publish_rows` of kit/.uak/bin/tokens
