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
            expect(status == 400 and body.get("stale") is True and "applied from another page" in body.get("error", "") and "dash ui --undo" in body.get("error", ""),
                   "a Discard during the Apply says it is being applied, and how to take it back: %r %r" % (status, body))
            expect("discarded" not in body, "it never answers discarded: false: %r" % body)
            held.release.set()
            applier.join(20)
            expect(result.get("status") == 200 and result["body"].get("applied") == 1, "the Apply finished: %r" % result)
            status, body = tp.post(srv, "/api/dash/ask/discard", {"id": a["id"]})
            expect(status == 400 and body.get("stale") is True and "was applied from another page" in body.get("error", "") and "dash ui --undo" in body.get("error", ""),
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
                    pg.click("#dash-ask-discard")
                    pg.wait_for_selector("#dash-ask-changed", state="visible", timeout=10000)
                    note = pg.evaluate("document.getElementById('dash-ask-changed').textContent")
                    expect("applied from another page" in note and "dash ui --undo" in note and "decided or replaced" not in note and "No change is waiting" not in note, "it says it was applied: %r" % note)
                    shot(pg, "discard-lost-en.png")
                    pg.evaluate("UAKWorkspace.setLanguage('es')")
                    note = pg.evaluate("document.getElementById('dash-ask-changed').textContent")
                    expect("se está aplicando desde otra página" in note and "dash ui --undo" in note and not re.search(r"\b(applied|another page|change)\b", note), "in Spanish: %r" % note)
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
                    expect(ds == 400 and db.get("stale") is True and "applied from another page" in db.get("error", ""), "the loser is told: %r" % (res["discard"],))
                    expect(held.calls == before + 1, "applied once")
                else:
                    expect(as_ == 400 and ab.get("stale") is True and held.calls == before, "nothing applied: %r" % (res["apply"],))
                seen.add("applied" if applied else "discarded")
                entries = json.loads(record.read_text(encoding="utf-8"))["log"] if record.exists() else []
                expect(len(entries) == held.calls, "the record has one entry per Apply that ran: %d %d" % (len(entries), held.calls))
                expect(tp.get(srv, "/api/dash/ask")[1]["phase"] in ("idle", "applied"), "the request is not stuck: %r" % tp.get(srv, "/api/dash/ask")[1])
                tp.post(srv, "/api/dash/ask/discard", {"id": a["id"]})
                if entries:
                    dash.ui_undo_all = None
    finally:
        os.environ["PATH"] = saved
        tool.close()
    return "server, 12 races, ended %s" % "+".join(sorted(seen))


TESTS = [a_discard_that_lost_says_it_was_applied, a_cancel_before_the_answer_is_not_called_stale, eight_applies_at_once_apply_once,
         an_apply_racing_a_discard_ends_whole]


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
