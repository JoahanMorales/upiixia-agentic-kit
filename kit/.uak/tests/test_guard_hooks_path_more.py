#!/usr/bin/env python3
"""UAK-413: the other ways to turn the kit's git hooks off are refused, and a read is not. Why (follow-up 120, played on
2026-12-15 on main 0349420e1 through `guard check`): these passed, though each runs git without the kit's hooks or runs
a text git was given: `env -S git\\ config\\ core.hooksPath\\ x`, `$(which git) -c core.hooksPath=x commit`,
`git${IFS}config core.hooksPath x`, `git difftool --extcmd=sh HEAD`, `git filter-branch --msg-filter cat HEAD` and
`GIT_DIR=/tmp/x git commit`; and `git config core.hooksPath | xargs echo`, a read, was refused.

After: hooks_path_off reads the words of env -S with their escaped blanks, a program word made by a substitution or a
backtick (the words after it are git's when the command names the key), IFS as a blank, difftool's --extcmd and -x when
it runs a shell or an interpreter, or when the command names the key, every filter of filter-branch that runs a text but --tree-filter (main's tests let it pass),
and another repository (GIT_DIR, GIT_COMMON_DIR, --git-dir) for the commands that run the kit's hooks. A read piped
into xargs with a program that only prints passes. Two refusals of main stay (decided 2026-12-24, pinned in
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
from test_hack import Failure, Runner, resolve_binary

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
        "git config " + KEY + " | xargs echo",
        "git config --get " + KEY + " | xargs -r ls",
        "git config --get " + KEY + " | xargs -n 1 basename",
        "git -C ../wt config " + KEY + " | xargs -I{} echo {}",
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


TESTS = [env_split_and_substituted_programs_are_refused, filter_branch_difftool_and_git_dir_are_refused,
         a_piped_read_passes, the_trailing_space_folder_is_not_the_kits]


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
