#!/usr/bin/env python3
"""UAK-494: the guard reads what follows a here-document whose body ends in a backslash. Why (2026-12-24, main
e5b8caecf): the guard joined every line that ends in a backslash with the next one before it looked for the end of a
here-document. With a quoted delimiter the shell joins nothing, so a body whose last line ends in a backslash lost its
end in the guard's reading, and the command after it was taken for text: a forced push there was allowed.

After: a command with a line that ends in a backslash or a CR is read twice, as before and as the shell reads its
here-documents (a delimiter quoted in part, with the CR of a CRLF command, after <<-, the second one of a line, one
inside a body that a shell reads), and the stronger answer is the guard's. Any other command is read as before.

Where a body ends is asked of bash itself: each shape is run in a throwaway folder with `echo MARK` in the place of the
dangerous command, and the guard must refuse the command exactly where bash prints MARK. The dangerous command is only
ever text given to the guard. Every row is read twice: as Linux reads it, and with UAK_TEST_SHORT=0, the path bash 3.2
(macOS) always takes. On Windows each row is read once."""
import argparse
import copy
import json
import os
import random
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
    # 60 KB of a body, plain and with a backslash at the end of every line, answered inside the hook's 5 s.
    worst = 0
    for tail in ("", " " + B):
        line = "  const row = items[0] || other;" + tail + NL
        body = line * (60000 // len(line))
        for path in ROW_PATHS:
            for after, want in (("git status", "allow"), (FORCE, "block")):
                t = time.monotonic()
                got = guard(r, d, "cat > app.js <<'EOF'\n" + body + "EOF\n" + after + NL, path)
                took = time.monotonic() - t
                worst = max(worst, took)
                expect(got == want, "60 KB, lines end in %r, then %s [%s]: %s, wanted %s" % (tail, after, path, got, want))
                expect(took < 5, "60 KB, lines end in %r [%s]: %.1f s" % (tail, path, took))
    return "%d answers, 60 KB in %.1f s at most" % (n, worst)


def two_readings_have_one_budget(r):
    """Review of round 2: the rules run twice for such a command, and each run had the time of a whole one, so 24 KB took
    over the 5 s of the hook, which then lets the command run unread. A copy of the guard waits before it reads the
    segments and counts the readings: the clock goes on from one to the other, also in the subshell of the first."""
    d = repo(r, "budget")
    slow = r.scratch / "slow"
    shutil.copytree(str(r.package / ".uak" / "bin"), str(slow / ".uak" / "bin"))
    g, turns = slow / ".uak" / "bin" / "guard", r.scratch / "turns"
    text, loop = g.read_text("utf-8"), '  [ -z "$SEGS" ] || while IFS= read -r seg; do\n    ((SECONDS<gb_end)) || too_late\n    w=$seg;'
    first, read = "    hdx[1]=1\n", '        strip_heredocs "$c" read; r=$cmd\n'
    for line in (loop, first, read):
        expect(text.count(line) == 1, "a line of the guard was not found: %s" % line)
    text = text.replace(loop, "  echo x >> '%s'; sleep ${T494:-0}\n%s" % (turns.as_posix(), loop))
    text = text.replace(first, first + "    sleep ${T494R:-0}\n").replace(read, "        echo y >> '%s'\n%s" % (turns.as_posix(), read))
    g.write_bytes(text.encode("utf-8"))
    one = copy.copy(r)
    one.package = slow
    lost, kept = "cat > p <<'EOF'\nhello " + B + "\nEOF\n", "cat > p <<'EOF'\nhello\nEOF\n"
    human, long = "UAK_" + "HUMAN=Ana bash .uak/bin/uak plan\n", "echo hello\n" * 120
    bad = []
    for name, cmd, wait, want, times in [
            ("the first reading ends late", lost + long + "git status\n", "4.3", "block", 1),
            ("the first reading ends late, a short command", lost + "git status\n", "4.3", "block", 1),
            ("both together end late", lost + long + "git status\n", "2.1", "block", 2),
            ("both together end late, a short command", lost + "git status\n", "2.1", "block", 2),
            ("the first asks, the second ends late", lost + long + human, "2.1", "block", 2),
            ("both in time", lost + long + "git status\n", "0", "allow", 2),
            ("no line ends in a backslash: one reading", kept + long + "git status\n", "2.1", "allow", 1)]:
        turns.write_bytes(b"")
        got = guard(one, d, cmd, env={"T494": wait})
        n = turns.read_text("utf-8").count("x")
        if (got, n) != (want, times):
            bad.append("%s: %s after %d readings, wanted %s after %d" % (name, got, n, want, times))
    # No time left before the awk that writes the command as bash reads it: it does not start.
    turns.write_bytes(b"")
    got = guard(one, d, lost + "echo hello\n" * 500 + "git status\n", env={"T494R": "4.3"})
    if (got, turns.read_text("utf-8")) != ("block", ""):
        bad.append("late before the first awk: %s, %r" % (got, turns.read_text("utf-8")))
    expect(not bad, "%d wrong answers: %s" % (len(bad), "; ".join(bad)))
    # The reviewer's text, the lost body before it and after it. A slower machine may refuse it for its length.
    worst = 0
    for name, cmd in (("before", lost + "A=b echo hi\n" * 2000 + human), ("after", "A=b echo hi\n" * 2000 + lost + human)):
        for path in ROW_PATHS:
            t = time.monotonic()
            got = guard(r, d, cmd, path)
            took = time.monotonic() - t
            worst = max(worst, took)
            expect(got in ("ask", "block"), "24 KB, the body %s [%s]: %s" % (name, path, got))
            expect(WINDOWS or took < 5, "24 KB, the body %s [%s]: %.1f s" % (name, path, took))   # (Git Bash: seconds of processes)
    return "24 KB in %.1f s at most" % worst


TESTS = [a_command_after_a_body_ending_in_a_backslash_is_read, an_unquoted_body_still_joins,
         ordinary_bodies_answer_as_before, two_readings_have_one_budget]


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
