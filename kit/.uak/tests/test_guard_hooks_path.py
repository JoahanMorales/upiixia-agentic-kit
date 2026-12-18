#!/usr/bin/env python3
"""UAK-327: an agent cannot turn the kit's git hooks off for one command or for the clone. Why (follow-up 86, played
again on 2026-12-06 on main 440a664, as in UAK-325): `--no-verify` was refused ("skips the pre-commit secret scanner"),
but these did the same and passed: `git -c core.hooksPath=/dev/null push …`, the same before a commit, `git config
core.hooksPath /dev/null`, `git --config-env=core.hooksPath=VAR push …` and `GIT_CONFIG_COUNT=1
GIT_CONFIG_KEY_0=core.hooksPath GIT_CONFIG_VALUE_0=/dev/null git commit …`. With the hooks off, the secret scan, the
AI-line check of commit-msg and pre-push's refusal of the base and claims branches do not run.

After: `hooks_path_off` (guard) reads the words of UAK-325's `shell_words` and refuses, with one reason in the words of
the `--no-verify` refusal and the way out (`bash .uak/bin/doctor --fix`): git's `-c` of the key in any letter case and
with any value (attached, quoted, escaped, ANSI-C, after -C, --git-dir, other -c, and in a `-c alias.X=…` that runs
it), `--config-env` of it (both spellings), `git config` that sets, unsets, renames or replaces it or its section (every
scope, the new `set` / `unset` forms, `--add`, `--replace-all`, `edit`), `git clone -c`/`--config` of it, a key or a
value the guard cannot read (a variable, a substitution, a brace or a glob) where the key may be it, and the
environment forms (GIT_CONFIG_KEY_N or GIT_CONFIG_PARAMETERS naming it, as a prefix, through export, env, env -S,
declare, printf -v, read, or with a value made at run time). Through every carrier the other rules read: env, nice,
timeout, command, exec, xargs, sh -c / bash -c / su -c / attached -cTEXT, a here-document, a here-string or a pipe into
a shell (also `| env bash`), $( ), backticks, && || ; and newlines, subshells, braces, eval, watch, find -exec, git
submodule foreach, ssh, and a line continuation inside a word or between -c and the key.

What passes: reading it (`git config --get`, `git config core.hooksPath`, `get`, `-l`), setting it to the kit's own
folders (`.githooks`, `.uak/githooks`, as doctor --fix and wt do), and a mention (a commit message, a pull request
body, grep, rg, echo, a here-document of a command that is not a shell, `git grep -c`).

Every command goes through `guard bash claude` (and `guard bash`, a harness that cannot ask, for a few rows) with a JSON
payload on stdin from a file, in a throwaway Git folder, one call at a time, and every row runs twice: as Linux reads it,
and with UAK_TEST_SHORT=0, the path bash 3.2 (macOS) always takes, where `shell_words` is one awk. On Windows (Git Bash
is bash 5, a process costs 20-50 ms) each row runs once, on the builtin path, and only every third refused row: the
answers not run there are counted in the result line. The key is built from pieces here."""
import argparse
import json
import os
import subprocess
import tempfile
import time
from pathlib import Path

from test_hack import Failure, Runner, expect, resolve_binary

BLOCK, ALLOW = 2, 0
WINDOWS = os.name == "nt"
B = "\\"
NL = "\n"
KEY = "core." + "hooksPath"
OFF = "/dev/" + "null"
GC = "GIT_" + "CONFIG_"
ENV3 = GC + "COUNT=1 " + GC + "KEY_0=" + KEY + " " + GC + "VALUE_0=" + OFF
PATHS = {"short": {}, "awk": {"UAK_TEST_SHORT": "0"}}
ROW_PATHS = ("short",) if WINDOWS else tuple(PATHS)
NOT_RUN = [0]
COUNT = [0]

HOOKS = "turns the kit's git hooks off"
WAY = "bash .uak/bin/doctor --fix"
CANNOT = "This harness cannot ask the human"


def payload(cmd):
    body = {"session_id": "uak327", "tool_name": "Bash", "tool_input": {"command": cmd}}
    return json.dumps(body, ensure_ascii=False)


def guard(r, d, cmd, path="short", harness="claude"):
    """The guard on the JSON payload of cmd → (rc, stdout, stderr) as text."""
    COUNT[0] += 1
    n = COUNT[0]
    src, out, err = (r.scratch / ("p327-%d.%s" % (n, x)) for x in ("json", "out", "err"))
    src.write_bytes(payload(cmd).encode("utf-8"))
    script = 'exec < "$1" > "$2" 2> "$3"; shift 3; exec "$@"'
    args = [r.bash, "-c", script, "_", src.as_posix(), out.as_posix(), err.as_posix(), r.bash,
            str(r.package / ".uak" / "bin" / "guard"), "bash"] + ([harness] if harness else [])
    got = r.run(args, cwd=d, env=dict(PATHS[path]), allowed=None, timeout=60)
    return got.returncode, out.read_bytes().decode("utf-8", "replace"), err.read_bytes().decode("utf-8", "replace")


def answer(rc, out, err):
    """allow, ask, block:hooks (the reason of this rule, with its way out), block:other."""
    if rc == ALLOW and '"permissionDecision":"ask"' in out:
        return "ask"
    if rc == ALLOW and not err.strip() and not out.strip():
        return "allow"
    if rc == BLOCK:
        return "block:hooks" if HOOKS in err and WAY in err and "no-verify" in err else "block:other"
    return "rc %d" % rc


def repo(r, name):
    d = r.scratch / name
    d.mkdir(parents=True)
    r.g(d, "init", "-q")
    return d


def each_path(r, d, rows, harness="claude", every=1):
    """Every row on the paths of this system (on Windows every `every`-th row): the answer must be the one the row wants,
    and the same on each path."""
    chosen = rows[::every] if WINDOWS else rows
    NOT_RUN[0] += len(rows) * len(PATHS) - len(chosen) * len(ROW_PATHS)
    for cmd, want in chosen:
        for path in ROW_PATHS:
            rc, out, err = guard(r, d, cmd, path=path, harness=harness)
            got = answer(rc, out, err)
            expect(got == want, "%r (%s path): expected %s, got %s (rc %d: %s%s)" % (
                cmd, path, want, got, rc, out[-300:], err[-300:]))
    return len(chosen) * len(ROW_PATHS)


def refused(cmds):
    return [(c, "block:hooks") for c in cmds]


def a_hooks_path_override_is_refused(r):
    d = repo(r, "t327-override")
    k, v = KEY, OFF
    cmds = [
        # What main let through (follow-up 86).
        "git -c " + k + "=" + v + " push origin feat/x",
        "git -c " + k + "=" + v + " commit -m wip",
        "git config " + k + " " + v,
        "git --config-env=" + k + "=HP push origin feat/x",
        # -c: any letter case, any value or none, attached, quoted, escaped, ANSI-C, several -c, after git's options.
        "git -c core.HOOKSPATH=/tmp/h commit -m wip",
        "git -c CORE.hookspath commit -m wip",
        "git -c " + k + "= commit -m wip",
        "git -c " + k + "=.githooks commit -m wip",
        "git -c" + k + "=" + v + " commit -m wip",
        "git -c core.hooks\"Path\"=" + v + " commit -m wip",
        "git -c '" + k + "'=" + v + " commit -m wip",
        "git -c \"" + k + "=" + v + "\" commit -m wip",
        "git -c core.hooks" + B + "Path=" + v + " commit -m wip",
        "git -c $'core.hooks" + B + "x50ath'=" + v + " commit -m wip",
        "git -C ../wt -c " + k + "=" + v + " commit -m wip",
        "git --git-dir .git -c " + k + "=" + v + " commit -m wip",
        "git --git-dir=.git --work-tree . -c " + k + "=" + v + " commit -m wip",
        "git -c user.name=x -c " + k + "=" + v + " commit -m wip",
        "git -p --no-pager -c " + k + "=" + v + " push origin feat/x",
        "GIT -c " + k + "=" + v + " commit -m wip",
        "/usr/bin/git -c " + k + "=" + v + " commit -m wip",
        "g" + B + "it -c " + k + "=" + v + " commit -m wip",
        # --config-env, both spellings.
        "git --config-env " + k + "=HP push origin feat/x",
        "git --config-env=CORE.HooksPath=HP commit -m wip",
        # git config: every scope, set, unset, rename, replace, add, the new subcommands, edit.
        "git config --local " + k + " " + v,
        "git config --global " + k + " /tmp/h",
        "git config --worktree " + k + " " + v,
        "git config --system " + k + " " + v,
        "git config --file .git/config " + k + " " + v,
        "git config -f .git/config " + k + " " + v,
        "git config --unset " + k,
        "git config --unset-all " + k,
        "git config --global --unset " + k,
        "git config --replace-all " + k + " " + v,
        "git config --add " + k + " " + v,
        "git config set " + k + " " + v,
        "git config set --local " + k + " " + v,
        "git config unset " + k,
        "git config unset --global " + k,
        "git config --rename-section core old",
        "git config --remove-section core",
        "git config --rename-section x core",
        "git config rename-section CORE old",
        "git config remove-section core",
        "git config edit",
        "git config -e",
        "git config --global --edit",
        "git config " + k.upper() + " " + v,
        "git config " + k + " -- -x",
        "git config " + k + " .git",
        # A value or a key the guard cannot read, or a value that is not the kit's folder alone.
        "git config " + k + " ''",
        "git config " + k + " \".githooks x\"",
        "git config " + k + " \"$HP\"",
        "git config \"$KEY\" " + v,
        "git -c \"$KEY\"=" + v + " commit -m wip",
        "git config " + k + " $(mktemp -d)",
        "git -c core.hooks{Path,}=" + v + " commit -m wip",
        "git $(printf -- '-c " + k + "=" + v + "') commit -m wip",
        "G=git; $G -c " + k + "=" + v + " commit -m wip",
        "echo " + k + "=" + v + " | xargs git -c",
        "echo " + k + " " + v + " | xargs git config",
        "echo " + k + " | xargs -I{} git -c {}=" + v + " commit -m wip",
        # An alias that runs it, and git clone's own -c.
        "git -c alias.ci='!git -c " + k + "=" + v + " commit' ci -m wip",
        "git -c alias.hp='config " + k + " " + v + "' hp",
        "git -c alias.y='!true x' -c " + k + "=" + v + " y",
        "git --work-tree -c -c " + k + "=" + v + " commit -m wip",
        "git config alias.hp 'config " + k + " " + v + "'",
        "git config --global alias.ci '!git -c " + k + "=" + v + " commit'",
        "git clone -c " + k + "=" + v + " . ../c",
        "git clone --config " + k + "=" + v + " . ../c",
        "git clone https://example.invalid/r.git --config=" + k + "=" + v,
        # Line continuation: inside the key, between -c and the key, inside config.
        "git -c core.hoo" + B + NL + "ksPath=" + v + " commit -m wip",
        "git -c " + B + NL + k + "=" + v + " commit -m wip",
        "git con" + B + NL + "fig " + k + " " + v,
        # Wrappers and carriers.
        "env git -c " + k + "=" + v + " commit -m wip",
        "nice -n 5 git -c " + k + "=" + v + " commit -m wip",
        "timeout 60 git config " + k + " " + v,
        "command git config " + k + " " + v,
        "exec git -c " + k + "=" + v + " commit -m wip",
        "sh -c 'git -c " + k + "=" + v + " commit -m wip'",
        "bash -c \"git config " + k + " " + v + "\"",
        "bash -lc 'git config --unset " + k + "'",
        "bash -c'git config " + k + " " + v + "'",
        "su -c 'git -c " + k + "=" + v + " commit -m wip'",
        "bash <<'EOF'" + NL + "git -c " + k + "=" + v + " commit -m wip" + NL + "EOF",
        "bash <<< 'git config " + k + " " + v + "'",
        "echo 'git config " + k + " " + v + "' | bash",
        "echo 'git config " + k + " " + v + "' | env bash",
        "cat <<'EOF' | env bash" + NL + "git config " + k + " " + v + NL + "EOF",
        "x=$(git -c " + k + "=" + v + " commit -m wip)",
        "x=`git config " + k + " " + v + "`",
        "ls && git config " + k + " " + v,
        "false || git config " + k + " " + v,
        "ls; git config " + k + " " + v,
        "ls" + NL + "git config " + k + " " + v,
        "(git config " + k + " " + v + ")",
        "{ git config " + k + " " + v + "; }",
        "eval 'git config " + k + " " + v + "'",
        "watch -n 60 'git -c " + k + "=" + v + " commit -m wip'",
        "find . -maxdepth 0 -exec git config " + k + " " + v + " ;",
        "git submodule foreach 'git config " + k + " " + v + "'",
        "ssh host 'git config " + k + " " + v + "'",
        "python3 -c \"import os; os.system('git config " + k + " " + v + "')\"",
    ]
    rows = refused(cmds)
    n = each_path(r, d, rows, every=3)
    # A harness that cannot ask: the same refusal.
    n += each_path(r, d, rows[:3], harness=None)
    return "%d answers" % n


def the_environment_forms_are_refused(r):
    d = repo(r, "t327-env")
    k, v = KEY, OFF
    cmds = [
        ENV3 + " git commit -m wip",
        ENV3 + " git push origin feat/x",
        "export " + ENV3,
        "export " + ENV3 + " && git commit -m wip",
        "env " + ENV3 + " git commit -m wip",
        "env -u X " + GC + "COUNT=1 " + GC + "KEY_0=CORE.HOOKSPATH " + GC + "VALUE_0=" + v + " git commit -m wip",
        "env -S '" + ENV3 + "' git commit -m wip",
        GC + "COUNT=1 " + GC + "KEY_0='core.hooks''Path' " + GC + "VALUE_0=" + v + " git commit -m wip",
        GC + "COUNT=1 " + GC + "KEY_0=core.hooks" + B + "Path " + GC + "VALUE_0=" + v + " git commit -m wip",
        GC + "COUNT=1 " + GC + "KE" + B + "Y_0=" + k + " " + GC + "VALUE_0=" + v + " git commit -m wip",
        GC + "COUNT=1 " + GC + "KEY_0=core.hoo" + B + NL + "ksPath " + GC + "VALUE_0=" + v + " git commit -m wip",
        GC + "PARAMETERS=\"'" + k + "'='" + v + "'\" git commit -m wip",
        GC + "PARAMETERS=\"'" + k + "=" + v + "'\" git push origin feat/x",
        GC + "PARAMETERS=\"'user.name'='x' '" + k + "'='" + v + "'\" git commit -m wip",
        "export " + GC + "PARAMETERS=\"'core.hookspath'='/tmp/h'\"",
        GC + "COUNT=1 " + GC + "KEY_0=$K " + GC + "VALUE_0=" + v + " git commit -m wip",
        "K=" + k + "; " + GC + "COUNT=1 " + GC + "KEY_0=$K " + GC + "VALUE_0=" + v + " git commit -m wip",
        GC + "KEY_0=core.hooks; " + GC + "KEY_0+=Path; export " + GC + "KEY_0",
        "declare -x " + GC + "KEY_0=" + k,
        "printf -v " + GC + "KEY_0 %s " + k,
        "read -r " + GC + "KEY_0 <<< " + k,
        "bash -c '" + ENV3 + " git commit -m wip'",
        "sh -c \"export " + GC + "PARAMETERS=\\\"'" + k + "'='" + v + "'\\\"; git commit -m wip\"",
        "echo '" + ENV3 + " git commit -m wip' | bash",
        "git config alias.ci '!" + ENV3 + " git commit'",
    ]
    rows = refused(cmds)
    n = each_path(r, d, rows, every=3)
    return "%d answers" % (n + each_path(r, d, rows[:2], harness=None))


def the_kits_own_hooks_folder_passes(r):
    d = repo(r, "t327-kit")
    k = KEY
    rows = [
        ("git config " + k + " .githooks", "allow"),
        ("git config " + k + " .uak/githooks", "allow"),
        ("git config --local " + k + " .uak/githooks/", "allow"),
        ("git config " + k + " ./.githooks", "allow"),
        ("git config set " + k + " .githooks", "allow"),
        ("git config --replace-all " + k + " .uak/githooks", "allow"),
        ("git -C ../wt config " + k + " .uak/githooks", "allow"),
        ("bash .uak/bin/doctor --fix", "allow"),
        # Their twins: another folder, a folder of the same name elsewhere, more than the folder.
        ("git config " + k + " /tmp/x/.githooks", "block:hooks"),
        ("git config " + k + " .githooks2", "block:hooks"),
        ("git config " + k + " .githooks extra", "block:hooks"),
        ("git config " + k + " '.githooks '", "block:hooks"),
        # Unsetting is never setting it to the kit's folder, even when the folder is the value pattern.
        ("git config --unset " + k + " .githooks", "block:hooks"),
        ("git config --unset-all " + k + " .uak/githooks", "block:hooks"),
    ]
    return "%d answers" % each_path(r, d, rows)


def reading_the_setting_passes(r):
    d = repo(r, "t327-read")
    k, v = KEY, OFF
    rows = [
        ("git config --get " + k, "allow"),
        ("git config " + k, "allow"),
        ("git config get " + k, "allow"),
        ("git config -l", "allow"),
        ("git config --list --show-origin", "allow"),
        ("git config --get-regexp hooks", "allow"),
        ("git config --global --get " + k, "allow"),
        ("git -C ../wt config --get " + k, "allow"),
        ("git -C \"$WT\" config --get " + k, "allow"),
        ("git config -l | grep -i hookspath", "allow"),
        ("git commit -m '" + k + "'", "allow"),
        ("git commit -m \"docs: say why git -c " + k + "=" + v + " is refused\"", "allow"),
        ("git commit -m \"guard: refuse git config " + k + " " + v + " too\" && git push -u origin feat/x", "allow"),
        ("gh pr create --title t --body '" + k + "'", "allow"),
        ("grep " + k + " f", "allow"),
        ("grep -c " + k + " f", "allow"),
        ("rg -n 'core" + B + ".hooksPath' kit", "allow"),
        ("git grep -c " + k, "allow"),
        ("git log -S " + k + " --oneline", "allow"),
        ("echo " + k, "allow"),
        ("echo $" + GC + "COUNT", "allow"),
        ("env | grep " + GC + "PARAMETERS", "block:other"),
        ("bash .uak/bin/uak learn \"" + k + " · guard · run doctor --fix\"", "allow"),
        ("cat > notes.md <<'EOF'" + NL + "git -c " + k + "=" + v + " commit" + NL + "EOF", "allow"),
        ("python3 -c \"print('" + k + "')\"", "allow"),
        # Ordinary commands near it.
        ("git status", "allow"),
        ("git commit -m x", "allow"),
        ("git -c user.name=x commit -m wip", "allow"),
        ("git -c color.ui=never log --oneline", "allow"),
        ("git config user.email \"$EMAIL\"", "allow"),
        ("git config --global init.defaultBranch main", "allow"),
        ("npm config get registry && cat tsconfig.json", "allow"),
        ("git commit -m \"$MSG\" && grep -n " + k + " f", "allow"),
    ]
    n = each_path(r, d, rows)
    return "%d answers" % (n + each_path(r, d, rows[:4], harness=None))


TESTS = [a_hooks_path_override_is_refused, the_environment_forms_are_refused, the_kits_own_hooks_folder_passes,
         reading_the_setting_passes]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case")
    args = parser.parse_args()
    ok_all = True
    with tempfile.TemporaryDirectory(prefix="uak-guard-hookspath-") as tmp:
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
    print("GUARD_HOOKS_PATH_RESULT %s (%d guard calls; not run on this system: %d answers)" % (
        "PASS" if ok_all else "FAIL", COUNT[0], NOT_RUN[0]))
    return 0 if ok_all else 1


if __name__ == "__main__":
    raise SystemExit(main())
