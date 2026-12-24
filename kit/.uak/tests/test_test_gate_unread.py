#!/usr/bin/env python3
"""UAK-489: `done` said "the tests only grew" when it could not list or read them: a git, grep or awk that failed, a base that
is missing and a file name Git prints quoted all looked like a branch with nothing to say. Now each one is a refusal with
the code tests-unread, and a branch that was read (with no test file, or none changed) passes as before. The rows call
test_gate and its two readers (lib/tests.sh) on real repositories; the end-to-end cases run `done` with a stand-in first on PATH."""
import argparse
import os
import tempfile
from pathlib import Path

from test_critic_after_base_merge import commit
from test_hack import Runner, expect, resolve_binary

WINDOWS = os.name == "nt"  # its file systems hold no quote, backslash, tab, new line, colon or * in a name
SPEC = "def test_a():\n    assert add(1, 1) == 2\n    assert add(2, 2) == 4\n"
WEAKER = SPEC.replace("    assert add(2, 2) == 4\n", "")
UNREAD, WEAKENED, MISSING, OK = "tests-unread", "tests-weakened", "tests-missing", "ok"

# A program first on PATH that fails at its call number UAK_T_AT among those that read test files, and is the real one otherwise.
STAND_IN = r'''#!/bin/sh
hit=
case "$UAK_T_WHICH" in
  all) hit=1;;
  names) case " $* " in *" --name-status "*) hit=1;; esac;;
  named) case " $* " in *" --name-only "*) hit=1;; esac;;
  file) case " $* " in *" --name-"*) ;; *" diff "*" -U0 "*) hit=1;; esac;;
  table) case "$*" in *__tests__*) hit=1;; esac;;
  reader) [ -z "${TF_F:-}" ] || hit=1;;
esac
if [ -n "$hit" ]; then
  echo x >> "$UAK_T_LOG"
  if [ "$(($(wc -l < "$UAK_T_LOG")))" -eq "$UAK_T_AT" ]; then exit 2; fi
fi
exec "$UAK_T_REAL" "$@"
'''
# $1 the stand-ins' folder, $2 the program ('' for none), $3 which calls, $4 the number of the one that fails.
BREAK = r'''
brk() {
  [ -n "$2" ] || return 0
  UAK_T_REAL=$(command -v "$2") UAK_T_WHICH=$3 UAK_T_AT=$4 UAK_T_LOG=$1/calls; : > "$UAK_T_LOG"
  export UAK_T_REAL UAK_T_WHICH UAK_T_AT UAK_T_LOG
  PATH="$(cd "$1/$2" && pwd):$PATH"; export PATH; hash -r
}
'''
# The gate alone, with the shell options of uak. $1 lib, $2 temp folder, $3 worktree, $4 the Tests: line; then brk's four.
GATE = BREAK + r'''
set -u; set -o pipefail; export LC_ALL=C
. "$1/tests.sh"; . "$1/done.sh"
TXROOT=$2 BASE=main REMOTE=origin ID=X-1 TX=$2/tx EVIDENCE= NO_RED_TEXT=none NAMED=$4
rm_task_value() { [ "$1" != Tests ] || printf '%s\n' "$NAMED"; }
coord_source_field() { printf 'warn\n'; }
say() { printf '%s\n' "$*"; }
conflict() { printf 'GATE %s\n%s\n' "$UAK_CODE" "$*"; exit 0; }
tip=$(git -C "$3" rev-parse HEAD)
if [ "$6" = silent ]; then tf_findings() { return 0; }; else brk "$5" "$6" "$7" "$8"; fi
( test_gate "$tip" "$3"; printf 'GATE ok\n%s\n' "$EVIDENCE" )
'''
# One reader alone. $4 its name, $5 its third argument.
READER = r'''
set -u; export LC_ALL=C
. "$1/tests.sh"
"$4" "$3" refs/remotes/origin/main...HEAD "$5" 2> /dev/null
printf 'RC %s\n' "$?"
'''


class Repo:
    """A repository whose main holds `files`, on a branch `task` that holds nothing yet."""

    def __init__(self, r, name, files):
        self.r, self.dir = r, r.scratch / name
        self.wt, self.tx, self.bins = self.dir / "repo", self.dir / "tx", self.dir / "bins"
        for d in (self.wt, self.tx / "tx/backlog"):
            d.mkdir(parents=True)
        for tool in ("git", "grep", "awk"):
            (self.bins / tool).mkdir(parents=True)
            p = self.bins / tool / tool
            p.write_text(STAND_IN, encoding="utf-8", newline="\n")
            p.chmod(0o755)
        self.g("init", "-q")
        for key, value in (("user.name", "t"), ("user.email", "t@example.test"), ("core.autocrlf", "false"),
                           ("core.hooksPath", str(self.dir / "no-hooks"))):
            self.g("config", key, value)
        self.g("symbolic-ref", "HEAD", "refs/heads/main")
        self.write(dict({"notes.txt": "n\n"}, **files), "base")
        self.g("update-ref", "refs/remotes/origin/main", "HEAD")
        self.g("checkout", "-q", "-b", "task")

    def g(self, *args):
        return self.r.g(self.wt, "--literal-pathspecs", *args).stdout

    def write(self, files, msg):
        for rel, text in files.items():
            p = self.wt / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding="utf-8", newline="\n")
        self.g("add", "-A")
        self.g("commit", "-q", "--allow-empty", "-m", msg)

    def lib(self):
        return (self.r.package / ".uak/bin/lib").as_posix()

    def gate(self, tool="", which="all", at=1, named="-"):
        """(the code of the refusal or ok, everything it said)"""
        out = self.r.run([self.r.bash, "-c", GATE, "x", self.lib(), self.tx.as_posix(), self.wt.as_posix(), named,
                          self.bins.as_posix(), tool, which, str(at)], cwd=self.wt, allowed=None)
        text = out.stdout
        return (text.split("GATE ", 1)[1].split("\n", 1)[0] if "GATE " in text else "(nothing)"), text + out.stderr

    def calls(self):
        return (self.bins / "calls").read_text(encoding="utf-8").count("x")

    def reader(self, name, third):
        """(status, lines) of tf_findings (third: its folder) or tf_missing_names (third: the names)."""
        out = self.r.run([self.r.bash, "-c", READER, "x", self.lib(), "", self.wt.as_posix(), name, third], cwd=self.wt, allowed=None).stdout
        body, _, rc = out.rpartition("RC ")
        return int(rc), [x for x in body.split("\n") if x]

    def count(self):
        p = self.tx / "tf-read"
        return p.read_text(encoding="utf-8").strip() if p.exists() else None


def fixture_done(f, tool="", which="", at=1, now=1000010):
    """`done` of HACK-001 with one stand-in, and the claims branch before and after it."""
    before = f.r.g(f.remote, "rev-parse", "claims").stdout.strip()
    bins = f.base / "bins"
    script = BREAK + 'brk "$1" "$2" "$3" "$4"; shift 4; exec bash .uak/bin/uak "$@"'
    out = f.r.run([f.r.bash, "-c", script, "x", bins.as_posix(), tool, which, str(at), "done", "HACK-001", "--pr",
                   "https://example.test/pull/1", "--evidence", "ok"], cwd=f.worktrees[0], allowed=None,
                  env={"UAK_AGENT": "agent-1", "UAK_NOW": str(now), "UAK_REMOTE": "origin", "UAK_HUMAN": ""})
    return out.returncode, out.stdout + out.stderr, before == f.r.g(f.remote, "rev-parse", "claims").stdout.strip()


def task(r, name, base, branch):
    """A claimed task whose branch holds the files `branch`; main holds `base`."""
    f = r.fixture(name, paths={"HACK-001": "src/, docs/, tests/"}, count=1)
    for rel, text in base.items():
        commit(r, f.seed, rel, text, "main: " + rel)
    r.g(f.seed, "push", "-q", "origin", "main")
    r.g(f.worktrees[0], "fetch", "-q", "origin")
    r.g(f.worktrees[0], "merge", "-q", "--no-edit", "refs/remotes/origin/main")
    f.claim(0, "HACK-001")
    for rel, text in branch.items():
        commit(r, f.worktrees[0], rel, text, "task: " + rel)
    r.g(f.worktrees[0], "push", "-q", "origin", f.branches[0])
    for tool in ("git", "grep", "awk"):
        (f.base / "bins" / tool).mkdir(parents=True)
        p = f.base / "bins" / tool / tool
        p.write_text(STAND_IN, encoding="utf-8", newline="\n")
        p.chmod(0o755)
    return f


def a_failing_program_refuses_instead_of_ok(r):
    base = {"tests/test_a.py": SPEC, "tests/test_b.py": SPEC}
    f = task(r, "unread-done", base, {k: WEAKER for k in base})
    rows = [("git", "names", 1), ("git", "file", 1), ("git", "file", 2), ("grep", "table", 1), ("grep", "table", 2),
            ("awk", "reader", 1), ("awk", "reader", 2)]
    wrong = []
    for n, (tool, which, at) in enumerate(rows[:1] + rows[4:5] if WINDOWS else rows):
        rc, text, same = fixture_done(f, tool, which, at, now=1000010 + n)
        if rc != 3 or "The test files of HACK-001 could not be checked (" not in text or tool not in text or not same:
            wrong.append("%s %s, call %d: rc %d, claims %s: %s" % (tool, which, at, rc, "unchanged" if same else "WRITTEN", text[-300:]))
    expect(not wrong, "Expected: done refuses, says what failed and writes nothing; got " + "; ".join(wrong))
    return "%d ends of done" % len(rows)


def every_call_of_every_program_counts(r):
    """Each call the gate makes fails in turn. Nothing is wrong with this branch, so any other answer than unread is made up."""
    x = Repo(r, "calls", {"tests/test_a.py": SPEC, "package.json": "{}\n"})
    x.write({"tests/test_a.py": SPEC + "\n\ndef test_more():\n    assert 1\n", "package.json": "{ }\n", "src/a.py": "a = 1\n",
             "tests/test_new.py": "def test_named():\n    a.assert_called()\n    b.assert_called()\n"}, "work")
    (x.tx / "tx/backlog/TEST-CHANGES.md").write_text("- X-1 | t | human:ana | why\n", encoding="utf-8")
    got = x.gate(named="named")
    expect(got[0] == OK, "Expected: ok with every program working; got " + got[1][-600:])
    expect(got[1].count("WARN: tests/test_new.py: its new assertions only check that mocks were called") == 1, "Expected: the warning, once; got " + got[1][-600:])
    wrong, total = [], 0
    for tool in ("git", "grep", "awk"):
        for at in range(1, 40):
            code, text = x.gate(tool, "all", at, named="named")
            if x.calls() < at:
                break
            total += 1
            if tool == "grep" and code == OK and x.calls() == at:
                continue  # the last grep looks for warnings that were read, judged and shown before it
            if code != UNREAD or tool not in text:
                wrong.append("%s call %d: %s %s" % (tool, at, code, text[-200:]))
    expect(total >= 15, "Expected: 15 calls or more to break; got %d" % total)
    expect(not wrong, "Expected: tests-unread, naming the program, for each; got " + "; ".join(wrong))
    return "%d calls" % total


def a_humans_word_covers_only_what_was_read(r):
    x = Repo(r, "allowed", {"tests/test_a.py": SPEC})
    x.write({"tests/test_a.py": WEAKER}, "weaken")
    expect(x.gate()[0] == WEAKENED, "Expected: tests-weakened with no permission; got %s" % x.gate()[1][-400:])
    code, _ = x.gate("grep", "all", 2)
    expect(code == UNREAD, "Expected: tests-unread when the findings cannot be looked at; got " + code)
    (x.tx / "tx/backlog/TEST-CHANGES.md").write_text("- X-1 | 1 | human:ana | why\n- X-1 | 2 | human:eva | why\n", encoding="utf-8")
    code, text = x.gate()
    expect(code == OK and "with a human's approval (human:ana)" in text, "Expected: a change that was read is allowed; got " + text[-400:])
    code, _ = x.gate("awk", "reader", 1)
    expect(code == UNREAD, "Expected: the permission does not cover a file nobody read; got " + code)
    for at in (3, 4):  # the warnings, then the permission
        code, _ = x.gate("grep", "all", at)
        expect(code == UNREAD, "Expected: grep call %d: a permission that cannot be read is not one; got %s" % (at, code))
    return "read: allowed, not read: refused"


def a_missing_base_refuses(r):
    x = Repo(r, "nobase", {"tests/test_a.py": SPEC})
    x.write({"tests/test_a.py": WEAKER}, "weaken")
    rc, lines = x.reader("tf_findings", x.tx.as_posix())
    expect(rc == 0 and len(lines) == 1 and x.count() == "1", "Expected: rc 0, one finding, 1 file read; got %r %r %r" % (rc, lines, x.count()))
    rc, _ = x.reader("tf_findings", (x.tx / "none").as_posix())
    expect(rc != 0, "Expected: a temporary folder that is not there is a failure; got rc 0")
    tree = x.g("rev-parse", "HEAD^{tree}").strip()
    lone = x.g("commit-tree", "-m", "alone", tree).strip()
    for what, args in (("a base with no common commit", ("refs/remotes/origin/main", lone)), ("no base", ("-d", "refs/remotes/origin/main"))):
        x.g("update-ref", *args)
        (x.tx / "tf-read").write_text("7\n", encoding="utf-8")
        rc, lines = x.reader("tf_findings", x.tx.as_posix())
        expect(rc != 0 and not lines and x.count() is None, "Expected: %s: a failure and no count of an earlier run; got rc %d %r %r" % (what, rc, lines, x.count()))
        code, text = x.gate()
        expect(code == UNREAD and "git fetch" in text, "Expected: %s: tests-unread; got %s" % (what, text[-400:]))
    return "2 bases"


def a_reader_that_leaves_no_count_refuses(r):
    x = Repo(r, "silent", {})
    code, text = x.gate("silent")
    expect(code == UNREAD, "Expected: status 0 with no number in tf-read is unread; got " + text[-400:])
    for text in ("", "x\n", "1x\n"):
        (x.tx / "tf-read").write_text(text, encoding="utf-8")
        code, _ = x.gate("silent")
        expect(code == UNREAD, "Expected: tf-read %r is no number; got %s" % (text, code))
    return "4 answers"


NAMES = ["tests/test_plain.py", "tests/test_ñandú.py", "tests/a space.py", "tests/ lead.py", "src/[a].test.js", "src/a.test.js"]
POSIX_NAMES = ['tests/say "hi" ñ.py', "tests/back\\slash.py", "tests/tab\there.py", "tests/two\nlines.py", "src/x\ny.test.js", "tests/end\n",
               ":(x)/test_colon.py", "tests/test_*.py", "tests/esc\x1b[31m.py"]


def a_quoted_name_is_read(r):
    names = NAMES + ([] if WINDOWS else POSIX_NAMES)
    # No test files, though one line of the name alone would be one.
    others = [] if WINDOWS else ["src/b\ntest_plain.txt", "src/a.test.js\nold"]
    x = Repo(r, "names", {n: SPEC for n in names + others})
    # A new file's language is read from its whole name: this skip is text in a Python string, which is data.
    data = {} if WINDOWS else {"tests/new\nfile.py": "ROWS = ['pytest.skip(1)']\n"}
    x.write(dict({n: WEAKER for n in names + others}, **data), "weaken each")
    rc, lines = x.reader("tf_findings", x.tx.as_posix())
    bad = [y for y in lines if not y.startswith("FAIL ") or "1 existing test or assertion line(s) changed" not in y]
    expect(rc == 0 and len(lines) == len(names) and not bad, "Expected: rc 0 and one line for each of %d names; got rc %d, %d lines: %s"
           % (len(names), rc, len(lines), "\n".join(lines)))
    expect(x.count() == str(len(names) + len(data)), "Expected: %d files read; got %r" % (len(names) + len(data), x.count()))
    plain = [n for n in names if not any(ord(c) < 32 for c in n)]
    lost = [n for n in plain if not any(y.startswith("FAIL %s: " % n) for y in lines)]
    expect(not lost, "Expected: names with no control character shown as they are; not shown: %r in %s" % (lost, "\n".join(lines)))
    expect(not any(ord(c) < 32 for y in lines for c in y), "Expected: no control character shown; got %r" % lines)
    x.g("rm", "-q", names[-1])
    x.g("commit", "-q", "-m", "delete one")
    rc, lines = x.reader("tf_findings", x.tx.as_posix())
    expect(rc == 0 and sum("an existing test file was deleted" in y for y in lines) == 1, "Expected: one deleted file; got rc %d %s" % (rc, "\n".join(lines)))
    # The same names for the reader of the Tests: line.
    for n, name in enumerate(names[:-1]):
        x.write({name: WEAKER + "\n\ndef test_wanted_%d_z():\n    assert 1\n" % n}, "the named test")
    rc, lines = x.reader("tf_missing_names", ", ".join("wanted_%d_z" % n for n in range(len(names) - 1)) + ", not_there")
    expect(rc == 0 and lines == ["not_there"], "Expected: only not_there is missing; got rc %d %r" % (rc, lines))
    return "%d names" % len(names)


def no_test_file_is_still_ok(r):
    x = Repo(r, "none", {"tests/test_a.py": SPEC})
    for what, files, count in (("nothing changed", {}, "0"), ("no test file", {"docs/a.md": "a\n", "src/a.py": "a = 1\n"}, "0"),
                               ("a new test file", {"tests/test_new.py": SPEC}, "1"),
                               ("a test added to a file", {"tests/test_a.py": SPEC + "\n\ndef test_z():\n    assert 1\n"}, "2")):
        x.write(files, what)
        code, text = x.gate()
        expect(code == OK and x.count() in (count, None) and "WARN" not in text, "Expected: %s: ok; got %s, count %r" % (what, text[-400:], x.count()))
        rc, lines = x.reader("tf_findings", x.tx.as_posix())
        expect(rc == 0 and not lines and x.count() == count, "Expected: %s: rc 0, no line, %s read; got %d %r %r" % (what, count, rc, lines, x.count()))
    f = task(r, "none-done", {"tests/test_a.py": SPEC}, {"docs/a.md": "a\n"})
    rc, text, _ = fixture_done(f)
    expect(rc == 0 and "REVIEW" in text, "Expected: done accepts a branch with no test file; got rc %d %s" % (rc, text[-600:]))
    return "4 branches and one done"


def missing_names_are_not_invented_when_the_listing_failed(r):
    x = Repo(r, "listing", {})
    x.write({"docs/a.md": "a\n"}, "no test yet")
    names = " `one two`; three , ñ,, four"
    rc, lines = x.reader("tf_missing_names", names)
    expect(rc == 0 and lines == ["one two", "three", "ñ", "four"], "Expected: with no test file, every name; got rc %d %r" % (rc, lines))
    expect(x.gate(named=names)[0] == MISSING, "Expected: tests-missing for a branch that was read")
    x.write({"tests/test_a.py": "def test_one_two():\n    assert 1\n"}, "the named test")
    expect(x.gate(named="one_two")[0] == OK, "Expected: ok: the branch adds the named test")
    code, text = x.gate("git", "named", 1, named="one_two")
    expect(code == UNREAD and "does not add" not in text, "Expected: a listing that failed is tests-unread; got " + text[-400:])
    x.g("update-ref", "-d", "refs/remotes/origin/main")
    rc, lines = x.reader("tf_missing_names", "one_two")
    expect(rc != 0 and not lines, "Expected: no base: a failure that names no test; got rc %d %r" % (rc, lines))
    return "read: named, not read: refused"


TESTS = [a_failing_program_refuses_instead_of_ok, every_call_of_every_program_counts, a_humans_word_covers_only_what_was_read,
         a_missing_base_refuses, a_reader_that_leaves_no_count_refuses, a_quoted_name_is_read, no_test_file_is_still_ok,
         missing_names_are_not_invented_when_the_listing_failed]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case")
    args = parser.parse_args()
    ok_all = True
    with tempfile.TemporaryDirectory(prefix="uak-gate-unread-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        for test in TESTS:
            if args.case and test.__name__ != args.case:
                continue
            try:
                print("PASS %s (%s)" % (test.__name__, test(runner)))
            except Exception as exc:  # noqa: BLE001
                ok_all = False
                print("FAIL %s (%s: %s)" % (test.__name__, type(exc).__name__, str(exc)[:3500]))
    print("TEST_GATE_UNREAD_RESULT " + ("PASS" if ok_all else "FAIL"))
    return 0 if ok_all else 1


if __name__ == "__main__":
    raise SystemExit(main())
