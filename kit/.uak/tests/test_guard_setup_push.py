#!/usr/bin/env python3
"""UAK-265: right after the install, the first push of the kit to main is refused by the kit's own guard, and the reason
named a task and a merge gate that do not exist yet ("Push your feat/ branch; bash .uak/bin/uak merge ID lands it on
main."; 4 lines in the harvest of 2026-12-03; in one project 69 minutes passed before the setup commit landed). When the
project's backlog has no task heading yet (the test pre-commit already uses: a `## ID ` heading without `<`), the refusal
says who pushes then and how: a person, from their own terminal (UAK_DIRECT_MAIN=1 git push origin main) or with the setup
page's "Publish the kit to main". With tasks, the words are today's. When the guard cannot read the backlog, one sentence
names both cases. Only words change: every push to main an agent could not make before is still refused, in every state,
and no push that passed before is refused. Real git, a local bare remote; the guard runs from the package."""
import argparse
import json
import shutil
import tempfile
import time
from pathlib import Path

from test_hack import Runner, expect, resolve_binary

BLOCK, ALLOW = 2, 0
TODAY = "a push to main skips the merge gate. Push your feat/ branch; bash .uak/bin/uak merge ID lands it on main."
HUMAN_CMD = "UAK_DIRECT_MAIN=1 git push origin main"
BUTTON = "Publish the kit to main"
AGENT = {"UAK_AGENT": "agent-1", "UAK_DIRECT_MAIN": ""}
# The backlogs: the template's example heading only (setup), a planned task, and no backlog file at all.
SETUP_TASKS = "# TASKS\n\n<!-- the plan goes here -->\n\n## HACK-001 · <one visible result>\n"
PLANNED_TASKS = "# TASKS\n\n## HACK-001 · The first screen\n\n- **Paths:** src/app.js\n"


def text(out):
    return out.stdout + out.stderr


def project(r, name, tasks):
    """A scratch repository; tasks None means no .uak/TASKS.md."""
    d = r.scratch / name
    d.mkdir(parents=True)
    r.g(d, "init", "-q", "-b", "main")
    if tasks is not None:
        (d / ".uak").mkdir()
        (d / ".uak" / "TASKS.md").write_text(tasks, encoding="utf-8")
    return d


def guard(r, cwd, *args, env=None):
    return r.run([r.bash, str(r.package / ".uak" / "bin" / "guard"), *args], cwd=cwd, env=env, allowed=None)


def hook(r, cwd, cmd):
    """The PreToolUse path of Claude Code (the hook JSON on stdin), as an agent's command reaches the guard."""
    payload = json.dumps({"tool_name": "Bash", "tool_input": {"command": cmd}})
    return r.run([r.bash, "-c", 'printf "%s" "$1" | bash "$2" bash claude', "hook", payload,
                  str(r.package / ".uak" / "bin" / "guard")], cwd=cwd, allowed=None)


def setup_words(msg):
    return HUMAN_CMD in msg and BUTTON in msg and "uak start --wizard" in msg


def installed_project(r, name, tasks):
    """A clone whose remote already has main (a forge repository made with a README), the kit's guard and pre-push
    hook installed, and one install commit on main waiting to be pushed."""
    remote = r.scratch / (name + "-remote.git")
    r.g(r.scratch, "init", "-q", "--bare", "-b", "main", str(remote))
    seed = project(r, name + "-seed", None)
    (seed / "README.md").write_text("# app\n", encoding="utf-8")
    r.g(seed, "add", "README.md")
    r.g(seed, "commit", "-q", "-m", "init")
    r.g(seed, "push", "-q", str(remote), "main")
    d = r.scratch / name
    r.g(r.scratch, "clone", "-q", str(remote), str(d))
    bin_dir = d / ".uak" / "bin"
    (bin_dir / "lib").mkdir(parents=True)
    shutil.copy2(r.package / ".uak" / "bin" / "guard", bin_dir / "guard")
    shutil.copy2(r.package / ".uak" / "bin" / "lib" / "config.sh", bin_dir / "lib" / "config.sh")
    (d / ".githooks").mkdir()
    shutil.copy2(r.package / ".githooks" / "pre-push", d / ".githooks" / "pre-push")
    (d / ".uak" / "TASKS.md").write_text(tasks, encoding="utf-8")
    r.g(d, "config", "core.hooksPath", ".githooks")
    # The checkout records an agent identity: only the variable of the message lets a person through then.
    r.g(d, "config", "uak.agent", "agent-1")
    r.g(d, "add", "-A")
    r.g(d, "commit", "-q", "-m", "chore: uak setup")
    return d, remote


def a_setup_push_names_the_human_way(r):
    setup = project(r, "sp-setup", SETUP_TASKS)
    planned = project(r, "sp-planned", PLANNED_TASKS)
    unknown = project(r, "sp-unknown", None)
    for args in (("check", "git push origin main"), ("push-ref", "refs/heads/main")):
        out = guard(r, setup, *args)
        msg = text(out)
        expect(out.returncode == BLOCK, "%r refused in setup: rc %d %s" % (args, out.returncode, msg[-300:]))
        expect(setup_words(msg), "%r names the person's way in setup: %s" % (args, msg[-500:]))
        expect("merge ID" not in msg and "feat/" not in msg, "%r names no task or merge in setup: %s" % (args, msg[-500:]))
        expect("no task yet" in msg and "An agent does not push to main" in msg, "%r says why and for whom: %s" % (args, msg[-500:]))
        out = guard(r, planned, *args)
        expect(out.returncode == BLOCK and TODAY in text(out) and not setup_words(text(out)),
               "%r with tasks keeps today's words: %s" % (args, text(out)[-400:]))
        out = guard(r, unknown, *args)
        msg = text(out)
        expect(out.returncode == BLOCK and "merge ID" in msg and "feat/" in msg and setup_words(msg),
               "%r without a readable backlog names both cases: %s" % (args, msg[-500:]))
    # Another base branch: its name, in the words and in the command.
    out = guard(r, setup, "check", "git push origin trunk", env={"UAK_BASE": "trunk"})
    expect(out.returncode == BLOCK and "UAK_DIRECT_MAIN=1 git push origin trunk" in text(out) and "a push to trunk" in text(out),
           "the base's name: " + text(out)[-400:])
    # An agent that types the person's command is refused, by the text filter and by the hook path alike.
    for cwd in (setup, planned, unknown):
        out = guard(r, cwd, "check", HUMAN_CMD)
        expect(out.returncode == BLOCK, "an agent typing %r is refused: rc %d %s" % (HUMAN_CMD, out.returncode, text(out)[-300:]))
        out = hook(r, cwd, HUMAN_CMD)
        expect(out.returncode == BLOCK and '"allow"' not in out.stdout, "the hook refuses it too: rc %d %s" % (out.returncode, text(out)[-300:]))
    # The setup page the words name exists, and so does the command that opens it.
    workspace = (r.package / ".uak" / "bin" / "lib" / "workspace.js").read_text(encoding="utf-8")
    expect('"%s"' % BUTTON in workspace, "the setup page has the button the refusal names")
    start = (r.package / ".uak" / "bin" / "start").read_text(encoding="utf-8")
    expect("--wizard) wizard=yes" in start, "uak start --wizard opens the setup page")
    # End to end in a scratch project: the agent's push is refused by the pre-push hook with the setup words, and the
    # command the words give, typed by the person (no agent identity in their shell), lands the install on main.
    d, remote = installed_project(r, "sp-e2e", SETUP_TASKS)
    before = r.g(remote, "rev-parse", "main").stdout.strip()
    out = r.run([r.git, "push", "-q", "origin", "HEAD:refs/heads/main"], cwd=d, env=AGENT, allowed=None)
    expect(out.returncode != 0 and setup_words(text(out)), "the agent's push is refused with the setup words: " + text(out)[-500:])
    expect(r.g(remote, "rev-parse", "main").stdout.strip() == before, "the remote did not move")
    plain = r.run([r.git, "push", "-q", "origin", "main"], cwd=d, allowed=None)
    expect(plain.returncode != 0, "without the variable the recorded agent identity is still refused: " + text(plain)[-300:])
    out = r.run([r.bash, "-c", HUMAN_CMD], cwd=d, allowed=None)
    expect(out.returncode == 0, "the person's command works: " + text(out)[-400:])
    head = r.g(d, "rev-parse", "HEAD").stdout.strip()
    expect(r.g(remote, "rev-parse", "main").stdout.strip() == head, "the install commit is on the remote's main")
    return "named"


def an_agent_push_to_main_is_refused_with_or_without_tasks(r):
    states = {"setup": SETUP_TASKS, "planned": PLANNED_TASKS, "no backlog": None}
    refused = ["git push origin main", "git push -u origin main", "git push origin HEAD:main", "git push origin HEAD:refs/heads/main",
               "git push origin feat/x:main", "cd . && git push origin main", HUMAN_CMD, "UAK_DIRECT_MAIN=1 git push -u origin HEAD:main"]
    passed = ["git push origin feat/x", "git push -u origin feat/uak-265", "git push origin HEAD:refs/heads/feat/a",
              "git push origin feat/main-menu", "git status", "bash .uak/bin/uak merge HACK-001"]
    wrong = []
    for state, tasks in states.items():
        d = project(r, "sp-table-" + state.replace(" ", "-"), tasks)
        for cmd in refused + passed:
            got = guard(r, d, "check", cmd).returncode
            if got != (BLOCK if cmd in refused else ALLOW):
                wrong.append("%s: %r -> %d" % (state, cmd, got))
        for ref, want in (("refs/heads/main", BLOCK), ("main", BLOCK), ("refs/heads/master", BLOCK), ("refs/heads/feat/x", ALLOW)):
            got = guard(r, d, "push-ref", ref).returncode
            if got != want:
                wrong.append("%s: push-ref %s -> %d" % (state, ref, got))
        claims = guard(r, d, "push-ref", "refs/heads/claims")
        if claims.returncode != BLOCK or "claims branch is written only by uak commands" not in text(claims):
            wrong.append("%s: claims -> %d %s" % (state, claims.returncode, text(claims)[-200:]))
    expect(not wrong, "; ".join(wrong))
    # The real pre-push path refuses the agent in setup and with tasks; a feat/ branch passes in both.
    for state, tasks in (("setup", SETUP_TASKS), ("planned", PLANNED_TASKS)):
        d, remote = installed_project(r, "sp-hook-" + state, tasks)
        before = r.g(remote, "rev-parse", "main").stdout.strip()
        out = r.run([r.git, "push", "-q", "origin", "main"], cwd=d, env=AGENT, allowed=None)
        expect(out.returncode != 0 and r.g(remote, "rev-parse", "main").stdout.strip() == before,
               "%s: the agent's push to main is refused by pre-push: %s" % (state, text(out)[-300:]))
        expect((TODAY in text(out)) == (state == "planned"), "%s: the words fit the state: %s" % (state, text(out)[-400:]))
        ok = r.run([r.git, "push", "-q", "origin", "HEAD:refs/heads/feat/x"], cwd=d, env=AGENT, allowed=None)
        expect(ok.returncode == 0, "%s: a feat/ branch passes: %s" % (state, text(ok)[-300:]))
    return "same decisions"


TESTS = [a_setup_push_names_the_human_way, an_agent_push_to_main_is_refused_with_or_without_tasks]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    fails = 0
    with tempfile.TemporaryDirectory(prefix="uak-guard-setup-push-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        for test in TESTS:
            if args.case and test.__name__ not in args.case:
                continue
            started = time.monotonic()
            try:
                note = test(runner)
                print("PASS %s (%s, %.2fs)" % (test.__name__, note, time.monotonic() - started))
            except Exception as exc:  # noqa: BLE001
                fails += 1
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:2500]))
    print("GUARD_SETUP_PUSH_RESULT %s failed=%d" % ("PASS" if not fails else "FAIL", fails))
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
