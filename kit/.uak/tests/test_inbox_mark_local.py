#!/usr/bin/env python3
"""UAK-442: `uak inbox` keeps its read mark on the machine and publishes it with the identity's next write.

What was seen (2026-12-16): every `uak inbox --ack` that read a new message was one commit and one push to claims,
70 of the 1,309 commits of the largest project, each moving the ref that claims, hand-ins and verdicts must win.
Now the mark lives in `<common git dir>/uak-inbox-read/AGENT`; `uak inbox` writes nothing to claims; the next command
of that identity that commits to claims carries the mark in its own commit; a mark never moves backwards.
Real Git, a local bare remote; a `git` in front of PATH logs every call (fetch, commit and push are counted)."""
import argparse
import os
import tempfile
import time
from pathlib import Path

from test_hack import Runner, expect, resolve_binary

# The shim directory goes first in PATH as an MSYS path (test_read_cache: `C:/dir:$PATH` is split at the drive colon).
# What Windows runs (2026-12-22: the 12 cases took 293 to 420 s there, runs 51007729158 and 50997370106, more than the
# 300 s a failed file may be run again in; every `uak` call starts some 50 to 150 processes and Git Bash starts each
# one slowly). Windows keeps the cases whose answer could differ there: the mark file itself (its place in the common
# git dir of a project whose path has a space, written beside and moved into place, nothing left beside it, a file
# where its folder should be), a mark that Python wrote with CRLF line ends, the damaged files, and ONE carry in a
# write with the removal of the local file after it. Linux and macOS run every case, whole. Each case below is left
# out on Windows for the reason beside it; `--as-windows` runs the Windows set on any system.
WINDOWS = os.name == "nt"
NOT_ON_WINDOWS = {
    "an_older_mark_never_overwrites":
        "which mark wins is one comparison of two integers read from two text files, in the same Bash code on every "
        "system; removing the local file after a write is run on Windows by the_next_write_carries_the_mark",
    "a_thread_taken_after_the_read_is_still_shown":
        "the per-task thread mark is chosen by comparing integers of `Thread: ID N` lines with the claim's "
        "Thread-Read: text and arithmetic only, no path, no file mode, no process; the lines themselves are read on "
        "Windows (with CRLF) by this_machine_reads_its_own_mark",
    "a_thread_mark_follows_only_the_owner":
        "whose Thread-Read moves is a comparison of the claim's Owner field with the identity: text only",
    "a_new_identity_keeps_its_window_closed_after_a_local_ack":
        "the 6-hour window is arithmetic on UAK_NOW and the mark's numbers: no clock, path or file system of the "
        "machine takes part",
    "offline_inbox_answers_from_the_clone":
        "it costs three unreachable fetches, each with 2 + 4 s of fresh_state's retry sleeps (lib/tx.sh, "
        "`sleep $((net_try * 2))`: the kit has no knob for them), 37 s on Windows; what it decides on is the exit "
        "status of `git fetch` and a ref the clone already holds, neither of which is the system's",
    "a_sandboxed_temp_dir_still_reads_and_leaves_nothing":
        "the sandbox it stands for (Codex on macOS: no git in the system temp dir) does not exist on Windows, and "
        "its second half is the offline read again (the same retry sleeps)",
}

LAUNCH = 'd=$(cygpath -u "$1" 2>/dev/null) || d=$1; PATH="$d:$PATH"; export PATH; shift; exec bash .uak/bin/uak "$@"'


def shim(r):
    """A git in front of PATH that logs the first of fetch/commit/push among its arguments (else `other`)."""
    d = r.scratch / "inbox-mark-shim"
    if not d.exists():
        d.mkdir()
        real = r.run([r.bash, "-c", "type -P git"], cwd=r.scratch).stdout.strip()
        # UAK_GIT_DENY_INIT: `git init` outside <git dir>/uak-tmp fails as in a sandbox that forbids git in the temp dir.
        script = ('#!/usr/bin/env bash\nw=other\n'
                  'if [ -n "${UAK_GIT_DENY_INIT:-}" ]; then for a in "$@"; do [ "$a" != init ] || case "$2" in */uak-tmp/*) ;; '
                  '*) echo "fatal: cannot mkdir $2/.git: Operation not permitted" >&2; exit 128;; esac; done; fi\n'
                  'for a in "$@"; do case "$a" in fetch|commit|push) w=$a; break;; esac; done\n'
                  '[ -z "${UAK_GIT_LOG:-}" ] || echo "$w" >> "$UAK_GIT_LOG"\n'
                  'exec "%s" "$@"\n' % real)
        (d / "git").write_text(script, encoding="utf-8", newline="\n")
        (d / "git").chmod(0o755)
    return d


class Box:
    """Two machines (two clones), agent-1 on HACK-001; agent-2 writes to it. `uak()` runs one command and counts git."""

    def __init__(self, r, name, messages=2):
        self.r = r
        self.f = r.fixture(name, count=2)
        self.log = r.scratch / (name + "-git.log")
        self.clock = 1000000
        self.f.claim(0, "HACK-001")
        for i in range(messages):
            self.say("note %d for the owner at src/one.txt" % (i + 1))
        self.git = {}

    def tick(self):
        self.clock += 10
        return self.clock

    def say(self, text, to="HACK-001"):
        self.f.hack(1, "msg", to, "--kind", "request", text, now=self.tick())

    def uak(self, *args, machine=0, agent="agent-1", allowed=(0,), cwd=None, env=None):
        self.log.write_text("", encoding="utf-8")
        e = {"UAK_AGENT": agent, "UAK_NOW": str(self.tick()), "UAK_REMOTE": "origin", "UAK_HUMAN": "",
             "UAK_GIT_LOG": self.log.as_posix()}
        e.update(env or {})
        where = cwd or (self.f.worktrees[0] if machine == 0 else self.f.clones[machine])
        out = self.r.run([self.r.bash, "-c", LAUNCH, "_", shim(self.r).as_posix(), *args], cwd=where, env=e, allowed=allowed)
        calls = self.log.read_text(encoding="utf-8").split()
        self.git = {k: calls.count(k) for k in ("fetch", "commit", "push")}
        self.git["all"] = len(calls)
        return out

    def tip(self):
        return self.r.g(self.f.remote, "rev-parse", "refs/heads/claims").stdout.strip()

    def subjects(self):
        return self.r.g(self.f.remote, "log", "--format=%s", "refs/heads/claims").stdout.splitlines()

    def on_claims(self, path):
        return self.f.show(path) if path in self.f.files(path.rsplit("/", 1)[0]) else ""

    def mark(self, machine=0, agent="agent-1"):
        c = self.f.clones[machine]
        common = Path(self.r.g(c, "rev-parse", "--git-common-dir").stdout.strip())
        return (common if common.is_absolute() else c / common) / "uak-inbox-read" / agent

    def mark_text(self, machine=0):
        p = self.mark(machine)
        return p.read_text(encoding="utf-8") if p.is_file() else ""


def unread(out):
    return [l.split(" ", 1)[0] for l in out.stdout.splitlines() if l.startswith("#")]


def inbox_makes_no_claims_commit(r):
    b = Box(r, "mark no commit")   # a project path with a space: the mark's folder is under it
    before, n_before = b.tip(), len(b.subjects())
    first = b.uak("inbox", "--ack")
    expect("INBOX_ACK up to #2" in first.stdout and unread(first) == ["#1", "#2"], "the first call shows and acks both: " + first.stdout)
    git_first = dict(b.git)
    expect(b.git["commit"] == 0 and b.git["push"] == 0, "inbox --ack starts no commit and no push: %r" % b.git)
    expect(b.git["fetch"] <= 1, "inbox --ack fetches at most once (main: twice): %r" % b.git)
    b.say("a third note at src/one.txt")
    moved = b.tip()
    expect(moved != before, "the sender's message is a claims commit")
    second = b.uak("inbox")
    expect(unread(second) == ["#3"], "the second call shows only the new message: " + second.stdout)
    expect(b.git["commit"] == 0 and b.git["push"] == 0, "inbox starts no commit and no push: %r" % b.git)
    third = b.uak("inbox", "--ack")
    expect("INBOX_ACK up to #3" in third.stdout, third.stdout)
    expect(b.git["commit"] == 0 and b.git["push"] == 0, "the third call starts no commit and no push: %r" % b.git)
    expect(b.tip() == moved, "three inbox calls leave the claims tip where the sender left it")
    expect(len(b.subjects()) == n_before + 1, "one commit since (the sender's): " + " / ".join(b.subjects()[:4]))
    expect(not [s for s in b.subjects() if s.startswith("uak: inbox")], "no `uak: inbox` commit: " + " / ".join(b.subjects()[:6]))
    expect(b.on_claims("inbox/read/agent-1.md") == "", "claims holds no read mark of agent-1 yet")
    expect("Thread-Read: 0" in b.f.show("claims/HACK-001.md"), "the claim's Thread-Read is not written either: " + b.f.show("claims/HACK-001.md"))
    # Where the mark lives: the common git dir, never the work tree.
    expect(b.mark().is_file(), "the mark is a file in the common git dir: %s" % b.mark())
    expect("Last: 3" in b.mark_text().splitlines(), "it holds the newest number: " + b.mark_text())
    expect(" " in str(b.mark()), "the project's path has a space: %s" % b.mark())
    beside = sorted(p.name for p in b.mark().parent.iterdir())
    expect(beside == ["agent-1"], "written beside and moved into place, three times: nothing else is left there: %r" % beside)
    for tree in (b.f.worktrees[0], b.f.clones[0]):
        expect(r.g(tree, "status", "--porcelain").stdout.strip() == "", "the work tree is clean: " + str(tree))
    # A fourth call with nothing new writes nothing at all.
    stamp = b.mark_text()
    quiet = b.uak("inbox", "--ack")
    expect("no new messages" in quiet.stdout and b.mark_text() == stamp and b.tip() == moved, quiet.stdout)
    return "0 commits, 0 pushes, %d fetch, %d git calls for inbox --ack" % (git_first["fetch"], git_first["all"])


def this_machine_reads_its_own_mark(r):
    b = Box(r, "mark-reads-own")
    b.uak("inbox", "--ack")
    again = b.uak("inbox")
    expect("no new messages" in again.stdout, "acked messages (a task thread, Thread-Read 0 on claims) are not shown again: " + again.stdout)
    peek = b.uak("inbox", "--peek")
    expect(peek.stdout.strip() == "", "--peek counts nothing unread: " + peek.stdout)
    main = b.uak("inbox", cwd=b.f.clones[0])
    expect("no new messages" in main.stdout, "the main checkout of the same clone reads the same mark: " + main.stdout)
    b.say("after the ack at src/one.txt", to="agent-1")   # by name: no thread shows it once a mark is past it
    new = b.uak("inbox")
    expect(unread(new) == ["#3"], "a message that arrives after the read is shown, alone: " + new.stdout)
    # Another machine of the same identity has not seen the mark (nothing was published): it shows them, loses none.
    other = b.uak("inbox", machine=1)
    expect(unread(other) == ["#1", "#2", "#3"], "another machine still shows all three: " + other.stdout)
    # The same name is another identity's file: agent-2's inbox on this machine is its own.
    # (sent from the other machine: a write of agent-1 on this one would publish its mark, the next test's subject)
    r.run([r.bash, ".uak/bin/uak", "msg", "agent-2", "--kind", "info", "for agent-2 at src/two.txt"], cwd=b.f.clones[1],
          env={"UAK_AGENT": "agent-1", "UAK_HUMAN": "", "UAK_NOW": str(b.tick()), "UAK_REMOTE": "origin"})
    expect(b.on_claims("inbox/read/agent-1.md") == "", "nothing published yet: " + b.on_claims("inbox/read/agent-1.md"))
    two = b.uak("inbox", agent="agent-2", cwd=b.f.clones[0])
    expect("for agent-2" in two.stdout, "agent-1's mark does not hide agent-2's mail: " + two.stdout)
    # A damaged, empty or impossible file hides nothing: the messages come back, and the next ack repairs it.
    good = b.mark_text()
    expect(good, "the mark exists: %s" % b.mark())
    for label, text in (("empty", ""), ("garbage", "\x00\x01 not a mark\nLast: twelve\n"),
                        ("beyond the log", "Agent: agent-1\nLast: 999\nUpdated: 1000030\n"),
                        ("huge", "Agent: agent-1\nLast: 99999999999999999999999999\nUpdated: 1\n"),
                        ("another name", good.replace("Agent: agent-1", "Agent: agent-9")),
                        ("a thread beyond the log", "Agent: agent-1\nLast: 2\nUpdated: 1000030\nThread: HACK-001 999\n")):
        b.mark().write_bytes(text.encode("utf-8"))
        shown = b.uak("inbox")
        expect(unread(shown) == ["#1", "#2", "#3"], "a %s mark file hides no message: %s%s" % (label, shown.stdout, shown.stderr))
    b.uak("inbox", "--ack")
    expect("Last: 3" in b.mark_text().splitlines() and "999" not in b.mark_text(), "the ack rewrites the file: " + b.mark_text())
    # Lines this kit does not know (a newer kit's) are skipped; the lines it knows still count.
    b.mark().write_text("Format: 9\nAgent: agent-1\nSomething: new\nLast: 3\nUpdated: 1000030\nThread: HACK-001 3\n", encoding="utf-8")
    newer = b.uak("inbox")
    expect("no new messages" in newer.stdout, "unknown lines are skipped: " + newer.stdout)
    return "own mark read"


def the_next_write_carries_the_mark(r):
    b = Box(r, "mark-carried")
    b.uak("inbox", "--ack")
    b.uak("inbox")
    b.uak("inbox", "--ack")
    before, n_before = b.tip(), len(b.subjects())
    if not WINDOWS:   # two writes that fail before anything is published: the mark is not touched (no file operation)
        # A refused write publishes nothing and keeps the mark.
        refused = b.uak("heartbeat", "HACK-002", allowed=None)
        expect(refused.returncode != 0 and b.tip() == before, "a refused write: " + refused.stdout + refused.stderr)
        expect("Last: 2" in b.mark_text().splitlines(), "the mark survives a refused write: " + b.mark_text())
        # A write whose push the remote refuses had the mark in its commit: the mark stays on the machine.
        hook = b.f.remote / "hooks" / "pre-receive"
        hook.parent.mkdir(exist_ok=True)
        hook.write_text("#!/bin/sh\necho 'pre-receive hook declined (fixture)' >&2\nexit 1\n", encoding="utf-8", newline="\n")
        hook.chmod(0o755)
        declined = b.uak("heartbeat", "HACK-001", allowed=None)
        hook.unlink()
        expect(declined.returncode == 1 and "push failed" in declined.stderr and b.tip() == before, "a push the remote refuses: " + declined.stdout + declined.stderr)
        expect("Last: 2" in b.mark_text().splitlines(), "the mark survives a refused push: " + b.mark_text())
        expect("no new messages" in b.uak("inbox").stdout, "and is still read")
    beat = b.uak("heartbeat", "HACK-001")
    expect("OK heartbeat HACK-001" in beat.stdout, beat.stdout + beat.stderr)
    expect(b.git["commit"] == 1 and b.git["push"] == 1, "the write that carries the mark is one commit and one push: %r" % b.git)
    subjects = b.subjects()
    expect(len(subjects) == n_before + 1 and subjects[0] == "uak: heartbeat HACK-001 (agent-1)", "one commit, the heartbeat's: " + " / ".join(subjects[:3]))
    changed = r.g(b.f.remote, "diff", "--name-only", before, b.tip()).stdout.split()
    expect("inbox/read/agent-1.md" in changed, "the heartbeat's commit carries the mark: %r" % changed)
    mark = b.f.show("inbox/read/agent-1.md")
    expect(mark.splitlines()[:2] == ["Agent: agent-1", "Last: 2"], "the mark on claims: " + mark)
    expect("Thread-Read: 2" in b.f.show("claims/HACK-001.md"), "the claim's Thread-Read came with it: " + b.f.show("claims/HACK-001.md"))
    # Another machine's clone reads it after that.
    other = b.uak("inbox", machine=1)
    expect("no new messages" in other.stdout, "another machine reads the published mark: " + other.stdout)
    # The next write has nothing to carry: it leaves the mark alone and the local file goes.
    tip1 = b.tip()
    b.uak("heartbeat", "HACK-001")
    changed = r.g(b.f.remote, "diff", "--name-only", tip1, b.tip()).stdout.split()
    expect(b.tip() != tip1 and "inbox/read/agent-1.md" not in changed, "a write with nothing newer does not touch the mark: %r" % changed)
    expect(b.git["commit"] == 1 and b.git["push"] == 1, "still one commit and one push: %r" % b.git)
    expect(not b.mark().exists(), "a mark that claims already holds is removed from the machine: " + b.mark_text())
    expect("no new messages" in b.uak("inbox").stdout, "and the machine reads claims' mark")
    if WINDOWS:   # what follows is which commands are carriers (a table of the engine): the carry itself ran above
        return "one carry by heartbeat, the local file removed after it (Windows set)"
    # A command that commits nothing (a heartbeat with nothing to renew) is no carrier: no commit made for the mark.
    b.f.hack(0, "release", "HACK-001", now=b.tick())
    b.say("one more for agent-1 at src/one.txt", to="agent-1")
    b.uak("inbox", "--ack")
    tip2 = b.tip()
    expect("Last: 2" in b.f.show("inbox/read/agent-1.md").splitlines(), "claims still holds 2: " + b.f.show("inbox/read/agent-1.md"))
    idle = b.uak("heartbeat", "HACK-001", allowed=None)
    expect(b.tip() == tip2 and b.git["commit"] == 0 and b.git["push"] == 0,
           "a command that writes nothing does not commit for the mark: %r %s%s" % (b.git, idle.stdout, idle.stderr))
    expect("Last: 3" in b.mark_text().splitlines(), "and the mark waits: " + b.mark_text())
    expect("Last: 2" in b.f.show("inbox/read/agent-1.md").splitlines(), "claims still holds 2: " + b.f.show("inbox/read/agent-1.md"))
    b.uak("msg", "agent-2", "--kind", "info", "thanks, read at src/one.txt")
    expect("Last: 3" in b.f.show("inbox/read/agent-1.md").splitlines(), "any write of the identity carries it (msg): " + b.f.show("inbox/read/agent-1.md"))
    expect(b.git["commit"] == 1 and b.git["push"] == 1, "in its one commit: %r" % b.git)
    return "carried by heartbeat and msg"


def an_older_mark_never_overwrites(r):
    b = Box(r, "mark-older")
    b.uak("inbox", "--ack")                      # this machine: mark 2, not published
    b.say("a third at src/one.txt")
    b.uak("inbox", "--ack", machine=1)           # the same identity on another machine: mark 3
    b.uak("heartbeat", "HACK-001", machine=1)    # ... published
    expect("Last: 3" in b.f.show("inbox/read/agent-1.md").splitlines(), "the other machine published 3: " + b.f.show("inbox/read/agent-1.md"))
    expect("Thread-Read: 3" in b.f.show("claims/HACK-001.md"), b.f.show("claims/HACK-001.md"))
    expect("Last: 2" in b.mark_text().splitlines(), "this machine still holds the older mark: " + b.mark_text())
    here = b.uak("inbox")
    expect("no new messages" in here.stdout, "the newer mark on claims wins on read: " + here.stdout)
    tip = b.tip()
    b.uak("heartbeat", "HACK-001")
    changed = r.g(b.f.remote, "diff", "--name-only", tip, b.tip()).stdout.split()
    expect(b.tip() != tip and "inbox/read/agent-1.md" not in changed, "the older mark is not written: %r" % changed)
    expect("Last: 3" in b.f.show("inbox/read/agent-1.md").splitlines(), "claims keeps 3: " + b.f.show("inbox/read/agent-1.md"))
    expect("Thread-Read: 3" in b.f.show("claims/HACK-001.md"), "Thread-Read keeps 3: " + b.f.show("claims/HACK-001.md"))
    expect(not b.mark().exists(), "the stale local mark is removed: " + b.mark_text())
    # An impossible mark (beyond the newest message) is never published, and it is removed before it can come true.
    b.mark().parent.mkdir(exist_ok=True)
    b.mark().write_text("Agent: agent-1\nLast: 999\nUpdated: 1000030\n", encoding="utf-8")
    b.uak("heartbeat", "HACK-001")
    expect("Last: 3" in b.f.show("inbox/read/agent-1.md").splitlines(), "a mark beyond the log is not published: " + b.f.show("inbox/read/agent-1.md"))
    expect(not b.mark().exists(), "and it is removed")
    return "claims keeps the newer mark"


def a_thread_taken_after_the_read_is_still_shown(r):
    """The mark of a claim's thread is kept per task: a task handed to the identity after its read shows its thread."""
    b = Box(r, "mark-thread", messages=0)
    b.f.claim(1, "HACK-002")
    b.f.hack(1, "msg", "HACK-002", "--kind", "request", "for whoever holds HACK-002 at src/two.txt", now=b.tick())   # 1
    b.say("for the owner of HACK-001 at src/one.txt")                                                                  # 2
    first = b.uak("inbox", "--ack")
    expect(unread(first) == ["#2"], first.stdout)
    b.r.run([b.r.bash, ".uak/bin/uak", "handover", "HACK-002", "--to", "agent-1"], cwd=b.f.worktrees[1],
            env={"UAK_AGENT": "", "UAK_HUMAN": "boss", "UAK_NOW": str(b.tick()), "UAK_REMOTE": "origin", "UAK_MULTI_CLAIM": "1"})
    box = b.uak("inbox")
    expect("#1" in unread(box), "the thread of a task taken after the read is shown (older than the mark): " + box.stdout)
    b.uak("inbox", "--ack")
    expect("no new messages" in b.uak("inbox").stdout, "acked once")
    b.uak("heartbeat", "HACK-001", env={"UAK_MULTI_CLAIM": "1"})
    # The second ack showed #1 and #3 (the handover's own message): both claims and the mark stand at 3, as on main.
    expect("Thread-Read: 3" in b.f.show("claims/HACK-001.md"), b.f.show("claims/HACK-001.md"))
    expect("Thread-Read: 3" in b.f.show("claims/HACK-002.md"), "the claim taken later gets its thread mark too: " + b.f.show("claims/HACK-002.md"))
    expect("Last: 3" in b.f.show("inbox/read/agent-1.md").splitlines(), b.f.show("inbox/read/agent-1.md"))
    return "per task"


def a_thread_mark_follows_only_the_owner(r):
    """A claim that passed to another identity before the write keeps its Thread-Read: the new owner reads its thread."""
    b = Box(r, "mark-owner")
    b.uak("inbox", "--ack")
    expect("Thread: HACK-001 2" in b.mark_text().splitlines(), "the thread mark is kept with the claim's ID: " + b.mark_text())
    b.r.run([b.r.bash, ".uak/bin/uak", "handover", "HACK-001", "--to", "agent-2"], cwd=b.f.worktrees[1],
            env={"UAK_AGENT": "", "UAK_HUMAN": "boss", "UAK_NOW": str(b.tick()), "UAK_REMOTE": "origin"})
    b.uak("msg", "agent-2", "--kind", "info", "it is yours now, see src/one.txt")
    expect("Last: 2" in b.f.show("inbox/read/agent-1.md").splitlines(), "the mark is published: " + b.f.show("inbox/read/agent-1.md"))
    claim = b.f.show("claims/HACK-001.md")
    expect("Owner: agent-2" in claim and "Thread-Read: 0" in claim, "the new owner's Thread-Read is not agent-1's to move: " + claim)
    return "owner only"


def a_new_identity_keeps_its_window_closed_after_a_local_ack(r):
    """An identity with a pointer sees every broadcast after it, whatever its age (the 6-hour window is for an identity
    that never read): a pointer kept on the machine counts as one."""
    b = Box(r, "mark-window", messages=0)
    late = {"UAK_NOW": str(b.clock + 8 * 3600)}
    b.f.hack(0, "msg", "agent-2", "--kind", "request", "for agent-2 by name at src/two.txt", now=b.tick())     # 1
    first = b.uak("inbox", "--ack", machine=1, agent="agent-2", env=late)
    expect(unread(first) == ["#1"], first.stdout)
    expect(b.on_claims("inbox/read/agent-2.md") == "", "agent-2's mark is on its machine only")
    b.f.hack(0, "msg", "all", "--kind", "info", "a broadcast sent hours before it is read, src/one.txt", now=b.tick())   # 2
    box = b.uak("inbox", machine=1, agent="agent-2", env=late)
    expect(unread(box) == ["#2"], "a broadcast after the pointer is shown, 8 h old or not: " + box.stdout)
    return "window closed"


def a_mark_that_cannot_be_kept_goes_to_claims(r):
    """No place to keep the mark on this machine (a git dir it cannot write): the ack is published as before."""
    b = Box(r, "mark-fallback")
    b.mark().parent.write_text("not a folder\n", encoding="utf-8")   # uak-inbox-read is a file: no mark can be made in it
    out = b.uak("inbox", "--ack")
    expect("INBOX_ACK up to #2" in out.stdout, out.stdout + out.stderr)
    expect("Last: 2" in b.on_claims("inbox/read/agent-1.md").splitlines(), "the ack went to claims: " + b.on_claims("inbox/read/agent-1.md"))
    expect("no new messages" in b.uak("inbox").stdout, "and is read from there")
    return "published"


def offline_inbox_answers_from_the_clone(r):
    b = Box(r, "mark-offline")
    c = b.f.clones[0]
    r.g(c, "fetch", "-q", "origin")
    good = r.g(c, "config", "--get", "remote.origin.url").stdout.strip()
    r.g(c, "config", "remote.origin.url", (b.f.base / "gone.git").as_posix())
    try:
        out = b.uak("inbox", "--ack", allowed=None)
        expect(out.returncode == 0 and unread(out) == ["#1", "#2"], "offline, inbox answers from the clone: " + out.stdout + out.stderr)
        expect("unreachable" in out.stdout + out.stderr and "last fetch" in out.stdout + out.stderr, "and says so: " + out.stdout + out.stderr)
        expect(b.git["push"] == 0 and b.git["commit"] == 0, "no push, no commit: %r" % b.git)
        expect("Last: 2" in b.mark_text().splitlines(), "the mark is kept: " + b.mark_text())
        # An answered read is no error of the kit: the probe's failed fetch does not reach the black box.
        box = "".join(p.read_text(encoding="utf-8", errors="replace") for p in b.mark().parent.parent.glob("uak-blackbox*") if p.is_file())
        expect("unreachable" not in box, "the black box holds no error for an answered read: " + box[-400:])
    finally:
        r.g(c, "config", "remote.origin.url", good)
    b.uak("heartbeat", "HACK-001")
    expect("Last: 2" in b.f.show("inbox/read/agent-1.md").splitlines(), "back online, the next write carries it")
    # A clone that never fetched claims has nothing to answer from: the error of main, not an empty inbox.
    c2 = b.f.clones[1]
    r.g(c2, "update-ref", "-d", "refs/remotes/origin/claims", allowed=None)
    r.g(c2, "config", "remote.origin.url", (b.f.base / "gone.git").as_posix())
    try:
        none = b.uak("inbox", machine=1, agent="agent-2", allowed=None)
        expect(none.returncode == 1 and "Remote unreachable" in none.stderr and "no new messages" not in none.stdout,
               "nothing to answer from: %s %s%s" % (none.returncode, none.stdout, none.stderr))
    finally:
        r.g(c2, "config", "remote.origin.url", good)
    return "from the last fetch"


def a_sandboxed_temp_dir_still_reads_and_leaves_nothing(r):
    """Where git cannot work in the system temp dir (Codex on macOS), the engine moves to <git dir>/uak-tmp: the inbox
    read follows it, online and offline, and leaves no clone behind."""
    b = Box(r, "mark-sandbox")
    c = b.f.clones[0]
    tmp = b.f.base / "tmp-denied"
    tmp.mkdir()
    deny = {"UAK_GIT_DENY_INIT": "1", "TMPDIR": tmp.as_posix()}
    moved = lambda: [d for d in (c / ".git").rglob("uak-tmp") if d.is_dir()]   # the worktree's own git dir holds it
    left = lambda: sorted(p.name for d in moved() for p in d.glob("*")) + sorted(p.name for p in tmp.glob("hack.*"))
    out = b.uak("inbox", "--ack", env=deny, allowed=None)
    expect(out.returncode == 0 and unread(out) == ["#1", "#2"] and "INBOX_ACK up to #2" in out.stdout, out.stdout + out.stderr)
    expect(moved(), "the read moved to the git dir's temp folder: " + out.stderr[-300:])
    expect(left() == [], "no clone is left behind: %r" % left())
    r.g(c, "fetch", "-q", "origin")
    good = r.g(c, "config", "--get", "remote.origin.url").stdout.strip()
    r.g(c, "config", "remote.origin.url", (b.f.base / "gone.git").as_posix())
    try:
        off = b.uak("inbox", "--all", env=deny, allowed=None)
        expect(off.returncode == 0 and unread(off) == ["#1", "#2"] and "unreachable" in off.stderr, off.stdout + off.stderr)
        expect(left() == [], "offline, the failed probe's folder is removed: %r" % left())
    finally:
        r.g(c, "config", "remote.origin.url", good)
    return "follows the fallback"


def the_cli_row_says_when_the_mark_reaches_claims(r):
    cli = r.package / ".uak/docs/CLI.md"
    expect(cli.is_file(), "docs/CLI.md is in the package")
    rows = [l for l in cli.read_text(encoding="utf-8").splitlines() if l.startswith("| `inbox [--ack]")]
    expect(len(rows) == 1, "one prose row for inbox: %d" % len(rows))
    row = rows[0]
    expect("uak-inbox-read" in row and "next" in row and "no commit" in row, "the row says where the mark is and when it reaches claims: " + row)
    return "row"


def claims_diff():
    """scripts/claims_diff.py (the kit's source repository only), or None in an installed project."""
    script = Path(__file__).resolve().parents[3] / "scripts" / "claims_diff.py"
    if not script.is_file() or not (script.parents[1] / ".git").exists():
        return None
    import importlib.util
    spec = importlib.util.spec_from_file_location("claims_diff_442", str(script))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def synthetic(carry=True, extra=None):
    """Step lists shaped as the old and the new engine leave them around `inbox --ack` (label, exit, stdout, tree)."""
    mark = "Agent: agent-1\nLast: 1\nUpdated: 1000098\n"
    claim = "ID: HACK-001\nOwner: agent-1\nThread-Read: %s\n"
    state = "# STATE\nUpdated: %s\nCLAIMED: HACK-001\n"
    log = "- 1 | 1000090 | agent-2 | task:HACK-001 | request | - | a line\n"
    def tree(read, thread, updated, more=None):
        t = {"inbox/log.md": log, "claims/HACK-001.md": claim % thread, "STATE.md": state % updated}
        if read:
            t["inbox/read/agent-1.md"] = mark
        t.update(more or {})
        return t
    labels = ["msg request", "inbox", "inbox --ack", "log", "log BLOCKED", "status with a BLOCKED task", "checkpoint", "decision"]
    old = [(l, 0, "out", tree(i >= 2, 1 if i >= 2 else 0, 1000112 + i if i >= 2 else 1000098)) for i, l in enumerate(labels)]
    new = []
    for i, l in enumerate(labels):
        published = carry and i >= 6
        t = tree(published, 1 if published else 0, 1000098 if i <= 2 else 1000112 + i)
        if i > 2 and not published:
            t["STATE.md"] = old[i][3]["STATE.md"]   # other identities' writes snapshot the state on both engines
        t.update((extra or {}).get(l, {}))
        new.append((l, 0, "out", t))
    return old, new


def the_engine_comparison_allows_only_the_pending_mark(r):
    """scripts/claims_diff.py#inbox_mark_pending: the designed difference and nothing else, on exactly those steps."""
    diff = claims_diff()
    if diff is None:
        return "no kit source repository here: scripts/claims_diff.py is not in an installed project"
    expect(hasattr(diff, "inbox_mark_pending"), "scripts/claims_diff.py has inbox_mark_pending")
    old, new = synthetic()
    expect(diff.compare(old, new), "without it the two engines differ on the ack steps")
    adjusted, problems = diff.inbox_mark_pending(old, new)
    expect(problems == [] and diff.compare(old, adjusted) == [], "the designed difference is accepted: %r %r" % (problems, diff.compare(old, adjusted)))
    # A carry that never happens is a problem.
    old, new = synthetic(carry=False)
    adjusted, problems = diff.inbox_mark_pending(old, new)
    expect(len(problems) == 1 and problems[0].startswith("checkpoint: ") and "inbox/read/agent-1.md" in problems[0],
           "a carry that never happens is reported: %r" % problems)
    expect([p for p in diff.compare(old, adjusted) if p.startswith("decision: ")], "and the steps after it still differ")
    # A scenario with no write after the ack compared nothing: a problem too.
    old, new = synthetic()
    adjusted, problems = diff.inbox_mark_pending(old[:6], new[:6])
    expect(len(problems) == 1 and "carry" in problems[0], "no write after the ack: %r" % problems)
    # An extra difference on one of the four steps still reaches compare: another file, another line of the claim, a
    # Thread-Read that is not the mark's number, a STATE.md that differs after the ack's own step.
    for label, more in (("log", {"tasks/HACK-002.md": "ID: HACK-002\n"}),
                        ("log BLOCKED", {"claims/HACK-001.md": "ID: HACK-001\nOwner: agent-9\nThread-Read: 0\n"}),
                        ("inbox --ack", {"claims/HACK-001.md": "ID: HACK-001\nOwner: agent-1\nThread-Read: 7\n"}),
                        ("status with a BLOCKED task", {"STATE.md": "# STATE\nUpdated: 5\nCLAIMED: HACK-001\n"}),
                        ("inbox --ack", {"STATE.md": "# STATE\nUpdated: 1000098\nCLAIMED: -\n"})):
        old, new = synthetic(extra={label: more})
        adjusted, problems = diff.inbox_mark_pending(old, new)
        found = diff.compare(old, adjusted)
        expect(problems == [] and len(found) == 1 and found[0].startswith(label + ": claims tree differs") and sorted(more)[0] in found[0],
               "an extra difference on %r reaches compare: %r %r" % (label, problems, found))
    # A difference outside those steps is not touched.
    old, new = synthetic(extra={"inbox": {"claims/HACK-001.md": "ID: HACK-001\nOwner: agent-1\nThread-Read: 1\n"}})
    adjusted, problems = diff.inbox_mark_pending(old, new)
    expect([p for p in diff.compare(old, adjusted) if p.startswith("inbox: ")], "a step before the ack is compared as it is")
    return "designed difference only"


TESTS = [inbox_makes_no_claims_commit, the_next_write_carries_the_mark, an_older_mark_never_overwrites,
         this_machine_reads_its_own_mark, a_thread_taken_after_the_read_is_still_shown,
         a_thread_mark_follows_only_the_owner, a_new_identity_keeps_its_window_closed_after_a_local_ack,
         a_mark_that_cannot_be_kept_goes_to_claims, offline_inbox_answers_from_the_clone,
         a_sandboxed_temp_dir_still_reads_and_leaves_nothing,
         the_cli_row_says_when_the_mark_reaches_claims, the_engine_comparison_allows_only_the_pending_mark]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    parser.add_argument("--as-windows", action="store_true", help="run the set of cases Windows runs, on any system")
    args = parser.parse_args()
    global WINDOWS
    WINDOWS = WINDOWS or args.as_windows
    with tempfile.TemporaryDirectory(prefix="uak-inbox-mark-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        results = []
        for test in [t for t in TESTS if not args.case or t.__name__ in args.case]:
            if WINDOWS and test.__name__ in NOT_ON_WINDOWS:
                results.append((test.__name__, None, "not run on Windows: " + NOT_ON_WINDOWS[test.__name__]))
                continue
            started = time.monotonic()
            try:
                note = test(runner)
                results.append((test.__name__, True, "%s, %.2fs" % (note, time.monotonic() - started)))
            except Exception as exc:  # noqa: BLE001
                results.append((test.__name__, False, str(exc)[:2500]))
    for name, ok, info in results:
        print(("SKIP " if ok is None else "PASS " if ok else "FAIL ") + name + " (" + info + ")")
    passed = sum(1 for _, ok, _ in results if ok)
    skipped = sum(1 for _, ok, _ in results if ok is None)
    failed = len(results) - passed - skipped
    print("INBOX_MARK_LOCAL_RESULT %s passed=%d failed=%d%s" % ("PASS" if not failed else "FAIL", passed, failed,
                                                               " skipped=%d" % skipped if skipped else ""))
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
