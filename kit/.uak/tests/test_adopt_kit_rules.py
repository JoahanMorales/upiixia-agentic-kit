#!/usr/bin/env python3
"""UAK-343: in an adopted project `uak lint` judges the kit's files, not the team's, and `uak doctor` says when the guard
is not installed or the team's AGENTS.md does not point to the kit's rules. Fixtures are made by the real `install.sh --adopt`.
  lint_budget_reads_the_kits_rules_file     .uak/ADOPTED: the 100 lines / 1300 words budget is that of .uak/AGENTS.kit.md; the
                                            team's AGENTS.md (122 lines) is not budgeted; 101 lines or 1301 words still fail
  the_teams_pr_template_is_not_linted       the team's 10-line template passes; a template whose hash is the kit's still needs 5 lines
  a_plain_install_lints_as_before           without .uak/ADOPTED both rules are today's (the two failures of the report)
  doctor_fails_without_the_guard_hook       a table of settings files and what doctor's check says (run as doctor runs it): silent
                                            only when a PreToolUse entry whose matcher covers Bash runs the project's
                                            .uak/bin/guard as the kit wires it, hooks are not disabled and the file is valid JSON of 128 KB at most
  doctor_ways_out_lead_to_silence           each way out doctor prints, followed as written, leaves doctor silent about the guard
  doctor_warns_until_agents_md_points_to_the_kit   WARN in an adopted project, with the line to add; gone once added; no WARN
                                            when AGENTS.md is the kit's own text or the project is not adopted
  doctor_lines_have_spanish                 each line of doctor's kit-rules block has its own row in workspace.js NOTES and its
                                            Spanish keeps the commands and paths byte for byte
Run: python3 kit/.uak/tests/test_adopt_kit_rules.py [--case NAME] [--package KIT]"""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from test_hack import resolve_binary

GIT = resolve_binary("git")
BASH = resolve_binary("bash")
STATE = {}
NOT_WINDOWS = os.name != "nt"   # Linux and macOS (round 4: it was named LINUX, yet its rows ran on macOS too)
CAP = 131072   # the size of .claude/settings.json doctor reads, in bytes (round 4: 128 KB, was 1 MB)
POINTER = "The UPIIXIA Agentic Kit is installed here: read and follow .uak/AGENTS.kit.md (its rules for every agent)."


def expect(ok, msg):
    if not ok:
        raise AssertionError(msg)


def clean_env(extra=None):
    e = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "UAK_", "CLAUDE"))}
    e.update(LC_ALL="C", UAK_EXTERNAL_SKILLS="off", HOME=STATE["home"], GIT_CONFIG_NOSYSTEM="1")
    e.update(extra or {})
    return e


def git(root, *args):
    return subprocess.run([GIT, "-c", "core.fsmonitor=", "-c", "maintenance.auto=false", "-c", "gc.auto=0", "-C", str(root), *args],
                          env=clean_env(), capture_output=True, text=True, check=True, stdin=subprocess.DEVNULL, timeout=120)


def write(root, rel, data):
    p = Path(root) / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data if isinstance(data, bytes) else data.encode("utf-8"))


def team_project(base, name, own_settings):   # own_settings False: the team has no .claude, no AGENTS.md, no template
    """A team's repository: history, own tests, CI, a hook, README, a long AGENTS.md and its own PR template."""
    root = Path(base) / name
    root.mkdir(parents=True)
    git(root, "init", "-q", "-b", "main")
    write(root, "package.json", json.dumps({"name": name, "scripts": {"test": "node --test"}}) + "\n")
    write(root, "src/index.js", "module.exports = 1\n")
    write(root, "src/index.test.js", "require('assert').ok(true)\n")
    write(root, ".github/workflows/ci.yml", "name: ci\non: push\njobs:\n  t:\n    runs-on: ubuntu-latest\n    steps:\n      - run: npm test\n")
    write(root, "README.md", "# team\n")
    if own_settings:
        write(root, "AGENTS.md", "# Team rules\n" + "".join("rule %d of the team, in a few words\n" % i for i in range(121)))
        write(root, ".github/pull_request_template.md", "".join("template line %d\n" % i for i in range(10)))
    if own_settings:
        write(root, ".claude/settings.json", json.dumps({"permissions": {"allow": ["Bash(npm test)"]}}, indent=2) + "\n")
    write(root, ".git/hooks/pre-commit", "#!/bin/sh\nexit 0\n")
    os.chmod(str(root / ".git/hooks/pre-commit"), 0o755)
    git(root, "add", "-A")
    git(root, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "-m", "first")
    return root


def adopt(pkg, root):
    r = subprocess.run([BASH, str(pkg.parent / "install.sh"), "--adopt", "--no-mcp", "--no-check", "--harness", "claude", str(root)],
                       env=clean_env(), capture_output=True, text=True, errors="replace", stdin=subprocess.DEVNULL, timeout=300)
    expect(r.returncode == 0 and (root / ".uak/ADOPTED").is_file(), "the adoption of the fixture failed: %s %s" % (r.stdout[-800:], r.stderr[-800:]))


def fixtures(pkg, tmp):
    """Two adopted projects, made once: A has its own .claude/settings.json (no guard in it), B has no .claude, AGENTS.md or PR template (the kit creates them)."""
    if "a" not in STATE:
        base = Path(tmp) / "fix"
        a = team_project(base, "team-a", True)
        b = team_project(base, "team-b", False)
        adopt(pkg, a)
        adopt(pkg, b)
        STATE["a"], STATE["b"] = a, b
    return STATE["a"], STATE["b"]


def run(root, *cmd, agent=True):
    env = clean_env({"UAK_AGENT": "probe-1"} if agent else None)
    r = subprocess.run([BASH, *cmd], cwd=str(root), env=env, capture_output=True, text=True, errors="replace",
                       stdin=subprocess.DEVNULL, timeout=120)
    return r.returncode, r.stdout + r.stderr


def lint(root):
    return run(root, ".uak/bin/uak", "lint")


def doctor(root):
    return run(root, ".uak/bin/doctor")


def lines_with(out, word):
    return [ln for ln in out.splitlines() if word in ln]


class Kept:
    """Put a file back the way it was (or remove it if it was not there)."""

    def __init__(self, path):
        self.path = Path(path)

    def __enter__(self):
        self.before = self.path.read_bytes() if self.path.is_file() else None
        return self

    def __exit__(self, *a):
        if self.before is None:
            if self.path.exists():
                self.path.unlink()
        else:
            self.path.write_bytes(self.before)


def lint_budget_reads_the_kits_rules_file(pkg, tmp):
    a, b = fixtures(pkg, tmp)
    expect(len((a / "AGENTS.md").read_text(encoding="utf-8").splitlines()) > 100, "the fixture's AGENTS.md is not over the budget")
    expect((a / ".uak/AGENTS.kit.md").is_file(), "the adoption left no .uak/AGENTS.kit.md")
    rc, out = lint(a)
    expect(rc == 0 and "LINT_OK" in out, "the team's long AGENTS.md and own PR template failed the lint of an adopted project:\n" + out)
    expect(not lines_with(out, "BUDGET AGENTS.md:") and lines_with(out, "BUDGET AGENTS.kit.md:"),
           "the budget must be that of AGENTS.kit.md, not of the team's AGENTS.md:\n" + out)
    kit = a / ".uak/AGENTS.kit.md"
    with Kept(kit):
        kit.write_text("".join("line %d\n" % i for i in range(100)), encoding="utf-8")
        rc, out = lint(a)
        expect(rc == 0, "an AGENTS.kit.md of exactly 100 lines must pass:\n" + out)
        kit.write_text("".join("line %d\n" % i for i in range(101)), encoding="utf-8")
        rc, out = lint(a)
        expect(rc != 0 and "BUDGET AGENTS.kit.md: 101 lines" in out and "LINT_FAILED 1" in out,
               "an AGENTS.kit.md of 101 lines must fail, once:\n" + out)
        kit.write_text("".join("a" + " b" * 12 + "\n" for _ in range(100)) + "", encoding="utf-8")   # 100 lines, 1300 words
        rc, out = lint(a)
        expect(rc == 0, "1300 words must pass:\n" + out)
        kit.write_text("".join("a" + " b" * 12 + "\n" for _ in range(100)).replace("\n", " x\n", 1), encoding="utf-8")   # 1301 words
        rc, out = lint(a)
        expect(rc != 0 and "BUDGET AGENTS.kit.md: 100 lines / 1301 words" in out, "1301 words must fail:\n" + out)
        kit.unlink()
        rc, out = lint(a)
        expect(rc != 0 and "LINT: missing" in out and "AGENTS.kit.md" in out, "a missing AGENTS.kit.md must be said:\n" + out)
    rc, out = lint(b)
    expect(rc == 0 and "LINT_OK" in out, "the second adopted project must lint clean:\n" + out)
    return "AGENTS.kit.md is budgeted"


def the_teams_pr_template_is_not_linted(pkg, tmp):
    a, b = fixtures(pkg, tmp)
    tpl = a / ".github/pull_request_template.md"
    expect(len(tpl.read_text(encoding="utf-8").splitlines()) == 10, "the fixture's template is not the team's of 10 lines")
    rc, out = lint(a)
    expect(rc == 0 and "PR template" not in out, "the team's own PR template was linted:\n" + out)
    with Kept(tpl):
        tpl.unlink()
        rc, out = lint(a)
        expect(rc == 0 and "PR template" not in out, "a project with no PR template failed the lint when adopted:\n" + out)
    # The kit's own template (B has none of its own): still 5 lines.
    expect(len((b / ".github/pull_request_template.md").read_text(encoding="utf-8").splitlines()) == 5, "the kit's template changed")
    # A file whose bytes are a version the kit shipped (any kit file in the known-files list) is the kit's: 5 lines or no pass.
    known = set((a / ".uak/settings/known-files.txt").read_text(encoding="utf-8").split())
    other = None
    for p in sorted((a / ".uak").glob("*.md")) + sorted((a / ".uak/docs").glob("*.md")) + sorted((a / ".claude/commands").glob("*.md")):
        # The list holds the hashes of LF files; a Windows checkout has CRLF. The lint takes the CR away too.
        data = p.read_bytes().replace(b"\r", b"") if p.is_file() else b""
        if data.strip() and len(data.splitlines()) != 5 and hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest() in known:
            other = p
            break
    expect(other is not None, "no kit file with a known hash to stand in for a kit template of another length")
    with Kept(tpl):
        tpl.write_bytes(other.read_bytes())
        rc, out = lint(a)
        expect(rc != 0 and "LINT: PR template must have 5 lines" in out, "a template that is the kit's must still have 5 lines:\n" + out)
    return "team template passes, kit's still checked"


def plain_install(pkg, tmp, mode):
    """A real plain install (never adopted), committed."""
    real = Path(tmp) / ("plain-" + mode)
    real.mkdir()
    git(real, "init", "-q", "-b", "main")
    write(real, "README.md", "# real\n")
    r = subprocess.run([BASH, str(pkg.parent / "install.sh"), "--mode", mode, "--no-mcp", "--harness", "claude", str(real)],
                       env=clean_env(), capture_output=True, text=True, errors="replace", stdin=subprocess.DEVNULL, timeout=300)
    expect(r.returncode == 0 and not (real / ".uak/ADOPTED").exists(), "the plain %s install failed: %s" % (mode, r.stderr[-500:]))
    commit(real, "the kit installed")
    return real


def commit(root, msg):
    git(root, "add", "-A")
    git(root, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "-m", msg)


def a_plain_install_lints_as_before(pkg, tmp):
    a, b = fixtures(pkg, tmp)
    plain = Path(tmp) / "plain"
    shutil.copytree(str(a), str(plain), symlinks=True)
    (plain / ".uak/ADOPTED").unlink()
    rc, out = lint(plain)
    expect(rc != 0 and "BUDGET AGENTS.md: 122 lines" in out and "LINT: PR template must have 5 lines" in out and "LINT_FAILED 2" in out,
           "without .uak/ADOPTED the lint must be today's (both failures):\n" + out)
    expect("AGENTS.kit.md" not in out, "a project that is not adopted must not read AGENTS.kit.md:\n" + out)
    if NOT_WINDOWS:   # a real plain install, never adopted
        real = Path(tmp) / "real"
        real.mkdir()
        git(real, "init", "-q", "-b", "main")
        write(real, "README.md", "# real\n")
        git(real, "add", "-A")
        git(real, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "-m", "first")
        r = subprocess.run([BASH, str(pkg.parent / "install.sh"), "--mode", "marathon", "--no-mcp", "--harness", "claude", str(real)],
                           env=clean_env(), capture_output=True, text=True, errors="replace", stdin=subprocess.DEVNULL, timeout=300)
        expect(r.returncode == 0 and not (real / ".uak/ADOPTED").exists(), "the plain install failed: %s" % r.stderr[-500:])
        rc, out = lint(real)
        expect(rc == 0 and "BUDGET AGENTS.md:" in out and "LINT_OK" in out, "a plain install must lint as before:\n" + out)
    return "plain lint unchanged"


# ---- doctor: the guard of Claude Code (round 2: what makes it run, not a word) ----------------------------------------
GUARD_CMD = 'bash "$CLAUDE_PROJECT_DIR/.uak/bin/guard" bash claude'
PFX = "the guard is not wired in .claude/settings.json: "
NOENTRY = ("no PreToolUse hook entry whose matcher doctor reads as covering shell commands (Bash, a list such as Bash|PowerShell, "
           "or *) runs .uak/bin/guard as the kit wires it")
MAY = ", so agents' shell commands may run unchecked. "
ENTRIES = "the PreToolUse hook entries of .uak/settings/settings.{m}.json (the ones whose command runs .uak/bin/guard)"
# {cmd}: the installer's command, runnable as printed (round 3): the kit clone, --mode for a plain install, none adopted.
RESTORE = "Restore the kit's files with the installer of the kit clone you installed from, in this folder: {cmd}; then run doctor again"
# Every line doctor can print about the guard, by the verdict of its check ({m}: the mode; {py}: the Python that runs).
LINES = {
    "nohook new": PFX + NOENTRY + MAY + 'Put the "hooks" block of .claude/settings.json.uak-new in .claude/settings.json (your own hooks can stay beside the kit\'s)',
    "nohook patch": PFX + NOENTRY + MAY + "Apply that part of the adoption's proposal: git apply --include=.claude/settings.json .uak/adopt/proposed.patch",
    "nohook add": PFX + NOENTRY + MAY + "Add " + ENTRIES + " to .claude/settings.json",
    "missing": PFX + "the file does not exist" + MAY + "Restore it: tr -d '\\r' < .uak/settings/settings.{m}.json > .claude/settings.json",
    "json": PFX + "doctor cannot read it as one JSON object" + MAY + "Make it valid JSON ({py} -m json.tool .claude/settings.json names the error) holding " + ENTRIES,
    "big": PFX + "the file is larger than 128 KB (131072 bytes), more than doctor reads" + MAY + "Make it valid JSON of 131072 bytes at most holding " + ENTRIES,
    "disabled": PFX + 'it sets "disableAllHooks", so Claude Code runs none of its hooks and agents\' shell commands are not checked. Remove "disableAllHooks" from .claude/settings.json',
    "both": PFX + 'it sets "disableAllHooks" and ' + NOENTRY + MAY + 'Remove "disableAllHooks" from .claude/settings.json and add ' + ENTRIES,
    "damaged": PFX + "the kit's .uak/settings/settings.{m}.json, whose entries doctor would name, is missing or does not run .uak/bin/guard either" + MAY + RESTORE,
    "noguard": PFX + "the kit's .uak/bin/guard is missing or is not a file" + MAY + RESTORE,
    "stopped": "doctor's check that .claude/settings.json runs the guard stopped before its end" + MAY
               + "Run doctor again; if this line stays, compare .claude/settings.json with .uak/settings/settings.{m}.json",
}


def line_rx(template):
    return (re.escape(template).replace(re.escape("{m}"), "(?:sprint|marathon)").replace(re.escape("{py}"), ".+")
            .replace(re.escape("{cmd}"), "(?P<cmd>.+)"))


def guard_lines(out):
    """The FAIL/WARN lines doctor printed about the guard: [(verdict, line)]; a line about the guard that is none of LINES is ('?', line)."""
    found = []
    for ln in out.splitlines():
        text = ln[6:]
        if "the guard" in text and (".claude/settings.json" in text):
            kind = [k for k, t in LINES.items() if re.fullmatch(line_rx(t), text)]
            found.append((kind[0] if ln.startswith("FAIL") and len(kind) == 1 else "?", ln))
    return found


def kit_settings(pkg, tmp):
    """The settings the real installer wrote into the kit's own project (fixture B, marathon) and its two PreToolUse entries."""
    a, b = fixtures(pkg, tmp)
    data = json.loads((b / ".claude/settings.json").read_text(encoding="utf-8"))
    pre = data["hooks"]["PreToolUse"]
    expect([e.get("matcher") for e in pre] == ["Bash|PowerShell", "Agent|Task"], "the kit's PreToolUse entries changed: %r" % pre)
    return data


def kr_defs(pkg):
    """The lines of doctor's check (between its kr-check marks), run by bash as doctor runs them."""
    text = (pkg / ".uak/bin/doctor").read_text(encoding="utf-8")
    m = re.search(r"\n# kr-check:begin\n(.*?)\n# kr-check:end\n", text, re.S)
    expect(m is not None, "doctor's kit-rules block keeps its settings check between # kr-check:begin and # kr-check:end")
    return m.group(1)


def table_project(pkg, tmp):
    """A small project for the table: the kit's guard and settings of fixture A, and a team's own scripts/guard."""
    a, b = fixtures(pkg, tmp)
    t = Path(tmp) / "tbl"
    if not t.exists():
        for rel in (".uak/bin/guard", ".uak/settings/settings.sprint.json", ".uak/settings/settings.marathon.json"):
            write(t, rel, (a / rel).read_bytes())
        (t / ".claude").mkdir()
        write(t, "scripts/guard", "#!/bin/sh\nexit 0\n")
        # A folder with letters beyond ASCII and a space (as the CI runners' temp folder): a copy of the guard, and another file.
        write(t, "Jos\u00e9 P\u00e9rez/.uak/bin/guard", (a / ".uak/bin/guard").read_bytes())
        write(t, "Jos\u00e9 P\u00e9rez/other/.uak/bin/guard", b"#!/bin/sh\nexit 0\n")
    return t


def clear(p):
    p = Path(p)
    if p.is_dir() and not p.is_symlink():
        shutil.rmtree(str(p))
    elif p.exists() or p.is_symlink():
        p.unlink()


def put(path, val):
    if val is None:
        return
    if callable(val):
        val(path)
    else:
        path.write_bytes(val if isinstance(val, bytes) else (val if isinstance(val, str) else json.dumps(val, indent=2)).encode("utf-8"))


def verdicts(defs, t, cases):
    """What doctor's check says of each case (body, .uak-new, proposal's result), in one bash run: body is a JSON value, a
    str or bytes (written as is), None (no file), or a function that makes the file."""
    rows = t / "rows"
    clear(rows)
    rows.mkdir()
    script = [defs]
    for i, (body, new, patched) in enumerate(cases):
        d = rows / str(i)
        d.mkdir()
        put(d / "settings.json", body)
        put(d / "settings.json.uak-new", new)
        put(d / "patched.json", patched)
        script.append("printf '%%s\\n' \"$(kr_verdict marathon '%s' rows/%d/settings.json)\"" % ("rows/%d/patched.json" % i if patched is not None else "", i))
    # A file, not `bash -c`: on Windows a long argument with quotes and backslashes is re-parsed on its way to bash.
    (t / "verdicts.sh").write_bytes(("\n".join(script) + "\n").encode("utf-8"))
    r = subprocess.run([BASH, "verdicts.sh"], cwd=str(t), env=clean_env(), capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL)
    got = r.stdout.splitlines()
    expect(len(got) == len(cases), "one verdict per case: %r %s" % (got, r.stderr[-600:]))
    return got


def verdict(defs, t, body, new=None, patched=None):
    return verdicts(defs, t, [(body, new, patched)])[0]


def entry(matcher, cmd, kind="command"):
    e = {"hooks": [{"type": kind, "command": cmd, "timeout": 5}]}
    if matcher is not None:
        e["matcher"] = matcher
    return e


def team(pre=None, **top):
    d = {"permissions": {"allow": ["Bash(npm test)"]}}
    if pre is not None:
        d["hooks"] = {"PreToolUse": pre}
    d.update(top)
    return d


def settings_rows(pkg, tmp, t):
    kit = kit_settings(pkg, tmp)
    kit_text = json.dumps(kit, indent=2)
    bash_e, agent_e = kit["hooks"]["PreToolUse"]
    installed = (fixtures(pkg, tmp)[1] / ".claude/settings.json").read_bytes()
    sprint = (t / ".uak/settings/settings.sprint.json").read_bytes().replace(b"\r", b"")
    gpath = str(t / ".uak/bin/guard")
    copy = str(t / "Jos\u00e9 P\u00e9rez/.uak/bin/guard")
    other = str(t / "Jos\u00e9 P\u00e9rez/other/.uak/bin/guard")
    mine_before = entry("Write", "npx prettier --check .")
    mine_after = entry("Bash", "bash scripts/audit.sh")
    merged = json.loads(kit_text)
    merged["hooks"]["PreToolUse"] = [mine_before] + merged["hooks"]["PreToolUse"] + [mine_after]
    merged["hooks"]["Notification"] = [entry(None, "notify-send done")]
    merged["permissions"]["allow"].append("Bash(npm test)")
    reversed_ = json.loads(kit_text)
    reversed_["hooks"]["PreToolUse"] = list(reversed(reversed_["hooks"]["PreToolUse"]))
    same_entry = team([{"matcher": "Bash", "hooks": [{"type": "command", "command": "bash scripts/audit.sh"}, {"type": "command", "command": GUARD_CMD}]}])
    no_ok = "nohook add"
    rows = [
        # The shapes that were silent in round 1 (false green): each must FAIL.
        ("a matcher Write running the kit's guard", team([entry("Write", GUARD_CMD)]), no_ok),
        ("a matcher Grep running the kit's guard", team([entry("Grep", GUARD_CMD)]), no_ok),
        ("only the kit's Agent|Task entry (half a merge)", team([agent_e]), no_ok),
        ("echo guard", team([entry("Bash", "echo guard")]), no_ok),
        ("true # guard", team([entry("Bash", "true # guard")]), no_ok),
        ("cat .uak/bin/guard", team([entry("Bash", "cat .uak/bin/guard")]), no_ok),
        ("rm -f .uak/bin/guard", team([entry("Bash", "rm -f .uak/bin/guard")]), no_ok),
        ("ls guard", team([entry("Bash", "ls guard")]), no_ok),
        ("/tmp/guard bash claude", team([entry("Bash", "/tmp/guard bash claude")]), no_ok),
        ("a guard file that does not exist", team([entry("Bash", 'bash "/nonexistent-uak-343/.uak/bin/guard" bash claude')]), no_ok),
        ("a guard under another folder of the project", team([entry("Bash", 'bash "$CLAUDE_PROJECT_DIR/sub/.uak/bin/guard" bash claude')]), no_ok),
        ("the team's own scripts/guard", team([entry("Bash", "bash scripts/guard bash claude")]), no_ok),
        ("disableAllHooks true with the kit's hooks", dict(kit, disableAllHooks=True), "disabled"),
        ("disableAllHooks as the string true", dict(kit, disableAllHooks="true"), "disabled"),
        ("disableAllHooks and no guard", team(disableAllHooks=True), "both"),
        # Other commands that mention the guard without running it as the kit does.
        ("the guard behind a command that fails", team([entry("Bash", "false && " + GUARD_CMD)]), no_ok),
        ("the guard after exit;", team([entry("Bash", "exit 1; " + GUARD_CMD)]), no_ok),
        ("the guard as an argument of echo", team([entry("Bash", "echo " + GUARD_CMD)]), no_ok),
        ("the guard with another argument", team([entry("Bash", GUARD_CMD + " --off")]), no_ok),
        ("the guard of prompts", team([entry("Bash", 'bash "$CLAUDE_PROJECT_DIR/.uak/bin/guard" prompt')]), no_ok),
        ("the guard behind a pipe", team([entry("Bash", GUARD_CMD + " | true")]), no_ok),
        ("a command substitution", team([entry("Bash", 'bash "$(echo .uak/bin/guard)" bash claude')]), no_ok),
        ("another variable", team([entry("Bash", 'bash "$HOME/.uak/bin/guard" bash claude')]), no_ok),
        ("bash -c", team([entry("Bash", 'bash -c ".uak/bin/guard bash claude"')]), no_ok),
        ("python3 running the guard", team([entry("Bash", "python3 .uak/bin/guard bash claude")]), no_ok),
        ("an unquoted backslash path (bash drops the backslashes)", team([entry("Bash", "bash .uak\\bin\\guard bash claude")]), no_ok),
        ("a hook of type prompt", team([entry("Bash", GUARD_CMD, kind="prompt")]), no_ok),
        ("no matcher (not a shape the kit ships)", team([entry(None, GUARD_CMD)]), no_ok),
        ("an empty matcher", team([entry("", GUARD_CMD)]), no_ok),
        ("a regex matcher .*", team([entry(".*", GUARD_CMD)]), no_ok),
        ("a regex matcher Bash.*", team([entry("Bash.*", GUARD_CMD)]), no_ok),
        ("a lowercase matcher bash", team([entry("bash", GUARD_CMD)]), no_ok),
        ("a matcher that is not a string", team([dict(entry("Bash", GUARD_CMD), matcher=["Bash"])]), no_ok),
        # The shapes that were already red.
        ("the guard in PostToolUse only", {"hooks": {"PostToolUse": [bash_e]}}, no_ok),
        ("guard-old", team([entry("Bash", 'bash "$CLAUDE_PROJECT_DIR/.uak/bin/guard-old" bash claude')]), no_ok),
        ("guardrails.sh", team([entry("Bash", "bash ./guardrails.sh")]), no_ok),
        ("an empty hooks list in the entry", team([{"matcher": "Bash|PowerShell", "hooks": []}]), no_ok),
        ("an empty PreToolUse", team([]), no_ok),
        ("the word in a description", team([{"matcher": "Bash", "description": GUARD_CMD, "hooks": [{"type": "command", "command": "echo hi"}]}]), no_ok),
        ("the kit's hooks under _disabled", {"_disabled": kit["hooks"]}, no_ok),
        ("hooks as a string", {"hooks": "PreToolUse " + GUARD_CMD}, no_ok),
        ("PreToolUse as a string", {"hooks": {"PreToolUse": GUARD_CMD}}, no_ok),
        ("the guard only in settings.local.json (written next to the rows)", team(), no_ok),
        ("no settings file", None, "missing"),
        ("an empty file", "", "json"),
        ("a file of spaces", "  \n", "json"),
        ("a directory", lambda p: p.mkdir(), "json"),
        ("a JSON list", [kit], "json"),
        ("a key twice in one object", kit_text[:-2] + ',\n  "hooks": {}\n}', "json"),
        ("a comment", "// the kit\n" + kit_text, "json"),
        ("a trailing comma", kit_text[:-2] + ",\n}", "json"),
        ("cut short", kit_text[: len(kit_text) // 2], "json"),
        # After the object (round 3): only whitespace may follow.
        ("the object, then text", kit_text + "\nx", "json"),
        ("two objects", kit_text + kit_text, "json"),
        ("the object, then a comment", kit_text + "\n// the kit\n", "json"),
        ("the object, then null", kit_text + " null", "json"),
        ("the object, then a comma", kit_text + ",", "json"),
        ("the object, then whitespace only", kit_text + " \r\n\t\n\n", "ok"),
        ("a NaN", kit_text.replace('"timeout": 5', '"timeout": NaN', 1), "json"),

        ("5 MB with the guard in it", kit_text[:-2] + "," + " " * (5 << 20) + '"x": 1}', "big"),
        # The shapes that run the kit's guard for shell commands: silent.
        ("the kit's marathon settings as the installer wrote them", installed, "ok"),
        ("the kit's sprint settings as the installer writes them", sprint, "ok"),
        ("disableAllHooks false", dict(kit, disableAllHooks=False), "ok"),
        ("an absolute path, quoted", team([entry("Bash", 'bash "%s" bash claude' % gpath)]), "ok"),
        ("$CLAUDE_PROJECT_DIR unquoted", team([entry("Bash", "bash $CLAUDE_PROJECT_DIR/.uak/bin/guard bash claude")]), "ok"),
        ("${CLAUDE_PROJECT_DIR} quoted", team([entry("Bash", 'bash "${CLAUDE_PROJECT_DIR}/.uak/bin/guard" bash claude')]), "ok"),
        ("a backslash path after $CLAUDE_PROJECT_DIR, quoted", team([entry("Bash", 'bash "$CLAUDE_PROJECT_DIR\\.uak\\bin\\guard" bash claude')]), "ok"),
        ("a relative backslash path, quoted", team([entry("Bash", "bash '.uak\\bin\\guard' bash claude")]), "ok"),
        ("a relative path", team([entry("Bash", "bash .uak/bin/guard bash claude")]), "ok"),
        ("./ and no bash word", team([entry("Bash", "./.uak/bin/guard bash claude")]), "ok"),
        ("matcher Bash", team([entry("Bash", GUARD_CMD)]), "ok"),
        ("matcher PowerShell|Bash", team([entry("PowerShell|Bash", GUARD_CMD)]), "ok"),
        ("matcher * (as the kit's PostToolUse tick uses it: every tool)", team([entry("*", GUARD_CMD)]), "ok"),
        ("the team's hooks merged around the kit's", merged, "ok"),
        ("the kit's entries in the other order", reversed_, "ok"),
        ("the guard second in its entry", same_entry, "ok"),
        ("CRLF line endings", kit_text.replace("\n", "\r\n"), "ok"),
        # A BOM is skipped, as doctor's settings check does (test_doctor_stability: "CRLF and a BOM: no finding").
        ("CRLF and a byte-order mark", b"\xef\xbb\xbf" + kit_text.replace("\n", "\r\n").encode("utf-8"), "ok"),
        ("bytes that are not UTF-8 in another key", kit_text.replace('"sonnet"', '"son\u00e9t"').encode("latin-1"), "ok"),
        ("JSON escapes in the command", kit_text.replace("$CLAUDE_PROJECT_DIR/.uak/bin/guard", "\\u0024CLAUDE_PROJECT_DIR\\/.uak\\/bin\\/guard"), "ok"),
    ]
    if NOT_WINDOWS:
        # Unquoted, bash splits a path at a space: green only when the path has none (the CI temp folder has one).
        plain = re.fullmatch(r"[A-Za-z0-9_./-]+", gpath) is not None
        rows.append(("an absolute path, unquoted", team([entry("Bash", "bash %s bash claude" % gpath)]), "ok" if plain else no_ok))
        rows.append(("an absolute path with a space, unquoted", team([entry("Bash", "bash %s bash claude" % copy)]), no_ok))
        # Letters beyond ASCII: as JSON escapes (\u00e9) or as UTF-8 bytes, the same file.
        rows.append(("a byte-identical copy under a non-ASCII folder, escaped", team([entry("Bash", 'bash "%s" bash claude' % copy)]), "ok"))
        rows.append(("a byte-identical copy under a non-ASCII folder, as UTF-8", json.dumps(team([entry("Bash", 'bash "%s" bash claude' % copy)]), ensure_ascii=False), "ok"))
        rows.append(("another file named guard under that folder", team([entry("Bash", 'bash "%s" bash claude' % other)]), no_ok))
        rows.append(("a surrogate pair and a lone surrogate in another key", kit_text.replace('"sonnet"', '"\\ud83d\\ude00 \\ud83d"'), "ok"))
        rows.append(("a pipe (never opened)", lambda p: os.mkfifo(str(p)), "json"))
    else:
        rows.append(("a Windows absolute path, quoted", team([entry("Bash", 'bash "%s" bash claude' % gpath.replace("/", "\\"))]), "ok"))
    return rows, kit


WINDOWS_ROWS = ("the kit's marathon settings as the installer wrote them", "the kit's sprint settings as the installer writes them",
                "a matcher Write running the kit's guard", "only the kit's Agent|Task entry (half a merge)", "echo guard",
                "disableAllHooks true with the kit's hooks", "a guard file that does not exist", "the team's own scripts/guard",
                "an absolute path, quoted", "a backslash path after $CLAUDE_PROJECT_DIR, quoted", "a relative backslash path, quoted",
                "an unquoted backslash path (bash drops the backslashes)", "a relative path", "CRLF and a byte-order mark",
                "a trailing comma", "cut short", "no settings file", "a directory")


def doctor_fails_without_the_guard_hook(pkg, tmp):
    """The table: each settings file and what doctor's check says (run as doctor runs it, no installer per row)."""
    defs = kr_defs(pkg)
    t = table_project(pkg, tmp)
    rows, kit = settings_rows(pkg, tmp, t)
    if not NOT_WINDOWS:   # Windows: each case forks a few processes, slow there; the rows of paths and bytes, and a sample of the rest
        rows = [row for row in rows if row[0] in WINDOWS_ROWS or "Windows" in row[0]]
        expect(len(rows) == len(WINDOWS_ROWS) + 1, "the Windows rows exist: %r" % [row[0] for row in rows])
    (t / ".claude/settings.local.json").write_text(json.dumps(kit), encoding="utf-8")   # never counted: see its row
    got = verdicts(defs, t, [(body, None, None) for label, body, want in rows])
    wrong = ["%s: %r, expected %r" % (label, g, want) for (label, body, want), g in zip(rows, got) if g != want]
    if wrong:   # what the reader printed for those rows, and which awk it is, so a red on another system explains itself
        bad = [i for i, ((label, body, want), g) in enumerate(zip(rows, got)) if g != want][:4]
        (t / "why.sh").write_bytes((defs + "\nawk -W version 2>&1 | head -1; awk --version 2>&1 | head -1\n" + "".join(
            "echo \"== %d\"; awk -v sq=\"'\" -v bom=\"$kr_bom\" -v hi=\"$kr_hi\" \"$kr_awk\" rows/%d/settings.json 2>&1 | od -c | head -n 12\n" % (i, i)
            for i in bad)).encode("utf-8"))
        why = subprocess.run([BASH, "why.sh"], cwd=str(t), env=clean_env(), capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
        wrong.append("the reader's output:\n" + why.stdout[-2500:] + why.stderr[-500:])
    expect(not wrong, "doctor's guard check:\n  " + "\n  ".join(wrong))
    # The guard file itself: missing, or a folder, the kit's own settings are not silent, and doctor names no entries to copy.
    g = t / ".uak/bin/guard"
    keep = g.read_bytes()
    g.unlink()
    got_missing = verdict(defs, t, kit)
    g.mkdir()
    got_dir = verdict(defs, t, kit)
    g.rmdir()
    g.write_bytes(keep)
    expect(got_missing == "noguard" and got_dir == "noguard", "no guard file (%r) or a folder (%r): the line says the guard is missing" % (got_missing, got_dir))
    # Which way out: a .uak-new that runs the guard, else a proposal whose result does, else the kit's template, else none.
    team_only = team()
    pairs = (("a .uak-new with the kit's hooks", (team_only, kit, None), "nohook new"),
             ("a .uak-new of {}", (team_only, {}, None), "nohook add"),
             ("a .uak-new that is not JSON", (team_only, "{ x", None), "nohook add"),
             ("a .uak-new with a half merge", (team_only, {"hooks": {"PreToolUse": [kit["hooks"]["PreToolUse"][1]]}}, None), "nohook add"),
             ("a proposal whose result runs the guard", (team_only, None, kit), "nohook patch"),
             ("a proposal whose result does not", (team_only, None, team_only), "nohook add"),
             ("a .uak-new and a proposal", (team_only, kit, kit), "nohook new"))
    got = verdicts(defs, t, [case for label, case, want in pairs])
    wrong = ["%s: %r, expected %r" % (label, g2, want) for (label, case, want), g2 in zip(pairs, got) if g2 != want]
    expect(not wrong, "the way out:\n  " + "\n  ".join(wrong))
    tpl = t / ".uak/settings/settings.marathon.json"
    keep = tpl.read_bytes()
    for label, data, want in (("no template", None, "damaged"), ("a template without the guard", team(), "damaged"),
                              ("a template with a half merge", {"hooks": {"PreToolUse": [kit["hooks"]["PreToolUse"][1]]}}, "damaged")):
        clear(tpl)
        if data is not None:
            tpl.write_text(json.dumps(data), encoding="utf-8")
        cases = ((team_only, want), (None, want), ("{", want), (team(disableAllHooks=True), want), (dict(kit, disableAllHooks=True), "disabled"))
        got = verdicts(defs, t, [(body, None, None) for body, w in cases] + [(team_only, kit, None)])
        expect(got == [w for body, w in cases] + ["nohook new"],
               "%s: %r (the last: a .uak-new that runs the guard is named)" % (label, got))
    tpl.write_bytes(keep)
    n = len(rows) + 15
    if NOT_WINDOWS:   # Linux and macOS: the size cap and the reader's time (round 3: one string of 1 MB took 48 s here; round
        # 4: 24.2 s on macOS's awk, run 50342984475, so doctor reads 128 KB at most). Each big part comes BEFORE the wiring.
        size = 120 * 1024
        kit_compact = json.dumps(kit)
        rest = len(kit_compact) + 16
        timed = [("one string of 120 KB", json.dumps(dict({"x": "a" * (size - rest)}, **kit)), "ok"),
                 ("120 KB of lines", "{" + "\n" * (size - rest) + kit_compact[1:], "ok"),
                 ("120 KB of escapes", json.dumps(dict({"x": "\n" * ((size - rest) // 2)}, **kit)), "ok")]
        for label, body, _ in timed:
            expect(size - 100 < len(body.encode("utf-8")) <= size, "%s: a file of about 120 KB that doctor reads (%d bytes)" % (label, len(body)))
        # Exactly the cap: read. One byte over it, and 1 MB: the over-the-cap line, read or not (all three hold the wiring).
        empty = len(json.dumps(dict({"x": ""}, **kit)))
        for label, nbytes, want in (("exactly 131072 bytes", CAP, "ok"), ("131073 bytes", CAP + 1, "big"), ("1 MB", 1048576, "big")):
            body = json.dumps(dict({"x": "a" * (nbytes - empty)}, **kit))
            expect(len(body.encode("utf-8")) == nbytes, "%s: the file has %d bytes (%d)" % (label, nbytes, len(body)))
            timed.append((label + ", valid, with the wiring", body, want))
        for label, body, want in timed:
            t0 = time.monotonic()
            got = verdict(defs, t, body)
            took = time.monotonic() - t0
            expect(got == want and took < 3, "%s: %r in %.1f s (expected %r in under 3 s)" % (label, got, took, want))
            STATE.setdefault("timed", []).append("%s %.2f s" % (label, took))
            n += 1
    return "%d settings files; %s" % (n, "; ".join(STATE.get("timed", ())))


def follow_add(path, tpl_path, drop_disable=False):
    """What the line asks: the PreToolUse entries of the template whose command runs .uak/bin/guard, added to the settings."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    tpl = json.loads(Path(tpl_path).read_text(encoding="utf-8"))
    take = [e for e in tpl["hooks"]["PreToolUse"] if any(".uak/bin/guard" in h.get("command", "") for h in e["hooks"])]
    expect(len(take) == 2, "the template's PreToolUse entries that run the guard: %r" % take)
    data.setdefault("hooks", {}).setdefault("PreToolUse", []).extend(take)
    if drop_disable:
        data.pop("disableAllHooks")
    Path(path).write_text(json.dumps(data, indent=2), encoding="utf-8")


def one_guard_line(out, want, label):
    g = guard_lines(out)
    expect(len(g) == 1 and g[0][0] == want, "%s: doctor must print the line %r once; it printed %r\n%s" % (label, want, g, out[-1500:]))
    STATE.setdefault("printed", set()).add(g[0][1])
    STATE.setdefault("kinds", set()).add(want)
    return g[0][1]


def restore(pkg, root, want, kind, adopted, mode, kh):
    """The installer's command of the line, checked against the form expected in this kind of project, run as printed."""
    line = one_guard_line(doctor(root)[1], want, kind)
    cmd = re.fullmatch(line_rx(LINES[want]), line[6:]).group("cmd")
    # The kit clone the installer recorded (a kit that is no Git clone records none: <kit folder>, filled in here as a person would).
    kq = ('"%s"' % kh if " " in kh else kh) if kh else "<kit folder>"
    form = "bash %s/install.sh --update ." % kq if adopted else "bash %s/install.sh --mode %s --update ." % (kq, mode)
    expect(cmd == form, "%s: the command %r, expected %r (the kit clone the installer recorded: %r)" % (kind, cmd, form, kh))
    r = subprocess.run([BASH, "-c", cmd.replace("<kit folder>", '"%s"' % pkg.parent)], cwd=str(root), env=clean_env(), capture_output=True, text=True, errors="replace",
                       stdin=subprocess.DEVNULL, timeout=300)
    expect(r.returncode == 0, "%s: the line's command %r failed: %s %s" % (kind, cmd, r.stdout[-600:], r.stderr[-600:]))


def silent(root, label):
    rc, out = doctor(root)
    expect(not guard_lines(out), "%s: once done, doctor says nothing of the guard; it said %r" % (label, guard_lines(out)))


def doctor_ways_out_lead_to_silence(pkg, tmp):
    """For each way out doctor prints: build the case, do what the line says, run doctor again: no word of the guard."""
    a, b = fixtures(pkg, tmp)
    rc, out = doctor(b)
    expect(not guard_lines(out), "the settings the kit itself installed run the guard: doctor says nothing:\n" + out[-1500:])
    s = a / ".claude/settings.json"
    patch = a / ".uak/adopt/proposed.patch"
    tpl = a / ".uak/settings/settings.marathon.json"
    with Kept(s):
        rc, out = doctor(a)
        line = one_guard_line(out, "nohook patch", "the team's settings, the adoption's proposal")
        expect(rc != 0, "a FAIL makes doctor fail")
        cmd = line.split("proposal: ", 1)[1]
        r = subprocess.run([GIT, "-c", "core.fsmonitor=", *cmd.split()[1:]], cwd=str(a), env=clean_env(), capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
        expect(r.returncode == 0, "the command of the line failed: %r %s" % (cmd, r.stderr))
        expect("Bash(npm test)" in s.read_text(encoding="utf-8"), "the team's own key stays after the proposal is applied")
        silent(a, "after " + cmd)
    if not NOT_WINDOWS:
        return "proposal applied"
    with Kept(s), Kept(patch), Kept(a / ".claude/settings.json.uak-new"), Kept(tpl):
        # The team changed its settings since the adoption: the proposal no longer applies, so it is not named.
        s.write_text(json.dumps(team([entry("Write", GUARD_CMD)]), indent=2), encoding="utf-8")
        one_guard_line(doctor(a)[1], "nohook add", "a proposal that no longer applies")
        s.write_bytes(git(a, "show", "HEAD:.claude/settings.json").stdout.encode("utf-8"))
        patch.unlink()
        # A .uak-new as the installer writes it.
        new = a / ".claude/settings.json.uak-new"
        new.write_bytes(tpl.read_bytes().replace(b"\r", b""))
        one_guard_line(doctor(a)[1], "nohook new", "a .uak-new")
        data = json.loads(s.read_text(encoding="utf-8"))
        data["hooks"] = json.loads(new.read_text(encoding="utf-8"))["hooks"]
        s.write_text(json.dumps(data, indent=2), encoding="utf-8")
        silent(a, "the .uak-new's hooks block in place")
        new.unlink()
        # No .uak-new, no proposal: the template's entries.
        s.write_text(json.dumps(team([entry("Write", GUARD_CMD)])), encoding="utf-8")
        one_guard_line(doctor(a)[1], "nohook add", "no .uak-new and no proposal")
        follow_add(s, tpl)
        silent(a, "the template's guard entries added")
        # Missing: the restore command of the line, run as it is printed.
        s.unlink()
        line = one_guard_line(doctor(a)[1], "missing", "no settings file")
        r = subprocess.run([BASH, "-c", line.split("Restore it: ", 1)[1]], cwd=str(a), env=clean_env(), capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
        expect(r.returncode == 0, "the restore command failed: " + r.stderr)
        silent(a, "restored")
        # Not JSON: made valid, holding the entries.
        good = s.read_text(encoding="utf-8")
        s.write_text(good[:-2] + ",\n}", encoding="utf-8")
        line = one_guard_line(doctor(a)[1], "json", "a trailing comma")
        expect(re.search(r"valid JSON \(\S*python3? -m json\.tool", line), "the line names the Python that runs: " + line)
        s.write_text(good, encoding="utf-8")
        silent(a, "the JSON fixed")
        # Over the cap (round 4): valid and wired, yet larger than doctor reads; made 131072 bytes at most, holding the entries.
        s.write_text(good[:-2] + "," + " " * CAP + '"x": 1\n}', encoding="utf-8")
        one_guard_line(doctor(a)[1], "big", "a settings file over 128 KB")
        s.write_text(good, encoding="utf-8")
        silent(a, "the file made small again")
        # disableAllHooks: removed.
        s.write_text(json.dumps(dict(json.loads(good), disableAllHooks=True)), encoding="utf-8")
        one_guard_line(doctor(a)[1], "disabled", "disableAllHooks")
        s.write_text(good, encoding="utf-8")
        silent(a, "disableAllHooks removed")
        s.write_text(json.dumps(team(disableAllHooks=True)), encoding="utf-8")
        one_guard_line(doctor(a)[1], "both", "disableAllHooks and no guard")
        follow_add(s, tpl, drop_disable=True)
        silent(a, "disableAllHooks removed and the entries added")
        # The kit's template damaged: doctor names no entries; after the kit's installer, a way that exists.
        s.write_text(json.dumps(team()), encoding="utf-8")
        tpl.unlink()
        one_guard_line(doctor(a)[1], "damaged", "no template")
    # The reader stops (awk fails on the check's program): said, never silent. No Python: the check is the same.
    shims = Path(tmp) / "kr-shims"
    for name, body in (("awk-stops", '#!/bin/sh\ncase "$*" in *kr_json*) exit 2;; esac\nexec "%s" "$@"\n' % shutil.which("awk")),
                       ("no-python", "#!/bin/sh\nexit 1\n")):
        d = shims / name
        d.mkdir(parents=True, exist_ok=True)
        for exe in (("awk",) if name == "awk-stops" else ("python3", "python", "py")):
            (d / exe).write_text(body, encoding="utf-8")
            os.chmod(str(d / exe), 0o755)
    with Kept(s):
        s.write_text(json.dumps(team()), encoding="utf-8")
        for name, want in (("awk-stops", "stopped"), ("no-python", "nohook add")):
            env = clean_env({"PATH": str(shims / name) + os.pathsep + os.environ.get("PATH", "")})
            r = subprocess.run([BASH, ".uak/bin/doctor"], cwd=str(a), env=env, capture_output=True, text=True, errors="replace", stdin=subprocess.DEVNULL, timeout=120)
            g = guard_lines(r.stdout)
            expect(len(g) == 1 and g[0][0] == want, "%s: %r\n%s" % (name, g, r.stdout[-1200:]))
            STATE.setdefault("printed", set()).add(g[0][1])
            STATE.setdefault("kinds", set()).add(want)
    # The installer's line, run exactly as printed, in an adopted project, a plain sprint and a plain marathon one (round 3:
    # a plain install exits 2 without --mode): the guard lost, then silent; the template lost, then the way out it leaves.
    c = Path(tmp) / "damaged"
    shutil.copytree(str(a), str(c), symlinks=True)
    sp = plain_install(pkg, tmp, "sprint")
    ma = plain_install(pkg, tmp, "marathon")
    for root, mode, adopted in ((c, "marathon", True), (sp, "sprint", False), (ma, "marathon", False)):
        kind = "adopted" if adopted else "plain " + mode
        kh = subprocess.run([GIT, "-C", str(root), "config", "--get", "uak.kitHome"], env=clean_env(), capture_output=True, text=True,
                            stdin=subprocess.DEVNULL, timeout=60).stdout.strip()
        guard = root / ".uak/bin/guard"
        # The guard lost (the kit's own settings): the installer's command, then doctor says nothing of the guard.
        (root / ".claude/settings.json").write_bytes((root / (".uak/settings/settings.%s.json" % mode)).read_bytes().replace(b"\r", b""))
        guard.unlink()
        commit(root, "the guard lost")   # an adopted project's --update compares with HEAD
        restore(pkg, root, "noguard", kind, adopted, mode, kh)
        silent(root, kind + ", the guard restored")
        # The template lost, the team's settings without the guard: the command, then the way out it leaves, followed.
        s2 = root / ".claude/settings.json"
        s2.write_text(json.dumps(team()), encoding="utf-8")
        (root / (".uak/settings/settings.%s.json" % mode)).unlink()
        commit(root, "the template lost")
        restore(pkg, root, "damaged", kind, adopted, mode, kh)
        expect((root / (".uak/settings/settings.%s.json" % mode)).is_file(), kind + ": the installer put the template back")
        g = guard_lines(doctor(root)[1])
        expect(len(g) == 1 and g[0][0] in ("nohook new", "nohook patch", "nohook add"), "%s: after the installer, a way out that exists: %r" % (kind, g))
        if g[0][0] == "nohook new":
            data = json.loads(s2.read_text(encoding="utf-8"))
            data["hooks"] = json.loads((root / ".claude/settings.json.uak-new").read_text(encoding="utf-8"))["hooks"]
            s2.write_text(json.dumps(data, indent=2), encoding="utf-8")
        elif g[0][0] == "nohook add":
            follow_add(s2, root / (".uak/settings/settings.%s.json" % mode))
        else:
            git(root, "apply", "--include=.claude/settings.json", ".uak/adopt/proposed.patch")
        silent(root, kind + ", the template restored and its way out followed")
    return "10 ways out followed, the installer's in 3 kinds of project"



def doctor_warns_until_agents_md_points_to_the_kit(pkg, tmp):
    a, b = fixtures(pkg, tmp)
    rc, out = doctor(a)
    w = lines_with(out, "AGENTS.kit.md")
    w = [ln for ln in w if ln.startswith("WARN")]
    expect(len(w) == 1 and "Codex, Cursor and Gemini" in w[0] and POINTER in w[0], "doctor must WARN once with the line to add: " + "\n".join(w))
    agents = a / "AGENTS.md"
    with Kept(agents):
        agents.write_text(agents.read_text(encoding="utf-8") + "\n" + POINTER + "\n", encoding="utf-8")
        rc, out = doctor(a)
        expect(not [ln for ln in lines_with(out, "AGENTS.kit.md") if ln.startswith("WARN")], "the pointer is there: the WARN must go:\n" + out)
        if NOT_WINDOWS:
            agents.write_bytes(agents.read_bytes().replace(b"\n", b"\r\n"))
            rc, out = doctor(a)
            expect(not [ln for ln in lines_with(out, "AGENTS.kit.md") if ln.startswith("WARN")], "CRLF must not hide the pointer:\n" + out)
            agents.unlink()
            rc, out = doctor(a)
            expect(len([ln for ln in lines_with(out, "AGENTS.kit.md") if ln.startswith("WARN")]) == 1, "no AGENTS.md at all: the WARN stays:\n" + out)
    # B: the kit wrote AGENTS.md itself (the team had none to keep): those are the kit's rules, nothing to point to.
    rc, out = doctor(b)
    expect(not [ln for ln in lines_with(out, "AGENTS.kit.md") if ln.startswith("WARN")], "AGENTS.md is the kit's own text: no WARN:\n" + out)
    if NOT_WINDOWS:
        plain = Path(tmp) / "plain-doc"
        shutil.copytree(str(a), str(plain), symlinks=True)
        (plain / ".uak/ADOPTED").unlink()
        rc, out = doctor(plain)
        expect(not lines_with(out, "AGENTS.kit.md"), "a project that is not adopted: no word of AGENTS.kit.md:\n" + out)
    return "WARN until the pointer is there"


ROW = re.compile(r'\[\s*("(?:[^"\\]|\\.)*")\s*,\s*("(?:[^"\\]|\\.)*")\s*,?\s*\]')
MINE = ("the guard is not wired in", "doctor's check that \\.claude/settings\\.json", "AGENTS\\.md is missing", "AGENTS\\.md does not name")   # substrings of the pattern text


def notes_table(pkg):
    """NOTES of workspace.js as the setup page reads it: [(English pattern, Spanish template)]."""
    text = (pkg / ".uak/bin/lib/workspace.js").read_text(encoding="utf-8")
    start = text.index("var NOTES = [")
    return [(json.loads(a), json.loads(b)) for a, b in ROW.findall(text[start:text.index("\n  ];", start)])]


def shown_in_spanish(rows, line):
    """The page's t(): the first pattern that matches the whole line, its $n filled with what the line holds."""
    for rx, es in rows:
        m = re.fullmatch(rx, line)
        if m:
            return rx, re.sub(r"\$(\d)", lambda d: m.group(int(d.group(1))) or "", es)
    return None, None


def block_templates(pkg):
    """Each FAIL and WARN of doctor's kit-rules block with its variables as the word sample (as test_setup_guide reads
    doctor), in the form the setup page gets it: a FAIL as `uak start` lists it ("· " + the text), a WARN as it is."""
    text = (pkg / ".uak/bin/doctor").read_text(encoding="utf-8")
    blk = text[text.index("# uak-region:begin kit-rules"):text.index("# uak-region:end kit-rules")]
    found = []
    for m in re.finditer(r'(?:^|[\s;{|&)])(bad|warn) "', blk, re.M):
        i, out = m.end(), []
        while blk[i] != '"':
            v = re.match(r"\$\{[^}]*\}|\$[A-Za-z_][A-Za-z0-9_]*", blk[i:])
            if v:
                out.append("sample")
                i += v.end()
            elif blk[i] == "\\":
                out.append(blk[i + 1])
                i += 2
            else:
                out.append(blk[i])
                i += 1
        found.append(("\u00b7 " if m.group(1) == "bad" else "") + "".join(out))
    return found


def as_shown(line):
    return ("\u00b7 " + line[6:]) if line.startswith("FAIL") else line[6:]


def doctor_lines_have_spanish(pkg, tmp):
    rows = notes_table(pkg)
    mine = [(rx, es) for rx, es in rows if any(k in rx for k in MINE)]
    templates = block_templates(pkg)
    # The test's own copy of the lines is doctor's: each line of LINES is one template of the block.
    for kind, t in LINES.items():
        want = "\u00b7 " + t.replace("{m}", "sample").replace("{py}", "sample").replace("{cmd}", "sample")
        expect(want in templates, "doctor does not print the line %r as this test knows it: %r" % (kind, want))
    expect(len(templates) == len(LINES) + 2, "the block prints the %d guard lines and the 2 AGENTS.md WARNs: %r" % (len(LINES), templates))
    expect(len(mine) == len(templates), "workspace.js NOTES holds one row per line of the block: %d rows for %d lines" % (len(mine), len(templates)))
    printed = sorted(as_shown(l) for l in STATE.get("printed", ()))
    if NOT_WINDOWS:
        expect(STATE.get("kinds") == set(LINES), "every guard line was printed by doctor in the ways-out case: %r" % sorted(STATE.get("kinds", ())))
    a, b = fixtures(pkg, tmp)
    for p in (a, b):
        printed += [as_shown(ln) for ln in doctor(p)[1].splitlines() if ln.startswith("WARN") and "AGENTS" in ln and "AGENTS.kit.md" in ln]
    # The values that vary in a line: the Python that runs (a path with a space and regex characters), the mode.
    lines = set(templates) | set(printed)
    for l in list(lines):
        if "settings.marathon.json" in l:
            lines.add(l.replace("settings.marathon.json", "settings.sprint.json"))
        if " -m json.tool" in l:
            for py in ("/opt/my py (3.8)+[x]/python3", "py", "C:\\Program Files\\Python\\python.exe"):
                lines.add(re.sub(r"valid JSON \(.+? -m json\.tool", lambda m: "valid JSON (" + py + " -m json.tool", l))
        if "in this folder: " in l:   # the installer's command: a kit path with a space, none known, an adopted project, no mode known
            for cmd in ('bash "/home/a b/kit (2)"/install.sh --mode sprint --update .', "bash <kit folder>/install.sh --update .",
                        "bash C:/kit/install.sh --mode marathon --update .", "bash <kit folder>/install.sh --mode <sprint or marathon> --update ."):
                lines.add(re.sub(r"in this folder: .+; then run doctor again", lambda m: "in this folder: " + cmd + "; then run doctor again", l))
    hits = {}
    for line in sorted(lines):
        rx, es = shown_in_spanish(rows, line)
        expect(rx is not None, "no Spanish for the line doctor prints: %r" % line)
        expect(any(k in rx for k in MINE), "the line is taken by another row, not by its own: %r by %r" % (line, rx))
        hits.setdefault(rx, set()).add(line)
        expect("$" not in es and es != line, "the Spanish still holds a placeholder or is the English: %r" % es)
        for word in (" the ", " and ", "agents'", " so ", " is not ", " does not ", " Apply ", " Add ", " Put ", " Remove ",
                     " Restore ", " Make ", " Create ", " may ", " unchecked", " Install ", " then "):
            expect(word not in " " + es + " ", "English left in the Spanish line (%r): %r" % (word, es))
        for kept in (".claude/settings.json", ".uak/adopt/proposed.patch", ".claude/settings.json.uak-new", ".uak/AGENTS.kit.md",
                     ".uak/bin/guard", ".uak/settings/settings.marathon.json", ".uak/settings/settings.sprint.json", '"disableAllHooks"',
                     '"hooks"', "Bash|PowerShell", "git apply --include=.claude/settings.json .uak/adopt/proposed.patch",
                     "Python 3.8", "PreToolUse"):
            if kept in line:
                expect(kept in es, "%r must stay as it is in the Spanish line: %r" % (kept, es))
        for cmd in re.findall(r"tr -d '\\r' < \S+ > \.claude/settings\.json|\(.+ -m json\.tool \.claude/settings\.json|(?<=in this folder: ).+(?=; then run doctor again)", line):
            expect(cmd in es, "the whole command stays byte for byte: %r in %r" % (cmd, es))
    expect(len(hits) == len(mine), "each row of mine matches a line of its own: %d of %d" % (len(hits), len(mine)))
    for rx, got in hits.items():
        others = [l for r2, g2 in hits.items() if r2 != rx for l in g2]
        expect(not [l for l in others if re.fullmatch(rx, l)], "the row %r also matches a line of another row" % rx)
    # A row of mine matches no line but its own: nothing else doctor says is taken by it.
    for l in ("FAIL  something else", "\u00b7 the guard is not wired in .claude/settings.json: tampered", "AGENTS.md is missing: elsewhere",
              "\u00b7 the guard is not in .claude/settings.json: no PreToolUse hook entry runs guard, so agents' commands are not checked. sample"):
        expect(shown_in_spanish(mine, l)[0] is None, "a row of mine takes a line that is not its own: %r" % l)
    return "%d lines, each with its own Spanish row" % len(lines)


TESTS = [lint_budget_reads_the_kits_rules_file, the_teams_pr_template_is_not_linted, a_plain_install_lints_as_before,
         doctor_fails_without_the_guard_hook, doctor_ways_out_lead_to_silence, doctor_warns_until_agents_md_points_to_the_kit,
         doctor_lines_have_spanish]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case")
    args = parser.parse_args()
    ok_all = True
    with tempfile.TemporaryDirectory(prefix="uak-kitrules-") as tmp:
        tmp = os.path.realpath(tmp)
        STATE["home"] = os.path.join(tmp, "home")
        os.makedirs(STATE["home"])
        Path(STATE["home"], ".gitconfig").write_text("[user]\n\tname = t\n\temail = t@example.invalid\n", encoding="utf-8")
        for test in TESTS:
            if args.case and test.__name__ != args.case:
                continue
            try:
                print("PASS %s (%s)" % (test.__name__, test(args.package.resolve(), tmp)), flush=True)
            except Exception as exc:  # noqa: BLE001
                ok_all = False
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:3000]), flush=True)
        for d, dirs, files in os.walk(tmp):
            for n in dirs + files:
                p = os.path.join(d, n)
                if not os.path.islink(p):
                    try:
                        os.chmod(p, 0o755)
                    except OSError:
                        pass
    print("ADOPT_KIT_RULES_RESULT " + ("PASS" if ok_all else "FAIL"))
    return 0 if ok_all else 1


if __name__ == "__main__":
    sys.exit(main())
