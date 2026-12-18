#!/usr/bin/env python3
"""UAK-259: an update names the kit files a project changed before it replaces them. Why (the iPhone project, v6.9.0): a team
patched .uak/bin/lib/tests.sh so the kit recognised Swift tests; `install.sh --update` removes .uak/bin, docs, modes, templates,
settings and stacks and copies them again, and the patch went without a word. Now each file of those folders is compared with the
version the project installed (.uak/MANIFEST, or the tag of its version in the kit clone), a changed one is named before anything
is removed, saved whole and as a patch, and the update prints the command that applies it again. Real install.sh, real Git."""
import argparse
import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from test_hack import Runner, expect, resolve_binary
from test_install_light import kit_copy, repo, run_install

PATCHED = ".uak/bin/lib/tests.sh"
DAY = re.compile(r"\d{4}-\d{2}-\d{2}")
PARTS = ("bin", "docs", "modes", "templates", "settings", "stacks")   # the folders an update replaces


def update(r, root, d, *extra):
    out = run_install(r, root, d, "--mode", "sprint", "--update", *extra)
    expect(out.returncode == 0, "update failed: " + out.stdout[-500:] + out.stderr[-500:])
    return out.stdout


def fresh(r, name, source=None):
    """A project installed by a copy of the current kit (it writes .uak/MANIFEST) and the copy it came from."""
    root = source or kit_copy(r, name)
    d = repo(r, name)
    out = run_install(r, root, d, "--mode", "sprint")
    expect(out.returncode == 0, "install failed: " + out.stdout[-500:] + out.stderr[-500:])
    return root, d


def edit(d, rel=PATCHED, text="\n# local patch of this project (uak-259 marker)\n"):
    p = d / rel
    p.write_bytes(p.read_bytes() + text.encode())


def shown(out, text):
    return [i for i, line in enumerate(out.splitlines()) if text in line]


def paste(r, out, start, cwd):
    """The command a line of the update prints after `start`, run as pasted."""
    line = [ln for ln in out.splitlines() if start in ln]
    expect(len(line) == 1, "one line says '%s': %s" % (start, out[:1500]))
    cmd = line[0].split(start, 1)[1].strip()
    return subprocess.run([r.bash, "-c", cmd], cwd=cwd, capture_output=True, text=True, errors="replace", env=r.env,
                          timeout=120, stdin=subprocess.DEVNULL), cmd


def an_update_names_a_patched_kit_file(r):
    root, d = fresh(r, "names")
    edit(d)
    edit(d, ".uak/PROJECT.md", "\n# ours\n")                 # project data: never the kit's
    crlf = d / ".uak/docs/CLI.md"                              # the kit's own file with Windows line endings
    crlf.write_bytes(crlf.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
    new = root / "kit/.uak/docs/CLI.md"                       # the kit moved on since this project was installed
    new.write_bytes(new.read_bytes() + b"\nA new line of the next version.\n")
    out = update(r, root, d)
    hit = shown(out, "      " + PATCHED)
    expect(len(hit) == 1, "the patched file is named once: " + out[:1500])
    expect(len(shown(out, "were changed here")) + len(shown(out, "was changed here")) == 1, "the list is printed once: " + out[:1500])
    expect(".uak/docs/CLI.md" not in out, "a CRLF copy of an unedited file is not a patch: " + out[:1500])
    expect("PROJECT.md" not in out.split("+ .uak/")[0], "project data is not a patch: " + out[:1500])
    expect(hit[0] < shown(out, "+ .uak/ (engine")[0], "named before the folders are replaced")
    expect("replaces .uak/bin" in out and "saved whole" in out, "says what happens to it: " + out[:1500])
    expect(b"uak-259 marker" not in (d / PATCHED).read_bytes(), "the kit's version took its place")
    return "named once, before the replace"


def the_patch_is_saved_before_the_replace(r):
    root = kit_copy(r, "saved")           # a Git clone of the kit: the shipped files can be read from it
    for args in (("init", "-q", "-b", "main"), ("config", "user.name", "Ana"), ("config", "user.email", "ana@example.invalid"),
                 ("add", "-A"), ("commit", "-q", "-m", "kit")):
        r.g(root, *args)
    root, d = fresh(r, "saved", root)
    mine = (d / PATCHED).read_bytes() + b"\n# local patch of this project (uak-259 marker)\n"
    (d / PATCHED).write_bytes(mine)
    out = update(r, root, d)
    expect((d / ".uak/local-patches").is_dir(), "the changed file is saved under .uak/local-patches: " + out[:600])
    sub = [p for p in (d / ".uak/local-patches").iterdir()]
    version = (root / "kit/.uak/VERSION").read_text(encoding="utf-8").strip()
    expect(len(sub) == 2 and all(p.name.startswith(version + "-") for p in sub), "a folder and a patch named <version>-<date>: %s" % sub)
    expect(any(DAY.search(p.name) for p in sub), "with the date")
    copy = [p for p in sub if p.is_dir()][0] / "bin/lib/tests.sh"
    expect(copy.read_bytes() == mine, "the whole file, as the project had it")
    res, cmd = paste(r, out, "To apply them to the new files: ", d)
    expect(res.returncode == 0, "the printed command works as pasted: %s %s %s" % (cmd, res.stdout, res.stderr))
    expect(b"uak-259 marker" in (d / PATCHED).read_bytes(), "and puts the change back on the new file")
    res2, cmd2 = paste(r, out, "compare by hand: ", d)
    expect(res2.returncode in (0, 1) and "fatal" not in res2.stderr and "error" not in res2.stderr, "the compare command runs: %s %s" % (cmd2, res2.stderr))
    # a folder with a space (and a quote, off Windows) in its name: the commands are one word per path
    root2, d2 = fresh(r, "saved-odd", root)
    odd = r.scratch / ("odd dir" if os.name == "nt" else "odd 'dir")   # Git Bash on Windows cannot open a folder with a quote in its name
    shutil.move(str(d2), str(odd))
    edit(odd)
    out2 = update(r, root, odd)
    res3, cmd3 = paste(r, out2, "To apply them to the new files: ", r.scratch)
    expect(res3.returncode == 0, "odd folder name: %s %s" % (cmd3, res3.stderr))
    # a kit that is not a clone has no shipped file to diff against: the whole file is saved and the compare command is printed
    root4, d4 = fresh(r, "saved-noclone")
    edit(d4)
    out4 = update(r, root4, d4)
    expect(not list((d4 / ".uak/local-patches").glob("*.patch")) and "patch against" not in out4 and "To apply them" not in out4,
           "no patch is claimed when none could be made: " + out4[:1200])
    res4, cmd4 = paste(r, out4, "To compare one with the new file: ", r.scratch)
    expect(res4.returncode == 1 and "uak-259 marker" in res4.stdout, "the compare command shows the change: %s %s" % (cmd4, res4.stderr))
    return "saved whole and as a patch; the commands run"


def an_install_without_manifest_says_it_cannot_tell(r):
    root, d = fresh(r, "nomanifest")
    expect((d / ".uak/MANIFEST").is_file(), "the install writes .uak/MANIFEST")
    (d / ".uak/MANIFEST").unlink()
    edit(d)
    out = update(r, root, d)
    line = [ln for ln in out.splitlines() if "Could not check" in ln]
    expect(len(line) == 1 and "no .uak/MANIFEST" in line[0], "one line says it cannot tell: " + out[:800])
    expect("A Git clone of the kit that has the tag v" in out, "and what would name each file when the kit is no clone: " + out[:800])
    expect("changed here" not in out and len(saved_dirs(d)) == 1, "claims nothing about files, and saves the folders whole")
    expect((d / ".uak/MANIFEST").is_file(), "the update writes the manifest for the next one")
    # the kit clone has the tag of the project's version: the shipped files are known without a manifest
    git_root, d2 = fresh(r, "nomanifest-tag")
    expect((d2 / ".uak/MANIFEST").is_file(), "the install writes .uak/MANIFEST")
    (d2 / ".uak/MANIFEST").unlink()
    edit(d2)
    for args in (("init", "-q", "-b", "main"), ("config", "user.name", "Ana"), ("config", "user.email", "ana@example.invalid"),
                 ("add", "-A"), ("commit", "-q", "-m", "kit"),
                 ("tag", "v" + (root / "kit/.uak/VERSION").read_text(encoding="utf-8").strip())):
        r.g(git_root, *args)
    # the clone without that tag: the line says how to get it, and the command works
    d2b = repo(r, "nomanifest-notag")
    run_install(r, git_root, d2b, "--mode", "sprint")
    (d2b / ".uak/MANIFEST").unlink()
    (d2b / ".uak/VERSION").write_text("0.0.1\n", encoding="utf-8")
    out2b = update(r, git_root, d2b)
    line2 = [ln for ln in out2b.splitlines() if "Could not check" in ln]
    expect(len(line2) == 1 and "v0.0.1" in line2[0] and "fetch --tags" in out2b, "the fetch command is given: " + out2b[:800])
    res, cmd = paste(r, out2b, "To fetch the tags: ", r.scratch)
    expect(res.returncode == 0, "the fetch command works as pasted (a clone with no remote: Git says so): %s %s" % (cmd, res.stderr))
    out2 = update(r, git_root, d2)
    expect("Could not check" not in out2 and len(shown(out2, "      " + PATCHED)) == 1, "the tag tells: " + out2[:1000])
    # no VERSION: also one honest line
    root3, d3 = fresh(r, "noversion")
    expect((d3 / ".uak/MANIFEST").is_file(), "the install writes .uak/MANIFEST")
    (d3 / ".uak/MANIFEST").unlink()
    (d3 / ".uak/VERSION").unlink()
    out3 = update(r, root3, d3)
    expect("Could not check" in out3 and "VERSION is missing" in out3, "no VERSION: " + out3[:800])
    return "says it cannot tell, and says nothing false"


def a_removed_part_or_missing_file_is_not_a_patch(r):
    root, d = fresh(r, "gone")
    (d / ".uak/bin/lib/tests.sh").unlink()
    shutil.rmtree(d / ".uak/stacks")
    out = update(r, root, d)
    expect("changed here" not in out, "a missing file is not a patch: " + out[:800])
    return "quiet"


def when_git_cannot_hash_the_files_nothing_false_is_said(r):
    """Windows' git.exe once read the file list as text it could not open (CI of UAK-259): every file looked changed."""
    if os.name == "nt":
        return "SKIP a git shim in PATH is not found by Git Bash on the CI runner; the cygpath branch is what Windows runs"
    root = kit_copy(r, "nohash")
    shim = r.scratch / "shim"
    shim.mkdir()
    (shim / "git").write_text('#!/bin/sh\ncase " $* " in *" --stdin-paths "*) exit 1;; esac\nexec "%s" "$@"\n' % r.git.replace("\\", "/"), encoding="utf-8", newline="\n")
    (shim / "git").chmod(0o755)
    env = {"PATH": str(shim) + os.pathsep + r.env.get("PATH", os.environ.get("PATH", ""))}
    d = repo(r, "nohash")
    out = run_install(r, root, d, "--mode", "sprint", env=env)
    expect(out.returncode == 0, "install still works: " + out.stdout[-400:] + out.stderr[-400:])
    expect(not (d / ".uak/MANIFEST").exists(), "no manifest rather than a wrong one")
    edit(d)
    out2 = run_install(r, root, d, "--mode", "sprint", "--update", env=env)
    expect(out2.returncode == 0 and "changed here" not in out2.stdout and "Could not check" in out2.stdout,
           "says it could not check and names no file: " + out2.stdout[:1000])
    return "no false claim"


def earlier_versions_are_never_a_patch(r):
    here = r.package.parent
    tags = [t for t in ("v6.9.0", "v6.13.0")
            if subprocess.run([r.git, "-C", str(here), "rev-parse", "-q", "--verify", "refs/tags/" + t], capture_output=True).returncode == 0]
    if len(tags) < 2:
        return "SKIP this checkout has no tags (a shallow clone): runs on full clones (the ci job of Linux and macOS)"
    hits = []
    for tag in tags:
        src = r.scratch / ("src-" + tag)
        src.mkdir()
        tar = subprocess.run([r.git, "-C", str(here), "archive", tag], capture_output=True, check=True).stdout
        subprocess.run(["tar", "-x", "-C", str(src)], input=tar, check=True)
        # as shipped (LF), then as a Windows clone checks every file out (CRLF)
        for crlf in (False, True):
            d = repo(r, "old-%s-%s" % (tag, crlf))
            out = run_install(r, src, d, "--mode", "sprint")
            expect(out.returncode == 0, "install of %s failed: %s" % (tag, out.stdout[-400:] + out.stderr[-400:]))
            (d / ".uak/MANIFEST").unlink(missing_ok=True)       # a project of that time had none: the clone's tag tells
            if crlf:
                for p in (d / ".uak").rglob("*"):
                    if p.is_file():
                        data = p.read_bytes()
                        if b"\0" not in data:
                            p.write_bytes(data.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
            # the current installer, run from this clone (it has the tags)
            out = run_install(r, here, d, "--mode", "sprint", "--update")
            expect(out.returncode == 0, "update of %s: %s" % (tag, out.stdout[-400:] + out.stderr[-400:]))
            expect("changed here" not in out.stdout and "Could not check" not in out.stdout,
                   "an unedited %s (crlf=%s) is not a patch: %s" % (tag, crlf, out.stdout[:1200]))
            expect(not (d / ".uak/local-patches").exists(), "nothing saved")
        hits.append(tag)
    return "unedited " + ", ".join(hits)


def commit_kit(r, root, message="kit", tag=None):
    """Make the kit copy a Git clone (first call) and commit it: the shipped files can then be read from it."""
    if not (root / ".git").exists():
        for args in (("init", "-q", "-b", "main"), ("config", "user.name", "Ana"), ("config", "user.email", "ana@example.invalid")):
            r.g(root, *args)
    r.g(root, "add", "-A")
    r.g(root, "commit", "-q", "-m", message)
    if tag:
        r.g(root, "tag", tag)
    return root


def saved_dirs(d):
    lp = d / ".uak/local-patches"
    return sorted(p for p in lp.iterdir() if p.is_dir()) if lp.is_dir() else []


def the_printed_commands_work_as_pasted_per_kind(r):
    """The apply command when the next kit deleted one patched file and renamed another (git apply is all or nothing without
    --reject), the compare command for a kit file, and the put-back command for a file the team added, listed first."""
    root = commit_kit(r, kit_copy(r, "kinds"))
    root, d = fresh(r, "kinds", root)
    edit(d)
    edit(d, ".uak/docs/COSTS.md")                          # the next kit deletes it
    edit(d, ".uak/docs/GRAPH.md")                          # the next kit renames it
    (d / ".uak/bin/aaa-ours.sh").write_text("echo ours\n", encoding="utf-8")   # the team's own file, first in the list
    (root / "kit/.uak/docs/COSTS.md").unlink()
    (root / "kit/.uak/docs/GRAPH.md").rename(root / "kit/.uak/docs/GRAPH-2.md")
    commit_kit(r, root, "next kit")
    mine = (d / PATCHED).read_bytes()          # with CRLF on Windows, where the runner checks the kit out with CRLF
    out = update(r, root, d)
    expect(len(shown(out, "      .uak/docs/COSTS.md  (the new kit has no such file)")) == 1, "said: " + out[:1500])
    copy = [p for p in saved_dirs(d)][0] / "bin/lib/tests.sh"
    expect(copy.read_bytes() == mine, "the saved copy is the team's file byte for byte (CRLF kept)")
    res, cmd = paste(r, out, "To apply them to the new files: ", r.scratch)
    expect(b"uak-259 marker" in (d / PATCHED).read_bytes(), "the change that can apply is applied: %s %s" % (cmd, res.stderr))
    expect("docs/COSTS.md" in res.stderr and "docs/GRAPH.md" in res.stderr, "and the two it cannot are named: " + res.stderr)
    res2, cmd2 = paste(r, out, "compare by hand: ", r.scratch)
    # Git for Windows may warn that the saved copy has CRLF (the project's .gitattributes says eol=lf): a warning, not a failure
    errors = [ln for ln in res2.stderr.splitlines() if ln.startswith(("fatal", "error")) or "Could not access" in ln]
    expect(res2.returncode in (0, 1) and not errors and "tests.sh" in cmd2, "the compare command works: %s %s" % (cmd2, res2.stderr))
    res3, cmd3 = paste(r, out, "To put back one the new kit does not have: ", r.scratch)
    expect(res3.returncode == 0 and (d / ".uak/bin/aaa-ours.sh").read_text(encoding="utf-8") == "echo ours\n",
           "the put-back command works for the added file: %s %s" % (cmd3, res3.stderr))
    return "apply --reject applies one, names two; compare and put-back run"


TESTS = [an_update_names_a_patched_kit_file, the_patch_is_saved_before_the_replace, an_install_without_manifest_says_it_cannot_tell,
         a_removed_part_or_missing_file_is_not_a_patch, when_git_cannot_hash_the_files_nothing_false_is_said, earlier_versions_are_never_a_patch,
         the_printed_commands_work_as_pasted_per_kind]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    fails = skipped = 0
    with tempfile.TemporaryDirectory(prefix="uak-local-patches-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        for test in TESTS:
            if args.case and test.__name__ not in args.case:
                continue
            started = time.monotonic()
            try:
                note = test(runner)
                skip = note.startswith("SKIP")
                skipped += skip
                print("%s %s (%s, %.2fs)" % ("SKIP" if skip else "PASS", test.__name__, note, time.monotonic() - started))
            except Exception as exc:  # noqa: BLE001
                fails += 1
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:2500]))
    print("UPDATE_LOCAL_PATCHES_RESULT %s failed=%d skipped=%d" % ("PASS" if not fails else "FAIL", fails, skipped))
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
