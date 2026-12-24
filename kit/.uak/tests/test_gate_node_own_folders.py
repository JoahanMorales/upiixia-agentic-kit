#!/usr/bin/env python3
"""UAK-486: no command the merge gate runs can reach the checkout's node_modules: the candidate gets folders of its own.
Why (reproduced 2026-12-23, npm 10.8.2, offline): the gate linked the candidate's node_modules to the person's checkout and
then ran the project's smoke there; `npm ci`, which the kit's own recipes put in a smoke, empties node_modules through a
link. The merge was green and the checkout had no packages left.
Every case is a scratch project in this test's own temp dir. The gate's own functions run on it (rm_gate_node, then
rm_run_smoke, rm_run_verify, rm_generated_check or rm_regenerate), npm is a stand-in that empties what the real one empties
(test_gate_node_next.py), and the main checkout and the worktree are compared before and after: every byte, name, mode and link.
Run: python3 kit/.uak/tests/test_gate_node_own_folders.py [--case NAME] [--package DIR]."""
import argparse
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import test_generated_conflict as gc
from test_gate_node_next import CP, LOCK, NEXT, NPM, PLAIN, WINDOWS, Case, pkg, put
from test_hack import Runner, expect, resolve_binary

NPM_LOCK = "package-lock.json"
CI = "npm ci --no-audit --no-fund --loglevel=error < /dev/null"  # the stand-in reads its input to the end

HARNESS = r'''# $1 the engine's .uak/bin, $2 the case's folder (main, wt, tmp/hack.nextgt/candidate), then the steps, in order
UAK_BIN=$1 CASE=$2; shift 2
for l in lib/core.sh uak-coordination lib/config.sh lib/backlog.sh lib/review-merge.sh lib/hints.sh; do . "$UAK_BIN/$l" || exit 9; done
set -u
PATH="$(cygpath -u "$STAND_INS" 2>/dev/null || printf '%s' "$STAND_INS"):$PATH"
TMP_BASE=$CASE/tmp TXROOT=$CASE/tmp/hack.nextgt ROOT=$CASE/wt RM_MAIN=$CASE/main ID=HACK-001 NOW=1 TX= BASE=main
RM_BUILD=$TXROOT/candidate RM_GATE_PATH=$PATH RM_GATE_PORT=9999 RM_REGEN= RM_GEN_HINT= RM_REASON= RM_HELD=no RM_RENEWER=
ledger_end() { :; }
export GATE_PID=$$
trap 'rm_exit_cleanup 143' TERM
: > "$TXROOT/merge-generated"
for step; do
  case "$step" in
    node) rm_gate_node; echo "NODE $?";;
    between) . "$CASE/between.sh";;
    smoke) rm_run_smoke; echo "SMOKE $?"; cat "$TXROOT/gate-smoke.log"; printf 'REASON%s\n' "$(rm_gate_log smoke)";;
    verify) rm_run_verify "$VERIFY"; echo "VERIFY $?"; cat "$TXROOT/gate-verify.log";;
    generated) printf 'gen.txt\t%s\n' "$VERIFY" > "$TXROOT/merge-generated"
      if rm_generated_check; then echo "GENERATED 0"; else echo "GENERATED 1 $RM_REASON"; fi;;
    regen) RM_BASE_TIP=$(git -C "$RM_BUILD" rev-parse main) RM_REVIEWED_TIP=$(git -C "$RM_BUILD" rev-parse task)
      git -C "$RM_BUILD" merge --no-ff --no-commit task > /dev/null 2>&1 || rm_generated_conflict || echo "CONFLICT stays"
      git -C "$RM_BUILD" show main:.uak/PROJECT.md > "$TXROOT/merge-engine-project"
      if rm_regenerate; then echo "REGEN 0"; else echo "REGEN 1 $RM_REASON"; fi;;
    end) cleanup; [ ! -e "$TXROOT" ] && echo "GONE yes" || echo "GONE no";;
  esac
done
'''


def link_dir(target, at):
    """A link to a folder, as npm makes one: a symbolic link, a junction on Windows."""
    at.parent.mkdir(parents=True, exist_ok=True)
    if WINDOWS:
        subprocess.run(["cmd", "/c", "mklink", "/J", str(at), str(target)], check=True, stdout=subprocess.DEVNULL)
    else:
        os.symlink(str(target), str(at))


def where(p):
    """The target of a link or a junction, None for anything else."""
    try:
        return os.readlink(str(p))
    except (OSError, ValueError):
        return None


def tree(root):
    """name -> its link, or its mode and bytes, for everything under root but .git; no link is followed."""
    out, todo = {}, [Path(root)]
    while todo:
        for p in sorted(todo.pop().iterdir()):
            if p.name == ".git":
                continue
            rel, to = p.relative_to(root).as_posix(), where(p)
            if to is not None:
                out[rel] = "link to " + to
            elif p.is_dir():
                out[rel] = "folder %o" % stat.S_IMODE(p.stat().st_mode)
                todo.append(p)
            else:
                out[rel] = ("%o" % stat.S_IMODE(p.stat().st_mode), p.read_bytes() if os.access(str(p), os.R_OK) else "unreadable")
    return out


def entries(root, through=False):
    """Every path under root. os.walk goes down into a junction as into a folder (os.path.islink says no), so on Windows the
    files of a store that a checkout links to counted as the checkout's own. through: go through links and junctions too."""
    out, todo, seen = [], [str(root)], set()
    while todo:
        d = todo.pop()
        real = os.path.realpath(d)
        if real in seen:
            continue
        seen.add(real)
        for n in sorted(os.listdir(d)):
            p = os.path.join(d, n)
            out.append(p)
            if n != ".git" and os.path.isdir(p) and (through or where(p) is None):
                todo.append(p)
    return out


def inside(p, *roots):
    real = os.path.realpath(str(p))
    return any(real == r or real.startswith(r + os.sep) for r in (os.path.realpath(str(x)) for x in roots))


def identity(p):
    s = os.lstat(p)
    return s.st_dev, s.st_ino


class Gate(Case):
    """A Case (test_gate_node_next.py) whose steps are the gate's own, with the project's commands in them."""

    def go(self, *steps, smoke="", verify="", killed=False, **env):
        put(self.build / ".uak/bin/smoke", "set -eu\n" + smoke + "\n")
        put(self.base / "own-harness.sh", HARNESS)
        before = tree(self.main), tree(self.wt)
        out = self.r.run([self.r.bash, (self.base / "own-harness.sh").as_posix(), (self.r.package / ".uak" / "bin").as_posix(),
                          self.base.as_posix(), *steps], cwd=self.base, env=dict(self.env, VERIFY=verify, **env), allowed=None)
        self.out = out.stdout + out.stderr
        log = self.build.parent / "gate-node.log"
        self.log = log.read_text(encoding="utf-8", errors="replace") if log.exists() else ""
        for name, was, now in (("main checkout", before[0], tree(self.main)), ("worktree", before[1], tree(self.wt))):
            expect(was == now, "the %s changed: lost %s, new %s, other %s" % (
                name, sorted(set(was) - set(now)), sorted(set(now) - set(was)), sorted(k for k in was if k in now and was[k] != now[k])))
        expect(killed or out.returncode == 0, "the harness ran: " + self.out[-1500:])
        return self

    def own(self, folder=""):
        """Checks that a node_modules of the candidate is a folder that shares nothing with a checkout."""
        top = self.nm(folder)
        expect(self.real(folder), "%s/node_modules is a folder of the candidate: %s%s" % (folder or ".", self.log, self.out[-600:]))
        theirs = {identity(p) for root in (self.main, self.wt) for p in entries(root) if where(p) is None and not os.path.isdir(p)}
        for p in entries(top):
            expect(not inside(p, self.main, self.wt), "%s leads into a checkout: %s" % (p, os.path.realpath(p)))
            expect(identity(p) not in theirs, p + " is a hard link to a file of a checkout")
        self.write_through(top)

    def write_through(self, top):
        """The same without inodes: a write in every file found from top, through its links too, changes no byte of a checkout.
        A file outside both checkouts and the candidate (a store) is left alone: WHY.md does not promise it."""
        was, kept = (tree(self.main), tree(self.wt)), {}
        for p in entries(top, through=True):
            if os.path.isfile(p) and inside(p, self.build, self.main, self.wt):
                kept.setdefault(os.path.realpath(p), Path(p).read_bytes())
        expect(kept, "files to write in: %s" % top)
        try:
            for p, data in kept.items():
                Path(p).write_bytes(data + b"written by the candidate")
            now = tree(self.main), tree(self.wt)
        finally:
            for p, data in kept.items():
                Path(p).write_bytes(data)
        for a, b in zip(was, now):
            expect(a == b, "a write through %s reached a checkout: %s" % (top, sorted(k for k in a if a[k] != b.get(k))))


THREE = {"": (PLAIN, NPM_LOCK), "web": (PLAIN, NPM_LOCK), "apps/site": (PLAIN, "yarn.lock")}
IN_ALL = "for d in . web apps/site; do (cd $d; test -f node_modules/next/index.js; %s); done" % CI


def a_smoke_that_runs_npm_ci_leaves_the_checkout_whole(r):
    # The packages come from the worktree, from the main checkout, and from a worktree whose node_modules is a link to main's.
    for name, args in (("wt", {}), ("main", {"in_main": True})):
        c = Gate(r, "smoke-" + name, THREE, **args)
        put(c.source / "node_modules/KEEP", "keep\n")
        c.go("node", "smoke", "end", smoke=IN_ALL)
        expect("SMOKE 0" in c.out and len(c.calls()) == 3, name + ": the smoke ran npm ci in each folder: " + c.out)
        expect("GONE yes" in c.out and "rm:" not in c.out, name + ": the gate's end is silent: " + c.out)
    c = Gate(r, "smoke-linked", {"web": (PLAIN, NPM_LOCK)}, bare=("web",))
    put(c.main / "web/node_modules/next/index.js", "main\n")
    link_dir(c.main / "web/node_modules", c.wt / "web/node_modules")
    c.go("node", "smoke", smoke="cd web; test -f node_modules/next/index.js; " + CI)
    expect("SMOKE 0" in c.out, "a checkout whose node_modules is a link: " + c.out)
    # A command that writes in a file in place, or adds one: the copy takes it.
    c = Gate(r, "smoke-writes", {"web": (PLAIN, "pnpm-lock.yaml")})
    c.go("node", "smoke", smoke="echo changed >> web/node_modules/next/index.js; mkdir web/node_modules/.cache")
    expect("SMOKE 0" in c.out and "changed" in (c.nm("web") / "next/index.js").read_text(encoding="utf-8"), "written in the copy: " + c.out)
    # A package that names next and has no npm of the gate's before it: the same.
    c = Gate(r, "smoke-next", {"web": (NEXT, "yarn.lock")}).go("node", "smoke", smoke="cd web; " + CI)
    expect("SMOKE 0" in c.out, "a Next package: " + c.out)
    # The step again (a train): what the smoke left stays; a task that changes the lockfile gets packages for it, not the old ones.
    c = Gate(r, "smoke-train", {"web": (PLAIN, NPM_LOCK)})
    put(c.base / "between.sh", "echo mark > \"$RM_BUILD/web/node_modules/mark\"\n")
    c.go("node", "between", "node")
    expect((c.nm("web") / "mark").is_file() and c.log.count("\n") == 1, "made once for a candidate: " + c.log)
    put(c.base / "between.sh", "echo '{\"lockfileVersion\": 9}' > \"$RM_BUILD/web/package-lock.json\"\n")
    c.go("between", "node")
    expect(not (c.nm("web") / "next/index.js").exists() and (c.nm("web") / "npm-marker").is_file(), "a changed lockfile in a train: " + c.log)
    return smoke_with_the_real_npm(r)


def smoke_with_the_real_npm(r):
    npm = shutil.which("npm")
    if not npm:
        return "stand-in npm; no real npm on this machine"
    c = Gate(r, "smoke-real", {"web": (pkg(), NPM_LOCK)}, scripts={"none": "#!/bin/sh\n"}, npm=False)
    c.env["PATH"] = os.environ["PATH"]
    lock = '{"name": "app", "version": "1.0.0", "lockfileVersion": 3, "requires": true, "packages": {"": {"name": "app", "version": "1.0.0"}}}\n'
    for root in (c.build, c.wt):
        put(root / "web" / NPM_LOCK, lock)
    put(c.wt / "web/node_modules/KEEP", "keep\n")
    c.go("node", "smoke",
         smoke="cd web; test -f node_modules/KEEP; npm ci --offline --no-audit --no-fund < /dev/null; test ! -f node_modules/KEEP",
         npm_config_cache=(c.base / "npm-cache").as_posix(), npm_config_update_notifier="false")
    expect("SMOKE 0" in c.out, "the real npm ran and emptied its own folder: " + c.out)
    return "stand-in npm, and the real one offline"


def a_verify_and_a_generator_leave_it_whole(r):
    for step, word in (("verify", "VERIFY 0"), ("generated", "GENERATED 0")):
        c = Gate(r, "own-" + step, THREE)
        put(c.build / "gen.txt", "same\n")
        put(c.build / ".gitignore", "node_modules/\n.uak/\n")
        gc.commit(r, c.build, {}, "base")
        c.go("node", step, verify=IN_ALL + "; echo same > gen.txt")
        expect(word in c.out and len(c.calls()) == 3, "%s: npm ci ran in each folder: %s" % (step, c.out))
    # The worktree of a regeneration: a folder of its own too, so the candidate's stays for the smoke and the Verify.
    for name, text in (("plain", PLAIN), ("next", NEXT)):
        c = Gate(r, "own-regen-" + name, {"web": (text, "yarn.lock")})
        make = "set -eu\ntest -f web/node_modules/next/index.js\n(cd web; %s)\ncat src/*.txt | LC_ALL=C sort > gen/known.txt\n" % CI
        r.g(c.build, "symbolic-ref", "HEAD", "refs/heads/main")
        gc.commit(r, c.build, {".uak/PROJECT.md": gc.project("Generated: %s = %s" % (gc.GEN, gc.CMD)), "gen/make.sh": make,
                               ".gitignore": "node_modules/\n.uak/bin/\n", "src/a.txt": "a\n", gc.GEN: "a\n"}, "base")
        r.g(c.build, "checkout", "-q", "-b", "task")
        gc.commit(r, c.build, {"src/t.txt": "t\n", gc.GEN: "a\nt\n"}, "task")
        r.g(c.build, "checkout", "-q", "main")
        gc.commit(r, c.build, {"src/m.txt": "m\n", gc.GEN: "a\nm\n"}, "moved")
        r.g(c.build, "checkout", "-q", "--detach", "main")
        c.go("node", "regen")
        expect("REGEN 0" in c.out and len(c.calls()) == 1, name + ": regenerated with its packages: " + c.out + c.log)
        expect((c.nm("web") / "next/index.js").is_file() and not (c.nm("web") / "npm-marker").exists(), name + ": the candidate keeps its packages")
        expect(not (c.build.parent / "regen").exists(), name + ": the worktree is gone")
    return "a Verify, a Generated: command, two regenerations"


def a_workspace_member_is_not_reached(r):
    """The links inside a copied folder: npm links a workspace member and a `file:` package."""
    root = pkg(workspaces=["apps/*"], dependencies={"vite": "8"})
    c = Gate(r, "member", {"": (root, NPM_LOCK), "apps/api": (PLAIN, NPM_LOCK), "apps/web": (PLAIN, "none.txt")})
    store = c.base / "store" / "tool"
    put(store / "index.js", "tool\n")
    put(c.wt / "apps/web/index.js", "the checkout's\n")
    put(c.build / "apps/web/index.js", "the candidate's\n")
    put(c.wt / "local/index.js", "not committed\n")
    nm = c.wt / "node_modules"
    put(nm / ".pnpm/dep/index.js", "dep\n")
    link_dir(c.wt / "apps/api", nm / "api")
    link_dir(c.wt / "apps/web", nm / "@me/web")
    link_dir(c.wt / "local", nm / "local")
    link_dir(nm / ".pnpm/dep", nm / "dep")
    link_dir(store, nm / "tool")
    if not WINDOWS:
        os.symlink("../../apps/web", str(nm / "@me/rel"))
        os.symlink("../next/index.js", str(nm / ".pnpm/up"))
        os.symlink("next/../../../wt/apps/web", str(nm / "round"))
        os.symlink(str(c.wt / "apps/web/index.js"), str(nm / "file"))
        os.symlink("dep", str(nm / "twice"))
        os.symlink(str(c.wt / "gone"), str(nm / "nowhere"))
        os.symlink("../../store/tool", str(nm / "above"))
    c.go("node")
    c.own(); c.own("apps/api")
    mine = c.nm()
    expect((mine / "@me/web/index.js").read_text(encoding="utf-8") == "the candidate's\n", "a member is the candidate's own: " + c.log)
    expect((mine / "dep/index.js").is_file() and (mine / "tool/index.js").is_file(), "links to a store are still found: " + c.log)
    expect(where(mine / "local") is None and not (mine / "local").exists(), "a place the candidate does not have is taken out")
    expect(len([l for l in c.log.splitlines() if "node_modules/local taken out" in l]) == 1, "and the log says so: " + c.log)
    # What the candidate and the worktree both reach, through every link and junction, is the store's file and nothing else.
    both = {identity(p) for p in entries(nm, through=True) if os.path.isfile(p)}
    shared = [p for p in entries(mine, through=True) if os.path.isfile(p) and where(p) is None and identity(p) in both]
    expect(shared and all(inside(p, store) for p in shared), "only the store is shared: %s" % [(p, os.path.realpath(p)) for p in shared])
    was = tree(c.main), tree(c.wt)
    put(mine / "tool/index.js", "written through the candidate\n")
    expect((store / "index.js").read_text(encoding="utf-8") == "written through the candidate\n" and was == (tree(c.main), tree(c.wt)),
           "a write in tool lands in the store, not in a file of a checkout")
    if not WINDOWS:
        for name, to in (("@me/rel", "../../apps/web"), (".pnpm/up", "../next/index.js"), ("twice", "dep")):
            expect(where(mine / name) == to, "%s stays as it is: %s" % (name, where(mine / name)))
        for name in ("round/index.js", "file"):
            expect((mine / name).read_text(encoding="utf-8") == "the candidate's\n", name + " leads into the candidate")
        expect(where(mine / "nowhere") is None and "node_modules/nowhere taken out" in c.log, "a link to nothing in a checkout: " + c.log)
        expect((mine / "above/index.js").is_file(), "a link that climbs out of the checkout is still found")
    # Written through the member's link, then npm ci at the root, which empties every member's folder: only the candidate's.
    c.go("smoke", smoke="echo x > node_modules/api/written; echo x > node_modules/@me/web/index.js; test -d apps/api/node_modules/next; %s; test ! -e apps/api/node_modules/next" % CI)
    expect("SMOKE 0" in c.out and (c.build / "apps/api/written").is_file(), "the smoke worked in the candidate: " + c.out)
    c.go("end")
    expect("GONE yes" in c.out and "rm:" not in c.out and (store / "index.js").is_file(), "the gate's end follows no link: " + c.out)
    return "%d kinds of link; tool, written through, is the store's file and no checkout's" % (5 if WINDOWS else 12)


def no_link_and_no_hard_link_to_a_checkout(r):
    c = Gate(r, "own", dict(THREE, **{"next": (NEXT, "bun.lockb"), "shrink": (PLAIN, "npm-shrinkwrap.json")}))
    if not WINDOWS:  # a store of hard links, as pnpm keeps one: the copy's files are its own
        os.link(str(c.wt / "web/node_modules/next/index.js"), str(c.wt / "web/node_modules/next/same.js"))
    c.go("node")
    for folder in ("", "web", "apps/site", "next", "shrink"):
        c.own(folder)
        expect((c.nm(folder) / "next/index.js").is_file(), folder + ": its packages")
    lines = c.log.splitlines()
    expect(len(lines) == 5 and all(re.fullmatch(r"node: \S*node_modules copied from .+ in \d+ s \(cp [^)]*-RP\)", l) for l in lines), "a line each, with its seconds: %r" % c.log)
    expect(not (c.build.parent / "gate-links").exists(), "nothing is a link of the gate's")
    # The gate ended half way through a copy, by a signal it can answer and by one it cannot.
    if not WINDOWS:
        for sig in ("TERM", "KILL"):
            half = ("#!/usr/bin/env bash\ncase \" $* \" in *' -RP '*) for last; do :; done; \"$REAL_CP\" -RP \"$HALF/.\" \"$last\"; "
                    "kill -%s \"$GATE_PID\"; exit 1;; esac\nexec \"$REAL_CP\" \"$@\"\n" % sig)
            c = Gate(r, "killed-" + sig, {"web": (PLAIN, "yarn.lock")}, scripts={"cp": half})
            c.go("node", "smoke", smoke="echo RAN", killed=True, HALF=(c.wt / "web/node_modules").as_posix())
            expect("RAN" not in c.out and "NODE" not in c.out, sig + ": nothing ran after it: " + c.out)
            expect(sig == "KILL" or not c.build.exists(), sig + ": the gate removed its folders")
    return "5 lockfiles, one line each" + ("" if WINDOWS else ", ended by TERM and by KILL")


def a_failed_copy_leaves_no_link(r):
    red = "echo 'sh: 1: vite: not found'; exit 1"
    rows = [("full", {"cp": CP}, {"CP_FULL": "1"}, "No space left on device")]
    if not WINDOWS and os.geteuid() != 0:
        rows.append(("denied", None, {}, "Permission denied"))
    for name, scripts, env, why in rows:
        c = Gate(r, "failed-" + name, {"web": (PLAIN, NPM_LOCK)}, scripts=scripts)
        shut = c.wt / "web/node_modules/next/index.js"
        if name == "denied":
            shut.chmod(0)
        try:
            c.go("node", "smoke", smoke=red, **env)
        finally:
            shut.chmod(0o644)
        expect(where(c.nm("web")) is None and not c.nm("web").exists(), name + ": neither a link nor half a folder: " + c.log)
        expect(c.log.count("\n") == 1 and c.log.startswith("node: web/node_modules not made") and why in c.log, name + ": one line says why: %r" % c.log)
        expect("REASON: node: web/node_modules not made" in c.out and why in c.out.split("REASON", 1)[1], name + ": the refusal says it: " + c.out)
        expect(not c.calls(), name + ": no npm ci in place of the copy")
        expect("ran-to-the-end" not in c.calls(".cp"), name + ": stopped at the first error")
    if not WINDOWS:  # a link to nowhere that the branch commits is the branch's: never made through, never removed
        c = Gate(r, "failed-dangling", {"web": (PLAIN, "yarn.lock")})
        os.symlink("../../../outside", str(c.nm("web")))
        c.go("node")
        expect(where(c.nm("web")) == "../../../outside" and not (c.build.parent / "outside").exists() and "web/node_modules not made" in c.log, "a committed link: " + c.log)
        # The worktree's folder cannot be read, the main checkout's can.
        if os.geteuid() != 0:
            c = Gate(r, "failed-then-main", {"web": (PLAIN, "yarn.lock")})
            put(c.main / "web/yarn.lock", LOCK)
            put(c.main / "web/node_modules/next/index.js", "main\n")
            shut = c.wt / "web/node_modules/next/index.js"
            shut.chmod(0)
            try:
                c.go("node")
            finally:
                shut.chmod(0o644)
            expect((c.nm("web") / "next/index.js").read_text(encoding="utf-8") == "main\n", "the main checkout's folder: " + c.log)
    return ", ".join(row[0] for row in rows)


def a_same_lockfile_needs_no_network(r):
    c = Gate(r, "offline", THREE)
    c.go("node", "smoke", smoke="for d in . web apps/site; do test -f $d/node_modules/next/index.js; done")
    expect("SMOKE 0" in c.out and not c.calls(), "the packages are found and npm was not called: %s %r" % (c.out, c.calls()))
    # What a copy costs here: 20,000 files of 8 KB (the hand-in quotes this line from the macOS and Windows jobs).
    c = Gate(r, "large", {"web": (PLAIN, "yarn.lock")})
    for d in range(200):
        folder = c.wt / "web/node_modules" / ("p%d" % d)
        folder.mkdir()
        for n in range(100):
            (folder / ("%d.js" % n)).write_bytes(b"x" * 8192)
    put(c.base / "own-harness.sh", HARNESS)
    put(c.build / ".uak/bin/smoke", "")
    started = time.monotonic()
    out = r.run([r.bash, (c.base / "own-harness.sh").as_posix(), (r.package / ".uak" / "bin").as_posix(), c.base.as_posix(), "node"],
                cwd=c.base, env=dict(c.env, VERIFY=""), allowed=None)
    took = time.monotonic() - started
    expect(c.real("web") and sum(len(f) for _, _, f in os.walk(str(c.nm("web")))) == 20001, "every file is there: " + out.stdout + out.stderr)
    how = re.search(r"\(cp .*?\)", (c.build.parent / "gate-node.log").read_text(encoding="utf-8", errors="replace"))
    return "20,000 files, 160 MB in %.1f s %s" % (took, how.group(0) if how else "?")


TESTS = (a_smoke_that_runs_npm_ci_leaves_the_checkout_whole, a_verify_and_a_generator_leave_it_whole, a_workspace_member_is_not_reached,
         no_link_and_no_hard_link_to_a_checkout, a_failed_copy_leaves_no_link, a_same_lockfile_needs_no_network)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    failed = 0
    with tempfile.TemporaryDirectory(prefix="uak-gate-own-") as tmp:
        for n, test in enumerate(TESTS):
            if args.case and test.__name__ not in args.case:
                continue
            scratch = Path(tmp).resolve() / ("case-%d" % n)
            scratch.mkdir()
            r = Runner(args.package.resolve(), scratch, resolve_binary("bash"), resolve_binary("git"))
            started = time.monotonic()
            try:
                print("PASS %s (%s, %.1fs)" % (test.__name__, test(r), time.monotonic() - started), flush=True)
            except Exception as exc:  # noqa: BLE001
                failed += 1
                print("FAIL %s (%s)" % (test.__name__, str(exc)[:3000]), flush=True)
    print("GATE_NODE_OWN_RESULT %s failed=%d" % ("PASS" if not failed else "FAIL", failed))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
