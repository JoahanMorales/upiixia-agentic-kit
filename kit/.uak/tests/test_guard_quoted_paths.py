#!/usr/bin/env python3
"""UAK-475: a quoted path with two blanks or more is read by the guard's rules for .env and for /proc/PID/environ. Why
(follow-up 72, seen 2026-12-21 and again on main 78c3b8daf): the guard drops a quoted text of three words or more as
prose, so `cat "my dir/.env"` was refused and `cat "my dir x/.env"` was allowed.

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
Z = "\u2420"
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
    ("grep environ /proc/x", PROC),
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
    ('"a b' + B + 'n .env"', None), ("'a b c" + B + ".env'", "'a~b~c" + B + ".env'"), ('"a ' + Q + "b" + Q + ' c/.env"', '"a~~b~~c/.env"'),
    ("'a " + D + "b" + D + " c/.env'", "'a~~b~~c/.env'"), ("'a `b` c/.env'", "'a~~b~~c/.env'"), ("'a $(b) c/.env'", "'a~$~b~~c/.env'"),
    ('"a $(b c) d/.env"', '"a $(b c) d/.env"'), ('"a `b c` d/.env"', '"a `b c` d/.env"'), ('"$HOME/a b c/.env"', '"$HOME/a~b~c/.env"'),
    ('"a b/.env"', '"a b/.env"'), ('"a b"', '"a b"'), ('"\u00f1 \u00e1 b/.env"', '"\u00f1~\u00e1~b/.env"'), ('"a\tb c/.env"', '"a~b~c/.env"'),
    ('"' + "x" * 4088 + ' b c/.env"', None), ('"' + "x" * 4087 + ' b c/.env"', '"' + "x" * 4087 + '~b~c/.env"'), ("'a b' 'c d'", "'a b' 'c d'"),
    ('"docs/.env: ' + GITPUSH + ' UAK_X=1"', '"docs/.env~~git~~~~X=1"'), ('"my x.push y/.env"', '"my~x.~~y/.env"'),
    ('"a b' + Z + ' c/.env"', None),   # (a line that holds the character itself is read as on main)
]
_SPANS = [(a, D + D if b is None else b) for a, b in _SPANS]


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
    refused(r, d, [(c, PROC) for c in PROC_ROWS] + [x for x in FLOOR if x[1] != ENV], [(c, PROC) for c in PROC_ROWS])
    # A command that holds the character itself is read as on main: no span is kept, and a word with it is an operand.
    allowed(r, d, ['cd ' + Z + ' "/tmp/a b c/../../proc/self"; cat environ', 'export "A=a%sb"' % Z])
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
    names = r.scratch / "t475-both.sh"
    names.write_text("LC_ALL=C; export LC_ALL\n" + now + BEFORE.replace("strip_prose", "before") +
                     'while IFS= read -r x; do a=$(strip_prose "$x"); b=$(before "$x"); [ "$a" = "$b" ] || printf "%s\\n" "$x"; done < "$1"\n',
                     encoding="utf-8", newline="\n")
    lines = r.scratch / "t475-lines.txt"
    plain = [a for a, b in _SPANS if b == D + D or b == a] + [
        "git commit -m " + quoted(m) for m in ("fix src/app.py path handling", "docs/x: %s %s" % (GITPUSH, FORCE), "one two three")] + [
        "ls", "echo 'a b c' \"d e f\" 'x", "x " + Z + ' "a b c/.env"', '"a b' + Z + ' c/.env"']
    lines.write_text(NL.join(x for x in plain if NL not in x) + NL, encoding="utf-8", newline="\n")
    got = r.run([r.bash, names.as_posix(), lines.as_posix()], cwd=d, allowed=None)
    expect(got.returncode == 0 and not got.stdout.strip() and not got.stderr.strip(), "read otherwise than on main: %s%s" % (got.stdout[:600], got.stderr[:300]))
    # A command that runs its text as code is not stripped: refused as before.
    refused(r, d, [('bash -c "cat .env and more"', ENV), ('eval "cat docs/.env x y"', ENV)])
    old = r.scratch / "t475-old" / "bin"
    shutil.copytree(r.package / ".uak" / "bin", old)
    (old / "guard").write_text(text.replace(now, BEFORE), encoding="utf-8", newline="\n")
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
                new, was = r.package / ".uak/bin/guard", old / "guard"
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
        "printf '%s\\n' STRIP; while IFS= read -r x; do strip_prose \"$x\"; done < \"$1\"",
        "printf '%s\\n' PROSE; while IFS= read -r x; do printf '%s' \"$x\" | awk '" + begin.group(1) + NL + prose.group(0) +
        "{ S = $0; print prose($0) \"\\n\" }'; done < \"$1\"",
        "k='a" + Z + "b" + Z + Z + "c/.env'", "for x in \"cat '$k' x\" \"cat '$k' x\\\\ y\" \"cat $'k' \\\"$k\\\"\" \"cat '$k' `printf '\\t'`x\"; do",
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
                for label, out in (("strip_prose", strip), ("prose()", prose_out)):
                    out = out.rstrip(NL).split(NL)
                    expect(len(out) == len(want), "%s, %s: %d lines for %d spans" % (who, label, len(out), len(want)))
                    for (a, _), x, y in zip(_SPANS, out, want):
                        expect(x == y, "%s, %s: %r gave %r, expected %r" % (who, label, a[-80:], x[-80:], y[-80:]))
                expect(len(reads) == 4, "%s: %d readings" % (who, len(reads)))
                for x in reads:
                    x = x.rstrip(NL).split(NL)
                    kept = [y for y in x if "a%sb%s%sc/.env" % (Z, Z, Z) in y]
                    # Whole in every line that holds the command (a line of rule_segments holds only the y of the backticks).
                    expect(len(kept) >= 4 and all(y.strip() in ("", "$", "y") for y in x if y not in kept),
                           "%s: a reader changed the character: %r" % (who, x))
            ran.append("%s/%s" % (sh, name))
    return "%d spans; %s" % (len(_SPANS), ", ".join(ran))


TESTS = [a_quoted_path_with_blanks_is_read_by_the_env_rule, a_quoted_path_with_blanks_is_read_by_the_environ_rule,
         prose_with_a_slash_stays_allowed, plain_prose_is_dropped_as_before, both_strippers_decide_alike]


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
