#!/usr/bin/env python3
"""UAK-450: `done` says, before a reviewer spends a round, what the merge gate would refuse in the commit handed in.
Seen on 2026-12-16 (main 2f26f717b): `done` ran no smoke and no merge with the base; in the largest project 12 merges went to
the human after an approval, 8 of them for a red product smoke. Now it reads the stamp of `smoke --affected` (UAK-449,
uak-out/smoke-affected in the main checkout's git dir) and merges the tip with the base in memory (`git merge-tree
--write-tree`, git 2.38 or later). It says and records; every hand-in here is accepted.

Real `uak done` in real projects with a bare remote. On a machine whose git is older than 2.38 a stand-in answers `merge-tree
--write-tree` with a real merge in a throwaway clone, in the format of git 2.38; a second stand-in makes any git old."""
import argparse
import concurrent.futures
import os
import re
import stat
import tempfile
import threading
import time
from pathlib import Path

from test_critic_after_base_merge import commit
from test_hack import Runner, expect, resolve_binary
from test_row_merge import CLAIM1, CLAIM1X, CLI, DOC, DONE1, DONE1X, sub
from test_v57 import run_as, set_project

SMOKE_LINE = ("The gate runs the product smoke (lint, types, tests) on this commit and it has not passed here: "
              "bash .uak/bin/smoke --affected")
FIX = "merge origin/main into the branch first: the gate will refuse it"
PROJECT = "Backlog-Approved: yes\nAutonomy: yes\nAuto-Merge: yes\nReview-Mode: claims\nEvents-Per-Session: 100\nCheckpoint-Percent: 60\nUI-Paths: web/\n"
_n = [0]
_LOCK = threading.Lock()  # for what the scenes share: the count of hand-ins (their clock) and the stand-ins of git

NEW_GIT = r"""#!/usr/bin/env bash
# Git 2.38's `merge-tree --write-tree --no-messages -z A B` for an older git: exit 0 and a tree, or exit 1, a tree and the
# unmerged entries (it reads the attributes of A, not of the current folder: a real git is what proves that part). Every other command goes to the real git, by its absolute path.
real='@GIT@'
case " $* " in *" merge-tree -h "*) echo 'usage: git merge-tree [--write-tree] <branch1> <branch2>'; exit 129;; *" merge-tree --write-tree "*) ;; *) exec "$real" "$@";; esac
opts=()
while [ "$1" != merge-tree ]; do opts+=("$1"); shift; done
b=${!#}; n=$(($# - 1)); a=${!n}
a=$("$real" "${opts[@]}" rev-parse "$a^{commit}") && b=$("$real" "${opts[@]}" rev-parse "$b^{commit}") || exit 128
src=$("$real" "${opts[@]}" rev-parse --path-format=absolute --git-common-dir)
d=$(mktemp -d); trap 'rm -rf "$d"' EXIT
g() { "$real" -C "$d/c" -c core.quotePath=false -c user.name=x -c user.email=x@example.test "$@"; }
"$real" clone -q -n -s "$src" "$d/c" && g checkout -q --detach "$a" || exit 128
if g merge -q --no-commit --no-ff "$b" > /dev/null 2>&1; then g write-tree; exit 0; fi
printf '0123456789012345678901234567890123456789\0'; g ls-files -u -z; exit 1
"""
OLD_GIT = r"""#!/usr/bin/env bash
# A git older than 2.38: `merge-tree` knows no --write-tree.
case " $* " in *" merge-tree -h "*|*" merge-tree --write-tree "*) echo 'usage: git merge-tree <base-tree> <branch1> <branch2>' >&2; exit 129;; esac
exec '@GIT@' "$@"
"""


def stand_in(r, name, text):
    d = r.scratch / name
    with _LOCK:
        make_stand_in(r, d, text)
    return {"PATH": d.as_posix() + (";" if os.name == "nt" else ":") + r.env.get("PATH", "")}


def make_stand_in(r, d, text):
    if not d.exists():
        d.mkdir()
        p = d / "git"
        p.write_text(text.replace("@GIT@", Path(r.git).as_posix()), encoding="utf-8", newline="\n")
        p.chmod(p.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def git_version(r):
    return tuple(int(x) for x in re.search(r"(\d+)\.(\d+)", r.run([r.git, "--version"]).stdout).groups())


def modern(r):
    return {} if git_version(r) >= (2, 38) else stand_in(r, "new-git", NEW_GIT)


def scene(r, name, paths="src/, docs/", adapter=False, files=(), project=PROJECT):
    """A task claimed on a main that has FILES (and a product smoke), with one commit of its own."""
    f = r.fixture(name, paths={"HACK-001": paths}, count=1)
    for rel, text in files:
        commit(r, f.seed, rel, text, "main has " + rel)
    if adapter:
        commit(r, f.seed, ".uak/bin/smoke-project", "#!/usr/bin/env bash\necho checked\n", "the product smoke")
    set_project(f, project)
    f.claim(0, "HACK-001")
    return f


def own(r, f, rel="src/one.txt", text="mine\n"):
    commit(r, f.worktrees[0], rel, text, "the task's " + rel)
    return tip(r, f)


def tip(r, f):
    return r.g(f.worktrees[0], "rev-parse", "HEAD").stdout.strip()


def lands(r, f, files):
    for rel, text in files:
        commit(r, f.seed, rel, text, "main changes " + rel)
    r.g(f.seed, "push", "-q", "origin", "main")


def hand_in(r, f, env=None):
    """`uak done` on the pushed tip: always accepted (this task refuses nothing); its output."""
    with _LOCK:
        _n[0] += 1
    r.g(f.worktrees[0], "push", "-q", "origin", f.branches[0])
    out = run_as(f, 0, "done", "HACK-001", "--pr", "https://example.test/pull/1", "--evidence", "ok", "--no-red", "a text",
                 now=1000010 + 10 * _n[0], allowed=None, env=modern(r) if env is None else env)
    text = out.stdout + out.stderr
    expect(out.returncode == 0 and "OK done HACK-001 | REVIEW" in text, "the hand-in is accepted: rc %d %s" % (out.returncode, text[-900:]))
    return text


def record(f, key):
    m = re.search(r"^%s: ?(.*)$" % key, f.show("tasks/HACK-001.md"), re.M)
    return m.group(1).strip() if m else None


def status(f):
    return run_as(f, 0, "status", "--task", "HACK-001", now=1000010 + 10 * _n[0]).stdout.splitlines()


def request(f):
    """The last review request on claims."""
    rows = [l for l in f.show("inbox/log.md").splitlines() if "ready for review" in l]
    expect(rows, "a review request was sent")
    return rows[-1]


def stamp(f, sha):
    d = f.clones[0] / ".git/uak-out"
    d.mkdir(exist_ok=True)
    (d / "smoke-affected").write_text(sha + "\n", encoding="utf-8", newline="\n")


def no_product_pass_is_said(r):
    f = scene(r, "none", adapter=True)
    own(r, f)
    out = hand_in(r, f)
    expect(out.count(SMOKE_LINE) == 1, "one line says it: " + out)
    expect(record(f, "Product-Check") == "none", "recorded: %r" % record(f, "Product-Check"))
    expect("Product-Check: none" in status(f), "status --task shows it: %s" % status(f))
    expect("Product-Check: none" in request(f), "the reviewer reads it: " + request(f))
    # The stamp holds the last pass of this machine: another commit's is no pass of this one, and is named.
    stamp(f, "a" * 40)
    out = hand_in(r, f)
    row = [l for l in out.splitlines() if SMOKE_LINE in l]
    expect(len(row) == 1 and "aaaaaaa" in row[0] and record(f, "Product-Check") == "none", "another commit's stamp: " + out)
    return "no stamp, another commit's stamp"


def a_matching_stamp_is_a_pass(r):
    f = scene(r, "pass", adapter=True)
    stamp(f, own(r, f))
    out = hand_in(r, f)
    expect("product smoke" not in out, "nothing to say: " + out)
    expect(record(f, "Product-Check") == "pass" and "Product-Check: pass" in status(f) and "Product-Check: pass" in request(f),
           "recorded and shown: %r %s" % (record(f, "Product-Check"), request(f)))
    own(r, f, text="mine again\n")
    out = hand_in(r, f)
    expect(SMOKE_LINE in out and record(f, "Product-Check") == "none", "a pass of the commit before is not one of this commit: " + out)
    return "pass, then a new commit"


def a_base_conflict_is_named(r):
    f = scene(r, "conflict", files=[("src/one.txt", "one\n"), ("src/two ñ.txt", "two\n"), ("src/three.txt", "three\n")])
    own(r, f)
    own(r, f, "src/two ñ.txt")
    own(r, f, "src/three.txt")
    lands(r, f, [("src/one.txt", "theirs\n"), ("src/two ñ.txt", "theirs\n")])
    out = hand_in(r, f)
    row = [l for l in out.splitlines() if FIX in l]
    expect(len(row) == 1 and "src/one.txt, src/two ñ.txt" in row[0] and "three" not in row[0], "the paths and the way out: " + out)
    want = "src/one.txt, src/two ñ.txt"
    expect(record(f, "Base-Conflict") == want, "recorded: %r" % record(f, "Base-Conflict"))
    expect("Base-Conflict: " + want in status(f) and "Base-Conflict: " + want in request(f), "shown: %s %s" % (status(f), request(f)))
    expect(r.g(f.worktrees[0], "status", "--porcelain").stdout == "", "the worktree is as it was")
    # What it says is done: the next hand-in says nothing and the record holds no conflict.
    r.g(f.worktrees[0], "fetch", "-q", "origin", "main")
    r.g(f.worktrees[0], "merge", "-q", "-X", "ours", "--no-edit", "origin/main")
    out = hand_in(r, f)
    expect(FIX not in out and not record(f, "Base-Conflict") and not [l for l in status(f) if l.startswith("Base-Conflict")]
           and "Base-Conflict" not in request(f), "after the merge: %s %r" % (out, record(f, "Base-Conflict")))
    return "two paths named, one not; gone after the merge"


def a_clean_tip_says_nothing(r):
    f = scene(r, "clean", files=[("src/one.txt", "one\n"), ("src/two.txt", "two\n")])
    own(r, f)
    lands(r, f, [("src/two.txt", "theirs\n")])
    out = hand_in(r, f)
    expect("the gate will refuse" not in out and "product smoke" not in out and "2.38" not in out, "nothing is said: " + out)
    text = "\n".join(status(f)) + request(f)
    expect(record(f, "Product-Check") is None and record(f, "Base-Conflict") is None and "Product-Check" not in text and "Base-Conflict" not in text,
           "no adapter, no conflict, no field: " + text)
    return "no adapter and a clean merge"


def an_old_git_says_it_once(r):
    old = stand_in(r, "old-git", OLD_GIT)
    f = scene(r, "old", files=[("src/one.txt", "one\n")])
    own(r, f)
    lands(r, f, [("src/one.txt", "theirs\n")])
    out = hand_in(r, f, old)
    row = [l for l in out.splitlines() if "2.38" in l]
    expect(len(row) == 1 and "origin/main" in row[0], "one line says what was not checked and what it needs: " + out)
    expect(not record(f, "Base-Conflict"), "an unchecked merge is no conflict: %r" % record(f, "Base-Conflict"))
    own(r, f, text="mine again\n")
    out = hand_in(r, f, old)
    expect("2.38" not in out, "said once in a clone: " + out)
    return "said at the first hand-in only"


def what_the_gate_resolves_is_not_announced(r):
    """The gate regenerates a declared Generated: file and joins rows the task holds: 'will refuse it' would be false."""
    gen = scene(r, "generated", files=[("src/list.txt", "a\n"), ("src/one.txt", "one\n")],
                project=PROJECT + "Generated: src/list.txt = bash make.sh\n")
    own(r, gen, "src/list.txt")
    lands(r, gen, [("src/list.txt", "theirs\n")])
    out = hand_in(r, gen)
    expect(FIX not in out and not record(gen, "Base-Conflict"), "a generated file alone: " + out)
    own(r, gen, "src/one.txt")
    lands(r, gen, [("src/one.txt", "theirs\n")])
    out = hand_in(r, gen)
    expect(FIX in out and "src/one.txt" in (record(gen, "Base-Conflict") or ""), "with another file the gate refuses: " + out)
    rows = scene(r, "rows", paths="src/, %s#row:claim" % CLI, files=[(CLI, DOC)])
    own(r, rows, CLI, sub(DOC, (CLAIM1, CLAIM1X)))
    lands(r, rows, [(CLI, sub(DOC, (DONE1, DONE1X)))])
    out = hand_in(r, rows)
    expect(FIX not in out and not record(rows, "Base-Conflict"), "rows the gate joins: " + out)
    keys = "KEYS = {\n%s}\n"
    items = scene(r, "items", paths="src/one.txt, src/keys.py#KEYS:item:alpha", files=[("src/keys.py", keys % '    "alpha": 1,\n    "beta": 1,\n')])
    own(r, items, "src/keys.py", keys % '    "alpha": 2,\n    "beta": 1,\n')
    lands(r, items, [("src/keys.py", keys % '    "alpha": 1,\n    "beta": 2,\n')])
    out = hand_in(r, items)
    expect(FIX not in out and not record(items, "Base-Conflict"), "list entries the gate joins: " + out)
    return "generated, generated with another, rows, list entries"


def executable(r, f, rel, text):
    """main has REL with mode 755, and so does the task's branch."""
    w = f.worktrees[0]
    commit(r, f.seed, rel, text, "main has " + rel)
    r.g(f.seed, "update-index", "--chmod=+x", rel)
    r.g(f.seed, "commit", "-q", "-m", "a program")
    r.g(f.seed, "checkout", "-q", "--", rel)
    r.g(f.seed, "push", "-q", "origin", "main")
    r.g(w, "fetch", "-q", "origin", "main")
    r.g(w, "merge", "-q", "--no-edit", "origin/main")


def the_gates_own_conditions_decide(r):
    """The six shapes of the review of 9238f0367, each run there against the real `uak merge`: the gate resolves only a plain
    file (mode 100644) with one merge base, and merges with the attributes of the base, not of the branch or the folder."""
    listed = PROJECT + "Generated: src/list.txt = bash make.sh\n"
    union = "src/one.txt merge=union\n"

    def says(f, path, why):
        out = hand_in(r, f)
        expect((FIX in out) == bool(path) and (record(f, "Base-Conflict") or "") == path, "%s: %r, not %r: %s" % (why, record(f, "Base-Conflict"), path, out))

    f = scene(r, "gen-755", project=listed)
    executable(r, f, "src/list.txt", "a\n")
    own(r, f, "src/list.txt")
    lands(r, f, [("src/list.txt", "theirs\n")])
    says(f, "src/list.txt", "a generated file with mode 755")

    f = scene(r, "rows-755", paths="src/, %s#row:claim" % CLI)
    executable(r, f, CLI, DOC)
    own(r, f, CLI, sub(DOC, (CLAIM1, CLAIM1X)))
    lands(r, f, [(CLI, sub(DOC, (DONE1, DONE1X)))])
    says(f, CLI, "a file of rows with mode 755")

    f = scene(r, "two-bases", files=[("src/list.txt", "a\n"), ("src/z.txt", "z\n")], project=listed)
    w, first = f.worktrees[0], own(r, f, "src/list.txt")
    r.g(w, "push", "-q", "origin", f.branches[0])
    lands(r, f, [("src/z.txt", "zz\n")])
    r.g(w, "fetch", "-q", "origin", "main")
    r.g(w, "merge", "-q", "--no-edit", "origin/main")
    r.g(f.seed, "fetch", "-q", "origin", f.branches[0])
    r.g(f.seed, "merge", "-q", "--no-ff", "--no-edit", first)
    own(r, f, "src/list.txt", "mine again\n")
    lands(r, f, [("src/list.txt", "theirs\n")])
    r.g(w, "fetch", "-q", "origin", "main")
    expect(len(r.g(w, "merge-base", "--all", "HEAD", "origin/main").stdout.split()) == 2, "the fixture has two merge bases")
    says(f, "src/list.txt", "two merge bases")

    f = scene(r, "union-tip", files=[("src/one.txt", "one\n")])
    own(r, f)
    lands(r, f, [("src/one.txt", "theirs\n")])
    put = f.worktrees[0] / ".gitattributes"
    put.write_text(union, encoding="utf-8", newline="\n")
    says(f, "src/one.txt", "merge=union only in the folder, not committed")
    own(r, f, ".gitattributes", union)
    says(f, "src/one.txt", "merge=union only in the tip")
    # The base has it and the tip does not: the gate merges.
    own(r, f, ".gitattributes", "# none\n")
    r.g(f.worktrees[0], "rm", "-q", ".gitattributes")
    r.g(f.worktrees[0], "commit", "-q", "-m", "no attributes")
    lands(r, f, [(".gitattributes", union)])
    says(f, "", "merge=union only in the base")
    return "mode 755 twice, two merge bases, merge=union in three places"


TESTS = [no_product_pass_is_said, a_matching_stamp_is_a_pass, a_base_conflict_is_named, a_clean_tip_says_nothing,
         an_old_git_says_it_once, what_the_gate_resolves_is_not_announced, the_gates_own_conditions_decide]
# Each hand-in takes about 30 s on the Windows machines, and these read no path and start no program the two others do not.
NOT_ON_WINDOWS = {no_product_pass_is_said, a_clean_tip_says_nothing, an_old_git_says_it_once, what_the_gate_resolves_is_not_announced,
                  the_gates_own_conditions_decide}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    parser.add_argument("--jobs", type=int, default=1 if os.name == "nt" else 3, help="independent scenes at once")
    args = parser.parse_args()
    fails = 0
    with tempfile.TemporaryDirectory(prefix="uak-gate-preview-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))

        def one(test):
            if os.name == "nt" and test in NOT_ON_WINDOWS:
                return True, "SKIP %s (Windows: the same branches run on Linux and macOS)" % test.__name__
            started = time.monotonic()
            try:
                note = test(runner)
                return True, "PASS %s (%s, %.2fs)" % (test.__name__, note, time.monotonic() - started)
            except Exception as exc:  # noqa: BLE001
                return False, "FAIL %s (%s)" % (test.__name__, str(exc)[:2500])

        # Each scene has projects (remote, clones, claims) of its own: they run three at a time.
        with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, args.jobs)) as pool:
            for ok, line in pool.map(one, [t for t in TESTS if not args.case or t.__name__ in args.case]):
                fails += not ok
                print(line, flush=True)
    print("DONE_GATE_PREVIEW_RESULT %s failed=%d" % ("PASS" if not fails else "FAIL", fails))
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
