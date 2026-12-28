#!/usr/bin/env python3
"""UAK-474: the guard reads a \\uXXXX escape of the hook's payload as the character the harness runs.

Why (follow-ups 71 and 10, main fc09ac6ca, 2026-12-21): a JSON parser gives the harness the letter, while the guard kept
the six signs, so `git pu\\u0073h --force origin main` and `cat .en\\u0076` passed, and a key header with \\u00a0 between
its words passed `guard prompt`. An escape with no reading (not four hex digits, half of a surrogate pair, a control
character) refuses a command and stays as text in any other field.

Two kinds of proof. The guard itself on a payload, as a harness calls it: under and over 4,096 bytes (over it an awk
reads the field), as Linux reads and with UAK_TEST_SHORT=0. And the reader alone, cut out of the guard, against an
oracle in Python: on builtins, on the awk of bash 3.2 (a copy with its version test turned) and on a long payload; one
bash reads all the texts of a table. On Windows the guard runs without UAK_TEST_SHORT=0 and the reader without that
copy (a process is slow there; Linux and macOS prove both). No command of the tables is ever run."""
import argparse
import os
import random
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from test_guard_assign_forms import repo
from test_hack import Failure, Runner, expect, resolve_binary

WINDOWS = os.name == "nt"
B, NL, Q = chr(92), chr(10), chr(34)
U = B + "u"
PATHS = {"short": {}} if WINDOWS else {"short": {}, "awk": {"UAK_TEST_SHORT": "0"}}
PAD = ', "description": "' + "x" * 5000 + '"'
SIZES = {"under 4,096 bytes": "", "over 4,096 bytes": PAD}
SENTENCE = ("the guard cannot read an escape of this command (" + U + "XXXX that is not four hex digits, half of a surrogate pair, "
            "or a control character it has no reading for), so the command is refused. Write the character itself.")
CALLS = [0]


def guard(r, d, raw, entry=("bash", "claude"), env=None, package=None):
    """The guard on these very bytes of JSON → (rc, stdout + stderr)."""
    CALLS[0] += 1
    src = r.scratch / ("p474-%d.json" % CALLS[0])
    src.write_bytes(raw.encode("utf-8"))
    got = r.run([r.bash, "-c", 'exec < "$1"; shift; exec "$@"', "_", src.as_posix(), r.bash,
                 str((package or r.package) / ".uak" / "bin" / "guard")] + list(entry), cwd=d, env=env or {}, allowed=None, timeout=60)
    return got.returncode, got.stdout + got.stderr


def tool(body, pad=""):
    """A payload of Claude Code; body is the command as it stands between the quotes of the JSON."""
    return '{"session_id": "uak474", "tool_name": "Bash", "tool_input": {"command": "%s"%s}}' % (body, pad)


def prompt(body, pad=""):
    return '{"session_id": "uak474", "prompt": "%s"%s}' % (body, pad)


def each(r, d, rows, make=tool, entry=("bash", "claude")):
    """rows: (body, wanted code, words its answer holds or None for silence), in every size and path."""
    wrong, n = [], 0
    for body, rc, words in rows:
        for size, pad in SIZES.items():
            for path, env in PATHS.items():
                got = guard(r, d, make(body, pad), entry, env)
                n += 1
                if got[0] != rc or (words is None and got[1].strip()) or (words and words not in got[1]):
                    wrong.append("%s (%s, %s path): expected %d %r, got %d %r" % (body, size, path, rc, words, got[0], got[1][:160]))
    expect(not wrong, "%d of %d answers wrong: %s" % (len(wrong), n, " | ".join(wrong[:6])))
    return n


# The reader alone -----------------------------------------------------------------------------------------------------
def probe(r, name, turn=False):
    """A script with the two readers of the guard (and what they call) and no rule: for each file named on stdin it
    writes what the reader gives, or REFUSED and the sentence. turn: as bash 3.2 reads, with awk always."""
    text = (r.package / ".uak" / "bin" / "guard").read_text(encoding="utf-8")
    cut = re.search(r"(?ms)^json_field\(\) \{\n.*?^json_field_var\(\) \{[^\n]*\n.*?^\}\n", text)
    expect(cut is not None, "json_field and json_field_var are not in the guard in that order")
    code = cut.group(0)
    if turn:
        expect(code.count('"${BASH_VERSINFO[0]}" -ge 4 ]') == 1, "the version test of json_field_var was not found once")
        code = code.replace('"${BASH_VERSINFO[0]}" -ge 4 ]', '"${BASH_VERSINFO[0]}" -ge 40 ]')
    at = r.scratch / name
    at.write_text(NL.join(["set -u", "LC_ALL=C; export LC_ALL", "NL=$'" + B + "n'", "block() { printf 'REFUSED %s' \"$*\"; exit 2; }",
                           "check_bash() { :; }", code,
                           'while IFS=" " read -r key f; do',
                           '  IFS= read -r -d "" input < "$f" || true',
                           '  (json_field_var "$key" "$input"; printf %s "$JF") > "$f.out" 2> "$f.err"',
                           "done", ""]), encoding="utf-8", newline=NL)
    return at


def read_all(r, script, key, raws):
    """What the reader gives for each payload → bytes."""
    CALLS[0] += 1
    names, lines = [], []
    for i, raw in enumerate(raws):
        f = r.scratch / ("r474-%d-%d" % (CALLS[0], i))
        f.write_bytes(raw.encode("utf-8"))
        names.append(f)
        lines.append("%s %s" % (key, f.as_posix()))
    todo = r.scratch / ("r474-%d.list" % CALLS[0])
    todo.write_text(NL.join(lines) + NL, encoding="utf-8", newline=NL)
    r.run([r.bash, "-c", 'exec < "$1"; exec "$2" "$3"', "_", todo.as_posix(), r.bash, script.as_posix()], cwd=r.scratch, allowed=None, timeout=100)
    out = []
    for f in names:
        o, e = Path(str(f) + ".out"), Path(str(f) + ".err")
        expect(o.exists(), "the reader did not reach %s" % f.name)
        expect(not e.read_bytes().strip(), "the reader wrote an error for %s: %r" % (f.read_bytes()[:120], e.read_bytes()[:200]))
        out.append(o.read_bytes())
    return out


def oracle(body, key):
    """What the reader is to give for body, or None for a refusal. \\n, \\r, \\t and every escape but \\" and \\\\ stay two
    signs, as the reader always gave them; \\uXXXX is written as the escape or the character it stands for first."""
    out, i = "", 0
    while i < len(body):
        if body[i] != B:
            out += body[i]
            i += 1
            continue
        two = body[i:i + 2]
        if two == U:
            m = re.match(r"[0-9a-fA-F]{4}", body[i + 2:i + 6])
            v, size = (int(m.group(0), 16), 6) if m else (-1, 2)
            low = re.match(re.escape(U) + "([dD][c-fC-F][0-9a-fA-F]{2})", body[i + 6:i + 12])
            if 0xD800 <= v < 0xDC00 and low:
                v, size = 0x10000 + ((v - 0xD800) << 10) + int(low.group(1), 16) - 0xDC00, 12
            if v < 32 and v not in (9, 10, 13) or v == 127 or 0xD800 <= v < 0xE000:
                if key == "command":
                    return None
                out, i = out + two, i + 2
                continue
            out, i = out + {9: B + "t", 10: B + "n", 13: B + "r"}.get(v, chr(v) if v > 0 else ""), i + size
            continue
        out += {B + Q: Q, B + B: B}.get(two, two)
        i += 2
    return out.encode("utf-8")


def readers(r):
    """name → (script, pad): the ways a field is read."""
    if not hasattr(r, "uak474"):
        r.uak474 = {"builtins": (probe(r, "probe-a.sh"), ""), "a long payload": (probe(r, "probe-c.sh"), PAD)}
        if not WINDOWS:   # Git Bash is bash 5: a short payload never goes to awk there, and a long one shows its awk
            r.uak474["the awk of bash 3.2"] = (probe(r, "probe-b.sh", turn=True), "")
    return r.uak474


def as_oracle(r, bodies, keys=("command", "prompt")):
    wrong, n = [], 0
    for key in keys:
        want = [oracle(b, key) for b in bodies]
        for name, (script, pad) in readers(r).items():
            got = read_all(r, script, key, ['{"%s": "%s"%s}' % (key, b, pad) for b in bodies])
            for b, w, g in zip(bodies, want, got):
                n += 1
                if g != (("REFUSED " + SENTENCE).encode() if w is None else w):
                    wrong.append("%s of %s, %s: expected %r, got %r" % (key, b, name, w, g[:120]))
    expect(not wrong, "%d of %d readings wrong: %s" % (len(wrong), n, " | ".join(wrong[:6])))
    return n


# The cases ------------------------------------------------------------------------------------------------------------
FORCE = "forced push rewrites shared history"


def an_escaped_letter_is_read_as_the_letter(r):
    d = repo(r, "t474-letter")
    n = each(r, d, [
        ("git pu" + U + "0073h --force origin main", 2, FORCE), ("cat .en" + U + "0076", 2, ".env holds secrets"),
        ("ls" + U + "000agit push --force", 2, FORCE), ("ls" + U + "000Agit push --force", 2, FORCE), ("ls" + B + "ngit push --force", 2, FORCE),
        ("git push" + U + "0009--force", 2, FORCE), ("ls " + U + "003b git push --force", 2, FORCE),
        ("ls " + U + "002dla src", 0, None), ("echo " + U + "0022caf" + U + "00e9" + U + "0022", 0, None)])
    n += each(r, d, [("git pu" + U + "0073h --force origin main", 2, FORCE)], lambda b, p: '{"command": "%s", "cwd": "."%s}' % (b, p), ("shell",))
    every = [U + "%04x" % v for v in range(0x20, 0x7F)] + [U + "%04X" % v for v in (0x2A, 0x4A, 0x5C, 0x6F, 0x7E)]
    n += as_oracle(r, ["".join(every), "x" + "x".join(every) + "x"] + ["a" + e + "b" for e in every if e[-2:] in ("20", "22", "25", "26", "5c", "5C", "7e")])
    n += as_oracle(r, [U + "%04x" % v + "|" for v in (9, 10, 13, 0x80, 0xA0, 0xE9, 0x7FF, 0x800, 0x2028, 0x20AC, 0xD7FF, 0xE000, 0xFEFF, 0xFFFF)])
    return "%d answers and readings" % n


def surrogate_pairs_become_one_character(r):
    n = as_oracle(r, ["git pu" + U + "d83d" + U + "de00sh", U + "D83D" + U + "DE00", U + "d800" + U + "dc00", U + "dbff" + U + "dfff",
                      (U + "d83d" + U + "de00") * 2 + U + "0073", U + "d8c0" + U + "dc00", U + "dbbf" + U + "dfff"], ("command",))
    script, pad = readers(r)["builtins"]
    got = read_all(r, script, "command", [tool("git pu" + U + "d83d" + U + "de00sh")])[0]
    expect(got == b"git pu\xf0\x9f\x98\x80sh", "not the four UTF-8 bytes: %r" % got)
    d = repo(r, "t474-pair")
    return "%d answers and readings" % (n + each(r, d, [("echo " + U + "d83d" + U + "de00", 0, None),
                                                        ("echo " + U + "d83d" + U + "de00 && git push --force", 2, FORCE)]))


def an_escaped_backslash_keeps_its_letters(r):
    bodies = ["echo " + B + B + "u0073", B + B + B + "u0073", B * 4 + "u0073", B * 5 + "u0073", "C:" + B + B + "users", B + B + "u00zz",
              U + "005cu0073", U + "005c" + U + "0073", U + "005c" + B + B + "u0000", U + "005cn", U + "005c" + U + "000a",
              U + "0022" + B + Q + U + "005c", B + "/" + B + "b" + B + "f" + B + "n" + B + "r" + B + "t" + U + "0041", "a" + B + B + "u0041" + U + "0041" + B + B]
    n = as_oracle(r, bodies)
    d = repo(r, "t474-backslash")
    n += each(r, d, [("echo " + B + B + "u0073", 0, None), ("ls C:" + B + B + "users", 0, None), ("git pu" + B + B + "u0073h --force", 0, None)])
    # No escape: the texts main reads, and pieces of every kind put together in an order the seed fixes.
    pick = random.Random(474)
    parts = [B + B, B + Q, B + "n", B + "/", U + "0073", U + "00e9", U + "005c", U + "0022", U + "000a", U + "d83d" + U + "de00", "u", "0073", "a b", "é", "%", "&"]
    n += as_oracle(r, ["".join(pick.choice(parts) for _ in range(12)) for _ in range(25 if WINDOWS else 60)])
    return "%d answers and readings" % n


UNREAD = [U + "d83d", U + "00zz", U + "0000", U + "001b"]


def an_escape_the_guard_cannot_read_refuses_the_command(r):
    d = repo(r, "t474-unread")
    n = each(r, d, [("echo " + e, 2, SENTENCE) for e in UNREAD])
    # A rule that refuses the rest says so, as it did (test_guard_ai_trailer.py holds its words); a rule's question is not put.
    n += each(r, d, [("git pu" + U + "0073h --force; echo " + U + "001b", 2, FORCE), ("UAK_" + "HUMAN=x uak plan; echo " + U + "001b", 2, SENTENCE)])
    for pad in SIZES.values():
        got = guard(r, d, tool("UAK_" + "HUMAN=x uak plan; echo " + U + "001b", pad))
        expect("permissionDecision" not in got[1], "a refused command is also asked: %r" % got[1][:200])
    more = [U, U + "0", U + "004", U + " 041", U + "+041", U + "0x41", U + "de00", U + "d83d" + U + "0041", U + "d83d" + U + "d83d", U + "d83d " + U + "de00",
            U + "d83d" + B + B + "ude00", U + "d83d" + B + "n", U + "d83d" + B + "ndc00", U + "d83d" + B + Q + "dc00",
            U + "d83d" + U + "de0", U + "dbff" + U + "e000", U + "dfff" + U + "dc00", U + "007f", U + "007F",
            U + "001f", U + "000b", U + "0008", U + "000c", U + "0001", "ok " + U + "0041" + U + "0000 git push --force"]
    n += as_oracle(r, more + ["a" + e + "b" for e in UNREAD])
    # A payload whose escapes alone put the command over the bound keeps the answer it has without them (UAK-485).
    # Bash 3.2 (macOS) has a lower bound, and a higher one for a command that holds <<.
    for start, size in (("echo ", 22000),) if not bash3(r) else (("echo ", 22000), ("echo ", 11000), ("cat << 'a' ", 13700)):
        got = guard(r, d, tool(start + (U + "0061") * size))
        n += 1
        expect(got[0] == 2 and "too long for the guard to read in time" in got[1], "%s and %d escapes: %d %r" % (start, size, got[0], got[1][:200]))
    return "%d answers and readings" % (n + 2)


def bash3(r):
    """Asked of the bash that runs the guard: on Windows the first `bash` of PATH may be another one (run 52092518203)."""
    return r.run([r.bash, "-c", 'echo "${BASH_VERSINFO[0]}"'], cwd=r.scratch).stdout.strip() == "3"


def as_bash3(r):
    """A copy of the kit whose guard takes any bash for bash 3.2, so its bounds and its reader are proved on Linux too."""
    to, turn = r.scratch / "kit-as-bash3", '"${BASH_VERSINFO[0]}" -ge 4 ]'
    shutil.copytree(r.package / ".uak", to / ".uak", ignore=shutil.ignore_patterns("tests", "__pycache__"))
    at = to / ".uak" / "bin" / "guard"
    text = at.read_text(encoding="utf-8")
    expect(text.count(turn) >= 3, "the version tests of the guard were not found")
    at.write_text(text.replace(turn, turn.replace("4", "40")), encoding="utf-8", newline=NL)
    return to


def page(shape, size, pairs, tail, pair=B + Q):
    """A command as it stands in the JSON: an ordinary text with `pairs` escaped signs goes to a file, then tail on a line
    of its own. size: its bytes once each pair is one sign, which is what the bound counts (the tail's escape is six)."""
    head, end = {"printf": ("printf '%s' '", "' > page.txt" + B + "n"),
                 "here-document": ("cat > page.txt <<'EOF'" + B + "n", B + "nEOF" + B + "n")}[shape]
    fill = size - len(head) - len(end) - len(tail) - pairs
    text, step = ("some words of an ordinary text, " * (fill // 32 + 1))[:fill], fill // pairs
    return head + "".join(text[i * step:(i + 1) * step] + pair for i in range(pairs)) + text[pairs * step:] + end + tail


def no_length_leaves_an_escape_unread_and_allowed(r):
    """Round 1 left the escapes of a command unread when its JSON was over the bound, while guard_read_bound counts the text
    after each \\" and \\\\ became one sign: between the two lengths the command was neither decoded nor refused."""
    d, native = repo(r, "t474-length"), bash3(r)
    push, esc, over = "git pu" + U + "0073h --force", "echo " + U + "001b", "the limit here is"
    five, three = {"printf": 131072, "here-document": 131072}, {"printf": 65536, "here-document": 81920}
    # The reader alone, to the byte: at the bound the text is decoded (or refused), one byte over it is left as it is.
    n, wrong = 0, []
    for name, (script, pad) in readers(r).items():
        if pad:
            continue   # these texts are long themselves
        limits = three if native or name == "the awk of bash 3.2" else five
        rows = []
        for shape, limit in limits.items():
            for pair, pairs in ((B + Q, 300), (B + Q, limit // 3), (B + B, 300)):
                for tail in (push, esc):
                    body = page(shape, limit, pairs, tail, pair)
                    rows.append((shape, len(body), limit, body, oracle(body, "command")))
                body = page(shape, limit + 1, pairs, push, pair)
                rows.append((shape, len(body), limit + 1, body, body.replace(B + Q, Q).replace(B + B, B).encode()))
        for (shape, long, size, body, want), got in zip(rows, read_all(r, script, "command", ['{"command": "%s"}' % x[3] for x in rows])):
            n += 1
            if got != (("REFUSED " + SENTENCE).encode() if want is None else want):
                wrong.append("%s, %s of %d bytes (%d once read) and %s: ends %r" % (name, shape, long, size, body[-22:], got[-60:]))
    expect(not wrong, "%d of %d readings wrong: %s" % (len(wrong), n, " | ".join(wrong[:6])))
    # And the guard: its answer is the one of the plain spelling. A slow macOS may reach the guard's own clock first: refused too.
    kits = [("this bash", r.package, three if native else five)]
    if not WINDOWS and not native:
        kits.append(("as bash 3.2", as_bash3(r), three))
    for name, kit, limits in kits:
        for shape, limit in limits.items():
            for size, tail, words in ((limit - 200, "git push --force", FORCE), (limit - 200, push, FORCE), (limit - 200, esc, SENTENCE), (limit + 1, push, over)):
                body = page(shape, size, 300, tail)
                expect(size > limit or len(body) > limit, "the row is not over the bound: %d" % len(body))
                got = guard(r, d, tool(body), package=kit)
                n += 1
                if got[0] != 2 or not (words in got[1] or native and "the guard's own limit" in got[1]):
                    wrong.append("%s, %s of %d bytes (%d once read) and %s: %d %r" % (name, shape, len(body), size, tail, got[0], got[1][:160]))
    expect(not wrong, "%d answers wrong: %s" % (len(wrong), " | ".join(wrong[:6])))
    return "%d answers and readings" % n


def a_prompt_with_an_escape_is_read_decoded(r):
    d = repo(r, "t474-prompt")
    sp, head = U + "00a0", ("-----BEGIN", "RSA", "PRIV" + "ATE", "KEY-----")
    rows = [(sep.join(head), 2, "looks like it contains a secret") for sep in (" ", sp)]
    rows += [("what does " + e + " mean?", 0, None) for e in UNREAD]
    n = each(r, d, rows, prompt, ("prompt",))
    return "%d answers" % (n + as_oracle(r, ["a " + e + " b " + U + "0041" for e in UNREAD], ("prompt", "cwd")))


def no_escape_no_extra_process(r):
    from test_v592 import bash_major, processes  # here, not at the top: that file brings its own fixtures
    if bash_major(r) < 4:
        return "not counted: test_v592 counts with a bash 4 or later that is the first of PATH; Linux counts"
    d = repo(r, "t474-processes")
    g, seen = [str(r.package / ".uak" / "bin" / "guard"), "bash", "claude"], []
    for cmd, escaped in (("ls -la src", "ls " + U + "002dla src"), ("git status", "git " + U + "0073tatus")):
        for body in (cmd, escaped):
            n, out = processes(r, d, g, tool(body))
            expect(out.returncode == 0 and n <= 2, "%s: %d processes, exit %d (main: at most 2)" % (body, n, out.returncode))
            seen.append(n)
        expect(seen[-1] == seen[-2], "%s takes %d processes, without the escape %d" % (escaped, seen[-1], seen[-2]))
    return "processes %s" % seen


TESTS = [an_escaped_letter_is_read_as_the_letter, surrogate_pairs_become_one_character, an_escaped_backslash_keeps_its_letters,
         an_escape_the_guard_cannot_read_refuses_the_command,
         no_length_leaves_an_escape_unread_and_allowed, a_prompt_with_an_escape_is_read_decoded, no_escape_no_extra_process]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case")
    args = parser.parse_args()
    ok_all = True
    with tempfile.TemporaryDirectory(prefix="uak-guard-unicode-") as tmp:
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
    print("GUARD_JSON_UNICODE_RESULT %s (%d runs of the guard or its reader)" % ("PASS" if ok_all else "FAIL", CALLS[0]))
    return 0 if ok_all else 1


if __name__ == "__main__":
    raise SystemExit(main())
