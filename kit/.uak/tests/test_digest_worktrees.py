#!/usr/bin/env python3
"""UAK-453: the second file of test_digest_waiting.py (`uak digest` lists what waits on a person or a lead): the worktree
states. The case moved here whole with its fixture (amend 2026-12-22, after the third review: two files, each at most 200 s on
Windows); the helpers are the first file's. Added with the move: a `modules` folder under the worktree's git folder, EMPTY.
Why (third review of UAK-453): a submodule added, removed with `git rm`, and its git folder deleted leaves GITDIR/modules/
there and empty; git still answers "working trees containing submodules cannot be moved or removed", `wt rm` ended with rc 2
and the digest went on offering it. Real Git, a local bare remote, the records written straight on claims."""
import argparse
import os
import re
import tempfile
import time
from pathlib import Path

from test_digest_waiting import block, commit, digest, printed, push_claims, record, tasks
from test_hack import Runner, expect, resolve_binary

STATE = {}


def git_dir(r, worktree):
    return Path(r.g(worktree, "rev-parse", "--absolute-git-dir").stdout.strip())


def fixture(r):
    """Worktrees of INTEGRATED tasks under MAIN-wt/, one state each:
    HACK-020 on a branch, clean -> wt rm; HACK-021 a detached HEAD with a commit on no branch; HACK-022 stopped in a rebase;
    HACK-023 in a merge; HACK-024 in a cherry-pick; HACK-025 locked; HACK-026 clean with three ignored paths -> wt rm, the
    line says so; HACK-027 detached at the base -> wt rm; HACK-028 only .uak-env (the kit's own) -> wt rm; HACK-029 a stopped
    revert; HACK-030 a bisect; HACK-031 a stopped `git am`; HACK-032 a submodule, added and committed; HACK-033 a repository
    inside it added as a gitlink (no .gitmodules); HACK-034 a submodule added and removed again (its git folder stays under
    the worktree's own); HACK-035 clean, with an EMPTY `modules` folder in its git folder; HACK-036 a submodule added, removed
    with `git rm`, and its git folder deleted: `modules` is left there, empty. git removes none of 032 to 036.
    Not on Windows (they cost many seconds there and their answer cannot differ; no worktree is built that the case does not
    read): 023, 024, 029, 030, 031 are the same test of a file in the worktree's git folder as the rebase (022), which runs
    everywhere; 032, 033, 034, 036 read that same folder and the worktree's path, both read on Windows by 022, by 035 (the
    empty folder itself) and by the `git status` of every row."""
    if "f" in STATE:
        return STATE["f"]
    f = r.fixture("worktrees", paths=tasks(36), count=1)
    f.claim(0, "HACK-001")
    seed, clone = f.seed, f.clones[0]
    patched = commit(r, seed, "notes.txt", "direct: notes")
    r.g(seed, "push", "-q", "origin", "main")
    r.g(clone, "fetch", "-q", "origin")
    wts = f.base / "agent-1-wt"
    states = ["020", "021", "022", "025", "026", "027", "028", "035"] + (
        [] if os.name == "nt" else ["023", "024", "029", "030", "031", "032", "033", "034", "036"])
    put = {}
    for n in states:
        put["tasks/HACK-%s.md" % n] = record("HACK-" + n, "INTEGRATED", Owner="agent-1")
        how = ["--detach"] if n in ("021", "027") else ["-b", "feat/hack-" + n]
        r.g(clone, "worktree", "add", "-q", *how, wts / ("hack-" + n), "origin/main")
    exclude = git_dir(r, clone) / "info" / "exclude"
    exclude.parent.mkdir(parents=True, exist_ok=True)
    exclude.write_text(".env\n.uak-env\nnode_modules/\n*.log\n", encoding="utf-8")
    r.g(wts / "hack-021", "commit", "-q", "--allow-empty", "-m", "on no branch")
    STATE["lost"] = r.g(wts / "hack-021", "rev-parse", "HEAD").stdout.strip()
    r.g(wts / "hack-022", "commit", "-q", "--allow-empty", "-m", "one")
    out = r.g(wts / "hack-022", "rebase", "--exec", "false", "HEAD~1", allowed=None)
    expect(out.returncode != 0, "the fixture's rebase did not stop: " + out.stdout + out.stderr)
    # The folder alone, as git tests it: no submodule was ever in this worktree.
    (git_dir(r, wts / "hack-035") / "modules").mkdir()
    if "023" in states:
        r.g(clone, "branch", "empty-side", "origin/main")
        side = f.base / "side"
        r.g(clone, "worktree", "add", "-q", side, "empty-side")
        r.g(side, "commit", "-q", "--allow-empty", "-m", "an empty commit")
        r.g(wts / "hack-023", "merge", "-q", "--no-ff", "--no-commit", "empty-side")
        out = r.g(wts / "hack-024", "cherry-pick", "empty-side", allowed=None)
        expect(out.returncode != 0, "the fixture's cherry-pick did not stop: " + out.stdout + out.stderr)
        # A revert of an empty commit, not committed, changes nothing; a bisect only starts; a patch of a file that is there stops `am`.
        r.g(wts / "hack-029", "commit", "-q", "--allow-empty", "-m", "an empty commit to revert")
        r.g(wts / "hack-029", "revert", "--no-commit", "HEAD")
        r.g(wts / "hack-030", "bisect", "start")
        patch = f.base / "one.patch"
        patch.write_bytes(r.g(seed, "format-patch", "-1", "--stdout", patched).stdout.encode("utf-8"))
        out = r.g(wts / "hack-031", "am", patch, allowed=None)
        expect(out.returncode != 0, "the fixture's am did not stop: " + out.stdout + out.stderr)
        for n, name in (("029", "REVERT_HEAD"), ("030", "BISECT_LOG"), ("031", "rebase-apply")):
            expect((git_dir(r, wts / ("hack-" + n)) / name).exists(), "the fixture's worktree hack-%s has no %s" % (n, name))
        lib = f.base / "lib"
        lib.mkdir()
        r.g(lib, "init", "-q")
        r.g(lib, "config", "user.name", "Fixture")
        r.g(lib, "config", "user.email", "fixture@example.invalid")
        commit(r, lib, "lib.txt", "a library")
        for n in ("032", "034", "036"):
            r.g(wts / ("hack-" + n), "-c", "protocol.file.allow=always", "submodule", "--quiet", "add", lib.as_posix(), "vendor/lib")
            r.g(wts / ("hack-" + n), "commit", "-q", "-m", "a submodule")
        for n in ("034", "036"):
            r.g(wts / ("hack-" + n), "rm", "-q", "vendor/lib")
            r.g(wts / ("hack-" + n), "commit", "-q", "-m", "the submodule is gone")
        # What a person does next (third review): the submodule's git folder deleted by hand; `modules` stays, empty.
        modules = git_dir(r, wts / "hack-036") / "modules"
        expect((modules / "vendor" / "lib").is_dir(), "the fixture's removed submodule left no git folder under " + str(modules))
        r.run([r.bash, "-c", 'rm -rf -- "$1"', "bash", (modules / "vendor").as_posix()], cwd=f.base)
        expect(modules.is_dir() and not list(modules.iterdir()), "the fixture's modules folder of hack-036 is not there and empty")
        inner = wts / "hack-033" / "vendor" / "inner"
        inner.mkdir(parents=True)
        r.g(inner, "init", "-q")
        r.g(inner, "config", "user.name", "Fixture")
        r.g(inner, "config", "user.email", "fixture@example.invalid")
        commit(r, inner, "inner.txt", "a repository inside")
        r.g(wts / "hack-033", "-c", "advice.addEmbeddedRepo=false", "add", "vendor/inner")
        r.g(wts / "hack-033", "commit", "-q", "-m", "a gitlink with no .gitmodules")
    r.g(clone, "worktree", "lock", wts / "hack-025")
    (wts / "hack-026" / ".env").write_text("KEY=value\n", encoding="utf-8")
    (wts / "hack-026" / "build.log").write_text("x\n", encoding="utf-8")
    (wts / "hack-026" / "node_modules" / "a").mkdir(parents=True)
    (wts / "hack-026" / "node_modules" / "a" / "index.js").write_text("x\n", encoding="utf-8")
    (wts / "hack-028" / ".uak-env").write_text("# the kit's own file\n", encoding="utf-8")
    for n in states:
        expect(r.g(wts / ("hack-" + n), "status", "--porcelain").stdout == "", "the fixture's worktree hack-%s shows a change" % n)
    push_claims(r, f, put)
    STATE["f"], STATE["states"] = f, states
    STATE["out"] = digest(r, f)
    return f


def wt_rm_is_offered_only_where_nothing_is_lost(r):
    f = fixture(r)
    out, states = STATE["out"], STATE["states"]
    clone, wts = f.clones[0], f.base / "agent-1-wt"
    plain = "HACK-%s is integrated and its worktree has no uncommitted change; remove it: bash .uak/bin/wt rm HACK-%s"
    ignored = ("HACK-026 is integrated and its worktree has no uncommitted change, but 3 ignored file(s) or folder(s) such as .env "
               "go with it; remove it: bash .uak/bin/wt rm HACK-026")
    offered = {"020": plain % ("020", "020"), "026": ignored, "027": plain % ("027", "027"), "028": plain % ("028", "028")}
    why = {"021": "a detached HEAD with a commit on no branch: removing it loses the commit", "022": "stopped in a rebase",
           "023": "in a merge", "024": "in a cherry-pick", "025": "locked: wt rm cannot remove it", "029": "a revert is stopped in it",
           "030": "a bisect is running in it", "031": "a `git am` is stopped in it",
           "032": "it holds a submodule: git cannot remove it", "033": "it holds a repository added as a gitlink: git cannot remove it",
           "034": "a submodule's git folder is still under its own: git cannot remove it",
           "035": "its git folder has a `modules` folder, empty: git cannot remove it",
           "036": "its submodule was removed and the git folder of it deleted, `modules` is left empty: git cannot remove it"}
    expect(not [l for l in block(out) if " more (they show here once these are done" in l],
           "the section is cut at its 15 lines: a worktree offered by mistake would not show, so the rows below prove nothing:\n" + out)
    for n in states:
        got = [l for l in block(out) if "wt rm HACK-" + n in l]
        if n in offered:
            expect(got == [offered[n]], "the worktree of HACK-%s.\nexpected: %s\ngot: %s\n%s" % (n, offered[n], got, out))
        else:
            expect(not got, "wt rm is offered for HACK-%s (%s):\n%s" % (n, why[n], "\n".join(got)))
    for n in ("032", "033", "034", "035", "036"):
        if n in states:
            no = r.run([r.bash, "-c", "bash .uak/bin/wt rm HACK-" + n], cwd=clone, allowed=None,
                       env={"UAK_REMOTE": "origin", "UAK_NOW": "1000500", "UAK_HUMAN": "", "UAK_AGENT": ""})
            expect(no.returncode != 0 and (wts / ("hack-" + n)).exists(),
                   "wt rm HACK-%s removed the worktree: the fixture no longer shows why it is not offered" % n)

    def dangling():
        return sorted(l for l in r.g(clone, "fsck", "--lost-found", allowed=None).stdout.splitlines() if l.startswith("dangling commit"))

    before = dangling()
    for n in ("020", "026", "027"):
        printed(r, f, offered[n], "bash .uak/bin/wt rm", clone, "")
        expect(not (wts / ("hack-" + n)).exists(), "wt rm HACK-%s ran and the worktree is still there" % n)
    for n in ("020", "026"):
        r.g(clone, "rev-parse", "--verify", "-q", "refs/heads/feat/hack-" + n)
    expect(dangling() == before, "a commit became unreachable: %r, before %r" % (dangling(), before))
    expect(r.g(wts / "hack-021", "rev-parse", "HEAD").stdout.strip() == STATE["lost"], "the detached worktree and its commit are kept")
    after = digest(r, f, now="1000700")
    left = [l for l in block(after) if re.search(r"wt rm HACK-0(20|26|27)$", l)]
    expect(not left and offered["028"] in block(after), "the removed worktrees are gone from the digest, the other stays:\n" + after)
    skipped = (", in a merge, a cherry-pick, a revert, a bisect or an am, with a submodule, a gitlink, a removed submodule's folder, "
               "or that folder deleted and `modules` left empty" if "023" in states else "; the merge, cherry-pick, revert, bisect, am "
               "and submodule rows not run on Windows (the same tests of the worktree's git folder and path as the rebase and the "
               "empty `modules` folder)")
    return ("offered: on a branch, detached at the base, with ignored paths (said), with .uak-env only; not offered: commits on no "
            "branch, in a rebase, locked, an empty `modules` folder in its git folder%s; %d worktrees, 3 ran, no commit lost, the "
            "branches kept" % (skipped, len(states)))


TESTS = [wt_rm_is_offered_only_where_nothing_is_lost]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    results = []
    with tempfile.TemporaryDirectory(prefix="uak-digest-worktrees-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        for test in TESTS:
            if args.case and test.__name__ not in args.case:
                continue
            started = time.monotonic()
            try:
                results.append((test.__name__, True, "%s, %.2fs" % (test(runner), time.monotonic() - started)))
            except Exception as exc:  # noqa: BLE001
                results.append((test.__name__, False, str(exc)[:6000]))
    for name, ok, info in results:
        print(("PASS " if ok else "FAIL ") + name + " (" + info + ")")
    passed = sum(1 for _, ok, _ in results if ok)
    print("DIGEST_WORKTREES_RESULT %s passed=%d failed=%d" % ("PASS" if passed == len(results) else "FAIL", passed, len(results) - passed))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
