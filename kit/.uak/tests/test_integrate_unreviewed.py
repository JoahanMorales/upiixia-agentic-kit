#!/usr/bin/env python3
"""UAK-114: `integrate` of a task whose content is on main with no valid approval. Sprint: an agent records it as before
(the board must tell the truth during an event), the record keeps Integrated-Outside: yes and adds Unreviewed: yes, and
the output says the code reached main without a review. Marathon: a human records it (UAK_HUMAN=NAME ... --reason TEXT,
the reason goes to DECISIONS.md); an agent gets a refusal with the line the human runs. A valid approval of that SHA by
another seen identity lets an agent integrate in both modes with no Unreviewed field. stats counts the unreviewed.
Why (audit of v6.5.0, #7). Real Git, a local bare remote; the fixtures of test_integrate_outside."""
import argparse
import concurrent.futures
import os
import tempfile
from pathlib import Path

from test_hack import Runner, expect, resolve_binary
from test_integrate_outside import (approve, claimed_with_pushed_work, commit_file, fx, integrate, record, seed,
                                    seed_pull, squash_into_main, task_in_review)


def landed(r, name):
    """HACK-001 claimed by agent-1 with two files pushed; the same two files land on main by another commit."""
    f = fx(r, name)
    claimed_with_pushed_work(r, f, "bytes\n", second="second\n")
    seed_pull(r, f)
    commit_file(r, f.seed, "src/one.txt", "bytes\n", "landed by another commit")
    commit_file(r, f.seed, "src/two.txt", "second\n", "landed too")
    seed(r, f, "push", "-q", "origin", "main")
    return f


def marathon(r, f):
    """Mode: marathon on main (the guard reads PROJECT.md on the remote base)."""
    seed_pull(r, f)
    p = f.seed / ".uak" / "PROJECT.md"
    p.write_text("Mode: marathon\n" + p.read_text(encoding="utf-8"), encoding="utf-8")
    r.g(f.seed, "add", ".uak/PROJECT.md")
    r.g(f.seed, "commit", "-q", "-m", "Mode: marathon")
    seed(r, f, "push", "-q", "origin", "main")


def human(r, f, *extra):
    return r.run([r.bash, ".uak/bin/uak", "integrate", "HACK-001", *extra], cwd=f.clones[0], env={
        "UAK_AGENT": "", "UAK_HUMAN": "boss", "UAK_NOW": "1000100", "UAK_REMOTE": "origin"}, allowed=None)


def sprint_agent_integrates_and_record_says_unreviewed(r):
    f = landed(r, "iu-sprint")
    out = integrate(f, agent=0)
    text = out.stdout + out.stderr
    expect(out.returncode == 0, "sprint: an agent records it: rc %d %s" % (out.returncode, text[-500:]))
    expect("without a review" in text, "the output says it: " + text)
    rec = record(f, "HACK-001")
    expect("State: INTEGRATED" in rec and "Integrated-Outside: yes" in rec and "Unreviewed: yes" in rec, "record: " + rec)
    return "Unreviewed: yes"


def marathon_agent_is_refused(r):
    f = landed(r, "iu-marathon-agent")
    marathon(r, f)
    out = integrate(f, agent=0)
    text = out.stdout + out.stderr
    expect(out.returncode != 0, "marathon: an agent is refused: " + text)
    expect("UAK_HUMAN=NAME" in text and "uak integrate HACK-001" in text and "--reason" in text, "it names the human line: " + text)
    expect("State: INTEGRATED" not in record(f, "HACK-001"), "not recorded: " + record(f, "HACK-001"))
    return "refused"


def marathon_human_records_it_with_a_reason(r):
    f = landed(r, "iu-marathon-human")
    marathon(r, f)
    out = human(r, f)
    expect(out.returncode != 0 and "--reason" in out.stdout + out.stderr, "a human needs a reason: " + out.stdout + out.stderr)
    out = human(r, f, "--reason", "merged on GitHub during the event")
    expect(out.returncode == 0, "the human records it: rc %d %s" % (out.returncode, (out.stdout + out.stderr)[-500:]))
    rec = record(f, "HACK-001")
    expect("State: INTEGRATED" in rec and "Integrated-Outside: yes" in rec and "Unreviewed: yes" in rec, "record: " + rec)
    expect("merged on GitHub during the event" in f.show("DECISIONS.md"), "the reason is in DECISIONS.md: " + f.show("DECISIONS.md"))
    return "reason recorded"


def approved_sha_integrates_in_both_modes(r):
    for mode in ("sprint", "marathon"):
        f = fx(r, "iu-approved-" + mode)
        tip = task_in_review(r, f)
        approve(r, f, "HACK-001", tip)
        squash_into_main(r, f, f.branches[0])
        if mode == "marathon":
            marathon(r, f)
        out = integrate(f)
        expect(out.returncode == 0, "%s: approved work is recorded by an agent: rc %d %s" % (mode, out.returncode, (out.stdout + out.stderr)[-500:]))
        rec = record(f, "HACK-001")
        expect("State: INTEGRATED" in rec and "Unreviewed" not in rec, "%s: no Unreviewed field: %s" % (mode, rec))
        expect("without a review" not in out.stdout + out.stderr, "%s: nothing says it was unreviewed" % mode)
    return "both modes"


def stats_counts_unreviewed(r):
    f = landed(r, "iu-stats")
    expect(integrate(f, agent=0).returncode == 0, "integrate")
    out = f.hack(0, "stats", allowed=None)
    expect("outside the gate: 1" in out.stdout and "unreviewed: 1" in out.stdout, "stats: " + out.stdout + out.stderr)
    return "stats line"


def forge_review(r, f, name, reviewer):
    """Rewrite reviews/HACK-001.md on claims as a raw push by someone else (the record keeps its other fields)."""
    work = r.scratch / ("iu-forge-" + f.base.name)
    r.g(r.scratch, "clone", "-q", "-b", "claims", str(f.remote), str(work))
    path = work / "reviews" / "HACK-001.md"
    text = path.read_text(encoding="utf-8")
    expect("Reviewer: agent-2" in text, "the review record: " + text)
    path.write_text(text.replace("Reviewer: agent-2", "Reviewer: " + reviewer), encoding="utf-8")
    r.g(work, "-c", "user.name=forger", "-c", "user.email=f@example.invalid", "commit", "-qam", "forged")
    r.g(work, "push", "-q", "origin", "claims")


def approved_then_more_commits_merged(r, name):
    """agent-2 approves T1; the owner pushes more commits (src/one.txt changed, src/evil.txt added); the PR is squashed."""
    f = fx(r, name)
    tip = task_in_review(r, f)
    approve(r, f, "HACK-001", tip)
    w = f.worktrees[0]
    commit_file(r, w, "src/one.txt", "changed after the approval\n", "HACK-001: more")
    commit_file(r, w, "src/evil.txt", "never reviewed\n", "HACK-001: more files")
    r.g(w, "push", "-q", "origin", f.branches[0])
    squash_into_main(r, f, f.branches[0])
    return f


def approval_of_an_older_sha_is_not_a_review(r):
    f = approved_then_more_commits_merged(r, "iu-older-sprint")
    out = integrate(f)
    text = out.stdout + out.stderr
    expect(out.returncode == 0, "sprint records it: rc %d %s" % (out.returncode, text[-400:]))
    rec = record(f, "HACK-001")
    expect("Unreviewed: yes" in rec and "without a review" in text, "sprint: flagged: " + rec + text)
    f = approved_then_more_commits_merged(r, "iu-older-marathon")
    marathon(r, f)
    out = integrate(f)
    expect(out.returncode != 0 and "UAK_HUMAN=NAME" in out.stdout + out.stderr, "marathon: an agent is refused: " + out.stdout + out.stderr)
    expect("State: INTEGRATED" not in record(f, "HACK-001"), "marathon: not recorded")
    out = human(r, f, "--reason", "owner pushed after the approval")
    expect(out.returncode == 0 and "Unreviewed: yes" in record(f, "HACK-001"), "marathon: the human records it: " + out.stdout + out.stderr)
    return "older SHA"


def mode_with_trailing_space_is_marathon(r):
    for label, line in (("space", "Mode: marathon   \n"), ("cr", "Mode: marathon\r\n"), ("case", "Mode: Marathon\n"), ("bold", "- **Mode:** marathon\n")):
        f = landed(r, "iu-mode-" + label)
        seed_pull(r, f)
        p = f.seed / ".uak" / "PROJECT.md"
        p.write_bytes(line.encode() + p.read_bytes())
        r.g(f.seed, "add", ".uak/PROJECT.md")
        r.g(f.seed, "commit", "-q", "-m", "mode")
        seed(r, f, "push", "-q", "origin", "main")
        out = integrate(f, agent=0)
        expect(out.returncode != 0 and "State: INTEGRATED" not in record(f, "HACK-001"), "%s: read as marathon, an agent is refused: %s" % (label, out.stdout + out.stderr))
    return "trimmed"


def an_agent_cannot_pose_as_the_human(r):
    f = landed(r, "iu-pose")
    marathon(r, f)
    out = r.run([r.bash, ".uak/bin/uak", "integrate", "HACK-001", "--reason", "trust me"], cwd=f.worktrees[0], env={
        "UAK_AGENT": "agent-1", "UAK_HUMAN": "agent-1", "UAK_NOW": "1000100", "UAK_REMOTE": "origin"}, allowed=None)
    expect(out.returncode != 0 and "State: INTEGRATED" not in record(f, "HACK-001"), "UAK_HUMAN set to the agent's own name: " + out.stdout + out.stderr)
    return "refused"


def an_approval_by_the_owner_or_an_unseen_identity_does_not_count(r):
    for reviewer in ("agent-1", "ghost"):
        f = fx(r, "iu-forged-" + reviewer)
        tip = task_in_review(r, f)
        approve(r, f, "HACK-001", tip)
        forge_review(r, f, reviewer, reviewer)
        squash_into_main(r, f, f.branches[0])
        marathon(r, f)
        out = integrate(f)
        expect(out.returncode != 0 and "State: INTEGRATED" not in record(f, "HACK-001"), "%s's approval does not count in marathon: %s" % (reviewer, out.stdout + out.stderr))
    f = fx(r, "iu-forged-sprint")
    tip = task_in_review(r, f)
    approve(r, f, "HACK-001", tip)
    forge_review(r, f, "ghost", "ghost")
    squash_into_main(r, f, f.branches[0])
    out = integrate(f)
    expect(out.returncode == 0 and "Unreviewed: yes" in record(f, "HACK-001"), "sprint: an unseen reviewer is no review: " + out.stdout + out.stderr)
    return "forged approvals"


TESTS = [sprint_agent_integrates_and_record_says_unreviewed, marathon_agent_is_refused,
         marathon_human_records_it_with_a_reason, approved_sha_integrates_in_both_modes, stats_counts_unreviewed,
         approval_of_an_older_sha_is_not_a_review, mode_with_trailing_space_is_marathon, an_agent_cannot_pose_as_the_human,
         an_approval_by_the_owner_or_an_unseen_identity_does_not_count]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case")
    parser.add_argument("--jobs", type=int, default=1 if os.name == "nt" else 3, help="independent scenes at once")
    args = parser.parse_args()
    ok_all = True
    with tempfile.TemporaryDirectory(prefix="uak-integrate-unreviewed-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))

        def one(test):
            try:
                return True, "PASS %s (%s)" % (test.__name__, test(runner))
            except Exception as exc:  # noqa: BLE001
                return False, "FAIL %s (%s)" % (test.__name__, str(exc)[:2500])

        # Each scene has a board (remote, clones, claims) of its own, and the clock is UAK_NOW: they run three at a time.
        with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, args.jobs)) as pool:
            for ok, line in pool.map(one, [t for t in TESTS if not args.case or t.__name__ == args.case]):
                ok_all = ok_all and ok
                print(line, flush=True)
    print("INTEGRATE_UNREVIEWED_RESULT " + ("PASS" if ok_all else "FAIL"))
    return 0 if ok_all else 1


if __name__ == "__main__":
    raise SystemExit(main())
