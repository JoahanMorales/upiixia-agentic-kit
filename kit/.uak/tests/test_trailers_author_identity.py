#!/usr/bin/env python3
"""UAK-467: a commit whose author or committer is an AI tool's address is refused as a co-author line is.
Seen on 2026-12-16 (main 2f26f717b): the check read the messages of the commits only, and one project had 15 commits, merge
commits among them, made with a tool's default identity. trailers_scan_revs now reads the two addresses of each commit with
the test the trailers use (ai_addr), so the pre-push hook and the CI step refuse them. Only the address is judged, never the
name: Claude Monet with his own address passes.

Real Git and the project's own hooks, a local bare remote, and the CI step cut out of the workflow the kit installs."""
import argparse
import os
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
    """The line of the refusal that names this commit for this role (a tool that is both is named as the author)."""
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


def history(r, repo, tip):
    """Each commit above main, oldest first: tree, number of parents, author, committer, their dates, message."""
    out = r.g(repo, "log", "--reverse", "--topo-order", "--format=%T|%p|%an <%ae>|%cn <%ce>|%at|%ct|%B%x00", "main.." + tip).stdout
    rows = [c.strip("\n").split("|", 6) for c in out.split("\0") if c.strip()]
    return [[c[0], len(c[1].split())] + c[2:] for c in rows]


def corrected(r, repo, remote, branch, cwd=None):
    """The way out of a refused push, run as printed: the names are the person's and nothing else moved; the check it names
    prints nothing; the push goes. Returns the refusal, the history before and after."""
    before, old = history(r, repo, branch), head(r, repo, branch)
    said = text(push(r, repo, "origin", branch))
    lines = [l.strip() for l in said.splitlines()]
    fix = [l for l in lines if "git filter-branch " in l]
    check = [l[len("Check it: "):].split("    ")[0] for l in lines if l.startswith("Check it: git diff ")]
    expect(len(fix) == 1 and len(check) == 1, "one command and its check are said: " + said)
    expect("rebase" not in said and "--amend" not in said and "delete the line" not in said and "without the line" not in said,
           "nothing that makes a merge or a change again: " + said)
    expect("signature" in said and "--force-with-lease" in said, "what is lost is said: " + said)
    expect("Correct only commits that are yours." in said and "a person runs it" in said and "a remote already has" not in said
           and "not on the remote yet" not in said, "whose commits, who runs it, and only what this clone knows: " + said)
    r.run([r.bash, "-c", fix[0]], cwd=cwd or repo)
    out = r.run([r.bash, "-c", check[0]], cwd=cwd or repo)
    expect(old != head(r, repo, branch) and out.stdout == "" and r.g(repo, "diff", old, branch).stdout == "", "the check prints nothing: " + out.stdout)
    after = history(r, repo, branch)
    tools = {"%s <%s>" % t for t in TOOLS}
    want = [[ANA if i in (2, 3) and v in tools else v for i, v in enumerate(row)] for row in before]
    expect(after == want, "only the tool's names changed, commit by commit:\n%s\n%s" % (want, after))
    kept = r.g(repo, "for-each-ref", "--format=%(objectname)", "refs/before-" + old[:7]).stdout.split()
    expect(kept == [old], "the commits as they were are kept: %s" % kept)
    out = push(r, repo, "origin", branch)
    expect(out.returncode == 0 and remote_ref(r, remote, "refs/heads/" + branch) == head(r, repo, branch), "the push goes: " + text(out))
    return said, before, after


ANA = "Ana <ana@example.com>"
BETO = ("Beto", "beto@example.com")
CARRY, ONLY = "These commits also carry an address that is not this clone's user.email: ", "Correct only commits that are yours."


def the_refusal_says_how_to_correct_it(r):
    """Several commits, an empty one, a message of two paragraphs, a commit by somebody else, an author alone, a committer
    alone. The correction runs in a linked worktree, where an agent works."""
    repo, remote = project(r, "way")
    dates = {"GIT_AUTHOR_DATE": "2026-01-02T03:04:05+00:00", "GIT_COMMITTER_DATE": "2026-01-03T03:04:05+00:00"}
    r.g(repo, "branch", "feat/several")
    wt = repo.parent / "wt"
    r.g(repo, "worktree", "add", "-q", str(wt), "feat/several")
    for n, (author, committer) in enumerate([(CLAUDE, CLAUDE), (BETO, BETO), (CLAUDE, BETO), (BETO, CLAUDE)]):
        out = commit(r, wt, "commit %d\n\nits text | and more\n" % n, env=dict(who(author, committer), **dates))
        expect(out.returncode == 0, "commit: " + text(out))
    out = commit(r, wt, "nothing in it\n", "--allow-empty", env=who(CLAUDE, CLAUDE), change=False)
    expect(out.returncode == 0, "commit: " + text(out))
    _, before, after = corrected(r, repo, remote, "feat/several", cwd=wt)
    expect([row[2:4] for row in after] == [[ANA, ANA], ["Beto <beto@example.com>"] * 2, [ANA, "Beto <beto@example.com>"], ["Beto <beto@example.com>", ANA],
                                           [ANA, ANA]] and after[0][4:6] == ["1767323045", "1767409445"], "who and when: %s" % after)
    r.g(repo, "checkout", "-q", "-b", "feat/committer", "main")
    make(r, repo, "his\n", BETO, CLAUDE)
    corrected(r, repo, remote, "feat/committer")
    return "five commits in a worktree, a committer alone"


def the_correction_keeps_an_edit_inside_a_merge(r):
    """The case of the review: a merge that holds an edit made by hand, and a merge of main, whose commits stay main's."""
    repo, remote = project(r, "merge")
    r.g(repo, "checkout", "-q", "-b", "side", "main")
    make(r, repo, "side\n")
    r.g(repo, "checkout", "-q", "-b", "feat/merge", "main")
    make(r, repo, "mine\n", CLAUDE)
    r.run([r.git, "merge", "-q", "--no-ff", "--no-commit", "side"], cwd=repo)
    put(repo / "by-hand.txt", "an edit no parent has\n")
    r.g(repo, "add", "-A")
    r.run([r.git, "commit", "-q", "-m", "merge side"], cwd=repo, env=who(CLAUDE, CLAUDE))
    r.g(repo, "checkout", "-q", "main")
    landed = make(r, repo, "landed\n")
    r.g(repo, "push", "-q", "origin", "main")
    r.g(repo, "checkout", "-q", "feat/merge")
    r.g(repo, "merge", "-q", "--no-ff", "-m", "merge main", "main")
    _, before, after = corrected(r, repo, remote, "feat/merge")
    expect(r.g(repo, "show", "HEAD:by-hand.txt").stdout == "an edit no parent has\n", "the edit is there")
    expect(sorted(row[1] for row in after) == [1, 1, 2, 2] and short(r, repo, "HEAD^2") == landed, "the merges are merges, main's commit is main's: %s" % after)
    return "a merge with an edit by hand, a merge of main"


def a_commit_already_on_a_remote_stays_the_same(r):
    """The branch is on the remote with a tool's commit, then another one is made: only the new one is refused and rewritten.
    The one there is signed: a filter-branch that walks it, even to change nothing, drops the signature and makes it another."""
    repo, remote = project(r, "pushed")
    r.g(repo, "checkout", "-q", "-b", "feat/pushed")
    make(r, repo, "there\n", CLAUDE, CLAUDE)
    top, body = r.g(repo, "cat-file", "commit", "HEAD").stdout.split("\n\n", 1)
    put(repo.parent / "signed", top + "\ngpgsig -----BEGIN PGP SIGNATURE-----\n \n made up\n -----END PGP SIGNATURE-----\n\n" + body)
    r.g(repo, "update-ref", "HEAD", r.g(repo, "hash-object", "-t", "commit", "-w", "--no-filters", str(repo.parent / "signed")).stdout.strip())
    r.run([r.git, "push", "-q", "origin", "feat/pushed"], cwd=repo, env={"UAK_KEEP_AI_LINE": "1"})
    there = head(r, repo)
    new = make(r, repo, "new\n", CLAUDE, CLAUDE)
    said = text(push(r, repo, "origin", "feat/pushed"))
    rows = [l.split()[0] for l in said.splitlines() if " header line " in l]
    expect(rows == [new], "the new one alone is named: " + said)
    r.run([r.bash, "-c", [l.strip() for l in said.splitlines() if "git filter-branch " in l][0]], cwd=repo)
    expect(head(r, repo) != new and head(r, repo, "HEAD^") == there, "the one on the remote is the same object: %s" % r.g(repo, "log", "--format=%H %an").stdout)
    out = push(r, repo, "origin", "feat/pushed")
    expect(out.returncode == 0 and remote_ref(r, remote, "refs/heads/feat/pushed") == head(r, repo), "it goes with no force: " + text(out))
    return "one there, one new"


def the_commit_of_somebody_else_is_named(r):
    """The case of the second review: Beto's commit came from refs/pull/N/head, which no remote-tracking branch holds."""
    repo, _ = project(r, "beto")
    r.g(repo, "checkout", "-q", "-b", "feat/beto")
    mine = make(r, repo, "mine\n", CLAUDE)
    his = make(r, repo, "his\n", CLAUDE, ("Be\u202eto", BETO[1]))
    hers = make(r, repo, "hers\n", BETO, CLAUDE)
    said = text(push(r, repo, "origin", "feat/beto"))
    rows = [l for l in said.splitlines() if CARRY in l]
    expect(len(rows) == 1 and his + " (committer Be" in rows[0] and hers + " (author Beto <beto@example.com>)" in rows[0] and "). " + ONLY in rows[0]
           and mine not in rows[0] and "\u202e" not in rows[0] and "Another person" not in said, "one line names them, not mine, cleaned: %s" % said)

    def says(why, listed):
        got = text(push(r, repo, "origin", "feat/mine"))
        expect("git filter-branch " in got and got.count(ONLY) == 1 and (CARRY in got) == listed, "%s: %s" % (why, got))
        return got
    r.g(repo, "checkout", "-q", "-b", "feat/mine", "main")
    make(r, repo, "mine\n", CLAUDE)
    make(r, repo, "both\n", CLAUDE, CLAUDE)
    says("nobody else", False)
    r.g(repo, "config", "user.email", "ANA@Example.com")
    says("the same address in another case", False)
    # Her own commit is not somebody else's because her clone is set to the tool's address, or to none.
    r.g(repo, "config", "user.email", CLAUDE[1])
    says("user.email is the tool's", False)
    r.g(repo, "config", "--unset", "user.email")
    whole, r.env = r.env, dict(r.env, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")  # nor in this machine's own config
    try:
        says("user.email is not set", False)
    finally:
        r.env = whole
    r.g(repo, "config", "user.email", "ana@example.com")
    for _ in range(7):
        make(r, repo, "his\n", CLAUDE, BETO)
    got = says("a long list", True)
    row = [l for l in got.splitlines() if CARRY in l][0]
    expect(row.count("(committer Beto <beto@example.com>)") == 5 and "and 2 more. " + ONLY in row, "a cut list says how many more: " + row)
    return "a committer and an author, her address in another case, the tool's, none, a long list"


def a_line_and_an_identity_are_both_answered(r):
    repo, _ = project(r, "both")
    r.g(repo, "checkout", "-q", "-b", "feat/both")
    make(r, repo, "tool\n", CLAUDE)
    r.run([r.git, "commit", "-q", "--no-verify", "--allow-empty", "-m", "x\n\nCo-Authored-By: %s <%s>" % CLAUDE], cwd=repo)
    said = text(push(r, repo, "origin", "feat/both"))
    fix = [l for l in said.splitlines() if "git filter-branch " in l]
    expect(len(fix) == 1 and "--env-filter" in fix[0] and "--msg-filter" in fix[0] and "rebase" not in said, "one command for the names and the lines: " + said)
    # A lightweight tag brings the commit: the tag is moved after the correction.
    r.g(repo, "checkout", "-q", "--detach", "main")
    make(r, repo, "tagged\n", CLAUDE)
    r.g(repo, "tag", "v9")
    said = text(push(r, repo, "origin", "v9"))
    expect("git filter-branch " in said and "git tag -f v9 <new commit>" in said and "delete the line" not in said, "a tag: " + said)
    return "a line with an identity, a tag"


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
         the_refusal_says_how_to_correct_it, the_correction_keeps_an_edit_inside_a_merge,
         a_commit_already_on_a_remote_stays_the_same, the_commit_of_somebody_else_is_named,
         a_line_and_an_identity_are_both_answered, the_identity_shown_is_cleaned, the_ci_step_refuses_a_tool_identity]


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
