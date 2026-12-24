#!/usr/bin/env python3
"""UAK-387: what `uak` echoes of an ID or a .uak-env line is cleaned, and `review --help` lists the causes.
Why (follow-ups 27, 29, 41): an ID with ESC or CR reached the terminal as typed, a .uak-env value with a bad character was
skipped without a word, and a reviewer had to probe with a write to learn the causes of a reject. The BYTES printed are
read. A hostile value reaches bash written as $'\\xNN', so no control character crosses a Windows command line. Real Git."""
import argparse
import json
import os
import re
import subprocess
import tempfile
import time
from pathlib import Path

from test_hack import Runner, expect, resolve_binary

MARK = "echo-marker"
CUT = "… (cut: %d characters)"
SECRET = b"mark-7"  # a .uak-env value: the skip line never shows it
TEN = "claim heartbeat checkpoint release log done review merge msg inbox".split()
# (the command with no identity and a skipped UAK_AGENT line, exit code, the first bytes of stderr on origin/main;
#  None = the No identity refusal of that command, b"" = nothing: the help goes to stdout).
LATE = [
    ("claim", 2, b"ERROR: Missing ID. Usage: claim ID "), ("claim zz", 2, b"ERROR: Invalid ID 'zz': use the task ID"),
    ("claim --help", 0, b""), ("claim HACK-001", 2, None),
    ("heartbeat", 2, b"ERROR: Missing ID. Usage: heartbeat ID\n"), ("heartbeat HACK-001", 2, None),
    ("checkpoint", 2, b"ERROR: Missing ID or --session.\n"), ("checkpoint HACK-001", 2, None), ("checkpoint --session", 2, None),
    ("release", 2, b"ERROR: Missing ID. Usage: release ID "), ("release HACK-001", 2, None),
    ("log", 2, b"ERROR: Missing ID. Usage: log ID "), ("log HACK-001 x", 2, None),
    ("done", 2, b"ERROR: Missing ID. Usage: done ID "), ("done HACK-001", 2, None),
    ("review", 2, b"ERROR: Missing ID. Usage: review ID "), ("review --help", 0, b""), ("review HACK-001", 2, None),
    ("merge", 2, b"ERROR: Missing ID. Usage: merge ID"), ("merge HACK-001", 2, None),
    ("msg", 2, b"ERROR: Usage: msg TO TEXT "), ("msg agent-2 hi", 2, None),
    ("inbox", 2, None), ("inbox --peek", 2, None),
]
# (what is typed, what is shown). No value holds "-digit" after a lower-case letter: norm_id would upper-case it.
TABLE = [
    (b"a\x1b[31mRED", "a?[31mRED"),
    (b"a\rOK fake", "a?OK fake"),
    (b"a\nERROR: fake", "a?ERROR: fake"),
    (b"A" * 5000, "A" * 40 + CUT % 4960),
    (b"$(touch %s)" % MARK.encode(), "$(touch %s)" % MARK),
    (b"`touch %s`" % MARK.encode(), "`touch %s`" % MARK),
    ("José 日本".encode(), "José 日本"),
    (("é" * 41).encode(), "é" * 40 + CUT % 1),
]


def word(value):
    """The bytes as one bash word, ASCII only."""
    return "$'%s'" % "".join("\\x%02x" % b for b in value)


def sh(f, line, **env):
    e = dict(f.r.env, UAK_AGENT="agent-1", UAK_NOW="1000000", UAK_REMOTE="origin", UAK_HUMAN="", **env)
    # From a file: Windows cuts a command line of about 8,000 characters, and a 5,000-character value is 20,000 here.
    script = f.base / "line.sh"
    script.write_bytes(line.encode("ascii") + b"\n")
    return subprocess.run([f.r.bash, script.as_posix()], cwd=f.worktrees[0], env=e, capture_output=True, timeout=120)


def forget(f):
    """A third identical refusal in ten minutes adds a LOOP line (core.sh loop_hint, by the real clock): its list is emptied,
    so a row that repeats a refusal reads the same bytes as the first time."""
    common = subprocess.run([f.r.git, "rev-parse", "--git-common-dir"], cwd=f.worktrees[0], env=f.r.env, capture_output=True, text=True)
    recent = (f.worktrees[0] / common.stdout.strip()) / "uak-errors.recent"
    expect(common.returncode == 0 and recent.parent.is_dir(), "the Git folder of the fixture: %r" % (common.stdout + common.stderr))
    if recent.exists():
        recent.unlink()


def clean(data, limit, what):
    bad = [b for b in data if (b < 32 and b != 10) or b == 127]
    expect(not bad, "%s: raw control bytes %r in %r" % (what, bad[:5], data[:400]))
    expect(len(data) <= limit, "%s: %d bytes: %r" % (what, len(data), data[:400]))


def a_bad_id_is_shown_cleaned(f):
    tail = ": use the task ID as in TASKS.md, e.g. HACK-012 (uak status lists them).\n"
    calls = ["heartbeat %s", "status --task %s", "checkpoint %s", "allow %s", "extend %s --add a.txt --why w"]
    for value, shown in TABLE:
        for call in calls:
            out = sh(f, "bash .uak/bin/uak " + call % word(value))
            what = "%s %r" % (call.split()[0], value[:30])
            expect(out.returncode == 2 and not out.stdout, "%s: %s %r" % (what, out.returncode, out.stdout[:200] + out.stderr[:200]))
            clean(out.stderr, 300, what)
            expect(out.stderr == ("ERROR: Invalid ID '%s'%s" % (shown, tail)).encode(), "%s: %r" % (what, out.stderr[:300]))
    # A flag where the ID goes is the other sentence of bad_id: same cleaning, same first words.
    for value, shown in ((b"--x\x1b[2J\r", "--x?[2J?"), (b"-" * 5000, "-" * 40 + CUT % 4960)):
        out = sh(f, "bash .uak/bin/uak status --task " + word(value))
        clean(out.stderr, 600, "flag")
        expect(out.stderr.startswith(("ERROR: Invalid ID '%s': status takes the task ID first. Usage: status " % shown).encode()),
               "flag: %r" % out.stderr[:300])
    out = sh(f, "bash .uak/bin/uak --json heartbeat " + word(b"a\x1b]0;t\x07"))
    o = json.loads(out.stdout.decode())
    expect(o["code"] == "invalid-id" and "Invalid ID 'a?]0;t?'" in o["message"], "json: %r" % out.stdout[:300])
    expect("\x1b" not in o["message"] and b"\x1b" not in out.stderr, "json keeps no ESC: %r" % out.stdout[:300])
    expect(not (f.worktrees[0] / MARK).exists(), "a value was executed")
    return "%d values x %d commands" % (len(TABLE), len(calls))


def a_skipped_uak_env_line_is_said(f):
    env_file = f.worktrees[0] / ".uak-env"
    before = env_file.read_bytes() if env_file.exists() else None
    said = "uak: .uak-env line %s skipped: its value has a character other than A-Z a-z 0-9 _ . - (value not shown)\n"
    try:
        hostile = [("UAK_AGENT", "José 日本".encode()), ("UAK_TASK", b"$(touch %s)" % MARK.encode()),
                   ("UAK_SESSION", b"\x1b[31mRED\rOK fake"), ("UAK_HUMAN", b"`touch %s`" % MARK.encode()),
                   ("UAK_AGENT_HUMAN", b"b " * 2500)]
        for key, value in hostile:
            # An empty value (wt writes one when there is no human), a key of no interest and a good line say nothing.
            env_file.write_bytes(b"UAK_AGENT_HUMAN=\nOTHER=\x1bno\nUAK_PORT=a b\nUAK_AGENT=agent-1\n" + key.encode() + b"=" + value)
            out = sh(f, "bash .uak/bin/uak version")
            clean(out.stderr, 200, key)
            expect(out.returncode == 0 and out.stderr == (said % key).encode(), "%s: %s %r" % (key, out.returncode, out.stderr[:300]))
        env_file.write_bytes(b"UAK_AGENT=a b\r\nUAK_TASK=c d\r\n")
        out = sh(f, "bash .uak/bin/uak version")
        expect(out.stderr == (said % "UAK_AGENT" + said % "UAK_TASK").encode(), "each line once: %r" % out.stderr)
        out = sh(f, "bash .uak/bin/uak --json version")
        expect(out.stderr == (said % "UAK_AGENT" + said % "UAK_TASK").encode(), "each line once under --json: %r" % out.stderr)
        json.loads(out.stdout.decode())
        # A NUL is dropped by bash's read, as before: no NUL and no other control byte is printed.
        env_file.write_bytes(b"UAK_AGENT=a\x00 \x1bb\n")
        out = sh(f, "bash .uak/bin/uak version")
        clean(out.stderr, 200, "NUL")
        expect(out.stderr == (said % "UAK_AGENT").encode(), "NUL: %r" % out.stderr)
        # A checkout with no identity at all. These ten commands end in the dispatcher's own process, so their line comes
        # LAST, after what the command printed before UAK-387 (the first words of a refusal stay the first words; the
        # prefixes below are what origin/main prints), once, with the key and the reason and never the value.
        env_file.write_bytes(b"UAK_AGENT=" + SECRET + b"\x07 il\n")
        none = b"ERROR: No identity. Prefix the command with your agent name: UAK_AGENT=NAME bash .uak/bin/uak %s ..."
        late = (said % "UAK_AGENT").encode()
        for call, code, start in LATE:
            out = sh(f, "export UAK_AGENT=; bash .uak/bin/uak " + call)
            err = out.stderr
            clean(err, 1200, call)
            start = (none % call.split()[0].encode()) if start is None else start
            if call.startswith("merge"):  # origin/main's first line there names the engine's path
                expect(err.startswith(b"uak merge: the gate runs the main checkout's engine (") and b"\n" in err, "%s: %r" % (call, err[:300]))
                err = err.split(b"\n", 1)[1]
            expect(out.returncode == code and err.startswith(start), "%s starts as before: %s %r" % (call, out.returncode, err[:300]))
            expect(err.endswith(b"\n" + late if start else late) and err.count(b"skipped") == 1 and err.count(b".uak-env line") == 1,
                   "%s says the skipped line once, last: %r" % (call, err[-400:]))
            # The value: nowhere in the line; the older No identity sentence shows it cleaned, once (test_worktree_identity).
            shown = b'its UAK_AGENT is "%s? il"' % SECRET
            expect(err.count(SECRET) == (1 if start.startswith(b"ERROR: No identity.") else 0)
                   and (shown in err) == start.startswith(b"ERROR: No identity."), "%s shows no value in the line: %r" % (call, err[:900]))
            if not start:
                expect(out.stdout.startswith(call.split()[0].encode() + b" ID "), "%s: its help: %r" % (call, out.stdout[:200]))
        expect(sorted(set(c.split()[0] for c, _, _ in LATE)) == sorted(TEN) and len(TEN) == 10, "a row per command: %r" % (LATE,))
        # --json: the outer run prints nothing on stderr (it ends before the command does); the object is the run, and its
        # "stderr" holds the refusal first and the line last, once. "message" and "code" are the refusal's, as before.
        # Every row but the two helps (22). Windows starts a process slowly: there the LAST row of each command runs (ten).
        rows = [row for row in LATE if row[2] != b""]
        if os.name == "nt":
            rows = list({row[0].split()[0]: row for row in rows}.values())
        expect(sorted(set(c.split()[0] for c, _, _ in rows)) == sorted(TEN) and len(rows) == (10 if os.name == "nt" else 22), "json rows: %r" % (rows,))
        for call, code, start in rows:
            forget(f)
            out = sh(f, "export UAK_AGENT=; bash .uak/bin/uak --json " + call)
            o = json.loads(out.stdout.decode())
            start = (none % call.split()[0].encode()) if start is None else start
            lines = [l for l in o["stderr"] if not l.startswith("uak merge: the gate runs")]
            outer = out.stderr  # merge: the line that names the engine is printed before the engine starts, as on origin/main
            if call.startswith("merge") and outer.startswith(b"uak merge: the gate runs the main checkout's engine (") and outer.count(b"\n") == 1:
                outer = b""
            expect(outer == b"" and out.returncode == code and o["exit"] == code, "json %s: %s %r" % (call, out.returncode, out.stderr[:300]))
            expect(("ERROR: " + o["message"]).encode().startswith(start.rstrip(b"\n")) and lines[0].encode().startswith(start.rstrip(b"\n")),
                   "json %s: the refusal first: %r" % (call, o))
            expect(lines[-1] == late.decode().rstrip("\n") and sum("skipped" in l for l in o["stderr"]) == 1 and len(lines) == 2,
                   "json %s: the line once, last: %r" % (call, o["stderr"]))
            expect((o["code"] == "no-identity") == start.startswith(b"ERROR: No identity."), "json %s: code %r" % (call, o["code"]))
            expect(out.stdout.count(SECRET) == 2 * start.startswith(b"ERROR: No identity."), "json %s: no value in the line: %r" % (call, out.stdout[:900]))
        # "Prints once" is read per LINE, not per key: each bad line is one thing to fix, and saying a key once would hide
        # that two more lines of it are wrong. Three bad lines of one key are three lines, early or late.
        env_file.write_bytes(b"UAK_AGENT=a b\nUAK_AGENT=c d\r\nUAK_AGENT=e f")
        out = sh(f, "bash .uak/bin/uak version")
        expect(out.stderr == late * 3, "three lines of one key, with an identity: %r" % out.stderr)
        out = sh(f, "export UAK_AGENT=; bash .uak/bin/uak log HACK-001 x")
        expect(out.stderr.startswith(b"ERROR: No identity.") and out.stderr.endswith(b"\n" + late * 3) and out.stderr.count(b"skipped") == 3,
               "three lines of one key, no identity: %r" % out.stderr[-700:])
        # Every key waits with no identity, not only UAK_AGENT: the refusal stays first.
        env_file.write_bytes(b"UAK_TASK=c d\nUAK_AGENT=a b\n")
        out = sh(f, "export UAK_AGENT=; bash .uak/bin/uak log HACK-001 x")
        expect(out.stderr.startswith(b"ERROR: No identity.") and out.stderr.endswith(("\n" + said % "UAK_TASK" + said % "UAK_AGENT").encode())
               and out.stderr.count(b"skipped") == 2, "two keys, no identity: %r" % out.stderr[-700:])
        # An identity from anywhere (a later good line, UAK_HUMAN, the git config below): the line is said at once, first.
        env_file.write_bytes(b"UAK_AGENT=a b\nUAK_AGENT=agent-1\n")
        out = sh(f, "export UAK_AGENT=; bash .uak/bin/uak log zz1")
        expect(out.stderr == late + b"ERROR: Invalid ID 'zz1': use the task ID as in TASKS.md, e.g. HACK-012 (uak status lists them).\n", "a later good line: %r" % out.stderr[:500])
        env_file.write_bytes(b"UAK_AGENT=a b\n")
        out = sh(f, "export UAK_AGENT= UAK_HUMAN=hum-1; bash .uak/bin/uak log zz2")
        expect(out.stderr == late + b"ERROR: Invalid ID 'zz2': use the task ID as in TASKS.md, e.g. HACK-012 (uak status lists them).\n", "UAK_HUMAN: %r" % out.stderr[:500])
        # Nothing but the engine's own lines is printed last: a variable of that name in the shell is not.
        for text in (b"UAK_AGENT=a b\n", b"UAK_AGENT=agent-1\n"):
            env_file.write_bytes(text)
            for call in ("claim", "version"):
                out = sh(f, "export UAK_AGENT=; export hack_late=zz-inherited; bash .uak/bin/uak " + call)
                expect(b"zz-inherited" not in out.stderr + out.stdout, "%s: an inherited variable is printed: %r" % (call, out.stderr[:400]))
        # The softer form too (a default kept when the shell has one), where nothing was skipped and with no .uak-env at
        # all: the run prints what it prints without the variables, byte for byte. The count is not inherited either.
        for text in (b"UAK_AGENT=a b\n", None):
            env_file.write_bytes(text) if text is not None else env_file.unlink()
            for call in ("claim", "version"):
                forget(f)
                plain = sh(f, "export UAK_AGENT=; bash .uak/bin/uak " + call)
                out = sh(f, "export UAK_AGENT=; export hack_late=zz-inherited hack_skip=99 hack_more=zz-more; bash .uak/bin/uak " + call)
                both = out.stderr + out.stdout
                expect(b"zz-inherited" not in both and b"zz-more" not in both and b" more line" not in both,
                       "%s, file %r: an inherited variable is printed: %r" % (call, text, both[-400:]))
                same = (out.returncode, out.stderr) == (plain.returncode, plain.stderr)
                expect(same and out.stdout == plain.stdout,
                       "%s, file %r: an inherited variable changes the run: %r / %r" % (call, text, plain.stderr[-300:], out.stderr[-300:]))
        env_file.write_bytes(b"UAK_AGENT=ev\x07il\n")
        # Where no refusal says it, the line does: a command that needs no identity, and one that gets it elsewhere.
        for line in ("export UAK_AGENT=; bash .uak/bin/uak version",
                     "export UAK_AGENT=; git config uak.agent cfg-1; bash .uak/bin/uak inbox --peek; git config --unset uak.agent"):
            out = sh(f, line)
            expect(out.stderr.startswith((said % "UAK_AGENT").encode()), "%s: %r" % (line, out.stderr[:500]))
        # The line that says .uak-env replaced the shell's identity shows the shell's value cleaned too.
        env_file.write_bytes(b"UAK_AGENT=agent-1\n")
        for value, shown in [("plain-9", "plain-9")] + TABLE:
            value = value.encode() if isinstance(value, str) else value
            shown = shown.rstrip("\n")
            e = "export UAK_AGENT=%s; bash .uak/bin/uak version" % word(value)
            out = sh(f, e)
            clean(out.stderr, 300, "shell %r" % value[:30])
            # $(…) drops nothing here: no value of the table ends in a newline.
            want = "uak: using UAK_AGENT=agent-1 from .uak-env (the shell had %s)\n" % shown
            expect(out.stderr == want.encode(), "shell %r: %r" % (value[:30], out.stderr[:300]))
        # The file's value in that line is bounded like the shell's: cut at 40 characters, the cut said.
        for n in (40, 41, 45, 5000):
            env_file.write_bytes(b"UAK_AGENT=" + b"f" * n + b"\nUAK_TASK=" + b"T" * n + b"\n")
            out = sh(f, "export UAK_AGENT=sh-1 UAK_TASK=HACK-009; bash .uak/bin/uak version")
            clean(out.stderr, 400, "file value %d" % n)
            cut = (CUT % (n - 40)) if n > 40 else ""
            want = "".join("uak: using %s=%s%s from .uak-env (the shell had %s)\n" % (k, c * min(n, 40), cut, had)
                           for k, c, had in (("UAK_AGENT", "f", "sh-1"), ("UAK_TASK", "T", "HACK-009")))
            expect(out.returncode == 0 and out.stderr == want.encode(), "file value %d: %r" % (n, out.stderr[:400]))
        expect(not (f.worktrees[0] / MARK).exists(), "a value was executed")
    finally:
        env_file.unlink() if before is None else env_file.write_bytes(before)
    return "%d keys" % len(hostile)


def review_help_lists_the_causes(f):
    memory = f.worktrees[0] / ".uak/bin/lib/memory.sh"
    source = memory.read_bytes()
    causes = re.search(rb'^REJECT_CAUSES="([^"]+)"', source, re.M)
    expect(causes, "memory.sh holds REJECT_CAUSES")
    causes = causes.group(1).decode()
    for call in ("review --help", "review -h", "review HACK-001 --help", "--json review --help"):
        out = sh(f, "bash .uak/bin/uak " + call)
        expect(out.returncode == 0, "%s: %s %r" % (call, out.returncode, out.stderr[:300]))
        lines = out.stdout.decode().splitlines()
        if call.startswith("--json"):
            lines = json.loads(out.stdout.decode())["stdout"]
        expect(len(lines) == 2 and lines[0].startswith("review ID ") and lines[1] == "--cause: one of " + causes,
               "%s: %r" % (call, lines))
    try:  # read from REJECT_CAUSES, not a copy
        memory.write_bytes(source.replace(b'security other"', b'security other zz-new-cause"'))
        out = sh(f, "bash .uak/bin/uak review --help")
        expect(out.stdout.decode().splitlines()[-1].endswith(" other zz-new-cause"), "a new cause is listed: %r" % out.stdout)
    finally:
        memory.write_bytes(source)
    for call in ("heartbeat --help", "status --help"):
        out = sh(f, "bash .uak/bin/uak " + call)
        expect(out.returncode == 0 and b"--cause:" not in out.stdout, "%s: %r" % (call, out.stdout))
    return causes


def many_skipped_lines_are_counted(f):
    """Round 3: the lines were collected in one string, which cost the square of their number for every command of the
    worktree (8,000 lines: over 45 s). The first five are said, the rest are counted: time and output are bounded."""
    env_file = f.worktrees[0] / ".uak-env"
    before = env_file.read_bytes() if env_file.exists() else None
    line_of = "uak: .uak-env line %s skipped: its value has a character other than A-Z a-z 0-9 _ . - (value not shown)\n"
    more = "uak: … and %d more line%s of .uak-env skipped\n"
    refusal = b"ERROR: No identity. Prefix the command with your agent name: UAK_AGENT=NAME bash .uak/bin/uak log ..."
    early, late = "bash .uak/bin/uak version", "export UAK_AGENT=; bash .uak/bin/uak log HACK-001 x"
    seen = []
    try:
        for n in (5, 6, 8000):
            for line in (early, late, "export UAK_AGENT=; bash .uak/bin/uak --json log HACK-001 x"):
                # With no identity the refusal's own sentence (core.sh identity) reads the file again: it started three
                # processes for each UAK_AGENT line (8,000 lines: a minute on origin/main), so the late rows hold that too.
                key = b"UAK_AGENT"
                said = (line_of % key.decode()).encode()
                want = said * min(n, 5) + ((more % (n - 5, "" if n == 6 else "s")).encode() if n > 5 else b"")
                # Good lines, empty values and other keys between the bad ones are not counted.
                env_file.write_bytes(b"UAK_SESSION=\nOTHER=a b\nUAK_AGENT_HUMAN=hum-9\n" + (key + b"=a b\n") * (n - 1) + b"UAK_PORT=a b\n" + key + b"=a b")
                took = None
                for _ in range(3):  # the time of the best of three runs: a loaded machine is not the reader's cost
                    forget(f)
                    start = time.time()
                    out = sh(f, line)
                    took = min(took or 999, time.time() - start)
                    if took < 2 or took > 10:  # over 10 s is the stall itself, not the load
                        break
                err = out.stderr
                if "--json" in line:
                    o = json.loads(out.stdout.decode())
                    expect(not err and len(out.stdout) < 4096, "%d lines, --json: %d bytes, stderr %r" % (n, len(out.stdout), err[:200]))
                    err = ("\n".join(o["stderr"]) + "\n").encode()
                expect(len(err) < 2048, "%d lines, %s: %d bytes of stderr: %r" % (n, line[-20:], len(err), err[:300]))
                if line == early:
                    expect(out.returncode == 0 and err == want, "%d lines: %r" % (n, err[-400:]))
                else:
                    expect(out.returncode == 2 and err.startswith(refusal) and err.endswith(b"\n" + want) and err.count(b"skipped") == min(n, 6),
                           "%d lines, no identity (%s): %r" % (n, line[-25:], err[-400:]))
                # Windows starts a process slowly: the bound there only says "not the square" (that run took 45 s here).
                expect(took < (10 if os.name == "nt" else 2), "%d lines, %s: %.1f s" % (n, line[-20:], took))
                seen.append(round(took, 2))
        # A line with no newline at its end and a CRLF line count like any other; exactly five is five and no count.
        env_file.write_bytes(b"UAK_AGENT=a b\r\n" * 5 + b"UAK_TASK=c d\r\nUAK_SESSION=e f")
        out = sh(f, early)
        expect(out.stderr == (line_of % "UAK_AGENT").encode() * 5 + (more % (2, "s")).encode(), "CRLF, mixed keys: %r" % out.stderr[-300:])
        if os.name != "nt":
            # 5 MB of bad lines (about 375,000): read once, in a time that grows with the file and not with its square, and
            # said in the same six lines. (origin/main reads it in 6.3 s on the slow machine this was measured on.)
            n = 5 * 1024 * 1024 // 14
            env_file.write_bytes(b"UAK_AGENT=a b\n" * n)
            said = (line_of % "UAK_AGENT").encode()
            for line in (early, late):
                forget(f)
                start = time.time()
                out = sh(f, line)
                took = time.time() - start
                want = said * 5 + (more % (n - 5, "s")).encode()
                expect(len(out.stderr) < 2048 and out.stderr.endswith(want) and (line == late or out.stderr == want),
                       "5 MB, %s: %d bytes: %r" % (line[-20:], len(out.stderr), out.stderr[-300:]))
                expect(took < 60, "5 MB, %s: %.1f s" % (line[-20:], took))
                seen.append(round(took, 2))
    finally:
        env_file.unlink() if before is None else env_file.write_bytes(before)
    return "seconds %s" % seen


def no_identity_shows_the_last_agent_line(f):
    """The No identity refusal shows the .uak-env UAK_AGENT value it did not take: the LAST such line, cleaned once (it was
    cleaned line by line, three processes each). The sentence is origin/main's, byte for byte, for every shape of that line."""
    env_file = f.worktrees[0] / ".uak-env"
    before = env_file.read_bytes() if env_file.exists() else None
    head = b"ERROR: No identity. Prefix the command with your agent name: UAK_AGENT=NAME bash .uak/bin/uak log ... This checkout's .uak-env names no usable agent ("
    tail = b"; only letters, digits, dot, dash or underscore are taken, any other character is shown as ?): use the prefix, or fix that line. A human: UAK_HUMAN=NAME.\n"
    keep = b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789 ._-"
    shapes = [b"with a blank", b"a\x1b[31mRED\x07", b"Z" * 4999 + b" ", b"x" * 39 + b" ", b"y" * 40 + b" ", b"", "José 日本".encode(), b"cr lf\r", b"-- $(touch %s) `id`" % MARK.encode()]
    try:
        for value in shapes:
            # Earlier UAK_AGENT lines (bad, empty) and other keys do not show; the last line has no newline at its end.
            env_file.write_bytes(b"UAK_AGENT=first one\nUAK_TASK=t t\nUAK_AGENT=\nUAK_AGENT=second one\r\nOTHER=UAK_AGENT=no\nUAK_AGENT=" + value)
            forget(f)
            out = sh(f, "export UAK_AGENT=; bash .uak/bin/uak log HACK-001 x")
            cleaned = bytes(b if b in keep else 63 for b in value.replace(b"\r", b""))
            shown = b'its UAK_AGENT is "%s"' % cleaned if len(cleaned) <= 40 else b'its UAK_AGENT is "%s..." (cut at 40)' % cleaned[:40]
            clean(out.stderr, 1500, "last line %r" % value[:20])
            expect(out.returncode == 2 and out.stderr.startswith(head + shown + tail) and out.stderr.count(b"its UAK_AGENT is") == 1,
                   "last line %r: %s %r" % (value[:20], out.returncode, out.stderr[:500]))
        env_file.write_bytes(b"UAK_TASK=t t\nOTHER=UAK_AGENT=no\n# UAK_AGENT=x\n")
        forget(f)
        out = sh(f, "export UAK_AGENT=; bash .uak/bin/uak log HACK-001 x")
        expect(out.stderr.startswith(head + b"it has no UAK_AGENT line" + tail), "no line: %r" % out.stderr[:500])
        # A last line that is a usable name is the identity: no refusal names it.
        env_file.write_bytes(b"UAK_AGENT=first one\nUAK_AGENT=clean-9\n")
        forget(f)
        out = sh(f, "export UAK_AGENT=; bash .uak/bin/uak log HACK-001 x")
        expect(b"No identity" not in out.stderr and b"CONFLICT: HACK-001 has no active claim" in out.stderr, "a clean last line: %r" % out.stderr[:500])
        expect(not (f.worktrees[0] / MARK).exists(), "a value was executed")
    finally:
        (env_file.exists() and env_file.unlink()) if before is None else env_file.write_bytes(before)
    return "%d shapes" % len(shapes)


def the_temp_folder_is_removed(f):
    """The dispatcher's EXIT trap says the late lines AND still runs cleanup: a transaction leaves no hack.* folder in
    TMPDIR, whether it ends in a refusal or succeeds, with or without late lines to say."""
    env_file = f.worktrees[0] / ".uak-env"
    before = env_file.read_bytes() if env_file.exists() else None
    tmp = f.base / "own-tmp"
    tmp.mkdir()
    made = f.base / "made.txt"
    try:
        # The paths go in the environment: the line is written in ASCII and CI's temp folder has an accent in its name.
        paths = {"TMPDIR": tmp.as_posix(), "ECHO_WT": f.worktrees[0].as_posix(), "ECHO_MADE": made.as_posix(), "ECHO_BRANCH": f.branches[0]}
        claim = "claim HACK-001 --branch \"$ECHO_BRANCH\" --worktree \"$ECHO_WT\" --next 'the next step'"
        rows = [("log HACK-001 before-the-claim", 3, b"CONFLICT: "), (claim, 0, b""), ("log HACK-001 a-note", 0, b""),
                ("claim HACK-001 --branch no-such-branch --worktree \"$ECHO_WT\" --next x", 2, b"ERROR: ")]
        for text in (None, b"UAK_AGENT=agent-1\nUAK_TASK=a b\n")[:1 if os.name == "nt" else 2]:
            for call, code, start in rows:
                env_file.write_bytes(text) if text is not None else (env_file.exists() and env_file.unlink())
                if made.exists():
                    made.unlink()
                # The folder is seen while it exists (mktemp is wrapped for this one run), so "none left" is not "none made".
                line = "mktemp() { command mktemp \"$@\" | tee -a \"$ECHO_MADE\"; }; export -f mktemp; " if os.name != "nt" else ""
                out = sh(f, line + "bash .uak/bin/uak " + call, **paths)
                expect(out.returncode == code and start in out.stderr, "%s: %s %r" % (call[:30], out.returncode, out.stderr[:400]))
                if os.name != "nt":
                    expect(made.exists() and "/hack." in made.read_text(encoding="utf-8"), "%s made no temp folder: the row checks nothing" % call[:30])
                left = sorted(p.name for p in tmp.iterdir() if p.name.startswith("hack."))
                expect(not left, "%s (file %r) left %r in TMPDIR" % (call[:30], text, left))
            sh(f, "bash .uak/bin/uak release HACK-001", **paths)
    finally:
        (env_file.exists() and env_file.unlink()) if before is None else env_file.write_bytes(before)
    return "%d transactions a file" % len(rows)


TESTS = [a_bad_id_is_shown_cleaned, a_skipped_uak_env_line_is_said, review_help_lists_the_causes,
         many_skipped_lines_are_counted, no_identity_shows_the_last_agent_line, the_temp_folder_is_removed]

def a_nul_in_uak_env_is_a_bad_character(f):
    """macOS, run 51028071730: bash 3.2's read ends a line at a NUL and bash 4 and later drop the NUL, so the bytes
    `UAK_AGENT=a`, NUL, `b` named the agent `a` on a Mac and `ab` on Linux, and neither said a word. A NUL is a character
    outside the list like any other: its line is skipped and said, the same bytes on every bash. A file without one starts
    no process for this (a wrapped `tr` leaves a mark when it runs)."""
    env_file = f.worktrees[0] / ".uak-env"
    before = env_file.read_bytes() if env_file.exists() else None
    said = b"uak: .uak-env line %s skipped: its value has a character other than A-Z a-z 0-9 _ . - (value not shown)\n"
    used = b"uak: using UAK_AGENT=zed from .uak-env (the shell had agent-1)\n"
    agent = said % b"UAK_AGENT"
    pad = b"# pad pad pad\n" * 4680  # 65,520 bytes
    rows = [
        ("in a value", b"UAK_AGENT=a\x00b\n", agent),
        ("in the last line, no newline after it", b"UAK_TASK=HACK-001\nUAK_AGENT=zed\x00", agent),
        ("the last byte of a value", b"UAK_AGENT=zed\x00\n", agent),
        ("the first byte of a value", b"UAK_AGENT=\x00zed\n", agent),
        ("the whole value", b"UAK_AGENT=\x00\n", agent),
        ("two in one line", b"UAK_AGENT=a\x00\x00b\nUAK_TASK=\x00c\x00\n", agent + said % b"UAK_TASK"),
        ("in a line skipped anyway", b"UAK_AGENT=a b\x00\n", agent),
        ("before a CR LF", b"UAK_AGENT=a\x00\r\nUAK_SESSION=s\x00\r\n", agent + said % b"UAK_SESSION"),
        # (the skipped lines are said after the file is read: test many_skipped_lines_are_counted)
        ("then a good line", b"UAK_AGENT=bad\x00\nUAK_AGENT=zed\n", used + agent),
        ("a good line, then one", b"UAK_AGENT=zed\nUAK_AGENT=bad\x00\n", used + agent),
        ("64 KB, at the end", pad + b"UAK_AGENT=zed\x00", agent),
        ("64 KB, at the start", b"\x00\n" + pad + b"UAK_AGENT=zed\n", used),
        # Lines that name no identity say nothing, with a NUL as with any other byte; a key with a NUL in it is no key.
        ("in a comment", b"# note\x00\nUAK_AGENT=agent-1\n", b""),
        ("in a comment, then a new name", b"# note\x00\nUAK_AGENT=zed\n", used),
        ("in another key's value", b"OTHER=\x00\nUAK_PORT=4\x000\n", b""),
        ("the only byte", b"\x00", b""),
        ("three and nothing else", b"\x00\x00\x00", b""),
        ("only a NUL line", b"\x00\n", b""),
        ("inside the key", b"UAK_\x00AGENT=zed\n", b""),
        ("the key's last byte", b"UAK_AGENT\x00=zed\n", b""),
        ("the line's first byte", b"\x00UAK_AGENT=zed\n", b""),
        # No NUL: nothing is taken for one. A last line with no newline, bytes over 127 and a long file are read as before.
        ("none: no newline at the end", b"UAK_AGENT=zed", used),
        ("none: accents in a comment", "# José 日本 ñ\nUAK_AGENT=zed\n".encode(), used),
        ("none: accents in another key", "OTHER=José 日本\nUAK_AGENT=zed".encode(), used),
        ("none: an accent in the value", "UAK_AGENT=zéd\n".encode(), agent),
        ("none: 64 KB", pad + b"UAK_AGENT=zed", used),
        ("none: an empty file", b"", b""),
        ("none: a byte 1", b"UAK_AGENT=a\x01b\n", agent),
    ]
    # Windows starts a process slowly and this file is near its bound there (205 s): Git Bash is bash 4 or later, whose
    # reading Linux holds in every row, so there run the rows of the failure and one of each kind.
    windows = ("in a value", "in the last line, no newline after it", "in a comment", "the only byte", "inside the key", "none: no newline at the end")
    if os.name == "nt":
        rows = [row for row in rows if row[0] in windows]
    expect(len(rows) == (len(windows) if os.name == "nt" else 28), "the rows: %r" % [row[0] for row in rows])
    mark = f.base / "tr-ran.txt"
    # As in the_temp_folder_is_removed: the tool is wrapped for this one run (not on Windows), and the path of the mark
    # goes in the environment (the line is ASCII; a temp folder may hold an accent).
    paths = {"ECHO_TR_MARK": mark.as_posix()}
    line = ("tr() { : >> \"$ECHO_TR_MARK\"; command tr \"$@\"; }; export -f tr; " if os.name != "nt" else "") + "bash .uak/bin/uak version"
    try:
        for name, text, want in rows:
            env_file.write_bytes(text)
            if mark.exists():
                mark.unlink()
            start = time.time()
            out = sh(f, line, **paths)
            took = time.time() - start
            clean(out.stderr, 400, name)
            expect(out.returncode == 0 and out.stderr == want, "%s: %s %r" % (name, out.returncode, out.stderr[:400]))
            expect(took < (30 if os.name == "nt" else 10), "%s: %.1f s" % (name, took))
            if os.name != "nt":
                expect(mark.exists() == (b"\x00" in text), "%s: tr %s" % (name, "ran for a file with no NUL" if mark.exists() else "did not run: the row reads no process"))
        # With no identity at all a name with a NUL is not taken, whole or in part: the refusal shows that line's value
        # cleaned (a NUL is a ?, like any byte outside the list), whole, and the skip line comes last.
        head = b"ERROR: No identity. Prefix the command with your agent name: UAK_AGENT=NAME bash .uak/bin/uak log ... This checkout's .uak-env names no usable agent ("
        for text, shown in ((b"UAK_AGENT=" + SECRET + b"\x00il\n", SECRET + b"?il"), (b"UAK_AGENT=first one\nUAK_AGENT=\x00a\x00\x00b\x00", b"?a??b?"),
                            (b"# c\x00\nUAK_AGENT=a\x00b\r\n", b"a?b"), (b"UAK_AGENT=x\x00" + b"y" * 60 + b"\n", None))[:1 if os.name == "nt" else 4]:
            env_file.write_bytes(text)
            forget(f)
            out = sh(f, "export UAK_AGENT=; bash .uak/bin/uak log HACK-001 x")
            clean(out.stderr, 1500, "no identity %r" % text[:30])
            want = b'its UAK_AGENT is "%s";' % shown if shown else b'its UAK_AGENT is "x?%s..." (cut at 40);' % (b"y" * 38)
            expect(out.returncode == 2 and out.stderr.startswith(head + want) and out.stderr.count(b"its UAK_AGENT is") == 1,
                   "no identity %r: %s %r" % (text[:30], out.returncode, out.stderr[:500]))
            expect(out.stderr.endswith(b"\n" + agent * text.count(b"UAK_AGENT=")) and out.stderr.count(b"skipped") == text.count(b"UAK_AGENT="),
                   "no identity %r: the skip line last: %r" % (text[:30], out.stderr[-400:]))
        # Six lines with a NUL are five lines and a count, like six lines with a blank.
        env_file.write_bytes(b"UAK_AGENT=a\x00b\n" * 6)
        out = sh(f, "bash .uak/bin/uak version")
        expect(out.stderr == agent * 5 + "uak: … and 1 more line of .uak-env skipped\n".encode(), "six lines: %r" % out.stderr[-300:])
    finally:
        env_file.unlink() if before is None else env_file.write_bytes(before)
    return "%d files" % len(rows)


TESTS.append(a_nul_in_uak_env_is_a_bad_character)


def a_clean_uak_env_starts_no_process_for_the_nul_question(f):
    """Review of 98bf5097: the question "does .uak-env hold a NUL?" answered by `od | grep -c` (two processes on EVERY kit
    command) passed, since only a wrapped `tr` was looked at. Here EVERY program name on PATH is a link to one recorder
    that writes the name it was called by and then runs the real program, so whatever a detection starts is seen, by any
    name. A command with a `.uak-env` that holds no NUL starts exactly the programs (the same names, the same number of
    times) of the same command with no `.uak-env` at all: the question adds nothing."""
    if os.name == "nt":
        # Git Bash finds NAME.exe before a script called NAME and has no symbolic links without a privilege: a recorder
        # in PATH is not reliable there. The reading is bash's own, the same on every system; Linux and macOS hold it.
        return "not on Windows: a PATH of recorders is not reliable for .exe tools; Linux and macOS run it"
    env_file = f.worktrees[0] / ".uak-env"
    before = env_file.read_bytes() if env_file.exists() else None
    real = f.r.env.get("PATH", os.environ.get("PATH", ""))
    shims = f.base / "recorders"
    shims.mkdir()
    log = f.base / "started.txt"
    recorder = shims / ".recorder"
    # ASCII only; the paths come from the environment (a temp folder may hold a blank or an accent). `command -v` is not
    # used: the recorders' folder is the PATH. A name that is a folder or not executable in one folder is looked for in the next.
    recorder.write_bytes(b"#!/bin/sh\nn=${0##*/}\nprintf '%s\\n' \"$n\" >> \"$ECHO_STARTED\"\nIFS=:\nfor d in $ECHO_REAL_PATH; do\n"
                         b"  if [ -f \"$d/$n\" ] && [ -x \"$d/$n\" ]; then exec \"$d/$n\" \"$@\"; fi\ndone\nexit 127\n")
    recorder.chmod(0o755)
    names = set()
    for folder in real.split(os.pathsep):
        if folder and os.path.isdir(folder):
            names.update(n for n in os.listdir(folder) if os.path.isfile(os.path.join(folder, n)) and os.access(os.path.join(folder, n), os.X_OK))
    for name in sorted(names):
        os.symlink(".recorder", shims / name)
    # The programs a detection could be written with are all recorded (a name missing from this machine is not asked for).
    expect({"git", "tr", "bash", "sh"} <= names and len(names) > 50, "the recorders: %d names, %r" % (len(names), sorted(names)[:20]))
    paths = {"PATH": shims.as_posix(), "ECHO_REAL_PATH": real, "ECHO_STARTED": log.as_posix()}

    def started(text, line="bash .uak/bin/uak version", **more):
        env_file.write_bytes(text) if text is not None else (env_file.exists() and env_file.unlink())
        if log.exists():
            log.unlink()
        forget(f)
        out = sh(f, line, **dict(paths, **more))
        seen = sorted(log.read_text(encoding="utf-8").split("\n")[:-1]) if log.exists() else []
        return seen, out

    def more(seen, base):
        """What `seen` holds that `base` does not, and the reverse (each name as many times as it was started)."""
        rest, extra = list(base), []
        for name in seen:
            rest.remove(name) if name in rest else extra.append(name)
        return extra, rest

    try:
        none, out = started(None)
        expect(out.returncode == 0 and out.stderr == b"", "no file: %s %r" % (out.returncode, out.stderr[:300]))
        # The recorders see what is started: the row is not empty-handed.
        expect("bash" in none and "git" in none, "no file: nothing was recorded: %r" % none)
        again, _ = started(None)
        expect(again == none, "two runs with no file start different programs (the row cannot compare): %r" % (more(again, none),))
        rows = [
            ("the names wt writes", b"UAK_AGENT=agent-1\nUAK_TASK=HACK-001\nUAK_SESSION=s-1\nUAK_PORT=4000\n", b""),
            ("another name", b"UAK_AGENT=zed\n", b"uak: using UAK_AGENT=zed from .uak-env (the shell had agent-1)\n"),
            ("no newline at the end", b"UAK_TASK=HACK-001\nUAK_AGENT=agent-1", b""),
            ("an empty file", b"", b""),
            ("a byte 1 and no NUL", b"# a\x01b\nOTHER=\x01\nUAK_AGENT=agent-1\n", b""),
            ("accents and CR LF", "# José 日本\r\nUAK_AGENT=agent-1\r\n".encode(), b""),
            ("64 KB", b"# pad pad pad\n" * 4680 + b"UAK_AGENT=agent-1\n", b""),
        ]
        for name, text, want in rows:
            seen, out = started(text)
            expect(out.returncode == 0 and out.stderr == want, "%s: %s %r" % (name, out.returncode, out.stderr[:300]))
            extra, missing = more(seen, none)
            expect(not extra and not missing, "%s: a .uak-env with no NUL started %r more than no .uak-env (and %r less): the NUL question costs a process on every command"
                   % (name, extra, missing))
        # The other side, so the equality is not blind: a NUL is the one file that starts a program more, and it is `tr`, once.
        seen, out = started(b"# c\x00\nUAK_AGENT=agent-1\n")
        expect(out.returncode == 0 and more(seen, none) == (["tr"], []), "a NUL: %r more, %r less (want one tr)" % more(seen, none))
        # UAK_ENV_NUL is the dispatcher's word to identity (core.sh), set on every run and never inherited: a caller that
        # exports it changes nothing. Read where identity reads the file (the No identity refusal): the same bytes and the
        # same programs as without it. (Without the reset the bytes would still be equal, tr of a file with no NUL gives
        # the file; the program started is what tells.)
        text = b"UAK_TASK=HACK-001\nUAK_AGENT=two words\n"
        line = "export UAK_AGENT=; bash .uak/bin/uak log HACK-001 x"
        started(text, line)  # the first refusal of a checkout leaves the black box's pending file, which later ones look at (a `find`)
        plain, out = started(text, line)
        again, _ = started(text, line)
        expect(again == plain, "two equal refusals start different programs (the row cannot compare): %r" % (more(again, plain),))
        told, out_told = started(text, line, UAK_ENV_NUL="1")
        expect(out.returncode == 2 and b'its UAK_AGENT is "two words";' in out.stderr, "no identity: %s %r" % (out.returncode, out.stderr[:400]))
        expect(out_told.returncode == 2 and out_told.stderr == out.stderr, "UAK_ENV_NUL=1 from the caller changed the refusal: %r" % out_told.stderr[:400])
        expect(told == plain, "UAK_ENV_NUL=1 from the caller, a file with no NUL: %r more, %r less programs (the caller's word was taken)" % more(told, plain))
        # And the dispatcher's own word still reaches identity: with a NUL, the refusal shows it as ? (two tr more: one each reader).
        nul, out = started(b"UAK_TASK=HACK-001\nUAK_AGENT=two\x00words\n", line, UAK_ENV_NUL="")
        expect(b'its UAK_AGENT is "two?words";' in out.stderr and more(nul, plain) == (["tr", "tr"], []),
               "a NUL, no identity: %r; %r more, %r less" % ((out.stderr[:300],) + more(nul, plain)))
    finally:
        (env_file.exists() and env_file.unlink()) if before is None else env_file.write_bytes(before)
    return "%d files with no NUL start what no file starts (%d programs, %d names recorded)" % (len(rows), len(none), len(names))


TESTS.append(a_clean_uak_env_starts_no_process_for_the_nul_question)



def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    args = parser.parse_args()
    failed = 0
    with tempfile.TemporaryDirectory(prefix="uak echo-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        fixture = runner.fixture("echo-clean", count=1)
        for test in TESTS:
            try:
                print("PASS %s (%s)" % (test.__name__, test(fixture)))
            except Exception as exc:  # noqa: BLE001
                failed += 1
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:1500]))
    print("DISPATCHER_ECHO_CLEAN_RESULT %s" % ("PASS" if not failed else "FAIL"))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
