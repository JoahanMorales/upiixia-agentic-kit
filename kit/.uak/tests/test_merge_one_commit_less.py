#!/usr/bin/env python3
"""UAK-445: a merge that finds the queue free writes its queue entry and the merge lock in one claims commit.

  an_empty_queue_takes_the_lock_with_the_entry  two claims commits and two pushes (enqueue-and-lock, finalize) where there
                                    were three; the first holds the entry (MERGING) and the lock, and the readers (status,
                                    digest, next) read that commit as they read the two; a finished or HUMAN entry is not a wait
  a_clock_that_moves_still_makes_two_pushes  the same merge under a clock that moves at each reading: the gate takes no second
                                    lock (under a fixed clock it would be equal to the first and never pushed), and the
                                    lease counts from the lock, not from the start of the merge
  a_busy_queue_enqueues_as_before   another task WAITING: three commits; another's live lock: only the entry, MERGE_BUSY and
                                    exit 3; another's lock whose lease ran out: three commits, its task to the human
  an_own_old_lock_is_taken_back     the lock an interrupted merge of the same task left, its lease running or over, is replaced
                                    in the one commit; the same agent's lock on ANOTHER task is not
  a_bad_wait_leaves_no_lock        an unusable Merge-Wait-Seconds: today's error, no lock written
  a_killed_merge_frees_the_queue_at_its_lease  SIGKILL after that one commit: the next merge is refused until the lease ends,
                                    then lands
  a_push_that_landed_unheard_gives_the_lock_back  the one commit lands and the answer is lost: the merge ends refused, as
                                    before, and leaves no lock
  merges_started_together_have_one_holder  four merges at once, `--rounds` times: never one holder over another, every one
                                    lands, no lock is left
  merges_started_together_with_trains_have_one_holder  the same once with trains on (the settings of the kit): one holder at a
                                    time, every task lands, alone or in the train of another merge, no lock is left

Real Git, a local bare remote. Windows skips the last four (no SIGKILL of a process group or of
the remote's receive-pack; four merges at once take minutes).
Standard library only. Run: python3 kit/.uak/tests/test_merge_one_commit_less.py [--case NAME] [--rounds N]."""
import argparse
import concurrent.futures
import os
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_hack import Runner, expect, resolve_binary  # noqa: E402
from test_review_merge import actor, approve, fixture, judge, ready  # noqa: E402

WINDOWS = os.name == "nt"
LOCK = "queue/merge-lock.md"
ROUNDS = 1
HOOK = '#!/bin/sh\necho push >> "$GIT_DIR/pushes"\nexit 0\n'


def value(text, key):
    for line in text.splitlines():
        if line.startswith(key + ": "):
            return line[len(key) + 2:].strip()
    return ""


def settings(f, *pairs):
    """Lines of the base's PROJECT.md changed, in every worktree."""
    page = f.seed / ".uak/PROJECT.md"
    text = page.read_text(encoding="utf-8")
    for old, new in pairs:
        expect(old in text, "the fixture's PROJECT.md has " + old)
        text = text.replace(old, new)
    page.write_text(text, encoding="utf-8")
    f.r.g(f.seed, "commit", "-q", "-am", "Merge settings of this case")
    f.r.g(f.seed, "push", "-q", "origin", "main")


def board(r, name, count=2, shipped=1, project=()):
    """`count` tasks, the first `shipped` of them handed in and approved; the remote counts its pushes."""
    f = fixture(r, "one-" + name, count=count)
    if project:
        settings(f, *project)
        for clone, worktree in zip(f.clones, f.worktrees):
            r.g(clone, "fetch", "-q", "origin", "main")
            r.g(worktree, "reset", "-q", "--hard", "origin/main")
    judge(f)
    for k in range(shipped):
        task = "HACK-%03d" % (k + 1)
        approve(f, task, ready(f, k, task))
    hook = f.remote / "hooks" / "pre-receive"
    hook.write_bytes(HOOK.encode("utf-8"))
    hook.chmod(0o755)
    mark(f)
    return f


def write_claims(f, files, message):
    """Files committed straight onto the claims branch, their bytes as given: what the kit writes ends its lines in LF on every
    system, and these cases compare the two byte for byte (a text-mode write ends them in CRLF on Windows)."""
    work = f.base / ("claims-edit-%d" % time.monotonic_ns())
    f.r.g(f.base, "clone", "-q", "--branch", "claims", str(f.remote), str(work))
    for rel, text in files.items():
        (work / rel).parent.mkdir(parents=True, exist_ok=True)
        (work / rel).write_bytes(text.encode("utf-8"))
        f.r.g(work, "add", rel)
    f.r.g(work, "commit", "-q", "-m", message)
    f.r.g(work, "push", "-q", "origin", "claims")


def tip(f, ref="claims"):
    return f.r.g(f.remote, "rev-parse", ref).stdout.strip()


def mark(f):
    (f.remote / "pushes").write_text("", encoding="utf-8")
    f.mark = tip(f)


def pushes(f):
    return len((f.remote / "pushes").read_text(encoding="utf-8").split())


def commits(f):
    """The claims commits since mark(), oldest first."""
    return f.r.g(f.remote, "rev-list", "--reverse", f.mark + "..claims").stdout.split()


def at(f, rev, path):
    out = f.r.g(f.remote, "show", "%s:%s" % (rev, path), allowed=None)
    return out.stdout if out.returncode == 0 else ""


def subjects(f):
    return [f.r.g(f.remote, "log", "-1", "--format=%s", c).stdout.strip() for c in commits(f)]


def merge(f, index=0, now=1000030):
    return actor(f, "agent-%d" % (index + 1), "merge", "HACK-%03d" % (index + 1), now=now, allowed=None, timeout=300)


def both(out):
    return "rc %d: %s%s" % (out.returncode, out.stdout[-1500:], out.stderr[-1500:])


def entry(task, state, owner="agent-2"):
    return "ID: %s\nState: %s\nOwner: %s\nQueued: 1000005\nReason: Waiting for queue\n" % (task, state, owner)


def lock_of(owner, task, until):
    return "Owner: %s\nTask: %s\nToken: hack.OLD123-%s-%s\nLease-Until: %d\nUpdated: 1000022\n" % (owner, task, owner, task, until)


def an_empty_queue_takes_the_lock_with_the_entry(r):
    f = board(r, "empty", count=3)
    # What is in the queue folder and does not wait: a merged task and one that a human has.
    write_claims(f, {"queue/HACK-002.md": entry("HACK-002", "INTEGRATED"), "queue/HACK-003.md": entry("HACK-003", "HUMAN")}, "old entries")
    mark(f)
    out = merge(f)
    expect(out.returncode == 0 and "OK merge HACK-001 | INTEGRATED" in out.stdout, both(out))
    made = commits(f)
    expect(len(made) == 2, "two claims commits (it was three): %s" % subjects(f))
    expect(pushes(f) == 2, "two pushes (it was three): %d" % pushes(f))
    expect(subjects(f) == ["uak: merge HACK-001 enqueue_lock (agent-1)", "uak: merge HACK-001 finalize (agent-1)"], str(subjects(f)))
    q, lock = at(f, made[0], "queue/HACK-001.md"), at(f, made[0], LOCK)
    expect(q == "ID: HACK-001\nState: MERGING\nOwner: agent-1\nQueued: 1000030\nReason: Waiting for queue\n", "the entry as the two steps left it: " + q)
    expect([value(lock, k) for k in ("Owner", "Task", "Lease-Until", "Updated")] == ["agent-1", "HACK-001", "1001830", "1000030"]
           and value(lock, "Token").endswith("-agent-1-HACK-001"), "the lock, with the lease of the settings: " + lock)
    expect(not at(f, "claims", LOCK) and value(at(f, "claims", "queue/HACK-001.md"), "State") == "INTEGRATED", "released and recorded")
    # The readers, on the claims branch as that one commit left it and as the two steps left it (the entry, then the lock).
    end, seen = tip(f), []
    r.g(f.remote, "update-ref", "refs/heads/claims", made[0])
    f.mark = f.r.g(f.remote, "rev-parse", made[0] + "^").stdout.strip()
    for two in (False, True):
        if two:
            r.g(f.remote, "update-ref", "refs/heads/claims", f.mark)
            write_claims(f, {"STATE.md": at(f, made[0], "STATE.md"), "queue/HACK-001.md": q.replace("MERGING", "WAITING")}, "uak: merge HACK-001 enqueue (agent-1)")
            write_claims(f, {"queue/HACK-001.md": q, LOCK: lock}, "uak: merge HACK-001 lock (agent-1)")
        expect(r.g(f.remote, "rev-parse", "claims^{tree}").stdout == r.g(f.remote, "rev-parse", made[0] + "^{tree}").stdout, "the same tree")
        got = [actor(f, "agent-3", *cmd, now=1000040, allowed=None) for cmd in (("status",), ("status", "--task", "HACK-001"), ("next",), ("digest",))]
        # `next` says once per clone that gh is not logged in: not about the queue.
        seen.append([(o.returncode, [l for l in o.stdout.splitlines() if not l.startswith("PREFLIGHT: ")]) for o in got])
    for one, two in zip(*seen):
        expect(one == two, "status, next and digest say the same: %s\n--- two steps: %s" % (one, two))
    r.g(f.remote, "update-ref", "refs/heads/claims", end)
    return "2 commits, 2 pushes"


def moving_clock(r, folder, start, step):
    """The command that runs bash with a `date` whose `+%s` moves `step` seconds at each reading; any other use of it is the
    machine's own. PATH is set inside bash: Git for Windows' bash.exe puts its own /usr/bin first in the PATH it is given."""
    folder.mkdir()
    real = r.run([r.bash, "-c", "command -v date"]).stdout.strip()
    stub = folder / "date"
    stub.write_bytes(("""#!/bin/sh
[ "$*" = +%%s ] || exec '%s' "$@"
echo tick >> '%s/ticks'
n=$(wc -l < '%s/ticks')
echo $((%d + n * %d))
""" % (real, folder.as_posix(), folder.as_posix(), start, step)).encode("utf-8"))
    stub.chmod(0o755)
    return [r.bash, "-c", 'PATH="$(cygpath -u "$1" 2>/dev/null || printf "%s" "$1"):$PATH"; export PATH; shift; exec "$BASH" "$@"',
            "clock", folder.as_posix()]


def a_clock_that_moves_still_makes_two_pushes(r):
    f = board(r, "clock", count=1)
    clock = moving_clock(r, f.remote.parent / "clock-date", 1000030, 7)
    env = {"UAK_NOW": "", "UAK_AGENT": "agent-1", "UAK_HUMAN": "", "UAK_REVIEW_MODE": "claims"}
    read = r.run(clock + ["-c", "date +%s; date +%s"], cwd=f.clones[0], env=env).stdout.split()
    expect(read == ["1000037", "1000044"], "bash reads the clock of this case: %s" % read)
    out = r.run(clock + [".uak/bin/uak", "merge", "HACK-001"], cwd=f.clones[0], env=env, allowed=None, timeout=300)
    expect(out.returncode == 0 and "OK merge HACK-001 | INTEGRATED" in out.stdout, both(out))
    expect(pushes(f) == 2, "two pushes, the lock is not taken again: %d, %s" % (pushes(f), subjects(f)))
    expect(subjects(f) == ["uak: merge HACK-001 enqueue_lock (agent-1)", "uak: merge HACK-001 finalize (agent-1)"], str(subjects(f)))
    first = commits(f)[0]
    q, lock = at(f, first, "queue/HACK-001.md"), at(f, first, LOCK)
    queued, updated, until = int(value(q, "Queued") or 0), int(value(lock, "Updated") or 0), int(value(lock, "Lease-Until") or 0)
    expect(1000030 < queued < 1000030 + 7 * 1000, "the merge read this clock: " + q)
    expect(updated > queued and until == updated + 1800, "the lease counts from the lock, not from the start: %s%s" % (q, lock))
    return "2 pushes; the lock %d s after the start" % (updated - queued)


def a_busy_queue_enqueues_as_before(r):
    three = ["uak: merge HACK-001 %s (agent-1)" % a for a in ("enqueue", "lock", "finalize")]
    f = board(r, "busy", project=[("Merge-Wait-Seconds: 600", "Merge-Wait-Seconds: 1")])
    start = tip(f)
    base = tip(f, "main")
    write_claims(f, {"queue/HACK-002.md": entry("HACK-002", "WAITING")}, "another task waits")
    mark(f)
    out = merge(f)
    expect(out.returncode == 0 and "INTEGRATED" in out.stdout, "lands: " + both(out))
    expect(subjects(f) == three and pushes(f) == 3, "three commits and pushes, as before: %s, %d" % (subjects(f), pushes(f)))
    first = commits(f)[0]
    expect(value(at(f, first, "queue/HACK-001.md"), "State") == "WAITING" and not at(f, first, LOCK), "the first commit only enqueues")
    expect(value(at(f, "claims", "queue/HACK-002.md"), "State") == "WAITING", "the other task still waits")
    # Another merge holds the lock.
    r.g(f.remote, "update-ref", "refs/heads/claims", start)
    r.g(f.remote, "update-ref", "refs/heads/main", base)
    held = lock_of("agent-2", "HACK-002", 1000500)
    write_claims(f, {LOCK: held, "queue/HACK-002.md": entry("HACK-002", "MERGING")}, "another merge runs")
    mark(f)
    out = merge(f)
    expect(out.returncode == 3 and "MERGE_BUSY HACK-001 | HACK-002 is merging; nothing was lost. Run uak merge HACK-001 again in a few minutes." in out.stdout,
           "today's words and exit: " + both(out))
    expect(subjects(f) == three[:1] and at(f, "claims", LOCK) == held, "the entry only, the lock untouched: %s" % subjects(f))
    expect(value(at(f, "claims", "queue/HACK-001.md"), "State") == "WAITING", "it waits")
    # The same holder, once its lease has run out.
    mark(f)
    out = merge(f, now=1000500)
    expect(out.returncode == 0 and "INTEGRATED" in out.stdout, "lands after the lease: " + both(out))
    expect(subjects(f) == three, "three commits, as before: %s" % subjects(f))
    other = at(f, "claims", "queue/HACK-002.md")
    expect(value(other, "State") == "HUMAN" and value(other, "Reason") == "Lock lease expired; revalidate before merging", "the dead holder's task: " + other)
    return "3 commits; MERGE_BUSY; 3 commits after the lease"


def an_own_old_lock_is_taken_back(r):
    f = board(r, "own", project=[("Merge-Wait-Seconds: 600", "Merge-Wait-Seconds: 1")])
    start, base = tip(f), tip(f, "main")
    for label, until in (("its lease running", 1009999), ("its lease over", 1000029)):
        r.g(f.remote, "update-ref", "refs/heads/claims", start)
        r.g(f.remote, "update-ref", "refs/heads/main", base)
        write_claims(f, {LOCK: lock_of("agent-1", "HACK-001", until), "queue/HACK-001.md": entry("HACK-001", "MERGING", "agent-1")}, "an interrupted merge")
        mark(f)
        out = merge(f)
        expect(out.returncode == 0 and "INTEGRATED" in out.stdout, "%s: %s" % (label, both(out)))
        made = commits(f)
        expect(len(made) == 2 and pushes(f) == 2, "%s: taken back in the one commit: %s" % (label, subjects(f)))
        lock = at(f, made[0], LOCK)
        expect("OLD123" not in lock and value(lock, "Lease-Until") == "1001830", "%s: a new token and lease: %s" % (label, lock))
        expect(value(at(f, made[0], "queue/HACK-001.md"), "State") == "MERGING", label + ": the entry says MERGING")
        expect(not at(f, "claims", LOCK), label + ": released at the end")
    r.g(f.remote, "update-ref", "refs/heads/claims", start)
    r.g(f.remote, "update-ref", "refs/heads/main", base)
    held = lock_of("agent-1", "HACK-002", 1009999)
    write_claims(f, {LOCK: held}, "the same agent merges another task")
    mark(f)
    out = merge(f)
    expect(out.returncode == 3 and "MERGE_BUSY HACK-001 | HACK-002 is merging" in out.stdout and at(f, "claims", LOCK) == held,
           "the same agent's lock on another task is not taken: " + both(out))
    return "running and expired"


def a_bad_wait_leaves_no_lock(r):
    f = board(r, "bad-wait", count=1)
    settings(f, ("Merge-Wait-Seconds: 600", "Merge-Wait-Seconds: 0"))
    mark(f)
    out = merge(f)
    expect(out.returncode != 0 and "Merge lease/wait must be positive seconds." in out.stdout + out.stderr, "today's error: " + both(out))
    expect(subjects(f) == ["uak: merge HACK-001 enqueue (agent-1)"] and not at(f, "claims", LOCK), "no lock: %s" % subjects(f))
    return "no lock"


def start(f, index, now):
    env = f.r.env.copy()
    env.update({"UAK_AGENT": "agent-%d" % (index + 1), "UAK_HUMAN": "", "UAK_NOW": str(now), "UAK_REMOTE": "origin", "UAK_REVIEW_MODE": "claims"})
    env["TMPDIR"] = str(f.base)  # a SIGKILLed merge leaves its hack.* folder: here it goes with the board
    log = tempfile.TemporaryFile()
    p = subprocess.Popen([f.r.bash, ".uak/bin/uak", "merge", "HACK-%03d" % (index + 1)], cwd=str(f.worktrees[index]), env=env,
                         stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True)
    p.log = log
    return p


def finish(p, seconds):
    """Its exit code and output; killed with its group when it does not end in time."""
    try:
        code = p.wait(timeout=max(1, seconds))
    except subprocess.TimeoutExpired:
        os.killpg(p.pid, signal.SIGKILL)
        code = "no end (%s)" % p.wait()
    p.log.seek(0)
    text = p.log.read().decode("utf-8", "replace")
    p.log.close()
    return code, text


def a_killed_merge_frees_the_queue_at_its_lease(r):
    if WINDOWS:
        return "skipped on Windows (no process group to SIGKILL)"
    f = board(r, "killed", shipped=2, project=[("Merge-Wait-Seconds: 600", "Merge-Wait-Seconds: 1\nMerge-Train-Max: 1")])
    # Killed as soon as the remote has its first commit: the hook runs once the claims branch has moved.
    hook = f.remote / "hooks" / "post-receive"
    hook.write_text('#!/bin/sh\n[ ! -f "$GIT_DIR/arm" ] || { rm -f "$GIT_DIR/arm"; touch "$GIT_DIR/inside"; sleep 20; }\nexit 0\n', encoding="utf-8")
    hook.chmod(0o755)
    (f.remote / "arm").write_text("", encoding="utf-8")
    p, end = start(f, 0, 1000030), time.monotonic() + 120
    while p.poll() is None and not (f.remote / "inside").exists() and time.monotonic() < end:
        time.sleep(0.05)
    reached = (f.remote / "inside").exists() and p.poll() is None
    if p.poll() is None:
        os.killpg(p.pid, signal.SIGKILL)
    said = finish(p, 30)
    expect(reached, "the first push landed: %s" % (said,))
    expect(subjects(f) == ["uak: merge HACK-001 enqueue_lock (agent-1)"], "killed after the one commit: %s" % subjects(f))
    held = at(f, "claims", LOCK)
    until = int(value(held, "Lease-Until") or 0)
    expect(until == 1000030 + 1800, "the bound is the lease: " + held)
    out = merge(f, 1, now=until - 1)
    expect(out.returncode == 3 and "MERGE_BUSY HACK-002 | HACK-001 is merging" in out.stdout and at(f, "claims", LOCK) == held, "refused before the bound: " + both(out))
    out = merge(f, 1, now=until)
    expect(out.returncode == 0 and "OK merge HACK-002 | INTEGRATED" in out.stdout, "lands at the bound: " + both(out))
    dead = at(f, "claims", "queue/HACK-001.md")
    expect(value(dead, "State") == "HUMAN" and value(dead, "Reason") == "Lock lease expired; revalidate before merging", "the dead merge's entry: " + dead)
    expect(not at(f, "claims", LOCK), "no lock left")
    return "refused at %d, landed at %d" % (until - 1, until)


def a_push_that_landed_unheard_gives_the_lock_back(r):
    if WINDOWS:
        return "skipped on Windows (the hook cannot SIGKILL the remote's receive-pack)"
    f = board(r, "unheard", count=1)
    hook = f.remote / "hooks" / "post-receive"
    hook.write_text('#!/bin/sh\n[ ! -f "$GIT_DIR/arm" ] || { rm -f "$GIT_DIR/arm"; kill -9 "$PPID"; }\nexit 0\n', encoding="utf-8")
    hook.chmod(0o755)
    (f.remote / "arm").write_text("", encoding="utf-8")
    out = merge(f)
    expect(out.returncode == 3 and "MERGE_HUMAN HACK-001 | Queue/base push failed: the connection to the forge failed" in out.stdout, "refused, today's words: " + both(out))
    expect(subjects(f)[:1] == ["uak: merge HACK-001 enqueue_lock (agent-1)"], "the push had landed: %s" % subjects(f))
    expect(not at(f, "claims", LOCK), "the lock is given back: " + at(f, "claims", LOCK))
    expect(value(at(f, "claims", "queue/HACK-001.md"), "State") == "WAITING", "the entry waits")
    out = merge(f)
    expect(out.returncode == 0 and "INTEGRATED" in out.stdout, "the next merge lands: " + both(out))
    return "given back"


def merges_started_together_have_one_holder(r):
    if WINDOWS:
        return "skipped on Windows (four merges at once take minutes)"
    f = board(r, "race", count=4, shipped=4, project=[("Merge-Wait-Seconds: 600", "Merge-Wait-Seconds: 600\nMerge-Train-Max: 1")])
    first, base = tip(f), tip(f, "main")
    tasks = ["HACK-%03d" % (k + 1) for k in range(4)]
    joined = 0
    for n in range(1, ROUNDS + 1):
        r.g(f.remote, "update-ref", "refs/heads/claims", first)
        r.g(f.remote, "update-ref", "refs/heads/main", base)
        f.mark = first
        procs = [start(f, k, 1000100 + k) for k in range(4)]
        end = time.monotonic() + 240
        ended = [finish(p, end - time.monotonic()) for p in procs]
        for task, (code, text) in zip(tasks, ended):
            expect(code == 0 and "OK merge %s | INTEGRATED" % task in text, "round %d, %s is served: %s %s" % (n, task, code, text[-1500:]))
        holder, order, queued = "", [], {}
        for c in commits(f):
            lock = at(f, c, LOCK)
            now, seen = value(lock, "Token"), value(lock, "Task")
            expect(not (holder and now and now != holder), "round %d: %s took the lock of %s" % (n, now, holder))
            if now and now != holder:
                order.append(seen)
            holder = now
            for t in tasks:
                q = at(f, c, "queue/%s.md" % t)
                if value(q, "Queued"):  # before its merge starts, the entry `done` wrote (PENDING) is there
                    queued.setdefault(t, value(q, "Queued"))
                    expect(value(q, "Queued") == queued[t], "round %d: %s keeps its place: %s, then %s" % (n, t, queued[t], q))
                    expect((value(q, "State") == "MERGING") == (seen == t), "round %d: MERGING is the holder's state, only: %s" % (n, q))
        expect(not holder, "round %d: no lock is left" % n)
        expect(sorted(order) == tasks, "round %d: each held the lock once: %s" % (n, order))
        expect(queued == {t: str(1000100 + k) for k, t in enumerate(tasks)}, "round %d: the order of the queue: %s" % (n, queued))
        joined += sum(1 for s in subjects(f) if " enqueue_lock " in s)
    expect(joined >= ROUNDS, "the first of each round took both: %d of %d" % (joined, ROUNDS))
    return "%d rounds of 4, %d one-commit takes" % (ROUNDS, joined)


def merges_started_together_with_trains_have_one_holder(r):
    if WINDOWS:
        return "skipped on Windows (four merges at once take minutes)"
    f = board(r, "trains", count=4, shipped=4)
    tasks = ["HACK-%03d" % (k + 1) for k in range(4)]
    procs = [start(f, k, 1000100 + k) for k in range(4)]
    end = time.monotonic() + 240
    ended = [finish(p, end - time.monotonic()) for p in procs]
    said = "\n".join("%s: %s %s" % (t, code, text[-900:]) for t, (code, text) in zip(tasks, ended))
    expect(all(code == 0 for code, _ in ended), "every merge ends well: " + said)
    holder = ""
    for c in commits(f):
        now = value(at(f, c, LOCK), "Token")
        expect(not (holder and now and now != holder), "%s took the lock of %s\n%s" % (now, holder, said))
        holder = now
    expect(not holder, "no lock is left: " + holder)
    for t in tasks:
        expect(value(at(f, "claims", "tasks/%s.md" % t), "State") == "INTEGRATED", "%s landed: %s" % (t, said))
    made = subjects(f)
    expect(any(" enqueue_lock " in s for s in made), "the first took both: %s" % made)
    return "%d claims commits: %s" % (len(made), made)


TESTS = [an_empty_queue_takes_the_lock_with_the_entry, a_clock_that_moves_still_makes_two_pushes, a_busy_queue_enqueues_as_before, an_own_old_lock_is_taken_back,
         a_bad_wait_leaves_no_lock, a_killed_merge_frees_the_queue_at_its_lease,
         a_push_that_landed_unheard_gives_the_lock_back, merges_started_together_have_one_holder,
         merges_started_together_with_trains_have_one_holder]
# The scenes run three at a time: each has a board (remote, clones, claims) of its own and its clock is UAK_NOW or a stub.
# These two race four merges against each other: they run after the others, with nothing beside them.
ALONE = (merges_started_together_have_one_holder, merges_started_together_with_trains_have_one_holder)


def main():
    global ROUNDS
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    parser.add_argument("--rounds", type=int, default=ROUNDS)
    parser.add_argument("--jobs", type=int, default=1 if WINDOWS else 3, help="independent scenes at once")
    args = parser.parse_args()
    ROUNDS = args.rounds
    failed = 0
    tests = [t for t in TESTS if not args.case or t.__name__ in args.case]
    with tempfile.TemporaryDirectory(prefix="uak-one-commit-") as tmp:
        r = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))

        def one(test):
            t0 = time.monotonic()
            try:
                return True, "PASS %s (%s, %.1fs)" % (test.__name__, test(r), time.monotonic() - t0)
            except Exception as exc:  # noqa: BLE001
                return False, "FAIL %s: %s" % (test.__name__, str(exc)[:3000])

        with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, args.jobs)) as pool:
            lines = list(pool.map(one, [t for t in tests if t not in ALONE]))
        for ok, line in lines + [one(t) for t in tests if t in ALONE]:
            failed += not ok
            print(line, flush=True)
    print("MERGE_ONE_COMMIT_LESS_RESULT %s passed=%d failed=%d" % ("FAIL" if failed else "PASS", len(tests) - failed, failed))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
