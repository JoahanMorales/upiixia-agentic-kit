#!/usr/bin/env python3
"""UAK-442: `uak inbox` keeps its read mark on the machine and publishes it with the identity's next write.

What was seen (2026-12-16): every `uak inbox --ack` that read a new message was one commit and one push to claims,
70 of the 1,309 commits of the largest project, each moving the ref that claims, hand-ins and verdicts must win.
Now the mark lives in `<common git dir>/uak-inbox-read/AGENT`; `uak inbox` writes nothing to claims; the next command
of that identity that commits to claims carries the mark in its own commit; a mark never moves backwards.
Real Git, a local bare remote; a `git` in front of PATH logs every call (fetch, commit and push are counted)."""
import argparse
import tempfile
import time
from pathlib import Path

from test_hack import Runner, expect, resolve_binary

# The shim directory goes first in PATH as an MSYS path (test_read_cache: `C:/dir:$PATH` is split at the drive colon).
LAUNCH = 'd=$(cygpath -u "$1" 2>/dev/null) || d=$1; PATH="$d:$PATH"; export PATH; shift; exec bash .uak/bin/uak "$@"'


def shim(r):
    """A git in front of PATH that logs the first of fetch/commit/push among its arguments (else `other`)."""
    d = r.scratch / "inbox-mark-shim"
    if not d.exists():
        d.mkdir()
        real = r.run([r.bash, "-c", "type -P git"], cwd=r.scratch).stdout.strip()
        script = ('#!/usr/bin/env bash\nw=other\n'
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
    b = Box(r, "mark-no-commit")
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
    b.say("after the ack at src/one.txt")
    new = b.uak("inbox")
    expect(unread(new) == ["#3"], "a message that arrives after the read is shown, alone: " + new.stdout)
    # Another machine of the same identity has not seen the mark (nothing was published): it shows them, loses none.
    other = b.uak("inbox", machine=1)
    expect(unread(other) == ["#1", "#2", "#3"], "another machine still shows all three: " + other.stdout)
    # The same name is another identity's file: agent-2's inbox on this machine is its own.
    b.f.hack(0, "msg", "agent-2", "--kind", "info", "for agent-2 at src/two.txt", now=b.tick())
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
    # A refused write publishes nothing and keeps the mark.
    refused = b.uak("heartbeat", "HACK-002", allowed=None)
    expect(refused.returncode != 0 and b.tip() == before, "a refused write: " + refused.stdout + refused.stderr)
    expect("Last: 2" in b.mark_text().splitlines(), "the mark survives a refused write: " + b.mark_text())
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
    # A command that commits nothing (a heartbeat with nothing to renew) is no carrier: no commit made for the mark.
    b.say("one more at src/one.txt")
    b.uak("inbox", "--ack")
    b.f.hack(0, "release", "HACK-001", now=b.tick())
    tip2 = b.tip()
    idle = b.uak("heartbeat", "HACK-001", allowed=None)
    expect(b.tip() == tip2 and b.git["commit"] == 0 and b.git["push"] == 0,
           "a command that writes nothing does not commit for the mark: %r %s%s" % (b.git, idle.stdout, idle.stderr))
    expect("Last: 3" in b.mark_text().splitlines(), "and the mark waits: " + b.mark_text())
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
        again = b.uak("inbox", allowed=None)
        expect(again.returncode == 0 and "no new messages" in again.stdout, again.stdout + again.stderr)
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


def the_cli_row_says_when_the_mark_reaches_claims(r):
    cli = r.package / ".uak/docs/CLI.md"
    expect(cli.is_file(), "docs/CLI.md is in the package")
    rows = [l for l in cli.read_text(encoding="utf-8").splitlines() if l.startswith("| `inbox [--ack]")]
    expect(len(rows) == 1, "one prose row for inbox: %d" % len(rows))
    row = rows[0]
    expect("uak-inbox-read" in row and "next" in row and "no commit" in row, "the row says where the mark is and when it reaches claims: " + row)
    return "row"


TESTS = [inbox_makes_no_claims_commit, the_next_write_carries_the_mark, an_older_mark_never_overwrites,
         this_machine_reads_its_own_mark, a_thread_taken_after_the_read_is_still_shown,
         a_mark_that_cannot_be_kept_goes_to_claims, offline_inbox_answers_from_the_clone,
         the_cli_row_says_when_the_mark_reaches_claims]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="uak-inbox-mark-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        results = []
        for test in [t for t in TESTS if not args.case or t.__name__ in args.case]:
            started = time.monotonic()
            try:
                note = test(runner)
                results.append((test.__name__, True, "%s, %.2fs" % (note, time.monotonic() - started)))
            except Exception as exc:  # noqa: BLE001
                results.append((test.__name__, False, str(exc)[:2500]))
    for name, ok, info in results:
        print(("PASS " if ok else "FAIL ") + name + " (" + info + ")")
    passed = sum(1 for _, ok, _ in results if ok)
    print("INBOX_MARK_LOCAL_RESULT %s passed=%d failed=%d" % ("PASS" if passed == len(results) else "FAIL", passed, len(results) - passed))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
