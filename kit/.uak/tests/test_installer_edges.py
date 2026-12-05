#!/usr/bin/env python3
"""UAK-298: the installer's edges around a project's .claude/settings.json (the reviews of UAK-246, 2026-12-03 found five).
After, each one is said in a line a person can trust:
  a link        the line names the file really edited (a path the person can paste: one word whatever its name) and says when
                it is outside the project (a file several repositories share);
  a hard link   the file is edited and the line says the other names keep the old content (the edit replaces the file);
  a FIFO, a device, a folder, as the file or as a link's target: left untouched with the reason, NEVER read (cmp or grep on a pipe
                waits for a writer for ever); the install ends at once;
  a link loop   says it loops (not "does not exist");
  a folder this user cannot write: said, naming the folder, and nothing is half written; a file of mode 000 is "cannot be read
                or written", not "read-only".
Every case that can hang runs the installer as a child of its own with a time bound; on a timeout only that child (by its PID)
is killed, and the pipe is opened once for writing so the process the child left waiting on it ends too. A case Git Bash cannot
build (a FIFO, a link, a mode, a hard link) prints SKIP with the reason, counted on the RESULT line, never PASS.
Real install.sh and real Git, HOME and the scratch folder are the runner's, never the network."""
import argparse
import json
import os
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from test_hack import Runner, expect, resolve_binary
from test_skills_windows_clone import repo

SETTINGS = ".claude/settings.json"
TEAM = '{\n  "model": "x"\n}\n'
BOUND = 10 if sys.platform.startswith("linux") else 45   # seconds an install may take with a pipe in its way (CI's other systems are slower)
HOSTILE = "a b $(touch PWN) `touch PWN2` 'q' é"           # a name with everything a pasted line must survive


class Skip(Exception):
    """The case cannot run on this machine: printed as SKIP and counted on the result line, never as PASS."""


def run_install(r, d, *args, bound=240):
    """(exit code, stdout, stderr, seconds); a hang is a failure: the child is killed by its PID, and a pipe it waited on is freed."""
    out_path, err_path = r.scratch / "install.out", r.scratch / "install.err"
    env = r.env.copy()
    env["UAK_EXTERNAL_SKILLS"] = "off"
    started = time.monotonic()
    with open(str(out_path), "wb") as fo, open(str(err_path), "wb") as fe:
        child = subprocess.Popen([r.bash, str(r.package.parent / "install.sh"), "--mode", "sprint", "--stack", "none", "--no-mcp", *args, str(d)],
                                 stdout=fo, stderr=fe, stdin=subprocess.DEVNULL, env=env)
        try:
            code = child.wait(timeout=bound)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait()
            free_pipes(d)
            raise AssertionError("the installer was still running after %d s (it waits on a pipe?): killed by its PID" % bound)
    return (code, out_path.read_text(encoding="utf-8", errors="replace"), err_path.read_text(encoding="utf-8", errors="replace"),
            time.monotonic() - started)


def free_pipes(root):
    """A process the killed child left waiting to open a pipe ends when a writer appears: open each FIFO of the project once."""
    for p in Path(str(root)).rglob("*"):
        try:
            if stat.S_ISFIFO(os.lstat(str(p)).st_mode):
                os.close(os.open(str(p), os.O_WRONLY | os.O_NONBLOCK))
        except OSError:
            pass


def installed(r, d, *args, bound=240):
    code, out, err, took = run_install(r, d, *args, bound=bound)
    expect(code == 0, "the install failed (%s): %s%s" % (code, out[-700:], err[-700:]))
    return out, took


def lines_naming(out, word):
    return [ln for ln in out.splitlines() if word in ln]


def forward(text):
    return text.replace("\\", "/")


def tail_of(path, parts=2):
    return "/".join(Path(str(path)).parts[-parts:])


def need_symlink(link, to):
    try:
        os.symlink(to, str(link))
    except (OSError, NotImplementedError) as exc:
        raise Skip("no symlinks here: %s" % exc)


def team_settings(d):
    (d / ".claude").mkdir(exist_ok=True)
    p = d / SETTINGS
    p.write_text(TEAM, encoding="utf-8", newline="\n")
    return p


def no_pwn(r):
    found = [str(p) for p in r.scratch.rglob("PWN*")]
    expect(not found, "a name was run as a command: %s" % found)


def an_added_line(out):
    said = lines_naming(out, "attribution added")
    expect(len(said) == 1 and said[0].startswith("  + " + SETTINGS + ": attribution added"), "one line says the key was added: %r" % said)
    return said[0]


def a_settings_link_names_its_target(r):
    # inside the project, a name with spaces, quotes, $( ) and backticks: the line names it, as one word
    d = repo(r, "inside")
    shared = d / "shared" / HOSTILE
    shared.mkdir(parents=True)
    (shared / "settings.json").write_text(TEAM, encoding="utf-8", newline="\n")
    (d / ".claude").mkdir()
    need_symlink(d / SETTINGS, os.path.join("..", "shared", HOSTILE, "settings.json"))
    out, _ = installed(r, d)
    line = an_added_line(out)
    words = [w.rstrip(",") for w in shlex.split(line.strip())]
    expect("shared/%s/settings.json" % HOSTILE in words, "the line names the file really edited, as one word: %r" % line)
    expect("outside" not in line, "a file inside the project is not called outside: %r" % line)
    expect((d / SETTINGS).is_symlink() and "attribution" in json.loads((shared / "settings.json").read_text(encoding="utf-8")),
           "the link stays and the key is in its target")
    no_pwn(r)
    # outside the project: a file several repositories share
    d = repo(r, "outside")
    elsewhere = r.scratch / "shared-by-all" / "x y"
    elsewhere.mkdir(parents=True)
    (elsewhere / "settings.json").write_text(TEAM, encoding="utf-8", newline="\n")
    (d / ".claude").mkdir()
    need_symlink(d / SETTINGS, str(elsewhere / "settings.json"))
    out, _ = installed(r, d)
    line = an_added_line(out)
    named = [w for w in (x.rstrip(",") for x in shlex.split(line.strip())) if forward(w).endswith("shared-by-all/x y/settings.json")]
    expect(len(named) == 1, "the line names the real file as one word: %r" % line)
    expect(os.path.realpath(named[0]) == os.path.realpath(str(elsewhere / "settings.json")), "and it is the file edited: %r" % named)
    expect("outside this project" in line, "and says it is outside the project: %r" % line)
    again, _ = installed(r, d, "--update")
    expect(not lines_naming(again, "attribution added"), "a second run says nothing about the key: %r" % lines_naming(again, "attribution"))
    # a control byte in a name never reaches the terminal raw (a name with ESC cannot exist on Windows)
    if os.name != "nt":
        d = repo(r, "control")
        weird = d / "shared" / "e\x1b[31mred"
        weird.mkdir(parents=True)
        (weird / "settings.json").write_text(TEAM, encoding="utf-8", newline="\n")
        (d / ".claude").mkdir()
        os.symlink(os.path.join("..", "shared", "e\x1b[31mred", "settings.json"), str(d / SETTINGS))
        out, _ = installed(r, d)
        line = an_added_line(out)
        expect("\x1b" not in out and "e?[31mred" in line, "the control byte is shown as ?: %r" % line)
    return "inside, outside, hostile names"


def a_hard_link_is_said(r):
    d = repo(r, "hard")
    p = team_settings(d)
    other = d / "other-name.json"
    try:
        os.link(str(p), str(other))
    except (OSError, NotImplementedError, AttributeError) as exc:
        raise Skip("no hard links here: %s" % exc)
    before = other.read_bytes()
    out, _ = installed(r, d)
    line = an_added_line(out)
    expect("2 names" in line and "other name keeps the old content" in line, "the line says what happens to the other name: %r" % line)
    expect("attribution" in json.loads(p.read_text(encoding="utf-8")), "the settings file has the key")
    expect(other.read_bytes() == before, "and the other name keeps the old content, as the line says")
    # three names
    third = d / "third-name.json"
    p2 = d / "two.json"
    p2.write_text(TEAM, encoding="utf-8", newline="\n")
    os.link(str(p2), str(third))
    shutil.copy2(str(p2), str(p2) + ".bak")
    (d / SETTINGS).unlink()
    os.link(str(p2), str(d / SETTINGS))
    out, _ = installed(r, d, "--update")
    line = an_added_line(out)
    expect("3 names" in line and "other 2 names keep the old content" in line, "three names: %r" % line)
    expect(third.read_text(encoding="utf-8") == TEAM and p2.read_text(encoding="utf-8") == TEAM, "they keep the old content")
    # an ordinary file says nothing about names
    d = repo(r, "single")
    team_settings(d)
    expect("names" not in an_added_line(installed(r, d)[0]), "a file with one name says nothing about names")
    return "one other name, two other names, one name"


def a_fifo_settings_does_not_hang(r):
    if not hasattr(os, "mkfifo"):
        raise Skip("no FIFOs here (os.mkfifo)")
    try:
        probe = r.scratch / "probe-fifo"
        os.mkfifo(str(probe))
    except OSError as exc:
        raise Skip("no FIFOs here: %s" % exc)
    seen = []
    for variant in ("as the file", "as a link's target", "a second run, --update", "a folder"):
        d = repo(r, "fifo-" + variant.replace(" ", "-").replace(",", "").replace("'", ""))
        (d / ".claude").mkdir()
        target = d / SETTINGS
        args = ()
        if variant == "as the file":
            os.mkfifo(str(target))
        elif variant == "as a link's target":
            os.mkfifo(str(d / "shared.pipe"))
            need_symlink(target, os.path.join("..", "shared.pipe"))
        elif variant == "a folder":
            target.mkdir()
        else:
            os.mkfifo(str(target))
            installed(r, d, bound=BOUND)
            args = ("--update",)
        code, out, err, took = run_install(r, d, *args, bound=BOUND)
        expect(code == 0, "%s: the install finishes: %s%s" % (variant, out[-500:], err[-500:]))
        expect(took < BOUND, "%s: and ends in under %d s: %.1f" % (variant, BOUND, took))
        mode = os.stat(str(target)).st_mode
        expect(not stat.S_ISREG(mode), "%s: the pipe is still there, nothing replaced it" % variant)
        said = lines_naming(out, "not a regular file")
        expect(len(said) == 1 and said[0].startswith("  ! %s: " % SETTINGS) and "left as it is" in said[0] and "not added" in said[0],
               "%s: one line says why, and that the key was not added: %r" % (variant, said))
        expect(("a folder" if variant == "a folder" else "a pipe (FIFO)") in said[0], "%s: and what it is: %r" % (variant, said))
        expect(not (d / (SETTINGS + ".uak-new")).exists() or variant == "a folder", "%s: nothing was written next to it" % variant)
        seen.append("%s %.1fs" % (variant, took))
    return "; ".join(seen)


def a_link_loop_says_it_loops(r):
    for shape in ("to itself", "two links"):
        d = repo(r, "loop-" + shape.replace(" ", "-"))
        (d / ".claude").mkdir()
        if shape == "to itself":
            need_symlink(d / SETTINGS, "settings.json")
        else:
            need_symlink(d / ".claude" / "b.json", "settings.json")
            need_symlink(d / SETTINGS, "b.json")
        for run, extra in (("first", ()), ("second", ("--update",))):
            out, _ = installed(r, d, *extra)
            expect((d / SETTINGS).is_symlink(), "%s, %s run: the link is left as it was" % (shape, run))
            said = lines_naming(out, "settings_merge.py")
            expect(len(said) == 1 and "loops" in said[0] and "does not exist" not in said[0] and "not added" in said[0]
                   and said[0].startswith("  ! %s: it is a link" % SETTINGS), "%s, %s run: one line says it loops: %r" % (shape, run, said))
            expect("Traceback" not in out, "no traceback")
    return said[0].strip()


def cannot_write(path):
    """The case needs a folder this user cannot write: a root user, or a system that ignores the mode, cannot build one."""
    if os.name == "nt":
        raise Skip("Windows does not take a folder's mode as a refusal to write")
    path.chmod(0o555)
    if os.access(str(path), os.W_OK):
        path.chmod(0o755)
        raise Skip("this user can write a folder of mode 555 (root?)")


def an_unwritable_folder_is_said(r):
    # 1. a link to a settings file that lives in a folder nobody here can write: the key cannot be added, and the line names it
    d = repo(r, "unwritable-target")
    shared = r.scratch / "shared-unwritable"
    shared.mkdir()
    (shared / "settings.json").write_text(TEAM, encoding="utf-8", newline="\n")
    (d / ".claude").mkdir()
    need_symlink(d / SETTINGS, str(shared / "settings.json"))
    cannot_write(shared)
    try:
        out, _ = installed(r, d)
        said = lines_naming(out, "settings_merge.py")
        expect(len(said) == 1 and "folder this user cannot write" in said[0] and "not added" in said[0], "the line names the folder: %r" % said)
        expect("shared-unwritable" in forward(said[0]), "and which one: %r" % said)
        expect((shared / "settings.json").read_text(encoding="utf-8") == TEAM, "the file is untouched")
    finally:
        shared.chmod(0o755)
    # 2. the project's own .claude cannot be written: the install says which folder and stops, with the file as it was
    d = repo(r, "unwritable-claude")
    p = team_settings(d)
    cannot_write(d / ".claude")
    try:
        code, out, err, _ = run_install(r, d)
        expect(code != 0, "the install stops")
        said = lines_naming(out + err, "cannot be written")
        expect(len(said) == 1 and "'.claude'" in said[0] and "not touched" in said[0], "one line names the folder: %r" % said)
        expect(p.read_text(encoding="utf-8") == TEAM, "the settings file is as it was")
    finally:
        (d / ".claude").chmod(0o755)
    return "link target folder; .claude"


def a_file_nobody_can_use_says_so(r):
    if os.name == "nt":
        raise Skip("Windows has no mode 000")
    d = repo(r, "mode-000")
    p = team_settings(d)
    p.chmod(0)
    try:
        if os.access(str(p), os.R_OK):
            raise Skip("this user can read a file of mode 000 (root?)")
        out, _ = installed(r, d)
        said = lines_naming(out, "settings_merge.py")
        expect(len(said) == 1 and "cannot be read or written" in said[0] and "read-only" not in said[0], "not 'read-only': %r" % said)
    finally:
        p.chmod(0o644)
    return said[0].strip()


def a_loop_is_known_whatever_the_system_says(r):
    """Windows raises error 1921 (no ELOOP) for a link that loops: the line must be the same there. Stood in here by making
    the system's answer carry only that code, or only a generic one."""
    import errno
    import importlib.util
    import unittest.mock
    spec = importlib.util.spec_from_file_location("settings_merge_under_test", str(r.package / ".uak" / "bin" / "lib" / "settings_merge.py"))
    sm = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sm)
    d = r.scratch / "loop-stand-in"
    d.mkdir()
    plain = d / "settings.json"
    plain.write_text(TEAM, encoding="utf-8", newline="\n")

    def win1921(*_a, **_k):
        exc = OSError(22, "The name of the file cannot be resolved by the system")   # any text: it is localised there
        exc.winerror = 1921
        raise exc

    def generic(*_a, **_k):
        raise OSError(errno.EIO, "something else")

    with unittest.mock.patch.object(sm.os, "stat", win1921):
        real, why = sm.why_not_writable(str(plain))
    expect(real is None and why and "loops" in why, "winerror 1921 alone says it loops: %r" % why)
    with unittest.mock.patch.object(sm.os, "stat", generic):
        real, why = sm.why_not_writable(str(plain))
    expect(real is None and why and "loops" not in why and "cannot be looked at" in why and str(errno.EIO) in why,
           "another error is not called a loop, and its code is shown: %r" % why)
    seen = []
    for shape in ("to itself", "two links", "three links"):
        sub = d / ("s-" + shape.replace(" ", "-"))
        sub.mkdir()
        link = sub / "settings.json"
        if shape == "to itself":
            need_symlink(link, "settings.json")
        elif shape == "two links":
            need_symlink(sub / "b.json", "settings.json")
            need_symlink(link, "b.json")
        else:
            need_symlink(sub / "b.json", "c.json")
            need_symlink(sub / "c.json", "settings.json")
            need_symlink(link, "b.json")
        with unittest.mock.patch.object(sm.os, "stat", generic):    # the system says nothing useful: the chain decides
            real, why = sm.why_not_writable(str(link))
        expect(real is None and why and "loops" in why, "%s: the chain alone says it loops: %r" % (shape, why))
        seen.append(shape)
    ok = d / "ok"
    ok.mkdir()
    need_symlink(ok / "a", "b")
    need_symlink(ok / "b", "plain.json")
    (ok / "plain.json").write_text(TEAM, encoding="utf-8", newline="\n")
    expect(not sm.chain_loops(str(ok / "a")) and not sm.chain_loops(str(ok / "b")) and not sm.chain_loops(str(ok / "plain.json")),
           "a chain that ends is not a loop")
    need_symlink(ok / "dangling", "nowhere")
    expect(not sm.chain_loops(str(ok / "dangling")), "a dangling link is not a loop")
    return "1921 alone; generic error; " + ", ".join(seen)


TESTS = [a_settings_link_names_its_target, a_hard_link_is_said, a_fifo_settings_does_not_hang, a_link_loop_says_it_loops,
         a_loop_is_known_whatever_the_system_says, an_unwritable_folder_is_said, a_file_nobody_can_use_says_so]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    fails = skips = 0
    with tempfile.TemporaryDirectory(prefix="uak-installer-edges-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        for test in TESTS:
            if args.case and test.__name__ not in args.case:
                continue
            started = time.monotonic()
            try:
                note = test(runner)
                print("PASS %s (%s, %.2fs)" % (test.__name__, note, time.monotonic() - started), flush=True)
            except Skip as exc:
                skips += 1
                print("SKIP %s (%s)" % (test.__name__, exc), flush=True)
            except Exception as exc:  # noqa: BLE001
                fails += 1
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:2500]), flush=True)
        free_pipes(tmp)
    print("INSTALLER_EDGES_RESULT %s failed=%d skipped=%d" % ("PASS" if not fails else "FAIL", fails, skips))
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
