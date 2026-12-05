#!/usr/bin/env python3
"""UAK-313: one cleaner for every text the kit shows from an untrusted source, the same in the shell and in Python.
Why (reviews of UAK-300, UAK-276, UAK-247 and UAK-264, 2026-12-03 and 04): six tasks were rejected for one defect, each
fixed with its own copy of a byte-level cleaner, and the copies disagreed (the lessons' one let bidi controls and U+2028
through). kit/.uak/bin/lib/untrusted.sh (`UAK_CLEAN_AWK`, `uak_clean MAX`) and kit/.uak/bin/lib/untrusted.py
(`clean(text, max_chars)`) are the one cleaner; one table of bytes runs through both and through an oracle written here
with Python's own UTF-8 decoder, compared byte for byte. The awk prints its version on a failure, so the macOS (BSD awk)
and Windows logs say which awk differed. No network; real Git only in a_planted_lesson_reaches_no_terminal_raw."""
import argparse
import importlib.util
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unicodedata
from pathlib import Path

from test_hack import Runner, expect, resolve_binary

REPO = Path(__file__).resolve().parents[3]
CUT = "… (cut: %d characters)"
# The contract, written out again here on purpose (the oracle must not read the library's table): beyond the C0, DEL and
# C1 controls (Unicode category Cc), the characters shown as `?`. Code point ranges, both ends included.
SPEC_HIDDEN = [
    (0x00AD, 0x00AD),    # soft hyphen: invisible, splits a word a filter looks for
    (0x034F, 0x034F),    # combining grapheme joiner: invisible
    (0x061C, 0x061C),    # Arabic letter mark: a bidi control
    (0x115F, 0x1160),    # Hangul fillers: blank, used for names that look empty
    (0x17B4, 0x17B5),    # Khmer inherent vowels: invisible
    (0x180B, 0x180F),    # Mongolian variation selectors and vowel separator (U+180E)
    (0x200B, 0x200F),    # zero-width space, ZWNJ, ZWJ, LRM, RLM
    (0x2028, 0x202E),    # line and paragraph separators, bidi embeddings and overrides
    (0x2060, 0x206F),    # word joiner, invisible operators, bidi isolates, deprecated format characters
    (0x3164, 0x3164),    # Hangul filler
    (0xFE00, 0xFE0F),    # variation selectors (an emoji's U+FE0F too: "❤️" shows as "❤?")
    (0xFEFF, 0xFEFF),    # zero-width no-break space (BOM)
    (0xFFA0, 0xFFA0),    # halfwidth Hangul filler
    (0xFFF9, 0xFFFB),    # interlinear annotation controls
    (0x1D173, 0x1D17A),  # musical formatting controls
    (0xE0000, 0xE007F),  # tag characters: invisible ASCII ("ASCII smuggling")
    (0xE0100, 0xE01EF),  # variation selectors supplement: one hidden byte each ("emoji smuggling")
]


def spec_hidden(cp):
    return any(lo <= cp <= hi for lo, hi in SPEC_HIDDEN)


def oracle(data, max_chars=0):
    """The contract, with Python's strict UTF-8 decoder: at each byte the shortest slice of 1 to 4 bytes that decodes to
    one character is that character; none: the byte is bad and shows as `?`. Tab a space; Cc and SPEC_HIDDEN `?`."""
    units, i = [], 0
    while i < len(data):
        ch, step = None, 1
        for k in (1, 2, 3, 4):
            try:
                got = data[i:i + k].decode("utf-8")
            except UnicodeDecodeError:
                continue
            if len(got) == 1 and i + k <= len(data):
                ch, step = got, k
            break
        if ch is None:
            units.append("?")
        elif ch == "\t":
            units.append(" ")
        elif unicodedata.category(ch) == "Cc" or spec_hidden(ord(ch)):
            units.append("?")
        else:
            units.append(ch)
        i += step
    if max_chars and len(units) > max_chars:
        return "".join(units[:max_chars]) + CUT % (len(units) - max_chars)
    return "".join(units)


def load_py(package):
    p = package / ".uak/bin/lib/untrusted.py"
    spec = importlib.util.spec_from_file_location("untrusted_under_test", str(p))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def utf8_locale():
    """A UTF-8 locale this machine has (C.UTF-8 on Linux and Git Bash, en_US.UTF-8 on macOS)."""
    try:
        have = subprocess.run(["locale", "-a"], capture_output=True, text=True, timeout=20).stdout.split()
    except (OSError, subprocess.SubprocessError):
        have = []
    for want in ("C.UTF-8", "C.utf8", "en_US.UTF-8", "en_US.utf8"):
        if want in have:
            return want
    return "C.UTF-8"


class Shell:
    def __init__(self, package, bash, scratch):
        self.lib = (package / ".uak/bin/lib").as_posix()
        self.bash, self.scratch, self.n = bash, Path(scratch), 0
        self._version = None

    def run(self, script, args, data=b"", loc="C"):
        env = {**os.environ, "LC_ALL": loc, "LANG": loc}
        return subprocess.run([self.bash, "-c", script, "_", self.lib] + [str(a) for a in args], input=data,
                              capture_output=True, env=env, timeout=300)

    def awk_version(self):
        if self._version is None:
            # gawk and BSD awk say it to --version, mawk to -W version, busybox to no argument at all.
            r = self.run('v=$({ awk --version; awk -W version; awk; } 2>&1 < /dev/null | grep -i -E "gnu awk|mawk|awk version|busybox" | head -n 1); '
                         'printf "%s (%s)" "${v:-unknown awk}" "$(command -v awk)"', [])
            self._version = r.stdout.decode("utf-8", "replace").strip()
        return self._version

    def clean(self, data, max_chars=0, loc="C"):
        """uak_clean MAX: all of stdin is one text; its output is the cleaned text and a newline."""
        r = self.run('. "$1/untrusted.sh" && uak_clean "$2"', [max_chars], data, loc)
        expect(r.returncode == 0 and r.stdout.endswith(b"\n"),
               "uak_clean %d failed (rc %d) on %r under %s, awk %s: %r" % (max_chars, r.returncode, data[:60], loc, self.awk_version(), r.stderr[-400:]))
        return r.stdout[:-1]

    def clean_many(self, datas, max_chars=0, loc="C"):
        """uak_clean MAX on each text, in one bash (Windows pays for every bash it starts): the outputs, in order."""
        self.n += 1
        d = self.scratch / ("many-%d" % self.n)
        d.mkdir()
        for k, data in enumerate(datas):
            (d / ("%05d" % k)).write_bytes(data)
        r = self.run('. "$1/untrusted.sh" || exit 9; for f in "$3"/[0-9]*; do uak_clean "$2" < "$f" > "$f.out" || echo "failed $f rc $?"; done',
                     [max_chars, d.as_posix()], b"", loc)
        expect(r.returncode == 0 and not r.stdout, "uak_clean %d under %s, awk %s: %r %r" % (max_chars, loc, self.awk_version(), r.stdout[-400:], r.stderr[-400:]))
        outs = []
        for k in range(len(datas)):
            o = (d / ("%05d.out" % k)).read_bytes()
            expect(o.endswith(b"\n"), "uak_clean ends its output with a newline: %r" % o[-40:])
            outs.append(o[:-1])
        return outs

    def lines(self, items, max_chars=0, loc="C"):
        """UAK_CLEAN_AWK put before a caller's own program, as mem_select does: one item a line, `uak_show` of each."""
        self.n += 1
        f = self.scratch / ("items-%d" % self.n)
        f.write_bytes(b"".join(i + b"\n" for i in items))
        r = self.run('. "$1/untrusted.sh" && LC_ALL=C awk -v max="$2" "$UAK_CLEAN_AWK"\' { print uak_show($0, max + 0) }\' "$3"',
                     [max_chars, f.as_posix()], b"", loc)
        expect(r.returncode == 0, "the awk failed (rc %d), awk %s: %r" % (r.returncode, self.awk_version(), r.stderr[-400:]))
        out = r.stdout.split(b"\n")
        expect(out[-1] == b"" and len(out) == len(items) + 1, "one line out per line in: %d for %d, awk %s" % (len(out) - 1, len(items), self.awk_version()))
        return out[:-1]


def compare(what, items, got, want, awk):
    """Byte for byte; on a difference, the first ones with their bytes in hex, and the awk that gave them."""
    bad = [(i, g, w) for i, (g, w) in enumerate(zip(got, want)) if g != w]
    if bad or len(got) != len(want):
        lines = ["%s: %d of %d differ (awk %s)" % (what, len(bad), len(want), awk)]
        for i, g, w in bad[:40]:
            lines.append("  in %s\n   got  %s\n   want %s" % (items[i].hex(" "), g.hex(" "), w.hex(" ")))
        raise AssertionError("\n".join(lines))


def byte_table():
    """Every byte at the start, middle and end; every pair with a lead C0..DF; the sequences the reviews named."""
    t = []
    for b in range(256):
        t += [bytes([b]), b"a" + bytes([b]) + b"z", b"xy" + bytes([b])]
    for lead in range(0xC0, 0xE0):
        for second in range(256):
            t += [bytes([lead, second]), b"<" + bytes([lead, second]) + b">"]
    seqs = [
        b"", b"plain ascii, kept byte for byte: ~!@#$%^&*()_+{}|:\"<>?`-=[]\\;',./",
        b"a\xc3", b"a\xe2\x82", b"a\xf0\x9f\x98", b"\xe2\x82a", b"\xf0\x9f\x98a",            # leads cut short, at the end and before a letter
        b"\xc0\x80", b"\xc1\xbf", b"\xe0\x80\x80", b"\xe0\x9f\xbf", b"\xf0\x80\x80\x80", b"\xf0\x8f\xbf\xbf",  # overlong
        b"\xed\xa0\x80", b"\xed\xbf\xbf", b"\xed\x9f\xbf",                                       # surrogates; U+D7FF is valid
        b"\xf4\x8f\xbf\xbf", b"\xf4\x90\x80\x80", b"\xf5\x80\x80\x80", b"\xf7\xbf\xbf\xbf", b"\xf8\x88\x80\x80\x80", b"\xfe\xff",
        b"\x80", b"\xbf\xbf", b"ab\xff\xc3(\xed\xa0\x80\xf8\x88\x80\x80\x80\xc3\xa9",
        b"\x1b[31mred\x1b[0m \x1b]0;title\x07 \x9b2J \xc2\x9b2J \xc2\x85 tab\there\rcr",
        "❤️ \U0001F468‍\U0001F469‍\U0001F467 \U0001F3F4\U000E0067\U000E0062\U000E0073\U000E0063\U000E0074\U000E007F".encode(),
        "A‮evil‬ ⁦iso⁩  line para ​zw﻿bom ­soft ᠎ ㅤ ᅟ".encode(),
        "\U000E0100\U000E01EF\U000E01F0 \U0001D173\U0001D17A\U0001D17B ︀️︐ ￹￻￼".encode(),
        "café € 中文 \U0001F600  nbsp ́ אב".encode(),
    ]
    for lo, hi in SPEC_HIDDEN + [(0x80, 0x9F), (0x7F, 0x7F), (0xD7FF, 0xD7FF), (0xE000, 0xE000), (0xFFFD, 0xFFFF), (0x10FFFF, 0x10FFFF)]:
        for cp in (lo - 1, lo, hi, hi + 1):
            if 0 <= cp <= 0x10FFFF and not 0xD800 <= cp <= 0xDFFF:
                seqs.append(b"[" + chr(cp).encode() + b"]")
    t += seqs
    mixed = ("wé€\U0001F600‮\x1b\t".encode() + b"\xff\xc3(")
    long_line = (mixed * 800)[:10000]
    t.append(long_line)
    return t, long_line


def sweep_lines():
    """Every code point of the BMP and of plane 1 (surrogates excepted), then planes 14 to 16's edges: 256 a line."""
    cps = [c for c in range(0x20, 0x20000) if not 0xD800 <= c <= 0xDFFF and c not in (0x0A, 0x0D)]
    cps += list(range(0xE0000, 0xE0200)) + list(range(0xF0000, 0xF0100)) + list(range(0x10FF00, 0x110000))
    return ["".join(chr(c) for c in cps[i:i + 256]).encode() for i in range(0, len(cps), 256)]


def both_cleaners_agree_on_the_byte_table(package, bash, scratch):
    py = load_py(package)
    sh = Shell(package, bash, scratch)
    table, long_line = byte_table()
    loc = utf8_locale()
    # The library's own table is one string, the same in both files.
    shared = sh.run('. "$1/untrusted.sh" && printf "%s" "$UAK_HIDDEN"', []).stdout.decode()
    expect(shared and shared == py.HIDDEN, "UAK_HIDDEN of untrusted.sh %r and HIDDEN of untrusted.py %r" % (shared, getattr(py, "HIDDEN", None)))
    line_items = [t for t in table if b"\n" not in t and b"\x00" not in t]
    for mx in (0, 1, 2, 3):
        want = [oracle(t, mx).encode() for t in table]
        compare("untrusted.py clean(text, %d) against the oracle" % mx, table, [py.clean(t, mx).encode() for t in table], want, "-")
        compare("untrusted.py clean(str, %d)" % mx, table, [py.clean(t.decode("utf-8", "surrogateescape"), mx).encode() for t in table], want, "-")
        # Git for Windows' gawk reads a line in text mode: a CR that ends the line is gone before the cleaner sees it (nothing
        # raw reaches the terminal; a CR anywhere else is `?`). Only there, such an item is expected without that CR.
        lw = [oracle(t[:-1] if os.name == "nt" and t.endswith(b"\r") else t, mx).encode() for t in line_items]
        for where in ("C", loc):
            compare("UAK_CLEAN_AWK, max %d, a caller's awk under LC_ALL=C (shell started in %s)" % (mx, where), line_items,
                    sh.lines(line_items, mx, where), lw, sh.awk_version())
    # The items a line cannot carry (a newline, NUL), the empty text and the 10,000-byte line, through uak_clean, in both locales.
    special = [b"", long_line, b"two\nlines\n", b"\n", b"nul\x00inside\x00", b"\x00", b"a\x00z", b"xy\n", "\u00e9\n\u20ac".encode(),
               b"\r", b"xy\r", b"a\r\nb", b"\r\n", b"crlf\r\nlines\r\n", b"\xc3\r\n"]
    whole = [t for t in table if b"\n" in t or b"\x00" in t] + special
    for where in ("C", loc):
        for mx, items in ((0, whole), (3, special), (9999, special), (10000, special)):
            compare("uak_clean %d under %s" % (mx, where), items, sh.clean_many(items, mx, where),
                    [oracle(t, mx).encode() for t in items], sh.awk_version())
    # Every code point of the BMP and plane 1, and the edges of planes 14 to 16.
    sweep = sweep_lines()
    compare("the code point sweep", sweep, sh.lines(sweep, 0, loc), [oracle(s).encode() for s in sweep], sh.awk_version())
    compare("the code point sweep (python)", sweep, [py.clean(s, 0).encode() for s in sweep], [oracle(s).encode() for s in sweep], "-")
    # A few rows a person reads, written out (the oracle could share a mistake with both).
    rows = [
        (b"\x1b[31mred\x07", "?[31mred?"), (b"a\tb\rc", "a b?c"), ("x‮y z​w".encode(), "x?y?z?w"),
        (b"\xc2\x9b\xc2\x85\x9b", "???"), (b"ab\xff\xc3(\xed\xa0\x80\xf8\x88\x80\x80\x80\xc3\xa9", "ab??(????????é"),
        (b"\xe0\x80\x80", "???"), (b"\xed\xa0\x80", "???"), (b"\xf4\x90\x80\x80", "????"), (b"a\xe2\x82", "a??"),
        ("❤️".encode(), "❤?"), ("\U0001F468‍\U0001F469".encode(), "\U0001F468?\U0001F469"),
        ("café 中 \U0001F600".encode(), "café 中 \U0001F600"), (b"", ""),
        (b"nul\x00x", "nul?x"), (b"two\nlines", "two?lines"),
    ]
    for data, want in rows:
        expect(py.clean(data, 0) == want, "python: %r gave %r, want %r" % (data, py.clean(data, 0), want))
        got = sh.clean(data, 0)
        expect(got == want.encode(), "uak_clean: %r gave %r, want %r (awk %s)" % (data, got, want, sh.awk_version()))
    return "%d table items x 4 limits, %d through uak_clean in C and %s, %d sweep lines: python, awk (%s) and the oracle agree" % (
        len(table), len(whole), loc, len(sweep), sh.awk_version())


def a_cut_never_splits_a_character(package, bash, scratch):
    py = load_py(package)
    sh = Shell(package, bash, scratch)
    units = [("ascii", b"a"), ("2 bytes", "é".encode()), ("3 bytes", "€".encode()), ("4 bytes", "\U0001F600".encode()),
             ("a bad byte", b"\xff"), ("a bidi control", "‮".encode()), ("a tag", "\U000E0041".encode()), ("a tab", b"\t"),
             ("a cut lead", b"\xf0\x9f\x98")]
    items, limits = [], (1, 2, 3, 4, 5, 49, 50, 51, 52, 53, 54)
    for name, unit in units:
        for pad in range(4):
            items.append((name, pad, b"q" * pad + unit * 50))
    for mx in limits:
        got_sh = sh.lines([t for _, _, t in items], mx)
        for (name, pad, text), s in zip(items, got_sh):
            want = oracle(text, mx)
            p = py.clean(text, mx)
            expect(p == want and s == want.encode(), "%s, pad %d, max %d: python %r, shell %r, want %r (awk %s)" % (name, pad, mx, p[-40:], s[-40:], want[-40:], sh.awk_version()))
            s.decode("utf-8")   # strict: a cut inside a character raises
            total = len(oracle(text, 0))   # one character per output unit: a `?` stands for one character or one bad byte
            kept = s.decode().split("… (cut")[0]
            expect(len(kept) == min(mx, total), "%s, pad %d, max %d: %d characters kept" % (name, pad, mx, len(kept)))
            if total > mx:
                expect(s.decode().endswith(CUT % (total - mx)), "%s, pad %d, max %d: the true count %d: %r" % (name, pad, mx, total - mx, s[-40:]))
            else:
                expect("(cut" not in s.decode(), "%s, pad %d, max %d: whole, nothing said" % (name, pad, mx))
    # uak_clean (one process) and the cut at exactly MAX and MAX + 1.
    for text in ("é" * 10, "\U0001F600" * 10, "a‮" * 5):
        b = text.encode()
        expect(sh.clean(b, 10) == oracle(b, 10).encode() == py.clean(b, 10).encode() and "(cut" not in oracle(b, 10), "10 at MAX 10: whole")
        expect(sh.clean(b, 9).decode().endswith(CUT % 1) and sh.clean(b, 9) == py.clean(b, 9).encode(), "10 at MAX 9: cut by one")
    return "%d texts x %d limits: never inside a character, the true count, both cleaners" % (len(items), len(limits))


def a_failing_awk_is_never_empty_text(package, bash, scratch):
    """A caller can tell a failed cleaner from an empty text (a review rejected an empty success): an awk that dies, and
    an awk that reads characters instead of bytes (gawk under a UTF-8 locale, when this machine has gawk; its END follows
    the header's rule and starts with `if (UAK_BAD) exit UAK_BAD`)."""
    sh = Shell(package, bash, scratch)
    # The dead awk is a shell function named awk (it wins over PATH on every system; a PATH entry "C:/..." splits at its
    # colon in Git Bash, so a shim folder on PATH was never found there): uak_clean calls `awk` by name.
    r = sh.run('awk() { return 2; }; . "$1/untrusted.sh" && x=$(printf "%s" "text" | uak_clean 5); echo "rc=$? out=[$x]"', [])
    expect(b"rc=2 out=[]" in r.stdout and b"uak_clean: the awk failed (exit 2)" in r.stderr, "a dead awk: %r %r" % (r.stdout, r.stderr))
    ok = sh.run('. "$1/untrusted.sh" && x=$(printf "" | uak_clean 5); echo "rc=$? out=[$x]"', [])
    expect(b"rc=0 out=[]" in ok.stdout and not ok.stderr, "an empty text is an empty success: %r %r" % (ok.stdout, ok.stderr))
    gawk = shutil.which("gawk")
    if not gawk:
        return "a dead awk: status 2 and a message, an empty text: status 0; no gawk here for the character awk"
    loc = utf8_locale()
    r = sh.run('. "$1/untrusted.sh" && printf "a\\033b\\n" | LC_ALL=%s "$2" "$UAK_CLEAN_AWK"\' { print uak_show($0, 5) } END { if (UAK_BAD) exit UAK_BAD; print "end" }\'; echo "rc=$?"' % loc, [gawk])
    expect(r.stdout == b"rc=3\n" and b"does not read bytes" in r.stderr, "gawk under %s: %r %r" % (loc, r.stdout, r.stderr))
    return "a dead awk: status 2 and a message; an empty text: status 0; gawk reading characters (%s): status 3, nothing printed" % loc


def plant(r, f, lines):
    """Lines written into claims:memory/LESSONS.md by hand, outside `uak learn` (a clone of the fixture's remote)."""
    hand = f.base / "hand"
    if not hand.exists():
        r.g(f.base, "clone", "-q", "--branch", "claims", f.remote, hand)
        r.g(hand, "config", "user.name", "Hand")
        r.g(hand, "config", "user.email", "hand@example.invalid")
    r.g(hand, "pull", "-q", "origin", "claims")
    log = hand / "memory" / "LESSONS.md"
    log.write_bytes(log.read_bytes() + b"".join(lines))
    r.g(hand, "add", "memory/LESSONS.md")
    r.g(hand, "commit", "-q", "-m", "planted by hand")
    r.g(hand, "push", "-q", "origin", "HEAD:claims")


EVIL = (b"planted alpha \x1b[2J bravo \x07 charlie \xe2\x80\xae delta \xe2\x80\xa8 echo \xff\xc3( foxtrot \xe2\x80\x8b golf "
        b"\xc2\x9b hotel \r india \x7f juliet \xed\xa0\x80 kilo")
EVIL_SHOWN = "planted alpha ?[2J bravo ? charlie ? delta ? echo ??( foxtrot ? golf ? hotel ? india ? juliet ??? kilo"


def raw_left(out):
    """What in a command's whole output would reach a terminal raw: a byte that is not UTF-8, a control other than a
    newline, or a hidden character."""
    try:
        text = out.decode("utf-8")
    except UnicodeDecodeError as exc:
        return "not UTF-8: %s" % exc
    bad = sorted({"U+%04X" % ord(c) for c in text if c != "\n" and (unicodedata.category(c) == "Cc" or spec_hidden(ord(c)))})
    return ", ".join(bad)


def a_planted_lesson_reaches_no_terminal_raw(package, bash, scratch):
    git = resolve_binary("git")
    r = Runner(package, Path(scratch), bash, git)
    f = r.fixture("planted", paths={"HACK-001": "src/a.txt", "HACK-002": "src/b.txt"}, count=2)
    env1 = {"UAK_AGENT": "agent-1", "UAK_HUMAN": "", "UAK_REMOTE": "origin", "UAK_NOW": "1000100"}
    r.run([bash, ".uak/bin/uak", "learn", "a first lesson on the a path: written by learn", "--path", "src/a.txt"],
          cwd=f.clones[0], env={**env1, "UAK_NOW": "1000005"})
    plant(r, f, [b"- 2 | 1000010 | ev\x1b[31mil\xe2\x80\xae | HACK-\x07001 | src/a.txt | " + EVIL + b"\n"])
    f.claim(0, "HACK-001")
    seen = {}
    for name, args in (("next", ["next"]), ("recall", ["recall", "HACK-001"]), ("recall --similar", ["recall", "--search", "planted alpha bravo charlie"])):
        # Bytes, as a terminal gets them (the Runner decodes with "replace", which would hide a raw byte).
        out = subprocess.run([bash, ".uak/bin/uak"] + args, cwd=f.worktrees[0], env={**r.env, **env1}, capture_output=True, timeout=240)
        whole = out.stdout + b"\n" + out.stderr
        seen[name] = whole
        expect(out.returncode == 0, "uak %s: rc %d: %r" % (name, out.returncode, whole[-800:]))
        left = raw_left(whole)
        expect(not left, "uak %s printed raw: %s\n%r" % (name, left, whole[-1500:]))
    for name in ("next", "recall"):
        text = seen[name].decode("utf-8")
        expect(EVIL_SHOWN in text, "uak %s shows the planted lesson with ? in place: %r" % (name, text[-1200:]))
        expect("ev?[31mil?" in text and "HACK-?001" in text, "uak %s: who and task cleaned too: %r" % (name, text[-1200:]))
    expect("planted alpha ?[2J bravo ? charlie" in seen["recall --similar"].decode("utf-8"), "recall --similar: %r" % seen["recall --similar"][-800:])
    # No new process per lesson: the cleaner runs inside the reader's own awk. `uak recall` with one lesson and with
    # twenty planted ones (controls, bidi, bad bytes) starts the same number of processes (test_claims_perf's shims).
    from test_claims_perf import processes, bash_major
    note = "processes not counted (bash 3.2 has no $BASHPID)"
    if bash_major(r) >= 4:
        g = r.fixture("count", paths={"HACK-001": "src/a.txt"}, count=1)
        r.run([bash, ".uak/bin/uak", "learn", "a first lesson on the a path: written by learn", "--path", "src/a.txt"],
              cwd=g.clones[0], env={**env1, "UAK_NOW": "1000005"})
        g.claim(0, "HACK-001")
        counts = []
        for rnd in range(2):
            if rnd:
                plant(r, g, [b"- %d | 1000010 | who | HACK-001 | src/a.txt | " % n + EVIL + b"\n" for n in range(2, 22)])
            r.run([bash, ".uak/bin/uak", "recall", "HACK-001"], cwd=g.worktrees[0], env=env1)
            n, out = processes(r, g.worktrees[0], [".uak/bin/uak", "recall", "HACK-001"], "", env1)
            expect(out.returncode == 0, out.stdout + out.stderr)
            counts.append(n)
        expect(counts[1] == counts[0], "recall with 1 lesson started %d processes, with 21 lessons %d" % tuple(counts))
        note = "recall starts %d processes with 1 lesson and with 21" % counts[0]
    return "next, recall and recall --similar: whole output read, no raw byte; " + note


def mem_similar_filters_under_lc_all_c(package, bash, scratch):
    """mem_similar reads lessons, inbox rejects and decisions with its own awk under LC_ALL=C: what it prints is cleaned,
    and the words beyond ASCII still match, the same whatever locale the shell had."""
    tx = Path(scratch) / "tx"
    (tx / "memory").mkdir(parents=True)
    (tx / "inbox").mkdir()
    (tx / "memory" / "LESSONS.md").write_bytes(b"# Lessons\n\n- 1 | 1000000 | jud\x1bge | HACK-009 | src/a.txt | caf\xc3\xa9 r\xc3\xa9sum\xc3\xa9 na\xc3\xafve "
                                               + EVIL + b"\n")
    (tx / "inbox" / "log.md").write_bytes(b"# Log\n\n- 1 | 1000001 | kit-r\xe2\x80\xae9 | HACK-009 | reject | HACK-0\x0709 | caf\xc3\xa9 r\xc3\xa9sum\xc3\xa9 \xe2\x81\xa6isolated\xe2\x81\xa9 \x1b]8;;x\x07link\n")
    script = r'''
set -u
say() { printf '%s\n' "$*"; }
die() { printf 'ERROR: %s\n' "$*" >&2; exit 2; }
one_line() { printf '%s' "$1"; }
task_field() { :; }
UAK_BIN=$1/.uak/bin
. "$1/.uak/bin/lib/memory.sh"
TX=$2/tx TXROOT=$2 BACKLOG=$2/TASKS.md NOW=1000100 AGENT=judge ID=
UAK_CLEAN_AWK='BEGIN { print "planted awk ran" }'; export UAK_CLEAN_AWK
mem_similar "café résumé naïve" 5 ""; echo "rc=$?"
'''
    outs = {}
    for loc in ("C", utf8_locale()):
        env = {**os.environ, "LC_ALL": loc, "LANG": loc}
        env.pop("UAK_NOW", None)
        r = subprocess.run([bash, "-c", script, "sh", str(package), str(scratch)], capture_output=True, env=env, timeout=60)
        outs[loc] = r.stdout
        expect(r.stdout.rstrip().endswith(b"rc=0"), "mem_similar under %s: %r %r" % (loc, r.stdout[-300:], r.stderr[-300:]))
        expect(b"planted awk ran" not in r.stdout, "a UAK_CLEAN_AWK from the environment is never run: %r" % r.stdout[:300])
        left = raw_left(r.stdout + r.stderr)
        expect(not left, "mem_similar under %s printed raw: %s\n%r" % (loc, left, r.stdout[-800:]))
        text = r.stdout.decode()
        expect(EVIL_SHOWN[:60] in text and "jud?ge" in text, "the lesson, cleaned, under %s: %r" % (loc, text))
        expect("kit-r?9" in text and "HACK-0?09" in text and "?isolated?" in text and "?]8;;x?link" in text, "the reject, cleaned, under %s: %r" % (loc, text))
        expect(re.search(r"\[[^\]]*café[^\]]*\]", text) and "résumé" in text, "the words beyond ASCII matched under %s: %r" % (loc, text))
    a, b = list(outs.values())
    expect(a == b, "the same output in both locales:\n%r\n%r" % (a, b))
    return "lesson and reject shown cleaned, accented words matched, the same under LC_ALL=C and %s" % utf8_locale()


def lint_tree(package, scratch, plant_in=None, patch=""):
    """A copy of the tree the lint reads (kit/.uak/bin and tests, install.sh, scripts/kit_lint.py), with `plant_in` = (file, text
    inserted after the line that matches `after`) applied; the findings of check_portability."""
    root = Path(scratch) / ("tree-%d" % len(list(Path(scratch).glob("tree-*"))))
    shutil.copytree(package / ".uak/bin", root / "kit/.uak/bin", ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    shutil.copytree(package / ".uak/tests", root / "kit/.uak/tests", ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))  # read at import
    (root / "scripts").mkdir(parents=True)
    shutil.copy2(REPO / "scripts/kit_lint.py", root / "scripts/kit_lint.py")
    shutil.copy2(REPO / "install.sh", root / "install.sh")
    for rel, after, text in plant_in or []:
        p = root / "kit/.uak/bin" / rel
        src = p.read_text(encoding="utf-8") if p.exists() else ""
        if after is None:
            src = src + text
        else:
            i = src.index(after) + len(after)
            i = src.index("\n", i) + 1
            src = src[:i] + text + src[i:]
        p.write_text(src, encoding="utf-8")
    code = ("import sys; sys.path.insert(0, sys.argv[1]); import kit_lint\n" + patch +
            "f = []; kit_lint.check_portability(f); print('\\n'.join(x for x in f if ' clean-copy ' in x))")
    # The lint runs `bash -n` by name: the bash this test uses comes first (on Windows, Git's, never WSL's).
    env = {**os.environ, "PATH": os.path.dirname(resolve_binary("bash")) + os.pathsep + os.environ.get("PATH", "")}
    r = subprocess.run([sys.executable, "-c", code, (root / "scripts").as_posix()], capture_output=True, text=True, timeout=300, env=env)
    expect(r.returncode == 0, "the lint ran: " + r.stderr[-800:])
    return [l for l in r.stdout.splitlines() if l.strip()]


def the_lint_finds_a_new_copy(package, bash, scratch):
    if not (REPO / "scripts/kit_lint.py").is_file():
        return "SKIP: no scripts/kit_lint.py next to this package (an installed project)"
    plants = [
        ("an index(BYTES, decoder", "lib/status.sh", "    CP = index(BYTES, substr(s, i, 1)); if (CP < 128) return 1\n"),
        ("a C1 test by bounds", "lib/status.sh", "    if (b >= 128 && b <= 159) t = \"?\"\n"),
        ("a C1 test written > 127 and < 160", "lib/status.sh", "    if (c > 127 && c < 160) t = \"?\"\n"),
        ("an octal C1 class", "lib/status.sh", "  x=$(printf '%s' \"$1\" | LC_ALL=C tr '\\200-\\237' '?')\n"),
        ("a copy back in mem_select", "lib/memory.sh", "    function u8(s, i) { CP = index(BYTES, substr(s, i, 1)) }\n"),
    ]
    shown = []
    for what, rel, text in plants:
        anchor = {"lib/status.sh": "\nstatus_run() {", "lib/memory.sh": "\nmem_select() {"}[rel]
        found = lint_tree(package, scratch, [(rel, anchor.strip("\n"), text)])
        expect(len(found) == 1 and rel in found[0] and "uak_clean" in found[0], "%s in %s: %r" % (what, rel, found))
        shown.append(found[0])
    # A function named in CLEAN_COPIES, in another file, is not that copy.
    found = lint_tree(package, scratch, [("lib/status.sh", None, "land_run() {\n  CP = index(BYTES, substr(s, i, 1))\n}\n")])
    expect(len(found) == 1 and "lib/status.sh" in found[0], "land_run in status.sh is a new copy: %r" % found)
    return "five planted copies found, each naming uak_clean: " + shown[0].split(" · ", 2)[-1][:140]


def the_listed_copies_pass_the_lint(package, bash, scratch):
    if not (REPO / "scripts/kit_lint.py").is_file():
        return "SKIP: no scripts/kit_lint.py next to this package (an installed project)"
    expect(lint_tree(package, scratch) == [], "the tree as it is has no unlisted copy")
    spec = importlib.util.spec_from_file_location("kit_lint_313", str(REPO / "scripts/kit_lint.py"))
    lint = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(lint)
    copies = getattr(lint, "CLEAN_COPIES", None)
    expect(isinstance(copies, dict), "CLEAN_COPIES is a table: %r" % copies)
    want = {("kit/.uak/bin/lib/review-merge.sh", "land_run"): "UAK-276", ("kit/.uak/bin/lib/trailers.sh", "clean"): "UAK-247",
            ("kit/.uak/bin/lib/core.sh", "identity"): "UAK-275"}
    for key, task in want.items():
        expect(key in copies and task in copies[key], "%s %s listed with its reason (%s): %r" % (key[0], key[1], task, copies.get(key)))
    expect(all(len(why) > 20 for why in copies.values()), "each copy has its reason: %r" % copies)
    # The copies of UAK-276, UAK-247 and UAK-275 (still on their branches) pass where the list puts them.
    planted = lint_tree(package, scratch, [
        ("lib/review-merge.sh", None, "land_run() {\n  land_clean() {\n    awk 'function u8(s, i) { CP = index(BYTES, substr(s, i, 1)); if (c >= 128 && c <= 159) return 0 }'\n  }\n}\n"),
        ("lib/core.sh", "\nidentity() {".strip("\n"), "  x=$(printf '%s' \"$AGENT\" | LC_ALL=C tr '\\200-\\237' '?')\n"),
        ("lib/trailers.sh", "\nfunction clean(".strip("\n"), "  b = index(BYTES, substr(s, i, 1)); if (b >= 128 && b <= 159) c = \"?\"\n"),
    ])
    expect(planted == [], "the listed copies pass: %r" % planted)
    # Without the list, the copies the tree holds today are findings: the list is what lets them pass.
    bare = lint_tree(package, scratch, patch="kit_lint.CLEAN_COPIES = {}\n")
    expect(bare and all(not x.startswith("kit/.uak/bin/lib/untrusted.sh:") for x in bare), "with an empty list the copies of today are found, untrusted.sh never: %r" % bare)
    return "the tree passes; land_run, trailers.sh clean and core.sh identity pass where listed; %d finding(s) with an empty list" % len(bare)


TESTS = [both_cleaners_agree_on_the_byte_table, a_cut_never_splits_a_character, a_failing_awk_is_never_empty_text, a_planted_lesson_reaches_no_terminal_raw,
         mem_similar_filters_under_lc_all_c, the_lint_finds_a_new_copy, the_listed_copies_pass_the_lint]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    ap.add_argument("--case", action="append")
    a = ap.parse_args()
    bash = resolve_binary("bash")
    failed = 0
    tests = [t for t in TESTS if not a.case or t.__name__ in a.case]
    with tempfile.TemporaryDirectory(prefix="uak untrusted é ") as tmp:
        for t in tests:
            sub = Path(tempfile.mkdtemp(dir=tmp))
            started = time.monotonic()
            try:
                print("PASS %s (%s, %.1fs)" % (t.__name__, t(a.package.resolve(), bash, sub), time.monotonic() - started))
            except Exception as exc:  # noqa: BLE001
                failed += 1
                print("FAIL %s (%s)" % (t.__name__, str(exc)[:4000]))
            sys.stdout.flush()
    print("UNTRUSTED_CLEAN_RESULT %s passed=%d failed=%d" % ("PASS" if not failed else "FAIL", len(tests) - failed, failed))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
