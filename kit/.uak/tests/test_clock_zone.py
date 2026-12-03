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


def run_clock(root, repo, args, empty_tzdir=None):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("UAK_", "GIT_", "TZ"))}
    if empty_tzdir is not None:
        env["TZDIR"] = str(empty_tzdir)   # libc reads the zone files from here: an empty folder is "no zoneinfo"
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


def an_unresolvable_zone_is_refused(root, tmp):
    """A zone the machine cannot resolve: exit 2, nothing on stdout, PROJECT.md untouched even with --write."""
    repo, empty = project(tmp)
    before = (repo / ".uak/PROJECT.md").read_bytes()
    cases = [(BOGUS, None)]
    # The real zone with the zoneinfo folder empty. Where the platform ignores TZDIR the zone still resolves: say so, do not pass for it.
    probe = subprocess.run([resolve_binary("bash"), "-c", "TZDIR=%s TZ=%s date -d '%s' +%%s 2>/dev/null || TZDIR=%s TZ=%s date -j -f '%%Y-%%m-%%d %%H:%%M:%%S' '%s:00' +%%s"
                            % (empty.as_posix(), MEXICO, START, empty.as_posix(), MEXICO, START)], capture_output=True, text=True)
    plain = probe.stdout.strip()
    if plain == str(utc(START)):
        cases.append((MEXICO, empty))
        print("  note: %s with an empty TZDIR is read as UTC here: the missing zoneinfo is reproduced" % MEXICO)
    else:
        print("  note: %s still resolves here with an empty TZDIR (probe gave %r): only the unknown name is tested" % (MEXICO, plain))
    for zone, tzdir in cases:
        for extra in ([], ["--write"]):
            r = run_clock(root, repo, [START, END, zone] + extra, tzdir)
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
    if r.returncode == 0:
        assert epochs(r.stdout.replace("Freeze-Epoch", "\nFreeze-Epoch").replace(" \n", "\n")).get("Freeze") == d + 6 * 3600 - FREEZE_BEFORE, "an IANA zone with zoneinfo keeps its epochs: %r" % r.stdout
        print("  %s resolves here: epochs unchanged" % MEXICO)
    else:
        assert os.name == "nt" or not Path("/usr/share/zoneinfo/America").is_dir(), "a machine with zoneinfo resolves %s: %r" % (MEXICO, r.stderr)
        print("  note: %s does not resolve on this machine (no zoneinfo): refused" % MEXICO)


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


TESTS = [an_unresolvable_zone_is_refused, a_posix_zone_works_without_zoneinfo, clock_prints_local_and_utc, the_refusal_names_a_posix_zone]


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
