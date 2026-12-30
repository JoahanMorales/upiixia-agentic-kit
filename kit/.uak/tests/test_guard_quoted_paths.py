#!/usr/bin/env python3
"""UAK-475: a quoted path with two blanks or more is read by the guard's rules for .env and for /proc/PID/environ. Why
(follow-up 72, seen 2026-12-21 and again on main 78c3b8daf): the guard drops a quoted text of three words or more as
prose, so `cat "my dir/.env"` was refused and `cat "my dir x/.env"` was allowed.
Only those two rules read the kept text (review of round 1: a kept word ended the match of other rules, so that
`pkill "a b c/.env" -f` passed); a_kept_text_changes_no_other_rule holds it for each of them.

Now strip_prose, and its copy in guard_rule_environment_dump (prose), keep such a text as one word when it has the shape
of a path and names what those two rules read. Its blanks and separators become the character U+2420 (three bytes): a
control character would not do, because shell_words makes those blanks when the segment holds a backslash.

Every command is only shown to the guard on stdin as a JSON payload, never run. The guard runs with the awk of this
machine and with each other awk it has (mawk, gawk, original-awk, busybox), and with a bash 3.2 where UAK_BASH32 names
one; the names that ran are in the result line. Refused pairs are built from pieces."""
import argparse
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from test_hack import Failure, Runner, expect, resolve_binary

WINDOWS = os.name == "nt"
NL, B, Q, D, T = "\n", "\\", "'", '"', "\t"
Z, QB, QE = "\u2420", "\u2402", "\u2403"
PATHS = {"short": {}, "awk": {"UAK_TEST_SHORT": "0"}}
ROW_PATHS = ("short",) if WINDOWS else tuple(PATHS)
ENV = ".env holds secrets and never enters context. Read .env.example or ask which variable exists."
PROC = "this command reads /proc/PID/environ, the environment a process was started with"
FORCE, HARD, GITPUSH = "--for" + "ce", "--ha" + "rd", "git pu" + "sh"
COUNT = [0]

# strip_prose as it was on main: what every span that is not kept must still give, and cost.
BEFORE = r'''strip_prose() {
  awk 'BEGIN { q = sprintf("%c", 39); re = "\"[^\"]*\"|" q "[^" q "]*" q }
  {
    s = $0; out = ""
    while (match(s, re)) {
      t = substr(s, RSTART, RLENGTH); n = split(t, w, /[[:space:]]+/)
      sub_ = (substr(t, 1, 1) == "\"" && (index(t, "$(") || index(t, "`")))
      out = out substr(s, 1, RSTART - 1) (n >= 3 && !sub_ ? "\"\"" : t); s = substr(s, RSTART + RLENGTH)
    }
    print out s }' <<< "$1"
}
'''

ENV_ROWS = [
    'cat "my dir x/.env"', "cat 'my dir x/.env'", 'cat "a b c/.env" | head', 'head -n 3 "./my docs and notes/.env.local"',
    'cat < "a b c/.env"', 'cd x && cat "~/a b c/.env"', 'cat "a (b) c/.env"', 'cat "a b;c d/.env"', 'cat "a #2 b/.env"',
    'cat "a: b c/.env"', 'cat "it' + Q + 's my dir/.env"', "cat 'my " + D + "big" + D + " dir/.env'", 'cat "C:/my docs x' + B + 'new/.env"',
    'cat "my ' + B + '"big' + B + '" dir/.env"', 'cat "a\tb c/.env"', 'cat "a b c/.env" x' + B + ' y', 'source "a b c/.env"',
    'cat "$HOME/my dir x/.env"', 'git show "HEAD:my dir x/.env" | cat "a b c/.env"', 'cat "' + "d/" * 2000 + 'a b c/.env"',
]
PROC_ROWS = [
    'cd "/tmp/a b c/../../proc/self"; cat environ', "cd '/proc/self/a b c/..'; cat environ",
    'cat "/tmp/a b c/../../pr*c/self/environ"', 'cat "/tmp/a b c/../../pr?c/self/env*"',
    'cd "/tmp/a b c/../../proc/self" 2>/dev/null; cat environ',          # the reader without redirections, and
    'cat <<EOF > f; cd "/tmp/a b c/../../proc/self"; cat environ' + NL + "x" + NL + "EOF",   # its awk, which cuts by length
    'cd "/tmp/a b c/../../proc/self"; cat environ > "\u00e1 b"', 'cd "/tmp/a b c/../../proc/self"; cat environ x' + B + " y",
]
# Refused before this task, and still: the answers of main are the floor.
FLOOR = [
    ('cat "my dir/.env"', ENV), ('d="a b"; cat "$d c/.env"', ENV), ('cat "a/b #c .env" .env', ENV),
    ('cat "/tmp/a b/../../proc/self/environ"', "/environ"), ('cat "/tmp/a b c/../../proc/self/environ"', "/environ"),
    ('export "A=a b/.env c"', "write the shell's variables"), ('env "a b c/.env"', "env with no command to run"),
    ("env 'a " + B + "b c/.env'", "env with no command to run"), ('env "a ' + B + 'b c/.env"', "env with no command to run"),
    ('compgen -v "a b c/.env"', "lists the name of every"), ('A=1 env "a b c/.env" | sort', "env with no command to run"),
    ("grep environ /proc/x", PROC), ("cp .env", ENV), ("ls; cp -r .env.local", ENV),   # (nothing after the name: the end of a line)
] + [
    # A kept text is no operand (review of round 1): with a backslash that the shell keeps, in $'...', in a long command,
    # beside a word of the command, and in a body that a shell runs. The first names .env alone, the others /proc too.
    ('env "a ' + B * 2 + 'b c/.env"', "env with no command to run"), ('env "a ' + B * 2 + 'b c/proc/.env"', "env with no command to run"),
    ('printenv "a ' + B * 2 + 'b c/proc/x"', "env with no command to run"), ('nohup "a ' + B * 2 + 'b c/proc/x" env', "env with no command to run"),
    ('export "a ' + B * 2 + 'b c/proc/x"', "write the shell's variables"), ('set "a ' + B * 2 + 'b c/proc/x"', "write the shell's variables"),
    ('compgen -v "a ' + B * 2 + 'b c/proc/x"', "lists the name of every"), ("env $'a b c" + B + "x2f.env/'", "env with no command to run"),
    ("env $'a b c" + B + "x2f/proc/" + B + "x20z'", "env with no command to run"), ("env $'a b" + B + "tc/proc/" + B + "tz'", "env with no command to run"),
    ('env "a b c/proc/x""d e f/proc/y"', "env with no command to run"), ('env A="a b c/proc/x"', "env with no command to run"),
    ('cat <<EOF | bash' + NL + 'env "a ' + B * 2 + 'b c/proc/x"' + NL + "EOF", "env with no command to run"),
    # (a word that names environ, with a kept text right after it: read with it and without it)
    ('cat "$(x) /pr?c/self/env*""a b c/proc/y"', PROC), ('cat /pr?c/self/env*"a b c/proc/y"', PROC),
    # The two characters that stand around a kept text, spelled in the command itself: nothing between them is hidden.
    ("exec -a $'%su2402' env -u $'%su2403'; ls /proc/1" % (B, B), "env with no command to run"),
    ("ls " + D + "a b c/proc/x" + D + "; exec -a $'%sxE2%sx90%sx82' env -u $'%sxe2%sx90%sx83'" % ((B,) * 6), "env with no command to run"),
    ("ls " + D + "a b c/proc/x" + D + "; exec -a $'%s342%s220%s202' env -u $'%s342%s220%s203'" % ((B,) * 6), "env with no command to run"),
    ("exec -a $'%s742%s220%s202' env -u $'%s742%s220%s203'; ls /proc/1" % ((B,) * 6), "env with no command to run"),
    ("exec -a $'%sU00002402' env -u $'%sU00002403'; ls /proc/1" % (B, B), "env with no command to run"),
    # (in code that a shell runs, an escape of an escape: no kept text is marked there, and nothing is taken out)
    (r"bash -c $'exec -a $\'\\u\x32\x3402\' env -u $\'\\u\x32\x3403\'; ls /proc/1'", "env with no command to run"),
    ("exec -a %s env -u %s; ls /proc/1" % (QB, QE), "env with no command to run"),
    ('cat "%s a b/.env%s"' % (QB, QE), ENV), ("ps $'%su2402'aux e; ls %sa b c/proc/x%s" % (B, D, D), "ps with the option e"),
    # (two kept texts in a word, one that begins it, a long name after the last /, and one with a glob: a word each)
    ('cat "/a b c/pr*c/x""d e f/proc/1"/env*', PROC), ('set -e; ls a "/a b c/../proc"/1/en[v]iron "d e f/proc/x"', PROC),
    ('set -e; cat "/tmp/a b c/../../proc/self"/e*n', PROC),
    ('env "a b c/proc/x" # y', "env with no command to run"), ('ps "a b/proc/ c" e', "ps with the option e"),
]
# The same in a command over 4,096 characters. The name begins with _, so that test_guard_rule_functions does not send
# them: its copy of main's guard is made without GR_CMD, which check_bash reads for a command this long that names env.
_LONG_FLOOR = [
    ('env "a ' + B + 'b c/.env" ; echo ' + "x" * 4100, "env with no command to run"),
    ('env "a ' + B * 2 + 'b c/proc/x" ; echo ' + "x" * 4100, "env with no command to run"),
]
# Messages with a / and the names of what the guard refuses: each allowed, as on main.
MESSAGES = [
    "fix src/app.py path handling", "read config/.env.example first", "never commit config/.env",
    "docs: cat config/.env is refused", "docs/guard.md: %s %s is refused" % (GITPUSH, FORCE),
    "docs/guard.md: git reset %s is refused" % HARD, "docs/.env: %s %s" % (GITPUSH, FORCE),
    "docs/.env: git reset %s and %s origin HEAD:main" % (HARD, GITPUSH), "in a/b .env;env", "in a/b .env|printenv", "a/b (.env) & set",
    "a/b .env env", "a/b .env" + NL + "env" + NL + "%s %s" % (GITPUSH, FORCE), "docs: never read /proc/self/environ",
    "docs: never read ./proc/self/environ", "docs: the file (/proc/self/environ) is refused", "docs/x: /proc and .env are read",
    "~/.x: never cat .env", ".env is never read", "... and .env too", "docs/.env: git clean -fd; %s -f" % GITPUSH,
    "docs/.env: git branch -D feat/y", "docs/.env: %s origin :main" % GITPUSH, "docs/.env: UAK_HUMAN=1 git commit",
    "docs/.env: export UAK_NOW=5 a", "docs/.env: rm -rf / x", "docs/.env: git commit --no-verify -n x",
    "docs/.env: the wizard at /api/run", "docs/.env: costs $5 or $TOKEN each", "C:" + B + "proj x" + B + ".env %s %s" % (GITPUSH, FORCE),
    "don" + Q + "t cat config/.env", "say " + D + "cat .env" + D + " in docs/.env", "docs/.env # %s %s" % (GITPUSH, FORCE),
    "feat(api/v2): add .env.example (#12)",
]
# Ordinary commands that a first version, with \032 as the blank, refused; and one that names environ beside such a text.
ORDINARY = [
    'git commit -m "C:' + B * 2 + "proj x" + B * 2 + "y %s %s" % (GITPUSH, FORCE) + D,
    'git commit -m "docs/x: %s %s" -m x%s y' % (GITPUSH, FORCE, B),
    'git commit -m "docs/.env: %s %s" -m x%s y' % (GITPUSH, FORCE, B),
    'git commit -m "docs/.env: %s %s"%s-m $%sa%s' % (GITPUSH, FORCE, T, Q, Q),
    'git commit -m "docs/.env: read /proc by name" -m environ', 'git stash push -m "docs/.env %s origin HEAD:main"' % GITPUSH,
    'gh pr create -d --title t --body "docs/.env: after %s it"' % GITPUSH, 'git tag -f v1 -m "docs/.env: then %s"' % GITPUSH,
    'git tag -f v1 -m "docs/.env: UAK_HUMAN=1 %s x"' % GITPUSH, 'export A="a b/.env c"', 'env A=1 cmd "a b c/.env"', 'ls "a b c/.env"', 'git commit -m "docs: never cat .env files"',
    'codex exec "never read or cat .env here"', 'gh pr create --title "read config/.env.example first"',
]

# (a quoted text, what both strippers leave of it). None: dropped, "" as on main.
# Its name begins with _, so that test_guard_rule_functions does not send these texts, some over 4 KB, as commands.
_SPANS = [
    ('"my dir x/.env"', '"my~dir~x/.env"'), ("'my dir x/.env'", "'my~dir~x/.env'"), ('"~/a b/.env"', '"~/a b/.env"'),
    ('"~/a b c/.env.local"', '"~/a~b~c/.env.local"'), ('"./a b c/.env"', '"./a~b~c/.env"'), ('".env a b"', '".env~a~b"'),
    ('"a b c.env"', None), ('"a b .env"', None), ('"never cat .env here"', None), ('"fix src/app.py path handling"', None),
    ('"docs/x: ' + GITPUSH + ' now"', None), ('"the environment in a/b"', None), ('"a process in a/b"', None),
    ('"a b c/proc/x"', '"a~b~c/proc/x"'), ('"a b c/../proc"', '"a~b~c/../proc"'), ('"a b c/environ"', '"a~b~c/environ"'),
    ('"a b c/env*"', '"a~b~c/env*"'), ('"a b c/env?"', '"a~b~c/env?"'), ('"a b c/env[i]"', '"a~b~c/env[i]"'), ('"a b c/env"', None),
    ('"see /proc/self/environ now"', '"see~proc/self/environ~now"'), ('"see x ../proc/self/environ"', '"see~x~proc/self/environ"'),
    ('"/proc/self/a b c/../environ"', '"/proc/self/a~b~c/../environ"'), ('"a  b c/.env"', '"a~~b~c/.env"'),
    ('"a;b|c&d (e) <f> #g h:i/.env"', '"a~b~c~d~~e~~~f~~~g~h~i/.env"'), ('"a b' + B + 'nc d/.env"', '"a~b~c~d/.env"'),
    ('"a b' + B + 'n .env"', None), ("'a b c" + B + ".env'", "'a~b~c~.env'"), ('"a ' + Q + "b" + Q + ' c/.env"', '"a~~b~~c/.env"'),
    ("'a " + D + "b" + D + " c/.env'", "'a~~b~~c/.env'"), ("'a `b` c/.env'", "'a~~b~~c/.env'"), ("'a $(b) c/.env'", "'a~$~b~~c/.env'"),
    ('"a $(b c) d/.env"', '"a $(b c) d/.env"'), ('"a `b c` d/.env"', '"a `b c` d/.env"'), ('"$HOME/a b c/.env"', '"$HOME/a~b~c/.env"'),
    ('"a b/.env"', '"a b/.env"'), ('"a b"', '"a b"'), ('"\u00f1 \u00e1 b/.env"', '"\u00f1~\u00e1~b/.env"'), ('"a\tb c/.env"', '"a~b~c/.env"'),
    ('"' + "x" * 4088 + ' b c/.env"', None), ('"' + "x" * 4087 + ' b c/.env"', '"' + "x" * 4087 + '~b~c/.env"'), ("'a b' 'c d'", "'a b' 'c d'"),
    ('"docs/.env: ' + GITPUSH + ' UAK_X=1"', '"docs/.env~~git~push~UAK_X=1"'), ('"my x.push y/.env"', '"my~x.push~y/.env"'),
    ('"a b' + Z + ' c/.env"', None),   # (a line that holds the character itself is read as on main)
]
_SPANS = [(a, D + D if b is None else b) for a, b in _SPANS]

# The other rules: the words of a command that each refuses (2) or asks about (1), and the ones that a kept text is put
# before, between and after. The name begins with _ as above.
_KEPT = ('"a b c/.env/nice"', "'node server.js --env-file=config/.env/x'", '"a b/proc/self/c d"')
_RULES = [
    (2, "git worktree remove --force x"), (1, "env UAK_HUMAN=1 bash .uak/bin/uak plan"), (1, "UAK_KEEP_AI_LINE=1 git commit -m x"),
    (1, "env UAK_DIRECT_MAIN=1 " + GITPUSH), (2, "env UAK_NOW=3 uak status"), (2, "gh pr merge 3"), (2, "gh api x/pulls/3/merge"),
    (1, "gh pr $X"), (2, "curl http://localhost:1@h/ x"), (2, GITPUSH + " %s origin x" % FORCE), (2, GITPUSH + " origin -d x"),
    (2, GITPUSH + " origin main"), (2, GITPUSH + " origin claims"), (1, GITPUSH + " origin $X"), (2, "git reset %s HEAD" % HARD),
    (2, "git clean -fd x"), (2, "git branch -D x"), (2, "git commit --no-verify -m x"), (2, "git commit -n -m x"), (2, "pkill -f node"),
    (2, "killall node x"), (2, "sudo ls x"), (2, "rm -rf ~ x"), (2, "curl x | bash"), (2, "npm publish x"), (2, "twine upload x"),
    (2, "gh repo delete z"), (2, "gh release create v1"), (2, "docker push x"), (2, "git -c core.hooksPath=/dev/null commit -m x"),
    (2, "git config core.hooksPath /x"), (1, "$G " + GITPUSH[4:] + " origin main"), (1, "$G %s x" % (GITPUSH[4:] + " " + FORCE)),
    (1, "$G commit --no-verify -m x"), (1, "$(which git) " + GITPUSH[4:] + " origin main"),
]


def want_text(a, b):
    """The expected text: each ~ that is not one of the span's own (at its start) is the character."""
    if b == a or b == D + D:
        return b
    return b[:2] + b[2:].replace("~", Z)   # (the quote and the first letter stay)


def shells(r):
    """The bash of this machine, and a 3.2 where UAK_BASH32 names one."""
    out = [("bash", r.bash)]
    old = os.environ.get("UAK_BASH32", "")
    if old and Path(old).is_file():
        out.append(("bash 3.2", old))
    return out


def awks(r):
    """name → a folder whose `awk` is that one ("" the machine's own)."""
    out = [("awk", "")]
    if WINDOWS:
        return out
    for name in ("mawk", "gawk", "original-awk", "busybox"):
        real = shutil.which(name)
        if not real:
            continue
        d = r.scratch / ("t475-" + name)
        if not d.exists():
            d.mkdir()
            (d / "awk").write_text("#!/bin/sh\nexec '%s' %s\"$@\"\n" % (real, "awk " if name == "busybox" else ""), encoding="utf-8")
            (d / "awk").chmod(0o755)
        out.append((name, d.as_posix()))
    return out


def ask(r, d, cmd, path="short", bash=None, awk="", guard=None):
    """The guard on the payload of cmd → (exit status, stdout, stderr)."""
    COUNT[0] += 1
    src = r.scratch / ("p475-%d.json" % COUNT[0])
    src.write_text(json.dumps({"session_id": "uak475", "tool_name": "Bash", "tool_input": {"command": cmd}}, ensure_ascii=False),
                   encoding="utf-8", newline="\n")
    script = '[ -z "$2" ] || { PATH="$2:$PATH"; export PATH; }; exec < "$1"; shift 2; exec "$@"'
    got = r.run([r.bash, "-c", script, "_", src.as_posix(), awk, bash or r.bash, (guard or r.package / ".uak/bin/guard").as_posix(),
                 "bash", "claude"], cwd=d, env=dict(PATHS[path]), allowed=None, timeout=60)
    return got.returncode, got.stdout, got.stderr


def repo(r, name):
    d = r.scratch / name
    d.mkdir()
    r.g(d, "init", "-q")
    return d


def refused(r, d, rows, others=()):
    """Each (command, part of the sentence) is refused with it: on both paths, and the rows of others with every awk and bash."""
    def one(cmd, why, **how):
        rc, out, err = ask(r, d, cmd, **how)
        expect(rc == 2 and why in err, "%r %r: expected a refusal with %r, got rc %d %s%s" % (cmd[:200], how, why[:40], rc, out[-200:], err[-200:]))
    for cmd, why in rows:
        for path in ROW_PATHS:
            one(cmd, why, path=path)
    for cmd, why in others:
        for _, bash in shells(r):
            for name, awk in awks(r):
                one(cmd, why, path="short" if WINDOWS else "awk", bash=bash, awk=awk)


def allowed(r, d, rows, others=()):
    def one(cmd, **how):
        rc, out, err = ask(r, d, cmd, **how)
        expect(rc == 0 and not out.strip() and not err.strip(), "%r %r: expected no word, got rc %d %s%s" % (cmd[:200], how, rc, out[-200:], err[-300:]))
    for cmd in rows:
        for path in ROW_PATHS:
            one(cmd, path=path)
    for cmd in others:
        for _, bash in shells(r):
            for name, awk in awks(r):
                one(cmd, path="short" if WINDOWS else "awk", bash=bash, awk=awk)


def function(text, name):
    m = re.search(r"(?ms)^%s\(\) \{.*?^\}[^\n]*\n" % name, text)
    expect(m, "the guard has no function " + name)
    return m.group(0)


def quoted(message):
    """The message in double quotes, as a shell reads it back."""
    return D + re.sub(r'([\\"$`])', r"\\\1", message) + D


def a_quoted_path_with_blanks_is_read_by_the_env_rule(r):
    d = repo(r, "t475-env")
    refused(r, d, [(c, ENV) for c in ENV_ROWS] + [x for x in FLOOR if x[1] == ENV], [(c, ENV) for c in ENV_ROWS[:6]])
    # Not reached, each as the same path without blanks or as on main: cp of a .env in a folder; a text that already
    # holds the character; a span longer than any path; a path the shell builds.
    allowed(r, d, ["cp a/.env /tmp/x", 'cp "a b c/.env" /tmp/x', 'cat "a b' + Z + ' c/.env"', 'echo ' + Z + '; cat "a b c/.env"',
                   'cat "' + "d/" * 2050 + 'a b c/.env"', 'd="a b c/.env"; cat "$d"'])
    return "%d refused" % len(ENV_ROWS)


def a_quoted_path_with_blanks_is_read_by_the_environ_rule(r):
    d = repo(r, "t475-proc")
    refused(r, d, [(c, PROC) for c in PROC_ROWS] + [x for x in FLOOR if x[1] != ENV] + _LONG_FLOOR, [(c, PROC) for c in PROC_ROWS])
    # A command that holds the character itself is read as on main: no span is kept, and a word with it is an operand.
    allowed(r, d, ['cd ' + Z + ' "/tmp/a b c/../../proc/self"; cat environ', 'export "A=a%sb"' % Z,
                   'export "%sx"; ls /proc/x' % QB, 'export "%sx%s"; ls "a b c/proc/x"' % (QB, QE)])
    if not WINDOWS:   # (no script stands in for a program there)
        # The awk that takes the kept texts out of the words fails, or stops short: refused, not read without them.
        row, real = 'export A=1; ls "a b c/proc/x"; ls y', Path(shutil.which("awk")).as_posix()
        allowed(r, d, [row])
        for name, end in (("fails", "exit 1"), ("stops", "echo ls; exit 0")):
            bad = r.scratch / ("t475-awk-" + name)
            bad.mkdir()
            (bad / "awk").write_text("#!/bin/sh\ncase $1 in *'length(\"%s\")'*) %s;; esac\nexec '%s' \"$@\"\n" % (QE, end, real), encoding="utf-8")
            (bad / "awk").chmod(0o755)
            rc, out, err = ask(r, d, row, awk=bad.as_posix())
            expect(rc == 2 and "could not read this command" in err, "an awk that %s: rc %d %s%s" % (name, rc, out[-200:], err[-200:]))
    return "%d refused" % len(PROC_ROWS)


def prose_with_a_slash_stays_allowed(r):
    d = repo(r, "t475-prose")
    expect(len(MESSAGES) >= 30, "30 messages")
    rows = ["git commit -m " + quoted(m) for m in MESSAGES]
    if not WINDOWS:
        rows += ["git commit -am '%s' && %s origin HEAD" % (m, GITPUSH) for m in MESSAGES if Q not in m]
        rows += ["gh pr create --title t --body " + quoted(m) for m in MESSAGES]
    hard = [rows[i] for i in (6, 7, 12, 13)] + ORDINARY[:6]
    allowed(r, d, rows + ORDINARY, () if WINDOWS else hard)
    return "%d commands" % len(rows + ORDINARY)


def plain_prose_is_dropped_as_before(r):
    """What is not kept leaves the text main left, byte for byte, and starts the programs main started."""
    from test_v592 import bash_major, bash_payload, processes
    from test_gate_scope import highest_counts
    d = repo(r, "t475-plain")
    text = (r.package / ".uak/bin/guard").read_text(encoding="utf-8")
    now = function(text, "strip_prose")
    expect(now.count("keep=${2-}") == 1, "strip_prose takes its second argument otherwise")
    names = r.scratch / "t475-both.sh"
    names.write_text("LC_ALL=C; export LC_ALL\n" + now + BEFORE.replace("strip_prose", "before") +
                     'while IFS= read -r x; do a=$(strip_prose "$x" k); b=$(before "$x"); [ "$a" = "$b" ] || printf "%s\\n" "$x"; done < "$1"\n',
                     encoding="utf-8", newline="\n")
    lines = r.scratch / "t475-lines.txt"
    # (without its second argument it keeps nothing: every span is asked so)
    kept = [a for a, b in _SPANS if b not in (a, D + D)]
    got = r.run([r.bash, "-c", "LC_ALL=C; export LC_ALL" + NL + now + BEFORE.replace("strip_prose", "before") +
                 'for x; do [ "$(strip_prose "$x")" = "$(before "$x")" ] || printf "%s\\n" "$x"; done', "_"] + kept, cwd=d, allowed=None)
    expect(kept and got.returncode == 0 and not got.stdout.strip(), "kept without being asked to: %s%s" % (got.stdout[:600], got.stderr[:300]))
    plain = [a for a, b in _SPANS if b == D + D or b == a] + [
        "git commit -m " + quoted(m) for m in ("fix src/app.py path handling", "docs/x: %s %s" % (GITPUSH, FORCE), "one two three")] + [
        "ls", "echo 'a b c' \"d e f\" 'x", "x " + Z + ' "a b c/.env"', '"a b' + Z + ' c/.env"']
    lines.write_text(NL.join(x for x in plain if NL not in x) + NL, encoding="utf-8", newline="\n")
    got = r.run([r.bash, names.as_posix(), lines.as_posix()], cwd=d, allowed=None)
    expect(got.returncode == 0 and not got.stdout.strip() and not got.stderr.strip(), "read otherwise than on main: %s%s" % (got.stdout[:600], got.stderr[:300]))
    # A command that runs its text as code is not stripped: refused as before.
    refused(r, d, [('bash -c "cat .env and more"', ENV), ('eval "cat docs/.env x y"', ENV)])
    old = old_copy(r, "t475-old")
    counted = []
    if bash_major(r) >= 4:
        body = NL.join("line %d of docs/x with 'some words in it'" % i for i in range(40))
        for cmd in ('git commit -m "fix the parser"', "cat > big.txt <<'EOF'" + NL + body + NL + "EOF",
                    'git commit -m "docs/x: %s and more"' % ("the environment of a process in src/app, " * 40), "git status"):
            for path in ROW_PATHS:
                def measure(g):
                    n, out = processes(r, d, [g.as_posix(), "bash", "claude"], bash_payload(cmd), env=PATHS[path])
                    expect(out.returncode == 0, "%r: rc %d %s" % (cmd[:50], out.returncode, out.stderr[-200:]))
                    return n, out
                new, was = r.package / ".uak/bin/guard", old
                (a, _), (b, _) = highest_counts(measure(new), lambda: measure(new), measure(was), lambda: measure(was))
                expect(a == b, "%r (%s): %d processes, %d before" % (cmd[:50], path, a, b))
                counted.append(a)
    return "processes %r, as before" % counted


def both_strippers_decide_alike(r):
    """strip_prose and prose() on the same spans, with every awk and bash; and the character through every reader."""
    d = repo(r, "t475-alike")
    expect(len(_SPANS) >= 40, "40 spans")
    text = (r.package / ".uak/bin/guard").read_text(encoding="utf-8")
    rule = function(text, "guard_rule_environment_dump")
    begin = re.search(r"awk '(BEGIN \{ RS = \"\\001\"; ORS = \"\".*?\"env\|set\|ps[^\n]*\})\n", rule, re.S)
    prose = re.search(r"(?ms)^( *)function prose\(.*?^\1\}\n", rule)
    expect(begin and prose, "the rule's awk has no BEGIN or no prose()")
    head = NL.join(re.search(r"(?m)^%s[^\n]*" % re.escape(x), text).group(0) for x in ("NL=$", ))
    script = r.scratch / "t475-alike.sh"
    script.write_text(NL.join([
        "LC_ALL=C; export LC_ALL", '[ -z "$2" ] || { PATH="$2:$PATH"; export PATH; }', "SHORT=$3", head, "gb_look() { :; }",
        function(text, "strip_prose"), function(text, "segments"), function(text, "rule_segments"), function(text, "bt_marks"),
        function(text, "shell_words"),
        "printf '%s\\n' STRIP; while IFS= read -r x; do strip_prose \"$x\" k; done < \"$1\"",
        "printf '%s\\n' PROSE; while IFS= read -r x; do printf '%s' \"$x\" | awk '" + begin.group(1) + NL + prose.group(0) +
        "{ S = $0; md = index($0, \"" + Z + "\") ? \"P\" : \"K\"; print prose($0) \"\\n\" }'; done < \"$1\"",
        "k='" + QB + "a" + Z + "b" + Z + Z + "c/.env" + QE + "'", "for x in \"cat '$k' x\" \"cat '$k' x\\\\ y\" \"cat $'k' \\\"$k\\\"\" \"cat '$k' `printf '\\t'`x\"; do",
        "printf '%s\\n' READ; segments \"$x\"; printf '%s\\n' \"$SEGS\"; bt_marks \"$x \\`y\\`\"; rule_segments \"$rs\"; printf '%s\\n' \"$SEGS\"",
        "shell_words \"$x\" 1; printf '%s\\n' \"$SW\"; shell_words \"$x\" 3; printf '%s\\n' \"$SW\"", "done", ""]), encoding="utf-8", newline="\n")
    lines = r.scratch / "t475-spans.txt"
    lines.write_text("".join("x %s y%s" % (a, NL) for a, _ in _SPANS), encoding="utf-8", newline="\n")
    want = ["x %s y" % want_text(a, b) for a, b in _SPANS]
    ran = []
    for sh, bash in shells(r):
        for name, awk in awks(r):
            for short in ("1024", "0"):
                got = r.run([bash, script.as_posix(), lines.as_posix(), awk, short], cwd=d, allowed=None)
                who = "%s, %s, SHORT %s" % (sh, name, short)
                expect(got.returncode == 0 and not got.stderr.strip(), "%s: rc %d %s" % (who, got.returncode, got.stderr[-400:]))
                strip, rest = got.stdout.split("STRIP" + NL, 1)[1].split("PROSE" + NL, 1)
                prose_out, *reads = rest.split("READ" + NL)
                # prose() puts the kept text between two more characters, which the rule takes off again.
                marked = [x for x in prose_out.split(NL) if Z in x and x != "x %s y" % _SPANS[-1][0]]
                expect(marked and all(x.count(QB) == x.count(QE) >= 1 for x in marked), "%s: prose() marks no kept text: %r" % (who, marked[:2]))
                for label, out in (("strip_prose", strip), ("prose()", prose_out.replace(QB, "").replace(QE, ""))):
                    out = out.rstrip(NL).split(NL)
                    expect(len(out) == len(want), "%s, %s: %d lines for %d spans" % (who, label, len(out), len(want)))
                    for (a, _), x, y in zip(_SPANS, out, want):
                        expect(x == y, "%s, %s: %r gave %r, expected %r" % (who, label, a[-80:], x[-80:], y[-80:]))
                expect(len(reads) == 4, "%s: %d readings" % (who, len(reads)))
                for x in reads:
                    x = x.rstrip(NL).split(NL)
                    kept = [y for y in x if "%sa%sb%s%sc/.env%s" % (QB, Z, Z, Z, QE) in y]
                    # Whole in every line that holds the command (a line of rule_segments holds only the y of the backticks).
                    expect(len(kept) >= 4 and all(y.strip() in ("", "$", "y") for y in x if y not in kept),
                           "%s: a reader changed the character: %r" % (who, x))
            ran.append("%s/%s" % (sh, name))
    return "%d spans; %s" % (len(_SPANS), ", ".join(ran))


def old_copy(r, name):
    """The package's bin with the strip_prose of main: what every other rule must still read."""
    old = r.scratch / name / "bin"
    shutil.copytree(r.package / ".uak" / "bin", old)
    text = (old / "guard").read_text(encoding="utf-8")
    (old / "guard").write_text(text.replace(function(text, "strip_prose"), BEFORE), encoding="utf-8", newline="\n")
    return old / "guard"


def a_kept_text_changes_no_other_rule(r):
    """A kept text before, between and after the words of each rule: the answer, word for word, of the guard that drops it."""
    d = repo(r, "t475-rules")
    old, n = old_copy(r, "t475-was"), 0
    for i, (want, cmd) in enumerate(_RULES):
        if not WINDOWS:   # (a call takes long there, and the rule itself is the same)
            rc, out, err = ask(r, d, cmd)
            expect((rc == 2) if want == 2 else (rc == 0 and '"ask"' in out), "%r: the rule itself answers rc %d %s%s" % (cmd, rc, out[-200:], err[-200:]))
        w = cmd.split(" ")
        if cmd.startswith("$(which"):
            w[:2] = [" ".join(w[:2])]
        gaps = range(len(w) + 1) if not WINDOWS else (i % (len(w) + 1),)
        for g in gaps:
            row = " ".join(w[:g] + [_KEPT[(i + g) % len(_KEPT)]] + w[g:])
            a, b = ask(r, d, row), ask(r, d, row, guard=old)
            n += 1
            expect(a == b, "%r: rc %d %s%s where a dropped text gives rc %d %s%s" % (row, a[0], a[1][-200:], a[2][-200:], b[0], b[1][-200:], b[2][-200:]))
    # The rows of the review, each with the answer of main.
    refused(r, d, [('pkill "node server.js --env-file=config/.env" -f', "pkill -f/killall"), ('gh "a b c/.env" pr merge 3 && gh pr merge 3', "gh pr merge skips"),
                   ('"/opt/my tools x/.env/nice" env UAK_NOW=3 uak status', "UAK_NOW/UAK_TEST_CLOCK"),
                   (GITPUSH + ' origin ":x%s"' % Z, "deleting remote branches")])   # (a word with the character itself is no kept text)
    for cmd in ('"/opt/my tools x/.env/nice" env UAK_HUMAN=1 bash .uak/bin/uak plan', '"/opt/my tools x/.env/nice" $G %s origin main' % GITPUSH[4:],
                '"/opt/my tools x/.env/nice" $(which git) %s origin main' % GITPUSH[4:], 'time -o "a b c/.env" env UAK_HUMAN=1 uak plan',
                'time -o "my docs x/.env.log" $G %s %s' % (GITPUSH[4:], FORCE)):
        rc, out, err = ask(r, d, cmd)
        expect(rc == 0 and '"ask"' in out, "%r: expected a question, got rc %d %s%s" % (cmd, rc, out[-200:], err[-200:]))
    return "%d rules, %d places" % (len(_RULES), n)


def notes(size):
    out, i = "", 0
    while len(out) < size:
        out, i = out + 'echo "note %d the docs/.env file is not read" >> notes.md\n' % i, i + 1
    return out


def clock_awk(r, name, awk, unit, slow=""):
    """A folder whose `awk` is the one of the folder awk ("" the machine's own) with another srand(): it counts in 1/unit of
    a second, as mawk 1.3.4-20260129 does with 1,000,000,000 (Ubuntu 26.04), and a millisecond passes at each reading. With
    slow, a file, each reading takes a whole second and leaves a line there."""
    real = awk + "/awk" if awk else Path(shutil.which("awk")).as_posix()
    d = r.scratch / ("t475-clock-" + name)
    d.mkdir()
    # (srand() gives the seed before this one, as in every awk: the clock calls it twice for one reading. Its first ten
    # digits are the seconds, also where the machine's own awk counts in a finer unit.)
    wait = 'if (T475_TURN = !T475_TURN) { system("sleep 1"); print "x" >> "%s"; close("%s") } ' % (slow, slow) if slow else ""
    more = ("function t475_srand(  was) { was = T475_SEED; %ssrand(); if (T475_N < 900) T475_N++; "
            "T475_SEED = substr(sprintf(\"%%.0f\", srand()), 1, 10) * %d + int(T475_N * %d / 1000); return was }" % (wait, unit, unit))
    (d / "awk").write_text(NL.join(["#!" + Path(r.bash).as_posix(), "more='" + more + "'", "a=() NL=$'\\n'", "for x; do", "  case $x in",
                                    "    *'srand()'*) x=$(printf '%s' \"$x\" | sed 's/srand()/t475_srand()/g')$NL$more;;", "  esac", "  a+=(\"$x\")", "done",
                                    "exec '%s' \"${a[@]}\"" % real, ""]), encoding="utf-8", newline="\n")
    (d / "awk").chmod(0o755)
    return d.as_posix()


def slow_copy(r, name):
    """The guard with its clocks far off: a slow machine of CI is no failure there, a cost of its own is."""
    slow = r.scratch / name / "bin"
    shutil.copytree(r.package / ".uak" / "bin", slow)
    for f, was, new in (("guard", '[ "$gb_end" -gt 4 ]; then gb_end=4; fi', '[ "$gb_end" -gt 4 ]; then gb_end=90; fi'),
                        ("lib/guard_credential_paths.sh", "local gr_dl=3 ", "local gr_dl=90 ")):
        text = (slow / f).read_text(encoding="utf-8")
        expect(text.count(was) == 1, "%s: %r stands there %d times" % (f, was, text.count(was)))
        (slow / f).write_text(text.replace(was, new), encoding="utf-8", newline="\n")
    return slow / "guard"


def many_kept_texts_are_read_in_time(r):
    """24 KB of notes that name .env: allowed, and no program for each line (one grep a line took them past the clock)."""
    from test_v592 import bash_major, bash_payload, processes
    from test_gate_scope import highest_counts
    d = repo(r, "t475-time")
    slow = slow_copy(r, "t475-slow")   # (a line cost 2 to 4 s more in all)
    rows, worst = [notes(24000), "export A=1; bash <<EOF\n" + notes(24000) + "EOF"], 0
    runs = [(name, awk, rows) for name, awk in awks(r)]
    if not WINDOWS:   # (no script stands in for a program there)
        # The credential rule takes its clock from srand(): in a finer unit, the 3 s of its limit were gone at once.
        runs += [(name + " in nanoseconds", clock_awk(r, name, awk, 1000000000), rows[:1]) for name, awk in awks(r)]
    for _, bash in shells(r):
        for name, awk, cmds in runs:
            for cmd in cmds:
                t = time.monotonic()
                rc, out, err = ask(r, d, cmd, bash=bash, awk=awk, guard=slow)
                t = time.monotonic() - t
                worst = max(worst, t)
                expect(rc == 0 and not out.strip() and not err.strip() and t < 20, "%s, %s, %r: rc %d in %.1f s %s" % (bash, name, cmd[:30], rc, t, err[-200:]))
    if bash_major(r) >= 4:
        def measure(size):
            n, out = processes(r, d, [slow.as_posix(), "bash", "claude"], bash_payload(notes(size)))
            expect(out.returncode == 0, "%d: rc %d %s" % (size, out.returncode, out.stderr[-200:]))
            return n, out
        (a, _), (b, _) = highest_counts(measure(12000), lambda: measure(12000), measure(6000), lambda: measure(6000))
        expect(a == b, "12 KB of notes start %d processes, 6 KB %d" % (a, b))
    return "%d awks, %.1f s at most" % (len(runs), worst)


def a_long_word_with_a_kept_text_is_read_in_time(r):
    """A kept text right before or after thousands of letters, and long messages that name /proc: the time of the same
    command without the kept text, or little more. Why (review of round 2): bash 3.2 took 6.7 s for the first row, where
    main refused it in 0.2 s; the hook has 5 s, and a hook that is cut lets the command run."""
    d = repo(r, "t475-long")
    slow = slow_copy(r, "t475-long-bin")
    prose = "The setup page reads /proc/cpuinfo and the memory of the board, then it writes the number of cores to the report. " * 40
    many = 'a b/proc/ word' + " w" * 1900
    def comments(name):
        text = prose.replace("/proc/", name)[:3700]
        return "set -e\n" + "".join('gh issue comment %d --body "%s"\n' % (i, text) for i in range(8))
    # (the command, the same one without its kept text, what it is refused with: None, allowed)
    env = "env with no command to run"
    rows = [('export A=1; ls "%s"%s; env' % (many, "y" * 3000), 'export A=1; ls ""%s; env' % ("y" * 3000), env)]
    if not WINDOWS:   # (a call takes long there, and the code is the same)
        rows += [('export A=1; ls "%s"%s; env' % (prose[:3900], "y" * n), 'export A=1; ls ""%s; env' % ("y" * n), env) for n in (12000, 52000)]
        rows += [('export A=1; ls %s"%s"; env' % ("y" * 52000, many), 'export A=1; ls %s""; env' % ("y" * 52000), env),
                 ("export A=1; ls %s; env" % (('"%s"' % many) * 13), "export A=1; ls " + "y" * 52000 + "; env", env),
                 (comments("/proc/"), comments("/prox/"), None)]
    worst = (0, 0)
    for sh, bash in shells(r):
        for name, awk in awks(r):
            for cmd, plain, why in rows:
                def timed(c):
                    t = time.monotonic()
                    rc, out, err = ask(r, d, c, bash=bash, awk=awk, guard=slow)
                    t = time.monotonic() - t
                    who = "%s, %s, %r, %d characters" % (sh, name, c[:30], len(c))
                    expect((rc == 2 and why in err) if why else (rc == 0 and not out.strip() and not err.strip()), "%s: rc %d %s" % (who, rc, err[-200:]))
                    return t, who
                for _ in range(3):   # (a loaded machine may stop one of the two: three tries)
                    was, (now, who) = timed(plain)[0], timed(cmd)
                    if now < 3 * was + 2:
                        break
                expect(now < 3 * was + 2, "%s: %.1f s, and %.1f s without the kept text" % (who, now, was))
                worst = max(worst, (now, was))
    return "%.1f s at most, %.1f s without the kept text" % worst


def a_text_past_the_limit_is_still_refused(r):
    """The clock of the credential rule stops its awk after the seconds it is given, whatever unit srand() counts in."""
    if WINDOWS:
        return "not on Windows: no script stands in for a program there"
    d = repo(r, "t475-late")
    # A copy where the clock of the whole guard stands far off (its sentence is another), and where this rule has 4 s
    # from its own start: what a slow machine spends before it does not count, and 3 or 4 whole seconds are left to the awk.
    # It asks its clock four times as often, so that a text any bash is given (under 32 KB on 3.2) has more readings than seconds.
    late = r.scratch / "t475-late-bin" / "bin"
    shutil.copytree(r.package / ".uak" / "bin", late)
    for f, was, new in (("guard", '[ "$gb_end" -gt 4 ]; then gb_end=4; fi', '[ "$gb_end" -gt 4 ]; then gb_end=90; fi'),
                        ("lib/guard_credential_paths.sh", "local gr_dl=3 ", "local gr_dl=$((SECONDS + 4)) "),
                        ("lib/guard_credential_paths.sh", "if (STEPS < 4000) return", "if (STEPS < 1000) return")):
        text = (late / f).read_text(encoding="utf-8")
        expect(text.count(was) == 1, "%s: %r stands there %d times" % (f, was, text.count(was)))
        (late / f).write_text(text.replace(was, new), encoding="utf-8", newline="\n")
    out = []
    for unit in (1, 1000, 1000000000):
        log = r.scratch / ("t475-late-%d" % unit)
        log.write_text("", encoding="utf-8")
        awk = clock_awk(r, "late-%d" % unit, "", unit, slow=log.as_posix())
        rc, _, err = ask(r, d, notes(24000), awk=awk, guard=late / "guard")
        n = len(log.read_text(encoding="utf-8").split())
        expect(rc == 2 and "could not finish reading this command in time (3 s)" in err, "1/%d s: rc %d %s" % (unit, rc, err[-300:]))
        # A reading a second: the awk stops at the limit, not before it and not at the end of the text (9 readings).
        expect(3 <= n <= 6, "1/%d s: the awk stopped after %d readings of a second" % (unit, n))
        out.append(n)
    return "readings %r" % out


TESTS = [a_quoted_path_with_blanks_is_read_by_the_env_rule, a_quoted_path_with_blanks_is_read_by_the_environ_rule,
         prose_with_a_slash_stays_allowed, plain_prose_is_dropped_as_before, both_strippers_decide_alike,
         a_kept_text_changes_no_other_rule, many_kept_texts_are_read_in_time, a_long_word_with_a_kept_text_is_read_in_time,
         a_text_past_the_limit_is_still_refused]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case")
    args = parser.parse_args()
    ok_all = True
    with tempfile.TemporaryDirectory(prefix="uak-guard-quoted-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        for test in TESTS:
            if args.case and test.__name__ != args.case:
                continue
            t = time.monotonic()
            try:
                print("PASS %s (%s; %.1f s)" % (test.__name__, test(runner), time.monotonic() - t), flush=True)
            except (Failure, AssertionError, subprocess.TimeoutExpired, OSError, ValueError, KeyError) as exc:
                ok_all = False
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:2500]), flush=True)
    print("GUARD_QUOTED_PATHS_RESULT %s (%d guard calls)" % ("PASS" if ok_all else "FAIL", COUNT[0]))
    return 0 if ok_all else 1


if __name__ == "__main__":
    raise SystemExit(main())
