#!/usr/bin/env python3
"""UAK-248: the guard refuses, before the command runs, a `git commit` or a `gh pr create|edit` whose message, body or
title carries a line of the one list of UAK-247 (kit/.uak/bin/lib/trailers.sh): Co-authored-by an AI tool, a
Claude-Session link, a whole "Generated with TOOL" line. Why (read in the code, 2026-12-03): the guard dropped the
text of `git commit -m`, so such a line was seen only by the commit-msg hook, after the agent had written it, and a
pull request body was never seen at all.

What is read: -m (several, glued, -am, --message, --message=, abbreviated --me), --trailer, -F/--file of a regular file
that exists when the hook runs (relative to the payload's cwd), -F - fed by a heredoc or a here-string, the body of
`"$(cat <<'EOF' … EOF)"`, $'…' quoting, chains, subshells and `bash -c '…'`; for gh: --body, -b, --body-file, -F,
--title, -t, also in `gh -R o/r pr create` and `gh pr new`. What is not read (for a commit, the commit-msg hook still
checks it): a variable or any other command substitution, a file under a `cd` or `git -C`, a file that does not exist,
a pipe. A command that is not a commit or a pull request does not load the list nor start its awk.
Every command goes through `guard bash claude` with a JSON payload on stdin from a file (Git Bash expands arguments a
native program passes); what is printed is checked as bytes."""
import argparse
import itertools
import json
import os
import tempfile
from pathlib import Path

from test_hack import Runner, expect, resolve_binary

BLOCK, ALLOW = 2, 0
NL = "\n"
ROBOT = "\U0001F916 "
# The lines are data built here (UAK-247's table holds the whole list; these are the ones agents write).
AI = "Co-Authored-By: Claude <noreply@anthropic.com>"
SESSION = "Claude-Session: https://claude.ai/code/session_01AbCdEfGh"
CURSOR = "Co-authored-by: Cursor <cursoragent@cursor.com>"
GENERATED = ROBOT + "Generated with [Claude Code](https://claude.com/claude-code)"
HUMANS = [
    "Co-authored-by: Ana Perez <ana.perez@example.org>",
    "Co-authored-by: ana <12345+ana@users.noreply.github.com>",
    "Co-authored-by: Claude Monet <claude.monet@example.org>",
    "Co-authored-by: dependabot[bot] <49699333+dependabot[bot]@users.noreply.github.com>",
    "Signed-off-by: Ana Perez <ana.perez@example.org>",
]
PROSE = [
    "docs: explain how Claude Code writes its attribution and how to turn it off",
    "fix: a line like Co-Authored-By: Claude <noreply@anthropic.com> is now refused by the guard",
    "test: the rule quotes \"Generated with [Claude Code]\" inside a sentence",
]


def payload(cmd, cwd=None, ascii_only=False):
    tool = {"command": cmd}
    body = {"session_id": "uak248", "tool_name": "Bash", "tool_input": tool}
    if cwd is not None:
        body["cwd"] = cwd
    return json.dumps(body, ensure_ascii=ascii_only)


CALLS = itertools.count()


def hook(r, d, cmd, cwd=None, ascii_only=False, env=None, trace=None):
    """guard bash claude, the payload on stdin from a file; stderr kept as bytes in a file. env T248_SHIMS: a folder put
    in front of PATH inside bash (a Windows PATH from here would be ;-separated)."""
    n = next(CALLS)
    src = r.scratch / ("p248-%d.json" % n)
    err = r.scratch / ("p248-%d.err" % n)
    src.write_bytes(payload(cmd, cwd, ascii_only).encode("utf-8"))
    guard = str(r.package / ".uak" / "bin" / "guard")
    if trace is None:
        script = '[ -z "${T248_SHIMS:-}" ] || PATH="$T248_SHIMS:$PATH"; exec < "$1" 2> "$2"; shift 2; exec "$@"'
        args = [r.bash, "-c", script, "_", src.as_posix(), err.as_posix(), r.bash, guard, "bash", "claude"]
    else:
        script = ('[ -z "${T248_SHIMS:-}" ] || PATH="$T248_SHIMS:$PATH"; exec 9>>"$3" < "$1" 2> "$2"; shift 3; '
                  "exec env BASH_XTRACEFD=9 'PS4=+$BASHPID ' SHELLOPTS=xtrace \"$@\"")
        # `bash` from PATH: Git for Windows' bin/bash.exe is a launcher, and fd 9 does not reach the shell it starts.
        args = [r.bash, "-c", script, "_", src.as_posix(), err.as_posix(), trace.as_posix(), "bash", guard, "bash", "claude"]
    out = r.run(args, cwd=d, env=env or {}, allowed=None)
    return out.returncode, err.read_bytes()


def repo(r, name):
    d = r.scratch / name
    d.mkdir(parents=True)
    r.g(d, "init", "-q")
    return d


def expect_all(r, d, cases, cwd=None, ascii_only=False):
    for cmd, want in cases:
        rc, err = hook(r, d, cmd, cwd=cwd, ascii_only=ascii_only)
        expect(rc == want, "%r: expected rc %d, got %d (%s)" % (cmd, want, rc, err.decode("utf-8", "replace")[-400:]))


def refused_naming(r, d, cmd, line, cwd=None, ascii_only=False):
    """Refused, and the line is named as it is (it is printable)."""
    rc, err = hook(r, d, cmd, cwd=cwd, ascii_only=ascii_only)
    text = err.decode("utf-8", "strict")
    expect(rc == BLOCK, "%r: expected a refusal, got rc %d (%s)" % (cmd, rc, text[-400:]))
    expect("names an AI tool" in text and line in text, "%r: the refusal does not name %r:\n%s" % (cmd, line, text))
    return text


def a_commit_message_with_an_ai_line_is_refused(r):
    d = repo(r, "t248-commit")
    (d / "sub").mkdir()
    for line in (AI, SESSION, CURSOR, GENERATED):
        refused_naming(r, d, 'git commit -m "fix: the parser" -m "%s"' % line, line)
    msg = "fix: the parser" + NL + NL + AI
    forms = [
        'git commit -m "%s"' % msg,
        "git commit -m '%s'" % msg,
        'git commit -am "%s"' % msg,
        'git commit -m"%s"' % msg,
        "git commit -m'%s'" % AI,
        'git commit --message="%s"' % msg,
        'git commit --message "%s"' % msg,
        'git commit --me="%s"' % msg,
        'git commit --m="%s"' % msg,
        'git commit -vsm "%s"' % msg,
        'git commit --amend -m "%s"' % msg,
        'git commit -m "fix: one" -m "two" -m "%s"' % AI,
        'git -C sub commit -m "%s"' % msg,
        'git --no-pager -c core.editor=true commit -v -m "%s"' % msg,
        '/usr/bin/git commit -m "%s"' % msg,
        'GIT_AUTHOR_NAME=x git commit -m "%s"' % msg,
        'git add a.txt && git commit -m "%s"' % msg,
        'git status; git commit -m "%s" && git push -u origin feat/x' % msg,
        '(cd sub && git commit -m "%s")' % msg,
        'if git diff --cached --quiet; then echo none; else git commit -m "%s"; fi' % msg,
        'for f in a b; do git add "$f"; done; { git commit -m "%s"; }' % msg,
        "bash -c 'git commit -m \"%s\"'" % msg,
        "sh -lc \"git add . && git commit -m '%s'\"" % msg,
        "git commit -m $'fix: the parser\\n\\n%s'" % AI,
        "git commit -m $'fix\\n\\nCo-Authored-By: Cl\\x61ude <noreply@anthropic.com>'",
        'git commit -m "fix" --trailer "%s"' % AI,
        'git commit -m "fix" --trailer="Co-authored-by=Claude <noreply@anthropic.com>"',
        'git commit -m "fix: $(date) and more" -m "%s"' % AI,
    ]
    for cmd in forms:
        rc, err = hook(r, d, cmd)
        expect(rc == BLOCK, "%r: expected a refusal, got %d (%s)" % (cmd, rc, err.decode("utf-8", "replace")[-300:]))
    # The JSON of a harness that escapes every non-ASCII character (\u2028, \ud83e\udd16) is read as the text.
    refused_naming(r, d, 'git commit -m "fix" -m "%s"' % GENERATED, GENERATED, ascii_only=True)
    expect_all(r, d, [('git commit -m "fix" -m "Co-Authored-By: Cl\u200baude <noreply@anthropic.com>"', BLOCK),
                      ('git commit -m "fix" -m "Co-Authored-By: Cl\u0430ude <someone@example.org>"', BLOCK)], ascii_only=True)
    # A message file: relative to the payload's cwd, absolute, CRLF, -aF cluster, --file=.
    (d / "msg.txt").write_bytes(("fix: the parser" + NL + NL + CURSOR + NL).encode("utf-8"))
    (d / "crlf.txt").write_bytes(("fix: the parser\r\n\r\n" + AI + "\r\n").encode("utf-8"))
    for cmd, line in (("git commit -F msg.txt", CURSOR), ("git commit --file=msg.txt", CURSOR), ("git commit -aF msg.txt", CURSOR),
                      ("git commit --file crlf.txt", AI), ('git commit -F "%s"' % (d / "msg.txt").as_posix(), CURSOR)):
        refused_naming(r, d, cmd, line, cwd=str(d))
        refused_naming(r, d, cmd, line)
    # A path with a space and accented letters, relative and absolute (CI's temp folder is such a path on purpose).
    odd = d / "Jos\u00e9 P\u00e9rez notes"
    odd.mkdir()
    (odd / "m s g.txt").write_bytes(("fix" + NL + NL + AI + NL).encode("utf-8"))
    for cmd in ('git commit -F "Jos\u00e9 P\u00e9rez notes/m s g.txt"', "git commit --file='%s'" % (odd / "m s g.txt").as_posix(),
                'gh pr create --title x --body-file "Jos\u00e9 P\u00e9rez notes/m s g.txt"'):
        refused_naming(r, d, cmd, AI, cwd=str(d))
        refused_naming(r, d, cmd, AI, ascii_only=True)
    # Only a regular file is opened: a device is not read (and does not hang the hook).
    expect_all(r, d, [("git commit -F /dev/zero", ALLOW), ("git commit -F sub", ALLOW)])
    # The payload's cwd is the shell's: the file read is the one there, not the one where the hook process stands.
    (d / "sub" / "msg.txt").write_bytes(("fix" + NL + NL + SESSION + NL).encode("utf-8"))
    refused_naming(r, d, "git commit -F msg.txt", SESSION, cwd=str(d / "sub"))
    # What is printed passes the allow-list (bytes): no control, bidi or invalid byte reaches the terminal, a '?'
    # stands for each, and a cut never splits a character.
    nasty = AI + " \x1b[31mred\x1b[0m \u202ex\u202c \x85 \x07"
    (d / "nasty.txt").write_bytes(("fix" + NL + NL).encode("utf-8") + nasty.encode("utf-8") + b" \xff\xc3 end\n" +
                                  (("Co-Authored-By: Claude <noreply@anthropic.com> " + "\u00e9" * 300) + NL).encode("utf-8"))
    for cmd in ('git commit -m "fix" -m "%s"' % nasty, "git commit -F nasty.txt"):
        rc, err = hook(r, d, cmd)
        expect(rc == BLOCK, "%r: rc %d" % (cmd, rc))
        text = err.decode("utf-8", "strict")  # a cut in the middle of a character would not decode
        for bad in (b"\x1b", b"\x07", b"\xc2\x85", "\u202e".encode("utf-8"), "\u202c".encode("utf-8"), b"\xff"):
            expect(bad not in err, "%r: the byte(s) %r reached the output:\n%r" % (cmd, bad, err))
        expect(AI + " ?[31mred?[0m ?x? ? ?" in text, "%r: the line is not shown cleaned:\n%s" % (cmd, text))
    rc, err = hook(r, d, "git commit -F nasty.txt")
    long_line = [ln for ln in err.decode("utf-8").splitlines() if "\u00e9" in ln][0]
    expect(long_line.endswith("...") and long_line.count("\u00e9") < 200, "the long line is not cut by characters: %r" % long_line)
    expect(" ?? end" in err.decode("utf-8"), "invalid UTF-8 is not shown as '?': %r" % err)
    # The refusal says what to do; doing it passes.
    text = refused_naming(r, d, 'git commit -m "fix: the parser" -m "%s"' % AI, AI)
    expect("Remove the line" in text and "run the command again" in text and "Nothing was committed or sent" in text, text)
    expect_all(r, d, [('git commit -m "fix: the parser"', ALLOW)])
    text = refused_naming(r, d, "git commit -F msg.txt", CURSOR)
    expect("msg.txt" in text and "the file named above" in text, text)
    (d / "msg.txt").write_bytes(("fix: the parser" + NL).encode("utf-8"))
    expect_all(r, d, [("git commit -F msg.txt", ALLOW)])
    return "%d forms" % (len(forms) + 4)


def a_heredoc_commit_message_is_read(r):
    d = repo(r, "t248-heredoc")
    body = "fix: the parser keeps (the) last line" + NL + NL + "It's what \"we\" want; `x` and $(y) are text." + NL + NL
    cases = [
        # Claude Code's own form, with the line after quotes, an apostrophe and parentheses.
        ('git commit -m "$(cat <<\'EOF\'' + NL + body + AI + NL + "EOF" + NL + ')"', AI),
        ('git add a.txt && git commit -m "$(cat <<\'EOF\'' + NL + body + SESSION + NL + "EOF" + NL + ')" && git push', SESSION),
        ('git commit -m "$(cat <<EOF' + NL + body.replace("$(y)", "y") + CURSOR + NL + "EOF" + NL + ')"', CURSOR),
        ("git commit -F - <<'EOF'" + NL + body + AI + NL + "EOF", AI),
        ("git commit -F - <<\"MSG\"" + NL + body + GENERATED + NL + "MSG" + NL + "git push", GENERATED),
        ("git commit --file=- <<EOF" + NL + "fix" + NL + NL + AI + NL + "EOF", AI),
        ("git commit -F- <<\\EOF" + NL + "fix" + NL + NL + AI + NL + "EOF", AI),
        ("git commit -F - <<-'EOF'" + NL + "\tfix" + NL + "\t" + AI + NL + "\tEOF", AI),
        ("cat > notes.txt <<'A'" + NL + "anything" + NL + "A" + NL + "git commit -F - <<'B'" + NL + "fix" + NL + NL + AI + NL + "B", AI),
        ("git commit -F - <<< $'fix\\n\\n%s'" % AI, AI),
    ]
    for cmd, line in cases:
        refused_naming(r, d, cmd, line)
        refused_naming(r, d, cmd, line, ascii_only=True)
    # A long message (past 16 KB the command reaches the reader through a pipe, not the environment).
    long_body = NL.join("    value_%d = compute(\"x\", %d)  # it's a \"quoted\" comment" % (k, k) for k in range(400))
    text = refused_naming(r, d, "git commit -F - <<'EOF'" + NL + "fix" + NL + NL + long_body + NL + AI + NL + "EOF", AI)
    expect("line 403:" in text, text)
    # The same forms with a human line or none pass; a heredoc read by another command is not a message.
    expect_all(r, d, [
        ('git commit -m "$(cat <<\'EOF\'' + NL + body + HUMANS[0] + NL + "EOF" + NL + ')"', ALLOW),
        ("git commit -F - <<'EOF'" + NL + body + HUMANS[1] + NL + "EOF", ALLOW),
        ("cat > notes.md <<'EOF'" + NL + AI + NL + "EOF" + NL + 'git commit -m "docs: notes"', ALLOW),
        ("git commit -m \"fix\" && cat <<'EOF'" + NL + AI + NL + "EOF", ALLOW),
    ])
    return "%d heredoc forms" % len(cases)


def a_pr_body_with_generated_with_is_refused(r):
    d = repo(r, "t248-pr")
    text = "## Summary" + NL + "- the parser keeps the last line" + NL + NL + GENERATED
    (d / "body.md").write_bytes((text + NL).encode("utf-8"))
    cases = [
        'gh pr create --title "UAK-1: parser" --body "%s"' % text,
        "gh pr create --title 'UAK-1: parser' --body '%s'" % text,
        'gh pr create -t "UAK-1: parser" -b "%s"' % text,
        'gh pr create --title "UAK-1: parser" --body="%s"' % text,
        'gh pr create --title x -b"%s"' % text,
        "gh pr create --title x --body-file body.md",
        "gh pr create --title x -F body.md",
        "gh pr create --title x --body-file=body.md --base main",
        'gh pr edit 12 --body "%s"' % text,
        'gh -R o/r pr create --draft --title x --body "%s"' % text,
        'gh pr --repo o/r create --title x --body "%s"' % text,
        'gh pr new --title x --body "%s"' % text,
        'gh pr create --title "Generated with Claude Code" --body "a b c"',
        'gh pr create --title x --body "$(cat <<\'EOF\'' + NL + text + NL + "EOF" + NL + ')"',
        "gh pr create --title x --body-file - <<'EOF'" + NL + text + NL + "EOF",
        "git push -u origin feat/x && gh pr create --title x --body \"%s\"" % text,
    ]
    for cmd in cases:
        line = "Generated with Claude Code" if "--title \"Generated" in cmd else GENERATED
        refused_naming(r, d, cmd, line, cwd=str(d))
    refused_naming(r, d, cases[0], GENERATED, ascii_only=True)
    # The refusal names the body file; with the line removed, as it says, the same command passes.
    text = refused_naming(r, d, "gh pr create --title x --body-file body.md", GENERATED)
    expect("--body-file body.md, line 4:" in text, text)
    (d / "body.md").write_bytes(("## Summary" + NL + "- the parser keeps the last line" + NL).encode("utf-8"))
    expect_all(r, d, [("gh pr create --title x --body-file body.md", ALLOW), ('gh pr create --title "UAK-1: parser" --body "a b c"', ALLOW)])
    refused_naming(r, d, 'gh pr create --title x --body "fix' + NL + NL + AI + '"', AI)
    expect_all(r, d, [
        ('gh pr create --title "UAK-1: parser" --body "This documents how Claude Code writes its attribution."', ALLOW),
        ("gh pr create --title x --body-file - <<'EOF'" + NL + "## Summary" + NL + PROSE[1] + NL + "EOF", ALLOW),
        ("gh pr create --fill", ALLOW),
    ])
    return "%d forms" % len(cases)


def reading_the_log_for_the_line_passes(r):
    d = repo(r, "t248-read")
    expect_all(r, d, [
        ("git log --grep 'Co-Authored-By: Claude'", ALLOW),
        ("git log --format=%%B | grep -n '%s'" % AI, ALLOW),
        ("gh pr view 5", ALLOW),
        ("gh pr view 5 --json body --jq .body", ALLOW),
        ('echo "%s"' % AI, ALLOW),
        ("printf '%%s\\n' '%s' > notes.txt" % GENERATED, ALLOW),
        ('grep -rn "Generated with \\[Claude Code\\]" .', ALLOW),
        ('git commit -m "fix: the parser" && echo "%s"' % AI, ALLOW),
        ("git commit -F missing-message.txt", ALLOW),
    ])
    # Cost: a command that is not a commit or a pull request never loads the list nor starts its awk; a commit starts
    # one awk. The trace shows what is sourced (every system); an awk shim in front of PATH counts the guard's awk calls
    # that carry the reader (not on Windows: a shim counts nothing under Git Bash, as in test_guard_wizard_files).
    shims = r.scratch / "t248-shims"
    shims.mkdir()
    real = r.run([r.bash, "-c", "type -P awk"], cwd=d).stdout.strip()
    (shims / "awk").write_bytes(('#!/usr/bin/env bash\ncase "$*" in *ct_parse*) printf \'x\\n\' >> "$CT_TEST_LOG";; esac\n'
                                 'exec "%s" "$@"\n' % real).encode("utf-8"))
    r.run([r.bash, "-c", 'chmod +x "$1"', "_", (shims / "awk").as_posix()], cwd=d)
    counted = os.name != "nt"
    for cmd, want in (("ls -la src", 0), ("git status && git log --oneline", 0), ("gh pr view 3", 0),
                      ("git log --grep 'Co-Authored-By: Claude'", 0), ("echo '%s'" % AI, 0), ("npm test", 0),
                      ('git commit -m "fix: the parser keeps the last line"', 1), ('gh pr create --title x --body "a b"', 1)):
        n = next(CALLS)
        log = r.scratch / ("t248-awk-%d.log" % n)
        log.write_bytes(b"")
        trace = r.scratch / ("t248-trace-%d.txt" % n)
        rc, err = hook(r, d, cmd, env={"T248_SHIMS": shims.as_posix(), "CT_TEST_LOG": log.as_posix()}, trace=trace)
        calls = log.read_bytes().count(b"x")
        expect(rc == 0 and (calls == want or not counted), "%r: %d awk calls of the reader, expected %d (rc %d)" % (cmd, calls, want, rc))
        # Bash 3.2 has no BASH_XTRACEFD: its trace goes to stderr.
        seen = trace.read_bytes() + err
        sourced = b"trailers.sh" in seen
        expect(sourced == bool(want), "%r: trailers.sh sourced: %s" % (cmd, sourced))
    return "reads pass"


def a_human_coauthor_commit_passes(r):
    d = repo(r, "t248-human")
    cases = []
    for line in HUMANS:
        cases.append(('git commit -m "fix: the parser" -m "%s"' % line, ALLOW))
        cases.append(("git commit -F - <<'EOF'" + NL + "fix: the parser" + NL + NL + line + NL + "EOF", ALLOW))
    for line in PROSE:
        cases.append(("git commit -m '%s'" % line, ALLOW))
    (d / "human.txt").write_bytes(("fix" + NL + NL + HUMANS[1] + NL).encode("utf-8"))
    cases += [
        ("git commit -F human.txt", ALLOW),
        ('git commit -m "fix: the parser" -m "%s" -m "%s"' % (HUMANS[0], HUMANS[1]), ALLOW),
        ('gh pr create --title "docs: Claude Code attribution" --body "%s"' % PROSE[0], ALLOW),
        ('git commit -m "$MSG"', ALLOW),
    ]
    expect_all(r, d, cases, cwd=str(d))
    expect_all(r, d, cases[:4], ascii_only=True)
    return "%d human or prose messages" % len(cases)


TESTS = [a_commit_message_with_an_ai_line_is_refused, a_heredoc_commit_message_is_read, a_pr_body_with_generated_with_is_refused,
         reading_the_log_for_the_line_passes, a_human_coauthor_commit_passes]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case")
    args = parser.parse_args()
    ok_all = True
    with tempfile.TemporaryDirectory(prefix="uak-guard-ai-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        for test in TESTS:
            if args.case and test.__name__ != args.case:
                continue
            try:
                print("PASS %s (%s)" % (test.__name__, test(runner)))
            except Exception as exc:  # noqa: BLE001
                ok_all = False
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:2500]))
    print("GUARD_AI_TRAILER_RESULT " + ("PASS" if ok_all else "FAIL"))
    return 0 if ok_all else 1


if __name__ == "__main__":
    raise SystemExit(main())
