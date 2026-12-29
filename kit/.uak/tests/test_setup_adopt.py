#!/usr/bin/env python3
"""UAK-345: the setup page adopts an existing repository. install_command builds `install.sh --adopt [--pilot P]`, refuses a
hackathon with it (UAK-335's sentence) and a pilot that is no plain path; and the page's own install request, on a throwaway
project with history, own tests, CI, hook, README and AGENTS.md, changes no file of the team's."""
import argparse
import hashlib
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_setup_wizard as wizard  # noqa: E402

SPRINT = "adoption installs marathon; a hackathon starts a new repository with --mode sprint"
BASE = {"mode": "marathon", "harness": ["claude", "codex"], "stack": "none", "blackbox": False, "solo": True}


def expect(ok, what):
    if not ok:
        raise AssertionError(what)


def built(root, options):
    """(the command, None) or (None, the refusal's words)."""
    try:
        return wizard.MODULE.install_command(root.parent / "install.sh", "/p", options), None
    except ValueError as exc:
        return None, str(exc)


def install_command_builds_adopt(root, tmp):
    plain, why = built(root, BASE)
    expect(plain and "--adopt" not in plain and "--pilot" not in plain and plain[2:4] == ["--mode", "marathon"], "without adopt, as before: %s %s" % (plain, why))
    expect(built(root, dict(BASE, adopt=False))[0] == plain, "adopt false is a plain install")
    cmd, why = built(root, dict(BASE, adopt=True))
    expect(cmd and cmd[2] == "--adopt" and cmd[-1] == "/p" and "--pilot" not in cmd, "adopt: %s %s" % (cmd, why))
    expect(cmd[cmd.index("--harness") + 1] == "claude,codex" and "--solo" in cmd and "--no-blackbox" in cmd, "with the other choices: %s" % cmd)
    # The page's runner stops an install at 120 s; the project's own check, 300 s by default, must end before (seen: a slow
    # suite left the adoption killed half way and the page saying "The operation stopped").
    expect("--check-timeout" in cmd and int(cmd[cmd.index("--check-timeout") + 1]) <= 60, "the project's own check is bounded: %s" % cmd)
    expect("--check-timeout" not in plain, "only an adoption runs it")
    for pilot in ("server/", "server/,web/app.py", "-", "a_b-c.d/e"):
        cmd, why = built(root, dict(BASE, adopt=True, pilot=pilot))
        expect(cmd and cmd[2:5] == ["--adopt", "--pilot", pilot], "pilot %r: %s %s" % (pilot, cmd, why))
    for pilot in ("", "/etc", "../x", "a//b", "a b", "a;id", "$(id)", "a,", ",a", "a\nb", "a\n", "\u00e1/", 3, None, ["a"]):
        cmd, why = built(root, dict(BASE, adopt=True, pilot=pilot))
        expect(cmd is None and "letters, digits" in why, "pilot %r is refused: %s %s" % (pilot, cmd, why))
    expect(built(root, dict(BASE, pilot="server/"))[0] is None, "a pilot belongs to an adoption")
    expect(built(root, dict(BASE, adopt="yes"))[0] is None, "adopt is true or false")
    expect(built(root, dict(BASE, adopt=True, extra="x"))[0] is None, "an unknown option is refused as before")


def adopt_with_sprint_is_refused(root, tmp):
    cmd, why = built(root, dict(BASE, mode="sprint", adopt=True))
    expect(cmd is None and why == SPRINT, "UAK-335's sentence: %s %s" % (cmd, why))
    expect(SPRINT in (root / ".uak/bin/lib/adopt.sh").read_text(encoding="utf-8"), "it is the installer's own sentence")
    expect(built(root, dict(BASE, mode="sprint"))[0], "a plain hackathon install is as before")


def team_project(tmp):
    """A repository with history, own tests, CI, a hook in .git/hooks, README and AGENTS.md."""
    top = tmp / "team project"
    files = {"README.md": "# Shop\n", "AGENTS.md": "# Our rules\nBe kind.\n", ".gitignore": "node_modules/\n",
             "package.json": '{"name": "shop", "scripts": {"test": "node test.js"}}\n', "test.js": "process.exit(0)\n",
             ".github/workflows/ci.yml": "name: ci\non: push\njobs:\n  t:\n    runs-on: ubuntu-latest\n    steps:\n      - run: npm test\n",
             "server/app.js": "module.exports = 1\n"}
    for name, text in files.items():
        (top / name).parent.mkdir(parents=True, exist_ok=True)
        (top / name).write_bytes(text.encode("utf-8"))

    def git(*args):
        done = subprocess.run(["git", "-C", str(top), "-c", "user.name=Ana", "-c", "user.email=ana@example.invalid"] + list(args),
                              capture_output=True, text=True, timeout=60)
        expect(done.returncode == 0, "git %s: %s" % (args, done.stderr))
        return done.stdout
    git("init", "-q", "-b", "main")
    git("add", "-A")
    git("commit", "-q", "-m", "first")
    git("commit", "-q", "--allow-empty", "-m", "second")
    hook = top / ".git/hooks/pre-commit"
    hook.parent.mkdir(parents=True, exist_ok=True)
    hook.write_bytes(b"#!/bin/sh\nexit 0\n")
    hook.chmod(0o755)
    return top, git, [top / n for n in files] + [hook]


def the_page_adopts_an_existing_repository(root, tmp):
    if not (root.parent / "install.sh").is_file():
        print("  note: no installer beside this package")
        return
    top, git, files = team_project(tmp)
    sums = {str(p): (hashlib.sha256(p.read_bytes()).hexdigest(), p.stat().st_mode) for p in files}
    with wizard.LiveServer(str(top), installer=root.parent / "install.sh") as srv:
        expect(wizard.request(srv, "POST", "/api/inspect", {"target": str(top)})[0] == 200, "the folder is read")
        began = time.monotonic()
        status, body, _ = wizard.request(srv, "POST", "/api/install", dict(BASE, adopt=True))
        expect(status == 202, "the install request is taken: %s %s" % (status, body))
        srv.worker.join(290)
        state = json.loads(wizard.request(srv, "GET", "/api/status")[1].decode("utf-8"))
        print("  adopted in %.1f s" % (time.monotonic() - began))
    expect(state["installed"] and not state["error"], "installed: %s %s" % (state["error"], state["details"][-1500:]))
    changed = [n for n, s in sums.items() if (hashlib.sha256(Path(n).read_bytes()).hexdigest(), Path(n).stat().st_mode) != s]
    expect(not changed, "no file of the team's was changed: %s" % changed)
    expect((top / ".uak/ADOPTION.md").is_file() and (top / ".uak/ADOPTED").is_file(), "the adoption's page is there")
    expect("no file that was there was changed" in state["details"] and "proposal(s)" in state["details"],
           "the page gets the count of proposals: %s" % state["details"][-600:])
    expect(not git("diff", "--name-only", "HEAD").strip(), "git sees no change in a tracked file")


TESTS = [install_command_builds_adopt, adopt_with_sprint_is_refused, the_page_adopts_an_existing_repository]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    root = args.package.resolve()
    for key in [k for k in os.environ if k.startswith("UAK_")]:
        del os.environ[key]
    spec = importlib.util.spec_from_file_location("setupadopt_setup", str(root / ".uak/bin/lib/setup.py"))
    wizard.MODULE = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = wizard.MODULE
    spec.loader.exec_module(wizard.MODULE)
    failed = ran = 0
    for test in [t for t in TESTS if not args.case or t.__name__ in args.case]:
        ran += 1
        started = time.monotonic()
        with tempfile.TemporaryDirectory(prefix="uak-setup-adopt-") as tmp:
            try:
                test(root, Path(tmp).resolve())
                print("PASS %s (%.2fs)" % (test.__name__, time.monotonic() - started), flush=True)
            except Exception as exc:  # noqa: BLE001
                failed += 1
                print("FAIL %s (%s: %s)" % (test.__name__, type(exc).__name__, str(exc)[:1500]), flush=True)
    if not ran:
        failed += 1
        print("FAIL no test ran")
    print("SETUP_ADOPT_RESULT %s failed=%d" % ("PASS" if not failed else "FAIL", failed))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
