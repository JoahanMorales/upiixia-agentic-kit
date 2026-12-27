#!/usr/bin/env python3
"""UAK-354: a human takes the reviewer role back with `uak unregister-reviewer NAME...`, and every refusal about the role
names the human's command. Notes of the field: with every agent registered, 14 AVAILABLE tasks had nobody to claim them and
no command undid it; a fresh reviewer was refused with a sentence that named no command.

  unregister_takes_the_role_back        the role file goes and `next` offers work again; a name without the role is OK; the
                                        lock of an identity that may no longer review goes, one with a live claim keeps its own;
                                        an approval stays byte for byte, and `retire` voids it
  only_a_human_unregisters              no UAK_HUMAN, one written in .uak-env, or the identity itself: refused, nothing changed
  no_unchecked_name_is_printed          a glob, ; $( ) ` a newline, a quote, an option, an empty name: refused, never echoed
  registering_everyone_is_said          one line when every identity seen and not retired holds the role, and only then
  next_names_the_way_back               the human's line for that identity while tasks are AVAILABLE, inside the 15 lines
  the_review_refusal_names_both_ways    review, secret-exception and the merge of another agent's task

Windows runs the other four. Real Git, a local bare remote. Standard library only. Run: python3 kit/.uak/tests/test_reviewer_role_back.py [--case NAME]."""
import argparse
import os
import shlex
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_hack import Runner, expect, resolve_binary  # noqa: E402
from test_merger_role import board, merge, refused  # noqa: E402
from test_review_merge import approve  # noqa: E402
from test_reviewer_next import to_review  # noqa: E402

WINDOWS = os.name == "nt"
HUMAN = "UAK_HUMAN=NAME UAK_AGENT= bash .uak/bin/uak "
SLOW = "skipped on Windows (the file would pass 180 s there; the same shell code, nothing of the system in it)"
EVERYONE = "Nobody is offered implementation work now"


def as_typed(f, program, args):
    """PROGRAM with ARGS written in a script file, each quoted: Git Bash expands and unquotes the command line that a native
    Windows program such as this test gives it, so a bare * reached the kit as AGENTS.md CLAUDE.md (CI run 51702362217)."""
    script = f.base / "typed.sh"
    script.write_bytes((program + " " + " ".join(map(shlex.quote, args)) + "\n").encode("utf-8"))
    return [f.r.bash, script.as_posix()]


def uak(f, who, *args, now=1000020, human="", index=0, cwd=None):
    command = [f.r.bash, ".uak/bin/uak", *args]
    if WINDOWS and any(shlex.quote(a) != a for a in args):
        command = as_typed(f, 'exec "$BASH" .uak/bin/uak', args)
    return f.r.run(command, cwd=cwd or f.clones[index],
                   env={"UAK_AGENT": who, "UAK_HUMAN": human, "UAK_REMOTE": "origin", "UAK_DEDUPE": "off", "UAK_NOW": str(now)}, allowed=None)


def boss(f, *args, now=1000005):
    out = uak(f, "", *args, now=now, human="boss")
    expect(out.returncode == 0, "%s as the human: %s" % (" ".join(args), both(out)))
    return out


def both(out):
    return "rc %d: %s%s" % (out.returncode, out.stdout[-1800:], out.stderr[-1800:])


def roles(f):
    return sorted(Path(p).stem for p in f.files("roles/reviewers/") if p.strip())


def tip(f):
    return f.r.g(f.remote, "rev-parse", "claims").stdout.strip()


def unregister_takes_the_role_back(r):
    f = r.fixture("rb-back", count=3)
    boss(f, "register-reviewer", "agent-2", "agent-3")
    expect("| AVAILABLE |" not in uak(f, "agent-3", "next").stdout, "a registered reviewer is offered no work")
    to_review(r, f)
    head = r.g(f.worktrees[0], "rev-parse", "HEAD").stdout.strip()
    expect(uak(f, "agent-3", "review", "HACK-001", "--start").returncode == 0, "agent-3 starts the review by its role")
    expect("reviews/HACK-001.reviewing" in f.files("reviews/"), "the lock is there")
    out = boss(f, "unregister-reviewer", "agent-3", "nobody-1", "agent-3", now=1000030)
    expect("OK unregister-reviewer" in out.stdout and "role taken back: agent-3" in out.stdout and "had no role: nobody-1" in out.stdout,
           "it says which had the role: " + both(out))
    expect(roles(f) == ["agent-2"], "only agent-3's role is gone: %s" % roles(f))
    expect("reviews/HACK-001.reviewing" not in f.files("reviews/"), "its lock is given back at once")
    expect("HACK-001" in out.stdout, "and the line names the review: " + both(out))
    text = uak(f, "agent-3", "next", now=1000031).stdout
    expect("HACK-002 | AVAILABLE |" in text and "wt new HACK-002" in text, "next offers implementation work again: " + text[:700])
    # A name without the role: OK, and nothing is written.
    held = tip(f)
    # The lock of a holder that is not named stays, also of one that may not review (an identity gone from the roles).
    work = f.base / "claims-edit"
    r.g(f.base, "clone", "-q", "--branch", "claims", f.remote, work)
    (work / "reviews").mkdir(exist_ok=True)
    (work / "reviews/HACK-004.reviewing").write_bytes(b"Reviewer: ghost-1\nSHA: x\nStarted: 1000031\nUntil: 1001231\n")
    r.g(work, "add", "-A")
    r.g(work, "-c", "user.name=x", "-c", "user.email=x@example.invalid", "commit", "-q", "-m", "a lock of a third identity")
    r.g(work, "push", "-q", "origin", "claims")
    held = tip(f)
    out = boss(f, "unregister-reviewer", "agent-3", now=1000032)
    expect("OK unregister-reviewer agent-3" in out.stdout and "had no role" in out.stdout and "taken back" not in out.stdout, both(out))
    expect(tip(f) == held, "nothing is written for it")
    # An identity with a live claim of its own may still review: its lock stays. Its approval stays too.
    f.claim(1, "HACK-002", now=1000033)
    expect(uak(f, "agent-2", "review", "HACK-001", "--start", now=1000034).returncode == 0, "agent-2 starts the review")
    out = boss(f, "unregister-reviewer", "agent-2", now=1000035)
    expect(roles(f) == [] and "reviews/HACK-001.reviewing" in f.files("reviews/"), "a lock its holder may keep stays: " + both(out))
    expect("reviews/HACK-004.reviewing" in f.files("reviews/") and "HACK-004" not in out.stdout, "a lock of an identity not named stays: " + both(out))
    boss(f, "register-reviewer", "agent-3", now=1000036)
    expect(uak(f, "agent-2", "review", "HACK-001", "--stop", now=1000037).returncode == 0, "agent-2 gives it back")
    out = uak(f, "agent-3", "review", "HACK-001", "--sha", head, "--verdict", "approve", now=1000038)
    expect(out.returncode == 0, "agent-3 approves: " + both(out))
    verdict = f.show("reviews/HACK-001.md")
    out = boss(f, "unregister-reviewer", "agent-3", now=1000039)
    lines = [l for l in out.stdout.splitlines() if "approval" in l]
    expect(len(lines) == 1 and "stands" in lines[0] and "uak retire" in lines[0], "one line about approvals, naming retire: " + both(out))
    expect(f.show("reviews/HACK-001.md") == verdict, "the approval is as it was")
    out = uak(f, "agent-2", "review", "HACK-001", "--start", now=1000040)
    expect("SKIP review HACK-001 | already approved by agent-3" in out.stdout, "the approval still counts: " + both(out))
    boss(f, "retire", "agent-3", now=1000041)
    out = uak(f, "agent-2", "review", "HACK-001", "--start", now=1000042)
    expect("OK review --start HACK-001" in out.stdout, "retire voids it: " + both(out))
    return "the role, the lock, the approval"


def only_a_human_unregisters(r):
    f = r.fixture("rb-human", count=2)
    boss(f, "register-reviewer", "agent-1", "agent-2")
    held = tip(f)
    for who, name in (("agent-1", "agent-2"), ("agent-2", "agent-2")):
        out = uak(f, who, "unregister-reviewer", name)
        expect(out.returncode == 3 and "unregister-reviewer needs UAK_HUMAN" in out.stderr and HUMAN + "unregister-reviewer " + name in out.stderr,
               "an agent is refused with the human's line: " + both(out))
    out = uak(f, "agent-1", "register-reviewer", "agent-9")
    expect(out.returncode == 3 and out.stderr.startswith("CONFLICT: register-reviewer needs UAK_HUMAN (a human registers agents).")
           and HUMAN + "register-reviewer agent-9" in out.stderr, "register's own refusal names its line: " + both(out))
    # A worktree's .uak-env names the agent and never grants a human's authority.
    (f.worktrees[1] / ".uak-env").write_bytes(b"UAK_AGENT=agent-2\nUAK_HUMAN=boss\n")
    out = uak(f, "", "unregister-reviewer", "agent-1", cwd=f.worktrees[1])
    expect(out.returncode == 3 and "needs UAK_HUMAN" in out.stderr, "UAK_HUMAN of .uak-env grants nothing: " + both(out))
    out = uak(f, "", "unregister-reviewer", "agent-1", "agent-2", human="boss", cwd=f.worktrees[1])
    expect(out.returncode == 3 and "main checkout" in out.stderr, "the identity itself is refused, as in register-reviewer: " + both(out))
    out = uak(f, "", "unregister-reviewer", "boss", human="boss")
    expect(out.returncode == 3, "nor the human's own name: " + both(out))
    for bad in ("*", "a/b", "../agent-1"):
        out = uak(f, "", "unregister-reviewer", bad, human="boss")
        expect(out.returncode == 2 and "Invalid reviewer identity" in out.stderr, "%r is no name: %s" % (bad, both(out)))
    expect(uak(f, "", "unregister-reviewer", human="boss").returncode == 2, "a name is needed")
    expect(tip(f) == held and roles(f) == ["agent-1", "agent-2"], "nothing changed")
    return "refused"


def no_unchecked_name_is_printed(r):
    """An agent runs either command with any text: refused before a word is printed, and the text is not in the answer."""
    f = r.fixture("rb-names", count=2)
    boss(f, "register-reviewer", "agent-1")
    to_review(r, f)
    held, mark = tip(f), "ZZ"
    bad = ["*", "ZZ*", "ZZ; echo X", "$(echo ZZ)", "`echo ZZ`", "ZZ\nOK register-reviewer boss", "ZZ'", 'ZZ"', "ZZ a", "ZZ|x", "--ZZ", "-ZZ", ""]
    if WINDOWS:
        got = r.run(as_typed(f, "printf '<%s>'", bad), cwd=f.clones[0]).stdout
        expect(got == "".join("<%s>" % name for name in bad), "every name arrives as it is written: %r" % got)
    for cmd in ("register-reviewer", "unregister-reviewer"):
        for human in ("", "boss"):
            # Every shape alone as a human; as an agent, whose refusal prints the line to paste, alone and after a good name.
            for name in bad if not human else bad[::4] + [""]:
                for names in ([name], ["agent-7", name]) if not human else ([name],):
                    out = uak(f, "" if human else "agent-2", cmd, *names, human=human)
                    said = "".join(l + "\n" for l in (out.stdout + out.stderr).splitlines() if not l.startswith("LOOP: "))  # the engine's note on a repeated error
                    expect(out.returncode == 2 and "Invalid reviewer identity" in said, "%s %r: %s" % (cmd, names, both(out)))
                    expect(mark not in said and "UAK_HUMAN=" not in said and len(said.splitlines()) == 1 and "OK " not in said,
                           "%s %r: the text comes back: %s" % (cmd, names, both(out)))
    expect(tip(f) == held, "nothing was written")
    # The identity in the other refusals has passed the same rule, or a placeholder stands for it.
    out = uak(f, "-odd", "review", "HACK-001", "--start")
    expect(out.returncode == 3 and HUMAN + "register-reviewer NAME" in out.stderr and "-odd" not in out.stderr, "a placeholder: " + both(out))
    # UAK_HUMAN is free text beside UAK_AGENT: it is in no printed command either.
    for cmd, names in (("register-reviewer", ("agent-2",)), ("unregister-reviewer", ("agent-2",))):
        out = uak(f, "agent-2", cmd, *names, human="x; echo ZZ")
        expect(out.returncode == 3 and mark not in out.stdout + out.stderr, "%s: the human's name comes back: %s" % (cmd, both(out)))
    return "%d shapes, both commands" % len(bad)


def registering_everyone_is_said(r):
    if WINDOWS:
        return SLOW
    f = r.fixture("rb-all", count=3)
    out = boss(f, "register-reviewer", "agent-1")
    expect(EVERYONE not in out.stdout, "no identity was seen yet: " + both(out))
    f.claim(0, "HACK-001", now=1000006)
    f.claim(1, "HACK-002", now=1000006)
    out = boss(f, "register-reviewer", "agent-3", now=1000007)
    expect(EVERYONE not in out.stdout, "agent-2 has no role: " + both(out))
    out = boss(f, "register-reviewer", "agent-2", now=1000008)
    lines = [l for l in out.stdout.splitlines() if EVERYONE in l]
    expect(len(lines) == 1 and HUMAN + "unregister-reviewer" in lines[0], "one line, with the human's command: " + both(out))
    # Said also when the call changes nothing, and once.
    out = boss(f, "register-reviewer", "agent-2", now=1000009)
    expect(out.stdout.count(EVERYONE) == 1, "a repeated call says it: " + both(out))
    # A retired identity does not count.
    f.claim(2, "HACK-003", now=1000010)
    boss(f, "unregister-reviewer", "agent-3", now=1000011)
    out = boss(f, "register-reviewer", "extra-1", now=1000012)
    expect(EVERYONE not in out.stdout, "agent-3 works and has no role: " + both(out))
    f.hack(2, "release", "HACK-003", now=1000013)
    boss(f, "retire", "agent-3", now=1000014)
    out = boss(f, "register-reviewer", "extra-2", now=1000015)
    expect(out.stdout.count(EVERYONE) == 1, "agent-3 is retired: " + both(out))
    return "said once"


def next_names_the_way_back(r):
    if WINDOWS:
        return SLOW
    f = r.fixture("rb-next", {"HACK-001": "src/one.txt"}, count=3)
    boss(f, "register-reviewer", "agent-3")
    line = HUMAN + "unregister-reviewer agent-3"
    out = uak(f, "agent-3", "next")
    expect(line in out.stdout and "Nothing to review right now" in out.stdout, "the human's line: " + both(out))
    expect(len(out.stdout.splitlines()) <= 15 and out.stdout.count("unregister-reviewer") == 1, "inside the budget: " + both(out))
    # The review comes first, and with no AVAILABLE task there is nothing to be offered.
    to_review(r, f)
    out = uak(f, "agent-3", "next")
    expect("/uak-review HACK-001" in out.stdout and "unregister" not in out.stdout, "a review waits: " + both(out))
    expect(uak(f, "agent-3", "review", "HACK-001", "--sha", r.g(f.worktrees[0], "rev-parse", "HEAD").stdout.strip(),
               "--verdict", "approve").returncode == 0, "agent-3 approves")
    out = uak(f, "agent-3", "next", now=1000025)
    expect("Nothing to review right now" in out.stdout and "unregister" not in out.stdout, "no task is AVAILABLE: " + both(out))
    # A task given back to the backlog is AVAILABLE by its record.
    g = r.fixture("rb-next-record", {"HACK-001": "src/one.txt"}, count=3)
    boss(g, "register-reviewer", "agent-3")
    g.claim(0, "HACK-001", now=1000006)
    expect("unregister" not in uak(g, "agent-3", "next").stdout, "the one task is taken")
    g.hack(0, "release", "HACK-001", now=1000021)
    expect(line in uak(g, "agent-3", "next", now=1000022).stdout, "released, it is AVAILABLE again")
    return "named"


def the_review_refusal_names_both_ways(r):
    f = r.fixture("rb-review", count=3)
    to_review(r, f)
    claim, role = "bash .uak/bin/wt new ID", HUMAN + "register-reviewer agent-3"
    out = uak(f, "agent-3", "review", "HACK-001", "--start")
    expect(out.returncode == 3 and out.stderr.startswith("CONFLICT: The reviewer needs an active own claim or a registered role.")
           and claim in out.stderr and role in out.stderr, "review names both ways: " + both(out))
    out = uak(f, "agent-3", "--json", "review", "HACK-001", "--start")
    expect('"code":"conflict"' in out.stdout.replace(" ", ""), "its code is as before: " + both(out))
    out = uak(f, "agent-3", "secret-exception", "HACK-001", "--path", "src/one.txt", "--rule", "SEC_ENV", "--reason", "fixture")
    expect(out.returncode == 3 and out.stderr.startswith("CONFLICT: Reviewer has no active claim nor registered role.")
           and claim in out.stderr and role in out.stderr, "secret-exception does too: " + both(out))
    # The printed line works.
    out = f.r.run([r.bash, "-c", role.replace("NAME", "boss", 1)], cwd=f.clones[0],
                  env={"UAK_REMOTE": "origin", "UAK_NOW": "1000021"}, allowed=None)
    expect(out.returncode == 0 and "agent-3" in roles(f), "the printed line registers it: " + both(out))
    expect(uak(f, "agent-3", "review", "HACK-001", "--start", now=1000022).returncode == 0, "and the review starts")
    # A retired identity: only a claim brings it back, so the role is not offered.
    boss(f, "retire", "agent-3", now=1000023)
    out = uak(f, "agent-3", "review", "HACK-001", "--start", now=1000024)
    expect(out.returncode == 3 and "agent-3 is retired" in out.stderr and claim in out.stderr and "register-reviewer" not in out.stderr,
           "a retired identity is told what works: " + both(out))
    if WINDOWS:
        return "review and secret-exception (the merge runs on the other systems: the same shell code)"
    b = board(r, "role-back", "")
    approve(b, "HACK-001", b.tips["HACK-001"], now=1000021)
    out = merge(b, "lead-1", now=1001300)
    refused(b, out, "Merging another agent's task needs an active claim or a registered role", "no claim and no role")
    said = out.stdout + out.stderr
    expect(claim in said and HUMAN + "register-reviewer lead-1" in said, "the merge names both ways: " + both(out))
    return "review, secret-exception, merge"


TESTS = [unregister_takes_the_role_back, only_a_human_unregisters, no_unchecked_name_is_printed, registering_everyone_is_said, next_names_the_way_back,
         the_review_refusal_names_both_ways]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--jobs", type=int, default=1)
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    results = []
    with tempfile.TemporaryDirectory(prefix="uak-role-back-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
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
    print("REVIEWER_ROLE_BACK_RESULT %s passed=%d failed=%d" % ("PASS" if passed == len(results) else "FAIL", passed, len(results) - passed))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
