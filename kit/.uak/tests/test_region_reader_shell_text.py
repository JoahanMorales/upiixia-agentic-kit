#!/usr/bin/env python3
"""UAK-423: regions.py ends a shell function where the shell does, not at a brace inside quoted text.

  a_brace_in_quoted_text_does_not_end_a_function  the plan's sample reads 1 to 7; one row for each way a shell file holds text
                                          or fools a reader of quotes (ROWS), each end a number and each judged by bash
  ledger_owed_reads_to_its_last_line      lib/ledger.sh's ledger_owed ends at its own brace, bash takes the span for one
                                          whole command, and a change in its last lines is its holder's at the hand-in
  a_case_pattern_word_is_not_a_command    `a|if)` opens no block: what follows the case is read at the top of the file
  text_that_looks_like_a_function_is_none a head inside quotes or a here-document is no region
  a_walk_that_loses_its_way_reads_as_before  a quote, a bracket or a here-document never closed, or a quote that another
                                          function closes: the ends of before, by number, never the end of the file
  the_kits_own_functions_end_where_bash_ends_them  every shell file of the repository: a function's lines are one whole
                                          command to bash, or its body stands in plain code at the function's column

Limits, held as rows of LIMITS: a line of plain code back at the function's column still ends it (the rule of
regions.py), and so does the bracket of a subshell there.
bash is asked with `bash -n` only: nothing read here is ever run. Standard library only.
Run: python3 kit/.uak/tests/test_region_reader_shell_text.py [--case NAME] [--package KIT]."""
import argparse
import importlib.util
import os
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_hack import Failure, expect, resolve_binary  # noqa: E402

WINDOWS = os.name == "nt"
SAMPLE = "f() {\n  awk '\n{ print }\n}\n' x\n  echo after\n}\n"
# name: (text, the last line of f). The text after each function is `g() { :; }`, so an end too late is seen as well.
G = "g() {\n  :\n}\n"
ROWS = {
    "single-quotes": (SAMPLE, 7),
    "a-loop-closed-with-the-function": ("f() { while a; do\n  b\ndone; }\n", 3),
    "an-if-closed-with-the-function": ("f() { if a; then\n  b\nfi;}\n", 3),
    "a-case-closed-with-a-subshell": ("f() ( case $x in\n  a) b;;\nesac )\n", 3),
    "double-quotes": ('f() {\n  x="\n}\n"\n  a\n}\n', 6),
    "dollar-single-quotes": ("f() {\n  x=$'a\\'\n}\n'\n  a\n}\n", 6),
    "dollar-double-quotes": ('f() {\n  x=$"\n}\n"\n  a\n}\n', 6),
    "backquotes": ("f() {\n  x=`a 'b\n}\n`\n  a\n}\n", 6),
    "a-backquote-in-double-quotes": ('f() {\n  x="`a\n}\n`"\n  a\n}\n', 6),
    "a-substitution": ("f() {\n  x=$(\nif a; then b; fi\n)\n  a\n}\n", 6),
    "a-process-substitution": ("f() {\n  a <(\nb\n)\n  a\n}\n", 6),
    "an-expansion-over-lines": ("f() {\n  x=${y:-\n}\n  a\n}\n", 5),
    "arithmetic-over-lines": ("f() {\n  x=$((\n1 << n\n))\n  a\n}\n", 6),
    "an-array-over-lines": ("f() {\n  x=(\n'}'\n)\n  a\n}\n", 6),
    "a-continued-line": ("f() {\n  a \\\n} b\n  c\n}\n", 5),
    "a-hash-in-a-word": ("f() {\n  a b#'c\n}\n'\n  d\n}\n", 6),
    "a-hash-in-an-expansion": ("f() {\n  x=${y#\"}\"} z=${#y} w=${y##*'}'} v='\n}\n'\n  d\n}\n", 6),
    "a-hash-after-a-continued-word": ("f() {\n  a b\\\n#'\n}\n'\n  d\n}\n", 7),
    "a-hash-after-an-escaped-blank": ("f() {\n  a \\ #'\n}\n'\n  d\n}\n", 6),
    "a-hash-after-a-dollar": ("f() {\n  a $# '\n}\n'\n  d\n}\n", 6),
    "the-process-id-before-a-quote": ("f() {\n  a $$'\\'\n  b '\n}\n'\n  d\n}\n", 7),
    "a-comment-with-a-quote": ("f() {\n  a # it's\n  b;# don't\n  (c)# won't\n}\n", 5),
    "a-comment-in-a-substitution": ("f() {\n  x=$(a # b) it's\n#\n)\n  d\n}\n", 6),
    "a-backslash-before-a-quote": ("f() {\n  a \\' \\\" \"\\\"\n}\n\" '\\'\n  d\n}\n", 6),
    "quotes-in-a-substitution-in-quotes": ('f() {\n  x="$( a "b$(c ")")\n}\n" d )"\n  e\n}\n', 6),
    "a-brace-in-an-expansion-in-quotes": ("f() {\n  x=\"${y:-'\"}'}\n}\n\"\n  e\n}\n", 6),
    "a-case-in-a-substitution": ("f() {\n  x=$(case $y in a) b;; (c|d) e;; esac\n)\n  z\n}\n", 5),
    "a-case-pattern-with-brackets": ("f() {\n  case $y in\n    a|if|'(') b;;\n    @(c|do)) d;&\n    \\)) e;;\n  esac\n  x=$(a\n)\n}\n", 9),
    "a-dollar-or-a-quote-as-the-subject": ("f() {\n  x=$(case $- in *C*) a;; esac; case \\in in *) b;; esac; case $((1)) in 1) c;; esac\n)\n}\n", 4),
    "the-word-in-as-the-subject": ("f() {\n  x=$(case in in in) a;; esac\n)\n}\n", 4),
    "a-regular-expression": ("f() {\n  [[ $a =~ ^(\"(\"|b)\\($ && $b != '\n}\n' ]] || c\n  d\n}\n", 6),
    "a-group-in-a-test": ("f() {\n  [[ ( $a = '\n}\n' ) && ( if = $b || ( case = x ) ) ]] || c\n  d\n}\n", 6),
    "arithmetic-with-a-shift": ("f() {\n  ((x = 1 << n)); y=$((1<<n)) z=$((16#ff))\n  for ((i=0; i<<n; i++)); do a; done\n}\nn\n", 4),
    "a-substitution-that-starts-with-a-subshell": ("f() {\n  x=$((a; b) | c\n)\n  d\n}\n", 5),
    "a-here-string": ("f() {\n  a <<<EOF\n  b <<< '\n}\n'\n}\nEOF\n", 6),
    "a-here-document": ("f() {\n  a <<EOF\n}\n'\nEOF\n  b\n}\n", 7),
    "a-here-document-with-tabs": ("f() {\n  a <<-EOF\n}\n EOF\n\t\tEOF\n  b\n}\n", 7),
    "a-quoted-delimiter": ("f() {\n  a <<'END-OF' | b\n}\n\"\nEND-OF\n  b\n}\n", 7),
    "a-delimiter-with-a-blank": ('f() {\n  a <<"END OF"\n}\nEND\nEND OF\n  b\n}\n', 7),
    "a-delimiter-with-a-backslash": ("f() {\n  a <<\\EOF\n}\n`\nEOF\n  b\n}\n", 7),
    "two-here-documents-on-a-line": ("f() {\n  a <<A <<-'B'\n}\nB\nA\n}\n\tB\n  b\n}\n", 9),
    "a-here-document-in-a-substitution": ("f() {\n  x=\"$(a <<EOF\n}\n)\"\nEOF\n)\"\n  b\n}\n", 8),
    "a-here-document-in-a-comment": ("f() {\n  a # <<EOF\n}\nEOF\n", 3),
    "a-here-document-in-quotes": ("f() {\n  a '<<EOF' \"<<EOF\"\n}\nEOF\n", 3),
    "a-here-document-after-an-open-quote": ("f() {\n  a <<EOF 'x\n}\n'\n}\nEOF\n  b\n}\n", 8),
    "a-continued-line-before-the-delimiter": ("f() {\n  a <<EOF\nb\\\nEOF\n}\nEOF\n  c\n}\n", 8),
    "one-line": ("f() { a '}' \"{\"; }\n", 1),
    "a-loop-without-in": ("f() {\n  x=$(for w do case $w in a) b;; esac; done; for if in a; do b; done\n)\n}\n", 4),
    "brace-on-its-own-line": ("f()\n{\n  a '\n}\n'\n}\n", 6),
    "the-word-function": ("function f {\n  a '\n}\n'\n}\n", 5),
    "a-subshell-body": ("f() (\n  a '\n)\n'\n)\n", 5),
}
LIMITS = {
    "a-loop-with-a-redirection-closed-with-the-function": ("f() { while a; do\n  b\ndone < c; }\n", 2, 3),
    "a-body-at-the-column-of-the-function": ("f() {\na\nb\n}\n", 1, 4),
    "a-subshell-at-the-column-of-the-function": ("f() {\n  a\n(\n  b\n)\n}\n", 2, 6),
}
_mod = {}


def regions(args):
    if "m" not in _mod:
        spec = importlib.util.spec_from_file_location("uak_regions_423", args.package / ".uak/bin/lib/regions.py")
        _mod["m"] = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(_mod["m"])
    return _mod["m"]


def whole(text):
    """bash reads the text as whole commands (`bash -n`: read, never run). An array or a here-document left open is not
    whole: bash only says so and exits 0."""
    out = subprocess.run([resolve_binary("bash"), "-O", "extglob", "-n"], input=text.encode("utf-8", "surrogateescape"), stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE, timeout=60)
    return out.returncode == 0 and b"here-document" not in out.stderr and b"unexpected" not in out.stderr


def bash_end(text):
    """The last line of the command that starts at line 1, by bash alone: the first line up to which the text is whole."""
    lines = text.split("\n")
    return next((k for k in range(1, len(lines) + 1) if whole("\n".join(lines[:k]) + "\n")), None)


def a_brace_in_quoted_text_does_not_end_a_function(args):
    m, judged = regions(args), 0
    got = dict(m.find_regions("x.sh", SAMPLE)[0])
    expect(got == {"f": [(1, 7)]}, "the plan's sample reads 1 to 7: %s" % got)
    wrong = []
    for name, (text, end) in ROWS.items():
        for form, body in (("LF", text + G), ("CRLF", (text + G).replace("\n", "\r\n"))):
            got = dict(m.find_regions("x.sh", body)[0])
            after = text.count("\n")
            if got != {"f": [(1, end)], "g": [(after + 1, after + 3)]}:
                wrong.append("%s (%s): f ends at line %d and g is %d-%d, read %s" % (name, form, end, after + 1, after + 3, got))
        if not WINDOWS:  # the same bash reads the same text there, and each start of it costs a second
            says = bash_end(text)
            judged += says is not None
            expect(says == end or (says is None and sys.platform == "darwin"), "%s: bash ends f at line %s, the row says %d" % (name, says, end))
    for name, (text, end, true) in LIMITS.items():
        got = m.find_regions("x.sh", text + G)[0]["f"]
        if got != [(1, end)]:
            wrong.append("limit %s: f reads 1 to %d, read %s" % (name, end, got))
        expect(WINDOWS or bash_end(text) == true, "limit %s: bash ends f at line %d" % (name, true))
    inner = "o() {\n  x=$(\n    i() {\n      a '\n    }\n'\n    }\n    i\n)\n  j() {\n    b \"\n  }\n\"\n  }\n}\n"
    got = dict(m.find_regions("x.sh", inner)[0])
    if got != {"o": [(1, 15)], "o.i": [(3, 7)], "o.j": [(10, 14)]}:
        wrong.append("functions inside a function, one of them in a $( ): %s" % got)
    expect(not wrong, "%d wrong: %s" % (len(wrong), " | ".join(wrong)))
    return "%d rows, LF and CRLF, %d judged by bash; %d limits" % (len(ROWS), judged, len(LIMITS))


def ledger_owed_reads_to_its_last_line(args):
    m = regions(args)
    path = args.package / ".uak/bin/lib/ledger.sh"
    # The hand-in compares two blobs of Git, LF both; this reads the checkout, which Git for Windows writes with CRLF.
    text = path.read_bytes().decode("utf-8").replace("\r\n", "\n")
    regs, _, lines = m.find_regions("lib/ledger.sh", text)
    (start, end), = regs["ledger_owed"]
    head = next(n for n in range(start, end + 1) if lines[n - 1].startswith("ledger_owed() {"))
    want = next(n for n in range(head + 1, len(lines) + 1) if lines[n - 1] == "}")  # the file has no lone brace in its text
    expect(end == want, "ledger_owed ends at its own brace, line %d: %d" % (want, end))
    expect(any(line.startswith('$1" EXIT') for line in lines[head:end]), "the line at column 0 in quotes is still in it (else this case shows nothing)")
    expect(WINDOWS or whole("\n".join(lines[start - 1:end]) + "\n"), "bash takes lines %d-%d for one whole command" % (start, end))
    changed = lines[:]
    changed[end - 2] += " # changed"
    errs = m.check_file("lib/ledger.sh", text, "\n".join(changed) + "\n", ["ledger_owed"], [], "HACK-001")
    expect(errs == [], "a change in line %d is its holder's at the hand-in: %s" % (end - 1, errs))
    errs = m.check_file("lib/ledger.sh", text, "\n".join(changed) + "\n", ["lg_st"], [], "HACK-001")
    expect(errs and "falls in region ledger_owed" in errs[0], "and is refused to another, by name: %s" % errs)
    return "lines %d-%d" % (start, end)


def a_case_pattern_word_is_not_a_command(args):
    m = regions(args)
    for name, pattern in (("after-a-bar", "a|if)"), ("first", "do)"), ("after-a-bracket", "(case|a)"), ("on-its-line", "a|\\\nif)"),
                          ("a-brace", "a|{)"), ("after-a-break", "a) c;;\n  {|if)")):
        text = "case $x in\n  %s b;;\nesac\nX=1\n" % pattern
        lines = text.split("\n")[:-1]
        ctx = m.shell_context(lines, lambda n: 0)
        expect(ctx[len(lines)] == ((), False), "%s: after the case nothing is open: %s" % (name, ctx[len(lines)]))
        regs = m.find_regions("x.sh", text)[0]
        expect(regs.consts == {"X": [(len(lines), len(lines))]}, "%s: X is a constant of the file: %s %s" % (name, regs.consts, regs.refused))
    lines = "case $x in\n  a) if b; then\n    c\n  fi;;\n  d)\n    e;;\nesac\n".split("\n")[:-1]
    ctx = m.shell_context(lines, lambda n: n)
    expect(len(ctx[3][0]) == 2 and ctx[3][0][1] == ("if", 2) and len(ctx[5][0]) == 1, "a command after a pattern still opens its block: %s" % ctx)
    bracket = m.shell_context("case $x in\n  (a) if b; then\n    c\n  fi;;\nesac".split("\n"), lambda n: n)
    expect(len(bracket[3][0]) == 2, "and after a pattern in brackets: %s" % bracket)
    expect(ctx[6][0] != ctx[3][0][:1], "each branch of a case is another context: %s" % ctx)
    expect(ctx[2][1] == "pattern" and ctx[6][1] is False, "a line that starts with a pattern is not one that starts with a command: %s" % ctx)
    text = "X=1\ncase $x in\n  a)\n    X=2;;\n  b)\n    Y=1;;\nesac\nY=2\nL=(\n  Z=1\n)\nZ=2\n"
    regs = m.find_regions("x.sh", text)[0]
    expect("(line 1, line 4)" in regs.refused.get("X", "") and "(line 6, line 8)" in regs.refused.get("Y", "") and
           regs.consts == {"L": [(9, 11)], "Z": [(12, 12)]}, "a value given in a case is a value of the file, an entry of a list "
           "is none: %s %s" % (regs.consts, regs.refused))
    return "7 patterns"


def text_that_looks_like_a_function_is_none(args):
    m = regions(args)
    for name, text in (("single", "awk '\nh() {\n  a\n}\n' x\n"), ("double", 'x="\nh() {\n}\n"\n'), ("heredoc", "cat <<'E-F'\nh() {\n}\nE-F\n"),
                       ("backquote", "x=`\nh() {\n}\n`\n")):
        got = dict(m.find_regions("x.sh", text + G)[0])
        n = text.count("\n")
        expect(got == {"g": [(n + 1, n + 3)]}, "%s: only g is a function: %s" % (name, got))
    got = dict(m.find_regions("x.sh", "x=$(\nh() {\n  a\n}\nh\n)\n" + G)[0])
    expect(got == {"h": [(2, 4)], "g": [(7, 9)]}, "a function defined in a $( ) is one: %s" % got)
    return "4 texts, 1 real function in a $( )"


def a_walk_that_loses_its_way_reads_as_before(args):
    m = regions(args)
    tail = "g() {\n  b '\n}\n'\n}\n"
    for name, text, want in (
            ("single-quote", "f() {\n  a 'b\n}\n", {"f": [(1, 3)], "g": [(4, 6)]}),
            ("double-quote", 'f() {\n  a "b\n}\n', {"f": [(1, 3)], "g": [(4, 6)]}),
            ("backquote", "f() {\n  a `b\n}\n", {"f": [(1, 3)], "g": [(4, 6)]}),
            ("substitution", "f() {\n  a $(b\n}\n", {"f": [(1, 3)], "g": [(4, 6)]}),
            ("expansion", "f() {\n  a ${b\n  c\n}\n", {"f": [(1, 4)], "g": [(5, 7)]}),
            ("closing-bracket", "f() {\n  a )\n}\n", {"f": [(1, 3)], "g": [(4, 6)]}),
            ("here-document", "f() {\n  a <<E-F\n}\n", {"f": [(1, 3)], "g": [(4, 6)]}),
            ("here-document-at-the-top", "a <<E-F\nf() {\n  b\n}\n", {"f": [(2, 4)], "g": [(5, 7)]}),
            ("an-extra-fi", "f() {\n  fi\n  a \"\n}\n\"\n}\n", {"f": [(1, 4)], "g": [(7, 9)]}),
            ("an-extra-done", "f() {\n  done\n  a \"\n}\n\"\n}\n", {"f": [(1, 4)], "g": [(7, 9)]}),
            ("known-here-document", "f() {\n  a <<EOF\n}\nEOF\n  c 'b\n}\n", {"f": [(1, 6)], "g": [(7, 9)]})):
        text += tail if name != "single-quote" else tail.replace("'", '"')
        got = dict(m.find_regions("x.sh", text)[0])
        expect(got == want, "%s: the ends of before, %s: %s" % (name, want, got))
    # Left open in f and closed by a quote of h: bash too would read f to the end of h. The ends of before, so the hand-in
    # says that g reads in another context, instead of a region of f that grew over it.
    for quote in "'\"`":
        text = "f() {\n  x=%s\n}\ng() {\n  b\n}\nh() {\n  %s\n  c\n}\n" % (quote, quote)
        got = dict(m.find_regions("x.sh", text)[0])
        expect(got == {"f": [(1, 3)], "g": [(4, 6)], "h": [(7, 10)]}, "%s left open in f, closed in h: %s" % (quote, got))
    text = "f() {\n  x='\ng() {\n  b\n}\nh() { c; }\n'\n  d\n}\n"
    got = dict(m.find_regions("x.sh", text)[0])
    expect(got == {"f": [(1, 9)]}, "a script quoted whole is text of f: %s" % got)
    return "9 files with something never closed, 2 with a closer nothing opened, 3 with a quote another function closes"


def the_kits_own_functions_end_where_bash_ends_them(args):
    if WINDOWS:
        return "SKIP on Windows: one bash for each function of the kit; the files and bash's grammar are the same on Linux and macOS"
    m = regions(args)
    root = args.package.parent
    listed = subprocess.run(["git", "-C", str(root), "-c", "core.quotePath=false", "ls-files", "-z"], stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE).stdout.decode("utf-8")
    paths = [root / p for p in listed.split("\0") if p] or [p for p in args.package.rglob("*")]
    files = functions = plain = 0
    wrong = []
    for path in paths:
        if path.is_symlink() or not path.is_file():
            continue
        data = path.read_bytes()
        if not (path.name.endswith(m.SH_EXT) or data.startswith(b"#!")):
            continue
        text = data.decode("utf-8", "surrogateescape")
        if m.kind_of(path.name, text) != "shell":
            continue
        files += 1
        lines = m.split_lines(text)
        for name, start, end in m.shell_regions(lines):
            functions += 1
            if whole("\n".join(lines[start - 1:end]) + "\n"):
                continue
            # Cut short: only between two whole commands of a body that stands at the function's column (LIMITS).
            kept = end - (1 if end > start and lines[end - 1].strip() in ("}", ")") else 0)
            if whole("\n".join(lines[start - 1:kept] + [":", "}"]) + "\n"):
                plain += 1
            else:
                wrong.append("%s: %s %d-%d is no whole command to bash" % (path.relative_to(root), name, start, end))
    expect(files and functions, "the shell files of the kit are found")
    expect(not wrong, "%d functions cut in the middle of a command: %s" % (len(wrong), " | ".join(wrong)))
    return "%d files, %d functions; %d cut in plain code at their column (the stated limit)" % (files, functions, plain)


TESTS = [a_brace_in_quoted_text_does_not_end_a_function, ledger_owed_reads_to_its_last_line, a_case_pattern_word_is_not_a_command,
         text_that_looks_like_a_function_is_none, a_walk_that_loses_its_way_reads_as_before,
         the_kits_own_functions_end_where_bash_ends_them]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--case")
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    args = parser.parse_args()
    args.package = args.package.resolve()
    failed = passed = 0
    for test in TESTS:
        if args.case and test.__name__ != args.case:
            continue
        started = time.monotonic()
        try:
            print("PASS %s (%s, %.1fs)" % (test.__name__, test(args), time.monotonic() - started), flush=True)
            passed += 1
        except Failure as exc:
            print("FAIL %s: %s" % (test.__name__, str(exc)[:4000]), flush=True)
            failed += 1
    print("REGION_READER_SHELL_TEXT_RESULT %s passed=%d failed=%d" % ("FAIL" if failed or not passed else "PASS", passed, failed))
    return 1 if failed or not passed else 0


if __name__ == "__main__":
    raise SystemExit(main())
