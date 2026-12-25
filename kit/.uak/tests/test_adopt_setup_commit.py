#!/usr/bin/env python3
"""UAK-470. Reproduce the setup commit of 2026-12-18 in disposable repositories with local bare remotes.
Only a verified, fixed setup command runs. Paths supplied by a fixture never become shell input.
"""
import argparse
import json
import os
import re
import shutil
import tempfile
import time
from pathlib import Path

from test_hack import resolve_binary, run_tree

GIT, BASH = resolve_binary("git"), resolve_binary("bash")
PLACED = ".uak/adopt/placed.txt"
SUFFIX = " && git commit -m 'chore: uak setup' && git push -u origin HEAD:main"
LOCAL_COMMAND = ("git add --pathspec-from-file=" + PLACED + " && git commit --pathspec-from-file=" + PLACED
                 + " -m 'chore: uak setup'")
COMMAND = LOCAL_COMMAND + " && git push -u origin HEAD:main"
# The full lines from main at 1ebaf537d. A CI checkout need not have a local main or origin/main.
PLAIN = "git add -A" + SUFFIX
TEAM = {".env", ".claude/settings.local.json", ".codex/auth.json", ".cursor/mcp.json", ".mcp.json",
        "conf/.env.production", "certs/service.pem", "user/oauth.json", "user/oauth-private.json", "nested/mcp.json"}
OUTSIDE = {".claude/settings.json", ".claude/CLAUDE.md", ".codex/config.toml", ".codex/hooks.json",
           ".cursor/hooks.json", ".cursor/rules/uak.mdc", ".gemini/settings.json", ".gitattributes",
           ".github/workflows/uak.yml", ".github/pull_request_template.md", "AGENTS.md"}
CANARY = "private-fixture-body-should-never-leave"
PLAN = """## APP-001 · Check the application
- **Priority:** P1
- **Paths:** src/app.txt
- **Depends on:** None
- **Tests:** first_case
- **Verify:** true
- **Acceptance:** The check runs.
- **Next step:** Write a test.
"""


def expect(ok, message):
    if not ok:
        raise AssertionError(message)


def put(root, name, text):
    p = root / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(text.encode("utf-8"))
    return p


def listing(root):
    """Independent inventory, including ignored files and the installer’s own records, excluding Git metadata."""
    return {p.relative_to(root).as_posix() for f in root.iterdir() if f.name != ".git"
            for p in ([f] if f.is_file() else f.rglob("*")) if p.is_file()}


def environment(tmp):
    home = tmp / "home"
    home.mkdir()
    env = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "UAK_", "CODEX_", "CLAUDE_"))}
    env.update(HOME=str(home), USERPROFILE=str(home), XDG_CONFIG_HOME=str(home), GIT_CONFIG_NOSYSTEM="1",
               GIT_CONFIG_GLOBAL=os.devnull, GIT_TERMINAL_PROMPT="0", GIT_ALLOW_PROTOCOL="file",
               GIT_AUTHOR_NAME="Fixture", GIT_AUTHOR_EMAIL="fixture@example.invalid",
               GIT_COMMITTER_NAME="Fixture", GIT_COMMITTER_EMAIL="fixture@example.invalid",
               UAK_EXTERNAL_SKILLS="off", UAK_KIT_HOME=str(tmp / "no-kit"), UAK_KIT_URL=str(tmp / "no-tags"),
               UAK_DEDUPE="off", PYTHONDONTWRITEBYTECODE="1")
    return env


class Projects:
    def __init__(self, tmp, pkg):
        self.tmp, self.pkg, self.env = tmp, pkg, environment(tmp)
        self.team = None

    def run(self, root, *args, env=None, allowed=(0,)):
        expect(self.tmp in root.resolve().parents, "commands run inside the temporary project only")
        out = run_tree(list(map(str, args)), root, {**self.env, **(env or {})}, 240)
        expect(out.returncode in allowed, f"{args[0]} exited {out.returncode}: {out.stdout[-600:]} {out.stderr[-500:]}")
        return out.stdout + out.stderr

    def git(self, root, *args, env=None):
        return self.run(root, GIT, "-C", root, "-c", "core.fsmonitor=", "-c", "maintenance.auto=false",
                        "-c", "gc.auto=0", *args, env=env)

    def new(self, name, hook=True, tracked_ignore=True):
        d = self.tmp / name
        d.mkdir()
        self.git(d, "init", "-q", "-b", "main")
        self.git(d, "config", "user.name", "Fixture")
        self.git(d, "config", "user.email", "fixture@example.invalid")
        self.git(d, "config", "core.autocrlf", "false")
        self.git(d, "config", "maintenance.auto", "false")
        put(d, "README.md", "# Application\n")
        put(d, "src/app.txt", "team code\n")
        self.git(d, "add", "README.md", "src/app.txt")
        if tracked_ignore:
            put(d, ".gitignore", "ignored/\n")
            self.git(d, "add", ".gitignore")
        self.git(d, "commit", "-qm", "project")
        if hook:
            put(d, ".git/hooks/pre-commit", "#!/bin/sh\necho team > .git/team-hook-ran\n").chmod(0o755)
        return d

    def remote(self, d):
        bare = self.tmp / (d.name + ".git")
        self.git(d, "init", "-q", "--bare", "-b", "main", bare)
        self.git(d, "remote", "add", "origin", bare.as_posix())
        return bare

    def install(self, d, *flags, pkg=None):
        return self.run(d, BASH, (pkg or self.pkg).parent / "install.sh", *flags, d)

    def incident(self):
        if self.team is None:
            d = self.new("team")
            for name in TEAM | {"ignored/no.pem", "private-notes.txt", ".claude/agents/local.md", ".uak/notes.md"}:
                put(d, name, json.dumps({"test": CANARY}) + "\n")
            before = listing(d)
            out = self.install(d, "--adopt", "--no-check")
            self.team = (d, before, listing(d) - before, out)
        return self.team

    def start(self, d, *args):
        return self.run(d, BASH, ".uak/bin/uak", "start", *args, env={"UAK_START_CODES": "1"}, allowed=(0, 1))

    def stage(self, d):
        """An empty alternate index makes even a tracked file included by mistake visible."""
        record = d / PLACED
        expect(record.is_file() and not record.is_symlink(), "missing regular " + PLACED)
        env = {"GIT_INDEX_FILE": str(d / ".git" / "inspection-index")}
        self.git(d, "read-tree", "--empty", env=env)
        self.git(d, "add", "--pathspec-from-file=" + PLACED, env=env)
        paths = set(self.git(d, "ls-files", "-z", env=env).rstrip("\0").split("\0"))
        expect(len(paths) == len(record.read_bytes().splitlines()), "one path per line, no duplicates or directories")
        return paths


def exact(actual, expected):
    expect(actual == expected, "missing %r, unexpected %r" % (sorted(expected - actual)[:10], sorted(actual - expected)[:10]))


def placed_txt_lists_what_the_run_created_and_nothing_else(p):
    team, before, created, _ = p.incident()
    expect(OUTSIDE <= created, "missing files outside .uak: %r" % sorted(OUTSIDE - created))
    exact(p.stage(team), created)

    # Add harmless, awkward names to a private distribution, never to the source checkout.
    kit = p.tmp / "distribution" / "kit"
    shutil.copytree(p.pkg, kit, ignore=shutil.ignore_patterns(".git", "__pycache__", "tests"))
    shutil.copyfile(p.pkg.parent / "install.sh", kit.parent / "install.sh")
    odd = {".uak/docs/two words.md", ".uak/docs/東京.md"}
    if os.name != "nt":  # Windows forbids control characters in file names.
        odd.add(".uak/docs/a\tb.md")
    for name in odd:
        put(kit, name, "guide\n")
    d = p.new("names")
    put(d, "AGENTS.md", "untracked team rules\n")
    before = listing(d)
    p.install(d, "--adopt", "--no-check", pkg=kit)
    made = listing(d) - before
    expect(odd <= made, "the fixture must place the unusual names: %r" % sorted(odd - made))
    exact(p.stage(d), made)
    p.git(d, "add", "--pathspec-from-file=" + PLACED)
    p.git(d, "commit", "-qm", "first adoption")
    put(d, ".codex/after-install.pem", "team file added since adoption\n")
    changed = ".cursor/hooks.json"
    expect(changed in made, "the initial adoption must have created the hooks")
    put(d, changed, '{"team":true}\n')
    p.git(d, "add", changed)
    p.git(d, "commit", "-qm", "take over the hooks")
    put(kit, ".uak/docs/another guide.md", "new version\n")
    before_update = listing(d)
    p.install(d, "--update", "--no-check", pkg=kit)
    added = listing(d) - before_update
    expect(".uak/docs/another guide.md" in added, "the update has a new file")
    staged = p.stage(d)
    expect(changed not in staged and ".codex/hooks.json" in staged, "only unchanged setup files keep publication rights")
    expect((d / changed).read_bytes() == b'{"team":true}\n', "an edit-only file must never be replaced")
    expect(added <= staged <= made | added, "update must list new files and exclude all team files: %r" %
           sorted((added - staged) | (staged - made - added))[:10])


def publish_line(p, d):
    gate, steps = p.start(d), p.start(d, "--steps")
    expect("push the kit to main" in gate and "         " + COMMAND in gate.splitlines(), "gate: " + gate[-1500:])
    expect(any("Publish the kit  ->  " + COMMAND in line for line in steps.splitlines()), "steps: " + steps)
    expect(all("git add -A" not in text for text in (gate, steps)), "no blanket git add for an adopted project")
    expect(any("protected" in line.lower() and "main" in line and "pull request" in line.lower()
               for line in gate.splitlines() if not line.startswith("CODE ")), "missing advice for protected main")
    codes = [json.loads(s[5:]) for s in gate.splitlines() if s.startswith("CODE {")]
    hints = [hint for c in codes if c.get("check", {}).get("code") == "push_kit" for hint in c["hints"]]
    expect(len(hints) >= 2 and all(h.get("code") for h in hints) and
           any(COMMAND in h.get("values", {}).values() for h in hints), "the setup and protected branch hints need codes")
    return next(line.strip() for line in gate.splitlines() if line.strip() == COMMAND)


def the_printed_line_commits_none_of_the_teams_files(p):
    team, before, created, _ = p.incident()
    for apply in (False, True):
        d = p.tmp / ("applied" if apply else "unapplied")
        shutil.copytree(team, d)
        bare = p.remote(d)
        if apply:
            p.git(d, "apply", ".uak/adopt/proposed.patch")
            expect(".env" in (d / ".gitignore").read_text(encoding="utf-8"), "the proposal changed the ignore rules")
        line = publish_line(p, d)
        # Only the exact reviewed literal with this local remote can reach the shell.
        expect(line == COMMAND and p.git(d, "remote", "get-url", "--push", "origin").strip() == bare.as_posix(),
               "the command must publish only to this fixture")
        p.run(d, BASH, "-c", line)
        expect((d / ".git/team-hook-ran").is_file(), "the team's original hook ran on the setup commit")
        tracked = {"README.md", "src/app.txt", ".gitignore"}
        for repo in (d, bare):
            paths = set(p.git(repo, "ls-tree", "-rz", "--name-only", "main").rstrip("\0").split("\0"))
            exact(paths, tracked | created)
            # A proposed.patch can leak a secret as a removed line, even when
            # the credential file itself is nowhere in the published tree.
            p.run(repo, GIT, "grep", "-l", "-F", "-e", CANARY, "main", "--", allowed=(1,))
            expect(not paths.intersection(before - tracked), "no pre-existing untracked file reached the commit")
            expect(p.git(repo, "show", "main:.gitignore") == "ignored/\n", "the team's tracked file was not staged")
        exact(p.stage(d), created)
        plan = put(d, "first-plan.md", PLAN)
        p.run(d, BASH, ".uak/bin/uak", "plan", plan, env={"UAK_HUMAN": "fixture"})
        expect("APP-001" in p.git(bare, "show", "claims:backlog/TASKS.md"), "a real plan reaches the fixture's claims")
        out = p.start(d)
        # Keeping a team's native .git/hooks leaves core.hooksPath unset. After
        # publication start then shows the join screen before its plan checks.
        expect("JOIN origin/main" in out and "push the kit to main" not in out, "start did not see the published kit: " + out[-1200:])
        p.git(d, "config", "core.hooksPath", ".git/hooks")
        out = p.start(d)
        expect("plan: 1 task(s)" in out and "push the kit to main" not in out, "start reached the published plan: " + out[-1200:])

    record = d / PLACED
    record.unlink()
    for kind in ("missing", "directory", "link"):
        if kind == "directory":
            record.mkdir()
        if kind == "link":
            record.rmdir()
            try:
                record.symlink_to(d / "README.md")
            except (OSError, NotImplementedError):
                continue
        # Make the base require a setup push again without changing its history.
        if kind == "missing":
            p.git(d, "remote", "remove", "origin")
            p.git(d, "remote", "add", "origin", p.remote(p.new("empty")).as_posix())
        for args in ((), ("--steps",)):
            out = p.start(d, *args)
            expect(PLACED in out and "git add" not in out, f"{kind} record must stop staging: {out[-900:]}")


def a_plain_project_prints_todays_line(p):
    d = p.new("plain", hook=False)
    p.remote(d)
    p.install(d, "--mode", "marathon")
    expect(not (d / ".uak/ADOPTED").exists(), "plain install")
    expect("         " + PLAIN in p.start(d).splitlines(), "main's exact gate line")
    expect("[ ] 4. Publish the kit  ->  " + PLAIN in p.start(d, "--steps").splitlines(), "main's exact --steps line")


def decisions(d):
    return (d / ".uak/ADOPTION.md").read_text(encoding="utf-8").split("## Only you decide\n", 1)[1].split("\n## ", 1)[0]


def adoption_names_untracked_secret_files(p):
    d, _, _, output = p.incident()
    for text in (output, decisions(d)):
        for name in TEAM:
            expect(name in text, "untracked secret name is missing: " + name)
        expect("ignored/no.pem" not in text and "private-notes.txt" not in text and CANARY not in text,
               "ignored files, unrelated names and file contents stay private")
    many = p.new("many")
    names = ["certs/key%02d.pem" % i for i in range(27)]
    for name in names:
        put(many, name, CANARY)
    output = p.install(many, "--adopt", "--no-check")
    for text in (output, decisions(many)):
        expect(sum(n in text for n in names) == 20 and re.search(r"\b7\b", text), "show 20 paths and count the 7 left out")
        expect(CANARY not in text, "a secret value was printed")

    hostile = p.new("hostile")
    names = ["-option.pem", "dir..name/.env.bad"]
    if os.name != "nt":
        names += ["file\nFORGED.pem", "ansi\x1b[31mred.pem", "a" * 150 + "/" + "b" * 150 + "/auth.json"]
    for name in names:
        put(hostile, name, CANARY)
    output = p.install(hostile, "--adopt", "--no-check")
    for text in (output, decisions(hostile)):
        expect(not any(name in text for name in names) and "\x1b" not in text and CANARY not in text,
               "hostile names must not be printed raw")
    p.remote(hostile)
    for args in ((), ("--steps",)):
        out = p.start(hostile, *args)
        expect(not any(name in out for name in names), "the setup instructions cannot contain a hostile name")


def kept_hooks_are_said_not_to_scan(p):
    d, _, _, output = p.incident()
    def warning(text):
        return any("secret scan" in line and "hook" in line and ("until" in line or "unless" in line)
                   and ("not" in line or "n't" in line) for line in text.lower().splitlines())
    expect(warning(output), "a kept hook must say when the kit's secret scan does not run")
    clean = p.new("clean", hook=False)
    output = p.install(clean, "--adopt", "--no-check")
    for text in (output, decisions(clean)):
        expect(not warning(text) and not re.search(r"untracked.{0,80}secret|secret.{0,80}untracked", text, re.I),
               "an installation with no team hook or untracked secret gets no warning")
    p.git(clean, "add", "--pathspec-from-file=" + PLACED)
    p.git(clean, "commit", "-qm", "initial adoption")
    expect(not warning(p.install(clean, "--update", "--no-check")), "the kit's own hooks are still active on update")


def publication(p, d, *, branch=False):
    """Check the displayed literal in both interfaces before executing it on a local bare remote."""
    line = LOCAL_COMMAND if branch else COMMAND
    for args in ((), ("--steps",)):
        out = p.start(d, *args)
        expect(any(s == "         " + line or s.endswith("Publish the kit  ->  " + line)
                   for s in out.splitlines()), "missing scoped command: " + out[-1100:])
        expect("Git 2.25" in out and "without committing or pushing" in out,
               "explain what happens on Git without pathspec files")
        if branch:
            expect("git push" not in out and re.search(r"merge[^\n]*\bmain\b", out, re.I),
                   "a side branch needs a merge instruction and no push: " + out[-900:])
    target = (p.tmp / (d.name + ".git")).as_posix()
    expect(p.git(d, "remote", "get-url", "--push", "origin").strip() == target, "fixture remote only")
    p.run(d, BASH, "-c", line)


def no_untracked_byte_in_the_patch(p):
    d = p.new("local-settings", tracked_ignore=False)
    bare = p.remote(d)
    put(d, ".gitignore", "# " + CANARY + "\n.claude/settings.json")
    names = [".claude/settings.json", ".gemini/settings.json", ".codex/config.toml", "AGENTS.md"]
    for path in names:
        value = json.dumps({"env": {"K": CANARY}, "hooks": {}}) if path.endswith(".json") else "# " + CANARY
        put(d, path, value + "\n")
    names.append(".gitignore")
    before = {name: (d / name).read_bytes() for name in names}
    report = p.install(d, "--adopt", "--no-check")
    patch = d / ".uak/adopt/proposed.patch"
    expect(not patch.exists() or CANARY.encode() not in patch.read_bytes(), "proposal contains private bytes")
    if patch.exists():
        content = patch.read_bytes()
        for name in names:
            expect(("a/" + name + " b/" + name).encode() not in content, "unexpected patch for " + name)
    for text in (report, decisions(d)):
        expect(".env" in text, "the manual merge must include the kit's own ignore rules")
        expect(CANARY not in text and all(name in text for name in names), "name each manual merge, never its content")
    expect(all((d / name).read_bytes() == before[name] for name in names), "the team keeps its files")
    publication(p, d)
    p.run(bare, GIT, "grep", "-l", "-F", "-e", CANARY, "main", "--", allowed=(1,))


def ignored_placed_files_do_not_break_the_line(p):
    for i, (rule, sample) in enumerate(((".claude/", ".claude/settings.json"), ("bin/", ".uak/bin/start"))):
        d = p.new("ignored-%d" % i)
        bare = p.remote(d)
        put(d, ".gitignore", rule + "\n")
        p.git(d, "commit", "-qam", "ignore a folder")
        output = p.install(d, "--adopt", "--no-check")
        expect((d / sample).is_file(), "the kit still installs " + sample)
        expect(sample not in (d / PLACED).read_text(encoding="utf-8").splitlines(), "ignored entry: " + sample)
        for text in (output, decisions(d)):
            expect(sample in text and "ignor" in text.lower(), "name the skipped path " + sample)
        publication(p, d)
        expect(sample not in p.git(bare, "ls-tree", "-r", "--name-only", "main").splitlines(), "ignored path published")
        expect(not p.git(d, "diff", "--cached", "--name-only").strip(), "no partially staged kit")


def an_edit_after_an_update_is_committed(p):
    d = p.new("cumulative", hook=False)
    bare = p.remote(d)
    p.install(d, "--adopt", "--no-check")
    p.git(d, "add", "--pathspec-from-file=" + PLACED)
    p.git(d, "commit", "-qm", "publish kit")
    p.git(d, "push", "-qu", "origin", "HEAD:main")
    project = ".uak/PROJECT.md"
    first = (d / project).read_text(encoding="utf-8") + "\nFirst edit\n"
    put(d, project, first)
    p.git(d, "commit", "-qm", "first edit", "--", project)
    p.git(d, "push", "-q", "origin", "HEAD:main")
    p.install(d, "--update", "--no-check")
    expect(project in (d / PLACED).read_text(encoding="utf-8").splitlines(), "update dropped the project record")
    expect((d / project).read_text(encoding="utf-8") == first, "the update rewrote the team's edit")
    put(d, project, first + "Second edit\n")
    publication(p, d)
    expect("Second edit" in p.git(bare, "show", "main:" + project), "the second edit did not reach the fixture remote")


def another_branch_is_not_pushed_to_base(p):
    d = p.new("side")
    bare = p.remote(d)
    p.git(d, "push", "-qu", "origin", "HEAD:main")
    old = p.git(bare, "show-ref")
    p.git(d, "checkout", "-qb", "feature/setup")
    put(d, "src/app.txt", "unfinished\n")
    p.git(d, "commit", "-qam", "WIP")
    p.install(d, "--adopt", "--no-check")
    publication(p, d, branch=True)
    expect(p.git(bare, "show-ref") == old, "the remote changed")
    expect(PLACED in p.git(d, "ls-tree", "--name-only", "HEAD", PLACED), "setup was not committed locally")


def staged_work_stays_out_of_the_commit(p):
    d = p.new("staged")
    bare = p.remote(d)
    p.install(d, "--adopt", "--no-check")
    put(d, "src/app.txt", "staged edit\n")
    put(d, ".env", CANARY + "\n")
    p.git(d, "add", ".env", "src/app.txt")
    put(d, "src/app.txt", "unstaged edit\n")
    index = p.git(d, "ls-files", "-s", "--", ".env", "src/app.txt")
    publication(p, d)
    expect(p.git(d, "ls-files", "-s", "--", ".env", "src/app.txt") == index, "unrelated index changed")
    exact(set(p.git(d, "diff", "--cached", "--name-only").splitlines()), {".env", "src/app.txt"})
    expect((d / "src/app.txt").read_bytes() == b"unstaged edit\n", "worktree changed")
    expect(p.git(bare, "show", "main:src/app.txt") == "team code\n", "the staged edit escaped")
    expect(not p.git(bare, "ls-tree", "--name-only", "main", ".env").strip(), "staged .env escaped")


def missing_placed_files_stop_both_views(p):
    d = p.new("deleted")
    p.remote(d)
    p.install(d, "--adopt", "--no-check")
    for missing in (".cursor/rules/uak.mdc", ".uak/PROJECT.md"):
        data = (d / missing).read_bytes()
        (d / missing).unlink()
        for args in ((), ("--steps",)):
            out = p.start(d, *args)
            expect(missing in out and "git add" not in out,
                   "name the missing file without a staging command: %s %s" % (missing, args))
        (d / missing).write_bytes(data)
    expect(not p.git(d, "diff", "--cached", "--name-only").strip(), "a diagnostic staged files")


def a_file_removed_in_a_commit_asks_for_nothing(p):
    d = p.new("removed", hook=False)
    p.remote(d)
    p.install(d, "--adopt", "--no-check")
    spec, gone = "--pathspec-from-file=" + PLACED, ".cursor/rules/uak.mdc"
    p.git(d, "add", spec)
    p.git(d, "commit", spec, "-qm", "publish kit")
    p.git(d, "push", "-qu", "origin", "HEAD:main")
    p.git(d, "fetch", "-q", "origin")

    def views():
        return p.start(d), p.start(d, "--steps")

    (d / gone).unlink()
    for out in views():
        expect(gone in out, "a removal nobody committed is still named: " + out[-900:])
    p.git(d, "commit", "-qam", "we do not use Cursor")
    p.git(d, "push", "-q", "origin", "HEAD:main")
    gate, steps = views()
    expect(gone not in gate + steps, "a removal the project committed was asked back: " + gate[-900:] + steps)
    expect(re.search(r"\[x\] \d+\. Publish the kit", steps), "the kit is published: " + steps)
    # A second file gone, not committed: that one is named, not the first.
    other = "AGENTS.md"
    (d / other).unlink()
    for out in views():
        expect("recorded file " + other in out and gone not in out, "name the file that is missing: " + out[-900:])


def a_changed_record_cannot_publish_a_team_file(p):
    d = p.new("changed-record")
    p.remote(d)
    p.install(d, "--adopt", "--no-check")
    put(d, ".env", CANARY + "\n")
    with (d / PLACED).open("ab") as record:
        record.write(b".env\n")
    for args in ((), ("--steps",)):
        out = p.start(d, *args)
        expect(PLACED in out and "git add" not in out, "a changed path list must not authorize the team file")


def an_ignore_rule_after_publication_keeps_the_tracked_project(p):
    d = p.new("tracked-after-ignore", hook=False)
    p.install(d, "--adopt", "--no-check")
    spec = "--pathspec-from-file=" + PLACED
    p.git(d, "add", spec)
    p.git(d, "commit", spec, "-qm", "publish kit")
    project = ".uak/PROJECT.md"
    first = (d / project).read_text(encoding="utf-8") + "\nFirst edit\n"
    put(d, project, first)
    put(d, ".gitignore", "ignored/\n" + project + "\n")
    p.git(d, "commit", "-qm", "edit a tracked project and ignore new copies", "--", project, ".gitignore")
    p.install(d, "--update", "--no-check")
    expect((d / project).read_text(encoding="utf-8") == first, "update overwrote a team edit")
    expect(p.git(d, "ls-files", "--", project).strip() == project, "the project must already be tracked")
    listed = project in (d / PLACED).read_text(encoding="utf-8").splitlines()
    put(d, project, first + "Second edit\n")
    p.git(d, "add", spec)
    staged = project in p.git(d, "diff", "--cached", "--name-only").splitlines()
    expect(listed and staged, "tracked PROJECT.md after --update: listed=%s, staged=%s" % (listed, staged))
    p.git(d, "commit", spec, "-qm", "publish the second edit")
    expect("Second edit" in p.git(d, "show", "HEAD:" + project), "the second edit did not reach HEAD")


def git_add_respects_a_personal_excludes_file(p):
    d = p.new("personal-excludes")
    home = p.tmp / "personal-home"
    ignore = put(home, "ignored-by-user", ".claude/\n")
    config = put(home, ".gitconfig", '[core]\n    excludesFile = "' + ignore.as_posix() + '"\n')
    env = dict(HOME=str(home), USERPROFILE=str(home), XDG_CONFIG_HOME=str(home), GIT_CONFIG_GLOBAL=str(config))
    output = p.run(d, BASH, p.pkg.parent / "install.sh", "--adopt", "--no-check", d, env=env)
    sample = ".claude/settings.json"
    expect((d / sample).is_file(), "the kit must install the ignored file")
    expect(p.git(d, "check-ignore", "--", sample, env=env).strip() == sample, "global exclude did not match")
    listed = sample in (d / PLACED).read_text(encoding="utf-8").splitlines()
    expect(not listed, "the publication record lists a file Git will ignore: " + sample)
    p.git(d, "add", "--pathspec-from-file=" + PLACED, env=env)
    expect(not p.git(d, "ls-files", "--", sample, env=env).strip(), "staged an ignored file")
    for text in (output, decisions(d)):
        expect(sample in text and "ignor" in text.lower(), "the ignored path was not reported")


def crlf_project(p, name):
    """A clean checkout under core.autocrlf, the default of Git for Windows: it differs from HEAD only in line endings."""
    d = p.new(name, hook=False)
    p.git(d, "config", "core.autocrlf", "true")
    texts = {"AGENTS.md": "# Team rules\n\nKeep it small.\n", ".claude/settings.json": '{\n  "env": {"TEAM": "yes"}\n}\n',
             ".gitignore": "ignored/\n*.log\n"}
    for path, text in texts.items():
        put(d, path, text)
    p.git(d, "add", "--", *texts)
    p.git(d, "commit", "-qm", "team rules")
    for path in texts:
        (d / path).unlink()
    p.git(d, "checkout", "--", ".")
    for path in texts:  # older than the index: Git trusts its record of the file and does not read it again
        os.utime(d / path, (time.time() - 60,) * 2)
    p.git(d, "update-index", "-q", "--refresh")
    before = {path: (d / path).read_bytes() for path in texts}
    expect(all(before[n] == t.replace("\n", "\r\n").encode() for n, t in texts.items()), "the fixture needs CRLF files")
    expect(not p.git(d, "status", "--porcelain").strip(), "the fixture starts clean")
    return d, before


def a_crlf_checkout_keeps_its_proposals(p):
    d, before = crlf_project(p, "crlf")
    p.install(d, "--adopt", "--no-check")
    patch = d / ".uak/adopt/proposed.patch"
    expect(patch.is_file(), "a clean CRLF checkout got no proposal")
    content = patch.read_bytes()
    exact({n for n in before if ("a/%s b/%s" % (n, n)).encode() in content}, set(before))
    expect("by hand" not in decisions(d), "no manual merge for a file HEAD has: " + decisions(d))
    expect(all((d / n).read_bytes() == before[n] for n in before), "adoption changed a team file")
    p.git(d, "apply", ".uak/adopt/proposed.patch")
    rules = (d / ".gitignore").read_text(encoding="utf-8").splitlines()
    expect({"ignored/", "*.log", ".env"} <= set(rules), "the kit's ignore rules: %r" % rules)
    settings = json.loads((d / ".claude/settings.json").read_text(encoding="utf-8"))
    expect(settings.get("env", {}).get("TEAM") == "yes" and settings.get("hooks"), "the settings were not merged")
    expect(".uak/AGENTS.kit.md" in (d / "AGENTS.md").read_text(encoding="utf-8"), "AGENTS.md has no pointer")


def a_private_edit_of_a_crlf_checkout_is_not_proposed(p):
    d, before = crlf_project(p, "crlf-private")
    p.git(d, "update-index", "--assume-unchanged", "AGENTS.md")
    (d / "AGENTS.md").write_bytes(before["AGENTS.md"] + CANARY.encode() + b"\r\n")
    p.install(d, "--adopt", "--no-check")
    patch = d / ".uak/adopt/proposed.patch"
    expect(patch.is_file(), "the two files HEAD has get their proposal")
    content = patch.read_bytes()
    expect(CANARY.encode() not in content and b"a/AGENTS.md b/AGENTS.md" not in content, "a private edit was proposed")
    expect("AGENTS.md is yours" in decisions(d), "name the file to merge by hand")


def an_uncommitted_edit_of_a_kit_file_is_not_published(p):
    d = p.new("edited", hook=False)
    bare = p.remote(d)
    p.install(d, "--adopt", "--no-check")
    name, rules = ".claude/settings.json", (d / "AGENTS.md").read_bytes()
    says = "Changed after the adoption and not committed: "
    settings = json.loads((d / name).read_text(encoding="utf-8"))
    settings["env"] = {"K": CANARY}
    put(d, name, json.dumps(settings))
    (d / "AGENTS.md").write_bytes(rules + b"\nOne more rule.\n")
    for args in ((), ("--steps",)):
        out = p.start(d, *args)
        both = re.search(re.escape(says) + r"([^\n]*)\. Commit each", out)
        expect(both and set(both[1].split(", ")) == {name, "AGENTS.md"}, "name each edited file: " + out[-900:])
        expect("git add" not in out and CANARY not in out, "no line and no content: " + out[-900:])
    # A file the kit's own steps write (init-smoke, the plan) is no reason to stop, and neither are CRLF line endings.
    put(d, name, json.dumps({k: v for k, v in settings.items() if k != "env"}))
    p.git(d, "add", name)
    p.git(d, "commit", "-qm", "our settings", "--", name)
    put(d, ".uak/bin/smoke-project", "#!/bin/sh\ntrue\n")
    (d / "AGENTS.md").write_bytes(rules.replace(b"\n", b"\r\n"))
    expect(COMMAND in p.start(d), "a committed edit does not stop the line")
    spec = "--pathspec-from-file=" + PLACED
    p.git(d, "add", spec)
    p.git(d, "commit", spec, "-qm", "chore: uak setup")
    p.git(d, "push", "-qu", "origin", "HEAD:main")
    p.run(bare, GIT, "grep", "-l", "-F", "-e", CANARY, "main", "--", allowed=(1,))
    # Published: an edit in progress asks for nothing until there is something to publish again.
    put(d, name, json.dumps(settings))
    gate, steps = p.start(d), p.start(d, "--steps")
    expect(says not in gate + steps and re.search(r"\[x\] \d+\. Publish the kit", steps), "a TODO for work in progress: " + gate[-900:])
    put(d, ".uak/PROJECT.md", (d / ".uak/PROJECT.md").read_text(encoding="utf-8") + "\nnote\n")
    out = p.start(d)
    expect(says in out and "git add" not in out, "the next line would publish the edit: " + out[-900:])


def each_refusal_has_its_own_spanish(p):
    text = (p.pkg / ".uak/bin/lib/workspace.js").read_text(encoding="utf-8")
    rows = json.loads(re.sub(r",\s*\]", "]", re.search(r"var GATE = (\[[\s\S]*?\n  \]);", text).group(1)))
    source = (p.pkg / ".uak/bin/start").read_text(encoding="utf-8")
    refusals = [m.replace("$absent", "AGENTS.md") for m in re.findall(r'push_cmd="([^"]*before publishing\.)"', source)]
    expect(len(refusals) == 4, "the refusals of start: %r" % refusals)
    for line in refusals:
        for shown in (line, "the kit cannot be published yet: " + line):
            hit = [es for rx, es in rows if re.fullmatch(rx, shown)]
            expect(hit and "antes de publicar" in hit[0], "no whole Spanish sentence for " + shown)


TESTS = [placed_txt_lists_what_the_run_created_and_nothing_else, the_printed_line_commits_none_of_the_teams_files,
         a_plain_project_prints_todays_line, adoption_names_untracked_secret_files, kept_hooks_are_said_not_to_scan,
         no_untracked_byte_in_the_patch, staged_work_stays_out_of_the_commit, another_branch_is_not_pushed_to_base,
         ignored_placed_files_do_not_break_the_line, an_edit_after_an_update_is_committed,
         missing_placed_files_stop_both_views, a_changed_record_cannot_publish_a_team_file,
         an_ignore_rule_after_publication_keeps_the_tracked_project, git_add_respects_a_personal_excludes_file,
         a_crlf_checkout_keeps_its_proposals, a_private_edit_of_a_crlf_checkout_is_not_proposed,
         a_file_removed_in_a_commit_asks_for_nothing,
         an_uncommitted_edit_of_a_kit_file_is_not_published, each_refusal_has_its_own_spanish]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", choices=[t.__name__ for t in TESTS], action="append")
    args = parser.parse_args()
    failed = 0
    with tempfile.TemporaryDirectory(prefix="uak-place-") as tmp:
        projects = Projects(Path(tmp).resolve(), args.package.resolve())
        for test in TESTS:
            if args.case and test.__name__ not in args.case:
                continue
            then = time.monotonic()
            try:
                test(projects)
                print("PASS %s (%.2fs)" % (test.__name__, time.monotonic() - then), flush=True)
            except Exception as exc:
                failed += 1
                print(f"FAIL {test.__name__} ({type(exc).__name__}: {exc})", flush=True)
    print("ADOPT_SETUP_COMMIT_RESULT %s failed=%d" % ("FAIL" if failed else "PASS", failed))
    return int(bool(failed))


if __name__ == "__main__":
    raise SystemExit(main())
