#!/usr/bin/env python3
"""UAK-317: an entry of the "needs a human" card whose reason carries a way-out command (the one marked with backticks by the gate,
UAK-261) shows the reason in words and, under it, that command alone in the copy box; the button copies exactly that command. An
entry with no command keeps the status command. Each case is drawn under node (the page's own script against a stub document) and,
when Playwright and Chromium are here, in Chromium (the clipboard is read; 320 px is measured; the copied command is run in a
fixture project). A Chromium case without a browser prints SKIP name (no browser), never PASS. No network."""
import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import test_dashboard_layout as lay
import test_dashboard_truth as truth
from test_dashboard_layout import NoBrowser, browser, classes, find, text_of
from test_hack import resolve_binary

CMD = "bash .uak/bin/uak integrate T-1"
LONG = "bash .uak/bin/uak integrate T-5 --reason " + " ".join(["a-reason-word-that-keeps-going-and-going"] * 5) + " " + "x" * 90
ENTRIES = [  # (task, reason, the command the card must hold or None)
    ("T-1", "The pull request was rewritten. Way out: a human merges it, then `%s` records it" % CMD, CMD),
    ("T-2", "needs a person", None),
    ("T-3", "Run `bash .uak/bin/uak status --task T-3` then `git fetch` again", "bash .uak/bin/uak status --task T-3"),
    ("T-5", "Too long to read. Run `%s` now" % LONG, LONG),
]


def board():
    d = truth.fixture_data(agents=2, tasks=5)   # T-1 CLAIMED, T-2 AVAILABLE, T-3 REVIEW, T-4 INTEGRATED, T-5 CLAIMED
    d["queue"] = [{"task": t, "state": "HUMAN", "reason": r, "at": d["generated"] - 50} for t, r, c in ENTRIES]
    return d


def entries(tree):
    """{task id: the li of the needs card that names it}"""
    out = {}
    for ul in find(tree, lambda t: t["t"] == "ul" and "need" in classes(t)):
        for li in [k for k in ul["k"] if k["t"] == "li"]:
            for tid in [e[0] for e in ENTRIES]:
                if text_of(find(li, lambda t: t["t"] == "b")[0]).startswith(tid):
                    out.setdefault(tid, li)
    return out


def boxes(li):
    return [(text_of(find(b, lambda t: t["t"] == "code")[0]), find(b, lambda t: t["t"] == "button")[0]) for b in find(li, lambda t: "cmd" in classes(t))]


def under_node(root, tmp):
    r = lay.page_load(root, tmp, [{"name": "sum", "tab": "sum"}], base=board())
    return None if r is None else entries(r[0]["tree"])


def the_way_out_command_is_its_own_line(root, tmp):
    got = under_node(root, tmp)
    if got is None:
        raise NoBrowser()
    assert sorted(got) == ["T-1", "T-2", "T-3", "T-5"], sorted(got)
    for tid, reason, cmd in ENTRIES:
        box = boxes(got[tid])
        assert len(box) == 1, "%s: one copy box: %r" % (tid, box)
        para = " ".join(text_of(p) for p in find(got[tid], lambda t: t["t"] == "p"))
        if cmd:
            assert box[0][0] == cmd, "%s: the box holds the command alone: %r" % (tid, box[0][0])
            assert cmd not in para and "`bash .uak/bin/uak" not in para, "%s: the words do not repeat it: %r" % (tid, para)
            assert para.strip(), "%s: the reason stays in words" % tid
        else:
            assert box[0][0] == "uak status --task " + tid and "person" in para, (tid, box, para)
    assert " ".join(text_of(p) for p in find(got["T-3"], lambda t: t["t"] == "p")) == "Run then git fetch again", "a second backtick span stays in the words"
    for tid, reason, cmd in ENTRIES:   # the box sits under the paragraph, in the same column, not in the right-hand cell
        text_cell = [k for k in got[tid]["k"] if find(k, lambda t: t["t"] == "p")][0]
        assert (find(text_cell, lambda t: "cmd" in classes(t)) != []) == bool(cmd), tid


def an_entry_without_a_command_copies_status(root, tmp):
    got = under_node(root, tmp)
    if got is None:
        raise NoBrowser()
    li = got["T-2"]
    cell = [k for k in li["k"] if "act" in classes(k)]
    assert cell and boxes(li)[0][0] == "uak status --task T-2", boxes(li)
    assert not [k for k in li["k"] if find(k, lambda t: "cmd" in classes(t)) and "act" not in classes(k)], "no box under the words"


def read_clipboard(pg):
    return pg.evaluate("() => navigator.clipboard.readText()")


def copy_copies_the_way_out_command(root, tmp):
    with browser(root, tmp, board()) as pg:
        pg.context.grant_permissions(["clipboard-read", "clipboard-write"])
        for tid, reason, cmd in ENTRIES:
            li = pg.locator("ul.need > li", has_text=tid + " ").first
            shown = li.locator(".cmd code").inner_text()
            assert shown == (cmd or "uak status --task " + tid), (tid, shown)
            li.locator(".cmd button").click()
            pg.wait_for_function("(c) => navigator.clipboard.readText().then(t => t === c)", arg=shown)
            assert read_clipboard(pg) == shown, "the clipboard holds what the box shows: %r" % read_clipboard(pg)
            assert pg.locator("ul.need > li", has_text=tid + " ").first.locator(".cmd button").get_attribute("title") == "Copied"
        assert not pg.errors, pg.errors


def a_long_command_wraps_at_320(root, tmp):
    with browser(root, tmp, board()) as pg:
        for width in (320, 1280):
            pg.set_viewport_size({"width": width, "height": 900})
            m = pg.evaluate("""() => { const li = [...document.querySelectorAll('ul.need > li')].find(x => x.textContent.includes('T-5 ')), c = li.querySelector('.cmd'), k = c.querySelector('code');
              return { page: document.documentElement.scrollWidth, win: innerWidth, box: c.getBoundingClientRect().right, li: li.getBoundingClientRect().right,
                       code: k.scrollWidth - k.clientWidth, lines: Math.round(k.getBoundingClientRect().height / parseFloat(getComputedStyle(k).fontSize)), text: k.textContent }; }""")
            assert m["page"] <= m["win"] and m["box"] <= m["li"] + 1 and m["code"] <= 0, "nothing runs past the card at %d px: %r" % (width, m)
            assert m["text"] == LONG, "wrapped, not cut: the whole command is in the box"
            if width == 320:
                assert m["lines"] > 2, "it wraps over several lines: %r" % m
        assert not pg.errors, pg.errors


def the_copied_command_runs(root, tmp):
    try:
        import playwright.sync_api  # noqa: F401  (no browser: skip before the fixture is built)
    except ImportError:
        raise NoBrowser()
    fx = lay.FixProject(root, tmp)
    data = fx.dash()
    cmd = "bash .uak/bin/uak status --task HACK-001"
    data = dict(data, repo="demo", queue=[{"task": "HACK-001", "state": "HUMAN", "reason": "A human must act, then `%s` shows it" % cmd, "at": data["generated"] - 5}])
    page = tmp / "page"
    page.mkdir()
    with browser(root, page, data) as pg:
        pg.context.grant_permissions(["clipboard-read", "clipboard-write"])
        pg.locator("ul.need > li", has_text="HACK-001").first.locator(".cmd button").click()
        pg.wait_for_function("(c) => navigator.clipboard.readText().then(t => t === c)", arg=cmd)
        pasted = read_clipboard(pg)
    done = subprocess.run([resolve_binary("bash"), "-c", pasted], cwd=str(fx.c), env=dict(os.environ, **fx.env), capture_output=True, text=True, timeout=120)
    assert pasted == cmd and done.returncode == 0, (pasted, done.returncode, done.stderr[-400:])
    assert done.stdout.startswith("HACK-001") or "HACK-001" in done.stdout.splitlines()[0], done.stdout[:400]
    assert "CLAIMED" in done.stdout and "Paths:" in done.stdout, "the kit's whole status answer: %r" % done.stdout[:600]


TESTS = [the_way_out_command_is_its_own_line, an_entry_without_a_command_copies_status, copy_copies_the_way_out_command, a_long_command_wraps_at_320, the_copied_command_runs]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    root = args.package.resolve()
    for key in [k for k in os.environ if k.startswith("UAK_")]:
        del os.environ[key]
    failed = skipped = 0
    for test in [t for t in TESTS if not args.case or t.__name__ in args.case]:
        tmp = Path(tempfile.mkdtemp(prefix="uak-wayout-"))
        started = time.monotonic()
        try:
            test(root, tmp)
            print("PASS %s (%.2fs)" % (test.__name__, time.monotonic() - started))
        except NoBrowser:
            skipped += 1
            print("SKIP %s (no browser)" % test.__name__)
        except Exception as exc:  # noqa: BLE001
            failed += 1
            print("FAIL %s (%s: %s)" % (test.__name__, type(exc).__name__, str(exc)[:1500]))
        finally:
            shutil.rmtree(str(tmp), ignore_errors=True)
    print("TEST_DASH_NEEDS_WAY_OUT_RESULT %s failed=%d skipped=%d" % ("PASS" if not failed else "FAIL", failed, skipped))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
