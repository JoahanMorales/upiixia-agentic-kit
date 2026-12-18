#!/usr/bin/env python3
"""UAK-356: IDEA.md is a planning file, like the backlog and the harness files: once the plan has tasks, a commit of it on
main in the main checkout passes the pre-commit hook. Why (note of 2026-12-12, v6.13, played again on 2026-12-15 on main
0349420): the hook refused it with "main takes work through tasks", so a reviewer's fixes to the idea could not reach main
without a human override. Everything else the guard does stays as it was: a commit that holds any other file is refused
with the same sentence, a file only named like IDEA.md is another file, only the index counts, and merges, a project
without tasks and the UAK_DIRECT_MAIN override take the paths they took. The sprint rule that a rename after T-50% needs a
human `uak decision` is a rule of the mode (modes/sprint.md), not of the hook, and is not read here.

Every case runs the package's real kit/.githooks/pre-commit through `git commit` in a throwaway repository of its own:
HOME and the global Git config are empty files under the test's temporary folder, no GIT_* or UAK_* variable of the
caller reaches it, and odd names (a newline, a trailing space, another case) are written straight into the index, so the
cases are the same on every file system."""
import argparse
import os
import re
import shutil
import stat
import tempfile
import time
from pathlib import Path
import subprocess

from test_hack import expect, resolve_binary

SENTENCE = "main takes work through tasks: bash .uak/bin/wt new ID (or a human: UAK_DIRECT_MAIN=1 git commit … for a hotfix)"
TASKS = "# TASKS\n\n## UAK-001 · a real task\n"
TEMPLATE_TASKS = "# TASKS\n\n## HACK-001 · <one visible result>\n"
# The paths the hook let through before UAK-356, one file under each folder.
ALLOWED = [".uak/PROJECT.md", ".claude/settings.json", ".agents/x.md", ".codex/x.toml", ".cursor/x.json", ".gemini/x.json",
           ".githooks/x", ".github/workflows/uak.yml", ".github/pull_request_template.md", "AGENTS.md", "CLAUDE.md",
           "GEMINI.md", ".mcp.json", ".gitignore", ".gitattributes"]
# Files only named like IDEA.md: each is another file, and is refused alone as before UAK-356.
LOOKALIKES = ["docs/IDEA.md", "src/IDEA.md", "IDEA.md.bak", "xIDEA.md", "idea.md", "IDEA.MD", "Idea.md", "IDEA-md",
              "IDEAxmd", "IDEAmd", "IDEA..md", "IDEA.mx", "IDEA.m", "IDEA.mdx", "IDEA.md/x", "IDEA.md ", " IDEA.md", "IDEA .md", "IDEA.md\nx", "x\nIDEA.md",
              "IDEA.md\n", "IDEA.md\tx", "IDEA.md\nsrc/app.txt"]


class Box:
    def __init__(self, package, scratch, git):
        self.package, self.scratch, self.git = package, scratch, git
        home = scratch / "home"
        home.mkdir()
        config = scratch / "global.gitconfig"
        config.write_text("", encoding="utf-8")
        env = {k: v for k, v in os.environ.items() if not k.upper().startswith(("GIT_", "UAK_"))}
        env.pop("XDG_CONFIG_HOME", None)
        env.update({"HOME": str(home), "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": str(config), "GIT_TERMINAL_PROMPT": "0"})
        self.env = env

    def g(self, repo, *args, env=None, data=None, check=True):
        effective = dict(self.env)
        effective.update(env or {})
        p = subprocess.run([self.git, "-C", str(repo)] + list(args), env=effective, input=data, capture_output=True,
                           text=True, encoding="utf-8", errors="replace", timeout=120)
        if check:
            expect(p.returncode == 0, "git %s: rc %d %s" % (" ".join(args), p.returncode, (p.stdout + p.stderr)[-400:]))
        return p

    def repo(self, name, tasks=TASKS, idea=True):
        """main with a base commit (the hook not installed yet), then the package's pre-commit as the repo's own hook."""
        d = self.scratch / name
        d.mkdir()
        self.g(d, "init", "-q")
        self.g(d, "symbolic-ref", "HEAD", "refs/heads/main")
        for key, value in (("user.name", "t"), ("user.email", "t@example.invalid"), ("commit.gpgsign", "false"),
                           ("core.autocrlf", "false")):
            self.g(d, "config", key, value)
        files = {"src/app.txt": "app\n", "README.md": "readme\n"}
        if tasks is not None:
            files[".uak/TASKS.md"] = tasks
        if idea:
            files["IDEA.md"] = "# idea\n"
        for rel, text in files.items():
            write(d, rel, text)
        (d / ".uak/bin").mkdir(parents=True, exist_ok=True)
        shutil.copyfile(self.package / ".uak/bin/secret-scan", d / ".uak/bin/secret-scan")
        self.g(d, "add", "-A")
        self.g(d, "commit", "-q", "-m", "base")
        hooks = d / self.g(d, "rev-parse", "--git-path", "hooks").stdout.strip()
        hooks.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(self.package / ".githooks/pre-commit", hooks / "pre-commit")
        os.chmod(hooks / "pre-commit", os.stat(hooks / "pre-commit").st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        return d

    def head(self, d):
        return self.g(d, "rev-parse", "HEAD").stdout.strip()

    def commit(self, d, env=None, args=("-m", "a change")):
        before = self.head(d)
        p = self.g(d, "commit", "-q", *args, env=env, check=False)
        return p, before, self.head(d)

    def passes(self, d, label, env=None, args=("-m", "a change")):
        p, before, after = self.commit(d, env, args)
        expect(p.returncode == 0 and after != before, "%s: the commit passes: rc %d %s" % (label, p.returncode, (p.stdout + p.stderr)[-400:]))

    def refused(self, d, label, env=None):
        p, before, after = self.commit(d, env)
        expect(p.returncode != 0, "%s: refused: rc %d %s" % (label, p.returncode, (p.stdout + p.stderr)[-300:]))
        expect(SENTENCE in p.stderr, "%s: refused with today's sentence: %r" % (label, p.stderr[-400:]))
        expect(after == before, "%s: no commit was made" % label)
        self.g(d, "reset", "-q")   # the refused commit left the index staged

    def index_add(self, d, name, text="x\n", mode="100644"):
        """Write NAME straight into the index (no file on disk), so a newline, a trailing space or another case is the
        same entry on every file system. core.protectNTFS=false: Git for Windows refuses such names by default."""
        blob = self.g(d, "hash-object", "-w", "--stdin", data=text).stdout.strip()
        self.g(d, "-c", "core.protectNTFS=false", "update-index", "--add", "--cacheinfo", "%s,%s,%s" % (mode, blob, name))


def write(d, rel, text, append=False):
    p = d / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "a" if append else "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def idea_md_commits_on_main(b):
    d = b.repo("idea", idea=False)
    write(d, "IDEA.md", "# idea\n")
    b.g(d, "add", "--", "IDEA.md")
    b.passes(d, "IDEA.md added alone")
    write(d, "IDEA.md", "a reviewer's fix\n", append=True)
    b.g(d, "add", "--", "IDEA.md")
    b.passes(d, "IDEA.md changed alone")
    for rel in ALLOWED:
        write(d, "IDEA.md", "with %s\n" % rel, append=True)
        write(d, rel, "x\n", append=True)
        b.g(d, "add", "--", "IDEA.md", rel)
        b.passes(d, "IDEA.md with %s" % rel)
    write(d, "IDEA.md", "with the backlog\n", append=True)
    write(d, ".uak/TASKS.md", "\n<!-- next wave -->\n", append=True)
    b.g(d, "add", "--", "IDEA.md", ".uak/TASKS.md")
    b.passes(d, "IDEA.md with .uak/TASKS.md")
    # Only the index counts: other files changed on disk, not staged, do not make the commit product work.
    write(d, "IDEA.md", "staged\n", append=True)
    b.g(d, "add", "--", "IDEA.md")
    write(d, "src/app.txt", "not staged\n", append=True)
    write(d, "notes.txt", "untracked\n")
    b.passes(d, "IDEA.md staged, other changes only on disk")
    expect(b.g(d, "show", "HEAD:src/app.txt").stdout == "app\n", "the unstaged change stays out of the commit")
    expect(b.g(d, "diff", "--name-only").stdout.strip() == "src/app.txt", "the unstaged change is still there")
    b.g(d, "rm", "-q", "--", "IDEA.md")
    b.passes(d, "IDEA.md deleted")
    write(d, "IDEA.md", "# idea again\n")
    b.g(d, "add", "--", "IDEA.md")
    b.passes(d, "IDEA.md added again")
    b.g(d, "update-index", "--chmod=+x", "IDEA.md")
    b.passes(d, "IDEA.md mode changed")
    expect(b.g(d, "ls-tree", "HEAD", "IDEA.md").stdout.startswith("100755 "), "the mode change was committed")
    b.index_add(d, "IDEA.md", "src/app.txt", mode="120000")
    b.passes(d, "IDEA.md as a symlink")
    expect(b.g(d, "ls-tree", "HEAD", "IDEA.md").stdout.startswith("120000 "), "the symlink was committed")
    return "added, changed, with %d allowed files, deleted, mode, symlink, unstaged others" % (len(ALLOWED) + 1)


def other_files_are_still_refused(b):
    d = b.repo("others")
    write(d, "src/app.txt", "product\n", append=True)
    b.g(d, "add", "--", "src/app.txt")
    b.refused(d, "a product file alone")
    write(d, "IDEA.md", "and the idea\n", append=True)
    b.g(d, "add", "--", "IDEA.md", "src/app.txt")
    b.refused(d, "IDEA.md with a changed product file")
    write(d, "notes.txt", "new\n")
    b.g(d, "add", "--", "IDEA.md", "notes.txt")
    b.refused(d, "IDEA.md with a new file")
    b.g(d, "rm", "-q", "--cached", "--", "src/app.txt")
    b.g(d, "add", "--", "IDEA.md")
    b.refused(d, "IDEA.md with a deleted product file")
    write(d, "AGENTS.md", "x\n")
    b.g(d, "add", "--", "IDEA.md", "AGENTS.md", ".uak/TASKS.md", "notes.txt")
    b.refused(d, "IDEA.md and allowed files with a new file")
    b.g(d, "mv", "IDEA.md", "docs-IDEA.md")
    b.refused(d, "IDEA.md renamed to another name")
    os.replace(str(d / "docs-IDEA.md"), str(d / "IDEA.md"))   # the refusal reset the index; the file is put back by hand
    expect(b.g(d, "ls-files", "--", "IDEA.md").stdout.strip() == "IDEA.md", "IDEA.md is back in the index")
    (d / "docs").mkdir()
    b.g(d, "mv", "IDEA.md", "docs/IDEA.md")
    b.refused(d, "IDEA.md moved to docs/")
    # Named like it, alone, in a project with no IDEA.md (so idea.md is its own entry on a case-insensitive disk too).
    plain = b.repo("lookalikes", idea=False)
    for name in LOOKALIKES:
        b.index_add(plain, name)
        b.refused(plain, "only named like it: %r" % name)
    # A product file moved onto an allowed name is still a product file gone from main: Git's rename detection would
    # list only the new name, so the hook lists without it. AGENTS.md shows the hole was there before IDEA.md.
    # The project's own config (diff.renames, status.renames) must not change an answer.
    configs = [None, ("diff.renames", "false"), ("diff.renames", "true"), ("diff.renames", "copies"),
               ("status.renames", "true"), ("status.renames", "false")]
    for config in configs:
        r = b.repo("renames-%s" % ("default" if config is None else "-".join(config).replace(".", "-")), idea=False)
        if config:
            b.g(r, "config", *config)
        label = "with %s" % ("no rename config" if config is None else "%s=%s" % config)
        for target in ("IDEA.md", "AGENTS.md"):
            b.g(r, "mv", "src/app.txt", target)
            b.refused(r, "%s: src/app.txt renamed to %s" % (label, target))
            os.replace(str(r / target), str(r / "src/app.txt"))
            expect(b.g(r, "status", "--porcelain").stdout.strip() == "", "%s: the rename is undone" % label)
        b.g(r, "rm", "-q", "--", "src/app.txt")
        write(r, "IDEA.md", "app\n")
        b.g(r, "add", "--", "IDEA.md")
        b.refused(r, "%s: src/app.txt deleted and its bytes added as IDEA.md" % label)
        b.g(r, "checkout", "-q", "--", "src/app.txt")
        # A copy hides nothing either: the changed source is listed; a copy alone only adds IDEA.md and passes.
        write(r, "IDEA.md", "app\n")
        write(r, "src/app.txt", "changed\n", append=True)
        b.g(r, "add", "--", "IDEA.md", "src/app.txt")
        b.refused(r, "%s: src/app.txt copied to IDEA.md and changed" % label)
        b.g(r, "checkout", "-q", "--", "src/app.txt")
        b.g(r, "add", "--", "IDEA.md")
        b.passes(r, "%s: src/app.txt copied to IDEA.md, source unchanged" % label)
        # IDEA.md onto itself with only a mode change, and changed in place: still the planning file.
        b.g(r, "update-index", "--chmod=+x", "IDEA.md")
        b.passes(r, "%s: IDEA.md with only a mode change" % label)
        write(r, "IDEA.md", "more\n", append=True)
        b.g(r, "add", "--", "IDEA.md")
        b.passes(r, "%s: IDEA.md changed alone" % label)
    return "product files with IDEA.md, %d names like it and renames onto allowed names under %d configs refused" % (
        len(LOOKALIKES), len(configs))


def the_guards_other_paths_are_unchanged(b):
    # A merge commit on main is not refused (MERGE_HEAD), as before.
    d = b.repo("merge")
    b.g(d, "checkout", "-q", "-b", "side")
    write(d, "src/app.txt", "side\n", append=True)
    write(d, "IDEA.md", "side\n", append=True)
    b.g(d, "add", "--", "src/app.txt", "IDEA.md")
    b.passes(d, "a commit on another branch")
    b.g(d, "checkout", "-q", "main")
    b.g(d, "merge", "-q", "--no-ff", "--no-commit", "side")
    b.passes(d, "a merge commit with IDEA.md and a product file", args=("--no-edit",))
    expect(len(b.g(d, "rev-list", "--parents", "-n", "1", "HEAD").stdout.split()) == 3, "the merge commit has two parents")
    # A project without tasks: main is open.
    for name, tasks in (("template-only", TEMPLATE_TASKS), ("no-backlog", None)):
        p = b.repo(name, tasks=tasks)
        write(p, "src/app.txt", "x\n", append=True)
        write(p, "IDEA.md", "x\n", append=True)
        b.g(p, "add", "--", "src/app.txt", "IDEA.md")
        b.passes(p, "%s: a product file with IDEA.md" % name)
    # The override: still needed for a product file, still logged once.
    o = b.repo("override")
    common = Path(o / b.g(o, "rev-parse", "--git-common-dir").stdout.strip())
    log = common / "uak-direct-main.log"
    write(o, "src/app.txt", "x\n", append=True)
    write(o, "IDEA.md", "x\n", append=True)
    b.g(o, "add", "--", "src/app.txt", "IDEA.md")
    b.refused(o, "UAK_DIRECT_MAIN empty", env={"UAK_DIRECT_MAIN": ""})
    b.g(o, "add", "--", "src/app.txt", "IDEA.md")
    b.refused(o, "UAK_DIRECT_MAIN=0", env={"UAK_DIRECT_MAIN": "0"})
    expect(not log.exists(), "a refused commit writes no override line")
    b.g(o, "add", "--", "src/app.txt", "IDEA.md")
    b.passes(o, "UAK_DIRECT_MAIN=1 with a product file", env={"UAK_DIRECT_MAIN": "1"})
    lines = log.read_text(encoding="utf-8").splitlines() if log.is_file() else []
    expect(len(lines) == 1 and re.fullmatch(r"[0-9]+ human main", lines[0]), "the override is logged once: %r" % lines)
    # Another branch in the main checkout is not the base, as before.
    b.g(o, "checkout", "-q", "-b", "feat/x")
    write(o, "src/app.txt", "y\n", append=True)
    b.g(o, "add", "--", "src/app.txt")
    b.passes(o, "a product file on another branch")
    return "merge, no tasks, override, another branch"


TESTS = [idea_md_commits_on_main, other_files_are_still_refused, the_guards_other_paths_are_unchanged]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    package = args.package.resolve()
    expect((package / ".githooks/pre-commit").is_file(), "the package has .githooks/pre-commit: %s" % package)
    fails = 0
    git = resolve_binary("git")
    with tempfile.TemporaryDirectory(prefix="uak-precommit-idea-") as tmp:
        for test in TESTS:
            if args.case and test.__name__ not in args.case:
                continue
            scratch = Path(tmp) / test.__name__
            scratch.mkdir()
            started = time.monotonic()
            try:
                note = test(Box(package, scratch, git))
                print("PASS %s (%s, %.2fs)" % (test.__name__, note, time.monotonic() - started))
            except Exception as exc:  # noqa: BLE001
                fails += 1
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:2500]))
    print("PRECOMMIT_IDEA_RESULT %s failed=%d" % ("PASS" if not fails else "FAIL", fails))
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
