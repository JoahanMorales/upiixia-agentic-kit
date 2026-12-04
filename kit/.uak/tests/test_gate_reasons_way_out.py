#!/usr/bin/env python3
"""UAK-261: two reasons of the merge gate say the way out, and the gate decides as before.
Why: "merge of an approved task falls to MERGE_HUMAN with 'Task-Base not available' after rewriting the base branch's
history" (an agent, v6.9.0, 2026-12-01), and "merge gate sends every PR to the human because .uak/bin/smoke-project does
not exist and setup never asked for it" (a project on v6.7.0, 2026-11-21): both reasons named nothing to do.
The lost Task-Base shows only when neither the base nor the branch holds it (the base rewritten, the branch moved onto
it): merging the base and handing in again keep the recorded base, so the reason says so, and names the way out that
works there, a human merge on the forge (a merge commit or a squash) and `uak integrate ID`. Each test pastes the
command the reason prints and checks that the work then goes on. The dashboard card keeps the command whole: a backtick
pair marks it, and only it (a line the gate copies from the project's smoke log has its backticks as quotes, the review of
round 2 broke the card with one and with a pair).
Real Git, a local bare remote, the real gate; the smoke case uses the kit's real smoke and a stdlib Python server."""
import argparse
import importlib.util
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

import test_dashboard_layout as layout
import test_dashboard_truth as truth
import test_review_merge as rm
import test_smoke_onboarding as tso
from test_hack import Runner, expect, resolve_binary

MERGE_ENV = {"UAK_REMOTE": "origin", "UAK_HUMAN": ""}
SHOTS = os.environ.get("UAK_SHOTS", "")
# What the gate printed in the cases above, kept for the card case: {name: reason}.
REASONS = {}


def commands_of(reason):
    """The commands a reason marks for pasting: the text between each pair of backticks."""
    return re.findall(r"`([^`]*)`", reason)


def clean_joins(label, reason):
    """The sentences of a reason are joined once: no '..' and no double space (a page drops the "(log: …)" note)."""
    expect(".." not in reason and "  " not in reason, "%s: no '..' and no double space: %r" % (label, reason))


def human_line(out):
    m = re.search(r"^MERGE_HUMAN HACK-001 \| (.*)$", out.stdout, re.M)
    expect(out.returncode == 3 and m, "the merge goes to the human (rc 3, MERGE_HUMAN): rc %d %s" % (
        out.returncode, (out.stdout + out.stderr)[-1500:]))
    return m.group(1)


def merge(f, now, env=None):
    e = dict(MERGE_ENV, UAK_AGENT="agent-1", UAK_NOW=str(now))
    e.update(env or {})
    return f.r.run([f.r.bash, ".uak/bin/uak", "merge", "HACK-001"], cwd=f.worktrees[0], env=e, allowed=None, timeout=480)


def queued(f, reason):
    q = f.show("queue/HACK-001.md")
    expect("State: HUMAN" in q and ("Reason: " + reason) in q, "the human queue holds the reason: " + q)


def hand_in(f, now):
    f.hack(0, "done", "HACK-001", "--pr", "https://example.test/pull/1", "--evidence", "fixture", "--no-red", "fixture",
           now=now)


def rewritten_base(r, name):
    """HACK-001 claimed on main M; main rewritten (M amended, force-pushed); the branch moved onto the new main."""
    f = rm.fixture(r, name, count=1)
    f.claim(0, "HACK-001")
    old = f.main_head
    r.g(f.seed, "commit", "--amend", "-q", "-m", "Fixture gates, rewritten")
    r.g(f.seed, "push", "-q", "-f", "origin", "main")
    wt = f.worktrees[0]
    rm.publish(f, 0, "HACK-001")
    r.g(wt, "fetch", "-q", "origin")
    r.g(wt, "rebase", "-q", "--onto", "origin/main", old)
    r.g(wt, "push", "-q", "-f", "origin", f.branches[0])
    tip = r.g(wt, "rev-parse", "HEAD").stdout.strip()
    hand_in(f, 1000010)
    rm.judge(f)
    rm.approve(f, "HACK-001", tip)
    return f, old


def set_claims_field(f, path, key, value):
    """Rewrite one field of a claims file on the remote (what a record of an older kit, or a hand edit, leaves)."""
    work = f.base / ("claims-edit-%d" % len(list(f.base.glob("claims-edit-*"))))
    f.r.g(f.base, "clone", "-q", "--branch", "claims", f.remote, work)
    p = work / path
    text = p.read_text(encoding="utf-8")
    text, n = re.subn(r"(?m)^%s: .*$" % re.escape(key), "%s: %s" % (key, value) if value else "%s: " % key, text)
    expect(n == 1, "%s has one %s line" % (path, key))
    p.write_text(text, encoding="utf-8")
    f.r.g(work, "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid", "commit", "-qam", "fixture: " + key)
    f.r.g(work, "push", "-q", "origin", "claims")


def forge_merge(f, squash):
    """A human merges the pull request on the forge: a merge commit, or a squash."""
    h = f.base / ("forge-%s" % ("squash" if squash else "merge"))
    f.r.g(f.base, "clone", "-q", f.remote, h)
    f.r.g(h, "fetch", "-q", "origin", f.branches[0])
    who = ["-c", "user.name=Human", "-c", "user.email=human@example.invalid"]
    if squash:
        f.r.g(h, "merge", "--squash", "FETCH_HEAD")
        f.r.g(h, *who, "commit", "-q", "-m", "HACK-001 (#1)")
    else:
        f.r.g(h, *who, "merge", "--no-ff", "--no-edit", "FETCH_HEAD")
    f.r.g(h, "push", "-q", "origin", "main")


def paste_integrate(f, reason, now):
    m = re.search(r"then `(bash \.uak/bin/uak integrate HACK-001)` records it", reason)
    expect(m, "the reason prints the integrate command: " + reason)
    out = f.r.run([f.r.bash, "-c", m.group(1)], cwd=f.worktrees[0],
                  env=dict(MERGE_ENV, UAK_AGENT="agent-1", UAK_NOW=str(now)), allowed=None)
    expect(out.returncode == 0 and "INTEGRATED" in out.stdout, "the pasted command records the forge merge: rc %d %s" % (
        out.returncode, (out.stdout + out.stderr)[-800:]))
    expect("State: INTEGRATED" in f.show("tasks/HACK-001.md"), "the record is INTEGRATED")


def a_lost_task_base_names_the_way_out(r):
    f, old = rewritten_base(r, "lost-base")
    reason = human_line(merge(f, 1000030))
    REASONS["lost"] = reason
    clean_joins("lost base", reason)
    expect(reason.startswith("Task-Base not available: "), "the first words stay: " + reason)
    for part in (old[:7], "rewritten or force-pushed", "neither the history of main nor the branch",
                 "merging main into the branch and handing in again keep that base",
                 "merges the pull request on the forge", "bash .uak/bin/uak integrate HACK-001"):
        expect(part in reason, "the reason says %r: %s" % (part, reason))
    for wrong in ("-s ours", "merge %s" % old[:7], "git rebase", "reset"):
        expect(wrong not in reason, "the reason never suggests putting the old base back (%r): %s" % (wrong, reason))
    queued(f, reason)
    # What the reason says does not help, does not: the base merged in (nothing to take) and a new hand-in, approved.
    wt = f.worktrees[0]
    took = r.g(wt, "merge", "--no-edit", "origin/main")
    r.g(wt, "-c", "user.name=A", "-c", "user.email=a@example.invalid", "commit", "-q", "--allow-empty", "-m", "Hand in again")
    r.g(wt, "push", "-q", "origin", f.branches[0])
    tip = r.g(wt, "rev-parse", "HEAD").stdout.strip()
    hand_in(f, 1000031)
    rm.approve(f, "HACK-001", tip, now=1000032)
    again = human_line(merge(f, 1000033))
    clean_joins("lost base, handed in again", again)
    expect(again.startswith("Task-Base not available: ") and old[:7] in again,
           "the gate answers the same after a base merge (%s) and a new hand-in: %s" % (took.stdout.strip(), again))
    # The way out, done: a merge commit on the forge, then the pasted command.
    forge_merge(f, squash=False)
    paste_integrate(f, again, 1000040)
    # A squash also works: the same state, the pasted command records it.
    g, gold = rewritten_base(r, "lost-base-squash")
    # No Task-Base recorded at all: the reason says that, never an empty SHA, and the decision is the same.
    set_claims_field(g, "tasks/HACK-001.md", "Task-Base", "")
    empty = human_line(merge(g, 1000030))
    REASONS["none"] = empty
    clean_joins("no base recorded", empty)
    expect(empty.startswith("Task-Base not available: ") and "no Task-Base is recorded for HACK-001" in empty and
           "claimed on  " not in empty and "bash .uak/bin/uak integrate HACK-001" in empty, "no recorded base: " + empty)
    # A planted value with escape sequences (a colour, a window title): the reason says what it is, never shows its bytes.
    set_claims_field(g, "tasks/HACK-001.md", "Task-Base", "\x1b[31m" + gold[:12] + "\x1b]0;owned\x07")
    out = merge(g, 1000034)
    planted = human_line(out)
    clean_joins("a planted base", planted)
    expect("the base recorded for HACK-001, a value that is not a commit id, is in neither" in planted,
           "a value that is not a commit id is named so: " + planted)
    q = g.show("queue/HACK-001.md")
    for where, text in (("the terminal", out.stdout + out.stderr), ("the queue file", q)):
        expect("\x1b" not in text and "\x07" not in text, "no escape byte reaches %s: %r" % (where, text[-600:]))
    set_claims_field(g, "tasks/HACK-001.md", "Task-Base", "abc12")
    short = human_line(merge(g, 1000035))
    expect("HACK-001, a value that is not a commit id, is" in short, "fewer than 7 hex characters is no commit id: " + short)
    set_claims_field(g, "tasks/HACK-001.md", "Task-Base", gold)
    forge_merge(g, squash=True)
    paste_integrate(g, empty, 1000041)
    return "named %s, the same after a base merge and a new hand-in; merge commit and squash integrate" % old[:7]


def smoke_fixture(r, name="no-smoke", smoke=None):
    """A sprint project with a stdlib web app and the kit's own smoke (or SMOKE, its text), and no
    .uak/bin/smoke-project on main."""
    f = rm.fixture(r, name, count=1)
    seed = f.seed
    (seed / ".uak/bin/smoke-project").unlink()
    (seed / ".uak/bin/smoke").write_bytes(smoke.encode("utf-8") if smoke else (r.package / ".uak/bin/smoke").read_bytes())
    tso.stdlib_app(seed, broken=False)
    r.g(seed, "add", "-A")
    r.g(seed, "commit", "-q", "-m", "fixture: a web app, the kit's smoke, no product smoke")
    r.g(seed, "push", "-q", "origin", "main")
    r.g(f.clones[0], "fetch", "-q", "origin", "main")
    r.g(f.clones[0], "merge", "-q", "--ff-only", "origin/main")
    r.g(f.worktrees[0], "reset", "-q", "--hard", "origin/main")
    return f


def push_main(f, name, change, paths=(".githooks/pre-commit",)):
    h = f.base / name
    f.r.g(f.base, "clone", "-q", f.remote, h)
    change(h)
    f.r.g(h, "add", "--", *paths)
    f.r.g(h, "-c", "user.name=Human", "-c", "user.email=human@example.invalid", "commit", "-q", "-m", name)
    f.r.g(h, "push", "-q", "origin", "main")
    return h


def a_missing_smoke_project_names_init_smoke(r):
    f = smoke_fixture(r)
    env = {"PATH": tso.py_shim(r) + os.pathsep + r.env.get("PATH", "")}
    suggest = r.run([r.bash, ".uak/bin/lib/smoke-init.sh", "suggest"], cwd=f.clones[0], env=env).stdout.strip()
    expect("init-smoke --command" in suggest and "app.server" in suggest, "uak start's line boots the app: " + suggest)
    f.claim(0, "HACK-001")
    tip = rm.publish(f, 0, "HACK-001")
    hand_in(f, 1000010)
    rm.judge(f)
    rm.approve(f, "HACK-001", tip)
    reason = human_line(merge(f, 1000030, env))
    REASONS["smoke"] = reason
    clean_joins("no product smoke", reason)
    today = "Smoke red or product unverified: PRODUCT_UNVERIFIED: missing .uak/bin/smoke-project; exit 2. main has no "
    expect(reason.startswith(today) and re.search(r"[^ ] \(log: [^)]*\)$", reason),
           "the first words and today's reason stay, the log note last: " + reason)
    expect(commands_of(reason) == [suggest], "the one command marked is uak start's line: %r" % commands_of(reason))
    for part in ("main has no .uak/bin/smoke-project", "`%s`" % suggest,
                 "a human commits .uak/bin/smoke-project and .uak/bin/.smoke-project.provenance to main"):
        expect(part in reason, "the reason says %r: %s" % (part, reason))
    queued(f, reason)
    # Another cause, with main still without the product smoke: today's reason, no init-smoke line.
    hook = f.seed / ".githooks/pre-commit"
    good = hook.read_bytes()
    push_main(f, "broken-hook", lambda h: (h / ".githooks/pre-commit").write_bytes(good + b"\nif then\n"))
    other = human_line(merge(f, 1000031, env))
    expect(other.startswith("Smoke red or product unverified: ") and "init-smoke" not in other and
           "has no .uak/bin/smoke-project" not in other and re.search(r"\(log: [^)]*\)$", other),
           "a smoke red for another cause keeps today's reason: " + other)
    # The way out, done: the printed line pasted in a checkout of main, a human commits the two files; the gate goes on.
    port = str(tso.free_port())

    def init_smoke(h):
        (h / ".githooks/pre-commit").write_bytes(good)
        out = r.run([r.bash, "-c", suggest], cwd=h, env=dict(env, UAK_PORT=port), allowed=None, timeout=180)
        expect(out.returncode == 0 and "SMOKE_ADAPTER_CREATED" in out.stdout,
               "the pasted line creates the product smoke: rc %d %s" % (out.returncode, (out.stdout + out.stderr)[-800:]))
    # Only what the reason names (the boot left app/__pycache__ behind, which nobody commits).
    push_main(f, "human-smoke", init_smoke,
              (".githooks/pre-commit", ".uak/bin/smoke-project", ".uak/bin/.smoke-project.provenance"))
    done = merge(f, 1000040, env)
    expect(done.returncode == 0 and "INTEGRATED" in done.stdout, "the gate then runs the product smoke and merges: rc %d %s" % (
        done.returncode, (done.stdout + done.stderr)[-1500:]))
    return "init-smoke line printed, pasted, merged; another cause keeps today's reason"


# ---------------------------------------------------------------- text the gate copies marks nothing
# The line rm_gate_log picks from the project's smoke log goes into the reason, and it is the project's text: its backticks
# must not mark anything. Review of UAK-261 (round 2): one backtick (bash's own "unexpected token `('") moved the pairs and
# the card cut `--path /api/...` again; a pair around an absolute path kept it whole on the card, where main shortens it.
COPIED_LINES = (
    ("one backtick", "/home/joe/proj/run.sh: line 3: syntax error near unexpected token `(' in /home/joe/proj/run.sh"),
    ("a pair around a path", "error: cannot find `/home/joe/proj/x.js` here"),
    ("an unclosed backtick before a path", "error: cannot find `/home/joe/proj/x.js here"),
    ("a path after a closing backtick", "error: cannot find `x`/home/joe/proj/x.js here"),
    ("ten backticks", "error: ``a`` `/home/joe/b.js` ```/home/joe/c.js`"),
)
ECHO_SMOKE = """#!/usr/bin/env bash
printf '%%s\\n' 'PRODUCT_UNVERIFIED: missing .uak/bin/smoke-project; exit 2.'
cat '%s'
exit 2
"""


def a_copied_backtick_marks_nothing(r):
    """A smoke that prints, as the line the gate picks, each line of COPIED_LINES and then the gate's own command between
    backticks: in the terminal, the queue file, the message to the human, the card as uak dash serves it and the card
    through without_paths, the gate's command is whole and the only one marked, and every path of the log line is
    shortened exactly as main's two functions shorten that line (its backticks read as quotes)."""
    line_file = r.scratch / "uak-261-copied-line.txt"
    line_file.write_text("x\n", encoding="utf-8")
    f = smoke_fixture(r, "copied-ticks", ECHO_SMOKE % line_file.as_posix())
    env = {"PATH": tso.py_shim(r) + os.pathsep + r.env.get("PATH", "")}
    suggest = r.run([r.bash, ".uak/bin/lib/smoke-init.sh", "suggest"], cwd=f.clones[0], env=env).stdout.strip()
    expect("init-smoke --command" in suggest and "--path /" in suggest, "uak start's line has a path to keep: " + suggest)
    f.claim(0, "HACK-001")
    tip = rm.publish(f, 0, "HACK-001")
    hand_in(f, 1000010)
    rm.judge(f)
    rm.approve(f, "HACK-001", tip)
    root = r.package
    setup = load_setup(root)
    lines = COPIED_LINES + (("the gate's command itself", "error: `%s`" % suggest),)
    fails = []

    def check(ok, msg):
        if not ok:
            fails.append(msg)
    with tempfile.TemporaryDirectory(prefix="uak-261-copied-") as t:
        tmp = Path(t)
        for n, (label, line) in enumerate(lines):
            expect(len(line) <= 140 and "|" not in line, "%s: a line the gate copies whole" % label)
            line_file.write_text(line + "\n", encoding="utf-8")
            out = merge(f, 1000030 + n, env)
            reason = human_line(out)
            copied = line.replace("`", "'")
            # The cards: the command whole; the log line shortened as main shortens it (both of main's functions agree on it).
            want = main_without_paths(copied)
            page_main = node_program(tmp, root, "console.log(JSON.stringify(mainNoPath(cfg.t)));", {"t": copied})
            expect(page_main == want, "%s: main's page and server read the line alike: %r vs %r" % (label, page_main, want))
            for form, text in (("dash", reason), ("setup", setup.without_paths(reason))):
                (tmp / str(n) / form).mkdir(parents=True)
                shown = card_under_node(root, tmp / str(n) / form, text)
                check(shown.count(suggest) == 1, "%s (%s card): the gate's command whole, once:\n%r\nin %r" % (
                    label, form, suggest, shown))
                check(want in shown and "/home/joe" not in shown,
                      "%s (%s card): the log line shortened as on main:\n%r\nin %r" % (label, form, want, shown))
                if label == "a pair around a path":
                    got = card_in_browser(root, tmp / str(n) / form, text, "copied-pair-%s" % form)
                    check(got is None or (suggest in got and "/home/joe" not in got), "%s (%s) in Chromium: %r" % (label, form, got))
            # The terminal, the message to the human, the queue file: one pair, the gate's command, byte for byte.
            msg = [x for x in f.show("inbox/log.md").splitlines() if "Merge of HACK-001 in human queue: " in x]
            expect(msg, "%s: a message to the human" % label)
            for where, text in (("the terminal", reason), ("the message to the human", msg[-1])):
                check(text.count("`") == 2 and commands_of(text) == [suggest],
                      "%s (%s): the one pair marks the gate's command %r: %r" % (label, where, suggest, commands_of(text)))
            q = f.show("queue/HACK-001.md")
            check(("Reason: " + reason) in q and q.count("`") == 2, "%s (the queue file): %r" % (label, q[-400:]))
            start = "Smoke red or product unverified: " + copied
            check(reason.startswith(start), "%s: the gate copied the line, its backticks as quotes:\n%r\n%r" % (label, start, reason))
    expect(not fails, "%d checks failed:\n%s" % (len(fails), "\n".join(fails)))
    return "%d lines: the gate's command whole and alone marked, the log shortened as on main" % len(lines)


# ---------------------------------------------------------------- the card of the dashboard
# main's two functions, verbatim (pages/dash/js-03-helpers.js#noPath, kit/.uak/bin/lib/setup.py#without_paths): the oracle.
# A text that is not one pair around a uak command reads as main's without_paths reads it, on the page too (main's page
# kept a path after "(", ",", ";", "-" or a backtick whole; the server shortened it: now both shorten).
MAIN_NOPATH_JS = r"""  function noPath(text) {
    return String(text || "").replace(/\s*\(log: [^)]*\)/g, "").replace(/(^|[\s"'=])(?:[A-Za-z]:[\\/]|\/)[^\s;,()]+/g, function (m, pre) {
      var parts = m.slice(pre.length).replace(/[\\/]+$/, "").split(/[\\/]/); return pre + (parts[parts.length - 1] || "…");
    });
  }"""
MAIN_ABSOLUTE_PATH = re.compile(r"(?<![\w.:/\\])(?:[A-Za-z]:[\\/]|/)[^\s;,()]+")
MAIN_LOG_NOTE = re.compile(r"\s*\(log: [^)]*\)")


def main_without_paths(text):
    text = MAIN_LOG_NOTE.sub("", str(text or ""))
    return MAIN_ABSOLUTE_PATH.sub(lambda m: re.split(r"[\\/]", m.group(0).rstrip("/\\"))[-1] or "…", text).strip()


U = "bash .uak/bin/uak "
# Rows both functions must give exactly: the one pair around a uak command kept whole, everything else as main's server.
EDGE_ROWS = (
    ("run `%sx --path /a/b` now /c/d" % U, "run `%sx --path /a/b` now d" % U),
    ("run `%sx --path /a/b and /c/d" % U, "run `%sx --path b and d" % U),             # one backtick: nothing kept
    ("a /x/y `%sc\n--path /p/q` b /m/n" % U, "a y `%sc\n--path /p/q` b n" % U),      # a pair across a newline
    ("run `%sa --path /x/y` then `%sb -C /z/w` end /k/j" % (U, U),                    # two pairs: nothing kept
     "run `%sa --path y` then `%sb -C w` end j" % (U, U)),
    ("run `bash x --path /a/b` now /c/d", "run `bash x --path b` now d"),             # not a uak command: nothing kept
    ("x `` /a/b", "x `` b"),                                                          # an empty pair
    ("`%sc`/a/b c" % U, "`%sc`b c" % U),                                              # a path right after the pair
    ("`%sx (log: /a)` y /b/c" % U, "`%sx` y c" % U),                                  # the note goes first
    ("Smoke red: x `%sinit-smoke --path /api/q`, then (log: /p/a`b/gate.log)" % U,    # a backtick in the note's path
     "Smoke red: x `%sinit-smoke --path /api/q`, then" % U),
    ("`C:\\x\\y` C:\\p\\q", "`y` q"),
    ("``", "``"),
    ("`", "`"),
    ("a ` /b/c ` d /e/f ` /g/h", "a ` c ` d f ` h"),                                  # three backticks
    ("error: cannot find `/home/joe/proj/x.js` here", "error: cannot find `x.js` here"),
    ("error: ``a`` `/home/joe/b.js` ```/home/joe/c.js`", "error: ``a`` `b.js` ```c.js`"),  # ten backticks
    ("fail (/a/b), x,/c/d; y;/e/f -/g/h", "fail (b), x,d; y;f -h"),                   # after ( , ; - as the server reads
)
AGREE = [a for a, _ in EDGE_ROWS] + [
    'x="/a/b" y', "C:\\Users\\me\\f.txt", "see /a/b/ now", "a\t/x/y", "/root/only", "plain words",
    "Smoke red: x; exit 2. (log: /p/q.log)", "path '/a/b'", "`bash .uak/bin/uak integrate X-1` records it"] + [
    # Each character before a path (ASCII, a tab, letters and digits of other scripts, a combining mark).
    t for c in [chr(n) for n in range(32, 127)] + ["\t", "é", "中", "٣", "²", "\u0301", "ß"]
    for t in ("a" + c + "/x/y z", c + "/x/y", "a " + c + "C:\\x\\y z")]


def own_texts():
    """50 texts with no backtick: ten paths in five places."""
    paths = ("/private/tmp/x y/gate.log", "C:\\Users\\a\\b.txt", "D:/w/x/", "/", "/api/queue", ".uak/bin/uak",
             "../rel/path", "http://h/x/y", "a/b/c", "/x/y,z")
    places = ("{p}", "see {p} now", 'x="{p}"', "fail ({p}) end", "a, {p}; b (log: {p}) tail")
    return [pl.format(p=p) for p in paths for pl in places]


def kit_texts(root):
    """Every reason the gate can write (its RM_REASON lines, with their variables) and every queue Reason of the tests."""
    out = re.findall(r"""RM_REASON=["']([^"'\n]*)""", (root / ".uak/bin/lib/review-merge.sh").read_text(encoding="utf-8"))
    for t in sorted((root / ".uak/tests").glob("test_*.py")):
        out += re.findall(r"Reason: ([^\\\n\"%]+)", t.read_text(encoding="utf-8", errors="replace"))
    return sorted(set(out))


def node_program(tmp, root, body, cfg):
    """Run BODY under node with the tip's noPath, main's as mainNoPath, and CFG; returns what BODY prints as JSON."""
    node = shutil.which("node")
    expect(node, "node runs the page's function (every CI runner has it)")
    dash = (root / ".uak/bin/lib/dash.html").read_text(encoding="utf-8")
    m = re.search(r"\n  function noPath\(text\) \{.*?\n  \}\n", dash, re.S)
    expect(m, "the page has its noPath")
    prog = ("var fs = require('fs'); var cfg = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));\n" + m.group(0) +
            "var mainNoPath = (function () {\n" + MAIN_NOPATH_JS + "\n  return noPath; })();\n" + body)
    (tmp / "nopath.js").write_text(prog, encoding="utf-8")
    (tmp / "nopath.json").write_text(json.dumps(cfg), encoding="utf-8")
    done = subprocess.run([node, str(tmp / "nopath.js"), str(tmp / "nopath.json")], capture_output=True, text=True,
                          encoding="utf-8", timeout=120)
    expect(done.returncode == 0, done.stderr[:1500])
    return json.loads(done.stdout)


def load_setup(root):
    spec = importlib.util.spec_from_file_location("uak261_setup", str(root / ".uak/bin/lib/setup.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def queue_data(reason):
    d = truth.rich_data()
    d["queue"] = [{"task": "T-6", "state": "HUMAN", "reason": reason, "at": d["generated"] - 50}]
    return d


def card_in_browser(root, tmp, reason, name):
    """The card in Chromium (a screenshot into UAK_SHOTS when set); its text, or None without a browser."""
    try:
        with layout.browser(root, tmp, queue_data(reason)) as pg:
            card = pg.locator(".need li", has_text="needs a human").first
            text = card.inner_text()
            if SHOTS:
                Path(SHOTS).mkdir(parents=True, exist_ok=True)
                card.screenshot(path=str(Path(SHOTS) / ("card-%s.png" % name)))
                pg.screenshot(path=str(Path(SHOTS) / ("page-%s.png" % name)))
            return text
    except layout.NoBrowser:
        return None


def card_under_node(root, tmp, reason):
    """The card's sentence as the page's own script draws it under node (the stub of test_dashboard_layout)."""
    res = layout.page_load(root, tmp, [{"tab": "sum"}], base=queue_data(reason))
    expect(res is not None, "node draws the page")
    # The stub's tree keeps elements only (" needs a human" is a text node): the card is the list item whose sentence
    # starts as the reason does, and its copy button names the task.
    head = reason.split(":")[0]
    cards = [t for t in layout.walk(res[0]["tree"]) if t["t"] == "li" and
             [k for k in layout.walk(t) if k["t"] == "p" and (k.get("x") or "").startswith(head)]]
    expect(len(cards) == 1, "one card starts %r: %d" % (head, len(cards)))
    expect("uak status --task T-6" in json.dumps(cards[0]), "the card is T-6's")
    return [k for k in layout.walk(cards[0]) if k["t"] == "p"][0]["x"]


def the_card_shows_the_command_whole(r):
    root = r.package
    setup = load_setup(root)
    browser = []
    with tempfile.TemporaryDirectory(prefix="uak-261-card-") as t:
        tmp = Path(t)
        if not all(k in REASONS for k in ("lost", "none", "smoke")):
            for case in (a_lost_task_base_names_the_way_out, a_missing_smoke_project_names_init_smoke):
                try:
                    case(r)
                except Exception:  # noqa: BLE001  (that case reports its own failure; the reasons it printed are kept)
                    pass
        # The real reasons, as uak dash serves them (written) and as the setup server serves them (without_paths first):
        # the screens first, so a run on an older kit still leaves its "before" pictures.
        served = []
        for key in sorted(REASONS):
            for form, text in (("dash", REASONS[key]), ("setup", setup.without_paths(REASONS[key]))):
                served.append((key, form, text))
                (tmp / key / form).mkdir(parents=True)
                got = card_in_browser(root, tmp / key / form, text, "%s-%s" % (key, form))
                if got is not None:
                    browser.append((key, form, got))
        expect(sorted(REASONS) == ["lost", "none", "smoke"], "the three reasons were printed: %r" % sorted(REASONS))
        want = {"lost": ["bash .uak/bin/uak integrate HACK-001"], "none": ["bash .uak/bin/uak integrate HACK-001"]}
        for key, form, text in served:
            cmds = commands_of(REASONS[key])
            marked = (len(cmds) == 1 and cmds[0].startswith("bash .uak/bin/uak init-smoke --command ")) if key == "smoke" else cmds == want[key]
            expect(marked, "%s: the reason marks its command: %r" % (key, cmds))
            shown = card_under_node(root, tmp / key / form, text)
            for c in cmds:
                expect(c in shown, "%s (%s): the card shows the command byte for byte:\n%r\nin %r" % (key, form, c, shown))
            expect("`" not in shown and "(log:" not in shown and "/private/" not in shown, "%s (%s): %r" % (key, form, shown))
            clean_joins("%s on the card (%s)" % (key, form), shown)
        for key, form, got in browser:
            for c in commands_of(REASONS[key]):
                expect(c in got, "%s (%s) in Chromium: %r not in %r" % (key, form, c, got))
        # The two functions: the rows, the same answer on a table, and main's server's answer wherever a text is not one
        # pair around a uak command.
        texts = sorted(set(own_texts() + kit_texts(root) + AGREE + [line for _, line in COPIED_LINES]))
        expect(len(own_texts()) == 50 and len(kit_texts(root)) >= 20, "texts: %d of the kit" % len(kit_texts(root)))
        plain = [x for x in texts if not (MAIN_LOG_NOTE.sub("", x).count("`") == 2 and
                                          re.search(r"`%s" % re.escape(U), MAIN_LOG_NOTE.sub("", x)))]
        out = node_program(tmp, root, "console.log(JSON.stringify({ rows: cfg.rows.map(noPath), agree: cfg.agree.map(noPath),"
                           " tip: cfg.plain.map(noPath), main: cfg.plain.map(mainNoPath) }));",
                           {"rows": [a for a, _ in EDGE_ROWS], "agree": AGREE, "plain": plain})
        for (text, want_row), js in zip(EDGE_ROWS, out["rows"]):
            expect(js == want_row and setup.without_paths(text) == want_row.strip(),
                   "row %r: page %r, server %r, want %r" % (text, js, setup.without_paths(text), want_row))
        for text, js in zip(AGREE, out["agree"]):
            expect(js.strip() == setup.without_paths(text), "the page and the server agree on %r: %r vs %r" % (text, js, setup.without_paths(text)))
        moved = 0
        for text, tip, before in zip(plain, out["tip"], out["main"]):
            expect(tip.strip() == main_without_paths(text), "the page reads %r as main's server: %r vs %r" % (
                text, tip, main_without_paths(text)))
            expect(setup.without_paths(text) == main_without_paths(text), "the server reads %r as on main" % text)
            moved += before.strip() != tip.strip()
    return "%s; %d rows, %d agree, %d texts as main's server (%d read otherwise by main's page); %s" % (
        ", ".join("%s/%s" % (k, f) for k, f, _ in served), len(EDGE_ROWS), len(AGREE), len(plain), moved,
        ("browser, %d cards" % len(browser)) if browser else "no browser: node only")


TESTS = (a_lost_task_base_names_the_way_out, a_missing_smoke_project_names_init_smoke, a_copied_backtick_marks_nothing,
         the_card_shows_the_command_whole)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    tso.clean_env()
    fails = 0
    with tempfile.TemporaryDirectory(prefix="uak-gate-way-out-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp).resolve(), resolve_binary("bash"), resolve_binary("git"))
        for test in TESTS:
            if args.case and test.__name__ not in args.case:
                continue
            started = time.monotonic()
            try:
                note = test(runner)
                print("PASS %s (%s, %.2fs)" % (test.__name__, note, time.monotonic() - started), flush=True)
            except Exception as exc:  # noqa: BLE001
                fails += 1
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:3000]), flush=True)
    print("GATE_REASONS_WAY_OUT_RESULT %s failed=%d" % ("PASS" if not fails else "FAIL", fails))
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
