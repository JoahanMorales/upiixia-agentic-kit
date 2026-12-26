#!/usr/bin/env python3
"""UAK-346: the guide's block "Adopt an existing project" says what adoption does, and every command it shows runs.

Why (v7.1 autopsy, 2026-12-15): the only words on an existing repository were "(a new or existing repository, ...)" on the
setup page's first screen; nothing said how to keep a team's files, choose a pilot or bring the team's issues. A block that
tells a team to run five commands is worth only what those commands do, so the test does not retype them: it reads the
commands from docs/GUIDE.md itself and runs each one, in order, in a throwaway project (history, own tests, CI, own hook,
README, AGENTS.md, a server/ and a web/ folder) with a local bare repository behind a GitHub-looking address and a stand-in
`gh` on PATH that prints a fixed answer: never the network, never a write to GitHub. A command of the block that changes or
goes away makes it red; so does every sentence of the block its run does not bear out.

  the_adopt_block_is_at_most_twenty_lines  the block (its heading to its last line) is at most 20 lines, after the section
                                           "Install from a terminal and reach the first claim"
  every_command_of_the_block_runs          the six commands of the block's code fence, in order, each copied from the block
                                           (the folder of the kit, ~/.uak-kit, is the package under test): the installer
                                           adopts, the setup commit reaches the remote, the proposals apply, the issue import
                                           writes the draft and asks `gh` only to list, the plan line publishes nothing from a
                                           draft and publishes the one section a person filled, `start` names what is left
  the_commit_line_is_the_one_start_prints  (round 3) in the same project, before it runs, `start` prints that very line; on
                                           another branch it prints one that does not push to main, as the prose says
  the_commit_line_takes_none_of_the_teams_own_files   the reproductions of the two reviews: the team's own hook (the kit's
                                           secret scan never runs), a .gitignore that names nothing, and untracked files of the
                                           team, inside the kit's folders too (THE_TEAMS: .env, .claude/settings.local.json,
                                           .codex/auth.json, .mcp.json, a folder with a space, ...); the apply line left out,
                                           then run, then a project with no hook, no .gitignore, no AGENTS.md: after the block's
                                           commit line none of them is in the commit or on the remote, everything the installer
                                           added is, and the later commands (issues, plan, start) still pass
  the_apply_line_is_true_with_nothing_to_propose      no .uak/adopt/proposed.patch: the line is rc 0 under `set -e` and changes
                                           nothing; with one it applies, changes exactly the patched files and stages none
  the_names_in_the_prose_are_those_of_the_run  each `.uak/...` path and each Xxx-Yyy key the prose names exists after the run
  the_block_says_what_is_never_changed     the sentence that says no file of the project changes is in the block, and after
                                           the adoption and again after the block's last command no tracked file has other
                                           bytes, mode or blob (but the files the reader patched), no untracked file of the
                                           team has other bytes, nothing is missing and git status shows only new paths
  the_teams_hooks_and_tests_do_what_the_block_says    (round 3) the team's own hook runs on the setup commit, the installer
                                           prints how the kit's hooks are added, and the team's test command ran once

One adoption per scenario for the whole file (the heavy step on Windows, which runs two of the three). Run: python3 kit/.uak/tests/test_guide_adopt.py [--case NAME]
[--package KIT]"""
import argparse
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import tempfile
import time
from pathlib import Path

from test_hack import Runner, expect, resolve_binary

REPO = Path(__file__).resolve().parents[3]
GUIDE = REPO / "docs" / "GUIDE.md"
HEADING = "## Adopt an existing project"
BEFORE = "## Install from a terminal and reach the first claim"
MAX_LINES = 20
URL = "https://github.com/acme/widgets.git"
STATE = {}


def block_lines():
    lines = GUIDE.read_text(encoding="utf-8").split("\n")
    expect(HEADING in lines, "docs/GUIDE.md has the section %r" % HEADING)
    start = lines.index(HEADING)
    expect(lines[start - 1] == "<!-- uak-region:begin adopt -->", "the block is marked: a begin marker line above its heading")
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
    chunk = lines[start:end]
    # the two marker lines of the region (HTML comments, never shown) are not lines of the block a reader sees
    chunk = [l for l in chunk if "uak-region:" not in l]
    expect("<!-- uak-region:end adopt -->" in lines[start:end], "the block is marked: an end marker line below its last line")
    while chunk and not chunk[-1].strip():
        chunk.pop()
    return lines, start, chunk


def commands_of(chunk):
    """The lines of the block's first code fence, as written."""
    out, inside = [], False
    for line in chunk:
        if line.startswith("```"):
            if inside:
                return out
            inside = line.startswith("```bash") or line.startswith("```sh")
            continue
        if inside and line.strip():
            out.append(line)
    return out


def prose_of(chunk):
    out, inside = [], False
    for line in chunk[1:]:
        if line.startswith("```"):
            inside = not inside
            continue
        if not inside:
            out.append(line)
    return " ".join(" ".join(out).split())


def stub_gh(r, tag="a"):
    d = r.scratch / ("gh-stub-" + tag)
    d.mkdir(parents=True)
    answer = json.dumps([
        {"number": 1, "title": "Login fails on Safari", "body": "Steps: open, click", "labels": [{"name": "bug"}],
         "url": "https://github.com/acme/widgets/issues/1"},
        {"number": 2, "title": "Add dark mode", "body": "Would be nice.", "labels": [{"name": "enhancement"}],
         "url": "https://github.com/acme/widgets/issues/2"}])
    (d / "answer.json").write_text(answer, encoding="utf-8")
    log = d / "calls.log"
    script = d / "gh"
    script.write_text('#!/usr/bin/env bash\nprintf \'%%s\\n\' "$*" >> "%s"\ncase "$1" in\n  auth) exit 0;;\n'
                      '  issue) cat "%s"; exit 0;;\nesac\nexit 2\n' % (log.as_posix(), (d / "answer.json").as_posix()),
                      encoding="utf-8")
    script.chmod(script.stat().st_mode | stat.S_IEXEC)
    return d, log


def team_project(r, tag="a", hook=True, gitignore=True, agents=True, own_files=True):
    """A project that exists: history, own tests, CI, own hook, README, AGENTS.md, a server/ and a web/ folder; origin looks
    like GitHub and is a local bare repository. The reviews' reproductions: a .gitignore that does not name .env and, never
    committed, the files of THE_TEAMS (their value is built from pieces, no key shape). The hook and the test leave a mark
    in .git each time they run."""
    bare = r.scratch / ("remote-%s.git" % tag)
    d = r.scratch / ("team-" + tag)
    r.g(r.scratch, "init", "-q", "--bare", "-b", "main", str(bare))
    d.mkdir(parents=True)
    r.g(d, "init", "-q", "-b", "main")
    r.g(d, "config", "user.name", "Ana")
    r.g(d, "config", "user.email", "ana@example.invalid")
    (d / "README.md").write_text("# Widgets\n", encoding="utf-8")
    if agents:
        (d / "AGENTS.md").write_text("# Widgets team notes\n", encoding="utf-8")
    if gitignore:
        (d / ".gitignore").write_text("node_modules/\n", encoding="utf-8")
    (d / "server").mkdir()
    (d / "server/package.json").write_text('{"name": "widgets", "scripts": {"test": "node --test"}}\n', encoding="utf-8")
    (d / "server/app.test.js").write_text("require('node:test')('ok', () => {\n"
                                           "  require('fs').appendFileSync(__dirname + '/../.git/team-test-ran', 'x');\n});\n", encoding="utf-8")
    (d / "web").mkdir()
    (d / "web/index.html").write_text("<!doctype html><title>Widgets</title>\n", encoding="utf-8")
    (d / ".github/workflows").mkdir(parents=True)
    (d / ".github/workflows/ci.yml").write_text("name: ci\non: [push]\njobs:\n  t:\n    runs-on: ubuntu-latest\n"
                                                 "    steps:\n      - run: npm test\n", encoding="utf-8")
    if hook:
        hook_file = d / ".git/hooks/pre-commit"
        hook_file.write_text("#!/bin/sh\necho x >> .git/team-hook-ran\n", encoding="utf-8")
        hook_file.chmod(0o755)
    r.g(d, "add", "-A")
    r.g(d, "commit", "-q", "-m", "first")
    (d / "web/index.html").write_text("<!doctype html><title>Widgets</title>\n<p>hello</p>\n", encoding="utf-8")
    r.g(d, "commit", "-q", "-am", "second")
    r.g(d, "remote", "add", "origin", URL)
    r.g(d, "config", "url.%s.insteadOf" % bare.as_posix(), URL)
    r.g(d, "push", "-q", "origin", "main")
    if hook:
        (d / ".git/team-hook-ran").unlink()   # the mark of the project's own two commits
    if own_files:
        for name in sorted(THE_TEAMS):
            (d / name).parent.mkdir(parents=True, exist_ok=True)
            (d / name).write_text('{"DB_' + "PASS" + 'WORD": "hunter' + "2-" + "not-a-" + 'key"}\n', encoding="utf-8")
    return d, bare


def tracked_bytes(r, d):
    """name -> (sha256 of the bytes, the executable bit on disk where the system has one, the mode and the blob id git
    records in the index)."""
    out = {}
    for line in r.g(d, "ls-files", "-s", "-z").stdout.split("\0"):
        if line:
            meta, name = line.split("\t", 1)
            mode, blob = meta.split()[0], meta.split()[1]
            path = d / name
            exe = bool(path.stat().st_mode & 0o111) if os.name != "nt" else None
            out[name] = (hashlib.sha256(path.read_bytes()).hexdigest(), exe, mode, blob)
    return out


def refs(r, bare):
    return r.g(bare, "for-each-ref", "--format=%(refname) %(objectname)").stdout


# never committed by the team; the second review found them in the setup commit (all but junk.tmp and .env, the first's)
THE_TEAMS = {".env", "junk.tmp", ".claude/settings.local.json", ".claude/.env", ".github/.env", ".codex/auth.json",
             ".gemini/oauth.json", ".cursor/mcp.json", ".mcp.json", ".github/ISSUE TEMPLATE/bug.md"}
SCENARIOS = {
    # the reviews' reproduction (the team's own hook, a .gitignore without .env, THE_TEAMS untracked) with the apply line left
    # out, then run; then a project with no hook, no .gitignore and no AGENTS.md, which gives the installer nothing to propose
    "skipped": dict(apply=False, hook=True, gitignore=True, agents=True),
    "applied": dict(apply=True, hook=True, gitignore=True, agents=True),
    "bare": dict(apply=True, hook=False, gitignore=False, agents=False),
}
if os.name == "nt":
    # The same project as "applied" with one line of the block left out: nothing in it depends on the system, and three
    # adoptions took 191 s of a Windows shard (run 51860676979; a file has 180 s there). Linux runs the three.
    del SCENARIOS["skipped"]


def untracked(r, d):
    """The untracked, not ignored paths, one by one (NUL between them: a name with a space is not quoted)."""
    return {n for n in r.g(d, "ls-files", "-z", "-o", "--exclude-standard").stdout.split("\0") if n}


def the_teams_bytes(d):
    return {n: (d / n).read_bytes() if (d / n).is_file() else None for n in THE_TEAMS}


def run_block_line(r, d, line, stub, extra=None, strict=False):
    """One command of the block, byte for byte but for the kit's folder: ~/.uak-kit is the package under test. `strict`: the
    line as a reader runs it who pasted the fence after `set -e`."""
    kit = r.package.parent.as_posix()
    text = line.replace("~/.uak-kit", kit)
    env = r.env.copy()
    env["PATH"] = str(stub) + os.pathsep + env["PATH"]
    env["UAK_EXTERNAL_SKILLS"] = "off"
    env.update(extra or {})
    return subprocess.run([r.bash, "-e", "-c", text] if strict else [r.bash, "-c", text], cwd=d, env=env, capture_output=True,
                          text=True, errors="replace", timeout=240, stdin=subprocess.DEVNULL)


def adopted(r, key="applied"):
    """The block's six commands, run once per scenario, in order, in one throwaway project; the facts every case reads."""
    if key in STATE:
        return STATE[key]
    cfg = SCENARIOS[key]
    _, _, chunk = block_lines()
    cmds = commands_of(chunk)
    expect(len(cmds) == 6, "the block's code fence has six commands, found %d: %r" % (len(cmds), cmds))
    shapes = [r"^bash ~/\.uak-kit/install\.sh --adopt --pilot server/ \.$",
              r"^git add .* && git commit .* && git push -u origin HEAD:main$",
              r"^(?:.* \|\| )?git apply \.uak/adopt/proposed\.patch +# optional\b",
              r"^bash \.uak/bin/uak adopt issues$",
              r"^UAK_HUMAN=\w+ bash \.uak/bin/uak plan \.uak/adopt/issues-plan\.md$",
              r"^bash \.uak/bin/uak start$"]
    for cmd, shape in zip(cmds, shapes):
        expect(re.match(shape, cmd), "the command %r keeps the shape %s" % (cmd, shape))
    d, bare = team_project(r, key, hook=cfg["hook"], gitignore=cfg["gitignore"], agents=cfg["agents"])
    stub, log = stub_gh(r, key)
    before = tracked_bytes(r, d)
    head = r.g(d, "rev-parse", "HEAD").stdout.strip()
    facts = {"d": d, "bare": bare, "before": before, "cfg": cfg, "own_before": the_teams_bytes(d), "setup_line": cmds[1]}
    out = run_block_line(r, d, cmds[0], stub)
    expect(out.returncode == 0, "adopt: %d %s %s" % (out.returncode, out.stdout[-600:], out.stderr[-600:]))
    facts["adopt_out"] = out.stdout
    facts["after"] = tracked_bytes(r, d)
    facts["status"] = r.g(d, "status", "--porcelain").stdout
    facts["untracked"] = untracked(r, d)
    facts["test_runs"] = len((d / ".git/team-test-ran").read_text()) if (d / ".git/team-test-ran").exists() else 0
    record = d / ".uak/installed-files.txt"
    facts["installed"] = [l for l in record.read_text(encoding="utf-8").split("\n") if l and not l.startswith("#")] if record.exists() else None
    facts["head"] = (head, r.g(d, "rev-parse", "HEAD").stdout.strip())
    facts["adoption"] = (d / ".uak/ADOPTION.md").read_text(encoding="utf-8") if (d / ".uak/ADOPTION.md").exists() else None
    facts["project"] = (d / ".uak/PROJECT.md").read_text(encoding="utf-8") if (d / ".uak/PROJECT.md").exists() else None
    patch = d / ".uak/adopt/proposed.patch"
    facts["patch"] = patch.read_text(encoding="utf-8") if patch.exists() else None
    facts["patched"] = re.findall(r"(?m)^diff --git a/(\S+) b/", facts["patch"] or "") if cfg["apply"] else []
    facts["start_before"] = run_block_line(r, d, cmds[5], stub).stdout
    if key == "applied":
        r.g(d, "checkout", "-q", "-b", "topic")
        facts["start_on_a_branch"] = run_block_line(r, d, cmds[5], stub).stdout
        r.g(d, "checkout", "-q", "main")
    hook_mark = d / ".git/team-hook-ran"
    facts["hook_runs"] = [hook_mark.exists()]
    out = run_block_line(r, d, cmds[1], stub)
    facts["hook_runs"].append(hook_mark.exists())
    facts["push"] = (out.returncode, out.stdout + out.stderr)
    facts["commit_tree"] = r.g(d, "ls-tree", "-r", "-z", "--name-only", "HEAD").stdout.split("\0")
    facts["remote_tree"] = r.g(bare, "ls-tree", "-r", "-z", "--name-only", "main").stdout.split("\0")
    facts["left_after_commit"] = untracked(r, d)
    facts["changed_after_commit"] = r.g(d, "status", "--porcelain", "-uno").stdout
    if cfg["apply"]:
        out = run_block_line(r, d, cmds[2], stub, strict=True)
        facts["apply_rc"] = out.returncode
        facts["apply_err"] = out.stderr[-300:]
        facts["changed_by_apply"] = r.g(d, "diff", "--name-only").stdout.split()
        facts["staged_by_apply"] = r.g(d, "diff", "--cached", "--name-only").stdout.split()
        if facts["changed_by_apply"]:   # the person's part: "commit what it changed"
            r.g(d, "commit", "-q", "-m", "the kit's proposals", "--", *facts["changed_by_apply"])
    facts["agents_after"] = (d / "AGENTS.md").read_text(encoding="utf-8") if (d / "AGENTS.md").exists() else None
    facts["main_has_kit"] = "PROJECT.md" in r.g(bare, "ls-tree", "-r", "--name-only", "main", ".uak").stdout
    refs0 = refs(r, bare)
    out = run_block_line(r, d, cmds[3], stub)
    facts["issues"] = (out.returncode, out.stdout + out.stderr)
    draft = d / ".uak/adopt/issues-plan.md"
    facts["draft"] = draft.read_text(encoding="utf-8") if draft.exists() else None
    facts["gh_calls"] = log.read_text(encoding="utf-8") if log.exists() else ""
    facts["refs_after_issues"] = refs(r, bare) == refs0
    # uak plan clones the remote itself: it gets the real path, not the GitHub look (the fixture's only stand-in)
    r.g(d, "config", "remote.origin.url", bare.as_posix())
    out = run_block_line(r, d, cmds[4], stub)
    facts["plan_draft"] = (out.returncode, out.stdout + out.stderr)
    facts["refs_after_draft_plan"] = refs(r, bare) == refs0
    if facts["draft"]:
        # the person's part: fill one section's Paths, Tests and Verify, take DRAFT out of its heading, delete the
        # other (a section left as a draft is no task, but its text would go to the backlog with the file)
        text = facts["draft"]
        head_text, rest = text.split("## DRAFT P-001", 1)
        one = re.split(r"(?m)^(?=## )", rest, maxsplit=1)[0]
        one = one.replace("- **Paths:**\n", "- **Paths:** server/app.test.js\n").replace("- **Tests:**\n", "- **Tests:** ok\n")
        one = one.replace("- **Verify:**\n", "- **Verify:** `node --test server/`\n")
        draft.write_text(head_text + "## P-001" + one, encoding="utf-8")
    out = run_block_line(r, d, cmds[4], stub)
    facts["plan_filled"] = (out.returncode, out.stdout + out.stderr)
    facts["refs_after_filled_plan"] = refs(r, bare)
    facts["backlog"] = r.g(bare, "show", "claims:backlog/TASKS.md").stdout if "refs/heads/claims" in facts["refs_after_filled_plan"] else ""
    out = run_block_line(r, d, cmds[5], stub)
    facts["start"] = (out.returncode, out.stdout + out.stderr)
    facts["after_last"] = tracked_bytes(r, d)
    facts["own_after_last"] = the_teams_bytes(d)
    STATE[key] = facts
    return facts


def the_adopt_block_is_at_most_twenty_lines(r):
    lines, start, chunk = block_lines()
    expect(len(chunk) <= MAX_LINES, "the block is %d lines (heading to last line, the two marker lines not counted); at most %d" % (len(chunk), MAX_LINES))
    before = next((i for i, l in enumerate(lines) if l == BEFORE), -1)
    expect(before >= 0 and before < start, "the block comes after %r" % BEFORE)
    expect(len(commands_of(chunk)) == 6, "the block shows its commands in one code fence: %r" % commands_of(chunk))
    return "%d lines" % len(chunk)


def every_command_of_the_block_runs(r):
    f = adopted(r)
    expect(f["after"] is not None and f["adoption"] is not None, "the adoption wrote .uak/ADOPTION.md")
    expect("Pilot-Paths: server/" in (f["project"] or ""), "--pilot server/ is the project's Pilot-Paths: %r" % (f["project"] or "")[:200])
    expect(f["patch"] and "AGENTS.md" in f["patch"] and "+" in f["patch"] and "AGENTS.kit.md" in f["patch"], "the proposals are in .uak/adopt/proposed.patch: %r" % f["patch"])
    expect(f["apply_rc"] == 0, "git apply of the patch: rc %s" % f["apply_rc"])
    expect(f["agents_after"] != "# Widgets team notes\n" and f["agents_after"].startswith("# Widgets team notes\n"),
           "applied, the patch adds to the team's AGENTS.md: %r" % f["agents_after"])
    expect(f["push"][0] == 0 and f["main_has_kit"], "the push puts the kit on main: %d %s" % (f["push"][0], f["push"][1][-300:]))
    rc, text = f["issues"]
    expect(rc == 0 and f["draft"], "the issue import ends and writes .uak/adopt/issues-plan.md: %d %s" % (rc, text[-300:]))
    expect(re.findall(r"(?m)^## DRAFT P-\d{3} · ", f["draft"]).__len__() == 2, "one draft section per open issue: %s" % f["draft"][:400])
    expect("issue list --state open" in f["gh_calls"] and not re.search(r"\b(create|close|comment|edit)\b", f["gh_calls"]),
           "gh is only asked to list the open issues: %r" % f["gh_calls"])
    expect(f["refs_after_issues"], "the import published nothing")
    rc, text = f["plan_draft"]
    expect(rc != 0 and "no task sections" in text, "the plan line on the unfilled draft publishes nothing: %d %s" % (rc, text[-300:]))
    expect(f["refs_after_draft_plan"], "the draft's plan run left the remote as it was")
    rc, text = f["plan_filled"]
    expect(rc == 0 and "OK plan" in text, "the plan line publishes the section a person filled: %d %s" % (rc, text[-400:]))
    expect(re.findall(r"(?m)^## (?:DRAFT )?P-\d{3}", f["backlog"]) == ["## P-001"],
           "the filled section, and it alone, reached the claims branch: %r" % f["backlog"][-600:])
    expect("deletes the rest" in prose_of(block_lines()[2]), "the block says to delete the draft sections that are not kept")
    rc, text = f["start"]
    expect(re.search(r"(?i)plan is not approved|approve the plan", text),
           "start says the plan is still to be approved: %d %s" % (rc, text[-600:]))
    return "6 commands"


def the_commit_line_is_the_one_start_prints(r):
    """Round 3 (UAK-470): `start` works the line out of the adoption's own record; the block shows that line, not another."""
    for key in SCENARIOS:
        f = adopted(r, key)
        lines = [l.strip() for l in f["start_before"].split("\n")]
        expect(f["setup_line"] in lines, "%s: start does not print the block's commit line %r: %r" % (
            key, f["setup_line"], [l for l in lines if "git add" in l]))
    printed = [l.strip() for l in adopted(r, "applied")["start_on_a_branch"].split("\n")]
    ours = [l for l in printed if l.startswith("git add ")]
    expect(ours and not any("git push" in l for l in ours) and any("topic" in l and "main" in l for l in printed),
           "on another branch start gives a line that does not push to main, and says to merge: %r" % printed[-8:])
    _, _, chunk = block_lines()
    prose = prose_of(chunk)
    expect(re.search(r"`uak start` prints", prose) and "another branch" in prose, "the block says where its line comes from: %r" % prose)
    return "%d projects" % len(SCENARIOS)


def the_commit_line_takes_none_of_the_teams_own_files(r):
    """Rounds 2 and 3: with the team's own hook the kit's secret scan never runs; `git add -A`, and then a line made of the
    kit's folder names, committed and pushed the team's untracked credentials. The line takes the installer's files only."""
    notes = []
    for key in SCENARIOS:
        f = adopted(r, key)
        expect(f["push"][0] == 0, "%s: the commit and push line: %d %s" % (key, f["push"][0], f["push"][1][-300:]))
        for where in ("commit_tree", "remote_tree"):
            leaked = sorted(THE_TEAMS & set(f[where]))
            expect(not leaked, "%s: the team's own untracked files are in the %s: %r" % (key, where.replace("_", " "), leaked))
        added = f["untracked"] - THE_TEAMS
        # nothing ignores the team's files, but for the bare project, where the installer's own new .gitignore names .env
        seen = THE_TEAMS & f["untracked"]
        expect(seen == THE_TEAMS if key != "bare" else "junk.tmp" in seen, "%s: the fixture has the team's untracked files: %r" % (key, sorted(seen)))
        expect(f["installed"], "%s: the installer's record .uak/installed-files.txt lists the files it placed" % key)
        for where in ("commit_tree", "remote_tree"):
            missing = sorted((added | set(f["installed"])) - set(f[where]))
            expect(not missing, "%s: what the installer added is not all in the %s: %r" % (key, where.replace("_", " "), missing[:5]))
        expect(f["left_after_commit"] == seen, "%s: after the line only the team's own files are untracked: %r" % (key, sorted(f["left_after_commit"] ^ seen)[:8]))
        expect(f["changed_after_commit"] == "", "%s: after the line nothing is staged or changed: %r" % (key, f["changed_after_commit"][:300]))
        rc, text = f["issues"]
        expect(rc == 0 and f["draft"], "%s: the commands after the commit line still pass (issues): %d %s" % (key, rc, text[-300:]))
        rc, text = f["plan_filled"]
        expect(rc == 0 and "OK plan" in text, "%s: the plan line passes: %d %s" % (key, rc, text[-300:]))
        rc, text = f["start"]
        expect(re.search(r"(?i)plan is not approved|approve the plan", text), "%s: start names the plan to approve: %d %s" % (key, rc, text[-300:]))
        notes.append("%s %d files" % (key, len(added)))
    return ", ".join(notes)


def the_apply_line_is_true_with_nothing_to_propose(r):
    """Where the installer proposes nothing there is no .uak/adopt/proposed.patch; the line is then a no-op that succeeds (a
    reader who pastes the fence under `set -e` is not stopped), and where there is one it is applied, for a person to commit."""
    f = adopted(r, "bare")
    expect(f["patch"] is None, "the project with no AGENTS.md has nothing to propose, so no patch: %r" % (f["patch"] or "")[:200])
    expect(f["apply_rc"] == 0, "with no patch the apply line is rc 0 under `set -e`: rc %s" % f["apply_rc"])
    expect(f["changed_by_apply"] == [], "with no patch the apply line changes nothing: %r" % f["changed_by_apply"])
    g = adopted(r, "applied")
    expect(g["apply_rc"] == 0 and g["patch"], "with a patch the apply line runs it: rc %s %s" % (g["apply_rc"], g["apply_err"]))
    expect(sorted(g["changed_by_apply"]) == sorted(g["patched"]) and g["patched"] and not g["staged_by_apply"],
           "the apply line changes the patched files and stages none: %r vs %r, staged %r" % (g["changed_by_apply"], g["patched"], g["staged_by_apply"]))
    return "no patch: rc 0"


def the_names_in_the_prose_are_those_of_the_run(r):
    """The prose's file names and keys are read FROM the block and each must exist after the run."""
    _, _, chunk = block_lines()
    prose = prose_of(chunk)
    names = re.findall(r"`([^`]+)`", prose)
    paths = sorted({n for n in names if re.fullmatch(r"\.uak/[\w./-]+", n)})
    keys = sorted({n for n in names if re.fullmatch(r"[A-Z][a-z]+-[A-Z][A-Za-z]+", n)})
    for want in (".uak/ADOPTION.md", ".uak/adopt/proposed.patch", ".uak/adopt/issues-plan.md", ".uak/PROJECT.md"):
        expect(want in paths, "the block's prose names %s: %r" % (want, paths))
    expect("Pilot-Paths" in keys, "the block's prose names the key Pilot-Paths: %r" % keys)
    f = adopted(r, "applied")
    for name in paths:
        expect((f["d"] / name).exists(), "the prose names %s and the run left no such file" % name)
    for key in keys:
        expect(re.search(r"(?m)^%s: " % re.escape(key), f["project"] or ""), "the prose names the key %s and .uak/PROJECT.md has none" % key)
    return "%d names" % (len(paths) + len(keys))


def the_block_says_what_is_never_changed(r):
    _, _, chunk = block_lines()
    prose = prose_of(chunk)
    expect(re.search(r"changes no file the project already has", prose),
           "the block says the installer changes no file the project already has: %r" % prose)
    for key in SCENARIOS:
        f = adopted(r, key)
        expect(f["head"][0] == f["head"][1], "%s: the adoption made no commit" % key)
        bad = [n for n, h in f["before"].items() if f["after"].get(n) != h]
        expect(not bad, "%s: tracked files changed (bytes, mode) or gone after the adoption: %r" % (key, bad[:5]))
        lines = [l for l in f["status"].split("\n") if l]
        expect(lines and all(l.startswith("?? ") for l in lines), "%s: git status shows only new paths: %r" % (key, lines[:6]))
        own = sorted(n for n, b in f["own_before"].items() if b is None or f["own_after_last"][n] != b)
        expect(not own, "%s: untracked files of the team changed or gone: %r" % (key, own))
        # and again after the block's last command, for every file the reader did not choose to patch
        late = [n for n, h in f["before"].items() if n not in f["patched"] and f["after_last"].get(n) != h]
        expect(not late, "%s: tracked files changed (bytes, mode) or gone after the block's last command: %r" % (key, late[:5]))
    f = adopted(r)
    expect("apply it or leave it" in (f["adoption"] or ""), "ADOPTION.md says each proposal is applied or left")
    expect("## What was found" in (f["adoption"] or "") and "## Only you decide" in (f["adoption"] or "") and "## Proposals" in (f["adoption"] or ""),
           "ADOPTION.md lists the proposals and what only you decide: %r" % (f["adoption"] or "")[:300])
    expect(".mcp.json" in f["adoption"].split("## Only you decide", 1)[1], "ADOPTION.md names a file of the team's to merge by hand")
    return "no file of the team changed"


def the_teams_hooks_and_tests_do_what_the_block_says(r):
    _, _, chunk = block_lines()
    prose = prose_of(chunk)
    expect(re.search(r"hooks keep running", prose), "the block says the team's Git hooks keep running: %r" % prose)
    expect(re.search(r"test command\b.*\bonce", prose), "the block says the installer runs the project's test command once: %r" % prose)
    for key in SCENARIOS:
        f = adopted(r, key)
        expect(f["hook_runs"] == [False, f["cfg"]["hook"]], "%s: the team's hook ran on the setup commit, and not before: %r" % (key, f["hook_runs"]))
        if f["cfg"]["hook"]:
            expect(".uak/githooks/pre-commit" in f["adopt_out"], "%s: the installer prints how the kit's hooks are added" % key)
        if shutil.which("npm") and shutil.which("node"):
            expect(f["test_runs"] == 1, "%s: the team's test command ran once during the adoption: %d" % (key, f["test_runs"]))
    return "hook and test marks" if shutil.which("npm") else "hook marks (no npm here: the test's mark is not checked)"


TESTS = [the_adopt_block_is_at_most_twenty_lines, every_command_of_the_block_runs, the_commit_line_is_the_one_start_prints,
         the_commit_line_takes_none_of_the_teams_own_files, the_apply_line_is_true_with_nothing_to_propose,
         the_names_in_the_prose_are_those_of_the_run, the_block_says_what_is_never_changed,
         the_teams_hooks_and_tests_do_what_the_block_says]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    fails = 0
    with tempfile.TemporaryDirectory(prefix="uak-guide-adopt-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        for test in TESTS:
            if args.case and test.__name__ not in args.case:
                continue
            started = time.monotonic()
            try:
                note = test(runner)
                print("PASS %s (%s, %.2fs)" % (test.__name__, note, time.monotonic() - started))
            except Exception as exc:  # noqa: BLE001
                fails += 1
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:2500]))
    print("GUIDE_ADOPT_RESULT %s failed=%d" % ("PASS" if not fails else "FAIL", fails))
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
