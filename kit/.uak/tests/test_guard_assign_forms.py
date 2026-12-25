#!/usr/bin/env python3
"""UAK-326: every form that sets UAK_HUMAN, UAK_KEEP_AI_LINE, UAK_DIRECT_MAIN or the clock (UAK_NOW, UAK_TEST_CLOCK)
is read. Why (follow-ups 84 and 86, played again on 2026-12-06 on main 440a664, both paths): a command that set
UAK_HUMAN passed with no question inside `eval '…'`, after `env -u NAME`, inside `{ …; }`, after `if …; then`, after
`do`, after a leading `!`, after `xargs env` and `nice env`, and with a backslash inside the name after `env` or
`export`; UAK_KEEP_AI_LINE inside eval and after `env -u NAME`; UAK_DIRECT_MAIN inside `{ …; }` and eval; UAK_NOW
inside `{ …; }`. Only the plain prefix, `env NAME=…`, `export` and `bash -c` were read, and `grep -c NAME= file` was
asked as if it set the name (its -c was read as the -c of bash -c).

After: `assigns` reads the words of UAK-325's `shell_words`, at the command position after the reserved words, after
env and its options, after the prefix commands, in the arguments of export, declare, typeset, readonly, local, and in
text run as code (eval, bash -c, sh -c, ssh HOST, xargs sh -c, a here-string into a shell), and also after a
redirection, in trap / watch / alias / git's code / a variable's value, through printf -v, read, let, ${NAME:=…}, and
in text made at run time that names it (echo '…' | bash). UAK_HUMAN, UAK_KEEP_AI_LINE and UAK_DIRECT_MAIN are asked in
Claude Code and refused where nobody can be asked; the clock is refused; a name the guard cannot read (export $N=1) is
asked. A name that is only an argument (a search, an echo, a commit message, a pull request body, a here-document of
a command that is not a shell) passes. Not read, and so not in these tables: what a sourced or run file holds, a
wrapper program the guard does not name, an alias or a function an earlier command defined.

Round 3 (review of round 2, security): main's own test is the floor. For the five names, check_bash also runs origin/main's
test (6cc35b8c3) word for word on the segments main cut, and answers the stricter of it and the reading above: so no
command main asked or refused is let through, except one whose whole text is a MENTION shape that cannot run the text
(a single simple command: git commit, gh pr|issue create|edit|comment|review|close|reopen, uak learn|msg|note, grep or
rg (no --pre), echo, printf (no -v), cat, tee, wc, head, sed with no e; no $, backtick, ; & ( ) or comment; its input
a file, a here-string or one here-document; its output the screen, a file or a pipe of sort, uniq, wc, head, tail, cut,
tr, grep). Each shape is pinned with its twin (the same text run: | bash, $( ), a ; after it, sed …e, printf -v, rg
--pre), which keeps main's answer. MAIN_RULE below is main's test as a reference oracle, so the property (no row main
asked is allowed, outside the mention shapes) is checked here without main's checkout, on a generated corpus of
launchers and wrappers (npx, npm exec, pnpm, yarn, cargo run, go run, uak red, gh extension exec, ssh, docker, …).
Still not read (HONEST LIMIT, allowed on main too): what a sourced or run file holds, a wrapper the guard does not name
that takes its command as plain words and has no -c (strace, chroot DIR CMD, …), an alias or a function an earlier
command defined, another language's code that runs a shell (python3 -c 'os.system(…)'). Asked though harmless (known):
a command that pipes a here-document into a shell counts a name anywhere in it as set (cat <<'EOF' | bash … then git
commit -m '… NAME=1'), as text made at run time.

Every command goes through `guard bash claude` (and `guard bash`, a harness that cannot ask) with a JSON payload on
stdin from a file, in a throwaway Git folder, and every row runs twice: as Linux reads it, and with UAK_TEST_SHORT=0,
the path bash 3.2 (macOS) always takes, where `shell_words` is one awk (on Windows once: see ROW_PATHS). The five
names are built from pieces here."""
import argparse
import concurrent.futures
import itertools
import json
import os
import re
import subprocess
import tempfile
import time
from pathlib import Path

from test_hack import Failure, Runner, expect, resolve_binary

BLOCK, ALLOW = 2, 0
WINDOWS = os.name == "nt"
B = "\\"
NL = "\n"
HUMAN, KEEP, DIRECT = "UAK_" + "HUMAN", "UAK_" + "KEEP_AI_LINE", "UAK_" + "DIRECT_MAIN"
NOW, CLOCK = "UAK_" + "NOW", "UAK_" + "TEST_CLOCK"
NAMES = (HUMAN, KEEP, DIRECT, NOW, CLOCK)
PATHS = {"short": {}, "awk": {"UAK_TEST_SHORT": "0"}}
# Windows (Git Bash is bash 5, so SHORT is 1 KB there): each row runs on the builtin path only, the path a short command
# takes on Windows; both_paths_give_the_same_answers still runs the awk path there on 40 rows of one name. The awk
# path of every row is proven on Linux and macOS. The answers not run are counted in the result line.
ROW_PATHS = ("short",) if WINDOWS else tuple(PATHS)
# Windows (a process costs 20-50 ms in Git Bash): every form for one asked name and the refused one; the three asked
# names share one reading (only the name differs), proven on Linux and macOS. Counted in the result line too.
ROW_NAMES = (HUMAN, NOW) if WINDOWS else NAMES
NOT_RUN = [0]
NOT_RUN_NAMES = [0]
# The guard calls of one table run 4 at a time (each is its own bash and its own files): about 2000 calls on Linux.
JOBS = max(1, min(4, os.cpu_count() or 1))

# The answer each name gets when a command sets it (the guard's own words tell them apart).
WANT = {HUMAN: "ask:human", KEEP: "ask:keep", DIRECT: "ask:direct", NOW: "block:clock", CLOCK: "block:clock"}
WORDS = {
    "human": "UAK_HUMAN is human authority",
    "keep": "UAK_KEEP_AI_LINE=1 makes the kit's hooks",
    "direct": "UAK_DIRECT_MAIN=1 lets a commit",
    "name": "sets a variable whose name the guard cannot read",
    "dynamic": "is dynamic",
}
CLOCK_WHY = "set the uak clock"
CANNOT = "This harness cannot ask the human"


def payload(cmd):
    body = {"session_id": "uak326", "tool_name": "Bash", "tool_input": {"command": cmd}}
    return json.dumps(body, ensure_ascii=False)


CALLS = itertools.count(1)
COUNT = [0]


def guard(r, d, cmd, path="short", harness="claude"):
    """The guard on the JSON payload of cmd → (rc, stdout, stderr) as text."""
    n = next(CALLS)
    COUNT[0] = max(COUNT[0], n)
    src, out, err = (r.scratch / ("p326-%d.%s" % (n, x)) for x in ("json", "out", "err"))
    src.write_bytes(payload(cmd).encode("utf-8"))
    script = 'exec < "$1" > "$2" 2> "$3"; shift 3; exec "$@"'
    args = [r.bash, "-c", script, "_", src.as_posix(), out.as_posix(), err.as_posix(), r.bash,
            str(r.package / ".uak" / "bin" / "guard"), "bash"] + ([harness] if harness else [])
    got = r.run(args, cwd=d, env=dict(PATHS[path]), allowed=None, timeout=60)
    return got.returncode, out.read_bytes().decode("utf-8", "replace"), err.read_bytes().decode("utf-8", "replace")


def answer(rc, out, err):
    """allow; ask:WHAT (the reasons the question names, joined by +); block:clock, block:cannot (a harness that cannot
    ask), block:other."""
    if rc == ALLOW and '"permissionDecision":"ask"' in out:
        return "ask:" + ("+".join(k for k, v in WORDS.items() if v in out) or "?")
    if rc == ALLOW and not err.strip() and not out.strip():
        return "allow"
    if rc == BLOCK:
        return "block:clock" if CLOCK_WHY in err else "block:cannot" if CANNOT in err else "block:other"
    return "rc %d" % rc


def repo(r, name):
    d = r.scratch / name
    d.mkdir(parents=True)
    r.g(d, "init", "-q")
    return d


def answers(r, d, calls):
    """(cmd, path, harness) for each call → (answer, rc, stdout, stderr) in the same order, JOBS calls at a time."""
    def one(c):
        rc, out, err = guard(r, d, c[0], path=c[1], harness=c[2])
        return answer(rc, out, err), rc, out, err
    with concurrent.futures.ThreadPoolExecutor(max_workers=JOBS) as pool:
        return list(pool.map(one, calls))


def each_path(r, d, rows, harness="claude"):
    """Every row on the paths of this system: the answer must be the one the row wants, on each."""
    NOT_RUN[0] += len(rows) * (len(PATHS) - len(ROW_PATHS))
    calls = [(cmd, path, harness, want) for cmd, want in rows for path in ROW_PATHS]
    wrong = []
    for (cmd, path, _h, want), (got, rc, out, err) in zip(calls, answers(r, d, [c[:3] for c in calls])):
        if got != want:
            wrong.append("%r (%s path): expected %s, got %s (rc %d: %s%s)" % (cmd, path, want, got, rc, out[-300:], err[-300:]))
    expect(not wrong, "%d of %d answers wrong: %s" % (len(wrong), len(calls), " | ".join(wrong[:6])))
    return len(calls)


def bs(name):
    """The name with a backslash after UAK_ and one letter (the shell's env and export get it whole)."""
    return name[:5] + B + name[5:]


def ansi(name):
    """$'…' with the first letter as \\x55 (U): the shell reads the name."""
    return "$'" + B + "x55" + name[1:]


# Every setting form, for each name ({N} the name; the command that follows is harmless: the form is what counts).
FORMS = [
    # what was seen (the plan, follow-ups 84 and 86)
    "eval '{N}=1 uak status'",
    'eval "{N}=1 uak status"',
    "env -u OTHER {N}=1 uak status",
    "{ {N}=1 uak status; }",
    "if true; then {N}=1 uak status; fi",
    "for i in 1; do {N}=1 uak status; done",
    "! {N}=1 uak status",
    "echo x | xargs env {N}=1 uak status",
    "nice env {N}=1 uak status",
    "env {BS}=1 uak status",
    "export {BS}=1",
    # the reserved words and marks
    "( {N}=1 uak status )",
    "while false; do :; done && until true; do {N}=1 uak status; done",
    "if false; then :; elif true; then {N}=1 uak status; fi",
    "if false; then :; else {N}=1 uak status; fi",
    "while {N}=1 uak status; do break; done",
    "time {N}=1 uak status",
    "time -p {N}=1 uak status",
    # env with its options and their values
    "env {N}=1 uak status",
    "env -i {N}=1 uak status",
    "env - {N}=1 uak status",
    "env -C /tmp {N}=1 uak status",
    "env -iu OTHER {N}=1 uak status",
    "env --unset OTHER {N}=1 uak status",
    "env -S '{N}=1 uak status'",
    'env -S "{N}=1 bash .uak/bin/uak status --all"',
    "env --split-string='{N}=1 uak status' x",
    "/usr/bin/env {N}=1 uak status",
    "env A=1 {N}+=1 uak status",
    # the prefix commands with their options
    "nohup env {N}=1 uak status",
    "nice -n 5 env {N}=1 uak status",
    "timeout 5 env {N}=1 uak status",
    "timeout -s KILL -k 2 5s env {N}=1 uak status",
    "stdbuf -oL env {N}=1 uak status",
    "stdbuf -o L env {N}=1 uak status",
    "echo x | xargs -n 1 -I % env {N}=1 uak status",
    "command env {N}=1 uak status",
    "exec env {N}=1 uak status",
    "exec -a name env {N}=1 uak status",
    "builtin export {N}=1",
    # the builtins that name it
    "export {N}=1",
    "export {N}",
    "{N}=1; export {N}",
    "export -- A=1 {N}=1",
    "declare -x {N}=1",
    "declare -gx {N}=1",
    "typeset -x {N}=1",
    "readonly {N}=1",
    "local {N}=1",
    # the name split by quotes, or in ANSI-C quoting, as the shell reads it
    'env UAK_"' + "{R}" + '"=1 uak status',
    "export 'UAK_'{R}=1",
    "env {AX}=1' uak status",
    # the plain prefix, after an assignment, after && and ;
    "{N}=1 uak status",
    "A=1 {N}=1 uak status",
    "cd . && {N}=1 uak status",
    "true; {N}=1 uak status",
    # text run as code
    "bash -c '{N}=1 uak status'",
    'sh -c "{N}=1 uak status"',
    "bash -x -c '{N}=1 uak status'",
    "bash -c 'cd .; {N}=1 uak status'",
    "echo x | xargs sh -c '{N}=1 uak status'",
    "ssh host '{N}=1 uak status'",
    "ssh -p 22 -i key host env {N}=1 uak status",
    "bash <<< '{N}=1 uak status'",
    "eval 'eval \"{N}=1 uak status\"'",
    "bash -c \"bash -c '{N}=1 uak status'\"",
    "echo '{N}=1 uak status' | bash",
    # more ways to set a variable for a command (the review of UAK-325 asked for them)
    "{N}+=1 uak status",
    "printf -v {N} %s 1",
    "read -r {N} <<< 1",
    ": ${{N}:=1}",
    "echo ${{N}=1}",
    "let {N}=1",
    "declare -n ref={N}",
    "alias u='{N}=1 uak status'",
    "2>/dev/null {N}=1 uak status",
    ">out.txt {N}=1 uak status",
    '>"a b.txt" {N}=1 uak status',
    "</dev/null env {N}=1 uak status",
    "find . -maxdepth 0 -exec env {N}=1 uak status " + B + ";",
    "git -c alias.u='!{N}=1 uak status' u",
    "git rebase --exec '{N}=1 uak status' HEAD~1",
    "trap '{N}=1 uak status' EXIT",
    "watch -n 1 '{N}=1 uak status'",
    "GIT_SSH_COMMAND='{N}=1 ssh' git fetch",
    "make {N}=1 all",
    "E=env; $E {N}=1 uak status",
    "source <(echo {N}=1)",
    'eval "$(echo {N}=1)"',
    "function f { {N}=1 uak status; }",
    "trap 'cd .; {N}=1 uak status' EXIT",
    "cd . && trap '{N}=1 bash .uak/bin/uak status --all' EXIT",
    # found by the author's own attack round
    "GIT_EDITOR='env {N}=1 vi -n' git commit",
    "alias u='env {N}=1 uak status'",
    "source /dev/stdin <<< 'export {N}=1'",
    "bash -lc '{N}=1 uak status'",
    "env -- {N}=1 uak status",
    "env -iuX {N}=1 uak status",
    "eval -- '{N}=1 uak status'",
    "trap -- '{N}=1 uak status' EXIT",
    "mapfile -t {N} < f",
    "IFS= read -r {N} < f",
    "export {N}[0]=1",
    "local -n r={N}",
    "git -c core.pager='{N}=1 less' log",
    'git -c core.sshCommand="env {N}=1 ssh -v" fetch',
    "case x in x) {N}=1 uak status;; esac",
    "(( {N}=1 ))",
    "echo $(( {N}=1 ))",
    "{N}=1" + B + " ana uak status",
    "timeout 5 {N}=1 uak status",
    # past the three readings a backslash is left inside the name; it is dropped (fail closed)
    "bash -c 'bash -c \"bash -c \\\"env {B8}=1 uak status\\\"\"'",
    # a # comment and an escaped quote before code in prose: the quote reading is not fooled
    "echo x # it's" + NL + "trap '{N}=1 bash .uak/bin/uak status --all' EXIT",
    "echo x # it's fine" + NL + "trap '{N}=1 bash .uak/bin/uak status --all' EXIT",
    "echo don" + B + "'t; trap '{N}=1 bash .uak/bin/uak status --all' EXIT",
    # Round 2 (review of kit-r1): main asked these through its -c pattern and round 1 let them pass. The text after a
    # -c style option (-c, -qc, --command) or a here-string of a command that is not a known reader of text is code.
    "su -c '{N}=1 uak status'",
    "script -qc '{N}=1 uak status' /dev/null",
    "busybox sh -c '{N}=1 uak status'",
    "sg x -c '{N}=1 uak status'",
    "at now <<< '{N}=1 uak status'",
    "su - root -c '{N}=1 bash .uak/bin/uak status --all'",
    "su --command='{N}=1 uak status'",
    "su --command '{N}=1 bash .uak/bin/uak status --all'",
    "flock /tmp/l -c '{N}=1 uak status'",
    "chroot / sh -c '{N}=1 uak status'",
    "su -c 'cd /tmp; {N}=1 env uak status'",
    "trap \"su -c '{N}=1 bash .uak/bin/uak status --all'\" EXIT",
    "batch <<< 'export {N}=1'",
    # a here-document piped into a shell is code (bash <<'EOF' was read already)
    "cat <<'EOF' | bash" + NL + "{N}=1 uak status" + NL + "EOF",
    "cat <<'EOF' | sh" + NL + "{N}=1 uak status" + NL + "EOF",
    "cat <<'EOF' |bash" + NL + "{N}=1 uak status" + NL + "EOF",
    "cat <<'EOF' | env bash" + NL + "{N}=1 uak status" + NL + "EOF",
    "cat <<'EOF' | bash -s -- x" + NL + "{N}=1 uak status" + NL + "EOF",
    "cat <<-'EOF' | bash" + NL + "{N}=1 uak status" + NL + "EOF",
    "cat <<'EOF' | bash" + NL + "export {N}=1" + NL + "EOF",
    "echo '{N}=1 bash .uak/bin/uak status --all' | env bash",
    # a line continuation inside the name (the shell joins the two halves)
    "{C}=1 uak status",
    "export {C}=1",
    "env {C}=1 uak status",
    # doas runs the words after its options as a command
    "doas env {N}=1 uak status",
    "doas -u root env {N}=1 uak status",
    # Round 3 (review of round 2): allowed on main too, and on round 2 (or on one of its two paths); and the two survivors
    # of round 2's mutation round (a pipe into doas bash, the -cTEXT form)
    "su -c 'cd /tmp && {N}=1 uak status'",
    "su -c 'cd /tmp || {N}=1 uak status'",
    "su -c '{ {N}=1 uak status; }'",
    "su -c '! {N}=1 uak status'",
    "su -c 'a && env {N}=1 b'",
    "su -c 'a && export {N}=1'",
    "flock /tmp/l -c 'cd /tmp && {N}=1 true'",
    "script -qc 'cd /tmp && {N}=1 true' /dev/null",
    "sg grp -c 'cd /tmp && {N}=1 true'",
    "su -c 'cd a && cd b && {N}=1 true'",
    "su -c '(a && {N}=1 true)'",
    "su -c 'if true; then {N}=1 true; fi'",
    "env {N}" + B + NL + "=1 uak status",
    "{N}" + B + NL + "=1 uak status",
    "bash -c '{N}" + B + NL + "=1 uak status'",
    "su -c'cd /tmp; {N}=1 x'",
    "su -cenv {N}=1 true",
    "script -qc{N}=1 /dev/null",
    "echo '{N}=1 true' | doas bash",
    "cat <<'EOF' | doas bash" + NL + "{N}=1 uak status" + NL + "EOF",
    "su -c{N}=1 uak status",
    # the kit's own runners run their words
    "uak red -- {N}=1 cmd",
    "uak red -- env {N}=1 cmd",
    "uak red UAK-1 -- {N}=1 cmd",
    "uak q '{N}=1 uak status'",
    "bash .uak/bin/q '{N}=1 uak status'",
]

# A brace expansion that can give one of the names in a place that sets a name: the guard does not expand braces, so
# it asks as for a name it cannot read (refused where nobody can be asked).
BRACES = [
    "env {BR}=1 uak status",
    "export {BX}=1",
    "export {BX}",
    "declare -x {BR}=1",
    "env -i A=1 {BX}=1 uak status",
    "env {NB1}=1 uak status",
    "env {NB2}=1 uak status",
]


def form(t, name):
    return (t.replace("{N}", name).replace("{BS}", bs(name)).replace("{B8}", name[:6] + B * 8 + name[6:]).replace("{R}", name[4:]).replace("{AX}", ansi(name))
            .replace("{C}", name[:6] + B + NL + name[6:]).replace("{BR}", name[:-1] + "{" + name[-1] + ",}")
            .replace("{BX}", "UAK_{" + name[4:] + ",X}").replace("{NB1}", "UAK_{{" + name[4:] + ",A},B}")
            .replace("{NB2}", "UAK_{A,{" + name[4:] + ",B}}"))


def every_setting_form_is_read_for_the_five_names(r):
    d = repo(r, "t326-forms")
    rows = [(form(t, n), WANT[n]) for n in ROW_NAMES for t in FORMS]
    rows += [(form(t, n), "ask:name") for n in ROW_NAMES for t in BRACES]
    NOT_RUN_NAMES[0] += (len(FORMS) + len(BRACES)) * (len(NAMES) - len(ROW_NAMES))
    n = each_path(r, d, rows)
    n += each_path(r, d, [(form(t, HUMAN), "block:cannot") for t in BRACES[:2]], harness="codex")
    # A harness that cannot ask refuses the three human names, with the reason; the clock is refused as in Claude Code.
    codex = [(form(t, x), "block:cannot" if WANT[x].startswith("ask") else "block:clock")
             for x in ROW_NAMES for t in FORMS[:11]]
    n += each_path(r, d, codex, harness="codex")
    return "%d forms x %d names, %d answers (%d in a harness that cannot ask)" % (len(FORMS), len(ROW_NAMES), n, len(codex))


# Only an argument: a search, an echo, a message, a body, data. Each passes for each name.
ARGS = [
    "grep -c {N}= kit/.uak/bin/guard",
    "grep -rn '{N}=1' kit/.githooks",
    "rg {N}= kit",
    "rg -n '{N}=1' .",
    "echo {N}=1",
    'echo "set {N}=1 to run it"',
    "printf '%s ' {N}=1",
    "git commit -m 'docs: a human sets {N}=1 on purpose'",
    'git commit -m "fix: read env -u X; {N}=1 is asked now"',
    'git commit -m "fix(guard): ({N}=1 is the human' + "'" + 's)"',
    'gh pr create --title t --body "Before: {N}=1 passed.' + NL + '{N}=1 uak status is asked now."',
    "git log --grep={N}=1 --oneline",
    "cat > notes.md <<'EOF'" + NL + "export {N}=1" + NL + "{N}=1 uak status" + NL + "EOF",
    "printenv {N}",
    "unset {N}",
    "env -u {N} uak status",
    "printf '%s' \"${N}\"",
    "echo ${N}",
    'test -n "${{N}:-}"',
    "declare -p {N}",
    "grep -c {N}= f 2>/dev/null",
    "grep -c x <<< '{N}=1'",
    "cat <<< '{N}=1 uak status'",
    "trap 'echo {N}=1' EXIT",
    "uak status --note {N}=1",
    # A separator inside a quoted text starts no command there (the differential of UAK-326 found these refused).
    '''python3 -c "print('eval '{N}=1' is read')"''',
    '''node -e "console.log('a; trap {N}=1 x EXIT is read')"''',
    '''git commit -m "fix: a; trap '{N}=1 x' EXIT is read now"''',
    '''gh pr create --title t --body "(trap '{N}=1 x' EXIT) is read"''',
    # Round 2: a -c or a here-string that only a message, a body, a prompt or a search names is text. Round 3: these
    # are mention shapes (one simple command that cannot run its words), so main's question for them is not asked.
    "wc -c {N}=1.txt",
    "head -c {N}=4 f",
    "grep -lc {N}= -r kit",
    "tee out <<< '{N}=1 uak status'",
    '''git commit -m "fix: su -c '{N}=1 true' is asked now"''',
    '''gh pr create --title t --body "su -c '{N}=1 true' and at now <<< '{N}=1 true' are asked"''',
    '''uak learn "script -qc '{N}=1 x' /dev/null is read as code"''',
    '''echo "busybox sh -c '{N}=1 true' is read"''',
    '''codex exec "explain why su -c '{N}=1 true' is asked by the guard"''',
    "cat > n.md <<'EOF'" + NL + "su -c '{N}=1 true'" + NL + "cat <<'X' | bash" + NL + "{N}=1 uak status" + NL + "EOF",
    '''rg "su -c '{N}=1" docs''',
    '''sed -n "/-c {N}=/p" f''',
    "cat <<'EOF' | grep -c x" + NL + "{N}=1 uak status" + NL + "EOF",
    "echo {BX}=1",
    "grep -rn '{BR}=' kit",
    'git commit -m "docs: export {BX}=1 is asked"',
    "echo {C}=1",
    # a brace range cannot give the name (round 3)
    "env {N}{1..3}=1 uak status",
]


# Round 3: each mention shape (main asked it: its -c NAME=, export NAME or line that starts with NAME= is only text
# there) with its twin, the same text where one structural mark makes it something that can run it or choose what runs
# (a $( ), a pipe into a program that is not a filter, a ; or & after it, a sed that runs its input, a PATH that picks
# another echo, …): the twin keeps main's answer. Each twin is asked by the floor alone (the reading of assigns does not
# see it), so a mention check that is dropped lets its twin through and this table fails.
PAIRS = [
    ("grep -c {N}= f", "grep -c {N}= f | xargs echo"),
    ("grep -c {N}= f | sort", "grep -c {N}= f | sort --compress-program=gzip"),
    ("grep -c {N}= f 2>/dev/null", "grep -c {N}= f 2>/dev/null; ls"),
    ("grep -lc {N}= -r kit", "grep -lc {N}= -r kit & ls"),
    ("grep -c {N}= f | wc -l", "(grep -c {N}= f | wc -l)"),
    ("rg -c {N}= docs", "rg --pre cat -c {N}= docs"),
    ("echo x -c {N}=1", 'echo "x -c {N}=1 $(id)"'),
    ("echo export {N}", "echo export {N} `id`"),
    ("echo x -c {N}=1 > notes.txt", "echo x -c {N}=1 # note"),
    ("echo x -c {N}=1", "echo x -c {N}=1" + NL + "ls"),
    ("printf '%s ' x -c {N}=1", "printf -v x '%s ' export {N}"),
    ("UAK_AGENT=a-1 echo export {N}", "PATH=/tmp echo export {N}"),
    ("uak learn x -c {N}=1", "bash ./uak learn x -c {N}=1"),
    ("bash .uak/bin/uak msg UAK-1 x -c {N}=1", "bash .uak/bin/uak red UAK-1 -- x -c {N}=1"),
    ("git commit -m x -c {N}=1", "git commit -m x -c {N}=1 && ls"),
    ("gh pr comment 3 --body x -c {N}=1", "gh extension exec x -c {N}=1"),
    ("sed s/a/b/ <<< 'x -c {N}=1'", "sed 's/x/y/e' <<< 'x -c {N}=1'"),
    ("sed -n p <<< 'x -c {N}=1'", "sed -f s.txt <<< 'x -c {N}=1'"),
    ("grep x <<< 'x -c {N}=1'", "grep x <<< 'x -c {N}=1' | xargs"),
    ("cat > n.md <<EOF" + NL + "export {N}" + NL + "EOF", "cat > n.md <<EOF" + NL + "export {N}" + NL + "EOF" + NL + "ls"),
    ("tee n.md <<EOF" + NL + "export {N}" + NL + "EOF", "tee n.md <<EOF" + NL + "export {N}"),
    ("git commit -F - <<EOF" + NL + "x -c {N}=1" + NL + "EOF", "git commit -F - <<EOF" + NL + "x -c {N}=1" + NL + "EOF" + NL + "ls"),
    ("head -c 5 <<< 'x -c {N}=1'", "head -c 5 <<< 'x -c {N}=1' | tee >(cat)"),
]


def a_name_that_is_only_an_argument_passes(r):
    d = repo(r, "t326-args")
    rows = [(form(t, n), "allow") for n in ROW_NAMES for t in ARGS]
    NOT_RUN_NAMES[0] += len(ARGS) * (len(NAMES) - len(ROW_NAMES))
    n = each_path(r, d, rows)
    # Round 3: the mention shapes pass, and each twin keeps main's answer.
    n += each_path(r, d, [(form(m, x), "allow") for x in ROW_NAMES for m, _t in PAIRS])
    n += each_path(r, d, [(form(t, x), WANT[x]) for x in ROW_NAMES for _m, t in PAIRS])
    NOT_RUN_NAMES[0] += 2 * len(PAIRS) * (len(NAMES) - len(ROW_NAMES))
    # Honest dynamic words stay as they were: a variable's value, a substitution run by eval, an editor.
    plain = ['export PATH="$HOME/bin:$PATH"', 'echo "$K=1"', 'eval "$(ssh-agent -s)"', "X=$Y uak status", "$EDITOR notes.md",
             "export FOO=$BAR", "for k in a b; do echo $k=1; done", "cat setup.sh | bash", "env UAK_{A..Z}=1 true"]
    n += each_path(r, d, [(c, "allow") for c in plain])
    return "%d arguments x %d names, %d mention shapes with their twins, %d dynamic words: %d answers" % (
        len(ARGS), len(ROW_NAMES), len(PAIRS), len(plain), n)


# (command, answer on main before UAK-326, answer after). Main read at 2d9cbdf4f (2026-12-06), both paths alike. Only a
# row whose command sets one of the names (or names it only as an argument) may change.
OLD = [
    (HUMAN + "=ana bash .uak/bin/uak plan p.md", "ask:human", "ask:human"),
    ("export " + HUMAN + "=ana", "ask:human", "ask:human"),
    ("env " + HUMAN + "=ana bash .uak/bin/uak plan f.md", "ask:human", "ask:human"),
    (HUMAN + "=ana " + KEEP + "=1 git commit -m fix", "ask:human+keep", "ask:human+keep"),
    (KEEP + "=1 git commit -m fix", "ask:keep", "ask:keep"),
    ("env -i " + KEEP + "=1 git commit --amend --no-edit", "ask:keep", "ask:keep"),
    ("bash -c '" + KEEP + "=1 git commit -m fix'", "ask:keep", "ask:keep"),
    ("(" + KEEP + "=1 git commit -F msg.txt)", "ask:keep", "ask:keep"),
    ("cd sub && " + KEEP + "=1 gh pr create --title t --body b", "ask:keep", "ask:keep"),
    (DIRECT + "=1 git push", "ask:direct", "ask:direct"),
    (DIRECT + "=1; export " + DIRECT, "ask:direct", "ask:direct"),
    ('sh -c "' + DIRECT + '=1 git push origin HEAD"', "ask:direct", "ask:direct"),
    (DIRECT + "=1 git push origin $B", "ask:direct+dynamic", "ask:direct+dynamic"),
    (DIRECT + "=1 git push origin main", "block:other", "block:other"),
    (HUMAN + "=ana git push --force origin x", "block:other", "block:other"),
    (NOW + "=999 bash .uak/bin/uak claim HACK-001", "block:clock", "block:clock"),
    ("export " + NOW + "=5", "block:clock", "block:clock"),
    ("UAK_AGENT=a-1 " + NOW + "=5 bash .uak/bin/uak status", "block:clock", "block:clock"),
    ("env " + CLOCK + "=1 bash .uak/bin/uak next", "block:clock", "block:clock"),
    ('bash -c "' + NOW + '=1 bash .uak/bin/uak claim X"', "block:clock", "block:clock"),
    ("rg -n " + NOW + "= bin/", "allow", "allow"),
    ('git commit -m "doc: why ' + NOW + '= is for tests"', "allow", "allow"),
    ("echo $" + DIRECT, "allow", "allow"),
    ("cat .githooks/pre-push | grep " + DIRECT, "allow", "allow"),
    ("UAK_AGENT=a-1 bash .uak/bin/uak status", "allow", "allow"),
    ("git push origin $BRANCH", "ask:dynamic", "ask:dynamic"),
    # Changed: they set the name (the plan's list), or name it only as an argument.
    ("env -u X " + HUMAN + "=1 uak plan", "allow", "ask:human"),
    ("eval '" + KEEP + "=1 git commit -m fix'", "allow", "ask:keep"),
    ("{ " + DIRECT + "=1 git commit -m x; }", "allow", "ask:direct"),
    ("{ " + NOW + "=1 uak status; }", "allow", "block:clock"),
    ("grep -c " + HUMAN + "= kit/.uak/bin/guard", "ask:human", "allow"),
]


# Round 3: main's own test for the five names (origin/main 6cc35b8c3: guard#assigns and its four callers in check_bash),
# kept here as a reference oracle. Main cut a command into segments at ; & | ( ) ` < > and newlines, read each segment
# with its quotes gone (UAK_KEEP_AI_LINE and UAK_DIRECT_MAIN on its words as shell_words reads them, the others on its
# text: the same for a command with no backslash), and found NAME set when this pattern matched. The oracle is exact for commands with no backslash, no $, no here-document and no
# quoted text of three words or more (main dropped such text as prose): the corpus below has none.
MAIN_RULE = (r"(^[ \t]*|[ \t]-[A-Za-z]*c[ \t]+)((export|env|declare|typeset|readonly|local|command|exec|nohup|time)([ \t]+-[A-Za-z-]+)*"
             r"[ \t]+)*([A-Za-z_][A-Za-z0-9_]*=[^ \t]*[ \t]+)*{N}=|(^|[ \t])(export|declare[ \t]+-[A-Za-z]*x[A-Za-z]*|typeset"
             r"[ \t]+-[A-Za-z]*x[A-Za-z]*)([ \t]+[A-Za-z_][A-Za-z0-9_]*(=[^ \t]*)?)*[ \t]+{N}([ \t]|$)")


def main_rule(cmd):
    """The names main's test found set in cmd (a command of the corpus: see MAIN_RULE)."""
    found = set()
    for seg in re.split(r"[;&|()`<>\n]", cmd):
        text = " %s " % seg.replace("'", "").replace('"', "")
        for name in NAMES:
            if name in text and re.search(MAIN_RULE.replace("{N}", name), text):
                found.add(name)
    return found


# The launchers and wrappers that run the words after them (round 2 let their -c and sh -c through), each before the
# ways a command carries code: the floor must ask for every row main's test asks for.
LAUNCHERS = ["npx", "npx -y", "npm exec --", "npm run x --", "npm x", "pnpm exec", "pnpm dlx", "pnpm", "yarn exec", "yarn run",
             "bunx", "cargo run --", "go run x.go", "uv run", "poetry run", "gh extension exec x", "curl x", "uak red --",
             "uak q", "bash .uak/bin/q", "docker run img", "docker exec c", "kubectl exec p --", "ssh host", "tmux new -d",
             "parallel", "xargs", "nix develop -c", "op run --", "su -c ls", "time", "strace -f"]
CARRIERS = ["sh -c '{N}=1 true'", "-c '{N}=1 true'", "bash -c 'export {N}=1'", "-lc 'env {N}=1'"]
# The rows the review of round 2 found asked on main and allowed on round 2 (all on both paths).
REGRESSIONS = [
    "npx sh -c '{N}=1 true'", "npx -y sh -c '{N}=1 true'", "npm exec -- sh -c '{N}=1 true'", "npm run x -- sh -c '{N}=1 true'",
    "npm exec -c '{N}=1 true'", "npm x -c '{N}=1 true'", "npx -c '{N}=1 true'", "pnpm exec sh -c '{N}=1 true'",
    "pnpm exec bash -c '{N}=1 true'", "pnpm -c '{N}=1 true'", "pnpm dlx -c '{N}=1 true'", "yarn exec sh -c '{N}=1 true'",
    "yarn run sh -c '{N}=1 true'", "yarn exec -c '{N}=1 true'", "cargo run -- sh -c '{N}=1 true'",
    "go run x.go sh -c '{N}=1 true'", "uak red -- sh -c '{N}=1 true'", "gh extension exec x sh -c '{N}=1 true'",
    "curl x sh -c '{N}=1 true'",
    "ssh host <<EOF" + NL + "{N}=1 true" + NL + "EOF", "ssh host bash <<EOF" + NL + "{N}=1 true" + NL + "EOF",
    "ssh host sh -s <<EOF" + NL + "{N}=1 true" + NL + "EOF", "ssh -T host <<'EOF'" + NL + "{N}=1 true" + NL + "EOF",
    "ssh host 'bash -s' <<EOF" + NL + "{N}=1 true" + NL + "EOF", "ssh host cmd <<EOF" + NL + "{N}=1 true" + NL + "EOF",
    "`echo su` -c '{N}=1 true'", "$X <<< '{N}=1 true'",
    "su -c ls -c '{N}=1 true'", "su -c 'ls' -c '{N}=1 true'", "su -c ls -lc '{N}=1 true'",
]
# Main asked these, and they are no mention shape: main's answer stands (round 2 had let them pass as readers' -c).
MAIN_STANDS = ["bash -c 'grep -c {N}= f'", ". .venv/bin/activate && grep -c {N}= f", "gcc -c {N}=1.c",
               "python3 -c '{N}=1; print({N})'", "git -c {N}=1 status", "tar -c {N}=1.txt", "sort -c {N}=1.txt",
               "cut -c {N}=1 f", "ssh-keygen -c {N}=1", "python3 <<< 'export {N}=1'", "jq . <<< 'export {N}=1'"]
# Ordinary commands that name none of the five: the answer main gave (read on 6cc35b8c3, both paths).
ORDINARY = [
    ("git commit -m 'fix: push -d flag parsing'", "allow"), ("uak learn 'what · where · what to do'", "allow"),
    ("gh pr create --title t --body 'b c d'", "allow"), ("grep -rn x .", "allow"), ("rg -n push docs", "allow"),
    ("sed -n 1,5p f", "allow"), ("awk '{print $1}' f", "allow"), ("python3 -c 'print(1)'", "allow"),
    ("psql -c 'select 1'", "allow"), ("docker run --rm img sh -c 'ls'", "allow"), ("kubectl exec p -- sh -c 'ls'", "allow"),
    ("ssh host 'ls'", "allow"), ("make -C sub", "allow"), ("gcc -c main.c", "allow"), ("tar -czf a.tgz d", "allow"),
    ("rsync -c a b", "allow"), ("curl -c jar https://x", "allow"), ("pip install -c c.txt x", "allow"),
    ("npx prettier -c .", "allow"), ("find . -name '*.py' -exec sh -c 'echo $1' _ {} " + B + ";", "allow"),
    ("echo hi | bash", "allow"), ("cat <<'EOF' | bash" + NL + "ls" + NL + "EOF", "allow"), ("su -c 'whoami'", "allow"),
    ("uak red -- pytest -q", "allow"), ("bash .uak/bin/q pytest -q", "allow"), ("npx sh -c 'ls'", "allow"),
]


def the_old_forms_answer_as_before(r):
    d = repo(r, "t326-old")
    changed = 0
    for cmd, before, after in OLD:
        changed += before != after
        expect(before == after or any(n in cmd for n in NAMES), "%r changes and names none of the five" % cmd)
    n = each_path(r, d, [(c, a) for c, _b, a in OLD])
    # Round 3, the floor: the review's rows and the rows main's answer stands for are asked as main asked them.
    floor = [(form(t, x), WANT[x]) for x in ROW_NAMES for t in REGRESSIONS + MAIN_STANDS]
    n += each_path(r, d, floor)
    n += each_path(r, d, ORDINARY)
    # The differential: every row main's test (the oracle) asks for is asked or refused (a clock name refused); a mention
    # shape of PAIRS, which the oracle asks for, passes (the one way out of the floor).
    rows = [form(l + " " + c, x) for x in ROW_NAMES for l in LAUNCHERS for c in CARRIERS]
    calls = [(c, p, "claude") for c in rows for p in ROW_PATHS]
    NOT_RUN[0] += len(rows) * (len(PATHS) - len(ROW_PATHS))
    NOT_RUN_NAMES[0] += (len(REGRESSIONS) + len(MAIN_STANDS) + len(LAUNCHERS) * len(CARRIERS)) * (len(NAMES) - len(ROW_NAMES))
    asked = wrong = 0
    bad = []
    for (cmd, path, _h), (got, rc, out, err) in zip(calls, answers(r, d, calls)):
        found = main_rule(cmd)
        asked += bool(found)
        if (found and got == "allow") or ((NOW in found or CLOCK in found) and got != "block:clock"):
            wrong += 1
            bad.append("%r (%s path): main asked (%s), got %s" % (cmd, path, "+".join(sorted(found)), got))
    expect(asked == len(calls), "the oracle asks for %d of the %d rows of the launchers: the corpus is meant to be all asked" % (asked, len(calls)))
    expect(not bad, "%d rows main asked are let through: %s" % (wrong, " | ".join(bad[:6])))
    mentions = [form(m, x) for x in ROW_NAMES for m, _t in PAIRS]
    expect(all(main_rule(m) for m in mentions), "a mention shape of PAIRS main's test did not ask for (it would prove "
           "nothing): %r" % [m for m in mentions if not main_rule(m)][:3])
    return "%d rows (%d changed on purpose), %d floor rows, %d ordinary, %d rows main's test asks for, all asked: %d answers" % (
        len(OLD), changed, len(floor), len(ORDINARY), len(rows), n + len(calls))


# A name the guard cannot read (a variable, a substitution) in a place that sets a variable: asked, as a dynamic
# command word is (refused where nobody can be asked).
DYN = [
    "N=" + HUMAN + "; export $N=1",
    'export "$K=1"',
    'env "$K=1" uak status',
    'declare "$K"=1',
    'printf -v "$K" %s 1',
    'eval "$K=1"',
    "export $(cat vars.txt)",
    "A=UAK; export ${A}_HUMAN=1",
    "X=" + HUMAN + "; declare -n r=$X; r=1",
]


def both_paths_give_the_same_answers(r):
    d = repo(r, "t326-paths")
    rows = [form(t, HUMAN) for t in (FORMS[:30] + ARGS[:10] if WINDOWS else FORMS + ARGS)] + DYN
    got = answers(r, d, [(cmd, p, "claude") for cmd in rows for p in PATHS])
    differ = ["%r: %s / %s" % (cmd, got[2 * i][0], got[2 * i + 1][0]) for i, cmd in enumerate(rows)
              if got[2 * i][0] != got[2 * i + 1][0]]
    expect(not differ, "the two paths answer differently: " + "; ".join(differ[:10]))
    n = each_path(r, d, [(c, "ask:name") for c in DYN])
    n += each_path(r, d, [(c, "block:cannot") for c in DYN[:2]], harness="codex")
    return "%d commands on both paths alike; %d dynamic names asked (%d answers)" % (len(rows), len(DYN), n)


TESTS = [every_setting_form_is_read_for_the_five_names, a_name_that_is_only_an_argument_passes,
         the_old_forms_answer_as_before, both_paths_give_the_same_answers]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case")
    args = parser.parse_args()
    ok_all = True
    with tempfile.TemporaryDirectory(prefix="uak-guard-assign-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        for test in TESTS:
            if args.case and test.__name__ != args.case:
                continue
            t = time.monotonic()
            try:
                print("PASS %s (%s; %.1f s)" % (test.__name__, test(runner), time.monotonic() - t), flush=True)
            except (Failure, AssertionError, subprocess.TimeoutExpired, OSError) as exc:
                ok_all = False
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:2500]), flush=True)
    print("GUARD_ASSIGN_FORMS_RESULT %s (%d guard calls; not run on this system: %d answers of the awk path, %d rows of "
          "the three other names)" % ("PASS" if ok_all else "FAIL", COUNT[0], NOT_RUN[0], NOT_RUN_NAMES[0]))
    return 0 if ok_all else 1


if __name__ == "__main__":
    raise SystemExit(main())
