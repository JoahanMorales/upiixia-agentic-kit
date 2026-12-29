#!/usr/bin/env python3
"""UAK-390: the intake takes the zones the schedule form takes, and the clock's refusal reads in Spanish on the Spanish page.
Since UAK-296 the form takes a POSIX zone (CST6, the shape the clock tells a person without zone data to type) and a one-word
IANA name (Japan, Iceland); the intake, which reads a pasted schedule, still took only UTC and Area/Place, so the same zone was
dropped from the proposal. And the clock's refusal reached the Spanish page in English behind a Spanish first half.
The refusals are the clock's own, asked here on a computer with no zone data (test_clock_zone.hidden_env), and the Spanish is
what workspace.js's own t() gives them under node; without node the same patterns are read as test_setup_language does."""
import argparse
import contextlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_clock_zero_offset import zone as write_zone  # noqa: E402
from test_clock_zone import project, python_lacks_data  # noqa: E402
from test_setup_zone_posix import load_setup, no_zone_data  # noqa: E402

DOCUMENT = "Schedule: the event runs in the zone ZONE, from 5 December 09:00 to 6 December 17:00 and nothing else."
SHOWN = "The schedule could not be set: %s"   # what setup.py puts before the clock's sentence
# Words only the English refusal has; the zone and the POSIX examples are values and stay.
ENGLISH = re.compile(r"\b(the|time|zone|cannot|resolved|computer|every|would|wrong|offset|Pass|instead|counts|hours|west|"
                     r"applies|Nothing|computed|written|also|works|once|Python has|then|try|again|refused|gives|name)\b")
NODE = r"""
const vm = require("vm"), fs = require("fs");
const input = JSON.parse(fs.readFileSync(0, "utf8"));
const ctx = {navigator: {language: "es"}, console: console,
             localStorage: {getItem: function () { return "es"; }, setItem: function () {}}};
ctx.window = ctx;
vm.createContext(ctx);
vm.runInContext(input.source, ctx);
process.stdout.write(JSON.stringify(input.texts.map(function (t) { return ctx.UAKWorkspace.t(t); })));
"""


# A `date` that knows the two zones of own_zone_data. Some dates ignore TZDIR (macOS, Git Bash), so the clock's bash reads this first
# (BASH_ENV), the same on every computer; the real date does the arithmetic.
DATE = """date() {
  local actual=${TZ:-}
  case "$actual" in Iceland) actual=GMT0;; Japan) actual=JST-9;; esac
  TZ=$actual command date "$@"
}
"""


@contextlib.contextmanager
def own_zone_data(tmp):
    """This process and what it starts see a computer whose zone data is one folder with Japan and Iceland. Ubuntu 24.04 and later keep
    the two in tzdata-legacy, which CI's Linux does not have, so the computer's own data would prove nothing there."""
    write_zone(tmp, "Iceland", 0, "GMT")
    write_zone(tmp, "Japan", 32400, "JST")
    (tmp / "date.sh").write_bytes(DATE.encode())
    saved = dict(os.environ)
    os.environ.update(TZDIR=(tmp / "zones").as_posix(), BASH_ENV=(tmp / "date.sh").as_posix())
    try:
        yield
    finally:
        os.environ.clear()
        os.environ.update(saved)


def expect(ok, what):
    if not ok:
        raise AssertionError(what)


def load_planning(root):
    spec = importlib.util.spec_from_file_location("intakezone_planning", str(root / ".uak/bin/lib/planning.py"))
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def kept(planning, zone, zone_ok=None):
    """The zone the intake proposes for a document that names ZONE, or None."""
    text = DOCUMENT.replace("ZONE", zone)
    answer = {"fields": {"zone": {"value": zone, "source": text}}}
    field = planning.intake_proposal("schedule", answer, text, zone_ok)["zone"]
    return field and field["value"]


def spanish(root, texts):
    """What the Spanish page shows for each text."""
    source = (root / ".uak/bin/lib/workspace.js").read_text(encoding="utf-8")
    node = shutil.which("node")
    if node:
        done = subprocess.run([node, "-e", NODE], input=json.dumps({"source": source, "texts": texts}), capture_output=True,
                              text=True, encoding="utf-8", timeout=60)
        expect(done.returncode == 0, "workspace.js runs under node: %s" % done.stderr[-800:])
        return json.loads(done.stdout)
    print("  note: no node here; the NOTES patterns are read instead")
    rows = re.search(r"var NOTES = (\[[\s\S]*?\n  \]);", source)
    expect(rows, "workspace.js defines NOTES")
    rows, out = json.loads(re.sub(r",\s*\]", "]", rows.group(1))), []
    for text in texts:
        hit = next(((re.fullmatch(p, text), es) for p, es in rows if re.fullmatch(p, text)), None)
        out.append(re.sub(r"\$(\d)", lambda d: hit[0].group(int(d.group(1))) or "", hit[1]) if hit else text)
    return out


def the_intake_takes_a_posix_zone(root, tmp):
    """CST6 and the other shapes the clock's refusal prints are kept as written, on a computer with zone data and without; what the
    clock refuses is dropped, as in the form. The two patterns are one text, so they cannot part again unseen."""
    planning, setup = load_planning(root), load_setup(root)
    expect(planning.INTAKE_ZONE.pattern == setup.TIME_ZONE.pattern and planning.INTAKE_ZONE.flags == setup.TIME_ZONE.flags,
           "the intake's pattern is the form's: %r" % planning.INTAKE_ZONE.pattern)
    _repo, empty = project(tmp)
    zones = ("CST6", "CST6CDT,M3.2.0,M11.1.0", "IST-5:30", "<+03>-3")
    for zone in zones:
        expect(kept(planning, zone, setup.real_zone) == zone, "%s: the intake keeps it: %r" % (zone, kept(planning, zone, setup.real_zone)))
    with no_zone_data(empty):
        for zone in zones:
            expect(kept(planning, zone, setup.real_zone) == zone, "%s, no zone data: the intake keeps it" % zone)
        for zone in ("UTC-6", "Narnia/Lamp", "x; rm -rf ~", "-x", "CST6 ", "CST99"):
            expect(kept(planning, zone, setup.real_zone) == (zone.strip() if setup.real_zone(zone.strip()) else None),
                   "%r: the intake answers as the form: %r" % (zone, kept(planning, zone, setup.real_zone)))
        expect(kept(planning, "UTC-6", setup.real_zone) is None and kept(planning, "Narnia/Lamp", setup.real_zone) is None,
               "a zone the clock refuses is dropped")
    # The form takes up to 80 characters; the longest names with their own change hours pass 60. And the tool is asked for them.
    long_zone = "<+1030>-10:30:00<+11>-11:00:00,M10.1.0/02:00:00,M4.1.0/02:00:00"
    expect(len(long_zone) > 60 and setup.TIME_ZONE.fullmatch(long_zone) and kept(planning, long_zone) == long_zone,
           "a zone of %d characters: %r" % (len(long_zone), kept(planning, long_zone)))
    expect("POSIX zone such as CST6" in planning.intake_prompt("schedule"), "the tool is asked for a POSIX zone too")
    expect(kept(planning, "x; rm -rf ~") is None and kept(planning, "-x") is None, "the shape alone refuses what is no zone")


def the_intake_takes_a_single_word_zone(root, tmp):
    """Japan, Iceland and GMT: names with no slash. The shape lets them through and the clock decides: with zone data that has them they
    are kept, a word that is no zone is not, and on this computer, whatever its data, the intake answers as the form."""
    planning, setup = load_planning(root), load_setup(root)
    names = ("Japan", "Iceland", "GMT", "UTC", "America/Mexico_City")
    here = 0
    for zone in names:
        expect(kept(planning, zone) == zone, "%s: the shape is a zone's: %r" % (zone, kept(planning, zone)))
        want = zone if setup.real_zone(zone) else None
        here += bool(want)
        expect(kept(planning, zone, setup.real_zone) == want, "%s: as the form on this computer: %r, form %r" % (
            zone, kept(planning, zone, setup.real_zone), want))
    real = ("Japan", "Iceland")
    with own_zone_data(tmp):
        for zone in real:
            why = []
            expect(setup.real_zone(zone, why), "%s: the clock resolves it from the folder's data: %r" % (zone, why))
            expect(kept(planning, zone, setup.real_zone) == zone, "%s: the intake keeps it: %r" % (zone, kept(planning, zone, setup.real_zone)))
        expect(kept(planning, "Turtle", setup.real_zone) is None, "Turtle: a word the folder does not have is dropped")
    return "%d single-word names resolved by the clock from a folder with their data and kept, 1 dropped; %d names as the form on this " \
           "computer, %d of them real here" % (len(real), len(names), here)


def the_clock_refusal_reads_in_spanish(root, tmp):
    """The clock's own refusals, as the page gets them: a zone nobody can resolve (with and without the pip line) and a POSIX
    zone that reads as its opposite. The zone and every value to type stay as written."""
    setup = load_setup(root)
    _repo, empty = project(tmp)
    seen = []
    with no_zone_data(empty):
        # Turtle, Monitor: a word the page has a translation for must still be shown as the zone that was typed.
        for zone, words in (("Narnia/Lamp", "cannot be resolved"), ("Turtle", "cannot be resolved"), ("Dashboard", "cannot be resolved"),
                            ("UTC-6", "is refused"), ("America/New_York", "cannot be resolved")):
            if zone == "America/New_York" and not python_lacks_data(zone):
                print("  note: Python has the data of %s here, so there is no refusal" % zone)
                continue
            why = []
            expect(not setup.real_zone(zone, why) and why and words in why[0], "%s: the clock refuses it: %r" % (zone, why))
            expect(("pip install tzdata" in why[0]) == ("/" in zone), "%s: the pip line only for a real place's name: %r" % (zone, why[0]))
            seen.append((zone, SHOWN % why[0]))
    for (zone, english), shown in zip(seen, spanish(root, [text for _z, text in seen])):
        expect(shown != english and shown.startswith("No se pudo fijar el horario: "), "%s: it has Spanish: %r" % (zone, shown))
        expect("la zona horaria '%s' " % zone in shown, "%s: the zone is shown as written: %r" % (zone, shown))
        rest = shown.replace("'%s'" % zone, "").replace("https://docs.python.org/3/library/zoneinfo.html#data-sources", "")
        found = ENGLISH.search(rest)
        expect(not found, "%s: no English is left (%r): %r" % (zone, found and found.group(0), shown))
        for value in ("CST6", "IST-5:30", "CST6CDT,M3.2.0,M11.1.0", "<+03>-3", "pip install tzdata",
                      "https://docs.python.org/3/library/zoneinfo.html#data-sources"):
            expect((value in shown) == (value in english), "%s: %s is kept when the clock says it: %r" % (zone, value, shown))
        print("  %s: %s" % (zone, shown[:120]))


TESTS = [the_intake_takes_a_posix_zone, the_intake_takes_a_single_word_zone, the_clock_refusal_reads_in_spanish]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    for key in [k for k in os.environ if k.startswith("UAK_")]:
        del os.environ[key]
    failed = ran = 0
    for test in [t for t in TESTS if not args.case or t.__name__ in args.case]:
        ran += 1
        started = time.monotonic()
        with tempfile.TemporaryDirectory(prefix="uak-intakezone-") as tmp:
            try:
                said = test(args.package.resolve(), Path(tmp))
                print("PASS %s (%s%.2fs)" % (test.__name__, said + ", " if said else "", time.monotonic() - started), flush=True)
            except Exception as exc:  # noqa: BLE001
                failed += 1
                print("FAIL %s (%s: %s)" % (test.__name__, type(exc).__name__, str(exc)[:1500]), flush=True)
    if not ran:
        failed += 1
        print("FAIL no test ran")
    print("INTAKE_ZONE_FORM_RESULT %s failed=%d" % ("PASS" if not failed else "FAIL", failed))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
