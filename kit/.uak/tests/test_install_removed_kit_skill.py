#!/usr/bin/env python3
"""UAK-434: a kit skill the team took out with `uak skill remove` stays out. Why (2026-12-15): only the fetch of external
skills read .uak/skills-removed; the installer placed every skill of the mode again on the next --update. Real installs
from this kit into disposable Git repositories, one per state; no network."""
import argparse
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from test_external_skills import NAME as EXTERNAL, remote, row
from test_hack import Runner, expect, resolve_binary
from test_skills_windows_clone import repo

REC = ".uak/skills-removed"
BASES = (".claude/skills", ".agents/skills")
SAID = "  = kept out: %s (your team removed it; uak skill add %s brings it back)"
BY_HAND = "  = kept out: %s (your team removed it; without its line in .uak/skills-removed, an update brings it back)"
OUT = "skill: %s is in %s: install.sh does not place it again. "
AGAIN = "run the kit's installer again with --update and the same options this project was installed with."
REVERT = ("Make this removal a commit of its own: git revert of that commit brings the skill back as it was last committed. "
          "If Git stops at %s (it changed since), leave only the names that stay out." % REC)
BY_INSTALLER = "To bring it back, take its line out of that file, commit your changes, then " + AGAIN
OPTIONS = ("--mode", "sprint", "--stack", "django", "--harness", "claude,codex")
STATE = {}


def install(r, d, *args, options=OPTIONS, tsv=None):
    env = dict(r.env, UAK_EXTERNAL_SKILLS_TSV=str(tsv)) if tsv else dict(r.env, UAK_EXTERNAL_SKILLS="off")
    out = subprocess.run([r.bash, str(r.package.parent / "install.sh"), *options, *args, str(d)],
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env, timeout=240, stdin=subprocess.DEVNULL)
    text = out.stdout.decode("utf-8", "replace").replace("\r\n", "\n")
    expect(out.returncode == 0, "the installer: " + text[-800:])
    return text


def update(r, d):
    return install(r, d, "--update", "--no-check")


def uak(r, d, *args):
    env = dict(r.env, UAK_KIT_HOME=str(r.package.parent))
    out = subprocess.run([r.bash, ".uak/bin/uak", *args], cwd=str(d), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env,
                         timeout=120, stdin=subprocess.DEVNULL)
    text = out.stdout.decode("utf-8", "replace")
    expect(out.returncode == 0, "uak %s: %s" % (" ".join(args), text[-600:]))
    return text


def project(r, label):
    """A copy of one installed and committed project, in a folder with an accent and a space."""
    if "base" not in STATE:
        d = repo(r, "base ñ")
        STATE["first"] = install(r, d)
        r.g(d, "add", "-A")
        r.g(d, "commit", "-q", "-m", "kit")
        STATE["base"] = d
    d = r.scratch / ("proyecto ñ " + label)
    shutil.copytree(str(STATE["base"]), str(d), symlinks=True)
    return d


def skills(d):
    return {base: sorted(p.name for p in (d / base).iterdir()) for base in BASES}


def a_removed_kit_skill_stays_out_on_update(r):
    d = project(r, "removed")
    before = skills(d)
    # One of the mode, one of the stack, and a phase skill, which only .agents/skills has.
    for name in ("webapp-testing", "stack-django", "uak-demo"):
        expect(any(name in names for names in before.values()), name + " was installed: %s" % before)
        uak(r, d, "skill", "remove", name)
    left = {base: [n for n in names if n not in ("webapp-testing", "stack-django", "uak-demo")] for base, names in before.items()}
    for turn in ("the first update", "the second update"):
        text = update(r, d)
        expect(skills(d) == left, "%s: the three stay out and no other goes: %s" % (turn, skills(d)))
        lines = [ln for ln in text.splitlines() if "kept out" in ln]
        expect(lines == [SAID % ("webapp-testing", "webapp-testing"), BY_HAND % "stack-django", BY_HAND % "uak-demo"], "%s: each said once: %s" % (turn, lines))
        expect((d / REC).read_bytes().split() == [b"webapp-testing", b"stack-django", b"uak-demo"], turn + " kept the record")
    # The lines are true: each way back brings the skill back.
    uak(r, d, "skill", "add", "webapp-testing")
    (d / REC).write_bytes(b"")
    text = update(r, d)
    expect(skills(d) == before and "kept out" not in text, "all are back: %s" % skills(d))
    # A record from a Windows checkout (CRLF), with blanks around a name; a name in it is a whole name: test-first-ours is not test-first.
    (d / REC).write_bytes(b"product-ui\r\n  frontend-design \t\r\ntest-first-ours\r\n")
    shutil.rmtree(str(d / BASES[0] / "product-ui"))
    shutil.rmtree(str(d / BASES[1] / "product-ui"))
    for base in BASES:
        shutil.rmtree(str(d / base / "frontend-design"))
    shutil.rmtree(str(d / BASES[0] / "test-first"))
    text = update(r, d)
    expect([ln for ln in text.splitlines() if "kept out" in ln] == [SAID % (n, n) for n in ("frontend-design", "product-ui")], "CRLF and blanks: " + text[:1500])
    expect(not has(d, "product-ui") and not has(d, "frontend-design") and "test-first" in skills(d)[BASES[0]], "the two alone are out: %s" % skills(d))
    # An install into a project that has the record but no engine reads it too.
    fresh = repo(r, "fresh ñ")
    (fresh / ".uak").mkdir()
    (fresh / REC).write_bytes(b"frontend-design\n")
    text = install(r, fresh)
    expect(SAID % ("frontend-design", "frontend-design") in text.splitlines() and not any("frontend-design" in n for n in skills(fresh).values()), "a first install: " + text[:1500])
    return "out in both folders after two updates, and back when asked"


def pasted(r, d, command):
    """Runs a printed command at the project's root, as a person who pastes it does."""
    out = subprocess.run([r.bash, "-c", command], cwd=str(d), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                         env=dict(r.env, UAK_KIT_HOME=r.package.parent.as_posix()), timeout=240)
    text = out.stdout.decode("utf-8", "replace")
    expect(out.returncode == 0, "the printed command runs: %s: %s" % (command, text[-800:]))


def files(d, *but):
    """The project's files and their text (a checkout may change the line ends), without Git's and the skills named in BUT."""
    out = {}
    for p in d.rglob("*"):
        rel = p.relative_to(d)
        if p.is_file() and rel.parts[0] != ".git" and not (rel.parts[1:2] == ("skills",) and rel.parts[2] in but):
            out[rel.as_posix()] = p.read_bytes().replace(b"\r\n", b"\n")
    return out


def same_files(before, after, label):
    diff = ["%s %s" % ("+" if k not in before else "-" if k not in after else "~", k)
            for k in sorted(set(before) | set(after)) if before.get(k) != after.get(k)]
    expect(not diff, "%s: the project is as it was, not: %s" % (label, " ".join(diff[:40])))


def has(d, name):
    return [base for base in BASES if (d / base / name / "SKILL.md").is_file()]


def commit(r, d, message):
    r.g(d, "add", "-A")
    r.g(d, "commit", "-q", "-m", message)


def untrack(r, d, *paths):
    (d / ".git/info").mkdir(exist_ok=True)
    with (d / ".git/info/exclude").open("ab") as f:   # not .gitignore: the installer lists that file as its own while it is unedited
        f.write("".join("/%s/\n" % p for p in paths).encode())
    r.g(d, "rm", "-r", "-q", "--cached", *paths)
    commit(r, d, "not in Git")


def removed(r, d, name, way):
    """`skill remove NAME` ends with the line of WAY, and prints nothing a shell would run nor a name of .uak/stacks."""
    text = uak(r, d, "skill", "remove", name).replace("\r\n", "\n")
    expect(text.splitlines()[-1] == OUT % (name, REC) + way, "%s: the last line is %r, not: %s" % (name, OUT % (name, REC) + way, text))
    rest = text.replace(name, "")
    expect(not any(word in rest for word in ("$", "`", "django", "touch")), "%s: text of the project in: %s" % (name, text))
    expect(not has(d, name), name + " is out")


def unlist(d, *names):
    left = [ln for ln in (d / REC).read_text(encoding="utf-8").splitlines() if ln not in names]
    (d / REC).write_bytes("".join(ln + "\n" for ln in left).encode())


def remove_says_what_an_update_does(r):
    """Each way back that `uak skill` prints is followed as printed, and the project's files are then what they were."""
    d = project(r, "words")
    # A skill of the mode, and one the team had added: `skill add` knows both.
    uak(r, d, "skill", "add", "mcp-builder")
    before = files(d)
    for name in ("webapp-testing", "mcp-builder"):
        way = "To bring it back, run: bash .uak/bin/uak skill add " + name
        removed(r, d, name, way)
        pasted(r, d, way.split("run: ", 1)[1])
        expect((d / REC).read_bytes() == b"", "the record is empty again")
        (d / REC).unlink()
        same_files(before, files(d), way)
    # A phase skill, one of the stack and an external one, with folders that Git does not have (of the stack's, one of the two).
    commit(r, d, "ours")
    untrack(r, d, BASES[1])
    url, sha, tree = remote(r, "words")
    tsv = r.scratch / "words.tsv"
    tsv.write_text(row(url, sha, tree) + "\n", encoding="utf-8", newline="\n")
    before = files(d)
    for name in ("uak-demo", "stack-django"):
        removed(r, d, name, BY_INSTALLER)
    with (d / REC).open("ab") as f:
        f.write((EXTERNAL + "\n").encode())
    text = uak(r, d, "skill", "add", EXTERNAL).replace("\r\n", "\n")
    expect(text == "skill: %s is an external skill: it is no longer in %s. Commit your changes, then, to fetch the skill, %s\n" % (EXTERNAL, REC, AGAIN), "the external one: " + text)
    unlist(d, "uak-demo", "stack-django")
    commit(r, d, "the record")
    install(r, d, "--update", "--no-check", tsv=tsv)
    expect(has(d, "uak-demo") == [BASES[1]] and has(d, "stack-django") == list(BASES) and has(d, EXTERNAL) == list(BASES), "the three are back: %s" % skills(d))
    after = files(d, EXTERNAL)
    expect(after.pop(REC) == b"", "the record is empty")
    listed = ".uak/installed-files.txt"   # it lists the external skill too, which is new here
    after[listed] = b"".join(ln for ln in after[listed].splitlines(True) if EXTERNAL.encode() not in ln)
    same_files(before, after, "the installer with the same options")
    return "five skills back"


def git_revert_brings_a_removed_skill_back(r):
    """Folders that Git has: the removal is a commit, and its revert puts back the folders and the record, nothing else."""
    d = project(r, "revert")
    names = ("stack-django", "uak-demo", EXTERNAL)
    for base in BASES:
        (d / base / EXTERNAL / "references").mkdir(parents=True)
        (d / base / EXTERNAL / "SKILL.md").write_text("---\nname: ext-skill\n---\nbody\n", encoding="utf-8", newline="\n")
        (d / base / EXTERNAL / "references/a.md").write_text("ref\n", encoding="utf-8", newline="\n")
    r.g(d, "add", "-A")
    tree = r.g(d, "write-tree", "--prefix=%s/%s/" % (BASES[0], EXTERNAL)).stdout.strip()
    (d / ".uak/settings/external-skills.tsv").write_text(row("file:///none", "c" * 40, tree) + "\n", encoding="utf-8", newline="\n")
    evil = d / ".uak/stacks/z$(touch X)/skills/stack-django"   # a folder name of the project is never printed
    evil.mkdir(parents=True)
    (evil / "SKILL.md").write_text("ours\n", encoding="utf-8")
    commit(r, d, "an external skill")
    before = files(d)
    for name in names:
        removed(r, d, name, REVERT)
        commit(r, d, "without " + name)
        r.g(d, "revert", "--no-edit", "HEAD")
        same_files(before, files(d), "git revert of the removal of " + name)
    # Three removals, and the first one undone: Git stops at the record, as the line says.
    for name in names:
        removed(r, d, name, REVERT)
        commit(r, d, "without " + name)
    r.g(d, "revert", "--no-edit", "HEAD~2", allowed=(1,))
    stopped = r.g(d, "diff", "--name-only", "--diff-filter=U").stdout.split()
    expect(stopped == [REC], "Git stops at the record alone: %s" % stopped)
    (d / REC).write_bytes(("\n".join(names[1:]) + "\n").encode())
    r.g(d, "add", REC)
    r.g(d, "-c", "core.editor=true", "revert", "--continue")
    after = files(d)
    expect(after.pop(REC).split() == [n.encode() for n in names[1:]], "the record keeps the other two")
    same_files({k: v for k, v in before.items() if k.split("/")[1:2] != ["skills"] or k.split("/")[2] not in names[1:]}, after, "the first of three")
    # What a revert would not bring back whole is not promised: a record that Git ignores, and a project with no commit.
    r.g(d, "checkout", "-q", "-f", "HEAD~6", "--", *BASES)
    r.g(d, "rm", "-q", "-f", REC)
    commit(r, d, "all back")
    (d / ".git/info").mkdir(exist_ok=True)
    (d / ".git/info/exclude").write_text(REC + "\n", encoding="utf-8", newline="\n")
    removed(r, d, "stack-django", BY_INSTALLER)
    (d / ".git/info/exclude").write_text("", encoding="utf-8")
    r.g(d, "update-ref", "-d", "HEAD")
    removed(r, d, "uak-demo", BY_INSTALLER)
    return "three skills, and the first of three removals"


def the_way_back_of_an_adopted_project_works(r):
    """The team's own .claude/CLAUDE.md has a pending proposal, which must still be there after either way back."""
    if os.name == "nt":
        return "SKIPPED on Windows, for time: an adoption and two updates; the lines and both ways back are held there by the cases above"
    d = r.scratch / "adoptado ñ"
    d.mkdir()
    r.g(d, "init", "-q", "-b", "main")
    (d / ".claude").mkdir()
    for name in ("README.md", ".claude/CLAUDE.md"):
        (d / name).write_text("ours\n", encoding="utf-8")
    commit(r, d, "ours")
    options = ("--adopt", "--harness", "claude,codex", "--stack", "django")
    install(r, d, "--no-check", options=options)
    expect(has(d, "stack-django") == list(BASES), "the adoption placed it: %s" % skills(d))
    expect(b".claude/CLAUDE.md" in (d / ".uak/adopt/proposed.patch").read_bytes(), "a proposal for CLAUDE.md is pending")
    commit(r, d, "the kit")
    before = files(d)
    for name in ("stack-django", "uak-spec"):
        removed(r, d, name, REVERT)
        commit(r, d, "without " + name)
        if name == "stack-django":
            install(r, d, "--update", "--no-check", options=options)
            expect(not has(d, name), "an update of an adopted project keeps it out: %s" % skills(d))
        r.g(d, "revert", "--no-edit", "HEAD")
        same_files(before, files(d), "git revert in an adopted project: " + name)
    untrack(r, d, *(base + "/stack-django" for base in BASES))
    before = files(d)
    removed(r, d, "stack-django", BY_INSTALLER)
    unlist(d, "stack-django")
    commit(r, d, "the record")
    install(r, d, "--update", "--no-check", options=options)
    after = files(d)
    expect(after.pop(REC) == b"", "the record is empty")
    same_files(before, after, "the installer with the same options, in an adopted project")
    return "out after an update, back both ways"


def an_unreadable_record_places_no_kit_skill(r):
    d = project(r, "unreadable")
    gone = "webapp-testing"
    mine = d / BASES[0] / "product-ui/SKILL.md"
    for base in BASES:
        shutil.rmtree(str(d / base / gone))
    kept = skills(d)
    for label, words in (("a line that is no name", "is not a skill name"), ("a folder", "cannot be read as a file")):
        if label == "a folder":
            (d / REC).unlink()
            (d / REC).mkdir()
        else:
            (d / REC).write_bytes(b"../x\n")
        text = update(r, d)
        lines = [ln for ln in text.splitlines() if "no kit skill was placed" in ln]
        expect(len(lines) == 1 and REC in lines[0] and words in lines[0], "%s: said once, with the reason: %s" % (label, text[:1500]))
        expect(skills(d) == kept and mine.is_file(), "%s: nothing placed, nothing deleted: %s" % (label, skills(d)))
        expect((d / ".uak/bin/uak").is_file() and not (d / ".uak/INSTALLING").exists(), label + ": the update came to its end")
    return "nothing placed, nothing deleted"


def no_record_places_every_skill(r):
    d = project(r, "none")
    expect(not (d / REC).exists() and "kept out" not in STATE["first"], "no record, no word of it")
    have = skills(d)
    kit = r.package / ".uak/skills"
    for name in ("karpathy-guidelines", "verification-before-completion", "systematic-debugging", "webapp-testing", "test-first",
                 "frontend-design", "redesign-existing-projects", "product-ui", "landing-story"):
        for base in BASES:
            for p in (kit / name).rglob("*"):
                if p.is_file() and "__pycache__" not in p.parts:
                    q = d / base / name / p.relative_to(kit / name)
                    expect(q.is_file() and q.read_bytes().replace(b"\r\n", b"\n") == p.read_bytes().replace(b"\r\n", b"\n"), "%s is whole in %s: %s" % (name, base, q))
    expect("stack-django" in have[BASES[0]] and "stack-django" in have[BASES[1]], "the stack's skill: %s" % have)
    expect("uak-demo" in have[BASES[1]] and "uak-spec" not in have[BASES[1]], "the phase skills of the mode: %s" % have)
    (d / REC).write_bytes(b"\n")   # what `uak skill add` leaves when it takes the last name out
    shutil.rmtree(str(d / BASES[0] / "test-first"))
    text = update(r, d)
    expect(skills(d) == have and "kept out" not in text and "no kit skill" not in text, "an empty record keeps nothing out: " + text[:1500])
    return "%d and %d folders" % (len(have[BASES[0]]), len(have[BASES[1]]))


TESTS = [a_removed_kit_skill_stays_out_on_update, remove_says_what_an_update_does, git_revert_brings_a_removed_skill_back,
         the_way_back_of_an_adopted_project_works, an_unreadable_record_places_no_kit_skill, no_record_places_every_skill]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    if not (args.package.resolve().parent / "install.sh").is_file():
        print("INSTALL_REMOVED_KIT_SKILL_RESULT SKIP (installer tests run from the kit source checkout)")
        return 0
    fails = 0
    with tempfile.TemporaryDirectory(prefix="uak-removed-skill-") as tmp:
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
    print("INSTALL_REMOVED_KIT_SKILL_RESULT %s failed=%d" % ("PASS" if not fails else "FAIL", fails))
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
