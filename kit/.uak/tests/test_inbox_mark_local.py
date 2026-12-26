#!/usr/bin/env python3
"""UAK-442: `uak inbox` keeps its read mark on the machine and publishes it with the identity's next write.

What was seen (2026-12-16): every `uak inbox --ack` that read a new message was one commit and one push to claims,
70 of the 1,309 commits of the largest project, each moving the ref that claims, hand-ins and verdicts must win.
Now the mark lives in `<common git dir>/uak-inbox-read/AGENT`; `uak inbox` writes nothing to claims; the next command
of that identity that commits to claims carries the mark in its own commit; a mark never moves backwards.
Amend of 2026-12-22 (after the first review): the mark on claims is also how others see an identity. With every ack
kept on the machine, an agent that only read its inbox for an hour looked offline and a sibling identity took its
live claim by handover; a first ack ever that stayed local left a second clone of the identity with no pointer, and it
hid a broadcast it had never shown. So `inbox --ack` writes the mark to claims (one commit, as before the task) when
claims holds none of the identity yet or the one there was written more than 20 minutes ago; otherwise it stays local.
Second amend of that day: also when claims says the identity is away (`uak away`), whatever the age of its mark there.
Third amend: `inbox --ack` with the remote out of reach acknowledges nothing and fails as on main (it shows the messages of
the last fetch): a mark stays on the machine only when claims was read in that same command.
Fourth amend: the mark on claims only goes forward, field by field (the higher Last, the later Updated of the two marks).
Fifth amend: a carry never brings an identity that said `away` back; an ack or a command that records presence does.
The rows that say "as on main" run the same story on the engine of origin/main (MAIN, from this repository's history)
and compare. The cases written before the amend start with a mark on claims a few seconds old (Box.prime).
Real Git, a local bare remote; a `git` in front of PATH logs every call (fetch, commit and push are counted)."""
import argparse
import collections
import concurrent.futures
import io
import os
import random
import subprocess
import tarfile
import tempfile
import threading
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
STORY_REASON = ("when an ack is written is arithmetic on UAK_NOW and the Updated line of the mark on claims, in the "
                "same Bash code on every system, and the story needs two clones, a stepped clock and (for the rows "
                "compared with main) a second engine: 20 to 40 `uak` calls, more than the file may add on Windows "
                "(the longest Windows shard is at 79 % of its 80 % limit)")
# origin/main before this task: the engine the amended rows are compared with.
MAIN = "2aed5f02a14359433e05eaa0742a8b19b1d345dc"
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
    "a_reading_agent_keeps_its_claim_as_on_main": STORY_REASON,
    "the_sender_is_told_what_main_tells": STORY_REASON,
    "an_ack_is_written_when_the_mark_on_claims_is_old": STORY_REASON,
    "an_ack_after_away_brings_the_agent_back_as_on_main": STORY_REASON,
    "a_handover_is_refused_39_minutes_after_a_local_ack": STORY_REASON,
    "an_ack_offline_is_no_ack_as_on_main": STORY_REASON,
    "an_ack_of_everything_publishes_a_newer_local_mark": STORY_REASON,
    "a_carried_mark_never_makes_the_owner_look_offline": STORY_REASON,
    "a_carry_never_undoes_away": STORY_REASON,
    "each_field_of_the_mark_only_goes_forward": STORY_REASON,
    "generated_stories_never_move_the_mark_backwards": STORY_REASON,
    "a_second_clone_shows_what_the_first_never_showed": STORY_REASON,
    "ten_acks_in_an_hour_are_three_commits": STORY_REASON,
    "two_clones_never_move_the_mark_backwards": STORY_REASON,
    "a_mark_file_out_of_bounds_is_no_mark":
        "the size is one `wc -c` and the length of a line one `read -n 201`, text and arithmetic in the same Bash code "
        "on every system; its 1 MB timing and its read-only folder have no Windows form; the bound a file system "
        "decides, a folder at the mark's path, is acked into on Windows by a_mark_that_cannot_be_kept_goes_to_claims",
    "offline_inbox_answers_from_the_clone":
        "it costs six unreachable reads of three fetches each, more than the file may add on Windows; what it decides on is the exit "
        "status of `git fetch` and a ref the clone already holds, neither of which is the system's",
    "a_sandboxed_temp_dir_still_reads_and_leaves_nothing":
        "the sandbox it stands for (Codex on macOS: no git in the system temp dir) does not exist on Windows, and "
        "its second half is the offline read again (the same retry sleeps)",
}

LAUNCH = 'd=$(cygpath -u "$1" 2>/dev/null) || d=$1; PATH="$d:$PATH"; export PATH; shift; exec bash .uak/bin/uak "$@"'


_ONCE = threading.RLock()   # what the scenes share is made by one of them at a time


def alone(fn):
    def held(*args):
        with _ONCE:
            return fn(*args)
    return held


@alone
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
        # UAK_NO_SLEEP: the 2 + 4 s fresh_state waits between its tries of an unreachable remote.
        (d / "sleep").write_text('#!/bin/sh\n[ -z "${UAK_NO_SLEEP:-}" ] || exit 0\nPATH=/usr/bin:/bin\nexec sleep "$@"\n', encoding="utf-8", newline="\n")
        (d / "sleep").chmod(0o755)
    return d


class Box:
    """Two machines (two clones), agent-1 on HACK-001; agent-2 writes to it. `uak()` runs one command and counts git."""

    def __init__(self, r, name, messages=2, prime=True, lease=None):
        self.r = r
        self.f = r.fixture(name, count=2)
        self.log = r.scratch / (name + "-git.log")
        self.clock = 1000000
        if lease is None:
            self.f.claim(0, "HACK-001")
        else:
            r.run([r.bash, ".uak/bin/uak", "claim", "HACK-001", "--branch", self.f.branches[0], "--worktree",
                   self.f.worktrees[0].as_posix(), "--next", "the next exact step"], cwd=self.f.worktrees[0],
                  env={"UAK_AGENT": "agent-1", "UAK_NOW": str(self.clock), "UAK_REMOTE": "origin", "UAK_HUMAN": "",
                       "UAK_LEASE_SECONDS": str(lease)})
        if prime:
            self.prime()
        for i in range(messages):
            self.say("note %d for the owner at src/one.txt" % (i + 1))
        self.git = {}

    def prime(self, agent="agent-1", last=0, updated=None):
        """A mark of the identity on claims, written now (as an ack a moment ago left it; Last 0 keeps the numbers of
        the cases written before the amend): the acks that follow within 20 minutes stay on the machine. `updated`:
        another Updated line, as text ("": none)."""
        self.primed = getattr(self, "primed", 0) + 1
        d = self.r.scratch / ("%s-prime-%d" % (self.f.base.name, self.primed))
        self.r.g(self.f.base, "clone", "-q", "--branch", "claims", self.f.remote, d)
        (d / "inbox" / "read").mkdir(parents=True, exist_ok=True)
        (d / "inbox" / "read" / (agent + ".md")).write_bytes(("Agent: %s\nLast: %d\n%s" % (agent, last, "" if updated == "" else "Updated: %s\n" % (self.clock if updated is None else updated))).encode())
        self.r.g(d, "add", "-A")
        self.r.g(d, "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid", "commit", "-q", "-m", "fixture: a mark on claims")
        self.r.g(d, "push", "-q", "origin", "HEAD:refs/heads/claims")

    def tick(self):
        self.clock += 10
        return self.clock

    def say(self, text, to="HACK-001", now=None):
        self.f.hack(1, "msg", to, "--kind", "request", text, now=now if now is not None else self.tick())

    def uak(self, *args, machine=0, agent="agent-1", allowed=(0,), cwd=None, env=None, now=None):
        self.log.write_text("", encoding="utf-8")
        e = {"UAK_AGENT": agent, "UAK_NOW": str(now if now is not None else self.tick()), "UAK_REMOTE": "origin", "UAK_HUMAN": "",
             "UAK_GIT_LOG": self.log.as_posix()}
        e.update(env or {})
        where = cwd or (self.f.worktrees[0] if machine == 0 else self.f.clones[machine])
        out = self.r.run([self.r.bash, "-c", LAUNCH, "_", shim(self.r).as_posix(), *args], cwd=where, env=e, allowed=allowed)
        calls = self.log.read_text(encoding="utf-8").split()
        self.git = {k: calls.count(k) for k in ("fetch", "commit", "push")}
        self.git["all"] = len(calls)
        return out

    def offline(self, *args, clone=0, **kw):
        """One command with the remote out of reach, after a fetch of claims into the clone (its last one)."""
        c = self.f.clones[clone]
        self.r.g(c, "fetch", "-q", "origin")
        good = self.r.g(c, "config", "--get", "remote.origin.url").stdout.strip()
        self.r.g(c, "config", "remote.origin.url", (self.f.base / "gone.git").as_posix())
        try:
            return self.uak(*args, allowed=None, env={"UAK_NO_SLEEP": "1"}, **kw)
        finally:
            self.r.g(c, "config", "remote.origin.url", good)

    def tip(self):
        return self.r.g(self.f.remote, "rev-parse", "refs/heads/claims").stdout.strip()

    def subjects(self):
        return self.r.g(self.f.remote, "log", "--format=%s", "refs/heads/claims").stdout.splitlines()

    def on_claims(self, path):
        return self.f.show(path) if path in self.f.files(path.rsplit("/", 1)[0]) else ""

    def last(self, agent="agent-1"):
        """The Last number of the identity's mark on claims (-1: no mark there)."""
        text = self.on_claims("inbox/read/%s.md" % agent)
        found = [l[6:] for l in text.splitlines() if l.startswith("Last: ")]
        return int(found[0]) if found else -1

    def updated(self, agent="agent-1"):
        """The Updated number of the identity's mark on claims (-1: none)."""
        found = [l[9:] for l in self.on_claims("inbox/read/%s.md" % agent).splitlines() if l.startswith("Updated: ")]
        return int(found[0]) if found else -1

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
    expect(b.last() == 0, "the mark on claims is the one that was there: " + b.on_claims("inbox/read/agent-1.md"))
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
    expect(b.last() == 0, "nothing published yet: " + b.on_claims("inbox/read/agent-1.md"))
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
    expect(b.git["commit"] == 0, "that ack stayed on the machine (the mark on claims is minutes old): %r" % b.git)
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


def one_note(out, why):
    """One line on stderr, the kit's own, that says why the mark file counts as none; no raw error of the shell."""
    raw = ("Permission denied", "Is a directory", "is a directory", "No such file", "line ", "syntax error")
    lines = [l for l in out.stderr.splitlines() if l.strip()]
    expect(len(lines) == 1 and lines[0].startswith("NOTE: ") and why in lines[0] and "counts as no mark" in lines[0],
           "one line on stderr that says the mark file %s: %r" % (why, out.stderr))
    expect(not [x for x in raw if x in out.stderr.replace("a line over", "")], "no raw error of the shell: " + out.stderr)


def a_mark_that_cannot_be_kept_goes_to_claims(r):
    """No place to keep the mark on this machine (a git dir it cannot write): the ack is published as before."""
    b = Box(r, "mark-fallback")
    b.mark().parent.write_text("not a folder\n", encoding="utf-8")   # uak-inbox-read is a file: no mark can be made in it
    out = b.uak("inbox", "--ack")
    expect("INBOX_ACK up to #2" in out.stdout, out.stdout + out.stderr)
    expect("Last: 2" in b.on_claims("inbox/read/agent-1.md").splitlines(), "the ack went to claims: " + b.on_claims("inbox/read/agent-1.md"))
    expect("no new messages" in b.uak("inbox").stdout, "and is read from there")
    # Amend point 3, the part a file system decides (so Windows runs it): a FOLDER where the mark file should be. It
    # counts as no mark, is said in one line, the ack goes to claims and nothing is put inside it (before: one
    # agent-1.PID file per ack).
    b.mark().parent.unlink()
    b.mark().mkdir(parents=True)
    b.say("a third at src/one.txt")
    acked = b.uak("inbox", "--ack")
    expect("INBOX_ACK up to #3" in acked.stdout and b.last() == 3, "with a folder at the mark's path the ack goes to claims: %s Last %d" % (acked.stdout, b.last()))
    one_note(acked, "is a folder")
    expect(b.mark().is_dir() and list(b.mark().iterdir()) == [] and sorted(x.name for x in b.mark().parent.iterdir()) == ["agent-1"],
           "no stray file in or beside it: %r" % [x.name for x in b.mark().parent.rglob("*")])
    return "published; a folder at the mark's path too"


def offline_inbox_answers_from_the_clone(r):
    b = Box(r, "mark-offline", prime=False)
    good = r.g(b.f.clones[0], "config", "--get", "remote.origin.url").stdout.strip()
    out = b.offline("inbox")
    expect(out.returncode == 0 and unread(out) == ["#1", "#2"], "offline, inbox answers from the clone: " + out.stdout + out.stderr)
    expect("unreachable" in out.stderr and "last fetch" in out.stderr, "and says so: " + out.stdout + out.stderr)
    # An answered read is no error of the kit: the probe's failed fetch does not reach the black box.
    box = "".join(p.read_text(encoding="utf-8", errors="replace") for p in b.mark().parent.parent.glob("uak-blackbox*") if p.is_file())
    expect("unreachable" not in box, "the black box holds no error for an answered read: " + box[-400:])
    # --ack acknowledges nothing there: it shows them, says they are not marked as read, and fails (1, main's code).
    def refused(what, *args, shown):
        tip, before = b.tip(), b.mark_text()
        out = b.offline("inbox", "--ack", *args)
        expect(out.returncode == 1 and unread(out) == shown, "%s: shown and refused: exit %d %s%s" % (what, out.returncode, out.stdout, out.stderr))
        expect("last fetch" in out.stderr and "Remote unreachable" in out.stderr and "NOT marked as read" in out.stderr and "INBOX_ACK" not in out.stdout,
               "%s: where they come from, and that they are not marked: %s%s" % (what, out.stdout, out.stderr))
        expect(b.git["push"] == 0 and b.git["commit"] == 0 and b.tip() == tip, "%s: no push, no commit: %r" % (what, b.git))
        expect(b.mark_text() == before, "%s: the mark on the machine does not move: %r, was %r" % (what, b.mark_text(), before))
    refused("a first ack", shown=["#1", "#2"])
    expect(not b.mark().parent.exists(), "no mark file and no folder for one")
    refused("with --peek", "--peek", shown=["#1", "#2"])
    refused("with --task", "--task", "HACK-001", shown=["#1", "#2"])
    b.uak("inbox", "--ack")
    expect(b.last() == 2 and b.git["commit"] == 1, "back online the same ack is the first, on claims: %r Last %d" % (b.git, b.last()))
    b.say("a third at src/one.txt")
    b.uak("inbox", "--ack")
    expect("Last: 3" in b.mark_text().splitlines(), "a mark on the machine: " + b.mark_text())
    b.say("a fourth at src/one.txt")
    refused("with a mark on the machine", shown=["#4"])
    expect(unread(b.uak("inbox")) == ["#4"], "and the message is still unread online")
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
    expect("more than 20 minutes ago" in row and "holds no mark of the identity yet" in row, "the row says when an ack is written to claims: " + row)
    expect("says the identity is away" in row and "`uak away`" in row, "the row says an ack after `uak away` is written: " + row)
    expect("at least 40 minutes after any `--ack`" in row and "up to 20 minutes older than the truth" in row,
           "the row gives the promise in minutes, for a handover and for the note of `msg`: " + row)
    expect("acknowledges nothing" in row and "not marked as read" in row and "stays on the machine. With the remote" not in row,
           "the row says what `--ack` does with the remote out of reach: " + row)
    expect("the choice of a reviewer" in row and "`online`" in row and "on a second machine that uses the same name" in row,
           "the row says what else can be 20 minutes behind, and which ack is not refused: " + row)
    expect("with nothing unread publishes nothing" in row and "count from the last `--ack` that read a message" in row and "never goes back" in row,
           "the row says which ack publishes nothing, what the 40 minutes count from and that the mark only goes forward: " + row)
    expect("more than 5 minutes ahead of the clock is replaced" in row and "never brings" in row,
           "the row says when a time on claims is replaced, and that a carried mark does not undo `away`: " + row)
    expect("never lost" not in row, "the row promises nothing the second clone of an identity that acked offline cannot keep: " + row)
    expect("64 KB" in row and "200 characters" in row and "a folder" in row, "the row names the bounds of the mark file: " + row)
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
    # Amend of 2026-12-22: the scenario's first ack is the identity's first ever, written at once by both engines; its
    # second ack ("inbox --ack again", seconds after the mark on claims) is the one that stays on the machine.
    old, new = synthetic_two()
    expect([p for p in diff.compare(old, new) if p.startswith("inbox --ack again: ")] and
           not [p for p in diff.compare(old, new) if p.startswith("inbox --ack: ")], "the engines differ from the second ack on, not on the first")
    adjusted, problems = diff.inbox_mark_pending(old, new)
    expect(problems == [] and diff.compare(old, adjusted) == [], "a written first ack and a local second one are accepted: %r %r" % (problems, diff.compare(old, adjusted)))
    # No ack of the scenario stayed on the machine: no difference is demanded of any step, and it is said that the
    # local path was not compared.
    old, new = synthetic_two(local=False)
    adjusted, problems = diff.inbox_mark_pending(old, new)
    expect(diff.compare(old, adjusted) == [] and len(problems) == 1 and "stayed on the machine" in problems[0],
           "a scenario where every ack is written compares equal and says the local path was not compared: %r" % problems)
    old, new = synthetic_two(carry=False)
    adjusted, problems = diff.inbox_mark_pending(old, new)
    expect(len(problems) == 1 and problems[0].startswith("checkpoint: "), "the second ack's mark never carried: %r" % problems)
    # The mark kept back is an OLDER one: a newer or equal number on the new engine, or a Thread-Read above the old
    # engine's, is no designed difference.
    for label, more in (("inbox --ack again", {"inbox/read/agent-1.md": "Agent: agent-1\nLast: 5\nUpdated: 1000098\n"}),
                        ("log", {"inbox/read/agent-1.md": "Agent: agent-9\nLast: 1\nUpdated: 1000098\n"}),
                        ("log BLOCKED", {"claims/HACK-001.md": "ID: HACK-001\nOwner: agent-1\nThread-Read: 3\n"}),
                        ("inbox --ack", {"claims/HACK-001.md": "ID: HACK-001\nOwner: agent-1\nThread-Read: 0\n"})):
        old, new = synthetic_two(extra={label: more})
        adjusted, problems = diff.inbox_mark_pending(old, new)
        found = diff.compare(old, adjusted)
        expect(len(found) == 1 and found[0].startswith(label + ": claims tree differs") and sorted(more)[0] in found[0],
               "an extra difference on %r reaches compare: %r %r" % (label, problems, found))
    # The real scenario has both acks, in that order, and a write of agent-1 after them.
    source = Path(diff.__file__).read_text(encoding="utf-8")
    order = [source.find('step("%s"' % l) for l in ("inbox --ack", "inbox --ack again", "checkpoint")]
    expect(-1 not in order and order == sorted(order), "the scenario acks twice before agent-1's next write: %r" % order)
    return "designed difference only"


def synthetic_two(local=True, carry=True, extra=None):
    """The scenario since the amend: a first ack both engines write, a second one the new engine keeps until `checkpoint`."""
    marks = ["Agent: agent-1\nLast: 1\nUpdated: 1000098\n", "Agent: agent-1\nLast: 2\nUpdated: 1000126\n"]
    labels = ["msg request", "inbox", "inbox --ack", "msg request again", "inbox --ack again", "log", "log BLOCKED",
              "status with a BLOCKED task", "checkpoint", "decision"]
    def tree(read, updated):
        t = {"inbox/log.md": "- 1 | 1000090 | agent-2 | task:HACK-001 | request | - | a line\n", "STATE.md": "# STATE\nUpdated: %s\nCLAIMED: HACK-001\n" % updated,
             "claims/HACK-001.md": "ID: HACK-001\nOwner: agent-1\nThread-Read: %d\n" % read}
        if read:
            t["inbox/read/agent-1.md"] = marks[read - 1]
        return t
    old = [(l, 0, "out", tree(0 if i < 2 else 1 if i < 4 else 2, 1000098 if i < 2 else 1000112 + i)) for i, l in enumerate(labels)]
    new = []
    for i, l in enumerate(labels):
        kept = local and i >= 4 and (i < 8 or not carry)
        t = tree(1 if kept else 0 if i < 2 else 1 if i < 4 else 2, 1000112 + (3 if kept and i == 4 else i) if i >= 2 else 1000098)
        t.update((extra or {}).get(l, {}))
        new.append((l, 0, "out", t))
    return old, new

ENGINES = {}


@alone
def main_engine(r):
    """A Runner on kit/ as origin/main had it before this task (MAIN), or None outside the kit's own repository (an
    installed project has no history of the kit: there the rows hold main's answer as written below, with no second run)."""
    if "main" in ENGINES:
        return ENGINES["main"]
    root = Path(__file__).resolve().parents[3]
    ENGINES["main"] = None
    if not (root / "scripts" / "claims_diff.py").is_file() or not (root / ".git").exists():
        return None
    def git(*args):
        return subprocess.run([r.git, *args], cwd=str(root), env=r.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if git("cat-file", "-e", MAIN + "^{commit}").returncode:
        fetched = git("fetch", "-q", "--depth", "1", "origin", MAIN)   # a shallow clone (CI's checkout) lacks it
        expect(fetched.returncode == 0, "main's engine (%s) is not in this clone and could not be fetched: %s"
               % (MAIN[:9], fetched.stderr.decode("utf-8", "replace")[-300:]))
    data = git("archive", "--format=tar", MAIN, "kit")
    expect(data.returncode == 0, "git archive of main's kit: " + data.stderr.decode("utf-8", "replace")[-300:])
    dest = r.scratch / "main-engine"
    dest.mkdir()
    with tarfile.open(fileobj=io.BytesIO(data.stdout)) as tar:
        for m in tar.getmembers():
            expect(not m.name.startswith(("/", "..")) and ".." not in Path(m.name).parts and (m.isfile() or m.isdir()),
                   "an unsafe member in the archive: " + m.name)
        tar.extractall(str(dest))
    expect(not (dest / "kit/.uak/bin/lib/messages.sh").read_text(encoding="utf-8").count("msg_mark_local"),
           "MAIN is main before this task: its messages.sh has no msg_mark_local")
    scratch = r.scratch / "main-scratch"
    scratch.mkdir()
    ENGINES["main"] = Runner(dest / "kit", scratch, r.bash, r.git)
    return ENGINES["main"]


def flat(b, out):
    """What a command said, with the fixture's own folder written as <BASE>."""
    text = (out.stdout + out.stderr).replace("\r\n", "\n")
    for form in (str(b.f.base), b.f.base.as_posix()):
        text = text.replace(form, "<BASE>")
    return "exit %d\n%s" % (out.returncode, text)


STORIES = {}


def reading_story(r, name):
    """The reviewer's reproduction, then the acks around the 20 minutes. agent-1 claims with a 2 h lease and does
    nothing else but read. Seconds after the claim: 3600 agent-2 asks; 3610 agent-1 acks (the first ack ever);
    3630 agent-2 writes to it again and asks for its claim; 3900 a third message; 3910 an ack 5 minutes after the
    mark on claims; 3930 agent-2 writes again; 4871 an ack 21 minutes after that mark; 4880 a heartbeat."""
    b = Box(r, name, messages=0, prime=False, lease=7200)
    t0, s = b.clock, {"box": b}
    def two(*args, at, allowed=(0,)):
        return b.uak(*args, agent="agent-2", cwd=b.f.worktrees[1], now=t0 + at, allowed=allowed)
    s["asked"] = flat(b, two("msg", "agent-1", "--kind", "request", "please add a line at src/one.txt", at=3600))        # 1
    s["ack_first"] = b.uak("inbox", "--ack", now=t0 + 3610).stdout
    s["git_first"], s["last_first"] = dict(b.git), b.last()
    s["note"] = flat(b, two("msg", "agent-1", "--kind", "request", "and one more at src/one.txt", at=3630))              # 2
    s["handover"] = flat(b, two("handover", "HACK-001", "--to", "agent-2", at=3630, allowed=None))
    s["owner"] = [l for l in b.f.show("claims/HACK-001.md").splitlines() if l.startswith("Owner: ")]
    expect(s["owner"] == ["Owner: agent-1"], "a sibling identity took the live claim of an agent that acked 20 s before (%s): %s" % (s["owner"], s["handover"]))
    two("msg", "agent-1", "--kind", "request", "a third at src/one.txt", at=3900)                                         # 3
    tip = b.tip()
    s["ack_5"] = b.uak("inbox", "--ack", now=t0 + 3910).stdout
    s["git_5"], s["last_5"], s["moved_5"], s["mark_5"] = dict(b.git), b.last(), b.tip() != tip, b.mark_text()
    s["note_5"] = flat(b, two("msg", "agent-1", "--kind", "request", "a fourth at src/one.txt", at=3930))                # 4
    s["ack_21"] = b.uak("inbox", "--ack", now=t0 + 4871).stdout
    s["git_21"], s["last_21"], s["mark_21"] = dict(b.git), b.last(), b.mark().exists()
    s["subjects_21"] = b.subjects()[:2]
    s["mark_on_claims_21"] = b.on_claims("inbox/read/agent-1.md")
    tip = b.tip()
    b.uak("heartbeat", "HACK-001", now=t0 + 4880)
    s["git_beat"] = dict(b.git)
    s["beat_changed"] = r.g(b.f.remote, "diff", "--name-only", tip, b.tip()).stdout.split()
    return s


def away_story(r, name):
    """The second review's reproduction, then the longest silence the promise covers. agent-1 claims with a 2 h lease;
    110 it acks (the first ever, on claims); 120 `uak away`; 130 agent-2 writes to it; 140 it acks; 160 agent-2 asks for
    its claim and writes to it; 170 it acks; 1320 agent-2 writes; 1330 it acks, 19 min 50 s after the mark on claims (the
    oldest that mark gets with an ack kept here); 3670, 39 minutes after that ack, agent-2 asks for the claim again and
    writes to it."""
    b = Box(r, name, messages=0, prime=False, lease=7200)
    t0, s = b.clock, {"box": b}
    def two(*args, at, allowed=(0,)):
        return flat(b, b.uak(*args, agent="agent-2", cwd=b.f.worktrees[1], now=t0 + at, allowed=allowed))
    def ack(key, at):
        s["ack_" + key] = b.uak("inbox", "--ack", now=t0 + at).stdout
        s["git_" + key], s["last_" + key] = dict(b.git), b.last()
    def ask(key, at):
        s["handover_" + key] = two("handover", "HACK-001", "--to", "agent-2", at=at, allowed=None)
        s["owner_" + key] = [l for l in b.f.show("claims/HACK-001.md").splitlines() if l.startswith("Owner: ")]
    two("msg", "agent-1", "--kind", "request", "please add a line at src/one.txt", at=100)                              # 1
    ack("before", 110)
    s["away"] = b.uak("away", now=t0 + 120).stdout
    s["note_away"] = two("msg", "agent-1", "--kind", "request", "are you there? src/one.txt", at=130)                   # 2
    ack("back", 140)
    ask("back", 160)
    s["note_back"] = two("msg", "agent-1", "--kind", "request", "a third at src/one.txt", at=160)                       # 3
    ack("next", 170)
    two("msg", "agent-1", "--kind", "request", "a fourth at src/one.txt", at=1320)                                      # 4
    ack("late", 1330)
    ask("late", 1330 + 39 * 60)
    s["note_late"] = two("msg", "agent-1", "--kind", "request", "a fifth at src/one.txt", at=1330 + 39 * 60)            # 5
    return s


TELLING = collections.defaultdict(threading.Lock)


def told_once(fn):
    """Two rows of one story at once: the second waits for the story, and does not tell it again."""
    def held(r, kind):
        with _ONCE:
            mine = TELLING[kind]
        with mine:
            return fn(r, kind)
    return held


@told_once
def stories(r, kind):
    """The story on this engine and on main's (None where main's engine cannot be had), run once for all its rows."""
    if kind not in STORIES:
        make = {"reading": reading_story, "clone": second_clone_story, "away": away_story, "offline": offline_story, "carry": carry_story, "skew": skew_story}[kind]
        try:
            m = main_engine(r)
            STORIES[kind] = (make(r, kind + " story"), make(m, kind + " story") if m else None)
        except Exception as exc:  # noqa: BLE001  (every row of the story fails with what stopped it)
            STORIES[kind] = exc
    if isinstance(STORIES[kind], Exception):
        raise STORIES[kind]
    return STORIES[kind]


def a_reading_agent_keeps_its_claim_as_on_main(r):
    """The first review's reproduction: 20 s after the owner's ack, a sibling identity's handover of its live claim."""
    new, main = stories(r, "reading")
    expect(new["handover"].startswith("exit 3\n") and "belongs to agent-1 with a live lease" in new["handover"],
           "a sibling's handover of a live claim is refused while its owner reads its inbox: " + new["handover"])
    expect(new["owner"] == ["Owner: agent-1"], "the claim stays with its owner: %r" % new["owner"])
    expect(new["git_first"]["commit"] == 1 and new["git_first"]["push"] == 1 and new["last_first"] == 1,
           "the ack that says so is on claims (the first ever): %r, Last %d" % (new["git_first"], new["last_first"]))
    if main is None:
        return "refused (no kit repository here: not compared with main's engine)"
    expect(new["handover"] == main["handover"], "the same answer as main:\n%s\nmain:\n%s" % (new["handover"], main["handover"]))
    expect(new["ack_first"] == main["ack_first"] and new["asked"] == main["asked"], "and the same inbox before it")
    return "refused on both engines"


def the_sender_is_told_what_main_tells(r):
    """`uak msg NAME` 20 s after NAME's ack, once after an ack written to claims and once after one kept on the machine."""
    new, main = stories(r, "reading")
    expect("last seen 60 min ago" in new["asked"], "an hour after its claim the owner is offline to the sender: " + new["asked"])
    for key, what in (("note", "written to claims"), ("note_5", "kept on the machine, 5 minutes after the mark on claims")):
        expect(new[key].startswith("exit 0\n") and "last seen" not in new[key] and "NOTE" not in new[key],
               "20 s after an ack %s the sender gets no note that the reader is away: %s" % (what, new[key]))
        expect(main is None or new[key] == main[key], "the same as main after an ack %s:\n%s\nmain:\n%s" % (what, new[key], (main or {}).get(key)))
    return "no note, as on main" if main else "no note (not compared with main's engine)"


def an_ack_is_written_when_the_mark_on_claims_is_old(r):
    """5 minutes after a mark on claims an ack stays here; 21 minutes after, it is one commit and one push; the write
    after a written ack has nothing to carry."""
    new, main = stories(r, "reading")
    expect("INBOX_ACK up to #3" in new["ack_5"] and new["git_5"]["commit"] == 0 and new["git_5"]["push"] == 0 and not new["moved_5"],
           "an ack 5 minutes after the mark on claims: no commit, no push: %r %s" % (new["git_5"], new["ack_5"]))
    expect(new["last_5"] == 1 and "Last: 3" in new["mark_5"].splitlines(), "its mark is on the machine: claims %d, here %s" % (new["last_5"], new["mark_5"]))
    expect("INBOX_ACK up to #4" in new["ack_21"] and new["git_21"]["commit"] == 1 and new["git_21"]["push"] == 1,
           "an ack 21 minutes after the mark on claims: one commit, one push: %r %s" % (new["git_21"], new["ack_21"]))
    expect(new["subjects_21"][0] == "uak: inbox  (agent-1)" and new["last_21"] == 4, "the mark is on claims: %r, Last %d" % (new["subjects_21"], new["last_21"]))
    expect("Updated: %d" % (1000000 + 4871) in new["mark_on_claims_21"].splitlines(),
           "written at the time of that ack: " + new["mark_on_claims_21"])
    expect(not new["mark_21"], "the older mark kept on the machine went with that commit")
    expect(new["git_beat"]["commit"] == 1 and new["git_beat"]["push"] == 1 and "inbox/read/agent-1.md" not in new["beat_changed"],
           "the write after a written ack carries nothing: %r %r" % (new["git_beat"], new["beat_changed"]))
    if main:
        expect(main["git_5"]["commit"] == 1 and main["git_21"]["commit"] == 1, "main commits both acks: %r %r" % (main["git_5"], main["git_21"]))
        expect(new["mark_on_claims_21"] == main["mark_on_claims_21"], "after the written ack claims holds main's mark, byte for byte:\n%s\nmain:\n%s"
               % (new["mark_on_claims_21"], main["mark_on_claims_21"]))
    return "local at 5 min, written at 21 min"


def an_ack_after_away_brings_the_agent_back_as_on_main(r):
    """The second review's reproduction: `uak away`, an ack seconds after the mark on claims, a sibling's handover."""
    new, main = stories(r, "away")
    expect("OK away agent-1" in new["away"] and "agent-1 closed its session" in new["note_away"],
           "after `uak away` the sender is told so: %s%s" % (new["away"], new["note_away"]))
    expect("INBOX_ACK up to #2" in new["ack_back"] and new["git_back"]["commit"] == 1 and new["git_back"]["push"] == 1 and new["last_back"] == 2,
           "the ack after `uak away` is one commit and one push, 30 s after the mark on claims: %r, Last %d, %s" % (new["git_back"], new["last_back"], new["ack_back"]))
    expect(new["handover_back"].startswith("exit 3\n") and "belongs to agent-1 with a live lease" in new["handover_back"] and new["owner_back"] == ["Owner: agent-1"],
           "20 s after that ack a sibling's handover of the live claim is refused: %r %s" % (new["owner_back"], new["handover_back"]))
    expect(new["note_back"].startswith("exit 0\n") and "closed its session" not in new["note_back"] and "last seen" not in new["note_back"],
           "and the sender gets no note that it is away: " + new["note_back"])
    expect("INBOX_ACK up to #3" in new["ack_next"] and new["git_next"]["commit"] == 0 and new["git_next"]["push"] == 0 and new["last_next"] == 2,
           "the ack after that one follows the 20 minutes again, no commit: %r, Last %d" % (new["git_next"], new["last_next"]))
    if main is None:
        return "back (not compared with main's engine)"
    for key in ("note_away", "handover_back", "note_back"):
        expect(new[key] == main[key], "%s, the same as main:\n%s\nmain:\n%s" % (key, new[key], main[key]))
    return "back on both engines"


def a_handover_is_refused_39_minutes_after_a_local_ack(r):
    """The promise in numbers: at least 40 minutes after any ack (main: 60), at the oldest mark an ack can leave there."""
    new, main = stories(r, "away")
    expect("INBOX_ACK up to #4" in new["ack_late"] and new["git_late"]["commit"] == 0 and new["last_late"] == 2,
           "an ack 19 min 50 s after the mark on claims stays on the machine: %r, Last %d" % (new["git_late"], new["last_late"]))
    expect(new["handover_late"].startswith("exit 3\n") and "belongs to agent-1 with a live lease" in new["handover_late"] and new["owner_late"] == ["Owner: agent-1"],
           "39 minutes after it a sibling's handover is refused: %r %s" % (new["owner_late"], new["handover_late"]))
    expect("agent-1 was last seen 58 min ago" in new["note_late"], "the sender's note is 20 minutes older than the last ack, no more: " + new["note_late"])
    if main is None:
        return "refused (not compared with main's engine)"
    expect(new["handover_late"] == main["handover_late"], "the same answer as main:\n%s\nmain:\n%s" % (new["handover_late"], main["handover_late"]))
    expect("agent-1 was last seen 39 min ago" in main["note_late"], "main tells the sender 39 minutes: " + main["note_late"])
    return "refused on both engines"


def offline_story(r, name):
    """The third review's sequences. agent-1 (lease 2 h) acks at 110; `away` 120; 140 an ack offline; 200 an ack online;
    410, 210 s later, a sibling asks for its claim. Then never away: 200 + 58 min an ack offline, 20 s later one online,
    3 minutes later the sibling asks again. agent-2, whose first ack ever was made offline, acks online; a broadcast; 8 h
    later its other clone reads."""
    b = Box(r, name, messages=0, prime=False, lease=7200)
    t0, s = b.clock, {"box": b}
    def ask(key, at):
        s["handover_" + key] = flat(b, b.uak("handover", "HACK-001", "--to", "agent-2", agent="agent-2", cwd=b.f.worktrees[1], now=t0 + at, allowed=None))
        s["owner_" + key] = [l for l in b.f.show("claims/HACK-001.md").splitlines() if l.startswith("Owner: ")]
    def pair(key, at, later):
        s["off_" + key] = b.offline("inbox", "--ack", now=t0 + at)
        s["ack_" + key] = b.uak("inbox", "--ack", now=t0 + later).stdout
        s["git_" + key], s["last_" + key] = dict(b.git), b.last()
    b.say("please add a line at src/one.txt", to="agent-1", now=t0 + 100)                                               # 1
    b.uak("inbox", "--ack", now=t0 + 110)
    b.uak("away", now=t0 + 120)
    b.say("are you there? src/one.txt", to="agent-1", now=t0 + 130)                                                    # 2
    pair("away", 140, 200)
    ask("away", 410)
    b.say("another line at src/one.txt", to="agent-1", now=t0 + 200 + 57 * 60)                                         # 3
    pair("late", 200 + 58 * 60, 220 + 58 * 60)
    ask("late", 400 + 58 * 60)
    at = 500 + 58 * 60
    b.f.hack(0, "msg", "agent-2", "--kind", "request", "for agent-2 by name at src/two.txt", now=t0 + at)               # 4
    two = {"agent": "agent-2", "cwd": b.f.worktrees[1]}
    s["off_first"] = b.offline("inbox", "--ack", clone=1, now=t0 + at + 10, **two)
    s["ack_first"] = b.uak("inbox", "--ack", now=t0 + at + 20, **two).stdout
    s["last_first"] = b.last("agent-2")
    b.f.hack(0, "msg", "all", "--kind", "request", "a broadcast for everyone, see src/one.txt", now=t0 + at + 30)       # 5
    other = b.uak("inbox", agent="agent-2", cwd=b.f.clones[0], now=t0 + at + 8 * 3600)
    s["other"], s["unread"] = other.stdout, unread(other)
    return s


def an_ack_offline_is_no_ack_as_on_main(r):
    """The ack online after an ack offline finds the messages unread, so it is an ack like any other."""
    new, main = stories(r, "offline")
    for key, last in (("away", 2), ("late", 3)):
        expect("INBOX_ACK up to #%d" % last in new["ack_" + key] and new["git_" + key]["commit"] == 1 and new["last_" + key] == last,
               "%s: the ack online after one offline is on claims: %r Last %d %s" % (key, new["git_" + key], new["last_" + key], new["ack_" + key]))
        expect(new["handover_" + key].startswith("exit 3\n") and "belongs to agent-1 with a live lease" in new["handover_" + key] and new["owner_" + key] == ["Owner: agent-1"],
               "%s: minutes later a sibling's handover is refused: %r %s" % (key, new["owner_" + key], new["handover_" + key]))
    expect("INBOX_ACK up to #4" in new["ack_first"] and new["last_first"] == 4, "a first ack offline, then online: on claims: %s Last %d" % (new["ack_first"], new["last_first"]))
    expect(new["unread"] == ["#5"], "the other clone shows the broadcast the first never showed: " + new["other"])
    for key in ("away", "late", "first"):
        expect(new["off_" + key].returncode == 1, "%s: the ack offline fails: %d" % (key, new["off_" + key].returncode))
    if main is None:
        return "no ack (not compared with main's engine)"
    for key in ("ack_away", "handover_away", "last_away", "ack_late", "handover_late", "last_late", "ack_first", "last_first", "other"):
        expect(new[key] == main[key], "%s, the same as main:\n%s\nmain:\n%s" % (key, new[key], main[key]))
    for key in ("off_away", "off_late", "off_first"):
        said = flat(main["box"], main[key]).splitlines()
        expect(said[0] == "exit %d" % new[key].returncode and "GIT_ERROR: Remote unreachable" in said[1], "main's exit code: %r" % said)
        expect(said[1] in flat(new["box"], new[key]), "and main's error is said:\n%s\nmain:\n%s" % (flat(new["box"], new[key]), said[1]))
    return "the same as main in the three sequences"


def an_ack_of_everything_publishes_a_newer_local_mark(r):
    """`--ack --all` acks with nothing unread: past the 20 minutes it writes what this machine holds, claim or no claim."""
    b = Box(r, "mark-all", messages=0)
    b.prime("agent-2")
    b.f.hack(0, "msg", "agent-2", "--kind", "request", "for agent-2 by name at src/two.txt", now=b.tick())
    t0, two = b.clock, {"agent": "agent-2", "cwd": b.f.worktrees[1]}
    b.uak("inbox", "--ack", now=t0 + 60, **two)
    expect(b.git["commit"] == 0 and b.last("agent-2") == 0, "an ack kept on the machine: %r" % b.git)
    b.uak("inbox", "--ack", "--all", now=t0 + 1300, **two)
    expect(b.git["commit"] == 1 and b.last("agent-2") == 1, "past the 20 minutes the mark goes to claims: %r Last %d" % (b.git, b.last("agent-2")))
    expect("Updated: %d" % (t0 + 1300) in b.on_claims("inbox/read/agent-2.md").splitlines(), "with the time of this ack: " + b.on_claims("inbox/read/agent-2.md"))
    return "written"


def carry_story(r, name):
    """The fourth review's sequences, in minutes; one message per ack (UAK_INBOX_MAX=1) stands for its more than 15
    unread. A and B are two clones of agent-1, agent-2 a sibling. 1 A acks #1; 10 A acks #2 and #3, kept there; 65 B, which
    never saw them, acks one message; 66 A runs `learn`, a write that records no presence; 71 the sibling asks for the
    claim. Then 75 A acks two more, kept there; 80 B says `away`; 81 B acks one; 81:20 A runs `learn`; 82 the sibling."""
    b = Box(r, name, messages=0, prime=False, lease=4 * 3600)
    t0, s, n = b.clock, {"box": b, "marks": []}, [0]
    def at(minutes, clone, *args, **kw):
        out = b.uak(*args, machine=clone, now=t0 + int(minutes * 60), env={"UAK_INBOX_MAX": "1"}, **kw)
        s["marks"].append((minutes, b.last(), b.updated() - t0))
        return out
    def say(minutes, count):
        for _ in range(count):
            n[0] += 1
            b.say("note %d by name at src/one.txt" % n[0], to="agent-1", now=t0 + int(minutes * 60))
    def ask(key, minutes):
        s["handover_" + key] = flat(b, b.uak("handover", "HACK-001", "--to", "agent-2", agent="agent-2", cwd=b.f.worktrees[1], now=t0 + minutes * 60, allowed=None))
        s["owner_" + key] = [l for l in b.f.show("claims/HACK-001.md").splitlines() if l.startswith("Owner: ")]
    say(0.5, 1)
    at(1, 0, "inbox", "--ack")
    say(2, 2)
    at(10, 0, "inbox", "--ack")
    at(10.1, 0, "inbox", "--ack")
    s["kept"] = b.mark_text()
    say(11, 1)
    at(65, 1, "inbox", "--ack")
    at(66, 0, "learn", "the value file is read once at the start", "--path", "src/one.txt")
    ask("silent", 71)
    say(72, 3)
    at(75, 0, "inbox", "--ack")
    at(75.1, 0, "inbox", "--ack")
    at(80, 1, "away")
    at(81, 1, "inbox", "--ack")
    at(81 + 1 / 3, 0, "learn", "the second file is read after the first", "--path", "src/two.txt")
    ask("away", 82)
    return s


def a_carried_mark_never_makes_the_owner_look_offline(r):
    new, main = stories(r, "carry")
    expect("Last: 3" in new["kept"].splitlines(), "A keeps #2 and #3 on its machine: " + new["kept"])
    for (before, after) in zip(new["marks"], new["marks"][1:]):
        expect(after[1] >= before[1] and after[2] >= before[2], "the mark on claims (minute, Last, Updated) went backwards: %r" % new["marks"])
    for key, what in (("silent", "6 minutes after the last ack"), ("away", "a minute after the ack that followed `away`")):
        expect(new["handover_" + key].startswith("exit 3\n") and "belongs to agent-1 with a live lease" in new["handover_" + key] and new["owner_" + key] == ["Owner: agent-1"],
               "%s a sibling's handover is refused: %r %s, marks %r" % (what, new["owner_" + key], new["handover_" + key], new["marks"]))
        expect(main is None or new["handover_" + key] == main["handover_" + key], "the same answer as main:\n%s\nmain:\n%s" % (new["handover_" + key], (main or {}).get("handover_" + key)))
    return "refused on both engines" if main else "refused (not compared with main's engine)"


def skew_story(r, name):
    """The fifth review's sequence, in seconds of B's clock; A's is 45 s ahead. -600 A acks (on claims); 0 A acks and 10
    B acks one message more, both kept (on main B's ack is the last word, with B's clock); 20 B says `away`; 300 A runs `learn` (no presence): the sibling's handover, tried on a copy of
    claims, is main's. Then an ack kept again, `away`, and a `heartbeat`, which records presence: the agent is back."""
    b = Box(r, name, messages=0, prime=False, lease=7200)
    t0, s = b.clock + 1000, {"box": b}
    def ask(key, at):
        before = b.tip()
        s[key] = flat(b, b.uak("handover", "HACK-001", "--to", "agent-2", agent="agent-2", cwd=b.f.worktrees[1], now=t0 + at, allowed=None))
        r.g(b.f.remote, "update-ref", "refs/heads/claims", before)      # the claim is as it was for what follows
    b.say("one by name at src/one.txt", to="agent-1", now=t0 - 700)
    b.uak("inbox", "--ack", now=t0 - 600 + 45)
    b.say("two by name at src/one.txt", to="agent-1", now=t0 - 60)
    b.uak("inbox", "--ack", now=t0 + 45)
    s["kept"] = b.mark_text()
    b.say("three by name at src/one.txt", to="agent-1", now=t0 + 5)
    b.uak("inbox", "--ack", machine=1, now=t0 + 10)
    b.uak("away", machine=1, now=t0 + 20)
    b.uak("learn", "the value file is read once at the start", "--path", "src/one.txt", now=t0 + 300 + 45)
    s["last"] = b.last()
    ask("after_learn", 320)
    b.say("four by name at src/one.txt", to="agent-1", now=t0 + 330)
    b.uak("inbox", "--ack", now=t0 + 340 + 45)
    b.say("five by name at src/one.txt", to="agent-1", now=t0 + 390)
    b.uak("inbox", "--ack", now=t0 + 400 + 45)
    s["kept_again"] = b.mark_text()
    b.uak("away", machine=1, now=t0 + 450)
    b.uak("heartbeat", "HACK-001", now=t0 + 500 + 45)
    s["last_again"], s["git_beat"] = b.last(), dict(b.git)
    ask("after_heartbeat", 560)
    return s


def a_carry_never_undoes_away(r):
    new, main = stories(r, "skew")
    expect("Last: 2" in new["kept"].splitlines() and "Last: 5" in new["kept_again"].splitlines(), "A's marks are kept on its machine: %r %r" % (new["kept"], new["kept_again"]))
    expect(new["last"] == 3, "the higher number stays on claims after `learn`: Last %d" % new["last"])
    expect(new["after_learn"].startswith("exit 0\n"), "and leaves the identity away: a sibling's handover is granted: " + new["after_learn"])
    expect(new["last_again"] == 5 and new["git_beat"]["commit"] == 1 and new["after_heartbeat"].startswith("exit 3\n") and "belongs to agent-1 with a live lease" in new["after_heartbeat"],
           "a heartbeat after `away` brings it back in the commit that carries the mark: Last %d %r %s" % (new["last_again"], new["git_beat"], new["after_heartbeat"]))
    if main is None:
        return "away stays (not compared with main's engine)"
    for key in ("after_learn", "after_heartbeat"):
        expect(new[key] == main[key], "%s, the same answer as main:\n%s\nmain:\n%s" % (key, new[key], main[key]))
    return "granted after learn, refused after heartbeat, on both engines"


# The engine's own functions (msg_inbox_run, msg_ack_mutate, msg_mark_local) over a folder that stands for claims, with
# no Git and no network: a transaction is the ack's mutation, then the carry when something changed, as lib/tx.sh's
# mutate does. One line of input is one step; after each one the mark on claims is printed.
DRIVER = r"""
U=$1; TX=$2; ROOTS=$3; UAK_BIN=$U/.uak/bin
for lib in core cache tx messages; do . "$UAK_BIN/lib/$lib.sh"; done
set +e
HUMAN= AGENT=agent-1 REMOTE=origin BASE=main CMD=inbox HAS_REMOTE=yes TMP_BASE=$ROOTS TXROOT=$ROOTS/tx FULL=yes UAK_DEDUPE=off
unset UAK_JSON_META
mark=$TX/inbox/read/agent-1.md
fresh_state() { :; }
state() { cat "$mark" "$TX"/claims/*.md 2>/dev/null; }
transaction() { local was=; was=$(state); msg_ack_mutate; [ "$was" = "$(state)" ] || msg_ack_mutate carry; }
while read -r what clone NOW a b; do
  ROOT=$ROOTS/$clone; got=
  case "$what" in
    new) rm -rf "$TX" "$ROOTS"/*/.git/uak-inbox-read; mkdir -p "$TX/inbox/read" "$TX/claims" "$TX/meta/agents" "$TX/tasks"
      printf '# log
' > "$TX/inbox/log.md"; printf 'ID: HACK-001
Owner: agent-1
Thread-Read: 0
' > "$TX/claims/HACK-001.md";;
    say) printf -- '- %s | %s | agent-2 | %s | request | - | a line
' "$a" "$NOW" "$b" >> "$TX/inbox/log.md";;
    take) printf 'ID: HACK-002
Owner: agent-1
Thread-Read: 0
' > "$TX/claims/HACK-002.md";;
    ack) MSG_ACK=yes MSG_MODE=$b UAK_INBOX_MAX=$a; got=$(msg_inbox_run 2>&1 | sed -n 's/^INBOX_ACK up to #//p');;
    write) msg_ack_mutate carry;;
    away) printf 'Agent: agent-1
Session-Ended: %s
' "$NOW" > "$TX/meta/agents/agent-1.md"; msg_ack_mutate carry;;
    ended) [ "$NOW" -eq 0 ] || printf 'Agent: agent-1\nSession-Ended: %s\n' "$NOW" > "$TX/meta/agents/agent-1.md";;
    claims) printf 'Agent: agent-1
Last: %s
%s' "$a" "${b:+Updated: $b
}" > "$mark";;
    local) mkdir -p "$ROOT/.git/uak-inbox-read"; printf 'Agent: agent-1
Last: %s
Updated: %s
' "$a" "$b" > "$ROOT/.git/uak-inbox-read/agent-1";;
  esac
  last=$(field "$mark" Last); at=$(field "$mark" Updated)
  printf '%s %s %s
' "${last:--1}" "${at:--1}" "${got:--}"
done
"""


def drive(r, steps):
    """The steps (tuples) through the engine's functions: one (Last, Updated, acked up to) per step."""
    with _ONCE:
        drive.count = getattr(drive, "count", 0) + 1
        base = r.scratch / ("drive-%d" % drive.count)
    for d in ("A", "B", "tx"):
        (base / "roots" / d).mkdir(parents=True)
    for d in ("A", "B"):
        r.g(base / "roots" / d, "init", "-q")
    text = "".join(" ".join(str(x) for x in step) + "\n" for step in steps)
    done = subprocess.run([r.bash, "-c", DRIVER, "_", r.package.as_posix(), (base / "claims").as_posix(), (base / "roots").as_posix()],
                          input=text.encode(), env=dict(r.env, LC_ALL="C"), cwd=str(base), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    lines = [l.split() for l in done.stdout.decode().splitlines()]
    expect(len(lines) == len(steps) and all(len(l) == 3 for l in lines), "the driver answered %d of %d steps: %r %s"
           % (len(lines), len(steps), lines[-3:], done.stderr.decode("utf-8", "replace")[-600:]))
    expect(done.stderr == b"", "no error of the shell: " + done.stderr.decode("utf-8", "replace")[:600])
    return [(int(l[0]), int(l[1]), int(l[2]) if l[2] != "-" else None) for l in lines]


def each_field_of_the_mark_only_goes_forward(r):
    """What a write that carries leaves on claims, for each pair of marks: the higher Last and the later Updated; an
    Updated over 5 minutes ahead of the command's clock is not taken from the machine, one less ahead counts as now."""
    now = 2000000
    table = [("the machine's mark is newer in both", (3, now - 900), (5, now - 60), (5, now - 60)),
             ("higher Last, older Updated (the fourth review)", (3, now - 60), (5, now - 900), (5, now - 60)),
             ("lower Last, later Updated", (5, now - 900), (3, now - 60), (5, now - 60)),
             ("older in both", (5, now - 60), (3, now - 900), (5, now - 60)),
             ("an Updated far in the future is not taken", (3, now - 60), (5, now + 301), (5, now - 60)),
             ("nor when it is all the machine has newer", (5, now - 60), (3, now + 5000), (5, now - 60)),
             ("5 minutes ahead counts as now", (3, now - 60), (5, now + 300), (5, now)),
             ("the later Updated of another machine's clock stays", (3, now + 200), (5, now - 60), (5, now + 200)),
             ("claims' mark has no Updated", (3, ""), (5, now - 60), (5, now - 60)),
             ("neither has one to take", (3, ""), (5, now + 5000), (5, now)),
             ("away on claims since", (3, now - 900), (5, now - 60), (5, now - 900), now - 100),
             ("away, and claims' mark has no Updated", (3, ""), (5, now - 60), (5, 0), now - 100),
             ("away, then something newer there", (3, now - 90), (5, now - 60), (5, now - 60), now - 100)]
    steps = []
    for _, claims, local, _, *ended in table:
        steps += [("new", "A", now)] + [("say", "A", now - 1000, i + 1, "agent:agent-1") for i in range(5)]
        steps += [("claims", "A", now) + claims, ("local", "A", now) + local, ("ended", "A", ended[0] if ended else 0), ("write", "A", now)]
    got = drive(r, steps)[9::10]
    wrong = ["%s: claims %r, machine %r: %r, not %r" % (t[0], t[1], t[2], g[:2], t[3]) for t, g in zip(table, got) if g[:2] != t[3]]
    expect(not wrong, "; ".join(wrong))
    return "%d pairs of marks" % len(table)


def generated_stories_never_move_the_mark_backwards(r):
    """60 generated stories of two clones of one name (the second's clock up to 4 minutes off) and a sibling that writes to
    them: neither field of the mark on claims ever goes down, and claims is never more than 20 minutes behind an ack that
    read something, which is what the 40 minutes of a sibling's handover stand on."""
    rng, steps, story = random.Random(442), [], []
    for n in range(60):
        now, number, taken = 2000000, 0, False
        skew = {"A": 0, "B": rng.choice((0, 0, -240, 240))}
        def add(what, clone, *rest):
            steps.append((what, clone, now + skew[clone]) + rest)
            story.append(n)
        add("new", "A")
        for _ in range(20):
            now += rng.choice((5, 40, 40, 120, 300, 300, 700, 1100, 1300))
            clone, kind = rng.choice("AB"), rng.random()
            if kind < 0.30 or number == 0:
                for _ in range(rng.choice((1, 2, 4))):
                    number += 1
                    add("say", "A", number, rng.choice(("agent:agent-1", "agent:agent-1", "task:HACK-001", "task:HACK-002")))
            elif kind < 0.72:
                add("ack", clone, rng.choice((1, 1, 2, 15)), "all" if rng.random() < 0.1 else "unread")
            elif kind < 0.90:
                add("write", clone)
            elif kind < 0.96 or taken:
                add("away", clone)
            else:
                taken = True
                add("take", "A")
    got = drive(r, steps)
    kept = carried = 0
    for i, (step, state) in enumerate(zip(steps, got)):
        if step[0] == "new":
            owed, prev = -1, (-1, -1, None)
        back = state[0] < prev[0] or state[1] < prev[1]
        if step[0] == "ack" and state[2] is not None and (step[4] == "unread"):
            owed = max(owed, step[2] - 1200)
            kept += state[:2] == prev[:2]
        carried += step[0] == "write" and state[:2] != prev[:2]
        if back or state[1] < owed:
            told = ["%s -> %r" % (" ".join(map(str, steps[j])), got[j]) for j in range(i + 1) if story[j] == story[i]]
            expect(False, "%s. story %d, the last step: %s, all: %r" % ("the mark on claims went backwards" if back else "claims is more than 20 minutes behind an ack", story[i], told[-2:], told))
        prev = state
    expect(kept > 40 and carried > 20, "the stories keep marks and carry them: %d kept, %d carried" % (kept, carried))
    return "60 stories, %d steps, %d acks kept on a machine, %d carried by a write" % (len(steps), kept, carried)


def second_clone_story(r, name):
    """An identity's first ack ever on one clone; then a broadcast; eight hours later ANOTHER clone of that identity."""
    b = Box(r, name, messages=0, prime=False)
    s = {"box": b}
    b.f.hack(0, "msg", "agent-2", "--kind", "request", "for agent-2 by name at src/two.txt", now=b.tick())                 # 1
    first = b.uak("inbox", "--ack", agent="agent-2", cwd=b.f.worktrees[1])
    s["first"], s["git_first"], s["last"] = first.stdout, dict(b.git), b.last("agent-2")
    b.f.hack(0, "msg", "all", "--kind", "request", "a broadcast for everyone, see src/one.txt", now=b.tick())            # 2
    other = b.uak("inbox", agent="agent-2", cwd=b.f.clones[0], now=b.clock + 8 * 3600)
    s["other"], s["unread"] = other.stdout, unread(other)
    return s


def a_second_clone_shows_what_the_first_never_showed(r):
    new, main = stories(r, "clone")
    expect(new["git_first"]["commit"] == 1 and new["git_first"]["push"] == 1 and new["last"] == 1,
           "an identity's first ack ever is one commit on claims: %r, Last %d" % (new["git_first"], new["last"]))
    expect(new["unread"] == ["#2"], "eight hours later another clone of the identity shows the broadcast the first never showed: " + new["other"])
    if main is None:
        return "shown (not compared with main's engine)"
    expect(new["other"] == main["other"] and new["first"] == main["first"], "the same inbox as main:\n%s\nmain:\n%s" % (new["other"], main["other"]))
    return "shown on both engines"


def ten_acks_in_an_hour_are_three_commits(r):
    """An agent that reads its inbox every 6 minutes: the acks of minutes 0, 24 and 48 are written, the other seven stay."""
    b = Box(r, "mark-hour", messages=0, prime=False)
    for i in range(10):
        b.say("note %d by name at src/one.txt" % (i + 1), to="agent-1")
    t0, commits = b.clock + 100, []
    for i in range(10):
        out = b.uak("inbox", "--ack", now=t0 + i * 360, env={"UAK_INBOX_MAX": "1"})
        expect("INBOX_ACK up to #%d" % (i + 1) in out.stdout, "ack %d reads one message: %s" % (i + 1, out.stdout))
        expect(b.git["commit"] == b.git["push"], "a commit is a push: %r" % b.git)
        commits.append(b.git["commit"])
    expect(commits == [1, 0, 0, 0, 1, 0, 0, 0, 1, 0], "ten acks in one hour, 6 minutes apart: %r" % commits)
    expect(len([x for x in b.subjects() if x.startswith("uak: inbox")]) == 3, "three `uak: inbox` commits: %r" % b.subjects()[:12])
    expect(b.last() == 9 and "Last: 10" in b.mark_text().splitlines(), "claims is at most 20 minutes behind: %d, here %s" % (b.last(), b.mark_text()))
    # A mark on claims whose Updated cannot be read, or is ahead of the clock, counts as old: the ack is written.
    at = t0 + 9 * 360
    for n, (what, updated) in enumerate((("is no number", "soon"), ("is ahead of the clock", str(at + 5000)), ("is missing", ""))):
        b.prime(last=10 + n, updated=updated)
        expect(("Updated" in b.on_claims("inbox/read/agent-1.md")) == bool(updated), "the fixture's mark: " + b.on_claims("inbox/read/agent-1.md"))
        b.say("one more by name at src/one.txt", to="agent-1")
        out = b.uak("inbox", "--ack", now=at + 10 + n)
        expect(b.git["commit"] == 1 and b.last() == 11 + n, "a mark on claims whose Updated %s counts as old: %r, Last %d, %s" % (what, b.git, b.last(), out.stdout))
        expect("Updated: %d" % (at + 10 + n) in b.on_claims("inbox/read/agent-1.md").splitlines(), "and is rewritten with the time of the ack")
    return "3 commits for 10 acks; an unreadable Updated counts as old"


def two_clones_never_move_the_mark_backwards(r):
    """Two clones of one identity ack and write in each order: neither Last nor Updated on claims ever goes down."""
    b = Box(r, "mark-two-clones", prime=False)
    t0, seen = b.clock, []
    def step(what, clone, *args, at, commits=None):
        out = b.uak(*args, machine=clone, now=t0 + at)
        seen.append((what, b.last(), b.updated()))
        expect(len(seen) < 2 or (seen[-1][1] >= seen[-2][1] and seen[-1][2] >= seen[-2][2]), "the mark on claims went backwards: %r" % seen)
        expect(commits is None or b.git["commit"] == commits, "%s: %s commit(s) expected, %r" % (what, commits, b.git))
        return out
    step("A acks first (ever)", 0, "inbox", "--ack", at=100, commits=1)                 # claims 2
    b.say("a third at src/one.txt", now=t0 + 200)
    step("B acks 5 min later", 1, "inbox", "--ack", at=400, commits=0)                  # B holds 3
    b.say("a fourth at src/one.txt", now=t0 + 500)
    step("A acks 21 min after its first", 0, "inbox", "--ack", at=1361, commits=1)      # claims 4
    step("B writes its older mark's turn", 1, "heartbeat", "HACK-001", at=1370)
    expect(seen[-1][1] == 4 and not b.mark(1).exists(), "B's older mark (3) is not written over 4 and leaves its machine: %r" % seen)
    b.say("a fifth at src/one.txt", now=t0 + 1400)
    step("B acks first", 1, "inbox", "--ack", at=1410, commits=0)                       # B holds 5
    shown = step("A reads", 0, "inbox", at=1420, commits=0)
    expect(unread(shown) == ["#5"], "A still shows what only B acked: " + shown.stdout)
    step("A acks after B", 0, "inbox", "--ack", at=1430, commits=0)                     # A holds 5
    step("A writes", 0, "heartbeat", "HACK-001", at=1440)
    expect(seen[-1][1] == 5, "A's write carries 5: %r" % seen)
    step("B writes", 1, "heartbeat", "HACK-001", at=1450)
    b.say("a sixth at src/one.txt", now=t0 + 2700)
    step("B acks 21 min later", 1, "inbox", "--ack", at=2710, commits=1)                # claims 6
    step("A writes with its older mark still here", 0, "heartbeat", "HACK-001", at=2720)
    expect(seen[-1][1] == 6, "claims keeps 6: %r" % seen)
    expect("no new messages" in step("A reads again", 0, "inbox", at=2730).stdout, "and both clones read 6")
    return "never backwards over %d steps" % len(seen)


def a_mark_file_out_of_bounds_is_no_mark(r):
    """Amend point 3: a folder at the mark's path, a file over 64 KB, a line over 200 characters. Each counts as no
    mark, says one line on stderr, leaves nothing beside it and shows no raw error of the shell."""
    b = Box(r, "mark-bounds")
    b.uak("inbox", "--ack")
    good = b.mark_text()
    expect("Last: 2" in good.splitlines(), "a mark on the machine to start with: " + good)
    filler = "".join("Something: %064d\n" % i for i in range(1000))             # 76 bytes a line, 76 KB
    # A line over 200 characters in a mark that is otherwise good: not believed.
    b.mark().write_text(good + "Something: " + "x" * 300 + "\n", encoding="utf-8", newline="\n")
    shown = b.uak("inbox")
    expect(unread(shown) == ["#1", "#2"], "a mark with a line over 200 characters hides nothing: " + shown.stdout)
    one_note(shown, "has a line over 200 characters")
    b.mark().write_text(good + "Something: " + "x" * 189 + "\n", encoding="utf-8", newline="\n")
    expect("no new messages" in b.uak("inbox").stdout, "a line of exactly 200 characters is within the bound")
    # Over 64 KB, every line short and the mark's own lines good: not believed either.
    b.mark().write_text(good + filler, encoding="utf-8", newline="\n")
    shown = b.uak("inbox")
    expect(unread(shown) == ["#1", "#2"], "a mark file over 64 KB hides nothing: " + shown.stdout)
    one_note(shown, "is over 64 KB")
    b.mark().write_text(good + filler[:65536 - len(good)], encoding="utf-8", newline="\n")
    within = b.uak("inbox")
    expect("no new messages" in within.stdout and within.stderr.strip() == "", "64 KB exactly is within the bound: " + within.stdout + within.stderr)
    # A folder where the file should be, read only (a_mark_that_cannot_be_kept_goes_to_claims acks into one).
    b.mark().unlink()
    b.mark().mkdir()
    shown = b.uak("inbox")
    expect(unread(shown) == ["#1", "#2"], "a folder at the mark's path hides nothing: " + shown.stdout)
    one_note(shown, "is a folder")
    b.mark().rmdir()
    # 1 MB took 19 s to read. Four times that (so that reading it at all costs seconds, on any machine): no more than
    # a second over the same call with no mark at all.
    started = time.monotonic()
    b.uak("inbox")
    plain = time.monotonic() - started
    b.mark().write_text(good + filler * 56, encoding="utf-8", newline="\n")
    started = time.monotonic()
    big = b.uak("inbox")
    took = time.monotonic() - started
    one_note(big, "is over 64 KB")
    expect(took < plain + 1.0, "a 4 MB mark file costs under a second: %.2f s against %.2f s with no mark" % (took, plain))
    # The next write of the identity removes an oversized file that names a mark: nothing stays behind.
    b.uak("heartbeat", "HACK-001")
    expect(not b.mark().exists(), "the oversized file is gone after the identity's next write")
    # A folder of marks that cannot be written (not as root: root writes anywhere): the ack goes to claims, silently.
    if hasattr(os, "geteuid") and os.geteuid() != 0:
        b.uak("inbox", "--ack")
        expect(b.mark().is_file(), "a mark on the machine again: %s" % b.mark())
        b.mark().chmod(0)
        try:
            closed = b.uak("inbox")
        finally:
            b.mark().chmod(0o644)
        expect(unread(closed) == ["#1", "#2"], "a mark file that cannot be read hides nothing: " + closed.stdout)
        one_note(closed, "cannot be read")
        b.say("a third at src/one.txt")
        b.mark().parent.chmod(0o555)
        try:
            locked = b.uak("inbox", "--ack")
        finally:
            b.mark().parent.chmod(0o755)
        expect("INBOX_ACK up to #3" in locked.stdout and b.last() == 3, "a read-only folder of marks: the ack goes to claims: " + locked.stdout)
        expect(locked.stderr.strip() == "", "and no error of the shell reaches the terminal: " + locked.stderr)
        expect(sorted(x.name for x in b.mark().parent.iterdir()) == ["agent-1"], "nothing is put beside the older mark it could not remove: %r" % sorted(x.name for x in b.mark().parent.iterdir()))
    return "a long line, 64 KB, a folder, 4 MB in %.2f s (%.2f s with no mark), a read-only folder" % (took, plain)


TESTS = [inbox_makes_no_claims_commit, the_next_write_carries_the_mark, an_older_mark_never_overwrites,
         this_machine_reads_its_own_mark, a_thread_taken_after_the_read_is_still_shown,
         a_thread_mark_follows_only_the_owner,
         a_mark_that_cannot_be_kept_goes_to_claims, offline_inbox_answers_from_the_clone,
         a_sandboxed_temp_dir_still_reads_and_leaves_nothing,
         the_cli_row_says_when_the_mark_reaches_claims, the_engine_comparison_allows_only_the_pending_mark,
         a_reading_agent_keeps_its_claim_as_on_main, the_sender_is_told_what_main_tells,
         an_ack_is_written_when_the_mark_on_claims_is_old, an_ack_after_away_brings_the_agent_back_as_on_main,
         a_handover_is_refused_39_minutes_after_a_local_ack, an_ack_offline_is_no_ack_as_on_main,
         an_ack_of_everything_publishes_a_newer_local_mark, a_carried_mark_never_makes_the_owner_look_offline,
         a_carry_never_undoes_away, each_field_of_the_mark_only_goes_forward, generated_stories_never_move_the_mark_backwards, a_second_clone_shows_what_the_first_never_showed,
         ten_acks_in_an_hour_are_three_commits, two_clones_never_move_the_mark_backwards,
         a_mark_file_out_of_bounds_is_no_mark]
# The scenes run three at a time: each has a Box (remote, clones, claims, git log) of its own and its clock is UAK_NOW.
# The first of these compares the seconds of two reads: it runs last, with nothing beside it. The others read a story that
# another row tells: they start after the rest, so that no worker waits for a story.
ALONE = (a_mark_file_out_of_bounds_is_no_mark,)
RETOLD = (the_sender_is_told_what_main_tells, an_ack_is_written_when_the_mark_on_claims_is_old,
          a_handover_is_refused_39_minutes_after_a_local_ack)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    parser.add_argument("--as-windows", action="store_true", help="run the set of cases Windows runs, on any system")
    parser.add_argument("--jobs", type=int, default=1 if os.name == "nt" else 3, help="independent scenes at once")
    args = parser.parse_args()
    global WINDOWS
    WINDOWS = WINDOWS or args.as_windows
    with tempfile.TemporaryDirectory(prefix="uak-inbox-mark-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))

        def one(test):
            if WINDOWS and test.__name__ in NOT_ON_WINDOWS:
                return test.__name__, None, "not run on Windows: " + NOT_ON_WINDOWS[test.__name__]
            started = time.monotonic()
            try:
                note = test(runner)
                return test.__name__, True, "%s, %.2fs" % (note, time.monotonic() - started)
            except Exception as exc:  # noqa: BLE001
                return test.__name__, False, str(exc)[:2500]

        wanted = [t for t in TESTS if not args.case or t.__name__ in args.case]
        first = [t for t in wanted if t not in ALONE and t not in RETOLD] + [t for t in wanted if t in RETOLD]
        with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, args.jobs)) as pool:
            done = dict(zip(first, pool.map(one, first)))
        done.update((t, one(t)) for t in wanted if t in ALONE)
        results = [done[t] for t in wanted]   # the lines in the order of TESTS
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
