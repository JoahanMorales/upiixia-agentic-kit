#!/usr/bin/env python3
"""UAK-505: a publish of tokens keeps the rows of the tasks that left its window, and the dashboard reads both branches.
Seen on 2026-12-30: 193 of 454 tasks of a project showed "tokens: not published", because each publish replaced the
machine's file with a scan of the last 30 days, and the older file on the branch claims was dropped by the dashboard.
A small project of its own with a local bare remote, transcripts made here, HOME in the temp folder, no network."""
import argparse
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from test_hack import Runner, expect, resolve_binary
from test_tokens_coverage import enc, remove_tree, this_machine

LIMIT = 300 if os.name == "nt" else 100  # seconds of one case, all its programs together
OLD, NEW = "2026-01-02T03:04Z", "2026-01-03T03:04Z"
DRIVER = r"""
import json, shutil, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import dash
c, backlog = dash.snapshot(sys.argv[2])
f = Path(c) / "tokens" / (sys.argv[3] + ".md")
out = {"text": f.read_bytes().decode("latin-1") if f.is_file() else "", "by_task": dash.build(Path(c), backlog, "x", sys.argv[2])["tokens"]["by_task"]}
shutil.rmtree(str(c), ignore_errors=True)
print(json.dumps(out))
"""


class Timed(Runner):
    """Every program of a case ends inside the case's own time limit."""
    until = None

    def run(self, command, cwd=None, env=None, allowed=(0,), timeout=240):
        left = self.until - time.monotonic() if self.until else timeout
        expect(left > 0, "the case passed its limit of %d s" % LIMIT)
        return Runner.run(self, command, cwd=cwd, env=env, allowed=allowed, timeout=min(timeout, left))


def row(task, *counts, model="claude-x", step="author", scope="lead", harness="claude-code", sessions=1):
    return " | ".join(["- " + task, harness, model, scope, str(sessions)] + [str(c) for c in counts] + [step])


def text_of(machine, stamp, rows):
    return ("# Tokens · machine %s · updated %s · last 30 days\n\nRoot: p #00000000\n"
            "task | harness | model | scope | sessions | input | cache_write | cache_read | output | step\n\n" % (machine, stamp)
            + "".join(r + "\n" for r in rows))


class Project:
    def __init__(self, r, name):
        self.r, self.base = r, r.scratch / name
        self.remote, self.top = self.base / "remote.git", self.base / "project"
        self.cfg = self.base / "claude"
        self.base.mkdir()
        r.g(self.base, "init", "-q", "--bare", self.remote)
        r.g(self.base, "init", "-q", self.top)
        for key, value in (("user.name", "Fixture"), ("user.email", "fixture@example.invalid"), ("remote.origin.url", self.remote.as_posix())):
            r.g(self.top, "config", key, value)
        self.put("main", {".uak/TASKS.md": "# TASKS\n", ".uak/PROJECT.md": "Backlog-Approved: yes\n"})
        self.machine = this_machine(r)
        self.file = "tokens/%s.md" % self.machine

    def put(self, branch, files):
        """The files as one new commit of the branch, on the remote."""
        ref = "refs/heads/" + branch
        has = self.r.g(self.remote, "rev-parse", "-q", "--verify", ref, allowed=None).stdout.strip()
        data = "commit %s\ncommitter F <f@example.invalid> %d +0000\ndata 1\nx\n" % (ref, 1700000000)
        data = data.encode() + (("from %s\n" % has).encode() if has else b"")
        for rel, text in files.items():
            body = text if isinstance(text, bytes) else text.encode("utf-8")
            data += ("M 100644 inline %s\ndata %d\n" % (rel, len(body))).encode() + body + b"\n"
        done = subprocess.run([self.r.git, "fast-import", "--quiet", "--force"], cwd=str(self.remote), input=data, env=self.r.env, capture_output=True, timeout=60)
        expect(done.returncode == 0, "fast-import: " + done.stderr.decode("utf-8", "replace"))

    def earlier(self, branch, rows, stamp=OLD):
        self.put(branch, {self.file: text_of(self.machine, stamp, rows)})

    def spent(self, task, *counts, model="claude-x"):
        """One session of now: its four counts, in the main checkout (main) or in the task's worktree."""
        where = enc(self.top.resolve()) + ("" if task == "main" else "-wt-" + task.lower())
        name = re.sub(r"[^a-z0-9]", "", (task + model).lower())
        usage = dict(zip(("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens"), counts))
        when = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
        folder = self.cfg / "projects" / where
        folder.mkdir(parents=True, exist_ok=True)
        (folder / (name + ".jsonl")).write_text(json.dumps(
            {"type": "assistant", "timestamp": when, "message": {"id": "msg_" + name, "model": model, "usage": usage}}) + "\n", encoding="utf-8")

    def tokens(self, *args, flags=(), **extra):
        env = {"UAK_AGENT": "agent-1", "UAK_REMOTE": "origin", "CLAUDE_CONFIG_DIR": str(self.cfg), "CODEX_HOME": str(self.base / "none"), "UAK_BLACKBOX": "off"}
        env.update(extra)
        return self.r.run([self.r.bash, *flags, (self.r.package / ".uak/bin/tokens").as_posix(), *args], cwd=self.top, env=env, allowed=None)

    def publish(self, **extra):
        out = self.tokens("--publish", **extra)
        expect(out.returncode == 0 and "TOKENS: published to claims-box" in out.stdout, "the publish failed: " + out.stdout + out.stderr)
        expect(out.stderr == "", "a publish that worked says nothing on stderr: " + out.stderr)
        return self.held()

    def held(self):
        out = self.r.g(self.remote, "show", "claims-box:" + self.file, allowed=None)
        return out.stdout if out.returncode == 0 else ""

    def dash(self):
        out = self.r.run([sys.executable, "-c", DRIVER, str(self.r.package / ".uak/bin/lib"), str(self.top), self.machine], cwd=self.top,
                         env={"UAK_REMOTE": "origin", "UAK_NOW": "1800000000"}, allowed=None)
        expect(out.returncode == 0, "the dashboard's reader failed: " + out.stderr[-900:])
        got = json.loads(out.stdout)
        return got["text"].encode("latin-1").decode("utf-8", "replace"), got["by_task"]


def rows_of(text):
    return [l for l in text.split("\n") if l.startswith("- ")]


def same(got, want, what):
    expect(sorted(rows_of(got)) == sorted(want), "%s\nwanted:\n%s\ngot:\n%s" % (what, "\n".join(sorted(want)), "\n".join(sorted(rows_of(got)))))


def a_task_out_of_the_window_keeps_its_rows(r):
    p = Project(r, "out")
    # Two rows of one task on claims-box, one of another task only on claims, a name with an accent and a glob in it.
    box = [row("HACK-001", 1, 2, 3, 4), row("HACK-001", 5, 6, 7, 8, model="claude-y", step="review"), row("DISE\u00d1O-*", 9, 9, 9, 9)]
    p.put("claims-box", {p.file: text_of(p.machine, OLD, box).rstrip("\n")})  # its last line without an end: nothing is joined to it
    p.earlier("claims", [row("HACK-001", 1, 1, 1, 1), row("HACK-002", 20, 0, 0, 1, harness="codex")])
    p.spent("HACK-003", 10, 0, 100, 5)
    p.spent("main", 10, 0, 200, 5)
    want = box + [row("HACK-002", 20, 0, 0, 1, harness="codex"), row("HACK-003", 10, 0, 100, 5), row("main", 10, 0, 200, 5, step="lead")]
    trace = p.base / "git-trace"
    text = p.publish(GIT_TRACE=trace.as_posix())
    same(text, want, "the rows of the tasks that left the window stay, byte for byte")
    fetches = len(re.findall(r"built-in: git fetch ", trace.read_text(encoding="utf-8", errors="replace")))
    expect(fetches <= 2, "one more fetch at most than claims-box's own: %d" % fetches)
    head = text.split("\n")
    expect(re.match(r"# Tokens · machine %s · updated \d{4}-\d\d-\d\dT\d\d:\d\dZ · last 30 days$" % p.machine, head[0]), "the first line keeps its form: " + head[0])
    said = [l for l in head[1:] if "kept from earlier publishes" in l]
    expect(len(said) == 1 and "main" in said[0] and "last 30 days" in said[0] and not said[0].startswith(("- ", "Root: ")), "one line says what is kept: %s" % head[:8])
    expect(len([l for l in head if l.startswith("Root: ")]) == 2, "the two Root lines stay: %s" % head[:8])
    # They stay at the next publish too, which finds them in its own file.
    p.put("claims", {p.file: "nothing\n"})
    p.spent("HACK-004", 1, 1, 1, 1)
    same(p.publish(), want + [row("HACK-004", 1, 1, 1, 1)], "the publish after it keeps them")
    # The work of the shell does not grow with the rows.
    steps = []
    for n in (1, 300):
        p.earlier("claims-box", [row("OLD-%d" % i, 1, 1, 1, 1) for i in range(n)])
        out = p.tokens("--publish", "--quiet", flags=("-x",))
        expect(len(rows_of(p.held())) == n + 3, "%d rows are kept: %d" % (n, len(rows_of(p.held()))))
        steps.append(len([l for l in out.stderr.split("\n") if l.startswith("+")]))
    expect(steps[0] > 20 and steps[1] <= steps[0] + 5, "300 rows take more commands of the shell than one: %s" % steps)
    return "%d fetches, %s traced commands for 1 and 300 rows" % (fetches, steps)


def a_task_half_in_the_window_never_goes_down(r):
    p = Project(r, "half")
    p.earlier("claims-box", [row("HACK-001", 5, 0, 900, 4, sessions=7), row("HACK-002", 1, 1, 1, 90), row("HACK-003", 100, 0, 0, 0),
                             row("HACK-004", 9, 0, 0, 0), row("HACK-005", 2, 2, 2, 2, sessions=3)])
    p.earlier("claims", [row("HACK-004", 0, 0, 0, 800), row("HACK-002", 2, 2, 2, 2)])
    p.spent("HACK-001", 10, 0, 100, 5)   # the published one is the larger, though this one has more input and output
    p.spent("HACK-002", 10, 0, 100, 5)   # this one is the larger, though the published one has more output
    p.spent("HACK-003", 99, 0, 0, 0)
    p.spent("HACK-004", 10, 0, 100, 5)   # the largest is the one on claims
    p.spent("HACK-005", 8, 0, 0, 0)      # equal sums: the new scan's
    same(p.publish(), [row("HACK-001", 5, 0, 900, 4, sessions=7), row("HACK-002", 10, 0, 100, 5), row("HACK-003", 100, 0, 0, 0),
                       row("HACK-004", 0, 0, 0, 800), row("HACK-005", 8, 0, 0, 0)], "per key the larger sum of the four counts")
    return "larger of three"


def main_is_the_new_scan_alone(r):
    p = Project(r, "main")
    p.earlier("claims-box", [row("main", 9000, 0, 0, 0, step="lead"), row("main", 7, 7, 7, 7, model="claude-gone", step="lead"), row("MAIN-1", 1, 0, 0, 0)])
    p.earlier("claims", [row("main", 9, 0, 0, 0, step="review")])
    p.spent("main", 10, 0, 100, 5)
    same(p.publish(), [row("main", 10, 0, 100, 5, step="lead"), row("MAIN-1", 1, 0, 0, 0)], "no row of main is kept")
    return "main"


GOOD = [row("GOOD-1", 1, 2, 3, 4), row("$(touch made-by-a-row)`touch made-by-a-row`", 1, 0, 0, 0), row("GOOD-2", 0, 0, 0, 999999999999999)]
BAD = [
    "- BAD-01 | claude-code | claude-x | lead | 1 | 1 | 1 | 1 | 1",
    row("BAD-02", 1, 1, 1, 1) + " | more",
    row("BAD-03", 1, 1, 1, "12x"), row("BAD-04", 1, -5, 1, 1), row("BAD-05", "1e3", 1, 1, 1), row("BAD-06", 1, 1, "", 1),
    row("BAD-07", 1, 1, 1, "9999999999999999"), row("BAD-08", 1, 1, 1, 1, sessions="x"), row("BAD-09", "0x1", 1, 1, 1),
    row("BAD-10\x1b[31m", 1, 1, 1, 1), row("BAD-11", 1, 1, 1, 1, model="a\tb"), row("BAD-12", 1, 1, 1, 1) + "\r",
    row("BAD-13\x7f", 1, 1, 1, 1), row("BAD-14\x00", 1, 1, 1, 1), row("BAD-15", 1, 1, 1, 1, step="a|b"),
    row(" BAD-16", 1, 1, 1, 1), row("BAD-17", 1, 1, 1, 1, scope=""), row("BAD-18 ", 1, 1, 1, 1),
    row("BAD-19", 1, 1, 1, 1)[2:], "* " + row("BAD-20", 1, 1, 1, 1)[2:], "BAD-21 a line of prose", "Root: BAD-22 #00000000",
    row(" main", 1, 1, 1, 1, model="BAD-23"),
]


def a_line_that_is_no_row_is_not_copied(r):
    p = Project(r, "bad")
    p.earlier("claims-box", BAD[:12] + GOOD[:1] + BAD[12:])
    p.earlier("claims", BAD + GOOD)
    p.spent("HACK-001", 10, 0, 100, 5)
    text = p.publish()
    left = re.findall(r"BAD-\d\d", text)
    expect(not left, "lines that are no row of the known form were copied: %s" % sorted(left))
    same(text, GOOD + [row("HACK-001", 10, 0, 100, 5)], "the well-formed rows are copied as they are")
    made = [str(x) for x in p.base.rglob("made-by-a-row")]
    expect(not made, "a row was run: %s" % made)
    text, by_task = p.dash()
    left = re.findall(r"BAD-\d\d", text)
    expect(not left, "the dashboard's reader copied lines that are no row: %s" % sorted(left))
    # The same through the dashboard alone: the older file is the one with the bad lines.
    p.earlier("claims-box", [row("HACK-001", 1, 1, 1, 1)], stamp=NEW)
    text, by_task = p.dash()
    left = re.findall(r"BAD-\d\d", text)
    expect(not left, "the dashboard's reader copied lines that are no row: %s" % sorted(left))
    same(text, GOOD + [row("HACK-001", 1, 1, 1, 1)], "the dashboard's reader keeps the well-formed rows")
    return "%d lines refused" % len(BAD)


def the_dashboard_reads_both_branches(r):
    p = Project(r, "dash")
    older = [row("HACK-001", 1, 2, 3, 4), row("HACK-002", 0, 0, 0, 500, sessions=2), row("HACK-003", 1, 1, 1, 1),
             row("HACK-005", 1, 1, 1, 1, sessions=900),  # more sessions, fewer tokens: sessions are not in the sum
             row("HACK-006", 0, 0, 0, 50),               # as many tokens as the newer one: the newer stays
             row("main", 9000, 0, 0, 0, step="lead"), row("main", 8, 0, 0, 0, model="claude-gone", step="lead")]
    newer = [row("HACK-002", 300, 0, 0, 0), row("HACK-003", 300, 0, 0, 0), row("HACK-004", 6, 0, 0, 0), row("main", 7, 0, 0, 0, step="lead"),
             row("HACK-005", 300, 0, 0, 0), row("HACK-006", 50, 0, 0, 0)]
    want = [older[0], older[1]] + newer[1:]
    # The newer file by its own stamp, on either branch.
    for first, then in (("claims", "claims-box"), ("claims-box", "claims")):
        p.earlier(first, older, stamp=OLD)
        p.earlier(then, newer, stamp=NEW)
        text, by_task = p.dash()
        same(text, want, "the older file on %s: per key the larger, main from the newer file" % first)
        expect(text.startswith("# Tokens · machine %s · updated %s " % (p.machine, NEW)), "the head is the newer file's: " + text[:90])
        expect(by_task == {"HACK-001": 10, "HACK-002": 500, "HACK-003": 300, "HACK-004": 6, "HACK-005": 300, "HACK-006": 50, "main": 7}, "what the page shows: %s" % by_task)
    # A newer file whose last line has no end is not joined to the first kept row.
    p.put("claims", {p.file: text_of(p.machine, NEW, newer).rstrip("\n")})
    same(p.dash()[0], want, "a last line without its end")
    return "both ways"


def no_earlier_file_publishes_the_scan(r):
    p = Project(r, "none")
    p.spent("HACK-001", 10, 0, 100, 5)
    p.spent("main", 10, 0, 200, 5)
    want = [row("HACK-001", 10, 0, 100, 5), row("main", 10, 0, 200, 5, step="lead")]
    said = "kept from earlier publishes"
    text = p.publish()  # neither branch exists
    same(text, want, "no claims-box and no claims: the scan alone")
    expect(said not in text, "no row is kept, so no line says it: " + text[:400])
    p.put("claims-box", {p.file: b""})
    p.put("claims", {"tasks/HACK-001.md": "ID: HACK-001\n"})
    same(p.publish(), want, "an empty file on claims-box, none on claims: the scan alone")
    # A folder with the name of the file on claims is no file to read.
    p.put("claims-box", {p.file: b""})
    p.put("claims", {p.file + "/x.md": row("HACK-009", 1, 1, 1, 1) + "\n"})
    text = p.publish()
    same(text, want, "a folder on claims: the scan alone")
    expect(said not in text and "last 30 days\n\nRoot: " in text, "no row is kept, so the file is the one of before: " + text[:400])
    # No remote at all: the line of a failed publish is the one of before.
    p.r.g(p.top, "config", "--unset", "remote.origin.url")
    out = p.tokens("--publish")
    expect(out.returncode == 0 and out.stderr.startswith("TOKENS: could not publish: no remote origin\n"), "no remote: " + out.stdout + out.stderr)
    return "the scan alone"


def a_merge_that_fails_loses_no_row(r):
    """The published file is the only copy of the rows that left the window: when a program of the merge fails, nothing replaces it."""
    if os.name == "nt":
        return "skipped: a stand-in program on PATH is a Unix case"
    p = Project(r, "fails")
    p.earlier("claims-box", [row("HACK-001", 1, 2, 3, 4)])
    p.spent("HACK-002", 10, 0, 100, 5)
    before = p.held()
    for name, call in (("awk", '*" part="*'), ("tr", "' \\000\\r \\001\\001 '")):
        bindir = p.base / ("bin-" + name)
        bindir.mkdir()
        (bindir / name).write_text('#!/bin/sh\ncase " $* " in %s) exit 2;; esac\nexec "%s" "$@"\n' % (call, shutil.which(name)), encoding="utf-8")
        (bindir / name).chmod(0o755)
        out = p.tokens("--publish", PATH="%s:%s" % (bindir, r.env["PATH"]))
        expect("could not publish: the rows published before could not be merged" in out.stderr, "%s fails: it says why: %s" % (name, out.stdout + out.stderr))
        expect(p.held() == before, "%s fails: the published file is as it was: %s" % (name, p.held()))
    return "nothing replaced"


def a_file_half_built_is_not_published(r):
    """Every other step that builds the file: without its check the file goes out with no rows, without the scan's or with a broken head."""
    if os.name == "nt":
        return "skipped: a stand-in program on PATH is a Unix case"
    p = Project(r, "half-built")
    p.earlier("claims-box", [row("HACK-001", 1, 2, 3, 4)])
    p.spent("HACK-002", 10, 0, 100, 5)
    tip = lambda: r.g(p.remote, "rev-parse", "refs/heads/claims-box").stdout
    before, held, wrong = tip(), p.held(), []
    steps = (("cat", '*"/kept "*', 1, "the file to publish could not be written"),
             ("sed", '*"s/^/- /"*', 1, "the rows of the scan could not be written"),
             ("cmp", '*"/kept "*', 2, "the head of the file could not be made"),
             ("date", '*"+%Y-%m-%dT%H:%MZ "*', 1, "the head of the file could not be made"),
             ("git", '*" hash-object --stdin "*', 128, "the head of the file could not be made"),
             ("cksum", '*', 1, "the number of this machine could not be made"))
    for name, call, code, why in steps:
        bindir = p.base / ("bin-" + name)
        bindir.mkdir()
        (bindir / name).write_text('#!/bin/sh\ncase " $* " in %s) exit %d;; esac\nexec "%s" "$@"\n' % (call, code, shutil.which(name)), encoding="utf-8")
        (bindir / name).chmod(0o755)
        out = p.tokens("--publish", PATH="%s:%s" % (bindir, r.env["PATH"]))
        if "TOKENS: could not publish: " + why not in out.stderr or "TOKENS: published" in out.stdout:
            wrong.append("%s fails: it does not say why: %s" % (name, (out.stdout + out.stderr).strip()))
        if tip() != before:
            wrong.append("%s fails: the branch changed, rows now: %s" % (name, rows_of(p.held())))
            r.g(p.remote, "update-ref", "refs/heads/claims-box", before.strip())
    expect(not wrong, "\n".join(wrong))
    expect(p.held() == held, "the published file is as it was: " + p.held())
    same(p.publish(), [row("HACK-001", 1, 2, 3, 4), row("HACK-002", 10, 0, 100, 5)], "with the programs back the publish works")
    return "%d steps, nothing replaced" % len(steps)


def a_row_that_ends_in_a_cr_is_not_copied_when_awk_drops_it(r):
    """The gawk of Git for Windows drops a CR before a newline (CI run 52914891927), so the row looked well-formed there."""
    if os.name == "nt":
        return "skipped: a stand-in program on PATH is a Unix case; here the real awk reads BAD-12"
    p = Project(r, "cr")
    p.earlier("claims-box", [row("HACK-001", 1, 2, 3, 4), row("BAD-12", 1, 1, 1, 1) + "\r"])
    p.spent("HACK-002", 10, 0, 100, 5)
    bindir = p.base / "bin-cr"
    bindir.mkdir()
    (bindir / "awk").write_text('#!/bin/sh\ncase " $* " in *" part="*) sed "s/$(printf \'\\015\')\\$//" | "%s" "$@";; *) exec "%s" "$@";; esac\n'
                                % (shutil.which("awk"), shutil.which("awk")), encoding="utf-8")
    (bindir / "awk").chmod(0o755)
    same(p.publish(PATH="%s:%s" % (bindir, r.env["PATH"])), [row("HACK-001", 1, 2, 3, 4), row("HACK-002", 10, 0, 100, 5)], "a row that ends in a CR is no row")
    return "one line refused"


TESTS = [a_task_out_of_the_window_keeps_its_rows, a_task_half_in_the_window_never_goes_down, main_is_the_new_scan_alone,
         a_line_that_is_no_row_is_not_copied, the_dashboard_reads_both_branches, no_earlier_file_publishes_the_scan,
         a_merge_that_fails_loses_no_row, a_file_half_built_is_not_published, a_row_that_ends_in_a_cr_is_not_copied_when_awk_drops_it]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append", choices=[t.__name__ for t in TESTS])
    args = parser.parse_args()
    for key in [k for k in os.environ if k.startswith("GIT_")]:
        del os.environ[key]
    tmp = tempfile.mkdtemp(prefix="uak-tokens-kept-")
    results = []
    try:
        runner = Timed(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        for test in [t for t in TESTS if not args.case or t.__name__ in args.case]:
            started = time.monotonic()
            runner.until = started + LIMIT
            try:
                note = test(runner)
                results.append((test.__name__, True, "%s, %.2fs" % (note, time.monotonic() - started)))
            except Exception as exc:  # noqa: BLE001
                results.append((test.__name__, False, str(exc)[:2500]))
    finally:
        remove_tree(tmp)
    for name, ok, info in results:
        print(("PASS " if ok else "FAIL ") + name + " (" + info + ")")
    passed = sum(1 for _, ok, _ in results if ok)
    print("TOKENS_KEPT_ROWS_RESULT %s passed=%d failed=%d" % ("PASS" if passed == len(results) else "FAIL", passed, len(results) - passed))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
