#!/usr/bin/env python3
"""UAK-318: `APITest.swift`, `UITest.kt` and `DBTest.java` are test files, and `uak loop` protects what `done` protects.
Why (review of UAK-297, 2026-12-04): TF_PROTECT read `[a-z0-9]Tests?\\.(swift|java|kt)$`, so an acronym before `Test` (an
uppercase letter) made the name a non-test: "tests only grow" did not guard it and `uak red` did not look in it. `loop` kept a
shorter copy of the table with no Swift, Java or Kotlin names at all. Now `loop` reads TF_PROTECT from lib/tests.sh.
The rule: `Test` or `Tests` ends a .swift/.java/.kt name as the test suffix after a lowercase letter or a digit (main's rule,
UAK-297) or after two capitals, the end of an acronym (`HTTPTest`, `IOTest`); after one capital alone it is a one-letter type
prefix and the class Test (`ITest.java` is Java's interface Test, a non-test row of test_singular_test_names.py; `TTest` in Pascal).
OLD_PROTECT below is main's table (before this task), kept as data: the widening may add names, never lose one."""
import argparse
import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from test_hack import expect, resolve_binary

PKG = Path(__file__).resolve().parents[2]
BASH = GIT = None

OLD_PROTECT = r'(^|/)(tests?|__tests__|spec|specs|e2e)/|(^|/)test_[^/]*$|_test\.[a-z]+$|\.(test|spec)\.[a-z]+$|(^|/)Tests/|Tests\.swift$|[a-z0-9]Tests?\.(swift|java|kt)$|[a-z0-9]Spec\.(swift|kt)$'
OLD_LOOP = r'(^|/)(tests?|__tests__|spec|specs|e2e)/|(^|/)test_[^/]*$|_test\.[a-z]+$|\.(test|spec)\.[a-z]+$'

# name -> is it a test file (for `done` and for `loop`). The first block is the task's table, the rest are the lookalikes.
TABLE = [
    ("APITest.swift", True), ("UITest.kt", True), ("DBTest.java", True), ("IOTest.swift", True),
    ("FooTest.swift", True), ("FooTests.swift", True), ("Tests/Foo.swift", True), ("src/main/java/LoadTest.java", True),
    ("Test.swift", False), ("Contest.swift", False), ("ABTesting.swift", False),
    # Lowercase `test` before the end is a word (latest, contest, attest, protest), not the suffix Test.
    ("Latest.swift", False), ("Contest.kt", False), ("Attest.java", False), ("Protest.swift", False), ("Contests.swift", False),
    ("TestData.json", False), ("TestData.swift", False), ("Test.java", False), ("Test.kt", False),
    # Other languages are not widened: an uppercase acronym before Test in Go, Python or JS is still a source name.
    ("APITest.go", False), ("APITest.py", False), ("APITest.js", False), ("APITest.swift.txt", False),
    ("APISpec.swift", False), ("a/b/UIs/Main.kt", False),
]
# The edge of an acronym: one capital before Test is a prefix, two are an acronym; other languages are not widened at all.
# `done`'s guard answers every row; `loop` answers through its table (the same grep) and, for the first three, the real command.
BOUNDARY = [
    ("src/ITest.java", False), ("src/IOTest.kt", True), ("src/ATest.kt", False),
    ("src/XTest.java", False), ("src/TTest.java", False), ("Sources/ITest.swift", False), ("Sources/ITests.swift", True),
    ("src/ABTest.java", True), ("src/HTTPTest.java", True), ("src/HTTPTests.kt", True), ("src/XMLParserTests.java", True),
    ("src/ITestTest.java", True), ("src/MyITest.java", False), ("src/iTest.java", True), ("src/ITestRunner.java", False),
    ("src/ITest.cs", False), ("src/ITestRunner.cs", False), ("src/IOTest.cs", False), ("src/ITest.ts", False), ("src/UITest.ts", False),
    ("src/TTest.pas", False), ("src/HTTPTest.pas", False),
]
EXTRA_OLD = ["tests/a.py", "a/__tests__/b.js", "test_x.py", "x_test.go", "a.test.ts", "a.spec.js", "Tests/Foo.swift", "CartTests.swift", "FooSpec.kt"]


def run(script, cwd=None, env=None):
    r = subprocess.run([BASH, "-c", script], cwd=cwd, capture_output=True, text=True, encoding="utf-8", env=env)
    return r.stdout + r.stderr


def table_of(tmp, patterns, names):
    """Per pattern, the set of names it matches, from one grep per pattern over one file of names."""
    f = tmp / "names.txt"
    f.write_bytes(("\n".join(names) + "\n").encode("utf-8"))
    out = {}
    for key, pat in patterns.items():
        r = subprocess.run([BASH, "-c", 'grep -E "$P" "$1"', "x", f.as_posix()], env={"P": pat, "PATH": "/usr/bin:/bin"},
                           capture_output=True, text=True, encoding="utf-8")
        out[key] = set(r.stdout.splitlines())
    return out


def new_table():
    return run(". '%s/.uak/bin/lib/tests.sh'; printf '%%s' \"$TF_PROTECT\"" % PKG.as_posix())


def loop_table():
    """The table `loop` uses: the line that sets `protect=` from the table (or a copy), run on its own with loop's folder."""
    src = (PKG / ".uak/bin/loop").read_text(encoding="utf-8").splitlines()
    line = [x.strip() for x in src if x.strip().startswith("protect=") and "tests.sh" in x or x.startswith("protect='")]
    expect(len(line) == 1, "loop must set protect= from the table on exactly one line, found %d" % len(line))
    return run('here="%s/.uak/bin" && set -u && %s; printf "%%s" "$protect"' % (PKG.as_posix(), line[0].split("  # ")[0]))


def git(repo, *args):
    subprocess.run([GIT, "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t", *args], check=True, capture_output=True)


def case_collisions(names):
    """The names that share a path with another name when upper and lower case are not told apart (macOS and Windows file
    systems): `src/ITest.java` and `src/iTest.java` are one file there."""
    seen = {}
    for n in names:
        seen.setdefault(n.lower(), []).append(n)
    return sorted(x for v in seen.values() if len(set(v)) > 1 for x in v)


def check_fixture(names):
    """Fails loudly when two rows of one fixture are the same file once case is ignored."""
    clash = case_collisions(names)
    expect(not clash, "fixture rows collide when case is ignored (one file on macOS and Windows): %s" % clash[:6])


def fixture_groups(names):
    """NAMES split so that no group holds two names differing only in case."""
    groups = []
    for n in names:
        for g in groups:
            if n.lower() not in {m.lower() for m in g}:
                g.append(n)
                break
        else:
            groups.append([n])
    return groups


def done_says(tmp, names):
    """What `uak done` says for NAMES, one repo per group of fixture_groups (case-only twins never share a folder)."""
    seen = set()
    for i, g in enumerate(fixture_groups(names)):
        check_fixture(g)
        seen |= done_says_one(tmp, g, "done%d" % i)
    return seen


def done_says_one(tmp, names, folder):
    """What `uak done`'s guard says: delete each name on a branch; tf_findings names the test files it sees deleted."""
    repo = tmp / folder
    repo.mkdir()
    git(repo, "init", "-q", "-b", "main")
    for n in names:
        p = repo / n
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"x\n")
    git(repo, "add", "-A"); git(repo, "commit", "-q", "-m", "base")
    git(repo, "checkout", "-q", "-b", "feat")
    git(repo, "rm", "-q", "-r", "-f", ".")
    git(repo, "commit", "-q", "-m", "work")
    out = run('. "%s/.uak/bin/lib/tests.sh"; d=$(mktemp -d); tf_findings "%s" main...feat "$d"; rm -rf "$d"' % (PKG.as_posix(), repo.as_posix()))
    return {l.split(": an existing test file was deleted")[0].split(" ", 1)[-1] for l in out.splitlines() if "an existing test file was deleted" in l}


def case_pairs_never_share_a_fixture(tmp):
    """The guard of the fixtures: a table with `src/ITest.java` and `src/iTest.java` in one folder is refused with the guard's
    message; the row tables split into folders that pass it, and no row table of this file holds a pair that the file
    system could merge (the generated names are only asked to grep, never created as files)."""
    pair = ["src/ITest.java", "src/iTest.java", "src/Other.java"]
    try:
        check_fixture(pair)
    except Exception as exc:  # noqa: BLE001
        expect("collide when case is ignored" in str(exc) and "src/ITest.java" in str(exc), "the guard's message is wrong: %s" % exc)
    else:
        expect(False, "the guard let a case-only pair through")
    rows = {"TABLE": [n for n, _ in TABLE], "BOUNDARY": [n for n, _ in BOUNDARY]}
    for key, names in rows.items():
        for g in fixture_groups(names):
            check_fixture(g)
        expect(sorted(sum(fixture_groups(names), [])) == sorted(names), "%s lost rows when split" % key)
    expect(len(fixture_groups(rows["BOUNDARY"])) == 2, "BOUNDARY should split in two fixtures (ITest/iTest)")
    return "pair refused; BOUNDARY in 2 fixtures, TABLE in %d" % len(fixture_groups(rows["TABLE"]))


def loop_says(tmp, name, i):
    """Run the real `loop` in a repo that tracks NAME, with an agent that edits it: protected means 'verifier edited'."""
    repo = tmp / ("loop%d" % i)
    repo.mkdir()
    git(repo, "init", "-q", "-b", "main")
    p = repo / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b"x\n")
    git(repo, "add", "-A"); git(repo, "commit", "-q", "-m", "base")
    out = run('bash "%s/.uak/bin/loop" --verify "exit 1" --agent "echo y >> \\"%s\\"" --max 2' % (PKG.as_posix(), name), cwd=repo)
    return "verifier edited" in out


def generated_names():
    dirs = ["", "src/", "Tests/", "tests/", "src/main/java/", "a/b/", "Sources/App/", "app/__tests__/", "e2e/", "Test/"]
    stems = ["Foo", "API", "UI", "DB", "IO", "A", "a", "9", "Latest", "Contest", "Attest", "Protest", "ABTesting", "Test", "Tests", "TestData",
             "Cart", "HTTPServer", "My_", "my-", "Ünï", "x.", "Load", "XML", "iOS", "URL2", "Z9", "test_", "x_", "Foo.bar", "Foo Bar", "ñ"]
    ends = ["Test", "Tests", "Spec", "test", "tests", "Testing", "Tester", "_test", ".test", ".spec", "Specs", ""]
    exts = [".swift", ".kt", ".java", ".py", ".go", ".js", ".ts", ".rb", ".json", ".txt", ""]
    return [d + s + e + x for d in dirs for s in stems for e in ends for x in exts]


def acronym_test_names_are_test_files(tmp):
    """The task's table, for `done`'s guard: each name is a test file or it is not, in both directions."""
    names = [n for n, _ in TABLE]
    seen = done_says(tmp, names)
    bad = ["%s: want %s, got %s" % (n, w, n in seen) for n, w in TABLE if (n in seen) != w]
    expect(not bad, "done's table is wrong on %d name(s):\n%s" % (len(bad), "\n".join(bad)))
    return "%d names" % len(TABLE)


def one_capital_is_a_prefix_two_are_an_acronym(tmp):
    """`ITest.java` (an interface named Test) is not a test file, `IOTest.kt` and `HTTPTest.java` are, `ITestTest.java` is the
    test of ITest; C#, TypeScript and Pascal names are not widened. Both `done` and `loop` give each row's answer."""
    names = [n for n, _ in BOUNDARY]
    seen = done_says(tmp, names)
    bad = ["done %s: want %s, got %s" % (n, w, n in seen) for n, w in BOUNDARY if (n in seen) != w]
    looped = table_of(tmp, {"loop": loop_table()}, names)["loop"]
    bad += ["loop's table %s: want %s, got %s" % (n, w, n in looped) for n, w in BOUNDARY if (n in looped) != w]
    bad += ["loop %s: want %s" % (n, w) for i, (n, w) in enumerate(BOUNDARY[:3]) if loop_says(tmp, n, i) != w]
    expect(not bad, "%d answer(s) wrong:\n%s" % (len(bad), "\n".join(bad)))
    return "%d names" % len(BOUNDARY)


def loop_and_done_protect_the_same_files(tmp):
    """`loop` runs the same table as the guard for every table row (the real command), and for a generated list of names."""
    bad = []
    for i, (n, w) in enumerate(TABLE):
        got = loop_says(tmp, n, i)
        if got != w:
            bad.append("%s: want %s, loop says %s" % (n, w, got))
    expect(not bad, "loop is wrong on %d name(s):\n%s" % (len(bad), "\n".join(bad)))
    names = generated_names()
    t = table_of(tmp, {"done": new_table(), "loop": loop_table()}, names)
    expect(new_table() and loop_table() == new_table(), "loop's table is not TF_PROTECT: %r" % loop_table()[:80])
    diff = sorted(t["done"] ^ t["loop"])
    expect(not diff, "%d name(s) answered differently by loop and done, e.g. %s" % (len(diff), diff[:5]))
    expect("APITest.swift" in t["done"] and "Contest.kt" not in t["done"], "the generated list does not hold the table's rows")
    return "%d generated names, %d tests" % (len(names), len(t["done"]))


def the_old_names_keep_their_answers(tmp):
    """No name that was a test file on main (OLD_PROTECT, as data) has stopped being one; no copy of loop's old table
    loses one either; the widening adds only names with two capitals right before Test(s) in .swift/.java/.kt."""
    names = generated_names() + EXTRA_OLD
    t = table_of(tmp, {"old": OLD_PROTECT, "new": new_table(), "oldloop": OLD_LOOP, "loop": loop_table()}, names)
    lost = sorted(t["old"] - t["new"])
    expect(not lost, "%d name(s) were tests on main and are not now, e.g. %s" % (len(lost), lost[:5]))
    lost = sorted(t["oldloop"] - t["loop"])
    expect(not lost, "loop lost %d name(s), e.g. %s" % (len(lost), lost[:5]))
    added = sorted(t["new"] - t["old"])
    odd = [n for n in added if not re.search(r"[A-Z][A-Z]Tests?\.(swift|java|kt)$", n)]
    expect(not odd, "the table grew beyond Swift/Java/Kotlin names with two capitals before Test: %s" % odd[:5])
    expect(len(added) > 100, "the generated list holds too few acronym names (%d): the check proves nothing" % len(added))
    # The check runs on every edit: the table must not cost more than main's over the same names (generous: x3 + 50 ms).
    def clock(pat):
        f = tmp / "names.txt"
        best = 9.0
        for _ in range(3):
            t0 = time.perf_counter()
            subprocess.run([BASH, "-c", 'grep -E "$P" "$1" >/dev/null', "x", f.as_posix()], env={"P": pat, "PATH": "/usr/bin:/bin"})
            best = min(best, time.perf_counter() - t0)
        return best
    old, new = clock(OLD_PROTECT), clock(new_table())
    expect(new <= old * 3 + 0.05, "the check got slower: %.3f s against %.3f s on %d names" % (new, old, len(names)))
    return "%d names, %d added, 0 lost" % (len(names), len(added))


def kit_copy(tmp, folder="kit"):
    """A copy of the package's bin folder, where lib/tests.sh may be spoiled: returns the path of its `loop`."""
    dst = tmp / folder / ".uak"
    shutil.copytree(PKG / ".uak/bin", dst / "bin")
    return dst / "bin"


def work_repo(tmp):
    repo = tmp / "work"
    repo.mkdir(exist_ok=True)
    git(repo, "init", "-q", "-b", "main")
    (repo / "src").mkdir(exist_ok=True)
    (repo / "src/a.py").write_bytes(b"x\n")
    git(repo, "add", "-A"); git(repo, "commit", "-q", "-m", "base")
    return repo


AGENT = "echo y >> src/a.py"


def loop_out(binfolder, repo, how="abs"):
    """Run loop with an agent that edits a source file; `how`: abs path, from inside bin, or relative from the repo."""
    cmd = 'bash "%s/loop" --verify "exit 1" --agent "%s" --max 2' % (binfolder.as_posix(), AGENT)
    cwd = repo
    if how == "inside":
        cmd, cwd = 'bash loop --verify "exit 1" --agent "echo y >> %s/src/a.py" --max 2' % repo.as_posix(), binfolder
    r = subprocess.run([BASH, "-c", cmd], cwd=cwd, capture_output=True, text=True, encoding="utf-8")
    return r.returncode, r.stdout + r.stderr


def loop_stops_when_the_table_is_unusable(tmp):
    """A missing, unreadable, garbled or empty lib/tests.sh stops the loop with a sentence that names that file, exit 3,
    and never the 'agent edited a test' sentence (an empty table matched every file)."""
    cases = {"missing": None, "empty file": "", "garbled": "TF_PROTECT=(((\n", "empty table": "TF_PROTECT=''\n",
             "bad regex": "TF_PROTECT='((('\n", "unset": "x=1\n"}
    if os.name != "nt" and os.geteuid() != 0:
        cases["unreadable"] = "TF_PROTECT='x'\n"
    bad = []
    for i, (name, body) in enumerate(cases.items()):
        sub = tmp / str(i)
        sub.mkdir()
        b = kit_copy(sub)
        lib = b / "lib/tests.sh"
        if body is None:
            lib.unlink()
        else:
            lib.write_bytes(body.encode("utf-8"))
            if name == "unreadable":
                lib.chmod(0)
        rc, out = loop_out(b, work_repo(sub))
        if name == "unreadable":
            lib.chmod(0o644)
        if not (rc == 3 and "LOOP_STOP the table of test files" in out and "lib/tests.sh" in out and "verifier edited" not in out):
            bad.append("%s: exit %s, %s" % (name, rc, out.strip()[:200]))
    expect(not bad, "%d case(s) wrong:\n%s" % (len(bad), "\n".join(bad)))
    return "%d spoiled tables" % len(cases)


def loop_finds_the_table_from_any_folder(tmp):
    """The table is read from loop's own folder: started from inside bin (the kit's own repo), from another folder, or through a
    path with a space, a good table protects tests and a source edit is not 'a test edited'."""
    ways = [("kit", "outside"), ("a folder with space", "outside"), ("kit", "inside"), ("a folder with space", "inside")]
    for i, (folder, where) in enumerate(ways):
        sub = tmp / str(i)
        sub.mkdir()
        repo = work_repo(sub)
        (repo / "tests").mkdir()
        (repo / "tests/t.py").write_bytes(b"x\n")
        git(repo, "add", "-A"); git(repo, "commit", "-q", "-m", "t")
        b = kit_copy(repo if where == "inside" else sub, folder)
        if where == "inside":  # git ls-files lists from the folder loop runs in: the protected file must be under it
            (b / "tests").mkdir()
            (b / "tests/t.py").write_bytes(b"x\n")
            git(repo, "add", "-f", "-A"); git(repo, "commit", "-q", "-m", "t2")
        tests_root = b if where == "inside" else repo
        for edited, want_stop in (("src/a.py", False), ("tests/t.py", True)):
            cmd = 'bash %s --verify "exit 1" --agent "echo y >> \\"%s/%s\\"" --max 2' % (
                "loop" if where == "inside" else '"%s/loop"' % b.as_posix(), (repo if edited.startswith("src") else tests_root).as_posix(), edited)
            r = subprocess.run([BASH, "-c", cmd], cwd=b if where == "inside" else repo, capture_output=True, text=True, encoding="utf-8")
            out = r.stdout + r.stderr
            expect(("verifier edited" in out) == want_stop and "the table of test files" not in out and "Not a directory" not in out
                   and "unbound" not in out, "%s/%s editing %s: %s" % (folder, where, edited, out.strip()[:300]))
    return "%d ways to start it" % len(ways)


def guards(b, repo, how, cwd=None, extra=""):
    """Run loop as HOW (a command word: a path or a link) twice, with an agent editing a source file and then a test file:
    returns [(exit, output)] for (src/a.py, tests/t.py)."""
    res = []
    for edited in ("src/a.py", "tests/t.py"):
        cmd = 'bash %s --verify "exit 1" --agent "echo y >> \\"%s/%s\\"" --max 2 %s' % (how, repo.as_posix(), edited, extra)
        r = subprocess.run([BASH, "-c", cmd], cwd=cwd or repo, capture_output=True, text=True, encoding="utf-8")
        res.append((r.returncode, r.stdout + r.stderr))
    return res


def healthy(res):
    """A healthy loop: the source edit is a plain failure (no stop about the table, not 'verifier edited'), the test edit is."""
    (rc1, o1), (rc2, o2) = res
    return (rc1 == 3 and "verifier edited" not in o1 and "the table of test files" not in o1 and "LOOP_STOP stuck: same failure twice" in o1
            and rc2 == 3 and "verifier edited: the agent changed or deleted an existing test (tests/t.py )" in o2)


def test_repo(sub):
    repo = work_repo(sub)
    (repo / "tests").mkdir()
    (repo / "tests/t.py").write_bytes(b"x\n")
    git(repo, "add", "-A"); git(repo, "commit", "-q", "-m", "t")
    return repo


class Skip(Exception):
    """A case that cannot run here: printed as SKIP with the reason and counted in the result line, never as PASS."""


def posix_dir(p):
    """A folder as Git Bash's PATH reads it: cygpath -u where there is one, `/d/x` from `D:/x` otherwise; as is on POSIX."""
    p = p.as_posix()
    if not re.match(r"^[A-Za-z]:/", p):
        return p
    r = subprocess.run([BASH, "-c", 'cygpath -u "$1"', "x", p], capture_output=True, text=True, encoding="utf-8")
    return r.stdout.strip() if r.returncode == 0 and r.stdout.strip().startswith("/") else "/" + p[0].lower() + p[2:]


def loop_through_a_link_reads_the_real_table(tmp):
    """Started through a link to loop (absolute, relative, a link to a link, a bare name on PATH), the table is read beside
    the real file, not beside the link: a link worked on main, where the table was a copy inside loop. On Windows the links are
    the native links Python makes (a copy would hold no lib/tests.sh beside it and fail every way), and PATH gets the folder in
    the form Git Bash reads: `D:/x` in PATH is split at its colon (`D` and `/x`), so the folder is given as `/d/x`. The PATH way
    runs `loop` by name on POSIX; on Windows Git Bash cannot exec a native link ("/usr/bin/env: bad interpreter", CI run
    47436667056), so there it is `bash "$(command -v loop)"`: PATH lookup must still find the link (an empty answer fails the
    way) and the link must still read the real table; that the link is directly executable is proved on POSIX only. The
    Windows form exports PATH first: in `PATH=x bash "$(command -v loop)"` the substitution is expanded BEFORE the prefix
    assignment applies, so it searched the old PATH and gave an empty string (CI run 47470765362: `bash: : No such file`);
    the other five ways ran and passed there, so links work on that runner and no way is skipped."""
    b = kit_copy(tmp)
    repo = test_repo(tmp)
    links = repo / "links dir"  # inside the repo: started from there, git still lists the repo's tests
    (links / "sub").mkdir(parents=True)
    try:
        os.symlink(str(b / "loop"), str(links / "abs"))
    except (OSError, NotImplementedError) as exc:  # Windows without the right to make links: nothing to start through
        raise Skip("no symlinks here: %s" % exc)
    os.symlink(os.path.relpath(str(b / "loop"), str(links / "sub")), str(links / "sub/rel"))
    os.symlink("../abs", str(links / "sub/chain"))
    os.symlink("sub/chain", str(links / "loop"))
    bad = []
    # (how loop is started, the folder it is started from): `bash LINK`, and the link run as a command found on PATH.
    ways = (('bash "%s"' % (links / "abs").as_posix(), repo), ('bash "%s"' % (links / "sub/rel").as_posix(), repo),
            ('bash "%s"' % (links / "sub/chain").as_posix(), repo), ("bash ./loop", links), ("bash loop", links),
            ('export PATH="%s:$PATH"; bash "$(command -v loop)"' % posix_dir(links) if os.name == "nt"
             else 'PATH="%s:$PATH" loop' % posix_dir(links), repo))
    for how, cwd in ways:
        res = []
        for edited in ("src/a.py", "tests/t.py"):
            c = '%s --verify "exit 1" --agent "echo y >> \\"%s/%s\\"" --max 2' % (how, repo.as_posix(), edited)
            r = subprocess.run([BASH, "-c", c], cwd=cwd, capture_output=True, text=True, encoding="utf-8")
            res.append((r.returncode, r.stdout + r.stderr))
        # From the links folder git lists only the files under it (as on main): the table is read, the source edit is not a test.
        ok = healthy(res) if cwd == repo else all(rc == 3 and "the table of test files" not in o and "verifier edited" not in o
                                                  and "LOOP_STOP stuck: same failure twice" in o for rc, o in res)
        if not ok:
            bad.append("%s: %s | %s" % (how, res[0][1].strip()[:200], res[1][1].strip()[:200]))
    expect(not bad, "%d way(s) through a link went wrong:\n%s" % (len(bad), "\n".join(bad)))
    return "%d ways through a link, none skipped (%s): %s" % (len(ways), "native links" if os.name == "nt" else "symlinks",
                                                             "; ".join(h for h, _ in ways).replace(links.as_posix(), "LINKS"))


def an_empty_or_bad_protect_is_refused(tmp):
    """`--protect` is judged like the table: empty, missing, not a pattern, or one that matches an ordinary source path
    (`src/main.c`) is refused naming the option (exit 2, nothing run); never 'the agent changed ... an existing test (src/a.py)'.
    The check follows the parsed option: a --verify VALUE holding the text ' --protect ' does not switch off the table check."""
    b = kit_copy(tmp)
    repo = test_repo(tmp)
    bad = []
    for val in ("''", "'((('", "'a|'", "'|tests/'", "'.*'", "'()'", "'x*'", "'c$'", ""):
        for rc, out in guards(b, repo, '"%s/loop"' % b.as_posix(), extra="--protect " + val):
            if not (rc == 2 and "loop: --protect" in out and "src/main.c" in out and "verifier edited" not in out
                    and "LOOP_FAIL" not in out):
                bad.append("--protect %s: exit %s, %s" % (val or "(no value)", rc, out.strip()[:200]))
    # A good one keeps working, from the option (also as a parallel sub-loop gets it): only what it names is protected.
    res = guards(b, repo, '"%s/loop"' % b.as_posix(), extra="--protect '(^|/)tests/'")
    expect(healthy(res), "a good --protect: %r" % (res,))
    res = guards(b, repo, '"%s/loop"' % b.as_posix(), extra="--protect '^nothing/'")
    expect(res[1][0] == 3 and "verifier edited" not in res[1][1] and "LOOP_STOP stuck" in res[1][1], "--protect names what is protected: %r" % (res,))
    # The table is still checked when ' --protect ' is only text inside another option's value.
    (b / "lib/tests.sh").write_bytes(b"TF_PROTECT=''\n")
    r = subprocess.run([BASH, "-c", 'bash "%s/loop" --verify "false # --protect x" --agent "echo y >> src/a.py" --max 2' % b.as_posix()],
                       cwd=repo, capture_output=True, text=True, encoding="utf-8")
    out = r.stdout + r.stderr
    if not (r.returncode == 3 and "LOOP_STOP the table of test files" in out and "verifier edited" not in out):
        bad.append("a value holding ' --protect ': exit %s, %s" % (r.returncode, out.strip()[:200]))
    expect(not bad, "%d case(s) wrong:\n%s" % (len(bad), "\n".join(bad)))
    return "9 bad values refused, a value holding the option's name does not skip the table"


def a_table_that_matches_everything_is_refused(tmp):
    """A valid pattern that matches every path (`a|`, a trailing `|`, `()`, `.*`) passed a probe fed empty input: the table must
    not match an ordinary source path (`src/main.c`), and the stop sentence says that rule."""
    bad = []
    for i, body in enumerate(("TF_PROTECT='a|'", "TF_PROTECT='(^|/)tests/|'", "TF_PROTECT='()'", "TF_PROTECT='.*'",
                              "TF_PROTECT='(^|/)tests/|c$'", "TF_PROTECT='|'")):
        sub = tmp / str(i)
        sub.mkdir()
        b = kit_copy(sub)
        (b / "lib/tests.sh").write_bytes((body + "\n").encode("utf-8"))
        rc, out = loop_out(b, work_repo(sub))
        if not (rc == 3 and "LOOP_STOP the table of test files" in out and "lib/tests.sh" in out and "src/main.c" in out
                and "verifier edited" not in out and "LOOP_FAIL" not in out):
            bad.append("%s: exit %s, %s" % (body, rc, out.strip()[:200]))
    expect(not bad, "%d table(s) wrong:\n%s" % (len(bad), "\n".join(bad)))
    return "6 match-all tables refused"


def only_the_tables_value_is_taken(tmp):
    """What lib/tests.sh prints while it is read is not the pattern; a table that lost its real names (it no longer matches
    tests/test_x.py, test_x.py, x_test.go, a.spec.ts, which every version of the table protects) stops loop; a TF_PROTECT in
    the environment is not the table."""
    real = (PKG / ".uak/bin/lib/tests.sh").read_bytes()
    cases = [("prints hi, no table", b"echo hi\n", "stop", None),
             ("prints a pattern, no table", b"echo '(^|/)tests/'\n", "stop", None),
             ("lost its names", b"TF_PROTECT='hi'\n", "stop", None),
             ("only tests/", b"TF_PROTECT='(^|/)tests/'\n", "stop", None),
             ("the real table, then prints src", real + b"\necho src\n", "healthy", None),
             ("prints src, then the real table", b"echo src\nprintf 'src\\n' >&2\n" + real, "healthy", None),
             ("missing, a table in the environment", None, "stop", "(^|/)tests/|(^|/)test_[^/]*$|_test\\.[a-z]+$|\\.(test|spec)\\.[a-z]+$")]
    bad = []
    for i, (name, body, want, env) in enumerate(cases):
        sub = tmp / str(i)
        sub.mkdir()
        b = kit_copy(sub)
        lib = b / "lib/tests.sh"
        if body is None:
            lib.unlink()
        else:
            lib.write_bytes(body)
        repo = test_repo(sub)
        e = dict(os.environ, TF_PROTECT=env) if env else None
        res = []
        for edited in ("src/a.py", "tests/t.py"):
            r = subprocess.run([BASH, "-c", 'bash "%s/loop" --verify "exit 1" --agent "echo y >> %s" --max 2' % (b.as_posix(), edited)],
                               cwd=repo, capture_output=True, text=True, encoding="utf-8", env=e)
            res.append((r.returncode, r.stdout + r.stderr))
        if want == "healthy":
            ok = healthy(res)
        else:
            ok = all(rc == 3 and "LOOP_STOP the table of test files" in o and "tests/test_x.py" in o and "verifier edited" not in o
                     and "LOOP_FAIL" not in o for rc, o in res)
        if not ok:
            bad.append("%s: %s | %s" % (name, res[0][1].strip()[:200], res[1][1].strip()[:200]))
    expect(not bad, "%d case(s) wrong:\n%s" % (len(bad), "\n".join(bad)))
    return "%d tables" % len(cases)


TESTS = [case_pairs_never_share_a_fixture, acronym_test_names_are_test_files, one_capital_is_a_prefix_two_are_an_acronym, loop_and_done_protect_the_same_files,
         the_old_names_keep_their_answers, loop_stops_when_the_table_is_unusable, loop_finds_the_table_from_any_folder, loop_through_a_link_reads_the_real_table,
         an_empty_or_bad_protect_is_refused, a_table_that_matches_everything_is_refused, only_the_tables_value_is_taken]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    global PKG, BASH, GIT
    BASH, GIT = resolve_binary("bash"), resolve_binary("git")
    PKG = parser.parse_args().package.resolve()
    failed = skipped = 0
    with tempfile.TemporaryDirectory(prefix="uak acr-") as tmp:
        for i, test in enumerate(TESTS):
            sub = Path(tmp) / str(i)
            sub.mkdir()
            try:
                print("PASS %s (%s)" % (test.__name__, test(sub)))
            except Skip as why:
                skipped += 1
                print("SKIP %s (%s)" % (test.__name__, why))
            except Exception as exc:  # noqa: BLE001
                failed += 1
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:2500]))
    print("TEST_NAMES_ACRONYMS_RESULT %s failed=%d skipped=%d" % ("PASS" if not failed else "FAIL", failed, skipped))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
