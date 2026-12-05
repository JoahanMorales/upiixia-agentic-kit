#!/usr/bin/env python3
"""UAK-279: the reviewer and `done` see the Paths an author added to its own task with `uak extend` (UAK-278).

After UAK-278 an extension is in the task's record and Paths, but nothing a reviewer reads said that the plan had not named it.

  status_shows_paths_extended_by_the_author   `uak status --task ID` prints, under Paths:, `Paths extended by the author:
                                             ENTRY (NAME: why); ...` while the task is CLAIMED and after the hand-in
                                             (REVIEW); text an author typed is shown cleaned and bounded: ESC, other control
                                             bytes, a CR, 10 000 characters, a path that looks like a flag, 10 entries (five
                                             shown, the rest counted); the same count of processes with and without them
  the_review_request_names_the_extensions    the message `done` sends to the reviewer holds the same line (cleaned and
                                             bounded the same way); a task never extended sends the message of today
  the_scope_hint_names_extend_when_it_would_pass  `done` refuses a change outside the task's regions: the refusal names
                                             `uak extend ID --add PATH#REGION --why "..."` when extend would take that
                                             entry (the command it names then works, and so does `done`), and the human's
                                             amend when it would not (a region another live task holds); the dry run writes
                                             nothing; a hand-in that goes through with files outside the Paths says what it
                                             said (the task is in REVIEW then, where extend refuses)
  an_unextended_task_prints_as_before         the same fixture on a copy of the kit with the two additions switched off:
                                             `status --task`, the refusal of `done`, its message, the status after it: the
                                             same bytes; the same number of processes started by `status --task`

Real Git, real `uak` (claims review mode) on local bare remotes. Standard library only.
Run: python3 kit/.uak/tests/test_extend_seen.py [--case NAME] [--package DIR]."""
import argparse
import concurrent.futures
import os
import re
import shutil
import stat
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_hack import Failure, Runner, expect, resolve_binary  # noqa: E402
from test_review_merge import judge  # noqa: E402
from test_region_claims import CORE, PR, both, claim, field, rmtree, uak, write  # noqa: E402
from test_amend_after_narrow import commit  # noqa: E402
from test_extend import board, ext, show, WHY  # noqa: E402

_results = {}
_lock = threading.Lock()
LABEL = "Paths extended by the author: "
ALPHA = CORE.replace('return "alpha"', 'return "ready-alpha"')
BETA = CORE.replace('return "beta"', 'return "ready-beta"')
BOTH = ALPHA.replace('return "beta"', 'return "ready-beta"')
RUN = CORE.replace('return "run"', 'return "ready-run"')
# What no terminal may be shown: every C0 control but the line break, DEL, and the C1 controls (CSI is U+009B).
RAW = re.compile("[\x00-\x09\x0b-\x1f\x7f\x80-\x9f]")
SHIMMED = ("git", "awk", "sed", "grep", "tr", "cut", "sort", "uniq", "head", "tail", "date", "mktemp", "cat", "wc", "python3",
           "python", "basename", "dirname", "mv", "cp", "rm", "mkdir", "sleep", "find", "xargs", "diff", "ls", "touch", "tee", "comm")


def shim(r, name):
    """A PATH in front of the real one whose tools each log one line before they run: (env, log file)."""
    d = r.scratch / ("proc-shim-" + name)
    log = r.scratch / ("proc-shim-%s.log" % name)
    d.mkdir()
    sep = ";" if os.name == "nt" else ":"
    for n in SHIMMED:
        real = shutil.which(n, path=r.env.get("PATH"))
        if not real:
            continue
        p = d / n
        p.write_text('#!/bin/sh\necho %s >> "%s"\nexec "%s" "$@"\n' % (n, log.as_posix(), Path(real).as_posix()), encoding="utf-8", newline="\n")
        p.chmod(p.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return {"PATH": d.as_posix() + sep + r.env.get("PATH", "")}, log


def counted(r, f, index, env_log, *args, now):
    """`uak ARGS` with the shim: (the text, how many processes the tools of SHIMMED started)."""
    env, log = env_log
    log.write_text("", encoding="utf-8")
    out = uak(r, f, index, *args, now=now, env=env)
    return both(out).replace("\r\n", "\n"), len(log.read_text(encoding="utf-8").splitlines())


def plain(r, f, index, *args, now, allowed=(0,)):
    out = uak(r, f, index, *args, now=now)
    expect(allowed is None or out.returncode in allowed, "uak %s: rc %d %s" % (" ".join(map(str, args)), out.returncode, both(out)[-1500:]))
    return out


def forge(r, f, task, lines):
    """Append raw `Extended:` lines to a task's record on the claims branch (what a hand-edited record would hold)."""
    d = r.scratch / ("forge-%s-%d" % (f.base.name, time.monotonic_ns()))
    r.g(r.scratch, "clone", "-q", "-b", "claims", f.remote, d)
    p = d / "tasks" / (task + ".md")
    text = p.read_text(encoding="utf-8")
    p.write_text(text + "".join(l + "\n" for l in lines), encoding="utf-8", newline="\n")
    r.g(d, "add", "-A")
    r.g(d, "-c", "user.name=forger", "-c", "user.email=forger@example.test", "commit", "-q", "-m", "forged record")
    r.g(d, "push", "-q", "origin", "claims")


def review_lines(r, f, task):
    log = show(r, f, "inbox/log.md")
    return [l for l in log.splitlines() if " | review | %s | " % task in l]


def ext_line(text):
    got = [l for l in text.splitlines() if l.startswith(LABEL)]
    return got[0] if got else ""


# ---------------------------------------------------------------- scenes

HOSTILE = [
    "Extended: -rf | evil | 1 | " + "x" * 10000,
    "Extended: app/a\x1b[2Jb.py | ag\x1bent | 1 | one\rtwo \x1b]0;pwned\x07 bell \x7f del \u009b csi \u0085 nel",
] + ["Extended: app/f%d.py | agent-2 | 1 | why %d" % (i, i) for i in range(8)]


def scene_seen(r):
    """HACK-001 (agent-1, alpha) is extended twice (beta, then a new helper with an ESC in its why) and hands in; HACK-002
    (agent-2, Gamma.run) is never extended, then its record is forged and it hands in; HACK-003 holds a file, never extended."""
    paths = {"HACK-001": "app/core.py#alpha", "HACK-002": "app/core.py#Gamma.run", "HACK-003": "src/three.txt"}
    f = board(r, "seen", paths, 3, files={"src/three.txt": "three\n"})
    judge(f)
    res = {"f": f}
    for i, t in enumerate(paths):
        c = claim(r, f, i, t, now=1000000 + i)
        expect(c.returncode == 0, "claim %s: %s" % (t, both(c)[-800:]))
    sh = shim(r, "seen")
    res["before"] = counted(r, f, 0, sh, "status", "--task", "HACK-001", now=1000010)
    res["never"] = counted(r, f, 1, sh, "status", "--task", "HACK-002", now=1000010)
    res["ext1"] = ext(r, f, 0, "HACK-001", "app/core.py#beta", why=WHY, now=1000020)
    res["one"] = counted(r, f, 0, sh, "status", "--task", "HACK-001", now=1000021)
    res["ext2"] = ext(r, f, 0, "HACK-001", "app/core.py#new:helper", why="a helper \x1b[31mred\x1b[0m the fix calls", now=1000022)
    res["two"] = counted(r, f, 0, sh, "status", "--task", "HACK-001", now=1000023)
    commit(r, f, 0, {"app/core.py": BOTH}, "Implement HACK-001")
    d = uak(r, f, 0, "done", "HACK-001", "--pr", PR, "--evidence", "Fixture acceptance", now=1000030)
    expect(d.returncode == 0, "done HACK-001: %s" % both(d)[-1500:])
    res["review"] = review_lines(r, f, "HACK-001")
    res["in_review"] = counted(r, f, 0, sh, "status", "--task", "HACK-001", now=1000031)
    # HACK-002 never extended: its status, its message; then a forged record.
    commit(r, f, 1, {"app/core.py": RUN}, "Implement HACK-002")
    forge(r, f, "HACK-002", HOSTILE)
    res["forged"] = counted(r, f, 1, sh, "status", "--task", "HACK-002", now=1000040)
    d = uak(r, f, 1, "done", "HACK-002", "--pr", PR, "--evidence", "Fixture acceptance", now=1000041)
    expect(d.returncode == 0, "done HACK-002: %s" % both(d)[-1500:])
    res["forged_review"] = review_lines(r, f, "HACK-002")
    # HACK-003 never extended hands in: its message holds no extension line.
    commit(r, f, 2, {"src/three.txt": "three, done\n"}, "Implement HACK-003")
    d = uak(r, f, 2, "done", "HACK-003", "--pr", PR, "--evidence", "Fixture acceptance", now=1000050)
    expect(d.returncode == 0, "done HACK-003: %s" % both(d)[-1500:])
    res["three_review"] = review_lines(r, f, "HACK-003")
    return res


def scene_refuse(r):
    """HACK-001 (alpha) changes beta too: free, so extend would take it. HACK-002 (Gamma.run) changes alpha too: HACK-001's.
    HACK-003 (a file) changes app/extra.py too: done goes through into REVIEW with the SCOPE? hint."""
    paths = {"HACK-001": "app/core.py#alpha", "HACK-002": "app/core.py#Gamma.run", "HACK-003": "src/three.txt"}
    f = board(r, "refuse", paths, 3, files={"src/three.txt": "three\n"})
    res = {"f": f}
    for i, t in enumerate(paths):
        c = claim(r, f, i, t, now=1000000 + i)
        expect(c.returncode == 0, "claim %s: %s" % (t, both(c)[-800:]))
    commit(r, f, 0, {"app/core.py": BOTH}, "Implement HACK-001")
    res["tip0"] = r.g(f.remote, "rev-parse", "claims").stdout.strip()
    res["free"] = uak(r, f, 0, "done", "HACK-001", "--pr", PR, "--evidence", "Fixture acceptance", now=1000010)
    res["tip1"] = r.g(f.remote, "rev-parse", "claims").stdout.strip()
    res["rec_free"] = show(r, f, "tasks/HACK-001.md")
    text = both(res["free"])
    m = re.search(r'(uak extend HACK-001 --add \S+ --why "[^"]*")', text)
    res["command"] = m.group(1) if m else None
    commit(r, f, 1, {"app/core.py": ALPHA.replace('return "run"', 'return "ready-run"')}, "Implement HACK-002")
    res["held"] = uak(r, f, 1, "done", "HACK-002", "--pr", PR, "--evidence", "Fixture acceptance", now=1000011)
    commit(r, f, 2, {"src/three.txt": "three, done\n", "app/extra.py": "def extra():\n    return 2\n"}, "Implement HACK-003")
    res["scope"] = uak(r, f, 2, "done", "HACK-003", "--pr", PR, "--evidence", "Fixture acceptance", now=1000012)
    if res["command"]:
        # The sentence is a command an author can run as it stands: with its own reason, and done goes through after it.
        args = res["command"].split()[1:]
        i = args.index("--why")
        res["ran"] = ext(r, f, 0, "HACK-001", args[args.index("--add") + 1], why="the fix calls beta", now=1000020)
        res["after"] = uak(r, f, 0, "done", "HACK-001", "--pr", PR, "--evidence", "Fixture acceptance", now=1000021)
    return res


def neutral_package(r):
    """A copy of the kit whose two additions of UAK-279 do nothing: what the same commands print without them."""
    d = r.scratch / "kit-without-279"
    shutil.copytree(r.package, d, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "tests", "docs"))
    with (d / ".uak/bin/lib/status.sh").open("a", encoding="utf-8", newline="\n") as fh:
        fh.write("\nstatus_extended() { EXT_LINE=; }\nDONE_EXTEND_OFFER=no\n")
    return d


def scene_plain(runner, tag):
    """The same unextended fixture on one kit: statuses, a refusal, a hand-in message, the status after it."""
    f = board(runner, "plain", {"HACK-001": "app/core.py#alpha", "HACK-002": "app/core.py#Gamma.run"}, 2)
    for i, t in enumerate(("HACK-001", "HACK-002")):
        expect(claim(runner, f, i, t, now=1000000 + i).returncode == 0, "claim %s" % t)
    sh = shim(runner, tag)
    res = {"status": counted(runner, f, 0, sh, "status", "--task", "HACK-001", now=1000010)}
    commit(runner, f, 1, {"app/core.py": ALPHA.replace('return "run"', 'return "ready-run"')}, "Implement HACK-002")
    res["refusal"] = both(uak(runner, f, 1, "done", "HACK-002", "--pr", PR, "--evidence", "Fixture acceptance", now=1000011))
    commit(runner, f, 0, {"app/core.py": ALPHA}, "Implement HACK-001")
    res["done"] = both(uak(runner, f, 0, "done", "HACK-001", "--pr", PR, "--evidence", "Fixture acceptance", now=1000012))
    res["log"] = review_lines(runner, f, "HACK-001")
    res["after"] = counted(runner, f, 0, sh, "status", "--task", "HACK-001", now=1000013)
    res["base"] = f.base
    return res


def scene_counts(runner, tag):
    """Processes `status --task` starts for a task extended, and for one whose record holds forged lines, on one kit."""
    f = board(runner, "counts", {"HACK-001": "app/core.py#alpha", "HACK-002": "app/core.py#Gamma.run"}, 2)
    for i, t in enumerate(("HACK-001", "HACK-002")):
        expect(claim(runner, f, i, t, now=1000000 + i).returncode == 0, "claim %s" % t)
    sh = shim(runner, tag)
    res = {"none": counted(runner, f, 0, sh, "status", "--task", "HACK-001", now=1000010)[1]}
    expect(ext(runner, f, 0, "HACK-001", "app/core.py#beta", now=1000020)[0].get("exit") == 0, "extend")
    res["extended"] = counted(runner, f, 0, sh, "status", "--task", "HACK-001", now=1000021)[1]
    res["plain2"] = counted(runner, f, 1, sh, "status", "--task", "HACK-002", now=1000022)[1]
    forge(runner, f, "HACK-002", HOSTILE)
    res["forged"] = counted(runner, f, 1, sh, "status", "--task", "HACK-002", now=1000023)[1]
    return res


def normal(text, base):
    # The kit prints the scene's folder in the form its shell sees (physical path, /tmp/... or /d/... in Git Bash, macOS /private/var),
    # not the one Python holds: so besides the two forms Python knows, any path ENDING in the scene's own folder name (after a
    # separator, whole name) becomes <B>. Only the prefix of such a path is lost; every other byte of every line is compared.
    text = text.replace(str(base), "<B>").replace(base.as_posix(), "<B>")
    text = re.sub(r"[^\s'\"]*[/\\]" + re.escape(base.name) + r"(?![\w.-])", "<B>", text)
    text = re.sub(r"\.[A-Za-z0-9]{6}\.md", ".<R>.md", text)
    return re.sub(r"\b[0-9a-f]{7,40}\b", "<SHA>", text)


def scene(name):
    res = _results.get(name)
    if res is None:
        raise Failure("the %s scene was not built" % name)
    if isinstance(res, Exception):
        raise Failure("the %s scene failed: %s" % (name, str(res)[:3000]))
    return res


# ---------------------------------------------------------------- tests

def status_shows_paths_extended_by_the_author(r):
    res = scene("seen")
    expect(res["ext1"][0].get("exit") == 0 and res["ext2"][0].get("exit") == 0, "the two extensions: %s %s" % (res["ext1"][1][-600:], res["ext2"][1][-600:]))
    before, n0 = res["before"]
    expect(LABEL not in before, "nothing added yet, nothing said: %s" % before[-800:])
    one, n1 = res["one"]
    want1 = LABEL + "app/core.py#beta (agent-1: %s)" % WHY
    expect(want1 in one.splitlines(), "status says the extension, whose it is and why: %s" % one[-1500:])
    lines = one.splitlines()
    expect(lines[lines.index(want1) - 1].startswith("Paths: app/core.py#alpha, app/core.py#beta"),
           "the line stands right under Paths:, which lists the entry the plan did not name: %s" % one[-1500:])
    two, n2 = res["two"]
    want2 = want1 + "; app/core.py#new:helper (agent-1: a helper ?[31mred?[0m the fix calls)"
    expect(want2 in two.splitlines(), "both, in the order they were added, the ESC of the why shown as ?: %r" % ext_line(two))
    rev, nr = res["in_review"]
    expect("HACK-001 | REVIEW | agent-1" in rev and want2 in rev.splitlines(), "after the hand-in the line is still there: %s" % rev[-1500:])
    expect(not RAW.search(two) and not RAW.search(rev), "no control byte in what status prints")
    # An author never extended: the same text as before, no line.
    expect(LABEL not in res["never"][0], "a task never extended says nothing: %s" % res["never"][0][-800:])
    # Text an author typed (a forged record here, 10 entries, 10 000 characters, ESC, CR, DEL, CSI, a flag) is cleaned and bounded.
    forged, nf = res["forged"]
    expect(not RAW.search(forged), "no control byte reaches the terminal: %r" % RAW.findall(forged))
    line = ext_line(forged)
    expect(line.startswith(LABEL + "-rf (evil: xxx"), "a path that looks like a flag is text inside the line: %r" % line[:200])
    expect("x" * 400 not in forged and len(line) < 1500, "10 000 characters are cut: the line is %d characters" % len(line))
    expect("app/a?[2Jb.py (ag?ent: one?two ?]0;pwned? bell ? del ? csi ? nel)" in line, "controls shown as ?: %r" % line)
    expect(line.count("; ") == 5 and line.endswith("; and 5 more"), "five entries shown, the rest counted: %r" % line[-200:])
    expect(len([l for l in forged.splitlines() if l.startswith(LABEL)]) == 1, "one line")
    # No process more than without the line: the same kit with the line switched off starts as many (the extension itself
    # makes the backlog read the amended section: UAK-278's, the same on both).
    a, b = scene("counts_mine"), scene("counts_main")
    expect(a == b, "processes of status --task, with the line and without it: %s and %s" % (a, b))
    expect(a["none"] == n0 and a["extended"] >= a["none"], "the fixtures agree: %s %s" % (a, n0))
    return "line under Paths:, REVIEW too, hostile text cleaned and bounded, processes %s as without it" % a


def the_review_request_names_the_extensions(r):
    res = scene("seen")
    two = ext_line(res["two"][0])
    expect(two, "the status line exists")
    (msg,) = res["review"]
    expect(msg.count(two) == 1, "the message to the reviewer holds the line status prints, once: %s" % msg[-1500:])
    expect("ready for review" in msg and "(SHA " in msg and msg.endswith("/uak-review HACK-001; if you can't, reply and any free agent takes it (uak next shows it)."),
           "the rest of the message is the message of today: %s" % msg[-1500:])
    (bad,) = res["forged_review"]
    expect(not RAW.search(bad), "no control byte in the message: %r" % RAW.findall(bad))
    expect(LABEL + "-rf (evil: xxx" in bad and bad.count("; ") >= 5 and "and 5 more" in bad and "x" * 400 not in bad and len(bad) < 2500,
           "cleaned and bounded in the message too: %d characters: %s" % (len(bad), bad[-600:]))
    (none,) = res["three_review"]
    expect("extended" not in none and none.endswith("/uak-review HACK-003; if you can't, reply and any free agent takes it (uak next shows it)."),
           "a task never extended sends the message of today: %s" % none[-800:])
    return "the line in the message, hostile text cleaned, an unextended message as before"


def the_scope_hint_names_extend_when_it_would_pass(r):
    res = scene("refuse")
    free = res["free"]
    text = both(free)
    expect(free.returncode == 3 and "CONFLICT: HACK-001 changes lines outside its regions" in text, "done refuses the change in beta: rc %d %s" % (free.returncode, text[-1500:]))
    expect(res["command"] == 'uak extend HACK-001 --add app/core.py#beta --why "..."', "the refusal names extend first, with the entry: %s" % text[-1500:])
    expect(text.index("uak extend HACK-001") < text.index("amends"), "extend comes before the human's amend: %s" % text[-1200:])
    expect(res["tip1"] == res["tip0"], "the dry run of extend wrote nothing to claims")
    expect(field(res["rec_free"], "State") == "CLAIMED" and "Extended:" not in res["rec_free"], "the task is as it was: %s" % res["rec_free"])
    expect(res["ran"][0].get("exit") == 0 and "Paths: app/core.py#alpha, app/core.py#beta" in res["ran"][1], "the command works: %s" % res["ran"][1][-800:])
    expect(res["after"].returncode == 0, "and done goes through after it: %s" % both(res["after"])[-1200:])
    held = res["held"]
    text = both(held)
    expect(held.returncode == 3 and "CONFLICT: HACK-002 changes lines outside its regions" in text, "the other task is refused: %s" % text[-1500:])
    expect("uak extend" not in text and "a human amends its Paths (a new function or block is PATH#new:NAME; the whole file is PATH)." in text,
           "a region another live task holds is the human's amend, as today: %s" % text[-1200:])
    scope = res["scope"]
    text = both(scope)
    expect(scope.returncode == 0 and "SCOPE? Files outside the Paths of HACK-003:app/extra.py" in text and
           "or a human amends the Paths (uak plan FILE --amend)." in text and "uak extend" not in text,
           "a hand-in that goes through (REVIEW) says what it said, extend refuses there: %s" % text[-1500:])
    return "extend named when it would pass and works; amend when another task holds the region; REVIEW as before"


def an_unextended_task_prints_as_before(r):
    mine, theirs = scene("plain_mine"), scene("plain_main")
    for key in ("refusal", "done"):
        a, b = normal(mine[key], mine["base"]), normal(theirs[key], theirs["base"])
        expect(a == b, "%s: the same bytes with and without the additions:\n--- with\n%s\n--- without\n%s" % (key, a[-1500:], b[-1500:]))
        expect("uak extend" not in a and LABEL not in a, "%s names no extension: %s" % (key, a[-800:]))
    for key in ("status", "after"):
        a, b = normal(mine[key][0], mine["base"]), normal(theirs[key][0], theirs["base"])
        expect(a == b, "status (%s): the same bytes with and without the additions:\n--- with\n%s\n--- without\n%s" % (key, a[-1500:], b[-1500:]))
        expect(mine[key][1] == theirs[key][1], "status (%s): %d processes with the additions, %d without" % (key, mine[key][1], theirs[key][1]))
    expect(normal("\n".join(mine["log"]), mine["base"]) == normal("\n".join(theirs["log"]), theirs["base"]), "the review message is the same: %s | %s" % (mine["log"], theirs["log"]))
    return "status, refusal, done, message and status after it: the same bytes; %d and %d processes" % (mine["status"][1], mine["after"][1])


TESTS = [status_shows_paths_extended_by_the_author, the_review_request_names_the_extensions,
         the_scope_hint_names_extend_when_it_would_pass, an_unextended_task_prints_as_before]
NEEDS = {"status_shows_paths_extended_by_the_author": ["seen", "counts_mine", "counts_main"], "the_review_request_names_the_extensions": ["seen"],
         "the_scope_hint_names_extend_when_it_would_pass": ["refuse"], "an_unextended_task_prints_as_before": ["plain_mine", "plain_main"]}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--case")
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--jobs", type=int, default=3)
    args = parser.parse_args()
    tests = [t for t in TESTS if not args.case or t.__name__ == args.case]
    scenes = sorted({s for t in tests for s in NEEDS[t.__name__]})
    tmp = tempfile.mkdtemp(prefix="uak-extend-seen-")
    try:
        bash, git = resolve_binary("bash"), resolve_binary("git")
        r = Runner(args.package.resolve(), Path(tmp), bash, git)
        other = None
        if "plain_main" in scenes or "counts_main" in scenes:
            other = Runner(neutral_package(r), Path(tmp) / "without", bash, git)
        builders = {"seen": lambda: scene_seen(r), "refuse": lambda: scene_refuse(r),
                    "plain_mine": lambda: scene_plain(r, "mine"), "plain_main": lambda: scene_plain(other, "main"),
                    "counts_mine": lambda: scene_counts(r, "cmine"), "counts_main": lambda: scene_counts(other, "cmain")}

        def build(name):
            started = time.monotonic()
            try:
                _results[name] = builders[name]()
            except Exception as exc:  # noqa: BLE001
                _results[name] = exc
            return name, time.monotonic() - started

        def one_test(test):
            started = time.monotonic()
            try:
                return test.__name__, True, "%s, %.1fs" % (test(r), time.monotonic() - started)
            except Exception as exc:  # noqa: BLE001
                return test.__name__, False, str(exc)[:3000]

        with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as pool:
            for name, secs in pool.map(build, scenes):
                print("scene %s %.1fs" % (name, secs), flush=True)
            results = list(pool.map(one_test, tests))
    finally:
        rmtree(tmp)
    for name, ok, info in results:
        print(("PASS " if ok else "FAIL ") + name + " (" + info + ")")
    passed = sum(1 for _, ok, _ in results if ok)
    print("EXTEND_SEEN_RESULT %s passed=%d failed=%d" % ("PASS" if passed == len(results) else "FAIL", passed, len(results) - passed))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
