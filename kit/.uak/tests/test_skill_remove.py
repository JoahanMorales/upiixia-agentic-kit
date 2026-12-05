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
        expect(snapshot(d) == before, "nothing changed %s" % (extra,))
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


TESTS = [skill_remove_records_the_opt_out, an_update_does_not_fetch_a_removed_skill, skill_add_takes_it_back,
         a_teams_own_skill_is_not_removed, hostile_names_are_refused, a_symlinked_folder_loses_only_the_link]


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
