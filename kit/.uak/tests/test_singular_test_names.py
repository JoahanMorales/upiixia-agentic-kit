#!/usr/bin/env python3
"""UAK-297: `FooTest.swift`, `FooSpec.swift` and `FooTest.java` are test files.
Why (review of UAK-256, 2026-12-03): after UAK-256 a file under Tests/ or named *Tests.swift was protected by "tests only
grow", but the singular `CartTest.swift` outside Tests/, a Quick spec `CartSpec.swift` and Java's `CartTest.java` outside a
test/ folder were not: deleting one, or removing an assertion from it, passed.
The rule: the file's extension is .swift, .java or .kt (Spec: .swift or .kt only) and its name ends in Test, Tests or Spec
right after a lowercase letter or a digit: `CartTest.java`, `Cart2Test.kt`, `CartSpec.swift`. The capital T or S starts the
suffix, so `Latest.java`, `Contest.kt`, `Attest.swift` and `Inspect.swift` are words that merely end alike. A bare `Test.java`
or `Spec.swift` is a class of that name, not a test. Why not `.java` for Spec: Java's `OrderSpec` is a domain object as often
as a test (Spock is Groovy), and a wrong match blocks a legitimate change: a missed rare name costs less.
Every row of test_swift_tests.py (199 rows of the other languages) keeps main's answer: that test's own check runs here."""
import argparse
import tempfile
from pathlib import Path

import test_swift_tests as sw
from test_hack import expect, resolve_binary

DEL = "an existing test file was deleted"
LOST = "existing test or assertion line(s) changed or removed"
SKIP = "a skip, only or todo was added"
WORD = {"": "", "deleted": DEL, "lost": LOST, "skip": SKIP}

# (row, answer after). On main every row of GAINED answered "", the rest answered what they answer now.
# A name that is a test file now: deleting it is refused.
GAINED = [
    sw.D("foo-test-swift", "Sources/App/CartTest.swift"), sw.D("foo-tests-java", "src/main/java/CartTests.java"),
    sw.D("foo-test-java", "src/CartTest.java"), sw.D("foo-test-kt", "app/CartTest.kt"), sw.D("foo-spec-swift", "Sources/CartSpec.swift"),
    sw.D("foo-spec-kt", "src/CartSpec.kt"), sw.D("foo-test-root", "CartTest.swift"), sw.D("foo-digit", "src/Cart2Test.java"),
    sw.D("pro-test-java", "src/ProTest.java"), sw.D("in-spec-swift", "Sources/InSpec.swift"),
]
# Not a test file: a word that ends alike, a bare class name, a file named for something else.
NOT_TESTS = [
    sw.D("latest-java", "src/Latest.java"), sw.D("contest-kt", "src/Contest.kt"), sw.D("attest-swift", "Sources/Attest.swift"),
    sw.D("inspect-swift", "Sources/Inspect.swift"), sw.D("contest-swift", "Sources/Contest.swift"),
    sw.D("latest-kt", "src/Latest.kt"), sw.D("attest-java", "src/Attest.java"), sw.D("protest-java", "src/Protest.java"),
    sw.D("test-java", "src/Test.java"), sw.D("spec-swift", "Sources/Spec.swift"), sw.D("spec-kt", "src/Spec.kt"),
    sw.D("testdata-java", "src/TestData.java"), sw.D("testutil-kt", "src/TestUtil.kt"), sw.D("manifest-kt", "src/Manifest.kt"),
    sw.D("manifest-swift", "Sources/Manifest.swift"), sw.D("specs-swift", "Sources/Specs.swift"), sw.D("inspec-lower", "src/inspec.swift"),
    sw.D("interface-java", "src/ITest.java"), sw.D("spec-java", "src/CartSpec.java"), sw.D("testing-java", "src/Testing.java"),
    sw.D("test-java-in-name", "src/CartTestHelper.java"), sw.D("test-ext-other", "src/CartTest.txt"),
]
# The same names in the other languages: no change (none of these is a test file by name on main either).
OTHER_NAMES = [
    sw.D("py-FooTest", "src/CartTest.py"), sw.D("js-FooTest", "src/CartTest.js"), sw.D("go-FooTest", "src/CartTest.go"),
    sw.D("rs-FooTest", "src/CartTest.rs"), sw.D("rb-FooSpec", "src/CartSpec.rb"), sw.D("cs-FooTest", "src/CartTest.cs"),
    sw.D("php-FooTest", "src/CartTest.php"), sw.D("scala-FooSpec", "src/CartSpec.scala"), sw.D("ts-FooSpec", "src/CartSpec.ts"),
    sw.D("py-Latest", "src/Latest.py"), sw.D("cs-Contest", "src/Contest.cs"), sw.D("rb-Spec", "src/Spec.rb"),
]
# Contents of a file that is a test now: what is removed or added is read with that language's patterns.
CONTENT = [
    (sw.R("java-FooTest-test", "src/CartTest.java", "    @Test"), "lost"),
    (sw.R("java-FooTest-assert", "src/CartTest.java", "        assertEquals(4, cart.total());"), "lost"),
    (sw.R("java-FooTest-param", "src/CartTest.java", "    @ParameterizedTest"), "lost"),
    (sw.R("java-FooTest-void", "src/CartTest.java", "    void totals() {"), ""),
    (sw.A("java-FooTest-disabled", "src/CartTest.java", '    @Disabled("later")'), "skip"),
    (sw.A("java-FooTest-plain", "src/CartTest.java", "    int x = 1;"), ""),
    (sw.R("kt-FooTest-test", "src/CartTest.kt", "    @Test fun totals() {"), "lost"),
    (sw.R("kt-FooTest-helper", "src/CartTest.kt", "    fun helper() = 1"), ""),
    (sw.A("kt-FooTest-ignore", "src/CartTest.kt", "    @Ignore"), "skip"),
    (sw.R("kt-FooSpec-describe", "src/CartSpec.kt", 'describe("cart") {'), "lost"),
    (sw.R("kt-FooSpec-it", "src/CartSpec.kt", '    it("totals") {'), "lost"),
    (sw.R("kt-FooSpec-assert", "src/CartSpec.kt", "        assertEquals(4, total)"), "lost"),
    (sw.R("kt-FooSpec-plain", "src/CartSpec.kt", "    val cart = Cart()"), ""),
    (sw.R("kt-Latest-test", "src/Latest.kt", "    @Test fun totals() {"), ""),
    (sw.R("java-Latest-assert", "src/Latest.java", "        assertEquals(4, 4);"), ""),
    (sw.R("sw-FooTest-xctest", "Sources/CartTest.swift", "    func testTotal() {"), "lost"),
    (sw.R("sw-FooTest-assert", "Sources/CartTest.swift", "        XCTAssertEqual(total([2, 2]), 4)"), "lost"),
    (sw.R("sw-FooTest-helper", "Sources/CartTest.swift", "    func testHelper(_ x: Int) -> Int {"), ""),
    (sw.A("sw-FooTest-skip", "Sources/CartTest.swift", '        throw XCTSkip("later")'), "skip"),
    (sw.R("sw-Contest-xctest", "Sources/Contest.swift", "    func testTotal() {"), ""),
    # Quick and Nimble
    (sw.R("quick-describe", "Sources/CartSpec.swift", '        describe("a cart") {'), "lost"),
    (sw.R("quick-context", "Sources/CartSpec.swift", '            context("when empty") {'), "lost"),
    (sw.R("quick-it", "Sources/CartSpec.swift", '                it("totals zero") {'), "lost"),
    (sw.R("quick-expect", "Sources/CartSpec.swift", "                    expect(total([])).to(equal(0))"), "lost"),
    (sw.R("quick-expect-spaced", "Sources/CartSpec.swift", "                    expect (total([])).toNot(beNil())"), "lost"),
    (sw.R("quick-expect-await", "Sources/CartSpec.swift", "                    await expect { try await sync() }.to(throwError())"), "lost"),
    (sw.R("quick-before-each", "Sources/CartSpec.swift", "            beforeEach {"), ""),
    (sw.R("quick-plain", "Sources/CartSpec.swift", "            var cart: Cart!"), ""),
    (sw.R("quick-expectation-word", "Sources/CartSpec.swift", "            let expectation = XCTestExpectation()"), ""),
    (sw.R("quick-submit", "Sources/CartSpec.swift", "            submit(order)"), ""),
    (sw.A("quick-xit", "Sources/CartSpec.swift", '                xit("totals later") {'), "skip"),
    (sw.A("quick-xdescribe", "Sources/CartSpec.swift", '        xdescribe("a cart") {'), "skip"),
    (sw.A("quick-xcontext", "Sources/CartSpec.swift", '            xcontext("when empty") {'), "skip"),
    (sw.A("quick-fit", "Sources/CartSpec.swift", '                fit("totals") {'), "skip"),
    (sw.A("quick-fdescribe", "Sources/CartSpec.swift", '        fdescribe("a cart") {'), "skip"),
    (sw.A("quick-pending", "Sources/CartSpec.swift", '                pending("totals later") {'), "skip"),
    (sw.A("quick-fit-call", "Sources/CartSpec.swift", "                image.fit(to: frame)"), ""),
    (sw.A("quick-fit-word", "Sources/CartSpec.swift", "                let outfit = 1"), ""),
    (sw.A("quick-it-word", "Sources/CartSpec.swift", "                let split = 1"), ""),
    (sw.A("quick-it-added", "Sources/CartSpec.swift", '                it("totals") {'), ""),
    # The same Quick lines in a file that is not a test: nothing is protected.
    (sw.R("quick-in-source", "Sources/Cart.swift", '        it("totals") {'), ""),
]


def answers(tmp, rows):
    return sw.file_answers(tmp, rows)


def check(got, key, path, want):
    ok = got[key] == "" if want == "" else (got[key].count("\n") == 0 and ("%s: " % path) in got[key] and WORD[want] in got[key])
    return None if ok else "%s: want %s, got %r" % (key, want or "nothing", got[key])


def a_singular_swift_test_is_a_test_file(tmp):
    """`CartTest.swift` outside Tests/ (singular), `CartTests.java`, `CartTest.java` and `CartTest.kt` are test files: deleting
    one is refused. (UAK-256 covered `Tests/` and `*Tests.swift`; every row here answered "" on main.)"""
    rows = [r for r in GAINED if not r[0].startswith(("foo-spec", "in-spec"))]
    got = answers(tmp, rows)
    bad = [m for m in (check(got, k, p, "deleted") for k, p, _, _ in rows) if m]
    expect(not bad, "%d name(s) not protected:\n%s" % (len(bad), "\n".join(bad)))
    # Contents are read in the language of the file.
    rows = [r for r, _ in CONTENT if r[0].startswith(("sw-FooTest", "sw-Contest"))]
    got = answers(tmp / "content", rows) if (tmp / "content").mkdir() is None else {}
    want = dict((r[0], w) for r, w in CONTENT)
    bad = [m for m in (check(got, k, p, want[k]) for k, p, _, _ in rows) if m]
    expect(not bad, "%d swift row(s) wrong:\n%s" % (len(bad), "\n".join(bad)))
    return "%d names, %d contents" % (len([r for r in GAINED]) - 2, len(rows))


def a_quick_spec_counts(tmp):
    """`CartSpec.swift` is a test file; in it a Quick describe/context/it line and a Nimble expect(...) are test lines, and
    xit, xdescribe, xcontext, fit, fdescribe and pending are skips."""
    rows = [r for r in GAINED if r[0] in ("foo-spec-swift", "in-spec-swift", "foo-spec-kt")]
    got = answers(tmp, rows)
    bad = [m for m in (check(got, k, p, "deleted") for k, p, _, _ in rows) if m]
    expect(not bad, "specs not protected:\n" + "\n".join(bad))
    rows = [r for r, _ in CONTENT if r[0].startswith(("quick-", "kt-FooSpec"))]
    want = dict((r[0], w) for r, w in CONTENT)
    sub = tmp / "content"
    sub.mkdir()
    got = answers(sub, rows)
    bad = [m for m in (check(got, k, p, want[k]) for k, p, _, _ in rows) if m]
    expect(not bad, "%d Quick row(s) wrong:\n%s" % (len(bad), "\n".join(bad)))
    return "%d rows" % len(rows)


def a_java_test_outside_test_folder_counts(tmp):
    """`CartTest.java` and `CartTest.kt` outside a test/ folder: a removed @Test or assertion and an added @Disabled are seen."""
    rows = [r for r, _ in CONTENT if r[0].startswith(("java-FooTest", "kt-FooTest", "kt-Latest", "java-Latest"))]
    want = dict((r[0], w) for r, w in CONTENT)
    got = answers(tmp, rows)
    bad = [m for m in (check(got, k, p, want[k]) for k, p, _, _ in rows) if m]
    expect(not bad, "%d Java/Kotlin row(s) wrong:\n%s" % (len(bad), "\n".join(bad)))
    return "%d rows" % len(rows)


def contest_and_latest_are_not_tests(tmp):
    """A word that ends in test or spec is not a test file (the T or S starts the suffix as a capital after a lowercase letter or
    a digit), and neither is a bare Test/Spec class, TestData, Manifest, a lowercase name, or Java's Spec."""
    got = answers(tmp, NOT_TESTS)
    bad = [m for m in (check(got, k, p, "") for k, p, _, _ in NOT_TESTS) if m]
    expect(not bad, "%d non-test name(s) protected:\n%s" % (len(bad), "\n".join(bad)))
    return "%d names" % len(NOT_TESTS)


def other_languages_answer_as_before(tmp):
    """Every row of test_swift_tests.py keeps main's answer (its own differential, run here), and the same names in Python,
    JavaScript, Go, Rust, Ruby, C#, PHP, Scala and TypeScript are still no test file."""
    sub = tmp / "table"
    sub.mkdir()
    out = sw.other_languages_keep_mains_answers(sub)
    got = answers(tmp / "names" if (tmp / "names").mkdir() is None else tmp, OTHER_NAMES)
    bad = [m for m in (check(got, k, p, "") for k, p, _, _ in OTHER_NAMES) if m]
    expect(not bad, "%d other-language name(s) moved:\n%s" % (len(bad), "\n".join(bad)))
    return "%s; %d names" % (out, len(OTHER_NAMES))


TESTS = [a_singular_swift_test_is_a_test_file, a_quick_spec_counts, a_java_test_outside_test_folder_counts,
         contest_and_latest_are_not_tests, other_languages_answer_as_before]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    sw.BASH, sw.GIT = resolve_binary("bash"), resolve_binary("git")
    sw.PKG = parser.parse_args().package.resolve()
    failed = 0
    with tempfile.TemporaryDirectory(prefix="uak names-") as tmp:
        for i, test in enumerate(TESTS):
            sub = Path(tmp) / str(i)
            sub.mkdir()
            try:
                print("PASS %s (%s)" % (test.__name__, test(sub)))
            except Exception as exc:  # noqa: BLE001
                failed += 1
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:2500]))
    print("SINGULAR_TEST_NAMES_RESULT %s" % ("PASS" if not failed else "FAIL"))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
