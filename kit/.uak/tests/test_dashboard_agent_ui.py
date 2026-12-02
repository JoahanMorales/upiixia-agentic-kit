#!/usr/bin/env python3
"""UAK-217: an agent can act on the person's dashboard (`uak dash ui`), through closed, validated actions, and read what the person sees.

The actions (place, remove, size, move, accent, hide, show, title) change the person's own arrangement, a file in the git directory of the
checkout (`uak-dash/agent-ui.json`, beside the page's own output), never the team's `.uak/dash/layout.json`, never PROJECT.md, the claims or a
task. Every one is recorded with who and when (bounded), `--undo` takes back the last one, `--state` prints what the person sees as JSON,
and the page shows the last change in one line, as text, with the command that takes it back. Two agents at once lose no change.

Browser cases run in Chromium (Playwright) and print `PASS name (browser, ...)`; without a browser they print `SKIP name (no browser)`,
counted in the result line. A run of no case fails."""
import argparse
import concurrent.futures
import hashlib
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
from test_dashboard_layout import NoBrowser, browser, fixture_repo
from test_dashboard_widget_spec import GOOD, load

G = lay.G
FILE = ".git/uak-dash/agent-ui.json"


def expect(cond, msg):
    if not cond:
        raise AssertionError(msg)


class Fx:
    """A fixture project in a temporary directory: a Git repository, a claims checkout written by hand, and the person's directory."""

    def __init__(self, root, tmp):
        self.root, self.tmp = root, tmp
        self.repo, self.env = fixture_repo(tmp)
        self.data, _ = lay.claims(root, tmp)
        self.claims = tmp / "claims-fx"
        self.env = dict(self.env, UAK_DASH_HOME=str(tmp / "person"), UAK_NOW=str(G))
        self.mod = load(root)

    def run(self, *args, agent="kit-a1"):
        env = dict(self.env)
        env.pop("UAK_AGENT", None)
        if agent:
            env["UAK_AGENT"] = agent
        return subprocess.run([sys.executable, str(self.root / ".uak/bin/lib/dash.py")] + list(args), cwd=str(self.repo), env=env, capture_output=True, text=True, timeout=120)

    def ui(self, *args, agent="kit-a1"):
        return self.run("ui", *args, agent=agent)

    def ok(self, *args, agent="kit-a1"):
        r = self.ui(*args, agent=agent)
        expect(r.returncode == 0, "ui %s: %r %r" % (" ".join(args), r.stdout, r.stderr))
        return r

    def state(self):
        r = self.ui("--state", "--claims", str(self.claims))
        expect(r.returncode == 0, "--state: %r %r" % (r.stdout, r.stderr))
        return json.loads(r.stdout)

    def file(self):
        p = self.repo / FILE
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None

    def tiles(self):
        return [(t["name"], t["size"]) for t in self.state()["placed"] if t["kind"] == "tile"]

    def spec(self, spec):
        f = self.tmp / (spec["name"] + ".json")
        f.write_text(json.dumps(spec), encoding="utf-8")
        r = self.run("widget", "--add", str(f))
        expect(r.returncode == 0, "widget --add: %r" % r.stderr)


def tree_hash(*roots):
    h = hashlib.sha256()
    for top in roots:
        for p in sorted(Path(top).rglob("*")):
            if ".git" in p.parts and "uak-dash" in p.parts:
                continue
            if ".git" in p.parts and p.name not in ("config", "HEAD"):
                continue
            h.update(str(p.relative_to(top)).encode() + (p.read_bytes() if p.is_file() else b"/"))
    return h.hexdigest()


# ---------------------------------------------------------------- the cases
def an_agent_places_sizes_and_removes(root, tmp):
    """place NAME [SIZE], size NAME SIZE and remove NAME on components under the columns and on the summary's own components; the answer says what
    changed; the state lists them in order."""
    fx = Fx(root, tmp)
    expect(fx.tiles() == [], "nothing is placed to begin with: %r" % fx.tiles())
    r = fx.ok("place", "queue")
    expect("UI_DONE" in r.stdout and "queue" in r.stdout, "the answer says what it did: %r" % r.stdout)
    fx.ok("place", "merges", "M")
    fx.ok("place", "talk", "L")
    expect(fx.tiles() == [("queue", "S"), ("merges", "M"), ("talk", "L")], "placed in order, small unless told: %r" % fx.tiles())
    fx.ok("size", "queue", "L")
    fx.ok("remove", "merges")
    expect(fx.tiles() == [("queue", "L"), ("talk", "L")], "size and remove: %r" % fx.tiles())
    fx.ok("move", "talk", "before", "queue")
    expect([n for n, _ in fx.tiles()] == ["talk", "queue"], "move before: %r" % fx.tiles())
    fx.ok("move", "talk", "after", "queue")
    expect([n for n, _ in fx.tiles()] == ["queue", "talk"], "move after: %r" % fx.tiles())
    st = fx.state()
    expect(st["layout"]["main"][:2] == ["needs", "map"] and "agents" in st["layout"]["side"], "the summary's components are in the state: %r" % st["layout"])
    fx.ok("remove", "agents")
    st = fx.state()
    expect("agents" in st["layout"]["hide"] and "agents" not in st["layout"]["side"], "a component of the summary is hidden by remove: %r" % st["layout"])
    fx.ok("place", "agents")
    st = fx.state()
    expect("agents" in st["layout"]["side"] and "agents" not in st["layout"]["hide"], "and placed again: %r" % st["layout"])
    for bad in (["remove", "needs"], ["place", "queue"], ["size", "merges", "M"], ["remove", "merges"]):
        r = fx.ui(*bad)
        expect(r.returncode != 0 and r.stderr.startswith("ui:"), "%s is refused with a sentence: %r" % (bad, r.stderr))
    return None


def an_agent_sets_an_accent_and_hides_a_part(root, tmp):
    """accent NAME TOKEN, hide NAME PART and show NAME PART write the look of UAK-167 for a placed component; the page draws it."""
    fx = Fx(root, tmp)
    fx.ok("place", "queue")
    fx.ok("place", "merges", "M")
    fx.ok("accent", "queue", "violet")
    fx.ok("hide", "queue", "rows")
    fx.ok("hide", "queue", "link")
    fx.ok("hide", "merges", "title")
    st = {t["name"]: t for t in fx.state()["placed"]}
    expect(st["queue"].get("accent") == "violet" and st["queue"].get("hidden_parts") == ["rows", "link"], "the look is in the state: %r" % st["queue"])
    fx.ok("show", "queue", "rows")
    fx.ok("accent", "merges", "ink")
    fx.ok("accent", "merges", "none")
    st = {t["name"]: t for t in fx.state()["placed"]}
    expect(st["queue"].get("hidden_parts") == ["link"] and "accent" in st["queue"], "show puts a part back: %r" % st["queue"])
    expect("accent" not in st["merges"] and st["merges"].get("hidden_parts") == ["title"], "none takes the accent off: %r" % st["merges"])
    fx.ok("hide", "queue", "rows")   # leaves queue: violet, rows and link hidden
    with browser(root, tmp, dict(fx.data, agent_ui=fx.mod.agent_ui_data(fx.repo))) as pg:
        got = pg.evaluate("() => Array.from(document.querySelectorAll('.deck > .tile')).map(t => [t.getAttribute('data-c'), t.getAttribute('data-ac') || '', (t.getAttribute('data-hide') || '').split(' ').sort().join(' ')])")
        expect(sorted(got) == [["merges", "", "title"], ["queue", "violet", "link rows"]], "the page draws the agent's look: %r" % got)
        return "browser, accent and parts drawn"


def the_state_is_what_the_page_shows(root, tmp):
    """--state lists the components placed with size, accent and hidden parts, the ones offered and not placed, and the numbers they show now; the page
    shows the same order, sizes, columns and numbers from the same file."""
    fx = Fx(root, tmp)
    fx.spec(GOOD[3])
    fx.ok("place", "merges", "M")
    fx.ok("place", "queue", "S")
    fx.ok("place", "how-many", "S")
    fx.ok("accent", "queue", "violet")
    fx.ok("remove", "pace")
    fx.ok("title", "how-many", "<b>In review</b>")
    st = fx.state()
    expect(st["titles"] == {"how-many": "<b>In review</b>"}, "the title is in the state: %r" % st["titles"])
    expect(set(st) >= {"v", "placed", "offered", "layout", "changes", "source"}, "keys: %r" % sorted(st))
    placed = [t["name"] for t in st["placed"] if t["kind"] == "tile"]
    expect(placed == ["merges", "queue", "how-many"], "placed tiles in order: %r" % placed)
    expect("clock" in st["offered"] and "how-many" not in st["offered"] and "merges" not in st["offered"], "offered: %r" % st["offered"])
    expect("pace" in st["offered"], "a component taken off the page is offered again: %r" % st["offered"])
    by = {t["name"]: t for t in st["placed"]}
    expect(isinstance(by["merges"]["numbers"], dict) and by["merges"]["numbers"].get("integrated") == 2, "merges shows 2 integrated: %r" % by["merges"])
    expect(by["queue"]["numbers"].get("waiting") == 2, "queue shows 2 waiting: %r" % by["queue"])
    expect(isinstance(by["how-many"]["numbers"].get("lines"), list), "a spec says its lines: %r" % by["how-many"])
    allowed = {"v", "source", "viewer", "layout", "placed", "offered", "changes", "undo", "titles"}
    expect(set(st) <= allowed, "nothing outside the dashboard's data: %r" % sorted(set(st) - allowed))
    text = json.dumps(st)
    for secret in (str(tmp), "password", "secret", os.environ.get("HOME", "/nonexistent-home")):
        expect(secret not in text, "the state holds no path or secret: %r" % secret)
    data = dict(fx.data, agent_ui=fx.mod.agent_ui_data(fx.repo), specs=fx.mod.specs_collect(fx.repo))
    with browser(root, tmp, data) as pg:
        deck = pg.evaluate("() => Array.from(document.querySelectorAll('.deck > .tile')).map(t => [t.getAttribute('data-c'), t.getAttribute('data-sz'), t.getAttribute('data-ac') || '', ((t.querySelector('.bh .n') || {}).textContent || '')])")
        expect([d[:3] for d in deck] == [["merges", "M", ""], ["queue", "S", "violet"], ["how-many", "S", ""]], "the page draws what the state lists: %r" % deck)
        n = {d[0]: d[3] for d in deck}
        expect(n["merges"].startswith("2") and n["queue"].startswith("2"), "the numbers are the page's: %r" % n)
        h2 = pg.evaluate("() => { const t = document.querySelector('.deck > [data-c=how-many]'); return [t.querySelector('h2').textContent, t.querySelectorAll('h2 *').length]; }")
        expect(h2 == ["<b>In review</b>", 0], "a spec shows the title the agent gave it, as text: %r" % h2)
        cols = lay.layout_in(pg)
        expect(cols["main"] == st["layout"]["main"] and cols["side"] == st["layout"]["side"], "the same columns: %r / %r" % (cols, st["layout"]))
        return "browser, state equals page"


def js_span(s):
    """The page's span(): a length of time as it writes it."""
    s = max(0, s)
    if s < 90:
        return "%d s" % s
    if s < 5400:
        return "%d min" % int(s / 60 + 0.5)
    if s < 172800:
        return "%d h %02d min" % (s // 3600, s % 3600 // 60)
    return "%d d %02d h" % (s // 86400, s % 86400 // 3600)


def dom_secs(text):
    """The countdown's figure ('1 d 02:03:04', '2:03:04' or '12:30') as seconds."""
    m = re.match(r"^(?:(\d+) d )?(?:(\d+):)?(\d+):(\d+)$", text.strip())
    expect(m is not None, "a countdown figure: %r" % text)
    d, h, mi, se = (int(x or 0) for x in m.groups())
    return d * 86400 + h * 3600 + mi * 60 + se


def ints(text):
    return [int(x) for x in re.findall(r"\d+", text)]


def same(name, py, dom):
    """What the card at S shows (dom: the count in its header `n`, the big figure `k`, the line under it `fn`) against the numbers --state gives (py)."""
    n, k, fn = ints(dom["n"]), dom["k"], dom["fn"]
    two = (n + [0])[:2]
    want = {
        "queue": lambda: [py["waiting"], py["over_lease"]] == two,
        "blockers": lambda: [py["blockers"], py["behind_top"]] == [n[0], int(k)],
        "talk": lambda: [py["messages"], py["for_you"]] == [n[0], int(k)] and py["for_you"] == two[1],
        "mine": lambda: [py["agents"], py["building"]] == [int(dom["n"]), int(k)],
        "merges": lambda: py["integrated"] == int(dom["n"]) and js_span(py["since_last_s"]) == k,
        "clock": lambda: ("%+d" % py["gap_points"] if py["gap_points"] else "0") == k,
        "cost": lambda: [py["tasks"], py["top_pct"], py["over_average"]] == [n[0], int(k.split()[0]), two[1]],
        "countdown": lambda: abs(dom_secs(k) - py["seconds_left"]) <= 120,   # the page counts on from the data's time: a few seconds of the run
        "checks": lambda: [py["pull_requests"], py["figure"], py["failing"]] == [n[0], int(k), two[1]],
        "deploy": lambda: k == "%d ms" % py["last_ms"] and (not py["misses"] or ("%d miss" % py["misses"]) in fn),
    }
    expect(name in want, "the test knows how to read the card of %s" % name)
    expect(want[name](), "%s: --state says %r, the card shows n=%r k=%r fn=%r" % (name, py, dom["n"], dom["k"], dom["fn"]))


CARD = """() => Array.from(document.querySelectorAll('.deck > .tile')).map(t => ({c: t.getAttribute('data-c'), nil: t.classList.contains('nil'),
    n: ((t.querySelector('.bh .n') || {}).textContent || ''), k: ((t.querySelector('.hd .k') || {}).textContent || ''),
    fn: ((t.querySelector('.fn') || {}).textContent || ''), why: ((t.querySelector('.why') || {}).textContent || '')}))"""


def the_numbers_are_what_the_cards_show(root, tmp):
    """Every component the catalogue places has an entry in dash.py's table of numbers (a new one without it fails here); --state gives, for each placed
    component, the figures its card shows at S, or says `empty` and why when the card has none; the page in Chromium shows the same."""
    fx = Fx(root, tmp)
    names = list(fx.mod.LAYOUT_TILES)
    expect(sorted(fx.mod.UI_NUMBERS) == sorted(names), "a table entry for every placeable component: missing %r, extra %r" % (
        sorted(set(names) - set(fx.mod.UI_NUMBERS)), sorted(set(fx.mod.UI_NUMBERS) - set(names))))
    base = fx.claims / "base-project.md"
    base.write_text(base.read_text(encoding="utf-8") + "Deadline-Epoch: %d\n" % (G + 10800), encoding="utf-8")
    for n in names:
        fx.ok("place", n, "S")
    st = fx.state()
    by = {t["name"]: t["numbers"] for t in st["placed"] if t["kind"] == "tile"}
    expect(list(by) == names, "every component is placed: %r" % list(by))
    for n, nums in by.items():
        expect(isinstance(nums, dict) and nums, "%s says its numbers, never a silent {}: %r" % (n, nums))
        if nums.get("state") == "empty":
            expect(isinstance(nums.get("why"), str) and nums["why"], "%s: empty says why: %r" % (n, nums))
    expect(by["checks"].get("state") == "empty" and by["deploy"].get("state") == "empty", "no forge asked, no Live-URL: both say empty: %r %r" % (by["checks"], by["deploy"]))
    live = {n for n, v in by.items() if v.get("state") != "empty"}
    expect(live == set(names) - {"checks", "deploy"}, "the others have numbers in this fixture: %r" % sorted(live))
    old = os.environ.get("UAK_NOW")
    os.environ["UAK_NOW"] = str(G)
    try:
        data = fx.mod.ui_data(fx.repo, fx.claims)
    finally:
        os.environ.pop("UAK_NOW") if old is None else os.environ.__setitem__("UAK_NOW", old)
    data = dict(data, agent_ui=fx.mod.agent_ui_data(fx.repo), specs=fx.mod.specs_collect(fx.repo))
    forge = {"state": "ok", "why": "", "asked": G, "count": 2, "names": ["ci"], "prs": [
        {"task": "T-2", "title": "first", "pr": 7, "url": "", "state": "fail", "c": ["fail"], "failed": ["ci"], "unread": 0},
        {"task": "T-3", "title": "second", "pr": 8, "url": "", "state": "pass", "c": ["pass"], "failed": [], "unread": 0}]}
    live_url = {"state": "ok", "url": "https://x.example/", "watch": True, "answers": [{"t": G - 120, "code": None, "ms": 0, "miss": "timeout"}, {"t": G - 60, "code": 200, "ms": 135}], "why": ""}
    rich = dict(data, checks=forge, deploy=live_url)
    with browser(root, tmp, data) as pg:
        cards = {c["c"]: c for c in pg.evaluate(CARD)}
        for n in names:
            expect(n in cards, "the page draws %s: %r" % (n, sorted(cards)))
            if by[n].get("state") == "empty":
                expect(cards[n]["nil"] and cards[n]["why"], "%s: the card is empty too and says why: %r" % (n, cards[n]))
            else:
                expect(not cards[n]["nil"], "%s: the card shows numbers: %r" % (n, cards[n]))
                same(n, by[n], cards[n])
    with browser(root, tmp, rich) as pg:
        cards = {c["c"]: c for c in pg.evaluate(CARD)}
        for n in ("checks", "deploy"):
            nums = fx.mod.ui_numbers(n, None, rich)
            expect(nums.get("state") != "empty" and not cards[n]["nil"], "%s has numbers when its data is there: %r %r" % (n, nums, cards[n]))
            same(n, nums, cards[n])
        return "browser, every card equals the numbers"


BAD_ACTIONS = [
    (["place", "nope"], ["queue", "merges", "needs"]),
    (["place", "queue", "XL"], ["S", "M", "L"]),
    (["place", "queue\n"], ["queue"]),
    (["place", "queue", "S\n"], ["S", "M", "L"]),
    (["place", "<img src=x>"], ["queue"]),
    (["place", ""], ["queue"]),
    (["remove", "queue"], ["placed"]),
    (["size", "queue", "M"], ["placed"]),
    (["accent", "queue", "red"], ["ink", "violet"]),
    (["accent", "queue", "#ff0000"], ["ink", "violet"]),
    (["accent", "queue", "violet\n"], ["ink", "violet"]),
    (["accent", "queue", "blocked"], ["ink", "violet"]),
    (["hide", "queue", "footer"], ["title", "sentence", "legend", "rows", "link"]),
    (["show", "queue", "rows"], ["hidden"]),
    (["move", "queue", "beside", "merges"], ["before", "after"]),
    (["move", "queue", "before", "queue"], ["queue"]),
    (["move", "queue", "before", "ghost"], ["queue"]),
    (["frobnicate", "queue"], ["place", "remove", "size", "move", "accent", "hide", "show", "title"]),
    ([], ["place", "remove", "size", "move", "accent", "hide", "show", "title"]),
    (["place"], ["place NAME"]),
    (["place", "queue", "S", "extra"], ["place NAME"]),
    (["title", "queue", "A title"], ["by-state"]),
    (["title", "by-state", "see https://example.com/x"], ["title"]),
    (["title", "by-state", "x" * 41], ["40"]),
    (["title", "by-state", ""], ["title"]),
    (["title", "by-state", "two\nlines"], ["title"]),
    (["title", "by-state", "tab\there"], ["title"]),
    (["title", "by-state", "next\u0085line"], ["title"]),
    (["title", "by-state", "line\u2028sep"], ["title"]),
    (["title", "by-state", "para\u2029sep"], ["title"]),
    (["title", "by-state", "esc\x1b[31m"], ["title"]),
    (["title", "by-state", "trailing\n"], ["title"]),
    (["title", "by-state", "javascript:alert(1)"], ["title"]),
]


def an_unknown_value_is_refused_with_the_list(root, tmp):
    """A name, a size, a part, an accent or a text that is not in its closed list is refused with the sentence that lists the valid ones;
    nothing is written (the file is byte for byte what it was); a name with a line break is never taken for the name before it."""
    fx = Fx(root, tmp)
    fx.spec(GOOD[0])
    fx.ok("place", "merges")
    fx.ok("place", "queue", "M")   # not offered twice: 'queue' is placed now
    before = (fx.repo / FILE).read_bytes()
    for args, words in BAD_ACTIONS:
        if args[:2] in (["remove", "queue"], ["size", "queue"], ["place", "queue"]) and len(args) == 2 or args == ["size", "queue", "M"]:
            continue   # queue is placed in this fixture: those are checked on a project with nothing placed, below
        r = fx.ui(*args)
        expect(r.returncode != 0 and r.stdout.strip() == "", "%r is refused and prints nothing on stdout: %r %r" % (args, r.stdout, r.stderr))
        expect(r.stderr.startswith("ui:") and len(r.stderr.strip().splitlines()) == 1, "one sentence, %r: %r" % (args, r.stderr))
        expect(all(w in r.stderr for w in words[:2]) or any(w in r.stderr for w in words), "%r says %r: %r" % (args, words, r.stderr))
        expect("\x1b" not in r.stderr and "\u2028" not in r.stderr and "\u0085" not in r.stderr, "the sentence never echoes a control character: %r" % r.stderr)
        expect((fx.repo / FILE).read_bytes() == before, "%r changed the file" % (args,))
    (tmp / "fresh").mkdir()
    fresh = Fx(root, tmp / "fresh")
    for args in (["remove", "queue"], ["size", "queue", "M"], ["show", "queue", "rows"], ["accent", "queue", "violet"], ["hide", "queue", "rows"]):
        r = fresh.ui(*args)
        expect(r.returncode != 0 and "placed" in r.stderr and not (fresh.repo / FILE).exists(), "%r on nothing placed: %r" % (args, r.stderr))
    expect(fresh.ui("place", "queue", agent="")
           .returncode != 0, "an action is made by a named agent")
    expect(fresh.ui("place", "queue", agent="Kit A\n").returncode != 0 and fresh.ui("place", "queue", agent="<b>x</b>").returncode != 0, "a bad agent name is refused")
    expect(not (fresh.repo / FILE).exists(), "and writes nothing")
    r = fx.ui("--actions")
    acts = json.loads(r.stdout)
    names = [a["action"] for a in acts["actions"]]
    expect(names == ["place", "remove", "size", "move", "accent", "hide", "show", "title"], "--actions lists them: %r" % names)
    by = {a["action"]: a for a in acts["actions"]}
    expect(by["accent"]["values"]["token"] == ["ink", "violet", "none"] and by["size"]["values"]["size"] == ["S", "M", "L"], "with their values: %r" % by["accent"])
    expect("by-state" in by["title"]["values"]["name"] and "queue" in by["place"]["values"]["name"] and "agents" in by["place"]["values"]["name"], "the names of this project: %r" % by["title"])
    expect(by["hide"]["values"]["part"] == ["title", "sentence", "legend", "rows", "link"], "the parts: %r" % by["hide"])
    return None


def an_action_never_touches_the_team_layout(root, tmp):
    """The team's layout file, PROJECT.md, the claims and the tasks are byte for byte what they were after every action and every undo; the
    state starts from the team's layout and the person's own file is the only one written."""
    fx = Fx(root, tmp)
    (fx.repo / ".uak/dash").mkdir(parents=True)
    body = json.dumps({"v": 1, "main": ["needs", "tasks", "map", "lanes"], "side": ["progress", "agents"], "hide": ["pace", "tokens"], "tiles": [{"n": "queue", "s": "S"}]}, indent=2) + "\n"
    (fx.repo / ".uak/dash/layout.json").write_text(body, encoding="utf-8")
    (fx.repo / ".uak/PROJECT.md").write_text("# Project\nMode: sprint\nBacklog-Approved: yes\n", encoding="utf-8")
    st = fx.state()
    expect([t["name"] for t in st["placed"] if t["kind"] == "tile"] == ["queue"] and st["source"] == "team", "the state starts from the team's layout: %r" % st["source"])
    before = tree_hash(fx.repo, fx.claims)
    git = lambda *a: subprocess.run(["git", "-C", str(fx.repo)] + list(a), capture_output=True, text=True, env=fx.env).stdout   # noqa: E731
    status = git("status", "--porcelain")
    for args in (["place", "merges", "M"], ["size", "queue", "L"], ["remove", "agents"], ["accent", "queue", "violet"], ["hide", "queue", "rows"], ["move", "merges", "before", "queue"]):
        fx.ok(*args)
        expect(tree_hash(fx.repo, fx.claims) == before, "%s changed something besides the person's file" % args)
        expect(git("status", "--porcelain") == status, "git sees no change after %s: %r" % (args, git("status", "--porcelain")))
    for _ in range(6):
        fx.ok("--undo")
    expect(tree_hash(fx.repo, fx.claims) == before and (fx.repo / ".uak/dash/layout.json").read_text(encoding="utf-8") == body, "the team's layout is untouched by every undo")
    expect(not list((fx.repo / ".uak/dash").glob(".*")), "no temporary file next to it")
    r = fx.run("layout")
    expect("LAYOUT" in r.stdout and "queue:S" in r.stdout and "merges" not in r.stdout, "`uak dash layout` still prints the team's: %r" % r.stdout)
    expect(not any(fx.claims.rglob("*agent*ui*")) and fx.file() is not None, "only the person's file exists")
    return None


def every_action_can_be_undone(root, tmp):
    """--undo takes back the last action, as many times as there are, in the reverse order, down to the state before the first; the record is bounded."""
    fx = Fx(root, tmp)
    fx.spec(GOOD[0])
    start = fx.state()
    steps = [["place", "queue"], ["place", "merges", "M"], ["size", "queue", "L"], ["accent", "queue", "violet"], ["hide", "queue", "rows"], ["move", "merges", "before", "queue"],
             ["remove", "agents"], ["title", "by-state", "Mine"], ["show", "queue", "rows"], ["remove", "merges"]]
    seen = [start]
    for s in steps:
        fx.ok(*s)
        seen.append(fx.state())
    for i in range(len(steps), 0, -1):
        r = fx.ok("--undo")
        expect("UI_UNDONE" in r.stdout, "the answer says what was taken back: %r" % r.stdout)
        now, want = fx.state(), seen[i - 1]
        for k in ("layout", "placed", "offered", "titles"):
            expect(now.get(k) == want.get(k), "after undoing %s the %s is as before: %r / %r" % (steps[i - 1], k, now.get(k), want.get(k)))
    r = fx.ui("--undo")
    expect(r.returncode != 0 and "nothing" in r.stderr and r.stderr.startswith("ui:"), "nothing left to undo says so: %r" % r.stderr)
    fx.ok("place", "queue")
    for i in range(30):
        fx.ok("size", "queue", "L" if i % 2 else "M")
    f = fx.file()
    expect(len(f["log"]) <= 20, "the record is bounded: %d entries" % len(f["log"]))
    expect((fx.repo / FILE).stat().st_size < 65536, "and small: %d bytes" % (fx.repo / FILE).stat().st_size)
    big = (fx.repo / FILE)
    big.write_text(json.dumps(dict(f, junk="x" * 400000)), encoding="utf-8")
    r = fx.ui("--state", "--claims", str(fx.claims))
    expect(r.returncode == 0 and json.loads(r.stdout)["source"] != "agent", "a file that grew past its bound is not read: %r" % r.stdout[:200])
    return None


def the_page_says_which_agent_changed_what(root, tmp):
    """One quiet line: 'kit-a2 placed Review queue, 2 min ago' and the command that takes it back; the agent's name and every text go in as text
    only, a name that is no name is shown as 'an agent'; undoing changes the line; in Spanish the verbs are Spanish; the page makes no request."""
    fx = Fx(root, tmp)
    fx.ok("place", "queue", agent="kit-a2")
    fx.ok("place", "merges", "M", agent="kit-a3")
    data = dict(fx.data, agent_ui=fx.mod.agent_ui_data(fx.repo))
    for e in data["agent_ui"]["log"]:
        e["at"] = G - 120
    expect(data["agent_ui"]["log"][-1]["who"] == "kit-a3", "the log in the page's data: %r" % data["agent_ui"]["log"])
    LINE = "() => { const e = document.querySelector('.agent-line'); return e ? { text: e.textContent.replace(/\\s+/g, ' ').trim(), kids: e.querySelectorAll('*').length, html: e.innerHTML, code: (e.querySelector('code') || {}).textContent || '' } : null; }"
    with browser(root, tmp, data) as pg:
        line = pg.evaluate(LINE)
        expect(line and line["text"].startswith("kit-a3 placed Last integrations, 2 min ago"), "the line says who, what and when: %r" % line)
        expect(line["code"] == "bash .uak/bin/uak dash ui --undo", "with the command that takes it back: %r" % line["code"])
        expect(pg.evaluate("document.querySelectorAll('.agent-line').length") == 1, "one line")
        expect(pg.evaluate("(() => { const e = document.querySelector('.agent-line'); return e.getClientRects().length > 0 && e.getBoundingClientRect().height < 48; })()"), "it is one line high at 1280")
        # hostile data: the page never turns an agent's name or a title into markup
        hostile = json.loads(json.dumps(data))
        hostile["agent_ui"]["log"][-1].update(who="<img src=x onerror=window.PWN=1>", name="queue")
        hostile["agent_ui"]["log"][0].update(who="<b>kit-a2</b>")
        hostile["agent_ui"]["rev"] += 1
        pg.evaluate("(d) => { window.PWN = 0; window.UAK_DATA = d; }", hostile)
        pg.evaluate("() => { window.dispatchEvent(new Event('resize')); }")
    hostile = json.loads(json.dumps(data))
    hostile["agent_ui"]["log"][-1].update(who="<img src=x onerror=window.PWN=1>")
    hostile["agent_ui"]["log"] = hostile["agent_ui"]["log"][-1:]
    with browser(root, tmp, hostile) as pg:
        line = pg.evaluate(LINE)
        expect(line and line["text"].startswith("an agent placed") and "<img" not in line["html"] and pg.evaluate("window.PWN") is None, "a name that is no name is text, never markup: %r" % line)
    odd = json.loads(json.dumps(data))
    odd["agent_ui"]["log"][-1].update(act="rm -rf", name="x" * 400)
    with browser(root, tmp, odd) as pg:
        expect(pg.evaluate(LINE) is None or "rm -rf" not in pg.evaluate(LINE)["text"], "an action the page does not know is not shown as said")
    fx.ok("--undo")
    undone = dict(fx.data, agent_ui=fx.mod.agent_ui_data(fx.repo))
    for e in undone["agent_ui"]["log"]:
        e["at"] = G - 120
    with browser(root, tmp, undone) as pg:
        line = pg.evaluate(LINE)
        expect(line and line["text"].startswith("kit-a2 placed Review queue, 2 min ago"), "after an undo the line is the one before: %r" % line)
        expect(pg.evaluate("Array.from(document.querySelectorAll('.deck > .tile')).map(t => t.getAttribute('data-c')).join()") == "queue", "and the page drew the file: queue only")
    fx.ok("--undo")
    empty = dict(fx.data, agent_ui=fx.mod.agent_ui_data(fx.repo))
    with browser(root, tmp, empty) as pg:
        expect(pg.evaluate(LINE) is None, "with nothing left to undo there is no line")
    with browser(root, tmp, data, lang="es") as pg:
        line = pg.evaluate(LINE)
        expect(line and "colocó" in line["text"] and "hace 2 min" in line["text"] or "2 min" in line["text"] and "atrás" in line["text"], "in Spanish: %r" % line)
        expect("placed" not in line["text"] and "ago" not in line["text"], "no English left in it: %r" % line)
    with browser(root, tmp, data, phone=True) as pg:
        expect(pg.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth"), "no sideways scroll at 390")
    # an agent's layout replaces the browser's own only when the file changed (its rev), never on every load
    mine = {"main": lay.DEFAULT["main"], "side": lay.DEFAULT["side"], "hide": ["tokens"]}
    with browser(root, tmp, data, seed={lay.KEY.replace("demo", fx.data.get("repo", "demo")): json.dumps(mine)}) as pg:
        keys = pg.evaluate("Object.keys(localStorage).filter(k => /agent|layout/.test(k))")
        expect(any("agent" in k for k in keys), "the page remembers the change it took from the file: %r" % keys)
    return "browser, line, hostile names, es, 390"


def a_lone_surrogate_is_refused_and_never_stops_the_page(root, tmp):
    """D1 of the first review: a title given on the command line with a byte that is no UTF-8 (it reaches Python as a lone surrogate) is refused
    plainly and nothing is written; a record edited by hand with a surrogate in a title, a name or a detail is dropped, never stops the page
    from being built, and --state still works."""
    fx = Fx(root, tmp)
    fx.spec(GOOD[4])
    r = fx.ui("title", "task-list", "a\udc85b")
    expect(r.returncode != 0 and "Traceback" not in r.stderr and "UnicodeEncodeError" not in r.stderr + r.stdout, "refused plainly: rc=%r %r %r" % (r.returncode, r.stdout, r.stderr))
    expect(fx.file() is None, "nothing is written: %r" % fx.file())
    fx.ok("title", "task-list", "Plain")
    fx.ok("place", "merges", "M")
    rec = fx.file()
    rec["titles"]["task-list"] = "a\udc85b"
    rec["log"][0]["detail"] = "a\udc85b"
    rec["log"][-1]["who"] = "kit-\udc85"
    (fx.repo / FILE).write_text(json.dumps(rec), encoding="utf-8")   # ensure_ascii: the file holds the \\udc85 escape
    out = tmp / "out-surrogate"
    r = fx.run("--claims", str(fx.claims), "--out", str(out))
    expect(r.returncode == 0 and "DASH_ERROR" not in r.stdout + r.stderr and (out / "index.html").exists(), "the page is built: %r %r" % (r.stdout[-300:], r.stderr[-300:]))
    for f in out.iterdir():
        if f.is_file():
            f.read_bytes().decode("utf-8")
    data = json.loads((out / "data.js").read_text(encoding="utf-8").split("=", 1)[1].rstrip().rstrip(";"))
    expect("\udc85" not in json.dumps(data.get("agent_ui")), "the bad text is not carried: %r" % data.get("agent_ui"))
    st = fx.state()
    expect(isinstance(st.get("placed"), list), "--state works: %r" % st)
    return None


def the_humans_own_layout_survives_an_agents_change(root, tmp):
    """D2 of the first review: the browser's own arrangement (a hidden card) is byte for byte what it was after an agent's `place` is shown, the
    page shows the agent's change marked as such, and after --undo and a reload it shows the person's own arrangement, the card still hidden.
    If the person rearranges by hand while an agent's change is shown, their arrangement is what is kept and shown from then on."""
    fx = Fx(root, tmp)
    key = lay.KEY.replace("demo", fx.data.get("repo", "demo"))
    mine = json.dumps({"main": lay.DEFAULT["main"], "side": [n for n in lay.DEFAULT["side"] if n != "tokens"], "hide": ["tokens"]})
    tile = "!!document.querySelector('.deck > [data-c=merges]')"
    hidden = lambda pg: not any("tokens" in c for c in lay.layout_in(pg).values())   # noqa: E731
    fx.ok("place", "merges", "M")
    data = dict(fx.data, agent_ui=fx.mod.agent_ui_data(fx.repo))
    with browser(root, tmp, data, seed={key: mine}) as pg:
        expect(pg.evaluate("localStorage.getItem(%s)" % json.dumps(key)) == mine, "the person's entry is untouched after the load: %r" % pg.evaluate("localStorage.getItem(%s)" % json.dumps(key)))
        expect(pg.evaluate("!!document.querySelector('.agent-line')") and pg.evaluate(tile), "the agent's change is shown")
        expect(not hidden(pg), "while the agent's change is in force the page shows the agent's arrangement, not the person's")
    fx.ok("--undo")
    data = dict(fx.data, agent_ui=fx.mod.agent_ui_data(fx.repo))
    with browser(root, tmp, data, seed={key: mine}) as pg:
        expect(pg.evaluate("localStorage.getItem(%s)" % json.dumps(key)) == mine, "the person's entry is untouched after the undo")
        expect(not pg.evaluate(tile), "the agent's tile is gone")
        expect(hidden(pg), "after the undo the person's arrangement is back: the card is still hidden")
    # the person rearranges by hand while an agent's change is shown: their own arrangement is kept from then on and wins over the agent's
    fx.ok("place", "merges", "M")
    data = dict(fx.data, agent_ui=fx.mod.agent_ui_data(fx.repo))
    with browser(root, tmp, data, seed={key: mine}) as pg:
        lay.edit(pg)
        lay.tap(pg, '[data-f="tasks:up"], [data-f="needs:down"]')
        kept = pg.evaluate("localStorage.getItem(%s)" % json.dumps(key))
        expect(kept and kept != mine and json.loads(kept)["main"][0] == "map", "the hand arrangement starts from what is shown and becomes the person's own entry: %r" % kept)
        lay.carry(pg, [key, "uak-agent-own:" + fx.data.get("repo", "demo")])   # both keys the page wrote for this change (UAK-230)
        expect(pg.evaluate("localStorage.getItem(%s)" % json.dumps(key)) == kept, "kept across a reload")
        expect(lay.layout_in(pg)["main"][0] == "map", "and it is what the page shows after the reload, over the agent's: %r" % lay.layout_in(pg))
    return "browser, own layout kept, undone, hand edit"


def the_layout_survives_twenty_runs_under_load(root, tmp):
    """UAK-230: the case above failed by chance on CI (six times on 2026-12-01, twice on main) at its last assertion, the page showing the agent's
    order after the reload. The cause, captured at a failing run (localStorage after the reload): `uak-layout:<repo>` held the person's order,
    carried by lay.carry, but `uak-agent-own:<repo>`, the second key the page writes in the same change (agentOverride in js-23: "this revision
    is overridden by the person"), was not carried; Chromium commits localStorage to disk asynchronously, so a reload read none (None in 3 of 6
    probes under load), the marker was lost and the page, rightly by its own rule, drew the agent's layer over the person's order. The page
    is not at fault (it wrote both keys at once); the test must carry both, as its helper says. This runs that case twenty times beside CPU
    hogs, one after another in their own processes (one browser each; side by side they fail far less often: 1 of 20, against about half), and fails if any one run differs."""
    started = time.monotonic()
    hogs = [subprocess.Popen([sys.executable, "-c", "while True: pass"]) for _ in range(max(2, os.cpu_count() or 2))]
    cmd = [sys.executable, str(Path(__file__).resolve()), "--package", str(root), "--case", "the_humans_own_layout_survives_an_agents_change"]
    env = {k: v for k, v in os.environ.items() if not k.startswith("UAK_")}

    def once(_):
        r = subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=300, env=env)
        return r.stdout + r.stderr

    try:
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
            outs = list(pool.map(once, range(20)))
    finally:
        for h in hogs:
            h.kill()
            h.wait()
    if all("SKIP" in o and "(no browser)" in o for o in outs):
        raise NoBrowser()
    bad = [o for o in outs if "PASS the_humans_own_layout_survives_an_agents_change" not in o]
    expect(not bad, "%d of 20 runs differed under load: %s" % (len(bad), " | ".join(b.strip()[-300:] for b in bad[:2])))
    return "20 runs equal beside %d CPU hogs in %d s" % (len(hogs), time.monotonic() - started)


def two_agents_do_not_lose_a_change(root, tmp):
    """Several agents act at the same instant: the file is rewritten under one lock, so every action lands and the record has them all; a lock
    left by a dead process is taken over after its time."""
    fx = Fx(root, tmp)
    names = ["queue", "merges", "talk", "blockers", "cost", "clock"]
    procs = []
    for i, n in enumerate(names):
        env = dict(fx.env, UAK_AGENT="kit-a%d" % (i % 2 + 1))
        procs.append(subprocess.Popen([sys.executable, str(root / ".uak/bin/lib/dash.py"), "ui", "place", n, "M"], cwd=str(fx.repo), env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True))
    outs = [p.communicate(timeout=120) + (p.returncode,) for p in procs]
    expect(all(o[2] == 0 for o in outs), "every agent was served: %r" % [o[1] for o in outs if o[2]])
    expect(sorted(n for n, _ in fx.tiles()) == sorted(names), "no change was lost: %r" % fx.tiles())
    f = fx.file()
    expect(len(f["log"]) == len(names) and {e["who"] for e in f["log"]} == {"kit-a1", "kit-a2"}, "each recorded with who: %r" % [(e["who"], e["name"]) for e in f["log"]])
    expect(sorted(e["name"] for e in f["log"]) == sorted(names) and len({e["id"] for e in f["log"]}) == len(names), "and none twice")
    for _ in names:
        fx.ok("--undo")
    expect(fx.tiles() == [], "all of them can be taken back: %r" % fx.tiles())
    lock = fx.repo / ".git/uak-dash/agent-ui.lock"
    lock.write_text("pid 1", encoding="utf-8")
    old = time.time() - 600
    os.utime(str(lock), (old, old))
    r = fx.ui("place", "queue")
    expect(r.returncode == 0 and not lock.exists(), "a lock left long ago is taken over and released: %r %r" % (r.stderr, lock.exists()))
    lock.write_text("pid 1", encoding="utf-8")
    env = dict(fx.env, UAK_AGENT="kit-a1", UAK_UI_LOCK_WAIT="1")
    r = subprocess.run([sys.executable, str(root / ".uak/bin/lib/dash.py"), "ui", "place", "merges"], cwd=str(fx.repo), env=env, capture_output=True, text=True, timeout=60)
    expect(r.returncode != 0 and "--state" in r.stderr and r.stderr.startswith("ui:") and "merges" not in [n for n, _ in fx.tiles()], "a lock held now: the second is refused and told to read the state again: %r" % r.stderr)
    return None


def the_words_are_written_down(root, tmp):
    """AGENTS.md of the kit stays at 100 lines and tells an agent the commands exist; CLI.md, SECURITY.md and docs/DASHBOARD.md say what they do and never do;
    every visible string of the new part is a literal L('...') with a Spanish translation; the part and the page are within their bounds."""
    kit = root
    agents = (kit / "AGENTS.md").read_text(encoding="utf-8")
    expect(len(agents.splitlines()) <= 100 and "dash ui" in agents, "kit/AGENTS.md: %d lines, mentions dash ui" % len(agents.splitlines()))
    expect("dash ui" in (kit / ".uak/docs/CLI.md").read_text(encoding="utf-8"), "CLI.md lists the command")
    sec = (kit / ".uak/docs/SECURITY.md").read_text(encoding="utf-8")
    expect("dash ui" in sec and "team" in sec and "closed" in sec, "SECURITY.md says what an action can and cannot do")
    repo = root.parent
    if not (repo / "pages/dash/js-23-agent-changes.js").exists():
        return None   # an installed kit has no pages/
    d = (repo / "docs/DASHBOARD.md").read_text(encoding="utf-8")
    for word in ("uak dash ui", "--undo", "--state", "--actions", "agent-ui.json"):
        expect(word in d, "docs/DASHBOARD.md names %s" % word)
    part = (repo / "pages/dash/js-23-agent-changes.js").read_text(encoding="utf-8")
    expect(len(part.splitlines()) <= 600, "the part is within 600 lines")
    expect("innerHTML" not in part and "insertAdjacentHTML" not in part and "setInterval(" not in part, "text only, no timer")
    prelude = (repo / "pages/dash/js-01-prelude.js").read_text(encoding="utf-8")
    for s in re.findall(r"L\('((?:[^'\\]|\\.)*)'\)", part):
        expect(("'%s':" % s) in prelude, "L('%s') has its Spanish in js-01-prelude.js" % s)
    expect("dash/js-23-agent-changes.js" in (repo / "pages/dash/ORDER").read_text(encoding="utf-8"), "the part is in ORDER")
    expect(not re.search(r"[✓✔✕✖✗✘]", part), "no glyph marks")
    size = (root / ".uak/bin/lib/dash.html").stat().st_size
    expect(size <= 384 * 1024, "dash.html is %d bytes, within 384 KiB" % size)
    return None


TESTS = [an_agent_places_sizes_and_removes, an_agent_sets_an_accent_and_hides_a_part, the_state_is_what_the_page_shows, the_numbers_are_what_the_cards_show, an_unknown_value_is_refused_with_the_list,
         an_action_never_touches_the_team_layout, every_action_can_be_undone, the_page_says_which_agent_changed_what, two_agents_do_not_lose_a_change,
         a_lone_surrogate_is_refused_and_never_stops_the_page, the_humans_own_layout_survives_an_agents_change, the_layout_survives_twenty_runs_under_load, the_words_are_written_down]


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
        tmp = Path(tempfile.mkdtemp(prefix="uak-agui-"))
        started = time.monotonic()
        try:
            how = test(root, tmp)
            print("PASS %s (%s%.2fs)" % (test.__name__, (how + ", ") if how else "", time.monotonic() - started), flush=True)
        except NoBrowser:
            skipped += 1   # a case that needs Chromium and finds none: a counted skip in the form ci_select reads, never a PASS
            print("SKIP %s (no browser)" % test.__name__, flush=True)
        except Exception as exc:  # noqa: BLE001
            failed += 1
            print("FAIL %s (%s: %s)" % (test.__name__, type(exc).__name__, str(exc)[:1500]), flush=True)
        finally:
            shutil.rmtree(str(tmp), ignore_errors=True)
    if not ran:
        failed += 1
        print("FAIL no test ran (a file that runs nothing must not pass)")
    print("TEST_DASHBOARD_AGENT_UI_RESULT %s failed=%d skipped=%d" % ("PASS" if not failed else "FAIL", failed, skipped))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
