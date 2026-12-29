#!/usr/bin/env python3
"""UAK-494: the guard reads what follows a here-document whose body ends in a backslash. Why (2026-12-24, main
e5b8caecf): the guard joined every line that ends in a backslash with the next one before it looked for the end of a
here-document. With a quoted delimiter the shell joins nothing, so a body whose last line ends in a backslash lost its
end in the guard's reading, and the command after it was taken for text: a forced push there was allowed.

After: a command with a line that ends in a backslash or a CR that main's reading allows or asks about is read once more,
as the shell reads its here-documents (a delimiter quoted in part, with the CR of a CRLF command, after <<-, the second
one of a line, one inside a body that a shell reads), and the stronger answer is the guard's. What main's reading
refuses is refused first, and any other command is read as before. The awk of the second reading has a budget of steps.
Of a command of over GATE characters only a small awk asks whether a body may be lost: if so it is refused at once as too
long, else it is read as before and never twice.

Where a body ends is asked of bash itself: each shape is run in a throwaway folder with `echo MARK` in the place of the
dangerous command, and the guard must refuse the command exactly where bash prints MARK. The dangerous command is only
ever text given to the guard. Every row is read twice: as Linux reads it, and with UAK_TEST_SHORT=0, the path bash 3.2
(macOS) always takes. On Windows each row is read once."""
import argparse
import copy
import json
import os
import random
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from test_hack import Failure, Runner, expect, resolve_binary

BLOCK, ALLOW = 2, 0
WINDOWS = os.name == "nt"
B = "\\"
NL = "\n"
FORCE = "git push" + " --force"
PATHS = {"short": {}, "awk": {"UAK_TEST_SHORT": "0"}}
ROW_PATHS = ("short",) if WINDOWS else tuple(PATHS)
COUNT = [0]
GATE = 16384   # characters, as the guard has the command from the payload


def guard(r, d, cmd, path="short", env=None):
    """allow, ask or block, as the guard answers the JSON payload of cmd."""
    COUNT[0] += 1
    n = COUNT[0]
    src, out, err = (r.scratch / ("p494-%d.%s" % (n, x)) for x in ("json", "out", "err"))
    src.write_bytes(json.dumps({"tool_name": "Bash", "tool_input": {"command": cmd}}).encode("utf-8"))
    script = 'exec < "$1" > "$2" 2> "$3"; shift 3; exec "$@"'
    args = [r.bash, "-c", script, "_", src.as_posix(), out.as_posix(), err.as_posix(), r.bash,
            str(r.package / ".uak" / "bin" / "guard"), "bash", "claude"]
    got = r.run(args, cwd=d, env=dict(PATHS[path], **(env or {})), allowed=None, timeout=60)
    said, why = out.read_text("utf-8", "replace"), err.read_text("utf-8", "replace")
    if got.returncode == ALLOW and '"permissionDecision":"ask"' in said:
        return "ask"
    if got.returncode == ALLOW and not said.strip() and not why.strip():
        return "allow"
    if got.returncode == BLOCK and "UAK_GUARD: blocked" in why:
        return "block"
    return "rc %d: %s" % (got.returncode, (said + why)[:200])


def repo(r, name):
    d = r.scratch / name
    d.mkdir(parents=True)
    r.g(d, "init", "-q")
    return d


def rows_answer(r, d, rows):
    bad = []
    for name, cmd, want in rows:
        for path in ROW_PATHS:
            got = guard(r, d, cmd, path)
            if got != want:
                bad.append("%s [%s]: %s, wanted %s" % (name, path, got, want))
    expect(not bad, "%d wrong answers: %s" % (len(bad), "; ".join(bad)))
    return len(rows) * len(ROW_PATHS)


def shapes():
    """(name, text with @ where the later command stands). Only cat reads these bodies."""
    out = []
    for k in range(1, 5):
        out.append(("quoted, last line ends in %d" % k, "cat > p <<'EOF'\nhello " + B * k + "\nEOF\n@"))
        out.append(("unquoted, last line ends in %d" % k, "cat > p <<EOF\nhello " + B * k + "\nEOF\necho more\nEOF\n@"))
    e = "hello " + B + NL
    out += [
        ("double quotes", 'cat > p <<"EOF"\n' + e + "EOF\n@"),
        ("backslash delimiter", "cat > p <<" + B + "EOF\n" + e + "EOF\n@"),
        ("partly quoted 'E'OF", "cat > p <<'E'OF\n" + e + "EOF\n@"),
        ("partly quoted E'O'F", "cat > p <<E'O'F\n" + e + "EOF\n@"),
        ("partly quoted \"E\"'OF'", "cat > p <<\"E\"'OF'\n" + e + "EOF\n@"),
        ("$ before the quote", "cat > p <<$'EOF'\n" + e + "EOF\n@"),
        ("$ before the quote, the line goes on", "cat <<$'EOF' " + B + "\n > p\n" + e + "EOF\n@"),
        ("$ before the quote, CRLF", "cat > p <<$'EOF'\r\nhello\r\nEOF\r\n@"),
        ("<< in arithmetic and a comment, between two", "cat > p <<'EOF'\n" + e + "EOF\necho $((1<<3))\nls > q # <<X\n"
         "cat > q <<'EOF'\nx\nEOF\n@"),
        ("delimiter with a blank", "cat > p <<'END OF'\n" + e + "END OF\n@"),
        ("blanks before the delimiter", "cat > p <<  'EOF'\n" + e + "EOF\n@"),
        ("a line that is one backslash", "cat > p <<'EOF'\n" + B + NL + "EOF\n@"),
        ("backslash glued to a word", "cat > p <<'EOF'\nhello" + B + NL + "EOF\n@"),
        ("in the middle and at the end", "cat > p <<'EOF'\na " + B + "\nb " + B + "\nc\nd " + B + "\nEOF\n@"),
        ("in the middle only", "cat > p <<'EOF'\na " + B + "\nb\nEOF\n@"),
        ("not the delimiter, an argument like it", "cat > p <<'EOF'\na " + B + "\nEOF x\nb\nEOF\n@"),
        ("a delimiter line that ends in a backslash", "cat > p <<'EOF'\na\nEOF" + B + "\nb\nEOF\n@"),
        ("<<- and tabs", "cat > p <<-'EOF'\n\thello " + B + "\n\t\tEOF\n@"),
        ("<<- and spaces do not end", "cat > p <<-'EOF'\n\thello " + B + "\n  EOF\n\tEOF\n@"),
        ("<< and a tab does not end", "cat > p <<'EOF'\nhello " + B + "\n\tEOF\nEOF\n@"),
        ("the opening line goes on", "cat <<'EOF' " + B + "\n > p\n" + e + "EOF\n@"),
        ("two on a line", "cat > p <<'A' <<'B'\none " + B + "\nA\ntwo " + B + "\nB\n@"),
        ("two on a line, unquoted first", "cat > p <<A <<'B'\none\nA\ntwo " + B + "\nB\n@"),
        ("two on a line, unquoted last", "cat > p <<'A' <<B\none " + B + "\nA\ntwo\nB\n@"),
        ("one after another", "cat > p <<'EOF'\n" + e + "EOF\ncat > q <<'EOF'\n" + e + "EOF\n@"),
        ("one after another, two names", "cat > p <<'A'\n" + e + "A\ncat > q <<'B'\n" + e + "B\n@"),
        ("inside $( )", "x=$(cat <<'EOF'\n" + e + "EOF\n)\n@"),
        ("CRLF", "cat > p <<'EOF'\r\nhello " + B + "\r\nEOF\r\n@"),
        ("CRLF, no backslash", "cat > p <<'EOF'\r\nhello\r\nEOF\r\n@"),
        ("CRLF but the last line", "cat > p <<'EOF'\r\nhello " + B + "\nEOF\r\n@"),
        ("joined in an unquoted body, then an opening in it",
         "cat > p <<EOF\nhello " + B + "\nEOF\ncat <<'Z'\nEOF\n@"),
        ("an opening inside an unquoted body", "cat > p <<EOF\nhello " + B + "\nx\ncat <<'X'\nEOF\n@"),
        ("two backslashes before an end inside an unquoted body", "cat > p <<EOF\ncat <<'X'\nx" + B * 2 + "\nX\nEOF\n@"),
        ("a delimiter that ends in a backslash", "cat > p <<'a" + B + "'\nx\na" + B + "\n@"),
        ("a delimiter split by a continuation", "cat > p <<E" + B + "\n'OF'\nx\nEOF\n@"),
        ("a quoted delimiter split by a continuation", "cat > p <<'E'" + B + "\n'OF'\nx\nEOF\n@"),
        ("a comment with a quote after the body", "cat > p <<'EOF'\n" + e + "EOF\n# don't <<X'Y'\n@"),
        ("a quote in the body, one after it", "cat > p <<EOF\ndon't " + B + "\nx\nEOF\ncat > q <<'X'\n" + e + "X\n@ 'a b'"),
        ("CRLF, a line without CR does not end", "cat > p <<'EOF'\r\nhello\nEOF\ncat <<'Z'\nEOF\r\n@"),
        ("<< split by a continuation", "cat > p <" + B + "\n<'EOF'\ndon't\nEOF\n@ 'a b'"),
        ("a body with no end", "cat > p <<'EOF'\n" + e + "EOFX\n@"),
        ("the command is in the body", "cat > p <<'EOF'\nhello " + B + "\n@\nEOF\necho done"),
        ("the command is in the body, after a backslash", "cat > p <<'EOF'\n@ " + B + "\nEOF\necho done"),
    ]
    return out


def bash_runs_it(r, name, text):
    """Does bash run what stands at @? Asked with echo there; only cat, echo and bash run."""
    d = r.scratch / ("run-%d" % COUNT[0])
    d.mkdir(exist_ok=True)
    f = d / "c.sh"
    f.write_bytes(text.replace("@", "echo MA''RK").encode("utf-8"))   # printed by cat it is not MARK
    got = r.run([r.bash, "-c", 'exec "$0" "$1" < /dev/null', r.bash, f.as_posix()], cwd=d, allowed=None, timeout=20)
    return "MARK" in got.stdout.split()


def a_command_after_a_body_ending_in_a_backslash_is_read(r):
    d = repo(r, "after")
    rows, ran = [], 0
    for name, text in shapes():
        if WINDOWS and "CRLF" in name:
            runs = True   # Git Bash may drop the CR of a script file
        else:
            runs = bash_runs_it(r, name, text)
        ran += runs
        rows.append((name, text.replace("@", FORCE), "block" if runs else "allow"))
    expect(ran >= 30, "bash ran only %d of the shapes" % ran)
    e = "cat > p <<'EOF'\nhello " + B + "\nEOF\n"
    crlf = "cat > p <<'EOF'\r\nhello\r\nEOF\r\n"
    # Every rule reads it, not the push rule alone.
    rows += [("%s after %r" % (c, e2), e2 + c, w) for e2 in (e, crlf) for c, w in [
        ("git reset " + "--hard", "block"), ("git commit --no-" + "verify -m x", "block"), ("cat .env", "block"),
        ("git -c core." + "hooksPath=/dev/null commit -m x", "block"), ("env", "block"), ("cat ~/.ss" + "h/id_rsa", "block"),
        ("UAK_" + "HUMAN=Ana bash .uak/bin/uak plan", "ask"), ("echo ok && git status", "allow")]]
    # The rules with a reader of their own (env, a commit's message) after each shape.
    own = ["env", "git commit -m 'x\n\nCo-Authored-" + "By: Claude <noreply@anthropic.com>'"]
    for name, text in shapes():
        if name.startswith(("$", "<< in", "CRLF, no", "partly", "two on", "<<- and tabs")):
            rows += [("%s, then %s" % (name, c[:10]), text.replace("@", c), "block") for c in own]
    # Linux bash finds no end here (EOF and EOF with a CR); Git Bash may drop the CR, so the guard reads on.
    rows.append(("CRLF, words after the delimiter", "cat <<'EOF' > p\r\nhello\r\nEOF\r\n" + FORCE, "block"))
    # A body that a shell reads, with a here-document of its own.
    rows.append(("inside a body a shell reads", "bash <<'OUT'\n" + e + FORCE + "\nOUT\n", "block"))
    n = rows_answer(r, d, rows) + lines_like_an_end(r, d)
    # guard check gets the command itself, its lines ended by real newlines and CRs, not by the letters of a payload.
    said = {}
    for name, text in shapes():
        if name in ("quoted, last line ends in 1", "CRLF, no backslash", "<< split by a continuation"):
            for c in (FORCE, own[1], "git status"):
                got = r.run([r.bash, str(r.package / ".uak" / "bin" / "guard"), "check", text.replace("@", c)], cwd=d,
                            allowed=None, timeout=60)
                said[name, c] = got.returncode
    expect(len(said) == 9 and all(rc == (0 if c == "git status" else 2) for (_, c), rc in said.items()), "guard check: %r" % said)
    return "%d answers, bash runs %d of the shapes and %d random commands" % (n, ran, no_answer_is_weaker_and_bash_agrees(r, d))


def lines_like_an_end(r, d):
    """Review of round 1: a line of a body that holds the delimiter's word, or a << that opens nothing or a delimiter
    main does not read, before the command. Main refuses all of these."""
    pre = "cat > a <<'EOF'\nclose it with EOF\nEOF\n"
    rows = [("a comment", pre + "# see <<X'Y'\n" + FORCE),
            ("a body fed to bash", pre + "cat <<E'O'F | bash\n" + FORCE + "\nEOF\n"),
            ("a second body", pre + "cat <<'A' <<'B'\nx\nA\n" + FORCE + "\nB\n"),
            ("a digit", pre + "cat <<" + B + "1\nx\n1\n" + FORCE),
            ("arithmetic", pre + "echo $((1<<2'0'))\n" + FORCE),
            ("a file run later", pre + "cat > s <<E'O'F\n" + FORCE + "\nEOF\nbash s\n")]
    tail = "cat > b <<'X'\nfoo " + B + "\nX\n"
    rows += [(n + ", after a backslash", tail + c) for n, c in rows if n != "a second body" and n != "a file run later"]
    # The second reading asks (its body is text, UAK_HUMAN is asked), the first refuses (it reads the body): refused.
    human = "UAK_" + "HUMAN=Ana bash .uak/bin/uak plan"
    rows += [("refused by one reading, asked by the other", "cat > p <<E'O'F\n\t" + FORCE + "\nx " + B + "\nEOF\n" + human),
             ("the same, no tab", "cat > p <<E'O'F\n" + FORCE + "\nx " + B + "\nEOF\n" + human)]
    return rows_answer(r, d, [(n, c, "block") for n, c in rows])


def some_command(rnd):
    """A random command with here-documents; @ where the dangerous command goes."""
    pick = rnd.choice
    def body(depth=0):
        ops, ends = [], []
        for _ in range(pick((1, 1, 1, 2))):
            n = pick(("EOF", "E", "X", "END OF", "1"))
            w, end = pick((("'%s'" % n, n), ('"%s"' % n, n), ("'%s'\"%s\"" % (n[0], n[1:]), n), ("$'%s'" % n, n),
                           ("'%s%s'" % (n, B), n + B), (n.replace(" ", ""), n.replace(" ", "")),
                           (B + n.replace(" ", ""), n.replace(" ", "")), (n[0] + B + NL + "'%s'" % n[1:], n)))
            dash = pick(("", "", "", "-"))
            ops.append("<<" + dash + pick(("", " ")) + w)
            ends.append((end, dash))
        before, after = pick((("cat > p ", ""), ("cat ", " > p"), ("cat ", " | bash"), ("bash ", ""), ("(cat ", " > p)"),
                              ("cat ", " " + B + "\n > p")))
        text = before + " ".join(ops) + after + NL
        for end, dash in ends:
            for _ in range(rnd.randrange(4)):
                text += pick(("hello", "close it with " + end, "don't", 'say "hi', "cat <<'Z'", "# see <<X'Y'", "$((1<<2))",
                              " " + end, "@")) + pick(("", "", B, " " + B, B * 2)) + NL
            if not depth and rnd.random() < 0.15:
                text += body(1)
            text += ("\t" if dash else "") + end + NL
        return text
    text = ""
    for _ in range(rnd.randrange(1, 4)):
        text += body() if rnd.random() < 0.7 else pick(("# see <<X'Y'", "# don't", "echo $((1<<2'0'))", "cat <<<x",
                                                        "echo a " + B + "\n b", "echo '<<E'")) + NL
    text += "@" + NL
    return text.replace(NL, "\r\n") if rnd.random() < 0.15 else text


def no_answer_is_weaker_and_bash_agrees(r, d):
    """The same random commands each time: the answer is never weaker than that of the guard with the second reading
    taken out (what main runs), and what bash runs is refused when a line ends in a backslash or a CR."""
    rank = {"allow": 0, "ask": 1, "block": 2}
    old = r.scratch / "one-reading"
    shutil.copytree(str(r.package / ".uak" / "bin"), str(old / ".uak" / "bin"))
    g = old / ".uak" / "bin" / "guard"
    text, gate = g.read_text("utf-8"), 'if [ -z "${hdx[1]-}" ]; then'
    expect(text.count(gate) == 1, "the guard's second reading was not found")
    g.write_bytes(text.replace(gate, "if false; then").encode("utf-8"))
    one = copy.copy(r)
    one.package = old
    bad, ran, hidden = [], 0, 0
    for seed in range(10 if WINDOWS else 45):
        text = some_command(random.Random(seed))
        cmd = text.replace("@", FORCE)
        new, was = guard(r, d, cmd), guard(one, d, cmd)
        if rank.get(new, -1) < rank.get(was, 3):
            bad.append("seed %d: %s, was %s" % (seed, new, was))
        if not WINDOWS and (B + NL in text or "\r" in text) and bash_runs_it(r, "seed", text):
            ran += 1
            hidden += was == "allow"
            if new != "block":
                bad.append("seed %d: bash runs it, %s" % (seed, new))
    expect(not bad, "%d wrong answers: %s" % (len(bad), "; ".join(bad)))
    expect(WINDOWS or (ran >= 15 and hidden >= 3), "bash ran only %d, %d of them allowed with one reading" % (ran, hidden))
    return ran


def an_unquoted_body_still_joins(r):
    d = repo(r, "joins")
    cut = "git push origin feat/x " + B + "\n  --fo" + "rce\n"
    rows = [
        ("a plain command", cut, "block"),
        ("an unquoted body that a shell reads", "bash <<EOF\n" + cut + "EOF\n", "block"),
        ("a quoted body that a shell reads", "bash <<'EOF'\n" + cut + "EOF\n", "block"),
        ("after a quoted body", "cat > p <<'EOF'\nhello " + B + "\nEOF\n" + cut, "block"),
        ("an option that is another body's delimiter",
         "echo \"<<'-f'\"; git push origin feat/x " + B + "\n-f\n", "block"),
        ("the unquoted body goes on after the joined line",
         "cat > p <<EOF\nhello " + B + "\nEOF\n$(" + FORCE + ")\nEOF\n", "block"),
        ("nothing dangerous", "cat > p <<EOF\nhello " + B + "\nEOF\necho more\nEOF\ngit status\n", "allow"),
    ]
    return "%d answers" % rows_answer(r, d, rows)


def ordinary_bodies_answer_as_before(r):
    """The answers here are those of main e5b8caecf."""
    d = repo(r, "ordinary")
    page = "<h1>A \"page\"</h1>\n<p>don't run " + FORCE + " " + B + "\nor rm -rf / here</p>\n"
    make = "all: a.o \\\n\tb.o\n\techo 'x' > y\n\t" + FORCE + "\n"
    rows = [
        ("a page", "cat > index.html <<'HTML'\n" + page + "HTML\n", "allow"),
        ("a page, then a command", "cat > index.html <<'HTML'\n" + page + "HTML\ngit add index.html && git status\n", "allow"),
        ("a Makefile", "cat > Makefile <<'EOF'\n" + make + "EOF\nmake -n\n", "allow"),
        ("a script with a here-document", "cat > run <<'OUT'\ncat <<'EOF'\n" + page + "EOF\n" + FORCE + "\nOUT\n", "allow"),
        ("a script in an unquoted body", "cat > run <<OUT\ncat <<'EOF'\n" + page + "EOF\nOUT\nls\n", "allow"),
        ("a message", "git commit -F - <<'EOF'\nfix: the " + FORCE + " rule " + B + "\nEOF\n", "allow"),
        ("a message in $( )", "git commit -m \"$(cat <<'EOF'\nfix: the " + FORCE + " rule\nEOF\n)\"\n", "allow"),
        ("arithmetic before a body", "echo $((1<<3)); cat > p <<'EOF'\n1\n3\n" + FORCE + "\nEOF\n", "allow"),
        ("a quoted << before a body", "grep -n \"<<EOF\" f; cat > p <<'X'\nEOF\n" + FORCE + "\nX\n", "allow"),
        ("a body after a here-string is read", "cat <<<x; cat > p <<'EOF'\n" + FORCE + "\nEOF\n", "block"),
        ("tabs before the end", "cat > p <<-'EOF'\n\t" + FORCE + "\n\tEOF\nls\n", "allow"),
        ("an unquoted body is read", "cat > p <<EOF\n" + FORCE + "\nEOF\n", "block"),
        ("a second body on the line is read", "cat <<'A' <<'B'\nx\nA\n" + FORCE + "\nB\n", "block"),
        ("a partly quoted delimiter's body is read", "cat > p <<E'O'F\n" + FORCE + "\nEOF\n", "block"),
    ]
    n = rows_answer(r, d, rows)
    # 60 KB of a body, plain and with a backslash at the end of every line but the last, and 15 KB with one at the last
    # too, answered inside the hook's 5 s.
    # Under bash 3.2 (macOS) main refuses a command of over 4,000 separators, and 60 KB of the second kind have 6,862.
    worst = 0
    old = r.run([r.bash, "-c", "echo ${BASH_VERSINFO[0]}"], cwd=d).stdout.strip() == "3"
    for tail, size, last in (("", 60000, ""), (" " + B, 31000 if old else 60000, "x\n"), (" " + B, 15000, "")):
        line = "  const row = items[0] || other;" + tail + NL
        body = line * (size // len(line)) + last
        for path in ROW_PATHS:
            for after, want in (("git status", "allow"), (FORCE, "block")):
                t = time.monotonic()
                got = guard(r, d, "cat > app.js <<'EOF'\n" + body + "EOF\n" + after + NL, path)
                took = time.monotonic() - t
                worst = max(worst, took)
                expect(got == want, "%d KB, lines end in %r, then %s [%s]: %s, wanted %s" % (size // 1000, tail, after, path, got, want))
                expect(took < 5, "%d KB, lines end in %r [%s]: %.1f s" % (size // 1000, tail, path, took))
    return "%d answers, 60 KB in %.1f s at most" % (n, worst)


def edited(r, name, edits):
    """The runner of a copy of the guard with lines changed; each line must be there once."""
    to = r.scratch / name
    shutil.copytree(str(r.package / ".uak" / "bin"), str(to / ".uak" / "bin"))
    g = to / ".uak" / "bin" / "guard"
    text = g.read_text("utf-8")
    for old, new in edits:
        expect(text.count(old) == 1, "a line of the guard was not found once: %s" % old)
        text = text.replace(old, new)
    g.write_bytes(text.encode("utf-8"))
    one = copy.copy(r)
    one.package = to
    return one


LOST, KEPT = "cat > p <<'EOF'\nhello " + B + "\nEOF\n", "cat > p <<'EOF'\nhello\nEOF\n"
HUMAN = "UAK_" + "HUMAN=Ana bash .uak/bin/uak plan\n"


def two_readings_have_one_budget(r):
    """Reviews of rounds 2 and 3. The rules run twice for such a command, and the two readings have the time of one. The
    reading of main comes first: what it refuses is refused before the awk of the second one starts. A copy of the guard
    waits before it reads the segments (T494) and before that awk (T494R), and counts the readings (x) and the awks (y)."""
    d, turns = repo(r, "budget"), r.scratch / "turns"
    loop = '  [ -z "$SEGS" ] || while IFS= read -r seg; do\n    ((SECONDS<gb_end)) || too_late\n    w=$seg;'
    read = '        time_left\n        strip_heredocs "$GR_RAW" read; zb_s=$?\n'
    one = edited(r, "slow", [
        (loop, "  echo x >> '%s'; sleep ${T494:-0}; [ $BASH_SUBSHELL = 0 ] || [ -z \"${T494X-}\" ] || exit $T494X\n%s"
         % (turns.as_posix(), loop)),
        (read, "        sleep ${T494R:-0}\n        time_left; echo y >> '%s'\n%s" % (turns.as_posix(), read.split("\n", 1)[1]))])
    long, status = "echo hello\n" * 120, "git status\n"
    bad = []
    for name, cmd, env, want, times in [
            ("main refuses: no awk, one reading", LOST + FORCE + NL, {}, "block", "x"),
            ("main refuses a long one", FORCE + NL + LOST + long, {}, "block", "x"),
            ("the first reading ends late", LOST + long + status, {"T494": "4.3"}, "block", "x"),
            ("the first reading ends late, a short command", LOST + status, {"T494": "4.3"}, "block", "x"),
            ("both together end late", LOST + long + status, {"T494": "2.1"}, "block", "xyx"),
            ("both together end late, a short command", LOST + status, {"T494": "2.1"}, "block", "xyx"),
            ("the first asks, the second ends late", LOST + long + KEPT + HUMAN, {"T494": "2.1"}, "block", "xyx"),
            ("no time left before the awk", LOST + long + status, {"T494R": "4.3"}, "block", "x"),
            ("both in time", LOST + long + status, {}, "allow", "xyx"),
            # What the rules need once more is weighed before they start: 200 us a character, here 2.8 s of the 1.7 left.
            ("no time left for the rules once more", LOST + "echo hello world\n" * 800 + status, {"T494R": "2.3"}, "block", "xy"),
            ("a short command needs little", LOST + status, {"T494R": "2.3"}, "allow", "xyx"),
            ("the second text has such a line too: no third reading",
             "cat > p <<EOF\nhello " + B + "\nx\ncat <<'X'\nEOF\n" + status, {}, "allow", "xyx"),
            ("no body is lost: one reading", KEPT + "echo a " + B + "\n b\n" + status, {}, "allow", "xy"),
            ("no line ends in a backslash: no awk", KEPT + long + status, {"T494": "2.1"}, "allow", "x"),
            ("the second reading ends without an answer", LOST + status, {"T494X": "5"}, "block", "xyx")]:
        if name.startswith("main refuses:"):
            cmd = FORCE + NL + LOST
        turns.write_bytes(b"")
        got, n = guard(one, d, cmd, env=env), "".join(turns.read_text("utf-8").split())
        if (got, n) != (want, times):
            bad.append("%s: %s after %s, wanted %s after %s" % (name, got, n, want, times))
        # The second reading of a long command ends at 3 s, that of a short one at 4.
        why, limit = (r.scratch / ("p494-%d.err" % COUNT[0])).read_text("utf-8", "replace"), "limit of %d s" % (4 if "a short command" in name else 3)
        if name.startswith("both together") and limit not in why:
            bad.append("%s: not refused at the %s: %s" % (name, limit, why[:300]))
    # One question: the first reading's own when it asks, else the second's, written once as JSON. (The copy has a rule
    # that asks with a quote in its words, in the second reading alone.)
    def asked(who, cmd):
        got = guard(who, d, cmd)
        out = (r.scratch / ("p494-%d.out" % COUNT[0])).read_text("utf-8")
        return got, json.loads(out)["hookSpecificOutput"]["permissionDecisionReason"] if got == "ask" else ""
    got, why = asked(r, HUMAN + LOST + status)
    if got != "ask" or why.count("is human authority") != 1:
        bad.append("both readings ask: %s, %s" % (got, why))
    head = "\nguard_rules() {\n"
    rule = "\nguard_rule_a_quote() { [ $BASH_SUBSHELL = 0 ] || gr_ask 'say \"x\"'; return 0; }"
    quoting = edited(r, "quoting", [(head, rule + head)])
    got, why = asked(quoting, LOST + status)
    if (got, why) != ("ask", 'UAK_GUARD: say "x"'):
        bad.append("the second reading asks: %s, %s" % (got, why))
    # An awk that fails refuses, and so does one that ends without an answer.
    for how, line in (("fails", "      WM = 128 * N0 + 16384;"), ("is silent", "      WM = 128 * N0 + 16384;")):
        broken = edited(r, "awk-" + how.replace(" ", "-"), [(line, "      exit %d\n%s" % (3 if how == "fails" else 0, line))])
        got = guard(broken, d, LOST + status)
        if got != "block":
            bad.append("the awk %s: %s" % (how, got))
    expect(not bad, "%d wrong answers: %s" % (len(bad), "; ".join(bad)))
    # The reviewer's text of round 2 (as much of it as the gate lets in), the lost body before it and after it. A slower machine may refuse it for its length.
    worst = 0
    for name, cmd in (("before", LOST + "A=b echo hi\n" * 1150 + HUMAN), ("after", "A=b echo hi\n" * 1150 + LOST + HUMAN)):
        for path in ROW_PATHS:
            t = time.monotonic()
            got = guard(r, d, cmd, path)
            took = time.monotonic() - t
            worst = max(worst, took)
            expect(got in ("ask", "block"), "15 KB, the body %s [%s]: %s" % (name, path, got))
            expect(WINDOWS or took < 5, "15 KB, the body %s [%s]: %.1f s" % (name, path, took))   # (Git Bash: seconds of processes)
    return "15 KB in %.1f s at most" % worst


# What the awk of the second reading reads: the constructs that a hostile text is made of.
UNITS = ["a[b ", "a[b", "a[", "a[1]=", "a[1<<2]=x ", "$(a <<'E'\n", "$(a <<'E' \n\tE\n", "\tE\n", "<<'X'\n", "<<'X' ", "<<A ", "<<A\n", "X" + B + "\n",
         "X\n", "E\n", "A\n", "$(", "$((", "((", "))", ")", "(", "`", "$(`", "'", '"', "$'", "${", "}", "$[", "]", "[", "#", " # x", B, B + "\n",
         B + "\n" * 2, "a " + B + "\n", "\t", "\x02", " ", "<", "<<", "<<<", "<<" + B + "\n", "<" + B + "\n", "<<-", "<<'", '<<"', "<<$'", "<<" + B + "E",
         "case x in ", "esac ", "HDEND", "HDENDQQ", "bash <<'X'\n", "cat <<'X' | bash\n", "| ", "|" + " " * 9, "python3", "bash ", "\r\n", "\n", "a",
         "don't\n", "cat > f1 <<'E'\nx " + B + "\nE\n", "x=$(cat <<A\nb " + B + "\n", ";", "&", "git commit -m 'a b c' <<'E'\n", "echo $((1<<2)) "]


def hostile(rnd, size):
    """A text of about size characters made of the constructs the awk reads: a few of them, each many times on end or mixed."""
    use = [rnd.choice(UNITS) for _ in range(rnd.randrange(1, 5))]
    if rnd.random() < 0.3:   # many words of their own instead of one
        use = [u.replace("E", "E%d_" % rnd.randrange(99)).replace("X", "X%d" % rnd.randrange(99)) for u in use for _ in range(20)]
    how, out, n = rnd.randrange(3), [], 0
    head = rnd.choice(("", "", "x=$(", "cat <<Z\n", "bash <<'Z'\n", "cat > q <<Z\n", '"', "$(cat <<'Q'\n"))
    if how == 0:   # one after another, each its share
        out = [u * (size // len(use) // len(u)) for u in use]
    elif how == 1:   # in turn
        out = ["".join(use)] * (size // len("".join(use)))
    else:
        while n < size:
            out.append(rnd.choice(use)); n += len(out[-1])
    return head + "".join(out) + rnd.choice(("", "\nZ\n", "\n\tE\n", "\nX\n", ")", "]=1", "'", "\n"))


def read_awk(r):
    """strip_heredocs alone, as a file to source: (path, its text)."""
    text = (r.package / ".uak" / "bin" / "guard").read_text("utf-8")
    start = text.index("\nstrip_heredocs() {") + 1
    return text[start:text.index("\n}\n", start) + 3]


def awk_alone(r, func, texts, left=4000):
    """(status, answer, seconds) of strip_heredocs TEXT read for each text, with that many milliseconds left."""
    f, out = r.scratch / "strip.sh", []
    f.write_bytes(func.encode("utf-8"))
    for text in texts:
        t = r.scratch / "text"
        t.write_bytes(text.encode("utf-8"))
        script = '. "$1"; gb_l=$3; x=$(cat "$2"; echo .); strip_heredocs "${x%.}" read; rc=$?; printf %s "$cmd"; exit $rc'
        start = time.monotonic()
        got = r.run([r.bash, "-c", script, "_", f.as_posix(), t.as_posix(), str(left)], cwd=r.scratch, allowed=None, timeout=60)
        out.append((got.returncode, got.stdout, time.monotonic() - start))
    return out


def as_payload(text):
    """The text as the guard has it from the payload: a newline, a tab and a CR are two letters, a backslash is one."""
    return text.replace(NL, B + "n").replace("\t", B + "t").replace("\r", B + "r")


# Seconds. The hook is cut at 5; what main refuses at once stays under FAST. (Git Bash: seconds of processes alone.)
IN_TIME, FAST = (10.0, 10.0) if WINDOWS else (5.0, 2.5)


def shape(k, n):
    """The three shapes of the review of round 3, of about n characters: each took the square of the text."""
    return ["echo " + "a[b " * (n // 4) + NL, "$(a <<'E'\n" * (n // 15) + "\tE\n" * (n // 9),
            "cat > q <<Z\n" + "<<'X'\n" * (n // 6) + "X" + B + "\nX\nZ\n"][k]


def a_hostile_text_is_answered_in_time(r):
    """Review of round 3: what main refuses in 0.2 s took 5.5 to 6.8 s or had no answer, as the new awk ran first and took
    the square of the text. The hook is cut at 5 s and the command then runs unread."""
    d, slow = repo(r, "hostile"), []
    main_only = edited(r, "main-only", [('if [ -z "${hdx[1]-}" ]; then', "if false; then")])
    rank = {"allow": 0, "ask": 1, "block": 2}
    def timed(who, cmd, path="short"):
        t = time.monotonic()
        got = guard(who, d, cmd, path)
        return got, time.monotonic() - t
    for k in range(3):
        for kb in (31,) if WINDOWS else (15, 31, 90):
            for where, cmd in (("first", FORCE + NL + LOST + shape(k, kb * 1000)), ("last", LOST + shape(k, kb * 1000) + FORCE + NL)):
                got, took = timed(r, cmd)
                slow.append((took, "shape %d, %d KB, the push %s" % (k + 1, kb, where)))
                expect(got == "block" and took < (FAST if where == "first" else IN_TIME), "%s: %s in %.1f s" % (slow[-1][1], got, took))
    weaker = []
    for seed in range(4 if WINDOWS else 32):
        rnd = random.Random(seed)
        text = hostile(rnd, rnd.choice((300, 2000, 8000, 20000, 31000, 60000, 90000)))
        cmd = [FORCE + NL + LOST + text, LOST + text + NL + FORCE + NL, LOST + text + NL, LOST + text + NL + HUMAN][seed % 4]
        got, took = timed(r, cmd)
        was, _ = timed(main_only, cmd)
        slow.append((took, "seed %d, %d KB" % (seed, len(cmd) // 1000)))
        if rank.get(got, -1) < rank.get(was, 3) or took >= IN_TIME:
            weaker.append("seed %d (%d characters): %s in %.1f s, main %s" % (seed, len(cmd), got, took, was))
    expect(not weaker, "%d wrong: %s" % (len(weaker), "; ".join(weaker)))
    # Past the budget the answer is the sentence for a long command.
    got = guard(r, d, LOST + NL * 6000 + "git status\n")
    why = (r.scratch / ("p494-%d.err" % COUNT[0])).read_text("utf-8", "replace")
    expect(got == "block" and "too long for the guard to read in time" in why, "6,000 empty lines: %s, %s" % (got, why[:200]))
    return "%d texts, the slowest %.1f s: %s" % ((len(slow),) + max(slow))


# A text for each step of the awk and the units it costs, counted by a copy that tells them. A step that is no longer
# counted, or counted less, shows here: a change of these numbers is right only when the awk's steps changed.
COUNTED = [
    ('ls', 544),
    ("E\nE\ncat > p <<'E'\nhello \\\nE\nls", 3771),
    ('cat <<E\'O\'"F \\$x" > p\n\tx\nEOF $x\nls', 3444),
    ('echo aaaaaaaaaaaaaaaaaaaaaaaaaaaaaa \\\n bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb \\\n cccccccc', 6903),
    ('echo $((1<<2)) $((3)) ((4)) ) (x', 2344),
    ('a[1<<2]=x; a[b a[c] <b', 1904),
    ("ls # don't <<'X'", 1496),
    ('x=$(case a in a) b;; esac; cat <<A <<B)\nx\nA\n', 5694),
    ('echo `a $(b` "`c`"', 1432),
    ("cat > p <<A\ndon't cat <<'X'\ny\nX\nz <<'Q' \\\n\\\nA\nls", 5854),
    ('cat > p <<A\nx \\\nA\ny\nA\nls', 4027),
    ("cat > p <<'A'\r\nx\r\nA\r\nls", 2712),
    ("cat > p <<'A'\nx\nA\nls", 2666),
    ("cat > p <<'A' x\r\nx\nA\nls\r\n", 3443),
    ("cat > p <<'A' x\nx\nA\nls\n", 3411),
    ("bash <<'A'\ncat <<'B'\nx\nB\necho 'q\nA\nls", 5384),
    ("$(a <<E\nx \\\n\tE\n$(a <<E\nx\n$(a <<'E'\n", 7127),
    ("ls \\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\\nHDEND HDENDQ <<'X'", 7797),
    ("cat <<-'E' | bash\n\tls\\t$x\n\tE\nls", 3825),
    ("a\x01b\x01c <<'X'\n", 2124),
    ("cat <<'E' \\\n > p\nE\ncat <<\\\nE\n<\\\n<F", 5720),
    ("a <<'E \\\nb'\nx", 2159),
    ('cat > p <<A\n"\nA\nls', 2978),
]


def the_awk_counts_every_step(r):
    """The bound holds by its construction: every loop of the awk of the second reading adds to one counter at each turn,
    every step on a string adds its length, and past 128 units a character, or the time left, the awk ends with status 7."""
    func = read_awk(r)
    expect("function use(n) { if ((W += n) > WM) exit 7 }" in func, "the awk has no counter that ends it")
    code = [x for x in func[func.index("-v left="):func.index("return $?")].splitlines() if not x.strip().startswith("#")]
    loose = []
    for at, line in enumerate(code):
        for m in re.finditer(r"\b(for|while) \(", line):
            # Counted in the loop's own first statement: on its line after the head, or on the next one.
            # (The last loop, that prints the answer, is counted whole before it.)
            if "in X0" not in line[m.start():] and "i0 <= no;" not in line and "use(" not in line[m.start():] + code[at + 1] + code[at + 2]:
                loose.append(line.strip())
    expect(not loose, "loops that count nothing: %s" % "; ".join(loose))
    start = time.monotonic()
    texts = [hostile(random.Random(1000 + k), 60000) for k in range(12 if WINDOWS else 120)]
    texts = [t if k % 3 == 0 else as_payload(t) for k, t in enumerate(texts)]
    got = awk_alone(r, func, texts)
    worst, over = max(x[2] for x in got), sum(x[0] == 7 for x in got)
    odd = [k for k, x in enumerate(got) if x[0] not in (0, 7) or (x[1] == "") != (x[0] == 7)]
    expect(not odd, "no answer and no refusal for the seeds %r" % odd[:5])
    expect(over >= (1 if WINDOWS else 12), "only %d of the hostile texts passed the budget" % over)
    expect(worst < IN_TIME, "a hostile text of %d KB took the awk %.1f s" % (len(texts[0]) // 1000, worst))
    # 6,000 empty lines take about 200 units a character: over the 128, with time left for them.
    empty = awk_alone(r, func, [as_payload(NL * 6000)])[0][0]
    expect(empty == 7, "6,000 empty lines: status %d" % empty)
    told = func.replace('if (!df) { print "="; exit }', "").replace('print "+"', "").replace("print x0 }", "}; print W")
    expect(told.count("print W") == 1, "the awk's answer was not found")
    # The time left is a bound too: a millisecond of it pays for 2,500 units. That is 73 % of the slowest speed measured
    # (busybox, on lines of here-documents: 3,421), so a text gets the milliseconds its units take there, and not one less.
    plain = as_payload(LOST + "echo hello world\n" * 900)
    units = int(awk_alone(r, told, [plain])[0][1])
    left = [awk_alone(r, func, [plain], n)[0][0] for n in (4000, units // 2500 + 1, units // 2500 - 1, 0)]
    expect(units > 500000 and left == [0, 0, 7, 7], "%d units with 4000, %d, %d and 0 ms left: %r" % (units, units // 2500 + 1, units // 2500 - 1, left))
    # No pattern there is made from a string: busybox compiles such a one again at each call, 0.15 ms that no unit counts.
    made = re.findall(r"(?:~ *|sub\(|match\([^/;]*?, *)(?![/ (])[A-Za-z]\w*", " ".join(code))
    expect(not made, "patterns made from a string: %r" % made)
    wrong = []
    # The awk of Git Bash drops a CR before a newline as it reads: there the rows with one are the rows after them.
    pins = [c for c in COUNTED if not (WINDOWS and "\r\n" in c[0])]
    for (text, units), (rc, said, _) in zip(pins, awk_alone(r, told, [c[0] for c in pins])):
        if (rc, said.strip()) != (0, str(units)):
            wrong.append("%r: status %d, %s units, not %d" % (text[:60], rc, said.strip(), units))
    expect(not wrong, "%d of the texts count otherwise: %s" % (len(wrong), "; ".join(wrong)))
    return "%d hostile texts of 60 to 120 KB, the slowest %.1f s, %d over the budget; %d texts counted (%.0f s)" % (
        len(texts), worst, over, len(pins), time.monotonic() - start)


def too_long_at_once(r, d, cmd, env=None):
    """None when the guard refuses the command for its length before it reads it, else what it did."""
    t = time.monotonic()
    got = guard(r, d, cmd, env=env)
    took = time.monotonic() - t
    why = (r.scratch / ("p494-%d.err" % COUNT[0])).read_text("utf-8", "replace")
    if got == "block" and "too long for the guard to read in time" in why and took < FAST:
        return None
    return "%s in %.1f s: %s" % (got, took, why[:200])


CRLF = "cat <<'EOF' > p\r\nhello\r\nEOF\r\n"
ASKED = "`which git` push " + "--force\n"


def review(k, n):
    """The two texts of the review of round 4, of about n characters: main asks about them early, for it takes the rest for
    a body; the second reading read it, and no clock stopped what it cost."""
    return ASKED + CRLF + ["<<A|x\nA\n" * ((n - 90) // 10), "bash <<'Z'\n" + "'" * (n - 100) + "\nZ"][k] + "\ngit status\n"


def counting(r, turns, more=()):
    """A copy that says which awk of strip_heredocs runs (e the small one, y the second reading's) and each reading (x)."""
    say = lambda c: "echo %s >> '%s'" % (c, turns.as_posix())
    loop = '  [ -z "$SEGS" ] || while IFS= read -r seg; do\n    ((SECONDS<gb_end)) || too_late\n    w=$seg;'
    small, big = '  if [ "${2:-}" = ends ]; then\n', '  if [ -n "${2:-}" ]; then\n'
    return edited(r, "counting", [(loop, "  %s\n%s" % (say("x"), loop)), (small, small + "    %s\n" % say("e")), (big, big + "    %s\n" % say("y"))] + list(more))


def a_long_command_with_a_lost_body_is_refused_at_once(r):
    """Review of round 4: at 48 to 82 KB the second reading took 5 to 13 s with a slow awk, where main asked in 0.3 to 2.3 s.
    Over GATE characters the guard starts neither the awk of the second reading nor the rules once more."""
    d, turns, bad = repo(r, "gate"), r.scratch / "gate-turns", []
    for k in (0, 1):
        for kb in (48, 82) if WINDOWS else (48, 70, 76, 80, 82, 120):
            wrong = too_long_at_once(r, d, review(k, kb * 1000))
            if wrong:
                bad.append("the review's text %d, %d KB: %s" % (k + 1, kb, wrong))
    # The gate itself, to the character, and which awks and readings run on its two sides.
    if '" = ends ]; then' not in (r.package / ".uak" / "bin" / "guard").read_text("utf-8"):
        raise Failure("no awk asks whether a body is lost before the gate; %s" % "; ".join(bad))
    # At the gate the rules start once more only with 3.3 of the 4 s left, which a busy machine may not have: this copy, which
    # counts, asks for less. two_readings_have_one_budget holds what the guard itself asks for.
    one = counting(r, turns, [('[ "$((${#cmd} / 5))" -le "$gb_l" ]', '[ "$((${#cmd} / 50))" -le "$gb_l" ]')])
    def sized(n, body=LOST):
        text = body + "echo hello world\n" * 900 + "git status "
        return text + "a" * (n - len(as_payload(text)))
    for name, cmd, want, times in [
            ("GATE characters", sized(GATE), "allow", "xyx"), ("one more", sized(GATE + 1), "block", "e"),
            ("1 KB more", sized(GATE + 1000), "block", "e"), ("1 KB more, a push first", FORCE + NL + sized(GATE + 1000), "block", "e"),
            ("1 KB more, CRLF", sized(GATE + 1000, CRLF), "block", "e"),
            ("1 KB more, no body lost", sized(GATE + 1000, KEPT + "echo a " + B + "\n b\n"), "allow", "ex"),
            ("1 KB more, no such line", sized(GATE + 1000, KEPT), "allow", "x")]:
        turns.write_bytes(b"")
        got, n = guard(one, d, cmd), "".join(turns.read_text("utf-8").split())
        if (got, n) != (want, times):
            bad.append("%s: %s after %s, wanted %s after %s" % (name, got, n, want, times))
    # A small awk that fails, or says nothing, refuses.
    for how, line in (("fails", 'BEGIN { print "kept"; exit 3 } '), ("is silent", "BEGIN { exit } ")):
        head = "awk 'BEGIN { RS = \"\\001\"; b = sprintf"
        broken = edited(r, "ends-" + how.replace(" ", "-"), [(head, "awk '" + line + head[5:])])
        got = guard(broken, d, sized(GATE + 1000, KEPT + "echo a " + B + "\n b\n"))
        if got != "block":
            bad.append("the small awk %s: %s" % (how, got))
    # The same asked of the programs: an awk that writes down its arguments stands in the place of the real one. (On
    # Windows none can: Git Bash starts awk.exe. The copy above counts there.)
    if not WINDOWS:
        at, log = r.scratch / "awk-in-between", r.scratch / "awk-calls"
        at.mkdir()
        (at / "awk").write_text('#!/bin/sh\ncase "$*" in *left=*) echo call >> \'%s\';; esac\nexec %s "$@"\n' % (log, shutil.which("awk")), "utf-8")
        (at / "awk").chmod(0o755)
        for n, calls in ((GATE - 1000, 1), (GATE + 1000, 0)):
            log.write_text("", "utf-8")
            guard(r, d, sized(n), env={"PATH": "%s:%s" % (at, os.environ["PATH"])})
            if len(log.read_text("utf-8").split()) != calls:
                bad.append("%d characters: %d calls of the second reading's awk, not %d" % (n, len(log.read_text("utf-8").split()), calls))
    # Just under the gate: the worst shapes of the reviews of rounds 3 and 4.
    slow = []
    for name, f in [("shape %d" % (k + 1), lambda n, k=k: LOST + shape(k, n)) for k in range(3)] + [("review %d" % (k + 1), lambda n, k=k: review(k, n)) for k in (0, 1)]:
        n = GATE - 1000
        while len(as_payload(f(n))) > GATE - 1000:
            n -= 100
        for path in ROW_PATHS:
            t = time.monotonic()
            got = guard(r, d, f(n), path)
            slow.append((time.monotonic() - t, "%s [%s]" % (name, path)))
            if got not in rank_of or slow[-1][0] >= UNDER:
                bad.append("%s, %d characters: %s in %.1f s" % (slow[-1][1], len(as_payload(f(n))), got, slow[-1][0]))
    # Texts on both sides of the gate, the same each time: none weaker than main's reading, all in time.
    main_only = edited(r, "gate-main-only", [('if [ -z "${hdx[1]-}" ]; then', "if false; then")])
    over = 0
    for seed in range(3 if WINDOWS else 30):
        rnd = random.Random(7000 + seed)
        text = LOST + hostile(rnd, rnd.randrange(GATE - 3000, GATE + 1500)) + rnd.choice((NL, NL + FORCE + NL, NL + HUMAN))
        t = time.monotonic()
        got = guard(r, d, text)
        took = time.monotonic() - t
        was = guard(main_only, d, text)
        slow.append((took, "seed %d" % seed))
        long = len(as_payload(text)) > GATE
        over += long
        if rank_of.get(got, -1) < rank_of.get(was, 3) or took >= UNDER or (long and got != "block"):
            bad.append("seed %d, %d characters: %s in %.1f s, main %s" % (seed, len(as_payload(text)), got, took, was))
    expect(not bad, "%d wrong: %s" % (len(bad), "; ".join(bad)))
    expect(WINDOWS or 5 <= over <= 25, "%d of the seeded texts are over the gate" % over)
    return "%d timed, the slowest %.1f s: %s; %d seeded texts over the gate" % ((len(slow),) + max(slow) + (over,))


rank_of = {"allow": 0, "ask": 1, "block": 2}
UNDER = 10.0 if WINDOWS else 4.0


def a_long_command_that_loses_no_body_is_read_as_before(r):
    """Over the gate: the answers of main's reading for ordinary commands with a line that ends in a backslash, and no
    command that bash runs after a body is let through."""
    d = repo(r, "over")
    main_only = edited(r, "over-main-only", [('if [ -z "${hdx[1]-}" ]; then', "if false; then")])
    page = "<p class=\"x\">don't run " + FORCE + " " + B + "\n  here</p>\n"
    make = "all: a.o " + B + "\n\tb.o\n\techo 'x' > y\n"
    prose = "- the parser reads a word, then " + B + "\n  the `next` one; it's in f(x)\n"
    many = lambda line, n: line * (n // len(line))
    ordinary = [
        ("a page", "cat > index.html <<'HTML'\n" + many(page, 30000) + "HTML\n"),
        ("a Makefile, <<-", "cat > Makefile <<-'EOF'\n" + many(make, 20000) + "\tEOF\nmake -n\n"),
        ("a message in $( )", "git add -A && git commit -m 'a title' -m \"$(cat <<'EOF'\n" + many(prose, 18000) + "EOF\n)\"\n"),
        ("a pull request", "gh pr create --title \"a 'b' c\" --body \"$(cat <<'EOF'\n" + many(prose, 18000) + "EOF\n)\" --base main\n"),
        ("a script of its own around it", "# it's the build\ncd \"$(dirname \"$0\")\"\nnpm run build -- --a " + B + "\n  --b 'c d'\nif [ -f x ]; then\n"
         "cat > \"$x\" <<EOF2\n" + many("a plain line " + B + "\n of $x\n", 20000) + "EOF2\nfi\nawk '{\n print \"a\" }' f\n"),
        ("a script written, with a here-document in it", "cat > run <<'OUT'\ncat <<'EOF'\n" + many(page, 18000) + "EOF\nOUT\nls\n"),
        ("read by a shell", "bash <<'OUT'\ncat > y <<'EOF'\n" + many(prose, 18000) + "EOF\nls " + B + "\n -l\nOUT\n")]
    bad, n = [], 0
    for name, text in ordinary[:2] if WINDOWS else ordinary:
        for end in ("git status\n", FORCE + NL, HUMAN):
            got, was = guard(r, d, text + end), guard(main_only, d, text + end)
            n += 1
            # (at most 31 KB, but a slow machine may take main's own reading over its time)
            if got != was or was not in rank_of or (end[:5] == "git s" and was != "allow"):
                bad.append("%s, then %s: %s, main %s" % (name, end[:12], got, was))
    # Every shape after 17 KB of a body that ends well.
    before, ran = "cat > q0 <<'Q0'\n" + many("a line of plain text " + B + "\n and more\n", GATE + 600) + "Q0\n", 0
    for name, text in shapes()[::8] if WINDOWS else shapes():
        if (WINDOWS and "CRLF" in name) or not bash_runs_it(r, name, text):
            continue
        ran += 1
        got = guard(r, d, before + text.replace("@", FORCE))
        if got != "block":
            bad.append("%s, over the gate: %s" % (name, got))
    expect(not bad, "%d wrong: %s" % (len(bad), "; ".join(bad)))
    expect(ran >= (4 if WINDOWS else 30), "bash ran only %d of the shapes" % ran)
    return "%d ordinary commands, %d shapes" % (n, ran)


# Lines of a command and of a body for plain_command, most of them ordinary.
LINES = ["ls -l", "echo 'a b'", 'echo "a $x b"', 'echo "$(pwd)"', 'cd "$(dirname "$0")"', "# a note", "git add x " + B + "\n  y", "echo a " + B + "\n# b",
         "echo 'multi\nline'", 'echo "multi\nline"', "echo $((1+2))", "((a++))", "x=${y:-z}", 'x="${y:-a b}"', "echo $'a" + B + "'b'", "if [ -f x ]; then", "fi",
         "a[1]=2", "echo `ls`", "echo " + B + "'", "echo " + B + '"a', 'echo "a ' + B + '" b"', "echo a#b", "x='a " + B + "'", 'echo "it\'s"', "echo '\"'",
         "case x in a) ls;; esac", "echo a " + B * 2, "cat <<<x", "echo $((1<<3))", "echo \"a <<'E' b\"", "echo 'a <<E'", "# see <<'E'", "(ls)", "echo $# ${#x}",
         'x="$(echo \'a\')"', 'x="$(echo "a\'b")"', 'echo "cost $"', 'echo "$\'a\'"', "echo $[1+2]", "\tls"]
BODY = ["a line", "don't", 'say "hi', "a " + B, "b" + B * 2, "cat <<'X'", "X", "E", "\tE", "EOF", " EOF", "EOFx", "# x", "`y`", "$(z", '<< "q"', ""]


def plain_command(rnd):
    out, pick = [], rnd.choice
    for _ in range(rnd.randrange(1, 6)):
        if rnd.random() < 0.5:
            out.append(pick(LINES))
            continue
        end, dash = pick(("E", "EOF", "X", "END OF", "1")), pick(("", "", "-"))
        before = pick(("cat > f ", "cat ", "bash ", "ssh h ", "git commit -F - ", 'git commit -m "$(cat ', "x=$(cat ", "# x ", "echo \"a\" 'b' && cat ", "echo 'a",
                       "[ -f x ] && cat ", "a[1", "$((1", "("))
        after = "" if "$(" in before else pick(("", "", " > g", " | tee x", " | bash", " && ls", " # c", " 'a b'", " 'a", " " + B + "\n > p", ")"))
        out.append(before + "<<" + dash + pick(("'%s'", "'%s'", '"%s"', B + "%s", "%s")) % end + after)
        out += [pick(BODY) + (pick((B, " " + B)) if rnd.random() < 0.2 else "") for _ in range(rnd.randrange(5))]
        if rnd.random() < 0.95:
            out.append(("\t" if dash and rnd.random() < 0.7 else "") + end)
        if "$(" in before:
            out.append(pick((')"', ')" && ls', " )\"", ")\"'x", ")")) if '"' in before else ")")
    return NL.join(out) + NL


# One text for each thing that the small awk does not take for plain sight: it says lost, and kept with that check removed.
NOT_PLAIN = [
    'echo "a\n$(x) c"\n"\ncat > p <<\'E\'\nx\nE\n',
    "echo $'a\\'b\ncat > p <<'E'\nx\nE\n",
    "bash <<'O'\ncat > q <<'E'\nx\nE\necho 'a\nO\nb'\n",
    "cat <\\\n<'E'\nx\nE\n",
    "cat << \nx\n\ncat > p <<'E'\nx\nE\n",
    "cat > p <<E'F'\nx\nE\nEF\n",
    "echo $(((1)) <<'E' )\nx\nE\n",
    "echo $(((1))\ncat > p <<'E'\nx\nE\n",
    "( (a; echo $((1)) ) ); ((2\ncat > p <<'E'\nx\nE\n",
    'bash -c "$(cat <<\'E\'\ncat <<\'X\'\nX\nE\n)"\necho "\n',
    'git commit -m "$(cat <<\'E\'\nx\nE\n)\nb"\necho "\n',
    'echo \'a -m "$(cat <<\'E\'\nx\nE\n)" \'\n',
    "echo 'a <<'E' b' c\nx\nE\n",
    'echo "a\n$(x "b") c"\ncat > p <<\'E\'\nx\nE\n',
    "echo a \\\n# b\ncat > p <<'E'\nx\nE\n",
    "echo $'a\\'b'\ncat > p <<'E'\nx\nE\n",
    "echo ${a:-b\nc}\ncat > p <<'E'\nx\nE\n",
    "echo `ls\n`\ncat > p <<'E'\nx\nE\n",
    "echo $[1\n+2]\ncat > p <<'E'\nx\nE\n",
    "((a = 1\n+2))\ncat > p <<'E'\nx\nE\n",
    'echo "$(a\nb)"\ncat > p <<\'E\'\nx\nE\n',
    "cat > p <<'E'\nx\nE\nbash <<'O'\ncat > q <<'E'\nx\nE\necho 'a\nO\n",
    "bash <<'O'\ncat > q <<'E'\nx\nE\necho a \\\nO\n",
    "cat > p <<'E'\nx\nE\nls\r\n",
    "echo a <\\\ncat > p <<'E'\nx\nE\n",
    "cat <<'E' <<'F'\nx\nE\nF\n",
    "cat > p <<'E' \\\n -\nx\nE\n",
    "echo a \\\ncat > p <<'E'\nx\nE\n",
    "echo 'a\n<<'E'\nE\n",
    "cat > p <<'E F'\nx\nE F\n",
    "cat > p <<'E'F\nx\nEF\n",
    "cat > p \\<<'E'\nx\nE\n",
    "cat <<<'E'\nE\n",
    "echo 'a <<'E'\nx\nE\n'",
    'echo "a $(cat <<\'E\'\nx\nE\n)"\n',
    'echo \'a\' "b" \'c -m "$(cat <<\'E\'\nx\nE\n)"\n',
    "echo $((1 <<'E' ))\nx\nE\n",
    "a[1 <<'E' ]=2\nx\nE\n",
    "echo a # b <<'E'\nx\nE\n",
    "# b <<'E'\nx\nE\n",
    "cat <<'E' 'a\nx\nE\n'\n",
    "cat > p <<'E'\nx\n",
    "cat > p <<'E'\nx \\\nE\n",
    "cat > p <<E\ncat <<'X'\nE\nx\nX\n",
    'x="$(cat <<\'E\' | bash\nE\n)"',
    'git commit -m "$(cat <<\'E\'\nx\nE\n) and"\n',
    'git commit -m "$(cat <<\'E\'\nx\nE\n)" <<\'F\'\nF\n',
    'git commit -m "$(cat <<\'E\'\nx\nE\n)" <\\\n<\'F\'\nF\n',
    'git commit -m "$(cat <<\'E\'\nx\nE\n)" a\r\n',
    "cat > p <<'E'\nx\nE\necho 'a\n",
    'bash -c "$(cat <<\'E\'\ncat <<\'X\'\nE\n)"\n',
    "a\x01b\ncat > p <<'E'\nx\nE\n",
    "cat > p <<'O'\nE\nO\nbash <<'O'\ncat <<'E'\nO\nE\n",
    "".join("bash <<'O%d'\n" % k for k in range(6)) + "".join("O%d\n" % k for k in range(5, -1, -1))]


def the_small_awk_never_misses_a_lost_body(r):
    """Where the small awk says that no body is lost, the awk of the second reading finds none either: 900 short texts,
    where both can be asked. And it is quick on 120 KB of anything."""
    func = read_awk(r)
    expect("= ends ]" in func, "no awk asks whether a body is lost before the gate")
    texts = [plain_command(random.Random(k)) for k in range(50 if WINDOWS else 800)]
    texts += [t.replace("@", "ls") for _, t in shapes()[:: 4 if WINDOWS else 1]] + [some_command(random.Random(k)).replace("@", "ls") for k in range(5 if WINDOWS else 150)]
    texts = [t for t in texts if "<<" in t and "\r" not in t] + NOT_PLAIN
    at = r.scratch / "small"
    at.mkdir()
    (at / "strip.sh").write_bytes(func.encode("utf-8"))
    for k, t in enumerate(texts):
        (at / str(k)).write_bytes(as_payload(t).encode("utf-8"))
    script = ('. "$1/strip.sh"; gb_l=9999; k=0; while [ $k -lt $2 ]; do x=$(cat "$1/$k"; echo .); x=${x%.}; strip_heredocs "$x" ends; e=$cmd; '
              'strip_heredocs "$x" read; echo "$e ${cmd%"${cmd#?}"}"; k=$((k+1)); done')
    got = r.run([r.bash, "-c", script, "_", at.as_posix(), str(len(texts))], cwd=r.scratch, allowed=None, timeout=170).stdout.splitlines()
    expect(len(got) == len(texts), "%d answers for %d texts" % (len(got), len(texts)))
    missed = [t for t, g in zip(texts, got) if g not in ("kept =", "lost =", "lost +")]
    expect(not missed, "%d lost bodies missed: %r" % (len(missed), missed[:4]))
    plain = [t for t, g in zip(NOT_PLAIN, got[-len(NOT_PLAIN):]) if not g.startswith("lost")]
    expect(not plain, "%d taken for plain: %r" % (len(plain), plain[:4]))
    kept = got.count("kept =")
    expect(kept >= (2 if WINDOWS else 50), "only %d of the texts keep their bodies" % kept)
    slow = (0.0, "")
    for unit in UNITS[::9] if WINDOWS else UNITS + ["' '", B + ";", "'q' ", '"$(a)"', "$x"]:
        (at / "long").write_bytes(as_payload(KEPT + "echo a " + B + "\n b\n" + unit * (120000 // len(unit))).encode("utf-8"))
        t = time.monotonic()
        said = r.run([r.bash, "-c", '. "$1/strip.sh"; strip_heredocs "$(cat "$1/long")" ends; echo "$cmd"', "_", at.as_posix()], cwd=r.scratch,
                     allowed=None, timeout=60).stdout.strip()
        slow = max(slow, (time.monotonic() - t, unit))
        expect(said in ("kept", "lost") and slow[0] < FAST, "120 KB of %r: %r in %.1f s" % (unit, said, slow[0]))
    return "%d texts, %d of them kept; 120 KB in %.1f s at most (%r)" % (len(texts), kept, slow[0], slow[1])


TESTS = [a_command_after_a_body_ending_in_a_backslash_is_read, an_unquoted_body_still_joins,
         ordinary_bodies_answer_as_before, two_readings_have_one_budget, a_hostile_text_is_answered_in_time,
         the_awk_counts_every_step, a_long_command_with_a_lost_body_is_refused_at_once,
         a_long_command_that_loses_no_body_is_read_as_before, the_small_awk_never_misses_a_lost_body]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case")
    args = parser.parse_args()
    ok_all = True
    with tempfile.TemporaryDirectory(prefix="uak-guard-heredoc-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        for test in TESTS:
            if args.case and test.__name__ != args.case:
                continue
            t = time.monotonic()
            try:
                print("PASS %s (%s; %.1f s)" % (test.__name__, test(runner), time.monotonic() - t), flush=True)
            except (Failure, AssertionError, subprocess.TimeoutExpired, OSError) as exc:
                ok_all = False
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:6000]), flush=True)
    print("GUARD_HEREDOC_BACKSLASH_RESULT %s (%d guard calls)" % ("PASS" if ok_all else "FAIL", COUNT[0]))
    return 0 if ok_all else 1


if __name__ == "__main__":
    raise SystemExit(main())
