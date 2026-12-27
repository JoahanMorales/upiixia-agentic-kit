#!/usr/bin/env python3
"""UAK-400: "tests only grow" reads a skip word inside a string of a NEW test file as data.
Why (UAK-256 and UAK-297): a new table test that holds skip words as strings, such as this file, needed a human allow.
The rule: in a file the branch ADDS, a match that lies wholly inside a string opened and closed on its line is data. Every
other match is still a skip, and so is every match the reader cannot place for certain (a regular expression, JSX, a
heredoc, a string of several lines, code interpolated in a string): a false finding costs a human one look, a hidden skip
costs a test. A file that exists on main reads as before. Languages read: Python, JavaScript/TypeScript, Go, Java, Kotlin,
Swift and shell; in any other file a skip word is a finding, as before.
Each row is one file of one repository, read by one real tf_findings call.
Round 2 (the first review): a string that is RUN is not data. A file that hands a string to an evaluator of its own language
reads whole as on main, and so does a line that starts a process; in a Python f-string doubled braces are text only outside
an expression; in .js, .jsx and .tsx a "<" that may open JSX ends the reading. The f-string reader is held against Python's
own parser on 4,000 generated programs: it never calls data what the parser calls a skip.
Round 3 (macOS, run 50994234986): the awk of macOS cuts strings by bytes and matches by characters in a UTF-8 locale, so a
single byte of a character given to a match ended it ("towc: multibyte conversion failure") and the file's skip went
unseen. The reader now counts bytes in every locale, cuts the text it shows between characters, and a reader that ends
badly is a finding.
Round 4 (the second review): a run word reached through another spelling was not seen (`(exec)(…)`, `run = exec`,
`window.Function(…)`, `python3 -c"…"`). The run words are now WORDS: one of them anywhere in a new file, outside a string
and outside a comment, whatever stands before or after it, and the whole file reads as an edited one. The list is closed:
Python exec, eval, compile, __import__, importlib, runsource, runcode, cProfile, profile, pdb, timeit, builtins (and a
character outside ASCII in code, which Python may fold into one of them, and a coding line other than utf-8, ascii or
latin-1 in the first two lines); JS/TS eval, Function, _compile, vm, Reflect (and a backslash-u escape in code, which may spell
one), and setTimeout/setInterval unless the first argument is a function written there; shell: -c, -e, -p, --eval and
--print, glued to a quote or not, on any command that is not a plain tool. The price: `re.compile(` holds a listed word,
so a new file that uses it reads as an edited one (its string rows need a human allow, as on main).
Round 5 (the third review), shell only: `set -- python3 -c '…'` then `"$@"` runs the string, so `set` is a plain tool with
options alone; a flag (or `eval`) stays one when a line continuation, a redirection or a backtick follows it, and a flag
that a line continuation cuts may be one. A flag in a shell comment (`# python3 -c 'x'`) turns the file too: the safe side.
Round 7 (the fifth review): the reader only exempts. A line over 2,000 bytes in any language, a shape it does not follow, or a
string or comment still open at the end give the whole file main's answer, the rows above included.
Round 8 (the sixth review): the bound of a line is 2,000 bytes, a run of "#" in Swift is read once, and every mark at which
the reader stops has a timed file.
Round 9 (the seventh review): each line has a fixed cost (2 MB of empty lines took 7.6 s), so a file of more than 100,000
lines or 1,000,000 bytes turns too. The timed files are of the sizes that cost most, just under those bounds.
OUT OF REACH, by decision (amend of 2026-12-22): a real skip hidden behind any other way to run a string, such as a pipe
into an interpreter, a file that is generated and then run, or a name that is not in the list (a helper of another
module, `getattr(obj, "ex" + "ec")`, `globalThis["ev" + "al"]`; in shell a word written with quotes, `"eval"`, or cut by a
line continuation, or a flag not in the list, `perl -E`, `bash -ceu`, `bash -cx`), is not found, as other shapes are not found on main
either (`from pytest import skip; skip()`). A review rejects for a listed word that does not turn the file, or for a plain
skip in code read as data; not for such a shape."""
import argparse
import ast
import os
import random
import re
import subprocess
import tempfile
import time
from pathlib import Path

import test_swift_tests as sw
from test_hack import expect, resolve_binary

SKIP = "a skip, only or todo was added"
PY, TS, TSX, SW = "tests/test_t.py", "src/t.test.ts", "src/t.test.tsx", "Tests/AppTests/TTests.swift"
GO, JAVA, KT, SH = "pkg/t_test.go", "src/test/TTest.java", "src/test/TTest.kt", "tests/t.sh"
JS, JSX = "src/t.test.js", "src/t.test.jsx"
BATS = "tests/t.bats"
PYS, JSS = "pytest.skip('b')", "it.skip('a', () => {})"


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
    N("sh-table", SH, "# don't", "rows='it.skip('", 'more="${x} pytest.skip( \\" $(date)"', "n=${#rows}; last='xit('"),
    # Round 2. A word of the run list inside a string, or as an attribute of something else, runs nothing.
    N("py-run-words-as-data", PY, 'ROWS = ["exec(", "eval(", "it.skip("]', "V = ast.literal_eval(\"'xit('\")"),
    N("py-fstring-doubled-outside", PY, 'ROW = f"{{ pytest.skip(1) }} {x} {{{y}}} }}{{ it.skip("'),
    N("js-compare", JS, "for (let i = 0; i < n; i++) {}", "if (a <= b || 1 << 2 || a[0] < b || a<1) {}", "const rows = ['it.skip('];"),
    N("tsx-compare", TSX, "for (let i = 0; i < n; i++) {}", "const rows = ['it.skip('];"),
    N("js-timer-and-import", JS, "setTimeout(() => {}, 0);", "const m = await import('./m.js');", "const rows = ['it.skip('];"),
    N("sh-flags-of-plain-tools", SH, "n=$(grep -c 'it.skip(' f)", "[ -e f ] && rows='it.skip('", "sed -e 's/xit(/x/' f | wc -c"),
    # Round 4. A word of the run list in a string, in a comment, in a string of several lines or inside a longer name
    # turns nothing; neither does a timer whose first argument is a function written there.
    N("py-run-words-in-strings-and-comments", PY, "# exec, eval, compile and __import__ are words of the run list",
      'ROWS = ["exec", "eval(", "importlib", "it.skip("]  # builtins, pdb', '"""A docstring: runsource, runcode, cProfile,',
      'timeit and profile."""', "executor = precompile = evaluate = profiles = 1", 'MORE = ["xit("]'),
    N("py-coding-utf-8", PY, "#!/usr/bin/env python3", "# -*- coding: UTF_8 -*-", 'ROWS = ["it.skip("]'),
    N("py-coding-latin-1", PY, "# vim: set fileencoding=Latin-1 :", 'ROWS = ["it.skip("]'),
    N("py-coding-ascii", PY, "# coding=ascii", 'ROWS = ["it.skip("]'),
    N("py-coding-on-the-third-line", PY, "A = 1", "B = 2", "# coding: utf-7", 'ROWS = ["it.skip("]'),
    N("py-closing-line-then-a-row", PY, 'X = """a', 'b"""; ROWS = ["it.skip("]'),
    N("js-run-words-in-strings-and-comments", JS, "// eval and Function are on the run list; vm, Reflect and _compile too",
      "/* setTimeout(s)", "   setInterval(s) */", "const rows = ['eval(', \"new Function(\", `vm`, 'it.skip('];",
      "const evaluate = 1, functions = 2, vmx = 3, reflect = 4;"),
    N("ts-timers-of-functions", TS, "setTimeout(() => {}, 0);", "setInterval(function () {}, 5);", "setTimeout(async () => {}, 0);",
      "setTimeout(x => x, 0); setTimeout( (a, b) => a, 0); setInterval(async function f() {}, 5);", "const rows = ['it.skip('];"),
    N("js-names-near-run-in-context", JS, "const runInBand = 1, runIn = 2, Context = 3, execute = spawned;", "const rows = ['it.skip('];"),
    N("tsx-run-words-in-strings", TSX, "const rows = ['eval(', 'Function(', 'it.skip('];"),
    N("sh-flags-of-more-plain-tools", SH, "set -e", 'mkdir -p "$d"', "read -p 'xit( ?' a", "cp -p a b", "rows='it.skip('"),
    N("ts-name-ending-in-a-keyword", TS, "const n = xdefault<b>(1);", "const rows = ['it.skip('];"),
    N("bats-table", BATS, '@test "a table" {', "  rows='it.skip('", "}"),
]


def shells(*rows):
    """Each (key, line, …) as a new .sh file and inside a test of a new .bats file."""
    return [row for key, *lines in rows for row in (N("sh-" + key, SH, *lines), N("bats-" + key, BATS, '@test "a" {', *lines, "}"))]


# Round 5 (the third review). `set` with options alone runs nothing, and neither do its operands when none is a flag; an
# option read by a `case` is no flag of a command.
DATA += shells(
    ("set-options", "set -e", "set -euo pipefail", "set +x", "set -e -o pipefail", "set -o errexit -e", "rows='it.skip('"),
    ("set-operands", 'set -- "$@"', "set -- a b c", 'set -- "$1" more', "rows='it.skip('"),
    ("line-of-2000-bytes", "rows='it.skip('", "x='" + "a" * 1996 + "'"),
    ("case-of-options", 'case "$1" in', "  -e) x=1;;", "  -c|-p) x=2;;", "esac", "rows='it.skip('"),
)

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
    N("long-line", PY, 'ROWS = ["' + "a" * 2000 + '", "it.skip("]'),
    # Round 2, the first review's probes. Doubled braces inside an expression are two braces.
    N("py-fstring-doubled-in-and", PY, "x = f\"{ (0 and {{1} }) or pytest.skip('b') }\""),
    N("py-fstring-doubled-after-list", PY, "x = f\"{ [] and {{1} } or pytest.skip('b') }\""),
    N("py-fstring-doubled-in-lambda", PY, "x = f\"{(lambda: {{1} }) and pytest.skip('b')}\""),
    N("py-fstring-doubled-before-if", PY, "x = f\"{ {{1} } if 0 else pytest.skip('b') }\""),
    N("py-fstring-doubled-dict-key", PY, "x = f\"{0 or {{}: 1} or pytest.skip('b')}\""),
    N("py-fstring-doubled-in-comprehension", PY, "x = f\"{[{{1} }for _ in ()] or pytest.skip('b')}\""),
    N("py-fstring-nested-then-doubled", PY, "x = f\"{ {1}.pop() or pytest.skip('b') or {2: {3}}}\""),
    # Not Python: no valid f-string has a lone closing brace. The reader gives up there, as wherever it cannot tell.
    N("py-fstring-lone-brace", PY, "x = f\"} pytest.skip('b')\""),
    # An escape that is read: the first string ends at its second quote, not at the escaped one.
    N("py-escaped-quote-then-code", PY, 'x = "a\\" + "; pytest.skip("b") #"'),
    N("js-escaped-quote-then-code", JS, 'const x = "a\\" + "; it.skip("b", () => {}); //"'),
    N("js-escaped-backslash", JS, 'const x = "a\\\\"; it.skip("b", () => {});'),
    N("go-escaped-quote-then-code", GO, '\tx := "a\\" + "; t.Skip("b") //"'),
    N("go-escaped-backslash", GO, '\tx := "a\\\\"; t.Skip("b")'),
    N("java-escaped-quote-then-code", JAVA, 'String x = "a\\" + "; @Ignore("b") int y; //"'),
    N("java-escaped-backslash", JAVA, 'String x = "a\\\\"; @Ignore("b") int y;'),
    N("kt-escaped-quote-then-code", KT, 'val x = "a\\" + "; @Ignore("b") fun b() {} //"'),
    N("kt-escaped-backslash", KT, 'val x = "a\\\\"; @Ignore("b") fun b() {}'),
    N("swift-escaped-quote-then-code", SW, 'let x = "a\\" + "; throw XCTSkip("b") //"'),
    N("swift-escaped-backslash", SW, 'let x = "a\\\\"; throw XCTSkip("b")'),
    N("sh-escaped-quote-then-code", SH, 'x="a\\" + "; pytest.skip( "b" #"'),
    N("sh-escaped-backslash", SH, 'x="a\\\\"; pytest.skip( "b"'),
    # JSX: an apostrophe in its text is no quote. Any "<" that may open an element ends the reading.
    N("tsx-underscore-name", TSX, "render(<_P>don't</_P>); it.skip('a', () => {});"),
    N("js-underscore-name", JS, "render(<_P>don't</_P>); it.skip('a', () => {});"),
    N("jsx-underscore-name", JSX, "render(<_P>don't</_P>); it.skip('a', () => {});"),
    N("tsx-dollar-name", TSX, "render(<$P>don't</$P>); it.skip('a', () => {});"),
    N("tsx-accented-name", TSX, "render(<\u00c9l>don't</\u00c9l>); it.skip('a', () => {});"),
    N("tsx-after-throw", TSX, "throw<p>don't</p>; it.skip('a', () => {});"),
    N("tsx-after-typeof", TSX, "typeof<p>don't</p>; it.skip('a', () => {});"),
    N("tsx-after-void", TSX, "void<p>don't</p>; it.skip('a', () => {});"),
    N("tsx-after-a-name", TSX, "const a = b ? c<p>don't</p> : 0; it.skip('a', () => {});"),
    N("tsx-own-line", TSX, "render(", "<_P>don't</_P>); it.skip('a', () => {});"),
    N("tsx-space-before-the-name", TSX, "render(< p>don't</p>); it.skip('a', () => {});"),
    N("tsx-spaced-after-return", TSX, "const a = () => { return < p>don't</p> }; it.skip('a', () => {});"),
    N("tsx-spaced-after-a-condition", TSX, "if (a) < p>don't</p>; it.skip('a', () => {});"),
    N("tsx-fragment", TSX, "render(<>don't</>); it.skip('a', () => {});"),
    N("tsx-at-the-end-of-a-line", TSX, "render(<", "p>don't</p>); it.skip('a', () => {});"),
    # A string that is run is not data: the file reads whole as on main.
    N("py-exec", PY, "exec(\"pytest.skip('b')\")"),
    N("py-eval", PY, "eval(\"pytest.skip('b')\")"),
    N("py-compile", PY, "c = compile(\"pytest.skip('b')\", 'f', 'single')"),
    N("py-exec-of-a-name", PY, "code = \"pytest.skip('b')\"", "exec(code)"),
    N("py-exec-on-the-next-line", PY, "exec(", "    \"pytest.skip('b')\"", ")"),
    N("py-builtins-eval", PY, "builtins.eval(\"pytest.skip('b')\")"),
    N("py-timeit", PY, "timeit.timeit(\"pytest.skip('b')\")"),
    N("py-doctest", PY, 'def f():', '    """%s pytest.skip(1)"""' % (">" * 3)),
    N("py-shell-string", PY, "subprocess.run(\"python3 -c 'import pytest; pytest.skip(1)'\", shell=True)"),
    N("py-os-system", PY, "os.system(\"python3 -c 'pytest.skip(1)'\")"),
    N("js-eval", JS, "eval(\"it.skip('a', () => {})\");"),
    N("js-indirect-eval", JS, "(0, eval)(\"it.skip('a', () => {})\");"),
    N("js-new-function", JS, "new Function(\"it.skip('a', () => {})\")();"),
    N("js-function-of-a-name", JS, "const s = \"it.skip('a', () => {})\";", "Function(s)();"),
    N("js-constructor-of-a-function", JS, "[].map.constructor(\"it.skip('a', () => {})\")();"),
    N("js-timer-string", JS, "setTimeout(\"it.skip('a', () => {})\", 0);"),
    N("js-vm", JS, "vm.runInThisContext(\"it.skip('a', () => {})\");"),
    N("js-import-data", JS, "await import(\"data:text/javascript,it.skip('a', () => {})\");"),
    N("js-import-of-a-name", JS, "const u = \"data:text/javascript,it.skip('a', () => {})\";", "await import(u);"),
    N("js-child-process", JS, "execSync(\"node -e 'it.skip(1)'\");"),
    N("ts-eval", TS, "eval(\"it.skip('a', () => {})\");"),
    N("sh-bash-c", SH, "bash -c 'pytest.skip( 1'"),
    N("sh-sh-c", SH, 'sh -c "pytest.skip( 1"'),
    N("sh-login-shell", SH, "bash -lc 'pytest.skip( 1'"),
    N("sh-python-c", SH, "python3 -c \"pytest.skip('b')\""),
    N("sh-node-e", SH, "node -e \"it.skip('a')\""),
    N("sh-eval", SH, 'eval "pytest.skip( 1"'),
    N("sh-here-string", SH, 'cat <<< "it.skip("'),
    N("sh-interpreter-in-a-variable", SH, "\"$PY\" -c 'pytest.skip(1)'"),
    N("sh-run-of-a-variable", SH, "s='pytest.skip(1)'", 'python3 -c "$s"'),
    N("sh-after-a-plain-tool", SH, "grep -c x f; python3 -c 'pytest.skip(1)'"),
    N("go-command", GO, '\texec.Command("sh", "-c", "t.Skip").Run()'),
    N("java-script-engine", JAVA, 'engine.eval("@Ignore");'),
    N("java-runtime", JAVA, 'Runtime.getRuntime().exec("@Ignore");'),
    N("kt-script-engine", KT, 'ScriptEngineManager().getEngineByExtension("kts").eval("@Ignore")'),
    N("swift-script", SW, 'JSContext()!.evaluateScript("XCTSkip(")'),
    N("swift-process", SW, 'try Process.run(sh, arguments: ["-c", "XCTSkip("])'),
    # Round 4, the second review's shapes: a run word reached through another spelling. A listed word anywhere in code.
    N("py-exec-in-parentheses", PY, '(exec)("%s")' % PYS),
    N("py-exec-given-to-map", PY, 'list(map(exec, ["%s"]))' % PYS),
    N("py-exec-under-another-name", PY, "run = exec", 'run("%s")' % PYS),
    N("py-exec-dunder-call", PY, 'exec.__call__("%s")' % PYS),
    N("py-exec-in-a-list", PY, '[exec][0]("%s")' % PYS),
    N("py-exec-partial", PY, 'functools.partial(exec, "%s")()' % PYS),
    N("py-exec-continued-line", PY, "exec\\", '("%s")' % PYS),
    N("py-eval-under-another-name", PY, "from builtins import eval as e", 'e("%s")' % PYS),
    N("py-eval-as-an-argument", PY, 'apply(eval, "%s")' % PYS),
    N("py-compile-under-another-name", PY, "c = compile", 'c("%s", "f", "single")' % PYS),
    N("py-dunder-import", PY, 'getattr(__import__("built" + "ins"), "ex" + "ec")("%s")' % PYS),
    N("py-dunder-import-then-exec", PY, '__import__("builtins").exec("%s")' % PYS),
    N("py-importlib", PY, 'getattr(importlib.import_module("built" + "ins"), "ex" + "ec")("%s")' % PYS),
    N("py-importlib-imported", PY, "from importlib import import_module as m", 'getattr(m("built" + "ins"), "ex" + "ec")("%s")' % PYS),
    N("py-dunder-builtins", PY, '__builtins__.__dict__["ex" + "ec"]("%s")' % PYS),
    N("py-builtins-word", PY, "import builtins as b", 'getattr(b, "ex" + "ec")("%s")' % PYS),
    N("py-cprofile", PY, 'cProfile.run("%s")' % PYS),
    N("py-profile", PY, 'profile.run("%s")' % PYS),
    N("py-profile-imported", PY, "import profile as p", 'p.run("%s")' % PYS),
    N("py-pdb", PY, 'pdb.run("%s")' % PYS),
    N("py-runsource", PY, 'code.InteractiveInterpreter().runsource("%s")' % PYS),
    N("py-runcode", PY, "r = code.InteractiveInterpreter().runcode", 'r("%s")' % PYS),
    N("py-timeit-imported", PY, "from timeit import repeat as r", 'r("%s")' % PYS),
    # Python folds some characters outside ASCII into ASCII ones in a name: this is exec.
    N("py-name-outside-ascii", PY, '\uff45xec("%s")' % PYS),
    # The cost of the word rule: `re.compile` holds a listed word, so the file reads as an edited one.
    N("py-re-compile-turns-the-file", PY, 'P = re.compile("a")', 'ROWS = ["it.skip("]'),
    # A coding line: the bytes of a string may end elsewhere than this reader thinks (in UTF-7 "+ACI-" is a quote).
    N("py-coding-utf-7", PY, "# coding: utf-7", 'x = "a+ACI-; pytest.skip(+ACI-b+ACI-) #"'),
    N("py-coding-on-the-second-line", PY, "#!/usr/bin/env python3", "# -*- coding: UTF_7 -*-", 'x = "a+ACI-; pytest.skip(+ACI-b+ACI-) #"'),
    N("py-coding-unicode-escape", PY, "# vim: set fileencoding=unicode_escape :", "x = \"a\\x22; pytest.skip('b') #\""),
    N("py-coding-equals", PY, "# coding=raw-unicode-escape", "x = \"a\\u0022; pytest.skip('b') #\""),
    N("py-coding-utf-8-then-more", PY, "# coding: utf-8-x", 'ROWS = ["it.skip("]'),
    N("js-global-function", JS, 'new globalThis.Function("%s")();' % JSS),
    N("js-window-function", JS, 'window.Function("%s")();' % JSS),
    N("js-function-call", JS, 'Function.call(null, "%s")();' % JSS),
    N("js-function-apply", JS, 'Function.apply(null, ["%s"])();' % JSS),
    N("js-function-in-parentheses", JS, '(Function)("%s")();' % JSS),
    N("js-reflect-construct", JS, 'Reflect.construct(Function, ["%s"])();' % JSS),
    N("js-reflect-get", JS, 'Reflect.get(globalThis, "Func" + "tion")("%s")();' % JSS),
    N("js-function-tag", JS, "Function`%s`();" % JSS),
    N("js-function-under-another-name", JS, "const F = Function;", 'new F("%s")();' % JSS),
    N("js-module-compile", JS, 'module._compile("%s", "m.js");' % JSS),
    N("js-timer-of-a-name", JS, 'const s = "%s";' % JSS, "setTimeout(s, 0);"),
    N("js-interval-of-a-name", JS, 'const s = "%s";' % JSS, "setInterval(s, 5);"),
    N("js-timer-under-another-name", JS, "const t = setTimeout;", 't("%s", 0);' % JSS),
    N("js-timer-of-a-parenthesis", JS, 'const s = "%s";' % JSS, "setTimeout((s), 0); x => x;"),
    N("js-timer-on-global", JS, 'globalThis.setTimeout("%s", 0);' % JSS),
    N("js-eval-under-another-name", JS, "const e = eval;", 'e("%s");' % JSS),
    N("js-eval-optional-call", JS, 'globalThis.eval?.("%s");' % JSS),
    N("js-eval-escaped-name", JS, '\\u0065val("%s");' % JSS),
    # Neither `vm` nor any other listed word: the name alone turns the file. And a call of a name that holds "spawn".
    N("js-run-in-context", JS, 'const r = "%s";' % JSS, "script.runInThisContext();"),
    N("js-spawn-in-a-name", JS, 'respawnSync ("%s");' % JSS),
    N("js-vm-word", JS, "const { Script: S } = vm;", 'const r = "runIn" + "This" + "Context"; new S("%s")[r]();' % JSS),
    N("ts-global-function", TS, 'new globalThis.Function("%s")();' % JSS),
    N("ts-function-apply", TS, 'Function.apply(null, ["%s"])();' % JSS),
    N("ts-reflect-construct", TS, 'Reflect.construct(Function, ["%s"])();' % JSS),
    N("ts-timer-of-a-name", TS, 'const s: string = "%s";' % JSS, "setTimeout(s as any, 0);"),
    N("ts-module-compile", TS, '(module as any)._compile("%s", "m.js");' % JSS),
    N("tsx-window-function", TSX, 'window.Function("%s")();' % JSS),
    N("tsx-function-under-another-name", TSX, "const F = Function;", 'new F("%s")();' % JSS),
    N("tsx-function-tag", TSX, "Function`%s`();" % JSS),
    N("tsx-timer-of-a-name", TSX, 'const s = "%s";' % JSS, "setTimeout(s, 0);"),
    N("jsx-function-call", JSX, 'Function.call(null, "%s")();' % JSS),
    # Shell: the flag glued to its quote, and the other flags that hand a string to an interpreter.
    N("sh-python-c-glued", SH, 'python3 -c"%s"' % PYS),
    N("sh-bash-c-glued", SH, "bash -c'pytest.skip( 1'"),
    N("sh-bash-c-glued-to-a-variable", SH, "s='pytest.skip( 1'", 'bash -c"$s"', "bash -c$s"),
    N("sh-node-e-glued", SH, 'node -e"it.skip(\'a\')"'),
    N("sh-node-eval", SH, 'node --eval "it.skip(\'a\')"'),
    N("sh-node-eval-equals", SH, 'node --eval="it.skip(\'a\')"'),
    N("sh-node-p", SH, 'node -p "it.skip(\'a\')"'),
    N("sh-node-p-glued", SH, 'node -p"it.skip(\'a\')"'),
    N("sh-node-pe", SH, 'node -pe "it.skip(\'a\')"'),
    N("sh-node-print", SH, 'node --print "it.skip(\'a\')"'),
    N("sh-perl-ne", SH, "perl -ne 'pytest.skip( 1'"),
    N("sh-after-mkdir", SH, 'mkdir -p d; node -p "it.skip(\'a\')"'),
    N("bats-bash-c-glued", BATS, '@test "a" {', "  run bash -c'pytest.skip( 1'", "}"),
    N("bats-python-c-glued", BATS, '@test "a" {', '  run python3 -c"%s"' % PYS, "}"),
    N("bats-node-eval", BATS, '@test "a" {', '  run node --eval "it.skip(\'a\')"', "}"),
    N("bats-skip-in-code", BATS, '@test "a" {', "  pytest.skip( 1", "}"),
    # Two rules a mutation of the second review survived. The closing line of a string of several lines stays code
    # (its text before the closing mark is not dropped); `await` before a spaced "<" may open JSX.
    N("py-skip-on-the-closing-line", PY, 'X = """a', 'pytest.skip(1) """'),
    N("ts-skip-on-the-closing-line", TS, "const x = `a", "it.skip('b') `;"),
    N("go-skip-on-the-closing-line", GO, "var x = `a", "t.Skip(1) `"),
    N("tsx-spaced-after-await", TSX, "const a = await < P>don't</P>; it.skip('a', () => {});"),
    # The look back is short, and still sees a whole keyword; a comment between two words keeps them two.
    N("ts-return-no-space", TS, "const a = () => { return<p>don't</p> }; it.skip('a', () => {}); // don't"),
    N("js-eval-after-a-comment", JS, 'void/**/eval("%s");' % JSS),
]

# Round 5 (the third review). The operands of `set` are a command once "$@" runs them, with "--", "-" or neither before
# them; a flag is a flag when a line continuation, a redirection or a backtick stands right after it or the continuation cuts it.
ITS = "it.skip(\"a\")"
REAL += shells(
    ("set-python-c", "set -- python3 -c 'pytest.skip(1)'", '"$@"'),
    ("set-bash-c", "set -- bash -c 'pytest.skip( 1'", '"$@"'),
    ("set-node-e", "set -- node -e '%s'" % ITS, '"$@"'),
    ("set-node-eval", "set -- node --eval '%s'" % ITS, '"$@"'),
    ("set-python-c-of-a-variable", "s='pytest.skip(1)'", 'set -- python3 -c "$s"', '"$@"'),
    ("set-the-flag-alone", "set -- -c 'pytest.skip(1)'", 'python3 "$@"'),
    ("set-without-dashes", "set python3 -c 'pytest.skip(1)'", '"$@"'),
    ("set-one-dash", "set - python3 -c 'pytest.skip(1)'", '"$@"'),
    ("set-options-then-operands", "set -eo pipefail -- python3 -c 'pytest.skip(1)'", '"$@"'),
    ("python-c-continued", "python3 -c\\", "'pytest.skip(1)'"),
    ("bash-c-continued", "bash -c\\", "  'pytest.skip( 1'"),
    ("node-e-continued", "node -e\\", "'%s'" % ITS),
    ("node-p-continued", "node -p\\", "'%s'" % ITS),
    ("node-eval-continued", "node --eval\\", " '%s'" % ITS),
    ("perl-e-then-an-escaped-blank", "perl -e\\ 'pytest.skip( 1'"),
    ("eval-continued", "eval\\", " 'pytest.skip( 1'"),
    ("python-c-cut", "python3 -\\", "c 'pytest.skip(1)'"),
    ("node-eval-cut", "node --ev\\", "al '%s'" % ITS),
    ("perl-0ne", "perl -0ne 'pytest.skip( 1'"),
    ("python-c-redirected", "python3 -c>/dev/null 'pytest.skip(1)'"),
    ("python-c-redirected-input", "python3 -c</dev/null 'pytest.skip(1)'"),
    ("python-c-of-a-backtick", "s='pytest.skip(1)'", 'python3 -c`echo "$s"`'),
    ("eval-redirected", "eval>/dev/null 'pytest.skip( 1'"),
    ("eval-redirected-input", "eval</dev/null 'pytest.skip( 1'"),
    # Round 6: a shell line over 2,000 bytes is not read for flags; the whole file reads as an edited one.
    ("line-of-2001-bytes", "rows='it.skip('", "x='" + "a" * 1997 + "'"),
    ("eval-then-a-variable", "eval$IFS'pytest.skip( 1'"),
)


# Round 7 (the fifth review): the reader loses its place in a quote or a comment and takes code for a string. Where it is not
# sure, the whole file reads as on main. The last line of each row closes the quote the wrong reading leaves open, so that
# the rule of the string open at the end does not answer for the rule the row is about.
AFTER_TEXT = ("echo 'a' pytest.skip( 'b'", "# '")  # the quote before was text: 'a' and 'b' are strings
AFTER_QUOTE = ("b' pytest.skip( 'c'", "# '")  # the quote before was open: it closes at b
REAL += shells(
    ("comment-after-a-pattern", "case x in", "a)# don't care", *AFTER_TEXT, ";; esac"),
    ("comment-after-a-function", "helper()# it's", "{ :; }", *AFTER_TEXT),
    ("comment-after-a-subshell", "(cd /tmp && ls)# it's here", *AFTER_TEXT),
    ("comment-after-arithmetic", "((x=1))# it's", *AFTER_TEXT),
    ("hash-after-a-continuation", "echo foo\\", "#'a", *AFTER_QUOTE),
    ("hash-after-an-escaped-blank", "echo a\\ #'a", *AFTER_QUOTE),
    ("ansi-string-after-a-continuation", "echo $\\", "'a\\'b' pytest.skip( 'c'", "# '"),
    # The same defect in the shapes the author tried after them.
    ("hash-after-an-escaped-mark", "echo a\\;#'a", *AFTER_QUOTE),
    ("hash-after-a-substitution", "echo $(x)#'a", *AFTER_QUOTE),
    ("hash-in-an-expansion", "echo ${a/ #'a", *AFTER_QUOTE, "}"),
    ("hash-in-a-pattern-group", "[[ $x == @(a| #'a", "b' ) ]]; pytest.skip( 'c'", "# '"),
    ("heredoc-after-a-continuation", "cat <\\", "<X", "it's", "X", *AFTER_TEXT),
    ("substitution-cut-in-a-string", 'x="$\\', '(echo ")" pytest.skip( ")")"', '# "'),
    ("string-open-at-the-end", "rows='it.skip('", "x='a"),
    # Round 8: a "#" inside (( )) is no comment, so its quote is open; in ${ cmd; } (ksh, bash 5.3) it is one, and hides the "}".
    ("hash-in-an-arithmetic-command", "(( x = 1 #'a", "b' )); pytest.skip( 'c'", "# '"),
    ("comment-in-a-command-between-braces", "echo ${ ls # } it's", "}", *AFTER_TEXT),
)
REAL += [
    N("kt-nested-comment-slash", KT, '/* /*/ */ " */ @Ignore("b") fun b() {} //"'),
    N("swift-nested-comment-slash", SW, '/* /*/ */ " */ throw XCTSkip("b") //"'),
    N("kt-four-quotes-then-closed", KT, 'f("""a""""); @Ignore("b") fun b() {} //"'),
    N("swift-raw-string-then-closed", SW, 'let x = #"a"b"#; throw XCTSkip("c") //"'),
    N("swift-regex-of-several-lines", SW, "let r = #/", ' "', '/#; f("a"); throw XCTSkip("b") //"'),
    N("swift-regex-with-a-backslash-at-the-end", SW, "let r = #/", ' "\\', '/#; f("a"); throw XCTSkip("b") //"'),
    N("js-html-comment-end-after-a-comment", JS, "/*", "*/ --> `", "f(`a`), it.skip(`b`); // `"),
    N("ts-template-brace-before-an-expression", TS, "const x = `${f({}) + it.skip('b')} ${y}`;"),
    N("ts-html-comment-after-a-name", TS, "x<!-- 'a' `", "f(`a`), it.skip(`b`); // `"),
    N("java-unicode-quote-then-closed", JAVA, 'Object a = f("a\\u0022); @Ignore("b") void t() {} //"'),
    N("ts-comment-open-at-the-end", TS, "const rows = ['it.skip('];", "/* a"),
    N("py-row-above-a-long-line", PY, 'ROWS = ["it.skip("]', "x = '" + "a" * 1995 + "'"),
    N("js-row-above-a-long-line", JS, "const rows = ['it.skip('];", "const x = '" + "a" * 1988 + "';"),
    # A file whose place is lost reads as on main whole, the rows above that place included.
    N("py-row-above-an-unclosed-quote", PY, 'ROWS = ["it.skip("]', "it's"),
]
DATA += shells(
    ("comments-that-are-sure", "a() { :; } # it's", "x=1; # don't", "case x in", "a)#none", ";; esac", "echo a \\", "# it's", "rows='it.skip('"),
    ("expansions", "echo ${#a} ${a#b} ${a:-b c} $# $a", "rows='it.skip('"),
    ("continued-words", "echo a \\", "  'b' c\\", "d", "rows='it.skip('"),
)
DATA += [
    N("js-line-of-2000-bytes", JS, "const x = '" + "a" * 1987 + "';", "const rows = ['it.skip('];"),
    N("kt-comments", KT, "/* a */ val a = 1 /*/ b */", 'val rows = listOf("@Ignore")'),
]
# Round 9: the added lines of one file are read up to 100,000 lines and up to 1,000,000 bytes, their ends of line counted;
# one more and the file turns, the data row above that place and the one after it included.
TABLE, FULL = 'ROWS = ["it.skip("]', "#" + "a" * 1998
DATA += [
    N("py-file-of-100000-lines", PY, TABLE, *["x"] * 99999),
    N("py-file-of-1000000-bytes", PY, TABLE + "#" + "a" * (1998 - len(TABLE)), *[FULL] * 499),
]
REAL += [
    N("py-row-above-line-100001", PY, TABLE, *["x"] * 100000),
    N("py-row-on-line-100001", PY, *["x"] * 100000 + [TABLE]),
    N("py-row-above-byte-1000001", PY, TABLE + "#" + "a" * (1999 - len(TABLE)), *[FULL] * 499),
    N("py-row-on-byte-1000001", PY, *[FULL] * 499 + [TABLE + "#" + "a" * (1999 - len(TABLE))]),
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
    (tmp / "turned").mkdir()
    got = answers(tmp / "turned", [N("turned", PY, "it's", TABLE, 'pytest.skip("b")')])["turned"]
    expect("added (" + TABLE + ")" in got, "a file that turned names its first match, as on main: " + got)
    return done


# On main a line that starts with "++ " is not read; a file without a skip has no finding at all.
NOT_EDITED = ("py-line-starts-with-plus-plus", "other-language-without-a-skip")


def an_edited_file_reads_as_before(tmp):
    """The same rows, added to a file that exists on main: every one is a finding, data or not."""
    rows = [(k, p, "other()\n", "other()\n" + text) for k, p, _, text in DATA + REAL if k not in NOT_EDITED]
    return check(tmp, rows, SKIP)


# ---- The f-string reader against Python's own parser. One-line programs from a small grammar: braces that nest, quotes,
# format specs, conversions, lambdas, dict and set displays, comprehensions, and one skip call inside or outside an
# expression. `ast` says whether the program CALLS skip; the reader must never call such a program data.
CALL = "pytest.skip('b')"
ATOMS = ["x", "1", "[]", "()", "{1}", "{}", "{1: 2}", "{{1}}", "{{1} }", "{ {1}}", "{{}: 1}", "(lambda: 0)", "(lambda: {1})",
         "(lambda: {{1} })", "[y for y in ()]", "[{1} for _ in ()]", "[{{1} }for _ in ()]", "{k: 1 for k in ()}", "d['k']",
         "'a'", "'}'", "'{'", "'{{'", "'}}'", "g('a')", "{2: {3}}", "{1}.pop()", "(0 and {{1} })", "x[{1: 2}[1]]"]
TAILS = ["", "", "", "!r", "!s", ":>4", "!r:>4", ":{w}", ":{w}.{p}", "=", " ", ":}}", ":{{"]
TEXT = ["a", " ", "{{", "}}", "{{ " + CALL + " }}", CALL, "{{" + CALL, "}} ", "{{}}", "\\n", "}", "{", "#"]
JOIN = [" or ", " and ", " if 0 else ", " or ", ", "]


def program(rnd):
    def expression(with_call):
        parts = [rnd.choice(ATOMS) for _ in range(rnd.randint(1, 3))]
        if with_call:
            parts.insert(rnd.randint(0, len(parts)), CALL)
        text = parts[0]
        for part in parts[1:]:
            text += rnd.choice(JOIN) + part
        if rnd.random() < 0.2:
            text = "(" + text + ")"
        return "{" + rnd.choice(["", "", " "]) + text + rnd.choice(TAILS) + rnd.choice(["", "", " "]) + "}"
    inside = rnd.random() < 0.45
    body = [rnd.choice(TEXT) for _ in range(rnd.randint(0, 3))]
    for k in range(rnd.randint(1, 2)):
        body.insert(rnd.randint(0, len(body)), expression(inside and k == 0))
    line = "x = " + rnd.choice(["f", "f", "f", "F", "rf", "fr", ""]) + '"' + "".join(body) + '"'
    end = rnd.random()
    if end < 0.15:
        line += "; " + CALL
    elif end < 0.3:
        line += ' + "' + CALL + '"'
    elif CALL not in line:
        line += ' + f"{{' + CALL + '}}"'
    return line


def calls_skip(line):
    """True or False by Python's parser; None when the line is not Python here."""
    try:
        tree = ast.parse(line)
    except (SyntaxError, ValueError):
        return None
    return any(isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "skip" for n in ast.walk(tree))


def reader_answers(tmp, lines):
    """What the reader of tf_findings says of each line as the only line of a new .py file: 'data', 'skip' or 'blind'
    (it gave up and found the skip by reading as on main). The functions are the library's own text, run in one awk."""
    lib = (sw.PKG / ".uak/bin/lib/tests.sh").read_text(encoding="utf-8")
    start, end = lib.find("          function language(f) {"), lib.find("          nw && /^@@/")
    expect(0 < start < end, "the reader's functions are where this test reads them (language … up to the first rule)")
    driver = ('BEGIN { sk = ENVIRON["TF_SKIP"] }\n' + lib[start:end] +
              '{ whole = cont = mark = many = glue = 0; q = ""; language("t.py"); c = code($0); r = runs(c, $0) || whole || q != ""\n'
              '  print ((r ? $0 : c) ~ sk) ? (r ? "blind" : "skip") : "data" }\n')
    (tmp / "driver.awk").write_text(driver, encoding="utf-8", newline="\n")
    (tmp / "lines.txt").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    got = sw.sh('TF_SKIP=$TF_SKIP awk -f "%s" "%s"' % ((tmp / "driver.awk").as_posix(), (tmp / "lines.txt").as_posix())).split()
    expect(len(got) == len(lines), "one answer per program: %d of %d" % (len(got), len(lines)))
    return got


def no_fstring_program_hides_a_skip_call(tmp):
    rnd = random.Random(400)
    lines = sorted({program(rnd) for _ in range(4000)})
    truth = [calls_skip(line) for line in lines]
    got = reader_answers(tmp, lines)
    python = [i for i, t in enumerate(truth) if t is not None]
    calls = [i for i in python if truth[i]]
    expect(len(python) >= 2000 and len(calls) >= 300 and len(python) - len(calls) >= 300,
           "the grammar gives enough of both kinds: %d programs, %d that call skip" % (len(python), len(calls)))
    missed = [lines[i] for i in calls if got[i] == "data"]
    expect(not missed, "%d program(s) call skip and read as data:\n%s" % (len(missed), "\n".join(missed[:20])))
    data = sum(1 for i in python if not truth[i] and got[i] == "data")
    expect(data >= 100, "programs that only hold the word in text still read as data: %d" % data)
    # The same answer from the real gate, on a sample of each kind (one file per program, one tf_findings call).
    sample = [i for i in calls][:40] + [i for i in python if not truth[i] and got[i] == "data"][:40]
    real = answers(tmp, [N("g%04d" % i, PY, lines[i]) for i in sample])
    wrong = [lines[i] for i in sample if bool(real["g%04d" % i]) != (got[i] != "data")]
    expect(not wrong, "the gate and the reader's functions agree: " + "\n".join(wrong[:10]))
    gave_up = sum(1 for i in python if got[i] == "blind")
    false = sum(1 for i in python if not truth[i] and got[i] != "data")
    return "%d programs Python parses, %d call skip, 0 read as data; %d given up, %d false findings" % (
        len(python), len(calls), gave_up, false)


# ---- Round 3: bytes and characters. Text outside ASCII next to every mark the reader stops at.
E, ZH, FACE, RU = "\u00e9", "\u4e2d", "\U0001f600", "\u043f\u0440\u043e\u043f\u0443\u0441\u043a"
WORLD_DATA = [
    N("py-accents", PY, 'ROWS = ["a\u00f1o", "%s it.skip(", \'%s\']  # ni\u00f1o\'s' % (RU, FACE)),
    N("ts-accents", TS, "const rows = ['%s', '%s it.skip(', `%s`];" % (E, RU, ZH)),
    N("sh-accent-before-a-hash", SH, "x=\u00f1#a; rows='it.skip('"),
    N("go-accents", GO, 'var rows = []string{"%s t.Skip", `%s`}' % (RU, FACE)),
]
WORLD_REAL = [
    N("py-accent-then-code", PY, 'x = "%s"; pytest.skip("%s")' % (E, RU)),
    N("ts-accent-before-less-than", TS, "const n = \u00f1<b; const rows = ['it.skip('];"),
    N("tsx-accent-after-less-than", TSX, "const n = a <%s; const rows = ['it.skip('];" % E),
    N("jsx-wide-name", JSX, "render(<%s>don't</%s>); it.skip('a', () => {});" % (ZH, ZH)),
    N("sh-accent-before-a-quote", SH, "echo \u00f1'a' pytest.skip( 'b'"),
]
# A shown line is cut at 90 bytes: a character of 2, 3 or 4 bytes at every place across the cut.
CUT = [(ch, k) for ch in (E, ZH, FACE) for k in range(len(ch.encode("utf-8")))]
CUT_SKIP = [N("cut-skip-%d-%d" % (len(ch.encode("utf-8")), k), PY, 'pytest.skip("' + "a" * k + ch * 40 + '")') for ch, k in CUT]
CUT_LOST = [("cut-lost-%d-%d" % (len(ch.encode("utf-8")), k), PY, '    assert f() == "%s"\n' % ("a" * k + ch * 40), "    pass\n")
            for ch, k in CUT]
CUT_CONFIG = [("cut-config-%d-%d" % (len(ch.encode("utf-8")), k), "pyproject.toml", "x\n",
               'x\naddopts = "--deselect tests/%s"\n' % ("a" * k + ch * 40)) for ch, k in CUT]
# A pattern as text: `re.compile` holds a word of the run list, and this file is itself a new table of skip words.
SHOWN = r"(?:added|removed|run) \((.*)\)$"


def locales():
    """C, and the UTF-8 locales this machine has; None is the caller's own."""
    try:
        have = subprocess.run([sw.BASH, "-c", "locale -a"], capture_output=True).stdout.decode("ascii", "replace")
    except OSError:
        have = ""
    names = {x.strip().lower().replace("-", "") for x in have.splitlines()}
    return [None, "C"] + [x for x in ("C.UTF-8", "en_US.UTF-8") if x.lower().replace("-", "") in names]


def gate(repo, locale=None, before="", env=None):
    """tf_findings on a repository file_answers built: its output and what it wrote as errors, as bytes."""
    e = dict(os.environ, **(env or {}))
    if locale:
        e = {k: v for k, v in e.items() if k != "LANG" and not k.startswith("LC_")}
        e["LC_ALL"] = locale
    script = ". '%s/.uak/bin/lib/tests.sh'; %s d=$(mktemp -d); tf_findings '%s' main...feat \"$d\"; rm -rf \"$d\"" % (
        sw.PKG.as_posix(), before, repo.as_posix())
    r = subprocess.run([sw.BASH, "-c", script], capture_output=True, env=e)
    return r.stdout, r.stderr


def by_row(rows, out):
    got = {k: [] for k, _, _, _ in rows}
    for line in out.splitlines():
        m = re.search(r"r(\d{3})/", line)
        expect(m, "a finding names no row: " + line)
        got[rows[int(m.group(1))][0]].append(line)
    return got


def the_reader_is_the_same_in_every_locale(tmp):
    data = [r for r in DATA if not r[3].isascii()] + WORLD_DATA
    real = [r for r in REAL if not r[3].isascii()] + WORLD_REAL + CUT_SKIP
    rows = data + real + CUT_LOST + CUT_CONFIG
    expect(len(real) - len(WORLD_REAL) - len(CUT_SKIP) >= 3, "the tables keep their rows outside ASCII")
    try:
        answers(tmp, rows)  # builds the repository; its own reading of the findings is not this case's
    except UnicodeDecodeError:
        pass
    first, bad, seen = None, [], locales()
    for loc in seen:
        out, err = gate(tmp / "table", loc)
        try:
            text = out.decode("utf-8")
        except UnicodeDecodeError as exc:
            bad.append("%s: the findings are not UTF-8 (%s); errors: %r" % (loc, exc, err[:300]))
            continue
        got = by_row(rows + [("base", "README.md", "x\n", "x\n")], text)
        bad += ["%s: %s reads as a skip: %r" % (loc, k, got[k]) for k, _, _, _ in data if got[k]]
        bad += ["%s: %s: want one finding of a skip, got %r; errors: %r" % (loc, k, got[k], err[:300]) for k, _, _, _ in real
                if len(got[k]) != 1 or SKIP not in got[k][0]]
        for (k, _, base, branch), kind in ([(r, "added") for r in CUT_SKIP] + [(r, "removed") for r in CUT_LOST] +
                                           [(r, "run") for r in CUT_CONFIG]):
            line = (base if kind == "removed" else branch.splitlines()[-1]).strip()
            want = line.encode("utf-8")[:90].decode("utf-8", "ignore")
            m = re.search(SHOWN, got[k][0]) if len(got[k]) == 1 else None
            if not m or m.group(1) != want or kind not in got[k][0]:
                bad.append("%s: %s shows %r, want the line up to 90 bytes, whole characters: %r" % (loc, k, got[k], want))
        if first is None:
            first = text
        elif text != first:
            bad.append("%s: the findings differ from those of %s" % (loc, seen[0]))
    expect(not bad, "%d wrong:\n%s" % (len(bad), "\n".join(bad[:30])))
    return "%d rows, locales: %s" % (len(rows), ", ".join(x or "the caller's" for x in seen))


def shim(tmp, body, first="#!/bin/sh"):
    """A folder to put first in PATH whose `awk` runs `body`, and the shell text that puts it there."""
    d = tmp / "shim"
    d.mkdir(exist_ok=True)
    (d / "awk").write_text(first + "\n" + body + "\n", encoding="utf-8", newline="\n")
    (d / "awk").chmod(0o755)
    return 'UAK_T_AWK=$(command -v awk); export UAK_T_AWK; PATH="$(cd \'%s\' && pwd):$PATH"; export PATH; ' % d.as_posix()


def the_reader_counts_bytes_whatever_the_locale(tmp):
    """Every awk tf_findings starts runs with LC_ALL=C, even when the caller's locale is UTF-8."""
    rows = [N("new", PY, 'pytest.skip("b")'), ("edited", TS, "other()\n", "other()\nit.skip('a');\n"), CUT_CONFIG[0]]
    answers(tmp, rows)
    log = tmp / "locale.log"
    before = shim(tmp, 'printf \'%s\\n\' "${LC_ALL-unset}" >> "$UAK_T_LOG"\nexec "$UAK_T_AWK" "$@"')
    utf8 = [x for x in locales() if x and x != "C"]
    out, err = gate(tmp / "table", utf8[0] if utf8 else None, before, {"UAK_T_LOG": log.as_posix()})
    got = by_row(rows + [("base", "README.md", "x\n", "x\n")], out.decode("utf-8"))
    expect(all(len(got[k]) == 1 for k, _, _, _ in rows), "the three files are read through the awk of this test: %r %r" % (got, err[:300]))
    seen = log.read_text(encoding="utf-8").split() if log.exists() else []
    expect(len(seen) >= 3 and set(seen) == {"C"}, "each of the 3 awk runs has LC_ALL=C: %r" % seen)
    return "%d awk runs, all under C" % len(seen)


def a_reader_that_ends_badly_is_a_finding(tmp):
    """An awk that dies (as the one of macOS did on half a character) printed nothing: the file's skip went unseen."""
    rows = [N("new", PY, 'pytest.skip("b")'), ("edited", TS, "other()\n", "other()\nit.skip('a');\n"), CUT_CONFIG[0]]
    plain = answers(tmp, rows)
    expect(all("could not be read" not in plain[k] for k, _, _, _ in rows), "a reader that ends well says nothing more: %r" % plain)
    out, err = gate(tmp / "table", None, shim(tmp, "cat > /dev/null\nexit 2"))
    got = by_row(rows + [("base", "README.md", "x\n", "x\n")], out.decode("utf-8"))
    bad = [k for k, _, _, _ in rows if len(got[k]) != 1 or not got[k][0].startswith("FAIL ") or "could not be read" not in got[k][0]]
    expect(not bad, "each file whose reader died is one FAIL that says it could not be read: %r" % got)
    return "%d files" % len(rows)


def a_diff_that_fails_is_a_finding_under_pipefail(tmp):
    """`uak` runs with `set -o pipefail`: when git cannot give a file's diff, the reader saw nothing and says so."""
    rows = [N("new", PY, 'pytest.skip("b")'), ("edited", TS, "other()\n", "other()\nit.skip('a');\n"), CUT_CONFIG[0]]
    answers(tmp, rows)
    d = tmp / "shim"
    d.mkdir(exist_ok=True)
    # The list of files is given; every diff of one file fails.
    (d / "git").write_text('#!/bin/sh\ncase " $* " in *" --name-status "*) exec "$UAK_T_GIT" "$@";; *" diff "*) exit 1;; esac\n'
                           'exec "$UAK_T_GIT" "$@"\n', encoding="utf-8", newline="\n")
    (d / "git").chmod(0o755)
    before = 'UAK_T_GIT=$(command -v git); export UAK_T_GIT; PATH="$(cd \'%s\' && pwd):$PATH"; export PATH; set -o pipefail; ' % d.as_posix()
    out, err = gate(tmp / "table", None, before)
    got = by_row(rows + [("base", "README.md", "x\n", "x\n")], out.decode("utf-8"))
    bad = [k for k, _, _, _ in rows if len(got[k]) != 1 or not got[k][0].startswith("FAIL ") or "could not be read" not in got[k][0]]
    expect(not bad, "each file whose diff failed is one FAIL that says it could not be read: %r %r" % (got, err[:300]))
    return "%d files" % len(rows)


def build(tmp, rows):
    """The repository of these new files, as file_answers makes it, without a reading of it."""
    top = tmp / "table"
    top.mkdir()
    sw.git(top, "init", "-q", "-b", "main")
    (top / "README.md").write_bytes(b"x\n")
    sw.git(top, "add", "-A"); sw.git(top, "commit", "-q", "-m", "base"); sw.git(top, "checkout", "-q", "-b", "feat")
    for i, (_, path, _, text) in enumerate(rows):
        p = top / ("r%03d" % i) / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(text.encode("utf-8"))
    sw.git(top, "add", "-A"); sw.git(top, "commit", "-q", "-m", "work")


def seconds(tmp, name, path, text):
    """The best of two readings of one new file by the gate (of one, when it took under 1 s or over 8 s), and its findings."""
    build(tmp / name, [N(name, path, text)])
    best, out = None, b""
    for _ in range(2):
        start = time.time()
        out, _ = gate(tmp / name / "table")
        took = time.time() - start
        best = took if best is None else min(best, took)
        if took < 1 or took > 8:
            break
    return best, out.decode("utf-8")


def a_long_line_costs_its_length(tmp):
    """1 MB of 1,998-byte lines of comparisons in a .tsx: at every "<" the reader asks what stands before it, and looks
    back a fixed distance, not over the whole line read so far (14.5 s in lines of 3,990 bytes where the same bytes as .ts took 1.0 s; the .ts
    reader never looks back there, so it is the yardstick on a machine of any speed: under six times it, where the look back
    over the whole line took fourteen; the two are read one after the other, and at load 8 one read 3.4 times the other).
    And 24 to 256 KB in one line (round 6): the reader of shell flags went back to the start of the line at each flag (11.4 s),
    and three patterns began again at each letter ("execexec…", "runInrunIn…", blanks inside a line that is shown)."""
    line = "a < b;" * 333
    text = "\n".join([line] * (990000 // len(line)) + ["const rows = ['it.skip('];"])
    for name in ("tsx", "ts", "name", "short"):
        (tmp / name).mkdir(exist_ok=True)
    ts, out_ts = seconds(tmp, "ts", TS, text)
    tsx, out_tsx = seconds(tmp, "tsx", TSX, text)
    expect(not out_ts and not out_tsx, "the row after the long lines is still data: %r %r" % (out_ts[:200], out_tsx[:200]))
    expect(tsx < 2.0 or tsx < 6 * ts, "a 1 MB .tsx of comparisons takes %.1f s; the same bytes as .ts take %.1f s" % (tsx, ts))
    # A name longer than the distance looked back reads as code from there on (the safe side), whatever it is.
    long_name = answers(tmp / "name", [N("long", TSX, "const n = %s < b; const rows = ['it.skip('];" % ("a" * 300))])["long"]
    expect(SKIP in long_name, "a name of 300 bytes before a spaced '<' ends the reading: %r" % long_name)
    short = answers(tmp / "short", [N("short", TSX, "const n = %s < b; const rows = ['it.skip('];" % ("a" * 50))])["short"]
    expect(not short, "a name of 50 bytes before a spaced '<' is a name: %r" % short)
    # Each shape against the same bytes read as .py, which has no loop over them. A shell file with a line of 256 KB reads
    # as an edited one; the last shape is lines of 1,995 bytes, for the options of `set` were read again at each flag.
    # Less than 256 KB where the old patterns were so steep that a red would take minutes.
    def line(unit, kb):
        return unit * (kb * 1024 // len(unit))
    shapes = [(SH, line(unit, 256), "rows='it.skip('") for unit in ("sed -e a ", "grep -e x f; ", "mkdir -p a; ")]
    shapes += [(JS, line(unit, kb), "const rows = ['it.skip('];") for unit, kb in (("exec", 32), ("runIn", 48))]
    shapes += [(JS, "it.skip( x" + line(" ", 24) + "x", ""), (SH, line("set" + " -e" * 664 + "\n", 512), "rows='it.skip('")]
    # Many separate matches in one line of 512 KB (round 7: a gsub() of each cost the square in mawk).
    shapes += [(JS, line(unit, 512), "const rows = ['it.skip('];") for unit in ("exec ", "f(exec, 1); ", "spawn a; ")]
    slow, worst = [], 0
    for i, (path, body, row) in enumerate(shapes):
        for name in ("one-py-%d" % i, "one-%d" % i):
            (tmp / name).mkdir(exist_ok=True)
        took, out = seconds(tmp, "one-%d" % i, path, body + "\n" + row)
        worst = max(worst, took)
        py = took
        if took >= 2.0:
            py, _ = seconds(tmp, "one-py-%d" % i, PY, "x = 1\n" + body.replace("it.skip", "it_skip") + "\n" + 'ROWS = ["it.skip("]')
        if took >= 6 * py:
            slow.append("%s %r: %.1f s, as .py %.1f s" % (path, body[:20], took, py))
        if SKIP not in out:
            slow.append("%s %r: no finding" % (path, body[:20]))
    expect(not slow, "a long line costs more than its length, or reads as data: " + "; ".join(slow))
    # The same at 1,990 bytes a line, 1 MB: read, and linear.
    for i, unit in enumerate(("exec ", "f(exec, 1); ", "spawn a; ")):
        (tmp / ("many-%d" % i)).mkdir(exist_ok=True)
        took, out = seconds(tmp, "many-%d" % i, JS, line(unit * (1990 // len(unit)) + "\n", 960) + "\nconst rows = ['it.skip('];")
        expect(took < 5.0 or took < 6 * ts, "1 MB of %r in lines of 1,990 bytes: %.1f s, the .ts %.1f s" % (unit, took, ts))
        expect(not out, "the row after the lines of %r is data: %r" % (unit, out[:200]))
    return ".tsx %.2f s, .ts %.2f s; the slowest long line %.2f s" % (tsx, ts, worst)


# ---- Round 8. Each mark at which the reader stops, in each language it reads: a text that holds the mark and is read to its
# end. Those of quotes are the slowest found among some 490 for each language (each mark, each pair of marks, a mark next to a
# letter, a blank or a bracket). The quotes of a language are read alike, so one text holds both. Not here, for nothing of
# the file is read after the first of them: a backtick in shell and an apostrophe in Swift (the file turns).
PLAIN = ("#", "<", "\\")
MARKS = [(PY, 'R = ["it.skip("]', ("''\"\"", "`", "/", "# '") + PLAIN[1:]),
         (JS, "const r = ['it.skip('];", ("''\"\"", "`", "/**/ ", "a < a;") + PLAIN[::2]),
         (TS, "const r = ['it.skip('];", ("``", "<<")),
         (SW, 'let r = ["XCTSkip("]', ('""+', '""<', "/**/", "a`") + PLAIN),
         (KT, 'val r = "@Ignore"', ("''\"\"", "/a", "a`") + PLAIN),
         (JAVA, 'String r = "@Ignore";', ("''\"\"", "`", "/a") + PLAIN),
         (GO, 'var r = "t.Skip("', ("''\"\"", "`", "/a") + PLAIN),
         (SH, "rows='it.skip('", ("''\"\"", "$$$", ",#", "*<", "\\a"))]


# Round 9: the sizes that cost most (path, last line, line, how many of it, data or not). 100,000 lines of nine bytes are near
# both bounds; a file of 2 MB of short lines turns, and what is left to it is the reading of main.
SIZES = [(PY, 'R = ["it.skip("]', "", 99999, True), (PY, 'R = ["it.skip("]', "''", 99999, True), (JS, "const r = ['it.skip('];", "``", 99999, True),
         (PY, 'R = ["it.skip("]', "''\"\"''\"\"", 99999, True),
         (PY, 'R = ["it.skip("]', "", 2 * 1024 * 1024, False)]


def a_line_of_any_mark_costs_its_length(tmp):
    """A file of 990,000 bytes in lines just under their bound, for each mark, and the files of SIZES: at most 5 s of CPU (the
    slowest takes about half of it), and read as data, so that a file the reader gives up on does not pass for a quick one. The awk of each file is timed alone (an `awk` first in PATH), stopped
    at 20 s of CPU, and read again once when it is over. The bound is for mawk. Another awk is slower for the same work (that
    of macOS twice, gawk by a third) on a machine of any speed: it reads a quarter of each file, with a quarter of the
    bound or, when that is more, eight times the median of the files. Eight, for the awk of macOS took up to 4.2 times it with
    nothing wrong (run 51226707895: median 0.58 s, slowest 2.41 s), and the
    square this case is for, the old pattern of Swift run by mawk under another name, takes sixteen (5.74 s, median 0.37 s).
    gawk and the awk of macOS read that pattern fast: there the case only sees a much steeper cost. mawk is the judge."""
    mawk = b"mawk" in subprocess.run([sw.BASH, "-c", "awk -W version 2>&1 < /dev/null | head -n 1"], capture_output=True).stdout
    part = 1 if mawk else 4
    rows, shown, turned = [], {}, set()
    for path, last, units in MARKS:
        for unit in units:
            text = unit * (2000 // len(unit))
            key = "m%02d" % len(rows)
            shown[key] = "%s %r" % (path.rsplit(".", 1)[1], unit)
            rows.append(N(key, path, *([text] * (990000 // part // len(text)) + [last])))
    for path, last, text, n, data in SIZES:
        key = "m%02d" % len(rows)
        shown[key] = "%s %d lines of %r" % (path.rsplit(".", 1)[1], n // part, text)
        rows.append(N(key, path, *([text] * (n // part) + [last])))
        if not data:
            turned.add(key)
    log = tmp / "cpu.log"
    before = shim(tmp, "exec 3>&2; TIMEFORMAT='%U %S'\n"
                       "{ time (ulimit -t 20 2> /dev/null; \"$UAK_T_AWK\" \"$@\" 2>&3); } 2> \"$UAK_T_LOG.one\"; s=$?\n"
                       "printf '%s %s\\n' \"$TF_F\" \"$(tail -n 1 \"$UAK_T_LOG.one\")\" >> \"$UAK_T_LOG\"; exit $s", "#!/usr/bin/env bash")

    def read(some, sub):
        """CPU seconds and findings of each row, from one call of the gate."""
        (tmp / sub).mkdir()
        build(tmp / sub, some)
        log.write_text("", encoding="utf-8")
        out, err = gate(tmp / sub / "table", None, before, {"UAK_T_LOG": log.as_posix()})
        cpu = {}
        for x in log.read_text(encoding="utf-8").splitlines():
            m = re.match(r"r(\d{3})/\S* ([\d.]+) ([\d.]+)$", x)
            expect(m, "a line of the clock: %r" % x)
            cpu[some[int(m.group(1))][0]] = float(m.group(2)) + float(m.group(3))
        got = by_row(some + [("base", "README.md", "x\n", "x\n")], out.decode("utf-8"))
        expect(len(cpu) == len(some), "each file is timed: %d of %d; %r" % (len(cpu), len(some), err[:300]))
        return cpu, got
    cpu, got = read(rows, "all")
    limit = 5.0 / part if mawk else max(5.0 / part, 8 * sorted(cpu.values())[len(cpu) // 2])
    again = [r for r in rows if limit < cpu[r[0]] < 3 * limit]
    if again:
        second, _ = read(again, "again")
        cpu.update({k: min(v, cpu[k]) for k, v in second.items()})
    bad = ["%s: %.2f s of CPU" % (shown[k], cpu[k]) for k in cpu if cpu[k] > limit]
    bad += ["%s: the row after it is data: %r" % (shown[k], got[k][0][:200]) for k in cpu if got[k] and k not in turned]
    bad += ["%s: over a bound, so the row after it must be a finding" % shown[k] for k in turned if len(got[k]) != 1 or SKIP not in got[k][0]]
    expect(not bad, "a file costs more than %.2f s, or is not read as it must be:\n%s" % (limit, "\n".join(bad)))
    top = sorted(((v, k) for k, v in cpu.items()), reverse=True)[:3]
    return "%d files, at most %.2f s; the slowest: %s" % (
        len(rows), limit, ", ".join("%s %.2f s" % (shown[k], v) for v, k in top))


TESTS = [a_skip_word_in_a_string_of_a_new_table_is_data, a_real_skip_in_a_new_file_is_still_refused, an_edited_file_reads_as_before,
         no_fstring_program_hides_a_skip_call, the_reader_is_the_same_in_every_locale,
         the_reader_counts_bytes_whatever_the_locale, a_reader_that_ends_badly_is_a_finding,
         a_diff_that_fails_is_a_finding_under_pipefail, a_long_line_costs_its_length,
         a_line_of_any_mark_costs_its_length]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append", help="run only this case (may be given more than once)")
    sw.BASH, sw.GIT = resolve_binary("bash"), resolve_binary("git")
    args = parser.parse_args()
    sw.PKG = args.package.resolve()
    unknown = [c for c in args.case or [] if c not in [t.__name__ for t in TESTS]]
    if unknown:
        parser.error("no such case: " + ", ".join(unknown))
    failed = 0
    with tempfile.TemporaryDirectory(prefix="uak table-") as tmp:
        for i, test in enumerate(TESTS):
            if args.case and test.__name__ not in args.case:
                continue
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
