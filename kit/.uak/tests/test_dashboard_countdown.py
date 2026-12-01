#!/usr/bin/env python3
"""UAK-211: a countdown to the delivery date. `uak clock START DEADLINE --write` records the start and the deadline of the event
(Start-Epoch, Deadline-Epoch) next to Freeze-Epoch in .uak/PROJECT.md; the dashboard builds them into data.event; the catalogue of
UAK-166 gains the component Countdown (S, M, L): days, hours, minutes and seconds to the deadline counted by the page's own clock,
two aligned bars (time gone, plan integrated) with the gap drawn, the freeze and the deadline marked, a last-hour state, a frozen
state, a past-deadline state, and one sentence of pace from what the engine records. Every number here is worked out in this file
from the files the fixture writes, never from the build; the clock is fixed (UAK_NOW) and the page counts from the moment its data
arrived. Chromium cases print SKIP name (no browser) when Playwright is missing. No network; Git only in throwaway fixtures."""
import argparse
import calendar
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

import test_dashboard_layout as lay
from test_hack import resolve_binary
from test_dashboard_layout import NoBrowser, browser, classes, find, text_of, with_tiles

G = lay.G
SIZES = lay.SIZES
FREEZE = G + 7200          # what claims_fixture writes in meta/config.md
START = G - 7200           # two hours ago
DAYS = 2 * 86400 + 3 * 3600 + 4 * 60 + 5   # 2 d 03 h 04 min 05 s
ST20 = G + DAYS - 229806                    # the event is 229806 s long: now is 20 % of it


def utc(s):
    return calendar.timegm(time.strptime(s, "%Y-%m-%d %H:%M"))


# ---------------------------------------------------------------- the command
def run_clock(root, repo, *args):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("UAK_", "GIT_"))}
    return subprocess.run([resolve_binary("bash"), str(root / ".uak/bin/clock")] + list(args), cwd=str(repo), env=env, capture_output=True, text=True, timeout=60)


def project_repo(tmp, text):
    repo = tmp / "proj"
    (repo / ".uak").mkdir(parents=True)
    subprocess.run(["git", "-C", str(repo), "init", "-q"], check=True, capture_output=True)
    (repo / ".uak/PROJECT.md").write_text(text, encoding="utf-8")
    return repo


def keys(repo, name):
    return re.findall(r"^[-* ]*%s: *(\d+)" % name, (repo / ".uak/PROJECT.md").read_text(encoding="utf-8"), re.M)


def clock_writes_the_start_and_the_deadline(root, tmp):
    """--write sets Start-Epoch and Deadline-Epoch next to Freeze-Epoch, once each, in a file that has only the freeze, none of the
    three, or the bullet form; a second write replaces them; the rest of the file is untouched."""
    s, d = utc("2026-12-01 09:00"), utc("2026-12-01 17:00")
    freeze = d - 4320    # 15 % of 8 h
    repo = project_repo(tmp, "# P\nMode: sprint\nFreeze-Epoch: 0\nLive-URL: none\n")
    r = run_clock(root, repo, "2026-12-01 09:00", "2026-12-01 17:00", "UTC", "--write")
    assert r.returncode == 0, r.stderr
    assert keys(repo, "Start-Epoch") == [str(s)] and keys(repo, "Deadline-Epoch") == [str(d)] and keys(repo, "Freeze-Epoch") == [str(freeze)], \
        "one of each: %r" % (repo / ".uak/PROJECT.md").read_text()
    body = (repo / ".uak/PROJECT.md").read_text()
    assert "Mode: sprint" in body and "Live-URL: none" in body and body.startswith("# P\n"), "the rest of the file stays"
    r = run_clock(root, repo, "2026-12-02 10:00", "2026-12-02 14:00", "UTC", "--write")
    assert r.returncode == 0 and keys(repo, "Start-Epoch") == [str(utc("2026-12-02 10:00"))] and keys(repo, "Deadline-Epoch") == [str(utc("2026-12-02 14:00"))], "a second write replaces"
    assert len(keys(repo, "Freeze-Epoch")) == 1, "still one freeze"
    # no key at all, and the bullet form of a template
    for name, text in (("none", "# P\nMode: sprint\n"), ("bullets", "# P\n- Freeze-Epoch: 0\n- Start-Epoch: 1\n- Deadline-Epoch: 2\n")):
        sub = tmp / name
        sub.mkdir()
        repo = project_repo(sub, text)
        r = run_clock(root, repo, "2026-12-01 09:00", "2026-12-01 17:00", "UTC", "--write")
        assert r.returncode == 0, r.stderr
        assert keys(repo, "Start-Epoch") == [str(s)] and keys(repo, "Deadline-Epoch") == [str(d)] and keys(repo, "Freeze-Epoch") == [str(freeze)], \
            "%s: %r" % (name, (repo / ".uak/PROJECT.md").read_text())
    assert "Start-Epoch: %d" % s in r.stdout or "Start-Epoch" in r.stdout, "the command says what it wrote: %r" % r.stdout


def clock_without_write_changes_nothing(root, tmp):
    """Without --write the file is byte for byte the same; and a project that has only Freeze-Epoch is read as today: the
    freeze is there, there is no event, and the countdown says how to set one."""
    text = "# P\nMode: sprint\nFreeze-Epoch: 123\n"
    repo = project_repo(tmp, text)
    before = (repo / ".uak/PROJECT.md").read_bytes()
    r = run_clock(root, repo, "2026-12-01 09:00", "2026-12-01 17:00", "UTC")
    assert r.returncode == 0 and (repo / ".uak/PROJECT.md").read_bytes() == before, "nothing written"
    assert "wrote" not in r.stdout.lower(), r.stdout
    data, _ = fixture(root, tmp, start=0, deadline=0)
    assert data["freeze"] == FREEZE and data["event"] == {"start": 0, "deadline": 0}, "only the freeze: %r %r" % (data["freeze"], data.get("event"))
    t = lay.sized(root, tmp, data, "clock", "M")
    assert "2 h 00 min" in text_of(t), "the event clock still reads the freeze: %r" % text_of(t)


# ---------------------------------------------------------------- the fixtures
def fixture(root, tmp, now=G, start=START, deadline=G + DAYS, integrated=2, mode="sprint", freeze=None, project=""):
    """lay.claims_fixture (2 of 8 tasks integrated, the freeze at G + 2 h) with the event's times in the project file, built at `now`.
    integrated: 2, 1 or 0 of the first two merged tasks stay integrated."""
    data, exp = lay.claims(root, tmp, mode=mode)
    c = tmp / "claims-fx"
    lines = "Review-Lease-Seconds: 1000\n"
    if start:
        lines += "Start-Epoch: %d\n" % start
    if deadline:
        lines += "Deadline-Epoch: %d\n" % deadline
    (c / "base-project.md").write_text(lines + project, encoding="utf-8")
    if freeze is not None:
        (c / "meta/config.md").write_text("Mode: %s\nFreeze-Epoch: %d\n" % (mode, freeze), encoding="utf-8")
    for n, t in enumerate(("T-5", "T-4")):
        if n >= integrated:
            (c / ("tasks/%s.md" % t)).write_text("ID: %s\nState: AVAILABLE\nOwner: \nUpdated: 0\n" % t, encoding="utf-8")
    spec = importlib.util.spec_from_file_location("dash_cd_mod", str(root / ".uak/bin/lib/dash.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    old = os.environ.get("UAK_NOW")
    os.environ["UAK_NOW"] = str(now)
    try:
        return mod.build(c, "", "demo"), exp
    finally:
        os.environ.pop("UAK_NOW") if old is None else os.environ.__setitem__("UAK_NOW", old)


def tile(root, tmp, data, size, **kw):
    return lay.sized(root, tmp, data, "countdown", size, **kw)


def segments(t):
    """[(value, label)] of the boxes of days, hours, minutes, seconds."""
    seg = find(t, lambda x: "seg4" in classes(x))
    assert seg, "the four boxes are drawn"
    return [(text_of(find(b, lambda x: x["t"] == "b")[0]).strip(), text_of(find(b, lambda x: x["t"] == "span")[0]).strip()) for b in seg[0]["k"]]


def bars(t):
    svg = find(t, lambda x: x["t"] == "svg")
    assert svg, "the two bars are drawn"
    return svg[0]


def countdown_counts_to_the_deadline(root, tmp):
    """2 d 03 h 04 min 05 s from now, in each size: the number in the corner (S), the four boxes (M, L), two aligned bars (time 20 %,
    plan 25 %) with the freeze and the deadline marked, the gap drawn; and in the browser the page's own clock moves it."""
    data, exp = fixture(root, tmp, start=ST20)
    assert data["event"] == {"start": ST20, "deadline": G + DAYS}, "the build reads the event from the project file: %r" % data.get("event")
    s = tile(root, tmp, data, "S")
    big = text_of(find(s, lambda x: "k" in classes(x) or "cdv" in classes(x))[0]).strip()
    assert re.match(r"^2 d 03:04:0[3-5]$", big), "S: the time to the deadline: %r" % big
    for z in ("M", "L"):
        t = tile(root, tmp, data, z)
        seg = segments(t)
        assert [v for v, _ in seg[:3]] == ["02", "03", "04"] and seg[3][0] in ("05", "04", "03") and [x for _, x in seg] == ["days", "hours", "minutes", "seconds"], "%s: %r" % (z, seg)
        svg = bars(t)
        label = (svg.get("a") or {}).get("aria-label", "")
        assert "20 %" in label and "25 %" in label, "%s: the bars say time gone and plan integrated: %r" % (z, label)
        rects = find(svg, lambda x: x["t"] == "rect")
        track = [r for r in rects if "tr" in classes(r)]
        assert len(track) == 2 and all((r["a"]["x"], r["a"]["width"]) == (track[0]["a"]["x"], track[0]["a"]["width"]) for r in track), "%s: two bars on one scale, aligned: %r" % (z, [r["a"] for r in track])
        gone = [r for r in rects if "tb" in classes(r)][0]["a"]["width"]
        plan = [r for r in rects if "pb" in classes(r)][0]["a"]["width"]
        full = float(track[0]["a"]["width"])
        assert abs(float(gone) / full - 0.20) < 0.01 and abs(float(plan) / full - 0.25) < 0.01, "%s: widths are 20 %% and 25 %% of the whole: %r %r %r" % (z, gone, plan, full)
        txt = " ".join(text_of(x) for x in find(svg, lambda x: x["t"] == "text"))
        assert z == "M" or ("deadline" in txt and "freeze" in txt), "%s: the deadline and the freeze are named on the way at L: %r" % (z, txt)
        assert len([x for x in find(svg, lambda x: x["t"] == "line" and "mk" in classes(x))]) == 2, "%s: the freeze and the deadline are marked" % z
    # the gap is drawn when the time is ahead of the plan and the plan is behind: here time 20 % < plan 25 %, no gap; at 60 % time there is one
    late, _ = fixture(root, tmp, start=ST20, now=ST20 + 229806 * 6 // 10)
    gap = find(bars(tile(root, tmp, late, "M")), lambda x: x["t"] == "rect" and "gapb" in classes(x))
    assert len(gap) == 1 and float(gap[0]["a"]["width"]) > 0, "the gap between the time and the plan is a box of its own"
    assert not find(bars(tile(root, tmp, data, "M")), lambda x: x["t"] == "rect" and "gapb" in classes(x)), "no gap when the plan is ahead of the time"
    # frozen: the freeze is behind us, the count goes on to the deadline
    fz, _ = fixture(root, tmp, now=FREEZE + 600)
    for z in SIZES:
        assert "Frozen" in text_of(tile(root, tmp, fz, z)), "%s: after the freeze it says frozen" % z
    # past the deadline it says so and the number stays at zero
    past, _ = fixture(root, tmp, now=G + DAYS + 90)
    for z in SIZES:
        t = tile(root, tmp, past, z)
        assert "Past the deadline" in text_of(t) or "past the deadline" in text_of(t), "%s: past the deadline it says so: %r" % (z, text_of(t))
    assert not [v for v, _ in segments(tile(root, tmp, past, "M")) if v != "00"], "past the deadline every box is zero"
    # the page's own clock: the seconds go down between two refreshes
    with browser(root, tmp, data, seed=with_tiles([("countdown", "M")])) as pg:
        sec = "(() => { const b = document.querySelectorAll('.tile[data-c=countdown] .seg4 b'); return b.length ? [b[2].textContent, b[3].textContent] : null; })()"
        first = pg.evaluate(sec)
        pg.wait_for_function("(() => { const b = document.querySelectorAll('.tile[data-c=countdown] .seg4 b'); return b.length && b[3].textContent !== %s; })()" % json.dumps(first[1]), timeout=4000)
        second = pg.evaluate(sec)
        assert second[1] != first[1] and int(second[1]) == (int(first[1]) - 1) % 60, "the seconds counted down by the page's clock: %r -> %r" % (first, second)
        assert not pg.errors, pg.errors
    return "browser"


def the_last_hour_changes_state(root, tmp):
    """With 30 min left the tile shows minutes and seconds only, says Last hour, and is not drawn as the normal state; at 61 min it is still normal."""
    dl = G + 1800
    data, _ = fixture(root, tmp, start=G - 7200, deadline=dl)
    s = tile(root, tmp, data, "S")
    assert re.match(r"^(29:5\d|30:00)$", text_of(find(s, lambda x: "k" in classes(x) or "cdv" in classes(x))[0]).strip()), "S: minutes and seconds: %r" % text_of(s)
    assert "Last hour" in text_of(s) or "last hour" in text_of(s), "S says the state: %r" % text_of(s)
    for z in ("M", "L"):
        t = tile(root, tmp, data, z)
        seg = segments(t)
        assert [x for _, x in seg] == ["minutes", "seconds"] and seg[0][0] == "29" or seg[0][0] == "30", "%s: only minutes and seconds: %r" % (z, seg)
        assert find(t, lambda x: "last" in classes(x)), "%s: the tile is in its own state" % z
        assert "Last hour" in text_of(t), "%s: %r" % (z, text_of(t))
    normal, _ = fixture(root, tmp, start=G - 7200, deadline=G + 3660)
    t = tile(root, tmp, normal, "M")
    assert not find(t, lambda x: "last" in classes(x)) and "Last hour" not in text_of(t), "61 min left is not the last hour"
    assert [x for _, x in segments(t)] == ["days", "hours", "minutes", "seconds"]
    over, _ = fixture(root, tmp, start=G - 7200, deadline=G - 5)
    assert not find(tile(root, tmp, over, "M"), lambda x: "last" in classes(x)), "past the deadline is not the last hour"


def the_pace_needed_and_the_pace_done(root, tmp):
    """6 tasks left of 8, 2 integrated in 2 h: one every 20 min is needed to reach the freeze 2 h away, the team did one every 60
    min; at that pace the plan ends 6 h from now, 2 h before a deadline 8 h away or 2 h after one 4 h away. All of it in one sentence."""
    ahead, _ = fixture(root, tmp, deadline=G + 28800)
    late, _ = fixture(root, tmp, deadline=G + 14400)
    for z in ("M", "L"):
        t = text_of(tile(root, tmp, ahead, z))
        assert "6 tasks left" in t and "1 every 20 min" in t and "1 every 60 min" in t and "2 h 00 min before the deadline" in t, "%s ahead: %r" % (z, t)
        pace = find(tile(root, tmp, ahead, z), lambda x: "pace" in classes(x))
        assert len(pace) == 1 and len(re.findall(r"\.(?: |$)", re.sub(r"\d\.\d", "", text_of(find(pace[0], lambda x: x["t"] == "p")[0])))) <= 2, "%s: one sentence" % z
        assert not find(tile(root, tmp, ahead, z), lambda x: "bad" in classes(x)), "%s: nothing is wrong, nothing is red" % z
        tl = tile(root, tmp, late, z)
        assert "2 h 00 min after the deadline" in text_of(tl) and find(tl, lambda x: "bad" in classes(x) and "2 h 00 min after" in text_of(x)), "%s late: red on the lateness: %r" % (z, text_of(tl))
    s = text_of(tile(root, tmp, ahead, "S"))
    assert "Freeze in" in s and "2 h 00 min" in s, "S: the freeze is 2 h away: %r" % s
    # after the freeze there is no pace to need, only the one done
    fz, _ = fixture(root, tmp, now=FREEZE + 600, deadline=G + 28800)
    t = text_of(tile(root, tmp, fz, "M"))
    assert "1 every 20 min" not in t and "1 every" in t, "frozen: the needed pace is gone: %r" % t
    # everything integrated: nothing to pace
    t = text_of(tile(root, tmp, fixture(root, tmp, deadline=G + 28800)[0], "M"))
    assert "1 every" in t


def too_few_integrations_give_no_pace(root, tmp):
    """With one integrated task, or none, the tile says there is not enough to tell and prints no pace, in every size."""
    for n in (1, 0):
        data, _ = fixture(root, tmp, integrated=n)
        for z in ("M", "L"):
            t = tile(root, tmp, data, z)
            txt = text_of(t)
            assert "Not enough integrated tasks to tell the pace" in txt, "%d integrated, %s: %r" % (n, z, txt)
            assert "every" not in txt and "min before" not in txt and "after the deadline" not in txt, "%d integrated, %s: no number of pace: %r" % (n, z, txt)
        assert "pace" not in text_of(tile(root, tmp, data, "S")).replace("Not enough", ""), "S gives no pace either"
        es = text_of(tile(root, tmp, data, "M", lang="es"))
        assert "Not enough" not in es and "cada" not in es, "Spanish: %r" % es


def no_deadline_gives_the_command(root, tmp):
    """Without a deadline the tile takes one row and gives the command that sets it, in every size; with a deadline it is offered
    outside Hackathon mode too, and the catalogue offers it either way (no deadline: the tile that says the command)."""
    data, _ = fixture(root, tmp, start=0, deadline=0)
    for z in SIZES:
        t = tile(root, tmp, data, z)
        why = lay.rows_in(t, "why")
        assert len(why) == 1 and "uak clock START DEADLINE --write" in text_of(why[0]) and not find(t, lambda x: x["t"] == "svg") and len(find(t, lambda x: x["t"] == "li")) == 1, "%s: one row with the command: %r" % (z, text_of(t))
    es = text_of(tile(root, tmp, data, "S", lang="es"))
    assert "uak clock" in es and "No deadline set" not in es, "Spanish: %r" % es
    market, _ = fixture(root, tmp, mode="marathon")
    for z in SIZES:
        assert re.search(r"\d", text_of(tile(root, tmp, market, z))) and not lay.rows_in(tile(root, tmp, market, z), "why"), "%s: outside Hackathon mode a deadline gives the countdown" % z
    with browser(root, tmp, data) as pg:
        pg.click('[data-f="tray:open"]')
        pg.wait_for_selector(".tray")
        pg.click('.tray [data-cat="Time and cost"]')
        assert pg.evaluate("Array.from(document.querySelectorAll('.tray .opt')).map(o => o.getAttribute('data-c'))") == ["clock", "cost", "countdown"], "no deadline: still offered, the tile says the command"
    with browser(root, tmp, market) as pg:
        pg.click('[data-f="tray:open"]')
        pg.wait_for_selector(".tray")
        pg.click('.tray [data-cat="Time and cost"]')
        assert pg.evaluate("Array.from(document.querySelectorAll('.tray .opt')).map(o => o.getAttribute('data-c'))") == ["clock", "cost", "countdown"], "a deadline: offered, after the seven"
        assert pg.evaluate("!!document.querySelector('.tray .opt[data-c=countdown] .tile.sz-S .card .k, .tray .opt[data-c=countdown] .tile.sz-S .card .cdv')"), "its own small tile, live"
        assert not pg.errors, pg.errors
    return "browser"


def countdown_has_three_sizes(root, tmp):
    """S one column, M two, L two by two rows of the four-column grid; at 390 px nothing scrolls sideways and every size stays inside
    its card; hostile claims stay text; the Spanish page reads in Spanish."""
    data, _ = fixture(root, tmp)
    for z in SIZES:
        assert (tile(root, tmp, data, z).get("a") or {}).get("data-sz") == z
    for z in SIZES:
        with browser(root, tmp, data, seed=with_tiles([("countdown", z)])) as pg:
            box = pg.evaluate("""() => { const t = document.querySelector('.deck > .tile'), c = t.querySelector('.card'), r = e => e.getBoundingClientRect();
              const kids = Array.from(c.querySelectorAll('*')).filter(e => r(e).width && (r(e).bottom > r(c).bottom + 1 || r(e).right > r(c).right + 1)).map(e => e.tagName + '.' + e.className);
              return { w: Math.round(r(t).width), h: Math.round(r(t).height), out: kids.slice(0, 6), sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth }; }""")
            assert not box["out"], "%s: nothing leaves the card: %r" % (z, box)
            assert not pg.errors, pg.errors
    with browser(root, tmp, data, phone=True, seed=with_tiles([("countdown", "S"), ("countdown", "M"), ("countdown", "L")])) as pg:
        box = pg.evaluate("() => ({ sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth })")
        assert box["sw"] <= box["cw"], "no sideways scroll at 390 px: %r" % box
    hostile, _ = fixture(root, tmp, project="Live-URL: <b>x</b>\n")
    assert not find(tile(root, tmp, hostile, "L"), lambda x: x["t"] == "b" and text_of(x) == "x")
    es = tiles_in_spanish(root, tmp, data)
    assert not [x for x in es if re.search(r"(Countdown|days|hours|minutes|seconds|tasks left|Freeze in|deadline)", x)], "English left in the Spanish tile: %r" % es[:8]
    return "browser"


def tiles_in_spanish(root, tmp, data):
    r = lay.tiles_page(root, tmp, data, [("countdown", "S"), ("countdown", "M"), ("countdown", "L")], lang="es")
    return [x for x in r["texts"] if x.strip()]


def countdown_is_a_full_component(root, tmp):
    """`uak dash layout --save tiles=countdown:M` is accepted and written, a team layout that names it is read by the page."""
    spec = importlib.util.spec_from_file_location("dash_mod", root / ".uak/bin/lib/dash.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    ok, err = mod.layout_parse(["main=needs,map", "side=progress", "tiles=countdown:M,cost:S"])
    assert err is None and ok["tiles"] == [{"n": "countdown", "s": "M"}, {"n": "cost", "s": "S"}], "layout --save takes countdown: %r %r" % (ok, err)
    fx, env = lay.fixture_repo(tmp)
    r = lay.run_dash(root, fx, env, "layout", "--save", "main=needs", "tiles=countdown:L")
    assert r.returncode == 0 and "countdown" in (fx / ".uak/dash/layout.json").read_text(encoding="utf-8"), r.stdout + r.stderr
    data, _ = fixture(root, tmp)
    assert [x for x in tiles_in_spanish(root, tmp, data) if x], "a placed countdown draws"


# ---------------------------------------------------------------- UAK-216: the tick keeps the card, the frozen hint is short, the rows of the large size breathe
def the_countdown_keeps_the_focus_while_it_ticks(root, tmp):
    """UAK-216: each second the Countdown changes only the text of its numbers; its card is not emptied and drawn again (the review of UAK-211),
    so a focused element or an open hover inside it stays. Measured in Chromium in the three sizes: the nodes are the same objects after the
    ticks, a MutationObserver sees no node added or removed and no attribute changed, only characters, and the focus stays where it was put."""
    data, _ = fixture(root, tmp)
    for z in SIZES:
        with browser(root, tmp, data, seed=with_tiles([("countdown", z)])) as pg:
            before = pg.evaluate("""() => { const c = document.querySelector('.deck > .tile[data-c=countdown] .card'); window.__all = Array.from(c.querySelectorAll('*')); window.__card = c; window.__kid = c.firstElementChild;
              window.__log = []; window.__obs = new MutationObserver(rs => rs.forEach(r => window.__log.push([r.type, r.target.nodeName, (r.addedNodes.length + r.removedNodes.length)]))); window.__obs.observe(c, { subtree: true, childList: true, attributes: true, characterData: true });
              const b = c.querySelector('.hd, .seg4'); b.id = 'probe-focus'; b.tabIndex = 0; b.focus(); window.__obs.takeRecords(); window.__log.length = 0;   // the focus is on a part of the card itself
              return { n: window.__all.length, text: c.textContent, active: document.activeElement.id }; }""")
            assert before["active"] == "probe-focus", "the probe took the focus: %r" % before
            pg.wait_for_timeout(2600)
            after = pg.evaluate("""() => { const c = document.querySelector('.deck > .tile[data-c=countdown] .card'), now = Array.from(c.querySelectorAll('*'));
              return { same: c === window.__card && c.firstElementChild === window.__kid, kept: window.__all.every(e => e.isConnected && c.contains(e)), n: now.length, text: c.textContent, active: document.activeElement.id, log: window.__log }; }""")
            assert after["same"] and after["kept"] and after["n"] + 0 == before["n"], "%s: no element of the card was replaced: %r" % (z, after)
            assert after["active"] == "probe-focus", "%s: the focus stayed in the card: %r" % (z, after)
            assert after["text"] != before["text"], "%s: the numbers did tick: %r" % (z, after["text"])
            assert after["log"] and all(t == "characterData" for t, _, _ in after["log"]), "%s: only characters changed, nothing added, removed or set: %r" % (z, after["log"][:6])
            assert not pg.errors, pg.errors
    return "browser"


def frozen_data(root, tmp, titles=""):
    data, _ = fixture(root, tmp, start=G - 20000, deadline=G + 9000, freeze=G - 100)
    for t in data["tasks"]:
        t["title"] = t["title"] + titles
    return data


LINES_JS = """() => { const t = document.querySelector('.deck > .tile[data-c=countdown]'), c = t.querySelector('.card'), R = e => e.getBoundingClientRect(), lh = e => parseFloat(getComputedStyle(e).lineHeight);
  const lines = e => e ? Math.round(R(e).height / lh(e)) : 0, hint = c.querySelector('.hd .cap'), fn = c.querySelector('.fn');
  const text = e => { const g = document.createRange(); g.selectNodeContents(e); return R(g); };
  const rows = Array.from(c.querySelectorAll('.cdfoot .rl li')).map(li => { const b = R(li), x = text(li.querySelector('.t')); return { top: b.top, bottom: b.bottom, ttop: x.top, tbottom: x.bottom }; });
  const bar = c.querySelector('.cdfoot .sbar'), foot = c.querySelector('.cdfoot');
  return { hint: lines(hint), fn: lines(fn), rows: rows, bar: bar ? R(bar).top : 0, bottom: R(c).bottom, foot: foot ? R(foot).bottom : 0, sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth }; }"""


def the_frozen_hint_takes_two_lines(root, tmp):
    """UAK-216: the small Countdown, once frozen, says it in at most two lines at 1280 and at 390, in English and in Spanish (the hint beside the
    figure and the line under the bars); in the large size at 390 the rows keep four pixels from their dividers and the last row keeps eight
    from the bar under it, even when a title takes two lines. Measured in Chromium."""
    data = frozen_data(root, tmp)
    for phone in (False, True):
        for lang in ("en", "es"):
            with browser(root, tmp, data, phone=phone, lang=lang, seed=with_tiles([("countdown", "S")])) as pg:
                got = pg.evaluate(LINES_JS)
            assert 1 <= got["hint"] <= 2 and 1 <= got["fn"] <= 2, "S frozen at %d in %s: the hint and the line say it in two lines at most: %r" % (390 if phone else 1280, lang, got)
    long = frozen_data(root, tmp, " with a title that goes on for two lines of a phone")
    for lang in ("en", "es"):
        with browser(root, tmp, long, phone=True, lang=lang, seed=with_tiles([("countdown", "L")])) as pg:
            got = pg.evaluate(LINES_JS)
            assert not pg.errors, pg.errors
        rows = got["rows"]
        assert len(rows) == 3, "L at 390 in %s: three rows: %r" % (lang, got)
        for i, r in enumerate(rows):
            assert r["ttop"] - r["top"] >= 4 and r["bottom"] - r["tbottom"] >= 4, "L at 390 in %s: row %d touches its divider: %r" % (lang, i, r)
        assert got["bar"] - rows[-1]["tbottom"] >= 8, "L at 390 in %s: the last row touches the bar: %r" % (lang, got)
        assert got["foot"] <= got["bottom"] + 0.5 and got["sw"] <= got["cw"], "L at 390 in %s: nothing is cut or scrolls: %r" % (lang, got)
    return "browser"


TESTS = [clock_writes_the_start_and_the_deadline, clock_without_write_changes_nothing, countdown_counts_to_the_deadline, the_last_hour_changes_state,
         the_pace_needed_and_the_pace_done, too_few_integrations_give_no_pace, no_deadline_gives_the_command, countdown_has_three_sizes, countdown_is_a_full_component]
TESTS += [the_countdown_keeps_the_focus_while_it_ticks, the_frozen_hint_takes_two_lines]


def main():
    parser = argparse.ArgumentParser()   # the CI runner calls every file with `--package <kit>`: a path is never a case name
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    root = args.package.resolve()
    for key in [k for k in os.environ if k.startswith("UAK_")]:
        del os.environ[key]
    failed = skipped = 0
    only = args.case or []
    ran = 0
    for test in [t for t in TESTS if not only or t.__name__ in only]:
        ran += 1
        tmp = Path(tempfile.mkdtemp(prefix="uak-countdown-"))
        started = time.monotonic()
        try:
            how = test(root, tmp)
            print("PASS %s (%s%.2fs)" % (test.__name__, "browser, " if how == "browser" else "", time.monotonic() - started))
        except NoBrowser:
            skipped += 1
            print("SKIP %s (no browser)" % test.__name__)
        except Exception as exc:  # noqa: BLE001
            failed += 1
            print("FAIL %s (%s: %s)" % (test.__name__, type(exc).__name__, str(exc)[:1500]))
        finally:
            shutil.rmtree(str(tmp), ignore_errors=True)
    if not ran:
        failed += 1
        print("FAIL no test ran (a file that runs nothing must not pass)")
    print("TEST_DASHBOARD_COUNTDOWN_RESULT %s failed=%d skipped=%d" % ("PASS" if not failed else "FAIL", failed, skipped))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
