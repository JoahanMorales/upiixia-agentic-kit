#!/usr/bin/env python3
"""UAK-446: `Mergers:` in PROJECT.md on the base names who merges an approved task for its owner at once.

  a_merger_merges_at_once           a listed identity, never seen on claims, lands an approved task one second after the
                                    approval; with two approved tasks, one merge lands both
  the_record_names_merger_and_owner `Merged-By: lead-1 (for agent-1)` in the record of each, alone or in a train; the owner's own
                                    merge names no merger, and one by another agent after the window reads as before
  an_unlisted_identity_waits_as_before  the owner window for whoever the base does not name: no key, `-`, another name, a
                                    longer name, words that are no list; and for one that only the agents' side names: the
                                    task's branch, the files of the checkout, claims
  a_merger_meets_every_other_rule   no approval, a reject, a tip after the approval, an approval by a name never seen, its own
                                    work with no approval or its own, an open dependency, the freeze (until a human's allow),
                                    a retired merger
  the_refusal_names_the_way_out     the sentence of the window, then the way out

Real Git, a local bare remote. Windows runs the first and the last. Standard library only. Run: python3 kit/.uak/tests/test_merger_role.py [--case NAME]."""
import argparse
import concurrent.futures
import os
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_hack import Runner, expect, resolve_binary  # noqa: E402
from test_review_merge import actor, approve, fixture, judge, publish, ready  # noqa: E402

WINDOWS = os.name == "nt"
SLOW = "skipped on Windows (many merges one after another take minutes there; the same shell code runs in the other cases)"
KEY = "Merge-Wait-Seconds: 600\n"      # the fixture's last line of settings
WINDOW = "The owner agent-1 has 20 min left to merge its approved task; after that any agent can"
WAY_OUT = "A lead that merges for others: the human adds it to Mergers: in the project file"


def value(text, key):
    for line in text.splitlines():
        if line.startswith(key + ": "):
            return line[len(key) + 2:].strip()
    return ""


def both(out):
    return "rc %d: %s%s" % (out.returncode, out.stdout[-1800:], out.stderr[-1800:])


def base_file(f, rel, change):
    """A change of a file on the base, as the human's commit makes it."""
    page = f.seed / rel
    f.r.g(f.seed, "pull", "-q", "--ff-only", "origin", "main")
    old = page.read_text(encoding="utf-8")
    text = change(old)
    if text == old:
        return
    page.write_text(text, encoding="utf-8")
    f.r.g(f.seed, "commit", "-q", "-am", "The human's settings")
    f.r.g(f.seed, "push", "-q", "origin", "main")


def mergers(f, line):
    """`line` (or nothing) as the only Mergers: line of the base's PROJECT.md."""
    def change(text):
        kept = "".join(l for l in text.splitlines(True) if "Mergers:" not in l)
        return kept.replace(KEY, KEY + (line + "\n" if line else ""))
    base_file(f, ".uak/PROJECT.md", change)


def board(r, name, line, count=2, shipped=1):
    f = fixture(r, "merger-" + name, count=count)
    mergers(f, line)
    judge(f)
    f.tips = {}
    for k in range(shipped):
        task = "HACK-%03d" % (k + 1)
        f.tips[task] = ready(f, k, task)
    return f


def merge(f, who, task="HACK-001", now=1000022):
    return actor(f, who, "merge", task, now=now, allowed=None, timeout=300)


def record(f, task="HACK-001"):
    return f.show("tasks/%s.md" % task)


def landed(f, out, task="HACK-001"):
    expect(out.returncode == 0 and "OK merge %s | INTEGRATED" % task in out.stdout, "%s lands: %s" % (task, both(out)))
    expect(value(record(f, task), "State") == "INTEGRATED", record(f, task))
    on_main = f.r.g(f.remote, "show", "main:" + f.paths[task], allowed=None)
    expect(on_main.stdout.strip() == "ready-" + task, "the work is on the base: " + on_main.stdout + on_main.stderr)


def refused(f, out, text, why, task="HACK-001"):
    said = " ".join((out.stdout + out.stderr).split())
    expect(out.returncode == 3 and text in said, "%s: it must say %r: %s" % (why, text, both(out)))
    expect(value(record(f, task), "State") == "REVIEW" and not value(record(f, task), "Merged-By"),
           "%s: nothing landed: %s" % (why, record(f, task)))
    on_main = f.r.g(f.remote, "show", "main:" + f.paths[task], allowed=None)
    expect("ready-" not in on_main.stdout, "%s: the base has none of it" % why)


def a_merger_merges_at_once(r):
    f = board(r, "once", "Mergers: lead-9, `lead-1`")
    approve(f, "HACK-001", f.tips["HACK-001"], now=1000021)
    expect("meta/agents/lead-1.md" not in f.files("meta/"), "lead-1 holds no claim and was never seen")
    landed(f, merge(f, "lead-1", now=1000022))
    expect(value(record(f), "Reviewer") == "judge", "the approval is the reviewer's: " + record(f))
    return "one second after the approval"


def the_record_names_merger_and_owner(r):
    if WINDOWS:
        return SLOW
    f = board(r, "record", "Mergers: lead-1", count=4, shipped=4)
    for task in ("HACK-001", "HACK-002"):
        approve(f, task, f.tips[task], now=1000021)
    out = merge(f, "lead-1", now=1000022)
    landed(f, out)
    landed(f, out, "HACK-002")
    expect("TRAIN: 2 task(s) landed in one push" in out.stdout, "both in one candidate: " + both(out))
    for task, owner in (("HACK-001", "agent-1"), ("HACK-002", "agent-2")):
        text = record(f, task)
        expect(value(text, "Merged-By") == "lead-1 (for %s)" % owner, "%s names both: %s" % (task, text))
        expect(value(text, "Owner") == owner, "the owner stays: " + text)
    again = merge(f, "agent-1", now=1000023)
    expect("already INTEGRATED by lead-1 (for agent-1)" in again.stdout, both(again))
    approve(f, "HACK-003", f.tips["HACK-003"], now=1000024)
    landed(f, merge(f, "lead-1", "HACK-003", now=1000025), "HACK-003")
    expect(value(record(f, "HACK-003"), "Merged-By") == "lead-1 (for agent-3)", "alone too: " + record(f, "HACK-003"))
    approve(f, "HACK-004", f.tips["HACK-004"], now=1000026)
    landed(f, merge(f, "agent-4", "HACK-004", now=1000027), "HACK-004")
    expect("Merged-By:" not in record(f, "HACK-004"), "an owner's own merge names no merger: " + record(f, "HACK-004"))
    return "alone and in a train"


def an_unlisted_identity_waits_as_before(r):
    if WINDOWS:
        return SLOW
    f = board(r, "unlisted", "")
    f.claim(1, "HACK-002", now=1000012)
    approve(f, "HACK-001", f.tips["HACK-001"], now=1000021)
    refused(f, merge(f, "agent-2"), WINDOW, "no key")
    lines = ["Mergers: -", "Mergers: lead-10, xlead-1", "Mergers: - # lead-1 is not one yet", "Mergers: not yet lead-1", "# Mergers: lead-1"]
    for line in lines:
        mergers(f, line)
        refused(f, merge(f, "lead-1"), WINDOW, line)
    mergers(f, "Mergers: -")
    refused(f, merge(f, "-"), "", "the placeholder is nobody's name")
    # What an agent can write by itself: the checkout's file, claims, the branch of the task.
    for clone in f.clones:
        page = clone / ".uak/PROJECT.md"
        page.write_text(page.read_text(encoding="utf-8") + "Mergers: lead-1\n", encoding="utf-8")
    refused(f, merge(f, "lead-1"), WINDOW, "the file of the checkout")
    work = f.base / "claims-edit"
    r.g(f.base, "clone", "-q", "--branch", "claims", str(f.remote), str(work))
    # With the base's own Config-Source, or coord_init would write that file again and the line would be gone before it is read.
    source = r.g(f.remote, "rev-parse", "main:.uak/PROJECT.md").stdout.strip()
    kept = [l for l in (work / "meta/config.md").read_text(encoding="utf-8").splitlines() if not l.startswith("Config-Source: ")]
    (work / "meta/config.md").write_bytes(("\n".join(kept + ["Config-Source: " + source, "Mergers: lead-1"]) + "\n").encode("utf-8"))
    r.g(work, "commit", "-q", "-am", "an agent names a merger")
    r.g(work, "push", "-q", "origin", "claims")
    refused(f, merge(f, "lead-1"), WINDOW, "claims")
    page = f.worktrees[0] / ".uak/PROJECT.md"
    page.write_text(page.read_text(encoding="utf-8").replace("\n", "\nMergers: lead-1, agent-1\n", 1), encoding="utf-8")
    r.g(f.worktrees[0], "commit", "-q", "-am", "the branch names its merger")
    r.g(f.worktrees[0], "push", "-q", "origin", f.branches[0])
    approve(f, "HACK-001", r.g(f.worktrees[0], "rev-parse", "HEAD").stdout.strip(), now=1000021)
    refused(f, merge(f, "lead-1"), WINDOW, "the branch of the task")
    refused(f, merge(f, "agent-1"), ".uak/PROJECT.md", "a branch that changes the list goes to the human")
    # After the window: as before, an agent with a claim, and its name alone.
    r.g(f.worktrees[0], "revert", "--no-edit", "HEAD")
    tip = r.g(f.worktrees[0], "rev-parse", "HEAD").stdout.strip()
    r.g(f.worktrees[0], "push", "-q", "origin", f.branches[0])
    approve(f, "HACK-001", tip, now=1000021)
    refused(f, merge(f, "lead-1", now=1001300), "needs an active claim or a registered role", "no claim and no role")
    landed(f, merge(f, "agent-2", now=1001300))
    expect(value(record(f), "Merged-By") == "agent-2", "the line of before: " + record(f))
    return "the base's list alone counts"


def a_merger_meets_every_other_rule(r):
    if WINDOWS:
        return SLOW
    f = board(r, "rules", "Mergers: lead-1, agent-1", count=2)
    first = f.tips["HACK-001"]
    # Its own work: agent-1 is a merger and the owner.
    for who in ("lead-1", "agent-1"):
        refused(f, merge(f, who), "Missing verifiable approval on claims", who + " with no approval")
    own = approve(f, "HACK-001", first, name="agent-1", allowed=None)
    expect(own.returncode == 3 and "cannot approve their own task" in own.stderr, both(own))
    refused(f, merge(f, "agent-1"), "Missing verifiable approval on claims", "its own word is no approval")
    stranger = approve(f, "HACK-001", first, name="lead-1", allowed=None)
    expect(stranger.returncode == 3, "the list gives no reviewer's role: " + both(stranger))
    approve(f, "HACK-001", first, now=1000021, verdict="reject")
    refused(f, merge(f, "lead-1"), "Approval missing, rejected, self-made or stale", "a rejected task")
    second = publish(f, 0, "HACK-001", suffix="-more")
    approve(f, "HACK-001", second, now=1000021)
    third = publish(f, 0, "HACK-001")
    refused(f, merge(f, "lead-1"), "Approval missing, rejected, self-made or stale", "a tip after the approval")
    approve(f, "HACK-001", third, now=1000021)
    # An approval by a name never seen (a raw push), as for anyone.
    work = f.base / "claims-edit"
    r.g(f.base, "clone", "-q", "--branch", "claims", str(f.remote), str(work))
    review = work / "reviews/HACK-001.md"
    good = review.read_bytes()

    def write_review(data):
        r.g(work, "pull", "-q", "--ff-only", "origin", "claims")
        review.write_bytes(data)
        r.g(work, "commit", "-q", "-am", "a raw review")
        r.g(work, "push", "-q", "origin", "claims")
    write_review(good.replace(b"Reviewer: judge", b"Reviewer: ghost"))
    refused(f, merge(f, "lead-1"), "never seen on claims", "an approval by nobody")
    write_review(good)
    r.g(work, "pull", "-q", "--ff-only", "origin", "claims")
    # An open dependency.
    none, open_dep = "- **Depends on:** ninguna", "- **Depends on:** HACK-002"
    base_file(f, ".uak/TASKS.md", lambda t: t.replace(none, open_dep, 1))
    refused(f, merge(f, "lead-1"), "HACK-001 depends on HACK-002, which is", "an open dependency")
    base_file(f, ".uak/TASKS.md", lambda t: t.replace(open_dep, none, 1))
    # A merger whose human closed it.
    actor(f, "cris", "retire", "lead-1", human=True, now=1000021)
    refused(f, merge(f, "lead-1"), "lead-1 is in Mergers: and is retired", "a retired merger")
    r.g(work, "pull", "-q", "--ff-only", "origin", "claims")
    r.g(work, "rm", "-q", "meta/retired/lead-1.md")
    r.g(work, "commit", "-q", "-m", "back")
    r.g(work, "push", "-q", "origin", "claims")
    # The freeze, until a human allows the task.
    base_file(f, ".uak/PROJECT.md", lambda t: t.replace("Freeze-Epoch: 9999999", "Freeze-Epoch: 1000030"))
    refused(f, merge(f, "lead-1", now=1000031), "FREEZE", "the freeze")
    actor(f, "cris", "allow", "HACK-001", "--reason", "the login fix", human=True, now=1000032)
    landed(f, merge(f, "lead-1", now=1000033))
    expect(value(record(f), "Merged-By") == "lead-1 (for agent-1)", record(f))
    return "nine refusals, then the merge"


def the_refusal_names_the_way_out(r):
    f = board(r, "wayout", "")
    f.claim(1, "HACK-002", now=1000012)
    approve(f, "HACK-001", f.tips["HACK-001"], now=1000021)
    out = merge(f, "agent-2")
    refused(f, out, WINDOW + ". " + WAY_OUT, "the owner window")
    expect(out.stdout.strip().endswith(WAY_OUT), "the way out ends the line: " + both(out))
    # What the way out says works: the human adds the name.
    mergers(f, "Mergers: agent-2 # the lead, since Monday")
    landed(f, merge(f, "agent-2", now=1000023))
    template = (Path(r.package) / ".uak/templates/PROJECT.sprint.md").read_text(encoding="utf-8")
    config = template[template.index("## Executable config"):].splitlines()
    expect(config.count("Mergers: -") == 1, "the sprint template carries the key with nobody in it")
    comment = config[config.index("Mergers: -") - 1]
    expect(comment.startswith("# ") and "comma" in comment, "a comment line over it says what goes there: " + comment)
    return "the sentence, and it works"


TESTS = [a_merger_merges_at_once, the_record_names_merger_and_owner, an_unlisted_identity_waits_as_before,
         a_merger_meets_every_other_rule, the_refusal_names_the_way_out]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    parser.add_argument("--jobs", type=int, default=1 if os.name == "nt" else 3, help="independent scenes at once")
    args = parser.parse_args()
    failed = 0
    tests = [t for t in TESTS if not args.case or t.__name__ in args.case]
    with tempfile.TemporaryDirectory(prefix="uak-merger-") as tmp:
        r = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))

        def one(test):
            t0 = time.monotonic()
            try:
                return True, "PASS %s (%s, %.1fs)" % (test.__name__, test(r), time.monotonic() - t0)
            except Exception as exc:  # noqa: BLE001
                return False, "FAIL %s: %s" % (test.__name__, str(exc)[:3000])

        # Each scene has boards (remote, clones, claims) of its own, and the clock is UAK_NOW: they run three at a time.
        with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, args.jobs)) as pool:
            for ok, line in pool.map(one, tests):
                failed += not ok
                print(line, flush=True)
    print("MERGER_ROLE_RESULT %s passed=%d failed=%d" % ("FAIL" if failed else "PASS", len(tests) - failed, failed))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
