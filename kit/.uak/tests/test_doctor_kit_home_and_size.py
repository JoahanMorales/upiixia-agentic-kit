#!/usr/bin/env python3
"""UAK-481: the update command doctor prints runs when it is pasted, whatever the kit's folder is called, and doctor's
older settings check reads no large file. Why (2026-12-21, follow-ups 69 and 74): with uak.kitHome=-x doctor said "Run:
bash -x/install.sh ...", which bash reads as options; and a settings file of 200 MB took 418 MB of memory. The kit folder
here is a stand-in whose install.sh only writes down what it was given. Python 3.8 syntax."""
import argparse
import json
import os
import re
import shutil
import sys
import tempfile
import time
from pathlib import Path

from test_doctor_stability import doctor, fresh, mentioning, settings_of, sh, write_settings
from test_hack import Runner, expect, resolve_binary

WINDOWS = os.name == "nt"
CAP = 131072
FILL_IN = "<kit folder>"
STAND_IN = '#!/usr/bin/env bash\nprintf "%s\\n" "$0" "$@" > ran.txt\n'
GONE = ["Bash(grep:*)", "WebSearch"]
# Folder name, and the word both lines must print for its install.sh (None: only the fill-in word, or a command that runs).
NAMES = [
    ("-x", "./-x/install.sh"),
    ("kit", "./kit/install.sh"),
    ("-x y", '"./-x y"/install.sh'),
    ("~", None),
    ("#k", None),
    ("a;b", None),
    ("a'b", None),
    ("a(b)&c", None),
    ("{a,b}", None),
    ("a!b", FILL_IN + "/install.sh"),
    ("$HOME", FILL_IN + "/install.sh"),
    ("a`b", FILL_IN + "/install.sh"),
]
if WINDOWS:  # a doctor run takes several seconds there: one name of each kind (bare, quoted, refused)
    NAMES = [n for n in NAMES if n[0] in ("-x", "-x y", "a;b", "$HOME")]
else:  # and names Windows cannot hold
    NAMES += [("a*b", None), ("a|b", None), ("a>b", None), ('a"b', FILL_IN + "/install.sh")]


def lacking(r, name):
    """A sprint install whose settings lack two allow entries of the kit."""
    d = fresh(r, name)
    data = settings_of(d)
    data["permissions"]["allow"] = [e for e in data["permissions"]["allow"] if e not in GONE]
    write_settings(d, data)
    return d


def stand_in(folder):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "install.sh").write_text(STAND_IN, encoding="utf-8", newline="\n")


def pasted(r, d, cmd):
    """Runs the command as printed; what the stand-in was given. A bare `bash #k/...` is a comment after `bash`, which then
    waits for its script on standard input: hence /dev/null."""
    mark = d / "ran.txt"
    if mark.exists():
        mark.unlink()
    sh(r, d, "exec </dev/null\n" + cmd)
    return mark.read_text(encoding="utf-8").splitlines() if mark.exists() else []


def printed(r, d, home):
    """The two commands doctor prints for this kit folder: of the allow entries' line and of the missing guard's."""
    r.g(d, "config", "uak.kitHome", home)
    out = doctor(r, d, UAK_KIT_HOME="")
    old = mentioning(out, "allow entries")
    new = mentioning(out, "the kit's .uak/bin/guard is missing")
    expect(len(old) == 1 and len(new) == 1, "both lines are there for %r: %s" % (home, out.stdout[-1500:]))
    old, new = old[0], new[0]
    expect("Run: " in old and " (then merge" in old and "in this folder: " in new and "; then run doctor" in new, "each names a command: %s\n%s" % (old, new))
    return old.split("Run: ", 1)[1].split(" (then merge", 1)[0], new.split("in this folder: ", 1)[1].rsplit("; then run doctor", 1)[0]


def a_relative_kit_folder_is_printed_with_dot_slash(r):
    d = lacking(r, "home")
    (d / ".uak/bin/guard").unlink()
    tail = " --mode sprint --update ."
    wrong, ran = [], 0
    for name, word in NAMES:
        stand_in(d / name)
        for which, cmd in zip(("allow entries", "kit rules"), printed(r, d, name)):
            if word and cmd != "bash " + word + tail:
                wrong.append("%s, %r: printed %s" % (which, name, cmd))
            if FILL_IN in cmd:
                continue
            got = pasted(r, d, cmd)
            if got != ["./%s/install.sh" % name, "--mode", "sprint", "--update", "."]:
                wrong.append("%s, %r: %s did not run that folder's installer: %s" % (which, name, cmd, got))
            ran += 1
    expect(not wrong, "\n".join(wrong))
    expect(ran >= 5, "the commands were run, not only read: %d" % ran)
    # An absolute folder is printed as before: bare, or in quotes when it holds a space.
    base = Path(tempfile.mkdtemp(prefix="abs-", dir=str(r.scratch))).as_posix()
    if re.search(r"[^A-Za-z0-9_./:@%+=, -]", base):  # CI also runs under "José Pérez": such a folder is never printed
        return "%d commands run; SKIPPED the absolute folder: %r needs the fill-in word" % (ran, base)
    for home in (base + "/kit", base + "/a kit"):
        stand_in(Path(home))
        word = '"%s"' % home if " " in home else home
        for cmd in printed(r, d, home):
            expect(cmd == "bash " + word + "/install.sh" + tail, "%r as before: %s" % (home, cmd))
            expect(pasted(r, d, cmd) == [home + "/install.sh", "--mode", "sprint", "--update", "."], "and it runs: " + cmd)
    return "%d commands run" % ran


def padded(d, size, data=None):
    """DATA, or the project's settings, valid JSON still, of exactly SIZE bytes."""
    f = d / ".claude/settings.json"
    raw = json.dumps(data or settings_of(d)).encode("utf-8")
    f.write_bytes(raw + b" " * (size - len(raw) - 1) + b"\n")
    expect(f.stat().st_size == size, "the fixture has %d bytes" % size)


def older_check(out):
    """What the older check says of the settings file; the guard's own check speaks of the guard."""
    return [l for l in mentioning(out, ".claude/settings.json") if "the guard is not wired" not in l]


PEAK = ("import resource, subprocess, sys; "
        "p = subprocess.run(sys.argv[1:], stdout=subprocess.PIPE, stderr=subprocess.STDOUT); "
        "k = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss; "
        "print(k // 1024 if sys.platform == 'darwin' else k); sys.stdout.flush(); sys.stdout.buffer.write(p.stdout)")


def a_large_settings_file_is_not_read_by_the_older_check(r):
    d = lacking(r, "size")
    data = settings_of(d)
    padded(d, CAP)
    expect(len(mentioning(doctor(r, d), "allow entries")) == 1, "a file of exactly %d bytes is read" % CAP)
    padded(d, CAP + 1)
    out = doctor(r, d)
    expect(older_check(out) == [], "one byte more: the older check prints nothing: %s" % older_check(out))
    expect(len(mentioning(out, "larger than 128 KB")) == 1 and "DOCTOR " in out.stdout, "the guard's check says it once: " + out.stdout[-900:])
    # Larger and not JSON at all: still nothing from the older check.
    (d / ".claude/settings.json").write_bytes(b"{" * (CAP + 1))
    out = doctor(r, d)
    expect(older_check(out) == [], "nor is it judged as JSON: %s" % older_check(out))
    if WINDOWS:
        return "sizes; SKIPPED the memory peak and the named pipe: Windows has neither getrusage nor mkfifo"
    padded(d, 100 * 1024 * 1024, data)  # twice the 50 MB of the task: read whole, even once, it passes the limit
    got = r.run([sys.executable, "-c", PEAK, r.bash, ".uak/bin/doctor"], cwd=d, allowed=None)
    first, _, rest = got.stdout.partition("\n")
    expect(first.isdigit() and "larger than 128 KB" in rest, "doctor ran under the measure: " + got.stdout[-500:] + got.stderr[-500:])
    peak = int(first) // 1024
    expect(peak < 64, "a file of 100 MB: the largest process of doctor took %d MB, under 64 wanted" % peak)
    # A named pipe is not opened: opening one waits for a writer that never comes.
    (d / ".claude/settings.json").unlink()
    os.mkfifo(str(d / ".claude/settings.json"))
    out = r.run([r.bash, ".uak/bin/doctor"], cwd=d, allowed=None, timeout=60)
    expect(len(mentioning(out, ".claude/settings.json is not a file")) == 1, "a pipe is named and not opened: " + out.stdout[-900:])
    return "peak %d MB" % peak


def a_small_settings_file_is_judged_as_before(r):
    d = fresh(r, "small")
    data = settings_of(d)
    tpl = json.loads((d / ".uak/settings/settings.sprint.json").read_text(encoding="utf-8"))["permissions"]["allow"]
    write_settings(d, {"hooks": data["hooks"], "permissions": {"allow": []}})
    padded(d, max(2048, (d / ".claude/settings.json").stat().st_size))
    out = doctor(r, d)
    allow = mentioning(out, "allow entries")
    count = len(dict.fromkeys(tpl))
    head = "WARN  .claude/settings.json lacks %d of the %d allow entries of the kit sprint settings (first: %s): Claude Code asks before each" % (count, len(tpl), ", ".join(tpl[:3]))
    expect(len(allow) == 1 and allow[0].startswith(head), "the allow line, word for word: %s\nwanted %s" % (allow, head))
    attr = mentioning(out, "has no attribution setting")
    expect(len(attr) == 1 and "settings_merge.py .uak/settings/settings.sprint.json .claude/settings.json (then run doctor again)" in attr[0], "the attribution line: %s" % attr)
    expect(len(older_check(out)) == 2, "and no other: %s" % older_check(out))
    f = d / ".claude/settings.json"
    for body, word in ((b'{"permissions": {' + b" " * 2000, "is not valid JSON"), (b" " * 2048, "is empty"), (b'"\xff"' + b" " * 2000, "is not valid UTF-8"), (b"[1]" + b" " * 2000, "is not a JSON object")):
        f.write_bytes(body)
        hit = older_check(doctor(r, d))
        expect(len(hit) == 1 and word in hit[0], "%s: %s" % (word, hit))
    shutil.copyfile(str(d / ".uak/settings/settings.sprint.json"), str(f))
    expect(older_check(doctor(r, d)) == [], "the kit's own settings: nothing to say")
    return "as before"


TESTS = [a_relative_kit_folder_is_printed_with_dot_slash, a_large_settings_file_is_not_read_by_the_older_check, a_small_settings_file_is_judged_as_before]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    fails = 0
    with tempfile.TemporaryDirectory(prefix="uak-doctor-home-") as tmp:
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
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:3500]))
    print("DOCTOR_KIT_HOME_RESULT %s failed=%d" % ("PASS" if not fails else "FAIL", fails))
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
