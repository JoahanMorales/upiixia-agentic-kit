#!/usr/bin/env python3
"""UAK-322: the guard decides that a command is a `git commit` or a `gh pr create|new|edit` on its words as the shell
reads them, before it reads the message (UAK-248's reader). Why (review of UAK-248): the check looked for git, commit,
gh and pr in the raw command, so `g''it commit`, `com""mit`, `g\\h`, `p\\r` were not read and the AI line passed, while
the rest of the guard reads those words as the shell does; a pull request body has no second check. A command over
2 MiB, which the reader does not read, passed with no line.

The hook's JSON keeps \\t and \\r as text, so `gi\\t` (git) and `p\\r` (pr) are read both ways: as the escape a payload
carries and as the letter the shell reads. A command too long to read that may be a commit or a pull request is refused
with one line that says so and what to do. Every command goes through `guard bash claude` (the harness of
test_guard_ai_trailer.py), with a JSON payload on stdin from a file."""
import argparse
import re
import tempfile
from pathlib import Path

from test_hack import Runner, expect, resolve_binary
from test_guard_ai_trailer import (AI, ALLOW, BLOCK, CALLS, CURSOR, GENERATED, HUMANS, LIMIT, NL, PROSE, hook,
                                   refused_naming, repo)

MSG = "fix: the parser" + NL + NL + AI
BODY = "## Summary" + NL + "- the parser keeps the last line" + NL + NL + GENERATED


def spell(word, style):
    """A command word as written: empty quotes or a backslash inside it, or the whole word quoted."""
    if style == "q1":
        return word[0] + "''" + word[1:]
    if style == "q2":
        return word[0] + '""' + word[1:]
    if style == "b1":
        return word[0] + "\\" + word[1:]
    if style == "b2":  # before the last letter: gi\t, commi\t, edi\t (\t is also an escape of the payload)
        return word[:-1] + "\\" + word[-1]
    return "'" + word + "'"


def form(template, styles):
    words = {w: spell(w, styles[w]) if w in styles else w for w in ("git", "commit", "gh", "pr", "create", "edit")}
    return template.format(**words)


# UAK-248's refused forms, each with one or two command words written as the shell still reads them. Every word of
# the task (git, commit, gh, pr, create, edit) appears in each style; p\r and c\reate carry \r, gi\t and edi\t carry \t.
COMMITS = [
    ('{git} {commit} -m "fix: the parser" -m "%s"' % AI, {"git": "q1"}),
    ('{git} {commit} -am "%s"' % MSG, {"commit": "q1"}),
    ('{git} {commit} --message="%s"' % MSG, {"git": "q2"}),
    ('{git} -C sub {commit} -m "%s"' % MSG, {"commit": "q2"}),
    ('git add a.txt && {git} {commit} -m "%s"' % MSG, {"git": "b1"}),
    ('(cd sub && {git} {commit} -m "%s")' % MSG, {"commit": "b1"}),
    ("bash -c '{git} {commit} -m \"%s\"'" % MSG, {"git": "b2"}),
    ("{git} {commit} -m $'fix: the parser\\n\\n%s'" % AI, {"commit": "b2"}),
    ("{git} {commit} -F - <<'EOF'" + NL + MSG + NL + "EOF", {"git": "b2", "commit": "q1"}),
    ('{git} {commit} -m "$(cat <<\'EOF\'' + NL + MSG + NL + "EOF" + NL + ')"', {"git": "w", "commit": "b1"}),
    ("{git} {commit} -F msg.txt", {"git": "q2", "commit": "b2"}),
    ('{git} {commit} -m "fix" --trailer "%s"' % AI, {"git": "b1", "commit": "w"}),
]
PULLS = [
    ('{gh} {pr} {create} --title x --body "%s"' % BODY, {"gh": "q1", "create": "b1"}),
    ('{gh} {pr} {edit} 12 --body "%s"' % BODY, {"pr": "q1", "edit": "b2"}),
    ('{gh} -R o/r {pr} {create} --title x --body "%s"' % BODY, {"gh": "q2", "create": "q1"}),
    ("{gh} {pr} {create} --title x --body-file body.md", {"pr": "q2", "create": "b2"}),
    ('{gh} {pr} {create} --title "Generated with Claude Code" --body "a b c"', {"gh": "b1", "create": "q2"}),
    ("{gh} {pr} {create} --title x --body-file - <<'EOF'" + NL + BODY + NL + "EOF", {"pr": "b1", "gh": "w"}),
    ('git push -u origin feat/x && {gh} {pr} {edit} 3 -b "%s"' % BODY, {"gh": "b2", "edit": "q1"}),
    ("{gh} {pr} {edit} 5 --body-file body.md", {"pr": "b2", "edit": "q2"}),
    ("{gh} {pr} {edit} 5 --body-file - <<'EOF'" + NL + BODY + NL + "EOF", {"edit": "b1", "pr": "w"}),
]


def a_quoted_or_escaped_command_word_is_still_read(r):
    d = repo(r, "t322-words")
    (d / "sub").mkdir()
    (d / "msg.txt").write_bytes(("fix" + NL + NL + CURSOR + NL).encode("utf-8"))
    (d / "body.md").write_bytes((BODY + NL).encode("utf-8"))
    seen = set()
    for template, styles in COMMITS + PULLS:
        cmd = form(template, styles)
        line = CURSOR if "msg.txt" in template else "Generated with Claude Code" if "--title \"Gen" in template else \
            GENERATED if "{gh}" in template else AI
        refused_naming(r, d, cmd, line, cwd=str(d))
        seen.update(styles.items())
    want = {(w, s) for w in ("git", "commit", "gh", "pr", "create", "edit") for s in ("q1", "q2", "b1", "b2")}
    expect(want <= seen, "the table misses %r" % sorted(want - seen))
    return "%d forms" % len(COMMITS + PULLS)


def too_long(text):
    return "too long for the guard to read" in text and "git commit -F FILE" in text and "--body-file FILE" in text


def a_command_too_long_to_read_is_refused_with_a_line(r):
    """Over 2 MiB (2 097 152 characters, the reader's own bound) a commit or a pull request is refused with one line;
    so is one of 2 MiB (UAK-485: the guard reads 131,072 bytes, 65,536 under bash 3.2), and one of 60,000 is still read
    (the AI line is named). No time bound here: most of a call on 2 MiB is the guard reading the payload before any
    rule."""
    d = repo(r, "t322-long")
    n = 2097152
    head = 'git commit -m "%s" -m "' % AI
    at = head + "a" * (n - len(head) - 1) + '"'
    expect(len(at) == n, "the row is %d characters" % len(at))
    rows = [("a commit with the line, one character over", at[:-1] + 'a"'),
            ("quoted and escaped command words", "g''it com\\mit -m \"fix\" -m \"" + "a" * n + '"'),
            ("an escaped pull request word", 'gh p\\r edit 3 --body "' + "a" * n + '"')]
    for name, cmd in rows:
        rc, err = hook(r, d, cmd, timeout=LIMIT + 110)
        text = err.decode("utf-8", "replace")
        lines = [ln for ln in text.splitlines() if ln.strip()]
        expect(rc == BLOCK and too_long(text) and len(lines) == 1, "%s: rc %d, %d lines: %r" % (name, rc, len(lines), text[-600:]))
        expect("this command would write a line" not in text, "%s: %r" % (name, text[-600:]))
    rc, err = hook(r, d, at, timeout=120)
    text = err.decode("utf-8", "replace")
    expect(rc == BLOCK and too_long(text) and AI not in text, "at 2 MiB: rc %d %r" % (rc, text[-600:]))
    rc, err = hook(r, d, head + "a" * (60000 - len(head) - 1) + '"', timeout=120)
    text = err.decode("utf-8", "replace")
    expect(rc == BLOCK and AI in text and not too_long(text), "60,000 characters are not read: rc %d %r" % (rc, text[-600:]))
    return "%d rows" % (len(rows) + 2)


def honest_commands_still_pass(r):
    d = repo(r, "t322-honest")
    (d / "notes.txt").write_bytes(b"x\n")
    cases = [
        "g''it commit -m \"fix: the parser\"",
        "gi\\t com\\mit -m \"fix: the parser\" -m \"%s\"" % HUMANS[0],
        "g\"\"h pr create --title x --body \"%s\"" % PROSE[0],
        "git commit -m '%s'" % PROSE[1],
        "git commit -m \"docs: g''it and gi\\\\t are read as git\"",
        "echo \"g''it commit -m fix\" && echo \"%s\"" % AI,
        "grep -rn \"com''mit -m\" . && git log --grep \"%s\"" % AI,
        "printf '%%s\\n' 'gi\\t commit' \"%s\" > notes.txt" % GENERATED,
        "cat > notes.md <<'EOF'" + NL + "g''it commit -m x" + NL + AI + NL + "EOF",
        # A real tab and a real carriage return (the payload's \t and \r) in an honest message.
        "git commit -F - <<'EOF'" + NL + "fix: the parser" + NL + NL + "\tindented\r" + NL + HUMANS[1] + NL + "EOF",
        'gh pr create --title "x\ty" --body "a\tb"',
    ]
    for cmd in cases:
        rc, err = hook(r, d, cmd, cwd=str(d))
        text = err.decode("utf-8", "replace")
        expect(rc == ALLOW and not text.strip(), "%r: expected it to pass, got rc %d (%s)" % (cmd, rc, text[-400:]))
    # A command with quotes and none of the words, as the shell reads them, never loads the list.
    for cmd in ('echo "hello" \'world\' && ls "a b"', 'grep -rn "pull request" .'):
        n = next(CALLS)
        trace = r.scratch / ("t322-trace-%d.txt" % n)
        rc, err = hook(r, d, cmd, trace=trace)
        expect(rc == ALLOW and b"trailers.sh" not in trace.read_bytes() + err, "%r: the list was loaded" % cmd)
    return "%d honest commands" % (len(cases) + 2)


TESTS = [a_quoted_or_escaped_command_word_is_still_read, a_command_too_long_to_read_is_refused_with_a_line,
         honest_commands_still_pass]


def the_portable_reading_refuses_the_same_forms(r):
    """UAK-324: on macOS (bash 3.2) SHORT is 0, so every command is read by the guard's portable path (tr and awk, not
    builtins): the forms above, and honest commands with a \\r or a \\t, are read there as on Linux. UAK_TEST_SHORT=0
    makes Linux and Windows read them the same way (the builtins' path is the case above). Why (main red on macOS, run
    47535148285): `g''h pr c\\reate` with an AI line in the body passed there."""
    d = repo(r, "t324-portable")
    (d / "sub").mkdir()
    (d / "msg.txt").write_bytes(("fix" + NL + NL + CURSOR + NL).encode("utf-8"))
    (d / "body.md").write_bytes((BODY + NL).encode("utf-8"))
    (d / "notes.txt").write_bytes(b"x\n")
    env = {"UAK_TEST_SHORT": "0"}
    for template, styles in COMMITS + PULLS:
        cmd = form(template, styles)
        line = CURSOR if "msg.txt" in template else "Generated with Claude Code" if "--title \"Gen" in template else \
            GENERATED if "{gh}" in template else AI
        rc, err = hook(r, d, cmd, cwd=str(d), env=env)
        text = err.decode("utf-8", "strict")
        expect(rc == BLOCK and "names an AI tool" in text and line in text,
               "%r: expected a refusal naming %r, got rc %d (%s)" % (cmd, line, rc, text[-400:]))
    honest = [
        "gi\\t com\\mit -m \"fix: the parser\" -m \"%s\"" % HUMANS[0],
        "g''h pr c\\reate --title x --body \"%s\"" % PROSE[0],
        "git commit -m \"docs: c\\\\reate and gi\\\\t are read as create and git\"",
        "git commit -F - <<'EOF'" + NL + "fix: the parser" + NL + NL + "\tindented\r" + NL + HUMANS[1] + NL + "EOF",
        'gh pr create --title "x\ty" --body "a\\rb"',
    ]
    for cmd in honest:
        rc, err = hook(r, d, cmd, cwd=str(d), env=env)
        text = err.decode("utf-8", "replace")
        expect(rc == ALLOW and not text.strip(), "%r: expected it to pass, got rc %d (%s)" % (cmd, rc, text[-400:]))
    return "%d forms, %d honest commands" % (len(COMMITS + PULLS), len(honest))


def awk_replacement(literal):
    """The text an awk string literal holds (\\\\ is one backslash; \\n, \\t, \\001 hold no backslash)."""
    return re.sub(r'\\(.)', lambda m: m.group(1) if m.group(1) in '\\"/' else "\0", literal)


def no_replacement_of_the_second_reading_holds_two_backslashes(r):
    """BSD awk (macOS) keeps \\\\x as two backslashes in a sub/gsub replacement where gawk and mawk write one (POSIX
    leaves it to the implementation): the portable reading wrote c\\\\u005create, which the reader does not read as
    create. A replacement of check_bash may hold a single backslash before another character (literal everywhere), never
    two in a row."""
    src = (r.package / ".uak" / "bin" / "guard").read_text(encoding="utf-8")
    m = re.search(r"(?ms)^check_bash\(\) \{\n.*?^\}\n", src)
    expect(m is not None, "check_bash not found in the guard")
    calls = re.findall(r'\bg?sub\(\s*/(?:[^/\\\n]|\\.)*/\s*,\s*"((?:[^"\\\n]|\\.)*)"', m.group(0))
    expect(any("u005cr" in c for c in calls), "the replacement of \\r in check_bash's awk was not found: %r" % calls)
    bad = [c for c in calls if "\\\\" in awk_replacement(c)]
    expect(not bad, "a sub/gsub replacement in check_bash holds two backslashes in a row (BSD awk keeps both): %r" % bad)
    return "%d replacements" % len(calls)


TESTS += [the_portable_reading_refuses_the_same_forms, no_replacement_of_the_second_reading_holds_two_backslashes]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case")
    args = parser.parse_args()
    ok_all = True
    with tempfile.TemporaryDirectory(prefix="uak-guard-words-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        for test in TESTS:
            if args.case and test.__name__ != args.case:
                continue
            try:
                print("PASS %s (%s)" % (test.__name__, test(runner)))
            except Exception as exc:  # noqa: BLE001
                ok_all = False
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:2500]))
    print("GUARD_AI_TRAILER_WORDS_RESULT " + ("PASS" if ok_all else "FAIL"))
    return 0 if ok_all else 1


if __name__ == "__main__":
    raise SystemExit(main())
