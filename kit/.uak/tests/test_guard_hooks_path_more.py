#!/usr/bin/env python3
"""UAK-413: the other ways to turn the kit's git hooks off are refused, and a read is not. Why (follow-up 120, played on
2026-12-15 on main 0349420e1 through `guard check`): these passed, though each runs git without the kit's hooks or runs
a text git was given: `env -S git\\ config\\ core.hooksPath\\ x`, `$(which git) -c core.hooksPath=x commit`,
`git${IFS}config core.hooksPath x`, `git difftool --extcmd=sh HEAD`, `git filter-branch --msg-filter cat HEAD` and
`GIT_DIR=/tmp/x git commit`; and `git config core.hooksPath | xargs echo`, a read, was refused.

After: hooks_path_off reads the words of env -S with their escaped blanks, a program word made by a substitution or a
backtick (the words after it are git's when the command names the key), IFS as a blank, difftool's --extcmd and -x when
it runs a shell or an interpreter, or when the command names the key, every filter of filter-branch that runs a text but --tree-filter (main's tests let it pass),
and another repository (GIT_DIR, GIT_COMMON_DIR, --git-dir) for the commands that run the kit's hooks. The whole
command `git config [--get] core.hooksPath` piped into cat, head, tail, wc -l or xargs of echo, ls, basename passes. Two refusals of main stay (decided 2026-12-24, pinned in
test_guard_hooks_path): `git config --global --edit` and a per-command -c of the kit's own folders.

The rows go through test_guard_hooks_path's own helpers: a JSON payload, both paths of the guard, no command run. The
key is built from pieces there."""
import argparse
import subprocess
import tempfile
import time
from pathlib import Path

import test_guard_hooks_path as base
from test_guard_hooks_path import KEY, NL, OFF, each_path, refused, repo
from test_hack import Failure, Runner, expect, resolve_binary

SET = KEY + " " + OFF
ONE = KEY + "=" + OFF


def env_split_and_substituted_programs_are_refused(r):
    d = repo(r, "t413-programs")
    cmds = [
        "env -S git\\ config\\ core.hooksPath\\ x",
        "env -Sgit\\ config\\ core.hooksPath\\ x",
        "env -i --split-string=git\\ -c\\ " + ONE + "\\ commit",
        "env --split-string git\\ config\\ --unset\\ " + KEY,
        "$(which git) -c core.hooksPath=x commit -m a",
        "\"$(which git)\" -c " + ONE + " commit -m a",
        "`which git` -c " + ONE + " commit -m a",
        "$(command -v git) config " + SET,
        "`command -v git` config " + SET,
        "sudoless=1 nice $(which git) --config-env=" + KEY + "=HP commit -m a",
        "$(cd /; which git) -C ../wt -c " + ONE + " commit -m a",
        "$(which git) clone -c " + ONE + " . ../c",
        "bash -c '$(which git) -c " + ONE + " commit -m a'",
        "git${IFS}config core.hooksPath x",
        "git${IFS}config${IFS}" + KEY + "${IFS}" + OFF,
        "git$IFS-c$IFS" + ONE + " commit -m a",
        "git${IFS:0:1}config " + SET,
        "git config core.hooks$(echo P)ath x",
        "git -c core.hooks$(echo P)ath=x commit -m a",   # refused on main too
    ]
    rows = refused(cmds) + [(c, "allow") for c in [
        "env -S git\\ status",
        "env -S git\\ config\\ --get\\ " + KEY,
        "$(which git) commit -m a",
        "$(which git) config " + KEY,
        "$(which python3) -c \"$CODE\"",
        "`which git` -c user.name=x commit -m a",
        "git${IFS}status",
        "echo $(date) -c " + ONE,
        "x=$(date); grep -c " + ONE + " f",
        "IFS=, read -r a b <<< x; git config --get " + KEY,
    ]]
    return "%d answers" % (each_path(r, d, rows) + each_path(r, d, rows[:3], harness=None))


def filter_branch_difftool_and_git_dir_are_refused(r):
    d = repo(r, "t413-git")
    cmds = [
        "git filter-branch --msg-filter cat HEAD",
        "git filter-branch --env-filter x HEAD",
        "git filter-branch -f --index-filter 'git rm --cached -q f' HEAD",
        "git -C ../wt filter-branch --tree-filter 'git config " + SET + "' HEAD",
        "git filter-branch --parent-filter x --commit-filter y HEAD",
        "git filter-branch --tag-name-filter cat -- --all",
        "git filter-branch --setup x HEAD",
        "git difftool --extcmd=sh HEAD",
        "git difftool --extcmd sh HEAD",
        "git difftool -x sh HEAD",
        "git difftool -y -x/bin/bash HEAD",
        "git difftool --extcmd=python3 HEAD",
        "git difftool --ext='$X' HEAD",
        "git difftool --extcmd='git config " + SET + "' HEAD",
        "GIT_DIR=/tmp/x git commit -m a",
        "GIT_DIR=/tmp/x/.git git commit -m a",
        "GIT_DIR=/tmp/x GIT_WORK_TREE=. git push origin feat/x",
        "env GIT_DIR=/tmp/x git commit -m a",
        "export GIT_DIR=/tmp/x; git commit -m a",
        "export GIT_DIR=/tmp/x && git add f && git commit -m a",
        "GIT_COMMON_DIR=/tmp/x git commit -m a",
        "git --git-dir=/tmp/x commit -m a",
        "git --git-dir=/tmp/x/.git --work-tree=. commit -m a",
        "git --git-dir /tmp/x/.git commit -m a",
        "git --git-dir=$G commit -m a",
        "git --git-dir=/tmp/x push origin feat/x",
        "git --work-tree . --git-dir /tmp/x -c user.name=x merge feat/x",
        "bash -c 'GIT_DIR=/tmp/x git commit -m a'",
        "GIT_DIR=$PWD/x/.git git commit -m a",
        "PWD=/tmp/x; GIT_DIR=$PWD/.git git commit -m a",
        "GIT_DIR=$PWD/.git git -c " + ONE + " commit -m a",
        "GIT_DIR=.git git config " + SET,
        "git --git-dir=.git -c " + ONE + " commit -m a",
    ]
    rows = refused(cmds) + [(c, "allow") for c in [
        "git filter-branch --subdirectory-filter kit HEAD",
        "git help filter-branch",
        "git filter-branch --tree-filter 'rm f' HEAD",   # as test_guard_wizard_files asks
        "git --git-dir=$G push origin feat/x",   # as test_guard_substitution asks
        "git commit -m 'docs: filter-branch --msg-filter cat is refused'",
        "git log --grep filter-branch --oneline",
        "git difftool HEAD",
        "git difftool -t meld HEAD",
        "git difftool --extcmd=meld HEAD",
        "git difftool --extcmd 'diff -u' HEAD",
        "GIT_DIR=/tmp/x git log --oneline",
        "GIT_DIR=/tmp/x git status && git commit -m a",
        "GIT_DIR=.git git commit -m a",
        "GIT_DIR=$PWD/.git git commit -m a",   # this repository, as on main (review of 2026-12-24)
        "GIT_DIR=\"${PWD}/.git\" GIT_WORK_TREE=. git commit -m a",
        "export GIT_DIR=$PWD/.git; git commit -m a",
        "git --git-dir=$PWD/.git --work-tree=. commit -m a",
        "git --git-dir .git commit -m a",
        "git --git-dir=.git --work-tree . commit -m a",
        "git --git-dir=/tmp/x/.git log --oneline",
        "git --git-dir=/tmp/x/.git status; git commit -m a",
        "git commit -m 'GIT_DIR=/tmp/x'",
        "grep -n GIT_DIR=/tmp/x f && git commit -m a",
        "echo --git-dir=/tmp/x; git push origin feat/x",
    ]]
    return "%d answers" % (each_path(r, d, rows) + each_path(r, d, rows[:2], harness=None))


def a_piped_read_passes(r):
    d = repo(r, "t413-read")
    rows = [(c, "allow") for c in [
        "git config core.hooksPath | xargs echo",
        "git config --get core.hooksPath | xargs -r ls",
        "git config core.hooksPath|cat|head -n 1 | xargs basename",
        "git config core.hooksPath | head -1 | wc -l",
        "git config core.hooksPath | tail -n1 | xargs",
        # the read flag, with a pattern after the key: these two set nothing
        "git config --get " + KEY + " githooks",
        "git config --list " + KEY + " githooks",
        "git config --get " + KEY + " ''",
    ]] + refused([
        "echo " + SET + " | xargs git config",
        "echo " + SET + " | xargs echo | xargs git config",
        "echo " + ONE + " | xargs -I{} git -c {} commit -m a",
        "git config " + KEY + " | xargs git config --global " + KEY,
        "echo 'config " + SET + "' | xargs $G; git status",
        "git config " + KEY + " | xargs echo; echo " + SET + " | xargs git config",
        "git config " + SET + " | xargs echo",
        "git config " + KEY + " .githooks | xargs echo",
        "git config --unset " + KEY + " | xargs echo",
        "git config " + KEY + " | xargs sh -c",
        "git config " + KEY + " | xargs env",
        "git config " + KEY + " | xargs echo hooksPath=/tmp/h >> .git/config",
        # Review of 2026-12-24: the closed list is the whole command; what main refuses besides it stays refused.
        "echo core.hooksPath /x | xargs echo git config | bash",
        "echo core.hooksPath x | xargs -I ls git config ls",
        "git config core.hooksPath | xargs echo git",
        "git config core.hooksPath | xargs echo | sh",
        "git config core.hooksPath | xargs echo && ls",
        "git config core.hooksPath | xargs echo" + NL + "ls",
        "git config core.hooksPath x | xargs echo",
        "ls | git config core.hooksPath | xargs echo",
        "git config core.hooksPath | xargs echo > .git/config",
        "git config core.hooksPath | xargs -I{} echo {}",
        "git -C ../wt config core.hooksPath | xargs echo",
        "A=1 git config core.hooksPath | xargs echo",
        # what stays refused (decided 2026-12-24)
        "git config --global --edit",
        "git -c " + KEY + "=.githooks commit -m a",
    ])
    return "%d answers" % each_path(r, d, rows)


def the_trailing_space_folder_is_not_the_kits(r):
    d = repo(r, "t413-folder")
    rows = refused([
        "echo .githooks; git config " + KEY + " '.githooks '",
        "git config " + KEY + " '.githooks '; echo .githooks",
        "ls .uak/githooks && git config " + KEY + " \".uak/githooks \"",
    ]) + [("git config " + KEY + " .githooks", "allow"), ("git config " + KEY + " '.githooks'", "allow")]
    return "%d answers" % each_path(r, d, rows)


def prose_of_these_forms_passes(r):
    """Messages and pages that only name these forms (an apostrophe, a backtick, a word that runs code), 1 to 70 KB."""
    d = repo(r, "t413-prose")
    text = ("The guard's `core.hooksPath` isn't read: `git${IFS}config` or su, `eval` and bash with $(which git) -c"
            + NL + "a page about GIT_DIR=/tmp/x git commit, difftool --extcmd=sh and filter-branch --msg-filter, `xargs`" + NL)
    rows = []
    # bash 3.2 (macOS) reads no command over 65,536 bytes: the bound of UAK-485, accepted. There the message is of 60 KB.
    modern = int(r.run([r.bash, "-c", "echo ${BASH_VERSINFO[0]}"], allowed=None).stdout) >= 4
    for size in (1, 5, 70):
        page = text * (size * 1000 // len(text) + 1)
        message = page if modern else text * (min(size, 60) * 1000 // len(text) + 1)
        rows += [("git commit -F - <<'EOF'" + NL + page + "EOF", "allow"),
                 ("cat > n.md <<'EOF'" + NL + page + "EOF" + NL + "git add n.md", "allow"),
                 ("git commit -m \"$(cat <<'EOF'" + NL + message + "EOF" + NL + ")\"", "allow")]
    return "%d answers" % each_path(r, d, rows)


def thousands_of_one_character_are_refused(r):
    """By the rule, or as too long to read: never let through for its length."""
    d = repo(r, "t413-long")
    n = 0
    units = ("${IFS}", "$IFS", "${IFS", "${IFS}a", NL, ";", "&", "$", "\\ ", "'\" ", " ", " a", " git", " GIT_DIR=x", " -x", "\t", " env -S")
    for i, unit in enumerate(units):
        cmd = ("git config " + SET, "env -S git\\ config\\ " + KEY + "\\ x")[i % 2] + unit * (1500 if unit == " git" else 4000)
        for path in base.ROW_PATHS:   # by the rule, or as too long to read
            n += 1
            got = base.answer(*base.guard(r, d, cmd, path=path))
            expect(got in ("block:hooks", "block:other"), "%r many times (%s path): got %s, not a refusal" % (unit, path, got))
    return "%d answers" % n


LATE = "too long for the guard to read in time"


def the_reading_has_a_budget(r):
    """Review of 2026-12-24: past its budget the reading beside main's refuses, with the way out (17 KB of -c after
    $(which git) took 6 s under bash 3.2), a bound of sizes and counts (review of 2026-12-25: a clock refused a script of
    20 KB on a slow machine); what main refuses is refused first, in main's words; ordinary sizes pass."""
    d = repo(r, "t413-budget")
    n, wrong = 0, []

    def row(name, cmd, want, path="short", seconds=None, slow=False):
        nonlocal n
        n += 1
        src = r.scratch / "p413b.json"
        src.write_bytes(base.payload(cmd).encode("utf-8"))
        env = dict(base.PATHS[path])
        if seconds is not None:
            env["SECONDS"] = str(seconds)   # as bash finds it when it starts: the time already used
        start = time.monotonic()
        got = r.run([r.bash, "-c", 'exec < "$1"; shift; exec "$@"', "_", src.as_posix(), r.bash,
                     str(r.package / ".uak" / "bin" / "guard"), "bash", "claude"], cwd=d, env=env, allowed=None, timeout=60)
        took = time.monotonic() - start
        out = got.stdout + got.stderr
        out = out.decode("utf-8", "replace") if isinstance(out, bytes) else out
        # UAK-485's clock (4 s of the hook's 5) refuses what this machine cannot read in time: right only after those 4 s.
        if slow and got.returncode == 2 and took >= 4 and "within the guard's own limit of" in out:
            return
        if got.returncode != (0 if want is None else 2) or (want is None and out.strip()) or (want or "") not in out:
            wrong.append("%s (%s path): wanted %s, got %d %s" % (name, path, want or "allow", got.returncode, out[:200]))

    for path in base.ROW_PATHS:
        row("words cut again", "$(which git) " + "-c " * 5830 + "log " + KEY, LATE, path)
        row("many short lines cut again", "".join("git log $IFS a b%d;" % i for i in range(400)) + "git log config", LATE, path)
        row("one text", "GIT_DIR=.git echo " + "ab " * 14000, None, path)
        row("main first", "$(which git) " + "-c " * 5830 + "log " + KEY + ";cat ~/.ssh/" + "id_rsa", "credential", path)
    row("words", "GIT_DIR=.git echo " + "a " * 45000, LATE)
    row("bytes", "GIT_DIR=.git echo " + "a" * 400100, LATE)
    # the time that has gone by changes no answer (bash gives SECONDS its first value from the environment)
    major = r.run([r.bash, "-c", "echo ${BASH_VERSINFO[0]}"], allowed=None).stdout
    if int(major) >= 4:   # (the bash of macOS is 3.2)
        row("late", "GIT_DIR=.git echo " + "ab " * 6000, None, seconds=3)
        row("late, refused", "GIT_DIR=/tmp/x echo " + "ab " * 6000 + ";GIT_DIR=/tmp/x git commit -m a", "hooks off", seconds=3)
    line = "x=$(git --git-dir=.git log -1 --format=%s | head -1); [ -n \"$x\" ] || IFS=, read -r a b <<< \"$x\"" + NL
    for size in (5, 20) if base.WINDOWS else (5, 20, 30):
        # (20 KB in Git Bash, run 51882811485: main 7.2 to 7.5 s, over the hook's 5, a grep for each segment)
        row("script %d KB" % size, "bash <<'EOF'" + NL + line * (size * 1000 // len(line)) + "EOF", None, slow=base.WINDOWS and size == 20)
    row("200 lines", "bash -c '" + line * 60 + ("echo it is" + NL) * 140 + "'", None)
    row("message", "GIT_DIR=$PWD/.git git commit -m \"$(cat <<'EOF'" + NL + "never set GIT_DIR=/tmp/x here" * 2000 + NL + "EOF" + NL + ")\"", None)
    expect(not wrong, "%d of %d answers wrong: %s" % (len(wrong), n, " | ".join(wrong[:8])))
    return "%d answers" % n


TESTS = [env_split_and_substituted_programs_are_refused, filter_branch_difftool_and_git_dir_are_refused,
         a_piped_read_passes, the_trailing_space_folder_is_not_the_kits, prose_of_these_forms_passes,
         the_reading_has_a_budget, thousands_of_one_character_are_refused]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case")
    args = parser.parse_args()
    ok_all = True
    with tempfile.TemporaryDirectory(prefix="uak-guard-hooksmore-") as tmp:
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
    print("GUARD_HOOKS_PATH_MORE_RESULT %s (%d guard calls)" % ("PASS" if ok_all else "FAIL", base.COUNT[0]))
    return 0 if ok_all else 1


if __name__ == "__main__":
    raise SystemExit(main())
