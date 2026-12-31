#!/usr/bin/env python3
"""UAK-333. Run the Codex instructions in GUIDE.md against a local origin and a stand-in CLI."""
import argparse
import io
import json
import os
import shlex
import subprocess
import sys
import tempfile
import time
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

sys.dont_write_bytecode = True
BEGIN, END = ("<!-- uak-region:%s codex-quickstart -->" % part for part in ("begin", "end"))
NAMES = ["install", "doctor", "mcp", "next", "claim"]


def expect(condition, message):
    if not condition:
        raise AssertionError(message)


def block(guide):
    expect(guide.count(BEGIN) == guide.count(END) == 1, "expected one marked Codex quick start")
    before, _, rest = guide.partition(BEGIN)
    body, sep, _ = rest.partition(END)
    expect(sep and "Then, in your coding tool" in before, "place With Codex after the terminal walkthrough")
    return body.strip()


def the_codex_block_is_at_most_fifteen_lines(repo, guide):
    body = block(guide)
    expect(body.startswith("### With Codex\n"), "With Codex needs its own heading")
    expect(len(body.splitlines()) <= 15, "the Codex block exceeds fifteen lines")


def the_block_names_trust_and_hooks(repo, guide):
    body = block(guide)
    doctor = (repo / "kit/.uak/bin/doctor").read_text(encoding="utf-8")
    for words in ("open codex here and approve the kit's hooks in /hooks",
                  "a changed hook is skipped until approved"):
        expect(words in doctor and words in body, "repeat doctor's instruction: " + words)
    for words in ("0.173.0", "trust", "no FAIL", "$uak-start", "first claim"):
        expect(words in body, "missing " + words)
    expect(body.index("--harness codex") < body.index("/hooks") < body.index(".uak/bin/doctor")
           < body.index("$uak-start") < body.index("wt new"), "order from install to first claim")


def commands_track_the_guide(repo, guide):
    from codex_proof_steps import quickstart

    lines = quickstart.commands(guide)
    expect([name for name, _ in lines] == NAMES, "missing or reordered shell command")
    for name, line in lines:
        expect(block(guide).count("`" + line + "`") == 1, "read " + name + " literally from the guide")
        for change in ("", line + " --unexpected", line + " && false", line.replace(" ", "  ", 1),
                       "<!-- " + line + " -->"):
            try:
                quickstart.commands(guide.replace(line, change))
            except ValueError:
                continue
            raise AssertionError("accepted a missing or changed " + name)
        visible = "`" + line + "`"
        try:
            quickstart.commands(guide.replace(visible, "<!-- " + visible + " -->"))
        except ValueError:
            continue
        raise AssertionError("accepted a hidden " + name)
    for extra in ("`git status`", "```sh\necho unchecked\n```", "    git status", "<code>git status</code>"):
        try:
            quickstart.commands(guide.replace(END, extra + "\n" + END))
        except ValueError:
            continue
        raise AssertionError("accepted an untested command")


STAND_IN = r'''
import json
import os
import sys
from pathlib import Path

args = sys.argv[1:]
if args == ["--version"]:
    print("codex-cli 0.174.0")
elif args == ["mcp", "list", "--json"]:
    root = Path.cwd().resolve()
    config = (Path(os.environ["CODEX_HOME"]) / "config.toml").read_text(encoding="utf-8")
    assert root.name == "project" and str(root) in config.replace("\\\\", "\\")
    assert 'trust_level = "trusted"' in config
    assert "[mcp_servers.uak]" in (root / ".codex/config.toml").read_text(encoding="utf-8")
    assert not (Path(os.environ["HOME"]) / "outside").exists()
    print(json.dumps([{"name": "uak", "enabled": not Path(__file__).with_name("disable").exists()}]))
else:
    sys.exit(7)
'''


def simulate(repo, disabled=False):
    with tempfile.TemporaryDirectory(prefix="quick start ") as tmp:
        home = Path(tmp).resolve()
        (home / "outside").touch()
        if disabled:
            (home / "disable").touch()
        cfg = home / ".codex"
        cfg.mkdir()
        original = b'# must stay outside the proof\n'
        (cfg / "config.toml").write_bytes(original)
        (home / "fake.py").write_text(STAND_IN, encoding="utf-8")
        fake = home / "codex"
        python = shlex.quote(Path(sys.executable).as_posix())
        fake.write_bytes(('#!/bin/sh\nexec %s "$(dirname "$0")/fake.py" "$@"\n' % python).encode())
        fake.chmod(0o755)
        (home / "codex.cmd").write_bytes(('@"' + sys.executable + '" "%~dp0fake.py" %*\r\n').encode())
        env = dict(os.environ, HOME=str(home), USERPROFILE=str(home), CODEX_HOME=str(cfg),
                   PATH=str(home) + os.pathsep + os.environ["PATH"], PYTHONDONTWRITEBYTECODE="1")
        result = subprocess.run([sys.executable, str(repo / "scripts/codex_proof.py"), "quickstart"],
                                cwd=str(repo), env=env, capture_output=True, text=True, timeout=300)
        outcome = "FAIL" if disabled else "PASS"
        expect(result.returncode == int(disabled) and "step quickstart: " + outcome in result.stdout,
               "quickstart failed: " + result.stdout[-1800:] + result.stderr[-300:])
        files = list((home / "uak-codex-proof").glob("quickstart-*.json"))
        expect(len(files) == 1, "missing quickstart result")
        report = json.loads(files[0].read_text(encoding="utf-8"))
        expect((cfg / "config.toml").read_bytes() == original, "the outer config changed")
        return [s for s in report["steps"] if s["name"] in NAMES]


def every_command_of_the_block_runs(repo, guide):
    steps = simulate(repo)
    ran = [(s["name"], s["result"]) for s in steps]
    expect(ran == [(n, "pass") for n in NAMES], "every guide line must run in order: %r" % ran)
    expect(steps[-1]["reason"] == "claimed-in-origin", "check the claim on the local remote")


def a_disabled_server_stops_before_the_claim(repo, guide):
    steps = simulate(repo, disabled=True)
    expect([s["name"] for s in steps] == NAMES, "account for every command, even after failure")
    expect([s["result"] for s in steps] == ["pass", "pass", "fail", "skip", "skip"],
           "stop when Codex reports a disabled uak server")
    expect(steps[2]["reason"] == "uak-not-enabled", "report why the server check failed")


def failed_command(repo, guide, target, code, reason, missing=None):
    """Exercise the real verifier, writer and printed block with one failed line. No extra installs."""
    import codex_proof
    from codex_proof_steps import quickstart

    lines = quickstart.commands(guide)
    task = lines[-1][1].split()[-1]
    called = []
    outputs = {"doctor": "Codex trusts this project\nDOCTOR PASS\n",
               "mcp": '[{"name":"uak","enabled":true}]', "next": task + " | AVAILABLE | P0\n"}

    def run(argv, cwd=None, timeout=None):
        if cwd is None:  # Metadata, Git setup and the two remote records. Never invoke the real CLI.
            text = "codex-cli 0.174.0" if argv[1:] == ["--version"] else ""
            if "show" in argv:
                record = argv[-1]
                state = "AVAILABLE" if record == missing else "CLAIMED"
                text = "State: %s\nID: %s\nOwner: %s\nBranch: feat/%s\n" % (
                    state, task, quickstart.AGENT, task.lower())
            return codex_proof.Ran(0, text, "", 0)
        name, command = lines[len(called)]
        expected = command.split()[1:]
        if name == "install":
            expected[0] = (repo / "install.sh").as_posix()
        expect(argv[1:] == expected, "wrong command for " + name)
        called.append(name)
        # Even convincing stdout and intact claim records cannot turn a nonzero exit into success.
        return codex_proof.Ran(code if name == target else 0, outputs.get(name, ""), "", 0)

    with tempfile.TemporaryDirectory(prefix="quick-failure-") as tmp:
        home = Path(tmp).resolve()
        env = {"HOME": str(home), "USERPROFILE": str(home), "CODEX_HOME": str(home / ".codex")}
        output = io.StringIO()
        with patch.dict(os.environ, env), patch.object(quickstart, "publish_plan"), redirect_stdout(output):
            proof = codex_proof.Proof("quickstart")
            proof.codex = "codex"
            proof.run = run
            status = codex_proof.run_locked(proof, quickstart, "quickstart", [], home)
        text = output.getvalue()
        pos = NAMES.index(target)
        expect(status == 1 and "step quickstart: FAIL" in text and
               "\nFAIL %s %s " % (target, reason) in text, "wrong failure for %s: %s" % (target, text))
        expect(called == NAMES[:pos + 1], "ran past %s: %s" % (target, called))
        report = json.loads(next(home.glob("quickstart-*.json")).read_text(encoding="utf-8"))
        steps = [(s["name"], s["result"]) for s in report["steps"] if s["name"] in NAMES]
        expected = ["pass"] * pos + ["fail"] + ["skip"] * (len(NAMES) - pos - 1)
        expect(steps == list(zip(NAMES, expected)), "wrong results after %s: %s" % (target, steps))


def a_nonzero_exit_fails_its_own_line(repo, guide):
    for name in NAMES:
        failed_command(repo, guide, name, 47, "exit-47")


def a_successful_command_must_claim_both_records(repo, guide):
    from codex_proof_steps import quickstart

    task = quickstart.commands(guide)[-1][1].split()[-1]
    for folder in ("claims", "tasks"):
        failed_command(repo, guide, "claim", 0, "missing-claim", "claims:%s/%s.md" % (folder, task))


TESTS = (the_codex_block_is_at_most_fifteen_lines, the_block_names_trust_and_hooks,
         commands_track_the_guide, every_command_of_the_block_runs, a_disabled_server_stops_before_the_claim,
         a_nonzero_exit_fails_its_own_line, a_successful_command_must_claim_both_records)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append", choices=[case.__name__ for case in TESTS])
    args = parser.parse_args()
    repo = args.package.resolve().parent
    sys.path.insert(0, str(repo / "scripts"))
    guide = (repo / "docs/GUIDE.md").read_text(encoding="utf-8")
    failed = 0
    for case in TESTS:
        if args.case and case.__name__ not in args.case:
            continue
        start = time.monotonic()
        try:
            case(repo, guide)
        except Exception as exc:
            failed += 1
            print("FAIL %s (%s: %s)" % (case.__name__, type(exc).__name__, exc))
        else:
            print("PASS %s (%.2fs)" % (case.__name__, time.monotonic() - start))
    print("CODEX_QUICKSTART_RESULT %s failed=%d skipped=0" % ("FAIL" if failed else "PASS", failed))
    return int(bool(failed))


if __name__ == "__main__":
    sys.exit(main())
