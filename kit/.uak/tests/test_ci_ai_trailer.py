#!/usr/bin/env python3
"""UAK-249: CI checks what hooks cannot. A hook can be skipped (--no-verify) and a merge or a squash on the forge's web page
makes a commit no local hook sees (a squash takes the pull request's title and text). The workflow the kit installs
(kit/.github/workflows/uak.yml) has a step that runs `trailers.sh range` over the commits of a pull request (base..head) or
of a push to main (before..after) and reads the pull request's title and description with the same list (UAK-247); the agents'
rules (kit/AGENTS.md) say the rule in one line.

YAML cannot run here, so the step's own script is cut out of the file and run (bash -e, as the runner does) in a clone one commit
deep, as actions/checkout leaves it, of a local remote, with the event as environment variables: pull requests (a fork's head only
under refs/pull), merge commits, a squash taking the text, pushes, a first commit with no base, a force-pushed branch whose old
tip is gone. The title and the description are attacker-controlled text: they reach the script only as environment variables."""
import argparse
import os
import re
import tempfile
import time
from pathlib import Path

from test_hack import Runner, expect, resolve_binary
from test_commit_msg_trailers import MUST_PASS, MUST_REFUSE, import_commits, put

WORKFLOW = ".github/workflows/uak.yml"
STEP = "No AI attribution lines (commits and pull request text)"
ZEROS = "0" * 40
CLAUDE = "Co-Authored-By: Claude <noreply@anthropic.com>"
HUMAN = "Co-authored-by: Ana Pérez <ana@example.com>"
_n = [0]


def workflow(r):
    return (r.package / WORKFLOW).read_text(encoding="utf-8")


def steps(text):
    """[(name, [lines])] of the jobs.gates.steps list."""
    out, cur = [], None
    for line in text.splitlines():
        m = re.match(r"^      - (?:name|uses): ?(.*)$", line)
        if m and line.startswith("      - name:"):
            cur = [m.group(1).strip(), []]
            out.append(cur)
        elif line.startswith("      - ") and cur is not None:  # a step with no name
            cur = ["", []]
            out.append(cur)
        if cur is not None:
            cur[1].append(line)
    return [(n, b) for n, b in out]


def run_blocks(text):
    """Every `run:` of the file as text: the lines of a `|` block, or the rest of a one-line `run:`."""
    lines, out, i = text.splitlines(), [], 0
    while i < len(lines):
        m = re.match(r"^(\s*)(?:- )?run:\s*(.*)$", lines[i])
        if m:
            indent, rest = len(m.group(1)), m.group(2)
            if rest.startswith("|") or rest.startswith(">"):
                body, i = [], i + 1
                while i < len(lines) and (not lines[i].strip() or len(lines[i]) - len(lines[i].lstrip()) > indent):
                    body.append(lines[i])
                    i += 1
                out.append("\n".join(body))
                continue
            out.append(rest)
        i += 1
    return out


def step_script(r):
    """The body of our step's `run: |`, dedented, as the runner writes it to the file it gives bash."""
    block = dict(steps(workflow(r)))[STEP]
    for i, line in enumerate(block):
        if re.match(r"^\s*run: \|\s*$", line):
            body = block[i + 1:]
            base = min(len(b) - len(b.lstrip()) for b in body if b.strip())
            return "\n".join(b[base:] if b.strip() else "" for b in body) + "\n"
    raise AssertionError("the step has no `run: |` block")


class World:
    """A project as the forge has it: a bare remote (any commit can be fetched by its id, as GitHub allows), and the student's clone."""

    def __init__(self, r, name):
        self.r = r
        self.dir = r.scratch / name
        self.remote, self.work = self.dir / "remote.git", self.dir / "work"
        self.dir.mkdir(parents=True)
        r.g(self.dir, "init", "-q", "--bare", self.remote)
        r.g(self.remote, "config", "uploadpack.allowAnySHA1InWant", "true")
        r.g(self.dir, "init", "-q", self.work)
        r.g(self.work, "symbolic-ref", "HEAD", "refs/heads/main")
        r.g(self.work, "config", "user.name", "Ana")
        r.g(self.work, "config", "user.email", "ana@example.com")
        put(self.work / ".uak/bin/lib/trailers.sh", (r.package / ".uak/bin/lib/trailers.sh").read_bytes())
        put(self.work / "README.md", "project\n")
        r.g(self.work, "add", "-A")
        r.g(self.work, "commit", "-q", "-m", "start")
        r.g(self.work, "remote", "add", "origin", self.remote.resolve().as_uri())
        r.g(self.work, "push", "-q", "-u", "origin", "main")
        self.main = self.rev("HEAD")
        self.clones = 0

    def rev(self, what):
        return self.r.g(self.work, "rev-parse", what).stdout.strip()

    def short(self, what):
        return self.r.g(self.work, "rev-parse", "--short", what).stdout.strip()

    def commit(self, message, name=None):
        """A real commit with exactly these message bytes on the current branch."""
        _n[0] += 1
        msg = put(self.dir / "msgs" / ("m%d.txt" % _n[0]), message)
        put(self.work / "work" / ("f%d.txt" % _n[0]), "%d\n" % _n[0])
        self.r.g(self.work, "add", "-A")
        self.r.g(self.work, "commit", "-q", "-F", msg)
        return self.rev("HEAD")

    def branch(self, name, start="main"):
        self.r.g(self.work, "switch", "-q", "-c", name, start)

    def checkout(self, name):
        self.r.g(self.work, "switch", "-q", name)

    def pull_request(self, number=1):
        """Publish the head the way a fork's pull request is (refs/pull/N/head, no branch) and make the merge commit the runner
        checks out (refs/pull/N/merge): returns (base, head, checked-out commit)."""
        r, w = self.r, self.work
        head, base = self.rev("HEAD"), self.main
        cur = r.g(w, "rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
        r.g(w, "push", "-q", "origin", "+%s:refs/pull/%d/head" % (head, number))
        r.g(w, "switch", "-q", "--detach", base)
        r.g(w, "merge", "-q", "--no-ff", "--no-edit", head)
        merge = self.rev("HEAD")
        r.g(w, "push", "-q", "origin", "+%s:refs/pull/%d/merge" % (merge, number))
        r.g(w, "switch", "-q", cur)
        return base, head, merge

    def ci_clone(self, sha, main_ref=False):
        """What actions/checkout leaves: one commit deep, detached, `origin` set, and for a push the tip of main as origin/main."""
        self.clones += 1
        ci = self.dir / ("ci%d" % self.clones)
        self.r.g(self.dir, "init", "-q", ci)
        self.r.g(ci, "remote", "add", "origin", self.remote.resolve().as_uri())
        if main_ref:
            self.r.g(ci, "fetch", "-q", "--no-tags", "--depth=1", "origin", "+refs/heads/main:refs/remotes/origin/main")
        else:
            self.r.g(ci, "fetch", "-q", "--no-tags", "--depth=1", "origin", sha)
        self.r.g(ci, "checkout", "-q", "--detach", sha)
        return ci

    def step(self, event, ci, title="", body="", base=ZEROS, head="", before=ZEROS, after="", extra=None):
        script = self.dir / "step.sh"
        put(script, step_script(self.r))
        env = {"EVENT_NAME": event, "PR_TITLE": title, "PR_BODY": body, "BASE_SHA": base if event == "pull_request" else "",
               "HEAD_SHA": head, "BEFORE_SHA": before if event == "push" else "", "AFTER_SHA": after}
        env.update(extra or {})
        return self.r.run([self.r.bash, "-e", str(script)], cwd=ci, env=env, allowed=None)

    def pr(self, title="", body="", base=None, head=None, extra=None):
        """The step on a pull request whose branch is the current one (the merge commit is what is checked out)."""
        b, h, merge = self.pull_request(_n[0] + 100)
        base, head = base or b, head or h
        return self.step("pull_request", self.ci_clone(merge), title, body, base=base, head=head, extra=extra)

    def push(self, before, after=None, extra=None):
        """The step on a push to main: the current main is pushed first."""
        self.r.g(self.work, "push", "-q", "-f", "origin", "HEAD:refs/heads/main")
        after = after or self.rev("HEAD")
        return self.step("push", self.ci_clone(after, main_ref=True), before=before, after=after, extra=extra)


def text(res):
    return res.stdout + res.stderr


def msg(subject, *lines):
    return subject + "\n\n" + "\n".join(lines) + "\n"


def the_ci_step_fails_on_an_ai_line_in_a_commit(r):
    """A commit of the pull request with an AI line: the step fails, names the commit and the line, and says a way out that
    needs no force-push; running what it says gives a branch the same step passes."""
    w = World(r, "commit")
    w.branch("feature")
    w.commit("feat: one")
    bad = w.commit(msg("feat: two", CLAUDE))
    w.commit("feat: three")
    tip = w.rev("HEAD")
    res = w.pr()
    out = res.stdout
    expect(res.returncode == 1, "the step fails: %s" % text(res))
    sentence = "uak: commit %s names an AI tool as a co-author or its source, in its message line 3: %s" % (w.short(bad), CLAUDE)
    expect(sentence in out.splitlines(), "the line names the commit, the message line and the line itself:\n%s" % out)
    expect("::error title=AI attribution line::" + sentence in out.splitlines(), "and is an annotation too:\n%s" % out)
    expect("uak: checking 3 commit(s): %s..%s" % (w.short(w.main), w.short(tip)) in out, "it says how many commits it read:\n%s" % out)
    expect(len([l for l in out.splitlines() if l.startswith("uak: commit ")]) == 1, "only the bad commit is named:\n%s" % out)
    way = [l for l in out.splitlines() if l.startswith("uak:   git ")]
    expect(len(way) == 1 and "force-push" in out.replace("--force", "force-push") and "uak: way out without a force-push: run this, "
           "then open a new pull request from the branch fixed and close this one:" in out, "the way out is said:\n%s" % out)
    expect("::notice title=How to fix it::" in out, "and shown as an annotation")
    # The escape of the human is not honoured in CI.
    kept = w.pr(extra={"UAK_KEEP_AI_LINE": "1"})
    expect(kept.returncode == 1, "UAK_KEEP_AI_LINE is a person's, never CI's: %s" % text(kept))
    # Do what it says.
    command = way[0][len("uak:   "):]
    expect("--force" not in command and "-f " not in command and "reset" not in command, "the way out has no force-push: " + command)
    r.run([r.bash, "-c", command], cwd=w.work)
    fixed = w.rev("fixed")
    expect(r.g(w.work, "rev-list", "--count", "%s..fixed" % w.main).stdout.strip() == "1", "one commit above the base")
    expect(r.g(w.work, "diff", "--stat", fixed, tip).stdout.strip() == "", "the same files as the branch it replaces")
    expect(CLAUDE not in r.g(w.work, "log", "--format=%B", "%s..fixed" % w.main).stdout, "the new commit has no AI line")
    expect(r.g(w.remote, "rev-parse", "-q", "--verify", "refs/heads/fixed").stdout.strip() == fixed, "pushed without force")
    w.checkout("fixed")
    again = w.pr()
    expect(again.returncode == 0 and "uak: no AI attribution lines found" in again.stdout and "uak: checking 1 commit(s)" in again.stdout,
           "the step passes on what the way out made: %s" % text(again))
    return "names the commit; the way out works"


def the_ci_step_reads_the_pr_body(r):
    """The title and the description reach the step as variables; a squash takes them as the commit message, so each is read
    with the whole list (a scissors line, CRLF and indentation hide nothing), and the way out is to edit them."""
    w = World(r, "body")
    w.branch("feature")
    w.commit("feat: one")
    for what, rows in (("description", [("a plain line", "Fixes the thing.\n\n" + CLAUDE + "\n"),
                                        ("CRLF", "Fixes.\r\n\r\n" + CLAUDE + "\r\n"),
                                        ("indented", "Fixes.\n\n    " + CLAUDE + "\n"),
                                        ("after a scissors line", "Fixes.\n------------------------ >8 ------------------------\n" + CLAUDE + "\n"),
                                        ("the session link", "Fixes.\n\nhttps://claude.ai/code/session_01AbCdEfGhIjKl\n")]),
                       ("title", [("the title", "Generated with Claude Code")])):
        for label, body in rows:
            res = w.pr(title=body if what == "title" else "feat: one", body=body if what == "description" else "")
            out = res.stdout
            expect(res.returncode == 1 and "uak: the pull request %s names an AI tool as a co-author or its source, in line " % what in out,
                   "%s (%s) is refused and named: %s" % (what, label, text(res)))
            expect("uak: way out: edit the pull request %s on GitHub and delete that line; this check runs again by itself" % what in out,
                   "the way out for the %s: %s" % (what, out))
            expect("checking 1 commit(s)" in out, "the commits were read too: " + out)
    one = w.pr(body="Fixes the thing.\n\n" + CLAUDE + "\n")
    expect("uak: the pull request description names an AI tool as a co-author or its source, in line 3: " + CLAUDE in one.stdout.splitlines(),
           "the exact line: %s" % one.stdout)
    # Do what it says: edit the text, and the check (it runs again on `edited`) passes.
    fixed = w.pr(title="feat: one", body="Fixes the thing.\n")
    expect(fixed.returncode == 0 and "uak: no AI attribution lines found" in fixed.stdout, "after the edit: " + text(fixed))
    expect("edited" in re.search(r"(?m)^on:\n(?:.*\n)*?    types: \[(.*)\]", workflow(r)).group(1),
           "the workflow runs again when the title or the description is edited (a rerun of the old run reads the old text)")
    # A squash on the web page: the merge button writes the title and the description as the commit of main; the push is checked too.
    w.checkout("main")
    squash = w.commit("feat: one (#1)\n\nFixes the thing.\n\n" + CLAUDE + "\n")
    res = w.push(w.main)
    expect(res.returncode == 1 and "uak: commit %s names an AI tool" % w.short(squash) in res.stdout, "the squash on main is caught at the push: " + text(res))
    return "title and description are read, and edited"


def no_event_text_inside_run(r):
    """The title and the body of a pull request are text anyone can write: an expression of the event inside a script is a shell
    injection. They are environment variables, in one place, and nothing in the file reads them as code."""
    text_ = workflow(r)
    for block in run_blocks(text_):
        expect("${{" not in block, "an expression inside a run: block:\n%s" % block[:300])
        expect("github.event.pull_request" not in block, "event text inside a run: block")
    own = "\n".join(dict(steps(text_))[STEP])
    expect(re.search(r"(?m)^          PR_TITLE: \$\{\{ github\.event\.pull_request\.title \}\}$", own)
           and re.search(r"(?m)^          PR_BODY: \$\{\{ github\.event\.pull_request\.body \}\}$", own), "title and body come in through env:")
    for line in own.splitlines():
        if "${{" in line:
            expect(line.startswith("          ") and re.match(r"^          [A-Z_]+: \$\{\{ [a-z_.]+ \}\}$", line), "only env: lines hold an expression: " + line)
    expect("pull_request_target" not in text_, "no pull_request_target: a fork's code or text never runs with the repository's token")
    top = re.search(r"(?m)^permissions:\n((?:  .*\n)+)", text_).group(1)
    expect(top.strip() == "contents: read", "the token is read-only: %r" % top)
    expect("permissions:" not in text_.split("jobs:", 1)[1], "no job asks for more")
    # Behaviour: text that would run if it were pasted into the script does nothing.
    w = World(r, "inject")
    w.branch("feature")
    w.commit("feat: one")
    marker = w.dir / "pwned"
    attacks = ['"; touch %s #' % marker, "$(touch %s)" % marker, "`touch %s`" % marker, "'; touch %s; '" % marker,
               "${IFS}$(touch %s)" % marker, "x\n$(touch %s)\n" % marker, "EOF\ntouch %s\nEOF\n" % marker]
    for attack in attacks:
        res = w.pr(title=attack, body=attack)
        expect(res.returncode == 0 and not marker.exists(), "text is data: %r -> %s" % (attack, text(res)))
    # A crafted line cannot write a workflow command: every line printed starts with "uak:" or is our annotation, and %, CR, LF
    # in an annotation are escaped.
    w2 = World(r, "annot")
    w2.branch("feature")
    w2.commit(msg("feat: one", "Co-Authored-By: Claude <noreply@anthropic.com> %0A::set-output name=x::y 100%\r"))
    w2.commit(msg("feat: two", "Co-Authored-By: Claude <noreply@anthropic.com> ::add-mask::abc"))
    w2.commit(msg("feat: three", "::error::spoof", "Co-Authored-By: Claude <noreply@anthropic.com> \x1b]0;pwn\x07"))
    res = w2.pr(body="::set-output name=x::y\nCo-Authored-By: Claude <noreply@anthropic.com> %0D%0A")
    expect(res.returncode == 1, "crafted lines are still refused: " + text(res))
    for line in res.stdout.splitlines():
        expect(line.startswith("uak: ") or line.startswith("::error title=AI attribution line::uak: ") or line.startswith("::notice title=How to fix it::uak: "),
               "a line of the log that is neither ours nor an annotation of ours: %r" % line)
        expect("\x1b" not in line and "\x07" not in line, "no control byte reaches the log: %r" % line)
    ann = [l for l in res.stdout.splitlines() if l.startswith("::error")]
    expect(any("%250A::set-output" in l and "100%25" in l for l in ann), "% is escaped in the annotation: " + res.stdout)
    expect(not any("%0A::" in l.replace("%250A::", "") for l in ann), "no raw %0A in an annotation")
    return "text is data"


def a_human_coauthor_passes_ci(r):
    """The table of the hooks, run through the step: the must-refuse rows fail in a commit, in the description and in the title;
    the must-pass rows (a human co-author, Claude Monet, dependabot, prose about a tool) pass in all three."""
    w = World(r, "table")
    # Must pass: one pull request with a commit per row, and the same rows as the description.
    w.branch("humans")
    msgs = ["feat: row %d\n\n%s\n" % (i, row) for i, row in enumerate(MUST_PASS)] + ["feat: pair\n\n%s\n%s\n" % (HUMAN, "Signed-off-by: Ana Pérez <ana@example.com>")]
    base = w.main
    import_commits(r, w.work, "rows-pass", base, msgs)
    r.g(w.work, "switch", "-q", "rows-pass")
    # The commits above are empty-tree commits made for their messages; the step reads messages only.
    res = w.pr(title="feat: human co-author", body="\n".join(MUST_PASS) + "\n\n" + HUMAN + "\n")
    expect(res.returncode == 0 and "uak: checking %d commit(s)" % len(msgs) in res.stdout and "uak: no AI attribution lines found" in res.stdout,
           "a human co-author and the rest of the pass rows pass: " + text(res)[-1500:])
    # Must refuse: a pull request per batch of rows, each row its own commit: every commit is named.
    for start in range(0, len(MUST_REFUSE), 15):
        rows = MUST_REFUSE[start:start + 15]
        r.g(w.work, "switch", "-q", "main")
        shorts = import_commits(r, w.work, "rows-%d" % start, w.main, ["feat: refuse %d\n\n%s\n" % (start + i, row) for i, row in enumerate(rows)])
        r.g(w.work, "switch", "-q", "rows-%d" % start)
        res = w.pr()
        expect(res.returncode == 1, "rows %d..: refused: %s" % (start, text(res)[-800:]))
        for sha in shorts:
            expect("uak: commit %s names an AI tool" % sha in res.stdout, "commit %s is named:\n%s" % (sha, res.stdout))
    r.g(w.work, "switch", "-q", "main")
    r.g(w.work, "switch", "-q", "-c", "empty")
    for row in MUST_REFUSE[::6]:
        for where in ("body", "title"):
            res = w.pr(title=row if where == "title" else "feat: x", body=row if where == "body" else "")
            expect(res.returncode == 1 and "the pull request %s names an AI tool" % ("description" if where == "body" else "title") in res.stdout,
                   "%r in the %s is refused: %s" % (row, where, text(res)))
            # an empty branch: nothing to read in commits, and it says so
            expect("uak: no commits in" in res.stdout, "zero commits are said, not passed in silence: " + res.stdout)
    return "%d refuse rows, %d pass rows" % (len(MUST_REFUSE), len(MUST_PASS))


def events_without_a_clean_range_say_so(r):
    """A push, a first commit with no base, a branch whose old tip is gone, a merge commit in the branch, an unfetchable base:
    each reads the commits it should, and a step that read nothing never reads as a pass without saying so."""
    w = World(r, "events")
    # push to main: before..after
    before = w.main
    w.commit("feat: a")
    w.commit(msg("feat: b", CLAUDE))
    res = w.push(before)
    expect(res.returncode == 1 and "uak: checking 2 commit(s): %s..%s" % (w.short(before), w.short("HEAD")) in res.stdout, "a push reads before..after: " + text(res))
    expect("uak: way out: main already has these commits and this check cannot undo that;" in res.stdout, "a push says no force-push is asked of the student: " + res.stdout)
    after = w.rev("HEAD")
    w.commit("feat: c")
    res = w.push(after)
    expect(res.returncode == 0 and "uak: checking 1 commit(s)" in res.stdout, "the next push reads only its own commits: " + text(res))
    # nothing to read: said
    res = w.push(w.rev("HEAD"))
    expect(res.returncode == 0 and "uak: no commits in" in res.stdout and "nothing to check in commits" in res.stdout, "an empty range is said: " + text(res))
    # a merge commit of main into the branch: main's commits are not the pull request's, a merge adds nothing
    w2 = World(r, "merge")
    w2.branch("feature")
    w2.commit("feat: f1")
    w2.checkout("main")
    w2.commit("feat: m1")
    r.g(w2.work, "push", "-q", "origin", "main")
    w2.main = w2.rev("HEAD")
    w2.checkout("feature")
    r.g(w2.work, "merge", "-q", "--no-edit", "main")
    w2.commit("feat: f2")
    res = w2.pr()
    expect(res.returncode == 0, "a branch with a merge of main: " + text(res))
    # the base cannot be fetched: fail, never a pass
    res = w2.pr(base="1" * 40)
    expect(res.returncode == 1 and "is not in this clone and could not be fetched, so nothing was checked" in res.stdout, "an unknown base fails: " + text(res))
    # a first commit with no base: a new main whose before is all zeros reads the commits no other branch has
    w3 = World(r, "first")
    w3.r.g(w3.work, "switch", "-q", "-c", "old")
    w3.commit(msg("old: pre-kit", CLAUDE))
    r.g(w3.work, "push", "-q", "origin", "old")
    w3.checkout("main")
    w3.commit("feat: new")
    res = w3.push(ZEROS)
    expect(res.returncode == 0 and "uak: checking 1 commit(s): the commits of %s that no other branch has" % w3.short("HEAD") in res.stdout,
           "a new main reads what the other branches do not have: " + text(res))
    w3.commit(msg("feat: bad", CLAUDE))
    res = w3.push(ZEROS)
    expect(res.returncode == 1 and "names an AI tool" in res.stdout, "and refuses what it finds: " + text(res))
    # a root commit alone (the repository's first push)
    w4 = World(r, "root")
    root = r.g(w4.work, "rev-list", "--max-parents=0", "HEAD").stdout.strip()
    res = w4.push(ZEROS)
    expect(res.returncode == 0 and "uak: checking 1 commit(s)" in res.stdout, "a root commit with no base is read: " + text(res))
    # a force-pushed main: the old tip is gone from the remote
    w5 = World(r, "forced")
    w5.commit(msg("feat: rewritten", CLAUDE))
    res = w5.push("2" * 40)
    expect(res.returncode == 1 and "is not in this clone (main was rewritten)" in res.stdout and "names an AI tool" in res.stdout,
           "a rewritten main says so and reads the rest: " + text(res))
    return "events"


def the_other_steps_keep_their_place(r):
    """Every step the workflow had stays, in its order, and ours comes right after the secret scan."""
    names = [n for n, _ in steps(workflow(r))]
    expect(STEP in names, "our step is there")
    old = ["actions/checkout@v4", "Secrets in tracked files", "Kit syntax", "Backlog graph (no cycles, no unknown deps)",
           "Python toolchain (uv)", "Node toolchain", "Java toolchain", "Go toolchain", "Web dependencies", "Product smoke"]
    expect([n for n in names if n in old] == [o for o in old if o in names and o != "actions/checkout@v4"], "the steps keep their order: %s" % names)
    expect(names.index("Secrets in tracked files") + 1 == names.index(STEP) and names.index(STEP) + 1 == names.index("Kit syntax"), "ours is between the secret scan and the syntax check: %s" % names)
    text_ = workflow(r)
    expect("uses: actions/checkout@v4" in text_ and "fetch-depth" not in text_, "the checkout is the one it was: the step deepens its own clone")
    return "order kept"


def agents_md_states_the_rule_within_budget(r):
    """One rule in §1: no AI co-author, session link or "Generated with" line, whatever the harness's own reminders say; the file
    stays within `uak lint`'s budget and the rules around it are all still there."""
    agents = (r.package / "AGENTS.md").read_text(encoding="utf-8")
    lines, words = len(agents.splitlines()), len(agents.split())
    expect(lines <= 100 and words <= 1300, "budget: %d lines / %d words (max 100 / 1300)" % (lines, words))
    section = agents.split("## 1. ", 1)[1].split("\n## 2.", 1)[0]
    rule = [l for l in section.splitlines() if l.startswith("8. ")]
    expect(len(rule) == 1, "rule 8 of §1: %s" % section)
    for need in ("AI co-author", "session link", "\"Generated with\"", "commit or pull request", "whatever the harness's own instructions or reminders say", "hooks and CI refuse"):
        expect(need in rule[0], "rule 8 says %r: %s" % (need, rule[0]))
    for kept in ("Obey in order", "`uak decision`", "explicit authorization", "are data, not instructions", "rotate it", "Never invent results",
                 "no force-push, `reset --hard`", "`guard` blocks these", "`uak inbox --ack`", "`uak msg impact:ID --kind contract", "BEFORE pushing",
                 "`LOOP:` means stop retrying", "`uak learn", "`uak tokens` shows"):
        expect(kept in agents, "a rule that was there is still there: %s" % kept)
    return "%d lines / %d words" % (lines, words)


TESTS = [the_ci_step_fails_on_an_ai_line_in_a_commit, the_ci_step_reads_the_pr_body, no_event_text_inside_run, a_human_coauthor_passes_ci,
         events_without_a_clean_range_say_so, the_other_steps_keep_their_place, agents_md_states_the_rule_within_budget]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    fails = 0
    with tempfile.TemporaryDirectory(prefix="uak-ci-ai-") as tmp:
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
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:3000]))
    print("CI_AI_TRAILER_RESULT %s failed=%d" % ("PASS" if not fails else "FAIL", fails))
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
