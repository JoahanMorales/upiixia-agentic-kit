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
    first_offer(f, ("agent-2", "agent-3", "agent-4", "agent-5"), OFFERED - 5)
    # All four are online by Presence-Seconds. The first recipient is fresh but excluded, and
    # agent-3 would beat agent-4 on name alone. Only agent-4 is eligible and seen in the last 5 min.
    seen(f, "agent-2", OFFERED + 180)
    seen(f, "agent-4", OFFERED + 180)
    f.hack(0, "tick", now=OFFERED + 300)
    lines = reviews(f)
    expect(len(lines) == 2 and "| scheduler | agent:agent-4 |" in lines[-1],
           "expected: the agent seen 2 min ago, got %s" % lines[-1])
    seen(f, "agent-3", OFFERED + 300)
    f.hack(0, "tick", now=OFFERED + 600)
    lines = reviews(f)
    expect(len(lines) == 3 and "| scheduler | agent:agent-3 |" in lines[-1],
           "expected: the agent seen exactly one window ago, got %s" % lines[-1])
    seen(f, "agent-5", OFFERED + 780)
    f.hack(0, "tick", now=OFFERED + 900)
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
    expect(len(lines) == 2 and "| scheduler | all |" in lines[-1] and "no agent seen in 15 min" in lines[-1],
           "expected: all at the first lapse with a 15 min explanation, got %s" % lines[-1])
    f.hack(0, "tick", now=OFFERED + 1800)
    expect(reviews(f) == lines, "an offer to all is final")
    return "40 min stale, immediate broadcast, no duplicate"


TESTS = [a_reoffer_goes_to_a_live_agent, no_live_agent_means_all]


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
