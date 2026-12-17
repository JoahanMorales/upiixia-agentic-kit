# v7.1 amend: UAK-377 holds two rows of older guard tests that expected `env | grep` to pass

The new rule refuses them by design.

## UAK-377 · The guard refuses a command that prints the whole environment

- **Type:** bug
- **Priority:** P1
- **Estimate:** 3 h
- **Depends on:** UAK-375
- **Paths:** kit/.uak/bin/guard#new:guard_rule_environment_dump, kit/.uak/docs/WHY.md#new:row:UAK-377, kit/.uak/tests/test_guard_environment_dump.py, kit/.uak/tests/timings/test_guard_environment_dump.txt, kit/.uak/tests/test_guard_assign_forms.py, kit/.uak/tests/test_guard_hooks_path.py
- **Reads:** kit/.uak/bin/guard#check_bash,#shell_words, kit/AGENTS.md
- **Test-First:** yes
- **Acceptance:**
  - what was seen (2026-12-15, main 0349420e1, `guard bash claude`; follow-up I15, review of UAK-254): allowed: `env`, `printenv`, `set`, `export -p`, `cat /proc/self/environ`. A key exported in the agent's shell reaches the transcript in one line; kit/AGENTS.md §1.5 says secrets are never printed
  - after: refused, with the way out (`[ -n "${NAME:-}" ] && echo set` tells whether a variable exists without its value): `env` and `printenv` with no operand (alone, in a pipe, redirected); `printenv NAME` and `echo $NAME` where NAME holds KEY, TOKEN, SECRET, PASSWORD or PASSWD (any case); `export -p`, `declare -p`, `declare -x`, `typeset -x`, `set` and `compgen -v` with no name; any reader of `/proc/*/environ`
  - what passes: `env NAME=1 cmd`, `env -i cmd`, `env -u NAME cmd`, `printenv HOME`, `export NAME=1`, `set -e`, `set -o pipefail`, `declare -x NAME=1`, a message that mentions these words
  - both readings of the guard; the row `UAK-377` of WHY.md cites follow-up 15
  - (amend 2026-12-16, asked by the author) two rows of older tests expect `env | grep NAME` to pass, and this task refuses `env` with no command also in a pipe (`env | grep AWS` prints the secret's whole line): test_guard_assign_forms.py line 401 (`env | grep {N}` in the list of commands where a name is only an argument) and test_guard_hooks_path.py line 319 (`env | grep …PARAMETERS` expected `allow`). The task holds both files for those two rows only: the first row becomes `printenv {N}` (the name is still only an argument, and it passes), the second keeps its command and expects the refusal; no other line of either file changes
- **Tests:** environment_dumps_are_refused, a_secret_named_variable_is_refused, env_that_runs_a_command_passes, checking_that_a_variable_is_set_passes
- **Verify:** `python3 kit/.uak/tests/test_guard_environment_dump.py`
- **Next step:** a new function after `check_bash`, read through `gr_words` (UAK-375)
