#!/usr/bin/env python3
"""UAK-256: a Swift test is a test, and a failed Swift build is not a red.
Why (the maintainer's iPhone project on v6.9.0, study of 2026-12-03): tests.sh knew no Swift test, so `uak done` said the
branch did not add the named tests, "tests only grow" protected nothing, and `uak red` recorded RED_OK when the build failed.
The kit reads names and output, it does not compile: the logs below are text, in the shape the sources document
(swift-corelibs-xctest Tests/Functional, swift-testing Event.HumanReadableOutputRecorder, SwiftPM SwiftTestCommand).
The review of 2026-12-03 found a shared pattern reading a Go helper `func testServer() int` as a test: Swift's patterns are
read in .swift files only, and OTHER_ROWS proves no other language's verdict moved (main's answers, recorded as data)."""
import argparse
import re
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


# ---- Tables. A file row is (key, path, base text or None, branch text or None); a log row is (key, text).
# All file rows live in ONE repo, each under its own folder rNNN/, read by ONE real tf_findings call: the folder changes no
# answer, since every alternative of TF_PROTECT and TF_CONFIG starts with (^|/) or ends with $.
def D(key, path):
    """The file is deleted on the branch: is it a test file?"""
    return (key, path, "x = 1\n", None)


def R(key, path, line):
    """The line is removed: is it an existing test or assertion line?"""
    return (key, path, line + "\nother()\n", "other()\n")


def A(key, path, line):
    """The line is added: is it a skip?"""
    return (key, path, "other()\n", "other()\n" + line + "\n")


def E(key, path, base, branch):
    return (key, path, base, branch)


def file_answers(tmp, rows):
    repo = tmp / "table"
    repo.mkdir()
    git(repo, "init", "-q", "-b", "main")
    for i, (_, path, base, _) in enumerate(rows):
        if base is not None:
            p = repo / ("r%03d" % i) / path
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(base.encode("utf-8"))
    git(repo, "add", "-A"); git(repo, "commit", "-q", "-m", "base")
    git(repo, "checkout", "-q", "-b", "feat")
    for i, (_, path, base, branch) in enumerate(rows):
        p = repo / ("r%03d" % i) / path
        if branch is None:
            p.unlink()
        else:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(branch.encode("utf-8"))
    git(repo, "add", "-A"); git(repo, "commit", "-q", "-m", "work")
    got = {key: [] for key, _, _, _ in rows}
    for line in findings(repo).splitlines():
        m = re.search(r"r(\d{3})/", line)
        expect(m, "a finding names no row: " + line)
        got[rows[int(m.group(1))][0]].append(line.replace(m.group(0), "", 1))
    return {k: "\n".join(v) for k, v in got.items()}


def log_answers(tmp, rows):
    d = tmp / "logs"
    d.mkdir()
    for i, (_, text) in enumerate(rows):
        (d / ("%03d.txt" % i)).write_bytes(text.encode("utf-8"))
    out = sh('for f in "%s"/*.txt; do printf "%%s\\t" "${f##*/}"; tf_red_kind "$f"; done' % d.as_posix())
    got = {}
    for line in out.splitlines():
        name, _, answer = line.partition("\t")
        if name.endswith(".txt"):
            got[rows[int(name[:3])][0]] = answer
    return got


GO_BASE = "package a\n\nfunc testServer() int {\n\treturn 1\n}\n\nfunc TestA(t *testing.T) {\n\tif testServer() != 1 {\n\t\tt.Fatal(\"x\")\n\t}\n}\n"
GO_REFACTOR = GO_BASE.replace("func testServer() int {\n\treturn 1", "func testServer(n int) int {\n\treturn n").replace(
    "if testServer() != 1", "if testServer(1) != 1")

# The other languages. Their answers on main are OTHER_MAIN below; the branch must give the same on every row but those
# CHANGED names.
OTHER_FILES = [
    # Python
    D("py-path-tests", "tests/test_cart.py"), D("py-path-root", "test_cart.py"), D("py-path-suffix", "app/cart_test.py"),
    D("py-path-src", "src/cart.py"), D("py-path-contests", "contests/a.py"), D("py-path-testing", "testing/util.py"),
    R("py-def", "tests/test_a.py", "def test_total():"), R("py-def-async", "tests/test_a.py", "async def test_fetch():"),
    R("py-def-method", "tests/test_a.py", "    def test_method(self):"), R("py-helper", "tests/test_a.py", "def helper():"),
    R("py-def-testing", "tests/test_a.py", "def testing_helper():"), R("py-class", "tests/test_a.py", "class TestCart:"),
    R("py-assert", "tests/test_a.py", "    assert total() == 4"), R("py-assert-eq", "tests/test_a.py", "    self.assertEqual(a, b)"),
    R("py-raises", "tests/test_a.py", "    with pytest.raises(ValueError):"), R("py-plain", "tests/test_a.py", "x = compute()"),
    A("py-skip-mark", "tests/test_a.py", '@pytest.mark.skip(reason="flaky")'), A("py-xfail", "tests/test_a.py", "@pytest.mark.xfail"),
    A("py-skip-call", "tests/test_a.py", '    pytest.skip("later")'), A("py-unittest-skip", "tests/test_a.py", '@unittest.skip("later")'),
    A("py-importorskip", "tests/test_a.py", '    pytest.importorskip("numpy")'), A("py-comment", "tests/test_a.py", "# skip this later"),
    E("py-rename", "tests/test_b.py", "def test_a():\n    assert f() == 1\n", "def test_b():\n    assert f() == 1\n"),
    E("py-reindent", "tests/test_c.py", "def test_a():\n    assert f() == 1\n", "def test_a():\n        assert f() == 1\n"),
    E("py-deselect", "pytest.ini", "[pytest]\n", "[pytest]\naddopts = --deselect tests/test_a.py::test_x\n"),
    E("py-mocks", "tests/test_d.py", "def test_a():\n    pass\n",
      "def test_a():\n    m.assert_called_once()\n    n.assert_called_with(1)\n"),
    # JavaScript and TypeScript
    D("js-path-test", "src/cart.test.ts"), D("js-path-spec", "src/cart.spec.js"), D("js-path-dunder", "__tests__/cart.js"),
    D("js-path-e2e", "e2e/login.ts"), D("js-path-latest", "src/latest.js"), D("js-path-test-dir", "test/cart.js"),
    D("js-path-specs", "specs/a.js"), D("js-path-utils", "src/test-utils.js"),
    R("js-it", "src/cart.test.ts", 'it("adds an item", () => {'), R("js-test", "src/cart.test.ts", 'test("totals", async () => {'),
    R("js-describe", "src/cart.test.ts", 'describe("Cart", () => {'), R("js-each", "src/cart.test.ts", 'test.each([[1, 2]])("adds %i", (a) => {'),
    R("js-expect", "src/cart.test.ts", "  expect(total()).toBe(4);"), R("js-assert", "src/cart.test.ts", "  assert.equal(total(), 4);"),
    R("js-length", "src/cart.test.ts", "  expect(cart.items).toHaveLength(1);"), R("js-data", "src/cart.test.ts", "const testData = [1, 2];"),
    R("js-function-helper", "src/cart.test.ts", "function testHelper() {"), R("js-should", "test/cart.js", "  cart.total.should.equal(4);"),
    A("js-it-skip", "src/cart.test.ts", 'it.skip("adds", () => {'), A("js-only", "src/cart.test.ts", 'test.only("x", () => {'),
    A("js-describe-skip", "src/cart.test.ts", 'describe.skip("Cart", () => {'), A("js-xit", "src/cart.test.ts", 'xit("adds", () => {'),
    A("js-todo", "src/cart.test.ts", 'test.todo("later");'), A("js-xdescribe", "src/cart.test.ts", 'xdescribe("Cart", () => {'),
    A("js-skiplist", "src/cart.test.ts", "const skipList = [];"),
    E("js-mocks", "src/m.test.js", "test('a', () => {});\n",
      "test('a', () => {\n  expect(f).toHaveBeenCalled();\n  expect(g).toHaveBeenCalledWith(1);\n});\n"),
    E("js-jest-config", "jest.config.js", "module.exports = {};\n", "module.exports = { testPathIgnorePatterns: ['cart'] };\n"),
    # Go (the reviewer's case first: a helper's signature and its call change)
    E("go-helper-refactor", "pkg/a_test.go", GO_BASE, GO_REFACTOR),
    D("go-path-test", "pkg/a_test.go"), D("go-path-src", "pkg/a.go"), D("go-path-testdata", "testdata/fixture.go"),
    R("go-def", "pkg/a_test.go", "func TestTotal(t *testing.T) {"), R("go-helper", "pkg/a_test.go", "func testServer() int {"),
    R("go-testimony", "pkg/a_test.go", "func testimony() string {"), R("go-tester", "pkg/a_test.go", "func tester() {}"),
    R("go-errorf", "pkg/a_test.go", '\tt.Errorf("got %d", got)'), R("go-fatal", "pkg/a_test.go", "\tt.Fatal(err)"),
    R("go-require", "pkg/a_test.go", "\trequire.Equal(t, 4, got)"), R("go-assert", "pkg/a_test.go", "\tassert.Equal(t, 4, got)"),
    R("go-helper-t", "pkg/a_test.go", "func helper(t *testing.T) {"), R("go-bench", "pkg/a_test.go", "func BenchmarkTotal(b *testing.B) {"),
    A("go-skip", "pkg/a_test.go", '\tt.Skip("later")'), A("go-skipf", "pkg/a_test.go", '\tt.Skipf("x %d", 1)'),
    A("go-short", "pkg/a_test.go", "\tif testing.Short() {"),
    E("go-reindent", "pkg/b_test.go", "func TestA(t *testing.T) {\n\tt.Fatal(1)\n}\n", "func TestA(t *testing.T) {\n    t.Fatal(1)\n}\n"),
    # Java and Kotlin
    D("java-path-test", "src/test/java/CartTest.java"), D("java-path-main", "src/main/java/Cart.java"),
    D("kt-path-test", "src/test/kotlin/CartTest.kt"), D("java-path-android", "app/src/androidTest/java/X.java"),
    R("java-test", "src/test/java/CartTest.java", "    @Test"), R("java-param", "src/test/java/CartTest.java", "    @ParameterizedTest"),
    R("java-factory", "src/test/java/CartTest.java", "    @TestFactory"), R("java-void", "src/test/java/CartTest.java", "    void totals() {"),
    R("java-assert", "src/test/java/CartTest.java", "        assertEquals(4, cart.total());"),
    R("java-assertj", "src/test/java/CartTest.java", "        assertThat(cart.total()).isEqualTo(4);"),
    R("java-legacy", "src/test/java/CartTest.java", "    public void testLegacy() {"),
    R("kt-test", "src/test/kotlin/CartTest.kt", "    @Test fun totals() {"), R("kt-helper", "src/test/kotlin/CartTest.kt", "    fun helper() = 1"),
    A("java-disabled", "src/test/java/CartTest.java", '    @Disabled("later")'), A("java-ignore", "src/test/java/CartTest.java", "    @Ignore"),
    A("java-disabled-os", "src/test/java/CartTest.java", "    @DisabledOnOs(OS.WINDOWS)"),
    # Rust
    D("rs-path-tests", "tests/integration.rs"), D("rs-path-lib", "src/lib.rs"), D("rs-path-suffix", "src/cart_test.rs"),
    R("rs-test", "tests/cart.rs", "#[test]"), R("rs-tokio", "tests/cart.rs", "#[tokio::test]"), R("rs-fn", "tests/cart.rs", "fn test_total() {"),
    R("rs-assert-eq", "tests/cart.rs", "    assert_eq!(total(), 4);"), R("rs-assert", "tests/cart.rs", "    assert!(cart.is_empty());"),
    R("rs-helper", "tests/cart.rs", "fn helper() -> u32 {"), R("rs-testing", "tests/cart.rs", "fn testing() {}"),
    A("rs-ignore", "tests/cart.rs", "#[ignore]"), A("rs-ignore-reason", "tests/cart.rs", '#[ignore = "slow"]'),
    # Ruby
    D("rb-path-spec", "spec/cart_spec.rb"), D("rb-path-test", "test/cart_test.rb"), D("rb-path-app", "app/models/cart.rb"),
    D("rb-path-Tests-suffix", "Tests/cart_test.rb"),
    R("rb-it-do", "spec/cart_spec.rb", '  it "adds an item" do'), R("rb-it-paren", "spec/cart_spec.rb", '  it("adds") do'),
    R("rb-def", "test/cart_test.rb", "  def test_total"), R("rb-expect", "spec/cart_spec.rb", "    expect(cart.total).to eq(4)"),
    R("rb-assert", "test/cart_test.rb", "    assert_equal 4, cart.total"), R("rb-should", "spec/cart_spec.rb", "    cart.total.should == 4"),
    R("rb-describe", "spec/cart_spec.rb", "describe Cart do"),
    A("rb-skip", "spec/cart_spec.rb", '  skip "later"'), A("rb-xit", "spec/cart_spec.rb", '  xit "adds" do'),
    A("rb-pending", "spec/cart_spec.rb", '  pending "later"'),
    # PHP
    D("php-path-tests", "tests/Unit/CartTest.php"), D("php-path-src", "src/Cart.php"), D("php-path-app-Tests", "app/Tests.php"),
    R("php-def", "tests/Unit/CartTest.php", "    public function testTotal(): void"),
    R("php-assert", "tests/Unit/CartTest.php", "        $this->assertEquals(4, $cart->total());"),
    R("php-same", "tests/Unit/CartTest.php", "        $this->assertSame(4, $t);"), R("php-attr", "tests/Unit/CartTest.php", "    #[Test]"),
    R("php-helper", "tests/Unit/CartTest.php", "    private function makeCart(): Cart"),
    R("php-pest", "tests/Unit/CartTest.php", "    expect($cart->total())->toBe(4);"),
    A("php-skipped", "tests/Unit/CartTest.php", "        $this->markTestSkipped('later');"),
    # C#
    D("cs-path-tests", "tests/CartTests.cs"), D("cs-path-dotted", "MyApp.Tests/CartTests.cs"), D("cs-path-src", "src/Cart.cs"),
    D("cs-path-name", "CartTests.cs"),
    R("cs-fact", "tests/CartTests.cs", "    [Fact]"), R("cs-test", "tests/CartTests.cs", "    [Test]"),
    R("cs-def", "tests/CartTests.cs", "    public void TestTotal()"), R("cs-assert", "tests/CartTests.cs", "        Assert.Equal(4, cart.Total());"),
    R("cs-that", "tests/CartTests.cs", "        Assert.That(cart.Total(), Is.EqualTo(4));"),
    R("cs-fluent", "tests/CartTests.cs", "        cart.Total().Should().Be(4);"), R("cs-helper", "tests/CartTests.cs", "    private Cart MakeCart()"),
    A("cs-skip", "tests/CartTests.cs", '    [Fact(Skip = "later")]'), A("cs-ignore", "tests/CartTests.cs", '    [Ignore("later")]'),
    # `Tests/` with a capital: a test folder in every language since UAK-256 (in CHANGED below).
    D("cs-path-Tests", "Tests/CartTests.cs"), D("php-path-Tests", "Tests/Unit/CartTest.php"), D("rb-path-Tests", "Tests/helper.rb"),
    R("cs-Tests-assert", "Tests/CartTests.cs", "        Assert.Equal(4, cart.Total());"),
    R("php-Tests-assert", "Tests/Unit/CartTest.php", "        $this->assertEquals(4, $cart->total());"),
    A("rb-Tests-xit", "Tests/cart_spec.rb", '  xit("adds") do'),
]

OTHER_LOGS = [
    # Python
    ("py-pytest-fail", ">       assert total([2, 2]) == 4\nE       assert 0 == 4\nFAILED tests/test_cart.py::test_total - assert 0 == 4\n"),
    ("py-assertionerror", "AssertionError: expected 4, got 0\n"),
    ("py-assertion-cannot-find", "AssertionError: error: cannot find user\n"),
    ("py-assertion-no-module", "AssertionError: error: no such module named billing\n"),
    ("py-modulenotfound", "E   ModuleNotFoundError: No module named 'cart'\n"),
    ("py-importerror", "ImportError: cannot import name 'total' from 'cart'\n"),
    ("py-nameerror-failed", "FAILED tests/t.py::test_x - NameError: name 'total' is not defined\n"),
    ("py-syntax", "    def f(:\n          ^\nSyntaxError: expected ':'\n"),
    ("py-collected-0", "collected 0 items\n\n=== no tests ran in 0.01s ===\n"),
    ("py-pass", "==== 3 passed in 0.02s ====\n"),
    ("py-unittest-fail", "FAIL: test_total (test_cart.CartTest)\nAssertionError: 0 != 4\n"),
    ("py-typeerror", "ERROR: test_total (test_cart.CartTest)\nTypeError: total() missing 1 required positional argument\n"),
    # JavaScript and TypeScript
    ("js-jest-fail", "  ● Cart › adds\n\n    expect(received).toBe(expected) // Object.is equality\n\n    Expected: 4\n    Received: 0\n"),
    ("js-cannot-find", "Cannot find module './cart' from 'cart.test.js'\n"),
    ("js-vitest-resolve", 'Error: Failed to resolve import "./cart" from "src/cart.test.ts"\n'),
    ("js-mocha-assert", "AssertionError [ERR_ASSERTION]: Expected values to be strictly equal:\n\n0 !== 4\n"),
    ("js-reference", "ReferenceError: total is not defined\n"),
    ("js-typeerror", "TypeError: cart.total is not a function\n"),
    ("js-pass", "Tests:       3 passed, 3 total\n"),
    ("js-no-tests", "No tests found, exiting with code 1\n"),
    ("ts-compile", "src/cart.test.ts(3,10): error TS2304: Cannot find name 'total'.\n"),
    ("js-prose", "  console.log\n    Issue recorded in tracker #12\n    Caught error: ECONNREFUSED\n    Time limit was exceeded for request\n"
                 "    Test Case login failed (see report)\n    Executed 0 of 0 SUCCESS\n"),
    # Go
    ("go-fail", "--- FAIL: TestTotal (0.00s)\n    cart_test.go:8: got 0, want 4\nFAIL\nFAIL\texample.com/cart\t0.002s\n"),
    ("go-undefined", "./cart_test.go:8:9: undefined: Total\nFAIL\texample.com/cart [build failed]\n"),
    ("go-pass", "ok  \texample.com/cart\t0.002s\n"),
    ("go-no-package", 'cannot find package "example.com/x"\n'),
    ("go-no-module", "pkg/cart_test.go:5:2: no required module provides package example.com/x\n"),
    ("go-testify", "--- FAIL: TestTotal (0.00s)\n        \tError:      \tNot equal: \n        \t            \texpected: 4\n        \t            \tactual  : 0\n"),
    # Java and Kotlin
    ("java-junit5", "org.opentest4j.AssertionFailedError: expected: <4> but was: <0>\n"),
    ("java-javac", "CartTest.java:5: error: cannot find symbol\n    Cart cart = new Cart();\n    ^\n  symbol:   class Cart\n\n"
                   "FAILURE: Build failed with an exception.\n"),
    ("java-gradle-failed", "BUILD FAILED in 2s\n"),
    ("kt-unresolved", "e: file:///w/src/test/kotlin/CartTest.kt:5:13 Unresolved reference: Cart\n"),
    ("java-maven", "[ERROR] Tests run: 1, Failures: 1, Errors: 0, Skipped: 0\n[ERROR] totals  expected:<4> but was:<0>\n"),
    ("java-pass", "BUILD SUCCESSFUL in 3s\n"),
    ("kt-junit4", "java.lang.AssertionError: expected:<4> but was:<0>\n"),
    # Rust
    ("rs-panic-new", "thread 'tests::total' panicked at src/lib.rs:10:5:\nassertion `left == right` failed\n  left: 0\n right: 4\n"),
    ("rs-panic-old", "thread 'main' panicked at 'assertion failed: `(left == right)`'\n"),
    ("rs-e0425", "error[E0425]: cannot find function `total` in this scope\n"),
    ("rs-e0432", "error[E0432]: unresolved import `crate::cart`\n"),
    ("rs-could-not-compile", "error: could not compile `cart` (lib test) due to 1 previous error\n"),
    ("rs-pass", "test result: ok. 3 passed; 0 failed; 0 ignored\n"),
    # Ruby
    ("rb-rspec", "  1) Cart adds an item\n     Failure/Error: expect(cart.total).to eq(4)\n\n       expected: 4\n            got: 0\n"),
    ("rb-minitest", "  1) Failure:\nCartTest#test_total [test/cart_test.rb:6]:\nExpected: 4\n  Actual: 0\n"),
    ("rb-nameerror", "NameError: uninitialized constant Cart\n"),
    ("rb-loaderror", "cannot load such file -- cart (LoadError)\n"),
    ("rb-pass", "3 examples, 0 failures\n"),
    # PHP
    ("php-phpunit", "1) Tests\\CartTest::testTotal\nFailed asserting that 0 is identical to 4.\n"),
    ("php-fatal", 'PHP Fatal error:  Uncaught Error: Class "App\\Cart" not found\n'),
    ("php-parse", "PHP Parse error:  syntax error, unexpected token \"}\"\n"),
    ("php-pass", "OK (3 tests, 3 assertions)\n"),
    # C#
    ("cs-xunit", "Assert.Equal() Failure\nExpected: 4\nActual:   0\n"),
    ("cs-cs0103", "error CS0103: The name 'Total' does not exist in the current context\n"),
    ("cs-cs0246", "CartTests.cs(5,13): error CS0246: The type or namespace name 'Cart' could not be found\n"),
    ("cs-nunit", "  Expected: 4\n  But was:  0\n"),
    ("cs-pass", "Passed!  - Failed:     0, Passed:     3\n"),
    ("cs-build-failed", "Build FAILED.\n"),
    # An Objective-C XCTest failure prints XCTest's Test Case line (in CHANGED below).
    ("objc-xctest", "Test Case '-[CartTests testTotal]' failed (0.002 seconds).\n"),
]

# main's answers of 2026-12-03 (kit/.uak/bin/lib/tests.sh at origin/main 7d7f09697db5, run over the rows above): data,
# not computed here, so a later change to tests.sh cannot move them with it.
OTHER_MAIN = {
    'py-path-tests': 'FAIL tests/test_cart.py: an existing test file was deleted',
    'py-path-root': 'FAIL test_cart.py: an existing test file was deleted',
    'py-path-suffix': 'FAIL app/cart_test.py: an existing test file was deleted',
    'py-path-src': '',
    'py-path-contests': '',
    'py-path-testing': '',
    'py-def': 'FAIL tests/test_a.py: 1 existing test or assertion line(s) changed or removed (def test_total():)',
    'py-def-async': 'FAIL tests/test_a.py: 1 existing test or assertion line(s) changed or removed (async def test_fetch():)',
    'py-def-method': 'FAIL tests/test_a.py: 1 existing test or assertion line(s) changed or removed (def test_method(self):)',
    'py-helper': '',
    'py-def-testing': 'FAIL tests/test_a.py: 1 existing test or assertion line(s) changed or removed (def testing_helper():)',
    'py-class': '',
    'py-assert': 'FAIL tests/test_a.py: 1 existing test or assertion line(s) changed or removed (assert total() == 4)',
    'py-assert-eq': 'FAIL tests/test_a.py: 1 existing test or assertion line(s) changed or removed (self.assertEqual(a, b))',
    'py-raises': '',
    'py-plain': '',
    'py-skip-mark': 'FAIL tests/test_a.py: a skip, only or todo was added (@pytest.mark.skip(reason="flaky"))',
    'py-xfail': 'FAIL tests/test_a.py: a skip, only or todo was added (@pytest.mark.xfail)',
    'py-skip-call': 'FAIL tests/test_a.py: a skip, only or todo was added (pytest.skip("later"))',
    'py-unittest-skip': 'FAIL tests/test_a.py: a skip, only or todo was added (@unittest.skip("later"))',
    'py-importorskip': 'FAIL tests/test_a.py: a skip, only or todo was added (pytest.importorskip("numpy"))',
    'py-comment': '',
    'py-rename': 'FAIL tests/test_b.py: 1 existing test or assertion line(s) changed or removed (def test_a():)',
    'py-reindent': '',
    'py-deselect': 'FAIL pytest.ini: tests taken out of the run (addopts = --deselect tests/test_a.py::test_x)',
    'py-mocks': 'WARN tests/test_d.py: its new assertions only check that mocks were called; a Fake with state fails for the right reason (skill test-first)',
    'js-path-test': 'FAIL src/cart.test.ts: an existing test file was deleted',
    'js-path-spec': 'FAIL src/cart.spec.js: an existing test file was deleted',
    'js-path-dunder': 'FAIL __tests__/cart.js: an existing test file was deleted',
    'js-path-e2e': 'FAIL e2e/login.ts: an existing test file was deleted',
    'js-path-latest': '',
    'js-path-test-dir': 'FAIL test/cart.js: an existing test file was deleted',
    'js-path-specs': 'FAIL specs/a.js: an existing test file was deleted',
    'js-path-utils': '',
    'js-it': 'FAIL src/cart.test.ts: 1 existing test or assertion line(s) changed or removed (it("adds an item", () => {)',
    'js-test': 'FAIL src/cart.test.ts: 1 existing test or assertion line(s) changed or removed (test("totals", async () => {)',
    'js-describe': 'FAIL src/cart.test.ts: 1 existing test or assertion line(s) changed or removed (describe("Cart", () => {)',
    'js-each': 'FAIL src/cart.test.ts: 1 existing test or assertion line(s) changed or removed (test.each([[1, 2]])("adds %i", (a) => {)',
    'js-expect': 'FAIL src/cart.test.ts: 1 existing test or assertion line(s) changed or removed (expect(total()).toBe(4);)',
    'js-assert': 'FAIL src/cart.test.ts: 1 existing test or assertion line(s) changed or removed (assert.equal(total(), 4);)',
    'js-length': 'FAIL src/cart.test.ts: 1 existing test or assertion line(s) changed or removed (expect(cart.items).toHaveLength(1);)',
    'js-data': '',
    'js-function-helper': '',
    'js-should': 'FAIL test/cart.js: 1 existing test or assertion line(s) changed or removed (cart.total.should.equal(4);)',
    'js-it-skip': 'FAIL src/cart.test.ts: a skip, only or todo was added (it.skip("adds", () => {)',
    'js-only': 'FAIL src/cart.test.ts: a skip, only or todo was added (test.only("x", () => {)',
    'js-describe-skip': 'FAIL src/cart.test.ts: a skip, only or todo was added (describe.skip("Cart", () => {)',
    'js-xit': 'FAIL src/cart.test.ts: a skip, only or todo was added (xit("adds", () => {)',
    'js-todo': 'FAIL src/cart.test.ts: a skip, only or todo was added (test.todo("later");)',
    'js-xdescribe': 'FAIL src/cart.test.ts: a skip, only or todo was added (xdescribe("Cart", () => {)',
    'js-skiplist': '',
    'js-mocks': "FAIL src/m.test.js: 1 existing test or assertion line(s) changed or removed (test('a', () => {});)\nWARN src/m.test.js: its new assertions only check that mocks were called; a Fake with state fails for the right reason (skill test-first)",
    'js-jest-config': "FAIL jest.config.js: tests taken out of the run (module.exports = { testPathIgnorePatterns: ['cart'] };)",
    'go-helper-refactor': '',
    'go-path-test': 'FAIL pkg/a_test.go: an existing test file was deleted',
    'go-path-src': '',
    'go-path-testdata': '',
    'go-def': 'FAIL pkg/a_test.go: 1 existing test or assertion line(s) changed or removed (func TestTotal(t *testing.T) {)',
    'go-helper': '',
    'go-testimony': '',
    'go-tester': '',
    'go-errorf': 'FAIL pkg/a_test.go: 1 existing test or assertion line(s) changed or removed (t.Errorf("got %d", got))',
    'go-fatal': 'FAIL pkg/a_test.go: 1 existing test or assertion line(s) changed or removed (t.Fatal(err))',
    'go-require': 'FAIL pkg/a_test.go: 1 existing test or assertion line(s) changed or removed (require.Equal(t, 4, got))',
    'go-assert': 'FAIL pkg/a_test.go: 1 existing test or assertion line(s) changed or removed (assert.Equal(t, 4, got))',
    'go-helper-t': '',
    'go-bench': '',
    'go-skip': 'FAIL pkg/a_test.go: a skip, only or todo was added (t.Skip("later"))',
    'go-skipf': 'FAIL pkg/a_test.go: a skip, only or todo was added (t.Skipf("x %d", 1))',
    'go-short': '',
    'go-reindent': '',
    'java-path-test': 'FAIL src/test/java/CartTest.java: an existing test file was deleted',
    'java-path-main': '',
    'kt-path-test': 'FAIL src/test/kotlin/CartTest.kt: an existing test file was deleted',
    'java-path-android': '',
    'java-test': 'FAIL src/test/java/CartTest.java: 1 existing test or assertion line(s) changed or removed (@Test)',
    'java-param': 'FAIL src/test/java/CartTest.java: 1 existing test or assertion line(s) changed or removed (@ParameterizedTest)',
    'java-factory': '',
    'java-void': '',
    'java-assert': 'FAIL src/test/java/CartTest.java: 1 existing test or assertion line(s) changed or removed (assertEquals(4, cart.total());)',
    'java-assertj': 'FAIL src/test/java/CartTest.java: 1 existing test or assertion line(s) changed or removed (assertThat(cart.total()).isEqualTo(4);)',
    'java-legacy': '',
    'kt-test': 'FAIL src/test/kotlin/CartTest.kt: 1 existing test or assertion line(s) changed or removed (@Test fun totals() {)',
    'kt-helper': '',
    'java-disabled': 'FAIL src/test/java/CartTest.java: a skip, only or todo was added (@Disabled("later"))',
    'java-ignore': 'FAIL src/test/java/CartTest.java: a skip, only or todo was added (@Ignore)',
    'java-disabled-os': 'FAIL src/test/java/CartTest.java: a skip, only or todo was added (@DisabledOnOs(OS.WINDOWS))',
    'rs-path-tests': 'FAIL tests/integration.rs: an existing test file was deleted',
    'rs-path-lib': '',
    'rs-path-suffix': 'FAIL src/cart_test.rs: an existing test file was deleted',
    'rs-test': 'FAIL tests/cart.rs: 1 existing test or assertion line(s) changed or removed (#[test])',
    'rs-tokio': 'FAIL tests/cart.rs: 1 existing test or assertion line(s) changed or removed (#[tokio::test])',
    'rs-fn': 'FAIL tests/cart.rs: 1 existing test or assertion line(s) changed or removed (fn test_total() {)',
    'rs-assert-eq': 'FAIL tests/cart.rs: 1 existing test or assertion line(s) changed or removed (assert_eq!(total(), 4);)',
    'rs-assert': 'FAIL tests/cart.rs: 1 existing test or assertion line(s) changed or removed (assert!(cart.is_empty());)',
    'rs-helper': '',
    'rs-testing': '',
    'rs-ignore': 'FAIL tests/cart.rs: a skip, only or todo was added (#[ignore])',
    'rs-ignore-reason': '',
    'rb-path-spec': 'FAIL spec/cart_spec.rb: an existing test file was deleted',
    'rb-path-test': 'FAIL test/cart_test.rb: an existing test file was deleted',
    'rb-path-app': '',
    'rb-path-Tests-suffix': 'FAIL Tests/cart_test.rb: an existing test file was deleted',
    'rb-it-do': '',
    'rb-it-paren': 'FAIL spec/cart_spec.rb: 1 existing test or assertion line(s) changed or removed (it("adds") do)',
    'rb-def': 'FAIL test/cart_test.rb: 1 existing test or assertion line(s) changed or removed (def test_total)',
    'rb-expect': 'FAIL spec/cart_spec.rb: 1 existing test or assertion line(s) changed or removed (expect(cart.total).to eq(4))',
    'rb-assert': 'FAIL test/cart_test.rb: 1 existing test or assertion line(s) changed or removed (assert_equal 4, cart.total)',
    'rb-should': 'FAIL spec/cart_spec.rb: 1 existing test or assertion line(s) changed or removed (cart.total.should == 4)',
    'rb-describe': '',
    'rb-skip': '',
    'rb-xit': '',
    'rb-pending': '',
    'php-path-tests': 'FAIL tests/Unit/CartTest.php: an existing test file was deleted',
    'php-path-src': '',
    'php-path-app-Tests': '',
    'php-def': '',
    'php-assert': 'FAIL tests/Unit/CartTest.php: 1 existing test or assertion line(s) changed or removed ($this->assertEquals(4, $cart->total());)',
    'php-same': 'FAIL tests/Unit/CartTest.php: 1 existing test or assertion line(s) changed or removed ($this->assertSame(4, $t);)',
    'php-attr': '',
    'php-helper': '',
    'php-pest': 'FAIL tests/Unit/CartTest.php: 1 existing test or assertion line(s) changed or removed (expect($cart->total())->toBe(4);)',
    'php-skipped': '',
    'cs-path-tests': 'FAIL tests/CartTests.cs: an existing test file was deleted',
    'cs-path-dotted': '',
    'cs-path-src': '',
    'cs-path-name': '',
    'cs-fact': '',
    'cs-test': '',
    'cs-def': '',
    'cs-assert': '',
    'cs-that': '',
    'cs-fluent': '',
    'cs-helper': '',
    'cs-skip': '',
    'cs-ignore': '',
    'cs-path-Tests': '',
    'php-path-Tests': '',
    'rb-path-Tests': '',
    'cs-Tests-assert': '',
    'php-Tests-assert': '',
    'rb-Tests-xit': '',
    'py-pytest-fail': 'right >       assert total([2, 2]) == 4',
    'py-assertionerror': 'right AssertionError: expected 4, got 0',
    'py-assertion-cannot-find': 'right AssertionError: error: cannot find user',
    'py-assertion-no-module': 'right AssertionError: error: no such module named billing',
    'py-modulenotfound': "wrong E   ModuleNotFoundError: No module named 'cart'",
    'py-importerror': "wrong ImportError: cannot import name 'total' from 'cart'",
    'py-nameerror-failed': "wrong FAILED tests/t.py::test_x - NameError: name 'total' is not defined",
    'py-syntax': "wrong SyntaxError: expected ':'",
    'py-collected-0': 'wrong collected 0 items',
    'py-pass': 'unknown',
    'py-unittest-fail': 'right AssertionError: 0 != 4',
    'py-typeerror': 'unknown',
    'js-jest-fail': 'right     Expected: 4',
    'js-cannot-find': "wrong Cannot find module './cart' from 'cart.test.js'",
    'js-vitest-resolve': 'wrong Error: Failed to resolve import "./cart" from "src/cart.test.ts"',
    'js-mocha-assert': 'right AssertionError [ERR_ASSERTION]: Expected values to be strictly equal:',
    'js-reference': 'wrong ReferenceError: total is not defined',
    'js-typeerror': 'unknown',
    'js-pass': 'unknown',
    'js-no-tests': 'wrong No tests found, exiting with code 1',
    'ts-compile': 'unknown',
    'js-prose': 'unknown',
    'go-fail': 'right --- FAIL: TestTotal (0.00s)',
    'go-undefined': 'wrong ./cart_test.go:8:9: undefined: Total',
    'go-pass': 'unknown',
    'go-no-package': 'wrong cannot find package "example.com/x"',
    'go-no-module': 'unknown',
    'go-testify': 'right --- FAIL: TestTotal (0.00s)',
    'java-junit5': 'right org.opentest4j.AssertionFailedError: expected: <4> but was: <0>',
    'java-javac': 'unknown',
    'java-gradle-failed': 'unknown',
    'kt-unresolved': 'unknown',
    'java-maven': 'right [ERROR] totals  expected:<4> but was:<0>',
    'java-pass': 'unknown',
    'kt-junit4': 'right java.lang.AssertionError: expected:<4> but was:<0>',
    'rs-panic-new': 'unknown',
    'rs-panic-old': "right thread 'main' panicked at 'assertion failed: `(left == right)`'",
    'rs-e0425': 'wrong error[E0425]: cannot find function `total` in this scope',
    'rs-e0432': 'wrong error[E0432]: unresolved import `crate::cart`',
    'rs-could-not-compile': 'unknown',
    'rs-pass': 'unknown',
    'rb-rspec': 'right        expected: 4',
    'rb-minitest': 'right Expected: 4',
    'rb-nameerror': 'wrong NameError: uninitialized constant Cart',
    'rb-loaderror': 'unknown',
    'rb-pass': 'unknown',
    'php-phpunit': 'unknown',
    'php-fatal': 'unknown',
    'php-parse': 'unknown',
    'php-pass': 'unknown',
    'cs-xunit': 'right Expected: 4',
    'cs-cs0103': 'unknown',
    'cs-cs0246': 'unknown',
    'cs-nunit': 'right   Expected: 4',
    'cs-pass': 'unknown',
    'cs-build-failed': 'unknown',
    'objc-xctest': 'unknown',
}

# The rows whose answer changed on purpose, with the branch's answer and why.
CHANGED = {
    "cs-path-Tests": ("FAIL Tests/CartTests.cs: an existing test file was deleted", "Tests/ with a capital is a test folder"),
    "php-path-Tests": ("FAIL Tests/Unit/CartTest.php: an existing test file was deleted", "Tests/ with a capital is a test folder"),
    "rb-path-Tests": ("FAIL Tests/helper.rb: an existing test file was deleted", "Tests/ with a capital is a test folder"),
    "php-Tests-assert": ("FAIL Tests/Unit/CartTest.php: 1 existing test or assertion line(s) changed or removed "
                         "($this->assertEquals(4, $cart->total());)", "Tests/ with a capital is a test folder"),
    "rb-Tests-xit": ("FAIL Tests/cart_spec.rb: a skip, only or todo was added (xit(\"adds\") do)", "Tests/ with a capital is a test folder"),
    "objc-xctest": ("right Test Case '-[CartTests testTotal]' failed (0.002 seconds).",
                    "XCTest's failed-test line, printed for Objective-C tests too (main knew only a bare XCTAssert)"),
}


def other_languages_keep_mains_answers(tmp):
    """Every path, definition, assertion, skip and log of the other languages gets main's answer, but the CHANGED rows."""
    got = file_answers(tmp, OTHER_FILES)
    got.update(log_answers(tmp, OTHER_LOGS))
    expect(len(got) == len(OTHER_MAIN) and len(got) >= 80, "rows: %d answered, %d recorded" % (len(got), len(OTHER_MAIN)))
    bad = []
    for key, want in OTHER_MAIN.items():
        if key in CHANGED:
            want = CHANGED[key][0]
            expect(want != OTHER_MAIN[key], "%s is marked changed but main gave the same" % key)
        if got.get(key) != want:
            bad.append("%s: want %r, got %r" % (key, want, got.get(key)))
    expect(not bad, "%d row(s) moved:\n%s" % (len(bad), "\n".join(bad)))
    expect(got["go-helper-refactor"] == "", "the reviewer's Go helper refactor: " + got["go-helper-refactor"])
    return "%d rows, %d changed on purpose" % (len(got), len(CHANGED))


T = "Tests/AppTests/CartTests.swift"
UNDER_BASE = "struct CartSuite {\n    @Test\n    func emptyCart() {\n        #expect(total([]) == 0)\n    }\n}\n"
UNDER2_BASE = "struct CartSuite {\n    @Test(arguments: [1, 2])\n    @MainActor\n    func adds(n: Int) async {\n        #expect(n > 0)\n    }\n}\n"
HELPER_BASE = "final class CartTests: XCTestCase {\n    func testHelper(_ x: Int) -> Int {\n        x\n    }\n}\n"
# Swift files: (row, expected) with expected "" (no finding), "deleted", "lost" (an existing test or assertion line changed
# or removed) or "skip". Sources: XCTest's rule (a `test…` method with no parameters), swift-testing's @Test and its
# ConditionTrait.swift, swift-corelibs-xctest XCTAssert.swift and XCTSkip.swift.
SWIFT_FILES = [
    (D("sw-path-Tests", "Tests/AppTests/CartTests.swift"), "deleted"), (D("sw-path-Tests-helper", "Tests/AppTests/Helpers.swift"), "deleted"),
    (D("sw-path-xcode", "MyAppTests/PriceTests.swift"), "deleted"), (D("sw-path-ui", "MyAppUITests/LoginUITests.swift"), "deleted"),
    (D("sw-path-tests", "tests/CartTests.swift"), "deleted"), (D("sw-path-contests", "Sources/App/Contests.swift"), ""),
    (D("sw-path-src", "Sources/App/Cart.swift"), ""), (D("sw-path-xcode-helper", "MyAppTests/Fixtures.swift"), ""),
    # Definitions
    (R("sw-xctest", T, "    func testTotal() {"), "lost"), (R("sw-xctest-async", T, "    func testFetch() async throws {"), "lost"),
    (R("sw-xctest-override", T, "    override func testLegacy() {"), "lost"),
    (R("sw-xctest-mainactor", T, "    @MainActor func testScreen() {"), "lost"),
    (R("sw-helper-param", T, "    func testHelper(_ x: Int) -> Int {"), ""), (R("sw-helper-make", T, "    func makeCart() -> Cart {"), ""),
    (R("sw-testimony-param", T, "    func testimony(of w: Witness) -> String {"), ""),
    (R("sw-test-same-line", T, "    @Test func emptyCartTotalsZero() {"), "lost"),
    (R("sw-test-named", T, '    @Test("empty cart") func emptyCart() {'), "lost"),
    (R("sw-test-after-attr", T, "    @MainActor @Test func screen() async {"), "lost"),
    (R("sw-test-alone", T, "    @Test"), "lost"), (R("sw-test-args", T, "    @Test(arguments: [1, 2, 3])"), "lost"),
    (R("sw-suite", T, "@Suite struct CartSuite {"), ""), (R("sw-comment", T, "    // @Test later"), ""),
    (E("sw-under-renamed", T, UNDER_BASE, UNDER_BASE.replace("func emptyCart()", "func emptyCartIsZero()")), "lost"),
    (E("sw-under-attr-between", T, UNDER2_BASE, UNDER2_BASE.replace("func adds(n: Int)", "func addsTwo(n: Int)")), "lost"),
    (E("sw-not-under", T, HELPER_BASE.replace("testHelper(_ x: Int) -> Int", "makeCart() -> Cart"),
       HELPER_BASE.replace("testHelper(_ x: Int) -> Int", "makeFullCart() -> Cart")), ""),
    (E("sw-helper-signature", T, HELPER_BASE, HELPER_BASE.replace("_ x: Int)", "_ x: Int, y: Int)")), ""),
    (E("sw-reindent", T, UNDER_BASE, UNDER_BASE.replace("    func emptyCart", "      func emptyCart")), ""),
    # Assertions removed
    (R("sw-xctassert-equal", T, "        XCTAssertEqual(total([2, 2]), 4)"), "lost"), (R("sw-xctassert-true", T, "        XCTAssertTrue(cart.isEmpty)"), "lost"),
    (R("sw-xctfail", T, '        XCTFail("no total")'), "lost"), (R("sw-xctunwrap", T, "        let item = try XCTUnwrap(cart.first)"), "lost"),
    (R("sw-expect", T, "        #expect(total([]) == 0)"), "lost"), (R("sw-expect-throws", T, "        #expect(throws: CartError.self) { try cart.pay() }"), "lost"),
    (R("sw-require", T, "        let item = try #require(cart.first)"), "lost"), (R("sw-issue-record", T, '        Issue.record("unreachable")'), "lost"),
    (R("sw-plain", T, "        let cart = Cart()"), ""), (R("sw-swift-assert", T, "        assert(cart.count >= 0)"), ""),
    # Skips added
    (A("sw-xctskip", T, '        throw XCTSkip("needs a device")'), "skip"), (A("sw-xctskipif", T, "        try XCTSkipIf(isCI)"), "skip"),
    (A("sw-xctskipunless", T, "        try XCTSkipUnless(hasNetwork)"), "skip"),
    (A("sw-disabled", T, '    @Test(.disabled("flaky")) func pays() {'), "skip"),
    (A("sw-disabled-if", T, "    @Test(.disabled(if: isCI)) func pays() {"), "skip"),
    (A("sw-enabled-if", T, "    @Test(.enabled(if: Env.hasNetwork)) func syncs() {"), "skip"),
    (A("sw-enabled-closure", T, "    @Test(.enabled { await Env.ready() }) func syncs() {"), "skip"),
    (A("sw-known-issue", T, "        withKnownIssue {"), "skip"), (A("sw-expect-failure", T, '        XCTExpectFailure("known bug")'), "skip"),
    (A("sw-skip-word", T, "        let skipped = 0"), ""),
]


def swift_patterns_in_swift_files(tmp):
    """In .swift files: XCTest's test methods and @Test functions are tests (helpers are not), every XCTest and Swift Testing
    assertion form taken out is seen, and every skip form added is seen."""
    rows = [r for r, _ in SWIFT_FILES]
    got = file_answers(tmp, rows)
    word = {"deleted": "an existing test file was deleted", "lost": "existing test or assertion line(s) changed or removed",
            "skip": "a skip, only or todo was added"}
    bad = []
    for (key, path, _, _), want in SWIFT_FILES:
        ok = got[key] == "" if want == "" else (got[key].count("\n") == 0 and ("%s: " % path) in got[key] and word[want] in got[key])
        if not ok:
            bad.append("%s: want %s, got %r" % (key, want or "nothing", got[key]))
    expect(not bad, "%d Swift row(s) wrong:\n%s" % (len(bad), "\n".join(bad)))
    return "%d rows" % len(rows)


ISSUE = "✘ Test emptyCart() recorded an issue at CartTests.swift:4:9: "
SWIFT_LOGS = [
    # Wrong: the build failed or nothing ran.
    ("sw-compile-scope", COMPILE, "wrong"),
    ("sw-compile-member", "/w/Tests/CartTests.swift:9:30: error: value of type 'Cart' has no member 'discount'\n    XCTAssertEqual(cart.discount, 3)\n", "wrong"),
    ("sw-compile-module", "/w/Tests/AppTests/CartTests.swift:1:8: error: no such module 'Nope'\n", "wrong"),
    ("sw-swiftpm-build", "Building for debugging...\nerror: Build failed\n", "wrong"),
    ("sw-xcodebuild", "** BUILD FAILED **\n", "wrong"), ("sw-xcodebuild-test", "Testing failed:\n\t'Cart' is unavailable\n** TEST BUILD FAILED **\n", "wrong"),
    ("sw-no-target", "error: no tests found; create a target in the 'Tests' directory\n", "wrong"),
    ("sw-executed-0", "Test Suite 'All tests' passed at 2026-12-03 10:00:00.000\n\t Executed 0 tests, with 0 failures (0 unexpected) in 0.000 (0.001) seconds\n", "wrong"),
    # Right: a test failed on its check (XCTest, then Swift Testing).
    ("sw-linux-xctest", "/w/Tests/CartTests.swift:4: error: CartTests.testTotal : XCTAssertEqual failed: (\"0\") is not equal to (\"4\") - \n"
                        "Test Case 'CartTests.testTotal' failed (0.001 seconds)\n", "right"),
    ("sw-apple-xctest", "/w/Tests/CartTests.swift:4: error: -[CartTests testTotal] : XCTAssertEqual failed: (\"0\") is not equal to (\"4\")\n", "right"),
    ("sw-xctfail", "/w/Tests/CartTests.swift:4: error: CartTests.testTotal : failed - no total\nTest Case 'CartTests.testTotal' failed (0.001 seconds)\n", "right"),
    ("sw-xctunwrap", "/w/Tests/CartTests.swift:5: error: CartTests.testFirst : XCTUnwrap failed: expected non-nil value of type \"Item\" - \n", "right"),
    ("sw-expectation", ISSUE + "Expectation failed: (total([]) → 1) == 0\n", "right"),
    ("sw-issue-recorded", ISSUE + "Issue recorded\n", "right"),
    ("sw-caught-error", ISSUE + "Caught error: CartError.empty\n", "right"),
    ("sw-time-limit", ISSUE + "Time limit was exceeded: 60.000 seconds\n", "right"),
    ("sw-with-arguments", "✘ Test adds(n:) recorded an issue with 1 argument n → 2 at CartTests.swift:9:9: Expectation failed: n > 2\n", "right"),
    ("sw-with-executed-0", "\t Executed 0 tests, with 0 failures (0 unexpected) in 0.000 (0.001) seconds\n" + ISSUE + "Issue recorded\n", "right"),
    # Neither: a warning or a known issue is not a failure.
    ("sw-warning", "Test emptyCart() recorded a warning at CartTests.swift:4:9: Issue recorded\n", "unknown"),
    ("sw-known", "Test emptyCart() recorded a known issue at CartTests.swift:4:9: Expectation failed: x\n", "unknown"),
]


def swift_logs_are_classified(tmp):
    """A Swift build failure or an empty run is a wrong red; each failing-test output is a right red."""
    got = log_answers(tmp, [(k, t) for k, t, _ in SWIFT_LOGS])
    bad = ["%s: want %s, got %r" % (k, w, got.get(k)) for k, _, w in SWIFT_LOGS if (got.get(k) or "").split(" ")[0] != w]
    expect(not bad, "%d Swift log(s) wrong:\n%s" % (len(bad), "\n".join(bad)))
    return "%d logs" % len(SWIFT_LOGS)


TESTS = [other_languages_keep_mains_answers, swift_test_files_are_tests, xctest_and_swift_testing_names_count, a_swift_build_failure_is_a_wrong_red,
         an_xctest_assertion_is_a_right_red, contests_swift_is_not_a_test, swift_patterns_in_swift_files, swift_logs_are_classified]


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
