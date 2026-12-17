#!/usr/bin/env python3
"""UAK-380: a private key's header whose words are joined by other spaces is a private key for every secret scan.
Why (2026-12-15, follow-up 52, review r5 of UAK-276): the header of an RSA private key with each space written as U+00A0
passed the four scans of the kit, which each looked for a literal space:
- `secret_like` of lib/core.sh (every claims write) and `check_prompt` of the guard (a person's message): five dashes
  and `BEGIN ` somewhere before `PRIVATE KEY`;
- `RULES` of secret-scan (the files of a commit, a merge or a directory): `SEC_PRIVATE_KEY`;
- `SECRET_RE` of bb (what the black box writes): `PRIVATE KEY`.
Now a tab, two or more spaces, any of the Unicode spaces trailers.sh's `nz` maps (U+00A0, U+2000 to U+200A, U+202F,
U+205F, U+3000) and U+200B to U+200D or U+2060 between the words make no difference: one table goes through the four,
and all four hold each spelling back, the reason naming a private key as before. What passed (a public key or a
certificate written with those spaces, prose) still passes.
No key-shaped literal in this file: each header is built from its parts at run time. `--table` prints each row with
what each scan does; `--package COPY` runs another copy of the kit."""
import argparse
import os
import random
import re
import string
import subprocess
import tempfile
from pathlib import Path

from test_hack import expect, resolve_binary

ALNUM = string.ascii_letters + string.digits
DASH = "-" * 5
BEGIN, PRIV, KEY = "BEG" + "IN", "PRIV" + "ATE", "K" + "EY"


def mixed(n, seed):
    rng = random.Random(seed)
    s = [rng.choice(ALNUM) for _ in range(n)]
    s[0], s[1], s[2] = "M", "7", "q"
    return "".join(s)


def header(words, sep, last=None):
    """Five dashes, BEGIN, the words and five dashes; SEP between every two words (LAST, when given, between the last
    two only)."""
    words = [BEGIN] + words
    if last is None:
        return DASH + sep.join(words) + DASH
    return DASH + " ".join(words[:-1]) + last + words[-1] + DASH


# The spellings of what stands between two words: (name, characters). The space alone is the control: held on main too.
SEPS = [("one space", " "), ("a tab", "\t"), ("two spaces", "  "), ("three spaces", "   "), ("a tab and a space", "\t "),
        ("U+00A0", "\u00a0")]
SEPS += [("U+%04X" % c, chr(c)) for c in range(0x2000, 0x200B)]
SEPS += [("U+202F", "\u202f"), ("U+205F", "\u205f"), ("U+3000", "\u3000"), ("U+00A0 twice", "\u00a0\u00a0")]
for c in (0x200B, 0x200C, 0x200D, 0x2060):
    SEPS += [("U+%04X alone" % c, chr(c)), ("a space and U+%04X" % c, " " + chr(c)), ("U+%04X and a space" % c, chr(c) + " ")]
SEPS += [("U+3000 and U+200B", "\u3000\u200b"), ("U+00A0 and a tab", "\u00a0\t")]

KINDS = [[PRIV, KEY], ["RSA", PRIV, KEY], ["EC", PRIV, KEY], ["OPENSSH", PRIV, KEY], ["ENCRYPTED", PRIV, KEY],
         ["DSA", PRIV, KEY]]


def held_rows():
    """(label, text): every spelling of the header, each followed by a line of key body."""
    rows = []
    for i, (name, sep) in enumerate(SEPS):
        body = "\n" + mixed(64, 10 + i)
        rows.append(("RSA, %s between every word" % name, header(["RSA", PRIV, KEY], sep) + body))
        rows.append(("PRIVATE KEY, %s between every word" % name, header([PRIV, KEY], sep) + body))
        rows.append(("RSA, %s between PRIVATE and KEY only" % name, header(["RSA", PRIV, KEY], " ", last=sep) + body))
        kind = KINDS[i % len(KINDS)]
        rows.append(("%s, %s, after text on its line" % (" ".join(kind[:-2]) or "plain", name),
                     "pasted: " + header(kind, sep) + body))
    # Spellings mixed in one header, and a header that is not at the start of a message.
    rows.append(("U+00A0, a tab and U+3000 in one header",
                 DASH + BEGIN + "\u00a0OPENSSH\t" + PRIV + "\u3000" + KEY + DASH + "\n" + mixed(70, 90)))
    rows.append(("U+2060 and U+2007 in one header, second line",
                 "my key:\n" + DASH + BEGIN + "\u2060 EC\u2007" + PRIV + " \u2060" + KEY + DASH + "\n" + mixed(64, 91)))
    rows.append(("U+202F, indented", "    " + header(["RSA", PRIV, KEY], "\u202f") + "\n    " + mixed(64, 92)))
    return rows


# What passed on main and passes now: a public key, a certificate and a PGP public block written with the same spaces,
# prose with those spaces, and words that are not a header. Each is read by main's four patterns too (MAIN, as data)
# so that a row that main held cannot sit here.
NEAR = [
    ("a public key with U+00A0", header(["PUBLIC", KEY], "\u00a0") + "\n" + mixed(64, 100)),
    ("an RSA public key with a tab", header(["RSA", "PUBLIC", KEY], "\t") + "\n" + mixed(64, 101)),
    ("a certificate with U+3000", header(["CERTIFICATE"], "\u3000") + "\n" + mixed(64, 102)),
    ("a PGP public block with U+2003", header(["PGP", "PUBLIC", KEY, "BLOCK"], "\u2003") + "\n" + mixed(64, 103)),
    ("a certificate request with U+200B", header(["CERTIFICATE", "REQUEST"], "\u200b") + "\n" + mixed(64, 104)),
    ("prose with U+00A0", "keep the private\u00a0key in .env, never in the repository"),
    ("prose with many spaces", "Precio:\u00a0100\u2009MXN\u3000\u2014 the\u2003quick\u202fbrown\u205ffox\tjumps  over"),
    ("BEGIN in prose, then the words", "at the begin of the day the private\u00a0key rotates"),
    ("five dashes, then words", DASH + " notes " + DASH + "\u00a0rotate the key\u2002weekly"),
    ("an end line alone, lower case", DASH + "end\u00a0rsa\u00a0private\u00a0key" + DASH),
]
MAIN = {   # main's four readers of the header (0349420e1), built from pieces
    "secret_like": re.compile(re.escape(DASH + BEGIN + " ") + ".*" + re.escape(PRIV + " " + KEY), re.S),
    "guard": re.compile(re.escape(DASH + BEGIN + " ") + ".*" + re.escape(PRIV + " " + KEY), re.S),
    "secret-scan": re.compile(re.escape(DASH + BEGIN) + " ([A-Z0-9 ]+ )?" + PRIV + " " + KEY),
    "bb": re.compile(PRIV + " " + KEY),
}
SCANS = ("secret_like", "guard", "secret-scan", "bb")


def env():
    e = os.environ.copy()
    for k in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR"):
        e.pop(k, None)
    e.update({"UAK_BLACKBOX": "", "UAK_HARNESS": "test", "GIT_CONFIG_NOSYSTEM": "1", "UAK_REMOTE": "no-such-remote",
              "LC_ALL": "C", "HOME": os.environ.get("HOME", "/nonexistent-home")})
    return e


def bash(ctx, args, timeout=600):
    out = subprocess.run([ctx["bash"]] + args, capture_output=True, cwd=str(ctx["tmp"]), env=env(), timeout=timeout)
    return out.returncode, out.stdout.decode("utf-8", "replace"), out.stderr.decode("utf-8", "replace")


def rows_file(ctx, name, texts):
    (ctx["tmp"] / name).write_bytes(b"".join(t.encode("utf-8") + b"\0" for t in texts))
    return name


def secret_like_kinds(ctx, texts):
    """What secret_like prints for each text ('' when it lets it through), the function alone, under LC_ALL=C as uak
    runs it."""
    text = (ctx["pkg"] / ".uak/bin/lib/core.sh").read_text(encoding="utf-8")
    m = re.search(r"^secret_like\(\) \{\n.*?^\}\n", text, re.M | re.S)
    expect(m, "secret_like is not in core.sh")
    (ctx["tmp"] / "secret-like.sh").write_text(m.group(0), encoding="utf-8", newline="\n")
    drive = ('. ./secret-like.sh; while IFS= read -r -d "" t; do k=$(secret_like <<< "$t") || k=; printf "%s\\n" "$k"; '
             'done < "$1"')
    rc, out, err = bash(ctx, ["-c", drive, "drive", rows_file(ctx, "claims-rows", texts)])
    got = out.split("\n")[:-1]
    expect(rc == 0 and len(got) == len(texts), "secret_like: rc %d, %d answers for %d texts %s" % (rc, len(got), len(texts),
                                                                                                err[-300:]))
    return got


def guard_lines(ctx, texts):
    """The guard's exit code and first line of stderr for each text, through `guard check-prompt TEXT` (one bash reads
    the texts from a file: a Windows command line is globbed and its quotes rewritten)."""
    drive = ('G=$1; while IFS= read -r -d "" t; do "$BASH" "$G" check-prompt "$t" > /dev/null 2> err.txt; rc=$?; line=; '
             'IFS= read -r line < err.txt || :; printf "%s\\t%s\\n" "$rc" "$line"; done < "$2"')
    rc, out, err = bash(ctx, ["-c", drive, "drive", str(ctx["pkg"] / ".uak/bin/guard"), rows_file(ctx, "guard-rows", texts)],
                        timeout=1800)
    got = [tuple(line.split("\t", 1)) for line in out.split("\n")[:-1]]
    expect(rc == 0 and len(got) == len(texts), "guard: %d answers for %d texts %s" % (len(got), len(texts), err[-300:]))
    return [(int(code), line) for code, line in got]


def bb_held(ctx, texts):
    """bb's own SECRET_RE, read from bb and run as its clean() runs it (grep -Eq on the raw text, LC_ALL=C)."""
    drive = ('LC_ALL=C; export LC_ALL; eval "$(sed -n "/^SECRET_RE=/p" "$1")"; [ -n "$SECRET_RE" ] || exit 3; '
             'while IFS= read -r -d "" t; do if printf "%s" "$t" | grep -Eq -- "$SECRET_RE"; then printf H; else printf P; fi; '
             'done < "$2"')
    rc, out, err = bash(ctx, ["-c", drive, "drive", str(ctx["pkg"] / ".uak/bin/bb"), rows_file(ctx, "bb-rows", texts)])
    expect(rc == 0 and len(out) == len(texts) and set(out) <= {"H", "P"}, "bb: rc %d %r %s" % (rc, out[:40], err[-300:]))
    return [c == "H" for c in out]


def scan_findings(ctx, texts, name):
    """[(rule, line within the text)] of secret-scan for each text: one file, the texts one after the other, read from
    the index (git grep) and from the directory (grep), which must find the same."""
    lines, owner = [], []
    for i, t in enumerate(texts):
        for j, part in enumerate(t.split("\n")):
            lines.append(part)
            owner.append((i, j + 1))
    root = ctx["tmp"] / name
    root.mkdir()
    (root / "rows.txt").write_bytes(("\n".join(lines) + "\n").encode("utf-8"))
    subprocess.run([ctx["git"], "-C", str(root), "init", "-q"], check=True, capture_output=True, env=env())
    subprocess.run([ctx["git"], "-C", str(root), "add", "-f", "--", "rows.txt"], check=True, capture_output=True, env=env())
    scan = [str(ctx["pkg"] / ".uak/bin/secret-scan")]
    no = ["--decisions", str(ctx["tmp"] / "no-decisions")]
    got = []
    for args in (["--tracked"], ["--directory", str(root)]):
        out = subprocess.run([ctx["bash"]] + scan + args + no, capture_output=True, cwd=str(root), env=env(), timeout=600)
        err = out.stderr.decode("utf-8", "replace")
        expect(out.returncode in (0, 1), "secret-scan %s: rc %d %s" % (args[0], out.returncode, err[-400:]))
        found = [[] for _ in texts]
        for m in re.finditer(r"^SECRET_FOUND: rows\.txt:([0-9]+) (SEC_[A-Z_]+)$", err, re.M):
            i, j = owner[int(m.group(1)) - 1]
            found[i].append((m.group(2), j))
        got.append([sorted(f) for f in found])
    differ = ["%r: index %r, directory %r" % (shown(texts[i]), a, b) for i, (a, b) in enumerate(zip(*got)) if a != b]
    expect(not differ, "secret-scan from the index and from the directory differ on %d rows: %s" % (
        len(differ), "; ".join(differ[:8])))
    return got[0]


def verdicts(ctx, rows):
    """[(label, text, {scan: (held, reason)})] for each (label, text) row. Every scan runs once over the whole table
    (the headers and NEAR), whatever rows a case asks for: a guard per row costs about 0.3 s on Windows."""
    if "verdicts" not in ctx:
        ctx["verdicts"] = dict(((label, text), got) for label, text, got in read_all(ctx, held_rows() + NEAR))
    return [(label, text, ctx["verdicts"][(label, text)]) for label, text in rows]


def read_all(ctx, rows):
    texts = [t for _, t in rows]
    claims = secret_like_kinds(ctx, texts)
    guard = guard_lines(ctx, texts)
    ctx["n"] = ctx.get("n", 0) + 1
    scan = scan_findings(ctx, texts, "scan-%d" % ctx["n"])
    held = bb_held(ctx, texts)
    out = []
    for i, (label, text) in enumerate(rows):
        out.append((label, text, {
            "secret_like": (claims[i] != "", claims[i]),
            "guard": (guard[i][0] == 2, guard[i][1]),
            "secret-scan": (bool(scan[i]), scan[i]),
            "bb": (held[i], "SECRET_RE" if held[i] else ""),
        }))
    return out


def shown(text):
    s = text.encode("unicode_escape").decode("ascii")
    return s if len(s) <= 70 else s[:50] + "..." + s[-16:]


def header_line(text):
    """The line of the text that holds the header (1 for most rows)."""
    for j, part in enumerate(text.split("\n")):
        if DASH + BEGIN in part:
            return j + 1
    return 0


def a_key_header_with_other_spaces_is_held_back_everywhere(ctx):
    wrong = []
    rows = held_rows()
    for label, text, got in verdicts(ctx, rows):
        claims, guard, scan, bb = (got[s] for s in SCANS)
        if claims != (True, "a private key"):
            wrong.append("%s: secret_like says %r" % (label, claims[1]))
        if not guard[0] or not guard[1].startswith("UAK_GUARD: your message looks like it contains a secret (private key, "):
            wrong.append("%s: the guard says %r" % (label, guard[1][:120]))
        if scan[1] != [("SEC_PRIVATE_KEY", header_line(text))]:
            wrong.append("%s: secret-scan finds %r" % (label, scan[1]))
        if not bb[0]:
            wrong.append("%s: bb lets it through" % label)
    expect(len(rows) >= 140, "the table needs every spelling: %d rows" % len(rows))
    expect(not wrong, "%d of %d: %s" % (len(wrong), len(rows) * 4, "; ".join(wrong[:12])))
    return "%d spellings, each held back by the four scans as a private key" % len(rows)


def the_four_scans_agree_on_the_header_table(ctx):
    """One table, the headers and the rows that pass: the four scans give each row one answer, the row's own."""
    table = [(label, text, True) for label, text in held_rows()] + [(label, text, False) for label, text in NEAR]
    got = verdicts(ctx, [(label, text) for label, text, _ in table])
    wrong = []
    for (label, text, want), (_, _, g) in zip(table, got):
        answers = dict((s, g[s][0]) for s in SCANS)
        if set(answers.values()) != {want}:
            wrong.append("%s %r: want %s, %s" % (label, shown(text), "held" if want else "passed",
                                                 ", ".join("%s %s" % (s, "held" if answers[s] else "passed") for s in SCANS)))
    covered = set(name for name, _ in SEPS)
    expect({"a tab", "two spaces", "U+00A0", "U+2000", "U+200A", "U+202F", "U+205F", "U+3000", "U+200B alone",
            "U+200C alone", "U+200D alone", "U+2060 alone"} <= covered, "a spelling of the acceptance is missing")
    expect(not wrong, "%d rows disagree: %s" % (len(wrong), "; ".join(wrong[:12])))
    return "%d rows, one answer from the four scans (%d held, %d passed)" % (len(table), len(table) - len(NEAR), len(NEAR))


def what_passed_still_passes(ctx):
    """The rows that main's four readers let through (checked against them, kept as data above) pass the four now."""
    wrong = []
    for label, text in NEAR:
        for scan, pattern in MAIN.items():
            expect(not pattern.search(text), "the fixture row %r was held by main's %s" % (label, scan))
    for label, text, got in verdicts(ctx, NEAR):
        held = [s for s in SCANS if got[s][0]]
        if held:
            wrong.append("%s %r: held by %s" % (label, shown(text), ", ".join(held)))
    expect(not wrong, "; ".join(wrong))
    return "%d rows main let through pass the four scans" % len(NEAR)


TESTS = [a_key_header_with_other_spaces_is_held_back_everywhere, the_four_scans_agree_on_the_header_table,
         what_passed_still_passes]


def table(ctx):
    rows = [(label, text, True) for label, text in held_rows()] + [(label, text, False) for label, text in NEAR]
    got = verdicts(ctx, [(label, text) for label, text, _ in rows])
    print("%-6s %-7s %-7s %-7s %-7s %s" % ("want", "claims", "guard", "files", "bb", "row"))
    for (label, _, want), (_, _, g) in zip(rows, got):
        print("%-6s %-7s %-7s %-7s %-7s %s" % ("held" if want else "pass", *("held" if g[s][0] else "pass" for s in SCANS),
                                              label))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    parser.add_argument("--table", action="store_true", help="print what each scan does with each row")
    args = parser.parse_args()
    ok_all = True
    with tempfile.TemporaryDirectory(prefix="uak-key-header-") as tmp:
        ctx = {"pkg": args.package.resolve(), "tmp": Path(tmp), "bash": resolve_binary("bash"), "git": resolve_binary("git")}
        if args.table:
            table(ctx)
            return 0
        for test in TESTS:
            if args.case and test.__name__ not in args.case:
                continue
            try:
                print("PASS %s (%s)" % (test.__name__, test(ctx)))
            except Exception as exc:  # noqa: BLE001
                ok_all = False
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:3000]))
    print("SECRET_KEY_HEADER_SPACES_RESULT " + ("PASS" if ok_all else "FAIL"))
    return 0 if ok_all else 1


if __name__ == "__main__":
    raise SystemExit(main())
