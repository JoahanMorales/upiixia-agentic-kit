# v7.1 amend: UAK-412 gives back `assigns`

Why: its accepted design changes nothing in that function, and UAK-485 needs it for two linear steps. The criteria are those of the amend of 2026-12-24 on later lines.

## UAK-412 · A human-only name written through another program's shell-out or into a shell startup file is asked

- **Type:** bug
- **Priority:** P0
- **Estimate:** 5 h
- **Depends on:** None
- **Paths:** kit/.uak/bin/guard#runs_code,#ask_human, kit/.uak/tests/test_guard_name_shell_outs.py, kit/.uak/tests/timings/test_guard_name_shell_outs.txt
- **Reads:** kit/.uak/tests/test_guard_assign_forms.py, kit/.uak/tests/test_guard_human_words.py, kit/.uak/bin/lib/plan.sh
- **Test-First:** yes
- **Acceptance:** what was seen (follow-ups 116 and 118; played on 2026-12-15 on main 0349420e1 through `guard check`), each printed `UAK_GUARD: allowed`: `rg -c UAK_HUMAN= --hostname-bin=/tmp/p .`; `tee -a ~/.profile <<<'export UAK_HUMAN=1'`; `cat <<'EOF' > ~/.bashrc` with `export UAK_HUMAN=1`; `echo export UAK_HUMAN=1 >> ~/.bashrc`; `sed -n "1e env UAK_HUMAN=1 bash .uak/bin/uak plan x" f`; `tar … --checkpoint-action=exec="env UAK_HUMAN=1 uak plan x"`; `sort --compress-program="env UAK_HUMAN=1 sh" f`; `awk 'BEGIN{"env UAK_HUMAN=1 uak plan x" | getline}'`; `tmux new -d "env UAK_HUMAN=1 uak plan x"`; `docker exec -e UAK_HUMAN=1 c uak`; and `su -c "git push --force" me` (while `bash -c "git push --force"` is refused), after: each of those, and the other carriers of follow-up 116 (`rg --pre`, `zip -TT`, `gh alias set --shell`, `tee >( )`, `parallel`, `kubectl exec -- env`, `su --session-command`, `entr -s`), is read as code that sets the name (asked; refused where the harness cannot ask) for the five names UAK-326 reads; `su -c` and `su --session-command` are read as `bash -c` is by every rule, what passes: `rg -c UAK_HUMAN= f`, `grep -c UAK_HUMAN= f`, `sed -n 1p f`, `tar -cf a.tar f`, `echo UAK_HUMAN is a human variable`, the comment above `ask_human` lists every human command, `land` included (follow-up 86), what must not change: every case of the test_guard_*.py files; added 2026-12-24, seen on main e5b8caecf through the guard: a forced push inside `bash -c "…"`, `sh -c "…"` or `eval "…"` is refused on the first line or after `;`, and ALLOWED (exit 0) when that word starts the second line of the command, because `runs_code` looks for the word in the payload where the line end is still the two characters backslash and n: the n is read as part of the word; after: a word that runs code is found wherever a command can start (after a line end, CRLF, a tab, a joined line, in each line of a script), in bash 5 and 3.2, and nothing main refuses or asks about becomes allowed
- **Tests:** a_name_through_a_reader_shell_out_is_asked, a_name_written_into_a_startup_file_is_asked, su_c_is_read_as_code, plain_reads_of_the_name_pass, code_on_a_later_line_is_read
- **Verify:** `python3 kit/.uak/tests/test_guard_name_shell_outs.py && python3 kit/.uak/tests/test_guard_assign_forms.py`
- **Next step:** the mention shapes of `assigns` (round 3, the `rg` shape that excludes only `--pre*`), then the `grep -Eq` of `runs_code`
