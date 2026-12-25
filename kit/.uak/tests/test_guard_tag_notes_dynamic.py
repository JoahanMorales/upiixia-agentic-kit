#!/usr/bin/env python3
"""UAK-411: a dynamic command word before a push to the base, a remote delete or --no-verify is asked, and an AI
co-author or "Generated with" line in a tag's message or a note is refused as in a commit's message.

Why (follow-ups 107 and 86, played on 2026-12-15 on main 0349420e1): `x=git; $x reset --hard` was asked, but `x=git; $x
push origin main`, `$x push --delete origin feat/a` and `$x commit --no-verify -m a` were allowed; `git tag -a v1 -m` and
`git notes add -m` with a line that names an AI tool were allowed, and neither CI nor the commit-msg hook reads those.
Not read (HONEST LIMIT): gh api -f body= and gh pr create --body "$(cat f)" (CI reads the pull request's text), a tag or a
note after a dynamic command word, a message in a variable, what an editor writes.

Every row goes through `guard bash claude` with a JSON payload, on the builtin path and with UAK_TEST_SHORT=0 (the path
of bash 3.2); on Windows on the first alone. No command of the tables is ever run."""
import argparse
import subprocess
import tempfile
import time
from pathlib import Path

import test_guard_assign_forms as forms
import test_guard_read_length as length
from test_guard_assign_forms import each_path, guard, repo
from test_hack import Failure, Runner, expect, resolve_binary

B, NL = chr(92), chr(10)
# Built from pieces: a whole line of that shape is what the kit's own scans refuse.
LINE = "Co-Authored" + "-By: Claude <noreply@" + "anthropic.com>"
MADE = "Generated" + " with [Claude Code](https://claude.com/claude-code)"
SENTENCE = "a command whose command word is dynamic"

PUSHES = [
    "x=git; $x push origin main", "x=git; $x push origin HEAD:main", "x=git; $x push origin feat/a:refs/heads/main", "x=git; ${x} push -u origin master",
    'x=git; "$x" push origin main', "x=git; $x -C sub push origin main", "x=git; $x $o push origin main", "x=git; $x push origin claims",
    "$(echo git) push origin main", "`echo git` push origin main", "$(command -v git) -C sub push origin main", "x=git; A=1 $x push origin main",
    "x=git; cd sub && $x push origin 'main'", "x=git; nohup $x push origin main", "x=git; if true; then $x push origin main; fi",
    "x=git; $x push " + B + NL + " origin main", "x=git; bash -c '$x push origin main'", "x=git" + NL + "$x push origin main",
]
OTHERS = [
    "x=git; $x push --delete origin feat/a", "x=git; $x push -d origin feat/a", "x=git; $x push --del origin feat/a", "x=git; $x push origin :feat/a",
    "x=git; $x push --prune origin", "x=git; $x commit --no-verify -m a", "x=git; $x commit -n -m a", "x=git; $x commit -an -m a",
    "x=git; $x commit -m a --no-verify", "x=git; $x push --no-verify origin feat/a", "$(echo git) commit --no-verify -m a",
]
DYNAMIC_PASS = [
    "x=git; $x status", "x=git; $x push origin feat/a", "x=git; $x push -u origin feat/main-page", "x=git; $x commit -m 'n'", "x=git; $x commit -m \"$(cat m)\"",
    "x=git; $x log main", "x=git; $x diff main -- a", "x=git; $x commit -mnote", "$PY push.py main", "$PY -m commit", "echo $x push origin main",
    'git commit -m "docs: $x push origin main is asked"', 'git commit -m "$(date) push --delete"', "d=$(date); git push origin feat/a",
    'WT=/a; git -C "$WT" push origin feat/a', "x=$(git push origin feat/a)", "npm run push $x main", "echo \"$x\"; ls main",
]
TAGS = [
    'git tag -a v1 -m "%s"' % LINE, "git tag -a v1 -m 'release'" + ' -m "%s"' % LINE, 'git tag -am "%s" v1' % LINE, 'git tag v1 -m"%s"' % LINE,
    'git tag -a v1 --message "%s"' % LINE, 'git tag -a v1 --message="release 7.1' + NL + NL + LINE + '"', 'git tag -s -u KEY -m "%s" v1' % LINE,
    'git tag -a v1 -m "%s"' % MADE, 'git -C sub tag -a v1 -m "%s"' % LINE, 'g""it t' + B + 'ag -a v1 -m "%s"' % LINE,
    "git tag -a v1 -F - <<'EOF'" + NL + "release" + NL + NL + LINE + NL + "EOF",
    'git tag -a v1 -m "$(cat <<\'EOF\'' + NL + "release" + NL + LINE + NL + 'EOF' + NL + ')"',
    "bash -c 'git tag -a v1 -m \"%s\"'" % LINE, 'git status && git tag -a v1 -m "%s" && ls' % LINE,
    'git tag -a v1 --trailer "%s"' % LINE, 'gi' + B + 't tag -a v1 -m "%s"' % LINE,
    'git commit -m a && git tag -a v1 -m "%s"' % LINE,
]
NOTES = [
    'git notes add -m "%s"' % LINE, 'git notes append -m "%s" HEAD' % LINE, 'git notes add -m "ok" -m "%s"' % LINE, 'git notes --ref review add -m "%s"' % LINE,
    'git notes --ref=review append --message="%s"' % LINE, 'git notes add -fm "%s"' % LINE, 'git notes add -m "%s"' % MADE,
    "git notes add -F - HEAD <<'EOF'" + NL + LINE + NL + "EOF", 'git -c a.b=c notes add -m "%s"' % LINE,
]
PASSES = [
    'git tag -a v1 -m "release 7.1"', "git tag -l", "git tag", "git tag -l 'v*' --sort=-v:refname", "git tag -d v1", "git notes show", "git notes list",
    'git notes add -m "reviewed by Ana"', 'git tag -a v1 -m "Co-Authored-By: Ana <ana@example.org>"', 'git tag -a v1 -m "Claude reads the tag"',
    'git tag -a v1 -m "the line %s is refused"' % LINE, "git tag -a v1 -F missing.txt", "git notes add -F missing.txt", "git tag --merged main",
    'git notes remove HEAD', 'echo "git tag -m" "by"', 'grep -rn "Co-Authored" tags', "git log --tags --notes --grep 'by'", "x=git; $x tag -l",
    "git tag -v v1 -- by",
]


def tells(r, d, rows, words):
    wrong = []
    for cmd in rows:
        _rc, out, err = guard(r, d, cmd)
        if words not in out + err:
            wrong.append("%r: %s" % (cmd, (out + err)[:200]))
    expect(not wrong, "without %r: %s" % (words, " | ".join(wrong[:4])))


def dynamic(r, name, rows):
    d = repo(r, name)
    n = each_path(r, d, [(cmd, "ask:dynamic") for cmd in rows])
    tells(r, d, rows, SENTENCE)
    return n + each_path(r, d, [(cmd, "block:cannot") for cmd in rows[:3]], harness="codex")


def a_dynamic_word_before_a_base_push_is_asked(r):
    n = dynamic(r, "t411-push", PUSHES)
    d = repo(r, "t411-dpass")
    return "%d answers" % (n + each_path(r, d, [(cmd, "allow") for cmd in DYNAMIC_PASS]))


def a_dynamic_word_before_delete_or_no_verify_is_asked(r):
    return "%d answers" % dynamic(r, "t411-more", OTHERS)


def refused(r, name, rows, verb):
    d = repo(r, name)
    (d / "ai.txt").write_bytes(("release" + NL + NL + LINE + NL).encode("utf-8"))
    (d / "ok.txt").write_bytes(b"release\n")
    n = each_path(r, d, [(cmd, "block:other") for cmd in rows + [verb + " -F ai.txt", verb + " --file=ai.txt"]])
    n += each_path(r, d, [(verb + " -F ok.txt", "allow")])
    tells(r, d, rows, "names an AI tool as a co-author or as the source of the work")
    tells(r, d, rows, verb.split(" -")[0][:7])
    return "%d answers" % n


def an_ai_line_in_a_tag_message_is_refused(r):
    return refused(r, "t411-tag", TAGS, "git tag -a v1")


def an_ai_line_in_a_note_is_refused(r):
    return refused(r, "t411-note", NOTES, "git notes add")


def ordinary_tags_and_notes_pass(r):
    d = repo(r, "t411-pass")
    return "%d answers" % each_path(r, d, [(cmd, "allow") for cmd in PASSES])


def a_long_text_asks_the_clock_first(r):
    """UAK-485: a step that nothing can stop first asks `fits`. In a copy where the Nth question asked by a rule is refused, each
    step of the two rules on a long command is; and guard_rule_dynamic_word asks again for the rule for dumps, which it delays."""
    d, own, n = repo(r, "t411-clock"), r.package, 0
    call = "  guard_rules   # UAK-375: every"
    word, tag = "guard_rule_dynamic_word", "guard_rule_tag_notes"
    push, note = "x=git; $x push origin feat/a", 'git tag -a v1 -m "by a' + B + 't b"'
    rows = [(word, 1, "words", push), (word, 2, "later", push), (word, 3, "dump", push), (tag, 1, "message", note), (tag, 2, "message", note),
            (tag, 1, None, "git tag -a v1 -m 'release'"), (word, 1, None, "x=git; $x status")]
    try:
        for rule, at, step, cmd in rows:
            r.package = length.guard_copy(r, "t411-late-%d" % n, (call, "  gx=0; fits() { [ \"$GR_RUN\" != %s ] || { gx=$((gx + 1)); [ $gx -ne %d ] || "
                                          "block \"late: $1 ${#2}\"; }; }; guard_rule_dump_time() { fits dump \"$GR_RAW\"; }\n" % (rule, at) + call))
            _rc, out, err = guard(r, d, cmd + "; ls" + " a" * 3000)
            n += 1
            expect(("late: %s 6" % step in err) if step else "late: " not in err, "%s, question %d of %r: %s" % (rule, at, cmd, (out + err)[:300]))
    finally:
        r.package = own
    return "%d answers" % n


TESTS = [a_dynamic_word_before_a_base_push_is_asked, a_dynamic_word_before_delete_or_no_verify_is_asked,
         an_ai_line_in_a_tag_message_is_refused, an_ai_line_in_a_note_is_refused, ordinary_tags_and_notes_pass,
         a_long_text_asks_the_clock_first]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case")
    args = parser.parse_args()
    ok_all = True
    with tempfile.TemporaryDirectory(prefix="uak-guard-tags-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        for test in TESTS:
            if args.case and test.__name__ != args.case:
                continue
            t = time.monotonic()
            try:
                print("PASS %s (%s; %.1f s)" % (test.__name__, test(runner), time.monotonic() - t), flush=True)
            except (Failure, AssertionError, subprocess.TimeoutExpired, OSError) as exc:
                ok_all = False
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:2500]), flush=True)
    print("GUARD_TAG_NOTES_RESULT %s (%d guard calls)" % ("PASS" if ok_all else "FAIL", forms.COUNT[0]))
    return 0 if ok_all else 1


if __name__ == "__main__":
    raise SystemExit(main())
