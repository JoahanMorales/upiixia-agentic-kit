#!/usr/bin/env python3
"""Follow-up of UAK-339 (the kit's git hooks beside the team's own): what its reviews found. Real git, local bare remotes, a
small project with the kit's folders copied in (no installer), `core.hooksPath=.uak/githooks` as doctor --fix sets it.
Each part below stands alone: the cases of a part go red without its change and need no other part."""
import argparse
import os
import re
import shutil
import sys
import tempfile
import time
from pathlib import Path

from test_hack import Runner, expect, resolve_binary
from test_hooks_chain_own import HUMAN, OWN, WAY, head, text, write

TESTS = []
AGENT = {"UAK_AGENT": "agent-1", "UAK_DIRECT_MAIN": "", "UAK_BASE": ""}


def case(test):
    TESTS.append(test)
    return test


class World:
    """`plain`: the team's project. `kit`: the same with the kit. Each made once and copied per case."""

    def __init__(self, r):
        self.r, self.n = r, 0
        self.log = r.scratch / "own.log"
        r.env["OWN_LOG"] = str(self.log)
        self.plain = d = r.scratch / "plain"
        d.mkdir()
        r.g(d, "init", "-q", "-b", "main")
        for rel in ("README.md", "server/index.js", "web/app.js"):
            write(d / rel, "1\n")
        r.g(d, "add", "-A")
        r.g(d, "commit", "-q", "-m", "the team's")
        self.kit = r.scratch / "kit"
        shutil.copytree(d, self.kit, symlinks=True)
        for part in ("bin", "settings"):
            shutil.copytree(r.package / ".uak" / part, self.kit / ".uak" / part)
        shutil.copytree(r.package / ".githooks", self.kit / ".uak/githooks")
        write(self.kit / ".uak/PROJECT.md", "# PROJECT\n\nMode: sprint\n")
        r.g(self.kit, "add", "-A")
        r.g(self.kit, "commit", "-q", "-m", "the kit")
        r.g(self.kit, "config", "core.hooksPath", ".uak/githooks")

    def copy(self, kind="kit", project="", tasks=False):
        self.n += 1
        base = self.r.scratch / ("w%d é" % self.n)
        d = base / "app"
        shutil.copytree(getattr(self, kind), d, symlinks=True)
        self.r.g(base, "init", "-q", "--bare", "-b", "main", str(base / "remote.git"))
        self.r.g(d, "remote", "add", "origin", "../remote.git")
        if project:
            write(d / ".uak/PROJECT.md", "# PROJECT\n\nMode: sprint\n" + project + "\n")
        if tasks:
            write(d / ".uak/TASKS.md", "# TASKS\n\n## APP-001 · The first task\n")
        return d

    def own(self, d, name, body):
        write(d / ".git/hooks" / name, "#!/bin/sh\n" + body, 0o755)

    def git(self, d, *args, env=None, timeout=60):
        return self.r.run([self.r.git, *args], cwd=d, env={**HUMAN, **(env or {})}, allowed=None, timeout=timeout)

    def commit(self, d, files, env=None):
        for rel, body in files.items():
            write(d / rel, body)
            self.r.g(d, "add", "--", rel)
        return self.git(d, "commit", "-m", "a change", env=env)


# ---------------------------------------------------------------------------------------------------------------------
# Part 1. The refusal on the base holds when the pilot is very long, or when its files cannot be listed.
# ---------------------------------------------------------------------------------------------------------------------

@case
def a_very_long_pilot_never_opens_the_base(w):
    """2026-12-25: a value of 135 KB took 132 s, then the list of its entries was too long for a command line (exit 126) and
    the commit on main passed. Past the bound it is not judged: with a task or with none, product files are refused."""
    r, bad = w.r, []
    entry = "server/index.js,"
    rows = [("many short entries", "web," * 200 + "server/", "201 entries"), ("one long name", "server/" + "a" * 4000, "bytes long"),
            ("135 KB", entry * 8500 + "server/", "bytes long")]
    for what, value, why in rows:
        for tasks in (False, True):
            if bad and what == "135 KB":
                break   # without the bound this one takes minutes
            d = w.copy(project="- **Pilot-Paths:** " + value, tasks=tasks)
            at, t0 = head(r, d), time.monotonic()
            out = w.commit(d, {"server/x.js": "1\n"})
            took, said = time.monotonic() - t0, text(out)
            told = [l for l in said.splitlines() if "Pilot-Paths" in l]
            if out.returncode == 0 or head(r, d) != at or WAY not in said:
                bad.append("%s, tasks=%s: the commit was made: %s" % (what, tasks, said[-300:]))
            elif len(told) != 1 or why not in told[0] or len(told[0]) > 400:
                bad.append("%s, tasks=%s: it says why, in one short line: %r" % (what, tasks, [l[:300] for l in told]))
            if took > 20:
                bad.append("%s, tasks=%s: %.0f s" % (what, tasks, took))
    # A person's own way out, and the line itself can be mended on main.
    d = w.copy(project="Pilot-Paths: " + rows[0][1], tasks=True)
    out = w.commit(d, {"server/x.js": "1\n"}, env={"UAK_DIRECT_MAIN": "1"})
    bad += [] if out.returncode == 0 else ["a person's hotfix passes: " + text(out)[-300:]]
    out = w.commit(d, {".uak/PROJECT.md": "# PROJECT\n\nPilot-Paths: server/\n"})
    bad += [] if out.returncode == 0 else ["the line is mended on main: " + text(out)[-300:]]
    # At the bound the pilot is a pilot: 100 entries, inside refused and outside passes.
    d = w.copy(project="Pilot-Paths: " + "server/," * 99 + "server/")
    out = w.commit(d, {"web/x.js": "1\n"})
    bad += [] if out.returncode == 0 else ["100 entries, outside them: " + text(out)[-300:]]
    out = w.commit(d, {"server/x.js": "1\n"})
    bad += [] if out.returncode != 0 and "Pilot-Paths" not in text(out) else ["100 entries, inside them: " + text(out)[-300:]]
    # The measure itself fails (its awk): the pilot is unusable and that is said, so with a task the whole repository is refused.
    # Not on Windows: git puts its own usr/bin, with its awk, before the stand-in.
    real = shutil.which("awk", path=r.env.get("PATH", os.environ["PATH"]))
    if os.name != "nt" and real:
        write(r.scratch / "noawk/awk", "#!/bin/sh\ncase \"$*\" in *'a commit reads at most'*) exit 2;; esac\nexec '%s' \"$@\"\n" % real, 0o755)
        d = w.copy(project="Pilot-Paths: server/", tasks=True)
        at = head(r, d)
        out = w.commit(d, {"web/x.js": "1\n"}, env={"PATH": str(r.scratch / "noawk") + os.pathsep + r.env.get("PATH", os.environ["PATH"])})
        if out.returncode == 0 or head(r, d) != at or WAY not in text(out) or "could not be read here" not in text(out):
            bad.append("awk fails: %s" % text(out)[-300:])
    expect(not bad, "%d of them: %s" % (len(bad), " || ".join(bad)))
    return "%d values" % (len(rows) + 1)


@case
def thousands_of_staged_files_are_refused_as_one(w):
    """A list of staged files past 128 KB, names beyond ASCII among them; and a list that cannot be made is no empty list."""
    d = w.copy(project="Pilot-Paths: server/")
    at = head(w.r, d)
    many = 300 if os.name == "nt" else 3000
    for i in range(many):
        write(d / "web" / ("a_long_name_that_fills_the_list_of_staged_files_%s%d.js" % ("" if i % 2 else "é", i)), "1\n")
    write(d / "server/zz.js", "1\n")
    w.r.g(d, "add", "-A")
    out = w.git(d, "commit", "-m", "many")
    expect(out.returncode != 0 and head(w.r, d) == at and WAY in text(out), "one of %d is inside: %s" % (many, text(out)[-400:]))
    w.r.g(d, "rm", "-q", "-f", "server/zz.js")
    out = w.git(d, "commit", "-m", "many")
    expect(out.returncode == 0, "none of %d is inside: %s" % (many, text(out)[-400:]))
    # The part that lists the files inside the pilot stops: refused, as when it lists one.
    lib = d / ".uak/bin/lib/own-hooks.sh"
    write(lib, lib.read_text(encoding="utf-8").replace("\n", "\n[ \"${1:-}\" != staged ] || exit 126\n", 1))
    at = head(w.r, d)
    out = w.commit(d, {"server/x.js": "1\n"})
    expect(out.returncode != 0 and head(w.r, d) == at and WAY in text(out), "no list, no commit on the base: " + text(out)[-400:])
    # git itself cannot list them (a setting that only its diff reads), with a pilot and without one: the same.
    for project, tasks in (("Pilot-Paths: server/", False), ("", True)):
        d = w.copy(project=project, tasks=tasks)
        write(d / "server/x.js", "1\n")
        w.r.g(d, "add", "server/x.js")
        w.r.g(d, "config", "diff.orderFile", "no/such/file")
        out = w.r.run([w.r.bash, ".uak/githooks/pre-commit"], cwd=d, env=HUMAN, allowed=None)
        expect(out.returncode != 0 and WAY in text(out), "git lists nothing, pilot %r: %d %s" % (project, out.returncode, text(out)[-400:]))
    return "%d files" % many


# ---------------------------------------------------------------------------------------------------------------------
# Part 2. The team's hooks of every other name.
# ---------------------------------------------------------------------------------------------------------------------

# Every hook a person's own git command runs in a checkout, but for the kit's three. Left out, each with its reason:
# reference-transaction and post-index-change (some runs for each git command, `git status` too: a slower git for all),
# the ones of a repository that receives pushes and sendemail-validate and p4-* (see the task's text).
OTHERS = ("applypatch-msg", "pre-applypatch", "post-applypatch", "pre-merge-commit", "prepare-commit-msg", "post-commit",
          "pre-rebase", "post-checkout", "post-merge", "post-rewrite", "pre-auto-gc")


def everyday(w, d):
    """One run of git's own commands that starts every hook of OTHERS; what the own hooks wrote down, without what differs
    between two copies (commits, folder)."""
    w.log.write_text("", encoding="utf-8")
    said = []

    def git(*args):
        out = w.git(d, *args)
        said.append(text(out))
        expect(out.returncode == 0, "git %s passes in %s: %s" % (" ".join(args), d.parent.name, text(out)[-500:]))

    def change(rel):
        write(d / rel, rel + "\n")
        git("add", rel)
        git("commit", "-q", "-m", rel)

    change("a.txt")
    git("commit", "-q", "--amend", "-m", "a again")
    git("checkout", "-q", "-b", "side")
    change("b.txt")
    git("checkout", "-q", "main")
    git("merge", "-q", "--no-ff", "-m", "merged", "side")
    git("checkout", "-q", "-b", "late", "HEAD~1")
    change("c.txt")
    git("rebase", "-q", "main")
    git("format-patch", "-q", "-1", "-o", "../patches")
    git("checkout", "-q", "main")
    git("am", "-q", "../patches/0001-c.txt.patch")
    git("repack", "-q")
    change("d.txt")
    git("repack", "-q")
    git("-c", "gc.autoPackLimit=1", "-c", "gc.autoDetach=false", "gc", "--auto", "--quiet")
    seen = re.sub(r"\b[0-9a-f]{40}\b", "SHA", w.log.read_text(encoding="utf-8"))
    return re.sub(r"[^\s'<]*/w\d+ é/", "@/", seen), "".join(said)


@case
def every_other_own_hook_runs_as_git_runs_it(w):
    """Seen 2026-12-25: with core.hooksPath at the kit's folder, git ran none of these and nobody said so (Git LFS keeps
    three of them). Each now gets what git gives it: arguments, standard input, folder, $0, GIT_* variables, once."""
    got = []
    for kind in ("plain", "kit"):
        d = w.copy(kind)
        for name in OTHERS:
            write(d / ".git/hooks" / name, OWN % {"name": name, "body": "exit 0"}, 0o755)
        got.append(everyday(w, d)[0])
    ran = [set(re.findall(r"^hook (\S+) ", g, re.M)) for g in got]
    expect(ran[0] == set(OTHERS), "without the kit git runs them all: not %s" % sorted(set(OTHERS) - ran[0]))
    expect(ran[1] == ran[0], "with the kit these do not run: %s" % sorted(ran[0] - ran[1]))
    if got[0] != got[1]:
        a, b = got[0].splitlines(), got[1].splitlines()
        i = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
        expect(False, "the same with the kit; the first difference:\n%s\n--- with the kit\n%s" % ("\n".join(a[max(0, i - 4):i + 3]), "\n".join(b[max(0, i - 4):i + 3])))
    return "%d hooks, %d runs" % (len(OTHERS), got[1].count("\nhook ") + 1)


@case
def another_own_hook_ends_as_it_ends(w):
    """Its exit code is the hook's; one with no executable bit, a sample or none at all is nothing, without a word."""
    r, bad = w.r, []
    d = w.copy()
    run = lambda name: r.run([r.bash, "-c", 'printf "in\\n" | "$1" one "two 2"', "_", ".uak/githooks/" + name], cwd=d, env=HUMAN, allowed=None)
    quiet = lambda out: out.returncode == 0 and text(out) == ""
    for i, name in enumerate(OTHERS):
        expect((d / ".uak/githooks" / name).is_file(), "the kit has a %s" % name)
        bad += [] if quiet(run(name)) else ["%s with none of the team's: %s" % (name, text(run(name))[-200:])]
        w.own(d, name, "echo \"OWN $# $2 $(cat)\"\nexit %d\n" % (20 + i))
        out = run(name)
        bad += [] if out.returncode == 20 + i and text(out) == "OWN 2 two 2 in\n" else ["%s: %d %r" % (name, out.returncode, text(out)[-200:])]
    if os.name != "nt":
        (d / ".git/hooks/post-merge").chmod(0o644)
        bad += [] if quiet(run("post-merge")) else ["no executable bit: " + text(run("post-merge"))[-200:]]
    # In git's own hands: a failing one stops what git lets it stop.
    out = w.commit(d, {"x.txt": "1\n"})
    bad += [] if out.returncode != 0 and "OWN 2 message" in text(out) else ["prepare-commit-msg stops a commit: " + text(out)[-300:]]
    r.g(d, "reset", "-q", "--hard")
    out = w.git(d, "rebase", "--force-rebase", "HEAD~1")
    bad += [] if out.returncode != 0 and "pre-rebase hook refused" in text(out) else ["pre-rebase stops a rebase: " + text(out)[-300:]]
    # The kit's runner is missing or damaged: said, and nobody is stopped. With no own hook there is nothing to say.
    lib = d / ".uak/bin/lib/own-hooks.sh"
    for state in ("damaged", "missing"):
        write(lib, "if then (\n") if state == "damaged" else lib.unlink()
        out = run("post-commit")
        bad += [] if out.returncode == 0 and "OWN" not in text(out) and text(out).count("\n") == 1 and "own-hooks.sh is missing or damaged" in text(out) \
            else ["%s runner: %d %s" % (state, out.returncode, text(out)[-300:])]
        (d / ".git/hooks/post-commit").rename(d / ".git/hooks/post-commit.off")
        bad += [] if quiet(run("post-commit")) else ["%s runner, no own hook: %s" % (state, text(run("post-commit"))[-200:])]
        (d / ".git/hooks/post-commit.off").rename(d / ".git/hooks/post-commit")
    expect(not bad, "%d of them: %s" % (len(bad), " || ".join(bad)))
    return "%d exit codes" % len(OTHERS)


@case
def a_new_worktree_runs_the_own_post_checkout(w):
    """`git worktree add` (as `wt new`) starts post-checkout in the NEW folder, with the absolute path of the hook where the
    command ran: the kit's folder of another checkout, and none here when the branch is older than the kit."""
    r, bad = w.r, []
    for kind in ("plain", "kit"):
        d = w.copy(kind)
        r.g(d, "branch", "old", r.g(d, "rev-list", "--max-parents=0", "HEAD").stdout.strip())
        w.own(d, "post-checkout", "echo \"OWN $# $3 $(pwd -P)\" >&2\n")
        for what, cwd, args in (("from the main checkout", d, ("-b", "one", "../one")), ("from a worktree", d.parent / "one", ("-b", "two", "../two")),
                                ("on a branch without the kit", d, ("../old", "old"))):
            out = w.git(cwd, "worktree", "add", "-q", *args)
            here = [l for l in text(out).splitlines() if l.startswith("OWN")]
            name = [a for a in args if a.startswith("../")][0][2:]
            if out.returncode != 0 or len(here) != 1 or not here[0].startswith("OWN 3 1 ") or not here[0].endswith(name):
                bad.append("%s, %s: %d %s" % (kind, what, out.returncode, text(out)[-300:]))
    expect(not bad, "%d of them: %s" % (len(bad), " || ".join(bad)))
    return "3 worktrees"


@case
def a_way_back_to_a_thin_hook_ends(w):
    """An own hook that is a copy of the kit's, or calls it, or starts git again for the same name: it runs once. Each stops
    by itself at the sixth call."""
    r = w.r
    d = w.copy()
    stop = "echo x >> \"$(git rev-parse --git-common-dir)/calls\"\n[ \"$(wc -l < .git/calls)\" -le 5 ] || exit 1\n"
    bad = []
    expect((d / ".uak/githooks/post-commit").is_file(), "the kit has a post-commit")
    for what, body, calls in (("calls the kit's", stop + "exec sh .uak/githooks/post-commit\n", 1),
                              ("commits again", stop + "git commit -q --allow-empty -m again\n", 1),
                              ("a copy of the kit's", None, 0)):
        (d / ".git/calls").unlink(missing_ok=True)
        if body is None:
            write(d / ".git/hooks/post-commit", (d / ".uak/githooks/post-commit").read_bytes().decode("utf-8"), 0o755)
        else:
            w.own(d, "post-commit", body)
        out = w.git(d, "commit", "-q", "--allow-empty", "-m", what, timeout=30)
        got = (d / ".git/calls").read_text(encoding="utf-8").count("x") if (d / ".git/calls").exists() else 0
        if out.returncode != 0 or got != calls or "missing or damaged" in text(out):
            bad.append("%s: %d calls, %s" % (what, got, text(out)[-300:]))
    expect(not bad, "%d of them: %s" % (len(bad), " || ".join(bad)))
    return "3 ways"


@case
def the_thin_hooks_are_one_text(w):
    """One file under eleven names, executable, here and in this repository's own .githooks (test_root_hook_shims)."""
    package = w.r.package
    first = (package / ".githooks/post-commit")
    expect(first.is_file(), "the kit has a post-commit")
    names = sorted(p.name for p in (package / ".githooks").iterdir() if p.is_file())
    expect(names == sorted(OTHERS + ("pre-commit", "commit-msg", "pre-push")), "the kit's hooks: %s" % names)
    same = first.read_bytes()
    root = package.parent / ".githooks"
    for folder in [package / ".githooks"] + ([root] if root.is_dir() else []):
        for name in OTHERS:
            f = folder / name
            expect(f.is_file() and f.read_bytes() == same, "%s is the same text" % f)
            expect(os.name == "nt" or os.access(str(f), os.X_OK), "%s is executable" % f)
    return "%d files" % len(OTHERS)


@case
def an_update_keeps_a_hook_already_in_the_kits_folder(w):
    """A tool that asks git for the hooks folder (Git LFS) may have put a post-checkout in .uak/githooks, where git ran it.
    `install.sh --update` keeps it and says so; it brings the other names, and the kit's own three as always."""
    r = w.r
    d = r.scratch / "updated"
    shutil.copytree(w.plain, d, symlinks=True)
    install = lambda *a: r.run([r.bash, str(r.package.parent / "install.sh"), *a, str(d)], cwd=r.scratch, allowed=None, timeout=240)
    out = install("--mode", "sprint")
    expect(out.returncode == 0, "the install: " + text(out)[-400:])
    mine = "#!/bin/sh\necho OWN lfs >&2\n"
    write(d / ".uak/githooks/post-checkout", mine, 0o755)
    write(d / ".uak/githooks/pre-push", mine, 0o755)
    (d / ".uak/githooks/post-merge").unlink(missing_ok=True)
    out = install("--update", "--mode", "sprint")
    kits = lambda name: (d / ".uak/githooks" / name).is_file() and (d / ".uak/githooks" / name).read_bytes() == (r.package / ".githooks" / name).read_bytes()
    expect(out.returncode == 0 and (d / ".uak/githooks/post-checkout").read_bytes() == mine.encode(), "the team's is kept: " + text(out)[-400:])
    expect([l for l in text(out).splitlines() if ".uak/githooks/post-checkout" in l and "kept" in l], "and it is said: " + text(out)[-600:])
    expect(kits("post-merge") and kits("post-commit") and kits("pre-push"), "the kit's others are there, pre-push the kit's again")
    expect(text(w.git(d, "checkout", "-q", "-b", "x")).count("OWN lfs") == 1, "and git runs it")
    return "kept"


# ---------------------------------------------------------------------------------------------------------------------
# Part 4. An agent's push before the first task, and to claims-box.
# ---------------------------------------------------------------------------------------------------------------------

@case
def before_the_first_task_an_agent_does_not_push_the_base(w):
    """Without .uak/TASKS.md the hook ended before it looked at who pushes: an agent's script pushed main in a new project."""
    r = w.r
    d = w.copy()
    at = lambda ref: w.git(d.parent / "remote.git", "rev-parse", "-q", "--verify", "refs/heads/" + ref).stdout.strip()
    expect(not (d / ".uak/TASKS.md").exists(), "no backlog")
    out = w.git(d, "push", "origin", "main", env=AGENT)
    expect(out.returncode == 0 and at("main") == head(r, d), "the first push of a new project makes the base, an agent's too: " + text(out)[-300:])
    first = head(r, d)
    expect(w.commit(d, {"web/x.js": "1\n"}).returncode == 0, "a commit")
    out = w.git(d, "push", "origin", "main", env=AGENT)
    expect(out.returncode != 0 and at("main") == first, "an agent's next push of the base is refused: " + text(out)[-300:])
    expect("before the first task" in text(out) and "UAK_DIRECT_MAIN=1 git push origin main" in text(out), "with a person's way: " + text(out)[-500:])
    out = w.git(d, "push", "origin", ":main", env=AGENT)
    expect(out.returncode != 0 and at("main") == first, "nor deletes it: " + text(out)[-300:])
    expect(w.git(d, "push", "origin", "HEAD:refs/heads/claims", env=AGENT).returncode != 0 and not at("claims"), "nor makes claims")
    expect(w.git(d, "push", "origin", "HEAD:refs/heads/feat/x", env=AGENT).returncode == 0, "a branch of its own passes")
    for what, env in (("no identity", {}), ("a person who says so", {"UAK_AGENT": "agent-1", "UAK_DIRECT_MAIN": "1"})):
        expect(w.commit(d, {"web/x.js": what}).returncode == 0, "a commit")
        out = w.git(d, "push", "origin", "main", env=env)
        expect(out.returncode == 0 and at("main") == head(r, d), "%s pushes the base: %s" % (what, text(out)[-300:]))
    # A project whose guard is not there (a half install) is stopped by nothing here, as before.
    (d / ".uak/bin/guard").unlink()
    write(d / "web/x.js", "4\n")
    r.g(d, "commit", "-q", "-a", "--no-verify", "-m", "no guard")
    expect(w.git(d, "push", "origin", "main", env=AGENT).returncode == 0, "no guard, no check")
    return "refused"


@case
def an_agent_does_not_push_claims_box(w):
    """UAK-443's branch of the black box, the ledger and the tokens: bb and tokens push it from a repository of their own."""
    r = w.r
    d = w.copy(tasks=True)
    at = lambda ref: w.git(d.parent / "remote.git", "rev-parse", "-q", "--verify", "refs/heads/" + ref).stdout.strip()
    box = "HEAD:refs/heads/claims-box"
    out = w.git(d, "push", "origin", box, env=AGENT)
    expect(out.returncode != 0 and not at("claims-box") and "refs/heads/claims-box refused" in text(out), "it does not make it: " + text(out)[-300:])
    expect(w.git(d, "push", "origin", box + "es", env=AGENT).returncode == 0, "another name passes")
    expect(w.git(d, "push", "origin", box).returncode == 0 and at("claims-box") == head(r, d), "a person makes it")
    was = head(r, d)
    r.g(d, "commit", "-q", "--allow-empty", "--no-verify", "-m", "more")
    for spec in (box, ":claims-box"):
        out = w.git(d, "push", "origin", spec, env=AGENT)
        expect(out.returncode != 0 and at("claims-box") == was, "%s: %s" % (spec, text(out)[-300:]))
    out = w.git(d, "push", "origin", box, env={"UAK_AGENT": "agent-1", "UAK_DIRECT_MAIN": "1"})
    expect(out.returncode == 0 and at("claims-box") == head(r, d), "a person's way out: " + text(out)[-300:])
    return "made, moved, deleted"


# ---------------------------------------------------------------------------------------------------------------------
# Part 5. A push inside the team's pre-push.
# ---------------------------------------------------------------------------------------------------------------------

@case
def a_push_inside_the_own_pre_push_is_said(w):
    """The own pre-push that pushes to a mirror does not run again for that push (UAK-339: no endless chain): one line says
    so. With the environment cleared it runs twice (the second push then finds the branch made). The own hook that hands
    its push on to the kit's is the usual way, and there nothing is said. Each stops by itself at the sixth call."""
    r, bad = w.r, []
    line = "is not run again for this push"
    stop = "echo x >> .git/calls\n[ \"$(wc -l < .git/calls)\" -le 5 ] || exit 1\n"
    clear = 'env -i PATH="$PATH" HOME="$HOME" SYSTEMROOT="${SYSTEMROOT:-}" TMP="${TMP:-/tmp}" TEMP="${TEMP:-/tmp}" '
    rows = [("a mirror", stop + "git push -q mirror HEAD:refs/heads/copy\n", 1, 1, "copy"),
            ("the same remote, another branch", stop + "git push -q origin HEAD:refs/heads/copy\n", 1, 1, "copy"),
            ("hands on its input", stop + 'exec bash .uak/githooks/pre-push "$@"\n', 1, 0, None),
            ("reads and hands on", stop + 'refs=$(cat)\nprintf "%s\\n" "$refs" | bash .uak/githooks/pre-push "$@"\n', 1, 0, None),
            ("a mirror, a cleared environment", stop + clear + "git push -q mirror HEAD:refs/heads/copy\nexit 0\n", 2, 1, "copy"),
            ("a plain one", stop + "cat > /dev/null\n", 1, 0, None)]
    if os.name == "nt":   # git.exe is no process of Git Bash's list, so the runner cannot count the chain through it (a limit
        rows = [row for row in rows if "cleared" not in row[0]]   # written in own-hooks.sh; CI, 2026-12-25: six calls)
    for what, body, calls, lines, ref in rows:
        d = w.copy()
        r.g(d.parent, "init", "-q", "--bare", "-b", "main", str(d.parent / "mirror.git"))
        r.g(d, "remote", "add", "mirror", "../mirror.git")
        w.own(d, "pre-push", body)
        out = w.git(d, "push", "-q", "origin", "main", timeout=30)
        said = [l for l in text(out).splitlines() if line in l]
        ran = (d / ".git/calls").read_text(encoding="utf-8").count("x") if (d / ".git/calls").exists() else 0
        if out.returncode != 0 or ran != calls or len(said) != lines or not all(l.startswith("pre-push: ") for l in said):
            bad.append("%s: exit %d, %d calls, %d lines: %s" % (what, out.returncode, ran, len(said), text(out)[-400:]))
        if ref:
            where = "origin" if "same remote" in what else "mirror"
            if w.git(d, "ls-remote", "--exit-code", where, "refs/heads/" + ref).returncode != 0:
                bad.append("%s: the inner push arrived" % what)
    # A push from the own hook in ANOTHER repository runs that one's own hook: nothing is left out, nothing said.
    d, other = w.copy(), w.copy()
    w.own(other, "pre-push", "echo OWN other >&2\n")
    w.own(d, "pre-push", stop + "unset GIT_DIR\ncd ../../%s/app && git push -q origin main\n" % other.parent.name.replace(" ", "\\ "))
    out = w.git(d, "push", "-q", "origin", "main", timeout=30)
    if out.returncode != 0 or text(out).count("OWN other") != 1 or line in text(out):
        bad.append("another repository: %s" % text(out)[-400:])
    expect(not bad, "%d of them: %s" % (len(bad), " || ".join(bad)))
    return "%d ways" % (len(rows) + 1)


# ---------------------------------------------------------------------------------------------------------------------
# Part 6. The kit's own look at the remote runs no hook.
# ---------------------------------------------------------------------------------------------------------------------


@case
def doctor_asks_the_remote_and_runs_no_hook(w):
    """Seen 2026-12-25 (UAK-347): doctor's `git push --dry-run` ran the team's pre-push: its whole suite at every start, and
    a red one was told as "push rejected in dry-run", though the remote takes pushes."""
    r = w.r
    d = w.copy()
    push = lambda: [l for l in w.r.run([r.bash, ".uak/bin/doctor"], cwd=d, env=HUMAN, allowed=None).stdout.splitlines() if "dry-run" in l]
    w.own(d, "pre-push", "echo ran >> .git/calls\nexit 1\n")
    for path in (".uak/githooks", None):   # through the kit's hook, and as git's own
        if path is None:
            r.g(d, "config", "--unset", "core.hooksPath")
        said = push()
        expect(len(said) == 1 and said[0].startswith("OK") and "push allowed" in said[0], "%s: the remote takes pushes: %s" % (path, said))
        expect(not (d / ".git/calls").exists(), "%s: the team's pre-push did not run" % path)
    expect(w.git(d, "ls-remote", "--heads", "origin").stdout == "", "nothing was pushed")
    expect(w.git(d, "push", "-q", "origin", "main").returncode != 0 and (d / ".git/calls").exists(), "a real push still runs it")
    r.g(d, "remote", "set-url", "origin", "../nowhere.git")
    said = push()
    expect(len(said) == 1 and said[0].startswith("FAIL"), "a remote that takes none is still said: %s" % said)
    return "none"


# ---------------------------------------------------------------------------------------------------------------------


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    fails = 0
    with tempfile.TemporaryDirectory(prefix="uak-hooks-more-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp).resolve(), resolve_binary("bash"), resolve_binary("git"))
        world = World(runner)
        for test in TESTS:
            if args.case and test.__name__ not in args.case:
                continue
            started = time.monotonic()
            try:
                note = test(world)
                print("PASS %s (%s, %.2fs)" % (test.__name__, note, time.monotonic() - started))
            except Exception as exc:  # noqa: BLE001
                fails += 1
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:2500]))
    print("HOOKS_FOLLOW_UP_RESULT %s failed=%d" % ("PASS" if not fails else "FAIL", fails))
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
