#!/usr/bin/env python3
"""UAK-255: doctor names what a project lacks, with the one command that fixes it. Why (harvest of 2026-12-03 and the
v6.7.0 review): a student runs doctor when something is off, and it said nothing about the attribution setting that keeps
an AI tool's name out of commits (UAK-246), the allow entries of the research tools (UAK-254), the commit-msg hook
(UAK-247), the Python and Playwright the design steps need, or the tool a Verify command starts. Every case builds the
lacking state in a scratch installed project (real install.sh, real Git), runs doctor, does what its line says, runs
doctor again and sees the line gone. Python 3.8 syntax."""
import argparse
import hashlib
import json
import os
import re
import shutil
import stat
import tempfile
import time
from pathlib import Path

from test_hack import Runner, expect, resolve_binary
from test_skills_windows_clone import doctor as plain_doctor, installer, repo

# What this task adds, as the words of its findings: a fresh install must carry none of them.
NEW_WORDS = ("attribution", "allow entries", "commit-msg", "Playwright", "Python 3.8", "Verify commands run", "settings.json")


PACKAGE_PARENT = [""]


def kit_env(r, **more):
    PACKAGE_PARENT[0] = r.package.parent.as_posix()
    env = {"UAK_KIT_HOME": str(r.package.parent), "UAK_EXTERNAL_SKILLS": "off"}
    env.update(more)
    return env


def stub_dir(r, name, importable):
    """A folder that makes `import playwright` work (or fail) whatever this machine has, through PYTHONPATH."""
    d = r.scratch / ("stub-" + name)
    d.mkdir(parents=True, exist_ok=True)
    (d / "playwright.py").write_text("" if importable else 'raise ImportError("stub: Playwright is not installed")\n', encoding="utf-8")
    return str(d)


def fresh(r, name, mode="sprint", *flags):
    d = repo(r, name)
    installer(r)("--mode", mode, *flags, d)
    return d


def doctor(r, d, *a, **env):
    base = {"PYTHONPATH": stub_dir(r, "ok", True)}
    base.update(env)
    return r.run([r.bash, ".uak/bin/doctor", *a], cwd=d, env=base, allowed=None)


def findings(out):
    return [l for l in out.stdout.splitlines() if l.startswith(("WARN", "FAIL"))]


def mentioning(out, *words):
    return [l for l in findings(out) if all(w in l for w in words)]


def counts(out):
    m = re.search(r"fails=(\d+) warnings=(\d+)", out.stdout)
    expect(m, "doctor reached its last line: " + out.stdout[-400:] + out.stderr[-400:])
    return int(m.group(1)), int(m.group(2))


def settings_of(d):
    return json.loads((d / ".claude/settings.json").read_text(encoding="utf-8"))


def write_settings(d, data):
    (d / ".claude/settings.json").write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def command_of(line, start="Run: ", end=" (then"):
    expect(start in line and end in line, "the line names a command: " + line)
    cmd = line.split(start, 1)[1].split(end, 1)[0]
    # A kit folder with a character the line cannot quote safely (a Windows path) is shown as <kit folder>: the person fills it in.
    return cmd.replace("<kit folder>", '"%s"' % PACKAGE_PARENT[0])


def sh(r, d, command, **env):
    return r.run([r.bash, "-c", command], cwd=d, env=env or None, allowed=None)


def snapshot(d):
    """Every file under the project with its bytes' hash, and the Git files a read can change."""
    seen = {}
    for root, dirs, files in os.walk(str(d)):
        if root.startswith(str(d / ".git")) and Path(root) != d / ".git":
            continue
        for f in files:
            p = Path(root) / f
            if p.name in ("index",) and p.parent.name == ".git":
                continue
            try:
                seen[str(p.relative_to(d))] = hashlib.sha1(p.read_bytes()).hexdigest() if not p.is_symlink() else "link:" + os.readlink(str(p))
            except OSError:
                seen[str(p.relative_to(d))] = "unreadable"
        dirs.sort()
    return seen


# ---- the attribution key (UAK-246) -------------------------------------------------------------------------------

def doctor_warns_without_the_attribution_key(r):
    for mode in ("sprint", "marathon"):
        d = fresh(r, "attr-" + mode, mode)
        expect(not mentioning(doctor(r, d), "attribution"), "a fresh %s install has the key: no finding" % mode)
        data = settings_of(d)
        data.pop("attribution")
        write_settings(d, data)
        out = doctor(r, d)
        hit = mentioning(out, "attribution")
        expect(len(hit) == 1 and hit[0].startswith("WARN") and ".claude/settings.json" in hit[0], "one WARN names the key and the file (%s): %s" % (mode, out.stdout[-900:]))
        expect("settings_merge.py .uak/settings/settings.%s.json .claude/settings.json" % mode in hit[0], "and the command: " + hit[0])
        fix = sh(r, d, command_of(hit[0]))
        expect(fix.returncode == 0, "the command works: " + fix.stdout + fix.stderr)
        expect("attribution" in settings_of(d), "it added the key")
        expect(not mentioning(doctor(r, d), "attribution"), "and the line is gone")
    # A team that decided keeps its decision: a value of its own (any form) or includeCoAuthoredBy: true.
    d = fresh(r, "attr-own")
    data = settings_of(d)
    data.pop("attribution")
    data["includeCoAuthoredBy"] = True
    write_settings(d, data)
    expect(not mentioning(doctor(r, d), "attribution"), "includeCoAuthoredBy: true is the team's own choice")
    data.pop("includeCoAuthoredBy")
    data["attribution"] = {"commit": "Co-Authored-By: Ana"}
    write_settings(d, data)
    expect(not mentioning(doctor(r, d), "attribution"), "an attribution value of its own stays")
    # The file cannot be written: the line says so and does not promise the command works.
    d = fresh(r, "attr-ro")
    data = settings_of(d)
    data.pop("attribution")
    write_settings(d, data)
    f = d / ".claude/settings.json"
    f.chmod(stat.S_IRUSR)
    if not os.access(str(f), os.W_OK):
        line = mentioning(doctor(r, d), "attribution")
        expect(len(line) == 1 and "read-only" in line[0], "a read-only file is named as such: %s" % line)
    f.chmod(stat.S_IRUSR | stat.S_IWUSR)
    return "named, fixed, kept"


# ---- the allow entries (UAK-254) ---------------------------------------------------------------------------------

def doctor_counts_missing_allow_entries(r):
    d = fresh(r, "allow")
    expect(not mentioning(doctor(r, d), "allow entries"), "a fresh install has them all")
    tpl = json.loads((d / ".uak/settings/settings.sprint.json").read_text(encoding="utf-8"))["permissions"]["allow"]
    data = settings_of(d)
    gone = ["Bash(grep:*)", "Bash(git blame:*)", "WebSearch", "Bash(gh run view:*)", "Bash(du:*)"]
    data["permissions"]["allow"] = [e for e in data["permissions"]["allow"] if e not in gone]
    write_settings(d, data)
    out = doctor(r, d, **kit_env(r))
    hit = mentioning(out, "allow entries")
    expect(len(hit) == 1 and hit[0].startswith("WARN"), "one WARN, never a FAIL: %s" % hit)
    expect(" 5 " in hit[0], "with the count: " + hit[0])
    first = [e for e in tpl if e in gone][:3]
    expect(all(e in hit[0] for e in first) and not any(e in hit[0] for e in [e for e in tpl if e in gone][3:]), "the first three, in the template's order: " + hit[0])
    expect("install.sh --mode sprint --update ." in hit[0] and "on purpose" in hit[0], "the command, and the way out for a team that meant it: " + hit[0])
    # Do what it says: the update writes the .uak-new, then the team merges it.
    up = sh(r, d, command_of(hit[0]), **kit_env(r))
    expect(up.returncode == 0 and (d / ".claude/settings.json.uak-new").is_file(), "the update wrote the .uak-new: " + up.stdout + up.stderr)
    mid = mentioning(doctor(r, d), "allow entries")
    expect(len(mid) == 1 and ".claude/settings.json.uak-new" in mid[0] and "install.sh" not in mid[0], "with the .uak-new there, the line says to merge it: %s" % mid)
    shutil.move(str(d / ".claude/settings.json.uak-new"), str(d / ".claude/settings.json"))
    after = doctor(r, d)
    expect(not mentioning(after, "allow entries") and not mentioning(after, "attribution"), "merged: the line is gone")
    # Broader rules of the team's own cover the kit's narrower entries; a team that removed an entry of a kind it covers is not nagged.
    d2 = fresh(r, "allow-wide")
    data = settings_of(d2)
    data["permissions"]["allow"] = [e for e in data["permissions"]["allow"] if not e.startswith("Bash(git ")] + ["Bash(git:*)"]
    write_settings(d2, data)
    expect(not mentioning(doctor(r, d2), "allow entries"), "Bash(git:*) covers every Bash(git …) entry")
    return "counted and merged"


# ---- the commit-msg hook (UAK-247) ---------------------------------------------------------------------------------

def doctor_fails_without_commit_msg(r):
    d = fresh(r, "cm")
    base = counts(doctor(r, d))
    hook = d / ".uak/githooks/commit-msg"
    expect(hook.is_file() and not mentioning(doctor(r, d), "commit-msg"), "a fresh install has the hook and no finding")
    hook.unlink()
    out = doctor(r, d, **kit_env(r))
    hit = mentioning(out, "commit-msg")
    expect(len(hit) == 1 and hit[0].startswith("FAIL") and ".uak/githooks/commit-msg is missing" in hit[0], "FAIL like a missing pre-commit: %s" % hit)
    expect(counts(out)[0] == base[0] + 1, "and it counts as one failure")
    fixed = doctor(r, d, "--fix", **kit_env(r))
    expect(hook.is_file() and os.access(str(hook), os.X_OK), "--fix restores it, executable: " + fixed.stdout[-600:])
    expect(mentioning(fixed, "commit-msg") == [] and "commit-msg restored from the kit" in fixed.stdout, "and says so: " + fixed.stdout[-600:])
    expect(not mentioning(doctor(r, d), "commit-msg"), "and the line is gone")
    # No copy of the kit's hook to restore from: the FAIL keeps its words (the Spanish catalog translates them), and a WARN
    # says --fix cannot, so the person does not run it for nothing.
    hook.unlink()
    out = doctor(r, d, "--fix", UAK_KIT_HOME=str(r.scratch / "no-kit-home"))
    hit = mentioning(out, "commit-msg")
    expect(any(l.startswith("FAIL") and "is missing: git runs no commit-msg" in l for l in hit) and any(l.startswith("WARN") and "--fix cannot restore" in l and "install.sh --update" in l for l in hit) and not hook.exists(),
           "honest when it cannot: %s" % hit)
    # A project with its own hooks: the kit's commit-msg is not asked of them (pre-push reads the same trailers again).
    d2 = fresh(r, "cm-own")
    r.g(d2, "config", "core.hooksPath", ".githooks")
    (d2 / ".githooks").mkdir()
    (d2 / ".githooks/pre-commit").write_text("#!/bin/sh\nbash .uak/githooks/pre-commit\n", encoding="utf-8")
    (d2 / ".githooks/pre-push").write_text('#!/bin/sh\nbash .uak/githooks/pre-push "$@"\n', encoding="utf-8")
    expect(not mentioning(doctor(r, d2), "commit-msg"), "their own hooks folder: no commit-msg finding, no new warning")
    return "fails, restores, honest"


# ---- the tools a Verify starts -----------------------------------------------------------------------------------

TASKS = """# TASKS

## T-001 · one
- **Verify:** `cd app && nosuch-tool-a test && ! nosuch-tool-b -n x src`

## T-002 · two
- **Verify:** `FOO=1 nosuch-tool-a build; true || nosuch-tool-c run`

## T-003 · three
- **Verify:** `bash -c 'nosuch-tool-q one && nosuch-tool-q two' && test -d app && git status && ./local-script && "$PY" x`
"""


def doctor_names_a_missing_verify_tool(r):
    d = fresh(r, "verify")
    (d / ".uak/TASKS.md").write_text(TASKS, encoding="utf-8")
    out = doctor(r, d)
    for tool, tasks in (("nosuch-tool-a", "T-001, T-002"), ("nosuch-tool-b", "T-001"), ("nosuch-tool-c", "T-002")):
        hit = mentioning(out, "Verify commands run " + tool + ",")
        expect(len(hit) == 1 and hit[0].startswith("WARN") and "(%s)" % tasks in hit[0] and "missing on this machine" in hit[0], "one WARN for %s naming %s: %s" % (tool, tasks, out.stdout[-1200:]))
    expect(not mentioning(out, "nosuch-tool-q") and not mentioning(out, "local-script") and not mentioning(out, "Verify commands run test") and not mentioning(out, "Verify commands run git"),
           "a word inside quotes, a path, a variable and what this machine has are not named: " + out.stdout[-1200:])
    expect("the tools the plan's Verify commands run are on PATH" not in out.stdout, "and the all-clear line is not printed")
    # Do what the line says (install it): the lines go.
    shim = r.scratch / "verify-bin"
    shim.mkdir()
    for t in ("nosuch-tool-a", "nosuch-tool-b", "nosuch-tool-c"):
        (shim / t).write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        (shim / t).chmod(0o755)
    again = doctor(r, d, PATH=str(shim) + os.pathsep + r.env["PATH"])
    expect(not mentioning(again, "Verify commands run") and "the tools the plan's Verify commands run are on PATH" in again.stdout, "with them on PATH: " + again.stdout[-800:])
    # More tasks than three: the first three and a count.
    many = "".join("## T-%03d · t\n- **Verify:** `nosuch-tool-z x`\n\n" % i for i in range(1, 8))
    (d / ".uak/TASKS.md").write_text(many, encoding="utf-8")
    hit = mentioning(doctor(r, d), "nosuch-tool-z")
    expect(len(hit) == 1 and "(T-001, T-002, T-003 and 4 more)" in hit[0], "three tasks and the rest counted: %s" % hit)
    return "one WARN per command"


# ---- Python and Playwright for the design chain -------------------------------------------------------------------

def old_python_shims(r):
    """A machine whose only Python is 3.6.9: python3 answers the version question and fails the 3.8 test."""
    bindir = r.scratch / "old-python-bin"
    bindir.mkdir(exist_ok=True)
    (bindir / "python3").write_text('#!/bin/sh\ncase "$*" in *version_info*) exit 1;; *sys.version.split*) echo 3.6.9; exit 0;; esac\nexit 1\n', encoding="utf-8")
    (bindir / "python3").chmod(0o755)
    for other in ("python", "py"):
        (bindir / other).write_text("#!/bin/sh\nexit 49\n", encoding="utf-8")
        (bindir / other).chmod(0o755)
    return str(bindir)


def doctor_checks_playwright_for_design(r):
    d = fresh(r, "design")
    ok = doctor(r, d)
    expect(not mentioning(ok, "Playwright") and not mentioning(ok, "Python 3.8") and re.search(r"OK +design steps run on python3? 3\.\d+\.\d+", ok.stdout), "healthy: one OK line names the Python: " + ok.stdout[-900:])
    out = doctor(r, d, PYTHONPATH=stub_dir(r, "missing", False))
    hit = mentioning(out, "Playwright")
    expect(len(hit) == 1 and hit[0].startswith("WARN") and "-m pip install playwright && " in hit[0] and "-m playwright install chromium" in hit[0], "WARN with the install command: %s" % hit)
    expect(re.search(r"imported by python3? 3\.\d+", hit[0]), "naming the Python that runs the design steps: " + hit[0])
    expect(not mentioning(doctor(r, d, PYTHONPATH=stub_dir(r, "missing", False), UAK_DESIGN_SHOOT="none"), "Playwright"), "another capture tool chosen: nothing to say")
    expect(not mentioning(doctor(r, d, PYTHONPATH=stub_dir(r, "ok", True)), "Playwright"), "installed (simulated): the line is gone")
    # Python older than 3.8: named, with the version.
    old = doctor(r, d, PATH=old_python_shims(r) + os.pathsep + r.env["PATH"], PYTHONPATH=stub_dir(r, "missing", False))
    hit = mentioning(old, "design steps")
    expect(len(hit) == 1 and hit[0].startswith("WARN") and "python3 3.6.9" in hit[0] and "older than 3.8" in hit[0], "older than 3.8 is named: %s" % hit)
    expect(not mentioning(old, "Playwright"), "and Playwright is not judged by a Python that cannot run the steps")
    # No design chain, nothing to say.
    d2 = fresh(r, "nodesign")
    for s in ("product-ui", "frontend-design"):
        shutil.rmtree(str(d2 / ".claude/skills" / s), ignore_errors=True)
    quiet = doctor(r, d2, PYTHONPATH=stub_dir(r, "missing", False))
    expect(not mentioning(quiet, "Playwright") and "design steps" not in quiet.stdout, "a project without the design chain hears nothing: " + quiet.stdout[-600:])
    return "python and playwright"


# ---- external skills the team removed (UAK-269) --------------------------------------------------------------------

def a_removed_external_skill_is_not_missing(r):
    d = fresh(r, "removed")
    tsv = d / ".uak/settings/external-skills.tsv"
    names = [l.split("\t")[0] for l in tsv.read_text(encoding="utf-8").splitlines() if l.strip()]
    expect(names, "the kit lists an external skill")
    (d / ".claude/skills/landing-story").mkdir(parents=True, exist_ok=True)
    before = doctor(r, d)
    expect(mentioning(before, "external skills: " + names[0] + " missing"), "baseline: it is reported missing: " + before.stdout[-800:])
    (d / ".uak/skills-removed").write_bytes(("\r\n  \r\n" + names[0] + "\r\nsome-other-skill\r\n").encode("utf-8"))
    after = doctor(r, d)
    expect(not mentioning(after, "external skills: " + names[0]) and "external skills: %s removed by your team (.uak/skills-removed)" % names[0] in after.stdout,
           "named in .uak/skills-removed (CRLF, blank lines): not missing, and said why: " + after.stdout[-800:])
    for other in names[1:]:
        expect(mentioning(after, "external skills: " + other + " missing"), "the others are still reported: " + other)
    (d / ".uak/skills-removed").write_bytes(("not-" + names[0] + "\n").encode("utf-8"))
    expect(mentioning(doctor(r, d), "external skills: " + names[0] + " missing"), "a name that only contains it does not count")
    return "removed is not missing"


# ---- the rules every line must keep ----------------------------------------------------------------------------

def a_healthy_install_has_no_new_finding(r):
    for mode, flags in (("sprint", ()), ("marathon", ()), ("sprint", ("--with-tests",)), ("marathon", ("--with-tests", "--solo"))):
        d = fresh(r, "healthy-%s-%d" % (mode, len(flags)), mode, *flags)
        out = doctor(r, d)
        bad = [l for l in findings(out) if any(w in l for w in NEW_WORDS)]
        expect(not bad, "%s %s: no new finding in a fresh install: %s" % (mode, flags, bad))
    return "none"


def doctor_only_reads(r):
    d = fresh(r, "reads")
    data = settings_of(d)
    data.pop("attribution")
    data["permissions"]["allow"] = data["permissions"]["allow"][:5]
    write_settings(d, data)
    (d / ".uak/githooks/commit-msg").unlink()
    (d / ".uak/TASKS.md").write_text(TASKS, encoding="utf-8")
    before = snapshot(d)
    started = time.monotonic()
    out = doctor(r, d, PYTHONPATH=stub_dir(r, "missing", False))
    took = time.monotonic() - started
    expect(mentioning(out, "attribution") and mentioning(out, "allow entries") and mentioning(out, "commit-msg") and mentioning(out, "Playwright"), "every lack was reported: " + out.stdout[-1500:])
    expect(snapshot(d) == before, "the tree is the same after doctor: %s" % sorted(set(snapshot(d).items()) ^ set(before.items()))[:6])
    # No new process per file: Python runs a fixed number of times whatever the number of lacks.
    log = r.scratch / "python-calls.log"
    shim = r.scratch / "count-bin"
    shim.mkdir(exist_ok=True)
    real = shutil.which("python3")
    (shim / "python3").write_text('#!/bin/sh\necho x >> "%s"\nexec "%s" "$@"\n' % (Path(log).as_posix(), Path(real).as_posix()), encoding="utf-8")
    (shim / "python3").chmod(0o755)
    runs = []
    for name, many in (("few", 0), ("many", 60)):
        if log.exists():
            log.unlink()
        d2 = fresh(r, "reads-" + name)
        data = settings_of(d2)
        data["permissions"]["allow"] = data["permissions"]["allow"][: len(data["permissions"]["allow"]) - many]
        write_settings(d2, data)
        (d2 / ".uak/TASKS.md").write_text("".join("## T-%03d · t\n- **Verify:** `nosuch-%d x`\n" % (i, i) for i in range(1, 40)), encoding="utf-8")
        if log.exists():
            log.unlink()
        doctor(r, d2, PATH=str(shim) + os.pathsep + r.env["PATH"])
        runs.append(len(log.read_text().split()) if log.exists() else 0)
    expect(runs[0] == runs[1] and runs[0] <= 8, "Python runs %s times for 0 and for 60 lacks (and 39 tools): a fixed few" % runs)
    return "read-only, %d runs, %.1fs" % (runs[0], took)


def untrusted_text_never_reaches_the_terminal(r):
    d = fresh(r, "bytes")
    # A kit copy of the settings an attacker edited: an allow entry with escape sequences, a C1 control and a bell.
    tpl = d / ".uak/settings/settings.sprint.json"
    data = json.loads(tpl.read_text(encoding="utf-8"))
    data["permissions"]["allow"] = ["Bash(x\u001b[31mred\u0007:*)", "Bash(\u0085y\u009b:*)", "Bash(‮z\u007f:*)"] + data["permissions"]["allow"]
    tpl.write_text(json.dumps(data, indent=2), encoding="utf-8")
    out = doctor(r, d)
    hit = mentioning(out, "allow entries")
    expect(len(hit) == 1 and "Bash(x?[31mred?:*)" in hit[0], "the entries are shown with ? in place of controls: %s" % hit)
    # A settings link whose target has control bytes and invalid UTF-8 in its name.
    d2 = fresh(r, "bytes-link")
    f = d2 / ".claude/settings.json"
    f.unlink()
    try:
        os.symlink(os.fsdecode(b"gone-\x1b[2J-\xc2\x9b-\xff-\x07"), str(f))
    except (OSError, NotImplementedError, UnicodeError):
        return "cannot name such a link here; the entries case ran"
    out2 = doctor(r, d2)
    for text in (out, out2):
        raw = text.stdout.encode("utf-8", "surrogateescape") if False else text.stdout
        expect(not re.search("[\x00-\x08\x0b-\x1f\x7f\x80-\x9f‮�]", raw), "no control, C1, bidi or replacement character in what doctor printed: %r" % raw[-700:])
    expect(mentioning(out2, "settings.json", "link"), "the dangling link is named: " + out2.stdout[-700:])
    return "clean"


def broken_settings_are_named_plainly(r):
    cases = (
        ("invalid", lambda f: f.write_text('{"permissions": {', encoding="utf-8"), "not valid JSON"),
        ("empty", lambda f: f.write_text("", encoding="utf-8"), "is empty"),
        ("array", lambda f: f.write_text("[1, 2]\n", encoding="utf-8"), "not a JSON object"),
        ("gone", lambda f: f.unlink(), "is missing"),
        ("dir", lambda f: (f.unlink(), f.mkdir()), "not a file"),
    )
    for name, make, word in cases:
        d = fresh(r, "broken-" + name)
        make(d / ".claude/settings.json")
        out = doctor(r, d)
        hit = mentioning(out, ".claude/settings.json", word)
        expect(len(hit) == 1 and hit[0].startswith("WARN"), "%s: said plainly: %s" % (name, out.stdout[-800:]))
        expect("DOCTOR " in out.stdout and "Traceback" not in out.stdout + out.stderr and "unbound variable" not in out.stderr and "line " not in out.stderr, "%s: no crash: %s" % (name, out.stderr[-500:]))
    # The invalid file: do what the line says (restore from the kit's), the line goes.
    d = fresh(r, "broken-fix")
    (d / ".claude/settings.json").write_text("", encoding="utf-8")
    line = mentioning(doctor(r, d), "is empty")[0]
    fix = sh(r, d, command_of(line, "Restore: ", " (then") if " (then" in line else line.split("Restore: ", 1)[1])
    expect(fix.returncode == 0, "the restore command works: " + fix.stderr)
    expect(not mentioning(doctor(r, d), ".claude/settings.json"), "and the line is gone")
    # CRLF with a BOM is a valid file: nothing to say.
    d2 = fresh(r, "broken-crlf")
    text = (d2 / ".claude/settings.json").read_text(encoding="utf-8").replace("\n", "\r\n")
    (d2 / ".claude/settings.json").write_bytes(b"\xef\xbb\xbf" + text.encode("utf-8"))
    expect(not mentioning(doctor(r, d2), ".claude/settings.json"), "CRLF and a BOM: no finding")
    # Without a template to compare with, nothing is said (the kit's own repository has none).
    d3 = fresh(r, "broken-notpl")
    (d3 / ".uak/settings/settings.sprint.json").unlink()
    expect(not mentioning(doctor(r, d3), "attribution") and "DOCTOR " in doctor(r, d3).stdout, "no template: silent and complete")
    return "plain"


def the_first_words_of_the_old_lines_are_the_same(r):
    """The old Verify line for a tool of its list keeps its words (test_v59 reads them)."""
    d = fresh(r, "oldwords")
    (d / ".uak/TASKS.md").write_text("## T-001 · x\n- **Verify:** `bun test && git status`\n", encoding="utf-8")
    shim = r.scratch / "no-bun"
    shim.mkdir(exist_ok=True)
    out = doctor(r, d)
    if shutil.which("bun") is None:
        expect(mentioning(out, "Verify commands run bun, missing on this machine"), "same first words: " + out.stdout[-600:])
    return "same"


TESTS = [
    doctor_warns_without_the_attribution_key, doctor_counts_missing_allow_entries, doctor_fails_without_commit_msg,
    doctor_names_a_missing_verify_tool, doctor_checks_playwright_for_design, a_removed_external_skill_is_not_missing,
    a_healthy_install_has_no_new_finding, doctor_only_reads, untrusted_text_never_reaches_the_terminal,
    broken_settings_are_named_plainly, the_first_words_of_the_old_lines_are_the_same,
]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    fails = 0
    with tempfile.TemporaryDirectory(prefix="uak-doctor-stab-") as tmp:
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
    print("DOCTOR_STABILITY_RESULT %s failed=%d" % ("PASS" if not fails else "FAIL", fails))
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
