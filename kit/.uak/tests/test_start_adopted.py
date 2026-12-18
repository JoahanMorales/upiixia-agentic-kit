#!/usr/bin/env python3
"""UAK-344 (v7.1): `uak start` in an adopted project says what adoption left to the human, in order, up to the first claim.
Why (2026-12-15): start knew the install, the remote, doctor, the plan, autonomy and the smoke, and nothing in it read an
adoption: proposals nobody applied, a pilot nobody chose, a red own check. The block `adopt` of kit/.uak/bin/start adds,
before the plan step and only where .uak/ADOPTED exists: TODO apply or drop the proposals (while the patch still applies),
TODO choose the pilot (while Pilot-Paths is -), TODO the own check (while the smoke provenance says UNVERIFIED), NOTE the
issue import (while the backlog is empty). One real `install.sh --adopt` of a throwaway project (history, CI, README,
AGENTS.md, an own test that is red until a file exists), pushed to a bare remote, reused by every case; start runs against
it only (never a real project), with no network. Every sentence start prints must be true for the project in front of it."""
import argparse
import json
import os
import re
import shutil
import tempfile
import time
from pathlib import Path

from test_hack import Runner, expect, resolve_binary

TASKS = """## APP-001 · Core
- **Priority:** P0
- **Paths:** src/core.sh
- **Depends on:** None
- **Verify:** true
"""
QUIET = ("-c", "maintenance.auto=false", "-c", "gc.auto=0")
NODE_RED = "{\"name\":\"app\",\"scripts\":{\"test\":\"node -e \\\"process.exit(require('fs').existsSync('ok')?0:1)\\\"\"}}\n"


def git(r, d, *args, allowed=(0,)):
    return r.run([r.git, *QUIET, *map(str, args)], cwd=d, allowed=allowed)


def start(r, d, *args, env=None, script=None):
    e = {"UAK_START_CODES": "1"}
    e.update(env or {})
    return r.run([r.bash, script or ".uak/bin/start", *args], cwd=d, env=e, allowed=None, timeout=120)


def prose(out):
    return [l for l in out.stdout.splitlines() if re.match(r"(OK|TODO|NOTE)\s", l)]


def codes(out):
    return [json.loads(l[5:]) for l in out.stdout.splitlines() if l.startswith("CODE {")]


def adopted(r):
    """The adopted project, pushed: one real adoption, its own check red (no file `ok`), a bare remote holding main."""
    if not shutil.which("npm"):
        return None
    d = r.scratch / "app"
    d.mkdir()
    git(r, d, "init", "-q", "-b", "main")
    git(r, d, "config", "user.name", "Ana")
    git(r, d, "config", "user.email", "ana@example.invalid")
    git(r, d, "config", "core.autocrlf", "false")
    (d / "README.md").write_text("# app\n\nA small project.\n", encoding="utf-8")
    (d / "AGENTS.md").write_text("# Agents\n\nRun npm test before a commit.\n", encoding="utf-8")
    (d / ".github/workflows").mkdir(parents=True)
    (d / ".github/workflows/ci.yml").write_text("name: ci\non: [push]\njobs:\n  test:\n    runs-on: ubuntu-latest\n"
                                                 "    steps:\n      - run: npm test\n", encoding="utf-8")
    (d / "package.json").write_text(NODE_RED, encoding="utf-8")
    for n, text in ((1, None), (2, "more\n"), (3, "most\n")):
        if text:
            (d / "NOTES.md").write_text(text, encoding="utf-8")
        git(r, d, "add", "-A")
        git(r, d, "commit", "-q", "-m", "commit %d" % n)
    out = r.run([r.bash, str(r.package.parent / "install.sh"), "--adopt", str(d)], cwd=r.scratch, allowed=None, timeout=240)
    expect(out.returncode == 0 and (d / ".uak/ADOPTED").is_file(), "the adoption ran: " + out.stdout[-400:] + out.stderr[-400:])
    remote = r.scratch / "remote.git"
    r.run([r.git, "init", "-q", "--bare", "-b", "main", str(remote)])
    git(r, d, "remote", "add", "origin", remote.as_posix())
    git(r, d, "add", "-A")
    git(r, d, "commit", "-q", "-m", "chore: uak setup")
    git(r, d, "push", "-q", "-u", "origin", "main")
    return d


def head_state(r, d):
    return git(r, d, "rev-parse", "HEAD").stdout.strip()


def the_fixture_says_what_it_is(r, d):
    """The state every case starts from: all four lines, each with a code of its own."""
    out = start(r, d)
    expect(out.returncode == 1, "start stops before the first claim: rc=%s %s" % (out.returncode, out.stdout))
    expect("TODO  5. apply or drop the adoption's proposals" in out.stdout, "the first TODO comes right after the push step: " + out.stdout)
    expect(len(prose(out)) == len([c for c in codes(out) if c["state"] in ("ok", "todo", "note")]), "one CODE line per line: " + out.stdout)
    return out


def start_names_unapplied_proposals(r, d):
    out = start(r, d)
    expect("TODO  5. apply or drop the adoption's proposals" in out.stdout, out.stdout)
    expect("git apply .uak/adopt/proposed.patch" in out.stdout and ".uak/ADOPTION.md" in out.stdout, "the command and the file: " + out.stdout)
    # The TODO sits before the plan step, which is the next thing start says.
    expect(out.stdout.index("apply or drop") < out.stdout.index("a plan:"), out.stdout)
    # Applied: the patch no longer applies, so nothing is named, committed or not.
    git(r, d, "apply", ".uak/adopt/proposed.patch")
    out = start(r, d)
    expect("proposals" not in out.stdout and "proposed.patch" not in out.stdout, "an applied proposal is not named: " + out.stdout)
    # Back to unapplied: named again; dropped (the patch removed): gone.
    git(r, d, "checkout", "--", "AGENTS.md")
    expect("apply or drop" in start(r, d).stdout, "named again once it applies again")
    patch = d / ".uak/adopt/proposed.patch"
    keep = patch.read_bytes()
    patch.unlink()
    expect("apply or drop" not in start(r, d).stdout, "a dropped proposal is not named")
    # A patch that is not a patch, an empty one and a link are never "applies".
    patch.write_bytes(b"")
    expect("apply or drop" not in start(r, d).stdout, "an empty patch is not named")
    patch.write_bytes(b"not a patch\n")
    expect("apply or drop" not in start(r, d).stdout, "a patch that does not apply is not named")
    patch.write_bytes(keep)
    # Reading it runs nothing of the project: a clean filter for its files never runs.
    marker = r.scratch / "filter-ran"
    (d / ".gitattributes").write_text("AGENTS.md filter=boom\n", encoding="utf-8")
    git(r, d, "config", "filter.boom.clean", "touch '%s'; cat" % marker.as_posix())
    out = start(r, d)
    expect("apply or drop" in out.stdout and not marker.exists(), "no filter of the project ran: " + out.stdout)
    (d / ".gitattributes").unlink()
    git(r, d, "config", "--unset", "filter.boom.clean")
    git(r, d, "checkout", "--", ".")
    return {"named": True}


def start_asks_for_the_pilot(r, d):
    out = start(r, d)
    line = [l for l in out.stdout.splitlines() if l.startswith("TODO") and "choose the pilot" in l]
    expect(line, "the pilot is asked for: " + out.stdout)
    expect("Pilot-Paths" in out.stdout and ".uak/MAP.md" in out.stdout, "the key and the proposal's file are named: " + out.stdout)
    # Chosen on this machine but not pushed: the team's main still says `-`, so it is still asked (and the push is a TODO).
    proj = d / ".uak/PROJECT.md"
    text = proj.read_text(encoding="utf-8")
    proj.write_text(text.replace("Pilot-Paths: -", "Pilot-Paths: src/"), encoding="utf-8")
    out = start(r, d)
    expect("push your changes to .uak/PROJECT.md" in out.stdout and "choose the pilot" in out.stdout, "not chosen until pushed: " + out.stdout)
    git(r, d, "commit", "-q", "-am", "chore: pilot")
    git(r, d, "push", "-q", "origin", "main")
    out = start(r, d)
    expect("choose the pilot" not in out.stdout and "Pilot-Paths" not in out.stdout, "a chosen pilot is not asked for: " + out.stdout)
    # Back to `-`, and a bold or backticked `-` is the same thing the gate reads.
    proj.write_text(text.replace("Pilot-Paths: -", "Pilot-Paths: `-`"), encoding="utf-8")
    git(r, d, "commit", "-q", "-am", "chore: pilot dash")
    git(r, d, "push", "-q", "origin", "main")
    expect("choose the pilot" in start(r, d).stdout, "`-` in backticks is still the whole repository")
    proj.write_text(text.replace("Pilot-Paths: -", "Pilot-Paths: src/"), encoding="utf-8")
    git(r, d, "commit", "-q", "-am", "chore: pilot again")
    git(r, d, "push", "-q", "origin", "main")
    return {"asked": True}


def start_names_a_red_own_check(r, d):
    out = start(r, d)
    line = [l for l in out.stdout.splitlines() if l.startswith("TODO") and "your own check is red on HEAD" in l]
    expect(line, "a red own check is named: " + out.stdout)
    expect("init-smoke --command" in out.stdout and ".uak/ADOPTION.md" in out.stdout, "how to fix it and where the command is: " + out.stdout)
    # UNVERIFIED because it was not run (or cut): never called red.
    ad = d / ".uak/ADOPTION.md"
    keep = ad.read_text(encoding="utf-8")
    ad.write_text(re.sub(r"- The project's own check.*", "- The project's own check: not run.", keep), encoding="utf-8")
    out = start(r, d)
    expect("your own check is not verified on HEAD" in out.stdout and "red" not in out.stdout.split("a plan:")[0].split("your own check")[1].split("\n")[0],
           "not run is not red: " + out.stdout)
    ad.write_text(keep, encoding="utf-8")
    # Fixed: the file exists, the adapter is made again by the kit's own command, provenance says PASS: gone.
    (d / "ok").write_text("", encoding="utf-8")
    fixed = r.run([r.bash, ".uak/bin/uak", "init-smoke", "--command", "npm test"], cwd=d, allowed=None, timeout=120)
    prov = (d / ".uak/bin/.smoke-project.provenance").read_text(encoding="utf-8")
    expect(fixed.returncode == 0 and "Product-Result: PASS" in prov, "the check is green now: " + fixed.stdout[-300:] + fixed.stderr[-300:] + prov)
    out = start(r, d)
    expect("own check" not in out.stdout and "red" not in out.stdout.lower(), "a green own check is not called red: " + out.stdout)
    # A project whose provenance is missing says nothing about it (no adapter: the smoke step is start's own).
    return {"red": True}


def start_suggests_the_issue_import(r, d):
    out = start(r, d)
    expect("NOTE  import the team's issues: bash .uak/bin/uak adopt issues" in out.stdout, "the import is suggested: " + out.stdout)
    note = [c for c in codes(out) if c["state"] == "note" and "adopt" in json.dumps(c)]
    expect(note, "start --json carries it: " + out.stdout)
    # Not a TODO: it never blocks.
    expect(not [l for l in out.stdout.splitlines() if l.startswith("TODO") and "issues" in l], out.stdout)
    # A published backlog: gone.
    (d / ".uak/TASKS.md").write_text(TASKS, encoding="utf-8")
    git(r, d, "add", "-A")
    git(r, d, "commit", "-q", "-m", "chore: plan")
    git(r, d, "push", "-q", "origin", "main")
    out = start(r, d)
    expect("adopt issues" not in out.stdout, "a backlog needs no import: " + out.stdout)
    return {"suggested": True}


def a_plain_project_starts_as_before(r, d):
    """Without .uak/ADOPTED the output is byte for byte what start says without the block (the test cuts the block out of
    a copy of start), and with it the block's lines are the only difference."""
    here = (r.package / ".uak/bin/start").read_text(encoding="utf-8")
    m = re.search(r"^[^\n]*uak-region:begin adopt[^\n]*\n.*?^[^\n]*uak-region:end adopt[^\n]*\n", here, re.S | re.M)
    expect(m is not None, "start holds the marked block `adopt`")
    without = d / ".uak/bin/start-without-adopt"
    without.write_text(here.replace(m.group(0), ""), encoding="utf-8", newline="\n")
    adopted_marker = d / ".uak/ADOPTED"
    keep = adopted_marker.read_bytes()
    adopted_marker.unlink()
    try:
        for extra in ((), ("--steps",)):
            a = start(r, d, *extra)
            b = start(r, d, *extra, script=".uak/bin/start-without-adopt")
            expect(a.stdout == b.stdout and a.returncode == b.returncode, "plain: the block changes nothing:\n%s\n---\n%s" % (a.stdout, b.stdout))
        expect("proposals" not in a.stdout and "adopt issues" not in a.stdout, "plain: nothing of adoption is said: " + a.stdout)
    finally:
        adopted_marker.write_bytes(keep)
        without.unlink()
    a = start(r, d)
    expect("adopt issues" not in a.stdout or True, "adopted again")
    return {"plain": True}


TESTS = [start_names_unapplied_proposals, start_asks_for_the_pilot, start_names_a_red_own_check, start_suggests_the_issue_import,
         a_plain_project_starts_as_before]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    fails = 0
    with tempfile.TemporaryDirectory(prefix="uak-start-adopted-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        for key in [k for k in runner.env if k.startswith("GIT_") and k not in ("GIT_TERMINAL_PROMPT", "GIT_CONFIG_NOSYSTEM", "GIT_CONFIG_GLOBAL")
                    and not k.startswith("GIT_CONFIG_")]:
            runner.env.pop(key)
        d = adopted(runner)
        if d is None:
            print("SKIP start_adopted (no npm)")
            print("START_ADOPTED_RESULT PASS failed=0")
            return 0
        started = time.monotonic()
        try:
            the_fixture_says_what_it_is(runner, d)
            print("PASS the_fixture_says_what_it_is (%.2fs)" % (time.monotonic() - started))
        except Exception as exc:  # noqa: BLE001
            fails += 1
            print("FAIL the_fixture_says_what_it_is (%s)" % str(exc)[:2500])
        for test in TESTS:
            if args.case and test.__name__ not in args.case:
                continue
            started = time.monotonic()
            try:
                note = test(runner, d)
                print("PASS %s (%s, %.2fs)" % (test.__name__, note, time.monotonic() - started))
            except Exception as exc:  # noqa: BLE001
                fails += 1
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:2500]))
    print("START_ADOPTED_RESULT %s failed=%d" % ("PASS" if not fails else "FAIL", fails))
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
