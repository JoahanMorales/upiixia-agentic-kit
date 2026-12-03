#!/usr/bin/env python3
"""UAK-234: a region name is whatever the language of the file allows as a name (Python and JavaScript allow letters
beyond ASCII), compared byte for byte and never folded; the fold of capitals is for paths only (file systems that ignore
case); a name the kit cannot hold is refused with the name and the reason, never read as part of a file name.

  an_accented_region_is_a_region        `u.py#ñandú` is the region ñandú of u.py (normalize_paths, overlaps, regions.py plan),
                                        never a file named `u.py#ñandú`; a JS name with a letter beyond ASCII too
  a_capital_accent_is_not_folded        `#Ámbito` stays Ámbito, so it is not `#ámbito`; a path that differs only by case
                                        still meets (Ú.py and ú.py, U.PY and u.py); a file with a capital accent written
                                        exactly is found in the base
  a_name_that_cannot_be_held_is_refused a block name beyond ASCII, a list NAME beyond ASCII, a space, a parenthesis, an
                                        empty part: refused with the name and the reason (the plan's problem line too),
                                        never a file; `notes#1.txt`, `d#r/x.py` and `\\#` are still files
  every_reader_agrees_on_the_names      one table of names through the plan, the claim, `uak plan --check`, the hand-in
                                        (`uak done`) and the gate's scope check: the same answer from each

Real Git and real `uak` on local bare remotes (helpers of test_region_claims). Standard library only.
Run: python3 kit/.uak/tests/test_region_names.py [--case NAME]."""
import argparse
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_hack import Failure, Runner, expect, resolve_binary  # noqa: E402
import test_region_claims as rc  # noqa: E402

U_PY = ('def ñandú():\n    return 1\n\n\ndef ok():\n    return 2\n\n\ndef Ámbito():\n    return 3\n\n\ndef ámbito():\n    return 4\n\n\n'
        'class Árbol:\n    def m(self):\n        return 5\n')
K_JS = "function función() {\n  return 1;\n}\n\nfunction otra() {\n  return 2;\n}\n"
T_MD = "# t\n\n| Key | What |\n|---|---|\n| Ünï | u |\n| ünï | u2 |\n| ok | o |\n"
NU_PY = "def f():\n    return 1\n\n\ndef g():\n    return 2\n"

_lock = threading.Lock()
_scene = {}


def norm_run(r, name, values, env=None):
    """normalize_paths and overlaps of the engine on each value (test_region_claims' harness): ({i: (rc, lines)},
    {i: stderr}, {(i, j): yes/no})."""
    d = r.scratch / ("names-" + name)
    d.mkdir(parents=True)
    corpus = d / "corpus.txt"
    corpus.write_text("".join(v + "\n" for v in values), encoding="utf-8", newline="\n")
    out = r.run([r.bash, rc.harness(r, "lib-harness.sh", rc.LIB_HARNESS).as_posix(), (r.package / ".uak/bin").as_posix(),
                 d.as_posix(), corpus.as_posix(), ""], env=env, timeout=600)
    norm, err, ov = {}, {}, {}
    for line in out.stdout.splitlines():
        p = line.split(" ", 4)
        if p[0] == "NORM":
            rest = line.split(" ", 3)[3]
            code, _, lines = rest.partition(" ")
            norm[int(p[1])] = (code, sorted(x for x in lines.split("|") if x))   # sort -u orders by the locale
        elif p[0] == "ERR":
            err[int(p[1])] = line.split(" ", 2)[2] if len(line.split(" ", 2)) > 2 else ""
        elif p[0] == "OV":
            ov[(int(p[1]), int(p[2]))] = p[3]
    expect(len(norm) == len(values), "every value was read: %s" % out.stdout[-2000:])
    return norm, err, ov


def both_locales(r, name, values):
    """The answers under the caller's locale and under LC_ALL=C must be the same (awk reads bytes in one, characters in
    the other); the first is returned."""
    a = norm_run(r, name + "-env", values)
    b = norm_run(r, name + "-c", values, env={"LC_ALL": "C"})
    for i in range(1, len(values) + 1):
        expect(a[0][i] == b[0][i], "%r: the same reading in both locales: %s / %s" % (values[i - 1], a[0][i], b[0][i]))
    expect(a[2] == b[2], "the same overlaps in both locales")
    return a


def plan_specs(r, name, files, lines):
    """regions.py plan (the publish's region check) on the lines normalize_paths printed ("path>spec")."""
    specs = [tuple(l.split(">", 1)) for l in lines]
    return rc.plan_cli(r, name, files, specs)


def an_accented_region_is_a_region(r):
    values = ["u.py#ñandú", "u.py#ok", "u.py", "u.py#ñandú", "u.py#Árbol.m", "u.py#Árbol", "u.py#new:función", "t.md#row:Ñandú",
              "web/k.js#función", "u.py#ñandú,#ok", "u.py#nandu", "n.md#new:block:one"]
    norm, err, ov = both_locales(r, "accented", values)
    want = {1: ["u.py>ñandú"], 2: ["u.py>ok"], 3: ["u.py"], 5: ["u.py>Árbol.m"], 6: ["u.py>Árbol"], 7: ["u.py>new:función"],
            8: ["t.md>row:Ñandú"], 9: ["web/k.js>función"], 10: ["u.py>ok", "u.py>ñandú"], 11: ["u.py>nandu"],
            12: ["n.md>new:block:one"]}
    for i, lines in want.items():
        expect(norm[i] == ("rc=0", lines), "%r is %s, read %s (stderr %r)" % (values[i - 1], lines, norm[i], err.get(i)))
        expect(err[i].strip() == "", "%r is read in silence: %r" % (values[i - 1], err[i]))
    expect(ov[(1, 4)] == "yes" and ov[(1, 3)] == "yes", "ñandú is held: the same region and the whole file meet it")
    expect(ov[(1, 2)] == "no" and ov[(1, 11)] == "no", "ñandú is not ok nor nandu (byte for byte)")
    expect(ov[(5, 6)] == "yes" and ov[(1, 5)] == "no", "Árbol.m is in Árbol, not in ñandú")
    code, out = plan_specs(r, "accented", {"u.py": U_PY, "web/k.js": K_JS},
                           norm[1][1] + norm[5][1] + norm[7][1] + norm[9][1] + norm[11][1])
    expect(code == 1 and "u.py#nandu: has no region nandu in the base" in out and out.count("\n") == 1,
           "the publish finds ñandú, Árbol.m, new:función and función, and only nandu is missing: %s" % out)
    res = scene(r)
    expect(res["claims"]["HACK-001"].returncode == 0, "the claim of app/u.py#ñandú: %s" % rc.both(res["claims"]["HACK-001"]))
    o = rc.both(res["again"])
    expect(res["again"].returncode == 3 and "on app/u.py#ñandú" in o, "a second claim of ñandú waits for it (the function is held): %s" % o)
    return "%d values in two locales; regions.py finds them; a held ñandú" % len(values)


def a_capital_accent_is_not_folded(r):
    values = ["u.py#Ámbito", "u.py#ámbito", "Ú.py", "ú.py", "U.PY", "u.py", "t.md#row:Ünï", "t.md#row:ünï", "App/Ámbito.py#Ámbito",
              "app/ámbito.py", "u.py#ÁMBITO.m", "u.py#new:Ámbito", "u.py#new:ámbito", "Árbol/x.py,árbol"]
    norm, err, ov = both_locales(r, "capital", values)
    want = {1: ["u.py>Ámbito"], 2: ["u.py>ámbito"], 3: ["ú.py"], 4: ["ú.py"], 5: ["u.py"], 7: ["t.md>row:Ünï"], 8: ["t.md>row:ünï"],
            9: ["app/ámbito.py>Ámbito"], 11: ["u.py>ÁMBITO.m"], 12: ["u.py>new:Ámbito"], 14: ["árbol", "árbol/x.py"]}
    for i, lines in want.items():
        expect(norm[i] == ("rc=0", lines), "%r is %s, read %s (stderr %r)" % (values[i - 1], lines, norm[i], err.get(i)))
    expect(ov[(1, 2)] == "no" and ov[(7, 8)] == "no" and ov[(12, 13)] == "no", "a region that differs only by case does not meet")
    expect(ov[(3, 4)] == "yes" and ov[(5, 6)] == "yes" and ov[(9, 10)] == "yes", "a path that differs only by case still meets")
    code, out = plan_specs(r, "capital", {"u.py": U_PY, "t.md": T_MD, "App/Ámbito.py": "def Ámbito():\n    return 1\n"},
                           norm[1][1] + norm[2][1] + norm[7][1] + norm[8][1] + norm[9][1])
    expect(code == 0 and out == "", "Ámbito, ámbito, the rows Ünï and ünï and the file App/Ámbito.py written exactly are found: %s" % out)
    m = rc.regions_module(r)
    errs = m.check_file("u.py", U_PY, U_PY.replace("return 4", "return 40"), ["Ámbito"], [], "HACK-001")
    expect(errs and "falls in region ámbito, not a region of HACK-001" in errs[0], "the holder of Ámbito does not hold ámbito: %s" % errs)
    expect(m.check_file("u.py", U_PY, U_PY.replace("return 3", "return 30"), ["Ámbito"], [], "HACK-001") == [], "it holds Ámbito")
    return "names kept as written; paths folded; regions.py finds them"


def a_name_that_cannot_be_held_is_refused(r):
    refused = [("u.py#block:ñandú", "a block name"), ("u.py#ÑANDÚ:item:a", "an entry"), ("notes#a b.txt", "a space"),
               ("u.py#ñandú()", "the character ("), ("u.py#ok.", "a dot"), ("u.py#new:a b", "a space"), ("u.py#Árbol..m", "a dot"),
               ("u.py#ñandú;rm", "the character ;"), ("n.md#new:block:ñ", "a block name")]
    files = ["notes#1.txt", "d#r/x.py", "notes\\#a b.txt", "a/b#2", "x#-y"]
    values = [v for v, _ in refused] + files
    norm, err, _ = both_locales(r, "refused", values)
    for i, (v, why) in enumerate(refused, 1):
        expect(norm[i] == ("rc=1", []), "%r is refused and read as no file: %s" % (v, norm[i]))
        expect(("uak: %s: " % v) in err[i] and why in err[i], "%r: the name and the reason (%r): %r" % (v, why, err[i]))
    expect("\\#" in err[3], "a # of a file name is written \\#: %r" % err[3])
    want = [["notes#1.txt"], ["d#r/x.py"], ["notes#a b.txt"], ["a/b#2"], ["x#-y"]]
    for k, lines in enumerate(want, len(refused) + 1):
        expect(norm[k] == ("rc=0", lines), "%r stays a file: %s" % (values[k - 1], norm[k]))
    res = scene(r)
    out = rc.both(res["check"])
    for t, v, why in (("HACK-107", "app/u.py#block:ñandú", "a block name"), ("HACK-108", "app/u.py#ñandú()", "the character (")):
        line = [l for l in out.splitlines() if l.startswith("ERROR: Invalid Paths for %s:" % t)]
        expect(line and v in line[0] and why in line[0], "the plan's problem line names %s and the reason: %s" % (v, out[-3000:]))
    o = rc.both(res["claims"]["HACK-007"])
    expect(res["claims"]["HACK-007"].returncode != 0 and "app/u.py#block:ñandú" in o and "a block name" in o,
           "the claim refuses it with the name and the reason: %s" % o)
    return "%d names refused with the reason, %d files kept" % (len(refused), len(files))


# ---------------------------------------------------------------- the table of names through every reader

# (Paths, held: True | the words of the refusal, the file a change goes in, its base text, the change inside the region)
TABLE = [
    ("app/u.py#ñandú", True, "app/u.py", U_PY, ("return 1", "return 10")),
    ("app/u.py#Ámbito", True, "app/u.py", U_PY, ("return 3", "return 30")),
    ("app/u.py#ámbito", True, "app/u.py", U_PY, ("return 4", "return 40")),
    ("app/u.py#Árbol.m", True, "app/u.py", U_PY, ("return 5", "return 50")),
    ("Ñu.py#f", True, "Ñu.py", NU_PY, ("return 1", "return 10")),
    ("Ärbol.py#g", True, "Ärbol.py", NU_PY, ("return 2", "return 20")),
    ("app/u.py#block:ñandú", "a block name", "app/u.py", U_PY, ("return 1", "return 10")),
    ("app/u.py#ñandú()", "the character (", "app/u.py", U_PY, ("return 1", "return 10")),
    ("app/n#a b.txt", "a space", "app/n#a b.txt", "x\n", ("x", "y")),
]
IDS = ["HACK-%03d" % (i + 1) for i in range(len(TABLE))]
PLAN_IDS = ["HACK-%03d" % (i + 101) for i in range(len(TABLE))]
BASE_FILES = {"app/u.py": U_PY, "Ñu.py": NU_PY, "Ärbol.py": NU_PY, "app/n#a b.txt": "x\n"}


def scene(r):
    with _lock:
        if "res" not in _scene:
            try:
                _scene["res"] = build(r)
            except Exception as exc:  # noqa: BLE001
                _scene["res"] = exc
    res = _scene["res"]
    if isinstance(res, Exception):
        raise Failure("the scene failed: %s" % str(res)[:3000])
    return res


def build(r):
    paths = dict(zip(IDS, [p for p, *_ in TABLE]))
    paths["HACK-020"] = "app/u.py#ñandú"   # the same region again
    paths["HACK-021"] = "ñu.py"            # the file of row 5, written in lower case
    f = rc.board(r, "names", paths, 8, files=BASE_FILES)
    res = {"f": f, "claims": {}, "done": {}, "gate": {}, "publish": {}}
    now = 1000000
    held = [i for i, row in enumerate(TABLE) if row[1] is True]
    for k, i in enumerate(held):
        now += 10
        res["claims"][IDS[i]] = rc.claim(r, f, k, IDS[i], now=now)
    for i, row in enumerate(TABLE):
        if row[1] is not True:
            now += 10
            res["claims"][IDS[i]] = rc.claim(r, f, 7, IDS[i], now=now)
    res["again"] = rc.claim(r, f, 6, "HACK-020", now=now + 10)
    res["lower"] = rc.claim(r, f, 7, "HACK-021", now=now + 20)
    now += 100
    for k, i in enumerate(held):
        if res["claims"][IDS[i]].returncode != 0:
            continue
        _, rel, base, (old, new) = TABLE[i][1:]
        wt = f.worktrees[k]
        rc.write(wt, rel, base.replace(old, new, 1))
        r.g(wt, "add", "-A")
        r.g(wt, "commit", "-q", "-m", "Implement " + IDS[i])
        r.g(wt, "push", "-q", "origin", f.branches[k])
        now += 10
        res["done"][IDS[i]] = rc.uak(r, f, k, "done", IDS[i], "--pr", rc.PR, "--evidence", "Fixture acceptance", now=now)
    body = "".join(rc.plan_task(t, row[0]) for t, row in zip(PLAN_IDS, TABLE))
    res["check"] = rc.plan(r, f, body, "--check", now=now + 10)
    for t, row in zip(PLAN_IDS, TABLE):
        now += 10
        res["publish"][t] = rc.plan(r, f, rc.plan_task(t, row[0]), now=now)
    for i, (paths_, _, rel, base, (old, new)) in enumerate(TABLE):
        res["gate"][IDS[i]] = rc.gate_case(r, "names-%d" % i, paths_,
                                           {rel: base.replace(old, new, 1)}, base_extra=BASE_FILES)
    res["gate_case"] = rc.gate_case(r, "names-case", "app/u.py#Ámbito", {"app/u.py": U_PY.replace("return 4", "return 40")},
                                    base_extra=BASE_FILES)
    return res


def answer_claim(out):
    return "held" if out.returncode == 0 else "refused"


def every_reader_agrees_on_the_names(r):
    res = scene(r)
    check = rc.both(res["check"])
    rows = []
    for i, (paths, held, rel, _, _) in enumerate(TABLE):
        t, pt = IDS[i], PLAN_IDS[i]
        ans = {}
        bad = [l for l in check.splitlines() if (" %s" % pt) in l and ("ERROR" in l or "CONFLICT" in l)]
        ans["plan --check"] = "refused" if bad else "held"
        pub = res["publish"][pt]
        ans["plan"] = "held" if pub.returncode == 0 and "OK plan" in pub.stdout else "refused"
        ans["claim"] = answer_claim(res["claims"][t])
        d = res["done"].get(t)
        if held is True:
            ans["done"] = "held" if d is not None and d.returncode == 0 and "REVIEW" in rc.both(d) else "refused"
        gate = res["gate"][t]
        ans["gate"] = "held" if gate == "VERDICT OK" else "refused"
        want = "held" if held is True else "refused"
        rows.append((paths, want, ans))
        why = {"plan --check": "\n".join(bad), "plan": rc.both(pub)[-1500:], "claim": rc.both(res["claims"][t])[-1500:],
               "done": rc.both(d)[-1500:] if d is not None else "", "gate": gate}
        for reader, a in ans.items():
            expect(a == want, "%s: %s says %s, want %s: %s" % (paths, reader, a, want, why[reader]))
        if held is not True:
            for reader in ("plan --check", "plan", "claim"):
                expect(paths in why[reader] and held in why[reader], "%s: %s names it and says why (%r): %s" % (paths, reader, held, why[reader]))
    expect(res["again"].returncode == 3 and "on app/u.py#ñandú" in rc.both(res["again"]), "ñandú held: %s" % rc.both(res["again"]))
    lower = rc.both(res["lower"])
    expect(res["lower"].returncode == 3 and "HACK-021 overlaps HACK-005" in lower, "ñu.py meets Ñu.py#f: %s" % lower)
    expect("falls in region ámbito, not a region of HACK-001" in res["gate_case"], "the gate: Ámbito is not ámbito: %s" % res["gate_case"])
    return "%d names x 5 readers agree: %s" % (len(rows), "; ".join("%s %s" % (p, w) for p, w, _ in rows))


TESTS = [an_accented_region_is_a_region, a_capital_accent_is_not_folded, a_name_that_cannot_be_held_is_refused,
         every_reader_agrees_on_the_names]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--case")
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    args = parser.parse_args()
    tests = [t for t in TESTS if not args.case or t.__name__ == args.case]
    tmp = tempfile.mkdtemp(prefix="uak-region-names-")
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
    print("REGION_NAMES_RESULT %s passed=%d failed=%d" % ("PASS" if passed == len(results) else "FAIL", passed, len(results) - passed))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
