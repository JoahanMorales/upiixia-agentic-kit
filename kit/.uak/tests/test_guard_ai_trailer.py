#!/usr/bin/env python3
"""UAK-248: the guard refuses, before the command runs, a `git commit` or a `gh pr create|edit` whose message, body or
title carries a line of the one list of UAK-247 (kit/.uak/bin/lib/trailers.sh): Co-authored-by an AI tool, a
Claude-Session link, a whole "Generated with TOOL" line. Why (read in the code, 2026-12-03): the guard dropped the
text of `git commit -m`, so such a line was seen only by the commit-msg hook, after the agent had written it, and a
pull request body was never seen at all.

What is read: -m (several, glued, -am, --message, --message=, abbreviated --me), --trailer, -F/--file of a regular file
that exists when the hook runs (relative to the payload's cwd), -F - fed by a heredoc or a here-string, the body of
`"$(cat <<'EOF' … EOF)"`, $'…' quoting, chains, subshells and `bash -c '…'`; for gh: --body, -b, --body-file, -F,
--title, -t, also in `gh -R o/r pr create` and `gh pr new`; a relative file after a literal `cd DIR &&`, and a file a
`cat > FILE <<'EOF'` of the same command writes (its heredoc). What is not read (for a commit, the commit-msg hook still
checks it): a variable or any other command substitution, a file under any other `cd` or `git -C`, a file that does not
exist, a pipe. A command that is not a commit or a pull request does not load the list nor start its awk.
Bounded on any input (review of UAK-248): a file is read through head -c, at most 1 MiB (over that, its first and last
512 KiB), a line is judged by its first 1 KiB, a command over 2 MiB is not read, and the reader is linear; the table of hostile inputs runs each row under
a time limit.
Every command goes through `guard bash claude` with a JSON payload on stdin from a file (Git Bash expands arguments a
native program passes); what is printed is checked as bytes."""
import argparse
import itertools
import json
import os
import re
import subprocess
import tempfile
import time
from pathlib import Path

from test_hack import Failure, Runner, expect, resolve_binary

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


def hook(r, d, cmd, cwd=None, ascii_only=False, env=None, trace=None, timeout=60):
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
    out = r.run(args, cwd=d, env=env or {}, allowed=None, timeout=timeout)
    return out.returncode, err.read_bytes()


def repo(r, name):
    d = r.scratch / name
    d.mkdir(parents=True)
    r.g(d, "init", "-q")
    return d


def expect_all(r, d, cases, cwd=None, ascii_only=False, timeout=60):
    for cmd, want in cases:
        rc, err = hook(r, d, cmd, cwd=cwd, ascii_only=ascii_only, timeout=timeout)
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
    # Only a regular file is opened: a device is not read (and does not hang the hook: a reader that opened it fails here
    # in seconds, by the timeout, instead of hanging the suite).
    expect_all(r, d, [("git commit -F /dev/zero", ALLOW), ("git commit -F sub", ALLOW)], timeout=20)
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


# The reader alone: commit_text as the guard holds it (cut out by its column-0 braces), on a command read from a file.
READER = """set -u
LC_ALL=C; export LC_ALL
NL=$'\\n'; input=
here=$1/.uak/bin
. "$here/lib/trailers.sh"
eval "$(sed -n '/^commit_text() {/,/^}/p' "$here/guard")"
commit_text "$(cat "$2")"
printf '%s' "$CT"
"""
WINDOWS = os.name == "nt"
# Seconds a row may take: 5 on Linux and macOS (each row takes under 1 s on the slow dev machine); Windows starts
# processes slowly and its runner is the slowest, so 20 there.
LIMIT = 20.0 if WINDOWS else 5.0
MB = 1 << 20


def timed(what, fn):
    """fn() under LIMIT: a reader that hangs is killed by fn's own timeout (LIMIT + 10 s) and fails the row."""
    t = time.monotonic()
    try:
        got = fn()
    except subprocess.TimeoutExpired:
        raise Failure("%s: no answer in %d s (killed)" % (what, LIMIT + 10))
    took = time.monotonic() - t
    expect(took < LIMIT, "%s: %.1f s, the bound is %d s" % (what, took, LIMIT))
    return took, got


def reader(r, d, cmd):
    n = next(CALLS)
    script = r.scratch / "t248-reader.sh"
    if not script.exists():
        script.write_bytes(READER.encode("utf-8"))
    src = r.scratch / ("t248-cmd-%d.txt" % n)
    src.write_bytes(cmd.encode("utf-8"))
    out = r.run([r.bash, script.as_posix(), r.package.as_posix(), src.as_posix()], cwd=d, allowed=None, timeout=LIMIT + 10)
    expect(out.returncode == 0, "the reader failed (rc %d): %s" % (out.returncode, out.stderr[-600:]))
    return out.stdout


def the_reader_is_bounded_on_any_input(r):
    """Review of UAK-248 (kit-r2): 1 MB of backslashes in a -m took over 50 s, a 2 GB one-line file never answered.
    Each row is a hostile text in a commit and in a pull request, read by the reader alone (the rest of the guard costs
    what it cost on main, and main itself takes over a minute on some of these: 1 MB of quotes or of $( ), under LIMIT
    seconds, with its verdict: the line of the other flag is still found."""
    d = r.scratch / "t248-bound"
    d.mkdir()
    half = MB // 2
    body = NL.join("line %d of a long message, with words to fill it up to sixty bytes" % k for k in range(16000))
    # (name, junk, the AI flag goes first: the junk never closes, so nothing after it is a flag)
    rows = [
        ("1 MB of backslashes", '"' + "\\" * MB + '"', False),
        ("1 MB of double quotes", '"' * MB, False),
        ("1 MB of single quotes", "'" * MB, False),
        ("1 MB of $(", "$(" * half, True),
        ('1 MB of "$( nested', '"' + '$("' * (MB // 3), True),
        ("1 MB of backslash escapes", "\\a" * half, False),
        ("1 MB of $'\\x41'", "$'" + "\\x41" * (MB // 4) + "'", False),
        ("1 MB of plain bytes", "a" * MB, False),
        ("60 000 lines", '"' + "x\n" * 60000 + '"', False),
        ("1 MB of no-break spaces in one line", '"' + "\u00a0" * half + '"', False),
        ("a trailer of 1 MB of words", '"Co-authored-by: ' + "a " * half + '"', False),
        ("an AI line padded with 1 MB of no-break spaces", None, False),
        ("a heredoc with a 512 KB delimiter", "-F - <<" + "E" * half + NL + "x" + NL + "E" * half, True),
        ("1 MB of control bytes \\001", '"' + "\x01" * MB + '"', False),
        # Quadratic in BSD awk only (a substr of the whole text per word, a substr per letter of a word): run 47410532544.
        ("1 MB of short words", "a " * half + "x", False),
        ("an option cluster of 1 MB", "x -" + "z" * MB, False),
        ("1 MB of $(x)", '"' + "$(x)" * (MB // 4) + '"', False),
        ("1 MB of 'a' pieces", "'a'" * (MB // 3), False),
    ]
    slowest = (0.0, "")
    for name, junk, first in rows:
        for kind, head, flag in (("commit", "git commit", "-m"), ("pull request", "gh pr create --title x", "--body")):
            line = AI if kind == "commit" else GENERATED
            if junk is None:
                cmd = '%s %s "fix" %s "%s"' % (head, flag, flag, line + "\u00a0" * half)
            elif first and junk.startswith("-F - "):
                cmd = '%s %s "%s" %s' % (head, flag, line, junk if kind == "commit" else junk.replace("-F - ", "--body-file - "))
            elif first:
                cmd = '%s %s "%s" %s %s' % (head, flag, line, flag, junk)
            else:
                cmd = '%s %s %s %s "%s"' % (head, flag, junk, flag, line)
            took, out = timed("%s in a %s" % (name, kind), lambda: reader(r, d, cmd))
            expect(line in out, "%s in a %s: the line is not found: %r" % (name, kind, out[-300:]))
            slowest = max(slowest, (took, name))
    # Texts with no flag to find: answered in time.
    nested = 'bash -c "' * 5000 + 'git commit -m "%s"' % AI + '"' * 5000
    other = [("5 000 nested bash -c", nested), ("5 000 nested bash -c, a pull request", nested.replace("git commit -m", "gh pr create -b")),
             ("10 000 -m", "git commit" + " -m a" * 10000 + ' -m "%s"' % AI), ("10 000 -b", "gh pr create" + " -b a" * 10000 + ' -b "%s"' % GENERATED),
             ("a 1 MB heredoc", "git commit -F - <<'EOF'" + NL + body + NL + AI + NL + "EOF"),
             ("a 1 MB heredoc, a pull request", "gh pr create --title x --body-file - <<'EOF'" + NL + body + NL + GENERATED + NL + "EOF"),
             ("a heredoc of 500 000 short lines", "git commit -F - <<'EOF'" + NL + "x" + NL * 2 * 250000 + AI + NL + "EOF"),
             ("a 1 MB $(cat <<'EOF')", 'git commit -m "$(cat <<\'EOF\'' + NL + body + NL + AI + NL + "EOF" + NL + ')"'),
             ("a file name of 1 MB of \\001", 'git commit -m "%s" -F "%s"' % (AI, "\x01" * MB)),
             ("a 1 MB heredoc written to the body file", "cat > b.md <<'EOF'" + NL + body + NL + GENERATED + NL + "EOF" + NL + "gh pr create --title x --body-file b.md")]
    for name, cmd in other:
        took, out = timed(name, lambda: reader(r, d, cmd))
        expect("nested" in name or AI in out or GENERATED in out, "%s: the line is not found: %r" % (name, out[-300:]))
        slowest = max(slowest, (took, name))
    # A command over 2 MiB is not read (the rest of the guard takes over 10 s on it already, past the hook's 5 s).
    took, out = timed("a 5 MB command", lambda: reader(r, d, 'git commit -m "%s" -m "%s"' % (AI, "a" * (5 * MB))))
    expect(out == "", "a 5 MB command is read: %r" % out[-300:])
    # The whole hook on the cheap ones (main answers these in about 0.1 s).
    for name, cmd in other[2:4]:
        took, (rc, err) = timed(name + " (hook)", lambda: hook(r, d, cmd, timeout=LIMIT + 10))
        expect(rc == BLOCK, "%s (hook): rc %d" % (name, rc))
    return "%d rows, the slowest %.2f s (%s)" % (2 * len(rows) + len(other), slowest[0], slowest[1])


COST_FUNCS = r"""
function CS_substr(s, m, n) { COSTX += length(s); return (n == "" ? substr(s, m) : substr(s, m, n)) }
function CS_length(s) { COSTX += length(s); return length(s) }
function CS_index(s, t) { COSTX += length(s); return index(s, t) }
"""
COST_READER = """set -u
LC_ALL=C; export LC_ALL
NL=$'\\n'; input=
. "$1"
TRAILERS_AWK="$(cat "$2")$TRAILERS_AWK"
eval "$(cat "$3")"
commit_text "$(cat "$4")"
"""


def costed(text):
    """substr, length and index of an awk program, each adding the length of the string it reads to COSTX."""
    return re.sub(r"(^|[^A-Za-z_])(substr|length|index)\(", r"\1CS_\2(", text)


def the_reader_reads_each_byte_a_bounded_number_of_times(r):
    """Run 47410532544: 1 MB of backslashes was read in under 1 s here (mawk) and not in 15 s on macOS. BSD awk keeps no
    string length: substr, length and index read their whole string, and a split on a regular expression measures the
    rest of the string again for each field. mawk and gawk keep the length, so time here cannot show it: the reader's
    awk is run with each substr, length and index counting the bytes of its string (what BSD awk reads), and doubling
    the text must about double that count, at most 1 000 bytes read per byte of text (the reader of round 2 read 262 000
    per byte of 512 KB of backslashes: 4 times as many for twice the text). No split of the reader takes a regular
    expression."""
    d = r.scratch / "t248-cost"
    d.mkdir()
    bin_ = r.package / ".uak" / "bin"
    guard = (bin_ / "guard").read_text(encoding="utf-8")
    fn = guard[guard.index("\ncommit_text() {") + 1:]
    fn = fn[:fn.index("\n}\n") + 3]
    progs = fn[fn.index("  cut='"):fn.index("  # A command over 2 MiB")]
    expect(not re.search(r"split\([^()]*,\s*/", progs), "a split on a regular expression in the reader: quadratic in BSD awk")
    fn = costed(fn).replace("if (!hits) for (C0 = 1; C0 <= NNEED", 'printf "%.0f\\n", COSTX > ENVIRON["T248_COST"]; if (!hits) for (C0 = 1; C0 <= NNEED')
    expect("T248_COST" in fn, "the reader's BEGIN changed: the cost line is not placed")
    trailers = costed((bin_ / "lib" / "trailers.sh").read_text(encoding="utf-8"))
    files = {}
    for name, text in (("trailers.sh", trailers), ("funcs.awk", COST_FUNCS), ("fn.sh", fn), ("reader.sh", COST_READER)):
        files[name] = d / name
        files[name].write_bytes(text.encode("utf-8"))
    out = d / "cost.txt"

    def cost(cmd):
        src = d / "cmd.txt"
        src.write_bytes(cmd.encode("utf-8"))
        out.write_bytes(b"")
        res = r.run([r.bash, files["reader.sh"].as_posix(), files["trailers.sh"].as_posix(), files["funcs.awk"].as_posix(),
                     files["fn.sh"].as_posix(), src.as_posix()], cwd=d, env={"T248_COST": out.as_posix()}, allowed=None, timeout=120)
        expect(res.returncode == 0, "the costed reader failed (rc %d): %s" % (res.returncode, res.stderr[-600:]))
        got = out.read_text().strip()
        expect(got.isdigit(), "no cost was written: %r %r" % (got, res.stderr[-600:]))
        return int(got)

    rows = [
        ("backslashes", lambda n: 'git commit -m "' + "\\" * n + '" -m "%s"' % AI),
        ("backslash escapes", lambda n: "git commit -m " + "\\a" * (n // 2) + ' -m "%s"' % AI),
        ("$'\\x41'", lambda n: "git commit -m $'" + "\\x41" * (n // 4) + "' -m \"%s\"" % AI),
        ("short words", lambda n: "git commit " + "a " * (n // 2) + '-m "%s"' % AI),
        ("heredoc lines", lambda n: "git commit -F - <<'EOF'" + NL + "x" + NL * (n // 2) + AI + NL + "EOF"),
        ("an option cluster", lambda n: "git commit -" + "z" * n + ' -m "%s"' % AI),
        ("$(x)", lambda n: 'git commit -m "' + "$(x)" * (n // 4) + '" -m "%s"' % AI),
        ("'a' pieces", lambda n: "git commit -m " + "'a'" * (n // 3) + ' -m "%s"' % AI),
        ("a delimiter of 'a' pieces", lambda n: "git commit -F - <<" + "'a'" * (n // 3) + NL + "x" + NL),
        ("$(", lambda n: 'git commit -m "%s" -m ' % AI + "$(" * (n // 2)),
    ]
    k = 128 * 1024
    worst = (0.0, "")
    for name, make in rows:
        small, big = cost(make(k)), cost(make(2 * k))
        expect(big <= 2.5 * small, "%s: %d bytes read for 128 KB, %d for 256 KB: grows faster than the text" % (name, small, big))
        expect(big <= 1000 * 2 * k, "%s: %d bytes read for 256 KB of text" % (name, big))
        worst = max(worst, (big / (2.0 * k), name))
    return "%d rows, at most %.0f bytes read per byte (%s)" % (len(rows), worst[0], worst[1])


def a_message_file_is_read_up_to_its_cap(r):
    """A -F or --body-file file is read through head -c: up to 1 MiB whole; over that its first and its last 512 KiB (a
    trailer ends a message), never the middle; a FIFO or a device is never opened, at most 4 files a command."""
    d = repo(r, "t248-files")
    tail = (NL + AI + NL).encode("utf-8")
    (d / "one-line-20mb.txt").write_bytes(b"a" * (20 * MB))
    (d / "one-line-20mb-ai.txt").write_bytes(b"a" * (20 * MB) + tail)
    with open(d / "middle.txt", "wb") as f:
        f.write(b"x\n" * (768 * 1024) + tail[1:] + b"y\n" * (768 * 1024))
    (d / "head.txt").write_bytes(("fix" + NL + NL + AI + NL).encode("utf-8") + b"y" * (3 * MB))
    (d / "exactly-1mib.txt").write_bytes(b"z" * (MB - len(tail)) + tail)
    rows = [("one-line-20mb.txt", ALLOW, None), ("one-line-20mb-ai.txt", BLOCK, " (its last 512 KiB), line 1:"),
            ("middle.txt", ALLOW, None), ("head.txt", BLOCK, ", line 3:"), ("exactly-1mib.txt", BLOCK, ", line 2:")]
    skipped = []
    if WINDOWS:
        skipped.append("the 2 GB sparse files (NTFS would allocate them) and the FIFO")
    else:
        # Sparse: 2 GB that cost no disk. One with nothing, one with the line after the hole.
        for name, extra in (("sparse-2gb.bin", b""), ("sparse-2gb-ai.bin", tail)):
            with open(d / name, "wb") as f:
                f.truncate(2 << 30)
                f.seek(2 << 30)
                f.write(extra)
        rows += [("sparse-2gb.bin", ALLOW, None), ("sparse-2gb-ai.bin", BLOCK, " (its last 512 KiB), line 1:")]
        os.mkfifo(str(d / "fifo"))
        rows.append(("fifo", ALLOW, None))
    for name, want, where in rows:
        for cmd in ("git commit -F %s" % name, "gh pr create --title x --body-file %s" % name):
            took, (rc, err) = timed(cmd, lambda: hook(r, d, cmd, cwd=str(d), timeout=LIMIT + 10))
            text = err.decode("utf-8", "replace")
            expect(rc == want, "%r: expected rc %d, got %d (%s)" % (cmd, want, rc, text[-300:]))
            expect(where is None or (name + where) in text, "%r: the refusal does not say %r:\n%s" % (cmd, where, text))
    # At most 4 files a command: six files with the line, four named.
    for k in range(6):
        (d / ("f%d.txt" % k)).write_bytes(("fix" + NL + NL + CURSOR + NL).encode("utf-8"))
    rc, err = hook(r, d, "git commit" + "".join(" -F f%d.txt" % k for k in range(6)), cwd=str(d))
    named = sorted(k for k in range(6) if ("-F f%d.txt" % k).encode() in err)
    expect(rc == BLOCK and named == [0, 1, 2, 3], "six files: expected the first four named, got %r (rc %d)" % (named, rc))
    return "%d files%s" % (len(rows), ("; skipped on Windows: " + skipped[0]) if skipped else "")


def a_file_after_cd_or_from_a_heredoc_is_read(r):
    """A relative file after a literal `cd DIR &&` is DIR's (from the payload's cwd); a file that a `cat > FILE <<'EOF'`
    or `tee FILE <<'EOF'` of the same command writes is judged by that heredoc (it does not exist yet when the hook runs).
    Any other change of directory leaves a relative file unread."""
    d = repo(r, "t248-cd")
    (d / "x").mkdir()
    (d / "x" / "m.txt").write_bytes(("fix" + NL + NL + AI + NL).encode("utf-8"))
    (d / "m.txt").write_bytes(("fix" + NL).encode("utf-8"))
    # A folder with a space and accents (CI's temp folder has both on purpose): the word as the shell reads it.
    sp = d / "x y" / "José Pérez"
    sp.mkdir(parents=True)
    (sp / "m.txt").write_bytes(("fix" + NL + NL + AI + NL).encode("utf-8"))
    ab, ax = sp.as_posix(), (d / "x").as_posix()
    for cmd, line in (("cd x && git commit -F m.txt", AI), ("cd x && git add . && gh pr create --title t --body-file m.txt", AI),
                      ("git status; cd x && git commit -F m.txt", AI), ('cd "%s" && git commit -F m.txt' % ax, AI),
                      ('cd "x y/José Pérez" && git commit -F m.txt', AI), ("cd 'x y/José Pérez' && git commit -F m.txt", AI),
                      ("cd x\\ y/José\\ Pérez && git commit -F m.txt", AI), ('cd "%s" && git commit -F m.txt' % ab, AI),
                      ("cd '%s' && gh pr create --title t --body-file m.txt" % ab, AI),
                      ("cd %s && git commit -F m.txt" % ab.replace(" ", "\\ "), AI),
                      # At most 8 literal cd are followed (each keeps its path: a chain of them grew as the square).
                      ("cd x" + " && cd ." * 7 + " && git commit -F m.txt", AI),
                      ("cd x && bash -c 'git commit -F m.txt'", AI),
                      ("cat > b.md <<'EOF'" + NL + "## Summary" + NL + GENERATED + NL + "EOF" + NL + "gh pr create --title x --body-file b.md", GENERATED),
                      ("cat <<'EOF' > b.md && git commit -F b.md" + NL + "fix" + NL + NL + SESSION + NL + "EOF", SESSION),
                      ("tee m2.txt >/dev/null <<'EOF'" + NL + "fix" + NL + NL + CURSOR + NL + "EOF" + NL + "git commit -F m2.txt", CURSOR),
                      ("cd x && cat > n.md <<'EOF' && git commit -F n.md" + NL + AI + NL + "EOF", AI)):
        refused_naming(r, d, cmd, line, cwd=str(d))
    # A harness that sends non-ASCII text as \u escapes: the same folder.
    refused_naming(r, d, 'cd "%s" && git commit -F m.txt' % ab, AI, cwd=str(d), ascii_only=True)
    expect_all(r, d, [
        # The directory is not certain: the file is not read (the commit-msg hook still is).
        ("cd x; git commit -F m.txt", ALLOW), ("cd x || true && git commit -F m.txt", ALLOW), ("(cd x && git commit -F m.txt)", ALLOW),
        ("cd $D && git commit -F m.txt", ALLOW), ("cd x && echo" + NL + "git commit -F m.txt", ALLOW), ("cd x && cd .. && git commit -F m.txt", ALLOW), ("pushd x && git commit -F m.txt", ALLOW),
        # Unquoted, a space makes two words: no `cd DIR` (bash 5 refuses it, bash 3.2 goes to the first word only), so
        # the relative file is not read. x/m.txt holds the line, so a reader that took the first word would refuse.
        ("cd x y/José Pérez && git commit -F m.txt", ALLOW), ("cd x Pérez && git commit -F m.txt", ALLOW),
        ("cd %s && git commit -F m.txt" % ab, ALLOW),
        ("cd x" + " && cd ." * 8 + " && git commit -F m.txt", ALLOW),
        # The heredoc written is the text read, not the file on disk; a heredoc written elsewhere is not this file.
        ("cat > x/m.txt <<'EOF'" + NL + "fix" + NL + "EOF" + NL + "git commit -F x/m.txt", ALLOW),
        ("cat > other.md <<'EOF'" + NL + AI + NL + "EOF" + NL + "git commit -F m.txt", ALLOW),
    ], cwd=str(d))
    return "cd and heredoc files"

TESTS = [a_commit_message_with_an_ai_line_is_refused, a_heredoc_commit_message_is_read, a_pr_body_with_generated_with_is_refused,
         reading_the_log_for_the_line_passes, a_human_coauthor_commit_passes, the_reader_is_bounded_on_any_input,
         the_reader_reads_each_byte_a_bounded_number_of_times,
         a_message_file_is_read_up_to_its_cap, a_file_after_cd_or_from_a_heredoc_is_read]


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
