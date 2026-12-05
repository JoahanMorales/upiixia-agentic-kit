#!/usr/bin/env python3
"""UAK-311: a pull request never carries `known-files.txt`; the gate writes every file the base declares
`Generated: PATH = COMMAND` into every merge commit it makes, with or without a conflict.

  a_branch_without_the_file_lands_it_regenerated  a task that leaves the file as on its merge base lands with the
                                         command's output on the merge commit; the record says Regenerated, no NOTE
  a_hand_edited_list_lands_as_the_command_writes_it  a task that edited the file by hand lands with the command's output,
                                         not its own; the record says Regenerated, no NOTE
  the_train_regenerates_each_tip         three tasks in one train: the commit after each task holds the command's output
                                         for that commit; the train's NOTE only for the task that met a conflict
  smoke_reads_the_regenerated_list       the smoke (single merge and train) reads the regenerated file, not the branch's
  no_generated_line_starts_nothing       a project with no `Generated:` line: the new step forks and runs nothing
  the_conflict_note_only_after_a_conflict  each state of the file, with the sentence the gate says in it: no change
                                         (nothing recorded, the command runs once), changed without a conflict (recorded,
                                         no NOTE), changed after a conflict (recorded and the NOTE), the command fails,
                                         runs over Generated-Seconds, changes another file, leaves one, commits, deletes it
  one_history_read_gives_the_same_list   scripts/kit_hashes.py reads the history in one `git log`: the list is byte for
                                         byte the old reader's on a history with a merge, a rename, a mode change, a
                                         deleted file, a symlink and a skipped path; --check names the merge to blame
  the_pasted_checkout_drops_the_file_from_the_branch  the command AGENTS.md and CONTRIBUTING.md give, pasted into a
                                         branch that changed the file: the branch's diff no longer holds it

Real Git and real `uak merge` (claims review mode, the train's fixture of test_merge_train); the states of the file
through a harness that sources the engine's libraries and calls the gate's own step on a merge in a scratch repository.
Standard library only. Run: python3 kit/.uak/tests/test_generated_every_merge.py [--case NAME]."""
import argparse
import concurrent.futures
import importlib.util
import os
import re
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_hack import Failure, Runner, expect, resolve_binary  # noqa: E402
import test_merge_train as mt  # noqa: E402

REPO = Path(__file__).resolve().parents[3]
GEN = "gen/known.txt"
CMD = "bash gen/make.sh"
LIST = "kit/.uak/settings/known-files.txt"
PASTE = "git checkout origin/main -- " + LIST
MARK = '[ -z "${GEN_MARK:-}" ] || pwd -P >> "$GEN_MARK"\n'
# The generator: the lines starting with k of src/*.txt, sorted. A task that writes only "ready-..." changes nothing.
MAKE = "set -eu\n" + MARK + "{ grep -h '^k' src/*.txt || :; } | tr -d '\\r' | LC_ALL=C sort > gen/known.txt\n"
NOTE = ("NOTE %s: the gate regenerated " + GEN + " after a conflict with main, so the forge may still show the pull "
        "request as conflicting although the merge is in main.")


def k_list(*names):
    return "".join(sorted(["k-base\n"] + ["k-%s\n" % n for n in names]))


def smoke_text(log):
    """The smoke: red when gen/known.txt is not what the command writes; it logs what it read."""
    return ("#!/usr/bin/env bash\nset -eu\ncd \"$(dirname \"$0\")/../..\"\n"
            "want=$({ grep -h '^k' src/*.txt || :; } | tr -d '\\r' | LC_ALL=C sort | tr '\\n' ,)\n"
            "have=$(tr -d '\\r' < gen/known.txt | tr '\\n' ,)\n"
            "printf 'SMOKE %%s\\n' \"$have\" >> '%s'\n"
            "[ \"$want\" = \"$have\" ] || { echo \"FIXTURE_FAIL: gen/known.txt is stale ($have, the command writes $want)\"; exit 1; }\n"
            "echo FIXTURE_PRODUCT_PASS\n" % log.as_posix())


def board(r, name, count):
    log = r.scratch / (name + "-smoke.log")
    seed = {"gen/make.sh": MAKE, "src/k.txt": "k-base\n", GEN: k_list(), ".uak/bin/smoke": smoke_text(log)}
    f = mt.board(r, name, count, project=mt.TRAIN_PROJECT + "Generated: %s = %s\n" % (GEN, CMD), seed=seed)
    f.pr = mt.PR
    f.smoke_log = log
    f.mark = r.scratch / (name + "-mark.txt")
    return f


def lines_of(path):
    return path.read_text(encoding="utf-8").splitlines() if path.exists() else []


def at(r, f, rev, rel):
    return r.g(f.remote, "show", "%s:%s" % (rev, rel)).stdout


def notes(out):
    return [l for l in out.stdout.splitlines() if l.startswith("NOTE ") and "forge" in l]


def update(r, f, index):
    wt = f.worktrees[index]
    r.g(wt, "fetch", "-q", "origin", "main")
    r.g(wt, "merge", "-q", "--ff-only", "origin/main")


def single_scene(r):
    """One task at a time: HACK-002 leaves the file alone, HACK-003 (on the new main) edits it by hand, HACK-004 (on the
    old main) regenerates it the old way and meets a conflict."""
    f = board(r, "single", 4)
    env = {"GEN_MARK": f.mark.as_posix()}
    res = {"f": f}
    mt.ship(r, f, 1, "HACK-002", 1000100, files={"src/b.txt": "ready-HACK-002\nk-two\n"})
    before = len(lines_of(f.smoke_log))
    res["without"] = mt.merge(r, f, 1, "HACK-002", now=1000200, env=env)
    res["without_smoke"] = lines_of(f.smoke_log)[before:]
    res["without_main"] = mt.main_of(r, f)
    update(r, f, 2)
    mt.ship(r, f, 2, "HACK-003", 1000300, files={"src/c.txt": "ready-HACK-003\nk-three\n", GEN: "edited by hand\n"})
    before = len(lines_of(f.smoke_log))
    res["hand"] = mt.merge(r, f, 2, "HACK-003", now=1000400, env=env)
    res["hand_smoke"] = lines_of(f.smoke_log)[before:]
    res["hand_main"] = mt.main_of(r, f)
    mt.ship(r, f, 3, "HACK-004", 1000500, files={"src/d.txt": "ready-HACK-004\nk-four\n", GEN: k_list("four")})
    res["conflict"] = mt.merge(r, f, 3, "HACK-004", now=1000600, env=env)
    res["conflict_main"] = mt.main_of(r, f)
    return res


def train_scene(r):
    """HACK-002 and HACK-003 leave the file alone; HACK-001 regenerated it on its branch the old way: merged on the
    commit after the other two, it meets a conflict in the file."""
    f = board(r, "train", 3)
    tips = mt.ship_all(r, f, order=["HACK-002", "HACK-003"], files={
        "HACK-002": {"src/b.txt": "ready-HACK-002\nk-two\n"}, "HACK-003": {"src/c.txt": "ready-HACK-003\nk-three\n"},
        "HACK-001": {"src/a.txt": "ready-HACK-001\nk-one\n", GEN: k_list("one")}})
    out = mt.merge(r, f, 0, "HACK-001", now=1003000, env={"GEN_MARK": f.mark.as_posix()})
    return {"f": f, "tips": tips, "out": out}


# ---------------------------------------------------------------- the states of the file (harness, a scratch repository)

HARNESS = r'''# $1 the engine's .uak/bin, $2 the repository (the gate's clone, at the base tip), $3 the base tip, $4 the task tip,
# $5 a temp dir, $6 the lines the scope pass released (merge-generated), $7 trace|"". What the gate does after
# rm_cand_merge: the step that regenerates, then (no trace) rm_commit_and_check, as rm_prepare_candidate and the train.
UAK_BIN=$1
for l in lib/core.sh uak-coordination lib/config.sh lib/backlog.sh lib/review-merge.sh lib/hints.sh; do . "$UAK_BIN/$l" || exit 9; done
RM_BUILD=$2 RM_BASE_TIP=$3 RM_REVIEWED_TIP=$4 TXROOT=$5 TX=$5 ROOT=$2 ID=HACK-001 BASE=main NOW=1 APPROVED_BY=judge
RM_GATE_PATH=$PATH RM_MAIN=$5 RM_GATE_PORT=9999 RM_REGEN= RM_REGENERATED=
git -C "$RM_BUILD" show "$RM_BASE_TIP:.uak/PROJECT.md" > "$TXROOT/merge-engine-project"
uak_generated_list < "$TXROOT/merge-engine-project" > "$TXROOT/merge-generated-list"
printf '%s' "$6" > "$TXROOT/merge-generated"
git -C "$RM_BUILD" merge --no-ff --no-commit "$RM_REVIEWED_TIP" > "$TXROOT/merge.log" 2>&1 || { echo "MERGE conflict"; exit 0; }
RM_TREE=$(git -C "$RM_BUILD" write-tree)
started=$(date +%s)
if [ "$7" = trace ]; then
  keep=$PATH; PS4='+${BASH_SUBSHELL}:'; PATH=/uak311-no-such-dir
  set -x; rm_regen_declared 2> "$TXROOT/trace"; rc=$?; set +x
  PATH=$keep
  printf 'RC %s\n' "$rc"; sed 's/^/TRACE /' "$TXROOT/trace"; exit 0
fi
if rm_regen_declared; then echo "STEP OK"; else printf 'STEP REFUSED: %s\n' "$RM_REASON"; fi
printf 'SECONDS %s\n' "$(( $(date +%s) - started ))"
printf 'REGENERATED %s\n' "$RM_REGENERATED"
printf 'CONFLICT %s\n' "${RM_REGEN_CONFLICT-unset}"
sed 's/^/GENLIST /' "$TXROOT/merge-generated"
printf 'HEAD %s\n' "$(git -C "$RM_BUILD" rev-parse HEAD)"
printf 'MERGE_HEAD %s\n' "$(git -C "$RM_BUILD" rev-parse -q --verify MERGE_HEAD)"
printf 'INDEX %s\n' "$(git -C "$RM_BUILD" rev-parse -q --verify ":$GEN_PATH")"
[ "$(git -C "$RM_BUILD" write-tree)" = "$RM_TREE" ] && echo "TREE same" || echo "TREE other"
git -C "$RM_BUILD" diff --quiet && echo "DIRTY no" || echo "DIRTY yes"
if rm_commit_and_check; then printf 'COMMIT %s\n' "$(git -C "$RM_BUILD" rev-list --parents -n 1 HEAD)"; else printf 'COMMIT REFUSED: %s\n' "$RM_REASON"; fi
'''


def scratch_repo(r, name, project, task, moved=None):
    """A base (README, src/k.txt, the generator, the file as the command writes it, a secret scan that passes, PROJECT.md),
    the task's commit on a branch, optionally a commit on main after it; the repository left at the base tip."""
    d = r.scratch / ("kind-" + name)
    repo, tmp = d / "repo", d / "tmp"
    repo.mkdir(parents=True)
    tmp.mkdir()
    r.g(repo, "init", "-q")
    r.g(repo, "symbolic-ref", "HEAD", "refs/heads/main")
    r.g(repo, "config", "user.name", "gate")
    r.g(repo, "config", "user.email", "gate@example.test")

    def commit(files, msg):
        for rel, text in files.items():
            p = repo / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(text.encode("utf-8"))
        r.g(repo, "add", "-A")
        r.g(repo, "commit", "-q", "-m", msg)
        return r.g(repo, "rev-parse", "HEAD").stdout.strip()
    commit({"README.md": "fixture\n", "src/k.txt": "k-base\n", "gen/make.sh": MAKE, GEN: k_list(),
            ".uak/bin/secret-scan": "#!/usr/bin/env bash\nexit 0\n", ".uak/PROJECT.md": project}, "base")
    r.g(repo, "checkout", "-q", "-b", "task")
    tip = commit(task, "task")
    r.g(repo, "checkout", "-q", "main")
    base = commit(moved, "moved") if moved else r.g(repo, "rev-parse", "HEAD").stdout.strip()
    r.g(repo, "checkout", "-q", "--detach", base)
    return d, repo, tmp, base, tip


def kind(r, name, cmd=CMD, task=None, released="", extra="", trace=False, generated=True):
    project = "# Project\n" + ("Generated: %s = %s\n" % (GEN, cmd) if generated else "") + extra
    d, repo, tmp, base, tip = scratch_repo(r, name, project, task or {"src/x.txt": "plain\n"})
    mark = d / "mark.txt"
    out = r.run([r.bash, harness(r).as_posix(), (r.package / ".uak" / "bin").as_posix(), repo.as_posix(), base, tip,
                 tmp.as_posix(), released, "trace" if trace else ""], cwd=d, env={"GEN_MARK": mark.as_posix(), "GEN_PATH": GEN},
                allowed=None, timeout=120)
    res = {}
    for line in out.stdout.splitlines():
        key, _, rest = line.partition(" ")
        res.setdefault(key, []).append(rest)
    expect(out.returncode == 0 and ("RC" in res or "STEP" in res), "%s: the harness ran: %s" % (name, (out.stdout + out.stderr)[-1500:]))
    res.update(repo=repo, base=base, tip=tip, marks=lines_of(mark))
    return res


def one(res, key):
    return (res.get(key) or [""])[0]


_hl = []


def harness(r):
    h = r.scratch / "every-merge-harness.sh"
    if not _hl:
        h.write_text(HARNESS, encoding="utf-8", newline="\n")
        _hl.append(h)
    return h


def blob_of(r, repo, text):
    p = repo.parent / "want.txt"
    p.write_bytes(text.encode("utf-8"))
    return r.g(repo, "hash-object", p.as_posix()).stdout.strip()


# ---------------------------------------------------------------- scenes, built once, in parallel

_results = {}


def scene(name):
    res = _results.get(name)
    if res is None:
        raise Failure("the %s scene was not built" % name)
    if isinstance(res, Exception):
        raise Failure("the %s scene failed: %s" % (name, str(res)[:3000]))
    return res


def record(r, f, task):
    return mt.show(r, f, "tasks/%s.md" % task)


# ---------------------------------------------------------------- the named tests

def a_branch_without_the_file_lands_it_regenerated(r):
    res = scene("single")
    f, out = res["f"], res["without"]
    expect(out.returncode == 0 and "OK merge HACK-002 | INTEGRATED" in out.stdout, "HACK-002 lands: " + mt.both(out))
    got = at(r, f, res["without_main"], GEN)
    expect(got == k_list("two"), "the merge commit holds the command's output: %r" % got)
    rec = record(r, f, "HACK-002")
    expect(mt.field(rec, "Regenerated") == GEN, "the record says Regenerated: %s: %s" % (GEN, rec[-800:]))
    expect(not notes(out), "no NOTE without a conflict: %s" % notes(out))
    parents = r.g(f.remote, "rev-list", "--parents", "-n", "1", res["without_main"]).stdout.split()[1:]
    expect(len(parents) == 2, "the commit that lands is the gate's merge commit: %s" % parents)
    return "landed with %r, Regenerated: %s, no NOTE" % (got, GEN)


def a_hand_edited_list_lands_as_the_command_writes_it(r):
    res = scene("single")
    f, out = res["f"], res["hand"]
    expect(out.returncode == 0 and "OK merge HACK-003 | INTEGRATED" in out.stdout, "HACK-003 lands: " + mt.both(out))
    got = at(r, f, res["hand_main"], GEN)
    expect(got == k_list("two", "three"), "the command's output, not the hand edit: %r" % got)
    expect(mt.field(record(r, f, "HACK-003"), "Regenerated") == GEN, "Regenerated in the record")
    expect(not notes(out), "no NOTE without a conflict: %s" % notes(out))
    return "landed with %r" % got


def the_train_regenerates_each_tip(r):
    res = scene("train")
    f, out = res["f"], res["out"]
    text = mt.both(out)
    expect(out.returncode == 0, "the train lands: " + text)
    mt.landed_together(r, f, ["HACK-002", "HACK-003", "HACK-001"])
    seen = {}
    for t in ("HACK-002", "HACK-003", "HACK-001"):
        mc = mt.field(record(r, f, t), "Merge-Commit")
        names = [n for n, path in (("one", "src/a.txt"), ("two", "src/b.txt"), ("three", "src/c.txt"))
                 if "k-" + n in r.g(f.remote, "show", "%s:%s" % (mc, path)).stdout]
        got = at(r, f, mc, GEN)
        expect(got == k_list(*names), "%s: the commit after it holds the command's output for that commit: %r != %r" % (t, got, k_list(*names)))
        expect(mt.field(record(r, f, t), "Regenerated") == GEN, "%s: Regenerated in its record" % t)
        seen[t] = len(names)
    expect(sorted(seen.values()) == [1, 2, 3], "three tips, one more task each: %s" % seen)
    last = max(seen, key=seen.get)
    expect(at(r, f, "main", GEN) == k_list("one", "two", "three"), "main holds the list of the three")
    expect(notes(out) == [NOTE % "HACK-001"], "the NOTE only for the task that met a conflict: %s" % notes(out))
    expect(last == "HACK-001", "HACK-001, which regenerated on its branch, is merged last: %s" % seen)
    return "each tip regenerated (%s); NOTE for HACK-001 only" % ", ".join("%s=%d" % kv for kv in sorted(seen.items()))


def smoke_reads_the_regenerated_list(r):
    res = scene("single")
    for key, want in (("without", k_list("two")), ("hand", k_list("two", "three"))):
        smoke = res[key + "_smoke"]
        expect(smoke == ["SMOKE " + want.replace("\n", ",")], "%s: the smoke read the regenerated list: %s" % (key, smoke))
    t = scene("train")
    smoke = lines_of(t["f"].smoke_log)
    expect(smoke and smoke[-1] == "SMOKE " + k_list("one", "two", "three").replace("\n", ","),
           "train: the smoke read the regenerated list of the candidate: %s" % smoke)
    return "single merge and train"


def no_generated_line_starts_nothing(r):
    res = kind(r, "trace", generated=False, trace=True)
    trace = res.get("TRACE", [])
    expect(one(res, "RC") == "0", "the step passes: %s" % res)
    forks = [l for l in trace if not l.startswith("+0:")]
    missing = [l for l in trace if "not found" in l or "No such file" in l]
    expect(trace and not forks and not missing, "no subshell, no program: %s" % trace)
    expect(not res["marks"], "nothing ran")
    return "%d traced lines, all in the gate's own shell, no program" % len(trace)


def the_conflict_note_only_after_a_conflict(r):
    said = []
    # No change: nothing recorded, the merge state as it was, and the command ran once (the check does not run it again).
    same = kind(r, "same", released="%s\t%s\n" % (GEN, CMD))
    expect(one(same, "STEP") == "OK" and one(same, "REGENERATED") == "" and one(same, "CONFLICT") == "",
           "no change: nothing recorded: %s" % same)
    expect("GENLIST" not in same, "no change: no second run queued: %s" % same.get("GENLIST"))
    expect(one(same, "HEAD") == same["base"] and one(same, "MERGE_HEAD") == same["tip"] and one(same, "TREE") == "same"
           and one(same, "DIRTY") == "no", "no change: the staged merge as the gate left it: %s" % same)
    expect(one(same, "COMMIT").split(" ")[1:] == [same["base"], same["tip"]] and len(same["marks"]) == 1,
           "no change: the merge commit has both parents, the command ran once: %s %s" % (one(same, "COMMIT"), same["marks"]))
    said.append("no change")
    # Changed without a conflict: recorded, queued for the check, no conflict to note.
    ch = kind(r, "changed", task={"src/x.txt": "k-x\n"})
    expect(one(ch, "STEP") == "OK" and one(ch, "REGENERATED") == GEN and one(ch, "CONFLICT") == "",
           "changed: Regenerated, no conflict: %s" % ch)
    expect(one(ch, "INDEX") == blob_of(r, ch["repo"], k_list("x")), "changed: the command's output staged")
    expect(ch.get("GENLIST") == ["%s\t%s" % (GEN, CMD)] and one(ch, "TREE") == "same" and one(ch, "DIRTY") == "no",
           "changed: queued for the check on the merge commit, the candidate tree (RM_TREE) is the new index: %s" % ch)
    expect(one(ch, "COMMIT").endswith(" %s %s" % (ch["base"], ch["tip"])) and len(ch["marks"]) == 2,
           "changed: the commit passes the check: %s %s" % (one(ch, "COMMIT"), ch["marks"]))
    said.append("changed without a conflict")
    # The sentences of a refusal: the file and the command named, the merge never committed.
    fails = [("fails", "bash gen/make.sh; exit 3", "", "Generated file %s: its command failed or is missing (bash gen/make.sh; exit 3)" % GEN),
             ("late", "sleep 20", "Generated-Seconds: 1\n", "Generated file %s: its command ran over 1 s (sleep 20)" % GEN),
             ("other", "bash gen/make.sh; printf x >> README.md", "",
              "Generated file %s: its command (bash gen/make.sh; printf x >> README.md) changed other files too: README.md" % GEN),
             ("untracked", "bash gen/make.sh; printf x > stray.txt", "",
              "Generated file %s: its command (bash gen/make.sh; printf x > stray.txt) left untracked files: stray.txt" % GEN),
             ("commits", "bash gen/make.sh; printf x >> README.md; git add -A; git -c user.name=x -c user.email=x@example.test commit -qm x", "",
              "Generated file %s: its command (bash gen/make.sh; printf x >> README.md; git add -A; git -c user.name=x -c user.email=x@example.test commit -qm x) moved HEAD or staged changes" % GEN),
             ("deleted", "rm gen/known.txt", "", "Generated file %s is not in the merge result (a deletion is the human's)" % GEN)]

    def refused(item):
        name, cmd, extra, want = item
        return name, want, kind(r, "fail-" + name, cmd=cmd, extra=extra)
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        for name, want, res in pool.map(refused, fails):
            got = one(res, "STEP")
            expect(got.startswith("REFUSED: " + want), "%s: expected %r, got %r" % (name, want, got))
            if name == "late":
                expect(int(one(res, "SECONDS") or 99) < 10, "late: stopped after the limit: %s s" % one(res, "SECONDS"))
            said.append(name)
    # Through the real gate: NOTE after a conflict only (single merge here; the train in the_train_regenerates_each_tip).
    s = scene("single")
    out = s["conflict"]
    expect(out.returncode == 0 and "OK merge HACK-004 | INTEGRATED" in out.stdout, "HACK-004 lands: " + mt.both(out))
    expect(notes(out) == [NOTE % "HACK-004"], "after a conflict: the NOTE: %s" % notes(out))
    expect(at(r, s["f"], s["conflict_main"], GEN) == k_list("two", "three", "four"), "after a conflict: the command's output")
    expect(not notes(s["without"]) and not notes(s["hand"]), "no NOTE without a conflict")
    said.append("changed after a conflict")
    return ", ".join(said)


OLD_SHIPPED = '''
def old_shipped(git, ROOT, SKIP, blob):
    seen = set()
    for commit in git("rev-list", "HEAD").decode().split():
        for line in git("ls-tree", "-r", commit, "--", "kit").decode().splitlines():
            meta, path = line.split("\\t", 1)
            mode, kind, sha = meta.split()
            if kind == "blob" and mode in ("100644", "100755") and not path.startswith(SKIP):
                seen.add((path, sha))
    for path in git("ls-files", "--", "kit").decode().splitlines():
        p = ROOT / path
        if p.is_file() and not p.is_symlink() and not path.startswith(SKIP):
            seen.add((path, blob(p.read_bytes())))
    return seen
'''


def load(script, root, name):
    spec = importlib.util.spec_from_file_location(name, str(script))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.ROOT, mod.OUT = root, root / LIST
    return mod


def one_history_read_gives_the_same_list(r):
    """The reader of before UAK-311 (one ls-tree per commit, kept here word for word) against the script on a history
    with a merge, a rename, a mode change, a deleted file, a symlink and a skipped path."""
    import shutil
    import subprocess
    root = r.scratch / "hashes"
    (root / "scripts").mkdir(parents=True)
    script = root / "scripts" / "kit_hashes.py"
    shutil.copy(str(REPO / "scripts" / "kit_hashes.py"), str(script))

    def put(files):
        for rel, text in files.items():
            p = root / rel
            if text is None:
                r.g(root, "rm", "-q", "--", rel)
                continue
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(text.encode("utf-8"))
        r.g(root, "add", "-A")

    def commit(msg):
        r.g(root, "commit", "-q", "-m", msg)
    r.g(root, "init", "-q")
    r.g(root, "symbolic-ref", "HEAD", "refs/heads/main")
    r.g(root, "config", "user.name", "t")
    r.g(root, "config", "user.email", "t@example.test")
    put({"kit/a.txt": "alpha\n", "kit/b.sh": "echo b\n", "kit/gone.txt": "gone\n", "kit/.uak/bin/skip.sh": "skip\n",
         "kit/CLAUDE.md": "# x\n@AGENTS.md\n", "kit/.uak/settings/keep.txt": "keep\n", "kit/x.json": '{\n  "a": 1,\n  "mcpServers": {}\n}\n', "outside.txt": "o\n"})
    commit("root")
    put({"kit/a.txt": None, "kit/renamed.txt": "alpha\n"})
    commit("rename")
    r.g(root, "update-index", "--chmod=+x", "kit/b.sh")
    commit("mode")
    sha = subprocess.run([r.git, "hash-object", "-w", "--stdin"], cwd=str(root), input=b"a.txt", capture_output=True, env=r.env).stdout.decode().strip()
    r.g(root, "update-index", "--add", "--cacheinfo", "120000,%s,kit/link" % sha)
    commit("symlink")
    r.g(root, "checkout", "-q", "-b", "side")
    put({"kit/side.txt": "side 1\n", "kit/CLAUDE.md": "# y\n@AGENTS.md\n"})
    commit("side 1")
    put({"kit/side.txt": "side 2\n"})
    commit("side 2")
    r.g(root, "checkout", "-q", "main")
    put({"kit/gone.txt": None, "kit/main.txt": "main\n"})
    commit("delete")
    r.g(root, "merge", "-q", "--no-ff", "-m", "Merge side", "side")
    r.g(root, "checkout", "-q", "-f", "main")
    # The old reader's list, then the script's own, in the same repository.
    old = load(script, root, "kh_old")
    exec(OLD_SHIPPED, old.__dict__)  # noqa: S102
    old.shipped = lambda: old.__dict__["old_shipped"](old.git, old.ROOT, old.SKIP, old.blob)
    saved = sys.argv
    sys.argv = ["kit_hashes.py"]
    try:
        old.main()
    finally:
        sys.argv = saved
    old_bytes = (root / LIST).read_bytes()
    (root / LIST).unlink()
    trace = r.scratch / "hashes-trace.log"
    out = r.run([sys.executable, script.as_posix()], cwd=root, env={"GIT_TRACE": trace.as_posix()})
    new_bytes = (root / LIST).read_bytes()
    expect(new_bytes == old_bytes, "byte for byte the old list:\n%r\n%r" % (old_bytes, new_bytes))
    expect(len(old_bytes.splitlines()) > 8, "the fixture's list holds the versions: %d lines" % len(old_bytes.splitlines()))
    cmds = [l.split("built-in: git ", 1)[1] for l in trace.read_text(encoding="utf-8", errors="replace").splitlines() if "built-in: git " in l]
    logs = [c for c in cmds if c.startswith("log")]
    expect(len(logs) == 1 and not [c for c in cmds if c.startswith(("ls-tree", "rev-list"))] and len(cmds) <= 3,
           "one history read, no ls-tree per commit: %s" % cmds)
    # A merge that brought a kit file without the list (a merge outside the gate): --check names it first.
    r.g(root, "add", "-A")
    commit("list")
    r.g(root, "checkout", "-q", "-b", "late")
    put({"kit/late.txt": "late\n"})
    commit("late file")
    r.g(root, "checkout", "-q", "main")
    r.g(root, "merge", "-q", "--no-ff", "-m", "Merge pull request #9 from late", "late")
    merge = r.g(root, "rev-parse", "--short=7", "HEAD").stdout.strip()
    chk = r.run([sys.executable, script.as_posix(), "--check"], cwd=root, allowed=(1,), env={"GITHUB_ACTIONS": ""})
    first = chk.stderr.splitlines()[0] if chk.stderr else ""
    expect(merge in first and "Merge pull request #9 from late" in first and "python3 scripts/kit_hashes.py" in first
           and "commit on main" in first, "the first line names the merge and the command: %r" % chk.stderr)
    expect(len(chk.stderr.splitlines()) == 2 and "never edit it by hand" in chk.stderr.splitlines()[1],
           "UAK-272's line follows as it was: %r" % chk.stderr)
    return "%d hashes, the same bytes; git: %s; --check blames %s" % (len(new_bytes.splitlines()) - 1, ", ".join(c.split(" ")[0] for c in cmds), merge)


def the_pasted_checkout_drops_the_file_from_the_branch(r):
    for doc in ("AGENTS.md", "CONTRIBUTING.md"):
        text = (REPO / doc).read_text(encoding="utf-8")
        expect("`%s`" % PASTE in text, "%s gives the command %r" % (doc, PASTE))
        expect(re.search(r"never commit `[^`]*known-files\.txt`", text, re.I), "%s says never to commit known-files.txt" % doc)
    root = r.scratch / "paste"
    remote, work = root / "remote.git", root / "work"
    root.mkdir()
    r.g(root, "init", "-q", "--bare", remote.as_posix())
    r.g(root, "clone", "-q", remote.as_posix(), work.as_posix())
    r.g(work, "symbolic-ref", "HEAD", "refs/heads/main")
    for rel, text in ((LIST, "# list\naaa\n"), ("kit/a.txt", "a\n")):
        (work / rel).parent.mkdir(parents=True, exist_ok=True)
        (work / rel).write_text(text, encoding="utf-8")
    r.g(work, "add", "-A")
    r.g(work, "-c", "user.name=t", "-c", "user.email=t@example.test", "commit", "-q", "-m", "main")
    r.g(work, "push", "-q", "origin", "main")
    r.g(work, "checkout", "-q", "-b", "feat")
    (work / LIST).write_text("# list\naaa\nbbb\n", encoding="utf-8")
    (work / "kit/a.txt").write_text("a2\n", encoding="utf-8")
    r.g(work, "-c", "user.name=t", "-c", "user.email=t@example.test", "commit", "-q", "-am", "feat with the list")
    expect(LIST in r.g(work, "diff", "--name-only", "origin/main...HEAD").stdout, "the branch carries the list before")
    r.run([r.bash, "-c", PASTE], cwd=work)
    r.g(work, "-c", "user.name=t", "-c", "user.email=t@example.test", "commit", "-q", "-m", "put back main's list")
    diff = r.g(work, "diff", "--name-only", "origin/main...HEAD").stdout.split()
    expect(diff == ["kit/a.txt"], "the branch's diff without the list: %s" % diff)
    return "AGENTS.md and CONTRIBUTING.md give it; the diff is %s" % diff


TESTS = [a_branch_without_the_file_lands_it_regenerated, a_hand_edited_list_lands_as_the_command_writes_it,
         the_train_regenerates_each_tip, smoke_reads_the_regenerated_list, no_generated_line_starts_nothing,
         the_conflict_note_only_after_a_conflict, one_history_read_gives_the_same_list,
         the_pasted_checkout_drops_the_file_from_the_branch]
NEEDS = {"a_branch_without_the_file_lands_it_regenerated": ("single",), "a_hand_edited_list_lands_as_the_command_writes_it": ("single",),
         "the_train_regenerates_each_tip": ("train",), "smoke_reads_the_regenerated_list": ("single", "train"),
         "the_conflict_note_only_after_a_conflict": ("single",)}
SCENES = {"single": single_scene, "train": train_scene}
# Windows (slow at spawning git and bash, its longest shard near its bound): the cases with no real merge only; the gate's
# step is the same bash there, and test_generated_conflict runs a real merge with a Generated: line on Windows.
WINDOWS = os.name == "nt"
WINDOWS_SET = ("no_generated_line_starts_nothing", "one_history_read_gives_the_same_list",
               "the_pasted_checkout_drops_the_file_from_the_branch")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--case")
    parser.add_argument("--package", type=Path, default=Path(__file__).resolve().parents[2])
    args = parser.parse_args()
    mt.PACKAGE = args.package.resolve()
    tests = [t for t in TESTS if not args.case or t.__name__ == args.case]
    skipped = []
    if WINDOWS and not args.case:
        skipped = [t.__name__ for t in tests if t.__name__ not in WINDOWS_SET]
        tests = [t for t in tests if t.__name__ in WINDOWS_SET]
    scenes = sorted({s for t in tests for s in NEEDS.get(t.__name__, ())})
    with tempfile.TemporaryDirectory(prefix="uak-every-merge-") as tmp:
        tmp = Path(tmp)

        def build(name):
            started = time.monotonic()
            d = tmp / name
            d.mkdir()
            try:
                _results[name] = SCENES[name](mt.runner(d))
            except Exception as exc:  # noqa: BLE001
                _results[name] = exc
            return name, time.monotonic() - started

        (tmp / "kinds").mkdir()
        r = Runner(args.package.resolve(), tmp / "kinds", resolve_binary("bash"), resolve_binary("git"))

        def one_test(test):
            started = time.monotonic()
            try:
                return test.__name__, True, "%s, %.1fs" % (test(r), time.monotonic() - started)
            except Exception as exc:  # noqa: BLE001
                return test.__name__, False, str(exc)[:3000]
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            for name, secs in pool.map(build, scenes):
                print("scene %s %.1fs" % (name, secs), flush=True)
        results = [one_test(t) for t in tests]
    for name, ok, info in results:
        print(("PASS " if ok else "FAIL ") + name + " (" + info + ")")
    for name in skipped:
        print("SKIP %s (a real merge: over this file's Windows budget; it runs on Linux and macOS)" % name)
    passed = sum(1 for _, ok, _ in results if ok)
    print("GENERATED_EVERY_MERGE_RESULT %s passed=%d failed=%d skipped=%d" % ("PASS" if passed == len(results) else "FAIL", passed,
                                                                            len(results) - passed, len(skipped)))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
