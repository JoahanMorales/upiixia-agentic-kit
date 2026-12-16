#!/usr/bin/env python3
"""UAK-447: a human moves or lifts the freeze for every task with one command.

`UAK_HUMAN=NAME bash .uak/bin/uak allow --until "YYYY-MM-DD HH:MM" [ZONE] --reason TEXT` appends one line to
claims:backlog/FREEZE.md (the epoch, the human, the reason); `allow --until none --reason TEXT` lifts the freeze. While now
is before the last line's epoch, claims and merges of every task pass; after it the freeze holds again with its per-task
allows. The time is read as `uak clock` reads one; a time in the past is refused. Only a human runs it, refused to an agent in
every way the kit refuses a human's command (as `land`).

Why (autopsy of December 2026, the largest project): the person moved the freeze from 21:10 to 22:00, then the organisers
extended the event to 07:00. That took a background `sleep 1900` firing `allow --in-flight` (11 tasks) and about 19 single
`allow`s, and two teammates were blocked meanwhile. Real git, a local bare remote; the human is a throwaway name of the
fixture (`boss-fixture`), set only in the environment of the command that runs as the human."""
import argparse
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from test_hack import Runner, expect, resolve_binary
from test_coordination import config
import test_review_merge as rm

HUMAN = "boss-fixture"
FREEZE = 1000025          # the freeze, in the past from 1000030 on
U = 1004400               # 1970-01-12 15:00 UTC: minute-aligned, an hour after AT
AT = U - 3600             # when the human moves the freeze
DAYS = 12 * 86400         # much later, still minute-aligned


def utc(epoch):
    return datetime.fromtimestamp(epoch, timezone.utc).strftime("%Y-%m-%d %H:%M")


def both(out):
    return out.stdout + out.stderr


def uak(f, *args, now, cwd=None, human=HUMAN, agent="", env=None):
    """uak as the human of the fixture (UAK_AGENT empty) from the main checkout, unless told otherwise."""
    e = {"UAK_AGENT": agent, "UAK_HUMAN": human, "UAK_NOW": str(now), "UAK_REMOTE": "origin"}
    e.update(env or {})
    return f.r.run([f.r.bash, ".uak/bin/uak", *map(str, args)], cwd=cwd or f.clones[0], env=e, allowed=None)


def move(f, until, now, *zone, reason="the organisers extended the event", **kw):
    return uak(f, "allow", "--until", until, *zone, "--reason", reason, now=now, **kw)


def claims_tip(f):
    """The claims branch's tip, or "" while there is none (nothing was ever written to claims)."""
    out = f.r.g(f.remote, "rev-parse", "--verify", "-q", "refs/heads/claims", allowed=None)
    return out.stdout.strip() if out.returncode == 0 else ""


def freeze_file(f):
    out = f.r.g(f.remote, "show", "claims:backlog/FREEZE.md", allowed=None)
    return out.stdout if out.returncode == 0 else None


def lines_of(text):
    return [l for l in (text or "").splitlines() if l.startswith("- ")]


def frozen(f, index, task, now):
    out = f.claim(index, task, now=now, allowed=None)
    text = both(out)
    expect(out.returncode == 3 and "FREEZE: %s is not allowed after the freeze" % task in text and "Do not retry" in text,
           "%s at %d: refused as before: rc %d %s" % (task, now, out.returncode, text[-1500:]))


def claimed(f, index, task, now):
    out = f.claim(index, task, now=now, allowed=None)
    expect(out.returncode == 0 and "CLAIMED" in out.stdout, "%s at %d is claimed: rc %d %s" % (task, now, out.returncode, both(out)[-1500:]))


def frozen_fixture(r, name, count):
    f = r.fixture(name, count=count)
    config(f, Freeze_Epoch=FREEZE)
    return f


def until_lets_every_task_through(r):
    f = rm.fixture(r, "fm-through", count=2)
    cfg = f.seed / ".uak/PROJECT.md"
    cfg.write_text(cfg.read_text(encoding="utf-8").replace("Freeze-Epoch: 9999999", "Freeze-Epoch: %d" % FREEZE), encoding="utf-8")
    r.g(f.seed, "commit", "-q", "-am", "Human schedules the freeze")
    r.g(f.seed, "push", "-q", "origin", "main")
    for clone, worktree in zip(f.clones, f.worktrees):
        r.g(clone, "fetch", "-q", "origin", "main")
        r.g(worktree, "reset", "-q", "--hard", "origin/main")
    tip = rm.ready(f, 0, "HACK-001")
    rm.judge(f)
    rm.approve(f, "HACK-001", tip)
    frozen(f, 1, "HACK-002", AT - 60)
    main_before = r.g(f.remote, "rev-parse", "main").stdout.strip()
    out = move(f, utc(U), AT, "UTC")
    text = both(out)
    expect(out.returncode == 0 and "OK allow --until" in out.stdout, "the human moves it: rc %d %s" % (out.returncode, text[-2000:]))
    expect("zone UTC read as UTC" in out.stdout, "the zone is read as uak clock reads it, and said: " + out.stdout)
    rows = lines_of(freeze_file(f))
    expect(rows == ["- %d | %s | the organisers extended the event" % (U, HUMAN)], "one line on claims: %r" % rows)
    decisions = f.r.g(f.remote, "show", "claims:DECISIONS.md").stdout
    moved = [l for l in decisions.splitlines() if "| allow | %s |" % HUMAN in l]
    expect(len(moved) == 1 and str(U) in moved[0] and "the organisers extended the event" in moved[0], "DECISIONS gets one line: %r" % moved)
    # Byte for byte: the base did not move, so PROJECT.md (its Freeze-Epoch) is what the human wrote. (Comparing text read
    # back failed on Windows, where write_text writes CRLF and git show was read without newline translation.)
    expect(r.g(f.remote, "rev-parse", "main").stdout.strip() == main_before, "PROJECT.md is not touched: the base did not move")
    claimed(f, 1, "HACK-002", AT + 60)
    merged = f.hack(0, "merge", "HACK-001", now=AT + 120, allowed=None)
    expect(merged.returncode == 0 and "INTEGRATED" in merged.stdout, "the merge gate lets it through: rc %d %s" % (
        merged.returncode, both(merged)[-2500:]))
    return "claim and merge of two tasks after the freeze, one line on claims"


def the_freeze_returns_after_until(r):
    f = frozen_fixture(r, "fm-returns", 4)
    frozen(f, 0, "HACK-001", AT - 60)
    # 09:00 in CST6 is 15:00 UTC: the zone is applied as uak clock applies it.
    out = move(f, utc(U - 6 * 3600), AT, "CST6")
    expect(out.returncode == 0, "moved in CST6: rc %d %s" % (out.returncode, both(out)[-1500:]))
    expect(lines_of(freeze_file(f)) == ["- %d | %s | the organisers extended the event" % (U, HUMAN)], "CST6 read: %r" % freeze_file(f))
    claimed(f, 0, "HACK-001", U - 1)
    frozen(f, 1, "HACK-002", U)
    frozen(f, 1, "HACK-002", U + 1)
    # The per-task allows hold after it, as before.
    ok = uak(f, "allow", "HACK-002", "--reason", "the login fix", now=U + 2)
    expect(ok.returncode == 0, "a per-task allow: " + both(ok)[-1500:])
    claimed(f, 1, "HACK-002", U + 3)
    # The last line counts, not the latest time: a move to an earlier time than the one before ends earlier.
    later, sooner = U + 7200, U + 3600
    for until in (later, sooner):
        out = move(f, utc(until), U + 10, "UTC")
        expect(out.returncode == 0, "moved again: " + both(out)[-1500:])
    expect([l.split(" | ")[0] for l in lines_of(freeze_file(f))] == ["- %d" % U, "- %d" % later, "- %d" % sooner],
           "append-only, in order: %r" % freeze_file(f))
    frozen(f, 2, "HACK-003", sooner + 1)
    # A line no `allow --until` writes (an epoch of more than 12 digits, pushed to claims by hand) moves nothing.
    edit = f.base / "claims-editor"
    r.g(f.base, "clone", "-q", "--branch", "claims", f.remote, edit)
    r.g(edit, "config", "user.name", "ClaimsEditor")
    r.g(edit, "config", "user.email", "claims@example.invalid")
    with open(edit / "backlog/FREEZE.md", "a", encoding="utf-8") as fh:
        fh.write("- 1%s | someone | far away\n" % ("0" * 12))
    r.g(edit, "commit", "-q", "-am", "A hand-written line")
    r.g(edit, "push", "-q", "origin", "claims")
    frozen(f, 2, "HACK-003", sooner + 2)
    return "refused at the hour and one second after it; per-task allows hold; the last line counts"


def until_none_lifts_it(r):
    f = frozen_fixture(r, "fm-none", 3)
    frozen(f, 0, "HACK-001", AT)
    refused = move(f, "none", AT, "UTC")
    expect(refused.returncode != 0 and freeze_file(f) is None, "none takes no zone: rc %d %s" % (refused.returncode, both(refused)[-800:]))
    out = move(f, "none", AT, reason="the event has no end now")
    expect(out.returncode == 0 and "lifted" in out.stdout, "lifted: rc %d %s" % (out.returncode, both(out)[-1500:]))
    expect(lines_of(freeze_file(f)) == ["- none | %s | the event has no end now" % HUMAN], "one line: %r" % freeze_file(f))
    decisions = f.r.g(f.remote, "show", "claims:DECISIONS.md").stdout
    expect(sum(1 for l in decisions.splitlines() if "| allow | %s |" % HUMAN in l and "lifted" in l) == 1, "DECISIONS: " + decisions[-800:])
    claimed(f, 0, "HACK-001", AT + DAYS)
    # A move after the lift brings the freeze back at its time.
    out = move(f, utc(U + DAYS), AT + DAYS, "UTC")
    expect(out.returncode == 0, "moved after the lift: " + both(out)[-1500:])
    claimed(f, 1, "HACK-002", U + DAYS - 1)
    frozen(f, 2, "HACK-003", U + DAYS + 1)
    return "none lifts it until the next move"


def only_a_human_moves_it(r):
    f = frozen_fixture(r, "fm-human", 2)
    claimed_before = f.claim(0, "HACK-001", now=FREEZE - 5, allowed=None)   # agent-1 works on claims as an agent
    expect(claimed_before.returncode == 0, "agent-1 claims before the freeze: " + both(claimed_before)[-800:])
    w = f.worktrees[1]
    before = claims_tip(f)
    cases = [
        ("an agent", dict(human="", agent="agent-2"), None, "no UAK_HUMAN in the shell"),
        ("an agent naming itself the human", dict(human="agent-2", agent="agent-2"), None, "UAK_AGENT is agent-2"),
        ("a human name with an agent", dict(human=HUMAN, agent="agent-2"), None, "UAK_AGENT is agent-2"),
        ("a name that works on claims as an agent", dict(human="agent-1", agent=""), None, "agent-1 works on claims as an agent"),
        ("a task worktree with no .uak-env", dict(human=HUMAN, agent=""), w, "never a task worktree"),
        ("another name of the git config", dict(human=HUMAN, agent="", env={"GIT_CONFIG_COUNT": "3", "GIT_CONFIG_KEY_2": "uak.agent",
                                                                           "GIT_CONFIG_VALUE_2": "agent-2"}), None, "agent-2 is not " + HUMAN),
    ]
    for label, who, cwd, said in cases:
        out = move(f, utc(U), AT, "UTC", cwd=cwd, **who)
        expect(out.returncode != 0 and said in both(out), "%s is refused saying %r: rc %d %s" % (label, said, out.returncode, both(out)[-1500:]))
        expect(claims_tip(f) == before and freeze_file(f) is None, "%s: nothing written to claims" % label)
    # A .uak-env in the task worktree names the agent (UAK_AGENT) and its human: neither grants a human's word.
    (w / ".uak-env").write_text("UAK_AGENT=agent-2\nUAK_HUMAN=%s\nUAK_TASK=HACK-002\n" % HUMAN, encoding="utf-8")
    for label, who in (("UAK_HUMAN from .uak-env", dict(human="", agent="")), ("UAK_AGENT from .uak-env", dict(human=HUMAN, agent=""))):
        out = move(f, utc(U), AT, "UTC", cwd=w, **who)
        expect(out.returncode != 0 and "human" in both(out), "%s is refused: rc %d %s" % (label, out.returncode, both(out)[-1500:]))
        expect(claims_tip(f) == before and freeze_file(f) is None, "%s: nothing written to claims" % label)
    main_env = f.clones[0] / ".uak-env"
    main_env.write_text("UAK_HUMAN=%s\n" % HUMAN, encoding="utf-8")
    out = move(f, utc(U), AT, "UTC", human="", agent="")
    main_env.unlink()
    expect(out.returncode != 0 and freeze_file(f) is None, "UAK_HUMAN from a file grants nothing: " + both(out)[-1500:])
    frozen(f, 1, "HACK-002", AT + 60)
    # The guard asks the person before an agent's shell runs it, as for every command that sets UAK_HUMAN.
    g = r.run([r.bash, ".uak/bin/guard", "check", "UAK_HUMAN=%s UAK_AGENT= bash .uak/bin/uak allow --until \"%s\" UTC --reason x"
               % (HUMAN, utc(U))], cwd=f.clones[0], allowed=None)
    expect(g.returncode == 3 and "ask" in both(g), "the guard asks: rc %d %s" % (g.returncode, both(g)[-800:]))
    # The control: the human, in their own shell, from the main checkout.
    ok = move(f, utc(U), AT + 70)
    expect(ok.returncode == 0 and len(lines_of(freeze_file(f))) == 1, "the human moves it: " + both(ok)[-1500:])
    claimed(f, 1, "HACK-002", AT + 80)
    return "refused to %d kinds of agent and by the guard; the human moves it" % (len(cases) + 3)


def a_past_time_is_refused(r):
    f = frozen_fixture(r, "fm-past", 1)
    before = claims_tip(f)
    for label, args, now, said in [
        ("a minute ago", [utc(AT - 60), "UTC"], AT, "past"),
        ("now", [utc(AT), "UTC"], AT, "past"),
        ("an hour ago in CST6", [utc(AT - 6 * 3600 - 3600), "CST6"], AT, "past"),
        ("not a time", ["tomorrow"], AT, "YYYY-MM-DD HH:MM"),
        ("seconds", [utc(U) + ":00", "UTC"], AT, "YYYY-MM-DD HH:MM"),
        ("a zone uak clock refuses", [utc(U), "UTC-6"], AT, "is refused"),
        ("a zone uak clock cannot resolve", [utc(U), "Nowhere/Atlantis"], AT, "cannot be resolved"),
        ("no time", [], AT, "--until"),
        ("an empty time", [""], AT, "YYYY-MM-DD HH:MM"),
        ("two times", [utc(U), "UTC", "--until", utc(U + 60)], AT, "one time"),
    ]:
        out = uak(f, "allow", "--until", *args, *(["--reason", "x"] if args else []), now=now)
        expect(out.returncode != 0 and said in both(out), "%s is refused saying %r: rc %d %s" % (label, said, out.returncode, both(out)[-1500:]))
        expect(claims_tip(f) == before and freeze_file(f) is None, "%s: nothing written to claims" % label)
    for label, extra in (("an ID", ["HACK-001"]), ("--in-flight", ["--in-flight"]), ("--tests", ["--tests"])):
        out = uak(f, "allow", *extra, "--until", utc(U), "UTC", "--reason", "x", now=AT)
        expect(out.returncode != 0 and "every task" in both(out) and freeze_file(f) is None, "%s with --until is refused: %s" % (label, both(out)[-800:]))
    out = uak(f, "allow", "--until", utc(U), "UTC", now=AT)
    expect(out.returncode != 0 and "--reason" in both(out) and freeze_file(f) is None, "no reason: " + both(out)[-800:])
    frozen(f, 0, "HACK-001", AT + 1)
    # A reason that reads "--until" is a reason: the per-task allow of before.
    plain = uak(f, "allow", "HACK-001", "--reason", "--until", now=AT + 2)
    expect(plain.returncode == 0 and freeze_file(f) is None, "a per-task allow with that reason: " + both(plain)[-1500:])
    expect("- HACK-001 | %d | %s | --until" % (AT + 2, HUMAN) in f.r.g(f.remote, "show", "claims:backlog/ALLOW.md").stdout, "ALLOW.md")
    ok = move(f, utc(AT + 60), AT, "UTC")
    expect(ok.returncode == 0, "a minute ahead is not the past: " + both(ok)[-1500:])
    # Early January: the time is read as uak clock reads it there too (the event it is read in starts the year before).
    for day in ("1971-01-01 00:00", "1971-01-02 10:00", "1971-01-03 00:00"):
        out = move(f, day, AT, "UTC")
        epoch = int(datetime.strptime(day, "%Y-%m-%d %H:%M").replace(tzinfo=timezone.utc).timestamp())
        expect(out.returncode == 0 and lines_of(freeze_file(f))[-1].startswith("- %d |" % epoch),
               "%s is epoch %d: %s" % (day, epoch, (freeze_file(f) or both(out))[-600:]))
    return "past, now, malformed, refused zones, extra words and no reason: nothing written"


TESTS = [until_lets_every_task_through, the_freeze_returns_after_until, until_none_lifts_it, only_a_human_moves_it,
         a_past_time_is_refused]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case")
    args = parser.parse_args()
    ok_all = True
    with tempfile.TemporaryDirectory(prefix="uak-freeze-move-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        for test in TESTS:
            if args.case and test.__name__ != args.case:
                continue
            try:
                print("PASS %s (%s)" % (test.__name__, test(runner)))
            except Exception as exc:  # noqa: BLE001
                ok_all = False
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:2500]))
    print("FREEZE_MOVE_RESULT " + ("PASS" if ok_all else "FAIL"))
    return 0 if ok_all else 1


if __name__ == "__main__":
    raise SystemExit(main())
