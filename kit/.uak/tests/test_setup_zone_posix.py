#!/usr/bin/env python3
"""UAK-296: the setup page accepts the zone the clock tells the person to type.
UAK-250 made `uak clock` refuse a zone it cannot resolve (Git Bash for Windows has no zone data) and tell the person to pass a POSIX
zone (CST6, CST6CDT,M3.2.0,M11.1.0). The setup form still took only IANA names, so on Windows a person who picked America/New_York was
told to type something the form refused. Now the form asks the clock (one rule: `clock --check ZONE`), the refusal the person sees is
the clock's own sentence plus what Python's zone data does, three names join the clock's short list (checked against the tz database),
and Etc/GMT+N and Etc/GMT-N resolve by arithmetic.
Linux and macOS reproduce a machine with no zone data as test_clock_zone.py does (TZDIR and PYTHONTZPATH at an empty folder and a `date`
that reads an IANA name as UTC); Windows has none. A case that cannot run says SKIP with the reason, never PASS. No network except the
one case that installs tzdata (it says SKIP when pip cannot). A zone is passed to the clock as ONE argument, never through a shell.
The property of UAK-250's review is a table (PROPERTY): every input gives the right time or is refused, on every system; the Windows job
of run 47269588587 showed why `date` is never the judge of whether a zone exists (with no zone data it read America/Buenos_Aires2 as
UTC-2). `what_date_does_here` prints what each system's `date` does with twelve zones."""
import argparse
import contextlib
import importlib.util
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_clock_zone  # noqa: E402
from test_clock_zone import END, FREEZE_BEFORE, START, epochs, project, python_lacks_data, run_clock, utc  # noqa: E402
from test_hack import resolve_binary  # noqa: E402

NEW_YORK = "America/New_York"
THREE = {"America/Bahia_Banderas": "CST6", "Mexico/General": "CST6", "America/Buenos_Aires": "ART3"}
POSIX_NAMED = ("CST6", "CST6CDT,M3.2.0,M11.1.0", "IST-5:30")   # the shapes the clock's refusal prints


_HIDDEN = {}


def hidden_env(empty):
    """test_clock_zone's environment of a computer with no zone data, built once from the real PATH: built again inside no_zone_data it would
    find its own `date` stub as the real one."""
    if empty not in _HIDDEN:
        _HIDDEN[empty] = test_clock_zone.hidden_env(empty)
    return dict(_HIDDEN[empty])


class Skip(Exception):
    """The case cannot run on this computer: said as SKIP with the reason, never as PASS."""


def load_setup(root):
    spec = importlib.util.spec_from_file_location("zoneposix_setup", root / ".uak/bin/lib/setup.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@contextlib.contextmanager
def no_zone_data(empty):
    """This process and what it starts see a computer with no zone data (real_zone starts the clock with the environment it has)."""
    saved = dict(os.environ)
    hidden = hidden_env(empty)
    os.environ.update(hidden)
    try:
        yield
    finally:
        os.environ.clear()
        os.environ.update(saved)


def handler_for(module, root, repo, empty, hide=True):
    """A SetupHandler that runs the engine on a computer with no zone data; replies are collected."""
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
            env = hidden_env(empty)
            return subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, timeout=timeout)

    handler = object.__new__(module.SetupHandler)
    handler.server = Server()
    handler.replies = []
    handler.reply = lambda status, body: handler.replies.append((status, body))
    return handler


def refusal_of(handler, zone):
    try:
        handler.schedule({"start": START, "end": END, "zone": zone, "preview": True})
    except Exception as exc:  # noqa: BLE001  (FieldError or ValueError: both reach the person as text)
        return str(exc)
    return None


def clock_check(root, repo, zone, empty, hide_python=True):
    """`clock --check ZONE` on a computer with no zone data: (exit code, stdout, stderr)."""
    env = hidden_env(empty)
    if not hide_python:
        env.pop("PYTHONTZPATH")
    r = subprocess.run([resolve_binary("bash"), str(root / ".uak/bin/clock"), "--check", zone], cwd=str(repo), env=env,
                       capture_output=True, text=True, timeout=60)
    return r.returncode, r.stdout, r.stderr


def the_form_accepts_the_zone_the_refusal_names(root, tmp):
    """No zone data: America/New_York and America/Tijuana are refused with the POSIX zones to pass, and the form takes each of them,
    reads the schedule through the clock and gives the epochs a POSIX zone gives."""
    module = load_setup(root)
    repo, empty = project(tmp)
    handler = handler_for(module, root, repo, empty)
    with no_zone_data(empty):
        for zone in (NEW_YORK, "America/Tijuana"):
            if not python_lacks_data(zone):
                print("  note: Python has the data of %s here, so the clock answers and there is no refusal" % zone)
                continue
            message = refusal_of(handler, zone)
            assert message and "cannot be resolved" in message, "%s: refused: %r" % (zone, message)
            for named in POSIX_NAMED:
                assert named in message, "the refusal names %s: %r" % (named, message)
            print("  %s: %s" % (zone, message[:110]))
        before = (repo / ".uak/PROJECT.md").read_bytes()
        s, d = utc(START), utc(END)
        for zone in POSIX_NAMED + ("EST5", "<+03>-3", "CST6CDT"):
            assert module.TIME_ZONE.fullmatch(zone), "the form's shape takes %s" % zone
            handler.replies.clear()
            message = refusal_of(handler, zone)
            clock = clock_check(root, repo, zone, empty)
            if clock[0] != 0:   # the clock itself refuses this one on this computer (bare CST6CDT with no rules): the form says the same
                assert message and not module.real_zone(zone), "%s: the clock refuses, so does the form: %r" % (zone, message)
                print("  %s: refused by the clock here, and by the form" % zone)
                continue
            assert message is None and module.real_zone(zone), "%s: the clock takes it, so does the form: %r" % (zone, message)
            status, body = handler.replies[-1]
            shift = {"CST6": 6, "CST6CDT,M3.2.0,M11.1.0": 6, "EST5": 5, "IST-5:30": -5.5, "<+03>-3": -3, "CST6CDT": 6}[zone]
            assert status == 200 and body["epoch"] == d + int(shift * 3600) - FREEZE_BEFORE, "%s: the freeze epoch: %r" % (zone, body)
            print("  %s: accepted, freeze epoch %d" % (zone, body["epoch"]))
        assert (repo / ".uak/PROJECT.md").read_bytes() == before, "a preview writes nothing"


def the_form_refuses_what_the_clock_refuses(root, tmp):
    """What the clock refuses the form refuses, with the clock's sentence; a zone made of shell characters never reaches a shell, never
    starts anything and never reaches the clock as an option; whatever the clock takes the form's shape takes."""
    module = load_setup(root)
    repo, empty = project(tmp)
    canary = tmp / "canary"
    handler = handler_for(module, root, repo, empty)
    shell = ["CST6;touch %s" % canary, "CST6$(touch %s)" % canary, "`touch %s`" % canary, "CST6&&touch %s" % canary,
             "CST6|touch %s" % canary, "CST6\ntouch %s" % canary, "CST6 touch %s" % canary, "<a;touch %s>6" % canary,
             "America/New_York;touch %s" % canary, "../../etc/passwd", "--write", "--check", "-x", "<", "<>6", "CST6\x00", "CST6\n"]
    bad = ["Mars/Base", "Nowhere/Nowhere_City", "CST", "CST25", "CST6:60", "XXX6:99", "CST6CDT,M13.1.0,M11.1.0", "CST6CDT,M3.2.0",
           "CST6CDT,M3.6.0,M11.1.0", "CST6CDT,M3.2.7,M11.1.0", "CST6,M3.2.0,M11.1.0", "CST6CDT,M3.2.0,M11.1.0,M1.1.0", "CST 6", "6CST",
           "CST+", "CST6CD", "CS6", "Etc/GMT+13", "Etc/GMT-15", "Etc/GMT+07", "Etc/GMT6", "CST6CDT,J60,J300"]
    before = (repo / ".uak/PROJECT.md").read_bytes()
    with no_zone_data(empty):
        for i, zone in enumerate(shell + bad):
            assert not module.real_zone(zone), "%r is not a zone; the clock answered %r" % (zone, clock_check(root, repo, zone, empty)[:2])
            message = refusal_of(handler, zone) if i % 3 == 0 or "touch" in zone else "the form's shape"   # the handler is the slow part
            assert message, "%r: refused" % zone
            if module.TIME_ZONE.fullmatch(zone) and message != "the form's shape":   # shaped like a zone: the clock was asked and its own sentence is shown
                assert "cannot be resolved" in message and zone in message, "%r: the clock's sentence: %r" % (zone, message)
        assert not canary.exists(), "no zone ever ran a command"
        assert (repo / ".uak/PROJECT.md").read_bytes() == before, "a refused zone writes nothing"
        # The clock gets the zone as one argument whatever it holds: the same strings given to it directly are refused, never run.
        for zone in [z for z in shell if "touch" in z][:5]:
            code, out, err = clock_check(root, repo, zone, empty)
            assert code == 2 and out.strip() == "", "%r: the clock refuses: %r %r" % (zone, out, err)
        assert not canary.exists(), "the clock ran no command either"
        # One rule: nothing the clock takes is refused by the form's shape.
        grid = ["UTC", "GMT", "Etc/UTC", "CST6", "EST5", "MST7", "IST-5:30", "CST6CDT", "CST6CDT,M3.2.0,M11.1.0", "EST5EDT,M3.2.0/2,M11.1.0/2",
                "CET-1CEST,M3.5.0,M10.5.0/3", "<+03>-3", "<-04>4<-03>,M9.1.6/24,M4.1.6/24", "AEST-10AEDT,M10.1.0,M4.1.0/3", "UTC+3", "GMT0",
                "America/Mexico_City", "America/Bahia_Banderas", "Mexico/General", "America/Buenos_Aires", "Etc/GMT+6", "Etc/GMT-14",
                NEW_YORK] + bad[::3]
        for zone in grid:
            code = clock_check(root, repo, zone, empty)[0]
            if code == 0:
                assert module.TIME_ZONE.fullmatch(zone), "the clock takes %r, so the form's shape must" % zone
                assert module.real_zone(zone), "the clock takes %r, so the form must" % zone
            else:
                assert not module.real_zone(zone), "the clock refuses %r, so the form must" % zone
        print("  %d shell and malformed zones refused, %d zones compared with the clock" % (len(shell) + len(bad), len(grid)))


def the_page_names_tzdata(root, tmp):
    """Where the clock cannot resolve an IANA zone the refusal also says what makes it work: Python's zone data. A refusal that tzdata
    cannot help (a POSIX zone that is not one) does not say so."""
    module = load_setup(root)
    repo, empty = project(tmp)
    handler = handler_for(module, root, repo, empty)
    with no_zone_data(empty):
        if not python_lacks_data(NEW_YORK):
            raise Skip("Python has the zone data of %s on this computer (a tzdata package), so the clock answers and there is no refusal" % NEW_YORK)
        message = refusal_of(handler, NEW_YORK)
        assert message and message.startswith("The schedule could not be set: clock: the time zone '%s' cannot be resolved" % NEW_YORK), message
        assert "pip install tzdata" in message, "it says what to install: %r" % message
        assert "https://docs.python.org/3/library/zoneinfo.html" in message, "it cites Python's documentation: %r" % message
        assert "CST6CDT,M3.2.0,M11.1.0" in message, "and still what to pass instead: %r" % message
        assert "\n" not in message, "one paragraph on the page: %r" % message
        for zone in ("CST25", "CST6CDT,M13.1.0,M11.1.0"):
            other = refusal_of(handler, zone)
            assert other and "tzdata" not in other, "%s: tzdata cannot help a POSIX zone: %r" % (zone, other)
    print("  " + message)


def tzdata_makes_the_zone_work(root, tmp):
    """After `pip install tzdata` Python reads America/New_York where `date` cannot, and the clock gives December's UTC-5."""
    repo, empty = project(tmp)
    target = tmp / "tzdata-site"
    done = subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "--disable-pip-version-check", "--target", str(target), "tzdata"],
                          capture_output=True, text=True, timeout=300)
    if done.returncode != 0:
        raise Skip("pip could not install tzdata here: %s" % (done.stderr.strip().splitlines() or ["no message"])[-1][:150])
    env = hidden_env(empty)
    env["PYTHONPATH"] = str(target)   # the fallback of zoneinfo is the tzdata package
    r = subprocess.run([resolve_binary("bash"), str(root / ".uak/bin/clock"), START, END, NEW_YORK, "--write"], cwd=str(repo), env=env,
                       capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, "resolved after tzdata: %r %r" % (r.stdout, r.stderr)
    assert epochs((repo / ".uak/PROJECT.md").read_text(encoding="utf-8"))["Start"] == utc(START) + 5 * 3600, "December in New York is UTC-5"
    print("  " + r.stdout.splitlines()[0])


def the_three_names_resolve_without_data(root, tmp):
    """No zone data at all: America/Bahia_Banderas and Mexico/General read as CST6, America/Buenos_Aires as ART3, with the epochs of
    the POSIX zone (what a computer with the zone gives)."""
    repo, empty = project(tmp)
    hidden_env(empty)
    s, d = utc(START), utc(END)
    for zone, posix in THREE.items():
        if not python_lacks_data(zone):
            print("  note: Python has the data of %s here (a tzdata package), so the list is not reached" % zone)
            continue
        shift = -int(re.search(r"[A-Z]{3}(-?\d+)", posix).group(1)) * -3600
        r = run_clock(root, repo, [START, END, zone, "--write"], empty, hide_python=True)
        assert r.returncode == 0, "%s: answered by the list: %r %r" % (zone, r.stdout, r.stderr)
        assert r.stdout.splitlines()[0] == "zone %s read as %s: this computer has no zone data" % (zone, posix), r.stdout.splitlines()[0]
        got = epochs((repo / ".uak/PROJECT.md").read_text(encoding="utf-8"))
        assert got == {"Start": s + shift, "Deadline": d + shift, "Freeze": d + shift - FREEZE_BEFORE}, "%s: epochs %r" % (zone, got)
        print("  " + r.stdout.splitlines()[0])
        code = clock_check(root, repo, zone, empty)[0]
        assert code == 0, "%s: --check says the same: %d" % (zone, code)
    # The aliases of the list are not guessed from a prefix: a neighbour that is not in the list is still refused.
    for other in ("America/Bahia", "Mexico/Generals", "America/Buenos_Aires2", "Mexico/BajaNorte", "America/Argentina/Cordoba"):
        r = run_clock(root, repo, [START, END, other], empty, hide_python=True)
        assert r.returncode == 2 and r.stdout.strip() == "", "%s is not in the list: %r" % (other, r.stdout)


def the_list_matches_python_data(root, tmp):
    """Every zone of the clock's list (the new ones too) has one offset from 2023 to 2027 in Python's zone data, the one its POSIX zone
    says. Where this computer has no data the case says SKIP: it cannot check anything there."""
    import datetime
    try:
        import zoneinfo
    except ImportError:
        raise Skip("this Python has no zoneinfo")
    text = (root / ".uak/bin/clock").read_text(encoding="utf-8")
    entries = re.findall(r"^\s+((?:[A-Za-z]+/[A-Za-z_/]+\|?)+)\) +lp=(\S+);;", text, re.M)
    names = [(n, posix) for group, posix in entries for n in group.split("|")]
    for needed in THREE:
        assert needed in [n for n, _ in names], "%s is in the list" % needed
    checked, missing = 0, []
    for name, posix in names:
        try:
            zone = zoneinfo.ZoneInfo(name)
        except Exception:  # noqa: BLE001
            missing.append(name)
            continue
        hours = -int(re.search(r"[A-Z]{3}(-?\d+)", posix).group(1))
        seen = {datetime.datetime(y, m, 15, 12, tzinfo=datetime.timezone.utc).astimezone(zone).utcoffset() for y in range(2023, 2028) for m in range(1, 13)}
        assert seen == {datetime.timedelta(hours=hours)}, "%s: offsets %r, the list says %s" % (name, seen, posix)
        checked += 1
    if not checked:
        raise Skip("Python has no zone data on this computer (no tzdata package): nothing in the list can be compared")
    print("  %d of %d zones of the list checked against Python's zone data%s" % (checked, len(names), "; not in the data here: " + ", ".join(missing) if missing else ""))


def etc_gmt_resolves_by_arithmetic(root, tmp):
    """Etc/GMT+N is UTC-N (the POSIX sign, as tz writes it) and Etc/GMT-N is UTC+N; no zone data is read. Only the names tz has: +0 to +12
    and -0 to -14."""
    repo, empty = project(tmp)
    s, d = utc(START), utc(END)
    names = ["Etc/GMT%s%d" % (sign, n) for sign, top in (("+", 12), ("-", 14)) for n in range(0, top + 1)]
    for zone in names:
        n = int(zone[7:])
        if abs(n) not in (0, 1, 5, 6, 12, 14):   # the others are checked as the clock takes them; the epochs of these show the arithmetic
            assert clock_check(root, repo, zone, empty)[0] == 0, "%s resolves" % zone
            continue
        shift = n * 3600   # seconds to add to a local time to get UTC: Etc/GMT+6 is UTC-6, so 09:00 there is 15:00 UTC
        r = run_clock(root, repo, [START, END, zone, "--write"], empty, hide_python=True)
        assert r.returncode == 0, "%s: %r %r" % (zone, r.stdout, r.stderr)
        got = epochs((repo / ".uak/PROJECT.md").read_text(encoding="utf-8"))
        assert got == {"Start": s + shift, "Deadline": d + shift, "Freeze": d + shift - FREEZE_BEFORE}, "%s: epochs %r" % (zone, got)
        assert shift == 0 or "(UTC " in r.stdout, r.stdout
    one = (run_clock(root, repo, [START, END, "Etc/GMT+6"], empty, hide_python=True).stdout.splitlines() or [""])[0]
    assert "Etc/GMT+6" in one and ("read as GMT6 (UTC-6)" in one or "Python" in one), "one line says how it was read: %r" % one
    plus6 = run_clock(root, repo, [START, END, "Etc/GMT+6"], empty, hide_python=True).stdout
    minus6 = run_clock(root, repo, [START, END, "Etc/GMT-6"], empty, hide_python=True).stdout
    assert re.search(r"start +Tue 09:00  \(UTC Tue 15:00\)", plus6), "Etc/GMT+6 is six hours behind UTC: %r" % plus6
    assert re.search(r"start +Tue 09:00  \(UTC Tue 03:00\)", minus6), "Etc/GMT-6 is six hours ahead of UTC: %r" % minus6
    for zone in ("Etc/GMT+13", "Etc/GMT+14", "Etc/GMT-15", "Etc/GMT+", "Etc/GMT+06", "Etc/GMT++6", "Etc/GMT+6x", "Etc/GMT 6"):
        r = run_clock(root, repo, [START, END, zone], empty, hide_python=True)
        assert r.returncode == 2 and r.stdout.strip() == "", "%s is no zone of tz: refused: %r" % (zone, r.stdout)
    print("  %d names, Etc/GMT+6: %s" % (len(names), plus6.splitlines()[0]))
    # With zone data the same names give the same epochs (the arithmetic is only where date cannot answer).
    r = run_clock(root, repo, [START, END, "Etc/GMT+6", "--write"])
    assert r.returncode == 0 and epochs((repo / ".uak/PROJECT.md").read_text(encoding="utf-8"))["Start"] == s + 6 * 3600, r.stderr


def the_intake_answers_as_before(root, tmp):
    """real_zone is also the filter of the intake (planning.intake_proposal). Rows: the zones of the existing tests and the new ones through
    the clock, the form and the intake. Only the POSIX rows (the form takes them; the intake's own pattern in planning.py still reads IANA
    names only) and the three names differ from main; a name the intake had refused or accepted before is answered the same."""
    module = load_setup(root)
    spec = importlib.util.spec_from_file_location("zoneposix_planning", root / ".uak/bin/lib/planning.py")
    planning = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = planning
    spec.loader.exec_module(planning)
    repo, empty = project(tmp)
    # zone: (clock takes it, form takes it, intake keeps it), the same on every computer (with data, through Python or through the list)
    table = {"UTC": (True, True, True), "GMT": (True, True, False), "America/Mexico_City": (True, True, True),
             "America/Argentina/Buenos_Aires": (True, True, True), "Etc/GMT+6": (True, True, True),
             "America/Bahia_Banderas": (True, True, True), "Mexico/General": (True, True, True), "America/Buenos_Aires": (True, True, True),
             "Narnia/Lamp": (False, False, False), "Mars/Base": (False, False, False), "Moon/Tranquility": (False, False, False),
             "x; rm -rf ~": (False, False, False),
             "CST6": (True, True, False), "CST6CDT,M3.2.0,M11.1.0": (True, True, False), "IST-5:30": (True, True, False)}
    document = "Schedule: the event runs in the zone ZONE, from 5 December 09:00 to 6 December 17:00 and nothing else."
    with no_zone_data(empty):
        for zone, (clock_says, form_says, intake_says) in table.items():
            code = 2 if "\n" in zone else clock_check(root, repo, zone, empty)[0]
            assert (code == 0) == clock_says, "%r: the clock says %d" % (zone, code)
            assert bool(module.real_zone(zone)) == form_says, "%r: the form" % zone
            fields = planning.intake_proposal("schedule", {"fields": {"zone": {"value": zone, "source": document.replace("ZONE", zone)[:60]}}},
                                              document.replace("ZONE", zone), module.real_zone)
            assert bool(fields["zone"]) == intake_says, "%r: the intake keeps it: %r" % (zone, fields["zone"])
        print("  %d rows: clock, form and intake answered as the table says" % len(table))


def the_page_shows_the_zone_states(root, tmp):
    """In a real browser, with no zone data: the schedule screen refuses America/New_York with the clock's sentence, shown as text, in
    English and in Spanish (the catalog keeps the sentence the clock wrote), and takes the POSIX zone it names. Screens go to UAK_SHOTS."""
    import test_setup_guide as guide
    import test_setup_planning as tp
    import test_setup_prepare as prep
    found = guide.chromium()
    if not found:
        raise Skip("no browser here")
    import test_setup_wizard as wizard
    wizard.MODULE = load_setup(root)
    spec = importlib.util.spec_from_file_location("zoneposix_planning_tp", root / ".uak/bin/lib/planning.py")
    tp.PLANNING = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tp.PLANNING)
    sync_playwright, kwargs = found
    repo, empty = project(tmp)
    hidden_env(empty)
    shots = os.environ.get("UAK_SHOTS", "")
    if shots:
        Path(shots).mkdir(parents=True, exist_ok=True)
    if not python_lacks_data(NEW_YORK):
        raise Skip("Python has the data of %s here, so there is no refusal to show" % NEW_YORK)
    for lang in ("en", "es"):   # a project of its own for each: a saved schedule hides the form
        folder = tmp / lang
        folder.mkdir()
        target, _ = prep.installed(root, folder)
        with no_zone_data(empty), tp.live(target, tp.FakePlanner()) as srv, sync_playwright() as p:
            assert tp.post(srv, "/api/inspect", {"target": str(target)})[0] == 200
            browser = p.chromium.launch(args=["--no-sandbox"], **kwargs)
            try:
                context = browser.new_context(viewport={"width": 1100, "height": 900}, reduced_motion="reduce", locale="en-US")
                context.add_init_script("try { localStorage.setItem('uak-language', '%s'); } catch (e) {}" % lang)
                page = context.new_page()
                page.goto("http://127.0.0.1:%d/?step=schedule#code=%s" % (srv.server_port, srv.new_code()))
                page.wait_for_selector("#content:not([data-loading])")
                page.wait_for_selector("#schedule-zone", state="visible", timeout=20000)
                # Dates counted from today, never written out: with fixed dates the freeze ended up in the past,
                # the page then asks "Save it anyway?" and the case waited for a save that never came.
                import datetime as _dt
                _day = _dt.date.today()
                page.fill("#schedule-start", (_day + _dt.timedelta(days=2)).isoformat() + "T09:00")
                page.fill("#schedule-end", (_day + _dt.timedelta(days=3)).isoformat() + "T17:00")
                for zone, state in ((NEW_YORK, "refused"), ("CST6CDT,M3.2.0,M11.1.0", "accepted")):
                    page.fill("#schedule-zone", zone)
                    page.click("#schedule-save")
                    if state == "refused":
                        page.wait_for_selector("#schedule-zone-error:not(:empty)", timeout=30000)
                        said = page.inner_text("#schedule-zone-error")
                        assert "CST6CDT,M3.2.0,M11.1.0" in said and "tzdata" in said, "%s: the refusal says what to pass and what to install: %r" % (lang, said)
                        assert page.evaluate("document.getElementById('schedule-zone-error').children.length") == 0, "shown as text, never as markup"
                        assert ("No se pudo fijar el horario" in said) == (lang == "es"), "%s: the page's language: %r" % (lang, said[:80])
                    else:
                        page.wait_for_selector("#schedule-done:not([hidden])", timeout=30000)
                        assert page.evaluate("(document.getElementById('schedule-zone-error') || {textContent: ''}).textContent") == "", "no error after an accepted zone"
                    if shots:
                        page.screenshot(path=str(Path(shots) / ("zone-%s-%s.png" % (state, lang))), full_page=True)
                context.close()
            finally:
                browser.close()


def the_form_shape_is_a_shape(root, tmp):
    """The form's shape is the clock's: the pattern names no zone of its own beyond what a POSIX zone is (shape, not a list of names)."""
    module = load_setup(root)
    assert module.TIME_ZONE.fullmatch("America/Mexico_City") and module.TIME_ZONE.fullmatch("UTC") and not module.TIME_ZONE.fullmatch("")
    for text in ("CST6", "<+03>-3"):
        assert module.TIME_ZONE.fullmatch(text), text
    for text in ("CST6\n", " CST6", "CST6;ls", "$(x)", "--write", "-1", "a" * 200):
        assert not module.TIME_ZONE.fullmatch(text), repr(text)


# THE PROPERTY (review of UAK-250): whatever is typed, the clock gives the RIGHT time or refuses; never a third outcome. Offsets in minutes
# east of UTC at noon on 1 January and on 1 July 2026, from the tz database release 2026c (files northamerica, southamerica, europe, asia,
# australasia, etcetera, backward) or, for a POSIX zone, from its own text. Classes: "posix" and "list" are taken on every computer (libc
# reads a POSIX zone with no data; the short list and the Etc/GMT arithmetic need none); "data" is taken where this computer has zone data
# and refused where it has none; "never" is refused everywhere (typos, offsets out of range, malformed rules, a name that reads as another
# offset than the one it gives); "either" may be taken or refused (what libc does with it differs), but when taken it is right.
PROPERTY = [
    ("UTC", 0, 0, "posix"), ("GMT", 0, 0, "posix"), ("Etc/UTC", 0, 0, "posix"), ("GMT0", 0, 0, "posix"),
    ("CST6", -360, -360, "posix"), ("EST5", -300, -300, "posix"), ("MST7", -420, -420, "posix"), ("IST-5:30", 330, 330, "posix"),
    ("<+03>-3", 180, 180, "posix"), ("<-0330>3:30", -210, -210, "posix"), ("CST6CDT,M3.2.0,M11.1.0", -360, -300, "posix"),
    ("EST5EDT,M3.2.0/2,M11.1.0/2", -300, -240, "posix"), ("CET-1CEST,M3.5.0,M10.5.0/3", 60, 120, "posix"),
    ("AEST-10AEDT,M10.1.0,M4.1.0/3", 660, 600, "posix"), ("GMT0BST,M3.5.0/1,M10.5.0", 0, 60, "posix"), ("Foo7", -420, -420, "posix"),
    ("cst6", -360, -360, "posix"),
    ("America/Mexico_City", -360, -360, "list"), ("America/Bahia_Banderas", -360, -360, "list"), ("Mexico/General", -360, -360, "list"),
    ("America/Buenos_Aires", -180, -180, "list"), ("America/Argentina/Buenos_Aires", -180, -180, "list"), ("America/Bogota", -300, -300, "list"),
    ("America/Hermosillo", -420, -420, "list"), ("Etc/GMT+6", -360, -360, "list"), ("Etc/GMT-14", 840, 840, "list"),
    ("Etc/GMT+12", -720, -720, "list"), ("Etc/GMT-5", 300, 300, "list"), ("Etc/GMT+0", 0, 0, "list"),
    ("America/New_York", -300, -240, "data"), ("America/Tijuana", -480, -420, "data"), ("America/Santiago", -180, -240, "data"),
    ("Europe/Madrid", 60, 120, "data"), ("Europe/London", 0, 60, "data"), ("Asia/Kolkata", 330, 330, "data"), ("Asia/Tokyo", 540, 540, "data"),
    ("Australia/Sydney", 660, 600, "data"), ("Asia/Kathmandu", 345, 345, "data"), ("America/Argentina/Cordoba", -180, -180, "data"),
    ("America/Buenos_Aires2", None, None, "never"), ("America/New_Yorkk", None, None, "never"), ("Mexico/Genera", None, None, "never"),
    ("Foo/Bar7", None, None, "never"), ("UTC+25", None, None, "never"), ("GMT+13", None, None, "never"), ("UTC-6", None, None, "never"),
    ("UTC+3", None, None, "never"), ("<+03>3", None, None, "never"), ("Etc/GMT+13", None, None, "never"), ("Etc/GMT-15", None, None, "never"),
    ("Etc/GMT+06", None, None, "never"), ("EST5EDT,M13.1.0,M11.1.0", None, None, "never"), ("CST6CDT,M3.2.0", None, None, "never"),
    ("America/Mexico City", None, None, "never"), ("", None, None, "never"), ("Mars/Base", None, None, "never"), ("CST25", None, None, "never"),
    ("right/America/New_York", None, None, "never"),
    ("CST6CDT", -360, -300, "either"), ("CST6CDT5", -360, -300, "either"), ("EST5EDT", -300, -240, "either"),
    ("Japan", 540, 540, "either"),   # a name of the file backward: Ubuntu 24.04 and later keep those in tzdata-legacy, often absent
    ("america/mexico_city", -360, -360, "either"), ("utc", 0, 0, "either"), ("<-04>4<-03>,M9.1.6/24,M4.1.6/24", -180, -240, "either"),
]
REAL_PATH = os.environ.get("PATH", "")
UTC_STUB = "no data, date reads an unknown name as UTC"
TZCODE_STUB = """#!/bin/bash
# A `date` with no zone data that reads a name holding a slash as tzcode does (Git Bash for Windows, macOS): the text up to the first digit
# or sign is a name, the rest an offset (America/Buenos_Aires2 is UTC-2); with no number it is UTC.
case "${TZ:-}" in */*) rest=${TZ#"${TZ%%%%[0-9+-]*}"}; if [ -n "$rest" ]; then TZ="XXX$rest"; else TZ=UTC; fi; export TZ;; esac
exec "%s" "$@"
"""


def tzcode_env(empty):
    """No zone data, and a `date` that reads America/Buenos_Aires2 as a POSIX zone, as the Windows job's did (run 47269588587)."""
    env = hidden_env(empty)
    stub = Path(empty).parent / "stub-tzcode"
    stub.mkdir(exist_ok=True)
    (stub / "date").write_text(TZCODE_STUB % shutil.which("date", path=REAL_PATH), encoding="utf-8")
    (stub / "date").chmod(0o755)
    env["PATH"] = str(stub) + os.pathsep + REAL_PATH
    return env


def plain_env():
    return {k: v for k, v in os.environ.items() if not k.startswith(("UAK_", "GIT_", "TZ", "PYTHONTZPATH"))}


def kit_probe(root, repo, env):
    """The kit's own answer to "has this computer zone data": how `clock --check America/New_York` read it. 'date', 'python' or 'none'."""
    r = subprocess.run([resolve_binary("bash"), str(root / ".uak/bin/clock"), "--check", NEW_YORK], cwd=str(repo), env=env,
                       capture_output=True, text=True, timeout=60)
    if r.returncode != 0:
        return "none"
    return "python" if "Python" in r.stdout else "date" if "zone data" in r.stdout else "unknown: %r" % r.stdout


def every_input_is_right_or_refused(root, tmp):
    """For every input of PROPERTY, on this computer and (where it has zone data) on the same computer with none, with a `date` that reads
    an unknown name as UTC and one that reads it as a POSIX zone: the epochs written for 1 January and 1 July give the true offsets, or the
    zone is refused (exit 2, nothing written). Accepted runs print one line that says how the zone was read. `clock --check` agrees."""
    repo, empty = project(tmp)
    project_md = repo / ".uak/PROJECT.md"
    pristine = project_md.read_bytes()
    jan, jul = "2026-01-01 12:00", "2026-07-01 12:00"
    envs = [("this computer", plain_env())]
    here = kit_probe(root, repo, envs[0][1])
    if here != "none":   # a computer with no data needs no stand-in for one
        envs += [(UTC_STUB, hidden_env(empty))]
        if os.name != "nt":   # the stub is a bash script: on Windows the machine's own date is the tzcode one already
            envs += [("no data, date reads an unknown name as a POSIX zone", tzcode_env(empty))]
    wrong, counts, runs = [], {}, {}
    for label, env in envs:
        probe = kit_probe(root, repo, env)
        taken = 0
        for zone, want_jan, want_jul, kind in PROPERTY:
            project_md.write_bytes(pristine)
            if zone == "":   # no zone at all on the command line means TZ or UTC; the form never sends one: --check refuses it
                r = subprocess.run([resolve_binary("bash"), str(root / ".uak/bin/clock"), "--check", zone], cwd=str(repo), env=env,
                                   capture_output=True, text=True, timeout=60)
            else:
                r = subprocess.run([resolve_binary("bash"), str(root / ".uak/bin/clock"), jan, jul, zone, "--write"], cwd=str(repo), env=env,
                                   capture_output=True, text=True, timeout=60)
            said = "exit %d, out %r, err %r" % (r.returncode, r.stdout[:100], r.stderr[:100])
            if label == envs[0][0]:
                runs[zone] = r.returncode
            if r.returncode == 0 and zone != "":
                got = epochs(project_md.read_text(encoding="utf-8"))
                offs = ((utc(jan) - got.get("Start", 0)) // 60, (utc(jul) - got.get("Deadline", 0)) // 60)
                first = (r.stdout.splitlines() or [""])[0]
                if want_jan is None or offs != (want_jan, want_jul):
                    wrong.append("%s | %r taken as %r, true %r: %s" % (label, zone, offs, (want_jan, want_jul), said))
                elif kind == "data" and probe == "none":
                    wrong.append("%s | %r taken where the kit's probe finds no zone data: %s" % (label, zone, said))
                elif not first.startswith("zone %s read " % zone):
                    wrong.append("%s | %r: no line says how it was read: %s" % (label, zone, said))
                taken += 1
                continue
            if r.returncode != 2 or project_md.read_bytes() != pristine:
                wrong.append("%s | %r: neither taken nor refused: %s" % (label, zone, said))
                continue
            must = kind in ("posix", "list") or (kind == "data" and (probe == "date" or (probe == "python" and "/" in zone)))
            if label == UTC_STUB and kind == "posix" and "/" in zone:
                must = False   # test_clock_zone's stand-in reads any TZ holding a slash as UTC, a rule's /2 too: refusing it there is right
            if must:
                wrong.append("%s | %r refused, but it is a zone this computer reads (%s, kit probe: %s): %s" % (label, zone, kind, probe, said))
        counts[label] = "%d taken, %d refused (kit probe: %s)" % (taken, len(PROPERTY) - taken, probe)
    # One rule: on this computer `clock --check` answers as the run did (the setup page asks --check, then runs the clock).
    env = envs[0][1]
    for zone, _, _, kind in PROPERTY:
        if zone == "":
            continue
        run = runs[zone]
        check = subprocess.run([resolve_binary("bash"), str(root / ".uak/bin/clock"), "--check", zone], cwd=str(repo), env=env,
                               capture_output=True, text=True, timeout=60).returncode
        if run != check:
            wrong.append("this computer | %r: the run says %d, --check says %d" % (zone, run, check))
    wrong.sort(key=lambda w: " taken as " not in w)   # a wrong time first: it is what must never happen
    assert not wrong, "%d wrong:\n%s" % (len(wrong), "\n".join(wrong[:40]))
    for label, count in counts.items():
        print("  %s: %d inputs, %s" % (label, len(PROPERTY), count))


DATE_PROBES = ["America/New_York", "America/Mexico_City", "America/Buenos_Aires2", "Etc/GMT+6", "Etc/GMT+13", "Etc/GMT-14", "Foo7",
               "CST6", "CST6CDT", "<-06>6", "UTC-6", "Mexico/Genera"]


def what_date_does_here(root, tmp):
    """Diagnostic, asserts nothing about `date`: what this computer's `date` gives for 12 zones on 1 January and 1 July 2026 (offset and
    name), whether zone data is where libc keeps it, and the kit's own probe. One CI round shows how each system reads a zone."""
    repo, _ = project(tmp)
    script = ('for e in 1767268800 1782907200; do TZ=$1 date -d "@$e" "+%z %Z" 2>/dev/null || TZ=$1 date -r "$e" "+%z %Z" 2>&1; done')
    for zone in DATE_PROBES:
        r = subprocess.run([resolve_binary("bash"), "-c", script, "probe", zone], env=plain_env(), capture_output=True, text=True, timeout=30)
        print("  date %-22s jan/jul: %s" % (zone, " | ".join(r.stdout.split("\n")[:2]).strip() or r.stderr.strip()[:80]))
    seen = [d for d in ("/usr/share/zoneinfo", "/usr/lib/zoneinfo", "/usr/share/lib/zoneinfo", "/etc/zoneinfo")
            if subprocess.run([resolve_binary("bash"), "-c", '[ -f "$1/America/New_York" ]', "probe", d], capture_output=True).returncode == 0]
    print("  zone data files: %s; the kit's probe: %s" % (", ".join(seen) or "none", kit_probe(root, repo, plain_env())))


TESTS = [the_form_accepts_the_zone_the_refusal_names, the_form_refuses_what_the_clock_refuses, the_page_names_tzdata, tzdata_makes_the_zone_work,
         the_three_names_resolve_without_data, the_list_matches_python_data, etc_gmt_resolves_by_arithmetic, the_intake_answers_as_before,
         the_form_shape_is_a_shape, the_page_shows_the_zone_states, what_date_does_here, every_input_is_right_or_refused]


def main():
    parser = argparse.ArgumentParser()   # the CI runner calls every file with `--package <kit>`
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    root = args.package.resolve()
    for key in [k for k in os.environ if k.startswith("UAK_") and k != "UAK_SHOTS"]:
        del os.environ[key]
    failed = ran = skipped = 0
    for test in [t for t in TESTS if not args.case or t.__name__ in args.case]:
        ran += 1
        tmp = Path(tempfile.mkdtemp(prefix="uak-zoneposix-"))
        started = time.monotonic()
        try:
            test(root, tmp)
            print("PASS %s (%.2fs)" % (test.__name__, time.monotonic() - started), flush=True)
        except Skip as why:
            skipped += 1
            print("SKIP %s (%s)" % (test.__name__, why), flush=True)
        except Exception as exc:  # noqa: BLE001
            failed += 1
            print("FAIL %s (%s: %s)" % (test.__name__, type(exc).__name__, str(exc)[:1500]), flush=True)
        finally:
            shutil.rmtree(str(tmp), ignore_errors=True)
    if not ran:
        failed += 1
        print("FAIL no test ran (a file that runs nothing must not pass)")
    print("TEST_SETUP_ZONE_POSIX_RESULT %s failed=%d skipped=%d os=%s" % ("PASS" if not failed else "FAIL", failed, skipped, os.name))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
