#!/usr/bin/env python3
"""UAK-431: scripts/codex_proof.py promises Python 3.8+, including every step it loads by name.
Read the sources without importing the runner or starting Codex. The shared scan_source checks both
the 3.8 grammar (ast.parse with feature_version=(3, 8)) and known uses of newer APIs."""
import argparse
import time
from pathlib import Path

from test_hack import expect
from test_python38_compat import scan_source


def codex_proof_scripts_read_as_python_38(package):
    repo = package.parent
    runner = repo / "scripts/codex_proof.py"
    steps = sorted(repo.glob("scripts/codex_proof_steps/*.py"))
    expect(runner.is_file(), "missing scripts/codex_proof.py")
    expect(steps, "no steps found in scripts/codex_proof_steps/*.py")
    findings = []
    for path in [runner] + steps:
        for line, what in scan_source(path.read_text(encoding="utf-8")):
            findings.append("%s:%d: %s" % (path.relative_to(repo).as_posix(), line, what))
    expect(not findings, "the Codex proof requires Python 3.8 compatibility:\n  " + "\n  ".join(findings))
    return "runner and %d steps scanned" % len(steps)


def main():
    test = codex_proof_scripts_read_as_python_38
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append", choices=[test.__name__])
    args = parser.parse_args()
    started = time.monotonic()
    try:
        note = test(args.package.resolve())
    except Exception as exc:  # noqa: BLE001
        print("FAIL %s (%s)" % (test.__name__, exc))
        print("PYTHON38_COMPAT_SCRIPTS_RESULT FAIL failed=1")
        return 1
    print("PASS %s (%s, %.2fs)" % (test.__name__, note, time.monotonic() - started))
    print("PYTHON38_COMPAT_SCRIPTS_RESULT PASS failed=0")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
