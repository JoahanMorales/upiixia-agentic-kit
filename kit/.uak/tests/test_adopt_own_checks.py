#!/usr/bin/env python3
"""UAK-337 (v7.1): in a project that already exists, the team's own test command becomes the product smoke. Why: nothing on
the install path wrote .uak/bin/smoke-project, so the merge gate sent every PR to the human ("has no .uak/bin/smoke-project")
and `init-smoke` asked for a web app's boot command though the project had a test command. lib/adopt_checks.sh takes UAK-334's
reader answer, picks one command and writes the adapter through the kit's own `uak init-smoke --command`, then prints one
JSON line. Real install.sh, real Git, real `node --test` (no dependency to install), throwaway folders, never the network."""
import argparse
import json
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from test_hack import Runner, expect, resolve_binary

LIB = ".uak/bin/lib/adopt_checks.sh"
PASSING = "const test = require('node:test');\nconst assert = require('node:assert');\ntest('adds', () => { assert.strictEqual(1 + 1, 2); });\n"
FAILING = PASSING.replace("2); });", "3); });")


def sh(r, d, *args, env=None):
    e = r.env.copy()
    e.update(env or {})
    return subprocess.run(list(args), cwd=d, capture_output=True, text=True, errors="replace", env=e, timeout=240,
                          stdin=subprocess.DEVNULL)


def project(r, name, test_body=PASSING, monorepo=False):
    """A project with history, its own CI, an own hook, a README and an AGENTS.md, the kit installed on top."""
    d = r.scratch / name
    d.mkdir(parents=True)
    r.g(d, "init", "-q", "-b", "main")
    r.g(d, "config", "user.name", "Ana")
    r.g(d, "config", "user.email", "ana@example.invalid")
    (d / "README.md").write_text("# %s\n\nA small project.\n" % name, encoding="utf-8")
    (d / "AGENTS.md").write_text("# Agents\n\nRun `npm test` before a commit.\n", encoding="utf-8")
    (d / ".github/workflows").mkdir(parents=True)
    (d / ".github/workflows/ci.yml").write_text("name: ci\non: [push]\njobs:\n  test:\n    runs-on: ubuntu-latest\n"
                                                 "    steps:\n      - run: npm test\n", encoding="utf-8")
    hook = d / ".git/hooks/pre-commit"
    hook.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    hook.chmod(0o755)
    if monorepo:
        for mod, body in (("server", PASSING), ("web", FAILING)):
            (d / mod / "test").mkdir(parents=True)
            (d / mod / "package.json").write_text(json.dumps({"name": mod, "scripts": {"test": "node --test"}}), encoding="utf-8")
            (d / mod / "test" / "a.test.js").write_text(body, encoding="utf-8")
        (d / "package.json").write_text(json.dumps({"name": name, "private": True, "workspaces": ["server", "web"]}), encoding="utf-8")
    else:
        (d / "test").mkdir()
        (d / "package.json").write_text(json.dumps({"name": name, "scripts": {"test": "node --test"}}), encoding="utf-8")
        (d / "test" / "a.test.js").write_text(test_body, encoding="utf-8")
    r.g(d, "add", "-A")
    r.g(d, "commit", "-q", "-m", "first")
    (d / "NOTES.md").write_text("notes\n", encoding="utf-8")
    r.g(d, "add", "-A")
    r.g(d, "commit", "-q", "-m", "second")
    (d / "NOTES.md").write_text("notes\nmore\n", encoding="utf-8")
    r.g(d, "add", "-A")
    r.g(d, "commit", "-q", "-m", "third")
    e = {"UAK_EXTERNAL_SKILLS": "off"}
    out = sh(r, d, r.bash, str(r.package.parent / "install.sh"), "--mode", "sprint", str(d), env=e)
    expect(out.returncode == 0, "install failed: " + out.stdout[-300:] + out.stderr[-300:])
    r.g(d, "add", "-A")
    r.g(d, "commit", "-q", "-m", "kit", allowed=None)
    # The package under test: the script of THIS package, whatever the installer placed.
    shutil.copy(r.package / ".uak/bin/lib/adopt_checks.sh", d / LIB)
    return d


def reader(d, tests, modules=(), missing=()):
    p = d / "reader.json"   # outside git's view: ignored below, never committed
    p.write_text(json.dumps({"version": 1, "tests": list(tests), "modules": list(modules), "tools_missing": list(missing)}),
                 encoding="utf-8")
    return p


def run(r, d, rd, pilot=None):
    args = [r.bash, LIB, str(d), str(rd)] + ([pilot] if pilot is not None else [])
    out = sh(r, d, *args)
    lines = [ln for ln in out.stdout.splitlines() if ln.strip()]
    expect(out.returncode == 0 and len(lines) == 1, "one JSON line and exit 0: rc=%s %s %s" % (out.returncode, out.stdout[-300:], out.stderr[-500:]))
    return json.loads(lines[0]), out


def provenance(d):
    p = d / ".uak/bin/.smoke-project.provenance"
    return p.read_text(encoding="utf-8") if p.is_file() else None


def unquote(path):
    """The adapter text with the shell's backslashes (printf %q) taken out, so the command reads as the team wrote it."""
    return path.read_text(encoding="utf-8").replace("\\", "")


def smoke(r, d):
    return sh(r, d, r.bash, ".uak/bin/smoke")


NPM = {"command": "npm test", "where": "", "source": "ci"}


def the_projects_test_command_becomes_the_smoke(r):
    d = project(r, "green")
    # The CI's command is picked before the config's, whatever order the reader listed them in.
    rd = reader(d, [{"command": "npm run nothing-here", "where": "", "source": "config"}, NPM])
    answer, out = run(r, d, rd)
    expect(answer == {"command": "npm test", "result": "pass"}, "the answer: %r" % (answer,))
    expect(provenance(d) and "Product-Result: PASS" in provenance(d), "provenance says PASS: %r" % provenance(d))
    expect("UNVERIFIED" not in (provenance(d) or ""), "and nothing says unverified")
    expect((d / ".uak/bin/smoke-project").is_file() and "npm test" in unquote(d / ".uak/bin/smoke-project"),
           "the adapter holds the team's command")
    sm = smoke(r, d)
    expect(sm.returncode == 0 and "PRODUCT_PASS" in sm.stdout + sm.stderr, "smoke passes: %s %s" % (sm.stdout[-300:], sm.stderr[-300:]))
    # Without a CI entry the script's comes before the config's.
    d2 = project(r, "green-script")
    answer, _ = run(r, d2, reader(d2, [{"command": "npm run nothing-here", "where": "", "source": "config"},
                                       {"command": "npm test", "where": "", "source": "script"}]))
    expect(answer["result"] == "pass" and answer["command"] == "npm test", "script before config: %r" % (answer,))
    return "pass"


def a_red_check_on_head_is_never_called_pass(r):
    d = project(r, "red", FAILING)
    answer, out = run(r, d, reader(d, [NPM]))
    expect(answer["result"] == "red" and answer["command"] == "npm test" and isinstance(answer.get("exit"), int) and answer["exit"] != 0,
           "red with its exit code: %r" % (answer,))
    expect((d / ".uak/bin/smoke-project").is_file(), "the adapter is written")
    expect("Product-Result: UNVERIFIED" in (provenance(d) or "") and "PASS" not in (provenance(d) or ""), "provenance stays UNVERIFIED: %r" % provenance(d))
    expect("PASS" not in out.stdout, "nothing printed says pass: " + out.stdout)
    sm = smoke(r, d)
    expect(sm.returncode != 0 and "PRODUCT_PASS" not in sm.stdout + sm.stderr, "the kit's smoke does not pass: %s" % (sm.stdout[-200:] + sm.stderr[-200:]))
    return "red %s" % answer["exit"]


def a_missing_tool_writes_no_adapter(r):
    d = project(r, "missing")
    answer, out = run(r, d, reader(d, [{"command": "uak-no-such-tool -q", "where": "", "source": "ci"}], missing=["uak-no-such-tool"]))
    expect(answer == {"command": "uak-no-such-tool -q", "result": "missing-tool", "tool": "uak-no-such-tool"}, "answer: %r" % (answer,))
    expect(not (d / ".uak/bin/smoke-project").exists() and provenance(d) is None, "no adapter, no provenance")
    expect("not on PATH" in out.stderr, "and it says why: " + out.stderr)
    # A manual adapter of the team is never overwritten nor run.
    d2 = project(r, "manual")
    manual = d2 / ".uak/bin/smoke-project"
    manual.write_text("#!/usr/bin/env bash\ntouch RAN_MANUAL\n", encoding="utf-8")
    answer, _ = run(r, d2, reader(d2, [NPM]))
    expect(answer["result"] == "kept" and not (d2 / "RAN_MANUAL").exists(), "a manual adapter is kept and not run: %r" % (answer,))
    expect(manual.read_text(encoding="utf-8") == "#!/usr/bin/env bash\ntouch RAN_MANUAL\n", "untouched")
    return "none written"


def the_pilot_module_runs_its_own_test(r):
    d = project(r, "mono", monorepo=True)
    mods = [{"path": "web/", "test": "npm --prefix web test"}, {"path": "server/", "test": "npm --prefix server test"}]
    tests = [{"command": "npm test", "where": "", "source": "ci"}]
    answer, _ = run(r, d, reader(d, tests, mods), "server/")
    expect(answer == {"command": "npm --prefix server test", "result": "pass"}, "the server's test only: %r" % (answer,))
    adapter = unquote(d / ".uak/bin/smoke-project")
    expect("--prefix server" in adapter and "--prefix web" not in adapter, "the adapter runs the server only: " + adapter)
    # web's test fails on HEAD: a pilot of web/ is red, so the module chosen decides.
    d2 = project(r, "mono2", monorepo=True)
    answer, _ = run(r, d2, reader(d2, tests, mods), "web")
    expect(answer["result"] == "red" and answer["command"] == "npm --prefix web test", "web is its own: %r" % (answer,))
    # A pilot with no test of its own is not answered with the whole project's test.
    d3 = project(r, "mono3", monorepo=True)
    answer, _ = run(r, d3, reader(d3, tests, [{"path": "server/", "test": None}]), "server/")
    expect(answer["result"] == "none" and not (d3 / ".uak/bin/smoke-project").exists(), "none for a pilot without a test: %r" % (answer,))
    return "server only"


def no_tests_is_said_not_hidden(r):
    d = project(r, "notests")
    answer, out = run(r, d, reader(d, []))
    expect(answer["result"] == "none" and answer["command"] is None, "none: %r" % (answer,))
    expect("secrets and syntax only" in answer.get("note", "") and "init-smoke" in answer["note"], "the answer says what the gate checks: %r" % (answer,))
    expect("secrets and syntax only" in out.stderr, "and so does the text: " + out.stderr)
    expect(not (d / ".uak/bin/smoke-project").exists() and provenance(d) is None, "no adapter")
    bad = d / "bad.json"
    bad.write_text("not json", encoding="utf-8")
    out = sh(r, d, r.bash, LIB, str(d), str(bad))
    expect(out.returncode == 2 and out.stdout == "", "a reader answer that is not JSON is refused: %s" % out.stderr)
    return "none"


def a_broken_own_test_fails_the_kit_smoke(r):
    d = project(r, "gate")
    answer, _ = run(r, d, reader(d, [NPM]))
    expect(answer["result"] == "pass", "green adoption: %r" % (answer,))
    test = d / "test/a.test.js"
    test.write_text(FAILING, encoding="utf-8")   # one of the project's own tests breaks
    sm = smoke(r, d)
    expect(sm.returncode != 0 and "PRODUCT_FAIL" in sm.stdout + sm.stderr, "broken: %s %s" % (sm.stdout[-300:], sm.stderr[-300:]))
    test.write_text(PASSING, encoding="utf-8")
    sm = smoke(r, d)
    expect(sm.returncode == 0 and "PRODUCT_PASS" in sm.stdout + sm.stderr, "fixed: %s %s" % (sm.stdout[-300:], sm.stderr[-300:]))
    return "fail then pass"


def the_tool_is_read_by_the_readers_rule(r):
    """The reader lists the word after a leading `cd X &&` and `VAR=val ` prefixes; every segment of a joined command counts."""
    for name, cmd, missing, tool in (
            ("cd", "cd server && pytest -q", ["pytest"], "pytest"),
            ("env", "FOO=1 pytest", ["pytest"], "pytest"),
            ("npm", "npm --prefix web test", ["npm"], "npm"),
            ("second", "node --test && uak-no-such-tool --check", ["uak-no-such-tool"], "uak-no-such-tool"),
            ("pipe", "node --test | uak-no-such-tool", ["uak-no-such-tool"], "uak-no-such-tool"),
            ("semi", "node --test; FOO=1 uak-no-such-tool", ["uak-no-such-tool"], "uak-no-such-tool")):
        d = project(r, "tool-" + name)
        answer, _ = run(r, d, reader(d, [{"command": cmd, "where": "", "source": "ci"}], missing=missing))
        expect(answer == {"command": cmd, "result": "missing-tool", "tool": tool}, "%s: %r" % (cmd, answer))
        expect(not (d / ".uak/bin/smoke-project").exists() and provenance(d) is None, cmd + ": not run, no adapter")
    # A tool the reader did not list is never guessed: `cd` and the rest run.
    d = project(r, "tool-none")
    answer, _ = run(r, d, reader(d, [{"command": "cd . && FOO=1 node --test", "where": "", "source": "ci"}]))
    expect(answer["result"] == "pass", "nothing listed, it runs: %r" % (answer,))
    return "6 shapes"


def an_unusable_listed_command_is_not_called_no_command(r):
    """The reader reads a `run: |` block line by line, so it gives one command per line, never a multi-line one (read in
    adopt_read.py of UAK-334, `_block`); a hand-made or future answer with a line break must still not be called "no test"."""
    d = project(r, "unusable")
    bad = {"command": "node --test\nnode --test", "where": "", "source": "ci"}
    answer, out = run(r, d, reader(d, [bad]))
    expect(answer["result"] == "none" and "cannot be used as it is written" in answer.get("note", "") and "ci in the root" in answer["note"],
           "says where it came from: %r" % (answer,))
    expect("has no test command" not in answer["note"] + out.stderr, "never says there is no test command: " + out.stderr)
    expect(not (d / ".uak/bin/smoke-project").exists(), "no adapter")
    tab = {"command": "node\t--test", "where": "", "source": "script"}
    answer, _ = run(r, d, reader(d, [bad, tab, NPM]))   # another usable candidate is taken
    expect(answer == {"command": "npm test", "result": "pass"}, "the usable one is taken: %r" % (answer,))
    return "said"


def the_project_test_is_announced_before_it_runs(r):
    d = project(r, "announce")
    answer, out = run(r, d, reader(d, [NPM]))
    expect("running the project's own test command" in out.stderr and "npm test" in out.stderr and "no time bound" in out.stderr,
           "one line says what runs: " + out.stderr[:400])
    d2 = project(r, "announce-none")
    _, out = run(r, d2, reader(d2, []))
    expect("running the project's own test" not in out.stderr, "and nothing is announced when nothing runs")
    return "announced"


TESTS = [the_projects_test_command_becomes_the_smoke, a_red_check_on_head_is_never_called_pass, a_missing_tool_writes_no_adapter,
         the_pilot_module_runs_its_own_test, no_tests_is_said_not_hidden, a_broken_own_test_fails_the_kit_smoke,
         the_tool_is_read_by_the_readers_rule, an_unusable_listed_command_is_not_called_no_command,
         the_project_test_is_announced_before_it_runs]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    fails = 0
    with tempfile.TemporaryDirectory(prefix="uak-adopt-own-") as tmp:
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
    print("ADOPT_OWN_CHECKS_RESULT %s failed=%d" % ("PASS" if not fails else "FAIL", fails))
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
