#!/usr/bin/env python3
"""UAK-343: in an adopted project `uak lint` judges the kit's files, not the team's, and `uak doctor` says when the guard
is not installed or the team's AGENTS.md does not point to the kit's rules. Fixtures are made by the real `install.sh --adopt`.
  lint_budget_reads_the_kits_rules_file     .uak/ADOPTED: the 100 lines / 1300 words budget is that of .uak/AGENTS.kit.md; the
                                            team's AGENTS.md (122 lines) is not budgeted; 101 lines or 1301 words still fail
  the_teams_pr_template_is_not_linted       the team's 10-line template passes; a template whose hash is the kit's still needs 5 lines
  a_plain_install_lints_as_before           without .uak/ADOPTED both rules are today's (the two failures of the report)
  doctor_fails_without_the_guard_hook       FAIL when no PreToolUse hook runs guard (team settings, missing, unreadable, a
                                            lookalike, another event); never for the settings the kit itself created; the way
                                            out named is the one that exists; gone once the settings carry the guard
  doctor_warns_until_agents_md_points_to_the_kit   WARN in an adopted project, with the line to add; gone once added; no WARN
                                            when AGENTS.md is the kit's own text or the project is not adopted
  doctor_lines_have_spanish                 each line doctor prints for these two (every way out, a Python path with a space) has
                                            its own row in workspace.js NOTES and its Spanish keeps the commands and paths
Run: python3 kit/.uak/tests/test_adopt_kit_rules.py [--case NAME] [--package KIT]"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from test_hack import resolve_binary

GIT = resolve_binary("git")
BASH = resolve_binary("bash")
STATE = {}
LINUX = os.name != "nt"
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
        if p.is_file() and len(p.read_bytes().splitlines()) != 5 and p.read_bytes().strip() and git(a, "hash-object", "--no-filters", str(p)).stdout.strip() in known:
            other = p
            break
    expect(other is not None, "no kit file with a known hash to stand in for a kit template of another length")
    with Kept(tpl):
        tpl.write_bytes(other.read_bytes())
        rc, out = lint(a)
        expect(rc != 0 and "LINT: PR template must have 5 lines" in out, "a template that is the kit's must still have 5 lines:\n" + out)
    return "team template passes, kit's still checked"


def a_plain_install_lints_as_before(pkg, tmp):
    a, b = fixtures(pkg, tmp)
    plain = Path(tmp) / "plain"
    shutil.copytree(str(a), str(plain), symlinks=True)
    (plain / ".uak/ADOPTED").unlink()
    rc, out = lint(plain)
    expect(rc != 0 and "BUDGET AGENTS.md: 122 lines" in out and "LINT: PR template must have 5 lines" in out and "LINT_FAILED 2" in out,
           "without .uak/ADOPTED the lint must be today's (both failures):\n" + out)
    expect("AGENTS.kit.md" not in out, "a project that is not adopted must not read AGENTS.kit.md:\n" + out)
    if LINUX:   # a real plain install, never adopted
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


GUARD = {"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "bash \"$CLAUDE_PROJECT_DIR/.uak/bin/guard\" bash claude"}]}]}}


def guard_line(out):
    return lines_with(out, "the guard is not in .claude/settings.json")


def doctor_fails_without_the_guard_hook(pkg, tmp):
    a, b = fixtures(pkg, tmp)
    rc, out = doctor(a)
    g = guard_line(out)
    expect(rc != 0 and len(g) == 1 and g[0].startswith("FAIL"), "the team's settings have no guard: doctor must FAIL once:\n" + out)
    expect("agents' commands are not checked" in g[0] and ".uak/adopt/proposed.patch" in g[0],
           "the FAIL must say what is not checked and name the adoption's proposal: " + g[0])
    expect("proposed.patch" in (a / ".uak/adopt/proposed.patch").name and ".claude/settings.json" in (a / ".uak/adopt/proposed.patch").read_text(encoding="utf-8"),
           "the fixture's proposal does not hold the settings")
    rc, out = doctor(b)
    expect(not guard_line(out), "the settings the kit itself created hold the guard: no FAIL may be said:\n" + "\n".join(guard_line(out)))
    expect("hooks" in (b / ".claude/settings.json").read_text(encoding="utf-8") and "/guard" in (b / ".claude/settings.json").read_text(encoding="utf-8"),
           "the kit-made settings of the fixture carry no guard")
    s = a / ".claude/settings.json"
    with Kept(s):
        if LINUX:
            # The way out named is one that exists.
            patch = a / ".uak/adopt/proposed.patch"
            with Kept(patch):
                patch.unlink()
                rc, out = doctor(a)
                g = guard_line(out)
                expect(len(g) == 1 and "settings_merge.py" in g[0] and "proposed.patch" not in g[0], "no proposal: the merge command must be named: " + "\n".join(g))
                with Kept(a / ".claude/settings.json.uak-new"):
                    write(a, ".claude/settings.json.uak-new", "{}\n")
                    rc, out = doctor(a)
                    g = guard_line(out)
                    expect(len(g) == 1 and ".claude/settings.json.uak-new" in g[0] and "settings_merge.py" not in g[0], "a .uak-new exists: name it: " + "\n".join(g))
            for label, body in (
                    ("another hook in PreToolUse", {"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "echo team-hook"}]}]}}),
                    ("a lookalike command", {"hooks": {"PreToolUse": [{"hooks": [{"type": "command", "command": "bash ./guarded.sh"}]}]}}),
                    ("the guard in another event", {"hooks": {"PostToolUse": GUARD["hooks"]["PreToolUse"]}}),
                    ("hooks that are not a list", {"hooks": {"PreToolUse": "guard"}}),
                    ("not an object", ["guard"])):
                s.write_text(json.dumps(body), encoding="utf-8")
                rc, out = doctor(a)
                expect(len(guard_line(out)) == 1 and rc != 0, "%s: doctor must FAIL once:\n%s" % (label, out))
            s.write_text("{ not json", encoding="utf-8")
            rc, out = doctor(a)
            g = guard_line(out)
            expect(len(g) == 1 and g[0].startswith("FAIL"), "unreadable settings carry no hook: one FAIL: " + "\n".join(g))
            s.unlink()
            rc, out = doctor(a)
            expect(len(guard_line(out)) == 1, "no settings file: the guard is not installed:\n" + out)
            s.write_text(json.dumps({"hooks": {"PreToolUse": [{"hooks": [{"command": "x"}, {"type": "command", "command": "python3 .uak\\bin\\guard bash claude"}]}]}}), encoding="utf-8")
            rc, out = doctor(a)
            expect(not guard_line(out), "a guard run from a Windows path, second in its list, counts:\n" + out)
        if LINUX:   # the team keeps the guard in its own settings.local.json: Claude Code reads it, so the FAIL would be false
            s.write_text("{}", encoding="utf-8")
            with Kept(a / ".claude/settings.local.json"):
                write(a, ".claude/settings.local.json", json.dumps(GUARD))
                rc, out = doctor(a)
                expect(not guard_line(out), "the guard is in settings.local.json: no FAIL:\n" + out)
        # The team applies the kit's hooks: the FAIL goes.
        s.write_text(json.dumps(GUARD, indent=2), encoding="utf-8")
        rc, out = doctor(a)
        expect(not guard_line(out), "the settings carry the guard: the FAIL must go:\n" + out)
    return "FAIL says the true state"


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
        if LINUX:
            agents.write_bytes(agents.read_bytes().replace(b"\n", b"\r\n"))
            rc, out = doctor(a)
            expect(not [ln for ln in lines_with(out, "AGENTS.kit.md") if ln.startswith("WARN")], "CRLF must not hide the pointer:\n" + out)
            agents.unlink()
            rc, out = doctor(a)
            expect(len([ln for ln in lines_with(out, "AGENTS.kit.md") if ln.startswith("WARN")]) == 1, "no AGENTS.md at all: the WARN stays:\n" + out)
    # B: the kit wrote AGENTS.md itself (the team had none to keep): those are the kit's rules, nothing to point to.
    rc, out = doctor(b)
    expect(not [ln for ln in lines_with(out, "AGENTS.kit.md") if ln.startswith("WARN")], "AGENTS.md is the kit's own text: no WARN:\n" + out)
    if LINUX:
        plain = Path(tmp) / "plain-doc"
        shutil.copytree(str(a), str(plain), symlinks=True)
        (plain / ".uak/ADOPTED").unlink()
        rc, out = doctor(plain)
        expect(not lines_with(out, "AGENTS.kit.md"), "a project that is not adopted: no word of AGENTS.kit.md:\n" + out)
    return "WARN until the pointer is there"


ROW = re.compile(r'\[\s*("(?:[^"\\]|\\.)*")\s*,\s*("(?:[^"\\]|\\.)*")\s*,?\s*\]')
MINE = ("the guard is not in", "AGENTS\\.md is missing", "AGENTS\\.md does not name")   # substrings of the pattern text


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


def doctor_lines_have_spanish(pkg, tmp):
    rows = notes_table(pkg)
    mine = [(rx, es) for rx, es in rows if any(k in rx for k in MINE)]
    expect(len(mine) == 7, "workspace.js NOTES holds a row for each of the 4 ways of the FAIL, one for any other way, and the 2 WARNs: %d found" % len(mine))
    a, b = fixtures(pkg, tmp)
    fail_lines, warn_lines = [], []

    def take(out):
        for ln in out.splitlines():
            if ln.startswith("FAIL") and "the guard is not in .claude/settings.json" in ln:
                fail_lines.append("\u00b7 " + ln[6:])      # `uak start` lists a failure under its preflight line as "· " + the text
            elif ln.startswith("WARN") and "AGENTS.kit.md" in ln and "AGENTS.md" in ln:
                warn_lines.append(ln[6:])
    take(doctor(a)[1])
    if LINUX:
        patch = a / ".uak/adopt/proposed.patch"
        with Kept(patch), Kept(a / ".claude/settings.json.uak-new"), Kept(a / ".uak/bin/lib/settings_merge.py"):
            write(a, ".claude/settings.json.uak-new", "{}\n")
            take(doctor(a)[1])
            (a / ".claude/settings.json.uak-new").unlink()
            patch.unlink()
            take(doctor(a)[1])
            (a / ".uak/bin/lib/settings_merge.py").unlink()
            take(doctor(a)[1])
        agents = a / "AGENTS.md"
        with Kept(agents):
            take(doctor(a)[1])
            agents.unlink()
            take(doctor(a)[1])
    expect(len(fail_lines) >= 1 and len(warn_lines) >= 1, "doctor printed no line to translate: %r %r" % (fail_lines, warn_lines))
    if LINUX:
        expect(len(set(fail_lines)) == 4, "the four ways out of the FAIL were printed: %r" % fail_lines)
        expect(len(set(warn_lines)) == 2, "both WARNs were printed: %r" % warn_lines)
    # The values that vary in a line: the Python that runs (a path with a space and regex characters), the kit's mode.
    lines = set(fail_lines) | set(warn_lines)
    for l in list(fail_lines):
        if "settings_merge.py" in l:
            for py in ("/opt/my py (3.8)+[x]/python3", "py", "C:\\Program Files\\Python\\python.exe"):
                lines.add(l.replace(" python3 .uak/bin/lib", " " + py + " .uak/bin/lib", 1))
            lines.add(l.replace("settings.marathon.json", "settings.sprint.json"))
    hits = {}
    for line in sorted(lines):
        rx, es = shown_in_spanish(rows, line)
        expect(rx is not None, "no Spanish for the line doctor prints: %r" % line)
        expect(any(k in rx for k in MINE), "the line is taken by another row, not by its own: %r by %r" % (line, rx))
        expect(not rx.endswith("checked\\. (.+)"), "a way doctor prints is taken by the catch-all row, not by its own: %r" % line)
        hits.setdefault(rx, set()).add(line)
        expect("$" not in es and es != line, "the Spanish still holds a placeholder or is the English: %r" % es)
        for word in (" the ", " and ", "agents'", " so ", " is not ", " does not ", " Apply ", " Add ", " Merge ", " Create "):
            expect(word not in " " + es + " ", "English left in the Spanish line (%r): %r" % (word, es))
        for kept in (".claude/settings.json", ".uak/adopt/proposed.patch", ".claude/settings.json.uak-new", ".uak/AGENTS.kit.md",
                     ".uak/bin/lib/settings_merge.py", ".uak/settings/settings.marathon.json", ".uak/settings/settings.sprint.json"):
            if kept in line:
                expect(kept in es, "%r must stay as it is in the Spanish line: %r" % (kept, es))
        if "settings_merge.py" in line:
            command = line.split("Merge the kit's hooks: ", 1)[1]
            expect(command in es, "the whole command stays byte for byte: %r in %r" % (command, es))
    expect(len(hits) == (6 if LINUX else 3), "each row of mine must match a line of its own: %r" % sorted(hits))
    for rx, got in hits.items():
        others = [l for r2, g2 in hits.items() if r2 != rx for l in g2]
        expect(not [l for l in others if re.fullmatch(rx, l)], "the row %r also matches a line of another row" % rx)
    # setup's own test feeds the FAIL with its way as the word "sample": the last row of the FAIL takes any way, after the four
    sample = "\u00b7 the guard is not in .claude/settings.json: no PreToolUse hook entry runs guard, so agents' commands are not checked. sample"
    rx, es = shown_in_spanish(rows, sample)
    expect(rx is not None and rx not in hits and es.startswith("\u00b7 el guard no est\u00e1 en .claude/settings.json") and es.endswith(". sample"),
           "the way as a placeholder is taken by the last row of the FAIL, never by one of the four ways: %r" % (es,))
    # A row of mine matches no line but its own: nothing else doctor says is taken by it.
    for l in ("FAIL  something else", "\u00b7 the guard is not in .claude/settings.json: tampered", "AGENTS.md is missing: elsewhere"):
        expect(shown_in_spanish([r for r in mine], l)[0] is None, "a row of mine takes a line that is not its own: %r" % l)
    return "%d lines, each with its own Spanish row" % len(lines)


TESTS = [lint_budget_reads_the_kits_rules_file, the_teams_pr_template_is_not_linted, a_plain_install_lints_as_before,
         doctor_fails_without_the_guard_hook, doctor_warns_until_agents_md_points_to_the_kit, doctor_lines_have_spanish]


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
