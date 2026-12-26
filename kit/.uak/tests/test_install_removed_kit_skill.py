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
OUT = "skill: %s is in %s: install.sh does not place it again. To bring it back, "
STATE = {}


def install(r, d, *args):
    env = dict(r.env, UAK_EXTERNAL_SKILLS="off")
    out = subprocess.run([r.bash, str(r.package.parent / "install.sh"), "--mode", "sprint", "--stack", "django", "--harness", "claude,codex", *args, str(d)],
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


def way_back(r, text, name, start):
    """The command a line of `uak skill` ends with, as it is printed (<kit folder> filled in, as its reader does)."""
    lines = [ln for ln in text.splitlines() if ln.startswith(start)]
    expect(len(lines) == 1 and "run: " in lines[0], "one line of %s names a command: %s" % (name, text))
    return lines[0].split("run: ", 1)[1].replace("<kit folder>", '"%s"' % r.package.parent.as_posix())


def pasted(r, d, command, **env):
    """Runs a printed command at the project's root, as a person who pastes it does."""
    out = subprocess.run([r.bash, "-c", command], cwd=str(d), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                         env=dict(r.env, UAK_KIT_HOME=r.package.parent.as_posix(), **env), timeout=240)
    text = out.stdout.decode("utf-8", "replace")
    expect(out.returncode == 0, "the printed command runs: %s: %s" % (command, text[-800:]))
    return text


def unlist(r, d, *names):
    left = [ln for ln in (d / REC).read_text(encoding="utf-8").splitlines() if ln not in names]
    (d / REC).write_bytes("".join(ln + "\n" for ln in left).encode())
    r.g(d, "add", "-A")
    r.g(d, "commit", "-q", "--no-verify", "-m", "the record")


def files(d, *but):
    """The project's files and their bytes, without Git's, the record and the skills named in BUT."""
    out = {}
    for p in d.rglob("*"):
        rel = p.relative_to(d)
        if p.is_file() and rel.parts[0] != ".git" and rel.as_posix() != REC and not (rel.parts[1:2] == ("skills",) and rel.parts[2] in but):
            out[rel.as_posix()] = p.read_bytes()
    return out


def same_files(before, after, label):
    diff = ["%s %s" % ("+" if k not in before else "-" if k not in after else "~", k)
            for k in sorted(set(before) | set(after)) if before.get(k) != after.get(k)]
    expect(not diff, "%s: the skill alone comes back, not: %s" % (label, " ".join(diff[:40])))


def has(d, name):
    return [base for base in BASES if (d / base / name / "SKILL.md").is_file()]


def remove_says_what_an_update_does(r):
    """The commands `uak skill` prints are run as printed, and each brings its skill back."""
    d = project(r, "words")
    # A skill of the mode, and one the team had added: `skill add` knows both.
    uak(r, d, "skill", "add", "mcp-builder")
    for name in ("webapp-testing", "mcp-builder"):
        text = uak(r, d, "skill", "remove", name)
        command = way_back(r, text, name, OUT % (name, REC))
        expect(not has(d, name) and "still places" not in text, "%s is out: %s" % (name, text))
        pasted(r, d, command)
        expect(has(d, name) == list(BASES), "%s is back: %s" % (command, skills(d)))
    # A phase skill, one of the stack, and an external one: only the installer places them.
    url, commit, tree = remote(r, "words")
    tsv = r.scratch / "words.tsv"
    for path in (tsv, d / ".uak/settings/external-skills.tsv"):
        path.write_text(row(url, commit, tree) + "\n", encoding="utf-8", newline="\n")
    said = {}
    before = files(d)
    for name in ("uak-demo", "stack-django"):
        said[name] = way_back(r, uak(r, d, "skill", "remove", name), name, OUT % (name, REC) + "take its line out of that file, commit that, then run: ")
    with (d / REC).open("ab") as f:
        f.write((EXTERNAL + "\n").encode())
    fetch = way_back(r, uak(r, d, "skill", "add", EXTERNAL), EXTERNAL, "skill: %s is an external skill: it is no longer in %s." % (EXTERNAL, REC))
    unlist(r, d, "uak-demo", "stack-django")
    expect(fetch == said["uak-demo"], "one command for both: %s | %s" % (fetch, said["uak-demo"]))
    pasted(r, d, fetch, UAK_EXTERNAL_SKILLS_TSV=str(tsv))
    expect(has(d, "uak-demo") == [BASES[1]] and has(d, EXTERNAL) == list(BASES), "%s: both are back: %s" % (fetch, skills(d)))
    pasted(r, d, said["stack-django"], UAK_EXTERNAL_SKILLS="off")
    expect(has(d, "stack-django") == list(BASES), "%s: back: %s" % (said["stack-django"], skills(d)))
    after = files(d, EXTERNAL)
    for tree in (before, after):   # this case edited a kit file: an update saves it and puts the kit's back; and it lists the external skill
        for path in [p for p in tree if p.startswith((".uak/local-patches/", ".uak/settings/external-skills.tsv", ".uak/installed-files.txt"))]:
            del tree[path]
    same_files(before, after, "claude and codex")
    return "five skills back by the printed commands"


def the_printed_update_adds_no_other_file(r):
    """A team keeps the harnesses, the MCP choice and the kit's tests it installed with; files of its own name no harness."""
    rows = [("claude", ())]
    if os.name != "nt":   # for time: Windows runs one harness here and two in the case above
        rows.append(("claude,codex,cursor,gemini", ("--no-mcp", "--with-tests")))
    for harness, more in rows:
        d = repo(r, "with %d ñ" % len(harness.split(",")))
        ours = {".mcp.json": '{"mcpServers": {"ours": {"command": "x"}}}\n'} if more else {".codex/config.toml": "# ours\n", ".cursor/rules/ours.mdc": "ours\n", ".gemini/ours.md": "ours\n"}
        for path, text in ours.items():
            (d / path).parent.mkdir(parents=True, exist_ok=True)
            (d / path).write_text(text, encoding="utf-8", newline="\n")
        install(r, d, "--harness", harness, *more)
        before = files(d)
        command = way_back(r, uak(r, d, "skill", "remove", "stack-django"), "stack-django", OUT % ("stack-django", REC) + "take its line out of that file, commit that, then run: ")
        unlist(r, d, "stack-django")
        pasted(r, d, command, UAK_EXTERNAL_SKILLS="off")
        same_files(before, files(d), command)
        if not more:
            # Nothing of the kit says which: the reader fills it in, and the command as it is runs no install.
            (d / ".claude/CLAUDE.md").unlink()
            command = way_back(r, uak(r, d, "skill", "remove", "stack-django"), "stack-django", OUT % ("stack-django", REC))
            expect(" --harness <those you use of claude,codex,cursor,gemini> " in command, "no harness to read: " + command)
    return "%d installs" % len(rows)


def the_kit_folder_is_printed_so_that_it_pastes(r):
    """The installer's command with other kit folders and modes; a stand-in installer says what it was given."""
    d = project(r, "folder")
    (d / ".uak/settings/external-skills.tsv").write_text(row("file:///none", "c" * 40, "t" * 40) + "\n", encoding="utf-8", newline="\n")
    start = "skill: %s is an external skill" % EXTERNAL
    env = dict(r.env, UAK_KIT_HOME="")
    wrong = []

    def printed():
        out = subprocess.run([r.bash, ".uak/bin/uak", "skill", "add", EXTERNAL], cwd=str(d), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env,
                             timeout=120, stdin=subprocess.DEVNULL)
        lines = [ln for ln in out.stdout.decode("utf-8", "replace").splitlines() if ln.startswith(start) and "run: " in ln]
        expect(len(lines) == 1, "a command is named: %r" % out.stdout)
        return lines[0].split("run: ", 1)[1]

    for home, word in (("kit", "./kit"), ("-x", "./-x"), ("a kit", '"./a kit"'), ("a$b", "<kit folder>"), ("no-installer", "<kit folder>")):
        (d / home).mkdir()
        if home != "no-installer":
            (d / home / "install.sh").write_text('printf "%s\\n" "$@" > ran.txt\n', encoding="utf-8", newline="\n")
        r.g(d, "config", "uak.kitHome", home)
        command = printed()
        if command != "bash " + word + "/install.sh --mode sprint --harness claude,codex --stack django --update .":
            wrong.append("%r: %s" % (home, command))
        elif not word.startswith("<"):
            pasted(r, d, command)
            if (d / "ran.txt").read_text(encoding="utf-8").split() != ["--mode", "sprint", "--harness", "claude,codex", "--stack", "django", "--update", "."]:
                wrong.append("%r ran otherwise: %s" % (home, command))
            (d / "ran.txt").unlink()
    expect(not wrong, "\n".join(wrong))
    env["UAK_KIT_HOME"] = "kit"   # it wins over uak.kitHome
    (d / ".uak/PROJECT.md").write_text("no mode\n", encoding="utf-8")
    command = printed()
    expect(command == "bash ./kit/install.sh --mode <sprint or marathon> --harness claude,codex --stack django --update .", "no mode to read: " + command)
    return "5 folders"


def the_way_back_of_an_adopted_project_works(r):
    """Its --update takes no mode from us, and refuses while the record has a change that is not committed."""
    if os.name == "nt":
        return "SKIPPED on Windows, for time: an adoption and two updates; the command's words are held there by the case above"
    d = r.scratch / "adoptado ñ"
    d.mkdir()
    r.g(d, "init", "-q", "-b", "main")
    (d / "README.md").write_text("ours\n", encoding="utf-8")
    kit = '"%s"/install.sh' % r.package.parent.as_posix()
    for args in ("--adopt --no-check --stack django .", "--update --no-check --stack django ."):
        r.g(d, "add", "-A")
        r.g(d, "commit", "-q", "--no-verify", "-m", "before " + args)
        pasted(r, d, "bash " + kit + " " + args, UAK_EXTERNAL_SKILLS="off")
        if "--adopt" in args:
            expect(has(d, "stack-django") == list(BASES), "the adoption placed it: %s" % skills(d))
            before = files(d)
            command = way_back(r, uak(r, d, "skill", "remove", "stack-django"), "stack-django", OUT % ("stack-django", REC) + "take its line out of that file, commit that, then run: ")
    expect(not has(d, "stack-django"), "an update of an adopted project keeps it out: %s" % skills(d))
    expect("--mode" not in command, "no mode is named: adoption refuses any but its own, whatever PROJECT.md says: " + command)
    unlist(r, d, "stack-django")
    pasted(r, d, command, UAK_EXTERNAL_SKILLS="off")
    expect(has(d, "stack-django") == list(BASES), "%s: back: %s" % (command, skills(d)))
    same_files(before, files(d), command)
    return "out after an update, back by the printed command"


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


TESTS = [a_removed_kit_skill_stays_out_on_update, remove_says_what_an_update_does, the_printed_update_adds_no_other_file, the_kit_folder_is_printed_so_that_it_pastes,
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
