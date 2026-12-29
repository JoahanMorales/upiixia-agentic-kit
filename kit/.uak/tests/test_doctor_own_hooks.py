#!/usr/bin/env python3
"""UAK-395: check the source checkout's commit-msg wrapper and special settings paths in a real install."""
import argparse
import os
import shutil
import tempfile
import time
from pathlib import Path

from test_doctor_stability import fresh, mentioning
from test_hack import Runner, resolve_binary
from test_hooks_health import cfg, doctor, light

HOOK = ".githooks/commit-msg"
RESTORE = "git checkout origin/main -- " + HOOK
SETTINGS = ".claude/settings.json"


def the_own_commit_msg_hook_missing_is_said(r):
    d = light(r, "own-commit-msg")
    for folder in (".githooks", "kit/.githooks"):
        (d / folder).mkdir(parents=True)
        for name in ("pre-commit", "pre-push", "commit-msg"):
            shutil.copy(r.package.parent / folder / name, d / folder / name)
    cfg(r, d, ".githooks")
    wrapper = d / HOOK

    def check(reason):
        out = doctor(r, d)
        lines = mentioning(out, HOOK)
        if reason is None:
            if lines:
                raise AssertionError("healthy wrapper: %s" % lines)
        elif len(lines) != 1 or not lines[0].startswith("WARN") or reason not in lines[0] or RESTORE not in lines[0]:
            raise AssertionError("expected one actionable WARN for %s (%s), got %s" % (HOOK, reason, lines))
        if "\nDOCTOR " not in out.stdout:
            raise AssertionError("doctor did not finish: " + out.stderr[-500:])

    check(None)
    wrapper.unlink()
    check("missing")
    if wrapper.exists():
        raise AssertionError("doctor recreated the missing wrapper")
    cfg(r, d, None)  # The wrapper is still missing even when the hooks path needs attention too.
    check("missing")
    if os.name != "nt":
        cfg(r, d, ".githooks")
        shutil.copy(r.package.parent / HOOK, wrapper)
        wrapper.chmod(0o644)
        check("not executable")
        if os.access(wrapper, os.X_OK):
            raise AssertionError("doctor changed the wrapper mode without --fix")
    return "healthy, missing, " + ("mode check unavailable" if os.name == "nt" else "not executable")


def a_fifo_settings_file_is_named_not_read(r):
    d = fresh(r, "special-settings", "marathon", "--harness", "claude")
    path = d / SETTINGS
    path.unlink()
    checked = []

    def check(kind):
        started = time.monotonic()
        out = r.run([r.bash, ".uak/bin/doctor"], cwd=d, allowed=(0, 1), timeout=10)
        elapsed = time.monotonic() - started
        lines = mentioning(out, SETTINGS, kind)
        if elapsed >= 10 or "\nDOCTOR " not in out.stdout or len(lines) != 1 or not lines[0].startswith("WARN"):
            raise AssertionError("expected %s WARN and completion in under 10s (%.2fs): %s" %
                                 (kind, elapsed, mentioning(out, SETTINGS)))
        checked.append("%s %.2fs" % (kind, elapsed))

    if hasattr(os, "mkfifo"):
        os.mkfifo(str(path))  # No writer. Opening this for reading would block until the timeout.
        check("FIFO")
        path.unlink()
    else:
        checked.append("FIFO unavailable")
    path.mkdir()
    check("directory")
    path.rmdir()
    try:
        path.symlink_to(path.name)
    except OSError:
        if os.name != "nt":
            raise
        checked.append("symlink unavailable")
    else:
        check("link loop")
    return ", ".join(checked)


TESTS = [the_own_commit_msg_hook_missing_is_said, a_fifo_settings_file_is_named_not_read]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append", choices=[test.__name__ for test in TESTS])
    args = parser.parse_args()
    failed = 0
    with tempfile.TemporaryDirectory(prefix="uak-doctor-own-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        # A Git hook can export paths into the calling repository. Keep git init and config in scratch.
        for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY",
                    "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_QUARANTINE_PATH"):
            runner.env.pop(key, None)
        for test in TESTS:
            if args.case and test.__name__ not in args.case:
                continue
            started = time.monotonic()
            try:
                note = test(runner)
                print("PASS %s (%s, %.2fs)" % (test.__name__, note, time.monotonic() - started))
            except Exception as exc:
                failed += 1
                print("FAIL %s (%s: %s)" % (test.__name__, type(exc).__name__, str(exc)[:3000]))
    print("DOCTOR_OWN_HOOKS_RESULT %s failed=%d" % ("FAIL" if failed else "PASS", failed))
    return int(bool(failed))


if __name__ == "__main__":
    raise SystemExit(main())
