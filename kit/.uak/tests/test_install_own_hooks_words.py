#!/usr/bin/env python3
"""UAK-402: what the installer says about hooks it leaves in place and about kit files it does not save. Why (2026-12-15):
the two lines for a project with hooks of its own did not name commit-msg (UAK-247), so its commits kept AI co-author
lines; and an update passed over a kit file changed in its mode or its line endings alone without a word. Real installs of
a copy of the kit into disposable Git repositories; no network."""
import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from test_hack import Runner, expect, resolve_binary
from test_install_light import kit_copy, run_install
from test_skills_windows_clone import repo

WINDOWS = os.name == "nt"
CALL = "'bash .uak/githooks/commit-msg \"$1\"'"
MODE = "in their executable bit alone"
CRLF = "in carriage returns alone (CRLF line endings)"


def installed(r, root, d, *more):
    out = run_install(r, root, d, "--mode", "sprint", "--harness", "claude", *more)
    expect(out.returncode == 0, "the installer: " + out.stdout[-500:] + out.stderr[-500:])
    return out.stdout


def source(r):
    """A copy of the kit whose two files that the cases change have LF, whatever the checkout has, and with a
    command that lost its executable bit there (an install gives one to every file of bin/): that is no change of a project."""
    if not hasattr(r, "own_words_kit"):
        r.own_words_kit = kit_copy(r, "own-words")
        for name in (".uak/docs/CLI.md", ".uak/docs/LOOPS.md"):
            p = r.own_words_kit / "kit" / name
            p.write_bytes(p.read_bytes().replace(b"\r\n", b"\n"))
        (r.own_words_kit / "kit/.uak/bin/pace").chmod(0o644)
    return r.own_words_kit


def line_with(out, text):
    lines = [ln for ln in out.splitlines() if text in ln]
    expect(len(lines) == 1, "one line says %r: %s" % (text, out[-1500:]))
    return lines[0]


def the_call_works(r, d, line):
    """What the line tells the person to call, called as it says from a hook: it refuses an AI co-author, passes a person."""
    hook, msg = d / "called.sh", d / "message.txt"
    hook.write_bytes(("#!/usr/bin/env bash\n%s\n" % re.search(r"'(bash \.uak/githooks/commit-msg [^']*)'", line).group(1)).encode())
    for who, refused in (("Claude <noreply@anthropic.com>", True), ("Ana <ana@example.invalid>", False)):
        msg.write_bytes(("change\n\nCo-Authored-By: %s\n" % who).encode())
        out = subprocess.run([r.bash, hook.name, msg.name], cwd=str(d), env=r.env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, universal_newlines=True, timeout=60)
        expect((out.returncode != 0) == refused, "%s: exit %d: %s" % (who, out.returncode, out.stdout[-400:]))


def own_hooks_line_names_commit_msg(r):
    d = repo(r, "own hooks ñ")
    (d / ".githooks").mkdir()
    mine = b"#!/bin/sh\necho ours\n"
    (d / ".githooks/pre-commit").write_bytes(mine)
    line = line_with(installed(r, source(r), d), ".githooks has your own hooks: kept")
    expect(CALL in line and "from your commit-msg" in line, "commit-msg is named: " + line)
    expect("'bash .uak/githooks/pre-push \"$@\"' from your pre-push" in line, "and pre-push as before: " + line)
    expect((d / ".githooks/pre-commit").read_bytes() == mine, "the project's hook is untouched")
    the_call_works(r, d, line)
    return "named, and it works as written"


def a_hook_manager_line_names_commit_msg(r):
    d = repo(r, "manager")
    (d / ".husky").mkdir()
    r.g(d, "config", "core.hooksPath", ".husky")
    line = line_with(installed(r, source(r), d), "(another hook manager): kept")
    expect(CALL in line and "from its commit-msg" in line, "commit-msg is named: " + line)
    expect("pre-commit: bash .uak/githooks/pre-commit" in line and "'bash .uak/githooks/pre-push \"$@\"' from its pre-push" in line,
           "the others as before: " + line)
    expect(r.g(d, "config", "core.hooksPath").stdout.strip() == ".husky", "the manager keeps its place")
    return "named"


def an_update_says(r, d, text, files):
    """The line, and that nothing else is said or saved of these files."""
    out = installed(r, source(r), d, "--update", "--no-check")
    line = line_with(out, text)
    expect("nothing to save" in line, "it says why there is no copy: " + line)
    before = out.split("  + .uak/ (engine")[0]
    expect(not any(f in before for f in files) and "changed here" not in out, "no path, no patch: " + out[:1500])
    expect(not (d / ".uak/local-patches").exists(), "nothing is saved")
    return line


def a_disk_without_modes(r, d, changed):
    """A disk that never shows the bit (FAT, some mounts), and one that shows it on every file (a Windows disk under WSL): no
    word of modes, and nothing left of the look. A chmod of our own stands in for each: what it is asked in .uak/ does not take."""
    real, stand = shutil.which("chmod"), r.scratch / "no-modes"
    stand.mkdir()
    path = r.env["PATH"]
    for label, does in (("never", ":"), ("always", "'%s' 755 \"$last\"" % real)):
        (stand / "chmod").write_text("#!/bin/sh\nfor last in \"$@\"; do :; done\ncase \"$last\" in '%s'/.uak/*) %s;; *) exec '%s' \"$@\";; esac\n"
                                     % (d, does, real), encoding="utf-8")
        (stand / "chmod").chmod(0o755)
        for p in (d / ".uak").rglob("*"):
            if p.is_file():
                p.chmod(0o644 if label == "never" else 0o755)
        try:
            r.env["PATH"] = str(stand) + os.pathsep + path
            out = installed(r, source(r), d, "--update", "--no-check")
        finally:
            r.env["PATH"] = path
        expect("executable bit" not in out, "a disk that %s shows the bit is not read for it: %s" % (label, out[:800]))
        expect(not [p.name for p in (d / ".uak").iterdir() if "probe" in p.name], "nothing is left of the look")
    installed(r, source(r), d, "--update", "--no-check")   # with the real chmod: the modes are the kit's again
    changed.chmod(0o755)
    line = line_with(installed(r, source(r), d, "--update", "--no-check"), MODE.replace("their", "its"))
    expect(not [p.name for p in (d / ".uak").iterdir() if "probe" in p.name], "nor where modes are kept: " + line)


def a_mode_only_change_is_named(r):
    if WINDOWS:
        return "SKIP Git Bash makes a file's mode up from its name and first line, so no mode is compared there"
    d = repo(r, "modes")
    installed(r, source(r), d)
    more, less = d / ".uak/docs/CLI.md", d / ".uak/bin/uak"
    more.chmod(0o755)
    less.chmod(0o644)
    line = an_update_says(r, d, MODE, ("CLI.md", "bin/uak"))
    expect(line.startswith("  = 2 files "), "how many: " + line)
    expect("(this project or the new kit changed it)" in line, "it does not say that the person did it: " + line)
    expect(not more.stat().st_mode & 0o100 and less.stat().st_mode & 0o100, "the update set both back, as it says")
    more.chmod(0o755)
    expect(an_update_says(r, d, MODE.replace("their", "its"), ("CLI.md",)).startswith("  = 1 file "), "one file, in the singular")
    out = installed(r, source(r), d, "--update", "--no-check")
    expect("executable bit" not in out and "carriage returns" not in out, "nothing changed, nothing said: " + out[:800])
    # A file whose text changed too is a patch, not a mode.
    more.chmod(0o755)
    more.write_bytes(more.read_bytes() + b"ours\n")
    out = installed(r, source(r), d, "--update", "--no-check")
    expect("executable bit" not in out and "      .uak/docs/CLI.md" in out.splitlines(), "an edited file is listed as one: " + out[:1500])
    a_disk_without_modes(r, d, more)
    # With no manifest and no tag the update cannot tell and saves the folders whole: it does not say "nothing to save" too.
    more.chmod(0o755)
    (d / ".uak/MANIFEST").unlink()
    out = installed(r, source(r), d, "--update", "--no-check")
    expect("saved them whole" in out and "nothing to save" not in out, "one of the two, not both: " + out[:1200])
    return "2 files, 1 file, none"


def a_crlf_only_change_is_named(r):
    d = repo(r, "crlf")
    names = (".uak/docs/CLI.md", ".uak/docs/LOOPS.md")
    installed(r, source(r), d)
    # The first is the file that was installed, the second the new kit's (the kit changed it since), both with CRLF.
    newer = source(r) / "kit" / names[1]
    newer.write_bytes(newer.read_bytes() + b"a line of the new kit\n")
    for name, text in zip(names, ((d / names[0]).read_bytes(), newer.read_bytes())):
        (d / name).write_bytes(text.replace(b"\n", b"\r\n"))
    if not WINDOWS:   # both at once: said once, as line endings
        (d / names[0]).chmod(0o755)
    out = installed(r, source(r), d, "--update", "--no-check")
    line = line_with(out, CRLF)
    expect(line.startswith("  = 2 files ") and "nothing to save" in line, "how many, and why there is no copy: " + line)
    expect("executable bit" not in out and "changed here" not in out and "CLI.md" not in out and "LOOPS.md" not in out, "said once, with no path: " + out[:1500])
    expect(not (d / ".uak/local-patches").exists(), "nothing is saved")
    expect(b"\r" not in (d / names[0]).read_bytes(), "the update wrote the kit's own, as it says")
    out = installed(r, source(r), d, "--update", "--no-check")
    expect("carriage returns" not in out and "executable bit" not in out, "nothing changed, nothing said: " + out[:800])
    # A kit checked out with CRLF against a project's file with its new text in LF: the carriage returns are the kit's, not the project's.
    text = newer.read_bytes() + b"another line of the new kit\n"
    newer.write_bytes(text.replace(b"\n", b"\r\n"))
    (d / names[1]).write_bytes(text)
    out = installed(r, source(r), d, "--update", "--no-check")
    expect("carriage returns" not in out and "changed here" not in out, "the kit's own line endings are no change of the project: " + out[:1200])
    # The header, which --help prints, says how an update can end.
    said = subprocess.run([r.bash, str(source(r) / "install.sh"), "--help"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=r.env,
                          stdin=subprocess.DEVNULL, timeout=60).stdout.decode("utf-8").replace("\r\n", "\n")
    flat = " ".join(said.replace("#", " ").split())
    expect("exit 1 when it cannot save an edited kit file" in flat, "--help says the exit code: " + said)
    expect(said.startswith("# UPIIXIA Agentic Kit installer.") and "--mcp adds the server back." in said and "uak-region" not in said
           and all(ln.startswith("#") for ln in said.splitlines()), "--help prints the header, whole, and nothing else: " + said)
    # That header is in a marked region, and the text that prints it is no marker: tasks can claim regions of install.sh.
    out = subprocess.run([sys.executable, str(r.package / ".uak/bin/lib/regions.py"), "list", str(r.package.parent / "install.sh")],
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, timeout=60)
    names = [ln.split("\t")[0] for ln in out.stdout.decode("utf-8").splitlines()]
    expect(out.returncode == 0, "the regions of install.sh can be read: " + "; ".join(names))
    want = ["block:usage", "block:help-flag", "same_text", "local_patches", "block:githooks-kept", "block:hook-manager-words", "block:adopt"]
    expect(all(names.count(n) == 1 for n in want), "each region is there: %s" % names)
    return "2 files, none"


TESTS = [own_hooks_line_names_commit_msg, a_hook_manager_line_names_commit_msg, a_mode_only_change_is_named, a_crlf_only_change_is_named]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    if not (args.package.resolve().parent / "install.sh").is_file():
        print("INSTALL_OWN_HOOKS_WORDS_RESULT SKIP (installer tests run from the kit source checkout)")
        return 0
    fails = 0
    with tempfile.TemporaryDirectory(prefix="uak-own-words-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        for test in TESTS:
            if args.case and test.__name__ not in args.case:
                continue
            started = time.monotonic()
            try:
                note = test(runner)
                print("%s %s (%s, %.2fs)" % ("SKIP" if note.startswith("SKIP") else "PASS", test.__name__, note, time.monotonic() - started))
            except Exception as exc:  # noqa: BLE001
                fails += 1
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:2500]))
    print("INSTALL_OWN_HOOKS_WORDS_RESULT %s failed=%d" % ("PASS" if not fails else "FAIL", fails))
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
