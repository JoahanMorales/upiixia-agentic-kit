#!/usr/bin/env python3
"""UAK-250: `uak clock` refuses a time zone it cannot resolve. Git Bash for Windows ships no zoneinfo, so TZ=America/Mexico_City is
read as UTC with no warning and every epoch `clock --write` wrote was 6 hours early (a hackathon repository, kit v6.6.0, 2026-11-21:
the kit said FREEZE before the event began). The clock now checks the zone before it computes anything: a name it cannot resolve is
refused (exit 2, nothing written) with the zone and what to pass instead; the output prints every moment in the zone and in UTC.
Linux and macOS reproduce the missing zoneinfo with TZDIR pointing at an empty folder; on Git Bash the machine itself has none. The
refusal case also uses a name that exists nowhere, so it never depends on the platform honouring TZDIR. Every case prints what it
did: nothing here is skipped silently. No network; Git only in throwaway fixtures."""
import argparse
import calendar
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_hack import resolve_binary  # noqa: E402

START, END = "2026-12-01 09:00", "2026-12-01 17:00"
BOGUS = "Nowhere/Nowhere_City"      # no zoneinfo on any machine has it
MEXICO = "America/Mexico_City"      # UTC-6 all year since 2022
FREEZE_BEFORE = 4320                # 15 % of 8 h


def utc(s):
    return calendar.timegm(time.strptime(s, "%Y-%m-%d %H:%M"))


STUB = """#!/bin/bash
# A `date` with no zone data, like Git Bash for Windows: an IANA name (it holds a slash) is read as UTC, everything else is the real date.
case "${TZ:-}" in */*) TZ=UTC; export TZ;; esac
exec "%s" "$@"
"""


def hidden_env(empty):
    """The environment of a machine with no zone data. TZDIR points at an empty folder (glibc, BSD libc); Python's zoneinfo reads its
    own path, so PYTHONTZPATH points there too; and a `date` that ignores TZDIR (uutils date, the one of Ubuntu 26.04, carries its own
    zone data; macOS ignores TZDIR) is replaced by a stub that reads an IANA name as UTC. On Windows the machine itself has no zone data."""
    env = {k: v for k, v in os.environ.items() if not k.startswith(("UAK_", "GIT_", "TZ", "PYTHONTZPATH"))}
    env["TZDIR"] = str(empty)
    env["PYTHONTZPATH"] = str(empty)
    if os.name != "nt":
        stub = Path(empty).parent / "stub"
        stub.mkdir(exist_ok=True)
        real = shutil.which("date", path=os.environ.get("PATH"))
        (stub / "date").write_text(STUB % real, encoding="utf-8")
        (stub / "date").chmod(0o755)
        env["PATH"] = str(stub) + os.pathsep + env.get("PATH", "")
    return env


def run_clock(root, repo, args, empty_tzdir=None, hide_python=False):
    """empty_tzdir: no zone data for `date` (and for Python's zoneinfo too when hide_python)."""
    env = {k: v for k, v in os.environ.items() if not k.startswith(("UAK_", "GIT_", "TZ", "PYTHONTZPATH"))}
    if empty_tzdir is not None:
        env = hidden_env(empty_tzdir)
        if not hide_python:
            env.pop("PYTHONTZPATH")
    return subprocess.run([resolve_binary("bash"), str(root / ".uak/bin/clock")] + list(args), cwd=str(repo), env=env,
                          capture_output=True, text=True, timeout=60)


def project(tmp):
    repo = tmp / "proj"
    (repo / ".uak").mkdir(parents=True)
    subprocess.run(["git", "-C", str(repo), "init", "-q"], check=True, capture_output=True)
    (repo / ".uak/PROJECT.md").write_text("# Project\nGoal: x\n", encoding="utf-8")
    empty = tmp / "no-zoneinfo"
    empty.mkdir()
    return repo, empty


def epochs(text):
    return {k: int(v) for k, v in re.findall(r"^(Freeze|Start|Deadline)-Epoch: (\d+)", text, re.M)}


def python_lacks_data(zone, hide=True):
    """True when Python's zoneinfo cannot load the zone (the folder of PYTHONTZPATH is empty; a tzdata package would still answer)."""
    code = "import sys, zoneinfo\ntry:\n zoneinfo.ZoneInfo(sys.argv[1])\nexcept Exception:\n sys.exit(1)"
    env = dict(os.environ)
    env.pop("PYTHONTZPATH", None)
    if hide:
        empty = Path(tempfile.mkdtemp(prefix="uak-emptytz-"))
        env["PYTHONTZPATH"] = str(empty)
    try:
        return subprocess.run([sys.executable, "-c", code, zone], env=env, capture_output=True).returncode != 0
    finally:
        if hide:
            shutil.rmtree(str(empty), ignore_errors=True)


def an_unresolvable_zone_is_refused(root, tmp):
    """A zone the machine cannot resolve: exit 2, nothing on stdout, PROJECT.md untouched even with --write."""
    repo, empty = project(tmp)
    before = (repo / ".uak/PROJECT.md").read_bytes()
    cases = [(BOGUS, None), ("America/New_York", empty)]   # daylight time and no data: refused, never guessed (the list has no such zone)
    for zone, tzdir in cases:
        if tzdir is not None and not python_lacks_data(zone):
            print("  note: Python has the data of %s here, so it answers (tested in an_iana_zone_reads_through_python)" % zone)
            continue
        for extra in ([], ["--write"]):
            r = run_clock(root, repo, [START, END, zone] + extra, tzdir, hide_python=True)
            assert r.returncode == 2, "%s %s: exit 2, got %d: %r %r" % (zone, extra, r.returncode, r.stdout, r.stderr)
            assert zone in r.stderr, "%s: the refusal names the zone: %r" % (zone, r.stderr)
            assert r.stdout.strip() == "", "%s: nothing is computed or printed: %r" % (zone, r.stdout)
            assert (repo / ".uak/PROJECT.md").read_bytes() == before, "%s: nothing written" % zone
            print("  refused %s %s: %s" % (zone, " ".join(extra), r.stderr.strip().splitlines()[0][:120]))


def a_posix_zone_works_without_zoneinfo(root, tmp):
    """UTC, Etc/UTC, GMT and POSIX zones with an offset are accepted where there is no zoneinfo, and give the right epochs."""
    repo, empty = project(tmp)
    s, d = utc(START), utc(END)
    wanted = {"UTC": 0, "Etc/UTC": 0, "GMT": 0, "CST6": 6 * 3600, "CST6CDT,M3.2.0,M11.1.0": 6 * 3600, "EST5": 5 * 3600, "IST-5:30": -(5 * 3600 + 1800)}
    for zone, shift in wanted.items():
        r = run_clock(root, repo, [START, END, zone, "--write"], empty)
        assert r.returncode == 0, "%s: accepted: %r %r" % (zone, r.stdout, r.stderr)
        assert "(UTC " in r.stdout, "%s: the output prints UTC beside the zone: %r" % (zone, r.stdout)
        got = epochs((repo / ".uak/PROJECT.md").read_text(encoding="utf-8"))
        assert got["Start"] == s + shift and got["Deadline"] == d + shift, "%s: start and deadline %r, wanted %d, %d" % (zone, got, s + shift, d + shift)
        assert got["Freeze"] == d + shift - FREEZE_BEFORE, "%s: the freeze is 15 %% of 8 h before the deadline: %r" % (zone, got)
        print("  %s: start epoch %d" % (zone, got["Start"]))
    # A POSIX zone libc cannot read whole is refused, never read as UTC: bare CST6CDT with no zoneinfo is right or refused.
    r = run_clock(root, repo, [START, END, "CST6CDT", "--write"], empty)
    assert r.returncode == 2 or epochs((repo / ".uak/PROJECT.md").read_text(encoding="utf-8"))["Start"] == s + 6 * 3600, "CST6CDT is never silently UTC: %r" % r.stdout
    print("  bare CST6CDT with no zoneinfo: %s" % ("refused" if r.returncode == 2 else "read correctly"))
    # A zone that resolves on this machine (no empty folder) gives the same epochs as before: UTC-6 for Mexico City in December.
    r = run_clock(root, repo, [START, END, MEXICO])
    assert r.returncode == 0, "Mexico City is accepted on every machine (zone data, Python or the list): %r" % r.stderr
    assert epochs(r.stdout.replace("Freeze-Epoch", "\nFreeze-Epoch").replace(" \n", "\n")).get("Freeze") == d + 6 * 3600 - FREEZE_BEFORE, "an IANA zone keeps its epochs: %r" % r.stdout
    print("  %s: epochs unchanged (%s)" % (MEXICO, "read through another way: " + r.stdout.splitlines()[0] if r.stdout.startswith("zone ") else "date resolves it"))


def clock_prints_local_and_utc(root, tmp):
    """The schedule prints every moment in the zone and in UTC side by side, and --write prints the three epochs with both."""
    repo, empty = project(tmp)
    r = run_clock(root, repo, [START, END, "CST6"], empty)
    assert r.returncode == 0, r.stderr
    rows = {line.split("  ")[0].strip(): line for line in r.stdout.splitlines() if "  " in line}
    assert "Tue 09:00" in rows["start"] and "UTC Tue 15:00" in rows["start"], "start in CST6 and UTC: %r" % rows["start"]
    assert "Tue 17:00" in rows["official deadline"] and "UTC Tue 23:00" in rows["official deadline"], rows["official deadline"]
    assert "UTC Tue 21:48" in rows["freeze"] and "Freeze-Epoch: %d" % (utc(END) + 6 * 3600 - FREEZE_BEFORE) in rows["freeze"], "freeze, epoch and UTC: %r" % rows["freeze"]
    # The setup form of the dashboard reads these two rows (bin/lib/setup.py): the local time must stay where it was.
    assert re.search(r"(?m)^freeze\s+(.+?)\s+Freeze-Epoch: (\d+)", r.stdout).group(1) == "Tue 15:48", "local time up to Freeze-Epoch: %r" % rows["freeze"]
    assert re.search(r"(?m)^first claim by\s+(\S+ \S+)", r.stdout).group(1) == "Tue 09:38", "the first two words of the first-claim row"
    w = run_clock(root, repo, [START, END, "CST6", "--write"], empty)
    line = [x for x in w.stdout.splitlines() if x.startswith("CLOCK wrote")][0]
    f, s, d = utc(END) + 6 * 3600 - FREEZE_BEFORE, utc(START) + 6 * 3600, utc(END) + 6 * 3600
    for name, e, loc, zul in (("Freeze", f, "2026-12-01 15:48", "2026-12-01 21:48"), ("Start", s, "2026-12-01 09:00", "2026-12-01 15:00"),
                              ("Deadline", d, "2026-12-01 17:00", "2026-12-01 23:00")):
        m = re.search(r"%s-Epoch: %d \(([^)]*)\)" % (name, e), line)
        assert m and loc in m.group(1) and zul + " UTC" in m.group(1), "%s: epoch with local and UTC: %r" % (name, line)
    print("  " + line)


def the_refusal_names_a_posix_zone(root, tmp):
    """The refusal gives the zone, says what is missing, and says what to pass: a POSIX zone with its offset, or UTC."""
    repo, empty = project(tmp)
    r = run_clock(root, repo, [START, END, BOGUS], None)
    assert r.returncode == 2, r.returncode
    err = r.stderr
    for word in (BOGUS, "zoneinfo", "CST6", "CST6CDT", "UTC-6", "daylight", "UTC"):
        assert word in err, "the refusal says %r: %r" % (word, err)
    assert len(err.strip().splitlines()) <= 6, "short enough to read at an event: %r" % err
    ok = run_clock(root, repo, [START, END, "CST6CDT,M3.2.0,M11.1.0"], empty)   # following the advice works
    assert ok.returncode == 0 and "Freeze-Epoch" in ok.stdout, "what the refusal says to pass is accepted: %r" % ok.stderr
    print("  " + err.strip().replace("\n", "\n  "))


def an_iana_zone_reads_through_the_list(root, tmp):
    """No zone data for `date` and none for Python: America/Mexico_City is read as CST6 from the short list, with the same epochs as
    where the zone data is present, and the output says so in one line; the list never holds a zone with daylight time."""
    repo, empty = project(tmp)
    s, d = utc(START), utc(END)
    expect = {"Start": s + 6 * 3600, "Deadline": d + 6 * 3600, "Freeze": d + 6 * 3600 - FREEZE_BEFORE}
    if not python_lacks_data(MEXICO):
        print("  note: a tzdata package gives Python the zone here: the list is not reached; Python answers")
    r = run_clock(root, repo, [START, END, MEXICO, "--write"], empty, hide_python=True)
    assert r.returncode == 0, "Mexico City is answered by the list: %r %r" % (r.stdout, r.stderr)
    first = r.stdout.splitlines()[0]
    assert first == "zone %s read as CST6: this computer has no zone data" % MEXICO or "Python" in first, "one line says how it was read: %r" % first
    assert epochs((repo / ".uak/PROJECT.md").read_text(encoding="utf-8")) == expect, "epochs of the list: %r" % epochs((repo / ".uak/PROJECT.md").read_text(encoding="utf-8"))
    ref = run_clock(root, repo, [START, END, "CST6", "--write"], empty)   # the same event in the POSIX zone: what a computer with the zone gives
    assert epochs((repo / ".uak/PROJECT.md").read_text(encoding="utf-8")) == expect and ref.returncode == 0
    for other, shift in (("America/Bogota", 5), ("America/Cancun", 5), ("America/Hermosillo", 7), ("America/Argentina/Buenos_Aires", 3)):
        if not python_lacks_data(other):
            continue
        r = run_clock(root, repo, [START, END, other, "--write"], empty, hide_python=True)
        assert r.returncode == 0 and epochs((repo / ".uak/PROJECT.md").read_text(encoding="utf-8"))["Start"] == s + shift * 3600, "%s: %r %r" % (other, r.stdout[:200], r.stderr)
        print("  " + r.stdout.splitlines()[0])
    for dst in ("America/New_York", "America/Tijuana", "America/Santiago", "America/Ciudad_Juarez", "America/Matamoros", "Europe/Madrid"):
        if not python_lacks_data(dst):
            continue
        r = run_clock(root, repo, [START, END, dst, "--write"], empty, hide_python=True)
        assert r.returncode == 2 and r.stdout.strip() == "", "%s has daylight time: refused, never guessed: %r" % (dst, r.stdout)
    # The list itself: every zone in it has one offset from 2023 to 2027 in Python's data (where Python has it), and the offset its POSIX zone says.
    text = Path(root / ".uak/bin/clock").read_text(encoding="utf-8")
    entries = re.findall(r"^\s+((?:America/[A-Za-z_/]+\|?)+)\) +lp=(\S+);;", text, re.M)
    assert len(entries) >= 4, "the list is in the clock: %r" % entries
    import datetime
    zi = None
    try:
        import zoneinfo as zi
    except ImportError:
        pass
    checked = 0
    for names, posix in entries:
        hours = -int(re.search(r"[A-Z]{3}(-?\d+)", posix).group(1))
        for name in names.split("|"):
            assert "Tijuana" not in name and "Juarez" not in name and "Ojinaga" not in name and "Matamoros" not in name and "Santiago" not in name, name
            try:
                z = zi.ZoneInfo(name) if zi else None
            except Exception:  # noqa: BLE001
                z = None
            if z is None:
                continue
            seen = {datetime.datetime(y, m, 15, 12, tzinfo=datetime.timezone.utc).astimezone(z).utcoffset() for y in range(2023, 2028) for m in range(1, 13)}
            assert seen == {datetime.timedelta(hours=hours)}, "%s: offsets %r, the list says %s" % (name, seen, posix)
            checked += 1
    print("  the list: %d zones, %d checked against Python's data" % (sum(len(n.split("|")) for n, _ in entries), checked))


def an_iana_zone_reads_through_python(root, tmp):
    """`date` has no zone data but Python's zoneinfo does (TZDIR empty on Linux and macOS): Python computes the epochs, and a zone with
    daylight time is answered right, not refused."""
    repo, empty = project(tmp)
    if python_lacks_data("America/New_York", hide=False):
        print("  note: Python has no zone data on this machine (no tzdata package): its path cannot run here; the list and the refusal are tested instead")
        return
    r = run_clock(root, repo, [START, END, "America/New_York", "--write"], empty)
    assert r.returncode == 0, r.stderr
    assert "Python" in r.stdout.splitlines()[0] and "America/New_York" in r.stdout.splitlines()[0], "one line says so: %r" % r.stdout.splitlines()[0]
    assert epochs((repo / ".uak/PROJECT.md").read_text(encoding="utf-8"))["Start"] == utc(START) + 5 * 3600, "December in New York is UTC-5"
    july = run_clock(root, repo, ["2026-07-01 09:00", "2026-07-01 17:00", "America/New_York", "--write"], empty)
    assert july.returncode == 0 and epochs((repo / ".uak/PROJECT.md").read_text(encoding="utf-8"))["Start"] == utc("2026-07-01 09:00") + 4 * 3600, "July is UTC-4: daylight time is kept"
    assert "UTC Wed 13:00" in july.stdout and "Wed 09:00" in july.stdout, "local and UTC in Python's path: %r" % july.stdout
    print("  " + r.stdout.splitlines()[0])


def the_setup_page_shows_the_refusal_whole(root, tmp):
    """SetupHandler.schedule: the clock's refusal reaches the person whole (it used to keep the last 400 characters, so the sentence
    started in the middle), with the zone and what to pass."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("clockzone_setup", root / ".uak/bin/lib/setup.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    repo, empty = project(tmp)

    class Planning:
        @staticmethod
        def regular_file(*_a):
            return None

    class Server:
        target = str(repo)
        planning = Planning()

        @staticmethod
        def engine():
            return root / ".uak/bin/uak"

        @staticmethod
        def run(cmd, cwd=None, timeout=60):
            return subprocess.run(cmd, cwd=cwd, env=hidden_env(empty), capture_output=True, text=True, timeout=timeout)

    handler = object.__new__(module.SetupHandler)
    handler.server = Server()
    zone = "America/New_York"
    if not module.real_zone(zone) or not python_lacks_data(zone):
        print("  note: this machine gives Python the zone (a tzdata package), so the clock answers and there is no refusal to show")
        return
    try:
        handler.schedule({"start": START, "end": END, "zone": zone})
    except ValueError as exc:
        message = str(exc)
    else:
        raise AssertionError("the clock refuses %s with no zone data" % zone)
    assert message.startswith("The schedule could not be set: clock: the time zone '%s' cannot be resolved" % zone), "the sentence starts at its start: %r" % message[:120]
    assert "CST6" in message and "Nothing was computed or written." in message, "whole, with what to pass: %r" % message
    print("  " + message.splitlines()[0][:150])


TESTS = [the_setup_page_shows_the_refusal_whole, an_iana_zone_reads_through_the_list, an_iana_zone_reads_through_python, an_unresolvable_zone_is_refused, a_posix_zone_works_without_zoneinfo, clock_prints_local_and_utc, the_refusal_names_a_posix_zone]


def main():
    parser = argparse.ArgumentParser()   # the CI runner calls every file with `--package <kit>`
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    root = args.package.resolve()
    for key in [k for k in os.environ if k.startswith("UAK_")]:
        del os.environ[key]
    failed = ran = 0
    for test in [t for t in TESTS if not args.case or t.__name__ in args.case]:
        ran += 1
        tmp = Path(tempfile.mkdtemp(prefix="uak-clockzone-"))
        started = time.monotonic()
        try:
            test(root, tmp)
            print("PASS %s (%.2fs)" % (test.__name__, time.monotonic() - started))
        except Exception as exc:  # noqa: BLE001
            failed += 1
            print("FAIL %s (%s: %s)" % (test.__name__, type(exc).__name__, str(exc)[:1500]))
        finally:
            shutil.rmtree(str(tmp), ignore_errors=True)
    if not ran:
        failed += 1
        print("FAIL no test ran (a file that runs nothing must not pass)")
    print("TEST_CLOCK_ZONE_RESULT %s failed=%d os=%s" % ("PASS" if not failed else "FAIL", failed, os.name))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
