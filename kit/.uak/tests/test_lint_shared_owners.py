#!/usr/bin/env python3
"""UAK-461: a skeleton with web/package-lock.json passed plan and lint, then its claim was refused.
Exercise both commands before a code map exists, with real Git and only a disposable local remote."""
import argparse
import tempfile
import time
from pathlib import Path

from test_coordination import config
from test_hack import Runner, resolve_binary


WARNING = ("LINT WARNING: {task} holds {path}, a shared resource (lock file, workflow, migration) with no OWNERS row: "
           "the claim will refuse it; add the row ({path} | {task}) to .uak/OWNERS.md")


def check_both(r, name, paths, expected, owners=(), reads=None):
    f = r.fixture(name, paths={"HACK-001": paths}, count=1, owners={p: "HACK-001" for p in owners})
    config(f, Plan_Channel="claims")
    root = f.worktrees[0]
    tasks = root / ".uak/TASKS.md"
    text = tasks.read_text(encoding="utf-8")
    if reads:
        text = text.replace("- **Verify:**", "- **Reads:** " + reads + "\n- **Verify:**")
        tasks.write_text(text, encoding="utf-8")
    # A new plan may bring its own owner rows. Use a different folder so the existing rows cannot cover it.
    plan = root / "plan.md"
    draft = text.replace("HACK-001", "HACK-002").replace("web/", "app/")
    if owners:
        draft += "\n# Owners\n\n| Pattern | Owner task |\n|---|---|\n"
        for pattern in owners:
            draft += "| `%s` | HACK-002 |\n" % pattern.replace("web/", "app/")
    plan.write_text(draft, encoding="utf-8")
    lint = f.hack(0, "lint", allowed=None)
    check = f.hack(0, "plan", plan, "--check", allowed=None)
    for result, marker, task, folder in ((lint, "LINT_OK", "HACK-001", "web/"),
                                         (check, "OK plan --check | 1 tasks", "HACK-002", "app/")):
        output = result.stdout + result.stderr
        assert result.returncode == 0 and marker in result.stdout, "%s must still succeed: %s" % (marker, output[-1200:])
        got = sorted(line for line in output.splitlines() if "a shared resource" in line)
        want = sorted(WARNING.format(task=task, path=p.replace("web/", folder)) for p in expected)
        assert got == want, "%s expected %r, got %r" % (marker, want, got)


def lint_and_claim_check_the_same_names(r):
    # A whole component (/name/) or a suffix (.lock/) is the literal part of the claim's shell pattern.
    lib = r.package / ".uak/bin/lib"
    claim = (lib / "backlog.sh").read_text(encoding="utf-8").split("check_owners() {", 1)[1]
    globs = claim.split('case "/$path/" in', 1)[1].split(")", 1)[0].strip().split("|")
    hint = (lib / "lint.sh").read_text(encoding="utf-8").split("lint_paths_hint() {", 1)[1]
    names = hint.split("local shared='", 1)[1].split("'", 1)[0].split()
    lint = {("*" if name.startswith("/") else "*/*") + name + "*" for name in names}
    assert lint == set(globs), "shared names differ between lint and check_owners: %r" % (lint ^ set(globs))


def a_shared_file_without_owner_warns(r):
    shared = ["web/package-lock.json", "web/migrations/001.sql", ".github/workflows/build.yml", "web/yarn.lock",
              "web/npm-shrinkwrap.json", "web/lockfiles/build.txt", "web/bun.lockb", "web/pnpm-lock.yaml",
              "web/go.sum", "web/gradle.lockfile", "web/db/migration/v1.sql", "web/contracts/api.json",
              "web/types/a.ts", "web/shared-types/b.ts", ".gitlab-ci.yml", "azure-pipelines.yml"]
    check_both(r, "missing", "src/main.py, `web/package-lock.json`, " + ", ".join(shared[1:]), shared,
               owners=["web/other/package-lock.json"])


def an_owners_row_silences_it(r):
    check_both(r, "owned", "web/package-lock.json, web/migrations/001.sql, web/sub/go.sum", [],
               owners=["web/package-lock.json", "web/migrations/**", "./web/sub/"])


def plain_files_never_warn(r):
    # These kit paths are protected by the merge gate but accepted by check_owners without a row.
    check_both(r, "ordinary", "src/main.py, web/package-lock.json.bak, web/mytypes/user.ts, web/go.sum.txt, "
               ".uak/bin/lib/wait.sh, .uak/bin/lib/status.sh, .githooks/pre-commit, hackathon.md", [],
               reads="web/package-lock.json")


TESTS = [lint_and_claim_check_the_same_names, a_shared_file_without_owner_warns, an_owners_row_silences_it,
         plain_files_never_warn]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    failed = 0
    with tempfile.TemporaryDirectory(prefix="uak-lint-owners-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        for test in TESTS:
            if args.case and test.__name__ not in args.case:
                continue
            started = time.monotonic()
            try:
                test(runner)
                print("PASS %s (%.2fs)" % (test.__name__, time.monotonic() - started))
            except Exception as exc:  # noqa: BLE001
                failed += 1
                print("FAIL %s (%s: %s)" % (test.__name__, type(exc).__name__, exc))
    print("LINT_SHARED_OWNERS_RESULT %s failed=%d" % ("FAIL" if failed else "PASS", failed))
    return int(bool(failed))


if __name__ == "__main__":
    raise SystemExit(main())
