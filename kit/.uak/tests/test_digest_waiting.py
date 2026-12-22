#!/usr/bin/env python3
"""UAK-453: `uak digest` lists what waits on a person or a lead, one line each with the command to run.
Why (seen 2026-12-16, main 2f26f717b): the digest listed REVIEW and BLOCKED tasks with their Next and did not tell an approved
task from one waiting for a reviewer; it said nothing of the human queue, of tasks the freeze blocks, of a task whose branch is
already on the base, or of commits on the base that belong to no task. In the largest project the orchestrator called
`uak status` 56 times through grep, cut and awk to find "approved, not merged"; one older project ended with 9 tasks open in the
ledger whose pull requests were merged; in another about 120 of 155 commits on main were made outside any task.
After: right under its title the digest prints "Waiting on a person or a lead:" and, in this order, the approved tasks not
merged, the human queue with its reason, the tasks in flight the freeze blocks, the tasks whose tip is already on the local
REMOTE/BASE, the count of commits there that belong to no task and the clean worktrees of integrated tasks. 15 lines at most,
no forge call, nothing written, nothing printed when nothing waits, and no process more for a project with more records.
One fixture carries the six plan cases (real Git, a local bare remote, the records written straight on claims)."""
import argparse
import os
import tempfile
import time
from pathlib import Path

from test_claims_perf import processes
from test_hack import Runner, expect, resolve_binary
from test_v592 import bash_major

NOW = "1000400"
HEAD = "Waiting on a person or a lead:"
ESC = "\x1b"
STATE = {}


def record(tid, state, **fields):
    text = "# %s\nID: %s\nState: %s\n" % (tid, tid, state)
    for key, value in fields.items():
        text += "%s: %s\n" % (key.replace("_", "-"), value)
    return text


def push_claims(r, f, put):
    """Files written straight on the claims branch, one commit: {path under claims: text}."""
    STATE["n"] = STATE.get("n", 0) + 1
    work = r.scratch / ("claims-%d" % STATE["n"])
    r.g(r.scratch, "clone", "-q", "--branch", "claims", f.remote, work)
    r.g(work, "config", "user.name", "Fixture")
    r.g(work, "config", "user.email", "fixture@example.invalid")
    for path, text in put.items():
        (work / path).parent.mkdir(parents=True, exist_ok=True)
        (work / path).write_bytes(text.encode("utf-8"))
    r.g(work, "add", "-A")
    r.g(work, "commit", "-q", "-m", "records")
    r.g(work, "push", "-q", "origin", "claims")


def commit(r, repo, name, message, text="x\n"):
    (repo / name).parent.mkdir(parents=True, exist_ok=True)
    (repo / name).write_text(text, encoding="utf-8")
    r.g(repo, "add", "-A")
    r.g(repo, "commit", "-q", "-m", message)
    return r.g(repo, "rev-parse", "HEAD").stdout.strip()


def digest(r, f, now=NOW, extra=None):
    env = {"UAK_AGENT": "agent-1", "UAK_REMOTE": "origin", "UAK_HUMAN": "", "UAK_NOW": now, "UAK_DEDUPE": "off"}
    env.update(extra or {})
    out = r.run([r.bash, ".uak/bin/uak", "digest"], cwd=f.worktrees[0], env=env, allowed=None)
    expect(out.returncode == 0, "uak digest: rc %d: %s" % (out.returncode, (out.stdout + out.stderr)[-1500:]))
    return out.stdout


def block(out):
    """The lines of the new section: from its title to the first line the digest printed before this task."""
    lines = out.splitlines()
    if HEAD not in lines:
        return []
    got = []
    for line in lines[lines.index(HEAD) + 1:]:
        if line.startswith(("No pending reviews", "Rule: ", "Capacity: ", "Merged without", "Everything on one page", "- ", "  ")) \
                or " | REVIEW | " in line or " | BLOCKED | " in line or " | STALLED | " in line:
            break
        got.append(line)
    return got


def tasks(n):
    return {"HACK-%03d" % i: "src/t%02d/" % i for i in range(1, n + 1)}


def fixture(r):
    """HACK-001 approved, HACK-002 in the human queue, HACK-003 claimed and frozen, HACK-004 in REVIEW and merged on main by
    hand, two direct commits on main, HACK-005 integrated with a clean worktree; and what must NOT be listed: HACK-006
    integrated by a merge commit its record names, HACK-007 integrated with a dirty worktree, HACK-008 Freeze-Allowed in the
    backlog, HACK-009 claimed with a branch that has no commit of its own and allowed by a human."""
    if "f" in STATE:
        return STATE["f"]
    f = r.fixture("waiting", paths=tasks(9), count=1)
    f.claim(0, "HACK-009")
    seed, clone = f.seed, f.clones[0]
    r.g(seed, "checkout", "-q", "-b", "feat/hack-004")
    commit(r, seed, "src/t04/a.txt", "four: a")
    tip4 = commit(r, seed, "src/t04/b.txt", "four: b")
    r.g(seed, "checkout", "-q", "-b", "feat/hack-006", "main")
    tip6 = commit(r, seed, "src/t06/a.txt", "six: a")
    r.g(seed, "checkout", "-q", "main")
    project = (seed / ".uak/PROJECT.md").read_text(encoding="utf-8") + "Freeze-Epoch: 1000300\n"
    backlog = (seed / ".uak/TASKS.md").read_text(encoding="utf-8").replace(
        "- **Paths:** src/t08/", "- **Paths:** src/t08/\n- **Freeze-Allowed:** yes")
    (seed / ".uak/TASKS.md").write_text(backlog, encoding="utf-8")
    commit(r, seed, ".uak/PROJECT.md", "direct: the freeze", project)
    commit(r, seed, "notes.txt", "direct: notes")
    r.g(seed, "merge", "-q", "--no-ff", "-m", "Merged by hand", "feat/hack-004")
    r.g(seed, "merge", "-q", "--no-ff", "-m", "Merged by the gate", "feat/hack-006")
    merge6 = r.g(seed, "rev-parse", "HEAD").stdout.strip()
    r.g(seed, "push", "-q", "origin", "main", "feat/hack-004", "feat/hack-006")
    r.g(clone, "fetch", "-q", "origin")
    for tid, dirty in (("HACK-005", False), ("HACK-007", True)):
        wt = f.base / "agent-1-wt" / tid.lower()
        r.g(clone, "worktree", "add", "-q", "-b", "feat/" + tid.lower(), wt, "origin/main")
        if dirty:
            (wt / "left-over.txt").write_text("not committed\n", encoding="utf-8")
    sha = "a" * 40
    put = {
        "tasks/HACK-001.md": record("HACK-001", "REVIEW", Owner="agent-1" + ESC + "]0;pwn\x07", Branch="feat/hack-001", Task_Tip=sha,
                                    Updated="1000000", PR="https://example.invalid/pull/1", Next="wait"),
        "reviews/HACK-001.md": "ID: HACK-001\nSHA: %s\nVerdict: approve\nReviewer: agent-2\nReviewed: 1000100\n" % sha,
        "tasks/HACK-002.md": record("HACK-002", "REVIEW", Owner="agent-1", Branch="feat/hack-002", Task_Tip=sha, Updated="1000000", Next="wait"),
        "reviews/HACK-002.md": "ID: HACK-002\nSHA: %s\nVerdict: approve\nReviewer: agent-2\nReviewed: 1000100\n" % sha,
        "queue/HACK-002.md": "ID: HACK-002\nState: HUMAN\nOwner: agent-1\nUpdated: 1000200\nReason: Smoke red" + ESC + "[31m: exit 2\x07 \u202egnp\n",
        "tasks/HACK-003.md": record("HACK-003", "CLAIMED", Owner="agent-3", Branch="feat/hack-003", Next="build"),
        "tasks/HACK-004.md": record("HACK-004", "REVIEW", Owner="agent-4", Branch="feat/hack-004", Task_Tip=tip4, Updated="1000000", Next="wait"),
        "tasks/HACK-005.md": record("HACK-005", "INTEGRATED", Owner="agent-5", Branch="feat/hack-005"),
        "tasks/HACK-006.md": record("HACK-006", "INTEGRATED", Owner="agent-6", Branch="feat/hack-006", Task_Tip=tip6, Merge_Commit=merge6),
        "tasks/HACK-007.md": record("HACK-007", "INTEGRATED", Owner="agent-7", Branch="feat/hack-007"),
        "tasks/HACK-008.md": record("HACK-008", "CLAIMED", Owner="agent-8", Branch="feat/hack-008", Next="build"),
        "backlog/ALLOW.md": "# Freeze exceptions (uak allow)\n\n- HACK-001 | 1000350 | ana | demo fix\n- HACK-002 | 1000350 | ana | demo fix\n"
                            "- HACK-009 | 1000350 | ana | demo fix\n",
    }
    push_claims(r, f, put)
    STATE["f"], STATE["tip4"] = f, tip4
    STATE["out"] = digest(r, f)
    return f


L1 = "HACK-001 is approved and not merged (owner agent-1?]0;pwn?): bash .uak/bin/uak merge HACK-001"
L2 = ("HACK-002 is in the human queue: Smoke red?[31m: exit 2? ?gnp · if its pull request is fine, merge it on the forge, "
      "then record it: bash .uak/bin/uak integrate HACK-002")
L3 = "HACK-003 (CLAIMED): the freeze blocks uak merge HACK-003; a human allows it: UAK_HUMAN=NAME bash .uak/bin/uak allow HACK-003 --reason TEXT"
L4 = "HACK-004 (REVIEW): its tip %s is already on origin/main; record it: bash .uak/bin/uak integrate HACK-004"
L5 = ("2 of the 8 commits on origin/main (as fetched here) belong to no task (no record names them as Merge-Commit and no merge "
      "of a task brought them in). New work starts with: bash .uak/bin/wt new ID")
L6 = "HACK-005 is integrated and its worktree has no uncommitted change; remove it: bash .uak/bin/wt rm HACK-005"


def want(r):
    fixture(r)
    return [L1, L2, L3, L4 % STATE["tip4"][:7], L5, L6]


def once(r, line):
    out = STATE["out"]
    expect(out.splitlines().count(line) == 1, "expected once: %r\nthe digest:\n%s" % (line, out))


def approved_unmerged_is_listed_first(r):
    lines, out = want(r), STATE["out"]
    all_lines = out.splitlines()
    expect(all_lines[:1] and all_lines[0].startswith("Human digest | epoch "), "the title stays the first line:\n" + out)
    expect(all_lines[1:3] == [HEAD, L1], "the section opens the digest and the approved task is its first line:\n" + out)
    expect(block(out) == lines, "each line once, in the order of the plan.\nexpected:\n%s\ngot:\n%s" % ("\n".join(lines), out))
    return "6 lines in order, the approved task first"


def the_human_queue_is_listed(r):
    want(r)
    once(r, L2)
    out = STATE["out"]
    expect("HACK-002 is approved" not in out, "a task in the human queue is listed once, by its queue entry:\n" + out)
    return "the reason is printed, the command is integrate"


def freeze_blocked_tasks_are_listed(r):
    want(r)
    once(r, L3)
    out = STATE["out"]
    for tid, why in (("HACK-008", "Freeze-Allowed: yes in the backlog"), ("HACK-009", "a line of ALLOW.md"), ("HACK-001", "a line of ALLOW.md")):
        expect("the freeze blocks uak merge " + tid not in out, "%s passes the freeze (%s) and is not listed as blocked:\n%s" % (tid, why, out))
    before = digest(r, fixture(r), now="1000200")
    expect("the freeze blocks" not in before, "before the freeze no task is blocked by it:\n" + before)
    return "only the task with no exception, and only after the freeze"


def a_branch_on_main_is_named_with_integrate(r):
    lines = want(r)
    once(r, lines[3])
    out = STATE["out"]
    expect("integrate HACK-009" not in out and "integrate HACK-003" not in out,
           "a claimed task whose branch has no commit of its own (or no branch) is not said to be on main:\n" + out)
    expect("the freeze blocks uak merge HACK-004" not in out, "a task already on main is listed once, with integrate:\n" + out)
    return "REVIEW and merged by hand: integrate"


def commits_outside_tasks_are_counted(r):
    want(r)
    once(r, L5)
    return "2 direct commits of 8; the root, the hand merge of an open task and a recorded merge with its branch are not counted"


def clean_integrated_worktrees_are_listed(r):
    want(r)
    once(r, L6)
    out = STATE["out"]
    expect("wt rm HACK-007" not in out, "a worktree with an uncommitted file is not offered for removal:\n" + out)
    expect("wt rm HACK-006" not in out and "wt rm HACK-009" not in out, "only worktrees that exist, of integrated tasks:\n" + out)
    return "the clean one only"


def text_from_records_is_printed_clean(r):
    want(r)
    out = "\n".join(block(STATE["out"]))
    for bad, name in ((ESC, "ESC"), ("\x07", "BEL"), ("\u202e", "a bidi override"), ("\r", "CR")):
        expect(bad not in out, "%s reached the terminal in the new section:\n%r" % (name, out))
    expect(L1 in out and L2 in out, "the owner and the reason are there, cleaned:\n" + out)
    return "an owner and a reason with control bytes print as ?"


def nothing_is_written_and_no_forge_is_called(r):
    f = fixture(r)
    shim = r.scratch / "forge-shim"
    shim.mkdir(exist_ok=True)
    marker = r.scratch / "forge-called"
    for name in ("gh", "glab", "curl"):
        (shim / name).write_text("#!/usr/bin/env bash\necho called >> '%s'\nexit 1\n" % marker.as_posix(), encoding="utf-8")
        os.chmod(shim / name, 0o755)

    def snapshot():
        refs = r.g(f.remote, "for-each-ref", "--format=%(refname) %(objectname)").stdout
        local = r.g(f.clones[0], "for-each-ref", "--format=%(refname) %(objectname)").stdout
        status = "".join(r.g(d, "status", "--porcelain").stdout for d in [f.worktrees[0], f.base / "agent-1-wt" / "hack-005"])
        return refs, local, status

    before = snapshot()
    out = digest(r, f, extra={"PATH": shim.as_posix() + os.pathsep + r.env.get("PATH", os.environ.get("PATH", ""))})
    expect(block(out) == want(r), "the same section with the forge tools replaced:\n" + out)
    expect(not marker.exists(), "the digest called a forge tool: " + (marker.read_text() if marker.exists() else ""))
    expect(snapshot() == before, "the digest changed a ref or a file:\nbefore %r\nafter %r" % (before, snapshot()))
    return "no gh, glab or curl; the remote's refs, the clone's refs and two worktrees unchanged"


def nothing_waiting_prints_nothing_new(r):
    f = r.fixture("waiting-none", paths=tasks(3), count=1)
    f.claim(0, "HACK-001")
    out = digest(r, f)
    for word in (HEAD, "approved and not merged", "human queue", "the freeze blocks", "is already on", "belong to no task", "wt rm"):
        expect(word not in out, "nothing waits, yet the digest says %r:\n%s" % (word, out))
    expect(out.splitlines()[0].startswith("Human digest | epoch ") and "Rule: " in out, "the digest itself is printed:\n" + out)
    return "one claim, one root commit: not a word"


def at_most_15_lines(r):
    f = r.fixture("waiting-many", paths=tasks(21), count=1)
    f.claim(0, "HACK-021")
    r.run([r.bash, "-c", 'for i in $(seq 1 55); do git commit -q --allow-empty -m "direct $i" || exit 1; done'], cwd=f.seed)
    r.g(f.seed, "push", "-q", "origin", "main")
    r.g(f.clones[0], "fetch", "-q", "origin")
    sha, put = "b" * 40, {}
    for i in range(1, 15):
        tid = "HACK-%03d" % i
        put["tasks/%s.md" % tid] = record(tid, "REVIEW", Owner="agent-1", Task_Tip=sha, Updated="1000000", Next="wait")
        put["reviews/%s.md" % tid] = "ID: %s\nSHA: %s\nVerdict: approve\nReviewer: agent-2\nReviewed: 1000100\n" % (tid, sha)
    push_claims(r, f, put)
    got = block(digest(r, f))
    more = "and 2 more (they show here once these are done: bash .uak/bin/uak digest)"
    expect(len(got) == 14 and got[-1] == more and got[12].startswith("HACK-013 is approved"),
           "15 items: 13 lines and the count of the rest, 15 lines with the title.\n" + "\n".join(got))
    push_claims(r, f, {"tasks/HACK-014.md": record("HACK-014", "CANCELLED")})
    got = block(digest(r, f))
    line = ("50 of the last 50 commits on origin/main (as fetched here) belong to no task (no record names them as Merge-Commit "
            "and no merge of a task brought them in). New work starts with: bash .uak/bin/wt new ID")
    expect(len(got) == 14 and got[-1] == line and got[12].startswith("HACK-013 is approved"),
           "14 items fit whole (15 lines with the title), the last 50 of 56 commits counted.\n" + "\n".join(got))
    return "15 items print as 15 lines with the count of the rest; 14 items print whole; 56 commits count as the last 50"


def the_cost_does_not_grow_with_integrated_tasks(r):
    f = r.fixture("waiting-cost", paths=tasks(2), count=1)
    f.claim(0, "HACK-001")
    counts = []
    env = {"UAK_AGENT": "agent-1", "UAK_REMOTE": "origin", "UAK_HUMAN": "", "UAK_NOW": NOW, "UAK_DEDUPE": "off"}
    for first, last in ((100, 120), (120, 400)):
        push_claims(r, f, {"tasks/OLD-%03d.md" % i: record("OLD-%03d" % i, "INTEGRATED", Owner="agent-9", Merge_Commit="c" * 40)
                           for i in range(first, last)})
        digest(r, f)
        n, out = processes(r, f.worktrees[0], [".uak/bin/uak", "digest"], "", env)
        expect(out.returncode == 0, "uak digest failed: " + (out.stdout + out.stderr)[-400:])
        counts.append(n)
    if bash_major(r) < 4:
        return "not counted on bash %d (no $BASHPID); Linux and Windows count" % bash_major(r)
    expect(counts[0] == counts[1], "uak digest: %d processes with 20 integrated tasks, %d with 300" % tuple(counts))
    return "%d processes with 20 integrated tasks and with 300" % counts[0]


TESTS = [approved_unmerged_is_listed_first, the_human_queue_is_listed, freeze_blocked_tasks_are_listed,
         a_branch_on_main_is_named_with_integrate, commits_outside_tasks_are_counted, clean_integrated_worktrees_are_listed,
         text_from_records_is_printed_clean, nothing_is_written_and_no_forge_is_called, nothing_waiting_prints_nothing_new,
         at_most_15_lines, the_cost_does_not_grow_with_integrated_tasks]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    results = []
    with tempfile.TemporaryDirectory(prefix="uak-digest-waiting-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        for test in TESTS:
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
    print("DIGEST_WAITING_RESULT %s passed=%d failed=%d" % ("PASS" if passed == len(results) else "FAIL", passed, len(results) - passed))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
