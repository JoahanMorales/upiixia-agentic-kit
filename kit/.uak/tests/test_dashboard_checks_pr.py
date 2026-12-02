#!/usr/bin/env python3
"""UAK-235: what the dashboard takes as a pull request. A pull request is a URL of a forge the kit knows (GitHub) that names a pull
request, or a number (`12`, `#12`); `-`, `none`, a branch name, empty text, a repository or commit URL are none. ONE function
(`task_prs`) decides it for the Checks component (`checks_refresh`) and for the card's empty state (`un_empty`). No request leaves
this machine: every case stops before the forge is asked."""
import importlib.util
import sys
from pathlib import Path

LIB = Path(__file__).resolve().parent.parent / "bin" / "lib" / "dash.py"
spec = importlib.util.spec_from_file_location("dash_checks_pr", str(LIB))
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

GH = "https://github.com/o/r"
# (value of the PR field, is it a pull request)
TABLE = [
    ("-", False), ("none", False), ("None", False), ("NONE", False), ("", False), ("   ", False), ("feat/x", False), ("feat/uak-235", False),
    ("12", True), ("#12", True), (" 12 ", True), ("#", False), ("0", False), ("12x", False), ("1 2", False),
    (GH + "/pull/12", True), (GH + "/pull/12  ", True), (GH + "/pull/12\n", True), ("\n" + GH + "/pull/12", True),
    (GH + "/pull/12\nfeat/x", False), (GH + "/pull/0", False),
    (GH, False), (GH + "/", False), (GH + "/commit/0123456789abcdef0123456789abcdef01234567", False), (GH + "/tree/main", False),
    (GH + "/issues/12", False), (GH + "/pull/12/files", False), ("http://github.com/o/r/pull/12", False),
    ("https://gitlab.com/o/r/-/merge_requests/12", False),
]


def task(pr, state="CLAIMED", i=1):
    return {"id": "T-%d" % i, "state": state, "pr": pr, "title": "t"}


def a_dash_is_not_a_pull_request():
    for value, is_pr in TABLE:
        got = len(mod.task_prs([task(value)], "o/r"))
        assert (got == 1) == is_pr, "task_prs for %r: %d pull requests, expected %s" % (value, got, "one" if is_pr else "none")
    # a closed task's pull request is not an open one, whatever it says
    assert not mod.task_prs([task(GH + "/pull/12", "INTEGRATED")], "o/r")
    # a number belongs to the repository asked; a URL of another repository is not this one's
    assert [n for _, n, _ in mod.task_prs([task("#12")], "o/r")] == [12]
    assert mod.task_prs([task(GH + "/pull/12")], "x/y") == []


def each_value_gives_its_state():
    for value, is_pr in TABLE:
        # no forge known (no slug): a pull request says no_forge, anything else says there is none at all
        want = "no_forge" if is_pr else "no_prs"
        for slug in (None, ""):
            ch = mod.checks_refresh("/nonexistent-out", [task(value)], slug, now=1)
            assert ch["state"] == want, "Checks for %r with no forge: %r, expected %r" % (value, ch["state"], want)
        # the card: its empty state says so with the same word
        card = mod.un_checks({"checks": ch, "tasks": [task(value)]})
        assert ("(%s)" % want) in card["why"], "the card for %r: %r" % (value, card)
    # a project with only non-pull-request text is not a "no forge" one, even when the data said so
    stale = {"state": "no_forge"}
    for value in ("-", "none", "feat/x", ""):
        card = mod.un_checks({"checks": stale, "tasks": [task(value)]})
        assert "(no_prs)" in card["why"], "the card for %r with stale data: %r" % (value, card)
    # a real pull request keeps the state the data has
    card = mod.un_checks({"checks": stale, "tasks": [task(GH + "/pull/12")]})
    assert "(no_forge)" in card["why"], card
    # one real pull request among others that are not: the real one decides
    ch = mod.checks_refresh("/nonexistent-out", [task("-"), task("#7", i=2), task("none", i=3)], None, now=1)
    assert ch["state"] == "no_forge" and ch["count"] == 1, ch


def main():
    ran = failed = 0
    for fn in (a_dash_is_not_a_pull_request, each_value_gives_its_state):
        ran += 1
        try:
            fn()
            print("PASS %s" % fn.__name__, flush=True)
        except AssertionError as exc:
            failed += 1
            print("FAIL %s (%s)" % (fn.__name__, str(exc)[:1500]), flush=True)
    print("TEST_DASHBOARD_CHECKS_PR_RESULT %s failed=%d" % ("PASS" if not failed else "FAIL", failed))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
