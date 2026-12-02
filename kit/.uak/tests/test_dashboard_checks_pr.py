#!/usr/bin/env python3
"""UAK-235: what the dashboard takes as a pull request: three answers from ONE function (`task_prs`), for the Checks component
(`checks_refresh`) and the card's empty state (`un_empty`, via `un_checks`).
  1 a pull request the kit reads: `https://github.com/O/R/pull/N` exactly, or a number (`12`, `#12`)
  2 an address it cannot read: `scheme://` plus text without spaces (the page's `ckIsPr`) that is not answer 1: another forge, another GitHub
    host, http, uppercase host or scheme, and a GitHub pull request URL with `/files`, `/commits`, a query or a fragment (not stripped)
  3 none: not an address (`-`, `none` in any case, a branch, empty, spaces, a bare word, `0`, `#`, two URLs, a URL with a space).
State: a pull request of answer 1 among the open tasks decides; else any address of answer 2 gives `no_forge`; only none everywhere gives
`no_prs`. The page's rule is read from the generated page and run under node on every row of the table. No request leaves this machine."""
import importlib.util
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

LIB = Path(__file__).resolve().parent.parent / "bin" / "lib" / "dash.py"
spec = importlib.util.spec_from_file_location("dash_checks_pr", str(LIB))
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

GH = "https://github.com/o/r"
HTML = LIB.parent / "dash.html"
# (value of the PR field, answer: 1 a pull request the kit reads, 2 an address it cannot read, 3 none)
TABLE = [
    ("-", 3), ("none", 3), ("None", 3), ("NONE", 3), ("", 3), ("   ", 3), ("feat/x", 3), ("feat/uak-235", 3), ("word", 3), ("#", 3), ("0", 3),
    ("12", 1), ("#12", 1), (" 12 ", 1), ("12x", 3), ("1 2", 3),
    (GH + "/pull/12", 1), (GH + "/pull/12  ", 1), (GH + "/pull/12\n", 1), ("\n" + GH + "/pull/12", 1), (GH + "/pull/0", 2),
    (GH + "/pull/12\nfeat/x", 3), (GH + "/pull/12 https://gitlab.com/o/r/-/merge_requests/1", 3), ("https://gitlab.com/o/a b", 3),
    (GH, 2), (GH + "/", 2), (GH + "/commit/0123456789abcdef0123456789abcdef01234567", 2), (GH + "/tree/main", 2), (GH + "/issues/12", 2),
    (GH + "/pull/12/files", 2), (GH + "/pull/12/commits", 2), (GH + "/pull/12?x=1", 2), (GH + "/pull/12#issuecomment-1", 2),
    ("https://gitlab.com/o/r/-/merge_requests/12", 2), ("https://github.example.com/o/r/pull/12", 2), ("https://www.github.com/o/r/pull/12", 2),
    ("https://GITHUB.com/o/r/pull/12", 2), ("HTTPS://github.com/o/r/pull/12", 2), ("http://github.com/o/r/pull/12", 2),
    ("git+ssh://git@github.com/o/r", 2), ("feat/a://b", 3),
]
SENTENCE = {1: "no GitHub repository is read from the remote", 2: "no open task links one in this form", 3: "No task has an open pull request"}
STATE = {1: "no_forge", 2: "no_forge", 3: "no_prs"}


def task(pr, state="CLAIMED", i=1):
    return {"id": "T-%d" % i, "state": state, "pr": pr, "title": "t"}


def answer(value):
    t = [task(value)]
    return 1 if mod.task_prs(t, "o/r") or mod.task_prs(t) else 2 if mod.task_prs(t, other=True) else 3


def a_dash_is_not_a_pull_request():
    for value, want in TABLE:
        got = answer(value)
        assert got == want, "task_prs for %r: answer %d, expected %d" % (value, got, want)
        # the answers exclude each other: a pull request the kit reads is never also an address it cannot read
        assert bool(mod.task_prs([task(value)], other=True)) == (want == 2), "task_prs other for %r" % value
    assert [n for _, n, _ in mod.task_prs([task("#12")], "o/r")] == [12]
    assert mod.task_prs([task(GH + "/pull/12")], "x/y") == []
    # a closed task's value counts for nothing, whatever it says
    for v in (GH + "/pull/12", "https://gitlab.com/o/r/-/merge_requests/1"):
        assert not mod.task_prs([task(v, "INTEGRATED")], "o/r") and not mod.task_prs([task(v, "CANCELLED")], other=True)
    # a value that is not text does not raise: None is none, the others are read as their text
    for v, want in ((None, 3), (12, 1), (0, 3), (["https://gitlab.com/o/r"], 3), ({"a": 1}, 3), (1.5, 3), (True, 3)):
        assert answer(v) == want, "non-string %r: %d, expected %d" % (v, answer(v), want)
        mod.checks_refresh("/nonexistent-out", [task(v)], None, now=1)
        mod.un_checks({"checks": {"state": "no_forge"}, "tasks": [task(v)]})
    t = {"id": "T-9", "state": "CLAIMED"}   # no PR key at all
    assert mod.task_prs([t]) == [] and mod.task_prs([t], other=True) == []


def each_value_gives_its_state():
    for value, want in TABLE:
        for slug in (None, ""):
            ch = mod.checks_refresh("/nonexistent-out", [task(value)], slug, now=1)
            assert ch["state"] == STATE[want], "Checks for %r with no forge: %r, expected %r" % (value, ch["state"], STATE[want])
        card = mod.un_checks({"checks": ch, "tasks": [task(value)]})
        assert ("(%s)" % STATE[want]) in card["why"], "the card for %r: %r" % (value, card)
    # (a) all none; (b) one address the kit cannot read among nones; (c) one readable pull request among the rest
    a = [task("-"), task("none", i=2), task("feat/x", i=3), task("", i=4)]
    b = a + [task("https://gitlab.com/o/r/-/merge_requests/12", i=5)]
    c = b + [task("#7", i=6)]
    for tasks, want in ((a, "no_prs"), (b, "no_forge"), (c, "no_forge")):
        for slug in ((None,) if tasks is c else (None, "o/r")):   # a readable pull request with a slug would ask the forge: never here
            ch = mod.checks_refresh("/nonexistent-out", tasks, slug, now=1)
            card = mod.un_checks({"checks": ch, "tasks": tasks})
            assert ch["state"] == want and ("(%s)" % want) in card["why"], (slug, want, ch, card)
            assert ch["count"] == (1 if tasks is c else 0), ch
    assert mod.checks_refresh("/nonexistent-out", c, None, now=1)["count"] == 1
    # un_empty never turns no_forge into no_prs while an address the kit cannot read is open, and does while every value is none
    stale = {"state": "no_forge"}
    for tasks, want in ((a, "no_prs"), (b, "no_forge"), (c, "no_forge")):
        card = mod.un_checks({"checks": stale, "tasks": tasks})
        assert ("(%s)" % want) in card["why"], (want, card)
    # a closed task's address is not an open one
    assert mod.checks_refresh("/nonexistent-out", [task("https://gitlab.com/o/r/-/merge_requests/1", "INTEGRATED")], None, now=1)["state"] == "no_prs"


def the_page_agrees_on_every_row():
    node = shutil.which("node")
    if not node or not HTML.is_file():
        return "SKIP"
    page = HTML.read_text(encoding="utf-8")
    code = page[page.index("function ckIsPr("):page.index("function checksModel(")]
    rows = []
    for value, want in TABLE:
        ch = mod.checks_refresh("/nonexistent-out", [task(value)], None, now=1)
        rows.append({"value": value, "answer": want, "checks": ch, "closed": task(value, "INTEGRATED")})
    program = ("var L = x => x, pill = x => x, CK_AGAIN = () => 'again', CK_AUTH = /x^/, CHECKS_WHY = {not_asked: () => 'not asked', no_prs: () => 'No task has an "
               "open pull request in this repository.'};\n" + code + "\nvar rows = " + json.dumps(rows) + ";\n"
               "console.log(JSON.stringify(rows.map(function (r) { var t = {state: 'CLAIMED', pr: r.value};\n"
               "return {value: r.value, isElse: ckElse(t), closedElse: ckElse(r.closed), say: ckEmpty(r.checks, {tasks: [t]}).why}; })));")
    done = subprocess.run([node, "-e", program], capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr[:800]
    for r, row in zip(json.loads(done.stdout), rows):
        want = row["answer"]
        assert r["isElse"] == (want == 2), "the page's ckElse for %r: %s, Python answer %d" % (r["value"], r["isElse"], want)
        assert not r["closedElse"], "the page counts a closed task's address for %r" % r["value"]
        assert SENTENCE[want] in r["say"], "the page's empty state for %r: %r, Python answer %d" % (r["value"], r["say"], want)
        others = [v for k, v in SENTENCE.items() if k != want]
        assert not any(o in r["say"] for o in others), (r["value"], r["say"])


def main():
    ran = failed = 0
    for fn in (a_dash_is_not_a_pull_request, each_value_gives_its_state, the_page_agrees_on_every_row):
        ran += 1
        try:
            if fn() == "SKIP":
                print("SKIP %s (no node)" % fn.__name__, flush=True)
                continue
            print("PASS %s" % fn.__name__, flush=True)
        except AssertionError as exc:
            failed += 1
            print("FAIL %s (%s)" % (fn.__name__, str(exc)[:1500]), flush=True)
    print("TEST_DASHBOARD_CHECKS_PR_RESULT %s failed=%d" % ("PASS" if not failed else "FAIL", failed))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
