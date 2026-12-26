#!/usr/bin/env python3
"""UAK-360: `uak red ID` and `smoke --affected` read a task's Verify from .uak/TASKS.md before asking `uak status`, so a task
whose Verify a human amended (`plan --amend`, which writes to the claims branch) ran the old command. Both now ask the
claims first; only when those give no Verify they read .uak/TASKS.md, and say so once.

  red_runs_the_amended_verify             the amended command runs, from the worktree and from the main checkout, the second
                                          time too (status shortens an answer it already gave); `-- COMMAND` still wins
  smoke_affected_runs_the_amended_verify  `Verify (ID):` names the amended command, and that is the one that ran
  offline_falls_back_and_says_so          no remote: both run the command of TASKS.md (LF or CRLF) and print the sentence once;
                                          a task the claims do not know gets another sentence, since the claims were read
Real Git, a local bare remote. Run: python3 kit/.uak/tests/test_red_amended_verify.py [--case NAME] [--package KIT]"""
import argparse
import shutil
import tempfile
from pathlib import Path

from test_coordination import config, hack
from test_hack import Runner, expect, resolve_binary

# Each fails while src/one.txt does not say "built", and names itself in the output: which one ran is never a guess.
OLD = "echo RAN-OLD; grep -qs built src/one.txt"
NEW = "echo RAN-AMENDED; grep -qs built src/one.txt"
UNREAD = "Verify read from .uak/TASKS.md: claims could not be read, so an amended Verify is not seen"
NOT_SHOWN = "Verify read from .uak/TASKS.md: uak status shows no Verify for HACK-099"
PLAN = ("# Plan\n\n## HACK-001 \u2014 Fixture\n\n- **Priority:** P0\n- **Paths:** src/one.txt\n- **Depends on:** None\n"
        "- **Acceptance:** works\n- **Verify:** `%s`\n" % NEW)
LOCAL = "\n## HACK-099 \u2014 Only in this branch\n\n- **Priority:** P0\n- **Paths:** src/two.txt\n- **Verify:** `%s`\n" % OLD


def amended(r, name):
    """HACK-001 claimed, its Verify OLD in main's TASKS.md and NEW on the claims branch."""
    f = r.fixture(name, count=1)
    tasks = f.seed / ".uak/TASKS.md"
    text = tasks.read_bytes().decode("utf-8")
    expect(".uak/bin/smoke --package-only" in text, "the fixture's own Verify is the one replaced")
    tasks.write_bytes(text.replace(".uak/bin/smoke --package-only", "`%s`" % OLD).encode("utf-8"))
    # One small test file in place of the kit's suite: smoke --affected runs every file when it cannot place a change.
    shutil.rmtree(str(f.seed / ".uak/tests"))
    (f.seed / ".uak/tests").mkdir()
    (f.seed / ".uak/tests/test_alpha.py").write_bytes(b"print('ALPHA_RESULT PASS passed=1 failed=0')\n")
    r.g(f.seed, "add", "-A", ".uak")
    config(f, Plan_Channel="claims")
    w = f.worktrees[0]
    r.g(w, "pull", "-q", "origin", "main")
    f.claim(0, "HACK-001")
    exclude = f.clones[0] / ".git/info/exclude"   # as `wt new` leaves it: Git never sees .uak-env
    exclude.parent.mkdir(exist_ok=True)
    exclude.write_bytes(b"/.uak-env\n")
    (w / ".uak-env").write_bytes(b"UAK_TASK=HACK-001\nUAK_AGENT=agent-1\n")
    plan = r.scratch / (name + "-plan.md")
    plan.write_bytes(PLAN.encode("utf-8"))
    out = hack(f, 0, "plan", plan, "--amend", UAK_HUMAN="boss", UAK_AGENT="", allowed=None)
    expect(out.returncode == 0, "the amend is published: %s%s" % (out.stdout, out.stderr))
    expect(OLD in (w / ".uak/TASKS.md").read_bytes().decode("utf-8"), "TASKS.md of the worktree keeps the old Verify")
    return f, w


def cut_remote(r, f):
    r.g(f.clones[0], "remote", "set-url", "origin", (r.scratch / "no-such-remote.git").as_posix())


def red(r, cwd, *args, **env):
    e = {"UAK_AGENT": "agent-1", "UAK_HUMAN": "", "UAK_REMOTE": "origin", "UAK_NOW": "1000100", "UAK_CACHE": "off"}
    e.update(env)
    return r.run([r.bash, ".uak/bin/uak", "red", *args], cwd=cwd, env=e, allowed=None)


def smoke(r, cwd):
    e = {"UAK_AGENT": "agent-1", "UAK_HUMAN": "", "UAK_REMOTE": "origin", "UAK_NOW": "1000100", "UAK_CACHE": "off"}
    # A CI shard exports the list of its own files: it is not this smoke's.
    return r.run(["env", "-u", "UAK_SMOKE_TESTS", "-u", "UAK_SMOKE_GATE_NONE", r.bash, ".uak/bin/smoke", "--package-only",
                  "--affected", "HEAD"], cwd=cwd, env=e, allowed=None, timeout=600)


def ran(out, new, label):
    """The output shows that this command ran, and not the other one."""
    text = out.stdout + out.stderr
    yes, no = ("RAN-AMENDED", "RAN-OLD") if new else ("RAN-OLD", "RAN-AMENDED")
    lines = text.splitlines()
    expect(yes in lines and no not in text, "%s: expected the command that prints %s to run, and only it (rc %d): %s"
           % (label, yes, out.returncode, text[-1500:]))
    return text


def red_runs_the_amended_verify(r):
    f, w = amended(r, "red-amended")
    for label, cwd, env in (("in the worktree", w, {}), ("asked before, answers shortened", w, {"UAK_DEDUPE": "on"}),
                            ("asked again", w, {"UAK_DEDUPE": "on"}), ("from the main checkout", f.clones[0], {})):
        if "asked before" in label:
            hack(f, 0, "status", "--task", "HACK-001", UAK_DEDUPE="on", now=1000100)
        out = red(r, cwd, "HACK-001", **env)
        text = ran(out, True, label)
        expect(out.returncode == 0 and ("RED HACK-001: " + NEW) in out.stdout.splitlines() and "RED_OK HACK-001" in out.stdout,
               "%s: the red names the amended command and is recorded: rc %d %s" % (label, out.returncode, text[-1500:]))
        expect("TASKS.md" not in text, "%s: nothing is said about TASKS.md: %s" % (label, text[-1500:]))
    out = red(r, w, "HACK-001", "--", "sh", "-c", "echo GIVEN; exit 1")
    expect("GIVEN" in out.stdout.splitlines() and "RAN-" not in out.stdout and "TASKS.md" not in out.stdout,
           "a command after -- is the one that runs: " + out.stdout[-800:])
    return "worktree, repeated, main checkout; a command after -- wins"


def smoke_affected_runs_the_amended_verify(r):
    f, w = amended(r, "smoke-amended")
    out = smoke(r, w)
    text = ran(out, True, "not built yet")
    expect(("Verify (HACK-001): " + NEW) in out.stdout.splitlines(), "smoke names the amended command: " + text[-1500:])
    expect(out.returncode == 1 and "PACKAGE_FAIL: the task Verify failed." in text, "its failure fails the smoke: rc %d %s" % (out.returncode, text[-1500:]))
    (w / "src").mkdir(exist_ok=True)
    (w / "src/one.txt").write_bytes(b"built\n")
    text = ran(smoke(r, w), True, "built")
    expect("the task Verify failed" not in text and "TASKS.md" not in text, "it passes, with nothing said about TASKS.md: " + text[-1500:])
    return "Verify (HACK-001) is the amended one, red and green"


def offline_falls_back_and_says_so(r):
    f, w = amended(r, "offline")
    tasks = w / ".uak/TASKS.md"
    lf = tasks.read_bytes().replace(b"\r\n", b"\n") + LOCAL.encode("utf-8")
    tasks.write_bytes(lf)
    # The claims are read and do not know this task: TASKS.md answers, and the sentence does not blame the claims.
    out = red(r, w, "HACK-099")
    text = ran(out, False, "a task only this branch has")
    expect(text.count(NOT_SHOWN) == 1 and UNREAD not in text, "it says that uak status shows none: " + text[-1500:])
    cut_remote(r, f)
    for label, data in (("LF", lf), ("CRLF", lf.replace(b"\n", b"\r\n"))):
        tasks.write_bytes(data)
        out = red(r, w, "HACK-001")
        text = ran(out, False, "red, no remote, " + label)
        expect(("RED HACK-001: " + OLD) in out.stdout.splitlines() and out.returncode == 0,
               "red runs TASKS.md's command (%s): rc %d %s" % (label, out.returncode, text[-1500:]))
        expect(text.count(UNREAD) == 1 and NOT_SHOWN not in text, "red says once where it read it (%s): %s" % (label, text[-1500:]))
        out = smoke(r, w)
        text = ran(out, False, "smoke, no remote, " + label)
        expect(("Verify (HACK-001): " + OLD) in out.stdout.splitlines(), "smoke runs TASKS.md's command (%s): %s" % (label, text[-1500:]))
        expect(text.count(UNREAD) == 1, "smoke says once where it read it (%s): %s" % (label, text[-1500:]))
    # Nothing in TASKS.md either: no sentence says that a Verify was read from it.
    tasks.write_bytes(b"# TASKS\n")
    out = red(r, w, "HACK-001")
    text = out.stdout + out.stderr
    expect(out.returncode == 2 and "HACK-001 has no Verify" in text and "Verify read from" not in text,
           "no Verify anywhere: rc %d %s" % (out.returncode, text[-800:]))
    out = smoke(r, w)
    text = out.stdout + out.stderr
    expect("none run." in text and "Verify read from" not in text, "smoke runs none and does not say it read one: " + text[-1500:])
    return "red and smoke run TASKS.md's command (LF, CRLF) and say so once; an unpublished task has its own sentence"


TESTS = [red_runs_the_amended_verify, smoke_affected_runs_the_amended_verify, offline_falls_back_and_says_so]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    fails = 0
    with tempfile.TemporaryDirectory(prefix="uak-red-amended-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        for test in TESTS:
            if args.case and test.__name__ not in args.case:
                continue
            try:
                print("PASS %s (%s)" % (test.__name__, test(runner)), flush=True)
            except Exception as exc:  # noqa: BLE001
                fails += 1
                print("FAIL %s (%s: %s)" % (test.__name__, type(exc).__name__, str(exc)[:4000]), flush=True)
    print("RED_AMENDED_VERIFY_RESULT %s failed=%d" % ("PASS" if not fails else "FAIL", fails))
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
