#!/usr/bin/env python3
"""UAK-241: a region name (and a row or entry KEY) holds no character that cannot be seen. Since UAK-234 every byte beyond
ASCII counted as a letter, so `x.py#new:a<U+200B>b` and `x.py#new:ab` were two reserves that look the same on the screen.

  an_invisible_character_is_refused     U+200B, U+200C, U+200D, U+2060, U+FEFF, U+00A0, the other blanks of Python's
                                        isspace(), controls, bidi marks and bytes that are not UTF-8 are refused with the
                                        entry, the code point (or the byte) and where it is; names beyond ASCII that can be
                                        seen are still regions; the same answers in the caller's locale and under LC_ALL=C
  a_name_of_combining_marks_is_refused  a name, or a part after a dot, that starts with a combining mark of the common blocks
                                        is refused; `n` + U+0303 inside a name is accepted and is not `ñ` (bytes decide)
  both_forms_of_a_name_are_said         a plan that holds `ñ` and `n` + U+0303 in one name of one file: `uak plan --check`
                                        says so in one line, a note and not a refusal; other files and other names say nothing
  metrics_reads_names_as_the_claim_does reserve() of metrics.py accepts and refuses what normalize_paths does, and reads the
                                        same lines (under LC_ALL=C), for the table of this file and of test_region_names.py
  a_part_left_out_is_listed             `plan --check` offers an entry without the one row the kit refuses (a KEY with
                                        U+200B) and its JSON lists that row under `refused`, with the code point
  a_capital_beyond_the_fold_list_reads_as_the_gate_does
                                        in a UTF-8 locale (`locale -a`), `Ärbol.py#g` and `Ú.py` read as awk's tolower and
                                        the fold list say on the awk at hand (gawk folds Ä there, mawk does not) and the gate holds both

Real Git and real `uak` on local bare remotes (helpers of test_region_claims and test_plan_check). Standard library only.
Run: python3 kit/.uak/tests/test_region_name_bytes.py [--case NAME] [--package DIR]."""
import argparse
import importlib
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_hack import Runner, expect, resolve_binary  # noqa: E402
import test_region_claims as rc  # noqa: E402
import test_region_names as rn  # noqa: E402
import test_plan_check as pc  # noqa: E402
from test_coordination import config  # noqa: E402

# (Paths, the words its refusal holds): every one is a single entry, refused whole
REFUSED = [
    ("x.py#new:a​b", ["U+200B", "character 2"]),
    ("u.py#a‌b", ["U+200C", "character 2"]),
    ("u.py#a‍b", ["U+200D", "character 2"]),
    ("u.py#ab⁠", ["U+2060", "character 3"]),
    ("u.py#﻿ab", ["U+FEFF", "character 1"]),
    ("u.py#a b", ["U+00A0", "character 2"]),
    ("u.py#new:a b", ["U+2003", "character 2"]),
    ("u.py#a　b", ["U+3000", "character 2"]),
    ("u.py#a\u0085b", ["U+0085", "character 2"]),
    ("u.py#Árbol.m ", ["U+2028", "character 8"]),
    ("u.py#a‮b", ["U+202E", "character 2"]),
    ("u.py#a�b", ["U+FFFD", "character 2"]),
    ("t.md#row:a​b", ["U+200B", "character 2"]),
    ("u.py#LISTA:item:a​b", ["U+200B", "character 2"]),
    (b"u.py#a\xffb", ["0xFF", "byte 2"]),
    (b"u.py#new:ab\xc3x", ["0xC3", "byte 3"]),   # a lead byte with no continuation (not at the line's end: bash's read takes the newline into it)
    (b"u.py#a\xed\xa0\x80", ["0xED", "byte 2"]),
    (b"u.py#a\xc0\xafb", ["0xC0", "byte 2"]),
]
# (Paths, the lines normalize_paths prints, "path>spec")
HELD = [
    ("x.py#new:ab", ["x.py>new:ab"]),
    ("u.py#ñandú", ["u.py>ñandú"]),
    ("u.py#new:función", ["u.py>new:función"]),
    ("t.md#row:Ñandú", ["t.md>row:Ñandú"]),
    ("u.py#Árbol.m", ["u.py>Árbol.m"]),
    ("u.py#日本", ["u.py>日本"]),
    ("u.py#LISTA:item:ñu", ["u.py>LISTA:item:ñu"]),
]
MARKS_REFUSED = [
    ("u.py#̃", ["U+0303", "character 1"]),
    ("u.py#́abc", ["U+0301", "character 1"]),
    ("u.py#Árbol.́m", ["U+0301", "character 7"]),
    ("u.py#new:⃗x", ["U+20D7", "character 1"]),
    ("u.py#᪰a", ["U+1AB0", "character 1"]),
    ("u.py#᷀a", ["U+1DC0", "character 1"]),
    ("u.py#︠a", ["U+FE20", "character 1"]),
    ("t.md#row:̃n", ["U+0303", "character 1"]),
]
MARKS_HELD = [
    ("u.py#ñandú", ["u.py>ñandú"]),
    ("u.py#ñandú", ["u.py>ñandú"]),
    ("u.py#new:á", ["u.py>new:á"]),
    ("u.py#Árbol.ḿ", ["u.py>Árbol.ḿ"]),
]


def raw(v):
    return v if isinstance(v, bytes) else v.encode("utf-8")


def shown(v):
    """The entry as a refusal shows it: each byte that starts no UTF-8 character written \\xNN (uppercase), so the line
    is text in every locale (BSD tr and sed in a UTF-8 locale stop at such a byte: macOS cut the refusal there)."""
    return re.sub(r"\\x([0-9a-f]{2})", lambda m: "\\x" + m.group(1).upper(), raw(v).decode("utf-8", "backslashreplace"))


# test_region_claims' harness without the old reader, and overlaps only among the values from $4 on (0: none): every pair
# of 46 values was 2,116 calls of overlaps, most of this file's four minutes on Windows.
LEAN_HARNESS = r'''# $1 the engine's .uak/bin, $2 a scratch dir, $3 a corpus file (one Paths value a line), $4: the overlaps of
# every pair of values from this one on are printed (0: none).
set -o pipefail
UAK_BIN=$1; T=$2
. "$UAK_BIN/lib/core.sh" && . "$UAK_BIN/lib/backlog.sh" || exit 9
n=0
while IFS= read -r v || [ -n "$v" ]; do
  n=$((n + 1)); normalize_paths "$v" > "$T/new-$n" 2> "$T/err-$n"; printf 'NORM %s new rc=%s %s\n' "$n" "$?" "$(tr '\n\t' '|>' < "$T/new-$n")"
  printf 'ERR %s %s\n' "$n" "$(tr '\n' ' ' < "$T/err-$n")"
done < "$3"
i=$4
while [ "$i" -gt 0 ] && [ "$i" -le "$n" ]; do
  j=$4
  while [ "$j" -le "$n" ]; do
    if overlaps "$T/new-$i" "$T/new-$j"; then a=yes; else a=no; fi
    printf 'OV %s %s %s\n' "$i" "$j" "$a"
    j=$((j + 1))
  done
  i=$((i + 1))
done
'''


def norm_bytes(r, name, values, env=None, ov_from=0):
    """normalize_paths and overlaps of the engine on each value written as bytes (LEAN_HARNESS; overlaps among the values
    from ov_from on): ({i: (rc, lines)}, {i: stderr}, {(i, j): yes/no})."""
    d = r.scratch / ("bytes-" + name)
    d.mkdir(parents=True)
    corpus = d / "corpus.txt"
    corpus.write_bytes(b"".join(raw(v) + b"\n" for v in values))
    out = r.run([r.bash, rc.harness(r, "lean-harness.sh", LEAN_HARNESS).as_posix(), (r.package / ".uak/bin").as_posix(),
                 d.as_posix(), corpus.as_posix(), str(ov_from)], env=env, timeout=600)
    norm, err, ov = {}, {}, {}
    for line in out.stdout.split("\n"):   # not splitlines(): U+0085 and U+2028 of a name are no line ends here
        p = line.split(" ", 4)
        if p[0] == "NORM":
            code, _, lines = line.split(" ", 3)[3].partition(" ")
            norm[int(p[1])] = (code, sorted(x for x in lines.split("|") if x))
        elif p[0] == "ERR":
            err[int(p[1])] = line.split(" ", 2)[2] if len(line.split(" ", 2)) > 2 else ""
        elif p[0] == "OV":
            ov[(int(p[1]), int(p[2]))] = p[3]
    expect(len(norm) == len(values), "every value was read: %s" % out.stdout[-2000:])
    return norm, err, ov


def both_locales(r, name, values, ov_from=0):
    a = norm_bytes(r, name + "-env", values, ov_from=ov_from)
    b = norm_bytes(r, name + "-c", values, env={"LC_ALL": "C"}, ov_from=ov_from)
    for i in range(1, len(values) + 1):
        expect(a[0][i] == b[0][i] and a[1][i] == b[1][i], "%r: the same answer in both locales: %s %r / %s %r" % (
            values[i - 1], a[0][i], a[1][i], b[0][i], b[1][i]))
    expect(a[2] == b[2], "the same overlaps in both locales")
    return a


def refused_and_held(r, name, refused, held):
    values = [v for v, _ in refused] + [v for v, _ in held]
    norm, err, ov = both_locales(r, name, values, ov_from=len(refused) + 1)   # a refused value reads as no file
    for i, (v, words) in enumerate(refused, 1):
        expect(norm[i] == ("rc=1", []), "%r is refused and read as no file: %s" % (v, norm[i]))
        expect(("uak: %s: " % shown(v)) in err[i], "%r: the refusal names the entry: %r" % (v, err[i]))
        for w in words:
            expect(w in err[i], "%r: the refusal says %r: %r" % (v, w, err[i]))
        if isinstance(v, bytes):
            expect("�" not in err[i], "%r: the refusal is UTF-8 text, the bad byte written \\xNN: %r" % (v, err[i]))
    for k, (v, lines) in enumerate(held, len(refused) + 1):
        expect(norm[k] == ("rc=0", lines), "%r is %s, read %s (stderr %r)" % (v, lines, norm[k], err.get(k)))
        expect(err[k].strip() == "", "%r is read in silence: %r" % (v, err[k]))
    return norm, err, ov


def an_invisible_character_is_refused(r):
    refused_and_held(r, "invisible", REFUSED, HELD)
    return "%d names refused with the code point or the byte and its place, %d held, in two locales" % (len(REFUSED), len(HELD))


def a_name_of_combining_marks_is_refused(r):
    norm, _, ov = refused_and_held(r, "marks", MARKS_REFUSED, MARKS_HELD)
    a, b = len(MARKS_REFUSED) + 1, len(MARKS_REFUSED) + 2
    expect(ov[(a, b)] == "no", "n + U+0303 and the composed ñ are two names: %s" % ov[(a, b)])
    return "%d names that start with a mark refused, %d names with a mark inside held" % (len(MARKS_REFUSED), len(MARKS_HELD))


NOTE_U_PY = "def ok():\n    return 1\n"


def both_forms_of_a_name_are_said(r):
    f = r.fixture("bytes-forms", count=1)
    config(f, Plan_Channel="claims")
    pc.add_base(r, f, {"u.py": NOTE_U_PY, "v.py": NOTE_U_PY})
    composed, decomposed = "ñandú", "ñandú"
    plan = pc.plan_file(f, pc.timed("HACK-010", "u.py#new:" + composed), pc.timed("HACK-011", "u.py#new:" + decomposed),
                        pc.timed("HACK-012", "v.py#new:" + decomposed), pc.timed("HACK-013", "v.py#new:otro"))
    out = pc.run_check(f, plan)
    text = out.stdout + out.stderr
    notes = [l for l in text.splitlines() if "two forms" in l]
    expect(out.returncode == 0 and "OK plan --check | 4 tasks would be published" in out.stdout, "a note, not a refusal: %s %s" % (out.returncode, text[-3000:]))
    expect(len(notes) == 1, "one line for the one pair: %s" % text[-3000:])
    n = notes[0]
    for w in ("HACK-010", "HACK-011", "u.py#new:" + composed, "u.py#new:" + decomposed, "U+00F1", "U+006E U+0303"):
        expect(w in n, "the note says %r: %s" % (w, n))
    expect("HACK-012" not in n and "HACK-013" not in n, "another file, another name: not in the note: %s" % n)
    quiet = pc.run_check(f, pc.plan_file(f, pc.timed("HACK-020", "u.py#new:" + composed), pc.timed("HACK-021", "v.py#new:" + decomposed)))
    expect(quiet.returncode == 0 and "two forms" not in quiet.stdout + quiet.stderr, "two files: no note: %s" % (quiet.stdout + quiet.stderr)[-2000:])
    return n


def metrics_module(r):
    lib = str(r.package / ".uak/bin/lib")
    if lib not in sys.path:
        sys.path.insert(0, lib)
    return importlib.import_module("metrics")


def metrics_reads_names_as_the_claim_does(r):
    table = [v for v, _ in REFUSED + HELD + MARKS_REFUSED + MARKS_HELD] + [row[0] for row in rn.TABLE]
    # Under LC_ALL=C, where every awk reads bytes as reserve() does: in a UTF-8 locale gawk also folds a capital beyond
    # the fold list in a path (Ärbol.py), which reserve() leaves, as on main (a_capital_beyond_the_fold_list_... reads that).
    norm, err, _ = norm_bytes(r, "metrics", table, env={"LC_ALL": "C"})
    m = metrics_module(r)
    for i, v in enumerate(table, 1):
        code, lines = norm[i]
        reads = [raw(v).decode("utf-8", "surrogateescape")]
        if isinstance(v, bytes):
            reads.append(v.decode("utf-8", "replace"))   # dash.py reads the board with errors="replace"
        for s in reads:
            got = sorted("%s>%s" % (p, sp) if sp else p for p, sp in m.reserve(s))
            if code == "rc=1":
                expect(got == [], "%r: the claim refuses it (%r), reserve() reads %s" % (s, err[i], got))
            else:
                expect(got == lines, "%r: the claim reads %s, reserve() reads %s" % (s, lines, got))
    return "%d values, the same answer from both readers" % len(table)


T_MD = "# t\n\n| Key | What |\n|---|---|\n| ok | o |\n| a​b | x |\n| zz | z |\n"


def a_part_left_out_is_listed(r):
    f = r.fixture("bytes-partial", count=1)
    config(f, Plan_Channel="claims")
    pc.add_base(r, f, {"t.md": T_MD})
    plan = pc.plan_file(f, pc.timed("HACK-030", "t.md", acceptance="`ok` and `a​b` change"),
                        pc.timed("HACK-031", "t.md", acceptance="`zz` changes"))
    out, data = pc.check_with_json(f, plan)
    got = pc.fixes(out)
    mine = [l for l in got if l.startswith("FIX HACK-030:")]
    expect(mine and mine[0].startswith("FIX HACK-030: in its Paths write `t.md#row:ok` instead of"), "HACK-030 gets the row it can hold: %s" % got)
    expect("cannot be written in Paths" in mine[0] and "U+200B" in mine[0], "and is told which row is left out and why: %s" % mine)
    js = {x["task"]: x for x in data["fixes"]}
    x = js.get("HACK-030", {})
    expect(x.get("with") == "t.md#row:ok", "json: the entry offered: %s" % x)
    gone = x.get("refused") or []
    expect(len(gone) == 1 and "a​b" in gone[0]["region"] and gone[0]["kind"] == "write" and "U+200B" in gone[0]["why"],
           "json: the row left out, with the code point: %s" % gone)
    expect(js.get("HACK-031", {}).get("with") == "t.md#row:zz" and not js["HACK-031"].get("refused"), "json HACK-031: %s" % js.get("HACK-031"))
    return mine[0]


def utf8_locale(r):
    """A UTF-8 locale this machine has (`locale -a`), C.UTF-8 or en_US first; None when it lists none."""
    out = r.run([r.bash, "-c", "locale -a 2>/dev/null"], allowed=None)
    found = [l.strip() for l in out.stdout.splitlines() if l.strip().lower().replace("-", "").endswith(".utf8")]
    for want in ("c.utf8", "en_us.utf8"):
        for l in found:
            if l.lower().replace("-", "") == want:
                return l
    return found[0] if found else None


def a_capital_beyond_the_fold_list_reads_as_the_gate_does(r):
    """normalize_paths reads a path in the caller's locale, as the gate's fold of a changed file's name does: gawk folds
    Ä there (a capital the kit's list does not hold), mawk and BSD awk leave it; both readers must say the same."""
    loc = utf8_locale(r)
    env = {"LC_ALL": loc} if loc else {}
    # Every awk here reads /dev/null and is bounded: BSD awk warns that -W is unknown and runs `version` as its program,
    # which reads its input (macOS hung here 240 s); -version and --version are how it names itself.
    try:
        which = r.run([r.bash, "-c", "{ awk --version; awk -W version; awk -version; } </dev/null 2>/dev/null | sed -n '/[0-9]/{p;q;}'"],
                      env=env, allowed=None, timeout=20).stdout.strip()
    except subprocess.TimeoutExpired:
        which = ""
    which = which or "an awk that names no version"
    # What this awk's tolower makes of each path after the fold list (Ú is in it, Ä is not): asserted as this awk says,
    # never as a fixed spelling (BSD awk's tolower in a UTF-8 locale may read a byte as a Latin-1 capital).
    folds, fu = (r.run([r.bash, "-c", "printf '%s\\n' 'Ärbol.py' 'ú.py' | awk '{ print tolower($0) }'"], env=env,
                       timeout=20).stdout.split("\n") + ["", ""])[:2]
    values = ["Ú.py", "Ärbol.py", "Ú.py#f", "Ärbol.py#g", "src/a.py,Ärbol.py#g"]
    # normalize_paths called straight, its output read here: the harness's tr would stop at a byte that is not UTF-8 in
    # this locale on macOS, if this awk's tolower made one.
    norm, err = {}, {}
    for i, v in enumerate(values, 1):
        out = r.run([r.bash, "-c", 'UAK_BIN=$1; . "$1/lib/core.sh" && . "$1/lib/backlog.sh" && normalize_paths "$2"', "_",
                     (r.package / ".uak/bin").as_posix(), v], env=env, allowed=None, timeout=60)
        norm[i] = ("rc=%d" % out.returncode, sorted(l.replace("\t", ">") for l in out.stdout.split("\n") if l))
        err[i] = out.stderr
    want = {1: [fu], 2: [folds], 3: [fu + ">f"], 4: [folds + ">g"], 5: [folds + ">g", "src/a.py"]}
    where = "%s in %s" % (which, loc or "the caller's locale (no UTF-8 locale listed)")
    for i, lines in want.items():
        expect(norm[i] == ("rc=0", sorted(lines)), "%s: %r is %s as awk's tolower says, read %s (stderr %r)" % (where, values[i - 1], lines, norm[i], err.get(i)))
    saved = dict(r.env)
    r.env.update(env)
    try:
        verdict = rc.gate_case(r, "bytes-fold", "Ärbol.py#g,Ú.py", {"Ärbol.py": NU_PY.replace("return 2", "return 20"), "Ú.py": "y = 2\n"},
                               base_extra={"Ärbol.py": NU_PY, "Ú.py": "y = 1\n"})
    finally:
        r.env.clear()
        r.env.update(saved)
    expect(verdict == "VERDICT OK", "%s: the gate holds Ärbol.py#g and Ú.py as the claim reads them: %s" % (where, verdict))
    return "%s: Ärbol.py reads %s, Ú.py reads %s, the gate agrees" % (where, folds, fu)


NU_PY = "def f():\n    return 1\n\n\ndef g():\n    return 2\n"

TESTS = [an_invisible_character_is_refused, a_name_of_combining_marks_is_refused, both_forms_of_a_name_are_said,
         metrics_reads_names_as_the_claim_does, a_part_left_out_is_listed, a_capital_beyond_the_fold_list_reads_as_the_gate_does]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--case")
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    args = parser.parse_args()
    tests = [t for t in TESTS if not args.case or t.__name__ == args.case]
    tmp = tempfile.mkdtemp(prefix="uak-region-bytes-")
    results = []
    try:
        r = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        for test in tests:
            started = time.monotonic()
            try:
                results.append((test.__name__, True, "%s, %.1fs" % (test(r), time.monotonic() - started)))
            except Exception as exc:  # noqa: BLE001
                results.append((test.__name__, False, str(exc)[:3000]))
    finally:
        rc.rmtree(tmp)
    for name, ok, info in results:
        print(("PASS " if ok else "FAIL ") + name + " (" + info + ")")
    passed = sum(1 for _, ok, _ in results if ok)
    print("REGION_NAME_BYTES_RESULT %s passed=%d failed=%d" % ("PASS" if passed == len(results) else "FAIL", passed, len(results) - passed))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
