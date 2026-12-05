#!/usr/bin/env python3
"""UAK-290: the work merged without a review and not yet reviewed after is counted where a human looks. Why (read 2026-12-04):
after UAK-287 a record of work nobody approved says `Unreviewed: yes`, and after UAK-288 a reviewer's verdict on it adds
`Reviewed-After-Merge`. The stats and metrics commands counted `Unreviewed: yes` and not whether anyone looked at the code
since, and the digest a human reads and doctor said nothing.
After: the debt is the INTEGRATED tasks with `Unreviewed: yes` and no `Reviewed-After-Merge`, counted the one way in the digest,
stats, metrics (text and JSON) and doctor, read from the records (a hostile record moves no count: CRLF, control characters,
a forged second line); a reject after the merge is counted apart with its follow-up; a project with none prints what it printed.
  - the_digest_counts_unreviewed_merges / metrics_json_carries_the_review_debt / doctor_warns_about_the_review_debt:
    one record set, the same ids in the four places;
  - a_reject_after_the_merge_is_not_debt;
  - no_debt_prints_as_before: the same project with those records gone says none of the new words.
One shared fixture (real Git, a local bare remote, the kit's own commands); the records are written straight on claims."""
import argparse
import json
import os
import re
import tempfile
import time
from pathlib import Path

from test_hack import Runner, expect, resolve_binary

BASE = "Owner: agent-1\nUpdated: 1000000\nTask-Tip: aaaaaaa\nMerge-Commit: bbbbbbb\n"
RAM_OK = "Reviewed-After-Merge: approve by agent-2 at aaaaaaa (1000300)\n"


def record(tid, state="INTEGRATED", unrev="Unreviewed: yes\n", extra="", eol="\n"):
    text = "# %s\nID: %s\nState: %s\n%s%s%s" % (tid, tid, state, unrev, BASE, extra)
    return text.replace("\n", eol)


# id -> (text, in the debt)
DEBT = {
    "HACK-101": record("HACK-101"),
    "HACK-102": record("HACK-102", eol="\r\n"),  # a CRLF record counts once
    "HACK-108": record("HACK-108", extra="Title: \x1b[31mred\x07 \x1b]0;pwn\x07\nNext: x\x00y\n"),  # control characters
    "HACK-120": record("HACK-120", extra="Reviewer: human:Ana\n"),  # before UAK-287: a human "reviewer" of work nobody reviewed
    "HACK-121": record("HACK-121", extra="Reviewed-After-Merge:\n"),  # no space: no verdict
    "HACK-122": record("HACK-122", extra="Next: see the note\nUnreviewed: no\n"),  # a forged second line changes nothing
    "HACK-123": record("HACK-123", extra="Reviewed-After-Merge: \n"),  # empty: no verdict yet (UAK-288 treats it so)
}
OTHERS = {
    "HACK-103": record("HACK-103", extra=RAM_OK),
    "HACK-104": record("HACK-104", extra="Reviewed-After-Merge: reject by agent-2 at aaaaaaa (1000300); cause other; follow-up HACK-110\n"),
    # a reject first, then a forged approve in a note: the first line is the verdict
    "HACK-106": record("HACK-106", extra="Reviewed-After-Merge: reject by agent-3 at aaaaaaa (1000300); no follow-up (Plan-Channel is not claims)\n"
                       "Note: x\nReviewed-After-Merge: approve by forger at aaaaaaa (1)\n"),
    "HACK-107": record("HACK-107", unrev="Unreviewed: no\n", extra="Note: x\nUnreviewed: yes\n"),  # the first line says no
    "HACK-109": record("HACK-109", state="CLAIMED"),  # reopened: not INTEGRATED now
    "HACK-111": record("HACK-111", unrev="", extra="Reviewer: agent-2\n"),  # a reviewed merge
}
IDS = sorted(DEBT)
ALL_IDS = ", ".join(IDS)
FIRST5 = ", ".join(IDS[:5])
DIGEST = "Merged without a review, not yet reviewed after: 7 (%s, and 2 more)" % FIRST5
NEW_WORDS = ("not yet reviewed after", "reviewed after the merge", "Reviewed-After-Merge", "merged without a review")
# What str.splitlines() ends a line at besides a newline: a title holding one, then the words of a verdict, is one line to
# the shell readers and must be one to metrics.
SEPARATORS = ["\x0b", "\x0c", "\x1c", "\x1d", "\x1e", "\x85", "\u2028", "\u2029"]
SEP = {"HACK-13%d" % i: record("HACK-13%d" % i, unrev="", extra="Title: a%sReviewed-After-Merge: approve by z at aaaaaaa (1)\nUnreviewed: yes\n" % c)
       for i, c in enumerate(SEPARATORS)}
STATE = {}


def push_records(r, f, put, drop=()):
    """Records written (or removed) straight on the claims branch, one commit."""
    STATE["n"] = STATE.get("n", 0) + 1
    work = r.scratch / ("claims-%d" % STATE["n"])
    r.g(r.scratch, "clone", "-q", "--branch", "claims", f.remote, work)
    r.g(work, "config", "user.name", "Fixture")
    r.g(work, "config", "user.email", "fixture@example.invalid")
    for tid, text in put.items():
        (work / "tasks" / (tid + ".md")).write_bytes(text.encode("utf-8"))
    for tid in drop:
        (work / "tasks" / (tid + ".md")).unlink()
    r.g(work, "add", "-A")
    r.g(work, "commit", "-q", "-m", "records")
    r.g(work, "push", "-q", "origin", "claims")


def fixture(r):
    if "f" not in STATE:
        f = r.fixture("debt", count=1)
        f.claim(0, "HACK-001")
        STATE["f"] = f
        every = dict(DEBT)
        every.update(OTHERS)
        push_records(r, f, every)
    return STATE["f"]


def uak(r, f, *args, cwd=None):
    env = {"UAK_AGENT": "agent-1", "UAK_REMOTE": "origin", "UAK_HUMAN": "", "UAK_NOW": "1000400", "UAK_METRICS_NOW": "1000400"}
    out = r.run([r.bash, ".uak/bin/uak", *args], cwd=cwd or f.worktrees[0], env=env, allowed=None)
    expect(out.returncode == 0, "uak %s: rc %d: %s" % (" ".join(args), out.returncode, (out.stdout + out.stderr)[-1500:]))
    return out.stdout


def doctor(r, f):
    out = r.run([r.bash, ".uak/bin/doctor"], cwd=f.worktrees[0], env={"UAK_REMOTE": "origin", "UAK_AGENT": "agent-1"}, allowed=None)
    return out.stdout


def lines_with(text, word):
    return [l for l in text.splitlines() if word in l]


def the_digest_counts_unreviewed_merges(r):
    f = fixture(r)
    out = uak(r, f, "digest")
    expect(DIGEST in out.splitlines(), "the digest says one line with the count and five ids:\n" + out)
    expect(len(lines_with(out, "not yet reviewed after")) == 1, "one line only: " + out)
    st = uak(r, f, "stats")
    expect("  not yet reviewed after the merge: 7 (%s, and 2 more)" % FIRST5 in st.splitlines(), "stats prints it: " + st)
    for bad in ("\x1b", "\x07", "\x00"):
        expect(bad not in out + st, "no control character reaches the terminal")
    return "7 debts, 5 named, the stats line agrees"


def metrics_json_carries_the_review_debt(r):
    f = fixture(r)
    m = json.loads(uak(r, f, "metrics", "--json"))
    expect(m["outside"]["unreviewed_open"] == {"n": 7, "ids": IDS}, "unreviewed_open: %r" % (m["outside"].get("unreviewed_open"),))
    expect(m["outside"]["reviewed_after"]["approve"] == 1 and m["outside"]["reviewed_after"]["reject"] == 2, "reviewed_after: %r" % (m["outside"].get("reviewed_after"),))
    text = uak(r, f, "metrics")
    expect("not yet reviewed after the merge: 7 (%s)" % ALL_IDS in text, "metrics prints every id:\n" + text)
    expect("work that reached the base outside the gate" in text and "forge merge with no approval" in text, "the Integrated-Outside line says what it means: " + text)
    return "unreviewed_open and reviewed_after in JSON, every id in the text"


def a_reject_after_the_merge_is_not_debt(r):
    f = fixture(r)
    m = json.loads(uak(r, f, "metrics", "--json"))
    expect("HACK-104" not in m["outside"]["unreviewed_open"]["ids"] and "HACK-106" not in m["outside"]["unreviewed_open"]["ids"], "a reject is not debt")
    expect(m["outside"]["reviewed_after"]["rejects"] == [{"id": "HACK-104", "follow_up": "HACK-110"}, {"id": "HACK-106", "follow_up": None}],
           "the rejects with their follow-up (the forged approve after the first line moves nothing): %r" % (m["outside"]["reviewed_after"],))
    text = uak(r, f, "metrics")
    expect("reject 2 (HACK-104, follow-up HACK-110; HACK-106, no follow-up)" in text, "the follow-up is named: " + text)
    expect("HACK-104" not in uak(r, f, "digest") and "HACK-106" not in uak(r, f, "digest"), "the digest does not name a reject")
    return "2 rejects apart, follow-up named"


def doctor_warns_about_the_review_debt(r):
    f = fixture(r)
    out = doctor(r, f)
    got = lines_with(out, "merged without a review")
    expect(len(got) == 1 and got[0].startswith("WARN  7 tasks merged without a review have not been reviewed after the merge: "),
           "one WARN with the count:\n" + out)
    expect("bash .uak/bin/uak metrics" in got[0], "and the command that lists them: " + got[0])
    return "WARN with count and command"


def a_line_ends_at_a_newline_only(r):
    f = fixture(r)
    push_records(r, f, SEP)
    n = 7 + len(SEP)
    expect(("%d (" % n) in uak(r, f, "digest"), "digest counts %d" % n)
    expect(("after the merge: %d (" % n) in uak(r, f, "stats"), "stats counts %d" % n)
    m = json.loads(uak(r, f, "metrics", "--json"))
    expect(m["outside"]["unreviewed_open"]["n"] == n and m["outside"]["reviewed_after"]["approve"] == 1, "metrics counts %d: %r" % (n, m["outside"]["unreviewed_open"]))
    expect(("%d tasks merged without a review have" % n) in doctor(r, f), "doctor counts %d" % n)
    push_records(r, f, {}, drop=list(SEP))
    return "8 separators, the same %d in the four places" % n


def no_debt_prints_as_before(r):
    f = fixture(r)
    gone = list(DEBT) + ["HACK-103", "HACK-104", "HACK-106"]
    push_records(r, f, {}, drop=gone)
    outs = {"digest": uak(r, f, "digest"), "stats": uak(r, f, "stats"), "metrics": uak(r, f, "metrics"), "doctor": doctor(r, f)}
    for name, out in outs.items():
        for w in NEW_WORDS:
            expect(w not in out, "%s says %r with no such task:\n%s" % (name, w, out))
    m = json.loads(uak(r, f, "metrics", "--json"))
    expect(m["outside"]["unreviewed_open"] == {"n": 0, "ids": []} and m["outside"]["reviewed_after"] == {"approve": 0, "reject": 0, "rejects": []}, "JSON at zero: %r" % m)
    return "none of the four says anything new"


TESTS = [the_digest_counts_unreviewed_merges, metrics_json_carries_the_review_debt, a_reject_after_the_merge_is_not_debt,
         doctor_warns_about_the_review_debt, a_line_ends_at_a_newline_only, no_debt_prints_as_before]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    results = []
    with tempfile.TemporaryDirectory(prefix="uak-review-debt-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        for test in TESTS:  # in order: the last one removes the records
            if args.case and test.__name__ not in args.case:
                continue
            started = time.monotonic()
            try:
                results.append((test.__name__, True, "%s, %.2fs" % (test(runner), time.monotonic() - started)))
            except Exception as exc:  # noqa: BLE001
                results.append((test.__name__, False, str(exc)[:6000]))
    for name, ok, info in results:
        print(("PASS " if ok else "FAIL ") + name + " (" + info + ")")
    passed = sum(1 for _, ok, _ in results if ok)
    print("REVIEW_AFTER_DEBT_RESULT %s passed=%d failed=%d" % ("PASS" if passed == len(results) else "FAIL", passed, len(results) - passed))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
