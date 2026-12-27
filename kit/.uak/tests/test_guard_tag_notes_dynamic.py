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
import os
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
SESSION = "Claude" + "-Session: https://claude" + ".ai/code/session_1"
MADE = "Generated" + " with [Claude Code](https://claude.com/claude-code)"
SENTENCE = "a command whose command word is dynamic"

PUSHES = [
    "x=git; $x push origin main", "x=git; $x push origin HEAD:main", "x=git; $x push origin feat/a:refs/heads/main", "x=git; ${x} push -u origin master",
    'x=git; "$x" push origin main', "x=git; $x -C sub push origin main", "x=git; $x $o push origin main", "x=git; $x push origin claims",
    "$(echo git) push origin main", "`echo git` push origin main", "$(command -v git) -C sub push origin main", "x=git; A=1 $x push origin main",
    "x=git; cd sub && $x push origin 'main'", "x=git; nohup $x push origin main", "x=git; if true; then $x push origin main; fi",
    "x=git; $x push " + B + NL + " origin main", "x=git; bash -c '$x push origin main'", "x=git" + NL + "$x push origin main",
    "x=git; $x push origin feat/a main; ls", "x=git; bash -c '$x push origin +main'", "x=git; $x -c a=b push origin main", "x=git; $x --git-dir .git push origin main",
    "x=git; $x --work-tree d push origin main", "x=git; $x --namespace n push origin main", "x=git; $x --config-env a=b push origin main",
    "x=git; $x --super-prefix a push origin main", "x=git; $x push -o ci.skip origin main",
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
    # The verb is commit: a path named main is no ref. A value of an option is no ref. The first word that is no option is the verb.
    "x=git; $x commit -m 'fix' main", "x=git; $x commit -m 'fix' -d", "x=git; $x push -o main origin feat/a", "x=git; $x push --push-option main origin feat/a",
    "x=git; $x push --repo main feat/a", "x=git; $x push --receive-pack main origin feat/a", "x=git; $x push --exec main origin feat/a",
    "$PY manage.py push main", "$PY manage.py commit -n", "x=git; $x push origin dev",
    # An option whose value ends in the base branch's name after a colon is no ref.
    "x=git; $x push --repo=host:main feat/a",
]
# gr_words drops a quoted text of three words or more, so a program whose path holds two spaces leaves no word at all when it
# stands alone: that is a reading, not a failure, and the command passes (review of round 2).
QUOTED = [
    '"$HOME/Library/Application Support/My Tool/push.sh"', '"$HOME/My Drive/two words/push.sh"', '"$LOCALAPPDATA/Programs/My App Two/commit.exe"',
    '"$HOME/My Drive/two words/push.sh";', '"$HOME/My Drive/two words/push.sh"' + NL, '("$HOME/My Drive/two words/push.sh")',
    '"$HOME/My Drive/two words/push.sh" --all', 'cd sub && "$HOME/My Drive/two words/commit.sh"',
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
    # The three kinds of line, each alone: this one holds no "by" and no "generated".
    "git tag -a v1 -m '%s'" % SESSION,
    # A value of an option of git tag is no -- and no message.
    "git tag --local-user -- -m '%s' v1" % LINE, "git tag --sort -- -m '%s' v1" % LINE, "git tag --format -- -m '%s' v1" % LINE,
    "git tag --points-at -- -m '%s' v1" % LINE,
]
NOTES = [
    'git notes add -m "%s"' % LINE, 'git notes append -m "%s" HEAD' % LINE, 'git notes add -m "ok" -m "%s"' % LINE, 'git notes --ref review add -m "%s"' % LINE,
    'git notes --ref=review append --message="%s"' % LINE, 'git notes add -fm "%s"' % LINE, 'git notes add -m "%s"' % MADE,
    "git notes add -F - HEAD <<'EOF'" + NL + LINE + NL + "EOF", 'git -c a.b=c notes add -m "%s"' % LINE,
    "git notes edit -m '%s'" % LINE, "git notes add -m '%s'" % SESSION,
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


def a_quoted_program_path_with_spaces_passes(r):
    d = repo(r, "t411-quoted")
    return "%d answers" % each_path(r, d, [(cmd, "allow") for cmd in QUOTED])


def a_dynamic_word_before_delete_or_no_verify_is_asked(r):
    return "%d answers" % dynamic(r, "t411-more", OTHERS)


def refused(r, name, rows, verb):
    d = repo(r, name)
    (d / "ai.txt").write_bytes(("release" + NL + NL + LINE + NL).encode("utf-8"))
    (d / "ok.txt").write_bytes(b"release\n")
    n = each_path(r, d, [(cmd, "block:other") for cmd in rows + [verb + " -F ai.txt", verb + " --file=ai.txt", verb + " --fi=ai.txt"]])
    n += each_path(r, d, [(verb + " -F ok.txt", "allow"), (verb + " --fi=ok.txt", "allow")])
    tells(r, d, rows, "names an AI tool as a co-author or as the source of the work")
    tells(r, d, rows, verb.split(" -")[0][:7])
    return "%d answers" % n


def an_ai_line_in_a_tag_message_is_refused(r):
    n = int(refused(r, "t411-tag", TAGS, "git tag -a v1").split()[0])
    # A letter of the line written as \u in the command: the text as typed holds no "by", and the escape alone has it read.
    d, spelt = r.scratch / "t411-tag", LINE.replace("-By", "-" + B + "u0042y")
    return "%d answers" % (n + each_path(r, d, [("git tag -a v1 -m '%s'" % spelt, "block:other"), ("git tag -a v1 -m '%su0041na'" % B, "allow")]))


def an_ai_line_in_a_note_is_refused(r):
    return refused(r, "t411-note", NOTES, "git notes add")


def ordinary_tags_and_notes_pass(r):
    d = repo(r, "t411-pass")
    return "%d answers" % each_path(r, d, [(cmd, "allow") for cmd in PASSES])


def a_commit_keeps_its_own_abbreviation_of_file(r):
    """git tag takes --fi for --file; git commit does not (--fixup starts so too): three letters there, as before UAK-411."""
    d = repo(r, "t411-commit")
    (d / "ai.txt").write_bytes(("fix" + NL + NL + LINE + NL).encode("utf-8"))
    return "%d answers" % each_path(r, d, [("git commit --fi=ai.txt", "allow"), ("git commit --fil=ai.txt", "block:other")])


def a_long_text_asks_the_clock_first(r):
    """UAK-485: a step that nothing can stop first asks `fits`. In a copy where the Nth question asked by a rule is refused, each
    step of the two rules on a long command is; and guard_rule_dynamic_word asks again for the rule for dumps, which it delays."""
    d, own, n = repo(r, "t411-clock"), r.package, 0
    call = "  guard_rules   # UAK-375: every"
    word, tag = "guard_rule_dynamic_word", "guard_rule_tag_notes"
    push, note = "x=git; $x push origin feat/a", 'git tag -a v1 -m "by a' + B + 't b"'
    rows = [(word, 1, "words", push), (word, 2, "later", push), (word, 3, "dump", push), (tag, 1, "message", note), (tag, 2, "message", note),
            (tag, 1, None, "git tag -a v1 -m 'release'"), (word, 1, None, "x=git; $x status"),
            # No $ and no backtick: nothing is read, so no question is asked (the first check saves the reading and its awk).
            (word, 1, None, "git push origin feat/a")]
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


def the_base_of_the_project_counts(r):
    """UAK_BASE names another base branch: a push to it is asked, and one to a branch that is not it passes."""
    d = repo(r, "t411-base")
    forms.PATHS["base"] = {"UAK_BASE": "dev"}
    for cmd, want in (("x=git; $x push origin dev", "ask:dynamic"), ("x=git; $x push origin HEAD:dev", "ask:dynamic"), ("x=git; $x push origin feat/a", "allow")):
        got = forms.answer(*guard(r, d, cmd, path="base"))
        expect(got == want, "UAK_BASE=dev, %r: expected %s, got %s" % (cmd, want, got))
    return "3 answers"


def one_command_gets_one_question(r):
    """What check_bash asked about already is not asked again: the reason stands once."""
    d = repo(r, "t411-once")
    for cmd in ("x=git; $x push --force origin main", "x=git; $x push origin main"):
        _rc, out, err = guard(r, d, cmd)
        expect((out + err).count(SENTENCE) == 1, "%r: the reason stands %d times: %s" % (cmd, (out + err).count(SENTENCE), (out + err)[:600]))
    return "2 answers"


def a_reading_without_an_answer_is_refused(r):
    """The awk of the rule of the dynamic word gives nothing (status 0), a word that is no answer, or fails, or the one that reads a
    tag's message again gives nothing or fails: refused, never let through. (The awk of gr_words that keeps the words of a long command
    is not here: words that are rightly none and an awk that prints nothing look alike to the rule, see its HONEST LIMIT and QUOTED.)
    The stand-in is first on PATH, in this test's folder; any other awk of the guard is the real one (only the first gets DW_BASE, only
    the second holds u005cr).
    Not on Windows: Git's bash.exe puts its own folders before PATH, so the stand-in is never the awk that runs (CI, 2026-12-26)."""
    if os.name == "nt":
        return "0 answers; SKIPPED: Git's bash.exe puts its own programs before a stand-in on PATH"
    d, at, n = repo(r, "t411-noawk"), r.scratch / "t411-awk", 0
    real = r.run([r.bash, "-c", "command -v awk"]).stdout.strip()
    expect(real.startswith("/"), "no awk on this machine: %r" % real)
    at.mkdir()
    path = "%s:%s" % (at.as_posix(), r.env["PATH"])
    word, tag = ("dynamic_word", "x=git; $x push origin feat/a", "[ -z \"${DW_BASE+x}\" ]"), \
                ("tag_notes", 'git tag -a v1 -m "by a' + B + 't b"', "case \"$*\" in *u005cr*) false;; esac")
    for (rule, cmd, other), body, want in ((word, "exit 0", "block:other"), (word, "echo 1; exit 0", "block:other"), (word, "exit 3", "block:other"),
                                           (word, "exec %s \"$@\"" % real, "allow"), (tag, "exit 3", "block:other"), (tag, "exec %s \"$@\"" % real, "allow"),
                                           (tag, "exit 0", "block:other")):
        (at / "awk").write_text("#!/bin/sh" + NL + "%s || { %s; }" % (other, body) + NL + "exec %s \"$@\"" % real + NL, encoding="utf-8", newline=NL)
        (at / "awk").chmod(0o755)
        forms.PATHS["awk-gone"] = {"PATH": path}
        got = guard(r, d, cmd, path="awk-gone")
        expect(forms.answer(*got) == want and (want == "allow" or "guard_rule_%s returned status 1" % rule in got[2]),
               "%s, an awk that does %r: expected %s, got %r" % (rule, body, want, got))
        n += 1
    return "%d answers" % n


TESTS = [a_dynamic_word_before_a_base_push_is_asked, a_quoted_program_path_with_spaces_passes, a_dynamic_word_before_delete_or_no_verify_is_asked,
         an_ai_line_in_a_tag_message_is_refused, an_ai_line_in_a_note_is_refused, ordinary_tags_and_notes_pass,
         a_commit_keeps_its_own_abbreviation_of_file, a_long_text_asks_the_clock_first, the_base_of_the_project_counts, one_command_gets_one_question,
         a_reading_without_an_answer_is_refused]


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
