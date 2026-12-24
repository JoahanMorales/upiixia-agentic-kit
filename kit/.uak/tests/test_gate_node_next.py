#!/usr/bin/env python3
"""UAK-350: in the merge gate's candidate a package that names `next` gets a real node_modules folder, never a link.
Why: four black box notes of 2026-12-11 (one Next.js project, v6.13, Claude Code and Cursor): "Next 16 Turbopack refuses a
node_modules symlink outside the project root, so next dev answers 500 and every web task fails smoke".
Each case runs the gate's own rm_gate_node on a scratch candidate, with small fake packages and stand-ins on PATH for npm
(and for cp and uname where the system's cannot be made to fail). No network, no real npm, no Next.js.
The npm stand-in empties what real npm 10.8.2 empties (lib/commands/ci.js): the node_modules of its folder and of every
workspace member, through a link too; and without --prefix its folder is the one above that lists it in `workspaces`. In
the gate such a link leads to the person's own checkout, so every case compares the checkouts' node_modules byte by byte.
A `Generated:` file with a conflict is regenerated in a second worktree of the gate's clone (rm_regenerate): it finds that
real folder too, as it found the link before; one case is a real `uak merge`.
Run: python3 kit/.uak/tests/test_gate_node_next.py [--case NAME] [--package DIR]."""
import argparse
import json
import os
import re
import shutil
import tempfile
import time
from pathlib import Path

import test_generated_conflict as gc
from test_hack import Runner, expect, resolve_binary

WINDOWS = os.name == "nt"

HARNESS = r'''# $1 the engine's .uak/bin, $2 the case's folder (main, wt, tmp/hack.nextgt/candidate), $3 node|end|clean|regen (end: the step, then the gate's exit; clean: the exit alone; regen: $4 the base tip, $5 the task tip)
UAK_BIN=$1
for l in lib/core.sh uak-coordination lib/config.sh lib/backlog.sh lib/review-merge.sh lib/hints.sh; do . "$UAK_BIN/$l" || exit 9; done
set -u
# Here, not in the environment: Git Bash puts its own /usr/bin (cp, uname) before the PATH that Python gives it.
PATH="$(cygpath -u "$STAND_INS" 2>/dev/null || printf '%s' "$STAND_INS"):$PATH"
TMP_BASE=$2/tmp TXROOT=$2/tmp/hack.nextgt ROOT=$2/wt RM_MAIN=$2/main ID=HACK-001 NOW=1 TX=
RM_BUILD=$TXROOT/candidate
if [ "$3" = regen ]; then
  RM_BASE_TIP=$4 RM_REVIEWED_TIP=$5 BASE=main RM_GATE_PATH=$PATH RM_GATE_PORT=9999 RM_REGEN= RM_GEN_HINT=
  : > "$TXROOT/merge-generated"
  git -C "$RM_BUILD" merge --no-ff --no-commit "$5" > /dev/null 2>&1 || rm_generated_conflict || echo "CONFLICT stays"
  git -C "$RM_BUILD" show "$4:.uak/PROJECT.md" > "$TXROOT/merge-engine-project"
fi
[ "$3" = clean ] && echo "NODE 0" || { rm_gate_node; echo "NODE $?"; }
# The gate runs this step again on the same candidate: after a conflict was regenerated, and for each task of a train.
if [ -n "${TWICE:-}" ]; then [ ! -f "$2/between.sh" ] || . "$2/between.sh"; rm_gate_node; echo "AGAIN $?"; fi
if [ "$3" = regen ]; then
  if rm_regenerate; then echo "REGEN OK $RM_REGENERATED"; else echo "REGEN REFUSED: $RM_REASON"; fi
fi
if [ -f "$2/smoke.txt" ]; then cp "$2/smoke.txt" "$TXROOT/gate-smoke.log"; printf 'REASON%s\n' "$(rm_gate_log smoke)"; fi
if [ "$3" = end ] || [ "$3" = clean ]; then ledger_end() { :; }; cleanup; [ ! -e "$TXROOT" ] && echo "GONE yes" || echo "GONE no"; fi
'''

# What the real npm does that matters here (see above); NPM_MODE: ok, fail (a partial folder, then exit 7), empty (exit 0,
# no folder), hang (a partial folder, then nothing for 20 s), once (its first
# call fails).
NPM = r'''#!/usr/bin/env bash
printf '%s\n' "$*" >> "$STUB_LOG"
members() { tr -d '\r\n ' < "$1/package.json" | sed -n 's/.*"workspaces":\[\([^]]*\)\].*/\1/p' | tr -d '"' | tr ',' ' '; }
at=.
case " $* " in *" --prefix . "*) ;; *) for up in .. ../..; do [ ! -f $up/package.json ] || [ -z "$(members $up)" ] || at=$up; done;; esac
cd $at; for m in . $(members .); do rm -rf "$m"/node_modules/*; done
[ "${HUSKY:-}" = 0 ] || git config core.hooksPath .husky/_
cat > /dev/null
mode=${NPM_MODE:-ok}
[ "$mode" != once ] || { mode=ok; [ -f "$STUB_LOG.once" ] || { : > "$STUB_LOG.once"; mode=fail; }; }
case "$mode" in
  fail) mkdir -p node_modules/half; printf 'npm error code ENOTFOUND\nnpm error network no such file\n' >&2; exit 7;;
  empty) exit 0;;
  hang) mkdir -p node_modules/half; echo $$ > "$STUB_LOG.pid"; exec "$REAL_SLEEP" 20;;
esac
mkdir -p node_modules/next; echo made > node_modules/npm-marker
[ -z "${NPM_NESTS:-}" ] || for m in $(members .); do mkdir -p $m/node_modules/nested; echo nested > $m/node_modules/npm-marker; done
echo "added 1 package"
'''

# CP_REFUSES: an option this cp does not know. CP_FULL: the disk fills up while a folder is copied (thousands of lines).
CP = r'''#!/usr/bin/env bash
printf '%s\n' "$*" >> "$STUB_LOG.cp"
[ -z "${CP_REFUSES:-}" ] || case " $* " in *" $CP_REFUSES"*) echo "cp: unknown option" >&2; exit 64;; esac
case " $1 $2 " in *" -R"*) if [ -n "${CP_FULL:-}" ]; then
  for last; do :; done
  echo half > "${last%/}/half"
  i=0; while [ $i -lt 3000 ]; do echo "cp: error writing '$last/f$i': No space left on device" >&2 || exit 1; i=$((i + 1)); done
  echo ran-to-the-end >> "$STUB_LOG.cp"; exit 1
fi;; esac
args=(); for a; do case "$a" in -c|--reflink=auto) ;; *) args+=("$a");; esac; done
exec "$REAL_CP" "${args[@]}"
'''
UNAME = {"uname": "#!/bin/sh\necho Darwin\n"}
UNAME_GNU = {"uname": "#!/bin/sh\necho Linux\n"}  # the GNU cases run on a Mac too


def put(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))


def pkg(**fields):
    return json.dumps(dict({"name": "app", "version": "1.0.0"}, **fields), indent=2) + "\n"


NEXT = pkg(dependencies={"react": "19.0.0", "next": "16.0.0"})
NEXT_DEV = pkg(devDependencies={"next": "16.0.0"})
PLAIN = pkg(dependencies={"vite": "8.0.0"})
LOCK = '{"lockfileVersion": 3}\n'


def snapshot(root):
    """Every file, folder and link under root, with its content: what must not change in a checkout."""
    out = {}
    for d, dirs, files in os.walk(str(root)):
        for n in dirs + files:
            p = os.path.join(d, n)
            rel = os.path.relpath(p, str(root))
            out[rel] = os.readlink(p) if os.path.islink(p) else "dir" if os.path.isdir(p) else Path(p).read_bytes()
    return out


def stand_ins(base, **scripts):
    folder = base / "stand-ins"
    for name, text in scripts.items():
        put(folder / name, text)
        (folder / name).chmod(0o755)
    folder.mkdir(exist_ok=True)
    return folder


def path_without_npm(base):
    """This machine's PATH with no npm on it: a folder that holds one is replaced by links to the rest of it."""
    out = []
    for n, entry in enumerate(os.environ["PATH"].split(os.pathsep)):
        if not entry or not os.path.isdir(entry):
            continue
        names = os.listdir(entry)
        if not any(x.lower().split(".")[0] == "npm" for x in names):
            out.append(entry)
        elif not WINDOWS:
            farm = base / ("path-%d" % n)
            farm.mkdir()
            for x in names:
                if x != "npm":
                    os.symlink(os.path.join(os.path.abspath(entry), x), str(farm / x))
            out.append(str(farm))
    return os.pathsep.join(out)


class Case:
    """packages: {folder: (package.json, lockfile name)}. The worktree has each folder's lockfile and a node_modules with
    one fake package, unless the folder is in `bare`; the main checkout has another lockfile unless `in_main`."""

    def __init__(self, r, name, packages, bare=(), changed=(), scripts=None, npm=True, in_main=False, smoke=None):
        self.r, self.base = r, r.scratch / name
        self.main, self.wt = self.base / "main", self.base / "wt"
        self.build = self.base / "tmp" / "hack.nextgt" / "candidate"
        self.build.mkdir(parents=True)
        self.wt.mkdir()
        r.g(self.main.parent, "init", "-q", str(self.main))
        r.g(self.wt.parent, "init", "-q", str(self.wt))
        r.g(self.build.parent, "init", "-q", str(self.build))
        source = self.main if in_main else self.wt
        for folder, (text, lock) in packages.items():
            put(self.build / folder / "package.json", text)
            put(self.build / folder / lock, LOCK)
            put(source / folder / lock, LOCK.replace("3", "2") if folder in changed else LOCK)
            if folder not in bare:
                put(source / folder / "node_modules" / "next" / "index.js", "module.exports = '%s'\n" % folder)
        r.g(self.build, "add", "-A")
        self.source = source
        if smoke is not None:
            put(self.base / "smoke.txt", smoke)
        folder = stand_ins(self.base, **dict({"npm": NPM} if npm else {}, **(scripts or {})))
        self.env = {"PATH": os.environ["PATH"] if npm else path_without_npm(self.base), "STAND_INS": folder.as_posix(),
                    "STUB_LOG": (self.base / "stub.log").as_posix(), "REAL_CP": "/bin/cp", "REAL_SLEEP": shutil.which("sleep") or "sleep"}

    def run(self, mode="node", tips=(), **env):
        self.before = (snapshot(self.main), snapshot(self.wt))
        harness = self.base / "harness.sh"
        put(harness, HARNESS)
        out = self.r.run([self.r.bash, harness.as_posix(), (self.r.package / ".uak" / "bin").as_posix(), self.base.as_posix(),
                          "regen" if tips else mode, *tips], cwd=self.base, env=dict(self.env, **env), allowed=None)
        self.out = out.stdout + out.stderr
        expect(out.returncode == 0 and "NODE 0" in out.stdout, "the harness ran: " + self.out[-1500:])
        log = self.build.parent / "gate-node.log"
        self.log = log.read_text(encoding="utf-8", errors="replace") if log.exists() else ""
        # .git/uak-out holds the gate's log: not node_modules.
        after = (snapshot(self.main), snapshot(self.wt))
        for name, was, now in (("main checkout", self.before[0], after[0]), ("worktree", self.before[1], after[1])):
            keep = lambda t: {k: v for k, v in t.items() if "node_modules" in Path(k).parts}  # noqa: E731
            expect(keep(was) == keep(now), "the %s's node_modules changed: lost %s, new %s" % (
                name, sorted(set(keep(was)) - set(keep(now))), sorted(set(keep(now)) - set(keep(was)))))
        return self

    def nm(self, folder=""):
        return self.build / folder / "node_modules"

    def real(self, folder=""):
        """A folder of the candidate itself: no link and no junction (realpath follows both)."""
        p = self.nm(folder)
        return p.is_dir() and not p.is_symlink() and os.path.realpath(str(p)) == os.path.join(os.path.realpath(str(p.parent)), "node_modules")

    def copied(self, folder=""):
        """A folder of the candidate's own with the packages of the checkout's (UAK-486), not made by npm."""
        return self.real(folder) and (self.nm(folder) / "next/index.js").is_file() and not (self.nm(folder) / "npm-marker").exists()

    def calls(self, end=""):
        p = Path(str(self.base / "stub.log") + end)
        return p.read_text(encoding="utf-8").splitlines() if p.exists() else []


def a_next_package_gets_a_real_folder(r):
    lock = "package-lock.json"
    c = Case(r, "npm-ci", {"": (NEXT, lock), "web": (NEXT_DEV, lock), "apps/site": (NEXT, lock)}).run()
    for folder in ("", "web", "apps/site"):
        expect(c.real(folder), "%s/node_modules is a folder of the candidate, not a link: %s" % (folder or ".", c.log))
        expect((c.nm(folder) / "npm-marker").is_file(), "%s: npm ci made it: %s" % (folder or ".", c.log))
    expect(len(c.calls()) == 3 and all(l.startswith("ci ") for l in c.calls()), "npm ci once per package: %r" % c.calls())
    hooks = r.g(c.build, "config", "--local", "--get", "core.hooksPath", allowed=None).stdout.strip()
    expect(not hooks, "npm ci's `prepare` (husky) put hooks on the clone the gate commits in: " + hooks)
    # A lockfile the task changed: npm ci too, nothing of the old folder.
    c = Case(r, "npm-changed", {"web": (NEXT, lock)}, changed=("web",)).run()
    expect(c.real("web") and (c.nm("web") / "npm-marker").is_file() and not (c.nm("web") / "next/index.js").exists(), "changed lockfile: " + c.log)
    # The folder above has the checkout's packages and lists web in its workspaces: npm ci stays in web (run() checks the bytes).
    root = pkg(workspaces=["web"], dependencies={"vite": "8.0.0"})
    c = Case(r, "npm-workspace", {"": (root, lock), "web": (NEXT, lock)}).run()
    expect(c.copied("") and c.real("web"), "workspace: the root is a copy, web a folder: " + c.log)
    # npm ci fails, or exits 0 and leaves no folder: the half-made folder goes, the same-lockfile folder is copied.
    for mode in ("fail", "empty"):
        c = Case(r, "npm-" + mode, {"web": (NEXT, lock)}).run(NPM_MODE=mode)
        expect(c.real("web") and (c.nm("web") / "next/index.js").is_file() and not (c.nm("web") / "half").exists(), "npm %s: a clean copy: %s" % (mode, c.log))
    if not WINDOWS:  # Git Bash makes no symlink; a branch that commits a link to nowhere: nothing is made through it.
        c = Case(r, "npm-dangling", {"web": (NEXT, lock)})
        os.symlink("../../../outside", str(c.nm("web")))
        c.run()
        expect(not (c.build.parent / "outside").exists() and not c.calls() and "web/node_modules" in c.log, "a link to nowhere: " + c.log)
        # npm ci that never ends is stopped at the gate's limit (a stand-in sleep makes its seconds short), then the copy.
        c = Case(r, "npm-hang", {"web": (NEXT, lock)}, scripts={"sleep": "#!/bin/sh\nexit 0\n"}).run(NPM_MODE="hang")
        expect(c.real("web") and (c.nm("web") / "next/index.js").is_file() and not (c.nm("web") / "half").exists(), "npm hangs: a clean copy: " + c.log)
        expect("; npm ci stopped at its limit of 900 s\n" in c.log, "npm hangs: the log says so: " + c.log)
        try:
            os.kill(int(Path(c.env["STUB_LOG"] + ".pid").read_text(encoding="utf-8")), 0)
        except ProcessLookupError:
            pass
        else:
            expect(False, "npm hangs: it was left running")
    return "npm ci in 3 depths, changed lockfile, workspace, failed and endless npm"


REGEN_MAKE = "set -eu\ntest -f %snode_modules/next/%s || { echo 'no next' >&2; exit 5; }\ncat src/*.txt | LC_ALL=C sort > gen/known.txt\n"


def regen(r, name, marker, **args):
    """A Next package in web/ and a conflict only in gen/known.txt, whose command reads web/node_modules."""
    c = Case(r, name, {"web": (NEXT, "package-lock.json")}, **args)
    base = {".uak/PROJECT.md": gc.project("Generated: %s = %s" % (gc.GEN, gc.CMD)), "gen/make.sh": REGEN_MAKE % ("web/", marker),
            ".gitignore": "node_modules/\n", "src/a.txt": "a\n", gc.GEN: "a\n"}
    r.g(c.build, "symbolic-ref", "HEAD", "refs/heads/main")
    gc.commit(r, c.build, base, "base")
    r.g(c.build, "checkout", "-q", "-b", "task")
    tip = gc.commit(r, c.build, {"src/t.txt": "t\n", gc.GEN: "a\nt\n"}, "task")
    r.g(c.build, "checkout", "-q", "main")
    moved = gc.commit(r, c.build, {"src/m.txt": "m\n", gc.GEN: "a\nm\n"}, "moved")
    r.g(c.build, "checkout", "-q", "--detach", moved)
    c.run(tips=(moved, tip))
    expect("CONFLICT stays" not in c.out and not (c.build.parent / "regen").exists(), name + ": the step ran and left no worktree: " + c.out)
    return c


def a_regenerated_file_finds_the_real_folder(r):
    for name, marker, args in (("npm", "../npm-marker", {}), ("copy", "index.js", {"npm": False})):
        c = regen(r, "regen-" + name, marker, **args)
        expect("REGEN OK " + gc.GEN in c.out, "%s: the command finds the candidate's folder: %s" % (name, c.out))
        expect((c.build / gc.GEN).read_text(encoding="utf-8") == "a\nm\nt\n", name + ": the file is regenerated")
        expect(c.real("web") and (c.nm("web") / "next" / marker).is_file(), name + ": the candidate keeps its folder for the smoke")
    # Not made: the command fails as any command does, and the reason is the line that says why there is no folder.
    c = regen(r, "regen-none", "index.js", npm=False, bare=("web",))
    expect("REGEN REFUSED: Generated file " in c.out and "node: web/node_modules not made" in c.out.split("REGEN REFUSED", 1)[1], "not made: " + c.out)
    # A real merge: lands, and prints nothing of its cleaning; the worktree's folder stays.
    f = gc.scene(r, "next", make=REGEN_MAKE % ("", "index.js"))
    with open(str(f.seed / ".gitignore"), "a", encoding="utf-8", newline="\n") as out:
        out.write("\nnode_modules/\n")
    put(f.seed / "package.json", NEXT)
    put(f.seed / "yarn.lock", LOCK)
    gc.land_on_main(r, f, {})
    for wt in f.worktrees:
        r.g(wt, "fetch", "-q", "origin", "main")
        r.g(wt, "merge", "-q", "--ff-only", "origin/main")
    wt = f.worktrees[0]
    put(wt / "node_modules/next/index.js", "kept\n")
    before = snapshot(wt / "node_modules")
    gc.ship(r, f, 0, "HACK-001", gc.task_files(f, "HACK-001", 0), 1000040)
    gc.land_on_main(r, f, gc.task_files(f, "HACK-002", 6))
    out = gc.uak(r, f, 0, "merge", "HACK-001", now=1000070)
    said = out.stdout + out.stderr
    expect(out.returncode == 0 and "INTEGRATED" in out.stdout and "Regenerated: " + gc.GEN in f.show("tasks/HACK-001.md"), "the merge lands: " + said)
    expect("rm:" not in said and "irectory" not in said, "the merge says nothing of its cleaning: " + said)
    expect(snapshot(wt / "node_modules") == before, "the worktree's node_modules is as it was")
    return "npm ci, a copy, no folder; a real merge"


def the_gates_npm_never_reaches_the_checkout(r):
    """Case.run compares the bytes of the checkouts' node_modules in each of these."""
    lock = "package-lock.json"
    apps = {"workspaces": ["apps/*"]}
    root_next, root_plain = pkg(dependencies={"next": "16"}, **apps), pkg(dependencies={"vite": "8"}, **apps)
    fails = []

    def check(name, packages, made, copied, twice="", between="", npm_mode="ok", links=(), nests="", **args):
        # Git Bash starts processes slowly: there, the layouts whose links (junctions) are made, met and undone.
        if WINDOWS and name not in ("member-before", "root-lock-changed", "nested", "train"):
            return
        try:
            c = Case(r, "reach-" + name, packages, **args)
            for at, to in links:
                os.symlink(str(c.source / to), str(c.build / at))
            if between:
                put(c.base / "between.sh", between)
            c.run(TWICE=twice, NPM_MODE=npm_mode, NPM_NESTS=nests)
            for folder in made:
                expect(c.real(folder) and (c.nm(folder) / "npm-marker").is_file() and not (c.nm(folder) / "node_modules").exists(), "%s: made by npm ci: %s" % (folder or ".", c.log))
            for folder in copied:
                expect(c.copied(folder), "%s: a copy: %s" % (folder, c.log))
            # The gate's end: silent, and the checkouts as they were.
            expect(not links or not c.calls(), "npm ran beside a link that leads out: %r" % c.calls())
            c.run("clean")
            expect("GONE yes" in c.out and "rm:" not in c.out, "the end is silent: " + c.out)
        except Exception as exc:  # noqa: BLE001
            fails.append("%s: %s" % (name, str(exc)[:500]))

    check("member-before", {"": (root_next, lock), "apps/api": (PLAIN, lock)}, [""], ["apps/api"])
    # npm ci of the root gave the member a folder of its own (another version of a package): no link over it, or in it.
    check("member-made", {"": (root_next, lock), "apps/api": (PLAIN, lock)}, ["", "apps/api"], [], nests="1")
    # Two folders side by side; then one that another takes as its member: both listed before it.
    check("siblings", {"api": (PLAIN, lock), "web": (NEXT, lock)}, ["web"], ["api"])
    check("sideways", {"api": (PLAIN, lock), "web": (pkg(dependencies={"next": "16"}, workspaces=["../api"]), lock)}, ["web", "api"], [], nests="1")
    # Listed after the root: its link is there when the step runs again because npm ci failed the first time.
    check("member-after", {"": (pkg(workspaces=["web"], dependencies={"next": "16"}), lock), "web": (PLAIN, lock)}, [], ["web"],
          twice="1", npm_mode="fail", bare=("",))
    check("root-lock-changed", {"": (root_plain, lock), "apps/api": (PLAIN, lock)}, [""], ["apps/api"], changed=("",))
    check("next-in-both", {"": (root_next, lock), "apps/site": (NEXT, lock)}, ["", "apps/site"], [])
    check("nested", {"web": (pkg(dependencies={"next": "16"}, workspaces=["lib"]), lock), "web/lib": (PLAIN, lock)}, ["web"], ["web/lib"])
    # The step again: the root's npm ci works now and empties the member's folder, which is made again.
    check("second-time", {"": (root_next, lock), "apps/site": (NEXT, lock)}, ["", "apps/site"], [], twice="1", npm_mode="once", bare=("",))
    # A train: the next task makes a copied package a Next one.
    check("train", {"web": (PLAIN, lock)}, ["web"], [], twice="1",
          between="printf '{\"dependencies\": {\"next\": \"16\"}}\\n' > \"$RM_BUILD/web/package.json\"\n")
    if not WINDOWS:
        # A link that is not the gate's (committed, or left by a smoke) leads to the checkout: npm is not run at all.
        for name, root, args in (("stray-next", root_next, {}), ("stray-plain", root_plain, {"changed": ("",)})):
            check(name, {"": (root, lock), "apps/api": (PLAIN, "none.txt")}, [], [], links=(("apps/api/node_modules", "apps/api/node_modules"),), **args)
    expect(not fails, "\n".join(fails))
    return "4 layouts" if WINDOWS else "10 layouts, twice where the gate does; 2 links that are not the gate's"


def a_next_package_without_npm_is_copied(r):
    lock = "package-lock.json"
    c = Case(r, "copy", {"": (NEXT, lock), "web": (NEXT_DEV, "pnpm-lock.yaml")}, npm=False)
    if not WINDOWS:
        os.symlink("next", str(c.source / "node_modules" / "alias"))
    c.run()
    for folder in ("", "web"):
        expect(c.real(folder), "%s: a folder, not a link: %s" % (folder or ".", c.log))
        expect((c.nm(folder) / "next/index.js").read_text(encoding="utf-8") == "module.exports = '%s'\n" % folder, folder + ": the same packages")
    expect(WINDOWS or os.readlink(str(c.nm() / "alias")) == "next", "a link inside node_modules stays a relative link")
    # Another lockfile than package-lock.json is copied with npm on PATH too, here from the main checkout.
    c = Case(r, "copy-yarn", {"web": (NEXT, "yarn.lock")}, in_main=True).run()
    expect(c.real("web") and (c.nm("web") / "next/index.js").is_file() and not c.calls(), "yarn.lock: a copy, npm not called: " + c.log)
    # The worktree's node_modules is itself a link to the main checkout's: still a folder; the gate's end leaves both.
    if not WINDOWS:
        c = Case(r, "copy-linked", {"web": (NEXT, "yarn.lock")}, bare=("web",))
        put(c.main / "web/node_modules/next/index.js", "main\n")
        os.symlink(str(c.main / "web/node_modules"), str(c.wt / "web/node_modules"))
        c.run()
        expect(c.real("web") and (c.nm("web") / "next/index.js").is_file(), "a linked source gives a folder: " + c.log)
        shutil.rmtree(str(c.nm("web")))
        c.run("end")
        expect("GONE yes" in c.out and "rm:" not in c.out, "the gate's end removes its folder, without a word: " + c.out)
        # A folder nobody may write, inside: the copy can be removed all the same.
        c = Case(r, "copy-readonly", {"web": (NEXT, "yarn.lock")})
        shut = c.wt / "web/node_modules/next"
        shut.chmod(0o555)
        try:
            c.run("end")
            expect("GONE yes" in c.out and "rm:" not in c.out, "a read-only folder: the gate's end removes its copy: " + c.out)
            expect(shut.stat().st_mode & 0o777 == 0o555, "the checkout's folder keeps its mode")
        finally:
            shut.chmod(0o755)
    # Copy-on-write where the system has it, asked for before the folder is copied; plain cp -R where cp refuses it.
    for name, scripts, refuses, want in (("gnu", UNAME_GNU, "", "--reflink=auto"), ("mac", UNAME, "", "-c"),
                                         ("mac-refuses", UNAME, "-c ", ""), ("busybox", UNAME_GNU, "--reflink", "")):
        c = Case(r, "cp-" + name, {"web": (NEXT, "yarn.lock")}, scripts=dict({"cp": CP}, **scripts)).run(CP_REFUSES=refuses)
        copies = [l for l in c.calls(".cp") if "-R" in l]
        expect(c.real("web") and (c.nm("web") / "next/index.js").is_file(), name + ": copied: " + c.log)
        expect(len(copies) == 1 and ("--reflink=auto" in copies[0], copies[0].startswith("-c ")) == (want == "--reflink=auto", want == "-c"),
               "%s: %r" % (name, copies))
    return "copied from the worktree, the main checkout and a link; 4 kinds of cp"


def other_packages_keep_the_link(r):
    lock = "package-lock.json"
    others = {
        "vite": PLAIN,
        "script": pkg(scripts={"next": "next dev"}, dependencies={"vite": "8"}),
        "auth": pkg(dependencies={"next-auth": "5", "@scope/next": "1", "x": "next"}),
        "peer": pkg(peerDependencies={"next": ">=14"}, name="next"),
        "deep": pkg(config={"dependencies": {"next": "16"}}, dependencies={"a": "1"}, overrides={"next": "16"}),
        "text": pkg(description='"dependencies": {"next": "16"} \\', keywords=["next"], dependencies={}),
    }
    c = Case(r, "others", {k: (v, lock) for k, v in others.items()}).run()
    for folder in others:
        expect(c.copied(folder), "%s has a copy, never a link (UAK-486): %s" % (folder, c.log))
        expect("node: %s/node_modules copied from " % folder in c.log, folder + ": its line: " + c.log)
    expect(not c.calls(), "no npm ci for a package whose lockfile is the same: %r" % c.calls())
    # However the file is written, a package that names next is seen.
    named = {"min": '{"name":"a","scripts":{"b":"}{"},"dependencies":{"react":"1","next":"16"}}',
             "crlf": NEXT_DEV.replace("\n", "\r\n"), "split": '{"dependencies"\n:\n{\n"next"\n:\n"16"}}',
             "both": pkg(dependencies={"a": "1"}, devDependencies={"b": "[\"", "next": "1"})}
    c = Case(r, "named", {k: (v, lock) for k, v in named.items()}).run()
    for folder in named:
        expect(c.real(folder), "%s names next: a folder: %s" % (folder, c.log))
    # A package without next whose lockfile changed gets npm ci, as today, and it too stays in its own folder.
    c = Case(r, "plain-changed", {"": (pkg(workspaces=["web"]), lock), "web": (PLAIN, lock)}, changed=("web",)).run()
    expect(c.copied("") and c.real("web") and (c.nm("web") / "npm-marker").is_file(), "changed lockfile, no next: " + c.log)
    c = Case(r, "no-lock", {"web": (NEXT, "other.txt")}).run()
    expect(not c.nm("web").exists() and not c.log, "no lockfile: nothing, as today: " + c.log)
    return "%d packages copied, %d ways to name next" % (len(others), len(named))


def the_log_says_how_the_folder_was_made(r):
    lock = "package-lock.json"
    red = "sh: 1: vite: not found\n"
    c = Case(r, "log-npm", {"web": (NEXT, lock)}, smoke=red).run()
    expect(re.fullmatch(r"node: web/node_modules made by npm ci in \d+ s\n", c.log), "npm ci: %r" % c.log)
    c = Case(r, "log-copy", {"": (NEXT, lock)}, npm=False).run()
    expect(re.fullmatch(r"node: node_modules copied from .+ in \d+ s \(cp [^)]*-R[^)]*\)\n", c.log), "copy: %r" % c.log)
    # A folder that was made in the end never takes the reason from the smoke's own error line.
    c = Case(r, "log-second", {"web": (NEXT, lock)}, smoke="Error: port in use\n").run(NPM_MODE="fail")
    expect(re.fullmatch(r"node: web/node_modules copied from .+ in \d+ s \(cp [^)]*\); npm ci gave 7 after \d+ s\n", c.log), "second way: %r" % c.log)
    expect("REASON: Error: port in use (log: " in c.out, "the smoke's own line: " + c.out)
    # Not made: one line, and the reason quotes it even when the smoke says "not found".
    for name, args, env, words in (
            ("npm", {"changed": ("web",)}, {"NPM_MODE": "fail"}, ("no node_modules with the same package-lock.json", "npm ci gave 7", "npm error code ENOTFOUND")),
            ("none", {"bare": ("web",), "npm": False}, {}, ("no node_modules with the same package-lock.json",)),
            ("full", {"npm": False, "scripts": {"cp": CP}}, {"CP_FULL": "1"}, ("No space left on device",))):
        c = Case(r, "log-red-" + name, {"web": (NEXT, lock)}, smoke=red, **args).run(**env)
        expect(c.log.count("\n") == 1 and c.log.startswith("node: web/node_modules not made"), "%s: one line: %r" % (name, c.log))
        expect(all(w in c.log for w in words), "%s: says why: %r" % (name, c.log))
        expect(not c.nm("web").exists(), name + ": no half-made folder stays")
        expect("REASON: node: web/node_modules not made" in c.out and words[0] in c.out.split("REASON", 1)[1], name + ": the reason quotes it: " + c.out)
        expect("ran-to-the-end" not in c.calls(".cp"), "a full disk stops the copy at its first error")
    return "both ways, the second way, three failures quoted"


TESTS = (a_regenerated_file_finds_the_real_folder, a_next_package_gets_a_real_folder,
         the_gates_npm_never_reaches_the_checkout, a_next_package_without_npm_is_copied, other_packages_keep_the_link,
         the_log_says_how_the_folder_was_made)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    failed = 0
    with tempfile.TemporaryDirectory(prefix="uak-gate-next-") as tmp:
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
    print("GATE_NODE_NEXT_RESULT %s failed=%d" % ("PASS" if not failed else "FAIL", failed))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
