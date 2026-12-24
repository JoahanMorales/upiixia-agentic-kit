#!/usr/bin/env python3
"""UAK-405: integrated_outside_check (lib/review-merge.sh) reads each side's tree once. It ran two `git ls-tree` for each path
the task's own commits touched: about 2992 git processes for one `uak integrate` of a 733-path squash, some 200 s on Windows.
Only the cost may change, so this file holds:
  - the count: stand-ins on PATH for git and every tool the check calls, for 1 to 2,000 paths;
  - the answers: OLD is the function as main had it (857fa314c), run beside the new one over generated squashes, and both are
    held to a third answer computed here from the trees as Python dictionaries;
  - the failures: git, sort, cat, tr or awk dying or cut short at each call, a missing object, a shallow clone and a full disk
    are a no with a reason. An empty listing read as "nothing differs" would record work that is not on the base.
Real Git; the trees are written with fast-import, so no odd name ever reaches this machine's file system."""
import argparse
import os
import random
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from test_hack import Failure, Runner, expect, resolve_binary
from test_integrate_outside import approve, claimed_with_pushed_work, commit_file, fx, integrate, record, seed, seed_pull, task_in_review

WINDOWS = os.name == "nt"
SQUASHES = 40 if WINDOWS else 140
FILE, EXEC, LINK, MODULE = "100644", "100755", "120000", "160000"

# main's function before UAK-405, whole: the reference of generated_squashes_get_the_answer_of_the_old_loop.
OLD = r'''
old_outside_check() {
  local tip=$1 task_base= base=refs/uak/base path= n=0 a= b=
  RM_PROOF= RM_REASON=
  task_base=$(field "$RECORD" Task-Base); case "$task_base" in -|*[!0-9a-f]*) task_base=;; esac
  git -C "$TX" cat-file -e "$tip^{commit}" 2>/dev/null || { RM_REASON='Task branch tip not available'; return 1; }
  [ "$tip" != "$task_base" ] || { RM_REASON='TIP equals base; nothing implemented'; return 1; }
  if git -C "$TX" merge-base --is-ancestor "$tip" "$base"; then
    if [ -n "$task_base" ]; then git -C "$TX" diff --quiet "$task_base" "$tip" && { RM_REASON='The task has no diff against its base'; return 1; }
    elif git -C "$TX" rev-list --first-parent "$base" | grep -qx "$tip"; then RM_REASON="The branch tip is a commit $BASE passed through, not task work"; return 1; fi
    RM_PROOF=ancestry; return 0
  fi
  git -C "$TX" log --no-merges --no-renames --name-only --format= -z "$tip" --not "$base" > "$TXROOT/outside-paths" || { RM_REASON='Could not read the task branch'; return 1; }
  sort -zu "$TXROOT/outside-paths" > "$TXROOT/outside-paths.u" 2>/dev/null || cp "$TXROOT/outside-paths" "$TXROOT/outside-paths.u"
  while IFS= read -r -d '' path; do
    [ -n "$path" ] || continue
    n=$((n + 1))
    a=$(git -C "$TX" ls-tree "$tip" -- "$path" | cut -f 1); b=$(git -C "$TX" ls-tree "$base" -- "$path" | cut -f 1)
    [ "$a" = "$b" ] || { RM_REASON="$path is not on $BASE as the task branch has it: the work did not land (or $BASE changed it again; merge it with uak merge or record it as a human)"; return 1; }
  done < "$TXROOT/outside-paths.u"
  [ "$n" -gt 0 ] || { RM_REASON='The task branch has no commits of its own to find on the base'; return 1; }
  RM_PROOF="outside:content:$n"
}
'''

# Reads "WHICH TIP BASE TASK-BASE TOOL ARG NTH HOW" lines (the last four say what breaks, "-" nothing; "_" in ARG is a blank) and answers "rc, proof,
# reason, how many calls of the tool that was to break", each ended by a NUL. PATH gets the stand-ins only
# around the check itself. Written to a file: the shell options are those of `uak` (set -u, pipefail).
DRIVER = r'''
set -u; set -o pipefail
ulimit -t 100 2>/dev/null || :  # the last bound: this shell dies of its own CPU time even if whoever started it is gone
ulimit -f 200000 2>/dev/null || :  # and no file it writes passes some 200 MB: /dev/full read as a list has no end
. "$LIB/review-merge.sh"
. "$OLD_FN"
field() { printf '%s\n' "$TASK_BASE"; }
RECORD=unused BASE=main
export UAK_BREAK UAK_BREAK_ARG UAK_BREAK_AT UAK_BREAK_HOW
while read -r which tip base TASK_BASE UAK_BREAK UAK_BREAK_ARG UAK_BREAK_AT UAK_BREAK_HOW; do
  [ "$UAK_BREAK_ARG" != - ] || UAK_BREAK_ARG=
  UAK_BREAK_ARG=${UAK_BREAK_ARG/_/ }
  : > "$COUNTS/broken"
  git -C "$TX" update-ref refs/uak/base "$base" || exit 9
  clean=$PATH; [ -z "${SHIMS:-}" ] || PATH=$SHIMS:$PATH; hash -r
  "$which" "$tip"; rc=$?
  PATH=$clean; hash -r
  reached=0; while read -r _; do reached=$((reached + 1)); done < "$COUNTS/broken"
  printf '%s\0%s\0%s\0%s\0' "$rc" "$RM_PROOF" "$RM_REASON" "$reached"
done < "$CASES" > "$ANSWERS"
'''

# A stand-in: counts its call, then runs the real tool, or on call number UAK_BREAK_AT of the tool UAK_BREAK (whose arguments
# hold UAK_BREAK_ARG) dies at once with nothing said ("die"), says the first bytes and is killed ("cut"), or says the first
# bytes and ends well ("short": a tool that does not report a failed write). "text" is for awk alone: it reads both its files as
# the awk of Git for Windows does, without the carriage return that ends a line. "locale" is for sort alone: unless LC_ALL is C it
# writes the byte \xe9 that is no UTF-8 as the two bytes of that letter, as the sort of macOS does, and loses the second of two
# names that weigh the same, as the one of glibc does with two Korean syllables.
SHIM = r'''#!/usr/bin/env bash
echo x >> "$COUNTS/@TOOL@"
case "+${UAK_BREAK:-}+" in *"+@TOOL@+"*)
  case " $* " in *"${UAK_BREAK_ARG:-}"*)
    echo x >> "$COUNTS/broken"
    calls=0; while read -r _; do calls=$((calls + 1)); done < "$COUNTS/broken"  # not grep: it may be the tool that breaks
    if [ "$UAK_BREAK" = sort+cp ] || [ "$calls" = "$UAK_BREAK_AT" ]; then
      [ "$UAK_BREAK_HOW" != die ] || exit 128
      if [ "$UAK_BREAK_HOW" = text ]; then
        sed $'s/\r$//' "$RM_TWIN" > "$RM_TWIN.text"; export RM_TWIN="$RM_TWIN.text"
        sed $'s/\r$//' | "@REAL@" "$@"; exit $?
      fi
      if [ "$UAK_BREAK_HOW" = locale ]; then
        [ "${LC_ALL:-}" != C ] || exec "@REAL@" "$@"
        export LC_ALL=C; set -o pipefail
        "@REAL@" "$@" | tr '\000' '\n' | sed $'s/\xe9\\([^\x80-\xbf]\\)/\xc3\xa9\\1/g\n/^\xed\x95\x9c/d' | tr '\n' '\000'; exit $?
      fi
      "@REAL@" "$@" | head -c 5
      [ "$UAK_BREAK_HOW" != short ] || exit 0
      kill -9 $$
    fi;;
  esac;;
esac
exec "@REAL@" "$@"
'''
TOOLS = ("git", "sort", "cp", "cat", "tr", "awk", "cut", "grep", "tail")


def bounded(command, env, seconds):
    """Runs the driver in a group of its own and kills the whole group however this ends: the end of the command, the bound,
    an exception or a SIGTERM (main turns it into SystemExit). Why: the loop of main never ends when its list is /dev/full,
    which reads as NULs for ever, and a run cut by `timeout` left that shell at 85 % of a core."""
    with tempfile.TemporaryFile() as err:
        kw = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if WINDOWS else {"start_new_session": True}
        proc = subprocess.Popen(command, env=env, stdin=subprocess.DEVNULL, stdout=err, stderr=err, **kw)
        try:
            code = proc.wait(timeout=seconds)
        except subprocess.TimeoutExpired:
            raise Failure("the check did not end in %d s" % seconds)
        finally:
            if WINDOWS:
                if proc.poll() is None:
                    subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True)
            else:
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except OSError:
                    pass  # the usual end: nobody is left in the group
            proc.wait()
        err.seek(0)
        return code, err.read().decode("utf-8", "replace")


def quoted(path):
    return b'"' + b"".join(b"\\%03o" % c for c in path) + b'"'


class Repo:
    """Commits given as whole trees: {path bytes: (mode, content bytes)}; a submodule's content is its commit id."""

    def __init__(self, r, name):
        self.r, self.dir, self.stream, self.marks = r, r.scratch / name, [], 0
        self.side = r.scratch / (name + "-side")
        self.side.mkdir()
        r.run([r.git, "init", "-q", "--bare", str(self.dir)])

    def commit(self, tree, *parents):
        self.marks += 1
        out = [b"commit refs/heads/c%d\nmark :%d\ncommitter T <t@t> %d +0000\ndata 1\nm\n" % (self.marks, self.marks, 1700000000 + self.marks)]
        out += [b"%s :%d\n" % (b"merge" if i else b"from", p) for i, p in enumerate(parents)]
        out.append(b"deleteall\n")
        for path, (mode, content) in sorted(tree.items()):
            if mode == MODULE:
                out.append(b"M 160000 %s %s\n" % (content, quoted(path)))
            else:
                out.append(b"M %s inline %s\ndata %d\n%s\n" % (mode.encode(), quoted(path), len(content), content))
        self.stream.append(b"".join(out))
        return self.marks

    def write(self):
        marks = self.side / "marks"
        # Git for Windows refuses names Windows cannot hold (a newline, a colon, a last blank) while core.protectNTFS is on, its
        # default. It is off for this one command: these repositories are bare, and the check then reads them under the default.
        done = subprocess.run([self.r.git, "-c", "core.protectNTFS=false", "-C", str(self.dir), "fast-import", "--quiet", "--force", "--export-marks=" + marks.as_posix()],
                              input=b"".join(self.stream), env=self.r.env, capture_output=True)
        expect(done.returncode == 0, "fast-import: " + done.stderr.decode("utf-8", "replace")[-800:])
        self.sha = {int(m[1:]): s for m, s in (line.split() for line in marks.read_text().splitlines())}
        return self

    def shims(self):
        d = self.side / "shims"
        if not d.is_dir():
            d.mkdir()
            for tool in TOOLS:
                (d / tool).write_bytes(SHIM.replace("@TOOL@", tool).encode())
            self.r.run([self.r.bash, "-c", 'cd "$1" || exit 1; shift; for t; do real=$(type -P "$t") || exit 1; sed "s|@REAL@|$real|g" "$t" > "$t.n" && '
                        'cat "$t.n" > "$t" && rm "$t.n" && chmod +x "$t" || exit 1; done', "_", d.as_posix(), *TOOLS])
        return self.r.run([self.r.bash, "-c", 'cd "$1" && pwd', "_", d.as_posix()]).stdout.strip()

    def ask(self, cases, shims=False, txroot=None, breaks=None, seconds=180 if WINDOWS else 90, locale=None):
        """cases: (which, tip mark, base mark, task-base sha or "-"); the answers as (rc, proof, reason bytes).
        breaks: for each case (tool, argument, call number, "die", "cut", "short", "text" or "locale"); self.reached then says how many calls matched."""
        side = self.side
        counts = side / "counts"
        counts.mkdir(exist_ok=True)
        for old in counts.iterdir():
            old.unlink()
        (side / "old.sh").write_bytes(OLD.encode())
        (side / "driver.sh").write_bytes(DRIVER.encode())
        (side / "cases").write_bytes(b"".join(("%s %s %s %s %s %s %s %s\n" % (w, self.sha[t], self.sha[b], k, tool, arg or "-", nth, how)).encode()
                                              for (w, t, b, k), (tool, arg, nth, how) in zip(cases, breaks or [("-", "", 0, "-")] * len(cases))))
        root = txroot or side / "txroot"
        root.mkdir(exist_ok=True)
        full = {"LIB": (self.r.package / ".uak/bin/lib").as_posix(), "OLD_FN": (side / "old.sh").as_posix(), "TX": self.dir.as_posix(),
                "TXROOT": root.as_posix(), "CASES": (side / "cases").as_posix(), "ANSWERS": (side / "answers").as_posix(),
                "COUNTS": counts.as_posix(), "SHIMS": self.shims() if shims else ""}
        if locale:
            full["LC_ALL"] = locale
        code, said = bounded([self.r.bash, (side / "driver.sh").as_posix()], dict(self.r.env, **full), seconds)
        parts = (side / "answers").read_bytes().split(b"\0")[:-1]
        expect(code == 0 and len(parts) == 4 * len(cases), "the driver: rc %d, %d answers of %d: %s"
               % (code, len(parts) // 4, len(cases), said[-1500:]))
        self.counted = {p.name: len(p.read_text().split()) for p in counts.iterdir() if p.name != "broken"}
        self.reached = [int(n) for n in parts[3::4]]
        return [(int(parts[i]), parts[i + 1].decode(), parts[i + 2]) for i in range(0, len(parts), 4)]


NEW_FN, OLD_FN = "integrated_outside_check", "old_outside_check"


def put(tree, path, entry):
    """Writes or deletes a path; a file takes the place of a directory and the other way round, as Git has it."""
    for other in [p for p in tree if p.startswith(path + b"/") or path.startswith(p + b"/")]:
        if entry is not None:
            del tree[other]
    tree.pop(path, None)
    if entry is not None:
        tree[path] = entry


def at(tree, path):
    if path in tree:
        return tree[path]
    return sorted((p, e) for p, e in tree.items() if p.startswith(path + b"/")) or None


def touched(before, after):
    return {p for p in set(before) | set(after) if before.get(p) != after.get(p)}


ODD = [b"with a blank.txt", b" leading", b"trailing ", b'say "hi".txt', b"it's", b"line\nbreak", b"line\x01break", b"line\x02break", b"\n", b"\x01",
       b"tab\there", b"back\\slash", b"-n", b"*", b"a?c", b"[ab]", "Jos\u00e9 P\u00e9rez.txt".encode(), "\u65e5\u672c/\u8a9e.txt".encode(), b"latin\xe9.txt",
       b"a=b", b"=end", b"$(x)", b"%s%d", b"100644 blob x", b"1e3", b"1000", b"dir/line\nbreak/x", b"\r", b"a/ /b"]
START = {b"src/one.txt": (FILE, b"one\n"), b"src/two.txt": (FILE, b"two\n"), b"src/deep/er/x": (EXEC, b"x\n"), b"run.sh": (FILE, b"#!/bin/sh\n"),
         b"link": (LINK, b"src/one.txt"), b"vendor/lib": (MODULE, b"1" * 40), b"logo.bin": (FILE, bytes(range(256))), b"README": (FILE, b"read\n"),
         b"src.txt": (FILE, b"sorts before src/\n"), "docs/a\u00f1o nuevo.md".encode(): (FILE, b"n\n"), b'q"uote': (FILE, b"q\n"), b"new\nline": (FILE, b"l\n"),
         b"new\x01line": (FILE, b"one byte apart\n")}


def edit(rng, tree, kind):
    """One change of the kind asked, in place."""
    files = sorted(p for p in tree if tree[p][0] in (FILE, EXEC))
    pick = rng.choice(files)
    fresh = lambda: b"v%d\n" % rng.randrange(10 ** 9)  # noqa: E731
    if kind == "added":
        put(tree, rng.choice([b"src/new.txt", b"src/deep/n", b"brand/new/dir/f"]), (FILE, fresh()))
    elif kind == "odd name":
        for name in rng.sample(ODD, 4):
            put(tree, name, (FILE, fresh()))
    elif kind == "changed":
        put(tree, pick, (tree[pick][0], fresh()))
    elif kind == "deleted":
        put(tree, pick, None)
    elif kind == "renamed":
        entry = tree[pick]
        put(tree, pick, None)
        put(tree, b"moved/" + pick, entry)
    elif kind == "mode":
        put(tree, pick, (EXEC if tree[pick][0] == FILE else FILE, tree[pick][1]))
    elif kind == "binary":
        put(tree, b"logo.bin", (FILE, bytes(rng.randrange(256) for _ in range(300))))
    elif kind == "submodule":
        put(tree, rng.choice([b"vendor/lib", b"vendor/other"]), (MODULE, b"%040x" % rng.randrange(16 ** 40)))
    elif kind == "link":
        put(tree, rng.choice([b"link", b"src/one.txt"]), (LINK, fresh().strip()))
    elif kind == "file to directory":
        put(tree, b"README", None)
        put(tree, b"README/inside", (FILE, fresh()))
    elif kind == "directory to file":
        put(tree, b"src", (FILE, fresh()))
    elif kind == "added then deleted":
        put(tree, b"scratch.txt", (FILE, fresh()))
    elif kind != "empty":
        raise AssertionError(kind)


KINDS = ("added", "odd name", "changed", "deleted", "renamed", "mode", "binary", "submodule", "link", "file to directory", "directory to file",
         "added then deleted", "empty")
AFTER = ("landed", "changed again", "one path left out", "mode lost", "landed, others moved on", "not landed", "base merged in")


def squash(repo, root, i):
    """One task branch and one base from the commit root: (label, tip, base, own paths, tip tree, base tree)."""
    rng = random.Random(405000 + i)
    kind, after = KINDS[i % len(KINDS)], AFTER[(i // 2) % len(AFTER)]
    tip_tree, tip, base_tree, base, own = dict(START), root, dict(START), root, set()
    kinds = [kind] + ([] if kind == "empty" else rng.sample(KINDS, rng.randrange(3)))
    if kind == "added then deleted":
        kinds = [kind, "scratch away"] + kinds[1:]
    for step, k in enumerate(kinds):
        before = dict(tip_tree)
        if k == "scratch away":
            put(tip_tree, b"scratch.txt", None)
        else:
            edit(rng, tip_tree, k)
        own |= touched(before, tip_tree)
        tip = repo.commit(tip_tree, tip)
        if step == 0 and after == "base merged in":
            put(base_tree, b"other/of base", (FILE, b"base %d\n" % i))
            base = repo.commit(base_tree, base)
            put(tip_tree, b"other/of base", (FILE, b"base %d\n" % i))
            tip = repo.commit(tip_tree, tip, base)
    if after != "not landed":
        left = set(own)
        if after == "one path left out" and own:
            left.discard(rng.choice(sorted(own)))
        for p in sorted(left):
            if p not in tip_tree:
                put(base_tree, p, None)
        for p in sorted(left):
            if p in tip_tree:
                put(base_tree, p, tip_tree[p])
        if after == "mode lost":
            for p in sorted(own):
                if base_tree.get(p, ("",))[0] == EXEC:
                    base_tree[p] = (FILE, base_tree[p][1])
        base = repo.commit(base_tree, base)
        if after == "changed again" and own:
            put(base_tree, rng.choice(sorted(own)), (FILE, b"changed on the base after the merge\n"))
            base = repo.commit(base_tree, base)
    if after in ("landed, others moved on", "not landed"):
        put(base_tree, b"unrelated \xc3\xb1.txt", (FILE, b"u%d\n" % i))
        base = repo.commit(base_tree, base)
    return "%d %s/%s" % (i, "+".join(kinds), after), tip, base, own, tip_tree, base_tree


def generated_squashes_get_the_answer_of_the_old_loop(r):
    repo = Repo(r, "squashes")
    root = repo.commit(START)
    made = [squash(repo, root, i) for i in range(SQUASHES)]
    repo.write()
    # Both in the C locale: a no names the first path that differs, and main's loop sorts by the locale (see the_locale_changes_no_name).
    new = repo.ask([(NEW_FN, tip, base, "-") for _, tip, base, *_ in made], locale="C")
    # Windows: the old loop hands each name to git as an argument, which is re-encoded there; the dictionaries still judge.
    old = new if WINDOWS else repo.ask([(OLD_FN, tip, base, "-") for _, tip, base, *_ in made], locale="C")
    bad, yes = [], 0
    for (label, _, _, own, tip_tree, base_tree), n, o in zip(made, new, old):
        differ = {p for p in own if at(tip_tree, p) != at(base_tree, p)}
        if not own:
            right = n[0] == 1 and n[2] == b"The task branch has no commits of its own to find on the base"
        elif differ:
            right = n[0] == 1 and n[1] == "" and any(n[2].startswith(p + b" is not on main as the task branch has it: ") for p in differ)
        else:
            right = n == (0, "outside:content:%d" % len(own), b"")
            yes += 1
        if n != o or not right:
            bad.append("%s: new %r, old %r, %d own paths, differing %r" % (label, n, o, len(own), sorted(differ)[:3]))
    expect(not bad, "%d of %d squashes:\n%s" % (len(bad), len(made), "\n".join(bad[:12])))
    expect(20 < yes * 100 // len(made) < 80, "the squashes are of both kinds: %d of %d landed" % (yes, len(made)))
    return "%d squashes, %d landed%s" % (len(made), yes, ", the old loop not run on Windows" if WINDOWS else ", the old loop and the trees agree")


def outside_check_starts_a_fixed_number_of_git_processes(r):
    repo, sizes, pairs = Repo(r, "sizes"), (1, 10, 200, 500, 2000), {}
    root = repo.commit(START)
    for n in sizes:
        tree = dict(START)
        tree.update({b"many/d%d/f %d.txt" % (i % 40, i): (FILE, b"%d\n" % i) for i in range(n)})
        moved = dict(tree)
        moved[b"later"] = (FILE, b"later\n")
        pairs[n] = (repo.commit(tree, root), repo.commit(moved, repo.commit(tree, root)))
    repo.write()

    def count(which, n):
        got = repo.ask([(which, *pairs[n], "-")], shims=True)[0]
        expect(got == (0, "outside:content:%d" % n, b""), "%s, %d paths: %r" % (which, n, got))
        return repo.counted.get("git", 0), sum(repo.counted.values())
    new = {}
    for n in sizes:
        new[n] = count(NEW_FN, n)
        expect(new[n][0] <= 6, "%d git processes for %d paths, at most 6 for any number of them: %s" % (new[n][0], n, new))
    old = {n: count(OLD_FN, n) for n in ((1,) if WINDOWS else (10, 200))}
    expect(all(g == 3 + 2 * n for n, (g, _) in old.items()), "the stand-in counts the old loop, two git a path: %s" % old)
    expect(len({g for g, _ in new.values()}) == 1, "the git processes grow with the paths: %s" % {n: g for n, (g, _) in new.items()})
    expect(len({a for _, a in new.values()}) == 1, "the processes of the other tools grow with the paths: %s" % {n: a for n, (_, a) in new.items()})
    return "%d git and %d processes in all for %s paths; the old loop %s" % (
        *new[1], ", ".join(map(str, sizes)), ", ".join("%d and %d for %d" % (g, a, n) for n, (g, a) in old.items()))


def odd_path_names_are_compared(r):
    """Each odd name alone: landed is a yes, missing on the base is a no that names it byte for byte, and a base that has only
    the name one byte apart (a newline against \\001) is a no too."""
    names = ODD + [b":x", b":!x", b":(exclude)x", b":^x", b"end", b"tip/base"]
    repo, cases, want = Repo(r, "names"), [], []
    root = repo.commit(START)
    moved = dict(START)
    moved[b"unrelated"] = (FILE, b"u\n")
    other = repo.commit(moved, root)
    for name in names:
        tree = dict(START)
        put(tree, name, (FILE, b"mine\n"))
        tip, landed = repo.commit(tree, root), repo.commit(tree, root)
        twin = dict(START)
        put(twin, name.replace(b"\n", b"\x01") if b"\n" in name else name.replace(b"\x01", b"\n") if b"\x01" in name else name + b"~", (FILE, b"mine\n"))
        for base, yes in ((landed, True), (other, False), (repo.commit(twin, root), False)):
            if WINDOWS and base == other:
                continue  # some 10 processes a row: there the base with the name one byte apart is the "not landed" of each name
            cases.append((NEW_FN, tip, base, "-"))
            want.append((name, yes))
    repo.write()
    bad = []
    for (name, yes), got in zip(want, repo.ask(cases)):
        if yes and got != (0, "outside:content:1", b"") or not yes and not (got[0] == 1 and got[1] == "" and got[2].startswith(name + b" is not on main as ")):
            bad.append("%r, %s: %r" % (name, "landed" if yes else "not landed", got))
    expect(not bad, "%d of %d:\n%s" % (len(bad), len(want), "\n".join(bad[:12])))
    return "%d names, %d bases each" % (len(names), len(want) // len(names))


def names_one_byte_apart_never_meet(r):
    """Windows, run 51357724423: awk dropped the carriage return before a line end, so `b\\r` could be read as `b`, and a base
    with only `b` as one that has it. Every row runs with this machine's awk and with one that drops it, on every system."""
    repo, cases, want = Repo(r, "apart"), [], []
    root = repo.commit(START)

    def tree(*names):
        return {**START, **{n: (FILE, b"mine\n") for n in names}}

    def row(label, tip, base, answer):
        cases.append((NEW_FN, tip, base, "-"))
        want.append((label, answer))
    for name, twin in ((b"b\r", b"b"), (b"b", b"b\r"), (b"a\rb", b"ab"), (b"b\r", b"b\r\r"), (b"\r", b"\r\r"), (b"x\r\ny", b"x\ny"),
                       (b"dir\r/f", b"dir/f")):
        tip = repo.commit(tree(name), root)
        row("%r landed" % name, tip, repo.commit(tree(name), root), 1)
        row("%r, the base has only %r" % (name, twin), tip, repo.commit(tree(twin), root), name)
    # The two copies the check hands to awk are one to one: a base with every other name of these bytes has not this one.
    marks = [b"\x01", b"\x02", b"\x03", b"\n", b"\r", b"b"]
    every = marks + [a + b for a in marks for b in marks]
    row("all %d names landed" % len(every), repo.commit(tree(*every), root), repo.commit(tree(*every), root), len(every))
    for name in every:
        row("%r against the other %d" % (name, len(every) - 1), repo.commit(tree(name), root), repo.commit(tree(*[n for n in every if n != name]), root), name)
    repo.write()
    bad = []
    for how in ("this awk", "an awk that drops CR"):
        got = repo.ask(cases) if how == "this awk" else repo.ask(cases, shims=True, breaks=[("awk", "", 1, "text")] * len(cases))
        if how != "this awk":
            expect(repo.reached == [1] * len(cases), "the stand-in for awk ran in each row: %s" % repo.reached)
        for (label, answer), g in zip(want, got):
            right = g == (0, "outside:content:%d" % answer, b"") if isinstance(answer, int) else (
                g[0] == 1 and g[1] == "" and g[2].startswith(answer + b" is not on main as the task branch has it: "))
            if not right:
                bad.append("%s, %s: %r" % (how, label, g))
    expect(not bad, "%d of %d:\n%s" % (len(bad), 2 * len(want), "\n".join(bad[:12])))
    return "%d rows, each with two awks" % len(want)


def the_locale_changes_no_name(r):
    """macOS, run 51372180707: sort wrote `latin\\xe9.txt` back as UTF-8. That name is on neither side, and absent on both is a
    match: a false yes. And `sort -u` keeps one of two names that weigh the same: with glibc and en_US.UTF-8, one of the two Korean
    ones. Every row runs with this machine's sort in that locale (C where it is not installed) and with a sort that does both."""
    latin, utf, geul, han = b"latin\xe9.txt", "latin\u00e9.txt".encode(), "\uae00.txt".encode(), "\ud55c.txt".encode()
    repo, cases, want = Repo(r, "locale"), [], []
    root = repo.commit(START)
    for own, there, answer in (((latin,), (latin,), 1), ((latin,), (), latin), ((latin,), (utf,), latin), ((latin, utf), (utf,), latin),
                               ((geul, han), (geul, han), 2), ((geul, han), (geul,), han), ((geul, han), (han,), geul)):
        tip = repo.commit({**START, **{n: (FILE, b"mine\n") for n in own}}, root)
        base = repo.commit({**START, **{n: (FILE, b"mine\n") for n in there}, b"unrelated": (FILE, b"u\n")}, root)
        cases.append((NEW_FN, tip, base, "-"))
        want.append((own, there, answer))
    repo.write()
    bad = []
    for how in ("this sort", "a sort that follows the locale"):
        stand_in = how != "this sort"
        got = repo.ask(cases, shims=stand_in, breaks=[("sort", "", 1, "locale")] * len(cases) if stand_in else None, locale="en_US.UTF-8")
        expect(not stand_in or repo.reached == [1] * len(cases), "the stand-in for sort ran in each row: %s" % repo.reached)
        for (own, there, answer), g in zip(want, got):
            right = g == (0, "outside:content:%d" % answer, b"") if isinstance(answer, int) else (
                g[0] == 1 and g[1] == "" and g[2].startswith(answer + b" is not on main as the task branch has it: "))
            if not right:
                bad.append("%s, own %r, on the base %r: %r" % (how, own, there, g))
    expect(not bad, "%d of %d:\n%s" % (len(bad), 2 * len(want), "\n".join(bad)))
    return "%d rows, each with two sorts" % len(want)


def one_answer(r, name, tip_tree, base_tree, middle=None):
    repo = Repo(r, name)
    root = repo.commit(START)
    tip = repo.commit(tip_tree, repo.commit(middle, root) if middle else root)
    base = repo.commit(base_tree, root)
    return repo.write().ask([(NEW_FN, tip, base, "-")])[0]


def a_mode_change_is_not_on_the_base(r):
    mine, base = dict(START), dict(START)
    mine[b"run.sh"] = (EXEC, START[b"run.sh"][1])
    base[b"unrelated"] = (FILE, b"u\n")
    got = one_answer(r, "mode", mine, base)
    expect(got[0] == 1 and got[1] == "" and got[2].startswith(b"run.sh is not on main as the task branch has it: the work did not land"), "mode only: %r" % (got,))
    base[b"run.sh"] = mine[b"run.sh"]
    got = one_answer(r, "mode-landed", mine, base)
    expect(got == (0, "outside:content:1", b""), "the mode landed: %r" % (got,))
    # A link and a file of the same bytes are one object: only the mode tells them apart.
    mine, base = dict(START), dict(START)
    mine[b"link"], base[b"unrelated"] = (FILE, START[b"link"][1]), (FILE, b"u\n")
    got = one_answer(r, "link", mine, base)
    expect(got[0] == 1 and got[2].startswith(b"link is not on main as "), "a link made a file: %r" % (got,))
    return "mode alone, a landed mode, a link made a file"


def a_path_absent_on_both_sides_matches(r):
    middle, mine, base = dict(START), dict(START), dict(START)
    middle[b"scratch.txt"] = (FILE, b"s\n")
    del mine[b"src/two.txt"], base[b"src/two.txt"]
    got = one_answer(r, "absent", mine, base, middle)
    expect(got == (0, "outside:content:2", b""), "added and deleted on the branch, and deleted on both: %r" % (got,))
    base[b"scratch.txt"] = (FILE, b"s\n")
    got = one_answer(r, "absent-one", mine, base, middle)
    expect(got[0] == 1 and got[2].startswith(b"scratch.txt is not on main as "), "absent on the branch alone: %r" % (got,))
    return "absent on both is a match, on one is not"


GONE = "f0" * 20  # a Task-Base that is no object here: the base was rewritten after the claim


def refused(got):
    return got[0] != 0 and got[1] == "" and got[2] != b"" and b" is not on main as " not in got[2] and b"no commits of its own" not in got[2] and b"is a commit main passed through" not in got[2]


def a_failure_of_git_or_a_tool_is_a_no_with_its_reason(r):
    repo = Repo(r, "broken")
    root = repo.commit(START)
    tree, moved = dict(START), dict(START)
    tree[b"src/new.txt"], moved[b"unrelated"] = (FILE, b"mine\n"), (FILE, b"u\n")
    tip, landed, missing = repo.commit(tree, root), repo.commit(tree, root), repo.commit(moved, root)
    onto = repo.commit(moved, tip)          # tip is in the history of this base
    side = repo.commit(tree, root)          # and of this one, by its second parent: rev-list has to be read whole
    merged = repo.commit(tree, root, side)
    repo.write()
    task_base = repo.sha[root]
    expect([a[0] for a in repo.ask([(NEW_FN, tip, landed, "-"), (NEW_FN, tip, missing, "-"), (NEW_FN, tip, onto, task_base), (NEW_FN, tip, onto, "-"),
                                    (NEW_FN, side, merged, "-")])] == [0, 1, 0, 1, 0], "with nothing broken: yes, no, yes, no, yes")
    content = [("landed", tip, landed, "-"), ("not landed", tip, missing, "-")]
    line = [("passed through", tip, onto, "-"), ("second parent", side, merged, "-"), ("second parent, the task's base gone", side, merged, GONE)]
    table = [("git", "cat-file", 1, content), ("git", "merge-base", 1, content), ("git", "log", 1, content), ("git", "ls-tree", 1, content),
             ("git", "ls-tree", 2, content), ("sort+cp", "", 2, content), ("cat", "", 1, content), ("tr", "", 1, content), ("tr", "", 2, content), ("awk", "", 1, content),
             ("git", "cat-file", 2, [("ancestry", tip, onto, task_base), ("the task's base gone", side, merged, GONE)]),
             ("git", "diff", 1, [("ancestry", tip, onto, task_base)]), ("git", "rev-list", 1, line), ("grep", "", 1, line),
             ("tail", "", 1, line[1:]), ("git", "cat-file_commit", 1, line[1:])]
    runs = [((tool, arg, nth, how), case) for tool, arg, nth, cases in table for how in ("die", "cut", "short") for case in cases
            if how == "die" or arg not in ("cat-file", "merge-base", "diff") and tool != "grep"
            and (how == "cut" or arg not in ("log", "rev-list", "cat-file_commit") and tool not in ("sort+cp", "tail"))]
    # The first three and grep -q say nothing, so there is no output to cut; a history or a path list that is short but ends well has no
    # mark that could tell it from a whole one.
    got = repo.ask([(NEW_FN, *case[1:]) for _, case in runs], shims=True, breaks=[b for b, _ in runs])
    bad = ["%s %s, call %d, %s, %s: %s" % (*b, case[0], "never reached" if n < b[2] else repr(g))
           for (b, case), g, n in zip(runs, got, repo.reached) if n < b[2] or not refused(g)]
    expect(not bad, "%d of %d failures:\n%s" % (len(bad), len(runs), "\n".join(bad)))
    # sort without -z is no failure: the list is used as it came, as before.
    got = [g[0] for g in repo.ask([(NEW_FN, *c[1:]) for c in content], shims=True, breaks=[("sort", "-zu", 1, "die")] * 2)]
    expect(got == [0, 1], "a sort without -z: %s" % got)
    return "%d failures refused" % len(runs)


def a_missing_object_or_a_shallow_clone_is_a_no(r):
    repo = Repo(r, "missing")
    root = repo.commit(START)
    tree = dict(START)
    tree[b"src/new.txt"] = (FILE, b"mine\n")
    moved = dict(tree)
    moved[b"src/later"] = (FILE, b"l\n")
    tip, base = repo.commit(tree, root), repo.commit(moved, root)
    onto = repo.commit(moved, tip)
    repo.write()
    # Shallow first, while the repository is whole: the base's commit and the tip's, the task's base not. The tip is on the
    # base's own line: work that was fast-forwarded and a point the base passed through look the same, so it is a no.
    small = Repo(r, "shallow")
    r.run([r.git, "-C", str(small.dir), "fetch", "-q", "--depth", "2", repo.dir.resolve().as_uri(), "refs/heads/c%d:refs/heads/in" % onto])
    small.sha = {1: repo.sha[tip], 2: repo.sha[onto]}
    got = small.ask([(NEW_FN, 1, 2, repo.sha[root])])[0]
    expect(refused(got), "a shallow clone without the task's base: %r" % (got,))
    # The base's own copy of src/: a loose object, as fast-import leaves so few.
    tree_id = r.g(repo.dir, "rev-parse", repo.sha[base] + ":src").stdout.strip()
    loose = repo.dir / "objects" / tree_id[:2] / tree_id[2:]
    expect(loose.is_file(), "the fixture's objects are loose")
    os.chmod(str(loose), 0o644)
    loose.unlink()
    got = repo.ask([(NEW_FN, tip, base, "-")])[0]
    expect(refused(got), "a directory of the base is missing: %r" % (got,))
    return "shallow clone, missing tree"


def a_full_disk_is_a_no(r):
    if not os.path.exists("/dev/full"):
        return "skipped: this system has no /dev/full"
    repo = Repo(r, "full")
    root = repo.commit(START)
    tree, moved = dict(START), dict(START)
    tree[b"src/new.txt"], moved[b"unrelated"] = (FILE, b"mine\n"), (FILE, b"u\n")
    tip, missing, landed = repo.commit(tree, root), repo.commit(moved, root), repo.commit(tree, root)
    merged = repo.commit(tree, root, tip)  # in the history by its second parent: the whole first line is read
    repo.write()
    seen = repo.side / "txroot"
    repo.ask([(NEW_FN, tip, landed, "-"), (NEW_FN, tip, merged, "-")])
    names = sorted(p.name for p in seen.iterdir())
    bad = []
    for name in names:
        full = repo.side / ("full-" + name)
        full.mkdir()
        (full / name).symlink_to("/dev/full")
        cases = [(NEW_FN, tip, merged, "-")] if "history" in name else [(NEW_FN, tip, landed, "-"), (NEW_FN, tip, missing, "-")]
        try:
            answers = repo.ask(cases, txroot=full, seconds=10)
            if (full / name).is_symlink():  # the cp of BusyBox puts a real file in its place: nothing was full then
                bad += ["%s: %r" % (name, got) for got in answers if not refused(got)]
        except Failure as exc:  # a full disk is a no within seconds, never a loop
            bad.append("%s: %s" % (name, exc))
    expect(not bad and len(names) >= 3, "a full disk for each file the check writes (%s):\n%s" % (", ".join(names), "\n".join(bad)))
    return "each of %s" % ", ".join(names)


def a_task_base_that_is_gone_counts_as_none(r):
    """The base was rewritten and the branch rebased onto it: the recorded Task-Base is in neither history."""
    repo = Repo(r, "gone")
    root = repo.commit(START)
    tree, moved = dict(START), dict(START)
    tree[b"src/new.txt"], moved[b"unrelated"] = (FILE, b"mine\n"), (FILE, b"u\n")
    both = dict(tree)
    both[b"unrelated"] = (FILE, b"u\n")
    tip, other = repo.commit(tree, root), repo.commit(moved, root)
    merged, squashed = repo.commit(both, other, tip), repo.commit(both, other)
    far = other
    for i in range(6):
        far = repo.commit(moved, far)
    long_side = tip
    for i in range(6):
        long_side = repo.commit(tree, long_side)
    long_merge = repo.commit(both, other, long_side)
    # A task claimed on `point`, with no work; another branch of that point is merged after five more commits of the base.
    point = repo.commit(moved, root)
    main = point
    for i in range(5):
        main = repo.commit(moved, main)
    main = repo.commit(both, main, repo.commit(tree, point))
    repo.write()
    table = [("merged with a merge commit", tip, merged, 0, "ancestry", b""),
             ("only a point the base passed through", other, far, 1, "", b"on the line of commits of main itself"),
             ("squashed", tip, squashed, 0, "outside:content:1", b""),
             ("not landed", tip, far, 1, "", b"src/new.txt is not on main as "),
             ("no work, another branch of the same point merged", point, main, 1, "", b"on the line of commits of main itself")]
    got = repo.ask([(NEW_FN, t, b, GONE) for _, t, b, *_ in table])
    bad = ["%s: %r" % (row[0], g) for row, g in zip(table, got) if g[:2] != row[3:5] or row[5] not in g[2] or bool(g[2]) != bool(row[5])]
    # A shallow clone: the first line of the base is cut before the point, which is reached through the other branch.
    cut = Repo(r, "gone-cut")
    r.run([r.git, "-C", str(cut.dir), "fetch", "-q", "--depth", "3", repo.dir.resolve().as_uri(), "refs/heads/c%d:refs/heads/in" % main])
    cut.sha = {1: repo.sha[point], 2: repo.sha[main]}
    r.g(cut.dir, "merge-base", "--is-ancestor", cut.sha[1], cut.sha[2])
    for base, g in zip((GONE, "-"), cut.ask([(NEW_FN, 1, 2, GONE), (NEW_FN, 1, 2, "-")])):
        if not refused(g) or b"history of main is cut" not in g[2]:
            bad.append("a cut history, no work landed, Task-Base %s: %r" % (base, g))
    # Shallow too, but the cut is on the branch: the base's own line is whole and does not hold the tip.
    whole = Repo(r, "gone-whole")
    r.run([r.git, "-C", str(whole.dir), "fetch", "-q", "--depth", "4", repo.dir.resolve().as_uri(), "refs/heads/c%d:refs/heads/in" % long_merge])
    whole.sha = {1: repo.sha[long_side], 2: repo.sha[long_merge]}
    expect((whole.dir / "shallow").is_file(), "the fixture is shallow")
    g = whole.ask([(NEW_FN, 1, 2, GONE)])[0]
    if g != (0, "ancestry", b""):
        bad.append("a cut on the branch's side, merged: %r" % (g,))
    expect(not bad, "\n".join(bad))
    return "%d states, and two shallow clones" % len(table)


def a_rewritten_base_is_recorded_end_to_end(r):
    """`uak integrate` of a branch rebased onto a rewritten base and merged with a merge commit, as main records it."""
    if WINDOWS:
        return "skipped: no line of it is Windows' own, and the states run above; two fixtures cost some 40 s there"
    for state in ("REVIEW", "CLAIMED"):
        f = fx(r, "rewritten-" + state.lower())
        if state == "REVIEW":
            approve(r, f, "HACK-001", task_in_review(r, f))
        else:
            claimed_with_pushed_work(r, f, "the work\n", "more\n")
        w, branch, env = f.worktrees[0], f.branches[0], {"UAK_DIRECT_MAIN": "1"}
        old = r.g(w, "merge-base", "HEAD", "origin/main").stdout.strip()
        expect("Task-Base: " + old in record(f, "HACK-001"), "the record's Task-Base is the old base: " + record(f, "HACK-001"))
        seed_pull(r, f)
        seed(r, f, "commit", "-q", "--amend", "-m", "the base, rewritten")
        r.run([r.git, "push", "-q", "-f", "origin", "main"], cwd=f.seed, env=env)
        r.g(w, "fetch", "-q", "origin")
        r.g(w, "rebase", "-q", "--onto", "origin/main", old)
        r.g(w, "push", "-q", "-f", "origin", branch)
        commit_file(r, f.seed, "docs/other.txt", "other\n", "other work")
        seed(r, f, "fetch", "-q", "origin")
        seed(r, f, "merge", "-q", "--no-ff", "-m", "PR 1", "origin/" + branch)
        r.run([r.git, "push", "-q", "origin", "main"], cwd=f.seed, env=env)
        out = integrate(f, agent=1 if state == "REVIEW" else 0)
        rec = record(f, "HACK-001")
        expect(out.returncode == 0 and "State: INTEGRATED" in rec and "Integration-Proof: ancestry" in rec and "Unreviewed: yes" in rec
               and ("Approval: agent-2@" if state == "REVIEW" else "Approval: none") in rec,
               "%s: rc %d %s\n%s" % (state, out.returncode, (out.stdout + out.stderr)[-700:], rec))
    return "REVIEW with an older approval, CLAIMED by its owner"


TESTS = [outside_check_starts_a_fixed_number_of_git_processes, generated_squashes_get_the_answer_of_the_old_loop, odd_path_names_are_compared,
         names_one_byte_apart_never_meet, the_locale_changes_no_name, a_mode_change_is_not_on_the_base, a_path_absent_on_both_sides_matches, a_failure_of_git_or_a_tool_is_a_no_with_its_reason,
         a_missing_object_or_a_shallow_clone_is_a_no, a_full_disk_is_a_no,
         a_task_base_that_is_gone_counts_as_none, a_rewritten_base_is_recorded_end_to_end]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))  # so that `finally` runs: see bounded
    failed = passed = 0
    with tempfile.TemporaryDirectory(prefix="uak-outside-cost-") as tmp:
        runner = Runner(args.package.resolve(), Path(tmp), resolve_binary("bash"), resolve_binary("git"))
        for test in TESTS:
            if args.case and test.__name__ not in args.case:
                continue
            started = time.monotonic()
            try:
                note = test(runner)
                passed += 1
                print("PASS %s (%s, %.2fs)" % (test.__name__, note, time.monotonic() - started), flush=True)
            except Exception as exc:  # noqa: BLE001
                failed += 1
                print("FAIL %s (%s, %.2fs)" % (test.__name__, str(exc)[:6000], time.monotonic() - started), flush=True)
    print("INTEGRATE_OUTSIDE_COST_RESULT %s passed=%d failed=%d" % ("FAIL" if failed else "PASS", passed, failed))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
