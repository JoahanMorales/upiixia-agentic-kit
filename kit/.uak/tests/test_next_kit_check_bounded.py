#!/usr/bin/env python3
"""UAK-314: the first `uak next` of the day never waits on a silent server, and a bad cache cannot break it.

  a_silent_server_does_not_slow_next      with a stand-in `git` whose ls-remote accepts and never answers (it sleeps 60 s),
                                          `next` takes at most BOUND seconds more than the same `next` with the check off
                                          (UAK_KIT_PIN), prints its whole output, and the ask with everything it started
                                          (the stand-in and its child, by their own pid file) is gone after the 20 s bound
  ten_nexts_start_one_ask                 ten `next` started together from ten worktrees of one clone start one ask
  a_corrupt_cache_is_ignored_quietly      a cache that is not exactly what the kit writes (empty, CRLF, ESC and C1 bytes, a
                                          10 000-character line, a future or negative time, a bad version, a bad folder, a
                                          symlink to another file) is no cache: nothing of it is printed, no error, the rest
                                          of `next` is whole, it is asked again and rewritten; `--json next` stays valid
  arithmetic_in_the_cache_is_never_run    values with $(…), backticks, a[$(…)], x=1, 1+1 in the cache, in the kit's VERSION
                                          and in a tag name the server sends are never evaluated (a marker file never
                                          appears) and never printed
  an_unwritable_cache_says_so_once        a folder (or a read-only file) at the cache's path: one line a day naming it and
                                          saying the check is off, no shell error, no ask; asked again once it can be written
  verify_none_names_no_tool               `none`, `manual`, `n/a` and `-` as the whole Verify name no tool
  the_pasted_update_line_runs_on_the_main_checkout  the update command, pasted as printed from a task worktree, runs
                                          install.sh on the main checkout (both forms: a kit folder, and a fresh clone)

No network: the kit's GitHub is a local bare repo or a stand-in git. Standard library only.
Run: python3 kit/.uak/tests/test_next_kit_check_bounded.py [--case NAME] [--package DIR]."""
import argparse
import concurrent.futures
import json
import os
import stat
import tempfile
import time
from pathlib import Path

from test_hack import Runner, expect, resolve_binary
from test_next_machine_notes import PRE, DAY, NOW, Box, kit_version, lacking, script, set_tasks

# What `next` may wait for an ask it started itself (machine_notes kit in lib/status.sh): at most 2 s, about 1 s where
# `sleep 0.1` is cheap. SLACK is for a loaded CI machine: both runs are timed on the same machine, one after the other.
BOUND = 2.0
SLACK = 2.0
WINDOWS = os.name == "nt"
SHELL_ERRORS = ("bash:", "syntax error", "command not found", "Is a directory", "Permission denied", "value too great",
                "integer expression", "unbound variable", "No such file")


def cache_of(box, index=0):
    return box.f.clones[index] / ".git" / "uak-kit-latest"


def claim_of(box, index=0):
    return box.f.clones[index] / ".git" / "uak-kit-latest.ask"


def standin(box, mode, tags=()):
    """Replace the box's git by a stand-in: every call is logged; ls-remote either sleeps 60 s (a server that accepted
    and never answers; its pid and its child's go to a pid file) or prints TAGS as ls-remote lines."""
    pids = box.r.scratch / (box.f.base.name + "-pids")
    pids.write_text("", encoding="utf-8")
    lines = "".join("printf '%%s\\trefs/tags/%%s\\n' 0123456789012345678901234567890123456789 %s\n" % sh_quote(t) for t in tags)
    if mode == "silent":
        body = 'sleep 60 &\nprintf "%s %s\\n" "$$" "$!" >> "' + pids.as_posix() + '"\nwait\nexit 0\n'
    else:
        body = lines + "exit 0\n"
    text = ('#!/bin/sh\nprintf "%%s\\n" "$*" >> "%s"\ncase " $* " in *" ls-remote --tags "*)\n%s;;\nesac\nexec "%s" "$@"\n'
            % (box.log.as_posix(), body, Path(box.r.git).as_posix()))
    shim = box.bin / "git"
    shim.write_text(text, encoding="utf-8", newline="\n")
    shim.chmod(shim.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return pids


def asks(box):
    """The asks for the kit's tags this box's git saw (uak's own ls-remote of the claims branch is not one)."""
    return len([l for l in box.log.read_text(encoding="utf-8").splitlines() if " ls-remote --tags " in " " + l + " "])


def sh_quote(s):
    return "'" + s.replace("'", "'\\''") + "'"


def alive(r, pid):
    """A pid of the stand-in, asked of bash (on Windows these are Git Bash pids, which Python cannot see)."""
    return r.run([r.bash, "-c", 'kill -0 "$1" 2>/dev/null', "x", str(pid)], allowed=None).returncode == 0


def pids_in(path):
    out = []
    for line in path.read_text(encoding="utf-8").split():
        if line.isdigit():
            out.append(int(line))
    return out


def all_gone(r, pidfile, deadline):
    """Waits until every pid in the file is gone or DEADLINE (monotonic) passes; the pids still alive."""
    while True:
        left = [p for p in pids_in(pidfile) if alive(r, p)]
        if not left or time.monotonic() > deadline:
            return left
        time.sleep(1)


def quiet(out, what):
    for e in SHELL_ERRORS:
        expect(e not in out.stderr and e not in out.stdout, "%s: a shell error (%r): %s\n%s" % (what, e, out.stdout, out.stderr))
    expect(out.returncode == 0, "%s: exit %d" % (what, out.returncode))
    expect(out.stdout.splitlines() and out.stdout.splitlines()[0].startswith("HACK-001 | AVAILABLE"),
           "%s: the offer is still the first line: %s" % (what, out.stdout))


def body(out):
    """The lines of next that are not the kit note (which may come and go): what must be printed whole."""
    return [l for l in out.stdout.splitlines() if not l.startswith("Kit:")]


def settle(box, timeout=60):
    """Waits for an ask of this box to end (the claim is gone): a slow machine may still be asking after next returned."""
    end = time.monotonic() + timeout
    while claim_of(box).exists() and time.monotonic() < end:
        time.sleep(0.2)
    expect(not claim_of(box).exists(), "the ask ended within %d s" % timeout)


def baseline(box):
    """next with the check off, after a first next (the first of a clone says some things once, such as PREFLIGHT)."""
    box.next(env={"UAK_KIT_PIN": "1"})
    return box.next(env={"UAK_KIT_PIN": "1"})


def timed(box, **kw):
    t0 = time.monotonic()
    out = box.next(**kw)
    return out, time.monotonic() - t0


def a_silent_server_does_not_slow_next(r):
    b = Box(r, "silent", [("HACK-001", "P1", "true")])
    b.env["UAK_KIT_URL"] = "https://example.invalid/kit.git"  # never reached: the stand-in answers ls-remote
    pids = standin(b, "silent")
    plain = baseline(b)
    first = None
    diffs = []
    for attempt in range(3):  # a loaded machine: the best of three pairs, each a new day (a new ask)
        now = NOW + attempt * (DAY + 1)
        base = timed(b, now=now, env={"UAK_KIT_PIN": "1"})[1]
        if first is None:
            first = time.monotonic()
        out, took = timed(b, now=now)
        quiet(out, "silent server")
        expect(body(out) == body(plain), "next printed whole:\n%s\n---\n%s" % (out.stdout, plain.stdout))
        expect("Kit:" not in out.stdout and "up to date" not in out.stdout, "no note while the answer is unknown: " + out.stdout)
        diffs.append(took - base)
        if took - base < BOUND + SLACK:
            break
    expect(min(diffs) < BOUND + SLACK, "next waited %.1f s more than with the check off (bound %.1f s + %.1f s slack)"
           % (min(diffs), BOUND, SLACK))
    expect(asks(b) >= 1, "the ask was started")
    calls = asks(b)
    # while that ask is still out: the next one of the day does not ask and does not wait
    out, took = timed(b, now=now + 30)
    quiet(out, "second next")
    expect(asks(b) == calls, "one ask at a time: %d then %d" % (calls, asks(b)))
    expect(took - base < SLACK + 1, "the second next does not wait: %.1f s more" % (took - base))
    obj = json.loads(b.next("--json", now=now + 31).stdout)
    expect("kit_update" not in obj, "unknown is not a kit_update: %s" % obj)
    # the bound: every stand-in and its child are gone 20 s after their ask started (not after their 60 s sleep)
    left = all_gone(r, pids, first + 50)
    expect(pids_in(pids), "the stand-in wrote its pids")
    expect(not left, "processes left after the 20 s bound: %s" % left)
    settle(b, 10)  # the claim goes with the ask, right after what it stopped
    return "ok (%.2f s more than the check off, bound %.1f s)" % (min(diffs), BOUND)


def ten_nexts_start_one_ask(r):
    f = r.fixture("ten", paths={"HACK-001": "src/x"}, count=10, shared_repo=True)
    set_tasks(r, f, [("HACK-001", "P1", "true")])
    b = Box.__new__(Box)  # a Box around this fixture: ten worktrees of one clone (one common git directory)
    b.r, b.f = r, f
    b.bin = r.scratch / "ten-bin"
    b.bin.mkdir(parents=True, exist_ok=True)
    b.log = r.scratch / "ten-lsremote.log"
    b.log.write_text("", encoding="utf-8")
    b.env = {"UAK_KIT_URL": "https://example.invalid/kit.git"}
    pids = standin(b, "silent")

    def one(i, now):
        e = {"UAK_AGENT": "agent-%d" % (i + 1), "UAK_NOW": str(now), "UAK_REMOTE": "origin", "UAK_HUMAN": "", **b.env}
        return r.run([r.bash, "-c", PRE + 'exec bash .uak/bin/uak "$@"', "x", b.bin.as_posix(), "--", "next"],
                     cwd=f.worktrees[i], env=e, allowed=None)
    t0 = time.monotonic()
    for wave, now in enumerate((NOW, NOW + 60)):
        with concurrent.futures.ThreadPoolExecutor(max_workers=10) as pool:
            outs = list(pool.map(lambda i: one(i, now), range(10)))
        for o in outs:
            expect(o.returncode == 0 and not any(e in o.stderr for e in SHELL_ERRORS), "a next failed: %s\n%s" % (o.stdout, o.stderr))
        expect(asks(b) == 1, "wave %d: %d asks for ten nexts, not one: %s" % (wave + 1, asks(b), [l for l in b.log.read_text(encoding="utf-8").splitlines() if "ls-remote" in l]))
    left = all_gone(r, pids, t0 + 60)
    expect(not left, "processes left after the bound: %s" % left)
    return "ok (one ask)"


BAD = [
    ("empty", b""),
    ("blank line", b"\n"),
    ("CRLF", b"1000060 88.0.0\r\n"),
    ("ESC", b"1000060 88.0.0\x1b[31m\n"),
    ("C1 byte", b"1000060 88.0.0\x9b31m\n"),
    ("C1 in UTF-8", b"1000060 88.0.0\xc2\x9b31m\n"),
    ("10 000 characters", b"1" * 10000 + b" 88.0.0\n"),
    ("long version", b"1000060 " + b"8" * 9990 + b".0.0\n"),
    ("future time", b"9999999999 88.0.0\n"),
    ("negative time", b"-5 88.0.0\n"),
    ("leading zero", b"01000060 88.0.0\n"),
    ("two spaces", b"1000060  88.0.0\n"),
    ("two parts", b"1000060 88.0\n"),
    ("four parts", b"1000060 88.0.0.1\n"),
    ("seven digits", b"1000060 1234567.0.0\n"),
    ("letters", b"1000060 88.0.0rc1\n"),
    ("a v", b"1000060 v88.0.0\n"),
    ("time only", b"1000060\n"),
    ("relative folder", b"1000060 88.0.0\nkit/here\n"),
    ("ESC in the folder", b"1000060 88.0.0\n/tmp/\x1b[31mkit\n"),
    ("C1 in the folder", b"1000060 88.0.0\n/tmp/\xc2\x9bkit\n"),
]


def plant(path, data):
    if path.is_symlink() or path.is_file():
        path.unlink()
    path.write_bytes(data)


def valid_cache(box, now):
    text = cache_of(box).read_bytes().decode("latin-1")
    return text.startswith("%d " % now) and text.split("\n")[0] in ("%d " % now, "%d 0.0.1" % now)


def a_corrupt_cache_is_ignored_quietly(r):
    b = Box(r, "corrupt", [("HACK-001", "P1", "true")], tags=("0.0.1",))
    plain = baseline(b)
    now = NOW + 100
    for name, data in BAD:  # each end to end: next, then the cache it rewrote
        settle(b)
        plant(cache_of(b), data)
        before = asks(b)
        out = b.next(now=now)
        quiet(out, name)
        expect(body(out) == body(plain), "%s: next printed whole:\n%s\n---\n%s" % (name, out.stdout, plain.stdout))
        both = out.stdout + out.stderr
        for raw in ("\x1b", "\x9b", "\r", "88.0", "8888", "kit/here", "�"):
            expect(raw not in both or raw in plain.stdout, "%s: printed %r: %r" % (name, raw, both))
        settle(b)
        expect(asks(b) == before + 1, "%s: a bad cache is asked again (%d calls, was %d)" % (name, asks(b), before))
        expect(valid_cache(b, now), "%s: rewritten: %r" % (name, cache_of(b).read_bytes()[:80]))
        if BAD.index((name, data)) % 4 == 0:
            plant(cache_of(b), data)
            obj = json.loads(b.next("--json", now=now + 1).stdout)  # --json with the odd value in place
            expect("kit_update" not in obj and obj["ok"] is True, "%s: json with the odd cache: %s" % (name, obj))
        now += 10
    # a symlink in its place: read as absent, replaced by a file of its own; the file it pointed to is untouched
    other = r.scratch / "corrupt-other"
    other.write_bytes(b"1000060 88.0.0\x1b[31m\n")
    settle(b)
    cache_of(b).unlink()
    try:
        os.symlink(str(other), str(cache_of(b)))
        made = True
    except OSError:
        made = False  # Windows without the symlink privilege
    if made:
        out = b.next(now=now)
        quiet(out, "symlink")
        expect("88.0" not in out.stdout and "\x1b" not in out.stdout, "symlink: printed: " + out.stdout)
        settle(b)
        expect(not cache_of(b).is_symlink() and valid_cache(b, now), "symlink replaced by a cache of its own")
        expect(other.read_bytes() == b"1000060 88.0.0\x1b[31m\n", "the file it pointed to is untouched")
    # a good cache with a newer version is still believed (the strict check is not a blanket refusal)
    settle(b)
    plant(cache_of(b), b"%d 77.1.2\n" % (now + 1))
    out = b.next(now=now + 2)
    expect(sum(1 for l in out.stdout.splitlines() if l.startswith("Kit:") and "77.1.2 is out" in l) == 1,
           "a valid cache is read: " + out.stdout)
    return "ok (%d values%s)" % (len(BAD), ", symlink" if made else ", no symlink here")


EVIL = ["$(touch {m})", "`touch {m}`", "a[$(touch {m})]", "1.2.a[$(touch {m})]", "a[$(touch {m})].1.1", "1.a[$(touch {m})].1",
        "x=1", "1+1", "$((1+1)).0.0", "1.2.3$(touch {m})", "${{x:=$(touch {m})}}"]


def arithmetic_in_the_cache_is_never_run(r):
    b = Box(r, "arith", [("HACK-001", "P1", "true")], tags=("0.0.1",))
    marker = r.scratch / "arith-marker"
    m = marker.as_posix()
    now = NOW + 100

    plain = baseline(b)

    def check(out, what):
        quiet(out, what)
        expect(not marker.exists(), "%s: the cache value was evaluated (the marker exists)" % what)
        for raw in ("touch", "$(", "`", "a[", "x=1", "1+1"):
            expect(raw not in out.stdout + out.stderr or raw in plain.stdout, "%s: printed %r: %s %s" % (what, raw, out.stdout, out.stderr))
    # every value in every place, read by the cache reader itself (machine_notes cache, sourced: one process for all)
    values = [v.format(m=m) for v in EVIL]
    places = [lambda v: "%d %s\n" % (now, v), lambda v: "%s 1.2.3\n" % v, lambda v: "%s %s\n" % (v, v),
              lambda v: "%d 1.2.3\n%s\n" % (now, v), lambda v: "%d 1.2.3\n/%s\n" % (now, v)]
    files = []
    for i, v in enumerate(values):
        for j, place in enumerate(places):
            f = r.scratch / ("arith-cache-%d-%d" % (i, j))
            f.write_bytes(place(v).encode("utf-8"))
            files.append(f.as_posix())
    status = (r.package / ".uak/bin/lib/status.sh").as_posix()
    out = r.run([r.bash, "-c", 'set -u; source "$1"; shift; for f in "$@"; do machine_notes cache "$f"; '
                 'printf "[%s|%s|%s]\\n" "$MN_AT" "$MN_TAG" "$MN_HOME"; done', "x", status, *files])
    # (the last place is a whole cache: an absolute folder with no install.sh is only dropped, never run)
    want = ["[%d|1.2.3|]" % now if j == 4 else "[||]" for _ in values for j in range(len(places))]
    expect(out.stdout.split() == want, "read as no cache: %s" % out.stdout)
    expect(not marker.exists() and not out.stderr, "the reader evaluated nothing: %s" % out.stderr)
    out = r.run([r.bash, "-c", 'set -u; source "$1"; shift; for v in "$@"; do machine_notes version "$v"; '
                 'printf "[%s|%s]\\n" "$MN_VER" "$MN_NUM"; done', "x", status, *values])
    expect(out.stdout.split() == ["[|0]"] * len(values) and not marker.exists() and not out.stderr,
           "no version: %s %s" % (out.stdout, out.stderr))
    # and end to end, each value once in turn in each place, through `uak next` (and --json)
    for i, v in enumerate(values):
        data = places[i % len(places)](v)
        settle(b)
        plant(cache_of(b), data.encode("utf-8"))
        check(b.next(now=now), "cache %r" % data)
        if i % 4 == 0:
            obj = json.loads(b.next("--json", now=now).stdout)
            expect(not marker.exists() and "kit_update" not in obj, "json %r: %s" % (data, obj))
        now += 10
    # the kit folder's VERSION (UAK_KIT_HOME) and the kit's own VERSION are read the same way
    home = r.scratch / "arith-home"
    (home / "kit/.uak").mkdir(parents=True)
    for v in EVIL[::3]:
        (home / "kit/.uak/VERSION").write_text(v.format(m=m) + "\n", encoding="utf-8")
        check(b.next(now=now, env={"UAK_KIT_HOME": str(home)}), "kit folder VERSION %r" % v)
    # a tag name from the server: only vN.N.N is ever kept, compared or shown
    standin(b, "tags", tags=["v" + v.format(m=m) for v in EVIL] + ["v1.2.3\x1b[31m", "v0.0.2"])
    settle(b)
    now += DAY + 1
    check(b.next(now=now), "tag names")
    settle(b)
    expect(cache_of(b).read_bytes().split(b"\n")[0] == b"%d 0.0.2" % now, "only the good tag is kept: %r" % cache_of(b).read_bytes())
    return "ok"


def an_unwritable_cache_says_so_once(r):
    b = Box(r, "unwritable", [("HACK-001", "P1", "true")], tags=("99.0.0",))
    plain = baseline(b)
    c = cache_of(b)
    c.mkdir()
    (c / "keep").write_text("x", encoding="utf-8")

    def off_lines(out):
        return [l for l in out.stdout.splitlines() if l.startswith("Kit:") and "check for a newer kit is off" in l]
    out = b.next()
    quiet(out, "a folder there")
    lines = off_lines(out)
    expect(len(lines) == 1, "one line: " + out.stdout)
    expect(c.name in lines[0] and "cannot be written" in lines[0] and "until" in lines[0], "it names the path: " + lines[0])
    expect([l for l in body(out)] == body(plain), "next printed whole: " + out.stdout)
    expect(asks(b) == 0, "no ask while the cache cannot be written: %d" % asks(b))
    for later in (60, 3600, DAY - 1):
        out = b.next(now=NOW + later)
        quiet(out, "the same day")
        expect(not off_lines(out), "said once a day: " + out.stdout)
    expect(asks(b) == 0, "still no ask: %d" % asks(b))
    obj = json.loads(b.next("--json", now=NOW + 61).stdout)
    expect(obj["ok"] is True and "kit_update" not in obj, "json: %s" % obj)
    out = b.next(now=NOW + DAY + 1)
    expect(len(off_lines(out)) == 1, "said again the next day: " + out.stdout)
    # the path can be written again: asked at once, the note is back
    (c / "keep").unlink()
    c.rmdir()
    out = b.next(now=NOW + DAY + 2)
    quiet(out, "writable again")
    expect(asks(b) == 1 and not off_lines(out), "asked again: %d %s" % (asks(b), out.stdout))
    settle(b)
    expect("99.0.0 is out" in b.next(now=NOW + DAY + 3).stdout, "the note is back")
    # a read-only file (where a read-only file exists for this user: not as root, not on Windows)
    if not WINDOWS and hasattr(os, "geteuid") and os.geteuid() != 0:
        c.write_text("%d 99.0.0\n" % NOW, encoding="utf-8")
        c.chmod(0o444)
        try:
            out = b.next(now=NOW + 3 * DAY)
            quiet(out, "read-only file")
            expect(len(off_lines(out)) == 1, "read-only file: one line: " + out.stdout)
            expect("99.0.0 is out" in out.stdout, "what it says is still shown: " + out.stdout)
            out = b.next(now=NOW + 3 * DAY + 60)
            expect(not off_lines(out), "once: " + out.stdout)
            expect(asks(b) == 1, "no ask: %d" % asks(b))
        finally:
            c.chmod(0o644)
        return "ok (folder, read-only file)"
    return "ok (folder; no read-only case here)"


def verify_none_names_no_tool(r):
    for v in ("none", "manual", "n/a", "-", "None", "MANUAL", "N/A", "  none  ", "`none`", "`manual`"):
        expect(lacking(r, v) == "", "%r is not a tool, got %r" % (v, lacking(r, v)))
    gone = "uakzz-missing-tool-one"
    expect(lacking(r, gone) == gone, "a real missing tool is still named")
    expect(lacking(r, "none && %s x" % gone) == "none " + gone, "only the WHOLE Verify is a word, not a part")
    b = Box(r, "none", [("HACK-001", "P1", "none")])
    out = b.next()
    expect("Missing here" not in out.stdout and out.stdout.startswith("HACK-001 | AVAILABLE"), "Verify none: " + out.stdout)
    set_tasks(r, b.f, [("HACK-001", "P1", gone + " go")])
    expect("Missing here: the Verify of HACK-001 names " + gone in b.next().stdout, "a real tool still")
    return "ok"


def update_command(out):
    line = [l for l in out.stdout.splitlines() if l.startswith("Kit:")]
    expect(len(line) == 1, "one Kit line: " + out.stdout)
    cmd = line[0].split("to update: ", 1)[1].split("   (keeps", 1)[0]
    return cmd


def fake_kit(r, folder, version):
    script(folder / "install.sh", '[ "$3" = --update ] || exit 9\nprintf "%s\\n" "$*" > "$4/.uak-install-ran"\n')
    (folder / "kit/.uak").mkdir(parents=True, exist_ok=True)
    (folder / "kit/.uak/VERSION").write_text(version + "\n", encoding="utf-8")


def the_pasted_update_line_runs_on_the_main_checkout(r):
    b = Box(r, "paste", [("HACK-001", "P1", "true")], tags=("0.0.1",))
    main, wt = b.f.clones[0], b.f.worktrees[0]
    home = r.scratch / "paste kit's home"  # a space and a quote: the command quotes it
    fake_kit(r, home, "99.0.0")
    out = b.next(env={"UAK_KIT_HOME": str(home)})
    cmd = update_command(out)
    expect("--update ." not in cmd, "not the worktree: " + cmd)
    r.run([r.bash, "-c", cmd], cwd=wt)
    expect((main / ".uak-install-ran").is_file(), "install.sh ran on the main checkout: " + cmd)
    expect(not (wt / ".uak-install-ran").exists(), "not on the worktree")
    obj = json.loads(b.next("--json", env={"UAK_KIT_HOME": str(home)}).stdout)
    expect(obj["kit_update"] == {"here": kit_version(r), "newest": "99.0.0", "command": cmd}, "json: %s" % obj["kit_update"])
    (main / ".uak-install-ran").unlink()
    # no kit folder known: the fresh-clone form, its second half pasted with a folder put in for <folder>
    fresh = Box(r, "paste2", [("HACK-001", "P1", "true")], tags=("99.0.0",))
    main, wt = fresh.f.clones[0], fresh.f.worktrees[0]
    cmd = update_command(fresh.next(env={"UAK_KIT_HOME": ""}))
    expect(cmd.startswith("git clone --depth 1 ") and ", then bash <folder>/install.sh" in cmd, "the clone form: " + cmd)
    folder = r.scratch / "paste2 folder"
    fake_kit(r, folder, "99.0.0")
    second = cmd.split(", then ", 1)[1].replace("<folder>", "'" + folder.as_posix() + "'")
    r.run([r.bash, "-c", second], cwd=wt)
    expect((main / ".uak-install-ran").is_file() and not (wt / ".uak-install-ran").exists(),
           "the clone form also names the main checkout: " + cmd)
    return "ok"


TESTS = [a_silent_server_does_not_slow_next, ten_nexts_start_one_ask, a_corrupt_cache_is_ignored_quietly,
         arithmetic_in_the_cache_is_never_run, an_unwritable_cache_says_so_once, verify_none_names_no_tool,
         the_pasted_update_line_runs_on_the_main_checkout]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--jobs", type=int, default=3)
    parser.add_argument("--case", action="append", default=[])
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="uak-kit-check-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        tests = [t for t in TESTS if not args.case or t.__name__ in args.case]

        def one(test):
            started = time.monotonic()
            try:
                note = test(runner)
                return test.__name__, True, "%s, %.2fs" % (note, time.monotonic() - started)
            except Exception as exc:  # noqa: BLE001
                return test.__name__, False, str(exc)[:2500]
        with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as pool:
            results = list(pool.map(one, tests))
    for name, ok, info in results:
        print(("PASS " if ok else "FAIL ") + name + " (" + info + ")")
    passed = sum(1 for _, ok, _ in results if ok)
    print("NEXT_KIT_CHECK_RESULT %s passed=%d failed=%d" % ("PASS" if passed == len(results) else "FAIL", passed, len(results) - passed))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
