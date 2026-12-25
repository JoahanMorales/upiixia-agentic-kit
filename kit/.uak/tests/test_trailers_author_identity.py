#!/usr/bin/env python3
"""UAK-467: a commit whose author or committer is an AI tool's address is refused as a co-author line is.
Seen on 2026-12-16 (main 2f26f717b): the check read the messages of the commits only, and one project had 15 commits, merge
commits among them, made with a tool's default identity. trailers_scan_revs now reads the two addresses of each commit with
the test the trailers use (ai_addr), so the pre-push hook and the CI step refuse them. Only the address is judged, never the
name: Claude Monet with his own address passes.

Real Git and the project's own hooks, a local bare remote, and the CI step cut out of the workflow the kit installs."""
import argparse
import tempfile
import time
from pathlib import Path

from test_hack import Runner, expect, resolve_binary
from test_ci_ai_trailer import World
from test_commit_msg_trailers import commit, head, lib, project, push, put, raw, remote_ref, short, terminal_safe, text

# Data, built here: a tool's addresses as the tools write them.
AT = "@"
CLAUDE = ("Claude", "noreply" + AT + "anthropic.com")
TOOLS = [
    CLAUDE,
    ("Claude", "claude" + AT + "anthropic.com"),
    ("Ana", "NoReply" + AT + "Anthropic.com"),                      # a person's name does not hide the address; case neither
    ("Cursor Agent", "cursoragent" + AT + "cursor.com"),
    ("codex", "codex" + AT + "openai.com"),
    ("devin", "devin" + AT + "devin.ai"),
    ("Copilot", "198982749+Copilot" + AT + "users.noreply.github.com"),
    ("devin-ai-integration[bot]", "158243242+devin-ai-integration[bot]" + AT + "users.noreply.github.com"),
]
PEOPLE = [
    ("Ana", "ana@example.com"),
    ("Claude", "claude@example.org"),                               # a first name
    ("Claude", "noreply@example.org"),                              # the name alone never decides
    ("Claude Monet", "claude.monet@example.org"),
    ("Devin", "4242+devin@users.noreply.github.com"),
    ("Claude", "77+claude@users.noreply.github.com"),
    ("Ana", "ana" + AT + "anthropic.com"),                          # a person who works at a maker
    ("Ana", "noreply" + AT + "notanthropic.com"),                   # companies that only look like a maker
    ("Ana", "claude" + AT + "anthropic.com.example.org"),
    ("Ana", "claude" + AT + "mail-anthropic.com"),
    ("Cursor", "hola@cursor.example"),
    ("GitHub", "noreply" + AT + "github.com"),                      # the committer of a merge on the web page
    ("dependabot[bot]", "49699333+dependabot[bot]" + AT + "users.noreply.github.com"),
    ("Codex Smith", "codex.smith@example.com"),
    ("Devin", "devin@example.com"),
    ("Pérez " + "Söderström", "perez@example.mx"),
]
WHY = "is an AI tool's identity: set git config user.name and user.email to the person's"


def who(author=None, committer=None):
    env = {}
    for role, pair in (("AUTHOR", author), ("COMMITTER", committer)):
        if pair:
            env["GIT_%s_NAME" % role], env["GIT_%s_EMAIL" % role] = pair
    return env


def make(r, repo, message, author=None, committer=None, *flags):
    out = commit(r, repo, message, *flags, env=who(author, committer))
    expect(out.returncode == 0, "the commit is made: " + text(out))
    return short(r, repo)


def named(out, sha, role):
    """The line of the refusal that names this commit for this role."""
    rows = [l for l in text(out).splitlines() if l.startswith("  %s " % sha) and "%s %s" % (role, WHY) in l]
    return rows[0] if rows else ""


def refused(r, repo, remote, branch, sha, role, pair, why):
    out = push(r, repo, "origin", branch)
    row = named(out, sha, role)
    expect(out.returncode != 0 and row, "%s: the push is refused and names %s: %s" % (why, sha, text(out)[-900:]))
    expect("%s <%s>" % pair in row, "%s: the identity is shown: %s" % (why, row))
    expect(not remote_ref(r, remote, "refs/heads/" + branch), "%s: nothing reached the remote" % why)
    return out


def a_tool_author_is_refused(r):
    repo, remote = project(r, "author")
    for i, pair in enumerate(TOOLS):
        r.g(repo, "checkout", "-q", "-b", "feat/a%d" % i, "main")
        sha = make(r, repo, "one\n", author=pair)
        refused(r, repo, remote, "feat/a%d" % i, sha, "author", pair, pair[1])
    # A merge commit made as the tool, over clean commits: the merge alone is named.
    r.g(repo, "checkout", "-q", "-b", "side", "main")
    side = make(r, repo, "side\n")
    r.g(repo, "checkout", "-q", "-b", "feat/merge", "main")
    make(r, repo, "mine\n")
    r.run([r.git, "merge", "-q", "--no-ff", "-m", "merge side", "side"], cwd=repo, env=who(CLAUDE, CLAUDE))
    sha = short(r, repo)
    out = refused(r, repo, remote, "feat/merge", sha, "author", CLAUDE, "a merge")
    expect(not named(out, side, "author") and text(out).count(WHY) == 1, "one commit, one line, though it is author and committer: " + text(out))
    return "%d addresses and a merge" % len(TOOLS)


def a_tool_committer_is_refused(r):
    repo, remote = project(r, "committer")
    for i, pair in enumerate(TOOLS):
        r.g(repo, "checkout", "-q", "-b", "feat/c%d" % i, "main")
        sha = make(r, repo, "one\n", committer=pair)
        out = refused(r, repo, remote, "feat/c%d" % i, sha, "committer", pair, pair[1])
        expect(not named(out, sha, "author"), "the author is a person and is not named: " + text(out))
    return "%d addresses" % len(TOOLS)


def a_persons_address_passes(r):
    repo, remote = project(r, "person")
    r.g(repo, "checkout", "-q", "-b", "feat/people")
    for pair in PEOPLE:
        make(r, repo, "one\n", author=pair)
        make(r, repo, "two\n", committer=pair)
    out = push(r, repo, "origin", "feat/people")
    expect(out.returncode == 0 and remote_ref(r, remote, "refs/heads/feat/people") == head(r, repo), "people pass: " + text(out)[-1500:])
    # A message that speaks of the rule, or is written like the lines the check reads, is no identity.
    make(r, repo, "%s <%s>\n%s <%s>\n\nauthor %s <%s>\n" % (CLAUDE * 3))
    make(r, repo, "", None, None, "--allow-empty-message")
    out = push(r, repo, "origin", "feat/people")
    expect(out.returncode == 0, "a message is not an identity: " + text(out)[-900:])
    return "%d identities, as author and as committer" % len(PEOPLE)


def a_commit_the_base_has_is_not_judged(r):
    """Old commits of a tool that main already has block nobody: not a new branch, not a merge of main into it, not CI."""
    repo, remote = project(r, "base")
    r.g(repo, "checkout", "-q", "-b", "feat/old")
    mine = make(r, repo, "mine\n")
    r.g(repo, "checkout", "-q", "main")
    old = make(r, repo, "old\n", CLAUDE, CLAUDE)
    r.run([r.git, "push", "-q", "origin", "main"], cwd=repo, env={"UAK_KEEP_AI_LINE": "1"})
    r.g(repo, "checkout", "-q", "feat/old")
    r.g(repo, "merge", "-q", "--no-ff", "-m", "merge main", "main")
    out = push(r, repo, "origin", "feat/old")
    expect(out.returncode == 0, "the push passes: " + text(out)[-900:])
    out = r.run([r.bash, str(lib(r)), "range", "main", "HEAD"], cwd=repo, allowed=None)
    expect(out.returncode == 0, "the range passes: " + text(out))
    out = r.run([r.bash, str(lib(r)), "range", mine, "HEAD"], cwd=repo, allowed=None)
    expect(out.returncode == 1 and named(out, old, "author"), "with another base the same commit is judged: " + text(out))
    return "a branch, a merge of main and a range"


def the_refusal_says_how_to_correct_it(r):
    """What the refusal says is done, command by command, and the push goes; the author's date and the message stay."""
    repo, remote = project(r, "way")
    beto = ("Beto", "beto@example.com")
    before = {"GIT_AUTHOR_DATE": "2026-01-02T03:04:05+00:00"}

    def follow(branch, marks):
        """The way out of a refused push: the rebase it prints, each stop corrected with the command it prints."""
        said = text(push(r, repo, "origin", branch))
        lines = [l.strip() for l in said.splitlines()]
        start = [l for l in lines if l.startswith("git rebase -r -i ")]
        fix = [l for l in lines if l.startswith("git commit --amend --no-edit")]
        expect(len(start) == 1 and len(fix) == 1, "one rebase and one correction are said: " + said)
        expect("reword" not in said and "delete the line" not in said and "without the line" not in said, "no line to delete is spoken of: " + said)
        command = start[0].split("    ")[0]
        r.run([r.bash, "-c", command], cwd=repo, env={"GIT_SEQUENCE_EDITOR": "sed -i.bak " + marks})
        for _ in range(9):
            if not (repo / ".git/rebase-merge").is_dir():
                break
            r.run([r.bash, "-c", fix[0]], cwd=repo, env={"GIT_EDITOR": "true"})
        out = push(r, repo, "origin", branch)
        expect(out.returncode == 0 and remote_ref(r, remote, "refs/heads/" + branch) == head(r, repo), "corrected, the push goes: " + text(out))
        return said, fix[0]

    r.g(repo, "checkout", "-q", "-b", "feat/older")
    out = commit(r, repo, "older\n\nits text\n", env=dict(who(CLAUDE, CLAUDE), **before))
    expect(out.returncode == 0, "commit: " + text(out))
    make(r, repo, "newer\n", beto)
    follow("feat/older", "-e '1,/^pick/s/^pick/edit/'")
    log = r.g(repo, "log", "--reverse", "--format=%an|%ae|%at|%s|%b", "main..HEAD").stdout
    expect(log.startswith("Ana|ana@example.com|1767323045|older|its text\n") and "Beto|beto@example.com|" in log,
           "only who made that commit changed: " + log)
    # A committer alone: the person who wrote it stays its author.
    r.g(repo, "checkout", "-q", "-b", "feat/committer", "main")
    make(r, repo, "his\n", beto, CLAUDE)
    said, fix = follow("feat/committer", "-e 's/^pick/edit/'")
    expect("--author" not in said and r.g(repo, "log", "-1", "--format=%ae|%ce").stdout.strip() == "beto@example.com|ana@example.com", "still his: " + said)
    # A merge commit: the stop is a `break` after it.
    r.g(repo, "checkout", "-q", "-b", "side2", "main")
    make(r, repo, "side\n")
    r.g(repo, "checkout", "-q", "-b", "feat/merged", "main")
    make(r, repo, "mine\n")
    r.run([r.git, "merge", "-q", "--no-ff", "-m", "merge side", "side2"], cwd=repo, env=who(CLAUDE, CLAUDE))
    brk = put(r.scratch / "brk.sh", "awk '{ print } /^merge / { print \"break\" }' \"$1\" > \"$1.new\" && cat \"$1.new\" > \"$1\"\n")
    said = text(push(r, repo, "origin", "feat/merged"))
    expect("put a line 'break' after" in said, "how a merge is reached: " + said)
    r.run([r.bash, "-c", [l.strip().split("    ")[0] for l in said.splitlines() if "git rebase -r -i " in l][0]], cwd=repo,
          env={"GIT_SEQUENCE_EDITOR": "bash '%s'" % brk.as_posix()})
    r.run([r.bash, "-c", [l.strip() for l in said.splitlines() if l.strip().startswith("git commit --amend")][0]], cwd=repo, env={"GIT_EDITOR": "true"})
    expect(push(r, repo, "origin", "feat/merged").returncode == 0, "the merge is corrected")
    expect(r.g(repo, "log", "-1", "--format=%p").stdout.count(" ") == 1, "and is still a merge")
    # A line and an identity in one push: both ways out are said, each for its own commits.
    r.g(repo, "checkout", "-q", "-b", "feat/both", "main")
    make(r, repo, "tool\n", CLAUDE)
    r.run([r.git, "commit", "-q", "--no-verify", "--allow-empty", "-m", "x\n\nCo-Authored-By: %s <%s>" % CLAUDE], cwd=repo)
    said = text(push(r, repo, "origin", "feat/both"))
    expect("'reword' and delete the line (each commit keeps its author and date)" in said and "git rebase -r -i " in said and "--author=" in said,
           "both ways: " + said)
    # A lightweight tag brings the commit: the tag is moved after the correction.
    r.g(repo, "checkout", "-q", "--detach", "main")
    make(r, repo, "tagged\n", CLAUDE)
    r.g(repo, "tag", "v9")
    said = text(push(r, repo, "origin", "v9"))
    expect("git rebase -r -i " in said and "git tag -f v9 <new commit>" in said and "delete the line" not in said, "a tag: " + said)
    return "an older commit, a committer, a merge, a line with an identity, a tag"


def the_identity_shown_is_cleaned(r):
    """A name is text anyone writes: no control or bidi character of it reaches the terminal."""
    repo, _ = project(r, "clean")
    r.g(repo, "checkout", "-q", "-b", "feat/x")
    make(r, repo, "one\n", author=("Cla\x1b[31mude\u202e", CLAUDE[1]))
    out = raw(r, [r.git, "push", "-q", "origin", "feat/x"], repo)
    expect(out.returncode != 0 and WHY.encode() in out.stderr, "refused: %r" % out.stderr[-600:])
    expect(not terminal_safe(out.stderr), "%s in %r" % (terminal_safe(out.stderr), out.stderr[-600:]))
    return "escape and bidi characters"


def the_ci_step_refuses_a_tool_identity(r):
    """The step of the installed workflow names the commit and fails (it reads the lines of the range by their shape), and
    does not judge what the base has."""
    w = World(r, "ci")
    w.branch("feature")
    w.commit("feat: one")
    clean = w.pr()
    expect(clean.returncode == 0, "clean: " + text(clean))
    r.run([r.git, "commit", "-q", "--allow-empty", "-m", "feat: two"], cwd=w.work, env=who(*[CLAUDE] * 2))
    bad = w.short("HEAD")
    res = w.pr()
    rows = [l for l in res.stdout.splitlines() if l.startswith("uak: commit %s " % bad)]
    expect(res.returncode == 1 and len(rows) == 1 and "author " + WHY in rows[0], "the step fails and names it: " + text(res))
    return "the installed workflow"


TESTS = [a_tool_author_is_refused, a_tool_committer_is_refused, a_persons_address_passes, a_commit_the_base_has_is_not_judged,
         the_refusal_says_how_to_correct_it, the_identity_shown_is_cleaned, the_ci_step_refuses_a_tool_identity]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    fails = 0
    with tempfile.TemporaryDirectory(prefix="uak-author-id-") as tmp:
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
    print("TRAILERS_AUTHOR_IDENTITY_RESULT %s failed=%d" % ("PASS" if not fails else "FAIL", fails))
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
