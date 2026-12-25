#!/usr/bin/env python3
"""UAK-455: a heartbeat counts the task's work and its merge, excluding the base's history."""
import argparse
import tempfile
from pathlib import Path

from test_hack import Runner, expect, resolve_binary

# Exercise the heartbeat's real record writer with local refs only.
PROGRESS = r'''set -u
UAK_BIN=$1 REMOTE=$2 BASE=$3 ROOT=$PWD TXROOT=$PWD/.git TX=$PWD/.git ID=HACK-001 NOW=1000000
. "$UAK_BIN/lib/core.sh" && . "$UAK_BIN/lib/tx.sh" && . "$UAK_BIN/lib/claim.sh" || exit 2
RECORD=$TXROOT/task.md
printf 'Worktree: %s\nBranch: task\nTask-Base: %s\n' "$ROOT" "$4" > "$RECORD"
task_progress
cat "$RECORD"
'''


def progress_ignores_base_commits(r):
    repo = r.scratch / "project"
    repo.mkdir()
    for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY"):
        r.env.pop(key, None)
    for role in ("AUTHOR", "COMMITTER"):
        r.env["GIT_%s_NAME" % role] = "Fixture"
        r.env["GIT_%s_EMAIL" % role] = "fixture@example.invalid"

    def git(*args):
        return r.g(repo, *args).stdout.strip()

    def check(remote, base, count):
        result = r.run([r.bash, "-c", PROGRESS, "progress", (r.package / ".uak/bin").as_posix(),
                        remote, base, claimed], cwd=repo)
        lines = [line for line in result.stdout.splitlines() if line.startswith("Progress: ")]
        prefix = "Progress: %d commit(s) since the claim · last: %s (" % (count, git("log", "-1", "--format=%h %s"))
        expect(len(lines) == 1 and lines[0].startswith(prefix) and
               lines[0].endswith(") · 0 uncommitted tracked file(s) · at 1000000"),
               "Expected: %s for %s/%s, got %r" % (prefix, remote, base, lines))

    git("init", "-q", "-b", "main")
    git("commit", "-qm", "Common history", "--allow-empty")
    git("checkout", "-qb", "task")
    # A commit already present at claim time but absent from the remote base.
    git("commit", "-qm", "Before the claim", "--allow-empty")
    claimed = git("rev-parse", "HEAD")
    for i in range(2):
        git("commit", "-qm", "Task change %d" % i, "--allow-empty")
    check("origin", "main", 2)  # No remote-tracking ref yet: keep the count from Task-Base.

    git("checkout", "-q", "main")
    for i in range(5):
        git("commit", "-qm", "Base change %d" % i, "--allow-empty")
    git("update-ref", "refs/remotes/origin/main", "HEAD")
    git("checkout", "-q", "task")
    git("merge", "-q", "--no-ff", "-m", "Merge base", "main")
    check("origin", "main", 3)

    # A different base and remote, with origin/main pointing at the task itself.
    git("update-ref", "refs/remotes/team/release/stable", "main")
    git("update-ref", "refs/remotes/origin/main", "HEAD")
    check("team", "release/stable", 3)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", choices=[progress_ignores_base_commits.__name__])
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="uak-progress-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        try:
            progress_ignores_base_commits(runner)
        except Exception as exc:
            print("FAIL progress_ignores_base_commits (%s)" % exc)
            print("PROGRESS_OWN_COMMITS_RESULT FAIL failed=1")
            return 1
    print("PASS progress_ignores_base_commits (2 before merge, 3 after, default and custom base)")
    print("PROGRESS_OWN_COMMITS_RESULT PASS failed=0")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
