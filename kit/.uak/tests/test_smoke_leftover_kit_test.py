#!/usr/bin/env python3
"""UAK-267: in a project that installed the kit, `.uak/tests` may hold a kit test the project edited (the light install keeps
an edited file, prune_known) but not test_hack.py, the helper it imports. `smoke --package-only` and `--affected` used to run
it and die with ModuleNotFoundError. Now a test file that imports test_hack while .uak/tests/test_hack.py is absent is left
out with one line naming it and why, and the result line counts it; a project's own test that fails to import for another
reason still fails the smoke; with test_hack.py present (the kit's repository, install.sh --with-tests) every file runs.
Round 3: the rule is the class, any kit test module (test_*) the file imports that .uak/tests does not have (ten kit tests
import a sibling, not test_hack), read from the imports, through a present module that is itself left out too; and the smoke
never says PACKAGE_PASS when no test case ran (all left out, nothing chosen by --affected without a Verify, every file that
ran says passed=0): it says PACKAGE_UNVERIFIED, exit 2, with what was left out and why.
Real bash and Git; the fixture is a tiny package whose test files print a marker when they run."""
import argparse
import re
import shutil
import tempfile
import time
from pathlib import Path

from test_hack import Runner, expect, resolve_binary

KIT_TEST = "import test_hack\nprint('RAN kitlike')\n"


def project(r, name, files, helper=False):
    """A git repo whose top is the package: the real engine's bin and the given test files; test_hack.py only if helper."""
    base = Path(tempfile.mkdtemp(prefix="sl-%s-" % name, dir=str(r.scratch)))
    shutil.copytree(r.package / ".uak" / "bin", base / ".uak" / "bin")
    (base / ".uak" / "tests").mkdir(parents=True)
    if helper:
        files = dict(files, **{"test_hack.py": "print('RAN hack')\n"})
    for n, text in files.items():
        (base / ".uak" / "tests" / n).write_text(text, encoding="utf-8")
    (base / ".gitignore").write_text("__pycache__/\n", encoding="utf-8")
    r.g(base, "init", "-q")
    r.g(base, "config", "user.name", "t")
    r.g(base, "config", "user.email", "t@example.test")
    r.g(base, "add", "-A")
    r.g(base, "commit", "-q", "-m", "base")
    return base


def smoke(r, base, *args):
    cmd = ["env", "-u", "UAK_SMOKE_TESTS", "-u", "UAK_SMOKE_GATE_NONE", r.bash, ".uak/bin/smoke"] + list(args)
    return r.run(cmd, cwd=base, allowed=None, timeout=600)


def ran(out):
    return sorted(set(l.split()[1] for l in out.stdout.splitlines() if l.startswith("RAN ")))


def a_kept_kit_test_without_its_helper_is_left_out(r):
    files = {"test_kitlike.py": KIT_TEST, "test_mine.py": "print('RAN mine')\n",
             "test_multi.py": "import os, test_hack\nprint('RAN multi')\n",
             "test_from.py": "from test_hack import Runner\nprint('RAN from')\n",
             "test_other.py": "# the word test_hack in a comment, import test_hacker_not\nprint('RAN other')\n"}
    base = project(r, "left", files)
    for args in (("--package-only",), ("--package-only", "--affected", "HEAD")):
        if "--affected" in args:
            (base / ".uak" / "tests" / "test_kitlike.py").write_text(KIT_TEST + "# edited\n", encoding="utf-8")
            (base / ".uak" / "tests" / "test_mine.py").write_text("print('RAN mine')\n# edited\n", encoding="utf-8")
        out = smoke(r, base, *args)
        both = out.stdout + out.stderr
        expect(out.returncode == 0, "%s: rc %d: %s" % (args, out.returncode, both[-800:]))
        expect("ModuleNotFoundError" not in both, "no import crash: " + both[-500:])
        expect("RAN mine" in out.stdout, "the project's own test runs: %s" % ran(out))
        expect("--affected" in args or "RAN other" in out.stdout, "a comment naming test_hack is no import: %s" % ran(out))
        for t in ("test_kitlike.py", "test_multi.py", "test_from.py"):
            line = [l for l in out.stdout.splitlines() if t in l and "test_hack" in l and "left out" in l.lower()]
            expect(len(line) == 1, "one line names %s and the missing helper: %s" % (t, out.stdout[-900:]))
            expect("light install" in line[0], "the line says why: " + line[0])
        expect("RAN kitlike" not in out.stdout and "RAN multi" not in out.stdout and "RAN from" not in out.stdout, "left out ran: %s" % ran(out))
        expect("PACKAGE_PASS" in out.stdout and "3 test files left out" in out.stdout, "the result line counts them: " + out.stdout[-400:])
    # Only kit tests left: nothing ran, so it is UNVERIFIED (exit 2), and it is said.
    base = project(r, "alone", {"test_kitlike.py": KIT_TEST})
    out = smoke(r, base, "--package-only")
    expect(out.returncode == 2 and "1 test file left out" in out.stderr, "all left out is unverified and says so: %d %s" % (out.returncode, (out.stdout + out.stderr)[-500:]))
    return "kit tests without their helper are left out, named, counted"


def a_projects_broken_import_still_fails(r):
    base = project(r, "broken", {"test_kitlike.py": KIT_TEST, "test_mine.py": "import module_that_is_not_there\nprint('RAN mine')\n"})
    for args in (("--package-only",), ("--package-only", "--affected", "HEAD")):
        if "--affected" in args:
            (base / ".uak" / "tests" / "test_mine.py").write_text("import module_that_is_not_there\nprint('RAN mine')\n# edited\n", encoding="utf-8")
        out = smoke(r, base, *args)
        expect(out.returncode != 0 and "module_that_is_not_there" in out.stdout + out.stderr, "%s: a broken import fails: rc %d %s" % (args, out.returncode, (out.stdout + out.stderr)[-500:]))
    return "another import error still fails"


def with_the_helper_every_file_runs(r):
    base = project(r, "kit", {"test_kitlike.py": KIT_TEST, "test_mine.py": "print('RAN mine')\n"}, helper=True)
    out = smoke(r, base, "--package-only")
    expect(out.returncode == 0, "rc %d: %s" % (out.returncode, (out.stdout + out.stderr)[-500:]))
    expect(ran(out) == ["hack", "kitlike", "mine"], "every file runs: %s" % ran(out))
    expect("left out" not in out.stdout.lower(), "nothing is left out: " + out.stdout[-500:])
    return "same files as before when test_hack.py is there"


# (file name, source, left out?) : the import is decided by parsing, so each form is a row. Rows that are "run" print RAN name.
ROWS = [
    ("test_r01_plain.py", "import test_hack\nprint('RAN r01')\n", True),
    ("test_r02_as.py", "import test_hack as th\nprint('RAN r02')\n", True),
    ("test_r03_list.py", "import os, test_hack\nprint('RAN r03')\n", True),
    ("test_r04_from.py", "from test_hack import Runner\nprint('RAN r04')\n", True),
    ("test_r05_semicolon.py", "x = 1; import test_hack\nprint('RAN r05')\n", True),
    ("test_r06_paren.py", "from test_hack import (Runner,\n    expect)\nprint('RAN r06')\n", True),
    ("test_r07_if.py", "import sys\nif sys.argv:\n    import test_hack\nprint('RAN r07')\n", True),
    ("test_r08_comment.py", "import os  # test_hack\nprint('RAN r08')\n", False),
    ("test_r09_dotted.py", "import pkg.test_hack\nprint('RAN r09')\n", False),
    ("test_r10_dotted_from.py", "from pkg.test_hack import z\nprint('RAN r10')\n", False),
    ("test_r11_docstring.py", "\"\"\"\nimport test_hack\n\"\"\"\nprint('RAN r11')\n", False),
    ("test_r12_try.py", "try:\n    import test_hack\nexcept ImportError:\n    test_hack = None\nprint('RAN r12')\n", False),
    ("test_r13_try_exception.py", "try:\n    from test_hack import Runner\nexcept (OSError, Exception):\n    Runner = None\nprint('RAN r13')\n", False),
    ("test_r14_try_bare.py", "try:\n    import test_hack\nexcept:\n    pass\nprint('RAN r14')\n", False),
    ("test_r15_try_other.py", "try:\n    import test_hack\nexcept KeyError:\n    pass\nprint('RAN r15')\n", True),
    ("test_r16_function.py", "def f():\n    import test_hack\nprint('RAN r16')\n", True),  # a case that calls f() fails: left out (round 3)
    ("test_r17_other_module.py", "import test_hacker\nprint('RAN r17')\n", False),
    ("test_r18_other_from.py", "from test_hackathon import x\nprint('RAN r18')\n", False),
    ("test_r19_relative.py", "from . import test_hack\nprint('RAN r19')\n", False),
    ("test_r20_syntax.py", "def (:\n", False),
]


def every_form_of_the_import_is_decided_by_parsing(r):
    # The syntax-error file is not left out: it runs and fails loudly, so it gets its own project below.
    rows = [x for x in ROWS if x[0] != "test_r19_relative.py" and x[0] != "test_r20_syntax.py"]
    base = project(r, "rows", {n: src for n, src, _ in rows})
    (base / ".uak" / "tests" / "pkg").mkdir()
    (base / ".uak" / "tests" / "pkg" / "__init__.py").write_text("", encoding="utf-8")
    (base / ".uak" / "tests" / "pkg" / "test_hack.py").write_text("z = 1\n", encoding="utf-8")
    (base / ".uak" / "tests" / "test_hacker.py").write_text("x = 1\n", encoding="utf-8")
    (base / ".uak" / "tests" / "test_hackathon.py").write_text("x = 1\n", encoding="utf-8")
    expected_left = [n for n, _, left in rows if left]
    expected_run = ["r" + n[6:8] for n, _, left in rows if not left]
    # The "left out" rows that look like imports of the helper: left; every other row must run.
    out = smoke(r, base, "--package-only")
    both = out.stdout + out.stderr
    expect(out.returncode == 0, "rc %d: %s" % (out.returncode, both[-900:]))
    for n in expected_left:
        expect(("Left out: .uak/tests/%s " % n) in out.stdout, "%s is left out: %s" % (n, out.stdout[-1500:]))
        expect("RAN %s" % ("r" + n[6:8]) not in out.stdout, "%s did not run" % n)
    for tag in expected_run:
        expect("RAN %s" % tag in out.stdout, "%s runs: %s" % (tag, out.stdout[-1500:]))
        expect(("Left out: .uak/tests/test_%s_" % tag) not in out.stdout, "%s is not left out" % tag)
    expect("%d test files left out" % len(expected_left) in out.stdout, "the result line counts them: " + out.stdout[-300:])
    # A relative import and a file that does not parse run (and fail loudly): never hidden.
    for n, src, _ in ROWS:
        if n in ("test_r19_relative.py", "test_r20_syntax.py"):
            b = project(r, "loud" + n[6:8], {n: src, "test_ok.py": "print('RAN ok')\n"})
            o = smoke(r, b, "--package-only")
            expect(o.returncode != 0 and "Left out" not in o.stdout, "%s runs and fails loudly: rc %d %s" % (n, o.returncode, (o.stdout + o.stderr)[-400:]))
    return "%d forms by parsing" % len(rows)


def a_failing_test_with_the_comment_form_still_fails(r):
    base = project(r, "hidden", {"test_fail.py": "import os  # test_hack\nimport sys\nsys.exit(1)\n"})
    for args in (("--package-only",), ("--package-only", "--affected", "HEAD")):
        if "--affected" in args:
            (base / ".uak" / "tests" / "test_fail.py").write_text("import os  # test_hack\nimport sys\nsys.exit(1)\n# edited\n", encoding="utf-8")
        out = smoke(r, base, *args)
        expect(out.returncode != 0 and "PACKAGE_PASS" not in out.stdout, "%s: a failing test is not hidden: rc %d %s" % (args, out.returncode, out.stdout[-400:]))
    return "a failing test naming test_hack in a comment fails"


def all_left_out_is_unverified(r):
    base = project(r, "allout", {"test_kitlike.py": KIT_TEST, "test_kit2.py": "from test_hack import Runner\n"})
    for args in (("--package-only",), ("--package-only", "--jobs", "2"), ("--package-only", "--affected", "HEAD")):
        out = smoke(r, base, *args)
        expect(out.returncode == 2, "%s: UNVERIFIED exits 2 like no tests found: rc %d %s" % (args, out.returncode, (out.stdout + out.stderr)[-500:]))
        expect("PACKAGE_UNVERIFIED" in out.stderr and "2 test files left out" in out.stderr and "test_hack" in out.stderr, "it says so: " + out.stderr[-400:])
        expect("PACKAGE_PASS" not in out.stdout, "no pass line: " + out.stdout[-300:])
    # --affected: the only change is a left-out test file and another test exists that it does not select.
    base = project(r, "changedout", {"test_kitlike.py": KIT_TEST, "test_mine.py": "print('RAN mine')  # exercises .uak/bin/guard\n"})
    (base / ".uak" / "tests" / "test_kitlike.py").write_text(KIT_TEST + "# edited\n", encoding="utf-8")
    out = smoke(r, base, "--package-only", "--affected", "HEAD")
    expect(out.returncode == 2 and "PACKAGE_UNVERIFIED" in out.stderr, "a changed left-out test with nothing selected is unverified: rc %d %s" % (out.returncode, (out.stdout + out.stderr)[-500:]))
    return "nothing ran is UNVERIFIED, exit 2, in the three modes"


# Round 3 (kit-r2): the class is "imports a kit test module (test_*) that .uak/tests does not have", not the one name test_hack.
# Ten kit tests import a sibling kit test instead (reproduced with a kept test_setup_roles.py: ModuleNotFoundError of
# test_setup_planning, and --affected with no change said PACKAGE_PASS having run nothing).
REVIEWED = ["test_setup_roles.py", "test_setup_guide.py", "test_setup_resume.py", "test_setup_processes.py", "test_unified_workspace.py",
            "test_dashboard_ask.py", "test_dashboard_ask_pages.py", "test_dashboard_agent_ui.py", "test_dashboard_profiles.py",
            "test_flaky_guard_race.py"]

# (file, source, the module its Left out line names or None when it runs). Each that runs prints RAN <file stem>.
SIBLINGS = [
    ("test_s_import.py", "import test_absent_one as one\nprint('RAN s_import')\n", "test_absent_one"),
    ("test_s_from.py", "from test_absent_two import thing\nprint('RAN s_from')\n", "test_absent_two"),
    ("test_s_importlib.py", "import importlib\nimportlib.import_module('test_absent_three')\nprint('RAN s_importlib')\n", "test_absent_three"),
    ("test_s_dunder.py", "mod = __import__('test_absent_four')\nprint('RAN s_dunder')\n", "test_absent_four"),
    ("test_s_case.py", "def a_case():\n    import test_absent_five\nprint('RAN s_case')\na_case()\n", "test_absent_five"),
    ("test_s_chain.py", "import test_s_mid\nprint('RAN s_chain')\n", "test_hack"),
    ("test_s_mid.py", "import test_hack\nprint('RAN s_mid')\n", "test_hack"),
    # Guarded: the file says what to do without the module, so it runs (and its own fallback decides).
    ("test_s_guarded.py", "try:\n    import test_absent_six\nexcept ImportError:\n    test_absent_six = None\nprint('RAN s_guarded')\n", None),
    ("test_s_guarded_case.py", "def a_case():\n    try:\n        from test_absent_seven import x\n    except ModuleNotFoundError:\n        x = 0\n    return x\na_case()\nprint('RAN s_guarded_case')\n", None),
    ("test_s_present.py", "import test_s_helper\nfrom test_s_helper import VALUE\nprint('RAN s_present')\n", None),
    ("test_s_helper.py", "VALUE = 1\nprint('RAN s_helper')\n", None),
    ("test_s_computed.py", "import importlib\nname = 'os'\nimportlib.import_module(name)\nprint('RAN s_computed')\n", None),
    ("test_s_mine.py", "print('RAN s_mine')\n", None),
]


def left_lines(out):
    return [l for l in out.stdout.splitlines() if l.startswith("Left out: ")]


def a_kit_test_that_imports_an_absent_sibling_is_left_out(r):
    base = project(r, "sib", {n: src for n, src, _ in SIBLINGS})
    out = smoke(r, base, "--package-only")
    both = out.stdout + out.stderr
    expect(out.returncode == 0 and "ModuleNotFoundError" not in both, "rc %d: %s" % (out.returncode, both[-1200:]))
    left = [n for n, _, m in SIBLINGS if m]
    for n, _, m in SIBLINGS:
        mine = [l for l in left_lines(out) if l.startswith("Left out: .uak/tests/%s " % n)]
        if m:
            expect(len(mine) == 1 and m in mine[0] and "light install" in mine[0], "%s is left out naming %s: %s" % (n, m, out.stdout[-1500:]))
            expect("RAN %s" % n[5:-3] not in out.stdout, "%s did not run" % n)
        else:
            expect(not mine and "RAN %s" % n[5:-3] in out.stdout, "%s runs: %s" % (n, out.stdout[-1500:]))
    chain = [l for l in left_lines(out) if "test_s_chain.py" in l][0]
    expect("imports test_s_mid, which needs test_hack" in chain, "the chain says through which module: " + chain)
    expect("PACKAGE_PASS" in out.stdout and "%d test files left out" % len(left) in out.stdout, "the result line counts them: " + out.stdout[-500:])
    # The ten files of the reject, as the kit ships them, kept alone: each is left out naming a test_* module, nothing dies.
    files = {n: (r.package / ".uak" / "tests" / n).read_text(encoding="utf-8") for n in REVIEWED}
    files["test_own.py"] = "print('RAN own')\n"
    base = project(r, "ten", files)
    for args in (("--package-only",), ("--package-only", "--jobs", "2")):
        out = smoke(r, base, *args)
        both = out.stdout + out.stderr
        expect(out.returncode == 0 and "ModuleNotFoundError" not in both and ran(out) == ["own"], "%s: rc %d %s" % (args, out.returncode, both[-1500:]))
        for n in REVIEWED:
            mine = [l for l in left_lines(out) if l.startswith("Left out: .uak/tests/%s imports test_" % n)]
            expect(len(mine) == 1, "%s is left out: %s" % (n, out.stdout[-2500:]))
        expect("10 test files left out" in out.stdout, "counted: " + out.stdout[-500:])
    # test_setup_roles.py alone: nothing can run, in every mode, and a shard that names it says why, not "no such file".
    base = project(r, "roles", {"test_setup_roles.py": files["test_setup_roles.py"]})
    for args, env in ((("--package-only",), {}), (("--package-only", "--affected", "HEAD"), {}), (("--package-only",), {"UAK_SMOKE_TESTS": "test_setup_roles"})):
        cmd = ["env", "-u", "UAK_SMOKE_TESTS", "-u", "UAK_SMOKE_GATE_NONE"] + ["%s=%s" % kv for kv in env.items()] + [r.bash, ".uak/bin/smoke"] + list(args)
        out = r.run(cmd, cwd=base, allowed=None, timeout=600)
        both = out.stdout + out.stderr
        expect(out.returncode == 2 and "PACKAGE_PASS" not in out.stdout and "ModuleNotFoundError" not in both, "%s %s: rc %d %s" % (args, env, out.returncode, both[-800:]))
        expect("PACKAGE_UNVERIFIED: no test case ran" in out.stderr and "test_setup_planning" in out.stderr and "1 test file left out" in out.stderr,
               "%s %s: it says what was left out and why: %s" % (args, env, out.stderr[-600:]))
    return "%d forms of a sibling import, the 10 reviewed files, and alone in 3 modes" % len(SIBLINGS)


def the_real_suite_without_its_helper_leaves_out_every_file_that_needs_it(r):
    """The kit's own test files, all but test_hack.py: a file is left out exactly when it imports a test_* module that is
    absent, or one that is itself left out (a naive closure here, written apart from smoke's). --list runs nothing."""
    import ast as _ast
    tests_dir = r.package / ".uak" / "tests"
    names = sorted(p.name for p in tests_dir.glob("test_*.py") if p.name != "test_hack.py")
    deps = {}
    for n in names:
        tree = _ast.parse((tests_dir / n).read_bytes(), n)
        mods = set()
        for node in _ast.walk(tree):
            if isinstance(node, _ast.Try):
                expect(not any(isinstance(x, (_ast.Import, _ast.ImportFrom)) and "test_" in _ast.dump(x) for b in node.body for x in _ast.walk(b)),
                       "%s: a guarded kit import: this naive closure would be wrong" % n)
            if isinstance(node, _ast.Import):
                mods.update(a.name.split(".")[0] for a in node.names)
            elif isinstance(node, _ast.ImportFrom) and node.module and not node.level:
                mods.add(node.module.split(".")[0])
        deps[n[:-3]] = sorted(m for m in mods if m.startswith("test_"))
    out_set, grew = set(), True
    while grew:
        grew = False
        for n, ms in deps.items():
            if n not in out_set and any(m not in deps or m in out_set for m in ms):
                out_set.add(n)
                grew = True
    base = Path(tempfile.mkdtemp(prefix="sl-real-", dir=str(r.scratch)))
    shutil.copytree(r.package / ".uak" / "bin", base / ".uak" / "bin")
    shutil.copytree(tests_dir, base / ".uak" / "tests", ignore=shutil.ignore_patterns("__pycache__", "timings", "test_hack.py"))
    r.g(base, "init", "-q"); r.g(base, "config", "user.name", "t"); r.g(base, "config", "user.email", "t@example.test")
    r.g(base, "add", "-A"); r.g(base, "commit", "-q", "-m", "base")
    out = smoke(r, base, "--package-only", "--affected", "--list", "HEAD")
    expect(out.returncode == 0, "rc %d: %s" % (out.returncode, (out.stdout + out.stderr)[-800:]))
    said = sorted(l.split()[2][len(".uak/tests/"):-3] for l in left_lines(out))
    expect(said == sorted(out_set), "left out = needs an absent module: only smoke %s; only here %s" % (sorted(set(said) - out_set), sorted(out_set - set(said))))
    expect(all(n[:-3] in out_set for n in REVIEWED), "the reviewed ten are among them")
    m = re.search(r"Affected: 0 of (\d+) test files", out.stdout)
    expect(m is not None and int(m.group(1)) == len(names) - len(out_set), "the rest can run: %s" % out.stdout[-300:])
    return "%d of %d kit test files left out without test_hack.py" % (len(out_set), len(names))


def affected_with_nothing_chosen_is_not_a_pass(r):
    for helper in (False, True):
        base = project(r, "none", {"test_mine.py": "print('RAN mine')\n"}, helper=helper)
        out = smoke(r, base, "--package-only", "--affected", "HEAD")
        expect("Affected: 0 of" in out.stdout and ran(out) == [], "nothing is chosen: " + out.stdout[-500:])
        expect(out.returncode == 2 and "PACKAGE_PASS" not in out.stdout, "helper %s: no pass when nothing ran: rc %d %s" % (helper, out.returncode, (out.stdout + out.stderr)[-500:]))
        expect("PACKAGE_UNVERIFIED: no test case ran" in out.stderr and "touches none of the %d test files" % (2 if helper else 1) in out.stderr
               and "the merge gate runs the whole suite" in out.stderr, "it says why: " + out.stderr[-500:])
    # The task's Verify is a check: with it, nothing chosen still passes, and the line says only the Verify ran.
    (base / ".uak" / "TASKS.md").write_text("## T-1 · fixture\n- **Verify:** `echo VERIFY_RAN`\n", encoding="utf-8")
    with open(str(base / ".gitignore"), "a", encoding="utf-8") as fh:
        fh.write(".uak-env\n")
    r.g(base, "add", "-A"); r.g(base, "commit", "-q", "-m", "task")
    (base / ".uak-env").write_text("UAK_TASK=T-1\n", encoding="utf-8")
    out = smoke(r, base, "--package-only", "--affected", "HEAD")
    expect(out.returncode == 0 and "VERIFY_RAN" in out.stdout and "the task Verify passed" in out.stdout, "rc %d %s" % (out.returncode, (out.stdout + out.stderr)[-500:]))
    return "0 chosen and no Verify is UNVERIFIED; with a Verify it passes and says so"


ZERO = "print('ZERO_RESULT PASS passed=0 failed=0 (no kit source repository here)')\n"


def a_file_that_ran_no_case_is_not_a_check(r):
    real = (r.package / ".uak" / "tests" / "test_ci_tiers.py").read_text(encoding="utf-8")
    files = {"test_ci_tiers.py": real, "test_zero.py": ZERO, "test_kitlike.py": KIT_TEST}
    base = project(r, "zero", files)
    for args in (("--package-only",), ("--package-only", "--jobs", "2"), ("--package-only", "--affected", "HEAD")):
        if "--affected" in args:
            for n in files:
                (base / ".uak" / "tests" / n).write_text(files[n] + "# edited\n", encoding="utf-8")
        out = smoke(r, base, *args)
        both = out.stdout + out.stderr
        expect("CI_TIERS_RESULT PASS passed=0" in out.stdout and "ZERO_RESULT PASS passed=0" in out.stdout, "%s: both ran: %s" % (args, both[-800:]))
        expect(out.returncode == 2 and "PACKAGE_PASS" not in out.stdout, "%s: zero cases is no pass: rc %d %s" % (args, out.returncode, both[-800:]))
        expect("2 test files ran no test case" in out.stderr and "test_ci_tiers.py" in out.stderr and "test_zero.py" in out.stderr
               and "1 test file left out" in out.stderr, "%s: it says so: %s" % (args, out.stderr[-600:]))
    # One file that runs a case makes it a check; the zero-case files are still named.
    base = project(r, "zero2", dict(files, **{"test_some.py": "print('SOME_RESULT PASS passed=10 failed=0')\n", "test_late.py": "print('LATE_RESULT PASS failed=0 passed=0')\n"}))
    for args in (("--package-only",), ("--package-only", "--jobs", "3")):
        out = smoke(r, base, *args)
        expect(out.returncode == 0 and "PACKAGE_PASS" in out.stdout and "3 test files ran no test case" in out.stdout, "%s: rc %d %s" % (args, out.returncode, (out.stdout + out.stderr)[-600:]))
    # A file the smoke itself does not run (the installer's test, without the kit's install.sh) is not a check either.
    base = project(r, "v57", {"test_v57_install.py": "print('RAN v57')\n"})
    out = smoke(r, base, "--package-only")
    expect(out.returncode == 2 and "not run: test_v57_install.py" in out.stderr and "PACKAGE_PASS" not in out.stdout, "rc %d %s" % (out.returncode, (out.stdout + out.stderr)[-500:]))
    return "a result line with passed=0 is no case run, serial, parallel and --affected"


TESTS = [a_kept_kit_test_without_its_helper_is_left_out, a_projects_broken_import_still_fails, with_the_helper_every_file_runs,
         every_form_of_the_import_is_decided_by_parsing, a_failing_test_with_the_comment_form_still_fails, all_left_out_is_unverified,
         a_kit_test_that_imports_an_absent_sibling_is_left_out, the_real_suite_without_its_helper_leaves_out_every_file_that_needs_it,
         affected_with_nothing_chosen_is_not_a_pass, a_file_that_ran_no_case_is_not_a_check]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    failed = 0
    with tempfile.TemporaryDirectory(prefix="uak-smoke-leftover-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        for test in [t for t in TESTS if not args.case or t.__name__ in args.case]:
            started = time.monotonic()
            try:
                note = test(runner)
                print("PASS %s (%s, %.2fs)" % (test.__name__, note, time.monotonic() - started), flush=True)
            except Exception as exc:  # noqa: BLE001
                failed += 1
                print("FAIL %s (AssertionError: %s)" % (test.__name__, str(exc)[:2500]), flush=True)
    print("SMOKE_LEFTOVER_RESULT %s failed=%d" % ("PASS" if not failed else "FAIL", failed))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
