#!/usr/bin/env python3
"""UAK-276, the generated table of `uak land`'s secret scan. It was a case of test_land.py; alone since UAK-385, so that each
file fits the 300 s a file may take to be run again after a failure on macOS.

  a_key_split_by_anything_but_ascii_is_refused   round 5, the generated table: every kind secret_like names, split at
                                                 its start, middle and end by every separator of a generated sample of
                                                 code points, C0, C1, DEL and bytes that are not UTF-8, and by two
                                                 separators: the joined text is the unsplit key (land_clean, in blocks);
                                                 a sample through land_run --args one by one: refused

The cleaner is driven alone (clean_rows of test_land.py): no repository, no forge. It is awk and bash work, so it runs on Linux
and macOS; Windows never ran this case, and runs a row of each of its classes in test_land.py
(the_cleaner_is_byte_exact_and_counts_characters). --case NAME runs it there too.
Standard library only. Run: python3 kit/.uak/tests/test_land_table.py [--case NAME] [--package KIT]."""
import argparse
import os
import random
import sys
import tempfile
import time
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_land as tl  # noqa: E402
import test_merge_train as tmt  # noqa: E402
from test_hack import Failure, expect  # noqa: E402
from test_land import clean_rows  # noqa: E402
from test_region_claims import rmtree  # noqa: E402

WINDOWS = os.name == "nt"


# ---------------------------------------------------------------------------------- round 5: the joined text by bytes
def key_kinds():
    """One key of every kind secret_like (core.sh) names, built from pieces (never one literal): (kind it prints, key)."""
    a = "a1B2c3D4e5F6g7H8i9J0"
    return [("a private key", "-----BEGIN " + "RSA PRIVATE" + " KEY-----"),
            ("an API key", "sk-" + "proj-" + a + "kLmN"), ("an API key", "sk-" + "svcacct-" + a),
            ("an API key", "sk-" + "ant-" + "api03-" + a), ("an API key", "sk-" + a + "Zz"),
            ("an API key", "sk-" + "live-" + a), ("an API key", "sk-" + "or-v1-" + a), ("an API key", "sk-" + "lf-" + a),
            ("an API key", "sk-" + "4f6c2a1e-9b3d-4c7a-8e2f-1a2b3c4d5e6f"), ("an API key", "sk" + "_live_" + a),
            ("an API key", "rk" + "_test_" + a), ("an API key", "sk-" + "a1b2c3d4-e5f6a7b8-c9d0e1"),
            ("a GitHub token", "gh" + "p_" + a + "abcdefghijklmnop"), ("a GitHub token", "github" + "_pat_" + a + "_xyz"),
            ("an AWS key", "AK" + "IA" + "Z7Q2X9K4M1P8R3T6"), ("an AWS key", "AS" + "IA" + "Q2X9K4M1P8R3T6Z7"),
            ("a Google key", "AI" + "za" + "Sy" + a + "abcdefghijklm"), ("a Slack token", "xo" + "xb-" + "1234567890-" + "abcdefghijkl"),
            ("a token", "np" + "m_" + a + "abcdefghijklmnop"), ("a token", "h" + "f_" + a + "abcdefghijklmn"),
            ("a JWT", "ey" + "JhbGciOiJIUzI1" + "." + "ey" + "JzdWIiOiIxMjM0" + "." + "SflKxwRJSMeKKF2QT4fw"),
            ("a database URL with a password", "postgres" + "://admin:" + "s3cr3tPa55" + "@db.example.com/app"),
            ("a database URL with a password", "mongodb+srv" + "://app:" + "Zx9" + "Qw8" + "@cluster0.example.net/x")]


# What a separator is made of: anything with no printable ASCII byte. Representatives of each class, for the rows that
# run through land_run --args one by one (the generated sample below runs through land_clean in blocks).
SEP_CLASSES = ["​", " ", "́", "⁥", "￰", "\U000e0080", "\U000e01f0", "\U0001bca1", " ", " ",
               "　", " ", "中", "\U0001f600", "\t", "\x01", "\x7f", b"\x9b", b"\xff", b"\xc0\x80", b"\xed\xa0\x80"]


def as_bytes(x):
    return x if isinstance(x, bytes) else x.encode("utf-8")


def generated_separators():
    """Every code point of U+0080-U+00FF, U+0300-U+036F, U+2000-U+206F, U+FE00-U+FE0F, U+FFF0-U+FFFF, U+1BCA0-U+1BCA3;
    U+2800, U+3000, U+FEFF; U+E0000-U+E0FFF every 16; the first, the last and one random code point of each Unicode
    general category this Python knows (surrogates are not UTF-8: see the invalid bytes); 500 random code points of the 17
    planes (seed 276); every C0 byte but NUL (argv and a shell variable cannot hold it), DEL, every C1 byte alone; invalid
    and overlong UTF-8. Each as bytes."""
    rnd = random.Random(276)
    cps = set(range(0x80, 0x100)) | set(range(0x300, 0x370)) | set(range(0x2000, 0x2070)) | set(range(0xFE00, 0xFE10))
    cps |= set(range(0xFFF0, 0x10000)) | set(range(0x1BCA0, 0x1BCA4)) | {0x2800, 0x3000, 0xFEFF} | set(range(0xE0000, 0xE1000, 16))
    by_cat = {}
    for cp in range(0x80, 0x110000):
        if not 0xD800 <= cp <= 0xDFFF:
            by_cat.setdefault(unicodedata.category(chr(cp)), []).append(cp)
    for cat in sorted(by_cat):
        cps |= {by_cat[cat][0], by_cat[cat][-1], rnd.choice(by_cat[cat])}
    chosen = set()
    while len(chosen) < 500:
        cp = rnd.randrange(17) * 0x10000 + rnd.randrange(0x10000)
        if cp >= 0x80 and not 0xD800 <= cp <= 0xDFFF:
            chosen.add(cp)
    seps = [chr(cp).encode("utf-8") for cp in sorted(cps | chosen)]
    seps += [bytes([b]) for b in range(1, 0x20)] + [b"\x7f"] + [bytes([b]) for b in range(0x80, 0xA0)]
    seps += [b"\xc0\x80", b"\xc1\xbf", b"\xe0\x80\x80", b"\xe0\x9f\xbf", b"\xf0\x80\x80\x80", b"\xf0\x8f\xbf\xbf", b"\xed\xa0\x80",
             b"\xed\xbf\xbf", b"\xf4\x90\x80\x80", b"\xf5", b"\xf8\x88\x80\x80\x80", b"\xfc\x84\x80\x80\x80\x80", b"\xfe", b"\xff",
             b"\xc3", b"\xe2\x82", b"\xf0\x9f\x98"]
    return seps, sorted(by_cat)


def split_key(key, cuts):
    """KEY (bytes) with each separator of CUTS ((position, separator), ...) put before that byte."""
    out, last = b"", 0
    for pos, sep in sorted(cuts, key=lambda c: c[0]):
        out += key[last:pos] + sep
        last = pos
    return out + key[last:]


def positions(key):
    return (1, len(key) // 2, len(key) - 1)


def a_key_split_by_anything_but_ascii_is_refused(r):
    """Round 4: the scan joined a split key by deleting a LIST of hidden characters, and a key split by one the list
    lacked (U+2065, U+FFF0, U+E0080, U+1BCA1) landed. The joined text keeps what a key can hold (printable ASCII bytes).
    The generated table: every kind secret_like names x a split at its start, middle and end x every separator of
    generated_separators(), and two different separators in one key. (1) Through land_clean, the cleaner land_scan
    calls (in blocks of 60 rows, each joined to the next by "~", a byte no key here holds): the joined text of every row is the unsplit text, byte for byte. (2)
    Through land_run --args (the reason's own scan entry, one row a run): every kind whole and split by a representative
    of each class (also with a character that is not ASCII glued before it, which the joins' lines give a boundary),
    two separators, 60 rows drawn from the whole sample, and the rows that only the raw or only the cleaned text holds:
    each refused with its kind, nothing printed of the value, before anything is read from the forge."""
    kinds = key_kinds()
    seps, cats = generated_separators()
    rnd = random.Random(2760)
    rows, whole = [], []
    for kind, key in kinds:
        k = key.encode("ascii")
        for pos in positions(k):
            for sep in seps:
                rows.append(split_key(k, [(pos, sep)]))
                whole.append(k)
        for _ in range(40):
            rows.append(split_key(k, [(len(k) // 3, rnd.choice(seps)), (2 * len(k) // 3, rnd.choice(seps))]))
            whole.append(k)
    t0 = time.monotonic()
    blocks = [(rows[i:i + 60], whole[i:i + 60]) for i in range(0, len(rows), 60)]
    got = clean_rows(r, "clean", [b"~".join(b[0]) for b in blocks])
    wrong = []
    for (rs, ws), g in zip(blocks, got):
        if g[2] != b"~".join(ws):
            parts = g[2].split(b"~")
            wrong += [(rs[i], parts[i] if i < len(parts) else None) for i in range(len(rs)) if i >= len(parts) or parts[i] != ws[i]]
    expect(not wrong, "%d of %d rows do not join into the unsplit key (row, joined): %r" % (len(wrong), len(rows), wrong[:6]))
    joined_s = time.monotonic() - t0
    # (2) One by one, through the reason's scan.
    direct, label = [], []
    for ki, (kind, key) in enumerate(kinds):
        k = key.encode("ascii")
        for ci, (pre, post) in enumerate(((b"key ", b" ok"), ("año→".encode("utf-8"), "…".encode("utf-8")))):
            direct.append((kind, key, pre + k + post))
            for pi, pos in enumerate(positions(k)):
                sep = as_bytes(SEP_CLASSES[(ki * 6 + pi * 2 + ci) % len(SEP_CLASSES)])
                direct.append((kind, key, pre + split_key(k, [(pos, sep)]) + post))
        direct.append((kind, key, b"key " + split_key(k, [(len(k) // 3, as_bytes(SEP_CLASSES[ki % len(SEP_CLASSES)])),
                                                          (2 * len(k) // 3, as_bytes(SEP_CLASSES[(ki + 7) % len(SEP_CLASSES)]))]) + b" ok"))
    aws = kinds[14][1].encode("ascii")
    for sep in SEP_CLASSES:
        direct.append(("an AWS key", kinds[14][1], b"key " + split_key(aws, [(6, as_bytes(sep))]) + b" ok"))
    for _ in range(60):
        kind, key = rnd.choice(kinds)
        k = key.encode("ascii")
        direct.append((kind, key, b"key " + split_key(k, [(rnd.choice(positions(k)), rnd.choice(seps))]) + b" ok"))
    # Only the raw text holds this one whole (a password of Cyrillic letters around a tab: the cleaned text has a space
    # there, the joined text no password); only the cleaned text this one (the space of a private key header is a tab).
    raw_only = ("postgres" + "://admin:" + "пароль\tсекрет" + "@db.example.com/app").encode("utf-8")
    clean_only = ("-----BEGIN" + "\tRSA PRIVATE" + " KEY-----").encode("ascii")
    direct += [("a database URL with a password", "пароль", raw_only), ("a private key", "PRIVATE KEY-----", clean_only)]
    t1 = time.monotonic()
    got = clean_rows(r, "reason", [d[2] for d in direct])
    bad = [(direct[i][2], g) for i, g in enumerate(got)
           if not (g[0] == b"3" and direct[i][0].encode() in g[1] and b"secret" in g[1] and b"Nothing was merged" in g[1]
                   and direct[i][1][len(direct[i][1]) // 2:].encode("utf-8") not in g[1])]
    expect(not bad, "%d of %d reasons with a split key were not refused, naming the kind and not the value (row, got): %r"
           % (len(bad), len(direct), bad[:6]))
    return ("%d rows (%d kinds x 3 places x %d separators, %d general categories sampled, + %d with two separators) join "
            "into the unsplit key (%.0f s); %d refused one by one through land_run --args (%.0f s)"
            % (len(rows), len(kinds), len(seps), len(cats), 40 * len(kinds), joined_s, len(direct), time.monotonic() - t1))


CASES = [a_key_split_by_anything_but_ascii_is_refused]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--case", action="append")
    parser.add_argument("--package", type=Path, default=tl.PACKAGE)
    args = parser.parse_args()
    tl.PACKAGE = tmt.PACKAGE = args.package.resolve()
    failed = skipped = 0
    for case in CASES:
        if args.case and case.__name__ not in args.case:
            continue
        if WINDOWS and not args.case:
            skipped += 1
            continue
        scratch = Path(tempfile.mkdtemp(prefix="uak-land-table-"))
        t0 = time.monotonic()
        try:
            said = case(tl.runner(scratch))
            print("PASS %s (%.0fs): %s" % (case.__name__, time.monotonic() - t0, said), flush=True)
        except Failure as e:
            failed += 1
            print("FAIL %s (%.0fs): %s" % (case.__name__, time.monotonic() - t0, str(e)[:6000]), flush=True)
        finally:
            rmtree(scratch)
    print("LAND_TABLE_RESULT %s failed=%d skipped=%d%s" % ("PASS" if failed == 0 else "FAIL", failed, skipped,
                                                          " (the table runs on Linux and macOS, as before UAK-385)" if skipped else ""))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
