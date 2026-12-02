#!/usr/bin/env python3
"""UAK-235: what the dashboard takes as a pull request: three answers from ONE function (`task_prs`), for the Checks component
(`checks_refresh`) and the card's empty state (`un_empty`, via `un_checks`).
  1 a pull request the kit reads: `https://github.com/O/R/pull/N` exactly, or a number (`12`, `#12`)
  2 an address it cannot read: a field that CONTAINS an address, `[A-Za-z][A-Za-z0-9+.-]*://` then one character that is not a space,
    anywhere (the page's `ckIsPr`), and is not answer 1: another forge, another GitHub host, http, uppercase host or scheme, a GitHub pull
    request URL with `/files`, `/commits`, a query or a fragment (not stripped), two URLs (two readable ones too: answer 1 is exact), a URL
    and a note, a URL with a space, an address among words (`1http://x` holds `http://x`)
  3 none: no address in it (`-`, `none` in any case, a branch, empty, spaces, a bare word, `0`, `#`, `https://` with nothing or a space after
    it, `a://`, `://x`).
State: a pull request of answer 1 among the open tasks decides; else any address of answer 2 gives `no_forge`; only none everywhere gives
`no_prs`. The page's rule is read from the generated page and run under node on every row of the table; without node that case prints
SKIP and the result line counts it (`failed=N skipped=K`, root AGENTS.md rule 9). No request leaves this machine."""
import contextlib
import importlib.util
import io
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
    (GH + "/pull/12\nfeat/x", 2), (GH + "/pull/12 https://gitlab.com/o/r/-/merge_requests/1", 2), ("https://gitlab.com/o/a b", 2),
    # the reviewer's inputs (second round): a field that holds an address without being exactly one is answer 2, never "no pull request"
    (GH + "/pull/12 " + GH + "/pull/13", 2), (GH + "/pull/12\n" + GH + "/pull/13", 2), (GH + "/pull/12 (draft)", 2), (GH + "/pull/12 see notes", 2),
    ("see https://gitlab.com/o/r/-/merge_requests/1 for it", 2), ("PR:https://x.org/y", 2), ("Note HTTP://X", 2), ("12 https://x.org/y", 2),
    ("#12 see notes", 3), ("https://", 3), ("HTTPS://", 3), ("https:// x", 3), ("a://", 3), ("://x", 3), ("1http://x", 2),
    ("a://b", 2),
    (GH, 2), (GH + "/", 2), (GH + "/commit/0123456789abcdef0123456789abcdef01234567", 2), (GH + "/tree/main", 2), (GH + "/issues/12", 2),
    (GH + "/pull/12/files", 2), (GH + "/pull/12/commits", 2), (GH + "/pull/12?x=1", 2), (GH + "/pull/12#issuecomment-1", 2),
    ("https://gitlab.com/o/r/-/merge_requests/12", 2), ("https://github.example.com/o/r/pull/12", 2), ("https://www.github.com/o/r/pull/12", 2),
    ("https://GITHUB.com/o/r/pull/12", 2), ("HTTPS://github.com/o/r/pull/12", 2), ("http://github.com/o/r/pull/12", 2),
    ("git+ssh://git@github.com/o/r", 2), ("feat/a://b", 2),   # git refuses ":" in a branch name
    # the reviewer's inputs (third and fourth rounds): the blanks are those Python's strip() removes, written out for the page too. A pull
    # request pasted with a no-break space counted before UAK-235 and still does; U+FEFF and U+200B are not blanks on either side.
    ("\u00a0" + GH + "/pull/12", 1), (GH + "/pull/12\u2028", 1), ("\x1c" + GH + "/pull/12", 1), ("\x85" + GH + "/pull/12\x85", 1),
    ("\u3000" + GH + "/pull/12\u2003", 1), ("\t" + GH + "/pull/12\r\n", 1), ("\f\v12\f", 1), ("\u00a012\u00a0", 1),
    ("\ufeff" + GH + "/pull/12", 2), (GH + "/pull/12\ufeff", 2), ("\u200b" + GH + "/pull/12", 2), ("https://\ufeffx", 2), ("https://\u200bx", 2),
    ("https://\u00a0", 3), ("https://\x1cx", 3), ("https://\x85x", 3), ("https://\u2028x", 3), ("https://\t", 3), ("https://\v", 3),
    ("https://\f", 3), ("\ufeff12", 3),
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
    # answer 1 is exact: two readable pull request URLs in one field are not counted as pull requests, with or without a slug
    two = [task(GH + "/pull/12 " + GH + "/pull/13")]
    assert mod.task_prs(two, "o/r") == [] and mod.task_prs(two) == [] and mod.checks_refresh("/nonexistent-out", two, "o/r", now=1)["count"] == 0
    # a closed task's value counts for nothing, whatever it says
    for v in (GH + "/pull/12", "https://gitlab.com/o/r/-/merge_requests/1"):
        assert not mod.task_prs([task(v, "INTEGRATED")], "o/r") and not mod.task_prs([task(v, "CANCELLED")], other=True)
    # a value that is not text does not raise: None is none, the others are read as their text
    for v, want in ((None, 3), (12, 1), (0, 3), (["https://gitlab.com/o/r"], 2), ({"a": 1}, 3), (1.5, 3), (True, 3)):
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


def the_skip_is_counted():
    # the root AGENTS.md (rule 9): a case that cannot run prints SKIP and the result line counts it. Node is hidden (shutil.which finds
    # nothing), the page's case is run through the same loop as main, and its output is read
    hidden, out = shutil.which, io.StringIO()
    shutil.which = lambda name, *a, **k: None if name == "node" else hidden(name, *a, **k)
    try:
        with contextlib.redirect_stdout(out):
            code = run((the_page_agrees_on_every_row,))
    finally:
        shutil.which = hidden
    lines = out.getvalue().splitlines()
    assert code == 0 and lines == ["SKIP the_page_agrees_on_every_row (no node)", "TEST_DASHBOARD_CHECKS_PR_RESULT PASS failed=0 skipped=1"], lines


def run(cases):
    failed = skipped = 0
    for fn in cases:
        try:
            if fn() == "SKIP":
                skipped += 1
                print("SKIP %s (no node)" % fn.__name__, flush=True)
                continue
            print("PASS %s" % fn.__name__, flush=True)
        except AssertionError as exc:
            failed += 1
            print("FAIL %s (%s)" % (fn.__name__, str(exc)[:1500]), flush=True)
    print("TEST_DASHBOARD_CHECKS_PR_RESULT %s failed=%d skipped=%d" % ("PASS" if not failed else "FAIL", failed, skipped), flush=True)
    return 1 if failed else 0


def main():
    return run((a_dash_is_not_a_pull_request, each_value_gives_its_state, the_page_agrees_on_every_row, the_skip_is_counted))


# UAK-238: the blanks of the field are written out in four places (`ws` in task_prs, the class in ckIsPr, the start and the end of the trim
# in ckElse). The hand-written TABLE tries a few of them; this case makes the rows: every character Python's strip() removes, and U+FEFF and
# U+200B (not blanks), at the start, at the end, at both ends and right after `://` of a readable address, and around a number.
# The expected answer is the RULE written here, not dash.py's code: strip() of the field is exactly the address or a number: 1; else the
# field holds `scheme://` followed by one character that is not a blank: 2; else 3.
BLANKS = [chr(c) for c in range(0x110000) if chr(c).isspace()]
NOT_BLANKS = ["\ufeff", "\u200b"]
ADDRESS = GH + "/pull/12"


def generated_rows():
    rows = []
    for ch in BLANKS + NOT_BLANKS:
        rows += [ch + ADDRESS, ADDRESS + ch, ch + ADDRESS + ch, ADDRESS.replace("://", "://" + ch, 1)]
        for n in ("12", "#12"):
            rows += [ch + n, n + ch, ch + n + ch]
    return rows


def the_rule(value):
    if value.strip() in (ADDRESS, "12", "#12"):
        return 1
    blank = "[" + "".join(re.escape(b) for b in BLANKS) + "]"
    return 2 if re.search("[A-Za-z][A-Za-z0-9+.-]*://(?!" + blank + ").", value, re.DOTALL) else 3


def run_the_page(values):
    """The page's own code (from the generated page) under node, as the_page_agrees_on_every_row does: one answer per value."""
    page = HTML.read_text(encoding="utf-8")
    code = page[page.index("function ckIsPr("):page.index("function checksModel(")]
    rows = [{"value": v, "checks": mod.checks_refresh("/nonexistent-out", [task(v)], None, now=1)} for v in values]
    program = ("var L = x => x, pill = x => x, CK_AGAIN = () => 'again', CK_AUTH = /x^/, CHECKS_WHY = {not_asked: () => 'not asked', no_prs: () => 'No task has an "
               "open pull request in this repository.'};\n" + code + "\nvar rows = " + json.dumps(rows) + ";\n"
               "console.log(JSON.stringify(rows.map(function (r) { var t = {state: 'CLAIMED', pr: r.value};\n"
               "return {value: r.value, isElse: ckElse(t), say: ckEmpty(r.checks, {tasks: [t]}).why}; })));")
    # the program goes in through stdin: 310 rows are too long for a command line on Windows (WinError 206)
    done = subprocess.run([shutil.which("node"), "-"], input=program.encode("utf-8"), capture_output=True, timeout=120)
    assert done.returncode == 0, done.stderr.decode("utf-8", "replace")[:800]
    return json.loads(done.stdout.decode("utf-8"))


def every_blank_is_tried_at_each_place():
    assert len(BLANKS) == 29, len(BLANKS)
    values = generated_rows()
    assert len(values) == 31 * 10 and len(set(values)) == len(values), len(values)
    for v in values:
        want = the_rule(v)
        got = answer(v)
        assert got == want, "task_prs for %r: answer %d, the rule says %d" % (v, got, want)
    node = shutil.which("node")
    if not node or not HTML.is_file():
        return "SKIP"   # the Python half above has run; run() counts the whole case as skipped, as it does for the other case of the page
    for r in run_the_page(values):
        want = the_rule(r["value"])
        assert r["isElse"] == (want == 2), "the page's ckElse for %r: %s, the rule says %d" % (r["value"], r["isElse"], want)
        assert SENTENCE[want] in r["say"], "the page's empty state for %r: %r, the rule says %d" % (r["value"], r["say"], want)
        assert not any(o in r["say"] for k, o in SENTENCE.items() if k != want), (r["value"], r["say"])


# UAK-238: the list of cases of main() above is one line that is left as it was; this one runs the same cases and the new one
def main():  # noqa: F811
    return run((a_dash_is_not_a_pull_request, each_value_gives_its_state, the_page_agrees_on_every_row, the_skip_is_counted,
                every_blank_is_tried_at_each_place))


if __name__ == "__main__":
    sys.exit(main())
