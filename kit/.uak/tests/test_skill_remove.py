#!/usr/bin/env python3
"""UAK-269: `uak skill remove NAME` takes an installed skill out of the project and keeps it out. Why (v6.9.0, 2026-12-01): a
team removed an unwanted external skill by hand and every `install.sh --update` fetched it again. The fact is recorded in
.uak/skills-removed (one name per line, in the project, committed); `ext_fetch` skips a name of it with one line. Only
files that carry proof of belonging go: a folder that is the kit's (every file a version the kit shipped) or the pinned
external tree; an edited one is refused (--force removes it) and a team's own skill is never removed. Tests use a local bare
repo as the external remote and a local kit copy as the installer: no network. One install is shared by every case."""
import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from test_hack import Runner, expect, resolve_binary
from test_skills_windows_clone import repo
from test_external_skills import NAME, SUB, remote, row

REC = ".uak/skills-removed"
STATE = {}


def run_install(r, d, tsv_row, *args):
    tsv = r.scratch / ("rm-%s.tsv" % d.name)
    tsv.write_text(tsv_row + "\n", encoding="utf-8", newline="\n")
    env = r.env.copy()
    env["UAK_EXTERNAL_SKILLS_TSV"] = str(tsv)
    return subprocess.run([r.bash, str(r.package.parent / "install.sh"), *args, str(d)], capture_output=True, text=True,
                          errors="replace", env=env, timeout=240, stdin=subprocess.DEVNULL)


def base(r):
    """One installed project (sprint, the external skill fetched, mcp-builder added by `skill add`), copied per case."""
    if "base" not in STATE:
        url, commit, tree = remote(r, "rm")
        d = repo(r, "rm-base")
        out = run_install(r, d, row(url, commit, tree), "--mode", "sprint")
        expect(out.returncode == 0, "install: " + out.stdout[-400:] + out.stderr[-400:])
        # the project's own copy of the list names the same skill the installer was pointed at
        (d / ".uak/settings/external-skills.tsv").write_text(row(url, commit, tree) + "\n", encoding="utf-8", newline="\n")
        added = uak(r, d, "skill", "add", "mcp-builder", env={"UAK_KIT_HOME": str(r.package.parent)})
        expect(added.returncode == 0, "skill add: " + added.stdout[-300:] + added.stderr[-300:])
        r.g(d, "add", "-A")
        r.g(d, "commit", "-q", "-m", "kit")
        STATE.update(base=d, row=row(url, commit, tree))
    return STATE["base"]


def project(r, label):
    d = r.scratch / ("rm-" + label)
    shutil.copytree(base(r), d, symlinks=True)
    return d


def uak(r, d, *args, env=None):
    e = r.env.copy()
    e.update(env or {})
    return subprocess.run([r.bash, ".uak/bin/uak", *args], cwd=str(d), capture_output=True, text=True, errors="replace",
                          env=e, timeout=120, stdin=subprocess.DEVNULL)


def uak_name(r, d, name, *flags, extra=()):
    """`skill remove` with NAME built inside bash from a file, so the bytes arrive exact. Windows rebuilds a command line from
    Python's arguments: a newline, a CR or a double quote does not arrive whole and an empty one may not arrive at all."""
    f = r.scratch / "rm-name.bin"
    f.write_bytes(name.encode("utf-8"))
    e = r.env.copy()
    e["UAK_TEST_NAME_FILE"] = f.as_posix()
    script = 'n=$(cat "$UAK_TEST_NAME_FILE"; printf x); n=${n%x}; exec bash .uak/bin/uak skill remove "$@" "$n"'
    return subprocess.run([r.bash, "-c", script, "bash", *flags, *extra], cwd=str(d), capture_output=True, text=True, errors="replace",
                          env=e, timeout=120, stdin=subprocess.DEVNULL)


def say(p):
    return p.stdout + p.stderr


def snapshot(d):
    out = {}
    for p in sorted(d.rglob("*")):
        if ".git" in p.relative_to(d).parts:
            continue
        out[str(p.relative_to(d))] = "link" if p.is_symlink() else (p.read_bytes() if p.is_file() else "dir")
    return out


def update(r, d, *args):
    return run_install(r, d, STATE["row"], *(args or ("--update", "--mode", "sprint")))


def skill_remove_records_the_opt_out(r):
    d = project(r, "records")
    expect(not (d / REC).exists(), "no record before")
    out = uak(r, d, "skill", "remove", NAME)
    text = say(out)
    expect(out.returncode == 0, "remove: " + text[-500:])
    for b in (".claude/skills", ".agents/skills"):
        expect(not (d / b / NAME).exists(), b + " folder gone: " + text[-300:])
    expect((d / ".agents/skills/test-first/SKILL.md").is_file() and (d / ".claude/skills/test-first/SKILL.md").is_file(), "other skills stay")
    expect((d / REC).read_text(encoding="utf-8").splitlines() == [NAME], "the record names it once: %r" % (d / REC).read_text(encoding="utf-8"))
    expect("commit" in text.lower() and REC in text, "says to commit both: " + text)
    again = uak(r, d, "skill", "remove", NAME)
    expect(again.returncode == 0 and "already" in say(again) and (d / REC).read_text(encoding="utf-8").splitlines() == [NAME],
           "the second one says it is already out and records nothing twice: " + say(again))
    # a kit skill (added with `skill add`, unedited) goes the same way
    k = uak(r, d, "skill", "remove", "mcp-builder")
    expect(k.returncode == 0 and not (d / ".claude/skills/mcp-builder").exists() and not (d / ".agents/skills/mcp-builder").exists(), "kit skill: " + say(k))
    expect((d / REC).read_text(encoding="utf-8").splitlines() == [NAME, "mcp-builder"], "both recorded")
    # not installed, not recorded: a clear line and a failure
    gone = uak(r, d, "skill", "remove", "never-installed")
    expect(gone.returncode != 0 and "never-installed" in say(gone) and "not installed" in say(gone), "not installed: " + say(gone))
    expect("never-installed" not in (d / REC).read_text(encoding="utf-8"), "a name that was never installed is not recorded")
    # the opt-out is per project
    other = project(r, "records-other")
    expect(not (other / REC).exists() and (other / ".claude/skills" / NAME / "SKILL.md").is_file(), "another project is untouched")
    return "recorded"


def an_update_does_not_fetch_a_removed_skill(r):
    d = project(r, "update")
    expect(uak(r, d, "skill", "remove", NAME).returncode == 0, "remove")
    for label, args in (("update", None), ("a second update", ("--update", "--mode", "sprint", "--harness", "claude,codex"))):
        out = update(r, d, *(args or ()))
        text = say(out)
        expect(out.returncode == 0, label + ": " + text[-500:])
        expect(not (d / ".claude/skills" / NAME).exists() and not (d / ".agents/skills" / NAME).exists(), label + " brought it back: " + text[-500:])
        lines = [l for l in text.splitlines() if NAME in l]
        expect(len(lines) == 1 and REC in lines[0], label + " says so in one line naming the file: %s" % lines)
        expect((d / REC).read_text(encoding="utf-8").splitlines() == [NAME], label + " kept the record")
        expect((d / ".claude/skills/test-first/SKILL.md").is_file(), label + " still installs the rest")
    # an unreadable record fails safe: the update says so, installs nothing, deletes nothing
    for label, setup in (("a line that is not a name", lambda: (d / REC).write_text("../x\n", encoding="utf-8")),
                         ("a folder instead of a file", lambda: (os.remove(d / REC), (d / REC).mkdir()))):
        setup()
        before = snapshot(d)
        out = update(r, d)
        text = say(out)
        expect(out.returncode == 0 and REC in text and "external skill %s not installed" % NAME in text, label + ": says so: " + text[-500:])
        expect(not (d / ".claude/skills" / NAME).exists(), label + ": nothing reinstalled")
        after = snapshot(d)
        lost = [k for k in before if k not in after]
        expect(not lost, label + ": deleted " + str(lost[:5]))
    # and a project with no record still fetches it (the control: the skip is the record's doing)
    shutil.rmtree(d / REC)
    fetched = update(r, d)
    expect((d / ".claude/skills" / NAME / "SKILL.md").is_file(), "without a record it is fetched: " + say(fetched)[-400:])
    return "kept out"


def skill_add_takes_it_back(r):
    d = project(r, "add")
    expect(uak(r, d, "skill", "remove", NAME).returncode == 0 and uak(r, d, "skill", "remove", "mcp-builder").returncode == 0, "remove both")
    kit = {"UAK_KIT_HOME": str(r.package.parent)}
    back = uak(r, d, "skill", "add", "mcp-builder", env=kit)
    expect(back.returncode == 0 and (d / ".claude/skills/mcp-builder/SKILL.md").is_file() and (d / ".agents/skills/mcp-builder/SKILL.md").is_file(), "kit skill again: " + say(back))
    expect((d / REC).read_text(encoding="utf-8").splitlines() == [NAME], "its name left the record, the other stays: %r" % (d / REC).read_text(encoding="utf-8"))
    # the external skill: add clears the opt-out; the update then fetches it
    ext = uak(r, d, "skill", "add", NAME, env=kit)
    expect(ext.returncode == 0 and NAME in say(ext) and "--update" in say(ext), "external add says how it comes back: " + say(ext))
    expect(not (d / REC).read_text(encoding="utf-8").strip(), "record is empty")
    up = update(r, d)
    expect((d / ".claude/skills" / NAME / "SKILL.md").is_file() and (d / ".agents/skills" / NAME / "SKILL.md").is_file(), "the update fetches it again: " + say(up)[-400:])
    # an unreadable record makes add stop (it cannot tell what to clear), nothing half done
    (d / REC).unlink(); (d / REC).mkdir()
    bad = uak(r, d, "skill", "add", "mcp-builder", env=kit)
    expect(bad.returncode != 0 and REC in say(bad), "a record that cannot be read: " + say(bad))
    return "back"


def a_teams_own_skill_is_not_removed(r):
    d = project(r, "own")
    own = d / ".claude/skills/ours"
    own.mkdir()
    (own / "SKILL.md").write_text("---\nname: ours\n---\nmy skill\n", encoding="utf-8")
    (d / ".agents/skills/ours").mkdir()
    (d / ".agents/skills/ours/SKILL.md").write_text("mine too\n", encoding="utf-8")
    before = snapshot(d)
    for extra in ((), ("--force",)):
        out = uak(r, d, "skill", "remove", *extra, "ours")
        expect(out.returncode != 0 and "ours" in say(out) and "not a skill of the kit" in say(out), "refused with the reason %s: %s" % (extra, say(out)))
        expect(snapshot(d) == before, "nothing changed %s %s" % (extra, sorted(set(snapshot(d).items()) ^ set(before.items()))[:6]))
    # an edited kit skill: refused, the edited file named; --force removes it and says it did
    f = d / ".claude/skills/mcp-builder/SKILL.md"
    f.write_text(f.read_text(encoding="utf-8") + "\nteam's edit\n", encoding="utf-8")
    before = snapshot(d)
    edit = uak(r, d, "skill", "remove", "mcp-builder")
    expect(edit.returncode != 0 and "SKILL.md" in say(edit) and "--force" in say(edit), "edited: " + say(edit))
    expect(snapshot(d) == before and not (d / REC).exists(), "an edited skill is untouched and not recorded")
    # the external skill with an extra file of the team's: refused too
    (d / ".claude/skills" / NAME / "notes.md").write_text("mine\n", encoding="utf-8")
    ext = uak(r, d, "skill", "remove", NAME)
    expect(ext.returncode != 0 and "differs" in say(ext) and "--force" in say(ext), "external edited: " + say(ext))
    expect((d / ".claude/skills" / NAME / "notes.md").is_file() and not (d / REC).exists(), "left alone")
    forced = uak(r, d, "skill", "remove", "--force", "mcp-builder")
    expect(forced.returncode == 0 and not (d / ".claude/skills/mcp-builder").exists() and "edited" in say(forced), "force: " + say(forced))
    expect((d / ".claude/skills/ours/SKILL.md").is_file(), "the team's own skill is still there")
    return "refused"


def hostile_names_are_refused(r):
    d = project(r, "hostile")
    outside = r.scratch / "outside-sentinel"
    outside.mkdir(exist_ok=True)
    (outside / "keep.txt").write_text("keep\n", encoding="utf-8")
    (d / ".claude/skills" / "has space").mkdir()
    (d / ".claude/skills" / "has space/SKILL.md").write_text("x\n", encoding="utf-8")
    names = ["..", ".", "../outside-sentinel", "../../outside-sentinel", "a/b", "/" + str(outside).lstrip("/"), str(outside),
             "-rf", ".hidden", "", "has space", "line\nbreak", "*", "te*", "?", "$(touch pwned)", "a;b", "a\\b", "x" * 0 + "\t",
             "carriage\rreturn", 'say"quote', "it's", "two\nlines\n", "\n"]
    before = snapshot(d)
    for nm in names:
        for extra in ((), ("--force",)):
            out = uak_name(r, d, nm, *extra)
            expect(out.returncode != 0 and "not a skill name" in say(out), "refused %r %s as a name: %s" % (nm, extra, say(out)[-300:]))
            expect(snapshot(d) == before, "nothing changed by %r %s" % (nm, extra))
            expect(not (d / REC).exists(), "no record for %r" % nm)
    expect((outside / "keep.txt").is_file() and not (d / "pwned").exists(), "outside intact")
    # no argument, too many arguments, an empty name that does not arrive (what Windows does to one): the usage line, a failure,
    # and nothing removed or recorded
    for args in ((), ("a", "b"), ("--force",), ("--force", "a", "b"), ("a", "b", "c")):
        out = uak(r, d, "skill", "remove", *args)
        expect(out.returncode != 0 and "Usage" in say(out), "usage for %s: %s" % (args, say(out)))
        expect(snapshot(d) == before and not (d / REC).exists(), "usage changed something for %s" % (args,))
    # a name split in two by a shell (newline cut) is two arguments: usage, and still nothing removed
    split = uak_name(r, d, "line", extra=("break",))
    expect(split.returncode != 0 and "Usage" in say(split) and snapshot(d) == before, "split name: " + say(split))
    # `add` refuses a leading dash too (one check for both)
    expect(uak(r, d, "skill", "add", "-x").returncode != 0, "add refuses a leading dash")
    return "refused %d" % len(names)


def a_symlinked_folder_loses_only_the_link(r):
    d = project(r, "link")
    outside = r.scratch / "outside-link-target"
    shutil.copytree(d / ".claude/skills" / NAME, outside)
    try:
        shutil.rmtree(d / ".claude/skills" / NAME)
        (d / ".claude/skills" / NAME).symlink_to(outside, target_is_directory=True)
    except OSError as exc:  # Windows without the symlink right
        return "skipped: no symlinks here (%s)" % exc.__class__.__name__
    out = uak(r, d, "skill", "remove", NAME)
    expect((outside / "SKILL.md").is_file() and (outside / "references/a.md").is_file(),
           "the target of the link is intact: " + say(out))
    expect(not (d / ".claude/skills" / NAME).is_symlink() and not (d / ".claude/skills" / NAME).exists(), "the link is gone: " + say(out))
    expect(out.returncode == 0, say(out))
    # a link at an unrelated name (a team's own skill) is refused and kept
    (outside / "private.txt").write_text("not the kit's\n", encoding="utf-8")
    (d / ".claude/skills/ours").symlink_to(outside, target_is_directory=True)
    mine = uak(r, d, "skill", "remove", "ours")
    expect(mine.returncode != 0 and (d / ".claude/skills/ours").is_symlink() and (outside / "private.txt").is_file(), "own link kept: " + say(mine))
    return "link only"


# --- the second round (review of a853fee): two runs at once, a removal that fails half way, a run stopped between its steps
LOCK = ".uak/skills-removed.lock"
WINDOWS = os.name == "nt"


def kit_skill_names(r):
    """The ten kit skills with the fewest files (each run hashes every file of its skill)."""
    root = r.package / ".uak/skills"
    sized = sorted((sum(1 for f in p.rglob("*") if f.is_file()), p.name) for p in root.iterdir() if (p / "SKILL.md").is_file())
    return [n for _, n in sized[:10]]


def ten(r):
    """A committed project holding ten kit skills in both harness folders, copied per case."""
    if "ten" not in STATE:
        d = project(r, "ten-base")
        names = kit_skill_names(r)
        expect(len(names) == 10, "ten kit skills: %s" % names)
        for n in names:
            if not (d / ".claude/skills" / n).is_dir() or not (d / ".agents/skills" / n).is_dir():
                out = uak(r, d, "skill", "add", n, env={"UAK_KIT_HOME": str(r.package.parent)})
                expect(out.returncode == 0, "add %s: %s" % (n, say(out)))
            expect((d / ".claude/skills" / n / "SKILL.md").is_file() and (d / ".agents/skills" / n / "SKILL.md").is_file(), n + " in both")
        r.g(d, "add", "-A")
        r.g(d, "commit", "-q", "-m", "ten")
        STATE["ten"] = (d, names)
    return STATE["ten"]


def at_once(r, d, argss, env=None):
    """Every command started before any is waited for; none is left running whatever happens."""
    e = r.env.copy()
    e.update(env or {})
    procs = []
    try:
        for a in argss:
            procs.append(subprocess.Popen([r.bash, ".uak/bin/uak", *a], cwd=str(d), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                          stdin=subprocess.DEVNULL, env=e))
        outs = []
        for p in procs:
            o, er = p.communicate(timeout=300)
            outs.append((p.returncode, o.decode("utf-8", "replace") + er.decode("utf-8", "replace")))
        return outs
    finally:
        for p in procs:
            if p.poll() is None:
                p.kill()
                p.wait()


def record(d):
    f = d / REC
    return f.read_text(encoding="utf-8").splitlines() if f.is_file() else []


def leftovers(d):
    """What a run must never leave: temp files of the record, a lock, hidden half copies."""
    out = [p.name for p in (d / ".uak").iterdir() if p.name.startswith("skills-removed.tmp") or p.name == "skills-removed.lock"]
    for b in (".claude/skills", ".agents/skills"):
        if (d / b).is_dir():
            out += [b + "/" + p.name for p in (d / b).iterdir() if p.name.startswith(".uak-adding-")]
    return out


def ten_removes_at_once_keep_ten_lines(r):
    tpl, names = ten(r)
    for rep in range(5):
        d = r.scratch / ("rm-ten-%d" % rep)
        shutil.copytree(tpl, d, symlinks=True)
        outs = at_once(r, d, [("skill", "remove", n) for n in names])
        for n, (code, text) in zip(names, outs):
            expect(code == 0, "repeat %d, %s: %s" % (rep, n, text[-400:]))
            expect(not (d / ".claude/skills" / n).exists() and not (d / ".agents/skills" / n).exists(), "repeat %d: %s still there" % (rep, n))
        got = record(d)
        expect(sorted(got) == sorted(names) and len(got) == 10, "repeat %d: the record holds every name once: %s" % (rep, got))
        expect(not leftovers(d), "repeat %d left %s" % (rep, leftovers(d)))
    return "5 x 10"


def a_remove_and_an_add_at_once_agree(r):
    """Both orders end in one of the two consistent states: (both folders, not recorded) or (no folder, recorded)."""
    tpl, names = ten(r)
    n = names[0]
    kit = {"UAK_KIT_HOME": str(r.package.parent)}
    seen = set()
    for rep in range(6):
        d = r.scratch / ("rm-race-%d" % rep)
        shutil.copytree(tpl, d, symlinks=True)
        if rep % 2:  # from the removed state too: the add copies while the remove looks
            expect(uak(r, d, "skill", "remove", n).returncode == 0, "removed first")
        outs = at_once(r, d, [("skill", "remove", n), ("skill", "add", n)], env=kit)
        here = [(d / b / n).exists() for b in (".claude/skills", ".agents/skills")]
        listed = n in record(d)
        expect(here in ([True, True], [False, False]), "repeat %d: the two harness copies disagree %s: %s" % (rep, here, outs))
        expect(listed != here[0], "repeat %d: record (%s) and folders (%s) disagree: %s" % (rep, listed, here, outs))
        expect(record(d).count(n) <= 1 and not leftovers(d), "repeat %d: %s %s" % (rep, record(d), leftovers(d)))
        for code, text in outs:
            expect(code == 0, "repeat %d: %s" % (rep, text[-400:]))
        seen.add("removed" if listed else "present")
    return "consistent: " + ",".join(sorted(seen))


def no_tool_line(text):
    return [l for l in text.splitlines() if l.startswith(("rm:", "mv:", "cp:", "mkdir:", "bash:", "/"))]


def said(text, word):
    """The paths a sentence 'Word: a, b.' of the command's own line names."""
    for l in text.splitlines():
        if l.startswith("skill: ") and (" %s:" % word) in l:
            part = l.split(" Removed:", 1)[1].split(". Left:", 1)[0] if word == "Removed" else l.split(" Left:", 1)[1].split(" (whole", 1)[0]
            return [p.strip() for p in part.split(",") if p.strip() and p.strip() != "none"]
    return None


def chmod_tree(p, writable):
    for root, dirs, files in os.walk(str(p)):
        for x in [root] + [os.path.join(root, f) for f in files]:
            m = os.stat(x).st_mode
            os.chmod(x, (m | 0o200) if writable else (m & ~0o222))


def posix_only(case):
    if WINDOWS:
        return "skipped on Windows (%s): chmod does not make a folder read-only there" % case
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        return "skipped as root (%s): root writes in a read-only folder" % case
    return None


def a_folder_that_cannot_be_removed_is_named(r):
    skip = posix_only("a_folder_that_cannot_be_removed_is_named")
    if skip:
        return skip
    tpl, names = ten(r)
    n = "test-first" if "test-first" in names else names[0]
    out_notes = []
    half = "webapp-testing"
    expect(half in names and (r.package / ".uak/skills" / half / "scripts").is_dir(), "a kit skill with a sub-folder: %s" % names)
    for label, n, ro in (("the whole folder read-only", n, ""), ("a sub-folder read-only (half deleted)", half, "/scripts")):
        d = r.scratch / ("rm-ro-%d" % len(out_notes))
        shutil.copytree(tpl, d, symlinks=True)
        # the whole folder: nothing in it can go; its sub-folder only: the files beside it go, the sub-folder stays (in part)
        ro_path = d / ".claude/skills" / (n + ro)
        chmod_tree(ro_path, False)
        try:
            out = uak(r, d, "skill", "remove", n)
            text = say(out)
            expect(out.returncode != 0, label + ": a failure: " + text)
            expect(not no_tool_line(text), label + ": a bare tool error leaked: %s" % no_tool_line(text))
            gone, left = said(text, "Removed"), said(text, "Left")
            expect(gone is not None and left is not None, label + ": the command's own line names what went and what is left: " + text)
            expect(left == [".claude/skills/" + n] and gone == [".agents/skills/" + n], label + ": %s / %s: %s" % (gone, left, text))
            for p in left:
                expect((d / p).exists(), label + ": said left but gone: " + p)
            for p in gone:
                expect(not (d / p).exists(), label + ": said removed but there: " + p)
            expect("is recorded in " + REC in text and record(d) == [n], label + ": the record holds it as said: %s" % record(d))
            expect("chmod -R u+w .claude/skills/%s && bash .uak/bin/uak skill remove %s" % (n, n) in text, label + ": the next step: " + text)
            expect("removed from" not in text and not leftovers(d), label + ": %s %s" % (text, leftovers(d)))
        finally:
            chmod_tree(ro_path, True)
        if ro:
            expect(not (d / ".claude/skills" / n / "SKILL.md").exists() and (d / ".claude/skills" / n / "scripts/with_server.py").is_file(),
                   label + ": the folder is left in part (the files beside the sub-folder went)")
        again = uak(r, d, "skill", "remove", n)
        expect(again.returncode == 0 and not (d / ".claude/skills" / n).exists() and record(d) == [n], label + ": the re-run finishes: " + say(again))
        out_notes.append(label)
    # what a stopped run can leave: folders with no file in them, of a recorded name, go; of a name not recorded, refused
    (d / ".claude/skills" / n / "scripts").mkdir(parents=True)
    empty = uak(r, d, "skill", "remove", n)
    expect(empty.returncode == 0 and not (d / ".claude/skills" / n).exists() and record(d) == [n], "an empty leftover of a recorded name: " + say(empty))
    (d / ".claude/skills/never-listed/sub").mkdir(parents=True)
    own = uak(r, d, "skill", "remove", "never-listed")
    expect(own.returncode != 0 and (d / ".claude/skills/never-listed/sub").is_dir() and "never-listed" not in record(d), "an empty folder not recorded: " + say(own))
    return "named, re-run done (%d)" % len(out_notes)


def a_record_that_cannot_be_written_changes_nothing(r):
    skip = posix_only("a_record_that_cannot_be_written_changes_nothing")
    if skip:
        return skip
    tpl, names = ten(r)
    n = names[1]
    d = r.scratch / "rm-rec-ro"
    shutil.copytree(tpl, d, symlinks=True)
    # .uak not writable (the disk full of the record's folder): no temp, no lock, nothing deleted
    before = snapshot(d)
    os.chmod(d / ".uak", 0o555)
    try:
        out = uak(r, d, "skill", "remove", n)
        add = uak(r, d, "skill", "add", "mcp-builder", env={"UAK_KIT_HOME": str(r.package.parent)})
    finally:
        os.chmod(d / ".uak", 0o755)
    for label, o in (("remove", out), ("add", add)):
        expect(o.returncode != 0 and ".uak" in say(o) and "nothing was changed" in say(o) and not no_tool_line(say(o)), label + ": " + say(o))
    expect(snapshot(d) == before and not leftovers(d), "nothing changed")
    # a read-only record: refused, the record and the folders as they were
    expect(uak(r, d, "skill", "remove", names[2]).returncode == 0, "a first name")
    os.chmod(d / REC, 0o444)
    before = snapshot(d)
    try:
        ro = uak(r, d, "skill", "remove", n)
    finally:
        os.chmod(d / REC, 0o644)
    expect(ro.returncode != 0 and "read-only" in say(ro) and "nothing was changed" in say(ro), "read-only record: " + say(ro))
    expect(snapshot(d) == before and not leftovers(d), "read-only record: nothing changed")
    # an add that cannot copy: no half skill at its name, the record unchanged, then the re-run adds it
    k = "mcp-builder"
    expect(uak(r, d, "skill", "remove", k).returncode == 0, "remove " + k)
    os.chmod(d / ".agents/skills", 0o555)
    try:
        half = uak(r, d, "skill", "add", k, env={"UAK_KIT_HOME": str(r.package.parent)})
    finally:
        os.chmod(d / ".agents/skills", 0o755)
    text = say(half)
    expect(half.returncode != 0 and "could not copy" in text and ".agents/skills" in text and "added to .claude/skills" in text, "add: " + text)
    expect(not (d / ".agents/skills" / k).exists() and k in record(d) and not leftovers(d) and not no_tool_line(text), "add: no half skill: " + text)
    whole = uak(r, d, "skill", "add", k, env={"UAK_KIT_HOME": str(r.package.parent)})
    expect(whole.returncode == 0 and (d / ".agents/skills" / k / "SKILL.md").is_file() and k not in record(d), "add again: " + say(whole))
    return "refused, nothing changed"


def standin(r, label, name, body):
    """A folder with a stand-in rm (bytes) that does BODY for the folders of skill NAME and is the real rm for anything else."""
    real = shutil.which("rm") or "/bin/rm"
    if WINDOWS:
        real = subprocess.run([r.bash, "-c", 'cygpath -u "$1"', "x", real], capture_output=True, text=True).stdout.strip() or real
    sd = r.scratch / ("standin-" + label)
    sd.mkdir(exist_ok=True)
    script = ('#!/bin/sh\nfor a in "$@"; do case "$a" in */skills/%s) %s;; esac; done\nexec "%s" "$@"\n' % (name, body, real))
    (sd / "rm").write_bytes(script.encode("utf-8"))
    os.chmod(sd / "rm", 0o755)
    return sd


def with_standin(r, d, sd, *args):
    e = r.env.copy()
    e["SHIM"] = str(sd)
    script = 'PATH="$(cygpath -u "$SHIM" 2>/dev/null || printf "%s" "$SHIM"):$PATH"; exec bash .uak/bin/uak "$@"'
    return subprocess.run([r.bash, "-c", script, "bash", *args], cwd=str(d), capture_output=True, text=True, errors="replace",
                          env=e, timeout=120, stdin=subprocess.DEVNULL)


def a_run_stopped_between_the_steps_converges(r):
    tpl, names = ten(r)
    n = names[3]
    notes = []
    # an rm that fails (and says so the way rm does): the command's own line, both copies left, recorded; the re-run ends it
    d = r.scratch / "rm-stop-fail"
    shutil.copytree(tpl, d, symlinks=True)
    sd = standin(r, "fail", n, "printf 'rm: cannot remove %s: Device or resource busy\\n' \"$a\" >&2; exit 1")
    out = with_standin(r, d, sd, "skill", "remove", n)
    text = say(out)
    expect(out.returncode != 0 and not no_tool_line(text), "failing rm: " + text)
    expect(said(text, "Removed") == [] and said(text, "Left") == [".claude/skills/" + n, ".agents/skills/" + n], "both left: " + text)
    expect(record(d) == [n] and (d / ".claude/skills" / n).is_dir() and not leftovers(d), "recorded, folders there: " + text)
    again = uak(r, d, "skill", "remove", n)
    expect(again.returncode == 0 and not (d / ".claude/skills" / n).exists() and not (d / ".agents/skills" / n).exists() and record(d) == [n],
           "re-run converges: " + say(again))
    notes.append("failing rm")
    if WINDOWS:
        notes.append("signals skipped on Windows (a_run_stopped_between_the_steps_converges: a stand-in's kill of a Git Bash parent is not reliable)")
        return ", ".join(notes)
    # killed (SIGKILL) between the record and the folders: the lock keeps the dead holder's name; the next run breaks it
    d = r.scratch / "rm-stop-kill"
    shutil.copytree(tpl, d, symlinks=True)
    sd = standin(r, "kill", n, "kill -9 $PPID; exit 1")
    out = with_standin(r, d, sd, "skill", "remove", n)
    expect(out.returncode != 0 and record(d) == [n] and (d / ".claude/skills" / n).is_dir(), "killed after the record: %s %s" % (out.returncode, say(out)))
    expect((d / LOCK).is_dir(), "the killed holder's lock is left (what the next run must break)")
    other = uak(r, d, "skill", "remove", names[4])
    expect(other.returncode == 0 and record(d) == [n, names[4]], "a killed holder does not block another name: " + say(other))
    again = uak(r, d, "skill", "remove", n)
    expect(again.returncode == 0 and not (d / ".claude/skills" / n).exists() and not (d / ".agents/skills" / n).exists(), "re-run: " + say(again))
    expect(record(d) == [n, names[4]] and not leftovers(d), "converged: %s %s" % (record(d), leftovers(d)))
    notes.append("SIGKILL")
    # stopped by SIGTERM: the command says what is left, drops its lock, leaves no temp
    d = r.scratch / "rm-stop-term"
    shutil.copytree(tpl, d, symlinks=True)
    sd = standin(r, "term", n, "kill -TERM $PPID; exit 1")
    out = with_standin(r, d, sd, "skill", "remove", n)
    text = say(out)
    expect(out.returncode != 0 and "stopped" in text and said(text, "Left") and not leftovers(d) and record(d) == [n], "TERM: %s %s" % (text, leftovers(d)))
    again = uak(r, d, "skill", "remove", n)
    expect(again.returncode == 0 and not (d / ".claude/skills" / n).exists() and record(d) == [n], "after TERM: " + say(again))
    notes.append("SIGTERM")
    return ", ".join(notes)


HOLD = r'''. .uak/bin/lib/lock.sh
uak_lock_take .uak/skills-removed.lock 50 10 || { echo nolock > "$READY"; exit 1; }
echo held > "$READY"
i=0; while [ ! -e "$GO" ] && [ "$i" -lt 2400 ]; do i=$((i + 1)); sleep 0.05; done
uak_lock_drop .uak/skills-removed.lock
'''


def a_held_lock_refuses_and_changes_nothing(r):
    tpl, names = ten(r)
    d = r.scratch / "rm-held"
    shutil.copytree(tpl, d, symlinks=True)
    ready, go = r.scratch / "held-ready", r.scratch / "held-go"
    e = r.env.copy()
    e.update(READY=ready.as_posix(), GO=go.as_posix())
    holder = subprocess.Popen([r.bash, "-c", HOLD], cwd=str(d), env=e, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        t0 = time.monotonic()
        while not ready.exists() and holder.poll() is None and time.monotonic() - t0 < 120:
            time.sleep(0.05)
        expect(ready.exists() and ready.read_text().strip() == "held", "the holder took the lock")
        before = snapshot(d)
        quick = {"UAK_SKILL_LOCK_LOOKS": "5", "UAK_KIT_HOME": str(r.package.parent)}
        for args in (("skill", "remove", names[5]), ("skill", "add", "mcp-builder")):
            out = uak(r, d, *args, env=quick)
            text = say(out)
            expect(out.returncode != 0 and "another uak skill command" in text and "nothing was changed" in text and "run the same command again" in text.lower(),
                   "%s refused: %s" % (args[1], text))
            expect(snapshot(d) == before, args[1] + ": nothing changed")
    finally:
        go.write_bytes(b"go\n")
        try:
            holder.wait(timeout=60)
        except subprocess.TimeoutExpired:
            holder.kill()
            holder.wait()
    after = uak(r, d, "skill", "remove", names[5])
    expect(after.returncode == 0 and record(d) == [names[5]] and not leftovers(d), "once released it runs: " + say(after))
    return "refused in its bound"


def a_refused_name_is_shown_cleaned(r):
    d = project(r, "clean-name")
    for nm, shown in (("bad\x1b[31mred", "'bad??31mred'"), ("two\nlines", "'two?lines'"), ("accént/x", "'acc??nt?x'")):
        out = uak_name(r, d, nm)
        text = say(out)
        expect(out.returncode != 0 and "not a skill name" in text and shown in text, "%r shown as %s: %r" % (nm, shown, text))
        expect("\x1b" not in text and len([l for l in text.splitlines() if l]) == 1, "%r: one plain line: %r" % (nm, text))
    long = uak_name(r, d, "y" * 299 + "/")
    expect("y" * 60 + "... (cut at 60)" in say(long) and "y" * 61 not in say(long), "cut at 60: " + say(long)[:200])
    return "cleaned"


TESTS = [skill_remove_records_the_opt_out, an_update_does_not_fetch_a_removed_skill, skill_add_takes_it_back,
         a_teams_own_skill_is_not_removed, hostile_names_are_refused, a_symlinked_folder_loses_only_the_link,
         ten_removes_at_once_keep_ten_lines, a_remove_and_an_add_at_once_agree, a_folder_that_cannot_be_removed_is_named,
         a_record_that_cannot_be_written_changes_nothing, a_run_stopped_between_the_steps_converges,
         a_held_lock_refuses_and_changes_nothing, a_refused_name_is_shown_cleaned]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    fails = 0
    with tempfile.TemporaryDirectory(prefix="uak-skill-remove-") as tmp:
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
    print("SKILL_REMOVE_RESULT %s failed=%d" % ("PASS" if not fails else "FAIL", fails))
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
