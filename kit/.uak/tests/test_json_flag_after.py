#!/usr/bin/env python3
"""UAK-302: `uak next --json` (the flag after the command) answers as `uak --json next` does.

Only next, status and digest (the readers with a strict flag parser and no free text) read a --json after the command; every
other command, every value that is the text `--json` and every second --json keeps the answer it had. The baseline of
"keeps" is the same engine with the one marked block cut out, run on the same fixture. Real Git, local bare remote."""
import argparse
import collections
import concurrent.futures
import json
import os
import re
import shutil
import stat
import sys
import tempfile
import time
from pathlib import Path

from test_hack import Runner, expect, resolve_binary

BEGIN, END = "uak-region:begin json-after-command", "uak-region:end json-after-command"
LOOP = re.compile(r"the same error \d+ times")
SECS = re.compile(r'"seconds": \d+')
OWN = ["metrics", "timeline", "pace", "tokens"]  # the commands that have a --json of their own (registry rows)


def fixture(r, name):
    f = r.fixture(name, paths={"HACK-001": "src/a/", "HACK-002": "src/b/"}, count=2)
    f.claim(0, "HACK-001")
    for cmd in ("next", "status"):
        f.hack(0, cmd)  # the notes that appear once (PREFLIGHT, cache) are shown before anything is compared
    return f


def baseline_engine(r, f, name):
    """The engine of the fixture's worktree with the block cut out: what main answers."""
    dest = r.scratch / name
    src = f.worktrees[0] / ".uak"
    shutil.copytree(src, dest / ".uak", ignore=shutil.ignore_patterns("tests", "__pycache__", "fonts"))
    path = dest / ".uak/bin/uak"
    lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
    keep, inside, cut = [], False, 0
    for line in lines:
        if BEGIN in line:
            inside = True
        if not inside:
            keep.append(line)
        else:
            cut += 1
        if END in line:
            inside = False
    path.write_text("".join(keep), encoding="utf-8", newline="")
    return path, cut


def ask(r, f, engine, *args, env=None):
    e = {"UAK_AGENT": "agent-1", "UAK_NOW": "1000000", "UAK_REMOTE": "origin", "UAK_HUMAN": ""}
    e.update(env or {})
    script = engine if engine is not None else ".uak/bin/uak"
    res = r.run([r.bash, str(script), *args], cwd=f.worktrees[0], env=e, allowed=None)
    # What changes from one run to the next with nothing to do with the flag: a counter of the loop guard, the age in
    # seconds of a state, the one-time PREFLIGHT note of next.
    out = SECS.sub('"seconds": N', LOOP.sub("LOOP", res.stdout))
    err = LOOP.sub("LOOP", res.stderr)
    return res.returncode, out, err


def next_json_after_the_command_is_json(r):
    """The flag after the command is the flag before it: same bytes, same exit code, for each reader of the list."""
    f = fixture(r, "j302-after")
    for argv in (["next"], ["status"], ["digest"], ["status", "HACK-001"], ["status", "--task", "HACK-001"],
                 ["status", "--task", "HACK-001", "--summary"], ["status", "--full"]):
        before = ask(r, f, None, "--json", *argv)
        after = ask(r, f, None, *argv, "--json")
        expect(before[0] == 0 and after == before, "uak %s --json: %r != %r" % (" ".join(argv), after, before))
        obj = json.loads(after[1])
        expect(obj["v"] == 1 and obj["cmd"] == argv[0] and obj["ok"] is True, after[1])
    # The shapes that were an error stay one when the flag is not the last word of a plain reader.
    expect(ask(r, f, None, "next", "--json", "--help")[1:] == ask(r, f, None, "next", "--help")[1:], "--help")
    # A word the command does not take is refused the same, now as an envelope (as `uak --json next x`).
    for argv in (["next", "x"], ["next", "--agent"], ["status", "--bogus"]):
        expect(ask(r, f, None, *argv, "--json") == ask(r, f, None, "--json", *argv), argv)
    # UAK_JSON=1 and the flag after the command: still one envelope, not two.
    env = ask(r, f, None, "next", "--json", env={"UAK_JSON": "1"})
    expect(json.loads(env[1])["cmd"] == "next", env)
    # A task's own state is what the envelope shows, so the flag reads a real command, not only a spelling.
    st = json.loads(ask(r, f, None, "status", "--json")[1])
    expect({t["id"]: t["state"] for t in st["tasks"]}["HACK-001"] == "CLAIMED", st)


def metrics_keeps_its_own_json(r):
    """metrics, timeline, pace, tokens (own --json) and stats (none, ignores it) answer as on main, with the flag after
    the command, before it, twice and as --json=x."""
    f = fixture(r, "j302-own")
    base, cut = baseline_engine(r, f, "j302-own-main")
    expect(cut >= 3, "the block markers are missing (%d lines cut)" % cut)
    for argv in (["metrics", "--json"], ["metrics", "--task", "HACK-001", "--json"], ["metrics", "--json", "--json"],
                 ["timeline", "HACK-001", "--json"], ["pace", "--json"], ["tokens", "--json"], ["tokens", "--json", "--json"],
                 ["stats", "--json"], ["--json", "metrics", "--json"], ["--json", "pace", "--json"],
                 ["metrics", "--json=x"], ["pace", "--json=x"]):
        got, want = ask(r, f, None, *argv), ask(r, f, base, *argv)
        expect(got == want, "uak %s: %r != %r" % (" ".join(argv), got, want))
    m = ask(r, f, None, "metrics", "--json")
    expect(m[0] == 0 and '"cmd"' not in m[1].split("\n")[0][:12] and json.loads(m[1]).get("v") != 1, m[1][:300])


def text_a_person_typed_is_never_eaten(r):
    """A --json that is a value, comes after `--`, repeats, has a `=` or follows a command with no JSON form keeps
    the answer main gives (the engine without the block), the same bytes and the same exit code."""
    f = fixture(r, "j302-text")
    base, _ = baseline_engine(r, f, "j302-text-main")
    argvs = [["next", "--json", "--json"], ["status", "--json", "--json"], ["next", "--", "--json"], ["status", "--", "--json"],
             ["next", "--json=x"], ["status", "--json=x"], ["next", "--json=1", "--json"], ["status", "--task", "--json"],
             ["status", "HACK-001", "--", "--json"],              ["digest", "--json", "--json"], ["digest", "--json=x"],
             ["help", "--json"], ["version", "--json"], ["bogus", "--json"], ["clock", "--json"], ["inbox", "--json"],
             ["recall", "--json"], ["learn", "--"], ["lint", "--json"], ["plan", "--json"], ["graph", "--json"],
             ["review", "HACK-001", "--json"], ["decision", "--json"], ["allow", "--json"], ["register-reviewer", "--json"],
             ["red", "--json"], ["--json", "next", "--json"], ["--json", "--json", "next"], ["", "--json"], ["--json"]]
    bad = []
    for argv in argvs:
        got, want = ask(r, f, None, *argv), ask(r, f, base, *argv)
        if got != want:
            bad.append("uak %s: %r != %r" % (" ".join(argv), got, want))
    expect(not bad, "\n".join(bad))
    # A command that writes (its second run would differ), with the text --json as a value or after `--`: no envelope,
    # the exit code of a plain run, and the text is what was stored.
    for argv in (["learn", "--json"], ["learn", "--json", "--json"], ["msg", "HACK-002", "--json"],
                 ["msg", "HACK-002", "--kind", "info", "--json"], ["msg", "HACK-002", "--", "--json"],
                 ["log", "HACK-001", "--note", "--json"], ["done", "HACK-001", "--note", "--json"],
                 ["claim", "HACK-002", "--note", "--json"], ["checkpoint", "HACK-001", "--json"],
                 ["heartbeat", "HACK-001", "--json"], ["followup", "HACK-001", "--json"], ["release", "HACK-001", "--json"]):
        got = ask(r, f, None, *argv)
        expect('"v":1' not in got[1] and got[0] in (0, 2, 3), "uak %s: %r" % (" ".join(argv), got))
    rec = ask(r, f, None, "recall", "--json")
    expect(rec == ask(r, f, base, "recall", "--json") or '"v":1' not in rec[1], rec)


def no_command_starts_a_new_process(r):
    """A PATH shim counts every tool the dispatcher starts: next, status, help and a command that is not read, with the
    flag after and without it, equal to the engine with the block cut out."""
    if os.name == "nt":
        # Git Bash starts tools through its own exec layer: a script named git on PATH is never the one the dispatcher
        # runs (CI, 2026-12-04: the shim saw 0 calls). The block has no command in it (the last case checks that), so
        # there is nothing to count; Linux and macOS count.
        return "skipped on Windows"
    f = fixture(r, "j302-procs")
    base, _ = baseline_engine(r, f, "j302-procs-main")
    shim = r.scratch / "j302-shim"
    shim.mkdir()
    log = r.scratch / "j302-calls.log"
    names = ("git awk sed grep date mktemp find cat tr sort head tail cut uniq dirname basename mkdir rm touch wc mv cp ls "
             "ln sleep id uname stat ssh").split()
    for n in names:
        real = shutil.which(n)
        if not real or n in ("bash", "sh", "env"):
            continue
        p = shim / n
        p.write_text('#!%s\nprintf "%%s\\n" %s >> "$UAK_SHIM_LOG"\nexec %s "$@"\n' % (r.bash, n, real), encoding="utf-8")
        p.chmod(p.stat().st_mode | stat.S_IEXEC)
    env = {"UAK_CACHE": "off", "UAK_BLACKBOX": "off", "PATH": str(shim) + os.pathsep + os.environ.get("PATH", ""), "UAK_SHIM_LOG": str(log)}

    def count(engine, *args):
        ask(r, f, engine, *args, env=env)  # warm: the first run of a fixture may create what the next ones find
        log.write_text("", encoding="utf-8")
        res = ask(r, f, engine, *args, env=env)
        seen = collections.Counter(log.read_text(encoding="utf-8").split())
        return res[0], dict(sorted(seen.items()))

    counts = {}
    for argv in (["next"], ["status"], ["help"], ["metrics"], ["learn", "--json"], ["next", "--json", "--json"]):
        a, b2 = count(None, *argv), count(base, *argv)
        expect(a == b2, "uak %s starts other processes with the block: %r vs %r" % (" ".join(argv), a, b2))
        counts[" ".join(argv)] = sum(a[1].values())
    # And the new spelling costs what the old one cost: the same tools, the same number.
    for argv in (["next"], ["status"]):
        old, new = count(None, "--json", *argv), count(None, *argv, "--json")
        expect(old == new, "uak %s --json: %r vs %r" % (" ".join(argv), new, old))
    expect(all(v > 0 for k, v in counts.items() if k in ("next", "status")), "the shim saw nothing: %r" % counts)
    return counts


def the_block_is_small_and_sources_nothing(r):
    text = (r.package / ".uak/bin/uak").read_text(encoding="utf-8").splitlines()
    b = next(i for i, l in enumerate(text) if BEGIN in l)
    e = next(i for i, l in enumerate(text) if END in l)
    body = [l for l in text[b + 1:e] if not l.startswith("#")]
    expect(len(body) <= 5 and body[0].startswith("if ") and body[-1] == "fi", "\n".join(body))
    expect(text[e + 1].startswith("# `uak --json CMD") or text[e + 1].startswith("# `uak --json") or "--json" in " ".join(text[e + 1:e + 4]),
           text[e + 1])
    nxt = next(l for l in text[e + 1:] if l.startswith("if "))
    expect(nxt.startswith('if [ "${1:-}" = --json ]'), nxt)
    expect(not any(w in " ".join(body) for w in (". \"", "source ", "$(", "`", "| ", "mktemp", "git ")), "\n".join(body))
    expect("UAK_JSON_META" in body[0], body[0])


TESTS = [next_json_after_the_command_is_json, metrics_keeps_its_own_json, text_a_person_typed_is_never_eaten,
         no_command_starts_a_new_process, the_block_is_small_and_sources_nothing]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    tests = [t for t in TESTS if not args.case or t.__name__ in args.case]
    with tempfile.TemporaryDirectory(prefix="uak-j302-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))

        def one(test):
            started = time.monotonic()
            try:
                info = test(runner)
                return test.__name__, True, "%.2fs %s" % (time.monotonic() - started, info or "")
            except Exception as exc:  # noqa: BLE001
                return test.__name__, False, str(exc)[:2500]
        with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as pool:
            results = list(pool.map(one, tests))
    for name, ok, info in results:
        print(("PASS " if ok else "FAIL ") + name + " (" + info + ")")
    passed = sum(1 for _, ok, _ in results if ok)
    print("JSON_FLAG_AFTER_RESULT %s passed=%d failed=%d" % ("PASS" if passed == len(results) else "FAIL", passed, len(results) - passed))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
