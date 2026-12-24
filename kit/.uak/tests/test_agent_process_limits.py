#!/usr/bin/env python3
"""UAK-435: check the instructions agents receive after a review job outlived its turn (2026-12-07)."""
import argparse
import subprocess
import sys
from pathlib import Path


def expect(ok, message):
    if not ok:
        raise AssertionError(message)


def prompts(package):
    for agent in ("uak-reviewer", "uak-runner", "security-reviewer"):
        for harness in ("claude", "codex", "cursor", "gemini"):
            ext = "toml" if harness == "codex" else "md"
            path = package / ("." + harness) / "agents" / (agent + "." + ext)
            text = path.read_text(encoding="utf-8")
            if harness == "codex":
                text = text.split('developer_instructions = """', 1)[1].split('"""', 1)[0]
            else:
                text = text.split("\n---\n", 1)[1]
            yield path.relative_to(package), text


def each_agent_file_carries_the_process_limits(package):
    sections = {}
    for path, text in prompts(package):
        heading = "\n## Process limits\n"
        expect(text.count(heading) == 1, f"{path} needs one process limits section")
        section = text.split(heading)[1].split("\n## ", 1)[0].strip()
        sections[path] = " ".join(section.split())
    expect(len(sections) == 12 and len(set(sections.values())) == 1,
           "the three agents must share the same process limits across all four harnesses")
    limits = next(iter(sections.values()))
    for rule in ("Set a time limit for every command", "Never execute generated, fuzzed or mutated commands",
                 'bash .uak/bin/guard check "$command"', "Before reporting, list the processes you started",
                 "stop only those still running", "including servers", "Leave nothing running when your turn ends"):
        expect(rule in limits, f"missing process limit: {rule}")
    gen = package.parent / "scripts/gen_harness.py"
    result = subprocess.run([sys.executable, str(gen), "--check"], capture_output=True, text=True,
                            encoding="utf-8", errors="replace", timeout=60)
    expect(result.returncode == 0, "gen_harness.py --check: " + result.stdout + result.stderr)


def no_agent_is_told_to_leave_a_job_running(package):
    for path, text in prompts(package):
        body = " ".join(text.lower().split())
        expect("in the background" not in body, f"{path} still permits background jobs")
        if path.stem == "uak-reviewer":
            expect("10-minute timeout" in body, f"{path} must keep the smoke timeout")
        if path.stem == "uak-runner":
            expect("stop the server before reporting" in body, f"{path} must stop its server before reporting")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    args = parser.parse_args()
    failed = 0
    for test in (each_agent_file_carries_the_process_limits, no_agent_is_told_to_leave_a_job_running):
        try:
            test(args.package.resolve())
            print("PASS", test.__name__)
        except AssertionError as exc:
            failed += 1
            print(f"FAIL {test.__name__} (AssertionError: {exc})")
    print("AGENT_PROCESS_LIMITS_RESULT %s failed=%d" % ("FAIL" if failed else "PASS", failed))
    return int(bool(failed))


if __name__ == "__main__":
    sys.exit(main())
