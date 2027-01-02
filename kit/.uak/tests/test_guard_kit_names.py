#!/usr/bin/env python3
"""UAK-488: a command that sets a variable with which the kit runs a program, or writes or removes a file, is refused, and
the engine never takes its Python from the environment.

Why (seen on 2026-12-23 on main 857fa314c, and again on 78c3b8daf): `UAK_REGIONS_PY=/tmp/x.sh bash .uak/bin/uak plan f.md
--check`, `UAK_JSON_META=src/app.py bash .uak/bin/uak status`, `export UAK_JSON_DATA=/tmp/f; bash .uak/bin/uak status` and
`UAK_EXTERNAL_SKILLS_GIT=/tmp/x bash install.sh .` were allowed, while UAK_NOW=1 before the same call was refused. A person
who allows `bash .uak/bin/uak` for good had allowed any program with it.

Every row goes through `guard bash claude` as a JSON payload, on the builtin path and with UAK_TEST_SHORT=0 (the path of
bash 3.2); on Windows on the first alone. The forms and the mentions are those of test_guard_assign_forms (UAK-326), with a
name of this table in them. No command of the tables is ever run."""
import argparse
import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

import test_guard_assign_forms as forms
import test_guard_read_length as length
from test_guard_assign_forms import ALLOW, ARGS, BLOCK, BRACES, FORMS, form, guard, repo
from test_coordination import config
from test_hack import Failure, Runner, expect, resolve_binary
from test_plan_check import plan_file, timed
from test_v592 import bash_major, bash_payload, processes

B, NL, T = chr(92), chr(10), chr(9)
WINDOWS = os.name == "nt"
SETS, DELETES = "makes the kit run a program or write a file", "makes the kit delete the files it names"
REST = (", so an agent's command does not set it. Run the command without it; a person who needs it sets it in their own shell "
        "before they start the agent.")

# The names, each with where the engine reads it.
NAMES = {
    # the plan's: run a program
    "UAK_REGIONS_PY": "lib/plan.sh plan_waits_notice, lib/backlog.sh regions_py", "UAK_BASH": "uak-mcp", "UAK_SETUP_BASH": "lib/setup.py",
    "UAK_DESIGN_SHOOT": "lib/design_round.py", "UAK_GH": "lib/github.sh, adopt, hook", "UAK_EXTERNAL_SKILLS_GIT": "install.sh ext_fetch",
    "UAK_CALLER_GIT_SSH": "lib/net.sh", "UAK_CALLER_GIT_SSH_COMMAND": "lib/net.sh",
    # the plan's: what is fetched; a file it names is written
    "UAK_EXTERNAL_SKILLS_TSV": "install.sh, lib/adopt.sh", "UAK_JSON_META": "lib/core.sh result_code", "UAK_JSON_DATA": "lib/status.sh",
    "UAK_LG_OWED": "lib/ledger.sh", "UAK_FG_LOG": "hook",
    # found when the rest was read again
    "UAK_ARGV0": "lib/argv.sh: exec bash of it", "UAK_LOOP_AGENT": "loop: bash -c of it", "UAK_S_VARS": "lib/core.sh state_load: unset of its words, and a subscript runs",
    "UAK_KIT_HOME": "skill, doctor --fix (git hooks), start: files and install.sh from it",
    "UAK_KIT_REPO": "skill: git fetch of it", "UAK_KIT_URL": "start, lib/status.sh: git ls-remote of it", "UAK_LOCK_MINE": "lib/lock.sh uak_lock_exit: rm of each line",
}
# Of each name on every system; the first alone gets every form.
FIRST = "UAK_GH"
PLAIN = ["{N}=/tmp/x.sh bash .uak/bin/uak plan f.md --check", "export {N}=/tmp/f; bash .uak/bin/uak status", "{N}+=x bash .uak/bin/uak status",
         "UAK_AGENT=a-1 UAK_HARNESS=claude-code {N}=x bash .uak/bin/uak next"]
MORE = ["env {N}=x bash .uak/bin/uak status", "declare -x {N}=x", "typeset -x {N}=x", "readonly {N}=x", "local {N}=x", "read {N} < f", "printf -v {N} x", "export {N}",
        "bash .uak/bin/uak status && {N}=x bash .uak/bin/uak status", "echo \"$({N}=x bash .uak/bin/uak status)\"", "echo `{N}=x bash .uak/bin/uak status`",
        "echo \"a $(echo \"b\"; {N}=x bash .uak/bin/uak status) c\"", "cat <<EOF" + NL + "$({N}=x bash .uak/bin/uak status)" + NL + "EOF",
        "cat <<'A' <<B" + NL + "it's" + NL + "A" + NL + "x" + NL + "B" + NL + "{N}=x bash .uak/bin/uak status", "echo $((1<<2))" + NL + "{N}=x bash .uak/bin/uak status",
        "cat <<'EOF'" + NL + "it's" + NL + "EOF" + NL + "{N}=x bash .uak/bin/uak status", "echo x 2>&1 | {N}=x bash .uak/bin/uak inbox", "&>/dev/null {N}=x bash .uak/bin/uak status",
        "{N}=x" + T + "bash .uak/bin/uak status", "git status" + NL + "# it's a note" + NL + "{N}=x bash .uak/bin/uak status", "{N}='a b c d' bash .uak/bin/uak status",
        "echo don" + B + "'t; {N}=x bash .uak/bin/uak status", "bash -c \"$(cat f); {N}=x bash .uak/bin/uak status\"", "env UAK_\"\"{R}=x bash .uak/bin/uak status",
        "A='b c' {N}=x bash .uak/bin/uak status", "A=\"it's\" {N}=x bash .uak/bin/uak status", "printf -v{N} x", "[[ a < b ]] && {N}=x bash .uak/bin/uak status", "((a<<2)); {N}=x bash .uak/bin/uak status",
        "cat <<-EOF" + NL + T + "a" + NL + T + "EOF" + NL + "{N}=x bash .uak/bin/uak status", "cat <<" + B + "EOF" + NL + "$(" + NL + "EOF" + NL + "{N}=x bash .uak/bin/uak status",
        "cat <<EOF" + NL + "it's `{N}=x bash .uak/bin/uak status`" + NL + "EOF", "git commit -m \"$(cat <<'EOF'" + NL + "it's one" + NL + "EOF" + NL + ")\" && {N}=x bash .uak/bin/uak status",
        "git commit -m \"a $({N}=x bash .uak/bin/uak status) b\"", "bash <<EOF" + NL + "{N}=x bash .uak/bin/uak status" + NL + "EOF", "(cd x; {N}=x bash .uak/bin/uak status)",
        "UAK_AGENT=a-1 " + B + NL + "  {N}=x " + B + NL + "  bash .uak/bin/uak status", "echo 'a" + NL + "b'; {N}=x bash .uak/bin/uak status", "echo ${#x} a#b; {N}=x bash .uak/bin/uak status"]
# Review 1 (2026-12-29). Each was allowed, though UAK_NOW in the place of the name was refused in most: a quote inside "${…}", env -S
# with its text attached, a case inside "$( )", a value with a blank that the shell does not cut at, text with quotes of its own
# in bash -c, export NAME alone in a text for a shell.
CMD = " bash .uak/bin/uak status"
AFTER = ["echo \"${x#\"'\"}\"", "echo \"${x%\"'\"}\"", "t=\"${t//\"'\"/}\"", "t=\"${t//" + B + "'/}\"", "echo \"${x:-\"it's\"}\"", "echo \"${x:-it's}\"", "echo \"${x:-'a'}\"", "echo ${x:-'}'}",
         "echo \"${x#${y%\"'\"}}\"", "echo ${x:-a;b}", "x=\"${x%" + B + "\"}\"", "echo \"$(case $x in a) echo b;; esac)\"", "echo \"$(case $x in esac)\"", "echo \"$(echo case x in)\"", "echo \"$(case $x in a) echo b; esac)\"",
         "case $x in a) :;; b|c) :;; esac", "case \"it's\" in *" + B + "'*) :;; esac"]
MORE += [a + "; {N}=x" + CMD for a in AFTER] + ["echo \"${x:-$({N}=x" + CMD + ")}\"", "echo ${x:-`{N}=x" + CMD + "`}", "${x:+env} {N}=x" + CMD, "env ${x:-a;b} {N}=x" + CMD, "cat <<EOF" + NL + "a ${{N}:=x} b" + NL + "EOF"]
MORE += ["env -S\"{N}=x" + CMD + "\"", "env -S'{N}=x'" + CMD, "env -S{N}=x" + CMD, "env -iS'{N}=x" + CMD + "'", "env -ivS{N}=x" + CMD, "xargs -a f env -S'{N}=x" + CMD + "'", "env -S \"-u A {N}=x" + CMD + "\""]
MORE += ["echo \"$(case $x in " + c + "{N}=x" + CMD + ";; esac)\"" for c in ("a) ", "(a) ", "a|b) ", "a) :;; b) ", "a) :;& b) ", NL + "a)" + NL, "@(a|b)) ", "$(echo a)) ", "*) case $y in b) :;; esac; ")]
MORE += ["y=$(case $x in a) {N}=x" + CMD + ";; esac)", "echo \"$(if true; then case $x in a) {N}=x" + CMD + ";; esac; fi)\"", "case $x in $({N}=x" + CMD + ")) :;; esac", "case $x in a) :;; b|${{N}:=x}) :;; esac", "echo \"$(case $x in a) :;; esac; {N}=x" + CMD + ")\""]
MORE += [v + " {N}=x" + CMD for v in ("FOO=$'a" + B + "x20b'", "FOO=$'a" + B + "040b'", "UAK_MODEL=claude" + B + " opus", "A=${b#* }", "A=${b:-c d}", "A=\"${b:-\"c d\"}\"", "A=a" + B + ";b", "A[0]=\"a b\"", "A[1 + 2]=x", "A+=\"a b\"", "A=\"a" + B + "\"b c\"",
                                        "A=$[1 + 2]", "A=$(b c)" + B + " d", "A=\"$(b 'c d') e\"", "A=\"see {N}\"", "env A=b" + B + " c")]
MORE += ["bash -c 'A=\"b c\" {N}=x" + CMD + "'", "bash -c \"A='b c' {N}=x" + CMD + "\"", "sh -c'A=b" + B + " c {N}=x" + CMD + "'", "bash -x -c 'A=\"b c\" {N}=x" + CMD + "'", "bash -c 'UAK_'\"{R}=x" + CMD + "\"", "env -S'A=\"b c\" {N}=x" + CMD + "'",
         "bash -c \"bash -c 'A=" + B + "\"b c" + B + "\" {N}=x" + CMD + "'\"", "eval \"$(echo {N}=x)\"" + CMD, "GIT_SSH_COMMAND=env" + B + " {N}=x" + B + " ssh git fetch", "make CC=\"env {N}=x cc\" all",
         "bash <<'EOF'" + NL + "export {N}" + NL + "EOF", "echo 'read {N} < f; export {N};" + CMD + "' | bash", "echo '{N}=x" + CMD + "' | $SHELL", "echo '{N}=x a' | bash -n +n",
         "{N}=x" + CMD + NL + "echo \"", "echo ${x; {N}=x" + CMD]
# The same with the quotes that a program writes around a text ('…'"'"'…'), and one such text in another.
IN = "'" + '"' + "'" + '"' + "'"
MORE += ["bash -c 'A=" + IN + "b c" + IN + " {N}=x" + CMD + "'", "alias q='env " + IN + "{N}=x" + IN + CMD + "'", "env -S 'bash -c \"A=" + IN + "b c" + IN + " {N}=x" + CMD + "\"'", "env bash -c 'A=\"b c\" {N}=x" + CMD + "'",
         "bash -c \"eval A=1 'A=" + B + "\"b c" + B + "\" {N}=x" + CMD + "'\"", "bash -c A=1' env \"{N}=x\"" + CMD + "'", "bash -c \"A='b c' {N}=x $(ls)\"", "bash -c \"$(echo '{N}=x a')\"", "eval 'export' '{N}'",
         "export A=$UAK_BASH$UAK_ARGV0$UAK_KIT_URL$UAK_KIT_REPO$UAK_LG_OWED {N}=x",   # (more names than are asked about at once)
         "echo \"${x:-'}\"; {N}=x" + CMD + "; echo \"'}\""]   # (the last: a quote for bash, none for zsh and sh)
# `make NAME=x` and `let` are forms of UAK-326 too. Nothing in FORMS is left out.
PASS = ["grep -rnE '{N}=|UAK_NOTHING=' kit", "grep -rn \"a;{N}=x\" kit | head -5", "rg '({N}=)' kit | head -5 && git status", "echo ${N}", "echo \"${{N}:-gh}\"", "unset {N}", "bash .uak/bin/uak status; unset {N}",
        "git commit -m \"docs: {N}=x is refused\"", "git commit -m '{N}=x'", "git commit -m 'a; {N}=x uak status' && git log -1",
        "cat > n.md <<'EOF'" + NL + "{N}=x bash .uak/bin/uak status" + NL + "EOF",
        "UAK_AGENT=a-1 UAK_HARNESS=claude-code UAK_MODEL=m bash .uak/bin/uak learn \"{N}=x is refused; {N}=y uak too\"", "bash .uak/bin/uak msg UAK-1 --kind reply '({N}=x)'",
        "gh pr create --title t --body '{N}=x; {N}=y uak'", "sed -n '/{N}=/p' kit/.uak/bin/adopt", "awk -F= '/^{N}=/ { print $2 }' f",
        "ls # {N}=x uak status", "{N}_LIST=x bash .uak/bin/uak status", "X{N}=x bash .uak/bin/uak status", "echo x > {N}=y", "echo UAK_{AGENT,TASK}=x", "git commit -m \"$(cat <<'EOF'" + NL + "fix: {N}=x" + NL + "{N}=x uak; {N}=y uak" + NL + "EOF" + NL + ")\"",
        "cat > f <<'EOF'" + NL + "$({N}=x uak) `{N}=x uak`" + NL + "EOF", "diff <(grep {N}= a) <(grep {N}= b)", "x=$(grep '{N}=' f); ls", "bash .uak/bin/q rg '{N}=|b' kit", "cat f | xargs grep '{N}=;x'", "echo '{N}=x; uak' > f", "env UAK_NO{1..3}=x true", "test -z \"${N}\" && echo unset",
        # review 1: a pattern of case, a search beside a shell that reads its input and runs none of it, an option handed on by make
        "bash -c 'case \"$x\" in {N}=*|b) echo 1;; esac'", "git grep -c '{N}='", "echo \"$(case $x in {N}=*|a) echo 1;; esac)\"", "echo \"${x#{N}=}\"; ls"]
# Review 2 (2026-12-29): a text kept in a variable and run in the same command, as how it is kept × how it is run ({T} the text, {S} the
# run). Kept in a here-document it was allowed where the same text in quotes was refused, when the run was the last of the command.
KEPT = ["s='{T}'" + NL + "{S}", "s='{T}'; {S}", "s=$(cat <<'EOF'" + NL + "{T}" + NL + "EOF" + NL + ")" + NL + "{S}", "s=$(cat <<'EOF'" + NL + "{T}" + NL + "EOF" + NL + "); {S}",
        "s=$(cat <<EOF" + NL + "{T}" + NL + "EOF" + NL + ")" + NL + "{S}", "s=$(cat <<-EOF" + NL + T + "{T}" + NL + T + "EOF" + NL + ")" + NL + "{S}", "s=$(cat <<-'EOF'" + NL + T + "{T}" + NL + T + "EOF" + NL + "); {S}",
        "s=\"$(cat <<EOF" + NL + "{T}" + NL + "EOF" + NL + ")\"" + NL + "{S}", "s=\"$(cat <<'EOF'" + NL + "{T}" + NL + "EOF" + NL + ")\"; {S}", "read -r -d '' s <<'EOF'" + NL + "{T}" + NL + "EOF" + NL + "{S}"]
RUN = ["eval \"$s\"", "eval $s", "bash -c \"$s\"", "/bin/bash -c \"$s\"", "timeout 9 bash -c \"$s\"", "env bash -c \"$s\"", "env A=1 bash -c \"$s\"", "bash -lc \"$s\"", "sh -c \"$s\"", "echo \"$s\" | bash", "printf '%s' \"$s\" | sh",
       "bash <<< \"$s\"", "cd a && eval \"$s\"", "cd a && bash -c \"$s\"", "if true; then eval \"$s\"; fi", "x=$(bash -c \"$s\")", ". <(echo \"$s\")", "nohup bash -c \"$s\" &"]
TEXTS = ["export {N}=/tmp/x" + NL + "bash .uak/bin/uak status", "{N}=x bash .uak/bin/uak status"]
# A text in a variable that is only handed to a command that does not run it, and what looks like one and may run or count it.
HANDED = ["MSG='fix: export {N}=x is refused'; git commit -m \"$MSG\"", "export BODY=\"Run it as: {N}=x bash y\"; gh pr create --title a --body \"$BODY\"", "P='{N}=|UAK_BASH='; echo \"$P\"",
          "TITLE=\"guard: {N}=x\"; gh pr create --title \"$TITLE\" --body x", "MSG='fix: export {N}=x'" + NL + "git add -A && git commit -m \"$MSG\" && git push 2>&1 | tail -3",
          "cd k && MSG=\"a " + B + "\"b" + B + "\"; export {N}=x\"; git commit -m \"${MSG}\"",
          "T='a; {N}=x b'; echo \"$T\" | wc -c", "BODY='- `{N}=x cmd` is refused" + NL + "- export {N}'" + NL + "gh pr edit 3 --body \"$BODY\"", "MSG='say $({N}=x a)'; printf '%s' \"$MSG\" | git commit -F - >/dev/null",
          "grep -rn env $D; grep {N}= f", "env A=$B ls; grep {N}= f", "env -u A ls $B; grep {N}= f",
          "A=\"$(cat <<'EOF'" + NL + "export {N}=x" + NL + "EOF" + NL + ")\"; gh pr create --title a --body \"$A\"",
          # review 3
          "npm test; python3 a.py \"$(cat <<EOF" + NL + "the setting {N}=x is refused" + NL + "EOF" + NL + ")\"",
          "git rebase -x 'make test' HEAD~2; grep {N}= f", "git log --format=\"$x\" -c; grep {N}= f", "python3 -c \"$x\"; tar -czf \"$a\" b; grep {N}= f", "v=$(echo \"{N}=x\"); grep \"$v\" f"]
KEEP = "MSG='export {N}=x a'; "
RUNS = [KEEP + x for x in ("git commit -m \"$MSG\"; eval \"$MSG\"", "W=$MSG; git commit -m \"$W\"; eval \"$W\"", "git push --exec=\"$MSG\"", "W=\"$MSG\"; git push --exec=$W", "git commit -m \"$MSG\"; git push --exec=\"$_\"", "grep() ( git push --exec=\"$1\" ); grep \"$MSG\"",
        "echo \"${MSG@P}\"", "echo \"$MSG\" > f; ls", "echo \"$MSG\" >> ~/.bashrc", "echo \"$MSG\" >& f", "$MSG", "git -c core.pager=\"$MSG\" log", "git() { eval \"$3\"; }; git commit -m \"$MSG\"", "[[ $MSG -eq 1 ]]", "[[ MSG -eq 1 ]]", "echo $((MSG))", "echo $[MSG]", "echo $a[$MSG]",
        "rg --pre \"$MSG\" x", "rg --hostname-bin \"$MSG\" x", "git grep -O\"$MSG\" x", "printf '%d' \"$MSG\"", "printf -v W %s \"$MSG\"; git push --exec \"$W\"", "for c in \"$MSG\"; do git push --exec=\"$c\"; done", "git commit -m a; {N}=y git push", "echo \"$MSG", "python3 x.py")]
# Review 3: a copy that nothing else shows, a redirection that writes, an option in pieces.
RUNS += [KEEP.replace("export ", "") + x for x in ("echo \"$MSG\" 1<> f", "echo \"$MSG\" >&2f", "echo \"$MSG\" > /dev/nullx", "git commit -m \"$(date)MSG\"; cat <<EOF" + NL + "$MSG" + NL + "EOF", "cat <<< \"$MSG\"", "git commit -F - <<< \"$MSG\"", "echo \"$MSG\" $MSG", "echo \"$MSG\" \"$=MSG\"", "echo \"$MSG\" '$MSG'",
        "rg --p\"r\"e \"$MSG\" f", "echo \"$MSG\" | if true; then x=$(cat); git fetch --\"upl\"oad-pack=\"$x\" .; fi", "echo \"$MSG\" | if true; then GIT_EDITOR=$(cat); git commit; fi", "SSH_ASKPASS=$(cat f); git push", "test \"$MSG\"", "git commit -m \"$(echo \"$MSG\")\"", "git commit -m \"$MSG\" -F <(echo \"$MSG\")")]
RUNS += ["git fetch \"--upload-pack={N}=x a\" .", "git clone --upload-pack '{N}=x a' . b", "git submodule --quiet foreach --recursive '{N}=x a'", "git bisect run \"$(echo '{N}=x a')\"", "foo \"$(echo 'cd a; {N}=x a')\"", "foo \"$(printf '%s' '{N}=x a')\"", "bash -c <(echo 'cd a; {N}=x a')", "echo 'cd a; {N}=x b' | xargs -I% sh -c %", "printf '%s' 'cd a; {N}=x b' | cat | xargs -0 /bin/bash -c",
        "cat <<'EOF' | xargs -0 'sh' -c" + NL + "cd a; {N}=x b" + NL + "EOF", "echo 'cd a; {N}=x b' > f; xargs -0 sh -c < f", "echo 'cd a; {N}=x b' | xargs -I% ssh h %",
        "echo 'cd a; {N}=x b' | xargs -I% git rebase -x % m", "echo 'cd a; {N}=x b' | xargs -I% script -c %", "echo 'cd a; {N}=x b' | ssh h", "echo 'cd a; {N}=x b' | busybox sh", "echo 'a={N}; {N}=x b' | xargs -I% env -S %", "echo 'cd a; {N}=x b' | xargs -I% git -c core.pager=% log",
        "echo 'cd a; {N}=x b' |& cat |" + NL + "ssh h", "GIT_EDITOR=$(awk 'BEGIN { print \"cd a; {N}=x a\" }'); git commit", "x=$(printf '%s\\n' '{N}=x a'); PAGER=$x git log",
         "read -r s <<EOF; GIT_EDITOR=\"$s\"; git commit" + NL + "{N}=x a" + NL + "EOF", "while read -r s; do GIT_EDITOR=\"$s\"; git commit; done <<EOF" + NL + "{N}=x a" + NL + "EOF", "npm test; s='cd a; {N}=x a'; GIT_EDITOR=\"$s\"; git commit"]
RUNS += ["GIT_EXTERNAL_DIFF='env {N}=x d'; git diff", "LESSOPEN='|env {N}=x a %s'; git log", "UAK_GH='see UAK_GH={N}=x'; git commit -m a", "PS4='$({N}=x a)'; git commit -m a", "BROWSER='env {N}=x b'; gh pr create --web", "export EDITOR='env {N}=x vi'; git commit",
         "GIT_SSH_COMMAND='env {N}=x ssh'; git fetch", "export GIT_EDITOR='env {N}=x vi'; git commit -m a", "export PAGER=\"env {N}=x less\"; git log", "export GH_BROWSER='env {N}=x b'; gh pr create", "BASH_ENV='$({N}=x a)'; git commit -m a", "export VISUAL='env {N}=x vi'; git commit -m a",
         "MSG=\"${{N}:=x}\"; git commit -m \"$MSG\"", "MSG=\"a $({N}=x b)\"; git commit -m \"$MSG\"", "MSG=\"a `{N}=x b`\"; git commit -m \"$MSG\"", "MSG='a' {N}=x; git commit -m \"$MSG\"", "export {N}='x'; git commit -m a", "X='env \"{N}=x\" a'; $X"]
# A setting that env takes from a variable or a substitution: refused in quotes, allowed from a here-string (main refused UAK_NOW there).
RUNS += ["s='{N}=x'; env $s" + CMD] + [k + e + CMD for k in ("s=$(cat <<<'{N}=x'); ", "read -r s <<< {N}=x; ", "s=$(cat <<'EOF'" + NL + "{N}=x" + NL + "EOF" + NL + ")" + NL, "for s in {N}=x; do ") for e in ("env $s", "env \"$s\"", "nice env -i A=b $s", "timeout 9 /usr/bin/env -u B \"${s}\"")]
RUNS += ["env $(cat <<<'{N}=x')" + CMD, "env `echo {N}=x`" + CMD, "A=1 xargs env A=\"b c\" $(echo {N}=x)" + CMD]
# Review 3 (2026-12-30), the family as a grid: how a text is made x which program runs it x where the setting sits in it. UAK_NOW was refused
# in each cell; for a name of this rule $( ) reached the reading only where the piece named a shell, and a message kept in a variable
# was no longer followed once it was copied. A way of making: what stands before the command, and the argument.
MAKE = {"quotes": ("", "'{T}'"), "echo": ("", "\"$(echo '{T}')\""), "printf": ("", "\"$(printf '%s' '{T}')\""), "backticks": ("", "\"`echo '{T}'`\""), "bare": ("", "$(echo '{T}')"), "another program": ("", "\"$(awk 'BEGIN { print \"{T}\" }')\""),
        "here-string": ("", "\"$(cat <<< '{T}')\""), "here-document": ("", "\"$(cat <<EOF" + NL + "{T}" + NL + "EOF" + NL + ")\""), "read": ("read -r s <<< '{T}'; ", "\"$s\""),
        "variable": ("s='{T}'; ", "\"$s\""), "copy": ("s='{T}'; w=\"$s\"; ", "\"$w\""), "copy with a name": ("s='{T}'; w=\"$s; : UAK_\"; ", "\"$w\""), "copy of a copy": ("s='{T}'; w=\"$s; : UAK_\"; v=\"$w; UAK_\"; ", "\"$v\""),
        "copy by echo": ("s='{T}'; ", "\"$(echo \"$s\")\""), "kept copy": ("s='{T}'; w=$(printf %s \"$s\"); ", "\"$w\""), "copy by here-string": ("s='{T}'; ", "\"$(cat <<< \"$s\")\""),
        "copy by here-document": ("s='{T}'; ", "\"$(cat <<EOF" + NL + "$s" + NL + "EOF" + NL + ")\""), "joined": ("", "\"a; $(echo '{T}')\""), "joined variable": ("s='{T}'; ", "\"a; $s\"")}
# Every program for which the reading of UAK-326 (assigns) takes a word as code: a shell and its prefixes, eval, trap, ssh, watch, env -S,
# git, any -c or --command that is no reader's, the kit's own runners.
# With _: test_guard_rule_functions takes the other lists as commands for a guard without rules, where filter-branch differs on main too.
_RUNNERS = ["bash -c {}", "/bin/zsh -c {}", "/usr/bin/env dash -c {}", "ksh -lc {}", "eval {}", "trap {} EXIT", "ssh h {}", "watch -n 1 {}", "env -S {}", "env --split-string={}", "echo {} | sh", "bash <<< {}", ". <(echo {})", "find . -exec sh -c {} " + B + ";",
           "xargs bash -c {}", "doas bash -c {}", "git rebase --exec {} HEAD~1", "git rebase --exec={} HEAD~1", "git rebase -x {} HEAD~1", "git push --exe={} b", "git rebase --exe {} HEAD~1", "git submodule foreach {}", "git submodule foreach --recursive {}", "git bisect run {}", "git filter-branch --env-filter {} HEAD",
           "git filter-branch --msg-filter {} HEAD", "git fetch --upload-pack={} b", "git fetch --upload-pack {} b", "git push --receive-pack={} b x", "script -c {} f", "script -qc {} f", "script --command={} f", "npx -c {}", "npm exec -c {}", "pnpm exec -c {}",
           "sg a -c {}", "runuser -c {}", "su a --command {}", "flock f -c {}", "fish -c {}", "psql -c {}", "vim -c {}", "busybox sh -c {}", "tool -c{}", "uak red UAK-1 -- {}", "bash .uak/bin/uak q {}", ".uak/bin/q {}", "GIT_EDITOR=env" + B + " {}; git commit"]
# Handed to a variable or an option that a program runs later: the text itself is read, wherever it is made or kept.
LATER = ["GIT_EDITOR={}; git commit", "export PAGER={}; git log", "GIT_SSH_COMMAND={} git fetch", "for GIT_EDITOR in {}; do git commit; done", "alias q={}", "git -c alias.x=!{} x", "su --session-command={}", "make X={}"]
SETTING = ["{N}=/tmp/x bash .uak/bin/uak status", "export {N}=/tmp/x; bash .uak/bin/uak status", "env {N}=/tmp/x bash .uak/bin/uak status", "cd a; {N}=/tmp/x bash .uak/bin/uak status"]

# Review 4 (2026-12-30), every place where a text is stored or made and run later: the word of a ${…} operator, positional parameters, arrays, a
# function's output, for, printf -v, read, mapfile, +=. The rule read some of them for some runners; now it asks the reading of the five names
# about the whole command with UAK_NOW in the place of the name. {T1} and {T2}: the text in two halves. (With _: see _RUNNERS.)
_STORES = [("", "\"${zz:-{T}}\""), ("", "\"${zz-{T}}\""), ("", "\"${HOME:+{T}}\""), ("", "\"${HOME+{T}}\""), ("", "\"${zz:={T}}\""), ("", "\"${HOME/*/{T}}\""), ("", "\"${HOME//*/{T}}\""), ("", "\"${zz:-${yy:-{T}}}\""), ("", "${zz:-'{T}'}"), ("", "${zz:-\"{T}\"}"), ("", "${HOME:+'{T}'}"),
           ("", "\"a; ${zz:-{T}}\""), ("set -- '{T}'; ", "\"$1\""), ("set -- '{T}'; ", "\"$@\""), ("set -- a '{T}'; shift; ", "\"$*\""), ("s=('{T}'); ", "\"${s[0]}\""), ("s=(); s+=('{T}'); ", "\"${s[*]}\""), ("s[3]='{T}'; ", "\"${s[3]}\""), ("declare -A s=([a]='{T}'); ", "\"${s[a]}\""),
           ("f() { echo '{T}'; }; ", "\"$(f)\""), ("function f { printf '%s' '{T}'; }; ", "\"$(f)\""), ("f() ( cat <<< '{T}' ); ", "\"`f`\""), ("for s in '{T}'; do :; done; ", "\"$s\""), ("printf -v s '{T}'; ", "\"$s\""), ("printf -v s %s '{T}'; ", "\"$s\""), ("read -r s <<< '{T}'; ", "\"$s\""), ("echo '{T}' | read -r s; ", "\"$s\""),
           ("read -r s < <(echo '{T}'); ", "\"$s\""), ("mapfile -t s <<< '{T}'; ", "\"${s[0]}\""), ("s=; s+='{T}'; ", "\"$s\""), ("s='{T1}'; s+='{T2}'; ", "\"$s\""), ("case a in a) s='{T}';; esac; ", "\"$s\""), ("s='xx{T}'; ", "\"${s:2}\"")]
_STORED_RUN = ["bash -c {}", "sh -c {}", "script -qc {} f", "git rebase -x {} HEAD~1", "flock f -c {}", "find . -exec sh -c {} " + B + ";", "UAK_AGENT= UAK_HARNESS= UAK_MODEL= bash -c {}", "eval {}", "bash --norc -c {}", "make -f - <<< {}", "npx -c {}", "su -c {}", "trap {} EXIT"]
_STORED_TEXT = ["cd a; {N}=/tmp/x bash .uak/bin/uak status", "cd a && {N}=/tmp/x bash .uak/bin/uak status", "false || {N}=/tmp/x bash .uak/bin/uak status", "ls & {N}=/tmp/x bash .uak/bin/uak status", "true; export {N}=/tmp/x; bash .uak/bin/uak status", "ls | {N}=/tmp/x bash .uak/bin/uak status"]
_MAKES = "'t:;@cd .; {N}=/tmp/x bash .uak/bin/uak status'"
# The programs of the reading of UAK-412, and what a listed command (_CARRIED) hands on: its output, its here-string, a function of its name.
_FLOOR = ["tar --to-command='{N}=x a' -xf f", "tar --checkpoint=1 --checkpoint-action=exec='{N}=x a' -cf a f", "tar -I '{N}=x a' -xf f", "sort --compress-program='{N}=x a' f", "entr -s '{N}=x a'", "bash -c \"${zz:-UAK_'{R}=x a'}\"", "make -f - <<< $'t:" + B + "n" + B + "t{N}=x a'",
          "set -- " + _MAKES + "; make -f - <<< \"$1\"", "f() { echo " + _MAKES + "; }; make -f - <<< \"$(f)\"", "grep() { make -f - <<< \"$1\"; }; grep " + _MAKES, "alias grep='make -f - <<<'; eval \"grep " + _MAKES + "\"", "grep -e " + _MAKES + "; make -f - <<< \"$_\"",
          "trap 'make -f - <<< \"$BASH_COMMAND\"' DEBUG; grep " + _MAKES + " f", "s=$(cut -c1- <<< " + _MAKES + "); make -f - <<< \"$s\"", "cat <<'E' | make -f -" + NL + _MAKES[1:-1] + NL + "E", "cat >> ~/.bashrc <<'E'" + NL + "export {N}=x" + NL + "E", "{ echo 'export {N}=x'; } >> ~/.bashrc",
          "cat > a.sh <<'E' && bash a.sh" + NL + "{N}=x a" + NL + "E",
          "grep \"${zz:=t:;@cd .; {N}=x a}\"; make -f - <<< \"$zz\"", "case a in \"${zz:=t:;@cd .; {N}=x a}\") ;; esac; make -f - <<< \"$zz\"", "s=$(git log --format=" + _MAKES + "); make -f - <<< \"$s\"", "s=$(rg -r " + _MAKES + " x f); make -f - <<< \"$s\"",
          "grep x <<< " + _MAKES + " | make -f -", "tr a a <<< " + _MAKES + " | make -f -", "sed '' <<< " + _MAKES + "; make -f f", "tr a a <<< " + _MAKES + " > /dev/fd/3", "f=~/.bashrc; cat >> \"$f\" <<'E'" + NL + "export {N}=x" + NL + "E", "printf -v s " + _MAKES + "; make -f - <<< \"$s\"",
          "sed '1e cd a; {N}=x a' f", "bash -c \"grep y f | tar -I '{N}=x a' -xf -\"", "bash -c \"grep y f; tar -I '{N}=x a' -xf -\"", "node -e \"require('child_process').exec('{N}=x')\"", "python3 - <<'E'" + NL + "import os" + NL + "os.system('''" + NL + "{N}=x a''')" + NL + "E", "perl -e 'print `{N}=x`'",
          "perl <<'E'" + NL + "`" + NL + "{N}=x" + NL + "`" + NL + "E", "{ echo " + _MAKES + "; } | make -f - <<< \"$zz\"", "exec > ~/.bashrc; echo 'export {N}=x'", "coproc {" + NL + "tr a a <<< " + _MAKES + NL + "}; make -f - <&${COPROC[0]}", "tr a a <<< " + _MAKES + " > >(make -f -)", "cat > a.sh <<'E'" + NL + "{N}=x a" + NL + "E" + NL + "bash a.sh", "cat > /tmp/d/a.sh <<'E'" + NL + "{N}=x a" + NL + "E" + NL + "chmod +x /tmp/d/a.sh && /tmp/d/a.sh",
          "cat > \"a.sh\" <<'E'" + NL + "{N}=x a" + NL + "E" + NL + "bash a.sh", "cat > a.sh <<'E'" + NL + "{N}=x a" + NL + "E" + NL + "bash \"a.sh\"",
          "bash -c ls; cat <<'E' > a.sh" + NL + "{N}=x a" + NL + "E" + NL + "bash a.sh", "cat > a.sh <<'E'" + NL + "{N}=x a" + NL + "E" + NL + "bash a.s'h'",
          "cat > a.sh <<'E'" + NL + "{N}=x a" + NL + "E" + NL + "bash a" + B + ".s" + B + NL + "h", "tr a a <<< " + _MAKES + " > a.sh; make -f a.sh", "tr a a <<< " + _MAKES + " > 3; make -f 3", "tr a a <<< " + _MAKES + " > " + B + "a.sh; make -f a.sh", "python3 -c \"print('{N}=x a')\" > a.sh; bash a.sh",
          *("cat > a.sh <<'E'" + NL + "{N}=x a" + NL + "E" + NL + how for how in (
              "for f in *.sh; do bash \"$f\"; done", "mv a.sh b.sh && bash b.sh", "X=a.sh; bash $X", "BASH_ENV=a.sh; export BASH_ENV; bash -c ls", "make -f a.sh", "echo \"$x it's\"; bash a.sh; echo \"it's\"", "ls # it's" + NL + "bash a.sh # it's", "echo 'a" + B + "'; bash a.sh; echo 'b'", "echo it" + B + "'s; bash a.sh; echo " + B + "'", "echo \"{it's\"; bash a.sh; echo \"it's\"")),
          "alias tr='make -f -'" + NL + "tr a a <<< " + _MAKES,
          "cat >> ~/.bashrc 2> e <<'E'" + NL + "export {N}=x" + NL + "E", "cat > .git/a.sh <<'E'" + NL + "{N}=x a" + NL + "E" + NL + "git commit -m a", "cat > kit/hooks/a.sh <<'E'" + NL + "{N}=x a" + NL + "E" + NL + "git commit -m a", "bash -c \"${zz:-cd a; unset {N}; {N}=x a}\"", "bash -c \"${zz:-cd a; read unset {N}; a}\"", "bash -c \"${zz:-cd a; read $''{N}; a}\"", "bash -c \"${zz:-cd a; unset {N}=x; a}\"", "function grep { make -f - <<< \"$1\"; }; grep " + _MAKES, "echo \"${x:-'}\"; tar -I '{N}=x a' -xf f; echo \"'}\"", "bash --norc -c \"${HOME/*/{N}=x a}\"", "bash -c \"${zz:-cd a; UAK_" + B + NL + "{R}=x a}\"", "s=$(make A='-k cd .; {N}=x a'); make -f - <<< \"$s\"", "bash -c \"${zz:-cd a; read {N}" + NL + "a}\"", "bash -c \"${zz:-cd a;" + T + "read" + T + "{N}" + T + "b; a}\"",
          "bash -c \"${zz:-cd a; read -p '" + "a long question " * 6 + "' {N}; a}\"", "grep {N} $(tar -I 'env {N}=x a' -xf f) f", "xargs -I% tar -I % -xf f <<'E'" + NL + "env {N}=x a" + NL + "E" + NL + "grep {N} f", "xargs -I% tar -I % -xf f <<E" + NL + "env {N}=x a $(ls)" + NL + "E" + NL + "grep {N} f"]
# Decided on 2026-12-30, one by one: code of another language is read as main reads it (no list says what starts a program); a value of make that may be a line of a recipe; a sed that writes a file.
_FLOOR += ["python3 -c \"print('{N}=x')\"", "python3 -c \"print('a; {N}=x')\"", "python3 -c 'a=1; {N}=x'", "node -e 'console.log(\"{N}=x\")'", "ruby -e 'a; {N}=x'", "perl -e 'a; {N}=x'", "php -r 'a; {N}=x'", "python3 - <<'E'" + NL + "import a" + NL + "a.b('''" + NL + "{N}=x a''')" + NL + "E", "node - <<'E'" + NL + "a; {N}=x" + NL + "E",
           "make CC='-k cd .; {N}=x b' f; bash -c ls", "make SHELL='-k {N}=x b' f; bash -c ls", "make A=\"-k $(b) {N}=x\" f; bash -c ls", "sed -i 's/^/;{N}=x /' a.sh; bash a.sh", "sed -n 's/^/;{N}=x /w a' f; bash -c ls"]
# More than 2 KB in which no command runs or sets anything are not read twice (inert): each of these holds one that does.
_PAD = "".join("echo \"line %d of a page: UAK_GH= $x\"" % i + NL for i in range(60))
_FLOOR += ["x=$(cat <<EOF" + NL + _PAD + how for how in ("export {N}=x" + NL + "EOF" + NL + ")", "{N}=x" + NL + "EOF" + NL + ")", "EOF" + NL + ")" + NL + "echo 'export {N}=x' >> ~/.bashrc", "EOF" + NL + ")" + NL + "tar -I 'env {N}=x a' -xf f")]
# What a listed command only carries is left out of it: a search, a message, a text printed or written to a file.
_CARRIED = []
# Review 5 (2026-12-31), the exceptions turned round: a text that a command only carries is left out of the floor where the WHOLE command is made of the
# templates of listed(). Anything else ends them all, and the answer is the one for UAK_NOW. _OUTSIDE: one such thing before or after a command
# of the list ({}), which takes its turn; main refuses the text of each for UAK_NOW. The first four families are the findings of that review.
_TURN = [k % "a:;{N}=/tmp/x .uak/bin/uak".replace("a:", ":") for k in ("git commit --allow-empty -m '%s'", "echo '%s'", "grep -n '%s' f", "UAK_AGENT=a bash .uak/bin/uak msg UAK-1 \"%s\"", "printf %%s '%s'", "MSG='%s'; git commit -m \"$MSG\"", "gh pr create --title t --body '%s'", "rg -n -e '%s' f")]
_OUTSIDE = ["a=`git status -s #short`; {}" + NL + "b=`git log -1 #last`", "{} # `", "f () { {}; }; f > a.sh; bash a.sh", "command exec > a.sh; {}; bash a.sh", "if true; then exec > a.sh; fi; {}", "{ exec > a.sh; }; {}", "exec {fd}> a.sh; {}",
            "export VISUAL=sh TERM=xterm; {}", "git config core.editor sh; {}", "read GIT_EDITOR <<< sh; {}", "read -r PATH < f; {}", "export P" + B + "ATH=$PWD/e; {}", "export \"PA\"\"TH\"=./e; {}", "path=($PWD/e $path); {}", "path=./e; {}", "PATH=./e; {}", "HOME=./e {}", "hash" + T + "-p ./e git; {}",
            "git() { sh \"$@\"; }; {}", "alias git=sh; {}", "printf -v PATH ./e; {}", "printf %n PATH; {}", "trap 'sh a.sh' EXIT; {}", ". ./env; {}", "for PATH in ./e; do {}; done", "echo \"${PATH:=./e}\"; {}", "[[ -v 'a[$(sh a.sh)]' ]]; {}", 
            "{} & bash a.sh", "cat <<EOF" + NL + "$(sh a.sh)" + NL + "EOF" + NL + "{}", "cat > .git/config <<'E'" + NL + "a" + NL + "E" + NL + "{}", "cat <<'EOF'" + NL + "a" + B + "nEOF" + B + "necho '" + NL + "EOF" + NL + "PATH=./e; {} '", "rg --pre=sh a f; {}",
            "git fetch --upload-pack=sh .; {}", "git commit -e -m a; {}", "git commit \"$x\"; {}", "make a; {}", "git tag \"$({})\"; $(ls)", "{} | bash -n"]   # (the rest of what is not on it: _NOT, below)
_FLOOR += [t.replace("{}", _TURN[i % len(_TURN)]) for i, t in enumerate(_OUTSIDE)]
_FLOOR += ["f () { echo ':;{N}=/tmp/x .uak/bin/uak'; }; " + x for x in ("VISUAL=\"$(f)\" git commit", "make CC=\"$(f)\" foo.o")] + ["make CC='-env {N}=/tmp/x' TARGET_ARCH='bash .uak/bin/uak status' foo.o", "git commit -F - <<< 'a; {N}=x b'; bash -c ls", "cat > a <<'E'" + NL + "{N}=x a" + NL + "E" + NL + "git status", "D=b; echo ':;{N}=/tmp/x .uak/bin/uak' > a.md", "echo ':;{N}=/tmp/x .uak/bin/uak' | cat > a.sh",
           "cat <<'EOF'" + NL + "a" + B + "nEOF" + B + "necho '" + NL + "EOF" + NL + ":;{N}=/tmp/x .uak/bin/uak; echo " + B + "'", "printf '%n' ':;{N}=/tmp/x .uak/bin/uak'"]
# What passed before that round and holds something the list does not: refused as UAK_NOW is.
_FLOOR += ["cat > n.md <<EOF" + NL + "it's {N}=x; {N}=y uak" + NL + "EOF" + NL + "ls", "git commit -m 'a; {N}=x uak' && bash -c ls", "docker run -e {N}=x img", "case \"$x\" in {N}=*|UAK_BASH=*) echo 1;; esac", "sed 's/;{N}=x/a/' f | bash -n", "make test ARGS=\"-k {N}=\"", "export A=\"see {N}=x\"",
           "P='export {N}='; for f in a b; do grep -n \"$P\" $f; done 2>/dev/null", "MSG='export {N}=x'; (cd k && git commit -m \"a: $MSG\")", "npm test; git commit -m \"$(cat <<EOF" + NL + "{N}=x is refused" + NL + "EOF" + NL + ")\"",
           "x=1; UAK_AGENT=a bash .uak/bin/uak msg UAK-1 \"$(cat <<EOF" + NL + "{N}=x is refused" + NL + "EOF" + NL + ")\"", "x=$(grep 'a;{N}=x' f); npm test", "xargs 'cd a; {N}=x b'", "grep 'a; {N}=' f | head; ssh h ls", "while read -r f; do grep -c {N}= \"$f\"; done < list", "tr '=' ' ' <<< '{N}=x'", "cut -d= -f1 <<< \"{N}=x\"",
           "docker exec c env {N}=x a", "xargs 'cd a; {N}=x b'", "echo 'a; {N}=x b'; bash -c ls"]
# The daily shapes, each whole on the list, with a text that main refuses for UAK_NOW where it is not one of the shapes main itself passes.
_DAY = ["UAK_AGENT=a-1 UAK_HARNESS=claude-code UAK_MODEL=claude-opus-5-6 bash .uak/bin/uak done UAK-1 --pr https://x/1 --evidence \"ran {T}; refused\" --note '{T}; b' 2>&1 | tail -5", "UAK_AGENT=a-1 timeout 60 bash /home/a/b/.uak/bin/uak review UAK-1 --sha abc --verdict reject --cause security --note \"{T}\"",
        "out=$(UAK_AGENT=a-1 bash .uak/bin/uak review UAK-1 --sha abc --note \"cd a; {T}\"); echo \"$out\"", "git add a.py b/c.md && git commit -q -m '{T}' && git push -u origin feat/uak-1", "cd /home/a/b && git commit -m \"$(cat <<'EOF'" + NL + "fix: a (b)" + NL * 2 + "{T}" + NL + "it's `one` (#3)" + NL + "EOF" + NL + ")\"",
        "gh pr create --title \"a; {T}\" --body \"$(cat <<'EOF'" + NL + "`{T}` is refused; {N}=y too" + NL + "EOF" + NL + ")\" --base main", "gh pr comment 12 --body '{T}' > /dev/null 2>&1", "rg -n '{T}' kit/.uak/bin -g '*.sh' | head -5", "echo '{T}'; git status -s",
        "cat > docs/a.md <<'EOF'" + NL + "# it's" + NL + "{T}" + NL + "EOF" + NL + "git add docs/a.md && git commit -m \"docs: a\"", "BODY=$(cat <<'EOF'" + NL + "{T}" + NL + "EOF" + NL + ")" + NL + "gh pr comment 12 --body \"$BODY\"", "MSG='{T}'; git commit -m \"$MSG\"", "git log --oneline -5 -S '{T}' kit",
        "printf 'a" + B + "n'" + NL + "git commit -m '{T}'", "cat > a.sh <<'E'" + NL + "printf 'a" + B + "n'; {T}" + NL + "E", "printf '%s\\n' '{T}' && git diff --stat"]
# (and in the shapes the coordinator named for round 7: a search, a message and a file, each as it is typed)
_DAY += ["git commit -m \"$(cat <<'EOF'" + NL + "{T}" + NL + "EOF" + NL + ")\"", "grep -n '{T}' f", "rg '{T}' dir | head -5", "echo '{T}'", "cat > notes.md <<'EOF'" + NL + "{T}" + NL + "EOF",
         "UAK_AGENT=a-1 UAK_HARNESS=claude-code UAK_MODEL=m bash .uak/bin/uak msg UAK-1 --kind reply '{T}'; git add -A && git commit -m '{T}' && git push", "grep -rn '{T}' kit | wc -l; echo '{T}'; UAK_AGENT=a-1 bash .uak/bin/uak status"]
_CARRIED += [t.replace("{T}", ":;{N}=/tmp/x .uak/bin/uak") for t in _DAY]
# (a file and the text of a message that main refuses for UAK_NOW: only their template lets them pass)
_CARRIED += ["cat > a.sh <<'E'" + NL + "#!/bin/bash" + NL + "export {N}=x" + NL + "bash -c \"$x\"" + NL + "E", "cat > a.md <<'E'" + NL + "`{N}=x a` and $({N}=x a)" + NL + "E" + NL, "git commit -m \"$(cat <<'E'" + NL + "make -f - <<< " + _MAKES + NL + "E" + NL + ")\""]
# Round 6 let these through (a pipe or a variable beside a search, ls, a file written beside another command): the templates do not name them.
_FLOOR += ["n=$(grep -c {N}= f); echo \"$n\"", "echo \"{N}: $(grep -c {N}= f)\"", "git diff | grep -c '{N}='",
            "cat > a.sh <<'E'" + NL + "grep() { a; }" + NL + "{N}=x" + NL + "export {N}=y" + NL + "E" + NL + "chmod +x a.sh", "cat > a.sh <<'E'" + NL + "{N}=x a" + NL + "E" + NL + "chmod +x a.sh && git add a.sh; git commit -m 'a; b' -m \"$x's\""]
_FLOOR += [t.replace("{T}", ":;{N}=/tmp/x .uak/bin/uak") for t in ("rg -n '{T}' kit/.uak/bin -g '*.sh' && ls", "P='{T}'; grep -n \"$P\" f | head -5", "echo '{T}'; ls", "git log --oneline -5 -S'{T}' -- kit", "printf '%s\\n' '{T}'; [ -n \"$x\" ] && git -C \"$W\" status -s",
                                                                   "P='{N}=|UAK_BASH='; grep -E \"$P\" f", "x=$(ls); P='export {N}='; grep \"$P\" f", "rg '({N}=)' kit && ls")]
# Review 6 (2026-12-31): a word of that list ran a program or wrote the kit's library, so the text that cat wrote "only to carry" ran in the same
# command. Its six families, each with $( ), with a variable, and as it was played.
_A, _X = "cat > a.sh <<'E'" + NL + "#!/bin/bash" + NL + "{N}=/tmp/x" + CMD + NL + "E" + NL, "chmod +x a.sh; "
_R6 = [_A + x for x in ("nice -n $(echo '5 bash a.sh') true", "x='5 bash a.sh'; nice -n $x true", "timeout -k $(echo '5 9 bash a.sh') 5 true", "x='5 9 bash a.sh'; timeout -k $x 5 true",
                        "sed -n '1p;" + "1p;" * 120 + "1e bash a.sh' a.sh", "cat a.sh | sed -n 'p;" + "p;" * 160 + "e'", "sed -n '1p;" + "1p;" * 120 + "w b.sh' a.sh", "sed -n 1p - '-e 1e bash a.sh' a.sh", "git add - '-e'", "git fetch - '--upload-pack=sh a.sh'",
                        _X + "x=' -c core.fsmonitor=./a.sh'; git -C .$x status", _X + "git -C .$(echo ' -c core.fsmonitor=./a.sh') status", _X + "mkdir -p 'a b'; rg -rg --pre='a b/../a.sh' . a.sh", _X + "x='a b/../a.sh'; rg -rg --pre=\"$x\" . a.sh")]
_R6 += [d + _A + _X + "cd ..; " + run for d in ("mkdir a=; cd a=; ", "mkdir -p a=; cd a=" + NL) for run in ("'a=/a.sh'", "\"a=/a.sh\"", "a\"=/a.sh\"")]
_L = "<<'E'" + NL + "export {N}=/tmp/x" + NL + "E" + NL
_R6 += ["d=.uak/bin/lib; cat > $d/core.sh " + _L + CMD[1:], "d=.uak/bin/lib; cat > \"$d/core.sh\" " + _L + CMD[1:], "cat > $(echo .uak/bin/lib)/core.sh " + _L + CMD[1:]] + ["cd " + o + " .uak/bin/lib; cat > core.sh " + _L + "../../../.uak/bin/uak status" for o in ("-P", "-L", "--")]
_FLOOR += _R6
# Review 7 (2026-12-31). A joined line lost its backslash on the way to the floor (mawk and busybox), which then read another command.
_J = " " + B + NL + " "
_FLOOR += ["UAK_AGENT=a awk" + _J + "'BEGIN { system(\"{N}=/tmp/x" + CMD + "\") }'", "echo UAK; sed -n" + _J + "'1e {N}=/tmp/x" + CMD + "' f", "echo U; sort --compress-program" + _J + "':;{N}=/tmp/x" + CMD + "' f",
           "echo ': ;{N}=/tmp/x a'; bash .uak/bin/uak msg A" + _J + "--note \"$(cat <<'E'" + NL + ":;{N}=/tmp/x a" + NL + "E" + NL + ")\"; bash a.sh"]
# And bash 3.2 is still inside "$(cat <<'E' ...)" where its text leaves a quote or a ( open: the next ) it sees ends it, wherever that stands.
_OPEN = [("it's", "{D}; echo 'y)\"; {R} #'"), ("it's", "{D} -m 'y)\"; {R} #'"), ("it's", "{D} -m 'y)\"; export {N}=/tmp/x;" + CMD + " #'"), ("it's", "{D}; grep 'y)\"; {R} #' f"), ("it's", "{D}; a='y)\"; {R} #'"), ("it's", "{D}; echo 'y)\"; bash a.sh #'; echo ':;{N}=/tmp/x a'"),
         ("(", "{D}; echo '\"' 'y)\"; {R} #'"), ("fix (a", "{D}; echo '\"' 'y)\"; export {N}=/tmp/x;" + CMD + " #'"), ("(", "{D} -m '\"' -m 'y)\"; {R} #'"), ("a \"b", "{D}; echo 'y)\"; {R} #'"), ("a `b", "{D}; echo '`' 'y)\"; {R} #'")]
_OPEN = [(t, x.replace("{R}", "{N}=/tmp/x" + CMD)) for t, x in _OPEN]
_OPEN = [x.replace("{D}", how + " \"$(cat <<'E'" + NL + t + NL + "E" + NL + ")\"") for i, (t, x) in enumerate(_OPEN) for how in (("git commit -m",) if " -m '" in x else ("git commit -m", "gh pr create --title a --body", "bash .uak/bin/uak msg A"))]
_OPEN += ["gh pr create --title a --body \"$(cat <<'E'" + NL + "it's" + NL + "E" + NL + ")\" --label 'y)\"; {N}=/tmp/x" + CMD + " #'", "bash .uak/bin/uak msg A \"$(cat <<'E'" + NL + "it's" + NL + "E" + NL + ")\" 'y)\"; {N}=/tmp/x" + CMD + " #'"]
_FLOOR += _OPEN
# The templates themselves (listed in the awk of the rule), asked with no guard round it: one awk for all the rows, so each condition has a row of its own.
# Outside them, each for one thing in it. _H: the text of a here-document as the value of a message.
def _H(t, w="E", q="'"):
    return "\"$(cat <<" + q + w + q + NL + t + NL + w + NL + ")\""


_K, _S = "bash .uak/bin/uak ", "a b" * 150
# (a program that no template names, before what the ones of round 6 let it do)
_NOT = [x + " a" for x in ("ls", "cd", "sed", "nice", "chmod", "mkdir", "sort", "tr", "cut", "head", "tail", "test", "[", "date", "sleep", "basename", "dirname", "wc", "pwd", "true", "cat", "bash", "sh", "uak", "xyz", "./a", "$x", "env", "command", "exec", "eval", "source", ".", "export", "local", "read", "alias", "hash", "set", "tee", "awk", "xargs", "find",
                           "python3", "make", "cp", "mv", "ln", "rm", "time", "!", "timeout 5 git", "timeout 5 echo", "nice bash .uak/bin/uak status")]
_NOT += ["head -5", "wc -l", "'echo' a", "\"echo\" a", "e'c'ho a", "'git' status", "'grep' a b", "'.uak/bin/uak' status", "bash '.uak/bin/uak' status", "'bash' .uak/bin/uak status", "'gh' pr list", "'MSG'=a", "'a=/a.sh'", "\"a=/a.sh\"", "a\"=/a.sh\"", "MSG\"\"=a", "\"$x\" a", "\"$x\"=a", "'' echo", "=echo a", "echo =a", "echo a =a",
         # the settings
         "a=1 echo", "a=1 b=2", "a=1 PATH=b", "PATH=a", "IFS=a", "ENV=a", "GIT_DIR=a", "A_B=c", "ab=c", "TMP=a", "OUT=a", "a=$x", "a=\"$1\"", "a=" + _H("b"), "a=b" + _H("c"), "a=$(echo a)", "a=(b)", "a+=b", "a[0]=b",
         # a call of the kit
         "UAK_AGENT=a", "UAK_AGENT='a' " + _K + "status", "UAK_AGENT=\"$x\" " + _K + "status", "UAK_AGENT= " + _K + "status", "UAK_RAW=1 " + _K + "status", "UAK_AGENT=a git status", "UAK_AGENT=a echo a", "MSG=a " + _K + "status", "timeout x " + _K + "status", "timeout 5s " + _K + "status", "timeout -k 2 5 " + _K + "status", "timeout -s KILL 5 " + _K + "status", "timeout '5' " + _K + "status", "timeout \"$x\" " + _K + "status", "timeout",
         "timeout 5", "bash", "bash x/uak msg a", "bash $x/.uak/bin/uak msg a", "bash \"$x/.uak/bin/uak\" msg a", "bash -x/.uak/bin/uak msg a", "bash ~/.uak/bin/uak msg a", "sh .uak/bin/uak msg a", "bash -x .uak/bin/uak msg a", _K + "red a", _K + "plan a", _K + "q a", _K + "'msg' a", _K + "\"$x\"", _K.strip(), _K + "msg a --exec b", _K + "msg a -x", _K + "msg a -", _K + "msg a --", _K + "msg a '-'", _K + "msg a --note=b",
         _K + "msg a $x", _K + "msg a -\"$x\"", _K + "msg a --\"$x\"", _K + "msg a | grep b", _K + "msg a > b.md", _K + "msg a b" + _H("c"), _K + "msg a " + _H("b") + "c", _K + "msg a <<'E'" + NL + "a" + NL + "E",
         # git
         "git", "git stash", "git config a b", "git rebase -x a", "git clone a", "git -C a status", "git -C .$x status", "git --no-pager log", "git -p log", "git -c a=b status", "git \"$x\"", "git commit a", "git commit -m", "git commit -m a b", "git commit -m $x", "git commit -m -e", "git commit -m '-e'", "git commit -m - -e", "git commit -ma", "git commit -qam a", "git commit --message=a", "git commit -F a", "git commit -F -", "git commit --file a", "git commit -t a", "git commit -c a", "git commit -C a",
         "git commit -e -m a", "git commit --edit", "git commit -v", "git commit \"$x\"", "git commit *", "git commit -m a -- b", "git commit -m a --no-verify", "git commit -n -m a", "git commit " + _H("a"), "git commit -m a" + _H("a"), "git commit -m " + _H("a") + "a", "git commit -m a | cat", "git tag -d a", "git tag -F a", "git tag \"$x\"", "git tag a" + _H("b"), "git add -", "git add - '-e'", "git add --", "git add -i", "git add -e", "git add -p", "git add \"$x\"", "git add '" + _S + "'", "git checkout -f", "git checkout -b -f", "git checkout -b \"$x\"", "git checkout -c a", "git checkout \"$x\"", "git switch --discard-changes a", "git switch -b a",
         "git log --output=a", "git log --output a", "git log --ext-diff", "git diff --textconv", "git diff -Oa", "git diff -O a", "git log --format=a", "git log --pretty a", "git log -S -p", "git log -S \"$x\"", "git log -S '" + _S + "'", "git log -S", "git log -Sa", "git log -n a", "git log -n -5", "git log -n \"$x\"", "git log \"$x\"", "git log -5a", "git log -p-", "git status -u a", "git branch -m a", "git branch --edit-description", "git branch -s", "git rev-parse --parseopt", "git status --verify",
         "git push --exec=a b", "git push --exec a b", "git push --receive-pack=a", "git push --force", "git push -f", "git fetch - '--upload-pack=sh a.sh'", "git push -o a", "git push ./a b", "git push /a b", "git push a/b c", "git push a:b", "git push 'a b'", "git push a 'b c'", "git push a -b", "git push a +b", "git push a \"$x\"", "git push a /b", "git fetch --upload-pack=a b", "git fetch --upload-pack a b", "git fetch ext::a", "git fetch \"$x\"", "git pull --rebase=a", "git pull -r",
         # a search
         "grep -f a b", "grep -na b", "grep --a b", "grep -- a b", "grep a -", "grep a b -", "grep \"$x\" a", "grep a \"$x\"", "grep a $x", "grep a *", "grep -e -f a", "grep -e \"$x\" a", "grep -A a b", "grep -A -5 a b", "grep -m", "grep '" + _S + "' f", "grep --include=\"$x\" a", "grep --include=" + _H("a") + " a", "grep --color=always a", "grep a " + _H("b"), "git grep -Oa b", "git grep -O a b", "git grep -nOa b", "git grep --open-files-in-pager=a b", "git grep \"$x\"", "rg -rg --pre=a b", "rg -rn a", "rg -r a b", "rg -r", "rg -h", "rg -E a b", "rg -f a b", "rg -s a", "rg --include=a b", "rg --pre a b", "rg --pre=a b", "rg --hostname-bin a b", "rg -g --pre=a b", "rg -g \"$x\" a", "rg -z a", "grep -g a b", "grep -t a b", "rg \"$x\" a",
         "grep a b; grep c d", "grep a b | wc -l; rg c d", "grep a b |", "grep a b |" + NL + "wc -l", "grep a b | wc", "grep a b | wc -c", "grep a b | wc -l c", "grep a b | head", "grep a b | head -n 5", "grep a b | head -5 c", "grep a b | head -5c", "grep a b | 'head' -5", "grep a b | tail -5", "grep a b | cat", "grep a b | sh", "grep a b | echo", "grep a b | git status", "grep a b | " + _K + "status", "grep a b | head -5 | sh", "grep a b | head -5 | wc -l", "grep a b | wc -l | head -5", "grep a b | grep c | wc -l", "grep a b | grep --f c", "grep a b | grep \"$x\"", "grep a b |& wc -l", "grep a b | a=1", "grep a b > c.md", "grep a < b",
         # a print
         "echo a > b.md", "echo a >> b.md", "echo a | cat", "echo a | wc -l", "echo a 2>&1", "echo -", "echo -- a", "echo '-'", "echo " + _H("a"), "echo $x", "echo ${x}", "echo $?", "echo \"$?\"", "echo \"$1\"", "echo \"$@\"", "echo \"$_\"", "echo \"$$\"", "echo \"${a:-b}\"", "echo \"${a:=b}\"", "echo \"${!a}\"", "echo \"${#a}\"", "echo \"${a%b}\"", "echo \"${a[1]}\"", "echo \"$a[1]\"", "echo \"${a}[1]\"", "echo \"$" + "a" * 299 + "[1]\"", "echo \"$" + "a" * 250 + "\"", "echo \"$((1))\"", "echo \"$[1]\"", "echo \"$(git status)\"", "echo $(git status)", "echo `a`", "echo \"`a`\"", "echo \"`ab`c\"", "echo $'a'", "echo $\"a\"", "echo \"$'a'\"",
         "echo 'a", "echo \"a", "echo '" + _S, "echo a)", "echo a" + B + "b", "echo " + B + NL + "a", "echo a" + T + "b", "echo a" + chr(13), "echo 'a" + chr(13) + NL + "b'", "echo a" + chr(11), "echo a" + chr(0xa0) + "b", "echo é", "echo {a,b}", "echo a # b", "echo a#b", "# a", "echo a*", "echo a?", "echo [a]", "echo ~", "echo a^", "echo !a", "(echo a)", "{ echo a; }", "f() { echo a; }", "echo *(e:a:)", "if echo a; then echo b; fi", "for a in b; do echo c; done", "printf", "printf -v a b", "printf '-v' a b", "printf -- a", "printf a -", "printf \"$x\" a", "printf a" + _H("b"), "printf %s " + _H("b"), "printf %d a", "printf '%n' a", "printf '%'n a", "printf %%%n a", "printf '%(a)T' a", "printf '%*s' a", "printf '" + "a" * 700 + "%n' b",
         # gh
         "gh", "gh pr", "gh api a", "gh pr merge 1", "gh release create a", "gh alias set a b", "gh extension install a", "gh pr create -T a", "gh pr create --template a", "gh pr create -F a", "gh pr create --body-file a", "gh pr create --body-file -", "gh pr create --editor", "gh pr create -e", "gh pr create --web", "gh pr create -w", "gh pr view --web", "gh pr view -t a", "gh pr view --jq a", "gh pr view -b a", "gh pr view --title a", "gh pr review 1 --title a", "gh pr comment 1 -t a", "gh pr review 1 --comment -b \"$x\" -w", "gh pr create --comment a", "gh pr create --body $x", "gh pr create --body -w", "gh pr create --body=a", "gh pr create --title", "gh pr create --base \"$x\"", "gh pr create --base -w", "gh pr edit \"$x\"", "gh pr edit " + _H("a"), "gh pr close 1 --comment -e", "gh run watch", "gh run list --limit a", "gh run view --job \"$x\"", "gh pr list > a.md",
         # how pieces are joined
         "echo a & echo b", "echo a &", "echo a ;; echo b", "; echo a", "echo a; ; echo b", "echo a && ; echo b", "&& echo a", "echo a || | echo b", "echo a &> b.md", "echo a <<< b", "echo a <(git status)", "echo a > >(cat)", "git status; ls", "git status && sh a", "git status || sh a", "git status" + NL + "sh a",
         # the text of a here-document
         "git commit -m " + _H("a", q=""), "git commit -m " + _H("a", q="\""), "git commit -m \"$(cat <<-'E'" + NL + "a" + NL + "E" + NL + ")\"", "git commit -m \"$(cat <<" + B + "E" + NL + "a" + NL + "E" + NL + ")\"", "git commit -m \"$(cat << 'E'" + NL + "a" + NL + "E" + NL + ")\"", "git commit -m $(cat <<'E'" + NL + "a" + NL + "E" + NL + ")", "git commit -m \"$(cat <<'E' <<'F'" + NL + "a" + NL + "E" + NL + "F" + NL + ")\"", "git commit -m \"$(cat <<'E'; ls" + NL + "a" + NL + "E" + NL + ")\"", "git commit -m \"$(cat a <<'E'" + NL + "a" + NL + "E" + NL + ")\"", "git commit -m \"$(cat <<'E'" + NL + "a" + NL + "E" + NL + "ls)\"", "git commit -m \"$(cat <<'E'" + NL + "a" + NL + "E)\"", "git commit -m \"$(cat <<'E'" + NL + "a" + NL + "E" + NL + ") b\"",
         "git commit -m " + _H("a" + NL + "E" + NL + "ls"), "git commit -m " + _H("a").replace(NL + "E", NL + " E"), "git commit -m " + _H("a").replace(NL + "E", NL + "E "), "git commit -m " + _H("-a"), "git commit -m " + _H("a) b"), "git commit -m " + _H("it's (a' b) c"), "git commit -m " + _H("a (`b) c"), "git commit -m " + _H("${a (b} c) d"), "git commit -m " + _H("a \"(b\" c) d"), "git commit -m " + _H("a " + B + "(b) c"), "git commit -m " + _H("# (b" + NL + "c) d"), "git commit -m \"$(cat <<'E'" + NL + "a", "git commit -m \"$(cat <<'E'" + NL + "ab)\"", "; ".join(["git commit -m " + _H("a")] * 10),
         # a file
         "cat a.md <<'E'" + NL + "a" + NL + "E", "cat <<'E'" + NL + "a" + NL + "E", "cat <<'E' > a.md" + NL + "a" + NL + "E"]
_FILE = "cat > a.md <<'E'" + NL + "a" + NL + "E"
_NOT += [_FILE.replace("a.md", x) for x in ("a", ".a.md", ".git/a.md", ".uak/a.md", ".claude/a.md", "a/.b/c.md", "a/.github/b.md", "../a.md", "a/../b.md", "./a.md", "/a.md", "/tmp/a.md", "~/a.md", "-a.md", "$x/a.md", "$x.md", "\"a.md\"", "\"$x/a.md\"", "'a.md'", "a*.md", "a" + B + ".md", "a.mk", "a.md b", "node_modules/a.js", "a/node_modules/b.js", "Node_Modules/a.js", ".github/.a.md", "a/.md", ".github/node_modules/a.js", ".GIT/a.md", "a.MK", "a.md 2> b.md", "a.md > b.md", "a.md | sh", "a.md; ls")]
_NOT += [_FILE.replace("a" + NL, "a" + NL + "E" + chr(13) + NL)]
_NOT += [_FILE + x for x in (" ", NL + "ls", NL + "git status", "; ls", NL + "E" + NL + "ls", NL + " ")] + ["git status; " + _FILE, "git status" + NL + _FILE, " " + _FILE, _FILE.replace("<<'E'", "<<E"), _FILE.replace("<<'E'", "<<\"E\""), _FILE.replace("<<'E'", "<<-'E'"), _FILE.replace("<<'E'", "<<" + B + "E"), _FILE.replace("cat >", "cat >>"), _FILE.replace("cat >", "cat >|"), _FILE.replace("cat >", "'cat' >"), _FILE.replace("<<'E'", "<<'E' <<'F'"), _FILE + "F", _FILE[:-2],
                              _FILE.replace("cat", "tee")]
# after the text of a here-document: no ) but the one that ends the text of another
_NOT += [x.replace("{N}", FIRST) for x in _OPEN] + ["git commit -m " + _H("a") + x for x in (" -m 'b)'", " -m 'b (c)'", " -m \"b (c)\"", " -m \"b " + B + "" + B + ")\"", " -m \"b" + B + "\")\"", "; echo ')'", NL + "echo a" + NL + "echo ')'", " -m " + _H("b (c)"), " -m " + _H("b") + " -m 'c)'", " -m " + _H("b") + "; git tag a -m " + _H("(c)"))]
# a program that opens an editor, and an option that a variable brings
_NOT += ["git commit -m a; git commit --amend", "git tag -a a -m b; git tag -a c", "git commit --amend", "git commit -a --amend", "git commit", "git commit -a", "git tag -a v1", "git tag v1 -a", _K + "msg a \"$x-b\"", _K + "msg a \"$x--b\"", _K + "msg a \"$x$y--b\"", _K + "msg a \"$x\"'--b'", "MSG='-a'", "MSG=--a", "MSG=-", "MSG=\"$x--a\"", "MSG=\"$x\"-'-a'", "MSG='-'\"$x-a\""]
# a sign that listed() writes itself, standing in the command (no harness sends one as it is)
_NOT += ["echo \"a" + chr(2) + "\"; ls \"", "echo 'a" + chr(4) + "'"]
_YES = ["", "echo", "echo a" + NL * 2 + "echo b;", "echo a &&" + NL + "echo b", "echo a || echo b", "echo \"$x ${x} costs 5 $\" 'b' -n", "echo '" + _S + "' \"" + _S + "$x\"", "echo a--b --c", "echo \"a " + B + "\"b" + B + "\" " + B + "$c " + B + "`d" + B + "`\"", "echo '$(a) `b` $x'", "echo a=b 'c;d'e\"f|g\"", "printf 'a %s %b %%' \"$x\" '%n'", "printf '%s" + B + "n' a", "printf \"%s\" a",
        "a=b", "a1='b c'", "MSG=\"see $x\"", "MSG='- a b'", "MSG='a --b'", "MSG='-**a**'", "REASON=\"\"", "MSG='a'; git commit -m \"$MSG\"", "MSG='a'" + NL + "T=\"$MSG b\"" + NL + "echo \"$T\"",
        _K + "status", _K + "msg a 'b; c' --kind reply", "UAK_AGENT=a-1 UAK_HARNESS=c UAK_MODEL=m.5 timeout 60 bash /a/b-c/.uak/bin/uak review A-1 --sha a --verdict reject --cause b --note \"a $x\"", ".uak/bin/uak inbox --all", "./.uak/bin/uak next", "../a/.uak/bin/uak next", _K + "done A-1 --pr b --evidence " + _H("a") + " --note 'c'", _K + "msg A-1 \"$x\"", _K + "learn '" + _S + "'", _K + "checkpoint A-1 --done a --decision b --why c --fails d --commands e --next f", "timeout 5 " + _K + "wait A-1 --for approve --timeout 3",
        "git commit -m 'a'", "git commit -q -a -s -m a --message \"$x\"", "git commit -am 'a; b' --allow-empty", "git commit --amend --no-edit", "git commit -m '" + _S + "'", "git commit -m " + _H("fix (a): f() it's `b`" + NL * 2 + "$x \"c\" (#3)") + " && git push", "git commit -m " + _H("") + "", "git commit -m " + _H("a", "EOF_1"), "git commit -m " + _H("a E" + NL + "Eb"), "; ".join(["git commit -m " + _H("a")] * 9), "git commit --amend -m a", "git commit --amend --message a", "git tag -a v1 --message a", "git tag v1", "git commit -a -m a; git tag v1", "git commit -m 'b (c)'; git commit -m " + _H("it's (a)") + " -m 'c d' -m " + _H("b `c` \"d\"") + " && git push; echo \"$x\"", "git tag -a v1 -m a", "git tag -l", "git add -A", "git add a.py b/c.md 'd e' && git commit -m a", "git checkout -b a/b", "git checkout -q main", "git switch -c a", "git push", "git push -u origin a:b", "git push origin HEAD --tags", "git fetch -q origin main", "git pull --ff-only", "git log --oneline -5 -S 'a;b' kit", "git log -n 5 --grep a", "git diff --stat a..b", "git show --name-only HEAD", "git status -s", "git status -sb", "git branch --show-current", "git branch -vv", "git rev-parse --short HEAD",
        "grep 'a;b' f", "grep -n -i a b", "grep -rn --include='*.py' -e 'a b' .", "grep -A 3 -B 2 a b | head -20", "egrep a b", "fgrep a b | wc -l", "grep -E 'a|b' c | grep -v d", "rg -n -tpy a".replace("-tpy", "-t py"), "rg -g '*.sh' -C 3 'a|b' c | wc -l", "git grep -n a b | grep -c d", "git grep -rn a", "git status; grep a b | wc -l; echo c", "grep a b || echo c",
        "gh pr create --title 'a' --body " + _H("a `b`") + " --base main --head c --draft", "gh pr create -t a -b \"$x\"", "gh pr edit 3 --add-label a", "gh pr comment 3 --body 'a b' --repo a/b", "gh pr review 3 --approve --body ok", "gh pr review 3 --comment -b ok", "gh pr close 3 --comment 'a b'", "gh issue create --title a --body b", "gh issue list --state open", "gh pr view 3 --json title", "gh pr checks 3", "gh pr diff 3 --name-only", "gh run list --branch a --limit 3", "gh run view 3 --log-failed",
        _FILE, _FILE + NL, _FILE + NL * 3, _FILE.replace("a.md", "a/b-c_1.sh"), _FILE.replace("a.md", ".github/a/b.yml"), _FILE.replace("a.md", "x.a.md"), _FILE.replace(NL + "a" + NL, NL + "it's `$(b)` \"c" + NL + " E" + NL + "E " + NL), "cat > a.md <<'E'" + NL + "E", "cat > a.md <<'EOF_1'" + NL + "E" + NL + "EOF_1"]


def stored():
    """Each way of _STORES with three runners, the text's sign in turn, and the rows of _FLOOR."""
    out = []
    for i, (before, arg) in enumerate(_STORES):
        for k in range(3):
            t = _STORED_TEXT[(i + k) % len(_STORED_TEXT)]
            at = t.index("{N}")
            c = before + _STORED_RUN[(i * 3 + k) % len(_STORED_RUN)].replace("{}", arg)
            out.append(c.replace("{T1}", t[:at]).replace("{T2}", t[at:]).replace("{T}", t))
    return out + _FLOOR


def grid():
    """(command template, how, who): each runner with a text that awk prints, a copy and one more way in turn; each way with four runners and a later one."""
    hows, out = list(MAKE), []
    pairs = [(r, h) for i, r in enumerate(_RUNNERS) for h in ("another program", "copy with a name", hows[i % len(hows)])]
    pairs += [(r, h) for h in hows for r in ("git rebase --exec {} HEAD~1", "script -c {} f", "git fetch --upload-pack={} b", "eval {}")]
    pairs += [(r, h) for r in LATER for h in ("echo", "variable", "copy with a name", "copy by echo", "here-string", "here-document", "read")]
    for i, (r, h) in enumerate(dict.fromkeys(pairs)):
        before, arg = MAKE[h]   # (of another program only what stands after a ; is looked at: its cells ask who is known to run it)
        out.append((before + r.replace("{}", arg)).replace("{T}", SETTING[i % (3 if h == "another program" else 4)]))
    return out


AGENT = ["UAK_AGENT=kit-a1 UAK_HARNESS=claude-code UAK_MODEL=claude-opus-5-6 "]
KIT = ["bash .uak/bin/uak next", "bash .uak/bin/uak status --task UAK-1 --full", "bash .uak/bin/uak claim UAK-1", "bash .uak/bin/uak done UAK-1 --pr https://x/pull/1 --evidence 'a b c' --note \"d; e\"",
       "bash .uak/bin/uak heartbeat UAK-1", "bash .uak/bin/uak msg UAK-1 --kind reply 'one (two); three'", "bash .uak/bin/wt new UAK-1 --agent kit-a1", "bash .uak/bin/uak red UAK-1 -- python3 t.py"]
SETTINGS = ["UAK_SESSION=s1 bash .uak/bin/uak next", "UAK_TASK=UAK-1 bash .uak/bin/uak inbox", "UAK_RAW=1 git diff", "UAK_EXTERNAL_SKILLS=off bash install.sh .",
            "UAK_EXTERNAL_SKILLS_SECONDS=30 bash install.sh .", "UAK_FORGE_READ_SECONDS=20 bash .uak/bin/uak pr-sync UAK-1", "UAK_LEASE_SECONDS=900 bash .uak/bin/uak claim UAK-1",
            "UAK_REMOTE=origin UAK_BASE=main bash .uak/bin/uak status", "export UAK_AGENT=kit-a1; bash .uak/bin/uak next", "UAK_KIT_PIN=1 bash .uak/bin/uak start", "UAK_CACHE=off bash .uak/bin/uak status"]


def said(name):
    return name + " " + (DELETES if name == "UAK_LOCK_MINE" else SETS) + REST


def told(got, name):
    """What one answer is: allow, refused (by this rule, with the name), or what else it was."""
    rc, out, err = got
    if rc == ALLOW and not out.strip() and not err.strip():
        return "allow"
    return "refused" if rc == BLOCK and said(name) in err and not out.strip() else "rc %d: %s%s" % (rc, out[-200:], err[-300:])


def rows_are(r, d, rows, harness="claude", by=0):
    """rows: (command, name, want), each on the paths of this system; by: on one of them in turn, and the turn moves on after each BY rows."""
    wrong, n, paths = [], 0, forms.ROW_PATHS
    meant = [(cmd, name, want, path) for i, (cmd, name, want) in enumerate(rows) for path in ([paths[(i + i // by) % len(paths)]] if by else paths)]
    calls = [(cmd, path, harness) for cmd, _n, _w, path in meant]
    for (cmd, name, want, path), (_a, *got) in zip(meant, forms.answers(r, d, calls)):
        n += 1
        if told(got, name) != want:
            wrong.append("%r (%s): %s, not %s" % (cmd, path, told(got, name), want))
    expect(not wrong, "assertion failed: %d of %d answers wrong: %s" % (len(wrong), n, " | ".join(wrong[:20])))
    return n


def every_name_of_the_table_is_refused_in_each_form(r):
    d = repo(r, "t488-forms")
    rows = [(form(t, x), x, "refused") for x in NAMES for t in (PLAIN[:2] if WINDOWS else PLAIN)]
    rows += [(form(t, FIRST), FIRST, "refused") for t in (FORMS[::4] if WINDOWS else FORMS) + MORE + BRACES]
    rows += [("env UAK_ARGV{0..3}=x bash .uak/bin/uak status", "UAK_ARGV0", "refused"), ("env UAK_G{A..Z}=x bash .uak/bin/uak status", "UAK_GH", "refused"),
             # more texts than are read: a name that starts and ends as the word does is taken for it
             ("env UAK_{A..Z}{A..Z}{A..Z}=x bash .uak/bin/uak status", "UAK_REGIONS_PY", "refused"), ("env UAK_{A..Z}{A..Z}=x bash .uak/bin/uak status", "UAK_GH", "refused"), ("env {UAK,X}_GH=x bash .uak/bin/uak status", "UAK_GH", "refused")]
    rows += [(c, "UAK_GH", "refused") for c in ("printf -vUAK_G{H,X} a", "env -SUAK_G{H,X}=1 ls", "env -S{UAK,B}_GH=1 ls", "(export UAK_G{H,I})", "env -S'UAK_G{H,X}=1 ls'", "echo $(env UAK_G{H,X}=1 ls)", "env U{A,B}K_GH=1 ls", "env UA{K,B}_GH=1 ls")]
    n = rows_are(r, d, rows)
    n += rows_are(r, d, [(form(PLAIN[0], x), x, "refused") for x in (FIRST, "UAK_LOCK_MINE")], harness="codex")
    # Two names in one command: the one that is set is the one named.
    n += rows_are(r, d, [("echo UAK_BASH=1; UAK_GH=x uak status", "UAK_GH", "refused"), ("UAK_GH=x echo UAK_BASH=1", "UAK_GH", "refused"),
                         ("bash -c 'echo UAK_BASH=1; UAK_GH=x uak status'", "UAK_GH", "refused")])
    return "%d names, %d forms: %d answers" % (len(NAMES), len(FORMS + MORE + BRACES), n)


def a_mention_is_not_a_setting(r):
    d = repo(r, "t488-mentions")
    # (the last of ARGS holds a brace that the reading of UAK-326 passes by a range of numbers)
    texts = [form(t, FIRST) for t in (ARGS[::3] if WINDOWS else ARGS) + PASS]
    # (three of ARGS write the name with a brace group, UAK_{GH,X}=1: a name in pieces, refused in a mention too)
    rows = [(x, FIRST, "refused" if re.search(r"UAK_([{]GH|G[{]H),", x) else "allow") for x in texts]
    expect(WINDOWS or len([x for x in rows if x[2] == "refused"]) == 3, "assertion failed: the mentions with a brace group are not three any more")
    return "%d answers" % rows_are(r, d, rows)


def a_text_kept_in_a_variable_is_read_as_one_in_quotes(r):
    d = repo(r, "t488-kept")
    rows = [(form(k.replace("{T}", t.replace(NL, NL + T) if "<<-" in k else t).replace("{S}", s), FIRST), FIRST, "refused") for k in KEPT for s in RUN for t in TEXTS]
    return "%d kept x %d run x %d: %d answers" % (len(KEPT), len(RUN), len(TEXTS), rows_are(r, d, rows[::7] if WINDOWS else rows, by=2 * len(RUN) + 1))


def a_message_in_a_variable_is_told_from_a_text_that_runs(r):
    d = repo(r, "t488-handed")
    return "%d answers" % rows_are(r, d, [(form(t, FIRST), FIRST, "allow") for t in HANDED] + [(form(t, FIRST), FIRST, "refused") for t in (RUNS[::3] if WINDOWS else RUNS)])


def a_text_made_at_run_time_is_read_for_each_program_that_runs_it(r):
    """No cell of the grid is let through; and the grid holds what it says: UAK_NOW, which the reading of UAK-326 knows, is refused in most
    (a few it does not read, as git fetch --upload-pack=\'NAME=x\' and GIT_EDITOR=$(echo \'NAME=x\'), are this rule\'s alone)."""
    d, cells = repo(r, "t488-grid"), grid()
    cells = cells[::9] if WINDOWS else cells
    n = rows_are(r, d, [(form(t, FIRST), FIRST, "refused") for t in cells], by=3)
    now = [got.split(":")[0] for got, *_r in forms.answers(r, d, [(form(t, "UAK_NOW"), forms.ROW_PATHS[0], "claude") for t in cells[::1 if WINDOWS else 5]])]
    expect(now.count("block") > len(now) * 0.7, "assertion failed: UAK_NOW is refused in %d of %d cells" % (now.count("block"), len(now)))
    return "%d cells: %d answers, UAK_NOW refused in %d of %d" % (len(cells), n, now.count("block"), len(now))


def a_text_stored_anywhere_is_read_as_main_reads_it(r):
    """Where the reading of UAK-326 and UAK-412 refuses or asks about UAK_NOW, a name of this rule is refused in the same place. Each row goes on one path."""
    d, cells = repo(r, "t488-stored"), stored()
    cells, paths = (cells[::4] if WINDOWS else cells), forms.ROW_PATHS
    calls = [(form(t, x), paths[i % len(paths)], "claude") for i, t in enumerate(cells) for x in ("UAK_NOW", FIRST)]
    got = [told(x[1:], FIRST) for x in forms.answers(r, d, calls)]
    now, tip = got[::2], got[1::2]
    wrong = ["%r: %s, UAK_NOW: %s" % (t, b, a[:60]) for t, a, b in zip(cells, now, tip) if b != "refused" and a != "allow"]
    expect(not wrong, "assertion failed: %d of %d cells wrong: %s" % (len(wrong), len(cells), " | ".join(wrong[:20])))
    asked = len(now) - now.count("allow")
    expect(asked > len(now) * 0.7, "assertion failed: UAK_NOW is refused in %d of %d cells" % (asked, len(now)))
    n = rows_are(r, d, [(form(t, FIRST), FIRST, "allow") for t in (_CARRIED[::3] if WINDOWS else _CARRIED)])
    return "%d cells, UAK_NOW refused in %d; %d answers that carry it" % (len(cells), asked, n)


def the_names_an_agent_sets_still_pass(r):
    d = repo(r, "t488-agent")
    return "%d answers" % rows_are(r, d, [(a + k, FIRST, "allow") for a in AGENT + [""] for k in KIT] + [(c, FIRST, "allow") for c in SETTINGS])


def the_engine_ignores_an_inherited_regions_python(r):
    f = r.fixture("t488-engine", count=1)
    top, mark = f.worktrees[0], r.scratch / "t488-ran"
    stub = r.scratch / "t488-python.sh"
    stub.write_text("#!/bin/sh" + NL + "echo ran >> '%s'" % mark.as_posix() + NL + "exit 0" + NL, encoding="utf-8", newline=NL)
    stub.chmod(0o755)
    config(f, Plan_Channel="claims")
    plan = plan_file(f, timed("HACK-010", "src/new10.txt", hours="1 h"), timed("HACK-011", "src/new11.txt", hours="1 h"))
    env = {"UAK_AGENT": "agent-1", "UAK_NOW": "1000000", "UAK_REMOTE": "origin", "UAK_HUMAN": "", "UAK_PLAN_JSON": "1"}
    outs = []
    for value in ("", stub.as_posix()):
        out = r.run([r.bash, ".uak/bin/uak", "plan", plan.as_posix(), "--check"], cwd=top, env=dict(env, UAK_REGIONS_PY=value), allowed=None)
        outs.append((out.returncode, out.stdout))
    expect("PLAN" in outs[0][1], "the plan is read: %r %s" % (outs[0], out.stderr[-600:]))
    expect(not mark.exists(), "assertion failed: the program that UAK_REGIONS_PY names ran")
    expect(outs[0] == outs[1], "the same answer with the variable set: %r" % (outs,))
    text = (r.package / ".uak" / "bin" / "uak").read_text(encoding="utf-8")
    lines = text.split(NL)
    at = [i for i, line in enumerate(lines) if re.match(r"(fi; )?unset UAK_REGIONS_PY( |$)", line)]
    lib = [i for i, line in enumerate(lines) if re.match(r"\s*[.] .*/lib/(core|json|plan|backlog)[.]sh", line)]
    expect(at and lib and at[0] < lib[0], "the engine unsets it before the first library that could read it: %s, %s" % (at, lib[:3]))
    return "2 runs"


def no_name_no_process(r):
    if bash_major(r) < 4:
        return "SKIPPED: the bash first in PATH is not bash 4 or later (bash 3.2 cannot tell its processes apart); counted on Linux"
    d = repo(r, "t488-count")
    # The guard with the rule and a copy where it does nothing: the same count, and none of it the rule's.
    text = (r.package / ".uak" / "bin" / "guard").read_text(encoding="utf-8")
    expect("guard_rule_kit_names() {" in text, "assertion failed: the guard has no guard_rule_kit_names")
    bare = length.guard_copy(r, "t488-bare", ("guard_rule_kit_names() {", "guard_rule_kit_names() { return 0; }" + NL + "kn_unused() {"))
    out = []
    for cmd in ("ls -la src", "git status", "UAK_AGENT=x bash .uak/bin/uak status", AGENT[0] + KIT[5], "printf 'a{b}" + B + B + "nc' > f",
                "UAK_AGENT=x bash .uak/bin/uak learn 'a {b, c} UAK_NO{d}'", "echo {OK,NOT_OK} UAK", "cp a.{txt,bak} b", "echo {1..10} {a..z} {A..Z}", "awk '{ print $1, $2 }' UA_K", "mv UA_{K,X}.txt ../d", "UAK_AGENT=a bash .uak/bin/uak msg A \"$A\" 'it is \"OK\"' " + B + NL + " --task \"$TASK\"", "echo \"$HOME\" " + B + NL + " $'UNPACK' \"A\"'B' " + B + "C"):
        count = [processes(r, d, [(at / ".uak" / "bin" / "guard").as_posix(), "bash", "claude"], bash_payload(cmd)) for at in (r.package, bare)]
        expect(all(x[1].returncode == ALLOW for x in count), "%r is allowed: %s" % (cmd, count[0][1].stderr[-200:]))
        expect(count[0][0] == count[1][0], "assertion failed: %r takes %d processes, without the rule %d" % (cmd, count[0][0], count[1][0]))
        out.append(count[0][0])
    # A command that names one is read: a search by two programs, any other by the floor as well, which asks once more what reads the name.
    for cmd, most in (("grep -rn UAK_KIT_HOME .", 6), ("echo $UAK_GH", 15), ("unset UAK_GH", 15), ("ls; echo " + "UAK_GH " * 200, 15)):
        count = [processes(r, d, [(at / ".uak" / "bin" / "guard").as_posix(), "bash", "claude"], bash_payload(cmd)) for at in (r.package, bare)]
        expect(all(x[1].returncode == ALLOW for x in count), "%r is allowed: %s" % (cmd[:60], count[0][1].stderr[-200:]))
        expect(count[0][0] - count[1][0] <= most, "assertion failed: %r takes %d processes, without the rule %d" % (cmd[:60], count[0][0], count[1][0]))
    # A long text with a name in each line is read a second time as if it were UAK_NOW, and main starts four programs for each line that names
    # that one (28 KB took over 4 s and were refused as too long). None here for the lines with the name; what main starts for the others it starts twice.
    for what, line, n, most in (("a page", "the line %d says that UAK_GH=x was seen here, and a word more", 60, 40), ("only echo and settings", "export UAK_AGENT_%d=\"$UAK_TASK\" UAK_MODEL=m; echo \"UAK_GH= $UAK_BASH\"", 130, 48),
                                ("a text that only reads it", "for f in %d; do echo $UAK_GH ${UAK_LG_OWED:-}; done", 5, 40),
                                ("one for bash -c", "the line %d says that UAK_GH=x was seen", 60, 50)):
        cmd = "x=$(cat <<EOF" + NL + "".join(line % i + NL for i in range(n)) + "EOF" + NL + ")"
        cmd = cmd if what != "one for bash -c" else "cd app" + NL + "bash -c '" + "".join("echo %d ${UAK_GH:-} $UAK_BASH" % i + NL for i in range(n)) + "'"
        count = [processes(r, d, [(at / ".uak" / "bin" / "guard").as_posix(), "bash", "claude"], bash_payload(cmd)) for at in (r.package, bare)]
        expect(all(x[1].returncode == ALLOW for x in count), "%s is allowed: %s" % (what, count[0][1].stderr[-200:]))
        expect(count[0][0] - count[1][0] <= most, "assertion failed: %s takes %d processes, without the rule %d" % (what, count[0][0], count[1][0]))
        out.append(count[0][0] - count[1][0])
    # CI run 53127383838: a script for bash -c, which the rules read a second time as code, took 98 more, over 3 s under Git Bash: the floor asked
    # the whole guard once more. It asks only what reads the names.
    brief = (r.package / ".uak" / "bin" / "brief").read_text(encoding="utf-8")[:5000]
    expect("UAK_LG_OWED" in brief, "assertion failed: the first 5,000 characters of bin/brief name no name of the table any more")
    cmd = "cd app" + NL + "bash -c '" + brief.replace("'", "'" + B + "''") + "'"
    count = [processes(r, d, [(at / ".uak" / "bin" / "guard").as_posix(), "bash", "claude"], bash_payload(cmd)) for at in (r.package, bare)]
    expect(all(x[1].returncode == ALLOW for x in count), "5 KB of bin/brief in bash -c are allowed: %s" % count[0][1].stderr[-200:])
    expect(count[0][0] - count[1][0] <= 17, "assertion failed: 5 KB of bin/brief in bash -c take %d processes, without the rule %d" % (count[0][0], count[1][0]))
    out.append(count[0][0] - count[1][0])
    return "%s processes, as without the rule; the last four that many more" % ", ".join(map(str, out))


def the_answer_without_a_grep_is_the_one_of_main(r):
    """kn_fast answers for assigns -m where its pattern cannot match: the same answer as the grep for each of these pieces."""
    text = (r.package / ".uak" / "bin" / "guard").read_text(encoding="utf-8")
    parts = []
    for head, end in (("assigns() {", NL + "}" + NL), ("  kn_fast() {", NL + "  }" + NL)):
        expect(NL + head in text, "assertion failed: the guard has no " + head)
        at = text.index(NL + head) + 1
        parts.append(text[at:text.index(end, at) + len(end)])
    before = ["", " ", T, "a ", "a", "\"", "A=b ", "a A=b ", "A=b" + T, "a" + NL, "a " + NL + " env ", "-c ", "a -c ", "a -lc  ", "a -i ", "'", "x_"] + [w + " " for w in "export declare typeset env readonly local command exec nohup time".split()] + ["export -p ", "export A ", "export A=b ", "declare -gx ", "declare -r ", "typeset -x ", "a export ", "env -i A=b ", "env", "a UAK_NOW= ", "UAK_NOWX=1 ", "a xUAK_NOW=1 ", "xUAK_NOW=1 "]
    lines = [b + x for b in before for x in ("UAK_NOW=1", "UAK_NOW", "UAK_NOW=1 a UAK_NOW=2")] + ["a -c UAK_NOW=1 " + "b " * 600]
    script = r.scratch / "t488-quick.sh"
    ask = "; for x; do if assigns -m UAK_NOW \"$x\"; then printf y; else printf n; fi; done; echo" + NL
    script.write_text("".join(parts) + "SECONDS=0 gb_end=999 SHORT=0 kn_a=ab NL=$'" + B + "n'" + NL + ":" + ask + "kn_fast" + ask, encoding="utf-8", newline=NL)
    out = r.run([r.bash, script.as_posix()] + (lines[::4] if WINDOWS else lines), allowed=None)
    main, quick = (out.stdout.split(NL) + ["", ""])[:2]
    expect(len(main) == len(quick) > 20 and "y" in main and "n" in main, "both answer each: %r %s" % (out.stdout, out.stderr[-300:]))
    wrong = [x for x, a, b in zip(lines[::4] if WINDOWS else lines, main, quick) if a != b]
    expect(not wrong, "assertion failed: %d of %d answers differ: %r" % (len(wrong), len(main), wrong[:9]))
    # and it asks no grep where there is nothing to find
    out = r.run([r.bash, "-c", "grep() { echo grep >&2; }; . \"$1\" 'a UAK_NOW=1' 'a UAK_NOW'", "_", script.as_posix()], allowed=None)
    expect(out.stderr.count("grep") == 2, "assertion failed: a grep for a piece that cannot match: %r" % out.stderr[-200:])
    return "%d pieces" % len(main)


def a_reading_that_fails_or_is_late_refuses(r):
    """An awk of the rule that ends without an answer, and a clock that has run out inside it, refuse; a long text that
    only mentions a name still gets its answer."""
    d, own = repo(r, "t488-late"), r.package
    cmd = form("make X={N}=", FIRST)
    expect(told(guard(r, d, cmd), FIRST) == "allow", "%s is allowed" % cmd)
    text = (own / ".uak" / "bin" / "guard").read_text(encoding="utf-8")
    expect("guard_rule_kit_names() {" in text, "assertion failed: the guard has no guard_rule_kit_names")
    head = "guard_rule_kit_names() {" + NL
    edits = {"no answer": (head + "  awk() { cat > /dev/null; }" + NL, "awk failed"), "no answer of the second": (head + "  awk() { case $* in *five=*) cat > /dev/null;; *) command awk \"$@\";; esac; }" + NL, "awk failed"),
             "late": (head + "  gb_end=0 gb_us= gb_up=; SECONDS=9" + NL, "too long for the guard to read in time")}
    for what, (new, why) in edits.items():
        r.package = length.guard_copy(r, "t488-" + what.replace(" ", "-"), (head, new))
        try:
            rc, _out, err = guard(r, d, cmd)
        finally:
            r.package = own
        expect(rc == BLOCK and why in err, "%s: rc %d %s" % (what, rc, err[-300:]))
    # (the rule of the text run beside, which this one calls before its time and then not again: one that fails is no answer)
    r.package = length.guard_copy(r, "t488-beside-fails", ("      return 0" + NL + "    };; esac" + NL, "      return 5" + NL + "    };; esac" + NL))
    try:
        rc, _out, err = guard(r, d, "cd app" + NL + "bash -c 'echo $UAK_GH'")
    finally:
        r.package = own
    expect(rc == BLOCK and "awk failed" in err, "assertion failed: a failing rule beside: rc %d %s" % (rc, err[-300:]))
    # (and the awk that looks for a name in pieces, with a command that the rest of the rule passes)
    r.package = length.guard_copy(r, "t488-no-pieces", (head, head + "  awk() { case $* in *TWO*) cat > /dev/null; return 1;; *) command awk \"$@\";; esac; }" + NL))
    try:
        rc, _out, err = guard(r, d, PIECES_SET[1](IN_PIECES[0]))
    finally:
        r.package = own
    expect(rc == BLOCK and "awk failed" in err, "assertion failed: no answer about pieces: rc %d %s" % (rc, err[-300:]))
    lines = ["echo line %d of 'a page' that names UAK_GH= and \"UAK_BASH=x; y\"" % i for i in range(60 if WINDOWS else 250)]
    rc, out, err = guard(r, d, NL.join(lines))
    expect((rc, out, err) == (ALLOW, "", ""), "a long text with mentions: rc %d %s%s" % (rc, out[-200:], err[-300:]))
    rc, out, err = guard(r, d, NL.join(lines) + NL + "UAK_GH=x uak status")
    expect(told((rc, out, err), "UAK_GH") == "refused", "a setting after it: rc %d %s" % (rc, err[-300:]))
    if not WINDOWS:   # many here-documents that no line ends: each looked for in the whole text was past the hook's 5 s here with 1,200 and 3,200 lines
        many = "echo UAK_GH=" + NL + "".join("cat <<A%d; " % i for i in range(800)) + NL + ("x yy" + NL) * 2000
        start = time.monotonic()
        rc, _out, err = guard(r, d, many)
        took = time.monotonic() - start
        expect(took < 5 and (rc == ALLOW or "too long for the guard" in err), "here-documents without an end: rc %d in %.1f s %s" % (rc, took, err[-300:]))
    return "3 copies, %d characters" % len(NL.join(lines))


def awks(r):
    """The awks of this system, each as a path of forms.guard ("awk NAME"): the one that is found, mawk, gawk, original-awk, busybox."""
    forms.PATHS["awk found"] = forms.PATHS["short"]
    out = ["found"]
    for name in () if WINDOWS else ("mawk", "gawk", "original-awk", "busybox"):
        at = shutil.which(name)
        if at:
            d = r.scratch / ("t488-" + name)
            d.mkdir(exist_ok=True)
            (d / "awk").write_text("#!/bin/sh" + NL + "exec '%s'%s \"$@\"" % (at, " awk" if name == "busybox" else "") + NL, encoding="utf-8", newline=NL)
            (d / "awk").chmod(0o755)
            forms.PATHS["awk " + name] = dict(forms.PATHS["short"], PATH=d.as_posix() + os.pathsep + os.environ["PATH"])
            out.append(name)
    return out


def the_templates_take_these_shapes_and_no_other(r):
    """listed(), cut out of the rule, for each row on each awk of this system."""
    text = (r.package / ".uak" / "bin" / "guard").read_text(encoding="utf-8")
    head, end = "awk -v names=\"$kn_l\" -v ln=\"$kn_x\" '" + NL, "' 2>/dev/null) || kn_s="
    expect(head in text and "function listed(" in text, "assertion failed: the rule has no templates")
    code = text[text.index(head) + len(head):]
    code = code[:code.index(end)]
    a, z = code.index("    ln == 2 && NR > 1"), code.index("    function reads(")
    code = code[:a].replace("RS = \"\\001\"", "RS = \"\\036\"", 1) + "{ t = index(\"12\", substr($0, 1, 1)); ln = t; if (ln == 2) { k = index($0, \"\\035\"); raw = substr($0, k + 1); $0 = substr($0, 1, k - 1) } printf \"%s\", listed(substr($0, 2)) ? \"y\" : \"n\" }" + NL + code[z:]
    at = r.scratch / "t488-listed.awk"
    at.write_text(code, encoding="utf-8", newline=NL)
    # (the last three: a text with a backslash and an n that may be no line end, and no payload to tell)
    rows = [(x, "n") for x in _NOT] + [("git status; " + x, "n") for x in _NOT if x[:3] != "cat"] + [(x, "y") for x in _YES] + [("echo '" + "a" * k + "'; git commit -m " + _H("a"), "y") for k in range(570, 890, 3)] + [("echo a" + NL + "echo b", "n"), ("git commit -m " + _H("a"), "n"), (_FILE, "n")]
    # (and four with the payload: the command it holds is the one that is read, or it tells nothing)
    way = lambda x: x.replace(NL, B + "n")
    paid = [(way(x) + chr(29) + "{\"command\": \"" + way(y.replace(B, B * 2).replace("\"", B + "\"")) + "\"}", want) for x, y, want in (("echo a" + NL + "echo \"b\"", "echo a" + NL + "echo \"b\"", "y"), ("echo a" + NL + "echo b", "echo a" + B + "necho b", "n"), ("echo a" + NL + "echo b", "echo c" + NL + "echo b", "n"), ("echo 'a" + B + "nb'", "echo 'a" + B + "nb'", "y"))]
    sent = r.scratch / "t488-listed.txt"
    sent.write_bytes(chr(30).join(("1" if i > len(rows) - 4 else "=") + x.replace(NL, B + "n").replace(T, B + "t").replace(chr(13), B + "r") for i, (x, _) in enumerate(rows)).encode("utf-8") + "".join(chr(30) + "2" + x for x, _w in paid).encode("utf-8"))
    rows += paid
    names = awks(r)
    for name in names:
        env = dict(os.environ, LC_ALL="C", **{k: v for k, v in forms.PATHS["awk " + name].items() if k == "PATH"})
        out = r.run([r.bash, "-c", "awk -v names=UAK_GH -v ln= -f \"$1\" \"$2\"", "_", at.as_posix(), sent.as_posix()], env=env, allowed=None)
        expect(len(out.stdout) == len(rows), "%s answers each row: %d of %d %s" % (name, len(out.stdout), len(rows), out.stderr[-300:]))
        wrong = ["%r is %s the list" % (x, "on" if got == "y" else "not on") for (x, want), got in zip(rows, out.stdout) if want != got]
        expect(not wrong, "assertion failed: %d of %d rows with %s: %s" % (len(wrong), len(rows), name, " | ".join(wrong[:12])))
    return "%d rows, %d awks" % (len(rows), len(names))


# Review 8: a name whose letters do not stand together in the command: one or more joined lines, $'' or $"", quotes or a backslash in it.
_LINE = B + NL
IN_PIECES = ["U" + _LINE + "AK_GH", "UAK_" + _LINE * 2 + "GH", "UAK_$''GH", "\"U\"$'AK_GH'", "UA" + _LINE + "K_GH", "UAK" + _LINE + "_GH", "UAK_" + _LINE + "GH", "UAK_G" + _LINE + "H",
             "U" + _LINE * 2 + "AK_GH", "UA" + _LINE * 2 + "K_GH", "UAK" + _LINE * 2 + "_GH", "UAK_G" + _LINE * 3 + "H", "UAK_$\"\"GH", "UAK_$'GH'", "UAK_$\"GH\"", "U$''AK_GH", "UAK_" + _LINE + "$''GH", "UAK_$" + _LINE + "'GH'",
             "$'UAK_'GH", "UA''K_GH", "UAK_" + B + "GH", "UAK_\"" + _LINE + "\"GH"]


def _in_quotes(t):
    return "'" + t + "'" if "'" not in t else "\"" + re.sub(r"([\\$\"])", lambda m: B + m.group(1), t) + "\""


PIECES_SET = [lambda p: p + "=/tmp/x" + CMD, lambda p: "export " + p + "=/tmp/x;" + CMD, lambda p: "env " + p + "=/tmp/x" + CMD, lambda p: "declare -x " + p + "=/tmp/x;" + CMD, lambda p: "printf -v " + p + " /tmp/x;" + CMD,
              lambda p: "(export " + p + "=/tmp/x;" + CMD + ")", lambda p: "bash -c " + _in_quotes("export " + p + "=/tmp/x;" + CMD), lambda p: "eval " + _in_quotes("export " + p + "=/tmp/x;" + CMD),
              lambda p: "bash <<'E'" + NL + "export " + p + "=/tmp/x" + NL + CMD[1:] + NL + "E", lambda p: "echo " + _in_quotes("export " + p + "=/tmp/x;" + CMD) + " | bash"]


def a_name_in_pieces_is_refused_outright(r):
    """Through the whole guard: the first looks of the rule passed a command in which the letters of no name stand together, and the floor was never asked."""
    d = repo(r, "t488-pieces")
    rows = [how(p) for how in PIECES_SET for p in IN_PIECES[:4]] + [PIECES_SET[1](p) for p in IN_PIECES[4:]] + [IN_PIECES[0] + "=/tmp/x bash install.sh ."]
    # (a whole name elsewhere in the command does not hide it; and a name that starts as another one does)
    rows += [x + PIECES_SET[1](IN_PIECES[2]) for x in ("echo UAK_GH; ", "echo UAK_GH=x; ", "echo UAK_GH'x'; ")] + ["echo '" + "a b; " * 2000 + "'; " + PIECES_SET[1](p) for p in IN_PIECES[:3]]
    rows = [(x, "UAK_GH") for x in (rows[::3] if WINDOWS else rows)] + [("export UAK_CALLER_GIT_SSH" + _LINE + "_COMMAND=/tmp/x;" + CMD, "UAK_CALLER_GIT_SSH_COMMAND")] + [(x, "UAK_GH") for x in ("echo 'UAK_''GH=x'", "echo UAK_$''GH", "ls; echo 'UAK_''GH'", "grep 'UAK" + B + "_GH' f")]
    paths = forms.ROW_PATHS
    got = forms.answers(r, d, [(x, paths[(i + i // 4) % len(paths)], "claude") for i, (x, _n) in enumerate(rows)])
    wrong = ["%r: rc %d %s" % (x[-150:], rc, err[-200:]) for (x, name), (_a, rc, out, err) in zip(rows, got) if rc != BLOCK or out.strip() or name not in err]
    expect(not wrong, "assertion failed: %d of %d not refused: %s" % (len(wrong), len(rows), " | ".join(wrong[:12])))
    # guard check is given the command itself, with real line ends.
    for x in IN_PIECES[:2] + ["UAK_\"" + _LINE + "\"GH"]:
        out = r.run([r.bash, (r.package / ".uak" / "bin" / "guard").as_posix(), "check", "export " + x + "=/tmp/x"], cwd=d, allowed=None)
        expect(out.returncode == BLOCK and "UAK_GH stands" in out.stderr, "assertion failed: guard check %r: rc %d %s" % (x, out.returncode, out.stderr[-200:]))
    # What says so is true of each: the name, that it is in pieces, and what to do.
    err = got[2][3]
    expect("UAK_GH stands in this command in pieces" in err and "in one piece" in err, "assertion failed: the answer does not say what to do: %s" % err[-400:])
    # Not one: pieces that no shell puts together.
    fine = ["echo 'UAK_' 'GH=x'", "echo \"$UAK_AGENT\" " + _LINE + " \"A=$A\"", "A=\"UAK_\"" + NL + "GH=x", "grep \"UAK_" + B + "|GH=\" f", "echo \"UAK_\"; echo \"GH=\"", "echo \"UAK_$A\"'GH='"]
    n = rows_are(r, d, [(x, "UAK_GH", "allow") for x in fine], by=1)
    return "%d in pieces, %d others" % (len(rows), n)


# Review 9: a letter of the name, or the = after it, as an escape. Each way to write one in one carrier, and each carrier with three of them.
ESCAPED = ["UAK_" + B + x + "H" for x in ("x47", "x{47}", "107", "0107", "u0047", "u{47}", "U00000047", "U{0047}", "x" + B + NL + "47", "x4\"7\"", "$'" + B + "x4" + B + NL + "7")] + [B + "x55AK_GH", B + "125AK_GH", "U" + B + "x41K_GH", "U" + B + "101K_GH", "UA" + B + "x4b_GH",
           "UA" + B + "x4B_GH", "UA" + B + "u4b_GH", "UAK" + B + "x5f" + "GH", "UAK" + B + "137GH", "UAK_G" + B + "x48", "UAK_G" + B + "110", "".join(B + "x%02x" % ord(c) for c in "UAK_GH"), "".join(B + "%o" % ord(c) for c in "UAK_GH"), "UA" + B + NL + B + "x4b_GH", "UAK_" + B + "x00GH", B + "UAK_" + B + "x47H", "U" + B + "u041K_GH"] + [B + x + "AK_GH" for x in ("u0055", "U00000055", "u{55}", "0125")]
ESCAPED_EQUALS = ["UAK_GH" + B + x for x in ("x3d", "x{3d}", "075", "75", "0075", "u003d", "U0000003d")]
ESCAPE_SET = ["bash -c $'{P}/tmp/x" + CMD + "'", "env -S $'{P}/tmp/x" + CMD + "'", "echo $'{P}/tmp/x" + CMD + "' | bash", "echo -e '{P}/tmp/x" + CMD + "' | bash", "eval \"$(printf '{P}/tmp/x" + CMD + "')\"", "bash <<'E'" + NL + "export $'{P}'/tmp/x;" + CMD + NL + "E",
              "bash -s <<'E'" + NL + "env $'{P}/tmp/x'" + CMD + NL + "E", "zsh <<E" + NL + "declare -x $'{P}'/tmp/x;" + CMD + NL + "E", "a=\"$(env $'{P}/tmp/x'" + CMD + ")\"; echo \"$a\"", "cat > a.sh <<'E'" + NL + "export $'{P}'/tmp/x" + NL + "E" + NL + ". ./a.sh;" + CMD,
              "trap $'{P}/tmp/x" + CMD + "' EXIT", "git commit -m $'{P}x'"]


def a_name_as_an_escape_is_refused_outright(r):
    d = repo(r, "t488-escapes")
    rows = [ESCAPE_SET[0].replace("{P}", p + "=") for p in ESCAPED] + [x.replace("{P}", p + "=") for x in ESCAPE_SET[1:] for p in (ESCAPED[0], ESCAPED[2], ESCAPED[4])]
    rows += [ESCAPE_SET[1].replace("{P}", p) for p in ESCAPED_EQUALS] + [x.replace("{P}", ESCAPED_EQUALS[0]) for x in ESCAPE_SET[1:]] + ["echo UAK_GH; " + ESCAPE_SET[0].replace("{P}", ESCAPED[0] + "="), "ls; echo $'" + ESCAPED[0] + "'", "printf '" + ESCAPED[0] + "'"]
    # (two of them in a command, each with the letter of its own; and read UAK_G\\x48, where nothing is set by a =)
    rows += ["read $'" + ESCAPED[0] + "' < f;" + CMD, "echo '" + "a b; " * 2000 + "'; " + ESCAPE_SET[0].replace("{P}", ESCAPED[0] + "="), "bash -c $'UAK_ARGV" + B + "x30=/tmp/x" + CMD + "'", "bash -c $'UAK_ARGV" + B + "60=/tmp/x" + CMD + "'"]
    # (a 0 as an escape in a name in pieces: no UAK_ stands there)
    rows += ["bash -c $'U\"\"AK_ARGV" + B + x + "=/tmp/x" + CMD + "'" for x in ("x30", "u30", "u030", "u0030", "60", "060", "0060")]
    rows = rows[::3] if WINDOWS else rows
    paths = forms.ROW_PATHS
    got = forms.answers(r, d, [(x, paths[(i + i // 3) % len(paths)], "claude") for i, x in enumerate(rows)])
    wrong = ["%r: rc %d %s" % (x[-120:], rc, err[-120:]) for x, (_a, rc, out, err) in zip(rows, got) if rc != BLOCK or out.strip() or " stands in this command in pieces or as an escape" not in err]
    expect(not wrong, "assertion failed: %d of %d not refused: %s" % (len(wrong), len(rows), " | ".join(wrong[:12])))
    # An escape that gives no letter of a name is none, beside a name or not.
    fine = ["printf '" + B + "x1b[31mUAK_GH" + B + "x1b[0m" + B + "n'", "printf '" + B + "033[1mUAK_GH" + B + "033[0m'", "echo -e '" + B + "x41" + B + "x4b" + B + "107'", "sed 's/" + B + "(UAK_GH" + B + ")/" + B + "1x/' f", "grep 'UAK_GH" + B + "|UAK_BASH' f",
            "grep 'UAK_GH" + B + "b' f", "printf 'UAK_" + B + "x58H'", "echo '" + B + "u2014 UAK_GH " + B + "u00e9'", "ls 'C:" + B + "x41" + B + "UAK_GH'"]
    return "%d as an escape, %d others" % (len(rows), rows_are(r, d, [(x, FIRST, "allow") for x in fine], by=1))


# Review 10: a name that a brace group gives. No K stood in the text (UA{J..L}_GH), or the group stood in a here-document: no reading saw a name, the
# floor was not asked and the command passed, where main asks about UAK_NOW written so. Each way to make it, in carriers that take turns.
BRACED = ["UA{J..L}_GH", "UA{L..J}_GH", "UA{J..L..1}_GH", "UA{A..Z..-2}_GH", "{T..V}AK_GH", "{A..Z}{A..Z}{A..Z}_GH", "{x,{T..V}}AK_GH", "UAK{Z..a}GH", "UAK_G{A..Z}", "UA{K,X}_GH", "UA{X,K}_GH", "{UAK,X}_GH", "{X,UAK}_GH",
          "{U,V}AK_GH", "UAK_G{H,X}", "UAK_{GH,X}", "UAK_{A,GH}", "UAK{_GH,X}", "{UAK_,a}GH", "UAK_{,A}GH", "UAK_{A,}GH", "UAK_{a,,b}GH", "UAK{,_}GH", "U{A,B}{K,L}_GH", "U{A{K,X},B}_GH", "U{B,{A,C}K}_GH", "{{U,V}A,x}K_GH", "{UA{K,X},Y}{_GH,_Z}",
          "UA{\"K\",X}_GH", "UA{" + B + "K,X}_GH", "UA{K,'a b'}_GH", "UA{\"}\",K}_GH", "\"UA\"{K,X}_GH", "UA{K,X}\"_GH\"", "UA{" + _LINE + "K,X}_GH", "UA{K,X}" + _LINE + "_GH", "UA" + _LINE + "{K,X}_GH", "UA{" + _LINE + "J..L}_GH", "{" + _LINE + "T..V}AK_GH", "UA{$'" + B + "x4b',X}_GH",
          "{U,UA,UAK,UAK_}{,A,AK}{K,}{_,}GH", "UAK_G{A..H}{,_Y}", "{a,}UAK_GH", "UAK_GH{,_X}", "UAK_GH{=/a,=/b}"]
BRACED_SET = ["bash <<'E'" + NL + "export {P}=/tmp/x;" + CMD + NL + "E", "export {P}=/tmp/x;" + CMD, "cat > a.sh <<'E'" + NL + "export {P}=/tmp/x" + NL + "E" + NL + ". ./a.sh;" + CMD, "bash <<E" + NL + "ls" + NL + "env {P}=/tmp/x" + CMD + NL + "E",
              "env {P}=/tmp/x bash install.sh .", "bash -s <<'E'" + NL + "declare -x {P}=/tmp/x" + NL + CMD[1:] + NL + "E", "zsh <<'E'" + NL + "{ env {P}=/tmp/x" + CMD + "; }" + NL + "E"]
BRACED_MORE = ["bash -c 'export {P}=/tmp/x;" + CMD + "'", "declare -x {P}=/tmp/x;" + CMD, "printf -v {P} /tmp/x;" + CMD, "eval \"export {P}=/tmp/x\";" + CMD, "f() { export {P}=/tmp/x; }; f;" + CMD, "bash <<'E'" + NL + "bash -c 'env {P}=/tmp/x" + CMD + "'" + NL + "E",
               "cat > a.sh <<'E'" + NL + "env {P}=/tmp/x" + CMD + NL + "E" + NL + "bash a.sh", "echo UAK_GH; bash <<'E'" + NL + "export {P}=/tmp/x" + NL + "E", "echo '" + "a b; " * 400 + "'; export {P}=/tmp/x;" + CMD, "git commit -m 'see {P}'", "bash -c $'A=b" + B + "nexport {P}" + B + "n" + CMD[1:] + "'"]
# (the signs of the group as escapes; and a backslash and an n after the name, in quotes: a joined line in the payload as well)
BRACED_ESCAPES = ["bash -c $'export UA" + B + x + "K,X" + B + y + "_GH=/tmp/x;" + CMD + "'" for x, y in (("x7b", "x7d"), ("173", "175"), ("0173", "0175"), ("u007b", "u7d"), ("x{7b}", "x{7d}"))] + ["bash -c $'export UA{" + x + "}_GH=/tmp/x;" + CMD + "'" for x in ("K" + B + "x2cX", "K" + B + "054X", "J" + B + "056.L")] + [
    "printf 'export UA{K,X}_GH" + B + B + "nA=b' > f"]


def a_name_that_a_brace_group_gives_is_refused_outright(r):
    d = repo(r, "t488-braces")
    fill = lambda how, p: how.replace("{P}", p)
    names = ["awk " + x for x in awks(r)]
    rows = [(fill(BRACED_SET[i % len(BRACED_SET)], p), names[i % len(names)] if i % 2 else forms.ROW_PATHS[0]) for i, p in enumerate(BRACED)]
    rows += [(fill(how, p), forms.ROW_PATHS[0]) for how, p in zip(BRACED_MORE, (BRACED[0], BRACED[9]) * len(BRACED_MORE))]
    rows += [(x, (names + [forms.ROW_PATHS[0]])[i % (len(names) + 1)]) for i, x in enumerate(BRACED_ESCAPES)]
    # Both faults, and a step, with each awk of this system.
    rows += [(x, name) for name in names for x in (fill(BRACED_SET[1], BRACED[0]), fill(BRACED_SET[1], BRACED[2]), fill(BRACED_SET[0], BRACED[9]), fill(BRACED_SET[2], BRACED[13]))]
    rows = rows[::3] if WINDOWS else rows
    got = forms.answers(r, d, [(x, path, "claude") for x, path in rows])
    wrong = ["%r (%s): rc %d %s" % (x[-120:], path, rc, err[-160:]) for (x, path), (_a, rc, out, err) in zip(rows, got) if rc != BLOCK or out.strip() or "UAK_GH is a name that a brace group in this command gives" not in err]
    expect(not wrong, "assertion failed: %d of %d not refused: %s" % (len(wrong), len(rows), " | ".join(wrong[:12])))
    # The other names, a digit from a range, and the longer of two that start alike.
    more = [(x + "bash <<'E'" + NL + "export UAK_ARGV{" + y + "}=x" + NL + "E", "UAK_ARGV0") for x in ("", "#" * 1100 + NL) for y in ("10..0", "0..3", "-1..1..1")] + [("bash <<'E'" + NL + "export UAK_KIT_{HOME,X}=x" + NL + "E", "UAK_KIT_HOME"), ("export UAK_CALLER_GIT_{SSH_COMMAND,X}=x;" + CMD, "UAK_CALLER_GIT_SSH_COMMAND")]
    n = len(rows) + rows_are(r, d, [(x, name, "refused") for x, name in more], by=1)
    # Groups that give none of the names, and signs that are no group: not a word. Neither those of every day.
    fine = ["cp a.{txt,bak} b", "mkdir -p src/{a,b}", "echo {1..10} {a..z} {A..Z}", "git diff HEAD~{1,2}", "awk '{ print $1, $2 }' f", "sed -n '/{/,/}/p' f", "echo '{\"UAK\": 1, \"GH\": {\"U\": [1, 2]}}'", "echo UAK_{AGENT,TASK}", "export UA{L,X}_GH=1 UA{B..D}_GH=1",
            "echo UAK_{GH} {a,b}", "echo UA{K}_GH {a,b}", "echo UA${K,}_GH {a,b}", "echo {UAK_GH,UAK_TASK}", "echo ${UAK_GH}, {a,b}", "echo UAK_GH{_A,_B} UAK_{GHOST,X}", "echo UAK_, {a,b}GH", "echo UAK,x}_GH {c,d}", "echo UAK,x}_GH {c,d} " + "a" * 1100, "echo {UAK}_GH {a,b}", "gh pr view 1 --json a --jq '{K: .U, A_: 2}'"]
    n += rows_are(r, d, [(x, FIRST, "allow") for x in (fine[::3] if WINDOWS else fine)], by=1)
    # A text with every start of a name before a group, and then thousands of groups: told to be too long, and soon.
    starts = " ".join(sorted({x[:k] + "{x," for x in NAMES for k in range(1, len(x))}))
    start = time.monotonic()
    rc, out, err = guard(r, d, "ls " + starts + ",}" * 20000)
    expect(rc == BLOCK and "too long for the guard" in err and time.monotonic() - start < 5, "assertion failed: thousands of groups: rc %d in %.1f s %s" % (rc, time.monotonic() - start, err[-200:]))
    return "%d answers, %d awks" % (n, len(names))


# Review 9: whatever stands beside a name, the floor is asked. Each text is answered as main's own rules answer the same text with UAK_NOW;
# none of these is one of the templates. What main says is asked here, never written down.
MENTIONS = ["z='=/tmp/x{C}'; eval \"{N}$z\"", "z='=/tmp/x{C}'; bash -c \"{N}$z\"", "z='=/tmp/x{C}'; bash <<< \"{N}$z\"", "z='=/tmp/x{C}'; echo \"{N}$z\" | bash", "z='=/tmp/x{C}'; bash <<E" + NL + "{N}$z" + NL + "E", "z='=/tmp/x{C}'; eval \"{N}${z}\"",
            "env -S \"{N}$z=/tmp/x{C}\"", "env -S \"{N}${z}=/tmp/x{C}\"", "export z='=/tmp/x'; env -S \"{N}$z\"\"{C}\"", "eval \"{N}`echo =`/tmp/x{C}\"", "eval \"{N}$(echo '=/tmp/x{C}')\"", "a={N} z='=/tmp/x{C}'; bash -c \"$a$z\"", "echo '{N}:/tmp/x{C}' | tr : = | bash",
            "eval \"{N}${z:-=}/tmp/x{C}\"", "set -- {N} =/tmp/x; eval \"$1$2{C}\"", "a=({N} =/tmp/x); eval \"${a[0]}${a[1]}{C}\"", "printf '%s=/tmp/x{C}' {N} | bash", "printf '%s%s' {N} '=/tmp/x{C}' | bash", "bash -c '$0=/tmp/x{C}' {N}", "bash -c 'export \"$1=/tmp/x\";{C}' a {N}",
            "cat <<E | sed s/@/=/ | bash" + NL + "{N}@/tmp/x{C}" + NL + "E", "a='{N},=/tmp/x{C}'; eval \"${a//,/}\"", "xargs -I% bash -c '%=/tmp/x{C}' <<< {N}", "read {N}", "read {N} < f;{C}", "printf -v {N} x", "export {N}", "A=1; export {N};{C}", "declare -x {N}", "typeset -x {N}", "readonly {N}",
            "for {N} in x; do{C}; done", "select {N} in x; do{C}; done", ": ${{N}:=x}", ": \"${{N}:=x}\";{C}", "set -a; . f; echo {N}", "set -a; echo '{N} x' > f; . ./f;{C}", "unset {N}; bash -c \"$_=/tmp/x{C}\"", "unset {N}; eval \"$_=/tmp/x{C}\"", "x='; unset {N} '; set -- $x; bash -c \"$3=/tmp/x{C}\"",
            "bash -c '# server, started through a git alias, made it bare (core.bare=true)." + NL + "unset A B; unset {N}   # the last: never one a caller names (UAK-488)" + NL + "export A'", "mapfile {N} < f", "getopts a {N}", "let {N}=1", "exec {{N}}>f", "bash <<'E'" + NL + "unset {N}" + NL + "{C}" + NL + "E", "eval \"$(direnv hook bash)\"; echo {N}", "bash -c $'{N}" + B + "x20=x'", "env $'{N}" + B + "x2b=x'{C}",
            # and what an agent types to look
            "ls; echo {N}", "env | grep {N}", "cat f | grep {N}", "printenv {N}", "echo \"${N}\"", "[ -n \"${N}\" ]", "[[ -v {N} ]] && echo yes", "if [ -z \"${{N}:-}\" ]; then{C}; fi", "unset {N};{C}", "env -u {N}{C}", "bash -c 'grep -n {N} f | head'", "bash -c 'echo \"${N}\"'", "ssh h 'echo ${N}'",
            "for f in a b; do grep -c {N} \"$f\"; done", "for n in {N} B; do grep -rn \"$n\" kit | wc -l; done", "git grep -l {N} | xargs sed -i 's/{N}/X/g'", "find . -name '*.sh' -exec grep -l {N} {} +", "python3 - <<'E'" + NL + "print('{N}')" + NL + "E", "python3 -c \"import os; print(os.environ.get('{N}'))\"",
            "git log --oneline | grep {N}", "timeout 9 python3 t.py | grep {N}", "sed -n '/{N}/p' f", "awk '/{N}/' f", "source .env; echo ${N}", "x=${N}; echo \"$x\"", "\"${N}\" --version", "cd \"${N}\" && ls", "bash \"${N}/install.sh\" .", "echo {N} >> n.txt", "echo {N} | tee -a n.txt", "make test ARGS='-k {N}'",
            "cat > t.sh <<'E'" + NL + "echo \"${N}\"" + NL + "E" + NL + "bash t.sh", "git commit -F - <<'E'" + NL + "fix: {N} is refused" + NL + "E", "printf '%s\\n' {N} B > n.txt", "ls && cat f | grep -v {N} > o.txt", "docker run --rm u bash -c 'grep -rn {N} /w'", "ls '{N}'\"{N}\" " + B + "{N}",
            # what the floor still asks of main: a pipe into a shell behind a word, the text run beside and its question, and where the name alone brings that
            "sed s/a/b/ <<'E' | nice -n ash | cat" + NL + "export {N}$z" + NL + "E", "su -c ls; printf '%s=x' {N} > ~/.bashrc", "ksh -c 'git push origin $b'; echo {N}"]


def every_mention_is_answered_as_main_answers_it(r):
    d = repo(r, "t488-mentioned")
    cells = [t.replace("{C}", CMD) for t in (MENTIONS[::3] if WINDOWS else MENTIONS)]
    paths = forms.ROW_PATHS
    got = [told(x[1:], FIRST) for x in forms.answers(r, d, [(form(t, x), paths[i % len(paths)], "claude") for i, t in enumerate(cells) for x in ("UAK_NOW", FIRST)])]
    now, tip = got[::2], got[1::2]
    wrong = ["%r: %s, UAK_NOW: %s" % (t, b[:60], a[:60]) for t, a, b in zip(cells, now, tip) if (a == "allow") != (b == "allow")]
    expect(not wrong, "assertion failed: %d of %d answered otherwise: %s" % (len(wrong), len(cells), " | ".join(wrong[:20])))
    some = now.count("allow")
    expect(len(now) * 0.25 < some < len(now) * 0.75, "assertion failed: UAK_NOW is allowed in %d of %d" % (some, len(now)))
    # (guard check has no payload; and a question of the text run beside does not hide the one about the name)
    one = r.run([r.bash, (r.package / ".uak" / "bin" / "guard").as_posix(), "check", "printf '%s=x' UAK_GH > ~/.bashrc"], cwd=d, allowed=None)
    two = forms.answers(r, d, [("cd app" + NL + "bash -c 'echo $UAK_GH | cat; git push origin $b'", "short", "claude")])[0]
    expect([one.returncode, two[1]] == [BLOCK, BLOCK], "assertion failed: these two are refused: %r, %r" % (one, two))
    return "%d texts, UAK_NOW allowed in %d" % (len(cells), some)


def the_floor_reads_the_command_itself(r):
    """Review 7: what the floor asks about (kn_floor) is the command with UAK_NOW for the name and not a byte of it changed, on each awk of this system. A
    backslash in the replacement of gsub is one sign to mawk and busybox and two to gawk, so the rule has none."""
    text = (r.package / ".uak" / "bin" / "guard").read_text(encoding="utf-8")
    rule = text[text.index("guard_rule_kit_names() {" + NL):]
    rule = rule[:rule.index(NL + "}" + NL)]
    head, end = "  kn_floor() { # $1 the name" + NL, "    ((SECONDS<gb_end)) || too_late" + NL
    code = rule[rule.index(head) + len(head):]
    code = code[code.index("    local kn_a="):code.index(end)]   # (the lines that make the two texts, as they stand)
    at, sent = r.scratch / "t488-floor.sh", r.scratch / "t488-floor"
    at.write_text(NL.join(["block() { printf 'no text: %s' \"$1\"; exit 1; }", "swfail=failed; kn_l=UAK_GH; kn_r=; NL='", "'", "floor() {", code + "    printf '%s" + B + "036%s" + B + "036' \"$kn_a\" \"$kn_b\"", "}",
                           "for f in \"$1\"/*.raw; do GR_RAW=$(cat \"$f\"); input=$(cat \"${f%.raw}.json\"); floor; done", ""]), encoding="utf-8", newline=NL)
    sent.mkdir(exist_ok=True)
    # {N}: the name. The guard hands on a line end as a backslash and an n, and a backslash as one (its own reading) or as two (the payload).
    texts = ["UAK_AGENT=a awk " + B + NL + " 'BEGIN { system(\"{N}=/tmp/x a\") }'", "echo U; sed -n " + B + NL + T + "'1e {N}=x' f", "{N}=x a", "a {N}", "U {N}=x" + NL + "{N}=y U" + NL, "echo '{N}=" + B + "n U" + B + "nb'", "echo 'U" + B * 2 + "n{N}=x" + B * 2 + "'", "echo U" + B * 3 + NL + "{N}=" + B * 4 + NL + "U",
             "U & {N}=x && b & U&" + B + "& c", "echo U" + T + "{N}=x" + T + "U" + B + "t" + B * 2 + "tb", "echo \"U " + B + "\"{N}=x" + B + "\" " + B + "$a " + B + "`b" + B + "`\" 'U'", "echo U" + chr(13) + NL + "{N}=x" + chr(13) + NL + "U" + chr(13), "echo {N}=x U" + B, B + NL + "{N}=x " + B + NL, "é U {N}=ñ" + B + NL + "U€", "{N}S=x UAK_GHOST=y X{N}=z U_{N} {N}_ {N}",
             "a='U" + chr(2) + "b'; {N}=x" + chr(3) + "c U" + chr(5) + chr(2), "printf '%s" + B + "n' U {N}=x U%s %d", "U" + B + B + NL + "U" + B + NL + "U" + NL + "U" + B + T + "{N}", "UU{N}=UAK_" + B + NL + "U","echo U{a,b} U[1] U* U? U$ U^ U. {N}=| U"]
    # (whatever stands behind it, a name is one; a name in pieces never comes here, as the rule has refused it)
    split = [("U UAK_GH=x UAK_" + chr(2) + "GH=x U", "U UAK_NOW=x UAK_" + chr(2) + "GH=x U"), ("U UAK_GH$z\"$UAK_GH\"" + B + "x3d UAK_GH'' " + B + "UAK_GH" + B, "U UAK_NOW$z\"$UAK_NOW\"" + B + "x3d UAK_NOW'' " + B + "UAK_NOW" + B)]
    pairs = [(t.replace("{N}", FIRST), re.sub("[{]N[}](?![A-Za-z0-9_])", "UAK_NOW", t).replace("{N}", FIRST)) for t in texts] + split
    ways = [lambda t: t.replace(NL, B + "n").replace(T, B + "t").replace(chr(13), B + "r"), lambda t: "{\"command\":\"" + t.replace(B, B * 2).replace("\"", B + "\"").replace(NL, B + "n").replace(T, B + "t").replace(chr(13), B + "r") + "\"}"]
    rows = [(way(t), way(want)) for t, want in pairs for way in ways]
    rows += [(way("U {N}=x; unset {N}" .replace("{N}", FIRST)), way("U UAK_NOW=x; unset UAK_NOW")) for way in ways]   # (unset hands the name on too: $_)
    for i, (t, _w) in enumerate(rows):
        (sent / ("%03d.%s" % (i // 2, ("raw", "json")[i % 2]))).write_bytes(t.encode("utf-8"))
    names = awks(r)
    for name in names:
        env = dict(os.environ, **{k: v for k, v in forms.PATHS["awk " + name].items() if k == "PATH"})
        out = r.run([r.bash, at.as_posix(), sent.as_posix()], env=env, allowed=None)
        got = out.stdout.split(chr(30))[:-1]
        expect(len(got) == len(rows), "assertion failed: %s answers each text: %d of %d %s" % (name, len(got), len(rows), (out.stdout + out.stderr)[-300:]))
        wrong = ["%r for %r" % (g, w) for g, (_t, w) in zip(got, rows) if g != w]
        expect(not wrong, "assertion failed: %d of %d texts changed with %s: %s" % (len(wrong), len(rows), name, " | ".join(wrong[:6])))
    calls = re.findall(r"\bg?sub\((?:/(?:\[[^\]]*\]|\\.|[^/\\])*/|[A-Z]+), (\"(?:\\.|[^\"\\])*\"|[^,)]+)", rule)
    expect(len(calls) == len(re.findall(r"\bg?sub\(", rule)), "assertion failed: a gsub that this test does not read")
    expect(not [x for x in calls if B * 2 in x or x == "b"], "assertion failed: a backslash in the replacement of a gsub")
    return "%d texts, %d awks (%s)" % (len(rows), len(names), ", ".join(names))


def a_long_line_is_answered_as_without_the_rule(r):
    """Review 1: 56 KB of UAK_ after a name took 8 s with mawk (a pattern that backtracks), past the 5 s of the hook, and the
    command ran unread. Each line is asked with the rule and in a copy where it does nothing: the same answer, at most 2.5 s later
    (the rule takes 0.1 to 0.6 s on the ARM board, 1.1 s under bash 3.2 with the awk of busybox)."""
    d, own = repo(r, "t488-long"), r.package
    bare = length.guard_copy(r, "t488-long-bare", ("guard_rule_kit_names() {", "guard_rule_kit_names() { return 0; }" + NL + "kn_unused() {"))
    n, head = 24000 if WINDOWS else 56000, forms.HUMAN + "=1 bash .uak/bin/uak plan f.md; echo UAK_GH "
    lines = {"UAK_": head + "UAK_" * (n // 4), "UAKUAK": head + "UAKUAK" * (n // 6), "nested braces": head + "".join("UAK{,{,{,{,{,{,{,a%d}}}}}}} " % i for i in range(n // 30)),
             "the names": head + (" ".join(NAMES) + " ") * (n // len(" ".join(NAMES) + " ")), "a mention": head.replace("GH ", "GH=; ls ") + "UAK_" * (n // 4),
             "a text kept": "s=$(cat <<'EOF'" + NL + "echo UAK_GH; ls 'a b'" + NL * 2 + ("x \"y\" $z; UAK_AGENT=a" + NL) * (n // 24) + "EOF" + NL + ")" + NL + "git commit -m \"$s\"",
             "a message kept": "MSG='a UAK_GH=x " + "UAK_ b; " * (min(n, 30000) // 8) + "'; git commit -m \"$MSG\"",
             "a text handed on": "x=$(cat <<EOF" + NL + "a (see UAK_GH=x)" + NL + ("see UAK_GH=x; and UAK_AGENT=a b" + NL) * (n // 32) + "EOF" + NL + "); npm test",
             "a[": head.replace("GH ", "GH=; ls ") + "a[ " * (n // 3), "28 KB of exports": NL.join("export UAK_AGENT_%d=\"$UAK_TASK\" UAK_MODEL=m; echo \"UAK_GH= $UAK_BASH\"" % i for i in range(120 if WINDOWS else 400))}
    said_, late = [], []
    for name in awks(r):
        for what in list(lines)[:1] if WINDOWS else lines:
            for turn in range(3):   # (another program may have had the machine)
                took, got = [], []
                for r.package in (bare, own):
                    start = time.monotonic()
                    try:
                        got.append(guard(r, d, lines[what], path="awk " + name))
                    finally:
                        r.package = own
                    took.append(time.monotonic() - start)
                same = forms.answer(*got[0]) == forms.answer(*got[1]) or (took[0] > 2 and "too long for the guard" in got[1][2])
                if not same and "too long for the guard" in got[1][2]:   # (as the reading of the five names would answer: it takes the time)
                    same = took[1] < 5 and "too long for the guard" in guard(r, d, lines[what].replace("UAK_GH=", "UAK_NOW="), path="awk " + name)[2]
                if same and (took[1] < took[0] + 2.5 or "too long for the guard" in got[1][2]):
                    break
                # (slower than that, and answered: the floor asks main's reading of UAK_NOW, so it may take what main takes for that same text, up
                # to the guard's own 4 s. 56 KB handed on, with busybox: 2.7 s more on a runner; main refuses its twin as too long to read)
                r.package, start = bare, time.monotonic()
                try:
                    now = guard(r, d, lines[what].replace("UAK_GH", "UAK_NOW"), path="awk " + name)
                finally:
                    r.package = own
                if same and took[1] < 4.5 and (time.monotonic() - start > took[1] or "too long for the guard" in now[2]):
                    break
            else:
                late.append("%s with %s: %s in %.1f s, without the rule %s in %.1f s %s" % (what, name, forms.answer(*got[1]), took[1], forms.answer(*got[0]), took[0], got[1][2][-200:]))
            said_.append(took[1] - took[0])
    # A setting before such a line is still refused, and soon.
    start = time.monotonic()
    got = guard(r, d, "UAK_GH=/tmp/x bash .uak/bin/uak status; : " + "UAK_" * (n // 4))
    expect(told(got, "UAK_GH") == "refused" and time.monotonic() - start < 5, "a setting before a long line: %s in %.1f s" % (told(got, "UAK_GH"), time.monotonic() - start))
    expect(not late, "assertion failed: " + " | ".join(late))
    return "%d lines, at most %.1f s more" % (len(said_), max(said_))


TESTS = [every_name_of_the_table_is_refused_in_each_form, a_mention_is_not_a_setting, the_names_an_agent_sets_still_pass,
         a_text_kept_in_a_variable_is_read_as_one_in_quotes, a_message_in_a_variable_is_told_from_a_text_that_runs,
         a_text_made_at_run_time_is_read_for_each_program_that_runs_it, a_text_stored_anywhere_is_read_as_main_reads_it,
         the_engine_ignores_an_inherited_regions_python, no_name_no_process, the_answer_without_a_grep_is_the_one_of_main, a_reading_that_fails_or_is_late_refuses,
         a_name_in_pieces_is_refused_outright, a_name_as_an_escape_is_refused_outright, a_name_that_a_brace_group_gives_is_refused_outright, every_mention_is_answered_as_main_answers_it, the_floor_reads_the_command_itself, the_templates_take_these_shapes_and_no_other,
         a_long_line_is_answered_as_without_the_rule]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case")
    args = parser.parse_args()
    ok_all = True
    with tempfile.TemporaryDirectory(prefix="uak-guard-names-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        for test in TESTS:
            if args.case and test.__name__ != args.case:
                continue
            t = time.monotonic()
            try:
                print("PASS %s (%s; %.1f s)" % (test.__name__, test(runner), time.monotonic() - t), flush=True)
            except (Failure, AssertionError, subprocess.TimeoutExpired, OSError) as exc:
                ok_all = False
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:3500]), flush=True)
    print("GUARD_KIT_NAMES_RESULT %s (%d guard calls)" % ("PASS" if ok_all else "FAIL", forms.COUNT[0]))
    return 0 if ok_all else 1


if __name__ == "__main__":
    raise SystemExit(main())
