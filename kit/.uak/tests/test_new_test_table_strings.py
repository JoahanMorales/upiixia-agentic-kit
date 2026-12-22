#!/usr/bin/env python3
"""UAK-400: "tests only grow" reads a skip word inside a string of a NEW test file as data.
Why (UAK-256 and UAK-297): a new table test that holds skip words as strings, such as this file, needed a human allow.
The rule: in a file the branch ADDS, a match that lies wholly inside a string opened and closed on its line is data. Every
other match is still a skip, and so is every match the reader cannot place for certain (a regular expression, JSX, a
heredoc, a string of several lines, code interpolated in a string): a false finding costs a human one look, a hidden skip
costs a test. A file that exists on main reads as before. Languages read: Python, JavaScript/TypeScript, Go, Java, Kotlin,
Swift and shell; in any other file a skip word is a finding, as before.
Each row is one file of one repository, read by one real tf_findings call."""
import argparse
import tempfile
from pathlib import Path

import test_swift_tests as sw
from test_hack import expect, resolve_binary

SKIP = "a skip, only or todo was added"
PY, TS, TSX, SW = "tests/test_t.py", "src/t.test.ts", "src/t.test.tsx", "Tests/AppTests/TTests.swift"
GO, JAVA, KT, SH = "pkg/t_test.go", "src/test/TTest.java", "src/test/TTest.kt", "tests/t.sh"


def N(key, path, *lines):
    """A file the branch adds."""
    return (key, path, None, "\n".join(lines) + "\n")


DATA = [
    N("py-table", PY, "ROWS = [", '    ("js", "it.skip("),', "    ('mark', '@pytest.mark.skip'),", '    A("call", "t.py", \'    pytest.skip("later")\'),', "]"),
    N("py-escaped-quote", PY, 'ROWS = ["a \\" pytest.skip(1)", \'it\\\'s xit(1)\']'),
    N("py-raw-and-bytes", PY, 'ROWS = [r"\\@Ignore", b"t.Skip"]'),
    N("py-triple-on-one-line", PY, 'ROW = """it.skip("a")"""', "ROW2 = '''@Disabled'''"),
    N("py-after-a-docstring", PY, '"""It\'s a table', "of the reader's rows.", '"""', 'ROWS = ["it.skip("]'),
    N("py-after-a-docstring-in-apostrophes", PY, "'''The \"table", "rows'''", 'ROWS = ["it.skip("]'),
    N("py-after-a-comment", PY, "# it's a table", 'ROWS = ["it.skip("]  # don\'t'),
    N("py-fstring-text", PY, 'ROW = f"{name}: {{it.skip(}} {x!r:>4}" + "xit("'),
    N("py-after-fstrings-with-code", PY, "a = f\"{d['k']} {n / 2}\"", 'b = f"""{d["k"]}', '{n}"""', 'ROWS = [f"{d[\'k\']}", "it.skip("]'),
    N("py-continued-string", PY, "A = 'one \\", "two'", 'ROWS = ["it.skip("]'),
    N("py-crlf", PY, "ROWS = [\r", '    "it.skip(",\r', "]\r"),
    N("ts-table", TS, "const rows = [", "  'it.skip(',", '  "describe.only(",', "  `test.todo(`,", "];"),
    N("ts-after-comments", TS, "// don't", "/* it's", " don't */", "const row = 'it.skip(';"),
    N("ts-after-an-opener-in-a-comment", TS, "/* src/*.ts */", "const row = 'it.skip(';"),
    N("ts-template-text", TS, "const a = `${name} it.skip(`;", "const b = `", "it's`;", "const row = 'xit(';"),
    N("ts-after-a-template-with-code", TS, "const a = [`${b.join(', ')}`, 'it.skip('];"),
    N("ts-after-a-regex-line", TS, "const quote = /['\"]/;", "const row = 'it.skip(';"),
    N("ts-generics", TS, "const rows: Array<string> = ['it.skip('];", "const n = a < b;", "const more = ['xit('];"),
    N("other-language-without-a-skip", "tests/a.rb", 'it("adds") { expect(1).to eq(1) }'),
    N("tsx-before-any-jsx", TSX, "const rows = ['it.skip('];"),
    N("swift-table", SW, "let rows = [", '    "throw XCTSkip(",', '    "\\(name) XCTSkip(",', "]"),
    N("go-table", GO, "// don't", "var rows = []string{", '\t"t.Skip(1)", `t.Skip("\\`, "t.Skip",', "\t`t.Skip`,", "}", "var q = '\"'", 'var more = "t.Skip"'),
    N("java-table", JAVA, 'String[] rows = {"@Disabled", "@Ignore"};', "char q = '\"';", 'String more = "@Ignore";'),
    N("kt-table", KT, 'val rows = listOf("@Disabled", "${name} @Ignore", """@Ignore""")', 'val raw = """\\"""', 'val more = "@Ignore"'),
    N("sh-table", SH, "# don't", "rows='it.skip('", 'more="${x} pytest.skip( \\" $(date)"', "n=${#rows}; last='xit('", 'cat <<< "it.skip("'),
]

# The skip is code, or the reader cannot tell for certain that it is not.
REAL = [
    N("py-mark", PY, "@pytest.mark.skip", "def test_a():", "    assert 1"),
    N("py-mark-reason", PY, '@pytest.mark.skip(reason="flaky")'),
    N("py-call", PY, 'pytest.skip("why")'),
    N("py-after-a-string", PY, 'x = "a"; pytest.skip("b")'),
    N("py-between-strings", PY, "x = 'a' + pytest.skip('b') + 'c'"),
    N("py-beside-a-data-row", PY, 'ROWS = ["it.skip("]; pytest.skip("b")'),
    N("py-after-data-lines", PY, 'ROWS = ["it.skip("]', 'pytest.skip("b")'),
    N("py-escaped-backslash", PY, 'x = "a\\\\"; pytest.skip("b")'),
    N("py-commented", PY, "# it's off: pytest.skip('b')"),
    N("py-fstring-code", PY, 'x = f"a {pytest.skip(1)} b"'),
    N("py-fstring-nested-quote", PY, "x = f\"{f('a') or pytest.skip('b')}\""),
    N("py-fstring-same-quote", PY, 'x = f"{g("a") or pytest.skip("b")}"'),
    N("py-fstring-same-quote-triple", PY, 'x = f"""{g("""a""") or pytest.skip("""b""")}"""'),
    N("py-fstring-prefix-fr", PY, 'x = fR"{pytest.skip(1)}"'),
    N("py-tstring-code", PY, 'x = t"{pytest.skip(1)}"'),
    N("py-unclosed-quote", PY, "it's", "f('a', pytest.skip('b'))"),
    N("py-fstring-prefix-rf", PY, 'x = Rf"{pytest.skip(1)}"'),
    N("py-fstring-several-lines", PY, 'x = f"{', '1}", pytest.skip("b")'),
    N("py-triple-fstring-several-lines", PY, 'x = f"""{g(', '"""a""", pytest.skip("""b"""))}"""'),
    N("py-fstring-nested-over-lines", PY, 'x = f"{g("a",', '1)}", pytest.skip("b")'),
    N("py-multi-line-string", PY, 'exec("""', "pytest.skip('b')", '""")'),
    N("py-multi-line-string-quoted", PY, 'exec("""', "x = 'pytest.skip(1)'", '""")'),
    N("py-closes-a-docstring", PY, '"""doc', 'it\'s done"""; pytest.skip(\'b\')'),
    N("py-between-triples", PY, '"""doc', '""" + pytest.skip("b") + """', '"""'),
    N("py-continued-string-closes", PY, "x = 'a \\", "b'; pytest.skip('c')"),
    N("py-line-starts-with-plus-plus", PY, "x = 1 + \\", '++ len("""', "it's\"\"\"); pytest.skip('b')"),
    N("py-carriage-return", PY, "# a\r'''", "'''; pytest.skip('''b''')"),
    N("ts-skip", TS, 'it.skip("adds", () => {});'),
    N("ts-only-after-a-string", TS, "f('a'); it.only('b', () => {});"),
    N("ts-template-code", TS, "const x = `a ${it.skip('b')} c`;"),
    N("ts-template-nested", TS, "const x = `${f(`a`) + it.skip(`b`)}`;"),
    N("ts-template-several-lines", TS, "const x = `${f(", "`a`, it.skip(`b`))}`;"),
    N("ts-template-regex", TS, "const x = `${/}/.test(`a`) + it.skip(`b`)}`;"),
    N("ts-comment-apostrophe", TS, "/* don't */ it.skip('a', () => {});"),
    N("ts-comment-several-lines", TS, "/* a", "don't */ it.skip('a', () => {});"),
    N("ts-regex-quote", TS, "/'/.test(x); it.skip('a', () => {});"),
    N("ts-regex-backtick", TS, "const r = /`/;", "f(`a`); it.skip(`b`, () => {});"),
    N("ts-division-then-template", TS, "const a = b / c + `", "d`; it.skip(`e`, () => {});"),
    N("ts-division-then-continued-string", TS, "const a = b / c + 'd \\", "e'; it.skip('f', () => {});"),
    N("ts-line-comment-backtick", TS, "// a ` b", "it.skip(`b`, () => {});"),
    N("js-html-comment", "src/t.test.js", "<!-- `", "f(`a`), it.skip(`b`);"),
    N("js-html-comment-end", "src/t.test.js", "--> `", "f(`a`), it.skip(`b`);"),
    N("js-line-separator", "src/t.test.js", "// a\u2028/*", "don't */ it.skip('a', () => {});"),
    N("js-paragraph-separator", "src/t.test.js", "// a\u2029/*", "don't */ it.skip('a', () => {});"),
    N("tsx-text", TSX, "render(<p>don't</p>); it.skip('a', () => {});"),
    N("tsx-text-own-line", TSX, "const a = () => { return <p>", "don't</p> }; it.skip('a', () => {});"),
    N("tsx-return-no-space", TSX, "const a = () => { return<p>don't</p> }; it.skip('a', () => {});"),
    N("swift-skip", SW, 'throw XCTSkip("later")'),
    N("swift-after-a-string", SW, 'f("a"); throw XCTSkip("b")'),
    N("swift-interpolated", SW, 'let x = "a \\(try XCTSkip("b")) c"'),
    N("swift-interpolated-over-lines", SW, 'let x = "\\(g("a",', '1))"; throw XCTSkip("b")'),
    N("swift-regex-then-interpolation", SW, 'let x = f(/a/, "\\(g(', '1))"); throw XCTSkip("b")'),
    N("swift-regex-quote", SW, 'f(/"/); throw XCTSkip("b")'),
    N("swift-backtick-name", SW, 'func `a"b`() throws { throw XCTSkip("c") }'),
    N("swift-apostrophe", SW, "' throw XCTSkip( '"),
    N("swift-raw-string", SW, 'let x = #"a"b"#; throw XCTSkip("c")'),
    N("swift-nested-comment", SW, '/* /* */ a" */ throw XCTSkip("b")'),
    N("go-skip", GO, '\tt.Skip("later")'),
    N("go-raw-backslash", GO, "\tf(`\\`); t.Skip(`b`)"),
    N("java-disabled", JAVA, '    @Disabled("later")'),
    N("java-unicode-quote", JAVA, 'String a = "\\u0022; @Ignore(""+"") int b;'),
    N("kt-ignore", KT, '    @Ignore("later")'),
    N("kt-backtick-name", KT, "@Test fun `can't`() {}; @Ignore('b') fun b() {}"),
    N("kt-interpolated-over-lines", KT, 'val x = "${g("a",', '1)}"; @Ignore("b") fun b() {}'),
    N("kt-raw-backslash", KT, 'f("""\\"""); @Ignore("""b""")'),
    N("kt-four-quotes", KT, 'f("""a""""); @Ignore("b")'),
    N("sh-unquoted", SH, "echo 'a' pytest.skip( 'b'"),
    N("sh-command-in-a-string", SH, 'x="$(pytest.skip()"'),
    N("sh-heredoc", SH, "cat > t.py <<X", "it's", "f('a', pytest.skip('b'))", "X"),
    N("sh-escaped-quote", SH, "echo \\' pytest.skip( \\'"),
    N("sh-backtick-escape", SH, "x=`echo \\\\' pytest.skip( \\\\'`"),
    N("sh-raw-backslash", SH, "echo 'a\\' pytest.skip( 'b'"),
    N("sh-ansi-string", SH, "x=$'a\\'b' pytest.skip( 'c'"),
    N("other-language", "tests/t.rb", 'ROWS = ["it.skip("]'),
    N("long-line", PY, 'ROWS = ["' + "a" * 4000 + '", "it.skip("]'),
]


def answers(tmp, rows):
    """The findings of each row; the last file gives main a first commit and does not change."""
    return sw.file_answers(tmp, rows + [("base", "README.md", "x\n", "x\n")])


def check(tmp, rows, want):
    got = answers(tmp, rows)
    bad = ["%s: want %s, got %r" % (k, want or "no finding", got[k]) for k, _, _, _ in rows
           if (want not in got[k] or "\n" in got[k] if want else got[k])]
    expect(not bad, "%d of %d row(s) wrong:\n%s" % (len(bad), len(rows), "\n".join(bad)))
    return "%d rows" % len(rows)


def a_skip_word_in_a_string_of_a_new_table_is_data(tmp):
    return check(tmp, DATA, "")


def a_real_skip_in_a_new_file_is_still_refused(tmp):
    done = check(tmp, REAL, SKIP)
    got = answers(tmp / "named", [N("named", PY, 'ROWS = ["it.skip("]', 'pytest.skip("b")')])["named"]
    expect('added (pytest.skip("b"))' in got, "the finding names the skip, not the data row above it: " + got)
    return done


# On main a line that starts with "++ " is not read; a file without a skip has no finding at all.
NOT_EDITED = ("py-line-starts-with-plus-plus", "other-language-without-a-skip")


def an_edited_file_reads_as_before(tmp):
    """The same rows, added to a file that exists on main: every one is a finding, data or not."""
    rows = [(k, p, "other()\n", "other()\n" + text) for k, p, _, text in DATA + REAL if k not in NOT_EDITED]
    return check(tmp, rows, SKIP)


TESTS = [a_skip_word_in_a_string_of_a_new_table_is_data, a_real_skip_in_a_new_file_is_still_refused, an_edited_file_reads_as_before]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    sw.BASH, sw.GIT = resolve_binary("bash"), resolve_binary("git")
    sw.PKG = parser.parse_args().package.resolve()
    failed = 0
    with tempfile.TemporaryDirectory(prefix="uak table-") as tmp:
        for i, test in enumerate(TESTS):
            sub = Path(tmp) / str(i)
            (sub / "named").mkdir(parents=True)
            try:
                print("PASS %s (%s)" % (test.__name__, test(sub)))
            except Exception as exc:  # noqa: BLE001
                failed += 1
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:3500]))
    print("NEW_TEST_TABLE_STRINGS_RESULT %s" % ("PASS" if not failed else "FAIL"))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
