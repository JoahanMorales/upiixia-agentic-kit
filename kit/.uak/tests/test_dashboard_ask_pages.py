#!/usr/bin/env python3
"""UAK-237: two pages and one request. What a person reads when another page got there first must be true.

A page that presses Discard while another page's Apply runs is told the change was applied (and how to take it back), never shown an empty
field as if nothing happened; a Cancel pressed before the server named the request is never called "decided or replaced in another page";
eight Applies at the same instant apply once; an Apply racing a Discard ends applied once or not at all. The server is the real one
(threads against it); the fake coding tool of test_dashboard_ask.py answers; browser cases print `SKIP name (no browser)` without one."""
import argparse
import json
import os
import re
import shutil
import sys
import tempfile
import threading
import time
from pathlib import Path

from test_dashboard_ask import Tool, poll, steps, wizard_module
from test_dashboard_agent_ui import expect
from test_dashboard_layout import NoBrowser

SHOTS = os.environ.get("UAK_SHOTS", "")


def shot(pg, name):
    if SHOTS:
        Path(SHOTS).mkdir(parents=True, exist_ok=True)
        pg.screenshot(path=str(Path(SHOTS) / name), full_page=True)


def preview(tp, srv, tool, actions, sentence="A"):
    tool.answer({"actions": actions})
    expect(tp.post(srv, "/api/dash/ask", {"sentence": sentence})[0] == 202, "the sentence was taken")
    view = poll(tp, srv)
    expect(view["phase"] == "preview", "a preview waits: %r" % view)
    return view


def post_again(tp, srv, path, body):
    """A POST that answers 409 (an operation of the page holds the server for an instant) is sent again."""
    for _ in range(100):
        res = tp.post(srv, path, body)
        if res[0] != 409:
            break
        time.sleep(0.1)
    return res


class Held:
    """dash.ask_apply held until released (and counted), so that a second page acts while the first Apply runs."""

    def __init__(self, dash, hold=True, pause=0.0):
        self.dash, self.real, self.calls = dash, dash.ask_apply, 0
        self.inside, self.release, self.hold, self.pause = threading.Event(), threading.Event(), hold, pause
        self.lock = threading.Lock()

    def __enter__(self):
        def wrapped(*args, **kwargs):
            with self.lock:
                self.calls += 1
            self.inside.set()
            if self.hold:
                self.release.wait(30)
            time.sleep(self.pause)
            return self.real(*args, **kwargs)
        self.dash.ask_apply = wrapped
        return self

    def __exit__(self, *args):
        self.release.set()
        self.dash.ask_apply = self.real


def setup(root, tmp):
    import test_setup_planning as tp
    wizard = wizard_module(root)
    target, _ = tp.project(root, tmp)
    tool = Tool(tmp)
    return tp, wizard, target, tool


def a_discard_that_lost_says_it_was_applied(root, tmp):
    import test_setup_guide as guide
    tp, wizard, target, tool = setup(root, tmp)
    saved = os.environ.get("PATH", "")
    os.environ["PATH"] = tool.path()
    record = target / ".git/uak-dash/agent-ui.json"
    dash = wizard.MODULE.dashboard_module()
    found = guide.chromium()
    try:
        with wizard.LiveServer(str(target)) as srv, Held(dash) as held:
            expect(tp.post(srv, "/api/inspect", {"target": str(target)})[0] == 200, "inspect")
            a = preview(tp, srv, tool, [["place", "queue", "L"]])
            # the server: a Discard that arrives while the Apply runs, and one that arrives after it, are refused with the truth
            result = {}
            applier = threading.Thread(target=lambda: result.update(zip(("status", "body"), tp.post(srv, "/api/dash/ask/apply", {"id": a["id"]}))))
            applier.start()
            expect(held.inside.wait(10), "the Apply is running")
            status, body = tp.post(srv, "/api/dash/ask/discard", {"id": a["id"]})
            expect(status == 400 and body.get("stale") is True and "is being applied right now" in body.get("error", "") and "dash ui --undo" in body.get("error", ""),
                   "a Discard during the Apply says it is being applied, and how to take it back: %r %r" % (status, body))
            expect("discarded" not in body, "it never answers discarded: false: %r" % body)
            held.release.set()
            applier.join(20)
            expect(result.get("status") == 200 and result["body"].get("applied") == 1, "the Apply finished: %r" % result)
            status, body = tp.post(srv, "/api/dash/ask/discard", {"id": a["id"]})
            expect(status == 400 and body.get("stale") is True and "was applied" in body.get("error", "") and "another page" not in body.get("error", "") and "dash ui --undo" in body.get("error", ""),
                   "a Discard after the Apply says it was applied: %r %r" % (status, body))
            expect(len(json.loads(record.read_text(encoding="utf-8"))["log"]) == 1, "the change stays applied once")
            if not found:
                raise NoBrowser()
            # the page: it shows the sentence, in English and in Spanish, not an empty field as if nothing had been applied
            sync_playwright, kwargs = found
            held.release.clear()
            held.inside.clear()
            b = None
            with sync_playwright() as p:
                b = p.chromium.launch(args=["--no-sandbox"], **kwargs)
                try:
                    ctx = b.new_context(viewport={"width": 1280, "height": 1100}, reduced_motion="reduce", locale="en-US")
                    pg = ctx.new_page()
                    b_view = preview(tp, srv, tool, [["place", "merges", "M"]], "B")
                    pg.goto("http://127.0.0.1:%d/?step=dashboard#code=%s" % (srv.server_port, srv.new_code()))
                    pg.wait_for_selector("#dash-ask-preview li", state="visible", timeout=20000)
                    shown = tp.get(srv, "/api/dash/ask")[1]
                    # this page does not look again until it presses Discard (the moment between two of its looks)
                    pg.route("**/api/dash/ask", lambda route: route.fulfill(status=200, content_type="application/json", body=json.dumps(shown))
                             if route.request.method == "GET" else route.continue_())
                    other = {}
                    def apply_other():   # the page's own look at the dashboard may hold the server for an instant (409): ask again
                        for _ in range(100):
                            res = tp.post(srv, "/api/dash/ask/apply", {"id": b_view["id"]})
                            if res[0] != 409:
                                break
                            time.sleep(0.1)
                        other.update(zip(("status", "body"), res))
                    t = threading.Thread(target=apply_other)
                    t.start()
                    expect(held.inside.wait(10), "the other page's Apply is running: %r" % (other,))
                    pg.unroute("**/api/dash/ask")   # from here on the page sees the real server
                    pg.evaluate("document.getElementById('dash-ask-discard').click()")   # at once: the page looks again every 2 s and would see "applying" first
                    pg.wait_for_selector("#dash-ask-changed", state="visible", timeout=10000)
                    note = pg.evaluate("document.getElementById('dash-ask-changed').textContent")
                    expect("is being applied right now" in note and "dash ui --undo" in note and "decided or replaced" not in note and "No change is waiting" not in note, "it says it was applied: %r" % note)
                    shot(pg, "discard-lost-en.png")
                    pg.evaluate("UAKWorkspace.setLanguage('es')")
                    note = pg.evaluate("document.getElementById('dash-ask-changed').textContent")
                    expect("se está aplicando ahora mismo" in note and "dash ui --undo" in note and not re.search(r"\b(applied|another page|change)\b", note), "in Spanish: %r" % note)
                    shot(pg, "discard-lost-es.png")
                    held.release.set()
                    t.join(20)
                    expect(other.get("status") == 200, "the other Apply finished: %r" % other)
                    ctx.close()
                finally:
                    b.close()
    finally:
        os.environ["PATH"] = saved
        tool.close()
    return "server, then browser, English and Spanish"


def a_cancel_before_the_answer_is_not_called_stale(root, tmp):
    import test_setup_guide as guide
    found = guide.chromium()
    if not found:
        raise NoBrowser()
    sync_playwright, kwargs = found
    tp, wizard, target, tool = setup(root, tmp)
    saved = os.environ.get("PATH", "")
    os.environ["PATH"] = tool.path()
    try:
        with wizard.LiveServer(str(target)) as srv, sync_playwright() as p:
            expect(tp.post(srv, "/api/inspect", {"target": str(target)})[0] == 200, "inspect")
            b = p.chromium.launch(args=["--no-sandbox"], **kwargs)
            try:
                ctx = b.new_context(viewport={"width": 1280, "height": 1100}, reduced_motion="reduce", locale="en-US")
                pg = ctx.new_page()
                pg.goto("http://127.0.0.1:%d/?step=dashboard#code=%s" % (srv.server_port, srv.new_code()))
                pg.wait_for_selector("#dash-ask-sentence", state="visible", timeout=20000)
                held = []
                pg.route("**/api/dash/ask", lambda route: held.append(route) if route.request.method == "POST" else route.continue_())
                tool.say("slow", seconds=1, text=json.dumps({"actions": [["place", "queue", "L"]]}))
                pg.fill("#dash-ask-sentence", "the review queue, large")
                pg.click("#dash-ask-go")
                pg.wait_for_selector("#dash-ask-wait", state="visible", timeout=5000)
                end = time.monotonic() + 10
                while not held and time.monotonic() < end:
                    pg.wait_for_timeout(50)
                expect(held, "the sentence is on its way, the server has not answered")
                pg.click("#dash-ask-cancel")   # no id yet
                shot(pg, "cancel-before-answer.png")
                held[0].continue_()   # the server now takes the sentence and names the request
                pg.wait_for_timeout(4000)   # the tool takes 1 s: whatever the page did has happened
                now = tp.get(srv, "/api/dash/ask")[1]
                expect(now["phase"] == "idle", "the request that arrived afterwards was discarded: %r" % now)
                expect(pg.evaluate("document.getElementById('dash-ask-changed').hidden"), "no notice: %r" % pg.evaluate("document.getElementById('dash-ask-changed').textContent"))
                expect("decided or replaced" not in pg.evaluate("document.body.innerText"), "never called stale")
                expect(pg.is_visible("#dash-ask-sentence") and pg.is_hidden("#dash-ask-wait"), "the field is open again")
                # a preview that already arrived is discarded the same way; and a new sentence works afterwards
                tool.answer({"actions": [["place", "merges", "M"]]})
                held.clear()
                pg.fill("#dash-ask-sentence", "the last integrations")
                pg.unroute("**/api/dash/ask")
                pg.click("#dash-ask-go")
                pg.wait_for_selector("#dash-ask-preview li", state="visible", timeout=30000)
                ctx.close()
            finally:
                b.close()
    finally:
        os.environ["PATH"] = saved
        tool.close()
    return "browser, Cancel before the id, discarded when it arrives"


def eight_applies_at_once_apply_once(root, tmp):
    tp, wizard, target, tool = setup(root, tmp)
    saved = os.environ.get("PATH", "")
    os.environ["PATH"] = tool.path()
    record = target / ".git/uak-dash/agent-ui.json"
    dash = wizard.MODULE.dashboard_module()
    try:
        with wizard.LiveServer(str(target)) as srv, Held(dash, hold=False, pause=0.3) as held:
            expect(tp.post(srv, "/api/inspect", {"target": str(target)})[0] == 200, "inspect")
            a = preview(tp, srv, tool, [["place", "queue", "L"]])
            barrier, out = threading.Barrier(8), []

            def go():
                barrier.wait(10)
                out.append(tp.post(srv, "/api/dash/ask/apply", {"id": a["id"]}))
            threads = [threading.Thread(target=go) for _ in range(8)]
            for t in threads:
                t.start()
            for t in threads:
                t.join(30)
            ok = [o for o in out if o[0] == 200]
            refused = [o for o in out if o[0] == 400 and o[1].get("stale") is True]
            expect(len(out) == 8 and len(ok) == 1 and len(refused) == 7, "one applied, seven refused: %r" % out)
            expect(ok[0][1].get("applied") == 1 and held.calls == 1, "the change was applied once: %r %d" % (ok, held.calls))
            entries = json.loads(record.read_text(encoding="utf-8"))["log"]
            expect([(e["act"], e["name"]) for e in entries] == [("place", "queue")], "one record: %r" % entries)
    finally:
        os.environ["PATH"] = saved
        tool.close()
    return "server, 8 threads"


def an_apply_racing_a_discard_ends_whole(root, tmp):
    tp, wizard, target, tool = setup(root, tmp)
    saved = os.environ.get("PATH", "")
    os.environ["PATH"] = tool.path()
    record = target / ".git/uak-dash/agent-ui.json"
    dash = wizard.MODULE.dashboard_module()
    seen = set()
    try:
        with wizard.LiveServer(str(target)) as srv, Held(dash, hold=False) as held:
            expect(tp.post(srv, "/api/inspect", {"target": str(target)})[0] == 200, "inspect")
            for round_ in range(12):
                before = held.calls
                placed = record.exists() and bool(json.loads(record.read_text(encoding="utf-8"))["log"])
                a = preview(tp, srv, tool, [["size", "queue", "SML"[round_ % 3]]] if placed else [["place", "queue", "L"]], "R%d" % round_)
                barrier, res = threading.Barrier(2), {}

                def apply():
                    barrier.wait(10)
                    res["apply"] = tp.post(srv, "/api/dash/ask/apply", {"id": a["id"]})

                def discard():
                    barrier.wait(10)
                    if round_ % 2:
                        time.sleep(0.002)
                    res["discard"] = tp.post(srv, "/api/dash/ask/discard", {"id": a["id"]})
                threads = [threading.Thread(target=apply), threading.Thread(target=discard)]
                for t in threads:
                    t.start()
                for t in threads:
                    t.join(30)
                (as_, ab), (ds, db) = res["apply"], res["discard"]
                applied = as_ == 200 and ab.get("applied") == 1
                gone = ds == 200 and db.get("discarded") is True
                expect(applied != gone, "applied once or not at all, never both or neither: %r %r" % (res["apply"], res["discard"]))
                if applied:
                    expect(ds == 400 and db.get("stale") is True and "applied" in db.get("error", "") and "another page" not in db.get("error", ""), "the loser is told: %r" % (res["discard"],))
                    expect(held.calls == before + 1, "applied once")
                else:
                    expect(as_ == 400 and ab.get("stale") is True and held.calls == before, "nothing applied: %r" % (res["apply"],))
                seen.add("applied" if applied else "discarded")
                entries = json.loads(record.read_text(encoding="utf-8"))["log"] if record.exists() else []
                expect(len(entries) == held.calls, "the record has one entry per Apply that ran: %d %d" % (len(entries), held.calls))
                expect(tp.get(srv, "/api/dash/ask")[1]["phase"] in ("idle", "applied"), "the request is not stuck: %r" % tp.get(srv, "/api/dash/ask")[1])
                tp.post(srv, "/api/dash/ask/discard", {"id": a["id"]})
    finally:
        os.environ["PATH"] = saved
        tool.close()
    return "server, 12 races, ended %s" % "+".join(sorted(seen))

def a_discard_cannot_be_pressed_during_its_own_apply(root, tmp):
    """UAK-242: the page that presses Apply cannot press Discard until the Apply ends; and the server, which cannot know which page applies,
    never says "from another page"."""
    import test_setup_guide as guide
    tp, wizard, target, tool = setup(root, tmp)
    saved = os.environ.get("PATH", "")
    os.environ["PATH"] = tool.path()
    dash = wizard.MODULE.dashboard_module()
    found = guide.chromium()
    real = dash.ask_apply
    try:
        with wizard.LiveServer(str(target)) as srv, Held(dash) as held:
            expect(tp.post(srv, "/api/inspect", {"target": str(target)})[0] == 200, "inspect")
            # the server: a Discard during an Apply and after it says the change is being applied / was applied, not where from
            a = preview(tp, srv, tool, [["place", "queue", "L"]])
            applier = threading.Thread(target=lambda: post_again(tp, srv, "/api/dash/ask/apply", {"id": a["id"]}))
            applier.start()
            expect(held.inside.wait(10), "the Apply is running")
            status, body = tp.post(srv, "/api/dash/ask/discard", {"id": a["id"]})
            err = body.get("error", "")
            expect(status == 400 and body.get("stale") is True and "is being applied right now" in err and "another page" not in err, "during: %r" % err)
            held.release.set()
            applier.join(20)
            status, body = tp.post(srv, "/api/dash/ask/discard", {"id": a["id"]})
            err = body.get("error", "")
            expect(status == 400 and "was applied" in err and "another page" not in err, "after: %r" % err)
            if not found:
                raise NoBrowser()
            sync_playwright, kwargs = found
            with sync_playwright() as p:
                b = p.chromium.launch(args=["--no-sandbox"], **kwargs)
                try:
                    ctx = b.new_context(viewport={"width": 1280, "height": 1100}, reduced_motion="reduce", locale="en-US")
                    for outcome, lang in (("applied", "en"), ("failed", "en"), ("failed", "es")):
                        held.release.clear()
                        held.inside.clear()
                        held.real = (lambda *args, **kwargs: (_ for _ in ()).throw(KeyError("boom"))) if outcome == "failed" else real
                        preview(tp, srv, tool, [["size", "queue", "S"]], "own %s" % outcome)
                        pg = ctx.new_page()   # a new page: the same address with another code in it would not load again
                        pg.goto("http://127.0.0.1:%d/?step=dashboard#code=%s" % (srv.server_port, srv.new_code()))
                        pg.wait_for_selector("#dash-ask-preview li", state="visible", timeout=20000)
                        pg.wait_for_load_state("networkidle")
                        pg.evaluate("UAKWorkspace.setLanguage('%s')" % lang)
                        tp.wait_idle(srv, 30)   # a check the page started holds the server for an instant: Apply would answer 409
                        pg.click("#dash-ask-apply")
                        held.inside.wait(10)
                        expect(held.inside.is_set(), "the page's own Apply is running (%s): %s" % (outcome, pg.evaluate("document.getElementById('dash-ask-error').textContent")))
                        expect(pg.is_disabled("#dash-ask-discard"), "Discard cannot be pressed while this page's Apply runs")
                        shot(pg, "own-apply-running-%s.png" % lang if outcome == "applied" else "own-apply-running-failed-%s.png" % lang)
                        pg.evaluate("document.getElementById('dash-ask-discard').click()")
                        pg.wait_for_timeout(300)
                        expect(tp.get(srv, "/api/dash/ask")[1]["phase"] == "applying", "the click did nothing: %r" % tp.get(srv, "/api/dash/ask")[1])
                        held.release.set()
                        if outcome == "applied":
                            pg.wait_for_selector("#dash-ask-applied", state="visible", timeout=20000)
                            shot(pg, "own-apply-applied-en.png")
                        else:
                            pg.wait_for_selector("#dash-ask-error", state="visible", timeout=20000)
                            expect(not pg.is_disabled("#dash-ask-discard"), "Discard is pressable again once the Apply ended")
                            text = pg.evaluate("document.getElementById('dash-ask-error').textContent")
                            if lang == "en":
                                expect("stopped before it finished" in text and "takes back the last action; run it again for the one before." in text, "it says what happened: %r" % text)
                            else:
                                expect("se detuvo antes de terminar" in text and "deshace la última acción; vuelve a ejecutarlo para deshacer la anterior." in text
                                       and not re.search(r"\b(takes|change|action)\b", text), "in Spanish: %r" % text)
                            shot(pg, "own-apply-failed-%s.png" % lang)
                        pg.close()
                    ctx.close()
                finally:
                    held.real = real   # the next case runs against the same module
                    b.close()
    finally:
        os.environ["PATH"] = saved
        tool.close()
    return "server, then browser, English and Spanish"


def the_undo_sentence_says_what_one_run_does(root, tmp):
    """UAK-242: `uak dash ui --undo` takes back the last action, not each change: every sentence that names it says so and says to run it again."""
    import subprocess
    tp, wizard, target, tool = setup(root, tmp)
    saved = os.environ.get("PATH", "")
    os.environ["PATH"] = tool.path()
    record = target / ".git/uak-dash/agent-ui.json"
    dash = wizard.MODULE.dashboard_module()
    real = dash.ask_apply
    try:
        with wizard.LiveServer(str(target)) as srv, Held(dash, hold=False) as held:
            expect(tp.post(srv, "/api/inspect", {"target": str(target)})[0] == 200, "inspect")
            texts = {}
            a = preview(tp, srv, tool, [["place", "queue", "L"], ["place", "merges", "M"]])
            res = post_again(tp, srv, "/api/dash/ask/apply", {"id": a["id"]})
            expect(res[1].get("applied") == 2, "two actions applied: %r" % (res,))
            texts["after"] = tp.post(srv, "/api/dash/ask/discard", {"id": a["id"]})[1].get("error", "")
            held.hold = True
            held.inside.clear()
            b = preview(tp, srv, tool, [["size", "queue", "S"]])
            applier = threading.Thread(target=lambda: post_again(tp, srv, "/api/dash/ask/apply", {"id": b["id"]}))
            applier.start()
            expect(held.inside.wait(10), "the Apply is running")
            texts["during"] = tp.post(srv, "/api/dash/ask/discard", {"id": b["id"]})[1].get("error", "")
            held.release.set()
            applier.join(20)
            held.real = lambda *args, **kwargs: (_ for _ in ()).throw(KeyError("boom"))
            held.hold = False
            c = preview(tp, srv, tool, [["size", "queue", "M"]])
            texts["crash"] = tp.post(srv, "/api/dash/ask/apply", {"id": c["id"]})[1].get("error", "")
            held.real = real
            for name, text in texts.items():
                expect("--undo takes back the last action" in text and "run it again for the one before" in text and "each change" not in text, "%s: %r" % (name, text))
            # and it is true: one run takes back one action of the two the first change made
            before = len(json.loads(record.read_text(encoding="utf-8"))["log"])
            r = subprocess.run([sys.executable, str(root / ".uak/bin/lib/dash.py"), "ui", "--undo"], cwd=str(target), capture_output=True, text=True, timeout=60)
            expect(r.returncode == 0, "undo: %r %r" % (r.stdout, r.stderr))
            expect(len(json.loads(record.read_text(encoding="utf-8"))["log"]) == before - 1, "one run takes back one action, not the whole change")
    finally:
        os.environ["PATH"] = saved
        tool.close()
    return "server, the sentences and one real --undo"


SEEN_AND_ENABLED = """(id) => {
  const e = document.getElementById(id);
  if (!e) return "it is not in the page";
  for (let n = e; n; n = n.parentElement) {
    const st = getComputedStyle(n);
    if (n.hidden || st.display === "none") return "it is hidden (" + (n === e ? "itself" : (n.id || n.tagName)) + ")";
    if (st.visibility === "hidden" || st.visibility === "collapse") return "its visibility is hidden";
    if (Number(st.opacity) === 0) return "it is transparent";
  }
  const r = e.getBoundingClientRect();
  if (r.width < 1 || r.height < 1) return "it has no size";
  if (e.disabled || e.getAttribute("aria-disabled") === "true" || e.closest("fieldset[disabled]")) return "it is disabled";
  e.scrollIntoView({block: "center", inline: "center"});
  const q = e.getBoundingClientRect(), top = document.elementFromPoint(q.left + q.width / 2, q.top + q.height / 2);
  if (!top || !(top === e || e.contains(top))) return "it is covered by " + (top ? (top.id || top.tagName) : "nothing");
  return "";
}"""


def seen_and_enabled(pg, element_id):
    """UAK-286: "" when a person could press the element (in the page, shown, with a size, not disabled, not covered), else why not."""
    return pg.evaluate(SEEN_AND_ENABLED, element_id)


def a_person_can_press_what_the_test_presses(root, tmp):
    """UAK-286: the walk of a_discard_that_lost_says_it_was_applied, but at the moment of the press Discard is in the page, shown and enabled.
    Where the page's own look already hid it (it saw the Apply), the case waits for what a person would then see and says which state it met."""
    import test_setup_guide as guide
    found = guide.chromium()
    if not found:
        raise NoBrowser()
    sync_playwright, kwargs = found
    tp, wizard, target, tool = setup(root, tmp)
    saved = os.environ.get("PATH", "")
    os.environ["PATH"] = tool.path()
    dash = wizard.MODULE.dashboard_module()
    try:
        with wizard.LiveServer(str(target)) as srv, Held(dash) as held, sync_playwright() as p:
            expect(tp.post(srv, "/api/inspect", {"target": str(target)})[0] == 200, "inspect")
            b_view = preview(tp, srv, tool, [["place", "merges", "M"]], "B")
            b = p.chromium.launch(args=["--no-sandbox"], **kwargs)
            try:
                ctx = b.new_context(viewport={"width": 1280, "height": 1100}, reduced_motion="reduce", locale="en-US")
                pg = ctx.new_page()
                pg.goto("http://127.0.0.1:%d/?step=dashboard#code=%s" % (srv.server_port, srv.new_code()))
                pg.wait_for_selector("#dash-ask-preview li", state="visible", timeout=20000)
                shown = tp.get(srv, "/api/dash/ask")[1]
                pg.route("**/api/dash/ask", lambda route: route.fulfill(status=200, content_type="application/json", body=json.dumps(shown))
                         if route.request.method == "GET" else route.continue_())
                t = threading.Thread(target=lambda: post_again(tp, srv, "/api/dash/ask/apply", {"id": b_view["id"]}))
                t.start()
                expect(held.inside.wait(10), "the other page's Apply is running")
                pg.unroute("**/api/dash/ask")
                why = seen_and_enabled(pg, "dash-ask-discard")
                if why:   # not pressable now: wait for what a person would see instead, and say which state this was
                    pg.wait_for_selector("#dash-ask-changed", state="visible", timeout=10000)
                    met = "the page's note %r (Discard was not pressable: %s)" % (pg.evaluate("document.getElementById('dash-ask-changed').textContent"), why)
                    expect(False, "a person could not press Discard at the moment of the press: %s" % met)
                pg.evaluate("document.getElementById('dash-ask-discard').click()")
                pg.wait_for_selector("#dash-ask-changed", state="visible", timeout=10000)
                expect("is being applied right now" in pg.evaluate("document.getElementById('dash-ask-changed').textContent"), "the press was answered with the truth")
                held.release.set()
                t.join(20)
                ctx.close()
            finally:
                b.close()
    finally:
        os.environ["PATH"] = saved
        tool.close()
    return "browser, Discard shown and enabled at the press"


TESTS = [a_discard_that_lost_says_it_was_applied, a_cancel_before_the_answer_is_not_called_stale, eight_applies_at_once_apply_once,
         an_apply_racing_a_discard_ends_whole, a_discard_cannot_be_pressed_during_its_own_apply, the_undo_sentence_says_what_one_run_does, a_person_can_press_what_the_test_presses]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    root = args.package.resolve()
    for key in [k for k in os.environ if k.startswith("UAK_") and k != "UAK_SHOTS"]:
        del os.environ[key]
    failed = ran = skipped = 0
    for test in [t for t in TESTS if not args.case or t.__name__ in args.case]:
        ran += 1
        tmp = Path(tempfile.mkdtemp(prefix="uak-ask-pages-"))
        started = time.monotonic()
        try:
            how = test(root, tmp)
            print("PASS %s (%s%.2fs)" % (test.__name__, (how + ", ") if how else "", time.monotonic() - started), flush=True)
        except NoBrowser:
            skipped += 1
            print("SKIP %s (no browser)" % test.__name__, flush=True)
        except Exception as exc:  # noqa: BLE001
            failed += 1
            print("FAIL %s (%s: %s)" % (test.__name__, type(exc).__name__, str(exc)[:1500]), flush=True)
        finally:
            shutil.rmtree(str(tmp), ignore_errors=True)
    if not ran:
        failed += 1
        print("FAIL no test ran (a file that runs nothing must not pass)")
    print("TEST_DASHBOARD_ASK_PAGES_RESULT %s failed=%d skipped=%d" % ("PASS" if not failed else "FAIL", failed, skipped))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
