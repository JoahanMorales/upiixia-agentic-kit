#!/usr/bin/env python3
"""UAK-456: one agent name is refused on a second machine while it is active on the first. Autopsy of 2026-12-16: in
the largest project one reviewer name worked from the lead's machine and from a teammate's laptop in the same hours,
a merge included, and two more names did the same; nothing on claims said where an identity ran.

A machine here is a clone of a local bare remote that runs with its own stand-in `hostname` first on PATH (and its own
HOSTNAME, as a shell on that machine has). What claims gets is the number `tokens` and `bb` already publish (cksum of
the host name modulo 100000) and the time of the write, never the host name. Real Git, nothing leaves this machine."""
import argparse
import concurrent.futures
import os
import re
import tempfile
import threading
import time
from pathlib import Path

from test_gate_scope import bash_major, trace_pids
from test_hack import Runner, expect, resolve_binary

T0 = 1000000
ALPHA, BETA, GAMMA = "hostalphaxq", "hostbetaxq", "hostgammaxq"
TASKS = {"HACK-001": "src/one.txt", "HACK-002": "src/two.txt", "HACK-003": "src/three.txt", "HACK-004": "src/four.txt"}
LOCK = threading.Lock()
# The stand-in goes first on PATH inside bash: Git for Windows' bash.exe puts its own folders (and its hostname.exe)
# ahead of the PATH it is given, and a Windows path holds a colon.
AS_MACHINE = 'd=$(cygpath -u "$1" 2>/dev/null) || d=$1; PATH="$d:$PATH"; export PATH; shift; exec "$@"'


def host_dir(r, host, body=None):
    """A folder whose `hostname` prints `host` (after `body`, when given), to put first on PATH."""
    with LOCK:
        d = r.scratch / "machines" / (host + ("-x%d" % abs(hash(body)) if body else ""))
        if not d.exists():
            d.mkdir(parents=True)
            p = d / "hostname"
            p.write_bytes(("#!/usr/bin/env bash\n%s\nprintf '%%s\\n' %s\n" % (body or ":", host)).encode())
            p.chmod(0o755)
    return d


def machine_env(r, host, agent, now, human="", stand_in=None, **extra):
    env = {"UAK_AGENT": agent, "UAK_HUMAN": human, "UAK_NOW": str(now), "UAK_REMOTE": "origin", "UAK_DEDUPE": "off",
           # The suite also runs on CI runners, which the kit never refuses (the last case): these cases are machines.
           "CI": "", "GITHUB_ACTIONS": "", "HOSTNAME": host}
    env.update(extra)
    return env


def uak(r, cwd, host, agent, *args, now, human="", allowed=(0,), stand_in=None, **extra):
    return r.run([r.bash, "-c", AS_MACHINE, "_", (stand_in or host_dir(r, host)).as_posix(), "bash", ".uak/bin/uak", *map(str, args)],
                 cwd=cwd, allowed=allowed, env=machine_env(r, host, agent, now, human, stand_in, **extra))


def claim(r, f, index, host, agent, task, now, allowed=(0,), **extra):
    return uak(r, f.worktrees[index], host, agent, "claim", task, "--branch", f.branches[index], "--worktree",
               f.worktrees[index].as_posix(), "--next", "the next exact step", now=now, allowed=allowed, **extra)


def number(r, host):
    """The machine number of a host name, as `tokens` and `bb` compute it."""
    return r.run([r.bash, "-c", "printf '%s\\n' \"$1\" | cksum | awk '{print $1 % 100000}'", "_", host]).stdout.strip()


def agent_file(f, name):
    out = f.r.g(f.remote, "show", "claims:meta/agents/%s.md" % name, allowed=None)
    return out.stdout if out.returncode == 0 else ""


def value(text, key):
    found = re.findall(r"(?m)^%s: (.*)$" % re.escape(key), text)
    expect(len(found) <= 1, "%s is written once: %r" % (key, found))
    return found[0] if found else None


def rewrite(r, f, name, change):
    """The agent file of `name` on claims, rewritten by `change` in a raw push (a damaged or hand-edited record)."""
    with LOCK:
        rewrite.n = getattr(rewrite, "n", 0) + 1
        clone = f.base / ("raw-%d" % rewrite.n)
    r.g(f.base, "clone", "-q", "-b", "claims", f.remote, clone)
    path = clone / "meta" / "agents" / (name + ".md")
    path.write_bytes(change(path.read_bytes().decode("utf-8")).encode("utf-8"))
    r.g(clone, "-c", "user.name=raw", "-c", "user.email=raw@example.invalid", "commit", "-qam", "raw")
    r.g(clone, "push", "-q", "origin", "claims")


def tip(f):
    return f.r.g(f.remote, "rev-parse", "refs/heads/claims").stdout.strip()


def refusal(name, seen, wait, other, mine, worktree=False, free=2):
    """The refusal, whole. Outside a task worktree the way out is a prefix; in one (its .uak-env names the agent and
    wins over the shell) it is `wt new`. `free`: the first number N from 2 with no NAME-N on claims."""
    if worktree:
        out = ("This worktree's .uak-env names its agent, and UAK_AGENT= in front of a command does not replace it; for new work "
               "under a name of your own: bash .uak/bin/wt new ID --agent %s-%d (ID: a free task)" % (name, free))
    else:
        out = "or, for new work under a name of your own, put UAK_AGENT=%s-%d in front of the command" % (name, free)
    return ("CONFLICT: %s is active on another machine (seen %d min ago): wait %d min (longer if that machine writes again)%s%s. "
            "Machine %s wrote last; this one is %s." % (name, seen, wait, ". " if worktree else ", ", out, other, mine))


def a_second_machine_is_refused_while_active(r):
    """The first machine's write records its number and the time; a write as the same name from another machine inside
    Presence-Seconds (1800 by default) is refused before anything is written, in the plan's words, to the last second."""
    f = r.fixture("m-refused", paths=TASKS, count=2)
    a, b = number(r, ALPHA), number(r, BETA)
    expect(a.isdigit() and b.isdigit() and a != b, "two host names with two numbers: %r %r" % (a, b))
    claim(r, f, 0, ALPHA, "ana-1", "HACK-001", T0)
    text = agent_file(f, "ana-1")
    expect(value(text, "Machine") == a, "Machine: expected: %s (cksum of the host name modulo 100000), got: %r in\n%s" % (a, value(text, "Machine"), text))
    expect(value(text, "Machine-Seen") == str(T0), "Machine-Seen: expected: %d, got: %r" % (T0, value(text, "Machine-Seen")))
    before = tip(f)
    out = claim(r, f, 1, BETA, "ana-1", "HACK-002", T0 + 600, allowed=None)
    expect(out.returncode == 3, "a second machine inside the window: expected: exit 3, got: %d %s" % (out.returncode, (out.stdout + out.stderr)[-600:]))
    expect(refusal("ana-1", 10, 20, a, b) in out.stderr, "the refusal: expected: %s\ngot: %s" % (refusal("ana-1", 10, 20, a, b), out.stderr[-600:]))
    expect(tip(f) == before, "refused before anything is written: the claims branch moved from %s to %s" % (before, tip(f)))
    expect(not (f.worktrees[1] / ".uak-env").exists() or "ana-1" not in (f.worktrees[1] / ".uak-env").read_text(), "nothing kept in the refused worktree")
    # Every write, not only a claim; the last second of the window, and the minutes a person can act on.
    out = uak(r, f.worktrees[1], BETA, "ana-1", "heartbeat", "HACK-001", now=T0 + 1799, allowed=None)
    expect(out.returncode == 3 and refusal("ana-1", 29, 1, a, b) in out.stderr, "the last second: expected: seen 29 min ago, wait 1 min, got: %d %s" % (out.returncode, out.stderr[-400:]))
    out = uak(r, f.worktrees[1], BETA, "ana-1", "heartbeat", "HACK-001", now=T0 + 1, allowed=None)
    expect(out.returncode == 3 and refusal("ana-1", 0, 30, a, b) in out.stderr, "one second later: expected: seen 0 min ago, wait 30 min, got: %s" % out.stderr[-400:])
    expect(tip(f) == before, "three refusals wrote nothing")
    # A read is not a write: the second machine still sees the board.
    uak(r, f.clones[1], BETA, "ana-1", "status", now=T0 + 600)
    # The way out the refusal names works at once, and the first machine goes on.
    claim(r, f, 1, BETA, "ana-1-2", "HACK-002", T0 + 601)
    expect(value(agent_file(f, "ana-1-2"), "Machine") == b, "the second machine under its own name records its own number")
    uak(r, f.worktrees[0], ALPHA, "ana-1", "heartbeat", "HACK-001", now=T0 + 700)
    text = agent_file(f, "ana-1")
    expect(value(text, "Machine") == a and value(text, "Machine-Seen") == str(T0 + 700), "the first machine's next write moves Machine-Seen: %s" % text)
    # What claims holds of a machine: a number and a time. No host name, in no file of the branch.
    grep = r.g(f.remote, "grep", "-l", "-i", "-e", ALPHA, "-e", BETA, "claims", allowed=None)
    expect(grep.returncode == 1 and not grep.stdout, "no host name on claims: %s" % grep.stdout[:300])
    for line in re.findall(r"(?m)^Machine.*$", text):
        expect(re.fullmatch(r"Machine(-Seen)?: [0-9]+", line), "a Machine line holds digits only: %r" % line)
    return "refused at 1 s, 600 s and 1799 s with nothing written; NAME-2 passes"


def it_passes_after_the_window(r):
    """At Presence-Seconds the name is free for another machine, which then holds it the same way; PROJECT.md's
    Presence-Seconds is the window."""
    f = r.fixture("m-window", paths=TASKS, count=2)
    a, b = number(r, ALPHA), number(r, BETA)
    claim(r, f, 0, ALPHA, "ana-1", "HACK-001", T0)
    uak(r, f.worktrees[0], ALPHA, "ana-1", "release", "HACK-001", now=T0 + 100)
    out = claim(r, f, 1, BETA, "ana-1", "HACK-002", T0 + 100 + 1799, allowed=None)
    expect(out.returncode == 3 and "active on another machine" in out.stderr, "one second before the window ends: %d %s" % (out.returncode, out.stderr[-300:]))
    claim(r, f, 1, BETA, "ana-1", "HACK-002", T0 + 100 + 1800)
    text = agent_file(f, "ana-1")
    expect(value(text, "Machine") == b and value(text, "Machine-Seen") == str(T0 + 1900), "after the window the name is the second machine's: %s" % text)
    out = claim(r, f, 0, ALPHA, "ana-1", "HACK-003", T0 + 1900 + 60, allowed=None)
    expect(out.returncode == 3 and refusal("ana-1", 1, 29, b, a) in out.stderr, "the first machine is now the other one: %d %s" % (out.returncode, out.stderr[-400:]))
    # A stamp from a clock far ahead is not "seen within the window": it must not hold a name for hours.
    uak(r, f.worktrees[1], BETA, "ana-1", "heartbeat", "HACK-002", now=T0 + 90000)
    uak(r, f.worktrees[0], ALPHA, "ana-1", "heartbeat", "HACK-002", now=T0 + 90000 - 1800, allowed=(0, 3))
    out = uak(r, f.worktrees[0], ALPHA, "ana-1", "status", "--task", "HACK-002", now=T0 + 90000 - 1800)
    expect(value(agent_file(f, "ana-1"), "Machine") == a, "a Machine-Seen a whole window in the future does not refuse: %s" % agent_file(f, "ana-1"))
    # The window is the project's Presence-Seconds.
    g = r.fixture("m-window-set", paths=TASKS, count=2)
    project = g.seed / ".uak/PROJECT.md"
    project.write_text(project.read_text(encoding="utf-8") + "Presence-Seconds: 600\n", encoding="utf-8")
    r.g(g.seed, "commit", "-qam", "a shorter presence window")
    r.g(g.seed, "push", "-q", "origin", "main")
    claim(r, g, 0, ALPHA, "ana-1", "HACK-001", T0)
    uak(r, g.worktrees[0], ALPHA, "ana-1", "release", "HACK-001", now=T0 + 1)
    out = claim(r, g, 1, BETA, "ana-1", "HACK-002", T0 + 1 + 599, allowed=None)
    expect(out.returncode == 3 and refusal("ana-1", 9, 1, a, b) in out.stderr, "Presence-Seconds: 600, at 599 s: %d %s" % (out.returncode, out.stderr[-400:]))
    claim(r, g, 1, BETA, "ana-1", "HACK-002", T0 + 1 + 600)
    return "refused at 1799 s, passes at 1800 s; Presence-Seconds: 600 moves it"


def a_human_name_is_never_refused(r):
    """A person under their own name (UAK_HUMAN = the identity) works from any machine in the same minute."""
    f = r.fixture("m-human", paths=TASKS, count=2)
    a, b = number(r, ALPHA), number(r, BETA)
    claim(r, f, 0, ALPHA, "Vera", "HACK-001", T0, human="Vera")
    expect(value(agent_file(f, "Vera"), "Machine") == a, "a human's write records the machine too: %s" % agent_file(f, "Vera"))
    uak(r, f.clones[1], BETA, "Vera", "heartbeat", "HACK-001", now=T0 + 5, human="Vera")
    uak(r, f.clones[0], ALPHA, "", "heartbeat", "HACK-001", now=T0 + 9, human="Vera")
    uak(r, f.clones[1], BETA, "Vera", "log", "HACK-001", "a note from the laptop", now=T0 + 12, human="Vera")
    expect(value(agent_file(f, "Vera"), "Machine") == b, "the last machine a human wrote from: %s" % agent_file(f, "Vera"))
    # The same name with no UAK_HUMAN is an agent's name: refused like any other.
    out = uak(r, f.clones[0], ALPHA, "Vera", "heartbeat", "HACK-001", now=T0 + 20, allowed=None)
    expect(out.returncode == 3 and "active on another machine" in out.stderr, "not a human's own name: %d %s" % (out.returncode, out.stderr[-300:]))
    return "a human wrote from two machines within 12 s"


def handover_moves_the_machine(r):
    """Turned round by the amend of 2026-12-21 (the name is the plan's): a handover moves NO machine line of the agent
    that receives the task, with the task's worktree on the giver's machine or nowhere. Only a write made AS an agent
    sets that agent's two lines: the receiver goes on from her machine, and her name on the giver's machine is refused."""
    f = r.fixture("m-handover", paths=TASKS, count=3)
    a, b = number(r, ALPHA), number(r, BETA)
    claim(r, f, 0, ALPHA, "ana-1", "HACK-001", T0)
    uak(r, f.worktrees[0], ALPHA, "ana-1", "release", "HACK-001", now=T0 + 5)
    claim(r, f, 1, BETA, "bob-1", "HACK-002", T0 + 10)
    uak(r, f.worktrees[1], BETA, "bob-1", "handover", "HACK-002", "--to", "ana-1", now=T0 + 20)
    text = agent_file(f, "ana-1")
    expect(value(text, "Machine") == a, "after a handover made on the second machine: expected: the receiver's Machine still %s, got: %r" % (a, value(text, "Machine")))
    expect(value(text, "Machine-Seen") == str(T0 + 5), "Machine-Seen stays the identity's own last write: %r" % value(text, "Machine-Seen"))
    out = uak(r, f.worktrees[0], ALPHA, "ana-1", "heartbeat", "HACK-002", now=T0 + 30, allowed=None)
    expect(out.returncode == 0, "the receiver's next write from her own machine: expected: exit 0, got: %d %s" % (out.returncode, out.stderr[-400:]))
    out = uak(r, f.worktrees[1], BETA, "ana-1", "heartbeat", "HACK-002", now=T0 + 40, allowed=None)
    expect(out.returncode == 3 and refusal("ana-1", 0, 30, a, b) in out.stderr, "the giver's machine is the other one for the receiver's name: %d %s" % (out.returncode, out.stderr[-400:]))
    # The worktree is not on the machine that hands over (a teammate will add it on theirs): nothing moves.
    claim(r, f, 0, ALPHA, "dana-1", "HACK-001", T0 + 50)
    uak(r, f.worktrees[0], ALPHA, "dana-1", "release", "HACK-001", now=T0 + 55)
    claim(r, f, 2, GAMMA, "carol-1", "HACK-003", T0 + 60)
    r.g(f.clones[2], "worktree", "remove", "--force", f.worktrees[2])
    expect(not f.worktrees[2].exists(), "the worktree is gone from this machine")
    uak(r, f.clones[2], GAMMA, "carol-1", "handover", "HACK-003", "--to", "dana-1", now=T0 + 70)
    expect(value(agent_file(f, "dana-1"), "Machine") == a, "a handover with no worktree here leaves Machine: %s" % agent_file(f, "dana-1"))
    uak(r, f.worktrees[0], ALPHA, "dana-1", "heartbeat", "HACK-003", now=T0 + 80)
    return "two handovers, with and without a worktree, moved no machine"


def a_handover_to_an_agent_live_elsewhere_refuses_her_nowhere(r):
    """The first review's reproduction: ana-1 is at work on ALPHA (her last write 5 s ago, no task held: one identity
    holds one live task); bob-1, on BETA, hands HACK-002 over to her from his task worktree (which is on BETA, as a
    giver's always is). Her two lines stay hers, and her next writes on ALPHA pass."""
    f = r.fixture("m-handover-live", paths=TASKS, count=2)
    a = number(r, ALPHA)
    claim(r, f, 0, ALPHA, "ana-1", "HACK-001", T0)
    claim(r, f, 1, BETA, "bob-1", "HACK-002", T0 + 10)
    uak(r, f.worktrees[0], ALPHA, "ana-1", "release", "HACK-001", now=T0 + 15)
    (f.worktrees[1] / ".uak-env").write_text("UAK_AGENT=bob-1\nUAK_TASK=HACK-002\n", encoding="utf-8")
    uak(r, f.worktrees[1], BETA, "", "handover", "HACK-002", "--to", "ana-1", now=T0 + 20)
    expect("UAK_AGENT=ana-1\n" in (f.worktrees[1] / ".uak-env").read_text(encoding="utf-8"), "the giver's worktree names the receiver (what the first code read as her machine)")
    text = agent_file(f, "ana-1")
    expect(value(text, "Machine") == a and value(text, "Machine-Seen") == str(T0 + 15), "the handover left the receiver's lines: expected: Machine %s, Machine-Seen %d, got:\n%s" % (a, T0 + 15, text))
    for n, args in enumerate((["heartbeat", "HACK-002"], ["log", "HACK-002", "going on from my machine"])):
        out = uak(r, f.worktrees[0], ALPHA, "ana-1", *args, now=T0 + 30 + n, allowed=None)
        expect(out.returncode == 0 and "another machine" not in out.stderr, "the receiver, live on her machine, after the handover: expected: %s passes, got: %d %s" % (args, out.returncode, out.stderr[-400:]))
    text = agent_file(f, "ana-1")
    expect(value(text, "Machine") == a and value(text, "Machine-Seen") == str(T0 + 31), "her own writes set her lines: %s" % text)
    return "the receiver wrote twice from her machine right after the handover"


def each_way_out_printed_works_where_it_is_printed(r):
    """The refusal names only ways out that work to the letter from where the command ran, and this case runs each. In
    the main checkout: the prefix it prints. In a task worktree (.uak-env names the agent and wins over the shell, so a
    prefix changes nothing): `wt new` with the name it prints. In both: the minutes it says to wait."""
    f = r.fixture("m-way-out", paths=TASKS, count=2)
    a, b = number(r, ALPHA), number(r, BETA)
    claim(r, f, 0, ALPHA, "ana-1", "HACK-001", T0)
    args = ["claim", "HACK-002", "--branch", f.branches[1], "--worktree", f.worktrees[1].as_posix(), "--next", "the next exact step"]
    out = uak(r, f.clones[1], BETA, "ana-1", *args, now=T0 + 600, allowed=None)
    expect(out.returncode == 3 and refusal("ana-1", 10, 20, a, b) in out.stderr, "in the main checkout: expected: %s\ngot: %d %s" % (refusal("ana-1", 10, 20, a, b), out.returncode, out.stderr[-700:]))
    expect("uak.name" not in out.stderr and "wt new" not in out.stderr, "only the way out that fits the main checkout: %s" % out.stderr[-700:])
    found = re.findall(r"put UAK_AGENT=([A-Za-z0-9_.-]+) in front of the command", out.stderr)
    expect(found == ["ana-1-2"], "the prefix printed: %r" % found)
    uak(r, f.clones[1], BETA, found[0], *args, now=T0 + 601)
    expect("Owner: ana-1-2" in f.show("claims/HACK-002.md"), "the same command with the prefix printed took the task: %s" % f.show("claims/HACK-002.md")[:300])
    # A task worktree: its .uak-env names ana-1. The prefix is taken away by the engine, so the sentence does not offer it.
    (f.worktrees[1] / ".uak-env").write_text("UAK_AGENT=ana-1\nUAK_TASK=HACK-001\n", encoding="utf-8")
    out = uak(r, f.worktrees[1], BETA, "ana-1-9", "heartbeat", "HACK-001", now=T0 + 660, allowed=None)
    said = refusal("ana-1", 11, 19, a, b, worktree=True, free=3)
    expect("uak: using UAK_AGENT=ana-1 from .uak-env (the shell had ana-1-9)" in out.stderr, "the worktree's name wins over a prefix: %s" % out.stderr[-700:])
    expect(out.returncode == 3 and said in out.stderr, "in a task worktree: expected: %s\ngot: %d %s" % (said, out.returncode, out.stderr[-700:]))
    expect("put UAK_AGENT=" not in out.stderr and "uak.name" not in out.stderr, "no way out that fails here: %s" % out.stderr[-700:])
    found = re.findall(r"bash \.uak/bin/wt new ID --agent ([A-Za-z0-9_.-]+) \(ID: a free task\)", out.stderr)
    expect(found == ["ana-1-3"], "the name printed is the first one free on claims (ana-1-2 exists): %r" % found)
    made = r.run([r.bash, "-c", AS_MACHINE, "_", host_dir(r, BETA).as_posix(), "bash", ".uak/bin/wt", "new", "HACK-003", "--agent", found[0]],
                 cwd=f.worktrees[1], allowed=None, env=machine_env(r, BETA, "", T0 + 661))
    expect(made.returncode == 0 and "Owner: ana-1-3" in f.show("claims/HACK-003.md"), "wt new as printed, run in that worktree: expected: exit 0 and the task taken, got: %d %s" % (made.returncode, (made.stdout + made.stderr)[-700:]))
    # The wait printed is true: 19 min from T0 + 660 is T0 + 1800. One second before it is still refused; then it passes.
    out = uak(r, f.worktrees[1], BETA, "", "heartbeat", "HACK-001", now=T0 + 660 + 19 * 60 - 1, allowed=None)
    expect(out.returncode == 3 and refusal("ana-1", 29, 1, a, b, worktree=True, free=4) in out.stderr, "one second before the wait ends: %d %s" % (out.returncode, out.stderr[-700:]))
    uak(r, f.worktrees[1], BETA, "", "heartbeat", "HACK-001", now=T0 + 660 + 19 * 60)
    expect(value(agent_file(f, "ana-1"), "Machine") == b, "after the wait printed the same command passed: %s" % agent_file(f, "ana-1"))
    return "prefix ran in the main checkout, wt new ran in a worktree, the wait was exact"


def the_wait_printed_is_true_under_clock_skew(r):
    """The other machine's clock is 5 min ahead: its stamp is 5 min in this machine's future. Seen "0 min ago", and
    the wait is the window plus the skew (35 min, not 30): one second before it the name is still refused, then it
    passes. A stamp one window or more ahead is not "seen" (a wrong clock must not hold a name for hours)."""
    f = r.fixture("m-skew", paths=TASKS, count=2)
    a, b = number(r, ALPHA), number(r, BETA)
    claim(r, f, 0, ALPHA, "ana-1", "HACK-001", T0 + 300)
    out = uak(r, f.clones[1], BETA, "ana-1", "heartbeat", "HACK-001", now=T0, allowed=None)
    expect(out.returncode == 3 and refusal("ana-1", 0, 35, a, b) in out.stderr, "a stamp 5 min ahead: expected: seen 0 min ago, wait 35 min, got: %d %s" % (out.returncode, out.stderr[-500:]))
    out = uak(r, f.clones[1], BETA, "ana-1", "heartbeat", "HACK-001", now=T0 + 35 * 60 - 1, allowed=None)
    expect(out.returncode == 3 and refusal("ana-1", 29, 1, a, b) in out.stderr, "one second before the 35 min end: %d %s" % (out.returncode, out.stderr[-500:]))
    uak(r, f.clones[1], BETA, "ana-1", "heartbeat", "HACK-001", now=T0 + 35 * 60)
    expect(value(agent_file(f, "ana-1"), "Machine-Seen") == str(T0 + 2100), "after the wait printed the write passed: %s" % agent_file(f, "ana-1"))
    # ALPHA, T0 + 2100 its stamp to beat: 1799 s behind it the stamp is inside one window ahead (refused, 60 min: the
    # window and the skew); 1800 s behind it the stamp is a whole window ahead and is ignored.
    out = uak(r, f.worktrees[0], ALPHA, "ana-1", "heartbeat", "HACK-001", now=T0 + 2100 - 1799, allowed=None)
    expect(out.returncode == 3 and refusal("ana-1", 0, 60, b, a) in out.stderr, "a stamp 1799 s ahead: expected: seen 0 min ago, wait 60 min, got: %d %s" % (out.returncode, out.stderr[-500:]))
    out = uak(r, f.worktrees[0], ALPHA, "ana-1", "heartbeat", "HACK-001", now=T0 + 2100 - 1800, allowed=None)
    expect(out.returncode == 0, "a stamp a whole window ahead is ignored: expected: exit 0, got: %d %s" % (out.returncode, out.stderr[-500:]))
    text = agent_file(f, "ana-1")
    expect(value(text, "Machine") == a and value(text, "Machine-Seen") == str(T0 + 300), "and that write set the lines: %s" % text)
    return "35 min for a stamp 5 min ahead, exact to the second; a stamp 1800 s ahead ignored"


def the_same_machine_is_never_refused(r):
    """One machine is one host name: another checkout of it, another session and a later process pass, and so does the
    same checkout after its machine was renamed (it remembers the numbers it ran as, in its own git dir, never on claims)."""
    f = r.fixture("m-same", paths=TASKS, count=2)
    a = number(r, ALPHA)
    claim(r, f, 0, ALPHA, "ana-1", "HACK-001", T0)
    # The two lines are on claims after a write from a person's machine, each once, last in the file
    # (scripts/claims_diff.py leaves exactly these two shapes out of its comparison: here is where they are held).
    text = agent_file(f, "ana-1")
    expect(text.endswith("\nMachine: %s\nMachine-Seen: %d\n" % (a, T0)) and text.count("Machine") == 2,
           "a write from a developer machine: expected: the file to end with Machine: %s and Machine-Seen: %d, got:\n%s" % (a, T0, text))
    uak(r, f.clones[1], ALPHA, "ana-1", "heartbeat", "HACK-001", now=T0 + 3)
    uak(r, f.clones[1], ALPHA, "ana-1", "log", "HACK-001", "from a second checkout", now=T0 + 6, UAK_SESSION="another-session")
    expect(value(agent_file(f, "ana-1"), "Machine") == a, "one machine, one number: %s" % agent_file(f, "ana-1"))
    # Renamed (a laptop that takes its name from the network it joins): the same checkout, another host name.
    renamed = number(r, "renamedxq")
    uak(r, f.worktrees[0], "renamedxq", "ana-1", "heartbeat", "HACK-001", now=T0 + 60)
    expect(value(agent_file(f, "ana-1"), "Machine") == renamed, "the renamed machine writes its new number: %s" % agent_file(f, "ana-1"))
    memory = f.clones[0] / ".git" / "uak-machine"
    expect(memory.is_file(), "the checkout's own memory of its machine numbers: %s" % memory)
    lines = memory.read_text(encoding="utf-8").splitlines()
    expect(lines == ["%s %s" % (a, ALPHA), "%s renamedxq" % renamed], "one line per host name this checkout ran as: %r" % lines)
    # The other checkout never ran under the new name: for it the name is on another machine, as for any other machine.
    out = uak(r, f.clones[1], ALPHA, "ana-1", "heartbeat", "HACK-001", now=T0 + 70, allowed=None)
    expect(out.returncode == 3 and "active on another machine" in out.stderr, "a checkout that never was that machine: %d %s" % (out.returncode, out.stderr[-300:]))
    expect(not [p for p in f.files(".") if "uak-machine" in p], "the memory is local, never on claims")
    # A damaged memory, and a Machine line that is not a number, refuse nobody and break nothing.
    memory.write_text("not a number\n\n%s\n99999999999999999999 x\n" % ("7" * 40), encoding="utf-8")
    uak(r, f.worktrees[0], "renamedxq", "ana-1", "heartbeat", "HACK-001", now=T0 + 80)
    # A record that says a machine without a time, or with words for either, was not "seen": the write passes and
    # leaves both lines whole. A time with a leading zero is still a time (never read as octal): refused, not broken.
    for n, (old, new) in enumerate(((r"Machine-Seen: [0-9]+\n", ""), (r"Machine-Seen: [0-9]+", "Machine-Seen: soon"),
                                    (r"Machine: [0-9]+", "Machine: elsewhere"), (r"Machine: [0-9]+", "Machine: 1234567"))):
        now = T0 + 100 + 10 * n
        # The machine that wrote last writes again, its record is damaged, and the OTHER machine writes 5 s later.
        sides = [(f.worktrees[0], "renamedxq", renamed), (f.clones[1], ALPHA, a)]
        (here, host, mine), (there, other_host, theirs) = sides[n % 2], sides[1 - n % 2]
        uak(r, here, host, "ana-1", "heartbeat", "HACK-001", now=now)
        expect(agent_file(f, "ana-1").endswith("\nMachine: %s\nMachine-Seen: %d\n" % (mine, now)), "row %d starts whole: %s" % (n, agent_file(f, "ana-1")))
        rewrite(r, f, "ana-1", lambda text: re.sub(old, new, text))
        expect(not re.search(r"(?m)^Machine: %s\nMachine-Seen: [0-9]+$" % mine, agent_file(f, "ana-1")), "the record is damaged for this row: %s" % agent_file(f, "ana-1"))
        uak(r, there, other_host, "ana-1", "heartbeat", "HACK-001", now=now + 5)
        text = agent_file(f, "ana-1")
        expect(text.endswith("\nMachine: %s\nMachine-Seen: %d\n" % (theirs, now + 5)) and text.count("Machine") == 2, "row %d: the next write leaves both lines whole: %s" % (n, text))
    rewrite(r, f, "ana-1", lambda text: re.sub(r"Machine-Seen: ([0-9]+)", r"Machine-Seen: 0\1", text))
    out = uak(r, f.worktrees[0], "otherxq", "ana-1", "heartbeat", "HACK-001", now=T0 + 138, HOSTNAME="otherxq", allowed=None)
    expect(out.returncode == 0, "the same checkout under a third name passes: %d %s" % (out.returncode, out.stderr[-300:]))
    rewrite(r, f, "ana-1", lambda text: re.sub(r"Machine-Seen: ([0-9]+)", "Machine-Seen: 0%d" % (T0 + 138), text))
    out = uak(r, f.clones[1], ALPHA, "ana-1", "heartbeat", "HACK-001", now=T0 + 198, allowed=None)
    expect(out.returncode == 3 and "(seen 1 min ago)" in out.stderr and "wait 29 min" in out.stderr, "a time written with a leading zero: expected: refused, seen 1 min ago, got: %d %s" % (out.returncode, out.stderr[-400:]))
    return "a second checkout, another session and a renamed machine pass"


def ci_runners_and_service_names_are_never_refused(r):
    """Every CI run is a new host name: a runner (CI or GITHUB_ACTIONS = true) is never refused and never becomes the
    machine of a name. `scheduler` and `github` are exempt only for the writes the kit itself makes under them (the
    tick, with or without an identity, and the forge events of `pr-sync`); any other write under them, and the same
    commands under a near name, are refused like any other name."""
    f = r.fixture("m-ci", paths=TASKS, count=3)
    a = number(r, ALPHA)
    claim(r, f, 0, ALPHA, "ana-1", "HACK-001", T0)
    for n, var in enumerate(("CI", "GITHUB_ACTIONS")):
        uak(r, f.clones[1], "runner%dxq" % n, "ana-1", "heartbeat", "HACK-001", now=T0 + 10 + n, **{var: "true"})
        text = agent_file(f, "ana-1")
        expect(value(text, "Machine") == a and value(text, "Machine-Seen") == str(T0), "%s=true: the runner left the name's machine as it was: %s" % (var, text))
    uak(r, f.worktrees[0], ALPHA, "ana-1", "heartbeat", "HACK-001", now=T0 + 20)
    # A name that only ever wrote from runners has no Machine line at all; the same commands from a person's machine
    # write both (so the lines' absence under CI is the runner's doing, not a write that records nothing).
    g = r.fixture("m-ci-only", paths=TASKS, count=2)
    claim(r, g, 0, "runner0xq", "bot-1", "HACK-001", T0, CI="true")
    uak(r, g.worktrees[0], "runner1xq", "bot-1", "heartbeat", "HACK-001", now=T0 + 5, GITHUB_ACTIONS="true")
    text = agent_file(g, "bot-1")
    expect(value(text, "Events") == "2" and "Machine" not in text, "two writes from runners: expected: 2 events and no Machine line, got:\n%s" % text)
    expect(not (g.clones[0] / ".git" / "uak-machine").exists(), "a runner asks no host name and keeps no memory")
    claim(r, g, 1, ALPHA, "dev-1", "HACK-002", T0 + 10)
    text = agent_file(g, "dev-1")
    expect(value(text, "Machine") == a and value(text, "Machine-Seen") == str(T0 + 10), "the same claim from a developer machine writes both lines: %s" % text)
    # CI must say true: any other value is a person's machine.
    uak(r, g.clones[0], BETA, "dev-1", "heartbeat", "HACK-002", now=T0 + 20, allowed=(3,), CI="false", GITHUB_ACTIONS="0")
    b = number(r, BETA)

    def first_machine_claims(fx, clone, name, task, now):
        """`name` takes `task` on ALPHA in a new worktree of `clone` (a checkout remembers the machines it ran as, so
        the first machine's writes all come from one clone and the second machine's from another)."""
        wt = fx.base / ("wt-" + name)
        r.g(clone, "worktree", "add", "-q", "-b", "task/" + name, wt, "main")
        uak(r, wt, ALPHA, name, "claim", task, "--branch", "task/" + name, "--worktree", wt.as_posix(), "--next", "a step", now=now)
        expect(value(agent_file(fx, name), "Machine") == a, "a write as %s records its machine like any name: %s" % (name, agent_file(fx, name)))
        return wt
    # pr-sync writes only when the forge says something: a stand-in `gh` (as test_v51 makes it) reports one failed check.
    events, gh = r.scratch / "m-ci-gh-events.txt", r.scratch / "m-ci-gh"
    events.write_text("check\tunit|https://example.invalid/runs/1\t#7 CI failed: unit\n", encoding="utf-8")
    gh.write_text("#!/usr/bin/env bash\n[ \"$1 $2\" = \"pr view\" ] || exit 1\ncat '%s'\n" % events, encoding="utf-8")
    gh.chmod(0o755)
    for n, (name, own) in enumerate((("scheduler", ("tick", "pr-sync")), ("github", ("pr-sync",)))):
        task = "HACK-00%d" % (n + 2)
        wt = first_machine_claims(f, f.clones[0], name, task, T0 + 30)
        for cmd in own:
            out = uak(r, f.clones[1], BETA, name, cmd, now=T0 + 40, allowed=None, UAK_GH=str(gh))
            expect(cmd != "pr-sync" or "PR_SYNC: HACK-" in out.stdout, "pr-sync reached its write: %s" % (out.stdout + out.stderr)[-300:])
            expect(out.returncode == 0, "the kit's own write as %s from a second machine: expected: %s exits 0, got: %d %s" % (name, cmd, out.returncode, out.stderr[-400:]))
        text = agent_file(f, name)
        expect(value(text, "Machine") == a and value(text, "Machine-Seen") == str(T0 + 30), "the kit's own writes leave the name's machine as it was: %s" % text)
        out = uak(r, f.clones[1], BETA, name, "heartbeat", task, now=T0 + 41, allowed=None)
        expect(out.returncode == 3 and refusal(name, 0, 30, a, b) in out.stderr, "any other write as %s from a second machine: expected: refused, got: %d %s" % (name, out.returncode, out.stderr[-400:]))
        uak(r, wt, ALPHA, name, "heartbeat", task, now=T0 + 50)
    # The tick with no identity runs as `scheduler`: anywhere.
    out = uak(r, f.clones[1], BETA, "", "tick", now=T0 + 51, allowed=None)
    expect(out.returncode == 0, "a tick with no identity on a second machine: %d %s" % (out.returncode, out.stderr[-400:]))
    # A claim, a done and a review as `scheduler` from the second machine: refused like any other name.
    for args in (["claim", "HACK-004", "--branch", f.branches[1], "--worktree", f.worktrees[1].as_posix(), "--next", "a step"],
                 ["done", "HACK-001", "--pr", "none", "--evidence", "ran it"], ["review", "HACK-001", "--start"]):
        out = uak(r, f.clones[1], BETA, "scheduler", *args, now=T0 + 52, allowed=None)
        expect(out.returncode == 3 and refusal("scheduler", 0, 30, a, b) in out.stderr, "%s as scheduler from a second machine: expected: refused, got: %d %s" % (args[0], out.returncode, out.stderr[-400:]))
    # A near name is never exempt, not even for the tick (g: its first clone only ever ran as a runner).
    for n, (name, cmds) in enumerate((("scheduler-2", ("tick",)), ("sam-1", ("tick", "pr-sync")))):
        first_machine_claims(g, g.clones[1], name, "HACK-00%d" % (n + 3), T0 + 60)
        for cmd in cmds:
            out = uak(r, g.clones[0], BETA, name, cmd, now=T0 + 70, allowed=None, UAK_GH=str(gh))
            expect(out.returncode == 3 and refusal(name, 0, 30, a, b) in out.stderr, "a near name: expected: %s as %s refused, got: %d %s" % (cmd, name, out.returncode, out.stderr[-400:]))
    return "two runners passed; scheduler and github pass only for the tick and pr-sync"


def two_machines_at_once_leave_one_winner(r):
    """Two machines take a free name in the same moment: the second one's push is rejected, it reads claims again and
    is refused. Made certain here: the second machine's `hostname` waits until the first machine's claim is on claims."""
    f = r.fixture("m-race", paths=TASKS, count=2)
    a, b = number(r, ALPHA), number(r, BETA)
    reached, go = r.scratch / "m-race-reached", r.scratch / "m-race-go"
    slow = host_dir(r, BETA, ': > "$UAK_TEST_REACHED"; i=0; while [ ! -e "$UAK_TEST_GO" ] && [ "$i" -lt 600 ]; do sleep 0.1; i=$((i + 1)); done')
    box = {}

    def second():
        box["out"] = claim(r, f, 1, BETA, "ana-1", "HACK-002", T0, allowed=None, stand_in=slow,
                           UAK_TEST_REACHED=reached.as_posix(), UAK_TEST_GO=go.as_posix())
    t = threading.Thread(target=second)
    t.start()
    try:
        for _ in range(600):
            if reached.exists() or not t.is_alive():
                break
            time.sleep(0.1)
        expect(reached.exists(), "the second machine reached its host name inside the transaction: %s" % box.get("out"))
        first = claim(r, f, 0, ALPHA, "ana-1", "HACK-001", T0, allowed=None)
    finally:
        go.write_text("", encoding="utf-8")
        t.join(120)
    out = box["out"]
    expect(first.returncode == 0, "the first machine wins: %d %s" % (first.returncode, first.stderr[-300:]))
    expect("RETRY claim HACK-002" in out.stderr, "the second machine's push was rejected and it read claims again: %s" % out.stderr[-500:])
    expect(out.returncode == 3 and refusal("ana-1", 0, 30, a, b) in out.stderr, "the second machine loses: %d %s" % (out.returncode, out.stderr[-500:]))
    claims = [p for p in f.files("claims/") if p.endswith(".md")]
    expect(claims == ["claims/HACK-001.md"], "exactly one winner on claims: %r" % claims)
    text = agent_file(f, "ana-1")
    expect(value(text, "Machine") == a and value(text, "Events") == "1", "the name is the first machine's, with one event: %s" % text)
    return "one winner; the loser was refused on its second attempt"


def traced(r, cwd, args, env, shims, stand_in):
    """The processes of one uak call by id, read as test_gate_scope reads a trace (every program through a traced shim)."""
    fd, name = tempfile.mkstemp(prefix="machine-trace-", dir=str(r.scratch))
    os.close(fd)
    script = ('exec 9>>"$1"; d=$(cygpath -u "$2" 2>/dev/null) || d=$2; PATH="$d:$PATH"; export PATH; shift 2; '
              "exec env BASH_XTRACEFD=9 'PS4=+$BASHPID ' SHELLOPTS=xtrace \"$@\"")
    out = r.run([r.bash, "-c", AS_MACHINE, "_", stand_in.as_posix(), "bash", "-c", script, "_", Path(name).as_posix(), shims.as_posix(),
                 "bash", ".uak/bin/uak"] + args, cwd=cwd, env=env, allowed=None)
    expect(out.returncode == 0, "uak %s under the trace: %d %s" % (args, out.returncode, out.stderr[-300:]))
    names = trace_pids(Path(name).read_text(encoding="utf-8", errors="replace"))
    expect(names, "the trace counted nothing")
    return names


def a_write_pays_for_the_host_name_once_per_checkout(r):
    """The cost: the host name is asked once per checkout and host name (hostname and cksum, kept in the git dir), not
    once per transaction, and a refusal asks it once. Counted two ways: the stand-in `hostname` logs each call (every
    platform), and the processes of a heartbeat that knows its machine against one that must ask (bash 4+)."""
    from test_claims_perf import shims
    f = r.fixture("m-cost", paths=TASKS, count=2)
    log, log_b = r.scratch / "m-cost-calls", r.scratch / "m-cost-calls-b"
    counted = host_dir(r, ALPHA, 'printf "x\\n" >> "$UAK_TEST_CALLS"')
    counted_b = host_dir(r, BETA, 'printf "x\\n" >> "$UAK_TEST_CALLS"')
    calls = lambda p: len(p.read_text(encoding="utf-8").splitlines()) if p.exists() else 0
    claim(r, f, 0, ALPHA, "ana-1", "HACK-001", T0, stand_in=counted, UAK_TEST_CALLS=log.as_posix())
    expect(calls(log) == 1, "the first write of a checkout: expected: 1 hostname call, got: %d" % calls(log))
    for n, args in enumerate((["heartbeat", "HACK-001"], ["log", "HACK-001", "a line"], ["checkpoint", "HACK-001", "--next", "go on"])):
        uak(r, f.worktrees[0], ALPHA, "ana-1", *args, now=T0 + 10 + n, stand_in=counted, UAK_TEST_CALLS=log.as_posix(), allowed=None)
    uak(r, f.worktrees[0], ALPHA, "ana-1", "status", now=T0 + 20, stand_in=counted, UAK_TEST_CALLS=log.as_posix())
    expect(calls(log) == 1, "later writes and reads of the checkout: expected: no more hostname call, got: %d in all" % calls(log))
    out = uak(r, f.clones[1], BETA, "ana-1", "heartbeat", "HACK-001", now=T0 + 30, stand_in=counted_b, UAK_TEST_CALLS=log_b.as_posix(), allowed=None)
    expect(out.returncode == 3 and calls(log_b) == 1, "a refusal: expected: exit 3 after 1 hostname call, got: %d after %d" % (out.returncode, calls(log_b)))
    # A name with no machine on claims yet, or seen long ago, is checked with no process: nothing to compare.
    uak(r, f.clones[1], BETA, "ana-1", "status", now=T0 + 31, stand_in=counted_b, UAK_TEST_CALLS=log_b.as_posix())
    expect(calls(log_b) == 1, "a read asks nothing: %d" % calls(log_b))
    if bash_major(r) < 4:
        return "1 hostname call per checkout; processes not counted on bash %d (no $BASHPID)" % bash_major(r)
    with LOCK:
        sh = shims(r)
    env = machine_env(r, ALPHA, "ana-1", T0 + 40, stand_in=counted, UAK_TEST_CALLS=log.as_posix())
    memory = f.clones[0] / ".git" / "uak-machine"

    def measure(cold):
        best = 0
        for _ in range(3):
            if cold:
                memory.unlink()
            best = max(best, len(traced(r, f.worktrees[0], ["heartbeat", "HACK-001"], env, sh, counted)))
        return best
    warm, cold = measure(False), measure(True)
    expect(calls(log) == 4, "three heartbeats that had to ask: expected: 4 hostname calls in all, got: %d" % calls(log))
    expect(1 <= cold - warm <= 4, "asking the host name: expected: 1 to 4 processes more than a heartbeat that knows it (%d), got: %d" % (warm, cold))
    return "1 hostname call per checkout; a heartbeat starts %d processes, %d when it must ask" % (warm, cold)


TESTS = [a_second_machine_is_refused_while_active, it_passes_after_the_window, a_human_name_is_never_refused,
         handover_moves_the_machine, the_same_machine_is_never_refused, ci_runners_and_service_names_are_never_refused,
         two_machines_at_once_leave_one_winner, a_write_pays_for_the_host_name_once_per_checkout,
         a_handover_to_an_agent_live_elsewhere_refuses_her_nowhere, each_way_out_printed_works_where_it_is_printed,
         the_wait_printed_is_true_under_clock_skew]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--jobs", type=int, default=3)
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="uak-one-machine-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))

        def one(test):
            started = time.monotonic()
            try:
                note = test(runner)
                return test.__name__, True, "%s, %.2fs" % (note, time.monotonic() - started)
            except Exception as exc:  # noqa: BLE001
                return test.__name__, False, str(exc)[:2500]
        selected = [t for t in TESTS if not args.case or t.__name__ in args.case]
        with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as pool:
            results = list(pool.map(one, selected))
    for name, ok, info in results:
        print(("PASS " if ok else "FAIL ") + name + " (" + info + ")")
    passed = sum(1 for _, ok, _ in results if ok)
    print("IDENTITY_ONE_MACHINE_RESULT %s passed=%d failed=%d" % ("PASS" if passed == len(results) else "FAIL", passed, len(results) - passed))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
