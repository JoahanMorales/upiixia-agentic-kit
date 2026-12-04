#!/usr/bin/env python3
"""UAK-305: the kit's own repository runs every hook of kit/.githooks on its own commits, through a shim of the same name
in the root's .githooks (core.hooksPath=.githooks, which `wt` sets). Why (read 2026-12-04): the root had shims for
pre-commit and pre-push only, so UAK-247's commit-msg (a line that names an AI tool as a co-author or as the commit's
source is refused) never ran on the commits made here; only pre-push read them, after the fact.

.githooks/commit-msg runs kit/.githooks/commit-msg with git's argument, as .githooks/pre-push runs the kit's pre-push. It
fails open: with no top level or no kit/.githooks/commit-msg in the checkout it lets the commit through and prints
nothing (pre-push reads the commits again), so a shim that cannot find its hook never blocks a commit. Which operations
it acts on is git's choice and the kit hook's (UAK-247): git commit, --amend, a merge commit and a reworded rebase step
hand it the new message; a plain revert, cherry-pick and rebase do not run it.

The scratch repository holds the files the hooks of a commit here use, copied from the checkout under test (the root's
.githooks and .uak/bin, kit/.githooks and kit/.uak/bin), in a path with a space. --root names the repository's root
(default: the folder above --package). Real Git."""
import argparse
import os
import shutil
import statistics
import tempfile
import time
from pathlib import Path

from test_hack import Runner, expect, resolve_binary

POSIX = os.name != "nt"   # Windows filesystems have no executable bit: the index's mode is read instead
# The lines are data built here from pieces; the messages that carry them are written at run time.
AI = "Co-Authored-By: " + "Claude" + " <noreply@" + "anthropic.com>"
SESSION = "Claude-" + "Session: https://claude.ai/code/" + "session_01AbCdEfGh"


def text(out):
    return out.stdout + out.stderr


def put(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data.encode("utf-8") if isinstance(data, str) else data)
    return path


def here(r, name):
    """A scratch repository with this repository's hooks as they are here, core.hooksPath=.githooks. The setup commit
    runs no hook (the setting comes after it)."""
    repo = r.scratch / ("kit repo " + name) / "repo"   # a path with a space
    repo.mkdir(parents=True)
    r.g(repo, "init", "-q")
    r.g(repo, "symbolic-ref", "HEAD", "refs/heads/main")
    for rel in (".githooks", ".uak/bin"):
        shutil.copytree(str(r.root / rel), str(repo / rel))
        shutil.copytree(str(r.package / rel), str(repo / "kit" / rel))
    r.g(repo, "config", "user.name", "Ana")
    r.g(repo, "config", "user.email", "ana@example.com")
    put(repo / "README.md", "start\n")
    r.g(repo, "add", "-A")
    r.g(repo, "commit", "-q", "-m", "start")
    r.g(repo, "config", "core.hooksPath", ".githooks")
    return repo


_n = [0]


def commit(r, repo, message, *flags, cwd=None, change=True, env=None):
    """A commit with exactly these message bytes (-F); a new file unless change is False."""
    _n[0] += 1
    msg = put(r.scratch / "msgs" / ("m%d.txt" % _n[0]), message)
    if change:
        put(repo / "work" / ("f%d.txt" % _n[0]), "%d\n" % _n[0])
        r.g(repo, "add", "-A")
    return r.run([r.git, "commit", "-q", *flags, "-F", str(msg)], cwd=cwd or repo, env=env, allowed=None)


def head(r, repo):
    return r.g(repo, "rev-parse", "HEAD").stdout.strip()


def refused(r, repo, out, what, line=AI):
    expect(out.returncode != 0 and line in text(out) and "names an AI tool" in text(out), "%s is refused, naming the line: rc %d %s" % (what, out.returncode, text(out)[-500:]))


def every_kit_hook_has_a_root_shim(r):
    hooks = sorted(p.name for p in (r.package / ".githooks").iterdir() if p.is_file())
    expect("commit-msg" in hooks and "pre-push" in hooks, "the kit's hooks are read: %s" % hooks)
    missing = [h for h in hooks if not (r.root / ".githooks" / h).is_file()]
    expect(not missing, "kit/.githooks has hooks with no shim of the same name in %s/.githooks, so git never runs them on this repository's commits: %s" % (r.root, missing))
    for h in hooks:
        rel = ".githooks/" + h
        staged = r.run([r.git, "ls-files", "-s", "--", rel], cwd=r.root, allowed=None).stdout.split()
        if staged:
            expect(staged[0] == "100755", "%s is committed executable (git runs no other): mode %s" % (rel, staged[0]))
        elif POSIX:
            expect(os.access(str(r.root / rel), os.X_OK), "%s is executable" % rel)
    return "%d hooks, %d shims" % (len(hooks), len(hooks))


def a_commit_here_with_an_ai_line_is_refused(r):
    repo = here(r, "refuse")
    before = head(r, repo)
    out = commit(r, repo, "feat: a change\n\nWhat and why.\n\n" + AI + "\n")
    refused(r, repo, out, "git commit")
    expect("line 5:" in text(out), "with its number: " + text(out)[-300:])
    expect(head(r, repo) == before, "no commit was made")
    # The message is untrusted: CRLF, no final newline, a session link alone on its line.
    refused(r, repo, commit(r, repo, "feat: crlf\r\n\r\n" + AI + "\r\n"), "a CRLF message")
    refused(r, repo, commit(r, repo, "feat: no final newline\n\n" + AI), "a message with no final newline")
    refused(r, repo, commit(r, repo, "feat: session\n\n" + SESSION + "\n"), "a session line", line=SESSION)
    expect(head(r, repo) == before, "none of them made a commit")
    # The same message without the line passes, from the top, from a subfolder and in a linked worktree.
    ok = commit(r, repo, "feat: a change\n\nWhat and why.\n")
    expect(ok.returncode == 0 and head(r, repo) != before, "a clean message passes: " + text(ok)[-300:])
    refused(r, repo, commit(r, repo, "feat: from a subfolder\n\n" + AI + "\n", cwd=repo / "kit/.githooks"), "a commit from a subfolder")
    out = commit(r, repo, "feat: from a subfolder\n", cwd=repo / "kit/.githooks")
    expect(out.returncode == 0, "and passes there without it: " + text(out)[-300:])
    wt = repo.parent / "task worktree"
    r.g(repo, "worktree", "add", "-q", "-b", "feat/uak-999", wt)
    wbefore = head(r, wt)
    refused(r, wt, commit(r, wt, "UAK-999: in a worktree\n\n" + AI + "\n"), "a commit in a task worktree")
    expect(head(r, wt) == wbefore, "no commit in the worktree")
    expect(commit(r, wt, "UAK-999: in a worktree\n").returncode == 0, "a clean commit in the worktree passes")
    # --amend hands the hook the new message.
    mid = head(r, repo)
    refused(r, repo, commit(r, repo, "feat: amended\n\n" + AI + "\n", "--amend", change=False), "git commit --amend")
    expect(head(r, repo) == mid, "the amend did not happen")
    expect(commit(r, repo, "feat: amended\n", "--amend", change=False).returncode == 0, "a clean amend passes")
    # A merge commit is checked as well.
    r.g(repo, "checkout", "-q", "-b", "side")
    expect(commit(r, repo, "side: work\n").returncode == 0, "side commit")
    r.g(repo, "checkout", "-q", "main")
    expect(commit(r, repo, "main: work\n").returncode == 0, "main commit")
    mbefore = head(r, repo)
    out = r.run([r.git, "merge", "-q", "--no-ff", "-m", "Merge side\n\n" + AI, "side"], cwd=repo, allowed=None)
    refused(r, repo, out, "a merge commit")
    expect(head(r, repo) == mbefore, "no merge commit was made")
    r.run([r.git, "merge", "--abort"], cwd=repo, allowed=None)
    return "refused at commit, amend and merge; top, subfolder, worktree"


def this_repos_own_merges_and_replays_pass(r):
    """The commits this repository makes all day pass: merges of main into a task branch (by -m, by git's own message,
    after a conflict), chore: kit hashes, revert, cherry-pick, rebase, a reworded step."""
    repo = here(r, "ops")
    r.g(repo, "checkout", "-q", "-b", "feat/uak-305")
    made = []
    for message in ("UAK-305: the kit's own commits pass through the commit-msg hook\n", "chore: kit hashes\n"):
        out = commit(r, repo, message)
        expect(out.returncode == 0, "%r: %s" % (message, text(out)[-300:]))
        made.append(head(r, repo))
    put(repo / "shared.txt", "task\n")
    r.g(repo, "add", "shared.txt")
    expect(commit(r, repo, "UAK-305: shared\n", change=False).returncode == 0, "task side of a conflict")
    r.g(repo, "checkout", "-q", "main")
    expect(commit(r, repo, "UAK-304: on main\n").returncode == 0, "main moves")
    r.g(repo, "checkout", "-q", "feat/uak-305")
    out = r.run([r.git, "merge", "-q", "--no-ff", "-m", "Merge main into feat/uak-305 (UAK-304 landed)", "main"], cwd=repo, allowed=None)
    expect(out.returncode == 0, "Merge main into feat/uak-NNN: " + text(out)[-300:])
    r.g(repo, "checkout", "-q", "main")
    expect(commit(r, repo, "UAK-303: on main too\n").returncode == 0, "main moves again")
    put(repo / "shared.txt", "main\n")
    r.g(repo, "add", "shared.txt")
    expect(commit(r, repo, "UAK-302: shared on main\n", change=False).returncode == 0, "main side of a conflict")
    r.g(repo, "checkout", "-q", "feat/uak-305")
    out = r.run([r.git, "merge", "-q", "main"], cwd=repo, allowed=None)
    expect(out.returncode != 0 and "CONFLICT" in text(out), "a conflict: " + text(out)[-300:])
    put(repo / "shared.txt", "both\n")
    r.g(repo, "add", "shared.txt")
    out = r.run([r.git, "commit", "-q", "--no-edit"], cwd=repo, allowed=None)
    expect(out.returncode == 0, "git's own merge message, with its # Conflicts: lines: " + text(out)[-300:])
    expect(r.g(repo, "log", "-1", "--format=%s").stdout.strip() == "Merge branch 'main' into feat/uak-305", "the merge was made")
    out = r.run([r.git, "revert", "--no-edit", made[1]], cwd=repo, allowed=None)
    expect(out.returncode == 0, "a revert: " + text(out)[-300:])
    out = r.run([r.git, "revert", "HEAD"], cwd=repo, env={"GIT_EDITOR": "true"}, allowed=None)
    expect(out.returncode == 0, "a revert through the editor: " + text(out)[-300:])
    out = r.run([r.git, "revert", "--no-edit", "-m", "1", "HEAD~2"], cwd=repo, allowed=None)
    expect(out.returncode == 0, "a revert of a merge: " + text(out)[-300:])
    r.g(repo, "checkout", "-q", "-b", "picks", "main")
    out = r.run([r.git, "cherry-pick", "-x", made[0]], cwd=repo, allowed=None)
    expect(out.returncode == 0, "a cherry-pick -x: " + text(out)[-300:])
    r.g(repo, "checkout", "-q", "-b", "rebased", made[1])
    out = r.run([r.git, "rebase", "-q", "main"], cwd=repo, allowed=None)
    expect(out.returncode == 0, "a rebase: " + text(out)[-300:])
    out = r.run([r.git, "rebase", "-q", "-i", "HEAD~2"], cwd=repo, env={"GIT_SEQUENCE_EDITOR": "sed -i.bak s/^pick/reword/", "GIT_EDITOR": "true"}, allowed=None)
    expect(out.returncode == 0, "a rebase that rewords every step (each runs the hook): " + text(out)[-300:])
    return "merges, revert, cherry-pick, rebase pass"


def an_untrusted_message_is_read_whole_and_fast(r):
    """1 MB, control bytes, invalid UTF-8, no final newline: a clean one passes, the same with the line at its end is
    refused, and what is printed carries no raw control byte. The hook's own time on an ordinary message is measured."""
    repo = here(r, "big")
    noise = b"".join(b"line %d \x1b[31m\x07 \xff\xfe text\r\n" % i for i in range(40000))[:1 << 20]
    out = r.run([r.git, "commit", "-q", "--allow-empty", "-F", str(put(r.scratch / "msgs" / "big.txt", b"big: noise\n\n" + noise))], cwd=repo, allowed=None)
    expect(out.returncode == 0, "1 MB of noise passes: " + text(out)[-300:])
    hostile = b"big: noise\n\n" + noise + b"\n" + AI.replace("Claude", "Claude\x1b[2J").encode() + b"\x07"
    started = time.monotonic()
    out = r.run([r.git, "commit", "-q", "--allow-empty", "-F", str(put(r.scratch / "msgs" / "hostile.txt", hostile))], cwd=repo, allowed=None)
    big_s = time.monotonic() - started
    expect(out.returncode != 0 and "names an AI tool" in text(out), "the line at the end of 1 MB is refused: " + text(out)[-300:])
    expect("\x1b" not in text(out) and "\x07" not in text(out), "no raw control byte is printed: %r" % text(out)[-300:])
    msg = put(r.scratch / "msgs" / "plain.txt", "UAK-305: the kit's own commits pass through the commit-msg hook\n\nWhat and why.\n")
    times = []
    for _ in range(5):
        started = time.monotonic()
        out = r.run([r.bash, ".githooks/commit-msg", str(msg)], cwd=repo, allowed=None)
        times.append(time.monotonic() - started)
        expect(out.returncode == 0 and not text(out), "an ordinary message passes in silence: " + text(out)[-300:])
    return "hook %.0f ms median on an ordinary message, %.1f s with 1 MB" % (statistics.median(times) * 1000, big_s)


def a_shim_that_cannot_run_its_hook_lets_the_commit_through(r):
    """Fails open, and says nothing: pre-push reads the commits again."""
    repo = here(r, "open")
    msg = "feat: the hook is gone\n\n" + AI + "\n"
    (repo / "kit/.githooks/commit-msg").unlink()
    before = head(r, repo)
    out = commit(r, repo, msg)
    expect(out.returncode == 0 and head(r, repo) != before, "no kit hook: the commit goes through: " + text(out)[-300:])
    expect("commit-msg" not in text(out) and "No such file" not in text(out), "and the shim prints nothing: " + text(out)[-300:])
    # Outside any work tree (git's own hooks never are, but a person may run it by hand).
    lone = r.scratch / "no repo here"
    lone.mkdir()
    out = r.run([r.bash, str(repo / ".githooks/commit-msg"), str(put(lone / "MSG", msg))], cwd=lone, env={"GIT_CEILING_DIRECTORIES": str(r.scratch)}, allowed=None)
    expect(out.returncode == 0 and not text(out), "no top level: exit 0 in silence: rc %d %s" % (out.returncode, text(out)[-300:]))
    return "fails open"


TESTS = [every_kit_hook_has_a_root_shim, a_commit_here_with_an_ai_line_is_refused, this_repos_own_merges_and_replays_pass,
         an_untrusted_message_is_read_whole_and_fast, a_shim_that_cannot_run_its_hook_lets_the_commit_through]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--root", type=Path, help="the kit repository's root (default: the folder above --package)")
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    fails = 0
    with tempfile.TemporaryDirectory(prefix="uak-root-shims-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        runner.root = (args.root or args.package.resolve().parent).resolve()
        for test in TESTS:
            if args.case and test.__name__ not in args.case:
                continue
            started = time.monotonic()
            try:
                note = test(runner)
                print("PASS %s (%s, %.2fs)" % (test.__name__, note, time.monotonic() - started))
            except Exception as exc:  # noqa: BLE001
                fails += 1
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:2500]))
    print("ROOT_HOOK_SHIMS_RESULT %s failed=%d" % ("PASS" if not fails else "FAIL", fails))
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
