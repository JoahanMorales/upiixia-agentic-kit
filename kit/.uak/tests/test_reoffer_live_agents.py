#!/usr/bin/env python3
"""UAK-454: do not spend another review window on a stale identity. Real Git, local bare remotes."""
import argparse
import tempfile
import time
from pathlib import Path

from test_hack import Runner, expect, resolve_binary
from test_review_merge import actor, fixture, ready
from test_v51 import reviews
from test_v57 import PROJECT, set_project


OFFERED = 1000010  # ready() runs done at this time.


def seen(f, who, now):
    actor(f, who, "msg", "all", "--kind", "info", "Available to review at %d" % now, now=now)


def first_offer(f, reviewers, when):
    actor(f, "human-registrar", "register-reviewer", *reviewers, human=True, now=when - 1)
    for who in reviewers:
        seen(f, who, when)
    ready(f, 0, "HACK-001")
    lines = reviews(f)
    expect(len(lines) == 1 and "| agent:agent-2 |" in lines[0], "expected: first offer to agent-2, got %r" % lines)


def a_reoffer_goes_to_a_live_agent(r):
    f = fixture(r, "live", count=1)
    set_project(f, PROJECT + "Review-Offer-Seconds: 300\n")
    # All four are online by Presence-Seconds but already outside the 750 s re-offer window.
    # The first offer must still pick agent-2. At expiry it is fresh but excluded, and agent-3
    # would beat agent-4 on name alone if the picker used the default 2,250 s instead.
    first_offer(f, ("agent-2", "agent-3", "agent-4", "agent-5"), OFFERED - 751)
    seen(f, "agent-2", OFFERED + 180)
    seen(f, "agent-4", OFFERED + 180)
    f.hack(0, "tick", now=OFFERED + 300)
    lines = reviews(f)
    expect(len(lines) == 2 and "| scheduler | agent:agent-4 |" in lines[-1],
           "expected: the agent seen 2 min ago, got %s" % lines[-1])
    seen(f, "agent-3", OFFERED + 300)
    f.hack(0, "tick", now=OFFERED + 1050)
    lines = reviews(f)
    expect(len(lines) == 3 and "| scheduler | agent:agent-3 |" in lines[-1],
           "expected: the agent seen exactly 750 s ago, got %s" % lines[-1])
    seen(f, "agent-5", OFFERED + 1230)
    f.hack(0, "tick", now=OFFERED + 1350)
    lines = reviews(f)
    expect(len(lines) == 4 and "| scheduler | all |" in lines[-1] and "nobody started it" in lines[-1]
           and "no agent seen" not in lines[-1], "expected: three attempts then all, got %s" % lines[-1])
    return "custom window, inclusive cutoff, previous recipients excluded, three attempts"


def no_live_agent_means_all(r):
    f = fixture(r, "stale", count=1)
    # Both were seen 25 min before hand-in: still candidates for the first offer, 40 min old at expiry.
    first_offer(f, ("agent-2", "agent-3"), OFFERED - 1500)
    f.hack(0, "tick", now=OFFERED + 899)
    expect(len(reviews(f)) == 1, "the offer must not move early")
    f.hack(0, "tick", now=OFFERED + 900)
    lines = reviews(f)
    expect(len(lines) == 2 and "| scheduler | all |" in lines[-1] and "no agent seen in 37 min 30 s" in lines[-1],
           "expected: all at the first lapse with the 2,250 s cutoff, got %s" % lines[-1])
    f.hack(0, "tick", now=OFFERED + 1800)
    expect(reviews(f) == lines, "an offer to all is final")
    return "40 min stale, immediate broadcast, no duplicate"


def an_excluded_reviewer_is_not_absent(r):
    for mode in ("decline", "expire"):
        f = fixture(r, "excluded-" + mode, count=1)
        first_offer(f, ("agent-2",), OFFERED - 1)
        if mode == "decline":
            actor(f, "agent-2", "review", "HACK-001", "--decline", now=OFFERED + 30)
            reason = "agent-2 declined it"
        else:
            seen(f, "agent-2", OFFERED + 120)
            f.hack(0, "tick", now=OFFERED + 900)
            reason = "nobody started it"
        lines = reviews(f)
        expect(len(lines) == 2 and "| scheduler | all |" in lines[-1] and reason in lines[-1]
               and "no agent seen" not in lines[-1], "%s: the reviewer was seen: %s" % (mode, lines[-1]))
    return "one recent reviewer, immediate decline and expired offer"


def the_default_cutoff_is_inclusive(r):
    f = fixture(r, "cutoff", count=1)
    first_offer(f, ("agent-2", "agent-3", "agent-4", "agent-5"), OFFERED - 1)
    # At this late tick agent-3 would win on name, but was seen 2,251 s ago. Agent-4
    # was seen 2,249 s ago. Both are outside Presence-Seconds and in the same picker tier.
    seen(f, "agent-4", OFFERED + 1)
    f.hack(0, "tick", now=OFFERED + 2250)
    lines = reviews(f)
    expect(len(lines) == 2 and "| scheduler | agent:agent-4 |" in lines[-1],
           "expected: 2,249 s is in and 2,251 s is out, got %s" % lines[-1])
    seen(f, "agent-5", OFFERED + 2250)
    f.hack(0, "tick", now=OFFERED + 4500)
    lines = reviews(f)
    expect(len(lines) == 3 and "| scheduler | agent:agent-5 |" in lines[-1],
           "expected: a reviewer seen exactly 2,250 s ago, got %s" % lines[-1])
    return "2,249 s and 2,250 s included, 2,251 s excluded"


TESTS = [a_reoffer_goes_to_a_live_agent, no_live_agent_means_all, the_default_cutoff_is_inclusive,
         an_excluded_reviewer_is_not_absent]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", choices=[test.__name__ for test in TESTS])
    args = parser.parse_args()
    failed = 0
    with tempfile.TemporaryDirectory(prefix="uak-reoffer-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        runner.env.pop("UAK_TASK", None)  # messages here belong to the fixture, never the caller's task
        for test in TESTS:
            if args.case and test.__name__ != args.case:
                continue
            started = time.monotonic()
            try:
                print("PASS %s (%s, %.2fs)" % (test.__name__, test(runner), time.monotonic() - started))
            except Exception as exc:  # noqa: BLE001
                failed += 1
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:2500]))
    print("REOFFER_LIVE_AGENTS_RESULT %s failed=%d" % ("FAIL" if failed else "PASS", failed))
    return int(bool(failed))


if __name__ == "__main__":
    raise SystemExit(main())
