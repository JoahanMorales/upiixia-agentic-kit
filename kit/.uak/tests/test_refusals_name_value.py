#!/usr/bin/env python3
"""UAK-264: three refusals that did not say what they refused (harvest of v6.13.0, 2026-12-03). An identity the kit
would not take, a `done` after the claim's lease ran out, and a first claim in a project whose plan reaches agents
only through main. Each says what was refused, why, and the one next step. Who may do what is NOT changed: every
case of the tables below has the exit code and result code it had before (the numbers were taken from the kit of
main). Real Git, local bare remote, separate processes."""
import argparse
import concurrent.futures
import json
import re
import tempfile
import time
from pathlib import Path

from test_hack import Runner, expect, resolve_binary
import test_review_merge as rm


def uak(f, env, *args, cwd=None, json_out=False):
    """One uak call from the first clone with exactly this identity environment (an empty value clears it)."""
    e = {"UAK_AGENT": "", "UAK_HUMAN": "", "UAK_NOW": "1000020", "UAK_REVIEW_MODE": "claims"}
    e.update(env)
    cmd = [f.r.bash, ".uak/bin/uak"] + (["--json"] if json_out else []) + list(map(str, args))
    return f.r.run(cmd, cwd=cwd or f.clones[0], env=e, allowed=None)


def code_of(res):
    """The result code of a --json call, and its exit code."""
    doc = json.loads(res.stdout.strip().splitlines()[-1])
    return res.returncode, doc.get("code")


def an_invalid_identity_shows_the_value_and_source(r):
    f = rm.fixture(r, "n264-identity", count=1)
    f.r.g(f.clones[0], "config", "--unset-all", "uak.agent", allowed=(0, 5))
    # value and source, per source; a refusal is exit 2 with code invalid-identity-less die (the same as before)
    table = [
        ("UAK_AGENT", {"UAK_AGENT": "bad name"}, '"bad name"'),
        ("UAK_HUMAN", {"UAK_HUMAN": "ana maria"}, '"ana maria"'),
        ("UAK_AGENT", {"UAK_AGENT": "tab\there"}, '"tab?here"'),
        ("UAK_AGENT", {"UAK_AGENT": "x y" + "z" * 60}, '"x y' + "z" * 37 + '..."'),
    ]
    for source, env, shown in table:
        for cmd in (["status"], ["claim", "HACK-001", "--branch", "task/x", "--worktree", "/nonexistent"]):
            res = uak(f, env, *cmd)
            expect(res.returncode == 2 and "Identity: use letters, digits, dot, dash or underscore." in res.stderr,
                   "the words that were: " + res.stdout + res.stderr)
            expect(shown in res.stderr and source in res.stderr, "value %s and source %s: %s" % (shown, source, res.stderr))
    # a long value is cut at 40 shown characters
    cut = uak(f, {"UAK_AGENT": "x y" + "z" * 60}, "status")
    expect('"x y' + "z" * 37 + '..." (cut at 40)' in cut.stderr, "cut at 40: " + cut.stderr)
    # git config: no env identity at all
    f.r.g(f.clones[0], "config", "uak.agent", "from config")
    res = uak(f, {}, "claim", "HACK-001", "--branch", "task/x", "--worktree", "/nonexistent")
    expect(res.returncode == 2 and '"from config"' in res.stderr and "uak.agent" in res.stderr, res.stderr)
    # what is not changed: a valid identity works; no identity keeps its own refusal; same exit and result codes
    ok = uak(f, {"UAK_AGENT": "fine.name_1-x"}, "status")
    expect(ok.returncode == 0, ok.stdout + ok.stderr)
    f.r.g(f.clones[0], "config", "--unset-all", "uak.agent")
    none = uak(f, {}, "claim", "HACK-001", "--branch", "task/x", "--worktree", "/nonexistent", json_out=True)
    expect(code_of(none) == (2, "no-identity"), "no-identity unchanged: " + none.stdout + none.stderr)
    bad = uak(f, {"UAK_AGENT": "bad name"}, "claim", "HACK-001", "--branch", "task/x", "--worktree", "/nonexistent", json_out=True)
    expect(code_of(bad) == (2, "error"), "result code of an invalid identity is unchanged: " + bad.stdout + bad.stderr)
    return {"identity": "value and source"}


def lease_case(r, name):
    """HACK-001 claimed by agent-1, its lease ran out (20 h later). Returns the fixture and the later time."""
    f = rm.fixture(r, name, count=2)
    f.claim(0, "HACK-001", now=1000000)
    return f, 1000000 + 20 * 3600


def release_expired(f, by, later):
    st = rm.actor(f, by, "status", "--task", "HACK-001", "--summary", now=later)
    token = re.search(r"Read-token: (\S+)", st.stdout).group(1)
    return rm.actor(f, by, "release", "HACK-001", "--expired", "--read-summary", token, now=later + 1, allowed=None)


def an_expired_claim_says_it_expired(r):
    # 1. another identity released it after the lease ended: done and log say so, when, and how to take it again
    f, later = lease_case(r, "n264-expired")
    gone = release_expired(f, "bob-1", later)
    expect(gone.returncode == 0, gone.stdout + gone.stderr)
    for cmd in (["done", "HACK-001", "--pr", "https://example.test/pull/1", "--evidence", "x"], ["log", "HACK-001", "--text", "x"]):
        res = f.hack(0, *cmd, now=later + 1200, allowed=None)
        err = res.stderr
        expect(res.returncode == 3 and "HACK-001 has no active claim; do not modify someone else's work." in err, "words that were: " + err)
        expect("bob-1 released it 19 min ago" in err and "your lease ended" in err, "says it expired and when: " + err)
        expect("UAK_AGENT=agent-1 bash .uak/bin/uak claim HACK-001 --branch task/agent-1 --worktree " in err, "the way on: " + err)
    # the printed command works as printed
    cmdline = [l for l in err.splitlines() if "uak claim HACK-001" in l][-1]
    command = cmdline[cmdline.index("UAK_AGENT=agent-1 bash"):]
    # the line is for a shell (a path with a space or an accent is quoted for bash): run it with bash, as a person pastes it
    again = f.r.run([f.r.bash, "-c", command], cwd=f.worktrees[0], env={"UAK_NOW": str(later + 1300), "UAK_REMOTE": "origin"}, allowed=None)
    expect(again.returncode == 0, "the claim command it names: " + again.stdout + again.stderr)

    # 2. the table: the same exit and result codes as before, and no word about a lease where none ended
    g, later = lease_case(r, "n264-expired-table")
    codes = {}
    # never claimed task: HACK-002 by agent-1
    never = g.hack(0, "log", "HACK-002", "--text", "x", now=later, allowed=None)
    # released by the owner itself: nothing expired
    g.hack(0, "release", "HACK-001", now=1000100)
    self_rel = g.hack(0, "log", "HACK-001", "--text", "x", now=1000200, allowed=None)
    # taken by another identity afterwards (its claim file exists): not the owner
    g.hack(1, "claim", "HACK-001", "--branch", g.branches[1], "--worktree", g.worktrees[1], now=1000300)
    taken = g.hack(0, "log", "HACK-001", "--text", "x", now=1000400, allowed=None)
    table = [("never claimed", never, 3, "no-claim", "has no active claim"),
             ("released by its owner", self_rel, 3, "no-claim", "has no active claim"),
             ("taken by someone else", taken, 3, "not-owner", "belongs to agent-2")]
    for label, res, rc, code, words in table:
        expect(res.returncode == rc and words in res.stderr, "%s: %s" % (label, res.stderr))
        expect("lease" not in res.stderr.lower() and "released it" not in res.stderr, "%s says nothing about a lease: %s" % (label, res.stderr))
        codes[label] = rc
    # the result codes, by --json, of the same cases
    j1 = g.r.run([g.r.bash, ".uak/bin/uak", "--json", "log", "HACK-002", "--text", "x"], cwd=g.worktrees[0], env={"UAK_AGENT": "agent-1", "UAK_NOW": "1000500", "UAK_REMOTE": "origin"}, allowed=None)
    j2 = g.r.run([g.r.bash, ".uak/bin/uak", "--json", "log", "HACK-001", "--text", "x"], cwd=g.worktrees[0], env={"UAK_AGENT": "agent-1", "UAK_NOW": "1000500", "UAK_REMOTE": "origin"}, allowed=None)
    expect(code_of(j1) == (3, "no-claim") and code_of(j2) == (3, "not-owner"), j1.stdout + j2.stdout)
    # and the expired case itself keeps its codes
    h, later = lease_case(r, "n264-expired-json")
    release_expired(h, "bob-1", later)
    j3 = h.r.run([h.r.bash, ".uak/bin/uak", "--json", "log", "HACK-001", "--text", "x"], cwd=h.worktrees[0], env={"UAK_AGENT": "agent-1", "UAK_NOW": str(later + 60), "UAK_REMOTE": "origin"}, allowed=None)
    expect(code_of(j3) == (3, "no-claim"), j3.stdout)
    return codes


def raw_json_status(f, value):
    """`uak --json status` with this identity, its stdout as BYTES (the harness decodes with replace, which hides bad UTF-8)."""
    import os
    import subprocess
    env = f.r.env.copy()
    env.update({"UAK_AGENT": value, "UAK_HUMAN": "", "UAK_NOW": "1000020", "UAK_REVIEW_MODE": "claims"})
    p = subprocess.run([f.r.bash, ".uak/bin/uak", "--json", "status"], cwd=f.clones[0], env=env, capture_output=True, timeout=120)
    return p


def a_hostile_identity_value_is_shown_clean(r):
    """A value echoed back to a person is cleaned by an allow-list (A-Z a-z 0-9 space . _ - else ?), cut after, and the
    --json envelope stays valid UTF-8 whatever bytes the value held."""
    import os
    f = rm.fixture(r, "n264-hostile", count=1)
    f.r.g(f.clones[0], "config", "--unset-all", "uak.agent", allowed=(0, 5))
    values = {"quote": 'a"b', "backslash": "a\\b", "newline": "a\nb", "esc": "a\x1b[31mb", "c1": "a\u009bb\u009dc",
              "accents": "\u00e9" * 43, "long": "a b" + "x" * 5000}
    if os.name != "nt":  # a Windows environment cannot hold bytes that are not text
        values["not-utf8"] = "a\udcff\udcfeb"
    allowed = re.compile(r'Refused: "([A-Za-z0-9 ._?-]*?)(\.\.\.)?"( \(cut at 40\))?, from UAK_AGENT\.')
    for label, value in values.items():
        res = uak(f, {"UAK_AGENT": value}, "claim", "HACK-001", "--branch", "task/x", "--worktree", "/nonexistent")
        m = allowed.search(res.stderr)
        expect(res.returncode == 2 and m is not None, "%s: only allow-listed characters and ?: %r" % (label, res.stderr[:400]))
        shown = m.group(1) + (m.group(2) or "")
        expect(len(m.group(1)) <= 40 and bool(m.group(3)) == bool(m.group(2)), "%s: cut at 40: %r" % (label, shown))
        expect("\ufffd" not in res.stderr and "\x1b" not in res.stderr, "%s: nothing raw" % label)
        p = raw_json_status(f, value)
        try:
            doc = json.loads(p.stdout.decode("utf-8"))
        except ValueError as exc:
            raise AssertionError("%s: --json output is not valid UTF-8 JSON (%s): %r" % (label, exc, p.stdout[:300]))
        expect(doc.get("exit") == 2, "%s: the envelope keeps the exit code: %r" % (label, p.stdout[:200]))
    one = uak(f, {"UAK_AGENT": "a\u00e9b"}, "status")
    expect('"a??b"' in one.stderr, "an accented byte pair shows as two ?: " + one.stderr)
    return {"values": len(values)}


def a_lease_note_needs_the_exact_record(r):
    """The sentence 'released it ... after your lease ended' is printed only for a record that is this identity's, AVAILABLE
    and released by ANOTHER identity. Records made one detail different say the plain line."""
    from test_v55 import write_claims
    plain = "HACK-001 has no active claim; do not modify someone else's work."
    # 1. expired, released by bob-1, taken again by agent-1 and released by itself: nothing expired for it any more
    f, later = lease_case(r, "n264-again")
    release_expired(f, "bob-1", later)
    f.hack(0, "claim", "HACK-001", "--branch", f.branches[0], "--worktree", f.worktrees[0], now=later + 100)
    f.hack(0, "release", "HACK-001", now=later + 200)
    res = f.hack(0, "log", "HACK-001", "--text", "x", now=later + 300, allowed=None)
    expect(res.returncode == 3 and res.stderr.strip().endswith(plain) and "lease" not in res.stderr, "re-claimed and self-released: " + res.stderr)
    # 2. records one detail away from the true case: the same Released-By line must not be believed
    g, later = lease_case(r, "n264-records")
    release_expired(g, "bob-1", later)
    record = g.show("tasks/HACK-001.md")
    expect("Released-By: bob-1" in record and "State: AVAILABLE" in record, "the true record: " + record)
    variants = {
        "state REVIEW": record.replace("State: AVAILABLE", "State: REVIEW"),
        "state INTEGRATED": record.replace("State: AVAILABLE", "State: INTEGRATED"),
        "released by itself": record.replace("Released-By: bob-1", "Released-By: agent-1"),
        "owner is someone else": record.replace("Owner: agent-1", "Owner: agent-2"),
    }
    for label, text in variants.items():
        write_claims(g, {"tasks/HACK-001.md": text}, label)
        res = g.hack(0, "log", "HACK-001", "--text", "x", now=later + 400, allowed=None)
        expect(res.returncode == 3 and "released it" not in res.stderr and "lease ended" not in res.stderr, "%s: %s" % (label, res.stderr))
    write_claims(g, {"tasks/HACK-001.md": record}, "the true record again")
    res = g.hack(0, "log", "HACK-001", "--text", "x", now=later + 500, allowed=None)
    expect("bob-1 released it" in res.stderr and "your lease ended" in res.stderr, "the true record says it: " + res.stderr)
    return {"variants": len(variants)}


def an_empty_main_channel_says_a_human_publishes(r):
    f = rm.fixture(r, "n264-channel", count=1)
    # a project whose plan goes through main (the default) and whose main holds no task yet
    tasks = f.seed / ".uak/TASKS.md"
    tasks.write_text("# TASKS\n\nNo tasks yet.\n", encoding="utf-8")
    f.r.g(f.seed, "add", "-A")
    f.r.g(f.seed, "commit", "-m", "empty plan")
    f.r.g(f.seed, "push", "origin", "main")
    f.r.g(f.clones[0], "pull", "-q", "origin", "main")
    claim = ["claim", "HACK-001", "--branch", f.branches[0], "--worktree", str(f.worktrees[0])]
    res = uak(f, {"UAK_AGENT": "solo-1"}, *claim)
    err = res.stderr
    expect(res.returncode == 3 or res.returncode == 2, "exit code: %d %s" % (res.returncode, err))
    first = res.returncode
    expect("HACK-001 is not in TASKS.md." in err, "words that were: " + err)
    expect("Plan-Channel is main" in err and "human publishes" in err and "uak plan" in err
           and ".uak/TASKS.md" in err, "says the plan reaches agents only through main: " + err)
    expect("bash .uak/bin/uak plan" not in err, "uak plan is refused in that channel: it is not offered as the way: " + err)
    js = uak(f, {"UAK_AGENT": "solo-1"}, *claim[:1], *claim[1:], json_out=True)
    expect(code_of(js) == (first, "not-in-backlog"), js.stdout)
    # channel claims, empty backlog: today's words (uak plan IS the way there; nothing else is said)
    c = rm.fixture(r, "n264-claims", count=1)
    (c.seed / ".uak/PROJECT.md").write_text((c.seed / ".uak/PROJECT.md").read_text(encoding="utf-8") + "Plan-Channel: claims\n", encoding="utf-8")
    (c.seed / ".uak/TASKS.md").write_text("# TASKS\n\nNo tasks yet.\n", encoding="utf-8")
    c.r.g(c.seed, "add", "-A"); c.r.g(c.seed, "commit", "-m", "claims channel"); c.r.g(c.seed, "push", "origin", "main")
    c.r.g(c.clones[0], "pull", "-q", "origin", "main")
    cr = uak(c, {"UAK_AGENT": "solo-1"}, "claim", "HACK-001", "--branch", c.branches[0], "--worktree", str(c.worktrees[0]))
    expect(cr.returncode == first and "HACK-001 is not in TASKS.md." in cr.stderr and "human publishes" not in cr.stderr, cr.stderr)
    # main channel with tasks, an ID that is not among them: nothing about an empty plan
    t = rm.fixture(r, "n264-tasks", count=1)
    tr = uak(t, {"UAK_AGENT": "solo-1"}, "claim", "HACK-099", "--branch", t.branches[0], "--worktree", str(t.worktrees[0]))
    expect(tr.returncode == first and "HACK-099 is not in TASKS.md." in tr.stderr and "human publishes" not in tr.stderr, tr.stderr)
    return {"channel": "main"}


TESTS = [an_invalid_identity_shows_the_value_and_source, an_expired_claim_says_it_expired,
         an_empty_main_channel_says_a_human_publishes, a_hostile_identity_value_is_shown_clean,
         a_lease_note_needs_the_exact_record]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--jobs", type=int, default=3)
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    tests = [t for t in TESTS if not args.case or t.__name__ in args.case]
    with tempfile.TemporaryDirectory(prefix="uak-n264-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))

        def one(test):
            started = time.monotonic()
            try:
                test(runner)
                return test.__name__, True, "%.2fs" % (time.monotonic() - started)
            except Exception as exc:  # noqa: BLE001
                return test.__name__, False, str(exc)[:2500]
        with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as pool:
            results = list(pool.map(one, tests))
    for name, ok, info in results:
        print(("PASS " if ok else "FAIL ") + name + " (" + info + ")")
    passed = sum(1 for _, ok, _ in results if ok)
    print("N264_RESULT %s passed=%d failed=%d" % ("PASS" if passed == len(results) else "FAIL", passed, len(results) - passed))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
