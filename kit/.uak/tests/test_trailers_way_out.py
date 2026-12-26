#!/usr/bin/env python3
"""The way out of a push refused for a line that names an AI tool changes the messages and no file (follow-up of UAK-467).
Seen on 2026-12-24 (main): the refusal said `git rebase -i BASE`, and a person who follows that on a branch with a merge
loses, in silence, an edit made by hand inside the merge.

Each case runs the command as it is printed, in a real clone with the kit's hooks and a local bare remote, and compares
every commit before and after: tree, parents, author, dates, message less the refused lines."""
import argparse
import tempfile
import time
from pathlib import Path

from test_hack import Runner, expect, resolve_binary
from test_commit_msg_trailers import commit, head, project, push, put, remote_ref, short, text
from test_trailers_author_identity import CLAUDE, history, who

AI = "Co-Authored-By: %s <%s>" % CLAUDE
GENERATED = "\U0001f916 Generated with [Claude Code](https://claude.com/claude-code)"
BETO = "Co-authored-by: Beto <beto@example.com>"
# What a person writes: accents, both quotes, a dollar, a backtick, a backslash, a percent sign, and a blank run inside.
PROSE = "a\u00f1ade \u00abse\u00f1al\u00bb: it's \"100%\" $HOME `id` \\n | y\n\nEl cami\u00f3n de Jos\u00e9.\n\n\n    code 'here'\n"


def made(r, repo, message, *flags, env=None, change=True):
    out = commit(r, repo, message, "--no-verify", *flags, env=env, change=change)
    expect(out.returncode == 0, "the commit is made: " + text(out))
    return short(r, repo)


def way(r, repo, branch, ref=None):
    """The refusal, its one command that rewrites and the check it names."""
    out = push(r, repo, "origin", ref or branch)
    said = text(out)
    expect(out.returncode != 0, "the push is refused: " + said)
    lines = [l.strip() for l in said.splitlines()]
    fix = [l for l in lines if "git filter-branch " in l or "git commit --amend " in l or l.startswith("git rebase ")]
    check = [l[len("Check it: "):].split("    ")[0] for l in lines if l.startswith("Check it: git diff ")]
    expect(len(fix) == 1, "one command is said: " + said)
    return said, fix[0].split("    ")[0], check


def run(r, repo, line):
    # The editors serve a printed command that opens one (what the kit said before): mark every commit, delete the line.
    edit = "sed -i.bak -e '/^Co-Authored-By: Claude/d'"
    return r.run([r.bash, "-c", line], cwd=repo, env={"GIT_SEQUENCE_EDITOR": "sed -i.bak -e 's/^pick/reword/'", "GIT_EDITOR": edit}, allowed=None)


def less(message, *gone):
    """message (as history() gives it) without those lines."""
    return "\n".join(l for l in message.split("\n") if l.strip() not in gone).rstrip("\n")


def followed(r, repo, remote, branch, *gone, pushed=0):
    """The way out followed to the end (pushed: how many of the first commits the remote has); the refusal, the history after."""
    before, old = history(r, repo, branch), head(r, repo, branch)
    said, fix, check = way(r, repo, branch)
    out = run(r, repo, fix)
    after = history(r, repo, branch)
    expect([c[0] for c in after] == [c[0] for c in before], "every commit has the tree it had, after `%s`: %s\nbefore %s\nafter %s" % (fix, text(out), before, after))
    expect(out.returncode == 0 and head(r, repo, branch) != old, "`%s` works: %s" % (fix, text(out)))
    amend = "--amend" in fix
    expect(after[:pushed] == before[:pushed], "what the remote has is as it was: %s" % after[:pushed])
    for b, a in list(zip(before, after))[pushed:]:
        # An amend dates the committer now, as git does; filter-branch moves nothing.
        expect(a[:3] + a[4:5] == b[:3] + b[4:5] and (amend or a[3:6] == b[3:6]), "parents, author, dates: %s -> %s" % (b, a))
        expect(a[6].rstrip("\n") == less(b[6], *gone), "the message less the lines: %r -> %r" % (b[6], a[6]))
    expect(len(check) == 1, "a check is said: " + said)
    out = run(r, repo, check[0])
    expect(out.returncode == 0 and out.stdout == "" and r.g(repo, "diff", old, branch).stdout == "", "the check prints nothing: " + text(out))
    out = push(r, repo, "origin", branch)
    expect(out.returncode == 0 and remote_ref(r, remote, "refs/heads/" + branch) == head(r, repo, branch), "a plain push goes: " + text(out))
    return said, after


def an_edit_inside_a_merge_is_kept(r):
    repo, remote = project(r, "merge")
    r.g(repo, "checkout", "-q", "-b", "side", "main")
    made(r, repo, "side\n\n" + AI + "\n")
    r.g(repo, "checkout", "-q", "-b", "feat/merge", "main")
    made(r, repo, PROSE + "\n" + BETO + "\n" + AI + "\n")
    r.run([r.git, "merge", "-q", "--no-ff", "--no-commit", "side"], cwd=repo)
    put(repo / "by-hand.txt", "an edit no parent has\n")
    r.g(repo, "add", "-A")
    r.run([r.git, "commit", "-q", "--no-verify", "-m", "merge side\n\n" + AI], cwd=repo)
    r.g(repo, "checkout", "-q", "main")
    landed = made(r, repo, "landed\n")
    r.g(repo, "push", "-q", "origin", "main")
    r.g(repo, "checkout", "-q", "feat/merge")
    r.g(repo, "merge", "-q", "--no-ff", "-m", "merge main", "main")
    said, after = followed(r, repo, remote, "feat/merge", AI)
    expect(r.g(repo, "show", "HEAD:by-hand.txt").stdout == "an edit no parent has\n", "the edit is there")
    expect(short(r, repo, "HEAD^2") == landed and "rebase" not in said, "main's commit is main's, no rebase is said: " + said)
    return "a merge with an edit by hand, a merge of main"


def several_commits_lose_only_the_lines(r):
    """A pushed commit with the line stays the same object; an empty commit, two lines in one message, a trailer folded over
    two lines under a person's, a line indented, CRLF, and more commits than the refusal names (20)."""
    repo, remote = project(r, "several")
    r.g(repo, "checkout", "-q", "-b", "feat/s")
    made(r, repo, "there\n\n" + AI + "\n")
    r.run([r.git, "push", "-q", "origin", "feat/s"], cwd=repo, env={"UAK_KEEP_AI_LINE": "1"})
    there = head(r, repo)
    made(r, repo, PROSE + "\n" + GENERATED + "\n\n" + AI + "\n" + BETO + "\n")
    made(r, repo, "empty\n\n" + AI + "\n", "--allow-empty", change=False)
    made(r, repo, "fold\n\n" + BETO + "\nCo-Authored-By:\n Claude\n <noreply@anthropic.com>\n" + BETO + "\n")
    # Refused at its first line alone: the folded rest goes with it, or it would hang from Beto's trailer.
    made(r, repo, "fold two\n\n" + BETO + "\nCo-Authored-By: Claude Code\n <claude@anthropic.com>\n")
    made(r, repo, "indented\n\n  " + AI + "\n  not a trailer\n")
    made(r, repo, "clean " + PROSE)
    for n in range(22):
        made(r, repo, "commit %d\n\n%s\n" % (n, AI), "--allow-empty", change=False)
    said, after = followed(r, repo, remote, "feat/s", AI, GENERATED, "Co-Authored-By:", "Claude", "<noreply@anthropic.com>",
                           "Co-Authored-By: Claude Code", "<claude@anthropic.com>", pushed=1)
    expect(" more" in said and len(after) == 29 and r.g(repo, "merge-base", there, "HEAD").stdout.strip() == there, "the pushed commit is the same object")
    flat = " ".join(said.split())
    expect("needs no force-push" in flat and "--force" not in flat and "leave it there" in flat and "a new branch and a new pull request" in flat,
           "what to do with a pushed one: " + said)
    return "28 commits, 27 with a line, one more on the remote"


def the_last_commit_alone_is_amended(r):
    repo, remote = project(r, "last")
    for branch, body in (("feat/one", "one\n\n" + AI + "\n"), ("feat/prose", PROSE + "\n" + AI + "\n")):
        r.g(repo, "checkout", "-q", "-b", branch, "main")
        made(r, repo, "before\n")
        dates = {"GIT_AUTHOR_DATE": "2026-01-02T03:04:05+00:00"}
        # git strips the blank run of PROSE when it makes the commit and again in the amend: the same message.
        made(r, repo, body, env=dict(who(("Beto", "beto@example.com")), **dates))
        # What is staged and not committed stays out of it; another commit checked out does not take the message.
        fix = way(r, repo, branch)[1]
        expect("git commit --amend " in fix, "an amend is said: " + fix)
        r.g(repo, "checkout", "-q", "--detach", "main")
        held = head(r, repo)
        run(r, repo, fix)
        expect(head(r, repo) == held, "on another commit it does nothing")
        r.g(repo, "checkout", "-q", branch)
        put(repo / "staged.txt", "not yet\n")
        r.g(repo, "add", "staged.txt")
        followed(r, repo, remote, branch, AI)
        expect(r.g(repo, "diff", "--cached", "--name-only").stdout.split() == ["staged.txt"], "what was staged is still staged")
        r.g(repo, "rm", "-q", "-f", "staged.txt")
    # A merge with an edit by hand, alone and last.
    r.g(repo, "checkout", "-q", "-b", "side", "main")
    made(r, repo, "side\n")
    r.g(repo, "checkout", "-q", "-b", "feat/lastmerge", "main")
    made(r, repo, "mine\n")
    r.run([r.git, "merge", "-q", "--no-ff", "--no-commit", "side"], cwd=repo)
    put(repo / "by-hand.txt", "an edit no parent has\n")
    r.g(repo, "add", "-A")
    r.run([r.git, "commit", "-q", "--no-verify", "-m", "merge side\n\n" + AI], cwd=repo)
    followed(r, repo, remote, "feat/lastmerge", AI)
    # One line, but not in the last commit: an amend would be the wrong commit.
    r.g(repo, "checkout", "-q", "-b", "feat/under", "main")
    made(r, repo, "under\n\n" + AI + "\n")
    made(r, repo, "over\n")
    expect("--amend" not in followed(r, repo, remote, "feat/under", AI)[0], "no amend for a commit under another")
    return "two messages, a merge, a commit under another"


def a_line_and_an_identity_go_in_one_command(r):
    repo, remote = project(r, "both")
    r.g(repo, "checkout", "-q", "-b", "feat/both")
    made(r, repo, "tool\n", env=who(CLAUDE, CLAUDE))
    made(r, repo, "both\n\n" + AI + "\n", env=who(CLAUDE))
    made(r, repo, "line\n\n" + AI + "\n")
    before = history(r, repo, "feat/both")
    said, fix, _ = way(r, repo, "feat/both")
    expect(run(r, repo, fix).returncode == 0, "it works: " + fix)
    after = history(r, repo, "feat/both")
    ana = "Ana <ana@example.com>"
    expect([c[0] for c in after] == [c[0] for c in before] and all(c[2:4] == [ana, ana] for c in after), "the trees, the names: %s" % after)
    expect([c[6].strip() for c in after] == ["tool", "both", "line"], "the lines: %s" % after)
    out = push(r, repo, "origin", "feat/both")
    expect(out.returncode == 0 and remote_ref(r, remote, "refs/heads/feat/both") == head(r, repo), "the push goes: " + text(out))
    return "three commits, one command"


TESTS = [an_edit_inside_a_merge_is_kept, several_commits_lose_only_the_lines, the_last_commit_alone_is_amended,
         a_line_and_an_identity_go_in_one_command]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    fails = 0
    with tempfile.TemporaryDirectory(prefix="uak-way-out-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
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
    print("TRAILERS_WAY_OUT_RESULT %s failed=%d" % ("PASS" if not fails else "FAIL", fails))
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
