#!/usr/bin/env python3
"""UAK-266: the kit says Python 3.8+, and `design pick` failed on 3.9 ("write_text newline kwarg", v6.7.0): Path.write_text(newline=)
exists from 3.10. This scans every Python file of .uak/bin (its lib and uak-mcp too, found by extension or a python shebang) for
the calls and syntax 3.8 lacks, and checks the three files the bug touched still write the same bytes (LF, even on Windows).
Limits: only the list below is caught, and only in .py files and shebang scripts, not in Python embedded in a .sh heredoc; the
syntax check is ast.parse(feature_version=(3, 8)), which does not catch parenthesised `with (a as b, c as d)`."""
import argparse
import ast
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from test_hack import expect

TYPE_NAMES = {"int", "str", "float", "bool", "bytes", "list", "dict", "set", "tuple", "type", "object", "Path", "None"}
GUARDED_MODULES = {"tomllib", "zoneinfo"}  # new in 3.11 / 3.9: allowed only inside a try


def python_files(package):
    bin_dir = package / ".uak" / "bin"
    found = []
    for p in sorted(bin_dir.rglob("*")):
        if not p.is_file() or "__pycache__" in p.parts:
            continue
        if p.suffix == ".py":
            found.append(p)
        elif not p.suffix:
            try:
                with open(str(p), "rb") as f:
                    first = f.readline(200)
            except OSError:
                continue
            if first.startswith(b"#!") and b"python" in first:
                found.append(p)
    return found


def is_type_expr(node):
    if isinstance(node, ast.Constant):
        return node.value is None
    if isinstance(node, ast.Name):
        return node.id in TYPE_NAMES
    if isinstance(node, ast.Subscript):
        return is_type_expr(node.value)
    return False


def scan_source(text):
    """[(line, what)] for each use of something Python 3.8 lacks in TEXT."""
    try:
        tree = ast.parse(text, feature_version=(3, 8))
    except SyntaxError as exc:
        return [(exc.lineno or 0, "syntax 3.8 lacks: %s" % exc.msg)]
    found = []
    in_annotation = set()
    for node in ast.walk(tree):
        anns = []
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            args = node.args
            for a in args.posonlyargs + args.args + args.kwonlyargs + [args.vararg, args.kwarg]:
                if a is not None and a.annotation is not None:
                    anns.append(a.annotation)
            if node.returns is not None:
                anns.append(node.returns)
        elif isinstance(node, ast.AnnAssign):
            anns.append(node.annotation)
        for ann in anns:
            for sub in ast.walk(ann):
                in_annotation.add(id(sub))
    tried = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Try):
            for sub in ast.walk(node):
                tried.add(id(sub))
    future_annotations = any(isinstance(n, ast.ImportFrom) and n.module == "__future__" and any(a.name == "annotations" for a in n.names)
                             for n in tree.body)
    for node in ast.walk(tree):
        line = getattr(node, "lineno", 0)
        if isinstance(node, ast.Call):
            kws = {k.arg for k in node.keywords}
            fn = node.func
            name = fn.attr if isinstance(fn, ast.Attribute) else (fn.id if isinstance(fn, ast.Name) else "")
            if name in ("write_text", "read_text") and "newline" in kws:
                found.append((line, "%s(newline=) is Python 3.10+: use open(..., newline=)" % name))
            if name in ("removeprefix", "removesuffix") and isinstance(fn, ast.Attribute):
                found.append((line, "str.%s is Python 3.9+" % name))
            if name == "zip" and "strict" in kws:
                found.append((line, "zip(strict=) is Python 3.10+"))
        elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr) and (is_type_expr(node.left) or is_type_expr(node.right)):
            if id(node) not in in_annotation:
                found.append((line, "`X | Y` as a type at run time is Python 3.10+"))
            elif not future_annotations:
                found.append((line, "`X | Y` in an annotation is evaluated on 3.8/3.9 without `from __future__ import annotations`"))
        elif isinstance(node, ast.Import) or isinstance(node, ast.ImportFrom):
            mods = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module or ""]
            for m in mods:
                if m.split(".")[0] in GUARDED_MODULES and id(node) not in tried:
                    found.append((line, "import %s is not in 3.8: guard it with try/except ImportError" % m))
        elif node.__class__.__name__ == "Match":
            found.append((line, "match statement is Python 3.10+"))
    return sorted(found)


def no_kit_python_calls_a_310_only_api(package):
    files = python_files(package)
    expect(len(files) > 10, "the scan found the kit's Python files (%d)" % len(files))
    expect(any(p.name == "uak-mcp" for p in files), "uak-mcp is scanned")
    expect(any(p.name == "gallery_pick.py" for p in files), "lib/*.py is scanned")
    bad = []
    for p in files:
        for line, what in scan_source(p.read_text(encoding="utf-8")):
            bad.append("%s:%d: %s" % (p.relative_to(package), line, what))
    expect(not bad, "calls Python 3.8 lacks (the kit says 3.8+):\n  " + "\n  ".join(bad))
    # The scanner itself: every kind of offence is caught on a small sample, and the 3.8 forms pass.
    samples = {
        "p.write_text('x', newline='\\n')": 1, "p.read_text(newline='')": 1, "s.removeprefix('a')": 1, "s.removesuffix('a')": 1,
        "zip(a, b, strict=True)": 1, "x = int | None": 1, "def f(a: int | None): pass": 1, "import tomllib": 1, "import zoneinfo": 1,
        "match x:\n    case 1:\n        pass\n": 1,
        "from __future__ import annotations\ndef f(a: int | None): pass": 0,
        "try:\n    import zoneinfo\nexcept ImportError:\n    zoneinfo = None": 0,
        "open('f', 'w', newline='\\n').write('x')": 0, "x = a | b": 0, "x = 1 | 2": 0, "zip(a, b)": 0, "p.write_text('x', encoding='u')": 0,
    }
    for src, count in samples.items():
        got = scan_source(src)
        expect(len(got) == count, "scanner on %r found %s, wanted %d" % (src, got, count))
    return "%d files scanned, %d scanner samples" % (len(files), len(samples))


DRIVER = r'''
import json, os, sys, tempfile
from pathlib import Path
lib, which, out = sys.argv[1], sys.argv[2], sys.argv[3]
sys.path.insert(0, lib)
if which == "launcher":
    import setup
    p = setup.write_launcher("echo hi")
    print(json.dumps({"path": str(p), "text": setup.launcher_text("echo hi")}))
elif which == "prior":
    import design_prior
    src = Path(out) / "profile.json"
    src.write_text(json.dumps({"genes": {"layout": {"a": 1.0}}}), encoding="utf-8")
    code = design_prior.main(["build", "--from", str(src), "--out", str(Path(out) / "prior.json")])
    print(json.dumps({"code": code}))
else:
    import gallery_pick
    class Stop(Exception):
        pass
    def stop():
        raise Stop()
    gallery_pick.build_page = lambda *a, **k: "<p>one</p>\ntwo\n"
    gallery_pick.bind_addresses = stop
    rnd = Path(out) / "round"
    rnd.mkdir()
    try:
        gallery_pick.serve_foreground(rnd, "n", 1, 9, "p")
    except Stop:
        pass
    print(json.dumps({}))
'''


def run_driver(package, which, tmp):
    driver = tmp / "driver.py"
    driver.write_text(DRIVER, encoding="utf-8")
    ran = subprocess.run([sys.executable, "-I", str(driver), str(package / ".uak" / "bin" / "lib"), which, str(tmp)],
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
    expect(ran.returncode == 0, "%s driver failed: %s" % (which, (ran.stdout + ran.stderr)[-1500:]))
    return ran.stdout.strip().splitlines()[-1]


def design_writes_lf_as_before(package):
    import json
    with tempfile.TemporaryDirectory(prefix="uak-py38-") as t:
        tmp = Path(t)
        got = json.loads(run_driver(package, "launcher", tmp))
        data = Path(got["path"]).read_bytes()
        expect(data == got["text"].encode("utf-8") and b"\r" not in data, "the launcher is the text, LF only: %r" % data[:80])
        Path(got["path"]).unlink()
        Path(got["path"]).parent.rmdir()
        expect(json.loads(run_driver(package, "prior", tmp))["code"] == 0, "design_prior build succeeds")
        prior = (tmp / "prior.json").read_bytes()
        expect(prior.endswith(b"}\n") and b"\r" not in prior and prior.count(b"\n") > 3, "the prior is indented JSON ending in one LF: %r" % prior[-40:])
        expect(json.loads(prior.decode("utf-8")) is not None, "the prior parses")
        run_driver(package, "pick", tmp)
        page = (tmp / "round" / "pick.html").read_bytes()
        expect(page == b"<p>one</p>\ntwo\n", "the pick page is the text with LF only: %r" % page)
    return "launcher, prior and pick page are LF bytes"


TESTS = [no_kit_python_calls_a_310_only_api, design_writes_lf_as_before]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    failed = 0
    for test in [t for t in TESTS if not args.case or t.__name__ in args.case]:
        started = time.monotonic()
        try:
            note = test(args.package.resolve())
            print("PASS %s (%s, %.2fs)" % (test.__name__, note, time.monotonic() - started), flush=True)
        except Exception as exc:  # noqa: BLE001
            failed += 1
            print("FAIL %s (AssertionError: %s)" % (test.__name__, str(exc)[:2500]), flush=True)
    print("PYTHON38_COMPAT_RESULT %s failed=%d" % ("PASS" if not failed else "FAIL", failed))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
