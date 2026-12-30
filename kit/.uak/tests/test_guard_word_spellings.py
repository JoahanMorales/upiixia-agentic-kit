#!/usr/bin/env python3
"""UAK-410: three spellings of a git command that the shell reads and the guard did not. Why (follow-ups 107 and 111, played
again on 2026-12-29 on main 78c3b8daf): `git.exe reset --hard` (Git for Windows' own name for git; also with a path, in
capitals), `git -C 'a b' branch -D x` (a blank inside a quoted value of git's own options, so the rule took its second
half for the subcommand) and `git re\\<newline>set --hard` (the shell joins the two lines into reset; norm_cmd made the
pair a blank) were all let through.

Every row goes through `guard bash claude` with a JSON payload on stdin (test_guard_command_words' own runner), as a
short command (builtins on bash 4 and later) and with UAK_TEST_SHORT=0 (one awk, the path of bash 3.2 and of a long
command; on Windows only the short one, see ROW_PATHS there). What mentions the words passes as before, and what main
refuses with a continuation next to a word stays refused."""
import argparse
import json
import re
import subprocess
import tempfile
import time
from pathlib import Path

import test_guard_command_words as W
from test_guard_command_words import B, BRANCH, CLEAN, FORCE, GIT, HARD, NL, NOVERIFY, PUSH, REMOVE, RESET, WT
from test_hack import Failure, Runner, expect, resolve_binary

EXE = GIT + ".exe"
RH = " " + RESET + " " + HARD
BD = " " + BRANCH + " -D feat/x"
J = B + NL


def cut(word, *at):
    """The word with a backslash and a line end before its letters number at (the shell reads the same word)."""
    parts, last = [], 0
    for i in at + (len(word),):
        parts.append(word[last:i])
        last = i
    return J.join(parts)


def git_exe_is_git(r):
    d = W.repo(r, "t410-exe")
    rows = [
        (EXE + RH, "block:reset"),
        (EXE.upper() + RH, "block:reset"),
        ("/usr/bin/" + EXE + RH, "block:reset"),
        ("Git.Exe" + BD, "block:branch"),
        (EXE + " " + CLEAN + " -fd", "block:clean"),
        (EXE + " " + WT + " " + REMOVE + " " + FORCE + " ../wt", "block:worktree"),
        (EXE + " " + PUSH + " origin main", "block:base"),
        (EXE + " " + PUSH + " origin $B", "ask"),
        ("/x/" + EXE.upper() + " " + PUSH + " origin '$B'", "ask"),
        # As the shell reads the word, and where git for Windows is.
        (GIT + '"".exe' + RH, "block:reset"),
        (GIT + B + ".exe" + RH, "block:reset"),
        ('"/c/Program Files/Git/cmd/' + EXE + '"' + RH, "block:reset"),
        ("'C:" + B + "Program Files" + B + "Git" + B + "cmd" + B + EXE + "'" + RH, "block:reset"),
        ('"C:' + B + "Program Files" + B + "Git" + B + "cmd" + B + EXE + '"' + RH, "block:reset"),
        # After what may stand before a command, and in a text that is run.
        ("cd x && " + EXE + RH, "block:reset"),
        ("A=1 env -u B " + EXE + RH, "block:reset"),
        ("timeout -k 5 10 " + EXE + RH, "block:reset"),
        ("if true; then " + EXE + RH + "; fi", "block:reset"),
        ("xargs -n 1 " + EXE + " " + BRANCH + " -D", "block:branch"),
        ("find . -name x -exec " + EXE + RH + " " + B + ";", "block:reset"),
        ('bash -c "' + EXE + RH + '"', "block:reset"),
        ("bash -c 'cd x && " + EXE + BD + "'", "block:branch"),
        ("ssh -p 22 host " + EXE + RH, "block:reset"),
        (W.ansi(GIT, "hex")[:-1] + ".exe'" + RH, "block:reset"),
        ("cmd.exe /c " + EXE + RH, "block:reset"),
        # Asked on main for the second git: the rule reads from the first one and gives up when its subcommand is not
        # push, so git.exe is git to it only before push.
        (EXE + " submodule foreach " + GIT + " " + PUSH + " origin $B", "ask"),
        (EXE + " bisect run " + GIT + " " + PUSH + " origin $B", "ask"),
        ("/c/Git/" + EXE.upper() + " submodule foreach " + GIT + " " + PUSH + " origin $B", "ask"),
        (EXE + " commit -m x " + GIT + " " + PUSH + " origin $B", "ask"),
        ("env " + EXE + " " + GIT + " " + PUSH + " origin $B", "ask"),
        (EXE + " -C " + PUSH + " submodule foreach " + GIT + " " + PUSH + " origin $B", "ask"),
        ("env " + EXE + " -C x --no-pager " + PUSH + " origin $B", "ask"),
        (EXE + " submodule foreach " + GIT + RH, "block:reset"),
        # What passes: git.exe as a word of another command, in a message, and the commands of every day.
        ("echo " + EXE, "allow"),
        ("echo " + EXE + RH, "allow"),
        ("xargs -n 1 echo " + EXE + RH, "allow"),
        ("which " + EXE + " && ls", "allow"),
        (GIT + " commit -m '" + EXE + RH + "'", "allow"),
        (GIT + ' commit -m "docs: ' + EXE + RH + ' is refused"', "allow"),
        ("rg '" + EXE + RH + "' docs", "allow"),
        ("my" + EXE + RH, "allow"),
        (EXE + "x" + RH, "allow"),
        (EXE + " status --short", "allow"),
        (EXE + " " + PUSH + " origin feat/x", "allow"),
        (EXE + " " + BRANCH + " -d feat/x", "allow"),
    ]
    return "%d answers" % W.each_path(r, d, rows)


def a_quoted_folder_after_C_keeps_the_rule(r):
    d = W.repo(r, "t410-folder")
    rows = [(GIT + " " + opt + BD, "block:branch") for opt in (
        "-C 'a b'", '-C "a b"', "--git-dir='a b'", '--git-dir="a b"', "--git-dir 'a b'", "--work-tree='a b'",
        "'--git-dir=a b'", '-C "$HOME/a b"', "-C a" + B + " b", "-C /x/'a b'/c", "-C $'a b'", "-c user.name='A B'",
        "-c 'user.name=A B'", "--no-pager -C 'a b'", "-C 'a b' --no-pager -c x=y")]
    rows += [
        (GIT + " -C 'a b' " + BRANCH + " -d -f x", "block:branch"),
        (GIT + " -C 'a b' " + BRANCH + " x '-D'", "block:branch"),
        ("/usr/bin/" + EXE + " -C 'a b'" + BD, "block:branch"),
        ("bash -c \"" + GIT + " -C 'a b'" + BD + '"', "block:branch"),
        ("bash -c '" + GIT + ' -C "a b"' + BD + "'", "block:branch"),
        ('bash -c "' + GIT + " -C " + B + '"a b' + B + '"' + BD + '"', "block:branch"),
        (GIT + " -C 'a b'" + RH, "block:reset"),
        (GIT + " -C 'a b' " + PUSH + " " + FORCE, "block:force"),
        # Refused on main for the words in the value, and still.
        (GIT + " -C '" + RESET + " " + HARD + "' status", "block:reset"),
        # What passes.
        (GIT + " -C 'a b' " + BRANCH + " -a", "allow"),
        (GIT + " -C 'a b' " + BRANCH + " -d feat/x", "allow"),
        (GIT + " -C 'a b' " + BRANCH + " feat/D", "allow"),
        (GIT + " -C 'a b' log " + BRANCH + " -D", "allow"),
        (GIT + " -C 'a b' status", "allow"),
        (GIT + " commit -m \"" + GIT + " -C 'a b'" + BD + '"', "allow"),
        (GIT + " clone --branch X 'my app-DATA.git'", "allow"),
    ]
    return "%d answers" % W.each_path(r, d, rows)


def a_backslash_newline_joins_a_word(r):
    d = W.repo(r, "t410-newline")
    G = GIT + " "
    rows = [
        (G + cut(RESET, 2) + " " + HARD, "block:reset"),
        (G + cut(RESET, 1, 2, 3, 4) + " " + HARD, "block:reset"),
        (G + cut(RESET, 2) + J + " " + HARD, "block:reset"),
        (G + RESET + " " + cut(HARD, 4), "block:reset"),
        (G + RESET + " " + cut(HARD, 1), "block:reset"),
        (cut(GIT, 2) + RH, "block:reset"),
        (cut(GIT, 1) + " " + cut(RESET, 3) + " " + cut(HARD, 5), "block:reset"),
        ("/usr/bin/" + cut(GIT, 2) + ".exe" + RH, "block:reset"),
        (cut(EXE, 5) + RH, "block:reset"),
        (G + cut(BRANCH, 3) + " -D feat/x", "block:branch"),
        (G + BRANCH + " " + cut("-D", 1) + " feat/x", "block:branch"),
        (G + cut(PUSH, 2) + " " + FORCE, "block:force"),
        (G + PUSH + " " + cut(FORCE, 4), "block:force"),
        (G + PUSH + " " + cut(FORCE + "-with-lease", 12), "block:force"),
        (G + PUSH + " " + cut(FORCE + "-with-lease", 4) + "=x", "block:force"),
        (G + PUSH + " " + cut("--del" + "ete", 4) + " origin x", "block:delete"),
        (G + PUSH + " origin " + cut("main", 2), "block:base"),
        (G + PUSH + " origin HEAD:" + cut("claims", 3), "block:claims"),
        (G + cut(CLEAN, 2) + " -fd", "block:clean"),
        (G + CLEAN + " " + cut("-fd", 1), "block:clean"),
        (G + cut(WT, 4) + " " + cut(REMOVE, 2) + " " + FORCE + " ../wt", "block:worktree"),
        (G + "commit " + cut(NOVERIFY, 4) + " -m x", "block:verify"),
        (G + "commit " + cut("-n", 1) + " -m x", "block:verify"),
        ('bash -c "' + G + cut(RESET, 2) + " " + HARD + '"', "block:reset"),
        # A continuation between words is a blank, as before: what main refuses stays refused, the rest passes.
        (G + RESET + " " + J + HARD, "block:reset"),
        (G + PUSH + J + "  " + FORCE, "block:force"),
        (G + PUSH + J + FORCE, "block:force"),
        (G + RESET + " " + HARD + J + "x", "block:reset"),
        (GIT + J + RESET + " " + HARD, "block:reset"),
        (G + CLEAN + " " + cut(FORCE + "-with-lease", 5), "block:clean"),
        (G + CLEAN + " " + cut(FORCE, 4) + "=x", "block:clean"),
        (G + CLEAN + " a/long/path/of/forty/characters/or/some/more " + cut(FORCE + "-with-lease", 4), "block:clean"),
        (G + CLEAN + " " + "a" * 150 + " commit " + "b" * 60 + " " + cut(FORCE + "-with-lease", 4), "block:clean"),
        (PUSH + " " + G + CLEAN + " " + cut(FORCE + "-with-lease", 4), "block:clean"),
        (G + "commit " + cut(FORCE + "-if-includes", 10) + " -m x", "block:verify"),
        (G + PUSH + " " + cut(HARD, 1), "block:delete"),
        ("echo " + cut(EXE, 3) + RH, "block:reset"),
        ("pu" + J + "sh -c '" + G + RESET + " " + HARD + "'", "block:reset"),
        # After = < > the second half may be a command of its own (set, which writes every variable): still refused.
        ("A=" + cut(RESET, 2), "block:?"),
        ("> " + cut(RESET, 2), "block:?"),
        (G + "$" + cut(RESET, 2) + " " + HARD, "allow"),
        (G + "status " + J + "--short", "allow"),
        (G + "add a.txt " + J + "  b.txt", "allow"),
        (G + PUSH + " " + J + "origin feat/x", "allow"),
        (G + PUSH + " origin feature/" + cut("main", 2), "allow"),
        # A second line of a script, and what ends the flag: a quote, a tab, a separator.
        ("ls" + NL + cut(GIT, 2) + RH, "block:reset"),
        ("(cd x && " + G + PUSH + " " + cut("-f", 1) + ")", "block:force"),
        ("bash -c '" + G + PUSH + " " + cut("-f", 1) + "'", "block:force"),
        (G + PUSH + "\t" + cut("-f", 1), "block:force"),
        (G + PUSH + " " + cut("-f", 1) + "\torigin x", "block:force"),
        (G + BRANCH + " " + cut("-fd", 2) + " feat/x", "block:branch"),
        (G + PUSH + " origin feat/a-branch-with-a-name-of-more-than-forty-characters " + cut("-f", 1), "block:force"),
        ("gh pr --repo o/r " + cut("merge", 3) + " 3", "block:base"),
        ("echo ma" + J + "ke re" + J + "sults", "allow"),
        ("printf 'a" + B + B + "nb" + B + B + "n'", "allow"),
    ]
    return "%d answers" % W.each_path(r, d, rows)


def norm(r, cmds, short):
    """What norm_cmd of the package makes of each command (its text as check_bash has it), all in one bash."""
    src = (r.package / ".uak" / "bin" / "guard").read_text(encoding="utf-8")
    code = re.search(r"(?ms)^norm_cmd\(\) \{[^\n]*\n.*?^\}\n", src).group(0)
    script, data, out = (r.scratch / ("t410-norm." + x) for x in ("sh", "in", "out"))
    script.write_bytes(("NL=$'\\n'; gb_look() { :; }; SHORT=%d\n%s"
                        "while IFS= read -r -d '' x; do norm_cmd \"$x\"; printf '%%s\\0' \"$cmd\"; done < \"$1\" > \"$2\"\n"
                        % (short, code)).encode("utf-8"))
    data.write_bytes("".join(c + "\0" for c in cmds).encode("utf-8"))
    r.run([r.bash, script.as_posix(), data.as_posix(), out.as_posix()], cwd=r.scratch, timeout=120)
    got = out.read_bytes().decode("utf-8").split("\0")[:-1]
    expect(len(got) == len(cmds), "norm_cmd ended after %d of %d commands" % (len(got), len(cmds)))
    return got


def a_join_never_hides_what_the_blank_showed(r):
    """Main reads every continuation as a blank. So a command cut anywhere, with anything after the cut, is never answered
    weaker than the same command with a blank there (review 1: pkill -f\\<newline>x node and git push -f\\<newline>x:y were
    refused on main and passed). Every cut of these commands; the guard is asked about those that norm_cmd joins."""
    d = W.repo(r, "t410-floor")
    G = GIT + " "
    commands = [
        "pkill -f node", "cd web && pkill\t-9 -xf 'node server'",
        G + BRANCH + " -D x", G + BRANCH + " -d " + FORCE + " x", G + PUSH + " -f x", G + PUSH + " -d x",
        G + PUSH + " " + FORCE + "-with-lease", G + PUSH + " --delete x", G + PUSH + " --mirror", G + PUSH + " --prune x",
        G + PUSH + " origin a/" + NOVERIFY + " x", G + PUSH + "; " + G + CLEAN + " " + FORCE + "-with-lease",
        G + CLEAN + " -fd", G + "commit -n -m x", G + "commit " + NOVERIFY + " -m x",
        G + WT + " " + REMOVE + " -f ../w", G + RESET + " " + HARD, "rm -rf ../x", "ssh h merge .env", "gh pr merge 3",
        PUSH + " -x -c '" + G + PUSH + " -f'", "A=" + RESET, "> \"" + RESET + '"',
        cut(GIT, 2) + " " + PUSH + " '-q' x", G + PUSH + " -o main$B", G + PUSH + " -q" + B + '"',
        "gh pr " + FORCE + "-with-lease=$B", G + "-C rm config core.hooksPath -r", "rm " + "pkill -f x"]
    rows, near = {}, set()
    for c in commands:
        for i in range(1, len(c) + 1):
            for more in ("", "/", "=", ":", "x", "n/y", "x=1", '"/y"', "$B") if c[i - 1] != " " else ("",):
                rows[c[:i] + J + more + c[i:]] = c[:i] + " " + more + c[i:]
                if more in ("", "x"):
                    near.add(c[:i] + J + more + c[i:])
    cuts = list(rows)
    text = [json.dumps(c, ensure_ascii=False)[1:-1].replace(B + '"', '"').replace(B + B, B).replace(B + "t", "\002")
            for c in cuts + list(rows.values())]
    read = norm(r, text, 1024)
    joined = [c for i, c in enumerate(cuts) if read[i] != read[len(cuts) + i]]
    if len(W.ROW_PATHS) > 1:   # an awk each: the joined, those with nothing or a letter added, a fifth of the rest
        some = [i for i, c in enumerate(cuts) if i % 5 == 0 or c in near or c in joined]
        for i, y in zip(some, norm(r, [text[i] for i in some], 0)):
            expect(read[i] == y, "%r: the builtins read %r, the awk %r" % (cuts[i], read[i], y))
    rank = {"allow": 0, "ask": 1, "block": 2}
    expect(len(joined) > 100, "norm_cmd joins only %d of these commands" % len(joined))
    asked = 0
    for c in joined[::8 if W.WINDOWS else 1]:   # (0.7 s for each guard call there; the builtins are the same)
        got = W.answer(*W.guard(r, d, c))
        if got.startswith("block"):
            continue
        blank = W.answer(*W.guard(r, d, rows[c]))
        asked += 1
        expect(rank[got.split(":")[0]] >= rank[blank.split(":")[0]], "%r: %s, and %s with a blank" % (c, got, blank))
    return "%d commands, %d joined, %d asked with a blank too" % (len(cuts), len(joined), asked)


def a_long_command_is_read_the_same_way(r):
    """Past SHORT the awk of norm_cmd and of shell_words reads a real long text: the same words are found after it."""
    d = W.repo(r, "t410-long")
    pad = NL.join("echo line %d of a script " % i + J + "  --more 'x y'" for i in range(60)) + NL
    rows = [(pad + c, want) for c, want in (
        (EXE + RH, "block:reset"), (GIT + " -C 'a b'" + BD, "block:branch"),
        (GIT + " " + cut(RESET, 2) + " " + HARD, "block:reset"), (EXE + " status", "allow"))]
    for c, want in rows:
        expect(len(c) > 1024, "the text is short: %d" % len(c))
        got = W.answer(*W.guard(r, d, c))
        expect(got == want, "...%r: expected %s, got %s" % (c[-60:], want, got))
    return "%d answers" % len(rows)


def the_pieces_read_for_the_branch_rule_are_counted(r):
    """In a line of git -c and a quoted value, over and over, each git reads on over the values after it: 4 KB took 3.7 s
    with the awk of busybox, of the guard's 4. So at most 1,500 pieces are read, and past them the answer is main's."""
    d = W.repo(r, "t410-many")
    c = GIT + ' -c "' + B + '"a' + B + '"'
    rows = [(c * 10 + " " + GIT + " -C 'a b'" + BD, "block:branch"), (c * 70 + " " + GIT + " -C 'a b'" + BD, "allow"),
            (c * 70 + " " + GIT + " -C 'a b c'" + BD, "block:branch")]
    return "%d answers" % W.each_path(r, d, rows)


def long_lines_of_these_shapes_end_in_time(r):
    """The first version of UAK-410 matched these with one pattern each, and mawk (Ubuntu's awk) never came to an end on
    the first two: two awks ran on for an hour after their guard was gone (2026-12-29). Read word by word they take no
    longer than on main. A slow runner once: only a second time over the limit counts (as test_guard_command_words)."""
    d = W.repo(r, "t410-long-lines")
    slowest = 0
    for piece, end in ((GIT + " -C 'a b' ", ""), (GIT + ' -c "' + B + '"a' + B + '"', " " + BRANCH + " -D "),
                       ("find -exec ", EXE)):
        c = piece * (30000 // len(piece)) + end
        for _ in (1, 2):
            t = time.monotonic()
            got = W.answer(*W.guard(r, d, c, path="awk", prefix="ulimit -t 20; "))
            took = time.monotonic() - t
            if took < 5:
                break
        expect(got in ("allow", "block:branch") and took < 5, "30 KB of %r: %s in %.1f s" % (piece, got, took))
        slowest = max(slowest, took)
    return "3 lines of 30 KB, the slowest %.1f s" % slowest


TESTS = [git_exe_is_git, a_quoted_folder_after_C_keeps_the_rule, a_backslash_newline_joins_a_word,
         a_join_never_hides_what_the_blank_showed, a_long_command_is_read_the_same_way,
         the_pieces_read_for_the_branch_rule_are_counted, long_lines_of_these_shapes_end_in_time]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case")
    args = parser.parse_args()
    ok_all = True
    with tempfile.TemporaryDirectory(prefix="uak-guard-spellings-") as tmp:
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
    print("GUARD_WORD_SPELLINGS_RESULT %s (%d guard calls; not run on this system: %d answers of the awk path)" % (
        "PASS" if ok_all else "FAIL", W.COUNT[0], W.NOT_RUN[0]))
    return 0 if ok_all else 1


if __name__ == "__main__":
    raise SystemExit(main())
