#!/usr/bin/env python3
"""UAK-258: `uak next` says what THIS machine lacks, as notes that never hide or block a task.

  next_prefers_a_task_whose_tools_are_here   inside one priority a task whose Verify commands are all here is offered
                                             before one that needs a missing command; the order of the rest is kept, no
                                             task is hidden, and a machine with every tool gets the plain output
  next_names_a_missing_verify_tool           the offered task that needs a missing command says so in one line naming it;
                                             builtins, commands that exist, a tool under another path, paths, variables,
                                             quoted words, assignments, `cd DIR`, prose and a macOS xcodebuild stub are
                                             decided as the kit documents (machine_notes in lib/status.sh)
  next_says_a_newer_kit_once_a_day           one line with the version here, the newest and the update command start
                                             prints; the lookup goes to the network once a day per clone (a fake git
                                             counts the ls-remote calls), not on every next
  an_offline_next_says_nothing_about_the_kit  a lookup that fails prints nothing and is not repeated within the day;
                                             UAK_KIT_PIN makes no call at all
  next_json_carries_machine_notes            `--json next` has missing_tools and kit_update only when there is something
                                             to say; the object of a clean machine has neither key

Real Git, real uak on local bare remotes; the kit's GitHub is a local bare repo. Standard library only.
Run: python3 kit/.uak/tests/test_next_machine_notes.py [--case NAME]."""
import argparse
import concurrent.futures
import json
import os
import stat
import tempfile
import time
from pathlib import Path

from test_hack import Runner, expect, resolve_binary

NOW = 1000060
DAY = 86400
GONE = "uakzz-missing-tool-one"
GONE2 = "uakzz-missing-tool-two"


# Git Bash puts its own /usr/bin first in PATH when it starts, so a stand-in directory given in the environment is never
# reached on Windows: PATH is set INSIDE bash (directories before "--"; cygpath turns D:/x into /d/x, a colon would split it).
PRE = ('pre=; while [ "$1" != -- ]; do d=$(cygpath -u "$1" 2>/dev/null) || d=$1; pre="$pre$d:"; shift; done; shift; '
       'PATH="$pre$PATH"; export PATH; ')


def script(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("#!/usr/bin/env bash\n" + text, encoding="utf-8", newline="\n")
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def set_tasks(r, f, rows):
    """Rewrite the fixture backlog: rows is [(id, priority, verify)], one path each; pushed to main."""
    lines = ["# TASKS - static backlog", ""]
    for i, (task, pri, verify) in enumerate(rows):
        lines += ["## " + task + " - Fixture", "", "- **Type:** vertical", "- **Priority:** " + pri,
                  "- **Area:** tests", "- **Estimate:** 10 min", "- **Paths:** src/f%d.txt" % i,
                  "- **Depends on:** ninguna", "- **Acceptance:** x", "- **Verify:** " + verify, ""]
    (f.seed / ".uak/TASKS.md").write_text("\n".join(lines), encoding="utf-8")
    r.g(f.seed, "add", "."); r.g(f.seed, "commit", "-m", "backlog"); r.g(f.seed, "push", "origin", "main")


class Box:
    """A fixture, a bin directory first in PATH (a fake git that counts ls-remote calls, tools that exist) and a kit GitHub."""
    def __init__(self, r, name, rows, tags=("0.0.1",)):
        self.r = r
        self.f = r.fixture(name, paths={"HACK-001": "src/x"}, count=1)
        set_tasks(r, self.f, rows)
        self.bin = r.scratch / (name + "-bin")
        self.log = r.scratch / (name + "-lsremote.log")
        self.log.write_text("", encoding="utf-8")
        shim = self.bin / "git"
        shim.parent.mkdir(parents=True, exist_ok=True)
        shim.write_text('#!/bin/sh\nprintf "%%s\\n" "$*" >> "%s"\nexec "%s" "$@"\n' % (self.log.as_posix(), Path(r.git).as_posix()),
                        encoding="utf-8", newline="\n")
        shim.chmod(shim.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        script(self.bin / "uakzz-present-tool", "exit 0\n")
        self.kit = r.scratch / (name + "-kit.git")
        r.g(r.scratch, "init", "-q", "--bare", self.kit)
        src = r.scratch / (name + "-kitsrc")
        src.mkdir()
        r.g(src, "init", "-q", "-b", "main")
        r.g(src, "config", "user.name", "K"); r.g(src, "config", "user.email", "k@example.invalid")
        (src / "a").write_text("a", encoding="utf-8")
        r.g(src, "add", "."); r.g(src, "commit", "-qm", "k")
        for t in tags:
            r.g(src, "tag", "v" + t)
        r.g(src, "push", "-q", str(self.kit), "--tags")
        self.env = {"UAK_KIT_URL": self.kit.as_posix()}

    def next(self, *args, now=NOW, env=None, allowed=(0,)):
        e = {"UAK_AGENT": "agent-1", "UAK_NOW": str(now), "UAK_REMOTE": "origin", "UAK_HUMAN": "", **self.env, **(env or {})}
        return self.r.run([self.r.bash, "-c", PRE + 'exec bash .uak/bin/uak "$@"', "x", self.bin.as_posix(), "--", *args, "next", "--full"],
                          cwd=self.f.worktrees[0], env=e, allowed=allowed)

    def calls(self):
        return len([l for l in self.log.read_text(encoding="utf-8").splitlines() if " ls-remote " in " " + l + " "])


def kit_version(r):
    return (r.package / ".uak/VERSION").read_text(encoding="utf-8").strip()


def offered(out):
    return [l.split(" | ")[0] for l in out.stdout.splitlines() if " | AVAILABLE | " in l]


def next_prefers_a_task_whose_tools_are_here(r):
    rows = [("HACK-001", "P1", GONE + " build"), ("HACK-002", "P1", "uakzz-present-tool --go && true"),
            ("HACK-003", "P0", GONE + " x"), ("HACK-004", "P1", "true")]
    b = Box(r, "prefer", rows)
    out = b.next()
    expect(offered(out) == ["HACK-003"], "P0 first even if it lacks a tool (never hidden): " + out.stdout)
    expect("Missing here: the Verify of HACK-003 names " + GONE in out.stdout, "it says so: " + out.stdout)
    b.f.claim(0, "HACK-003")
    b.f.hack(0, "release", "HACK-003", "--cancel", "x")
    # P1: the task whose tools are here comes before HACK-001 (listed first, needs the missing one)
    set_tasks(r, b.f, [rows[0], rows[1], rows[3]])
    out = b.next()
    expect(offered(out) == ["HACK-002"], "HACK-002 (tool here) before HACK-001 (tool missing): " + out.stdout)
    expect("Missing here" not in out.stdout, "no note for a task whose tools are here: " + out.stdout)
    # the one that lacks a tool is still offered when it is the only one
    set_tasks(r, b.f, [rows[0]])
    out = b.next()
    expect(offered(out) == ["HACK-001"] and GONE in out.stdout, "offered, with its note, when nothing else is: " + out.stdout)
    # a machine with every tool: the plain output, backlog order, no note line
    set_tasks(r, b.f, [("HACK-001", "P1", "true"), ("HACK-002", "P1", "uakzz-present-tool")])
    out = b.next()
    expect(offered(out) == ["HACK-001"], "backlog order kept: " + out.stdout)
    expect("Missing here" not in out.stdout and "Kit:" not in out.stdout, "plain output: " + out.stdout)
    return "ok"


def lacking(r, verify, path_dirs=(), home=None):
    """The tools machine_notes finds missing in a Verify: the function itself, sourced, with a PATH of our own."""
    status = (r.package / ".uak/bin/lib/status.sh").as_posix()
    env = {}
    if home:
        env["HOME"] = str(home)
    out = r.run([r.bash, "-c", PRE + 'set -u; source "$1"; machine_notes lacking "$2"; printf "%s" "$MN_MISSING"', "x",
              *[Path(d).as_posix() for d in path_dirs], "--", status, verify],
                env=env)
    return out.stdout.strip()


def next_names_a_missing_verify_tool(r):
    # end to end: both tools in one line, after cd and an assignment, the one that exists not named
    b = Box(r, "names", [("HACK-001", "P1", "cd app && FOO=1 %s gen && %s build; uakzz-present-tool x" % (GONE, GONE2))])
    out = b.next()
    line = [l for l in out.stdout.splitlines() if l.startswith("Missing here")]
    expect(len(line) == 1 and GONE + ", " + GONE2 in line[0] and "uakzz-present-tool" not in line[0], "one line naming both: " + out.stdout)
    # the decisions, word by word
    scratch = r.scratch / "words"
    present = scratch / "bin"
    script(present / "uakzz-present-tool", "exit 0\n")
    home = scratch / "home"
    script(home / ".local/bin/uakzz-elsewhere", "exit 0\n")
    says = lambda v, **k: lacking(r, v, path_dirs=(present,), home=home, **k)
    for v in ("true", "cd app && echo hi", "test -f x || exit 1", "if true; then true; fi", "./gradlew build", "bin/run.sh --x",
              "$PY run", '"$PY" run', "echo 'a && %s b'" % GONE, 'python3 -c "print(1 || 2)"',
              "check the demo by hand and say so", "Visual check of the page", "! uakzz-present-tool", "uakzz-present-tool && true",
              "uakzz-elsewhere run", "`uakzz-present-tool a`", "FOO=1 BAR=2 uakzz-present-tool", "exit 1"):
        expect(says(v) == "", "must say nothing for %r, said %r" % (v, says(v)))
    for v, want in (("`%s build`" % GONE, GONE), ("a=1 %s" % GONE, GONE), ("! %s --x" % GONE, GONE),
                    ("env A=1 time %s go" % GONE, GONE), ("true; %s x ; true" % GONE, GONE), ("true || %s" % GONE, GONE),
                    ("%s a && %s b && %s c" % (GONE, GONE2, GONE), GONE + " " + GONE2),
                    ("cd x && cd y && %s" % GONE, GONE)):
        expect(says(v) == want, "for %r expected %r, got %r" % (v, want, says(v)))
    # a pipe is not a cut (documented): only the first word of the part is judged
    expect(says("echo ok | %s" % GONE) == "", "pipes are not split")
    # macOS: xcodebuild exists as a stub without a full Xcode
    def mac(dev, name):
        d = scratch / name
        script(d / "xcodebuild", "exit 1\n")
        script(d / "uname", "echo Darwin\n")
        script(d / "xcode-select", "echo %s\n" % dev)
        return d
    stub = mac("/Library/Developer/CommandLineTools", "stub")
    expect(lacking(r, "xcodebuild test", path_dirs=(stub,)) == "xcodebuild", "the CommandLineTools stub is not xcodebuild")
    real = mac("/Applications/Xcode.app/Contents/Developer", "real")
    expect(lacking(r, "xcodebuild test", path_dirs=(real,)) == "", "a real Xcode is fine")
    return "ok"


def next_says_a_newer_kit_once_a_day(r):
    b = Box(r, "kitday", [("HACK-001", "P1", "true")], tags=("0.0.1", "99.0.0"))
    out = b.next()
    line = [l for l in out.stdout.splitlines() if l.startswith("Kit:")]
    expect(len(line) == 1, "one Kit line: " + out.stdout)
    expect("uak " + kit_version(r) in line[0] and "99.0.0 is out" in line[0], "versions: " + line[0])
    expect("install.sh --mode" in line[0] and "--update" in line[0], "the update command: " + line[0])
    expect(out.stdout.splitlines()[0].startswith("HACK-001 | AVAILABLE"), "the first line is still the offer: " + out.stdout)
    expect(b.calls() == 1, "one network lookup: %d" % b.calls())
    for _ in range(3):
        again = b.next(now=NOW + 60)
        expect("99.0.0 is out" in again.stdout, "still said from the cache")
    expect(b.calls() == 1, "a fresh cache makes no network call: %d" % b.calls())
    cache = b.f.clones[0] / ".git/uak-kit-latest"
    expect(cache.is_file() and "99.0.0" in cache.read_text(encoding="utf-8"), "the answer is cached in the git directory")
    b.next(now=NOW + DAY + 1)
    expect(b.calls() == 2, "asked again after a day: %d" % b.calls())
    # the same kit as the newest tag: nothing
    same = Box(r, "kitsame", [("HACK-001", "P1", "true")], tags=(kit_version(r),))
    expect("Kit:" not in same.next().stdout, "no note when the kit is the newest")
    return "ok"


def an_offline_next_says_nothing_about_the_kit(r):
    b = Box(r, "kitoff", [("HACK-001", "P1", "true")], tags=("99.0.0",))
    t0 = time.monotonic()
    out = b.next(env={"UAK_KIT_URL": (r.scratch / "no-such-kit").as_posix()})
    expect("Kit:" not in out.stdout and out.returncode == 0, "offline says nothing: " + out.stdout)
    expect(time.monotonic() - t0 < 60, "and does not wait")
    expect(b.calls() == 1, "tried once")
    b.next(now=NOW + 60, env={"UAK_KIT_URL": (r.scratch / "no-such-kit").as_posix()})
    expect(b.calls() == 1, "a failed ask is not repeated within the day")
    pin = Box(r, "kitpin", [("HACK-001", "P1", "true")], tags=("99.0.0",))
    out = pin.next(env={"UAK_KIT_PIN": "1"})
    expect("Kit:" not in out.stdout and pin.calls() == 0, "UAK_KIT_PIN: no note, no call: %d" % pin.calls())
    return "ok"


def next_json_carries_machine_notes(r):
    b = Box(r, "kitjson", [("HACK-001", "P1", GONE + " go")], tags=("99.0.0",))
    out = b.next("--json")
    obj = json.loads(out.stdout)
    expect(obj["missing_tools"] == [GONE], "missing_tools: " + out.stdout)
    expect(obj["kit_update"]["newest"] == "99.0.0" and obj["kit_update"]["here"] == kit_version(r)
           and "--update" in obj["kit_update"]["command"], "kit_update: " + out.stdout)
    clean = Box(r, "jsonclean", [("HACK-001", "P1", "true")], tags=("0.0.1",))
    obj = json.loads(clean.next("--json").stdout)
    expect("missing_tools" not in obj and "kit_update" not in obj, "a clean machine has neither key: %s" % sorted(obj))
    expect(sorted(obj) == sorted(["v", "cmd", "id", "ok", "exit", "result", "code", "message", "state", "next", "stdout", "stderr"]),
           "the keys are what they were: %s" % sorted(obj))
    return "ok"


TESTS = [next_prefers_a_task_whose_tools_are_here, next_names_a_missing_verify_tool, next_says_a_newer_kit_once_a_day,
         an_offline_next_says_nothing_about_the_kit, next_json_carries_machine_notes]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--jobs", type=int, default=3)
    parser.add_argument("--case", action="append", default=[])
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="uak-next-machine-") as tmp:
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
    print("NEXT_MACHINE_NOTES_RESULT %s passed=%d failed=%d" % ("PASS" if passed == len(results) else "FAIL", passed, len(results) - passed))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
