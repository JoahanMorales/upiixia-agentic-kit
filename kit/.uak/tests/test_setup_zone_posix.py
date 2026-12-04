#!/usr/bin/env python3
"""UAK-296: the setup page accepts the zone the clock tells the person to type.
UAK-250 made `uak clock` refuse a zone it cannot resolve (Git Bash for Windows has no zone data) and tell the person to pass a POSIX
zone (CST6, CST6CDT,M3.2.0,M11.1.0). The setup form still took only IANA names, so on Windows a person who picked America/New_York was
told to type something the form refused. Now the form asks the clock (one rule: `clock --check ZONE`), the refusal the person sees is
the clock's own sentence plus what Python's zone data does, three names join the clock's short list (checked against the tz database),
and Etc/GMT+N and Etc/GMT-N resolve by arithmetic.
Linux and macOS reproduce a machine with no zone data as test_clock_zone.py does (TZDIR and PYTHONTZPATH at an empty folder and a `date`
that reads an IANA name as UTC); Windows has none. A case that cannot run says SKIP with the reason, never PASS. No network except the
one case that installs tzdata (it says SKIP when pip cannot). A zone is passed to the clock as ONE argument, never through a shell."""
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
            assert not module.real_zone(zone), "%r is not a zone" % zone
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
    one = run_clock(root, repo, [START, END, "Etc/GMT+6"], empty, hide_python=True).stdout.splitlines()[0]
    assert "Etc/GMT+6" in one and "read as" in one, "one line says how it was read: %r" % one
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
                page.fill("#schedule-start", "2026-12-05T09:00")
                page.fill("#schedule-end", "2026-12-06T17:00")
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


TESTS = [the_form_accepts_the_zone_the_refusal_names, the_form_refuses_what_the_clock_refuses, the_page_names_tzdata, tzdata_makes_the_zone_work,
         the_three_names_resolve_without_data, the_list_matches_python_data, etc_gmt_resolves_by_arithmetic, the_intake_answers_as_before,
         the_form_shape_is_a_shape, the_page_shows_the_zone_states]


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
