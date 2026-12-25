#!/usr/bin/env python3
"""UAK-434: a kit skill the team took out with `uak skill remove` stays out. Why (2026-12-15): only the fetch of external
skills read .uak/skills-removed; the installer placed every skill of the mode again on the next --update. Real installs
from this kit into disposable Git repositories, one per state; no network."""
import argparse
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from test_hack import Runner, expect, resolve_binary
from test_skills_windows_clone import repo

REC = ".uak/skills-removed"
BASES = (".claude/skills", ".agents/skills")
SAID = "  = kept out: %s (your team removed it; uak skill add %s brings it back)"
BY_HAND = "  = kept out: %s (your team removed it; without its line in .uak/skills-removed, an update brings it back)"
WORDS = ("skill: %s is in %s: install.sh does not place it again. To bring it back: take its line out of that file, then "
         "uak start --update; for a skill you had added, uak skill add %s.")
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
    # A record from a Windows checkout (CRLF); a name in it is a whole name: test-first-ours is not test-first.
    (d / REC).write_bytes(b"product-ui\r\ntest-first-ours\r\n")
    shutil.rmtree(str(d / BASES[0] / "product-ui"))
    shutil.rmtree(str(d / BASES[1] / "product-ui"))
    shutil.rmtree(str(d / BASES[0] / "test-first"))
    text = update(r, d)
    expect([ln for ln in text.splitlines() if "kept out" in ln] == [SAID % ("product-ui", "product-ui")], "CRLF: " + text[:1500])
    expect("product-ui" not in skills(d)[BASES[0]] and "test-first" in skills(d)[BASES[0]], "product-ui alone is out: %s" % skills(d))
    # An install into a project that has the record but no engine reads it too.
    fresh = repo(r, "fresh ñ")
    (fresh / ".uak").mkdir()
    (fresh / REC).write_bytes(b"frontend-design\n")
    text = install(r, fresh)
    expect(SAID % ("frontend-design", "frontend-design") in text.splitlines() and not any("frontend-design" in n for n in skills(fresh).values()), "a first install: " + text[:1500])
    return "out in both folders after two updates, and back when asked"


def remove_says_what_an_update_does(r):
    """What `uak skill remove` prints of a kit skill is true: one the mode installs, and one the team had added."""
    d = project(r, "words")
    mode, added = "webapp-testing", "mcp-builder"
    before = skills(d)
    expect(mode in before[BASES[0]] and added not in before[BASES[0]], "the mode has one of the two: %s" % before)
    uak(r, d, "skill", "add", added)
    for name in (mode, added):
        text = uak(r, d, "skill", "remove", name)
        expect(WORDS % (name, REC, name) in text.splitlines() and "still places" not in text, "what is said of %s: %s" % (name, text))
    # The way back it names for the mode's skill: its line out of the record, then an update. The added one stays out.
    (d / REC).write_bytes(b"".join(ln for ln in (d / REC).read_bytes().splitlines(True) if ln.strip() != mode.encode()))
    update(r, d)
    expect(skills(d) == before, "%s is back and %s is not: %s" % (mode, added, skills(d)))
    uak(r, d, "skill", "add", added)
    expect(all(added in names for names in skills(d).values()), "%s is back: %s" % (added, skills(d)))
    return "both ways back work"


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


TESTS = [a_removed_kit_skill_stays_out_on_update, remove_says_what_an_update_does, an_unreadable_record_places_no_kit_skill, no_record_places_every_skill]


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
