#!/usr/bin/env python3
"""UAK-318: `APITest.swift`, `UITest.kt` and `DBTest.java` are test files, and `uak loop` protects what `done` protects.
Why (review of UAK-297, 2026-12-04): TF_PROTECT read `[a-z0-9]Tests?\\.(swift|java|kt)$`, so an acronym before `Test` (an
uppercase letter) made the name a non-test: "tests only grow" did not guard it and `uak red` did not look in it. `loop` kept a
shorter copy of the table with no Swift, Java or Kotlin names at all. Now `loop` reads TF_PROTECT from lib/tests.sh.
OLD_PROTECT below is main's table (before this task), kept as data: the widening may add names, never lose one."""
import argparse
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
    """The table `loop` uses: its own `protect=` line, run on its own (so a copy and a sourced table both read true)."""
    src = (PKG / ".uak/bin/loop").read_text(encoding="utf-8").splitlines()
    line = [x for x in src if x.startswith("protect=")]
    expect(len(line) == 1, "loop must set protect= on exactly one line, found %d" % len(line))
    return run('cd "%s/.uak/bin" && set -u && %s; printf "%%s" "$protect"' % (PKG.as_posix(), line[0].replace('"${0%/*}', '"."').replace("${0%/*}", ".")))


def git(repo, *args):
    subprocess.run([GIT, "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t", *args], check=True, capture_output=True)


def done_says(tmp, names):
    """What `uak done`'s guard says: delete each name on a branch; tf_findings names the test files it sees deleted."""
    repo = tmp / "done"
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
    loses one either; the widening adds only names with an uppercase letter or digit right before Test(s) in .swift/.java/.kt."""
    names = generated_names() + EXTRA_OLD
    t = table_of(tmp, {"old": OLD_PROTECT, "new": new_table(), "oldloop": OLD_LOOP, "loop": loop_table()}, names)
    lost = sorted(t["old"] - t["new"])
    expect(not lost, "%d name(s) were tests on main and are not now, e.g. %s" % (len(lost), lost[:5]))
    lost = sorted(t["oldloop"] - t["loop"])
    expect(not lost, "loop lost %d name(s), e.g. %s" % (len(lost), lost[:5]))
    added = sorted(t["new"] - t["old"])
    odd = [n for n in added if not n.endswith((".swift", ".java", ".kt")) or "Test" not in n]
    expect(not odd, "the table grew beyond Swift/Java/Kotlin Test names: %s" % odd[:5])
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


TESTS = [acronym_test_names_are_test_files, loop_and_done_protect_the_same_files, the_old_names_keep_their_answers]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    global PKG, BASH, GIT
    BASH, GIT = resolve_binary("bash"), resolve_binary("git")
    PKG = parser.parse_args().package.resolve()
    failed = 0
    with tempfile.TemporaryDirectory(prefix="uak acr-") as tmp:
        for i, test in enumerate(TESTS):
            sub = Path(tmp) / str(i)
            sub.mkdir()
            try:
                print("PASS %s (%s)" % (test.__name__, test(sub)))
            except Exception as exc:  # noqa: BLE001
                failed += 1
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:2500]))
    print("TEST_NAMES_ACRONYMS_RESULT %s" % ("PASS" if not failed else "FAIL"))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
