#!/usr/bin/env python3
"""UAK-485: the guard refuses a command too long for it to read in time, before its first pattern, and no pattern that
check_bash runs over a whole command is a square under bash 3.2.
Why (2026-12-23, main 857fa314c): the hook is cut at 5 s and the harness then runs the command unread, so every rule
falls with one long line. 30,000 blank lines took 6.3 s on Linux; under bash 3.2 16 KB of `${x}` took 4.6 s and a
here-document of a shell script of 9 KB took 6 s, in one glob with four stars.

The limits: 131,072 bytes and 8,000 separators; 65,536 and 4,000 under bash 3.2. Rows for bash 3.2 run where one is
found (macOS: /bin/bash, or the bash of the PATH) and are named as skipped elsewhere. Every command is only shown to the
guard (a JSON payload on stdin, from a file) in a throwaway Git folder, never run. A time is the best of three tries."""
import argparse
import json
import os
import random
import re
import shutil
import signal
import subprocess
import tempfile
import time
from pathlib import Path

from test_hack import Runner, expect, resolve_binary
from test_v592 import bash_payload, processes

BLOCK, ALLOW = 2, 0
WINDOWS = os.name == "nt"
NL = "\n"
# The hook has 5 s. A Windows runner starts each program slowly, so its rows hold the order of the times, not the 4 s.
AT_LIMIT, OVER = (10.0, 5.0) if WINDOWS else (4.0, 1.0)
LIMITS = {3: (65536, 4000), 4: (131072, 8000)}   # bash 3.2; bash 4 and later: (bytes, separators)
READ_SHORT = {} if WINDOWS else {"UAK_TEST_SHORT": "0"}
GIT, PUSH = "gi" + "t", "pu" + "sh"
SCRIPT_LINE = '%s -C "$r" log -1; f_1 "${a_b}" | sed "s/x/y/"' % GIT + NL
MD_LINE = "- The parser reads a word_a, {then} the `next` one; see [the plan](docs/plan.md) & more." + NL
PY_LINE = 'def f_1(a, b=None): return {"k_1": a, "n": [b, "x y"]}  # a note' + NL
FORCED = "forced push rewrites shared history"
COUNT = [0]


def shells(r):
    """The shells the rows run under: (path, its limits, a name). The second list: what is not here."""
    def major(path):
        out = r.run([path, "-c", "echo ${BASH_VERSINFO[0]}"], cwd=r.scratch, allowed=None).stdout.strip()
        return int(out) if out.isdigit() else 0
    found = {}
    for path in (r.bash, "/bin/bash"):
        if not WINDOWS or path == r.bash:
            if path == r.bash or os.path.exists(path):
                found.setdefault(3 if major(path) < 4 else 4, path)
    return [(p, LIMITS[k], "bash 3.2" if k == 3 else "bash 4+") for k, p in sorted(found.items())]


def skipped(r):
    names = [s[2] for s in shells(r)]
    return "" if "bash 3.2" in names else "; SKIPPED: the rows for bash 3.2 (no bash 3 on this machine)"


def folder(r):
    d = r.scratch / "t485-repo"
    if not d.exists():
        d.mkdir()
        r.g(d, "init", "-q")
    return d


def ask(r, shell, cmd, env=None, tool="Bash", ascii=True):
    """(exit code, stdout, stderr, seconds) of `guard bash claude` for the command (ascii: a letter over 127 as \\uNNNN)."""
    COUNT[0] += 1
    src = r.scratch / ("t485-%d.json" % COUNT[0])
    src.write_bytes(json.dumps({"session_id": "uak485", "tool_name": tool, "tool_input": {"command": cmd}}, ensure_ascii=ascii).encode())
    effective = dict(r.env, **(env or {}))
    argv = [shell, (r.package / ".uak" / "bin" / "guard").as_posix(), "bash", "claude"]
    start = time.monotonic()
    with open(src, "rb") as stdin:
        got = subprocess.Popen(argv, stdin=stdin, cwd=folder(r), env=effective, stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, start_new_session=not WINDOWS)
        try:
            out, err = got.communicate(timeout=20)
        except subprocess.TimeoutExpired:   # with its awk, which would go on alone
            got.kill() if WINDOWS else os.killpg(got.pid, signal.SIGKILL)
            got.communicate()
            return None, "", "no answer in 20 s", 20.0
    seconds = time.monotonic() - start
    src.unlink()
    return got.returncode, out.decode("utf-8", "replace"), err.decode("utf-8", "replace"), seconds


def timed(r, shell, cmd, bound, env=None):
    best = None
    for _ in range(3):
        got = ask(r, shell, cmd, env)
        if best is None or got[3] < best[3]:
            best = got
        if best[3] <= bound or got[0] is None:
            break
    return best


LATE = "it did not come to its end within the guard's own limit of "      # (a loop looked at the clock)
WOULD = "it would not come to its end within the guard's own limit of "   # (the next step does not fit in the time left)


def late(rc, out, err, s):
    """The guard's own clock ran out, or its next step did not fit, so only where the reading is slow: it has 4 s for a
    text of over 1,000 characters; where only whole seconds are counted (macOS) it may stop up to 1 s earlier."""
    return rc == BLOCK and not out and (s >= 2.8 and LATE in err or s >= 1.0 and WOULD in err) and len([x for x in err.splitlines() if "UAK_GUARD" in x]) == 1


def fill(piece, n):
    return (piece * (n // len(piece) + 1))[:n]


def here_doc(line, size):
    return "cat > out.txt <<'EOF'" + NL + line * (size // len(line)) + "EOF"


def sent(cmd):
    """The bytes the guard counts: the payload's text of the command, where a newline is the two letters \\n."""
    return len(cmd.encode("utf-8")) + cmd.count(NL)


def separators(cmd):
    return len(re.findall(r"[;&|<>()`\n]", cmd))


# Each shape is a command of exactly n separators (first list) or n bytes (second list). The shapes of the first list
# and `${x}` were measured on main; the others are texts on which a glob of check_bash was a square, or a cube, under
# bash 3.2: the first word of the glob again and again, never its last. Each is over 4,096 bytes at the lower limit (a
# shorter command is not counted: 4,000 of ; took 0.9 s under bash 3.2).
BY_SEPARATORS = [
    ("blank lines", lambda n: GIT + " status" + NL * n + "ls"),
    ("; in a message", lambda n: GIT + ' commit -m "' + "a" * 100 + ";" * n + '"'),
    ("; true", lambda n: GIT + " status" + "; true" * n),
    ("<.", lambda n: GIT + " status " + "<." * n),
    ("| s", lambda n: "ls " + "| s " * n),
    ("<<", lambda n: "cat " + "a" * 100 + " " + "<<" * (n // 2) + "<" * (n % 2)),
]
BY_BYTES = [
    ("${x}", lambda n: 'echo "' + fill("${x}", n - 7) + '"'),
    ("git commit", lambda n: "echo " + fill(GIT + " commit ", n - 5)),
    ("git push", lambda n: "echo " + fill(GIT + " " + PUSH + " ", n - 5)),
    ("git branch", lambda n: "echo " + fill(GIT + " branch ", n - 5)),
    ("gh", lambda n: "echo " + fill("gh ", n - 5)),
    ("-c", lambda n: "echo " + fill("-c ", n - 5)),
    ("quoted words", lambda n: "echo " + fill('"a b c" ', n - 5)[:-1] + " "),
    ("{_,", lambda n: "echo " + fill("{_, ", n - 5)),
    ("curl", lambda n: "echo " + fill("curl ", n - 5)),
    ("w o r k t r after a backslash", lambda n: "echo \\" + "".join(c * ((n - 12) // 6) for c in "workt") + fill("r", n - 6 - 5 * ((n - 12) // 6))),
]


def too_long(err, number, unit, limit):
    want = ("UAK_GUARD: blocked · this command is too long for the guard to read in time (%d %s; the limit here is %d), and a "
            "hook that runs out of time lets a command run unread, so it is refused. Nothing ran. Put the text in a file with "
            "your file tool and run or pass the file: bash FILE, git commit -F FILE, gh pr create --body-file FILE."
            % (number, unit, limit))
    return err.strip() == want


def every_known_slow_shape_is_answered_in_time_at_the_limit(r):
    """At the limit: allowed with no word, as on main, in under 4 s (refused by the guard's own clock where the machine
    needs more than 2 s for one). The script fills the limit it meets first."""
    bad, told = [], []
    for shell, (size, many), name in shells(r):
        rows = [(n, f(many)) for n, f in (BY_SEPARATORS[1:3] if WINDOWS else BY_SEPARATORS)]
        rows += [(n, f(size)) for n, f in (BY_BYTES[:2] if WINDOWS else BY_BYTES)]
        if not WINDOWS:
            rows.append(("a here-document of a script", here_doc(SCRIPT_LINE, min(size * len(SCRIPT_LINE) // (len(SCRIPT_LINE) + 1) - 60, (many - 4) // 3 * len(SCRIPT_LINE)))))
        for shape, cmd in rows:
            expect(sent(cmd) <= size and separators(cmd) <= many, "%s: %d bytes, %d separators" % (shape, sent(cmd), separators(cmd)))
            expect(sent(cmd) >= size - 200 or separators(cmd) >= many - 4, "%s is not at a limit" % shape)
            rc, out, err, s = timed(r, shell, cmd, AT_LIMIT)
            told.append((s, "%s, %s" % (shape, name)))
            if ((rc != ALLOW or out or err) and not late(rc, out, err, s)) or s > AT_LIMIT:
                bad.append("%s (%s): rc %s in %.2f s (want allowed, under %.1f s) %r" % (shape, name, rc, s, AT_LIMIT, (out + err)[-200:]))
                if len(bad) == 3:   # (each may take 20 s: three say enough)
                    break
    expect(not bad, "%d of %d wrong:\n%s" % (len(bad), len(told), NL.join(bad)))
    return "%d shapes, the slowest %.2f s: %s%s" % (len(told), max(told)[0], max(told)[1], skipped(r))


HEAD = NL + "check_bash() {" + NL


def one_over_the_limit_is_refused_before_any_pattern(r):
    """One separator or one byte over, and ten times the limit: the sentence with the number met, in under 1 s, with a
    short and a long UAK_TEST_SHORT (no variable raises the limits). Ten times the bytes: in under 1 s more than
    a copy takes that stops where check_bash begins, timed just before with the same payload, in up to five turns:
    nearly all of the time is the reading of the payload (640 KB under bash 3.2: 1.36 s of 1.39 s on an ARM board, 2.2 s
    on a slow Mac), which no rule can shorten. The call is before any pattern."""
    bad, told, own = [], [], r.package
    ends = guard_copy(r, "t485-ends", (HEAD, HEAD + "  exit 0" + NL))
    for shell, (size, many), name in shells(r):
        rows = []
        for shape, f in (BY_SEPARATORS[1:3] if WINDOWS else BY_SEPARATORS):
            rows += [(shape, f(many + 1), many + 1, "separators", many)]
            ten = f(many * 10)
            rows += [(shape, ten) + ((sent(ten), "bytes", size) if sent(ten) > size else (many * 10, "separators", many))]
        for shape, f in (BY_BYTES[:1] if WINDOWS else BY_BYTES):
            rows += [(shape, f(size + 1), size + 1, "bytes", size), (shape, f(size * 10), size * 10, "bytes", size)]
        for i, (shape, cmd, number, unit, limit) in enumerate(rows):
            expect(sent(cmd) > 4096, "%s: %d bytes are not counted" % (shape, sent(cmd)))
            env = {"UAK_TEST_SHORT": "0" if i % 2 else "99999999"}
            for _ in range(5):
                bound = OVER
                if len(cmd) > size + 1:
                    r.package = ends
                    try:
                        bound += ask(r, shell, cmd, env)[3]
                    finally:
                        r.package = own
                rc, out, err, s = ask(r, shell, cmd, env)
                if s <= bound or rc is None:
                    break
            told.append((s, "%s, %d %s, %s" % (shape, number, unit, name)))
            if rc != BLOCK or out or not too_long(err, number, unit, limit) or s > bound:
                bad.append("%s, %d %s (%s): rc %s in %.2f s (want the sentence, under %.1f s) %r" % (
                    shape, number, unit, name, rc, s, bound, (out + err)[-400:]))
                if len(bad) == 3:
                    break
    expect(not bad, "%d of %d wrong:\n%s" % (len(bad), len(told), NL.join(bad)))
    body = re.search(r"(?ms)^check_bash\(\) \{\n(.*?)^\}\n", (r.package / ".uak" / "bin" / "guard").read_text(encoding="utf-8")).group(1)
    first = body.index('guard_read_bound "$1"')
    expect(not re.search(r"(?m)^\s*(case|if|for|while)\b|\$\(|%%|//", re.sub(r"(?m)^\s*#.*|^  swfail=.*", "", body[:first])),
           "something of check_bash reads the command before guard_read_bound: %r" % body[:first][-300:])
    return "%d refusals, the slowest %.2f s: %s%s" % (len(told), max(told)[0], max(told)[1], skipped(r))


def ordinary_here_documents_are_read_as_before(r):
    """Markdown, Python and a shell script of 20, 40 and 60 KB: allowed with no word, as on main, in the hook's time."""
    n, slow = 0, (0.0, "")
    for shell, (size, many), name in shells(r):
        for what, line in (("Markdown", MD_LINE), ("Python", PY_LINE), ("a script", SCRIPT_LINE)):
            for kb in (20,) if WINDOWS else (20, 40, 60):
                cmd = here_doc(line, kb * 1000)
                if separators(cmd) > many:   # (Markdown of 60 KB under bash 3.2 holds more: fewer lines, padded)
                    cmd = here_doc(fill("word ", len(line) - 1) + NL + line, kb * 1000)
                expect(separators(cmd) < many and sent(cmd) < size, "%s of %d KB: %d separators" % (what, kb, separators(cmd)))
                rc, out, err, s = timed(r, shell, cmd, AT_LIMIT)
                n, slow = n + 1, max(slow, (s, "%s of %d KB, %s" % (what, kb, name)))
                expect(rc == ALLOW and not out and not err and s <= AT_LIMIT,
                       "%s of %d KB (%s): rc %s in %.2f s %r" % (what, kb, name, rc, s, (out + err)[-300:]))
    return "%d here-documents, the slowest %.2f s: %s%s" % (n, slow[0], slow[1], skipped(r))


HTML_LINE = '<div class="row"><span>a_1</span> <b>x</b></div>' + NL     # 12 separators and the newline


def html_pages_in_a_here_document_are_read(r):
    """A here-document whose delimiter is quoted, and that no shell reads, is dropped by the guard's own reader before
    the loop over the segments, so its separators do not count: pages of HTML over the limit of separators (under bash
    3.2 also over that of bytes, up to 81,920) are read in the hook's time, and a refused command after one is refused
    with its own sentence. A body a rule reads (a shell, a pipe into one, code, a delimiter not quoted, a line
    continuation, a second body on the line, text after an early or a false end) counts whole, as do bytes over the top."""
    bad, n, slow = [], 0, (0.0, "")
    force = NL + GIT + " " + PUSH + " --force"
    for shell, (size, many), name in shells(r):
        top = 81920 if size == 65536 else size
        full = lambda cmd, line=HTML_LINE, most=top: cmd.replace("@", line * ((most - sent(cmd.replace("@", ""))) // sent(line)))
        page = lambda kb: "cat > page.html <<'H'" + NL + HTML_LINE * (kb * 1000 // sent(HTML_LINE)) + "H"
        rows = [("a page of %d KB" % kb, page(kb) + end, words) for kb in ((70,) if WINDOWS else (30, 70, top // 1000))
                for end, words in ((NL + "ls", None), (force, FORCED))]
        if not WINDOWS:
            rows += [("a page at the top and as many separators as may stand after it",
                      full("cat > page.html <<'H'" + NL + "@H" + NL + GIT + " status" + "; true" * (many - 10)), None),
                     ("a commit message", full(GIT + " commit -F - <<'H'" + NL + "fix" + NL + NL + "@H" + NL + "ls"), None),
                     ("<<-, a tab before the end", full("cat > p <<-'H'" + NL + "@\tH" + force), FORCED),
                     ("a delimiter after a backslash", full("cat > p << \\H" + NL + "@H" + force), FORCED),
                     ("a delimiter in double quotes, a blank", full('cat > p << "H"' + NL + "@H" + force), FORCED),
                     ("two pages, one delimiter", full("cat > p <<'H'" + NL + "@H" + NL + "cat > q <<'H'" + NL, most=top // 2) +
                      HTML_LINE * 500 + "H" + force, FORCED)]
        for what, cmd, words in rows:
            expect(sent(cmd) <= top and (separators(cmd) > many or "30 KB" in what), "%s: %d bytes, %d separators" % (what, sent(cmd), separators(cmd)))
            rc, out, err, s = timed(r, shell, cmd, AT_LIMIT)
            n, slow = n + 1, max(slow, (s, "%s, %s" % (what, name)))
            good = (rc, out, err) == (ALLOW, "", "") if words is None else rc == BLOCK and words in err
            # (a page read in 2 s or more, bash 3.2 on a busy small board, may meet the clock)
            if not (good or ("as many separators" in what or name == "bash 3.2") and s >= 2.0 and late(rc, out, err, s)) or s > AT_LIMIT:
                bad.append("%s (%s): rc %s in %.2f s %r" % (what, name, rc, s, (out + err)[-250:]))
        rows = [("bash reads it", "bash <<'H'" + NL + "@H" + NL + "ls"), ("a pipe into bash", "cat <<'H' | bash" + NL + "@H" + NL + "ls"),
                ("a pipe into env bash", "cat <<'H' | env bash" + NL + "@H" + NL + "ls"),
                ("code after it", "cat > p <<'H'" + NL + "@H" + NL + "ls; eval ls"),
                ("a delimiter not quoted", "cat > p <<H" + NL + "@H" + NL + "ls"),
                ("a line continuation", "cat > p <<'H'" + NL + "a \\" + NL + "b" + NL + "@H" + NL + "ls"),
                ("the second body on a line", "cat <<'A' <<'B'" + NL + "x" + NL + "A" + NL + "@B" + NL + "ls"),
                ("text after an early end", "cat <<'H'" + NL + "x" + NL + "H" + NL + "@H" + NL + "ls"),
                ("a delimiter that ends in no line, <<- with blanks", "cat <<-'H'" + NL + "H" + NL + "@ H" + NL + "ls"),
                ("one page over the top", None)]
        for what, cmd in rows[:3] if WINDOWS else rows:
            cmd = full(cmd) if cmd else full("cat > p <<'H'" + NL + "@H" + NL + "ls", most=top + 100)
            expect(sent(cmd) > top or what != "one page over the top", "%s: %d bytes" % (what, sent(cmd)))
            rc, out, err, s = timed(r, shell, cmd, AT_LIMIT)
            n, slow = n + 1, max(slow, (s, "%s, %s" % (what, name)))
            if rc != BLOCK or out or "this command is too long for the guard to read in time" not in err or s > AT_LIMIT:
                bad.append("%s (%s): rc %s in %.2f s, want the refusal %r" % (what, name, rc, s, (out + err)[-250:]))
    expect(not bad, "%d of %d wrong:\n%s" % (len(bad), n, NL.join(bad)))
    return "%d answers, the slowest %.2f s: %s%s" % (n, slow[0], slow[1], skipped(r))


def awks(r):
    """The awks the kit meets that this machine has, each as a folder to put first in PATH ("": the machine's own)."""
    found = [("the machine's awk", "")]
    for name, words in (("mawk", "mawk"), ("gawk", "gawk"), ("busybox", "busybox awk"), ("original-awk", "original-awk")):
        real = None if WINDOWS else shutil.which(words.split()[0])
        if real:
            at = r.scratch / ("t485-" + name)
            at.mkdir(exist_ok=True)
            (at / "awk").write_text('#!/bin/sh\nexec %s%s "$@"\n' % (real, words[len(words.split()[0]):]), encoding="utf-8")
            (at / "awk").chmod(0o755)
            found.append((name, at.as_posix()))
    return found


def the_count_is_linear_on_every_byte(r):
    """Review of db63968ed: the awk that counts the separators was a square in mawk on backslashes (20,000 of \\; in a
    here-document, 60 KB: 5.9 s, and the push after it ran unread). Bodies of one character or two, at the top of what
    is read, with every awk found here; and the count itself is exact: one separator over is named."""
    bad, n, slow = [], 0, (0.0, "")
    force = " x" + NL + "H" + NL + GIT + " " + PUSH + " --force"
    for shell, (size, many), name in shells(r):
        top = 81920 if size == 65536 else size
        for awk, at in awks(r):
            env = {"PATH": "%s:%s" % (at, r.env["PATH"])} if at else {}
            for piece in ("\\;", "\\a;") if WINDOWS else ("\\;", "\\a;", "\\", ";", "<a", "<< ", "'", '"', "$;", "a", " ", "`", "|&"):
                head = "cat > p <<'H'" + NL
                cmd = head + fill(piece, (top - sent(head + force)) // len(piece) * len(piece)) + force
                rc, out, err, s = timed(r, shell, cmd, AT_LIMIT, env)
                n, slow = n + 1, max(slow, (s, "%r, %s, %s" % (piece, awk, name)))
                if rc != BLOCK or FORCED not in err or s > AT_LIMIT:
                    bad.append("a body of %r (%s, %s): rc %s in %.2f s %r" % (piece, awk, name, rc, s, (out + err)[-200:]))
                    if len(bad) == 3:
                        break
            for piece in ("\\;", "\\a|", "(x)", "\\\\n", "\n"):   # (the payload holds a newline as \n)
                each = 1 + (piece == "(x)")
                cmd = "echo " + "a" * 4096 + piece * (many // each + 1)
                rc, out, err, s = ask(r, shell, cmd, env)
                n += 1
                if rc != BLOCK or not too_long(err, (many // each + 1) * each, "separators", many):
                    bad.append("%r %d times (%s, %s): rc %s %r" % (piece, many // each + 1, awk, name, rc, (out + err)[-300:]))
    expect(not bad, "%d of %d wrong:\n%s" % (len(bad), n, NL.join(bad)))
    return "%d answers, the slowest %.2f s: %s%s" % (n, slow[0], slow[1], skipped(r))


def a_body_a_later_shell_reads_again_counts_whole(r):
    """Review of db63968ed: guard_rule_environment_dump reads the dropped bodies again when a word outside them is a shell
    (or its own reading of the quotes takes the body for command text), so such a page counts whole: 120 KB of HTML,
    bash build.sh and UAK_HUMAN gave the question after 5.4 s. With no such word the page passes."""
    bad, n, slow = [], 0, (0.0, "")
    human = "UAK_" + "HUMAN=x bash .uak/bin/uak plan p.md"
    for shell, (size, many), name in shells(r):
        top = 81920 if size == 65536 else size
        full = lambda cmd, line: cmd.replace("@", line * ((top - 200 - sent(cmd.replace("@", ""))) // sent(line)))
        page = "cat > p.html <<'H'" + NL + "export A=1" + NL + "@H" + NL
        whole = [page + "bash build.sh; " + human, "bash build.sh" + NL + page + "ls", page + "/bin/sh x", page + 'b"as"h x',
                 page + "b\\ash x", page + '"bash -s" < x', page + "$SHELL x", page + "${BASH} x", page + "source ./x",
                 page + ". ./x", page + "if true; then . ./x; fi", page + "A=1 . ./x", page + ">o . ./x", page + "cat bash",
                 page + 'echo "$(zsh x)"', "echo don\\'t; # don't" + NL + page + "ls", "echo \"<<'H'\"" + NL + "@H" + NL + "ls",
                 "cat > p <<'H' \"" + NL + "@H" + NL + '"; ls', "cat ><<'H'" + NL + "export A=1" + NL + "@H" + NL + "ls",
                 '<"$(wc p)"cat > p <<\'H\' . x' + NL + "export A=1" + NL + "@H" + NL + "ls", "# <<'H'" + NL + "@H" + NL + "ls", "cat > p <<'H'x" + NL + "x" + NL + "@H" + NL + "ls",
                 "cat > p <<-'H'" + NL + "export A=1" + NL + "  H" + NL + "@H" + NL + "ls"]
        passes = [page + end for end in ("ls", "ls -la *.sh; chmod +x build.sh", GIT + " add . && " + GIT + ' commit -m "fix the bash script" && ' + GIT + " " + PUSH,
                                         "find . -name '*.html' | wc -l", 'echo "$(wc -c p.html)"', "python3 -m http.server --help",
                                         'cp "p.html" /tmp/bash-page', "echo it is done > o.txt 2>&1")]
        passes += ['cd "a b" && ' + page + "ls"]
        for line in (HTML_LINE, "a;" * 40 + NL, "$;" * 40 + "KEY" + NL):
            some = line == HTML_LINE
            for cmd in whole if some and not WINDOWS else whole[:1]:
                if len(bad) > 2:   # (each may take 60 s: three say enough)
                    break
                rc, out, err, s = timed(r, shell, full(cmd, line), AT_LIMIT)
                n, slow = n + 1, max(slow, (s, "%r, %s" % (cmd[-40:], name)))
                if rc != BLOCK or "this command is too long for the guard to read in time" not in err or s > AT_LIMIT:
                    bad.append("%r of %r (%s): rc %s in %.2f s, want the refusal %r" % (cmd, line[:20], name, rc, s, (out + err)[-200:]))
            for cmd in passes if some and not WINDOWS else passes[:1]:
                rc, out, err, s = timed(r, shell, full(cmd, line), AT_LIMIT)
                n, slow = n + 1, max(slow, (s, "%r, %s" % (cmd[-40:], name)))
                if not ((rc, out, err) == (ALLOW, "", "") or late(rc, out, err, s)) or s > AT_LIMIT:
                    bad.append("%r of %r (%s): rc %s in %.2f s, want allowed %r" % (cmd, line[:20], name, rc, s, (out + err)[-200:]))
    expect(not bad, "%d of %d wrong:\n%s" % (len(bad), n, NL.join(bad[:6])))
    return "%d answers, the slowest %.2f s: %s%s" % (n, slow[0], slow[1], skipped(r))


def a_body_is_counted_twice_only_when_it_is_read_twice(r):
    """Review of d1c677981: the estimate for the rule for dumps took *.sh, `find .` and /tmp/bash-page for shells, so a
    page of 82 KB followed by one was refused at once under bash 3.2 (main: allowed in 2.0 s), and the case above took
    that for a slow machine. Here no time counts: in a copy where a body read again costs a hundred thousand times as
    much, a text is refused only when the estimate counts its body twice, on any machine and under every bash."""
    n, own = 0, r.package
    page = "cat > p.html <<'H'" + NL + "export A=1" + NL + HTML_LINE * 100 + "H" + NL
    once = ["ls", "ls -la *.sh; chmod +x build.sh", "find . -name '*.html' | wc -l", 'cp "p.html" /tmp/bash-page', "ls .", GIT + " add .",
            "ls bash-page sh.txt", "cat a.bash > b.zsh", 'echo "the bash script"', "ls source-map dash.html", "du -sh . | cut -f1"]
    twice = ["bash build.sh", "ls; /bin/sh x", 'b"as"h x', "$SHELL x", "source ./x", ". ./x", "if true; then . ./x; fi", "ls | bash", 'echo "$(zsh x)"',
             "ls *.sh; bash x.sh", "find . -name x; . ./x", "eval ls"]
    cost = "bodies) gb_c=45;;"
    try:
        dear = guard_copy(r, "t485-twice", (cost, "bodies) gb_c=9999999;;"))
        for shell, limits, name in shells(r):
            for r.package, rows, refused in ((dear, once, False), (dear, twice, True), (own, once + twice, False)):
                for i, end in enumerate(rows[1:5] if WINDOWS else rows):   # (and with the delimiter bare, which the rule skips as well)
                    rc, out, err, s = ask(r, shell, (page if i % 3 else page.replace("<<'H'", "<<H")) + end)
                    n += 1
                    expect(rc == BLOCK and not out and WOULD in err if refused else (rc, out, err) == (ALLOW, "", ""),
                           "a page, then %r (%s, %s): rc %s, want %s %r" % (end, name, "a body read again is dear" if r.package == dear else "the guard as it is",
                                                                         rc, "refused for time" if refused else "allowed", (out + err)[-250:]))
    finally:
        r.package = own
    return "%d answers%s" % (n, skipped(r))


HUMAN = "; UAK_" + "HUMAN=x bash .uak/bin/uak plan p.md"
# Under both limits of length and still over the hook's 5 s (review of eaa5b3e30; main was as slow): the question of the
# command after each came too late. (name, a command of about n bytes and at most k separators)
_REP = lambda piece, n, k: piece * min(n // sent(piece), (k - 60) // max(1, separators(piece)))
SLOW_WORDS = [
    ("echo hi, lines", lambda n, k: _REP("echo hi" + NL, 70000, k)[:-1]),
    ("; true", lambda n, k: GIT + " status" + _REP("; true", n, k)),
    ("q", lambda n, k: "q " * 3500),
    ("env", lambda n, k: "env " * 4000),
    ("'q'", lambda n, k: "'q' " * 5000),
    ("a backtick beside export", lambda n, k: "export A=$b; echo " + "`" * (k - 100)),
    ("a here-document of code", lambda n, k: "cat <<H" + NL + _REP("x = os.environ.get('A')" + NL, 41000, k) + "H" + NL + ":"),
    ("a here-document of ${x}", lambda n, k: "cat <<EOF" + NL + "${x}" * ((n - 200) // 4) + NL + "EOF" + NL + ":"),
    ('"q" for bash', lambda n, k: "bash x; " + '"q" ' * 10000),
    ("a $ before a word", lambda n, k: "$a " * ((n - 100) // 3)),
    ("-c", lambda n, k: "-c " * ((n - 100) // 3)),
    ("git config", lambda n, k: _REP(GIT + " config a b ", n - 100, k)),
    ("{a,b} in one word", lambda n, k: "bash <<'H'" + NL + "{a,b}" * ((n - 200) // 5) + NL + "H" + NL + ":"),
    ("empty quotes", lambda n, k: "echo " + "''" * ((n - 100) // 2)),
    ("a backslash in quotes", lambda n, k: GIT + " status '" + "\\" * ((n - 100) // 2) + "'"),
]
IN_TIME = 10.0 if WINDOWS else 5.0   # (the hook's own limit; the guard's clock stops at 4 s, then one step)


def a_slow_command_under_the_limits_is_answered_before_the_hook_ends(r):
    """Each shape, then UAK_HUMAN=…: asked or refused, never allowed, before the hook's 5 s; and no variable of the
    session moves the clock (SECONDS, which bash reads from the environment, and the guard's own names)."""
    bad, n, slow = [], 0, (0.0, "")
    env = {"SECONDS": "-100000", "gb_end": "999999", "gb_us": "9999999999999999", "EPOCHREALTIME": "1.000000", "GB_END": "999999", "TMOUT": "0"}
    for shell, (size, many), name in shells(r):
        rows = [(what, f(size, many) + HUMAN, {}) for what, f in (SLOW_WORDS[:4] if WINDOWS else SLOW_WORDS)]
        rows += [(what + ", its clock set from outside", f(size, many) + HUMAN, env) for what, f in SLOW_WORDS[2:5:2]]
        for what, cmd, more in rows:
            expect(sent(cmd) <= size and separators(cmd) <= many, "%s: %d bytes, %d separators" % (what, sent(cmd), separators(cmd)))
            rc, out, err, s = timed(r, shell, cmd, IN_TIME, more)
            n, slow = n + 1, max(slow, (s, "%s, %s" % (what, name)))
            if s > IN_TIME or not ((rc == BLOCK and "UAK_GUARD: blocked" in err) or (rc == ALLOW and '"permissionDecision":"ask"' in out)):
                bad.append("%s (%s): rc %s in %.2f s, want asked or refused in %.0f s %r" % (what, name, rc, s, IN_TIME, (out + err)[-200:]))
                if len(bad) == 3:
                    break
    expect(not bad, "%d of %d wrong:\n%s" % (len(bad), n, NL.join(bad)))
    return "%d answers, the slowest %.2f s: %s%s" % (n, slow[0], slow[1], skipped(r))


# The line of check_bash that gives a text its time: the one place the tests edit in a copy (the guard has no switch).
ARMED = '''  if [ "${#1}" -gt 1000 ] && [ "$gb_end" -gt 4 ]; then gb_end=4; fi''' + NL
LOOK = "((SECONDS<gb_end)) || too_late"
# n seconds have gone by, for the clock of whole seconds, the one of bash 5 and the one of /proc/uptime.
gone = lambda n: "  SECONDS=%d; gb_us=${gb_us:+$((gb_us - %d050000))}; gb_up=${gb_up:+$((gb_up - %d05))}" % (n, n, n) + NL


def guard_copy(r, name, *edits):
    """A copy of the guard's folder with each (text, new text) of edits, found once, replaced."""
    text = (r.package / ".uak" / "bin" / "guard").read_text(encoding="utf-8")
    for was, new in edits:
        expect(text.count(was) == 1, "the guard holds %d times %r" % (text.count(was), was))
        text = text.replace(was, new)
    at = r.scratch / name
    shutil.copytree(r.package / ".uak" / "bin", at / ".uak" / "bin")
    (at / ".uak" / "bin" / "guard").write_text(text, encoding="utf-8", newline=NL)
    return at


def the_guards_own_clock_refuses_what_it_has_not_read(r):
    """Copies of the guard whose clock is moved. Run out at the start: every command over 1,000 characters is refused with
    one line, and what a shorter one gets is unchanged; a refusal already decided keeps its own sentence. After 3 s a long text
    is still read, after 4 s it is refused; where SECONDS says 4 and 3 s are gone, bash 5 reads on, and so does an older bash
    where /proc/uptime tells it the hundredths (elsewhere, macOS, it stops).
    Read in one place only (the loop over the words of assigns, or the one over the signs of a group of braces), it stops a long segment there; and
    nothing looks at it but the loops: no trap before each command, which took as long as the reading."""
    n, own = 0, r.package
    text = (own / ".uak" / "bin" / "guard").read_text(encoding="utf-8")
    expect(not re.search(r"(?m)^[^#\n]*(\bDEBUG\b|set -T|functrace)", text), "a trap runs before each command of the guard")
    pad = lambda cmd, size: cmd + " " + "a" * (size - len(cmd) - 1)
    rows = [(pad("ls", 1000), None), (pad("ls", 1001), LATE), (pad(GIT + " " + PUSH + " --force", 1000), FORCED), (pad("ls", 60000), LATE),
            (GIT + " " + PUSH + " --force", FORCED), ("cat <<'H'" + NL + "a" * 2000 + NL + "H", LATE), ("a" * 140000, "bytes; the limit here is")]
    copies = [(guard_copy(r, "t485-late", (ARMED, ARMED.replace("gb_end=4", "gb_end=0"))), "no time at all", rows),
              # (an older bash is given 2 s here: its SECONDS may go from 3 to 4 at any moment)
              (guard_copy(r, "t485-near", (ARMED, ARMED + gone(3) + '  [ -n "$gb_us$gb_up" ] || SECONDS=2' + NL)), "3 s gone", [(pad("ls", 2000), None), (pad("ls", 60000), None)]),
              (guard_copy(r, "t485-late4", (ARMED, ARMED + gone(4))), "4 s gone", [(pad("ls", 60000), LATE + "4 s"), (pad("ls", 1001), LATE + "4 s"), (pad("ls", 1000), LATE + "4 s")])]
    major = lambda shell: int(r.run([shell, "-c", "echo ${BASH_VERSINFO[0]}"], cwd=r.scratch).stdout)
    copies.append((guard_copy(r, "t485-tick", (ARMED, ARMED + gone(3) + "  SECONDS=4" + NL)), "SECONDS at 4 with 3 s gone", [(pad("ls", 2000), "tick")]))
    loops = [("words", '    while [ "$#" -gt 0 ]; do' + NL + "      " + LOOK, "env A=1 " + "a " * 600 + HUMAN[2:]),
             ("signs", '            while [ -n "$y" ] && [ "$bd" -gt 0 ]; do' + NL + "              " + LOOK, "env {" + "A_," * 400 + "}=1 ls")]
    for what, head, cmd in loops:   # (the time runs out inside the loop: 4 s are gone after its first turn)
        expect(text.count(head) == 1, "assigns has %d loops %r" % (text.count(head), head))
        copies.append((guard_copy(r, "t485-" + what, (head, head.partition(NL)[0] + NL + "[ -z \"${T485-}\" ] || {" + gone(4) + "}; T485=1" + NL + head.partition(NL)[2])), "gone in the loop of " + what,
                       [(cmd, LATE + "4 s")]))
    try:
        for r.package, where, asked in copies:
            for shell, limits, name in shells(r):
                for cmd, words in asked:
                    if words == "tick":
                        words = None if major(shell) >= 5 or os.path.exists("/proc/uptime") else LATE + "4 s"
                    rc, out, err, s = ask(r, shell, cmd)
                    n += 1
                    good = (rc, out, err) == (ALLOW, "", "") if words is None else rc == BLOCK and not out and words in err and len(err.splitlines()) == 1
                    expect(good, "%s: %r of %d characters (%s): rc %s %r" % (where, cmd[:30], len(cmd), name, rc, (out + err)[-300:]))
    finally:
        r.package = own
    return "%d answers%s" % (n, skipped(r))


# Ordinary commands of up to 32 KB that the review of 3b3d7a3b4 saw refused for time where main allowed them.
PROSE_LINE = "- The parser reads the next word and the plan says what to do; see the notes (part %d) for more."
JSON_ROW = '''    "name_%d": {
      "additionalProperties": false,
      "properties": { "allow_access": { "type": "boolean", "default": "a b" } },
      "description": "the env of a process, set by ps; its token",
      "required": [ "x_1", "y" ]
    },'''
PY_BLOCK = '''def f_%d(a, b=None):
    """Return the value, or {} when a_b is not set."""   # UAK_NOW is a reader'\\''s own
    got = os.path.join(a, f"{b}/x") if b else {"k": [a, 1]}
    return got'''
filled = lambda line, size: NL.join(line % i for i in range(size // len(line % 100)))
ORDINARY_LONG = [
    ("a commit message of 16 KB that names a human's variable", lambda: GIT + ' commit -m "' + filled(PROSE_LINE, 15800) + NL + "The human runs it with UAK_" + 'HUMAN=1."'),
    ("a commit message of 31 KB that names a human's variable", lambda: GIT + ' commit -m "' + filled(PROSE_LINE, 31000) + NL + "The human runs it with UAK_" + 'HUMAN=1."'),
    ("python3 -c of 30.5 KB", lambda: "python3 -c '" + filled(PY_BLOCK, 30500) + "'"),
    ("python3 code of 31 KB that reads os.environ", lambda: "python3 - <<'EOF'" + NL + "import os" + NL + filled("a_%d = 'b c' + d.e + x[1] + yy.zz + 'q r s'", 31000) + NL + "x = dict(os.environ)" + NL + "EOF"),
    ("JSON of 30.5 KB in a here-document, then a commit", lambda: "cat > a.json <<'EOF'" + NL + filled(JSON_ROW, 30500) + NL + "EOF" + NL + "bash build.sh && " + GIT + " add -A && " + GIT + " commit -m 'add a'"),
]


def ordinary_long_commands_cost_no_more_than_on_main(r):
    """Four ordinary commands of 16 to 31 KB are allowed, in at most 1.2 times (and 0.15 s) what a copy takes that has no
    clock and the steps of assigns as main has them, timed in turn in the same run, so the load of the machine counts for
    both. The best of up to five. One is refused for time only where that copy too needs 3 s or more."""
    n, told, own = 0, [], r.package
    text = (own / ".uak" / "bin" / "guard").read_text(encoding="utf-8")
    was = re.sub(r'"\$\{#1\}" -gt 1000 \]', '"${#1}" -gt 99999999 ]', text)
    expect(was != text, "no line gives a command of over 1,000 characters its time")
    for new, old in [(a, b) for a, b, _ in STEPS] + [(LANE, ""), JOIN]:
        was = was.replace(new, old)
    plain = r.scratch / "t485-as-main"
    shutil.copytree(own / ".uak" / "bin", plain / ".uak" / "bin")
    (plain / ".uak" / "bin" / "guard").write_text(was, encoding="utf-8", newline=NL)
    bad = []
    try:
        for shell, limits, name in shells(r):
            for what, f in ORDINARY_LONG[:1] if WINDOWS else ORDINARY_LONG:
                cmd, best, base = f(), None, None
                expect(sent(cmd) <= 32768, "%s: %d bytes" % (what, sent(cmd)))
                for _ in range(5):
                    r.package = plain
                    b = ask(r, shell, cmd)
                    r.package = own
                    g = ask(r, shell, cmd)
                    n, base, best = n + 2, min(base or b, b, key=lambda x: x[3]), min(best or g, g, key=lambda x: (x[0] != ALLOW, x[3]))
                    if best[0] == ALLOW and best[3] <= base[3] * 1.2 + 0.15:
                        break
                rc, out, err, s = best
                told.append("%s %.2f s, as main %.2f s (%s)" % (what, s, base[3], name))
                good = (rc, out) == (ALLOW, "") and "UAK_GUARD" not in err and s <= base[3] * 1.2 + 0.15
                if not (good or late(rc, out, err, s) and base[3] >= 3.0):
                    bad.append("%s (%s): rc %s in %.2f s, as main %.2f s %r" % (what, name, rc, s, base[3], (out + err)[-250:]))
    finally:
        r.package = own
    expect(not bad, "%d of %d wrong:%s%s" % (len(bad), len(told), NL, NL.join(bad)))
    return "%d answers: %s%s" % (n, "; ".join(told), skipped(r))


CONT = "\\" + NL                                   # a line continuation, as it is typed
JOINED = [   # (review of cf53f9d83: the loop that joined them took the square of the text, 5 to 20 s in one step)
    ("a long word before", lambda n, k: "ls " + "a" * (n - 10000 - 7 * min(k // 2, 1500)) + "a%sb" % CONT * min(k // 2, 1500)),
    ("a long word before, as many as may stand", lambda n, k: "ls " + "a" * (n - 200 - 6 * (k - 100)) + ("a%sb" % CONT) * (k - 100)),
    ("one after another", lambda n, k: "ls " + "a" * (n - 200 - 4 * (k - 100)) + CONT * (k - 100) + "b"),
    ("one after another, then a blank", lambda n, k: "ls " + "a" * (n - 200 - 4 * (k - 100)) + CONT * (k - 100) + " b"),
]
# (in the C locale: in another one sed takes an accented letter for one of a-z too, and the names it looks for have none)
OLD_JOIN = r"""LC_ALL=C sed -e ':a' -e 's/\([A-Za-z0-9_]\)\\\\n\([A-Za-z0-9_=+]\)/\1\2/' -e 'ta'"""


def continued_lines_are_joined_in_one_pass_as_the_loop_joined_them(r):
    """Words cut by line continuations are answered in time, and the text joined is, byte for byte, what the loop of one
    substitution at a time wrote: two and more in a row, at either end, a backslash before, CR, an empty line between."""
    n, slow = 0, (0.0, "")
    for shell, (size, many), name in shells(r):
        for what, f in JOINED[:2] if WINDOWS else JOINED:
            cmd = f(size, many) + HUMAN
            expect(sent(cmd) <= size and separators(cmd) <= many, "%s: %d bytes, %d separators" % (what, sent(cmd), separators(cmd)))
            rc, out, err, s = timed(r, shell, cmd, IN_TIME)
            n, slow = n + 1, max(slow, (s, "%s, %s" % (what, name)))
            expect(s <= IN_TIME and ((rc == BLOCK and "UAK_GUARD: blocked" in err) or (rc == ALLOW and '"ask"' in out)),
                   "%s (%s): rc %s in %.2f s, want asked or refused in %.0f s %r" % (what, name, rc, s, IN_TIME, (out + err)[-200:]))
    if WINDOWS:   # (a process for every text)
        return "%d answers, the slowest %.2f s: %s" % (n, slow[0], slow[1])
    text = (r.package / ".uak" / "bin" / "guard").read_text(encoding="utf-8")
    found = re.search(r"^  joined\(\) \{.*?^  \}\n", text, re.S | re.M)
    expect(found, "the guard has no joined()")
    J, B, rnd = "\\\\n", "\\", random.Random(485)   # (as the guard has them: a backslash, then the two characters \n)
    texts = [a + J * k + b for a in ("", "a", "=", " ", "n", B, "\r", "a" + J + B + "n") for b in ("", "b", "=", "+", " ", "n", B, "\r", NL + "b")
             for k in (1, 2, 3, 4)]
    bits = [J, J, J, "a", "n", "_", "9", "=", "+", " ", B, B + "n", B * 3 + "n", "\r", ";", "\u00e9", NL, "UAK_HU", "MAN"]
    texts += ["".join(rnd.choice(bits) for _ in range(rnd.randrange(1, 40))) for _ in range(900)]
    data = "\0".join(texts) + "\0"
    for shell, limits, name in shells(r):
        script = r.scratch / "t485-join.sh"
        script.write_text(found.group(0) + """while IFS= read -r -d '' x; do
  x=$x.; a=$(joined "$x"); b=$(printf '%%s' "$x" | %s); [ "$a" = "$b" ] || printf 'DIFF %%q: %%q, the loop %%q\\n' "$x" "$a" "$b"
  x=${x%%.}; a=$(joined "$x"); b=$(printf '%%s' "$x" | %s); [ "$a" = "$b" ] || printf 'DIFF %%q: %%q, the loop %%q\\n' "$x" "$a" "$b"
done; echo end
""" % (OLD_JOIN, OLD_JOIN), encoding="utf-8", newline=NL)
        done = subprocess.run([shell, script.as_posix()], input=data.encode("utf-8"), capture_output=True, timeout=300)
        got = done.stdout.decode("utf-8", "replace")
        expect(got == "end" + NL and not done.stderr, "%s: %s %r" % (name, got[:600], done.stderr[-200:]))
    return "%d answers, the slowest %.2f s: %s; %d texts joined as before%s" % (n, slow[0], slow[1], 2 * len(texts), skipped(r))


ONE_WORD = [   # (one long word, each in one step that took the square of it: 6 s to no answer in 20 s)
    ("a slash and a long name", lambda n: "/" + "a" * (n - 200)),
    ("a long name for a shell", lambda n: "export A=$b; bash " + "a" * (n - 200)),
    ("ab: before git config", lambda n: "watch " + "ab:" * ((n - 200) // 3) + " " + GIT + " config"),
    ("stars after setup.py", lambda n: "python3 setup.py " + "*" * (n - 200)),
    ("question marks after setup.py", lambda n: "python3 setup.py " + "?" * (n - 200)),
    ("colons before the wizard's address, live", lambda n: "curl " + ":" * (n - 200) + "/api/session"),
]


def one_long_word_is_answered_in_time(r):
    """A word of the whole length allowed, where a rule read it in one step that grew with its square."""
    n, slow, port = 0, (0.0, ""), folder(r) / ".git" / "uak-wizard.port"
    try:
        port.write_text("%d 41234\n" % os.getpid(), encoding="utf-8")
        for shell, (size, many), name in shells(r):
            for what, f in ONE_WORD[:1] if WINDOWS else ONE_WORD:
                rc, out, err, s = timed(r, shell, f(size) + HUMAN, IN_TIME)
                n, slow = n + 1, max(slow, (s, "%s, %s" % (what, name)))
                expect(s <= IN_TIME and ((rc == BLOCK and "UAK_GUARD: blocked" in err) or (rc == ALLOW and '"ask"' in out)),
                       "%s (%s): rc %s in %.2f s, want asked or refused in %.0f s %r" % (what, name, rc, s, IN_TIME, (out + err)[-200:]))
    finally:
        if port.exists():
            port.unlink()
    return "%d answers, the slowest %.2f s: %s%s" % (n, slow[0], slow[1], skipped(r))


def a_reading_in_a_subshell_shares_the_clock(r):
    """check_bash run on a text inside $( ) by check_bash itself: it is stopped there by the clock that runs since the
    guard started, and ends in a refusal the reading outside sees; one that ends in time leaves the clock as it was."""
    text = (r.package / ".uak" / "bin" / "guard").read_text(encoding="utf-8")
    head = text.index(ARMED) + len(ARMED) if ARMED in text else 0
    expect(head, "the guard has no clock")
    n, own = 0, r.package
    inner = '  if [ -z "${T485-}" ]; then T485=1; b=$(%s check_bash "%s"); j=$?; T485=; echo "inside: $j"; [ "$j" = 0 ] || exit "$j"; T485=1; %s fi' + NL
    long, short = "$1", "ls a"
    rows = [("in time", inner % ("", long, ""), (ALLOW, "inside: 0")),
            ("out of time inside", inner % (gone(4).strip() + ";", long, ""), (BLOCK, "inside: 2")),
            ("out of time by far inside", inner % (gone(9).strip() + ";", long, ""), (BLOCK, "inside: 2")),
            ("a short text inside a long one", inner % (gone(9).strip() + ";", short, ""), (BLOCK, "inside: 2")),
            ("out of time after it", inner % ("", long, gone(4).strip() + "; " + LOOK + ";"), (BLOCK, "inside: 0"))]
    try:
        for i, (what, code, (want, said)) in enumerate(rows):
            r.package = r.scratch / ("t485-inside%d" % i)
            shutil.copytree(own / ".uak" / "bin", r.package / ".uak" / "bin")
            (r.package / ".uak" / "bin" / "guard").write_text(text[:head] + code + text[head:], encoding="utf-8", newline=NL)
            for shell, limits, name in shells(r):
                rc, out, err, s = ask(r, shell, "ls " + "a" * 2000)
                n += 1
                expect(rc == want and said in out and (LATE in err) == (want == BLOCK), "%s (%s): rc %s %r" % (what, name, rc, (out + err)[-300:]))
    finally:
        r.package = own
    return "%d answers%s" % (n, skipped(r))


def a_step_no_clock_can_stop_is_weighed_before_it(r):
    """One awk that alone outlasts the hook is refused by a count taken before it: quotes times characters before the
    prose is dropped. Just under, the command is read; the same text where the step does not read it passes. A long word
    where the five names are read is not refused for its length: it is asked, or the clock stops it."""
    n, slow = 0, (0.0, "")
    for shell, (size, many), name in shells(r):
        word = lambda k: "bash <<'H'" + NL + "{a,b}" * (k // 5) + NL + "H" + NL + ":"
        quotes = "''" * ((size - 100) // 2)
        rows = [(word(16390) + HUMAN, "UAK_" + "HUMAN is human authority"), (word(16390), None),
                ("export A=$b; bash /" + "a" * (size - 200) + HUMAN, "characters in one word"),
                ("/" + "a" * 16383 + HUMAN, "UAK_" + "HUMAN is human authority"),
                ("cat > p <<'H'" + NL + "{a,b}" * 5000 + NL + "H" + NL + "echo x" + HUMAN, "UAK_" + "HUMAN is human authority"),
                ("echo " + quotes, "%d quotes in %d characters" % (len(quotes), len(quotes) + 5)),
                ("cat > p <<'H'" + NL + "a page that names .env.example" + NL + "a line of it, " * 2600 + NL + "H" + NL + "ls",
                 None if size > 65536 else "bytes that may name .env; the limit for such a text is 32768 under this bash"),
                ("cat > p <<'H'" + NL + "x=$'a'" + NL + "a line of it, " * 1300 + NL + "H" + NL + "ls",
                 None if size > 65536 else "bytes that may name .env; the limit for such a text is 16384 under this bash"),
                ("echo " + "''" * 8000, None), ("cat > p <<'H'" + NL + quotes[:-100] + NL + "H" + NL + "ls", None)]
        for cmd, words in rows:
            rc, out, err, s = timed(r, shell, cmd, IN_TIME)
            n, slow = n + 1, max(slow, (s, "%r, %s" % (cmd[:20], name)))
            good = (rc, out, err) == (ALLOW, "", "") if words is None else words in out + err and (rc == BLOCK or "ask" in out)
            counted = words and ("quotes" in words or "limit" in words)   # (refused by its count, not later by the clock)
            expect((good or not counted and late(rc, out, err, s)) and s <= IN_TIME, "%r of %d characters (%s): rc %s in %.2f s %r" % (
                cmd[:30], len(cmd), name, rc, s, (out + err)[-300:]))
    return "%d answers, the slowest %.2f s: %s%s" % (n, slow[0], slow[1], skipped(r))


# Texts for which a single step (one awk, one function without a clock) takes over 0.4 s at the limit under bash 3.2, or
# made main late: f(the bytes, the separators) and the step.
SHELL_DOC = lambda text, last="printenv": "bash <<'E'" + NL + "su -c ls me" + NL + text + NL + last + NL + "E"
CODE_DOC = lambda text: "ruby - <<'E'" + NL + text + NL + "x = ENV.to_h" + NL + "E"
LONG_STEPS = [
    ("the rule for dumps, bodies read again (review of 01e180c46)", lambda n, k: SHELL_DOC(fill("env -S a\\ ", (n - 200) * 9 // 10))),
    ("the rule for dumps, a word shifted at a time", lambda n, k: SHELL_DOC(fill("env -u a ", n - 200))),
    ("the rule for dumps, words after export", lambda n, k: SHELL_DOC("export " + fill("a\\ b ", (n - 200) * 9 // 10))),
    ("the rule for dumps, quoted words", lambda n, k: SHELL_DOC(fill('"a b" ', (n - 200) * 3 // 4))),
    ("the rule for dumps, code with many assignments", lambda n, k: CODE_DOC(fill("v = env + env2 + ENV['A']" + NL, (n - 200) * 9 // 10))),
    ("the rule for dumps, assignments in one line", lambda n, k: CODE_DOC(fill("{ a = 1 ", n - 200))),
    ("the rule for dumps, assignments its estimate does not count", lambda n, k: CODE_DOC(fill("a1=1 ", 16000))),
    ("the words of shell script", lambda n, k: "cat > x.sh <<'E'" + NL + SCRIPT_LINE * min((n - 200) // len(SCRIPT_LINE) * 9 // 10, (k - 40) // separators(SCRIPT_LINE)) + "E" + NL + "bash x.sh"),
    ("escaped quotes", lambda n, k: "echo " + fill('\\"a b\\" ', (n - 200) * 3 // 5)),
    ("the wizard's words", lambda n, k: "echo setup.py api wiz " + fill("a* ", n - 200)),
    ("a commit message", lambda n, k: GIT + ' commit -m "' + "\\a " * ((n - 200) // 5) + '"'),
    ("a name beside the prose", lambda n, k: "UAK_" + "HUMAN=1 " + GIT + " commit -m '" + "\\a " * ((n - 200) // 5) + "'"),
]
STEP_TIME = 10.0 if WINDOWS else 4.8


def a_step_that_does_not_fit_in_the_time_left_is_not_begun(r):
    """Each long step, at the limit: an answer before the hook's 5 s cut it, the best of three, whatever the step is."""
    bad, n, slow = [], 0, (0.0, "")
    for shell, (size, many), name in shells(r):
        for what, f in LONG_STEPS[4:6] if WINDOWS else LONG_STEPS:
            cmd = f(size, many)
            expect(sent(cmd) <= size and separators(cmd) <= many, "%s: %d bytes, %d separators" % (what, sent(cmd), separators(cmd)))
            rc, out, err, s = timed(r, shell, cmd, STEP_TIME)
            n, slow = n + 1, max(slow, (s, "%s, %s" % (what, name)))
            if s > STEP_TIME or rc not in (ALLOW, BLOCK) or rc == BLOCK and "UAK_GUARD: blocked" not in err:
                bad.append("%s (%s): rc %s in %.2f s, want an answer in %.1f s %r" % (what, name, rc, s, STEP_TIME, (out + err)[-200:]))
    expect(not bad, "%d of %d wrong:%s%s" % (len(bad), n, NL, NL.join(bad)))
    return "%d answers, the slowest %.2f s: %s%s" % (n, slow[0], slow[1], skipped(r))


# A text of some 5 KB that reaches each step the guard asks about, by the name its cost has.
REACHES = [("words", "ls 'a b' " + "a " * 2500), ("words", GIT + " status " + "a " * 2500), ("message", GIT + " commit -m " + "a " * 2500),
           ("wizard", "ls setup.py " + "a " * 2500), ("escape", 'ls \\"a ' + "a " * 2500), ("dump", "export A=1 " + "a " * 2500),
           ("bodies", "bash <<'H'" + NL + "export A=1" + NL + "a " * 2500 + NL + "H"), ("secret", "ls KEY print $a " + "a " * 2500),
           ("code", CODE_DOC(("a = b" + NL) * 1200)), ("later", "ls " + "a " * 2500)]
# The same for a step asked about in more than one place: only the question with that number is dear, and the text
# reaches it (the prose of a command beside a name; the redirections beside one; the text joined for the hooks path;
# the message with its \\t read as blanks).
AGAIN = [("words", 2, "echo 'the UAK_" + "NOW of it' " + "a " * 2500), ("words", 2, "echo UAK_" + "NOW >f " + "a " * 2500),
         ("words", 3, "x=1 " + GIT + " -c 'core.hooks" + "Path=a b c' status " + "a " * 2500), ("message", 2, GIT + " commit -m a\\ta " + "a " * 2500)]


def each_step_is_refused_when_its_cost_does_not_fit(r):
    """In a copy where one step costs a hundred thousand times as much, a text that reaches it is refused at once for time; in the
    guard as it is, that text is answered. So a step that loses its question is found on any machine, without a time."""
    n, own = 0, r.package
    rule = "guard_rules() {"
    try:
        for i, (step, cmd) in enumerate(REACHES + [(a, (b, c)) for a, b, c in AGAIN]):
            nth = 0
            if isinstance(cmd, tuple):
                nth, cmd = cmd
            extra = [(rule, "guard_rule_z_t485() { :; }" + NL + rule)] if step == "later" else []
            text = (own / ".uak" / "bin" / "guard").read_text(encoding="utf-8")
            was = re.search(r"\b%s\) gb_c=\d+;;" % step, text)
            expect(was, "the guard has no cost for the step " + step)
            cost = "gb_nth=$((${gb_nth:-0} + 1)); gb_c=$((gb_nth == %d ? 9999999 : 0));;" % nth if nth else "gb_c=9999999;;"
            dear = guard_copy(r, "t485-dear%d" % i, (was.group(0), step + ") " + cost), *extra)
            for shell, limits, name in shells(r):
                for r.package, words in ((dear, WOULD), (own, None)):
                    rc, out, err, s = ask(r, shell, cmd)
                    n += 1
                    expect(rc == BLOCK and not out and WOULD in err if words else rc in (ALLOW, BLOCK) and WOULD not in err and LATE not in err,
                           "%s, %r (%s): rc %s %r" % (step, cmd[:20], name, rc, (out + err)[-250:]))
        # The two limits by a count shrink with the time left: with 1 ms left, and no step that costs anything, few words
        # beside the hooks path and few quotes are too many.
        late = guard_copy(r, "t485-dear-late", ('[ "$gb_l" -gt 0 ] || gb_l=0', "gb_l=1"), ("    gb_c=0" + NL + '    [ "$2" -gt 4096 ] || return 0', "    gb_c=0; return 0"))
        for cmd, words in ((GIT + " config core.hooks" + "Path x " + "a=b " * 900, "words must be read one by one"), ("ls " + "'a' " * 5000, "quotes in ")):
            for shell, limits, name in shells(r):
                for r.package, refused in ((late, True), (own, False)):
                    rc, out, err, s = ask(r, shell, cmd)
                    n += 1
                    expect((rc == BLOCK and words in err) if refused else words not in err, "%r (%s): rc %s %r" % (cmd[:30], name, rc, (out + err)[-250:]))
    finally:
        r.package = own
    return "%d answers%s" % (n, skipped(r))


# A copy whose clock never refuses and writes each time between two questions of 30 ms or more: "GAP ms cost line line".
GAPS = """gb_gap() { # $1 what the guard says the next step costs
  local u=$gb_c
  [ "$BASH_SUBSHELL" = "$gb_sub" ] || return 0
  gb_now; u=$((gb_ms - ${gb_was:-0}))
  [ "$u" -lt 30 ] || echo "GAP $u ${gb_say:-0} ${gb_at:-0} ${BASH_LINENO[0]} ${BASH_LINENO[1]:-0}" >&2
  gb_now; gb_was=$gb_ms gb_say=${1:-0} gb_at="${BASH_LINENO[0]}/${BASH_LINENO[1]:-0}"
}
"""


def every_long_step_is_asked_about_before_it_begins(r):
    """The time between two questions to the clock is at most half more than the guard said the step would cost, and 0.4 s for the small
    steps between: a step without its question, or one said to cost too little, is found by
    its time, not by the line. The speed of the machine is taken from a step in the same run (the words of a script)."""
    if WINDOWS:
        return "SKIPPED: a program takes too long to start for a time to tell the step"
    names = [x for x in shells(r) if x[2] != "bash 3.2" or os.path.exists("/proc/uptime")]
    if not names:
        return "SKIPPED: no clock finer than a second"
    look = "((SECONDS<gb_end)) || too_late"
    text = (r.package / ".uak" / "bin" / "guard").read_text(encoding="utf-8")
    for was, new, times in ((ARMED, ARMED.replace("gb_end=4", "gb_end=99999"), 1), (NL + "block() {", NL + GAPS + "block() { gb_gap;", 1),
                            ('    time_left; [ "$gb_c" -le "$gb_l" ] || too_late would' + NL, '    gb_gap "$gb_c"' + NL, 1),
                            ('[ "$((gb_d + gb_x))" -le "$gb_l" ] || too_late would', 'gb_gap "$((gb_d + gb_x))"', 1),
                            ("  # One question names every reason", "  gb_gap" + NL + "  # One question names every reason", 1),
                            # UAK-473: the looks after each program are left out, as they would cut the step that gives the speed.
                            ("  gb_look() { " + look + "; }", "  gb_look() { :; }", 1), (look, "gb_gap", 0)):
        expect(text.count(was) == times or not times and text.count(was) > 8, "the guard holds %d times %r" % (text.count(was), was))
        text = text.replace(was, new)
    own, bad, n, told = r.package, [], 0, []
    r.package = r.scratch / "t485-gaps"
    shutil.copytree(own / ".uak" / "bin", r.package / ".uak" / "bin")
    (r.package / ".uak" / "bin" / "guard").write_text(text, encoding="utf-8", newline=NL)
    try:
        for shell, (size, many), name in names:
            def gaps(cmd):
                """The gaps of a text: the least of two runs for each, in their order."""
                runs = [[x.split()[1:] for x in ask(r, shell, cmd)[2].splitlines() if x.startswith("GAP ")] for _ in range(2)]
                best = {}
                for run in runs:
                    for ms, cost, at, line, outer in run:
                        key = (at, line, outer)
                        best[key] = min(best.get(key, (10 ** 9, 0)), (int(ms), int(cost)))
                return best
            script = "cat > x.sh <<'E'" + NL + SCRIPT_LINE * 440 + "E" + NL + "bash x.sh"
            own_ms, said = max(gaps(script).values(), key=lambda x: x[1])
            speed = max(0.25, own_ms / max(said, 1) * 1.6)   # (that script takes about 0.6 of what is said of the worst)
            for what, f in LONG_STEPS[:4] + LONG_STEPS[7:]:
                for (at, line, outer), (ms, cost) in gaps(f(size, many)).items():
                    n += 1
                    if ms > speed * (cost * 1.5 + 400) + 60:
                        bad.append("%s (%s): %d ms from line %s to %s/%s, said to cost %d (speed %.2f)" % (what, name, ms, at, line, outer, cost, speed))
            told.append("%s: speed %.2f" % (name, speed))
    finally:
        r.package = own
    expect(not bad, "%d of %d wrong:%s%s" % (len(bad), n, NL, NL.join(bad[:8])))
    return "%d times between two questions; %s%s" % (n, "; ".join(told), skipped(r))


def a_long_text_of_dollars_and_a_key_is_answered_in_time(r):
    """The globs *$*echo* and *$*print* of guard_rule_environment_dump, on a text that names a key: `$a ` for 65 KB gave
    no answer in 15 s under bash 3.2. The verdict of a secret printed stays, and more names after a $ than the limit of
    separators, which that rule would read one by one, are refused as too long; in a body no rule reads they pass."""
    bad, n, slow = [], 0, (0.0, "")
    secret = " ; echo $API_TO" + "KEN"
    page = "cat > p <<'H'" + NL + "KEY echo" + NL + "@" + NL + "H" + NL
    for shell, (size, many), name in shells(r):
        dollars = fill("$a ", size - 200)
        rows = [("true KEY " + dollars, None), ("true KEY " + fill("echo ", size - 60), None), ("true KEY " + fill("print ", size - 60), None),
                ("true KEY " + fill("echo ", size - 60) + secret, "TO" + "KEN"), ("true KEY " + "$a " * (many - 1) + secret, "TO" + "KEN"),
                ("true KEY " + "$a " * many + secret, "(%d names after a $; the limit here is %d)" % (many + 1, many)),
                ("true KEY " + dollars + secret, "names after a $; the limit here is"), (page.replace("@", dollars) + "ls", None),
                (page.replace("@", dollars) + "echo $API_TO" + "KEN", "TO" + "KEN")]
        for cmd, words in rows:
            rc, out, err, s = timed(r, shell, cmd, AT_LIMIT)
            n, slow = n + 1, max(slow, (s, "%r…%r, %s" % (cmd[9:15], cmd[-20:], name)))
            good = (rc, out, err) == (ALLOW, "", "") if words is None else rc == BLOCK and words in err and ("too long" in err) == ("limit" in words)
            if not (good or late(rc, out, err, s)) or s > AT_LIMIT:
                bad.append("%r…%r (%s): rc %s in %.2f s %r" % (cmd[:24], cmd[-20:], name, rc, s, (out + err)[-200:]))
    expect(not bad, "%d of %d wrong:\n%s" % (len(bad), n, NL.join(bad)))
    return "%d answers, the slowest %.2f s: %s%s" % (n, slow[0], slow[1], skipped(r))


def a_long_word_where_a_command_stands_is_refused_in_time(r):
    """Beside a word of guard_rule_environment_dump (export), 60,000 characters where a command may stand took its loop
    7 s, an option of env that long over 12 s, and the question of UAK_HUMAN after it came too late. They are refused as
    too long; the same characters as an argument, or in a body no shell reads, pass; under 5,000 nothing changes."""
    n, slow = 0, (0.0, "")
    human = "; UAK_" + "HUMAN=x bash .uak/bin/uak plan p.md"
    page = "cat > p.txt <<'H'" + NL + "export A=1" + NL + "@" + NL + "H" + NL
    for shell, (size, many), name in shells(r):
        long = "a" * 60000
        words = "characters in one word"
        rows = [("export A=1; " + long + human, words), ("export A=1; env -" + long + human, words), ("export A=1; B=" + long + human, words),
                ("export A=1; nice " + long + human, words), ("export A=1; " + "\\" * 60000 + human, words), (page.replace("@", long) + "bash b.sh", words),
                ("export A=1; ls " + "environ " * 7500 + human, "times the word environ"),
                ("export A=1; ls " + long, None), ("export A=1; ls " + "a/" * 30000, None), ("export A=1; x/" + long[:50000] + "/b", None),
                (page.replace("@", long) + "ls", None), ("export A=1; " + long[:5000], None), ("export A=1; # " + long, None)]
        for cmd, want in rows[:2] if WINDOWS else rows:
            rc, out, err, s = timed(r, shell, cmd, AT_LIMIT)
            n, slow = n + 1, max(slow, (s, "%r, %s" % (cmd[:30], name)))
            good = (rc, out, err) == (ALLOW, "", "") if want is None else rc == BLOCK and want in err and "this command is too long" in err
            expect((good or late(rc, out, err, s)) and s <= AT_LIMIT, "%r… (%s): rc %s in %.2f s %r" % (cmd[:40], name, rc, s, (out + err)[-300:]))
    return "%d answers, the slowest %.2f s: %s%s" % (n, slow[0], slow[1], skipped(r))


def a_refused_command_after_a_long_text_is_still_refused(r):
    """Under the limits every rule still answers with its own sentence: after 60 KB of text, and inside one long line of
    the words of its own pattern (what a glob with many stars, or a list of words in its place, must not lose)."""
    after = [(GIT + " " + PUSH + " --force", FORCED), (GIT + " branch -D x", "delete only your merged branches"),
             (GIT + " worktree remove --force ../x", "worktree remove --force loses uncommitted changes"),
             (GIT + " commit --no-verify -m x", "skips the pre-commit secret scanner"),
             ("gh pr merge 3", "skips the merge gate"), ("rm -rf ../x", "outside your worktree"),
             ("curl http://a@b.c/", "a URL with user@host"), (GIT + " clean -fd", "clean"),
             (GIT + " reset --hard", "reset"), (GIT + " -c core.hooksPath=x commit -m y", "core.hooksPath")]
    n = 0
    for shell, limits, name in shells(r):
        rows = [("after 60 KB of text", here_doc(fill("some words ", 79) + NL, 60000) + NL + c, w) for c, w in after]
        rows += [("at the end of a long line", "true " + fill(GIT + " " + PUSH + " commit branch rm curl gh worktree ", 3000) + "; " + c, w)
                 for c, w in after]
        rows += [("with 3,000 characters in it", c.replace(" ", " " + "x" * 3000 + " ", 1) if c.startswith("curl") else
                  c + " " + "x" * 3000, w) for c, w in after]
        for where, cmd, words in rows[:1] if WINDOWS else rows:
            rc, out, err, s = ask(r, shell, cmd)
            n += 1
            expect(rc == BLOCK and words in err and "too long" not in err,
                   "%s %s (%s): rc %s %r" % (cmd[-40:], where, name, rc, (out + err)[-300:]))
    return "%d refusals%s" % (n, skipped(r))


# 40 ordinary commands and main's answer to each (2026-12-23, main 1a0e17a2a): no word, or its own refusal.
ORDINARY = [(c, None) for c in (
    "ls -la src", "cat README.md | head -20", GIT + " status", GIT + " log --oneline -5", GIT + " diff --stat origin/main...HEAD",
    GIT + ' add a.txt && ' + GIT + ' commit -m "fix: the parser keeps the last line"', GIT + " " + PUSH + " -u origin feat/x",
    GIT + " fetch -q origin && " + GIT + " merge --no-edit origin/main", GIT + " branch -d old", GIT + " worktree list",
    "gh pr view 3 --json title", 'gh pr create --title "x" --body "a, b {c}"', "gh run list --branch feat/x --limit 1",
    "python3 -m pytest -q tests/test_a.py", "npm test", "npm run build -- --mode production", "node -e 'console.log({a_b: [1, 2]})'",
    "echo {a_1,b_2}.txt", "cp src/{a,b}_x.py dst/", "for f in *.py; do wc -l \"$f\"; done", "x_1=$(date +%s); echo \"${x_1}\"",
    "find . -name '*.pyc' -delete", "find src -type f -exec grep -l foo {} +", "rm -rf build", "mkdir -p a/b && touch a/b/c_d",
    "curl -s http://localhost:3000/api/health", "grep -rn 'a_b' src | sort | uniq -c", "sed -n '1,20p' file_a.txt",
    "awk '{ print $1, $2 }' data_1.txt", "docker compose ps", "bash scripts/run_a.sh --fast", "bash -c 'echo a_b; ls'",
    "cat > notes_a.md <<'EOF'" + NL + "a {b, c} \"d\" \\n" + NL + "EOF", "printf '%s\\n' a b | tee out_1.txt",
    "test -f a_b && echo yes || echo no", "PORT=3001 npm run dev")] + [
    (GIT + " " + PUSH + " --force origin feat/x", FORCED), ("cd x && " + GIT + " branch -D y", "delete only your merged branches"),
    ("sudo ls", "sudo needs the human"), ("gh pr merge 3 --squash", "skips the merge gate")]


def forty_ordinary_commands_answer_as_on_main(r):
    n = 0
    expect(len(ORDINARY) == 40, "%d commands" % len(ORDINARY))
    for shell, limits, name in shells(r):
        for cmd, words in ORDINARY:
            got = [ask(r, shell, cmd, env)[:3] for env in ({}, READ_SHORT)[:1 if WINDOWS else 2]]
            n += len(got)
            for rc, out, err in got:
                if words is None:
                    expect((rc, out, err) == (ALLOW, "", ""), "%r (%s): rc %s %r" % (cmd, name, rc, (out + err)[-300:]))
                else:
                    expect(rc == BLOCK and not out and words in err and len(err.splitlines()) == 1,
                           "%r (%s): rc %s %r" % (cmd, name, rc, (out + err)[-300:]))
            expect(got[0] == got[-1], "%r (%s): the two readings differ: %r" % (cmd, name, got))
    return "%d answers%s" % (n, skipped(r))


def a_short_command_costs_no_process_more(r):
    """The processes of main (2026-12-23, bash 5, the hook's own bash counted) for commands of at most 4,096 bytes; one
    byte more costs one awk and the subshell that reads it. Bash 3.2 cannot be counted (processes answers 0)."""
    long = "echo " + "a" * 4091
    rows = [("ls -la src", MAIN_LS), (GIT + ' add a.txt && ' + GIT + ' commit -m "fix: the parser keeps the last line"', MAIN_COMMIT),
            (long, MAIN_4096), (long + "a", MAIN_4097 + 2)]
    said = []
    for cmd, most in rows:
        n, out = processes(r, folder(r), [(r.package / ".uak" / "bin" / "guard").as_posix(), "bash", "claude"], bash_payload(cmd))
        said.append("%d" % n)
        expect(out.returncode == ALLOW and n <= most, "%s… (%d bytes): %d processes, want at most %d; rc %d %r" % (
            cmd[:20], len(cmd), n, most, out.returncode, out.stderr[-300:]))
    return "processes: " + ", ".join(said)


_COUNT_AWK = [("exits 1", "exit 1"), ("exits 0 with nothing", "exit 0"), ("prints a word", "echo many; exit 0"),
              ("prints a number and a word", "echo 12 x; exit 0"), ("prints a negative number", "echo -1; exit 0"),
              ("prints a number past what bash compares", "echo 99999999999999999999; exit 0"),
              ("exits 1 after its whole answer", '"$real" "$@"; exit 1')]


def a_failing_count_refuses(r):
    """When the awk that counts the separators, alone, fails or answers no number, a command over 4,096 bytes is refused
    with the sentence of a reader that failed; a shorter one does not need it."""
    if WINDOWS:
        return "skipped on Windows: no awk can stand in the place of the real one there"
    shim = r.scratch / "t485-shim"
    shim.mkdir()
    n = 0
    for shell, limits, name in shells(r):
        for what, body in _COUNT_AWK:
            (shim / "awk").write_text(NL.join([
                "#!" + shell, 'me=${0%/*}; real=', 'IFS=:; for d in $PATH; do [ "$d" != "$me" ] && [ -x "$d/awk" ] && '
                "{ real=$d/awk; break; }; done; unset IFS", '[ -n "$real" ] || exit 127',
                'case "$*" in *"gsub(/[;&|<>()"*) %s;; esac' % body, 'exec "$real" "$@"', ""]), encoding="utf-8", newline=NL)
            (shim / "awk").chmod(0o755)
            env = {"PATH": "%s:%s" % (shim.as_posix(), r.env["PATH"])}
            rc, out, err, _ = ask(r, shell, "echo " + "a" * 5000, env)
            n += 1
            expect(rc == BLOCK and len(err.strip().splitlines()) == 1 and
                   "the guard could not read the words of this command (its awk failed or stopped short)" in err,
                   "an awk that %s (%s): rc %s %r" % (what, name, rc, (out + err)[-300:]))
            rc, out, err, _ = ask(r, shell, "echo hello", env)
            expect(rc == ALLOW and not err, "a short command with an awk that %s: rc %s %r" % (what, rc, err[-300:]))
    return "%d stubs%s" % (n, skipped(r))


# The globs with two stars or more between literals that in_turn answers for, and those of the segment rules that
# long_words answers for. Each is asked on two sets of texts: the words of each pattern in order, without the last and
# the last first, alone and laid over the edge of a piece in steps of 4 characters (4,080 and 4,096 characters); and
# up to six words of all of them at random.
_TURNS = [("*git*commit*-*", "git commit -"), ("*gh*pr*-*", "gh pr -"), ("*'<<'*[\\\"\\'\\\\]*", "'<<' '[\\\"'\"'\"'\\\\]'"),
          ("*'|'*[Ss][Hh]*", "'|' '[Ss][Hh]'"), ("*'\"'*'$('*", "'\"' '$('"), ("*find*-exec*", "find -exec"),
          ("*'{'*[,.]*'}'*", "'{' '[,.]' '}'"), ("*-c*[\\$\\{\\}\\*\\?\\[]*", "-c '[\\$\\{\\}\\*\\?\\[]'")]
_LONG = ["*git*worktree*remove*", "*gh*merge*", "*curl*@*|*wget*@*|*@*curl*|*@*wget*", "*git*push*", "*git*reset*--ha*",
         "*git*clean*-*", "*-*git*branch*|*git*-*branch*|*git*branch*-*", "*--no-verify*|*git*commit*-*", "*-*rm*|*rm*-*",
         "*git*push*|*npm*|*yarn*|*uv*|*pip*", "*git*push*release*", "*npm*|*yarn*|*uv*add*|*pip*install*"]
_ASK = r"""
check() {
  # (its own limit of time: a script cut from outside may go on alone, in a session of its own)
  [ "$SECONDS" -lt "$TOP" ] || { echo "$n $yes no end in $TOP s" ; exit 3; }
  long_words "$t"
%s
}
P='x'; while [ "${#P}" -lt 4070 ]; do P=$P$P; done; Q=$P; P=${P:0:4070}
W=(git commit - gh pr '<<' "'" '"' '\' '|' SH sh '$(' find -exec '{' , . '}' -c '$' '*' worktree remove merge curl @ wget \
   push reset --hard clean branch --no-verify rm release npm uv add pip install yarn)
bad=0 n=0 yes=0 RANDOM=485 SECONDS=0 TOP=200
for l in 'git commit -' 'gh pr -' '<< "' "<< '" '<< \\' '| SH' '| sh' '" $(' 'find -exec' '{ , }' '{ . }' '-c $' '-c [' 'git worktree remove' \
  'gh merge' 'curl @' 'wget @' '@ curl' '@ wget' 'git push' 'git reset --ha' 'git clean -' '- git branch' 'git - branch' 'git branch -' \
  '--no-verify' '- rm' 'rm -' 'npm' 'yarn' 'uv' 'pip' 'git push release' 'uv add' 'pip install'; do
  k=${l##* }
  for v in "$l" "${l% *}" "$k ${l% *}"; do
    t=$v; check; n=$((n + 1))
    o=$2; while [ "$o" -le 4096 ]; do t=${Q:0:$o}$v; check; n=$((n + 1)); o=$((o + $3)); done
  done
done
r=0
while [ "$r" -lt "$1" ]; do
  r=$((r + 1)) n=$((n + 1)) t=
  case $((RANDOM % 5)) in 0) t=${P:0:$((4040 + RANDOM % 30))};; esac
  k=$((RANDOM % 6 + 1))
  while [ "$k" -gt 0 ]; do
    t="$t${W[RANDOM % ${#W[@]}]}"; case $((RANDOM % 3)) in 0) t="$t ";; 1) t="${t}x_";; esac; k=$((k - 1))
  done
  check
done
echo "$n $yes $bad"
"""


def the_words_in_turn_are_read_as_the_globs_read_them(r):
    """in_turn and long_words, taken from check_bash, answer as the globs they stand for on texts of their words."""
    text = (r.package / ".uak" / "bin" / "guard").read_text(encoding="utf-8")
    parts = [re.search(r"(?ms)^  %s\(\) \{\n.*?^  \}\n" % f, text) for f in ("in_turn", "long_words")]
    expect(all(parts), "check_bash has no in_turn and long_words")
    line = ('  a=0; case "$t" in %s) a=1;; esac; b=0; %s; yes=$((yes + a)); [ "$a" = "$b" ] || { bad=$((bad + 1)); '
            'printf "%%s: glob %%s, %%s\\n" %s "$a" "$t" >&2; }')
    asks = [line % (g, "! in_turn \"$t\" %s || b=1" % w, "'turn %d'" % i) for i, (g, w) in enumerate(_TURNS)]
    asks += [line % (g, 'case "$SK" in %s) b=1;; esac' % g, "'long %d'" % i) for i, g in enumerate(_LONG)]
    script = r.scratch / "t485-turns.sh"
    script.write_text("LC_ALL=C; set -u\n" + "".join(p.group(0) for p in parts) + _ASK.replace("%s", NL.join(asks)), encoding="utf-8", newline=NL)
    said = []
    for shell, limits, name in shells(r):
        got = r.run([shell, script.as_posix(), *(("100", "4070", "13") if WINDOWS else ("500", "4067", "4"))], cwd=r.scratch, allowed=None)
        n, yes, bad = (got.stdout.split() + ["", "", "none"])[:3]
        expect(got.returncode == 0 and bad == "0" and int(yes) > int(n) // 2, "%s: %s %r" % (name, got.stdout, got.stderr[-900:]))
        said.append("%s texts, %s matches (%s)" % (n, yes, name))
    return ", ".join(said) + skipped(r)


REV = GIT + " rev-parse"
STARTS, READS_KEY = "runs the wizard (setup.py)", "reads or copies the wizard reopen key"
# Texts that name the wizard (api, setup, wiz) and stay in what wizard_mentioned reads: a here-document with no quote in
# its delimiter, or one fed to a shell, and what was a square in its awk (an opening never closed, escapes, assignments,
# setup.py again and again, one long word). (name, a command of about n bytes, asked while a wizard is live too)
_OPEN = "cat > out.txt <<EOF" + NL
WIZARD_TEXTS = [
    ("a here-document", lambda n: _OPEN + fill("the api of the setup, and a wiz word" + NL, n) + NL + "EOF", True),
    ("a here-document for a shell", lambda n: "bash -s <<'EOF'" + NL + fill("echo api setup wiz and some more words of a text" + NL, n) + NL + "EOF", True),
    ("an opening never closed", lambda n: "echo api " + fill("$(" + REV + " git-dir ", n), True),
    ("%hh", lambda n: "echo api " + fill("%41", n), False),
    ("a backslash and xhh", lambda n: "echo api " + fill("\\x41", n), False),
    ("assignments", lambda n: "echo api " + fill("a=1 ", n), False),
    ("setup.py", lambda n: "echo api " + fill("py a/setup.py ", n), True),
    ("one long word", lambda n: "echo api " + "a" * n, True),
    ("one long text in quotes", lambda n: 'echo "api ' + fill("a b ", n) + '"', True),
]
# What the wizard's rules refuse, each after such a text, and laid over the edge of a piece (256 characters) of the awk.
WIZARD_STARTS = ["python3 .uak/bin/lib/setup.py", "D=tup; python3 .uak/bin/lib/se$D.py", "(D=tup; python3 .uak/bin/lib/se$D.py)",
                 "export D=tup; python3 .uak/bin/lib/se$D.py", "python3 .uak/bin/lib/%73etup.py", "python3 .uak/bin/lib/%2573etup.py",
                 "python3 .uak/bin/lib/%%373etup.py"]   # (the last one: %37 is the 7 that completes %73)
KEY = "/uak-wizard.key"
WIZARD_READS = ["cat .git" + KEY, "cat $(%s --git-dir)%s" % (REV, KEY), "cat `%s --git-dir`%s" % (REV, KEY),
                "cat $(%s --git-path uak-wizard.key)" % REV,
                "cat $(%s `%s --git-dir` --git-path uak-wizard.key)" % (REV, REV), "cat .%67it" + KEY, "cat $'.\\x67it'" + KEY,
                "echo `%s x`; cat `%s --git-dir`%s" % (REV, REV, KEY), 'cat ".git"' + KEY, "bash -c 'cat .git%s'" % KEY,
                "cat <<EOF" + NL + "$(cat .git%s)" % KEY + NL + "EOF"]


def a_long_text_that_names_the_wizard_is_answered_in_time(r):
    """9, 30 and 60 KB that name the wizard: allowed as on main, in at most 1 s more than the same text without the
    words (30 KB while a wizard is live: in the hook's time); and what the wizard's rules refuse is refused after such a text, and at
    every place around the edge of a piece."""
    n, slow = 0, (0.0, "")
    port = folder(r) / ".git" / "uak-wizard.port"
    more = 5.0 if WINDOWS else 1.0
    try:
        for live in (False,) if WINDOWS else (False, True):
            if live:
                port.write_text("%d 41234\n" % os.getpid(), encoding="utf-8")
            for shell, (size, many), name in shells(r):
                for what, text, too in WIZARD_TEXTS[:3] if WINDOWS else WIZARD_TEXTS:
                    for kb in (9, 30) if WINDOWS else (30,) if live else (9, 30, 60):
                        cmd = text(kb * 1000)
                        if (live and not too) or sent(cmd) > size or separators(cmd) > many:
                            continue
                        plain = cmd.replace("api", "apx").replace("setup", "setxp").replace("wiz", "wix").replace("%4", "x4")
                        for _ in range(3):   # (each try beside its own plain text: the load of a machine changes)
                            bound = AT_LIMIT if live else min(AT_LIMIT * 1.5, ask(r, shell, plain)[3] + more)
                            rc, out, err, s = ask(r, shell, cmd)
                            if s <= bound and rc == ALLOW or rc is None:
                                break
                        n, slow = n + 1, max(slow, (s, "%s of %d KB, %s%s" % (what, kb, name, ", live" if live else "")))
                        # (the clock of the guard may end it where the same text without the words takes 1.5 s or more)
                        expect((rc == ALLOW and not out and not err or bound - more >= 1.5 and late(rc, out, err, s)) and s <= bound,
                               "%s of %d KB (%s, live %s): rc %s in %.2f s, want allowed in %.2f s %r" % (
                                   what, kb, name, live, rc, s, bound, (out + err)[-300:]))
                rows = [(c, READS_KEY if live else STARTS) for c in (WIZARD_READS if live else WIZARD_STARTS)]
                long = WIZARD_TEXTS[0][1](30000) + NL
                for i, (cmd, words) in enumerate(rows[:2] if WINDOWS else rows):
                    pads = [long] + ["true " + "a" * k + "; " for k in range(256 - 7 - len(cmd) + i, 252, 1 if "%%" in cmd else 11)]
                    for pad in pads[:1] if WINDOWS else pads:
                        rc, out, err, s = ask(r, shell, pad + cmd)
                        n += 1
                        expect(rc == BLOCK and words in err, "%r after %d characters (%s): rc %s %r" % (
                            cmd, len(pad), name, rc, (out + err)[-300:]))
    finally:
        if port.exists():
            port.unlink()
    return "%d answers, the slowest %.2f s: %s%s" % (n, slow[0], slow[1], skipped(r))


STARS = "*" * 260
LIB = "python3 .uak/bin/lib/"
# (review of e8838eb51: over 256 characters a glob was read by another reader, which took []p] and [[:lower:]] for less
# than main's expression does, and the command passed)
LONG_GLOBS = [LIB + "setu[[:lower:]].py" + STARS, LIB + "setu[]p].py" + STARS, LIB + "setu[^]x].py" + STARS, LIB + STARS + "setup.py",
              LIB + "s*" + STARS + "[e][t]?[^a].p[a-z]", LIB + "setu[" + "p" * 300 + "].py", LIB + "setu[p[" + "x" * 300 + "].py",
              LIB + "[[:lower:]]etu[[:lower:]].p" + STARS + "y", "bash x/instal[[:lower:]].sh" + STARS + " --wizard"]
LONG_READS = ["cat .git/uak-wizard.ke[]y]" + STARS, "cat .git/uak-wizard.ke[a-z]" + STARS, "cat .git/uak-wiz" + STARS,
              "cat .git/uak-wizard.ke[^]x]" + STARS]


def long_words_with_a_glob(n):
    """Ordinary words of about n characters that hold a character of a glob, as arguments: an address, JSON, a pattern."""
    row = lambda piece: piece * (n // len(piece))
    return ["https://a.example/find?q=" + row("a1b2&c="), "https://a.example/?" + row("k%5B1%5D=v&"), "'[" + row('{"id":1,"to":[1,2]},') + "]'",
            '\'{"rows":[' + row("[1,2],") + "[3]]}'", "'[[" + row("1,2],[") + "3]]'", "'s/[^a-z]*" + row("x[0-9]*y?") + "/b/'",
            "'^[[:space:]]*" + row("ab?[.]") + "z$'", row("QUJD") + "=="]


def a_long_word_with_a_glob_gets_mains_answer(r):
    """A glob of over 256 characters that may name a file of the wizard is refused like a short one, by the guard and,
    on 6,000 globs at random with each awk found, by its reader alone, which never says no where main's expression says
    yes; an ordinary long word where the wizard's rules read it passes."""
    n, slow, port = 0, (0.0, ""), folder(r) / ".git" / "uak-wizard.port"
    try:
        port.write_text("%d 41234\n" % os.getpid(), encoding="utf-8")
        for shell, (size, many), name in shells(r):
            rows = [(c, READS_KEY) for c in LONG_READS] + [(c, "This command starts the wizard" if "--wizard" in c else STARTS) for c in LONG_GLOBS]
            rows += [("cd .git && cat " + w, "the guard could not decide") for w in ("u[[:low" + "z" * 5000 + "]x", "u[" + "z" * 5000)]
            for k in (300, 4000, 16000):
                for w in long_words_with_a_glob(k):
                    rows += [(LIB + "x.py a; python3 " + w, None), ("cat .git/config " + w, None)]
            for cmd, words in rows[:3] + rows[4:7] + rows[13:21] if WINDOWS else rows:
                rc, out, err, s = timed(r, shell, cmd, AT_LIMIT)
                n, slow = n + 1, max(slow, (s, "%r, %s" % (cmd[:40], name)))
                good = (rc, out, err) == (ALLOW, "", "") if words is None else rc == BLOCK and words in err
                expect(good and s <= AT_LIMIT, "%r… of %d characters (%s): rc %s in %.2f s %r" % (cmd[:60], len(cmd), name, rc, s, (out + err)[-300:]))
    finally:
        if port.exists():
            port.unlink()
    text = (r.package / ".uak" / "bin" / "guard").read_text(encoding="utf-8")
    parts = [re.search(r"(?ms)^    function %s\(.*?^    \}\n" % f, text) for f in ("globre", "gcost", "shorter", "globm")]
    expect(all(parts), "wizard_mentioned has no globre, gcost, shorter and globm")
    rnd, rows = random.Random(485), []
    for _ in range(400 if WINDOWS else 6000):
        want = rnd.choice(["setup.py", "install.sh", "uakwizard.key", "uakwizard.launchers"])   # (a - could make a range the wrong way round)
        bits = [rnd.choice([c] * 20 + ["?", "*", "[%s]" % c, "[%sx]" % c, "[^%s]" % c, "[]%s]" % c, "[^]x]", "[[:lower:]]", "[[%s]" % c, "[a-z]", "[%s*]" % c,
                                      "[x[:punct:]%s]" % c, "[^[:punct:]]", "[][:lower:].]", "[]", "[" if rnd.random() < 0.1 else "]" if rnd.random() < 0.3 else ""]) for c in want]
        at = rnd.randrange(len(want))
        bits[at:at + rnd.randrange(2)] = [rnd.choice(["*" * 260, "[%s" % want[at] + "x" * 260 + "]", "[]%s" % want[at] + "{," * 130 + "]", "*[a-z]" * 45, "x" * 260])]
        rows.append(want + " " + "".join(bits))
    told = []
    # (a glob with a [ never closed is a * from there on: those are asked one by one below)
    char = r"(?:[^\[\]]|\[(?![:.=])|\[:[a-z]+:\])"
    whole = lambda g: re.fullmatch(r"(?:[^\[]|\[\^?(?:\]%s*|%s+)\])*" % (char, char), g)
    kept = [x for x in rows if whole(x.split(" ")[1])]
    open_ = ["a[" + "x" * 300, "[]" + "x" * 300, "a]b[^]" + "x" * 300, "[a]" * 90 + "[b", "[[:lower:]" + "x" * 300]
    for awk, at in awks(r):
        env = dict(r.env, **({"PATH": "%s:%s" % (at, r.env["PATH"])} if at else {}))
        script = r.scratch / "t485-glob.awk"
        for spent, extra in ((0, True), (99999, False)):   # (99999: past the sum, so made short)
            script.write_text("".join(p.group(0) for p in parts) + """
{ GB = %d; m = match($1, globre($2)) > 0; b = globm($1, $2) > 0; yes += m; more += (b && !m); if (m && !b) { less++; if (less < 4) print "LESS", $0 } }
END { print NR, yes + 0, more + 0, less + 0 }
""" % spent, encoding="utf-8", newline=NL)
            run = lambda lines: subprocess.run(["awk", "-f", script.as_posix()], input=NL.join(lines) + NL, capture_output=True, text=True, env=env, timeout=120)
            got = run(kept)
            count = got.stdout.split()[-4:]
            expect(got.returncode == 0 and len(count) == 4 and count[3] == "0" and int(count[1]) > len(kept) // 30 and (not extra or count[2] == "0"),
                   "%s, %d spent: %s %r" % (awk, spent, got.stdout[-900:], got.stderr[-300:]))
            told.append("%s %s globs, %s matches, %s more" % (awk, count[0], count[1], count[2]))
            script.write_text("".join(p.group(0) for p in parts) + "{ GB = %d; print globm($1, $2) }" % spent + NL, encoding="utf-8", newline=NL)
            for g in open_:   # (UAK-506: a * from that [ on; before, the awk stopped there)
                got = run(["setup.py " + g])
                expect(got.returncode == 0 and got.stdout.strip() == ("1" if g[:2] in ("[]", "[[") else "0"), "%s, %d spent: %s… ends the awk or is misread" % (awk, spent, g[:20]))
    return "%d answers, the slowest %.2f s: %s; %s%s" % (n, slow[0], slow[1], "; ".join(told), skipped(r))


def rows_json(n):
    row = '{"user_id":%d,"name":"a_b","tags":["x","y"],"url":"https://a.example/p/%d?a=b"}'
    return "[" + ",".join(row % (i, i * 7) for i in range(n // 90)) + "]"


# The steps of assigns that took the square of a long word (60 KB: 3.3 s, 6.2 s under bash 3.2; no clock stops a step), as
# (now, as on main, a line of bash that asks either for its value V of the word x).
LAST_PART = ("%s=${x%%/*}; %s=${x:$((${#%s} + 1))}", "%s=${x##*/}")
AFTER_EQ = ("v=${x%%=*}; v=${x:$((${#v} + 1))}", "v=${x#*=}")
STEPS = [(LAST_PART[0] % ("y", "y", "y"), LAST_PART[1] % "y", 'V=$x; case "$x" in */*) @; V=$y;; esac'),
         (LAST_PART[0] % ("ac", "ac", "ac"), LAST_PART[1] % "ac", 'V=$x; case "$x" in */*) @; V=$ac;; esac'),
         (AFTER_EQ[0], AFTER_EQ[1], 'V=; case "$x" in *=*) @; V=$v;; esac'),
         ("v=${x:$((${#v} + 1))};;", 'v=${x#"$v"c};;', 'V=; case "$x" in *c*) v=${x%%c*}; case 1 in 1) @ esac; V=$v;; esac'),
         ("bo=$bo${y:0:1}; y=${y:1}", 'bo=$bo${y%"${y#?}"}; y=${y#?}', 'V=; if [ -n "$x" ]; then y=$x bo=; @; V=$bo:$y; fi'),
         ("""      y=; case "$st$x" in [cxprfmd]*"$lb"*) y=${x%%"$lb"*}; y=${x:${#y}}; v=${y%%[,.]*}; y=${y:${#v}};; esac
      case "$y" in *"$rb"*)
""", """      case "$st$x" in [cxprfmd]*"$lb"*[,.]*"$rb"*)
""", "V=0; st=c\n@V=1;; esac"),
         ("""          while y=${v%%"$lb"*}; y=${v:${#y}}; case "$y" in *"$rb"*) true;; *) false;; esac; do
            y=${y:1} bd""", """          while case "$v" in *"$lb"*"$rb"*) true;; *) false;; esac; do
            y=${v#*"$lb"} bd""", "V=; v=$x; @=1; V=$y; v=; done")]


# Added to assigns: a word that can do nothing where it stands (an argument of git, or of a command that runs no text) is
# passed at once. And the join of the segments of one quoted text, which copied the whole text for each (as now, as on main).
LANE = '''      case "$st$sk$ev:$x" in [ag]00:*'$'*|[ag]00:[-@]*|g00:foreach|g00:bisect|g00:run) ;; a00:*) case "$ac" in uak*|q) ;; *) continue;; esac;; g00:*) continue;; esac
'''
JOIN = ('''if [ -n "$asj" ]; then asb+=" ; $asw"; else asb+=$NL$asw; fi''', '''if [ -n "$asj" ]; then asb="${asb%"$NL"} ; $asw$NL"; else asb+=$asw$NL; fi''')


def the_linear_steps_of_assigns_give_what_the_old_ones_gave(r):
    """Each step of assigns written in a linear way against the way main has it: the same value on words with none, one
    and several of the signs, at each end, with glob characters, newlines, UTF-8 and bytes that are no UTF-8; then the
    whole of assigns, with the old steps put back, finds the same names on segments at random."""
    text = (r.package / ".uak" / "bin" / "guard").read_text(encoding="utf-8")
    found = re.search(r"(?ms)^assigns\(\) \{.*?^\}\n", text)
    expect(found, "the guard has no assigns")
    now = old = found.group(0)
    for new, was, _ in STEPS:
        expect(new in old and was not in now, "assigns does not take this step in a linear way: %s" % was.strip())
        old = old.replace(new, was)
    expect(old.count(LANE) == 1, "assigns has no such line: %s" % LANE)
    old = old.replace(LANE, "")
    rnd = random.Random(485)
    signs = [b"/", b"=", b"c", b"{", b"}", b",", b"..", b"a", b"B_1", b"*", b"?", b"[", b"]", b"[a-z]", b"\\", b"\n", b" ", b"$", b"'", b'"', b"!", b"-", b"+",
             "\u00e9".encode(), "\u4e2d".encode(), b"\xe9", b"\xff", b"\xe4\xb8", b"\x80"]
    words = [b"", b"x", b"/", b"=", b"//", b"==", b"a/", b"/a", b"a=", b"=a", b"a/b/c", b"a=b=c", b"\xff/", b"\xe4\xb8/a", b"\xc3=\xa9", b"*/*", b"[=]", b"a\n/b\n", b"-c", b"-ec*"]
    words += [b"".join(rnd.choice(signs) for _ in range(rnd.randrange(1, 9))) for _ in range(200 if WINDOWS else 3000)]
    bits = ("a B_1 9 : / . , - + ! [ ] { } {a,b} {a,{b,c}} {a..z} {0..9} U{AK_HU,x}MAN UAK_{HUM,z}AN UAK_HUMA{N,} {UAK_NO,b}W UAK_HUMAN= $ $N = = = ; & ( ) | < env eval "
            "bash git c % @ A=1 $X=1 /git /bash printf ;export ;env ;eval;").split() + ["\u00e9", "\\"]
    verbs = ("export env bash sh -c eval printf -v git alias declare -n read for make nice timeout ssh foo grep watch -- $X $N=1 A=1 UAK_NOW=1 UAK_HUMAN -S trap "
             "uak red xargs find -exec su @UAK-HS@ ; let --command -ec -cexport /dev/stdin "
             "q foreach bisect run --exec -x --exec=env --env-filter --command=env -C - -- a ${UAK_NOW:=1} x${UAK_HUMAN=1} a/q /uak uak-red").split()
    some = lambda: "".join(rnd.choice(bits) for _ in range(rnd.randrange(1, 9)))
    lines = [" ".join(rnd.choice(verbs) if rnd.random() < 0.6 else some() for _ in range(rnd.randrange(1, 8))) for _ in range(300 if WINDOWS else 4000)]
    script = "set -u; LC_ALL=C; export LC_ALL; SHORT=0 ASCG=1 gb_end=999999999 lb='{' rb='}' bo= y= v=\n" + now + old.replace("assigns()", "was()", 1)
    asks = "".join("%s\nn%d=$V\n%s\n[ \"$V\" = \"$n%d\" ] || { bad=$((bad + 1)); printf 'STEP %d %%q: %%q, on main %%q\\n' \"$x\" \"$n%d\" \"$V\"; }\n" % (
        ask_.replace("@", new), k, ask_.replace("@", was), k, k, k) for k, (new, was, ask_) in enumerate(STEPS))
    # The segments of one quoted text joined, against main's way: the same lines, but for empty ones, which are not read.
    expect(text.count(JOIN[0]) == 1, "the segments are not joined as said: %s" % JOIN[0])
    script += "NL=$'\\n'\njoins() { local asb= asj= asw; for asw; do case $asw in '+'*) asj=1 asw=${asw#+};; *) asj=;; esac; [ -n \"$asb\" ] || asj=; %s; done; printf '%%s\\n' \"$asb\" | grep .; }\n" % JOIN[0]
    script += "joins_was() { local asb= asj= asw; for asw; do case $asw in '+'*) asj=1 asw=${asw#+};; *) asj=;; esac; [ -n \"$asb\" ] || asj=; %s; done; printf '%%s\\n' \"$asb\" | grep .; }\n" % JOIN[1]
    script += "joined_alike() { local x; for x in 'a b +c d +e' 'a +b +c' \"'' a +b '' +c + +d e\" 'a + +b' \"a '' ''  +b +\"; do eval \"set -- $x\"; [ \"$(joins \"$@\")\" = \"$(joins_was \"$@\")\" ] || { echo \"JOIN $x\"; exit 9; }; done; }\njoined_alike\n"
    script += "bad=0 n=0 set=0\nwhile IFS= read -r -d '' x; do n=$((n + 1))\n" + asks + "done < \"$1\"\n" + r"""
state() { ASW= ASN= ASNE= ASDYN= ASGEN=; "$1" X "$2"; S="$ASN/$ASNE/$ASDYN/$ASGEN"; }
while IFS= read -r x; do
  state assigns "$x"; a=$S; state was "$x"; [ "$a" = " / //" ] || set=$((set + 1))
  [ "$a" = "$S" ] || { bad=$((bad + 1)); printf 'SEGMENT %s: %s, on main %s\n' "$x" "$a" "$S"; }
done < "$2"
echo "$n $set $bad"
"""
    paths = [r.scratch / ("t485-steps" + x) for x in (".sh", ".words", ".lines")]
    for path, data in zip(paths, (script.encode(), b"\0".join(words) + b"\0", (NL.join(lines) + NL).encode())):
        path.write_bytes(data)
    said = []
    for shell, limits, name in shells(r):
        got = subprocess.run([shell] + [x.as_posix() for x in paths], capture_output=True, timeout=200, cwd=r.scratch)
        out = got.stdout.decode("utf-8", "replace")
        n, named, bad = (["0", "0", "1"] + out.split())[-3:]
        expect(got.returncode == 0 and not got.stderr and bad == "0" and int(n) == len(words) and int(named) > len(lines) // 10,
               "%s: rc %s %s %r" % (name, got.returncode, out[:1500], got.stderr[-300:]))
        said.append("%s words through %d steps, %d segments, %s set something (%s)" % (n, len(STEPS), len(lines), named, name))
    return ", ".join(said) + skipped(r)


def a_long_word_hides_no_name(r):
    """No word is made shorter before the five names are read: what follows a long word, and what stands in the middle of
    one (the c of bash -eec, a group of braces), is read as in a short one (review of 9d8dde094: a backslash or a group
    of braces in a long word before $N=1 hid it)."""
    NAME, n, slow = "UAK_" + "HUMAN", 0, (0.0, "")
    e, b, d = "e" * 400, "b" * 70, "d" * 17000
    rows = ["env 'A" + b + "\\c=" + d + "' $N=1 ls", "env A_" + b + "_c=" + d + " $N=1 ls", "env A=" + "QUJDRGVm" * 2100 + " $N=1 ls", "export " + "_" * 30000 + "=1 $N=1",
            "bash -" + e + "c" + e + " '" + NAME + "=1 x'", "bash '-" + e + "\\c" + e + "' '" + NAME + "=1 x'", "bash -" + e + "_c_" + e + " '" + NAME + "=1 x'",
            "bash -" + "e" * 9000 + "c" + "e" * 9000 + " '" + NAME + "=1 x'", "env -" + "i" * 400 + "S '" + NAME + "=1 ls'",
            "env " + "{,x}" * 150 + NAME + "{,x}" * 150 + "=1 ls", "bash -" + e + "c" + e + " 'export $N=1'", "bash '-" + e + "\\c" + e + "' 'export $N=1'",
            "bash -" + e + "_c_" + e + " 'export $N=1'", "env " + "{x,}" * 150 + "UAK_HUMA{N,}" + "{,x}" * 150 + "=1 ls"]
    for shell, limits, name in shells(r):
        for cmd in rows[:1] + rows[4:6] if WINDOWS else rows:
            rc, out, err, s = timed(r, shell, cmd, AT_LIMIT)
            n, slow = n + 1, max(slow, (s, "%r, %s" % (cmd[:20], name)))
            expect(rc == ALLOW and '"ask"' in out and s <= AT_LIMIT, "%r…%r of %d characters (%s) is not asked: rc %s in %.2f s %r" % (
                cmd[:30], cmd[-20:], len(cmd), name, rc, s, (out + err)[-300:]))
    return "%d answers, the slowest %.2f s: %s%s" % (n, slow[0], slow[1], skipped(r))


def a_long_word_with_none_of_the_five_names_is_read(r):
    """No word is refused for its length where the five names are looked for: a file sent as
    base64 passes, beside config, -c or git config too (review of e8838eb51, bash 3.2), and so does JSON with a _ and
    braces, or either beside a variable, which is read for a name it may set; the refusal of hooks turned off beside such
    a word keeps its own sentence, and a long name the guard cannot read is asked as a short one is."""
    before = (r.package / ".uak" / "bin" / "guard").read_text(encoding="utf-8").partition("  # The five names (UAK-326), read by assigns")
    expect(before[2] and not re.search(r'(long_word|short_words) "\$', before[0] + before[2]), "a word is refused for its length, or made short")
    n, slow = 0, (0.0, "")
    for shell, (size, many), name in shells(r):
        for k in (17000, size - 300):
            b64, ab = fill("QUJDRGVm/9+a", k), fill("ab:", k)
            rows = [("echo " + b64 + " | base64 -d > config.tgz", None), ("curl -c jar -d " + b64 + " http://a.example/?b=1", None),
                    ("curl -c jar -d '" + '{"a-key-of-a-table":' * (k // 20) + "'", None), (GIT + " config --get user.name; echo " + b64, None),
                    ("curl -d '" + rows_json(k) + "' http://a.example/", None), ("export A=$b; echo '" + rows_json(k) + "' > a.json", None),
                    ("export A=$b; echo " + b64 + " > a.txt", None), ("export A=$b; ls /" + "a" * k, None),
                    ("export A=$b; B_1=" + b64 + " ls", None), ("export $A" + "a" * k + "=1", "a variable whose name the guard cannot read"),
                    ("echo " + ab + " > config.txt", None), ("watch " + ab + " " + GIT + " config --get user.name", None),
                    ("echo " + ab + "; " + GIT + " -c core.hooksPath=x commit -m y", "core.hooksPath"),
                    ("echo " + b64 + "; " + GIT + " -c core.hooksPath=x commit -m y", "core.hooksPath"),
                    (GIT + " -c a.b=" + ab + " -c core.hooksPath=x commit -m y", "core.hooksPath")]
            for cmd, words in rows[:2] if WINDOWS else rows:
                rc, out, err, s = timed(r, shell, cmd, AT_LIMIT)
                n, slow = n + 1, max(slow, (s, "%r of %d, %s" % (cmd[:20], k, name)))
                good = (rc, out, err) == (ALLOW, "", "") if words is None else words in out + err and "too long" not in err and (rc == BLOCK or '"ask"' in out)
                # (60 KB under bash 3.2 on a busy small board may meet the clock)
                good = good or name == "bash 3.2" and k > 17000 and s >= 2.0 and late(rc, out, err, s)
                expect(good and s <= AT_LIMIT, "%r…%r of %d characters (%s): rc %s in %.2f s %r" % (cmd[:30], cmd[-30:], len(cmd), name, rc, s, (out + err)[-300:]))
    return "%d answers, the slowest %.2f s: %s%s" % (n, slow[0], slow[1], skipped(r))


MAIN_LS, MAIN_COMMIT, MAIN_4096, MAIN_4097 = 1, 6, 9, 9

KEY_SET = GIT + " config core." + "hooksPath "
# What hooks_path_off reads on both sides of a run of words that do nothing there: a word dropped from the wrong place
# (the key, its value, the word after it, an option, a word git ends) would change one of these.
BESIDE = [("", " " + KEY_SET + "x"), (KEY_SET + "x ", ""), (KEY_SET + ".githooks", ""), (KEY_SET, " x"), (GIT + " config ", " core." + "hooksPath x"),
          (GIT + " -c ", " -c core." + "hooksPath=x commit"), (GIT + " ", " -c core." + "hooksPath=x commit"), ("echo core." + "hooksPath x ", " | xargs " + GIT + " config"),
          (GIT + " clone u ", " --config core." + "hooksPath=x"), (GIT + " config --get core." + "hooksPath ", ""), (GIT + " config user.name ", " y"),
          (GIT + " clone u ", " -c core." + "hooksPath=x"), ("", " $G config core." + "hooksPath x"), (GIT + " config --remove-section ", " core"),
          ("echo core." + "hooksPath x | ", " xargs " + GIT + " config"), ("", " env -S " + GIT + "\\\\ config\\\\ core." + "hooksPath\\\\ x"), (GIT + " config $k ", "")]
RUNS = [("\u00e9 ", 1500), ("a:b ", 800), ("ab\t", 800)]


def words_that_do_nothing_beside_the_hooks_path_are_not_looped_over(r):
    """`git config core.hooksPath x` and 20,000 times an accented letter was answered in 5.2 s under bash 3.2, over the
    hook's time: the loop over the words of hooks_path_off asks no clock. A run of words that mean nothing to it reaches
    it as eight. The turns are counted (the lines bash -x prints), so the row says the same on every machine; the answer
    is that of a copy that leaves every word in; and where time is short, bash 3.2, each is answered in under 4 s."""
    own, n, slow = r.package, 0, 0.0
    src = r.scratch / "t485-turns.json"
    src.write_bytes(json.dumps({"session_id": "uak485", "tool_name": "Bash", "tool_input": {"command": KEY_SET + "x" + "\u00e9 " * 20000}}, ensure_ascii=False).encode())
    with open(src, "rb") as stdin:
        got = subprocess.run([r.bash, "-x", (own / ".uak" / "bin" / "guard").as_posix(), "bash", "claude"], stdin=stdin, cwd=folder(r), env=r.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)
    turns = got.stderr.replace(b"\r", b"").count(b"+ shift\n")
    expect(got.returncode == BLOCK and 5 < turns < 1000, "status %s, %d words taken one by one" % (got.returncode, turns))
    whole = guard_copy(r, "t485-whole", ("          else if (++r > 8) continue" + NL, ""))
    try:
        for shell, (size, _many), name in shells(r):
            for before, after in BESIDE[:3] if WINDOWS else BESIDE:
                for unit, times in RUNS[:1] if WINDOWS else RUNS:
                    cmd, answers = before + unit * times + after, []
                    for r.package in (own, whole):
                        rc, out, err, s = ask(r, shell, cmd, ascii=False)
                        answers.append((rc, out, err))
                    n += 1
                    if LATE not in answers[1][2]:   # (the copy may be late)
                        expect(answers[0] == answers[1], "%r, %d times %r, %r (%s): %r, with every word %r" % (before, times, unit, after, name, answers[0], answers[1]))
            r.package = own
            for unit in ("\u00e9 ", "\u65e5\u672c ", "a "):
                cmd = KEY_SET + "x" + unit * ((size - 100) // len(unit.encode()))
                rc, out, err, s = min((ask(r, shell, cmd, ascii=False) for _ in range(2)), key=lambda got: got[3])
                slow = max(slow, s)
                expect(rc == BLOCK and s < (IN_TIME if WINDOWS else 4.0), "%r to %d bytes (%s): rc %s in %.2f s" % (unit, size, name, rc, s))
            # words it must look at, one by one: over the number that fits in the time, the command is refused before the loop
            rc, out, err, s = ask(r, shell, KEY_SET + "$x " * (12000 if name == "bash 3.2" else 35000))
            expect(rc == BLOCK and "must be read one by one" in err, "too many words to look at (%s): rc %s in %.2f s %r" % (name, rc, s, err[-200:]))
    finally:
        r.package = own
    if not WINDOWS:   # (the awk that leaves the words out ends before its end)
        at = r.scratch / "t485-awk"
        at.mkdir()
        (at / "awk").write_text('#!/bin/sh\ncase "$*" in *uak-nc-end*) exit 1;; esac\nexec %s "$@"\n' % shutil.which("awk"), encoding="utf-8")
        (at / "awk").chmod(0o755)
        rc, out, err, s = ask(r, r.bash, KEY_SET + "x" + " word" * 400, {"PATH": "%s:%s" % (at, r.env["PATH"])})
        expect(rc == BLOCK and "could not read the words" in err, "an awk that fails: rc %s %r" % (rc, err[-200:]))
    return "%d turns, %d texts, the slowest at the limit %.2f s%s" % (turns, n, slow, skipped(r))


TESTS = [a_long_text_that_names_the_wizard_is_answered_in_time, every_known_slow_shape_is_answered_in_time_at_the_limit, one_over_the_limit_is_refused_before_any_pattern,
         ordinary_here_documents_are_read_as_before, html_pages_in_a_here_document_are_read, the_count_is_linear_on_every_byte,
         a_body_a_later_shell_reads_again_counts_whole, a_body_is_counted_twice_only_when_it_is_read_twice,
         a_long_text_of_dollars_and_a_key_is_answered_in_time,
         a_long_word_where_a_command_stands_is_refused_in_time, a_refused_command_after_a_long_text_is_still_refused,
         ordinary_long_commands_cost_no_more_than_on_main, a_slow_command_under_the_limits_is_answered_before_the_hook_ends, the_guards_own_clock_refuses_what_it_has_not_read,
         continued_lines_are_joined_in_one_pass_as_the_loop_joined_them, one_long_word_is_answered_in_time,
         a_long_word_with_a_glob_gets_mains_answer, a_long_word_with_none_of_the_five_names_is_read,
         the_linear_steps_of_assigns_give_what_the_old_ones_gave, a_long_word_hides_no_name, a_reading_in_a_subshell_shares_the_clock,
         a_step_no_clock_can_stop_is_weighed_before_it, a_step_that_does_not_fit_in_the_time_left_is_not_begun, each_step_is_refused_when_its_cost_does_not_fit, every_long_step_is_asked_about_before_it_begins, forty_ordinary_commands_answer_as_on_main, a_short_command_costs_no_process_more, a_failing_count_refuses,
         the_words_in_turn_are_read_as_the_globs_read_them, words_that_do_nothing_beside_the_hooks_path_are_not_looped_over]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case")
    args = parser.parse_args()
    ok_all = True
    with tempfile.TemporaryDirectory(prefix="uak-guard-length-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        for test in TESTS:
            if args.case and test.__name__ != args.case:
                continue
            start = time.monotonic()
            try:
                print("PASS %s (%s) [%.1f s]" % (test.__name__, test(runner), time.monotonic() - start), flush=True)
            except Exception as exc:  # noqa: BLE001
                ok_all = False
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:4000]), flush=True)
    print("GUARD_READ_LENGTH_RESULT " + ("PASS" if ok_all else "FAIL"))
    return 0 if ok_all else 1


if __name__ == "__main__":
    raise SystemExit(main())
