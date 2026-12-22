#!/usr/bin/env python3
"""UAK-396: follow each CLI correction in an isolated task worktree and read the next event."""
import argparse
import tempfile
from pathlib import Path

from test_hack import Runner, resolve_binary
from test_worktree_identity import event, fixture, gitdir, kept, main_files, uak, wt_new


def the_stated_fix_changes_a_kept_model(r):
    rows = (r.package / ".uak/docs/CLI.md").read_text(encoding="utf-8").splitlines()
    fixes = (("UAK_HARNESS", "uak-harness", "H", "harness-new"), ("UAK_MODEL", "uak-model", "M", "model-2.1"))
    for variable, filename, placeholder, _ in fixes:
        matches = [line for line in rows if line.startswith("| `%s` |" % variable)]
        assert len(matches) == 1, "expected one CLI row for " + variable
        steps = ("delete `%s`" % filename, "`git rev-parse --absolute-git-dir`",
                 "`%s=%s bash .uak/bin/uak status` once" % (variable, placeholder))
        remaining = matches[0]
        for step in steps:
            assert step in remaining, "%s is missing this correction step: %s" % (variable, step)
            remaining = remaining.split(step, 1)[1]

    # Run only the known commands above, never shell text taken from the document.
    # A caller in a Git hook can redirect even the fixture's first git init into its own repository.
    for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY",
                "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_QUARANTINE_PATH"):
        r.env.pop(key, None)
    r.env["UAK_BASE"] = "main"
    f = fixture(r, "kept-fix")
    wt, _ = wt_new(f, "HACK-001", "ana-1", UAK_HARNESS="harness-old", UAK_MODEL="model-1")
    gd = gitdir(f, wt).resolve()
    gd.relative_to(f.base.resolve())  # never unlink anything outside this disposable repository
    expected = ["harness-old\n", "model-1\n"]
    assert kept(f, wt) == tuple(expected), "the task must start with both old values"
    for i, (variable, filename, _, value) in enumerate(fixes):
        (gd / filename).unlink()
        result = uak(f, wt, "status", **{variable: value})
        assert result.returncode == 0, result.stdout + result.stderr
        expected[i] = value + "\n"
        assert kept(f, wt) == tuple(expected), "correcting %s must preserve the other value" % variable

    result = uak(f, wt, "log", "HACK-001", "after both corrections")
    assert result.returncode == 0, result.stdout + result.stderr
    recorded = event(f, "HACK-001", "after both corrections")
    assert "Harness: harness-new | Model: model-2.1" in recorded, "a bare command must use both corrections: " + recorded
    assert not main_files(f), "the fixture's main checkout must stay untouched"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="uak-kept-fix-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        try:
            the_stated_fix_changes_a_kept_model(runner)
        except Exception as exc:  # noqa: BLE001
            print("FAIL the_stated_fix_changes_a_kept_model (%s: %s)" % (type(exc).__name__, exc))
            print("KEPT_IDENTITY_FIX_RESULT FAIL failed=1")
            return 1
    print("PASS the_stated_fix_changes_a_kept_model")
    print("KEPT_IDENTITY_FIX_RESULT PASS failed=0")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
