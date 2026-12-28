# v7.1 amend: UAK-494, a quoted here-document ending in a backslash hides nothing

Found while UAK-485 was corrected; checked on main the same day.

## UAK-494 · The guard reads what follows a quoted here-document whose last line ends in a backslash (follow-up of UAK-327)

- **Type:** follow-up
- **Priority:** P0
- **Depends on:** UAK-327
- **Follow-up of:** UAK-327
- **Paths:** kit/.uak/bin/guard#strip_heredocs, kit/.uak/bin/guard#norm_cmd, kit/.uak/docs/WHY.md#new:row:UAK-494, kit/.uak/tests/test_guard_heredoc_backslash.py, kit/.uak/tests/timings/test_guard_heredoc_backslash.txt
- **Reads:** kit/.uak/bin/guard#check_bash
- **Test-First:** yes
- **Freeze-Allowed:** no
- **Acceptance:**
  - what was seen (2026-12-24, main e5b8caecf): with a here-document whose delimiter is quoted and whose last line ends in one or two backslashes, the guard joins that line with the delimiter's, never sees the end of the body, and reads the command after it as text: a forced push there is allowed (exit 0). With an ordinary last line, or an unquoted delimiter, it is refused
  - after: with a quoted delimiter (`'X'`, `"X"`, `\X`, partly quoted) a backslash at the end of a line of the body joins nothing, as in the shell, wherever the line is; with an unquoted one it still joins, as in the shell. What follows the body is read by every rule, in bash 5 and 3.2, with `<<-`, two here-documents on one line, and CRLF
  - no command main refuses or asks about becomes allowed, and an ordinary page or script written with a here-document is answered as on main (compared on a corpus in the test); the guard starts no process more, and answers a 60 KB body in time
- **Tests:** a_command_after_a_body_ending_in_a_backslash_is_read, an_unquoted_body_still_joins, ordinary_bodies_answer_as_before
- **Verify:** `python3 kit/.uak/tests/test_guard_heredoc_backslash.py && python3 kit/.uak/tests/test_v510.py`
