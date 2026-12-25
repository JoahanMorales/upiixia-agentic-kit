#!/usr/bin/env python3
"""UAK-361: move a disposable main checkout and its task worktrees away from their recorded paths."""
import argparse
import os
import shutil
import tempfile
from functools import lru_cache
from pathlib import Path

from test_hack import Runner, expect, resolve_binary

TASKS = {"HACK-001": "ana-1", "HACK-002": "bob-1"}


def field(text, name):
    values = [line.split(": ", 1)[1] for line in text.splitlines() if line.startswith(name + ": ")]
    expect(len(values) == 1, "expected one %s in %s" % (name, text[:800]))
    return values[0]


def same_path(actual, expected):
    # Git Bash may use /c/... or a short name for the temporary directory.
    if os.name == "nt":
        return actual.replace("\\", "/").rstrip("/").lower().endswith(
            "/" + expected.parent.name.lower() + "/" + expected.name.lower())
    return Path(actual).resolve() == expected.resolve()


def command(r, root, tool, *args, agent="observer-1", now=1000300, allowed=(0,)):
    env = {"UAK_AGENT": agent, "UAK_NOW": str(now), "UAK_REMOTE": "origin", "UAK_CACHE": "off"}
    return r.run([r.bash, ".uak/bin/" + tool, *args], cwd=root, env=env, allowed=allowed)


@lru_cache(maxsize=2)
def moved(r, foreign=False):
    # The seed is itself a main checkout of the local bare remote. Do not add Runner's extra worktrees.
    f = r.fixture("foreign" if foreign else "owned", paths={"HACK-001": "one.txt", "HACK-002": "two.txt"}, count=0)
    old = f.seed
    old_wts = old.with_name(old.name + "-wt")
    root = f.base / "moved project"
    wts = root.with_name(root.name + "-wt")
    expect(r.scratch.resolve() in old.resolve().parents, "move only a fixture checkout")
    for task, owner in TASKS.items():
        result = command(r, old, "wt", "new", task, "--agent", owner, agent="", now=1000200)
        expect("WT_READY" in result.stdout, "wt new failed: " + result.stdout + result.stderr)
        checkout = old_wts / task.lower()
        claim = f.show("claims/%s.md" % task)
        expect(same_path(field(claim, "Worktree"), checkout), "the initial claim: " + claim)
        (checkout / "unfinished.txt").write_text(task, encoding="utf-8")
    old.rename(root)
    old_wts.rename(wts)
    if foreign:
        # The old location is gone. A handover can update the remote claim but not the moved .uak-env.
        command(r, root, "uak", "handover", "HACK-001", "--to", "carol-1", agent="ana-1", now=1000250)
        expect("UAK_AGENT=ana-1" in (wts / "hack-001/.uak-env").read_text(encoding="utf-8"), "stale local owner")
        (wts / "hack-002").rename(f.base / "elsewhere")
    before = {task: f.show("claims/%s.md" % task) for task in TASKS}
    result = command(r, root, "wt", "repair", allowed=None)
    return f, root, wts, before, result


def report(result, task):
    rows = [line.lower() for line in result.stdout.splitlines() if task.lower() in line.lower()]
    expect(len(rows) == 1, "Expected: one repair line for %s, got %s" % (task, result.stdout + result.stderr))
    return rows[0]


def repair_fixes_the_git_links(r):
    _, root, wts, _, result = moved(r)
    expect(result.returncode == 0, "Expected: wt repair restores the moved checkouts: " + result.stdout + result.stderr)
    help_text = command(r, root, "wt", "help").stdout
    expect("wt repair" in help_text, "wt help must list repair: " + help_text)
    listing = r.g(root, "worktree", "list", "--porcelain").stdout
    paths = [line[9:] for line in listing.splitlines() if line.startswith("worktree ")]
    for task in TASKS:
        path = wts / task.lower()
        expect(any(same_path(p, path) for p in paths), "new worktree absent from git worktree list: " + listing)
        top = r.g(path, "rev-parse", "--show-toplevel").stdout.strip()
        expect(same_path(top, path), "the reverse link points to " + top)
        expect(r.g(path, "symbolic-ref", "--short", "HEAD").stdout.strip() == "feat/" + task.lower(), "wrong branch")
        expect((path / "unfinished.txt").read_text(encoding="utf-8") == task, "uncommitted work lost")
    return "two linked checkouts and their unfinished work"


def repair_updates_the_owned_claims(r):
    f, root, wts, before, result = moved(r)
    expect(result.returncode == 0, "Expected: wt repair resumes both claims: " + result.stdout + result.stderr)
    for task, owner in TASKS.items():
        line = report(result, task)
        expect(all(word in line for word in ("repaired", "claim", "updated")), "missing repair outcome: " + line)
        target = wts / task.lower()
        status = command(r, root, "uak", "status", "--task", task).stdout
        expect(same_path(field(status, "Worktree"), target), "status still names the old worktree: " + status)
        claim = f.show("claims/%s.md" % task)
        expect(same_path(field(claim, "Worktree"), target), "claim still names the old worktree: " + claim)
        expect(field(claim, "Owner") == owner and field(claim, "Branch") == field(before[task], "Branch"), claim)
        log = field(before[task], "Worklog")
        expect(f.worklog(task) == log and "claim resumed in a new worktree" in f.show(log), "expected a resume: " + claim)
        duration = int(field(before[task], "Lease-Until")) - int(field(before[task], "Updated"))
        expect(int(field(claim, "Lease-Until")) == 1000300 + duration, "the existing lease rule must apply: " + claim)
    return "same owners, branches, worklogs and lease duration, new paths in status and on claims"


def another_identitys_claim_is_left(r):
    f, _, wts, before, result = moved(r, foreign=True)
    expect(field(before["HACK-001"], "Owner") == "carol-1", "the handover must have reached claims")
    line = report(result, "HACK-001")
    expect("repaired" in line and "claim" in line and any(word in line for word in ("not", "unchanged", "left")),
           "the foreign claim must be distinguished from an updated one: " + line)
    expect("not found" in report(result, "HACK-002"), "the absent checkout needs its own line")
    path = wts / "hack-001"
    expect(same_path(r.g(path, "rev-parse", "--show-toplevel").stdout.strip(), path), "Git link not repaired")
    expect((f.base / "elsewhere/unfinished.txt").read_text(encoding="utf-8") == "HACK-002", "missing checkout lost")
    for task in TASKS:
        expect(f.show("claims/%s.md" % task) == before[task], "repair changed the claim of " + task)
    return "the handed-over and missing claims are untouched"


def copied_or_moved(r, name):
    f = r.fixture(name, paths={"HACK-001": "one.txt"}, count=0)
    command(r, f.seed, "wt", "new", "HACK-001", "--agent", "ana-1", agent="", now=1000200)
    expect(r.scratch.resolve() in f.seed.resolve().parents, "use only a fixture checkout")
    return f, f.seed.with_name("seed-wt"), f.base / "new project", f.base / "new project-wt"


def repair_leaves_a_live_original_alone(r):
    f, old, root, wts = copied_or_moved(r, "copy")
    shutil.copytree(f.seed, root)
    shutil.copytree(old, wts)
    original = old / "hack-001"
    files = [original / ".git", wts / "hack-001/.git", root / ".git/worktrees/hack-001/gitdir",
             f.seed / ".git/worktrees/hack-001/gitdir"]
    before = [p.read_bytes() for p in files]
    claim = f.show("claims/HACK-001.md")
    result = command(r, root, "wt", "repair", allowed=None)
    expect([p.read_bytes() for p in files] == before, "repair in a copy rewrote a worktree link")
    expect(f.show("claims/HACK-001.md") == claim, "repair in a copy moved the original claim")
    expect(result.returncode != 0 and "refus" in result.stderr.lower(), "a copy must be refused explicitly")
    admin = r.g(original, "rev-parse", "--absolute-git-dir").stdout.strip()
    expect(Path(admin).samefile(f.seed / ".git/worktrees/hack-001"), "the original belongs to the copy")
    # The worktree can also have moved out of the way while its old Git directory still exists.
    original.rename(f.base / "elsewhere")
    result = command(r, root, "wt", "repair", allowed=None)
    expect("not found" in report(result, "HACK-001"), "a live target was accepted by its old name")
    expect([p.read_bytes() for p in files[1:]] == before[1:], "the live Git directory was taken over")
    expect(f.show("claims/HACK-001.md") == claim, "the old Git directory still owns the claim")
    return "original checkout, both sets of links and the remote claim are unchanged"


def a_live_detached_checkout_blocks_the_whole_sweep(r):
    f, old, root, wts = copied_or_moved(r, "unrelated")
    other = f.base / "detached"
    r.g(f.seed, "worktree", "add", "--detach", other, "HEAD")
    f.seed.rename(root)
    old.rename(wts)
    # The old main path was reused. Its independent checkout is outside both task folders.
    r.g(f.base, "clone", "-q", "-b", "main", f.remote, f.seed)
    other.rename(f.base / "original detached")
    r.g(f.seed, "worktree", "add", "--detach", other, "HEAD")
    files = [other / ".git", wts / "hack-001/.git", root / ".git/worktrees/hack-001/gitdir"]
    before = [p.read_bytes() for p in files]
    claim = f.show("claims/HACK-001.md")
    result = command(r, root, "wt", "repair", allowed=None)
    expect([p.read_bytes() for p in files] == before, "Git swept a live detached checkout or partially repaired a task")
    expect(f.show("claims/HACK-001.md") == claim, "a claim changed before a later conflict was detected")
    expect(result.returncode != 0 and "refus" in result.stderr.lower(), "expected an explicit refusal")
    return "a non-task record stops Git before any rewrites"


def a_checkout_that_stayed_outside_is_repaired_too(r):
    f, old, root, wts = copied_or_moved(r, "stayed")
    other = f.base / "outside"
    r.g(f.seed, "worktree", "add", "--detach", other, "HEAD")
    f.seed.rename(root)
    old.rename(wts)
    result = command(r, root, "wt", "repair", allowed=None)
    expect(result.returncode == 0, "Expected: an ordinary move is repaired: " + result.stdout + result.stderr)
    expect("repaired and claim updated" in report(result, "HACK-001"), result.stdout)
    for path in (other, wts / "hack-001"):
        admin = r.g(path, "rev-parse", "--absolute-git-dir").stdout.strip()
        expect(Path(admin).resolve().parent == (root / ".git/worktrees").resolve(), "%s belongs to %s" % (path, admin))
    return "a worktree outside the task folder does not stop the repair of a move"


def moving_only_the_main_folder_names_what_is_not_there(r):
    f, old, root, _ = copied_or_moved(r, "main-only")
    f.seed.rename(root)
    marker, claim = (old / "hack-001/.git").read_bytes(), f.show("claims/HACK-001.md")
    result = command(r, root, "wt", "repair", allowed=None)
    expect(result.returncode == 0 and "not found" in report(result, "HACK-001"),
           "Expected: one not found line: " + result.stdout + result.stderr)
    expect((old / "hack-001/.git").read_bytes() == marker, "a worktree reported as not found was rewritten")
    expect(f.show("claims/HACK-001.md") == claim, "the claim of a worktree that was not found changed")
    return "the task worktree that stayed behind gets its line and is left as it was"


def repair_rejects_a_mismatched_backlink(r):
    f, old, root, wts = copied_or_moved(r, "mismatch")
    f.seed.rename(root)
    old.rename(wts)
    wrong = f.base / "independent"
    r.g(f.base, "clone", "-q", "-b", "main", f.remote, wrong)
    other = f.base / "other" / "hack-001"
    r.g(wrong, "worktree", "add", "--detach", other, "HEAD")
    marker = wts / "hack-001/.git"
    foreign = (other / ".git").read_bytes()
    marker.unlink()  # Git for Windows hides .git files, and Windows refuses to open a hidden file for writing
    marker.write_bytes(foreign)
    files = [marker, root / ".git/worktrees/hack-001/gitdir", other / ".git"]
    before = [p.read_bytes() for p in files]
    claim = f.show("claims/HACK-001.md")
    result = command(r, root, "wt", "repair", allowed=None)
    expect("not found" in report(result, "HACK-001"), "a foreign backlink passed the candidate check")
    expect([p.read_bytes() for p in files] == before, "repair rewired the wrong project")
    expect(f.show("claims/HACK-001.md") == claim, "foreign backlink changed a claim")
    return "a matching task name cannot substitute for a matching Git directory"


def repair_never_recreates_a_released_claim(r):
    # A release between wt's remote check and the claim transaction (or a retry of that transaction).
    f = r.fixture("released", paths={"HACK-001": "one.txt"}, count=1)
    f.claim(0, "HACK-001")
    claim = f.show("claims/HACK-001.md")
    args = [r.bash, ".uak/bin/uak", "claim", "HACK-001", "--branch", field(claim, "Branch"),
            "--worktree", field(claim, "Worktree")]
    env = {"UAK_AGENT": field(claim, "Owner"), "UAK_NOW": "1000200", "UAK_REMOTE": "origin", "UAK_WT_RESUME": "1"}
    f.hack(0, "release", "HACK-001", now=1000100)
    released = f.show("tasks/HACK-001.md")
    expect(field(released, "State") == "AVAILABLE" and not f.files("claims/"), "fixture claim was not released")
    out = r.run(args, cwd=f.worktrees[0], env=dict(env, UAK_WT_REPAIR="1"), allowed=None)
    expect(out.returncode == 3 and "has no active claim" in out.stderr,
           "Expected: repair refuses to create a claim after release: " + out.stdout + out.stderr)
    expect(not f.files("claims/") and f.show("tasks/HACK-001.md") == released, "repair revived the released claim")
    # Control: the same invocation without repair's restriction keeps the normal wt new behaviour.
    r.run(args, cwd=f.worktrees[0], env=env)
    expect(field(f.show("claims/HACK-001.md"), "Owner") == env["UAK_AGENT"], "ordinary claim failed")
    return "a missing claim stays missing only in repair mode"


TESTS = [repair_fixes_the_git_links, repair_updates_the_owned_claims, another_identitys_claim_is_left,
         repair_never_recreates_a_released_claim, repair_leaves_a_live_original_alone,
         a_live_detached_checkout_blocks_the_whole_sweep, a_checkout_that_stayed_outside_is_repaired_too,
         moving_only_the_main_folder_names_what_is_not_there, repair_rejects_a_mismatched_backlink]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append", choices=[test.__name__ for test in TESTS])
    args = parser.parse_args()
    failed = 0
    with tempfile.TemporaryDirectory(prefix="uak-repair-") as tmp:
        r = Runner(args.package.resolve(), Path(tmp).resolve(), resolve_binary("bash"), resolve_binary("git"))
        for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY",
                    "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_QUARANTINE_PATH", "UAK_SESSION", "UAK_TASK",
                    "UAK_MULTI_CLAIM", "UAK_WT_RESUME", "UAK_WT_REPAIR", "UAK_AGENT_HUMAN", "UAK_LEASE_SECONDS"):
            r.env.pop(key, None)
        r.env["UAK_BASE"] = "main"
        for test in TESTS:
            if args.case and test.__name__ not in args.case:
                continue
            try:
                print("PASS %s (%s)" % (test.__name__, test(r)))
            except Exception as exc:  # noqa: BLE001
                failed += 1
                print("FAIL %s (%s: %s)" % (test.__name__, type(exc).__name__, str(exc)[:1500]))
    print("WT_REPAIR_RESULT %s failed=%d" % ("FAIL" if failed else "PASS", failed))
    return int(bool(failed))


if __name__ == "__main__":
    raise SystemExit(main())
