#!/usr/bin/env python3
"""UAK-167: a component can be a spec, a small JSON file; and every component can be given a look from closed lists.

A spec names a source of the dashboard's data, a filter, a grouping, an order, a maximum, the fields to show and one of the page's own
marks. dash.py (`uak dash widget`) and the page validate it against the same schema and agree on every sentence; the page draws it with the
existing marks in the chrome of every component, in three sizes. It never runs code, never makes a request, and its text is written as text.
The look (an accent, parts shown or hidden) is recorded in the layout as `look`, and an old layout reads as it did.

Browser cases run in Chromium (Playwright) and print `PASS name (browser, ...)`; without a browser they print `SKIP name (no browser)`,
counted in the result line. A run of no case fails."""
import argparse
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

from test_hack import resolve_binary
import test_dashboard_layout as lay
from test_dashboard_layout import NoBrowser, browser, find, text_of, with_tiles

STATE = {"n": 0}
MARKS = ["number", "rows", "column", "lane", "fan", "line", "lollipop", "bars", "matrix", "curve"]
ACCENTS = ["ink", "violet"]
PARTS = ["title", "sentence", "legend", "rows", "link"]
SOURCES = ["tasks", "agents", "reviews", "moves", "messages", "tokens", "merges", "checks", "deploy"]


def expect(cond, msg):
    if not cond:
        raise AssertionError(msg)


def load(root):
    STATE["n"] += 1
    spec = importlib.util.spec_from_file_location("dash_spec_%d" % STATE["n"], str(root / ".uak/bin/lib/dash.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    expect(all(hasattr(mod, n) for n in ("spec_check", "spec_rows", "specs_collect", "widget_main", "SPEC_ACCENTS", "SPEC_PARTS")), "dash.py has the spec functions")
    return mod


# ---------------------------------------------------------------- the specs
def S(name, source, mark, **kw):
    return dict({"v": 1, "name": name, "title": name.replace("-", " ").capitalize(), "source": source, "mark": mark}, **kw)


GOOD = [
    S("by-state", "tasks", "bars", group="state", order="count", desc=True, fields=["state", "count"], value="count"),
    S("open-work", "tasks", "lollipop", where=[{"field": "state", "op": "not", "value": "INTEGRATED"}], order="age", desc=True, max=5, fields=["id", "title", "age"], value="age"),
    S("agent-load", "agents", "column", order="tasks", desc=True, max=4, fields=["name", "status", "tasks"], value="tasks"),
    S("how-many", "tasks", "number", where=[{"field": "state", "op": "is", "value": "REVIEW"}]),
    S("task-list", "tasks", "rows", max=6),
    S("who-spoke", "messages", "lane", max=4, fields=["from", "kind", "age"], value="age"),
    S("blocked-by", "tasks", "fan", where=[{"field": "state", "op": "is", "value": "AVAILABLE"}], max=5, fields=["id", "title"]),
    S("merge-times", "merges", "line", max=8, fields=["id", "owner", "age"], value="age"),
    S("has-fields", "tasks", "matrix", max=5, fields=["id", "owner", "priority"]),
    S("token-curve", "tokens", "curve", order="tokens", desc=True, max=8, fields=["name", "tokens"], value="tokens"),
]

BAD = [   # (spec or raw text, a word the sentence must contain)
    (dict(GOOD[0], script="alert(1)"), "script"),
    (dict(GOOD[0], url="https://example.com/x.js"), "url"),
    (dict(GOOD[0], onclick="x()"), "onclick"),
    (dict(GOOD[0], style="color:red"), "style"),
    (dict(GOOD[0], mark="pie"), "pie"),
    (dict(GOOD[0], source="secrets"), "secrets"),
    (dict(GOOD[0], accent="#ff0000"), "accent"),
    (dict(GOOD[0], accent="red"), "accent"),
    (dict(GOOD[0], accent="var(--blocked)"), "accent"),
    (dict(GOOD[0], accent="blocked"), "accent"),
    (dict(GOOD[0], hide=["footer"]), "footer"),
    (dict(GOOD[0], title="see https://example.com/steal"), "title"),
    (dict(GOOD[0], title="x" * 41), "title"),
    (dict(GOOD[0], name="Bad Name"), "name"),
    (dict(GOOD[0], name="queue"), "queue"),
    (dict(GOOD[0], max=0), "max"),
    (dict(GOOD[0], max=13), "max"),
    (dict(GOOD[0], max="6"), "max"),
    (dict(GOOD[0], fields=["state", "nope"]), "nope"),
    (dict(GOOD[0], fields=["state"] * 4), "fields"),
    (dict(GOOD[0], group="nope"), "nope"),
    (dict(GOOD[0], order="nope"), "nope"),
    (dict(GOOD[0], value="state"), "value"),
    (dict(GOOD[0], where=[{"field": "state", "op": "run", "value": "x"}]), "run"),
    (dict(GOOD[0], where=[{"field": "state", "op": "is", "value": "x", "extra": 1}]), "extra"),
    (dict(GOOD[0], where=[{"field": "nope", "op": "is", "value": "x"}]), "nope"),
    (dict(GOOD[0], where=[{"field": "state", "op": "is", "value": "x" * 65}]), "value"),
    (dict(GOOD[0], where=[{"field": "state", "op": "is", "value": "javascript:alert(1)"}]), "value"),
    (dict(GOOD[0], where=[{"field": "age", "op": "gt", "value": 10 ** 12}]), "value"),
    (dict(GOOD[0], where=[{"field": "state", "op": "is", "value": "a"}] * 4), "where"),
    (dict(GOOD[0], v=2), "v"),
    (dict(GOOD[2], value=None), "value"),
    (S("no-value", "tasks", "column"), "value"),
    (["not", "an", "object"], "object"),
    ("a string", "object"),
]


def same_verdicts(mod, pg, specs):
    """Python and the page agree on every spec: both accept or both refuse, with the same sentence."""
    out = []
    for spec, _ in specs:
        py_clean, py_why = mod.spec_check(json.loads(json.dumps(spec)))
        js = pg.evaluate("(s) => { const r = UAKSpec.check(s); return [r.ok ? r.spec : null, r.ok ? '' : r.why]; }", spec)
        out.append((py_why, js[1], py_clean, js[0]))
        expect((py_why is None) == (js[1] == ""), "python says %r, the page says %r for %r" % (py_why, js[1], spec))
        expect((py_why or "") == js[1], "the same sentence in both: %r / %r for %r" % (py_why, js[1], spec))
        if py_why is None:
            expect(py_clean == js[0], "the same clean spec in both: %r / %r" % (py_clean, js[0]))
    return out


def with_specs(root, tmp, specs, look=None, layout=None):
    data, _ = lay.claims(root, tmp)
    data["specs"] = [{"name": s["name"], "scope": "project", "spec": s} for s in specs]
    if look or layout:
        data["layout"] = dict(layout or {"main": lay.DEFAULT["main"], "side": lay.DEFAULT["side"], "hide": []}, **({"look": look} if look else {}))
    return data


def deck(pg):
    return pg.evaluate("""() => Array.from(document.querySelectorAll('.deck > .tile')).map(t => { const c = t.querySelector('.card'), r = e => e.getBoundingClientRect();
      const out = Array.from(c.querySelectorAll('*')).filter(e => r(e).width && (r(e).bottom > r(c).bottom + 1 || r(e).right > r(c).right + 1)).map(e => e.tagName + '.' + e.className);
      return { n: t.getAttribute('data-c'), sz: t.getAttribute('data-sz'), h2: (t.querySelector('h2') || {}).textContent, chip: !!t.querySelector('.bh .chip'), box: [Math.round(r(c).width), Math.round(r(c).height)],
        pic: !!c.querySelector('svg.pic, .lcw, .ln2, .ll, .bu, .cm, .seg4, .k'), rows: c.querySelectorAll('.rl li:not(.why)').length, why: !!c.querySelector('.why'), text: c.textContent.trim().length, out: out.slice(0, 4),
        sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth }; })""")


# ---------------------------------------------------------------- the cases
def spec_is_validated_and_drawn_by_the_page(root, tmp):
    """Every good spec is accepted by both sides, drawn in the chrome of a component (title line, link chip, card) with its own mark, for
    each of the ten marks; every bad one is refused by both with the same sentence; the catalogue offers the specs under their own category."""
    mod = load(root)
    for s in GOOD:
        clean, why = mod.spec_check(json.loads(json.dumps(s)))
        expect(why is None and clean["name"] == s["name"], "a good spec is accepted: %s %r" % (s["name"], why))
    expect(sorted(s["mark"] for s in GOOD) == sorted(MARKS), "the examples use each of the ten marks once")
    for bad, word in BAD:
        _, why = mod.spec_check(json.loads(json.dumps(bad)))
        expect(why and word in why, "refused with a sentence that says which (%s): %r" % (word, why))
    data = with_specs(root, tmp, GOOD)
    with browser(root, tmp, data, seed=with_tiles([(s["name"], "L") for s in GOOD])) as pg:
        same_verdicts(mod, pg, [(s, "") for s in GOOD] + BAD)
        got = {t["n"]: t for t in deck(pg)}
        expect(sorted(got) == sorted(s["name"] for s in GOOD), "each spec is placed as a component: %r" % sorted(got))
        for s in GOOD:
            t = got[s["name"]]
            expect(t["h2"] == s["title"] and t["chip"] and t["pic"] and t["text"] > 0 and not t["out"], "%s drawn in the chrome: %r" % (s["name"], t))
        for s in GOOD:
            kinds = pg.evaluate("(n) => Array.from(document.querySelectorAll('.deck > .tile[data-c=' + n + '] .card *')).map(e => e.className && e.className.baseVal !== undefined ? e.className.baseVal : e.className).join(' ')", s["name"])
            expect(kinds, "%s has a mark" % s["name"])
        rows_js = pg.evaluate("(s) => UAKSpec.rows(s[0], window.UAK_DATA)", [GOOD[1]])
        expect(rows_js["count"] > 0 and rows_js["rows"], "the page works the rows out: %r" % rows_js)
        py = mod.spec_rows(GOOD[1], json.loads(json.dumps(data)))
        expect(py == rows_js, "python and the page work out the same rows: %r / %r" % (py, rows_js))
        for s in GOOD:
            a, b = mod.spec_rows(s, json.loads(json.dumps(data))), pg.evaluate("(s) => UAKSpec.rows(s, window.UAK_DATA)", s)
            expect(a == b, "%s: python %r, page %r" % (s["name"], a, b))
        expect(not pg.errors, pg.errors)
    with browser(root, tmp, data, seed={}) as pg:
        pg.evaluate("document.querySelector('[data-f=\"tray:open\"]').click()")
        pg.wait_for_selector(".tray")
        cats = pg.evaluate("Array.from(document.querySelectorAll('.tray [data-cat]')).map(b => b.textContent.trim())")
        expect(cats == [c for c, _ in lay.CATS] + ["Specs"], "the specs have their own category after the four: %r" % cats)
        pg.evaluate("document.querySelector('.tray [data-cat=\"Specs\"]').click()")
        offered = pg.evaluate("Array.from(document.querySelectorAll('.tray .opt')).map(o => [o.getAttribute('data-c'), !!o.querySelector('.tile.sz-S .card svg, .tile.sz-S .card .k')])")
        expect([o[0] for o in offered] == [s["name"] for s in GOOD] and all(o[1] for o in offered), "each spec is offered as its own small tile: %r" % offered)
        expect(not pg.errors, pg.errors)
    return "browser"


def spec_never_runs_code(root, tmp):
    """Text from a spec is written as text: markup in a title or a filter value makes no element, no handler, no request, no attribute; the page's
    spec part never builds innerHTML, a style string, an attribute from spec text, nor calls eval, Function, fetch, XMLHttpRequest, import or a timer."""
    mod = load(root)
    part = (root.parent / "pages/dash/js-22-spec.js")
    if part.exists():
        src = part.read_text(encoding="utf-8")
        for bad in ("innerHTML", "outerHTML", "insertAdjacentHTML", "eval(", "new Function", "Function(", "fetch(", "XMLHttpRequest", "sendBeacon", "WebSocket", "import(", "document.write",
                    "setTimeout(", "setInterval(", "cssText", "createContextualFragment", "srcdoc", "javascript:"):
            expect(bad not in src, "the spec part never uses %s" % bad)
        expect(not re.search(r"setAttribute\(\s*[\"'](style|href|src|on\w*)[\"']", src), "no style, href, src or handler attribute is ever set from the spec part")
    evil = '"><img src=x onerror=window.__pwn=1>'
    nasty = S("nasty", "tasks", "rows", where=[{"field": "title", "op": "has", "value": evil}], max=3)
    nasty["title"] = '<img src=x onerror=window.__pwn=3>'
    expect(mod.spec_check(json.loads(json.dumps(nasty)))[1] is None, "markup is text: a title with angle brackets is a good spec (and is drawn as text)")
    data = with_specs(root, tmp, [nasty, S("text-ok", "tasks", "rows", max=3)])
    for t in data["tasks"][:2]:
        t["title"] = evil
    with browser(root, tmp, data, seed=with_tiles([("nasty", "L"), ("text-ok", "M")])) as pg:
        requests = []
        pg.on("request", lambda r: requests.append(r.url))
        pg.evaluate("window.UAK_DATA = JSON.parse(JSON.stringify(window.UAK_DATA)); window.UAK_TEST_RENDER && 0")
        pg.wait_for_timeout(300)
        pwn = pg.evaluate("() => [window.__pwn, document.querySelectorAll('.deck img, .deck script, .deck [onerror], .deck [onclick]').length]")
        expect(pwn == [None, 0], "no code ran and no element was made from the text: %r" % pwn)
        h2 = pg.evaluate("document.querySelector('.deck > .tile[data-c=nasty] h2').textContent")
        expect(h2 == nasty["title"], "the title is written as text: %r" % h2)
        attrs = pg.evaluate("""() => Array.from(document.querySelectorAll('.deck *')).flatMap(e => Array.from(e.attributes).filter(a => /onerror|window\\.__pwn|<img|<script/.test(a.value)).map(a => a.name))""")
        expect(not attrs, "no attribute carries text of a spec: %r" % attrs)
        expect(not [u for u in requests if not u.startswith("file://")], "the page asked nobody: %r" % requests)
        expect(not pg.errors, pg.errors)
    # a refused spec is never run: the page says which, and the others are drawn
    ugly = [dict(GOOD[0], name="with-script", script="window.__pwn=4"), dict(GOOD[0], name="with-url", title="x", url="http://x.test/a.js"),
            dict(GOOD[0], name="with-mark", mark="iframe"), dict(GOOD[0], name="with-source", source="cookies"), dict(GOOD[0], name="with-accent", accent="#fff")]
    data = with_specs(root, tmp, ugly + [GOOD[4]])
    with browser(root, tmp, data, seed=with_tiles([(s["name"], "M") for s in ugly] + [(GOOD[4]["name"], "M")])) as pg:
        got = {t["n"]: t for t in deck(pg)}
        expect(all(got[s["name"]]["why"] for s in ugly) and not got[GOOD[4]["name"]]["why"], "each refused spec says why in its place; the good one is drawn: %r" % got)
        said = pg.evaluate("Array.from(document.querySelectorAll('.deck > .tile .why')).map(e => e.textContent)")
        for word in ("script", "url", "iframe", "cookies", "accent"):
            expect(any(word in s for s in said), "the sentence names %s: %r" % (word, said))
        expect(pg.evaluate("window.__pwn") is None and not pg.errors, "nothing ran")
    return "browser"


def a_spec_has_three_sizes(root, tmp):
    """A spec is drawn at S, M and L from the rules of the other components: the content changes, not the scale. S: the figure and the mark;
    M: the mark and three rows or fewer; L: the mark and up to the spec's maximum of rows. Nothing leaves its card at 1280 or 390 px."""
    spec = GOOD[1]
    data = with_specs(root, tmp, [spec, GOOD[0], GOOD[2]])
    rows = {}
    for z in lay.SIZES:
        with browser(root, tmp, data, seed=with_tiles([(spec["name"], z), (GOOD[0]["name"], z), (GOOD[2]["name"], z)])) as pg:
            got = deck(pg)
            expect(all(t["sz"] == z and t["pic"] and not t["out"] and t["text"] > 0 for t in got), "%s: drawn inside its card: %r" % (z, got))
            expect(got[0]["sw"] <= got[0]["cw"], "no sideways scroll at %s" % z)
            rows[z] = got[0]["rows"]
        expect(not pg.errors, pg.errors)
    expect(rows["S"] == 0 and 0 < rows["M"] <= 3 and rows["M"] <= rows["L"] <= spec["max"], "the content changes with the size: %r" % rows)
    expect(rows["L"] > rows["M"], "L shows more rows than M: %r" % rows)
    with browser(root, tmp, data, phone=True, seed=with_tiles([(s["name"], z) for s in (spec, GOOD[0], GOOD[2]) for z in lay.SIZES][:0] + [(spec["name"], "L"), (GOOD[0]["name"], "M"), (GOOD[2]["name"], "S")])) as pg:
        got = deck(pg)
        expect(got[0]["sw"] <= got[0]["cw"] and all(not t["out"] for t in got), "nothing leaves its card or scrolls sideways at 390 px: %r" % got)
        expect(not pg.errors, pg.errors)
    return "browser"


def an_accent_is_a_token_of_the_system(root, tmp):
    """The accents offered are names of the design system's tokens, fixed in a table; a literal colour, a var() or a state token is refused by
    both sides. An accent is readable on the card in both palettes asked for, light and dark, and never takes a state's colour. The raw name
    never reaches the DOM as style."""
    mod = load(root)
    expect(list(mod.SPEC_ACCENTS) == ACCENTS, "dash.py offers %r" % (mod.SPEC_ACCENTS,))
    for a in ACCENTS:
        expect(mod.spec_check(dict(GOOD[3], accent=a))[1] is None, "%s is accepted" % a)
    data = with_specs(root, tmp, [dict(GOOD[3], name="plain"), dict(GOOD[3], name="inked", accent="ink"), dict(GOOD[3], name="violet", accent="violet")])
    with browser(root, tmp, data, seed=with_tiles([("plain", "S"), ("inked", "S"), ("violet", "S")])) as pg:
        expect(pg.evaluate("JSON.stringify(UAKSpec.ACCENTS)") == json.dumps(ACCENTS, separators=(",", ":")), "the page offers the same names")
        for pal in ("clasico", "salvia"):
            for theme in ("light", "dark"):
                got = pg.evaluate("""([pal, theme]) => { UAKLook.set({ theme: theme, pal: pal }, false);
                  const px = e => getComputedStyle(e).color.match(/[\\d.]+/g).slice(0, 3).map(Number), lum = c => { const f = v => { v /= 255; return v <= .03928 ? v / 12.92 : Math.pow((v + .055) / 1.055, 2.4); }; return .2126 * f(c[0]) + .7152 * f(c[1]) + .0722 * f(c[2]); };
                  const surface = (() => { const d = document.createElement('i'); d.style.color = 'var(--surface)'; document.body.append(d); const c = px(d); d.remove(); return c; })();
                  const cr = c => { const a = lum(c), b = lum(surface); return (Math.max(a, b) + .05) / (Math.min(a, b) + .05); };
                  const state = ['--integrated', '--integrated-ink', '--blocked', '--blocked-ink', '--claimed', '--claimed-ink', '--review', '--review-ink', '--warning', '--available'].map(n => { const d = document.createElement('i'); d.style.color = 'var(' + n + ')'; document.body.append(d); const c = px(d); d.remove(); return c; });
                  const out = {}; ['inked', 'violet'].forEach(n => { const k = document.querySelector('.deck > .tile[data-c=' + n + '] .ti .k'), c = px(k);
                    out[n] = { ratio: cr(c), clash: state.some(s => Math.abs(s[0] - c[0]) + Math.abs(s[1] - c[1]) + Math.abs(s[2] - c[2]) < 40) }; }); return out; }""", [pal, theme])
                for n, r in got.items():
                    expect(r["ratio"] >= 4.5 and not r["clash"], "%s in %s %s reads on the card and is no state colour: %r" % (n, pal, theme, r))
        plain = pg.evaluate("getComputedStyle(document.querySelector('.deck > .tile[data-c=plain] .ti .k')).color")
        inked = pg.evaluate("getComputedStyle(document.querySelector('.deck > .tile[data-c=violet] .ti .k')).color")
        expect(plain != inked, "an accent changes the colour: %s / %s" % (plain, inked))
        attrs = pg.evaluate("Array.from(document.querySelectorAll('.deck > .tile')).map(t => [t.getAttribute('data-ac'), t.getAttribute('style')])")
        expect(sorted(a or "" for a, _ in attrs) == ["", "ink", "violet"] and all(s is None for _, s in attrs), "a name from the table, never style text: %r" % attrs)
        expect(not pg.errors, pg.errors)
    return "browser"


def hidden_parts_leave_the_picture(root, tmp):
    """Each part of the look (title line, sentence, legend, detail rows, link chip) hides what it names and nothing else; hiding every part of any
    component (built-in or spec, at any size) leaves its picture and the card is never empty; the look is read from the layout's `look`."""
    mod = load(root)
    expect(list(mod.SPEC_PARTS) == PARTS, "dash.py offers %r" % (mod.SPEC_PARTS,))
    names = list(lay.mod_tiles(root)) if hasattr(lay, "mod_tiles") else list(mod.LAYOUT_TILES)
    data = with_specs(root, tmp, GOOD)
    data["checks"] = {"state": "ok", "count": 2, "names": ["lint", "unit"], "prs": [{"pr": 1, "task": "T-1", "title": "a", "state": "pass", "c": ["pass", "pass"], "failed": [], "unread": 0}, {"pr": 2, "task": "T-2", "title": "b", "state": "fail", "c": ["fail", "pass"], "failed": ["lint"], "unread": 0}]}
    allnames = names + [s["name"] for s in GOOD]
    for z in lay.SIZES:
        every = {n: {"accent": "violet", "hide": list(PARTS)} for n in allnames}
        data["layout"] = dict(data.get("layout") or {"main": lay.DEFAULT["main"], "side": lay.DEFAULT["side"], "hide": []}, look=every)
        with browser(root, tmp, data, seed=with_tiles([(n, z) for n in allnames])) as pg:
            got = pg.evaluate("""() => Array.from(document.querySelectorAll('.deck > .tile')).map(t => { const c = t.querySelector('.card'), r = c.getBoundingClientRect(), vis = e => { const b = e.getBoundingClientRect(), s = getComputedStyle(e); return b.width > 0 && b.height > 0 && s.display !== 'none' && s.visibility !== 'hidden'; };
              return { n: t.getAttribute('data-c'), hide: t.getAttribute('data-hide'), card: Math.round(r.height), picture: Array.from(c.querySelectorAll('svg.pic, .lcw, .ln2, .ll, .bu, .cm, .seg4, .k, .why, .big2')).some(vis), outside: Array.from(c.querySelectorAll('svg.pic, .lcw, .ln2, .ll, .bu, .cm, .seg4, .hd, .why, .big2')).some(e => vis(e) && !e.closest('.rl')),
                h2: !!(t.querySelector('.bh h2') && vis(t.querySelector('.bh h2'))), chip: !!(t.querySelector('.bh .chip') && vis(t.querySelector('.bh .chip'))), lis: Array.from(c.querySelectorAll('.rl li:not(.why)')).filter(vis).length,
                fn: Array.from(c.querySelectorAll('.fn:not(.key), .pace p')).filter(vis).length, key: Array.from(c.querySelectorAll('.fn.key, .sleg')).filter(vis).length }; })""")
            expect(len(got) == len(allnames), "every component is drawn: %d of %d" % (len(got), len(allnames)))
            for t in got:
                expect(t["picture"] and t["card"] > 40, "%s at %s keeps its picture, not an empty card: %r" % (t["n"], z, t))
                expect(not t["h2"] and not t["chip"] and (t["lis"] == 0 or not t["outside"]) and t["fn"] == 0 and t["key"] == 0, "%s at %s: every named part is hidden: %r" % (t["n"], z, t))
            expect(not pg.errors, pg.errors)
    # one part at a time: it hides its own and no other
    one = {"title": "h2", "link": "chip"}
    data["layout"] = dict(data["layout"], look={"how-many": {"hide": ["title"]}, "task-list": {"hide": ["link"]}, "by-state": {"hide": ["rows"]}, "agent-load": {"accent": "ink"}})
    with browser(root, tmp, data, seed=with_tiles([("how-many", "M"), ("task-list", "M"), ("by-state", "L"), ("agent-load", "M")])) as pg:
        got = pg.evaluate("""() => { const o = {}; document.querySelectorAll('.deck > .tile').forEach(t => { const v = e => !!e && getComputedStyle(e).display !== 'none' && e.getBoundingClientRect().width > 0;
          o[t.getAttribute('data-c')] = [v(t.querySelector('.bh h2')), v(t.querySelector('.bh .chip')), Array.from(t.querySelectorAll('.rl li')).filter(v).length]; }); return o; }""")
        expect(got["how-many"][0] is False and got["how-many"][1] is False, "title hidden, and its chip with it (UAK-216): %r" % got)
        expect(got["task-list"][0] is True and got["task-list"][1] is False, "link hidden, title kept: %r" % got)
        expect(got["by-state"][2] == 0 and got["by-state"][0] and got["by-state"][1], "rows hidden, the rest kept: %r" % got)
        expect(got["agent-load"][0] and got["agent-load"][1] and got["agent-load"][2] > 0, "an accent alone hides nothing: %r" % got)
        expect(not pg.errors, pg.errors)
    # a look with names outside the lists is ignored by the page, never turned into markup
    data["layout"] = dict(data["layout"], look={"how-many": {"accent": "#ff0000", "hide": ["title", "<b>"]}, "nope": {"accent": "ink"}})
    with browser(root, tmp, data, seed=with_tiles([("how-many", "M")])) as pg:
        got = pg.evaluate("(() => { const t = document.querySelector('.deck > .tile'); return [t.getAttribute('data-ac'), t.getAttribute('data-hide'), t.getAttribute('style')]; })()")
        expect(got == [None, "title", None], "only what is in the lists is applied: %r" % got)
    return "browser"


def hidden_parts_keep_the_grid_cell(root, tmp):
    """A tile with parts hidden keeps the cell its size says (the same box as the same tile with nothing hidden, at 1280 px: no hole in the page),
    and its picture grows into the room the hidden parts left: taller than with nothing hidden and covering most of the card (UAK-167)."""
    names = ["by-state", "open-work", "agent-load"]
    data = with_specs(root, tmp, GOOD)
    probe = """() => { const o = {}; document.querySelectorAll('.deck > .tile').forEach(t => { const c = t.querySelector('.card'), cr = c.getBoundingClientRect(), r = t.getBoundingClientRect();
      const ps = Array.from(c.querySelectorAll('svg.pic, .lcw, .ln2, .ll, .bu, .seg4')).filter(e => !e.closest('.rl') && e.getBoundingClientRect().height > 0).map(e => e.getBoundingClientRect());
      const top = ps.length ? Math.min(...ps.map(b => b.top)) : 0, bot = ps.length ? Math.max(...ps.map(b => b.bottom)) : 0;
      o[t.getAttribute('data-c')] = { box: [Math.round(r.left), Math.round(r.top), Math.round(r.width), Math.round(r.height)], pic: Math.round(bot - top), inner: Math.round(cr.height - 24) }; }); return o; }"""
    for z in lay.SIZES:
        tiles = [(n, z) for n in names]
        base = dict(data, layout=dict(data.get("layout") or {"main": lay.DEFAULT["main"], "side": lay.DEFAULT["side"], "hide": []}, look={}))
        hid = dict(base, layout=dict(base["layout"], look={n: {"hide": ["title", "sentence", "legend", "link"] + (["rows"] if z != "S" else [])} for n in names}))
        got = []
        for d in (base, hid):
            with browser(root, tmp, d, seed=with_tiles(tiles)) as pg:
                got.append(pg.evaluate(probe))
                expect(not pg.errors, pg.errors)
        for n in names:
            a, b = got[0].get(n), got[1].get(n)
            if not a or not b:
                continue
            expect(a["box"] == b["box"], "%s at %s keeps its grid cell: %r then %r" % (n, z, a["box"], b["box"]))
            if True:
                expect(b["pic"] >= a["pic"], "%s at %s: the picture is not smaller with parts hidden: %r then %r" % (n, z, a["pic"], b["pic"]))
            expect(b["pic"] >= 0.6 * b["inner"], "%s at %s: the picture covers most of the card: %r" % (n, z, b))
    return "browser"


def spec_from_one_project_draws_in_another(root, tmp):
    """A spec has no project in it: from a project that has an `owner` and a message, it draws in one that has none, and a field the other lacks
    shows empty, not as an error; a spec kept in the person's own directory is listed in every project of theirs."""
    mod = load(root)
    spec = S("who-owns", "tasks", "rows", fields=["id", "owner", "title"], max=6)
    a = with_specs(root, tmp, [spec])
    b, _ = lay.claims(root, tmp)
    b["specs"] = a["specs"]
    for t in b["tasks"]:
        for k in ("owner", "title"):
            t.pop(k, None)
    b["agents"], b["messages"], b["reviews"] = [], [], []
    c = json.loads(json.dumps(b))
    c["tasks"] = []
    for label, data in (("with data", a), ("with no owner or title", b), ("with no task", c)):
        out = mod.spec_rows(spec, json.loads(json.dumps(data)))
        expect(isinstance(out["rows"], list), "python draws it %s" % label)
        if label == "with no owner or title":
            expect(out["rows"] and all(r[1] == "" and r[2] == "" for r in out["rows"]), "a lacking field is empty: %r" % out["rows"][:2])
        if label == "with no task":
            expect(out["count"] == 0 and out["rows"] == [], "no task, no row, no error: %r" % out)
            continue   # the page shows its own first-run view when the project has no task at all
        with browser(root, tmp, data, seed=with_tiles([("who-owns", "L")])) as pg:
            got = deck(pg)[0]
            expect(got["pic"] or got["why"], "the page draws it %s: %r" % (label, got))
            expect(not got["why"], "%s: an empty field is no error: %r" % (label, got))
            expect(pg.evaluate("UAKSpec.rows(window.UAK_DATA.specs[0].spec, window.UAK_DATA)") == out, "the page and python agree %s" % label)
            expect(not pg.errors, pg.errors)
    # the person's own directory is read in every project
    home = tmp / "person"
    p1, p2 = tmp / "proj-a", tmp / "proj-b"
    for p in (p1, p2):
        p.mkdir()
        subprocess.run(["git", "-C", str(p), "init", "-q"], check=True, capture_output=True)
    f = tmp / "spec.json"
    f.write_text(json.dumps(spec), encoding="utf-8")
    env = dict(os.environ, UAK_DASH_HOME=str(home))
    ran = subprocess.run([resolve_binary("bash"), str(root / ".uak/bin/dash"), "widget", "--add", str(f), "--person"], cwd=str(p1), env=env, capture_output=True, text=True)
    expect(ran.returncode == 0 and (home / "widgets/who-owns.json").is_file(), "--add --person writes the person's own file: %s %s" % (ran.stdout, ran.stderr))
    listed = subprocess.run([resolve_binary("bash"), str(root / ".uak/bin/dash"), "widget", "--list"], cwd=str(p2), env=env, capture_output=True, text=True)
    expect(listed.returncode == 0 and "who-owns" in listed.stdout and "person" in listed.stdout, "another project lists it: %r %r" % (listed.stdout, listed.stderr))
    return "browser"


def invalid_spec_shows_its_error(root, tmp):
    """An invalid spec file shows its error in its place and nothing else changes: the other components are drawn, the page raises nothing, and
    dash.py puts the file in the data with the sentence (and never the spec's own text as anything else)."""
    mod = load(root)
    proj = tmp / "proj"
    (proj / ".uak/dash/widgets").mkdir(parents=True)
    subprocess.run(["git", "-C", str(proj), "init", "-q"], check=True, capture_output=True)
    (proj / ".uak/dash/widgets/good-one.json").write_text(json.dumps(S("good-one", "tasks", "rows", max=3)), encoding="utf-8")
    (proj / ".uak/dash/widgets/bad-one.json").write_text(json.dumps(dict(S("bad-one", "tasks", "rows"), script="x")), encoding="utf-8")
    (proj / ".uak/dash/widgets/broken.json").write_text("{not json", encoding="utf-8")
    (proj / ".uak/dash/widgets/Not A Name.json").write_text(json.dumps(S("x", "tasks", "rows")), encoding="utf-8")
    (proj / ".uak/dash/widgets/huge.json").write_text(json.dumps(dict(S("huge", "tasks", "rows"), title="x" * 300000)), encoding="utf-8")
    old = os.environ.get("UAK_DASH_HOME")
    os.environ["UAK_DASH_HOME"] = str(tmp / "nobody")
    try:
        got = {e["name"]: e for e in mod.specs_collect(proj)}
    finally:
        if old is None:
            os.environ.pop("UAK_DASH_HOME", None)
        else:
            os.environ["UAK_DASH_HOME"] = old
    expect("spec" in got["good-one"] and "error" not in got["good-one"], "the good one is read: %r" % got.get("good-one"))
    expect("script" in got["bad-one"].get("error", "") and "spec" not in got["bad-one"], "the refused one carries its sentence: %r" % got.get("bad-one"))
    expect("broken" in got and got["broken"].get("error"), "a file that is not JSON says so: %r" % got.get("broken"))
    expect("huge" in got and "error" in got["huge"], "a file over the bound is refused, not read whole: %r" % list(got))
    expect(not any(" " in n or n[:1].isupper() for n in got), "a file whose name is not a name is left out of the data: %r" % list(got))
    data = with_specs(root, tmp, [])
    data["specs"] = [dict(e) for e in got.values()] + [{"name": "tampered", "scope": "project", "spec": dict(GOOD[0], name="tampered", script="x"), "error": ""}]
    names = [e["name"] for e in data["specs"]]
    with browser(root, tmp, data, seed=with_tiles([(n, "M") for n in names] + [("queue", "S")])) as pg:
        got_deck = {t["n"]: t for t in deck(pg)}
        expect(got_deck["good-one"]["pic"] and not got_deck["good-one"]["why"], "the good one is drawn: %r" % got_deck["good-one"])
        for n in ("bad-one", "broken", "tampered"):
            expect(got_deck[n]["why"] and got_deck[n]["h2"] == n, "%s shows its error in its place under its own name: %r" % (n, got_deck[n]))
        expect("queue" in got_deck and got_deck["queue"]["pic"], "the other components are drawn as before")
        said = pg.evaluate("document.querySelector('.deck > .tile[data-c=tampered] .why').textContent")
        expect("script" in said, "the page checked the spec itself and says which key: %r" % said)
        expect(not pg.errors, pg.errors)
    return "browser"


def a_spec_is_placed_like_any_component(root, tmp):
    """A spec is placed, sized and removed like any component, and `layout --save` records it by name (a name no spec has is refused); the look is
    recorded in the layout as `look`, read back by `layout`, and a layout written before it reads as it did."""
    mod = load(root)
    expect(mod.layout_parse(["main=needs", "tiles=queue:M"], ["how-many"])[1] is None, "known tiles still parse with spec names offered")
    ok, why = mod.layout_parse(["main=needs,map", "tiles=how-many:M,queue:S", "look=how-many:violet:title+rows,queue:ink:-"], ["how-many"])
    expect(why is None and ok["tiles"] == [{"n": "how-many", "s": "M"}, {"n": "queue", "s": "S"}], "a spec is a tile: %r %r" % (ok, why))
    expect(ok["look"] == {"how-many": {"accent": "violet", "hide": ["title", "rows"]}, "queue": {"accent": "ink"}}, "the stored shape of the look: %r" % (ok.get("look"),))
    _, why = mod.layout_parse(["main=needs", "tiles=how-many:M"], [])
    expect(why and "how-many" in why, "a name no spec has is refused: %r" % why)
    for words, word in ((["main=needs", "look=queue:red:-"], "red"), (["main=needs", "look=queue:ink:footer"], "footer"), (["main=needs", "look=nope:ink:-"], "nope"),
                        (["main=needs", "look=queue:ink:-", "look=talk:ink:-"], "twice"), (["main=needs", "look=queue:ink:-,queue:violet:-"], "twice"), (["main=needs", "look="], "look")):
        expect(mod.layout_parse(words, ["how-many"])[1] and word in mod.layout_parse(words, ["how-many"])[1], "refused with the word %s: %r" % (word, mod.layout_parse(words, [])[1]))
    old, why = mod.layout_parse(["main=needs,map", "side=progress", "tiles=queue:M"], [])
    expect(why is None and "look" not in old, "a layout without look is today's: %r" % old)
    # the team's file: look is kept, unknown names and values are dropped, an old file reads as it did
    proj = tmp / "team"
    (proj / ".uak/dash").mkdir(parents=True)
    (proj / ".uak/dash/layout.json").write_text(json.dumps({"v": 1, "main": ["needs"], "side": [], "hide": [], "tiles": [{"n": "queue", "s": "M"}],
                                                          "look": {"queue": {"accent": "violet", "hide": ["rows", "bogus"]}, "nope": {"accent": "ink"}, "talk": {"accent": "#fff"}}}), encoding="utf-8")
    got = mod.team_layout(proj)
    expect(got["look"] == {"queue": {"accent": "violet", "hide": ["rows"]}}, "the team's look keeps what is in the lists: %r" % got)
    (proj / ".uak/dash/layout.json").write_text(json.dumps({"v": 1, "main": ["needs"], "side": [], "hide": []}), encoding="utf-8")
    expect("look" not in mod.team_layout(proj), "an old layout has no look")
    # the CLI
    repo = tmp / "repo"
    repo.mkdir()
    subprocess.run(["git", "-C", str(repo), "init", "-q"], check=True, capture_output=True)
    (repo / ".uak/dash/widgets").mkdir(parents=True)
    (repo / ".uak/dash/widgets/how-many.json").write_text(json.dumps(GOOD[3]), encoding="utf-8")
    env = dict(os.environ, UAK_DASH_HOME=str(tmp / "nobody"))

    def cli(*a):
        return subprocess.run([resolve_binary("bash"), str(root / ".uak/bin/dash")] + list(a), cwd=str(repo), env=env, capture_output=True, text=True)

    r = cli("layout", "--save", "main=needs", "tiles=how-many:M", "look=how-many:violet:title")
    expect(r.returncode == 0, "layout --save takes a spec and a look: %s %s" % (r.stdout, r.stderr))
    stored = json.loads((repo / ".uak/dash/layout.json").read_text(encoding="utf-8"))
    expect(stored["tiles"] == [{"n": "how-many", "s": "M"}] and stored["look"] == {"how-many": {"accent": "violet", "hide": ["title"]}}, "recorded by name: %r" % stored)
    expect("look" in cli("layout").stdout and "how-many" in cli("layout").stdout, "layout prints it: %r" % cli("layout").stdout)
    expect(cli("layout", "--save", "main=needs", "tiles=ghost:M").returncode != 0, "a spec that does not exist is refused")
    # in the page: offered, placed, resized, removed; the team's layout names it and its look
    data = with_specs(root, tmp, [GOOD[3], GOOD[4]], look={"how-many": {"accent": "violet", "hide": ["title"]}},
                      layout={"main": lay.DEFAULT["main"], "side": lay.DEFAULT["side"], "hide": [], "tiles": [{"n": "how-many", "s": "M"}]})
    with browser(root, tmp, data, seed={}) as pg:
        got = deck(pg)
        expect([t["n"] for t in got] == ["how-many"] and got[0]["sz"] == "M", "the team's layout places the spec at its size: %r" % got)
        expect(pg.evaluate("document.querySelector('.deck > .tile').getAttribute('data-ac')") == "violet", "and its look")
        lay.tap(pg, '[data-f="tray:open"]')
        pg.wait_for_selector(".tray")
        lay.tap(pg, '.tray [data-cat="Specs"]')
        lay.tap(pg, '.tray .opt[data-c="task-list"]')
        pg.wait_for_selector('.deck > .tile[data-c="task-list"]')
        lay.edit(pg)
        lay.tap(pg, '[data-f="task-list:size-L"]')
        pg.wait_for_selector('.deck > .tile[data-c="task-list"][data-sz="L"]')
        kept = json.loads(pg.evaluate("localStorage.getItem('%s')" % lay.KEY))
        expect({"n": "task-list", "s": "L"} in kept["tiles"], "placed and sized, recorded in the layout by name: %r" % kept)
        lay.tap(pg, '[data-f="task-list:remove"]')
        pg.wait_for_function("!document.querySelector('.deck > .tile[data-c=\"task-list\"]')")
        expect(not pg.errors, pg.errors)
    return "browser"


def the_own_arrangement_keeps_the_look(root, tmp):
    """The person's own arrangement keeps the look of a component as it keeps its size (UAK-167): read from the browser's storage, kept by a move, a name or
    a value outside the closed lists left out, and an arrangement written before the look reads as it did."""
    own = {"main": lay.DEFAULT["main"], "side": lay.DEFAULT["side"], "hide": [], "tiles": [{"n": "queue", "s": "S"}, {"n": "how-many", "s": "M"}],
           "look": {"queue": {"accent": "violet", "hide": ["link", "bogus"]}, "how-many": {"hide": ["title"]}, "nope": {"accent": "ink"}, "merges": {"accent": "#fff"}}}
    data = with_specs(root, tmp, [GOOD[3]])
    with browser(root, tmp, data, seed={lay.KEY: json.dumps(own)}) as pg:
        pg.wait_for_selector('.deck > .tile[data-c="how-many"]')
        got = pg.evaluate("""() => { const a = n => document.querySelector('.deck > .tile[data-c="' + n + '"]'); return { q: [a('queue').getAttribute('data-ac'), a('queue').getAttribute('data-hide')],
          h: [a('how-many').getAttribute('data-ac'), a('how-many').getAttribute('data-hide')] }; }""")
        expect(got["q"] == ["violet", "link"] and got["h"] == [None, "title"], "the own arrangement's look is drawn, a part outside the list is not: %r" % got)
        lay.edit(pg)
        lay.tap(pg, '[data-f="queue:size-M"]')
        pg.wait_for_selector('.deck > .tile[data-c="queue"][data-sz="M"]')
        kept = json.loads(pg.evaluate("localStorage.getItem('%s')" % lay.KEY))
        expect(kept.get("look") == {"queue": {"accent": "violet", "hide": ["link"]}, "how-many": {"hide": ["title"]}}, "a move keeps the look, and only what is in the lists: %r" % kept)
        expect(pg.evaluate("document.querySelector('.deck > .tile[data-c=\"queue\"]').getAttribute('data-ac')") == "violet", "and it is still drawn")
        expect(not pg.errors, pg.errors)
    old = {"main": lay.DEFAULT["main"], "side": lay.DEFAULT["side"], "hide": [], "tiles": [{"n": "queue", "s": "M"}]}
    with browser(root, tmp, with_specs(root, tmp, [GOOD[3]]), seed={lay.KEY: json.dumps(old)}) as pg:
        pg.wait_for_selector('.deck > .tile[data-c="queue"]')
        expect(pg.evaluate("document.querySelector('.deck > .tile[data-c=\"queue\"]').hasAttribute('data-ac')") is False, "an arrangement without a look reads as before")
        expect(not pg.errors, pg.errors)
    return "browser"


def widget_commands_manage_specs(root, tmp):
    """`uak dash widget --check/--add/--list/--remove/--export`: a bad file is refused with the sentence and nothing is written; a good one is
    written whole, listed, exported byte for byte as JSON, removed; --check says what the spec would draw with the project's data, as text."""
    repo = tmp / "repo"
    repo.mkdir()
    subprocess.run(["git", "-C", str(repo), "init", "-q"], check=True, capture_output=True)
    _, _ = lay.claims(root, tmp)
    claims = tmp / "claims-fx"
    env = dict(os.environ, UAK_DASH_HOME=str(tmp / "person"))

    def cli(*a):
        return subprocess.run([resolve_binary("bash"), str(root / ".uak/bin/dash")] + list(a), cwd=str(repo), env=env, capture_output=True, text=True)

    good, bad = tmp / "good.json", tmp / "bad.json"
    good.write_text(json.dumps(GOOD[1]), encoding="utf-8")
    bad.write_text(json.dumps(dict(GOOD[1], script="x")), encoding="utf-8")
    r = cli("widget", "--check", str(bad), "--claims", str(claims))
    expect(r.returncode != 0 and "script" in (r.stderr + r.stdout), "--check refuses a bad spec with the sentence: %r %r" % (r.stdout, r.stderr))
    r = cli("widget", "--add", str(bad))
    expect(r.returncode != 0 and not (repo / ".uak/dash/widgets").exists(), "--add refuses and writes nothing: %r" % r.stderr)
    r = cli("widget", "--check", str(good), "--claims", str(claims))
    expect(r.returncode == 0 and GOOD[1]["title"] in r.stdout and re.search(r"\b\d+ rows?\b", r.stdout), "--check says what it would draw: %r %r" % (r.stdout, r.stderr))
    expect("T-" in r.stdout, "with the project's own data: %r" % r.stdout)
    r = cli("widget", "--add", str(good))
    expect(r.returncode == 0 and (repo / ".uak/dash/widgets/open-work.json").is_file(), "--add writes the project's file: %r %r" % (r.stdout, r.stderr))
    expect(json.loads((repo / ".uak/dash/widgets/open-work.json").read_text(encoding="utf-8")) == GOOD[1], "written whole")
    expect("open-work" in cli("widget", "--list").stdout, "--list shows it")
    expect(json.loads(cli("widget", "--export", "open-work").stdout) == GOOD[1], "--export gives the spec as JSON")
    expect(cli("widget", "--export", "ghost").returncode != 0 and cli("widget", "--remove", "ghost").returncode != 0, "an unknown name is refused")
    expect(cli("widget", "--remove", "../x").returncode != 0 and cli("widget", "--export", "a/b").returncode != 0, "a name is a name, never a path")
    expect(cli("widget", "--remove", "open-work").returncode == 0 and not (repo / ".uak/dash/widgets/open-work.json").exists(), "--remove deletes the file")
    link = repo / ".uak/dash/widgets/link.json"
    (repo / ".uak/dash/widgets").mkdir(parents=True, exist_ok=True)
    try:
        link.symlink_to(good)
        listing = cli("widget", "--list").stdout
        expect("link" not in listing or "symlink" in listing, "a symlink is never followed: %r" % listing)
    except OSError:
        pass
    return None


def schema_is_written_down(root, tmp):
    """The schema, the closed lists and what a spec cannot do are in docs/DASHBOARD.md and .uak/docs/SECURITY.md; the CLI is in CLI.md."""
    repo = root.parent
    dash, sec, cli = (repo / "docs/DASHBOARD.md"), root / ".uak/docs/SECURITY.md", root / ".uak/docs/CLI.md"
    if not dash.exists():
        return None   # an installed kit has no docs/ of the source repo
    d, s, c = (p.read_text(encoding="utf-8") for p in (dash, sec, cli))
    for word in MARKS + ACCENTS + PARTS + SOURCES + ["look", "UAK_DASH_HOME", ".uak/dash/widgets"]:
        expect(word in d, "docs/DASHBOARD.md names %s" % word)
    for word in ("spec", "never runs code", "request", "text", "whitelist", "accent"):
        expect(word in s, "SECURITY.md says %s" % word)
    expect("dash widget" in c and "--check" in c, "CLI.md lists the command")
    return None


def a_name_with_a_line_break_is_refused_everywhere(root, tmp):
    """`$` matches before a trailing newline: a name ending in one, or holding a carriage return, is refused by Python (spec_check, --check,
    --add: no file, no exit 0), by the page, and by both with the same sentence; a spec nested 30000 deep is refused with a sentence, never a crash.
    No file named with a newline is ever created (Windows cannot)."""
    mod = load(root)
    odd = [dict(GOOD[4], name=n) for n in ("x1\n", "x\ny", "x1\r", "x1\r\n", "\nx1")]
    for s in odd:
        _, why = mod.spec_check(json.loads(json.dumps(s)))
        expect(why and "name" in why and "\n" not in why and "\r" not in why, "python refuses %r with one clean line: %r" % (s["name"], why))
    repo = tmp / "repo"
    repo.mkdir()
    subprocess.run(["git", "-C", str(repo), "init", "-q"], check=True, capture_output=True)
    env = dict(os.environ, UAK_DASH_HOME=str(tmp / "person"))

    def cli(*a):
        return subprocess.run([resolve_binary("bash"), str(root / ".uak/bin/dash")] + list(a), cwd=str(repo), env=env, capture_output=True, text=True)

    claims = tmp / "claims-fx"
    lay.claims(root, tmp)
    for i, s in enumerate(odd):
        f = tmp / ("odd%d.json" % i)
        f.write_text(json.dumps(s), encoding="utf-8")
        for flag in ("--check", "--add"):
            r = cli("widget", flag, str(f), *(["--claims", str(claims)] if flag == "--check" else []))
            expect(r.returncode != 0 and "spec: name" in r.stderr and "DASH_ERROR" not in r.stderr, "%s refuses %r: %r %r" % (flag, s["name"], r.stdout, r.stderr))
    expect(not (repo / ".uak/dash/widgets").exists(), "nothing was written")
    expect(cli("widget", "--remove", "x1\n").returncode != 0 and cli("widget", "--export", "x1\n").returncode != 0, "a name with a newline is no name for --remove/--export")
    deep = tmp / "deep.json"
    deep.write_text("[" * 30000, encoding="utf-8")
    for flag in ("--check", "--add"):
        r = cli("widget", flag, str(deep))
        expect(r.returncode != 0 and "spec:" in r.stderr and "DASH_ERROR" not in r.stderr and "recursion" not in r.stderr, "deep JSON refused with a sentence: %r" % r.stderr[-300:])
    clean, why = mod.spec_read(deep)
    expect(clean is None and why and why.startswith("spec:"), "spec_read says a sentence: %r" % why)
    with browser(root, tmp, lay.claims(root, tmp)[0]) as pg:
        for s in odd:
            js = pg.evaluate("(s) => UAKSpec.check(s)", s)
            expect(not js["ok"] and "name" in js["why"], "the page refuses %r: %r" % (s["name"], js))
        same_verdicts(mod, pg, [(s, "") for s in odd])
        for mx in (6.0, 6.5, 0.0):   # the page cannot tell 6.0 from 6: both sides take a whole float and refuse a fraction
            same_verdicts(mod, pg, [(dict(GOOD[4], max=mx), "")])
    return None


# ---------------------------------------------------------------- UAK-216: a picture fills its cell, a hidden title takes its chip, no label of a mark is cut
LONG = "a task with a long name"


def with_deploy(data):
    """The claims, a forge that answered and a live check with misses: the built-in marks of the line, the curve and the matrix draw from it."""
    d = json.loads(json.dumps(data))
    d["checks"] = {"state": "ok", "count": 3, "names": ["lint", "unit", "browser"], "prs": [
        {"pr": 1, "task": "T-1", "title": "a", "state": "pass", "c": ["pass", "pass", "pass"], "failed": [], "unread": 0},
        {"pr": 2, "task": "T-2", "title": "b", "state": "fail", "c": ["fail", "pass", "run"], "failed": ["lint"], "unread": 0},
        {"pr": 3, "task": "T-3", "title": "c", "state": "missing", "c": ["missing", "missing", "missing"], "failed": [], "unread": 0}]}
    g = lay.G
    d["deploy"] = {"state": "ok", "url": "https://demo.example.app", "answers": [{"t": g - 60 * (12 - i), "code": None if i in (3, 4) else 200, "ms": 120 + 40 * i, "miss": "timeout" if i in (3, 4) else None} for i in range(12)]}
    return d


SPEC_MARKS = {"line": S("merge-times", "merges", "line", max=8, fields=["id", "owner", "age"], value="age"),
              "curve": S("token-curve", "tokens", "curve", order="tokens", desc=True, max=8, fields=["name", "tokens"], value="tokens"),
              "fan": S("blocked-by", "tasks", "fan", where=[{"field": "state", "op": "is", "value": "AVAILABLE"}], max=5, fields=["id", "title"]),
              "matrix": S("has-fields", "tasks", "matrix", max=5, fields=["id", "owner", "priority"])}
BUILT_IN_MARKS = {"line": "merges", "curve": "deploy", "fan": "blockers", "matrix": "checks"}
FILL_PROBE = """() => { const o = {}, R = e => e.getBoundingClientRect();
  document.querySelectorAll('.deck > .tile').forEach(t => { const c = t.querySelector('.card'), cs = getComputedStyle(c), cr = R(c), box = R(t);
    const vis = e => { const b = R(e); return b.width > 0 && b.height > 0 && getComputedStyle(e).visibility !== 'hidden'; };
    const leaves = Array.from(c.querySelectorAll('*')).filter(e => vis(e) && (e.classList.contains('cm') || (!e.closest('.cm') && (e.tagName === 'svg' || (!e.children.length && !e.closest('svg')))))), inner = c.clientHeight - parseFloat(cs.paddingTop) - parseFloat(cs.paddingBottom);
    const pics = Array.from(c.querySelectorAll('svg.pic, .cm')).filter(e => vis(e) && !e.closest('.rl')), top = Math.min.apply(null, leaves.map(e => R(e).top)), bottom = Math.max.apply(null, leaves.map(e => R(e).bottom));
    const other = leaves.filter(e => !pics.some(p => p === e || p.contains(e))).reduce((s, e) => s + R(e).height, 0);
    o[t.getAttribute('data-c') + ':' + t.getAttribute('data-sz')] = { box: [Math.round(box.left), Math.round(box.top), Math.round(box.width), Math.round(box.height)], inner: Math.round(inner), pic: Math.round(pics.reduce((s, e) => s + R(e).height, 0)),
      other: Math.round(other), extent: Math.round(bottom - top), pics: pics.length }; });
  return o; }"""


def a_picture_grows_when_rows_are_hidden(root, tmp):
    """UAK-216: a component with hidden parts fills its cell. The pictures drawn as a line, a curve, a fan or a matrix (a fixed height in pic()
    today) grow to the height the hidden rows, sentence and legend free, in the three sizes, in a spec and in the built-in components with the
    same marks; a spec in the large size with its rows hidden leaves no blank band (the content spans its card within 16 px) and keeps its
    cell of the grid. Measured in Chromium at 1280 (where the cell is fixed) and at 390 (where the card follows its content)."""
    data = with_deploy(with_specs(root, tmp, list(SPEC_MARKS.values())))
    names = [s["name"] for s in SPEC_MARKS.values()] + list(BUILT_IN_MARKS.values())
    for phone in (False, True):
        for z in lay.SIZES:
            base = dict(data, layout={"main": lay.DEFAULT["main"], "side": lay.DEFAULT["side"], "hide": [], "look": {}})
            hid = dict(data, layout=dict(base["layout"], look={n: {"hide": ["rows", "sentence", "legend"]} for n in names}))
            got = []
            for d in (base, hid):
                with browser(root, tmp, d, phone=phone, seed=with_tiles([(n, z) for n in names])) as pg:
                    pg.wait_for_timeout(250)
                    got.append(pg.evaluate(FILL_PROBE))
                    assert not pg.errors, pg.errors
            for n in names:
                a, b = got[0].get("%s:%s" % (n, z)), got[1].get("%s:%s" % (n, z))
                tag = "%s at %s, %s" % (n, z, "390" if phone else "1280")
                assert a and b, "%s: drawn: %r %r" % (tag, a, b)
                if not a["pics"] and (n, z) == ("blockers", "L"):
                    continue   # the large size of this one is its rows alone (a fan beside each): hidden, the card keeps them rather than none
                assert b["pics"] >= 1, "%s: drawn with a picture: %r %r" % (tag, a, b)
                assert b["pic"] >= a["pic"] - 1, "%s: the picture is not smaller with parts hidden: %r then %r" % (tag, a["pic"], b["pic"])
                if phone:
                    continue
                assert a["box"] == b["box"], "%s keeps its cell of the grid: %r then %r" % (tag, a["box"], b["box"])
                assert b["inner"] - b["extent"] <= 16, "%s: no blank band, the content spans %d of %d px: %r" % (tag, b["extent"], b["inner"], b)
                assert b["pic"] >= b["inner"] - b["other"] - 16, "%s: the picture takes what the hidden parts left: %r" % (tag, b)
                if z != "S":
                    assert b["pic"] >= a["pic"] + 8 or a["inner"] - a["extent"] <= 8, "%s: it grew into the room the rows left: %r then %r" % (tag, a, b)
    return "browser"


def a_hidden_title_takes_its_chip(root, tmp):
    """UAK-216: a card whose title is hidden does not show its group's chip alone above it; the chip goes with the title (the header line is not
    drawn, the card starts at the top of its cell) and the card keeps its name for a screen reader. A hidden link alone leaves the title, a
    hidden title alone no longer leaves the chip. Measured in Chromium at 1280 and 390 in a spec and in built-in components."""
    data = with_specs(root, tmp, [GOOD[3], GOOD[2]])
    look = {n: {"hide": ["title"]} for n in ("how-many", "agent-load", "queue", "cost")}
    names = [("how-many", "M"), ("agent-load", "S"), ("queue", "M"), ("cost", "L")]
    data["layout"] = dict(data.get("layout") or {"main": lay.DEFAULT["main"], "side": lay.DEFAULT["side"], "hide": []}, look=look)
    for phone in (False, True):
        with browser(root, tmp, data, phone=phone, seed=with_tiles(names)) as pg:
            got = pg.evaluate("""() => Array.from(document.querySelectorAll('.deck > .tile')).map(t => { const v = e => !!e && getComputedStyle(e).display !== 'none' && e.getBoundingClientRect().width > 0, bh = t.querySelector('.bh'), c = t.querySelector('.card');
              return { n: t.getAttribute('data-c'), h2: v(t.querySelector('.bh h2')), chip: v(t.querySelector('.bh .chip')), bh: v(bh) && Array.from(bh.children).some(v), gap: Math.round(c.getBoundingClientRect().top - t.getBoundingClientRect().top),
                name: (t.getAttribute('aria-label') || '').trim(), text: c.textContent.trim().length }; })""")
            assert not pg.errors, pg.errors
        assert [g["n"] for g in got] == [n for n, _ in names], got
        for g in got:
            assert not g["h2"] and not g["chip"] and not g["bh"], "%s: no chip alone above a card whose title is hidden: %r" % (g["n"], g)
            assert g["gap"] <= 1 and g["text"] > 0, "%s: the card starts at the top of its cell and is not empty: %r" % (g["n"], g)
            assert len(g["name"]) >= 3, "%s: the card still says its name: %r" % (g["n"], g)
    return "browser"


MARK_JS = """() => { const out = [], R = e => e.getBoundingClientRect(), HT = '.cm .rl2, .cm .ph2, .lane > span, .ll .r > span, .lcl span, .axl span, .sleg span, .fn.key span, .lc .c em, .rl .tid';
  document.querySelectorAll('.deck > .tile').forEach(t => { const n = t.getAttribute('data-c') + ':' + t.getAttribute('data-sz');
    t.querySelectorAll(HT).forEach(e => { if (!R(e).width) return; const cs = getComputedStyle(e);
      if (e.scrollWidth > e.clientWidth + 1 || e.scrollHeight > e.clientHeight + 1 || (cs.textOverflow === 'ellipsis' && e.scrollWidth > e.clientWidth)) out.push([n, 'cut', e.textContent.slice(0, 40), e.scrollWidth, e.clientWidth, e.scrollHeight, e.clientHeight]); });
    t.querySelectorAll('svg.pic').forEach(s => { const vb = s.viewBox.baseVal, boxes = Array.from(s.querySelectorAll('text')).filter(x => x.textContent.trim()).map(x => [x, x.getBBox()]);
      boxes.forEach(([x, b]) => { if (b.x < -0.5 || b.y < -0.5 || b.x + b.width > vb.width + 0.5 || b.y + b.height > vb.height + 3) out.push([n, 'outside', x.textContent.slice(0, 40), Math.round(b.x), Math.round(b.width), vb.width]); });
      for (let i = 0; i < boxes.length; i++) for (let j = i + 1; j < boxes.length; j++) { const a = boxes[i][1], b = boxes[j][1];
        if (a.x < b.x + b.width - 1 && b.x < a.x + a.width - 1 && a.y < b.y + b.height - 2 && b.y < a.y + a.height - 2) out.push([n, 'overlap', boxes[i][0].textContent.slice(0, 20), boxes[j][0].textContent.slice(0, 20)]); } });
    const cb = R(t.querySelector('.card')).bottom;
    t.querySelectorAll('.card svg text, .card .cm *, .card .lane *, .card .ll *, .card .lcl *, .card .lck *, .card .fn, .card .axl *, .card .sleg *').forEach(e => { if (!e.children.length && R(e).width && R(e).bottom > cb + 1) out.push([n, 'clipped', e.textContent.slice(0, 30), Math.round(R(e).bottom - cb)]); });
    if (/\\u2026|\\.\\.\\./.test(Array.from(t.querySelectorAll('.card svg text, .card .cm *, .card .lane *, .card .ll *, .card .lcl *, .card .axl *, .card .sleg *, .card .lc *')).map(x => x.childElementCount ? '' : x.textContent).join(' '))) out.push([n, 'ellipsis', '']); });
  return out; }"""


def no_label_of_a_mark_is_cut(root, tmp):
    """UAK-216: no label of a mark is cut with an ellipsis, at 1280 or at 390, in any size: a label the mark cannot fit on one line goes on
    another (today a spec's labels end in an ellipsis after eleven characters, "60 s witho..." in the mark of the missed answers). Each mark
    is drawn from labels of two dozen characters, in a spec of every mark and in the built-in components; in Chromium, no label is wider than
    its box (scrollWidth over clientWidth), none leaves its picture, none lies over another, and none carries an ellipsis."""
    specs = [S("m-" + m, "tasks", m, max=6, fields=["title", "id", "age"], value="age") for m in MARKS if m not in ("number", "rows")] + [S("m-moves", "moves", "lollipop", max=6, fields=["kind", "task", "age"], value="age")]
    specs += [S("m-deploy", "deploy", "bars", max=6, fields=["miss", "code", "age"], value="age"), S("m-checks", "checks", "matrix", max=6, fields=["title", "task", "state"])]
    data = with_deploy(with_specs(root, tmp, specs))
    for t in data["tasks"][:4]:
        t["title"] = LONG + " " + t["id"]
    for m in data["messages"]:
        if m.get("from") == "kit-1":
            m["from"] = "kit-research-assistant-12"
    tiles = [s["name"] for s in specs] + ["queue", "mine", "blockers", "talk", "merges", "clock", "cost", "countdown", "checks", "deploy"]
    for phone in (False, True):
        for z in lay.SIZES:
            with browser(root, tmp, data, phone=phone, seed=with_tiles([(n, z) for n in tiles])) as pg:
                pg.wait_for_timeout(200)
                got = pg.evaluate(MARK_JS)
                assert not pg.errors, pg.errors
            assert not got, "%s, size %s: a label of a mark is cut, outside its picture, over another or ends in an ellipsis: %r" % ("390" if phone else "1280", z, got[:6])
    return "browser"


def a_spec_that_says_nothing_gives_the_fix_or_the_words(root, tmp):
    """UAK-216 (review): the two empty states of a spec. A spec the page cannot read is something to fix in its file: the row names the file. A spec
    that matches nothing has nothing wrong: plain words, no command pill."""
    data = with_specs(root, tmp, [S("nothing-here", "tasks", "rows", where=[{"field": "state", "op": "is", "value": "CANCELLED"}])])
    data["specs"].append({"name": "tampered", "scope": "project", "spec": dict(GOOD[0], name="tampered", script="x"), "error": ""})
    probe = """() => { const o = {}; document.querySelectorAll('.deck > .tile').forEach(t => { const w = t.querySelector('li.why'); o[t.getAttribute('data-c')] = w && { fx: Array.from(w.querySelectorAll('code')).map(e => e.textContent.trim()), hn: (w.querySelector('.hn') || {}).textContent || null }; }); return o; }"""
    with browser(root, tmp, data, seed=with_tiles([("nothing-here", "M"), ("tampered", "M")])) as pg:
        got = pg.evaluate(probe)
        expect(not pg.errors, pg.errors)
    expect(got["nothing-here"] and got["nothing-here"]["fx"] == [] and len(got["nothing-here"]["hn"] or "") >= 12, "a spec that matches nothing: words, no pill: %r" % got["nothing-here"])
    # UAK-216 (second review): `uak dash widget --check FILE` only says again what the row says; it moves nothing (every_fix_moves_its_state). The
    # fix is the file: the row says what is wrong and names the file to correct, with no command pill.
    fx, hn = got["tampered"]["fx"], got["tampered"]["hn"] or ""
    expect(fx == [] and ".uak/dash/widgets/tampered.json" in hn, "a spec that cannot be read: what is wrong, then the file to correct, no pill: %r" % got["tampered"])


def one_observer_serves_every_component(root, tmp):
    """UAK-216 (review): the room the hidden parts free is watched by ONE ResizeObserver however many components are drawn, never one per render."""
    data = with_specs(root, tmp, GOOD)
    look = {n: {"hide": ["rows"]} for n in ("by-state", "open-work", "agent-load", "how-many")}
    data["layout"] = dict(data.get("layout") or {"main": lay.DEFAULT["main"], "side": lay.DEFAULT["side"], "hide": []}, look=look)
    with browser(root, tmp, data, seed=with_tiles([(n, "M") for n in look])) as pg:
        pg.context.add_init_script("""(function () { var R = window.ResizeObserver; window.__ro = 0; window.ResizeObserver = function (cb) { window.__ro++; return new R(cb); }; })();""")
        pg.reload()
        pg.wait_for_function("document.querySelector('#view .page .col')")
        made = pg.evaluate("window.__ro")
        expect(made <= 1, "one observer for four components with hidden parts: %r made" % made)
        expect(not pg.errors, pg.errors)
    return "browser"


TESTS = [spec_is_validated_and_drawn_by_the_page, spec_never_runs_code, a_spec_has_three_sizes, an_accent_is_a_token_of_the_system, hidden_parts_leave_the_picture, hidden_parts_keep_the_grid_cell,
         spec_from_one_project_draws_in_another, invalid_spec_shows_its_error, a_spec_is_placed_like_any_component, the_own_arrangement_keeps_the_look, widget_commands_manage_specs, a_name_with_a_line_break_is_refused_everywhere, schema_is_written_down,
         a_picture_grows_when_rows_are_hidden, a_hidden_title_takes_its_chip, no_label_of_a_mark_is_cut]
TESTS += [a_spec_that_says_nothing_gives_the_fix_or_the_words, one_observer_serves_every_component]


def main():
    parser = argparse.ArgumentParser()   # the CI runner calls every file with `--package <kit>`: a path is never a case name
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    root = args.package.resolve()
    for key in [k for k in os.environ if k.startswith("UAK_")]:
        del os.environ[key]
    failed = ran = skipped = 0
    only = args.case or []
    for test in [t for t in TESTS if not only or t.__name__ in only]:
        ran += 1
        tmp = Path(tempfile.mkdtemp(prefix="uak-spec-"))
        started = time.monotonic()
        try:
            how = test(root, tmp)
            print("PASS %s (%s%.2fs)" % (test.__name__, (how + ", ") if how else "", time.monotonic() - started), flush=True)
        except NoBrowser:
            skipped += 1   # a case that needs node or Chromium and finds none: a counted skip in the form ci_select reads, never a PASS
            print("SKIP %s (no browser)" % test.__name__, flush=True)
        except Exception as exc:  # noqa: BLE001
            failed += 1
            print("FAIL %s (%s: %s)" % (test.__name__, type(exc).__name__, str(exc)[:1500]), flush=True)
        finally:
            shutil.rmtree(str(tmp), ignore_errors=True)
    if not ran:
        failed += 1
        print("FAIL no test ran (a file that runs nothing must not pass)")
    print("TEST_DASHBOARD_WIDGET_SPEC_RESULT %s failed=%d skipped=%d" % ("PASS" if not failed else "FAIL", failed, skipped))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
