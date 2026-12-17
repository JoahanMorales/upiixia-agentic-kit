#!/usr/bin/env python3
"""UAK-335: `install.sh --adopt TARGET` installs marathon into a project that already exists and changes no file that was there.
  adoption_changes_no_existing_file          a team project (own AGENTS.md, CLAUDE.md, .claude/settings.json with own hooks,
                                             .gitignore with no final newline, CRLF and read-only files, .codex/, .cursor/,
                                             GEMINI.md, an own .uak/ folder, own hooks, a workflow named like the kit's) reached
                                             through a link whose name starts with a dash and holds spaces and accents, with
                                             links, a pipe and a folder planted where the kit writes, and the caller's GIT_DIR
                                             pointing at another repository: every path that existed keeps its bytes, mode and
                                             modification time (.git included, but for uak.* keys of .git/config), status shows
                                             only new paths, no *.uak-new, nothing outside is written, no program of the
                                             project's Git config or hooks runs, and each taken name gets its sentence
  every_kit_edit_is_a_proposal_that_applies  .uak/adopt/proposed.patch: one section per file, `git apply --check` passes, it holds
                                             the .gitignore lines, the settings hooks (the guard, the team's own kept) and the
                                             AGENTS.md pointer; applied, the files read as the kit wants
  kit_rules_reach_agents_without_editing_agents_md  .uak/AGENTS.kit.md is the kit's text, .claude/CLAUDE.md imports it,
                                             AGENTS.md is the team's; ADOPTED and installed-files.txt say what was placed
  own_hooks_still_run                        core.hooksPath is not set over own hooks (the report says how the kit's are called)
                                             and the own hook runs on a commit; a project with no hooks gets .uak/githooks
  adoption_refuses_what_it_cannot_do_safely  not a repository root, a subfolder, no commit, a dirty tree, a staged change, an
                                             existing .uak/bin, --mode sprint, a linked worktree, a .uak that is a link, a
                                             read-only folder, --update of a project never adopted, a --check-timeout that is not 1
                                             to 86400 seconds: exit 2, one line, nothing written
  an_update_of_an_adopted_project_changes_nothing_of_the_team  `install.sh --update` of an adopted project goes the adopt
                                             way: no team file changes, the proposals are written again, a second update changes
                                             no byte
  an_interrupted_adoption_resumes            the team project, stopped after each step in turn (10 copied files, the proposals, the
                                             Git configuration, the own check, the four files, .uak/ADOPTED; on Windows the first,
                                             the third and the last only, for time) and finished: PROJECT.md, MAP.md, OWNERS.md,
                                             ADOPTION.md, proposed.patch and installed-files.txt are byte for byte those of the
                                             adoption that was never stopped (no line is normalised: none holds a date or a temp
                                             path; the date is in .uak/ADOPTED, not compared); a line of .uak/ADOPTING that leads
                                             out of the temporary clone is never acted on; a third run changes nothing
  an_adoption_cut_mid_test_resumes_after_the_fix  (not on Windows: no TERM there) a project with no CI whose test hangs, TERM while
                                             it runs: the test's process is gone; the fix is committed (with two files the stopped
                                             run placed: AGENTS.md, .claude/CLAUDE.md); the resumed run writes what
                                             a fresh adoption of the fixed project writes (0 CI files, not the kit's workflow); the
                                             test saw CI=1 and no variable of the caller's beyond the reduced environment
  the_own_check_is_bounded_and_said          --check-timeout 2 ends a hung test and every process under it, and the output and
                                             ADOPTION.md say UNVERIFIED, never passed; that run stopped after the four files, the
                                             fix committed, the resumed run writes them again (passes); --no-check runs nothing and
                                             says UNVERIFIED;
                                             a .codex that is a file and a .claude that is a link get a sentence that says the guard
                                             is NOT active there; with the team's core.hooksPath, the sentence names that folder
                                             and says the kit's hooks are not installed there (a name the reader hid: not shown)
Run: python3 kit/.uak/tests/test_adopt_takes_over_nothing.py [--case NAME] [--package KIT]"""
import argparse
import hashlib
import json
import os
import re
import shutil
import signal
import stat
import subprocess
import tempfile
import time
from pathlib import Path

from test_hack import resolve_binary

GIT = resolve_binary("git")
BASH = resolve_binary("bash")
STATE = {}


def expect(ok, msg):
    if not ok:
        raise AssertionError(msg)


def git(root, *args, check=True):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid", GIT_COMMITTER_NAME="t",
               GIT_COMMITTER_EMAIL="t@example.invalid", GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
    return subprocess.run([GIT, "-c", "core.fsmonitor=", "-C", str(root), *args], env=env, capture_output=True, text=True,
                          check=check, stdin=subprocess.DEVNULL, timeout=120)


def write(root, rel, data, mode=None):
    p = Path(root) / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data if isinstance(data, bytes) else data.encode("utf-8"))
    if mode is not None:
        p.chmod(mode)


def link(target, name):
    """A symbolic link, or False when this system does not let the test make one (Windows without the privilege)."""
    try:
        os.symlink(str(target), str(name))
        return True
    except (OSError, NotImplementedError, AttributeError):
        return False


def snapshot(root):
    """Every path under ROOT (.git included, never through a link): kind, sha256 of a regular file, mode, mtime."""
    out = {}
    for d, dirs, files in os.walk(str(root)):
        for n in dirs + files:
            p = os.path.join(d, n)
            st = os.lstat(p)
            rel = os.path.relpath(p, str(root)).replace(os.sep, "/")
            if stat.S_ISREG(st.st_mode):
                with open(p, "rb") as f:
                    h = hashlib.sha256(f.read()).hexdigest()
                out[rel] = ("f", h, st.st_mode, st.st_mtime_ns)
            elif stat.S_ISLNK(st.st_mode):
                out[rel] = ("l", os.readlink(p), 0, 0)
            elif stat.S_ISDIR(st.st_mode):
                out[rel] = ("d", "", st.st_mode, 0)
            else:
                out[rel] = ("o", "", st.st_mode, 0)
        dirs[:] = [n for n in dirs if not os.path.islink(os.path.join(d, n))]
    return out


def same_except(before, after, allowed=(), times=True):
    """Every path of BEFORE is in AFTER unchanged (a file: bytes, mode and, with TIMES, mtime); ALLOWED may differ."""
    bad = []
    for rel, v in before.items():
        if rel in allowed:
            continue
        w = after.get(rel)
        if w is None or w[:3] != v[:3] or (times and v[0] == "f" and w[3] != v[3]):
            bad.append(rel)
    return bad


def config_list(root):
    return set(git(root, "config", "--file", str(Path(root) / ".git/config"), "--list").stdout.splitlines())


def copy_project(src, dst):
    """A copy of a project, links as links, no pipe (a copy would block on it)."""
    for d, dirs, files in os.walk(str(src)):
        rel = os.path.relpath(d, str(src))
        os.makedirs(os.path.join(str(dst), rel), exist_ok=True)
        for n in dirs + files:
            p, q = os.path.join(d, n), os.path.join(str(dst), rel, n)
            st = os.lstat(p)
            if stat.S_ISLNK(st.st_mode):
                os.symlink(os.readlink(p), q)
            elif stat.S_ISREG(st.st_mode):
                shutil.copy2(p, q)
        dirs[:] = [n for n in dirs if not os.path.islink(os.path.join(d, n))]
    return Path(dst)


def install(pkg, *args, cwd=None, env=None, timeout=600):
    e = {k: v for k, v in os.environ.items() if not k.startswith("UAK_")}
    e.update(UAK_EXTERNAL_SKILLS="off", LC_ALL="C")
    if "home" in STATE:
        e["HOME"] = STATE["home"]   # the installer never sees the caller's home folder
    e.update(env or {})
    return subprocess.run([BASH, str(pkg.parent / "install.sh"), *args], cwd=cwd, env=e, capture_output=True, text=True,
                          errors="replace", stdin=subprocess.DEVNULL, timeout=timeout)


def small_project(base, name, hooks=False):
    root = Path(base) / name
    root.mkdir(parents=True)
    git(root, "init", "-q", "-b", "main")
    write(root, "README.md", "# small\n")
    write(root, "AGENTS.md", "team rules\n")
    write(root, ".gitignore", "node_modules/\n")
    if hooks:
        write(root, ".git/hooks/pre-commit", "#!/bin/sh\nexit 0\n", 0o755)
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "first")
    return root


def team_project(base):
    """The project of the plan's preamble, with what a real team has around it."""
    root = Path(base) / "proj Pérez"
    root.mkdir(parents=True)
    out = Path(base) / "outside"
    out.mkdir()
    git(root, "init", "-q", "-b", "main")
    write(root, "package.json", json.dumps({"name": "team", "private": True, "workspaces": ["server", "web"],
                                            "scripts": {"test": "node --test"}}, indent=2) + "\n")
    write(root, "server/package.json", json.dumps({"name": "server", "dependencies": {"express": "^4.19.0"}}) + "\n")
    write(root, "server/index.js", "module.exports = 1\n")
    # The project's own test leaves a mark when it runs: its CI command holds a value the reader hides, so it never runs.
    write(root, "server/index.test.js", "require('fs').writeFileSync(%s, 'ran')\n" % json.dumps((out / "test-ran").as_posix()))
    write(root, "web/package.json", json.dumps({"name": "web", "devDependencies": {"vite": "^5.0.0"}}) + "\n")
    write(root, "web/main.js", "console.log(1)\n")
    write(root, ".github/workflows/ci.yml", "name: ci\non: push\njobs:\n  test:\n    runs-on: ubuntu-latest\n    steps:\n"
          "      - run: API_TOKEN=" + "s3cr" + "etvalue42 npm test\n")
    write(root, ".github/workflows/uak.yml", "name: team-uak\non: push\njobs: {}\n")
    write(root, ".github/pull_request_template.md", "".join("line %d\n" % i for i in range(8)))
    write(root, "README.md", "# team\n")
    write(root, "AGENTS.md", "# Team agents\nNo kit here.")                      # no final newline
    write(root, "CLAUDE.md", "team claude rules\r\n")                              # CRLF
    write(root, ".claude/settings.json", json.dumps({"permissions": {"allow": ["Bash(npm test)"]}, "hooks": {
        "PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "echo team-hook"}]}]}}, indent=2) + "\n")
    write(root, ".claude/agents/team-agent.md", "team agent\n")
    write(root, ".codex/config.toml", "model = \"team\"\n")
    write(root, ".cursor/rules/team.mdc", "team cursor rule\n")
    write(root, "GEMINI.md", "team gemini\n")
    write(root, ".uak/notes.md", "the team's own .uak folder\n")
    write(root, "scripts/build.sh", "#!/bin/sh\necho build\r\n", 0o755)
    write(root, "docs/guide.md", "guide\r\nwith crlf\r\n")
    write(root, ".gitattributes", "*.png binary\n*.js filter=team\n")   # a filter only a user's ~/.gitconfig defines
    if os.name != "nt" and link(out / "agents-target", root / ".agents"):   # a TRACKED link out of the project where the kit writes
        (out / "agents-target").mkdir()
    write(root, ".git/hooks/pre-commit", "#!/bin/sh\necho ran > \"$(git rev-parse --git-dir)/own-hook-mark\"\n", 0o755)
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "first")
    write(root, "web/extra.js", "1\n")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "second")
    write(root, "scripts/ro.txt", "read only\n")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "third")
    (root / "scripts/ro.txt").chmod(0o444)
    write(root, "notes-untracked.txt", "mine\n")
    write(root, ".gitignore", "node_modules/")   # untracked, no final newline: the clone never had it
    write(base, "home/.gitconfig", "[filter \"team\"]\n\tclean = sh %s home-clean\n\tsmudge = sh %s home-smudge\n"
          % ((out / "mark.sh").as_posix(), (out / "mark.sh").as_posix()))
    # Programs the project's Git configuration names, and a hook adoption must never trigger: each writes a mark.
    mark = out / "mark.sh"
    write(out, "mark.sh", "#!/bin/sh\necho \"$1\" >> %s\ncat\n" % json.dumps((out / "marks").as_posix()), 0o755)
    for k, v in (("core.fsmonitor", "%s fsmonitor" % mark.as_posix()), ("filter.team.clean", "sh %s clean" % mark.as_posix()),
                 ("filter.team.smudge", "sh %s smudge" % mark.as_posix()), ("core.pager", "sh %s pager" % mark.as_posix()),
                 ("diff.external", "sh %s diff" % mark.as_posix())):
        git(root, "config", k, v)
    write(root, ".git/info/attributes", "* filter=team\n")
    write(root, ".git/hooks/post-checkout", "#!/bin/sh\necho post-checkout >> %s\n" % json.dumps((out / "marks").as_posix()), 0o755)
    # Planted where the installer writes: links (one to a file outside, one dangling), a pipe and a folder.
    write(out, "bashrc", "export SAFE=1\n")
    planted = ["tracked-link"] if os.path.islink(str(root / ".agents")) else []
    if link(out / "bashrc", root / ".claude/settings.json.uak-new"):
        link(out / "missing", root / ".mcp.json")
        planted.append("links")
    if hasattr(os, "mkfifo"):
        (root / ".cursor").mkdir(exist_ok=True)
        os.mkfifo(str(root / ".cursor/hooks.json"))
        planted.append("pipe")
    (root / ".gemini/settings.json").mkdir(parents=True)
    return root, out, planted


def adopted(pkg, base):
    """One adoption of the team project, shared by the cases that only read it (a case that changes it works on a copy)."""
    if "adopted" in STATE:
        return STATE["adopted"]
    base = Path(base)
    root, out, planted = team_project(base / "team")
    before = snapshot(root)
    cfg = config_list(root)
    other = small_project(base / "team", "other repo")
    other_before = snapshot(other)
    outside_before = snapshot(out)
    # The same project, never adopted, for the interrupted adoption (the pipe is made again: a copy skips it).
    pristine = copy_project(root, base / "team" / "pristine Pérez")
    if "pipe" in planted:
        os.mkfifo(str(pristine / ".cursor/hooks.json"))
    via = base / "team" / "-link José Pérez"
    target = via.name if link(root, via) else root.name
    r = install(pkg, "--adopt", "--pilot", "server/", "--harness", "claude,codex,cursor,gemini", "--", target, cwd=str(base / "team"),
                env={"GIT_DIR": str(other / ".git"), "GIT_WORK_TREE": str(other), "HOME": str(base / "team/home")})
    STATE["adopted"] = dict(root=root, out=out, planted=planted, before=before, cfg=cfg, r=r, other=other,
                            other_before=other_before, outside_before=outside_before, via=target, pristine=pristine,
                            env={"GIT_DIR": str(other / ".git"), "GIT_WORK_TREE": str(other), "HOME": str(base / "team/home")})
    return STATE["adopted"]


def adoption_changes_no_existing_file(pkg, tmp):
    a = adopted(pkg, tmp)
    r, root = a["r"], a["root"]
    expect(r.returncode == 0, "rc %d\n%s\n%s" % (r.returncode, r.stdout[-3000:], r.stderr[-3000:]))
    after = snapshot(root)
    bad = same_except(a["before"], after, allowed={".git/config"})
    expect(not bad, "paths that existed changed: %s" % bad[:20])
    added = config_list(root) - a["cfg"]
    expect(a["cfg"] <= config_list(root), "a key of .git/config was removed or changed")
    expect(all(k.startswith("uak.") for k in added), "the project gained keys other than uak.*: %s" % sorted(added))
    expect(not os.path.exists(a["out"] / "marks"), "a program of the project's Git config or a hook ran: %s"
           % (a["out"] / "marks").read_text() if (a["out"] / "marks").exists() else "")
    expect(not (a["out"] / "test-ran").exists(), "the project's test ran though its command holds a hidden value")
    expect(same_except(a["outside_before"], snapshot(a["out"])) == [] and set(snapshot(a["out"])) == set(a["outside_before"]),
           "something outside the project was written (a link was followed)")
    expect(same_except(a["other_before"], snapshot(a["other"])) == [] and set(snapshot(a["other"])) == set(a["other_before"]),
           "the repository of the caller's GIT_DIR was written")
    new = sorted(set(after) - set(a["before"]))
    expect(any(p.startswith(".uak/bin/") for p in new) and ".uak/ADOPTED" in new, "the kit was not placed: %s" % new[:10])
    expect(not [p for p in after if p.endswith(".uak-new") and p not in a["before"]], "a .uak-new was written")
    st = git(root, "-c", "core.fsmonitor=", "status", "--porcelain", "--untracked-files=normal").stdout
    expect(st and all(l.startswith("?? ") for l in st.splitlines()), "status lists a change of a tracked file:\n" + st)
    say = r.stdout
    expect(re.search(r"\.claude/settings\.json is yours.*guard is NOT active", say), "no sentence says the guard is not active:\n" + say)
    expect(re.search(r"AGENTS\.md is yours.*\.uak/AGENTS\.kit\.md", say), "no sentence for AGENTS.md:\n" + say)
    expect(re.search(r"\.gitignore is yours.*proposal", say), "no sentence for .gitignore")
    expect(re.search(r"\.github/workflows/uak\.yml is yours.*proposal", say), "no sentence for the workflow named like the kit's")
    expect(re.search(r"\.gemini/settings\.json is not a regular file \(a folder\)", say), "no sentence for the folder planted")
    expect(re.search(r"hidden", say) and not (root / ".uak/bin/smoke-project").exists(),
           "the hidden test command was not said, or an adapter was written from it")
    detail = []
    if "links" in a["planted"]:
        expect(re.search(r"\.mcp\.json is not a regular file \(a link\)", say), "no sentence for the dangling link")
        expect(re.search(r"\.claude/settings\.json\.uak-new", say) is None or "written" not in say.split(".claude/settings.json.uak-new")[1][:60],
               "the planted link is said to be written")
    else:
        detail.append("no symbolic links on this system: the planted links and the link to the target were not tried")
    if "pipe" in a["planted"]:
        expect(re.search(r"\.cursor/hooks\.json is not a regular file \(a pipe\)", say), "no sentence for the pipe")
    else:
        detail.append("no FIFO on this system")
    if "tracked-link" in a["planted"]:
        expect(re.search(r"\.agents is a link, not a folder: nothing of the kit's was written under it", say), "no sentence for the tracked link")
    else:
        detail.append("no tracked link on this system")
    return "%d paths kept, %d new%s" % (len(a["before"]), len(new), ("; " + "; ".join(detail)) if detail else "")


def every_kit_edit_is_a_proposal_that_applies(pkg, tmp):
    a = adopted(pkg, tmp)
    expect(a["r"].returncode == 0, "the adoption failed: " + a["r"].stdout[-2000:])
    patch = (a["root"] / ".uak/adopt/proposed.patch").read_text(encoding="utf-8")
    files = re.findall(r"^diff --git a/(\S+) b/", patch, re.M)
    expect(len(files) == len(set(files)), "a file has more than one section: %s" % files)
    for f in (".gitignore", ".gitattributes", ".claude/settings.json", "AGENTS.md", ".github/workflows/uak.yml",
              ".github/pull_request_template.md"):
        expect(f in files, "%s has no proposal: %s" % (f, files))
    for f in ("CLAUDE.md", "README.md", "package.json", ".mcp.json", ".cursor/hooks.json", ".gemini/settings.json",
              ".claude/settings.json.uak-new"):
        expect(f not in files, "%s should have no proposal" % f)
    sections = dict(zip(files, re.split(r"^diff --git ", patch, flags=re.M)[1:]))
    expect("+.uak-env" in sections[".gitignore"] and "+.env" in sections[".gitignore"], "the .gitignore lines are missing")
    expect("guard" in sections[".claude/settings.json"], "the settings hooks (the guard) are missing")
    expect(".uak/AGENTS.kit.md" in sections["AGENTS.md"], "the AGENTS.md pointer is missing")
    expect(sections[".gitignore"].count("@@") == 2 and sections["AGENTS.md"].count("@@") == 2, "more than one hunk in a file")
    work = copy_project(a["root"], Path(tmp) / "applied")
    chk = git(work, "apply", "--check", ".uak/adopt/proposed.patch", check=False)
    expect(chk.returncode == 0, "git apply --check refused it: " + chk.stderr)
    git(work, "apply", ".uak/adopt/proposed.patch")
    s = json.loads((work / ".claude/settings.json").read_text(encoding="utf-8"))
    cmds = [h.get("command", "") for g in s["hooks"]["PreToolUse"] for h in g.get("hooks", [])]
    expect("echo team-hook" in cmds and any("guard" in c for c in cmds), "the merged settings lost the team's hook or lack the guard")
    expect("Bash(npm test)" in s["permissions"]["allow"], "the team's permission is gone")
    gi = (work / ".gitignore").read_text(encoding="utf-8").splitlines()
    expect(gi[0] == "node_modules/" and ".uak-env" in gi, "the applied .gitignore glued or lost a line: %r" % gi[:3])
    expect((work / "AGENTS.md").read_text(encoding="utf-8").startswith("# Team agents\nNo kit here.\n"), "the team's text changed")
    return "%d files proposed, applies" % len(files)


def kit_rules_reach_agents_without_editing_agents_md(pkg, tmp):
    a = adopted(pkg, tmp)
    root = a["root"]
    expect(a["r"].returncode == 0, "the adoption failed")
    expect((root / ".uak/AGENTS.kit.md").read_bytes().replace(b"\r\n", b"\n") == (pkg / "AGENTS.md").read_bytes().replace(b"\r\n", b"\n"),
           ".uak/AGENTS.kit.md is not the kit's AGENTS.md")
    cl = (root / ".claude/CLAUDE.md").read_text(encoding="utf-8")
    expect("@../.uak/AGENTS.kit.md" in cl.splitlines() and "@../AGENTS.md" not in cl, ".claude/CLAUDE.md does not import the kit's rules")
    expect((root / "AGENTS.md").read_bytes() == b"# Team agents\nNo kit here.", "the team's AGENTS.md changed")
    ad = (root / ".uak/ADOPTED").read_text(encoding="utf-8")
    ver = (pkg / ".uak/VERSION").read_text(encoding="utf-8").strip()
    expect(re.search(r"\d{4}-\d{2}-\d{2}", ad) and ver in ad, ".uak/ADOPTED does not hold the date and the version: %r" % ad)
    listed = [l for l in (root / ".uak/installed-files.txt").read_text(encoding="utf-8").splitlines() if l and not l.startswith("#")]
    expect(listed and all(p not in a["before"] and (root / p).is_file() for p in listed),
           "installed-files.txt lists a path that existed or is not there: %s" % [p for p in listed if p in a["before"]][:5])
    for p in (".uak/bin/uak", ".uak/AGENTS.kit.md", ".claude/CLAUDE.md", ".uak/PROJECT.md", ".uak/ADOPTION.md"):
        expect(p in listed, "%s is not listed" % p)
    for p in ("PROJECT.md", "MAP.md", "OWNERS.md", "ADOPTION.md"):
        expect((root / ".uak" / p).is_file(), ".uak/%s was not written" % p)
    pm = (root / ".uak/PROJECT.md").read_text(encoding="utf-8")
    expect("Plan-Channel: claims" in pm and "Mode: marathon" in pm, "PROJECT.md is not the adopted one")
    expect("Pilot-Paths: server/" in pm.splitlines(), "the --pilot value is not Pilot-Paths in PROJECT.md")
    last = [l for l in a["r"].stdout.splitlines() if l.strip()][-1]
    expect("bash .uak/bin/uak start" in last, "the last line is not the command that starts the work: %r" % last)
    return "rules reach Claude Code and the others' pointer is a proposal"


def own_hooks_still_run(pkg, tmp):
    a = adopted(pkg, tmp)
    root = a["root"]
    expect(a["r"].returncode == 0, "the adoption failed")
    expect(git(root, "config", "--get", "core.hooksPath", check=False).stdout.strip() == "", "core.hooksPath was set over own hooks")
    expect(re.search(r"git hooks of its own.*\.uak/githooks", a["r"].stdout), "the report does not say how the kit's hooks are called")
    work = copy_project(root, Path(tmp) / "hooked")
    for k in ("core.fsmonitor", "filter.team.clean", "filter.team.smudge", "core.pager", "diff.external"):
        git(work, "config", "--unset", k)
    (work / ".git/info/attributes").unlink()
    write(work, "README.md", "# team, edited\n")
    git(work, "add", "README.md")
    git(work, "commit", "-q", "-m", "after adoption")
    expect((work / ".git/own-hook-mark").exists(), "the team's own pre-commit did not run")
    bare = small_project(tmp, "no hooks at all")
    git(bare, "checkout", "-q", "--detach")   # a detached HEAD: adopted as it is, still detached after
    head = (bare / ".git/HEAD").read_bytes()
    r = install(pkg, "--adopt", "--harness", "claude", "--no-mcp", str(bare))
    expect((bare / ".git/HEAD").read_bytes() == head, "HEAD moved")
    expect(r.returncode == 0, "rc %d: %s %s" % (r.returncode, r.stdout[-1500:], r.stderr[-1500:]))
    expect(git(bare, "config", "--get", "core.hooksPath", check=False).stdout.strip() == ".uak/githooks",
           "a project with no hooks did not get the kit's hooks path")
    return "own hook ran; a hook-less project got .uak/githooks"


def adoption_refuses_what_it_cannot_do_safely(pkg, tmp):
    base = Path(tmp) / "refusals"
    cases = []
    plain = base / "plain folder"
    write(plain, "a.txt", "x\n")
    cases.append(("not a repository", plain, [], "not the top folder of a Git repository"))
    repo = small_project(base, "repo")
    cases.append(("a subfolder", repo / "sub", [], "not the top folder of a Git repository"))
    write(repo, "sub/x.txt", "x\n")
    empty = base / "empty"
    empty.mkdir()
    git(empty, "init", "-q")
    cases.append(("no commit", empty, [], "nothing to adopt: install with --mode"))
    dirty = small_project(base, "dirty")
    write(dirty, "README.md", "# changed\n")
    cases.append(("a dirty tree", dirty, [], "commit or stash first: adoption compares with HEAD"))
    staged = small_project(base, "staged")
    write(staged, "new.txt", "n\n")
    git(staged, "add", "new.txt")
    cases.append(("a staged change", staged, [], "commit or stash first: adoption compares with HEAD"))
    hasbin = small_project(base, "has bin")
    write(hasbin, ".uak/bin/uak", "#!/bin/sh\n")
    cases.append(("an existing .uak/bin", hasbin, [], "already has .uak/bin"))
    sprint = small_project(base, "sprint")
    cases.append(("--mode sprint", sprint, ["--mode", "sprint"],
                  "adoption installs marathon; a hackathon starts a new repository with --mode sprint"))
    wt_main = small_project(base, "main checkout")
    wt = base / "linked worktree"
    git(wt_main, "worktree", "add", "-q", "-b", "side", str(wt))
    cases.append(("a linked worktree", wt, [], "is a linked worktree: adopt the repository from its main checkout"))
    badpilot = small_project(base, "bad pilot")
    cases.append(("a --pilot outside the project", badpilot, ["--pilot", "../x/"], "--pilot takes paths"))
    nopilot = small_project(base, "missing pilot")
    cases.append(("a --pilot not in the project", nopilot, ["--pilot", "server/"], "which is not in the project"))
    for bad in ("0", "abc", "86401"):
        cases.append(("--check-timeout %s" % bad, sprint, ["--check-timeout", bad], "--check-timeout takes whole seconds from 1 to 86400"))
    never = small_project(base, "never adopted")
    cases.append(("--update of a project never adopted", never, ["--update"], "was not adopted"))
    detail = []
    out = base / "outside-uak"
    out.mkdir()
    linked = small_project(base, "uak link")
    if link(out, linked / ".uak"):
        cases.append(("a .uak that is a link", linked, [], "is a link"))
    else:
        detail.append("no symbolic links: the .uak link was not tried")
    ro = small_project(base, "read only")
    if os.name != "nt" and hasattr(os, "geteuid") and os.geteuid() != 0:
        ro.chmod(0o555)
        cases.append(("a read-only folder", ro, [], "cannot be written"))
    else:
        detail.append("no read-only folder for this user (Windows or root)")
    wholes = {p: snapshot(p.parent) for _, p, _, _ in cases}
    outside = snapshot(out)
    for name, target, extra, words in cases:
        r = install(pkg, "--adopt", *extra, str(target))
        lines = [l for l in r.stderr.splitlines() if l.strip()]
        expect(r.returncode == 2, "%s: rc %d (%s)" % (name, r.returncode, (r.stdout + r.stderr)[-800:]))
        expect(len(lines) == 1 and words in lines[0], "%s: not one line saying %r: %r" % (name, words, lines))
        expect(r.stdout.strip() == "", "%s: printed more: %r" % (name, r.stdout[-400:]))
        now = snapshot(target.parent)
        expect(set(now) == set(wholes[target]) and not same_except(wholes[target], now), "%s: something was written" % name)
    expect(set(snapshot(out)) == set(outside), "a file was written through the .uak link")
    inner = small_project(base, "inner")
    whole = snapshot(inner)
    r = install(pkg, "--adopt", str(inner), env={"UAK_ADOPT_INNER": "1"})
    expect(r.returncode == 2 and "inside an adoption" in r.stderr and snapshot(inner) == whole,
           "an adoption started from inside another one (the plain installer of a clone) was not refused: %r" % r.stderr[-300:])
    if ro.exists():
        ro.chmod(0o755)
    return "%d refusals%s" % (len(cases), ("; " + "; ".join(detail)) if detail else "")


def an_update_of_an_adopted_project_changes_nothing_of_the_team(pkg, tmp):
    a = adopted(pkg, tmp)
    expect(a["r"].returncode == 0, "the adoption failed")
    work = copy_project(a["root"], Path(tmp) / "update Pérez")
    team = {k: v for k, v in snapshot(work).items() if k in a["before"]}
    os.remove(str(work / ".uak/adopt/proposed.patch"))
    r = install(pkg, "--update", "--mode", "marathon", str(work))
    expect(r.returncode == 0, "rc %d: %s %s" % (r.returncode, r.stdout[-2000:], r.stderr[-2000:]))
    after = snapshot(work)
    bad = same_except(team, after, allowed={".git/config"})
    expect(not bad, "the update changed files of the team: %s" % bad[:10])
    expect(not [p for p in after if p.endswith(".uak-new") and p not in team], "the update wrote a .uak-new")
    patch = work / ".uak/adopt/proposed.patch"
    expect(patch.is_file() and git(work, "apply", "--check", ".uak/adopt/proposed.patch", check=False).returncode == 0,
           "the proposals were not written again, or do not apply")
    st = git(work, "status", "--porcelain").stdout
    expect(all(l.startswith("?? ") for l in st.splitlines()), "a tracked file changed:\n" + st)
    after = snapshot(work)   # the test's own `git status` above may rewrite .git/index: the reference is taken now
    r2 = install(pkg, "--adopt", "--update", str(work))
    expect(r2.returncode == 0, "the second update failed: %s" % r2.stdout[-1500:])
    again = snapshot(work)
    expect(set(again) == set(after) and not same_except(after, again, allowed={".git/config"}, times=False),
           "a second update changed bytes: %s" % same_except(after, again, times=False)[:10])
    return "team files kept, proposals rewritten, second update byte-identical"


WRITTEN = (".uak/PROJECT.md", ".uak/MAP.md", ".uak/OWNERS.md", ".uak/ADOPTION.md", ".uak/adopt/proposed.patch",
           ".uak/installed-files.txt")


def differing(ref, root):
    """The files adoption writes whose bytes differ between two adopted projects (a file missing in either counts)."""
    bad = []
    for rel in WRITTEN:
        a, b = Path(ref) / rel, Path(root) / rel
        if not (a.is_file() and b.is_file() and a.read_bytes() == b.read_bytes()):
            bad.append(rel)
    return bad


def an_interrupted_adoption_resumes(pkg, tmp):
    a = adopted(pkg, tmp)
    expect(a["r"].returncode == 0, "the adoption failed")
    root = a["pristine"]
    before = snapshot(root)
    marks = a["out"] / "marks"
    marked = marks.read_bytes() if marks.exists() else b""   # the other cases' own git calls in copies may write some
    args = ["--adopt", "--pilot", "server/", "--harness", "claude,codex,cursor,gemini", "--", str(root)]
    stops = ["copy:10", "patch", "config", "check", "write", "adopted"]
    if os.name == "nt":
        stops = ["copy:10", "config", "adopted"]
    for stop in stops:
        r1 = install(pkg, *args, env=dict(a["env"], UAK_ADOPT_FAIL_AT=stop))
        expect(r1.returncode == 1, "the run stopped at %s said rc %d: %s" % (stop, r1.returncode, (r1.stdout + r1.stderr)[-1500:]))
        expect((root / ".uak/ADOPTING").is_file(), "a run stopped at %s leaves no sign that it can be resumed" % stop)
        expect("again" in r1.stderr, "the run stopped at %s does not say to run it again" % stop)
    # A line of .uak/ADOPTING that leads out of the temporary clone is never acted on (the run's temp folder is TMP below).
    tmpdir = Path(tmp) / "resume temp" / "t"
    tmpdir.mkdir(parents=True)
    victim = Path(tmp) / "resume temp" / "victim"
    write(victim.parent, victim.name, "not the kit's\n")
    with open(str(root / ".uak/ADOPTING"), "a", encoding="utf-8") as f:
        f.write("../../../victim\n")
    r2 = install(pkg, *args, env=dict(a["env"], TMPDIR=str(tmpdir)))
    expect(r2.returncode == 0, "the last run did not finish: %s %s" % (r2.stdout[-2000:], r2.stderr[-1000:]))
    expect(victim.is_file(), "a line of .uak/ADOPTING removed a file outside the temporary clone")
    expect(not (root / ".uak/ADOPTING").exists() and (root / ".uak/ADOPTED").is_file(), "the last run did not complete")
    bad = differing(a["root"], root)
    expect(not bad, "after a resume these differ from the adoption that was never stopped: %s\n%s" % (
        bad, "".join(subprocess.run(["diff", str(a["root"] / p), str(root / p)], capture_output=True, text=True).stdout[:1500]
                     for p in bad if shutil.which("diff"))))
    expect(r2.stdout.count("guard is NOT active") == a["r"].stdout.count("guard is NOT active"), "the resumed run says other sentences")
    done = snapshot(root)
    expect(not same_except(before, done, allowed={".git/config"}), "a file of the project changed")
    kit_bin = [p for p in snapshot(pkg / ".uak/bin") if (pkg / ".uak/bin" / p).is_file() and "__pycache__" not in p]
    missing = [p for p in kit_bin if not (root / ".uak/bin" / p).is_file()]
    expect(not missing, "files of the engine are missing after the resume: %s" % missing[:5])
    expect(not [p for p in done if p.endswith(".uak-new") and p not in before], "the resume wrote a .uak-new")
    listed = set(l for l in (root / ".uak/installed-files.txt").read_text(encoding="utf-8").splitlines() if l and not l.startswith("#"))
    new = set(p for p, v in done.items() if v[0] == "f" and p not in before and not p.startswith(".git/"))
    expect(new <= listed, "installed-files.txt misses files the stopped run placed: %s" % sorted(new - listed)[:5])
    r3 = install(pkg, *args, env=a["env"])
    expect(r3.returncode == 2, "a third run did not refuse: rc %d" % r3.returncode)
    third = snapshot(root)
    expect(set(third) == set(done) and not same_except(done, third), "the third run changed something")
    expect((marks.read_bytes() if marks.exists() else b"") == marked, "a program of the project's Git config or a hook ran")
    return "stopped at %s, resumed: the six files are those of an adoption never stopped; a third run refused" % ", ".join(stops)


def alive(pid):
    if os.name == "nt":
        return str(pid) in subprocess.run(["tasklist", "/FI", "PID eq %d" % pid, "/NH"], capture_output=True, text=True).stdout
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def node_project(base, name, out, extra=None):
    """A project with no CI whose `npm test` writes its environment and its pid to OUT, then never ends."""
    root = Path(base) / name
    root.mkdir(parents=True)
    git(root, "init", "-q", "-b", "main")
    write(root, "package.json", json.dumps({"name": "p", "scripts": {"test": "node hang.js"}}) + "\n")
    write(root, "server/index.js", "module.exports = 1\n")
    write(root, "hang.js", "const fs = require('fs');\nfs.writeFileSync(%s, JSON.stringify(process.env));\n"
          "fs.writeFileSync(%s, String(process.pid));\nsetInterval(() => {}, 1000);\n"
          % (json.dumps((Path(out) / "env.json").as_posix()), json.dumps((Path(out) / "pid").as_posix())))
    write(root, "README.md", "# p\n")
    write(root, ".gitignore", "node_modules/\n")   # no AGENTS.md: the kit's is placed
    for rel, data in (extra or {}).items():
        write(root, rel, data)
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "first")
    return root


def fix_test(root, also=()):
    write(root, "hang.js", "process.exit(0)\n")
    git(root, "add", "hang.js", *also)
    git(root, "commit", "-q", "-m", "a test that ends")


def an_adoption_cut_mid_test_resumes_after_the_fix(pkg, tmp):
    if os.name == "nt" or not hasattr(signal, "SIGTERM") or not shutil.which("npm"):
        return "not run here (Windows has no TERM a bash can trap, or no npm)"
    base = Path(tmp) / "cut mid test"
    out = base / "out"
    out.mkdir(parents=True)
    root = node_project(base, "proj", out)
    ref = copy_project(root, base / "reference")
    fix_test(ref)
    e = {k: v for k, v in os.environ.items() if not k.startswith(("UAK_", "GIT_"))}
    e.update(UAK_EXTERNAL_SKILLS="off", LC_ALL="C", ADOPT_CANARY="must-not-reach-the-test", HOME=STATE["home"])
    # Output to files, never pipes: a process left alive would hold a pipe open and the test would wait on it.
    with open(str(base / "stdout"), "wb") as so, open(str(base / "stderr"), "wb") as se:
        p = subprocess.Popen([BASH, str(pkg.parent / "install.sh"), "--adopt", "--harness", "claude", "--no-mcp", str(root)], env=e,
                             stdin=subprocess.DEVNULL, stdout=so, stderr=se)
    pid, ended = None, False
    try:
        for _ in range(900):
            if (out / "pid").is_file() and (out / "pid").read_text().strip():
                pid = int((out / "pid").read_text().strip())
                break
            if p.poll() is not None:
                break
            time.sleep(0.1)
        expect(pid is not None, "the project's test never started: %r" % (base / "stderr").read_text(errors="replace")[-1500:])
        p.send_signal(signal.SIGTERM)
        try:
            p.wait(timeout=30)
            ended = True
        except subprocess.TimeoutExpired:
            pass
    finally:
        if p.poll() is None:
            p.kill()
            p.wait()
        gone = pid is None
        for _ in range(50):
            if pid is None or not alive(pid):
                gone = True
                break
            time.sleep(0.1)
        if not gone:
            os.kill(pid, signal.SIGKILL)   # never leave the hung test behind, red or green
    err = (base / "stderr").read_text(errors="replace")
    expect(ended, "the adoption did not end within 30 s of a TERM while the project's test ran")
    expect(p.returncode == 130 and "interrupted" in err, "rc %s: %r" % (p.returncode, err[-600:]))
    expect(gone, "the project's test outlived the interrupted adoption")
    expect((root / ".uak/ADOPTING").is_file(), "the interrupted run left no sign that it can be resumed")
    seen = json.loads((out / "env.json").read_text(encoding="utf-8"))
    expect("ADOPT_CANARY" not in seen and seen.get("CI") == "1" and seen.get("PATH"),
           "the test's environment is not the reduced one: %s" % sorted(seen)[:30])
    # The fix is committed with two files the stopped run placed (git add of more than the fix): they are still the kit's.
    fix_test(root, also=("AGENTS.md", ".claude/CLAUDE.md"))
    r2 = install(pkg, "--adopt", "--harness", "claude", "--no-mcp", str(root))
    expect(r2.returncode == 0, "the resumed run failed: %s %s" % (r2.stdout[-1500:], r2.stderr[-1500:]))
    r1 = install(pkg, "--adopt", "--harness", "claude", "--no-mcp", str(ref))
    expect(r1.returncode == 0, "the fresh adoption failed: %s %s" % (r1.stdout[-1500:], r1.stderr[-1500:]))
    report = (root / ".uak/ADOPTION.md").read_text(encoding="utf-8")
    expect(" 0 CI file(s), 0 shared file(s)" in report and "it passes on HEAD" in report, "the resumed report:\n" + report[:1500])
    bad = differing(ref, root)
    expect(not bad, "the resumed run wrote other files than a fresh adoption of the fixed project: %s" % bad)
    listed = (root / ".uak/installed-files.txt").read_text(encoding="utf-8").splitlines()
    expect(".uak/bin/smoke-project" in listed and ".uak/bin/.smoke-project.provenance" in listed,
           "the adapter the cut run's check wrote is not listed as placed")
    expect(git(root, "config", "--get", "core.hooksPath", check=False).stdout.strip() == ".uak/githooks"
           and "core.hooksPath=.uak/githooks" in r2.stdout, "the resumed run did not keep or say the kit's hooks path")
    return "TERM mid-test ended the test; resumed after the fix, the six files are a fresh adoption's"


def the_own_check_is_bounded_and_said(pkg, tmp):
    base = Path(tmp) / "bounded"
    out = base / "out"
    out.mkdir(parents=True)
    if not shutil.which("npm"):
        return "not run here (no npm)"
    try:
        return bounded_and_said(pkg, base, out)
    finally:   # never leave the hung test behind, red or green
        pid = (out / "pid").read_text().strip() if (out / "pid").is_file() else ""
        if pid.isdigit() and alive(int(pid)):
            if os.name == "nt":
                subprocess.run(["taskkill", "/F", "/T", "/PID", pid], capture_output=True)
            else:
                os.kill(int(pid), signal.SIGKILL)


def bounded_and_said(pkg, base, out):
    root = node_project(base, "proj", out, {".codex": "a file where the kit makes a folder\n",
                                            "team-hooks/pre-commit": "#!/bin/sh\nexit 0\n"})
    git(root, "config", "core.hooksPath", "team-hooks")
    skipped = copy_project(root, base / "no check")
    detail = []
    outside = base / "outside"
    outside.mkdir()
    linked = link(outside, root / ".claude")
    if not linked:
        detail.append("no symbolic links: the .claude link was not tried")
    began = time.time()
    r = install(pkg, "--adopt", "--no-mcp", "--check-timeout", "2", str(root),
                env={"ADOPT_CANARY": "must-not-reach-the-test", "UAK_ADOPT_FAIL_AT": "write"}, timeout=120)
    took = time.time() - began
    expect(r.returncode == 1 and "UAK_ADOPT_FAIL_AT=write" in r.stderr, "rc %d: %s %s" % (r.returncode, r.stdout[-1500:], r.stderr[-1500:]))
    say = r.stdout
    expect(re.search(r"did not end within 2 s \(--check-timeout\).*UNVERIFIED, not passed", say), "no UNVERIFIED sentence:\n" + say[-2000:])
    report = (root / ".uak/ADOPTION.md").read_text(encoding="utf-8")
    expect("- The project's own check: UNVERIFIED: its test command did not end within 2 s" in report and "passes" not in report,
           "ADOPTION.md does not say UNVERIFIED:\n" + report[:1500])
    if (out / "pid").is_file():
        pid = int((out / "pid").read_text().strip())
        for _ in range(50):
            if not alive(pid):
                break
            time.sleep(0.1)
        expect(not alive(pid), "the hung test outlived its bound")
        seen = json.loads((out / "env.json").read_text(encoding="utf-8"))
        expect("ADOPT_CANARY" not in seen and seen.get("CI") == "1", "the test's environment is not the reduced one: %s" % sorted(seen)[:30])
        expect("your project's test ran with a reduced environment" in say, "the reduced environment is not said")
    else:
        expect(os.name == "nt", "the project's test did not start within 2 s on a system where it should")
        detail.append("the test had not started within 2 s: its environment was not looked at")
    expect(took < 90, "a 2 s bound took %d s" % took)
    expect(re.search(r"\.codex is a file, not a folder: nothing of the kit's was written under it.*guard of the kit is NOT active in Codex", say),
           "no sentence for the .codex file:\n" + say[-2000:])
    if linked:
        expect(re.search(r"\.claude is a link, not a folder: nothing of the kit's was written under it.*guard of the kit is NOT active in Claude Code", say),
               "no sentence for the .claude link")
        expect(not os.listdir(str(outside)), "something was written through the .claude link")
    hooks = [l for l in say.splitlines() if "git hooks of its own" in l]
    expect(hooks and "team-hooks" in hooks[0] and "NOT installed in team-hooks" in hooks[0] and "git hooks folder" not in hooks[0],
           "the hooks sentence does not name the team's hooks folder: %r" % hooks)
    # The fix is committed; the resumed run writes the four files again from its own check: no UNVERIFIED is left. A file
    # of those four that .uak/ADOPTING does not list (here OWNERS.md, made the team's) is not adoption's: kept, and said.
    fix_test(root)
    adopting = root / ".uak/ADOPTING"
    adopting.write_text("".join(l for l in adopting.read_text(encoding="utf-8").splitlines(True) if l.strip() != ".uak/OWNERS.md"),
                        encoding="utf-8")
    write(root, ".uak/OWNERS.md", "the team's own owners\n")
    r = install(pkg, "--adopt", "--no-mcp", "--check-timeout", "120", str(root))
    expect(r.returncode == 0, "the resumed run: rc %d: %s %s" % (r.returncode, r.stdout[-1500:], r.stderr[-1500:]))
    expect((root / ".uak/OWNERS.md").read_text(encoding="utf-8") == "the team's own owners\n"
           and ".uak/OWNERS.md is there and this adoption did not place it: kept" in r.stdout,
           "a file adoption did not place was written over, or not said:\n" + r.stdout[-1500:])
    report = (root / ".uak/ADOPTION.md").read_text(encoding="utf-8")
    expect("it passes on HEAD" in report and "UNVERIFIED" not in report, "the resumed run kept the stopped run's report:\n" + report[:1500])
    for f in ("pid", "env.json"):
        if (out / f).exists():
            (out / f).unlink()
    git(skipped, "config", "core.hooksPath", "team\thooks")   # a name the reader hides: never shown, in part or whole
    r = install(pkg, "--adopt", "--harness", "claude", "--no-mcp", "--no-check", str(skipped), timeout=120)
    expect(r.returncode == 0, "--no-check: rc %d: %s" % (r.returncode, r.stderr[-1500:]))
    expect(re.search(r"not run \(--no-check\): UNVERIFIED, not passed", r.stdout) and not (out / "pid").exists(),
           "--no-check ran the test or did not say UNVERIFIED:\n" + r.stdout[-1500:])
    report = (skipped / ".uak/ADOPTION.md").read_text(encoding="utf-8")
    expect("- The project's own check: UNVERIFIED: not run (`--no-check`)" in report, "ADOPTION.md after --no-check:\n" + report[:1200])
    hooks = [l for l in r.stdout.splitlines() if "git hooks of its own" in l]
    expect(hooks and "the folder core.hooksPath names" in hooks[0] and "UAK_HIDDEN" not in hooks[0],
           "a hooks path the reader hid is shown: %r" % hooks)
    return "cut at 2 s in %d s, UNVERIFIED said, rewritten after the fix; --no-check said%s" % (took, ("; " + "; ".join(detail)) if detail else "")


TESTS = [adoption_changes_no_existing_file, every_kit_edit_is_a_proposal_that_applies,
         kit_rules_reach_agents_without_editing_agents_md, own_hooks_still_run, adoption_refuses_what_it_cannot_do_safely,
         an_update_of_an_adopted_project_changes_nothing_of_the_team, an_interrupted_adoption_resumes,
         an_adoption_cut_mid_test_resumes_after_the_fix, the_own_check_is_bounded_and_said]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case")
    args = parser.parse_args()
    ok_all = True
    with tempfile.TemporaryDirectory(prefix="uak-adopt-") as tmp:
        tmp = os.path.realpath(tmp)
        STATE["home"] = os.path.join(tmp, "home")
        os.makedirs(STATE["home"])
        for test in TESTS:
            if args.case and test.__name__ != args.case:
                continue
            try:
                print("PASS %s (%s)" % (test.__name__, test(args.package.resolve(), tmp)), flush=True)
            except Exception as exc:  # noqa: BLE001
                ok_all = False
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:3000]), flush=True)
        for d, dirs, files in os.walk(tmp):   # read-only files and folders of the fixtures, so the folder can go
            for n in dirs + files:
                p = os.path.join(d, n)
                if not os.path.islink(p):
                    try:
                        os.chmod(p, 0o755)
                    except OSError:
                        pass
    print("ADOPT_TAKES_OVER_NOTHING_RESULT " + ("PASS" if ok_all else "FAIL"))
    return 0 if ok_all else 1


if __name__ == "__main__":
    raise SystemExit(main())
