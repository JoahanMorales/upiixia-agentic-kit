#!/usr/bin/env python3
"""UAK-339: the kit's git hooks run the team's own hooks first, and outside the pilot they refuse nothing the team did
before. `doctor --fix` set core.hooksPath=.uak/githooks and the team's .git/hooks/pre-commit stopped running with no word;
and pre-commit refused every product commit on main once the project had a task. Real git, a local bare remote, one real
`install.sh --adopt` of a project with history, tests, CI, README, AGENTS.md and three hooks of its own.
  own_hooks_run_before_the_kits        each own hook sees after the kit what git gave it before (arguments, standard input,
                                       folder, $0, GIT_* variables), runs first and once
  every_own_hook_git_runs_is_run       one that changes the commit, one without `#!`, a link, Windows line ends, a commit
                                       inside a hook, a worktree; not a sample or one with no executable bit
  a_way_back_to_the_kits_hook_ends     an own hook that leads back to the kit's hook, by any way, makes no loop
  a_failing_own_hook_stops_the_commit  with its own exit code, before the kit's checks; the push too
  doctor_fix_keeps_own_hooks_running   the sequence that silenced them
  outside_the_pilot_a_commit_on_main_passes / inside_the_pilot_the_main_checkout_rule_holds
  an_unusable_pilot_is_no_pilot        a value plan and claim cannot use: the rule of no key, and the refusal says why
  the_kits_checks_are_unchanged        the scan, the AI line, the agent's push; a check that cannot run is no pass"""
import argparse
import os
import re
import shutil
import sys
import tempfile
import time
from pathlib import Path

from test_hack import Runner, expect, resolve_binary

WAY = "main takes work through tasks"
HOOKS = ("pre-commit", "commit-msg", "pre-push")
# What an own hook writes down: all git gives it. The GIT_* variables but the fixture's own GIT_CONFIG ones and the time.
OWN = """#!/bin/sh
name=%(name)s
{ printf 'hook %%s zero %%s cwd %%s n %%s\\n' "$name" "$0" "$(pwd -P)" "$#"
  for a in "$@"; do printf 'arg <%%s>\\n' "$a"; done
  env | grep '^GIT_' | grep -v '^GIT_CONFIG\\|^GIT_AUTHOR_DATE' | sort
  printf 'stdin <'; cat; printf '>\\n'; } >> "$OWN_LOG"
echo "OWN $name" >&2
%(body)s
"""
FAIL = {
    "pre-commit": "git diff --cached | grep -q '^+.*own-stop' && exit 7",
    "commit-msg": "grep -q own-stop \"$1\" && exit 8",
    "pre-push": "[ -z \"${OWN_PUSH_STOP:-}\" ] || exit 9",
}
HUMAN = {"UAK_AGENT": "", "UAK_DIRECT_MAIN": "", "UAK_BASE": ""}


def text(out):
    return out.stdout + out.stderr


def write(path, body, mode=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(body.encode("utf-8"))
    if mode:
        path.chmod(mode)


def own_hook(d, name, body=None):
    (d / ".git/hooks" / name).unlink(missing_ok=True)   # never through a link
    write(d / ".git/hooks" / name, body if body is not None else OWN % {"name": name, "body": FAIL[name] + "\nexit 0"}, 0o755)


class Team:
    """The team's project (`plain`) and the same project adopted (`adopted`), each made once and copied per case."""

    def __init__(self, r):
        self.r, self.n = r, 0
        self.log = r.scratch / "own.log"
        r.env["OWN_LOG"] = str(self.log)
        self.plain = d = r.scratch / "team"
        d.mkdir()
        r.g(d, "init", "-q", "-b", "main")
        write(d / "AGENTS.md", "# Our rules\n\nRun the tests.\n")
        write(d / ".gitlab-ci.yml", "test:\n  script: [sh test.sh]\n")
        write(d / "test.sh", "exit 0\n")
        for i, (rel, body) in enumerate((("README.md", "# shop\n"), ("server/index.js", "module.exports = 1\n"), ("web/app.js", "let a = 1\n"))):
            write(d / rel, body)
            r.g(d, "add", "-A")
            r.g(d, "commit", "-q", "-m", "step %d" % i)
        for name in HOOKS:
            own_hook(d, name)
        self.adopted = r.scratch / "adopted"
        shutil.copytree(d, self.adopted, symlinks=True)
        out = r.run([r.bash, str(r.package.parent / "install.sh"), "--adopt", "--no-check", "--pilot", "server/", str(self.adopted)],
                    cwd=r.scratch, allowed=None, timeout=240)
        expect(out.returncode == 0, "the adoption ran: " + text(out)[-600:])
        for name in HOOKS:
            expect((self.adopted / ".git/hooks" / name).read_bytes() == (d / ".git/hooks" / name).read_bytes(), "%s is the team's" % name)
        r.g(self.adopted, "add", "-A")
        r.g(self.adopted, "commit", "-q", "-m", "the kit")

    def copy(self, kind="adopted", fix=True, pilot=None, tasks=None, name=None):
        """A copy with its own bare remote. fix: the kit's hooks path, as doctor --fix sets it."""
        self.n += 1
        base = self.r.scratch / (name or "p%d" % self.n)
        d = base / "app"
        shutil.copytree(getattr(self, kind), d, symlinks=True)
        self.r.g(base, "init", "-q", "--bare", "-b", "main", str(base / "remote.git"))
        self.r.g(d, "remote", "add", "origin", "../remote.git")
        if fix and kind == "adopted":
            self.r.g(d, "config", "core.hooksPath", ".uak/githooks")
        if pilot is not None:
            p = d / ".uak/PROJECT.md"
            lines = [l for l in p.read_text(encoding="utf-8").splitlines() if not l.startswith("Pilot-Paths:")]
            write(p, "\n".join(lines + ([pilot] if pilot else [])) + "\n")
        if tasks:
            write(d / ".uak/TASKS.md", "# TASKS\n\n## APP-001 · The first task\n")
        return d

    def commit(self, d, files, msg="a change", env=None, cwd=None, args=()):
        self.log.write_text("", encoding="utf-8")
        for rel, body in files.items():
            write(d / rel, body)
            self.r.g(d, "add", "--", rel)
        return self.r.run([self.r.git, "commit", "-m", msg, *args], cwd=cwd or d, env={**HUMAN, **(env or {})}, allowed=None)

    def push(self, d, *args, env=None):
        self.log.write_text("", encoding="utf-8")
        return self.r.run([self.r.git, "push", "origin", *args], cwd=d, env={**HUMAN, **(env or {})}, allowed=None)

    def seen(self):
        return self.log.read_text(encoding="utf-8")


def head(r, d):
    return r.g(d, "rev-parse", "HEAD").stdout.strip()


def same_as_before(t, before, after, act, what):
    """One act in the project without the kit and with it: the own hook wrote down the same, but for folder and SHAs."""
    got = []
    for d in (before, after):
        out = act(d)
        expect(out.returncode == 0, "%s passes in %s: %s" % (what, d, text(out)[-500:]))
        # The folder as a shell names it: on Windows not as Python does (/tmp/… for C:\\…).
        seen = re.sub(r"cwd /[^\n]*/%s/app n " % re.escape(d.parent.name), "cwd @/app n ", t.seen())
        for sha in t.r.g(d, "log", "--format=%H").stdout.split():
            seen = seen.replace(sha, "SHA")
        got.append(seen)
    expect("hook " in got[0], "%s: the own hook ran before the kit: %r" % (what, got[0]))
    expect(got[0] == got[1], "%s: the own hook sees the same with the kit:\n%s\n--- with the kit\n%s" % (what, got[0], got[1]))
    return out


def own_hooks_run_before_the_kits(t):
    r = t.r
    before, after = t.copy("plain"), t.copy(name="a b=c é")
    out = same_as_before(t, before, after, lambda d: t.commit(d, {"web/x.js": "1\n"}, cwd=d / "web"), "a commit from a subfolder")
    msg = text(out)
    expect(msg.count("OWN pre-commit") == 1 and msg.count("OWN commit-msg") == 1, "each runs once: " + msg)
    expect("SECRET_SCAN_PASS" in msg and msg.index("OWN pre-commit") < msg.index("SECRET_SCAN_PASS"), "the own hook first, then the kit's scan: " + msg)
    same_as_before(t, before, after, lambda d: t.push(d, "main"), "a push")
    same_as_before(t, before, after, lambda d: t.push(d, "main:refs/heads/a", "main:refs/heads/b"), "a push of two refs")
    return "the same"


def every_own_hook_git_runs_is_run(t):
    r = t.r
    before, after = t.copy("plain"), t.copy(name="c d=e é")
    # Two ways a hook changes the commit: the index and the message.
    for d in (before, after):
        own_hook(d, "pre-commit", "#!/bin/sh\nprintf 'formatted\\n' > web/y.js && git add web/y.js\n")
        own_hook(d, "commit-msg", "#!/bin/sh\nprintf 'JIRA-1 ' | cat - \"$1\" > \"$1.n\" && mv \"$1.n\" \"$1\"\n")
        out = t.commit(d, {"web/y.js": "raw\n"}, msg="words")
        expect(out.returncode == 0, "the hooks that change things pass: " + text(out)[-400:])
        expect(r.g(d, "show", "HEAD:web/y.js").stdout == "formatted\n" and r.g(d, "log", "-1", "--format=%s").stdout == "JIRA-1 words\n",
               "what the own hooks changed is in the commit")
    # A commit made inside an own hook: git runs the own pre-commit and commit-msg for it, and so it does with the kit.
    for d in (before, after):
        own_hook(d, "pre-push", "#!/bin/sh\ngit commit -q --allow-empty -m inner\n")
        own_hook(d, "pre-commit")
        own_hook(d, "commit-msg")
        out = t.push(d, "main")
        expect(out.returncode == 0 and text(out).count("OWN pre-commit") == 1 and text(out).count("OWN commit-msg") == 1
               and r.g(d, "log", "-1", "--format=%s").stdout == "inner\n", "a commit inside an own pre-push: " + text(out)[-500:])
    # Windows line ends: git starts such a hook or stops the commit, by the system; the kit does the same.
    got = []
    for d in (before, after):
        own_hook(d, "pre-commit", "#!/bin/sh\r\necho OWN crlf >&2 #\r\n")
        out = t.commit(d, {"web/crlf.js": "1\n"})
        got.append((out.returncode == 0, "OWN crlf" in text(out)))
        r.g(d, "reset", "-q")
    expect(got[0] == got[1], "a hook with Windows line ends, without the kit and with it (passed, ran): %r" % got)
    # A hook that reads nothing of a push, and one with no `#!` line (git gives it to sh).
    own_hook(after, "pre-push", "#!/bin/sh\necho OWN deaf >&2\nexit 0\n")
    out = t.push(after, "main")
    expect(out.returncode == 0 and "OWN deaf" in text(out), "a pre-push that reads no input: " + text(out)[-300:])
    if os.name != "nt":
        own_hook(after, "pre-commit", "echo \"OWN bare $0\" >&2\n")
        out = t.commit(after, {"web/z.js": "1\n"})
        expect(out.returncode == 0 and "OWN bare .git/hooks/pre-commit" in text(out), "a hook with no first line: " + text(out)[-300:])
        # A link to a script the team keeps in its files.
        write(after / "tools/check.sh", "#!/bin/sh\necho \"OWN linked $0\" >&2\nexit ${LINKED:-0}\n", 0o755)
        (after / ".git/hooks/pre-commit").unlink()
        (after / ".git/hooks/pre-commit").symlink_to("../../tools/check.sh")
        out = t.commit(after, {"web/z.js": "link\n"})
        expect(out.returncode == 0 and text(out).count("OWN linked .git/hooks/pre-commit") == 1, "a link to the team's script: " + text(out)[-300:])
        out = t.commit(after, {"web/z.js": "link 2\n"}, env={"LINKED": "3"})
        expect(out.returncode != 0 and "SECRET_SCAN" not in text(out), "and it can fail: " + text(out)[-300:])
        (after / ".git/hooks/pre-commit").unlink()
        # git ignores a hook with no executable bit: so does the kit.
        own_hook(after, "pre-commit", "#!/bin/sh\necho OWN off >&2\nexit 1\n")
        (after / ".git/hooks/pre-commit").chmod(0o644)
        out = t.commit(after, {"web/z.js": "2\n"})
        expect(out.returncode == 0 and "OWN off" not in text(out), "no executable bit, not run: " + text(out)[-300:])
    (after / ".git/hooks/pre-commit").unlink()
    write(after / ".git/hooks/pre-commit.sample", "#!/bin/sh\nexit 1\n", 0o755)
    out = t.commit(after, {"web/z.js": "3\n"})
    expect(out.returncode == 0 and "SECRET_SCAN_PASS" in text(out), "a missing one and a sample are skipped: " + text(out)[-300:])
    # A linked worktree has the hooks of the repository.
    d = t.copy(name="w=1 é")   # there the hook's path is absolute: a = in it
    r.g(d, "worktree", "add", "-q", "-b", "feat/w", "../w")
    out = t.commit(d.parent / "w", {"server/w.js": "1\n"})
    expect(out.returncode == 0 and text(out).count("OWN pre-commit") == 1 and "OWN commit-msg" in text(out), "a worktree: " + text(out)[-400:])
    return "as git runs them"


def a_way_back_to_the_kits_hook_ends(t):
    r = t.r
    after = t.copy(name="f g=h é")
    # The own hook that calls the kit's, as the adoption's report says to: no loop, and it runs once.
    # It stops by itself at the sixth call: without the kit's mark this is an endless chain of processes (2026-12-24).
    own_hook(after, "pre-commit", "#!/bin/sh\necho OWN caller >&2\necho x >> .git/calls\n"
             "[ \"$(wc -l < .git/calls)\" -le 5 ] || exit 1\nexec bash .uak/githooks/pre-commit\n")
    out = t.commit(after, {"web/z.js": "4\n"})
    expect(out.returncode == 0 and text(out).count("OWN caller") == 1, "an own hook that calls the kit's: " + text(out)[-500:])
    # The same hook with git's own hooks path (nobody ran doctor --fix): git runs it, and the kit's does not run it again.
    r.g(after, "config", "--unset", "core.hooksPath")
    out = t.commit(after, {"web/z.js": "5\n"})
    expect(out.returncode == 0 and text(out).count("OWN caller") == 1 and "SECRET_SCAN_PASS" in text(out), "git's own path: " + text(out)[-500:])
    # Every other way back to the kit's hook. Each hook stops itself at the sixth call and each commit has 30 s.
    r.g(after, "config", "core.hooksPath", ".uak/githooks")
    stop = "#!/bin/sh\necho OWN caller >&2\necho x >> .git/calls\n[ \"$(wc -l < .git/calls)\" -le 5 ] || exit 1\n"
    # Byte for byte: a Windows checkout can give the kit's file CRLF line ends.
    kits = (after / ".uak/githooks/pre-commit").read_bytes().decode("utf-8")
    write(after / ".husky/pre-commit", "#!/bin/sh\nexec bash .uak/githooks/pre-commit\n", 0o755)
    write(after / "back.py", "import subprocess, sys\nsys.exit(subprocess.call([sys.argv[1], '.uak/githooks/pre-commit']))\n")
    ways = [("a copy of the kit's", kits, 0), ("husky pointing back", stop + "exec sh .husky/pre-commit\n", 1),
            ("a program that is not a shell", stop + 'exec "%s" back.py "%s"\n' % (Path(sys.executable).as_posix(), Path(r.bash).as_posix()), 1),
            ("a cleared environment", stop + 'exec env -i PATH="$PATH" HOME="$HOME" SYSTEMROOT="${SYSTEMROOT:-}" TMP="${TMP:-/tmp}" TEMP="${TEMP:-/tmp}" '
             "bash .uak/githooks/pre-commit\n", 2)]
    if os.name != "nt":   # no links there by default
        ways += [("a link to the kit's", None, 0)]
    bad = []   # every way is tried, and each that fails is said
    check = lambda ok, why: ok or bad.append(why)
    for i, (what, body, calls) in enumerate(ways):
        (after / ".git/hooks/pre-commit").unlink()
        (after / ".git/calls").unlink(missing_ok=True)
        if body is None:
            (after / ".git/hooks/pre-commit").symlink_to("../../.uak/githooks/pre-commit")
        else:
            own_hook(after, "pre-commit", body)
        write(after / "web/loop.js", "%d\n" % i)
        r.g(after, "add", "web/loop.js")
        out = r.run([r.git, "commit", "-m", "loop"], cwd=after, env=HUMAN, allowed=None, timeout=30)
        got = (after / ".git/calls").read_text(encoding="utf-8").count("x") if (after / ".git/calls").exists() else 0
        check(out.returncode == 0 and got == calls, "%s ends: %d calls, %s" % (what, got, text(out)[-400:]))
        check(text(out).count("SECRET_SCAN_PASS") == calls + 1 and "missing or damaged" not in text(out), "%s, the scans: %s" % (what, text(out)[-600:]))
        if calls == 0:   # git's own path runs the kit's hook through the link or the copy: it still finds its files
            r.g(after, "config", "--unset", "core.hooksPath")
            write(after / "web/loop.js", "%d again\n" % i)
            r.g(after, "add", "web/loop.js")
            out = r.run([r.git, "commit", "-m", "loop"], cwd=after, env=HUMAN, allowed=None, timeout=30)
            check(out.returncode == 0 and text(out).count("SECRET_SCAN_PASS") == 1 and "missing or damaged" not in text(out), "%s, git's path: %s" % (what, text(out)[-400:]))
            r.g(after, "config", "core.hooksPath", ".uak/githooks")
    own_hook(after, "pre-commit", "#!/bin/sh\necho OWN caller >&2\n")
    # A shell whose own text names the runner (an agent's `bash -c`) is no part of such a chain, however deep it is.
    write(after / "web/loop.js", "deep\n")
    r.g(after, "add", "web/loop.js")
    say = ': "own-hooks.sh run pre-commit x"; '
    out = r.run([r.bash, "-c", say + 'bash -c "$1" _ "$2"; exit $?', "_", say + 'bash -c "$1"; exit $?', say + "git commit -m deep; exit $?"],
                cwd=after, env=HUMAN, allowed=None, timeout=30)
    check(out.returncode == 0 and text(out).count("OWN caller") == 1, "under shells that name the runner: " + text(out)[-400:])
    # Another manager's folder: git did not run .git/hooks before the kit, so it does not run now.
    write(after / ".husky/pre-commit", "#!/bin/sh\necho OWN husky >&2\nexec bash .uak/githooks/pre-commit\n", 0o755)
    r.g(after, "config", "core.hooksPath", ".husky")
    out = t.commit(after, {"web/z.js": "6\n"})
    check(out.returncode == 0 and "OWN husky" in text(out) and "OWN caller" not in text(out), "husky's folder: " + text(out)[-500:])
    expect(not bad, "%d of them: %s" % (len(bad), " || ".join(bad)))
    return "%d ways" % (len(ways) + 1)


def a_failing_own_hook_stops_the_commit(t):
    r = t.r
    d = t.copy()
    at = head(r, d)
    out = t.commit(d, {"web/x.js": "own-stop\n"})
    expect(out.returncode != 0 and head(r, d) == at and "OWN pre-commit" in text(out), "pre-commit stops it: " + text(out)[-400:])
    expect("SECRET_SCAN" not in text(out), "the kit's part does not run after it: " + text(out)[-400:])
    run = lambda name, *a, env=None: r.run([r.bash, "-c", 'h=$1; shift; printf "" | bash "$h" "$@"', "_", ".uak/githooks/" + name, *a],
                                          cwd=d, env={**HUMAN, **(env or {})}, allowed=None)
    out = run("pre-commit")
    expect(out.returncode == 7, "with its own exit code: %d %s" % (out.returncode, text(out)[-300:]))
    out = t.commit(d, {"web/x.js": "fine\n"}, msg="own-stop")
    expect(out.returncode != 0 and head(r, d) == at and "OWN commit-msg" in text(out), "commit-msg stops it: " + text(out)[-400:])
    write(d / "m.txt", "own-stop\n")
    expect(run("commit-msg", "m.txt").returncode == 8, "commit-msg's own exit code")
    out = t.commit(d, {"web/x.js": "fine\n"})
    expect(out.returncode == 0, "and a good one passes: " + text(out)[-300:])
    out = t.push(d, "main:refs/heads/feat/x", env={"OWN_PUSH_STOP": "1"})
    expect(out.returncode != 0 and "OWN pre-push" in text(out), "pre-push stops the push: " + text(out)[-400:])
    expect(r.g(d.parent / "remote.git", "for-each-ref").stdout == "", "nothing reached the remote")
    expect(run("pre-push", "origin", "../remote.git", env={"OWN_PUSH_STOP": "1"}).returncode == 9, "pre-push's own exit code")
    return "7, 8, 9"


def doctor_fix_keeps_own_hooks_running(t):
    r = t.r
    d = t.copy(fix=False)
    expect(r.g(d, "config", "--get", "core.hooksPath", allowed=(1,)).stdout == "", "the adoption leaves the hooks path unset")
    hooks = {n: (d / ".git/hooks" / n).read_bytes() for n in HOOKS}
    out = r.run([r.bash, ".uak/bin/doctor", "--fix"], cwd=d, allowed=None)
    expect("core.hooksPath=.uak/githooks (fixed)" in text(out), "doctor --fix sets the kit's path: " + text(out)[-600:])
    out = t.commit(d, {"web/x.js": "1\n"})
    msg = text(out)
    expect(out.returncode == 0 and "OWN pre-commit" in msg and "OWN commit-msg" in msg and "SECRET_SCAN_PASS" in msg, "both run: " + msg[-500:])
    out = t.push(d, "main")
    expect(out.returncode == 0 and "OWN pre-push" in text(out) and head(r, d) in t.seen(), "the push, with its refs: " + text(out)[-400:])
    expect(r.g(d.parent / "remote.git", "rev-parse", "main").stdout.strip() == head(r, d), "the push arrived")
    expect({n: (d / ".git/hooks" / n).read_bytes() for n in HOOKS} == hooks, "no own hook was changed")
    return "both"


def outside_the_pilot_a_commit_on_main_passes(t):
    deep = {"web/server/x.js": "1\n"}
    if os.name != "nt":
        deep['web/é "q".js'] = "1\n"
    rows = [("Pilot-Paths: server/", False, {"web/x.js": "1\n"}),
            ("Pilot-Paths: server/", True, {"web/x.js": "1\n", "README.md": "# new\n", "server2/x.js": "1\n", "servers": "1\n"}),
            ("Pilot-Paths: server/", True, deep),
            ("- **Pilot-Paths:** `server/`, `README.md`", True, {"web/x.js": "1\n"}),
            ("Pilot-Paths: -", False, {"server/x.js": "1\n"}),      # no pilot was chosen: today's rule, and no task yet
            ("", False, {"server/x.js": "1\n"}),
            ("<!-- Pilot-Paths: server/ -->", False, {"server/x.js": "1\n"})]
    if os.name == "nt":   # the list is read by the same awk everywhere, and each row costs seconds there
        rows = rows[:4]
    for pilot, tasks, files in rows:
        d = t.copy(pilot=pilot, tasks=tasks)
        out = t.commit(d, files)
        expect(out.returncode == 0 and "SECRET_SCAN_PASS" in text(out), "%r tasks=%s %r passes: %s" % (pilot, tasks, sorted(files), text(out)[-400:]))
    return "%d rows" % len(rows)


def inside_the_pilot_the_main_checkout_rule_holds(t):
    r = t.r
    rows = [("Pilot-Paths: server/", False, {"server/x.js": "1\n"}),
            ("Pilot-Paths: server/", True, {"web/x.js": "1\n", "server/deep/x.js": "1\n"}),
            ("Pilot-Paths: web/, ./server", False, {"server/x.js": "1\n"}),
            ("- **Pilot-Paths:** `server/`\r", False, {"server/x.js": "1\n"}),
            ("Pilot-Paths: Server/", False, {"server/x.js": "1\n"}),      # letter case folds, as in Paths
            ("Pilot-Paths: server/", False, {"Server/y.js": "1\n"}),
            ("Pilot-Paths: server/index.js", False, {"server/index.js": "2\n"}),
            ("Pilot-Paths: -", True, {"web/x.js": "1\n"}),                # today's rule, once there is a task
            ("", True, {"web/x.js": "1\n"})]
    if os.name != "nt":
        rows.append(("Pilot-Paths: server/", False, {'server/é "q".js': "1\n"}))
    if os.name == "nt":   # the list is read by the same awk everywhere, and each row costs seconds there
        rows = rows[:4]
    for pilot, tasks, files in rows:
        d = t.copy(pilot=pilot, tasks=tasks)
        at = head(r, d)
        out = t.commit(d, files)
        expect(out.returncode != 0 and head(r, d) == at, "%r tasks=%s %r refused: %s" % (pilot, tasks, sorted(files), text(out)[-400:]))
        expect(WAY in text(out) and "wt new ID" in text(out) and "UAK_DIRECT_MAIN=1" in text(out), "with the way out: " + text(out)[-400:])
    # Out of a file inside: the removal counts. The kit's own files, a person's hotfix and a branch pass, as today.
    d = t.copy()
    r.g(d, "mv", "server/index.js", "web/index.js")
    expect(WAY in text(t.commit(d, {})), "a file moved out of the pilot is work inside it")
    r.g(d, "reset", "-q", "--hard")
    out = t.commit(d, {".uak/PROJECT.md": (d / ".uak/PROJECT.md").read_text(encoding="utf-8") + "\n"})
    expect(out.returncode == 0, "the kit's own files pass: " + text(out)[-300:])
    out = t.commit(d, {"server/x.js": "1\n"}, env={"UAK_DIRECT_MAIN": "1"})
    expect(out.returncode == 0, "a person's hotfix passes: " + text(out)[-300:])
    r.g(d, "checkout", "-q", "-b", "feat/x")
    expect(t.commit(d, {"server/x.js": "2\n"}).returncode == 0, "a branch passes")
    return "%d rows" % len(rows)


# (the PROJECT.md line, the reason the refusal gives): plan and claim cannot use these values, so the hook does not either.
UNUSABLE = [
    ("Pilot-Paths: ./", "is read by Paths as no path of the repository"),
    ("Pilot-Paths: server/**", "is a pattern"),
    ("Pilot-Paths: web/, /server/", "is read by Paths as no path of the repository"),
    ("Pilot-Paths: server/ # x", "holds a blank"),
    ("Pilot-Paths: .", "is read as the whole repository"),
    ("Pilot-Paths: /server/", "is read by Paths as no path of the repository"),
    ("Pilot-Paths: web/, server/**\r", "is a pattern"),
    ("Pilot-Paths: web/,", "it has an empty entry"),
    ("Pilot-Paths: web/, nowhere/", "does not exist in the base"),
    ("Pilot-Paths: web/, -", "stands among other entries"),
    ("Pilot-Paths:", "it is empty"),
    ("Pilot-Paths: \x1b[31mserver/", "holds a control character"),
]
USABLE = ["Pilot-Paths: server/", "Pilot-Paths: server/\r", "Pilot-Paths: server/ \t ", "- **Pilot-Paths:** server/  \r", "Pilot-Paths: `web/app.js`, `./Server`"]


def an_unusable_pilot_is_no_pilot(t):
    r = t.r
    d = t.copy(pilot="", tasks=True)
    r.g(d, "add", "-A")
    r.g(d, "commit", "-q", "--no-verify", "-m", "a task")
    at = head(r, d)
    project = (d / ".uak/PROJECT.md").read_bytes().decode("utf-8")
    bad = []
    nt = os.name == "nt"
    server, other = {"server/a.js": "1\n"}, {"web/other.js": "1\n"}

    def attempt(line, files, env=None):
        write(d / ".uak/PROJECT.md", project + line + "\n")
        out = t.commit(d, files, env=env)
        made = head(r, d) != at
        r.g(d, "reset", "-q", "--hard", at)
        return made, text(out)

    for line, why in UNUSABLE[:4] if nt else UNUSABLE:
        for files in (server,) if nt else (server, other):   # as with no key: refused everywhere, and it says why
            made, said = attempt(line, files, env={"UAK_AGENT": "agent-1"})
            told = [l for l in said.splitlines() if "Pilot-Paths" in l]
            if made or WAY not in said or len(told) != 1 or why not in told[0] or "\x1b" in said:
                bad.append("%r %r: made=%s %s" % (line, sorted(files), made, said[-500:]))
    for line in USABLE[1:4:2] if nt else USABLE:
        made, said = attempt(line, server)
        if made or WAY not in said or "Pilot-Paths" in said:
            bad.append("%r, inside: made=%s %s" % (line, made, said[-500:]))
        made, said = attempt(line, other)
        if not made or "Pilot-Paths" in said:
            bad.append("%r, outside: made=%s %s" % (line, made, said[-500:]))
    # With no task, no key and an unusable one are the same too: nothing is refused.
    (d / ".uak/TASKS.md").unlink()
    r.g(d, "add", "-A")
    r.g(d, "commit", "-q", "--no-verify", "-m", "no task")
    at = head(r, d)
    made, said = attempt("Pilot-Paths: server/**", server)
    if not made:
        bad.append("no task yet: " + said[-400:])
    # Letters beyond ASCII fold as Paths fold them, beside characters that mean something in Paths.
    if not nt:
        write(d / "módulo/a.js", "1\n")
        r.g(d, "add", "-A")
        r.g(d, "commit", "-q", "--no-verify", "-m", "a folder")
        at = head(r, d)
        for name, inside in (("módulo/b.js", True), ("MÓDULO/b.js", True), ("módulo/a, {b} #1 (x).js", True), ("módulos/b.js", False), ("web/módulo/b.js", False), ("web/é,módulo/b.js", False)):
            made, said = attempt("Pilot-Paths: Módulo/", {name: "1\n"})
            if made == inside:
                bad.append("%s: made=%s %s" % (name, made, said[-400:]))
    # What judges the value is missing: no pilot can be read, so the rule of no key, said.
    write(d / ".uak/TASKS.md", "# TASKS\n\n## APP-001 · The first task\n")
    r.g(d, "add", "-A")
    r.g(d, "rm", "-q", "--cached", ".uak/bin/lib/plan.sh")
    (d / ".uak/bin/lib/plan.sh").unlink()
    r.g(d, "commit", "-q", "--no-verify", "-m", "no plan.sh")
    at = head(r, d)
    made, said = attempt("Pilot-Paths: server/", other)
    if made or "it could not be read here" not in said:
        bad.append("no plan.sh: made=%s %s" % (made, said[-400:]))
    expect(not bad, "%d of them: %s" % (len(bad), " || ".join(bad)))
    return "%d unusable, %d usable" % (len(UNUSABLE), len(USABLE))


def the_kits_checks_are_unchanged(t):
    r = t.r
    d = t.copy(tasks=True)   # pre-push reads an agent's push only in a project with a .uak/TASKS.md (an adopted one has none)
    at = head(r, d)
    key = "AKIA" + "Q7ZP4M2X" + "9KD3VT6W"
    out = t.commit(d, {"web/k.js": 'const k = "%s"\n' % key})
    expect(out.returncode != 0 and head(r, d) == at and "OWN pre-commit" in text(out), "a key outside the pilot is refused, after the own hook: " + text(out)[-400:])
    r.g(d, "rm", "-q", "-f", "web/k.js")
    line = "Co-authored-by: Cur" + "sor <cursoragent@cur" + "sor.com>"
    out = t.commit(d, {"web/x.js": "1\n"}, msg="work\n\n" + line)
    expect(out.returncode != 0 and head(r, d) == at and "OWN commit-msg" in text(out), "the AI line is refused: " + text(out)[-400:])
    expect(t.commit(d, {"web/x.js": "1\n"}).returncode == 0, "a plain message passes")
    expect(t.push(d, "main").returncode == 0, "a person's first push")
    t.commit(d, {"web/x.js": "2\n"})
    out = t.push(d, "main", env={"UAK_AGENT": "agent-1"})
    expect(out.returncode != 0 and "OWN pre-push" in text(out) and "merge gate" in text(out), "an agent's push to main is refused: " + text(out)[-400:])
    expect(t.push(d, "main:refs/heads/claims", env={"UAK_AGENT": "agent-1"}).returncode != 0, "and to claims")
    t.commit(d, {"web/x.js": "3\n"}, msg="work\n\n" + line, args=("--no-verify",))
    out = t.push(d, "main:refs/heads/feat/y")
    expect(out.returncode != 0 and "AI tool" in text(out), "pre-push reads the messages: " + text(out)[-400:])
    # A check of the kit that cannot run is no pass: the commit is refused, in the pilot and outside it, as today.
    for rel in (".uak/bin/secret-scan", ".uak/bin/lib/trailers.sh"):
        d = t.copy()
        write(d / rel, "if then (\n", 0o755)
        at = head(r, d)
        out = t.commit(d, {"web/x.js": "1\n"})
        expect(out.returncode != 0 and head(r, d) == at and "OWN pre-commit" in text(out), "%s broken: refused, as today: %s" % (rel, text(out)[-400:]))
    # The runner itself missing or damaged: the commit is not stopped, and what did not run is said.
    lib = ".uak/bin/lib/own-hooks.sh"
    d = t.copy()
    expect((d / lib).is_file(), "the kit installs lib/own-hooks.sh")
    (d / lib).unlink()
    for state in ("missing", "damaged"):
        out = t.commit(d, {"web/x.js": state})
        expect(out.returncode == 0 and "own-hooks.sh is missing or damaged" in text(out) and "OWN" not in text(out), "%s, said: %s" % (state, text(out)[-400:]))
        write(d / lib, "<<<<<<< ours\nif then (\n")
    return "unchanged"


TESTS = [own_hooks_run_before_the_kits, every_own_hook_git_runs_is_run, a_way_back_to_the_kits_hook_ends,
         a_failing_own_hook_stops_the_commit, doctor_fix_keeps_own_hooks_running,
         outside_the_pilot_a_commit_on_main_passes, inside_the_pilot_the_main_checkout_rule_holds,
         an_unusable_pilot_is_no_pilot, the_kits_checks_are_unchanged]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    fails = 0
    with tempfile.TemporaryDirectory(prefix="uak-hooks-chain-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp).resolve(), resolve_binary("bash"), resolve_binary("git"))
        team = Team(runner)
        for test in TESTS:
            if args.case and test.__name__ not in args.case:
                continue
            started = time.monotonic()
            try:
                note = test(team)
                print("PASS %s (%s, %.2fs)" % (test.__name__, note, time.monotonic() - started))
            except Exception as exc:  # noqa: BLE001
                fails += 1
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:2500]))
    print("HOOKS_CHAIN_OWN_RESULT %s failed=%d" % ("PASS" if not fails else "FAIL", fails))
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
