#!/usr/bin/env python3
"""UAK-408: the black box cleans a long line in time linear in its length, and the cut lets no redacted piece through.
Why (2026-12-15, follow-up 82): `clean()` of bb took 4.2 s for a line of 20,000 letters and about 100 s for 100 KB (the
address and hexadecimal patterns start again at every letter), and the hooks call it inside their time limit. Now a line
over 4096 characters is cut before the patterns, at a space and never inside the project's or the home folder's path,
which may hold spaces. The secret check still reads the whole raw text.
MAIN below is `clean()` as it was before (857fa314c), with bb's own SECRET_RE: the reference of every comparison. For a
line that is cut the output is a beginning of main's, so nothing main redacts can be in it.
The lines go through a file: a Windows command line holds 32 KB. `--package COPY` runs another copy of the kit;
`--generated N` compares N generated lines (the suite: 60, 15 on Windows, where a process is slow)."""
import argparse
import os
import random
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from test_hack import expect, resolve_binary

CUT = 4096
LINUX = sys.platform.startswith("linux")
WINDOWS = os.name == "nt"
# The bounds of the plan are for Linux. macOS (its own grep and awk, slow runners) and Windows (every process of the
# pipe is slow to start) get a margin that no load reaches: main's time grows with the square, about 100 s for 100 KB
# and hours for 1 MB, so the bound still tells the two apart.
BOUNDS = {100000: 1.0, 1000000: 3.0} if LINUX else {100000: 60.0, 1000000: 240.0}

MAIN = r'''main_clean() {
  if printf '%s' "$1" | grep -Eq -- "$SECRET_RE"; then return 0; fi
  printf '%s' "$1" | tr '\r\n\t|' '   /' | awk -v home="${HOME:-/nonexistent}" -v top="${top:-/nonexistent}" '
  {
    s=$0
    while ((i=index(s,top))>0) s=substr(s,1,i-1) "<repo>" substr(s,i+length(top))
    while ((i=index(s,home))>0) s=substr(s,1,i-1) "~" substr(s,i+length(home))
    gsub(/\/tmp\/[^ ]*/,"<tmp>",s); gsub(/\/private\/var\/[^ ]*/,"<tmp>",s)
    gsub(/[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z][A-Za-z]+/,"<email>",s)
    gsub(/[0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f]+/,"<sha>",s)
    gsub(/  +/," ",s); sub(/^ /,"",s); sub(/ $/,"",s)
    print substr(s,1,220)
  }'
}
'''
# Folders with spaces and letters of two bytes: the pieces of such a path are words, so a cut at a space can split it.
HOME = "/home/Jos\u00e9 P\u00e9rez Ruiz"
TOP = HOME + "/mis proyectos/la app"
OTHER_TOP = "/srv/equipo dos/repo \u00fanico"
ADDRESS = "maria.lopez" + "@" + "correo.example.mx"
HEX = "0123456789abcdef" * 3
SECRET = "gh" + "p_" + "A1b2C3d4E5" * 3


def run(ctx, script, texts, top=TOP, home=HOME, locale="C", timeout=600):
    """Bytes the script prints for the texts of a file (each ended by NUL), with bb's SECRET_RE and clean() and MAIN."""
    bb = (ctx["pkg"] / ".uak/bin/bb").read_text(encoding="utf-8")
    secret = re.search(r"^SECRET_RE=.*$", bb, re.M)
    clean = re.search(r"^clean\(\) \{\n.*?^\}\n", bb, re.M | re.S)
    expect(secret and clean, "SECRET_RE or clean() is not in bb")
    (ctx["tmp"] / "clean.sh").write_bytes((secret.group(0) + "\n" + clean.group(0) + MAIN).encode("utf-8"))
    (ctx["tmp"] / "rows").write_bytes(b"".join(t.encode("utf-8") + b"\0" for t in texts))
    # The two folders go through a file too: Git Bash rewrites a value that looks like a path.
    (ctx["tmp"] / "dirs").write_bytes((top + "\n" + home + "\n").encode("utf-8"))
    env = dict(os.environ, LC_ALL=locale)
    out = subprocess.run([ctx["bash"], "-c", "set -u; . ./clean.sh; { IFS= read -r top; IFS= read -r HOME; } < dirs; "
                          + script], capture_output=True, cwd=str(ctx["tmp"]), env=env, timeout=timeout)
    expect(out.returncode == 0 and not out.stderr, "rc %d %s" % (out.returncode, out.stderr[-300:]))
    return out.stdout


def both(ctx, texts, **kw):
    """[(what clean() prints, what main's prints)] for each text, as bytes with the last newline."""
    out = run(ctx, 'while IFS= read -r -d "" t; do clean "$t"; printf "\\0"; main_clean "$t"; printf "\\0"; done < rows',
              texts, **kw)
    got = out.split(b"\0")[:-1]
    expect(len(got) == 2 * len(texts), "%d answers for %d texts" % (len(got), len(texts)))
    return list(zip(got[0::2], got[1::2]))


def compare_cut(ctx, rows, **kw):
    """What is wrong with the output of each (label, text): it must be a beginning of main's."""
    wrong = []
    for (label, _), (ours, mains) in zip(rows, both(ctx, [t for _, t in rows], **kw)):
        if not mains.rstrip(b"\n").startswith(ours.rstrip(b"\n")):
            wrong.append("%s: %r, main %r" % (label, ours[:120], mains[:120]))
        if len(ours.rstrip(b"\n")) > 220:
            wrong.append("%s: %d bytes" % (label, len(ours)))
    return wrong


def fill(text, size):
    return (text * (size // len(text) + 1))[:size]


def a_long_line_is_cleaned_in_linear_time(ctx):
    shapes = [("one letter", "a"), ("letters", "z"), ("words", "one two three "), ("addresses", ADDRESS + " "),
              ("home folders", HOME + "/x "), ("lines", "error: the push was refused\n"), ("spaces", " "),
              ("local parts", "a.b-c%d+")]
    slowest = {}
    for size, bound in sorted(BOUNDS.items()):
        for name, piece in shapes if LINUX else shapes[:1] + shapes[5:6]:
            text = "ERROR: " + fill(piece, size)
            for attempt in (1, 2):   # a second look when the machine was busy
                start = time.monotonic()
                try:
                    out = run(ctx, 'IFS= read -r -d "" t < rows; clean "$t"', [text], timeout=2 * bound)
                    took = time.monotonic() - start
                except subprocess.TimeoutExpired:
                    out, took = b"", 2 * bound
                if took < bound:
                    break
            expect(took < bound, "%d bytes of %s: %.1f s, the bound is %.0f s" % (size, name, took, bound))
            expect(out.startswith(b"ERROR:") and len(out.rstrip(b"\n")) <= 220, "%s: %r" % (name, out[:300]))
            slowest[size] = max(slowest.get(size, 0), took)
        # A secret at the very end still drops the whole line.
        out = run(ctx, 'IFS= read -r -d "" t < rows; clean "$t"', ["ERROR: " + fill("word ", size) + SECRET],
                  timeout=2 * bound)
        expect(out == b"", "a secret after %d bytes: %r" % (size, out[:120]))
    return ", ".join("%d bytes %.2f s" % s for s in sorted(slowest.items()))


def crossing_rows():
    """Each kind placed so that the cut falls at several places of it. What stands before it is 4 KB that shrinks to a
    few characters (spaces, an address, a temporary path): the piece at the cut would be in the first 220."""
    kinds = [("address", ADDRESS), ("long address", "q" * 5000 + "@" + "correo.example.mx"),
             ("address, long host", "eva" + "@" + "h" * 5000 + ".mx"), ("hexadecimal", HEX), ("long hexadecimal", HEX * 110),
             ("temporary path", "/tmp/" + "secreto/" * 6), ("macOS temporary path", "/private/var/" + "folders/xy" * 4),
             ("home", HOME), ("home, a file", HOME + "/notas.txt"), ("project", TOP), ("project, a file", TOP + "/src/a.js"),
             ("home in a word", "path=" + HOME + "/x"), ("two homes", HOME + HOME + "/y")]
    fronts = [("spaces", lambda n: " " * n), ("an address", lambda n: "m" * (n - 7) + "@" + "a.mx "),
              ("a temporary path", lambda n: "/tmp/" + "t" * (n - 6) + " ")]
    rows = []
    for i, (kind, item) in enumerate(kinds):
        size = len(item.encode("utf-8"))
        places = {1, 6, size // 3, size // 2, size - 1, size}
        # Both sides of every space of the item, and inside a letter of two bytes.
        for m in re.finditer(" |\u00e9", item):
            at = len(item[:m.start()].encode("utf-8"))
            places |= {at, at + 1, at + 2}
        for j, place in enumerate(sorted(p for p in places if 0 < p <= min(size, CUT - 100))):
            for name, front in fronts if not WINDOWS else [fronts[(i + j) % 3]]:
                rows.append(("%s cut at %d after %s" % (kind, place, name),
                             "E: " + front(CUT - 3 - place) + item + " tail word"))
    return rows


def a_redaction_across_the_cut_still_holds(ctx):
    rows = crossing_rows()
    pieces = [p.encode("utf-8") for p in ("maria", "correo", "qqqq", "eva", "hhhh", "0123", "secreto", "folders", "/home",
                                          "Jos", "rez", "Ruiz", "proyectos", "/tmp", "/private", "mmmm", "tttt")]
    wrong = []
    for (label, _), (ours, mains) in zip(rows, both(ctx, [t for _, t in rows])):
        found = [p.decode() for p in pieces if p in ours]
        if found or not ours.startswith(b"E:") or not mains.rstrip(b"\n").startswith(ours.rstrip(b"\n")):
            wrong.append("%s: %s in %r, main %r" % (label, found, ours[:120], mains[:120]))
    # A secret that lies across the cut, or after it, drops the line.
    for at in (CUT - 10, CUT, CUT + 3000):
        ours = both(ctx, ["E: " + " " * (at - 3) + SECRET + " x"])[0][0]
        if ours:
            wrong.append("a secret at %d: %r" % (at, ours[:80]))
    expect(not wrong, "%d of %d: %s" % (len(wrong), len(rows) + 3, "; ".join(wrong[:8])))
    # A home folder that ends as it begins: moved to before one copy, the cut lies inside the copy that overlaps it.
    folder = "/srv/dos"
    twice = [("overlapping homes cut at %d" % at, "E: " + " " * (CUT - 3 - at) + " ".join([folder] * 3) + "/x")
             for at in range(1, 27)]
    wrong = compare_cut(ctx, twice, home=folder + " " + folder)
    expect(not wrong, "; ".join(wrong[:8]))
    # 4 KB of short addresses leave less than 220 characters or main's own text.
    many = [("addresses", (ADDRESS + " ") * 200), ("addresses, one per line", (ADDRESS + "\n") * 200),
            ("no space at all", "z" * 9000), ("one address and no space", "z" * 9000 + "@" + "a.mx")]
    wrong = compare_cut(ctx, many)
    expect(not wrong, "; ".join(wrong))
    for top, seed in ((TOP, 1), (OTHER_TOP, 2)):
        lines = generated(ctx["generated"] // 2 + 1, seed, top)
        wrong = compare_cut(ctx, lines, top=top)
        expect(not wrong, "generated: %d of %d: %s" % (len(wrong), len(lines), "; ".join(wrong[:5])))
    return "%d places of the cut, %d generated lines" % (len(rows), 2 * (ctx["generated"] // 2 + 1))


def generated(count, seed, top):
    """Lines over 4 KB of the redacted kinds, words and long gaps, so that the cut falls anywhere in anything."""
    rng = random.Random(seed)
    rows = []
    for n in range(count):
        parts, size = [], 0
        goal = rng.randint(CUT - 60, CUT + 400)
        while size < goal + 300:
            part = rng.choice([
                lambda: " " * rng.randint(1, 1500), lambda: ADDRESS, lambda: "k" * rng.randint(1, 900) + "@" + "x.org",
                lambda: HEX[:rng.randint(1, 48)], lambda: top, lambda: HOME, lambda: top + "/src/app.js",
                lambda: HOME + "/a b/c", lambda: "/tmp/" + "d/" * rng.randint(1, 500), lambda: "/private/var/f/" + HEX,
                lambda: top[:rng.randint(1, len(top))], lambda: "ni\u00f1o \u20ac", lambda: "word", lambda: "@", lambda: "|",
                lambda: "\n", lambda: "\t", lambda: "="])()
            if rng.random() < 0.5:
                part += " "
            parts.append(part)
            size += len(part.encode("utf-8"))
        rows.append(("line %d of seed %d" % (n, seed), "".join(parts)))
    return rows


def short_lines_give_mains_output(ctx):
    texts = ["", " ", "plain words", "  two  spaces  ", "a|b|c", "tab\there", "line one\nline two\r\n", "\n\n", ADDRESS,
             "write to " + ADDRESS + ", or call", "not@an address", HEX, "abcdef", "abcdef0", "commit " + HEX[:40] + " is gone",
             "/tmp/x", "in /tmp/x/y z", "/private/var/folders/ab c", TOP, HOME, TOP + "/src and " + HOME + "/.ssh", HOME + HOME,
             TOP[:-3], "ni\u00f1o \u20ac \u00a0 fin", "z" * 219, "z" * 220, "z" * 221, "\u00f1" * 300, "back\\slash \\n %s $HOME",
             "push failed: " + "word " * 100, "E: " + " " * 2000 + TOP + " x", fill("one " + ADDRESS + " ", CUT - 1),
             "z" * (CUT - 1), "E: " + " " * (CUT - 4 - len(HEX)) + HEX, "\u00f1" * (CUT // 2 - 1), "say " + SECRET]
    expect(len(texts) >= 30 and all(len(t.encode("utf-8")) < CUT for t in texts), "the table: 30 lines under 4 KB")
    wrong = ["%r: %r, main %r" % (t[:60], ours[:120], mains[:120])
             for t, (ours, mains) in zip(texts, both(ctx, texts)) if ours != mains]
    expect(not wrong, "%d of %d: %s" % (len(wrong), len(texts), "; ".join(wrong[:8])))
    return "%d lines" % len(texts)


TESTS = [a_long_line_is_cleaned_in_linear_time, a_redaction_across_the_cut_still_holds, short_lines_give_mains_output]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    parser.add_argument("--generated", type=int, default=15 if WINDOWS else 60)
    args = parser.parse_args()
    ok_all = True
    with tempfile.TemporaryDirectory(prefix="uak-bb-clean-") as tmp:
        ctx = {"pkg": args.package.resolve(), "tmp": Path(tmp), "bash": resolve_binary("bash"), "generated": args.generated}
        for test in TESTS:
            if args.case and test.__name__ not in args.case:
                continue
            try:
                print("PASS %s (%s)" % (test.__name__, test(ctx)))
            except Exception as exc:  # noqa: BLE001
                ok_all = False
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:3000]))
    print("BB_CLEAN_LONG_LINE_RESULT " + ("PASS" if ok_all else "FAIL"))
    return 0 if ok_all else 1


if __name__ == "__main__":
    raise SystemExit(main())
