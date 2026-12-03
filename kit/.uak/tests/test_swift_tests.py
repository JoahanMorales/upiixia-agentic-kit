#!/usr/bin/env python3
"""UAK-256: a Swift test is a test, and a failed Swift build is not a red.
Why (the maintainer's iPhone project on v6.9.0, study of 2026-12-03): tests.sh knew no Swift test, so `uak done` said the
branch did not add the named tests, "tests only grow" protected nothing, and `uak red` recorded RED_OK when the build failed.
The kit reads names and output, it does not compile: the logs below are text, in the shape the sources document
(swift-corelibs-xctest Tests/Functional, swift-testing Event.HumanReadableOutputRecorder, SwiftPM SwiftTestCommand)."""
import argparse
import subprocess
import tempfile
from pathlib import Path

from test_hack import expect, resolve_binary

PKG = Path(__file__).resolve().parents[2]
BASH = GIT = None


def sh(script, cwd=None):
    r = subprocess.run([BASH, "-c", ". '%s/.uak/bin/lib/tests.sh'; %s" % (PKG.as_posix(), script)], cwd=cwd,
                       capture_output=True, text=True, encoding="utf-8")
    return r.stdout


def git(repo, *args):
    subprocess.run([GIT, "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t", *args], check=True,
                   capture_output=True)


def repo_with(tmp, name, files, change):
    """A repo whose main holds `files`; `change(repo)` edits the worktree, which is committed on a branch."""
    repo = tmp / name
    repo.mkdir()
    git(repo, "init", "-q", "-b", "main")
    for rel, text in files.items():
        p = repo / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(text.encode("utf-8"))
    git(repo, "add", "-A"); git(repo, "commit", "-q", "-m", "base")
    git(repo, "checkout", "-q", "-b", "feat")
    change(repo)
    git(repo, "add", "-A"); git(repo, "commit", "-q", "-m", "work")
    return repo


def findings(repo):
    return sh('d=$(mktemp -d); tf_findings "%s" main...feat "$d"; rm -rf "$d"' % repo.as_posix())


def missing(repo, names):
    return [x for x in sh('tf_missing_names "%s" main...feat "%s"' % (repo.as_posix(), names)).splitlines() if x]


def kind(tmp, text):
    log = tmp / "log.txt"
    log.write_bytes(text.encode("utf-8"))
    return sh('tf_red_kind "%s"' % log.as_posix()).strip()


XC = "import XCTest\nfinal class CartTests: XCTestCase {\n    func testTotal() {\n        XCTAssertEqual(total([2, 2]), 4)\n    }\n}\n"
ST = "import Testing\n@Suite struct CartSuite {\n    @Test func emptyCartTotalsZero() {\n        #expect(total([]) == 0)\n    }\n}\n"


def swift_test_files_are_tests(tmp):
    """A file under Tests/ or named *Tests.swift is a test file: deleting or weakening it is refused."""
    base = {"Tests/AppTests/CartTests.swift": XC, "Tests/AppTests/Helpers.swift": "func helper() {}\n", "MyAppTests/PriceTests.swift": XC,
            "Sources/App/Cart.swift": "func total(_ x: [Int]) -> Int { 0 }\n"}

    def change(repo):
        (repo / "Tests/AppTests/CartTests.swift").unlink()
        (repo / "Tests/AppTests/Helpers.swift").unlink()
        (repo / "MyAppTests/PriceTests.swift").write_bytes((XC.replace("4)", "5)")).encode("utf-8"))
        (repo / "Sources/App/Cart.swift").unlink()
    out = findings(repo_with(tmp, "protect", base, change))
    expect("Tests/AppTests/CartTests.swift: an existing test file was deleted" in out, out)
    expect("Tests/AppTests/Helpers.swift: an existing test file was deleted" in out, "a file under Tests/: " + out)
    expect("MyAppTests/PriceTests.swift: 1 existing test or assertion line(s) changed" in out, "a *Tests.swift file: " + out)
    expect("Cart.swift" not in out, "Sources/ is not a test: " + out)
    return "Tests/ folder and *Tests.swift"


def xctest_and_swift_testing_names_count(tmp):
    """A `Tests:` name matches `func testX` and `@Test func x`, as it matches a Python def; dropping one is a change."""
    def add(repo):
        (repo / "Tests/AppTests").mkdir(parents=True)
        (repo / "Tests/AppTests/CartTests.swift").write_bytes((XC + ST).encode("utf-8"))
    repo = repo_with(tmp, "names", {"README.md": "x\n"}, add)
    got = missing(repo, "total, empty cart totals zero, adds an item")
    expect(got == ["adds an item"], "only the name no test has is missing: %r" % got)

    def backtick(repo):
        (repo / "Tests").mkdir()
        (repo / "Tests/CartTests.swift").write_bytes(("@Test func `places order when stock is enough`() {}\n").encode("utf-8"))
    got = missing(repo_with(tmp, "tick", {"README.md": "x\n"}, backtick), "places order when stock is enough")
    expect(got == [], "a Swift Testing backtick name matches as words: %r" % got)

    def drop(repo):
        (repo / "Tests/CartTests.swift").write_bytes((XC.replace("    func testTotal() {\n        XCTAssertEqual(total([2, 2]), 4)\n    }\n", "") + "").encode("utf-8"))
    out = findings(repo_with(tmp, "drop", {"Tests/CartTests.swift": XC + ST}, drop))
    expect("func testTotal" in out and "changed or removed" in out, "a removed `func test…` is a lost test: " + out)

    def drop2(repo):
        (repo / "Tests/CartTests.swift").write_bytes((XC).encode("utf-8"))
    out = findings(repo_with(tmp, "drop2", {"Tests/CartTests.swift": XC + ST}, drop2))
    expect("@Test func emptyCartTotalsZero" in out, "a removed `@Test` is a lost test: " + out)
    return "XCTest, @Test, backticks, removals"


COMPILE = """/work/Tests/AppTests/CartTests.swift:12:9: error: cannot find 'total' in scope
        XCTAssertEqual(total([2, 2]), 4)
        ^~~~~
error: fatalError
"""


def a_swift_build_failure_is_a_wrong_red(tmp):
    """A build failure says nothing about behavior, even when the compiler echoes the XCTAssert line it choked on."""
    logs = {
        "swift scope": COMPILE,
        "no member": "/w/Tests/CartTests.swift:9:30: error: value of type 'Cart' has no member 'discount'\n    XCTAssertEqual(cart.discount, 3)\n",
        "no module": "/w/Tests/AppTests/CartTests.swift:1:8: error: no such module 'Nope'\nerror: no such module 'Nope'\n",
        "swiftpm new": "Building for debugging...\nerror: Build failed\n",
        "xcodebuild": "/w/Tests/CartTests.swift:3:9: error: cannot find 'total' in scope\n** BUILD FAILED **\n",
        "xcodebuild test": "Testing failed:\n\t'Cart' is unavailable\n** TEST BUILD FAILED **\n",
        "no target": "error: no tests found; create a target in the 'Tests' directory\n",
    }
    for name, text in logs.items():
        got = kind(tmp, text)
        expect(got.startswith("wrong "), "%s must be a wrong red, got %r" % (name, got))
    return "%d logs" % len(logs)


def an_xctest_assertion_is_a_right_red(tmp):
    """The assertion failures of XCTest (Linux and Apple) and of Swift Testing are right reds."""
    logs = {
        "linux xctest": "Test Case 'CartTests.testTotal' started at 2026-12-03 10:00:00.000\n"
                        "/w/Tests/CartTests.swift:4: error: CartTests.testTotal : XCTAssertEqual failed: (\"0\") is not equal to (\"4\") - \n"
                        "Test Case 'CartTests.testTotal' failed (0.001 seconds)\n",
        "apple xctest": "/w/Tests/CartTests.swift:4: error: -[CartTests testTotal] : XCTAssertEqual failed: (\"0\") is not equal to (\"4\")\n"
                        "Test Case '-[CartTests testTotal]' failed (0.002 seconds).\n** TEST FAILED **\n",
        "xctfail only": "Test Case '-[CartTests testTotal]' failed (0.002 seconds).\n",
        "swift testing": "✘ Test emptyCartTotalsZero() recorded an issue at CartTests.swift:4:9: Expectation failed: (total([]) → 1) == 0\n"
                         "✘ Test run with 1 test in 1 suite failed after 0.001 seconds with 1 issue.\n",
    }
    for name, text in logs.items():
        got = kind(tmp, text)
        expect(got.startswith("right "), "%s must be a right red, got %r" % (name, got))
    # A build failure that also prints a test summary stays wrong, and the echoed source line is not an assertion.
    got = kind(tmp, COMPILE)
    expect(got.startswith("wrong "), got)
    return "%d logs" % len(logs)


def contests_swift_is_not_a_test(tmp):
    """Contests.swift is a source file, and tests/ keeps its meaning."""
    def change(repo):
        (repo / "Sources/Contests.swift").unlink()
        (repo / "tests/test_a.py").unlink()
    out = findings(repo_with(tmp, "contests", {"Sources/Contests.swift": "func testing() {}\n", "tests/test_a.py": "def test_a():\n    assert 1\n"}, change))
    expect("Contests.swift" not in out, "Contests.swift is not a test file: " + out)
    expect("tests/test_a.py: an existing test file was deleted" in out, "tests/ keeps its meaning: " + out)
    return "Contests.swift ignored, tests/ kept"


TESTS = [swift_test_files_are_tests, xctest_and_swift_testing_names_count, a_swift_build_failure_is_a_wrong_red,
         an_xctest_assertion_is_a_right_red, contests_swift_is_not_a_test]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    global PKG, BASH, GIT
    BASH, GIT = resolve_binary("bash"), resolve_binary("git")
    PKG = parser.parse_args().package.resolve()
    failed = 0
    with tempfile.TemporaryDirectory(prefix="uak swift-") as tmp:
        for i, test in enumerate(TESTS):
            sub = Path(tmp) / str(i)
            sub.mkdir()
            try:
                print("PASS %s (%s)" % (test.__name__, test(sub)))
            except Exception as exc:  # noqa: BLE001
                failed += 1
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:2500]))
    print("SWIFT_TESTS_RESULT %s" % ("PASS" if not failed else "FAIL"))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
