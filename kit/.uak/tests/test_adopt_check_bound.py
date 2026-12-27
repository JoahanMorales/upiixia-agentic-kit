#!/usr/bin/env python3
"""UAK-335, UAK-478: the project's own check that `install.sh --adopt` runs is bounded, and a cut check is never said to pass.
The case was in test_adopt_takes_over_nothing.py; its fixtures and helpers are still there, imported and not copied.
  the_own_check_is_bounded_and_said          --check-timeout (4 s; on Windows 8 s, then 20 s, see below) ends a hung test whose
                                             `npm test` runs `sh x.sh`: a loop behind a double fork (reparented: no walk by parent
                                             finds it) that writes a mark every second and a child that ignores TERM: 3 s after the
                                             installer returned the mark has not grown and no process of the check's own process
                                             group is left; the output and ADOPTION.md say UNVERIFIED, never passed, and "stopped
                                             with its process group"; the test saw CI=1, LC_ALL, no LC_ name outside the standard
                                             ones and no variable of the caller's beyond the reduced environment, and the sentence
                                             says it still ran as you, in your home; that run stopped after the four files, the
                                             fix committed (a test that passes and leaves a loop behind), the resumed run writes
                                             them again (passes), ends the loop and says so, and keeps an OWNERS.md the team wrote
                                             over the stopped run's; --no-check (not on Windows, for time) runs nothing and says
                                             UNVERIFIED;
                                             a .codex that is a file and a .claude that is a link get a sentence that says the guard
                                             is NOT active there; with the team's core.hooksPath, the sentence names that folder
                                             and says the kit's hooks are not installed there (a name the reader hid: not shown,
                                             and the sentence is not circular)
                                             On Windows npm itself may need more than the 8 s bound to start. When the 8 s
                                             adoption cut its check and the project's test had not begun, one more run in a fresh
                                             project is cut at 20 s, every expectation is checked on that run, and the PASS line
                                             says so. The first try is still held to its own cut: the UNVERIFIED sentence and
                                             report, its time, and no test that begins after it. A test that has not begun at 20 s
                                             fails the case
The switches to try the two bounds on any system (CI uses neither): --bounds 4,12 gives the bounds; --start-delay S (not on
Windows: npm uses cmd there) makes the project's test begin S seconds after npm: 6 is a slow start, 100 a test that never starts.
Run: python3 kit/.uak/tests/test_adopt_check_bound.py [--case NAME] [--package KIT] [--bounds S,S] [--start-delay S]"""
import argparse
import json
import os
import re
import shutil
import tempfile
import time
from pathlib import Path

from test_adopt_takes_over_nothing import (STATE, copy_project, end_planted, expect, git, group_gone, hang_script, install, link,
                                           loop_project, mark_still, shas_true, write)

# The bound must cut the test, not npm: 8 s is enough on most Windows runs (20 s only ran the loop longer), 20 s on a slow one.
BOUNDS = (8, 20) if os.name == "nt" else (4,)
START_DELAY = 0


def reduced_env(out, say):
    seen = {}
    for line in (Path(out) / "env.txt").read_text(encoding="utf-8", errors="replace").splitlines():
        k, eq, v = line.partition("=")
        if eq and re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", k):
            seen[k] = v
    expect("ADOPT_CANARY" not in seen and seen.get("CI") == "1" and "LC_ALL" in seen and "LC_CANARY" not in seen,
           "the test's environment is not the reduced one: %s" % sorted(seen)[:40])
    line = [l for l in say.splitlines() if "your project's test ran with a reduced environment" in l]
    expect(line and "LC_CANARY" not in line[0] and re.search(r"ran as you, in your home", line[0]),
           "the reduced environment is not said, or the sentence does not say the test ran as you, in your home: %r" % line)


def the_own_check_is_bounded_and_said(pkg, tmp):
    base = Path(tmp) / "bounded"
    if not shutil.which("npm") or not shutil.which("sh"):
        return "not run here (no npm or no sh)"
    outs = [base / ("%d s" % bound) / "out" for bound in BOUNDS]
    try:
        return bounded_and_said(pkg, outs)
    finally:   # never leave the test's own processes behind, red or green
        for out in outs:
            end_planted(out)


def cut_run(pkg, base, out, bound):
    """One adoption of a fresh project whose test never ends, cut at BOUND seconds. What must hold whether npm had started
    the project's test or not is checked here, so a first try that was too short is held to it as well."""
    out.mkdir(parents=True)
    files = {".codex": "a file where the kit makes a folder\n", "team-hooks/pre-commit": "#!/bin/sh\nexit 0\n"}
    if START_DELAY:
        files["package.json"] = json.dumps({"name": "p", "scripts": {"test": "sleep %d && sh x.sh" % START_DELAY}}) + "\n"
    root = loop_project(base, "proj", out, files)
    git(root, "config", "core.hooksPath", "team-hooks")
    skipped = copy_project(root, base / "no check")
    detail = []
    outside = base / "outside"
    outside.mkdir()
    linked = link(outside, root / ".claude")
    if not linked:
        detail.append("no symbolic links: the .claude link was not tried")
    began = time.time()
    r = install(pkg, "--adopt", "--no-mcp", "--check-timeout", str(bound), str(root),
                env={"ADOPT_CANARY": "must-not-reach-the-test", "LC_CANARY": "must-not-reach-the-test",
                     "UAK_ADOPT_FAIL_AT": "write"}, timeout=180)
    took = time.time() - began
    expect(r.returncode == 1 and "UAK_ADOPT_FAIL_AT=write" in r.stderr, "rc %d: %s %s" % (r.returncode, r.stdout[-1500:], r.stderr[-1500:]))
    say = r.stdout
    expect(re.search(r"did not end within %d s \(--check-timeout\): it was stopped with its process group.*UNVERIFIED, not passed" % bound, say),
           "no UNVERIFIED sentence that says the check was stopped with its process group:\n" + say[-2000:])
    expect("every process it started" not in say, "the sentence claims every process the test started was stopped")
    report = (root / ".uak/ADOPTION.md").read_text(encoding="utf-8")
    expect("- The project's own check: UNVERIFIED: its test command did not end within %d s" % bound in report and "passes" not in report,
           "ADOPTION.md does not say UNVERIFIED:\n" + report[:1500])
    expect(took < 120, "a %d s bound took %d s" % (bound, took))
    return root, skipped, outside, linked, detail, r, took


def bounded_and_said(pkg, outs):
    slow = []   # (bound, folder, what is said) of a first try whose bound ended before the project's test had begun
    for bound, out in zip(BOUNDS, outs):
        root, skipped, outside, linked, detail, r, took = cut_run(pkg, out.parent, out, bound)
        say = r.stdout
        if (out / "marker").is_file() or bound == BOUNDS[-1]:
            break
        expect("still running after KILL" not in say, "the %d s bound left a process of the check running:\n%s" % (bound, say[-2000:]))
        # x.sh writes its pid first and its loop writes the marker last: with a pid the test had begun, and it is said so.
        slow.append((bound, out, "slow start: the %d s bound cut %s; checked at %d s" % (
            bound, "the test before its loop began" if (out / "pid").exists() else "npm before the test began", BOUNDS[-1])))
    expect((out / "marker").is_file(), "the project's test did not start within %s s: %s"
           % (", nor within ".join("%d" % b for b in BOUNDS), (r.stderr + say)[-1500:]))
    mark_still(out / "marker")
    detail.append("the loop ran %d s before the cut" % len((out / "marker").read_text(encoding="utf-8").splitlines()))
    detail.append(group_gone(out))
    expect(not end_planted(out), "a process of the project's test was still alive after the bound")
    reduced_env(out, say)
    expect(re.search(r"\.codex is a file, not a folder: nothing of the kit's was written under it.*guard of the kit is NOT active in Codex", say),
           "no sentence for the .codex file:\n" + say[-2000:])
    if linked:
        expect(re.search(r"\.claude is a link, not a folder: nothing of the kit's was written under it.*guard of the kit is NOT active in Claude Code", say),
               "no sentence for the .claude link")
        expect(not os.listdir(str(outside)), "something was written through the .claude link")
    hooks = [l for l in say.splitlines() if "git hooks of its own" in l]
    expect(hooks and "team-hooks" in hooks[0] and "NOT installed in team-hooks" in hooks[0] and "git hooks folder" not in hooks[0],
           "the hooks sentence does not name the team's hooks folder: %r" % hooks)
    # The fix is committed: a test that passes and leaves a loop behind (a server it did not stop). The resumed run writes
    # the four files again from its own check (no UNVERIFIED is left) and ends the loop. An OWNERS.md the team wrote over
    # the stopped run's is not adoption's any more (its bytes are not the ones placed): kept, and said.
    for f in ("pid", "pgid", "env.txt"):
        if (out / f).exists():
            (out / f).unlink()
    # It also writes into a file the stopped run placed: that file is not the kit's any more (its bytes are not those).
    write(root, "x.sh", hang_script(out, "marker2", hang=False, also="echo '# the test wrote here' >> .uak/AGENTS.kit.md"))
    git(root, "add", "x.sh")
    git(root, "commit", "-q", "-m", "a test that ends")
    write(root, ".uak/OWNERS.md", "the team's own owners\n")
    edited = (root / ".uak/adopt/proposed.patch").read_bytes() + b"# a note of the team's\n"
    (root / ".uak/adopt/proposed.patch").write_bytes(edited)
    r = install(pkg, "--adopt", "--no-mcp", "--check-timeout", "120", str(root), timeout=240)
    expect(r.returncode == 0, "the resumed run: rc %d: %s %s" % (r.returncode, r.stdout[-1500:], r.stderr[-1500:]))
    expect((root / ".uak/OWNERS.md").read_text(encoding="utf-8") == "the team's own owners\n"
           and ".uak/OWNERS.md is there and this adoption did not place it: kept" in r.stdout,
           "a file adoption did not place was written over, or not said:\n" + r.stdout[-1500:])
    expect((root / ".uak/adopt/proposed.patch").read_bytes() == edited
           and ".uak/adopt/proposed.patch is there and this adoption did not place it (or it was changed since): kept" in r.stdout,
           "a proposed.patch the team changed was written over, or not said")
    report = (root / ".uak/ADOPTION.md").read_text(encoding="utf-8")
    expect("it passes on HEAD" in report and "UNVERIFIED" not in report, "the resumed run kept the stopped run's report:\n" + report[:1500])
    shas_true(root)
    expect(".uak/AGENTS.kit.md" not in (root / ".uak/installed-files.txt").read_text(encoding="utf-8").splitlines(),
           "a file the project's test changed during the check is still listed as the kit's")
    expect((out / "marker2").is_file(), "the fixed test did not run")
    mark_still(out / "marker2")
    group_gone(out)
    for first, folder, note in slow:   # by now the first try's npm, left alive, would have begun the test
        expect(not (folder / "marker").exists(), "a process of the check cut at %d s was still alive: it began the project's test after the cut" % first)
        detail.insert(0, note)
    expect(re.search(r"left .*running after it ended.*ended with its process group", r.stdout),
           "no sentence says what the test left running was ended:\n" + r.stdout[-1500:])
    if os.name == "nt":
        return "cut at %d s in %d s, the loop ended, UNVERIFIED said, rewritten after the fix, its leftover ended (--no-check is not run on Windows, for time)%s" % (
            bound, took, ("; " + "; ".join(detail)) if detail else "")
    for f in ("pid", "pgid", "env.txt"):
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
    expect(hooks and "core.hooksPath is set" in hooks[0] and "UAK_HIDDEN" not in hooks[0] and "team" not in hooks[0]
           and "set to the folder core.hooksPath names" not in hooks[0],
           "a hooks path the reader hid is shown, or the sentence is circular: %r" % hooks)
    return "cut at %d s in %d s, the loop ended, UNVERIFIED said, rewritten after the fix, its leftover ended; --no-check said%s" % (
        bound, took, ("; " + "; ".join(detail)) if detail else "")


TESTS = [the_own_check_is_bounded_and_said]


def main():
    global BOUNDS, START_DELAY
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case")
    parser.add_argument("--bounds", type=lambda v: tuple(int(s) for s in v.split(",")), default=BOUNDS)
    parser.add_argument("--start-delay", type=int, default=0)
    args = parser.parse_args()
    BOUNDS, START_DELAY = args.bounds, args.start_delay
    ok_all = True
    with tempfile.TemporaryDirectory(prefix="uak-adopt-bound-") as tmp:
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
    print("ADOPT_CHECK_BOUND_RESULT " + ("PASS" if ok_all else "FAIL"))
    return 0 if ok_all else 1


if __name__ == "__main__":
    raise SystemExit(main())
