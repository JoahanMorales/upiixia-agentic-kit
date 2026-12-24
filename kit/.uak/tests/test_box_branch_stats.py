#!/usr/bin/env python3
"""UAK-469: stats and garden count both days across a move from claims to claims-box.

Each case builds a local bare remote by hand. The stats checkout has never fetched the box
branch. Garden starts with both remote-tracking refs, as it can read them offline.
"""
import argparse
import subprocess
import tempfile
from pathlib import Path

from test_box_branch_readers import bb, tokens
from test_hack import Runner, expect, resolve_binary


def usage(day, claims, done):
    return "- %sT10:00Z | v7.0 | claude | sprint | auto | usage | calls | claim:%d done:%d | fix: -" % (day, claims, done)


DAY_ONE = "2026-12-01"
DAY_TWO = "2026-12-02"
CLAIMS = {
    "tasks/HACK-001.md": "ID: HACK-001\nState: CLAIMED\n",
    "tokens/mac-a.md": tokens("mac-a", [("HACK-001", 1000000)], DAY_ONE + "T12:00Z"),
    "blackbox/2026-12-01-11111.md": "\n".join([
        usage(DAY_ONE, 2, 1), bb(DAY_ONE, 1, "shared"), bb(DAY_ONE, 2, "shared"),
        bb(DAY_ONE, 3, "across days"), ""]),
}
BOX = {
    "tokens/mac-b.md": tokens("mac-b", [("HACK-002", 2000000)], DAY_TWO + "T12:00Z"),
    "blackbox/2026-12-02-22222.md": "\n".join([
        usage(DAY_TWO, 3, 4), bb(DAY_TWO, 1, "shared"), bb(DAY_TWO, 2, "across days"), ""]),
    # A record on the box branch cannot change the task count.
    "tasks/HACK-002.md": "ID: HACK-002\nState: REVIEW\n",
}

# Complete reports from the claims-only layout. One scope and one harness keep awk order deterministic.
STATS = """UAK STATS · claims commits 1
tasks: CLAIMED 1
lease recoveries: 0
tokens: 1.0M · cache hit 0% · by harness: claude 1.0M · by scope: task 1.0M · top task HACK-001 1.0M
harness adoption (agent calls per task; lens = map lines the hooks pushed):
  claude: 2 claims · 1 done · map 0.0/task · lens 0.0/task · wait 0.0/done · polls 0.0/done · checkpoint 0.0/task · learn 0 · recall 0
"""
GARDEN = """INSTRUCTIONS (read every session; small wins: about 100 lines that point elsewhere)

DRIFT (docs that name what does not exist)
  none

LESSONS (uak learn) whose paths are gone
  no lessons on claims (or no claims fetched)

USE (uak commands called on this machine; hooks excluded)
  fewer than 200 calls recorded yet (uak counts its calls unless Blackbox: off)

REPEATS (black box lines seen 2 or more times)
  ×2 error · uak claim · shared

CORRECTIONS (human messages in the last 14 days that correct an agent; turn the repeated ones into checks)
  none found (Claude Code transcripts of this repository, last 14 days)

GARDEN: 0 item(s) to prune. Prune before you add; after a big change, run the suite and this again.
"""


def with_trailing_space(r, src):
    """Build the odd name in a Git tree. Windows cannot create that name in a checkout."""
    def tree(entries):
        out = subprocess.run([r.git, "mktree", "-z"], cwd=src, env=r.env, input=entries.encode("utf-8"),
                             capture_output=True, timeout=30, check=True)
        return out.stdout.decode("ascii").strip()

    # If a reader trims the final space, it counts mac-b twice and loses mac-a.
    blob = r.g(src, "rev-parse", "HEAD:tokens/mac-b.md").stdout.strip()
    entries = r.g(src, "ls-tree", "-z", "HEAD:tokens").stdout
    tokens_tree = tree(entries + "100644 blob %s\tmac-a.md \0" % blob)
    old = r.g(src, "rev-parse", "HEAD:tokens").stdout.strip()
    root = tree(r.g(src, "ls-tree", "-z", "HEAD").stdout.replace(old + "\ttokens\0", tokens_tree + "\ttokens\0"))
    commit = r.g(src, "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                 "commit-tree", root, "-m", "Trailing space in a token name").stdout.strip()
    paths = r.g(src, "ls-tree", "-rz", "--name-only", commit).stdout.split("\0")
    expect("tokens/mac-a.md " in paths and "tokens/mac-a.md" in paths, "missing distinct names in fixture")
    return commit


def project(r, name, with_box=True, claims=CLAIMS, box=BOX, trailing_space=False):
    root = r.scratch / name
    root.mkdir()
    remote = root / "board.git"
    r.g(root, "init", "-q", "--bare", remote)
    for branch, files in (("claims", claims), ("claims-box", box)):
        if branch == "claims-box" and not with_box:
            continue
        src = root / branch
        r.g(root, "init", "-q", src)
        for path, text in files.items():
            target = src / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(text.encode("utf-8"))
        r.g(src, "add", ".")
        # The two commits need a deterministic order when their token headers tie.
        day = DAY_TWO if branch == "claims" else DAY_ONE
        r.run([r.git, "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid", "commit", "-qm", branch],
              cwd=src, env={"GIT_COMMITTER_DATE": day + "T15:00:00Z"})
        tip = with_trailing_space(r, src) if trailing_space and branch == "claims-box" else "HEAD"
        r.g(src, "push", "-q", remote, tip + ":refs/heads/" + branch)
    checkout = root / "project"
    r.g(root, "init", "-q", checkout)
    r.g(checkout, "remote", "add", "board", remote)
    return checkout


def check_report(r, checkout, command, expected):
    # Capture bytes, including the last newline. A warning on stderr is a change too.
    env = dict(r.env, UAK_REMOTE="board", UAK_BASE="main", CLAUDE_CONFIG_DIR=str(r.scratch / "empty-claude"))
    out = subprocess.run([r.bash, (r.package / ".uak/bin" / command).as_posix()], cwd=checkout, env=env,
                         capture_output=True, timeout=60)
    expect(out.returncode == 0 and not out.stderr, "%s exit %d, stderr %r" % (command, out.returncode, out.stderr[:600]))
    expect(out.stdout == expected.encode("utf-8"), "expected: %s report %r, got %r" % (command, expected, out.stdout[:1200]))


def stats_counts_both_branches(r):
    checkout = project(r, "stats")
    combined = STATS.replace("1.0M", "3.0M").replace("HACK-001 3.0M", "HACK-002 2.0M")
    combined = combined.replace("2 claims · 1 done", "5 claims · 5 done")
    check_report(r, checkout, "stats", combined)
    return "3.0M tokens, 5 claims, 5 done, task records from claims only"


def garden_reads_both(r):
    checkout = project(r, "garden")
    r.g(checkout, "fetch", "-q", "board")
    combined = GARDEN.replace("×2 error · uak claim · shared",
                              "×3 error · uak claim · shared\n  ×2 error · uak claim · across days")
    check_report(r, checkout, "garden", combined)
    return "one pair exists only across days, the other line occurs three times"


def no_box_branch_changes_nothing(r):
    checkout = project(r, "claims-only", with_box=False)
    r.g(checkout, "fetch", "-q", "board")
    check_report(r, checkout, "stats", STATS)
    check_report(r, checkout, "garden", GARDEN)
    return "both complete reports byte for byte, empty stderr"


def overlapping_reports_are_counted_once(r):
    # Each branch has one stale token snapshot. One log grew on the box branch.
    # Another machine switched branches partway through a day, leaving two distinct logs.
    claims, box = CLAIMS.copy(), BOX.copy()
    claims["tokens/mac-b.md"] = tokens("mac-b", [("HACK-008", 8000000)], DAY_ONE + "T08:00Z")
    box["tokens/mac-a.md"] = tokens("mac-a", [("HACK-009", 9000000)], DAY_ONE + "T08:00Z")
    grown = "blackbox/2026-12-01-11111.md"
    split = "blackbox/2026-12-02-33333.md"
    box[grown] = claims[grown] + usage(DAY_ONE, 6, 6) + "\n" + bb(DAY_ONE, 4, "shared") + "\n"
    claims[split] = usage(DAY_TWO, 1, 1) + "\n" + bb(DAY_TWO, 1, "split") + "\n"
    box[split] = "\n".join([usage(DAY_TWO, 4, 1), bb(DAY_TWO, 2, "split"), bb(DAY_TWO, 3, "split"), ""])
    checkout = project(r, "overlap", claims=claims, box=box, trailing_space=True)
    combined = STATS.replace("1.0M", "3.0M").replace("HACK-001 3.0M", "HACK-002 2.0M")
    check_report(r, checkout, "stats", combined.replace("2 claims · 1 done", "16 claims · 13 done"))
    r.g(checkout, "fetch", "-q", "board")
    repeated = ("×4 error · uak claim · shared\n  ×3 error · uak claim · split\n"
                "  ×2 error · uak claim · across days")
    check_report(r, checkout, "garden", GARDEN.replace("×2 error · uak claim · shared", repeated))
    return "one bill per machine, trailing space ignored, one growing log, both parts of a split day"


def filenames_cannot_override_commit_dates(r):
    # Git prints this name before tokens/mac-a.md. It must not switch the log reader to the box branch.
    claims = CLAIMS.copy()
    claims["B 1"] = "unrelated file\n"
    box = {"tokens/mac-a.md": tokens("mac-a", [("HACK-009", 9000000)], DAY_ONE + "T12:00Z")}
    checkout = project(r, "header-name", claims=claims, box=box)
    check_report(r, checkout, "stats", STATS)
    return "equal token stamps, the later commit on claims wins despite the file named B 1"


TESTS = [no_box_branch_changes_nothing, stats_counts_both_branches, garden_reads_both,
         overlapping_reports_are_counted_once, filenames_cannot_override_commit_dates]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", choices=[test.__name__ for test in TESTS])
    args = parser.parse_args()
    failed = 0
    with tempfile.TemporaryDirectory(prefix="uak-box-stats-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp).resolve(), resolve_binary("bash"), resolve_binary("git"))
        for test in TESTS:
            if args.case and test.__name__ != args.case:
                continue
            try:
                print("PASS %s (%s)" % (test.__name__, test(runner)))
            except Exception as exc:  # noqa: BLE001
                failed += 1
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:2500]))
    print("BOX_BRANCH_STATS_RESULT %s failed=%d" % ("FAIL" if failed else "PASS", failed))
    return int(bool(failed))


if __name__ == "__main__":
    raise SystemExit(main())
